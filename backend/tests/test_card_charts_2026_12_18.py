"""📈 SEPA card charts — GET /chart-maps/card-charts + chart_maps/card_charts.py (2026-12-18).

Ajay 2026-12-18: "Can you just put the charts on this please from 1 year like duam momentum tab".
Spec rev 2 (scratchpad sepacharts/spec.md) WP be-card-charts, tests 1-28.

The price cache is a fake collection behind `prices._get_mongo` with a chosen `cached_at`, so the
TTL (`prices.CACHE_TTL_SEC`) is really in play; `_fetch`, `_mongo_put`, `_parquet_put`,
`_parquet_get` and `load_prices` are counting spies. No network, no database (conftest refuses
Mongo). Positive AND negative cases.

Tests 4 and 22 were written and run green against the UNEDITED board.py (pin first).
"""
from __future__ import annotations

import asyncio
import copy
import json
import math
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from chart_maps import api as API                 # noqa: E402
from chart_maps import board as B                 # noqa: E402
from chart_maps import card_charts as CC          # noqa: E402
from chart_maps import dual_momentum_tab as DMT   # noqa: E402
from sepa import prices as P                      # noqa: E402
from supply_demand import key_levels as KL        # noqa: E402
from supply_demand import level_pad as LP         # noqa: E402
from supply_demand import zone_store              # noqa: E402

from test_dual_momentum_tab import dm_board, scan_file, _clean_memo, _std, _doc   # noqa: E402,F401
from test_chart_maps_live_card import _WRITERS    # noqa: E402
from test_prices_today_bar import _frame, SNAP, _stamp   # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
SRC = BACKEND / "chart_maps" / "card_charts.py"
API_SRC = BACKEND / "chart_maps" / "api.py"
SPIES = ("_fetch", "_mongo_put", "_parquet_put", "_parquet_get", "load_prices")
NOW = datetime(2026, 12, 18, 11, 0, tzinfo=ZoneInfo("America/New_York"))


class _Fixed(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz) if tz else NOW.replace(tzinfo=None)


# ── the seeded price cache ───────────────────────────────────────────────────
def _cache_bars(n=300, base=100.0, last="2026-12-17", nan_at=None):
    idx = pd.bdate_range(end=pd.Timestamp(last), periods=n)
    rows = []
    for i, d in enumerate(idx):
        c = base + math.sin(i / 6.0) * 3.0 + i * 0.01
        rows.append({"date": d.to_pydatetime(), "open": c - 0.2, "high": c + 0.8, "low": c - 0.9,
                     "close": c, "volume": 1e6 + i * 10})
    if nan_at is not None:
        rows[nan_at].update(close=float("nan"), high=float("inf"), volume=float("nan"))
    return rows


class _Coll:
    """price_cache stand-in: find / find_one read, every writer recorded."""

    def __init__(self):
        self.docs: dict = {}
        self.writes: list = []

    def find(self, q, *a, **k):
        want = set(((q or {}).get("symbol") or {}).get("$in") or [])
        return [copy.deepcopy(d) for s, d in self.docs.items() if s in want]

    def find_one(self, q, *a, **k):
        d = self.docs.get((q or {}).get("symbol"))
        return copy.deepcopy(d) if d else None

    def update_one(self, *a, **k):
        self.writes.append(("update_one", a))

    def replace_one(self, *a, **k):
        self.writes.append(("replace_one", a))

    def insert_one(self, *a, **k):
        self.writes.append(("insert_one", a))


