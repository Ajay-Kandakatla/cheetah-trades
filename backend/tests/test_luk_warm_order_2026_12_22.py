"""📋 The daily-facts warm order (spec luk-shorts 2026-12-22 WP-6, §3.5 step 7 — run.warm_order + the pre-read).

Ajay 2026-12-22 said yes to the daily-facts fix: shortlisted names had no daily facts all morning (6 of 40 at 09:31 ET),
because the 8 fetches a pass went to the day's biggest movers by |change| whether or not they were on a screen. Now the
pass reads the screens from STORED facts first (daily.warm with no fetch and no write) and fetches those names first.
A name whose fetch FAILED is retried at the front of the next pass; a name whose fetch answered with no bar for the last
market day is kept off the screens for the session and costs no fetch [C1]. NEGATIVES throughout.
"""
from __future__ import annotations

import pytest

from chart_maps.gajjala import store as GS
from chart_maps.luk import constants as LC
from chart_maps.luk import daily as DA
from chart_maps.luk import run as LR
from chart_maps.luk import screens as SC
from chart_maps.luk import store as ST
from tests import test_luk_run as TR
from tests.test_luk_run import _shadow_by_default  # noqa: F401 — the autouse shadow fixture

PRIOR = TR.PRIOR
REAL_SHORTLIST = SC.shortlist                         # the real shortlist engine (its key orders the screens' names)


# ── the pure order ───────────────────────────────────────────────────────────────────────────────────────────────
def test_a_screened_small_mover_outranks_a_bigger_mover_on_no_screen():
    universe = {"AAA": {"change_pct": 1.0}, "BIG": {"change_pct": 40.0}, "CCC": {"change_pct": -5.0}}
    assert LR.warm_order(universe, ["AAA"]) == ["AAA", "BIG", "CCC"]
    assert LR.warm_order(universe, ["CCC", "AAA"]) == ["CCC", "AAA", "BIG"]          # the given order is kept


def test_want_comes_first_then_first_each_only_in_the_universe_and_once():
    universe = {"AAA": {"change_pct": 1.0}, "BIG": {"change_pct": 40.0}, "CCC": {"change_pct": -5.0}}
    got = LR.warm_order(universe, ["ccc", "ZZZ", "AAA", "CCC"], want=["aaa", "NOPE"])
    assert got == ["AAA", "CCC", "BIG"]
    assert len(got) == len(set(got)) == len(universe)                               # NEGATIVE: never a duplicate
    assert "ZZZ" not in got and "NOPE" not in got                                   # NEGATIVE: never outside it


def test_NEGATIVE_with_no_screened_name_the_order_is_todays():
    universe = {"AAA": {"change_pct": 4.0}, "BBB": {"change_pct": -9.0}, "CCC": {"change_pct": 4.0},
                "DDD": {"change_pct": None}, "EEE": {}}
    old = sorted(universe, key=lambda s: (-abs(LR._num(universe[s].get("change_pct")) or 0.0), s))
    assert LR.warm_order(universe, ()) == old == ["BBB", "AAA", "CCC", "DDD", "EEE"]
    assert LR.warm_order(universe, [], want=()) == old


def test_the_order_is_pure():
    universe = {"AAA": {"change_pct": 4.0}, "BBB": {"change_pct": -9.0}}
    first = ["AAA"]
    before = (dict(universe), list(first))
    LR.warm_order(universe, first)
    assert (universe, first) == before


# ── the pass: the REAL daily.warm over an in-memory store ─────────────────────────────────────────────────────────
SCREENED = ("S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10")


def _rows(screened=SCREENED) -> dict:
    """The screened names move a little (|change| 1.0 … 0.1, S1 the most); BIG moves +40% and is on no screen."""
    rows = {s: {"close": 10.0, "change_pct": round(1.0 - 0.1 * i, 2)} for i, s in enumerate(screened)}
    rows["BIG"] = {"close": 10.0, "change_pct": 40.0}
    return rows


def _fake_screens(monkeypatch, screened=SCREENED):
    """Every step but the warm faked (test_luk_run.fake_steps); the premarket screen keeps the `screened` rows by the
    screens' own daily rule (screens.py:228 — a pending row is KEPT, a row whose daily facts are absent is dropped)."""
    real_warm = DA.warm
    spies = TR.fake_steps(monkeypatch)
    warm_calls: list = []

    def warm(store, session, priority, **k):
        before = store.coll(GS.DAILY).writes
        out = real_warm(store, session, priority, **k)
        warm_calls.append({"priority": list(priority), "cap_new": k["cap_new"], "budget_sec": k["budget_sec"],
                           "fetch": k["fetch"], "wrote": store.coll(GS.DAILY).writes - before})
        return out
    monkeypatch.setattr(DA, "warm", warm)
    monkeypatch.setattr(SC, "row_of", lambda sym, row, facts, cap, iso: {
        "symbol": sym, "chg_pct": row.get("change_pct"), "daily_pending": DA.is_pending(facts),
        "has_facts": isinstance(facts, dict) and bool(facts) and not DA.is_pending(facts), "cap_text": "cap"})
    monkeypatch.setattr(SC, "premarket", lambda rows: [dict(r, rank=i + 1) for i, r in enumerate(
        r for r in rows if r["symbol"] in screened and (r["daily_pending"] or r["has_facts"]))])
    monkeypatch.setattr(SC, "shortlist", REAL_SHORTLIST)
    return spies, warm_calls


def _deps(rows, fetch) -> LR.Deps:
    return TR.fake_deps(snapshot=lambda: (dict(rows), {"http": 200, "wall_s": 0.1}),
                        types=lambda: {s: "CS" for s in rows}, fetch=fetch)


