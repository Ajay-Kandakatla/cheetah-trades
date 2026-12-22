"""📈 Golden Cross tab — the board wiring (spec 2026-12-20 rev 2, §3.2 / §3.3, package be-board).

Ajay 2026-12-20: "Also can you give me a new page for Golden cross. Where 50day MA crosses over 200 MA? I need this
in chart maps left of Gajjala.. Even if the cross happened with in a week show me that.." — then "Show all, I pick",
"In an uptrend" and "May be worth showing MAC D to be over the zero line? to find the right uptrends?".
2026-12-21: "In the golder cross just give am filter that says reclaiming 200 MA" — B1-B5 below (spec gc_reclaim rev 2).

Pins the wiring only — `board.TABS`, the dispatch to `golden_cross_tiles`, the one served order, the liquidity floor,
the warming / error envelopes, the frames path (ONE `_burst_frames` find handed through `_finish(frames=…)`, no
`load_prices`, so a cache doc past `prices.CACHE_TTL_SEC` is still drawn with no fetch and no write), the
`DEEP_BARS_FROM` boundary, the `_finish` source pins the frames branch must not break, the 50 SMA on this tab only,
the push guard (`membership.SKIP_TABS`), and that no NaN is served. The engine is pinned by
tests/test_golden_cross_tab.py. Display only. Hermetic: the conftest refuses Mongo, every reader is injected, no
thread starts.
"""
from __future__ import annotations

import copy
import inspect
import json
import types
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from chart_maps import board as B
from chart_maps import golden_cross_tab as GC
from chart_maps import membership as M
from sepa import prices

ET = ZoneInfo("America/New_York")
BACKEND = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 18, 10, 0, tzinfo=ET)        # Friday, before the 20:00 roll -> session 2026-12-18
LAST = "2026-12-17"                                    # the last CLOSED candle of that session
FROZEN_TS = NOW.timestamp()
REAL_BURST_FRAMES = B._burst_frames                    # captured before any fixture stubs it

# `board()`'s parameter list before this package (2026-12-20): the tab adds NO parameter.
BOARD_PARAMS = ("tab", "limit", "days", "universe", "themes_first", "pattern", "source", "minervini_only", "sort",
                "min_tier", "level", "touching_only", "phase", "target", "bias", "micro", "min_room", "studies",
                "levels", "grades", "flight", "dm", "dm_mode", "uv", "res", "res_mode", "depth", "hb", "hb_mode",
                "hb_all", "hb_dir", "dj", "dj_body")
FINISH_PARAMS_BEFORE = ("tiles", "limit", "themes_first", "days", "sort", "min_tier", "snaps")


# --------------------------------------------------------------------------
# synthetic frames — a decline then a rally, cut so the 50-over-200 cross is `ago` closed sessions back
# --------------------------------------------------------------------------
def _market_days(end: str, n: int) -> list:
    from market_hours.reminder import ALL_HOLIDAYS
    out, d = [], pd.Timestamp(end)
    while len(out) < n:
        if d.weekday() < 5 and d.strftime("%Y-%m-%d") not in ALL_HOLIDAYS:
            out.append(d)
        d -= pd.Timedelta(days=1)
    return sorted(out)


def _cross_closes(ago: int, *, rally: float = 0.6) -> np.ndarray:
    """Closes falling 200 -> 100 over 300 bars, then rising `rally` per bar; cut `ago` bars after the first bar where
    the 4-dp SMA50 closes above the 4-dp SMA200 (rule 3's compare)."""
    c = np.concatenate([np.linspace(200.0, 100.0, 300), 100.0 + rally * np.arange(1, 301)])
    s = pd.Series(c)
    f = s.rolling(GC.SMA_FAST).mean().round(GC.PX_DP)
    w = s.rolling(GC.SMA_SLOW).mean().round(GC.PX_DP)
    for i in range(GC.SMA_SLOW, len(c)):
        if f[i] > w[i] and f[i - 1] <= w[i - 1]:
            return c[:i + ago + 1]
    raise AssertionError("no cross in the synthetic series")


def _frame(ago: int = 1, *, vol: float = 1_000_000.0, end: str = LAST, rally: float = 0.6) -> pd.DataFrame:
    c = _cross_closes(ago, rally=rally)
    idx = pd.DatetimeIndex(_market_days(end, len(c)))
    return pd.DataFrame({"open": c - 0.2, "high": c + 0.5, "low": c - 0.5, "close": c,
                         "volume": float(vol)}, index=idx)


def _no_cross(end: str = LAST) -> pd.DataFrame:
    c = np.linspace(200.0, 100.0, 320)
    idx = pd.DatetimeIndex(_market_days(end, len(c)))
    return pd.DataFrame({"open": c, "high": c + 0.5, "low": c - 0.5, "close": c, "volume": 1e6}, index=idx)


