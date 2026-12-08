"""📖 Order book — the api side (spec l2book §3.8, be-api, 2026-11-29).

Ajay 2026-11-29, verbatim: "Let's do IBKR with API please".

🔴 OUTSIDE Gajjala's playbook — Ajay chose it anyway. DISPLAY ONLY, UNMEASURED, READ-ONLY.

The test app = `FastAPI()` + the SAME `GZipMiddleware(minimum_size=1024)` main.py ships + `orderflow.api.router`; the
owner is patched through `ollama_chat.api.is_primary_admin` (F10); `svc_get` / `svc_post` are replaced by a spy, so
no test reaches a depth service. Clocks and sleeps are injected; nothing sleeps on the wall clock except the one
real-socket test (port 8573), which is the only harness that can see gzip on a live stream.

NEGATIVES: anyone else -> 404 and the service is never called; no header -> 401; bad symbols -> 404; every failure of
the service -> words, never a 5xx; the revision-1 204 rule swallows the no-subscription frame (C1 bite-proof); no
`: ping` comment (C3); the stream cap -> 429.
"""
from __future__ import annotations

import ast
import asyncio
import json
import math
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
NO_SUB = "no depth subscription on the IBKR account"          # his sentence, byte for byte
HB = b"event: hb\ndata: {}\n\n"


def _strict(txt):
    def _refuse(tok):
        raise ValueError(f"non-JSON constant {tok}")
    return json.loads(txt, parse_constant=_refuse)


def _book(symbol="AAPL", state="ok", rev="b0:1", **kw):
    return D.book_payload(symbol, state=state, provider="fake", fake=True, rev=rev, **kw)


def _status(core_rev=None, problem=None):
    st = D.status_payload(provider="fake", fake=True, conn="up", state="ok", max_symbols=3, num_rows=20,
                          row_rule=D.ROW_RULE_DEFAULT, symbols=[], evicted=[], sanity={}, tasks={}, load={}, info={},
                          problem=problem, uptime_s=1.0)
    st["core_rev"] = D.CORE_REV if core_rev is None else core_rev
    return st


class Spy:
    """Stands in for svc_get / svc_post. `answer(method, path, params_or_body)` -> (status, bytes) or raises."""

    def __init__(self, answer=None):
        self.calls = []
        self.answer = answer or self._default

    @staticmethod
    def _default(method, path, arg):
        if path == "/status":
            return 200, D.dumps(_status()).encode()
        if path == "/subscribe":
            return 200, D.dumps({"ok": True, "symbol": arg["symbol"], "evicted": None, "notice": None,
                                 "book": _book(arg["symbol"])}).encode()
        if path.startswith("/history/"):
            return 200, b'{"symbol":"AAPL","state":"ok","cols":[]}'
        return 200, D.dumps(_book(path.rsplit("/", 1)[-1])).encode()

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


@pytest.fixture()
def finite_stream(monkeypatch):
    """TestClient buffers an endless stream (test_sse_not_gzipped…:84-89): for HTTP-layer checks the stream body is
    swapped for a finite one. `book_events` itself is tested directly below, and over a real socket."""
    async def one(sym, *, fetch, is_disconnected, **kw):
        yield DA.CONNECTED_FRAME
        p = await fetch(sym, None)
        yield b"event: book\ndata: " + D.dumps(p).encode() + b"\n\n"
    monkeypatch.setattr(DA, "book_events", one)


def _path(tpl, sym="AAPL"):
    return tpl.format(symbol=sym)


ROUTES = [("GET", DA.PATH_STATUS), ("POST", DA.PATH_SUBSCRIBE), ("GET", DA.PATH_BOOK), ("GET", DA.PATH_HISTORY),
          ("GET", DA.PATH_STREAM)]


def _hit(c, method, tpl, headers, sym="AAPL", **kw):
    return c.request(method, _path(tpl, sym), headers=headers, **kw)


# ── the gate ────────────────────────────────────────────────────────────────────────────────────────────────
def test_paths_are_the_spec():
    assert DA.PATH_STATUS == "/orderflow/depth/status"
    assert DA.PATH_SUBSCRIBE == "/orderflow/depth/{symbol}/subscribe"
    assert DA.PATH_BOOK == "/orderflow/depth/{symbol}/book"
    assert DA.PATH_HISTORY == "/orderflow/depth/{symbol}/history"
    assert DA.PATH_STREAM == "/orderflow/depth/{symbol}/stream"


