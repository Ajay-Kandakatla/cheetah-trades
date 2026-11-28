"""🎯 POC tracker — si_poc_tab: the served block (2026-11-28, SPEC sipoc rev 2 §3.4 / §4.2, WP be-track). Negatives
first.

Ajay 2026-11-28: "Create a new tab for POC and track it please.. Just to check if POC is actually working out... Track
them on the SI tab stocks only.."

From hand-built stored docs (the stats doc and the cards doc) in the si_track test world's fake store, plus ONE
integration test (fill_night → write_stats → block) on the real si_poc_math. Not advice.
"""
from __future__ import annotations

import copy
import json
import re
from datetime import date

import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import si_poc as SP
from chart_maps.gajjala import si_poc_tab as PT
from chart_maps.gajjala import si_track as SIT
from chart_maps.gajjala import store as ST
from tests.test_gajjala_si_poc_2026_11_28 import ledger, loader_of, mframe, steps
from tests.test_gajjala_si_track_2026_11_26 import N, NIGHT, S, day, fake_store, rdoc, utc
from tests.test_gajjala_si_track_2026_11_26 import P as PD

M = pytest.importorskip("chart_maps.gajjala.si_poc_math")
TUE = date(2026, 11, 17)
BANS = (r"\bedges?\b", r"\bbuy\w*\b", r"\bsignals?\b", r"bounc")
CASE_BANS = (r"\bNaN\b", r"\bNone\b")


@pytest.fixture(autouse=True)
def _cohort_open_for_the_test_world(monkeypatch):
    """[Ajay 11-28 cohort] This file pins the mechanics on the mid-November si_track test world, which is before
    si_poc.COHORT_START (2026-11-27); the cohort gate itself is pinned in test_gajjala_si_poc_cohort_2026_11_28.py."""
    monkeypatch.setattr(SP, "COHORT_START", "2000-01-01")


# ── builders ──────────────────────────────────────────────────────────────────────────────────────────────────────
def own_rate(k, n):
    return {"k": k, "n": n, "rate": (k / n) if n else None}


def own_arm(n=4, median=-5.8, mean=-6.1, stopped=2, horizon=1):
    return {"n": n, "median": median, "mean": mean, "wins": 1, "stopped": stopped, "horizon": horizon,
            "no_trade": 1, "no_entry": 3, "split": 0, "no_read": 0}


def read(n=8, poc=0.25, other=0.5, diff=-25.0, verdict="no_interval", ci=None, **kw):
    out = {"n": n, "names": 5, "days": 3, "poc": poc, "other": other, "diff": diff, "ci_names": ci, "ci_days": ci,
           "verdict": verdict}
    out.update(kw)
    return out


def scoreboard(**over):
    sb = {"n": 10, "names": 6, "days": 3, "days_due": 3, "days_complete": 3, "days_waiting": 0,
          "own": {"touch": {"poc": own_rate(3, 10), "mid": own_rate(6, 10), "shuf": own_rate(4, 9)},
                  "held": {"poc": own_rate(1, 2), "mid": own_rate(2, 5), "shuf": own_rate(0, 1)},
                  "arm": {"poc": own_arm(), "mid": own_arm(n=5, median=-4.7), "shuf": own_arm(n=2, median=-1.0)}},
          "reads": {"touch": {"mid": read(), "shuf": read(n=7, poc=0.3, other=0.4, diff=-10.0)},
                    "arm": {"mid": read(n=3, poc=-6.0, other=-5.0, diff=-1.0, mean_diff={"diff": -0.5}),
                            "shuf": read(n=2, poc=-2.0, other=-1.0, diff=-1.0, mean_diff={"diff": -1.5})}},
          "excluded": {"pending": 4, "unread": 1, "no_read": 2, "no_trade": 1, "split": 1, "no_profile": 3},
          "price": {"ge": {"touch": {"poc": own_rate(1, 5)}, "held": {"poc": own_rate(1, 1)},
                           "arm": {"poc": {"n": 2, "median": -1.2}}},
                    "under": {"touch": {"poc": own_rate(2, 5)}, "held": {"poc": own_rate(0, 1)},
                              "arm": {"poc": {"n": 2, "median": -12.5}}}},
          "price_split": 1.0,
          "states": {"va": {s: {"n": 2, "ret_oc": -1.5} for s in M.VA_STATES},
                     "side": {s: {"n": 3, "ret_oc": 0.7} for s in M.SIDES},
                     "result": {s: {"n": 1} for s in M.RESULTS}},
          "looks": 4, "min_clusters": 20, "interval_ok": True}
    sb.update(over)
    return sb


