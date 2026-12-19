"""🏆 Big winners (2026-12-18) — the two keyword-only engine seams (spec 3.1).

`rs_rank.rs_ranks(..., frame_fn=)` and `dual_momentum.compute(..., scan=, frame_fn=)` let the Big-winners replay hand
each session's as-of frames to the scan's own engines. The DEFAULT path (no new kwarg) must stay today's statements:
the one-argument `_score_one` fakes of the existing RS tests are the tripwire, and the live loaders are still the ones
called. No network, no Mongo, no clock.

  cd backend && .venv/bin/python -m pytest tests/test_big_winners_seams_2026_12_18.py -q -p no:cacheprovider
"""
import inspect
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sepa import dual_momentum as DM  # noqa: E402
from sepa import rs_rank  # noqa: E402


def _frame(start, drift, seed, n=300):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2025-01-02", periods=n)
    c = start * np.exp(np.cumsum(drift + 0.01 * rng.standard_normal(n)))
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame({"open": o, "high": np.maximum(o, c) * 1.01, "low": np.minimum(o, c) * 0.99, "close": c,
                         "volume": np.full(n, 2e6)}, index=idx)


FRAMES = {"SPY": _frame(500, 0.0004, 1), "AAA": _frame(20, 0.004, 2), "BBB": _frame(30, 0.002, 3),
          "CCC": _frame(50, -0.001, 4), "DDD": _frame(40, 0.001, 5), "SHORT": _frame(10, 0.003, 6, n=20)}


def _raiser(*a, **k):
    raise AssertionError("must not be called on this path")


# ── rs_rank ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_default_path_still_takes_a_one_argument_score_one(monkeypatch):
    scores = {"A": 1.0, "B": 2.0, "C": 3.0}
    monkeypatch.setattr(rs_rank, "_score_one", lambda s: (s, scores[s]))   # ONE argument — the existing-test contract
    out = rs_rank.rs_ranks(list(scores))
    assert out["C"] > out["B"] > out["A"]


def test_frame_fn_never_calls_load_prices_and_equals_default(monkeypatch):
    syms = ["AAA", "BBB", "CCC", "DDD", "SHORT"]
    monkeypatch.setattr(rs_rank, "load_prices", lambda s, *a, **k: FRAMES.get(s))
    default = rs_rank.rs_ranks(syms)
    monkeypatch.setattr(rs_rank, "load_prices", _raiser)
    monkeypatch.setattr(rs_rank, "_score_one", _raiser)
    seam = rs_rank.rs_ranks(syms, frame_fn=FRAMES.get)
    assert seam == default
    assert "SHORT" not in seam                      # < 253 bars -> unrankable, omitted as today
    assert len(seam) == 4


def test_frame_fn_fault_is_an_omission_not_a_crash():
    def bad(s):
        if s == "BBB":
            raise RuntimeError("boom")
        return FRAMES.get(s)
    out = rs_rank.rs_ranks(["AAA", "BBB", "CCC"], frame_fn=bad)
    assert set(out) == {"AAA", "CCC"}
    assert rs_rank._score_frame("BBB", bad) == ("BBB", None)
    assert rs_rank._score_frame("ZZZ", FRAMES.get) == ("ZZZ", None)   # None frame -> None score


def test_rs_ranks_frame_fn_is_keyword_only():
    p = inspect.signature(rs_rank.rs_ranks).parameters["frame_fn"]
    assert p.kind is inspect.Parameter.KEYWORD_ONLY and p.default is None


def test_rs_rank_default_statement_is_unchanged():
    src = inspect.getsource(rs_rank.rs_ranks)
    assert "ex.submit(_score_one, s)" in src
    assert "ex.submit(_score_frame, s, frame_fn)" in src
    assert "def _score_one(symbol: str)" in inspect.getsource(rs_rank._score_one)


# ── dual_momentum.compute ─────────────────────────────────────────────────────────────────────────────────────────
SCAN = {"all_results": [{"symbol": s, "name": s, "rs_rank": 80} for s in ("AAA", "BBB", "CCC", "DDD", "SHORT")],
        "generated_at": 123}


def _strip(res):
    return {k: v for k, v in res.items() if k not in ("generated_at", "generated_at_iso", "duration_sec")}


