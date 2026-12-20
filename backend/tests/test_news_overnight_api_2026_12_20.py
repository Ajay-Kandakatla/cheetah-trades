"""🌙 Overnight news — the owner-only GET /chart-maps/news/overnight (spec news_llm/build/spec.md §3.3, WP be-run).

Ajay 2026-12-20, verbatim: "create a tab for me or add it to the existing news tab and share me the link".

The gate is the route's first statement; a non-owner gets the stealth 404 before any store call, and the `session`
query carries NO validator (a 422 would answer before the gate). Fakes only; no Mongo, no network, NO real model
call (llm.chat and the Massive HTTP seam raise; the background kick is switched off with should_kick /
should_settle patched False). NEGATIVES are marked N in the test names.
"""
from __future__ import annotations

import copy
import inspect
import re
import threading
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException

from catalysts.medical import sources as SRC
from chart_maps import news_overnight as NO
from chart_maps import news_overnight_core as C
from ollama_chat.api import PRIMARY_ADMIN_EMAIL as OWNER          # read by NAME, never retyped

OTHER = "someone@example.com"
PATH = "/chart-maps/news/overnight"
MODEL = next(iter(C.NO_MODEL_CUTOFF_GUARD))


class _Cursor:
    def __init__(self, rows):
        self.rows = list(rows)

    def sort(self, key, direction=1):
        self.rows.sort(key=lambda d: d.get(key) or 0, reverse=direction < 0)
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

    def __getattr__(self, name):                                    # any other call is recorded and refused
        def _call(*a, **k):
            self.calls.append((name, a))
            raise AssertionError("unexpected store call %s" % name)
        return _call


def _label(session: str, ticker: str, label: str, i: int) -> dict:
    ep = int(C.window_for(datetime.strptime(session, "%Y-%m-%d").date())[0].timestamp()) + 60 * i
    return {"article_id": "mv:%d" % i, "ticker": ticker, "prompt_version": C.NO_PROMPT_VERSION, "session": session,
            "published_epoch": ep, "published_iso": C.iso_z(ep), "publisher": "P", "title": "%s headline" % ticker,
            "url": "https://ex.com/%d" % i, "name": ticker + " Co", "label": label, "scored_at_epoch": ep + 5,
            "scored_before_open": True}


@pytest.fixture(autouse=True)
def _guards(monkeypatch):
    import llm

    def _refuse(*a, **k):
        raise AssertionError("a real model call was attempted")

    async def _refuse_http(*a, **k):
        raise AssertionError("a real Massive call was attempted")

    monkeypatch.setattr(llm, "chat", _refuse)
    monkeypatch.setattr(SRC, "_default_http_get", _refuse_http)
    monkeypatch.setattr(NO, "should_kick", lambda *a, **k: False)
    monkeypatch.setattr(C, "should_settle", lambda *a, **k: False)
    monkeypatch.setenv("LLM_MODEL", MODEL)
    monkeypatch.delenv(C.KILL_ENV, raising=False)
    yield
    for t in threading.enumerate():
        if t.name == "news-overnight-kick":
            t.join(timeout=5)


def _stores(rows=()):
    stores = {C.LABELS: FakeColl(rows), C.RUNS: FakeColl(), C.REACTIONS: FakeColl(), C.VERDICTS: FakeColl()}
    return stores


def _client(monkeypatch, stores):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from chart_maps import api as API
    monkeypatch.setattr(C, "coll", lambda name: stores.get(name))
    app = FastAPI()
    app.include_router(API.router)
    return TestClient(app)


def _no_calls(stores):
    return all(s.calls == [] for s in stores.values())


def _current():
    return C.current_session(datetime.now(timezone.utc)).isoformat()


# ── the gate ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_owner_200_with_the_stored_rows(monkeypatch):
    cur = _current()
    stores = _stores([_label(cur, "AAAA", "YES", 1), _label(cur, "BBBB", "NO", 2)])
    r = _client(monkeypatch, stores).get(PATH, headers={"X-User-Email": OWNER})
    assert r.status_code == 200
    b = r.json()
    assert b["ok"] is True and b["session"] == cur and b["badge"] == "UNMEASURED"
    assert [x["symbol"] for x in b["bullish"]] == ["AAAA"] and [x["symbol"] for x in b["bearish"]] == ["BBBB"]


def test_N_other_email_404_before_any_store_call(monkeypatch):
    stores = _stores()
    c = _client(monkeypatch, stores)
    for q in ("", "?session=2026-12-18", "?session=2026-12-180", "?session=" + "9" * 5000, "?session=%00"):
        r = c.get(PATH + q, headers={"X-User-Email": OTHER})
        assert r.status_code == 404 and r.json() == {"detail": "Not Found"}, q
    assert c.get(PATH).status_code == 401
    assert _no_calls(stores)


