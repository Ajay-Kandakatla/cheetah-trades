"""🎯 POC tracker — the cohort starts on Fri 2026-11-27 and grows every night (2026-11-28, [Ajay 11-28 cohort]).
Negatives first.

Ajay 2026-11-28, verbatim, after asking for the POC tab: "actually run them on todays added stocks and keep them adding
to this.." · "That you dynamically add everyday". Sat 11-28 was closed, so "today's" = the latest session, Fri 11-27.

Pins: si_poc.COHORT_START; a 🏁 row dated before it (11-26, and the real session before it, Wed 11-25) is never a
tracked name, a fact, a unit, a card, a table row or a stats row; an 11-27 row is; a 🏁 day after it (Tue 12-01) joins
on its own night with no manual step (record_night only); the scoreboard counts only cohort name-days; the ⓘ fold
says so; the script walks the cohort only. Hermetic: the si_track test world (fake gajjala store). Not advice.
"""
from __future__ import annotations

import inspect
import json
from datetime import date

import pytest

from chart_maps.gajjala import si_poc as SP
from chart_maps.gajjala import si_poc_tab as PT
from chart_maps.gajjala import si_track as SIT
from chart_maps.gajjala import store as ST
from scripts import gajjala_si_poc_backfill as BF
from tests.test_gajjala_si_poc_2026_11_28 import frames_for, ledger, loader_of, stub_math  # noqa: F401 — the fixture
from tests.test_gajjala_si_poc_tab_2026_11_28 import put_cards, put_stats, scoreboard, unit
from tests.test_gajjala_si_track_2026_11_26 import fake_store, utc

WED, THU, FRI, MON, TUE, WED2 = (date(2026, 11, 25), date(2026, 11, 26), date(2026, 11, 27), date(2026, 11, 30),
                                 date(2026, 12, 1), date(2026, 12, 2))
DAYS = [WED, FRI, MON, TUE, WED2]
SYMS = ["OLDW", "OLDT", "NEWF", "NEXT"]
HIS = ("actually run them on todays added stocks and keep them adding to this..", "That you dynamically add everyday")


def night(d):
    return utc(d, "21:00")


def world():
    """🏁: Wed 11-25 OLDW · Thu 11-26 OLDT (planted — a holiday, the ask names it) · Fri 11-27 NEWF."""
    st = fake_store()
    ledger(st, {WED: [{"symbol": "OLDW"}], THU: [{"symbol": "OLDT"}], FRI: [{"symbol": "NEWF"}]})
    return st


def frames():
    return frames_for(SYMS, DAYS)


def no_split(s, lo, hi):
    return False


# ── the constant ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_constant_is_pinned_with_his_words_and_the_tag():
    assert SP.COHORT_START == "2026-11-27" and date.fromisoformat(SP.COHORT_START).weekday() == 4   # a Friday
    assert SIT._is_market_day(date.fromisoformat(SP.COHORT_START))
    src = inspect.getsource(SP)
    at = src.index('COHORT_START = "2026-11-27"')
    head = src[src.rindex("[Ajay 11-28 cohort]", 0, at):at]
    flat = " ".join(x.lstrip("# ").strip() for x in head.splitlines())
    assert all(w in flat for w in HIS), flat
    assert "COHORT_START" in SP.__all__ and "in_cohort" in SP.__all__


def test_in_cohort_and_NEGATIVES():
    assert SP.in_cohort("2026-11-27") and SP.in_cohort(FRI) and SP.in_cohort("2026-12-01")
    for x in ("2026-11-26", THU, "2026-11-25", "2026-11-12", None, "", "junk", 7):
        assert not SP.in_cohort(x), x
    assert SP.cohort_dates(["2026-11-12", "2026-11-26", "2026-12-01", "2026-11-27", 3]) == ["2026-11-27", "2026-12-01"]


def test_NEGATIVE_a_row_dated_before_the_cohort_inside_a_cohort_doc_is_dropped():
    st = world()
    st.set_state(SIT.STATE_FMT.format(date=FRI.isoformat()),
                 {"date": FRI.isoformat(), "rows": [{"symbol": "NEWF", "date": FRI.isoformat()},
                                                    {"symbol": "ODD", "date": THU.isoformat()}, "junk"]})
    assert [r["symbol"] for r in SP.cohort_rows(st)] == ["NEWF"]


def test_NEGATIVE_cohort_rows_on_a_faulted_session_read_raises():
    st = world()
    st.coll(ST.STATE).fail_ids[SIT.STATE_FMT.format(date=FRI.isoformat())] = 1
    with pytest.raises(SIT.ReadFault):
        SP.cohort_rows(st)


