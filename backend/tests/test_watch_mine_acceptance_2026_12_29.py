"""Ajay's Watch List: the acceptance checks on the backend side (2026-12-29). Ajay: "I need to have a Ajays watch list with
removable button when I do the watch plus button please".

His list is the `owner` doc; the seats the app fills by itself are other docs. Invented names only; no database, no network.
NEGATIVES: an app seat never lands on his doc, nobody but the owner writes it, no chat / model / agent module can reach it."""
from __future__ import annotations

import ast
import copy
import re
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from auth import current_user_email
from chart_maps.gajjala_watch import api as API
from chart_maps.gajjala_watch import colls as CO
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import payload as PL
from chart_maps.gajjala_watch import store as ST
from common_watch import mine as M
from tests.test_common_watch_build import MON
from tests.test_gajjala_watch_auto_2026_11_17 import T0, auto_doc, entry, fake_db, rdoc, run, scan, stores

BACKEND = Path(__file__).resolve().parents[1]
OWNER, OTHER = "owner@example.com", "other@example.com"
NAMES = [f"A{chr(65 + i)}" for i in range(C.MAX_SYMBOLS)]


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setenv(C.ENV_ENABLED, "1")
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
    monkeypatch.setattr(ST, "aplus_names", lambda names: set())     # nobody is A+ here: no read


def doc(db, doc_id=C.LIST_DOC_ID):
    return copy.deepcopy(db[C.COLL_LIST].docs.get(doc_id))


def his(db):
    return CO.symbols_of(CO.owner_doc(db, True))                    # a fresh strict read, never a held answer


def add(db, sym):
    return ST.add(sym, by=OWNER, db=db)


def remove(db, sym):
    return ST.remove(sym, by=OWNER, db=db)


def section(db):
    return [r["symbol"] for r in M.payload(MON, SimpleNamespace(doc=lambda: CO.owner_doc(db, True)))["rows"]]


# ── his list and the app's seats are two caps ──────────────────────────────────────────────────────────────────────
def full_auto():
    return auto_doc(entries=[entry(f"L{chr(65 + i)}") for i in range(C.AUTO_MAX_SYMBOLS)])


def test_the_apps_seats_at_their_cap_do_not_block_or_count_against_his_add():
    db = fake_db(manual=["OMH"], auto=full_auto())
    before = doc(db, C.AUTO_DOC_ID)
    out = add(db, "NVDA")
    assert out["state"] == "added" and his(db) == ["OMH", "NVDA"]
    assert doc(db, C.AUTO_DOC_ID) == before and len(before["entries"]) == C.AUTO_MAX_SYMBOLS


def test_his_list_at_its_cap_replaces_his_oldest_and_leaves_the_apps_seats_alone():
    db = fake_db(manual=NAMES, auto=full_auto())
    before = doc(db, C.AUTO_DOC_ID)
    out = add(db, "ZZZ")
    assert (out["state"], out["replaced"]) == ("replaced", NAMES[0]) and his(db) == NAMES[1:] + ["ZZZ"]
    assert doc(db, C.AUTO_DOC_ID) == before


def test_NEGATIVE_an_app_seat_never_lands_on_his_doc():
    db = fake_db(manual=NAMES)                                      # his list is full: the app still has its own seats
    before = doc(db)
    res = run(db, stores(gg5=[rdoc("LOUD")], scans=[scan("LOUD", 5e6)]))
    assert res["added"] == ["LOUD"] and [e["symbol"] for e in doc(db, C.AUTO_DOC_ID)["entries"]] == ["LOUD"]
    assert doc(db) == before and "LOUD" not in his(db) and "LOUD" not in section(db)
    assert {q["_id"] for q in db[C.COLL_LIST].updates} == {C.AUTO_DOC_ID}


# ── who can write his list ─────────────────────────────────────────────────────────────────────────────────────────
STORE = "chart_maps.gajjala_watch.store"
ADD_ROUTE = re.compile(r"gajjala-watch/symbols|\bAPI_SYMBOL_PATH\b")
MODEL_PATH = re.compile(r"chat|llm|ollama|hermes|mcp|agent", re.I)


def _module(rel: str, node: ast.ImportFrom) -> str:
    """The absolute name a `from … import` reads."""
    if not node.level:
        return node.module or ""
    pkg = list(Path(rel).parent.parts)
    return ".".join([*pkg[:len(pkg) - node.level + 1], *([node.module] if node.module else [])])


