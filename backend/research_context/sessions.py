"""Research context time rules (spec 2026-12-24 §2.2). PURE: no I/O, no fetch, no write.

  * The calendar is the app's (`catalysts.medical.reaction` over `market_hours.reminder.ALL_HOLIDAYS` and
    `supply_demand.timeframes.HALF_DAYS`). Its tables cover `C.CALENDAR_FIRST_YEAR`..`C.CALENDAR_LAST_YEAR`; a day
    outside them is REFUSED (a weekday there would silently count as a session).
  * A daily bar's day = the date part of its STORED stamp (`sepa.prices._stored_day`; 00:00 / 02:00 / 04:00 / 05:00),
    never converted to ET.
  * Daily fields use only bars dated BEFORE the signal's session `D`.
  * Finality: the doc's last bar counts only when `cached_at` ≥ that day's real close (13:00 ET on a half day) +
    `C.BAR_SETTLE_SEC`; else `bar_not_final`. A bar under a later stored bar is `not_provable` (MCP rule 6 wording):
    `cached_at` proves only the doc's last bar.
  * Stamps: epoch s / ms, aware datetimes and ISO strings are parsed, never sorted as text. A NAIVE datetime or a
    naive ISO string is UTC (pymongo's convention, `reaction.as_et`). A date-only stamp is known only from the next
    ET day (it may be that day's close).
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional, Tuple
from zoneinfo import ZoneInfo

from research_context import constants as C

ET = ZoneInfo("America/New_York")


class CalendarError(ValueError):
    """A day the app's calendar tables cannot judge, or that is not a session."""


# ── calendar ──────────────────────────────────────────────────────────────────────────────────────────────────────
def as_day(d: Any) -> date:
    """`date` or ISO 'YYYY-MM-DD' → date. A datetime is REFUSED (its day depends on a time zone)."""
    if isinstance(d, datetime):
        raise CalendarError(f"a session day must be a date, not a datetime: {d!r}")
    if isinstance(d, date):
        return d
    if isinstance(d, str):
        try:
            return date.fromisoformat(d.strip()[:10])
        except ValueError as exc:
            raise CalendarError(f"not a day: {d!r}") from exc
    raise CalendarError(f"not a day: {d!r}")


def check_covered(d: date) -> date:
    """`d` if the calendar tables cover it; else raises (dates before 2025 have no holiday table)."""
    if d < C.CALENDAR_FIRST_DAY or d > C.CALENDAR_LAST_DAY:
        raise CalendarError(f"{d.isoformat()} is outside the calendar tables "
                            f"({C.CALENDAR_FIRST_YEAR}..{C.CALENDAR_LAST_YEAR})")
    return d


def is_session(d: Any) -> bool:
    from catalysts.medical.reaction import is_market_day
    return bool(is_market_day(check_covered(as_day(d))))


def close_et(d: Any) -> datetime:
    """The regular close of session `d` as an aware ET datetime (13:00 on a half day)."""
    from catalysts.medical.reaction import rth_close_time
    day = check_covered(as_day(d))
    return datetime.combine(day, rth_close_time(day), tzinfo=ET)


def is_half_day(d: Any) -> bool:
    from supply_demand.timeframes import HALF_DAYS
    return check_covered(as_day(d)).isoformat() in HALF_DAYS


def window(D: Any, n: int) -> Tuple[date, date]:
    """(anchor, end) of an n-session window ending the session before `D` (§2.3):
    end = prev_market_day(D), anchor = add_market_days(end, -n). `D` must be a session inside the calendar tables;
    `n` a positive int; the anchor must stay inside the tables too."""
    from catalysts.medical.reaction import add_market_days, prev_market_day
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise CalendarError(f"n must be a positive int, not {n!r}")
    day = check_covered(as_day(D))
    if not is_session(day):
        raise CalendarError(f"{day.isoformat()} is not a session")
    end = check_covered(prev_market_day(day))
    anchor = check_covered(add_market_days(end, -n))
    return anchor, end


# ── stamps ────────────────────────────────────────────────────────────────────────────────────────────────────────
def parse_ts(ts: Any) -> Optional[datetime]:
    """epoch s / ms, aware or naive (UTC) datetime, ISO string → aware UTC datetime; None when unreadable.
    A bare date / 'YYYY-MM-DD' is NOT a moment → None (see `known_by`)."""
    if ts is None or isinstance(ts, bool):
        return None
    if isinstance(ts, (int, float)):
        x = float(ts)
        if not math.isfinite(x) or x <= 0:
            return None
        if x > 1e12:
            x /= 1000.0
        return datetime.fromtimestamp(x, tz=timezone.utc)
    if isinstance(ts, str):
        s = ts.strip()
        if len(s) <= 10:
            return None
        try:
            ts = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
    if isinstance(ts, datetime):
        if ts != ts:                                   # pandas NaT
            return None
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        return ts.astimezone(timezone.utc)
    return None


