"""Pounce point-in-time checks (spec_CDE rev 4 §D3b; rev 2 "a NEW helper: there is no pit.assert_asof in the repo").

The one rule, from `chart_maps/gajjala/bars.closed_only` (:168): a bar may be read at `now` only once it has CLOSED
and SETTLED, i.e. its start + its frame's minutes + `settle_sec` is at or before `now`. A bar carries only its START
(types.Bar), so every check here takes the frame's `minutes` (the exits/__init__.py local copy has the same signature,
removed at merge — spec_CDE M9).

  assert_closed_by(bars, now, settle_sec, minutes)   raise FutureBar on any bar not closed + settled at `now`, or on a
                                                     Bars `through_t` after `now`. Never trims: a violation is counted
                                                     by the caller (the replay's `pit_raises` check), never repaired.
  closed_only(bars, now, settle_sec, minutes, through_t=None)
                                                     the closed + settled cut as types.Bars: through_t = the latest
                                                     frame boundary at or before now − settle (capped by the source's
                                                     own fetched-through time when given).
  quote_at(quotes, t)                                the quote in force at t: the LAST quote with quote_t <= t. A quote
                                                     stamped after t is never returned (no look-ahead).
  quotes_between(quotes, t0, t1)                     the quotes with t0 <= quote_t < t1, time-ordered.
  assert_quote_by(quote, now)                        raise FutureQuote on a quote stamped after `now`.

Pure: no clock, no I/O. Times are timezone-aware; a naive time raises ValueError (never a guessed zone).
Python 3.9.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional


class FutureBar(ValueError):
    """A bar (or a through_t) that is not closed + settled at `now`: a point-in-time violation."""


class FutureQuote(ValueError):
    """A quote stamped after the moment it is read at: a point-in-time violation."""


def _aware(t) -> datetime:
    if not isinstance(t, datetime) or t.tzinfo is None or t.utcoffset() is None:
        raise ValueError("an aware datetime is required, got %r" % (t,))
    return t


def _minutes(minutes) -> int:
    if isinstance(minutes, bool) or not isinstance(minutes, int) or minutes <= 0:
        raise ValueError("minutes must be a positive int (the bar frame), got %r" % (minutes,))
    return minutes


def _settle(settle_sec) -> timedelta:
    if isinstance(settle_sec, bool) or settle_sec is None:
        raise ValueError("settle_sec is required")
    s = float(settle_sec)
    if s < 0:
        raise ValueError("settle_sec must be >= 0")
    return timedelta(seconds=s)


def assert_closed_by(bars: Optional[dict], now: datetime, settle_sec, minutes: int) -> None:
    """Raise FutureBar on any bar whose close (start + minutes) + settle_sec is after `now`, or on a through_t after
    `now`. `bars` = types.Bars {bars: [(t_start, o, h, l, c, v)], through_t}; None checks nothing."""
    mins = _minutes(minutes)
    lim = _aware(now) - _settle(settle_sec)
    if bars is None:
        return
    if not isinstance(bars, dict):
        raise ValueError("bars must be a types.Bars dict, got %r" % (type(bars).__name__,))
    tt = bars.get("through_t")
    if tt is not None and _aware(tt) > now:
        raise FutureBar("through_t %s is after now %s" % (tt.isoformat(), now.isoformat()))
    for b in bars.get("bars") or []:
        if _aware(b[0]) + timedelta(minutes=mins) > lim:
            raise FutureBar("bar starting %s is not closed + settled at %s" % (b[0].isoformat(), now.isoformat()))


def _floor(t: datetime, mins: int) -> datetime:
    """t floored to its frame boundary (minutes counted from the hour, so 5-min buckets sit on :00, :05, ...)."""
    t = t.replace(second=0, microsecond=0)
    return t - timedelta(minutes=t.minute % mins) if mins <= 60 and 60 % mins == 0 else t


def closed_only(bars, now: datetime, settle_sec, minutes: int, through_t: Optional[datetime] = None) -> dict:
    """The bars of `bars` (a list of types.Bar or a types.Bars dict) that are closed + settled at `now`, time-ordered,
    as types.Bars. through_t = the latest frame boundary at or before now − settle_sec, never later than the source's
    own `through_t` (a source fetched through 10:00 cannot vouch for 10:01). The result always passes
    assert_closed_by(…, now, settle_sec, minutes)."""
    mins = _minutes(minutes)
    lim = _aware(now) - _settle(settle_sec)
    rows = bars.get("bars") if isinstance(bars, dict) else bars
    src_through = through_t if through_t is not None else (bars.get("through_t") if isinstance(bars, dict) else None)
    out = sorted((b for b in rows or [] if _aware(b[0]) + timedelta(minutes=mins) <= lim), key=lambda b: b[0])
    tt = _floor(lim, mins)
    if src_through is not None:
        tt = min(tt, _aware(src_through))
    return {"bars": out, "through_t": tt}


def quote_at(quotes, t: datetime) -> Optional[dict]:
    """The quote in force at t: the last quote (by quote_t) with quote_t <= t. Quotes without a quote_t are skipped
    (unknown time is never "in force"). None when there is none."""
    _aware(t)
    best = None
    for q in quotes or []:
        qt = (q or {}).get("quote_t") if isinstance(q, dict) else None
        if qt is None or _aware(qt) > t:
            continue
        if best is None or qt >= best["quote_t"]:
            best = q
    return best


def quotes_between(quotes, t0: datetime, t1: datetime) -> list:
    """The quotes with t0 <= quote_t < t1, time-ordered (stable for equal stamps)."""
    _aware(t0)
    _aware(t1)
    rows = [q for q in quotes or [] if isinstance(q, dict) and q.get("quote_t") is not None
            and t0 <= _aware(q["quote_t"]) < t1]
    return sorted(rows, key=lambda q: q["quote_t"])


def assert_quote_by(quote: Optional[dict], now: datetime) -> None:
    """Raise FutureQuote when `quote` is stamped after `now`. None / no stamp checks nothing (the revalidation gate
    refuses those as quote_missing)."""
    _aware(now)
    qt = (quote or {}).get("quote_t") if isinstance(quote, dict) else None
    if qt is not None and _aware(qt) > now:
        raise FutureQuote("quote stamped %s is after now %s" % (qt.isoformat(), now.isoformat()))


__all__ = ["FutureBar", "FutureQuote", "assert_closed_by", "closed_only", "quote_at", "quotes_between",
           "assert_quote_by"]
