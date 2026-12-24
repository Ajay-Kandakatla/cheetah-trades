"""📐 SEPA Short Term — bars: one read of price_cache, the closed-bar rule, completed weeks and months (spec
sepa_short_term v2.1 §1.5 "Bars", §5.2, WP-1).

`load(symbols)`   ONE find on `price_cache` → {SYM: {frame, cached_at}}. A read, never a fetch, never a write. It
                  exists because `prices.bulk_cached_frames` hides `cached_at`; the reshaping (DatetimeIndex; open /
                  high / low / close / volume, then `_cut_foreign_head` and `_drop_phantom_tail`) is the app's own,
                  imported, never retyped. The store unavailable raises `BarsUnavailable` — an empty read is an error
                  for the caller to show, never "0 names".
`closed(meta)`    wraps `mcp_rs.bars_ro.closed_split` (ONE closed-bar rule for every reader; no second copy). With
                  `as_of`, bars after that day leave first, so no answer can see the future.
`weeks(closed)`   completed / developing / data_gap / calendar_unknown weeks; `months(closed)` the same by month.

THE BAR RULES (spec §1.5):
  * A week or month is `complete` only when it is over and every market day in it is stored and closed. Holiday weeks
    count with their own session count (2026-12-21 to 12-24 = 4 of 4).
  * The unfinished week or month is `developing`. It enters no measure.
  * A missing or extra session makes that period `data_gap`; only the windows that use it are blanked.
  * Volume is per FULL session: half days are left out of the average. A period with no full session, or with a full
    session whose volume is missing or zero, has unknown volume (None) — never a fail.
  * The app's holiday table starts in 2025 (`market_hours.reminder`): a period outside the years it covers reads
    `calendar_unknown`. A study passes `sessions=` (e.g. SPY's own bar days) for older years.
A day is the date part of the stored stamp (`prices._stored_day`), never an ET conversion.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from typing import Dict, Iterable, List, Optional

import pandas as pd

KIND_COMPLETE = "complete"
KIND_DEVELOPING = "developing"
KIND_GAP = "data_gap"
KIND_CAL_UNKNOWN = "calendar_unknown"
KINDS = (KIND_COMPLETE, KIND_DEVELOPING, KIND_GAP, KIND_CAL_UNKNOWN)

BASIS_AS_OF = "later_bar_on_file"
AS_OF_REASON = "cut at the as-of day: a later bar on file proves these sessions had ended"
STORE_UNAVAILABLE = "the price store is not reachable"


class BarsUnavailable(RuntimeError):
    """The price store could not be read. The caller serves an error state, never an empty list."""


# ── one read ───────────────────────────────────────────────────────────────────────────────────────────────────
def frame_from_doc(doc: dict) -> Optional[dict]:
    """{"frame", "cached_at"} of one price_cache doc — `prices.cached_frame_meta`'s reshaping. `cached_at` that is
    missing / not a number is served as None (so `closed` says "marked bad", never a silent drop). None when the doc
    has no usable bars."""
    from sepa import prices
    sym = str(doc.get("symbol") or "").strip().upper()
    bars = doc.get("bars") or []
    if not sym or not bars:
        return None
    df = pd.DataFrame(bars)
    if not {"date", "open", "high", "low", "close", "volume"} <= set(df.columns):
        return None
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date")[["open", "high", "low", "close", "volume"]]
    df = prices._drop_phantom_tail(prices._cut_foreign_head(df, sym))
    if df is None or df.empty:
        return None
    ca = doc.get("cached_at")
    ok = isinstance(ca, (int, float)) and not isinstance(ca, bool) and math.isfinite(float(ca))
    return {"frame": df, "cached_at": float(ca) if ok else None}


def load(symbols: Iterable[str], *, coll=None) -> Dict[str, dict]:
    """{SYM: {frame, cached_at}} for every symbol the cache holds — ONE find, never a fetch, never a write. An absent
    symbol is an absent key. `coll` injects the collection (tests); default `prices._get_mongo()`, the same handle
    `bulk_cached_frames` reads (the MCP server presets it). Raises `BarsUnavailable` when the store cannot be read."""
    syms: List[str] = []
    for s in symbols or []:
        s = str(s or "").strip().upper()
        if s and s not in syms:
            syms.append(s)
    if not syms:
        return {}
    if coll is None:
        from sepa import prices
        coll = prices._get_mongo()
    if coll is None:
        raise BarsUnavailable(STORE_UNAVAILABLE)
    out: Dict[str, dict] = {}
    try:
        cur = coll.find({"symbol": {"$in": syms}}, {"_id": 0, "symbol": 1, "cached_at": 1, "bars": 1})
        for doc in cur:
            try:
                m = frame_from_doc(doc)
            except Exception:                                   # noqa: BLE001 — one bad doc never sinks the read
                m = None
            if m is not None:
                out[str(doc.get("symbol")).strip().upper()] = m
    except BarsUnavailable:
        raise
    except Exception as exc:                                    # noqa: BLE001
        raise BarsUnavailable(f"{STORE_UNAVAILABLE}: {type(exc).__name__}") from None
    return out


# ── the closed-bar rule ────────────────────────────────────────────────────────────────────────────────────────
def _days(df) -> List[date]:
    """The stored day of every bar — `prices._stored_day` (the date part of the stamp) for a DatetimeIndex."""
    if df is None or len(df) == 0:
        return []
    return [ts.date() for ts in pd.DatetimeIndex(df.index)]


def closed(meta: Optional[dict], *, as_of: Optional[date] = None) -> dict:
    """{closed, partial, closed_basis, reason, as_of} — `bars_ro.closed_split(frame, cached_at)`, the one rule.

    `as_of` (a day): every bar after it leaves FIRST. If any did, the rest are closed by `later_bar_on_file` — a later
    bar proves those sessions ended — and nothing after `as_of` can reach an answer. `as_of` in the result = the last
    closed day (None when there is none)."""
    from mcp_rs import bars_ro
    if not meta or meta.get("frame") is None or len(meta["frame"]) == 0:
        return {"closed": None, "partial": None, "closed_basis": None, "reason": bars_ro.NO_HISTORY_REASON,
                "as_of": None}
    df = meta["frame"]
    if as_of is not None:
        days = _days(df)
        if days and days[-1] > as_of:
            keep = [d <= as_of for d in days]
            cut = df[keep]
            if len(cut) == 0:
                return {"closed": cut, "partial": None, "closed_basis": None, "reason": bars_ro.NO_CLOSED_REASON,
                        "as_of": None}
            if bars_ro.is_bad_cached_at(meta.get("cached_at")):
                return {"closed": None, "partial": None, "closed_basis": None,
                        "reason": bars_ro.BAD_HISTORY_REASON, "as_of": None}
            return {"closed": cut, "partial": None, "closed_basis": BASIS_AS_OF, "reason": AS_OF_REASON,
                    "as_of": _days(cut)[-1]}
    sp = bars_ro.closed_split(df, meta.get("cached_at"))
    c = sp.get("closed")
    sp["as_of"] = _days(c)[-1] if c is not None and len(c) else None
    return sp


# ── calendar ───────────────────────────────────────────────────────────────────────────────────────────────────
def _holidays() -> set:
    from market_hours.reminder import ALL_HOLIDAYS
    return set(ALL_HOLIDAYS)


def _half_days() -> set:
    from supply_demand.timeframes import HALF_DAYS
    return set(HALF_DAYS)


def calendar_years() -> tuple:
    """The years the app's holiday table covers (a year counts only when it lists at least one holiday)."""
    return tuple(sorted({int(d[:4]) for d in _holidays()}))


