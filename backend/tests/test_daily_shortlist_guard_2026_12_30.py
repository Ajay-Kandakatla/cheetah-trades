"""Daily Shortlist: what the package cannot do. No push, no order, no personal list, no scan, no provider, one collection."""
from __future__ import annotations

import ast
import copy
import re
from pathlib import Path

import pytest

from daily_shortlist import constants as C
from daily_shortlist import serve as SV
from daily_shortlist import store as T
from tests._mcp_rs_fakes import WRITE_NAMES, FakeDb
from tests.test_daily_shortlist_check_2026_12_30 import LEVELS, NOW, SAMPLE, no_net, post  # noqa: F401

BACKEND = Path(__file__).resolve().parents[1]
PACKAGE = BACKEND / "daily_shortlist"
FILES = sorted(PACKAGE.rglob("*.py"))
IDS = [p.stem for p in FILES]
BANNED = {"push", "trading", "alpaca", "portfolio", "gajjala_watch", "common_watch", "research_watch", "mcp_rs", "scanner", "requests", "httpx"}
ALLOWED = {"__future__", "asyncio", "hashlib", "json", "logging", "re", "datetime", "typing", "zoneinfo", "fastapi", "fastapi.responses",
           "pymongo.errors", "sepa", "chart_maps.gajjala.store", "ollama_chat.api", "rotation.api", "daily_shortlist", "daily_shortlist.check"}


def source(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def imported(text: str) -> set:
    out = set()
    for n in ast.walk(ast.parse(text)):
        if isinstance(n, ast.Import):
            out |= {(a.name, "") for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            out |= {(n.module or ".", a.name) for a in n.names}
    return out


def writes(text: str) -> set:
    tree = ast.parse(text)
    used = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    used |= {a.value for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") in ("getattr", "setattr")
             for a in n.args if isinstance(a, ast.Constant) and isinstance(a.value, str)}
    return used & (set(WRITE_NAMES) | {"_get_mongo", "aggregate", "database"})


def test_the_package_is_these_files():
    assert IDS == ["__init__", "api", "check", "constants", "serve", "store"]


@pytest.mark.parametrize("path", FILES, ids=IDS)
def test_NEG_it_imports_nothing_that_pushes_trades_scans_or_fetches(path):
    for module, name in imported(source(path)):
        assert module in ALLOWED and not (set(module.split(".")) | {name}) & BANNED, (module, name)
    assert {n for m, n in imported(source(path)) if m == "sepa"} <= {"prices"}
    assert not re.search(r"\b(open|eval|exec|__import__|import_module)\(", source(path))


@pytest.mark.parametrize("path", FILES, ids=IDS)
def test_NEG_only_the_store_writes_and_only_with_update_one(path):
    assert writes(source(path)) == ({"update_one", "_get_mongo", "database"} if path.stem == "store" else set())
    if path.stem == "store":
        assert re.findall(r'"\$\w+"', source(path)) == ['"$setOnInsert"']


@pytest.mark.parametrize("bad", ["c.insert_one({})", "db[x].delete_one({})", "f = c.replace_one", "getattr(c, 'drop')()"])
def test_NEG_the_write_check_sees_each_kind(bad):
    assert writes(bad)


def test_NEG_it_names_no_other_collection_and_no_address():
    keys = [ast.dump(n) for n in ast.walk(ast.parse(source(PACKAGE / "store.py"))) if isinstance(n, ast.Subscript) and "COLL" in ast.dump(n)
            and "Tuple" not in ast.dump(n.value)]
    assert C.COLL == "daily_shortlist_reports" and source(PACKAGE / "store.py").count("[C.COLL]") == len(keys) == 5
    for path in FILES:
        text = source(path)
        assert not re.search(r"[\w.]+@[\w.]+\.\w+", text), path.name
        for word in ("gajjala_watch_list", "gajjala_watch.", "common_watch", "research_watch", "analyst_targets", "rvol_obs", "key_levels", "price_cache", "scan_context"):
            assert word not in text, (path.name, word)


def test_NEG_as_committed_saving_is_off():
    lines = [s for s in source(PACKAGE / "constants.py").splitlines() if s.startswith("WRITES_ON")]
    assert len(lines) == 1 and lines[0].split("#")[0].split() == ["WRITES_ON", "=", "False"] and C.WRITES_ON is False


def test_NEG_nothing_but_main_uses_it_and_no_cron_and_not_the_mcp():
    users = set()
    for p in BACKEND.rglob("*.py"):
        rel = p.relative_to(BACKEND).as_posix()
        if not rel.startswith((".venv", "tests/", "daily_shortlist/")) and re.search(r"daily[_-]shortlist", p.read_text(encoding="utf-8", errors="replace")):
            users.add(rel)
    assert users == {"main.py"}
    assert not re.search(r"daily[_-]shortlist", source(BACKEND / "crontab"))
    assert not [p.name for p in (BACKEND / "mcp_rs").rglob("*") if p.suffix in (".py", ".json", ".md")
                and re.search(r"(?i)daily[_ -]shortlist", p.read_text(encoding="utf-8", errors="replace"))]


# ───────────────────────────────────────────── his 18 names
def test_his_seat_caps_are_the_ones_he_set():
    from chart_maps.gajjala_watch import constants as WC
    assert WC.MAX_SYMBOLS == WC.AUTO_MAX_SYMBOLS == 18


def test_a_stored_report_leaves_his_eighteen_names_as_they_are(monkeypatch):
    monkeypatch.setattr(C, "WRITES_ON", True)
    db = FakeDb()
    mine = {"_id": "owner", "symbols": [f"W{chr(65 + i)}" for i in range(18)]}
    db["gajjala_watch_list"].docs["owner"] = copy.deepcopy(mine)
    assert [T.put(post(f), NOW, db)["state"] for f in (SAMPLE, LEVELS, SAMPLE)] == ["stored", "stored", "already"]
    assert SV.payload(NOW, db=db)["state"] == "ready"
    his = db.colls["gajjala_watch_list"]
    assert his.docs == {"owner": mine} and his.read_calls == [] and his.write_calls == []
    assert {name for name, _w in db.write_calls()} == {C.COLL} and set(db.colls) == {C.COLL, "gajjala_watch_list"}
