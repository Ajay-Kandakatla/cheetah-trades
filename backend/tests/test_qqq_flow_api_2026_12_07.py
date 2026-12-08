"""🚦 QQQ flow — the two owner-only routes and the report script (spec qqqflow rev 2 §3.7 / §3.6 / §4.3, 2026-12-07).

The test app = `FastAPI()` + `orderflow.api.router` (the include under test). The owner is patched through
`ollama_chat.api.is_primary_admin` (the depth-api test pattern). The engine is a stub module in sys.modules; the
ledger reads a fake collection. `requests.get` and the bar fetch are refused, so nothing here can reach a provider.

NEGATIVES: a signed-in non-owner gets 404 and the engine is never called; signed out is never 200; a NaN in the read
is served as valid JSON (null); a raising engine / ledger → {"ok": false, "state": "error"}, never a 500;
`/orderflow/{symbol}` never swallows the new paths; --replay / --probe refuse inside RTH.
"""
from __future__ import annotations

import json
import sys
import types
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import orderflow
from orderflow import api as OFAPI
from orderflow import qqq_flow_api as QA
from orderflow import qqq_flow_ledger as L
from scripts import qqq_flow_ledger_report as REP
from tests.test_qqq_flow_ledger_2026_12_07 import FakeColl, engine_stub, market_days, mk_row, seed

ET = ZoneInfo("America/New_York")
OWNER = "owner@example.com"
OTHER = "doug@example.com"
OWN = {"X-User-Email": OWNER}
OTH = {"X-User-Email": OTHER}
PATHS = (QA.PATH_READ, QA.PATH_LEDGER)


def _strict(txt):
    def _refuse(tok):
        raise ValueError(f"non-JSON constant {tok}")
    return json.loads(txt, parse_constant=_refuse)


class Refused(BaseException):
    pass


@pytest.fixture(autouse=True)
def _hermetic(monkeypatch):
    import ollama_chat.api as OA
    import requests
    from daytrading import data as DD
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: (e or "").strip().lower() == OWNER)

    def _refuse(*a, **k):
        raise Refused("outside calls are refused in the qqq_flow api tests")
    monkeypatch.setattr(DD, "_fetch_massive_minute", _refuse)
    monkeypatch.setattr(requests, "get", _refuse)
    stub = engine_stub()
    stub.reads = 0

    def latest_read(now=None):
        stub.reads += 1
        return {"ok": True, "kind": "qqq_flow", "state": "live", "as_of": "10:00",
                "chip": {"mark": "🚦", "word": "mixed", "tone": "mixed", "text": "🚦 QQQ flow · mixed"},
                "basket": {"weighted_delta_pct": 0.12}}
    stub.latest_read = latest_read
    monkeypatch.setitem(sys.modules, "orderflow.qqq_flow", stub)
    monkeypatch.setattr(orderflow, "qqq_flow", stub, raising=False)
    c = FakeColl()
    monkeypatch.setattr(L, "_coll", lambda: c)
    stub.coll = c
    return stub


@pytest.fixture()
def client():
    app = FastAPI()
    app.include_router(OFAPI.router)
    return TestClient(app)


# ── owner gate and headers ───────────────────────────────────────────────────
@pytest.mark.parametrize("path", PATHS)
def test_owner_gets_200_no_store_and_valid_json(client, path):
    r = client.get(path, headers=OWN)
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store, private"
    assert r.headers["content-type"].startswith("application/json")
    assert _strict(r.text)["ok"] is True


@pytest.mark.parametrize("path", PATHS)
def test_negative_a_signed_in_non_owner_gets_404_and_nothing_is_read(client, path, _hermetic):
    r = client.get(path, headers=OTH)
    assert r.status_code == 404
    assert _hermetic.reads == 0 and _hermetic.coll.calls == []


@pytest.mark.parametrize("path", PATHS)
def test_negative_signed_out_is_never_200(client, path, monkeypatch, _hermetic):
    monkeypatch.delenv("DEFAULT_USER_EMAIL", raising=False)
    r = client.get(path)
    assert r.status_code != 200 and r.status_code in (401, 404)
    assert _hermetic.reads == 0


