"""👀 Gajjala's Watch — ⬆ move to top (spec ggwup §3.1 / §3.5 Variant B, 2026-11-29).

Ajay 2026-11-29, verbatim: "Also in the watch list I want to have a custom sort like a Move Up button to move something to
top". His pick for how a ⬆ is kept (HIS CALL #5 + #10): Variant B — "Separate 'moved' mark".

`store.move_top` writes ONLY its own mark (`store._mark` → the doc's `moved: {FOLD: UTC}`) behind the owner-only
`POST C.API_TOP_PATH`; his ➕ time (`added`, the tile's "👤 added …" word) and `symbols` (the cap-18 age) are never
written. The board orders his names by the NEWER of the two (`colls.top_stamps`). A ➕ (new or again) drops the name's
mark; a remove / a replace drops the gone name's mark. NEGATIVES: `added` byte-identical after a ⬆; an OLDER ⬆ never
lifts a name over a newer ➕; a name not on his list (also a non-ticker or an auto-only name) is `absent` with nothing
written; the cap-18 age never moves; a read / write fault or endless contention is `error` (never `already`) with his doc
intact; anyone else gets 404 / 401, no write, no spawn; the admin email never appears; no NaN on the wire; an encoded
slash (`/symbols/ZZZQ%2Ftop`) can never add or evict; a doc that never had a ⬆ is written exactly as before.
"""

from __future__ import annotations

import json
import random
import re
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from chart_maps.gajjala_watch import api as API
from chart_maps.gajjala_watch import colls as CO
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import payload as PL
from chart_maps.gajjala_watch import store as ST
from tests.test_gajjala_store import FakeColl
from tests.test_gajjala_watch_api_2026_11_15 import OTHER, OWNER, RecColl, _strict, stubs, wired  # noqa: F401
from tests.test_gajjala_watch_auto_served_2026_11_17 import _entry
from tests.test_gajjala_watch_newest_2026_11_19 import (FRI_IN, NAMES, T0, _AlwaysBumpAdded, _db, _list_doc,  # noqa: F401
                                                       _Recording, _stored, _syms, aplus, board, clock)


def _added(names):
    return {s: T0 + timedelta(minutes=i) for i, s in enumerate(names)}


def _yours(out):
    return next(s for s in out["sections"] if s["key"] == "yours")


def _row(out, sym):
    return next(r for r in out["rows"] if r["symbol"] == sym)


def _frozen(d):
    return json.dumps(d, default=repr, sort_keys=True)


@pytest.fixture()
def db():
    """The `wired` fixture's database (overrides the api file's) — three dated names, AMD listed."""
    return _db(["OMH", "NVDA", "AMD"], _added(["OMH", "NVDA", "AMD"]))


# ── store.move_top ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_1_move_top_writes_only_its_mark_never_added_or_symbols(clock):
    clock.t = T0 + timedelta(hours=2)
    lc = _Recording([_list_doc(["OMH", "NVDA", "AMD"], _added(["OMH", "NVDA", "AMD"]))])
    db = _db(list_coll=lc)
    added_before = _frozen(_stored(db)["added"])
    out = ST.move_top("omh", by="owner", db=db)
    assert out["state"] == "moved" and out["symbol"] == "OMH"
    assert set(out) == {"state", "symbols", "symbol", "text", "moved_at"} and "added_at" not in out
    assert out["moved_at"] == CO.added_iso(clock.t)
    assert out["text"] == PL.store_text("moved", "OMH")
    assert out["symbols"] == ["OMH", "NVDA", "AMD"]
    assert lc.writes == 1 and len(lc.updates) == 1
    q, upd = lc.updates[0]
    assert set(upd["$set"]) == {"moved", "updated_at", "by"}
    assert "symbols" not in upd["$set"] and "added" not in upd["$set"]
    assert q["moved"] == {"$exists": False} and q["symbols"] == ["OMH", "NVDA", "AMD"] and "added" in q
    assert _stored(db)["symbols"] == ["OMH", "NVDA", "AMD"]
    assert _frozen(_stored(db)["added"]) == added_before                          # byte-identical
    assert _stored(db)["moved"] == {"OMH": clock.t}


