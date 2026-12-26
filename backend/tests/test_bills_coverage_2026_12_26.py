"""Cash coverage (package B, 2026-12-26): what a Treasury-bill read PROVES.

ASK (Dot for Ajay, verbatim part): "one DGS1MO observation Jan 2 at 4.5% read Feb 1 currently accrues through Feb 1
(0.3705%) with no new observation. Missing expected H.15 publications must block eligibility; distinguish observation
date, actual availability and proved coverage, allow legitimate holiday carry only. H.15 publishes 4:15 ET, after normal
equity close. Add negative month-gap and after-close tests before connecting a cash feed."

Every yield, RF value and file here is SYNTHETIC. Nothing is fetched.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from sepa import bills as B
from sepa.antonacci import momentum as M
from sepa.short_term import build as SB

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND / "scripts") not in sys.path:
    sys.path.insert(0, str(BACKEND / "scripts"))
import antonacci_fetch as AF  # noqa: E402

LATE = "2027-06-01T12:00:00-04:00"        # a read long after every release used here
PCT = 3.65                                # 3.65 / 100 / 365 = 0.0001 a day


def D(s):
    return date.fromisoformat(s)


def span(a, b):
    a, b = D(a), D(b)
    return [a + timedelta(days=i) for i in range((b - a).days + 1)]


def read(a, b, at=LATE, drop=(), dots=(), pct=PCT, closed_dots=True):
    """A synthetic FRED read of [a, b]: a rate on every ordinary weekday, "." on the listed closed weekdays, less
    `drop` (no row at all), with `dots` printed as "."."""
    drop, dots = {D(x) for x in drop}, {D(x) for x in dots}
    week = [d for d in span(a, b) if d.weekday() < 5 and d not in drop]
    shut = {d for d in week if d in B.BOND_CLOSED}
    return B.make_series("DGS1MO", [(d, pct) for d in week if d not in shut | dots], at, "synthetic",
                         (shut if closed_dots else set()) | dots)


def accrue(s, start, end, at=LATE):
    """`B.accrue` judged at LATE, after every release and read used here: these tests are about the read alone. The
    moment itself is tested in "the moment judged" below."""
    return B.accrue(s, start, end, at)


def bill_return(s, start, end, at=LATE):
    return B.bill_return(s, start, end, at)


def blocked(a, reason, missing):
    assert a.value is None and a.reason == reason and a.missing_date == D(missing), a
    assert missing in a.text
    return True


# ═════════════════════════════════════════════ his case ══════════════════════════════════════════════════════════
def test_NEGATIVE_his_case_one_rate_on_jan_2_read_feb_1_is_unknown():
    s = B.make_series("DGS1MO", [("2026-01-02", 4.5)], "2026-02-01T12:00:00-05:00")
    a = accrue(s, D("2026-01-02"), D("2026-02-01"))
    old = (1 + 4.5 / 100 / 365) ** 30 - 1
    assert round(old * 100, 4) == 0.3705                       # the number the old code gave
    assert blocked(a, B.R_MISSING, "2026-01-05")
    assert (s.covered_from, s.covered_to) == (D("2026-01-02"), D("2026-01-04"))     # Friday, carried over the weekend
    br = bill_return(s, D("2026-01-02"), D("2026-02-01"))
    assert br.value is None and br.as_of == "2026-01-04"


def test_NEGATIVE_his_case_from_old_stored_rows_that_only_claim_a_covered_to():
    rows = [{"kind": B.KIND_ROW, "series": "DGS1MO", "date": "2026-01-02", "yield_pct": 4.5, "quote": B.QUOTE},
            {"kind": B.KIND_READ, "series": "DGS1MO", "covered_to": "2026-02-01", "observations_n": 1,
             "read_at": "2026-02-01T12:00:00-05:00"}]
    s = B.from_rows(rows)
    assert s.covered_to == D("2026-01-04")                      # the claim is not believed
    assert blocked(accrue(s, D("2026-01-02"), D("2026-02-01")), B.R_MISSING, "2026-01-05")


def test_NEGATIVE_a_series_built_with_a_covered_to_by_hand_proves_nothing():
    s = B.BillSeries("DGS1MO", ((D("2026-01-02"), 4.5),), D("2026-02-01"), "2026-02-01T12:00:00-05:00")
    assert blocked(accrue(s, D("2026-01-02"), D("2026-02-01")), B.R_MISSING, "2026-01-05")


def test_NEGATIVE_unknown_cash_never_passes_the_hurdle():
    s = B.make_series("DGS1MO", [("2026-01-02", 4.5)], "2026-02-01T12:00:00-05:00")
    w = M.Window(D("2026-01-02"), D("2026-01-20"), D("2026-02-02"))
    sm = M.SeriesMomentum("X", w, M.PriceReturn(w.start, w.end, 5.0), M.TotalReturn(w.start, w.end, 5.0), {}, 253)
    chk = M.absolute_check(sm, bill_return(s, w.start, w.end))
    assert chk.state == M.UNKNOWN and chk.reason == M.R_BILL_NOT_LOADED


# ═════════════════════════════════════════════ gaps ══════════════════════════════════════════════════════════════
def test_NEGATIVE_a_month_gap_in_the_middle_blocks_the_whole_window():
    gap = [d.isoformat() for d in span("2026-03-02", "2026-03-31")]
    s = read("2026-01-02", "2026-06-30", drop=gap)
    assert blocked(accrue(s, D("2026-01-02"), D("2026-07-01")), B.R_MISSING, "2026-03-02")
    assert accrue(s, D("2026-04-01"), D("2026-07-01")).value is not None       # the part after the gap is proved
    assert (s.covered_from, s.covered_to) == (D("2026-04-01"), D("2026-06-30"))


@pytest.mark.parametrize("gone", ["2026-03-10", "2026-03-13", "2026-03-16"])       # a Tuesday, a Friday, a Monday
def test_NEGATIVE_one_missing_weekday_blocks(gone):
    s = read("2026-03-02", "2026-03-31", drop=[gone])
    assert blocked(accrue(s, D("2026-03-02"), D("2026-03-31")), B.R_MISSING, gone)
    assert accrue(read("2026-03-02", "2026-03-31"), D("2026-03-02"), D("2026-03-31")).days == 29


def test_NEGATIVE_a_dot_on_a_normal_day_blocks_with_its_own_reason():
    s = read("2026-03-02", "2026-03-31", dots=["2026-03-11"])
    assert blocked(accrue(s, D("2026-03-02"), D("2026-03-31")), B.R_NO_RATE, "2026-03-11")


def test_NEGATIVE_a_dot_on_the_2026_good_friday_blocks_until_it_is_reviewed():
    """SIFMA: noon early close on 2026-04-03, not a full close."""
    assert B.rate_expected(D("2026-04-03")) is True
    s = read("2026-04-01", "2026-04-10", dots=["2026-04-03"])
    assert blocked(accrue(s, D("2026-04-01"), D("2026-04-10")), B.R_NO_RATE, "2026-04-03")


def test_NEGATIVE_a_window_that_starts_inside_a_gap_or_before_the_series():
    s = read("2026-03-02", "2026-03-31", drop=["2026-03-13"])
    assert blocked(accrue(s, D("2026-03-14"), D("2026-03-20")), B.R_MISSING, "2026-03-13")   # Saturday start
    assert blocked(accrue(s, D("2026-02-27"), D("2026-03-20")), B.R_STARTS_LATE, "2026-02-27")


# ═════════════════════════════════════════════ carry: weekends and listed closed days only ═══════════════════════
@pytest.mark.parametrize("name,a,b,start,end,shut,run", [
    ("long weekend (Presidents Day)", "2026-02-09", "2026-02-20", "2026-02-13", "2026-02-18", "2026-02-16", 4),
    ("Good Friday, a full close", "2025-04-14", "2025-04-25", "2025-04-17", "2025-04-23", "2025-04-18", 4),
    ("Columbus Day, stocks open", "2026-10-05", "2026-10-16", "2026-10-09", "2026-10-15", "2026-10-12", 4),
    ("Veterans Day, stocks open", "2026-11-09", "2026-11-13", "2026-11-10", "2026-11-13", "2026-11-11", 2),
    ("July 4 on a Saturday, seen on Friday", "2026-06-29", "2026-07-10", "2026-07-02", "2026-07-08", "2026-07-03", 4),
])
def test_a_listed_closed_day_is_carried_only_with_its_dot(name, a, b, start, end, shut, run):
    ok = accrue(read(a, b), D(start), D(end))
    n = (D(end) - D(start)).days
    assert ok.reason is None and ok.days == n and ok.max_carry_days == run, name
    assert ok.value == pytest.approx(1.0001 ** n - 1, abs=1e-15)
    # NEGATIVE: the closed day with no row at all is a hole in the read, not a holiday
    assert blocked(accrue(read(a, b, closed_dots=False), D(start), D(end)), B.R_CLOSED_NOT_SHOWN, shut)
    # NEGATIVE: the ordinary day after it is still needed
    nxt = next(d for d in span(shut, b) if B.rate_expected(d))
    assert blocked(accrue(read(a, b, drop=[nxt.isoformat()]), D(start), D(end)), B.R_MISSING, nxt.isoformat())


def test_the_carried_rate_is_the_one_before_the_closed_days_never_the_one_after():
    s = B.make_series("DGS1MO", [("2026-02-13", 7.3), ("2026-02-17", 3.65)], LATE, None, ["2026-02-16"])
    a = accrue(s, D("2026-02-14"), D("2026-02-18"))                       # Sat, Sun, Mon at Friday's; Tue its own
    assert a.value == pytest.approx(1.0002 ** 3 * 1.0001 - 1, abs=1e-15)
    assert a.first_rate_date == D("2026-02-13") and a.last_rate_date == D("2026-02-17")


def test_a_holiday_at_the_end_of_the_window():
    """Thanksgiving: the window ends Friday 11-27, so its last accrued day is the closed Thursday."""
    w = (D("2026-11-23"), D("2026-11-27"))
    s = read("2026-11-23", "2026-11-26", at="2026-11-27T16:15:00-05:00")
    assert accrue(s, *w).value == pytest.approx(1.0001 ** 4 - 1, abs=1e-15) and s.covered_to == D("2026-11-26")
    early = read("2026-11-23", "2026-11-26", at="2026-11-27T16:14:59-05:00")
    assert blocked(accrue(early, *w), B.R_READ_STALE, "2026-11-25")       # Wednesday's rate comes out on Friday
    nodot = read("2026-11-23", "2026-11-25", at="2026-11-27T17:00:00-05:00")
    assert blocked(accrue(nodot, *w), B.R_CLOSED_NOT_SHOWN, "2026-11-26")


def test_the_year_boundary():
    s = read("2025-12-22", "2026-01-09")
    a = accrue(s, D("2025-12-24"), D("2026-01-06"))
    assert a.reason is None and a.days == 13
    assert blocked(accrue(read("2025-12-22", "2026-01-09", drop=["2025-12-31"]), D("2025-12-24"), D("2026-01-06")),
                   B.R_MISSING, "2025-12-31")
    # NEGATIVE: a year whose closed days nobody checked blocks
    late = B.make_series("DGS1MO", [(d, PCT) for d in span("2027-12-27", "2028-01-07") if d.weekday() < 5],
                         "2028-02-01T12:00:00-05:00")
    assert blocked(accrue(late, D("2027-12-27"), D("2028-01-05"), "2028-02-01T12:00:00-05:00"), B.R_CALENDAR,
                   "2027-12-30")
    assert B.rate_expected(D("2028-01-04")) is None and B.available_at(D("2028-01-04")) is None


# ═════════════════════════════════════════════ availability: 16:15 ET on the next H.15 day ═══════════════════════
def test_a_rate_is_out_on_the_next_publication_day_not_on_its_own():
    for d, out in [("2026-12-21", "2026-12-22T16:15:00-05:00"),              # Monday -> Tuesday
                   ("2026-12-18", "2026-12-21T16:15:00-05:00"),              # Friday -> Monday
                   ("2026-10-09", "2026-10-13T16:15:00-04:00"),              # over Columbus Day
                   ("2025-04-17", "2025-04-18T16:15:00-04:00"),              # Good Friday: the Board is open
                   ("2026-11-27", "2026-11-30T16:15:00-05:00"),              # an early stock close does not move it
                   ("2026-11-26", "2026-11-27T16:15:00-05:00"),              # released ON a half day, still 16:15
                   ("2026-12-23", "2026-12-28T16:15:00-05:00"),              # no H.15 on 12-24
                   ("2027-06-17", "2027-06-21T16:15:00-04:00")]:             # the Board is shut on Friday 06-18
        assert B.available_at(D(d)) == datetime.fromisoformat(out), d


@pytest.mark.parametrize("stamp,ok", [
    ("2026-12-22T16:05:00-05:00", False),        # after the stock close, before the release
    ("2026-12-22T16:14:59-05:00", False),
    ("2026-12-22T16:14:59.999999-05:00", False),
    ("2026-12-22T16:15:00-05:00", True),
    ("2026-12-22T21:15:00Z", True),              # the same moment, written in UTC
    ("2026-12-23T07:00:00-05:00", True),         # the next day
])
def test_after_close_the_window_ending_today_needs_the_release_of_1615(stamp, ok):
    s = read("2026-12-14", "2026-12-21", at=stamp)
    a = accrue(s, D("2026-12-14"), D("2026-12-22"))
    if ok:
        assert a.reason is None and s.covered_to == D("2026-12-21")
    else:
        assert blocked(a, B.R_READ_STALE, "2026-12-21") and s.covered_to == D("2026-12-20")


def test_the_last_rate_of_a_dec_24_window_is_not_out_before_dec_28():
    w = (D("2026-12-14"), D("2026-12-24"))
    for stamp in ("2026-12-24T17:00:00-05:00", "2026-12-26T12:00:00-05:00", "2026-12-28T16:14:59-05:00"):
        assert blocked(accrue(read("2026-12-14", "2026-12-22", at=stamp), *w), B.R_READ_STALE, "2026-12-23")
    assert accrue(read("2026-12-14", "2026-12-23", at="2026-12-28T16:15:00-05:00"), *w).value is not None


@pytest.mark.parametrize("obs,end,before,at", [
    ("2026-03-05", "2026-03-06", "2026-03-06T21:14:59Z", "2026-03-06T21:15:00Z"),      # winter time: 16:15 = 21:15 UTC
    ("2026-03-06", "2026-03-09", "2026-03-09T20:14:59Z", "2026-03-09T20:15:00Z"),      # summer time from 03-08
    ("2026-10-29", "2026-10-30", "2026-10-30T20:14:59Z", "2026-10-30T20:15:00Z"),
    ("2026-10-30", "2026-11-02", "2026-11-02T21:14:59Z", "2026-11-02T21:15:00Z"),      # winter time from 11-01
])
def test_both_sides_of_the_clock_change(obs, end, before, at):
    assert blocked(accrue(read(obs, obs, at=before), D(obs), D(end)), B.R_READ_STALE, obs)
    assert accrue(read(obs, obs, at=at), D(obs), D(end)).value is not None


def test_NEGATIVE_days_after_the_read_are_never_covered():
    """Good Friday 2025: Thursday's rate is out on Friday at 16:15, and the weekend after it has not happened yet."""
    s = B.make_series("DGS1MO", [("2025-04-17", PCT)], "2025-04-18T17:00:00-04:00", None, ["2025-04-18"])
    assert s.covered_to == D("2025-04-18")
    assert blocked(accrue(s, D("2025-04-17"), D("2025-04-21")), B.R_READ_STALE, "2025-04-19")


