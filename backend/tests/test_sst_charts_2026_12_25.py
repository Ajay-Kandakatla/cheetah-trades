"""📐 SEPA Short Term rule charts — GET /sepa/short-term/chart/{rule}/{symbol} (P6, 2026-12-25).

Ajay 2026-12-25: "I need each strategy only have the the required emas of tha straegy" · "also please honor the time
frames of the strategies.." · his MA picks at ~01:30 ET (20 + 50 on 5W / MO / PP / cheats, the 200 the rule reads, PP's
200 as the Watch hold, the low cheat's 50, the screens' 50/150/200, Broken Trend's 35 ours / 50 / 150 / 200).

Negative cases are the point: no 9 / 10 / 21 and no 35 except Broken Trend; no 150 on a pattern rule; an unfinished
week or month is hollow and never marked; an unknown rule is a 404; no row / no bars / changed bars give a plain
reason, never an invented chart; the store down is an error, never an empty chart; the list is never built inline and
the list reply gains nothing. The frozen bars (`tests/_sst_fixtures.py`) prove behaviour; they choose no number.
"""
from __future__ import annotations

import copy
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _sst_fixtures as FX  # noqa: E402

from sepa.short_term import bars as B  # noqa: E402
from sepa.short_term import build as BLD  # noqa: E402
from sepa.short_term import charts as CH  # noqa: E402
from sepa.short_term import rules as R  # noqa: E402

UTC = timezone.utc
NO_STORE = {"next": {}, "last": {}, "dilution": {}, "errors": {}}
BKW = {"etf_list": ("SPY", "QQQ", "IWM"), "gather_fn": lambda syms: copy.deepcopy(NO_STORE)}
HDR = {"X-User-Email": "reader@example.com"}

WARN = {"SST-5W", "SST-MO", "SST-PP", "SST-CH-LOW", "SST-CH-MID", "SST-CH-HANDLE"}
SCREENS = {"SST-S1M", "SST-S5M"}
PICKS = {**{r: ["ma20", "ma50", "ma200"] for r in WARN},
         **{r: ["ma50", "ma150", "ma200"] for r in SCREENS},
         "SST-S5W": ["ma50", "ma150", "ma200", "under50_tag", "under50_max"],
         "SST-BT": ["ma35", "ma50", "ma150", "ma200"]}


def _scan():
    from tests.test_sst_api import scan_from_fixtures
    return scan_from_fixtures()


def fixture_load(symbols, *, overrides=None):
    out = {}
    for s in symbols:
        if (FX.FIXTURE_DIR / f"{s}.json").exists():
            out[s] = (overrides or {}).get(s) or FX.meta(s)
    return out


@pytest.fixture(scope="module")
def entry():
    found, missing = BLD.default_detectors()
    assert found, missing
    return BLD.build(scan_fn=_scan, load_fn=fixture_load, detectors=(found, missing), session=FX.AS_OF, **BKW)


@pytest.fixture(scope="module")
def entry_wed():
    """Built as of Wednesday 2026-12-23: the week of 12-21 is not over (12-24 still to come)."""
    found, missing = BLD.default_detectors()
    keep = ("YUM", "CXW", "VRDN")
    return BLD.build(scan_fn=_scan, load_fn=lambda s: fixture_load([x for x in s if x in keep]),
                     detectors=(found, missing), session=date(2026, 12, 23), as_of=date(2026, 12, 23), **BKW)


def chart_of(e, rule, sym, **kw):
    got = CH.chart(e, rule, sym, load_fn=kw.pop("load_fn", fixture_load), **kw)
    return got


def row_of(e, rule, sym):
    return next(r for r in e["rows"] if r["rule"] == rule and r["symbol"] == sym)


def all_charts(e):
    out = []
    for r in e["rows"]:
        got = chart_of(e, r["rule"], r["symbol"])
        assert got["chart"] is not None, (r["symbol"], r["rule"], got["missing"])
        out.append((r, got["chart"]))
    return out


# ════════════════════════════════════════════ the lines = his picks, exactly ═══════════════════════════════════
@pytest.mark.parametrize("rule", sorted(PICKS))
def test_each_rule_draws_exactly_his_picked_lines(rule):
    got = [x["id"] for x in CH.lines_for(rule)] + [x["id"] for x in CH.band_lines_for(rule)]
    assert got == PICKS[rule]


def test_every_section_rule_is_covered_and_nothing_else_has_lines():
    assert set(CH.chart_rules()) == set(PICKS)
    for rid in R.RULES:
        if rid not in PICKS:
            assert CH.lines_for(rid) == [] and not CH.known_rule(rid)


