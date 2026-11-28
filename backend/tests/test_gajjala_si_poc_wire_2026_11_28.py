"""🎯 POC sub — the backend wiring (SPEC sipoc rev 2 §3.5 / §4.3, WP be-wire). Negatives first-class.

Ajay 2026-11-28, verbatim: "Create a new tab for POC and track it please.. Just to check if POC is actually working
out... Track them on the SI tab stocks only.."

The sibling modules (si_poc / si_poc_tab) are STUBS in sys.modules here; one importorskip test builds every sub with
the real ones. Hermetic: FakeColl stores only.
"""
from __future__ import annotations

import ast
import json
import re
import sys
import types
from pathlib import Path

import pytest

import chart_maps.gajjala as PKG
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import nightly as NG
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import variant as V
from tests.test_gajjala_divergence_tab_2026_11_18 import NOW, read_doc, rec
from tests.test_gajjala_divergence_tab_2026_11_18 import store as dv_store
from tests.test_gajjala_store import fake_store

POC = GC.POC_SUB
TAB_MOD = "chart_maps.gajjala.si_poc_tab"
NIGHT_MOD = "chart_maps.gajjala.si_poc"
STUB_BLOCK = {"title": "stub poc block", "cards": []}
STUB_FAULT = "stub fault text"

# the contracts.mjs shape of SUBS — a Python copy of its two regexes (as tests/test_gajjala_constants.py)
_SUBS_BLOCK = re.compile(r"^SUBS = \(([\s\S]*?)\)\n", re.M)
_SUBS_TRIPLE = re.compile(r'\(\s*"([a-z_]+)"\s*,\s*"([^"]+)"\s*,\s*"([^"]+)"\s*\)')

# spec §6 R6 — the text-level source guards the nightly edit must never trip
R6_WORDS = ("short_interest", "si_map", "si_block", "si_text", "si_read", "pct_of_float", "days_to_cover",
            "gajjala_watch", "reg_sho", "entry_check", "tile_prior_payload", "RS_TILE_PRIOR_", "breakout_state",
            "b" + "ounc")


# ── stubs ─────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def poc_stub(monkeypatch):
    calls = []
    mod = types.ModuleType(TAB_MOD)
    mod.FAULT_TEXT = STUB_FAULT
    mod.raise_it = False

    def block(st, session, now, **kw):
        calls.append({"st": st, "session": session, "now": now, **kw})
        if mod.raise_it:
            raise RuntimeError("stub down")
        return dict(STUB_BLOCK)

    mod.block = block
    mod.calls = calls
    monkeypatch.setitem(sys.modules, TAB_MOD, mod)
    monkeypatch.setattr(PKG, "si_poc_tab", mod, raising=False)
    return mod


def _no_tab_module(monkeypatch):
    monkeypatch.setitem(sys.modules, TAB_MOD, None)                # an import of it now raises ImportError
    monkeypatch.delattr(PKG, "si_poc_tab", raising=False)


def _st():
    return dv_store([rec("AAA"), rec("BBB", bar_t="10:25")], [read_doc("AAA"), read_doc("BBB")])


def board(st, sub=POC, **kw):
    return GT.build(sub, now=kw.pop("now", NOW), store=st, owner=kw.pop("owner", True), **kw)


def _dump(out):
    return json.dumps(out, default=str, sort_keys=True)


# ── constants ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_subs_hold_poc_right_after_high_si_and_before_premarket():
    keys = [k for k, _e, _l in GC.SUBS]
    i = keys.index(POC)
    assert GC.SUBS[i] == ("poc", "🎯", "POC")
    assert keys[i - 1] == GC.HIGH_SI_SUB and keys[i + 1] == "premarket"
    assert GC.SUBS[i - 1] == ("high_si", "🩳", "High SI") and GC.SUBS[i + 1] == ("premarket", "☀️", "Premarket")
    assert keys.count(POC) == 1


