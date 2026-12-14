"""🚦 QQQ flow — the forward ledger (spec qqqflow rev 2 §3.6, be-ledger, 2026-12-07).

Ajay 2026-12-07, verbatim: "Also can you tell where the order book is moving to? today is it going to be bullish
toward to qqq or bearish? bake this automation please" · "But QQQ is based on tech you need to look at major AI and
Chip and tech related to stocks to constitute that".

🔴 OUTSIDE Gajjala's playbook. Owner-only, DISPLAY ONLY, UNMEASURED: no push, alert, gate, sort, size or lane reads
anything here. This module is the read's own record — it grades itself so nobody has to assume it works.

  1. WRITE  — at fixed slots (SLOTS) the engine's point-in-time read is stored once per day: live rows with
              `$setOnInsert` (never rewritten), replay rows REPLACED by a re-run; live and replay are never pooled.
  2. GRADE  — after the bell + GRADE_SETTLE_SEC, from QQQ's first minute bar at or after the moment the read existed
              (`available_at`), to that day's official close and to the next session's open (QQQ daily bars).
  3. ACCURACY — per slot × arm × horizon, the day is the unit: hit rate with a Wilson interval and `k_needed`, the
              mean signed move with the house day bootstrap (`scripts.gajjala_study.cluster_ci`, imported lazily),
              a shuffled-days placebo, the always-buyers rate, and the gap to two price-only arms (`edge`). ONE cell
              (PRIMARY_CELL) was named beforehand; no verdict word is served.

The engine (`orderflow.qqq_flow`) and this module never import each other at module level: every engine name used
here is read through `_qf()` at call time.
"""
from __future__ import annotations

import copy
import logging
import math
import os
import random
from datetime import date, datetime, time as dtime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

import pandas as pd

from catalysts.medical.reaction import is_market_day, next_market_day, rth_close_time
from chart_maps.gajjala import constants as GC
from daytrading.data import ET_AFTERHOURS_CLOSE

from . import quotes

log = logging.getLogger("orderflow.qqq_flow_ledger")

ET = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")

COLLECTION = "qqq_flow_reads"            # no TTL: the record is kept
SLOTS = ("09:25", "10:00", "15:30")      # HIS CALL (proposed). Each must be a 5-minute mark (asserted at import).
TAPE_ARMS = ("basket", "qqq")
CONTROL_ARMS = ("price", "vwap")         # [C5] free arms that read NO tape — what price alone would have called
ARMS = TAPE_ARMS + CONTROL_ARMS
HORIZONS = ("close", "next_open")
SOURCES = ("live", "replay")
PRIMARY_CELL = ("10:00", "basket", "close")   # HIS CALL (proposed) [C6] — the ONE cell the record is read on
GRADE_STATES = ("pending", "graded", "late", "no_entry")
GRADE_SETTLE_SEC = GC.STALE_AFTER_SEC    # 900 [C10] — a daily bar is read no sooner than this after its bell
MIN_GRADED = 20                          # typed copy of scripts.gajjala_study.MIN_CLUSTERS — a test pins it
PLACEBO_DRAWS = 2000                     # typed copy of scripts.gajjala_study.BOOT_DRAWS — pinned
PLACEBO_SEED = 20261013                  # typed copy of scripts.gajjala_study.BOOT_SEED — pinned
WILSON_Z = 1.96                          # the default of scripts.promo_tag_study.wilson — pinned
TOO_FEW = "n={n}, too few to judge"
ROW_KEYS = ("_id", "day", "slot", "source", "rule_rev", "recorded_at", "available_at", "weights", "basket_n", "n_ok",
            "weight_ok_pct", "names_behind", "basket", "groups", "qqq", "agreement", "names", "grade")
N_CELLS = len(SLOTS) * len(ARMS) * len(HORIZONS)
RECENT_N = 10                            # rows shown in `recent` (display only)
_NAME_OK = ("ok", "no_prints")           # the engine's NAME_STATES that are not a gap (§3.4 `gaps`)
_TERMINAL = ("graded", "late", "no_entry")


def _assert_config(slots=SLOTS, primary=PRIMARY_CELL, bucket_sec: int = GC.PASS_CADENCE_SEC) -> None:
    """Import-time checks (an explicit raise, so `python -O` cannot strip them)."""
    for s in slots:
        h, m = _hm(s)
        if not (0 <= h < 24 and 0 <= m < 60) or (h * 3600 + m * 60) % bucket_sec:
            raise AssertionError(f"slot {s} is not on the {bucket_sec // 60}-minute grid")
    if tuple(primary) not in {(s, a, h) for s in slots for a in TAPE_ARMS for h in HORIZONS}:
        raise AssertionError(f"PRIMARY_CELL {primary} is not in SLOTS x TAPE_ARMS x HORIZONS")


