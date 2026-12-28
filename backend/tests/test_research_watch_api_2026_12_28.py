"""🔬 Research Watch List: the two routes (build spec 2026-12-28 §3.5, package R3).

Dot, for Ajay, 2026-12-28: "persistent owner-scoped", "narrow owner-scoped add/remove API/UI", "No new access permissions".

The routes run for real over the house fakes; every provider, push and order path raises (`_guards` of the #42 tab test). All
tickers are made up. The owner's address is read from the gate's own module, never typed here.
"""
from __future__ import annotations

import asyncio
import json
import threading
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import auth
from analyst_targets import read as R
from chart_maps import news_fud
from mcp_rs.db import Accessor
from research_watch import api as API
from research_watch import store
from research_watch import tab as RT
from tests._mcp_rs_fakes import Factory
from tests.test_analyst_targets_sales_2026_12_27 import strings
from tests.test_analyst_targets_tab_2026_12_27 import NOW, OTHER, OWNER, World, _guards, env  # noqa: F401
from tests.test_research_watch_store_2026_12_28 import Db
from tests.test_research_watch_tab_2026_12_28 import bind, keys_of, roster_world, syms  # noqa: F401

TAB, EDIT = "/chart-maps/research-watch", "/chart-maps/research-watch/edit"
CO_OWNER = "co-owner@example.com"
ADD = {"act": "add", "symbol": "ZZAB", "group": "sensors", "reason": "a made-up reason"}


@pytest.fixture
def client(monkeypatch):
    real = RT.served
    monkeypatch.setattr(RT, "served", lambda **kw: real(**dict(kw, now=NOW)))      # the clock of the #42 world
    app = FastAPI()
    app.include_router(API.router)
    return TestClient(app)


def head(who):
    return {"X-User-Email": who} if who else {}


def read(client, who=OWNER, **params):
    r = client.get(TAB, params=params, headers=head(who))
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store" and "@" not in r.text
    return r.json()


def edit(client, body, who=OWNER):
    r = client.post(EDIT, json=body, headers=head(who))
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store" and "@" not in r.text
    out = r.json()
    assert set(out) == {"state", "text", "symbol", "group"}
    return out


@pytest.fixture
def untouched(monkeypatch):
    """Every way to a store, recorded: a call that an `except` hides still shows."""
    seen: list = []

    def refuse(name):
        def _r(*a, **k):
            seen.append(name)
            raise AssertionError(f"forbidden call: {name}")
        return _r
    monkeypatch.setattr(R, "handle", refuse("handle"))
    for name in ("read", "act", "_write_db"):
        monkeypatch.setattr(store, name, refuse(name))
    monkeypatch.setattr(RT, "served", refuse("served"))
    yield seen
    assert seen == []


# ───────────────────────────────────────────── who may ask
BODIES = {"an edit": dict(json=ADD), "not json": dict(content=b"{", headers={"Content-Type": "application/json"}), "no body": {},
          "a list": dict(json=[1]), "a form": dict(data={"act": "add"}), "too long": dict(json=dict(ADD, reason="x" * 9000))}


@pytest.mark.parametrize("who, code, detail", [(None, 401, "Not authenticated"), ("", 401, "Not authenticated"), ("  ", 401, "Not authenticated"),
                                               (OTHER, 404, "Not Found"), (CO_OWNER, 404, "Not Found"), ("x" + OWNER, 404, "Not Found"),
                                               (OWNER + ".example.com", 404, "Not Found")])
def test_NEG_nobody_but_the_owner_gets_past_the_gate_and_no_store_is_opened(client, monkeypatch, untouched, who, code, detail):
    monkeypatch.setattr(auth, "HOUSE_OWNER_EMAILS", [OWNER, CO_OWNER])
    monkeypatch.setattr(store, "WRITES_ON", True)
    assert auth.is_admin_email(CO_OWNER), "the co-owner is an admin elsewhere, and still not let in here"
    answers = [client.get(TAB, headers=head(who)), client.get(TAB, params={"symbol": "ZZAB", "status": "archived"}, headers=head(who))]
    for kw in BODIES.values():
        answers.append(client.post(EDIT, **dict(kw, headers={**kw.get("headers", {}), **head(who)})))
    assert {r.status_code for r in answers} == {code}
    assert len({r.text for r in answers}) == 1, "the same words whatever was asked"
    said = answers[0].json()
    assert set(said) == {"detail"} and (code == 401 or said["detail"] == detail)
    assert not any(w in answers[0].text.lower() for w in ("research", "pin", "owner", "group", "count"))