@pytest.mark.parametrize("method,tpl", ROUTES)
def test_owner_gets_200(client, spy, finite_stream, method, tpl):
    r = _hit(client, method, tpl, OWN)
    assert r.status_code == 200
    assert spy.calls, "the owner's request reached the service"


@pytest.mark.parametrize("method,tpl", ROUTES)
def test_NEGATIVE_another_user_gets_404_and_the_service_is_never_called(client, spy, finite_stream, method, tpl):
    r = _hit(client, method, tpl, OTH)
    assert r.status_code == 404
    assert spy.calls == []


@pytest.mark.parametrize("method,tpl", ROUTES)
def test_NEGATIVE_no_header_gets_401_and_the_service_is_never_called(client, spy, finite_stream, method, tpl):
    r = _hit(client, method, tpl, {})
    assert r.status_code == 401
    assert spy.calls == []


def test_NEGATIVE_a_stranger_posting_garbage_gets_404_not_422(client, spy):
    r = client.post(_path(DA.PATH_SUBSCRIBE), headers={**OTH, "Content-Type": "application/json"}, content=b"{{nope")
    assert r.status_code == 404 and spy.calls == []


def test_NEGATIVE_a_stranger_with_a_junk_step_gets_404_the_owner_200(client, spy):
    assert client.get(_path(DA.PATH_HISTORY) + "?step=abc", headers=OTH).status_code == 404
    assert spy.calls == []
    r = client.get(_path(DA.PATH_HISTORY) + "?step=abc", headers=OWN)
    assert r.status_code == 200
    assert spy.calls == [("GET", "/history/AAPL", None)]           # junk step never reaches the service


def test_the_owner_garbage_body_on_subscribe_is_ref_price_none(client, spy):
    r = client.post(_path(DA.PATH_SUBSCRIBE), headers={**OWN, "Content-Type": "application/json"}, content=b"{{nope")
    assert r.status_code == 200
    assert spy.calls == [("POST", "/subscribe", {"symbol": "AAPL", "ref_price": None})]


def test_subscribe_forwards_ref_price(client, spy):
    r = client.post(_path(DA.PATH_SUBSCRIBE), headers=OWN, json={"ref_price": 12.5})
    assert r.status_code == 200 and _strict(r.text)["ok"] is True
    assert spy.calls == [("POST", "/subscribe", {"symbol": "AAPL", "ref_price": 12.5})]


@pytest.mark.parametrize("body", [b'{"ref_price": "12"}', b'{"ref_price": NaN}', b'[1,2]', b'{"ref_price": true}'])
def test_NEGATIVE_junk_ref_price_is_none(client, spy, body):
    r = client.post(_path(DA.PATH_SUBSCRIBE), headers={**OWN, "Content-Type": "application/json"}, content=body)
    assert r.status_code == 200
    assert spy.calls[-1][2]["ref_price"] is None


# ── symbols ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_symbol_is_normalised(client, spy):
    r = client.get(_path(DA.PATH_BOOK, "aapl"), headers=OWN)
    assert r.status_code == 200
    assert spy.calls == [("GET", "/book/AAPL", None)]


@pytest.mark.parametrize("bad", ["A$", "ABCDEFGHIJK", "..%2Fx"])
@pytest.mark.parametrize("method,tpl", [r for r in ROUTES if r[1] != DA.PATH_STATUS])
def test_NEGATIVE_bad_symbols_are_404_for_the_owner(client, spy, finite_stream, bad, method, tpl):
    r = _hit(client, method, tpl, OWN, sym=bad)
    assert r.status_code == 404
    assert spy.calls == []


# ── the service is down ─────────────────────────────────────────────────────────────────────────────────────
def _raise_conn(*a):
    raise httpx.ConnectError("refused")


def _raise_timeout(*a):
    raise httpx.ReadTimeout("slow")


DOWN = {
    "raises": _raise_conn,
    "times_out": _raise_timeout,
    "http_500": lambda *a: (500, b'{"detail":"boom"}'),
    "invalid_json": lambda *a: (200, b"<html>nginx</html>"),
    "nan_token": lambda *a: (200, b'{"symbol":"AAPL","state":"ok","spread":NaN,"rev":"x","cols":[NaN]}'),
    "inf_token": lambda *a: (200, b'{"symbol":"AAPL","state":"ok","spread":-Infinity,"rev":"x","cols":[1]}'),
    "empty_200": lambda *a: (200, b""),
    "json_list": lambda *a: (200, b"[1,2,3]"),
}


