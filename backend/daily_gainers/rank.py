"""Who is on the list. PURE: quotes and flags in, rows out (spec 3.3). Only a bar shown to be from after the close is a
candidate. An unknown flag never removes a name; a known split that is not proven adjusted is held apart, without a rank."""
from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional

from daily_gainers import constants as C
from daily_gainers import flags as FL
from daily_gainers.sources import day_words, held_row

GATES = ("bad", "otc", "under_price", "under_dollar_vol", "not_up")


def gate(q: dict, exchange: Optional[str], *, whole_market: bool = False) -> Optional[str]:
    """The first gate a quote fails, or None. Exactly the minimum price and exactly the minimum dollar volume pass."""
    from common_watch.frames import num
    c, p, v = num(q["close"]), num(q["prev_close"]), num(q["volume"])
    if c is None or p is None or v is None or c <= 0 or p <= 0 or v <= 0:
        return "bad"
    if FL.otc_flag(exchange, whole_market=whole_market) == "yes":
        return "otc"
    if c < C.MIN_CLOSE:
        return "under_price"
    if c * v < C.MIN_DOLLAR_VOL:
        return "under_dollar_vol"
    return None if c > p else "not_up"


def order(q: dict) -> tuple:
    """% change (unrounded) desc, dollar volume desc, symbol asc."""
    return (-(q["close"] / q["prev_close"] - 1), -(q["close"] * q["volume"]), q["symbol"])


def _numbers(q: dict) -> dict:
    return {"close": q["close"], "prev_close": q["prev_close"], "chg_pct": round((q["close"] / q["prev_close"] - 1) * 100, 2),
            "dollar_vol": round(q["close"] * q["volume"], 2), "bar_as_of": q["bar_as_of"]}


def _hold(q: dict, split: dict, adjusted_proven: bool) -> Optional[tuple]:
    """(reason, reason_text) when the two closes may not be on one scale."""
    from sepa import prices
    if split["state"] == "in_window" and not adjusted_proven:
        last = split["last_split"]
        return "split_in_window", f"{FL.split_words(last) if last else 'Split in the window'}: adjustment not proven"
    if prices._is_scale_glitch(q["close"], q["prev_close"]) and split["state"] != "none_in_window":
        return "scale_jump", f"Closes are {prices._SCALE_GLITCH_RATIO:g}x or more apart and splits are not checked"
    return None


def rank(quotes: List[dict], meta: Dict[str, dict], exchanges: Dict[str, str], *, adjusted_proven: bool) -> Dict[str, Any]:
    """{"ranked": [Row without blocks / profile], "split_held": {total, rows}, "counts"}. `adjusted_proven` = the
    whole-market source: both days come adjusted from one list."""
    counts = {**{k: 0 for k in GATES}, "passed": 0, "ranked": 0}
    ranked, held = [], []
    for q in sorted_passing(quotes, exchanges, counts, adjusted_proven):
        flags = meta[q["symbol"]]
        chips = FL.chips(flags, adjusted_proven=adjusted_proven)
        why = _hold(q, flags["split"], adjusted_proven)
        if why:                                                 # the reason already names a split in the window
            chips = [c for c in chips if not (why[0] == "split_in_window" and c["key"] == "last_split")]
            held.append(held_row(q["symbol"], why[0], why[1], chips, **_numbers(q)))
        elif len(ranked) < C.TOP_N:
            n = _numbers(q)
            ranked.append({"rank": len(ranked) + 1, "symbol": q["symbol"], "close": n["close"], "prev_close": n["prev_close"],
                           "chg_pct": n["chg_pct"], "volume": q["volume"], "dollar_vol": n["dollar_vol"],
                           "bar_state": q["bar_state"], "bar_as_of": q["bar_as_of"], "flags": flags, "chips": chips})
    counts["ranked"] = len(ranked)
    return {"ranked": ranked, "split_held": {"total": len(held), "rows": held}, "counts": counts}


def sorted_passing(quotes: List[dict], exchanges: Dict[str, str], counts: dict, whole_market: bool) -> List[dict]:
    """The candidates that pass every gate, in list order; each other candidate is counted once, at its first gate."""
    good = []
    for q in quotes:
        if q["bar_state"] not in C.RANKED_STATES:
            continue
        why = gate(q, FL.exchange_of(exchanges, q["symbol"]), whole_market=whole_market)
        counts[why or "passed"] += 1
        if why is None:
            good.append(q)
    return sorted(good, key=order)


def _not_final_text(q: dict, session: date) -> str:
    if q["bar_state"] == C.BEFORE_CLOSE:
        return f"Stored at {q['bar_as_of'][11:16]} ET, before the close"
    if q["bar_state"] == C.UNCONFIRMED:
        return f"A later bar re-stamped this record, so its {day_words(session)} bar cannot be dated"
    return "Price history is waiting for a refetch"


def not_final(quotes: List[dict], meta: Dict[str, dict], exchanges: Dict[str, str], last_ranked: Optional[dict], *,
              session: date) -> Dict[str, Any]:
    """The bars that cannot be shown to be from after the close, through the same gates. `last_ranked` = the last row of a
    FULL list (None when there are free places): only names that would sort at or above it are shown; `total` counts all.
    A record waiting for a refetch shows no number."""
    good = sorted((q for q in quotes if q["bar_state"] not in C.RANKED_STATES
                   and gate(q, FL.exchange_of(exchanges, q["symbol"])) is None), key=order)
    show = [q for q in good if last_ranked is None or order(q) <= order(last_ranked)][:C.TOP_N]
    return {"total": len(good),
            "rows": [held_row(q["symbol"], q["bar_state"], _not_final_text(q, session), FL.chips(meta[q["symbol"]]),
                              **({} if q["bar_state"] == C.BAD else _numbers(q))) for q in show]}
