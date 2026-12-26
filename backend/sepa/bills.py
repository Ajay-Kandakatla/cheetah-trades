"""Treasury-bill hurdle: the stored row shape, the reader and the pure accrual (spec 2026-12-24 §2.1, §2.3 D2, §5.1).

This module owns the shape of the bill rows in `antonacci_inputs` (`bill|DATE`). It writes nothing, fetches nothing,
opens no database and reads no clock. The FRED read lives in `scripts/antonacci_fetch.py` (WP-F, its own process,
never `sepa.fred._fetch`: one HTTP 400 there switches FRED off for the whole api). Storing rows is HC-11, not built.

A YIELD IS NOT A RETURN. FRED gives a yield in percent per year. A price return of BIL / SGOV / SHV is not a bill
return either: their yield is paid as dividends (BIL's stored 252-session price return was +0.02%, inv_data.md §6).
Only `accrue` turns a yield into a return, and only over the exact dates it is given.

TWO CASH NUMBERS, TWO TYPES (Ajay, relayed by Dot, 2026-12-26), never mixed
  `BillSeries` / `accrue`              DGS1MO, the OPERATIONAL PROXY: a yield accrued by the day (OPERATIONAL_LABEL).
  `FrenchDailyRF` / `compound_french`  Ken French daily RF, HISTORICAL STUDY only: a return per trading day, read from
                                       one file pinned by its sha256 (STUDY_LABEL). Neither path takes the other type.

THREE SEPARATE THINGS ABOUT A RATE (2026-12-26; sources in docs/antonacci/data_sources.md section 7)
  observation date   the day the yield is for.
  availability       the first moment it could be known: 16:15 ET on the next H.15 publication day AFTER the
                     observation date (`available_at`). H.15 comes out Monday to Friday at 4:15 pm, not on holidays or
                     when the Board is closed; the 2026-12-23 release ended with the 2026-12-22 rate.
  proved coverage    `covered_from` .. `covered_to`: the latest unbroken run of calendar days in which every expected
                     rate is in the read. Worked out from the rows; a stored `covered_to` is never believed.

STORED SHAPE (one series per store; the reader refuses a mix)
  {"_id": "bill|2026-12-22", "kind": "bill", "date": "2026-12-22", "series": "DGS1MO", "yield_pct": 4.34,
   "basis": <SERIES text>, "quote": "yield_percent_per_year_not_a_return", "source": <url, no key>,
   "read_at": "2026-12-24T07:05:00-05:00"}
  a day FRED prints as "." keeps its own row: the same shape with "yield_pct": None and "no_rate": True.
  {"_id": "bill|read", "kind": "bill_read", "series": "DGS1MO", "read_at": ..., "covered_from": ..., "covered_to": ...,
   "observations_n": 251, "no_rate_n": 11, "source": ...}

ACCRUAL (`accrue`, OURS: the paper names the 1-month bill, p5, and no day count)
  For every calendar day d with start <= d < end the rate in force is that day's own observation; growth *= 1 +
  yield_pct / 100 / DAY_COUNT. Return = growth - 1, a fraction. A rate is carried ONLY over a weekend, or over a
  weekday that is BOTH on the pinned closed list (BOND_CLOSED) AND printed by FRED as ".". DAY_COUNT 365 = the
  actual/365 bond-equivalent basis the investment-yield series are quoted on; it is OURS and a HIS CALL (WP-F report).
  A discount-basis series (DTB4WK, DTB3) is refused, not converted: no conversion formula has been verified (WP-F
  VERIFY). One bad day makes the whole window unknown (value None, reason, `missing_date`), never zero:
    - no series / no observation                                      bill_not_loaded
    - a discount-basis series                                         discount_basis_not_converted
    - the first observation is after `start`                          bill_starts_after_window
    - the read stamp has no time or no time zone                      bill_read_time_not_known
    - the day is after the read, or its rate was not out by then      bill_read_before_window_end
    - a weekday rate that was already out is not in the read          bill_expected_rate_missing
    - FRED printed "." on a day that is not on the closed list        bill_no_rate_on_expected_day
    - a listed closed weekday without FRED's "." row                  bill_closed_day_not_in_read
    - a day outside the years whose calendar is pinned                bill_calendar_not_pinned

THE MOMENT JUDGED (2026-12-26, look-ahead). `accrue` and `bill_return` need `at`, the moment the answer is for. There is
no default: a rate or a read from after it was not known then. These block too, whatever the read holds:
    - `at` is None or has no time or no time zone                     bill_judged_moment_not_known
    - a rate the window needs was not out yet at `at`                 bill_rate_not_out_when_judged
    - every rate was out, but this read was made after `at`           bill_read_after_moment_judged
A window that ends on session D needs the rate of the day before D, out on D at 16:15 ET when H.15 comes out on D. When it
does not (2026-12-24, Columbus Day, Veterans Day), the window ending on D cannot pass that evening.
"""
from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, FrozenSet, Iterable, List, Mapping, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