@pytest.mark.parametrize("mode", list(DOWN))
@pytest.mark.parametrize("method,tpl", [r for r in ROUTES if r[1] != DA.PATH_STREAM])
def test_NEGATIVE_service_down_is_words_never_a_5xx(client, spy, mode, method, tpl):
    spy.answer = DOWN[mode]
    r = _hit(client, method, tpl, OWN)
    assert r.status_code == 200
    body = _strict(r.text)
    assert body["state"] == "service_down"
    assert body["text"] == D.WORDS["service_down"]
    assert body["rev"] == D.REV_DOWN
    assert body["honesty"] == D.HONESTY
    assert r.headers["cache-control"] == "no-store, private"


@pytest.mark.parametrize("mode", list(DOWN))
def test_NEGATIVE_service_down_on_the_stream_is_one_book_frame(spy, mode):
    spy.answer = DOWN[mode]
    out = _run(DA._fetch_book, until=5.0)
    frames = _books(out)
    assert len(frames) == 1
    assert frames[0]["state"] == "service_down" and frames[0]["text"] == D.WORDS["service_down"]


def test_NEGATIVE_a_non_owner_status_is_404_even_when_the_service_is_down(client, spy):
    spy.answer = DOWN["raises"]
    assert client.get(DA.PATH_STATUS, headers=OTH).status_code == 404


# ── headers / history / status ──────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("method,tpl", [r for r in ROUTES if r[1] != DA.PATH_STREAM])
def test_json_routes_are_no_store_private(client, spy, method, tpl):
    r = _hit(client, method, tpl, OWN)
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store, private" == D.JSON_HEADERS["Cache-Control"]
    assert r.headers["content-type"].startswith("application/json")


def test_history_is_passed_through_byte_for_byte(client, spy):
    raw = (b'{"symbol":"AAPL","state":"ok","text":null,"banner":"FAKE FEED","step_s":15,"from":1,"to":2,'
           b'"col_seq":7,"cols":[{"t":1764421230,"dt":15,"bp":[99.99],"bs":[1.5],"ap":[100.01],"as":[2]}]}' * 1)
    spy.answer = lambda *a: (200, raw)
    r = client.get(_path(DA.PATH_HISTORY) + "?since=1764421229&step=15", headers=OWN)
    assert r.status_code == 200
    assert r.content == raw
    assert spy.calls == [("GET", "/history/AAPL", {"since": 1764421229, "step": 15})]


def test_history_large_answer_is_still_identical_after_gzip(client, spy):
    raw = b'{"cols":[' + b",".join(b'{"t":%d,"dt":1}' % i for i in range(400)) + b"]}"
    assert len(raw) > 1024
    spy.answer = lambda *a: (200, raw)
    r = client.get(_path(DA.PATH_HISTORY), headers={**OWN, "Accept-Encoding": "gzip"})
    assert r.content == raw
    assert spy.calls == [("GET", "/history/AAPL", None)]


@pytest.mark.parametrize("q,expect", [("?since=abc&step=0", None), ("?since=inf&step=-5", None),
                                      ("?since=12.5", {"since": 12.5}), ("?step=7", {"step": 7})])
def test_NEGATIVE_junk_history_params_never_reach_the_service(client, spy, q, expect):
    assert client.get(_path(DA.PATH_HISTORY) + q, headers=OWN).status_code == 200
    assert spy.calls == [("GET", "/history/AAPL", expect)]


def test_status_core_match_when_the_builds_agree(client, spy):
    """C9d"""
    r = client.get(DA.PATH_STATUS, headers=OWN)
    body = _strict(r.text)
    assert body["core_rev"] == D.CORE_REV == body["api_core_rev"]
    assert body["core_match"] is True
    assert D.CORE_MISMATCH not in (body.get("problem") or "")
    assert spy.calls == [("GET", "/status", None)]


def test_NEGATIVE_status_core_mismatch_is_said(client, spy):
    """C9d"""
    spy.answer = lambda *a: (200, D.dumps(_status(core_rev="deadbeef" if D.CORE_REV != "deadbeef" else "0")).encode())
    body = _strict(client.get(DA.PATH_STATUS, headers=OWN).text)
    assert body["core_match"] is False
    assert D.CORE_MISMATCH in body["problem"]


