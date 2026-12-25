"""Research context — levels, liquidity and stored-state flags at the signal (spec 2026-12-24 §3.1, §3.2; WP-5, C29).

RESEARCH ONLY. PURE: no I/O, no fetch, no write. Nothing here is a gate, a filter or a score; every number is an
UNMEASURED research hypothesis.

Inputs (the caller exports them; this module never reads Mongo or a cache):
  * `daily` — the CLOSED daily bars (`sessions.closed_daily(meta, D)["frame"]`, a DataFrame with lowercase
    open / high / low / close / volume) or a list of `(day, o, h, l, c, v)`. Only bars dated BEFORE `D` are ever used
    (§2.2 #2), whatever the caller passes.
  * `day_bars` — the session's 1-minute bars `(t_start_utc, o, h, l, c, v)`, as printed (§2.2 #6). Only bars whose
    close (start + 1 minute) is at or before the cut are used.
  * `rows` (flags) — the dumped state rows. A key the dump did not read is `not_captured_live`; a key read with no row
    is `not_covered` (never "none", never "no news"); a row is served only with a stamp at or before `P` (§3.1).

`levels` returns plain `{price, source, date}` dicts, rebuilt from bars only. Daily zones never enter it (§3.2: zones
are kept 7 days, `supply_demand/zone_store.py:358`); `execution.read` refuses a zone source in `obstacle_r`.
"""
from __future__ import annotations

import math
import statistics
from datetime import date, datetime, time, timedelta
from typing import Any, Iterable, List, Optional, Sequence

from research_context import constants as C
from research_context import schema as S
from research_context import sessions as SS

ONE_MIN = timedelta(minutes=1)                 # the length of a 1-minute bar (structure, not a threshold)
STRATEGIES = ("gajjala", "luk_long", "luk_short")
SIDES = ("long", "short")

# level sources (§3.2 obstacles; §6 #8)
SRC_DAY_HIGH, SRC_DAY_LOW = "day_high_before_entry_bar", "day_low_before_entry_bar"
SRC_PRIOR_DAY_HIGH, SRC_PRIOR_DAY_LOW = "prior_day_high", "prior_day_low"
SRC_PRIOR_WEEK_HIGH, SRC_PRIOR_WEEK_LOW = "prior_week_high", "prior_week_low"
SRC_PSY = "psy_level"                          # C.PSY_LEVELS, Gajjala only
LEVEL_SOURCES = (SRC_DAY_HIGH, SRC_DAY_LOW, SRC_PRIOR_DAY_HIGH, SRC_PRIOR_DAY_LOW, SRC_PRIOR_WEEK_HIGH,
                 SRC_PRIOR_WEEK_LOW, SRC_PSY)

# flags (§3.1, §3.2)
FLAG_KEYS = ("halt", "filings", "catalyst", "short_interest", "borrow")
FLAG_SOURCES = {"halt": "gajjala_halts", "filings": "si_share_basis", "catalyst": "med_catalyst_events",
                "short_interest": "short_interest", "borrow": "ibkr_borrow"}
HALT_LATER_FIELDS = ("n_halts", "reasons", "last_halt_time", "last_resume_et", "open_halt")   # null, not_captured_live


class LookAheadError(ValueError):
    """An input stamped after the moment asked for (§2.2 #1: nothing later is a feature)."""


# ── helpers ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _num(x: Any) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _moment(t: Any, what: str) -> datetime:
    m = SS.parse_ts(t)
    if m is None:
        raise ValueError(f"{what} must be a moment, not {t!r}")
    return m


def daily_rows(daily: Any) -> List[tuple]:
    """`(day, o, h, l, c, v)` ascending from a closed DataFrame (stored-stamp day, never ET) or a list of tuples."""
    if daily is None:
        return []
    if hasattr(daily, "iterrows") and hasattr(daily, "index"):
        out = []
        for ts, r in daily.iterrows():
            d = SS.stored_day(ts)
            if d is None:
                continue
            out.append((d, _num(r.get("open")), _num(r.get("high")), _num(r.get("low")), _num(r.get("close")),
                        _num(r.get("volume"))))
        return sorted(out, key=lambda x: x[0])
    out = []
    for b in daily:
        d = b[0]
        if isinstance(d, datetime):
            raise ValueError("a daily row's day must be a date (its stored stamp's date part), not a datetime")
        d = SS.as_day(d)
        out.append((d,) + tuple(_num(x) for x in b[1:6]))
    return sorted(out, key=lambda x: x[0])