COLLECTION = "antonacci_inputs"          # spec §2.3 D2; HC-11: nothing writes it yet
KIND_ROW = "bill"
KIND_READ = "bill_read"
READ_ID = "bill|read"
QUOTE = "yield_percent_per_year_not_a_return"

# The documented series (H.15 via FRED). Pinned equal to `scripts/antonacci_fetch.BILL_SERIES` by a test.
SERIES = {
    "DGS1MO": "1-month constant maturity, investment basis, percent per year",
    "DTB4WK": "4-week bill secondary market, discount basis, percent per year",
    "DTB3": "3-month bill secondary market, discount basis, percent per year",
}
DEFAULT_SERIES = "DGS1MO"                # spec §2.3 proposal (the paper's 1-month maturity); HIS CALL
INVESTMENT_BASIS = ("DGS1MO",)           # accrued as quoted; the others are refused
DAY_COUNT = 365                          # OURS, HIS CALL (see the module text)

R_NOT_LOADED = "bill_not_loaded"
R_DISCOUNT = "discount_basis_not_converted"
R_STARTS_LATE = "bill_starts_after_window"
R_READ_STALE = "bill_read_before_window_end"
R_BAD_WINDOW = "window_end_not_after_start"
R_READ_TIME = "bill_read_time_not_known"
R_MISSING = "bill_expected_rate_missing"
R_NO_RATE = "bill_no_rate_on_expected_day"
R_CLOSED_NOT_SHOWN = "bill_closed_day_not_in_read"
R_CALENDAR = "bill_calendar_not_pinned"
R_MOMENT = "bill_judged_moment_not_known"
R_NOT_OUT = "bill_rate_not_out_when_judged"
R_READ_LATER = "bill_read_after_moment_judged"

OPERATIONAL_LABEL = "operational proxy: 1-month Treasury yield accrued, not an observed bill total return"
STUDY_LABEL = "historical study only: Ken French daily RF, a 1-month bill return per trading day"

TEXT = {
    R_NOT_LOADED: "Treasury-bill rate not loaded",
    R_DISCOUNT: "Treasury-bill series is on a discount basis; no verified conversion",
    R_STARTS_LATE: "Treasury-bill series starts after the window",
    R_READ_STALE: "Treasury-bill rate not read up to the window end",
    R_BAD_WINDOW: "window end is not after its start",
    R_READ_TIME: "time of the Treasury-bill read not known",
    R_MISSING: "an expected Treasury-bill rate is missing",
    R_NO_RATE: "no Treasury-bill rate printed on a day that is not a listed closed day",
    R_CLOSED_NOT_SHOWN: "a closed day is not shown in the Treasury-bill read",
    R_CALENDAR: "closed days for this year not checked yet",
    R_MOMENT: "the moment judged is not known, so the Treasury-bill rate is not used",
    R_NOT_OUT: "a Treasury-bill rate was not out yet at the moment judged",
    R_READ_LATER: "the Treasury-bill read was made after the moment judged",
}