def _universe() -> dict:
    """AAA crossed 0 sessions ago, BBB 2, CCC 4 (steeper rally), THIN 1 at ~$3M/day, FLAT never crossed."""
    return {"AAA": _frame(0), "BBB": _frame(2), "CCC": _frame(4, rally=1.0),
            "THIN": _frame(1, vol=30_000.0), "FLAT": _no_cross()}


def _build(frames: dict) -> dict:
    return GC.build("full", GC.session_for(NOW), universe_fn=lambda u: list(frames),
                    frames_fn=lambda syms: {s: frames[s] for s in syms if s in frames})


class _Fixed(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz) if tz else NOW.replace(tzinfo=None)


class _FakeColl:
    """`price_cache` stand-in: `find({"symbol": {"$in": [...]}})` over in-memory docs; every write RAISES."""

    def __init__(self, docs: dict):
        self.docs = docs
        self.finds = []

    def find(self, flt=None, proj=None):
        want = set(((flt or {}).get("symbol") or {}).get("$in") or self.docs)
        self.finds.append(sorted(want))
        return [d for s, d in self.docs.items() if s in want]

    def __getattr__(self, name):
        def _refuse(*a, **k):
            raise AssertionError(f"price_cache.{name} called on a GET")
        return _refuse


def _doc(sym: str, df: pd.DataFrame, cached_at: float) -> dict:
    bars = [{"date": ts.strftime("%Y-%m-%d"), "open": float(r.open), "high": float(r.high), "low": float(r.low),
             "close": float(r.close), "volume": float(r.volume)} for ts, r in df.iterrows()]
    return {"symbol": sym, "bars": bars, "cached_at": cached_at}


# --------------------------------------------------------------------------
# fixtures
# --------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def _clean_memo():
    with GC._lock:
        GC._memo.clear()
        GC._warming.clear()
        GC._failures.clear()
    yield
    with GC._lock:
        GC._memo.clear()
        GC._warming.clear()
        GC._failures.clear()


@pytest.fixture
def gc_board(monkeypatch):
    """board() with every live / Mongo reader stubbed (the test_doji_sweep_board.py dj_board shape) and the REAL
    `_finish` -> `_attach_bars` -> `bars_for(frame=…)` path; `seed(frames)` builds a ready entry with GC.build and
    hands it out through `GC.cached_or_warm`. The cached-frames find is served by `state["frames"]`."""
    state = {"snap_calls": [], "burst_calls": [], "spawned": [], "records": [], "entry": None, "frames": {},
             "enterable_kinds": [], "price_calls": []}

    def _snaps(syms):
        state["snap_calls"].append(list(syms))
        return {}

    def _burst(syms):
        syms = [str(s).upper() for s in syms]
        state["burst_calls"].append(list(syms))
        return {s: state["frames"][s] for s in syms if s in state["frames"]}

    def _enterable(tiles, kind="demand", **k):
        state["enterable_kinds"].append(kind)
        for t in tiles:
            t.setdefault("enterable", {"verdict": "n/a", "kind": kind})
        return len(tiles)

    def _refuse(name):
        def _r(*a, **k):
            state["price_calls"].append(name)
            raise AssertionError(f"prices.{name} called on the golden_cross path")
        return _r

    real_cow = GC.cached_or_warm

    def _cow(universe, *, now, sync=False):
        if state["entry"] is None:
            return real_cow(universe, now=now, sync=sync)
        return {"state": "ready", "entry": state["entry"], "reason": None}

    monkeypatch.setattr(GC, "_spawn", lambda target, name: state["spawned"].append(name))
    monkeypatch.setattr(GC, "cached_or_warm", _cow)
    monkeypatch.setattr(B, "datetime", _Fixed)
    monkeypatch.setattr(B, "_bulk_snaps", _snaps)
    monkeypatch.setattr(B, "_burst_frames", _burst)
    monkeypatch.setattr(B, "attach_explosive", lambda tiles: 0)
    monkeypatch.setattr(B, "attach_velocity", lambda tiles, **k: 0)
    monkeypatch.setattr(B, "_velocity_decor", lambda tiles: None)
    monkeypatch.setattr(B, "_name_for", lambda s: f"{s} Inc")
    monkeypatch.setattr(B, "_theme", lambda s: None)
    monkeypatch.setattr(B, "attach_live_now", lambda tiles, out=None, **k: {})
    monkeypatch.setattr(B, "attach_enterable", _enterable)
    monkeypatch.setattr(B, "attach_band_structure", lambda tiles, kind="demand", **k: 0)
    monkeypatch.setattr(B, "band_structure_coverage", lambda tiles, kind="demand": {})
    monkeypatch.setattr(B, "attach_burst", lambda tiles, out=None, **k: {})
    monkeypatch.setattr(B, "attach_key_levels", lambda tiles, out=None, **k: None)
    monkeypatch.setattr(B, "_ema_blink_board", lambda out: None)
    for name in ("load_prices", "_fetch", "_mongo_put", "_parquet_put"):
        monkeypatch.setattr(prices, name, _refuse(name))
    monkeypatch.setattr(prices, "with_today_bar", lambda df, sym, snap=None: (df, {"appended": False}))
    monkeypatch.setattr(M, "record_board", lambda tab, out, request=None, **k:
                        state["records"].append((tab, dict(request or {}))) or False)

    def seed(frames):
        state["frames"] = dict(frames)
        state["entry"] = _build(frames)
        return state["entry"]

    state["seed"] = seed
    return state


