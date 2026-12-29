"""SEPA Short Term rule charts: `ema_read`, the last EMA 9 / 21 of the chart's own candles as two numbers (addendum spec
2026-12-28 §3.5, package F). No EMA in `lines`, no extra read, no rule moves; the drawn EMAs ride their own key and are
tested in test_strategy_chart_emas_2026_12_28.py. Negative cases say NEGATIVE."""
from __future__ import annotations

import json
from datetime import date

import pytest

from sepa.short_term import bars as B
from sepa.short_term import charts as CH
from tests import _sst_fixtures as FX
from tests.test_sst_charts_2026_12_25 import PICKS, _synth_chart, all_charts, chart_of, entry, entry_wed, fixture_load  # noqa: F401


def loop(closes, p):
    """The EMA by its own recurrence, seeded on the first close; None under `p` closes."""
    if len(closes) < p:
        return None
    v = closes[0]
    for c in closes[1:]:
        v += 2 / (p + 1) * (c - v)
    return v


def same(read, closes):
    for k, p in (("ema9", 9), ("ema21", 21)):
        want = loop(closes, p)
        assert read[k] is None if want is None else read[k] == pytest.approx(want, abs=1e-6), (k, read)
    assert read["n"] == len(closes)


def calendar_closes(df, key):
    """Last close of every calendar bucket of the frame, oldest first (independent of `bars._bin`)."""
    out = {}
    for d, c in zip(B._days(df), df["close"].astype(float).tolist()):
        out[key(d)] = c
    return out


def test_daily_is_every_closed_session_on_file_not_only_the_drawn_ones(entry):                            # noqa: F811
    c = chart_of(entry, "SST-CH-MID", "CXW")["chart"]
    cl = FX.frame("CXW")["close"].astype(float).tolist()
    e = c["ema_read"]
    assert (e["frame"], e["unit"], e["as_of"], e["why"]) == ("Daily", "day", "2026-12-24", None)
    assert len(cl) > len(c["bars"])
    same(e, cl)


def test_weekly_is_the_unbroken_run_of_completed_weeks(entry):                                            # noqa: F811
    c = chart_of(entry, "SST-5W", "YUM")["chart"]
    e = c["ema_read"]
    wk = calendar_closes(FX.frame("YUM"), lambda d: d.isocalendar()[:2])
    assert (e["frame"], e["unit"], e["as_of"], e["why"]) == ("Weekly", "week", "2026-12-24", None)
    assert e["n"] > CH.WEEKS_SHOWN
    same(e, list(wk.values())[-e["n"]:])


def test_monthly_leaves_the_unfinished_month_out(entry):                                                  # noqa: F811
    e = chart_of(entry, "SST-MO", "YUM")["chart"]["ema_read"]
    mo = calendar_closes(FX.frame("YUM"), lambda d: (d.year, d.month))
    assert list(mo)[-1] == (2026, 12)
    assert (e["frame"], e["unit"], e["as_of"]) == ("Monthly", "month", "2026-11-30")
    same(e, list(mo.values())[:-1][-e["n"]:])


def test_NEGATIVE_the_unfinished_week_is_never_in_it(entry_wed):                                          # noqa: F811
    c = chart_of(entry_wed, "SST-5W", "YUM")["chart"]
    e = c["ema_read"]
    assert c["bars"][-1]["dev"] is True and e["as_of"] == "2026-12-18"
    wk = list(calendar_closes(FX.frame("YUM"), lambda d: d.isocalendar()[:2]).values())
    same(e, wk[:-1][-e["n"]:])


@pytest.mark.parametrize("rule", ["SST-5W", "SST-S5W"])
def test_NEGATIVE_a_dropped_session_ends_the_run_there(rule):
    _, whole = _synth_chart(date(2025, 6, 2), date(2026, 12, 24), rule=rule)
    df, c = _synth_chart(date(2025, 6, 2), date(2026, 12, 24), rule=rule, drop=(date(2026, 6, 10),))
    wk = calendar_closes(df, lambda d: d.isocalendar()[:2])
    after = [v for k, v in wk.items() if k > date(2026, 6, 10).isocalendar()[:2]]
    assert whole["ema_read"]["n"] == 82 and c["ema_read"]["n"] == len(after) == 28
    same(c["ema_read"], after)


