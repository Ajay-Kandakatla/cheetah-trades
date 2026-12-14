"""🎓 Stock Fessor — the ONE tag engine (SPEC stockfessor rev 5 §3.7, WP-5 sf-served, 2026-12-13).

HIS 2026-12-13 Q9: "Everywhere" — 🅰️ cards + rows, A+ cards on 🚩 subs, 👀 Watch A+ seats, 📋 all-strategies A+ rows,
🏁 track-record A+ rows. Label only: plan-then-apply, nothing assigned on any fault, every untagged row byte-identical.
Hermetic: the store is NEVER read — every test injects `read=` (a counting fake). Never a Mongo client.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest

from chart_maps.gajjala import all_table as AT
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import detectors as DT
from chart_maps.gajjala import ledger as GL
from chart_maps.gajjala_watch import constants as WC
from chart_maps.stockfessor import rules as SFR
from chart_maps.stockfessor import tagging as TG
from chart_maps.stockfessor import words as W

SESS = "2026-12-14"
D11 = "2026-12-11"
SRC = Path(TG.__file__).read_text(encoding="utf-8")
B_WORD = re.compile("b" + "ounc", re.I)


# ── fakes ──────────────────────────────────────────────────────────────────────────────────────────────────────
def doc(sym, session=SESS, *, qualifies=True, state="triggered"):
    """A day doc in store.QUAL_FIELDS' projection (session, symbol, qualifies, read, facts.pdh)."""
    return {"session": session, "symbol": sym, "qualifies": qualifies,
            "read": {"state": state, "level": 4.6, "reclaim_t": "2026-12-14T10:05:00-05:00",
                     "entry_t": "2026-12-14T10:06:00-05:00", "entry_px": 5.24, "push_t": "2026-12-14T09:35:00-05:00",
                     "fail_t": "2026-12-14T09:40:00-05:00", "gain_pct": 56.9},
            "facts": {"pdh": 4.6}}


class Reader:
    """A counting fake of store.qualifying: {(session_iso, SYM): doc} for every asked key it holds."""

    def __init__(self, docs=(), *, answer="docs", exc=None):
        self.by = {(d["session"], d["symbol"]): d for d in docs}
        self.calls = []
        self.answer, self.exc = answer, exc

    def __call__(self, pairs):
        self.calls.append(list(pairs))
        if self.exc is not None:
            raise self.exc
        if self.answer is None:
            return None
        return {k: v for k, v in self.by.items() if k in set(pairs)}


def tile(sym, state):
    return {"symbol": sym, "bars": [], "gajjala": {"state": state, "setup": "kiss_fly"}}


def board():
    """Every surface of a GG5 payload, A+ and non-A+ rows side by side."""
    return {
        "tiles": [tile("AAA", DT.STATES[0]), tile("BBB", DT.STATES[1]), tile("CCC", "forming"),
                  tile("DDD", "stopped"), tile("EEE", "none")],
        "past_aplus": {"quiet": [{"symbol": "QQQ1", "text": "x", "why": "no_chart"}]},
        "table": {"rows": [{"symbol": "AAA", "tier_key": AT.TIERS[0]}, {"symbol": "PPP", "tier_key": "potential"},
                           {"symbol": "FFF", "tier_key": "forming"}, {"symbol": "RRR", "tier_key": "rest"}]},
        "track_record": {
            "days": [{"date": D11, "rows": [{"symbol": "AAA", "date": D11, "kind": GL.KINDS[1]},
                                            {"symbol": "POT", "date": D11, "kind": GL.KINDS[0]}]}],
            "aplus": {"days": [{"date": SESS, "rows": [{"symbol": "BBB", "date": SESS, "kind": GL.KINDS[1]}]}]}},
    }


def keys_of(plan):
    return [k for _, k in plan]


def strip_tags(x):
    if isinstance(x, dict):
        return {k: strip_tags(v) for k, v in x.items() if k not in TG.TAG_KEYS}
    if isinstance(x, list):
        return [strip_tags(v) for v in x]
    return x


