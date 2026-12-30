"""Breakout breadth — event dates, exact candles, pending vs stale (2026-12-26).

Synthetic frames and rows only. Calendar facts used: 12-19 / 12-20 are a weekend, 12-24 is a half day (13:00 ET close),
12-25 is a holiday, 12-28 is the fifth session after 12-18.
"""
import copy
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from sepa import breakout_breadth as BB

ET = ZoneInfo("America/New_York")


def _et(month, day, hh=12, mm=0, year=2026):
    return datetime(year, month, day, hh, mm, tzinfo=ET)


def _ep(month, day, hh, mm=1):
    return int(_et(month, day, hh, mm).timestamp())


def _frame(rows, stamp="02:00"):
    return pd.DataFrame({"close": [c for _d, c in rows]},
                        index=pd.to_datetime([f"2026-{d} {stamp}" for d, _c in rows]))


# Dot's case: 12-17 95, 12-18 110 (the breakout), 12-24 114.
HIS = [("12-16", 94.0), ("12-17", 95.0), ("12-18", 110.0), ("12-21", 111.0), ("12-22", 112.0), ("12-23", 113.0),
       ("12-24", 114.0)]
FULL = HIS + [("12-28", 121.0)]
DONE = _et(12, 28, 17)


# ── the bug as reported ──────────────────────────────────────────────────────
def test_his_case_is_pending_not_plus_20_percent():
    g = BB.grade_breakout(_frame(HIS), "2026-12-18", 100.0, now=_et(12, 26))
    assert g == {"status": "pending", "reason": "window_not_finished", "window_ends": "2026-12-28"}


@pytest.mark.parametrize("stamp", ["00:00", "02:00", "04:00", "05:00"])
def test_grades_from_the_breakout_days_own_close(stamp):
    g = BB.grade_breakout(_frame(FULL, stamp), "2026-12-18", 100.0, now=DONE)
    assert g == {"status": "graded", "outcome": "followed_through", "fwd_pct": 10.0}     # 121/110, not x/95


# ── exact candle, no bar before it ───────────────────────────────────────────
def test_missing_breakout_candle_is_stale_never_the_bar_before():
    rows = [r for r in FULL if r[0] != "12-18"]
    g = BB.grade_breakout(_frame(rows), "2026-12-18", 90.0, now=DONE)
    assert g == {"status": "stale", "reason": "missing_bars", "missing": ["2026-12-18"]}


def test_missing_middle_bar_is_stale_even_with_later_bars():
    rows = [r for r in FULL if r[0] != "12-22"] + [("12-29", 122.0), ("12-30", 123.0)]
    g = BB.grade_breakout(_frame(rows), "2026-12-18", 100.0, now=_et(12, 31))
    assert g["status"] == "stale" and g["missing"] == ["2026-12-22"] and "outcome" not in g


def test_window_over_but_last_bar_absent_is_stale_not_pending():
    g = BB.grade_breakout(_frame(HIS), "2026-12-18", 100.0, now=DONE)
    assert g == {"status": "stale", "reason": "missing_bars", "missing": ["2026-12-28"]}


@pytest.mark.parametrize("bad", [float("nan"), 0.0, float("inf")])
def test_unusable_close_in_the_window_is_stale(bad):
    rows = [(d, bad if d == "12-22" else c) for d, c in FULL]
    assert BB.grade_breakout(_frame(rows), "2026-12-18", 100.0, now=DONE)["status"] == "stale"


@pytest.mark.parametrize("day", ["2026-12-19", "2026-12-20", "2026-12-25", "2026-13-01", "", None])
def test_a_day_with_no_session_is_never_graded(day):
    assert BB.grade_breakout(_frame(FULL), day, 100.0, now=DONE) == {"status": "stale", "reason": "not_a_session"}


# ── finished bars only ───────────────────────────────────────────────────────
def test_the_fifth_session_must_have_closed():
    f = _frame(FULL)                                         # 12-28's bar is there but still trading
    assert BB.grade_breakout(f, "2026-12-18", 100.0, now=_et(12, 28, 15, 59))["status"] == "pending"
    assert BB.grade_breakout(f, "2026-12-18", 100.0, now=_et(12, 28, 16, 0))["status"] == "graded"


def test_half_day_closes_at_13():
    # 12-17's fifth session is 12-24, a half day
    f = _frame(HIS)
    assert BB.grade_breakout(f, "2026-12-17", 90.0, now=_et(12, 24, 12, 59))["status"] == "pending"
    assert BB.grade_breakout(f, "2026-12-17", 90.0, now=_et(12, 24, 13, 0))["status"] == "graded"


def test_a_bar_saved_mid_session_is_not_the_days_bar():
    f = _frame(FULL)
    g = BB.grade_breakout(f, "2026-12-18", 100.0, now=DONE, written_at=_et(12, 28, 14).timestamp())
    assert g == {"status": "stale", "reason": "missing_bars", "missing": ["2026-12-28"]}
    assert BB.grade_breakout(f, "2026-12-18", 100.0, now=DONE,
                             written_at=_et(12, 28, 16, 31).timestamp())["status"] == "graded"


# ── frame dates ──────────────────────────────────────────────────────────────
def test_duplicate_and_unsorted_dates_refuse_the_frame():
    dup = pd.concat([_frame(FULL), _frame([("12-28", 121.0)], "05:00")])
    assert BB.grade_breakout(dup, "2026-12-18", 100.0, now=DONE)["reason"] == "duplicate_dates"
    assert BB.grade_breakout(_frame(FULL[::-1]), "2026-12-18", 100.0, now=DONE)["reason"] == "unsorted_dates"