def store_use(rel: str, src: str) -> tuple:
    """(imports the watch store, the functions that name its `add`) of one source file; "" = module level."""
    tree = ast.parse(src)
    mods, adds, seen = set(), set(), False
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom):
            base = _module(rel, n)
            for a in n.names:
                if f"{base}.{a.name}" == STORE:
                    mods.add(a.asname or a.name)
                elif base == STORE:
                    seen = True
                    if a.name in ("add", "*"):
                        adds.add(a.asname or "add")
        elif isinstance(n, ast.Import):
            mods |= {a.asname or a.name for a in n.names if a.name == STORE}
        elif isinstance(n, ast.Constant) and n.value == STORE:      # importlib
            seen = True
    who = set()

    def walk(node, fn):
        for c in ast.iter_child_nodes(node):
            if isinstance(c, ast.Attribute) and c.attr == "add" and ast.unparse(c.value) in mods:
                who.add(fn)
            if isinstance(c, ast.Name) and c.id in adds and isinstance(c.ctx, ast.Load):
                who.add(fn)
            walk(c, c.name if isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef)) else fn)
    walk(tree, "")
    return bool(mods or adds or seen), who


def offends(rel: str, src: str) -> bool:
    """A chat / model / agent module that can reach his list."""
    return bool(MODEL_PATH.search(rel)) and (store_use(rel, src)[0] or bool(ADD_ROUTE.search(src)))


@pytest.fixture(scope="module")
def sources():
    out = {}
    for p in sorted(BACKEND.rglob("*.py")):
        rel = p.relative_to(BACKEND)
        if rel.parts[0] in ("tests", ".venv", "venv") or "__pycache__" in rel.parts:
            continue
        out[rel.as_posix()] = p.read_text(encoding="utf-8")
    return out


def test_the_add_route_is_the_only_caller_of_the_owner_add(sources):
    got = {(rel, fn) for rel, src in sources.items() if "store" in src for fn in store_use(rel, src)[1]}
    assert got == {("chart_maps/gajjala_watch/api.py", "gajjala_watch_add")}
    r = [r for r in API.router.routes if r.endpoint is API.gajjala_watch_add]
    assert [(x.path, x.methods) for x in r] == [(C.API_SYMBOL_PATH, {"POST"})]


def test_no_chat_model_or_agent_module_can_reach_his_list(sources):
    model = [rel for rel in sources if MODEL_PATH.search(rel)]
    assert {"chat/api.py", "ollama_chat/api.py", "ollama_chat/hermes.py", "mcp_rs/server.py", "llm/__init__.py"} <= set(model)
    assert [rel for rel in model if offends(rel, sources[rel])] == []


@pytest.mark.parametrize("src", [
    "from chart_maps.gajjala_watch import store as ST\ndef f(s):\n    ST.add(s, by='x')",
    "def f(s):\n    from chart_maps.gajjala_watch.store import add as put\n    put(s, by='x')",
    "import chart_maps.gajjala_watch.store as W\ndef f(s):\n    return to_thread(W.add, s)",
    "import chart_maps.gajjala_watch.store\ndef f(s):\n    chart_maps.gajjala_watch.store.add(s, by='x')",
])
def test_NEGATIVE_the_scanner_bites(src):
    assert store_use("chat/tools.py", src) == (True, {"f"}) and offends("chat/tools.py", src)


def test_NEGATIVE_the_scanner_reads_relative_imports_the_route_and_importlib():
    assert store_use("chart_maps/gajjala_watch/x.py", "from . import store as ST\nST.add('A', by='x')") == (True, {""})
    assert store_use("chart_maps/luk/x.py", "from ..gajjala_watch.store import add\ndef f():\n    add('A')") == (True, {"f"})
    assert offends("llm/x.py", "import requests\nrequests.post(BASE + '/chart-maps/gajjala-watch/symbols/NVDA')")
    assert offends("mcp_rs/x.py", "m = importlib.import_module('chart_maps.gajjala_watch.store')")


def test_NEGATIVE_the_scanner_passes_another_store_and_a_plain_set():
    assert store_use("setups/x.py", "from . import store\nstore.add('A')") == (False, set())
    assert store_use("chart_maps/x.py", "from chart_maps.gajjala_watch.store import normalize\nseen = set()\nseen.add('A')") == (True, set())
    assert not offends("chat/x.py", "seen = set()\nseen.add('A')")


