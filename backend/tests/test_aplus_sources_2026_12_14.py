"""Other A+ systems — the neutral registry and the ONE shape normaliser `chart_maps.aplus_sources` (SPEC lukaplus rev 2
§3.0, §3.2, WP be-page, 2026-12-14).

Ajay 2026-12-14, verbatim: "did the A+ scans finish are we adding tags now if the A+ is based on  Gajjals vs Stock fessor
and also can you pull A+ from Luks also please" · "Add Luks".

Hermetic: every adapter here is a FAKE module planted in sys.modules (the frozen §3.0 shape). The registry row of the real
adapter is pinned against the adapter's own KEY / TAG / NAME and contract tuples only when that module exists
(`pytest.importorskip`). NEGATIVES: every type case of §4 be-page [C2], junk entries never raise, a dead adapter answers a
fault entry (never nothing, never an empty "ok"), `shape` idempotent with `dropped` carried across two passes.
"""
from __future__ import annotations

import ast
import copy
import random
import re
import sys
import types
from pathlib import Path

import pytest

from chart_maps import aplus_sources as AS
from chart_maps.luk import constants as LC

SRC = Path(AS.__file__).read_text(encoding="utf-8")
B_WORD = re.compile("b" + "ounc", re.I)


def ring(**over) -> dict:
    r = {"id": "2026-12-11|ABC|pullback_reversal|aplus", "date": "2026-12-11", "at_et": "10:05",
         "setup": "pullback_reversal", "setup_label": "Pullback reversal", "trigger": 10.0, "line": "shadow",
         "rang_text": "rang 10:05 ET", "state": "stopped", "graded": True, "result": "stopped −1.0R",
         "detail": "filled 10.00 at 10:06 · stop 11:00", "best_pct": 3.0, "best_r": 0.6, "sessions": 1}
    r.update(over)
    return r


_DEFAULT = object()


def entry(names=_DEFAULT, **over) -> dict:
    e = {"key": "k1", "tag": "T", "name": "Nm", "state": "ok", "fault_text": "", "empty_text": "No T Nm A+.",
         "tag_title": "T = a Nm A+.", "rule_text": "T rows are Nm's.", "best_span": "span words",
         "names": {"ABC": [ring()]} if names is _DEFAULT else names}
    e.update(over)
    return e


# ── ring_shape ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_ring_shape_keeps_a_good_ring_exactly():
    r = ring()
    got = AS.ring_shape(r)
    assert got == r and tuple(got) == AS.RING_KEYS


def test_ring_shape_drops_unknown_keys_and_fills_missing_ones():
    got = AS.ring_shape(dict(ring(), extra="x", symbol="ABC"))
    assert tuple(got) == AS.RING_KEYS and "extra" not in got
    bare = AS.ring_shape({"date": "2026-12-14"})
    assert tuple(bare) == AS.RING_KEYS
    assert bare["result"] == AS.RESULT_UNREADABLE and bare["graded"] is False and bare["best_pct"] is None
    assert bare["detail"] == bare["setup_label"] == bare["rang_text"] == ""
    assert bare["id"] is None and bare["at_et"] is None and bare["sessions"] is None and bare["trigger"] is None


@pytest.mark.parametrize("bad", [None, 5, "x", [], ring])
def test_NEGATIVE_ring_shape_not_a_dict_is_none(bad):
    assert AS.ring_shape(bad) is None


@pytest.mark.parametrize("d", [20261214, "soon", None, "", "2026-13-01", [], 3.5, True])
def test_NEGATIVE_ring_shape_no_iso_date_is_none(d):
    assert AS.ring_shape(ring(date=d)) is None


def test_ring_shape_every_field_none_is_refused_for_no_date():
    assert AS.ring_shape({k: None for k in AS.RING_KEYS}) is None


@pytest.mark.parametrize("res", [5, [], "", "   ", None, {}, True])
def test_NEGATIVE_ring_shape_a_result_that_is_not_a_word_reads_result_not_readable(res):
    got = AS.ring_shape(ring(result=res))
    assert got["result"] == AS.RESULT_UNREADABLE and got["graded"] is False and got["best_pct"] is None