def tagged_paths(x, path=""):
    """Every (path, key) where a TAG_KEY sits — the deep diff of a payload with vs without tags."""
    out = []
    if isinstance(x, dict):
        for k, v in x.items():
            if k in TG.TAG_KEYS:
                out.append((path, k))
            out += tagged_paths(v, f"{path}/{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            out += tagged_paths(v, f"{path}[{i}]")
    return out


# ── frozen names ───────────────────────────────────────────────────────────────────────────────────────────────
def test_tag_keys_are_frozen_and_equal_words_tag_words_keys():
    assert TG.TAG_KEYS == ("sf_text", "sf_title")
    assert tuple(W.tag_words(doc("YSXT"))) == TG.TAG_KEYS


def test_every_surface_is_one_of_rules_tag_surfaces():
    assert SFR.SF_TAG_SURFACES == ("sub_aplus_cards", "past_aplus_cards", "past_aplus_rows", "watch_aplus_rows",
                                   "all_strategies_aplus_rows", "track_record_aplus_rows")
    for s in SFR.SF_TAG_SURFACES:
        assert s in SRC                                              # each surface named where it is walked


# ── tag_map ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_tag_map_no_pairs_is_empty_with_ZERO_reads():
    rd = Reader([doc("AAA")])
    assert TG.tag_map([], read=rd) == {} and TG.tag_map(None, read=rd) == {}
    assert TG.tag_map([("", "AAA"), (SESS, None), "junk", (SESS,)], read=rd) == {}
    assert rd.calls == []


def test_tag_map_only_qualifying_docs_tag_with_the_words_engine():
    rd = Reader([doc("AAA"), doc("BBB", qualifies=False), doc("CCC", state="not_held", qualifies="yes")])
    m = TG.tag_map([(SESS, "AAA"), (SESS, "BBB"), (SESS, "CCC"), (SESS, "ZZZ")], read=rd)
    assert list(m) == [(SESS, "AAA")]
    assert m[(SESS, "AAA")] == W.tag_words(doc("AAA"))
    assert m[(SESS, "AAA")]["sf_text"] == SFR.SF_TAG_TEXT
    assert len(rd.calls) == 1                                        # ONE read for every pair


def test_tag_map_asks_once_per_distinct_pair():
    rd = Reader([doc("AAA")])
    TG.tag_map([(SESS, "AAA"), (SESS, "AAA"), (SESS, "aaa")], read=rd)
    assert rd.calls == [[(SESS, "AAA")]]


@pytest.mark.parametrize("rd", [Reader(answer=None), Reader(exc=RuntimeError("boom")), lambda pairs: ["x"]])
def test_NEGATIVE_tag_map_a_fault_is_None(rd):
    assert TG.tag_map([(SESS, "AAA")], read=rd) is None


def test_NEGATIVE_tag_map_a_raising_words_engine_is_None(monkeypatch):
    def boom(d):
        raise ValueError("x")
    monkeypatch.setattr(W, "tag_words", boom)
    assert TG.tag_map([(SESS, "AAA")], read=Reader([doc("AAA")])) is None


def test_tag_map_default_reader_is_store_qualifying_lazily(monkeypatch):
    import sys
    import types
    seen = []
    fake = types.ModuleType("chart_maps.stockfessor.store")
    fake.qualifying = lambda pairs: seen.append(list(pairs)) or {(SESS, "AAA"): doc("AAA")}
    monkeypatch.setitem(sys.modules, "chart_maps.stockfessor.store", fake)
    import chart_maps.stockfessor as pkg
    monkeypatch.setattr(pkg, "store", fake, raising=False)
    assert list(TG.tag_map([(SESS, "AAA")])) == [(SESS, "AAA")] and seen == [[(SESS, "AAA")]]


# ── plan_board ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_plan_board_every_aplus_surface_and_only_those():
    out = board()
    before = copy.deepcopy(out)
    plan = TG.plan_board(out, SESS, "kiss_fly")
    assert out == before                                             # the plan never mutates
    assert keys_of(plan) == [(SESS, "AAA"), (SESS, "BBB"), (SESS, "QQQ1"), (SESS, "AAA"), (D11, "AAA"),
                             (SESS, "BBB")]


def test_plan_board_tiles_in_aplus_or_triggered_only():
    plan = TG.plan_board({"tiles": [tile(s, s.lower()) for s in ("APLUS", "TRIGGERED", "STOPPED", "FORMING",
                                                                 "PARTIAL", "INVALID", "NONE")]}, SESS, "kiss_fly")
    assert keys_of(plan) == [(SESS, "APLUS"), (SESS, "TRIGGERED")]
    assert DT.STATES[:2] == ("aplus", "triggered")


@pytest.mark.parametrize("state", ["forming", "stopped", "none", "partial", "invalid", None])
def test_NEGATIVE_plan_board_a_non_aplus_tile_is_never_planned(state):
    assert TG.plan_board({"tiles": [tile("X", state)]}, SESS, "kiss_fly") == []


def test_plan_board_on_the_past_aplus_sub_every_tile_and_every_quiet_row():
    out = {"tiles": [tile("AAA", "past_aplus"), tile("BBB", None), {"symbol": "CCC"}],
           "past_aplus": {"quiet": [{"symbol": "Q1"}, {"symbol": "Q2"}]}}
    assert keys_of(TG.plan_board(out, SESS, GC.PAST_APLUS_SUB)) == [
        (SESS, "AAA"), (SESS, "BBB"), (SESS, "CCC"), (SESS, "Q1"), (SESS, "Q2")]
    assert keys_of(TG.plan_board(out, SESS, "kiss_fly")) == [(SESS, "Q1"), (SESS, "Q2")]


@pytest.mark.parametrize("tier", ["potential", "forming", "rest", None, "APLUS"])
def test_NEGATIVE_plan_board_table_only_the_aplus_tier(tier):
    assert AT.TIERS[0] == "aplus"
    assert TG.plan_board({"table": {"rows": [{"symbol": "X", "tier_key": tier}]}}, SESS, "all_strategies") == []


def test_plan_board_track_rows_aplus_only_keyed_by_the_rows_own_date():
    out = {"track_record": {"days": [{"rows": [{"symbol": "a", "date": D11, "kind": "aplus"}]}],
                            "aplus": {"days": [{"rows": [{"symbol": "B", "date": "2026-12-10", "kind": "aplus"}]}]}}}
    plan = TG.plan_board(out, SESS, GC.LEDGER_SUB)
    assert keys_of(plan) == [(D11, "A"), ("2026-12-10", "B")]
    assert (SESS, "A") not in keys_of(plan)                          # NEG: never the board session


def test_NEGATIVE_plan_board_track_a_potential_row_or_a_dateless_row_never():
    out = {"track_record": {"days": [{"rows": [{"symbol": "P", "date": D11, "kind": GL.KINDS[0]},
                                               {"symbol": "N", "date": None, "kind": "aplus"},
                                               {"symbol": "M", "kind": "aplus"}]}]}}
    assert TG.plan_board(out, SESS, GC.LEDGER_SUB) == []


def test_plan_board_the_same_row_object_is_planned_once():
    r = {"symbol": "A", "date": D11, "kind": "aplus"}
    out = {"track_record": {"days": [{"rows": [r]}], "aplus": {"days": [{"rows": [r]}]}}}
    assert len(TG.plan_board(out, SESS, GC.LEDGER_SUB)) == 1


@pytest.mark.parametrize("out", [
    None, [], "x", {"tiles": None}, {"tiles": "x"}, {"tiles": {"a": 1}}, {"tiles": [1, None, "x"]},
    {"tiles": [{"symbol": "A"}]}, {"tiles": [{"symbol": "A", "gajjala": "aplus"}]},
    {"past_aplus": None}, {"past_aplus": {"quiet": "x"}}, {"past_aplus": {"quiet": {"a": 1}}}, {"past_aplus": []},
    {"table": None}, {"table": {"rows": None}}, {"table": {"rows": [None, 3]}},
    {"track_record": None}, {"track_record": {"days": "x"}}, {"track_record": {"days": [None, {"rows": "x"}]}},
    {"track_record": {"aplus": None}}, {"track_record": {"aplus": {"days": {"rows": []}}}},
    {"tiles": [{"symbol": None, "gajjala": {"state": "aplus"}}, {"symbol": "", "gajjala": {"state": "aplus"}}]},
])
def test_NEGATIVE_plan_board_shape_guards_never_raise_and_plan_nothing(out):
    assert TG.plan_board(out, SESS, "kiss_fly") == []


# ── plan_watch ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_plan_watch_an_aplus_block_or_an_aplus_seat():
    rows = [{"symbol": "A", "aplus": {"chip": "🎯"}}, {"symbol": "B", "auto": {"why": WC.AUTO_APLUS_WHY}},
            {"symbol": "C", "auto": {"why": "potential"}}, {"symbol": "D", "auto": {"why": "rules"}},
            {"symbol": "E", "aplus": None, "auto": None}, {"symbol": "F", "aplus": "yes"}]
    assert keys_of(TG.plan_watch(rows, SESS)) == [(SESS, "A"), (SESS, "B")]


@pytest.mark.parametrize("row", [
    {"symbol": "P", "auto": {"why": "potential"}},                  # a 🤖 potential
    {"symbol": "R", "auto": {"why": "rules"}},                      # a ✅ rules row without aplus
    {"symbol": "H"},                                                # his own name without aplus
    {"symbol": "S", "auto": "aplus"},                               # a non-dict auto
])
def test_NEGATIVE_plan_watch_never_a_non_aplus_row(row):
    assert TG.plan_watch([row], SESS) == []


@pytest.mark.parametrize("rows", [None, "x", {"a": 1}, [None, 1, "x"], [{"aplus": {}}]])
def test_NEGATIVE_plan_watch_shape_guards(rows):
    assert TG.plan_watch(rows, SESS) == []


# ── apply ──────────────────────────────────────────────────────────────────────────────────────────────────────
TAG = {"sf_text": SFR.SF_TAG_TEXT, "sf_title": "🎓 ▲ reclaim 10:05 · in 5.24"}


@pytest.mark.parametrize("tags", [None, [], "x", 3, [(SESS, "A")]])
def test_NEGATIVE_apply_tags_not_a_dict_touches_nothing(tags):
    rows = [{"symbol": "A"}]
    assert TG.apply([(rows[0], (SESS, "A"))], tags) == 0 and rows == [{"symbol": "A"}]


def test_apply_sets_only_tag_keys_on_planned_rows_with_a_tag():
    a, b = {"symbol": "A", "x": 1}, {"symbol": "B"}
    n = TG.apply([(a, (SESS, "A")), (b, (SESS, "B"))], {(SESS, "A"): dict(TAG, extra="no")})
    assert n == 1 and a == {"symbol": "A", "x": 1, **TAG} and b == {"symbol": "B"}


def test_NEGATIVE_apply_a_tag_without_text_sets_nothing():
    a = {"symbol": "A"}
    assert TG.apply([(a, (SESS, "A"))], {(SESS, "A"): {"sf_text": "", "sf_title": "x"}}) == 0 and a == {"symbol": "A"}
    assert TG.apply([(a, (SESS, "A"))], {(SESS, "A"): "🎓"}) == 0 and a == {"symbol": "A"}


class RaisingTags(dict):
    """A tags mapping that raises on its 3rd lookup."""

    def __init__(self, *a):
        super().__init__(*a)
        self.n = 0

    def get(self, k, default=None):
        self.n += 1
        if self.n == 3:
            raise KeyError("third lookup")
        return super().get(k, default)

    __getitem__ = get


def test_NEGATIVE_apply_plan_then_apply_a_raise_on_the_3rd_lookup_assigns_NOTHING():
    rows = [{"symbol": s} for s in ("A", "B", "C", "D")]
    tags = RaisingTags({(SESS, s): TAG for s in ("A", "B", "C", "D")})
    assert TG.apply([(r, (SESS, r["symbol"])) for r in rows], tags) == 0
    assert all(set(r) == {"symbol"} for r in rows)


def test_NEGATIVE_apply_a_bad_plan_item_is_skipped_never_raises():
    a = {"symbol": "A"}
    assert TG.apply([None, ("x",), ("row", (SESS, "A")), (a, (SESS, "A"))], {(SESS, "A"): TAG}) == 1
    assert TG.apply("not a plan", {(SESS, "A"): TAG}) == 0


# ── tag_board / tag_watch ──────────────────────────────────────────────────────────────────────────────────────
def test_tag_board_empty_plan_is_ZERO_reads():
    rd = Reader([doc("A")])
    assert TG.tag_board({"tiles": [tile("A", "forming")]}, SESS, "kiss_fly", read=rd) == 0
    assert TG.tag_board(None, SESS, "kiss_fly", read=rd) == 0
    assert rd.calls == []


def test_tag_watch_empty_plan_is_ZERO_reads():
    rd = Reader([doc("A")])
    assert TG.tag_watch([{"symbol": "A", "auto": {"why": "potential"}}], SESS, read=rd) == 0
    assert TG.tag_watch(None, SESS, read=rd) == 0
    assert rd.calls == []


def test_tag_board_deep_diff_with_vs_without_tags_is_only_tag_keys():
    out = board()
    before = copy.deepcopy(out)
    rd = Reader([doc("AAA"), doc("BBB"), doc("QQQ1", qualifies=False), doc("AAA", D11), doc("CCC"), doc("PPP"),
                 doc("POT", D11)])
    n = TG.tag_board(out, SESS, "kiss_fly", read=rd)
    assert len(rd.calls) == 1
    assert strip_tags(out) == before                                 # every other byte unchanged
    paths = tagged_paths(out)
    assert paths == [("/tiles[0]", "sf_text"), ("/tiles[0]", "sf_title"), ("/tiles[1]", "sf_text"),
                     ("/tiles[1]", "sf_title"), ("/table/rows[0]", "sf_text"), ("/table/rows[0]", "sf_title"),
                     ("/track_record/days[0]/rows[0]", "sf_text"), ("/track_record/days[0]/rows[0]", "sf_title"),
                     ("/track_record/aplus/days[0]/rows[0]", "sf_text"),
                     ("/track_record/aplus/days[0]/rows[0]", "sf_title")]
    assert n == 5
    # NEG: forming / stopped / none tiles, the potential / forming / rest table rows, the 🧠 track row — no key
    assert all(set(t) == set(b) for t, b in zip(out["tiles"][2:], before["tiles"][2:]))
    assert out["table"]["rows"][1:] == before["table"]["rows"][1:]
    assert out["track_record"]["days"][0]["rows"][1] == before["track_record"]["days"][0]["rows"][1]
    assert out["past_aplus"]["quiet"] == before["past_aplus"]["quiet"]   # QQQ1 does not qualify
    json.dumps(out, allow_nan=False)


def test_tag_board_order_and_counts_never_move():
    out = board()
    order = [t["symbol"] for t in out["tiles"]]
    TG.tag_board(out, SESS, "kiss_fly", read=Reader([doc(s) for s in order]))
    assert [t["symbol"] for t in out["tiles"]] == order and len(out["table"]["rows"]) == 4


def test_NEGATIVE_tag_board_a_raising_reader_leaves_the_payload_byte_identical():
    out = board()
    before = json.dumps(out, sort_keys=True)
    assert TG.tag_board(out, SESS, "kiss_fly", read=Reader(exc=RuntimeError("x"))) == 0
    assert TG.tag_board(out, SESS, "kiss_fly", read=Reader(answer=None)) == 0
    assert json.dumps(out, sort_keys=True) == before


def test_tag_watch_tags_aplus_rows_only_and_keeps_every_other_byte():
    rows = [{"symbol": "A", "aplus": {"x": 1}}, {"symbol": "B", "auto": {"why": "aplus"}},
            {"symbol": "C", "auto": {"why": "potential"}}, {"symbol": "D"}]
    before = copy.deepcopy(rows)
    rd = Reader([doc("A"), doc("B", qualifies=False), doc("C"), doc("D")])
    assert TG.tag_watch(rows, SESS, read=rd) == 1
    assert rd.calls == [[(SESS, "A"), (SESS, "B")]]
    assert strip_tags(rows) == before and tagged_paths(rows) == [("[0]", "sf_text"), ("[0]", "sf_title")]
    assert rows[0]["sf_text"] == SFR.SF_TAG_TEXT


# ── source guards ──────────────────────────────────────────────────────────────────────────────────────────────
def test_source_reads_no_push_trade_alert_or_seat_code_and_no_reversal_word_trap():
    for bad in ("push", "trading", "notifications", "alerts", "runseat", "auto", "sort(", "sorted("):
        assert f"import {bad}" not in SRC and f"from chart_maps.{bad}" not in SRC
    assert ".sort(" not in SRC and "sorted(" not in SRC and "del " not in SRC and ".pop(" not in SRC
    assert not B_WORD.search(SRC) and "BUY" not in SRC
    assert "MongoClient" not in SRC
