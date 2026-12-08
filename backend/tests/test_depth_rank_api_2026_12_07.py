"""🧱 Order Flow tab — the api side of the rank (spec orderflow_tab §3.3 / §4 WP-B, 2026-12-07).

Ajay 2026-12-07, verbatim: "create a new tab for order flow for strategy to pick stock give me the top list of 5 based
on most monstrous order book". His calls: Q1 yes (ONE rank, 🧱 tab only, nothing alerts / gates / pushes / sizes on it),
Q2 yes (🔴 outside Gajjala, UNMEASURED).

`POST /orderflow/depth/rank` is owner-only (`require_primary_admin`), passes the request body to the service
`POST /rank` as BYTES, and passes the service's answer back as BYTES with `Cache-Control: no-store, private`. Any
failure of the service is `DA.rank_down_payload()` words with a 200, never a 5xx.

The test app = `FastAPI()` + the SAME `GZipMiddleware(minimum_size=1024)` main.py ships + `orderflow.api.router`. The
owner is patched through `ollama_chat.api.is_primary_admin`; `svc_get` / `svc_post` are a spy, so no test reaches a
depth service (the svc_post wire test uses an httpx MockTransport).

NEGATIVES: anyone else -> 404 / no header -> 401 and the service is never called; every service failure -> words;
nothing on `/events`; the route never shadows the `{symbol}` routes (`GET …/rank/book` is the symbol RANK);
a GET on the rank path is never a 200; the api never imports the rank module.
"""
from __future__ import annotations

import ast
import asyncio
import json
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.testclient import TestClient

from orderflow import api as OFAPI
from orderflow import depth as D
from orderflow import depth_api as DA

OWNER = "owner@example.com"
OTHER = "doug@example.com"
OWN = {"X-User-Email": OWNER}
OTH = {"X-User-Email": OTHER}
BACKEND = Path(__file__).resolve().parents[1]
SRC = (BACKEND / "orderflow" / "depth_api.py").read_text(encoding="utf-8")
BODY = b'{"symbols":["AAPL","bnai","CRWV"],"by":"wall_untouched"}'
DOWN_KEYS = {"state", "text", "rows", "rest", "not_ranked"}


def _strict(txt):
    def _refuse(tok):
        raise ValueError(f"non-JSON constant {tok}")
    return json.loads(txt, parse_constant=_refuse)


def _row(sym, rank, usd):
    """A §3.3 row, hand-built (the api never reads it: it only passes bytes)."""
    return {"symbol": sym, "rank": rank, "pass_id": 3, "session": "rth", "sampled_et": "14:10:05 ET", "age_s": 41,
            "dwell_s": 30, "n_s": 30, "yours": False, "book_usd": usd, "bid_usd": usd / 2, "ask_usd": usd / 2,
            "bid_sh": 1000, "ask_sh": 900, "imbalance_pct": 5.3,
            "wall": {"side": "bid", "price": 12.5, "untouched_sh": 4000, "untouched_usd": 50000.0, "peak_sh": 6000,
                     "dist_pct": -1.2},
            "wall_now": {"side": "bid", "price": 12.5, "sh": 5000, "usd": 62500.0, "held_s": 30},
            "added_bid": 10, "pulled_bid": 4, "added_ask": 3, "pulled_ask": 9, "spread_pct": 0.08, "mid": 12.65,
            "venues_seen": ["NSDQ", "IEX"], "sane": True}


def _rank_payload(n=9):
    rows = [_row(f"S{i}", i + 1, 1e6 - i) for i in range(n)]
    return {"rev": "r0:3", "rank_rev": "abcdef012345", "fake": True, "banner": "FAKE FEED", "state": "ok",
            "text": None, "as_of_et": "14:11:00 ET", "by": "wall_untouched",
            "by_options": [{"key": "wall_untouched", "label": "untouched $"}], "top_n": 5, "dwell_s": 30,
            "poll_ms": 30000, "pass_id": 4, "pass_done_et": "14:10:59 ET", "last_pass_s": 190.0,
            "slots": {"max": 3, "sampler": 2, "books_open": ["NVDA"]}, "universe_n": n, "sampled_n": n,
            "rows": rows[:5], "rest": rows[5:], "not_ranked": [{"symbol": "ZZZ", "state": "waiting", "text": "x"}],
            "notes": {"unmeasured": "UNMEASURED", "gg": "🔴", "depth": "d", "bait": "b", "venue": "v", "price": "p",
                      "nulls": "n", "honesty": D.HONESTY, "coverage": "c", "pulled": "pl"}}