# ── the calendar (pinned by hand from the pages named; a day not listed is an ordinary day and must have a rate) ─────
def _days(*iso: str) -> FrozenSet[date]:
    return frozenset(date.fromisoformat(x) for x in iso)


# Weekdays with no Treasury constant-maturity rate = full closes of the U.S. bond market.
#   2025: SIFMA U.S. Holiday Archive. 2026: SIFMA Holiday Schedule (both read 2026-12-26).
#   Good Friday is a full close in 2025, but only a noon early close on 2026-04-03: that day must have a rate.
#   2027: SIFMA for Jan 1; the rest are the Federal Reserve K.8 dates on which every Fed office is closed. NOT listed,
#   so they block until SIFMA's 2027 list is read: Good Friday 03-26, and the Fridays before a Saturday holiday
#   (06-18, 12-24, 12-31), when the Reserve Banks stay open.
BOND_CLOSED = _days(
    "2025-01-01", "2025-01-20", "2025-02-17", "2025-04-18", "2025-05-26", "2025-06-19", "2025-07-04", "2025-09-01",
    "2025-10-13", "2025-11-11", "2025-11-27", "2025-12-25",
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-05-25", "2026-06-19", "2026-07-03", "2026-09-07", "2026-10-12",
    "2026-11-11", "2026-11-26", "2026-12-25",
    "2027-01-01", "2027-01-18", "2027-02-15", "2027-05-31", "2027-07-05", "2027-09-06", "2027-10-11", "2027-11-11",
    "2027-11-25")

# Weekdays on which H.15 does not come out ("not posted on holidays or in the event that the Board is closed").
#   2025: OPM federal holidays. 2026 and 2027: Federal Reserve K.8, with the Board's Fridays before a Saturday holiday.
#   2026-12-24: on 12-26 the H.15 page still showed the 12-23 release and FRED showed 12-28 as the next one.
#   Good Friday is NOT here: the Board is open.
NO_H15 = _days(
    "2025-01-01", "2025-01-20", "2025-02-17", "2025-05-26", "2025-06-19", "2025-07-04", "2025-09-01", "2025-10-13",
    "2025-11-11", "2025-11-27", "2025-12-25",
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-05-25", "2026-06-19", "2026-07-03", "2026-09-07", "2026-10-12",
    "2026-11-11", "2026-11-26", "2026-12-24", "2026-12-25",
    "2027-01-01", "2027-01-18", "2027-02-15", "2027-05-31", "2027-06-18", "2027-07-05", "2027-09-06", "2027-10-11",
    "2027-11-11", "2027-11-25", "2027-12-24", "2027-12-31")

CALENDAR_YEARS = (2025, 2026, 2027)
H15_TIME = time(16, 15)                  # Eastern; it does not move with an early stock close


def rate_expected(d: date) -> Optional[bool]:
    """True = a Treasury rate must exist for `d`; False = weekend or listed close; None = that year is not pinned."""
    if d.weekday() >= 5:
        return False
    if d.year not in CALENDAR_YEARS:
        return None
    return d not in BOND_CLOSED


def available_at(d: date) -> Optional[datetime]:
    """The first moment the rate FOR `d` could be known: 16:15 ET on the next H.15 publication day after `d`. A lower
    bound (a release can be late), never proof that it came out. None = the calendar of that day is not pinned."""
    p = d + timedelta(days=1)
    while p.year in CALENDAR_YEARS:
        if p.weekday() < 5 and p not in NO_H15:
            return datetime.combine(p, H15_TIME, tzinfo=ET)
        p += timedelta(days=1)
    return None


