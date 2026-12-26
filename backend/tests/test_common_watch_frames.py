"""Common Watch: the one daily chart builder and the shared words (frames.py, contract 4, 2026-12-26). Invented bars."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

import json
import pandas as pd
import pytest

from chart_maps import bnf_dip as BD
from chart_maps import board as BB
from common_watch import frames as FR
from sepa import deal_status as DS

ET = ZoneInfo("America/New_York")
SAT = datetime(2026, 12, 26, 12, 0, tzinfo=ET)
THU_NOON = datetime(2026, 12, 24, 12, 0, tzinfo=ET)


def bars(n=200, end="2026-12-24", base=50.0):
    idx = pd.bdate_range(end=end, periods=n)
    c = [base + (i % 7) for i in range(n)]
    return pd.DataFrame({"open": c, "high": [x + 1 for x in c], "low": [x - 1 for x in c], "close": c,
                         "volume": [1000.0 + i for i in range(n)]}, index=idx)


def tile(df, now=SAT, **kw):
    kw.setdefault("lines", [])
    return FR.daily_tile("ZZZ", now=now, frames_fn=lambda syms: {s: df for s in syms}, **kw)


def test_the_tile_has_the_house_shape_window_and_only_what_was_handed_in():
    got = tile(bars(), lines=[FR.line(50, "NECKLINE", "buy"), None, FR.line(45, "STOP", "stop")])
    t = got["tile"]
    assert got["n"] == len(t["bars"]) == BB.BARS_DEFAULT and got["as_of"] == "2026-12-24"
    assert [ln["label"] for ln in t["lines"]] == ["NECKLINE 50.00", "STOP 45.00"] and t["lines"][0]["text"] == "50.00"
    assert (t["bands"], t["stats"], t["why"], t["href"], t["curves"], t["markers"]) == ([], [], "", "", [], [])
    json.dumps(got, allow_nan=False)


def test_the_window_reaches_back_to_the_first_low():
    df = bars(300)
    first = df.index[-180].date().isoformat()
    t = tile(df, first_day=first)["tile"]
    assert t["bars"][0]["t"] == first and len(t["bars"]) == 180
    assert len(tile(df, first_day=df.index[-5].date().isoformat())["tile"]["bars"]) == BB.BARS_DEFAULT


def test_todays_unfinished_bar_is_never_drawn():
    assert tile(bars(), now=THU_NOON)["as_of"] == "2026-12-23"


def test_the_curve_is_bnfs_own_average_aligned_with_the_bars():
    df = bars(140)
    t = tile(df, sma_n=BD.SMA_N)["tile"]
    (cv,) = t["curves"]
    assert (cv["tone"], cv["label"]) == ("meanrev", "25-day average") and len(cv["values"]) == len(t["bars"])
    assert cv["values"][-1] == pytest.approx(df["close"].tail(BD.SMA_N).mean(), abs=1e-4)
    assert cv["values"][:10] and all(v is not None for v in cv["values"][14:]) and cv["values"][0] is None


def test_NEGATIVE_another_average_is_refused():
    with pytest.raises(ValueError):
        tile(bars(), sma_n=20)


@pytest.mark.parametrize("df", [None, bars().iloc[:0]])
def test_NEGATIVE_no_bars_is_said_never_an_empty_chart(df):
    got = tile(df)
    assert got["tile"] is None and got["reason"] == FR.NO_BARS


def test_NEGATIVE_a_bad_bar_is_dropped_and_no_nan_is_served():
    df = bars()
    df.iloc[-3, df.columns.get_loc("high")] = float("nan")
    df.iloc[-2, df.columns.get_loc("volume")] = float("nan")
    t = tile(df)["tile"]
    assert len(t["bars"]) == BB.BARS_DEFAULT - 1 and t["bars"][-2]["v"] == 0.0
    json.dumps(t, allow_nan=False)


@pytest.mark.parametrize("bad", [None, True, float("nan"), "x", 0, -1])
def test_NEGATIVE_a_line_without_a_price_is_no_line(bad):
    assert FR.line(bad, "STOP", "stop") is None


def test_words_and_dates():
    assert FR.close_iso("2026-12-24") == "2026-12-24T13:00:00-05:00"             # a half day
    assert FR.close_iso(date(2026, 12, 23)) == "2026-12-23T16:00:00-05:00"
    assert FR.close_iso(None) is None and FR.mmdd(None) == "unknown day" and FR.day("nope") is None
    assert FR.risk_pct(100, 90) == 10.0
    assert [FR.risk_pct(*x) for x in ((90, 100), (100, 100), (None, 1), (100, None), (100, 0))] == [None] * 5
    assert FR.chart_url("bnf", "BRK.B") == "/chart-maps/common-watch/chart/bnf/BRK.B"
    assert FR.chart_url("patterns", "ZZZ", "double_bottom").endswith("/patterns/ZZZ?setup=double_bottom")


def test_deals_pending_and_completed_block_the_rest_do_not():
    at = "2026-11-02T13:00:00Z"
    doc = {"schema": DS.SCHEMA, "reviewed_at": "2026-12-24", "records": [
        {"symbol": "PEND", "status": DS.MIXED, "role": "target", "first_public_at": at},
        {"symbol": "DONE", "status": DS.COMPLETED, "role": "target", "first_public_at": at,
         "status_history": [{"status": DS.COMPLETED, "at": at}]},
        {"symbol": "NONE", "status": DS.NO_DEAL_FOUND, "known_from": "2026-12-24T18:00:00Z"}]}
    DS.validate(doc)
    got = {s: FR.deal_of(s, SAT, doc) for s in ("PEND", "DONE", "NONE", "ZZZ")}
    assert {s: FR.deal_blocks(d) for s, d in got.items()} == {"PEND": True, "DONE": True, "NONE": False, "ZZZ": False}
    assert got["NONE"]["checked_on"] == "2026-12-24" and got["ZZZ"]["status"] == DS.NOT_CHECKED
    assert FR.deal_of("PEND", datetime(2026, 11, 2, 7, 0, tzinfo=ET), doc)["status"] == DS.NOT_CHECKED     # not public yet


def test_fresh_rows_never_share_a_list_with_the_held_raw():
    raw = [{"why_not": ["a"], "deal": {"status": "x"}, "symbol": "Z"}]
    got = FR.fresh_rows(raw)
    got[0]["why_not"].append("b")
    got[0]["deal"]["status"] = "y"
    assert raw == [{"why_not": ["a"], "deal": {"status": "x"}, "symbol": "Z"}]