def test_book_route_never_sends_if_rev(client, spy):
    client.get(_path(DA.PATH_BOOK), headers=OWN)
    assert spy.calls == [("GET", "/book/AAPL", None)]


# ── the old order-flow routes still resolve ─────────────────────────────────────────────────────────────────
def test_old_routes_still_resolve(client, spy, monkeypatch):
    from orderflow import engine
    seen = []
    monkeypatch.setattr(engine, "get_cached", lambda s: seen.append(s) or {"symbol": s, "x": 1})
    r = client.get("/orderflow/AAPL", headers=OWN)
    assert r.status_code == 200 and r.json() == {"found": True, "symbol": "AAPL", "x": 1}
    assert seen == ["AAPL"]


def test_NEGATIVE_depth_status_is_not_captured_by_the_symbol_route(client, spy, monkeypatch):
    from orderflow import engine
    seen = []
    monkeypatch.setattr(engine, "get_cached", lambda s: seen.append(s) or None)
    r = client.get(DA.PATH_STATUS, headers=OWN)
    assert seen == []
    assert "core_match" in _strict(r.text)


def test_orderflow_api_carries_the_two_lines_at_the_bottom():
    src = (BACKEND / "orderflow" / "api.py").read_text(encoding="utf-8")
    a = "from .depth_api import router as depth_router  # noqa: E402  📖 order book (2026-11-29), owner-only"
    b = "router.include_router(depth_router)"
    assert a in src and b in src
    assert src.index(a) < src.index(b) < src.index('__all__ = ["router"]')
    assert src.index(a) > src.index("def get_accuracy")


# ── C1: _fetch_book / frame_key ─────────────────────────────────────────────────────────────────────────────
def test_fetch_book_sends_if_rev_only(monkeypatch):
    """C1"""
    s = Spy(lambda *a: (204, b""))
    monkeypatch.setattr(DA, "svc_get", s.get)

    async def go():
        return await DA._fetch_book("AAPL", None), await DA._fetch_book("AAPL", "b0:9")

    first, second = asyncio.run(go())
    assert first is None and second is None                       # 204 -> unchanged
    assert s.calls == [("GET", "/book/AAPL", None), ("GET", "/book/AAPL", {"if_rev": "b0:9"})]
    for _, _, params in s.calls:
        assert "if_seq" not in (params or {}) and "if_col" not in (params or {})
    assert "if_seq" not in SRC and "if_col" not in SRC


def test_frame_key_is_the_rev():
    """C1"""
    assert DA.frame_key(_book(rev="ab12:7")) == "ab12:7"
    assert DA.frame_key(D.service_down_payload("AAPL")) == D.REV_DOWN


def test_NEGATIVE_frame_key_without_rev_falls_back_and_still_emits_on_text_change():
    """C1 — an older service build without `rev`: the tuple still moves on a state-only change."""
    a = {"state": "waiting", "seq": 0, "col_seq": 0, "text": D.WORDS["waiting"], "ib_text": None, "venues_note": None}
    b = dict(a, state="no_subscription", text=NO_SUB)
    assert DA.frame_key(a) == ("waiting", 0, 0, D.WORDS["waiting"], None, None)
    assert DA.frame_key(dict(a, rev="")) == DA.frame_key(a)
    assert DA.frame_key(a) != DA.frame_key(b)
    answers = iter([a] * 4 + [b] * 40)

    async def fetch(sym, last_rev):
        assert last_rev is None
        return dict(next(answers))

    frames = _books(_run(fetch, until=5.0))
    assert [f["state"] for f in frames] == ["waiting", "no_subscription"]
    assert frames[1]["text"] == NO_SUB


# ── the stream harness ──────────────────────────────────────────────────────────────────────────────────────
class Clock:
    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t

    async def sleep(self, s):
        assert s >= 0
        self.t += s


def _run(fetch, until, clock=None, **kw):
    """Drive book_events on a fake clock until `until` simulated seconds; -> [(t, chunk)]."""
    clock = clock or Clock()

    async def disc():
        return clock.t > until

    async def go():
        out = []
        async for chunk in DA.book_events("AAPL", fetch=fetch, is_disconnected=disc, now=clock.now,
                                          sleep=clock.sleep, **kw):
            out.append((clock.t, chunk))
        return out

    return asyncio.run(go())


