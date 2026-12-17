"""📑 Filings tab — price at post, High / Low since, last, tracking (spec `filings` rev 2 §3.3, WP-B).

One doc per (post, symbol) in `filing_tracker_progress` (`_id` = "{msg_id}:{SYM}") plus one `_id: "state"` doc.
Written ONLY here. A FACT TABLE — nothing here is measured, nothing gates or pushes anything.

THE PRICE PATH
- Price at post = the close of our own last 1-minute bar that ENDS at or before the post (the bar `[start, start+60)`).
- High / Low / last = the bars that START at or after the post and end by the window's end. The bar that straddles the
  post is in neither set.
- Bars are Massive's split-ADJUSTED 1-minute bars (`daytrading.data._fetch_massive_minute`, never `load_intraday`, which
  writes `intraday_cache`), 04:00–20:00 ET only (overnight "closed" bars are left out). Every pass re-reads a live pair
  FROM SCRATCH — nothing is folded, so a split or a late bar can never leave an old number behind [C1, C5]. The one
  exception is `base_first`: the first non-null base ever stored, kept so the insider's-price gap is against the
  post-time basis [P4].
- A pair is tracked for `KEEP_SESSIONS` market sessions (the post's first session counted as 1), then it is a frozen
  record: `needs_read` is False for ever and `price_block` never reads a live print for it [C5, C7].
- A provider failure (`daytrading.data.last_fetch_failed()`) writes NOTHING; only an answered empty read is "no bars"
  [C4].

`price_block` is PURE: the served `px` of one row from its progress doc and the RAW `bulk_snapshot` row. "Now" is
`sepa.prices.extended_print(snap)` — the one stamped print — never `quote_view` (no epoch) and never the snapshot's
`close` [C2]; an overnight print is not "Now" [P3].
"""
from __future__ import annotations

import logging
import math
import os
import time
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Optional

from zoneinfo import ZoneInfo

from chart_maps.gajjala_watch.constants import RUNNERS_KEEP_SESSIONS as KEEP_SESSIONS
from daytrading import data as DD
from market_hours.reminder import is_market_day
from orderflow.tape import MAX_TAPE_LOOKBACK_DAYS as LOOKBACK_DAYS
from sepa import prices as SP
from sepa import symbols as SYMS

log = logging.getLogger("filing_tracker.progress")

PROGRESS_COLL = "filing_tracker_progress"
PROGRESS_STATE_ID = "state"
KEPT_SESSIONS = ("premarket", "rth", "afterhours")      # the bar / print session tags; "closed" (overnight) is out [P3]
SESSION_START, SESSION_END = DD.ET_PREMARKET_OPEN, DD.ET_AFTERHOURS_CLOSE          # 04:00, 20:00 ET, by name
PASS_BUDGET_SEC = 60        # MINE, transport — value = short_interest.borrow.BR_FETCH_BUDGET_SEC (a test pins it)
BAR_SEC = 60                # a 1-minute bar is [start, start + 60)

ET = ZoneInfo("America/New_York")
_WALK_MAX_DAYS = 40         # a calendar walk guard (holidays + weekends never span this many days)


# ─────────────────────────────────────────────── clocks
def _now_dt(now=None) -> datetime:
    """`now` (aware or naive-ET datetime, epoch seconds, or None) -> an aware ET datetime."""
    if now is None:
        return datetime.now(ET)
    if isinstance(now, (int, float)) and not isinstance(now, bool):
        return datetime.fromtimestamp(float(now), ET)
    if isinstance(now, datetime):
        return now.replace(tzinfo=ET) if now.tzinfo is None else now.astimezone(ET)
    return datetime.now(ET)


def _epoch(now=None) -> float:
    return _now_dt(now).timestamp()


def _et_date(epoch: float) -> date:
    return datetime.fromtimestamp(float(epoch), ET).date()


def _at(d: date, t) -> float:
    """Epoch of ET wall time `t` on day `d`."""
    return datetime(d.year, d.month, d.day, t.hour, t.minute, tzinfo=ET).timestamp()