def test_1b_NEGATIVE_other_answer_shapes_carry_no_moved_at(clock):
    db = _db(["OMH"], {"OMH": T0})
    assert set(ST.move_top("ZZZ", by="owner", db=db)) == {"state", "symbols", "symbol", "text"}
    assert set(ST.add("OMH", by="owner", db=db)) == {"state", "symbols", "symbol", "text"}
    assert set(ST.remove("ZZZ", by="owner", db=db)) == {"state", "symbols", "symbol", "text"}


def test_1c_NEGATIVE_the_tile_add_word_and_added_at_never_change_on_a_move(clock, board):
    names = ["OMH", "NVDA", "AMD", "TSLA"]
    db = _db(names, _added(names))
    before = PL.build(FRI_IN, db=db)
    clock.t = T0 + timedelta(hours=3)
    assert ST.move_top("OMH", by="owner", db=db)["state"] == "moved"
    after = PL.build(FRI_IN, db=db)
    assert _syms(after)[0] == "OMH" and _syms(before)[0] != "OMH"
    for s in names:
        assert _row(after, s)["added_at"] == _row(before, s)["added_at"] == CO.added_iso(_added(names)[s])
        assert _row(after, s)["org"]["when"] == _row(before, s)["org"]["when"]  # "👤 added …" = the TRUE ➕ time
    assert _row(after, "OMH")["moved_at"] == CO.added_iso(clock.t)
    for s in ("NVDA", "AMD", "TSLA"):
        assert "moved_at" not in _row(after, s)                                    # absent, never null
    assert not any("moved_at" in r for r in before["rows"])


def test_2_the_last_of_his_names_becomes_row_0_and_first_in_yours(clock, board):
    names = ["OMH", "NVDA", "AMD", "TSLA"]
    db = _db(names, _added(names))
    before = PL.build(FRI_IN, db=db)
    last = _syms(before)[len(names) - 1]
    assert last == "OMH"
    clock.t = T0 + timedelta(hours=1)
    out = ST.move_top(last, by="owner", db=db)
    assert out["state"] == "moved" and out["symbols"] == names                    # the stored order
    after = PL.build(FRI_IN, db=db)
    assert _syms(after)[0] == "OMH" and _yours(after)["symbols"][0] == "OMH"
    assert after["symbols"] == names


def test_3_newest_of_add_and_move_first_then_a_plus_again_then_a_new_add(clock, board):
    names = ["OMH", "NVDA", "AMD", "TSLA"]
    db = _db(names, _added(names))
    clock.t = T0 + timedelta(hours=1)
    ST.move_top("OMH", by="owner", db=db)
    clock.t = T0 + timedelta(hours=2)
    ST.move_top("AMD", by="owner", db=db)
    assert _syms(PL.build(FRI_IN, db=db))[:2] == ["AMD", "OMH"]
    clock.t = T0 + timedelta(hours=3)
    assert ST.add("NVDA", by="owner", db=db)["state"] == "already"
    assert _syms(PL.build(FRI_IN, db=db))[:3] == ["NVDA", "AMD", "OMH"]
    clock.t = T0 + timedelta(hours=4)
    assert ST.add("META", by="owner", db=db)["state"] == "added"
    assert _syms(PL.build(FRI_IN, db=db))[:4] == ["META", "NVDA", "AMD", "OMH"]
    assert _stored(db)["symbols"] == names + ["META"]
    assert _stored(db)["moved"] == {"OMH": T0 + timedelta(hours=1), "AMD": T0 + timedelta(hours=2)}


