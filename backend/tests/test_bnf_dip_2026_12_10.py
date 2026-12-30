"""🇯🇵 BNF 25-day dip — the detector (chart_maps.bnf_dip) and the tab (chart_maps.bnf_dip_tab), 2026-12-10.

Spec bnftab §4.2: D1-D11 (detector), T1-T17 (tab), X1 (tab detector == study detector). Synthetic frames only; every
bar is dated by walking KL.prev_market_day back from the session, so no bar lands on a holiday.
Fixture: tests/fixtures/bnf_dip_served_2026_12_10.json — rewrite with BNF_FIXTURE_WRITE=1.
"""
from __future__ import annotations

import ast
import asyncio
import copy
import io
import json
import math
import os
import re
import tokenize
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from chart_maps import bnf_dip as BD
from chart_maps import bnf_dip_tab as BT
from chart_maps import fallen_tab as FAL
from chart_maps import oversold_tab as OT
from supply_demand import key_levels as KL

BACKEND = Path(__file__).resolve().parents[1]
FIXTURE = BACKEND / "tests" / "fixtures" / "bnf_dip_served_2026_12_10.json"
MEASURED = BACKEND / "scripts" / "bnf_25dma_measured.json"
SESSION = date(2026, 12, 10)
PREV = KL.prev_market_day(SESSION)
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=KL.ET)
SCAN_TS = datetime(2026, 12, 9, 16, 32, tzinfo=KL.ET).timestamp()
FIXED_TS = datetime(2026, 12, 10, 6, 0, tzinfo=KL.ET).timestamp()
BANNED = "b" + "ounce"


# ---------------------------------------------------------------------------
# synthetic inputs
# ---------------------------------------------------------------------------
def _days(n, end=PREV):
    return BT.session_days(end, n)


def _frame(rows, dates):
    """rows = [(open, high, low, close, volume)]; dates = one per row."""
    o, h, lo, c, v = (list(x) for x in zip(*rows))
    return pd.DataFrame({"open": o, "high": h, "low": lo, "close": c, "volume": v},
                        index=pd.DatetimeIndex([pd.Timestamp(d) for d in dates]))


def _last_close(dev, base):
    """The close whose dev against a SMA_N average of (SMA_N-1) x base and itself is `dev`."""
    k = BD.SMA_N - 1
    return k * base * (1 + dev) / (k + 1 - (1 + dev))


def _dip_frame(dev=-0.30, volx=3.0, wick=0.7, n=60, base=100.0, vol0=1e6, dates=None, end=PREV):
    """n bars: flat at `base`, then a last bar `dev` under the average with volume `volx` x and lower wick `wick`."""
    rows = [(base, base * 1.01, base * 0.99, base, vol0)] * (n - 1)
    c = _last_close(dev, base)
    r = 0.1 * c
    lo = c - wick * r
    rows.append((c, lo + r, lo, c, vol0 * volx))
    return _frame(rows, dates or _days(n, end))


def _flat_frame(n=60, base=100.0, vol0=1e6, end=PREV):
    return _frame([(base, base * 1.01, base * 0.99, base, vol0)] * n, _days(n, end))


def _rand_frame(seed, n=160, end=PREV):
    rng = np.random.default_rng(seed)
    r = rng.normal(0, 0.05, n)
    crash = rng.random(n) < 0.06
    r[crash] -= 0.22
    c = 50 * np.exp(np.cumsum(r))
    o = c * np.exp(rng.normal(0, 0.02, n))
    hi = np.maximum(o, c) * (1 + rng.uniform(0, 0.04, n))
    lo = np.minimum(o, c) * (1 - rng.uniform(0, 0.15, n))
    v = rng.lognormal(13, 0.4, n)
    v[crash] *= 4
    return _frame(list(zip(o, hi, lo, c, v)), _days(n, end))


def _srow(sym, *, etf=False, name=None):
    return {"symbol": sym, "name": name or f"{sym} Inc", "is_etf": etf, "stage": {"stage": 4, "label": "x"}}


def _scan(rows=(), ts=SCAN_TS):
    return {"generated_at": ts, "all_results": [r if isinstance(r, dict) else _srow(r) for r in rows],
            "permanent_failures": []}


def _build(scan, frames, session=SESSION, calls=None):
    def _ff(syms):
        if calls is not None:
            calls.append(list(syms))
        return {s: frames[s] for s in syms if s in frames}
    return BT.build(session, scan_fn=lambda: scan, frames_fn=_ff)


def _syms(v, section=None):
    return [r["symbol"] for r in v["rows"] if section is None or r["section"] == section]