RANK_BYTES = D.dumps(_rank_payload()).encode()


class Spy:
    """Stands in for svc_get / svc_post. `answer(method, path, arg)` -> (status, bytes) or raises."""

    def __init__(self, answer=None):
        self.calls = []
        self.answer = answer or self._default

    @staticmethod
    def _default(method, path, arg):
        if path == "/rank":
            return 200, RANK_BYTES
        if path == "/subscribe":
            return 200, D.dumps({"ok": True, "symbol": arg["symbol"], "evicted": None, "notice": None,
                                 "book": D.book_payload(arg["symbol"], state="ok", provider="fake", fake=True,
                                                        rev="b0:1")}).encode()
        if path.startswith("/history/"):
            return 200, b'{"symbol":"X","state":"ok","cols":[]}'
        sym = path.rsplit("/", 1)[-1]
        return 200, D.dumps(D.book_payload(sym, state="ok", provider="fake", fake=True, rev="b0:1")).encode()

    async def get(self, path, params=None):
        self.calls.append(("GET", path, params))
        return self.answer("GET", path, params)

    async def post(self, path, body):
        self.calls.append(("POST", path, body))
        return self.answer("POST", path, body)


def _app():
    app = FastAPI()
    app.add_middleware(GZipMiddleware, minimum_size=1024)        # the SAME middleware + floor main.py ships
    app.include_router(OFAPI.router)
    return app


@pytest.fixture()
def spy(monkeypatch):
    import ollama_chat.api as OA
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: (e or "").strip().lower() == OWNER)
    s = Spy()
    monkeypatch.setattr(DA, "svc_get", s.get)
    monkeypatch.setattr(DA, "svc_post", s.post)
    monkeypatch.setattr(DA, "_open_streams", 0)
    return s


@pytest.fixture()
def client(spy):
    return TestClient(_app())


def _post(c, headers, content=BODY, **kw):
    return c.post(DA.PATH_RANK, headers={**headers, "Content-Type": "application/json"}, content=content, **kw)


# ── the path and the gate ───────────────────────────────────────────────────────────────────────────────────────
def test_path_is_the_spec():
    assert DA.PATH_RANK == "/orderflow/depth/rank"
    assert "PATH_RANK" in DA.__all__ and "rank_down_payload" in DA.__all__


def test_owner_gets_200_and_the_service_answer_byte_for_byte(client, spy):
    r = _post(client, OWN)
    assert r.status_code == 200
    assert r.content == RANK_BYTES
    assert spy.calls == [("POST", "/rank", BODY)]


def test_the_request_body_reaches_the_service_byte_for_byte(client, spy):
    """Not re-encoded, not normalised (the service owns `norm_symbol`, the universe cap and the `by` fallback)."""
    odd = b'{ "symbols" : ["bnai" ,"AAPL"],  "by":"not_a_key", "extra": [1, 2.50] }'
    r = _post(client, OWN, content=odd)
    assert r.status_code == 200
    assert spy.calls == [("POST", "/rank", odd)]
    assert isinstance(spy.calls[0][2], bytes)


def test_an_empty_owner_body_is_forwarded_empty(client, spy):
    r = _post(client, OWN, content=b"")
    assert r.status_code == 200 and r.content == RANK_BYTES
    assert spy.calls == [("POST", "/rank", b"")]


def test_NEGATIVE_another_user_gets_404_and_the_service_is_never_called(client, spy):
    r = _post(client, OTH)
    assert r.status_code == 404
    assert spy.calls == []
    assert b"rows" not in r.content


def test_NEGATIVE_no_header_gets_401_and_the_service_is_never_called(client, spy):
    r = client.post(DA.PATH_RANK, content=BODY)
    assert r.status_code == 401
    assert spy.calls == []


def test_NEGATIVE_a_stranger_posting_garbage_gets_404_not_422(client, spy):
    r = _post(client, OTH, content=b"{{nope")
    assert r.status_code == 404 and spy.calls == []


def test_NEGATIVE_a_stranger_is_404_even_when_the_service_is_down(client, spy):
    spy.answer = _raise_conn
    assert _post(client, OTH).status_code == 404
    assert spy.calls == []