@pytest.mark.parametrize("rule", sorted(PICKS))
def test_NEGATIVE_no_fast_ema_no_35_outside_bt_no_150_on_patterns(rule):
    ns = {x["n"] for x in CH.lines_for(rule)}
    assert not ns & {9, 10, 21}
    assert all(x["kind"] == "sma" for x in CH.lines_for(rule))
    if rule != "SST-BT":
        assert 35 not in ns
    if rule in WARN:
        assert 150 not in ns
    if rule not in WARN:
        assert CH.WARN_MA_SESSIONS not in ns


def test_lengths_come_from_the_rules_module_not_typed():
    assert [x["n"] for x in CH.lines_for("SST-BT")] == list(R.param("SST-BT", "ma_set_sessions"))
    with R.patched("SST-STATE", "ma_long_sessions", 199):
        assert [x["id"] for x in CH.lines_for("SST-5W")] == ["ma20", "ma50", "ma199"]
        assert [x["id"] for x in CH.lines_for("SST-S5M")][-1] == "ma199"
    with R.patched("SST-BT", "ma_fast_sessions", 34), R.patched("SST-BT", "ma_set_sessions", (34, 50, 150, 200)):
        assert CH.lines_for("SST-BT")[0]["id"] == "ma34" and CH.lines_for("SST-BT")[0]["role"] == "ours"
    with R.patched("SST-S5W", "below_ma50_max_pct", 12):
        assert [x["pct"] for x in CH.band_lines_for("SST-S5W")] == [8.0, 12.0]


def test_labels_say_what_each_line_is():
    pp = {x["id"]: x for x in CH.lines_for("SST-PP")}
    assert pp["ma200"]["role"] == "hold" and "Watch" in pp["ma200"]["label"] and "not an entry gate" in pp["ma200"]["label"]
    assert pp["ma20"]["role"] == "context" and "no gate" in pp["ma20"]["label"]
    low = {x["id"]: x for x in CH.lines_for("SST-CH-LOW")}
    assert "8–10% under" in low["ma50"]["label"]
    mid = {x["id"]: x for x in CH.lines_for("SST-CH-MID")}
    assert "8–10%" not in mid["ma50"]["label"] and mid["ma200"]["role"] == "gate"
    bt = {x["id"]: x for x in CH.lines_for("SST-BT")}
    assert "ours, not Minervini's" in bt["ma35"]["label"] and "(ours)" in bt["ma35"]["short"]
    assert CH.WARN_MA_SOURCE["note"].startswith("display only")


def test_frames_follow_the_rule():
    assert CH.frame_of("SST-5W") == "W" and CH.frame_of("SST-MO") == "M"
    assert CH.frame_of("SST-S5W") == "W"          # weekly context (review answers 2026-12-25)
    for r in PICKS:
        if r not in ("SST-5W", "SST-MO", "SST-S5W"):
            assert CH.frame_of(r) == "D", r


# ════════════════════════════════════════════ served charts on the frozen bars ═════════════════════════════════
def test_served_line_set_equals_the_picks_on_every_listed_row(entry):
    seen = set()
    for r, c in all_charts(entry):
        assert [x["id"] for x in c["lines"]] == PICKS[r["rule"]], (r["symbol"], r["rule"])
        assert c["frame"] == CH.frame_of(r["rule"])
        assert all(len(x["values"]) == len(c["bars"]) for x in c["lines"])
        seen.add(r["rule"])
    assert seen >= {"SST-5W", "SST-MO", "SST-PP", "SST-CH-LOW", "SST-CH-MID", "SST-S1M", "SST-S5M", "SST-S5W",
                    "SST-BT"}


def test_averages_equal_an_independent_mean_and_the_rows_own_reads(entry):
    c = chart_of(entry, "SST-CH-MID", "CXW")["chart"]
    df = FX.frame("CXW")
    cl = df["close"].astype(float)
    for ln in c["lines"]:
        want = cl.rolling(ln["n"]).mean().iloc[-len(c["bars"]):].tolist()
        assert ln["values"] == pytest.approx(want, rel=1e-12, nan_ok=True)
    r = row_of(entry, "SST-CH-MID", "CXW")
    assert c["lines"][-1]["values"][-1] == pytest.approx(r["trend200"]["ma200"], rel=1e-12)
    s5w = chart_of(entry, "SST-S5W", "BMBL")["chart"]
    t = row_of(entry, "SST-S5W", "BMBL")["facts"]["template"]
    v = {x["id"]: x["values"][-1] for x in s5w["lines"]}
    assert v["ma50"] == pytest.approx(t["ma50"], rel=1e-9)
    assert v["under50_tag"] == pytest.approx(t["ma50"] * (1 - R.param("SST-S5W", "below_ma50_tag_pct") / 100))
    assert v["under50_max"] == pytest.approx(t["ma50"] * (1 - R.param("SST-S5W", "below_ma50_max_pct") / 100))
    bt = chart_of(entry, "SST-BT", "CXW")["chart"]
    rc = row_of(entry, "SST-BT", "CXW")["facts"]["reclaim"]
    for ln in bt["lines"]:
        k = str(ln["n"])
        if k in rc:
            assert round(ln["values"][-1], 4) == pytest.approx(rc[k]["average"]["value"], abs=1e-4)


