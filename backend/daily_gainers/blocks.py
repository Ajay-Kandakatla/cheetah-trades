"""Bullish order blocks of one daily frame: price ranges from past bars, each with its status AS OF the session's close.

THE engine is `supply_demand.smc.order_blocks`, unchanged defaults, every block it returns. The broken rule mirrors
`demand_reentry.in_ob_read` (which answers only for a block price is inside of); a test pins the two equal. The engine's size
ratio is not stored: it moves with later bars. A pattern in past bars, never a claim about orders; no proven edge."""
from __future__ import annotations

import math
from datetime import date
from functools import lru_cache
from typing import Any, Dict, Optional

from daily_gainers import session as SS

TIMEFRAME = "1D"
INTACT, BROKEN, UNKNOWN = "intact", "broken", "unknown"
PX_ROUND = 4


def block_status(lows, closes, idx: int, lo: float, hi: float) -> Dict[str, Any]:
    """{"status", "reason", "broken_i", "touched_i"}. Judged from the bar after the up day. A close EQUAL to `lo` is not a
    break; a low under it is not one either."""
    n, start = len(closes), idx + 2                             # demand_reentry.in_ob_read: skip the displacement bar
    out = {"status": UNKNOWN, "reason": None, "broken_i": None, "touched_i": None}
    if start >= n:
        return {**out, "reason": "no_later_close"}
    if not all(math.isfinite(float(c)) for c in closes[start:]):
        return {**out, "reason": "bad_close"}
    broken = next((j for j in range(start, n) if closes[j] < lo), None)
    touched = next((j for j in range(start, n) if lows[j] <= hi), None)
    return {**out, "status": INTACT if broken is None else BROKEN, "broken_i": broken, "touched_i": touched}


def _days(df) -> list:
    from mcp_rs import bars_ro
    return [bars_ro.stored_day(t) for t in df.index]


def scale_break(df) -> Optional[date]:
    """The newest day in the scan window whose close is a scale glitch away from the close before it."""
    from sepa import prices
    from supply_demand import smc
    w = df.tail(smc.SWEEP_LOOKBACK)
    c, days = w["close"].tolist(), _days(w)
    return next((days[i] for i in range(len(c) - 1, 0, -1) if prices._is_scale_glitch(c[i], c[i - 1])), None)


@lru_cache(maxsize=None)
def enough_bars(n: int) -> bool:
    """Does the engine look at a frame of `n` daily bars at all? It answers [] for "nothing found" and for "too few bars" alike
    and has no name for its floor, so it is asked: a made-up frame of `n` bars that ends in a sure block."""
    import pandas as pd
    from supply_demand import smc
    rows = ([[10.0, 10.1, 9.9, 10.0]] * n + [[10.0, 10.1, 9.4, 9.5], [9.5, 12.1, 9.4, 12.0]])[-n:] if n > 0 else []
    return bool(smc.order_blocks(pd.DataFrame(rows, columns=["open", "high", "low", "close"])))


def empty(state: str, session: date, note: Optional[str] = None) -> Dict[str, Any]:
    return {"state": state, "timeframe": TIMEFRAME, "as_of": session.isoformat(), "scan_bars": 0, "scan_from": None, "found": 0,
            "intact": 0, "broken": 0, "unknown": 0, "nearest": None, "note": note, "items": []}


def read(df, session: date, close: float) -> Dict[str, Any]:
    """The stored `blocks` of a row. `note` = the ISO day of the price scale jump in state `scale_break`, else null."""
    from supply_demand import smc
    if df is None or not len(df):
        return empty("no_bars", session)
    days = _days(df)
    if days[-1] != session:
        return empty("no_bars", session)
    jump = scale_break(df)
    if jump is not None:
        return empty("scale_break", session, jump.isoformat())
    n = len(df)
    lows, closes = df["low"].to_numpy(dtype=float), df["close"].to_numpy(dtype=float)
    iso = lambda i: None if i is None else days[i].isoformat()  # noqa: E731
    items = []
    for b in smc.order_blocks(df):                              # newest first
        i = int(b["idx"])
        st = block_status(lows, closes, i, b["lo"], b["hi"])
        lo, hi, br = round(float(b["lo"]), PX_ROUND), round(float(b["hi"]), PX_ROUND), st["broken_i"]
        items.append({"lo": lo, "hi": hi, "timeframe": TIMEFRAME, "formed": iso(i), "age_bars": n - 1 - i,
                      "age_sessions": SS.sessions_between(days[i], session), "status": st["status"], "reason": st["reason"],
                      "broken_on": iso(br), "broken_close": None if br is None else round(float(closes[br]), PX_ROUND),
                      "touched_on": iso(st["touched_i"]), "invalidation": lo, "as_of": session.isoformat()})
    live = [k for k, x in enumerate(items) if x["status"] != BROKEN]
    scan = min(n, smc.SWEEP_LOOKBACK)
    count = lambda s: sum(x["status"] == s for x in items)      # noqa: E731
    return {**empty("ok" if items else "none", session), "scan_bars": scan, "scan_from": iso(n - scan), "found": len(items),
            "intact": count(INTACT), "broken": count(BROKEN), "unknown": count(UNKNOWN), "items": items,
            "nearest": min(live, key=lambda k: (abs((items[k]["hi"] + items[k]["lo"]) / 2 - close), k)) if live else None}