def test_poc_sub_constant_and_gg5_only():
    assert GC.POC_SUB == "poc"
    assert GC.GG5_ONLY_SUBS[-1] == GC.POC_SUB
    assert GC.GG5_ONLY_SUBS == (GC.TABLE_SUB, GC.DIVERGENCE_SUB, GC.DIVERGING_SUB, GC.HIGH_SI_SUB, GC.POC_SUB)
    assert GC.DEFAULT_SUB != GC.POC_SUB                                  # NEGATIVE: the default never moved
    assert POC in GT.SUB_KEYS and GT.SUB_META[POC] == ("🎯", "POC")


def test_subs_literal_still_parses_with_the_contracts_regexes():
    src = Path(GC.__file__).read_text(encoding="utf-8")
    m = _SUBS_BLOCK.search(src)
    assert m, "SUBS literal lost its contracts shape"
    py = [tuple(t) for t in _SUBS_TRIPLE.findall(m.group(1))]
    assert py == [tuple(x) for x in GC.SUBS]
    lines = [ln for ln in m.group(1).splitlines() if ln.strip()]
    for line in lines[:-1]:                                              # every inner line ends with a comma
        assert line.rstrip().endswith(","), line
    assert '        ("poc", "🎯", "POC"),' in lines                      # the new line, alone, comma-terminated


def test_NEGATIVE_the_regex_copy_rejects_a_poc_line_without_a_comma():
    src = 'SUBS = (("high_si", "🩳", "High SI"),\n        ("poc", "🎯", "POC")   # x\n        ("a", "b", "C"))\n'
    m = _SUBS_BLOCK.search(src)
    assert m is not None and [t[0] for t in _SUBS_TRIPLE.findall(m.group(1))] == ["high_si", "poc", "a"]
    assert _SUBS_BLOCK.search('SUBS = (("poc", "🎯", "POC"))   # trailing comment\n') is None


# ── the board ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_sub_poc_on_gg5_serves_the_block_no_tiles_and_a_countless_chip(poc_stub):
    out = board(_st())
    assert out["sub"] == POC and out["sub_resolved_from"] == "param"
    assert out["poc"] == STUB_BLOCK and out["tiles"] == [] and out["empty_note"] is None
    chip = next(s for s in out["subs"] if s["key"] == POC)
    assert (chip["emoji"], chip["label"], chip["count"]) == ("🎯", "POC", None)
    c = poc_stub.calls[-1]
    assert c["session"] == NOW.date() and c["now"] == NOW and c["lim"] == GC.TILE_LIMIT_DEFAULT
    assert set(c) >= {"st", "session", "now", "lim", "span", "is_today", "in_window", "reads_by", "v"}
    assert V.is_gg5(V.of(c["v"]))


def test_the_strip_puts_poc_right_after_high_si_on_gg5(poc_stub):
    keys = [s["key"] for s in board(_st(), GC.DEFAULT_SUB)["subs"]]
    assert keys.index(POC) == keys.index(GC.HIGH_SI_SUB) + 1


def test_NEGATIVE_no_other_sub_carries_a_poc_key(poc_stub):
    st = _st()
    for k, _e, _l in GC.SUBS:
        if k != POC:
            assert "poc" not in board(st, k), k
    assert poc_stub.calls == []                                          # NEGATIVE: no POC read on another sub's GET


@pytest.mark.parametrize("variant", [V.GG1, V.GGA], ids=["gg1", "gga"])
def test_NEGATIVE_other_pages_fail_open_and_omit_the_chip(poc_stub, variant):
    out = board(_st(), POC, variant=variant)
    assert out["sub"] == GC.DEFAULT_SUB and out["sub_resolved_from"] == "default" and "poc" not in out
    assert POC not in [s["key"] for s in out["subs"]]
    assert poc_stub.calls == []


