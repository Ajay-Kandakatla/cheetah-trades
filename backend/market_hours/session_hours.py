"""Exchange hours for one ET date — regular close, extended close, length.

Added 2026-12-24 (half-day calendar fix). A thin reader with NO list of its
own: the half-day dates live only in ``supply_demand.timeframes.HALF_DAYS``,
the regular close only in ``catalysts.medical.reaction.rth_close_time`` and
the full-day session bounds only in ``daytrading.data``. Every import is lazy
(inside the function) so importing this module never pulls pandas.

A half day closes 13:00 ET and its extended session ends 17:00 ET.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, time
from typing import Optional

log = logging.getLogger("market_hours.session_hours")

HALF_DAY_EXT_CLOSE = time(17, 0)


def is_half_day(d: date) -> bool:
    """True when ``d`` is an NYSE early-close date (13:00 ET)."""
    from supply_demand.timeframes import HALF_DAYS
    return d.isoformat() in HALF_DAYS


def regular_close(d: date) -> time:
    """16:00 ET, or 13:00 ET on a half day."""
    from catalysts.medical.reaction import rth_close_time
    return rth_close_time(d)


def extended_close(d: date) -> time:
    """20:00 ET, or 17:00 ET on a half day."""
    if is_half_day(d):
        return HALF_DAY_EXT_CLOSE
    from daytrading.data import ET_AFTERHOURS_CLOSE
    return ET_AFTERHOURS_CLOSE


def session_minutes(d: date) -> int:
    """Length of the regular session in minutes: 390, or 210 on a half day."""
    from daytrading.data import ET_RTH_OPEN
    c = regular_close(d)
    return (c.hour * 60 + c.minute) - (ET_RTH_OPEN.hour * 60 + ET_RTH_OPEN.minute)


def before_close(d: Optional[date], full_day_t: time) -> time:
    """``full_day_t`` (a full-day ET clock time at or before the 16:00 close)
    moved with the exchange close of ``d``, the same minutes before it:
    15:55 -> 12:55 and 15:45 -> 12:45 on a half day (2026-12-24 close-outs).

    A full day returns ``full_day_t`` itself, so every ordinary session is
    unchanged. ``d`` None = a full session. A calendar fault logs a warning and
    returns ``full_day_t`` (ordinary hours), as ``sepa.live_gate`` does.
    """
    from daytrading.data import ET_RTH_CLOSE
    full_close = ET_RTH_CLOSE.hour * 60 + ET_RTH_CLOSE.minute
    lead = full_close - (full_day_t.hour * 60 + full_day_t.minute)
    if lead < 0:
        raise ValueError("before_close: %s is after the %s close" % (full_day_t, ET_RTH_CLOSE))
    if d is None:
        return full_day_t
    if isinstance(d, datetime):
        d = d.date()
    try:
        c = regular_close(d)
    except Exception as exc:
        log.warning("before_close: half-day calendar unavailable, ordinary hours: %s", exc)
        return full_day_t
    if c == ET_RTH_CLOSE:
        return full_day_t
    m = c.hour * 60 + c.minute - lead
    return time(m // 60, m % 60)