def test_the_full_pass_spends_its_fetches_on_the_screens_pending_names_first(monkeypatch):
    _spies, warm_calls = _fake_screens(monkeypatch)
    fetched: list = []
    st, colls = TR.mk_store()
    out = LR.run_pass(TR.at("09:36", 7), store=st,
                      deps=_deps(_rows(), lambda s, d: fetched.append(s) or TR._daily(PRIOR)))
    assert out["status"] == "ok", out["errors"]
    assert fetched == list(SCREENED[:LC.LUK_DAILY_MAX_NEW_PER_PASS])                 # S1 … S8, by the screens' key
    assert "BIG" not in fetched                                                     # NEGATIVE: +40% on no screen waits
    pre, real = warm_calls[0], warm_calls[1]
    assert pre["fetch"] is None and pre["cap_new"] == 0 and pre["wrote"] == 0       # the pre-read writes nothing
    assert pre["priority"] == LR.warm_order(_rows(), ())                            # the pre-read reads in today's order
    assert real["priority"][:len(SCREENED)] == list(SCREENED) and real["priority"][len(SCREENED)] == "BIG"
    assert real["cap_new"] == LC.LUK_DAILY_MAX_NEW_PER_PASS                         # NEGATIVE: the cap is unchanged
    assert real["budget_sec"] == LC.LUK_DAILY_WARM_BUDGET_SEC and pre["budget_sec"] == LC.LUK_DAILY_WARM_BUDGET_SEC
    assert out["screens"]["daily"]["computed"] == LC.LUK_DAILY_MAX_NEW_PER_PASS
    assert set(out["screens"]["daily"]) == set(LR.DAILY_KEYS)
    assert {"fetch_failed", "no_prev_bar", "no_frame_kept", "no_frame_syms"} <= set(colls[GS.PASSES].docs["latest"]
                                                                                    ["screens"]["daily"])


def test_NEGATIVE_with_no_screened_name_the_full_pass_fetches_by_change_as_today(monkeypatch):
    _spies, warm_calls = _fake_screens(monkeypatch, screened=())
    fetched: list = []
    st, _colls = TR.mk_store()
    rows = _rows()
    LR.run_pass(TR.at("09:36", 7), store=st, deps=_deps(rows, lambda s, d: fetched.append(s) or TR._daily(PRIOR)))
    old = sorted(rows, key=lambda s: (-abs(rows[s]["change_pct"]), s))
    assert warm_calls[1]["priority"] == old and fetched == old[:LC.LUK_DAILY_MAX_NEW_PER_PASS]
    assert fetched[0] == "BIG"


def test_C1_a_failed_fetch_is_retried_first_and_a_no_prev_bar_name_leaves_the_screens(monkeypatch):
    screened = ("S1", "S2", "S3")
    _spies, warm_calls = _fake_screens(monkeypatch, screened=screened)
    rows = _rows(screened)
    st, colls = TR.mk_store()
    fetched1: list = []

    def fetch1(s, d):
        fetched1.append(s)
        if s == "S1":
            return None                                                             # the provider failed
        if s == "S2":
            return TR._daily("2026-10-27")                                          # answered; no bar for PRIOR
        return TR._daily(PRIOR)
    out1 = LR.run_pass(TR.at("09:36", 7), store=st, deps=_deps(rows, fetch1))
    d1 = out1["screens"]["daily"]
    assert d1["fetch_failed"] == 1 and d1["no_prev_bar"] == 1 and d1["no_frame"] == 2
    assert sorted(d1["no_frame_syms"]) == ["S1:failed", f"S2:{DA.SOURCE_NO_PREV_BAR}"]
    assert colls[GS.PASSES].docs["latest"]["screens"]["daily"]["no_frame_syms"] == d1["no_frame_syms"]
    assert colls[GS.DAILY].docs[f"{TR.DAY}|S2"]["source"] == DA.SOURCE_NO_PREV_BAR
    assert f"{TR.DAY}|S1" not in colls[GS.DAILY].docs                               # NEGATIVE: a failure stores nothing

    fetched2: list = []
    out2 = LR.run_pass(TR.at("09:41", 7), store=st,
                       deps=_deps(rows, lambda s, d: fetched2.append(s) or TR._daily(PRIOR)))
    assert warm_calls[-1]["priority"][0] == "S1"                                    # the failed name: at the FRONT
    assert fetched2[0] == "S1" and out2["screens"]["daily"]["computed"] >= 1
    assert "S1" in {r["symbol"] for r in colls[ST.SCREENS_KEY].docs[TR.DAY]["premarket"]}
    assert "S2" not in fetched2                                                     # NEGATIVE: no fetch spent on S2
    assert out2["screens"]["daily"]["no_frame_kept"] == 1
    assert "S2" not in {r["symbol"] for r in colls[ST.SCREENS_KEY].docs[TR.DAY]["premarket"]}   # on no screen
    assert "S2" not in out2["shortlist"]["symbols"] and "S1" in out2["shortlist"]["symbols"]


@pytest.mark.parametrize("want", [["S3"], ["s3", "BIG"]])
def test_a_symbols_run_warms_its_names_first(monkeypatch, want):
    _spies, warm_calls = _fake_screens(monkeypatch)
    st, _colls = TR.mk_store()
    LR.run_pass(TR.at("09:36", 7), store=st, deps=_deps(_rows(), lambda s, d: TR._daily(PRIOR)), symbols=want)
    assert warm_calls[1]["priority"][:len(want)] == [w.upper() for w in want]
