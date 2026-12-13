"""🇸🇪 Qullamaggie — the ONE detector and the ONE rank (2026-12-13). PURE: numpy / pandas, `sepa.adr`,
`supply_demand.smc`, `chart_maps.qulla_rules`. No I/O, no clock, no app state.

Imported by the nightly writer (chart_maps.qulla_scan) AND the frozen study (scripts/qullamaggie_study.py) — one engine
for one concept, as 🇯🇵 BNF. Every threshold defaults to None and is read from `qulla_rules` at CALL time (a default
argument would freeze a constant at import). Every value returned is finite or None (the house NaN rule).

`a` below is the arrays dict of `frame_arrays`: {"dates": [date], "o", "h", "l", "c", "v": float64 arrays}.

Series that have a house definition are pinned EQUAL to it at every index (tests):
  * `adr_pct_series`   == sepa.adr.adr_pct(frame.iloc[:t+1], n)            (his FAQ formula, current bar included, 2 dp)
  * `dollar_vol_series` == sepa.adr.liquidity_check(...)["avg_dollar_vol"]  (0 dp)
  * `avg_shares_series` == sepa.adr.liquidity_check(...)["avg_shares"]      (int)
  * `sma`              == chart_maps.board._ma_series SMA values            (pandas rolling mean)
The window mean mirrors pandas' own `Series.mean()` (NaN -> 0 in the sum, divided by the count of real values), so a
window holding a missing bar reads exactly what the house function reads.
"""
from __future__ import annotations

import math
from datetime import datetime, time as dtime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from chart_maps import qulla_rules as QR
from supply_demand import smc as SMC

ET = ZoneInfo("America/New_York")
RTH_OPEN = dtime(9, 30)
_COLS = (("o", "open"), ("h", "high"), ("l", "low"), ("c", "close"), ("v", "volume"))


# ── small helpers ───────────────────────────────────────────────────────────────────────────────────────────────
def _f(x) -> Optional[float]:
    """A finite float, else None (bools are not numbers here)."""
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _arr(x) -> np.ndarray:
    return np.asarray(x, dtype=float)


def _at(series: np.ndarray, t: int) -> Optional[float]:
    if t < 0 or t >= len(series):
        return None
    return _f(series[t])


def _win_mean(x, n: int) -> np.ndarray:
    """Trailing n-bar mean at every index, pandas `Series.mean()` semantics per window (NaN skipped; all-NaN -> NaN);
    NaN for the first n-1 bars."""
    x = _arr(x)
    out = np.full(len(x), np.nan)
    n = int(n)
    if n < 1 or len(x) < n:
        return out
    real = np.isfinite(x)
    filled = np.where(real, x, 0.0)
    sums = sliding_window_view(filled, n).sum(axis=1)
    counts = sliding_window_view(real, n).sum(axis=1).astype(float)
    with np.errstate(invalid="ignore", divide="ignore"):
        means = np.where(counts > 0, sums / np.where(counts > 0, counts, 1.0), np.nan)
    out[n - 1:] = means
    return out


def _any_in_window(mask, n: int) -> np.ndarray:
    m = np.asarray(mask, dtype=bool)
    out = np.zeros(len(m), dtype=bool)
    n = int(n)
    if n < 1 or len(m) < n:
        return out
    out[n - 1:] = sliding_window_view(m, n).any(axis=1)
    return out


# ── frames and series ───────────────────────────────────────────────────────────────────────────────────────────
def frame_arrays(frame) -> Optional[dict]:
    """A sorted, de-duplicated (keep="last") copy -> {"dates": [date], "o","h","l","c","v": float64}. NO row dropped.
    None for no frame, no rows, or a missing OHLCV column."""
    if frame is None or getattr(frame, "empty", True):
        return None
    cols = getattr(frame, "columns", [])
    if any(name not in cols for _, name in _COLS):
        return None
    try:
        f = frame.copy()
        if not isinstance(f.index, pd.DatetimeIndex):
            f.index = pd.to_datetime(f.index)
        f = f.sort_index()
        f = f[~f.index.duplicated(keep="last")]
    except Exception:
        return None
    out = {"dates": [pd.Timestamp(ts).date() for ts in f.index]}
    for key, name in _COLS:
        out[key] = pd.to_numeric(f[name], errors="coerce").to_numpy(dtype=float)
    return out


