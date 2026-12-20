"""📝 Surge and breakout notes (2026-12-20) — the wiring, WP be-chart tests 33-40.

The guarded `surge_fn` step in `dual_momentum_tab.build`, the attach after `_finish` in
`board.dual_momentum_tiles` (dict copies off the memo, never a read on the request), and
`dual_momentum_board.surge_notes`. Fixtures are the DM tab file's (`tests.test_dual_momentum_tab`).
Positive AND negative.
"""
from __future__ import annotations

import json

import pytest

from chart_maps import board as B
from chart_maps import card_charts as CC
from chart_maps import dm_surges as DS
from chart_maps import dual_momentum_tab as DMT
from tests.test_dual_momentum_tab import (NOW, _clean_memo, _pick, _result, _snap,  # noqa: F401
                                          dm_board, scan_file)

BAR_DAY = "2026-09-28"           # the board fixture's ONE bar


def _picks(n):
    return [_pick(f"S{i:03d}", i) for i in range(1, n + 1)]


def _run(date=BAR_DAY, mark=BAR_DAY):
    return {"date": date, "high_date": date, "pct": 25.0, "sessions": 3, "open": True,
            "label": "+25%/3d", "word": "", "theme_note": "", "start_kind": None,
            "head": f"+25.0% in 3 sessions · {date} → {date} · 10.00 → 12.50 · still at its high",
            "start_line": f"At the start ({date} to {date}): no tagged cause — nothing dated on file.",
            "during_line": "Later inside the surge (to x): 1 dated on file.",
            "items": [{"role": "during", "kind": "earnings", "date": date, "text": "earnings report",
                       "url": None, "mark": mark, "word": "earnings"}],
            "items_more": {"start": 0, "during": 0, "after": 0}, "group_line": "",
            "gaps_line": "Not covered at the start — none for this name: medical"}


def _notes(syms):
    return {"as_of": BAR_DAY, "lookback_bars": DS.LOOKBACK,
            "by_sym": {s: {"runs": [_run()], "breakouts": [{"date": BAR_DAY, "text": "breakout"}],
                           "bars": 300, "as_of": BAR_DAY} for s in syms},
            "sources": [{"key": "earnings", "label": "earnings", "available": True, "names": 1,
                         "first_median": BAR_DAY, "last": BAR_DAY}],
            "counts": {"names": len(syms), "surges": len(syms), "start_word": 0,
                       "later_only": len(syms), "no_word": 0, "breakouts": len(syms)}, "build_ms": 1.0}


@pytest.fixture
def notes_for(monkeypatch):
    """`_surge_notes` returns notes for the given names (None = the step answers None)."""
    state = {"syms": None, "calls": []}

    def fake(syms):
        state["calls"].append(list(syms))
        if state["syms"] is None:
            return None
        return _notes([s for s in syms if s in state["syms"]])

    monkeypatch.setattr(DMT, "_surge_notes", fake)
    return state


def _seed(dm_board, n=5):
    picks = _picks(n)
    dm_board["seed"](picks, {}, {p["symbol"]: _snap(100.0) for p in picks})


def _board(**kw):
    args = dict(tab="dual_momentum", limit=80, min_tier="any")
    args.update(kw)
    return B.board(**args)


# ── 33-34: the build step ────────────────────────────────────────────────────────────────────────────
def test_33_build_calls_surge_fn_once_with_the_top_symbols_only():
    calls = []
    sentinel = {"by_sym": {}, "marker": "x"}

    def spy(syms):
        calls.append(list(syms))
        return sentinel

    e = DMT.build(80, compute_fn=lambda **k: _result(_picks(100)), scan_fn=lambda: {},
                  streak_fn=lambda *a: None, surge_fn=spy)
    assert calls == [[f"S{i:03d}" for i in range(1, 81)]]
    assert e["surges"] is sentinel and isinstance(e["surge_read_ms"], float)


