"""Same-time relative volume from COMPLETED minute bars (2026-12-30). PURE — and wired to NOTHING.

Ajay 2026-12-30: "During session use completed 1m/5m same-slot/cumulative same-elapsed-time volume versus prior 20
comparable sessions; never partial-day/full-day comparisons." No board has live minute bars today, so no code in the app
imports this module; the caller supplies every bar. Nothing here takes a whole day's volume or scales one down.

  cumulative   volume from 09:30 ET through the last completed bar / the mean of the same minutes on the prior sessions
  one bar      the last completed bar's volume / the mean of the SAME slot on the prior sessions

Stored bars carry the bar's START in naive UTC; slots are ET clock minutes, so a baseline on the other side of a clock
change lines up. A baseline of fewer than `need` sessions is unavailable, never shorter. A session that is not stored is
never a session of zeros.
"""
from __future__ import annotations

import math
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional, Sequence
from zoneinfo import ZoneInfo

from rvol_obs import engine as EN

ET = ZoneInfo("America/New_York")
OPEN, CLOSE = time(9, 30), time(16, 0)
SESSION_MIN = (CLOSE.hour * 60 + CLOSE.minute) - (OPEN.hour * 60 + OPEN.minute)
MISSING_MINUTE = ("strict", "zero")            # HIS CALL 8d
REASONS = ("half_day", "scale_jump", "no_bar_yet", "today_gap", "baseline", "zero_base")       # read order


def _utc(ts) -> Optional[datetime]:
    """A bar stamp or a clock as tz-aware; naive = UTC (how the minute store writes it)."""
    if isinstance(ts, str):
        try:
            ts = datetime.fromisoformat(ts.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(ts, datetime) or ts != ts:                # NaT is a datetime that is not itself
        return None
    return ts.replace(tzinfo=timezone.utc) if ts.tzinfo is None else ts


def _check_bar(bar_min: int) -> int:
    if isinstance(bar_min, bool) or not isinstance(bar_min, int) or bar_min < 1 or SESSION_MIN % bar_min:
        raise ValueError(f"bar_min must divide the {SESSION_MIN}-minute session")
    return bar_min


def slot_of(ts, session: date, bar_min: int) -> Optional[int]:
    """The bar's slot counted from 09:30 ET; None outside 09:30-16:00 of `session`."""
    _check_bar(bar_min)
    at = _utc(ts)
    if at is None:
        return None
    at = at.astimezone(ET)
    if at.date() != session or not OPEN <= at.time() < CLOSE:
        return None
    return ((at.hour - OPEN.hour) * 60 + at.minute - OPEN.minute) // bar_min


def completed_slots(now, session: date, bar_min: int) -> int:
    """How many bars have fully elapsed since 09:30 ET of `session`."""
    _check_bar(bar_min)
    at = _utc(now)
    if at is None:
        raise ValueError("now is not a time")
    gone = (at - datetime.combine(session, OPEN, tzinfo=ET)).total_seconds() / 60
    return int(max(0.0, min(float(SESSION_MIN), gone))) // bar_min


def _minutes(bars, day: date) -> dict:
    """{minute since 09:30: volume}. Two bars in one minute -> the last one. A volume that is not a number at or above 0
    leaves that minute missing."""
    out: dict = {}
    for b in bars or ():
        m = slot_of(b.get("ts_utc"), day, 1) if isinstance(b, dict) else None
        if m is None:
            continue
        try:
            v = float(b.get("volume"))
        except (TypeError, ValueError):
            v = math.nan
        if math.isfinite(v) and v >= 0:
            out[m] = v
        else:
            out.pop(m, None)
    return out


def intraday_read(today_bars, stored: dict, *, session: date, now: datetime, days: Sequence[str],
                  half_days: frozenset = frozenset(), skipped_half_days: int = 0, bar_min: int = 1,
                  need: Optional[int] = None, missing_minute: str = "strict", today_whole: bool = False,
                  scale_break: bool = False) -> dict:
    """`today_bars` = [{"ts_utc", "volume"}] 1-minute bars of `session`; `stored` = {"YYYY-MM-DD": the same}; `days` =
    the prior full-length market days (engine.full_days), `skipped_half_days` = how many half days that skipped.

    `missing_minute` "strict": a stored session with a missing minute so far is not a baseline. "zero": that minute had no
    trade — only for a STORED session; for today only when the caller vouches `today_whole`. `scale_break` = the share
    count changed inside the baseline (a split): stored days keep the old count, so the read is refused."""
    if missing_minute not in MISSING_MINUTE:
        raise ValueError(f"missing_minute must be one of {MISSING_MINUTE}")
    _check_bar(bar_min)
    need = EN.vol_n() if need is None else int(need)
    if need < 1:
        raise ValueError("need must be at least 1")
    zero = missing_minute == "zero"
    half = frozenset(EN.iso_day(d) for d in half_days)
    out = {"state": EN.UNAVAILABLE, "reason": None, "cum_vol": None, "base_cum": None, "cum_rvol": None, "bar_vol": None,
           "base_bar": None, "bar_rvol": None, "slot": None, "elapsed_min": None, "through_et": None, "have": None,
           "need": need, "excluded": {"not_stored": 0, "missing_minutes": 0, "half_day": int(skipped_half_days)},
           "bar_min": bar_min, "missing_minute": missing_minute}

    def _no(reason: str) -> dict:
        out["reason"] = reason
        return out

    if session.isoformat() in half:
        return _no("half_day")
    if scale_break:
        return _no("scale_jump")
    done = completed_slots(now, session, bar_min)
    if done == 0:
        return _no("no_bar_yet")
    upto = range(done * bar_min)                                # the minutes of the completed bars, and only those
    last = range((done - 1) * bar_min, done * bar_min)
    out.update({"slot": done - 1, "elapsed_min": len(upto),
                "through_et": f"{datetime.combine(session, OPEN) + timedelta(minutes=len(upto)):%H:%M}"})
    today = _minutes(today_bars, session)
    if any(m not in today for m in upto) and not (zero and today_whole):
        return _no("today_gap")

    full = []
    for d in sorted({EN.iso_day(d) for d in days}):
        if d >= session.isoformat():
            continue
        if d in half:
            out["excluded"]["half_day"] += 1
            continue
        full.append(d)
    base = []
    for d in full[-need:]:                                      # the newest `need`: an older day never stands in
        bars = stored.get(d)
        if bars is None or len(bars) == 0:
            out["excluded"]["not_stored"] += 1
            continue
        got = _minutes(bars, date.fromisoformat(d))
        if not zero and any(m not in got for m in upto):
            out["excluded"]["missing_minutes"] += 1
            continue
        base.append(got)
    out["have"] = len(base)
    if len(base) < need:
        return _no("baseline")

    def _sum(by: dict, minutes) -> float:
        return sum(by.get(m, 0.0) for m in minutes)

    base_cum = sum(_sum(b, upto) for b in base) / need
    if base_cum <= 0:
        return _no("zero_base")
    base_bar = sum(_sum(b, last) for b in base) / need
    cum, bar = _sum(today, upto), _sum(today, last)
    out.update({"state": EN.OK, "cum_vol": cum, "base_cum": base_cum, "cum_rvol": cum / base_cum, "bar_vol": bar,
                "base_bar": base_bar, "bar_rvol": bar / base_bar if base_bar > 0 else None})
    return out
