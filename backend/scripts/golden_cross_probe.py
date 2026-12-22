"""📈 Golden Cross — READ-ONLY probe of the tab's read on real bars (2026-12-20).

SELF-CONTAINED: the api / cron image runs origin/main, where
chart_maps/golden_cross_tab.py does not exist yet, so this file carries its OWN
copy of the constants and of the read (sma_pair / find_cross / below_run /
slope_pct / angle_deg / sma200_dir / _reclaim_prior / reclaim_read / macd_read /
read / cohort_counts).
tests/test_golden_cross_tab.py pins that copy equal to the module (same
numbers, the same row on synthetic and random frames, and the history walk
equal to the module's read on every truncated frame).

Reads only: demand_reentry._resolve_universe (the scan universe) and ONE
prices.bulk_cached_frames (Mongo finds, never a fetch, never a write). The
price layer's fetch / put helpers are replaced in-process by a function that
raises, so a stray call fails loudly instead of writing. Writes nothing.

DESCRIPTIVE ONLY — counts on today's surviving names; no forward return is
computed. Nothing printed here says a filter pays.

Modes:
  default    — today's read: the status counts, sessions-ago, MACD, angle
               distribution, dollar-volume tiers, and over today's listed names:
               MACD above / not / unknown, close above the 50-day, how many give
               the same answer, 200-day rising / falling / flat / unknown,
               sessions at or below before the cross, how many trade outside the
               12-18 study's range, the angle >= 20° vs < 20° split, and the
               200-day reclaim read (`reclaim200` true / false / unknown).
  --history  — every readable closed session in the cached frames: listed
               name-days at the house floor, MACD / close-above-50 agreement,
               200-day falling share, re-cross share, most names on one date,
               the 200-day reclaim read over the name-days, and the sessions by
               how many names the "Reclaiming 200 MA" box (alone, and with
               "MACD above zero") leaves at the house floor (0 / 1-2 / 3+).

Run from the worktree root, in a THROWAWAY container — never inside the live
api container, never during 09:30-16:00 ET:

    docker run --rm -i --name verify-gc-engine --cpus 2 --network cheetah-market-app_default -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York -e SEPA_UNIVERSE_MODE=full -e PYTHONDONTWRITEBYTECODE=1 -v cheetah-market-app_cheetah-scans:/root/.cheetah:ro -w /app cheetah-api:latest python - < backend/scripts/golden_cross_probe.py

and for the history mode the same with `python - --history < backend/scripts/golden_cross_probe.py`.
"""
from __future__ import annotations

import json
import math
import statistics
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from typing import Optional

import pandas as pd

# Own copy of chart_maps/golden_cross_tab.py's numbers (pinned equal by the repo test).
SMA_FAST = 50
SMA_SLOW = 200
CROSS_WINDOW_SESSIONS = 5
SLOPE_SESSIONS = CROSS_WINDOW_SESSIONS
MACD_FAST, MACD_SLOW, MACD_SIGNAL = 12, 26, 9
ANGLE_UNIT_PCT = 1.0
MIN_BARS = SMA_SLOW + 1
READ_SPAN = SMA_SLOW + CROSS_WINDOW_SESSIONS + SLOPE_SESSIONS
PX_DP = 4
STATUSES = ("no_bars", "stale", "short_history", "bad_bars", "data_suspect", "no_cross", "crossed_back", "fired")
COHORT_KEYS = ("macd_above", "macd_not_above", "macd_unknown", "macd_same_as_close50",
               "sma200_rising", "sma200_falling", "sma200_flat", "sma200_unknown", "outside_measured")

HISTORY_BANNER = ("DESCRIPTIVE — current names only (survivors), no forward return; "
                  "nothing here says a filter pays.")
DEFAULT_BANNER = ("DESCRIPTIVE — today's read on the current names only; counts, no forward return; "
                  "nothing here says a filter pays.")
