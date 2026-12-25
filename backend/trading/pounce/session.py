"""Pounce session clock (spec_CDE rev 4 §C2): the actual close and the per-strategy exit clocks. Pure, no I/O.

Every clock is read from the house calendar, never retyped:
  * `catalysts.medical.reaction` — `is_market_day`, `rth_close_time` (13:00 on a `supply_demand.timeframes.HALF_DAYS`
    date, else `daytrading.data.ET_RTH_CLOSE`), `next_market_day`, `_HALF_DAY_CLOSE` (reaction.py:36,54-81);
  * `daytrading.data.ET_RTH_OPEN` (09:30);
  * `market_hours.reminder.ALL_HOLIDAYS` (reminder.py:71) — the years it covers are READ from its dates. Outside those
    years `is_market_day` silently means "weekday", so any such session is `calendar_unknown` (`CalendarUnknown`).

No fixed 15:55 lives here (HIS-A5): the GG flatten is the actual close minus POUNCE_GG_FLATTEN_BEFORE_CLOSE_MIN
(15:55; 12:55 on a half day). Luk has no flatten (swing). SF exits by 10:30 (SFR.SF_REST_EXIT_ET).

Fail-closed choices (spec ambiguity read conservatively, noted in the C2 report):
  * a known non-market day (weekend / holiday in a covered year) has no session: every session clock raises
    `NotMarketDay` instead of returning a 16:00 close on a closed day;
  * a `datetime` is refused (TypeError): `datetime` subclasses `date`, and `rth_close_time` would compare its full
    ISO string against HALF_DAYS and read a half day as a full day;
  * `next_rth_open` raises `CalendarUnknown` when the next market day falls outside the covered years.

Every returned time is a timezone-aware America/New_York datetime. Python 3.9.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Optional, Tuple

from catalysts.medical import reaction as RX
from chart_maps.stockfessor import rules as SFR
from daytrading.data import ET_RTH_OPEN
from market_hours.reminder import ALL_HOLIDAYS

from trading.pounce import params as P
from trading.pounce.types import STRATEGY_KEYS

ET = RX.ET

# the years market_hours.reminder covers, read from its own holiday dates (reminder.py:71), never retyped
COVERED_YEARS = frozenset(int(s[:4]) for s in ALL_HOLIDAYS)

# which session clock each strategy flag runs on (spec_CDE §C2 flatten_t)
CLOCK_OF = {"GG_LONG": "gg", "SF_LONG": "sf", "LUK_LONG": "luk", "LUK_SHORT": "luk", "LUK_INVERSE_ETF": "luk"}

CALENDAR_UNKNOWN = "calendar_unknown"      # the refusal / status kind (spec_CDE §C4 gates, §E2 tick)
NOT_MARKET_DAY = "not_market_day"


class SessionUnavailable(Exception):
    """No session clock can be given for this date."""
    kind = "session_unavailable"


class CalendarUnknown(SessionUnavailable):
    """The date is outside the years market_hours.reminder covers: is_market_day would mean "weekday"."""
    kind = CALENDAR_UNKNOWN


class NotMarketDay(SessionUnavailable):
    """A covered date on which the market is closed (weekend / holiday)."""
    kind = NOT_MARKET_DAY


# ─────────────────────────────────────────────── helpers
def _as_day(d) -> date:
    if isinstance(d, datetime) or not isinstance(d, date):
        raise TypeError("session clocks take a datetime.date, got %r" % (type(d).__name__,))
    return d


def _as_time(t) -> time:
    if isinstance(t, time):
        return t
    if isinstance(t, str):
        return time.fromisoformat(t)
    raise TypeError("not a clock time: %r" % (t,))


def _at(d: date, t) -> datetime:
    return datetime.combine(d, _as_time(t), tzinfo=ET)


def _require_session(d) -> date:
    d = _as_day(d)
    if not covered(d):
        raise CalendarUnknown("%s: %s is outside market_hours.reminder's years %s"
                              % (CALENDAR_UNKNOWN, d.isoformat(), sorted(COVERED_YEARS)))
    if not RX.is_market_day(d):
        raise NotMarketDay("%s: %s" % (NOT_MARKET_DAY, d.isoformat()))
    return d


def _clock(strategy: str) -> str:
    if strategy not in CLOCK_OF:
        raise ValueError("unknown strategy %r (one of %s)" % (strategy, STRATEGY_KEYS))
    return CLOCK_OF[strategy]


# ─────────────────────────────────────────────── calendar
def covered(d) -> bool:
    """True when d's year is one market_hours.reminder lists. False → `calendar_unknown`."""
    return _as_day(d).year in COVERED_YEARS


