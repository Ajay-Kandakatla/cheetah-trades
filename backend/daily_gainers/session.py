"""Which session the list is for, and until when it is the current one. PURE: one injected `now`, the house calendar."""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Optional


def _utc(now: datetime) -> datetime:
    """A naive `now` is UTC (the container's clock)."""
    return now.replace(tzinfo=timezone.utc) if now.tzinfo is None else now


def closed_at(d: date) -> datetime:
    """The moment `d`'s bars may count as closed: the regular close (13:00 on a half day) + the house settle seconds."""
    from mcp_rs import bars_ro
    return datetime.fromtimestamp(bars_ro.close_epoch(d) + bars_ro.settle_sec(), tz=bars_ro.ET)


def last_completed(now: datetime) -> date:
    """The newest market day whose `closed_at` has passed."""
    from catalysts.medical import reaction as RX
    t = _utc(now)
    d = t.astimezone(RX.ET).date()
    if RX.is_market_day(d) and closed_at(d) <= t:
        return d
    return RX.prev_market_day(d)


def build_from(session: date) -> datetime:
    """The first moment a build may store `session`: the after-hours close (20:00 ET), so the 16:30 scan has run."""
    from catalysts.medical import reaction as RX
    from daytrading.data import ET_AFTERHOURS_CLOSE
    return datetime.combine(session, ET_AFTERHOURS_CLOSE, tzinfo=RX.ET)


def due_at(session: date) -> datetime:
    """The pre-market open (04:00 ET) of the next market day: after it a missing list reads `stale`, not `pending`."""
    from catalysts.medical import reaction as RX
    from daytrading.data import ET_PREMARKET_OPEN
    return datetime.combine(RX.next_market_day(session), ET_PREMARKET_OPEN, tzinfo=RX.ET)


def current_until(session: date) -> datetime:
    """`session`'s list stops being the current one when the next market day has closed."""
    from catalysts.medical import reaction as RX
    return closed_at(RX.next_market_day(session))


def sessions_between(a: date, b: date) -> int:
    """Market days in (a, b]."""
    from catalysts.medical import reaction as RX
    n, d = 0, b
    while d > a:
        n += 1 if RX.is_market_day(d) else 0
        d = RX.prev_market_day(d)
    return n


def day_of(x) -> Optional[date]:
    try:
        return date.fromisoformat(str(x)[:10])
    except (TypeError, ValueError):
        return None
