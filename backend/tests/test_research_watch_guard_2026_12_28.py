"""🔬 Research Watch List: what the package cannot do (build spec 2026-12-28 §5 R3), mirrored from the #42 read-only file.

Dot, for Ajay, 2026-12-28: "isolate from portfolio, never create positions or entries", "No new access permissions or production
writes", "not a change to Common Watch or personal positions". All tickers are made up.
"""
from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

import pytest

from analyst_targets import read as R
from research_watch import store
from research_watch import tab as RT
from tests._mcp_rs_fakes import WRITE_NAMES
from tests.test_analyst_targets_readonly_2026_12_27 import FORBIDDEN, WRITERS, disk, file_calls, imported, outside  # noqa: F401
from tests.test_analyst_targets_tab_2026_12_27 import OTHER, OWNER, _guards, env  # noqa: F401
from tests.test_research_watch_api_2026_12_28 import ADD, EDIT, TAB, claims, client, desk, edit, head, read  # noqa: F401
from tests.test_research_watch_tab_2026_12_28 import bind, roster_world  # noqa: F401

BACKEND = Path(__file__).resolve().parents[1]
PACKAGE = BACKEND / "research_watch"
MODULES = ("api", "brief", "qualify", "read", "seed", "store", "tab")
FILES = [PACKAGE / f"{m}.py" for m in MODULES]
READERS = {f"research_watch/{m}.py" for m in ("store", "read", "qualify", "tab", "brief")}      # the files that read the #42 engine
NEVER_LOADED = ("push", "trading", "daytrading", "scalping", "fidelity", "portfolio", "watchlist", "live_feed", "live_hub", "main")


