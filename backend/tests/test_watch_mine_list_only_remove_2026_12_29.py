"""✕ on Ajay's Watch List takes a name off HIS list and touches nothing else (2026-12-29). His ask, relayed: "list-only
remove", "no scanner side effects"; the old board's remove keeps doing what it does.

The list collection holds seven docs: his (`owner`) and six the app writes. Invented names, no database, no network."""
from __future__ import annotations

import ast
import copy
import importlib
import inspect
import textwrap
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from auth import current_user_email
from chart_maps.gajjala import on_demand as OD
from chart_maps.gajjala_watch import api as WA
from chart_maps.gajjala_watch import colls as CO
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import payload as PL
from chart_maps.gajjala_watch import store as ST
from common_watch import api as API
from common_watch import constants as CC
from tests.test_gajjala_watch_auto_2026_11_17 import ISO, S, auto_doc, entry, fake_db, rdoc, run, scan, stores

OWNER, OTHER = "owner@example.invalid", "other@example.invalid"
URL = "/chart-maps/common-watch/mine/{symbol}"
PKG = Path(API.__file__).resolve().parent
BUILDERS = ("_request_build", "_request_night", "_vp_build", "_vp_body")       # each may spawn a provider read
ENGINES = ("auto", "allrules", "eodwatch", "eodpot", "runseat")
APP_DOCS = (C.AUTO_DOC_ID, C.RULES_DOC_ID, C.RUNNERS_DOC_ID, C.NEWPOT_DOC_ID, C.EOD_DOC_ID, C.EODPOT_DOC_ID)
STAMP = datetime(2026, 11, 17, 15, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setenv(C.ENV_ENABLED, "1")
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)


@pytest.fixture(autouse=True)
def builds(monkeypatch):
    """Every way the old board's api starts a child that reads the provider, recorded. No remove here may start one."""
    got = []
    for name in BUILDERS:
        monkeypatch.setattr(WA, name, lambda *a, _n=name, **k: got.append(_n) or "spawned")
    monkeypatch.setattr(OD, "_spawn", lambda *a, **k: got.append("_spawn"))
    yield got
    assert got == []


def seeded(names=("OMH", "NVDA", "AMD"), seat="NVDA", **kw):
    """His list plus every app doc, each holding `seat`."""
    db = fake_db(manual=names, auto=auto_doc(entries=[entry(seat), entry("LOUD")]), **kw)
    docs = db[C.COLL_LIST].docs
    docs[C.LIST_DOC_ID].update(added={CO.fold(n): STAMP for n in names}, moved={CO.fold(n): STAMP for n in names})
    for i, doc_id in enumerate(APP_DOCS[1:]):
        docs[doc_id] = {"_id": doc_id, "rev": i, "session": ISO, "dismissed": [], "removed": [], "judged": {},
                        "seen": {seat: {"broke_et": None, "at": STAMP}},
                        "entries": [{"symbol": seat, "session": ISO, "last_met_session": ISO, "added_at": STAMP}]}
    for name in (C.COLL_TILES, C.COLL_ALERTS, C.COLL_STATE):
        db[name].docs[seat] = {"_id": seat, "symbol": seat, "at": STAMP}
    return db


def frozen(db):
    """Every stored doc of every collection except his, as text: a changed byte shows."""
    return {(coll, k): repr(v) for coll, c in db.items() for k, v in c.docs.items()
            if (coll, k) != (C.COLL_LIST, C.LIST_DOC_ID)}


def his(db):
    return copy.deepcopy(db[C.COLL_LIST].docs[C.LIST_DOC_ID])


def writes(db):
    return sum(c.writes for c in db.values())


@pytest.fixture
def app(monkeypatch):
    import ollama_chat.api as OA
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: e == OWNER)

    def make(db, email=OWNER, override=True):
        monkeypatch.setattr(CO, "_db", lambda: db)
        a = FastAPI()
        a.include_router(API.router)
        a.include_router(WA.router)
        if override:
            a.dependency_overrides[current_user_email] = lambda: email
        return TestClient(a)
    return make


@pytest.fixture
def no_dismiss(monkeypatch):
    called = []
    for name in ENGINES:
        mod = importlib.import_module(f"chart_maps.gajjala_watch.{name}")
        monkeypatch.setattr(mod, "dismiss", lambda *a, _n=name, **k: called.append(_n))
    return called