def touch(level=1.1, side="above", touched=True, at="11:00", result="held"):
    return {"level": level, "side": side, "touched": touched, "touch_at": at if touched else None,
            "minutes": 90 if touched else None, "result": result}


def unit(sym, d, nxt, state="ok", poc=1.1, vah=1.15, val=1.05, price=1.2, arm=None):
    d_iso, n_iso = d.isoformat(), nxt.isoformat()
    ok = state == "ok"
    return {"symbol": sym, "date": d_iso, "next": n_iso, "state": state, "price": price, "listed_before": False,
            "levels": {"poc": poc, "vah": vah, "val": val, "other_poc": 1.11, "mid": 1.1, "shuf": 1.09,
                       "donor": "ZZZ"},
            "d1": {"open": 1.15, "close": 1.12, "va": "inside", "ret_oc": -2.6, "poc": touch(poc),
                   "mid": touch(1.1), "shuf": touch(1.09), "other": touch(1.11)} if ok else None,
            "days": [{"k": 1, "date": n_iso, "state": state, "open": 1.15 if ok else None,
                      "close": 1.12 if ok else None, "va": "inside" if ok else None,
                      "poc": touch(poc) if ok else None}],
            "arm": arm or {"poc": {"state": "trade", "entry": 1.15, "exit": 1.08, "exit_day": 1,
                                   "reason": "below_level", "gross_pct": -6.1, "net_pct": -6.9},
                           "mid": {"state": "no_entry"}, "shuf": {"state": "no_entry"}}}


def put_stats(st, sb=None, units=(), through=None):
    st.set_state(SP.STATS_ID, {"scoreboard": sb if sb is not None else scoreboard(), "units": list(units),
                               "n_units": len(units), "through": through or S.isoformat(),
                               "computed_at": "2026-11-19T20:16:00+00:00", "window": "rth", "shift": 1,
                               "version": 1})


def put_cards(st, by_day: dict):
    st.set_state(SP.CARDS_ID, {"days": [{"date": d.isoformat(), "cards": [{"symbol": s, "bars": day(d)} for s in syms]}
                                        for d, syms in sorted(by_day.items(), reverse=True)], "version": 1})


def blk(st, *, session=N, span="", is_today=False, reads_by=None, lim=GC.TILE_LIMIT_DEFAULT):
    return PT.block(st, session, utc(session, "21:00"), lim=lim, span=span, is_today=is_today, in_window=False,
                    reads_by=reads_by or {}, v=None)


def world():
    """Two chart days: S (listed PD — AAA, BBB charted; CCC did not trade) and N (listed S — all pending)."""
    st = fake_store()
    units = [unit("DDD", S, N, state="pending"), unit("EEE", S, N, state="pending"),
             unit("AAA", PD, S), unit("BBB", PD, S), unit("CCC", PD, S, state="no_trade"),
             unit("AAB", TUE, PD)]
    put_stats(st, units=units)
    put_cards(st, {S: ["AAA", "BBB"], PD: ["AAB"]})
    return st


def strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            if k == "tile":
                continue                                          # chart data, not words
            yield from strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v)


def banned(texts) -> list:
    bad = []
    for t in texts:
        if any(re.search(b, t, re.I) for b in BANS) or any(re.search(b, t) for b in CASE_BANS):
            bad.append(t[:80])
    return bad


def row(b, key):
    return next(r for r in b["score_rows"] if r["key"] == key)


# ── typed copies ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_typed_ids_equal_si_poc():
    assert PT.STATS_ID == SP.STATS_ID and PT.CARDS_ID == SP.CARDS_ID