# ── types ─────────────────────────────────────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class BillSeries:
    """One validated series: observations oldest first, unique dates, finite yields. `covered_from` / `covered_to` are
    for display: `make_series` works them out from the rows and `accrue` never reads them."""
    series: str
    observations: Tuple[Tuple[date, float], ...]
    covered_to: Optional[date]
    read_at: Optional[str] = None
    source: Optional[str] = None
    no_rate_days: Tuple[date, ...] = ()   # days FRED printed as "."
    covered_from: Optional[date] = None

    @property
    def label(self) -> Optional[str]:
        return OPERATIONAL_LABEL if self.series in INVESTMENT_BASIS else None

    @property
    def basis(self) -> str:
        """The text the boards serve: what the series is and, for the one that is accrued, that it is a proxy."""
        return f"{SERIES[self.series]} ({self.label})" if self.label else SERIES[self.series]

    @property
    def last_observation(self) -> Optional[date]:
        return self.observations[-1][0] if self.observations else None


@dataclass(frozen=True)
class Accrual:
    start: date
    end: date
    value: Optional[float]                # fraction; None = not known
    reason: Optional[str] = None
    series: Optional[str] = None
    days: int = 0
    first_rate_date: Optional[date] = None
    last_rate_date: Optional[date] = None
    max_carry_days: Optional[int] = None
    covered_to: Optional[date] = None
    read_at: Optional[str] = None
    source: Optional[str] = None
    missing_date: Optional[date] = None   # the first day that blocks the window
    label: Optional[str] = None

    @property
    def text(self) -> Optional[str]:
        t = TEXT.get(self.reason) if self.reason else None
        return f"{t}: {self.missing_date.isoformat()}" if t and self.missing_date else t


# ── small readers ─────────────────────────────────────────────────────────────────────────────────────────────────
def _day(x: Any) -> date:
    if isinstance(x, datetime):
        return x.date()
    if isinstance(x, date):
        return x
    return date.fromisoformat(str(x)[:10])


def _stamp(x: Any) -> Tuple[Optional[date], Optional[datetime]]:
    """(day, moment) of a read stamp. The moment (UTC) needs a time AND a time zone: a bare date or a naive stamp cannot
    be placed before or after 16:15 ET, so its moment is None and nothing is proved by it. (None, None) = no stamp."""
    if x is None:
        return None, None
    if isinstance(x, date) and not isinstance(x, datetime):
        return x, None
    if not isinstance(x, datetime):
        t = str(x)
        if len(t) == 10:
            return date.fromisoformat(t), None
        x = datetime.fromisoformat(t.replace("Z", "+00:00"))
    if x.tzinfo is None or x.utcoffset() is None:
        return x.date(), None
    return x.astimezone(ET).date(), x.astimezone(timezone.utc)


def _yield(v: Any) -> float:
    if v is None or isinstance(v, bool):
        raise ValueError("bill yield missing")
    f = float(v)
    if not math.isfinite(f):
        raise ValueError("bill yield not finite")
    return f


def _check_series(series: Any) -> str:
    if series not in SERIES:
        raise ValueError(f"bill series {series!r} is not one of the documented ids ({', '.join(SERIES)})")
    return str(series)


_RATE, _CARRY = "rate", "carry"


def _day_status(d: date, rates: Mapping[date, float], no_rate: Any, read_day: Optional[date],
                read_moment: Optional[datetime], judged: Optional[datetime] = None) -> str:
    """What the read proves about calendar day `d`: _RATE, _CARRY, or the reason it proves nothing. `judged` = the
    moment the answer is for (`accrue` always gives it); None = only what the read itself covers (`_proved_run`)."""
    if read_day is None or read_moment is None:
        return R_READ_TIME
    out = available_at(d)
    if judged is not None and out is not None and out > judged and (d in rates or rate_expected(d)):
        return R_NOT_OUT
    if d > read_day:
        return R_READ_STALE
    if d in rates:
        if out is None:
            return R_CALENDAR
        return _RATE if out <= read_moment else R_READ_STALE
    expected = rate_expected(d)
    if expected is None:
        return R_CALENDAR
    if not expected:
        return _CARRY if (d.weekday() >= 5 or d in no_rate) else R_CLOSED_NOT_SHOWN
    if d in no_rate:
        return R_NO_RATE
    if out is None:
        return R_CALENDAR
    return R_MISSING if out <= read_moment else R_READ_STALE