@pytest.mark.parametrize("stamp", ["2026-12-23T18:00:00", "2026-12-23", D("2026-12-23"), None,
                                   datetime(2026, 12, 23, 18, 0)])
def test_NEGATIVE_a_read_stamp_without_a_time_or_a_zone_proves_nothing(stamp):
    s = read("2026-12-14", "2026-12-21", at=stamp)
    assert s.covered_to is None
    assert blocked(accrue(s, D("2026-12-14"), D("2026-12-22")), B.R_READ_TIME, "2026-12-14")
    aware = read("2026-12-14", "2026-12-21", at=datetime(2026, 12, 23, 23, 0, tzinfo=timezone.utc))
    assert accrue(aware, D("2026-12-14"), D("2026-12-22")).value is not None


def test_NEGATIVE_a_future_dated_row_is_refused():
    at = "2026-12-22T17:00:00-05:00"
    with pytest.raises(ValueError, match="2026-12-23"):
        B.make_series("DGS1MO", [("2026-12-21", 4.0), ("2026-12-23", 4.0)], at)
    with pytest.raises(ValueError, match="2026-12-23"):
        B.make_series("DGS1MO", [("2026-12-21", 4.0)], at, None, ["2026-12-23"])
    # a rate for the read day itself cannot have been out yet: kept, never counted
    s = B.make_series("DGS1MO", [("2026-12-21", 4.0), ("2026-12-22", 4.0)], at)
    assert s.covered_to == D("2026-12-21")
    assert blocked(accrue(s, D("2026-12-21"), D("2026-12-23")), B.R_READ_STALE, "2026-12-22")