# ── the scoreboard ────────────────────────────────────────────────────────────────────────────────────────────────
def test_block_keys_and_score_rows_in_metrics_order():
    b = blk(world())
    assert tuple(b) == PT.BLOCK_KEYS
    assert [r["key"] for r in b["score_rows"]] == list(M.METRICS)
    assert [h[0] for h in b["score_heads"]] == ["what", "poc", "mid", "mid_diff", "mid_word", "shuf", "shuf_diff",
                                               "shuf_word"]
    for r in b["score_rows"]:
        assert set(r["cells"]) == {h[0] for h in b["score_heads"]}


def test_NEGATIVE_the_held_row_is_counted_not_compared():
    r = row(blk(world()), "held")
    assert r["cells"]["mid_diff"] == SIT.DASH and r["cells"]["shuf_diff"] == SIT.DASH
    assert r["cells"]["mid_word"] == "not compared" and r["cells"]["shuf_word"] == "not compared"
    assert r["verdicts"] == {"mid": None, "shuf": None}
    assert r["cells"]["poc"] == "1 of 2 · 50.0%"


def test_own_cells_come_from_own_and_diff_cells_from_reads():
    b = blk(world())
    t = row(b, "touch")["cells"]
    assert t["poc"] == "3 of 10 · 30.0%" and t["mid"] == "6 of 10 · 60.0%" and t["shuf"] == "4 of 9 · 44.4%"
    assert t["mid_diff"] == "25.0% vs 50.0% on 8 · −25.0 pts · no interval yet"
    assert t["shuf_diff"].startswith("30.0% vs 40.0% on 7 · −10.0 pts")
    a = row(b, "arm")["cells"]
    assert a["poc"] == "median −5.8% · mean −6.1% · 4 holds · 2 closed below it · 1 held to day " + str(SP.HORIZON)
    assert a["mid_diff"] == "median −6.0% vs −5.0% on 3 holds both took · −1.0 % · no interval yet · mean −0.5 %"


def test_an_interval_prints_on_names_and_days():
    sb = scoreboard()
    sb["reads"]["touch"]["mid"] = read(ci=[-30.0, -20.0], verdict="inverted")
    st = world()
    put_stats(st, sb=sb, units=[])
    t = row(blk(st), "touch")
    assert t["cells"]["mid_diff"].endswith("· names −30.0 to −20.0 · days −30.0 to −20.0")
    assert t["cells"]["mid_word"] == "inverted · 1 of 4 looks, not corrected" and t["verdicts"]["mid"] == "inverted"


def test_a_measured_word_carries_the_looks_and_moves_with_the_stored_looks():
    sb = scoreboard()
    sb["reads"]["arm"]["shuf"]["verdict"] = "measured_edge"
    st = world()
    put_stats(st, sb=sb)
    r = row(blk(st), "arm")
    assert r["cells"]["shuf_word"] == "separates · 1 of 4 looks, not corrected" and r["verdicts"]["shuf"] == "separates"
    sb["looks"] = 6
    put_stats(st, sb=sb)
    assert row(blk(st), "arm")["cells"]["shuf_word"] == "separates · 1 of 6 looks, not corrected"


def test_too_small_and_null_words():
    sb = scoreboard()
    sb["reads"]["touch"]["shuf"]["verdict"] = "no_signal"
    st = world()
    put_stats(st, sb=sb)
    r = row(blk(st), "touch")
    assert r["cells"]["mid_word"] == SIT.WORDS["too_few"] and r["verdicts"]["mid"] == "too_small"
    assert r["cells"]["shuf_word"] == "null" and r["verdicts"]["shuf"] == "null"


def test_the_printed_floor_is_the_stored_min_clusters():
    st = world()
    put_stats(st, sb=scoreboard(min_clusters=7))
    t = blk(st)["looks_text"]
    assert "at least 7 names and 7 days" in t and t.startswith("4 comparisons are read — 2 measures against 2")
    put_stats(st, sb=scoreboard(min_clusters=None))
    assert "A read needs" not in blk(st)["looks_text"]


def test_days_waiting_in_the_summary_and_NEGATIVE_zero_prints_nothing():
    st = world()
    put_stats(st, sb=scoreboard(days_waiting=2))
    assert blk(st)["summary_text"] == "🎯 10 name-days · 6 names · 3 days · 2 days waiting"
    put_stats(st, sb=scoreboard(days_waiting=0))
    assert blk(st)["summary_text"] == "🎯 10 name-days · 6 names · 3 days" and "waiting" not in blk(st)["summary_text"]


