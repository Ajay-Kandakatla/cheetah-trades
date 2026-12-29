"""The LAST EMA 9 and EMA 21 of a list of closes, as two numbers (2026-12-28). Display only: no signal, no line, no gate.

One math, no copy: `gajjala.bars._masked_ema` (`orderflow.signals.ema`, the first `period - 1` values blank, 6 decimals)
over the periods of `gajjala.bars.EMA_TONES`. `ema_overlay.from_closes` is the same average at five significant digits,
which can print a cent off beside a price, so a number shown as a number comes from here.
"""
from __future__ import annotations

import math
from typing import Dict, Iterable, Optional


def last_pair(closes: Iterable) -> Dict[str, Optional[float]]:
    """{"ema9": float | None, "ema21": float | None} after the last close. Fewer closes than a period -> None for it.
    No close, or any close that is not a finite number above 0 -> both None (the average would carry the old value
    across the hole)."""
    import pandas as pd

    from chart_maps.gajjala.bars import EMA_TONES, _masked_ema
    out: Dict[str, Optional[float]] = {tone: None for tone, _label, _period in EMA_TONES}
    try:
        vals = [float(c) for c in closes]
    except (TypeError, ValueError):
        return out
    if not vals or any(not math.isfinite(v) or v <= 0 for v in vals):
        return out
    ser = pd.Series(vals, dtype=float)
    return {tone: _masked_ema(ser, period)[-1] for tone, _label, period in EMA_TONES}


__all__ = ["last_pair"]
