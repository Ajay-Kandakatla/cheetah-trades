"""🅿️ tag study — repair 2026-12-13 (audit defect 2): freeze 1 refuses without a pre-registration, and a freeze 1 is
never matched without the same prereg. Before the repair `freeze(out, 1, prereg=None)` wrote `prereg: None` and
`check_freeze(out, 1, prereg=None)` returned True. Hermetic: tmp files only, no Mongo, no key."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts import ptag_cohort as CO
from scripts import ptag_const as K
from scripts import ptag_study as PS
from tests.test_ptag_const_2026_12_13 import null_bound_ok

NOW = datetime(2026, 12, 13, 22, 0, tzinfo=timezone.utc)      # Sunday 17:00 ET — outside the clock guard
REPO = Path(__file__).resolve().parents[2]
CELLS_LINE = "Candidate cells, in order:"


def _inputs(out) -> None:
    for f in PS.FREEZE_FILES[1]:
        Path(out, f).write_text(json.dumps({"live": [], "family_k": 0}) if f == "floors.json" else "{}")


def _prereg(tmp_path, text=None) -> str:
    p = tmp_path / "prereg.md"
    p.write_text(text if text is not None else K.ASK + "\n" + " ".join(K.CANDIDATE_CELLS) + "\n", encoding="utf-8")
    return str(p)


def test_freeze_one_hashes_the_prereg_and_checks_it(tmp_path):
    out = str(tmp_path / "out")
    os.makedirs(out)
    _inputs(out)
    pre = _prereg(tmp_path)
    PS.freeze(out, 1, prereg=pre)
    body = CO.jload(os.path.join(out, "freeze1.json"))["files"]
    assert body["prereg"] == hashlib.sha256(Path(pre).read_bytes()).hexdigest()
    assert PS.check_freeze(out, 1, prereg=pre)


@pytest.mark.parametrize("case", ["none", "missing", "no_ask", "no_cell"])
def test_freeze_one_refuses_without_a_usable_prereg(tmp_path, case):
    out = str(tmp_path / "out")
    os.makedirs(out)
    _inputs(out)
    pre = {"none": None,
           "missing": str(tmp_path / "absent.md"),
           "no_ask": _prereg(tmp_path, " ".join(K.CANDIDATE_CELLS)),
           "no_cell": _prereg(tmp_path, K.ASK + "\n" + " ".join(K.CANDIDATE_CELLS[:-1]))}[case]
    with pytest.raises(CO.FreezeError):
        PS.freeze(out, 1, prereg=pre)
    assert not os.path.exists(os.path.join(out, "freeze1.json"))


def test_cli_freeze_without_prereg_exits_freeze(tmp_path):
    out = str(tmp_path / "out")
    os.makedirs(out)
    _inputs(out)
    assert PS.main(["--stage", "freeze", "--out", out], now=NOW) == K.EXIT_FREEZE
    assert not os.path.exists(os.path.join(out, "freeze1.json"))
    assert PS.main(["--stage", "freeze", "--out", out, "--prereg", _prereg(tmp_path)], now=NOW) == K.EXIT_OK


def test_a_good_freeze_is_never_matched_without_the_same_prereg(tmp_path):
    out = str(tmp_path / "out")
    os.makedirs(out)
    _inputs(out)
    pre = _prereg(tmp_path)
    PS.freeze(out, 1, prereg=pre)
    assert not PS.check_freeze(out, 1, prereg=None)
    assert not PS.check_freeze(out, 1, prereg=str(tmp_path / "absent.md"))
    Path(pre).write_text(Path(pre).read_text(encoding="utf-8") + " ", encoding="utf-8")   # one byte later
    assert not PS.check_freeze(out, 1, prereg=pre)


def test_outcomes_after_freeze_refuses_without_prereg(tmp_path):
    out = str(tmp_path / "out")
    os.makedirs(out)
    _inputs(out)
    pre = _prereg(tmp_path)
    PS.freeze(out, 1, prereg=pre)
    rc = PS.main(["--stage", "outcomes", "--prereg-commit", "abc", "--out", out], now=NOW)
    assert rc == K.EXIT_FREEZE
    assert not os.path.exists(os.path.join(out, "outcomes.jsonl"))
    assert PS.main(["--stage", "case", "--out", out], now=NOW) == K.EXIT_FREEZE


def _real_prereg() -> str:
    p = REPO / K.PREREG
    if not p.exists():                                         # the container image carries backend/ only
        pytest.skip("prereg doc not in this tree")
    return p.read_text(encoding="utf-8")


def test_real_prereg_passes_freeze_and_lists_exactly_the_candidate_cells():
    txt = _real_prereg()
    assert PS.prereg_problem(str(REPO / K.PREREG)) is None
    assert K.ASK in txt
    line = next(ln for ln in txt.splitlines() if ln.startswith(CELLS_LINE))
    listed = [c.strip(" `.") for c in line[len(CELLS_LINE):].split("·")]
    assert listed == list(K.CANDIDATE_CELLS)


def test_real_prereg_his_call_13_unanswered_keeps_null_off():
    txt = _real_prereg()
    line = next(ln for ln in txt.splitlines() if ln.startswith("HIS CALL 13"))
    assert "not answered" in line
    assert K.NULL_BOUND == {}
    assert null_bound_ok(K.NULL_BOUND, txt)
    assert not null_bound_ok({"q1.trade": 1}, txt)                 # NEGATIVE: a bound without his dated words