class _Calendar:
    """Market days from the app's holiday table, or from an explicit `sessions` list (a study's SPY bar days)."""

    def __init__(self, sessions: Optional[Iterable[date]] = None, half_days: Optional[Iterable] = None):
        self.half = {_as_date(d) for d in (half_days if half_days is not None else _half_days())}
        if sessions is not None:
            ss = sorted({_as_date(d) for d in sessions})
            self.sessions = set(ss)
            self.lo, self.hi = (ss[0], ss[-1]) if ss else (None, None)
            self.years = None
        else:
            self.sessions = None
            self.hol = {_as_date(d) for d in _holidays()}
            self.years = set(calendar_years())

    def known(self, d: date) -> bool:
        if self.sessions is not None:
            return self.lo is not None and self.lo <= d <= self.hi
        return d.year in self.years

    def is_market_day(self, d: date) -> bool:
        if self.sessions is not None:
            return d in self.sessions
        return d.weekday() < 5 and d not in self.hol


def _as_date(d) -> date:
    if isinstance(d, datetime):
        return d.date()
    if isinstance(d, date):
        return d
    return date.fromisoformat(str(d)[:10])


def market_days(start: date, end: date, *, sessions: Optional[Iterable[date]] = None) -> Optional[List[date]]:
    """Market days from `start` to `end` inclusive; None when any day in the span is outside the calendar."""
    cal = _Calendar(sessions)
    out, d = [], start
    while d <= end:
        if not cal.known(d):
            return None
        if cal.is_market_day(d):
            out.append(d)
        d += timedelta(days=1)
    return out