# ═════════════════════════════════════════════ the moment judged (look-ahead) ════════════════════════════════════
W24 = (D("2025-12-23"), D("2026-12-24"))                  # Dual Momentum v2's 12-month window on the 12-24 session


def test_NEGATIVE_the_critics_case_a_read_from_the_future_never_passes():
    """Judged on the evening of 12-24 with a read stamped 12-28, whose last rate (12-23) was not out yet."""
    s = read("2025-12-23", "2026-12-23", at="2026-12-28T17:00:00-05:00")
    assert blocked(B.accrue(s, *W24, "2026-12-24T17:00:00-05:00"), B.R_NOT_OUT, "2026-12-23")
    br = B.bill_return(s, *W24, "2026-12-24T17:00:00-05:00")
    assert br.value is None and br.blocked and br.reason == B.R_NOT_OUT and br.missing_date == D("2026-12-23")
    assert br.text == "a Treasury-bill rate was not out yet at the moment judged: 2026-12-23"
    assert br.label == B.OPERATIONAL_LABEL
    assert B.accrue(s, *W24, "2026-12-28T17:00:00-05:00").value is not None                   # the control


@pytest.mark.parametrize("at,ok", [
    ("2026-12-24T17:00:00-05:00", False), ("2026-12-26T12:00:00-05:00", False), ("2026-12-28T16:14:59-05:00", False),
    ("2026-12-28T16:15:00-05:00", True), ("2026-12-28T21:15:00Z", True)])