def adr_pct_series(h, l, n=None) -> np.ndarray:
    """ADR% = round(100 * (mean(h/l over n) - 1), 2), current bar included — EXACTLY sepa.adr.adr_pct at every t.
    NaN warm-up; NaN where any low in the window is <= 0 (adr_pct -> None there), never inf."""
    n = QR.ADR_N if n is None else int(n)
    h, l = _arr(h), _arr(l)
    bad = l <= 0
    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = np.where(bad, np.nan, h / np.where(bad, 1.0, l))
    mean = _win_mean(ratio, n)
    out = np.round((mean - 1) * 100, 2)
    out[_any_in_window(bad, n)] = np.nan
    return out


def dollar_vol_series(c, v, n=None) -> np.ndarray:
    """round(mean(close x volume over n), 0) — EXACTLY liquidity_check(frame.iloc[:t+1], 0, period=n)["avg_dollar_vol"]
    at every t >= n-1. NaN warm-up."""
    n = QR.DVOL_N if n is None else int(n)
    return np.round(_win_mean(_arr(c) * _arr(v), n), 0)


def avg_shares_series(v, n) -> np.ndarray:
    """int(mean(volume over n)) — EXACTLY liquidity_check(...)["avg_shares"]. NaN warm-up."""
    return np.trunc(_win_mean(_arr(v), int(n)))


def gain_from_low(c, l, n) -> np.ndarray:
    """(c[t] / min(l[t-n+1..t]) - 1) * 100 — his C / MINL(n). NaN with fewer than n bars, or a min <= 0 / missing."""
    c, l = _arr(c), _arr(l)
    n = int(n)
    out = np.full(len(c), np.nan)
    if n < 1 or len(c) < n:
        return out
    mins = sliding_window_view(l, n).min(axis=1)       # a NaN low in the window -> NaN (unknown)
    with np.errstate(invalid="ignore", divide="ignore"):
        g = np.where(mins > 0, (c[n - 1:] / np.where(mins > 0, mins, 1.0) - 1) * 100, np.nan)
    out[n - 1:] = g
    return out


def sma(c, n) -> np.ndarray:
    """Simple average (pandas rolling, as board._ma_series draws it); NaN warm-up."""
    return pd.Series(_arr(c)).rolling(int(n)).mean().to_numpy(dtype=float)


# ── the rank ────────────────────────────────────────────────────────────────────────────────────────────────────
def pct_ranks(values: dict) -> dict:
    """{sym: 0..100} — average rank of the finite values only (ties average); None / NaN names absent."""
    fin = {s: _f(v) for s, v in (values or {}).items()}
    fin = {s: v for s, v in fin.items() if v is not None}
    if not fin:
        return {}
    r = pd.Series(fin, dtype=float).rank(pct=True, method="average") * 100
    return {s: float(x) for s, x in r.items()}


def rank_lists(rows: dict, *, top_pct=None, price_min=None, dvol_min=None, adr_min=None) -> dict:
    """THE rank (nightly AND study). rows = {SYM: {"g1","g3","g6","close","dv","adr"}}, close = the PRINTED close.

    Per lookback key: rank over EVERY row with a finite gain (before any floor) -> candidates rank_pct >= 100 - top_pct
    -> floors in order, the first failure counts: price (close < price_min) -> unknown (close, dv or adr missing)
    -> dollar_vol (dv < dvol_min) -> adr (adr < adr_min). count + sum(filtered) == candidates.
    -> {key: {"ranked","candidates","count","filtered":{...},"rows":[{"symbol","gain_pct","rank_pct"}]}},
    rows ordered (-gain_pct, symbol). Nothing is cut at his 50 — the caller shows the count."""
    tp = QR.TOP_PCT if top_pct is None else float(top_pct)
    pm = QR.PRICE_MIN if price_min is None else float(price_min)
    dm = QR.DVOL_MIN if dvol_min is None else float(dvol_min)
    am = QR.ADR_MIN_PCT if adr_min is None else float(adr_min)
    rows = rows or {}
    out: dict = {}
    for key, _label, _n in QR.GAIN_LOOKBACKS:
        gains = {s: (r or {}).get(key) for s, r in rows.items()}
        ranks = pct_ranks(gains)
        filtered = {"price": 0, "unknown": 0, "dollar_vol": 0, "adr": 0}
        listed = []
        cands = [s for s, rp in ranks.items() if rp >= 100 - tp]
        for s in cands:
            r = rows[s] or {}
            close, dv, adr = _f(r.get("close")), _f(r.get("dv")), _f(r.get("adr"))
            if close is not None and close < pm:
                filtered["price"] += 1
            elif close is None or dv is None or adr is None:
                filtered["unknown"] += 1
            elif dv < dm:
                filtered["dollar_vol"] += 1
            elif adr < am:
                filtered["adr"] += 1
            else:
                listed.append({"symbol": s, "gain_pct": _f(gains[s]), "rank_pct": ranks[s]})
        listed.sort(key=lambda x: (-x["gain_pct"], x["symbol"]))
        out[key] = {"ranked": len(ranks), "candidates": len(cands), "count": len(listed),
                    "filtered": filtered, "rows": listed}
    return out