def test_volume_average_only_where_a_rule_reads_one(entry):
    for r, c in all_charts(entry):
        if r["rule"] in SCREENS | {"SST-S5W"}:
            assert c["volume_avg"] is None
        else:
            assert c["volume_avg"]["n"] == CH.vol_avg_sessions(r["rule"]) and len(c["volume_avg"]["values"]) == len(
                c["bars"])


def test_weekly_frame_is_the_apps_own_completed_weeks(entry):
    c = chart_of(entry, "SST-5W", "YUM")["chart"]
    closed = B.closed(FX.meta("YUM"), as_of=FX.AS_OF)
    done = B.completed(B.weeks(closed))[-CH.WEEKS_SHOWN:]
    assert [b["t"] for b in c["bars"]] == [w["start"] for w in done]
    assert [b["c"] for b in c["bars"]] == [w["c"] for w in done]
    assert [b["v"] for b in c["bars"]] == [w["vol_per_full_session"] for w in done]
    assert all(date.fromisoformat(b["t"]).weekday() == 0 for b in c["bars"])
    # 2026-12-24 is a half day and the market is shut on the 25th: that week is complete, not hollow
    assert c["bars"][-1]["t"] == "2026-12-21" and not c["bars"][-1]["dev"]
    lab = {x["t"]: x["text"] for x in c["bar_labels"]}
    f = row_of(entry, "SST-5W", "YUM")["facts"]
    assert [lab[w["start"]] for w in f["weeks"]] == [f"{x:.1f}%" for x in f["ranges_pct"]]


def test_monthly_frame_hollow_december_and_its_cross_never_marked(entry):
    c = chart_of(entry, "SST-MO", "YUM")["chart"]
    dev = [b for b in c["bars"] if b.get("dev")]
    assert len(dev) == 1 and dev[0] is c["bars"][-1] and dev[0]["t"] == "2026-12-01" and dev[0]["t1"] == "2026-12-24"
    assert sum(1 for b in c["bars"] if not b["dev"]) <= CH.MONTHS_SHOWN
    assert all(date.fromisoformat(b["t"]).day == 1 for b in c["bars"])
    r = row_of(entry, "SST-MO", "YUM")
    assert r["cross"]["first_cross"] and r["cross"]["first_cross"].startswith("2026-12")      # control
    assert not [m for m in c["marks"] if m["t"] == dev[0]["t"]]
    assert any("inside the unfinished period, listed, not marked" in n for n in c["notes"])
    assert not any(x["t"] == dev[0]["t"] for x in c["bar_labels"])


def test_weekly_unfinished_week_mid_week_is_hollow_and_unmarked(entry_wed):
    c = chart_of(entry_wed, "SST-5W", "YUM")["chart"]
    assert c["bars"][-1]["t"] == "2026-12-21" and c["bars"][-1]["dev"] is True and c["bars"][-1]["t1"] == "2026-12-23"
    assert not [m for m in c["marks"] if m["t"] == "2026-12-21"]
    assert [b for b in c["bars"] if b["dev"]] == [c["bars"][-1]]


def test_NEGATIVE_no_mark_ever_sits_on_a_hollow_bar(entry, entry_wed):
    for e in (entry, entry_wed):
        for r, c in all_charts(e):
            hollow = {b["t"] for b in c["bars"] if b.get("dev")}
            assert not [m for m in c["marks"] if m["t"] in hollow], (r["symbol"], r["rule"])
            if r["rule"] not in ("SST-5W", "SST-MO"):
                assert not hollow


def test_chart_pivot_and_stop_equal_the_list_rows(entry):
    served = BLD.serve(entry, regime="correction", deals_doc={"schema": "x", "reviewed_at": "2026-12-24",
                                                              "records": []})
    n = 0
    for sec in served["sections"]:
        for st in ("buy_ready", "ready", "watch", "forming", "pool"):
            for r in sec.get(st) or []:
                c = chart_of(entry, r["rule"], r["symbol"])["chart"]
                lv = {x["id"]: x["price"] for x in c["levels"]}
                assert c["as_of"] == r["close_date"]
                if r.get("pivot") is not None:
                    assert lv["pivot"] == r["pivot"] and lv["stop"] == r["stop"]
                    n += 1
                else:
                    assert "pivot" not in lv and "stop" not in lv
    assert n > 5


def test_pools_draw_no_pivot_or_stop_and_say_so(entry):
    for rule, sym in (("SST-S5W", "BMBL"), ("SST-S1M", "VRDN"), ("SST-BT", "CXW")):
        c = chart_of(entry, rule, sym)["chart"]
        assert not c["levels"] and CH.POOL_NOTE in c["notes"]