ANGLE_SPLIT_DEG = 20          # the split the spec's §1.6 table uses (descriptive bucket, not a rule)
ANGLE_BUCKETS_DEG = (10, 20, 30, 45)
BELOW_BUCKETS = (20, 60)
RECLAIM_KEPT_BUCKETS = (("0", 0, 0), ("1-2", 1, 2), ("3+", 3, None))   # report buckets only
ADV_BARS = 50                 # == quick_bounce.avg_dollar_vol default `bars` (pinned by the repo test)


def _measured_range() -> tuple:
    from supply_demand import demand_reentry as DR
    return DR.LIQ_THIN_USD, DR.LIQ_DEEP_USD


def _house_floor() -> float:
    from supply_demand import demand_reentry as DR
    return DR.LIQ_OK_USD


# ---------------------------------------------------------------------------
# own copy of the read
# ---------------------------------------------------------------------------
def _f(v) -> Optional[float]:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _r(v, dp: int) -> Optional[float]:
    x = _f(v)
    return None if x is None else round(x, dp) + 0.0


def _rd(v) -> Optional[float]:
    return _r(v, PX_DP)


def sma_pair(close) -> tuple:
    s = close if isinstance(close, pd.Series) else pd.Series(list(close), dtype=float)
    s = s.astype(float)
    return ([_f(v) for v in s.rolling(SMA_FAST).mean()], [_f(v) for v in s.rolling(SMA_SLOW).mean()])


def find_cross(fast: list, slow: list) -> tuple:
    n = min(len(fast), len(slow))
    if n < 2:
        return "no_cross", None
    lo = max(SMA_SLOW, n - CROSS_WINDOW_SESSIONS)
    for i in range(n - 1, lo - 1, -1):
        if i < 1:
            break
        a, b, pa, pb = _rd(fast[i]), _rd(slow[i]), _rd(fast[i - 1]), _rd(slow[i - 1])
        if None in (a, b, pa, pb):
            continue
        if a > b and pa <= pb:
            la, lb = _rd(fast[n - 1]), _rd(slow[n - 1])
            above = la is not None and lb is not None and la > lb
            return ("fired" if above else "crossed_back"), i
    return "no_cross", None


def below_run(fast: list, slow: list, i: int) -> tuple:
    count = 0
    j = int(i) - 1
    while True:
        if j < SMA_SLOW - 1:
            return count, True
        a, b = _rd(fast[j]), _rd(slow[j])
        if a is None or b is None:
            return count, True
        if a <= b:
            count += 1
            j -= 1
            continue
        return count, False


def slope_pct(vals: list, i: int, k: int = SLOPE_SESSIONS) -> Optional[float]:
    i, k = int(i), int(k)
    if k < 1 or i - k < 0 or i >= len(vals):
        return None
    seg = [_f(v) for v in vals[i - k:i + 1]]
    if any(v is None or v <= 0 for v in seg):
        return None
    return sum((seg[j] / seg[j - 1] - 1.0) * 100.0 for j in range(1, len(seg))) / k


def angle_deg(slope) -> Optional[float]:
    s = _f(slope)
    return None if s is None else math.degrees(math.atan(s / ANGLE_UNIT_PCT))


def sma200_dir(slope200_served) -> str:
    s = _f(slope200_served)
    if s is None:
        return "unknown"
    if s > 0:
        return "rising"
    if s < 0:
        return "falling"
    return "flat"


def _reclaim_prior() -> int:
    return int(CROSS_WINDOW_SESSIONS) - 1


def reclaim_read(close_vals, slow) -> Optional[bool]:
    prior = _reclaim_prior()
    n = min(len(close_vals), len(slow))
    if prior < 0 or n < prior + 1:
        return None
    pairs = [(_rd(close_vals[j]), _rd(slow[j])) for j in range(n - prior - 1, n)]
    if any(c is None or s is None for c, s in pairs):
        return None
    c_last, s_last = pairs[-1]
    if not c_last > s_last:
        return False
    return any(c < s for c, s in pairs[:-1])


