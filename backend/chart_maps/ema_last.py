"""The LAST EMA value, as a number to print (2026-12-28). Display only: no signal, no line, no gate.

ONE rounding rule, owned here: `number` rounds the full-precision average once, to `READ_DECIMALS`. The Antonacci columns
and Minervini's `ema_read` get it through `last_pair`; a chart's served line carries it as `last` through `last_number`
(`ema_overlay`). A drawn line's `values` are rounded shorter, for drawing: a number is never read off them, or the chip and
the column print one cent apart for the same average.

One math, no copy: `orderflow.signals.ema` over the periods of `gajjala.bars.EMA_TONES`, the first `period - 1` values blank.
"""
from __future__ import annotations

import math
from typing import Dict, Iterable, Optional

READ_DECIMALS = 6           # what `gajjala.bars._masked_ema` stores, so a stored 9 / 21 reads the same


def number(v) -> Optional[float]:
    """One full-precision average -> the served number. None / NaN / inf / not a number -> None."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return round(f, READ_DECIMALS) if math.isfinite(f) else None


def last_number(values: Iterable) -> Optional[float]:
    """`number` of the newest full-precision value a line holds, so it names the same bar as the line's own end."""
    return next((n for n in map(number, reversed(list(values))) if n is not None), None)


def last_pair(closes: Iterable) -> Dict[str, Optional[float]]:
    """{"ema9": float | None, "ema21": float | None} after the last close. Fewer closes than a period -> None for it.
    No close, or any close that is not a finite number above 0 -> both None (the average would carry the old value
    across the hole)."""
    import pandas as pd

    from chart_maps.gajjala.bars import EMA_TONES
    from orderflow.signals import ema
    out: Dict[str, Optional[float]] = {tone: None for tone, _label, _period in EMA_TONES}
    try:
        vals = [float(c) for c in closes]
    except (TypeError, ValueError):
        return out
    if not vals or any(not math.isfinite(v) or v <= 0 for v in vals):
        return out
    ser = pd.Series(vals, dtype=float)
    return {tone: number(ema(ser, period).iloc[-1]) if len(vals) >= period else None for tone, _label, period in EMA_TONES}


__all__ = ["READ_DECIMALS", "number", "last_number", "last_pair"]