def _strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for k, v in o.items():
            yield str(k)
            yield from _strings(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from _strings(v)


def _rerun_dict(**over):
    """A hand-built re-run json of the spec 3.B.5 shape (numbers made up for the test)."""
    m = json.loads(MEASURED.read_text(encoding="utf-8"))
    m.update({"study": "bnf_25dma_quick_rerun", "verdict": None, "run_date": "2026-12-10", "end": "2026-12-09",
              "universe_n": 2001, "frames_read": 1990, "eligible_names": 1901, "universe_source": "the dump",
              "diff_single_draw": False, "results": None, "ask": None, "years_max": None})
    m["primary"] = dict(m["primary"], n=241, avg_pct=2.47, ci_pct=[0.31, 4.88])
    m["path_check"] = {"crosses_hole_n": 3, "unchecked_n": 7, "calendar_from": "2025-01-01",
                       "clean": {"n": 231, "avg_pct": 1.83, "ci_pct": [-0.22, 3.91]},
                       "trades": [["REPL", "2026-07-29", 110.1], ["CAPR", "2025-06-23", 46.9], ["ZZZ", "2025-03-03", 4.0]]}
    m["multi_seed"] = {"seeds": 20, "first_seed": 9, "diff_mean_pct": 1.41, "diff_min_pct": 0.87,
                       "diff_max_pct": 1.99, "above_zero": 11}
    m["multi_seed_clean"] = {"seeds": 20, "first_seed": 9, "n": 231, "diff_mean_pct": 1.07, "diff_min_pct": 0.52,
                             "diff_max_pct": 1.63, "above_zero": 4}
    m.update(over)
    return m


@pytest.fixture(autouse=True)
def _fresh_memo(monkeypatch):
    monkeypatch.setattr(BT, "_memo", {})
    monkeypatch.setattr(BT, "_warming", set())
    monkeypatch.setattr(BT, "_failures", {})
    monkeypatch.setattr(BT, "_warm_started", {})
    monkeypatch.setattr(BT, "RERUN_FILE", BACKEND / "tests" / "fixtures" / "no_such_bnf_rerun.json")


# ---------------------------------------------------------------------------
# D. the detector
# ---------------------------------------------------------------------------
def _src_line(mod, name):
    src = Path(mod.__file__).read_text(encoding="utf-8")
    return [ln for ln in src.splitlines() if ln.startswith(f"{name} =")][0]


def test_D1_constants():
    assert (BD.SMA_N, BD.DEV_MIN_PCT, BD.VOL_N, BD.VOL_MULT, BD.WICK_MIN_FRAC) == (25, 20.0, 20, 2.0, 0.5)
    assert BD.MIN_BARS == BD.SMA_N + BD.VOL_N
    for k in ("VOL_N", "VOL_MULT", "WICK_MIN_FRAC"):
        ln = _src_line(BD, k)
        assert "Cheetah default" in ln and "HIS CALL" in ln, ln
    for k in ("SMA_N", "DEV_MIN_PCT"):
        assert "BNF" in _src_line(BD, k)
    assert "MIN_BARS = SMA_N + VOL_N" in _src_line(BD, "MIN_BARS")


def test_D2_boundaries_built_with_the_engines_own_expressions():
    p = BD.prep(_dip_frame(dev=-0.25, volx=3.0, wick=0.7))
    dev = float(p["dev"].iloc[-1])
    assert bool(BD.dip_mask(p, dev_min=-dev).iloc[-1]) is True                         # at the cut
    assert bool(BD.dip_mask(p, dev_min=np.nextafter(-dev, 1.0)).iloc[-1]) is False     # a hair shallower than the cut
    vx = float(p["volx"].iloc[-1])
    assert bool(BD.signal_mask(p, vol_mult=vx).iloc[-1]) is True
    assert bool(BD.signal_mask(p, vol_mult=np.nextafter(vx, 99.0)).iloc[-1]) is False
    wk = float(p["wick"].iloc[-1])
    assert bool(BD.signal_mask(p, wick_min=wk).iloc[-1]) is True
    assert bool(BD.signal_mask(p, wick_min=np.nextafter(wk, 9.0)).iloc[-1]) is False
    # the constants themselves, on exactly representable bars: volx == 2.0 and wick == 0.5
    rows = [(110.0, 111.0, 109.0, 110.0, 1e6)] * 59 + [(80.0, 81.0, 79.0, 80.0, 2e6)]
    at = BD.read_last(_frame(rows, _days(60)))
    assert at["vol_x"] == BD.VOL_MULT and at["wick_pct"] == BD.WICK_MIN_FRAC * 100 and at["signal"] is True
    under_v = rows[:-1] + [(80.0, 81.0, 79.0, 80.0, 1.999999e6)]
    rv = BD.read_last(_frame(under_v, _days(60)))
    assert rv["dip"] is True and rv["signal"] is False
    under_w = rows[:-1] + [(80.0, 81.0, 79.000001, 80.0, 2e6)]
    rw = BD.read_last(_frame(under_w, _days(60)))
    assert rw["dip"] is True and rw["signal"] is False


def _oracle_prep(f):
    """VERBATIM eod-audits/research/2026-12-09_bnf_25dma_quick/bnf.py:17-26 (before its dropna)."""
    f = f.sort_index().copy()
    f = f[~f.index.duplicated(keep="last")]
    c = f["close"]
    f["sma"] = c.rolling(25).mean()
    f["dev"] = c / f["sma"] - 1
    f["av20"] = f["volume"].rolling(20).mean().shift(1)
    rng = (f["high"] - f["low"]).replace(0, np.nan)
    f["wick"] = (np.minimum(f["open"], c) - f["low"]) / rng
    f["volx"] = f["volume"] / f["av20"]
    return f


def test_D3_frozen_oracle_equals_the_engine():
    n_sig = 0
    for seed in range(8):
        f = _rand_frame(seed)
        o, p = _oracle_prep(f), BD.prep(f)
        assert list(o.index) == list(p.index)
        for col in BD.COLS:
            np.testing.assert_array_equal(o[col].to_numpy(float), p[col].to_numpy(float), err_msg=col)
        kept = o["sma"].notna() & o["av20"].notna()                       # the rows bnf.py:27 kept
        D, V, W = o["dev"].to_numpy(), o["volx"].to_numpy(), o["wick"].to_numpy()
        want = np.array([not (D[i] > -0.20) and V[i] >= 2.0 and W[i] >= 0.5 for i in range(len(o))])   # bnf.py:52-53
        got = BD.signal_mask(p).to_numpy(bool)
        k = kept.to_numpy()
        assert (got[k] == want[k]).all()
        n_sig += int(got[k].sum())
    assert n_sig >= 3, "the seeded frames must exercise the signal"


def test_D4_NEGATIVE_zero_range_day():
    f = _dip_frame(dev=-0.30)
    c = float(f["close"].iloc[-1])
    f.iloc[-1, f.columns.get_loc("high")] = c
    f.iloc[-1, f.columns.get_loc("low")] = c
    f.iloc[-1, f.columns.get_loc("open")] = c
    r = BD.read_last(f)
    assert r["wick_pct"] is None and r["signal"] is False and r["dip"] is True


def test_D5_NEGATIVE_average_volume_missing():
    f = _dip_frame(dev=-0.30)
    f.iloc[-5, f.columns.get_loc("volume")] = np.nan
    r = BD.read_last(f)
    assert r["vol_x"] is None and r["signal"] is False and r["dip"] is True


def test_D6_NEGATIVE_average_volume_zero_is_unknown_never_inf():
    f = _dip_frame(dev=-0.30, volx=5.0)
    f.iloc[-21:-1, f.columns.get_loc("volume")] = 0.0
    p = BD.prep(f)
    assert not np.isinf(p["volx"].to_numpy(float)).any()
    r = BD.read_last(f)
    assert r["vol_x"] is None and r["signal"] is False
    o = _oracle_prep(f)
    assert np.isinf(o["volx"].iloc[-1]), "the 12-09 code read this as infinite (the trap the guard closes)"


@pytest.mark.parametrize("bad", ["inverted", "open_nan", "body_under_low"])
def test_D7_NEGATIVE_bad_bars(bad):
    f = _dip_frame(dev=-0.30)
    j = f.columns.get_loc
    if bad == "inverted":
        lo, hi = float(f["low"].iloc[-1]), float(f["high"].iloc[-1])
        f.iloc[-1, j("high")], f.iloc[-1, j("low")] = lo, hi
    elif bad == "open_nan":
        f.iloc[-1, j("open")] = np.nan
    else:
        f.iloc[-1, j("open")] = float(f["low"].iloc[-1]) * 0.9
    r = BD.read_last(f)
    assert r["wick_pct"] is None and r["signal"] is False


def test_D8_NEGATIVE_close_equals_low():
    f = _dip_frame(dev=-0.30)
    c = float(f["close"].iloc[-1])
    f.iloc[-1, f.columns.get_loc("low")] = c
    f.iloc[-1, f.columns.get_loc("high")] = c * 1.1
    with np.errstate(all="raise"):
        r = BD.read_last(f)
    assert r["signal"] is False and r["risk_pct"] is None and r["reward_risk"] is None


def test_D9_no_nan_or_inf_ever():
    rng = np.random.default_rng(7)
    for k in range(200):
        f = _rand_frame(1000 + k, n=int(rng.integers(1, 90)))
        if k % 5 == 0:
            f.iloc[rng.integers(len(f)), f.columns.get_loc("volume")] = np.nan
        if k % 7 == 0:
            f.iloc[-1, f.columns.get_loc("high")] = f["low"].iloc[-1]
        r = BD.read_last(f)
        for key, v in r.items():
            assert v is None or isinstance(v, bool) or (isinstance(v, (int, float)) and math.isfinite(v)), (key, v)
    assert BD.read_last(_flat_frame().iloc[:0]) is None and BD.read_last(None) is None


def test_D10_signal_maths():
    f = _dip_frame(dev=-0.30, volx=3.0, wick=0.7)
    p = BD.prep(f)
    r = BD.read_last(f)
    c, lo, sma = (float(p[k].iloc[-1]) for k in ("close", "low", "sma"))
    assert r["signal"] is True
    assert (r["entry"], r["stop"], r["target"]) == (round(c, 4), round(lo, 4), round(sma, 4))
    assert r["risk_pct"] == round((1 - lo / c) * 100, 2)
    assert r["reward_pct"] == round((sma / c - 1) * 100, 2)
    assert r["reward_risk"] == round((sma / c - 1) / (1 - lo / c), 2)
    w = BD.read_last(_dip_frame(dev=-0.30, volx=1.0))
    assert w["dip"] is True and w["signal"] is False
    assert all(w[k] is None for k in ("entry", "stop", "target", "risk_pct", "reward_pct", "reward_risk"))


def test_D11_prep_drops_nothing():
    f = _rand_frame(3, n=120)
    f.iloc[30, f.columns.get_loc("volume")] = np.nan
    f.iloc[50:75, f.columns.get_loc("volume")] = 0.0
    dup = pd.concat([f, f.iloc[[10]]])
    p = BD.prep(dup)
    assert len(p) == len(f) == len(dup) - 1
    assert p["av20"].isna().sum() > 25                                      # the holes are unknown, not removed


# ---------------------------------------------------------------------------
# T. the tab
# ---------------------------------------------------------------------------
def test_T1_read_order():
    assert BT.read_one("A", None, SESSION)["state"] == "no_bars"
    short = BT.read_one("A", _flat_frame(n=BD.MIN_BARS - 1), SESSION)
    assert short["state"] == "short" and str(BD.MIN_BARS - 1) in short["reason"] and str(BD.MIN_BARS) in short["reason"]
    assert BT.read_one("A", _dip_frame(n=BD.MIN_BARS), SESSION)["state"] == "ok"
    old_end = KL.prev_market_day(PREV)
    stale = BT.read_one("A", _dip_frame(end=old_end), SESSION)
    assert stale["state"] == "stale" and old_end.isoformat() in stale["reason"]
    jump = _flat_frame()
    jump.iloc[-10:, :4] = jump.iloc[-10:, :4] * (FAL.GLITCH_RATIO + 1)
    sus = BT.read_one("A", jump, SESSION)
    assert sus["state"] == "suspect" and "in one session" in sus["reason"]
    both = _flat_frame(end=old_end)
    both.iloc[-10:, :4] = both.iloc[-10:, :4] * (FAL.GLITCH_RATIO + 1)
    assert BT.read_one("A", both, SESSION)["state"] == "stale"


def test_T2_NEGATIVE_todays_and_future_bars_are_never_read():
    for extra in (SESSION, SESSION + timedelta(days=1)):
        base = _flat_frame()
        sig = _dip_frame(dates=_days(59) + [extra])                 # the signal bar is dated today / the future
        f = pd.concat([base, sig.iloc[[-1]]])
        assert bool(BD.read_last(f)["signal"]) is True, "unread, that bar WOULD be a signal"
        r = BT.read_one("A", f, SESSION)
        assert r["state"] == "ok" and r["as_of"] == PREV.isoformat()
        assert r["signal"] is False and r["dip"] is False


def _t3_inputs():
    frames = {"SIGB": _dip_frame(dev=-0.25), "SIGA": _dip_frame(dev=-0.25), "SIGD": _dip_frame(dev=-0.40),
              "W1": _dip_frame(dev=-0.22, volx=1.0), "W2": _dip_frame(dev=-0.35, wick=0.2),
              "NEAR": _dip_frame(dev=-0.199, volx=3.0), "FLAT": _flat_frame()}
    return frames, _scan(list(frames))


def test_T3_sections_and_order():
    frames, scan = _t3_inputs()
    v = BT.view(_build(scan, frames))
    assert _syms(v) == ["SIGD", "SIGA", "SIGB", "W2", "W1"]
    assert [r["section"] for r in v["rows"]] == ["signal"] * 3 + ["watch"] * 2
    assert "NEAR" not in _syms(v) and "FLAT" not in _syms(v)
    assert [s["key"] for s in v["sections"]] == list(BT.DISPLAY_SECTIONS)
    assert [s["count"] for s in v["sections"]] == [3, 2, 0]


def test_T4_counts():
    frames, scan = _t3_inputs()
    frames["OLD"] = _dip_frame(end=KL.prev_market_day(PREV))
    frames["TINY"] = _flat_frame(n=10)
    scan = _scan(list(frames) + ["NOBX"])
    v = BT.view(_build(scan, frames))
    c = v["counts"]
    assert c["universe"] == c["read"] + c["no_bars"] + c["short"] + c["stale"] + c["suspect"] == 10
    assert (c["no_bars"], c["short"], c["stale"]) == (1, 1, 1)
    assert c["signal"] + c["watch"] == len(v["rows"])
    assert c["gappy_listed"] <= c["gappy"] <= c["read"]
    held = {u["symbol"] for u in v["unread"]}
    assert held == {"OLD", "TINY", "NOBX"} and not held & set(_syms(v))


def test_T5_unread_cap():
    many = [f"N{i:03d}" for i in range(BT.UNREAD_LINES_MAX + 3)]
    frames = {"A": _dip_frame()}
    v = BT.view(_build(_scan(["A"] + many), frames))
    assert v["counts"]["no_bars"] == len(many)
    assert len(v["unread"]) == BT.UNREAD_LINES_MAX and v["counts"]["unread_unnamed"] == 3
    assert [u["symbol"] for u in v["unread"]] == sorted(many)[:BT.UNREAD_LINES_MAX]


def _patch_sources(monkeypatch, scan, frames, calls=None):
    def _ff(syms):
        if calls is not None:
            calls.append(list(syms))
        return {s: frames[s] for s in syms if s in frames}
    monkeypatch.setattr(BT, "_scan_source", lambda: scan)
    monkeypatch.setattr(BT, "_frames_source", _ff)


def test_T6a_one_frames_pass_per_key(monkeypatch):
    calls, spawned = [], []
    _patch_sources(monkeypatch, _scan(["A"]), {"A": _dip_frame()}, calls)
    monkeypatch.setattr(BT, "_cache_key", lambda: "k1")
    monkeypatch.setattr(BT, "_spawn", lambda target, name: (spawned.append(name), target()))
    p1 = BT.served(now=NOW)
    n = len(calls)
    p2 = BT.served(now=NOW)
    assert p1["status"] == p2["status"] == "ready" and len(calls) == n == 1 and len(spawned) == 1
    assert _syms(p1) == _syms(p2) == ["A"]


def test_T6b_new_scan_key_serves_the_held_entry_with_one_spawn(monkeypatch):
    key = {"k": "k1"}
    _patch_sources(monkeypatch, _scan(["A"]), {"A": _dip_frame()})
    monkeypatch.setattr(BT, "_cache_key", lambda: key["k"])
    BT.cached_or_warm(now=NOW, sync=True)
    pending = []
    monkeypatch.setattr(BT, "_spawn", lambda target, name: pending.append(target))
    _patch_sources(monkeypatch, _scan(["A", "B"]), {"A": _dip_frame(), "B": _dip_frame(dev=-0.5)})
    key["k"] = "k2"
    outs = [BT.served(now=NOW) for _ in range(4)]
    assert all(o["status"] == "ready" and o["stale_scan"] is True and _syms(o) == ["A"] for o in outs)
    assert len(pending) == 1
    pending[0]()
    assert list(BT._memo) == [(SESSION.isoformat(), "k2")]
    fresh = BT.served(now=NOW)
    assert fresh["stale_scan"] is False and _syms(fresh) == ["B", "A"]


def test_T6c_NEGATIVE_new_session_never_serves_the_older_one(monkeypatch):
    _patch_sources(monkeypatch, _scan(["A"]), {"A": _dip_frame()})
    monkeypatch.setattr(BT, "_cache_key", lambda: "k1")
    BT.cached_or_warm(now=NOW, sync=True)
    pending = []
    monkeypatch.setattr(BT, "_spawn", lambda target, name: pending.append(target))
    later = datetime(2026, 12, 11, 12, 0, tzinfo=KL.ET)
    p = BT.served(now=later)
    assert p["status"] == "warming" and p["rows"] == [] and p["retry_sec"] == BT.WARM_RETRY_SEC
    pending[0]()
    assert list(BT._memo) == [("2026-12-11", "k1")]
    with BT._lock:
        assert BT._store(("2026-12-10", "k9"), {"built_ts": 1}) is False


def test_T6d_NEGATIVE_failed_build_errors_no_memo_no_second_spawn(monkeypatch):
    spawned = []
    monkeypatch.setattr(BT, "_cache_key", lambda: "k1")

    def _boom(session, **k):
        raise RuntimeError("frames down")
    monkeypatch.setattr(BT, "build", _boom)
    monkeypatch.setattr(BT, "_spawn", lambda target, name: (spawned.append(name), target()))
    p = BT.served(now=NOW)
    assert p["status"] == "error" and p["reason"] == "frames down" and p["rows"] == []
    assert BT._memo == {}
    BT.served(now=NOW)
    assert len(spawned) == 1
    assert set(p) >= {"counts", "sections", "lines", "thresholds", "measured", "rerun", "unread"}
    assert all(v == 0 for v in p["counts"].values())


def test_T6e_NEGATIVE_zero_frames_raise_and_are_not_memoised(monkeypatch):
    _patch_sources(monkeypatch, _scan(["A", "B"]), {})
    monkeypatch.setattr(BT, "_cache_key", lambda: "k1")
    with pytest.raises(RuntimeError):
        BT.cached_or_warm(now=NOW, sync=True)
    assert BT._memo == {}


def test_T6f_cold_non_sync_is_warming(monkeypatch):
    monkeypatch.setattr(BT, "_cache_key", lambda: "k1")
    monkeypatch.setattr(BT, "_spawn", lambda target, name: None)
    p = BT.served(now=NOW)
    assert p["status"] == "warming" and p["retry_sec"] == BT.WARM_RETRY_SEC and p["rows"] == []
    json.dumps(p, allow_nan=False)


def _client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from chart_maps import api as A
    app = FastAPI()
    app.include_router(A.router)
    return TestClient(app)


def test_T7_route(monkeypatch):
    class _FrozenNow(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.astimezone(tz) if tz is not None else NOW
    monkeypatch.setattr(BT, "datetime", _FrozenNow)
    _patch_sources(monkeypatch, _scan(["A"]), {"A": _dip_frame()})
    monkeypatch.setattr(BT, "_cache_key", lambda: "k1")
    monkeypatch.setattr(BT, "_spawn", lambda target, name: target())
    real = BT.view

    def _nan_view(entry):
        out = real(entry)
        out["rows"][0]["close"] = float("nan")
        out["rows"][0]["reward_risk"] = float("inf")
        return out
    monkeypatch.setattr(BT, "view", _nan_view)
    r = _client().get("/chart-maps/bnf-dip")
    assert r.status_code == 200 and "NaN" not in r.text and "Infinity" not in r.text
    body = r.json()
    assert body["status"] == "ready" and body["rows"][0]["close"] is None and body["rows"][0]["reward_risk"] is None


# ---------------------------------------------------------------------------
# T8. the measured lines, field for field
# ---------------------------------------------------------------------------
def _lines(m, r):
    return BT.measured_lines(m, r)


def _get(d, path):
    for k in path:
        d = d[k]
    return d


def _set(d, path, v):
    for k in path[:-1]:
        d = d[k]
    d[path[-1]] = v


M_FIELDS = [  # (path, line index) — every number lines 1-7 are built from
    (("run_date",), 0), (("universe_n",), 0), (("years_max",), 0), (("primary", "n"), 0),
    (("primary", "avg_pct"), 0), (("cost_pct",), 0), (("primary", "ci_pct", 0), 0), (("primary", "ci_pct", 1), 0),
    (("primary", "median_pct"), 0), (("primary", "won_pct"), 0), (("primary", "stop_pct"), 0),
    (("diff_vs_printed_placebo_pct",), 1), (("diff_vs_matched_pct",), 1),
    (("minus_top", 0, "k"), 2), (("minus_top", 0, "avg_pct"), 2), (("minus_top", 1, "ci_pct", 1), 2),
    (("halves", 0, "avg_pct"), 3), (("halves", 1, "ci_pct", 0), 3),
    (("depth_ladder", 0, "dev_pct"), 4), (("depth_ladder", 2, "avg_pct"), 4), (("depth_ladder", 3, "placebo_avg_pct"), 4),
    (("loose", "vol_mult"), 5), (("loose", "wick_pct"), 5), (("loose", "avg_pct"), 5), (("loose", "ci_pct", 0), 5),
    (("loose", "placebo_avg_pct"), 5), (("variants_looked_at",), 6)]
R_FIELDS = [
    (("run_date",), 7), (("end",), 7), (("frames_read",), 7), (("eligible_names",), 7), (("min_rows",), 7),
    (("primary", "n"), 7), (("primary", "avg_pct"), 7), (("primary", "ci_pct", 1), 7),
    (("multi_seed", "seeds"), 8), (("multi_seed", "diff_mean_pct"), 8), (("multi_seed", "diff_min_pct"), 8),
    (("multi_seed", "diff_max_pct"), 8), (("multi_seed", "above_zero"), 8),
    (("path_check", "crosses_hole_n"), 9), (("path_check", "clean", "n"), 9), (("path_check", "clean", "avg_pct"), 9),
    (("path_check", "clean", "ci_pct", 0), 9), (("path_check", "unchecked_n"), 9), (("path_check", "calendar_from"), 9)]


def _bump(v):
    if isinstance(v, str):
        return v[:-1] + ("7" if v[-1] != "7" else "8")
    if isinstance(v, int):
        return v + 3
    return round(v + 1.37, 2)


def test_T8a_every_measured_number_is_its_json_field():
    m = json.loads(MEASURED.read_text(encoding="utf-8"))
    r = _rerun_dict()
    got = _lines(m, r)
    assert len(got) == 10
    p = m["primary"]
    assert f"{p['n']} trades, {p['avg_pct']:+.2f}% a trade after {m['cost_pct']:g}% cost" in got[0]
    assert f"(95% CI {p['ci_pct'][0]:+.2f} to {p['ci_pct'][1]:+.2f}, by week)" in got[0]
    assert f"{m['universe_n']:,} by its notes" in got[0] and f"up to {m['years_max']:g} years" in got[0]
    a, b = sorted((m["diff_vs_printed_placebo_pct"], m["diff_vs_matched_pct"]))
    assert f"{a:+.2f}% and {b:+.2f}%" in got[1] and "CI" not in got[1]
    for it in m["minus_top"]:
        span = ", spans zero" if it["ci_pct"][0] < 0 < it["ci_pct"][1] else ""
        assert f"{it['k']} out {it['avg_pct']:+.2f}% (CI {it['ci_pct'][0]:+.2f} to {it['ci_pct'][1]:+.2f}{span})" in got[2]
    for it in m["halves"]:
        span = ", spans zero" if it["ci_pct"][0] < 0 < it["ci_pct"][1] else ""
        assert f"{it['half']} {it['avg_pct']:+.2f}% (CI {it['ci_pct'][0]:+.2f} to {it['ci_pct'][1]:+.2f}{span})" in got[3]
    assert got[3].count("spans zero") == sum(1 for it in m["halves"] if it["ci_pct"][0] < 0 < it["ci_pct"][1])
    assert got[2].count("spans zero") == sum(1 for it in m["minus_top"] if it["ci_pct"][0] < 0 < it["ci_pct"][1])
    for it in m["depth_ladder"]:
        assert f"{it['dev_pct']:g}% {it['avg_pct']:+.2f}% vs {it['placebo_avg_pct']:+.2f}%" in got[4]
    lz = m["loose"]
    assert f"({lz['vol_mult']:g}× volume, {lz['wick_pct']:g}% wick): {lz['avg_pct']:+.2f}%" in got[5]
    assert got[6].startswith(f"{m['variants_looked_at']} variants")
    assert f"{r['frames_read']:,} names read, {r['eligible_names']:,} with {r['min_rows']}+" in got[7]
    ms = r["multi_seed"]
    assert f"over {ms['seeds']} random draws: {ms['diff_mean_pct']:+.2f}%" in got[8]
    assert f"{ms['above_zero']} of {ms['seeds']} draws" in got[8]
    pc = r["path_check"]
    assert got[9].startswith(f"{pc['crosses_hole_n']} of the {r['primary']['n']} trades exit across a missing session")
    assert f"{pc['unchecked_n']} more could not be checked (before {pc['calendar_from']})" in got[9]
    assert "spans zero" in got[9]
    note = BT.rr_note(m)
    assert f"{p['target_pct']:g}% of trades reached the target, {p['stop_pct']:g}% hit the stop, {p['r']:+.2f}R" in note


@pytest.mark.parametrize("path,idx", M_FIELDS)
def test_T8b_mutating_a_measured_field_moves_its_line_only(path, idx):
    m = json.loads(MEASURED.read_text(encoding="utf-8"))
    r = _rerun_dict()
    base = _lines(m, r)
    m2 = copy.deepcopy(m)
    _set(m2, path, _bump(_get(m2, path)))
    moved = _lines(m2, r)
    assert moved[idx] != base[idx]
    assert moved[7:] == base[7:], "lines 8-10 read the re-run file only"


@pytest.mark.parametrize("path,idx", R_FIELDS)
def test_T8c_mutating_a_rerun_field_moves_its_line_only(path, idx):
    m = json.loads(MEASURED.read_text(encoding="utf-8"))
    r = _rerun_dict()
    base = _lines(m, r)
    r2 = copy.deepcopy(r)
    _set(r2, path, _bump(_get(r2, path)))
    moved = _lines(m, r2)
    assert moved[idx] != base[idx] and moved[:7] == base[:7]


@pytest.mark.parametrize("path", [("target_pct",), ("stop_pct",), ("r",)])
def test_T8d_rr_note_moves_with_its_fields(path):
    m = json.loads(MEASURED.read_text(encoding="utf-8"))
    m2 = copy.deepcopy(m)
    m2["primary"][path[0]] = _bump(m2["primary"][path[0]])
    assert BT.rr_note(m2) != BT.rr_note(m)


@pytest.mark.parametrize("damage", ["missing", "no_avg", "ci_short", "str_number", "empty_list", "nan"])
def test_T8e_NEGATIVE_measured_missing_or_damaged_reads_not_available(damage, tmp_path, monkeypatch):
    m = json.loads(MEASURED.read_text(encoding="utf-8"))
    if damage == "missing":
        lines = BT.measured_lines(None, _rerun_dict())
        note = BT.rr_note(None)
    else:
        if damage == "no_avg":
            del m["primary"]["avg_pct"]
        elif damage == "ci_short":
            m["halves"][0]["ci_pct"] = [0.5]
        elif damage == "str_number":
            m["loose"]["avg_pct"] = "0.9"
        elif damage == "empty_list":
            m["minus_top"] = []
        else:
            m["variants_looked_at"] = float("nan")
        lines = BT.measured_lines(m, _rerun_dict())
        note = BT.rr_note(m)
    assert lines == [BT.NOT_AVAILABLE_LINE] and not re.search(r"\d", lines[0])
    assert note is None
    # through the view: an unreadable file -> the same single line and rr_note None
    bad = tmp_path / "m.json"
    bad.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(BT, "MEASURED_FILE", bad)
    v = BT.view(_build(_scan(["A"]), {"A": _dip_frame()}))
    assert v["lines"]["measured"] == [BT.NOT_AVAILABLE_LINE] and v["lines"]["rr_note"] is None and v["measured"] is None


@pytest.mark.parametrize("damage", ["absent", "garbled", "multi_null", "path_null", "field_gone"])
def test_T8f_NEGATIVE_rerun_absent_or_damaged_keeps_lines_1_to_7(damage, tmp_path, monkeypatch):
    m = json.loads(MEASURED.read_text(encoding="utf-8"))
    seven = _lines(m, _rerun_dict())[:7]
    f = tmp_path / "rerun.json"
    if damage == "garbled":
        f.write_text("[1, 2", encoding="utf-8")
    elif damage != "absent":
        r = _rerun_dict()
        if damage == "multi_null":
            r["multi_seed"] = None
        elif damage == "path_null":
            r["path_check"] = None
        else:
            del r["path_check"]["clean"]
        f.write_text(json.dumps(r), encoding="utf-8")
    monkeypatch.setattr(BT, "RERUN_FILE", f)
    v = BT.view(_build(_scan(["A"]), {"A": _dip_frame()}))
    assert v["lines"]["measured"] == seven + [BT.NOT_RUN_LINE]


def test_T8g_NEGATIVE_too_few_clean_trades_prints_no_average():
    m = json.loads(MEASURED.read_text(encoding="utf-8"))
    r = _rerun_dict()
    r["path_check"]["clean"] = {"n": 3, "avg_pct": None, "ci_pct": None}
    r["path_check"]["unchecked_n"] = 0
    ln = _lines(m, r)[9]
    assert ln.endswith("Without them: 3 trades — too few for an average.")
    assert "%" not in ln.split("Without them:")[1] and "could not be checked" not in ln


# ---------------------------------------------------------------------------
# T9-T12. no typed measurement, words, never writes, the shared scan
# ---------------------------------------------------------------------------
T9_BANNED = ("3.06", "238", "1.94", "1.80", "1.12", "5.73", "1.76", "4.21", "4.23", "8.22", "2096", "2,096")


def _value_tokens(src: str) -> list:
    out = []
    for t in tokenize.generate_tokens(io.StringIO(src).readline):
        if t.type in (tokenize.NUMBER, tokenize.STRING) or tokenize.tok_name.get(t.type) == "FSTRING_MIDDLE":
            out.append(t.string)
    return out


def test_T9_NEGATIVE_no_typed_measurement_in_the_tab():
    src = (BACKEND / "chart_maps" / "bnf_dip_tab.py").read_text(encoding="utf-8")
    toks = _value_tokens(src)
    hits = [(b, t) for t in toks for b in T9_BANNED if b in t]
    assert hits == []
    # the scan itself catches a typed figure in a string / docstring, and exempts a comment
    assert any("238" in t for t in _value_tokens('x = "238 trades"\n'))
    assert any("3.06" in t for t in _value_tokens('def f():\n    """+3.06% a trade"""\n'))
    assert not any("238" in t for t in _value_tokens("x = 1  # bnf.py:238\n"))


WORDS = (BANNED, "fake", "rebound", "will reverse", "poised", "expected to", "likely to", "potential to", "predict")


def test_T10_words():
    frames, scan = _t3_inputs()
    v = BT.view(_build(scan, frames))
    served = " ".join(_strings(v)).lower()
    for w in WORDS:
        assert w not in served, w
    for mod in ("bnf_dip.py", "bnf_dip_tab.py"):
        src = (BACKEND / "chart_maps" / mod).read_text(encoding="utf-8").lower()
        for w in WORDS:
            assert w not in src, (mod, w)
    h = v["lines"]["honesty"]
    for w in ("LEAD", "not proven", "Survivorship", "old SEPA scan", "Not a Gajjala rule"):
        assert w in h
    assert v["headline"] == BT.HEADLINE and "LEAD, not proven" in v["headline"]


BANNED_MODS = ("trading", "notifications", "daytrading", "push", "requests", "httpx", "urllib")


def _violations(src: str) -> list:
    bad = []
    for node in ast.walk(ast.parse(src)):
        mods = []
        if isinstance(node, ast.Import):
            mods = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            mods = [node.module or ""] + [f"{node.module or ''}.{a.name}" for a in node.names]
        for m in mods:
            segs = [s for s in m.split(".") if s]
            if segs and (segs[0] in BANNED_MODS or "alert_gates" in segs or segs[:2] == ["chart_maps", "gajjala"]
                         or segs[0].startswith("alpaca")):
                bad.append(m)
        if isinstance(node, ast.Call):
            f = node.func
            name = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
            if name.startswith(("insert_", "update_", "delete_", "send", "replace_one", "bulk_write")):
                bad.append(name)
    return bad


def test_T11_NEGATIVE_never_pushes_gates_or_writes():
    for mod in ("bnf_dip.py", "bnf_dip_tab.py", "bnf_universe.py"):
        assert _violations((BACKEND / "chart_maps" / mod).read_text(encoding="utf-8")) == [], mod
    assert _violations("from chart_maps.gajjala import constants\n") != []
    assert _violations("from chart_maps import gajjala\n") != []
    assert _violations("def f(c):\n    c.update_one({})\n") == ["update_one"]
    assert _violations("from notifications import x\n") != []
    v = BT.view(_build(_scan(["A"]), {"A": _dip_frame()}))
    assert v["display_only"] is True
    from push import subs
    assert not any("bnf" in k for k in subs.default_prefs())


def test_T12_the_shared_scan_is_never_mutated():
    frames, scan = _t3_inputs()
    before = copy.deepcopy(scan)
    entry = _build(scan, frames)
    BT.view(entry)
    entry["rows"][0]["name"] = "changed"
    assert scan == before
    tab = (BACKEND / "chart_maps" / "bnf_dip_tab.py").read_text(encoding="utf-8")
    assert tab.count("load_latest_shared") == 0
    assert (BACKEND / "chart_maps" / "bnf_dip.py").read_text(encoding="utf-8").count("load_latest_shared") == 0
    assert (BACKEND / "scripts" / "bnf_25dma_quick_study.py").read_text(encoding="utf-8").count(
        "load_latest_shared") == 0


# ---------------------------------------------------------------------------
# T13. thresholds by name; the detector reads the constant at call time
# ---------------------------------------------------------------------------
def test_T13_thresholds_served_by_name(monkeypatch):
    v = BT.view(_build(_scan(["A"]), {"A": _dip_frame(volx=2.5)}))
    assert v["thresholds"] == {"sma_n": BD.SMA_N, "dev_min_pct": BD.DEV_MIN_PCT, "vol_n": BD.VOL_N,
                               "vol_mult": BD.VOL_MULT, "wick_min_pct": BD.WICK_MIN_FRAC * 100,
                               "min_bars": BD.MIN_BARS}
    assert _syms(v, "signal") == ["A"] and "volume at least 2×" in v["lines"]["rules"][1]
    monkeypatch.setattr(BD, "VOL_MULT", 3.0)
    v3 = BT.view(_build(_scan(["A"]), {"A": _dip_frame(volx=2.5)}))
    assert v3["thresholds"]["vol_mult"] == 3.0 and "volume at least 3×" in v3["lines"]["rules"][1]
    assert _syms(v3, "signal") == [] and _syms(v3, "watch") == ["A"]


# ---------------------------------------------------------------------------
# T14. the served fixture
# ---------------------------------------------------------------------------
def _gap_dates(n=60):
    d = _days(n + 1)
    return d[:-10] + d[-9:]                                          # one session missing inside the last MIN_BARS


def _fixture_view(monkeypatch, tmp_path):
    rerun = tmp_path / "rerun.json"
    rerun.write_text(json.dumps(_rerun_dict()), encoding="utf-8")
    monkeypatch.setattr(BT, "RERUN_FILE", rerun)
    monkeypatch.setattr(BT, "MEASURED_FILE", MEASURED)
    monkeypatch.setattr(BT, "_cache_key", lambda: "k1")
    jump = _flat_frame()
    jump.iloc[-10:, :4] = jump.iloc[-10:, :4] * (FAL.GLITCH_RATIO + 1)
    frames = {"SIGA": _dip_frame(dev=-0.31), "SIGE": _dip_frame(dev=-0.24, wick=0.8),
              "WDEEP": _dip_frame(dev=-0.42, volx=1.2), "WTHIN": _dip_frame(dev=-0.27, vol0=1e4, wick=0.1),
              "WGAP": _dip_frame(dev=-0.23, volx=1.0, dates=_gap_dates()), "WMID": _dip_frame(dev=-0.21, volx=0.9),
              "QUIET": _flat_frame(), "TINY": _flat_frame(n=12), "OLDX": _dip_frame(end=KL.prev_market_day(PREV)),
              "JMPX": jump}
    frames["REC"] = _flat_frame()
    frames["REC"].iloc[-2] = [69, 70, 66, 69, 3e6]
    frames["UVIX"] = _dip_frame()
    known = [s for s in list(frames) + ["NOBX"] if s != "UVIX"]
    rows, coverage = BT.BU.classify(known + ["UVIX", "UNKNOWN"], {
        "pairs": [[s, "CS"] for s in known] + [["UVIX", "ETF"]],
        "as_of": PREV.isoformat(), "complete": True})
    scan = {"all_results": list(rows.values()), "bnf_coverage": coverage}
    entry = _build(scan, frames)
    entry["built_ts"] = FIXED_TS
    return json.loads(json.dumps(BT.view(entry), allow_nan=False))


def test_T14_fixture_equals_the_view(monkeypatch, tmp_path):
    got = _fixture_view(monkeypatch, tmp_path)
    if os.environ.get("BNF_FIXTURE_WRITE") == "1":
        FIXTURE.write_text(json.dumps(got, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    want = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert got == want
    assert len(_syms(got, "signal")) >= 2 and len(_syms(got, "watch")) >= 3
    assert {u["state"] for u in got["unread"]} == {"no_bars", "short", "stale", "suspect"}
    rows = {r["symbol"]: r for r in got["rows"]}
    assert all(not r["is_etf"] for r in rows.values()) and "UVIX" not in rows
    assert rows["WTHIN"]["liquid"] is False and rows["WGAP"]["missing_sessions"] == 1
    assert rows["REC"]["section"] == BT.RECOVERED and got["coverage"]["excluded_type"] == 1
    assert len(got["lines"]["measured"]) == 10 and got["lines"]["measured"][7].startswith("RE-RUN")


# ---------------------------------------------------------------------------
# T15. key_levels: the session clock only
# ---------------------------------------------------------------------------
_KL_CLOCK_ONLY = {"ET", "ROLL_AT", "closed_frame", "_norm_index", "prev_market_day"}


def test_T15_key_levels_reads_are_the_clock_only():
    src = (BACKEND / "chart_maps" / "bnf_dip_tab.py").read_text(encoding="utf-8")
    used = {m.group(1) for m in re.finditer(r"\bKL\.([A-Za-z_][A-Za-z0-9_]*)", src)}
    assert used and used <= _KL_CLOCK_ONLY, sorted(used - _KL_CLOCK_ONLY)
    assert "OT.session_for" in src
    import tests.test_key_levels as TKL
    assert "chart_maps/bnf_dip_tab.py" in TKL.ALLOWED
    assert "chart_maps/bnf_dip.py" not in TKL.ALLOWED
    assert not TKL._IMPORT_RE.search((BACKEND / "chart_maps" / "bnf_dip.py").read_text(encoding="utf-8"))
    assert not TKL._IMPORT_RE.search((BACKEND / "scripts" / "bnf_25dma_quick_study.py").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# T16. missing sessions
# ---------------------------------------------------------------------------
def test_T16_missing_sessions():
    r = BT.read_one("WGAP", _dip_frame(dates=_gap_dates()), SESSION)
    assert r["state"] == "ok" and r["missing_sessions"] == 1
    v = BT.view(_build(_scan(["WGAP", "FULL"]), {"WGAP": _dip_frame(dates=_gap_dates()), "FULL": _dip_frame()}))
    assert v["counts"]["gappy"] == 1 and v["counts"]["gappy_listed"] == 1
    gap = [ln for ln in v["lines"]["data"] if "have no bar on at least one" in ln]
    assert len(gap) == 1 and gap[0].startswith("1 of the names read") and "1 of them are listed" in gap[0]
    assert str(BD.MIN_BARS) in gap[0]
    # NEGATIVES
    assert BT.read_one("FULL", _dip_frame(), SESSION)["missing_sessions"] == 0
    full = BT.view(_build(_scan(["FULL"]), {"FULL": _dip_frame()}))
    assert full["counts"]["gappy"] == 0 and not any("have no bar" in ln for ln in full["lines"]["data"])
    d = _days(BD.MIN_BARS + 30)
    old_hole = d[:10] + d[11:]                                       # older than MIN_BARS sessions
    assert BT.read_one("OLD", _dip_frame(n=len(old_hole), dates=old_hole), SESSION)["missing_sessions"] == 0
    # helpers: weekend + a holiday (Thanksgiving 2026-11-26)
    assert BT.session_days(date(2026, 11, 30), 3) == [date(2026, 11, 25), date(2026, 11, 27), date(2026, 11, 30)]
    assert BT.session_days(date(2026, 11, 29), 1) == [date(2026, 11, 27)]
    assert BT.consecutive_sessions([date(2026, 11, 25), date(2026, 11, 27), date(2026, 11, 30)]) is True
    assert BT.consecutive_sessions([date(2026, 11, 24), date(2026, 11, 27)]) is False
    assert BT.consecutive_sessions([date(2024, 12, 30), date(2024, 12, 31)]) is None
    assert BT.calendar_from() == date(2025, 1, 1)
    assert BT.missing_sessions([date(2026, 11, 25)], [date(2026, 11, 25), date(2026, 11, 27)]) == 1


# ---------------------------------------------------------------------------
# T17. the 👀 label is true the day after a signal
# ---------------------------------------------------------------------------
def test_T17_watch_label_the_day_after_a_signal():
    sig = _dip_frame(dev=-0.30, dates=_days(60, KL.prev_market_day(PREV)))
    c = float(sig["close"].iloc[-1])
    nxt = _frame([(c, c * 1.01, c * 0.99, c * 1.002, 1e6)], [PREV])
    f = pd.concat([sig, nxt])
    yday = BT.read_one("A", f.iloc[:-1], PREV)
    assert yday["signal"] is True
    v = BT.view(_build(_scan(["A"]), {"A": f}))
    assert _syms(v, "watch") == ["A"] and _syms(v, "signal") == []
    lab = v["sections"][1]["label"]
    assert "on this close" in lab and "yet" not in lab
    assert "one open position per name" in v["lines"]["rules"][4]


# ---------------------------------------------------------------------------
# X1. the tab's detector == the study's
# ---------------------------------------------------------------------------
def _load_study():
    from scripts import bnf_25dma_quick_study as S
    return S


def test_X1_tab_detector_equals_the_study_detector():
    S = _load_study()
    checked = sig_seen = 0
    for seed in (11, 12, 13):
        f = _rand_frame(seed, n=110)
        dates = BT.bar_dates(f)
        p = S.prep(f)
        sig = BD.signal_mask(p).to_numpy(bool)
        dip = BD.dip_mask(p).to_numpy(bool)
        u = S.usable(p)
        for t in range(BD.MIN_BARS - 1, len(f)):
            nxt = dates[t + 1] if t + 1 < len(f) else SESSION
            r = BT.read_one("X", f.iloc[:t + 1], nxt)
            if not u[t]:
                assert r["signal"] is False
            if r["state"] != "ok":
                continue
            checked += 1
            c, lo = float(p["close"].iloc[t]), float(p["low"].iloc[t])
            assert r["signal"] == bool(sig[t] and c > lo > 0), (seed, t)
            assert r["dip"] == bool(dip[t]), (seed, t)
            sig_seen += int(r["signal"])
    assert checked > 150 and sig_seen >= 1


# ---------------------------------------------------------------------------
# T16b. the gap data line is true for a hole older than SMA_N sessions (refix 2026-12-10)
# ---------------------------------------------------------------------------
def _walk_rows(n):
    rows, c = [], 100.0
    for i in range(n):
        c = c * (1.0 + 0.03 * ((i * 7919) % 13 - 6) / 6.0)
        rows.append((c, c * 1.02, c * 0.97, c, 1e6 + 1e4 * (i % 9)))
    return rows


def test_T16b_gap_line_matches_where_the_hole_is():
    n = 60
    rows = _walk_rows(n)
    d = _days(n + 1)
    full_dates = d[1:]
    old = BD.SMA_N + 5                                             # inside MIN_BARS, older than SMA_N
    assert BD.SMA_N < old < BD.MIN_BARS
    old_dates = d[:-old] + d[-old + 1:]
    new_dates = d[:-10] + d[-9:]                                   # inside the last SMA_N
    want = BT.session_days(PREV, BD.MIN_BARS)
    last_n = BT.session_days(PREV, BD.SMA_N)
    full = BT.read_one("FULL", _frame(rows, full_dates), SESSION)
    r_old = BT.read_one("OLD", _frame(rows, old_dates), SESSION)
    r_new = BT.read_one("NEW", _frame(rows, new_dates), SESSION)
    assert full["state"] == r_old["state"] == r_new["state"] == "ok"
    assert full["missing_sessions"] == 0
    assert r_old["missing_sessions"] == 1 and r_new["missing_sessions"] == 1
    # an older hole: the last SMA_N bars are exactly the last SMA_N sessions — the average is untouched
    assert BT.bar_dates(_frame(rows, old_dates).tail(BD.SMA_N)) == last_n
    for k in ("sma25", "dev_pct", "vol_x"):
        assert r_old[k] == full[k], k
    # NEGATIVE: a hole in the last SMA_N stretches the average back past SMA_N sessions
    assert BT.bar_dates(_frame(rows, new_dates).tail(BD.SMA_N))[0] < last_n[0]
    assert BT.missing_sessions(BT.bar_dates(_frame(rows, new_dates).tail(BD.SMA_N)), last_n) == 1
    assert BT.missing_sessions(BT.bar_dates(_frame(rows, old_dates).tail(BD.SMA_N)), last_n) == 0
    assert want[-BD.SMA_N:] == last_n
    v = BT.view(_build(_scan(["OLD"]), {"OLD": _frame(rows, old_dates)}))
    gap = [ln for ln in v["lines"]["data"] if "have no bar on at least one" in ln]
    assert v["counts"]["gappy"] == 1 and len(gap) == 1
    line = gap[0]
    assert f"last {BD.MIN_BARS} sessions" in line
    assert f"A hole in the last {BD.SMA_N} stretches the {BD.SMA_N}-day average" in line
    assert "an older hole leaves it untouched" in line
    # NEGATIVE: the old claim that every gappy name's average reaches back is gone
    assert "reaches back" not in line
    assert not any("reaches back" in ln for ln in v["lines"]["data"])
