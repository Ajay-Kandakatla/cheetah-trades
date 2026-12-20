"""📰 Overnight-news chip — the routes (spec news_track/build/spec.md §3.2, rev 2, WP be-chip tests 15-20).

Ajay 2026-12-20, verbatim: "During our scan for all stocks use this new results to have a bullish or bearish sentiment
and also maintaing a track record... of if the reaction is actual winrate"

GET /chart-maps gains `email` (LAST, Depends(maybe_current_user)); only the view's reader gets the chip, on a COPY of
the board — the shared-memo case is pinned here [fixed: C5]. Two owner-gated GETs: /chips and /track. Fakes only; the
track module is a fake in sys.modules. NEGATIVES are marked N in the names.
"""
from __future__ import annotations

import asyncio
import copy
import inspect
import re
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.params import Depends as DependsParam
from fastapi.responses import JSONResponse

import chart_maps
from auth import maybe_current_user
from chart_maps import api as API
from chart_maps import board as board_mod
from chart_maps import news_overnight_chip as NOCH
from chart_maps import news_overnight_core as C
from ollama_chat.api import PRIMARY_ADMIN_EMAIL as OWNER          # read by NAME, never retyped

OTHER = "someone@example.com"
CHIPS = "/chart-maps/news/overnight/chips"
TRACKP = "/chart-maps/news/overnight/track"
TRACK = "chart_maps.news_overnight_track"


class _Cursor:
    def __init__(self, rows):
        self.rows = list(rows)

    def sort(self, key, direction=1):
        self.rows.sort(key=lambda d: d.get(key) or "", reverse=direction < 0)
        return self

    def limit(self, n):
        self.rows = self.rows[:n]
        return self

    def __iter__(self):
        return iter(copy.deepcopy(self.rows))


class FakeColl:
    def __init__(self, rows=()):
        self.rows = [copy.deepcopy(r) for r in rows]
        self.calls = []

    def __bool__(self):
        raise NotImplementedError("Collection objects do not implement truth value testing or bool()")

    def find(self, flt=None, projection=None):
        self.calls.append(("find", copy.deepcopy(flt)))
        return _Cursor(d for d in self.rows if all(d.get(k) == v for k, v in (flt or {}).items()))

    def __getattr__(self, name):
        def _call(*a, **k):
            self.calls.append((name, a))
            raise AssertionError("unexpected store call %s" % name)
        return _call


def _current() -> str:
    return C.current_session(datetime.now(timezone.utc)).isoformat()


def _label(ticker, label, i):
    session = _current()
    ep = int(C.window_for(datetime.strptime(session, "%Y-%m-%d").date())[0].timestamp()) + 60 * i
    return {"article_id": "mv:%d" % i, "ticker": ticker, "prompt_version": C.NO_PROMPT_VERSION, "session": session,
            "published_epoch": ep, "published_iso": C.iso_z(ep), "publisher": "P", "title": "%s headline" % ticker,
            "url": "https://ex.com/%d" % i, "name": ticker + " Co", "label": label, "scored_at_epoch": ep + 5,
            "scored_before_open": True}


def _fake_track(payload=None):
    mod = types.ModuleType(TRACK)
    mod.calls = []

    def served(*a, **k):
        mod.calls.append("served")
        return payload if payload is not None else {"ok": True, "x": float("nan"), "summary_line": None}

    def cached_line(now=None, **k):
        mod.calls.append("cached_line")
        return None
    mod.served, mod.cached_line = served, cached_line
    return mod


@pytest.fixture()
def track(monkeypatch):
    mod = _fake_track()
    monkeypatch.setitem(sys.modules, TRACK, mod)
    monkeypatch.setattr(chart_maps, "news_overnight_track", mod, raising=False)
    return mod


@pytest.fixture(autouse=True)
def _iso(monkeypatch, track):
    NOCH._reset()
    monkeypatch.setattr(C, "coll", lambda name: None)
    yield
    NOCH._reset()


def _stores(rows=()):
    return {C.LABELS: FakeColl(rows), C.VERDICTS: FakeColl(), C.RUNS: FakeColl(), C.REACTIONS: FakeColl()}


def _client(monkeypatch, stores):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    monkeypatch.setattr(C, "coll", lambda name: stores.get(name))
    app = FastAPI()
    app.include_router(API.router)
    return TestClient(app)


def _no_calls(stores):
    return all(s.calls == [] for s in stores.values())


def _reset_calls(stores):
    for s in stores.values():
        s.calls.clear()