def test_34_NEG_a_raising_surge_fn_never_fails_the_build():
    def boom(syms):
        raise RuntimeError("notes exploded")

    e = DMT.build(80, compute_fn=lambda **k: _result(_picks(10)), scan_fn=lambda: {}, surge_fn=boom)
    assert e["surges"] is None and len(e["picks"]) == 10 and isinstance(e["surge_read_ms"], float)


# ── 35-40: the board ─────────────────────────────────────────────────────────────────────────────────
def test_35_a_name_with_notes_gets_its_block_and_markers_one_without_gets_nothing(dm_board, notes_for):
    notes_for["syms"] = {"S001", "S003"}
    _seed(dm_board)
    out = _board()
    by = {t["symbol"]: t for t in out["tiles"]}
    for s in ("S001", "S003"):
        blk = by[s]["dm_surges"]
        assert blk["runs"][0]["in_window"] is True and blk["caveat"] == DS.CAVEAT
        assert by[s]["markers"] == [{"date": BAR_DAY, "kind": DS.SURGE_KIND},
                                    {"date": BAR_DAY, "kind": DS.EVENT_KIND},
                                    {"date": BAR_DAY, "kind": DS.BREAKOUT_KIND}]
    for s in ("S002", "S004", "S005"):
        assert "dm_surges" not in by[s] and by[s]["markers"] == []


def test_36_NEG_order_matched_and_counts_never_move(dm_board, notes_for, monkeypatch):
    monkeypatch.setattr(DMT, "market_caps", lambda syms, **k: {s: float(len(s)) for s in syms})
    views = ({}, {"sort": "nearest_demand"}, {"sort": "market_cap"}, {"sort": "market_cap_asc"},
             {"themes_first": True}, {"limit": 3}, {"dm": "amd"})
    seen = {}
    for with_notes in (False, True):
        notes_for["syms"] = {"S002", "S004"} if with_notes else None
        _seed(dm_board)
        for i, kw in enumerate(views):
            out = _board(**kw)
            seen.setdefault(i, []).append(([t["symbol"] for t in out["tiles"]], out.get("matched"),
                                           out["dual_momentum_board"]["counts"]))
    for i, (a, b) in seen.items():
        assert a == b, views[i]


def test_37_NEG_the_memo_notes_are_never_mutated_and_never_rebuilt_on_a_request(
        dm_board, notes_for, monkeypatch):
    notes_for["syms"] = {"S001", "S002"}
    _seed(dm_board)
    calls = []
    monkeypatch.setattr(DS, "build", lambda *a, **k: calls.append(a) or {})
    before = json.dumps(DMT._memo["entry"]["surges"], sort_keys=True)
    n_calls = len(notes_for["calls"])
    a = _board()
    t = next(x for x in a["tiles"] if x.get("dm_surges"))
    t["dm_surges"]["runs"][0]["items"][0]["text"] = "TAMPERED"
    t["dm_surges"]["runs"][0]["head"] = "TAMPERED"
    t["markers"].append({"date": "x", "kind": "y"})
    a["dual_momentum_board"]["surge_notes"]["counts"]["surges"] = 999
    a["dual_momentum_board"]["surge_notes"]["sources"][0]["names"] = 999
    b = _board()
    assert json.dumps(DMT._memo["entry"]["surges"], sort_keys=True) == before
    assert calls == [] and len(notes_for["calls"]) == n_calls
    tb = next(x for x in b["tiles"] if x.get("dm_surges"))
    assert tb["dm_surges"]["runs"][0]["items"][0]["text"] == "earnings report"
    assert len(tb["markers"]) == 3
    assert b["dual_momentum_board"]["surge_notes"]["counts"]["surges"] == 2


def test_38_NEG_a_raising_tile_block_still_serves_the_board(dm_board, notes_for, monkeypatch):
    notes_for["syms"] = {"S001", "S002", "S003"}
    _seed(dm_board)
    real = DS.tile_block
    n = {"i": 0}

    def flaky(*a, **k):
        n["i"] += 1
        if n["i"] == 2:
            raise RuntimeError("tile block exploded")
        return real(*a, **k)

    monkeypatch.setattr(DS, "tile_block", flaky)
    out = _board()
    assert len(out["tiles"]) == 5
    assert all("dm_surges" not in t and t["markers"] == [] for t in out["tiles"])
    json.dumps(out, allow_nan=False)