@pytest.fixture
def cache(monkeypatch):
    coll = _Coll()
    st = {"coll": coll, "store_up": True, "provider": "up", "calls": {k: [] for k in SPIES},
          "snaps": {}, "snap_calls": [], "snap_raise": False, "zone_docs": {}, "zone_raise": False}

    def seed(sym, age_h=1.0, **kw):
        coll.docs[sym] = {"symbol": sym, "bars": _cache_bars(**kw),
                          "cached_at": int(time.time() - age_h * 3600)}

    real_load = P.load_prices

    def fetch(sym, period="2y"):
        st["calls"]["_fetch"].append(sym)
        if st["provider"] == "down":
            raise RuntimeError("provider down")
        d = coll.docs.get(sym)
        if not d:
            return None
        df = pd.DataFrame(d["bars"])
        df["date"] = pd.to_datetime(df["date"])
        return df.set_index("date")[["open", "high", "low", "close", "volume"]]

    def load(sym, *a, **k):
        st["calls"]["load_prices"].append(sym)
        return real_load(sym, *a, **k)

    def snap(syms):
        st["snap_calls"].append(list(syms))
        if st["snap_raise"]:
            raise RuntimeError("snapshot down")
        return {s: st["snaps"][s] for s in syms if s in st["snaps"]}

    def zones(syms, *a, **k):
        if st["zone_raise"]:
            raise RuntimeError("zone store down")
        return None, {s: copy.deepcopy(st["zone_docs"][s]) for s in syms if s in st["zone_docs"]}

    monkeypatch.setattr(P, "_get_mongo", lambda: coll if st["store_up"] else None)
    monkeypatch.setattr(P, "_fetch", fetch)
    monkeypatch.setattr(P, "_mongo_put", lambda s, df: st["calls"]["_mongo_put"].append(s))
    monkeypatch.setattr(P, "_parquet_put", lambda s, df: st["calls"]["_parquet_put"].append(s))
    monkeypatch.setattr(P, "_parquet_get", lambda s: st["calls"]["_parquet_get"].append(s) or None)
    monkeypatch.setattr(P, "load_prices", load)
    monkeypatch.setattr(P, "bulk_snapshot", snap)
    monkeypatch.setattr(zone_store, "load_latest", zones)
    monkeypatch.setattr(KL, "read_first_seen", lambda *a, **k: {})
    monkeypatch.setattr(B, "datetime", _Fixed)                  # the key-levels clock: Fri 12-18 11:00 ET
    st["seed"] = seed
    return st


def _no_spy_calls(st):
    return {k: v for k, v in st["calls"].items() if v} == {} and st["coll"].writes == []


def _client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    app = FastAPI()
    app.include_router(API.router)
    return TestClient(app)


def _get(q):
    return _client().get(CC.PATH + q)


def _skel(sym):
    return {"symbol": sym, "bars": [], "bands": [], "lines": [], "markers": [], "badges": [], "stats": []}


ZONE_A = _doc([(95.0, 97.0)], [(110.0, 112.0)], prev_close=100.0)


# ══ PIN FIRST (written + green before board.py was edited) ═══════════════════
DM_BANDS_GOLDEN = {
    "AAA": [{"kind": "demand", "lo": 97.0, "hi": 99.5, "label": "demand", "pad_lo": 96.03, "pad_pct": 1.0},
            {"kind": "supply", "lo": 110.0, "hi": 112.0, "label": "first lid"}],
    "BBB": [{"kind": "demand", "lo": 80.0, "hi": 85.0, "label": "demand", "pad_lo": 79.2, "pad_pct": 1.0},
            {"kind": "supply", "lo": 120.0, "hi": 125.0, "label": "first lid"}],
    "CCC": [{"kind": "demand", "lo": 98.0, "hi": 99.8, "label": "demand", "pad_lo": 97.02, "pad_pct": 1.0},
            {"kind": "supply", "lo": 104.0, "hi": 106.0, "label": "first lid"}],
    "DDD": [],
    "EEE": [],
}


def test_04_dm_builder_bands_are_the_literal_golden(dm_board):
    _std(dm_board)
    out = B.board(tab="dual_momentum", limit=80, min_tier="any")
    got = {t["symbol"]: t["bands"] for t in out["tiles"]}
    assert got == DM_BANDS_GOLDEN
    # key ORDER too — the extraction may not reshuffle a dict
    for sym, bands in got.items():
        assert [list(b) for b in bands] == [list(b) for b in DM_BANDS_GOLDEN[sym]]


def test_22_attach_bars_without_frames_passes_todays_keywords(monkeypatch):
    calls = []
    monkeypatch.setattr(B, "bars_for", lambda *a, **k: calls.append((a, k)) or [])
    tiles = [{"symbol": "AAA", "bars": []}, {"symbol": "BBB", "bars": [], "_bars": {"days": 90}}]
    B._attach_bars(tiles, 252, snaps={"AAA": {"price": 1.0}})
    assert len(calls) == 2
    for _a, k in calls:
        assert set(k) == {"days", "around", "pad_after", "snap", "frame_out"}
        assert "frame" not in k
    # a fixed-signature stub (the board-snapshot suites' shape) keeps working
    seen = []

    def fixed(symbol, days=None, around=None, pad_after=None, snap=None, frame_out=None):
        seen.append(symbol)
        return []

    monkeypatch.setattr(B, "bars_for", fixed)
    B._attach_bars([{"symbol": "AAA", "bars": []}], 252, snaps={})
    assert seen == ["AAA"]