# ── 15. /chips ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_chips_owner_200_and_every_gate_case(monkeypatch):
    stores = _stores([_label("AAAA", "YES", 1), _label("BBBB", "NO", 2)])
    c = _client(monkeypatch, stores)
    r = c.get(CHIPS, headers={"X-User-Email": OWNER})
    assert r.status_code == 200
    b = r.json()
    assert b["ok"] is True and b["session"] == _current()
    assert b["by_symbol"]["AAAA"]["side"] == "bullish" and b["by_symbol"]["BBBB"]["side"] == "bearish"
    _reset_calls(stores)
    r = c.get(CHIPS, headers={"X-User-Email": OTHER})
    assert r.status_code == 404 and r.json() == {"detail": "Not Found"}
    assert c.get(CHIPS).status_code == 401
    assert _no_calls(stores)
    with pytest.raises(HTTPException) as e:
        asyncio.run(API.chart_maps_news_overnight_chips())
    assert e.value.status_code == 404 and _no_calls(stores)
    h = {"X-User-Email": OWNER}
    assert c.post(CHIPS, headers=h).status_code == 405
    assert c.put(CHIPS, headers=h).status_code == 405
    assert c.delete(CHIPS, headers=h).status_code == 405
    got = [sorted(getattr(rt, "methods", ())) for rt in API.router.routes if getattr(rt, "path", None) == CHIPS]
    assert got == [["GET"]]


def test_chips_the_reader_switch_opens_only_on_the_exact_tab_value(monkeypatch):
    c = _client(monkeypatch, _stores())
    assert C.READERS == C.READERS_OWNER
    monkeypatch.setattr(C, "READERS", C.READERS_TAB)
    assert c.get(CHIPS, headers={"X-User-Email": OTHER}).status_code == 200
    for junk in ("junk", "", None, "TAB", "tab "):
        monkeypatch.setattr(C, "READERS", junk)
        assert c.get(CHIPS, headers={"X-User-Email": OTHER}).status_code == 404
        assert c.get(CHIPS, headers={"X-User-Email": OWNER}).status_code == 200


# ── 16. /track ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_track_owner_200_scrubbed_and_every_gate_case(monkeypatch, track):
    stores = _stores()
    c = _client(monkeypatch, stores)
    r = c.get(TRACKP, headers={"X-User-Email": OWNER})
    assert r.status_code == 200 and "NaN" not in r.text and r.json()["x"] is None and r.json()["ok"] is True
    assert track.calls == ["served"]
    r = c.get(TRACKP, headers={"X-User-Email": OTHER})
    assert r.status_code == 404 and r.json() == {"detail": "Not Found"}
    assert c.get(TRACKP).status_code == 401
    with pytest.raises(HTTPException) as e:
        asyncio.run(API.chart_maps_news_overnight_track())
    assert e.value.status_code == 404
    assert track.calls == ["served"] and _no_calls(stores)
    h = {"X-User-Email": OWNER}
    for m in (c.post, c.put, c.delete):
        assert m(TRACKP, headers=h).status_code == 405
    got = [sorted(getattr(rt, "methods", ())) for rt in API.router.routes if getattr(rt, "path", None) == TRACKP]
    assert got == [["GET"]]
    monkeypatch.setattr(C, "READERS", C.READERS_TAB)
    assert c.get(TRACKP, headers={"X-User-Email": OTHER}).status_code == 200
    for junk in ("junk", "", None, "TAB", "tab "):
        monkeypatch.setattr(C, "READERS", junk)
        assert c.get(TRACKP, headers={"X-User-Email": OTHER}).status_code == 404
        assert c.get(TRACKP, headers={"X-User-Email": OWNER}).status_code == 200


# ── 17. /chart-maps — the shared-memo case ─────────────────────────────────────────────────────────────────────
def _shared():
    return {"tab": "vcp", "tiles": [{"symbol": "AAAA", "close": 1.5}, {"symbol": "ZZZZ", "close": 2.0}],
            "count": 2}