def test_split_text_and_excluded_text_read_the_stored_counts():
    b = blk(world())
    assert "At $1.00 and over: touched 1 of 5 · 20.0%" in b["split_text"] and "hold median −12.5%" in b["split_text"]
    assert b["excluded_text"] == ("Not in the numbers: 4 pending · 1 not read yet · 2 never read · 3 no profile · "
                                  "1 split · 1 did not trade")


# ── the state table [C3] ──────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_result_rows_carry_no_return_va_and_side_rows_do():
    rows = blk(world())["state_rows"]
    res = [r for r in rows if r["key"].startswith("result:")]
    assert len(res) == len(M.RESULTS) and all(r["cells"]["ret_oc"] == SIT.DASH for r in res)
    va = [r for r in rows if r["key"].startswith(("va:", "side:"))]
    assert len(va) == len(M.VA_STATES) + len(M.SIDES)
    assert all(r["cells"]["ret_oc"] != SIT.DASH and "before costs" in r["cells"]["ret_oc"] for r in va)


# ── served words [C10] ────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_no_served_string_carries_a_banned_word():
    st = world()
    b = blk(st)
    b_live = blk(st, session=N, is_today=True, reads_by={"DDD": rdoc("DDD", N, day(N))})
    assert banned(strings(b)) == [] and banned(strings(b_live)) == []
    assert banned(strings(PT.empty_block())) == [] and banned([PT.FAULT_TEXT]) == []


def test_the_matcher_passes_ledger_and_trips_on_edge():
    assert banned(["🏁 ledger", "acknowledged"]) == []
    for t in ("an edge", "edges", "a buyer", "signal", "a b" + "ounce", "NaN", "None"):
        assert banned([t]), t


# ── NaN / empty / faults ──────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_a_nan_in_the_stored_stats_never_reaches_json():
    nan = float("nan")
    sb = scoreboard(n=nan)
    sb["own"]["touch"]["poc"]["rate"] = nan
    sb["reads"]["arm"]["mid"]["diff"] = nan
    sb["states"]["va"]["above"]["ret_oc"] = nan
    u = unit("AAA", PD, S, price=nan, poc=1.1)
    u["levels"]["vah"] = nan
    st = fake_store()
    put_stats(st, sb=sb, units=[u])
    put_cards(st, {S: ["AAA"]})
    b = blk(st)
    json.dumps(b, allow_nan=False)
    assert banned(strings(b)) == []


def test_nothing_on_file_is_the_empty_block_with_no_clock_string():
    b = blk(fake_store())
    assert tuple(b) == PT.BLOCK_KEYS and b["cards"] == [] and b["score_rows"] == [] and b["n"] == 0
    assert b["summary_text"] == PT.EMPTY_SUMMARY and b["empty_text"]
    assert not re.search(r"\d{4}-\d{2}-\d{2}T\d", json.dumps(b))


def test_NEGATIVE_a_stats_read_fault_raises():
    st = world()
    st.coll(ST.STATE).fail_ids[SP.STATS_ID] = 1
    with pytest.raises(SIT.ReadFault):
        blk(st)


def test_NEGATIVE_a_cards_read_fault_serves_no_cards_and_a_faults_line():
    st = world()
    st.coll(ST.STATE).fail_ids[SP.CARDS_ID] = 1
    b = blk(st)
    assert b["cards"] == [] and b["card_days"] == [] and b["faults_text"] == PT.FAULTS_TEXT
    assert b["score_rows"] and b["days"]


# ── the cards [C2] ────────────────────────────────────────────────────────────────────────────────────────────────
def test_THE_CRITICS_TEST_newest_listing_day_all_pending_the_older_chart_day_is_the_default_with_bars():
    b = blk(world(), session=N)
    assert b["card_day"] == S.isoformat()
    assert b["cards"] and b["cards"][0]["tile"]["bars"]
    assert [d["key"] for d in b["card_days"]] == [S.isoformat(), PD.isoformat()]
    assert [d["on"] for d in b["card_days"]] == [True, False]


def test_span_an_older_served_key_picks_that_day_and_on_moves():
    b = blk(world(), span=PD.isoformat())
    assert b["card_day"] == PD.isoformat() and [c["symbol"] for c in b["cards"]] == ["AAB"]
    assert [d["on"] for d in b["card_days"]] == [False, True]


