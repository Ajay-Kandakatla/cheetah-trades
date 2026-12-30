"""Daily Gainers, the nightly fence (WP-B, 2026-12-29): ships off, runs last, never moves Gajjala's errors or exit code."""
from __future__ import annotations

import ast
import json
import socket
import sys
import types
from pathlib import Path

import pytest

import daily_gainers as pkg
from chart_maps.gajjala import nightly as NG
from chart_maps.gajjala import store as ST
from daily_gainers import constants as C

BUILD = "daily_gainers.build"


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("a socket was opened")
    monkeypatch.setattr(socket.socket, "connect", refuse)


@pytest.fixture
def night(monkeypatch, capsys):
    """main() with every earlier step faked; `order` = who ran, in order."""
    from chart_maps.gajjala import divergence as DV
    from chart_maps.gajjala import gg_like_track as GLT
    from chart_maps.gajjala import high_si as HS
    from chart_maps.gajjala import si_poc as PCK
    from chart_maps.gajjala import si_track as SIT
    from chart_maps.gajjala import vol_dried as VD
    from chart_maps.gajjala_watch import runtrack as RTK
    order = []

    def step(name):
        return lambda *a, **k: order.append(name) or {}
    monkeypatch.setattr(ST, "default", lambda: ST.GajjalaStore(colls={}))
    monkeypatch.setattr(NG, "run", lambda *a, **k: {"errors": []})
    for mod, fn in ((NG, "grade_1m"), (NG, "grade_audited"), (DV, "grade_divergence"), (VD, "grade_night"),
                    (SIT, "record_night"), (HS, "source_audit_night"), (PCK, "record_night"), (GLT, "record_night"),
                    (RTK, "nightly")):
        monkeypatch.setattr(mod, fn, step(f"{mod.__name__}.{fn}"))
    monkeypatch.delitem(sys.modules, BUILD, raising=False)
    monkeypatch.delattr(pkg, "build", raising=False)

    def go(steps="grade"):
        code = NG.main(["--steps", steps])
        return code, json.loads(capsys.readouterr().out.strip().splitlines()[-1]), order
    return go


def use(monkeypatch, run):
    mod = types.ModuleType(BUILD)
    mod.run = run
    monkeypatch.setitem(sys.modules, BUILD, mod)
    monkeypatch.setattr(pkg, "build", mod, raising=False)


def test_it_ships_off():
    assert C.NIGHTLY_ON is False


@pytest.mark.parametrize("value", [False, None, 0, 1, "yes"])
def test_NEGATIVE_off_adds_no_key_and_never_imports_the_build(night, monkeypatch, value):
    monkeypatch.setattr(C, "NIGHTLY_ON", value)
    code, out, order = night()
    assert code == 0 and "daily_gainers" not in out and BUILD not in sys.modules
    assert set(out) == {"errors", "gajjala_1m", "gajjala_audited", "gajjala_divergence", "gajjala_vol_dried",
                        "gajjala_si_track", "gajjala_si_audit", "gajjala_si_poc", "gajjala_gg_like",
                        "gajjala_watch_runtrack"}
    assert len(order) == 9


def test_on_it_runs_last_with_an_aware_clock(night, monkeypatch):
    monkeypatch.setattr(C, "NIGHTLY_ON", True)
    seen = []
    use(monkeypatch, lambda now: seen.append(now) or {"state": "written"})
    code, out, order = night()
    assert code == 0 and out["daily_gainers"] == {"state": "written"} and list(out)[-1] == "daily_gainers"
    assert len(seen) == 1 and seen[0].tzinfo is not None and order[-1].endswith("runtrack.nightly") and len(order) == 9


def test_NEGATIVE_a_raising_build_is_fenced(night, monkeypatch):
    monkeypatch.setattr(C, "NIGHTLY_ON", True)

    def boom(now):
        raise RuntimeError("down")
    use(monkeypatch, boom)
    code, out, order = night()
    assert code == 0 and out["errors"] == [] and out["daily_gainers"] == {"error": "build: RuntimeError"} and len(order) == 9


@pytest.mark.parametrize("name", [BUILD, "daily_gainers.constants"])
def test_NEGATIVE_a_broken_module_is_fenced(night, monkeypatch, name):
    monkeypatch.setattr(C, "NIGHTLY_ON", True)
    monkeypatch.setitem(sys.modules, name, None)
    monkeypatch.delattr(pkg, name.rsplit(".", 1)[1], raising=False)
    code, out, _ = night()
    assert code == 0 and out["errors"] == [] and out["daily_gainers"]["error"].startswith("build: ")


def test_NEGATIVE_a_failed_build_is_reported_not_counted(night, monkeypatch):
    monkeypatch.setattr(C, "NIGHTLY_ON", True)
    use(monkeypatch, lambda now: {"state": "failed", "reason": "not_provable"})
    code, out, _ = night()
    assert code == 0 and out["errors"] == [] and out["daily_gainers"]["state"] == "failed"


def test_NEGATIVE_without_the_grade_step_it_does_not_run(night, monkeypatch):
    monkeypatch.setattr(C, "NIGHTLY_ON", True)
    seen = []
    use(monkeypatch, lambda now: seen.append(now))
    code, out, order = night("floats")
    assert code == 0 and seen == [] and order == [] and "daily_gainers" not in out


def test_steps_unchanged_and_nothing_imported_outside_the_fence():
    assert NG.STEPS == ("floats", "halts", "history", "bases", "grade")
    tree = ast.parse(Path(NG.__file__).read_text(encoding="utf-8"))
    ours = [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("daily_gainers")]
    main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main")
    grade = next(n for n in ast.walk(main) if isinstance(n, ast.If) and "grade" in ast.dump(n.test))
    assert len(ours) == 2 and isinstance(grade.body[-1], ast.Try)
    assert {id(n) for n in ours} <= {id(n) for n in ast.walk(grade.body[-1])}