def test_stamps_already_turned_into_et_are_refused():
    # 02:00 UTC read as 21:00 ET shows the day before; grading it would shift every bar by one session
    f = _frame(FULL)
    f.index = f.index.tz_localize("UTC").tz_convert("America/New_York")
    assert BB.grade_breakout(f, "2026-12-18", 100.0, now=DONE)["reason"] == "unreadable_dates"
    f.index = f.index.tz_localize(None)
    assert BB.grade_breakout(f, "2026-12-18", 100.0, now=DONE)["reason"] == "unreadable_dates"


def test_empty_and_dateless_frames():
    assert BB.grade_breakout(None, "2026-12-18", 100.0, now=DONE)["reason"] == "no_frame"
    f = pd.DataFrame({"close": [1.0]}, index=[pd.NaT])
    assert BB.grade_breakout(f, "2026-12-18", 100.0, now=DONE)["reason"] == "unreadable_dates"


def _ms(y, m, d, hh):
    return int(datetime(y, m, d, hh, tzinfo=timezone.utc).timestamp() * 1000)


def test_each_source_has_its_own_rule():
    assert BB.trade_date(_ms(2026, 12, 18, 2), "massive_symbol_day") == date(2026, 12, 18)     # 21:00 ET on 12-17
    assert BB.trade_date(_ms(2026, 12, 4, 5), "massive_symbol_day") == date(2026, 12, 4)
    assert BB.trade_date(_ms(2026, 7, 15, 4), "massive_symbol_day") == date(2026, 7, 15)
    assert BB.trade_date(_ms(2026, 12, 18, 21), "massive_grouped_day") == date(2026, 12, 18)   # 16:00 ET
    assert BB.trade_date(_ms(2026, 7, 15, 20), "massive_grouped_day") == date(2026, 7, 15)
    assert BB.trade_date(pd.Timestamp("2026-12-18 02:00"), "stored") == date(2026, 12, 18)
    assert BB.trade_date(pd.Timestamp("2026-12-18", tz="America/New_York"), "stored") == date(2026, 12, 18)
    with pytest.raises(KeyError):
        BB.trade_date(_ms(2026, 12, 18, 2), "some_new_feed")


def test_stored_rule_agrees_with_the_price_modules_own():
    from sepa import prices
    for stamp in ("00:00", "02:00", "04:00", "05:00"):
        f = _frame(FULL, stamp)
        assert [BB.trade_date(t, "stored") for t in f.index] == [t.date() for t in prices._day_index(f)]


# ── the calendar ─────────────────────────────────────────────────────────────
def test_last_closed_session():
    assert BB.last_closed_session(_et(12, 26)) == date(2026, 12, 24)
    assert BB.last_closed_session(_et(12, 24, 12, 59)) == date(2026, 12, 23)
    assert BB.last_closed_session(_et(12, 24, 13, 0)) == date(2026, 12, 24)
    assert BB.last_closed_session(_et(12, 28, 10)) == date(2026, 12, 24)


def test_a_year_the_holiday_table_does_not_cover_is_unknown():
    assert BB.last_closed_session(_et(1, 5, year=2031)) is None
    assert BB.window_sessions(date(2027, 12, 29)) is None
    f = pd.DataFrame({"close": [1.0]}, index=pd.to_datetime(["2027-12-29"]))
    assert BB.grade_breakout(f, "2027-12-29", None, now=_et(2, 1, year=2028)) == \
        {"status": "stale", "reason": "calendar_not_covered"}


# ── which session a flag belongs to ──────────────────────────────────────────
@pytest.mark.parametrize("at, session, closed", [
    ((12, 18, 11), date(2026, 12, 18), False),       # trading
    ((12, 18, 16), date(2026, 12, 18), True),
    ((12, 19, 11), date(2026, 12, 18), True),        # Saturday
    ((12, 20, 21), date(2026, 12, 18), True),        # Sunday
    ((12, 21, 9), date(2026, 12, 18), True),         # Monday 09:01, before the open
    ((12, 24, 12), date(2026, 12, 24), False),
    ((12, 24, 13), date(2026, 12, 24), True),        # half day
    ((12, 25, 12), date(2026, 12, 24), True),        # holiday
])
def test_flag_session(at, session, closed):
    assert BB.flag_session(_ep(*at)) == (session, closed)


def test_flag_session_open_minute_edges():
    assert BB.flag_session(_et(12, 21, 9, 29).timestamp())[0] == date(2026, 12, 18)
    assert BB.flag_session(_et(12, 21, 9, 30).timestamp()) == (date(2026, 12, 21), False)


@pytest.mark.parametrize("bad", [None, 0, True, float("nan"), "garbage", float("inf"), float("-inf"), 1e300, "Infinity"])
def test_flag_session_unreadable_stamp(bad):
    assert BB.flag_session(bad) == (None, False)


# ── building the rollups ─────────────────────────────────────────────────────
RUNS = [_ep(12, 17, 12), _ep(12, 17, 16, 31), _ep(12, 18, 9), _ep(12, 18, 12), _ep(12, 18, 16, 31), _ep(12, 19, 11),
        _ep(12, 20, 21), _ep(12, 21, 9), _ep(12, 21, 16, 31), _ep(12, 22, 16, 31), _ep(12, 23, 16, 31), _ep(12, 24, 16, 31)]


def _flag(sym, at, close, level=100.0):
    return {"symbol": sym, "generated_at": at, "last_close": close, "level": level}