def _syms(out):
    return [t["symbol"] for t in out["tiles"]]


# --------------------------------------------------------------------------
# TABS + dispatch + the served order
# --------------------------------------------------------------------------
def test_golden_cross_is_the_last_tab_once():
    assert B.TABS[-1] == "golden_cross" == GC.TAB_KEY and B.TABS.count("golden_cross") == 1
    assert B.TABS[-2] == "doji_sweep"


def test_source_pin_the_dispatch_variable_is_out():
    src = (BACKEND / "chart_maps" / "board.py").read_text(encoding="utf-8")
    i = src.index('elif t == "golden_cross":')
    nxt = src[i:].splitlines()[1].strip()
    assert nxt.startswith("out = golden_cross_tiles("), nxt


def test_dispatch_reaches_the_builder(monkeypatch):
    seen = []
    monkeypatch.setattr(B, "golden_cross_tiles", lambda limit, days, universe, tf, srt, tier, ctx=None:
                        seen.append((limit, days, universe, srt, tier, ctx is not None)) or {"tiles": []})
    monkeypatch.setattr(M, "record_board", lambda *a, **k: False)
    out = B.board(tab="golden_cross", limit=40)
    assert seen == [(40, B.BARS_DEFAULT, "full", B.DEFAULT_SORT, B.DEFAULT_MIN_TIER, True)]
    assert out["tab"] == "golden_cross" and out["sorts"] == GC.served_sorts()


@pytest.mark.parametrize("bad", ["rs", "volume", "doji_test", "fallen_depth", "junk"])
def test_NEG_any_sort_is_coerced_to_the_default(monkeypatch, bad):
    seen = []
    monkeypatch.setattr(B, "golden_cross_tiles", lambda limit, days, universe, tf, srt, tier, ctx=None:
                        seen.append(srt) or {"tiles": []})
    monkeypatch.setattr(M, "record_board", lambda *a, **k: False)
    out = B.board(tab="golden_cross", sort=bad)
    assert seen == [B.DEFAULT_SORT] and out["sort"] == B.DEFAULT_SORT
    assert out["sorts"] == GC.served_sorts()


def test_NEG_board_gained_no_parameter():
    assert tuple(inspect.signature(B.board).parameters) == BOARD_PARAMS


def test_api_description_names_the_tab():
    from chart_maps import api
    sig = inspect.signature(api.chart_maps)
    assert "golden_cross" in sig.parameters["tab"].default.description


# --------------------------------------------------------------------------
# warming / error
# --------------------------------------------------------------------------
def test_warming_passes_through_with_empty_tiles(gc_board):
    out = B.board(tab="golden_cross", limit=80)                    # cold memo, no seed
    assert out["tiles"] == [] and out["warming"] is True
    assert out["note"] == GC.warming_note()
    assert out[GC.BLOCK_KEY]["state"] == "warming"
    assert gc_board["spawned"] and gc_board["snap_calls"] == []
    assert gc_board["burst_calls"] == [[]], "only board()'s own read, over zero tiles"


def test_error_passes_through_with_empty_tiles(gc_board, monkeypatch):
    monkeypatch.setattr(GC, "cached_or_warm", lambda universe, *, now, sync=False:
                        {"state": "error", "entry": None, "reason": "boom"})
    out = B.board(tab="golden_cross", limit=80)
    assert out["tiles"] == [] and out["note"] == GC.error_note("boom")
    assert out[GC.BLOCK_KEY]["state"] == "error"
    assert gc_board["snap_calls"] == []


# --------------------------------------------------------------------------
# ready: order, floor, one snapshot, one find
# --------------------------------------------------------------------------
def test_ready_tiles_follow_rank_and_the_floor_drops_thin(gc_board):
    entry = gc_board["seed"](_universe())
    out = B.board(tab="golden_cross", limit=24)
    ranked = [r["symbol"] for r in GC.rank(entry)]
    assert "THIN" in ranked and "FLAT" not in ranked
    assert _syms(out) == [s for s in ranked if s != "THIN"]
    c = out[GC.BLOCK_KEY]["counts"]
    assert c["dropped_thin"] == 1 and c["listed"] == len(ranked) - 1 == c["shown"]
    anyf = B.board(tab="golden_cross", limit=24, min_tier="any")
    assert _syms(anyf) == ranked and anyf[GC.BLOCK_KEY]["counts"]["dropped_thin"] == 0