def _macd_lines(s: pd.Series) -> tuple:
    line = s.ewm(span=MACD_FAST, adjust=False).mean() - s.ewm(span=MACD_SLOW, adjust=False).mean()
    return line, line.ewm(span=MACD_SIGNAL, adjust=False).mean()


def macd_read(close) -> dict:
    unknown = {"line": None, "signal": None, "hist": None, "state": "unknown"}
    s = close if isinstance(close, pd.Series) else pd.Series(list(close), dtype=float)
    s = s.astype(float)
    if len(s) < MACD_SLOW:
        return unknown
    line, sig_s = _macd_lines(s)
    last = _f(line.iloc[-1])
    if last is None:
        return unknown
    served = _r(last, PX_DP)
    signal = hist = None
    if len(s) >= MACD_SLOW + MACD_SIGNAL - 1:
        sig = _f(sig_s.iloc[-1])
        if sig is not None:
            signal = _r(sig, PX_DP)
            hist = _r(last - sig, PX_DP)
    return {"line": served, "signal": signal, "hist": hist,
            "state": "above" if served > 0 else "not_above"}


def read(sym: str, df, *, session) -> dict:
    from chart_maps import fallen_tab as FAL
    from supply_demand import key_levels as KL
    from supply_demand import quick_bounce as QB
    sym = str(sym or "").upper()
    closed = KL.closed_frame(df, session) if df is not None else None
    if closed is None or len(closed) == 0:
        return {"symbol": sym, "status": "no_bars"}
    idx = KL._norm_index(closed)
    if idx[-1].date() < KL.prev_market_day(session):
        return {"symbol": sym, "status": "stale"}
    n = len(closed)
    if n < MIN_BARS:
        return {"symbol": sym, "status": "short_history"}
    tail = [_f(v) for v in closed["close"].tail(READ_SPAN).tolist()]
    if any(v is None or v <= 0 for v in tail):
        return {"symbol": sym, "status": "bad_bars"}
    cl = closed["close"].astype(float)
    fast, slow = sma_pair(cl)
    status, i = find_cross(fast, slow)
    if status != "fired":
        return {"symbol": sym, "status": status}
    suspect = FAL._suspect(closed)
    if suspect:
        return {"symbol": sym, "status": "data_suspect", "suspect": suspect}
    last = n - 1
    close = _f(cl.iloc[-1])
    sl50, sl200 = slope_pct(fast, i), slope_pct(slow, i)
    slope200 = _r(sl200, 4)
    below, capped = below_run(fast, slow, i)
    close_r, sma50, sma200 = _r(close, PX_DP), _r(fast[last], PX_DP), _r(slow[last], PX_DP)

    def _pct(a, b, dp):
        a, b = _f(a), _f(b)
        return None if a is None or b is None or b == 0 else _r((a / b - 1.0) * 100.0, dp)

    return {"symbol": sym, "status": "fired", "date": idx[-1].date().isoformat(), "close": close_r,
            "cross_date": idx[i].date().isoformat(), "sessions_ago": int(last - i),
            "below_sessions": int(below), "below_capped": bool(capped),
            "sma50": sma50, "sma200": sma200, "gap_pct": _pct(fast[last], slow[last], 3),
            "ext50_pct": _pct(close, fast[last], 2), "ext200_pct": _pct(close, slow[last], 2),
            "close_above_sma50": bool(close_r is not None and sma50 is not None and close_r > sma50),
            "slope50_pct": _r(sl50, 4), "angle_deg": _r(angle_deg(sl50), 2),
            "slope200_pct": slope200, "angle200_deg": _r(angle_deg(sl200), 2),
            "sma200_dir": sma200_dir(slope200), "reclaim200": reclaim_read([_f(v) for v in cl], slow),
            "macd": macd_read(cl),
            "adv50": _r(QB.avg_dollar_vol(closed), 0), "n_bars": int(n)}


