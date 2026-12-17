"""📑 Filings tab — the served payload (spec `filings` rev 2 §3.5, WP-B). 🔴 Outside Gajjala: a FACT TABLE.

`served()` is Mongo reads + ONE price read (`sepa.prices.bulk_snapshot` for the live rows only; an older page whose
rows all ended makes none). No minute fetch, no per-row call, no write. Refresh is kick-on-read: when the feed is due
(`feed.is_due`) one daemon worker runs `feed.refresh()` and THEN `progress.run()`, each in its own `try`, so prices keep
tracking while StockTwits is failing.

One served row per symbol [C3]: a post that names three symbols is three rows, each with its own price and attributes.
Post counts and name counts are two different numbers on purpose [C12].
"""
from __future__ import annotations

import logging
import math
import os
import threading
import time
from datetime import date, datetime, timedelta
from typing import Callable, Optional
from urllib.parse import urlparse

from zoneinfo import ZoneInfo

from filing_tracker import attributes as A
from filing_tracker import feed
from filing_tracker import progress as P

log = logging.getLogger("filing_tracker.board")

TAB_KEY = "filings"
TAB_LABEL = "📑 Filings"
API_PATH = "/chart-maps/filings"
END_PARAM = "end"
KIND_WORDS = {"insider_buy": "Bought", "cluster_buy": "Cluster buy", "insider_sell": "Sold", "other": "Other"}
CLUSTER_SELL_WORD = "Cluster sell"
NOTE_LATEST = ("What StockTwits @FilingTracker posted in the last {n} sessions ({first} to {last}) and where price "
               "went after each post. A list — nothing here is measured.")
NOTE_OLDER = ("What StockTwits @FilingTracker posted from {first} to {last} and where price went in the {n} sessions "
              "after each post. A list — nothing here is measured.")
DAY_TEXT = "{n} posts: {b} buys, {c} cluster buys, {s} sells, {o} other"

PAYLOAD_KEYS = ("tab", "label", "note", "as_of", "poll", "window", "days", "rows", "counts", "small_cap",
                "quality_info", "coverage")
ROW_KEYS = ("row_id", "id", "of_post", "posted_at", "posted_epoch", "time_et", "day_et", "kind", "cluster", "what",
            "symbol", "symbols", "who", "insiders_n", "forms_n", "filed_text", "shares", "value_usd", "insider_price",
            "insider_gap_pct", "link", "link_host", "body", "px", "sector", "industry", "theme", "heat", "hot",
            "theme_heat", "theme_hot", "fund", "market_cap", "small_cap", "float")
WINDOW_KEYS = ("sessions", "first_day", "last_day", "latest", "older_end", "floor_day")
POST_COUNT_KEYS = ("insider_buy", "cluster_buy", "insider_sell", "other", "total")
NAME_COUNT_KEYS = ("total", "hot", "theme_hot", "hot_any", "small_cap", "cap_unknown")

ET = P.ET


# ─────────────────────────────────────────────── helpers
def _today(now) -> date:
    return P._now_dt(now).date()


def _parse_day(s) -> Optional[date]:
    if not isinstance(s, str) or len(s) != 10:
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def _floor_day() -> date:
    return date.fromisoformat(feed.FT_FLOOR_DAY)