def test_one_snapshot_and_one_find_per_builder_call_over_the_pool(gc_board):
    gc_board["seed"](_universe())
    out = B.golden_cross_tiles(limit=2, min_tier="any", now=NOW)
    pool = [r["symbol"] for r in GC.rank(gc_board["entry"])][:2 + B.BAR_BUFFER]
    assert gc_board["snap_calls"] == [pool]
    assert gc_board["burst_calls"] == [pool]
    assert len(pool) <= 2 + B.BAR_BUFFER and "FLAT" not in pool
    assert len(out["tiles"]) == 2


def test_source_pin_the_builder_body():
    src = (BACKEND / "chart_maps" / "board.py").read_text(encoding="utf-8")
    body = src[src.index("def golden_cross_tiles("):src.index("\ndef board(")]
    assert body.count("_bulk_snaps(") == 1 and body.count("_burst_frames(") == 1
    assert "bulk_cached_frames" not in body and "load_prices" not in body and "bulk_snapshot" not in body
    assert "copy.deepcopy(r)" in body
    assert "_burst_frames(syms) if days <= DEEP_BARS_FROM else None" in body


def test_NEG_board_as_a_whole_makes_its_own_burst_read(gc_board):
    """No pin claims `board()` makes zero cached-frames reads: the builder's pool read + board()'s own burst read."""
    gc_board["seed"](_universe())
    B.board(tab="golden_cross", limit=24)
    assert len(gc_board["burst_calls"]) == 2


# --------------------------------------------------------------------------
# the frames path — no load_prices, no fetch, no write, even past the TTL
# --------------------------------------------------------------------------
def test_frames_path_draws_every_pool_tile_without_a_price_load(gc_board):
    gc_board["seed"](_universe())
    out = B.board(tab="golden_cross", limit=24, min_tier="any")
    assert len(out["tiles"]) == 4 and all(t["bars"] for t in out["tiles"])
    assert gc_board["price_calls"] == []
    for t in out["tiles"]:
        assert t["bars"][-1]["t"] == LAST


def test_NEG_a_cache_doc_past_the_TTL_is_still_drawn_with_zero_fetch_or_put(gc_board, monkeypatch):
    """The REAL `_burst_frames` -> `prices.bulk_cached_frames` over a `price_cache` whose docs are past
    `CACHE_TTL_SEC` (the doc `load_prices` would refuse and refetch): every tile is still drawn, and
    `load_prices` / `_fetch` / `_mongo_put` / `_parquet_put` (all refusing) are never called."""
    frames = _universe()
    gc_board["seed"](frames)
    old = FROZEN_TS - prices.CACHE_TTL_SEC - 3600.0
    coll = _FakeColl({s: _doc(s, df, old) for s, df in frames.items()})
    monkeypatch.setattr(prices, "_get_mongo", lambda: coll)
    monkeypatch.setattr(B, "_burst_frames", REAL_BURST_FRAMES)
    out = B.golden_cross_tiles(limit=24, min_tier="any", now=NOW)
    assert len(out["tiles"]) == 4 and all(t["bars"] for t in out["tiles"])
    assert all(t["bars"][-1]["t"] == LAST for t in out["tiles"])
    assert gc_board["price_calls"] == []
    assert len(coll.finds) == 1 and set(coll.finds[0]) == {t["symbol"] for t in out["tiles"]}
    assert (FROZEN_TS - coll.docs["AAA"]["cached_at"]) >= prices.CACHE_TTL_SEC


def test_DEEP_BARS_FROM_hands_frames_and_one_more_bar_hands_none(gc_board, monkeypatch):
    gc_board["seed"](_universe())
    seen = []

    def _attach(tiles, days, *a, **k):
        seen.append((days, set(k)))
        for t in tiles:
            t["bars"] = [{"t": LAST, "o": 1, "h": 1, "l": 1, "c": 1, "v": 1}]

    monkeypatch.setattr(B, "_attach_bars", _attach)
    B.golden_cross_tiles(limit=24, days=B.DEEP_BARS_FROM, min_tier="any", now=NOW)
    assert seen[-1] == (B.DEEP_BARS_FROM, {"snaps", "frames"}) and len(gc_board["burst_calls"]) == 1
    B.golden_cross_tiles(limit=24, days=B.DEEP_BARS_FROM + 1, min_tier="any", now=NOW)
    assert seen[-1] == (B.DEEP_BARS_FROM + 1, {"snaps"}), "the standard path, with exactly its old keywords"
    assert len(gc_board["burst_calls"]) == 1, "no find at a deep window"