def test_the_read_route_serves_latest_read_verbatim(client):
    body = _strict(client.get(QA.PATH_READ, headers=OWN).text)
    assert body["chip"]["text"] == "🚦 QQQ flow · mixed" and body["basket"]["weighted_delta_pct"] == 0.12


def test_negative_a_nan_in_the_read_is_served_as_null_with_ok_true(client, _hermetic, monkeypatch):
    import numpy as np
    monkeypatch.setattr(_hermetic, "latest_read", lambda now=None: {
        "ok": True, "state": "live", "basket": {"weighted_delta_pct": float("nan"), "delta_usd": float("inf")},
        "names": [{"price": np.float64("nan"), "n": np.int64(3), "above": np.bool_(True)}]})
    r = client.get(QA.PATH_READ, headers=OWN)
    assert r.status_code == 200
    body = _strict(r.text)
    assert body["ok"] is True and body["basket"] == {"weighted_delta_pct": None, "delta_usd": None}
    assert body["names"] == [{"price": None, "n": 3, "above": True}]


def test_negative_a_raising_engine_or_ledger_is_words_never_a_500(client, _hermetic, monkeypatch):
    def boom(now=None):
        raise RuntimeError("mongo exploded")
    monkeypatch.setattr(_hermetic, "latest_read", boom)
    monkeypatch.setattr(L, "payload", lambda: (_ for _ in ()).throw(KeyError("x")))
    for path in PATHS:
        r = client.get(path, headers=OWN)
        assert r.status_code == 200 and r.headers["cache-control"] == "no-store, private"
        assert _strict(r.text) == {"ok": False, "state": "error"}


def test_negative_a_broken_engine_import_is_words(client, monkeypatch):
    monkeypatch.setitem(sys.modules, "orderflow.qqq_flow", None)            # `import` raises ImportError
    monkeypatch.delattr(orderflow, "qqq_flow", raising=False)
    r = client.get(QA.PATH_READ, headers=OWN)
    assert _strict(r.text) == {"ok": False, "state": "error"}


def test_requests_refused_both_routes_still_answer_from_mongo_only(client, _hermetic):
    """No REST behind the routes: requests.get and the bar fetch raise a BaseException here, and both answer."""
    seed(_hermetic.coll, [mk_row(d, close=0.3) for d in market_days(3)])
    for path in PATHS:
        assert client.get(path, headers=OWN).status_code == 200
    led = _strict(client.get(QA.PATH_LEDGER, headers=OWN).text)
    assert led["kind"] == "qqq_flow_ledger" and led["n_cells"] == 24
    assert led["live"]["n_rows"] == 3 and led["lines"][0] == "Primary — 10:00 basket → close: n=3, too few to judge"


def test_negative_an_empty_ledger_is_ok_true_with_its_own_words(client):
    led = _strict(client.get(QA.PATH_LEDGER, headers=OWN).text)
    assert led["ok"] is True and led["recent"] == [] and led["lines"][0].endswith("n=0, too few to judge")


def test_the_new_paths_reach_the_new_handlers_not_orderflow_symbol(client, monkeypatch, _hermetic):
    from orderflow import engine
    seen = []
    monkeypatch.setattr(engine, "get_cached", lambda s: seen.append(s) or {"symbol": s})
    assert _strict(client.get(QA.PATH_READ, headers=OWN).text)["kind"] == "qqq_flow"
    assert _strict(client.get(QA.PATH_LEDGER, headers=OWN).text)["kind"] == "qqq_flow_ledger"
    assert seen == [] and _hermetic.reads == 1
    assert client.get("/orderflow/QQQ").json() == {"found": True, "symbol": "QQQ"} and seen == ["QQQ"]
    routes = [r for r in OFAPI.router.routes if getattr(r, "path", "") in PATHS]
    assert sorted(r.path for r in routes) == sorted(PATHS)
    for r in routes:
        assert [getattr(d.call, "__name__", "") for d in r.dependant.dependencies] == ["require_primary_admin"]


def test_scrub_and_dumps_refuse_nothing_non_finite():
    out = QA.dumps({"a": [1.0, float("-inf"), {"b": float("nan")}], "c": (1, 2), "d": date(2026, 12, 7)})
    assert _strict(out) == {"a": [1.0, None, {"b": None}], "c": [1, 2], "d": "2026-12-07"}