def _clean(x):
    """NaN / inf -> None, recursively (the wire must pass json.dumps(allow_nan=False))."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    return x


def _num(x) -> Optional[float]:
    if isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _hhmm(epoch) -> Optional[str]:
    try:
        return datetime.fromtimestamp(float(epoch), ET).strftime("%H:%M")
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _link_host(link) -> Optional[str]:
    if not isinstance(link, str) or not link.startswith("https://"):
        return None
    try:
        return urlparse(link).hostname or None
    except ValueError:
        return None


# ─────────────────────────────────────────────── window [C8]
def window(end, now=None, *, count_before: Optional[Callable] = None) -> dict:
    """The page: `last_day` = `end` when it parses and sits inside [FT_FLOOR_DAY, today ET], else today; the
    KEEP_SESSIONS market days ending there (never before the floor). A bad `end` is the latest page, never an error."""
    today = _today(now)
    floor = _floor_day()
    e = _parse_day(end)
    last = e if (e is not None and floor <= e <= today) else today
    first = max(P.session_days(last, P.KEEP_SESSIONS)[0], floor)
    older = None
    if first > floor:
        try:
            n = (count_before or feed.count_before)(first.isoformat())
        except Exception as exc:                                        # noqa: BLE001
            log.warning("filing_tracker.board: count_before failed: %s", type(exc).__name__)
            n = 0
        if isinstance(n, int) and n > 0:
            older = (first - timedelta(days=1)).isoformat()
    return {"sessions": int(P.KEEP_SESSIONS), "first_day": first.isoformat(), "last_day": last.isoformat(),
            "latest": last == today, "older_end": older, "floor_day": floor.isoformat()}


# ─────────────────────────────────────────────── rows
def _what(kind, cluster) -> str:
    if kind == "insider_sell" and cluster:
        return CLUSTER_SELL_WORD
    return KIND_WORDS.get(kind) or KIND_WORDS["other"]


def served_rows(stored: list) -> list:
    """One served row per symbol [C3], ordered (-posted_epoch, -id, position in symbols). `px` / attributes are
    filled by `served`."""
    out = []
    for s in stored or []:
        mid = P.msg_id_of(s)
        syms = P.pair_symbols(s)
        try:
            pe = float(s.get("posted_epoch"))
        except (TypeError, ValueError):
            pe = None
        st_prices = s.get("st_prices") if isinstance(s.get("st_prices"), dict) else {}
        single = isinstance(s.get("symbol"), str) and bool(s.get("symbol"))
        names = syms or [None]
        for i, sym in enumerate(names):
            if single:
                st = s.get("st_price") if s.get("st_price") is not None else st_prices.get(sym)
            else:
                st = st_prices.get(sym) if sym else None
            out.append({
                "row_id": "%s:%s" % (mid, sym) if sym else "%s" % mid,
                "id": mid, "of_post": len(names),
                "posted_at": s.get("posted_at"), "posted_epoch": pe,
                "time_et": _hhmm(pe) if pe is not None else None,
                "day_et": s.get("day_et"),
                "kind": s.get("kind"), "cluster": bool(s.get("cluster")), "what": _what(s.get("kind"), s.get("cluster")),
                "symbol": sym, "symbols": list(s.get("symbols") or []),
                "who": s.get("who"), "insiders_n": s.get("insiders_n"), "forms_n": s.get("forms_n"),
                "filed_text": s.get("filed_text"), "shares": s.get("shares"), "value_usd": s.get("value_usd"),
                "insider_price": s.get("insider_price"), "insider_gap_pct": None,
                "link": s.get("link"), "link_host": _link_host(s.get("link")), "body": s.get("body"),
                "px": None, "st_stamp": st, "_pos": i,
            })

    def _key(r):
        pe = r["posted_epoch"] if r["posted_epoch"] is not None else float("-inf")
        mid = r["id"] if isinstance(r["id"], (int, float)) else 0
        return (-pe, -mid, r["_pos"])
    out.sort(key=_key)
    return out


def _days(rows: list) -> list:
    by: dict = {}
    for r in rows:
        d = r.get("day_et")
        if not d:
            continue
        by.setdefault(d, {})[r["id"]] = r
    out = []
    for d in sorted(by, reverse=True):
        c = _post_counts(list(by[d].values()))
        dd = _parse_day(d)
        out.append({"day": d, "label": dd.strftime("%a %m-%d") if dd else d, "n": c["total"], "counts": c,
                    "text": DAY_TEXT.format(n=c["total"], b=c["insider_buy"], c=c["cluster_buy"],
                                            s=c["insider_sell"], o=c["other"])})
    return out


def _post_counts(one_per_post: list) -> dict:
    c = {k: 0 for k in POST_COUNT_KEYS}
    for r in one_per_post:
        k = r.get("kind") if r.get("kind") in KIND_WORDS else "other"
        c[k] += 1
        c["total"] += 1
    return c


def _counts(rows: list) -> dict:
    posts = {}
    for r in rows:
        posts.setdefault(r["id"], r)
    names: dict = {}
    for r in rows:
        if r.get("symbol"):
            names.setdefault(r["symbol"], r)
    nc = {k: 0 for k in NAME_COUNT_KEYS}
    nc["total"] = len(names)
    for r in names.values():
        nc["hot"] += bool(r.get("hot"))
        nc["theme_hot"] += bool(r.get("theme_hot"))
        nc["hot_any"] += bool(r.get("hot") or r.get("theme_hot"))
        nc["small_cap"] += r.get("small_cap") is True
        nc["cap_unknown"] += r.get("market_cap") is None
    return {"posts": _post_counts(list(posts.values())), "names": {k: int(v) for k, v in nc.items()}}


# ─────────────────────────────────────────────── default readers
def _rows(first_day, last_day):
    return feed.stored_rows(first_day=first_day, last_day=last_day)


def _progress(msg_ids):
    return P.find_docs(msg_ids)


def _snapshot(symbols):
    from sepa import prices as SP
    return SP.bulk_snapshot(list(symbols))


# ─────────────────────────────────────────────── the payload
def served(*, now=None, end=None, kick: bool = True, deps: Optional[dict] = None) -> dict:
    d = deps or {}
    n = P._now_dt(now)
    win = window(end, n, count_before=d.get("count_before"))
    try:
        stored = list((d.get("rows") or _rows)(win["first_day"], win["last_day"]) or [])
    except Exception as exc:                                            # noqa: BLE001
        log.warning("filing_tracker.board: rows read failed: %s", type(exc).__name__)
        stored = []
    rows = served_rows(stored)

    ids = sorted({r["id"] for r in rows}, key=str)
    try:
        docs = (d.get("progress") or _progress)(ids) or {} if ids else {}
    except Exception as exc:                                            # noqa: BLE001
        log.warning("filing_tracker.board: progress read failed: %s", type(exc).__name__)
        docs = {}

    live = []
    for r in rows:
        sym = r["symbol"]
        if sym and (docs.get(r["row_id"]) or {}).get("tracking") != "ended" and sym not in live:
            live.append(sym)
    snaps = {}
    if live:
        try:
            snaps = (d.get("snapshot") or _snapshot)(live) or {}
        except Exception as exc:                                        # noqa: BLE001
            log.warning("filing_tracker.board: snapshot failed: %s", type(exc).__name__)
            snaps = {}

    for r in rows:
        r["px"] = P.price_block(r, docs.get(r["row_id"]), snaps.get(r["symbol"]) if r["symbol"] else None, n)
    att = A.attach(rows, deps=d.get("attrs"), now=n)
    for r in rows:
        ip, pf = _num(r.get("insider_price")), r["px"].get("post_first")
        r["insider_gap_pct"] = (round((ip / pf - 1.0) * 100.0, 2)
                                if ip is not None and ip > 0 and isinstance(pf, (int, float)) and pf > 0 else None)

    try:
        state = (d.get("state") or feed.read_state)() or {}
    except Exception as exc:                                            # noqa: BLE001
        log.warning("filing_tracker.board: state read failed: %s", type(exc).__name__)
        state = {}
    started = False
    if kick:
        try:
            if feed.is_due(state, n):
                started = kick_refresh(spawn=d.get("spawn"))
        except Exception as exc:                                        # noqa: BLE001
            log.warning("filing_tracker.board: kick failed: %s", type(exc).__name__)
    running = (d.get("worker_running") or worker_running)()
    since = P._at(date.fromisoformat(win["first_day"]), datetime.min.time())
    try:
        poll = feed.poll_block(state, n, refreshing=bool(started or running), since_epoch=since)
    except Exception as exc:                                            # noqa: BLE001
        log.warning("filing_tracker.board: poll block failed: %s", type(exc).__name__)
        poll = None

    from growth.tracker import SMALL_CAP_WARN_USD
    note = (NOTE_LATEST if win["latest"] else NOTE_OLDER).format(
        n=win["sessions"], first=win["first_day"], last=win["last_day"])
    start_s, end_s = P.SESSION_START.strftime("%H:%M"), P.SESSION_END.strftime("%H:%M")
    payload = {
        "tab": TAB_KEY, "label": TAB_LABEL, "note": note,
        "as_of": {"built_at_text": n.strftime("%Y-%m-%d %H:%M") + " ET",
                  "prices_text": "Prices read %s ET · %s–%s ET prints only" % (n.strftime("%H:%M"), start_s, end_s),
                  "heat_as_of": att.get("heat_as_of")},
        "poll": poll, "window": win, "days": _days(rows),
        "rows": [{k: r.get(k) for k in ROW_KEYS} for r in rows],
        "counts": _counts(rows),
        "small_cap": {"usd": float(SMALL_CAP_WARN_USD), "label": "Under $%dM" % int(round(SMALL_CAP_WARN_USD / 1e6))},
        "quality_info": att.get("quality_info"), "coverage": att.get("coverage"),
    }
    return _clean(payload)


# ─────────────────────────────────────────────── kick-on-read (the borrow.kick_refresh shape)
_bg_lock = threading.Lock()
_bg = {"running": False, "last_start": None}


def _mono() -> float:
    return time.monotonic()


def worker_running() -> bool:
    with _bg_lock:
        return bool(_bg["running"])


def _under_test(seam) -> bool:
    """Nothing injected inside a pytest run -> no outside call (the share_basis._under_test shape)."""
    return seam is None and bool(os.environ.get("PYTEST_CURRENT_TEST"))


def _work() -> None:
    try:
        feed.refresh()
    except Exception as exc:                                            # noqa: BLE001
        log.warning("filing_tracker.board: feed refresh failed: %s", type(exc).__name__)
    try:
        P.run()
    except Exception as exc:                                            # noqa: BLE001
        log.warning("filing_tracker.board: progress pass failed: %s", type(exc).__name__)


def kick_refresh(*, spawn: Optional[Callable] = None) -> bool:
    """True = a worker was started. One at a time, FT_KICK_MIN_SEC between starts; nothing under pytest without a
    `spawn` seam."""
    if _under_test(spawn):
        return False
    with _bg_lock:
        if _bg["running"]:
            return False
        last = _bg["last_start"]
        if last is not None and _mono() - last < feed.FT_KICK_MIN_SEC:
            return False
        _bg["running"] = True
        _bg["last_start"] = _mono()

    def worker():
        try:
            _work()
        finally:
            with _bg_lock:
                _bg["running"] = False

    try:
        if spawn is not None:
            spawn(worker)
        else:
            threading.Thread(target=worker, daemon=True, name="filing-tracker-refresh").start()
    except Exception as exc:                                            # noqa: BLE001
        with _bg_lock:
            _bg["running"] = False
            _bg["last_start"] = last
        log.warning("filing_tracker.board: worker could not start: %s", type(exc).__name__)
        return False
    return True

