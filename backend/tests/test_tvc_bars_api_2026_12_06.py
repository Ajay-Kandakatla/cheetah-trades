"""⇄ GET /chart-maps/tvc/bars/{symbol} — the TV-style chart's bars, owner only (spec tvchart §3.3, 2026-12-06).

NEGATIVES: another signed-in email, no email, a blank header and a direct call with the Depends OBJECT get exactly
`owner_only_payload()` and nothing is read; READERS "signed_in" opens it to signed-in readers only; any other READERS
value fails closed; a raising body answers 200 `error`, never a 500; no write method on the path.
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from chart_maps import api as API
from chart_maps import tvc_bars as T

OWNER = "owner@example.com"
OTHER = "doug@example.com"
PATH = T.API_PATH.replace("{symbol}", "ABTS")


class Rec:
    def __init__(self, out=None, exc=None):
        self.calls = []
        self.out = out if out is not None else json.dumps({"state": "ok", "symbol": "ABTS"}).encode()
        self.exc = exc

    def __call__(self, symbol, tf, before, now, **kw):
        self.calls.append({"symbol": symbol, "tf": tf, "before": before, "now": now})
        if self.exc is not None:
            raise self.exc
        return self.out


@pytest.fixture()
def owner(monkeypatch):
    import ollama_chat.api as OA
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: (e or "").strip().lower() == OWNER)


@pytest.fixture()
def client(owner):
    app = FastAPI()
    app.include_router(API.router)
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def _clean():
    T.reset()
    yield
    T.reset()


def test_the_path_is_registered_get_only():
    methods = [m for r in API.router.routes if getattr(r, "path", None) == T.API_PATH for m in r.methods]
    assert methods == ["GET"]
    assert T.API_PATH == "/chart-maps/tvc/bars/{symbol}"


def test_owner_gets_the_body_with_no_store(client, monkeypatch):
    rec = Rec()
    monkeypatch.setattr(T, "body", rec)
    r = client.get(PATH + "?tf=1h&before=1796400000", headers={"X-User-Email": OWNER})
    assert r.status_code == 200 and r.json() == {"state": "ok", "symbol": "ABTS"}
    assert r.headers["cache-control"] == "no-store" and r.headers["content-type"].startswith("application/json")
    c = rec.calls[0]
    assert (c["symbol"], c["tf"], c["before"]) == ("ABTS", "1h", "1796400000")
    assert isinstance(c["now"], datetime) and c["now"].tzinfo is not None and str(c["now"].tzinfo) == "America/New_York"
    assert OWNER not in r.text


def test_owner_end_to_end_ok_through_the_real_body(client, monkeypatch):
    from tests.test_tvc_bars_2026_12_06 import Fetch, none_splits
    real = T.body

    def body(symbol, tf, before, now):
        return real(symbol, tf, before, now, fetch_fn=Fetch(now), splits_fn=none_splits)
    monkeypatch.setattr(T, "body", body)
    r = client.get(PATH, headers={"X-User-Email": OWNER})
    j = r.json()
    assert r.status_code == 200 and j["state"] in ("ok", "empty") and j["tf"] == "5m"


def test_NEGATIVE_junk_before_is_a_string_never_a_422(client, monkeypatch):
    rec = Rec()
    monkeypatch.setattr(T, "body", rec)
    r = client.get(PATH + "?before=abc&tf=3m", headers={"X-User-Email": OWNER})
    assert r.status_code == 200 and rec.calls[0]["before"] == "abc" and rec.calls[0]["tf"] == "3m"


@pytest.mark.parametrize("headers", [{"X-User-Email": OTHER}, {}, {"X-User-Email": "  "}])
def test_NEGATIVE_anyone_else_gets_owner_only_and_nothing_is_read(client, monkeypatch, headers):
    rec = Rec()
    monkeypatch.setattr(T, "body", rec)
    r = client.get(PATH, headers=headers)
    assert r.status_code == 200 and r.json() == T.owner_only_payload() == {"state": "owner_only",
                                                                            "text": T.OWNER_ONLY_TEXT}
    assert r.headers["cache-control"] == "no-store"
    assert rec.calls == []


def test_NEGATIVE_a_direct_call_with_the_depends_object_is_owner_only_without_raising(owner, monkeypatch):
    rec = Rec()
    monkeypatch.setattr(T, "body", rec)
    out = asyncio.run(API.chart_maps_tvc_bars("ABTS"))
    assert json.loads(out.body) == T.owner_only_payload() and rec.calls == []


def test_readers_signed_in_opens_it_to_signed_in_readers_only(client, monkeypatch):
    rec = Rec()
    monkeypatch.setattr(T, "body", rec)
    monkeypatch.setattr(T, "READERS", T.READERS_SIGNED_IN)
    assert client.get(PATH, headers={"X-User-Email": OTHER}).json() == {"state": "ok", "symbol": "ABTS"}
    assert client.get(PATH).json() == T.owner_only_payload()
    out = asyncio.run(API.chart_maps_tvc_bars("ABTS"))
    assert json.loads(out.body) == T.owner_only_payload()
    assert len(rec.calls) == 1


def test_NEGATIVE_junk_readers_fails_closed(client, monkeypatch):
    rec = Rec()
    monkeypatch.setattr(T, "body", rec)
    monkeypatch.setattr(T, "READERS", "junk")
    assert client.get(PATH, headers={"X-User-Email": OTHER}).json() == T.owner_only_payload()
    assert client.get(PATH, headers={"X-User-Email": OWNER}).json()["state"] == "ok"
    assert len(rec.calls) == 1


def test_NEGATIVE_a_raising_body_is_200_error_never_a_500(client, monkeypatch):
    monkeypatch.setattr(T, "body", Rec(exc=RuntimeError("boom")))
    r = client.get(PATH, headers={"X-User-Email": OWNER})
    assert r.status_code == 200
    assert r.json() == {"state": "error", "symbol": "ABTS", "tf": "5m", "text": T.FAULT_TEXT.format(sym="ABTS")}
    assert r.headers["cache-control"] == "no-store"


def test_NEGATIVE_a_raising_build_inside_the_real_body_is_200_error(client, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("boom")
    monkeypatch.setattr(T, "build", boom)
    r = client.get(PATH, headers={"X-User-Email": OWNER})
    assert r.status_code == 200 and r.json()["state"] == "error"


@pytest.mark.parametrize("method", ["post", "put", "delete"])
def test_NEGATIVE_no_write_route(client, method):
    r = getattr(client, method)(PATH, headers={"X-User-Email": OWNER})
    assert r.status_code == 405