def _hm(s) -> tuple:
    if isinstance(s, tuple):
        return int(s[0]), int(s[1])
    h, m = str(s).split(":")[:2]
    return int(h), int(m)


_assert_config()


# ── seams ────────────────────────────────────────────────────────────────────
def _qf():
    """The engine, read lazily (the two modules never import each other at module level)."""
    from . import qqq_flow
    return qqq_flow


def _call_words() -> dict:
    """The engine's two control words (READ_WORDS[0:2]) → +1 / −1; every other word is no call."""
    words = _qf().READ_WORDS
    return {words[0]: 1, words[1]: -1}


def _index_symbol() -> str:
    from . import qqq_basket
    return qqq_basket.INDEX_SYMBOL


def _coll():
    """The ledger collection, or None (the house "no mongo" path — the hermetic suite refuses MongoClient)."""
    try:
        from pymongo import MongoClient
        url = os.getenv("MONGO_URL", "mongodb://localhost:27017")
        c = MongoClient(url, serverSelectionTimeoutMS=2000)
        c.admin.command("ping")
        return c[os.getenv("MONGO_DB", "cheetah")][COLLECTION]
    except Exception:
        return None


def _now_et() -> datetime:
    """The write / grade clock (tests replace it)."""
    return datetime.now(ET)


# ── small pure helpers ───────────────────────────────────────────────────────
def _num(v) -> Optional[float]:
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _r(v, nd: int) -> Optional[float]:
    f = _num(v)
    return None if f is None else round(f, nd)


def _as_date(d) -> Optional[date]:
    if isinstance(d, datetime):
        return d.astimezone(ET).date() if d.tzinfo else d.date()
    if isinstance(d, date):
        return d
    try:
        return date.fromisoformat(str(d)[:10])
    except Exception:
        return None


def _et(dt) -> Optional[datetime]:
    """An aware ET datetime from a datetime (naive = ET) or an ISO string."""
    if dt is None:
        return None
    if isinstance(dt, str):
        try:
            dt = datetime.fromisoformat(dt)
        except ValueError:
            return None
    if not isinstance(dt, datetime):
        return None
    return dt.replace(tzinfo=ET) if dt.tzinfo is None else dt.astimezone(ET)


def _at(day, hm) -> datetime:
    d = _as_date(day)
    h, m = _hm(hm) if not isinstance(hm, dtime) else (hm.hour, hm.minute)
    return datetime(d.year, d.month, d.day, h, m, tzinfo=ET)


def _sign(x) -> Optional[int]:
    f = _num(x)
    if f is None or f == 0:
        return None
    return 1 if f > 0 else -1


def row_id(day, slot: str, source: str = "live") -> str:
    d = _as_date(day).isoformat()
    return f"{d}|{slot}" if source == "live" else f"{d}|{slot}|{source}"


# ── slots and the write clock ────────────────────────────────────────────────
def slots_for(day) -> tuple:
    """SLOTS before the day's regular close; () on a closed day."""
    d = _as_date(day)
    if d is None or not is_market_day(d):
        return ()
    close = rth_close_time(d)
    return tuple(s for s in SLOTS if dtime(*_hm(s)) < close)


def slots_due(day, now_et, *, source: str = "live") -> list:
    """Slots whose bucket closed and settled (`slot + SETTLE_SEC <= now`); live: only slots with no row yet."""
    now = _et(now_et)
    settle = timedelta(seconds=_qf().SETTLE_SEC)
    due = [s for s in slots_for(day) if _at(day, s) + settle <= now]
    if source != "live" or not due:
        return due
    coll = _coll()
    if coll is None:
        return []
    return [s for s in due if coll.find_one({"_id": row_id(day, s, "live")}) is None]


def available_at(day, slot: str, now_et, *, source: str = "live") -> datetime:
    """When the read could first be acted on [C4]. Live = the real write time. Replay = slot + RIDER_PHASE_SEC +
    START_BY_SEC — the latest moment an on-time live pass could have written it."""
    if source == "live":
        return _et(now_et)
    qf = _qf()
    return _at(day, slot) + timedelta(seconds=qf.RIDER_PHASE_SEC + qf.START_BY_SEC)


def _cursor_hm(state: Optional[dict]) -> Optional[tuple]:
    c = (state or {}).get("cursor")
    try:
        return _hm(c) if c else None
    except Exception:
        return None