def source(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_the_package_is_these_files():
    assert {p.relative_to(PACKAGE).as_posix() for p in PACKAGE.rglob("*.py")} == {f"{m}.py" for m in MODULES} | {"__init__.py"}


# ───────────────────────────────────────────── imports
@pytest.mark.parametrize("module", ["store", "tab", "brief"])
def test_NEG_loading_it_loads_no_push_order_or_personal_module(module):
    code = ("import sys, json, research_watch.%s\n"
            "from sepa import prices\n"
            "bad = %r\n"
            "print(json.dumps([sorted(m for m in sys.modules if m.split('.')[0] in bad or m == 'chart_maps.api' or 'gajjala_watch' in m),\n"
            "                  [type(f).__name__ for f in sys.meta_path if type(f).__module__.startswith('mcp_rs')], prices._fetch_one.__module__]))"
            % (module, NEVER_LOADED))
    r = subprocess.run([sys.executable, "-W", "ignore", "-c", code], cwd=str(BACKEND), capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    loaded, finders, fetch = json.loads(r.stdout.strip().splitlines()[-1])
    assert loaded == [] and (finders, fetch) == ([], "sepa.prices"), "and the MCP's own locks are not put on this process"


@pytest.mark.parametrize("path", FILES, ids=MODULES)
def test_NEG_no_provider_push_order_or_personal_import(path):
    banned = FORBIDDEN | set(NEVER_LOADED) | {"gajjala_watch", "common_watch", "scanner"}
    for module, name in imported(path):
        parts = set(module.split(".")) | ({name} if name else set())
        if path.stem == "store" and (module, name) == ("pymongo.errors", "DuplicateKeyError"):
            continue                                            # an error class, no client
        assert not parts & banned, (path.name, module, name)
    assert outside(source(path)) == []


def from_store(text: str) -> list:
    """Every import that would take a function out of the store, so that a patch of the module misses it."""
    return [n.module or "." for n in ast.walk(ast.parse(text)) if isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[-1] == "store"]


@pytest.mark.parametrize("path", sorted(PACKAGE.rglob("*.py")), ids=lambda p: p.stem)
def test_NEG_the_store_is_called_through_its_module(path):
    assert from_store(source(path)) == []


@pytest.mark.parametrize("bad", ["from .store import act", "from research_watch.store import read", "def f():\n    from .store import act as go"])
def test_NEG_the_store_check_sees_each_kind(bad):
    assert from_store(bad) and from_store("from . import store, tab\nimport research_watch.store") == []


# ───────────────────────────────────────────── writes
def writes(text: str) -> set:
    """Every write-shaped name used on an object, called or not, `getattr(x, "…")` included."""
    tree = ast.parse(text)
    used = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    used |= {a.value for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") in ("getattr", "setattr")
             for a in n.args if isinstance(a, ast.Constant) and isinstance(a.value, str)}
    return used & (set(WRITE_NAMES) | {"_get_mongo", "_write_db", "aggregate", "database"})


@pytest.mark.parametrize("path", FILES, ids=MODULES)
def test_NEG_only_the_store_can_write_and_it_never_removes(path):
    assert writes(source(path)) == ({"update_one", "_get_mongo", "database"} if path.stem == "store" else set())


@pytest.mark.parametrize("bad", ["c.insert_one({})", "db[x].delete_one({})", "f = c.replace_one", "getattr(c, 'drop')()", "store._write_db()"])
def test_NEG_the_write_check_sees_each_kind(bad):
    assert writes(bad)


def test_the_store_opens_its_own_two_collections_and_no_other():
    assert (store.PINS_COLL, store.GROUPS_COLL) == ("research_watch_pins", "research_watch_groups")
    keys = {getattr(n.slice, "id", None) for n in ast.walk(ast.parse(source(PACKAGE / "store.py")))
            if isinstance(n, ast.Subscript) and (isinstance(n.value, ast.Call) or getattr(n.value, "id", "") in ("d", "db"))}
    assert keys == {"PINS_COLL", "GROUPS_COLL"}


def test_every_edit_reaches_the_two_collections_only(client, desk):
    edit(client, {"act": "add_group", "label": "Sensors"})
    for body in (ADD, dict(ADD, act="reason"), {"act": "review", "symbol": "ZZAB", "group": "sensors"},
                 {"act": "archive", "symbol": "ZZAB", "group": "sensors"}, ADD):
        assert edit(client, body)["state"] in ("added", "saved", "reviewed", "archived", "repinned")
    assert set(desk.colls) == {store.PINS_COLL, store.GROUPS_COLL}
    assert {w for _, w in desk.write_calls()} == {"update_one"} and len(desk.write_calls()) == 6


@pytest.mark.parametrize("on", [False, True])
def test_a_get_writes_nothing_to_a_store_or_a_file(_guards, disk, client, bind, monkeypatch, on):
    monkeypatch.setattr(store, "WRITES_ON", on)
    w = bind(claims(roster_world()))
    for q in ({}, {"group": "beta", "symbol": "ZZOK"}, {"group": "beta", "status": "archived"}, {"symbol": "ZZZZ"}):
        assert read(client, **q)["status"] == "ready"
    client.get(TAB, headers=head(OTHER))
    client.get(TAB)
    assert w.db.write_calls() == [] and R.handle().current_log().refused == [] and disk == [] and _guards == []
    assert {op for c in w.db.colls.values() for op in c.read_calls} == {"find", "count_documents"}


@pytest.mark.parametrize("how", WRITERS)
def test_NEG_a_file_write_swallowed_inside_the_get_is_caught(tmp_path, disk, client, bind, monkeypatch, how):
    """The proof above has teeth: the recorder sees a write that an `except` hides."""
    bind(roster_world())
    real = RT.groups_of

    def writes_too(roster):
        try:
            WRITERS[how](str(tmp_path / "x.json"))
        except Exception:                                       # noqa: BLE001 — swallowed, as a best-effort cache write would be
            pass
        return real(roster)
    monkeypatch.setattr(RT, "groups_of", writes_too)
    assert read(client)["status"] == "ready" and disk and list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("path", FILES, ids=MODULES)
def test_NEG_no_module_can_write_a_file_or_open_a_hidden_client(path):
    assert file_calls(source(path)) == set()


def test_NEG_as_committed_writing_is_off(client, disk):
    line = [s for s in source(PACKAGE / "store.py").splitlines() if s.startswith("WRITES_ON")]
    assert len(line) == 1 and line[0].split("#")[0].split() == ["WRITES_ON", "=", "False"]
    assert edit(client, ADD)["state"] == "off" and disk == []


# ───────────────────────────────────────────── the personal lists and Common Watch
def test_NEG_no_personal_or_common_watch_collection_is_named():
    from chart_maps.gajjala_watch import constants as WC
    names = {v for k, v in vars(WC).items() if k.startswith("COLL_") and isinstance(v, str)}
    assert "gajjala_watch_list" in names
    for path in FILES:
        for n in ast.walk(ast.parse(source(path))):
            word = n.value if isinstance(n, ast.Constant) else n.attr if isinstance(n, ast.Attribute) else None
            if not isinstance(word, str):
                continue
            assert word not in names | {"watchlist", "sepa_watchlist", "positions", "holdings", "trades", "orders"}, (path.name, word)
            assert not any(w in word for w in ("gajjala_watch", "common_watch", "portfolio_", "plaid_")), (path.name, word)


# ───────────────────────────────────────────── who uses the package
def mentions(*words) -> set:
    out = set()
    for p in BACKEND.rglob("*.py"):
        rel = p.relative_to(BACKEND).as_posix()
        if not rel.startswith((".venv", "tests/")) and any(w in p.read_text(encoding="utf-8", errors="replace") for w in words):
            out.add(rel)
    return out


def test_NEG_nothing_but_main_uses_the_package():
    users = mentions("research_watch", "research-watch")
    assert "main.py" in users and {u for u in users if not u.startswith("research_watch/")} == {"main.py"}
    cron = source(BACKEND / "crontab")
    assert "research_watch" not in cron and "research-watch" not in cron


def test_NEG_the_mcp_does_not_mention_it_yet():
    """Dot's reader is built and not connected: registering it is a separate, reviewed step (spec §7 #4)."""
    from mcp_rs import lists, tools
    assert not {u for u in mentions("research_watch", "research-watch", "Research Watch") if u.startswith("mcp_rs/")}
    assert "research_watch" not in tools.LIST_BOARDS and "research_watch" not in lists.BOARDS and "research_watch" not in lists._READERS


def test_the_42_allow_list_names_each_reading_file_and_never_the_folder():
    tree = ast.parse(source(BACKEND / "tests" / "test_analyst_targets_readonly_2026_12_27.py"))
    named = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and "research_watch" in n.value]
    assert sorted(named) == sorted(READERS)
    assert {u for u in mentions("analyst_targets") if u.startswith("research_watch/")} == READERS


def test_main_mounts_the_router_once_right_after_the_analyst_targets():
    calls = [n.value.args[0].id for n in ast.parse(source(BACKEND / "main.py")).body
             if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and getattr(n.value.func, "attr", "") == "include_router"
             and n.value.args and isinstance(n.value.args[0], ast.Name)]
    assert calls.count("research_watch_router") == 1
    assert calls[calls.index("analyst_targets_router") + 1] == "research_watch_router"


def test_NEG_the_owners_address_is_not_written_in_the_package():
    for path in [*FILES, PACKAGE / "__init__.py"]:
        assert OWNER not in source(path) and "@example" not in source(path), path.name