def test_3b_NEGATIVE_an_older_move_never_lifts_a_name_over_a_newer_add(clock, board):
    db = _db(["OMH", "NVDA"], {"OMH": T0, "NVDA": T0 + timedelta(hours=3)})
    clock.t = T0 + timedelta(hours=2)                                             # ⬆ OMH BEFORE NVDA's ➕
    assert ST.move_top("OMH", by="owner", db=db)["state"] == "moved"
    assert _syms(PL.build(FRI_IN, db=db))[:2] == ["NVDA", "OMH"]                  # the newer ➕ still leads
    clock.t = T0 + timedelta(hours=4)                                             # ⬆ OMH AFTER NVDA's ➕
    assert ST.move_top("OMH", by="owner", db=db)["state"] == "moved"
    assert _syms(PL.build(FRI_IN, db=db))[:2] == ["OMH", "NVDA"]


def test_3c_plus_again_after_a_move_re_tops_by_its_add_time_and_drops_the_mark(clock, board):
    names = ["OMH", "NVDA", "AMD"]
    db = _db(names, _added(names))
    clock.t = T0 + timedelta(hours=1)
    ST.move_top("OMH", by="owner", db=db)
    clock.t = T0 + timedelta(hours=2)
    ST.move_top("NVDA", by="owner", db=db)
    assert _syms(PL.build(FRI_IN, db=db))[:2] == ["NVDA", "OMH"]
    clock.t = T0 + timedelta(hours=3)
    assert ST.add("omh", by="owner", db=db)["state"] == "already"
    out = PL.build(FRI_IN, db=db)
    assert _syms(out)[:3] == ["OMH", "NVDA", "AMD"]
    assert _row(out, "OMH")["added_at"] == CO.added_iso(clock.t) and "moved_at" not in _row(out, "OMH")
    assert _stored(db)["moved"] == {"NVDA": T0 + timedelta(hours=2)}               # only the ➕'d name's mark went


def test_3d_NEGATIVE_a_remove_clears_the_mark_and_a_re_add_starts_clean(clock, board):
    names = ["OMH", "NVDA", "AMD"]
    db = _db(names, _added(names))
    clock.t = T0 + timedelta(hours=1)
    ST.move_top("NVDA", by="owner", db=db)
    ST.move_top("AMD", by="owner", db=db)
    assert ST.remove("nvda", by="owner", db=db)["state"] == "removed"
    assert _stored(db)["moved"] == {"AMD": T0 + timedelta(hours=1)}
    assert "NVDA" not in _stored(db)["added"]
    clock.t = T0 + timedelta(hours=2)
    assert ST.add("NVDA", by="owner", db=db)["state"] == "added"
    out = PL.build(FRI_IN, db=db)
    assert "moved_at" not in _row(out, "NVDA") and _row(out, "NVDA")["added_at"] == CO.added_iso(clock.t)
    assert _stored(db)["moved"] == {"AMD": T0 + timedelta(hours=1)}


def test_3e_NEGATIVE_a_stale_mark_left_by_a_race_never_survives_a_re_add(clock, board):
    db = _db(["OMH"], {"OMH": T0})
    _stored(db)["moved"] = {"NVDA": T0 + timedelta(days=9)}                       # a mark of a name not listed
    out = PL.build(FRI_IN, db=db)
    assert _syms(out) == ["OMH"]
    assert ST.add("NVDA", by="owner", db=db)["state"] == "added"
    assert _stored(db)["moved"] == {}
    assert _syms(PL.build(FRI_IN, db=db))[0] == "NVDA"


def test_4_NEGATIVE_not_on_his_list_is_absent_and_nothing_is_written(clock):
    db = _db(["OMH", "NVDA"], {"OMH": T0})
    before = _frozen(_stored(db))
    out = ST.move_top("AMD", by="owner", db=db)
    assert out["state"] == "absent" and out["state"] != "moved"
    assert out["text"] == PL.store_text("absent", "AMD") and out["symbols"] == ["OMH", "NVDA"]
    assert db[C.COLL_LIST].writes == 0
    assert _frozen(_stored(db)) == before


@pytest.mark.parametrize("raw", ["", "12$", None, "TOOLONGX", "AMD/top", 7])
def test_5_NEGATIVE_a_non_ticker_is_absent_and_nothing_is_written(clock, raw):
    db = _db(["OMH"], {"OMH": T0})
    out = ST.move_top(raw, by="owner", db=db)
    assert out["state"] == "absent" and out["symbol"] is None
    assert db[C.COLL_LIST].writes == 0 and _stored(db)["added"] == {"OMH": T0} and "moved" not in _stored(db)