@pytest.mark.parametrize("span", ["5d", "junk", "2026-10-01", "", None, 7])
def test_NEGATIVE_an_unknown_span_is_the_default_day(span):
    assert blk(world(), span=span)["card_day"] == S.isoformat()


def test_NEGATIVE_a_unit_without_bars_is_never_a_card_and_is_named_by_reason():
    st = world()
    b = blk(st)
    assert [c["symbol"] for c in b["cards"]] == ["AAA", "BBB"]
    assert b["rest_text"] == "No chart: CCC did not trade"
    sb_units = SIT.state_read(st, SP.STATS_ID)["units"] + [unit("SSS", PD, S, state="split"),
                                                           unit("UUU", PD, S, state="unread"),
                                                           unit("NNN", PD, S, state="no_read"),
                                                           unit("KKK", PD, S)]
    put_stats(st, units=sb_units)
    rest = blk(st)["rest_text"]
    assert rest == ("No chart: CCC did not trade · SSS split — not compared · KKK chart not kept · 1 not read yet · "
                    "1 never read")


def test_NEGATIVE_every_unit_charted_rest_text_is_none():
    st = fake_store()
    put_stats(st, units=[unit("AAA", PD, S), unit("BBB", PD, S)])
    put_cards(st, {S: ["AAA", "BBB"]})
    b = blk(st)
    assert b["rest_text"] is None and len(b["cards"]) == 2 and b["shown_text"] is None


def test_NEGATIVE_a_split_unit_with_bars_and_levels_is_never_a_card_and_joins_the_rest_line():
    st = fake_store()
    put_stats(st, units=[unit("AAA", PD, S), unit("SSS", PD, S, state="split", poc=5.4494, vah=6.0079, val=4.9608)])
    put_cards(st, {S: ["AAA", "SSS"]})
    b = blk(st)
    assert [c["symbol"] for c in b["cards"]] == ["AAA"]
    assert b["rest_text"] == "No chart: SSS split — not compared"
    assert b["card_days"][0]["n"] == 1
    assert not any("5.4494" in c["head_text"] for c in b["cards"])


def test_NEGATIVE_a_day_of_only_split_units_has_no_cards_and_names_both():
    st = fake_store()
    put_stats(st, units=[unit("SSA", PD, S, state="split"), unit("SSB", PD, S, state="split")])
    put_cards(st, {S: ["SSA", "SSB"]})
    b = blk(st)
    assert b["cards"] == [] and b["card_day"] == S.isoformat() and b["card_days"][0]["n"] == 0
    assert b["rest_text"] == "No chart: SSA, SSB split — not compared"
    assert b["shown_text"] is None


def test_the_lim_cut_and_shown_text_on_a_27_unit_day():
    st = fake_store()
    syms = ["A%02d" % i for i in range(27)]
    put_stats(st, units=[unit(s, PD, S) for s in syms])
    put_cards(st, {S: syms})
    b = blk(st, lim=24)
    assert len(b["cards"]) == 24 and [c["symbol"] for c in b["cards"]] == syms[:24]
    assert b["shown_text"] == ("Showing the first 24 of 27 charts for %s — every name-day is counted above."
                               % SIT._day_label(S.isoformat()))
    assert "in the table" not in b["shown_text"]                # the table may be cut — the line never claims it
    assert b["card_days"][0]["n"] == 27
    assert sum(len(d["rows"]) for d in b["days"]) == 27


def test_three_lines_tones_and_labels_carry_the_level_day():
    c = blk(world())["cards"][0]
    assert tuple(c) == PT.CARD_KEYS
    lines = c["tile"]["lines"]
    mm = PD.isoformat()[5:]
    assert [ln["tone"] for ln in lines] == ["poc", "va", "va"]
    assert [ln["label"] for ln in lines] == ["POC %s 1.1" % mm, "VAH %s 1.15" % mm, "VAL %s 1.05" % mm]
    assert c["head_text"] == "POC 1.1 · value area 1.05–1.15 · from %s" % SIT._day_label(PD.isoformat())
    assert c["tile"]["tf"] == "5m" and c["tile"]["markers"] == [] and c["live"] is False
    assert [ch["key"] for ch in c["chips"]] == ["va", "touch", "result"]
    assert c["chips"][1]["text"] == "touched POC 11:00" and c["chips"][2]["text"] == "closed at or above — held"
    assert c["arm_text"] == "Hold from the D+1 open 1.15: out D+1 at 1.08 · −6.9% after costs (closed under the POC)"
    assert c["days"][0] == {"label": "D+1 %s" % S.isoformat()[5:],
                            "text": "opened 1.15 · closed 1.12 · touched POC 11:00"}


