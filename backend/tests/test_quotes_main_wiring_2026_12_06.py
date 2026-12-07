"""★ quotes overnight — main.py wiring (spec overnight_fix §3.1 / §4.1, 2026-12-06).

main.py cannot be imported on the host: it is read as TEXT, and the quote functions are compiled straight out of
it (decorators stripped) into a namespace of stubs — the test_quote_cache_persist_2026_11_09 pattern. No network:
every source is a stub.

Pins: the StockTwits page scrape is gone; Massive first in every phase; the StockTwits JSON only after hours /
overnight; nothing with `ok: True` and a price <= 0 is cached or returned; `/quote/{ticker}` keeps its 60 s
NEGATIVE cache (its last write takes `quote_phase.door` unconditionally); `/quotes` caches a miss never."""
from __future__ import annotations

import ast
import asyncio
import logging
import sys
import types
from datetime import datetime
from pathlib import Path

import pytest

from overnight import session as OS
from sepa import prices
from sepa import quote_phase as QP

MAIN_SRC = (Path(__file__).resolve().parents[1] / "main.py").read_text()
TREE = ast.parse(MAIN_SRC)


def _fn(name):
    return next(n for n in TREE.body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)


def _src(name) -> str:
    return ast.get_source_segment(MAIN_SRC, _fn(name))


# ── text pins ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEG_the_stocktwits_page_scrape_is_gone():
    assert "stocktwits.com/symbol" not in MAIN_SRC
    assert "_stocktwits_scrape" not in MAIN_SRC


def test_NEG_market_phase_has_no_weekday_rule_of_its_own():
    src = _src("_market_phase_et")
    assert "weekday() >= 5" not in src
    assert "quote_phase.phase()" in src
    assert 'return "regular"' in src                                   # fail-open kept


def test_massive_rows_go_through_from_massive():
    src = _src("_quotes_from_massive")
    assert "quote_phase.from_massive(" in src
    assert "bulk_live_prices(" in src
    assert 'bar.get("price")' not in src                               # NEG: the raw day close is not read here


def _calls_named(fn, pred):
    """Every Call node (source order) whose callee — or the first arg of `asyncio.to_thread` — is a Name
    matching `pred`. Comments and docstrings never count."""
    out = []
    for n in ast.walk(fn):
        if not isinstance(n, ast.Call):
            continue
        names = []
        if isinstance(n.func, ast.Name):
            names.append(n.func.id)
        names += [a.id for a in n.args if isinstance(a, ast.Name)]
        if any(pred(x) for x in names):
            out.append(n)
    return sorted(out, key=lambda c: (c.lineno, c.col_offset))


@pytest.mark.parametrize("name", ["quote_ticker", "quote_batch"])
def test_massive_precedes_every_stocktwits_call(name):
    fn = _fn(name)
    m = _calls_named(fn, lambda x: x == "_quotes_from_massive")
    st = _calls_named(fn, lambda x: x.startswith("_stocktwits_"))
    assert m and st
    assert m[0].lineno < min(c.lineno for c in st)


@pytest.mark.parametrize("name", ["quote_ticker", "quote_batch"])
def test_stocktwits_only_after_hours_or_overnight(name):
    fn = _fn(name)
    for c in _calls_named(fn, lambda x: x.startswith("_stocktwits_")):
        tests = [ast.unparse(i.test) for i in _enclosing_ifs(fn, c)]
        assert any("ph in ('afterhours', 'overnight')" in t for t in tests), tests


def test_use_fast_info_is_premarket_or_regular():
    src = _src("quote_batch")
    assert 'use_fast_info = ph in ("premarket", "regular")' in src
    assert 'phase_now == "regular"' not in src


# ── cache doors [C7] (AST) ─────────────────────────────────────────────────────────────────────────────────────
def _parents(fn):
    par = {}
    for node in ast.walk(fn):
        for ch in ast.iter_child_nodes(node):
            par[ch] = node
    return par


def _cache_writes(fn):
    """Every `_quote_cache[...] = ...` in SOURCE order (ast.walk is breadth-first)."""
    ws = [n for n in ast.walk(fn)
          if isinstance(n, ast.Assign) and any(
              isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and t.value.id == "_quote_cache"
              for t in n.targets)]
    return sorted(ws, key=lambda n: n.lineno)


def _written_name(w) -> str:
    assert isinstance(w.value, ast.Tuple)
    v = w.value.elts[1]
    assert isinstance(v, ast.Name), ast.unparse(w)
    return v.id


def _enclosing_ifs(fn, node):
    par = _parents(fn)
    out = []
    while node in par:
        node = par[node]
        if isinstance(node, ast.If):
            out.append(node)
    return out


def _is_call(node, attr) -> bool:
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == attr and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "quote_phase")


def _door_fed(fn, name) -> bool:
    return any(isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)
               and _is_call(n.value, "door") for n in ast.walk(fn))


def _servable_guarded(fn, w, name) -> bool:
    for i in _enclosing_ifs(fn, w):
        if _is_call(i.test, "servable") and isinstance(i.test.args[0], ast.Name) and i.test.args[0].id == name:
            return True
    return False