def test_6_NEGATIVE_an_auto_only_name_is_absent_and_both_docs_are_unchanged(clock):
    db = _db(["OMH"], {"OMH": T0}, entries=[_entry("XXII")])
    lc = db[C.COLL_LIST]
    his = _frozen(lc.docs[C.LIST_DOC_ID])
    auto = _frozen(lc.docs[C.AUTO_DOC_ID])
    out = ST.move_top("XXII", by="owner", db=db)
    assert out["state"] == "absent" and out["symbols"] == ["OMH"]
    assert lc.writes == 0
    assert _frozen(lc.docs[C.LIST_DOC_ID]) == his
    assert _frozen(lc.docs[C.AUTO_DOC_ID]) == auto


def test_7_NEGATIVE_the_cap_age_never_moves_and_a_replace_drops_the_gone_mark(clock, aplus, board):
    db = _db(NAMES, _added(NAMES))
    oldest = ST._oldest_not_aplus(list(NAMES))
    assert oldest == (NAMES[0], False)
    clock.t = T0 + timedelta(hours=1)
    assert ST.move_top(NAMES[0], by="owner", db=db)["state"] == "moved"
    assert ST._oldest_not_aplus(CO.symbols_of(_stored(db))) == oldest
    clock.t = T0 + timedelta(hours=2)
    assert ST.move_top(NAMES[5], by="owner", db=db)["state"] == "moved"
    assert ST._oldest_not_aplus(CO.symbols_of(_stored(db))) == oldest
    assert _stored(db)["symbols"] == NAMES and _stored(db)["added"] == _added(NAMES)
    rows = _syms(PL.build(FRI_IN, db=db))
    assert rows[:2] == [NAMES[5], NAMES[0]]                                        # shown first before the add
    clock.t = T0 + timedelta(hours=3)
    out = ST.add("ZZZ", by="owner", db=db)
    assert out["state"] == "replaced" and out["replaced"] == NAMES[0]             # still the FIRST-added name
    assert _stored(db)["moved"] == {NAMES[5]: T0 + timedelta(hours=2)}            # the gone name's mark went with it


def test_8_NEGATIVE_a_read_fault_is_error_and_nothing_is_written(clock):
    lc = RecColl([_list_doc(["OMH"], {"OMH": T0})], fail=True)
    out = ST.move_top("OMH", by="owner", db=_db(list_coll=lc))
    assert out["state"] == "error" and lc.writes == 0
    assert out["text"] == PL.store_text("error", "OMH")


def test_8b_NEGATIVE_a_write_fault_is_error_never_already(clock):
    db = _db(["OMH", "NVDA"], {"OMH": T0, "NVDA": T0 + timedelta(minutes=1)})
    before = _frozen(_stored(db))

    def _boom(*a, **k):
        raise RuntimeError("write refused")
    db[C.COLL_LIST].update_one = _boom
    out = ST.move_top("NVDA", by="owner", db=db)
    assert out["state"] == "error" and out["state"] != "already"
    assert _frozen(_stored(db)) == before


def test_8c_NEGATIVE_no_database_is_error(clock, monkeypatch):
    monkeypatch.setattr(CO, "colls", lambda db=None: None)
    out = ST.move_top("OMH", by="owner", db=None)
    assert out["state"] == "error" and out["symbol"] == "OMH"


def test_9_NEGATIVE_endless_contention_is_error_after_cas_tries_writes(clock):
    lc = _AlwaysBumpAdded([_list_doc(["OMH", "NVDA"], {"OMH": T0})])
    out = ST.move_top("NVDA", by="owner", db=_db(list_coll=lc))
    assert out["state"] == "error" and out["state"] != "already"
    assert lc.writes == ST._CAS_TRIES
    assert lc.docs[C.LIST_DOC_ID]["symbols"] == ["OMH", "NVDA"]
    assert "moved" not in lc.docs[C.LIST_DOC_ID]