def _is_market_date(d: date) -> bool:
    """THE one market-day engine (`market_hours.reminder.is_market_day`), asked at noon of the day."""
    return bool(is_market_day(datetime(d.year, d.month, d.day, 12, 0)))


def _next_market_date(d: date) -> date:
    for i in range(1, _WALK_MAX_DAYS):
        c = d + timedelta(days=i)
        if _is_market_date(c):
            return c
    return d + timedelta(days=1)                                        # pragma: no cover


def _prev_market_date(d: date) -> date:
    for i in range(1, _WALK_MAX_DAYS):
        c = d - timedelta(days=i)
        if _is_market_date(c):
            return c
    return d - timedelta(days=1)                                        # pragma: no cover


# ─────────────────────────────────────────────── calendar (PURE)
def session_open(now=None) -> bool:
    """Today is a market day and SESSION_START <= now (ET) < SESSION_END."""
    n = _now_dt(now)
    d = n.date()
    return _is_market_date(d) and _at(d, SESSION_START) <= n.timestamp() < _at(d, SESSION_END)


def floor_day(now=None) -> date:
    """The latest market day whose SESSION_END <= now."""
    n = _now_dt(now)
    d = n.date()
    if _is_market_date(d) and _at(d, SESSION_END) <= n.timestamp():
        return d
    return _prev_market_date(d)


def session_floor(now=None) -> float:
    """SESSION_END (epoch) of `floor_day(now)`."""
    return _at(floor_day(now), SESSION_END)


def first_session_day(post_epoch: float) -> date:
    """The first market day D with SESSION_END(D) > post_epoch (a 20:10 ET post starts on the next market day)."""
    d = _et_date(post_epoch)
    if _is_market_date(d) and _at(d, SESSION_END) > float(post_epoch):
        return d
    return _next_market_date(d)


def window_end_day(post_epoch: float) -> date:
    """The KEEP_SESSIONS-th market day, `first_session_day` counted as 1."""
    d = first_session_day(post_epoch)
    for _ in range(int(KEEP_SESSIONS) - 1):
        d = _next_market_date(d)
    return d


def end_epoch(post_epoch: float) -> float:
    return _at(window_end_day(post_epoch), SESSION_END)


def session_days(end, n: int) -> list:
    """The n market days ending at the market day on or before `end`, oldest first."""
    d = end if isinstance(end, date) and not isinstance(end, datetime) else _now_dt(end).date()
    if not _is_market_date(d):
        d = _prev_market_date(d)
    out = [d]
    for _ in range(max(int(n), 1) - 1):
        d = _prev_market_date(d)
        out.append(d)
    return list(reversed(out))


# ─────────────────────────────────────────────── frames (PURE)
def _pos(x) -> Optional[float]:
    """A finite number > 0, else None."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and v > 0 else None


def _bars(frame) -> list:
    """[(start_epoch, close, high, low)] of the KEPT_SESSIONS bars with a finite close / high / low > 0, ascending."""
    if frame is None:
        return []
    try:
        if len(frame) == 0:
            return []
        starts = [float(x) / 1e9 for x in frame.index.asi8]
        closes = list(frame["close"])
        highs = list(frame["high"]) if "high" in frame.columns else closes
        lows = list(frame["low"]) if "low" in frame.columns else closes
        sess = list(frame["session"]) if "session" in frame.columns else None
    except Exception as exc:                                            # noqa: BLE001
        log.debug("filing_tracker: unreadable frame: %s", type(exc).__name__)
        return []
    out = []
    for i, st in enumerate(starts):
        s = sess[i] if sess is not None else SP.trade_session(datetime.fromtimestamp(st, ET))
        if s not in KEPT_SESSIONS:
            continue
        c, h, lo = _pos(closes[i]), _pos(highs[i]), _pos(lows[i])
        if c is None or h is None or lo is None:
            continue
        out.append((st, c, h, lo))
    out.sort(key=lambda b: b[0])
    return out


def base_from_frame(frame, post_epoch: float) -> Optional[dict]:
    """The last bar with start + 60 <= post_epoch -> {price: close, bar_end_epoch, age_sec}; None without one."""
    p = float(post_epoch)
    best = None
    for b in _bars(frame):
        if b[0] + BAR_SEC <= p:
            best = b
        else:
            break
    if best is None:
        return None
    end = best[0] + BAR_SEC
    return {"price": best[1], "bar_end_epoch": end, "age_sec": int(round(p - end))}


def leg_from_frame(frame, post_epoch: float, end_ep: float) -> Optional[dict]:
    """Bars with start >= post_epoch and start + 60 <= end_ep -> {hi, hi_epoch, lo, lo_epoch, last, last_epoch (bar
    END), days}; None without one. `hi_epoch` / `lo_epoch` = the bar's start."""
    p, e = float(post_epoch), float(end_ep)
    legs = [b for b in _bars(frame) if b[0] >= p and b[0] + BAR_SEC <= e]
    if not legs:
        return None
    hi_b = max(legs, key=lambda b: b[2])
    lo_b = min(legs, key=lambda b: b[3])
    last = legs[-1]
    days = sorted({_et_date(b[0]).isoformat() for b in legs})
    return {"hi": hi_b[2], "hi_epoch": hi_b[0], "lo": lo_b[3], "lo_epoch": lo_b[0],
            "last": last[1], "last_epoch": last[0] + BAR_SEC, "days": days}


