"""🎯 POC tracker — the backfill script's four forms (2026-11-28, SPEC sipoc rev 2 §4.2, WP be-track). Negatives first.

Ajay 2026-11-28: "Create a new tab for POC and track it please.. Just to check if POC is actually working out... Track
them on the SI tab stocks only.."

Hermetic: the fake gajjala store, injected 1-minute / split / cache seams. Not advice.
"""
from __future__ import annotations

import json

import pytest

from chart_maps.gajjala import si_poc as SP
from chart_maps.gajjala import si_track as SIT
from chart_maps.gajjala import store as ST
from scripts import gajjala_si_poc_backfill as BF
from tests.test_gajjala_si_poc_2026_11_28 import (dollar_frame, fail_write, frames_for, ledger, loader_of,
                                                   stub_math, sub_dollar_frame)
from tests.test_gajjala_si_track_2026_11_26 import NIGHT, S, fake_store, utc
from tests.test_gajjala_si_track_2026_11_26 import P as PD


@pytest.fixture(autouse=True)
def _cohort_open_for_the_test_world(monkeypatch):
    """[Ajay 11-28 cohort] This file pins the mechanics on the mid-November si_track test world, which is before
    si_poc.COHORT_START (2026-11-27); the cohort gate itself is pinned in test_gajjala_si_poc_cohort_2026_11_28.py."""
    monkeypatch.setattr(SP, "COHORT_START", "2000-01-01")

_ = stub_math                                                     # the fixture, imported for the tests below


def world():
    st = fake_store()
    ledger(st, {PD: [{"symbol": "AAA"}, {"symbol": "BBB"}]})
    return st, frames_for(["AAA", "BBB"], [PD, S])


def never(*a, **k):
    raise AssertionError("the 1-minute loader was called")


def run(capsys, argv, st, now=NIGHT, **kw):
    code = BF.main(argv, store=st, now=now, **kw)
    lines = [json.loads(x) for x in capsys.readouterr().out.strip().splitlines() if x.startswith("{")]
    return code, lines


def facts_written(st) -> list:
    return [k for k in st.coll(ST.STATE).docs if str(k).startswith("si_poc")]


def test_NEGATIVE_plan_writes_nothing_and_calls_no_loader(capsys):
    st, _fr = world()
    ops = list(st.coll(ST.STATE).ops)
    code, lines = run(capsys, ["--plan"], st, load_1m=never, split_lookup=never)
    assert code == 0 and st.coll(ST.STATE).ops == ops and facts_written(st) == []
    p = lines[-1]
    assert [x["session"] for x in p["sessions"]] == [PD.isoformat(), S.isoformat()]
    assert p["wanted"] == 4 and p["bound"] == 4 * 3 + 2 and p["cap"] == SIT.MAX_LOADS and p["over_cap"] is False
    assert all(set(x) == {"session", "tracked", "terminal", "wanted"} for x in p["sessions"])


def test_plan_bound_vs_max_loads(capsys):
    st, _fr = world()
    code, lines = run(capsys, ["--plan", "--max-loads", "5"], st, load_1m=never)
    assert code == 0 and lines[-1]["cap"] == 5 and lines[-1]["over_cap"] is True


def test_NEGATIVE_no_max_loads_exits_2(capsys):
    st, _fr = world()
    assert run(capsys, [], st, load_1m=never)[0] == 2
    assert run(capsys, ["--max-loads", "0"], st, load_1m=never)[0] == 2
    assert facts_written(st) == []


def test_NEGATIVE_regular_hours_exits_3(capsys):
    st, _fr = world()
    code, lines = run(capsys, ["--max-loads", "50"], st, now=utc(S, "11:00"), load_1m=never)
    assert code == 3 and lines == [{"error": "regular_hours"}] and facts_written(st) == []