def _books(out):
    res = []
    for _, c in out:
        if c.startswith(b"event: book\n"):
            assert c.endswith(b"\n\n")
            res.append(_strict(c[len(b"event: book\ndata: "):-2].decode()))
    return res


def _hbs(out):
    return [t for t, c in out if c == HB]


class RevService:
    """The service as revision 2 builds it: 204 ONLY while `if_rev` equals the current `rev`."""

    def __init__(self, clock, script):
        self.clock, self.script, self.n, self.calls = clock, script, 0, []
        self.state = self.rev = None
        self.down = False
        self._apply()

    def _apply(self):
        st = self.script(self.clock.t)          # None = the service is unreachable; its book and rev are kept
        self.down = st is None
        if st is not None and st != self.state:
            self.n += 1
            self.state, self.rev = st, f"b0:{self.n}"

    async def get(self, path, params=None):
        self.calls.append((self.clock.t, params))
        self._apply()
        if self.down:
            raise httpx.ConnectError("down")
        if params and params.get("if_rev") == self.rev:
            return 204, b""
        return 200, D.dumps(_book(state=self.state, rev=self.rev, col_seq=0)).encode()


def _critic_script(t):
    return "no_subscription" if t >= 0.4 else "waiting"


def test_C1_the_critics_scenario_reaches_the_owner(monkeypatch):
    """C1 — critic/swallow.py: he subscribes, IBKR answers 354 at 0.4 s. No op ever lands, so `seq` and `col_seq`
    stay 0 and only `rev` moves. Through the REAL `_fetch_book` and `book_events`, the stream must carry a SECOND
    `book` frame with his words."""
    clock = Clock()
    svc = RevService(clock, _critic_script)
    monkeypatch.setattr(DA, "svc_get", svc.get)
    out = _run(DA._fetch_book, until=60.0, clock=clock)
    frames = _books(out)
    assert [f["state"] for f in frames] == ["waiting", "no_subscription"]
    assert frames[1]["text"] == NO_SUB
    assert frames[0]["seq"] == frames[1]["seq"] and frames[0]["col_seq"] == frames[1]["col_seq"] == 0
    assert frames[0]["rev"] != frames[1]["rev"]
    assert all(p is None or set(p) == {"if_rev"} for _, p in svc.calls)


def test_NEGATIVE_C1_the_revision_1_service_swallows_it():
    """C1 bite-proof — critic/swallow.py as revision 1 had it: the service 204s while `seq` AND `col_seq` match.
    The same story yields ONE frame and the owner never sees his words. If this ever gives two frames, the test above
    proves nothing."""
    clock = Clock()
    served = {"key": None}

    async def r1_fetch(sym, last_rev):
        st = _critic_script(clock.t)
        p = _book(state=st, rev=f"b0:{1 if st == 'waiting' else 2}", col_seq=0)
        key = (p["seq"], p["col_seq"])
        if key == served["key"]:
            return None
        served["key"] = key
        return p

    frames = _books(_run(r1_fetch, until=60.0, clock=clock))
    assert [f["state"] for f in frames] == ["waiting"]
    assert all(f["text"] != NO_SUB for f in frames)


# ── throttle / heartbeat / lifecycle ────────────────────────────────────────────────────────────────────────
def test_throttle_a_book_changing_every_read_is_at_most_41_frames_in_10_s():
    n = {"i": 0}

    async def fetch(sym, last_rev):
        n["i"] += 1
        return _book(rev=f"b0:{n['i']}")

    out = _run(fetch, until=10.0)
    frames = _books(out)
    assert 40 <= len(frames) <= 41
    ts = [t for t, c in out if c.startswith(b"event: book")]
    assert all(b - a >= D.STREAM_MIN_INTERVAL_S - 1e-9 for a, b in zip(ts, ts[1:]))
    assert _hbs(out) == []


def test_NEGATIVE_an_unchanged_book_is_one_frame_then_only_heartbeats(monkeypatch):
    clock = Clock()
    svc = RevService(clock, lambda t: "ok")
    monkeypatch.setattr(DA, "svc_get", svc.get)
    out = _run(DA._fetch_book, until=60.0, clock=clock)
    assert len(_books(out)) == 1
    hbs = _hbs(out)
    assert hbs == [15.0, 30.0, 45.0, 60.0]
    assert all(b - a == D.STREAM_PING_S for a, b in zip(hbs, hbs[1:]))
    kinds = {c for _, c in out[1:] if not c.startswith(b"event: book")}
    assert kinds == {HB}