def _proved_run(rates: Mapping[date, float], no_rate: Any, read_day: Optional[date],
                read_moment: Optional[datetime]) -> Tuple[Optional[date], Optional[date]]:
    """The latest unbroken run of proved days, (first, last); it starts on a rate. (None, None) = nothing proved."""
    def st(d):
        return _day_status(d, rates, no_rate, read_day, read_moment)
    one = timedelta(days=1)
    last = next((d for d in sorted(rates, reverse=True) if st(d) == _RATE), None)
    if last is None:
        return None, None
    first, d, oldest = last, last - one, min(rates)
    while d >= oldest and st(d) in (_RATE, _CARRY):
        if d in rates:
            first = d
        d -= one
    while st(last + one) == _CARRY:
        last += one
    return first, last


def make_series(series: str, observations: Iterable[Sequence[Any]], read_at: Any, source: Optional[str] = None,
                no_rate_days: Iterable[Any] = ()) -> BillSeries:
    """Validate and sort. Two different yields on one date, a rate and a "." on one date, and any row dated after the
    read day are refused; the same yield twice is one observation. The coverage is worked out here, never passed in."""
    sid = _check_series(series)
    by: dict = {}
    for row in observations:
        d, v = _day(row[0]), _yield(row[1])
        if d in by and by[d] != v:
            raise ValueError(f"bill {sid}: two yields on {d.isoformat()}")
        by[d] = v
    dots = tuple(sorted({_day(d) for d in no_rate_days}))
    both = [d for d in dots if d in by]
    if both:
        raise ValueError(f"bill {sid}: a yield and a no-rate mark on {both[0].isoformat()}")
    day, moment = _stamp(read_at)
    if day is not None:
        late = [d for d in list(by) + list(dots) if d > day]
        if late:
            raise ValueError(f"bill {sid}: a row for {min(late).isoformat()}, after the read day {day.isoformat()}")
    first, last = _proved_run(by, frozenset(dots), day, moment)
    stamp = read_at.isoformat() if isinstance(read_at, date) else read_at
    return BillSeries(sid, tuple(sorted(by.items())), last, stamp, source, dots, first)


# ── the stored shape ──────────────────────────────────────────────────────────────────────────────────────────────
def row_id(d: Any) -> str:
    return f"bill|{_day(d).isoformat()}"


def rows_from_parsed(parsed: Mapping[str, Any], read_at: str) -> List[dict]:
    """PURE: `antonacci_fetch.parse_bill` output + the read stamp -> the rows to store (one per day FRED printed, a "."
    day included, then the read row). Nothing is written here."""
    if (parsed or {}).get("kind") != QUOTE:
        raise ValueError("refused: not a bill yield read")
    s = make_series(parsed.get("series"), parsed.get("observations") or [], read_at, parsed.get("source"),
                    parsed.get("no_rate_days") or [])
    base = {"kind": KIND_ROW, "series": s.series, "basis": SERIES[s.series], "quote": QUOTE, "source": s.source,
            "read_at": read_at}
    rows = [dict(base, _id=row_id(d), date=d.isoformat(), yield_pct=v) for d, v in s.observations]
    rows += [dict(base, _id=row_id(d), date=d.isoformat(), yield_pct=None, no_rate=True) for d in s.no_rate_days]
    rows.sort(key=lambda r: r["date"])
    rows.append({"_id": READ_ID, "kind": KIND_READ, "series": s.series, "read_at": read_at,
                 "covered_from": s.covered_from.isoformat() if s.covered_from else None,
                 "covered_to": s.covered_to.isoformat() if s.covered_to else None,
                 "observations_n": len(s.observations), "no_rate_n": len(s.no_rate_days), "source": s.source})
    return rows