@pytest.mark.parametrize("k,bad", [("detail", {}), ("setup_label", 7), ("rang_text", None), ("detail", ["a"])])
def test_NEGATIVE_ring_shape_text_fields_not_a_str_are_empty(k, bad):
    assert AS.ring_shape(ring(**{k: bad}))[k] == ""


@pytest.mark.parametrize("k", ["id", "at_et", "setup", "line", "state"])
@pytest.mark.parametrize("bad", [5, {}, None, True])
def test_NEGATIVE_ring_shape_str_or_none_fields(k, bad):
    assert AS.ring_shape(ring(**{k: bad}))[k] is None


@pytest.mark.parametrize("k", ["trigger", "best_pct", "best_r"])
@pytest.mark.parametrize("bad", ["x", float("nan"), float("inf"), float("-inf"), True, False, None, [1.0]])
def test_NEGATIVE_ring_shape_numbers_finite_never_a_bool(k, bad):
    assert AS.ring_shape(ring(**{k: bad}))[k] is None


def test_ring_shape_an_int_number_is_kept_as_a_float():
    got = AS.ring_shape(ring(trigger=10, best_pct=-4, best_r=0))
    assert got["trigger"] == 10.0 and got["best_pct"] == -4.0 and got["best_r"] == 0.0


@pytest.mark.parametrize("bad", [-1, "3", True, 2.0, None, float("nan")])
def test_NEGATIVE_ring_shape_sessions_int_ge_zero(bad):
    assert AS.ring_shape(ring(sessions=bad))["sessions"] is None


def test_ring_shape_sessions_zero_is_kept():
    assert AS.ring_shape(ring(sessions=0))["sessions"] == 0


@pytest.mark.parametrize("g,want", [(True, True), (1, False), ("yes", False), (None, False), (False, False)])
def test_ring_shape_graded_is_true_only_on_the_boolean(g, want):
    assert AS.ring_shape(ring(graded=g))["graded"] is want


# ── shape ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_shape_a_good_entry_is_read_keys_plus_dropped():
    got = AS.shape(entry())
    assert tuple(k for k in got if k != AS.DROPPED) == AS.READ_KEYS and got[AS.DROPPED] == 0
    assert got["names"] == {"ABC": [ring()]}


@pytest.mark.parametrize("over", [{"key": ""}, {"key": 5}, {"tag": None}, {"name": "  "}, {"state": "maybe"},
                                  {"state": None}])
def test_NEGATIVE_shape_not_a_source_read_is_none(over):
    assert AS.shape(entry(**over)) is None


@pytest.mark.parametrize("bad", [None, [], "x", 5, set()])
def test_NEGATIVE_shape_not_a_dict_is_none(bad):
    assert AS.shape(bad) is None


def test_NEGATIVE_shape_text_keys_not_a_str_are_empty():
    got = AS.shape(entry(empty_text=5, tag_title=None, rule_text=[], best_span={}))
    assert got["empty_text"] == got["tag_title"] == got["rule_text"] == got["best_span"] == ""


def test_NEGATIVE_shape_a_fault_with_no_line_gets_the_registry_line_and_no_names():
    got = AS.shape(entry(state="fault", names={"ABC": [ring()]}))
    assert got["state"] == "fault" and got["names"] == {}
    assert got["fault_text"] == AS.FAULT_TEXT.format(tag="T", name="Nm")
    own = AS.shape(entry(state="fault", fault_text="own line"))
    assert own["fault_text"] == "own line"


@pytest.mark.parametrize("names", [[], ["ABC"], None, "ABC", 5])
def test_NEGATIVE_shape_ok_with_names_not_a_dict_is_a_fault_never_an_empty_ok(names):
    got = AS.shape(entry(names=names))
    assert got["state"] == "fault" and got["names"] == {} and got["fault_text"]


def test_NEGATIVE_shape_bad_symbols_and_rings_are_refused_and_counted():
    names = {5: [ring()], "": [ring()], "  ": [ring()], "BAD": "x", " abc ": [ring(), "junk", ring(date="soon"),
                                                                              ring(date="2026-12-12", at_et="09:31")],
             "EMPTY": [], "ALLBAD": [None, {"date": 1}]}
    got = AS.shape(entry(names=names, dropped=2))
    assert list(got["names"]) == ["ABC"]
    assert [r["date"] for r in got["names"]["ABC"]] == ["2026-12-12", "2026-12-11"]     # newest first, re-sorted
    # 2 carried + 4 symbols refused (5, "", "  ", "BAD") + 2 rings of ABC + 2 rings of ALLBAD
    assert got[AS.DROPPED] == 2 + 4 + 2 + 2