def _naive_midnight(v: datetime) -> bool:
    return v.tzinfo is None and (v.hour, v.minute, v.second, v.microsecond) == (0, 0, 0, 0)


def _date_only(v: Any) -> Optional[date]:
    """A day without a moment: a `date`, 'YYYY-MM-DD', or a NAIVE stamp at exactly 00:00:00 (a daily bar's / day
    row's stamp, not a clock reading). Treating the last as a day can only make a value known LATER, never earlier."""
    if isinstance(v, datetime):
        if v == v and _naive_midnight(v):
            return v.date()
        return None
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        s = v.strip()
        if len(s) == 10:
            try:
                return date.fromisoformat(s)
            except ValueError:
                return None
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
        return dt.date() if _naive_midnight(dt) else None
    return None


def known_by(as_of: Any, T: Any) -> bool:
    """True only when a stored value stamped `as_of` provably existed at moment `T` (as_of ≤ T).
    Missing / unreadable `as_of` → False (fail closed). A date-only `as_of` (see `_date_only`) is known only from
    the next ET day.
    `T` must be a readable moment, else raises."""
    t = parse_ts(T)
    if t is None:
        raise ValueError(f"T must be a moment, not {T!r}")
    d = _date_only(as_of)
    if d is not None:
        return d < t.astimezone(ET).date()
    a = parse_ts(as_of)
    if a is None:
        return False
    return a <= t


# ── closed daily bars ─────────────────────────────────────────────────────────────────────────────────────────────
def stored_day(ts: Any) -> Optional[date]:
    """The day of a stored daily bar = the date part of its stored stamp (`sepa.prices._stored_day`), never ET."""
    from sepa import prices
    iso = prices._stored_day({"date": ts})
    try:
        return date.fromisoformat(iso[:10]) if iso else None
    except ValueError:
        return None


def _out(frame, reason: Optional[str], basis: Optional[str]) -> dict:
    if reason is not None and reason not in C.NULL_REASONS:      # pragma: no cover - programming error
        raise ValueError(reason)
    return {"frame": frame, "reason": reason, "closed_basis": basis}


def closed_daily(meta: Optional[dict], D: Any) -> dict:
    """{frame, reason, closed_basis} — the stored daily bars dated BEFORE session `D` that may be used (§2.2 #2-#4).

    `meta` = `sepa.prices.cached_frame_meta` shape {"frame": df, "cached_at": epoch s}.
      * no doc / no bars / bad `cached_at` → frame None, `no_cached_frame`
      * no bar before `D` → frame None, `short_history`
      * the doc's last bar is before `D` and was cached before its day's close + settle → frame None, `bar_not_final`
      * the doc's last bar is before `D` and passed → `written_after_close`
      * a stored bar on or after `D` sits over the last kept bar → `not_provable` (a correction can still come; the
        row stores the closes it used, the study's dated bars win)"""
    day = check_covered(as_day(D))
    if not isinstance(meta, dict):
        return _out(None, "no_cached_frame", None)
    frame = meta.get("frame")
    cached_at = meta.get("cached_at")
    if frame is None or len(frame) == 0:
        return _out(None, "no_cached_frame", None)
    if isinstance(cached_at, bool) or not isinstance(cached_at, (int, float)) or not math.isfinite(cached_at) \
            or cached_at <= 0:
        return _out(None, "no_cached_frame", None)
    days = [stored_day(ts) for ts in frame.index]
    if any(d is None for d in days) or any(b <= a for a, b in zip(days, days[1:])):
        return _out(None, "no_cached_frame", None)        # unreadable, unsorted or two bars on one day
    n_keep = sum(1 for d in days if d < day)
    if n_keep == 0:
        return _out(None, "short_history", None)
    kept = frame.iloc[:n_keep]
    if n_keep == len(days):                               # the doc's own last bar is the last kept bar
        try:
            deadline = settle_deadline(days[-1]).timestamp()
        except CalendarError:                             # a day the tables cannot judge: never call it final
            return _out(None, "bar_not_final", None)
        if float(cached_at) < deadline:
            return _out(None, "bar_not_final", None)
        return _out(kept, None, C.CLOSED_BASIS_AFTER_CLOSE)
    return _out(kept, None, C.CLOSED_BASIS_NOT_PROVABLE)


def et_epoch(y: int, mo: int, d: int, h: int = 0, mi: int = 0, s: int = 0) -> float:
    """Epoch seconds of an ET wall-clock moment (helper for callers and tests)."""
    return datetime(y, mo, d, h, mi, s, tzinfo=ET).timestamp()


def settle_deadline(d: Any) -> datetime:
    """close_et(d) + BAR_SETTLE_SEC: the earliest `cached_at` that proves day `d`'s bar is final."""
    return close_et(d) + timedelta(seconds=C.BAR_SETTLE_SEC)
