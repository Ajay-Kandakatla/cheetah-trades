"""🕯 The wick-era list plumbing proves itself (WP-A be-core, 2026-12-01; tests/conftest.py `_wick_era_module` /
`_wick_era_node`). This WHOLE FILE is listed at FILE level in tests/wick_era/selftest.txt — every test here runs with
GC.BREAK_ON = "wick", and so does its module-scoped fixture `_captured`, which is built after the conftest's
module-scoped autouse fixture. Nobody adds an unrelated test to this file (a FILE entry pins every test of it).
"""
from __future__ import annotations

import ast
import hashlib
from pathlib import Path

import pytest

from chart_maps.gajjala import break_rule as BR
from chart_maps.gajjala import constants as GC
from tests import conftest as CF

TESTS = Path(__file__).resolve().parent
WICK_DIR = TESTS / CF.WICK_ERA_DIR_NAME
# sha256 of `_never_touch_a_real_database`'s source (decorator excluded) at the worktree tip 95202547 — the DB guard
# is untouched by the wick-era build.
DB_GUARD_SHA256 = "67cd43ad742cb1c750a65032c7091040ea2e965d888d3fdf40613a6609fc2daa"


@pytest.fixture(scope="module")
def _captured():
    return {"break_on": GC.BREAK_ON}


def test_a_module_scoped_fixture_of_a_listed_file_is_built_on_the_wick(_captured):
    assert _captured["break_on"] == GC.BREAK_MODES[0]


def test_a_plain_test_of_a_listed_file_sees_the_wick():
    assert GC.BREAK_ON == GC.BREAK_MODES[0] and not BR.live_is_body() and BR.stamp() == {}


def _entries_by_file() -> dict:
    out = {}
    for p in sorted(WICK_DIR.glob("*.txt")):
        for raw in p.read_text(encoding="utf-8").splitlines():
            entry = raw.split(" # ", 1)[0].strip()
            if entry and not entry.startswith("#"):
                out.setdefault(p.name, []).append((entry, raw))
    return out


def stale(entries) -> list:
    """Entries naming a test file that does not exist, or a test function the file does not define."""
    bad = []
    for entry in entries:
        f, _, name = entry.partition("::")
        path = TESTS / f.strip()
        if not path.is_file():
            bad.append(entry)
            continue
        if name:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            defined = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
            if name.strip() not in defined:
                bad.append(entry)
    return bad


def test_every_listed_file_and_node_exists():
    by = _entries_by_file()
    assert "selftest.txt" in by
    every = [e for rows in by.values() for e, _raw in rows]
    assert stale(every) == []


def test_every_entry_carries_a_reason():
    for fname, rows in _entries_by_file().items():
        for entry, raw in rows:
            assert " # " in raw and raw.split(" # ", 1)[1].strip(), (fname, entry)


def test_NEGATIVE_a_stale_entry_fails():
    assert stale(["test_no_such_file_2026_12_01.py"]) == ["test_no_such_file_2026_12_01.py"]
    bogus = "test_gajjala_body_close_core_2026_12_01.py::test_no_such_test"
    assert stale([bogus]) == [bogus]


def test_the_parsed_lists_hold_this_file_and_the_node():
    files, nodes = CF.wick_era_entries()
    assert Path(__file__).name in files
    assert ("test_gajjala_body_close_core_2026_12_01.py", "test_wick_era_node_entry_sees_wick") in nodes
    assert ("test_gajjala_body_close_core_2026_12_01.py",
            "test_NEGATIVE_wick_era_node_neighbour_sees_the_shipped_default") not in nodes


def test_NEGATIVE_the_off_switch_disables_both_fixtures(monkeypatch):
    core = TESTS / "test_gajjala_body_close_core_2026_12_01.py"
    assert CF.wick_era_file_hit(__file__) and CF.wick_era_node_hit(core, "test_wick_era_node_entry_sees_wick")
    monkeypatch.setenv(CF.WICK_ERA_OFF_ENV, "1")
    assert not CF.wick_era_file_hit(__file__)
    assert not CF.wick_era_node_hit(core, "test_wick_era_node_entry_sees_wick")
    monkeypatch.setenv(CF.WICK_ERA_OFF_ENV, "0")
    assert CF.wick_era_file_hit(__file__)


def test_NEGATIVE_an_unlisted_file_or_node_is_not_hit():
    assert not CF.wick_era_file_hit(TESTS / "test_gajjala_detectors_not_listed_2026_12_01.py")
    assert not CF.wick_era_node_hit(TESTS / "test_gajjala_body_close_core_2026_12_01.py",
                                    "test_NEGATIVE_wick_era_node_neighbour_sees_the_shipped_default")


def test_both_fixtures_are_autouse_and_go_through_the_hit_helpers():
    src = (TESTS / "conftest.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    fns = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    for name, scope, helper in (("_wick_era_module", "module", "wick_era_file_hit"),
                                ("_wick_era_node", None, "wick_era_node_hit")):
        fn = fns[name]
        deco = ast.get_source_segment(src, fn.decorator_list[0])
        assert "autouse=True" in deco and (scope is None or f'scope="{scope}"' in deco), deco
        assert helper in ast.get_source_segment(src, fn)
        assert '"BREAK_ON", GC.BREAK_MODES[0]' in ast.get_source_segment(src, fn)


def test_NEGATIVE_the_db_guard_fixture_is_unchanged():
    src = (TESTS / "conftest.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_never_touch_a_real_database")
    assert hashlib.sha256(ast.get_source_segment(src, fn).encode()).hexdigest() == DB_GUARD_SHA256
    assert ast.get_source_segment(src, fn.decorator_list[0]) == 'pytest.fixture(autouse=True, scope="session")'