@pytest.mark.parametrize("name", ["quote_ticker", "quote_batch"])
def test_every_cache_write_passed_servable_or_came_out_of_door(name):
    fn = _fn(name)
    writes = _cache_writes(fn)
    assert len(writes) >= 2
    for w in writes:
        v = _written_name(w)
        assert _servable_guarded(fn, w, v) or _door_fed(fn, v), ast.unparse(w)


def test_quote_ticker_last_write_takes_door_unconditionally():
    fn = _fn("quote_ticker")
    last = _cache_writes(fn)[-1]
    v = _written_name(last)
    assert _door_fed(fn, v)
    assert _enclosing_ifs(fn, last) == []                              # NEG: not under any if → negative cache kept


def test_quote_batch_last_write_stays_under_an_ok_test():
    fn = _fn("quote_batch")
    last = _cache_writes(fn)[-1]
    v = _written_name(last)
    assert _door_fed(fn, v)
    tests = [ast.unparse(i.test) for i in _enclosing_ifs(fn, last)]
    assert f"{v}['ok']" in tests or f"{v}.get('ok')" in tests          # a miss is returned uncached


# ── behaviour: the functions compiled out of main.py over stubs ────────────────────────────────────────────────
class _Calls:
    def __init__(self):
        self.st_quote = []
        self.st_batch = []
        self.yf = []


def _ns(ph: str, calls: _Calls, st_quote=None, st_batch=None):
    keep = {"_market_phase_et", "_quotes_from_massive", "quote_ticker", "quote_batch"}
    body = []
    for n in TREE.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in keep:
            n2 = ast.parse(ast.get_source_segment(MAIN_SRC, n)).body[0]
            n2.decorator_list = []
            body.append(n2)

    def _st_quote(t):
        calls.st_quote.append(t)
        return st_quote(t) if st_quote else None

    def _st_batch(ts):
        calls.st_batch.append(list(ts))
        return st_batch(ts) if st_batch else {}

    ns = {"asyncio": asyncio, "log": logging.getLogger("t"), "Optional": None,
          "JSONResponse": lambda content: content, "_quote_cache": {}, "_QUOTE_TTL": 60,
          "_stocktwits_quote": _st_quote, "_stocktwits_batch": _st_batch,
          "symbols": types.SimpleNamespace(yf_ticker=lambda t: _FakeYfTicker(calls, t))}
    exec(compile(ast.Module(body=body, type_ignores=[]), "main.py", "exec"), ns)
    ns["_real_market_phase_et"] = ns["_market_phase_et"]
    ns["_market_phase_et"] = lambda: ph
    return ns


class _FakeYfTicker:
    def __init__(self, calls, t):
        calls.yf.append(("ticker", t))
        self.fast_info = {"last_price": 0.001, "previous_close": 10.0}  # rounds to 0.0 at 2 dp → ok True, 0.0


def _fake_yf(calls, download_raises=True):
    m = types.ModuleType("yfinance")

    def download(*a, **k):
        calls.yf.append(("download", a, k))
        raise RuntimeError("yf down")

    class Tickers:
        def __init__(self, s):
            calls.yf.append(("tickers", s))
            self.tickers = {t: types.SimpleNamespace(fast_info={"last_price": 0.001, "previous_close": 1.0})
                            for t in s.split()}
    m.download = download
    m.Tickers = Tickers
    return m


SUN_2247_MS = int(datetime(2026, 12, 6, 22, 47, tzinfo=OS.ET).timestamp() * 1000)
MU_ROW = {"price": 0, "change_pct": 0.0, "volume": 0, "last_trade_price": 716.3,
          "last_trade_ts_ms": SUN_2247_MS, "prev_day_close": 727.08}


@pytest.fixture
def massive(monkeypatch):
    rows = {}
    seen = []

    def fake(syms, snaps=None):
        seen.append(list(syms))
        return {s: rows[s] for s in syms if s in rows}
    monkeypatch.setattr(prices, "bulk_live_prices", fake)
    return rows, seen


@pytest.fixture
def yf(monkeypatch):
    calls = _Calls()
    monkeypatch.setitem(sys.modules, "yfinance", _fake_yf(calls))
    return calls


def run(coro):
    return asyncio.run(coro)


def test_real_market_phase_delegates_and_fails_open(monkeypatch, yf):
    ns = _ns("x", yf)
    monkeypatch.setattr(QP, "phase", lambda now=None: "overnight")
    assert ns["_real_market_phase_et"]() == "overnight"

    def boom(now=None):
        raise RuntimeError("x")
    monkeypatch.setattr(QP, "phase", boom)
    assert ns["_real_market_phase_et"]() == "regular"


