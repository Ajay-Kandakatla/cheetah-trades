"""Pounce C2 — session clock (spec_CDE rev 4 §C2, §1 calendar facts, HIS-A5). The actual close, never a fixed 15:55;
half days at 12:55; Luk never flattens; calendar_unknown outside the covered years; parity with the GG lane's own
flatten / cutoff (tests may import trading.gajjala_entry; Pounce may not). Negatives included."""
from __future__ import annotations

import ast
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import pytest

from catalysts.medical import reaction as RX
from chart_maps.gajjala import constants as GC
from chart_maps.stockfessor import rules as SFR
from daytrading.data import ET_RTH_CLOSE, ET_RTH_OPEN
from market_hours import reminder as MR
from supply_demand.timeframes import HALF_DAYS
from trading.pounce import params as P
from trading.pounce import session as S
from trading.pounce.types import STRATEGY_KEYS

SESSION_SRC = Path(S.__file__).read_text()
FULL = date(2026, 12, 22)
HALF_2026 = (date(2026, 11, 27), date(2026, 12, 24))
LUK_KEYS = ("LUK_LONG", "LUK_SHORT", "LUK_INVERSE_ETF")
UNCOVERED = date(2028, 1, 3)


def _hm(dt: datetime) -> time:
    return dt.timetz().replace(tzinfo=None)


def _is_et(dt: datetime) -> bool:
    return dt.tzinfo is not None and dt.utcoffset() is not None and str(dt.tzinfo) == "America/New_York"


# ═════════════════════════════════════════════ GG flatten (HIS-A5)
def test_gg_flatten_1555_and_1255():
    f = S.flatten_t(FULL, "GG_LONG")
    assert _is_et(f) and f.date() == FULL and _hm(f) == time(15, 55)
    for d in HALF_2026:
        h = S.flatten_t(d, "GG_LONG")
        assert _is_et(h) and h.date() == d and _hm(h) == time(12, 55)


def test_gg_flatten_is_close_minus_param_by_name():
    for d in (FULL,) + HALF_2026:
        assert S.close_t(d) - S.flatten_t(d, "GG_LONG") == timedelta(minutes=P.POUNCE_GG_FLATTEN_BEFORE_CLOSE_MIN)


def test_close_t_actual_close():
    assert _hm(S.close_t(FULL)) == ET_RTH_CLOSE == time(16, 0)
    for d in HALF_2026:
        assert _hm(S.close_t(d)) == RX._HALF_DAY_CLOSE == time(13, 0)
    assert _is_et(S.close_t(FULL))


def test_close_t_utc_offsets_across_dst():
    assert S.close_t(date(2026, 7, 2)).utcoffset() == timedelta(hours=-4)
    assert S.close_t(FULL).utcoffset() == timedelta(hours=-5)
    assert S.close_t(date(2026, 7, 2)).astimezone(timezone.utc).time() == time(20, 0)


def test_no_fixed_1555_or_1600_literal_in_session():
    tree = ast.parse(SESSION_SRC)
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) == "time":
            assert not n.args, "a literal clock time in session.py: %s" % ast.dump(n)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            assert n.value in (4,), "numeric literal %r in session.py" % (n.value,)


# ═════════════════════════════════════════════ calendar facts (§1)
def test_2026_07_02_full_day():
    d = date(2026, 7, 2)
    assert _hm(S.close_t(d)) == time(16, 0)
    assert _hm(S.flatten_t(d, "GG_LONG")) == time(15, 55)


def test_2026_07_03_not_a_market_day():
    with pytest.raises(S.NotMarketDay):
        S.close_t(date(2026, 7, 3))
    with pytest.raises(S.NotMarketDay):
        S.flatten_t(date(2026, 7, 3), "GG_LONG")


def test_good_friday_2026_04_03_not_a_market_day():
    with pytest.raises(S.NotMarketDay):
        S.close_t(date(2026, 4, 3))
    with pytest.raises(S.NotMarketDay):
        S.gg_entry_window(date(2026, 4, 3))


@pytest.mark.parametrize("d", [date(2026, 12, 26), date(2026, 12, 27), date(2026, 12, 25), date(2027, 12, 24)])
def test_NEGATIVE_closed_days_have_no_session_clock(d):
    for fn in (S.close_t, S.sf_cutoff_t, S.luk_decide_t, S.gg_entry_window, S.sf_entry_window):
        with pytest.raises(S.NotMarketDay):
            fn(d)
    with pytest.raises(S.NotMarketDay):
        S.flatten_t(d, "SF_LONG")


