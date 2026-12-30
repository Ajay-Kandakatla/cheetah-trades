"""The daily relative-volume read (2026-12-30). PURE: one closed, clean daily frame -> one dict. No I/O, no clock.

Relative volume IS `chart_maps.bnf_dip.prep(frame)["volx"]` (a completed session's volume / the mean of the sessions
before it): called on the WHOLE frame, never re-typed and never on a tail, so a value of exactly the multiple agrees with
the BNF tab to the last bit. The multiple and the length are that module's constants, read at call time.

Missing is never 0: a read that cannot be made is `state "unavailable"` with a reason and nulls. A daily bar saved before
its session's close is part of a session, not a session: `partial_bar`. Dates are the date part of the STORED stamp; a
stamp is never converted to another clock.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional, Sequence

import pandas as pd

from chart_maps import bnf_dip as BD
from rvol_obs import constants as C

OK, UNAVAILABLE = "ok", "unavailable"
BAR_STATES = ("undated", "partial", "unsettled", "settled")
REASONS = ("short", "undated", "stale_bars", "partial_bar", "scale_jump", "no_volume", "bad_average")   # read order
PRIOR_REASONS = ("prior_short", "prior_missing", "prior_no_volume", "prior_bad_average")


def spike_mult() -> float:
    return float(BD.VOL_MULT)


def vol_n() -> int:
    return int(BD.VOL_N)


def need_bars() -> int:
    """The bars one read needs: the average's sessions and the session itself."""
    return vol_n() + 1


def window_bars() -> int:
    """The bars a read AND the prior session's read need."""
    return vol_n() + 2


def iso_day(d) -> str:
    """"YYYY-MM-DD" of a date, a datetime or an ISO string."""
    return d.isoformat()[:10] if hasattr(d, "isoformat") else str(d)[:10]


def _iso_set(days) -> frozenset:
    return frozenset(iso_day(d) for d in (days or ()))


def bar_state(written: Optional[datetime], close_at: datetime, as_of: date) -> str:
    """How finished the bar dated `as_of` is, from when its record was saved (both datetimes tz-aware ET)."""
    if written is None:
        return "undated"
    if written < close_at:
        return "partial"
    return "settled" if written.date() > as_of else "unsettled"


def crossed(prior: Optional[float], now: Optional[float], mult: float) -> Optional[bool]:
    """prior < mult <= now. None when either is unknown."""
    if prior is None or now is None:
        return None
    return bool(prior < mult <= now)


def accelerated(prior: Optional[float], now: Optional[float], min_delta: Optional[float]) -> Optional[bool]:
    """now - prior >= min_delta. None while no level is set, or when either is unknown."""
    if min_delta is None or prior is None or now is None:
        return None
    return bool(now - prior >= min_delta)


def context_of(chg_pct: Optional[float], close_loc: Optional[float], *, near_high: float) -> Optional[str]:
    """Up / down against the prior close x where the close sits in the day's range. Both cuts inclusive."""
    if chg_pct is None or close_loc is None:
        return None
    if chg_pct == 0:
        return "mixed"
    side = "up" if chg_pct > 0 else "down"
    if close_loc >= near_high:
        return f"{side}_high"
    if close_loc <= 1 - near_high:
        return f"{side}_low"
    return "mixed"


def full_days(days_newest_first, half_days, n: int) -> tuple:
    """(the n newest full market days, OLDEST first; how many half days were skipped on the way)."""
    half = _iso_set(half_days)
    out: list = []
    skipped = 0
    for d in days_newest_first:
        if len(out) >= n:
            break
        if iso_day(d) in half:
            skipped += 1
            continue
        out.append(d)
    return out[::-1], skipped


def _at(p, col: str, i: int) -> Optional[float]:
    return BD._fin(p[col].iloc[i]) if col in p.columns else None


def _num_at(p, col: str, i: int) -> Optional[float]:
    """A stored cell the way BD.prep reads it: text and other junk is unknown."""
    if col not in p.columns:
        return None
    return BD._fin(pd.to_numeric(pd.Series([p[col].iloc[i]]), errors="coerce").iloc[0])