def _before(rows: Sequence[tuple], D: date) -> List[tuple]:
    return [r for r in rows if r[0] < D]


def minute_rows(day_bars: Optional[Iterable], D: date) -> List[tuple]:
    """`(t_start_utc, o, h, l, c, v)` of session `D` (ET date of the bar start), ascending, one per minute."""
    out = {}
    for b in day_bars or []:
        if not isinstance(b, (tuple, list)) or len(b) < 6:
            raise ValueError("a 1-minute bar is (t_start, open, high, low, close, volume)")
        t = SS.parse_ts(b[0])
        if t is None or t.astimezone(SS.ET).date() != D:
            continue
        out[t] = (t,) + tuple(_num(x) for x in b[1:6])
    return [out[k] for k in sorted(out)]


def closed_by(bars: Sequence[tuple], cut: datetime) -> List[tuple]:
    """1-minute bars whose close (start + 1 minute) is at or before `cut`."""
    return [b for b in bars if b[0] + ONE_MIN <= cut]


def _week_sessions(monday: date) -> Optional[List[date]]:
    days = [monday + timedelta(days=i) for i in range(5)]
    try:
        return [d for d in days if SS.is_session(d)]
    except SS.CalendarError:
        return None


# ── levels (§3.2 obstacles) ───────────────────────────────────────────────────────────────────────────────────────
def levels(day_bars, daily, D, T, strategy: str, *, entry_frame_min: int) -> List[dict]:
    """Every candidate level, rebuilt from bars only: the day high / low before the entry bar (1-minute bars that
    closed before the entry bar opened, `T − entry_frame_min`), the prior session's high / low (only when the last
    daily bar before `D` IS the prior session — never a shifted day), the prior complete week's high / low (the ISO week
    before `D`'s, only when every session of it is on file), and `C.PSY_LEVELS` for Gajjala. Direction is
    `execution.read`'s job. A source that cannot be built is simply absent (`execution.read` then says
    `no_obstacle_found`, never "clear")."""
    if strategy not in STRATEGIES:
        raise ValueError(f"unknown strategy {strategy!r}")
    if isinstance(entry_frame_min, bool) or not isinstance(entry_frame_min, int) or entry_frame_min < 1:
        raise ValueError(f"entry_frame_min must be a positive int, not {entry_frame_min!r}")
    day = SS.check_covered(SS.as_day(D))
    t_close = _moment(T, "T")
    out: List[dict] = []

    entry_open = t_close - timedelta(minutes=entry_frame_min)
    before = [b for b in closed_by(minute_rows(day_bars, day), entry_open) if b[2] is not None and b[3] is not None]
    if before:
        out.append({"price": max(b[2] for b in before), "source": SRC_DAY_HIGH, "date": day.isoformat()})
        out.append({"price": min(b[3] for b in before), "source": SRC_DAY_LOW, "date": day.isoformat()})

    rows = _before(daily_rows(daily), day)
    if rows:
        from catalysts.medical.reaction import prev_market_day
        last = rows[-1]
        if last[0] == prev_market_day(day) and last[2] is not None and last[3] is not None:
            out.append({"price": last[2], "source": SRC_PRIOR_DAY_HIGH, "date": last[0].isoformat()})
            out.append({"price": last[3], "source": SRC_PRIOR_DAY_LOW, "date": last[0].isoformat()})
        monday = day - timedelta(days=day.weekday()) - timedelta(days=7)
        want = _week_sessions(monday)
        wk = [r for r in rows if monday <= r[0] <= monday + timedelta(days=4)]
        if want and [r[0] for r in wk] == want and all(r[2] is not None and r[3] is not None for r in wk):
            out.append({"price": max(r[2] for r in wk), "source": SRC_PRIOR_WEEK_HIGH, "date": monday.isoformat()})
            out.append({"price": min(r[3] for r in wk), "source": SRC_PRIOR_WEEK_LOW, "date": monday.isoformat()})

    if strategy == "gajjala":
        for lvl in C.PSY_LEVELS:
            out.append({"price": float(lvl), "source": SRC_PSY, "date": None})
    return out