def test_a_404_here_is_the_404_of_a_path_that_does_not_exist(client, untouched):
    nowhere = client.get("/chart-maps/research-nothing", headers=head(OTHER))
    for r in (client.get(TAB, headers=head(OTHER)), client.post(EDIT, json=ADD, headers=head(OTHER))):
        assert (r.status_code, r.json()) == (nowhere.status_code, nowhere.json())


def test_the_gate_is_the_existing_one(client):
    from ollama_chat.api import require_primary_admin
    for route in API.router.routes:
        assert [d.call for d in route.dependant.dependencies] == [require_primary_admin], route.path


def test_the_owner_is_known_however_the_address_is_spelled(client, bind):
    bind(roster_world())
    assert read(client, who=f" {OWNER.upper()} ")["status"] == "ready"


# ───────────────────────────────────────────── the paths
def test_NEG_each_path_once_with_one_method_and_neither_is_listed(client, untouched):
    assert (RT.API_PATH, RT.EDIT_PATH) == (TAB, EDIT)
    assert sorted((r.path, sorted(r.methods)) for r in API.router.routes) == [(TAB, ["GET"]), (EDIT, ["POST"])]
    listed = client.get("/openapi.json")
    assert listed.status_code == 200 and "research" not in listed.text and client.app.openapi()["paths"] == {}
    from chart_maps import api as CM
    from analyst_targets import api as AT_API
    assert not [r for other in (CM.router, AT_API.router) for r in other.routes if getattr(r, "path", "").startswith(TAB)]
    for path, verbs in ((TAB, ("POST", "PUT", "PATCH", "DELETE")), (EDIT, ("GET", "PUT", "PATCH", "DELETE"))):
        for verb in verbs:
            assert client.request(verb, path, headers=head(OWNER)).status_code == 405, (verb, path)


# ───────────────────────────────────────────── reading
def test_the_owner_reads_the_list(client, bind):
    w = bind(roster_world())
    p = read(client)
    assert p["status"] == "ready" and p["tab"] == "research_watch" and syms(p) == ["ZZOK", "ZZWEA", "ZZETF"]
    assert p["writes"] == {"on": False, "text": "Read only for now"} and p["generated_at"]
    assert p == json.loads(json.dumps(RT.served(fud_reader=True)))
    assert w.db.write_calls() == [] and R.handle().current_log().refused == []


def test_each_parameter_reaches_the_answer(client, bind):
    bind(roster_world())
    p = read(client, group="beta", status="archived", symbol="zzok", page="1")
    assert syms(p) == ["ZZOLD"] and p["params"] == {"group": "beta", "status": "archived", "symbol": "ZZOK"}
    assert p["lookup"]["state"] == "pinned" and p["list"]["page"]["number"] == 1


@pytest.mark.parametrize("junk", ["", "0", "-1", "1e9", "<b>", "$ne", "ZZ OK", "beta|ZZOK", "\u682a" * 300])
def test_NEG_junk_is_the_default_and_never_an_error(client, bind, junk):
    bind(roster_world())
    p = read(client, group=junk, status=junk, page=junk, symbol=junk)
    assert p["status"] == "ready" and p["params"] == {"group": "c_top", "status": "active", "symbol": None} and p["list"]["page"]["number"] == 1


@pytest.mark.parametrize("coll", [store.PINS_COLL, R.PRICE_COLL])
def test_NEG_a_store_that_is_down_is_an_error_with_200_and_never_an_empty_list(client, bind, coll):
    w = bind(roster_world())
    w.db.down(coll)
    p = read(client, symbol="ZZOK")
    assert p["status"] == "error" and "does not mean that the list is empty" in p["reason"]
    assert p["list"] is None and p["lookup"] is None and set(p["counts"].values()) == {None}


def claims(w):
    w.db.add(news_fud.COLLECTION, _id="r1", run_id="r1", date="2026-12-21", written_at_epoch=5.0, claims=[
        {"id": "c1", "order": 1, "title": "Export ban", "label": "FUD", "md": "x", "exposed": [{"symbol": "ZZOK", "direction": "hit"}]}])
    return w


def test_the_news_block_is_only_there_through_the_existing_reader_check(client, bind, monkeypatch):
    w = bind(claims(roster_world()))
    asked: list = []
    real = API._news_fud_reader
    monkeypatch.setattr(API, "_news_fud_reader", lambda e: asked.append(e) or real(e))
    p = read(client)
    assert asked == [OWNER] and p["fud"]["state"] == "ok" and "Export ban" in json.dumps(p)
    n = len(w.db[news_fud.COLLECTION].read_calls)
    assert n
    monkeypatch.setattr(API, "_news_fud_reader", lambda e: False)
    p = read(client)
    assert "fud" not in keys_of(p) and "Export ban" not in json.dumps(p) and len(w.db[news_fud.COLLECTION].read_calls) == n