def daily_read(good, *, as_of: date, prior_days: Sequence[date], near_high: float, bar: str,
               close_loc: Optional[float] = None, half_days: frozenset = frozenset(), jump: bool = False,
               float_shares: Optional[float] = None) -> dict:
    """`good` = the closed, clean frame (may be None); `prior_days` = the vol_n() market days before `as_of`, oldest
    first; `bar` = bar_state(...); `jump` = the price layer's scale guard fired inside window_bars().

    Every flag is decided on UNROUNDED values; they are handed back as `raw_rvol` / `raw_prior` (not for serving)."""
    half = _iso_set(half_days)
    prior_day = prior_days[-1]
    p = BD.prep(good) if good is not None and len(good) else None
    n = 0 if p is None else int(len(p))
    dates = [] if p is None else [pd.Timestamp(ts).date() for ts in p.index]
    out = {"state": UNAVAILABLE, "reason": None, "bars": n, "bars_need": need_bars(), "as_of": iso_day(as_of),
           "last_bar": iso_day(dates[-1]) if dates else None, "settled": bar == "settled",
           "rvol": None, "raw_rvol": None, "prior_as_of": iso_day(prior_day), "prior_rvol": None, "raw_prior": None,
           "prior_reason": None, "delta": None, "above": None, "crossed": None, "accelerated": None, "volume": None,
           "dollar_turnover": None, "float_turnover_pct": None, "chg_pct": None, "close_loc_pct": None,
           "close_vs_open": None, "context": None, "context_reason": None,
           "half_day": {"now": iso_day(as_of) in half, "prior": iso_day(prior_day) in half},
           "window": {"missing": None, "half_days": sum(1 for d in prior_days if iso_day(d) in half)}}

    vol = _num_at(p, "volume", -1) if n else None
    rv = _at(p, "volx", -1) if n else None
    if n < need_bars():
        out["reason"] = "short"
    elif bar == "undated":
        out["reason"] = "undated"
    elif dates[-1] != as_of:
        out["reason"] = "stale_bars"
    elif bar == "partial":
        out["reason"] = "partial_bar"
    elif jump:
        out["reason"] = "scale_jump"
    elif vol is None or vol <= 0:
        out["reason"] = "no_volume"
    elif rv is None:
        out["reason"] = "bad_average"
    if out["reason"] is not None:
        return out

    have = set(dates)
    out["window"]["missing"] = sum(1 for d in prior_days if d not in have)

    # the prior session: its own reason, and it never blocks the current number
    on_prior = dates[-2] == prior_day
    pv, prv = _num_at(p, "volume", -2), _at(p, "volx", -2)
    if n < window_bars():
        out["prior_reason"] = "prior_short"
    elif not on_prior:
        out["prior_reason"] = "prior_missing"
    elif pv is None or pv <= 0:
        out["prior_reason"] = "prior_no_volume"
    elif prv is None:
        out["prior_reason"] = "prior_bad_average"
    if out["prior_reason"] is not None:
        prv = None

    mult = spike_mult()
    close, open_ = _num_at(p, "close", -1), _num_at(p, "open", -1)
    prev_close = _num_at(p, "close", -2) if on_prior else None
    chg = (close / prev_close - 1) * 100 if close is not None and prev_close is not None and prev_close > 0 else None
    out.update({"state": OK, "raw_rvol": rv, "rvol": round(rv, 2), "raw_prior": prv,
                "prior_rvol": None if prv is None else round(prv, 2), "above": bool(rv >= mult),
                "crossed": crossed(prv, rv, mult), "accelerated": accelerated(prv, rv, C.ACCEL_DELTA_MIN),
                "volume": vol, "dollar_turnover": None if close is None else round(close * vol, 2),
                "chg_pct": None if chg is None else round(chg, 2),
                "close_loc_pct": None if close_loc is None else round(close_loc * 100, 1),
                "context": context_of(chg, close_loc, near_high=near_high)})
    if out["prior_rvol"] is not None:
        out["delta"] = round(out["rvol"] - out["prior_rvol"], 2)          # the difference of the two PRINTED numbers
    fl = BD._fin(float_shares)
    if fl is not None and fl > 0:
        out["float_turnover_pct"] = round(vol / fl * 100, 2)
    if close is not None and open_ is not None:
        out["close_vs_open"] = "up" if close > open_ else "down" if close < open_ else "flat"
    if out["context"] is None:
        out["context_reason"] = "no_prior_close" if chg is None else "no_range"
    return out
