"""Daily Shortlist: the two routes. The owner alone, before the body is read; nothing written over HTTP unless saving is on."""
from __future__ import annotations

import ast
import json
import re
import socket
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import auth
from daily_shortlist import api as API
from daily_shortlist import constants as C
from daily_shortlist import serve as SV
from daily_shortlist import store as T
from ollama_chat.api import PRIMARY_ADMIN_EMAIL as OWNER
from ollama_chat.api import require_primary_admin
from sepa import prices
from tests._mcp_rs_fakes import FakeDb
from tests.test_daily_shortlist_check_2026_12_30 import BOTH, LEVELS, NOW, SAMPLE, at, post
from tests.test_daily_shortlist_store_2026_12_30 import Handle

GET, SEND = "/chart-maps/daily-shortlist", "/chart-maps/daily-shortlist/report"
CO_OWNER, STRANGER = "co-owner@example.com", "stranger@example.com"
JSON = {"Content-Type": "application/json"}


@pytest.fixture(autouse=True)
def no_net(monkeypatch):
    connect = socket.socket.connect

    def refuse(self, addr, *a):
        if isinstance(addr, tuple) and addr[0] in ("127.0.0.1", "::1"):     # the test client's own loop
            return connect(self, addr, *a)
        raise AssertionError("a socket was opened")
    monkeypatch.setattr(socket.socket, "connect", refuse)


@pytest.fixture
def handle(monkeypatch):
    h = Handle(FakeDb())
    monkeypatch.setattr(prices, "_get_mongo", h)
    monkeypatch.setattr(API, "_now", lambda: NOW)
    return h


@pytest.fixture
def client(handle):
    app = FastAPI()
    app.include_router(API.router)
    return TestClient(app, raise_server_exceptions=False)


def head(who, **more):
    return dict(more, **({"X-User-Email": who} if who is not None else {}))


def send(client, body, who=OWNER):
    return client.post(SEND, json=body, headers=head(who))


BAD = {"a form": (415, dict(data={"v": 1})), "no type": (415, dict(content=b"{}")), "text": (415, dict(content=b"{}", headers={"Content-Type": "text/plain"})),
       "too long": (413, dict(content=b'"' + b"x" * C.BODY_MAX + b'"', headers=JSON)),
       "not json": (422, dict(content=b"{", headers=JSON)), "a list": (422, dict(content=b"[1]", headers=JSON)),
       "deep": (422, dict(content=b"[" * 60000, headers=JSON)), "nothing": (422, dict(content=b"", headers=JSON)),
       "not utf-8": (422, dict(content=b"\xff\xfe\xff", headers=JSON))}


# ───────────────────────────────────────────── who may ask
@pytest.mark.parametrize("writes", [True, False])
@pytest.mark.parametrize("who, code", [(None, 401), ("", 401), ("  ", 401), (STRANGER, 404), (CO_OWNER, 404), ("x" + OWNER, 404)])
def test_NEG_nobody_but_the_owner_gets_in_and_no_store_is_opened(client, handle, monkeypatch, who, code, writes):
    monkeypatch.setattr(C, "WRITES_ON", writes)
    monkeypatch.setattr(auth, "HOUSE_OWNER_EMAILS", [OWNER, CO_OWNER])
    assert auth.is_admin_email(CO_OWNER), "the co-owner is an admin elsewhere, and still not let in here"
    answers = [client.get(GET, headers=head(who)), client.get(GET, params={"report": SAMPLE["doc"]["_id"]}, headers=head(who)), send(client, post(), who)]
    answers += [client.post(SEND, **dict(kw, headers=head(who, **kw.get("headers", {})))) for _c, kw in BAD.values()]
    assert {r.status_code for r in answers} == {code} and len({r.text for r in answers}) == 1, "the same words whatever was asked"
    if code == 404:
        nowhere = client.get("/chart-maps/no-such-page", headers=head(who))
        assert answers[0].json() == nowhere.json()
    assert handle.opened == 0 and handle.db.colls == {}


def test_the_gate_is_the_existing_one_and_each_path_has_one_method():
    assert sorted((r.path, sorted(r.methods)) for r in API.router.routes) == [(GET, ["GET"]), (SEND, ["POST"])]
    assert (C.API_PATH, C.REPORT_PATH) == (GET, SEND)
    for route in API.router.routes:
        assert [d.call for d in route.dependant.dependencies] == [require_primary_admin] and route.include_in_schema is False


def test_NEG_no_other_method_and_not_listed(client):
    for path, verbs in ((GET, ("POST", "PUT", "PATCH", "DELETE")), (SEND, ("GET", "PUT", "PATCH", "DELETE"))):
        for verb in verbs:
            assert client.request(verb, path, headers=head(OWNER)).status_code == 405
    listed = client.get("/openapi.json")
    assert listed.status_code == 200 and "shortlist" not in listed.text


# ───────────────────────────────────────────── the owner
@BOTH
def test_a_sent_report_comes_back_as_it_was_sent(client, monkeypatch, fix):
    monkeypatch.setattr(C, "WRITES_ON", True)
    monkeypatch.setattr(API, "_now", lambda: at(fix["doc"]["received_at"]))
    r = send(client, fix["post"])
    assert (r.status_code, r.json()["state"], r.json()["id"]) == (200, "stored", fix["doc"]["_id"]) and r.headers["cache-control"] == "no-store"
    monkeypatch.setattr(API, "_now", lambda: at(fix["now"]))
    r = client.get(GET, headers=head(OWNER))
    assert r.status_code == 200 and r.json() == fix["served"] and r.headers["cache-control"] == "no-store"


