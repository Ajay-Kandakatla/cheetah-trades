"""🏆 Big winners — `GET /sepa/big-winners` + the store's page read (spec 3.4 / 3.6, WP-2, 2026-12-18).

An in-memory fake db stands in for Mongo (the conftest refuses a real client). The route computes nothing: every test
that reaches it also replaces the price fetch and the two engines with raisers.
"""
from __future__ import annotations

import ast
import json
import math
from datetime import date, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.test_big_winners_job_2026_12_18 import BW, ET, FakeDB          # BW: the real module, or the WP-1 stand-in
from sepa import big_winners_api as API
from sepa import big_winners_store as BWS
from sepa import symbols

BACKEND = Path(__file__).resolve().parents[1]


def payload(year=2026, winners=2, members=3, built_at=100, nan=False):
    rows = []
    for i in range(members):
        rows.append({"symbol": f"S{i}", "winner": i < winners, "state": "ok",
                     "s2": {"multiple": (float("nan") if (nan and i == 0) else 2.5 - i), "pct_last": float("inf")
                            if (nan and i == 1) else 10.0}})
    return {"state": "ok", "year": year, "asof": f"{year}-12-18", "built_at": built_at, "v": BW.REPLAY_VERSION,
            "title": f"Big winners {year}", "base": {"any": {"members": members, "x2": winners, "line": "x"}},
            "counts": {"members": members, "winners": winners, "rows": members}, "rows_scope": "all", "rows": rows}


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    BWS._VIEWS.clear()
    BWS._LIVE_FROM.clear()
    from sepa import prices, rs_rank, dual_momentum

    def refuse(*a, **k):
        raise AssertionError("the page read must not reach a provider or an engine")
    monkeypatch.setattr(prices, "_fetch", refuse)
    monkeypatch.setattr(rs_rank, "rs_ranks", refuse)
    monkeypatch.setattr(dual_momentum, "compute", refuse)
    yield
    BWS._VIEWS.clear()
    BWS._LIVE_FROM.clear()


@pytest.fixture
def db(monkeypatch):
    d = FakeDB()
    monkeypatch.setattr(BWS, "_db", lambda db=None: d if db is None else db)
    return d


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(API.router)
    return TestClient(app)


def strict(text):
    def no(c):
        raise ValueError(f"non-finite {c}")
    return json.loads(text, parse_constant=no)


# ---------------------------------------------------------------------------
# route
# ---------------------------------------------------------------------------
def test_no_doc_is_200_state_none(client, db):
    r = client.get(API.API_PATH)
    assert r.status_code == 200
    assert r.json() == {"state": "none", "text": BW.API_NONE, "years": []}


def test_a_year_with_no_doc_is_200_no_year(client, db):
    BWS.save_built(2026, payload(), db=db)
    r = client.get(API.API_PATH, params={"year": 2099})
    assert r.status_code == 200
    assert r.json() == {"state": "none", "text": BW.API_NO_YEAR.format(year=2099), "years": [2026]}


@pytest.mark.parametrize("params", [{"year": 1999}, {"year": BW.FIRST_YEAR - 1}, {"year": 2101}, {"all": 7},
                                    {"all": -1}])
def test_query_bounds_are_422(client, db, params):
    assert client.get(API.API_PATH, params=params).status_code == 422


def test_all_0_is_the_winner_rows_all_1_every_member_same_base(client, db):
    BWS.save_built(2026, payload(winners=2, members=5), db=db)
    w = client.get(API.API_PATH).json()
    a = client.get(API.API_PATH, params={"all": 1}).json()
    assert w["state"] == a["state"] == "ok"
    assert [r["symbol"] for r in w["rows"]] == ["S0", "S1"] and all(r["winner"] for r in w["rows"])
    assert w["rows_scope"] == "winners" and w["counts"]["rows"] == 2
    assert [r["symbol"] for r in a["rows"]] == ["S0", "S1", "S2", "S3", "S4"] and a["counts"]["rows"] == 5
    assert w["base"] == a["base"]
    assert w["years"] == a["years"] == [2026]
    assert "chart_live_from" in w and "chart_live_from" in a


def test_nan_and_inf_in_a_stored_payload_parse_strictly(client, db):
    BWS.save_built(2026, payload(nan=True), db=db)
    for params in ({}, {"all": 1}):
        r = client.get(API.API_PATH, params=params)
        assert r.status_code == 200
        body = strict(r.text)
        assert body["rows"][0]["s2"]["multiple"] is None
        assert body["rows"][1]["s2"]["pct_last"] is None


def test_mongo_down_is_state_none_not_500(client, monkeypatch):
    monkeypatch.setattr(BWS, "_db", lambda db=None: None)
    r = client.get(API.API_PATH)
    assert r.status_code == 200 and r.json()["state"] == "none" and r.json()["text"] == BW.API_NONE


def test_a_read_fault_is_state_none_not_500(client, monkeypatch):
    class Broken(FakeDB):
        def __getitem__(self, name):
            raise RuntimeError("socket closed")
    d = Broken()
    monkeypatch.setattr(BWS, "_db", lambda db=None: d)
    r = client.get(API.API_PATH)
    assert r.status_code == 200 and r.json()["state"] == "none"