# ══ positives ═════════════════════════════════════════════════════════════════
def test_01_compose_golden_two_symbols(cache):
    cache["seed"]("AAA")
    cache["seed"]("BBB", base=50.0)
    cache["zone_docs"] = {"AAA": ZONE_A}
    out = CC.compose(["AAA", "BBB"])
    assert out["bars"] == B.ZONE_BARS_MAX
    assert out["missing"] == [] and out["failed"] == []
    assert list(out["tiles"]) == ["AAA", "BBB"]
    for t in out["tiles"].values():
        assert tuple(t) == CC.TILE_KEYS
        assert len(t["bars"]) == B.ZONE_BARS_MAX
        assert [c["tone"] for c in t["curves"]] == [tone for tone, *_ in B.MA_SPECS] == ["ema9", "sma20", "sma200"]
        assert t["vol_avg"]["period"] == B.VOL_AVG_PERIOD
        assert t["markers"] == []
    assert [b["kind"] for b in out["tiles"]["AAA"]["bands"]] == ["demand", "supply"]
    assert out["tiles"]["BBB"]["bands"] == []
    assert _no_spy_calls(cache)


def test_02_frames_fed_equals_load_prices_fed_on_a_fresh_doc(cache):
    cache["seed"]("AAA", age_h=1.0)
    frames = B._burst_frames(["AAA"])
    fed, loaded = _skel("AAA"), _skel("AAA")
    B._attach_bars([fed], B.ZONE_BARS_MAX, snaps={}, frames=frames)
    assert cache["calls"]["load_prices"] == []
    B._attach_bars([loaded], B.ZONE_BARS_MAX, snaps={})
    assert cache["calls"]["load_prices"] == ["AAA"]            # the legacy path really loaded
    assert len(fed["bars"]) == B.ZONE_BARS_MAX
    assert fed["bars"] == loaded["bars"]
    assert fed["curves"] == loaded["curves"]
    assert fed["vol_avg"] == loaded["vol_avg"]
    # bands = the DM helper over the DM zone read
    cache["zone_docs"] = {"AAA": ZONE_A}
    out = CC.compose(["AAA"])
    px = fed["bars"][-1]["c"]
    want = B.dm_zone_bands(DMT.zone_read(px, copy.deepcopy(ZONE_A), None, prev_close=100.0))
    assert want and out["tiles"]["AAA"]["bands"] == want


def test_03_dm_zone_bands_units():
    dem = {"lo": 97.0, "hi": 99.5}
    # demand only (no room)
    assert B.dm_zone_bands({"demand": dem, "room": None}) == [
        {"kind": "demand", "lo": 97.0, "hi": 99.5, "label": "demand", **LP.pad_fields(dem)}]
    # demand + first lid
    got = B.dm_zone_bands({"demand": dem, "room": {"target_lo": 110, "target_hi": 112}})
    assert got[1] == {"kind": "supply", "lo": 110.0, "hi": 112.0, "label": "first lid"}
    assert len(got) == 2
    # a padded band carries the served pad
    pf = LP.pad_fields(dem)
    assert pf, "the pad is live"
    assert {k: got[0][k] for k in pf} == pf
    assert list(got[0])[:4] == ["kind", "lo", "hi", "label"]


def test_05_key_lines_appended_block_not_served(cache, monkeypatch):
    cache["seed"]("AAA")
    seen = []
    real = KL.tile_block

    def spy(sym, df, **kw):
        seen.append((sym, df is not None))
        return real(sym, df, **kw)

    monkeypatch.setattr(KL, "tile_block", spy)
    out = CC.compose(["AAA"])
    t = out["tiles"]["AAA"]
    assert seen == [("AAA", True)]                              # fed the step-2 frame
    assert "key_levels" not in t and "badges" not in t and "stats" not in t
    assert any(ln.get("tone") in (KL.TONE, KL.TONE_BROKEN) for ln in t["lines"])
    assert "key_levels_rule" not in out


def test_06_route_200_dedupe_upper_request_order(cache):
    for s in ("BBB", "AAA", "DDD"):
        cache["seed"](s)
    cache["seed"]("CCC")
    r = _get("?symbols= bbb,aaa,ZZZ,bbb, ,ddd,yyy,ccc")
    assert r.status_code == 200
    body = r.json()
    assert list(body["tiles"]) == ["BBB", "AAA", "DDD", "CCC"]
    assert body["missing"] == ["ZZZ", "YYY"]
    assert body["failed"] == []
    assert len(cache["snap_calls"]) == 1 and sorted(cache["snap_calls"][0]) == ["AAA", "BBB", "CCC", "DDD"]