# ── only his list changes ──────────────────────────────────────────────────────────────────────────────────────────
def test_exactly_that_name_leaves_and_every_other_doc_is_the_same(app, no_dismiss, builds):
    db = seeded()
    before, rest = his(db), frozen(db)
    assert {k for coll, k in rest if coll == C.COLL_LIST} == set(APP_DOCS)
    r = app(db).delete(URL.format(symbol="NVDA"))
    assert r.status_code == 200
    assert r.json() == {"state": "removed", "symbols": ["OMH", "AMD"], "symbol": "NVDA", "text": PL.store_text("removed", "NVDA")}
    after = his(db)
    assert after["symbols"] == [s for s in before["symbols"] if s != "NVDA"]
    assert after["added"] == after["moved"] == {"OMH": STAMP, "AMD": STAMP} and after["by"] == OWNER
    assert frozen(db) == rest and writes(db) == 1 and no_dismiss == []
    assert {q["_id"] for q in db[C.COLL_LIST].updates} == {C.LIST_DOC_ID}
    assert builds == []


def test_the_owners_remove_works_with_the_page_switched_off(app, monkeypatch, no_dismiss):
    """The switch hides the page; it never strands a name on his list."""
    monkeypatch.setattr(CC, "COMMON_WATCH_ON", False)
    db = seeded()
    rest = frozen(db)
    out = app(db).delete(URL.format(symbol="NVDA")).json()
    assert (out["state"], out["symbols"]) == ("removed", ["OMH", "AMD"]) and his(db)["symbols"] == ["OMH", "AMD"]
    assert frozen(db) == rest and writes(db) == 1 and no_dismiss == []


def test_NEGATIVE_the_build_recorder_bites(app, builds, monkeypatch):
    """➕ does start the minute-bar build child, so the recorder sees a real call of the old board's api."""
    monkeypatch.setattr(WA, "_broker_note", lambda out: out)
    assert app(seeded()).post(C.API_SYMBOL_PATH.format(symbol="ZZZ")).json()["state"] == "added"
    assert builds == ["_request_build"]
    builds.clear()


def test_a_name_that_is_also_an_app_seat_keeps_its_seat(app):
    db = seeded()
    app(db).delete(URL.format(symbol="nvda"))
    auto = db[C.COLL_LIST].docs[C.AUTO_DOC_ID]
    assert [e["symbol"] for e in auto["entries"]] == ["NVDA", "LOUD"] and auto["dismissed"] == auto["removed"] == []


def test_the_app_may_still_seat_the_name_and_the_old_remove_still_keeps_it_off(app, monkeypatch):
    """The one difference between the two removes, read by the real minute step."""
    from chart_maps.gajjala_watch import build as BLD
    monkeypatch.setattr(BLD, "session_of", lambda now: (S, True, True))
    got = {}
    for path in (URL, C.API_SYMBOL_PATH):
        db = fake_db(manual=["OMH", "NVDA"], auto=auto_doc())
        assert app(db).delete(path.format(symbol="NVDA")).json()["state"] == "removed"
        got[path] = run(db, stores(gg5=[rdoc("NVDA")], scans=[scan("NVDA", 5e6)]))["added"]
        assert his(db)["symbols"] == ["OMH"]
    assert got == {URL: ["NVDA"], C.API_SYMBOL_PATH: []}


def test_it_leaves_the_state_a_replace_at_the_cap_already_leaves(app, monkeypatch):
    """A name off his list and not kept off the app's lists is not a new state: his 19th add makes one today."""
    monkeypatch.setattr(ST, "aplus_names", lambda names: set())
    names = [f"A{chr(65 + i)}" for i in range(C.MAX_SYMBOLS)]
    old, feed = names[0], lambda: stores(gg5=[rdoc(names[0])], scans=[scan(names[0], 5e6)])
    capped, single = fake_db(manual=names, auto=auto_doc()), fake_db(manual=names, auto=auto_doc())
    assert ST.add("ZZZ", by=OWNER, db=capped)["replaced"] == old
    assert app(single).delete(URL.format(symbol=old)).json()["state"] == "removed"
    assert run(capped, feed())["added"] == run(single, feed())["added"] == [old]
    a, b = (d[C.COLL_LIST].docs[C.AUTO_DOC_ID] for d in (capped, single))
    assert repr(a) == repr(b)


def test_removing_crml_leaves_crmx(app):
    db = seeded(names=("CRML", "CRMX"), seat="CRML")
    out = app(db).delete(URL.format(symbol="CRML")).json()
    assert (out["state"], out["symbols"]) == ("removed", ["CRMX"]) and his(db)["symbols"] == ["CRMX"]


def test_a_class_share_leaves_by_either_spelling(app):
    db = seeded(names=("BRK.B", "OMH"), seat="BRK.B")
    out = app(db).delete(URL.format(symbol="brk-b")).json()
    assert (out["state"], out["symbol"], out["symbols"]) == ("removed", "BRK.B", ["OMH"])