def test_cheat_and_power_play_boxes_and_breaks_are_the_rows(entry):
    c = chart_of(entry, "SST-CH-MID", "CXW")["chart"]
    r = row_of(entry, "SST-CH-MID", "CXW")
    bx = {b["id"]: b for b in c["boxes"]}
    assert bx["base"]["t0"] == r["facts"]["base_high"]["date"] and bx["base"]["hi"] == r["facts"]["base_high"]["price"]
    assert bx["base"]["lo"] == r["facts"]["base_low"]["price"]
    assert bx["window"]["t0"] == r["cross"]["window"]["start"] and bx["window"]["t1"] == r["cross"]["window"]["end"]
    fails = [m for m in c["marks"] if m["shape"] == "x"]
    assert [m["on"] for m in fails] == [pb["failed_on"] for pb in r["prior_breakouts"]]
    assert c["bars"][0]["t"] <= r["facts"]["base_high"]["date"]          # the span reaches back to the base high
    pp = chart_of(entry, "SST-PP", "VRDN")["chart"]
    rp = row_of(entry, "SST-PP", "VRDN")
    run = next(b for b in pp["boxes"] if b["id"] == "run")
    assert (run["t0"], run["t1"]) == (rp["facts"]["low"]["date"], rp["facts"]["high"]["date"])
    assert [m["on"] for m in pp["marks"] if m["shape"] in ("up", "lost")] == [rp["cross"]["first_cross"],
                                                                              rp["cross"]["lost_since_on"]]


def test_twenty_day_is_cited_where_drawn_only(entry):
    assert chart_of(entry, "SST-PP", "VRDN")["chart"]["sources"]["ma20"] is CH.WARN_MA_SOURCE
    assert chart_of(entry, "SST-BT", "CXW")["chart"]["sources"] == {}


# ════════════════════════════════════════════ S5W: weekly context, the DAILY 50-day sampled (package E) ═════════
def _pool_row(df, sym="SYN", rule="SST-S5W", **extra):
    return {"symbol": sym, "rule": rule, "close_date": B._days(df)[-1].isoformat(),
            "last_close": float(df["close"].iloc[-1]), "pivot": None, "stop": None, "facts": {}, **extra}


def _synth_chart(start, end, rule="SST-S5W", drop=(), row_extra=None):
    days = [d for d in FX.market_days(start, end) if d not in drop]
    # a price that moves every day, so a weekly average can never equal the daily one by accident
    df = FX.synth(days, [100 + 0.3 * i + 7 * ((i * i) % 11) for i in range(len(days))])
    row = _pool_row(df, rule=rule, **(row_extra or {}))
    meta = {"frame": df, "cached_at": FX.epoch_et(days[-1], 20)}
    return df, CH.chart({"rows": [row]}, rule, "SYN", load_fn=lambda s: {"SYN": meta})["chart"]


def test_s5w_weekly_candles_with_the_daily_averages_sampled_at_each_weeks_last_session(entry):
    c = chart_of(entry, "SST-S5W", "BMBL")["chart"]
    df = FX.frame("BMBL")
    wk = B.completed(B.weeks(B.closed(FX.meta("BMBL"), as_of=FX.AS_OF)))[-CH.WEEKS_SHOWN:]
    assert c["frame"] == "W" and len(c["bars"]) == CH.WEEKS_SHOWN
    assert [(b["t"], b["t1"], b["c"]) for b in c["bars"]] == [(w["start"], w["end"], w["c"]) for w in wk]
    cl = df["close"].astype(float).tolist()
    at = {d.isoformat(): i for i, d in enumerate(B._days(df))}
    for ln in c["lines"]:
        n = ln.get("n") or R.param("SST-STATE", "ma_short_sessions")
        k = 1 - ln["pct"] / 100 if "pct" in ln else 1.0
        want = [(sum(cl[at[w["end"]] - n + 1:at[w["end"]] + 1]) / n * k) if at[w["end"]] >= n - 1 else None for w in wk]
        assert ln["values"] == pytest.approx(want, rel=1e-9), ln["id"]


def test_NEGATIVE_the_s5w_50_is_never_a_10_week_or_50_week_average():
    df, c = _synth_chart(date(2025, 6, 2), date(2026, 12, 24))
    ma50 = next(x for x in c["lines"] if x["id"] == "ma50")
    closes = [w["c"] for w in B.completed(B.weeks(df))]
    assert ma50["values"][-1] == pytest.approx(df["close"].iloc[-50:].mean(), rel=1e-12)
    for n in (10, 50):
        assert len(closes) >= n and abs(ma50["values"][-1] - sum(closes[-n:]) / n) > 1e-3, n