def test_NEG_a_pool_name_missing_from_the_find_is_dropped_and_counted(gc_board):
    gc_board["seed"](_universe())
    gc_board["frames"].pop("BBB")                                   # the doc vanished after the memo build
    out = B.board(tab="golden_cross", limit=24, min_tier="any")
    assert "BBB" not in _syms(out) and len(out["tiles"]) == 3
    blk = out[GC.BLOCK_KEY]
    assert blk["counts"]["not_drawn"] == 1 and blk["counts"]["listed"] == 4
    assert "without cached bars" in blk["header"], blk["header"]
    assert gc_board["price_calls"] == []


# --------------------------------------------------------------------------
# _finish — the frames branch is a THIRD written-out call; nothing else moves
# --------------------------------------------------------------------------
def test_finish_source_keeps_both_literals_and_the_explosive_order():
    src = inspect.getsource(B._finish)
    assert "_attach_bars(short, days)" in src
    assert "_attach_bars(short, days, snaps=snaps)" in src
    assert "_attach_bars(short, days, snaps=snaps, frames=frames)" in src
    assert src.index('sort == "explosive"') < src.index("_attach_bars(short, days)")
    assert src.index('sort == "explosive"') < src.index("_attach_bars(short, days")


def test_NEG_finish_gained_exactly_one_parameter_frames_default_none():
    params = inspect.signature(B._finish).parameters
    assert tuple(params) == FINISH_PARAMS_BEFORE + ("frames",)
    assert params["frames"].default is None


def _plain_tiles(n=3):
    return [{"symbol": f"S{i}", "bars": [], "_m": {"avg_turnover": 1e9}, "_score": float(n - i)}
            for i in range(n)]


@pytest.fixture
def finish_io(monkeypatch):
    monkeypatch.setattr(B, "attach_explosive", lambda tiles: 0)
    monkeypatch.setattr(B, "attach_velocity", lambda tiles, **k: 0)
    monkeypatch.setattr(B, "_velocity_decor", lambda tiles: None)
    monkeypatch.setattr(B, "_bulk_snaps", lambda syms: {})


def test_NEG_finish_without_frames_works_with_a_two_arg_stub(monkeypatch, finish_io):
    calls = []

    def two(tiles, days):
        calls.append(days)
        for t in tiles:
            t["bars"] = [{"t": LAST}]
    monkeypatch.setattr(B, "_attach_bars", two)
    out, _ = B._finish(_plain_tiles(), 24, False, 130)
    assert calls == [130] and len(out) == 3


def test_NEG_finish_with_snaps_only_passes_no_frames_keyword(monkeypatch, finish_io):
    seen = []

    def snaps_stub(tiles, days, snaps=None):
        seen.append(snaps)
        for t in tiles:
            t["bars"] = [{"t": LAST}]
    monkeypatch.setattr(B, "_attach_bars", snaps_stub)
    out, _ = B._finish(_plain_tiles(), 24, False, 130, snaps={"X": {}})
    assert seen == [{"X": {}}] and len(out) == 3


def test_finish_with_frames_hands_them_through(monkeypatch, finish_io):
    seen = []

    def stub(tiles, days, snaps=None, frames=None):
        seen.append((snaps, frames))
        for t in tiles:
            t["bars"] = [{"t": LAST}]
    monkeypatch.setattr(B, "_attach_bars", stub)
    B._finish(_plain_tiles(), 24, False, 130, snaps={}, frames={"S0": "f"})
    assert seen == [({}, {"S0": "f"})]


# --------------------------------------------------------------------------
# curves — the 50 SMA on this tab only
# --------------------------------------------------------------------------
def test_tile_gets_both_the_50_and_the_200_joined_by_date(gc_board):
    gc_board["seed"](_universe())
    out = B.board(tab="golden_cross", limit=24, min_tier="any", days=B.DEEP_BARS_FROM)
    t = next(x for x in out["tiles"] if x["symbol"] == "AAA")
    tones = {c["tone"]: c for c in t["curves"]}
    assert {"sma50", "sma200"} <= set(tones)
    assert tones["sma50"]["label"] == GC.EXTRA_MA[0][1]
    df = gc_board["frames"]["AAA"]
    want = df["close"].rolling(GC.SMA_FAST).mean()
    by_date = {ts.strftime("%Y-%m-%d"): v for ts, v in want.items()}
    for b, v in zip(t["bars"], tones["sma50"]["values"]):
        ref = by_date.get(b["t"])
        if ref is None or ref != ref:
            assert v is None
        else:
            assert v == pytest.approx(ref)
    assert len(tones["sma50"]["values"]) == len(t["bars"]) == len(tones["sma200"]["values"])


def test_NEG_a_tile_on_another_tab_gets_no_sma50():
    df = _frame(1)
    tile = {"symbol": "X", "bars": [{"t": ts.strftime("%Y-%m-%d")} for ts in df.index]}
    B._ma_curves(tile, df)
    assert "sma50" not in {c["tone"] for c in tile["curves"]}
    assert {"ema9", "sma20", "sma200"} <= {c["tone"] for c in tile["curves"]}