# ── weeks and months ───────────────────────────────────────────────────────────────────────────────────────────
def _week_span(d: date) -> tuple:
    start = d - timedelta(days=d.weekday())
    return start, start + timedelta(days=6)


def _month_span(d: date) -> tuple:
    start = d.replace(day=1)
    nxt = (start + timedelta(days=32)).replace(day=1)
    return start, nxt - timedelta(days=1)


def _unpack(c) -> tuple:
    """(frame, partial_day) from a `closed(...)` result or a bare closed frame."""
    if isinstance(c, dict):
        df = c.get("closed")
        part = c.get("partial") or None
        pday = _as_date(part["date"]) if part and part.get("date") else None
        return df, pday
    return c, None


def _f(x) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _bin(c, span, *, as_of: Optional[date], sessions, half_days) -> List[dict]:
    df, pday = _unpack(c)
    if df is None or len(df) == 0:
        return []
    days = _days(df)
    if as_of is not None:
        keep = [d <= as_of for d in days]
        df = df[keep]
        days = [d for d in days if d <= as_of]
        if pday is not None and pday > as_of:
            pday = None
        if not days:
            return []
    ref = as_of if as_of is not None else max([days[-1]] + ([pday] if pday else []))
    cal = _Calendar(sessions, half_days)
    o, h, l, cl, v = (df[k].tolist() for k in ("open", "high", "low", "close", "volume"))
    by_day = {d: i for i, d in enumerate(days)}
    first = days[0]

    out: List[dict] = []
    p_start, p_end = span(first)
    last_start, _ = span(ref)
    while p_start <= last_start:
        weekdays = [p_start + timedelta(days=k) for k in range((p_end - p_start).days + 1)]
        weekdays = [d for d in weekdays if d.weekday() < 5]
        stored = [d for d in weekdays if d in by_day]
        idx = [by_day[d] for d in stored]
        row = {"start": p_start.isoformat(), "end": None, "o": None, "h": None, "l": None, "c": None,
               "vol_per_full_session": None, "sessions_n": len(stored), "market_days_n": None, "half_days_n": None,
               "kind": None, "reason": None}
        known = all(cal.known(d) for d in weekdays)
        mdays = [d for d in weekdays if cal.is_market_day(d)] if known else None
        if pday is not None and p_start <= pday <= p_end:
            row["kind"], row["reason"] = KIND_DEVELOPING, f"the session of {pday.isoformat()} is not closed yet"
        elif known:
            future = [d for d in mdays if d > ref]
            missing = [d for d in mdays if d <= ref and d not in by_day]
            extra = [d for d in stored if d not in set(mdays)]
            if future:
                row["kind"], row["reason"] = KIND_DEVELOPING, f"{len(future)} market day(s) still to come"
            elif not mdays and not stored:
                p_start, p_end = span(p_end + timedelta(days=1))
                continue
            elif missing and missing[-1] < first:
                row["kind"], row["reason"] = KIND_GAP, "history starts inside this period"
            elif missing:
                row["kind"], row["reason"] = KIND_GAP, "missing session(s): " + ", ".join(
                    d.isoformat() for d in missing[:5])
            elif extra:
                row["kind"], row["reason"] = KIND_GAP, "bar on a day the calendar has closed: " + ", ".join(
                    d.isoformat() for d in extra[:5])
            else:
                row["kind"] = KIND_COMPLETE
        else:
            if any(d > ref for d in weekdays):
                row["kind"], row["reason"] = KIND_DEVELOPING, "the period has not ended"
            else:
                row["kind"], row["reason"] = KIND_CAL_UNKNOWN, "outside the app's holiday table"
        if known:
            row["market_days_n"] = len(mdays)
            row["half_days_n"] = sum(1 for d in mdays if d in cal.half)
            row["end"] = (mdays[-1] if mdays else weekdays[-1]).isoformat()
        else:
            row["half_days_n"] = sum(1 for d in stored if d in cal.half)
            row["end"] = (stored[-1] if stored else weekdays[-1]).isoformat()
        if idx:
            row["o"] = _f(o[idx[0]])
            row["h"] = max((_f(h[i]) for i in idx if _f(h[i]) is not None), default=None)
            row["l"] = min((_f(l[i]) for i in idx if _f(l[i]) is not None), default=None)
            row["c"] = _f(cl[idx[-1]])
            full = [i for i, d in zip(idx, stored) if d not in cal.half]
            vols = [_f(v[i]) for i in full]
            if full and all(x is not None and x > 0 for x in vols):
                row["vol_per_full_session"] = sum(vols) / len(vols)
        out.append(row)
        p_start, p_end = span(p_end + timedelta(days=1))
    return out