def test_shape_newest_first_by_date_then_time_whatever_the_adapter_sent():
    rs = [ring(date="2026-12-01", at_et="15:00"), ring(date="2026-12-11", at_et=None),
          ring(date="2026-12-11", at_et="10:30"), ring(date="2026-12-11", at_et="09:45")]
    got = AS.shape(entry(names={"ABC": rs}))["names"]["ABC"]
    assert [(r["date"], r["at_et"]) for r in got] == [("2026-12-11", "10:30"), ("2026-12-11", "09:45"),
                                                      ("2026-12-11", None), ("2026-12-01", "15:00")]


def test_shape_two_spellings_of_one_symbol_are_one_name():
    got = AS.shape(entry(names={"abc": [ring()], "ABC": [ring(date="2026-12-12")]}))
    assert list(got["names"]) == ["ABC"] and len(got["names"]["ABC"]) == 2


@pytest.mark.parametrize("d", [-1, "3", True, None, 1.5])
def test_NEGATIVE_shape_a_bad_dropped_is_zero(d):
    assert AS.shape(entry(dropped=d))[AS.DROPPED] == 0


def test_shape_is_idempotent_and_keeps_dropped_across_two_passes():
    raw = entry(names={"abc": [ring(), "junk", ring(best_pct=float("nan"))], 5: [ring()]})
    once = AS.shape(raw)
    twice = AS.shape(copy.deepcopy(once))
    assert once == twice and once[AS.DROPPED] == 2
    fault = AS.shape(entry(names=["x"]))
    assert AS.shape(copy.deepcopy(fault)) == fault


def _junk(rng, depth=0):
    pool = [None, True, False, 0, -1, 3, 2.5, float("nan"), float("inf"), "", "x", "2026-12-11", "soon", [], {},
            object(), b"bytes", ("t",)]
    if depth < 3:
        pool += [[_junk(rng, depth + 1) for _ in range(rng.randint(0, 3))],
                 {rng.choice(["key", "tag", "name", "state", "names", "date", "result", 5, None]): _junk(rng, depth + 1)
                  for _ in range(rng.randint(0, 4))}]
    return rng.choice(pool)


def test_NEGATIVE_shape_never_raises_on_arbitrary_input():
    rng = random.Random(1214)
    for _ in range(400):
        e = entry()
        for k in rng.sample(list(e) + ["dropped", "extra"], rng.randint(1, 4)):
            e[k] = _junk(rng)
        if rng.random() < 0.5:
            e["names"] = {rng.choice(["A", "b", 5, ""]): [_junk(rng) for _ in range(3)]}
        got = AS.shape(e)
        assert got is None or (set(got) == set(AS.READ_KEYS) | {AS.DROPPED} and got == AS.shape(copy.deepcopy(got)))
        AS.ring_shape(_junk(rng))


def test_NEGATIVE_shape_a_dict_that_raises_on_read_is_none():
    class Boom(dict):
        def get(self, *a, **k):
            raise RuntimeError("boom")
    assert AS.shape(Boom(entry())) is None


# ── down / clean / read ─────────────────────────────────────────────────────────────────────────────────────────
def test_down_is_a_shaped_fault_entry():
    d = AS.down("k1", "T", "Nm")
    assert set(d) == set(AS.READ_KEYS) | {AS.DROPPED} and d["state"] == "fault" and d["names"] == {}
    assert d["fault_text"] == AS.FAULT_TEXT.format(tag="T", name="Nm")
    assert d["rule_text"] == d["tag_title"] == d["best_span"] == "" and d[AS.DROPPED] == 0
    assert AS.shape(d) == d


@pytest.mark.parametrize("over", [{"key": "k2"}, {"tag": "U"}, {"name": "Other"}])
def test_NEGATIVE_clean_refuses_another_systems_answer(over):
    assert AS.clean(entry(**over), "k1", "T", "Nm") is None
    assert AS.clean(entry(), "k1", "T", "Nm") is not None


def _plant(monkeypatch, name, fn):
    m = types.ModuleType(name)
    m.read = fn
    monkeypatch.setitem(sys.modules, name, m)