def split_factor(splits: list, after_iso: str) -> float:
    """prod(split_to / split_from) over splits executed AFTER `after_iso` (a bar fetched on that day already carries
    the earlier ones). Prices of that bar are divided by it, volume multiplied. A non-finite / non-positive ratio row is
    skipped."""
    k = 1.0
    cut = str(after_iso)[:10]
    for s in splits or []:
        try:
            ex = str(s.get("execution_date"))[:10]
        except AttributeError:
            continue
        if not ex or ex <= cut:
            continue
        to_, from_ = _f(s.get("split_to")), _f(s.get("split_from"))
        if to_ is None or from_ is None or to_ <= 0 or from_ <= 0:
            continue
        ratio = to_ / from_
        if not math.isfinite(ratio) or ratio <= 0:
            continue
        k *= ratio
    return k


# ── reads at one index ──────────────────────────────────────────────────────────────────────────────────────────
def _iso(a, t) -> Optional[str]:
    try:
        d = a["dates"][t]
    except (KeyError, IndexError, TypeError):
        return None
    return d.isoformat() if hasattr(d, "isoformat") else str(d)


def _cut(a, t) -> dict:
    """Bars [0..t] only — every read below works on this cut, so nothing after t can reach it."""
    return {k: _arr(a[k])[:t + 1] for k, _ in _COLS}


def market_state(a, t=None, *, fast=None, slow=None, slope=None) -> Optional[dict]:
    """His NASDAQ read on QQQ: fast SMA above slow SMA, both rising over `slope` bars. None with fewer than slow+slope
    bars or a missing value."""
    if not a or len(a.get("c", [])) == 0:
        return None
    fast = QR.MARKET_FAST if fast is None else int(fast)
    slow = QR.MARKET_SLOW if slow is None else int(slow)
    slope = QR.SLOPE_BARS if slope is None else int(slope)
    n = len(a["c"])
    t = n - 1 if t is None else int(t)
    if t < 0 or t >= n or t + 1 < max(fast, slow) + slope:
        return None
    c = _cut(a, t)["c"]
    sf, ss = sma(c, fast), sma(c, slow)
    vals = (_at(sf, t), _at(ss, t), _at(sf, t - slope), _at(ss, t - slope))
    if any(v is None for v in vals):
        return None
    f0, s0, f1, s1 = vals
    above, rf, rs = f0 > s0, f0 > f1, s0 > s1
    return {"as_of": _iso(a, t), "close": _at(c, t), "sma_fast": f0, "sma_slow": s0,
            "sma_fast_prev": f1, "sma_slow_prev": s1, "above": above, "rising_fast": rf,
            "rising_slow": rs, "momentum": bool(above and rf and rs)}


def _empty_read(a, t, why) -> dict:
    return {"as_of": _iso(a, t), "close": None, "adr_pct": None, "sma10": None, "sma20": None, "sma50": None,
            "rising10": None, "rising20": None, "pivot": None, "base_low": None, "depth_pct": None,
            "leg": {"ok": None, "move_pct": None, "sessions": None, "start": None, "peak": None, "low": None},
            "base": {"ok": None, "sessions": None, "start": None},
            "higher_lows": {"ok": None, "n": None, "lows": []},
            "tightening": {"ok": None, "first_pct": None, "last_pct": None},
            "surfing": {"ok": None, "ma": None, "dist_pct": None},
            "vol_dry": {"ratio": None, "met": None},
            "must": False, "rules_met": 0, "tight_ratio": None, "why": why}