def test_the_answer_is_the_stores_own_and_the_old_routes_shape(app, monkeypatch):
    a = app(seeded()).delete(URL.format(symbol="NVDA")).json()
    b = app(seeded()).delete(C.API_SYMBOL_PATH.format(symbol="NVDA")).json()
    assert a == b
    mark, seen = {"state": "removed", "x": 1}, []
    monkeypatch.setattr(ST, "remove", lambda *p, **k: seen.append((p, k)) or mark)
    assert app(seeded()).delete(URL.format(symbol="NVDA")).json() == mark and seen == [(("NVDA",), {"by": OWNER})]


# ── negatives ──────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("sym", ["CRM", "ZZZ", "LOUD"])
def test_NEGATIVE_a_name_not_on_his_list_is_absent_and_nothing_is_written(app, no_dismiss, sym):
    db = seeded(names=("CRML", "CRMX"), seat="CRML")
    before, rest = his(db), frozen(db)
    out = app(db).delete(URL.format(symbol=sym)).json()
    assert out == {"state": "absent", "symbols": ["CRML", "CRMX"], "symbol": sym, "text": PL.store_text("absent", sym)}
    assert his(db) == before and frozen(db) == rest and writes(db) == 0 and no_dismiss == []


@pytest.mark.parametrize("sym", ["TOOLONGX", "$OMH", "OM%20H", "OMH1"])
def test_NEGATIVE_junk_is_absent_and_nothing_is_written(app, sym):
    db = seeded()
    out = app(db).delete(URL.format(symbol=sym)).json()
    assert (out["state"], out["symbol"], out["symbols"]) == ("absent", None, ["OMH", "NVDA", "AMD"]) and writes(db) == 0


@pytest.mark.parametrize("on", [True, False])
@pytest.mark.parametrize("sym", ["NVDA", "ZZZ", "$"])
def test_NEGATIVE_anyone_else_gets_the_old_routes_404_and_nothing_is_written(app, monkeypatch, sym, on):
    monkeypatch.setattr(CC, "COMMON_WATCH_ON", on)
    db = seeded()
    before, rest = his(db), frozen(db)
    c = app(db, OTHER)
    r, old = c.delete(URL.format(symbol=sym)), c.delete(C.API_SYMBOL_PATH.format(symbol=sym))
    assert r.status_code == old.status_code == 404 and r.json() == old.json() and "NVDA" not in r.text
    assert his(db) == before and frozen(db) == rest and writes(db) == 0


def test_NEGATIVE_no_sign_in_is_refused_as_on_the_old_route(app):
    db = seeded()
    c = app(db, override=False)
    r, old = c.delete(URL.format(symbol="NVDA")), c.delete(C.API_SYMBOL_PATH.format(symbol="NVDA"))
    assert r.status_code == old.status_code >= 400 and r.json() == old.json() and writes(db) == 0


def test_the_gate_is_the_old_routes_own():
    dep = inspect.signature(API.common_watch_mine_remove).parameters["email"].default.dependency
    assert dep is inspect.signature(WA.gajjala_watch_remove).parameters["email"].default.dependency


def test_NEGATIVE_a_list_that_cannot_be_read_is_the_served_error_and_stays_whole(app, no_dismiss):
    db = seeded(list_fail=True)
    before = his(db)
    r = app(db).delete(URL.format(symbol="NVDA"))
    assert r.status_code == 200
    assert r.json() == {"state": "error", "symbols": [], "symbol": "NVDA", "text": PL.store_text("error", "NVDA")}
    assert his(db) == before and no_dismiss == []


def test_NEGATIVE_a_write_that_fails_is_the_served_error_and_the_name_stays(app):
    db = seeded()
    before = his(db)

    def boom(*a, **k):
        raise RuntimeError("mongodb://secret")
    db[C.COLL_LIST].update_one = boom
    r = app(db).delete(URL.format(symbol="NVDA"))
    assert (r.status_code, r.json()["state"], r.json()["text"]) == (200, "error", PL.store_text("error", "NVDA"))
    assert "secret" not in r.text and his(db) == before


def test_NEGATIVE_a_store_that_raises_is_the_old_routes_error_answer(app, monkeypatch):
    db = seeded()

    def boom(*a, **k):
        raise RuntimeError("mongodb://secret")
    monkeypatch.setattr(ST, "remove", boom)
    r = app(db).delete(URL.format(symbol="nvda"))
    assert r.status_code == 200 and r.json() == {"state": "error", "symbols": ["OMH", "NVDA", "AMD"], "symbol": "NVDA",
                                                 "text": PL.store_text("error", "NVDA")}
    assert writes(db) == 0


