"""Treasury-bill hurdle: the stored row shape, the reader and the pure accrual (spec 2026-12-24 §2.1, §2.3 D2, §5.1).

This module owns the shape of the bill rows in `antonacci_inputs` (`bill|DATE`). It writes nothing, fetches nothing,
opens no database and reads no clock. The FRED read lives in `scripts/antonacci_fetch.py` (WP-F, its own process,
never `sepa.fred._fetch`: one HTTP 400 there switches FRED off for the whole api). Storing rows is HC-11, not built.

A YIELD IS NOT A RETURN. FRED gives a yield in percent per year. A price return of BIL / SGOV / SHV is not a bill
return either: their yield is paid as dividends (BIL's stored 252-session price return was +0.02%, inv_data.md §6).
Only `accrue` turns a yield into a return, and only over the exact dates it is given.

STORED SHAPE (one series per store; the reader refuses a mix)
  {"_id": "bill|2026-12-22", "kind": "bill", "date": "2026-12-22", "series": "DGS1MO", "yield_pct": 4.34,
   "basis": <SERIES text>, "quote": "yield_percent_per_year_not_a_return", "source": <url, no key>,
   "read_at": "2026-12-24T07:05:00-05:00"}
  {"_id": "bill|read", "kind": "bill_read", "series": "DGS1MO", "read_at": ..., "covered_to": "2026-12-24",
   "observations_n": 6123, "source": ...}
  `covered_to` = the ET day the series was read through. A window that runs past it is NOT KNOWN: an old read never
  stands in for a new one.

ACCRUAL (`accrue`, OURS: the paper names the 1-month bill, p5, and no day count)
  For every calendar day d with start <= d < end the rate in force is the latest observation dated on or before d
  (FRED leaves weekends and holidays out); growth *= 1 + yield_pct / 100 / DAY_COUNT. Return = growth - 1, a
  fraction. DAY_COUNT 365 = the actual/365 bond-equivalent basis the investment-yield series are quoted on; it is
  OURS and a HIS CALL (WP-F report). A discount-basis series (DTB4WK, DTB3) is refused, not converted: no
  conversion formula has been verified (WP-F VERIFY). Unknown, never zero, when:
    - no series / no observation                         bill_not_loaded
    - a discount-basis series                            discount_basis_not_converted
    - the first observation is after `start`             bill_starts_after_window
    - the read does not cover the last accrued day       bill_read_before_window_end
  The longest run of calendar days carried on one observation is returned (`max_carry_days`), shown, never a gate:
  no limit has been measured (HIS CALL).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Iterable, List, Mapping, Optional, Sequence, Tuple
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

TEXT = {
    R_NOT_LOADED: "Treasury-bill rate not loaded",
    R_DISCOUNT: "Treasury-bill series is on a discount basis; no verified conversion",
    R_STARTS_LATE: "Treasury-bill series starts after the window",
    R_READ_STALE: "Treasury-bill rate not read up to the window end",
    R_BAD_WINDOW: "window end is not after its start",
}


# ── types ─────────────────────────────────────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class BillSeries:
    """One validated series: observations oldest first, unique dates, finite yields."""
    series: str
    observations: Tuple[Tuple[date, float], ...]
    covered_to: Optional[date]
    read_at: Optional[str] = None
    source: Optional[str] = None

    @property
    def basis(self) -> str:
        return SERIES[self.series]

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

    @property
    def text(self) -> Optional[str]:
        return TEXT.get(self.reason) if self.reason else None


# ── small readers ─────────────────────────────────────────────────────────────────────────────────────────────────
def _day(x: Any) -> date:
    if isinstance(x, datetime):
        return x.date()
    if isinstance(x, date):
        return x
    return date.fromisoformat(str(x)[:10])


def _et_day(iso: Any) -> date:
    """The ET day of an ISO stamp (a bare date is that date). A naive stamp is read as UTC."""
    if isinstance(iso, date) and not isinstance(iso, datetime):
        return iso
    s = str(iso)
    if len(s) == 10:
        return date.fromisoformat(s)
    dt = iso if isinstance(iso, datetime) else datetime.fromisoformat(s.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        from datetime import timezone
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(ET).date()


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


def make_series(series: str, observations: Iterable[Sequence[Any]], covered_to: Any,
                read_at: Optional[str] = None, source: Optional[str] = None) -> BillSeries:
    """Validate and sort. Two different yields on one date are refused; the same yield twice is one observation."""
    sid = _check_series(series)
    by: dict = {}
    for row in observations:
        d, v = _day(row[0]), _yield(row[1])
        if d in by and by[d] != v:
            raise ValueError(f"bill {sid}: two yields on {d.isoformat()}")
        by[d] = v
    obs = tuple(sorted(by.items()))
    cov = _day(covered_to) if covered_to is not None else None
    if cov is not None and obs and obs[-1][0] > cov:
        raise ValueError(f"bill {sid}: an observation after the read day {cov.isoformat()}")
    return BillSeries(sid, obs, cov, read_at, source)


# ── the stored shape ──────────────────────────────────────────────────────────────────────────────────────────────
def row_id(d: Any) -> str:
    return f"bill|{_day(d).isoformat()}"


def rows_from_parsed(parsed: Mapping[str, Any], read_at: str) -> List[dict]:
    """PURE: `antonacci_fetch.parse_bill` output + the read stamp -> the rows to store (observations, then the read
    row). Nothing is written here."""
    if (parsed or {}).get("kind") != QUOTE:
        raise ValueError("refused: not a bill yield read")
    s = make_series(parsed.get("series"), parsed.get("observations") or [], _et_day(read_at), read_at,
                    parsed.get("source"))
    rows = [{"_id": row_id(d), "kind": KIND_ROW, "date": d.isoformat(), "series": s.series, "yield_pct": v,
             "basis": s.basis, "quote": QUOTE, "source": s.source, "read_at": read_at} for d, v in s.observations]
    rows.append({"_id": READ_ID, "kind": KIND_READ, "series": s.series, "read_at": read_at,
                 "covered_to": s.covered_to.isoformat(), "observations_n": len(s.observations), "source": s.source})
    return rows


def from_rows(rows: Iterable[Mapping[str, Any]], series: str = DEFAULT_SERIES) -> Optional[BillSeries]:
    """Stored rows -> a series. None when there is no observation row or no read row. Rows of another series, or a
    row that is neither kind, are refused."""
    sid = _check_series(series)
    obs, read = [], None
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
            obs.append((r.get("date"), r.get("yield_pct")))
    if not obs or read is None:
        return None
    return make_series(sid, obs, read.get("covered_to"), read.get("read_at"), read.get("source"))


def read_stored(db: Any, series: str = DEFAULT_SERIES) -> Optional[BillSeries]:
    """Read-only: `db[COLLECTION].find(...)` on an injected handle. Opens nothing; None when the handle is None."""
    sid = _check_series(series)
    if db is None:
        return None
    cur = db[COLLECTION].find({"kind": {"$in": [KIND_ROW, KIND_READ]}, "series": sid})
    return from_rows(list(cur), sid)


def from_fetch_file(payload: Mapping[str, Any]) -> Optional[BillSeries]:
    """A study-folder file written by `antonacci_fetch.py --approved` (`bill_<SERIES>.json`). Read through the
    file's `fetched_at` ET day. None when the file is not a found read."""
    if not payload or payload.get("result") != "found" or not payload.get("fetched_at"):
        return None
    if payload.get("kind") != QUOTE:
        raise ValueError("refused: not a bill yield read")
    return make_series(payload.get("series"), payload.get("observations") or [], _et_day(payload["fetched_at"]),
                       payload.get("fetched_at"), payload.get("source"))


