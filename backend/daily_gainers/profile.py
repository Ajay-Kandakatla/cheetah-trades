"""A volume profile of a set of bars, in the shape the page's own profile parser takes (`GGW_VP_STORED_KEYS`).

THE engine is `orderflow.tape`'s profile with a buy / sell split (its rows, its value-area share), called once, here, for the
whole package. Prices go in as cents (`si_poc.PRICE_UNIT`) so sub-dollar names keep their tick. The split is an ESTIMATE from
bars, never actual buys and sells, and the words say so. Display only."""
from __future__ import annotations

import math
from datetime import date
from typing import Any, Dict, Optional

from daily_gainers import constants as C

_OHLC = ["open", "high", "low", "close"]
ROW_TEXT = "{lo}–{hi} · buy {buy} · sell {sell} · delta {delta}"           # the page fills the numbers
OFF_TEXT = {"above": "▲ {pct}% of this profile's volume traded above this chart",
            "below": "▼ {pct}% of this profile's volume traded below this chart"}
LABEL_DAILY = "daily bars, {bars} sessions to %s"


def block(df, *, timeframe: str, label: str, from_text: str, to_text: str, as_of: str, method_text: str) -> Optional[Dict[str, Any]]:
    """The profile of `df` (OHLCV), or None when no bar is usable. `label` may hold `{bars}`: the engine's own bar count, so
    a printed length is never typed."""
    import pandas as pd
    from chart_maps.gajjala import si_poc as SP
    from orderflow import tape
    if df is None or not len(df):
        return None
    feed = pd.DataFrame({c: pd.to_numeric(df[c], errors="coerce") for c in _OHLC + ["volume"]}, index=df.index)
    feed[_OHLC] = feed[_OHLC] * SP.PRICE_UNIT
    a = tape.volume_profile_delta(feed)
    if not a:
        return None
    px = lambda v: round(float(v) / SP.PRICE_UNIT, SP.PX_DP)    # noqa: E731
    sh = lambda v: int(round(float(v)))                         # noqa: E731
    lo = px(a["session_low"])
    dp = SP.PX_DP if lo < SP.PRICE_SPLIT else 2
    p = {"rows": [[px(r[0]), px(r[1]), sh(r[2]), sh(r[3])] for r in a["rows"]], "poc_i": int(a["poc_index"]),
         "val_i": int(a["val_index"]), "vah_i": int(a["vah_index"]), "poc": px(a["poc"]), "val": px(a["value_area_low"]),
         "vah": px(a["value_area_high"]), "lo": lo, "hi": px(a["session_high"]), "buy": sh(a["buy"]), "sell": sh(a["sell"]),
         "bars": int(a["bars"]), "from_et": from_text, "to_et": to_text, "prev_session": None, "prev_missing": False,
         "px_dp": dp, "method": "bars"}
    if not all(math.isfinite(v) for r in p["rows"] for v in r):
        return None
    label = label.format(bars=p["bars"])
    q = lambda v: f"{v:.{dp}f}"                                 # noqa: E731
    return {**p, "delta": p["buy"] - p["sell"], "as_of": as_of, "stale": False, "title": f"Volume profile · {label}",
            "row_text": ROW_TEXT, "poc_text": f"POC {q(p['poc'])}, the busiest row · value area {q(p['val'])}–{q(p['vah'])} "
                                              f"({a['value_area_pct']}% of the volume)",
            "off_text": dict(OFF_TEXT), "timeframe": timeframe, "label": label, "method_text": method_text}


def daily(df, session: date) -> Optional[Dict[str, Any]]:
    """The list's profile: the last `smc.SWEEP_LOOKBACK` daily bars to the session, or all there are."""
    from mcp_rs import bars_ro
    from supply_demand import smc
    w = df.tail(smc.SWEEP_LOOKBACK)
    return block(w, timeframe="1D", label=LABEL_DAILY % session.strftime("%m-%d"),
                 from_text=bars_ro.stored_day(w.index[0]).isoformat(), to_text=session.isoformat(),
                 as_of=session.isoformat(), method_text=C.METHOD_DAILY)
