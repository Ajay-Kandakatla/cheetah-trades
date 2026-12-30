"""Daily Gainers, the two routes (WP-B, 2026-12-29): the owner first, the switch second, never a 500, never a write."""
from __future__ import annotations

import asyncio
import json
import re
import socket
from datetime import datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from auth import maybe_current_user
from catalysts.medical import reaction as RX
from daily_gainers import api as API
from daily_gainers import chart as CH
from daily_gainers import constants as C
from daily_gainers import serve as SV
from daily_gainers import store as T

FIX = json.loads((Path(__file__).parent / "fixtures" / "daily_gainers_2026_12_29.json").read_text(encoding="utf-8"))
OWNER = "owner@example.com"
LIST, CHART = "/chart-maps/daily-gainers", "/chart-maps/daily-gainers/chart/AAAA"
ROUTES = (LIST, CHART)
NOW = datetime(2026, 12, 30, 10, 0, tzinfo=RX.ET)


@pytest.fixture(autouse=True)
def reads(monkeypatch):
    """Every read is recorded; the store and the chart answer from here."""
    import ollama_chat.api as OA
    connect = socket.socket.connect

    def refuse(self, addr, *a):
        if isinstance(addr, tuple) and addr[0] in ("127.0.0.1", "::1"):     # the test client's own loop
            return connect(self, addr, *a)
        raise AssertionError("a socket was opened")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: e == OWNER)
    monkeypatch.setattr(API, "_now", lambda: NOW)
    got = []
    doc = {k: v for k, v in FIX["doc"].items() if k != "tiles"}
    monkeypatch.setattr(T, "default_db", lambda: got.append("db") or object())
    monkeypatch.setattr(T, "newest", lambda db, day: got.append("newest") or (True, json.loads(json.dumps(doc))))
    monkeypatch.setattr(CH, "chart", lambda sym, now, **k: got.append(("chart", sym, now)) or
                        ({"state": "ok", "symbol": sym} if sym == "AAAA" else CH.closed("bad_symbol", None)))
    return got


def client(email):
    app = FastAPI()
    app.include_router(API.router)
    app.dependency_overrides[maybe_current_user] = lambda: email
    return TestClient(app, raise_server_exceptions=False)


def test_the_owner_gets_the_frozen_list(reads):
    r = client(OWNER).get(LIST)
    assert r.status_code == 200 and r.json() == FIX["list"] and r.headers["cache-control"] == "no-store"
    assert reads == ["db", "newest"]


def test_the_owner_gets_the_chart(reads):
    r = client(OWNER).get(CHART)
    assert r.status_code == 200 and r.json() == {"state": "ok", "symbol": "AAAA"} and reads == [("chart", "AAAA", NOW)]
    assert r.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("url", ROUTES)
@pytest.mark.parametrize("on", [True, False])
@pytest.mark.parametrize("email", [None, "", "  ", "stranger@example.com"])
def test_NEGATIVE_anyone_else_gets_owner_only_and_nothing_is_read(reads, monkeypatch, url, on, email):
    monkeypatch.setattr(C, "SERVE_ON", on)
    r = client(email).get(url)
    assert r.status_code == 200 and r.json()["state"] == "owner_only" and reads == [] and "@" not in r.text
    assert r.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("header", ["", "   ", "stranger@example.com"])
@pytest.mark.parametrize("url", ROUTES)
def test_NEGATIVE_the_real_dependency_with_a_blank_or_strange_header(reads, header, url):
    app = FastAPI()
    app.include_router(API.router)
    r = TestClient(app).get(url, headers={"X-User-Email": header})
    assert r.json()["state"] == "owner_only" and reads == []


def test_NEGATIVE_a_direct_call_is_a_stranger(reads):
    for coro in (API.daily_gainers(), API.daily_gainers_chart("AAAA")):
        assert json.loads(asyncio.run(coro).body)["state"] == "owner_only"
    assert reads == []


def test_NEGATIVE_a_raising_owner_check_is_a_stranger(reads, monkeypatch):
    import ollama_chat.api as OA

    def boom(email):
        raise RuntimeError("x")
    monkeypatch.setattr(OA, "is_primary_admin", boom)
    assert client(OWNER).get(LIST).json()["state"] == "owner_only" and reads == []


@pytest.mark.parametrize("url", ROUTES)
@pytest.mark.parametrize("value", [False, None, 0, "yes", 1])
def test_NEGATIVE_off_reads_nothing(reads, monkeypatch, url, value):
    monkeypatch.setattr(C, "SERVE_ON", value)
    r = client(OWNER).get(url)
    assert r.status_code == 200 and r.json()["state"] == "off" and reads == []


def test_closed_answers_keep_their_shape():
    assert set(client(None).get(LIST).json()) == set(FIX["list"])
    assert client(None).get(CHART).json() == {"state": "owner_only", "symbol": None, "text": "Owner only."}


def test_NEGATIVE_a_bad_symbol_is_a_404_for_the_owner_only(reads):
    r = client(OWNER).get("/chart-maps/daily-gainers/chart/1!")
    assert r.status_code == 404 and r.json()["state"] == "bad_symbol" and r.headers["cache-control"] == "no-store"
    r = client(None).get("/chart-maps/daily-gainers/chart/1!")
    assert r.status_code == 200 and r.json()["state"] == "owner_only"


def test_NEGATIVE_a_read_fault_is_a_200_error(monkeypatch):
    monkeypatch.setattr(T, "newest", lambda db, day: (False, None))
    r = client(OWNER).get(LIST)
    assert r.status_code == 200 and r.json()["state"] == "error" and r.json()["status_text"] == "The list could not be read."


def test_NEGATIVE_an_unexpected_fault_is_never_a_500(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("secret detail")
    monkeypatch.setattr(SV, "payload", boom)
    monkeypatch.setattr(CH, "chart", boom)
    for url in ROUTES:
        r = client(OWNER).get(url)
        assert r.status_code == 200 and r.json()["state"] == "error" and "secret" not in r.text


def test_NEGATIVE_a_nan_is_served_as_null(monkeypatch):
    monkeypatch.setattr(CH, "chart", lambda sym, now, **k: {"state": "ok", "x": [float("nan"), float("inf"), 1.5]})
    assert client(OWNER).get(CHART).json()["x"] == [None, None, 1.5]


def test_only_two_get_routes():
    assert {(r.path, tuple(sorted(r.methods))) for r in API.router.routes} == {(C.API_PATH, ("GET",)), (C.CHART_PATH, ("GET",))}
    c = client(OWNER)
    for verb in ("post", "put", "delete", "patch"):
        for url in ROUTES:
            assert getattr(c, verb)(url).status_code == 405


def test_main_mounts_it_once_right_after_replays():
    src = (Path(API.__file__).parents[1] / "main.py").read_text(encoding="utf-8")
    assert src.count("include_router(daily_gainers_router)") == 1 and src.count("daily_gainers") == 3
    assert re.search(r"app\.include_router\(replays_router\)\nfrom daily_gainers\.api import router as daily_gainers_router "
                     r"[^\n]*\napp\.include_router\(daily_gainers_router\)\n", src)


def test_NEGATIVE_no_address_and_no_write_in_the_route_module():
    src = Path(API.__file__).read_text(encoding="utf-8")
    assert not re.search(r"[\w.]+@[\w.]+\.\w+", src)
    assert not re.search(r"\b(insert|update|replace|delete)_(one|many)\b|router\.(post|put|delete|patch)", src)
