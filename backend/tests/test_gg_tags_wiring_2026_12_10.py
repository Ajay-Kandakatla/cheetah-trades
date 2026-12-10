"""🏷 GG tape + premarket tags — the ONE run.py edit (`_spawn_tape_tags` + its one call), the watchdog exemption, the
router include, and the conftest switch (spec tapetags §3.5, 2026-12-10).

Ajay, verbatim (2026-12-10): "Yes please dd these love it" · "May be add tags".

The call sits at the END of the cron path, right after `_spawn_bar_close()`. NEGATIVES: --dry-run / --now /
--on-demand / --symbols / --at-bar-close never spawn; the switch "off" (conftest's session value) never spawns and
never reaches run_1m._popen; a raising spawn keeps the exit code.
"""
from __future__ import annotations

import ast
import logging
import os
from pathlib import Path

import pytest

from chart_maps.gajjala import bar_close as BC
from chart_maps.gajjala import run as RUN
from chart_maps.gajjala import run_1m as R1
from chart_maps.gajjala import store as ST
from chart_maps.gajjala_watch import constants as WC
from chart_maps.gg_tags import constants as C
from chart_maps.gg_tags import runner as TT
from chart_maps.luk import run as LR
from tests.test_gajjala_store import fake_store

BACKEND = Path(RUN.__file__).resolve().parents[2]
RUN_SRC = (BACKEND / "chart_maps" / "gajjala" / "run.py").read_text(encoding="utf-8")


class Rec:
    def __init__(self, ret=None):
        self.calls, self.ret = [], ret

    def __call__(self, *a, **k):
        self.calls.append((a, k))
        if isinstance(self.ret, BaseException):
            raise self.ret
        return self.ret


def _env(monkeypatch, *, status="ok", spawn=None):
    rp = Rec({"status": status})
    monkeypatch.setattr(R1, "_popen", Rec(None))
    monkeypatch.setattr(R1, "spawn_loop", Rec(True))
    monkeypatch.setattr(LR, "spawn_child", Rec(True))
    monkeypatch.setattr(BC, "spawn_child", Rec(True))
    monkeypatch.setattr(BC, "wait_and_run", Rec({"status": "ok"}))
    monkeypatch.setattr(RUN, "in_window", lambda *_a, **_k: True)
    monkeypatch.setattr(RUN, "run_pass", rp)
    monkeypatch.setattr(RUN, "run_on_demand", Rec({"status": status}))
    monkeypatch.setattr(RUN, "dry_store", lambda *a, **k: None)
    monkeypatch.setattr(ST, "default", lambda: fake_store())
    monkeypatch.setenv(WC.ENV_ENABLED, "0")
    sp = spawn if spawn is not None else Rec(True)
    monkeypatch.setattr(TT, "spawn", sp)
    return rp, sp


# ── the conftest switch ──────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_the_switch_is_off_for_the_test_session():
    assert os.environ.get(C.ENV_SWITCH) == "off"
    assert TT.enabled() is False


def test_the_conftest_assigns_it_in_its_own_fixture_never_the_pinned_db_guard():
    src = (BACKEND / "tests" / "conftest.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    funcs = {n.name: ast.get_source_segment(src, n) for n in tree.body if isinstance(n, ast.FunctionDef)}
    assert "_gg_tape_tags_off" in funcs and "GT.ENV_SWITCH" in funcs["_gg_tape_tags_off"]
    assert "gg_tags" not in funcs["_never_touch_a_real_database"]


# ── structural ───────────────────────────────────────────────────────────────────────────────────────────────────
def _is_call(stmt, name):
    return (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call)
            and isinstance(stmt.value.func, ast.Name) and stmt.value.func.id == name)


def test_one_call_right_after_the_bar_close_spawn():
    tree = ast.parse(RUN_SRC)
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
             and n.func.id == "_spawn_tape_tags"]
    assert len(calls) == 1
    hit = False
    for node in ast.walk(tree):
        for field in ("body", "orelse"):
            body = getattr(node, field, None)
            if isinstance(body, list):
                for i, s in enumerate(body):
                    if _is_call(s, "_spawn_tape_tags"):
                        assert _is_call(body[i - 1], "_spawn_bar_close")
                        hit = True
    assert hit


def test_the_watchdog_exempts_exactly_the_childs_argv():
    import importlib.util
    spec = importlib.util.spec_from_file_location("wd_probe", BACKEND.parent / "ops" / "docker_watchdog.py")
    wd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wd)
    assert tuple(C.ARGV_CHILD[1:]) in wd.CRON_DETACHED_CHILD_ARGS
    assert wd.cron_detached_child(" ".join(C.ARGV_CHILD)) is True


def test_the_router_is_included_once():
    src = (BACKEND / "main.py").read_text(encoding="utf-8")
    assert src.count("from chart_maps.gg_tags.api import router") == 1
    assert src.count("app.include_router(gg_tape_tags_router)") == 1


# ── behaviour ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_cron_path_spawns_once_when_on(monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger="chart_maps.gajjala.run")
    monkeypatch.setenv(C.ENV_SWITCH, "on")
    _rp, sp = _env(monkeypatch)
    assert RUN.main([]) == 0
    assert len(sp.calls) == 1
    assert "gg tape tags: spawned" in [r.getMessage() for r in caplog.records]


@pytest.mark.parametrize("argv", [["--dry-run"], ["--dry-run", "--now", "2026-12-10T10:41"], ["--on-demand"],
                                  ["--symbols", "OMH"], ["--now", "2026-12-10T10:41"], ["--at-bar-close"]])
def test_NEGATIVE_the_non_cron_paths_never_spawn(monkeypatch, argv):
    monkeypatch.setenv(C.ENV_SWITCH, "on")
    _rp, sp = _env(monkeypatch)
    RUN.main(argv)
    assert sp.calls == []


def test_NEGATIVE_off_never_reaches_popen(monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger="chart_maps.gajjala.run")
    _env(monkeypatch, spawn=TT.spawn)
    monkeypatch.setattr(R1, "_popen", lambda *a, **k: pytest.fail("off never spawns a real child"))
    assert RUN.main([]) == 0
    assert "gg tape tags: off — not spawned" in [r.getMessage() for r in caplog.records]


def test_NEGATIVE_a_raising_spawn_keeps_the_exit_code(monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger="chart_maps.gajjala.run")
    monkeypatch.setenv(C.ENV_SWITCH, "on")
    _env(monkeypatch, spawn=Rec(OSError("fork")))
    assert RUN.main([]) == 0
    assert "gg tape tags: spawn step failed: OSError" in [r.getMessage() for r in caplog.records]
    _env(monkeypatch, status="error", spawn=Rec(OSError("fork")))
    assert RUN.main([]) == 1


def test_NEGATIVE_a_failed_spawn_is_logged_not_raised(monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger="chart_maps.gajjala.run")
    monkeypatch.setenv(C.ENV_SWITCH, "on")
    _env(monkeypatch, spawn=Rec(False))
    assert RUN.main([]) == 0
    assert "gg tape tags: spawn failed" in [r.getMessage() for r in caplog.records]