def test_the_dec_24_window_is_known_from_dec_28_at_1615_and_not_a_second_before(at, ok):
    a = B.accrue(read("2025-12-23", "2026-12-23", at="2026-12-28T16:15:00-05:00"), *W24, at)
    assert (a.value is not None) if ok else blocked(a, B.R_NOT_OUT, "2026-12-23")


def test_NEGATIVE_a_read_made_after_the_moment_judged_blocks_even_when_every_rate_was_out():
    w = (D("2026-12-14"), D("2026-12-22"))
    s = read("2026-12-14", "2026-12-21", at="2026-12-23T07:00:00-05:00")
    a = B.accrue(s, *w, "2026-12-23T06:59:59-05:00")
    assert a.value is None and a.reason == B.R_READ_LATER and a.missing_date is None
    assert a.text == B.TEXT[B.R_READ_LATER]
    assert B.accrue(s, *w, "2026-12-23T07:00:00-05:00").value is not None                     # the same second is fine


def test_NEGATIVE_an_honest_early_read_is_told_that_the_rate_is_not_out_not_that_the_read_is_old():
    s = read("2025-12-23", "2026-12-22", at="2026-12-24T17:00:00-05:00")
    assert blocked(B.accrue(s, *W24, "2026-12-24T17:30:00-05:00"), B.R_NOT_OUT, "2026-12-23")
    assert blocked(B.accrue(s, *W24, "2026-12-28T17:00:00-05:00"), B.R_READ_STALE, "2026-12-23")   # now a new read helps


@pytest.mark.parametrize("at", [None, "2026-12-23", D("2026-12-23"), "2026-12-23T18:00:00",
                                datetime(2026, 12, 23, 18, 0)])
def test_NEGATIVE_no_moment_or_one_that_cannot_be_placed_blocks_and_never_means_now(at):
    w = (D("2026-12-14"), D("2026-12-22"))
    s = read("2026-12-14", "2026-12-21", at="2026-12-22T17:00:00-05:00")
    a = B.accrue(s, *w, at)
    assert a.value is None and a.reason == B.R_MOMENT and a.text
    assert B.bill_return(s, *w, at).value is None
    for call in (B.accrue, B.bill_return):
        with pytest.raises(TypeError, match="at"):
            call(s, *w)                                                                       # not optional
    assert B.accrue(s, *w, datetime(2026, 12, 23, 23, 0, tzinfo=timezone.utc)).value is not None


def _evenings(year):
    """Every session of `year` judged at 17:00 ET that day, with a read made that same minute holding every rate."""
    for d in [x for x in AF.sessions_back(300, date(year, 12, 31)) if x.year == year]:
        days = AF.sessions_back(AF.window_sessions(), d)
        if days[0] < D("2025-01-02"):                      # before the first rate of the synthetic read
            continue
        at = datetime(d.year, d.month, d.day, 17, 0, tzinfo=B.ET)
        s = read("2025-01-02", (d - timedelta(days=1)).isoformat(), at=at)
        w = M.window_of(days)
        yield d, B.accrue(s, days[0], d, at), B.accrue(s, w.start, w.end, at)