def test_calendar_unknown_2028():
    assert S.covered(UNCOVERED) is False
    for fn in (S.close_t, S.sf_cutoff_t, S.luk_decide_t, S.gg_entry_window, S.sf_entry_window):
        with pytest.raises(S.CalendarUnknown):
            fn(UNCOVERED)
    for k in ("GG_LONG", "SF_LONG"):
        with pytest.raises(S.CalendarUnknown):
            S.flatten_t(UNCOVERED, k)
    assert S.CalendarUnknown.kind == S.CALENDAR_UNKNOWN == "calendar_unknown"
    assert issubclass(S.CalendarUnknown, S.SessionUnavailable) and issubclass(S.NotMarketDay, S.SessionUnavailable)


def test_safe_flatten_2028_is_1255_never_1555():
    f = S.safe_flatten_t(UNCOVERED)
    assert _is_et(f) and f.date() == UNCOVERED and _hm(f) == time(12, 55)
    assert _hm(f) != time(15, 55)
    assert f == datetime.combine(UNCOVERED, RX._HALF_DAY_CLOSE, tzinfo=RX.ET) - timedelta(
        minutes=P.POUNCE_GG_FLATTEN_BEFORE_CLOSE_MIN)


def test_NEGATIVE_safe_flatten_refuses_a_covered_day():
    with pytest.raises(ValueError):
        S.safe_flatten_t(FULL)


def test_covered_years_read_from_reminder_not_retyped():
    assert S.COVERED_YEARS == frozenset(int(s[:4]) for s in MR.ALL_HOLIDAYS) == frozenset({2025, 2026, 2027})
    assert S.covered(date(2025, 1, 2)) and S.covered(date(2027, 12, 31))
    assert not S.covered(date(2024, 12, 31)) and not S.covered(date(2028, 1, 1))
    assert "2025" not in SESSION_SRC and "2027" not in SESSION_SRC and "2028" not in SESSION_SRC


@pytest.mark.xfail(strict=True, reason="HALF_DAYS lists 2027-12-23; NYSE does not — HC-C1")
def test_half_days_match_nyse_2027_12_23():
    assert _hm(S.close_t(date(2027, 12, 23))) == time(16, 0)


def test_2027_12_23_defect_pinned_as_is():
    # the shared table's pre-existing defect, read as the house reads it today (HC-C1, not fixed here)
    assert "2027-12-23" in HALF_DAYS
    assert _hm(S.flatten_t(date(2027, 12, 23), "GG_LONG")) == time(12, 55)


# ═════════════════════════════════════════════ SF
def test_sf_cutoff_1030_half_day():
    for d in HALF_2026:
        c = S.sf_cutoff_t(d)
        assert _is_et(c) and c.date() == d and _hm(c) == time(10, 30)
        assert S.flatten_t(d, "SF_LONG") == c
    assert _hm(S.sf_cutoff_t(FULL)) == time(10, 30) == time.fromisoformat(SFR.SF_REST_EXIT_ET)


def test_sf_flatten_is_min_of_cutoff_and_gg_flatten():
    for d in (FULL,) + HALF_2026:
        assert S.flatten_t(d, "SF_LONG") == min(S.sf_cutoff_t(d), S.flatten_t(d, "GG_LONG"))


def test_sf_entry_window_0930_1030_his_0700_never_applied():
    a, b = S.sf_entry_window(FULL)
    assert (_hm(a), _hm(b)) == (time(9, 30), time(10, 30))
    assert _hm(a) == SFR.SF_WINDOW_FROM_ET == ET_RTH_OPEN
    assert _hm(a) != time.fromisoformat(SFR.SF_HIS_WINDOW_FROM_ET)
    assert S.sf_entry_window(HALF_2026[0])[1].time() == time(10, 30)


# ═════════════════════════════════════════════ Luk (swing)
@pytest.mark.parametrize("k", LUK_KEYS)
def test_luk_never_flattens_any_day(k):
    days = [FULL, date(2026, 7, 2), date(2026, 7, 3), date(2026, 12, 26), UNCOVERED] + list(HALF_2026)
    for d in days:
        assert S.flatten_t(d, k) is None


def test_luk_decide_t_actual_close_minus_5():
    assert _hm(S.luk_decide_t(FULL)) == time(15, 55)
    assert _hm(S.luk_decide_t(date(2026, 11, 27))) == time(12, 55)
    assert S.close_t(FULL) - S.luk_decide_t(FULL) == timedelta(minutes=P.POUNCE_GG_FLATTEN_BEFORE_CLOSE_MIN)