def write_slots(day, now_et, basket, states, *, source: str = "live", build=None) -> list:
    """Write every due slot: when every symbol's cursor reached it, or once `slot + STALE_AFTER_SEC` passed (the names
    still behind are left out by the read itself and listed in `names_behind`). The read is built from buckets
    `< slot` only (`view=None`), so a late write is still the point-in-time read."""
    if source not in SOURCES:
        return []
    now = _et(now_et)
    qf = _qf()
    build = build or qf.build_read
    try:
        symbols = list(qf.symbols_for(basket))
    except Exception:
        symbols = list((states or {}).keys())
    written = []
    for slot in slots_due(day, now, source=source):
        want = _hm(slot)
        behind = [s for s in symbols if (_cursor_hm((states or {}).get(s)) or (-1, -1)) < want]
        if behind and now < _at(day, slot) + timedelta(seconds=GC.STALE_AFTER_SEC):
            continue
        read = build(day, slot, basket, states, now=now, view=None)
        if record(read, slot, source=source):
            written.append(slot)
    return written


# ── the row ──────────────────────────────────────────────────────────────────
def _names_behind(read: dict) -> list:
    out = []
    for n in list(read.get("names") or []) + [read.get("qqq") or {}]:
        if n and n.get("state") not in _NAME_OK and n.get("symbol"):
            out.append(n["symbol"])
    return out


def _row(read: dict, slot: str, source: str, recorded_at: datetime, available: datetime) -> dict:
    d = _as_date(read.get("day"))
    w = read.get("weights") or {}
    b = read.get("basket") or {}
    br = b.get("breadth") or {}
    q = read.get("qqq") or {}
    as_of = _as_date(w.get("as_of"))
    pit = bool(w.get("source") == "live" and as_of is not None and as_of <= d)          # [C2]
    groups = {}
    for g in read.get("groups") or []:
        if g.get("key"):
            groups[g["key"]] = {"word": g.get("word"), "weighted_delta_pct": _r(g.get("weighted_delta_pct"), 4),
                                "weight_pct": _r(g.get("weight_pct"), 4)}
    agreement = read.get("agreement")
    row = {
        "_id": row_id(d, slot, source), "day": d.isoformat(), "slot": slot, "source": source,
        "rule_rev": read.get("rule_rev"), "recorded_at": recorded_at.isoformat(),
        "available_at": available.isoformat(),
        "weights": {"as_of": w.get("as_of"), "source": w.get("source"), "fresh": w.get("fresh"), "pit": pit},
        "basket_n": b.get("n"), "n_ok": b.get("n_ok"), "weight_ok_pct": _r(b.get("weight_ok_pct"), 4),
        "names_behind": _names_behind(read),
        "basket": {"word": b.get("word"), "session": b.get("session"), "late": b.get("late"),
                   "weighted_delta_pct": _r(b.get("weighted_delta_pct"), 4),
                   "late_weighted_delta_pct": _r(b.get("late_weighted_delta_pct"), 4),
                   "n_pos": br.get("n_pos"), "weight_pos_pct": _r(br.get("weight_pos_pct"), 4),
                   "n_above_vwap": br.get("n_above_vwap"),
                   "weight_above_vwap_pct": _r(br.get("weight_above_vwap_pct"), 4)},
        "groups": groups,
        "qqq": {"word": q.get("word"), "session": q.get("session"), "late": q.get("late"),
                "delta_pct": _r(q.get("delta_pct"), 4), "px": _r(q.get("price"), 4), "vwap": _r(q.get("vwap"), 4),
                "vs_vwap_pct": _r(q.get("vs_vwap_pct"), 4), "above_vwap": q.get("above_vwap"),
                "prev_close": _r(q.get("prev_close"), 4), "coverage_pct": _r(q.get("coverage_pct"), 4)},
        "agreement": agreement.get("state") if isinstance(agreement, dict) else agreement,
        "names": [{"s": n.get("symbol"), "g": n.get("group"), "w": _r(n.get("weight_pct"), 4),
                   "d": _r(n.get("delta_pct"), 4), "word": n.get("word"), "av": n.get("above_vwap")}
                  for n in read.get("names") or []],
        "grade": {"entry": None, "close": {"state": "pending"}, "next_open": {"state": "pending"}},
    }
    return {k: row[k] for k in ROW_KEYS if k in row}