def test_39_surge_notes_on_the_board_block_only_when_notes_exist(dm_board, notes_for):
    notes_for["syms"] = {"S001"}
    _seed(dm_board)
    sn = _board()["dual_momentum_board"]["surge_notes"]
    assert sn["headline"].startswith(DS.MARK) and sn["lines"] == DS.rules_lines()
    assert sn["counts"]["surges"] == 1 and sn["as_of"] == BAR_DAY
    notes_for["syms"] = None
    _seed(dm_board)
    blk = _board()["dual_momentum_board"]
    assert "surge_notes" in blk and blk["surge_notes"] is None
    for b in (DMT.warming_block(), DMT.no_scan_block(), DMT.error_block("x")):
        assert "surge_notes" in b and b["surge_notes"] is None
    DMT._memo.clear()
    assert _board()["dual_momentum_board"]["surge_notes"] is None              # warming


def test_40_NEG_json_safe_and_the_card_charts_never_carry_the_block(dm_board, notes_for):
    notes_for["syms"] = {"S001", "S002", "S003", "S004", "S005"}
    _seed(dm_board)
    out = _board()
    json.dumps(out, allow_nan=False)
    assert "dm_surges" not in CC.TILE_KEYS


def test_40b_the_attach_sits_after_finish_in_the_builder():
    import inspect
    src = inspect.getsource(B.dual_momentum_tiles)
    i_finish = src.index("_finish(tiles, limit")
    i_attach = src.index("_attach_dm_surges(out, surge_notes)")
    assert i_finish < i_attach
    assert 'if k != "surges"' in src


# ── REFIX 2026-12-20: the attach tells `tile_block` how many bars the tile draws ─────────────────────
def _tile(sym, n, first="2025-12-26"):
    import pandas as pd
    days = [d.strftime("%Y-%m-%d") for d in pd.bdate_range(first, periods=n)]
    return {"symbol": sym, "bars": [{"t": d} for d in days], "markers": []}


def _left_run(first_bar):
    import pandas as pd
    base = (pd.Timestamp(first_bar) - pd.offsets.BDay(1)).strftime("%Y-%m-%d")
    return {**_run(date=base, mark=base), "high_date": first_bar}


def test_41_attach_passes_the_drawn_bar_count(monkeypatch):
    seen = []
    real = DS.tile_block

    def spy(*a, **k):
        seen.append(k.get("drawn_bars"))
        return real(*a, **k)

    monkeypatch.setattr(DS, "tile_block", spy)
    tiles = [_tile("A", DS.LOOKBACK), _tile("B", 63)]
    notes = {"by_sym": {s: {"runs": [_left_run(t["bars"][0]["t"])], "breakouts": [], "bars": 300,
                            "as_of": t["bars"][-1]["t"]} for s, t in zip("AB", tiles)}}
    B._attach_dm_surges(tiles, notes)
    assert seen == [DS.LOOKBACK, 63]
    a, b = (t["dm_surges"]["window_note"] for t in tiles)
    assert a.startswith("1 surge began before this chart's first bar") and "Window:" not in a
    assert b.endswith(". Window: 1 year draws them.")
    assert tiles[0]["markers"] == [] and tiles[1]["markers"] == []


def test_41b_NEG_a_tile_with_no_bars_is_never_asked():
    calls = []
    tiles = [{"symbol": "A", "bars": [], "markers": []}]
    orig = DS.tile_block
    try:
        DS.tile_block = lambda *a, **k: calls.append(k) or orig(*a, **k)
        B._attach_dm_surges(tiles, {"by_sym": {"A": {"runs": [_run()], "breakouts": []}}})
    finally:
        DS.tile_block = orig
    assert calls == [] and "dm_surges" not in tiles[0]