# ───────────────────────────────────────────── editing
def test_NEG_as_committed_every_edit_answers_off_and_touches_nothing(client, monkeypatch):
    def opened(*a, **k):
        raise AssertionError("a store was opened")
    monkeypatch.setattr(R, "handle", opened)
    monkeypatch.setattr(store, "_write_db", opened)
    assert store.WRITES_ON is False
    for body in [dict(ADD, act=a) for a in store.ACTS] + [{}, {"act": "delete"}, {"act": None}, {"x": 1}]:
        assert edit(client, body) == {"state": "off", "text": store.OFF_TEXT, "symbol": None, "group": None}


@pytest.fixture
def desk(monkeypatch):
    """One in-memory store behind the real `act`, the real `read` and the real routes, with writing switched on."""
    d = Db()
    monkeypatch.setattr(store, "WRITES_ON", True)
    monkeypatch.setattr(store, "_write_db", lambda: d)
    monkeypatch.setattr(R, "_ACC", Accessor(factory=Factory(db=d)))
    return d


def test_each_act_through_the_route_and_the_list_shows_it_at_once(client, desk):
    assert edit(client, {"act": "add_group", "label": "Sensors"}) == {
        "state": "added", "text": "The theme Sensors is added.", "symbol": None, "group": "sensors"}
    assert edit(client, ADD)["state"] == "added"
    again = edit(client, dict(ADD, reason="another"))
    assert again["state"] == "already" and "not saved" in again["text"]
    p = read(client)
    assert p["writes"]["on"] is True and syms(p) == ["ZZAB"] and p["list"]["rows"][0]["pin"]["reason"] == "a made-up reason"
    pin = {"symbol": "zzab", "group": "sensors"}
    assert edit(client, dict(pin, act="review", note="looked"))["state"] == "reviewed"
    assert edit(client, dict(pin, act="reason", reason="a better reason"))["state"] == "saved"
    row = read(client)["list"]["rows"][0]["pin"]
    assert row["reason"] == "a better reason" and row["review"]["note"] == "looked"
    assert edit(client, dict(pin, act="archive", note="done"))["state"] == "archived"
    assert edit(client, dict(pin, act="review"))["state"] == "is_archived"
    p = read(client, status="archived")
    assert syms(p) == ["ZZAB"] and p["counts"]["pins"] == 0 and p["counts"]["archived"] == 1
    assert edit(client, ADD)["state"] == "repinned" and syms(read(client)) == ["ZZAB"]
    assert set(desk.pins) == {"sensors|ZZAB"} and "@" not in json.dumps(desk.pins, default=str)
    assert {w for _, w in desk.write_calls()} == {"update_one"}


@pytest.mark.parametrize("body, state", [({}, "bad_act"), ({"act": "delete"}, "bad_act"), (dict(ADD, extra=1), "bad_act"), ({"act": ["add"]}, "bad_act"),
                                         (dict(ADD, symbol="ZZ!"), "bad_symbol"), (dict(ADD, group="nowhere"), "bad_group"),
                                         (dict(ADD, reason=" "), "bad_reason"), (dict(ADD, reason="x" * (store.REASON_MAX + 1)), "bad_reason"),
                                         ({"act": "archive", "symbol": "ZZNO", "group": "sensors"}, "absent"), ({"act": "add_group", "label": "!"}, "bad_label")])
def test_NEG_a_refused_edit_is_200_with_its_text_and_writes_nothing(client, desk, body, state):
    out = edit(client, body)
    assert out["state"] == state and out["text"] and desk.write_calls() == []


def test_NEG_a_store_that_fails_answers_error_and_never_added(client, desk):
    desk.fail_names.add(store.GROUPS_COLL)
    out = edit(client, ADD)
    assert out["state"] == "error" and out["text"] == store.ERROR_TEXT and desk.write_calls() == []


# ───────────────────────────────────────────── the shape of a request
def send(client, raw, kind="application/json"):
    return client.post(EDIT, content=raw, headers=dict(head(OWNER), **({"Content-Type": kind} if kind else {})))


@pytest.mark.parametrize("kind", [None, "", "text/plain", "application/x-www-form-urlencoded", "multipart/form-data; boundary=x", "application/jsonp",
                                  "text/plain; x=application/json"])