def test_the_route_calls_no_provider_and_no_engine(client, db):
    BWS.save_built(2026, payload(), db=db)
    r = client.get(API.API_PATH, params={"all": 1})
    assert r.status_code == 200 and r.json()["state"] == "ok"            # the autouse raisers did not fire


def test_main_includes_the_router():
    src = (BACKEND / "main.py").read_text()
    tree = ast.parse(src)
    imported = [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module == "sepa.big_winners_api"
                and any(a.name == "router" and a.asname == "big_winners_router" for a in n.names)]
    included = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "include_router"
                and n.args and getattr(n.args[0], "id", "") == "big_winners_router"]
    assert len(imported) == 1 and len(included) == 1
    assert API.API_PATH in [getattr(r, "path", None) for r in API.router.routes]
    assert API.API_PATH == "/sepa/big-winners"


# ---------------------------------------------------------------------------
# landing [C7]
# ---------------------------------------------------------------------------
def test_landing_stays_on_the_year_with_a_winner(client, db):
    BWS.save_built(2026, payload(2026, winners=134, members=200, built_at=1), db=db)
    BWS.save_built(2027, payload(2027, winners=0, members=4, built_at=2), db=db)
    body = client.get(API.API_PATH).json()
    assert body["year"] == 2026 and body["years"] == [2026, 2027]
    assert client.get(API.API_PATH, params={"year": 2027}).json()["year"] == 2027


def test_landing_moves_when_the_new_year_has_a_winner(db):
    BWS.save_built(2026, payload(2026, winners=134, built_at=1), db=db)
    BWS.save_built(2027, payload(2027, winners=1, built_at=2), db=db)
    assert BWS.landing_year(db=db) == 2027
    assert BWS.served(None, False, db=db)["year"] == 2027


def test_landing_with_no_winner_anywhere_is_the_newest(db):
    BWS.save_built(2026, payload(2026, winners=0, built_at=1), db=db)
    BWS.save_built(2027, payload(2027, winners=0, built_at=2), db=db)
    db.log.clear()
    assert BWS.landing_year(db=db) == 2027
    assert [e for e in db.log if e[0] != "getitem"] == [("find", BWS.COLL_BUILT)]      # ONE projection read decides


def test_landing_with_no_doc_is_none(db):
    assert BWS.landing_year(db=db) is None and BWS.years(db=db) == []


# ---------------------------------------------------------------------------
# memo
# ---------------------------------------------------------------------------
def test_an_unchanged_built_at_reads_only_the_projection(db):
    BWS.save_built(2026, payload(built_at=100), db=db)
    db.log.clear()
    first = BWS.served(None, False, db=db)
    assert first["state"] == "ok"
    assert [e for e in db.log if e[0] != "getitem"] == [("find", BWS.COLL_BUILT), ("find_one", BWS.COLL_BUILT)]
    db.log.clear()
    again = BWS.served(None, True, db=db)
    assert [e for e in db.log if e[0] != "getitem"] == [("find", BWS.COLL_BUILT)]
    assert again["counts"]["rows"] == 3 and again["rows_scope"] == "all"
    BWS.save_built(2026, payload(built_at=200, winners=1), db=db)            # a rebuild moves built_at
    db.log.clear()
    moved = BWS.served(None, False, db=db)
    assert ("find_one", BWS.COLL_BUILT) in db.log and moved["counts"]["winners"] == 1


def test_a_served_answer_does_not_mutate_the_memo(db):
    BWS.save_built(2026, payload(), db=db)
    a = BWS.served(None, False, db=db)
    a["years"] = "x"
    b = BWS.served(None, False, db=db)
    assert b["years"] == [2026]


# ---------------------------------------------------------------------------
# chart window [C9] + class-share spelling
# ---------------------------------------------------------------------------
def test_chart_live_from_is_the_bars_routes_window(db):
    from chart_maps import tvc_bars
    BWS.save_built(2026, payload(), db=db)
    now = datetime(2026, 12, 18, 21, 40, tzinfo=ET)
    body = BWS.served(None, False, db=db, now=now)
    assert body["chart_live_from"] == tvc_bars.live_from("1D", date(2026, 12, 18)).isoformat()
    naive = BWS.served(None, False, db=db, now=datetime(2026, 12, 19, 0, 30))
    assert naive["chart_live_from"] == tvc_bars.live_from("1D", date(2026, 12, 19)).isoformat()


def test_a_calendar_fault_is_chart_live_from_none_still_200(client, db, monkeypatch):
    from chart_maps import tvc_bars

    def fault(*a, **k):
        raise RuntimeError("calendar")
    monkeypatch.setattr(tvc_bars, "live_from", fault)
    BWS.save_built(2026, payload(), db=db)
    r = client.get(API.API_PATH)
    assert r.status_code == 200 and r.json()["state"] == "ok" and r.json()["chart_live_from"] is None


@pytest.mark.parametrize("s", ["BF-B", "BH-A", "HEI-A", "MOG-A", "UHAL-B"])
def test_class_share_spellings_reach_the_bars_route(s):
    from chart_maps.gajjala_watch import store as WS
    n = WS.normalize(s)
    assert n is not None
    assert "." in symbols.for_massive(symbols.resolve(n))