# ── level coverage (§3.2 obstacles, §2.2 #6) ──────────────────────────────────────────────────────────────────────
LEVEL_GROUPS = ("intraday", "prior_day", "prior_week")   # the source groups `levels` builds (PSY needs no bars)
DAILY_LEVEL_SOURCES = (SRC_PRIOR_DAY_HIGH, SRC_PRIOR_DAY_LOW, SRC_PRIOR_WEEK_HIGH, SRC_PRIOR_WEEK_LOW)
SPLIT_NOT_NEEDED = "not_needed"                          # no daily-bar level was built: nothing to mix


def _day_of(x: Any) -> Optional[date]:
    """A day from a date / 'YYYY-MM-DD…' / a moment (its ET date). None when unreadable."""
    if x is None:
        return None
    if isinstance(x, date) and not isinstance(x, datetime):
        return x
    m = SS.parse_ts(x)
    if m is not None:
        return m.astimezone(SS.ET).date()
    try:
        return SS.as_day(x)
    except SS.CalendarError:
        return None


def split_check(splits: Optional[dict], first_day: Optional[date], last_day: Optional[date]) -> dict:
    """{"split": unchecked | none_in_window | suspect, "events": [...]} for the span (`first_day`, `last_day`].

    §2.2 #6: a stored signal price (as printed on `D`) is never mixed with daily bars that a split may have re-adjusted
    after they were printed. Which way a frame is adjusted cannot be proved here, so ANY split executing inside the
    span is `suspect`. `splits` = {"rows": [{execution_date, split_from, split_to}], "since": day, "read_at": moment}
    (the `si_share_basis.splits` sub-doc shape, status ok). The list counts as read only when it reaches back to
    `first_day` (`since` ≤ it) and was read on or after `last_day`; else — or `splits` None — `unchecked` (the value is
    kept and labelled, and a test leaves it out)."""
    from research_context.market import SPLIT_NONE, SPLIT_SUSPECT, SPLIT_UNCHECKED
    if first_day is None:
        return {"split": SPLIT_NOT_NEEDED, "events": []}
    if last_day is None:
        return {"split": SPLIT_UNCHECKED, "events": [], "why": "the frame's cache day is unknown"}
    if not isinstance(splits, dict) or not isinstance(splits.get("rows"), list):
        return {"split": SPLIT_UNCHECKED, "events": [], "why": "split list not read"}
    since, read_at = _day_of(splits.get("since")), _day_of(splits.get("read_at"))
    if since is None or since > first_day or read_at is None or read_at < last_day:
        return {"split": SPLIT_UNCHECKED, "events": [], "why": "split list does not cover the span",
                "since": since, "read_at": read_at}
    events = []
    for sp in splits["rows"]:
        e = _day_of((sp or {}).get("execution_date")) if isinstance(sp, dict) else None
        if e is None:
            return {"split": SPLIT_SUSPECT, "events": [{"execution_date": None, "why": "unreadable split row"}]}
        if first_day < e <= last_day:
            events.append({"execution_date": e, "split_from": _num(sp.get("split_from")),
                           "split_to": _num(sp.get("split_to"))})
    return {"split": SPLIT_SUSPECT if events else SPLIT_NONE, "events": events, "first_day": first_day,
            "last_day": last_day}


