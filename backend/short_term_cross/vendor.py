"""Small copies of the house engines and constants the Short-Term Cross uses (spec rev 2 §1.2, §3.1; critique C12).

Copies, not imports: three of the originals load fastapi, a Mongo writer or yfinance, and the study's freeze hashes this
file. `SOURCES` and `FUNCTION_SOURCES` give the file and line of every original; the test reads each of those lines and
runs each copied function beside its original on random series. No app import here.
"""
from __future__ import annotations

import math
import statistics
from typing import Optional

import pandas as pd

# chart_maps/ema_reads.py (Ajay via Dot 2026-12-28)
EMA_READ_SPANS = (9, 21, 50)
EMA_READ_LOOKBACK = 5
# chart_maps/golden_cross_tab.py
MACD_FAST, MACD_SLOW = 12, 26
CROSS_WINDOW_SESSIONS = 5
# rotation/tracker.py
WINDOW_SHORT = 21
# kell/ema_crossback.py (docs/KELL_CONTRACTS.md §4.3)
TREND_WIN = 15
TREND_MIN_CLOSES = 10
EMA_RISING_DAYS = 10
PULLBACK_LOOKBACK = 3
EMA_TOUCH_PCT = 0.01
AVG_VOL_WINDOW = 50
LIGHT_VOL_WINDOW = 3
# sepa/pullback_ma.py: "must have actually retraced from the recent high"
MIN_PULLBACK_PCT = 0.5
# sepa/adr.py
ADR_PERIOD = 20
SEPA_LIQUID_USD = 20_000_000
# supply_demand/demand_reentry.py
LIQ_THIN_USD = 2_000_000.0
LIQ_OK_USD = 10_000_000.0
LIQ_DEEP_USD = 50_000_000.0
# sepa/prices.py
GLITCH_RATIO = 5.0
# scripts/bnf_25dma_quick_study.py
MIN_ROWS = 60
# study numbers, for the study only
COST_BPS = 0.001
SLIP_USD = 0.01
COST_DOUBLE_UNDER = 1.0
N_CONTROLS = 5
BOOT_DRAWS = 10_000
PLACEBO_SETS = 1_000
PLACEBO_BEAT_SHARE = 0.95
MIN_BUCKET_N = 30
MIN_CLUSTERS = 20
GLITCH_MAX_SHARE = 0.05
X5_RECENT_SESSIONS = 20

# {name here: (file under backend/, line, name there)}
SOURCES = {
    "EMA_READ_SPANS": ("chart_maps/ema_reads.py", 32, "EMA_READ_SPANS"),
    "EMA_READ_LOOKBACK": ("chart_maps/ema_reads.py", 33, "EMA_READ_LOOKBACK"),
    "MACD_FAST": ("chart_maps/golden_cross_tab.py", 83, "MACD_FAST"),
    "MACD_SLOW": ("chart_maps/golden_cross_tab.py", 83, "MACD_SLOW"),
    "CROSS_WINDOW_SESSIONS": ("chart_maps/golden_cross_tab.py", 81, "CROSS_WINDOW_SESSIONS"),
    "WINDOW_SHORT": ("rotation/tracker.py", 90, "WINDOW_SHORT"),
    "TREND_WIN": ("kell/ema_crossback.py", 52, "_TREND_WIN"),
    "TREND_MIN_CLOSES": ("kell/ema_crossback.py", 53, "_TREND_MIN_CLOSES"),
    "EMA_RISING_DAYS": ("kell/ema_crossback.py", 54, "_EMA10_RISING_DAYS"),
    "PULLBACK_LOOKBACK": ("kell/ema_crossback.py", 55, "_PULLBACK_LOOKBACK"),
    "EMA_TOUCH_PCT": ("kell/ema_crossback.py", 56, "_EMA_TOUCH_PCT"),
    "AVG_VOL_WINDOW": ("kell/ema_crossback.py", 57, "_AVG_VOL_WINDOW"),
    "LIGHT_VOL_WINDOW": ("kell/ema_crossback.py", 58, "_LIGHT_VOL_WINDOW"),
    "MIN_PULLBACK_PCT": ("sepa/pullback_ma.py", 67, "MIN_PULLBACK_PCT"),
    "ADR_PERIOD": ("sepa/adr.py", 26, "period"),
    "SEPA_LIQUID_USD": ("sepa/adr.py", 38, "min_dollar_vol"),
    "LIQ_THIN_USD": ("supply_demand/demand_reentry.py", 138, "LIQ_THIN_USD"),
    "LIQ_OK_USD": ("supply_demand/demand_reentry.py", 137, "LIQ_OK_USD"),
    "LIQ_DEEP_USD": ("supply_demand/demand_reentry.py", 136, "LIQ_DEEP_USD"),
    "GLITCH_RATIO": ("sepa/prices.py", 660, "_SCALE_GLITCH_RATIO"),
    "MIN_ROWS": ("scripts/bnf_25dma_quick_study.py", 79, "MIN_ROWS"),
    "COST_BPS": ("chart_maps/gajjala/constants.py", 344, "DIVERGENCE_COST_BPS"),
    "SLIP_USD": ("chart_maps/gajjala/constants.py", 345, "DIVERGENCE_SLIP_USD"),
    "BOOT_DRAWS": ("scripts/strategy_lab_2026_10_29.py", 140, "BOOT_DRAWS"),
    "PLACEBO_SETS": ("scripts/strategy_lab_2026_10_29.py", 141, "PLACEBO_SETS"),
    "PLACEBO_BEAT_SHARE": ("scripts/strategy_lab_2026_10_29.py", 142, "PLACEBO_BEAT_SHARE"),
    "GLITCH_MAX_SHARE": ("scripts/strategy_lab_2026_10_29.py", 155, "GLITCH_VERDICT_MAX_SHARE"),
    "MIN_BUCKET_N": ("scripts/explosive_study.py", 210, "MIN_BUCKET_N"),
    "MIN_CLUSTERS": ("scripts/gajjala_study.py", 167, "MIN_CLUSTERS"),
}
# The same, for originals that live only in the research folder (eod-audits/research/), outside this repo.
RESEARCH_SOURCES = {
    "N_CONTROLS": ("2026-12-16_insider_buys/ib_const.py", 126, "N_CONTROLS"),
    "COST_DOUBLE_UNDER": ("2026-12-16_insider_buys/ib_const.py", 96, "COST_DOUBLE_UNDER"),
    "X5_RECENT_SESSIONS": ("2026-12-17_cross_alerts/cx_const.py", 206, "HORIZONS[-1]"),   # HORIZONS = (1, 5, 20)
}
FUNCTION_SOURCES = {
    "ema_series": ("chart_maps/ema_reads.py", 58, "ema_series"),
    "spread_at": ("chart_maps/ema_reads.py", 80, "_spread"),
    "width": ("chart_maps/ema_reads.py", 90, "_width"),
    "crosses_from_emas": ("chart_maps/gajjala/ema_cross.py", 57, "crosses_from_emas"),
    "macd_line": ("chart_maps/golden_cross_tab.py", 280, "macd_read"),
    "trailing_return": ("rotation/tracker.py", 343, "trailing_return"),
    "adr_pct": ("sepa/adr.py", 26, "adr_pct"),
}

