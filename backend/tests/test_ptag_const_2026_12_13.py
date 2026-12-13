"""🅿️ tag study — ptag_const pins (design §3.2, MAIN-0, 2026-12-13). Hermetic."""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

from chart_maps.gajjala_watch import constants as WC
from scripts import pm_rotation_quick_2026_12_10 as PQ
from scripts import ptag_const as K
from scripts import resiliency_study as RS

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
SIBLINGS = ("ptag_cohort.py", "ptag_outcomes.py", "ptag_stats.py", "ptag_study.py")
ALLOWED = {0, 1, -1, 2, 100}


def stray_numbers(src: str) -> list:
    """Numeric literals outside ALLOWED (bools are not numbers here)."""
    out = []
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float) and n.value not in ALLOWED:
            out.append((n.lineno, n.value))
    return out


def typed_outside_allow_list(src: str) -> list:
    """Top-level names of ptag_const whose value carries a numeric literal outside ALLOWED and are not in K.TYPED."""
    bad = []
    for node in ast.parse(src).body:
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        names = []
        for t in targets:
            names += [e.id for e in (t.elts if isinstance(t, ast.Tuple) else [t]) if isinstance(e, ast.Name)]
        nums = [n.value for n in ast.walk(node.value) if isinstance(n, ast.Constant)
                and type(n.value) in (int, float) and n.value not in ALLOWED]
        if nums and not all(nm in K.TYPED for nm in names):
            bad.append(names)
    return bad


def null_bound_ok(bound: dict, prereg_text: str) -> bool:
    """A non-empty NULL_BOUND needs his dated HIS CALL 13 line in the prereg (never 'not answered')."""
    if not bound:
        return True
    line = next((ln for ln in prereg_text.splitlines() if "HIS CALL 13" in ln), "")
    return bool(line) and "not answered" not in line and any(ch.isdigit() for ch in line.split("HIS CALL 13", 1)[1])


def test_horizons_and_primary():
    assert list(K.HORIZONS) == sorted(set(K.HORIZONS))
    assert K.PRIMARY_K in K.HORIZONS
    assert K.TWIN_LOOKBACK == K.PRIMARY_K


def test_his_numbers_imported_by_name():
    assert K.LOOKBACK == WC.RUNNERS_KEEP_SESSIONS
    assert K.WIN_PCT == WC.RUNNERS_SEAT_APLUS_PCT == PQ.WIN_PCT
    assert K.CUT_PCT == PQ.CUT_PCT
    assert K.DRAWS == RS.DRAWS_DEFAULT and K.CI_PCT == RS.CI_PCT


def test_verdict_words_pinned():
    assert RS.verdict(K.MIN_DATES - 1, [1, 2]) == "too_small"
    assert RS.verdict(K.MIN_DATES, [1, 2]) == "separates"
    assert RS.verdict(K.MIN_DATES, [-2, -1]) == "inverted"
    assert RS.verdict(K.MIN_DATES, [-1, 1]) == "no_signal"
    words = {RS.verdict(K.MIN_DATES - 1, [1, 2]), RS.verdict(K.MIN_DATES, [1, 2]),
             RS.verdict(K.MIN_DATES, [-2, -1]), RS.verdict(K.MIN_DATES, [-1, 1])}
    assert words == set(K.RS_WORDS)
    assert set(K.WORDS) - set(K.RS_WORDS) == {"null"}


def test_verdict_short_of_dates_is_too_small_whatever_the_ci():
    for ci in ([5, 9], [-9, -5], [-1, 1], [0.001, 100]):
        assert RS.verdict(K.MIN_DATES - 1, ci) == "too_small"


def test_cells_and_null_bound_default():
    assert set(K.COUNT_CELLS) < set(K.CANDIDATE_CELLS)
    assert K.NULL_BOUND == {}
    assert null_bound_ok(K.NULL_BOUND, "")


def test_planted_null_bound_without_his_dated_line_fails():
    assert not null_bound_ok({"q1.trade": 0.1}, "HIS CALL 13 — not answered")
    assert not null_bound_ok({"q1.trade": 0.1}, "")
    assert null_bound_ok({"q1.trade": 0.1}, "HIS CALL 13 — Ajay 2026-12-14: 0.1R")


def test_labels_name_real_constants():
    for k, lab in K.LABELS.items():
        assert hasattr(K, k), k
        assert lab in ("his", "house", "MINE", "transport")
    for k in K.TYPED:
        assert k in K.LABELS


def test_no_stray_numbers_in_sibling_scripts():
    for f in SIBLINGS:
        assert stray_numbers((SCRIPTS / f).read_text(encoding="utf-8")) == [], f


@pytest.mark.parametrize("planted", ["X = 0.25\n", "Y = 10\n", "def f(a):\n    return a[:30]\n"])
def test_planted_number_in_a_sibling_is_flagged(planted):
    src = (SCRIPTS / "ptag_cohort.py").read_text(encoding="utf-8") + "\n" + planted
    assert stray_numbers(src)


def test_const_typed_numbers_only_under_the_allow_list():
    src = (SCRIPTS / "ptag_const.py").read_text(encoding="utf-8")
    assert typed_outside_allow_list(src) == []
    assert typed_outside_allow_list(src + "\nEXTRA_CUT = 0.3\n") == [["EXTRA_CUT"]]


def test_ask_is_his_message():
    assert K.ASK.startswith("Can you add an A+ page in Gajjalas like SI..")
    assert "CABO" in K.ASK and K.ASK.count("\n\n") == 2


def test_constants_block_shape():
    blk = K.constants_block()
    assert blk["REPEAT_MIN"] == {"value": 2, "label": "his"}
    assert blk["HORIZONS"]["value"] == list(K.HORIZONS)