def test_s5w_labels_say_the_averages_are_daily_and_when_they_are_read(entry):
    c = chart_of(entry, "SST-S5W", "BMBL")["chart"]
    for x in c["lines"][:3]:
        assert x["label"].startswith(f"{x['n']}-day") and "daily closes" in x["label"]
        assert "each week's last session" in x["label"] and "not a weekly average" in x["label"]
    assert "completed weeks only" in c["frame_text"] and "hollow" not in c["frame_text"]
    assert "read_5w" not in c["frame_source"] and "daily" in c["frame_source"]
    # the daily screens keep their own frame and words
    for rule in SCREENS:
        assert CH.frame_of(rule) == "D" and not any("week" in x["label"] for x in CH.lines_for(rule))


def test_NEGATIVE_s5w_never_draws_the_unfinished_week_and_says_so():
    _, c = _synth_chart(date(2025, 6, 2), date(2026, 12, 23))          # Wednesday: 12-24 still to come
    assert c["bars"][-1]["t"] == "2026-12-14" and c["bars"][-1]["t1"] == "2026-12-18"
    assert not any(b["dev"] for b in c["bars"])
    assert any("week of 2026-12-21" in n and "not drawn" in n for n in c["notes"])
    assert not any("hollow" in n for n in c["notes"])
    assert c["as_of"] == "2026-12-23"


@pytest.mark.parametrize("week,last,n", [
    ("2026-11-23", "2026-11-27", 4),      # Thanksgiving off, Friday a half day
    ("2026-12-21", "2026-12-24", 4),      # Thursday a half day, Friday closed
    ("2026-06-29", "2026-07-02", 4),      # Friday 07-03 closed: the week ends on Thursday
    ("2026-09-07", "2026-09-11", 4)])     # Monday closed
def test_s5w_holiday_and_half_day_weeks_end_on_their_real_last_session(week, last, n):
    df, c = _synth_chart(date(2025, 6, 2), date(2026, 12, 24))
    b = next(x for x in c["bars"] if x["t"] == week)
    days = [d.isoformat() for d in B._days(df)]
    assert b["t1"] == last and b["dev"] is False
    assert sum(1 for d in days if week <= d <= last) == n
    k = days.index(last)
    i = c["bars"].index(b)
    assert b["c"] == df["close"].iloc[k]
    assert c["lines"][0]["values"][i] == pytest.approx(df["close"].iloc[k - 49:k + 1].mean(), rel=1e-12)


def test_NEGATIVE_s5w_a_week_with_a_missing_session_is_not_drawn_and_is_named():
    _, c = _synth_chart(date(2025, 6, 2), date(2026, 12, 24), drop=(date(2026, 10, 14),))
    assert "2026-10-12" not in [b["t"] for b in c["bars"]]
    assert any("week of 2026-10-12 not drawn" in m and "2026-10-14" in m for m in c["missing"])
    assert len(c["bars"]) == CH.WEEKS_SHOWN


def test_NEGATIVE_s5w_a_report_inside_the_undrawn_week_is_not_called_the_next_one():
    ctx = {"context": {"earnings": {"last_report": {"value": {"date": "2026-12-22", "when": "after close"}},
                                    "next": {"value": {"date": "2027-03-23", "when": None}}}}}
    _, c = _synth_chart(date(2025, 6, 2), date(2026, 12, 23), row_extra=ctx)
    assert not any("next earnings 2026-12-22" in n for n in c["notes"])
    assert any("earnings 2026-12-22" in n and "not drawn" in n for n in c["notes"])
    assert any(n.startswith("next earnings 2027-03-23") for n in c["notes"])
    assert not c["marks"]


# ════════════════════════════════════════════ monthly: 18 completed months ═════════════════════════════════════
def test_monthly_chart_shows_18_completed_months_then_the_unfinished_one(entry):
    c = chart_of(entry, "SST-MO", "YUM")["chart"]
    done = [b for b in c["bars"] if not b["dev"]]
    assert CH.MONTHS_SHOWN == 18 and len(done) == 18
    assert (done[0]["t"], done[-1]["t"], done[-1]["t1"]) == ("2025-06-01", "2026-11-01", "2026-11-30")
    assert "18 completed months" in c["frame_text"]


def test_NEGATIVE_a_month_with_a_gap_is_not_counted_among_the_18():
    _, c = _synth_chart(date(2024, 6, 3), date(2026, 12, 24), rule="SST-MO", drop=(date(2026, 8, 12),))
    done = [b["t"] for b in c["bars"] if not b["dev"]]
    assert "2026-08-01" not in done and len(done) == 18 and done[0] == "2025-05-01"
    assert any("month of 2026-08-01 not drawn" in m for m in c["missing"])