def record(read: dict, slot: str, *, source: str = "live", available=None) -> bool:
    """Store one slot's read. Live: `$setOnInsert`, never rewritten. Replay: REPLACED by a re-run [C1]."""
    if source not in SOURCES or not isinstance(read, dict) or _as_date(read.get("day")) is None:
        return False
    coll = _coll()
    if coll is None:
        return False
    recorded = _now_et()
    if available is None:
        available = available_at(read["day"], slot, recorded, source=source)
    row = _row(read, slot, source, recorded, _et(available))
    rid = row["_id"]
    try:
        if source == "live":
            body = {k: v for k, v in row.items() if k != "_id"}
            r = coll.update_one({"_id": rid}, {"$setOnInsert": body}, upsert=True)
            return getattr(r, "upserted_id", None) is not None
        coll.replace_one({"_id": rid}, row, upsert=True)
        return True
    except Exception as exc:                                           # noqa: BLE001 — a ledger fault never raises
        log.warning("qqq_flow ledger record %s failed: %s", rid, exc)
        return False


# ── calls ────────────────────────────────────────────────────────────────────
def call_of(row: dict, arm: str) -> Optional[int]:
    """+1 / -1 / None (no call). PURE [C5]. The control arms read only QQQ's price numbers, never a print side."""
    q = row.get("qqq") or {}
    if arm == "basket":
        return _call_words().get((row.get("basket") or {}).get("word"))
    if arm == "qqq":
        return _call_words().get(q.get("word"))
    px = _num(q.get("px"))
    ref = _num(q.get("prev_close")) if arm == "price" else (_num(q.get("vwap")) if arm == "vwap" else None)
    if px is None or ref is None:
        return None
    return _sign(px - ref)


# ── grading ──────────────────────────────────────────────────────────────────
def entry_bar(minute_bars, available) -> Optional[dict]:
    """QQQ's first 1-minute bar whose START is at or after `available`, same ET day. PURE [C4]."""
    avail = _et(available)
    if minute_bars is None or avail is None or len(minute_bars) == 0:
        return None
    idx = pd.DatetimeIndex(minute_bars.index)
    idx_utc = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
    lo = pd.Timestamp(avail.astimezone(UTC))
    for pos in sorted(range(len(idx_utc)), key=lambda i: idx_utc[i]):
        ts = idx_utc[pos]
        if ts < lo:
            continue
        at = ts.to_pydatetime().astimezone(ET)
        if at.date() != avail.date():
            return None
        px = _num(minute_bars.iloc[pos].get("open"))
        if px is None or px <= 0:
            continue
        return {"at": at.isoformat(), "px": px}
    return None


def gradable(day, horizon: str, now_et) -> bool:
    """PURE [C10]: `close` from the bell + GRADE_SETTLE_SEC; `next_open` from the next session's SESSION_START +
    GRADE_SETTLE_SEC. Before that a horizon stays pending whatever the provider returns."""
    d, now = _as_date(day), _et(now_et)
    if d is None or now is None:
        return False
    settle = timedelta(seconds=GRADE_SETTLE_SEC)
    if horizon == "close":
        return now >= _at(d, rth_close_time(d)) + settle
    if horizon == "next_open":
        return now >= _at(next_market_day(d), quotes.SESSION_START) + settle
    return False


def _pct(a, b) -> Optional[float]:
    a, b = _num(a), _num(b)
    if a is None or b is None or b == 0:
        return None
    return round(100.0 * (a - b) / b, 4)


def grade_row(row: dict, minute_bars, close_bar: Optional[dict], next_bar: Optional[dict], now_et) -> dict:
    """The row's new `grade`. PURE. `minute_bars` None = the minute fetch failed (pending); an empty frame = loaded
    with no bars. A bar dated another day, a missing bar or a clock before `gradable` → pending (Rule #7)."""
    g = copy.deepcopy(row.get("grade") or {})
    g.setdefault("entry", None)
    for h in HORIZONS:
        if not isinstance(g.get(h), dict) or g[h].get("state") not in GRADE_STATES:
            g[h] = {"state": "pending"}
    d, now = _as_date(row.get("day")), _et(now_et)
    need = [h for h in HORIZONS if g[h]["state"] == "pending"]
    if d is None or now is None or not need or not any(gradable(d, h, now) for h in need):
        return g
    entry = g.get("entry")
    if not entry:
        if minute_bars is None:
            return g
        entry = entry_bar(minute_bars, row.get("available_at"))
        if entry is None:
            # the frame holds no bar at or after the read yet: final only once the day's tape is over + settle
            if now >= _at(d, ET_AFTERHOURS_CLOSE) + timedelta(seconds=GRADE_SETTLE_SEC):
                for h in need:
                    g[h] = {"state": "no_entry"}
            return g
        g["entry"] = entry
    at = _et(entry["at"])
    slot_px = (row.get("qqq") or {}).get("px")
    for h in need:
        if h == "close" and at >= _at(d, rth_close_time(d)):
            g[h] = {"state": "late"}
            continue
        if not gradable(d, h, now):
            continue
        want = d if h == "close" else next_market_day(d)
        bar = close_bar if h == "close" else next_bar
        if not bar or str(bar.get("day")) != want.isoformat():
            continue
        px_then = _num(bar.get("close") if h == "close" else bar.get("open"))
        ret = _pct(px_then, entry.get("px"))
        if px_then is None or ret is None:
            continue
        out = {"state": "graded", "px": px_then, "ret_pct": ret, "ret_from_slot_pct": _pct(px_then, slot_px),
               "graded_at": now.isoformat()}
        if h == "next_open":
            out = {"state": "graded", "day": want.isoformat(), **{k: v for k, v in out.items() if k != "state"}}
        g[h] = out
    return g