# ─────────────────────────────────────────────── the pass
def needs_read(prog: Optional[dict], now=None) -> bool:
    """[C1] no doc / never read -> True; ended -> False for ever; a session open -> True (every pass re-reads a live
    pair); else once after the session ended (read_epoch < session_floor), then quiet until 04:00."""
    if not prog or prog.get("read_epoch") is None:
        return True
    if prog.get("tracking") == "ended":
        return False
    if session_open(now):
        return True
    try:
        return float(prog["read_epoch"]) < session_floor(now)
    except (TypeError, ValueError):
        return True


def _db():
    try:
        from pymongo import MongoClient
        c = MongoClient(os.environ.get("MONGO_URL", "mongodb://mongo:27017"), serverSelectionTimeoutMS=2000)
        return c.get_database(os.environ.get("MONGO_DB", "cheetah"))
    except Exception as exc:                                            # noqa: BLE001
        log.warning("filing_tracker.progress: no mongo: %s", type(exc).__name__)
        return None


def _coll(db):
    try:
        return db[PROGRESS_COLL]
    except Exception:                                                   # noqa: BLE001
        return None


def _posts(db, after_epoch=None) -> list:
    """The stored posts (feed's ONE reader, §3.2 `stored_rows`). The test seam."""
    from filing_tracker import feed
    return list(feed.stored_rows(db, after_epoch=after_epoch) or [])


def msg_id_of(post: dict):
    v = post.get("msg_id", post.get("_id"))
    try:
        return int(v)
    except (TypeError, ValueError):
        return v


def pair_symbols(post: dict) -> list:
    """The post's `symbol` when set, else each of its `symbols` (deduped, in order); [] when it has none."""
    s = post.get("symbol")
    if isinstance(s, str) and s.strip():
        return [s.strip().upper()]
    out = []
    for x in post.get("symbols") or []:
        if isinstance(x, str) and x.strip() and x.strip().upper() not in out:
            out.append(x.strip().upper())
    return out


def pair_id(msg_id, sym: str) -> str:
    return "%s:%s" % (msg_id, sym)


def _pairs(posts: list) -> list:
    out = []
    for p in posts:
        try:
            pe = float(p.get("posted_epoch"))
        except (TypeError, ValueError):
            continue
        if not math.isfinite(pe):
            continue
        mid = msg_id_of(p)
        for s in pair_symbols(p):
            out.append({"_id": pair_id(mid, s), "msg_id": mid, "symbol": s, "post_epoch": pe})
    return out


def find_docs(msg_ids, db=None) -> dict:
    """{_id: progress doc} for the given message ids (one find). {} on any failure."""
    ids = [m for m in (msg_ids or [])]
    if not ids:
        return {}
    db = db if db is not None else _db()
    coll = _coll(db) if db is not None else None
    if coll is None:
        return {}
    try:
        return {d["_id"]: d for d in coll.find({"msg_id": {"$in": ids}})}
    except Exception as exc:                                            # noqa: BLE001
        log.warning("filing_tracker.progress: progress read failed: %s", type(exc).__name__)
        return {}