def test_NEGATIVE_a_204_gives_no_frame():
    async def fetch(sym, last_rev):
        return None

    out = _run(fetch, until=31.0)
    assert _books(out) == []
    assert _hbs(out) == [15.0, 30.0]


def test_service_down_slows_the_loop_and_is_emitted_once():
    calls = []

    async def fetch(sym, last_rev):
        calls.append(last_rev)
        return D.service_down_payload(sym)

    out = _run(fetch, until=20.0)
    assert len(_books(out)) == 1
    assert len(calls) == 21                                      # one read a second, not four
    assert calls[1:] == [D.REV_DOWN] * 20
    assert _hbs(out) == [15.0]                                   # the page still hears the stream is alive (C3)


def test_the_first_good_answer_after_an_outage_is_emitted(monkeypatch):
    """C1 — the same `rev` as before the outage still goes out: `last_rev` is `down`, which no live rev equals."""
    clock = Clock()
    svc = RevService(clock, lambda t: None if 2.0 <= t < 6.0 else "ok")
    monkeypatch.setattr(DA, "svc_get", svc.get)
    frames = _books(_run(DA._fetch_book, until=10.0, clock=clock))
    assert [f["state"] for f in frames] == ["ok", "service_down", "ok"]
    assert frames[0]["rev"] == frames[2]["rev"]
    assert any(p == {"if_rev": D.REV_DOWN} for _, p in svc.calls)


def test_first_chunk_is_connected_and_every_data_line_parses_strictly():
    async def fetch(sym, last_rev):
        p = _book(rev="b0:1")
        p["spread"] = float("nan")
        p["mid"] = math.inf
        return p

    out = _run(fetch, until=1.0)
    assert out[0][1] == b": connected\n\n"
    data = [ln for _, c in out for ln in c.split(b"\n") if ln.startswith(b"data: ")]
    assert data
    for ln in data:
        _strict(ln[len(b"data: "):].decode())
    assert _books(out)[0]["spread"] is None and _books(out)[0]["mid"] is None


def test_the_loop_ends_on_disconnect_and_the_counter_returns_to_zero():
    async def fetch(sym, last_rev):
        return None

    assert DA._open_streams == 0
    out = _run(fetch, until=0.0)
    assert out[0][1] == DA.CONNECTED_FRAME
    assert DA._open_streams == 0


def test_the_counter_returns_to_zero_when_the_generator_is_closed_early():
    async def fetch(sym, last_rev):
        return _book(rev="b0:1")

    async def never():
        return False

    async def go():
        g = DA.book_events("AAPL", fetch=fetch, is_disconnected=never, sleep=Clock().sleep)
        assert await g.__anext__() == DA.CONNECTED_FRAME
        assert DA._open_streams == 1
        assert (await g.__anext__()).startswith(b"event: book")
        await g.aclose()
        return DA._open_streams

    assert asyncio.run(go()) == 0


def test_C3_the_heartbeat_is_a_named_event():
    """C3"""
    assert DA.HB_FRAME == HB == b"event: " + D.STREAM_HB_EVENT.encode() + b"\ndata: {}\n\n"


def test_NEGATIVE_C3_never_a_ping_comment():
    """C3 — a comment never reaches the page's JavaScript."""
    async def fetch(sym, last_rev):
        return None

    out = _run(fetch, until=46.0)
    assert len(_hbs(out)) == 3
    assert all(b": ping" not in c for _, c in out)
    assert [c for _, c in out if c.startswith(b":")] == [DA.CONNECTED_FRAME]
    assert ": ping" not in SRC


# ── the cap ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_the_stream_cap_answers_429(client, spy, monkeypatch):
    monkeypatch.setattr(DA, "_open_streams", D.MAX_STREAMS)
    r = client.get(_path(DA.PATH_STREAM), headers=OWN)
    assert r.status_code == 429
    assert r.json() == {"detail": "too many open book streams"}
    assert spy.calls == []


def test_NEGATIVE_max_streams_open_generators_fill_the_cap(client, spy):
    async def fetch(sym, last_rev):
        return None

    async def never():
        return False

    async def go():
        gens = [DA.book_events("AAPL", fetch=fetch, is_disconnected=never, sleep=Clock().sleep)
                for _ in range(D.MAX_STREAMS)]
        for g in gens:
            await g.__anext__()
        full = DA._open_streams
        code = client.get(_path(DA.PATH_STREAM), headers=OWN).status_code
        for g in gens:
            await g.aclose()
        return full, code, DA._open_streams

    full, code, after = asyncio.run(go())
    assert full == D.MAX_STREAMS and code == 429 and after == 0