def from_rows(rows: Iterable[Mapping[str, Any]], series: str = DEFAULT_SERIES) -> Optional[BillSeries]:
    """Stored rows -> a series. None when there is no observation row or no read row. Rows of another series, or a
    row that is neither kind, are refused. The stored `covered_to` is NOT read: coverage comes from the day rows, so a
    row set that only claims it proves nothing."""
    sid = _check_series(series)
    obs, dots, read = [], [], None
    for r in rows or []:
        k = r.get("kind")
        if k not in (KIND_ROW, KIND_READ):
            raise ValueError(f"refused: a {k!r} row among the bill rows")
        if r.get("series") != sid:
            raise ValueError(f"refused: series {r.get('series')!r} among {sid} rows")
        if k == KIND_READ:
            read = r
        else:
            if r.get("quote") != QUOTE:
                raise ValueError("refused: a bill row that does not say it is a yield")
            if r.get("no_rate") is True and r.get("yield_pct") is None:
                dots.append(r.get("date"))
            else:
                obs.append((r.get("date"), r.get("yield_pct")))
    if not obs or read is None:
        return None
    return make_series(sid, obs, read.get("read_at"), read.get("source"), dots)


def read_stored(db: Any, series: str = DEFAULT_SERIES) -> Optional[BillSeries]:
    """Read-only: `db[COLLECTION].find(...)` on an injected handle. Opens nothing; None when the handle is None."""
    sid = _check_series(series)
    if db is None:
        return None
    cur = db[COLLECTION].find({"kind": {"$in": [KIND_ROW, KIND_READ]}, "series": sid})
    return from_rows(list(cur), sid)


def from_fetch_file(payload: Mapping[str, Any]) -> Optional[BillSeries]:
    """A study-folder file written by `antonacci_fetch.py --approved` (`bill_<SERIES>.json`), with its
    `fetched_at` as the read stamp. None when the file is not a found read."""
    if not payload or payload.get("result") != "found" or not payload.get("fetched_at"):
        return None
    if payload.get("kind") != QUOTE:
        raise ValueError("refused: not a bill yield read")
    return make_series(payload.get("series"), payload.get("observations") or [], payload["fetched_at"],
                       payload.get("source"), payload.get("no_rate_days") or [])


# ── the accrual ───────────────────────────────────────────────────────────────────────────────────────────────────
def accrue(series: Optional[BillSeries], start: Any, end: Any, at: Any) -> Accrual:
    """Operational proxy return (fraction) over calendar days [start, end), as known at the moment `at` (required: an
    aware time; None blocks, it never means now). See the module text for every unknown."""
    if series is not None and not isinstance(series, BillSeries):
        raise TypeError("refused: the operational accrual takes a BillSeries only, never the study series")
    s, e = _day(start), _day(end)
    if e <= s:
        return Accrual(s, e, None, R_BAD_WINDOW)
    if series is None or not series.observations:
        return Accrual(s, e, None, R_NOT_LOADED)
    meta = dict(series=series.series, covered_to=series.covered_to, read_at=series.read_at, source=series.source,
                label=series.label)
    if series.series not in INVESTMENT_BASIS:
        return Accrual(s, e, None, R_DISCOUNT, **meta)
    judged = _stamp(at)[1]
    if judged is None:
        return Accrual(s, e, None, R_MOMENT, **meta)
    if series.observations[0][0] > s:
        return Accrual(s, e, None, R_STARTS_LATE, missing_date=s, **meta)
    rates, dots = dict(series.observations), frozenset(series.no_rate_days)
    read_day, moment = _stamp(series.read_at)
    one = timedelta(days=1)

    def st(d):
        return _day_status(d, rates, dots, read_day, moment, judged)

    # the rate in force on `start`: its own, or the last one before it with only closed days in between
    b, why = s, st(s)
    while why == _CARRY:
        b -= one
        why = st(b)
    if why != _RATE:
        return Accrual(s, e, None, why, missing_date=b, **meta)
    first_rate = last_rate = b
    growth, d, carry, max_carry, days = 1.0, s, 0, 0, 0
    while d < e:
        why = st(d)
        if why == _RATE:
            last_rate, carry = d, 0
        elif why != _CARRY:
            return Accrual(s, e, None, why, missing_date=d, **meta)
        carry += 1
        max_carry = max(max_carry, carry)
        growth *= 1.0 + rates[last_rate] / 100.0 / DAY_COUNT
        days += 1
        d += one
    if moment > judged:
        return Accrual(s, e, None, R_READ_LATER, **meta)
    return Accrual(s, e, growth - 1.0, None, days=days, first_rate_date=first_rate, last_rate_date=last_rate,
                   max_carry_days=max_carry, **meta)


