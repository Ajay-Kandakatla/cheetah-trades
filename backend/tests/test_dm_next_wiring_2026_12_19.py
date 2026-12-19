"""⏭️ Next in line (2026-12-19, Ajay: "for 2 Yes") — the wiring: the widened ONE engine call in
`dual_momentum_tab.build`, the block on the board payload, the fenced after-scan hook.

The list rides `dual_momentum_board.next_in_line` (ready state only), is disjoint from the tiles, and
changes nothing else on the board: no tile, count, header, filter, sort or note moves. Fixtures are the
sibling file's (`tests.test_dual_momentum_tab`). Positive AND negative.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from chart_maps import board as B
from chart_maps import dm_next as DN
from chart_maps import dm_next_store as DNS
from chart_maps import dual_momentum_tab as DMT
from sepa import context_refresh as MC
from sepa import dual_momentum as DM
from sepa import prices
from tests.test_dual_momentum_tab import (NOW, _clean_memo, _pick, _result, _snap,  # noqa: F401
                                          dm_board, scan_file)

BACKEND = Path(__file__).resolve().parents[1]
STREAK = {"available": True, "reason": None, "sessions": {}, "capped": [], "asof": "2026-09-28",
          "since": "2026-09-24"}


def _picks(n, **kw):
    return [_pick(f"S{i:03d}", i, **kw) for i in range(1, n + 1)]


@pytest.fixture
def streak_spy(monkeypatch):
    calls = []

    def fake(syms, lo, hi):
        calls.append((list(syms), lo, hi))
        return dict(STREAK, sessions={s: 2 for s in syms})

    monkeypatch.setattr(DMT, "_next_streak", fake)
    return calls


@pytest.fixture
def frozen_clock(monkeypatch):
    monkeypatch.setattr(DMT, "time", SimpleNamespace(time=lambda: 1759150000.0))


def _seed(dm_board, picks, rows=None):
    snaps = {p["symbol"]: _snap(100.0) for p in picks}
    dm_board["seed"](picks, {}, snaps, rows=rows)


def _board(**kw):
    args = dict(tab="dual_momentum", limit=80, min_tier="any")
    args.update(kw)
    return B.board(**args)


# ── build ────────────────────────────────────────────────────────────────────────────────────────────
def test_build_one_call_widened_and_sliced():
    calls, scalls = [], []

    def compute(**kw):
        calls.append(kw)
        return _result(_picks(300))

    def streak(syms, lo, hi):
        scalls.append((list(syms), lo, hi))
        return dict(STREAK)

    scan = {"all_results": [{"symbol": f"S{i:03d}"} for i in range(1, 301)]}
    e = DMT.build(80, compute_fn=compute, scan_fn=lambda: scan, streak_fn=streak)
    assert calls == [{"top_n": 240}]
    assert [p["rank"] for p in e["picks"]] == list(range(1, 81))
    assert [p["rank"] for p in e["next"]] == list(range(81, 241))
    assert set(e["scan_rows"]) <= {p["symbol"] for p in e["picks"]}
    assert scalls == [([f"S{i:03d}" for i in range(81, 241)], 80, 240)]
    assert e["next_streak"] == STREAK and isinstance(e["next_read_ms"], float)


def test_NEG_build_no_band_and_raising_streak():
    scalls = []
    e = DMT.build(80, compute_fn=lambda **k: _result(_picks(80)), scan_fn=lambda: {},
                  streak_fn=lambda *a: scalls.append(a))
    assert e["next"] == [] and e["next_streak"] is None and scalls == []
    assert len(e["picks"]) == 80

    def boom(*a):
        raise RuntimeError("ledger down")

    e = DMT.build(80, compute_fn=lambda **k: _result(_picks(90)), scan_fn=lambda: {}, streak_fn=boom)
    assert len(e["picks"]) == 80 and len(e["next"]) == 10 and e["next_streak"] is None


# ── the board ────────────────────────────────────────────────────────────────────────────────────────
def test_board_carries_the_block_disjoint_from_the_tiles(dm_board, streak_spy):
    _seed(dm_board, _picks(100))
    out = _board()
    nxt = out["dual_momentum_board"]["next_in_line"]
    assert [r["rank"] for r in nxt["rows"]] == list(range(81, 101))
    assert sorted(t["dual_momentum"]["rank"] for t in out["tiles"]) == list(range(1, 81))
    assert not {r["symbol"] for r in nxt["rows"]} & {t["symbol"] for t in out["tiles"]}
    pool = {f"S{i:03d}" for i in range(1, 81)}
    assert all(set(c) <= pool for c in dm_board["snap_calls"]) and dm_board["snap_calls"]
    assert all(set(c) <= pool for c in dm_board["store_calls"]) and dm_board["store_calls"]
    assert all(r["sessions_text"] == "2" for r in nxt["rows"])
    assert nxt["rows"][0]["href"] == B._href("S081")
    assert out["dual_momentum_board"]["pool"] == 80
    json.dumps(out, allow_nan=False)


def test_NEG_board_no_band_and_other_states(dm_board, streak_spy, monkeypatch, tmp_path):
    _seed(dm_board, _picks(80))
    blk = _board()["dual_momentum_board"]
    assert "next_in_line" in blk and blk["next_in_line"] is None
    assert streak_spy == []
    for b in (DMT.warming_block(), DMT.no_scan_block(), DMT.error_block("x")):
        assert "next_in_line" in b and b["next_in_line"] is None
    DMT._memo.clear()
    assert _board()["dual_momentum_board"]["next_in_line"] is None           # warming
    _seed(dm_board, _picks(100))
    monkeypatch.setattr(DN, "verdict", lambda path=None: None)
    out = _board()
    assert out["dual_momentum_board"]["next_in_line"] is None
    assert len(DMT._memo["entry"]["next"]) == 20                           # ranks 81+ were there


def _same_rows(n):
    return [dict(p) for p in _picks(n)]


def _strip(out):
    o = copy.deepcopy(out)
    o["dual_momentum_board"].pop("next_in_line")
    return o


def test_NEG_changes_nothing_else(dm_board, streak_spy, frozen_clock):
    rows = _same_rows(100)
    _seed(dm_board, _picks(80), rows=rows)
    a = _board()
    _seed(dm_board, _picks(100), rows=rows)
    b = _board()
    assert a["dual_momentum_board"]["next_in_line"] is None
    assert b["dual_momentum_board"]["next_in_line"] is not None
    for k in ("tiles", "note", "sorts"):
        assert json.dumps(a.get(k), sort_keys=True) == json.dumps(b.get(k), sort_keys=True), k
    for k in ("counts", "header", "filters", "eligible", "pool"):
        assert a["dual_momentum_board"][k] == b["dual_momentum_board"][k], k
    assert json.dumps(_strip(a), sort_keys=True, default=str) == \
        json.dumps(_strip(b), sort_keys=True, default=str)


def test_NEG_views_never_touch_the_block(dm_board, streak_spy, monkeypatch):
    monkeypatch.setattr(DMT, "market_caps", lambda syms, **k: {s: None for s in syms})
    _seed(dm_board, _picks(100))
    base = _board()["dual_momentum_board"]["next_in_line"]
    assert base is not None
    for kw in ({"dm": "amd"}, {"dm": "amd,zone", "dm_mode": "all"}, {"sort": "nearest_demand"},
               {"sort": "market_cap"}, {"themes_first": True}, {"limit": 24}):
        assert _board(**kw)["dual_momentum_board"]["next_in_line"] == base, kw


def test_NEG_nan_never_reaches_json(dm_board, streak_spy):
    picks = _picks(81)
    picks[80].update(return_12m=float("nan"), score=float("inf"))
    _seed(dm_board, picks)
    out = _board()
    json.dumps(out, allow_nan=False)
    row = out["dual_momentum_board"]["next_in_line"]["rows"][0]
    assert row["return_12m"] is None and row["return_12m_text"] == "—"


def test_NEG_memo_isolation(dm_board, streak_spy):
    _seed(dm_board, _picks(100))
    out = _board()
    snap = json.dumps(DMT._memo["entry"], sort_keys=True, default=str)
    nxt = out["dual_momentum_board"]["next_in_line"]
    nxt["rows"][0]["symbol"] = "TAMPERED"
    nxt["rows"][0]["rank"] = 999
    nxt["lines"].append("tampered")
    assert json.dumps(DMT._memo["entry"], sort_keys=True, default=str) == snap
    again = _board()["dual_momentum_board"]["next_in_line"]
    assert again["rows"][0]["symbol"] == "S081" and len(again["lines"]) == 4


# ── the hook ─────────────────────────────────────────────────────────────────────────────────────────
SUMMARY = {"ok": True, "parts": {}}


def test_hook_source_order():
    src = (BACKEND / "sepa" / "context_refresh.py").read_text(encoding="utf-8")
    body = src[src.index("def after_scan("):]
    i_lt, i_dm, i_ret = (body.index("_long_term_hook(kind)"), body.index("_dm_next_hook(kind)"),
                         body.index("return s"))
    assert i_lt < i_dm < i_ret
    assert "PARTS = (\"vix\", \"iv\", \"rotation\")" in src


def test_NEG_hook_raising_is_swallowed(monkeypatch):
    monkeypatch.setattr(MC, "refresh_all", lambda **kw: SUMMARY)
    monkeypatch.setattr(MC, "_long_term_hook", lambda kind: None)

    def boom(kind, **k):
        raise RuntimeError("ledger exploded")

    monkeypatch.setattr(DNS, "record_after_scan", boom)
    assert MC.after_scan("fast-scan") is SUMMARY


def test_hook_calls_the_store_with_the_kind(monkeypatch):
    monkeypatch.setattr(MC, "refresh_all", lambda **kw: SUMMARY)
    monkeypatch.setattr(MC, "_long_term_hook", lambda kind: None)
    seen = []
    monkeypatch.setattr(DNS, "record_after_scan",
                        lambda kind, **k: seen.append(kind) or {"n": 1, "session": "x"})
    assert MC.after_scan("fast-scan") is SUMMARY and seen == ["fast-scan"]


def test_NEG_hook_with_mongo_refused_never_calls_the_engine(monkeypatch):
    monkeypatch.setattr(MC, "refresh_all", lambda **kw: SUMMARY)
    monkeypatch.setattr(MC, "_long_term_hook", lambda kind: None)
    monkeypatch.setattr(prices, "_get_mongo", lambda: None)
    calls = []
    monkeypatch.setattr(DM, "compute", lambda **kw: calls.append(kw) or {})
    assert MC.after_scan("fast-scan") is SUMMARY
    assert calls == []