class _RacingMoved(FakeColl):
    """Another tab's ⬆ of AMD lands right after OUR first read: it changes ONLY `moved`."""

    def __init__(self, docs, tx):
        super().__init__(docs)
        self.tx, self.reads = tx, 0

    def find_one(self, q=None, projection=None):
        d = super().find_one(q, projection)
        self.reads += 1
        if self.reads == 1:
            self.docs[C.LIST_DOC_ID].setdefault("moved", {})["AMD"] = self.tx
        return d


@pytest.mark.parametrize("had", [None, {"NVDA": T0}])
def test_10_two_moves_at_once_keep_both_marks(clock, had):
    tx = T0 + timedelta(hours=1)
    clock.t = T0 + timedelta(hours=2)
    doc = _list_doc(["OMH", "AMD", "NVDA"], {"OMH": T0})
    if had is not None:
        doc["moved"] = dict(had)
    lc = _RacingMoved([doc], tx)
    db = _db(list_coll=lc)
    out = ST.move_top("OMH", by="owner", db=db)
    assert out["state"] == "moved" and lc.reads == 2 and lc.writes == 2          # first write refused, re-read, landed
    assert _stored(db)["moved"] == {**(had or {}), "OMH": clock.t, "AMD": tx}
    assert _stored(db)["symbols"] == ["OMH", "AMD", "NVDA"] and _stored(db)["added"] == {"OMH": T0}


def test_10b_NEGATIVE_a_move_racing_a_remove_lands_nowhere(clock):
    class _RacingRemove(FakeColl):
        reads = 0

        def find_one(self, q=None, projection=None):
            d = super().find_one(q, projection)
            self.reads += 1
            if self.reads == 1:
                self.docs[C.LIST_DOC_ID]["symbols"] = ["OMH"]                     # AMD removed after our read
            return d
    lc = _RacingRemove([_list_doc(["OMH", "AMD"], {"OMH": T0})])
    out = ST.move_top("AMD", by="owner", db=_db(list_coll=lc))
    assert out["state"] == "absent" and "moved" not in lc.docs[C.LIST_DOC_ID]


def test_10c_a_racing_move_refuses_an_add_which_then_keeps_the_mark(clock):
    clock.t = T0 + timedelta(hours=2)
    lc = _RacingMoved([_list_doc(["OMH", "AMD"], {"OMH": T0}, moved={"OMH": T0})], T0 + timedelta(hours=1))
    db = _db(list_coll=lc)
    assert ST.add("NVDA", by="owner", db=db)["state"] == "added"
    assert lc.reads == 2 and lc.writes == 2
    assert _stored(db)["moved"] == {"OMH": T0, "AMD": T0 + timedelta(hours=1)}


def test_11_NEGATIVE_never_adds_or_removes_and_keys_hold_no_dot(clock):
    names = ["OMH", "NVDA", "AMD", "BRK.B", "MOG.A", "TSLA"]
    db = _db(names, _added(names))
    rng = random.Random(20261129)
    for i in range(20):
        clock.t = T0 + timedelta(hours=1, minutes=i)
        s = rng.choice(names)
        assert ST.move_top(s.lower(), by="owner", db=db)["state"] == "moved"
        st = _stored(db)["symbols"]
        assert set(st) == set(names) and len(st) == len(names) and st == names
        assert _stored(db)["added"] == _added(names)
    clock.t = T0 + timedelta(hours=5)
    out = ST.move_top("brk-b", by="owner", db=db)
    assert out["state"] == "moved" and out["symbol"] == "BRK.B"
    assert _stored(db)["moved"]["BRK-B"] == clock.t
    assert not any("." in k for k in _stored(db)["moved"])
    assert set(_stored(db)["moved"]) <= {CO.fold(s) for s in names}