# ── the report script ────────────────────────────────────────────────────────
def test_script_default_output_equals_the_route_body(client, capsys, _hermetic):
    seed(_hermetic.coll, [mk_row(d, close=0.3) for d in market_days(4)])
    route = client.get(QA.PATH_LEDGER, headers=OWN).text
    assert REP.main([]) == 0
    assert capsys.readouterr().out.rstrip("\n") == route


@pytest.mark.parametrize("flag", ["--replay", "--probe"])
def test_negative_replay_and_probe_refuse_inside_rth(monkeypatch, capsys, _hermetic, flag):
    from scripts import gajjala_study as GS
    seen = []
    monkeypatch.setattr(GS, "refused_window", lambda now: seen.append(now) or True)
    monkeypatch.setattr(_hermetic, "run_pass", lambda **kw: pytest.fail("run_pass inside RTH"))
    monkeypatch.setattr(_hermetic, "pull_hop", lambda *a, **k: pytest.fail("pull_hop inside RTH"), raising=False)
    assert REP.main([flag, "2026-12-07"]) == 2
    assert capsys.readouterr().out.strip() == REP.REFUSED and len(seen) == 1


def test_refused_window_is_the_house_rule_at_the_edges(monkeypatch):
    from scripts import gajjala_study as GS
    for hm, want in (((9, 29), False), ((9, 30), True), ((15, 59), True), ((16, 0), False)):
        monkeypatch.setattr(REP, "_now_et", lambda hm=hm: datetime(2026, 12, 7, *hm, tzinfo=ET))
        assert REP._refused() is want is GS.refused_window(datetime(2026, 12, 7, *hm, tzinfo=ET))


def test_replay_passes_source_replay_final_and_the_20_01_clock(monkeypatch, capsys, _hermetic):
    from scripts import gajjala_study as GS
    monkeypatch.setattr(GS, "refused_window", lambda now: False)
    got = {}
    monkeypatch.setattr(_hermetic, "run_pass", lambda **kw: got.update(kw) or {"ran": True, "source": kw["source"]})
    assert REP.main(["--replay", "2026-12-04"]) == 0
    assert got == {"now": datetime(2026, 12, 4, 20, 1, tzinfo=ET), "final": True, "source": "replay"}
    assert _strict(capsys.readouterr().out) == {"ran": True, "source": "replay"}


def test_probe_times_one_hop_per_symbol_at_three_times_and_never_writes(monkeypatch, capsys, _hermetic):
    from orderflow import qqq_basket
    from scripts import gajjala_study as GS
    monkeypatch.setattr(GS, "refused_window", lambda now: False)
    asked = []
    monkeypatch.setattr(qqq_basket, "basket_for", lambda day, allow_fetch=True, today=None: asked.append(
        allow_fetch) or {"names": [{"symbol": "NVDA", "weight_pct": 5.7}]})
    hops = []
    monkeypatch.setattr(_hermetic, "pull_hop", lambda sym, day, s, e, fine=False: hops.append((sym, s, e)) or {
        "ok": True, "why": None, "trades": [1, 2], "quotes": None, "retried": False}, raising=False)
    assert REP.main(["--probe", "2026-12-07"]) == 0
    out = _strict(capsys.readouterr().out)
    assert asked == [False]
    assert hops == [(s, a, b) for a, b in (((9, 30), (9, 35)), ((12, 0), (12, 5)), ((15, 55), (16, 0)))
                    for s in ("QQQ", "NVDA")]
    assert [p["hop"] for p in out["passes"]] == ["09:30–09:35", "12:00–12:05", "15:55–16:00"]
    assert out["passes"][0]["rows"] == 4 and out["peak_rss_mb"] > 0
    assert _hermetic.coll.calls == []
    from orderflow import quotes, tape
    assert getattr(tape.fetch_windowed, "__name__", "") == "fetch_windowed"         # the counter is unwrapped after
    assert getattr(quotes.fetch_windowed, "__name__", "") == "fetch_windowed"


def test_grade_flag_runs_resolve_pending(monkeypatch, capsys):
    monkeypatch.setattr(L, "resolve_pending", lambda now=None: {"ok": True, "graded_close": 0})
    assert REP.main(["--grade"]) == 0
    assert _strict(capsys.readouterr().out) == {"ok": True, "graded_close": 0}