def _build(flags, frames, *, runs=RUNS, now=None, days=60, failed=()):
    out = BB.build_rollups(flags, runs, lambda s: (frames.get(s), None, s in failed), days=days, now=now or _et(12, 26))
    return {d["date_et"]: d for d in out["docs"]}, out


def test_weekend_and_monday_morning_scans_are_the_friday_event_once():
    at = [_ep(12, 18, 16, 31), _ep(12, 19, 11), _ep(12, 20, 21), _ep(12, 21, 9)]
    docs, _ = _build([_flag("AAA", t, 110.0) for t in at], {"AAA": _frame(HIS)})
    assert list(docs) == ["2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24"]
    assert docs["2026-12-18"]["symbols"] == ["AAA"] and docs["2026-12-18"]["pending"] == 1
    assert sum(d["n_breakouts"] for d in docs.values()) == 1


def test_a_flag_seen_only_while_trading_is_not_an_event():
    # same close as the final bar on purpose: a matching price does not make an unfinished bar final
    docs, _ = _build([_flag("AAA", _ep(12, 18, 12), 110.0)], {"AAA": _frame(HIS)})
    assert docs["2026-12-18"]["n_breakouts"] == 0 and docs["2026-12-18"]["in_session_only"] == 1


def test_a_close_that_does_not_match_is_counted_apart():
    # stored history re-scaled by a later 2-for-1 split: 110 became 55
    halved = _frame([(d, c / 2) for d, c in HIS])
    docs, _ = _build([_flag("AAA", _ep(12, 18, 16, 31), 110.0)], {"AAA": halved})
    d = docs["2026-12-18"]
    assert d["n_breakouts"] == 0 and d["symbols"] == [] and d["unconfirmed"] == {"close_differs": 1, "not_new_high": 0, "no_bar": 0, "not_read": 0}


def test_a_name_with_no_bar_that_day_is_counted_apart():
    # an acquired name: the last bar is 12-17, the scans keep flagging it every day
    f = _frame([r for r in HIS if r[0] <= "12-17"])
    flags = [_flag("OLD", _ep(12, d, 16, 31), 95.0, level=90.0) for d in (17, 18, 21, 22)]
    docs, _ = _build(flags, {"OLD": f})
    assert [k for k, d in docs.items() if d["n_breakouts"]] == ["2026-12-17"]
    assert [k for k, d in docs.items() if d["unconfirmed"]["no_bar"]] == ["2026-12-18", "2026-12-21", "2026-12-22"]
    assert docs["2026-12-17"]["stale"] == 1                  # its next bars never came: not a failure, not a win


def test_missing_frame_is_not_an_event():
    docs, out = _build([_flag("GONE", _ep(12, 18, 16, 31), 110.0)], {})
    d = docs["2026-12-18"]
    assert d["n_breakouts"] == 0 and d["unconfirmed"] == {"close_differs": 0, "not_new_high": 0, "no_bar": 0, "not_read": 1}
    assert out["not_read"] == {"2026-12-18": ["GONE"]}


def test_a_refused_frame_is_not_read_never_no_bar():
    dup = pd.concat([_frame(HIS), _frame([("12-24", 114.0)], "05:00")])
    evening = _frame(HIS, "21:00")
    flags = [_flag(s, _ep(12, 18, 16, 31), 110.0) for s in ("DUP", "BACK", "EVE", "OK", "SHORT")]
    docs, out = _build(flags, {"DUP": dup, "BACK": _frame(HIS[::-1]), "EVE": evening, "OK": _frame(HIS),
                               "SHORT": _frame(HIS[:2])})
    d = docs["2026-12-18"]
    assert d["symbols"] == ["OK"] and d["unconfirmed"] == {"close_differs": 0, "not_new_high": 0, "no_bar": 1, "not_read": 3}
    assert out["not_read"] == {"2026-12-18": ["BACK", "DUP", "EVE"]}


@pytest.mark.parametrize("bad", ["n/a", "", {"x": 1}, [110.0]])
def test_a_close_that_is_not_a_number_is_not_read_never_a_crash(bad):
    f = _frame(HIS)
    f["close"] = f["close"].astype(object)
    f.iat[0, 0] = bad
    assert BB.session_closes(f, now=DONE) == ({}, "unreadable_closes")
    assert BB.grade_breakout(f, "2026-12-18", 100.0, now=DONE) == {"status": "stale", "reason": "unreadable_closes"}
    docs, out = _build([_flag(s, _ep(12, 18, 16, 31), 110.0) for s in ("BAD", "OK")], {"BAD": f, "OK": _frame(HIS)})
    assert docs["2026-12-18"]["symbols"] == ["OK"] and docs["2026-12-18"]["unconfirmed"]["not_read"] == 1
    assert out["not_read"] == {"2026-12-18": ["BAD"]}


def test_a_frame_with_no_close_column_is_unreadable():
    assert BB.session_closes(_frame(HIS).rename(columns={"close": "c"}), now=DONE) == ({}, "unreadable_closes")


def test_a_failed_refresh_on_an_older_frame_is_not_read():
    old, hole = _frame(HIS[:2]), _frame([r for r in HIS if r[0] != "12-18"])
    flags = [_flag(s, _ep(12, 18, 16, 31), 110.0) for s in ("OLD", "GONE", "HOLE", "OK")]
    frames = {"OLD": old, "GONE": old, "HOLE": hole, "OK": _frame(HIS)}
    docs, out = _build(flags, frames, failed={"OLD", "HOLE", "OK"})
    # GONE: same old frame, refresh did not raise. HOLE: later bars are there, so that day really has none.
    # OK: refresh failed, but the stored frame already holds the day.
    assert out["not_read"] == {"2026-12-18": ["OLD"]}
    d = docs["2026-12-18"]
    assert d["symbols"] == ["OK"] and d["unconfirmed"] == {"close_differs": 0, "not_new_high": 0, "no_bar": 2, "not_read": 1}