def test_the_owner_gets_chips_on_a_copy_and_the_next_user_gets_the_untouched_shared_board(monkeypatch):
    shared = _shared()
    before = copy.deepcopy(shared)
    ids = [id(t) for t in shared["tiles"]]
    monkeypatch.setattr(board_mod, "board", lambda **k: shared)          # the SAME object on every call (the memo)
    stores = _stores([_label("AAAA", "YES", 1)])
    c = _client(monkeypatch, stores)
    r = c.get("/chart-maps?tab=vcp&limit=24", headers={"X-User-Email": OWNER})
    assert r.status_code == 200
    tiles = r.json()["tiles"]
    assert tiles[0]["news_overnight"]["side"] == "bullish" and "news_overnight" not in tiles[1]
    assert [x for x in stores[C.LABELS].calls if x[0] == "find"] == [
        ("find", {"session": _current(), "prompt_version": C.NO_PROMPT_VERSION})]
    assert shared == before and [id(t) for t in shared["tiles"]] == ids
    assert all("news_overnight" not in t for t in shared["tiles"])
    _reset_calls(stores)
    r2 = c.get("/chart-maps?tab=vcp&limit=24", headers={"X-User-Email": OTHER})
    assert r2.status_code == 200 and r2.content == JSONResponse(shared).body
    assert "news_overnight" not in r2.text and _no_calls(stores)
    r3 = c.get("/chart-maps?tab=vcp&limit=24")
    assert r3.status_code == 200 and "news_overnight" not in r3.text and _no_calls(stores)


def test_N_a_direct_call_with_query_objects_gets_no_chip_and_no_store_call(monkeypatch):
    shared = _shared()
    monkeypatch.setattr(board_mod, "board", lambda **k: shared)
    stores = _stores([_label("AAAA", "YES", 1)])
    monkeypatch.setattr(C, "coll", lambda name: stores.get(name))
    resp = asyncio.run(API.chart_maps(tab="vcp"))
    assert resp.body == JSONResponse(shared).body and b"news_overnight" not in resp.body
    assert _no_calls(stores)
    monkeypatch.setattr(C, "READERS", C.READERS_TAB)                     # even with the view open to every user
    resp = asyncio.run(API.chart_maps(tab="vcp"))
    assert b"news_overnight" not in resp.body and _no_calls(stores)


def test_N_with_chips_raising_still_serves_the_untouched_board(monkeypatch):
    shared = _shared()
    monkeypatch.setattr(board_mod, "board", lambda **k: shared)

    def _boom(*a, **k):
        raise RuntimeError("chip")
    monkeypatch.setattr(NOCH, "with_chips", _boom)
    c = _client(monkeypatch, _stores([_label("AAAA", "YES", 1)]))
    r = c.get("/chart-maps?tab=vcp&limit=24", headers={"X-User-Email": OWNER})
    assert r.status_code == 200 and r.content == JSONResponse(shared).body


# ── 18. signature pins ─────────────────────────────────────────────────────────────────────────────────────────
def test_email_is_the_last_parameter_and_board_gains_none():
    params = list(inspect.signature(API.chart_maps).parameters.values())
    last = params[-1]
    assert last.name == "email" and [p.name for p in params].count("email") == 1
    assert isinstance(last.default, DependsParam) and last.default.dependency is maybe_current_user
    bp = inspect.signature(board_mod.board).parameters
    assert "email" not in bp and not any("news" in n for n in bp)
    src = inspect.getsource(API.chart_maps)
    assert src.count("board_mod.board(") == 1
    assert "_news_overnight_reader(email)" in src and "with_chips(out)" in src


# ── 19-20. route order, gate first, no validator ───────────────────────────────────────────────────────────────
def test_route_order_in_the_source():
    src = Path(API.__file__).read_text(encoding="utf-8")
    over = src.index('@router.get("/chart-maps/news/overnight")')
    chips = src.index('@router.get("/chart-maps/news/overnight/chips")')
    trk = src.index('@router.get("/chart-maps/news/overnight/track")')
    ipo = src.index('@router.get("/chart-maps/ipo/upcoming/{symbol}")')
    assert over < chips < trk < ipo
    assert src.count('"/chart-maps/news/overnight"') == 1
    assert src.count('"/chart-maps/news/overnight/chips"') == 1 and src.count('"/chart-maps/news/overnight/track"') == 1
    assert re.search(r'@router\.(post|put|delete|patch)\("[^"]*/chart-maps/news', src) is None


@pytest.mark.parametrize("name", ["chart_maps_news_overnight_chips", "chart_maps_news_overnight_track"])
def test_the_gate_is_the_first_statement_and_no_validator(name):
    fn = getattr(API, name)
    body = inspect.getsource(fn)
    first = [ln.strip() for ln in body.split('"""')[2].splitlines() if ln.strip()][0]
    assert first == "if not _news_overnight_reader(email):" and "404" in body and "_scrub(" in body
    sig = body.split('"""')[0]
    assert "max_length" not in sig and "regex" not in sig and "pattern" not in sig and "Query(" not in sig
    assert list(inspect.signature(fn).parameters) == ["email"]
    code = body.split('"""')[2]
    assert "should_kick" not in code and "settle" not in code and "start=" not in code