# ══ negatives ═════════════════════════════════════════════════════════════════
def _ttl_age_h():
    return P.CACHE_TTL_SEC / 3600 + 1                           # 21 h at today's 20 h TTL


def test_07_expired_doc_provider_up_serves_cached_no_fetch_no_write(cache):
    cache["seed"]("WEN", age_h=_ttl_age_h())
    cache["provider"] = "up"
    out = CC.compose(["WEN"])
    assert len(out["tiles"]["WEN"]["bars"]) == B.ZONE_BARS_MAX
    assert {k: len(v) for k, v in cache["calls"].items()} == {k: 0 for k in SPIES}
    assert cache["coll"].writes == []


def test_08_expired_doc_provider_down_still_served(cache):
    cache["seed"]("WEN", age_h=_ttl_age_h())
    cache["provider"] = "down"
    out = CC.compose(["WEN"])
    assert len(out["tiles"]["WEN"]["bars"]) == B.ZONE_BARS_MAX
    assert "WEN" not in out["missing"] and "WEN" not in out["failed"]
    assert _no_spy_calls(cache)


def test_09_ttl_plays_no_part(cache):
    cache["seed"]("WEN", age_h=_ttl_age_h())
    old = CC.compose(["WEN"])["tiles"]["WEN"]
    cache["seed"]("WEN", age_h=1.0)
    fresh = CC.compose(["WEN"])["tiles"]["WEN"]
    assert old == fresh


def test_10_unknown_symbol_is_missing_and_never_loaded(cache):
    cache["seed"]("AAA")
    out = CC.compose(["ZZZZ", "AAA"])
    assert out["missing"] == ["ZZZZ"]
    assert "ZZZZ" not in out["tiles"] and out["failed"] == []
    for k in SPIES:
        assert "ZZZZ" not in cache["calls"][k]
    assert _no_spy_calls(cache)


def test_11_cached_frame_with_no_bars_is_failed_not_missing(cache, monkeypatch):
    cache["seed"]("AAA")
    cache["seed"]("BBB")
    real = B.bars_for

    def flaky(symbol, *a, **k):
        if symbol == "BBB":
            raise RuntimeError("engine fault")
        return real(symbol, *a, **k)

    monkeypatch.setattr(B, "bars_for", flaky)
    out = CC.compose(["BBB", "AAA"])
    assert out["failed"] == ["BBB"]
    assert "BBB" not in out["missing"] and "BBB" not in out["tiles"]
    assert list(out["tiles"]) == ["AAA"]


def test_12_store_down_is_503_and_no_snapshot(cache):
    cache["store_up"] = False
    with pytest.raises(CC.StoreDown):
        CC.compose(["AAA"])
    r = _get("?symbols=AAA,BBB")
    assert r.status_code == 503 and r.json() == {"detail": CC.STORE_DOWN_TEXT}
    assert cache["snap_calls"] == []
    # store up, every symbol unknown: 200, all missing, no raise
    cache["store_up"] = True
    r = _get("?symbols=QQQQ,RRRR")
    assert r.status_code == 200
    assert r.json() == {"bars": B.ZONE_BARS_MAX, "tiles": {}, "missing": ["QQQQ", "RRRR"], "failed": []}


def test_12b_store_up_probe_swallows_a_fault(monkeypatch):
    def boom():
        raise RuntimeError("x")
    monkeypatch.setattr(P, "_get_mongo", boom)
    assert CC.store_up() is False


def test_13_short_history_served_as_is(cache):
    cache["seed"]("NEWB", n=90)
    out = CC.compose(["NEWB"])
    t = out["tiles"]["NEWB"]
    assert len(t["bars"]) == 90
    assert [c["tone"] for c in t["curves"]] == ["ema9", "sma20"]          # 200 SMA absent, as the engine gives it
    json.dumps(out, allow_nan=False)


def test_14_snapshot_fault_still_200(cache):
    cache["seed"]("AAA")
    cache["snap_raise"] = True
    r = _get("?symbols=AAA")
    assert r.status_code == 200
    assert len(r.json()["tiles"]["AAA"]["bars"]) == B.ZONE_BARS_MAX