def test_the_axis_is_card_axis():
    from chart_maps.gajjala import tab as GT
    c = blk(world())["cards"][0]
    assert c["tile"]["axis"] == GT.card_axis({"tf": "5m", "bars": day(S)}, None, sym="AAA")
    assert c["href"] == GT.chart_href("AAA", "5m") == c["tile"]["href"]


def test_NEGATIVE_a_no_profile_unit_has_no_card_no_rest_word_and_no_table_row():
    st = fake_store()
    put_stats(st, units=[unit("AAA", PD, S), unit("ZZP", PD, S, state="no_profile")])
    put_cards(st, {S: ["AAA", "ZZP"]})
    b = blk(st)
    assert [c["symbol"] for c in b["cards"]] == ["AAA"] and b["rest_text"] is None
    assert "ZZP" not in json.dumps(b["days"])


def test_the_live_day_rules():
    st = world()
    rb = {"DDD": rdoc("DDD", N, day(N))}
    b = blk(st, session=N, is_today=True, reads_by=rb)
    assert b["card_days"][0]["key"] == N.isoformat() and b["card_days"][0]["live"] is True
    assert b["card_day"] == S.isoformat()                        # NOT the default while a recorded day exists
    lv = blk(st, session=N, is_today=True, reads_by=rb, span=N.isoformat())
    assert [c["symbol"] for c in lv["cards"]] == ["DDD"] and lv["cards"][0]["live"] is True
    assert lv["cards"][0]["live_text"] == "so far today — counted after tonight's %s ET record" % GC.LEDGER_GRADE_AT_ET
    assert lv["rest_text"] == "No chart: 1 not on today's board yet"
    for kw in ({"is_today": False, "reads_by": rb}, {"is_today": True, "reads_by": {}}):
        assert all(not d["live"] for d in blk(st, session=N, **kw)["card_days"])
    assert all(not d["live"] for d in blk(st, session=S, is_today=True, reads_by=rb)["card_days"])


def test_NEGATIVE_a_raising_live_read_joins_the_rest_line(monkeypatch):
    from chart_maps.gajjala import tab as GT
    st = world()
    monkeypatch.setattr(GT, "_tile_frame", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("bad doc")))
    b = blk(st, session=N, is_today=True, reads_by={"DDD": rdoc("DDD", N, day(N))}, span=N.isoformat())
    assert b["cards"] == [] and "DDD chart not read" in b["rest_text"]


def test_NEGATIVE_tonights_cards_landed_but_not_the_stats_one_button_and_the_recorded_bars_draw():
    st = world()
    put_cards(st, {N: ["DDD", "EEE"], S: ["AAA", "BBB"], PD: ["AAB"]})   # cards written, stats still say pending
    rb = {"DDD": rdoc("DDD", N, day(N))}
    for span in ("", N.isoformat()):
        b = blk(st, session=N, is_today=True, reads_by=rb, span=span)
        keys = [d["key"] for d in b["card_days"]]
        assert keys == [N.isoformat(), S.isoformat(), PD.isoformat()] and len(set(keys)) == len(keys)
        assert all(not d["live"] for d in b["card_days"])
        assert sum(d["on"] for d in b["card_days"]) == 1 and b["card_day"] == N.isoformat()
        assert [c["symbol"] for c in b["cards"]] == ["DDD", "EEE"]
        assert all(c["live"] is False for c in b["cards"])
        assert "not on today's board yet" not in (b["rest_text"] or "")
    assert blk(st, session=N, is_today=True, reads_by=rb)["card_days"][0]["n"] == 2


