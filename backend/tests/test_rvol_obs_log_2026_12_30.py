"""The observation log through the real boards (2026-12-30) — spec_rvol B2. The switch is turned on only in these tests."""
from __future__ import annotations

import itertools
import json
from datetime import date, datetime

import pytest

from chart_maps import oversold_tab as OT
from mcp_rs import bars_ro as BR
from rvol_obs import constants as C
from rvol_obs import serve as SV
from tests.test_bnf_dip_2026_12_10 import _build as bnf_build, _scan
from tests.test_oversold_tab_2026_12_09 import _build as os_build, _scan as os_scan, _seed as os_seed
from tests.test_rvol_obs_growth_2026_12_30 import row
from tests.test_rvol_obs_serve_2026_12_30 import (AS_OF, NOW, SESSION, V0, block, bnf_payload, et, mk,
                                                  world)  # noqa: F401 (world is a fixture)
from tests.test_rvol_obs_store_2026_12_30 import EventColl

D, D_NEXT = date(2026, 12, 28), AS_OF                       # the board's close D, then the close after it


@pytest.fixture
def log_on(world, monkeypatch):  # noqa: F811
    monkeypatch.setattr(C, "MODE", "shadow")
    world[C.COLL] = EventColl()
    return world


def grow(syms, built="b1"):
    return {"rows": [row(s) for s in syms], "built_at": built}


def visit(day, hh=20, mm=30, syms=("LATE",)):
    """One open of the growth board at that ET time, from a cold memo (a restart, or a day later)."""
    SV._memo.clear()
    return block(SV.attach("growth", grow(syms), now=datetime(day.year, day.month, day.day, hh, mm, tzinfo=BR.ET)))


def vols(end, *tail):
    """Flat bars, then the named volumes on the last sessions; each last close differs from the one before it."""
    return mk({-i: (100, 104, 99, 103.9 - i, v * V0) for i, v in enumerate(reversed(tail), 1)}, end=end)


def docs(w):
    return w[C.COLL].docs


def test_the_lost_crossing_is_recorded_under_its_own_date_once_final(log_on):
    w = log_on
    w.put("LATE", vols(D, 1.1, 1.95 * 20.1 / 20), et(D, 16, 30))
    b = visit(D)
    assert b["as_of"] == D.isoformat() and b["reads"]["LATE"]["rvol"] == 1.95 and b["reads"]["LATE"]["crossed"] is False
    assert docs(w) == {} and b["events"] == {"mode": "shadow", "state": "ready", "items": []}
    w.put("LATE", vols(D_NEXT, 1.1, 2.05 * 20.1 / 20, 0.8), et(D_NEXT, 16, 30))             # D settled, D+1 not
    b = visit(D_NEXT)
    (doc,) = docs(w).values()
    assert doc["_id"] == f"RV:{D.isoformat()}|LATE|cross" and doc["rvol"] == 2.05 and doc["prior_rvol"] == 1.1
    assert doc["settled"] is True and doc["cohorts"] == ["growth"]
    (item,) = b["events"]["items"]
    assert (item["session"], item["symbol"], item["tags"]) == (D.isoformat(), "LATE", ["growth"])
    w[C.COLL].calls.clear()
    visit(D_NEXT)
    assert len(docs(w)) == 1 and w[C.COLL].calls.count("update_one") == 1                   # the third visit: a dup


def test_NEGATIVE_a_crossing_that_settles_away_is_never_recorded(log_on):
    w = log_on
    w.put("LATE", vols(D, 1.0, 2.1), et(D, 16, 30))
    b = visit(D)
    assert b["reads"]["LATE"]["crossed"] is True and "not final" in b["crossed_text"] and docs(w) == {}
    w.put("LATE", vols(D_NEXT, 1.0, 1.9, 0.8), et(D_NEXT, 16, 30))
    visit(D_NEXT)
    assert docs(w) == {}


@pytest.mark.parametrize("saved", [et(D, 10, 26), 0, None])
def test_NEGATIVE_a_partial_or_undated_bar_records_nothing(log_on, saved):
    log_on.put("LATE", vols(D, 1.0, 3.0), saved)
    assert visit(D)["events"]["items"] == [] and docs(log_on) == {}


def test_a_settled_crossing_of_the_boards_own_close_is_recorded(log_on):
    log_on.put("LATE", vols(D, 1.0, 3.0), et(D_NEXT, 9))
    visit(D, 23)
    assert list(docs(log_on)) == [f"RV:{D.isoformat()}|LATE|cross"]