def test_NEG_MA_SPECS_is_unchanged():
    assert B.MA_SPECS == (("ema9", "9 EMA", 9, "ema"), ("sma20", "20 SMA", 20, "sma"),
                          ("sma200", "200 SMA", 200, "sma"))
    assert GC.EXTRA_MA == (("sma50", "50 SMA", 50, "sma"),)


def _ma_series_before(df):
    """`_ma_series` as it was before 2026-12-20 (copied), to pin the default output byte for byte."""
    close = df["close"].astype(float)
    n = int(len(close))
    out = {"dates": [B._row_date(ts) for ts in df.index]}
    for tone, _label, period, kind in B.MA_SPECS:
        if n < period:
            out[tone] = [None] * n
            continue
        ser = (close.ewm(span=period, adjust=False).mean() if kind == "ema"
               else close.rolling(period).mean())
        vals = [B._num(v) for v in ser.tolist()]
        for i in range(min(period - 1, n)):
            vals[i] = None
        out[tone] = vals
    return out


def test_ma_series_default_output_is_unchanged():
    df = _frame(2)
    assert B._ma_series(df) == _ma_series_before(df)
    assert B._ma_series(df.tail(30)) == _ma_series_before(df.tail(30))
    assert "sma50" not in B._ma_series(df)


def test_NEG_a_frame_under_50_bars_draws_no_sma50():
    df = _frame(1).tail(GC.SMA_FAST - 1)
    tile = {"symbol": "X", "bars": [{"t": ts.strftime("%Y-%m-%d")} for ts in df.index]}
    B._ma_extra_curves(tile, df, GC.EXTRA_MA)
    assert "sma50" not in {c["tone"] for c in (tile.get("curves") or [])}


def test_NEG_extra_curves_skip_a_tone_already_on_the_tile_and_soft_fail():
    df = _frame(1)
    bars = [{"t": ts.strftime("%Y-%m-%d")} for ts in df.index]
    tile = {"symbol": "X", "bars": bars, "curves": [{"tone": "sma50", "label": "x", "values": [1.0] * len(bars)}]}
    B._ma_extra_curves(tile, df, GC.EXTRA_MA)
    assert [c["tone"] for c in tile["curves"]] == ["sma50"]
    broken = {"symbol": "X", "bars": bars}
    B._ma_extra_curves(broken, "not a frame", GC.EXTRA_MA)            # never raises
    assert "curves" not in broken


# --------------------------------------------------------------------------
# marker, block, cohort counts, empty states
# --------------------------------------------------------------------------
def test_marker_is_the_cross_date(gc_board):
    gc_board["seed"](_universe())
    out = B.board(tab="golden_cross", limit=24, min_tier="any")
    for t in out["tiles"]:
        mk = [m for m in t["markers"] if m.get("kind") == GC.MARKER_KIND]
        assert len(mk) == 1 and mk[0]["date"] == t[GC.TILE_KEY]["cross_date"]


def test_block_carries_every_cohort_key_over_listed(gc_board):
    entry = gc_board["seed"](_universe())
    before = copy.deepcopy(entry["counts"])
    out = B.board(tab="golden_cross", limit=24)                      # house floor: THIN is dropped
    c = out[GC.BLOCK_KEY]["counts"]
    for k in GC.COHORT_KEYS:
        assert k in c, k
    listed = c["listed"]
    assert listed == 3 and c["dropped_thin"] == 1
    assert c["macd_above"] + c["macd_not_above"] + c["macd_unknown"] == listed
    assert c["sma200_rising"] + c["sma200_falling"] + c["sma200_flat"] + c["sma200_unknown"] == listed
    assert c["cut"] == 0 and c["not_drawn"] == 0 and c["shown"] == 3
    kept_rows = [r for r in GC.rank(entry) if r["symbol"] != "THIN"]
    assert {k: c[k] for k in GC.COHORT_KEYS} == GC.cohort_counts(kept_rows)
    assert entry["counts"] == before, "the memo's counts dict is never mutated"
    assert "listed" not in entry["counts"]


def test_cut_counts_the_listed_names_past_the_limit(gc_board):
    gc_board["seed"](_universe())
    out = B.board(tab="golden_cross", limit=2, min_tier="any")
    c = out[GC.BLOCK_KEY]["counts"]
    assert c["listed"] == 4 and c["shown"] == 2 and c["cut"] == 2 and c["not_drawn"] == 0