def test_load_run_prints_a_line_a_session_a_total_and_the_scoreboard(capsys, stub_math):
    st, fr = world()
    code, lines = run(capsys, ["--max-loads", "50"], st, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    assert code == 0
    assert [x["session"] for x in lines[:2]] == [PD.isoformat(), S.isoformat()] and lines[0]["asked"] == 2
    total = lines[2]["total"]
    assert total["facts"] == 4 and total["cards"] == 2 and total["faults"] == [] and total["dry"] is False
    assert lines[3]["scoreboard"] == {"n": 2, "stub": True}
    assert st.get_state(SP.STATS_ID)["scoreboard"]["stub"] is True and st.get_state(SP.CARDS_ID)["days"]


def test_NEGATIVE_dry_writes_nothing_and_still_prints_the_scoreboard(capsys, stub_math):
    st, fr = world()
    ops = list(st.coll(ST.STATE).ops)
    code, lines = run(capsys, ["--max-loads", "50", "--dry"], st, load_1m=loader_of(fr),
                      split_lookup=lambda s, lo, hi: False)
    assert code == 0 and st.coll(ST.STATE).ops == ops and facts_written(st) == []
    assert lines[-1]["scoreboard"] == {"n": 2, "stub": True}
    assert set(stub_math["units"]["facts"][S.isoformat()]) == {"AAA", "BBB"}        # built from what the run read


def test_NEGATIVE_a_planted_facts_write_fault_exits_4_after_the_json(capsys, stub_math):
    st, fr = world()
    fail_write(st, SP.STATE_FMT.format(date=S.isoformat()))
    code, lines = run(capsys, ["--max-loads", "50"], st, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    assert code == 4
    assert "write:" + SP.STATE_FMT.format(date=S.isoformat()) in lines[2]["total"]["faults"]
    assert "scoreboard" in lines[-1]


def test_NEGATIVE_a_stats_write_fault_exits_4(capsys, stub_math):
    st, fr = world()
    fail_write(st, SP.STATS_ID)
    code, lines = run(capsys, ["--max-loads", "50"], st, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    assert code == 4 and lines[-1] == {"stats_error": "write:" + SP.STATS_ID}


def test_NEGATIVE_an_index_fault_exits_1(capsys):
    st, fr = world()
    st.coll(ST.STATE).fail_ids[SIT.INDEX_ID] = 5
    assert run(capsys, ["--max-loads", "50"], st, load_1m=never)[0] == 1
    st.coll(ST.STATE).fail_ids[SIT.INDEX_ID] = 5
    assert run(capsys, ["--stats-only"], st)[0] == 1
    st.coll(ST.STATE).fail_ids[SIT.INDEX_ID] = 5
    assert run(capsys, ["--plan"], st)[0] == 1
    st.coll(ST.STATE).fail_ids[SIT.INDEX_ID] = 5
    assert run(capsys, ["--rounding-check"], st, cache_load=never)[0] == 1


def test_NEGATIVE_stats_only_variants_never_store(capsys, stub_math):
    st, fr = world()
    SP.fill_night(st, NIGHT, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    code, lines = run(capsys, ["--stats-only", "--donor-shift", "2", "--write"], st)
    assert code == 0 and lines[-1]["shift"] == 2 and lines[-1]["stored"] is False
    assert st.get_state(SP.STATS_ID) == {} and stub_math["units"]["shift"] == 2
    code, lines = run(capsys, ["--stats-only", "--window", "ext", "--write"], st)
    assert code == 0 and lines[-1]["window"] == "ext" and st.get_state(SP.STATS_ID) == {}
    code, lines = run(capsys, ["--stats-only"], st)
    assert code == 0 and lines[-1]["stored"] is False and st.get_state(SP.STATS_ID) == {}
    code, lines = run(capsys, ["--stats-only", "--write"], st)
    assert code == 0 and lines[-1]["stored"] is True and st.get_state(SP.STATS_ID)["scoreboard"]["stub"] is True


def test_NEGATIVE_stats_only_write_fault_exits_4(capsys, stub_math):
    st, fr = world()
    fail_write(st, SP.STATS_ID)
    assert run(capsys, ["--stats-only", "--write"], st)[0] == 4


def test_rounding_check_prints_one_json_line_calls_no_loader_and_writes_nothing(capsys):
    st = fake_store()
    ledger(st, {PD: [{"symbol": "SUB"}, {"symbol": "BIG"}]})
    ops = list(st.coll(ST.STATE).ops)
    cache = loader_of({("SUB", PD.isoformat()): sub_dollar_frame(PD), ("BIG", PD.isoformat()): dollar_frame(PD)})
    code = BF.main(["--rounding-check"], store=st, now=NIGHT, load_1m=never, split_lookup=never, cache_load=cache)
    out = capsys.readouterr().out.strip().splitlines()
    assert code == 0 and len(out) == 1
    got = json.loads(out[0])
    assert got["under"]["moved"] == 1 and got["ge"]["moved"] == 0 and got["rows"] == 2
    assert st.coll(ST.STATE).ops == ops


def test_NEGATIVE_no_store_exits_1(capsys):
    assert BF.main(["--plan"], store=ST.GajjalaStore(colls={}), now=NIGHT) == 1


def test_the_script_imports_si_poc_only():
    from tests.test_gajjala_si_poc_2026_11_28 import SCRIPT_SRC, _imports
    gg = sorted(m for m in _imports(SCRIPT_SRC) if m.startswith("chart_maps."))
    assert gg == ["chart_maps.gajjala.si_poc", "chart_maps.gajjala.store"]
    assert "si_track" not in SCRIPT_SRC.replace("P.SIT", "")


# ── 2026-11-28 refix: exit 0 only when nothing faulted and the scoreboard printed ──────────────────────────────────
def _clean_run(capsys, st, fr, *extra):
    return run(capsys, ["--max-loads", "50", *extra], st, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)


def test_exit_code_table():
    assert BF.exit_code([]) == 0 and BF.exit_code(None) == 0
    assert BF.exit_code(["write:" + SP.STATS_ID]) == 4
    assert BF.exit_code(["read:2026-11-19", "write:" + SP.CARDS_ID]) == 4          # a write fault wins
    for f in ("read:2026-11-19", "session:2026-11-19:RuntimeError", "cards:ReadFault", "stats:ReadFault"):
        assert BF.exit_code([f]) == 5, f


@pytest.mark.parametrize("exc", [SIT.ReadFault, RuntimeError])
def test_NEGATIVE_a_stats_read_fault_is_not_exit_0(capsys, stub_math, monkeypatch, exc):
    st, fr = world()

    def boom(*a, **k):
        raise exc("stats")
    monkeypatch.setattr(SP, "write_stats", boom)
    code, lines = _clean_run(capsys, st, fr)
    assert code == 5 and code != 0
    assert lines[-1] == {"stats_error": exc.__name__}
    assert st.get_state(SP.STATS_ID) == {}                                            # nothing stored
    assert lines[-2]["total"]["faults"] == []                                         # only the stats failed


def test_NEGATIVE_a_dry_run_stats_fault_is_not_exit_0(capsys, stub_math, monkeypatch):
    st, fr = world()

    def boom(*a, **k):
        raise SIT.ReadFault("stats")
    monkeypatch.setattr(SP, "write_stats", boom)
    code, lines = _clean_run(capsys, st, fr, "--dry")
    assert code == 5 and lines[-1] == {"stats_error": "ReadFault"} and facts_written(st) == []


def test_NEGATIVE_a_cards_read_fault_is_not_exit_0(capsys, stub_math, monkeypatch):
    st, fr = world()

    def boom(*a, **k):
        raise SIT.ReadFault(SP.CARDS_ID)
    monkeypatch.setattr(SP, "write_cards", boom)
    code, lines = _clean_run(capsys, st, fr)
    assert code == 5 and "cards:ReadFault" in lines[-2]["total"]["faults"]
    assert "scoreboard" in lines[-1]                                                  # the scoreboard still printed


def test_NEGATIVE_a_session_read_fault_is_not_exit_0(capsys, stub_math):
    st, fr = world()
    st.coll(ST.STATE).fail_ids[SP.STATE_FMT.format(date=S.isoformat())] = 1
    code, lines = _clean_run(capsys, st, fr)
    assert "read:" + S.isoformat() in lines[-2]["total"]["faults"]
    assert code == 5


def test_NEGATIVE_a_session_that_raised_is_not_exit_0(capsys, stub_math, monkeypatch):
    st, fr = world()

    def boom(*a, **k):
        raise RuntimeError("day")
    monkeypatch.setattr(SP, "day_fact", boom)
    code, lines = _clean_run(capsys, st, fr)
    assert "session:%s:RuntimeError" % S.isoformat() in lines[-2]["total"]["faults"]
    assert code == 5


def test_a_clean_load_run_is_exit_0_with_no_fault(capsys, stub_math):
    st, fr = world()
    code, lines = _clean_run(capsys, st, fr)
    assert code == 0 and lines[-2]["total"]["faults"] == [] and "scoreboard" in lines[-1]
    assert st.get_state(SP.STATS_ID)["scoreboard"]["stub"] is True