# ── overlap and privacy ──────────────────────────────────────────────────────────────────────────────────────────
def three_boards(w, sym="BOTH", *, long_term_only=False):
    """`sym` on BNF (watch), Oversold and Growth at once, with a settled cross on the 12-29 close."""
    # 57 flat closes, three steps down: far under the 25-day average (BNF) and oversold on Wilder's rule
    df = mk({-3: (97, 98, 95, 96, V0), -2: (92, 93, 89, 90, V0), -1: (74, 74.5, 69, 70, 3 * V0)})
    saved = et(SESSION, 9)
    w.put(sym, df, saved)
    bnf = bnf_payload(w, {sym: (df, saved)})
    entry = os_build(os_scan([] if long_term_only else [sym]), {sym: df}, session=SESSION, today=SESSION,
                     seed=os_seed([("k", "My names", [sym])]) if long_term_only else None)
    over = {lt: dict(OT.view(entry, include_long_term=lt), built_at="o1") for lt in (False, True)}
    assert [r["section"] for r in bnf["rows"]] == ["watch"]
    assert (sym in [r["symbol"] for r in over[False]["rows"]]) is not long_term_only
    return {"bnf_dip": bnf, "oversold": over[long_term_only], "growth": grow([sym])}, over


@pytest.mark.parametrize("order", list(itertools.permutations(C.BOARDS)))
def test_a_name_on_three_boards_is_one_observation_with_three_tags(log_on, order):
    boards, _ = three_boards(log_on)
    for b in order:
        got = block(SV.attach(b, boards[b], now=NOW))
        (item,) = got["events"]["items"]
        assert item["tags"] == [C.tag(b, "watch")], "a board says its own tag and no other"
    (doc,) = docs(log_on).values()
    assert doc["_id"] == "RV:2026-12-29|BOTH|cross" and sorted(doc["cohorts"]) == ["bnf:watch", "growth", "oversold"]


def test_a_long_term_name_is_never_given_away_by_a_tag(log_on):
    boards, over = three_boards(log_on, "LTBNF", long_term_only=True)
    own = block(SV.attach("oversold", boards["oversold"], now=NOW))                         # the owner opens Oversold first
    assert own["events"]["items"][0]["tags"] == ["oversold"]
    pub = SV.attach("oversold", over[False], now=NOW)
    assert "LTBNF" not in json.dumps(pub["rvol"])
    for viewer in ("public", "owner"):                                                      # the BNF payload is the same
        b = block(SV.attach("bnf_dip", boards["bnf_dip"], now=NOW))
        assert [i["tags"] for i in b["events"]["items"]] == [["bnf:watch"]], viewer
        assert "oversold" not in json.dumps(b["events"])
    (doc,) = docs(log_on).values()
    assert sorted(doc["cohorts"]) == ["bnf:watch", "oversold"]


def test_NEGATIVE_an_observation_only_another_board_saw_is_not_listed(log_on):
    boards, _ = three_boards(log_on)
    SV.attach("oversold", boards["oversold"], now=NOW)
    (doc,) = docs(log_on).values()
    doc["cohorts"] = ["growth"]
    b = block(SV.attach("oversold", boards["oversold"], now=NOW))                           # a memo hit: nothing is written
    assert b["events"] == {"mode": "shadow", "state": "ready", "items": []}


# ── the switch, faults ───────────────────────────────────────────────────────────────────────────────────────────
def test_a_restart_and_a_memo_hit_write_nothing_new(log_on):
    boards, _ = three_boards(log_on)
    coll = log_on[C.COLL]
    for _ in range(3):
        SV.attach("bnf_dip", boards["bnf_dip"])
    assert coll.calls.count("update_one") == 1
    SV._memo.clear()
    SV.attach("bnf_dip", boards["bnf_dip"])
    assert coll.calls.count("update_one") == 2 and len(coll.docs) == 1


def test_NEGATIVE_a_collection_that_fails_never_takes_the_block_down(log_on):
    boards, _ = three_boards(log_on)
    log_on[C.COLL].mode = "raise"
    b = block(SV.attach("bnf_dip", boards["bnf_dip"]))
    assert b["events"] == {"mode": "shadow", "state": "unreadable", "items": []} and b["counts"]["crossed"] == 1


def test_off_writes_nothing_and_the_fold_line_says_what_on_means(log_on, monkeypatch):
    boards, _ = three_boards(log_on)
    on = block(SV.attach("bnf_dip", boards["bnf_dip"]))
    assert ("Observation log: on. It records a crossing only when someone opens one of these boards, and only from final "
            "volume. A day with no visit leaves no record.") in on["lines"]
    log_on[C.COLL] = EventColl()
    SV._memo.clear()
    monkeypatch.setattr(C, "MODE", "off")
    off = block(SV.attach("bnf_dip", boards["bnf_dip"]))
    assert off["events"] == SV.OFF and log_on[C.COLL].calls == [] and "Observation log: off." in off["lines"]
