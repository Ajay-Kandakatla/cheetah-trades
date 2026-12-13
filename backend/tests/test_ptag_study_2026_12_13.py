"""🅿️ tag study — ptag_study runner (design §3.7, §3.9, §3.10; WP-R, 2026-12-13). Hermetic: an in-memory Mongo, a
fake ee_data and fake fetchers; every stage end to end on a synthetic world."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

from chart_maps.gajjala import ledger as L
from scripts import pm_rotation_quick_2026_12_10 as PQ
from scripts import ptag_cohort as CO
from scripts import ptag_const as K
from scripts import ptag_stats as ST
from scripts import ptag_study as PS
from scripts import resiliency_study as RS
from tests import ptag_fixture_2026_12_13 as FX

UTC = timezone.utc
ET = L.ET
NOW = datetime(2026, 12, 13, 22, 0, tzinfo=UTC)               # Sunday 17:00 ET
ART_KEYS = {"study", "revision", "script", "built_at", "image", "head", "prereg_commit", "prereg_sha256", "freeze1",
            "freeze2", "seed",
            "draws", "smoke", "ask", "window", "constants", "cohort", "floors", "parity", "q1", "list_days",
            "repeat_hi", "case", "words", "analyst_choices", "his_calls", "limits"}


@pytest.fixture
def small_floors(monkeypatch):
    monkeypatch.setattr(K, "MIN_N", 3)
    monkeypatch.setattr(K, "MIN_DATES", 3)
    monkeypatch.setattr(K, "MIN_CLUSTERS", 2)


def _prereg(out):
    """A minimal prereg freeze 1 accepts: `K.ASK` verbatim + every `K.CANDIDATE_CELLS` name (repair 2026-12-13)."""
    p = os.path.join(out, "prereg_fixture.md")
    if not os.path.exists(p):
        Path(p).write_text(K.ASK + "\n" + " ".join(K.CANDIDATE_CELLS) + "\n", encoding="utf-8")
    return p


def _run(out, w, *args, now=NOW, fetchers=None, draws="30", prereg=True):
    fx = fetchers or {"splits": lambda s, since: w.splits[s], "minutes": FX.fake_minutes(w.bars),
                      "daily": lambda s, p: w.daily[s]}
    pre = ["--prereg", _prereg(out)] if prereg else []
    return PS.main(["--out", out, "--draws", draws] + list(args) + pre, now=now, db_factory=lambda: w.db,
                   fetchers=fx, pacer=FX.NoPacer())


def _through_floors(out, w):
    for st in ("cohort", "splits", "fill", "daily", "features", "floors"):
        assert _run(out, w, "--stage", st) == K.EXIT_OK, st


def test_end_to_end_every_stage(tmp_path, monkeypatch, small_floors):
    w = FX.world()
    FX.install(w, monkeypatch)
    out = str(tmp_path)
    _through_floors(out, w)
    fl = CO.jload(os.path.join(out, "floors.json"))
    assert fl["live"] == ["q1.trade"] and fl["family_k"] == 1
    for args in (("--stage", "outcomes", "--check"), ("--stage", "freeze"), ("--stage", "case"),
                 ("--stage", "outcomes", "--prereg-commit", "abc123"), ("--stage", "discover"),
                 ("--stage", "confirm"), ("--stage", "verify"), ("--stage", "render")):
        assert _run(out, w, *args) == K.EXIT_OK, args
    art = CO.jload(os.path.join(out, "ptag_study_measured.json"))
    assert set(art) == ART_KEYS
    assert art["smoke"] is True and art["prereg_commit"] == "abc123"
    for c in K.CANDIDATE_CELLS:
        assert art["words"][c]["word"].startswith("SMOKE")
    for c in K.COUNT_CELLS:
        assert set(art["repeat_hi"][c]) == {"sealed", "floors", "testable_from", "line"}
    assert art["words"]["q1.trade"]["reason"] in ("could_not_see", "confirmed", "ruled_out", "floor_at_open")
    assert art["case"]["CABO"]["rows"] == []                  # a case symbol with no docs: an empty table
    assert CO.jload(os.path.join(out, "verify.json"))["ok"] is True
    assert "CABO" in Path(out, "ptag_study_results_2026_12_13.txt").read_text(encoding="utf-8")


def test_sealed_lines_survive_poisoned_outcomes(tmp_path, monkeypatch, small_floors):
    w = FX.world()
    FX.install(w, monkeypatch)
    out = str(tmp_path)
    _through_floors(out, w)
    fl = CO.jload(os.path.join(out, "floors.json"))
    Path(out, "outcomes.jsonl").write_text("POISON\n")
    for c in K.COUNT_CELLS:
        line = ST.sealed_line(fl, c)
        assert "too few sessions" in line and str(K.MIN_DATES) in line
        with pytest.raises(ST.Sealed):
            ST.frame(out, c, ("H1",), floors=fl)


@pytest.mark.parametrize("stage", K.STAGES)
def test_clock_guard_at_ten_any_day(stage):
    t = datetime(2026, 12, 13, 10, 0, tzinfo=ET)
    want = K.EXIT_OK if stage == "render" else K.EXIT_PAUSED
    assert PS.guard(stage, t) == want


def test_key_stage_hours():
    mon5 = datetime(2026, 12, 14, 5, 0, tzinfo=ET)
    assert PS.guard("splits", mon5) == K.EXIT_PAUSED
    assert PS.guard("splits", mon5, shared_key_hours=True) == K.EXIT_OK
    assert PS.guard("cohort", mon5) == K.EXIT_OK
    assert PS.guard("daily", datetime(2026, 12, 13, 17, 0, tzinfo=ET)) == K.EXIT_OK     # Sunday after 16:30
    assert PS.guard("fill", datetime(2026, 12, 14, 21, 0, tzinfo=ET)) == K.EXIT_OK      # market day after 20:00
    assert PS.main(["--stage", "cohort", "--out", "/nonexistent"],
                   now=datetime(2026, 12, 13, 15, 0, tzinfo=UTC)) == K.EXIT_PAUSED


def test_changed_script_or_floors_after_freeze_refuses(tmp_path, monkeypatch, small_floors):
    w = FX.world(n_sess=24, n_names=8)
    FX.install(w, monkeypatch)
    out = str(tmp_path)
    _through_floors(out, w)
    sd = tmp_path / "scripts"
    sd.mkdir()
    for f in K.PTAG_FILES:
        p = Path(PS.__file__).parent / f
        if p.exists():
            (sd / f).write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
    pre = _prereg(out)
    PS.freeze(out, 1, script_dir=str(sd), prereg=pre)
    assert PS.check_freeze(out, 1, script_dir=str(sd), prereg=pre)
    (sd / "ptag_stats.py").write_text((sd / "ptag_stats.py").read_text() + "\n# changed\n")
    assert not PS.check_freeze(out, 1, script_dir=str(sd), prereg=pre)
    assert _run(out, w, "--stage", "freeze") == K.EXIT_OK
    fl = CO.jload(os.path.join(out, "floors.json"))
    fl["family_k"] = fl["family_k"] + 1
    CO.jdump(os.path.join(out, "floors.json"), fl)
    assert _run(out, w, "--stage", "discover") == K.EXIT_FREEZE
    assert _run(out, w, "--stage", "outcomes", "--prereg-commit", "abc") == K.EXIT_FREEZE


def test_freeze_refuses_a_live_count_cell_without_repeat(tmp_path, monkeypatch, small_floors):
    w = FX.world(n_sess=24, n_names=8)
    FX.install(w, monkeypatch)
    out = str(tmp_path)
    _through_floors(out, w)
    fl = CO.jload(os.path.join(out, "floors.json"))
    fl["live"] = fl["live"] + ["q2.hi.ret"]
    CO.jdump(os.path.join(out, "floors.json"), fl)
    assert _run(out, w, "--stage", "freeze") == K.EXIT_INPUTS
    assert not os.path.exists(os.path.join(out, "freeze1.json"))


def test_discover_on_a_sealed_cell(tmp_path, monkeypatch, small_floors):
    w = FX.world(n_sess=24, n_names=8)
    FX.install(w, monkeypatch)
    out = str(tmp_path)
    _through_floors(out, w)
    assert _run(out, w, "--stage", "freeze") == K.EXIT_OK
    assert _run(out, w, "--stage", "outcomes", "--prereg-commit", "abc") == K.EXIT_OK
    assert _run(out, w, "--stage", "discover", "--cell", "q2.hi.ret") == K.EXIT_SEALED


def test_quick_csv_off_the_gate_stops_before_any_artefact(tmp_path, monkeypatch, small_floors):
    w = FX.world(n_sess=24, n_names=8)
    FX.install(w, monkeypatch)
    out = str(tmp_path)
    _through_floors(out, w)
    for args in (("--stage", "freeze"), ("--stage", "outcomes", "--prereg-commit", "abc"), ("--stage", "discover")):
        assert _run(out, w, *args) == K.EXIT_OK
    bad = dict(PQ.ACCEPT)
    bad[("win15", "n_hi")] = bad[("win15", "n_hi")] + 1
    monkeypatch.setattr(PQ, "ACCEPT", bad)
    assert _run(out, w, "--stage", "confirm") == K.EXIT_PARITY
    assert not os.path.exists(os.path.join(out, "ptag_study_measured.json"))


def test_an_attempted_write_ends_non_zero(tmp_path, monkeypatch):
    monkeypatch.setattr(RS, "ATTEMPTED", ["gajjala_ledger.update_one"])
    out = str(tmp_path)
    CO.jdump(os.path.join(out, "lists.json"), {"list_days": [], "cal": []})
    rc = PS.main(["--stage", "render", "--out", out], now=NOW)
    assert rc != K.EXIT_OK


def test_key_never_reaches_the_log(tmp_path, monkeypatch, capsys, small_floors):
    w = FX.world(n_sess=24, n_names=8)
    FX.install(w, monkeypatch)
    out = str(tmp_path)
    assert _run(out, w, "--stage", "cohort") == K.EXIT_OK

    def boom(sym, since):
        raise RuntimeError("GET https://api.massive.com/v3/reference/splits?apiKey=SECRETKEY123 failed")
    rc = _run(out, w, "--stage", "splits", fetchers={"splits": boom})
    assert rc == K.EXIT_OK
    rec = CO.jload(os.path.join(out, "splits", f"{w.names[0]}.json"))
    assert rec["ok"] is False and rec["error"] == "RuntimeError"
    assert "SECRETKEY123" not in capsys.readouterr().out
    assert all("SECRETKEY123" not in p.read_text() for p in Path(out, "splits").glob("*.json"))


def test_resume_skips_names_on_disk(tmp_path, monkeypatch, small_floors):
    w = FX.world(n_sess=24, n_names=8)
    FX.install(w, monkeypatch)
    out = str(tmp_path)
    assert _run(out, w, "--stage", "cohort") == K.EXIT_OK
    CO.jdump(os.path.join(out, "splits", f"{w.names[0]}.json"), {"symbol": w.names[0], "ok": True, "splits": []})
    seen = []

    def fetch(sym, since):
        seen.append(sym)
        return []
    assert _run(out, w, "--stage", "splits", fetchers={"splits": fetch}) == K.EXIT_OK
    assert w.names[0] not in seen and len(seen) == len(w.names) - 1


def test_paused_between_units(tmp_path, monkeypatch, small_floors):
    w = FX.world(n_sess=24, n_names=8)
    FX.install(w, monkeypatch)
    out = str(tmp_path)
    assert _run(out, w, "--stage", "cohort") == K.EXIT_OK
    clock = iter([NOW, NOW] + [datetime(2026, 12, 14, 14, 0, tzinfo=UTC)] * 100)
    rc = PS.stage_splits(out, FX.NoPacer(), now_fn=lambda: next(clock), fetch=lambda s, since: [])
    assert rc == K.EXIT_PAUSED
    assert 0 < len(list(Path(out, "splits").glob("*.json"))) < len(w.names)


def test_his_fills_never_inferred(tmp_path, monkeypatch, small_floors):
    w = FX.world(n_sess=24, n_names=8)
    FX.install(w, monkeypatch)
    out = str(tmp_path)
    _through_floors(out, w)
    assert _run(out, w, "--stage", "freeze") == K.EXIT_OK
    res = PS.case(w.db, out, (w.names[2],))
    rec = res[w.names[2]]
    assert rec["his_fills"] is None and set(rec["trade_collections"]) == set(K.TRADE_COLLS)
    assert rec["rows"] and rec["rows"][0]["on_list"]
    assert not any("plaid" in c or "alpaca" in c for c in K.TRADE_COLLS)
    assert json.dumps(rec, default=str)