def close_t(d) -> datetime:
    """The ACTUAL regular close of d: reaction.rth_close_time (16:00; 13:00 on a HALF_DAYS date)."""
    d = _require_session(d)
    return _at(d, RX.rth_close_time(d))


def safe_flatten_t(d) -> datetime:
    """[C17] For an UNCOVERED d only: the earliest possible flatten, reaction._HALF_DAY_CLOSE (13:00) minus
    POUNCE_GG_FLATTEN_BEFORE_CLOSE_MIN = 12:55 ET, so an unknown early close is never missed. Protect-only handling of
    GG/SF positions under `calendar_unknown`. A covered d has a real close: use flatten_t (ValueError here)."""
    d = _as_day(d)
    if covered(d):
        raise ValueError("%s is covered: use flatten_t" % d.isoformat())
    return _at(d, RX._HALF_DAY_CLOSE) - timedelta(minutes=P.POUNCE_GG_FLATTEN_BEFORE_CLOSE_MIN)


def _gg_flatten_t(d: date) -> datetime:
    return close_t(d) - timedelta(minutes=P.POUNCE_GG_FLATTEN_BEFORE_CLOSE_MIN)


def sf_cutoff_t(d) -> datetime:
    """SF "sell by 10:30": SFR.SF_REST_EXIT_ET (rules.py:90). Unchanged on a half day (10:30 < 13:00)."""
    return _at(_require_session(d), SFR.SF_REST_EXIT_ET)


def flatten_t(d, strategy: str) -> Optional[datetime]:
    """The minute everything open in `strategy` is closed on d.
    GG: close_t(d) − POUNCE_GG_FLATTEN_BEFORE_CLOSE_MIN (15:55; 12:55 on a half day).
    SF: min(sf_cutoff_t(d), the GG flatten).
    Luk (LUK_LONG / LUK_SHORT / LUK_INVERSE_ETF): None — no flatten, swing (HIS-A5)."""
    clock = _clock(strategy)
    if clock == "luk":
        _as_day(d)
        return None
    if clock == "gg":
        return _gg_flatten_t(_require_session(d))
    return min(sf_cutoff_t(d), _gg_flatten_t(_require_session(d)))


def gg_entry_window(d) -> Tuple[datetime, datetime]:
    """Half-open [POUNCE_GG_WINDOW_OPEN_ET (09:45), close_t(d) − POUNCE_GG_ENTRY_CUTOFF_BEFORE_CLOSE_MIN)."""
    d = _require_session(d)
    return (_at(d, P.POUNCE_GG_WINDOW_OPEN_ET),
            close_t(d) - timedelta(minutes=P.POUNCE_GG_ENTRY_CUTOFF_BEFORE_CLOSE_MIN))


def sf_entry_window(d) -> Tuple[datetime, datetime]:
    """Half-open [SFR.SF_WINDOW_FROM_ET, SFR.SF_WINDOW_TO_ET) = 09:30–10:30 (rules.py:69-70). His 07:00
    (SFR.SF_HIS_WINDOW_FROM_ET) is shown, never applied (rules.py:83, Q8)."""
    d = _require_session(d)
    return (_at(d, SFR.SF_WINDOW_FROM_ET), _at(d, SFR.SF_WINDOW_TO_ET))


def luk_decide_t(d) -> datetime:
    """Luk's EMA-exit decision minute: close_t(d) − POUNCE_GG_FLATTEN_BEFORE_CLOSE_MIN, by name (HC-C14)."""
    return close_t(d) - timedelta(minutes=P.POUNCE_GG_FLATTEN_BEFORE_CLOSE_MIN)


def next_rth_open(d) -> datetime:
    """The regular open of reaction.next_market_day(d) (the gap model's "at or after" time, C5). d may be a closed day
    (a Saturday → Monday 09:30). CalendarUnknown when d or that next market day is outside the covered years."""
    d = _as_day(d)
    if not covered(d):
        raise CalendarUnknown("%s: %s" % (CALENDAR_UNKNOWN, d.isoformat()))
    n = RX.next_market_day(d)
    if not covered(n):
        raise CalendarUnknown("%s: next market day after %s is %s, outside %s"
                              % (CALENDAR_UNKNOWN, d.isoformat(), n.isoformat(), sorted(COVERED_YEARS)))
    return _at(n, ET_RTH_OPEN)