def test_no_recorded_day_falls_to_the_live_day_and_none_is_none():
    st = fake_store()
    put_stats(st, units=[unit("DDD", S, N, state="pending")])
    b = blk(st, session=N, is_today=True, reads_by={"DDD": rdoc("DDD", N, day(N))})
    assert b["card_day"] == N.isoformat() and b["cards"][0]["live"] is True
    b2 = blk(st, session=N)
    assert b2["card_day"] is None and b2["cards"] == [] and b2["card_days"] == []


def test_the_unit_table_every_unit_newest_listing_day_first():
    b = blk(world())
    assert [d["date"] for d in b["days"]] == [S.isoformat(), PD.isoformat(), TUE.isoformat()]
    first = b["days"][1]["rows"]
    assert [r["symbol"] for r in first] == ["AAA", "BBB", "CCC"]
    assert first[2]["cells"]["touch"] == "did not trade" and first[0]["cells"]["touch"] == "11:00"
    assert set(first[0]["cells"]) == {h[0] for h in b["heads"]}


# ── every number moves with its constant ──────────────────────────────────────────────────────────────────────────
def test_printed_numbers_move_with_their_constants(monkeypatch):
    st = world()
    monkeypatch.setattr(GC, "LEDGER_GRADE_AT_ET", "21:45")
    monkeypatch.setattr(GC, "DIVERGENCE_COST_BPS", 0.002)
    monkeypatch.setattr(GC, "DIVERGENCE_SLIP_USD", 0.02)
    b = blk(st)
    assert b["asof_text"] == "recorded nightly at 21:45 ET · through %s" % S.isoformat()
    assert "20 bps + $0.02 a share" in b["arm_text"] and "21:45 ET" in b["rule_text"]
    from orderflow import tape as TP
    monkeypatch.setattr(TP, "PROFILE_BUCKETS", 50)
    assert "50 price buckets" in blk(st)["window_text"]
    monkeypatch.setattr(SP, "HORIZON", 3)
    assert "close of day 3" in blk(st)["arm_text"]


def test_the_fold_words_say_what_the_spec_says():
    b = blk(world())
    assert "UNMEASURED" in b["title"] and "Create a new tab for POC" in b["ask_text"]
    assert b["held_text"].startswith("The touch-and-close row is counted, not compared.")
    assert "no stop" in b["stop_text"]
    for w in ("DROPPED, not counted as a loss", "reverse splits", "one market regime", "5-minute bars",
              "not Gajjala's rule", "UNMEASURED", "Not advice", "last close on file"):
        assert w.lower() in b["honesty"].lower(), w


# ── ONE integration test: fill_night → write_stats → block ────────────────────────────────────────────────────────
def test_integration_fill_night_write_stats_block_hand_computed():
    from chart_maps.gajjala import divergence as DV
    st = fake_store()
    ledger(st, {PD: [{"symbol": "AAA"}, {"symbol": "BBB", "outcome_state": "no_bars"}]})
    pd_px = steps([("04:00", 1.05), ("09:30", 1.00), ("10:00", 1.10), ("15:00", 1.20), ("16:00", 1.25)])
    s_px = steps([("04:00", 1.15), ("09:30", 1.15), ("11:02", 1.05), ("12:03", 1.08), ("16:00", 1.08)])
    import pandas as pd
    frames = {("AAA", PD.isoformat()): mframe(PD, pd_px), ("AAA", S.isoformat()): mframe(S, s_px),
              ("BBB", PD.isoformat()): pd.DataFrame(), ("BBB", S.isoformat()): pd.DataFrame()}
    res = SP.fill_night(st, NIGHT, load_1m=loader_of(frames), split_lookup=lambda s, lo, hi: False)
    assert res["faults"] == [] and SP.write_cards(st, res["_charts"], NIGHT) == 1
    SP.write_stats(st, NIGHT)
    b = PT.block(st, S, NIGHT, lim=24, span="", is_today=False, in_window=False, reads_by={}, v=None)
    poc = SP.profile_of(SP.windows_of(mframe(PD, pd_px), PD)["rth"])["poc"]
    assert 1.05 < poc < 1.15                                      # the heavy 1.10 block holds the POC
    # by hand: S opens 1.15 (above), the 11:00 bar trades 1.15 → 1.05 (a touch), closes 1.08 (< POC) → lost;
    # the hold enters at 1.15 and exits at the day-1 close 1.08, below the level.
    net = DV.net_pct(1.08, 1.15)
    t, h, a = (row(b, k)["cells"] for k in ("touch", "held", "arm"))
    assert t["poc"] == "1 of 1 · 100.0%" and h["poc"] == "0 of 1 · 0.0%"
    assert a["poc"].startswith("median %s · mean %s · 1 holds · 1 closed below it" % (
        SIT._signed(net, "%"), SIT._signed(net, "%")))
    assert b["summary_text"] == "🎯 1 name-days · 1 names · 1 days"
    rows = [r["symbol"] for d in b["days"] for r in d["rows"]]
    assert rows == ["AAA"]                                        # BBB never traded: no profile, no row
    assert b["card_day"] == S.isoformat() and [c["symbol"] for c in b["cards"]] == ["AAA"]
    c = b["cards"][0]
    assert c["chips"][1]["text"] == "touched POC 11:00" and c["chips"][2]["text"] == "closed below — lost"
    assert c["tile"]["lines"][0]["price"] == poc and c["tile"]["bars"]
    assert b["rest_text"] is None