def test_NEGATIVE_a_short_history_shows_what_it_has_never_a_padded_18():
    _, c = _synth_chart(date(2026, 4, 1), date(2026, 12, 24), rule="SST-MO")
    assert [b["t"] for b in c["bars"] if not b["dev"]] == [f"2026-{m:02d}-01" for m in range(4, 12)]


# ════════════════════════════════════════════ QGEN: a EUR offer is never read against the USD price ════════════
@pytest.mark.parametrize("last", [40.0, 46.49, 46.51, 99.0])
def test_NEGATIVE_qgen_eur_offer_stays_in_eur_whatever_the_dollar_price(entry, last):
    from sepa import deal_status as DS
    from sepa.short_term import deals as D
    row = {**copy.deepcopy(row_of(entry, "SST-CH-MID", "CXW")), "symbol": "QGEN", "last_close": last}
    e = {**entry, "as_of_fixed": None, "rows": [row], "names": {}}
    served = BLD.serve(e, switches={"F1": False}, regime="not_correction", deals_doc=DS.load(),      # F1 hides a cash deal
                       now=datetime(2026, 12, 25, 12, tzinfo=UTC))
    got = [r for s in served["sections"] for k in ("buy_ready", "ready", "watch", "forming", "pool")
           for r in s.get(k) or [] if r["symbol"] == "QGEN"]
    assert len(got) == 1
    d = got[0]["deal"]
    assert d["evidence"]["consideration"] == "EUR 46.50 cash per share"
    assert d["status"] == D.CONFIRMED_CASH and d["row_text"] == "cash deal pending"      # never "above terms"
    assert d["cash_per_share"] is None and d["last_vs_terms_pct"] is None
    pub = next(x for x in D.public(date(2026, 12, 25), last_by_symbol={"QGEN": last})["deals"] if x["symbol"] == "QGEN")
    assert pub["terms_history"][-1]["consideration"] == "EUR 46.50 cash per share"
    assert pub["cash_per_share"] is None and pub["last_vs_terms_pct"] is None
    assert not re.search(r"(\$|USD )\s*46\.50|vs terms", json.dumps([d, {k: pub[k] for k in ("chip", "row_text",
                                                                                              "terms_history")}]))


# ════════════════════════════════════════════ negatives on the read ════════════════════════════════════════════
def test_NEGATIVE_no_row_means_no_chart(entry):
    calls = []
    got = CH.chart(entry, "SST-PP", "CXW", load_fn=lambda s: calls.append(s) or {})
    assert got == {"chart": None, "missing": CH.NO_ROW} and calls == []


def test_NEGATIVE_missing_bars_is_a_plain_reason(entry):
    assert CH.chart(entry, "SST-CH-MID", "CXW", load_fn=lambda s: {}) == {"chart": None, "missing": CH.NO_BARS}


def test_NEGATIVE_changed_last_close_draws_nothing(entry):
    m = FX.meta("CXW")
    df = m["frame"].copy()
    df.iloc[-1, df.columns.get_loc("close")] += 0.01
    got = CH.chart(entry, "SST-CH-MID", "CXW", load_fn=lambda s: {"CXW": {**m, "frame": df}})
    assert got == {"chart": None, "missing": CH.BARS_CHANGED}


def test_NEGATIVE_bars_ending_on_another_day_with_the_same_close_draw_nothing(entry):
    """The close alone cannot prove the bars are the row's: a store ending a day early whose last close happens to
    equal the row's close is still changed bars [review 2026-12-25]."""
    m = FX.meta("CXW")
    row = row_of(entry, "SST-CH-MID", "CXW")
    df = m["frame"].iloc[:-1].copy()
    df.iloc[-1, df.columns.get_loc("close")] = row["last_close"]
    assert B.closed({**m, "frame": df}, as_of=FX.AS_OF)["as_of"].isoformat() != row["close_date"]      # control
    assert float(df["close"].iloc[-1]) == row["last_close"]                                            # control
    got = CH.chart(entry, "SST-CH-MID", "CXW", load_fn=lambda s: {"CXW": {**m, "frame": df}})
    assert got == {"chart": None, "missing": CH.BARS_CHANGED}


def test_NEGATIVE_a_5w_label_on_the_unfinished_week_is_never_drawn_as_a_week_range(entry_wed):
    """A row whose facts name the week still in progress (built mid-week) never gets that week's range drawn on the
    hollow bar; the completed weeks keep theirs."""
    row = copy.deepcopy(row_of(entry_wed, "SST-5W", "YUM"))
    f = row["facts"]
    done = [w["start"] for w in f["weeks"]]
    f["weeks"].append({"start": "2026-12-21", "end": "2026-12-25"})
    f["ranges_pct"].append(1.23)
    c = CH.chart({"rows": [row]}, "SST-5W", "YUM", load_fn=fixture_load)["chart"]
    assert c["bars"][-1]["t"] == "2026-12-21" and c["bars"][-1]["dev"] is True                        # control
    lab = {x["t"]: x["text"] for x in c["bar_labels"]}
    assert "2026-12-21" not in lab and "1.2%" not in lab.values()
    assert [lab.get(t) for t in done] == [f"{x:.1f}%" for x in f["ranges_pct"][:-1]], "completed weeks keep theirs"