def test_12_an_undated_list_marks_only_the_moved_name_and_leaves_it_undated(clock, board):
    names = ["ZZT", "AAA", "MMM", "QQQ"]
    db = _db(names)
    out = ST.move_top("MMM", by="owner", db=db)
    assert out["state"] == "moved"
    assert "added" not in _stored(db) and _stored(db)["moved"] == {"MMM": clock.t}
    board_out = PL.build(FRI_IN, db=db)
    assert _syms(board_out) == ["MMM", "ZZT", "AAA", "QQQ"]
    dated = {r["symbol"]: r["added_at"] for r in board_out["rows"]}
    assert dated == {"MMM": None, "ZZT": None, "AAA": None, "QQQ": None}           # a ⬆ never invents a ➕ time
    assert _row(board_out, "MMM")["moved_at"] == CO.added_iso(clock.t)


# ── `_bump` (➕ again) and the pre-⬆ write shape ──────────────────────────────────────────────────────────────────────
def test_13_add_already_still_writes_only_the_time_through_bump(clock, monkeypatch):
    clock.t = T0 + timedelta(hours=1)
    lc = _Recording([_list_doc(["OMH", "NVDA"], {"OMH": T0, "NVDA": T0 + timedelta(seconds=1)})])
    calls = []
    real = ST._bump

    def spy(*a, **k):
        calls.append(a[3])
        return real(*a, **k)
    monkeypatch.setattr(ST, "_bump", spy)
    out = ST.add("omh", by="owner", db=_db(list_coll=lc))
    assert out["state"] == "already" and out["symbols"] == ["OMH", "NVDA"] and calls == ["OMH"]
    assert set(out) == {"state", "symbols", "symbol", "text"}
    assert lc.writes == 1 and set(lc.updates[0][1]["$set"]) == {"added", "updated_at", "by"}
    assert "moved" not in lc.updates[0][0]
    assert lc.docs[C.LIST_DOC_ID]["added"] == {"OMH": clock.t, "NVDA": T0 + timedelta(seconds=1)}
    assert ST.add("AMD", by="owner", db=_db(list_coll=lc))["state"] == "added" and calls == ["OMH"]   # a new add: no bump
    assert ST.move_top("NVDA", by="owner", db=_db(list_coll=lc))["state"] == "moved" and calls == ["OMH"]  # ⬆: no bump


def test_13b_NEGATIVE_a_raising_write_on_already_is_still_already(clock):
    db = _db(["OMH", "NVDA"], {"OMH": T0})

    def _boom(*a, **k):
        raise RuntimeError("write refused")
    db[C.COLL_LIST].update_one = _boom
    out = ST.add("omh", by="owner", db=db)
    assert out["state"] == "already" and out["state"] != "error"
    assert _stored(db)["added"] == {"OMH": T0}
    assert ST.move_top("omh", by="owner", db=db)["state"] == "error"           # the same fault: ⬆ refuses


def test_13c_NEGATIVE_a_doc_that_never_had_a_move_is_written_exactly_as_before(clock):
    lc = _Recording([_list_doc(["OMH", "NVDA"], {"OMH": T0})])
    db = _db(list_coll=lc)
    ST.add("AMD", by="owner", db=db)
    ST.add("OMH", by="owner", db=db)
    ST.remove("NVDA", by="owner", db=db)
    assert len(lc.updates) == 3
    for q, upd in lc.updates:
        assert "moved" not in q and "moved" not in upd["$set"]
    assert "moved" not in lc.docs[C.LIST_DOC_ID]


def test_13d_once_marked_every_write_holds_the_mark_in_its_filter(clock):
    lc = _Recording([_list_doc(["OMH", "NVDA"], {"OMH": T0})])
    db = _db(list_coll=lc)
    ST.move_top("NVDA", by="owner", db=db)
    ST.add("AMD", by="owner", db=db)
    ST.remove("OMH", by="owner", db=db)
    assert [q["moved"] for q, _u in lc.updates] == [{"$exists": False}, {"NVDA": T0}, {"NVDA": T0}]
    assert _stored(db)["moved"] == {"NVDA": T0}