def test_which_windows_can_pass_on_their_own_evening():
    """12-1 (the Antonacci board): always. 12 months (Dual Momentum v2): the last rate needed is the day BEFORE the
    session, out that day at 16:15, so an ordinary evening passes; the sessions with no H.15 of their own do not."""
    got = list(_evenings(2026))
    assert len(got) > 240 and all(c.value is not None for _, _, c in got)
    assert [(d.isoformat(), a.reason, a.missing_date.isoformat()) for d, a, _ in got if a.value is None] == [
        ("2026-10-12", B.R_NOT_OUT, "2026-10-09"), ("2026-11-11", B.R_NOT_OUT, "2026-11-10"),
        ("2026-12-24", B.R_NOT_OUT, "2026-12-23")]


def test_NEGATIVE_an_ordinary_evening_before_the_release_blocks():
    w = (D("2025-12-19"), D("2026-12-22"))
    for at, ok in (("2026-12-22T16:05:00-05:00", False), ("2026-12-22T17:00:00-05:00", True)):
        a = B.accrue(read("2025-12-19", "2026-12-21", at=at), *w, at)
        assert (a.value is not None) if ok else blocked(a, B.R_NOT_OUT, "2026-12-21")


# ═════════════════════════════════════════════ the pinned calendar ═══════════════════════════════════════════════
def test_the_pinned_calendar_is_weekdays_in_the_pinned_years_and_agrees_with_the_house_stock_calendar():
    from market_hours.reminder import ALL_HOLIDAYS
    for days in (B.BOND_CLOSED, B.NO_H15):
        assert all(d.weekday() < 5 and d.year in B.CALENDAR_YEARS for d in days)
    for y in (2025, 2026):
        house = {D(h) for h in ALL_HOLIDAYS if h.startswith(str(y))}
        mine = {d for d in B.BOND_CLOSED if d.year == y}
        assert {d.strftime("%m-%d") for d in mine - house} == \
            ({"10-13", "11-11"} if y == 2025 else {"10-12", "11-11"})       # bond holidays, stock sessions
        assert house - mine <= {D("2026-04-03"), D("2025-01-09")}           # stocks shut, bonds not a full close
    # the 2027 days nobody has confirmed as bond closes are NOT carried
    for x in ("2027-03-26", "2027-06-18", "2027-12-24", "2027-12-31"):
        assert B.rate_expected(D(x)) is True


# ═════════════════════════════════════════════ FRED's "." is evidence ════════════════════════════════════════════
def test_the_parser_and_the_stored_rows_keep_the_dots():
    body = {"observations": [{"date": "2026-11-10", "value": "3.65"}, {"date": "2026-11-11", "value": "."},
                             {"date": "2026-11-12", "value": "3.65"}, {"date": "2026-11-13", "value": "junk"}]}
    p = AF.parse_bill(body, "DGS1MO")
    assert p["no_rate_days"] == ["2026-11-11"] and p["dropped_missing"] == 2   # junk is counted, never a "."
    rows = B.rows_from_parsed(dict(p, source="synthetic"), LATE)
    assert [(r["_id"], r.get("no_rate")) for r in rows] == [
        ("bill|2026-11-10", None), ("bill|2026-11-11", True), ("bill|2026-11-12", None), (B.READ_ID, None)]
    s = B.from_rows(json.loads(json.dumps(rows)))
    assert accrue(s, D("2026-11-10"), D("2026-11-13")).days == 3
    assert B.from_fetch_file(dict(p, result="found", fetched_at=LATE, source="synthetic")) == s
    # NEGATIVE: the same rows without the "." row (the old shape) prove nothing over the holiday
    old = B.from_rows([r for r in rows if not r.get("no_rate")])
    assert blocked(accrue(old, D("2026-11-10"), D("2026-11-13")), B.R_CLOSED_NOT_SHOWN, "2026-11-11")


def test_NEGATIVE_a_bill_row_with_no_yield_and_no_mark_or_both_is_refused():
    row = {"kind": B.KIND_ROW, "series": "DGS1MO", "date": "2026-11-10", "yield_pct": None, "quote": B.QUOTE}
    end = {"kind": B.KIND_READ, "series": "DGS1MO", "read_at": LATE}
    for bad in (row, dict(row, no_rate="yes")):
        with pytest.raises(ValueError):
            B.from_rows([bad, end])
    with pytest.raises(ValueError, match="no-rate mark"):
        B.make_series("DGS1MO", [("2026-11-10", 4.0)], LATE, None, ["2026-11-10"])


# ═════════════════════════════════════════════ labels ════════════════════════════════════════════════════════════
def test_the_accrual_is_served_as_an_operational_proxy():
    text = "operational proxy: 1-month Treasury yield accrued, not an observed bill total return"
    s = read("2026-03-02", "2026-03-31")
    assert B.OPERATIONAL_LABEL == text and s.label == text and text in s.basis      # DM v2 serves `basis`
    assert accrue(s, D("2026-03-02"), D("2026-03-31")).label == text
    disc = B.make_series("DTB3", [("2026-03-02", 4.0)], LATE)
    assert disc.label is None and "proxy" not in disc.basis                         # it is never accrued


# ═════════════════════════════════════════════ the French study series ═══════════════════════════════════════════
SESS = [d for d in span("2026-01-02", "2026-01-30") if d.weekday() < 5 and d != D("2026-01-19")]