def bill_return(series: Optional[BillSeries], start: Any, end: Any, at: Any):
    """The accrual as `sepa.antonacci.momentum.BillReturn` (the type its absolute check accepts), same dates, judged at
    `at` (required, see `accrue`). `as_of` = the last proved day of the series. `reason`, `text` and `missing_date` say
    why `value` is None; `label` says what the number is."""
    from sepa.antonacci.momentum import BillReturn
    a = accrue(series, start, end, at)
    as_of = a.covered_to.isoformat() if a.covered_to else None
    return BillReturn(start=a.start, end=a.end, value=a.value, as_of=as_of, source=a.series, reason=a.reason,
                      text=a.text, missing_date=a.missing_date, label=a.label)


# ── the study series: Ken French daily RF ─────────────────────────────────────────────────────────────────────────
# One file, F-F_Research_Data_Factors_daily.csv, pinned by its sha256: the library rewrites the history with each
# monthly release. Layout and units: docs/antonacci/data_sources.md section 7. Anything unlike that layout is refused.
FRENCH_HEADER = ("", "Mkt-RF", "SMB", "HML", "RF")
FRENCH_MISSING = (-99.99, -999.0)        # the file's own missing marks
_VINTAGE_RE = re.compile(r"\b((?:19|20)\d{2}(?:0[1-9]|1[0-2]))\s+CRSP\s+database", re.IGNORECASE)


@dataclass(frozen=True)
class FrenchDailyRF:
    """STUDY ONLY: RF in percent per trading day, on dates checked against a session list. Not a `BillSeries`."""
    rates: Tuple[Tuple[date, float], ...]
    sha256: str
    vintage: str                          # YYYYMM of the CRSP database named in the file
    vintage_line: str
    header: str
    label: str = STUDY_LABEL


@dataclass(frozen=True)
class StudyReturn:
    """STUDY ONLY: RF compounded close(start) to close(end), a fraction. Not a `momentum.BillReturn`."""
    start: date
    end: date
    value: float
    days: int
    sha256: str
    vintage: str
    label: str = STUDY_LABEL