# ═════════════════════════════════════════════ GG entry window
def test_gg_entry_window_0945_to_close_minus_30():
    a, b = S.gg_entry_window(FULL)
    assert (_hm(a), _hm(b)) == (time(9, 45), time(15, 30))
    assert _hm(a) == GC.LEDGER_FILL_FROM_ET == P.POUNCE_GG_WINDOW_OPEN_ET
    a, b = S.gg_entry_window(date(2026, 12, 24))
    assert (_hm(a), _hm(b)) == (time(9, 45), time(12, 30))
    assert _is_et(a) and _is_et(b) and a < b


# ═════════════════════════════════════════════ next RTH open (the gap model's clock)
def test_next_rth_open_weekend_holiday_half_day():
    assert S.next_rth_open(date(2026, 12, 18)) == datetime(2026, 12, 21, 9, 30, tzinfo=RX.ET)    # Fri → Mon
    assert S.next_rth_open(date(2026, 12, 19)) == datetime(2026, 12, 21, 9, 30, tzinfo=RX.ET)    # Sat → Mon
    assert S.next_rth_open(date(2026, 12, 24)) == datetime(2026, 12, 28, 9, 30, tzinfo=RX.ET)    # Christmas + weekend
    assert S.next_rth_open(date(2026, 7, 2)) == datetime(2026, 7, 6, 9, 30, tzinfo=RX.ET)        # Jul 3 observed
    assert S.next_rth_open(date(2026, 4, 2)) == datetime(2026, 4, 6, 9, 30, tzinfo=RX.ET)        # Good Friday
    assert _hm(S.next_rth_open(FULL)) == ET_RTH_OPEN


def test_NEGATIVE_next_rth_open_into_uncovered_year_is_unknown():
    with pytest.raises(S.CalendarUnknown):
        S.next_rth_open(date(2027, 12, 31))
    with pytest.raises(S.CalendarUnknown):
        S.next_rth_open(UNCOVERED)


# ═════════════════════════════════════════════ input guards (negatives)
@pytest.mark.parametrize("bad", [datetime(2026, 12, 24, 10, 0), datetime(2026, 12, 24, 10, 0, tzinfo=RX.ET),
                                 "2026-12-24", None, 20261224])
def test_NEGATIVE_non_date_refused(bad):
    for fn in (S.covered, S.close_t, S.sf_cutoff_t, S.luk_decide_t, S.gg_entry_window, S.sf_entry_window,
               S.next_rth_open, S.safe_flatten_t):
        with pytest.raises(TypeError):
            fn(bad)
    for k in STRATEGY_KEYS:
        with pytest.raises(TypeError):
            S.flatten_t(bad, k)


def test_NEGATIVE_datetime_on_half_day_never_read_as_full_day():
    # rth_close_time(datetime) would miss HALF_DAYS (full ISO string); session refuses the datetime outright
    assert RX.rth_close_time(datetime(2026, 12, 24, 10, 0)) == time(16, 0)
    with pytest.raises(TypeError):
        S.flatten_t(datetime(2026, 12, 24, 10, 0), "GG_LONG")


@pytest.mark.parametrize("bad", ["gg", "GG", "gajjala", "LUK", "", None, "SF_SHORT"])
def test_NEGATIVE_unknown_strategy_refused(bad):
    with pytest.raises(ValueError):
        S.flatten_t(FULL, bad)


def test_every_strategy_key_has_a_clock():
    assert set(S.CLOCK_OF) == set(STRATEGY_KEYS)


# ═════════════════════════════════════════════ parity with the GG lane (tests may import it; Pounce may not)
def test_parity_with_gajjala_lane_flatten():
    import trading.gajjala_entry as GL
    days = sorted({date.fromisoformat(s) for s in HALF_DAYS} | {FULL})
    for d in days:
        assert _hm(S.flatten_t(d, "GG_LONG")) == GL.flatten_et(d), d
        assert _hm(S.gg_entry_window(d)[1]) == GL.cutoff_et(d), d
        assert _hm(S.luk_decide_t(d)) == GL.flatten_et(d), d


def test_session_imports_no_lane_and_reads_no_wall_clock():
    tree = ast.parse(SESSION_SRC)
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom):
            mods.add(n.module or "")
        elif isinstance(n, ast.Import):
            mods.update(a.name for a in n.names)
        if isinstance(n, ast.Attribute):
            assert n.attr not in ("now", "today", "utcnow"), "wall clock read in session.py"
    assert not any(m.startswith("trading.") and m not in ("trading.pounce", "trading.pounce.types")
                   for m in mods), mods