def test_13e_top_stamps_takes_the_newer_of_the_two_times():
    a, m = {"A": T0, "B": T0 + timedelta(hours=2)}, {"A": T0 + timedelta(hours=1), "B": T0, "C": T0}
    assert CO.top_stamps(a, m) == {"A": T0 + timedelta(hours=1), "B": T0 + timedelta(hours=2), "C": T0}
    assert CO.top_stamps(a, {}) == a and CO.top_stamps({}, {}) == {}
    assert CO.top_stamps(None, None) == {}
    assert a == {"A": T0, "B": T0 + timedelta(hours=2)}                           # never mutates
    assert CO.moved_of({"moved": {"brk.b": T0, "": T0, "X": "junk", 7: T0}}) == {"BRK-B": T0}
    assert CO.moved_of(None) == {} and CO.moved_of({"moved": ["A"]}) == {}


# ── words ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_14_every_top_state_has_words_without_digits_or_banned_phrases():
    assert ST.STATES_TOP == ("moved", "absent", "error")
    assert "moved" in PL.STORE_TEXT
    for st in ST.STATES_TOP:
        assert st in PL.STORE_TEXT
        t = PL.STORE_TEXT[st]
        assert not re.search(r"[0-9]", re.sub(r"\{[^}]*\}", "", t))
        assert "bounc" not in t.lower() and "oldest you added" not in t
    assert PL.store_text("moved", "OMH") == "⬆ OMH is first in your names"
    assert PL.store_text("moved", None) == f"⬆ {PL.STORE_NO_SYMBOL} is first in your names"


# ── the route ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_15_owner_post_moves_with_no_spawn_and_the_path_is_the_constant(wired, db, monkeypatch):
    def _no_note(out):
        raise AssertionError("⬆ is never a broker note")
    monkeypatch.setattr(API, "_broker_note", _no_note)
    assert C.API_TOP_PATH == C.API_SYMBOL_PATH + "/top" == "/chart-maps/gajjala-watch/symbols/{symbol}/top"
    paths = [(r.path, m) for r in API.router.routes for m in getattr(r, "methods", ())]
    assert paths.count((C.API_TOP_PATH, "POST")) == 1
    assert not any(p == C.API_TOP_PATH and m != "POST" for p, m in paths)
    r = wired.post("/chart-maps/gajjala-watch/symbols/amd/top", headers={"X-User-Email": OWNER})
    assert r.status_code == 200
    body = _strict(r.text)
    assert body["state"] == "moved" and body["symbol"] == "AMD" and body["symbols"] == ["OMH", "NVDA", "AMD"]
    assert isinstance(body["moved_at"], str) and body["moved_at"].endswith("+00:00") and "added_at" not in body
    assert wired.spawns == []
    assert db[C.COLL_LIST].docs[C.LIST_DOC_ID]["symbols"] == ["OMH", "NVDA", "AMD"]
    assert db[C.COLL_LIST].docs[C.LIST_DOC_ID]["added"] == _added(["OMH", "NVDA", "AMD"])
    assert db[C.COLL_LIST].writes == 1


@pytest.mark.parametrize("headers", [{"X-User-Email": OTHER}, {}])
def test_16_NEGATIVE_anyone_else_is_refused_no_write_no_spawn(wired, db, headers):
    before = json.dumps(db[C.COLL_LIST].docs[C.LIST_DOC_ID], default=str, sort_keys=True)
    r = wired.post(C.API_PATH + "/symbols/OMH/top", headers=headers)
    assert r.status_code in (401, 404) and r.status_code != 200
    if headers:
        assert r.status_code == 404
    assert db[C.COLL_LIST].writes == 0 and wired.spawns == []
    assert json.dumps(db[C.COLL_LIST].docs[C.LIST_DOC_ID], default=str, sort_keys=True) == before