def test_quote_overnight_serves_massive_last_trade_and_never_asks_stocktwits(massive, yf):
    rows, _ = massive
    rows["MU"] = MU_ROW
    ns = _ns("overnight", yf, st_quote=lambda t: {"ticker": t, "ok": True, "last_price": 652.28})
    p = run(ns["quote_ticker"]("mu"))
    assert p["last_price"] == 716.3 and p["_ext_type"] == "Overnight" and p["_source"] == "massive"
    assert yf.st_quote == [] and yf.yf == []
    assert ns["_quote_cache"]["MU"][1] is p


def test_NEG_quote_zero_everywhere_is_a_miss_and_is_negative_cached(massive, yf):
    rows, seen = massive
    rows["JEM"] = {"price": 0, "last_trade_price": 0, "prev_day_close": 1.14}
    ns = _ns("overnight", yf, st_quote=lambda t: {"ticker": t, "ok": True, "last_price": 0.0, "_source": "stocktwits"})
    p = run(ns["quote_ticker"]("JEM"))
    assert p == {"ticker": "JEM", "ok": False, "reason": "no price"}
    assert yf.st_quote == ["JEM"]                                      # tried after Massive, overnight
    assert ns["_quote_cache"]["JEM"][1] == p                           # the 60 s negative cache is kept
    n_massive, n_yf = len(seen), len(yf.yf)
    again = run(ns["quote_ticker"]("JEM"))
    assert again == p and len(seen) == n_massive and len(yf.yf) == n_yf and yf.st_quote == ["JEM"]


def test_quote_overnight_falls_to_a_servable_stocktwits_json(massive, yf):
    ns = _ns("overnight", yf, st_quote=lambda t: {"ticker": t, "ok": True, "last_price": 1.86, "_source": "stocktwits"})
    p = run(ns["quote_ticker"]("JEM"))
    assert p["last_price"] == 1.86 and p["_source"] == "stocktwits"
    assert yf.yf == []


@pytest.mark.parametrize("ph", ["premarket", "regular", "closed"])
def test_NEG_quote_outside_ah_overnight_never_asks_stocktwits(massive, yf, ph):
    ns = _ns(ph, yf, st_quote=lambda t: {"ticker": t, "ok": True, "last_price": 9.0})
    p = run(ns["quote_ticker"]("ZZZ"))
    assert yf.st_quote == []
    assert p == {"ticker": "ZZZ", "ok": False, "reason": "no price"}   # yfinance's 0.0 → door → miss
    assert not (p.get("ok") and not QP.positive(p.get("last_price")))


def test_batch_overnight_massive_then_stocktwits_then_yfinance(massive, yf):
    rows, _ = massive
    rows["MU"] = MU_ROW
    rows["ABTS"] = {"price": 0, "last_trade_price": None, "prev_day_close": 0.076}

    def st_batch(ts):
        return {"ABTS": {"ticker": "ABTS", "ok": True, "last_price": 0.0},        # 0 → a miss, goes on
                "JEM": {"ticker": "JEM", "ok": True, "last_price": 1.86}}
    ns = _ns("overnight", yf, st_batch=st_batch)
    out = run(ns["quote_batch"](["MU", "JEM", "ABTS"]))["quotes"]
    assert out["MU"]["last_price"] == 716.3 and out["MU"]["_ext_type"] == "Overnight"
    assert out["JEM"]["last_price"] == 1.86
    assert yf.st_batch == [["JEM", "ABTS"]]                            # only what Massive could not price
    assert out["ABTS"]["ok"] is False and out["ABTS"]["reason"] == "yf down"
    assert ("download",) == yf.yf[-1][:1]                              # overnight → the daily-bar path
    cache = ns["_quote_cache"]
    assert set(cache) == {"MU", "JEM"}                                 # NEG: a miss is never cached by /quotes
    for _t, (_ts, p) in cache.items():
        assert QP.servable(p)


def test_NEG_batch_never_returns_ok_with_zero(massive, yf):
    rows, _ = massive
    rows["A"] = {"price": 0, "last_trade_price": 0, "prev_day_close": 3.0}
    ns = _ns("premarket", yf, st_batch=lambda ts: {t: {"ticker": t, "ok": True, "last_price": 0.0} for t in ts})
    out = run(ns["quote_batch"](["A", "B"]))["quotes"]
    assert yf.st_batch == []                                           # premarket → no StockTwits
    assert yf.yf and yf.yf[-1][0] == "tickers"                         # premarket → fast_info (04:00–16:00 as before)
    for t in ("A", "B"):
        assert out[t]["ok"] is False and out[t]["reason"] == "no price"   # yfinance's 0 went through the door
    assert ns["_quote_cache"] == {}


def test_batch_afterhours_asks_stocktwits_and_uses_daily_bars(massive, yf):
    ns = _ns("afterhours", yf, st_batch=lambda ts: {})
    run(ns["quote_batch"](["Q"]))
    assert yf.st_batch == [["Q"]] and yf.yf[-1][0] == "download"


def test_batch_cached_entries_are_not_refetched(massive, yf):
    rows, seen = massive
    rows["MU"] = MU_ROW
    ns = _ns("overnight", yf)
    run(ns["quote_batch"](["MU"]))
    run(ns["quote_batch"](["MU"]))
    assert seen == [["MU"]]
