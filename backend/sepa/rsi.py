"""The ONE Wilder RSI engine (2026-12-09, oversold spec §3.1).

Moved unchanged from `main.rsi_wilder` (which now delegates here) so the 🪫 Oversold tab and the live quote cache
read the same maths. Stdlib only — a true leaf import.

Wilder smoothing (J. Welles Wilder Jr., *New Concepts in Technical Trading Systems*, 1978; StockCharts ChartSchool
"Relative Strength Index (RSI)"): first average = mean of the first `period` changes, then
`(previous * (period - 1) + current) / period`. Fewer than `period + 1` prices -> None; zero average loss -> 100.0;
rounded to 2 dp.

NOT the same as `supply_demand.mood._rsi` (Cutler / SMA rolling mean) — the two read a few points apart.
"""
from __future__ import annotations

from typing import List, Optional


def rsi_wilder(prices: List[float], period: int = 14) -> Optional[float]:
    """Classic Wilder RSI. Returns None if we don't yet have `period+1` prices."""
    if len(prices) < period + 1:
        return None
    gains, losses = 0.0, 0.0
    for i in range(1, period + 1):
        d = prices[i] - prices[i - 1]
        gains += max(d, 0)
        losses += max(-d, 0)
    avg_gain = gains / period
    avg_loss = losses / period
    for i in range(period + 1, len(prices)):
        d = prices[i] - prices[i - 1]
        avg_gain = (avg_gain * (period - 1) + max(d, 0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-d, 0)) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100 - (100 / (1 + rs)), 2)