def test_NEGATIVE_a_hole_in_the_newest_week_ends_the_read_before_it_and_the_day_says_so():
    _, c = _synth_chart(date(2025, 6, 2), date(2026, 12, 24), rule="SST-5W", drop=(date(2026, 12, 22),))
    assert c["ema_read"]["as_of"] == "2026-12-18" and c["ema_read"]["n"] == 81


@pytest.mark.parametrize("start,rule,n,why", [
    (date(2026, 1, 2), "SST-MO", 11, "needs 21 unbroken completed months, 11 on file"),
    (date(2026, 8, 3), "SST-MO", 4, "needs 9 and 21 unbroken completed months, 4 on file"),
    (date(2026, 8, 3), "SST-5W", 21, None),
    (date(2026, 8, 10), "SST-5W", 20, "needs 21 unbroken completed weeks, 20 on file"),
    (date(2026, 12, 21), "SST-MO", 0, "needs 9 and 21 unbroken completed months, 0 on file"),
    (date(2026, 12, 1), "SST-S5M", 18, "needs 21 closed daily bars, 18 on file")])
def test_NEGATIVE_a_short_history_says_what_it_needs(start, rule, n, why):
    _, c = _synth_chart(start, date(2026, 12, 24), rule=rule)
    e = c["ema_read"]
    assert (e["n"], e["why"]) == (n, why)
    assert (e["ema9"] is None) is (n < 9) and (e["ema21"] is None) is (n < 21) and (e["as_of"] is None) is (n == 0)


def test_no_line_is_added_and_every_rule_keeps_its_picks(entry):                                          # noqa: F811
    for r, c in all_charts(entry):
        assert [x["id"] for x in c["lines"]] == PICKS[r["rule"]] and not {x.get("n") for x in c["lines"]} & {9, 21}
        assert c["ema_read"]["frame"] == {"D": "Daily", "W": "Weekly", "M": "Monthly"}[c["frame"]]
        json.dumps(c["ema_read"], allow_nan=False)


def test_the_rest_of_the_chart_is_byte_equal_without_it(entry, monkeypatch):                              # noqa: F811
    keys = (("SST-5W", "YUM"), ("SST-MO", "YUM"), ("SST-CH-MID", "CXW"), ("SST-S5W", "BMBL"))
    a = [chart_of(entry, *k)["chart"] for k in keys]
    monkeypatch.setattr(CH, "_ema_read", lambda *x: None)
    b = [chart_of(entry, *k)["chart"] for k in keys]
    for x in (*a, *b):
        x.pop("ema_read")
    assert json.dumps(a, default=str) == json.dumps(b, default=str)


def test_one_load_and_only_one(entry):                                                                    # noqa: F811
    calls = []
    for k in (("SST-5W", "YUM"), ("SST-MO", "YUM"), ("SST-CH-MID", "CXW")):
        calls.clear()
        got = CH.chart(entry, *k, load_fn=lambda s: calls.append(list(s)) or fixture_load(s))
        assert got["chart"]["ema_read"]["ema9"] is not None and calls == [[k[1]]]


def test_NEGATIVE_a_missing_close_gives_no_number_never_nan(entry):                                       # noqa: F811
    m = FX.meta("CXW")
    df = m["frame"].copy()
    df.iloc[-30, df.columns.get_loc("close")] = float("nan")
    c = chart_of(entry, "SST-CH-MID", "CXW", load_fn=lambda s: {"CXW": {**m, "frame": df}})["chart"]
    e = c["ema_read"]
    assert (e["ema9"], e["ema21"], e["why"]) == (None, None, "a close is missing")
    json.dumps(e, allow_nan=False)


def test_NEGATIVE_a_fault_in_it_never_sinks_the_chart(entry, monkeypatch):                                # noqa: F811
    from chart_maps import ema_last as EL

    def boom(*a):
        raise RuntimeError("x")
    monkeypatch.setattr(EL, "last_pair", boom)
    c = chart_of(entry, "SST-5W", "YUM")["chart"]
    assert c["ema_read"] is None and c["bars"] and [x["id"] for x in c["lines"]] == PICKS["SST-5W"]