def test_bars_newer_than_the_row_are_cut(entry):
    m = FX.meta("CXW")
    more = FX.append_flat(m["frame"], 3)
    got = CH.chart(entry, "SST-CH-MID", "CXW", load_fn=lambda s: {"CXW": {"frame": more,
                                                                          "cached_at": m["cached_at"] + 5 * 86400}})
    assert got["chart"]["bars"][-1]["t"] == "2026-12-24"


def test_NEGATIVE_fewer_than_200_bars_no_200_day_and_says_why():
    m = FX.meta("CXW")
    short = m["frame"].iloc[-150:]
    row = {"symbol": "CXW", "rule": "SST-5W", "close_date": "2026-12-24", "last_close": float(short["close"].iloc[-1]),
           "pivot": None, "stop": None, "cross": None, "facts": {}, "prior_breakouts": []}
    c = CH.chart({"rows": [row]}, "SST-5W", "CXW", load_fn=lambda s: {"CXW": {**m, "frame": short}})["chart"]
    ma200 = next(x for x in c["lines"] if x["id"] == "ma200")
    assert all(v is None for v in ma200["values"])
    assert any("200-day not drawn" in x for x in c["missing"])


@pytest.mark.parametrize("hour", [2, 5])
def test_stored_day_is_the_stamp_date_part(hour):
    days = FX.market_days(date(2026, 9, 1), date(2026, 12, 24))
    df = FX.synth(days, stamp_hour=hour)
    meta = {"frame": df, "cached_at": FX.epoch_et(date(2026, 12, 24), 20)}
    row = {"symbol": "SYN", "rule": "SST-S5M", "close_date": "2026-12-24", "last_close": 100.0, "pivot": None,
           "stop": None, "facts": {}}
    c = CH.chart({"rows": [row]}, "SST-S5M", "SYN", load_fn=lambda s: {"SYN": meta})["chart"]
    assert [b["t"] for b in c["bars"]][-2:] == ["2026-12-23", "2026-12-24"]


def test_symbol_and_rule_checks():
    assert CH.known_rule("SST-5W") and CH.known_rule("sst-5w")
    for bad in ("SST-STATE", "SST-F4", "SST-REGIME", "XYZ", "", None):
        assert not CH.known_rule(bad)
    assert CH.valid_symbol("BRK.B") and CH.valid_symbol("cxw")
    for bad in ("", "1ABC", "A/B", "TOOLONGSYMBOL", "../x", None):
        assert not CH.valid_symbol(bad)


# ════════════════════════════════════════════ the route ════════════════════════════════════════════════════════
@pytest.fixture
def client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from sepa.short_term import api as A
    app = FastAPI()
    app.include_router(A.router)
    return TestClient(app)


def _ready(monkeypatch, e, loads=None):
    from sepa.short_term import api as A
    monkeypatch.setattr(A.BLD, "cached_or_warm", lambda **k: {"state": "ready", "entry": e, "reason": None})

    def load(symbols, **kw):
        if loads is not None:
            loads.append(list(symbols))
        return fixture_load(symbols)
    monkeypatch.setattr(B, "load", load)


