"""Common Watch routes: owner first, switch second, never a 500 (decisions D8 and D9, contract 2, 2026-12-26)."""
from __future__ import annotations

import asyncio
import gzip
import inspect
import json
import re
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from auth import maybe_current_user
from chart_maps.gajjala_watch import api as WA
from chart_maps.gajjala_watch import payload as PL
from common_watch import api as API
from common_watch import build as B
from common_watch import constants as CC

OWNER, CO_OWNER = "owner@example.com", "co@example.com"
ROUTES = ("/chart-maps/common-watch", "/chart-maps/common-watch/chart/bnf/AAAA?setup=dip")


@pytest.fixture
def calls(monkeypatch):
    import ollama_chat.api as OA
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: e == OWNER)
    got = []
    monkeypatch.setattr(B, "snapshot", lambda now=None, **k: got.append("snapshot") or {"state": "on", "blocks": []})
    monkeypatch.setattr(B, "chart", lambda source, symbol, setup, now, **k:
                        got.append((source, symbol, setup)) or {"state": "ok", "symbol": symbol})
    return got


def client(email):
    app = FastAPI()
    app.include_router(API.router)
    app.dependency_overrides[maybe_current_user] = lambda: email
    return TestClient(app)


def test_the_switch_ships_off():
    src = Path(CC.__file__).read_text(encoding="utf-8")
    assert CC.COMMON_WATCH_ON is False and len(re.findall(r"^COMMON_WATCH_ON = False\b", src, re.M)) == 1


def test_one_gate():
    assert "_is_owner" not in vars(API) and "WA._is_owner(email)" in inspect.getsource(API._closed)
    assert API.WA is WA


@pytest.mark.parametrize("url", ROUTES)
@pytest.mark.parametrize("on", [True, False])
@pytest.mark.parametrize("email", [None, "", "  ", "stranger@example.com", CO_OWNER])
def test_NEGATIVE_anyone_else_gets_exactly_owner_only_and_nothing_is_read(calls, monkeypatch, url, on, email):
    monkeypatch.setattr(CC, "COMMON_WATCH_ON", on)
    r = client(email).get(url)
    assert r.status_code == 200 and r.json() == PL.owner_only_payload() and calls == []
    assert "@" not in r.text and r.headers["cache-control"] == "no-store"


def test_NEGATIVE_a_direct_call_with_the_depends_object_is_a_stranger(calls, monkeypatch):
    monkeypatch.setattr(CC, "COMMON_WATCH_ON", True)
    for coro in (API.common_watch(), API.common_watch_chart("bnf", "AAAA")):
        assert json.loads(asyncio.run(coro).body) == PL.owner_only_payload()
    assert calls == []


@pytest.mark.parametrize("url", ROUTES)
@pytest.mark.parametrize("value", [False, None, 0, "", "yes", 1])
def test_NEGATIVE_off_answers_off_and_reads_nothing(calls, monkeypatch, url, value):
    monkeypatch.setattr(CC, "COMMON_WATCH_ON", value)
    monkeypatch.setattr(B, "_default_adapters", lambda: pytest.fail("an adapter was asked for"))
    r = client(OWNER).get(url)
    assert r.status_code == 200 and r.json() == {"state": "off"} and calls == []


def test_the_switch_is_read_per_call(calls, monkeypatch):
    c = client(OWNER)
    assert c.get(ROUTES[0]).json() == {"state": "off"}
    monkeypatch.setattr(CC, "COMMON_WATCH_ON", True)
    assert c.get(ROUTES[0]).json() == {"state": "on", "blocks": []}
    monkeypatch.setattr(CC, "COMMON_WATCH_ON", False)
    assert c.get(ROUTES[0]).json() == {"state": "off"} and calls == ["snapshot"]


def test_gzip_plain_and_no_store(calls, monkeypatch):
    monkeypatch.setattr(CC, "COMMON_WATCH_ON", True)
    r = client(OWNER).get(ROUTES[0], headers={"accept-encoding": "gzip"})
    assert r.headers["content-encoding"] == "gzip" and r.headers["vary"] == "Accept-Encoding"
    p = client(OWNER).get(ROUTES[0], headers={"accept-encoding": "identity"})
    assert "content-encoding" not in p.headers and p.json() == r.json()
    assert p.headers["cache-control"] == r.headers["cache-control"] == "no-store"
    body, gz = API._body(lambda: {"a": 1})
    assert gzip.decompress(gz) == body


@pytest.mark.parametrize("make", [lambda **k: 1 / 0, lambda **k: {"x": object()}, lambda **k: {"x": float("nan")}])
def test_NEGATIVE_a_fault_is_an_answer_not_a_500(calls, monkeypatch, make):
    monkeypatch.setattr(CC, "COMMON_WATCH_ON", True)
    monkeypatch.setattr(B, "snapshot", lambda now=None, **k: make())
    r = client(OWNER).get(ROUTES[0])
    assert r.status_code == 200 and r.json()["state"] == "error" and r.json()["reason"] in (
        "ZeroDivisionError", "TypeError", "ValueError")


def test_chart_passes_the_symbol_and_the_setup(calls, monkeypatch):
    monkeypatch.setattr(CC, "COMMON_WATCH_ON", True)
    c = client(OWNER)
    assert c.get("/chart-maps/common-watch/chart/bnf/aaaa?setup=dip").json() == {"state": "ok", "symbol": "AAAA"}
    c.get("/chart-maps/common-watch/chart/patterns/BRK.B")
    assert calls == [("bnf", "AAAA", "dip"), ("patterns", "BRK.B", None)]


@pytest.mark.parametrize("sym", ["1ABC", "AB$", "A B", "TOOLONGSYMBOLNAME", "%3Cx%3E"])
def test_NEGATIVE_a_bad_symbol_is_404(calls, monkeypatch, sym):
    monkeypatch.setattr(CC, "COMMON_WATCH_ON", True)
    r = client(OWNER).get(f"/chart-maps/common-watch/chart/bnf/{sym}")
    assert r.status_code == 404 and set(r.json()) == {"detail"} and calls == []


@pytest.mark.parametrize("url", ROUTES)
@pytest.mark.parametrize("method", ["post", "put", "delete", "patch"])
def test_NEGATIVE_get_only(calls, url, method):
    assert getattr(client(OWNER), method)(url).status_code == 405 and calls == []


def test_the_page_answer_is_built_off_the_event_loop(calls, monkeypatch):
    import threading
    monkeypatch.setattr(CC, "COMMON_WATCH_ON", True)
    seen = []
    monkeypatch.setattr(API, "_snapshot", lambda: seen.append(threading.current_thread()) or {"state": "on"})

    async def go():
        me = threading.current_thread()
        await API.common_watch(request=None, email=OWNER)
        return me
    me = asyncio.run(go())
    assert seen and seen[0] is not me