def cohort_counts(rows: list, adv_min: float, adv_max: float) -> dict:
    out = {k: 0 for k in COHORT_KEYS}
    for r in rows or []:
        m = r.get("macd") if isinstance(r.get("macd"), dict) else {}
        st = m.get("state")
        if st == "above":
            out["macd_above"] += 1
        elif st == "not_above":
            out["macd_not_above"] += 1
        else:
            out["macd_unknown"] += 1
        if st in ("above", "not_above") and (st == "above") == bool(r.get("close_above_sma50")):
            out["macd_same_as_close50"] += 1
        d = r.get("sma200_dir")
        out["sma200_" + (d if d in ("rising", "falling", "flat") else "unknown")] += 1
        adv = _f(r.get("adv50"))
        if adv is None or adv < adv_min or adv >= adv_max:
            out["outside_measured"] += 1
    return out


# ---------------------------------------------------------------------------
# the history walk — every closed session of one frame, the read's fields
# ---------------------------------------------------------------------------
def history_rows(sym: str, df, *, session) -> list:
    """One dict per closed session i at which `read` on the frame cut at i
    would list the name — computed once per frame (rolling and ewm are causal,
    so the value at i equals the value on the cut frame). Pinned equal to the
    module's read on every cut by the repo test."""
    from chart_maps import fallen_tab as FAL
    from supply_demand import key_levels as KL
    closed = KL.closed_frame(df, session) if df is not None else None
    if closed is None or len(closed) < MIN_BARS:
        return []
    idx = KL._norm_index(closed)
    cl = closed["close"].astype(float)
    n = len(cl)
    c = [_f(v) for v in cl.tolist()]
    bad = [1 if (v is None or v <= 0) else 0 for v in c]
    cum = [0]
    for b in bad:
        cum.append(cum[-1] + b)
    fast, slow = sma_pair(cl)
    fr, sr = [_rd(v) for v in fast], [_rd(v) for v in slow]
    up = [False] * n
    for i in range(max(1, SMA_SLOW), n):
        if None not in (fr[i], sr[i], fr[i - 1], sr[i - 1]):
            up[i] = fr[i] > sr[i] and fr[i - 1] <= sr[i - 1]
    line, sig = _macd_lines(cl)
    dv = cl * closed["volume"].astype(float)
    out = []
    for i in range(MIN_BARS - 1, n):
        if cum[i + 1] - cum[max(0, i + 1 - READ_SPAN)] > 0:
            continue
        lo = max(SMA_SLOW, i + 1 - CROSS_WINDOW_SESSIONS)
        k = next((j for j in range(i, lo - 1, -1) if up[j]), None)
        if k is None or fr[i] is None or sr[i] is None or not fr[i] > sr[i]:
            continue
        if FAL._suspect(closed.iloc[:i + 1]):
            continue
        lv = _f(line.iloc[i])
        served = _r(lv, PX_DP)
        state = "unknown" if served is None else ("above" if served > 0 else "not_above")
        below, capped = below_run(fast, slow, k)
        sl200 = _r(slope_pct(slow, k), 4)
        close_r = _r(c[i], PX_DP)
        adv = _f(dv.iloc[max(0, i + 1 - ADV_BARS):i + 1].mean())          # == QB.avg_dollar_vol on the cut frame
        out.append({"symbol": str(sym).upper(), "date": idx[i].date().isoformat(),
                    "cross_date": idx[k].date().isoformat(), "sessions_ago": int(i - k),
                    "below_sessions": int(below), "below_capped": bool(capped),
                    "sma200_dir": sma200_dir(sl200), "macd_state": state,
                    "reclaim200": reclaim_read(c[:i + 1], slow[:i + 1]),
                    "close_above_sma50": bool(close_r is not None and fr[i] is not None and close_r > fr[i]),
                    "adv50": _r(None if adv is None else round(adv, 0), 0),
                    "angle_deg": _r(angle_deg(slope_pct(fast, k)), 2)})
    return out