# ── who is tracked ────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_a_row_before_the_cohort_is_never_a_tracked_name_and_an_11_27_row_is():
    st = world()
    assert SP.tracked(st, MON) == ["NEWF"]                        # OLDW (Wed, inside the 5-session span) is out
    assert SP.tracked(st, FRI) == ["NEWF"]
    assert SP.tracked(st, WED) == []                              # the 11-25 listing day itself tracks nobody


def test_the_negative_bites_with_the_gate_open(monkeypatch):
    st = world()
    monkeypatch.setattr(SP, "COHORT_START", "2000-01-01")
    assert SP.tracked(st, MON) == ["NEWF", "OLDW"]


def test_fact_days_start_at_the_cohort_and_NEGATIVE_no_cohort_day_walks_nothing():
    assert SP.fact_days(["2026-11-25", "2026-11-26", "2026-11-27"], night(TUE)) == ["2026-11-27", "2026-11-30",
                                                                                     "2026-12-01"]
    assert SP.fact_days(["2026-11-12", "2026-11-25", "2026-11-26"], night(TUE)) == []


def test_NEGATIVE_the_night_never_loads_or_writes_a_fact_for_a_pre_cohort_name():
    st = world()
    calls: list = []
    res = SP.fill_night(st, night(MON), load_1m=loader_of(frames(), calls), split_lookup=no_split)
    assert res["faults"] == []
    assert {s for s, _d in calls} == {"NEWF"}
    for d in (WED, FRI, MON):
        facts = (st.get_state(SP.STATE_FMT.format(date=d.isoformat())) or {}).get("facts") or []
        assert {f["symbol"] for f in facts} <= {"NEWF"}, d
    assert set(res["_built"]) == {FRI.isoformat(), MON.isoformat()}
    assert [k for k in res["_charts"]] == [(MON.isoformat(), "NEWF")]  # NEGATIVE: no 11-25 → 11-27 card for OLDW


# ── the stats ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_write_stats_hands_the_math_only_cohort_rows_and_listing_days(stub_math):
    st = world()
    doc = SP.write_stats(st, night(TUE), write=False)
    seen = stub_math["units"]
    assert {r["date"] for r in seen["rows"]} == {FRI.isoformat()} and [r["symbol"] for r in seen["rows"]] == ["NEWF"]
    assert set(seen["after"]) == {FRI.isoformat()}
    assert min(seen["facts"]) == FRI.isoformat() and doc["through"] == FRI.isoformat()


def _real_stats(st, now):
    pytest.importorskip("chart_maps.gajjala.si_poc_math")
    res = SP.fill_night(st, now, load_1m=loader_of(frames()), split_lookup=no_split,
                        sessions=[WED, FRI, MON, TUE])
    assert res["faults"] == []
    return SP.write_stats(st, now, write=False)


def test_scoreboard_n_counts_only_cohort_name_days_and_NEGATIVE_no_unit_before_it():
    st = world()
    doc = _real_stats(st, night(TUE))
    assert {u["date"] for u in doc["units"]} == {FRI.isoformat()} and doc["n_units"] == 1
    assert [u["symbol"] for u in doc["units"]] == ["NEWF"]
    assert doc["scoreboard"]["n"] == 1 and doc["scoreboard"]["days"] == 1


def test_the_scoreboard_negative_bites_with_the_gate_open(monkeypatch):
    st = world()
    monkeypatch.setattr(SP, "COHORT_START", "2000-01-01")
    doc = _real_stats(st, night(TUE))
    assert {u["date"] for u in doc["units"]} >= {WED.isoformat(), FRI.isoformat()} and doc["n_units"] == 3


# ── a new 🏁 day joins on its own night ─────────────────────────────────────────────────────────────────────────────
def test_a_new_ledger_day_after_11_27_joins_the_cohort_with_no_manual_step(stub_math):
    st = world()
    calls: list = []
    seams = dict(load_1m=loader_of(frames(), calls), split_lookup=no_split)
    first = SP.record_night(night(MON), store=st, **seams)
    assert first["stats"] is True and "NEXT" not in {s for s, _d in calls}
    # the 🏁 nightly (si_track) lists Tue 12-01's 🩳 names — the POC tracker is not touched
    ledger(st, {WED: [{"symbol": "OLDW"}], THU: [{"symbol": "OLDT"}], FRI: [{"symbol": "NEWF"}],
                TUE: [{"symbol": "NEXT"}]})
    second = SP.record_night(night(TUE), store=st, **seams)
    assert second["stats"] is True and TUE.isoformat() in second["sessions"]
    facts = st.get_state(SP.STATE_FMT.format(date=TUE.isoformat()))["facts"]
    assert {f["symbol"] for f in facts} == {"NEWF", "NEXT"}
    assert sorted({r["date"] for r in stub_math["units"]["rows"]}) == [FRI.isoformat(), TUE.isoformat()]
    assert SP.tracked(st, WED2) == ["NEWF", "NEXT"]
    assert {s for s, _d in calls} == {"NEWF", "NEXT"}              # NEGATIVE: OLDW / OLDT never asked for