def _minute_frame(symbol: str, d: date):
    """ONE minute fetch for the day (default arguments). None = failed; an empty frame = loaded, no bars."""
    from daytrading import data as DD
    try:
        bars = DD._fetch_massive_minute(symbol, d, d)
    except Exception as exc:                                           # noqa: BLE001
        log.warning("qqq_flow ledger: minute bars %s %s failed: %s", symbol, d, type(exc).__name__)
        return None
    if bars is None:
        return None if DD.last_fetch_failed() else pd.DataFrame(columns=["open"])
    return bars


def _daily_bar(symbol: str, d: date) -> Optional[dict]:
    """{"day", "open", "close"} of the adjusted daily bar dated `d`; another day's bar keeps ITS date (→ pending)."""
    from daytrading import data as DD
    try:
        bars = DD._fetch_massive_minute(symbol, d, d, timespan="day", adjusted=True)
    except Exception as exc:                                           # noqa: BLE001
        log.warning("qqq_flow ledger: daily bar %s %s failed: %s", symbol, d, type(exc).__name__)
        return None
    if bars is None or len(bars) == 0:
        return None
    idx = pd.DatetimeIndex(bars.index)
    idx = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
    # a day agg is dated by its UTC calendar date: Massive stamps it 05:00 UTC (00:00 ET) through 2026-12-04 and
    # 02:00 UTC (Sun 21:00 ET, the overnight open) from 2026-12-07; an ET conversion dated the new stamp a day early
    days = [ts.date() for ts in idx]
    pos = days.index(d) if d in days else len(days) - 1
    r = bars.iloc[pos]
    return {"day": days[pos].isoformat(), "open": _num(r.get("open")), "close": _num(r.get("close"))}


def _pending(row: dict) -> list:
    g = row.get("grade") or {}
    return [h for h in HORIZONS if (g.get(h) or {}).get("state", "pending") == "pending"]


def resolve_pending(now=None) -> dict:
    """Grade every pending horizon that is gradable now (live and replay rows). One minute fetch per day, one daily
    bar per day needed."""
    coll = _coll()
    if coll is None:
        return {"ok": False, "reason": "no mongo"}
    now = _et(now) or _now_et()
    sym = _index_symbol()
    out = {"ok": True, "graded_close": 0, "graded_next_open": 0, "late": 0, "no_entry": 0, "pending": 0}
    by_day: dict = {}
    for row in coll.find({}):
        if _pending(row):
            by_day.setdefault(str(row.get("day")), []).append(row)
    for day_s, rows in sorted(by_day.items()):
        d = _as_date(day_s)
        if d is None:
            out["pending"] += sum(len(_pending(r)) for r in rows)
            continue
        if not any(gradable(d, h, now) for r in rows for h in _pending(r)):
            out["pending"] += sum(len(_pending(r)) for r in rows)
            continue
        minute = _minute_frame(sym, d) if any(not (r.get("grade") or {}).get("entry") for r in rows) else None
        close_bar = _daily_bar(sym, d) if gradable(d, "close", now) else None
        next_bar = _daily_bar(sym, next_market_day(d)) if gradable(d, "next_open", now) else None
        for r in rows:
            g = grade_row(r, minute, close_bar, next_bar, now)
            before = r.get("grade") or {}
            for h in HORIZONS:
                st = g[h]["state"]
                if st != (before.get(h) or {}).get("state", "pending"):
                    if st == "graded":
                        out["graded_" + h] += 1
                    elif st in ("late", "no_entry"):
                        out[st] += 1
                if st == "pending":
                    out["pending"] += 1
            if g != before:
                try:
                    coll.update_one({"_id": r["_id"]}, {"$set": {"grade": g}})
                except Exception as exc:                               # noqa: BLE001
                    log.warning("qqq_flow ledger grade %s failed: %s", r.get("_id"), exc)
    return out