def french(days=SESS, rf=0.015, vintage="This file was created by using the 202602 CRSP database.",
           head=",Mkt-RF,SMB,HML,RF", tail="Copyright 2026 Eugene F. Fama and Kenneth R. French", rows=None):
    body = rows if rows is not None else [f"{d:%Y%m%d},    0.10,   -0.20,    0.30,   {rf}" for d in days]
    raw = "\r\n".join([vintage, "Synthetic test file.", "", head] + body + ["", tail, ""]).encode()
    return raw, hashlib.sha256(raw).hexdigest()


def test_french_daily_rf_is_parsed_and_compounded_in_percent_per_trading_day():
    raw, sha = french()
    rf = B.parse_french_daily_rf(raw, sha, SESS)
    assert rf.vintage == "202602" and "202602 CRSP" in rf.vintage_line and rf.header == ",Mkt-RF,SMB,HML,RF"
    assert rf.sha256 == sha and [d for d, _ in rf.rates] == SESS and rf.label == B.STUDY_LABEL
    r = B.compound_french(rf, D("2026-01-02"), D("2026-01-30"))
    assert r.days == len(SESS) - 1                                    # the start day's own RF is before its close
    assert r.value == pytest.approx(1.00015 ** (len(SESS) - 1) - 1, abs=1e-15)
    part = B.parse_french_daily_rf(raw, sha, SESS[3:9])               # only the checked days are kept
    assert [d for d, _ in part.rates] == SESS[3:9]
    with pytest.raises(ValueError, match="checked sessions"):
        B.compound_french(part, SESS[0], SESS[5])


@pytest.mark.parametrize("why,kw,match", [
    ("a session is missing", {"days": SESS[:5] + SESS[6:]}, "2026-01-09"),
    ("a day that is no session", {"days": sorted(SESS + [D("2026-01-19")])}, "2026-01-19"),
    ("no vintage", {"vintage": "no vintage here"}, "CRSP vintage"),
    ("other columns", {"head": ",Mkt-RF,SMB,HML,RMW,CMA,RF"}, "header"),
    ("a monthly table", {"rows": ["202601, 1, 2, 3, 0.3"]}, "daily row"),
    ("a second table", {"tail": "2026, 1, 2, 3, 0.3"}, "after the daily table"),
    ("a missing mark", {"rf": "-99.99"}, "marked missing"),
    ("the other missing mark", {"rf": "-999"}, "marked missing"),
    ("not a number", {"rf": "nan"}, "finite"),
    ("days out of order", {"days": [SESS[1], SESS[0]] + SESS[2:]}, "out of order"),
])
def test_NEGATIVE_a_french_file_unlike_the_known_layout_is_refused(why, kw, match):
    raw, sha = french(**kw)
    with pytest.raises(ValueError, match=match):
        B.parse_french_daily_rf(raw, sha, SESS)


def test_NEGATIVE_the_french_file_must_be_the_pinned_one():
    raw, sha = french()
    with pytest.raises(ValueError, match="is not the pinned"):
        B.parse_french_daily_rf(raw + b" ", sha, SESS)
    for none in (None, "", "abc"):
        with pytest.raises(ValueError, match="sha256"):
            B.parse_french_daily_rf(raw, none, SESS)
    for bad in ([], SESS[::-1], SESS + SESS[-1:]):
        with pytest.raises(ValueError, match="session list"):
            B.parse_french_daily_rf(raw, sha, bad)


def test_NEGATIVE_the_two_cash_series_never_mix():
    raw, sha = french()
    rf, bill = B.parse_french_daily_rf(raw, sha, SESS), read("2026-01-02", "2026-01-30")
    w = (D("2026-01-02"), D("2026-01-30"))
    for call in (accrue, bill_return):
        with pytest.raises(TypeError, match="refused"):
            call(rf, *w)
    with pytest.raises(TypeError, match="refused"):
        B.compound_french(bill, *w)
    study = B.compound_french(rf, *w)
    win = M.Window(w[0], w[1], D("2026-03-02"))
    sm = M.SeriesMomentum("X", win, M.PriceReturn(*w, 0.5), M.TotalReturn(*w, None), {}, 253)
    with pytest.raises(TypeError, match="refused"):
        M.absolute_check(sm, study)
    assert M.absolute_check(sm, bill_return(bill, *w)).state == M.PASS          # the control


# ═════════════════════════════════════════════ the bounded read ══════════════════════════════════════════════════
def test_the_dry_run_prints_the_bounded_read_and_the_french_file_and_calls_nothing(monkeypatch, capsys):
    def never(*a, **k):
        raise AssertionError("a call or a key read in a dry run")
    monkeypatch.setattr(AF, "_requests_get", never)
    monkeypatch.setattr(AF, "_fred_key", never)
    assert AF.main(["--as-of", "2026-12-24", "--jobs", "bill"]) == 0
    out = capsys.readouterr().out
    assert "observation_start=2025-12-23 observation_end=2026-11-23 · for the 12-1 window 2025-12-23..2026-11-24" in out
    assert "rows expected: 240 = 230 rates + 10 closed days" in out
    assert "2026-11-23 is out no earlier than 2026-11-24 16:15:00 ET" in out
    assert AF.main(["--as-of", "2026-12-24", "--jobs", "bill", "--bill-window", "12m"]) == 0
    out = capsys.readouterr().out
    assert "series_id=DGS1MO observation_start=2025-12-23 observation_end=2026-12-23" in out
    assert "rows expected: 262 = 251 rates + 11 closed days" in out
    assert "2026-12-23 is out no earlier than 2026-12-28 16:15:00 ET" in out
    assert "total one-off calls: 1" in out and AF.FRENCH_ZIP in out and AF.FRENCH_PAGE in out
    assert AF.main(["--approved", "--jobs", "french_rf"]) == 2                    # there is no code to read it