def level_gaps(day_bars, daily, D, T, *, entry_frame_min: int, daily_reason: Optional[str] = None,
               splits: Optional[dict] = None, cache_day: Any = None) -> dict:
    """Which level groups `levels` could NOT build, and the split check of the daily ones — so `execution.read` never
    calls a partial set the nearest obstacle (a missing source could be nearer).

    -> {"intraday": reason | None, "prior_day": reason | None, "prior_week": reason | None, "split": split_check}.
      * intraday: no minute of `D` on file, or none at / after the entry bar's open (the cache stops before it) →
        `minutes_not_cached`. Minutes on file with none before the entry bar = a real empty set, not a gap.
      * prior_day / prior_week: no closed daily frame → `daily_reason` (`no_cached_frame` by default); the prior
        session / a session of the prior ISO week not on file → `missing_end`.
      * split: `split_check(splits, first daily level day, cache_day)` (`cache_day` = the day the daily frame was
        cached; the frame may have been re-adjusted up to then)."""
    if isinstance(entry_frame_min, bool) or not isinstance(entry_frame_min, int) or entry_frame_min < 1:
        raise ValueError(f"entry_frame_min must be a positive int, not {entry_frame_min!r}")
    day = SS.check_covered(SS.as_day(D))
    t_close = _moment(T, "T")
    entry_open = t_close - timedelta(minutes=entry_frame_min)
    mins = minute_rows(day_bars, day)
    out: dict = {"intraday": None, "prior_day": None, "prior_week": None}
    if not mins or not any(b[0] + ONE_MIN > entry_open for b in mins):
        out["intraday"] = "minutes_not_cached"
    rows = _before(daily_rows(daily), day)
    first = None
    if not rows:
        out["prior_day"] = out["prior_week"] = S.check_reason(daily_reason or "no_cached_frame")
    else:
        from catalysts.medical.reaction import prev_market_day
        pd_ = prev_market_day(day)
        if rows[-1][0] != pd_:
            out["prior_day"] = "missing_end"
        else:
            first = pd_
        monday = day - timedelta(days=day.weekday()) - timedelta(days=7)
        want = _week_sessions(monday)
        wk = [r[0] for r in rows if monday <= r[0] <= monday + timedelta(days=4)]
        if not want or wk != want:
            out["prior_week"] = "missing_end"
        else:
            first = monday if first is None else min(first, monday)
    out["split"] = split_check(splits, first, _day_of(cache_day))
    return out


# ── liquidity (§3.2) ──────────────────────────────────────────────────────────────────────────────────────────────
def liquidity(daily, day_bars, D, T) -> dict:
    """{adv_usd_50, session_usd}: the median close × volume of the last `C.ADV_SESSIONS` daily bars before `D`
    (fewer → `short_history`), and Σ close × volume of the session's 1-minute bars closed by `T` (none →
    `minutes_not_cached`). Neither is a filter."""
    day = SS.check_covered(SS.as_day(D))
    t_close = _moment(T, "T")
    rows = _before(daily_rows(daily), day)[-C.ADV_SESSIONS:]
    n = C.ADV_SESSIONS
    if len(rows) < n:
        adv = S.field("adv_usd_50", None, kind="measured", source="daily bars", as_of=None,
                      inputs={"n": len(rows), "need": n}, reason="short_history")
    else:
        dv = [r[4] * r[5] for r in rows if r[4] is not None and r[5] is not None]
        if len(dv) < n:
            adv = S.field("adv_usd_50", None, kind="measured", source="daily bars", as_of=None,
                          inputs={"n": len(dv), "need": n}, reason="short_history")
        else:
            med = statistics.median(dv)
            adv = S.field("adv_usd_50", med if med > 0 else None, kind="measured", source="daily bars",
                          as_of=rows[-1][0], inputs={"n": n, "first": rows[0][0], "last": rows[-1][0]},
                          reason=None if med > 0 else "zero_median")
    mins = [b for b in closed_by(minute_rows(day_bars, day), t_close) if b[4] is not None and b[5] is not None]
    if not mins:
        ses = S.field("session_usd", None, kind="measured", source="1-minute bars", as_of=None,
                      inputs={"closed_by": t_close}, reason="minutes_not_cached")
    else:
        ses = S.field("session_usd", sum(b[4] * b[5] for b in mins), kind="measured", source="1-minute bars",
                      as_of=mins[-1][0] + ONE_MIN,
                      inputs={"closed_by": t_close, "bars_n": len(mins), "basis": "sum(close*volume) per 1-minute bar"})
    return {"adv_usd_50": adv, "session_usd": ses}