def nightly(now=None) -> dict:
    """The 17:10 rider: the engine's final pass, then the grade. Never raises."""
    try:
        fin = _qf().run_pass(now=now, final=True)
    except Exception as exc:                                           # noqa: BLE001
        fin = {"ran": False, "reason": f"error: {type(exc).__name__}"}
    log.info("QQQ-FLOW final pass: %s", fin)
    try:
        led = resolve_pending(now)
    except Exception as exc:                                           # noqa: BLE001
        led = {"ok": False, "reason": f"error: {type(exc).__name__}"}
    log.info("QQQ-FLOW ledger: %s", led)
    return {"final_pass": fin, "ledger": led}


# ── statistics ───────────────────────────────────────────────────────────────
def wilson(k: int, n: int, z: float = WILSON_Z) -> tuple:
    """Wilson score interval — a typed copy of scripts.promo_tag_study.wilson (a test pins equality; importing that
    script would pull the trading stack into this display module). n <= 0 → (None, None)."""
    if n <= 0:
        return (None, None)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def k_needed(n: int, z: float = WILSON_Z) -> Optional[int]:
    """Smallest k whose Wilson lower bound is above 50% — a fact about n, not a verdict [C6]."""
    if n <= 0:
        return None
    for k in range(n + 1):
        lo = wilson(k, n, z)[0]
        if lo is not None and lo > 0.5:
            return k
    return None


def _hit_rate(calls, moves) -> Optional[float]:
    n = k = 0
    for c, m in zip(calls, moves):
        if m == 0:
            continue
        n += 1
        k += 1 if (m > 0) == (c > 0) else 0
    return (k / n) if n else None


def _mean_signed(calls, moves) -> Optional[float]:
    return (sum(c * m for c, m in zip(calls, moves)) / len(calls)) if calls else None


def placebo(calls: list, moves: list, *, draws: int = PLACEBO_DRAWS, seed: int = PLACEBO_SEED) -> dict:
    """Keep the calls, shuffle the moves across the days, `draws` times with random.Random(seed). Returns the mean
    shuffled hit rate and mean signed move, and the share of draws at or above the observed value of each."""
    calls, moves = [int(c) for c in calls], [float(m) for m in moves]
    obs_hit, obs_move = _hit_rate(calls, moves), _mean_signed(calls, moves)
    if obs_hit is None or obs_move is None or draws <= 0:
        return {"mean_hit_pct": None, "p_ge": None, "mean_move_pct": None, "p_ge_move": None}
    rng = random.Random(seed)
    m = list(moves)
    hits = movs = 0.0
    ge_hit = ge_move = 0
    for _ in range(draws):
        rng.shuffle(m)
        h, mv = _hit_rate(calls, m), _mean_signed(calls, m)
        hits += h
        movs += mv
        ge_hit += 1 if h >= obs_hit - 1e-12 else 0
        ge_move += 1 if mv >= obs_move - 1e-12 else 0
    return {"mean_hit_pct": round(100.0 * hits / draws, 1), "p_ge": round(100.0 * ge_hit / draws, 1),
            "mean_move_pct": round(movs / draws, 4), "p_ge_move": round(100.0 * ge_move / draws, 1)}


def _study():
    try:
        from scripts import gajjala_study as GS
        return GS
    except Exception as exc:                                           # noqa: BLE001 — the stats then carry no interval
        log.warning("qqq_flow ledger: the bootstrap is unavailable: %s", type(exc).__name__)
        return None


def mean_ci(vals: list, days: list) -> Optional[list]:
    """The house day bootstrap of a mean: scripts.gajjala_study.cluster_ci, imported LAZILY [C6]."""
    GS = _study()
    if GS is None or not vals:
        return None
    return GS.cluster_ci(vals, days)


# ── accuracy ─────────────────────────────────────────────────────────────────
def _rows(source: str) -> list:
    coll = _coll()
    if coll is None:
        return []
    try:
        return [r for r in coll.find({"source": source}) if r.get("source") == source]
    except Exception as exc:                                           # noqa: BLE001
        log.warning("qqq_flow ledger read failed: %s", exc)
        return []


def _fmt_signed(v, nd: int) -> str:
    return "—" if v is None else f"{v:+.{nd}f}"