def test_NEGATIVE_resolve_sub_fails_open_off_gg5_only():
    kw = dict(store=_st(), session=NOW.date(), reads_by={}, listed={}, pm_syms=set(), post_syms=set(), potentials=[])
    assert GT.resolve_sub(POC, "", **kw) == (POC, "param")
    assert GT.resolve_sub(POC, "", v=V.GG1, **kw) == (GC.DEFAULT_SUB, "default")
    assert GT.resolve_sub(POC, "", v=V.GGA, **kw) == (GC.DEFAULT_SUB, "default")


def test_NEGATIVE_a_raising_block_serves_none_and_the_fault_text(poc_stub):
    poc_stub.raise_it = True
    out = board(_st())
    assert out["poc"] is None and out["empty_note"] == STUB_FAULT and out["tiles"] == []
    assert next(s for s in out["subs"] if s["key"] == POC)["count"] is None


# ── the day picker carrier [C2] ───────────────────────────────────────────────────────────────────────────────────
def test_span_is_handed_to_the_block_as_given(poc_stub):
    board(_st(), span="2026-11-24")
    assert poc_stub.calls[-1]["span"] == "2026-11-24"


def test_no_span_hands_an_empty_string(poc_stub):
    board(_st())
    assert poc_stub.calls[-1]["span"] == ""


@pytest.mark.parametrize("bad", [None, 20261124, object()], ids=["none", "int", "object"])
def test_NEGATIVE_a_non_string_span_hands_an_empty_string(poc_stub, bad):
    board(_st(), span=bad)
    assert poc_stub.calls[-1]["span"] == ""


def test_NEGATIVE_the_same_span_on_high_si_leaves_that_board_unchanged(poc_stub):
    st = _st()
    assert _dump(board(st, GC.HIGH_SI_SUB, span="2026-11-24")) == _dump(board(st, GC.HIGH_SI_SUB))
    assert poc_stub.calls == []


# ── no sort change ────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_no_other_sub_moves_with_or_without_the_poc_module(monkeypatch, poc_stub):
    st = _st()
    others = [k for k, _e, _l in GC.SUBS if k != POC]
    with_mod = {k: board(st, k) for k in others}
    _no_tab_module(monkeypatch)
    without = {k: board(st, k) for k in others}
    assert any(with_mod[k]["tiles"] for k in others)                     # the check is not vacuous
    for k in others:
        assert _dump(with_mod[k]["tiles"]) == _dump(without[k]["tiles"]), k
        assert [s["key"] for s in with_mod[k]["subs"]] == [s["key"] for s in without[k]["subs"]], k


# ── the nightly fence ─────────────────────────────────────────────────────────────────────────────────────────────
def _night_stub(monkeypatch, order, record):
    mod = types.ModuleType(NIGHT_MOD)

    def record_night(now, **kw):
        order.append("si_poc")
        return record(now)

    mod.record_night = record_night
    monkeypatch.setitem(sys.modules, NIGHT_MOD, mod)
    monkeypatch.setattr(PKG, "si_poc", mod, raising=False)
    return mod


def _main(monkeypatch, capsys, record, *, steps="grade", stub=True):
    order = []
    monkeypatch.setattr(ST, "default", lambda: fake_store())
    monkeypatch.setattr(NG, "run", lambda *a, **k: {"errors": []})
    monkeypatch.setattr(NG, "grade_1m", lambda now, **k: {})
    monkeypatch.setattr(NG, "grade_audited", lambda now, **k: {})
    from chart_maps.gajjala import divergence as DV
    from chart_maps.gajjala import gg_like_track as GLT
    from chart_maps.gajjala import high_si as HS
    from chart_maps.gajjala import si_track as SIT
    from chart_maps.gajjala import vol_dried as VD
    from chart_maps.gajjala_watch import runtrack as RTK
    monkeypatch.setattr(DV, "grade_divergence", lambda now, **k: {})
    monkeypatch.setattr(VD, "grade_night", lambda now, **k: order.append("vol_dried") or {})
    monkeypatch.setattr(SIT, "record_night", lambda now, **k: order.append("si_track") or {})
    monkeypatch.setattr(HS, "source_audit_night", lambda now, **k: order.append("si_audit") or {})
    monkeypatch.setattr(GLT, "record_night", lambda now, **k: order.append("gg_like") or {})
    monkeypatch.setattr(RTK, "nightly", lambda now, **k: order.append("runtrack") or {})
    if stub:
        _night_stub(monkeypatch, order, record)
    code = NG.main(["--steps", steps])
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    return code, out, order