UP, DOWN = "up", "down"
NARROWING, WIDENING, SAME, UNKNOWN = "narrowing", "widening", "same", "unknown"


def _num(x) -> Optional[float]:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    x = float(x)
    return x if math.isfinite(x) else None


def ema_series(closes, span: int) -> list:
    """`ewm(span, adjust=False)`; the first span − 1 points are None."""
    vals = pd.Series([float(c) for c in closes], dtype="float64").ewm(span=int(span), adjust=False).mean().tolist()
    return [None if i < int(span) - 1 else float(v) for i, v in enumerate(vals)]


def sma_series(closes, window: int) -> list:
    """`rolling(window).mean()`, as kell/ema_crossback.py; None before `window` bars."""
    vals = pd.Series([float(c) for c in closes], dtype="float64").rolling(int(window)).mean().tolist()
    return [None if v != v else float(v) for v in vals]


def spread_at(series: dict, closes, i: int) -> Optional[float]:
    """100 × (highest − lowest of the 9 / 21 / 50 EMA) / that bar's close; None when one is unknown."""
    if i < 0 or i >= len(closes):
        return None
    vals = [series[n][i] for n in EMA_READ_SPANS]
    if any(v is None for v in vals):
        return None
    return 100.0 * (max(vals) - min(vals)) / closes[i]


def width(now: Optional[float], then: Optional[float]) -> str:
    """The original compares Decimal(repr(x)); two floats order the same way through their shortest repr."""
    if now is None or then is None:
        return UNKNOWN
    return NARROWING if now < then else (WIDENING if now > then else SAME)


def crosses_from_emas(ema_fast, ema_slow, ts, closes=None, idx=None) -> list:
    """up: fast > slow now and fast ≤ slow the bar before; down: the mirror. An unknown EMA is never a cross."""
    fast, slow, ts = list(ema_fast or []), list(ema_slow or []), list(ts or [])
    cl = list(closes or [])
    n = min(len(fast), len(slow), len(ts))
    out = []
    for i in (idx if idx is not None else range(n)):
        if isinstance(i, bool) or not isinstance(i, int) or i < 1 or i >= n:
            continue
        a1, b1, a0, b0 = _num(fast[i]), _num(slow[i]), _num(fast[i - 1]), _num(slow[i - 1])
        if a1 is None or b1 is None or a0 is None or b0 is None:
            continue
        if a1 > b1 and a0 <= b0:
            d = UP
        elif a1 < b1 and a0 >= b0:
            d = DOWN
        else:
            continue
        out.append({"i": i, "ts": ts[i], "dir": d, "ema_fast": a1, "ema_slow": b1,
                    "close": _num(cl[i]) if i < len(cl) else None})
    return out


def macd_line(ema_12, ema_26) -> list:
    """EMA12 − EMA26 at every bar, NOT rounded (the original serves the last bar at 4 decimals). None in warm-up."""
    return [None if a is None or b is None else a - b for a, b in zip(ema_12, ema_26)]


def trailing_return(closes, i: int, n: int = WINDOW_SHORT) -> Optional[float]:
    """Percent return of the bar `i` close over the close `n` bars before it."""
    if i - n < 0 or i >= len(closes):
        return None
    a, last = _num(closes[i - n]), _num(closes[i])
    if a is None or last is None or a <= 0 or last <= 0:
        return None
    return (last / a - 1.0) * 100.0


def adr_pct(highs, lows, period: int = ADR_PERIOD) -> Optional[float]:
    """100 × (mean(high / low) − 1) over the last `period` bars, 2 decimals."""
    if highs is None or lows is None or len(lows) < period or len(highs) != len(lows):
        return None
    h, lo = pd.Series(list(highs)[-period:], dtype="float64"), pd.Series(list(lows)[-period:], dtype="float64")
    if (lo <= 0).any():
        return None
    return round((float((h / lo).mean()) - 1) * 100, 2)


def median(values) -> Optional[float]:
    """The middle of the known values, as chart_maps/luk/sector_undercuts_build.py; None when there are none."""
    vals = [v for v in values if v is not None]
    return statistics.median(vals) if vals else None