def test_read_one_shaped_dict_per_adapter_in_registry_order(monkeypatch):
    seen = []
    _plant(monkeypatch, "fake_aplus_a", lambda win: seen.append(win) or entry())
    _plant(monkeypatch, "fake_aplus_b", lambda win: entry(key="k2", tag="U", name="Two", names={}))
    win = ("2026-12-11", "2026-12-14")
    got = AS.read(win, adapters=(("fake_aplus_a", "k1", "T", "Nm"), ("fake_aplus_b", "k2", "U", "Two")))
    assert [g["key"] for g in got] == ["k1", "k2"] and [g["state"] for g in got] == ["ok", "ok"]
    assert seen == [list(win)] and isinstance(seen[0], list)


def test_NEGATIVE_read_a_dead_adapter_answers_a_fault_entry_never_nothing(monkeypatch):
    def boom(win):
        raise RuntimeError("store down")
    _plant(monkeypatch, "fake_aplus_boom", boom)
    _plant(monkeypatch, "fake_aplus_junk", lambda win: ["not", "a", "read"])
    _plant(monkeypatch, "fake_aplus_other", lambda win: entry(key="zz"))
    monkeypatch.setitem(sys.modules, "fake_aplus_gone", None)                  # the import raises
    reg = (("fake_aplus_boom", "k1", "T", "Nm"), ("fake_aplus_junk", "k2", "T", "Nm"),
           ("fake_aplus_other", "k3", "T", "Nm"), ("fake_aplus_gone", "k4", "T", "Nm"),
           ("no.such.module.anywhere", "k5", "T", "Nm"))
    got = AS.read(["2026-12-14"], adapters=reg)
    assert [g["key"] for g in got] == ["k1", "k2", "k3", "k4", "k5"]
    for g in got:
        assert g == AS.down(g["key"], "T", "Nm")


def test_NEGATIVE_read_never_raises_on_a_bad_registry_or_window(monkeypatch):
    _plant(monkeypatch, "fake_aplus_a", lambda win: entry())
    assert AS.read(["x"], adapters=5) == []
    assert AS.read(["x"], adapters=[("fake_aplus_a",), None, ("fake_aplus_a", "k1", "T", "Nm")])[0]["state"] == "ok"
    assert AS.read(5, adapters=(("fake_aplus_a", "k1", "T", "Nm"),))[0]["state"] == "ok"


# ── the registry ────────────────────────────────────────────────────────────────────────────────────────────────
def test_registry_row_is_built_from_the_systems_own_constants():
    assert len(AS.ADAPTERS) == 1
    mod, key, tag, name = AS.ADAPTERS[0]
    assert mod == "chart_maps.luk.aplus_rows" and key == LC.LUK_TAB
    assert tag == LC.LUK_TAB_LABEL.split(" ", 1)[0] and name == "Luk"
    assert AS.STATES == ("ok", "fault") and len(AS.READ_KEYS) == len(set(AS.READ_KEYS))
    assert len(AS.RING_KEYS) == len(set(AS.RING_KEYS))


def test_JOINT_registry_and_contract_equal_the_adapters_own():
    LR = pytest.importorskip("chart_maps.luk.aplus_rows")
    mod, key, tag, name = AS.ADAPTERS[0]
    assert (LR.KEY, LR.TAG, LR.NAME) == (key, tag, name)
    assert tuple(LR.READ_KEYS) == AS.READ_KEYS and tuple(LR.RING_KEYS) == AS.RING_KEYS
    assert tuple(LR.STATES) == AS.STATES
    assert LR.FAULT_TEXT == AS.FAULT_TEXT.format(tag=tag, name=name)
    assert LR.EMPTY_TEXT == AS.EMPTY_TEXT.format(tag=tag, name=name)


# ── source guards ───────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_source_guards():
    tree = ast.parse(SRC)
    mods = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods += [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            mods.append(n.module or "")
    assert sorted(mods) == ["__future__", "datetime", "importlib", "logging", "math", "typing"], mods
    for bad in ("gajjala_watch", "push", "trading", "pymongo", "requests", "httpx", "alpaca", "massive"):
        assert bad not in " ".join(mods), bad
    assert not B_WORD.search(SRC)
    assert not re.search(r"\bedge\b", SRC, re.I)