def setup_at(a, t) -> dict:
    """His breakout setup read on bars [0..t] ONLY. Each sub-rule `ok` is True / False / None (None = unknown, counted
    as not met). must = leg AND base; rules_met = how many of RULE_KEYS are True. Volume never rates."""
    n_all = len(a["c"]) if a and "c" in a else 0
    if n_all == 0 or t < 0 or t >= n_all or t + 1 < QR.SETUP_MIN_BARS:
        return _empty_read(a, t, "short")
    b = _cut(a, t)
    h, l, c, v = b["h"], b["l"], b["c"], b["v"]
    out = _empty_read(a, t, None)

    adr = _at(adr_pct_series(h, l, QR.ADR_N), t)
    ma = {}
    for tone, _label, period, _kind in QR.TILE_MA_SPECS:
        s = sma(c, period)
        ma[tone] = (_at(s, t), _at(s, t - QR.SLOPE_BARS))
    (s10, s10p), (s20, s20p) = ma["sma10"], ma["sma20"]
    close = _at(c, t)
    out.update({"close": close, "adr_pct": adr, "sma10": s10, "sma20": s20, "sma50": ma["sma50"][0],
                "rising10": None if s10 is None or s10p is None else s10 > s10p,
                "rising20": None if s20 is None or s20p is None else s20 > s20p})

    # leg / base start — the FIRST index of the window's highest high (a retest stays inside the base)
    w0 = max(0, t - QR.LOOKBACK_SESSIONS + 1)
    hw = h[w0:t + 1]
    p = None
    if np.isfinite(hw).any():
        p = w0 + int(np.flatnonzero(hw == np.nanmax(hw))[0])
    if p is not None:
        sessions = t - p
        out["base"] = {"ok": bool(QR.BASE_MIN <= sessions <= QR.BASE_MAX), "sessions": sessions,
                       "start": _iso(a, p)}
        q0 = max(0, p - QR.LEG_MAX_SESSIONS)
        lw = l[q0:p + 1]
        if np.isfinite(lw).any():
            q = q0 + int(np.flatnonzero(lw == np.nanmin(lw))[0])
            move = (h[p] / l[q] - 1) * 100 if l[q] > 0 else None
            move = _f(move)
            out["leg"] = {"ok": None if move is None else bool(q < p and move >= QR.LEG_MIN_PCT),
                          "move_pct": move, "sessions": p - q, "start": _iso(a, q), "peak": _iso(a, p),
                          "low": _f(l[q])}
        pivot = _f(h[p])
        bl = l[p:t + 1]
        base_low = _f(np.nanmin(bl)) if np.isfinite(bl).any() else None
        out["pivot"], out["base_low"] = pivot, base_low
        if pivot and base_low is not None:
            out["depth_pct"] = _f((1 - base_low / pivot) * 100)

        # higher lows — confirmed swing lows inside the base (house swing engine)
        bh = h[p:t + 1]
        if np.isfinite(bl).all() and np.isfinite(bh).all():
            lows, _highs = SMC.swing_points(pd.DataFrame({"low": bl, "high": bh}), window=QR.SWING_WINDOW)
            prices = [pr for _, pr in lows]
            rising = all(prices[i] > prices[i - 1] for i in range(1, len(prices)))
            out["higher_lows"] = {"ok": bool(len(prices) >= QR.HIGHER_LOWS_MIN and rising), "n": len(prices),
                                  "lows": [[_iso(a, p + i), float(pr)] for i, pr in lows]}

        # tightening — the last part of the base ranges less than the first
        k = (t - p + 1) // QR.TIGHT_THIRDS
        if k >= 1:
            with np.errstate(invalid="ignore", divide="ignore"):
                rng = (bh / bl - 1) * 100
            first, last = rng[:k], rng[-k:]
            if np.isfinite(first).all() and np.isfinite(last).all() and (bl > 0).all():
                fp, lp = _f(first.mean()), _f(last.mean())
                if fp is not None and lp is not None:
                    out["tightening"] = {"ok": bool(lp < fp), "first_pct": fp, "last_pct": lp}
                    if adr is not None and adr > 0:
                        out["tight_ratio"] = _f(lp / adr)

    # surfing — close within SURF_ADR_MULT x ADR of a RISING 10 or 20 SMA
    if close is not None and adr is not None and (s10 is not None or s20 is not None):
        lim = QR.SURF_ADR_MULT * adr

        def _side(s, sp):
            if s is None or sp is None or s <= 0:
                return False, None
            d = (close / s - 1) * 100
            return bool(s > sp and abs(d) <= lim), _f(d)

        ok10, d10 = _side(s10, s10p)
        ok20, d20 = _side(s20, s20p)
        which = "10" if ok10 else ("20" if ok20 else None)
        out["surfing"] = {"ok": bool(ok10 or ok20), "ma": which, "dist_pct": d20 if which == "20" else d10}

    # volume dry-up — VENDOR, information only
    wk = QR.VOL_DRY_SESSIONS
    if t + 1 >= 2 * wk:
        recent, before = v[t - wk + 1:t + 1], v[t - 2 * wk + 1:t - wk + 1]
        if np.isfinite(recent).all() and np.isfinite(before).all() and before.sum() > 0:
            ratio = _f(recent.sum() / before.sum())
            out["vol_dry"] = {"ratio": ratio, "met": None if ratio is None else bool(ratio <= QR.VOL_DRY_RATIO)}

    out["must"] = bool(out["leg"]["ok"] is True and out["base"]["ok"] is True)
    out["rules_met"] = sum(1 for k in QR.RULE_KEYS if out[k]["ok"] is True)
    if not out["must"]:
        out["why"] = "no_leg" if out["leg"]["ok"] is not True else "no_base"
    return out