def test_SOURCE_the_rank_route_carries_the_owner_dependency():
    tree = ast.parse(SRC)
    fns = [f for f in tree.body if isinstance(f, ast.AsyncFunctionDef) and f.name == "rank_route"]
    assert len(fns) == 1
    f = fns[0]
    decs = [d for d in f.decorator_list if isinstance(d, ast.Call) and getattr(d.func, "attr", "") == "post"]
    assert len(decs) == 1 and [getattr(a, "id", "") for a in decs[0].args] == ["PATH_RANK"]
    deps = [d for d in f.args.defaults + f.args.kw_defaults
            if isinstance(d, ast.Call) and getattr(d.func, "id", "") == "Depends"
            and [getattr(a, "id", "") for a in d.args] == ["require_primary_admin"]]
    assert len(deps) == 1


# ── headers ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_answer_is_no_store_private_json(client, spy):
    r = _post(client, OWN)
    assert r.headers["cache-control"] == "no-store, private" == D.JSON_HEADERS["Cache-Control"]
    assert r.headers["content-type"].startswith("application/json")


def test_a_large_answer_is_still_identical_after_gzip(client, spy):
    big = D.dumps(_rank_payload(n=60)).encode()
    assert len(big) > 1024
    spy.answer = lambda *a: (200, big)
    r = _post(client, {**OWN, "Accept-Encoding": "gzip"})
    assert r.status_code == 200
    assert r.content == big


# ── the service is down / answers junk ──────────────────────────────────────────────────────────────────────────
def _raise_conn(*a):
    raise httpx.ConnectError("refused")


def _raise_timeout(*a):
    raise httpx.ReadTimeout("slow")


DOWN = {
    "raises": _raise_conn,
    "times_out": _raise_timeout,
    "http_500": lambda *a: (500, b'{"detail":"boom"}'),
    "http_503": lambda *a: (503, b'{"detail":"busy"}'),
    "http_404_old_service_build": lambda *a: (404, b'{"detail":"Not Found"}'),
    "http_405": lambda *a: (405, b'{"detail":"Method Not Allowed"}'),
    "invalid_json": lambda *a: (200, b"<html>nginx</html>"),
    "nan_token": lambda *a: (200, b'{"state":"ok","rows":[{"symbol":"A","book_usd":NaN}]}'),
    "inf_token": lambda *a: (200, b'{"state":"ok","rows":[{"symbol":"A","book_usd":Infinity}]}'),
    "empty_200": lambda *a: (200, b""),
    "json_list": lambda *a: (200, b"[1,2,3]"),
    "junk_400": lambda *a: (400, b"<html>bad</html>"),
}


@pytest.mark.parametrize("mode", list(DOWN))
def test_NEGATIVE_service_down_is_words_never_a_5xx(client, spy, mode):
    spy.answer = DOWN[mode]
    r = _post(client, OWN)
    assert r.status_code == 200
    body = _strict(r.text)
    assert body == DA.rank_down_payload()
    assert set(body) == DOWN_KEYS
    assert body["state"] == "service_down" == D.STATE_SERVICE_DOWN
    assert body["text"] == D.state_words(D.STATE_SERVICE_DOWN) == D.WORDS["service_down"]
    assert body["rows"] == [] and body["rest"] == [] and body["not_ranked"] == []
    assert r.headers["cache-control"] == "no-store, private"
    assert spy.calls == [("POST", "/rank", BODY)]


def test_rank_down_payload_is_the_spec_shape_and_a_fresh_dict_each_time():
    a, b = DA.rank_down_payload(), DA.rank_down_payload()
    assert a == {"state": "service_down", "text": D.WORDS["service_down"], "rows": [], "rest": [], "not_ranked": []}
    a["rows"].append("x")
    assert b["rows"] == [] and DA.rank_down_payload()["rows"] == []


@pytest.mark.parametrize("status", [400, 422])
def test_the_services_own_words_about_a_bad_body_keep_their_status(client, spy, status):
    """e.g. a universe over MAX_SYMBOLS_HARD (WP-A answers 400): the owner sees the service's words, not 'down'."""
    raw = b'{"detail":"too many symbols (max 60)"}'
    spy.answer = lambda *a: (status, raw)
    r = _post(client, OWN)
    assert r.status_code == status
    assert r.content == raw
    assert r.headers["cache-control"] == "no-store, private"


@pytest.mark.parametrize("status", [401, 403, 404, 409, 429, 500, 502])
def test_NEGATIVE_other_statuses_never_pass_through(client, spy, status):
    spy.answer = lambda *a: (status, b'{"detail":"x"}')
    r = _post(client, OWN)
    assert r.status_code == 200
    assert _strict(r.text) == DA.rank_down_payload()