def weeks(c, *, as_of: Optional[date] = None, sessions: Optional[Iterable[date]] = None,
          half_days: Optional[Iterable] = None) -> List[dict]:
    """Every Monday–Friday week from the first closed bar to the as-of day, oldest first:
    {start, end, o, h, l, c, vol_per_full_session, sessions_n, market_days_n, half_days_n, kind, reason}.

    `c` = a `closed(...)` result (its partial bar marks the developing week) or a bare closed frame. `as_of` cuts every
    later bar first; default = the last closed day, or the partial bar's day. `end` = the period's last market day.
    Only `kind == "complete"` may enter a measure."""
    return _bin(c, _week_span, as_of=as_of, sessions=sessions, half_days=half_days)


def months(c, *, as_of: Optional[date] = None, sessions: Optional[Iterable[date]] = None,
           half_days: Optional[Iterable] = None) -> List[dict]:
    """The same as `weeks`, by calendar month."""
    return _bin(c, _month_span, as_of=as_of, sessions=sessions, half_days=half_days)


def completed(periods: List[dict]) -> List[dict]:
    """The complete periods only, oldest first."""
    return [p for p in periods if p["kind"] == KIND_COMPLETE]


__all__ = ["load", "frame_from_doc", "closed", "weeks", "months", "completed", "market_days", "calendar_years",
           "BarsUnavailable", "KINDS", "KIND_COMPLETE", "KIND_DEVELOPING", "KIND_GAP", "KIND_CAL_UNKNOWN",
           "BASIS_AS_OF"]