# ── the accrual ───────────────────────────────────────────────────────────────────────────────────────────────────
def accrue(series: Optional[BillSeries], start: Any, end: Any) -> Accrual:
    """Bill return (fraction) over calendar days [start, end). See the module text for every unknown."""
    s, e = _day(start), _day(end)
    if e <= s:
        return Accrual(s, e, None, R_BAD_WINDOW)
    if series is None or not series.observations:
        return Accrual(s, e, None, R_NOT_LOADED)
    meta = dict(series=series.series, covered_to=series.covered_to, read_at=series.read_at, source=series.source)
    if series.series not in INVESTMENT_BASIS:
        return Accrual(s, e, None, R_DISCOUNT, **meta)
    obs = series.observations
    if obs[0][0] > s:
        return Accrual(s, e, None, R_STARTS_LATE, **meta)
    last_day = e - timedelta(days=1)
    if series.covered_to is None or series.covered_to < last_day:
        return Accrual(s, e, None, R_READ_STALE, **meta)
    i = 0
    while i + 1 < len(obs) and obs[i + 1][0] <= s:
        i += 1
    first_rate = obs[i][0]
    growth, d, carry, max_carry, days = 1.0, s, 0, 0, 0
    while d < e:
        while i + 1 < len(obs) and obs[i + 1][0] <= d:
            i += 1
            carry = 0
        carry += 1
        max_carry = max(max_carry, carry)
        growth *= 1.0 + obs[i][1] / 100.0 / DAY_COUNT
        days += 1
        d += timedelta(days=1)
    return Accrual(s, e, growth - 1.0, None, days=days, first_rate_date=first_rate, last_rate_date=obs[i][0],
                   max_carry_days=max_carry, **meta)


def bill_return(series: Optional[BillSeries], start: Any, end: Any):
    """The accrual as `sepa.antonacci.momentum.BillReturn` (the type its absolute check accepts), same dates."""
    from sepa.antonacci.momentum import BillReturn
    a = accrue(series, start, end)
    as_of = a.covered_to.isoformat() if a.covered_to else None
    return BillReturn(start=a.start, end=a.end, value=a.value, as_of=as_of, source=a.series)


__all__ = ["BillSeries", "Accrual", "SERIES", "DEFAULT_SERIES", "INVESTMENT_BASIS", "DAY_COUNT", "COLLECTION",
           "KIND_ROW", "KIND_READ", "READ_ID", "QUOTE", "TEXT", "R_NOT_LOADED", "R_DISCOUNT", "R_STARTS_LATE",
           "R_READ_STALE", "R_BAD_WINDOW", "make_series", "row_id", "rows_from_parsed", "from_rows", "read_stored",
           "from_fetch_file", "accrue", "bill_return"]