def test_NEG_anything_but_json_is_415(client, untouched, kind):
    r = send(client, json.dumps(ADD).encode(), kind)
    assert r.status_code == 415 and r.json() == {"detail": API.NOT_JSON_TEXT} and r.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("kind", ["application/json", "Application/JSON; charset=utf-8"])
def test_json_is_json_with_a_charset_too(client, kind):
    assert send(client, json.dumps(ADD).encode(), kind).json()["state"] == "off"


def sized(n):
    raw = json.dumps(dict(ADD, reason="")).encode()
    return raw.replace(b'"reason": ""', b'"reason": "' + b"x" * (n - len(raw)) + b'"')


def test_the_limit_is_4096_bytes_and_one_more_is_413(client):
    assert API.BODY_MAX == 4096 and len(sized(4096)) == 4096
    assert send(client, sized(4096)).json()["state"] == "off"
    r = send(client, sized(4097))
    assert r.status_code == 413 and r.json() == {"detail": API.TOO_BIG_TEXT} and r.headers["cache-control"] == "no-store"


def test_NEG_a_long_body_is_not_read_to_its_end_and_needs_no_length_header(untouched):
    sent: list = []

    class Asked:
        headers = {"content-type": "application/json"}

        async def stream(self):
            for i in range(1000):
                sent.append(i)
                yield b"x" * 1000
    r = asyncio.run(API.chart_maps_research_watch_edit(Asked(), email=OWNER))
    assert r.status_code == 413 and len(sent) == 5


def test_the_longest_texts_the_store_takes_fit_in_one_request(client, desk):
    edit(client, {"act": "add_group", "label": "Sensors"})
    wide = "\U0001f52c"                                          # four bytes a letter
    raw = json.dumps(dict(ADD, reason=wide * store.REASON_MAX), ensure_ascii=False).encode()
    assert send(client, raw).json()["state"] == "added"
    raw = json.dumps({"act": "archive", "symbol": "ZZAB", "group": "sensors", "note": wide * store.NOTE_MAX}, ensure_ascii=False).encode()
    assert send(client, raw).json()["state"] == "archived"


@pytest.mark.parametrize("raw", [b"", b"{", b"[]", b"null", b"1", b'"add"', b"\xff\xfe\xff", b"[" * 4000, b'{"act": "add"} x', b"true"])
def test_NEG_not_an_object_is_422(client, untouched, raw):
    r = send(client, raw)
    assert r.status_code == 422 and r.json() == {"detail": API.NOT_AN_OBJECT_TEXT} and r.headers["cache-control"] == "no-store"


# ───────────────────────────────────────────── how the routes are built
def test_a_patch_of_the_store_module_reaches_both_routes(client, bind, monkeypatch):
    bind(World())
    got: list = []
    monkeypatch.setattr(store, "act", lambda body, *, now, db=None: got.append((body, now.tzinfo, db)) or {
        "state": "patched", "text": "patched", "symbol": None, "group": None})
    monkeypatch.setattr(store, "read", lambda db=None: {"groups": [store.new_group("beta", "Beta", kind="theme", order=1, now=NOW, by="owner")], "pins": []})
    assert edit(client, ADD)["state"] == "patched" and got == [(ADD, API.timezone.utc, None)]
    assert [g["key"] for g in read(client)["groups"]] == ["beta"]


def test_both_answers_are_built_in_a_worker_thread_never_on_the_event_loop(monkeypatch):
    built: list = []
    monkeypatch.setattr(RT, "served", lambda **kw: built.append(threading.get_ident()) or {"status": "ready"})
    monkeypatch.setattr(store, "act", lambda body, **kw: built.append(threading.get_ident()) or {"state": "off"})

    async def stream():
        yield b"{}"
    asyncio.run(API.chart_maps_research_watch(group=None, status=None, page=None, symbol=None, email=OWNER))
    asyncio.run(API.chart_maps_research_watch_edit(SimpleNamespace(headers={"content-type": "application/json"}, stream=stream), email=OWNER))
    assert len(built) == 2 and threading.get_ident() not in built


def test_a_value_json_cannot_hold_is_null_not_a_500(client, monkeypatch):
    monkeypatch.setattr(RT, "served", lambda **kw: {"status": "ready", "x": float("nan"), "y": [float("inf")]})
    assert read(client) == {"status": "ready", "x": None, "y": [None]}


def test_NEG_no_text_of_any_answer_names_the_owner(client, bind):
    bind(claims(roster_world()))
    for q in ({}, {"group": "beta"}, {"status": "archived", "group": "beta"}, {"symbol": "ZZOK"}):
        for s in strings(read(client, **q)):
            assert "@" not in s and "import:" not in s