def _cell(rows: list, slot: str, arm: str, horizon: str) -> dict:
    mine = [r for r in rows if r.get("slot") == slot]
    calls, moves, days = [], [], []
    n = k = n_no_call = n_tie = n_late = n_no_entry = n_graded = n_up = 0
    for r in sorted(mine, key=lambda x: str(x.get("day"))):
        h = (r.get("grade") or {}).get(horizon) or {}
        st = h.get("state", "pending")
        if st == "late":
            n_late += 1
            continue
        if st == "no_entry":
            n_no_entry += 1
            continue
        if st != "graded":
            continue
        ret = _num(h.get("ret_pct"))
        if ret is None:
            continue
        n_graded += 1
        n_up += 1 if ret > 0 else 0
        c = call_of(r, arm)
        if c is None:
            n_no_call += 1
            continue
        calls.append(c)
        moves.append(ret)
        days.append(str(r.get("day")))
        if ret == 0:
            n_tie += 1
            continue
        n += 1
        k += 1 if (ret > 0) == (c > 0) else 0
    role = "primary" if (slot, arm, horizon) == tuple(PRIMARY_CELL) else "secondary"
    signed = [c * m for c, m in zip(calls, moves)]
    msm = round(sum(signed) / len(signed), 4) if signed else None
    cell = {"slot": slot, "arm": arm, "horizon": horizon, "role": role, "n_days": len({str(r.get("day")) for r in mine}),
            "n": n, "k": k, "hit_pct": round(100.0 * k / n, 1) if n else None, "ci_lo": None, "ci_hi": None,
            "k_needed": k_needed(n), "placebo": None,
            "up_pct": round(100.0 * n_up / n_graded, 1) if n_graded else None,
            "mean_signed_move_pct": msm, "move_ci_lo": None, "move_ci_hi": None, "move_placebo": None,
            "n_no_call": n_no_call, "n_tie": n_tie, "n_late": n_late, "n_no_entry": n_no_entry,
            "text": TOO_FEW.format(n=n)}
    if n < MIN_GRADED:
        return cell
    lo, hi = wilson(k, n)
    cell["ci_lo"], cell["ci_hi"] = round(100.0 * lo, 1), round(100.0 * hi, 1)
    ci = mean_ci(signed, days)
    if ci:
        cell["move_ci_lo"], cell["move_ci_hi"] = round(ci[0], 4), round(ci[1], 4)
    p = placebo(calls, moves)
    cell["placebo"] = {"mean_hit_pct": p["mean_hit_pct"], "p_ge": p["p_ge"]}
    cell["move_placebo"] = {"mean_pct": p["mean_move_pct"], "p_ge": p["p_ge_move"]}
    text = (f"hit {k}/{n} = {cell['hit_pct']}% (95% CI {cell['ci_lo']}–{cell['ci_hi']}%; {cell['k_needed']}/{n} "
            f"would clear a coin flip) · mean signed move {_fmt_signed(msm, 2)}% (95% CI "
            f"{_fmt_signed(cell['move_ci_lo'], 2)} to {_fmt_signed(cell['move_ci_hi'], 2)}) · shuffled days "
            f"{p['p_ge']}% · always-buyers {cell['up_pct']}%")
    if role == "secondary":
        text += f" · secondary, 1 of {N_CELLS} cells"
    cell["text"] = text
    return cell


def _edge(rows: list, slot: str, horizon: str, tape: str, control: str) -> dict:
    """Days where BOTH arms called and the day is graded and not a tie: d = hit_tape − hit_control [C5]."""
    d_vals, days, kt, kc = [], [], 0, 0
    for r in sorted((x for x in rows if x.get("slot") == slot), key=lambda x: str(x.get("day"))):
        h = (r.get("grade") or {}).get(horizon) or {}
        ret = _num(h.get("ret_pct"))
        if h.get("state") != "graded" or ret is None or ret == 0:
            continue
        ct, cc = call_of(r, tape), call_of(r, control)
        if ct is None or cc is None:
            continue
        ht, hc = int((ret > 0) == (ct > 0)), int((ret > 0) == (cc > 0))
        kt, kc = kt + ht, kc + hc
        d_vals.append(ht - hc)
        days.append(str(r.get("day")))
    nb = len(d_vals)
    out = {"slot": slot, "horizon": horizon, "tape": tape, "control": control, "n_both": nb,
           "hit_tape_pct": round(100.0 * kt / nb, 1) if nb else None,
           "hit_control_pct": round(100.0 * kc / nb, 1) if nb else None,
           "diff_pts": round(100.0 * sum(d_vals) / nb, 1) if nb else None,
           "ci_lo": None, "ci_hi": None, "text": TOO_FEW.format(n=nb)}
    if nb < MIN_GRADED:
        return out
    ci = mean_ci(d_vals, days)
    if ci:
        out["ci_lo"], out["ci_hi"] = round(100.0 * ci[0], 1), round(100.0 * ci[1], 1)
    out["text"] = (f"vs {control}-only: {_fmt_signed(out['diff_pts'], 1)} pts (95% CI "
                   f"{_fmt_signed(out['ci_lo'], 1)} to {_fmt_signed(out['ci_hi'], 1)}) on {nb} days")
    return out