def test_a_failed_refresh_on_a_bar_saved_mid_session_is_not_read():
    for failed, want in (((), "no_bar"), (("AAA",), "not_read")):
        out = BB.build_rollups([_flag("AAA", _ep(12, 24, 16, 31), 114.0)], RUNS,
                               lambda s: (_frame(HIS), _et(12, 24, 11).timestamp(), s in failed), days=60, now=_et(12, 26))
        assert {k for k, v in out["docs"][-1]["unconfirmed"].items() if v} == {want}


def test_level_comes_from_the_latest_confirming_scan():
    # 12-22 closes at 104. Under the early level (100) it held; under the later one (105) it failed.
    rows = [(d, 104.0 if d == "12-22" else c) for d, c in FULL]
    early = _flag("AAA", _ep(12, 18, 16, 31), 110.0, level=100.0)
    late = _flag("AAA", _ep(12, 19, 11), 110.0, level=105.0)
    wrong_close = _flag("AAA", _ep(12, 20, 21), 111.5, level=1.0)      # latest of all, but it does not confirm
    docs, _ = _build([late, wrong_close, early], {"AAA": _frame(rows)}, now=DONE)
    assert docs["2026-12-18"]["graded"] == {"followed_through": 0, "failed": 1, "stalled": 0}
    assert docs["2026-12-18"]["failure_rate"] == 1.0


def test_a_session_with_no_scan_after_its_close_has_no_count():
    runs = [r for r in RUNS if BB.flag_session(r)[0] != date(2026, 12, 22)]
    docs, out = _build([_flag("AAA", _ep(12, 22, 12), 112.0)], {"AAA": _frame(HIS)}, runs=runs)
    assert "2026-12-22" not in docs and out["missing_sessions"] == ["2026-12-22"]


def test_half_pruned_first_session_is_not_rebuilt():
    # the 16:31 scan of 12-17 is gone, its 09:01 echo is still stored
    docs, _ = _build([_flag("AAA", _ep(12, 18, 9), 95.0, 90.0)], {"AAA": _frame(HIS)}, runs=RUNS[2:])
    assert list(docs)[0] == "2026-12-18"


def test_undated_flags_are_reported_and_days_limits_sessions():
    docs, out = _build([_flag("AAA", None, 110.0)], {"AAA": _frame(HIS)}, days=2)
    assert out["undated_flags"] == 1 and list(docs) == ["2026-12-23", "2026-12-24"]


def test_an_infinite_scan_stamp_is_undated_and_the_rest_still_counts():
    flags = [_flag("AAA", _ep(12, 18, 16, 31), 110.0), _flag("BBB", float("inf"), 110.0), _flag("CCC", float("nan"), 110.0)]
    docs, out = _build(flags, {s: _frame(HIS) for s in ("AAA", "BBB", "CCC")}, runs=RUNS + [float("inf"), float("nan")])
    assert out["undated_flags"] == 2 and docs["2026-12-18"]["symbols"] == ["AAA"]


def test_todays_session_is_not_built_before_its_close():
    docs, _ = _build([], {}, runs=RUNS + [_ep(12, 28, 9), _ep(12, 28, 12)], now=_et(12, 28, 12, 30))
    assert list(docs)[-1] == "2026-12-24"


# ── the reader ───────────────────────────────────────────────────────────────
def _doc(day, n, ft=0, fail=0, **kw):
    d = {"date_et": day, "shape": BB.SHAPE, "n_breakouts": n, "symbols": [],
         "graded": {"followed_through": ft, "failed": fail, "stalled": 0}, "pending": 0, "stale": 0,
         "in_session_only": 0, "unconfirmed": {"close_differs": 0, "no_bar": 0}, "failure_rate": None}
    d.update(kw)
    return d


OLD = {"_id": "2026-12-20", "date_et": "2026-12-20", "n_breakouts": 112, "pending": 112, "failure_rate": None,
       "graded": {"followed_through": 0, "failed": 0, "stalled": 0}}


def test_only_old_docs_reads_as_not_built():
    out = BB.summarize([OLD, dict(OLD, date_et="2026-12-21")], now=_et(12, 26))
    assert out["ok"] is False and out["ignored_old_rows"] == 2 and "scan date" in out["reason"]


def test_old_docs_never_mix_into_the_counts():
    new = [_doc("2026-12-22", 4), _doc("2026-12-23", 6), _doc("2026-12-24", 1)]
    out = BB.summarize(new + [OLD], now=_et(12, 26))
    assert out == {**BB.summarize(new, now=_et(12, 26)), "ignored_old_rows": 1}
    assert out["avg10"] == 5.0 and [r["date_et"] for r in out["series"]] == ["2026-12-22", "2026-12-23", "2026-12-24"]


def test_a_weekend_row_is_never_served_whatever_its_shape():
    out = BB.summarize([_doc("2026-12-18", 5), _doc("2026-12-19", 99)], now=_et(12, 19))
    assert out["today"] == {"date_et": "2026-12-18", "n_breakouts": 5} and out["ignored_old_rows"] == 1


def test_coverage_current_over_the_holiday_weekend():
    c = BB.summarize([_doc("2026-12-23", 3), _doc("2026-12-24", 1)], now=_et(12, 26))["coverage"]
    assert c["state"] == "current" and c["session"] == c["expected_session"] == "2026-12-24"
    assert c["missing_sessions"] == []