# ---------------------------------------------------------------------------
# reporting
# ---------------------------------------------------------------------------
def _pct_at(vals: list, p: float):
    s = sorted(vals)
    return s[min(len(s) - 1, int(p * len(s)))] if s else None


def _med(vals: list):
    v = [x for x in vals if x is not None]
    return round(float(statistics.median(v)), 3) if v else None


def _reclaim_counts(rows: list) -> dict:
    v = [r.get("reclaim200") for r in rows or []]
    return {"true": sum(1 for x in v if x is True), "false": sum(1 for x in v if x is False),
            "unknown": sum(1 for x in v if x is not True and x is not False)}


def kept_buckets(by_date: dict, dates) -> dict:
    """Sessions by how many names a ticked box leaves at the house floor."""
    out = {"sessions": 0, **{k: 0 for k, _lo, _hi in RECLAIM_KEPT_BUCKETS}}
    for d in dates:
        v = int(by_date.get(d, 0))
        out["sessions"] += 1
        for k, lo, hi in RECLAIM_KEPT_BUCKETS:
            if v >= lo and (hi is None or v <= hi):
                out[k] += 1
                break
    return out


def _guard_writes() -> Counter:
    """Replace the price layer's fetch / put helpers in-process with a raiser."""
    from sepa import prices
    blocked = Counter()

    def _make(name):
        def _refuse(*a, **k):
            blocked[name] += 1
            raise RuntimeError(f"golden_cross_probe: {name} is blocked (read-only probe)")
        return _refuse
    for name in ("_fetch", "_mongo_put", "_parquet_put"):
        if hasattr(prices, name):
            setattr(prices, name, _make(name))
    return blocked


def _load():
    from sepa import prices
    from supply_demand import demand_reentry as D
    from supply_demand import key_levels as KL
    now = datetime.now(KL.ET)
    session = KL.levels_session(now)
    t0 = time.time()
    syms = list(dict.fromkeys(str(s).strip().upper() for s in D._resolve_universe("full")[0] if s))
    t1 = time.time()
    frames = prices.bulk_cached_frames(syms) or {}
    t2 = time.time()
    return now, session, KL.prev_market_day(session), syms, frames, round(t1 - t0, 2), round(t2 - t1, 2)