# ── stored-state flags (§3.1) ─────────────────────────────────────────────────────────────────────────────────────
def _halt_first(row: dict) -> Optional[datetime]:
    d, t = row.get("date"), row.get("first_halt_time")
    if not isinstance(t, str) or len(t.strip()) < 5:
        return None
    try:
        day = SS.as_day(d)
        hh = time.fromisoformat(t.strip()[:8])
    except (ValueError, SS.CalendarError):
        return None
    return datetime.combine(day, hh, tzinfo=SS.ET)


def _halt(rows: dict, P: datetime) -> dict:
    src = FLAG_SOURCES["halt"]
    out = {}
    for k in HALT_LATER_FIELDS:
        out[f"flags.halt.{k}"] = S.field(f"flags.halt.{k}", None, kind="copied", source=src, as_of=None,
                                         reason="not_captured_live")
    name = "flags.halt.halted_before_P"
    if "halt" not in rows:
        out[name] = S.field(name, None, kind="copied", source=src, as_of=None, reason="not_captured_live")
        return out
    row = rows.get("halt")
    if not isinstance(row, dict):
        out[name] = S.field(name, None, kind="copied", source=src, as_of=None, reason="not_covered")
        return out
    first = _halt_first(row)
    if first is None:
        out[name] = S.field(name, None, kind="copied", source=src, as_of=None, reason="not_captured_live")
        return out
    # Refix 2026-12-24: ONLY halted_before_P is stored. A first halt after P is a later fact: its time never reaches
    # `as_of` or `inputs` (it used to, as `inputs.first_halt_time`). Halted → as_of = the halt (≤ P); not → as_of = P.
    halted = bool(first <= P)
    out[name] = S.field(name, halted, kind="copied", source=src, as_of=first if halted else P, inputs={"P": P})
    return out


def flags(rows: Optional[dict], P) -> dict:
    """{flags.halt.*, flags.filings, flags.catalyst, flags.short_interest, flags.borrow} at `P`.

    Halt: only `halted_before_P` (first halt ≤ P) is served; the rest of the halt row is updated all day, so it is null,
    `not_captured_live`. A first halt after `P` reads False, never True. Others: a row `{value, as_of, source}` is
    copied only when `sessions.known_by(as_of, P)`; else `not_captured_live`. A key read with no row → `not_covered`."""
    rows = rows if isinstance(rows, dict) else {}
    p = _moment(P, "P")
    out = _halt(rows, p)
    for k in FLAG_KEYS[1:]:
        name = f"flags.{k}"
        src = FLAG_SOURCES[k]
        if k not in rows:
            out[name] = S.field(name, None, kind="copied", source=src, as_of=None, reason="not_captured_live")
            continue
        row = rows.get(k)
        if not isinstance(row, dict) or row.get("value") is None:
            out[name] = S.field(name, None, kind="copied", source=src, as_of=None, reason="not_covered")
            continue
        as_of = row.get("as_of")
        if not SS.known_by(as_of, p):
            out[name] = S.field(name, None, kind="copied", source=src, as_of=None, reason="not_captured_live",
                                inputs={"as_of_seen": as_of if isinstance(as_of, (str, int, float)) else None})
            continue
        out[name] = S.field(name, row.get("value"), kind="copied", source=str(row.get("source") or src),
                            as_of=SS.parse_ts(as_of) or as_of)
    return out


__all__ = ["levels", "level_gaps", "split_check", "liquidity", "flags", "daily_rows", "minute_rows", "closed_by",
           "LookAheadError", "LEVEL_SOURCES", "DAILY_LEVEL_SOURCES", "LEVEL_GROUPS", "FLAG_KEYS", "STRATEGIES",
           "SIDES"]