def setup_read(frame) -> dict:
    """setup_at on the frame's last bar."""
    a = frame_arrays(frame)
    if a is None:
        return _empty_read({"dates": []}, -1, "short")
    return setup_at(a, len(a["c"]) - 1)


def five_day(a, t) -> dict:
    """{"g5_pct","up_streak","down_streak","streak_move_pct"} — his 5-day scans. A flat close ends a streak."""
    c = _cut(a, t)["c"] if a and 0 <= t < len(a.get("c", [])) else np.array([])
    out = {"g5_pct": None, "up_streak": 0, "down_streak": 0, "streak_move_pct": None}
    if len(c) == 0:
        return out
    n5 = QR.P5_N
    if t >= n5 and _f(c[t]) is not None and _f(c[t - n5]) and c[t - n5] > 0:
        out["g5_pct"] = _f((c[t] / c[t - n5] - 1) * 100)
    up = down = 0
    i = t
    while i >= 1 and c[i] > c[i - 1]:
        up += 1
        i -= 1
    i = t
    while i >= 1 and c[i] < c[i - 1]:
        down += 1
        i -= 1
    out["up_streak"], out["down_streak"] = up, down
    k = up or down
    if _f(c[t]) is not None:
        if k == 0:
            out["streak_move_pct"] = 0.0
        elif c[t - k] > 0:
            out["streak_move_pct"] = _f((c[t] / c[t - k] - 1) * 100)
    return out


def gap_days(o, c, t, *, gap_min_pct=None, lookback=None) -> list:
    """Indices i in (t - lookback, t], i >= 1, where (o[i] - c[i-1]) / c[i-1] * 100 >= gap_min — the house EP
    detector's EXACT expression (scripts/bonde_audit/ep_rules.detect), prior close > 0."""
    gm = QR.EP_GAP_MIN_PCT if gap_min_pct is None else float(gap_min_pct)
    lb = QR.EP_PRIOR_LOOKBACK if lookback is None else int(lookback)
    o, c = _arr(o), _arr(c)
    out = []
    for i in range(max(1, t - lb + 1), min(t, len(c) - 1) + 1):
        pc = float(c[i - 1])
        if not pc > 0:
            continue
        if (float(o[i]) - pc) / pc * 100.0 >= gm:
            out.append(i)
    return out


def plan_numbers(read, *, adr_mult=None) -> dict:
    """{"pivot","stop_floor","ceiling"}: stop_floor = pivot x (1 - adr_mult x ADR%), ceiling = close x (1 +
    EXTENDED_ADR_MULT x ADR%) (the close is the prior close of the session the card is for). Unknown -> None."""
    am = QR.STOP_ADR_MULT_BREAKOUT if adr_mult is None else float(adr_mult)
    r = read or {}
    pivot, adr, close = _f(r.get("pivot")), _f(r.get("adr_pct")), _f(r.get("close"))
    out = {"pivot": pivot, "stop_floor": None, "ceiling": None}
    if adr is None:
        return out
    if pivot is not None:
        out["stop_floor"] = _f(pivot * (1 - am * adr / 100))
    if close is not None:
        out["ceiling"] = _f(close * (1 + QR.EXTENDED_ADR_MULT * adr / 100))
    return out