def test_coverage_says_stale_and_names_the_gap():
    c = BB.summarize([_doc("2026-12-22", 3), _doc("2026-12-24", 1)], now=_et(12, 28, 18))["coverage"]
    assert c["state"] == "stale" and c["expected_session"] == "2026-12-28"
    assert c["missing_sessions"] == ["2026-12-23", "2026-12-28"] and "2026-12-28" in c["words"]


def test_coverage_unknown_when_the_calendar_runs_out():
    assert BB.summarize([_doc("2026-12-24", 1)], now=_et(1, 5, year=2031))["coverage"]["state"] == "unknown"


def test_not_graded_is_reported_apart_and_volume_words_are_served():
    docs = [_doc("2026-12-23", 9, ft=2, fail=3, pending=1, stale=3, in_session_only=4,
                 unconfirmed={"close_differs": 2, "no_bar": 5}), _doc("2026-12-24", 1, pending=1)]
    out = BB.summarize(docs, now=_et(12, 26))
    assert out["not_graded"] == {"pending": 2, "stale": 3, "unconfirmed": 7, "in_session_only": 4}
    assert out["recent_graded"]["n"] == 5 and out["recent_graded"]["failure_rate"] == 0.6
    assert "whole day" in out["volume_note"] and "not regular-hours" in out["volume_note"]


def test_read_constants_unchanged():
    assert (BB.FT_WINDOW_BARS, BB.EXPANDING_MIN_RATIO, BB.FAILURE_RATE_HOSTILE, BB.FAILURE_RATE_HEALTHY) == \
        (5, 1.25, 0.5, 0.25)


# ── rebuild: what it writes ──────────────────────────────────────────────────
class _Coll:
    def __init__(self, docs):
        self.docs, self.writes = docs, []

    def find(self, _flt=None, fields=None):
        """Only the fields asked for, as Mongo does: a guard that reads a field it did not ask for fails here."""
        keep = {k for k, on in (fields or {}).items() if on and "." not in k} | {"_id"}
        flat = fields and not any("." in k for k in fields)
        return [{k: v for k, v in d.items() if not flat or k in keep} for d in copy.deepcopy(self.docs)]

    def distinct(self, key):
        return sorted({d[key] for d in self.docs})

    def update_one(self, flt, upd, upsert=False):
        self.writes.append((flt["_id"], upd["$set"]))


class _Snaps(_Coll):
    """Applies the one filter `_read_flags` uses."""
    def find(self, flt, *_a):
        assert flt == {"volume.days_since_breakout": 0}
        return [d for d in super().find() if d["volume"]["days_since_breakout"] == 0]


class _Db:
    """Every scan in RUNS stored one row that is not a breakout, as a real scan does."""
    def __init__(self, flags, old):
        self.candidate_snapshots = _Snaps([
            {"symbol": "QUIET", "generated_at": r, "last_close": 1.0, "volume": {"days_since_breakout": None}}
            for r in RUNS] + [
            {"symbol": f["symbol"], "generated_at": f["generated_at"], "last_close": f["last_close"],
             "volume": {"days_since_breakout": 0, "recent_high": f["level"]}} for f in flags])
        self.scan_runs = _Coll([{"generated_at": r} for r in RUNS])
        self.breakout_breadth = _Coll(old)


def test_rebuild_writes_sessions_only_and_leaves_old_weekend_docs(monkeypatch):
    # _Coll has no delete: a repair attempt would raise
    db = _Db([_flag("AAA", t, 110.0) for t in (_ep(12, 18, 16, 31), _ep(12, 19, 11), _ep(12, 21, 9))], [OLD])
    monkeypatch.setattr(BB, "_db", lambda: db)
    monkeypatch.setattr(BB, "_stored_frame", lambda s: (_frame(HIS), None, False))
    out = BB.rebuild(now=_et(12, 26))
    ids = [i for i, _ in db.breakout_breadth.writes]
    assert out["ok"] and ids == ["2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24"]
    assert all(d["shape"] == BB.SHAPE and d["date_et"] == i for i, d in db.breakout_breadth.writes)
    db.breakout_breadth.docs = [dict(d, _id=i) for i, d in db.breakout_breadth.writes] + [OLD]
    got = BB.summary(now=_et(12, 26))
    assert got["ok"] and got["ignored_old_rows"] == 1 and max(r["n"] for r in got["series"]) == 1


def test_rebuild_writes_nothing_when_the_read_fails(monkeypatch):
    db = _Db([], [])
    db.candidate_snapshots = None
    monkeypatch.setattr(BB, "_db", lambda: db)
    assert BB.rebuild(now=_et(12, 26))["ok"] is False and db.breakout_breadth.writes == []


def test_no_mongo(monkeypatch):
    monkeypatch.setattr(BB, "_db", lambda: None)
    assert BB.rebuild()["ok"] is False and BB.summary()["ok"] is False


# ── price frames that cannot be read ─────────────────────────────────────────
class _Store(_Coll):
    """Keeps what is written, so two rebuilds can follow each other."""
    def update_one(self, flt, upd, upsert=False):
        super().update_one(flt, upd, upsert)
        self.docs = [d for d in self.docs if d["_id"] != flt["_id"]] + [dict(copy.deepcopy(upd["$set"]), _id=flt["_id"])]