def _doc(pair: dict, old: Optional[dict], frame, read_epoch: float) -> dict:
    """The progress doc of one pair, FROM SCRATCH off this frame [C1, C5]."""
    pe = pair["post_epoch"]
    end_ep = end_epoch(pe)
    if frame is None or len(frame) == 0:
        base, leg, reason = None, None, "no_bars"
    else:
        base = base_from_frame(frame, pe)
        leg = leg_from_frame(frame, pe, end_ep)
        reason = None if base else "no_print_before_post"
    first = (old or {}).get("base_first")
    if first is None and base:
        first = base["price"]
    fd = floor_day(read_epoch)
    wend = window_end_day(pe)
    through = None if fd < first_session_day(pe) else min(wend, fd).isoformat()
    leg = leg or {}
    return {
        "_id": pair["_id"], "msg_id": pair["msg_id"], "symbol": pair["symbol"], "post_epoch": pe,
        "base": base, "base_reason": reason, "base_first": first,
        "hi": leg.get("hi"), "hi_epoch": leg.get("hi_epoch"), "lo": leg.get("lo"), "lo_epoch": leg.get("lo_epoch"),
        "last": leg.get("last"), "last_epoch": leg.get("last_epoch"), "days": list(leg.get("days") or []),
        "read_epoch": float(read_epoch),
        "read_at": datetime.fromtimestamp(float(read_epoch), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "through": through,
        "tracking": "ended" if float(read_epoch) >= end_ep else "live",
    }


def run(now=None, *, db=None, fetch: Optional[Callable] = None, fetch_failed: Optional[Callable] = None,
        cb: Optional[dict] = None, budget_sec: float = PASS_BUDGET_SEC, clock: Callable = time.monotonic) -> dict:
    """The worker pass. Never raises."""
    out = {"symbols": 0, "fetched": 0, "written": 0, "failed": 0, "ended": 0, "cut": False}
    try:
        return _run(now, db, fetch, fetch_failed, cb, budget_sec, clock, out)
    except Exception as exc:                                            # noqa: BLE001
        log.warning("filing_tracker.progress: pass failed: %s", type(exc).__name__)
        return out


def _run(now, db, fetch, fetch_failed, cb, budget_sec, clock, out) -> dict:
    t0 = clock()
    now_ep = _epoch(now)
    today = _now_dt(now).date()
    db = db if db is not None else _db()
    coll = _coll(db) if db is not None else None
    if coll is None:
        return out
    fetch = fetch or DD._fetch_massive_minute
    fetch_failed = fetch_failed or DD.last_fetch_failed
    cb = cb if cb is not None else DD.new_breaker()

    try:
        state = coll.find_one({"_id": PROGRESS_STATE_ID}) or {}
    except Exception:                                                   # noqa: BLE001
        state = {}
    done = state.get("done_through_epoch")
    pairs = _pairs(_posts(db, after_epoch=done))
    if not pairs:
        return out
    docs = find_docs(sorted({p["msg_id"] for p in pairs}, key=str), db)

    work = [p for p in pairs if needs_read(docs.get(p["_id"]), now_ep)]

    def _order(p):
        d = docs.get(p["_id"]) or {}
        r = d.get("read_epoch")
        return (0, 0.0, p["post_epoch"]) if r is None else (1, float(r), p["post_epoch"])
    work.sort(key=_order)

    by_sym: dict = {}
    for p in work:
        by_sym.setdefault(p["symbol"], []).append(p)
    out["symbols"] = len(by_sym)

    for sym, group in by_sym.items():
        if clock() - t0 > budget_sec:
            out["cut"] = True
            break
        oldest = min(group, key=lambda p: p["post_epoch"])
        from_day = _et_date(oldest["post_epoch"]) - timedelta(days=int(LOOKBACK_DAYS))
        to_day = min(today, window_end_day(oldest["post_epoch"]))
        try:
            frame = fetch(SYMS.for_massive(sym), from_day, to_day, cb=cb)
            failed = bool(fetch_failed())
        except Exception as exc:                                        # noqa: BLE001
            log.warning("filing_tracker.progress: fetch raised for %s: %s", sym, type(exc).__name__)
            frame, failed = None, True
        out["fetched"] += 1
        if failed:
            out["failed"] += 1                                          # [C4] a provider failure writes NOTHING
            if DD._cb_is_open(time.time(), cb):
                break
            continue
        for p in group:
            if min(today, window_end_day(p["post_epoch"])) > to_day:
                continue                                                # its window is not in this frame: next pass
            doc = _doc(p, docs.get(p["_id"]), frame, now_ep)
            try:
                coll.replace_one({"_id": p["_id"]}, doc, upsert=True)
            except Exception as exc:                                    # noqa: BLE001
                log.warning("filing_tracker.progress: write failed for %s: %s", p["_id"], type(exc).__name__)
                continue
            docs[p["_id"]] = doc
            out["written"] += 1
            if doc["tracking"] == "ended":
                out["ended"] += 1

    _advance_done(coll, pairs, docs, done)
    return out


def _advance_done(coll, pairs: list, docs: dict, done) -> None:
    """`done_through_epoch` = the largest post epoch below the first pair (ascending) that is not ended; written only
    when it moved forward. It only keeps step 1 from re-reading the whole archive."""
    live = [p["post_epoch"] for p in pairs if (docs.get(p["_id"]) or {}).get("tracking") != "ended"]
    first_live = min(live) if live else None
    below = [p["post_epoch"] for p in pairs if first_live is None or p["post_epoch"] < first_live]
    if not below:
        return
    cand = max(below)
    if done is not None:
        try:
            if cand <= float(done):
                return
        except (TypeError, ValueError):
            pass
    try:
        coll.update_one({"_id": PROGRESS_STATE_ID}, {"$set": {"done_through_epoch": cand}}, upsert=True)
    except Exception as exc:                                            # noqa: BLE001
        log.warning("filing_tracker.progress: state write failed: %s", type(exc).__name__)


# ─────────────────────────────────────────────── the served px (PURE)
PX_KEYS = ("post", "post_first", "post_at_text", "post_age_sec", "post_reason", "st_stamp",
           "now", "now_kind", "now_at_text", "now_reason", "pct", "pct_reason",
           "hi", "hi_pct", "hi_on", "lo", "lo_pct", "lo_on", "through_text", "sessions", "tracking")


def _mmdd_hhmm(epoch) -> Optional[str]:
    try:
        return datetime.fromtimestamp(float(epoch), ET).strftime("%m-%d %H:%M") + " ET"
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _pct(a, b) -> Optional[float]:
    if a is None or b is None or b <= 0:
        return None
    v = (a / b - 1.0) * 100.0
    return round(v, 2) if math.isfinite(v) else None


def price_block(row: dict, prog: Optional[dict], snap: Optional[dict], now=None) -> dict:
    """The served `px` of one served row (spec §3.3 rules 1-7, in that order)."""
    px = {k: None for k in PX_KEYS}
    px["sessions"] = 0
    st = _pos((row or {}).get("st_stamp"))
    px["st_stamp"] = st
    try:
        posted = float((row or {}).get("posted_epoch"))
    except (TypeError, ValueError):
        posted = None
    sym = (row or {}).get("symbol")
    prog = prog if isinstance(prog, dict) else None

    # 1. price at post
    post = None
    if not sym:
        px["post_reason"] = "no_symbol"
    elif prog is None:
        px["post_reason"] = "not_read_yet"
    else:
        base = prog.get("base") if isinstance(prog.get("base"), dict) else None
        post = _pos(base.get("price")) if base else None
        if post is None:
            px["post_reason"] = prog.get("base_reason") or "not_read_yet"
        else:
            px["post_at_text"] = _mmdd_hhmm(base.get("bar_end_epoch"))
            age = base.get("age_sec")
            px["post_age_sec"] = int(age) if isinstance(age, (int, float)) and math.isfinite(age) else None
        px["post_first"] = _pos(prog.get("base_first"))
    px["post"] = post

    tracking = prog.get("tracking") if prog else None
    px["tracking"] = tracking
    ended = tracking == "ended"
    p_hi, p_lo = (_pos(prog.get("hi")), _pos(prog.get("lo"))) if prog else (None, None)
    p_last = _pos(prog.get("last")) if prog else None
    try:
        p_last_ep = float(prog.get("last_epoch")) if prog and prog.get("last_epoch") is not None else None
    except (TypeError, ValueError):
        p_last_ep = None
    if p_last is None:
        p_last_ep = None

    now_px, now_ep, kind, from_print = None, None, None, False
    if ended:
        # 3. an ended row is a frozen record: the live print is NOT read [C5, C7]
        if p_last is not None and p_last_ep is not None:
            now_px, now_ep, kind = p_last, p_last_ep, "tracking_ended"
    else:
        # 2. the now-print: the one stamped print, overnight dropped [C2, P3]
        pr = SP.extended_print(snap) if (sym and isinstance(snap, dict)) else None
        if pr is not None and (pr.get("session") not in KEPT_SESSIONS or _pos(pr.get("price")) is None):
            pr = None
        # 4. the later-stamped of the print and the stored bar; the print wins a tie
        if pr is not None and (p_last_ep is None or float(pr["epoch"]) >= p_last_ep):
            now_px, now_ep, kind, from_print = float(pr["price"]), float(pr["epoch"]), pr["session"], True
        elif p_last is not None and p_last_ep is not None:
            now_px, now_ep, kind = p_last, p_last_ep, "last_bar"
        elif sym and isinstance(snap, dict) and _pos(snap.get("prev_day_close")) is not None:
            now_px, kind = _pos(snap.get("prev_day_close")), "last_close"
    px["now"], px["now_kind"] = now_px, kind
    px["now_at_text"] = _mmdd_hhmm(now_ep) if now_ep is not None else None
    if now_px is None:
        px["now_reason"] = "no_price"

    # 5. % since post
    pct, why = None, None
    if post is None:
        why = "no_price_at_post"
    elif now_px is None:
        why = "no_price"
    elif kind == "last_close":
        why = "no_trade_since_post"
    elif ended:
        pct = _pct(now_px, post)
    elif from_print:
        if posted is not None and now_ep > posted:
            pct = _pct(now_px, post)
        else:
            why = "no_trade_since_post"
    else:                                                               # the stored bar [C7]
        n = _now_dt(now)
        read_ep = prog.get("read_epoch") if prog else None
        current = _et_date(now_ep - 1) >= floor_day(n)
        if not current and isinstance(read_ep, (int, float)):
            current = float(read_ep) >= session_floor(n)
        if current:
            pct = _pct(now_px, post)
        else:
            why = "no_recent_price"
    px["pct"], px["pct_reason"] = pct, (None if pct is not None else why)

    # 6. High / Low; a now-print after the post is folded in [C1]
    hi, lo = p_hi, p_lo
    hi_on = _et_date(prog["hi_epoch"]).isoformat() if hi is not None and prog.get("hi_epoch") is not None else None
    lo_on = _et_date(prog["lo_epoch"]).isoformat() if lo is not None and prog.get("lo_epoch") is not None else None
    if (not ended and from_print and posted is not None and now_ep > posted):
        d = _et_date(now_ep).isoformat()
        if hi is None or now_px > hi:
            hi, hi_on = now_px, d
        if lo is None or now_px < lo:
            lo, lo_on = now_px, d
    px["hi"], px["hi_on"], px["lo"], px["lo_on"] = hi, hi_on, lo, lo_on
    px["hi_pct"] = _pct(hi, post) if post is not None else None
    px["lo_pct"] = _pct(lo, post) if post is not None else None

    # 7. texts
    if prog:
        if ended:
            thr = prog.get("through")
            if not thr and prog.get("post_epoch") is not None:
                thr = window_end_day(float(prog["post_epoch"])).isoformat()
            px["through_text"] = "tracked to %s, %d sessions" % (str(thr or "")[5:10], int(KEEP_SESSIONS))
        elif prog.get("read_epoch") is not None:
            px["through_text"] = "read %s" % _mmdd_hhmm(prog["read_epoch"])
        px["sessions"] = len(prog.get("days") or [])
    return px
