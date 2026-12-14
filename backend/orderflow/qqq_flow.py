"""🚦 QQQ order-flow direction read — the engine (spec qqqflow rev 2, 2026-12-07, §3.3–§3.5, §3.9).

Ajay 2026-12-07: "Also can you tell where the order book is moving to? today is it going to be bullish toward to qqq
or bearish? bake this automation please" — then "But QQQ is based on tech you need to look at major AI and Chip and
tech related to stocks to constitute that".

WHAT IT IS. Every 5 minutes a rider inside the existing `sepa.cli trade-flash-watch` pass pulls only the NEW closed
5-minute buckets of trades + NBBO for QQQ and the basket (orderflow/qqq_basket.py) through the ONE pair of fetchers
(`tape.fetch_trades`, `quotes.fetch_quotes`, given opt-in window arguments), sides the prints with the house
classifier (`tape.split_by_kind` → flow prints only; `tape.tick_rule_sides`; `quotes.quote_rule_sides` inside RTH)
and adds per-bucket SUMS to one Mongo doc per symbol per day per source. No print, quote or book row is stored.
The read (`build_read`) is pure arithmetic over those sums, served as of the last FINISHED pass (the pass marker).

OWNER-ONLY, DISPLAY-ONLY, UNMEASURED. No push, alert, gate, sort, size or lane reads it; it grades itself
(orderflow/qqq_flow_ledger.py). Outside GG (his rule T2). The IBKR book leg is a dormant seam (§3.9).

Doc: docs/orderflow/qqq_flow_read.md.
"""
from __future__ import annotations

import logging
import math
import os
import time as _time
from datetime import date, datetime, time as dtime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala_watch import constants as GWC
from daytrading import data as DD

from . import darkpool
from . import quotes as Q
from . import tape
from . import tape_burst_kinds as TBK
from . import tape_control as TC
from .trade_flash import _num

log = logging.getLogger("orderflow.qqq_flow")
ET = ZoneInfo("America/New_York")

KIND = "qqq_flow"                       # heartbeat name
RULE_REV = 1
QQQ_FLOW_BOOK_LEG = False               # licence switch. Only Ajay flips it, after IBKR's written yes.
RIDE_TRADE_FLASH = True                 # the rider in sepa.cli runs it; False = standalone cron lines only
STATE_COLLECTION = "qqq_flow_state"     # the state docs AND the pass marker; every doc carries `source`
SOURCES = ("live", "replay")
BUCKET_SEC = GC.PASS_CADENCE_SEC        # 300
SETTLE_SEC = GC.BAR_SETTLE_SEC          # 30
START_BY_SEC = TBK.KINDS_BUDGET_SEC     # 200 — start guard AND deadline, counted from the cron pass's start
MAX_429 = TC.MAX_429                    # 3
STATE_TTL_DAYS = GC.READS_TTL_DAYS      # 14
STALE_SEC = GC.STALE_AFTER_SEC          # 900
TAPE_OPEN = DD.ET_PREMARKET_OPEN        # 04:00 — house tape start and his VWAP anchor
TAPE_END_HM = (20, 0)
RIDER_FIRST_HM = (9, 2)                 # MIRROR of the cron line that carries the rider (backend/crontab:225, `2-57/5 9-15`);
RIDER_LAST_HM = (15, 57)                #   a test parses backend/crontab and pins both [C8]
RIDER_PHASE_SEC = (RIDER_FIRST_HM[1] * 60) % BUCKET_SEC      # 120 — derived
HOP_MAX_MIN = 30                        # MINE (ops, memory bound): one pull never spans more
QUOTE_LOOKBACK_MIN = 1                  # MINE (ops): NBBO pulled from one minute before the hop
RETRY_EDGE_MIN = 1                      # MINE (ops) [C11]: a truncated hop is re-pulled once in 1-minute windows
READ_WORDS = ("buyers in control", "sellers in control", "mixed", "no prints", "no read")    # "no read" [C7]
READ_STATES = ("live", "last_pass", "last_session", "no_data")                                # [C8]
NAME_STATES = ("ok", "behind", "missing", "no_prints", "bad")                                 # "bad" [C7]
LABEL = "UNMEASURED"
MARK = "🚦"

# The per-bucket sums (spec §3.3 state doc). `px` (last flow price) is $set, never $inc'd.
SUM_FIELDS = ("bs", "ss", "zs", "bu", "su", "zu", "n", "qn", "qq", "qm", "qu", "vs", "pv", "kn", "kbu", "ksu", "kzu")
COUNT_FIELDS = frozenset({"n", "qn", "qq", "qm", "qu", "kn"})

PAYLOAD_KEYS = ("ok", "kind", "rule_rev", "label", "state", "day", "as_of", "as_of_iso", "served_at", "session",
                "stale", "refresh_s", "pass", "chip", "basket", "groups", "split", "qqq", "agreement", "names",
                "gaps", "weights", "book", "fine_print")
NAME_KEYS = ("symbol", "group", "weight_pct", "w", "contrib", "state", "behind_s", "word", "session", "late",
             "buy_usd", "sell_usd", "delta_usd", "delta_sh", "volume_sh", "delta_pct", "late_delta_sh", "blocks",
             "price", "vwap", "vs_vwap_pct", "above_vwap", "prev_close", "vs_prev_close_pct", "coverage_pct",
             "method")
TONES = {READ_WORDS[0]: "buy", READ_WORDS[1]: "sell", READ_WORDS[2]: "mixed",
         READ_WORDS[3]: "none", READ_WORDS[4]: "none"}
AGREEMENT_TEXT = {"agree": "QQQ agrees", "disagree": "QQQ disagrees", "unclear": "QQQ unclear"}
BOOK_OFF = {"state": "off", "text": "book leg off"}
SPLIT_LABELS = {"chips": "🔌 chips", "platforms": "🧠 platforms"}
DASH = "—"


# ── small pure helpers ───────────────────────────────────────────────────────
def _mono() -> float:
    return _time.monotonic()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _now_et() -> datetime:
    return datetime.now(ET)


def _as_et(now) -> datetime:
    """An aware datetime → ET; a naive one is read as ET (the house cron clock)."""
    if now is None:
        return _now_et()
    if now.tzinfo is None:
        return now.replace(tzinfo=ET)
    return now.astimezone(ET)


def _as_utc(v) -> Optional[datetime]:
    """A stored instant → aware UTC. Mongo hands back NAIVE UTC datetimes; an ISO string is parsed."""
    if v is None:
        return None
    if isinstance(v, str):
        try:
            v = datetime.fromisoformat(v)
        except ValueError:
            return None
    if not isinstance(v, datetime):
        return None
    return v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v.astimezone(timezone.utc)


def _as_date(day) -> date:
    if isinstance(day, datetime):
        return day.date()
    if isinstance(day, date):
        return day
    return date.fromisoformat(str(day))


def _day_s(day) -> str:
    return _as_date(day).isoformat()


def _min(hm) -> int:
    """Minutes after midnight from (h, m), "HH:MM", "HHMM", a time or an int (already minutes)."""
    if isinstance(hm, int):
        return hm
    if isinstance(hm, dtime):
        return hm.hour * 60 + hm.minute
    if isinstance(hm, str):
        s = hm.strip()
        if ":" in s:
            h, m = s.split(":")
        else:
            h, m = s[:-2], s[-2:]
        return int(h) * 60 + int(m)
    h, m = hm
    return int(h) * 60 + int(m)