def _two_name_db(monkeypatch, old=()):
    # AAA and BBB break out on 12-17 (window over on 12-24); CCC on 12-18
    db = _Db([_flag("AAA", _ep(12, 17, 16, 31), 95.0, 90.0), _flag("BBB", _ep(12, 17, 16, 31), 95.0, 90.0),
              _flag("CCC", _ep(12, 18, 16, 31), 110.0)], [])
    db.breakout_breadth = _Store(list(old))
    monkeypatch.setattr(BB, "_db", lambda: db)
    return db


def _row(db, day):
    return next(d for d in db.breakout_breadth.docs if d["_id"] == day)


@pytest.mark.parametrize("unread", [{"AAA", "BBB"}, {"BBB"}])
def test_an_unread_frame_never_overwrites_a_stored_session(monkeypatch, unread):
    db = _two_name_db(monkeypatch)
    monkeypatch.setattr(BB, "_stored_frame", lambda s: (_frame(HIS), None, False))
    first = BB.rebuild(now=_et(12, 26))
    good = copy.deepcopy(_row(db, "2026-12-17"))
    assert good["n_breakouts"] == 2 and good["graded"]["followed_through"] == 2
    assert first["kept_sessions"] == [] and first["not_read"] == {}
    db.breakout_breadth.writes.clear()

    monkeypatch.setattr(BB, "_stored_frame", lambda s: (None, None, False) if s in unread else (_frame(HIS), None, False))
    out = BB.rebuild(now=_et(12, 26))
    assert _row(db, "2026-12-17") == good
    assert out["kept_sessions"] == ["2026-12-17"] and out["not_read"] == {"2026-12-17": sorted(unread)}
    assert out["graded"] == 0 and out["days"] == 5                       # the other sessions are still rebuilt
    assert "2026-12-18" in [i for i, _ in db.breakout_breadth.writes]

    monkeypatch.setattr(BB, "_stored_frame", lambda s: (_frame(HIS), None, False))
    assert BB.rebuild(now=_et(12, 26))["kept_sessions"] == [] and _row(db, "2026-12-17")["n_breakouts"] == 2


def test_an_unread_session_replaces_only_a_row_of_the_old_shape_and_reads_partial(monkeypatch):
    old = dict(OLD, _id="2026-12-24", date_et="2026-12-24", symbols=["DDD"])
    db = _two_name_db(monkeypatch, [old])
    db.candidate_snapshots = _Db([_flag("DDD", _ep(12, 24, 16, 31), 114.0)], []).candidate_snapshots
    monkeypatch.setattr(BB, "_stored_frame", lambda s: (None, None, False))
    assert BB.rebuild(now=_et(12, 26))["kept_sessions"] == []
    d = _row(db, "2026-12-24")
    assert d["shape"] == BB.SHAPE and d["unconfirmed"]["not_read"] == 1
    c = BB.summary(now=_et(12, 26))["coverage"]
    assert c["state"] == "partial" and "could not be read for 1 flagged name," in c["words"]
    assert BB.summary(now=_et(12, 28, 18))["coverage"]["state"] == "stale"


def test_rebuild_writes_nothing_when_the_stored_rows_cannot_be_read(monkeypatch):
    db = _two_name_db(monkeypatch)
    monkeypatch.setattr(BB, "_stored_frame", lambda s: (_frame(HIS), None, False))

    def boom(*_a):
        raise RuntimeError("mongo")
    db.breakout_breadth.find = boom
    assert BB.rebuild(now=_et(12, 26))["ok"] is False and db.breakout_breadth.writes == []


def _boom(*_a, **_k):
    raise RuntimeError("feed down")


def test_a_failed_refresh_still_reads_the_stored_frame(monkeypatch):
    from sepa import prices
    monkeypatch.setattr(prices, "load_prices", _boom)
    monkeypatch.setattr(prices, "cached_frame_meta", lambda s: {"frame": "STORED", "cached_at": 7.0})
    assert BB._stored_frame("AAA") == ("STORED", 7.0, True)
    monkeypatch.setattr(prices, "load_prices", lambda s: None)          # swallowed failure or a dead name: not told apart
    assert BB._stored_frame("AAA") == ("STORED", 7.0, False)


def test_no_stored_frame_is_nothing_not_an_error(monkeypatch):
    from sepa import prices
    monkeypatch.setattr(prices, "load_prices", _boom)
    monkeypatch.setattr(prices, "cached_frame_meta", lambda s: None)
    assert BB._stored_frame("AAA") == (None, None, True)
    monkeypatch.setattr(prices, "cached_frame_meta", _boom)
    assert BB._stored_frame("AAA") == (None, None, True)


def test_a_raised_refresh_on_an_old_frame_reads_partial_and_keeps_a_stored_row(monkeypatch):
    from sepa import prices
    db = _two_name_db(monkeypatch)
    db.candidate_snapshots = _Db([_flag("DDD", _ep(12, 24, 16, 31), 114.0)], []).candidate_snapshots
    held = {"frame": _frame(HIS[:-1]), "cached_at": _et(12, 23, 17).timestamp()}
    monkeypatch.setattr(prices, "load_prices", _boom)
    monkeypatch.setattr(prices, "cached_frame_meta", lambda s: held)
    BB.rebuild(now=_et(12, 26))
    assert BB.summary(now=_et(12, 26))["coverage"]["state"] == "partial"             # it said "current" before

    held.update(frame=_frame(HIS), cached_at=_et(12, 24, 17).timestamp())
    assert BB.rebuild(now=_et(12, 26))["kept_sessions"] == [] and _row(db, "2026-12-24")["n_breakouts"] == 1
    held.update(frame=_frame(HIS[:-1]), cached_at=_et(12, 23, 17).timestamp())
    assert BB.rebuild(now=_et(12, 26))["kept_sessions"] == ["2026-12-24"]
    assert _row(db, "2026-12-24")["n_breakouts"] == 1