def test_N_a_direct_call_with_the_depends_object_is_a_non_owner(monkeypatch):
    import asyncio
    from chart_maps import api as API
    stores = _stores()
    monkeypatch.setattr(C, "coll", lambda name: stores.get(name))
    with pytest.raises(HTTPException) as e:
        asyncio.run(API.chart_maps_news_overnight())
    assert e.value.status_code == 404 and _no_calls(stores)


def test_owner_garbage_session_is_200_for_the_current_session(monkeypatch):
    c = _client(monkeypatch, _stores())
    for q in ("?session=garbage", "?session=2026-12-180", "?session=" + "x" * 5000, "?session=2999-01-04"):
        r = c.get(PATH + q, headers={"X-User-Email": OWNER})
        assert r.status_code == 200 and r.json()["session"] == _current(), q


def test_the_reader_switch_opens_only_on_the_exact_tab_value(monkeypatch):
    c = _client(monkeypatch, _stores())
    assert C.READERS == C.READERS_OWNER
    monkeypatch.setattr(C, "READERS", C.READERS_TAB)
    assert c.get(PATH, headers={"X-User-Email": OTHER}).status_code == 200
    for junk in ("junk", "", None, "TAB", "tab "):
        monkeypatch.setattr(C, "READERS", junk)
        assert c.get(PATH, headers={"X-User-Email": OTHER}).status_code == 404
        assert c.get(PATH, headers={"X-User-Email": OWNER}).status_code == 200


def test_N_llm_raising_still_serves_200_with_the_stored_rows(monkeypatch):
    cur = _current()
    c = _client(monkeypatch, _stores([_label(cur, "AAAA", "YES", 1)]))
    r = c.get(PATH, headers={"X-User-Email": OWNER})
    assert r.status_code == 200 and [x["symbol"] for x in r.json()["bullish"]] == ["AAAA"]


def test_N_store_down_is_200_ok_false(monkeypatch):
    c = _client(monkeypatch, {})
    r = c.get(PATH, headers={"X-User-Email": OWNER})
    assert r.status_code == 200 and r.json()["ok"] is False and r.json()["bullish"] == []


def test_N_a_nan_in_a_reaction_doc_is_scrubbed(monkeypatch):
    cur = _current()
    stores = _stores([_label(cur, "AAAA", "YES", 1)])
    stores[C.REACTIONS] = FakeColl([{"session": cur, "symbol": "AAAA", "state": "final", "oc": float("nan"),
                                     "gap": float("nan")}])
    r = _client(monkeypatch, stores).get(PATH, headers={"X-User-Email": OWNER})
    assert r.status_code == 200 and "NaN" not in r.text and r.json()["bullish"][0]["oc_pct"] is None


# ── the route itself ─────────────────────────────────────────────────────────────────────────────────────────────
def test_N_only_get_exists_and_the_route_is_registered_once(monkeypatch):
    from chart_maps import api as API
    c = _client(monkeypatch, _stores())
    h = {"X-User-Email": OWNER}
    assert c.post(PATH, headers=h).status_code == 405
    assert c.put(PATH, headers=h).status_code == 405
    assert c.delete(PATH, headers=h).status_code == 405
    got = [sorted(getattr(r, "methods", ())) for r in API.router.routes if getattr(r, "path", None) == PATH]
    assert got == [["GET"]]


def test_the_gate_is_the_first_statement_and_the_signature_has_no_validator():
    from chart_maps import api as API
    body = inspect.getsource(API.chart_maps_news_overnight)
    first = [ln.strip() for ln in body.split('"""')[2].splitlines() if ln.strip()][0]
    assert first == "if not _news_overnight_reader(email):" and "404" in body and "_scrub(" in body
    sig = body.split('"""')[0]
    assert "max_length" not in sig and "regex" not in sig and "pattern" not in sig
    q = inspect.signature(API.chart_maps_news_overnight).parameters["session"].default
    assert getattr(q, "max_length", None) is None and getattr(q, "regex", None) is None
    assert dict(inspect.signature(API.chart_maps_news).parameters) == {}


def test_the_route_sits_after_the_fud_routes_and_before_the_ipo_drill():
    from chart_maps import api as API
    src = Path(API.__file__).read_text(encoding="utf-8")
    news = src.index('@router.get("/chart-maps/news")')
    fud = src.index('@router.get("/chart-maps/news/fud")')
    one = src.index('@router.get("/chart-maps/news/fud/{run_id}")')
    reader = src.index("def _news_overnight_reader")
    over = src.index('@router.get("/chart-maps/news/overnight")')
    ipo = src.index('@router.get("/chart-maps/ipo/upcoming/{symbol}")')
    assert news < fud < one < reader < over < ipo
    assert src.count('"/chart-maps/news/overnight"') == 1
    assert re.search(r'@router\.(post|put|delete|patch)\("[^"]*/chart-maps/news', src) is None
    reader_src = inspect.getsource(API._news_overnight_reader)
    assert "news_overnight_core" in reader_src and "is_primary_admin" in reader_src and "READERS_TAB" in reader_src