def parse_french_daily_rf(raw: bytes, expected_sha256: str, sessions: Iterable[Any]) -> FrenchDailyRF:
    """PURE: the CSV's bytes -> the RF days inside [first, last] of `sessions`. Raises ValueError when the bytes are not
    the pinned file, the layout differs, or the file's days there are not exactly the sessions."""
    if not isinstance(raw, (bytes, bytearray)):
        raise TypeError("the French file is read as bytes")
    want = str(expected_sha256 or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", want):
        raise ValueError("refused: the expected sha256 of the French file is required")
    got = hashlib.sha256(bytes(raw)).hexdigest()
    if got != want:
        raise ValueError(f"refused: French file sha256 {got} is not the pinned {want}")
    days = [_day(x) for x in sessions]
    if not days or any(b <= a for a, b in zip(days, days[1:])):
        raise ValueError("refused: the session list must be given, oldest first, each day once")
    lines = bytes(raw).decode("latin-1").splitlines()
    heads = [i for i, ln in enumerate(lines) if tuple(c.strip() for c in ln.split(",")) == FRENCH_HEADER]
    if len(heads) != 1:
        raise ValueError(f"refused: French file has {len(heads)} header lines {','.join(FRENCH_HEADER)}, not one")
    h = heads[0]
    marks = [(m.group(1), ln.strip()) for ln in lines[:h] for m in [_VINTAGE_RE.search(ln)] if m]
    if len(marks) != 1:
        raise ValueError("refused: French file does not name one CRSP vintage above its header")
    table: dict = {}
    k = h + 1
    while k < len(lines) and lines[k].strip():
        c = [x.strip() for x in lines[k].split(",")]
        if len(c) != len(FRENCH_HEADER) or not re.fullmatch(r"\d{8}", c[0]):
            raise ValueError(f"refused: French file line {k + 1} is not a daily row")
        d, v = datetime.strptime(c[0], "%Y%m%d").date(), _yield(c[-1])
        if table and d <= max(table):
            raise ValueError(f"refused: French file day {d.isoformat()} is out of order")
        table[d] = v
        k += 1
    if any(re.match(r"\s*\d{4,8}\s*,", ln) for ln in lines[k:]):
        raise ValueError("refused: French file has rows after the daily table")
    inside = [d for d in table if days[0] <= d <= days[-1]]
    if inside != days:
        odd = min(set(inside) ^ set(days))
        raise ValueError(f"refused: French file and the session list differ on {odd.isoformat()}")
    bad = [d for d in inside if table[d] in FRENCH_MISSING]
    if bad:
        raise ValueError(f"refused: French RF is marked missing on {bad[0].isoformat()}")
    return FrenchDailyRF(tuple((d, table[d]) for d in inside), got, marks[0][0], marks[0][1], lines[h].strip())


def compound_french(rf: FrenchDailyRF, start: Any, end: Any) -> StudyReturn:
    """Study return from the close of `start` to the close of `end`: the RF of every session after `start` up to and
    including `end`. Both must be checked sessions of `rf`; else ValueError."""
    if not isinstance(rf, FrenchDailyRF):
        raise TypeError("refused: the study path takes a FrenchDailyRF only, never the operational bill series")
    s, e = _day(start), _day(end)
    have = {d for d, _ in rf.rates}
    if e <= s or s not in have or e not in have:
        raise ValueError(f"refused: {s.isoformat()} to {e.isoformat()} is not a window between two checked sessions")
    used = [v for d, v in rf.rates if s < d <= e]
    growth = 1.0
    for v in used:
        growth *= 1.0 + v / 100.0
    return StudyReturn(s, e, growth - 1.0, len(used), rf.sha256, rf.vintage)


__all__ = ["BillSeries", "Accrual", "SERIES", "DEFAULT_SERIES", "INVESTMENT_BASIS", "DAY_COUNT", "COLLECTION",
           "KIND_ROW", "KIND_READ", "READ_ID", "QUOTE", "TEXT", "OPERATIONAL_LABEL", "STUDY_LABEL", "BOND_CLOSED",
           "NO_H15", "CALENDAR_YEARS", "H15_TIME", "R_NOT_LOADED", "R_DISCOUNT", "R_STARTS_LATE", "R_READ_STALE",
           "R_BAD_WINDOW", "R_READ_TIME", "R_MISSING", "R_NO_RATE", "R_CLOSED_NOT_SHOWN", "R_CALENDAR",
           "R_MOMENT", "R_NOT_OUT", "R_READ_LATER",
           "rate_expected", "available_at", "make_series", "row_id", "rows_from_parsed", "from_rows", "read_stored",
           "from_fetch_file", "accrue", "bill_return", "FrenchDailyRF", "StudyReturn", "parse_french_daily_rf",
           "compound_french"]