def test_17_NEGATIVE_the_admin_email_never_appears(monkeypatch, db):
    from ollama_chat.api import PRIMARY_ADMIN_EMAIL
    monkeypatch.setattr(CO, "_db", lambda: db)
    app = FastAPI()
    app.include_router(API.router)
    c = TestClient(app)
    h = {"X-User-Email": PRIMARY_ADMIN_EMAIL}
    texts = [c.post(C.API_PATH + "/symbols/OMH/top", headers=h).text,
             c.post(C.API_PATH + "/symbols/ZZZQ/top", headers=h).text,
             c.post(C.API_PATH + "/symbols/12$/top", headers=h).text]
    assert [_strict(t)["state"] for t in texts] == ["moved", "absent", "absent"]
    for t in texts:
        assert PRIMARY_ADMIN_EMAIL not in t
    for st in ST.STATES_TOP:
        assert "@" not in PL.store_text(st, "OMH")
    assert db[C.COLL_LIST].docs[C.LIST_DOC_ID]["by"] == PRIMARY_ADMIN_EMAIL       # stored, never served


def test_18_NEGATIVE_no_nan_on_the_wire(wired, db, board):
    r = wired.post(C.API_PATH + "/symbols/NVDA/top", headers={"X-User-Email": OWNER})
    assert _strict(r.text)["state"] == "moved"
    out = PL.build(FRI_IN, db=db)
    body = _strict(json.dumps(out, default=str, allow_nan=True))
    assert _syms(out)[0] == "NVDA"
    assert [r["symbol"] for r in body["rows"] if "moved_at" in r] == ["NVDA"]
    assert isinstance(_row(body, "NVDA")["moved_at"], str)
    g = wired.get(C.API_PATH, headers={"X-User-Email": OWNER})                     # the real route, gzip + scrub
    assert g.status_code == 200
    _strict(g.text)


def test_19_repo_twin_of_the_probe_and_the_moved_at_equals_the_served_row(clock, board):
    names = ["OMH", "NVDA", "AMD", "TSLA", "META"]
    doc = _list_doc(names, {"OMH": T0, "AMD": T0 + timedelta(minutes=3), "META": T0 + timedelta(minutes=1)},
                    moved={"NVDA": T0 + timedelta(minutes=30)})
    now = T0 + timedelta(hours=1)
    for s in names:                                     # the probe's re-implemented mark: {**moved, fold(s): now}
        mark = ST._stamped(CO.moved_of(doc), names, s, now)
        assert CO.newest_first(names, CO.top_stamps(CO.added_of(doc), mark))[0] == s
        assert CO.added_of(doc) == {"OMH": T0, "AMD": T0 + timedelta(minutes=3), "META": T0 + timedelta(minutes=1)}
    db = _db(names, {"OMH": T0, "AMD": T0 + timedelta(minutes=3)})
    clock.t = datetime(2026, 11, 29, 15, 2, 1, 123987, tzinfo=timezone.utc)
    out = ST.move_top("TSLA", by="owner", db=db)
    assert out["state"] == "moved"
    row = _row(PL.build(FRI_IN, db=db), "TSLA")
    assert out["moved_at"] == row["moved_at"]                                     # byte for byte
    assert out["moved_at"] == "2026-11-29T15:02:01.123+00:00"
    assert row["added_at"] is None                                                # TSLA had no ➕ time; a ⬆ invents none


def test_20_NEGATIVE_an_encoded_slash_can_never_add_or_evict(wired, db, monkeypatch):
    monkeypatch.setattr(ST, "add", lambda *a, **k: (_ for _ in ()).throw(AssertionError("add reached")))
    before = json.dumps(db[C.COLL_LIST].docs[C.LIST_DOC_ID], default=str, sort_keys=True)
    r = wired.post(C.API_PATH + "/symbols/ZZZQ%2Ftop", headers={"X-User-Email": OWNER})
    assert r.status_code == 200
    body = _strict(r.text)
    assert body["state"] == "absent" and body["symbol"] == "ZZZQ" and "moved_at" not in body
    assert body["symbols"] == ["OMH", "NVDA", "AMD"]
    assert db[C.COLL_LIST].writes == 0 and wired.spawns == []
    assert json.dumps(db[C.COLL_LIST].docs[C.LIST_DOC_ID], default=str, sort_keys=True) == before