def test_NEG_crosses_all_under_the_floor_serve_an_honest_empty_note(gc_board):
    gc_board["seed"]({"THIN": _frame(1, vol=30_000.0), "FLAT": _no_cross()})
    out = B.board(tab="golden_cross", limit=24)
    assert out["tiles"] == [] and out[GC.BLOCK_KEY]["counts"]["fired"] == 1
    assert out["note"] and "No 50-over-200 cross" not in out["note"]
    assert out["note"] == GC.empty_note(out[GC.BLOCK_KEY]["counts"], as_of=LAST,
                                        min_tier_label=B._tier_label(B.DEFAULT_MIN_TIER))


def test_NEG_memo_rows_are_not_mutated_by_the_builder(gc_board):
    entry = gc_board["seed"](_universe())
    rows_before = copy.deepcopy(entry["rows"])
    B.board(tab="golden_cross", limit=24, min_tier="any")
    B.board(tab="golden_cross", limit=2, min_tier="any")
    assert entry["rows"] == rows_before


def test_served_enterable_kind_is_na(gc_board):
    from supply_demand import enterable as EN
    gc_board["seed"](_universe())
    out = B.board(tab="golden_cross", limit=24, min_tier="any")
    assert "golden_cross" not in EN.KIND_BY_TAB
    assert out["enterable_kind"] == EN.KIND_NA and gc_board["enterable_kinds"] == [EN.KIND_NA]


def test_NEG_no_NaN_is_ever_served(gc_board):
    frames = _universe()
    for s in ("AAA", "BBB"):
        frames[s] = frames[s].copy()
        frames[s].iloc[-3, frames[s].columns.get_loc("volume")] = np.nan
    gc_board["seed"](frames)
    out = B.board(tab="golden_cross", limit=24, min_tier="any", days=B.DEEP_BARS_FROM)
    assert out["tiles"]
    text = json.dumps(out, allow_nan=False)                            # raises on NaN / inf
    assert "NaN" not in text
    for t in out["tiles"]:
        tones = {c["tone"]: c["values"] for c in t["curves"]}
        assert tones["sma50"][0] is None and tones["sma200"][0] is None, "warm-up is a gap, never NaN"
    aaa = next(t for t in out["tiles"] if t["symbol"] == "AAA")
    assert aaa["bars"][-3]["v"] == 0.0, "a NaN volume is served as no volume, never NaN"
    assert aaa["bars"][-2]["v"] == 1_000_000.0


# --------------------------------------------------------------------------
# reclaim — "Reclaiming 200 MA" served tri-state, never a server filter (spec gc_reclaim rev 2 §4.1 B1-B5)
# --------------------------------------------------------------------------
def _rcl() -> pd.DataFrame:
    """`_frame(4)` with the close at iloc[-3] set to 0.98 × its own 200-day (taken before the edit)."""
    df = _frame(4).copy()
    s200 = df["close"].astype(float).rolling(GC.SMA_SLOW).mean()
    df.iloc[-3, df.columns.get_loc("close")] = 0.98 * float(s200.iloc[-3])
    return df


def _new201() -> pd.DataFrame:
    c = np.asarray([100.0] * GC.SMA_SLOW + [110.0])
    idx = pd.DatetimeIndex(_market_days(LAST, len(c)))
    return pd.DataFrame({"open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": 1e6}, index=idx)


def _reclaim_universe() -> dict:
    return dict(_universe(), RCL=_rcl(), NEW=_new201())


def test_B1_B5_reclaim_is_served_per_tile_at_unchanged_cost(gc_board):
    gc_board["seed"](_reclaim_universe())
    out = B.board(tab="golden_cross", limit=24, min_tier="any")
    by = {t["symbol"]: t[GC.TILE_KEY] for t in out["tiles"]}
    assert by["RCL"][GC.RECLAIM_KEY] is True
    for s in ("AAA", "BBB", "CCC", "THIN"):
        assert by[s][GC.RECLAIM_KEY] is False, s
    vals = [b[GC.RECLAIM_KEY] for b in by.values()]
    assert True in vals and False in vals, "an all-unknown regression fails here"
    assert len(gc_board["snap_calls"]) == 1
    assert len(gc_board["burst_calls"]) == 2, "the builder's pool read + board()'s own — unchanged"
    assert gc_board["price_calls"] == []


def test_B2_NEG_unknown_is_served_as_null_never_false(gc_board):
    gc_board["seed"](_reclaim_universe())
    out = B.board(tab="golden_cross", limit=24, min_tier="any")
    new = next(t for t in out["tiles"] if t["symbol"] == "NEW")
    assert GC.RECLAIM_KEY in new[GC.TILE_KEY] and new[GC.TILE_KEY][GC.RECLAIM_KEY] is None
    assert new[GC.TILE_KEY][GC.RECLAIM_KEY] is not False


def test_B3_NEG_not_a_server_filter(gc_board):
    entry = gc_board["seed"](_reclaim_universe())
    out = B.board(tab="golden_cross", limit=24, min_tier="any")
    ranked = [r["symbol"] for r in GC.rank(entry)]
    assert "RCL" in ranked and "NEW" in ranked
    assert _syms(out) == ranked
    assert out[GC.BLOCK_KEY]["counts"]["listed"] == len(ranked)
    assert tuple(inspect.signature(B.board).parameters) == BOARD_PARAMS