# ── one add, one row ───────────────────────────────────────────────────────────────────────────────────────────────
def test_three_adds_of_one_name_are_one_row():
    db = fake_db(manual=["OMH"])
    first = add(db, "NVDA")
    rows = doc(db)["symbols"]
    later = [add(db, "nvda"), add(db, " NVDA ")]
    assert [a["state"] for a in [first, *later]] == ["added", "already", "already"]
    assert doc(db)["symbols"] == rows == ["OMH", "NVDA"] and all(a["symbols"] == rows for a in later)
    assert sorted(section(db)) == ["NVDA", "OMH"]


def test_crml_and_crmx_are_two_names(monkeypatch):
    clock = iter(T0 + timedelta(minutes=i) for i in range(9))
    monkeypatch.setattr(ST, "_now_utc", lambda: next(clock))
    db = fake_db(manual=[])
    assert [add(db, s)["state"] for s in ("CRML", "CRMX")] == ["added", "added"]
    assert his(db) == ["CRML", "CRMX"] and section(db) == ["CRMX", "CRML"]
    crmx = doc(db)["added"]["CRMX"]
    assert add(db, "CRML")["state"] == "already"
    assert his(db) == ["CRML", "CRMX"] and doc(db)["added"]["CRMX"] == crmx
    assert sorted(section(db)) == ["CRML", "CRMX"]


def test_NEGATIVE_crm_alone_is_not_on_the_list_and_removing_crml_keeps_crmx():
    db = fake_db(manual=["CRML", "CRMX"])
    assert "CRM" not in his(db) and remove(db, "CRM")["state"] == "absent" and his(db) == ["CRML", "CRMX"]
    out = remove(db, "CRML")
    assert (out["state"], out["symbols"]) == ("removed", ["CRMX"]) and his(db) == section(db) == ["CRMX"]


# ── a removal stays ────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_removed_name_stays_off_until_he_adds_it_again():
    db = fake_db(manual=["OMH", "NVDA"])
    assert remove(db, "NVDA")["state"] == "removed"
    assert his(db) == section(db) == ["OMH"]
    # the app may seat it by its own rules, a move and a second remove find nothing: his doc never gets it back
    res = run(db, stores(gg5=[rdoc("NVDA")], scans=[scan("NVDA", 5e6)]))
    assert res["added"] == ["NVDA"]
    assert ST.move_top("NVDA", by=OWNER, db=db)["state"] == "absent" and remove(db, "NVDA")["state"] == "absent"
    assert his(db) == section(db) == ["OMH"]
    assert add(db, "NVDA")["state"] == "added" and his(db) == ["OMH", "NVDA"]


# ── the owner only ─────────────────────────────────────────────────────────────────────────────────────────────────
def client(monkeypatch, db, email):
    import ollama_chat.api as OA
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: e == OWNER)
    monkeypatch.setattr(CO, "_db", lambda: db)
    monkeypatch.setattr(API, "_request_build", lambda new_only=False: "stub")
    monkeypatch.setattr(API, "_broker_note", lambda out: out)
    app = FastAPI()
    app.include_router(API.router)
    app.dependency_overrides[current_user_email] = lambda: email
    return TestClient(app)


def test_the_owner_adds_through_the_route(monkeypatch):
    db = fake_db(manual=["OMH"])
    r = client(monkeypatch, db, OWNER).post(C.API_SYMBOL_PATH.format(symbol="NVDA"))
    assert r.status_code == 200 and r.json()["state"] == "added" and his(db) == ["OMH", "NVDA"]


def test_NEGATIVE_anyone_else_is_refused_and_nothing_is_written(monkeypatch):
    db = fake_db(manual=["OMH"])
    before = doc(db)
    r = client(monkeypatch, db, OTHER).post(C.API_SYMBOL_PATH.format(symbol="NVDA"))
    assert r.status_code == 404 and "OMH" not in r.text
    assert doc(db) == before and db[C.COLL_LIST].writes == 0


def test_NEGATIVE_a_save_that_fails_says_so_and_changes_nothing(monkeypatch):
    db = fake_db(manual=["OMH"], list_fail=True)
    out = client(monkeypatch, db, OWNER).post(C.API_SYMBOL_PATH.format(symbol="NVDA")).json()
    assert (out["state"], out["text"]) == ("error", PL.STORE_TEXT["error"])
    db[C.COLL_LIST].fail = False
    assert his(db) == ["OMH"]