def _hm(mins: int) -> tuple:
    return (mins // 60, mins % 60)


def _hm_s(hm) -> str:
    m = _min(hm)
    return f"{m // 60:02d}:{m % 60:02d}"


def _key(hm) -> str:
    """Bucket key "HHMM" (the bucket's START, ET)."""
    m = _min(hm)
    return f"{m // 60:02d}{m % 60:02d}"


def _sec_of_day(n: datetime) -> int:
    return n.hour * 3600 + n.minute * 60 + n.second


def _is_market_day(d: date) -> bool:
    from catalysts.medical.reaction import is_market_day
    return is_market_day(d)


def _rth_span(day) -> tuple:
    """[SESSION_START, min(SESSION_END, rth_close_time(day))) in minutes — the half-day aware RTH span."""
    from catalysts.medical.reaction import rth_close_time
    return _min(Q.SESSION_START), min(_min(Q.SESSION_END), _min(rth_close_time(_as_date(day))))


def _is_dup_key(exc: Exception) -> bool:
    try:
        from pymongo.errors import DuplicateKeyError
        if isinstance(exc, DuplicateKeyError):
            return True
    except Exception:
        pass
    return type(exc).__name__ == "DuplicateKeyError"


# ── Mongo (the house "no mongo" path: a construction failure → None) ─────────
_COLL_CACHE: list = []


def _db():
    try:
        from pymongo import MongoClient
        c = MongoClient(os.getenv("MONGO_URL", "mongodb://localhost:27017"), serverSelectionTimeoutMS=2000)
        c.admin.command("ping")
        return c[os.getenv("MONGO_DB", "cheetah")]
    except Exception:
        return None


def _coll():
    """The state collection, or None (no mongo). TTL index on `created_at` (STATE_TTL_DAYS), best effort."""
    if _COLL_CACHE:
        return _COLL_CACHE[0]
    db = _db()
    if db is None:
        return None
    try:
        coll = db[STATE_COLLECTION]
    except Exception:
        return None
    try:
        coll.create_index("created_at", expireAfterSeconds=int(timedelta(days=STATE_TTL_DAYS).total_seconds()))
    except Exception as exc:                                     # noqa: BLE001
        log.debug("qqq_flow: TTL index: %s", exc)
    _COLL_CACHE.append(coll)
    return coll


# ── ids, symbols, clock ──────────────────────────────────────────────────────
def state_id(day, symbol, source="live") -> str:
    sid = f"{_day_s(day)}|{str(symbol).upper()}"
    return sid + "|replay" if source == "replay" else sid


def marker_id(day, source="live") -> str:
    mid = f"{_day_s(day)}|_pass"
    return mid + "|replay" if source == "replay" else mid


def _index_symbol() -> str:
    from . import qqq_basket as QB
    return QB.INDEX_SYMBOL


def symbols_for(basket: dict) -> list:
    """[INDEX_SYMBOL] + the basket names by (-weight_pct, symbol)."""
    idx = _index_symbol()
    names = sorted((basket or {}).get("names") or [],
                   key=lambda r: (-(_num(r.get("weight_pct")) or 0.0), str(r.get("symbol"))))
    out = [idx]
    for r in names:
        s = str(r.get("symbol") or "").upper()
        if s and s not in out:
            out.append(s)
    return out


def target_hm(now_et) -> tuple:
    """floor(now − SETTLE_SEC) to BUCKET_SEC, clipped to [TAPE_OPEN, TAPE_END_HM]. PURE."""
    n = _as_et(now_et)
    s = _sec_of_day(n) - SETTLE_SEC
    s = (s // BUCKET_SEC) * BUCKET_SEC
    lo, hi = _min(TAPE_OPEN) * 60, _min(TAPE_END_HM) * 60
    s = min(max(s, lo), hi)
    return _hm(s // 60)


def _marks_inside(start_hm, end_hm, step_min: int) -> tuple:
    a, b = _min(start_hm), _min(end_hm)
    first = (a // step_min + 1) * step_min
    return tuple(_hm_s(m) for m in range(first, b, step_min) if a < m < b)


def bucket_edges(start_hm, end_hm) -> tuple:
    """The 5-minute (BUCKET_SEC) marks strictly inside the hop, "HH:MM". PURE."""
    return _marks_inside(start_hm, end_hm, BUCKET_SEC // 60)


def minute_edges(start_hm, end_hm) -> tuple:
    """Every RETRY_EDGE_MIN mark strictly inside the hop [C11]. PURE."""
    return _marks_inside(start_hm, end_hm, RETRY_EDGE_MIN)


# ── the tick rule across hops [C13] — NO fork: the carry is a price PREFIX ───
def tick_sides_carry(prices: list, carry: Optional[dict]) -> list:
    """`tape.tick_rule_sides` over the hop with the previous hop's last price / direction carried in as a price
    prefix that is dropped after: [px − dir, px] when dir is ±1, [px] when 0, nothing when carry is None."""
    prefix: list = []
    if carry and _num(carry.get("px")) is not None:
        px = float(carry["px"])
        d = int(carry.get("dir") or 0)
        prefix = [px - d, px] if d in (1, -1) else [px]
    sides = tape.tick_rule_sides(prefix + list(prices))
    return [int(s) for s in sides[len(prefix):]]


def next_carry(prices: list, sides: list, carry: Optional[dict]) -> Optional[dict]:
    """{px: the hop's last price, dir: its last non-zero tick side, else the old dir}; an empty hop keeps the carry."""
    if not prices:
        return carry
    old_dir = int((carry or {}).get("dir") or 0)
    d = next((int(s) for s in reversed(list(sides)) if s), old_dir)
    return {"px": float(prices[-1]), "dir": d}


# ── one hop: pull, side, sum, apply ──────────────────────────────────────────
def _has_prints_in(trades, lo_min: int, hi_min: int) -> bool:
    if trades is None or not len(trades):
        return False
    idx = trades.index.tz_convert(ET) if trades.index.tz is not None else trades.index.tz_localize("UTC").tz_convert(ET)
    mins = idx.hour * 60 + idx.minute
    return bool(((mins >= lo_min) & (mins < hi_min)).any())


def pull_hop(symbol, day, start_hm, end_hm, *, fine: bool = False) -> dict:
    """{"ok", "why", "trades", "quotes", "retried"} for [start_hm, end_hm). ok False = the cursor stays.

    Trades: `tape.fetch_trades` with the hop's bucket edges (minute edges when `fine`). None + `last_fetch_failed()`
    → not ok; None otherwise → ok with no prints. A truncated frame is re-pulled ONCE with minute edges (`retried`);
    still truncated (or truncated on a fine pull) → not ok, why "truncated" [C11].
    NBBO: only for the part of the hop inside the half-day-aware RTH span, from QUOTE_LOOKBACK_MIN before it (never
    before SESSION_START), the RTH-part start added to the edges. A failed NBBO pull never blocks the tape."""
    d = _as_date(day)
    s, e = _min(start_hm), _min(end_hm)
    out = {"ok": False, "why": None, "trades": None, "quotes": None, "retried": False}

    def _pull(fine_: bool):
        edges = minute_edges(s, e) if fine_ else bucket_edges(s, e)
        return tape.fetch_trades(symbol, d, max_429=MAX_429, start_hm=_hm(s), end_hm=_hm(e), edges=edges)

    try:
        t = _pull(fine)
        if t is not None and t.attrs.get("truncated") and not fine:
            out["retried"] = True
            fine = True
            t = _pull(True)
        if t is None:
            if tape.last_fetch_failed():
                out["why"] = tape.last_fetch_fault() or "fetch_failed"
                return out
            out["ok"] = True
            return out
        if t.attrs.get("truncated"):
            out["why"] = "truncated"
            return out
    except Exception as exc:                                     # noqa: BLE001
        log.warning("qqq_flow: %s trades %s-%s failed: %s", symbol, _hm_s(s), _hm_s(e), type(exc).__name__)
        out["why"] = "error"
        return out
    out["trades"] = t

    rth_lo, rth_hi = _rth_span(d)
    qs, qe = max(s, rth_lo), min(e, rth_hi)
    if qs < qe and _has_prints_in(t, qs, qe):
        look = max(rth_lo, qs - QUOTE_LOOKBACK_MIN)
        edges = minute_edges(look, qe) if fine else bucket_edges(look, qe)
        edges = tuple(sorted(set(edges) | {_hm_s(qs)}))
        try:
            out["quotes"] = Q.fetch_quotes(symbol, d, start_hm=_hm(look), end_hm=_hm(qe), edges=edges,
                                           max_429=MAX_429)
        except Exception as exc:                                 # noqa: BLE001
            log.warning("qqq_flow: %s NBBO failed: %s — tick rule", symbol, type(exc).__name__)
            out["quotes"] = None
    out["ok"] = True
    return out


def _bucket_keys(index) -> list:
    if not len(index):
        return []
    idx = index.tz_convert(ET) if index.tz is not None else index.tz_localize("UTC").tz_convert(ET)
    step = BUCKET_SEC // 60
    mins = (idx.hour * 60 + idx.minute) // step * step
    return [_key(int(m)) for m in mins]


def _clean(v):
    f = float(v)
    if not math.isfinite(f):
        raise ValueError("non_finite")
    return int(f) if f.is_integer() else f


def side_and_sum(trades, quotes, carry, day) -> tuple:
    """({"HHMM": sums}, new_carry) for one hop. Flow prints (`tape.split_by_kind`) only are sided: the tick rule with
    the carry over the hop, then per RTH bucket `quotes.quote_rule_sides` with the tick sides as fallback; pre-market
    and after-hours buckets keep the tick rule (quotes=None). VWAP sums read the `volume` view. Blocks use
    `darkpool.BLOCK_MIN_*`. Raises ValueError on any non-finite input or sum [C7] — nothing non-finite is written."""
    import numpy as np

    if trades is None or not len(trades):
        return {}, carry
    views = tape.split_by_kind(trades)
    flow, vol = views["flow"], views["volume"]
    for frame in (flow, vol):
        if len(frame):
            p = frame["price"].to_numpy(dtype=float)
            z = frame["size"].to_numpy(dtype=float)
            if not (np.isfinite(p).all() and np.isfinite(z).all()):
                raise ValueError("non_finite")
    if flow.index.name != "ts_utc":
        flow = flow.rename_axis("ts_utc")
    prices = [float(x) for x in flow["price"].tolist()]
    tick = tick_sides_carry(prices, carry)
    new_carry = next_carry(prices, tick, carry)
    rth_lo, rth_hi = _rth_span(day)

    fkeys = np.array(_bucket_keys(flow.index), dtype=object)
    vkeys = np.array(_bucket_keys(vol.index), dtype=object)
    tick_arr = np.array(tick, dtype=int)
    out: dict = {}
    for k in sorted(set(fkeys.tolist()) | set(vkeys.tolist())):
        fm = fkeys == k
        fb = flow[fm]
        tb = tick_arr[fm].tolist()
        row = {f: 0 for f in SUM_FIELDS}
        if len(fb):
            if rth_lo <= _min(k) < rth_hi:
                qr = Q.quote_rule_sides(fb, quotes, fallback_sides=tb)
                sides = [int(x) for x in qr["sides"]] if qr["method"] != "none" else tb
                row["qn"] = len(fb)
                row["qq"] = int(qr["n_quote_classified"])
                row["qm"] = int(qr["n_at_mid"])
                row["qu"] = int(qr["n_uncovered"])
            else:
                sides = tb
            sd = np.array(sides, dtype=int)
            sz = fb["size"].to_numpy(dtype=float)
            px = fb["price"].to_numpy(dtype=float)
            usd = sz * px
            buy, sell, uns = sd > 0, sd < 0, sd == 0
            row["bs"], row["ss"], row["zs"] = sz[buy].sum(), sz[sell].sum(), sz[uns].sum()
            row["bu"], row["su"], row["zu"] = usd[buy].sum(), usd[sell].sum(), usd[uns].sum()
            row["n"] = len(fb)
            blk = (sz >= darkpool.BLOCK_MIN_SHARES) | (usd >= darkpool.BLOCK_MIN_DOLLARS)
            row["kn"] = int(blk.sum())
            row["kbu"], row["ksu"], row["kzu"] = usd[blk & buy].sum(), usd[blk & sell].sum(), usd[blk & uns].sum()
            row["px"] = float(px[-1])
        vb = vol[vkeys == k]
        if len(vb):
            vsz = vb["size"].to_numpy(dtype=float)
            row["vs"] = vsz.sum()
            row["pv"] = (vsz * vb["price"].to_numpy(dtype=float)).sum()
        out[k] = {f: _clean(v) for f, v in row.items()}
    return out, new_carry


def _ensure_state(coll, day, symbol, source) -> None:
    """Create the day's doc at cursor TAPE_OPEN when absent (the tape_control._claim $setOnInsert pattern)."""
    now = _utcnow()
    try:
        coll.update_one({"_id": state_id(day, symbol, source)},
                        {"$setOnInsert": {"day": _day_s(day), "symbol": str(symbol).upper(), "source": source,
                                          "created_at": now, "updated_at": now, "cursor": _hm_s(TAPE_OPEN),
                                          "carry": None, "prev_close": None, "prev_close_day": None,
                                          "fails": {"n": 0, "last_at": None, "last_why": None}, "b": {}}},
                        upsert=True)
    except Exception as exc:                                     # noqa: BLE001
        if not _is_dup_key(exc):
            log.warning("qqq_flow: ensure %s failed: %s", symbol, exc)


def apply_hop(day, symbol, old_cursor, new_cursor, sums, carry, *, source="live") -> bool:
    """Compare-and-set on `cursor`: one update_one({_id, cursor: old}) that moves the cursor, the carry and $inc's the
    hop's buckets. False = lost (another pass already advanced it — the hop is dropped, never double counted) or the
    store failed. A bucket is written only by the hop that moves the cursor past it."""
    coll = _coll()
    if coll is None:
        return False
    st = {"cursor": _hm_s(new_cursor), "carry": carry, "updated_at": _utcnow()}
    inc: dict = {}
    for k, row in (sums or {}).items():
        for f in SUM_FIELDS:
            inc[f"b.{k}.{f}"] = row.get(f, 0)
        if row.get("px") is not None:
            st[f"b.{k}.px"] = row["px"]
    upd = {"$set": st}
    if inc:
        upd["$inc"] = inc
    try:
        res = coll.update_one({"_id": state_id(day, symbol, source), "cursor": _hm_s(old_cursor)}, upd)
        return int(getattr(res, "matched_count", 0) or 0) == 1
    except Exception as exc:                                     # noqa: BLE001
        log.warning("qqq_flow: apply %s failed: %s", symbol, exc)
        return False


def mark_fail(day, symbol, why, *, source="live") -> None:
    coll = _coll()
    if coll is None:
        return
    try:
        coll.update_one({"_id": state_id(day, symbol, source)},
                        {"$inc": {"fails.n": 1}, "$set": {"fails.last_at": _utcnow(), "fails.last_why": str(why)}})
    except Exception as exc:                                     # noqa: BLE001
        log.warning("qqq_flow: mark_fail %s failed: %s", symbol, exc)


def ensure_prev_close(day, symbol, *, source="live") -> None:
    """The adjusted daily bar of prev_market_day(day), once: `prev_close` is set only when the last bar dated before
    `day` IS that day (Rule #7), else it stays None."""
    from catalysts.medical.reaction import prev_market_day
    d = _as_date(day)
    pmd = prev_market_day(d)
    try:
        DD.clear_fetch_failed()
        df = DD._fetch_massive_minute(symbol, pmd, pmd, timespan="day", adjusted=True)
    except Exception as exc:                                     # noqa: BLE001
        log.warning("qqq_flow: prev close %s failed: %s", symbol, type(exc).__name__)
        return
    if df is None or not len(df) or "close" not in df.columns:
        return
    rows = []
    for ts, c in zip(df.index, df["close"]):
        # UTC calendar date = the trade date under both Massive day stamps (05:00 UTC to 12-04, 02:00 UTC from 12-07)
        t = ts.tz_localize("UTC") if getattr(ts, "tzinfo", None) is None else ts.tz_convert("UTC")
        bd = t.date()
        if bd < d:
            rows.append((bd, c))
    if not rows:
        return
    bd, c = rows[-1]
    c = _num(c)
    if bd != pmd or c is None or c <= 0:
        return
    coll = _coll()
    if coll is None:
        return
    try:
        coll.update_one({"_id": state_id(d, symbol, source)},
                        {"$set": {"prev_close": c, "prev_close_day": bd.isoformat()}})
    except Exception as exc:                                     # noqa: BLE001
        log.warning("qqq_flow: prev close write %s failed: %s", symbol, exc)


def reset_replay(day) -> int:
    """Delete ONLY that day's docs with source == "replay" (the filter is in the query) [C1]."""
    coll = _coll()
    if coll is None:
        return 0
    try:
        res = coll.delete_many({"day": _day_s(day), "source": "replay"})
        return int(getattr(res, "deleted_count", 0) or 0)
    except Exception as exc:                                     # noqa: BLE001
        log.warning("qqq_flow: reset_replay failed: %s", exc)
        return 0


def finish_pass(day, target, started_at, behind, failed, *, source="live", now=None, n_symbols=None) -> bool:
    """Write the pass marker — the LAST state write of a pass [C3]. Inserted when absent; otherwise moved only when
    its stored target is <= this target, so a slow older pass never moves it backward."""
    coll = _coll()
    if coll is None:
        return False
    mid = marker_id(day, source)
    tgt = _hm_s(target)
    body = {"kind": "pass", "day": _day_s(day), "source": source, "target": tgt,
            "started_at": started_at, "finished_at": now if now is not None else _utcnow(),
            "n_symbols": n_symbols, "behind": list(behind or []), "failed": list(failed or [])}
    try:
        res = coll.update_one({"_id": mid, "target": {"$lte": tgt}}, {"$set": body})
        if int(getattr(res, "matched_count", 0) or 0) == 1:
            return True
        if coll.find_one({"_id": mid}) is not None:
            return False
        coll.insert_one({"_id": mid, "created_at": _utcnow(), **body})
        return True
    except Exception as exc:                                     # noqa: BLE001
        if not _is_dup_key(exc):
            log.warning("qqq_flow: finish_pass failed: %s", exc)
        return False


def load_marker(day=None, *, source="live") -> Optional[dict]:
    """That day's marker of `source`; day None = the newest marker of that source."""
    coll = _coll()
    if coll is None:
        return None
    try:
        if day is not None:
            return coll.find_one({"_id": marker_id(day, source)})
        return coll.find_one({"kind": "pass", "source": source}, sort=[("day", -1)])
    except Exception as exc:                                     # noqa: BLE001
        log.warning("qqq_flow: load_marker failed: %s", exc)
        return None


def load_states(day, symbols, *, source="live") -> dict:
    coll = _coll()
    if coll is None:
        return {}
    ids = [state_id(day, s, source) for s in symbols]
    try:
        docs = list(coll.find({"_id": {"$in": ids}}))
    except Exception as exc:                                     # noqa: BLE001
        log.warning("qqq_flow: load_states failed: %s", exc)
        return {}
    return {str(d.get("symbol") or "").upper(): d for d in docs if d.get("source", "live") == source}


# ── the cron slot: a long rider DELAYS the next push pass (refix 2026-12-07) ──
# The cron container runs `["supercronic", "/app/crontab"]` (docker-compose.yml) WITHOUT `-overlapping`, so a run of
# the trade-flash-watch line still going at its next tick holds that tick back: supercronic logs "not starting: job
# is still running" and starts it late ("job took too long to run"), both seen in the cron log 12-02. The rider never
# overlaps the next pass; it delays it — and with it the trade flash, tape bursts and tape_control pushes. No hop
# STARTS past START_BY_SEC, but one in flight runs to its end (up to HOP_MAX_MIN of one symbol's tape + NBBO), so a
# pass ends by about START_BY_SEC + the longest single hop. P0 gate (spec §5.1): measure the longest single
# HOP_MAX_MIN catch-up hop at the open (`open_catchup_hop`, timed by `time_hop`), then `fits_slot(that)` must be True.
def open_catchup_hop() -> tuple:
    """("HH:MM", "HH:MM") — the heaviest hop a catch-up can take: HOP_MAX_MIN from the RTH open. PURE."""
    s = _min(Q.SESSION_START)
    return _hm_s(s), _hm_s(s + HOP_MAX_MIN)


def slot_overrun_s(longest_hop_s) -> Optional[float]:
    """START_BY_SEC + the longest single hop − BUCKET_SEC (the cron period). < 0 fits. None on a bad number. PURE."""
    v = _num(longest_hop_s)
    if v is None or not math.isfinite(v) or v < 0:
        return None
    return float(START_BY_SEC + v - BUCKET_SEC)


def fits_slot(longest_hop_s) -> bool:
    """The P0 gate: START_BY_SEC + longest hop < BUCKET_SEC. A missing, negative or non-finite number never passes."""
    o = slot_overrun_s(longest_hop_s)
    return o is not None and o < 0


def time_hop(symbol, day, start_hm, end_hm) -> dict:
    """P0 probe: wall seconds of ONE hop as `run_pass` runs it — `pull_hop` (its one re-pull included) then
    `side_and_sum` — with NO Mongo read or write. {"symbol", "start", "end", "ok", "why", "sec", "trades", "quotes",
    "retried"}; `sec` is recorded on a failed pull too."""
    sym = str(symbol).upper()
    t0 = _mono()
    res = pull_hop(sym, day, start_hm, end_hm)
    why = res.get("why")
    if res.get("ok"):
        try:
            side_and_sum(res.get("trades"), res.get("quotes"), None, day)
        except ValueError:
            why = "non_finite"
    t, q = res.get("trades"), res.get("quotes")
    return {"symbol": sym, "start": _hm_s(start_hm), "end": _hm_s(end_hm),
            "ok": bool(res.get("ok")) and why is None, "why": why, "sec": round(_mono() - t0, 3),
            "trades": 0 if t is None else int(len(t)), "quotes": 0 if q is None else int(len(q)),
            "retried": bool(res.get("retried"))}


# ── the pass ─────────────────────────────────────────────────────────────────
def run_pass(*, now=None, started=None, dry_run=False, final=False, source="live") -> dict:
    """One incremental pass (spec §3.3 steps 1–13, in that order). Never pulls before the "no mongo" check."""
    t_mono = _mono()
    clock_given = now is not None
    now = _as_et(now)
    from market_hours import gate
    why = gate.closed_reason(now)                                             # 1
    if why:
        return {"ran": False, "reason": why}
    if dry_run:                                                               # 2
        return {"ran": False, "reason": "dry_run"}
    if started is not None and not final and t_mono - started > START_BY_SEC:
        return {"ran": False, "reason": "late start"}
    if _coll() is None:                                                       # 3
        return {"ran": False, "reason": "no mongo"}
    if source not in SOURCES:
        return {"ran": False, "reason": "unknown source"}
    day = now.date()
    if source == "replay":                                                    # 4
        if not clock_given:
            return {"ran": False, "reason": "replay needs a clock"}
        final = True
        reset_replay(day)
    t0 = started if (started is not None and source == "live") else t_mono

    def over() -> bool:
        return not final and _mono() - t0 > START_BY_SEC

    from . import qqq_basket as QB
    basket = QB.basket_for(day, allow_fetch=(source == "live"))               # 5
    symbols = symbols_for(basket)
    weight = {str(r.get("symbol") or "").upper(): (_num(r.get("weight_pct")) or 0.0)
              for r in (basket or {}).get("names") or []}
    weight[symbols[0]] = float("inf")
    target = target_hm(now)                                                   # 6
    tgt_s, tgt_m = _hm_s(target), _min(target)
    started_at = now.astimezone(timezone.utc)

    coll = _coll()
    for sym in symbols:
        _ensure_state(coll, day, sym, source)
    states = load_states(day, symbols, source=source)
    pend: dict = {}
    failed: list = []
    for sym in symbols:
        doc = states.get(sym)
        if doc is None:
            failed.append(sym)
            continue
        pend[sym] = {"cursor": _hm_s(doc.get("cursor") or TAPE_OPEN), "carry": doc.get("carry"),
                     "fine": ((doc.get("fails") or {}).get("last_why") == "truncated")}

    hops = retried = 0
    active = [s for s in pend if pend[s]["cursor"] < tgt_s]
    stopped = False
    while active and not stopped:
        active.sort(key=lambda s: (pend[s]["cursor"], -weight.get(s, 0.0), s))
        nxt = []
        for sym in active:
            if over():
                stopped = True
                break
            st = pend[sym]
            cur = st["cursor"]
            end = min(tgt_m, _min(cur) + HOP_MAX_MIN)
            res = pull_hop(sym, day, cur, _hm(end), fine=st["fine"])          # 7
            hops += 1
            retried += 1 if res.get("retried") else 0
            if not res.get("ok"):
                mark_fail(day, sym, res.get("why") or "fetch_failed", source=source)
                failed.append(sym)
                continue
            try:
                sums, carry = side_and_sum(res.get("trades"), res.get("quotes"), st["carry"], day)   # 8
            except ValueError:
                mark_fail(day, sym, "non_finite", source=source)
                failed.append(sym)
                continue
            new_cur = _hm_s(end)
            if apply_hop(day, sym, cur, new_cur, sums, carry, source=source):  # 9
                st["cursor"], st["carry"] = new_cur, carry
            else:
                doc = load_states(day, [sym], source=source).get(sym) or {}
                re_cur = doc.get("cursor")
                if not re_cur or _hm_s(re_cur) <= cur:
                    failed.append(sym)
                    continue
                st["cursor"], st["carry"] = _hm_s(re_cur), doc.get("carry")   # lost: another LINE's pass moved it
            if st["cursor"] < tgt_s:
                nxt.append(sym)
        active = nxt

    states = load_states(day, symbols, source=source)
    for sym in symbols:                                                       # 10
        doc = states.get(sym)
        if doc is not None and doc.get("prev_close") is None and not over():
            ensure_prev_close(day, sym, source=source)
    states = load_states(day, symbols, source=source)
    behind = [s for s in symbols if _hm_s((states.get(s) or {}).get("cursor") or TAPE_OPEN) < tgt_s]
    elapsed = _mono() - t_mono
    finish_pass(day, tgt_s, started_at, behind, sorted(set(failed)), source=source,           # 11
                now=started_at + timedelta(seconds=elapsed), n_symbols=len(symbols))

    slots: list = []
    try:                                                                      # 12
        from . import qqq_flow_ledger as QL
        slots = list(QL.write_slots(day, now, basket, states, source=source) or [])
    except Exception as exc:                                                  # noqa: BLE001
        log.warning("qqq_flow: ledger write failed: %s", exc)
    return {"ran": True, "day": day.isoformat(), "source": source, "target": tgt_s, "hops": hops,   # 13
            "retried": retried, "failed": sorted(set(failed)), "behind": behind, "slots_written": slots,
            "elapsed_s": round(_mono() - t_mono, 1)}


# ── clock views (PURE) [C3, C8] ──────────────────────────────────────────────
def in_rider_window(now_et) -> bool:
    """A market day AND RIDER_FIRST_HM <= now <= RIDER_LAST_HM + STALE_SEC."""
    n = _as_et(now_et)
    if not _is_market_day(n.date()):
        return False
    t = _sec_of_day(n)
    return _min(RIDER_FIRST_HM) * 60 <= t <= _min(RIDER_LAST_HM) * 60 + STALE_SEC


def _first_pass(n: datetime) -> datetime:
    return datetime(n.year, n.month, n.day, RIDER_FIRST_HM[0], RIDER_FIRST_HM[1], tzinfo=ET)


def is_stale(now_et, marker: Optional[dict]) -> bool:
    """No pass finished for STALE_SEC while passes were due. Never before 09:17, after 16:12, on a closed day."""
    if not in_rider_window(now_et):
        return False
    n = _as_et(now_et)
    first = _first_pass(n)
    ref = first
    if marker and str(marker.get("day")) == n.date().isoformat():
        f = _as_utc(marker.get("finished_at"))
        if f is not None:
            ref = f
    return (n - max(ref, first)).total_seconds() > STALE_SEC


def refresh_after(now_et, marker: Optional[dict]) -> int:
    """Seconds until the FE should ask again: just after the next pass is due; SETTLE_SEC while it is merely late."""
    if not marker or not in_rider_window(now_et):
        return BUCKET_SEC
    f = _as_utc(marker.get("finished_at"))
    if f is None:
        return BUCKET_SEC
    age = (_as_et(now_et) - f).total_seconds()
    if age > STALE_SEC:
        return BUCKET_SEC
    return int(min(BUCKET_SEC, max(SETTLE_SEC, BUCKET_SEC + SETTLE_SEC - age)))


def view_for(now_et, marker: Optional[dict]) -> dict:
    """{"state", "stale", "refresh_s", "pass": {"target", "finished_at"}}. PURE."""
    n = _as_et(now_et)
    today = n.date()
    if not marker:
        state = READ_STATES[3]
    elif str(marker.get("day")) != today.isoformat() or not _is_market_day(today):
        state = READ_STATES[2]
    elif _sec_of_day(n) > _min(RIDER_LAST_HM) * 60 + STALE_SEC:
        state = READ_STATES[1]
    else:
        state = READ_STATES[0]
    p = None
    if marker:
        f = _as_utc(marker.get("finished_at"))
        p = {"target": marker.get("target"), "finished_at": f.isoformat() if f else None}
    return {"state": state, "stale": is_stale(n, marker), "refresh_s": refresh_after(n, marker), "pass": p}


# ── the read (PURE) ──────────────────────────────────────────────────────────
def _control(delta, late_delta, pct, n) -> Optional[dict]:
    """The ONLY door to tape.control_read, which raises on NaN / None / inf [C7]: any argument _num reads as None →
    None and control_read is NOT called."""
    vals = [_num(delta), _num(late_delta), _num(pct), _num(n)]
    if any(v is None for v in vals):
        return None
    d, ld, p, nn = vals
    return tape.control_read(d, ld, p, tape.LATE_WINDOW_MIN, n_trades=int(nn))


def read_word(control: Optional[dict], n_trades: int) -> str:
    """The house SIGN rule, no dead band: session and the last LATE_WINDOW_MIN must agree, else mixed."""
    buyers, sellers = tape.CONTROL_WORDS[0], tape.CONTROL_WORDS[1]
    if control is None:
        return READ_WORDS[4]
    if not n_trades:
        return READ_WORDS[3]
    s, l_ = control.get("session"), control.get("late")
    if s == l_ == buyers:
        return READ_WORDS[0]
    if s == l_ == sellers:
        return READ_WORDS[1]
    return READ_WORDS[2]


def _r2(v):
    f = _num(v)
    return None if f is None else round(f, 2)


def _r0(v):
    f = _num(v)
    return None if f is None else int(round(f))


def _pct_s(v) -> str:
    f = _num(v)
    return DASH if f is None else f"{f:.1f}"


def _signed2(v) -> str:
    f = _num(v)
    return DASH if f is None else f"{f:+.2f}".replace("-", tape.MINUS_SIGN)


def _empty_row(sym, group, weight_pct, w, state, behind_s=None) -> dict:
    r = {k: None for k in NAME_KEYS}
    r.update({"symbol": sym, "group": group, "weight_pct": _r2(weight_pct), "w": w, "state": state,
              "behind_s": behind_s, "word": READ_WORDS[4]})
    return r


def _bad(buckets: dict) -> bool:
    for row in buckets.values():
        if not isinstance(row, dict):
            return True
        for v in row.values():
            if _num(v) is None:
                return True
    return False


def _sym_row(sym, group, weight_pct, w, doc, as_of_m: int) -> dict:
    """One symbol's row over its buckets < as_of (and its late buckets). PURE."""
    if doc is None:
        return _empty_row(sym, group, weight_pct, w, NAME_STATES[2])
    allb = doc.get("b") if isinstance(doc.get("b"), dict) else {}
    held = {k: v for k, v in allb.items() if _min(k) < as_of_m}
    if _bad(held):
        return _empty_row(sym, group, weight_pct, w, NAME_STATES[4])
    cur = doc.get("cursor")
    cur_m = _min(cur) if cur else _min(TAPE_OPEN)
    if cur_m < as_of_m:
        return _empty_row(sym, group, weight_pct, w, NAME_STATES[1], behind_s=(as_of_m - cur_m) * 60)
    late_m = as_of_m - tape.LATE_WINDOW_MIN
    tot = {f: 0.0 for f in SUM_FIELDS}
    late = {f: 0.0 for f in ("bs", "ss", "zs")}
    price = None
    for k in sorted(held):
        row = held[k]
        for f in SUM_FIELDS:
            tot[f] += float(row.get(f) or 0)
        if _min(k) >= late_m:
            for f in late:
                late[f] += float(row.get(f) or 0)
        if row.get("px") is not None and float(row.get("n") or 0) > 0:
            price = float(row["px"])
    n = int(tot["n"])
    delta = tot["bs"] - tot["ss"]
    vol = tot["bs"] + tot["ss"] + tot["zs"]
    late_delta = late["bs"] - late["ss"]
    late_vol = late["bs"] + late["ss"] + late["zs"]
    delta_pct = 100.0 * delta / vol if vol else None
    late_pct = 100.0 * late_delta / late_vol if late_vol else 0.0
    control = _control(delta, late_delta, delta_pct if delta_pct is not None else 0.0, n)
    word = read_word(control, n)
    vwap = tot["pv"] / tot["vs"] if tot["vs"] else None
    prev_close = _num(doc.get("prev_close"))
    vs_vwap = 100.0 * (price - vwap) / vwap if (price is not None and vwap) else None
    vs_prev = 100.0 * (price - prev_close) / prev_close if (price is not None and prev_close) else None
    cov = 100.0 * (tot["qn"] - tot["qu"]) / tot["qn"] if tot["qn"] else None
    method = "tick" if cov is None else ("quote" if cov >= Q.MIN_USEFUL_COVERAGE_PCT else "mixed")
    r = {
        "symbol": sym, "group": group, "weight_pct": _r2(weight_pct), "w": w, "contrib": None,
        "state": NAME_STATES[0] if (n > 0 and delta_pct is not None) else NAME_STATES[3], "behind_s": None,
        "word": word,
        "session": (control or {}).get("session"), "late": (control or {}).get("late"),
        "buy_usd": _r0(tot["bu"]), "sell_usd": _r0(tot["su"]), "delta_usd": _r0(tot["bu"] - tot["su"]),
        "delta_sh": _r0(delta), "volume_sh": _r0(vol), "delta_pct": _r2(delta_pct), "late_delta_sh": _r0(late_delta),
        "blocks": {"n": int(tot["kn"]), "buy_usd": _r0(tot["kbu"]), "sell_usd": _r0(tot["ksu"]),
                   "net_usd": _r0(tot["kbu"] - tot["ksu"]), "unsided_usd": _r0(tot["kzu"])},
        "price": _r2(price), "vwap": _r2(vwap), "vs_vwap_pct": _r2(vs_vwap),
        "above_vwap": (price > vwap) if (price is not None and vwap) else None,
        "prev_close": _r2(prev_close), "vs_prev_close_pct": _r2(vs_prev),
        "coverage_pct": _r2(cov), "method": method,
    }
    r["_n"], r["_dp"], r["_ldp"] = n, delta_pct, late_pct
    r["_above_prev"] = (price > prev_close) if (price is not None and prev_close) else None
    return r


def _aggregate(rows: list) -> dict:
    """Index-weighted read over the rows whose state is ok; weights restated over those rows. PURE."""
    ok = [r for r in rows if r["state"] == NAME_STATES[0]]
    wsum = sum(float(r["weight_pct"] or 0) for r in ok)
    out = {"n": len(rows), "n_ok": len(ok), "weight_pct": _r2(sum(float(r["weight_pct"] or 0) for r in rows)),
           "weight_ok_pct": _r2(wsum)}
    if not ok or wsum <= 0:
        out.update({"word": READ_WORDS[4], "session": None, "late": None, "turning": None,
                    "weighted_delta_pct": None, "late_weighted_delta_pct": None, "buy_usd": None, "sell_usd": None,
                    "delta_usd": None, "blocks": None, "breadth": _breadth([], {}), "contrib": {}})
        return out
    w_ok = {r["symbol"]: float(r["weight_pct"] or 0) / wsum for r in ok}
    contrib = {r["symbol"]: w_ok[r["symbol"]] * r["_dp"] for r in ok}
    wdp = sum(contrib.values())
    lwdp = sum(w_ok[r["symbol"]] * r["_ldp"] for r in ok)
    n_tr = sum(r["_n"] for r in ok)
    control = _control(wdp, lwdp, wdp, n_tr)
    out.update({
        "word": read_word(control, n_tr), "session": (control or {}).get("session"),
        "late": (control or {}).get("late"), "turning": (control or {}).get("turning"),
        "weighted_delta_pct": _r2(wdp), "late_weighted_delta_pct": _r2(lwdp),
        "buy_usd": _r0(sum(r["buy_usd"] or 0 for r in ok)), "sell_usd": _r0(sum(r["sell_usd"] or 0 for r in ok)),
        "delta_usd": _r0(sum(r["delta_usd"] or 0 for r in ok)),
        "blocks": {k: _r0(sum((r["blocks"] or {}).get(k) or 0 for r in ok))
                   for k in ("n", "buy_usd", "sell_usd", "net_usd", "unsided_usd")},
        "breadth": _breadth(ok, w_ok), "contrib": contrib,
    })
    return out


def _breadth(ok: list, w_ok: dict) -> dict:
    pos = [r for r in ok if (r["delta_sh"] or 0) > 0]
    neg = [r for r in ok if (r["delta_sh"] or 0) < 0]
    above = [r for r in ok if r["above_vwap"] is True]
    both = [r for r in pos if r["above_vwap"] is True]
    b = {"n_pos": len(pos), "n_neg": len(neg), "n_flat": len(ok) - len(pos) - len(neg),
         "weight_pos_pct": _r2(100.0 * sum(w_ok[r["symbol"]] for r in pos)) if ok else None,
         "n_above_vwap": len(above),
         "weight_above_vwap_pct": _r2(100.0 * sum(w_ok[r["symbol"]] for r in above)) if ok else None,
         "n_both": len(both), "weight_both_pct": _r2(100.0 * sum(w_ok[r["symbol"]] for r in both)) if ok else None,
         "n_above_prev_close": sum(1 for r in ok if r.get("_above_prev") is True)}
    b["text"] = (f"{b['n_pos']} of {len(ok)} net bought ({_pct_s(b['weight_pos_pct'])}% of basket weight) · "
                 f"{b['n_above_vwap']} above VWAP ({_pct_s(b['weight_above_vwap_pct'])}%)")
    return b


def _movers(rows: list, contrib: dict, sign: int) -> list:
    picked = [r for r in rows if r["symbol"] in contrib and (contrib[r["symbol"]] * sign) > 0]
    picked.sort(key=lambda r: (-sign * contrib[r["symbol"]], -float(r["weight_pct"] or 0), r["symbol"]))
    return [{"symbol": r["symbol"], "group": r["group"], "weight_pct": r["weight_pct"],
             "contrib": _r2(contrib[r["symbol"]]), "delta_pct": r["delta_pct"], "word": r["word"]}
            for r in picked[:3]]


def _session_word(n: Optional[datetime], day: date, as_of_m: int) -> str:
    rth_lo, rth_hi = _rth_span(day)
    pre, rth, ah = GWC.VWAP_SESSIONS
    if n is not None:
        if not _is_market_day(n.date()):
            return "closed"
        m = n.hour * 60 + n.minute
    else:
        m = as_of_m
    if m < _min(TAPE_OPEN) or m >= _min(TAPE_END_HM):
        return "closed"
    if m < rth_lo:
        return pre
    if m < rth_hi:
        return rth
    return ah


def _fine_print(weights_text: Optional[str]) -> list:
    lines = [
        "UNMEASURED: order flow leads by seconds to about a minute; no study shows it calls the day.",
        "Display only. No push, alert, gate, sort, size or lane reads this.",
        f"Tape = Massive trades + NBBO from {_hm_s(TAPE_OPEN)} ET. {_hm_s(Q.SESSION_START)}–close prints are "
        f"sided at the bid / ask; earlier and later prints by the tick rule.",
        f"Word = sign of the index-weighted delta; session and last {tape.LATE_WINDOW_MIN} min must agree, else "
        f"mixed. Any non-zero delta has a sign — there is no dead band.",
        f"As of = the last finished {BUCKET_SEC // 60}-minute pass, so the read always trails the tape by a few "
        f"minutes.",
        f"Blocks = prints of {darkpool.BLOCK_MIN_SHARES:,}+ shares or ${darkpool.BLOCK_MIN_DOLLARS:,.0f}+.",
        "Auction crosses are never sided.",
    ]
    if weights_text:
        lines.append(weights_text)
    return lines


def _chip(state: str, stale: bool, passed_today: bool, day: Optional[date], as_of: Optional[str],
          basket: dict, agreement: dict) -> dict:
    word = basket.get("word") or READ_WORDS[4]
    tone = TONES.get(word, "none")
    head = f"{MARK} QQQ flow · "
    if state == READ_STATES[3]:
        return {"mark": MARK, "word": READ_WORDS[4], "tone": "none", "text": head + "no read yet"}
    if stale:
        text = head + (f"stale since {as_of}" if passed_today else "stale — no pass today")
        return {"mark": MARK, "word": word, "tone": "stale", "text": text}
    if state == READ_STATES[2]:
        return {"mark": MARK, "word": word, "tone": tone,
                "text": head + f"last {day:%a %m-%d} {as_of} · {word}"}
    if not basket.get("n_ok"):
        return {"mark": MARK, "word": word, "tone": "none", "text": head + f"no read — tape behind · {as_of}"}
    tail = f"{basket['breadth']['n_pos']}/{basket['n_ok']} · {agreement['text']} · unmeasured"
    if state == READ_STATES[1]:
        return {"mark": MARK, "word": word, "tone": tone, "text": head + f"last pass {as_of} · {word} · {tail}"}
    return {"mark": MARK, "word": word, "tone": tone, "text": head + f"{word} · {tail} · {as_of}"}


def _book(book_fn, day, as_of) -> dict:
    """The dormant IBKR seam [§3.9]: while QQQ_FLOW_BOOK_LEG is False, `book_fn` is NEVER called."""
    if not QQQ_FLOW_BOOK_LEG or book_fn is None:
        return dict(BOOK_OFF)
    try:
        b = book_fn(day, as_of)
        return b if isinstance(b, dict) else dict(BOOK_OFF)
    except Exception:                                            # noqa: BLE001
        return dict(BOOK_OFF)


def _public(r: dict) -> dict:
    return {k: r.get(k) for k in NAME_KEYS}


def build_read(day, as_of_hm, basket, states, *, now=None, view=None, book_fn=None) -> dict:
    """The served read over buckets < as_of (spec §3.4–§3.5). PURE (no Mongo, no REST)."""
    from . import qqq_basket as QB
    d = _as_date(day)
    as_of = _hm_s(as_of_hm)
    as_of_m = _min(as_of)
    n = _as_et(now) if now is not None else None
    view = view or {"state": READ_STATES[0], "stale": False, "refresh_s": BUCKET_SEC, "pass": None}
    basket = basket or {}
    states = states or {}

    rows = []
    for nm in sorted(basket.get("names") or [],
                     key=lambda r: (-(_num(r.get("weight_pct")) or 0.0), str(r.get("symbol")))):
        sym = str(nm.get("symbol") or "").upper()
        rows.append(_sym_row(sym, nm.get("group"), nm.get("weight_pct"), _r2(nm.get("w")) if nm.get("w") is not None
                             else None, states.get(sym), as_of_m))
    idx = QB.INDEX_SYMBOL
    qrow = _sym_row(idx, None, None, None, states.get(idx), as_of_m)

    agg = _aggregate(rows)
    contrib = agg.pop("contrib")
    for r in rows:
        if r["symbol"] in contrib:
            r["contrib"] = _r2(contrib[r["symbol"]])
    if agg["n_ok"]:
        text = (f"Basket ({agg['n_ok']} of {agg['n']}, {_pct_s(agg['weight_ok_pct'])}% of QQQ): {agg['word']} · "
                f"weighted delta {_signed2(agg['weighted_delta_pct'])}% of volume · last {tape.LATE_WINDOW_MIN} min "
                f"{_signed2(agg['late_weighted_delta_pct'])}%")
    else:
        text = f"Basket (0 of {agg['n']}): no read — tape behind"
    basket_out = {**agg, "leaders": _movers(rows, contrib, 1), "laggards": _movers(rows, contrib, -1), "text": text}
    basket_out = {k: basket_out.get(k) for k in (
        "word", "session", "late", "turning", "weighted_delta_pct", "late_weighted_delta_pct", "n", "n_ok",
        "weight_pct", "weight_ok_pct", "buy_usd", "sell_usd", "delta_usd", "blocks", "breadth", "leaders",
        "laggards", "text")}

    groups_meta = basket.get("groups") or {}
    groups = []
    for key in QB.GROUP_SHOW:
        meta = groups_meta.get(key) or {}
        g_rows = [r for r in rows if r["group"] == key]
        ga = _aggregate(g_rows)
        ga.pop("contrib")
        label = meta.get("label") or QB.GROUP_LABELS.get(key, key)
        groups.append({"key": key, "label": label, "n": ga["n"], "n_ok": ga["n_ok"],
                       "weight_pct": _r2(meta.get("weight_pct")) if meta.get("weight_pct") is not None
                       else ga["weight_pct"],
                       "word": ga["word"], "weighted_delta_pct": ga["weighted_delta_pct"],
                       "late_weighted_delta_pct": ga["late_weighted_delta_pct"], "delta_usd": ga["delta_usd"],
                       "breadth": ga["breadth"],
                       "text": f"{label}: {ga['word']} · weighted delta {_signed2(ga['weighted_delta_pct'])}% "
                               f"({ga['n_ok']} of {ga['n']})"})
    gw = {g["key"]: g["word"] for g in groups}
    split = {"platforms": gw.get("platforms"), "chips": gw.get("chips"),
             "text": f"{SPLIT_LABELS['chips']} {gw.get('chips') or READ_WORDS[4]} · "
                     f"{SPLIT_LABELS['platforms']} {gw.get('platforms') or READ_WORDS[4]}"}

    bw, qw = basket_out["word"], qrow["word"]
    controls = READ_WORDS[:2]
    if bw == qw and bw in controls:
        agst = "agree"
    elif bw in controls and qw in controls:
        agst = "disagree"
    else:
        agst = "unclear"
    agreement = {"state": agst, "text": AGREEMENT_TEXT[agst]}

    gap_rows = [r for r in rows if r["state"] not in (NAME_STATES[0], NAME_STATES[3])]
    behind_vals = [r["behind_s"] for r in gap_rows if r["behind_s"] is not None]
    wtot = sum(float(r["weight_pct"] or 0) for r in rows)
    wgap = _r2(100.0 * sum(float(r["weight_pct"] or 0) for r in gap_rows) / wtot) if (gap_rows and wtot) else None
    gaps = {"n_behind": len(gap_rows), "names": [r["symbol"] for r in gap_rows],
            "max_behind_s": max(behind_vals) if behind_vals else None, "weight_behind_pct": wgap, "text": None}
    if gap_rows:
        mx = f" (max {gaps['max_behind_s']} s)" if gaps["max_behind_s"] is not None else ""
        gaps["text"] = (f"{len(gap_rows)} left out — tape behind{mx}: {', '.join(gaps['names'])} · "
                        f"{_pct_s(wgap)}% of basket weight")

    weights = {k: basket.get(k) for k in ("as_of", "source", "note", "fresh", "lookahead", "sessions_old", "n",
                                          "covered_weight_pct", "left_out", "text")}
    state = view.get("state") or READ_STATES[0]
    stale = bool(view.get("stale"))
    passed_today = n is not None and d == n.date()
    chip = _chip(state, stale, passed_today, d, as_of, basket_out, agreement)
    as_of_dt = datetime(d.year, d.month, d.day, as_of_m // 60, as_of_m % 60, tzinfo=ET)
    return {
        "ok": True, "kind": KIND, "rule_rev": RULE_REV, "label": LABEL, "state": state, "day": d.isoformat(),
        "as_of": as_of, "as_of_iso": as_of_dt.isoformat(), "served_at": n.isoformat() if n is not None else None,
        "session": _session_word(n, d, as_of_m), "stale": stale,
        "refresh_s": int(view.get("refresh_s") or BUCKET_SEC), "pass": view.get("pass"),
        "chip": chip, "basket": basket_out, "groups": groups, "split": split, "qqq": _public(qrow),
        "agreement": agreement, "names": [_public(r) for r in rows], "gaps": gaps, "weights": weights,
        "book": _book(book_fn, d, as_of), "fine_print": _fine_print(weights.get("text")),
    }


def empty_read(now=None) -> dict:
    """The "no_data" payload — the same PAYLOAD_KEYS, no number."""
    n = _as_et(now) if now is not None else None
    basket = {"word": READ_WORDS[4], "session": None, "late": None, "turning": None, "weighted_delta_pct": None,
              "late_weighted_delta_pct": None, "n": 0, "n_ok": 0, "weight_pct": None, "weight_ok_pct": None,
              "buy_usd": None, "sell_usd": None, "delta_usd": None, "blocks": None, "breadth": _breadth([], {}),
              "leaders": [], "laggards": [], "text": None}
    agreement = {"state": "unclear", "text": AGREEMENT_TEXT["unclear"]}
    return {
        "ok": True, "kind": KIND, "rule_rev": RULE_REV, "label": LABEL, "state": READ_STATES[3], "day": None,
        "as_of": None, "as_of_iso": None, "served_at": n.isoformat() if n is not None else None,
        "session": _session_word(n, n.date(), 0) if n is not None else None, "stale": False,
        "refresh_s": BUCKET_SEC, "pass": None,
        "chip": _chip(READ_STATES[3], False, False, None, None, basket, agreement),
        "basket": basket, "groups": [],
        "split": {"platforms": None, "chips": None, "text": None}, "qqq": None, "agreement": agreement,
        "names": [], "gaps": {"n_behind": 0, "names": [], "max_behind_s": None, "weight_behind_pct": None,
                              "text": None},
        "weights": {k: None for k in ("as_of", "source", "note", "fresh", "lookahead", "sessions_old", "n",
                                      "covered_weight_pct", "left_out", "text")},
        "book": dict(BOOK_OFF), "fine_print": _fine_print(None),
    }


def latest_read(now=None) -> dict:
    """What the API serves: the newest LIVE marker decides the day and as_of; Mongo reads only — no REST, no write."""
    n = _as_et(now)
    marker = load_marker(None, source="live")
    if not marker:
        return empty_read(n)
    from . import qqq_basket as QB
    day = marker.get("day")
    basket = QB.basket_for(_as_date(day), allow_fetch=False)
    states = load_states(day, symbols_for(basket), source="live")
    return build_read(day, marker.get("target"), basket, states, now=n, view=view_for(n, marker))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    log.info("QQQ-FLOW pass: %s", run_pass())