# ── a fault never lowers a stored row ────────────────────────────────────────
WROTE = _et(12, 24, 17).timestamp()


def _good_frame(_s):
    return _frame(HIS), WROTE, False


def _stored_two(monkeypatch):
    """12-17 stored with AAA + BBB, both followed through; 12-18 stored with CCC, pending."""
    db = _two_name_db(monkeypatch)
    monkeypatch.setattr(BB, "_stored_frame", _good_frame)
    BB.rebuild(now=_et(12, 26))
    row = copy.deepcopy(_row(db, "2026-12-17"))
    assert row["symbols"] == row["graded_symbols"] == ["AAA", "BBB"] and row["graded"]["followed_through"] == 2
    assert _row(db, "2026-12-18")["symbols"] == ["CCC"] and _row(db, "2026-12-18")["graded_symbols"] == []
    return db, row


def _with(day, close):
    return _frame([(d, close if d == day else c) for d, c in HIS])


@pytest.mark.parametrize("fault, not_read", [
    ((_frame(HIS), 0.0, False), True),                                       # cached_at 0: "refetch me", not 1970
    ((_with("12-17", float("nan")), WROTE, False), True),
    ((_with("12-16", float("nan")), WROTE, False), True),                    # the bar before it proves nothing
    ((_with("12-22", float("nan")), WROTE, False), False),                   # counted, but its grade would go
    ((_frame([r for r in HIS if r[0] != "12-17"]), WROTE, False), False),    # a hole
    ((_frame([r for r in HIS if r[0] != "12-22"]), WROTE, False), False),
])
def test_a_fault_in_one_name_keeps_the_stored_row(monkeypatch, fault, not_read):
    db, good = _stored_two(monkeypatch)
    monkeypatch.setattr(BB, "_stored_frame", lambda s: fault if s == "BBB" else _good_frame(s))
    out = BB.rebuild(now=_et(12, 26))
    assert _row(db, "2026-12-17") == good and out["kept_sessions"] == ["2026-12-17"]
    assert out["not_read"] == ({"2026-12-17": ["BBB"]} if not_read else {})
    monkeypatch.setattr(BB, "_stored_frame", _good_frame)
    assert BB.rebuild(now=_et(12, 26))["kept_sessions"] == []


def test_a_lost_grade_is_not_hidden_by_a_new_one(monkeypatch):
    # AAA is graded, BBB loses its grade: the total can stand still while a grade is gone
    db, _ = _stored_two(monkeypatch)
    hole = (_frame([r for r in HIS if r[0] != "12-22"]), WROTE, False)
    monkeypatch.setattr(BB, "_stored_frame", lambda s: hole if s == "BBB" else _good_frame(s))
    db.candidate_snapshots.docs += _Db([_flag("NEW", _ep(12, 17, 16, 31), 95.0, 90.0)], []).candidate_snapshots.docs[-1:]
    out = BB.rebuild(now=_et(12, 26))
    assert out["kept_sessions"] == ["2026-12-17"] and _row(db, "2026-12-17")["graded_symbols"] == ["AAA", "BBB"]


def test_a_split_still_replaces_the_stored_row(monkeypatch):
    # his call, unchanged: the stored close differs and is a real number, so the name leaves
    db, _ = _stored_two(monkeypatch)
    halved = (_frame([(d, c / 2) for d, c in HIS]), WROTE, False)
    monkeypatch.setattr(BB, "_stored_frame", lambda s: halved if s == "BBB" else _good_frame(s))
    assert BB.rebuild(now=_et(12, 26))["kept_sessions"] == []
    d = _row(db, "2026-12-17")
    assert d["symbols"] == ["AAA"] and d["graded"]["followed_through"] == 1 and d["unconfirmed"]["close_differs"] == 1


def test_a_split_beside_a_fault_keeps_the_row(monkeypatch):
    db, good = _stored_two(monkeypatch)
    halved = (_frame([(d, c / 2) for d, c in HIS]), WROTE, False)
    monkeypatch.setattr(BB, "_stored_frame", lambda s: halved if s == "BBB" else (None, None, True) if s == "AAA" else _good_frame(s))
    assert BB.rebuild(now=_et(12, 26))["kept_sessions"] == ["2026-12-17"] and _row(db, "2026-12-17") == good


def test_scan_rows_that_are_gone_do_not_empty_a_stored_row(monkeypatch):
    db, good = _stored_two(monkeypatch)
    db.candidate_snapshots.docs = [d for d in db.candidate_snapshots.docs if d["symbol"] != "BBB"]      # half pruned
    assert BB.rebuild(now=_et(12, 26))["kept_sessions"] == ["2026-12-17"] and _row(db, "2026-12-17") == good
    db.candidate_snapshots.docs = []                                                                    # all pruned
    db.breakout_breadth.writes.clear()
    out = BB.rebuild(now=_et(12, 26))
    assert out["ok"] and out["days"] == 0 and db.breakout_breadth.writes == [] and _row(db, "2026-12-17") == good


