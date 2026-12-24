"""Exchange hours for one ET date — regular close, extended close, length.

Added 2026-12-24 (half-day calendar fix). A thin reader with NO list of its
own: the half-day dates live only in ``supply_demand.timeframes.HALF_DAYS``,
the regular close only in ``catalysts.medical.reaction.rth_close_time`` and
the full-day session bounds only in ``daytrading.data``. Every import is lazy
(inside the function) so importing this module never pulls pandas.

A half day closes 13:00 ET and its extended session ends 17:00 ET.
"""
from __future__ import annotations

from datetime import date, time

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