def test_nightly_runs_poc_after_si_audit_and_before_gg_like(monkeypatch, capsys):
    code, out, order = _main(monkeypatch, capsys, lambda now: {"cards": 2, "stats": True})
    assert code == 0 and out["errors"] == [] and out["gajjala_si_poc"] == {"cards": 2, "stats": True}
    assert order == ["vol_dried", "si_track", "si_audit", "si_poc", "gg_like", "runtrack"]


def test_NEGATIVE_a_raising_record_night_never_reaches_errors_or_the_exit_code(monkeypatch, capsys):
    def boom(now):
        raise RuntimeError("down")
    code, out, order = _main(monkeypatch, capsys, boom)
    assert code == 0 and out["errors"] == [] and out["gajjala_si_poc"] == {"error": "record: RuntimeError"}
    assert order[-2:] == ["gg_like", "runtrack"]                         # the neighbours after it still run


def test_NEGATIVE_a_broken_module_is_fenced_too(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, NIGHT_MOD, None)
    monkeypatch.delattr(PKG, "si_poc", raising=False)
    code, out, order = _main(monkeypatch, capsys, None, stub=False)
    assert code == 0 and out["errors"] == [] and out["gajjala_si_poc"]["error"].startswith("record: ")
    assert "gg_like" in order


def test_NEGATIVE_without_the_grade_step_poc_is_not_called(monkeypatch, capsys):
    code, out, order = _main(monkeypatch, capsys, lambda now: {"cards": 0}, steps="floats")
    assert code == 0 and "si_poc" not in order and "gajjala_si_poc" not in out


def test_NEGATIVE_steps_unchanged():
    assert NG.STEPS == ("floats", "halts", "history", "bases", "grade")


def _nightly_src() -> str:
    return Path(NG.__file__).read_text(encoding="utf-8")


def test_the_nightly_names_si_poc_inside_exactly_one_try():
    src = _nightly_src()
    tree = ast.parse(src)
    tries = [n for n in ast.walk(tree) if isinstance(n, ast.Try)]
    hits = [t for t in tries if "si_poc" in (ast.get_source_segment(src, t) or "")]
    assert len(hits) == 1
    seg = ast.get_source_segment(src, hits[0])
    assert "from . import si_poc as" in seg and '"gajjala_si_poc"' in seg and "record: " in seg
    code = src.split('"""', 2)[2]                                        # past the module docstring
    assert code.count("import si_poc") == 1                              # NEGATIVE: no import outside the fence


def test_NEGATIVE_the_nightly_edit_holds_none_of_the_r6_words():
    src = _nightly_src()
    tree = ast.parse(src)
    seg = next(ast.get_source_segment(src, t) for t in ast.walk(tree)
               if isinstance(t, ast.Try) and "si_poc" in (ast.get_source_segment(src, t) or ""))
    doc = ast.get_docstring(tree) or ""
    para = doc[doc.index("🎯 POC record"):]
    para = para.split("\n\n", 1)[0]
    for text in (seg, para):
        for w in R6_WORDS:
            assert w not in text, w
    # and the matcher itself trips on a planted word
    assert any(w in "x = gajjala_watch" for w in R6_WORDS)


# ── with the real sibling modules ─────────────────────────────────────────────────────────────────────────────────
def test_with_the_real_modules_every_sub_builds_hermetically():
    pytest.importorskip(TAB_MOD)
    st = _st()
    for k, _e, _l in GC.SUBS:
        out = board(st, k)
        assert out["sub"] == k, k
    out = board(st, POC)
    assert "poc" in out and out["tiles"] == []
