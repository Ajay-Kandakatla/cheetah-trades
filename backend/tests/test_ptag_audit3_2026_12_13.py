"""🅿️ tag study — audit 3 repairs (2026-12-13): freeze 1 is final once outcomes are open, the prereg sha256 rides in
freeze1.json and the artefact, PTAG_HEAD comes from the exec (refuse when missing), <out>/worktree_sha.json comes from
one writer, and the daily log counts symbol files. Hermetic: the synthetic world, tmp files only, no Mongo, no key."""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

import pytest

from scripts import ptag_cohort as CO
from scripts import ptag_const as K
from scripts import ptag_study as PS
from tests import ptag_fixture_2026_12_13 as FX
from tests.test_ptag_study_2026_12_13 import NOW, _prereg, _run, _through_floors, small_floors  # noqa: F401

BACKEND = Path(__file__).resolve().parents[1]


def _sha_file(p) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _second_prereg(out) -> str:
    b = os.path.join(out, "prereg_after_the_fact.md")
    Path(b).write_text(Path(_prereg(out)).read_text(encoding="utf-8") + "\nwritten AFTER outcomes were open\n",
                       encoding="utf-8")
    return b


def _main(out, w, prereg, *args):
    fx = {"splits": lambda s, since: w.splits[s], "minutes": FX.fake_minutes(w.bars), "daily": lambda s, p: w.daily[s]}
    return PS.main(["--out", out, "--draws", "30", *args, "--prereg", prereg], now=NOW, db_factory=lambda: w.db,
                   fetchers=fx, pacer=FX.NoPacer())


# ── 1 · freeze 1 is never rewritten after outcomes are open ─────────────────────────────────────────────────────
def test_refreeze_after_outcomes_with_a_new_prereg_refuses(tmp_path, monkeypatch, small_floors):
    w = FX.world(n_sess=24, n_names=8)
    FX.install(w, monkeypatch)
    out = str(tmp_path)
    _through_floors(out, w)
    assert _run(out, w, "--stage", "freeze") == K.EXIT_OK
    f1 = Path(out, "freeze1.json").read_bytes()
    assert _run(out, w, "--stage", "outcomes", "--prereg-commit", "abc") == K.EXIT_OK
    assert os.path.exists(os.path.join(out, "outcomes.jsonl"))
    b = _second_prereg(out)
    assert _main(out, w, b, "--stage", "freeze") == K.EXIT_FREEZE            # NEGATIVE: the audit's replay
    assert Path(out, "freeze1.json").read_bytes() == f1                       # freeze A untouched
    assert _run(out, w, "--stage", "freeze") == K.EXIT_FREEZE                 # NEGATIVE: same prereg, still final
    with pytest.raises(CO.FreezeError, match="never rewritten"):
        PS.freeze(out, 1, prereg=b)
    assert _main(out, w, b, "--stage", "discover") == K.EXIT_FREEZE          # prereg B never matches freeze A
    assert _run(out, w, "--stage", "discover") == K.EXIT_OK                   # positive: prereg A still runs


@pytest.mark.parametrize("opened", PS.OUTCOME_FILES)
def test_either_outcome_file_alone_blocks_freeze_one(tmp_path, opened):
    out = str(tmp_path / "out")
    os.makedirs(out)
    for f in PS.FREEZE_FILES[1]:
        Path(out, f).write_text(json.dumps({"live": [], "family_k": 0}) if f == "floors.json" else "{}")
    pre = str(tmp_path / "prereg.md")
    Path(pre).write_text(K.ASK + "\n" + " ".join(K.CANDIDATE_CELLS) + "\n", encoding="utf-8")
    PS.freeze(out, 1, prereg=pre)                                             # positive: nothing open yet
    Path(out, opened).write_text("{}")
    with pytest.raises(CO.FreezeError):
        PS.freeze(out, 1, prereg=pre)
    assert PS.main(["--stage", "freeze", "--out", out, "--prereg", pre], now=NOW) == K.EXIT_FREEZE


# ── 1b · the prereg sha256 in freeze1.json and in the artefact ──────────────────────────────────────────────────
def test_prereg_sha_in_freeze_one_and_artefact(tmp_path, monkeypatch, small_floors):
    w = FX.world(n_sess=24, n_names=8)
    FX.install(w, monkeypatch)
    out = str(tmp_path)
    _through_floors(out, w)
    for args in (("--stage", "freeze"), ("--stage", "outcomes", "--prereg-commit", "abc"), ("--stage", "discover"),
                 ("--stage", "confirm"), ("--stage", "verify")):
        assert _run(out, w, *args) == K.EXIT_OK, args
    want = _sha_file(_prereg(out))
    f1 = CO.jload(os.path.join(out, "freeze1.json"))
    assert f1["prereg_sha256"] == f1["files"]["prereg"] == want
    assert "prereg_sha256" not in CO.jload(os.path.join(out, "freeze2.json"))
    art = CO.jload(os.path.join(out, "ptag_study_measured.json"))
    assert art["prereg_sha256"] == want
    assert art["head"] == FX.HEAD and CO.jload(os.path.join(out, "cohort_meta.json"))["head"] == FX.HEAD
    art["prereg_sha256"] = "0" * 64                                           # NEGATIVE: a hand-edited hash
    CO.jdump(os.path.join(out, "ptag_study_measured.json"), art)
    assert _run(out, w, "--stage", "verify") == K.EXIT_PARITY
    assert "prereg_sha256" in CO.jload(os.path.join(out, "verify.json"))["mismatches"]