def test_an_older_report_by_its_id_and_an_unknown_one(client, monkeypatch):
    monkeypatch.setattr(C, "WRITES_ON", True)
    for fix in (LEVELS, SAMPLE):
        send(client, fix["post"])
    r = client.get(GET, params={"report": LEVELS["doc"]["_id"]}, headers=head(OWNER)).json()
    assert (r["state"], r["report"]["is_latest"], r["report"]["today"], r["history_total"]) == ("ready", False, False, 2)
    r = client.get(GET, params={"report": "junk"}, headers=head(OWNER))
    assert (r.status_code, r.json()["state"], r.json()["report"]) == (200, "not_found", None)


def test_NEG_as_committed_the_owner_gets_off_and_nothing_is_opened(client, handle):
    r = send(client, post())
    assert r.status_code == 200 and r.json() == {"state": "off", "text": "Saving is off. Nothing was saved.", "id": None}
    assert handle.opened == 0 and handle.db.colls == {} and r.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("name", BAD)
@pytest.mark.parametrize("writes", [True, False])
def test_NEG_a_body_that_is_not_a_json_object(client, handle, monkeypatch, name, writes):
    monkeypatch.setattr(C, "WRITES_ON", writes)
    code, kw = BAD[name]
    r = client.post(SEND, **dict(kw, headers=head(OWNER, **kw.get("headers", {}))))
    assert r.status_code == code and r.json()["detail"].endswith("Nothing was saved.") and handle.opened == 0
    assert r.headers["cache-control"] == "no-store"


def test_NEG_a_refused_report_is_200_with_its_state(client, handle, monkeypatch):
    monkeypatch.setattr(C, "WRITES_ON", True)
    body = post()
    body["groups"]["luk_buy"]["rows"] = [{"symbol": "NVDA"}]
    r = send(client, body)
    assert (r.status_code, r.json()["state"]) == (200, "not_in_report") and "NVDA" in r.json()["text"] and handle.opened == 0
    r = client.post(SEND, content=b'{"\\ud800": 1}', headers=head(OWNER, **JSON))
    assert (r.status_code, r.json()["state"]) == (200, "bad_shape")


def test_NEG_a_time_the_page_cannot_show_is_never_stored_and_the_other_reports_still_open(client, handle, monkeypatch):
    monkeypatch.setattr(C, "WRITES_ON", True)
    for fix in (LEVELS, SAMPLE):
        assert send(client, fix["post"]).json()["state"] == "stored"
    r = send(client, post(reported_at="0001-01-01T00:00:00Z"))
    assert (r.status_code, r.json()["state"], r.json()["id"]) == (200, "bad_time", None)
    assert set(handle.db[C.COLL].docs) == {LEVELS["doc"]["_id"], SAMPLE["doc"]["_id"]}
    for asked in ({}, {"report": LEVELS["doc"]["_id"]}, {"report": SAMPLE["doc"]["_id"]}):
        r = client.get(GET, params=asked, headers=head(OWNER)).json()
        assert (r["state"], r["history_total"]) == ("ready", 2), asked


# ───────────────────────────────────────────── switched off, faults
@pytest.mark.parametrize("value", [False, None, 1, "yes"])
def test_NEG_serving_off_opens_nothing(client, handle, monkeypatch, value):
    monkeypatch.setattr(C, "SERVE_ON", value)
    r = client.get(GET, headers=head(OWNER))
    assert (r.status_code, r.json()["state"], r.json()["report"]) == (200, "off", None) and handle.opened == 0


def test_NEG_a_fault_is_not_a_500_and_leaks_nothing(client, handle, monkeypatch, caplog):
    handle.db = None
    assert client.get(GET, headers=head(OWNER)).json()["state"] == "error"

    def boom(*a, **k):
        raise RuntimeError("secret detail")
    monkeypatch.setattr(T, "read_db", boom)
    monkeypatch.setattr(C, "WRITES_ON", True)
    for r in (client.get(GET, headers=head(OWNER)), send(client, post())):
        assert r.status_code == 200 and r.json()["state"] == "error" and "secret" not in r.text
    monkeypatch.setattr(SV, "payload", boom)
    r = client.get(GET, headers=head(OWNER))
    assert r.json() == json.loads(json.dumps(SV.closed("error"))) and "secret" not in caplog.text


# ───────────────────────────────────────────── main.py
def test_main_mounts_it_once_right_after_daily_gainers():
    src = (Path(API.__file__).parents[1] / "main.py").read_text(encoding="utf-8")
    calls = [n.value.args[0].id for n in ast.parse(src).body if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)
             and getattr(n.value.func, "attr", "") == "include_router" and n.value.args and isinstance(n.value.args[0], ast.Name)]
    assert calls.count("daily_shortlist_router") == 1 and calls[calls.index("daily_gainers_router") + 1] == "daily_shortlist_router"
    assert re.search(r"app\.include_router\(daily_gainers_router\)\nfrom daily_shortlist\.api import router as daily_shortlist_router "
                     r"[^\n]*\napp\.include_router\(daily_shortlist_router\)\n", src)