def test_B4_the_block_carries_the_reclaim_words_and_dumps_cleanly(gc_board):
    entry = gc_board["seed"](_reclaim_universe())
    out = B.board(tab="golden_cross", limit=24, min_tier="any")
    blk = out[GC.BLOCK_KEY]
    want = GC.ready_block(blk["counts"], entry=entry, min_tier_label=blk["min_tier_label"])["reclaim"]
    assert blk["reclaim"] == want and blk["reclaim"]["default_on"] is False
    assert GC.reclaim_line() in blk["info"] and blk["info"][3] == GC.reclaim_line()
    json.dumps(blk, allow_nan=False)
    for t in out["tiles"]:
        json.dumps(t[GC.TILE_KEY], allow_nan=False)


# --------------------------------------------------------------------------
# the push guard — no membership snapshot, so never in the 🗺️ tape-burst union
# --------------------------------------------------------------------------
class _Db:
    def __init__(self, docs=None):
        self.calls = []
        self.docs = docs or []

    def __getitem__(self, name):
        self.calls.append(name)
        db = self

        class _C:
            def find(self, *a, **k):
                return list(db.docs)

            def replace_one(self, *a, **k):
                db.calls.append(("replace_one", name))
        return _C()


def test_membership_skips_the_tab_and_never_touches_the_db():
    assert "golden_cross" in M.SKIP_TABS and "supply" in M.SKIP_TABS
    fake = _Db()
    out = {"tiles": [{"symbol": "AAA"}], GC.BLOCK_KEY: {"state": "ready"}}
    assert M.record_board("golden_cross", out, request={"tab": "golden_cross"}, db=fake) is False
    assert M.record("golden_cross", ["AAA"], db=fake) is False
    assert fake.calls == []
    assert "golden_cross" not in M.MEMO_BLOCK_KEY


def test_NEG_the_tape_burst_union_ignores_a_planted_golden_cross_doc():
    from orderflow import tape_burst_kinds as TBK
    now = datetime(2026, 12, 18, 11, 0, tzinfo=ET)
    built = "2026-12-18T15:30:00+00:00"
    db = _Db([{"_id": "golden_cross", "symbols": ["GCX"], "built_at": built},
              {"_id": "zones", "symbols": ["ZZZ"], "built_at": built}])
    rows, c = TBK.chartmaps_watch(exclude=set(), now=now, db=db)
    assert [r["symbol"] for r in rows] == ["ZZZ"] and c["tabs_read"] == 1
    assert "golden_cross" not in {t for r in rows for t in r["tabs"]}


def test_the_board_hook_is_called_and_writes_nothing(gc_board):
    gc_board["seed"](_universe())
    B.board(tab="golden_cross", limit=80)
    assert [t for t, _ in gc_board["records"]] == ["golden_cross"]


# --------------------------------------------------------------------------
# the latency probe's VOID rule (pure) — a fast number from an emptied board is never reported
# --------------------------------------------------------------------------
def _probe_out(state="ready", listed=3, shown=3):
    return {"tiles": [{"symbol": f"S{i}"} for i in range(shown)],
            GC.BLOCK_KEY: {"state": state, "counts": {"listed": listed}}}


def test_probe_void_rule_passes_a_full_board():
    from scripts import golden_cross_latency_probe as P
    assert P.void_reason(_probe_out(), 80, 0) is None
    assert P.void_reason(_probe_out(listed=100, shown=80), 80, 0) is None      # the limit cut is not a void


@pytest.mark.parametrize("out,attempts,why", [
    (_probe_out(state="warming", listed=0, shown=0), 0, "not 'ready'"),
    (_probe_out(state="error", listed=0, shown=0), 0, "not 'ready'"),
    (_probe_out(listed=39, shown=0), 0, "shown 0 < min(listed 39"),
    (_probe_out(listed=100, shown=79), 0, "shown 79 < min(listed 100, limit 80)"),
    (_probe_out(), 1, "1 counted _fetch"),
])
def test_NEG_probe_voids(out, attempts, why):
    from scripts import golden_cross_latency_probe as P
    reason = P.void_reason(out, 80, attempts)
    assert reason and why in reason, reason


def test_probe_blocks_every_fetch_and_put_by_name():
    from scripts import golden_cross_latency_probe as P
    assert P.PRICE_BLOCKED == ("_fetch", "_mongo_put", "_parquet_put")
    assert {"insert_one", "update_one", "replace_one", "bulk_write", "delete_one"} <= set(P.WRITE_METHODS)
    assert P.MUST_BE_ZERO_COLLS == (M.COLL, "price_cache") and P.LIMIT == B.LIMIT_MAX