def test_NEGATIVE_a_200_with_nan_is_never_served_as_bytes(client, spy):
    raw = b'{"state":"ok","rows":[],"mid":NaN}'
    spy.answer = lambda *a: (200, raw)
    r = _post(client, OWN)
    assert r.content != raw
    assert b"NaN" not in r.content


# ── nothing on /events ──────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_nothing_is_published_on_events(client, spy, monkeypatch):
    from events import bus
    seen = []
    for name in ("publish", "publish_throttled", "_enqueue"):
        if hasattr(bus, name):
            monkeypatch.setattr(bus, name, lambda *a, _n=name, **k: seen.append(_n))
    async def _sub():
        return bus.subscribe()

    loop = asyncio.new_event_loop()
    try:
        q = loop.run_until_complete(_sub())
    finally:
        loop.close()
    try:
        assert _post(client, OWN).status_code == 200
        spy.answer = _raise_conn
        assert _post(client, OWN).status_code == 200
    finally:
        bus.unsubscribe(q)
    assert seen == []
    assert q.empty()


def test_SOURCE_the_api_names_no_bus_and_never_the_rank_module():
    """G7: the api may import only stdlib, fastapi, httpx, the owner gate, SSE_HEADERS and `.depth` — the rank is
    computed in the service and this module never imports it."""
    tree = ast.parse(SRC)
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            mods.add(("." * n.level) + (n.module or ""))
            mods |= {a.name for a in n.names}
    assert "depth_rank" not in mods and ".depth_rank" not in mods
    assert "depth_rank" not in SRC
    assert "events.bus" not in SRC and "publish(" not in SRC


def test_SOURCE_no_bounce_word():
    assert "bounce" not in SRC.lower()


# ── routing: the rank never shadows a symbol route ──────────────────────────────────────────────────────────────
def test_NEGATIVE_get_rank_book_still_hits_the_symbol_route(client, spy):
    r = client.get("/orderflow/depth/rank/book", headers=OWN)
    assert r.status_code == 200
    assert spy.calls == [("GET", "/book/RANK", None)]
    assert _strict(r.text)["symbol"] == "RANK"


def test_NEGATIVE_rank_history_and_subscribe_still_hit_the_symbol_routes(client, spy):
    assert client.get("/orderflow/depth/rank/history", headers=OWN).status_code == 200
    assert client.post("/orderflow/depth/rank/subscribe", headers=OWN, json={}).status_code == 200
    assert spy.calls == [("GET", "/history/RANK", None), ("POST", "/subscribe", {"symbol": "RANK", "ref_price": None})]


def test_NEGATIVE_a_get_on_the_rank_path_is_never_a_200_and_never_calls_the_service(client, spy):
    r = client.get(DA.PATH_RANK, headers=OWN)
    assert r.status_code in (404, 405)
    assert spy.calls == []


def test_NEGATIVE_status_and_the_symbol_routes_are_unchanged_by_the_rank(client, spy):
    assert client.get(DA.PATH_STATUS, headers=OWN).status_code == 200
    assert client.get("/orderflow/depth/AAPL/book", headers=OWN).status_code == 200
    assert [c[:2] for c in spy.calls] == [("GET", "/status"), ("GET", "/book/AAPL")]
    assert not any(c[1] == "/rank" for c in spy.calls)


def test_the_rank_route_is_registered_once_as_a_post():
    hits = [r for r in OFAPI.router.routes if getattr(r, "path", None) == DA.PATH_RANK]
    assert len(hits) == 1
    assert hits[0].methods == {"POST"}


# ── the wire: svc_post sends bytes as bytes, a dict as JSON ─────────────────────────────────────────────────────
def test_svc_post_sends_bytes_unchanged_and_a_dict_as_json(monkeypatch):
    seen = []

    def handler(request: httpx.Request):
        seen.append((request.url.path, request.content, request.headers.get("content-type")))
        return httpx.Response(200, content=b'{"ok":true}')

    monkeypatch.setattr(DA, "_client", httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(DA, "service_url", lambda: "http://depth.test")

    async def go():
        a = await DA.svc_post("/rank", BODY)
        b = await DA.svc_post("/subscribe", {"symbol": "AAPL", "ref_price": None})
        await DA._client.aclose()
        return a, b

    a, b = asyncio.run(go())
    assert a == (200, b'{"ok":true}') and b == (200, b'{"ok":true}')
    assert seen[0] == ("/rank", BODY, "application/json")
    assert seen[1][0] == "/subscribe" and json.loads(seen[1][1]) == {"symbol": "AAPL", "ref_price": None}
    assert seen[1][2] == "application/json"
