"""GET /watchlist 500'd on 2026-12-25: 2 of 22 stored rows (RCAT, TE) held
research.day_change_pct = NaN and JSONResponse refuses NaN.

Two layers are pinned here:
  * the routes scrub NaN / ±inf to null (list, and the add route's echo of an
    already-stored row);
  * watchlist.research no longer PRODUCES the NaN: a NaN close is truthy, so it
    used to pass `if last_close and prev_close`.

main.py cannot be imported whole in the local venv, so the real handlers are
compiled out of its source (same way as test_scan_offloop_2026_09_30).
"""
from __future__ import annotations

import ast
import json
import math
import sys
import types
from pathlib import Path

import pytest
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from watchlist import research, store

NAN, INF = float("nan"), float("inf")
MAIN_SRC = (Path(__file__).resolve().parents[1] / "main.py").read_text()
WANTED = {"_clean_json_floats", "watchlist_list", "watchlist_add", "watchlist_refresh"}


def _row(ticker, **research_fields):
    return {"_id": "65f0", "ticker": ticker, "added_at": 1797645000, "added_via": "manual",
            "primary_ticker": None, "status": "ready", "last_refreshed_at": 1797645721,
            "research": {"name": f"{ticker} Inc", "last_price": 2.51, "market_cap": 250_000_000,
                         "competitors": ["AAA"], **research_fields}}


@pytest.fixture()
def client():
    app = FastAPI()
    ns = {"app": app, "math": math, "JSONResponse": JSONResponse, "Query": Query,
          "HTTPException": HTTPException, "BackgroundTasks": BackgroundTasks}
    body = [n for n in ast.parse(MAIN_SRC).body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in WANTED]
    assert {n.name for n in body} == WANTED
    exec(compile(ast.Module(body=body, type_ignores=[]), "main.py", "exec", dont_inherit=True), ns)
    return TestClient(app)


def _strict(resp):
    def _refuse(tok):
        raise AssertionError(f"non-JSON constant {tok}")
    assert resp.status_code == 200, resp.text
    return json.loads(resp.text, parse_constant=_refuse)


# ---- routes ---------------------------------------------------------------

@pytest.mark.parametrize("bad", [NAN, INF, -INF])
def test_list_serves_null_for_a_nonfinite_float(client, monkeypatch, bad):
    monkeypatch.setattr(store, "list_entries", lambda: [_row("RCAT", day_change_pct=bad)])
    row = _strict(client.get("/watchlist"))["rows"][0]
    assert row["research"]["day_change_pct"] is None      # null, never 0
    assert row["research"]["last_price"] == 2.51          # the rest of the row survives


def test_one_bad_row_does_not_cost_the_others(client, monkeypatch):
    good = _row("NVDA", day_change_pct=-1.25)
    monkeypatch.setattr(store, "list_entries", lambda: [_row("TE", day_change_pct=NAN), good])
    rows = _strict(client.get("/watchlist"))["rows"]
    assert [r["ticker"] for r in rows] == ["TE", "NVDA"]
    assert rows[1] == good


@pytest.mark.parametrize("value", [0.0, 3.5, -100.0, None])
def test_negative_normal_row_is_unchanged(client, monkeypatch, value):
    """A real 0.0 stays 0.0: only non-finite floats become null."""
    row = _row("MU", day_change_pct=value)
    monkeypatch.setattr(store, "list_entries", lambda: [row])
    assert _strict(client.get("/watchlist")) == {"rows": [row]}


def test_negative_empty_watchlist(client, monkeypatch):
    monkeypatch.setattr(store, "list_entries", lambda: [])
    assert _strict(client.get("/watchlist")) == {"rows": []}


@pytest.mark.parametrize("bad", [NAN, INF, -INF])
def test_re_adding_an_existing_ticker_serves_null(client, monkeypatch, bad):
    entry = _row("RCAT", day_change_pct=bad)
    monkeypatch.setattr(store, "add_entry",
                        lambda t, added_via="manual": {"ok": True, "existing": True, "entry": entry})
    out = _strict(client.post("/watchlist?ticker=RCAT"))
    assert out["existing"] is True
    assert out["entry"]["research"]["day_change_pct"] is None


def test_refresh_never_echoes_the_stored_row(client, monkeypatch):
    monkeypatch.setattr(store, "get_entry", lambda t: _row("RCAT", day_change_pct=NAN))
    monkeypatch.setattr(research, "research_ticker", lambda *a, **k: None)
    assert _strict(client.post("/watchlist/rcat/refresh")) == {"ok": True, "ticker": "RCAT"}


# ---- source: watchlist.research -------------------------------------------

class _Closes(list):
    @property
    def iloc(self):
        return self


class _Hist:
    def __init__(self, closes):
        self._c = _Closes(closes)
        self.empty = not closes

    def __len__(self):
        return len(self._c)

    def __getitem__(self, col):
        assert col == "Close"
        return self._c


def _info(monkeypatch, closes, **info):
    monkeypatch.setitem(sys.modules, "yfinance", types.ModuleType("yfinance"))
    tkr = types.SimpleNamespace(info=info, history=lambda **k: _Hist(closes))
    monkeypatch.setattr(research.symbols, "yf_ticker", lambda t: tkr)
    return research._yfinance_info("RCAT")


@pytest.mark.parametrize("closes", [
    [2.40, NAN],          # no print in the latest session
    [NAN, 2.51],          # no previous close
    [NAN, NAN],
    [2.40, INF],
    [INF, 2.51],
    [0.0, 2.51],          # a zero previous close
    [2.51],               # a single session
    [],
])
def test_day_change_is_none_without_two_real_closes(monkeypatch, closes):
    out = _info(monkeypatch, closes, regularMarketPrice=2.51)
    assert out["day_change_pct"] is None
    assert out["last_price"] == 2.51


def test_negative_two_real_closes_still_compute(monkeypatch):
    assert _info(monkeypatch, [2.0, 2.5])["day_change_pct"] == pytest.approx(25.0)
    assert _info(monkeypatch, [2.5, 2.5])["day_change_pct"] == 0.0      # a real flat day


def test_last_price_and_market_cap_never_nonfinite(monkeypatch):
    out = _info(monkeypatch, [2.40, 2.51], regularMarketPrice=NAN, marketCap=INF)
    assert out["last_price"] == 2.51 and out["market_cap"] is None
    assert _info(monkeypatch, [2.40, NAN])["last_price"] is None


def test_refresh_stores_null_not_nan(monkeypatch):
    """End to end: what research_ticker hands to the store for a NaN close."""
    saved = {}
    monkeypatch.setattr(store, "_get_db", lambda: object())
    monkeypatch.setattr(store, "set_status",
                        lambda t, status, research=None: saved.update({status: research}))
    monkeypatch.setattr(research, "_latest_sepa", lambda db, t: {})
    monkeypatch.setitem(sys.modules, "yfinance", types.ModuleType("yfinance"))
    monkeypatch.setattr(research.symbols, "yf_ticker", lambda t: types.SimpleNamespace(
        info={"longName": "Red Cat", "regularMarketPrice": 2.51},
        history=lambda **k: _Hist([2.40, NAN])))
    research.research_ticker("RCAT", expand_competitors=False)
    assert saved["ready"]["day_change_pct"] is None
    json.dumps(saved["ready"], allow_nan=False)