def test_the_12_1_read_covers_the_dates_the_momentum_module_asks_for():
    """The Antonacci board's own window (`momentum.window`), from the same sessions."""
    days = AF.sessions_back(AF.window_sessions(), D("2026-12-24"))
    mw = M.window_of(days)
    w = AF.bill_window(D("2026-12-24"))
    assert (w["window_start"], w["window_end"]) == (mw.start, mw.end)


@pytest.mark.parametrize("kind", AF.BILL_WINDOWS)
def test_the_bounded_read_is_enough_for_its_own_window(kind):
    w = AF.bill_window(D("2026-12-24"), kind=kind)
    s = read(w["start"].isoformat(), w["end"].isoformat(), at=w["usable_from"])
    assert len(s.observations) == w["rates"] and len(s.no_rate_days) == w["closed"]
    assert accrue(s, w["window_start"], w["window_end"]).value is not None
    # a window that starts on a bond holiday reads back to the last rate before it
    b = next(x for x in (AF.bill_window(d) for d in span("2026-11-02", "2026-11-30"))
             if x["window_start"] == D("2025-11-11"))
    assert b["start"] == D("2025-11-10")
    # NEGATIVE: a year nobody checked has no promised row count
    with pytest.raises(ValueError):
        AF.bill_window(D("2026-12-24"), kind="6m")
    far = AF.bill_window(D("2029-06-01"))
    assert far["rates"] is None and far["usable_from"] is None


def test_the_fetch_sends_both_dates(monkeypatch):
    monkeypatch.setattr(AF, "_fred_key", lambda: "synthkey")
    seen = {}

    class R:
        status_code = 200

        def json(self):
            return {"observations": []}
    AF.fetch_bill("DGS1MO", http=lambda url, params=None, timeout=None: seen.update(params) or R(),
                  start="2025-12-23", end="2026-12-23")
    assert (seen["observation_start"], seen["observation_end"]) == ("2025-12-23", "2026-12-23")


@pytest.mark.parametrize("kind,end", [(None, "2026-11-23"), ("12m", "2026-12-23")])
def test_NEGATIVE_an_approved_run_never_asks_for_the_whole_series(monkeypatch, tmp_path, capsys, kind, end):
    """The real path, `main --approved` with a fake FRED: one call, with the two dates the printed plan shows."""
    monkeypatch.setattr(AF, "_fred_key", lambda: "synthkey")
    calls = []

    class R:
        status_code = 200

        def json(self):
            return {"observations": []}
    argv = ["--approved", "--as-of", "2026-12-24", "--jobs", "bill", "--out", str(tmp_path)]
    assert AF.main(argv + (["--bill-window", kind] if kind else []),
                   fred_http=lambda url, params=None, timeout=None: calls.append(dict(params)) or R()) == 0
    assert [(c["series_id"], c.get("observation_start"), c.get("observation_end")) for c in calls] \
        == [("DGS1MO", "2025-12-23", end)]
    assert f"observation_start=2025-12-23 observation_end={end}" in capsys.readouterr().out


def test_the_two_bill_reads_of_one_folder_both_exist_and_a_rerun_of_either_spends_nothing(monkeypatch, tmp_path,
                                                                                         capsys):
    """Both used to be `bill_DGS1MO.json`, so the second read was skipped as "already there"."""
    monkeypatch.setattr(AF, "_fred_key", lambda: "synthkey")
    calls = []

    class R:
        status_code = 200

        def __init__(self, end):
            self.end = end

        def json(self):
            return {"observations": [{"date": self.end, "value": "3.65"}]}

    def fred(url, params=None, timeout=None):
        calls.append(params["observation_end"])
        return R(params["observation_end"])
    argv = ["--approved", "--as-of", "2026-12-24", "--jobs", "bill", "--out", str(tmp_path)]
    for kind in ("12-1", "12m", "12-1", "12m"):
        assert AF.main(argv + ["--bill-window", kind], fred_http=fred) == 0
    assert calls == ["2026-11-23", "2026-12-23"]
    got = {p.name: json.loads(p.read_text())["observations"][0][0] for p in tmp_path.iterdir()}
    assert got == {"bill_DGS1MO_12-1.json": "2026-11-23", "bill_DGS1MO_12m.json": "2026-12-23"}
    out = capsys.readouterr().out
    assert "<out>/bill_DGS1MO_12-1.json" in out and "<out>/bill_DGS1MO_12m.json" in out     # the plan names the file


# ═════════════════════════════════════════════ a window that can never pass ══════════════════════════════════════
NEVER = "this window never passes"
DOC = BACKEND.parent / "docs" / "antonacci" / "data_sources.md"


def _plan_text(capsys, as_of, kind):
    assert AF.main(["--as-of", as_of, "--jobs", "bill", "--bill-window", kind]) == 0
    return capsys.readouterr().out


def test_NEGATIVE_the_plan_says_the_12_month_window_of_dec_24_never_passes(capsys):
    out = _plan_text(capsys, "2026-12-24", "12m")
    assert "2026-12-23 is out no earlier than 2026-12-28 16:15:00 ET; the 2026-12-28 session has closed by then" in out
    assert NEVER in out and "a read before that blocks the window" not in out          # that would promise a later read
    for as_of, kind in (("2026-12-24", "12-1"), ("2026-12-28", "12m"), ("2026-11-27", "12m")):         # the controls
        out = _plan_text(capsys, as_of, kind)
        assert NEVER not in out and "a read before that blocks the window" in out


