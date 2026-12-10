"""🇯🇵 BNF 25-day dip — the ONE detector (2026-12-10). PURE: numpy / pandas only, no app import.

Ajay 2026-12-10: "Creat a new tab for BNF's strategy". The rules are the video's steps (YouTube H82q1Dk1IjI, as Ajay
pasted them on 2026-12-09):
  1. the close is at least DEV_MIN_PCT under its SMA_N-day simple average (BNF's numbers);
  2. a signal candle the same day: volume at least VOL_MULT x its PRIOR VOL_N-day average AND a lower wick
     (min(open, close) - low) at least WICK_MIN_FRAC of the day's range. The video says "volume spike" and "long lower
     wick"; VOL_N, VOL_MULT and WICK_MIN_FRAC are Cheetah defaults, not BNF's (HIS CALL).
  3. the measured trade buys that close, stop = that day's low, target = the SMA_N-day average.

Both the 🇯🇵 tab (chart_maps.bnf_dip_tab) and the shipped study (scripts/bnf_25dma_quick_study.py) import THIS module —
one engine for one concept. `prep` never drops a row: the study's population rule is a mask in the study, so a walk over
positions always steps to the true next bar.

Two guards against the 2026-12-09 quick-study code, which differ only where it produced inf or a ratio off a bad bar:
  * a zero (or missing) prior average volume -> the average is unknown, never a signal (the original divided by 0);
  * a zero-range or inverted day, or a body outside the day's range -> the wick is unknown, never a signal.
Thresholds are read at CALL time (a default argument would freeze a constant at import).
"""
from __future__ import annotations

import math
from typing import Optional

import numpy as np
import pandas as pd

SMA_N = 25              # BNF — video H82q1Dk1IjI step 1: the 25-day simple average
DEV_MIN_PCT = 20.0      # BNF — video step 1: close at least 20% under it
VOL_N = 20              # Cheetah default — MINE, not BNF's (HIS CALL): the volume average is the PRIOR 20 sessions
VOL_MULT = 2.0          # Cheetah default — MINE, not BNF's (HIS CALL): his "volume spike" read as >= 2x that average
WICK_MIN_FRAC = 0.5     # Cheetah default — MINE, not BNF's (HIS CALL): his "long lower wick" read as >= 50% of the day's range
MIN_BARS = SMA_N + VOL_N            # 45 — derived, never typed
SOURCE_URL = "https://www.youtube.com/watch?v=H82q1Dk1IjI"
COLS = ("sma", "dev", "av20", "wick", "volx")


def _col(f: pd.DataFrame, k: str) -> pd.Series:
    """Column `k` as float (non-numbers -> NaN); a missing column reads all-NaN."""
    if k not in f.columns:
        return pd.Series(np.nan, index=f.index, dtype=float)
    return pd.to_numeric(f[k], errors="coerce").astype(float)


def prep(frame) -> pd.DataFrame:
    """A sorted, de-duplicated (keep="last") COPY of `frame` with the five COLS added. No row is dropped."""
    f = frame.sort_index().copy()
    f = f[~f.index.duplicated(keep="last")].copy()
    o, h, lo, c, v = (_col(f, k) for k in ("open", "high", "low", "close", "volume"))
    f["sma"] = c.rolling(SMA_N).mean()
    f["dev"] = c / f["sma"] - 1
    av = v.rolling(VOL_N).mean().shift(1)
    f["av20"] = av.where(av > 0)                          # zero / missing average -> unknown
    rng = h - lo
    rng = rng.where(rng > 0)                              # zero-range or inverted day -> unknown
    body_low = np.minimum(o, c)
    f["wick"] = ((body_low - lo) / rng).where((body_low >= lo) & (body_low <= h))
    f["volx"] = v / f["av20"]
    return f


def dip_mask(f: pd.DataFrame, dev_min: Optional[float] = None) -> pd.Series:
    """True where the close is at least `dev_min` (a fraction) under the average. None -> DEV_MIN_PCT / 100."""
    dm = DEV_MIN_PCT / 100 if dev_min is None else float(dev_min)
    dev = f["dev"].astype(float)
    return pd.Series(np.isfinite(dev.to_numpy()), index=f.index) & ~(dev > -dm)


def signal_mask(f: pd.DataFrame, dev_min: Optional[float] = None, vol_mult: Optional[float] = None,
                wick_min: Optional[float] = None) -> pd.Series:
    """dip AND volume x >= vol_mult AND wick >= wick_min (NaN compares False). None -> the constants, at call time."""
    vm = VOL_MULT if vol_mult is None else float(vol_mult)
    wm = WICK_MIN_FRAC if wick_min is None else float(wick_min)
    return dip_mask(f, dev_min) & (f["volx"].astype(float) >= vm) & (f["wick"].astype(float) >= wm)


def _fin(x) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _r(x: Optional[float], nd: int) -> Optional[float]:
    return None if x is None else round(x, nd)


def read_last(frame) -> Optional[dict]:
    """The LAST row of prep(frame) as finite-or-None values. Flags are decided on UNROUNDED values. None for no rows."""
    if frame is None or len(frame) == 0:
        return None
    p = prep(frame)
    if len(p) == 0:
        return None
    last = p.iloc[-1]
    close, low = _fin(last.get("close")), _fin(last.get("low"))
    sma, dev = _fin(last["sma"]), _fin(last["dev"])
    volx, wick = _fin(last["volx"]), _fin(last["wick"])
    dip = bool(dip_mask(p).iloc[-1])
    sig = bool(signal_mask(p).iloc[-1]) and close is not None and low is not None and close > low > 0
    out = {"close": _r(close, 4), "low": _r(low, 4), "sma25": _r(sma, 4),
           "dev_pct": _r(dev * 100 if dev is not None else None, 2),
           "vol_x": _r(volx, 2), "wick_pct": _r(wick * 100 if wick is not None else None, 1),
           "dip": dip, "signal": sig,
           "entry": None, "stop": None, "target": None, "risk_pct": None, "reward_pct": None, "reward_risk": None}
    if sig and sma is not None:
        risk = 1 - low / close
        reward = sma / close - 1
        out.update({"entry": _r(close, 4), "stop": _r(low, 4), "target": _r(sma, 4),
                    "risk_pct": _r(risk * 100, 2), "reward_pct": _r(reward * 100, 2),
                    "reward_risk": _r(reward / risk, 2) if risk > 0 else None})
    elif sig:
        out["signal"] = False
    return out