# ── the cut unit table (refix 2026-11-28: the stats doc keeps the newest SIT.ROWS_MAX units) ─────────────────────────
EXC = "Not in the numbers: 4 pending · 1 not read yet · 2 never read · 3 no profile · 1 split · 1 did not trade"


def put_rows(st, units, n_rows):
    st.set_state(SP.STATS_ID, {"scoreboard": scoreboard(), "units": list(units), "n_units": n_rows,
                               "n_rows": n_rows, "through": S.isoformat(), "computed_at": "2026-11-19T20:16:00+00:00",
                               "window": "rth", "shift": 1, "version": 1})


def test_a_cut_table_says_newest_k_of_m_beside_the_counts():
    st = fake_store()
    put_rows(st, [unit("AAA", S, N), unit("BBB", S, N), unit("CCC", PD, S)], n_rows=612)
    b = blk(st)
    assert sum(len(d["rows"]) for d in b["days"]) == 3
    assert b["excluded_text"] == EXC + ". The table holds the newest 3 of 612 name-days."
    assert "newest" not in (b["shown_text"] or "") and banned(strings(b)) == []


def test_the_cut_line_moves_with_the_stored_count_and_the_rows_served():
    st = fake_store()
    put_rows(st, [unit("AAA", S, N)], n_rows=2)
    assert blk(st)["excluded_text"].endswith("newest 1 of 2 name-days.")
    put_rows(st, [unit("AAA", S, N), unit("BBB", S, N)], n_rows=401)
    assert blk(st)["excluded_text"].endswith("newest 2 of 401 name-days.")


def test_NEGATIVE_an_uncut_table_prints_no_cut_line():
    st = fake_store()
    put_rows(st, [unit("AAA", S, N), unit("BBB", S, N)], n_rows=2)
    assert blk(st)["excluded_text"] == EXC


def test_NEGATIVE_no_or_junk_n_rows_on_file_prints_no_cut_line():
    st = fake_store()
    put_stats(st, units=[unit("AAA", S, N)])                     # an older doc: no n_rows key
    assert blk(st)["excluded_text"] == EXC
    for junk in (None, "lots", float("nan"), True, -3):
        put_rows(st, [unit("AAA", S, N)], n_rows=junk)
        b = blk(st)
        assert b["excluded_text"] == EXC, junk
        json.dumps(b, allow_nan=False)


def test_NEGATIVE_the_cut_line_counts_served_rows_not_no_profile_units():
    st = fake_store()
    put_rows(st, [unit("AAA", S, N), unit("ZZZ", S, N, state="no_profile")], n_rows=5)
    assert blk(st)["excluded_text"].endswith("newest 1 of 5 name-days.")


def test_table_cut_text_unit():
    days = [{"rows": [1, 2]}, {"rows": [3]}, "junk", {"rows": None}]
    assert PT.table_cut_text(days, 9) == ". The table holds the newest 3 of 9 name-days."
    assert PT.table_cut_text(days, 3) is None and PT.table_cut_text(days, 2) is None
    assert PT.table_cut_text([], None) is None and PT.table_cut_text(None, 4) == (
        ". The table holds the newest 0 of 4 name-days.")