# ── the real socket ─────────────────────────────────────────────────────────────────────────────────────────
def test_over_a_real_socket_a_book_frame_arrives_ungzipped(monkeypatch):
    """The test_sse_not_gzipped…:215-279 pattern on port 8573: uvicorn + the SAME GZipMiddleware, the client asks for
    gzip, a readable `event: book` must arrive while the stream is still open."""
    uvicorn = pytest.importorskip("uvicorn")
    import socket
    import threading
    import time

    import ollama_chat.api as OA
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: (e or "").strip().lower() == OWNER)
    big = _book(rev="b0:1", venues_note="x" * 2000)              # above the gzip floor

    async def svc(path, params=None):
        if params and params.get("if_rev") == "b0:1":
            return 204, b""
        return 200, D.dumps(big).encode()

    monkeypatch.setattr(DA, "svc_get", svc)
    monkeypatch.setattr(DA, "_open_streams", 0)
    cfg = uvicorn.Config(_app(), host="127.0.0.1", port=8573, log_level="critical")
    srv = uvicorn.Server(cfg)
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(200):
        if getattr(srv, "started", False):
            break
        time.sleep(0.05)
    else:
        srv.should_exit = True
        pytest.skip("uvicorn did not start")
    try:
        s = socket.create_connection(("127.0.0.1", 8573), timeout=10)
        s.sendall(b"GET /orderflow/depth/AAPL/stream HTTP/1.1\r\nHost: 127.0.0.1\r\nX-User-Email: " + OWNER.encode()
                  + b"\r\nAccept-Encoding: gzip\r\nConnection: close\r\n\r\n")
        s.settimeout(10)
        buf = b""
        while b"event: book" not in buf:
            b = s.recv(65536)
            if not b:
                break
            buf += b
        s.close()
    finally:
        srv.should_exit = True
    head = buf.split(b"\r\n\r\n", 1)[0].lower()
    assert b" 200 " in head.split(b"\r\n", 1)[0]
    assert b"content-encoding: identity" in head
    assert b"content-encoding: gzip" not in head
    assert b"event: book" in buf, "no readable book frame arrived while the stream was open"


# ── source ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_SOURCE_the_line_after_media_type_is_headers_sse_headers():
    lines = SRC.splitlines()
    idx = [i for i, ln in enumerate(lines) if 'media_type="text/event-stream"' in ln]
    assert len(idx) == 1
    assert lines[idx[0] + 1].strip() == "headers=SSE_HEADERS,"
    window = "\n".join(lines[idx[0] + 1 - 6:idx[0] + 1 + 4])           # F7's window, the guard's own arithmetic
    assert "headers=SSE_HEADERS" in window


def test_SOURCE_every_route_carries_the_owner_dependency():
    tree = ast.parse(SRC)
    routes = [f for f in tree.body if isinstance(f, ast.AsyncFunctionDef)
              and any(isinstance(d, ast.Call) and getattr(d.func, "attr", "") in ("get", "post") for d in f.decorator_list)]
    assert len(routes) == 6                                    # 2026-12-07: + POST PATH_RANK (🧱 tab, WP-B)
    for f in routes:
        deps = [d for d in f.args.defaults + f.args.kw_defaults
                if isinstance(d, ast.Call) and getattr(d.func, "id", "") == "Depends"
                and [getattr(a, "id", "") for a in d.args] == ["require_primary_admin"]]
        assert len(deps) == 1, f.name


def test_SOURCE_imports_are_the_allowlist():
    """Never the IB client module, never the service module (the api image carries neither)."""
    tree = ast.parse(SRC)
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            mods.add(("." * n.level) + (n.module or "") + (":" + ",".join(a.name for a in n.names) if not n.module else ""))
    allowed_stdlib = {"__future__", "asyncio", "json", "logging", "math", "os", "time", "typing"}
    for m in mods:
        root = m.lstrip(".").split(".")[0].split(":")[0]
        assert (m in {".:depth", "events.sse_headers", "ollama_chat.api"} or root in allowed_stdlib
                or root in {"fastapi", "httpx"}), m
    assert "depth_ibkr" not in SRC and "depth_service" not in SRC