@pytest.mark.parametrize("method", ["get", "post", "put", "patch"])
def test_NEGATIVE_the_path_only_deletes(app, method):
    db = seeded()
    assert getattr(app(db), method)(URL.format(symbol="NVDA")).status_code == 405 and writes(db) == 0


def test_NEGATIVE_there_is_no_clear_all(app):
    db = seeded()
    c = app(db)
    assert c.delete(CC.MINE_PATH).status_code == 405 and c.delete(CC.MINE_PATH + "/", follow_redirects=False).status_code != 200
    assert his(db)["symbols"] == ["OMH", "NVDA", "AMD"] and writes(db) == 0


# ── source guards ──────────────────────────────────────────────────────────────────────────────────────────────────
FORBIDDEN = {*ENGINES, *BUILDERS, "_spawn", "on_demand", "subprocess", "dismiss", "_dismiss", "_rules_dismiss", "_eod_dismiss", "_eodpot_dismiss", "_runseat_x",
             "gajjala_watch_remove", "AUTO_MODULE", "RULES_MODULE", "EOD_MODULE", "EODPOT_MODULE", "RUNSEAT_MODULE",
             "importlib", "import_module", "getattr"}


def words(src):
    """Every name, attribute, import and string of a piece of code."""
    out = set()
    for n in ast.walk(ast.parse(textwrap.dedent(src))):
        if isinstance(n, ast.Name):
            out.add(n.id)
        elif isinstance(n, ast.Attribute):
            out.add(n.attr)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            for name in [getattr(n, "module", None) or "", *(a.name for a in n.names)]:
                out |= set(name.split("."))
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and " " not in n.value:
            out |= set(n.value.split("."))
    return out


def store_reach(src):
    """The attributes read off the watch store (`….ST.<name>`)."""
    return {n.attr for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Attribute)
            and ((isinstance(n.value, ast.Attribute) and n.value.attr == "ST"))}


def test_the_routes_file_names_no_dismissal_and_no_build():
    assert words(inspect.getsource(API)) & FORBIDDEN == set()


@pytest.mark.parametrize("src", ["WA._dismiss(s, e)", "from chart_maps.gajjala_watch import auto",
                                 "x = 'chart_maps.gajjala_watch.eodpot'", "WA.gajjala_watch_remove(s)", "getattr(WA, k)(s)",
                                 "WA._request_build(new_only=True)"])
def test_NEGATIVE_the_dismissal_guard_bites(src):
    assert words(src) & FORBIDDEN


def test_the_package_reaches_the_list_store_for_this_one_remove_only():
    """The package guard bans importing the store; this route reads it off the old board's api module. Pinned here, so
    that way in stays one file, one write."""
    got = {f.relative_to(PKG).as_posix(): store_reach(f.read_text(encoding="utf-8")) for f in sorted(PKG.rglob("*.py"))}
    assert {k: v for k, v in got.items() if v} == {"api.py": {"normalize", "remove"}}
    calls = [n for n in ast.walk(ast.parse(inspect.getsource(API))) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Attribute) and n.func.attr == "remove"]
    assert len(calls) == 1 and "WA.ST.remove(symbol, by=email)" in inspect.getsource(API._mine_remove)


def test_NEGATIVE_the_store_guard_bites():
    assert store_reach("WA.ST.add(s, by=e)") == {"add"}


def test_the_old_remove_is_untouched_store_first_then_every_dismissal_in_its_order():
    fn = ast.parse(inspect.getsource(WA.gajjala_watch_remove)).body[0]
    calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and ast.unparse(n.func) == "asyncio.to_thread"]
    order = [ast.unparse(n.args[0]) for n in sorted(calls, key=lambda n: n.lineno)]
    assert order == ["ST.remove", "_dismiss", "_rules_dismiss", "_eod_dismiss", "_eodpot_dismiss", "_rules_error", "_eod_error"]
    r = [(x.path, x.methods) for x in WA.router.routes if x.endpoint is WA.gajjala_watch_remove]
    assert r == [(C.API_SYMBOL_PATH, {"DELETE"})]


def test_NEGATIVE_the_old_remove_still_dismisses(app, no_dismiss):
    assert app(seeded()).delete(C.API_SYMBOL_PATH.format(symbol="NVDA")).json()["state"] == "removed"
    assert no_dismiss == ["auto", "allrules", "eodwatch", "eodpot"]


def test_the_route_is_registered_once():
    r = [(x.path, x.methods) for x in API.router.routes if x.endpoint is API.common_watch_mine_remove]
    assert r == [(URL, {"DELETE"})] and CC.MINE_SYMBOL_PATH == URL
    assert [x.path for x in API.router.routes if x.methods - {"GET", "HEAD"}] == [URL]