def run_default() -> dict:
    blocked = _guard_writes()
    now, session, as_of, syms, frames, t_resolve, t_frames = _load()
    adv_min, adv_max = _measured_range()
    floor = _house_floor()
    t0 = time.time()
    counts = Counter()
    rows = []
    for s in syms:
        try:
            r = read(s, frames.get(s), session=session)
        except Exception:                                           # noqa: BLE001
            r = {"symbol": s, "status": "no_bars"}
        counts[r["status"]] += 1
        if r["status"] == "fired":
            rows.append(r)
    t_read = round(time.time() - t0, 2)
    angs = [r["angle_deg"] for r in rows if r.get("angle_deg") is not None]
    hi = [r for r in rows if (r.get("angle_deg") or 0.0) >= ANGLE_SPLIT_DEG]
    lo = [r for r in rows if (r.get("angle_deg") or 0.0) < ANGLE_SPLIT_DEG]
    below = [r["below_sessions"] for r in rows]

    def _split(rs):
        return {"n": len(rs), "med_ext200_pct": _med([r.get("ext200_pct") for r in rs]),
                "med_ext50_pct": _med([r.get("ext50_pct") for r in rs]),
                "med_adv50_usd_m": _med([(r["adv50"] / 1e6) if r.get("adv50") is not None else None for r in rs])}

    cohort = cohort_counts(rows, adv_min, adv_max)
    at_floor = [r for r in rows if (r.get("adv50") or 0.0) >= floor]
    return {
        "banner": DEFAULT_BANNER,
        "now": now.isoformat(timespec="seconds"), "session": session.isoformat(), "as_of": as_of.isoformat(),
        "universe": len(syms), "frames": len(frames),
        "seconds": {"resolve": t_resolve, "bulk_cached_frames": t_frames, "read_all": t_read},
        "counts": {k: int(counts.get(k, 0)) for k in STATUSES}, "scanned": int(sum(counts.values())),
        "by_sessions_ago": {str(k): sum(1 for r in rows if r["sessions_ago"] == k)
                            for k in range(CROSS_WINDOW_SESSIONS)},
        "angle_min_p25_med_p75_max": ([min(angs), _pct_at(angs, .25), _pct_at(angs, .5), _pct_at(angs, .75),
                                       max(angs)] if angs else None),
        "angle_ge": {str(k): sum(1 for a in angs if a >= k) for k in ANGLE_BUCKETS_DEG},
        "angle_negative": sum(1 for a in angs if a < 0), "angle_none": len(rows) - len(angs),
        "adv50_ge": {"deep (DR.LIQ_DEEP_USD)": sum(1 for r in rows if (r.get("adv50") or 0) >= adv_max),
                     "ok (DR.LIQ_OK_USD, the house floor)": len(at_floor),
                     "thin (DR.LIQ_THIN_USD)": sum(1 for r in rows if (r.get("adv50") or 0) >= adv_min)},
        "listed_all": {"n": len(rows), **cohort,
                       "macd_known": cohort["macd_above"] + cohort["macd_not_above"],
                       "close_above_sma50": sum(1 for r in rows if r.get("close_above_sma50")),
                       "close_under_sma200": sum(1 for r in rows if (r.get("ext200_pct") or 0.0) < 0),
                       "reclaim200": _reclaim_counts(rows)},
        "listed_at_house_floor": {"n": len(at_floor), **cohort_counts(at_floor, adv_min, adv_max),
                                  "reclaim200": _reclaim_counts(at_floor)},
        "below_sessions": {"median": _med(below),
                           **{f"le_{b}": sum(1 for r in rows if r["below_sessions"] <= b and not r["below_capped"])
                              for b in BELOW_BUCKETS},
                           "capped": sum(1 for r in rows if r["below_capped"])},
        "angle_split": {f"ge_{ANGLE_SPLIT_DEG}": _split(hi), f"lt_{ANGLE_SPLIT_DEG}": _split(lo)},
        "measured_range_usd": [adv_min, adv_max],
        "blocked_calls": dict(blocked),
        "rows": [{"s": r["symbol"], "ago": r["sessions_ago"], "ang": r["angle_deg"], "below": r["below_sessions"],
                  "capped": r["below_capped"], "dir": r["sma200_dir"], "macd": r["macd"]["line"],
                  "c>50": r["close_above_sma50"], "ext200": r["ext200_pct"], "rc": r["reclaim200"], "adv_m": (
                      round(r["adv50"] / 1e6, 1) if r.get("adv50") is not None else None)}
                 for r in sorted(rows, key=lambda r: (r["sessions_ago"], -(r.get("angle_deg") or 0.0), r["symbol"]))],
    }