def _no_side_effects(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("not allowed from the chart route")
    monkeypatch.setattr(BLD, "build", boom)
    monkeypatch.setattr(BLD, "current_regime", boom)
    import socket
    monkeypatch.setattr(socket, "create_connection", boom)
    from sepa import prices
    monkeypatch.setattr(prices, "load_prices", boom, raising=False)


def test_route_serves_one_chart_with_one_load_and_nothing_else(client, monkeypatch, entry):
    loads = []
    _ready(monkeypatch, entry, loads)
    _no_side_effects(monkeypatch)
    r = client.get("/sepa/short-term/chart/SST-CH-MID/CXW", headers=HDR)
    assert r.status_code == 200
    j = r.json()
    assert j["state"] == "ready" and j["missing"] is None and j["rules_sha"] == R.sha()
    assert j["chart"]["rule"] == "SST-CH-MID" and j["chart"]["symbol"] == "CXW"
    assert loads == [["CXW"]]
    json.dumps(j, allow_nan=False)
    j2 = client.get("/sepa/short-term/chart/sst-ch-mid/cxw", headers=HDR).json()
    assert j2["chart"]["bars"] == j["chart"]["bars"]


def test_route_NEGATIVE_unknown_rule_404_bad_symbol_400_signed_out_401(client, monkeypatch, entry):
    _ready(monkeypatch, entry)
    assert client.get("/sepa/short-term/chart/SST-NOPE/CXW", headers=HDR).status_code == 404
    assert client.get("/sepa/short-term/chart/SST-STATE/CXW", headers=HDR).status_code == 404
    assert client.get("/sepa/short-term/chart/SST-5W/1BAD", headers=HDR).status_code == 400
    assert client.get("/sepa/short-term/chart/SST-5W/YUM").status_code == 401


def test_route_NEGATIVE_no_row_and_no_bars_are_plain_reasons(client, monkeypatch, entry):
    _ready(monkeypatch, entry)
    j = client.get("/sepa/short-term/chart/SST-PP/CXW", headers=HDR).json()
    assert j["state"] == "ready" and j["chart"] is None and j["missing"] == CH.NO_ROW
    monkeypatch.setattr(B, "load", lambda symbols, **k: {})
    j = client.get("/sepa/short-term/chart/SST-CH-MID/CXW", headers=HDR).json()
    assert j["chart"] is None and j["missing"] == CH.NO_BARS


def test_route_NEGATIVE_warming_error_and_store_down(client, monkeypatch, entry):
    from sepa.short_term import api as A
    _no_side_effects(monkeypatch)
    monkeypatch.setattr(A.BLD, "cached_or_warm", lambda **k: {"state": "warming", "entry": None, "reason": None})
    j = client.get("/sepa/short-term/chart/SST-5W/YUM", headers=HDR).json()
    assert j["state"] == "warming" and j["chart"] is None and j["missing"] == CH.LIST_WARMING
    monkeypatch.setattr(A.BLD, "cached_or_warm", lambda **k: {"state": "error", "entry": None, "reason": "boom"})
    j = client.get("/sepa/short-term/chart/SST-5W/YUM", headers=HDR).json()
    assert j["state"] == "error" and j["chart"] is None
    monkeypatch.setattr(A.BLD, "cached_or_warm", lambda **k: {"state": "ready", "entry": entry, "reason": None})

    def down(symbols, **k):
        raise B.BarsUnavailable(B.STORE_UNAVAILABLE)
    monkeypatch.setattr(B, "load", down)
    j = client.get("/sepa/short-term/chart/SST-5W/YUM", headers=HDR).json()
    assert j["state"] == "error" and j["chart"] is None and "not reachable" in j["reason"]


def test_route_never_builds_inline(monkeypatch, entry):
    from sepa.short_term import api as A
    seen = {}

    def cow(**k):
        seen.update(k)
        return {"state": "ready", "entry": entry, "reason": None}
    monkeypatch.setattr(A.BLD, "cached_or_warm", cow)
    A.chart_reply("SST-5W", "YUM", load_fn=fixture_load)
    assert seen.get("sync") is False


def test_NEGATIVE_nan_never_reaches_the_reply(monkeypatch, entry):
    from sepa.short_term import api as A
    monkeypatch.setattr(A.BLD, "cached_or_warm", lambda **k: {"state": "ready", "entry": entry, "reason": None})
    for rule, sym in (("SST-CH-MID", "CXW"), ("SST-5W", "YUM")):
        m = FX.meta(sym)
        df = m["frame"].copy()
        df.iloc[-30, df.columns.get_loc("volume")] = float("nan")
        j = A.chart_reply(rule, sym, load_fn=lambda s, df=df, m=m: {sym: {**m, "frame": df}})
        assert j["chart"] is not None
        json.dumps(j, allow_nan=False)
        if rule == "SST-CH-MID":
            assert j["chart"]["bars"][-30]["v"] is None


def test_the_list_reply_carries_no_chart_data(monkeypatch, entry):
    from sepa.short_term import api as A
    monkeypatch.setattr(A.BLD, "cached_or_warm", lambda **k: {"state": "ready", "entry": entry, "reason": None})
    monkeypatch.setattr(A.BLD, "current_regime", lambda: "correction")
    body = A.short_term_reply()
    txt = json.dumps(body)
    for key in ('"bars"', '"lines"', '"volume_avg"', '"bar_labels"', '"marks"'):
        assert key not in txt, key


def test_a_row_hidden_by_a_switch_can_still_be_charted(entry):
    served = BLD.serve(entry, regime="correction")
    shown = {(r["symbol"], r["rule"]) for s in served["sections"]
             for st in ("buy_ready", "ready", "watch", "forming", "pool") for r in s.get(st) or []}
    hidden = [(r["symbol"], r["rule"]) for r in entry["rows"] if (r["symbol"], r["rule"]) not in shown]
    if not hidden:
        pytest.skip("every frozen row is shown under the default switches")
    sym, rule = hidden[0]
    assert chart_of(entry, rule, sym)["chart"] is not None