def _versus(rows: list, slot: str, horizon: str) -> dict:
    nb = na = nd = kb = kq = 0
    for r in rows:
        if r.get("slot") != slot:
            continue
        h = (r.get("grade") or {}).get(horizon) or {}
        ret = _num(h.get("ret_pct"))
        if h.get("state") != "graded" or ret is None or ret == 0:
            continue
        cb, cq = call_of(r, "basket"), call_of(r, "qqq")
        if cb is None or cq is None:
            continue
        nb += 1
        if cb == cq:
            na += 1
            continue
        nd += 1
        kb += 1 if (ret > 0) == (cb > 0) else 0
        kq += 1 if (ret > 0) == (cq > 0) else 0
    text = TOO_FEW.format(n=nd) if nd < MIN_GRADED else (
        f"basket vs QQQ: agree {na} of {nb} days · when they disagree basket right {kb}/{nd}, QQQ right {kq}/{nd}")
    return {"slot": slot, "horizon": horizon, "n_both_called": nb, "n_agree": na, "n_disagree": nd,
            "k_basket_when_disagree": kb, "k_qqq_when_disagree": kq, "text": text}


def accuracy(source: str = "live") -> dict:
    """Per slot × arm × horizon (slots never pooled; live and replay never pooled)."""
    rows = _rows(source) if source in SOURCES else []
    return {"source": source, "n_rows": len(rows), "n_days": len({str(r.get("day")) for r in rows}),
            "cells": [_cell(rows, s, a, h) for s in SLOTS for a in ARMS for h in HORIZONS],
            "edge": [_edge(rows, s, h, t, c) for s in SLOTS for h in HORIZONS for t in TAPE_ARMS
                     for c in CONTROL_ARMS],
            "versus": [_versus(rows, s, h) for s in SLOTS for h in HORIZONS]}


def _compact(r: dict) -> dict:
    g = r.get("grade") or {}
    return {"day": r.get("day"), "slot": r.get("slot"), "source": r.get("source"),
            "available_at": r.get("available_at"), "basket": (r.get("basket") or {}).get("word"),
            "qqq": (r.get("qqq") or {}).get("word"), "agreement": r.get("agreement"),
            "entry_px": (g.get("entry") or {}).get("px"),
            "close": {k: (g.get("close") or {}).get(k) for k in ("state", "ret_pct", "ret_from_slot_pct")},
            "next_open": {k: (g.get("next_open") or {}).get(k) for k in ("state", "ret_pct", "ret_from_slot_pct")}}


def _cell_of(acc: dict, slot: str, arm: str, horizon: str) -> dict:
    return next(c for c in acc["cells"] if (c["slot"], c["arm"], c["horizon"]) == (slot, arm, horizon))


def payload() -> dict:
    """What GET /orderflow/qqq-flow/ledger serves AND what scripts/qqq_flow_ledger_report.py prints."""
    live, replay = accuracy("live"), accuracy("replay")
    ps, pa, ph = PRIMARY_CELL
    lines = [f"Primary — {ps} {pa} → {ph}: {_cell_of(live, ps, pa, ph)['text']}"]
    for s in SLOTS:
        e = next(x for x in live["edge"] if (x["slot"], x["horizon"], x["tape"], x["control"]) == (s, ph, pa, "price"))
        lines.append(f"{s} {pa} → {ph} {e['text']}")
    rows = sorted(_rows("live"), key=lambda r: (str(r.get("day")), str(r.get("slot"))), reverse=True)
    try:
        label = _qf().LABEL
    except Exception:                                                  # noqa: BLE001
        label = "UNMEASURED"
    return {
        "ok": True, "kind": "qqq_flow_ledger", "label": label, "slots": list(SLOTS), "arms": list(ARMS),
        "horizons": list(HORIZONS), "min_graded": MIN_GRADED, "n_cells": N_CELLS,
        "primary": {"slot": ps, "arm": pa, "horizon": ph},
        "as_of": rows[0].get("day") if rows else None,
        "live": live, "replay": replay, "versus": live["versus"], "edge": live["edge"],
        "recent": [_compact(r) for r in rows[:RECENT_N]], "lines": lines,
        "fine_print": [
            "Graded from QQQ's first minute bar after the read existed, not from the slot price.",
            "Hit rate is shown with the mean signed move, before costs. No stop is defined, so there is no "
            "stop-out rate.",
            f"{N_CELLS} cells are looked at; one was named primary beforehand. A secondary cell that clears its "
            "interval is expected by chance.",
            "Replayed days are shown beside the live record, never added to it.",
        ],
    }


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    nightly()
    sys.exit(0)