def run_history() -> dict:
    blocked = _guard_writes()
    now, session, as_of, syms, frames, t_resolve, t_frames = _load()
    floor = _house_floor()
    t0 = time.time()
    by_date_all, by_date_floor = defaultdict(int), defaultdict(int)
    kept_reclaim, kept_both = defaultdict(int), defaultdict(int)
    T = Counter()
    names = set()
    for s in syms:
        try:
            hrows = history_rows(s, frames.get(s), session=session)
        except Exception:                                           # noqa: BLE001
            T["read_failed"] += 1
            continue
        for h in hrows:
            by_date_all[h["date"]] += 1
            liq = h["adv50"] is not None and h["adv50"] >= floor
            if h["sessions_ago"] == 0 and liq:
                T["cross_events"] += 1
                if h["below_sessions"] <= BELOW_BUCKETS[-1] and not h["below_capped"]:
                    T["recross_le_60"] += 1
            if not liq:
                continue
            by_date_floor[h["date"]] += 1
            rc = h["reclaim200"]
            T["reclaim_true"] += int(rc is True)
            T["reclaim_false"] += int(rc is False)
            T["reclaim_unknown"] += int(rc is not True and rc is not False)
            if rc is not False:
                kept_reclaim[h["date"]] += 1
                if h["macd_state"] != "not_above":
                    kept_both[h["date"]] += 1
            names.add(s)
            T["name_days"] += 1
            known = h["macd_state"] in ("above", "not_above")
            T["macd_above"] += int(h["macd_state"] == "above")
            T["macd_known"] += int(known)
            T["close_above_sma50"] += int(h["close_above_sma50"])
            T["same_answer"] += int(known and (h["macd_state"] == "above") == h["close_above_sma50"])
            T["sma200_falling"] += int(h["sma200_dir"] == "falling")
            T["sma200_unknown"] += int(h["sma200_dir"] == "unknown")
            if h["macd_state"] == "above":
                T["macd_above_and_sma200_falling"] += int(h["sma200_dir"] == "falling")

    def _share(a, b):
        return round(100.0 * a / b, 1) if b else None

    def _top(h):
        return sorted(((v, k) for k, v in h.items()), reverse=True)[:5]
    dates = sorted(by_date_all)
    return {
        "banner": HISTORY_BANNER,
        "now": now.isoformat(timespec="seconds"), "session": session.isoformat(), "as_of": as_of.isoformat(),
        "universe": len(syms), "frames": len(frames),
        "seconds": {"resolve": t_resolve, "bulk_cached_frames": t_frames, "walk": round(time.time() - t0, 2)},
        "house_floor_usd": floor,
        "name_days_at_floor": T["name_days"], "names": len(names),
        "dates_with_a_listing": [len(dates), dates[0] if dates else None, dates[-1] if dates else None],
        "macd_above": [T["macd_above"], _share(T["macd_above"], T["name_days"])],
        "close_above_sma50": [T["close_above_sma50"], _share(T["close_above_sma50"], T["name_days"])],
        "same_answer_of_macd_known": [T["same_answer"], T["macd_known"], _share(T["same_answer"], T["macd_known"])],
        "sma200_falling": [T["sma200_falling"], _share(T["sma200_falling"], T["name_days"])],
        "sma200_unknown": T["sma200_unknown"],
        "macd_above_and_sma200_falling": [T["macd_above_and_sma200_falling"],
                                          _share(T["macd_above_and_sma200_falling"], T["macd_above"])],
        "recross_le_60_of_cross_events": [T["recross_le_60"], T["cross_events"],
                                          _share(T["recross_le_60"], T["cross_events"])],
        "most_on_one_date_no_floor": _top(by_date_all), "most_on_one_date_at_floor": _top(by_date_floor),
        "reclaim200_of_name_days": {"true": T["reclaim_true"], "false": T["reclaim_false"],
                                    "unknown": T["reclaim_unknown"],
                                    "true_pct": _share(T["reclaim_true"], T["name_days"])},
        "sessions_by_names_the_reclaim_box_keeps": kept_buckets(kept_reclaim, sorted(by_date_floor)),
        "sessions_by_names_reclaim_and_macd_boxes_keep": kept_buckets(kept_both, sorted(by_date_floor)),
        "read_failed": T["read_failed"], "blocked_calls": dict(blocked),
    }


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--history" in argv:
        print(HISTORY_BANNER)
        out = run_history()
    else:
        print(DEFAULT_BANNER)
        out = run_default()
    print(json.dumps(out, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