def test_compute_default_reads_the_live_loaders_and_equals_the_seam(monkeypatch):
    calls = {"latest": 0, "prices": []}

    def latest():
        calls["latest"] += 1
        return SCAN

    def load(sym, *a, **k):
        calls["prices"].append(sym)
        return FRAMES.get(sym)

    monkeypatch.setattr(DM.sepa_scanner, "load_latest", latest)
    monkeypatch.setattr(DM.prices, "load_prices", load)
    default = DM.compute(top_n=3)
    assert calls["latest"] == 1
    assert calls["prices"][0] == "SPY" and sorted(calls["prices"][1:]) == sorted(r["symbol"] for r in SCAN["all_results"])

    monkeypatch.setattr(DM.sepa_scanner, "load_latest", _raiser)
    monkeypatch.setattr(DM.prices, "load_prices", _raiser)
    monkeypatch.setattr(DM.company_names, "name_for", _raiser)
    seam = DM.compute(top_n=3, scan=SCAN, frame_fn=FRAMES.get)
    assert _strip(seam) == _strip(default)
    assert [p["symbol"] for p in seam["picks"]] == [p["symbol"] for p in default["picks"]]
    assert seam["picks"] and len(seam["picks"]) <= 3


def test_compute_positional_caller_unchanged(monkeypatch):
    monkeypatch.setattr(DM.sepa_scanner, "load_latest", lambda: SCAN)
    monkeypatch.setattr(DM.prices, "load_prices", lambda s, *a, **k: FRAMES.get(s))
    res = DM.compute(3, 252, 0)                      # main.py calls it positionally
    assert len(res["picks"]) <= 3 and res["universe_size"] == 4
    with pytest.raises(TypeError):
        DM.compute(3, 252, 0, SCAN)                 # the new parameters are keyword-only


def test_compute_seam_never_touches_names_or_loaders(monkeypatch):
    monkeypatch.setattr(DM.sepa_scanner, "load_latest", _raiser)
    monkeypatch.setattr(DM.prices, "load_prices", _raiser)
    monkeypatch.setattr(DM, "_benchmark_return", _raiser)
    monkeypatch.setattr(DM.company_names, "name_for", _raiser)
    res = DM.compute(top_n=80, scan=SCAN, frame_fn=FRAMES.get)
    assert res["regime"]["spy_return_12m"] == DM._return_pct(FRAMES["SPY"], 252)
    assert {r["symbol"] for r in res["rows"]} == {"AAA", "BBB", "CCC", "DDD"}   # SHORT: < 30 bars, skipped


def test_compute_empty_scan_is_no_scan_not_a_crash(monkeypatch):
    monkeypatch.setattr(DM.sepa_scanner, "load_latest", _raiser)   # a given scan is never replaced by the live one
    res = DM.compute(top_n=5, scan={}, frame_fn=_raiser)
    assert res["error"] == "no_scan" and res["picks"] == [] and res["rows"] == []


def test_compute_frame_fn_none_skips_the_row(monkeypatch):
    monkeypatch.setattr(DM.prices, "load_prices", _raiser)
    ff = lambda s: None if s == "AAA" else FRAMES.get(s)             # noqa: E731
    res = DM.compute(top_n=80, scan=SCAN, frame_fn=ff)
    syms = {r["symbol"] for r in res["rows"]}
    assert "AAA" not in syms and "BBB" in syms


def test_compute_no_spy_frame_is_no_regime_not_a_crash():
    ff = lambda s: None if s == "SPY" else FRAMES.get(s)             # noqa: E731
    res = DM.compute(top_n=80, scan=SCAN, frame_fn=ff)
    assert res["regime"]["spy_return_12m"] is None and res["regime"]["risk_on"] is False
    assert res["rows"]


def test_compute_kwargs_are_keyword_only_and_default_none():
    ps = inspect.signature(DM.compute).parameters
    for k in ("scan", "frame_fn"):
        assert ps[k].kind is inspect.Parameter.KEYWORD_ONLY and ps[k].default is None


def test_compute_default_statements_are_unchanged():
    src = inspect.getsource(DM.compute)
    for stmt in ('latest = sepa_scanner.load_latest() or {}', 'spy_12m = _benchmark_return("SPY", gate_lookback_days)',
                 'df = prices.load_prices(sym)', 'if df is None or len(df) < 30:',
                 'eligible.sort(key=lambda r: -(r["score"] or r["return_gate"] or 0))'):
        assert stmt in src, stmt
    assert "prices.load_prices(symbol)" in inspect.getsource(DM._benchmark_return)