def _gain_n(key: str) -> int:
    return next(n for k, _label, n in QR.GAIN_LOOKBACKS if k == key)


def ep_pre_read(snap_row, ep_print, a) -> dict:
    """The premarket EP read of one gapper. `ep_print` = the caller's prices.extended_print(snap_row); `a` = the
    name's closed daily bars up to the PRIOR session (None -> the bar fields stay None)."""
    snap = snap_row or {}
    pc = _f(snap.get("prev_day_close"))
    last = _f((ep_print or {}).get("price"))
    out = {"gap_pct": None, "last": last, "prev_close": pc, "last_trade_et": None,
           "pm_shares": _f(snap.get("min_av")), "adv_shares": None, "pm_vol_x": None, "adr_pct": None,
           "dollar_vol": None, "g3_pct": None, "g6_pct": None, "prior_gaps": []}
    if last is not None and pc is not None and pc > 0:
        out["gap_pct"] = _f((last - pc) / pc * 100.0)
    ep_epoch = _f((ep_print or {}).get("epoch"))
    if ep_epoch is not None:
        try:
            out["last_trade_et"] = datetime.fromtimestamp(ep_epoch, tz=ET).strftime("%H:%M")
        except (OverflowError, OSError, ValueError):
            pass
    if not a or len(a.get("c", [])) == 0:
        return out
    t = len(a["c"]) - 1
    o, h, l, c, v = (_arr(a[k]) for k, _ in _COLS)
    out["adv_shares"] = _at(avg_shares_series(v, QR.EP_ADV_N), t)
    out["adr_pct"] = _at(adr_pct_series(h, l, QR.ADR_N), t)
    out["dollar_vol"] = _at(dollar_vol_series(c, v, QR.DVOL_N), t)
    out["g3_pct"] = _at(gain_from_low(c, l, _gain_n("g3")), t)
    out["g6_pct"] = _at(gain_from_low(c, l, _gain_n("g6")), t)
    out["prior_gaps"] = [_iso(a, i) for i in gap_days(o, c, t, lookback=QR.EP_PRIOR_LOOKBACK)]
    if out["pm_shares"] is not None and out["adv_shares"]:
        out["pm_vol_x"] = _f(out["pm_shares"] / out["adv_shares"])
    return out


def _et_index(idx) -> Optional[pd.DatetimeIndex]:
    try:
        di = pd.DatetimeIndex(idx)
    except Exception:
        return None
    if di.tz is None:
        di = di.tz_localize(timezone.utc)          # the minute loader stamps naive UTC
    return di.tz_convert(ET)


def ep_pace_read(minute_frame, adv_shares, *, minutes=None) -> dict:
    """Shares traded in [09:30, 09:30 + minutes) ET (bar start stamps) on the frame's last ET date vs the average day:
    {"shares","pace_x","full_by": pace_x >= 1.0}. No bars in the window, or no average -> all None (never 0)."""
    mins = QR.EP_PACE_MIN if minutes is None else int(minutes)
    out = {"shares": None, "pace_x": None, "full_by": None}
    adv = _f(adv_shares)
    if minute_frame is None or getattr(minute_frame, "empty", True) or adv is None or adv <= 0:
        return out
    if "volume" not in getattr(minute_frame, "columns", []):
        return out
    et = _et_index(minute_frame.index)
    if et is None or len(et) == 0:
        return out
    day = max(et.date)
    lo = datetime.combine(day, RTH_OPEN, tzinfo=ET)
    hi = lo + timedelta(minutes=mins)
    mask = np.asarray((et >= lo) & (et < hi))
    if not mask.any():
        return out
    vol = pd.to_numeric(minute_frame["volume"], errors="coerce").to_numpy(dtype=float)[mask]
    vol = vol[np.isfinite(vol)]
    if len(vol) == 0:
        return out
    shares = float(vol.sum())
    pace = _f(shares / adv)
    out.update({"shares": shares, "pace_x": pace, "full_by": None if pace is None else bool(pace >= 1.0)})
    return out