def test_15_zone_store_fault_and_no_doc_draw_no_band(cache):
    cache["seed"]("AAA")
    cache["seed"]("BBB")
    cache["zone_docs"] = {"AAA": ZONE_A}
    cache["zone_raise"] = True
    out = CC.compose(["AAA", "BBB"])
    assert out["tiles"]["AAA"]["bands"] == [] and out["tiles"]["BBB"]["bands"] == []
    cache["zone_raise"] = False
    out = CC.compose(["AAA", "BBB"])
    assert out["tiles"]["AAA"]["bands"] and out["tiles"]["BBB"]["bands"] == []
    assert len(out["tiles"]["BBB"]["bars"]) == B.ZONE_BARS_MAX


def test_16_key_levels_failing_for_one_tile(cache, monkeypatch):
    cache["seed"]("AAA")
    cache["seed"]("BBB")
    real = KL.tile_block

    def flaky(sym, df, **kw):
        if sym == "BBB":
            raise RuntimeError("kl fault")
        return real(sym, df, **kw)

    monkeypatch.setattr(KL, "tile_block", flaky)
    out = CC.compose(["AAA", "BBB"])
    bbb = out["tiles"]["BBB"]
    assert len(bbb["bars"]) == B.ZONE_BARS_MAX
    assert not any(ln.get("tone") in (KL.TONE, KL.TONE_BROKEN) for ln in bbb["lines"])
    assert any(ln.get("tone") in (KL.TONE, KL.TONE_BROKEN) for ln in out["tiles"]["AAA"]["lines"])
    # the whole key-levels attach throwing costs no tile either
    monkeypatch.setattr(B, "attach_key_levels", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
    out = CC.compose(["AAA", "BBB"])
    assert list(out["tiles"]) == ["AAA", "BBB"]


def test_17_nan_inf_row_answers_strict_json(cache):
    cache["seed"]("AAA", nan_at=280)
    r = _get("?symbols=AAA")
    assert r.status_code == 200
    assert "NaN" not in r.text and "Infinity" not in r.text
    body = json.loads(r.text)
    json.dumps(body, allow_nan=False)
    assert len(body["tiles"]["AAA"]["bars"]) == B.ZONE_BARS_MAX


def test_18_over_cap_is_413_whole(cache, monkeypatch):
    called = []
    monkeypatch.setattr(CC, "compose", lambda syms: called.append(syms) or {})
    syms = ",".join(f"S{i}" for i in range(B.LIMIT_MAX + 1))
    r = _get("?symbols=" + syms)
    assert r.status_code == 413
    assert r.json() == {"detail": CC.too_many_text(B.LIMIT_MAX + 1, B.LIMIT_MAX)}
    assert called == [] and cache["snap_calls"] == []
    # exactly at the cap passes through
    syms = ",".join(f"S{i}" for i in range(B.LIMIT_MAX))
    assert _get("?symbols=" + syms).status_code == 200 and len(called) == 1


@pytest.mark.parametrize("q", ["", "?symbols=", "?symbols=,,,", "?symbols=%20%20", "?symbols=%20,%20,"])
def test_19_bad_query_is_422(cache, q):
    r = _get(q)
    assert r.status_code == 422
    assert r.json() == {"detail": CC.BAD_QUERY_TEXT}
    assert cache["snap_calls"] == []


def test_20_direct_call_with_query_default_is_422():
    r = asyncio.run(API.chart_maps_card_charts())
    assert r.status_code == 422
    assert json.loads(r.body) == {"detail": CC.BAD_QUERY_TEXT}
    assert CC.parse(None) == [] and CC.parse(["AAA"]) == []
    assert CC.parse(" aaa , bbb,AAA ") == ["AAA", "BBB"]


@pytest.mark.parametrize("zone", [None, "x", 5, [], {}, {"demand": None}, {"demand": "x"},
                                  {"room": {"target_lo": 1, "target_hi": 2}}])
def test_21_dm_zone_bands_never_raises_empty(zone):
    assert B.dm_zone_bands(zone) == []


@pytest.mark.parametrize("room", [None, "x", {"target_lo": float("nan"), "target_hi": 112.0},
                                  {"target_lo": 110.0, "target_hi": float("nan")}, {"target_lo": 110.0}])
def test_21_dm_zone_bands_bad_room_is_demand_only(room):
    got = B.dm_zone_bands({"demand": {"lo": 97.0, "hi": 99.5}, "room": room})
    assert [b["kind"] for b in got] == ["demand"]


def test_23_empty_frames_map_loads_nothing(cache, monkeypatch):
    called = []
    monkeypatch.setattr(B, "bars_for", lambda *a, **k: called.append(a) or [{"t": "x"}])
    tiles = [_skel("AAA"), _skel("BBB")]
    B._attach_bars(tiles, B.ZONE_BARS_MAX, snaps={}, frames={})
    assert [t["bars"] for t in tiles] == [[], []]
    assert called == [] and cache["calls"]["load_prices"] == []


def test_24_bars_for_with_a_frame_never_loads(monkeypatch):
    from chart_maps import support as SUP
    loads, deep = [], []
    df = _frame(n=600)
    monkeypatch.setattr(P, "load_prices", lambda s, *a, **k: loads.append(s) or df)
    monkeypatch.setattr(SUP, "_frame_for", lambda *a, **k: deep.append(a) or (df, None, None, df))
    got = B.bars_for("X", days=B.ZONE_BARS_MAX, snap={}, frame=df)
    assert len(got) == B.ZONE_BARS_MAX and loads == []
    got = B.bars_for("X", days=B.BARS_MAX, snap={}, frame=df)
    assert len(got) == len(df) and loads == [] and deep == []
    # NEGATIVE: no frame -> today's path, one load
    B.bars_for("X", days=B.ZONE_BARS_MAX, snap={})
    assert loads == ["X"] and deep == []


def test_25_handed_frame_is_not_mutated():
    # an appending snapshot
    df = _frame()
    before = df.copy(deep=True)
    got = B.bars_for("CHPT", days=B.ZONE_BARS_MAX, snap=SNAP, frame=df)
    assert len(got) == len(df) + 1 and got[-1]["c"] == SNAP["close"]
    pd.testing.assert_frame_equal(df, before)
    # an after-hours adjusting snapshot
    df = _frame(last="2026-09-03")
    before = df.copy(deep=True)
    ah = {**SNAP, "last_trade_price": 9.40, "last_trade_ts_ms": _stamp(2026, 9, 3, 18, 0)}
    got = B.bars_for("CHPT", days=B.ZONE_BARS_MAX, snap=ah, frame=df)
    assert len(got) == len(df) and got[-1]["c"] == 9.40
    pd.testing.assert_frame_equal(df, before)
    # frame_out hands back a frame, never the caller's object
    df = _frame()
    out: list = []
    B.bars_for("CHPT", days=B.ZONE_BARS_MAX, snap=SNAP, frame=df, frame_out=out)
    assert out and out[0] is not df


# ══ source guards ═════════════════════════════════════════════════════════════
def test_26_source_guards_card_charts():
    src = SRC.read_text()
    assert not _WRITERS.search(src), _WRITERS.search(src)
    assert not re.search(r"\b252\b|\b80\b", src)
    imports = "\n".join(ln for ln in src.splitlines() if re.match(r"\s*(from|import)\s", ln))
    assert not re.search(r"alert_gates|notifier|scanner", imports)
    assert not re.search(r"bounc", src, re.I)
    assert src.count("_attach_bars(") == 1
    call = src[src.index("_attach_bars("):]
    call = call[:call.index("\n")]
    assert "frames=frames" in call
    assert "dm_zone_bands(" in src and "_burst_frames(" in src


def test_26b_the_guard_regex_bites():
    for probe in ("prices.load_prices(s)", "B.bars_for(s)", "P._mongo_put(s, df)", "coll.update_one({})"):
        assert _WRITERS.search(probe), probe


def test_27_route_slice_guard():
    src = API_SRC.read_text()
    i = src.index('@router.get("/chart-maps/card-charts")')
    handler = src[i:]
    assert "\n@router." not in handler                          # after every existing route
    for needle in ("asyncio.to_thread", "_scrub", "status_code=413", "status_code=422", "status_code=503",
                   "CC.compose", "CC.StoreDown"):
        assert needle in handler, needle
    assert "board_mod.board(" not in handler and "bars_for(" not in handler
    assert CC.PATH == "/chart-maps/card-charts"
    assert [r.path for r in API.router.routes].count(CC.PATH) == 1


def test_29_constants_read_by_name():
    assert CC.bars() == B.ZONE_BARS_MAX
    assert CC.cap() == B.LIMIT_MAX
    assert CC.too_many_text(81, 80) == "up to 80 symbols per chart read — 81 sent"