# ── 2 · PTAG_HEAD from the exec; refuse when missing ────────────────────────────────────────────────────────────
@pytest.mark.parametrize("val", [None, "", "   "])
def test_cohort_refuses_without_ptag_head(tmp_path, monkeypatch, capsys, small_floors, val):
    w = FX.world(n_sess=24, n_names=8)
    FX.install(w, monkeypatch)
    if val is None:
        monkeypatch.delenv("PTAG_HEAD", raising=False)
    else:
        monkeypatch.setenv("PTAG_HEAD", val)
    out = str(tmp_path)
    assert _run(out, w, "--stage", "cohort") == K.EXIT_INPUTS
    assert "PTAG_HEAD is not set" in capsys.readouterr().out
    assert not os.path.exists(os.path.join(out, "cohort_meta.json"))
    assert not os.path.exists(os.path.join(out, "lists.json"))


def test_confirm_refuses_without_ptag_head(tmp_path, monkeypatch, small_floors):
    w = FX.world(n_sess=24, n_names=8)
    FX.install(w, monkeypatch)
    out = str(tmp_path)
    _through_floors(out, w)
    for args in (("--stage", "freeze"), ("--stage", "outcomes", "--prereg-commit", "abc"), ("--stage", "discover")):
        assert _run(out, w, *args) == K.EXIT_OK, args
    monkeypatch.delenv("PTAG_HEAD")
    assert _run(out, w, "--stage", "confirm") == K.EXIT_INPUTS
    assert not os.path.exists(os.path.join(out, "ptag_study_measured.json"))
    monkeypatch.setenv("PTAG_HEAD", "abcd1234")                               # positive: the exec's value is stamped
    assert _run(out, w, "--stage", "confirm") == K.EXIT_OK
    assert CO.jload(os.path.join(out, "ptag_study_measured.json"))["head"] == "abcd1234"


def test_head_stamp_reads_the_env_at_call_time(monkeypatch):
    monkeypatch.setenv("PTAG_HEAD", " 1a2b3c4d ")
    assert PS.head_stamp() == "1a2b3c4d"
    monkeypatch.delenv("PTAG_HEAD")
    with pytest.raises(PS.ST.InputsMissing):
        PS.head_stamp()


# ── 3 · <out>/worktree_sha.json: one writer, parity reads it ────────────────────────────────────────────────────
def test_worktree_sha_writer_feeds_parity(tmp_path, monkeypatch, small_floors):
    w = FX.world(n_sess=24, n_names=8)
    FX.install(w, monkeypatch)
    monkeypatch.setenv("PTAG_APP_ROOT", str(BACKEND))                         # cohort_meta.engine_sha off this tree
    out = str(tmp_path)
    assert _run(out, w, "--stage", "cohort") == K.EXIT_OK
    CO.jsonl_write(os.path.join(out, "features.jsonl"), [])
    assert PS.parity(out)["engine_files"] == {"n": 0, "same": 0, "differ": []}  # NEGATIVE: no file → nothing compared
    body = PS.write_worktree_sha(str(BACKEND), out)
    raw = Path(out, PS.WORKTREE_SHA).read_text(encoding="utf-8")
    assert list(json.loads(raw)) == list(K.ENGINE_FILES) == list(body)
    assert raw == json.dumps(body, indent=1) and not raw.endswith("\n")
    assert body[K.ENGINE_FILES[0]] == _sha_file(BACKEND / K.ENGINE_FILES[0])
    ef = PS.parity(out)["engine_files"]
    assert ef == {"n": len(K.ENGINE_FILES), "same": len(K.ENGINE_FILES), "differ": []}
    body[K.ENGINE_FILES[3]] = "0" * 64                                        # NEGATIVE: one engine file drifted
    Path(out, PS.WORKTREE_SHA).write_text(json.dumps(body, indent=1), encoding="utf-8")
    assert PS.parity(out)["engine_files"]["differ"] == [K.ENGINE_FILES[3]]


# ── 4 · the daily log counts symbol files, not dates ────────────────────────────────────────────────────────────
def test_daily_log_counts_symbol_files(tmp_path, monkeypatch, capsys, small_floors):
    w = FX.world(n_sess=24, n_names=8)
    FX.install(w, monkeypatch)
    out = str(tmp_path)
    for st in ("cohort", "splits", "fill"):
        assert _run(out, w, "--stage", st) == K.EXIT_OK, st
    capsys.readouterr()
    assert _run(out, w, "--stage", "daily") == K.EXIT_OK
    m = re.search(r"daily: symbols (\d+) ", capsys.readouterr().out)
    files = [p for p in Path(out, "daily").glob("*.json") if not p.name.startswith("_")]
    dates = {d for p in files for d in CO.jload(str(p))["d"]}
    assert m and int(m.group(1)) == len(files) == len(w.names)
    assert len(dates) != len(files) and int(m.group(1)) != len(dates)        # NEGATIVE: the old count was dates