def test_a_re_listed_name_on_a_later_day_is_a_new_name_day(stub_math):
    st = fake_store()
    ledger(st, {FRI: [{"symbol": "NEWF"}], TUE: [{"symbol": "NEWF"}]})
    SP.write_stats(st, night(TUE), write=False)
    assert sorted((r["date"], r["symbol"]) for r in stub_math["units"]["rows"]) == [
        (FRI.isoformat(), "NEWF"), (TUE.isoformat(), "NEWF")]


# ── the tab ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _blk(st, session=TUE):
    return PT.block(st, session, night(session), lim=24, span="", is_today=False, in_window=False, reads_by={}, v=None)


def test_NEGATIVE_a_pre_cohort_unit_or_card_day_is_never_served():
    st = fake_store()
    put_stats(st, units=[unit("OLDW", WED, FRI), unit("OLDT", THU, FRI), unit("NEWF", FRI, MON)],
              through=FRI.isoformat())
    put_cards(st, {FRI: ["OLDW"], MON: ["NEWF"]})
    b = _blk(st)
    assert [d["date"] for d in b["days"]] == [FRI.isoformat()]
    assert [r["symbol"] for d in b["days"] for r in d["rows"]] == ["NEWF"]
    assert [d["key"] for d in b["card_days"]] == [MON.isoformat()] and b["card_day"] == MON.isoformat()
    assert [c["symbol"] for c in b["cards"]] == ["NEWF"]
    assert _blk_span(st, FRI.isoformat())["card_day"] == MON.isoformat()   # NEGATIVE: a pre-cohort day is no pick


def _blk_span(st, span):
    return PT.block(st, TUE, night(TUE), lim=24, span=span, is_today=False, in_window=False, reads_by={}, v=None)


def test_the_fold_says_when_tracking_started_that_it_grows_nightly_and_the_minimums():
    st = fake_store()
    put_stats(st, sb=scoreboard(min_clusters=20))
    t = _blk(st)["looks_text"]
    assert "Tracking started with Fri 11-27's 🩳 names; each nightly record adds that session's 🩳 names." in t
    assert "at least 20 names and 20 days needed on each side" in t
    assert "“%s” for weeks" % SIT.WORDS["too_few"] in t


def test_NEGATIVE_the_fold_date_moves_with_the_constant_and_no_minimum_on_file_prints_none(monkeypatch):
    st = fake_store()
    put_stats(st, sb=scoreboard(min_clusters=None))
    monkeypatch.setattr(SP, "COHORT_START", "2026-12-01")
    t = _blk(st)["looks_text"]
    assert "Tracking started with Tue 12-01's 🩳 names" in t and "Fri 11-27" not in t
    assert "for weeks" not in t and "names and" not in t


# ── the script ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_the_script_sessions_and_plan_never_walk_a_pre_cohort_day():
    st = world()
    isos = BF.sessions(st, night(MON), start="2026-11-20")
    assert isos == [FRI.isoformat(), MON.isoformat()]
    p = BF.plan(st, night(MON), isos=isos, cap=100)
    assert [x["session"] for x in p["sessions"]] == isos and p["wanted"] == 2       # NEWF on 11-27 and 11-30


def test_NEGATIVE_the_rounding_check_reads_only_cohort_rows():
    st = world()
    asked: list = []

    def load(sym, d):
        asked.append((sym, d.isoformat()))
        return None
    out = SP.rounding_check(st, load=load)
    assert out["rows"] == 1 and asked == [("NEWF", FRI.isoformat())]
    assert SP.rounding_check(st, lo="2026-11-01", hi="2026-11-26", load=load)["rows"] == 0


def test_NEGATIVE_the_stats_only_form_counts_only_the_cohort(stub_math, capsys):
    st = world()
    assert BF.stats_only(st, night(TUE), window=SP.PRIMARY_WINDOW, shift=SP.SHUFFLE_SHIFT, write=False) == 0
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["through"] == FRI.isoformat() and out["stored"] is False
    assert [r["symbol"] for r in stub_math["units"]["rows"]] == ["NEWF"]
    assert not st.get_state(SP.STATS_ID)