def test_only_the_sessions_with_no_release_of_their_own_are_overtaken():
    got = {(k, d.isoformat()) for k in AF.BILL_WINDOWS for d in AF.sessions_back(500, D("2027-12-31"))
           if d >= D("2026-01-06") and AF.bill_window(d, kind=k)["overtaken_by"]}
    assert got == {("12m", x) for x in ("2026-10-12", "2026-11-11", "2026-12-24", "2027-10-11", "2027-11-11")}
    # NEGATIVE: a release day nobody has pinned is not known, never "it can pass" and never "it cannot"
    w = AF.bill_window(D("2027-12-31"), kind="12m")
    assert w["usable_from"] is None and w["overtaken_by"] is None


def _passes(w, kind, start, stop):
    """Every quarter hour (and 30 s after it) in [start, stop): does a read of `w`'s dates, made that moment, pass the
    window of the session in force then?"""
    t, out = start, []
    while t < stop:
        for at in (t, t + timedelta(seconds=30)):
            d = SB.last_session(at)
            days = AF.sessions_back(AF.window_sessions(), d)
            a, b = (days[0], d) if kind == "12m" else (M.window_of(days).start, M.window_of(days).end)
            s = read(w["start"].isoformat(), min(w["end"], at.date()).isoformat(), at=at)      # no row from the future
            if B.accrue(s, a, b, at).value is not None:
                out.append(at)
        t += timedelta(minutes=15)
    return out


def _doc_reads():
    """{column: the cells of the "Proposed reads" table} of data_sources.md section 7."""
    text = DOC.read_text(encoding="utf-8").split("### Proposed reads", 1)[1]
    rows = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in text.splitlines() if ln.startswith("| ")]
    return {kind: {r[0]: r[i] for r in rows if len(r) == 4} for i, kind in ((1, "12-1"), (2, "12m"))}


@pytest.mark.parametrize("kind,first,last", [
    ("12-1", "2026-12-24T13:00:30-05:00", "2026-12-28T16:00:00-05:00"),
    ("12m", "2026-12-28T16:15:00-05:00", "2026-12-29T16:00:00-05:00")])
def test_each_read_proposed_in_the_doc_is_the_scripts_and_can_pass(kind, first, last):
    c = _doc_reads()[kind]
    w = AF.bill_window(D(c["For the session"].strip("*")[:10]), kind=kind)
    assert c["Start / end"] == f"{w['start']} / {w['end']}" and w["overtaken_by"] is None
    assert c["Rows expected"] == f"{w['rates'] + w['closed']} = {w['rates']} rates + {w['closed']} `\".\"`"
    ok = _passes(w, kind, datetime(2026, 12, 24, 13, 0, tzinfo=B.ET), datetime(2026, 12, 31, 0, 0, tzinfo=B.ET))
    assert (ok[0], ok[-1]) == (datetime.fromisoformat(first), datetime.fromisoformat(last))
    assert c["Good until the close of"] == ok[-1].date().isoformat()
    if kind == "12m":
        assert c["Not before"] == ok[0].strftime("%Y-%m-%d %H:%M ET")


def test_NEGATIVE_the_12_month_read_ending_dec_23_never_passes_at_any_time():
    w = AF.bill_window(D("2026-12-24"), kind="12m")
    assert (w["start"], w["end"]) == (D("2025-12-23"), D("2026-12-23"))
    assert _passes(w, "12m", datetime(2026, 12, 24, 13, 0, tzinfo=B.ET), datetime(2027, 1, 5, tzinfo=B.ET)) == []


@pytest.mark.parametrize("day,clock,session,ok", [
    ("2026-11-27", (13, 0, 0), "2026-11-25", True),          # a half day: the session before is still in force
    ("2026-11-27", (13, 0, 30), "2026-11-27", False),
    ("2026-11-27", (16, 14, 59), "2026-11-27", False),
    ("2026-11-27", (16, 15, 0), "2026-11-27", True),
    ("2026-12-22", (16, 0, 0), "2026-12-21", True),          # an ordinary day
    ("2026-12-22", (16, 0, 30), "2026-12-22", False),
    ("2026-12-22", (16, 15, 0), "2026-12-22", True),
])
def test_NEGATIVE_the_12_month_block_starts_at_the_session_close_also_on_a_half_day(day, clock, session, ok):
    d = D(day)
    at = datetime(d.year, d.month, d.day, *clock, tzinfo=B.ET)
    s = SB.last_session(at)
    assert s == D(session)
    w = AF.bill_window(s, kind="12m")
    a = B.accrue(read(w["start"].isoformat(), w["end"].isoformat(), at=at), w["window_start"], s, at)
    assert (a.value is not None) if ok else blocked(a, B.R_NOT_OUT, w["last_rate_day"].isoformat())


def test_NEGATIVE_the_doc_does_not_claim_more_than_the_code():
    text = " ".join(DOC.read_text(encoding="utf-8").split())
    assert "16:00:30, or 13:00:30 on a half day" in text and "byte for byte" not in text
    from tests import test_top_watch_badge_2026_12_26 as BADGE
    x = BADGE.row(bill_check=None, holdings=None)                                  # no bill loaded, no list on hand
    for key in ("bill_ok", "bill_text", "holdings_ok", "holdings_text"):
        assert key in x and f"`{key}`" in text
    assert x["tag"] == BADGE.EXACT and f'"{x["tag"]}"' in text