def test_a_better_count_replaces_a_partial_row(monkeypatch):
    names = [f"N{i:02d}" for i in range(12)]
    db = _two_name_db(monkeypatch)
    db.candidate_snapshots = _Db([_flag(s, _ep(12, 24, 16, 31), 114.0) for s in names], []).candidate_snapshots
    for bad, n in ((set(names[1:]), 1), ({"N11"}, 11)):
        monkeypatch.setattr(BB, "_stored_frame", lambda s: (None, None, True) if s in bad else _good_frame(s))
        assert BB.rebuild(now=_et(12, 26))["kept_sessions"] == []
        assert _row(db, "2026-12-24")["n_breakouts"] == n
    c = BB.summary(now=_et(12, 26))["coverage"]
    assert c["state"] == "partial" and "for 1 flagged name," in c["words"]
    bad = {"N00"}                                            # 11 again, but not the same 11
    assert BB.rebuild(now=_et(12, 26))["kept_sessions"] == ["2026-12-24"] and "N00" in _row(db, "2026-12-24")["symbols"]


@pytest.mark.parametrize("bad", [0, 0.0, -1.0, float("nan"), float("inf"), 1e300, "soon"])
def test_a_written_time_that_is_not_a_time_refuses_the_frame(bad):
    assert BB.session_closes(_frame(HIS), now=DONE, written_at=bad) == ({}, "unreadable_written_at")


def test_a_first_count_with_cached_at_0_reads_partial_not_zero_and_current(monkeypatch):
    db = _two_name_db(monkeypatch)
    db.candidate_snapshots = _Db([_flag("DDD", _ep(12, 24, 16, 31), 114.0)], []).candidate_snapshots
    monkeypatch.setattr(BB, "_stored_frame", lambda s: (_frame(HIS), 0.0, False))
    BB.rebuild(now=_et(12, 26))
    assert BB.summary(now=_et(12, 26))["coverage"]["state"] == "partial"


# ── a scan whose rows were never stored ──────────────────────────────────────
def test_a_scan_whose_rows_failed_to_store_covers_nothing(monkeypatch):
    from sepa import history

    class Runs(_Coll):
        def insert_one(self, d):
            self.docs.append(d)
            return type("R", (), {"inserted_id": "x"})()

    class Snaps(_Snaps):
        def insert_many(self, *_a, **_k):
            raise RuntimeError("insert failed")
    last = _ep(12, 24, 16, 31)
    db = _Db([], [])
    db.scan_runs = Runs([d for d in db.scan_runs.docs if d["generated_at"] < last])
    db.candidate_snapshots = Snaps([d for d in db.candidate_snapshots.docs if d["generated_at"] < last])
    db.breakout_breadth = _Store([])
    monkeypatch.setattr(history, "_get_db", lambda: db)
    assert history.write_scan({"generated_at": last, "all_results": [{"symbol": "AAA"}]}) is None
    assert db.scan_runs.docs[-1]["generated_at"] == last                     # the run is there, its rows are not
    monkeypatch.setattr(BB, "_db", lambda: db)
    monkeypatch.setattr(BB, "_stored_frame", _good_frame)
    assert BB.rebuild(now=_et(12, 26))["missing_sessions"] == ["2026-12-24"]
    out = BB.summary(now=_et(12, 26))
    assert out["today"]["date_et"] == "2026-12-23" and out["coverage"]["state"] == "stale"


def test_a_scan_that_stored_rows_and_found_none_is_a_real_zero(monkeypatch):
    db = _two_name_db(monkeypatch)
    monkeypatch.setattr(BB, "_stored_frame", _good_frame)
    assert BB.rebuild(now=_et(12, 26))["missing_sessions"] == [] and _row(db, "2026-12-24")["n_breakouts"] == 0


# ── one breakout, one session ────────────────────────────────────────────────
@pytest.mark.parametrize("prior, counted", [(110.0, False), (110.01, False), (109.99, True)])
def test_a_close_not_above_the_bar_before_it_is_not_a_new_event(prior, counted):
    # the 12-21 scan still read the 12-17 bar as the one before, so it flagged the same move again
    rows = [("12-17", 95.0), ("12-18", prior), ("12-21", 110.0), ("12-22", 112.0), ("12-23", 113.0), ("12-24", 114.0)]
    docs, out = _build([_flag("PIN", _ep(12, 18, 16, 31), prior), _flag("PIN", _ep(12, 21, 16, 31), 110.0)],
                       {"PIN": _frame(rows)})
    assert docs["2026-12-18"]["n_breakouts"] == 1 and docs["2026-12-21"]["n_breakouts"] == int(counted)
    assert docs["2026-12-21"]["unconfirmed"]["not_new_high"] == int(not counted)
    assert out["refuted"] == ({} if counted else {"2026-12-21": ["PIN"]})


def test_no_bar_before_the_session_is_not_read():
    docs, out = _build([_flag("CUT", _ep(12, 18, 16, 31), 110.0)], {"CUT": _frame(HIS[2:])})
    assert docs["2026-12-18"]["n_breakouts"] == 0 and out["not_read"] == {"2026-12-18": ["CUT"]}


def test_a_stored_event_leaves_when_the_bar_before_it_settles_higher(monkeypatch):
    db, _ = _stored_two(monkeypatch)
    monkeypatch.setattr(BB, "_stored_frame", lambda s: (_with("12-16", 95.5), WROTE, False) if s == "BBB" else _good_frame(s))
    assert BB.rebuild(now=_et(12, 26))["kept_sessions"] == [] and _row(db, "2026-12-17")["symbols"] == ["AAA"]


def test_a_scan_row_with_no_close_refutes_nothing(monkeypatch):
    db, good = _stored_two(monkeypatch)
    for d in db.candidate_snapshots.docs:
        if d["symbol"] == "BBB":
            d["last_close"] = None
    assert BB.rebuild(now=_et(12, 26))["kept_sessions"] == ["2026-12-17"] and _row(db, "2026-12-17") == good
