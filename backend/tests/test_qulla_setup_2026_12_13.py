"""🇸🇪 Qullamaggie WP-1 (2026-12-13) — qulla_rules (his numbers, one source) and qulla_setup (the pure detector and
the ONE rank). All synthetic, hermetic: no Mongo, no network, no clock.

Ajay 2026-12-13: "I need his setup with scanners and watch list and find stocks like he does ..."
His answers the same day: rank cut top 2%; floors = the viewer range $10–20M / 5–6%, lower edge ($10M, 5%).
"""
from __future__ import annotations

import ast
import copy
import importlib.util
import json
import math
import pathlib
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from chart_maps import qulla_rules as QR
from chart_maps import qulla_setup as QS
from sepa import adr as ADR

BACKEND = pathlib.Path(__file__).resolve().parents[1]
RULES_PATH = BACKEND / "chart_maps" / "qulla_rules.py"
SETUP_PATH = BACKEND / "chart_maps" / "qulla_setup.py"
EP_RULES_PATH = BACKEND / "scripts" / "bonde_audit" / "ep_rules.py"


# ── synthetic frames ────────────────────────────────────────────────────────────────────────────────────────────
def _frame(o, h, l, c, v, start="2026-01-02"):
    idx = pd.bdate_range(start, periods=len(c))
    return pd.DataFrame({"open": o, "high": h, "low": l, "close": c, "volume": v}, index=idx)


def _random_frame(seed, n=260):
    rng = np.random.default_rng(seed)
    c = np.exp(np.cumsum(rng.normal(0, 0.03, n))) * rng.uniform(2, 400)
    h = c * (1 + rng.uniform(0, 0.08, n))
    lo = c * (1 - rng.uniform(0, 0.08, n))
    o = np.r_[c[0], c[:-1]]
    v = rng.integers(1_000, 50_000_000, n).astype(float)
    return _frame(o, h, lo, c, v)


def _base_frame(*, leg_mult=1.49, leg_len=12, base_len=20, dips=(0.918, 0.931, 0.945),
                ranges=(0.03, 0.02, 0.01), pre=None, vol=None):
    """Flat drift down into a low, a `leg_mult` leg over `leg_len` bars to a peak high, then a `base_len` base that
    dips three times (higher lows by default) with per-third ranges `ranges` and closes riding a rising 10 SMA."""
    pre = max(56, QR.SETUP_MIN_BARS - leg_len - base_len + 5) if pre is None else pre
    c, r = [], []
    for i in range(pre):
        c.append(11 - i * (1.0 / (pre - 1)))
        r.append(0.02)
    low_q = c[-1] * (1 - 0.02)
    peak_h = low_q * leg_mult
    top = peak_h / 1.0143
    for k in range(1, leg_len + 1):
        c.append(c[pre - 1] * (top / c[pre - 1]) ** (k / leg_len))
        r.append(0.02)
    n0 = len(c)
    L = base_len
    pts = [(0, top), (0.2 * L, dips[0] * peak_h), (0.375 * L, 0.952 * peak_h), (0.55 * L, dips[1] * peak_h),
           (0.7 * L, 0.959 * peak_h), (0.85 * L, dips[2] * peak_h), (L, 0.962 * peak_h)]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    for k in range(1, L + 1):
        c.append(float(np.interp(k, xs, ys)))
        r.append(ranges[min((k - 1) * 3 // L, 2)])
    c, r = np.array(c), np.array(r)
    h, lo = c * (1 + r), c * (1 - r)
    h[n0:] = np.minimum(h[n0:], 0.99 * peak_h)                           # the base never retakes the peak high
    h[n0 - 1] = peak_h
    o = np.r_[c[0], c[:-1]]
    v = np.full(len(c), 1e6) if vol is None else np.asarray(vol, dtype=float)
    return _frame(o, h, lo, c, v)


def _arrays(df):
    a = QS.frame_arrays(df)
    assert a is not None
    return a


def _read(df):
    a = _arrays(df)
    return QS.setup_at(a, len(a["c"]) - 1)


# ── T1 ADR series == the house adr_pct EXACTLY ──────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_t1_adr_series_equals_house_adr_pct_at_every_index(seed):
    df = _random_frame(seed)
    a = _arrays(df)
    s = QS.adr_pct_series(a["h"], a["l"])
    for t in range(len(df)):
        house = ADR.adr_pct(df.iloc[:t + 1], QR.ADR_N)
        if t < QR.ADR_N - 1:
            assert house is None and math.isnan(s[t])
        else:
            assert house == s[t], (t, house, s[t])
            assert s[t] == round(s[t], 2)


def test_t1_neg_zero_low_is_nan_never_inf():
    df = _random_frame(7, n=80)
    df.iloc[40, df.columns.get_loc("low")] = 0.0
    a = _arrays(df)
    s = QS.adr_pct_series(a["h"], a["l"])
    assert not np.isinf(s).any()
    for t in range(QR.ADR_N - 1, len(df)):
        house = ADR.adr_pct(df.iloc[:t + 1], QR.ADR_N)
        if 40 <= t <= 40 + QR.ADR_N - 1:
            assert house is None and math.isnan(s[t])
        else:
            assert house == s[t]


# ── T2 $-volume / shares == liquidity_check; gain from the lowest low ───────────────────────────────────────────
@pytest.mark.parametrize("seed,n", [(4, 20), (5, 50), (6, 20)])
def test_t2_dollar_vol_and_shares_equal_liquidity_check(seed, n):
    df = _random_frame(seed)
    a = _arrays(df)
    dv = QS.dollar_vol_series(a["c"], a["v"], n)
    sh = QS.avg_shares_series(a["v"], n)
    for t in range(len(df)):
        if t < n - 1:
            assert math.isnan(dv[t]) and math.isnan(sh[t])           # warm-up NaN, never 0
            continue
        lc = ADR.liquidity_check(df.iloc[:t + 1], 0, period=n)
        assert lc["avg_dollar_vol"] == dv[t]
        assert lc["avg_shares"] == int(sh[t])


def test_t2_dollar_vol_default_window_is_dvol_n():
    df = _random_frame(8)
    a = _arrays(df)
    assert np.array_equal(QS.dollar_vol_series(a["c"], a["v"]), QS.dollar_vol_series(a["c"], a["v"], QR.DVOL_N),
                          equal_nan=True)


def test_t2_gain_from_low_hand_values_22_67_126():
    n = 130
    c = np.full(n, 20.0)
    lo = np.full(n, 19.0)
    lo[129 - 21] = 10.0       # inside 22 (first bar of the window)
    lo[129 - 66] = 8.0        # inside 67, outside 22
    lo[129 - 125] = 5.0       # inside 126, outside 67
    lo[129 - 126] = 1.0       # just outside 126
    g1 = QS.gain_from_low(c, lo, 22)[129]
    g3 = QS.gain_from_low(c, lo, 67)[129]
    g6 = QS.gain_from_low(c, lo, 126)[129]
    assert g1 == pytest.approx(100.0)
    assert g3 == pytest.approx(150.0)
    assert g6 == pytest.approx(300.0)
    lo2 = lo.copy()
    lo2[129] = 4.0            # today's new low is used
    assert QS.gain_from_low(c, lo2, 22)[129] == pytest.approx(400.0)


def test_t2_neg_gain_warmup_and_nonpositive_low():
    c = np.full(30, 10.0)
    lo = np.full(30, 9.0)
    g = QS.gain_from_low(c, lo, 22)
    assert np.isnan(g[:21]).all() and not np.isnan(g[21:]).any()
    lo[25] = 0.0
    g = QS.gain_from_low(c, lo, 22)
    assert np.isnan(g[25:]).all() and not np.isinf(g).any()
    lo[25] = -1.0
    assert np.isnan(QS.gain_from_low(c, lo, 22)[25:]).all()


def test_sma_equals_board_ma_series():
    from chart_maps import board
    df = _random_frame(9)
    drawn = board._ma_series(df)
    ours = QS.sma(df["close"].to_numpy(), 20)
    for i, v in enumerate(drawn["sma20"]):
        if v is None:
            assert math.isnan(ours[i])
        else:
            assert ours[i] == v


# ── T3 pct_ranks / rank_lists ───────────────────────────────────────────────────────────────────────────────────
def test_t3_pct_ranks_ties_average_and_nan_absent():
    r = QS.pct_ranks({"A": 1.0, "B": 2.0, "C": 2.0, "D": 4.0, "E": None, "F": float("nan")})
    assert set(r) == {"A", "B", "C", "D"}
    assert r["B"] == r["C"] == pytest.approx(62.5)
    assert r["A"] == pytest.approx(25.0) and r["D"] == pytest.approx(100.0)


def test_t3_neg_pct_ranks_empty():
    assert QS.pct_ranks({}) == {}
    assert QS.pct_ranks({"A": None}) == {}


def _row(g, close=50.0, dv=None, adr=None):
    dv = QR.DVOL_MIN * 2 if dv is None else dv
    adr = QR.ADR_MIN_PCT * 2 if adr is None else adr
    return {"g1": g, "g3": g, "g6": g, "close": close, "dv": dv, "adr": adr}


def test_t3b_rank_before_floors_and_counts_add_up():
    rows = {f"S{i:03d}": _row(float(i)) for i in range(200)}
    base = QS.rank_lists(rows)
    # a sub-$1 name with the biggest gain shifts the others' rank but is counted under `price`, never listed
    rows2 = dict(rows)
    rows2["PENNY"] = _row(10_000.0, close=QR.PRICE_MIN / 2)
    with_p = QS.rank_lists(rows2)
    for key, *_ in QR.GAIN_LOOKBACKS:
        for out in (base, with_p):
            L = out[key]
            assert L["count"] + sum(L["filtered"].values()) == L["candidates"]
        assert with_p[key]["ranked"] == base[key]["ranked"] + 1
        syms = [r["symbol"] for r in with_p[key]["rows"]]
        assert "PENNY" not in syms
        assert with_p[key]["filtered"]["price"] == 1
        b = {r["symbol"]: r["rank_pct"] for r in base[key]["rows"]}
        w = {r["symbol"]: r["rank_pct"] for r in with_p[key]["rows"]}
        assert any(w[s] != b[s] for s in w if s in b)
        gains = [(-r["gain_pct"], r["symbol"]) for r in with_p[key]["rows"]]
        assert gains == sorted(gains)


def test_t3b_neg_first_failing_floor_counts_once():
    rows = {f"S{i:03d}": _row(float(i)) for i in range(100)}
    # the top names: under $1 AND under the $-volume floor -> `price` only; unknown; $vol; ADR
    rows["S099"] = _row(99.0, close=QR.PRICE_MIN * 0.5, dv=QR.DVOL_MIN / 2, adr=QR.ADR_MIN_PCT / 2)
    rows["S098"] = _row(98.0, dv=None)
    rows["S098"]["dv"] = None
    rows["S097"] = _row(97.0, dv=QR.DVOL_MIN - 1)
    rows["S096"] = _row(96.0, adr=QR.ADR_MIN_PCT - 0.01)
    out = QS.rank_lists(rows, top_pct=4.5)                               # rank_pct >= 95.5: the top 5 of 100
    L = out["g3"]
    assert L["candidates"] == 5
    assert L["filtered"] == {"price": 1, "unknown": 1, "dollar_vol": 1, "adr": 1}
    assert [r["symbol"] for r in L["rows"]] == ["S095"]
    assert L["count"] == 1


def test_t3b_rank_cut_is_inclusive():
    rows = {f"S{i:03d}": _row(float(i)) for i in range(100)}
    out = QS.rank_lists(rows)                                             # top 2%: rank_pct >= 98 -> 98, 99, 100
    assert out["g1"]["candidates"] == 3 and out["g1"]["count"] == 3
    assert [r["rank_pct"] for r in out["g1"]["rows"]] == [100.0, 99.0, 98.0]


def test_t3b_floor_equal_values_pass():
    rows = {f"S{i:03d}": _row(float(i)) for i in range(50)}
    rows["S049"] = _row(49.0, close=QR.PRICE_MIN, dv=QR.DVOL_MIN, adr=QR.ADR_MIN_PCT)
    out = QS.rank_lists(rows)
    assert "S049" in [r["symbol"] for r in out["g1"]["rows"]]


def test_t3b_neg_empty_rows_and_nan_gain():
    out = QS.rank_lists({})
    for key, *_ in QR.GAIN_LOOKBACKS:
        assert out[key] == {"ranked": 0, "candidates": 0, "count": 0,
                            "filtered": {"price": 0, "unknown": 0, "dollar_vol": 0, "adr": 0}, "rows": []}
    out = QS.rank_lists({"A": _row(float("nan")), "B": _row(5.0)})
    assert out["g6"]["ranked"] == 1
    assert [r["symbol"] for r in out["g6"]["rows"]] == ["B"]


def test_t3b_lists_are_never_cut_at_his_50():
    rows = {f"S{i:04d}": _row(float(i)) for i in range(4000)}
    out = QS.rank_lists(rows)
    assert out["g1"]["count"] == out["g1"]["candidates"] > QR.LIST_CAP


# ── T3c split_factor ────────────────────────────────────────────────────────────────────────────────────────────
def test_t3c_split_factor():
    d = "2026-06-10"
    assert QS.split_factor([{"execution_date": "2026-06-11", "split_from": 1, "split_to": 2}], d) == 2.0
    assert QS.split_factor([{"execution_date": "2026-07-01", "split_from": 10, "split_to": 1}], d) == pytest.approx(0.1)
    assert QS.split_factor([{"execution_date": d, "split_from": 1, "split_to": 2}], d) == 1.0
    assert QS.split_factor([{"execution_date": "2026-06-09", "split_from": 1, "split_to": 2}], d) == 1.0
    rows = [{"execution_date": "2026-06-11", "split_from": 0, "split_to": 2},
            {"execution_date": "2026-06-12", "split_from": 1, "split_to": float("nan")},
            {"execution_date": "2026-06-13", "split_from": 1, "split_to": 3}]
    assert QS.split_factor(rows, d) == 3.0
    assert QS.split_factor([], d) == 1.0 and QS.split_factor(None, d) == 1.0


# ── T4 positive base ────────────────────────────────────────────────────────────────────────────────────────────
def test_t4_positive_base_meets_all_five():
    rd = _read(_base_frame())
    assert rd["leg"]["ok"] is True and rd["leg"]["move_pct"] >= QR.LEG_MIN_PCT and rd["leg"]["sessions"] == 12
    assert rd["base"]["ok"] is True and rd["base"]["sessions"] == 20
    assert rd["higher_lows"]["ok"] is True and rd["higher_lows"]["n"] >= 3
    lows = [p for _, p in rd["higher_lows"]["lows"]]
    assert lows == sorted(lows) and len(set(lows)) == len(lows)
    assert rd["tightening"]["ok"] is True and rd["tightening"]["last_pct"] < rd["tightening"]["first_pct"]
    assert rd["surfing"]["ok"] is True and rd["surfing"]["ma"] == "10"
    assert rd["rules_met"] == QR.RULES_TOTAL and rd["must"] is True and rd["why"] is None
    assert rd["pivot"] == pytest.approx(rd["leg"]["low"] * 1.49)
    assert 0 < rd["depth_pct"] < 100
    assert rd["tight_ratio"] == pytest.approx(rd["tightening"]["last_pct"] / rd["adr_pct"])
    json.dumps(rd)                                   # JSON-clean (no NaN, no numpy types leak)
    assert "NaN" not in json.dumps(rd)


def test_setup_read_equals_setup_at_last_and_dedupes():
    df = _base_frame()
    assert QS.setup_read(df) == _read(df)
    dup = pd.concat([df.iloc[:-1], df.iloc[-1:], df.iloc[-1:]])          # a duplicated last stamp, keep="last"
    assert QS.setup_read(dup.sample(frac=1, random_state=3)) == _read(df)    # unsorted input
    assert len(QS.frame_arrays(dup)["c"]) == len(df)


# ── T5 negatives, one rule failing each ─────────────────────────────────────────────────────────────────────────
def test_t5_leg_299_fails_300_passes():
    lo_q = _read(_base_frame())["leg"]["low"]
    assert lo_q
    rd = _read(_base_frame(leg_mult=1.299))
    assert rd["leg"]["ok"] is False and rd["must"] is False and rd["why"] == "no_leg"
    assert rd["leg"]["move_pct"] == pytest.approx(29.9)
    assert rd["rules_met"] == QR.RULES_TOTAL - 1
    rd2 = _read(_base_frame(leg_mult=1.30))
    assert rd2["leg"]["ok"] is True


def test_t5_leg_35pct_over_25_sessions_fails():
    rd = _read(_base_frame(leg_mult=1.35, leg_len=25))
    assert rd["leg"]["ok"] is False
    assert rd["leg"]["sessions"] <= QR.LEG_MAX_SESSIONS
    assert _read(_base_frame(leg_mult=1.35, leg_len=12))["leg"]["ok"] is True


@pytest.mark.parametrize("n", [QR.BASE_MIN - 1, QR.BASE_MAX + 1])
def test_t5_base_too_short_or_too_long(n):
    rd = _read(_base_frame(base_len=n))
    assert rd["base"]["sessions"] == n
    assert rd["base"]["ok"] is False and rd["must"] is False and rd["why"] == "no_base"


@pytest.mark.parametrize("n", [QR.BASE_MIN, QR.BASE_MAX])
def test_t5_base_edges_pass(n):
    assert _read(_base_frame(base_len=n))["base"]["ok"] is True


def test_t5_lower_swing_low_fails_higher_lows():
    rd = _read(_base_frame(dips=(0.918, 0.931, 0.915)))
    assert rd["higher_lows"]["ok"] is False
    assert rd["rules_met"] == QR.RULES_TOTAL - 1 and rd["must"] is True


def test_t5_widening_ranges_fail_tightening():
    rd = _read(_base_frame(ranges=(0.01, 0.02, 0.03)))
    assert rd["tightening"]["ok"] is False
    assert rd["tightening"]["last_pct"] > rd["tightening"]["first_pct"]
    assert rd["must"] is True


def test_t5_both_smas_falling_fail_surfing():
    df = _base_frame()
    n = len(df)
    c = df["close"].to_numpy().copy()
    for i in range(n - 25, n):                         # a steady slide: 10 and 20 SMA both falling
        c[i] = c[n - 26] * (1 - 0.004 * (i - (n - 26)))
    r = (df["high"] / df["close"]).to_numpy()
    df2 = _frame(np.r_[c[0], c[:-1]], c * r, c * (2 - r), c, df["volume"].to_numpy())
    rd = _read(df2)
    assert rd["rising10"] is False and rd["rising20"] is False
    assert rd["surfing"]["ok"] is False and rd["surfing"]["ma"] is None


def _with_last_close(df, x):
    """The last close set so it sits x (a fraction) above the 10 SMA that includes it; the bar's h/l ratio kept."""
    c = df["close"].to_numpy().copy()
    s9 = c[-10:-1].sum()
    c[-1] = (1 + x) * s9 / (9 - x)
    r = df["high"].iloc[-1] / df["close"].iloc[-1]
    h, lo = df["high"].to_numpy().copy(), df["low"].to_numpy().copy()
    rl = df["low"].iloc[-1] / df["close"].iloc[-1]
    h[-1], lo[-1] = c[-1] * r, c[-1] * rl
    return _frame(df["open"].to_numpy(), h, lo, c, df["volume"].to_numpy())


def test_t5_close_101_adr_from_the_sma_fails_099_passes():
    df = _base_frame()
    adr = _read(df)["adr_pct"]
    far = _read(_with_last_close(df, 1.01 * adr / 100))
    assert far["adr_pct"] == adr
    assert far["surfing"]["ok"] is False
    assert far["surfing"]["dist_pct"] == pytest.approx(1.01 * adr)
    near = _read(_with_last_close(df, 0.99 * adr / 100))
    assert near["surfing"]["ok"] is True and near["surfing"]["ma"] == "10"


def test_t5_short_frame():
    df = _base_frame().iloc[-(QR.SETUP_MIN_BARS - 1):]
    rd = _read(df)
    assert rd["why"] == "short" and rd["rules_met"] == 0 and rd["must"] is False
    assert QS.setup_read(None)["why"] == "short"
    assert QS.setup_read(pd.DataFrame())["why"] == "short"
    assert QS.frame_arrays(pd.DataFrame({"close": [1.0]})) is None


def test_t5_nan_bar_is_unknown_never_met_no_exception():
    df = _base_frame()
    df.iloc[-1, df.columns.get_loc("close")] = np.nan
    rd = _read(df)
    assert rd["surfing"]["ok"] is None and rd["close"] is None
    assert rd["rules_met"] == QR.RULES_TOTAL - 1                 # None never counts
    df2 = _base_frame()
    df2.iloc[-8, df2.columns.get_loc("low")] = np.nan                # a missing low inside the base
    rd2 = _read(df2)
    assert rd2["higher_lows"]["ok"] is None and rd2["tightening"]["ok"] is None
    assert rd2["rules_met"] <= QR.RULES_TOTAL - 2
    assert "NaN" not in json.dumps(rd) + json.dumps(rd2)


# ── T6 look-ahead ───────────────────────────────────────────────────────────────────────────────────────────────
def test_t6_bars_after_t_never_change_the_read():
    df = _base_frame(base_len=20)
    extra = _random_frame(11, n=15)
    extra.index = pd.bdate_range(df.index[-1] + pd.offsets.BDay(), periods=15)
    full = pd.concat([df, extra])
    a = _arrays(full)
    t = len(df) - 1
    before = QS.setup_at(a, t)
    b = copy.deepcopy(a)
    rng = np.random.default_rng(0)
    for k in ("o", "h", "l", "c", "v"):
        b[k][t + 1:] = rng.uniform(0.01, 1e4, len(b[k]) - t - 1)
    assert QS.setup_at(b, t) == before
    assert before == _read(df)
    assert QS.market_state(b, t) == QS.market_state(a, t)
    assert QS.five_day(b, t) == QS.five_day(a, t)


# ── T7 peak tie ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_t7_equal_highs_pick_the_earlier():
    df = _base_frame()
    a = _arrays(df)
    t = len(a["c"]) - 1
    p0 = t - 20
    a["h"][t - 5] = a["h"][p0]                                       # a retest of the exact high
    rd = QS.setup_at(a, t)
    assert rd["base"]["sessions"] == 20 and rd["leg"]["peak"] == a["dates"][p0].isoformat()


# ── T8 volume never rates ───────────────────────────────────────────────────────────────────────────────────────
def test_t8_volume_dry_or_rising_same_rating():
    n = len(_base_frame())
    dried = np.full(n, 1e6)
    dried[-5:] = 2e5
    rising = np.full(n, 1e6)
    rising[-5:] = 5e6
    r_dry, r_up = _read(_base_frame(vol=dried)), _read(_base_frame(vol=rising))
    assert r_dry["vol_dry"]["met"] is True and r_dry["vol_dry"]["ratio"] == pytest.approx(0.2)
    assert r_up["vol_dry"]["met"] is False
    assert (r_dry["rules_met"], r_dry["must"]) == (r_up["rules_met"], r_up["must"]) == (QR.RULES_TOTAL, True)
    assert "vol_dry" not in QR.RULE_KEYS


def test_vol_dry_zero_prior_week_is_unknown():
    n = len(_base_frame())
    v = np.full(n, 1e6)
    v[-10:-5] = 0
    rd = _read(_base_frame(vol=v))
    assert rd["vol_dry"] == {"ratio": None, "met": None}


# ── T9 market_state ─────────────────────────────────────────────────────────────────────────────────────────────
def _closes_arrays(c):
    c = np.asarray(c, dtype=float)
    return _arrays(_frame(c, c * 1.01, c * 0.99, c, np.full(len(c), 1e6)))


def test_t9_market_state():
    up = _closes_arrays(np.linspace(100, 130, 60))
    m = QS.market_state(up)
    assert m["momentum"] is True and m["above"] and m["rising_fast"] and m["rising_slow"]
    assert m["as_of"] == up["dates"][-1].isoformat()
    # fast above slow, slow falling: the bar leaving the 20-day window is a spike
    c = [100.0] * 30 + [300.0] + [100.0] * 10 + [110.0] * 10
    m2 = QS.market_state(_closes_arrays(c))
    assert m2["above"] is True and m2["rising_slow"] is False and m2["momentum"] is False
    short = _closes_arrays(np.linspace(100, 130, QR.MARKET_SLOW + QR.SLOPE_BARS - 1))
    assert QS.market_state(short) is None
    assert QS.market_state(None) is None
    ok = _closes_arrays(np.linspace(100, 130, QR.MARKET_SLOW + QR.SLOPE_BARS))
    assert QS.market_state(ok) is not None


# ── T10 five_day ────────────────────────────────────────────────────────────────────────────────────────────────
def test_t10_five_day_streaks():
    a = _closes_arrays([10, 10, 10, 10, 10, 11, 12, 13, 14])
    fd = QS.five_day(a, 8)
    assert fd["up_streak"] == 4 and fd["down_streak"] == 0
    assert fd["g5_pct"] == pytest.approx(40.0) and fd["streak_move_pct"] == pytest.approx(40.0)
    a2 = _closes_arrays([20, 20, 20, 20, 20, 18, 16, 16, 15])          # a flat close breaks the streak
    fd2 = QS.five_day(a2, 8)
    assert fd2["down_streak"] == 1 and fd2["up_streak"] == 0
    assert fd2["streak_move_pct"] == pytest.approx(-6.25) and fd2["g5_pct"] == pytest.approx(-25.0)
    flat = QS.five_day(_closes_arrays([5, 5, 5, 5, 5, 5, 5]), 6)
    assert flat["up_streak"] == flat["down_streak"] == 0 and flat["streak_move_pct"] == 0.0
    early = QS.five_day(_closes_arrays([5, 6, 7]), 2)
    assert early["g5_pct"] is None and early["up_streak"] == 2


# ── T11 gap_days parity with the house EP detector ──────────────────────────────────────────────────────────────
def _load_ep_rules():
    spec = importlib.util.spec_from_file_location("bonde_audit_ep_rules_q", EP_RULES_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_t11_gap_days_parity_with_detect():
    ep = _load_ep_rules()
    rule = {"gap_pct_min": 10, "vol_mult_min": 0.0, "avg_window": 1, "strict": False}
    rng = np.random.default_rng(42)
    for _ in range(40):
        n = 120
        c = np.exp(np.cumsum(rng.normal(0, 0.05, n))) * 10
        o = np.r_[c[0], c[:-1]] * (1 + rng.choice([0.0, 0.05, 0.0999, 0.1, 0.12, 0.3], n))
        v = rng.integers(1, 10_000, n).astype(float)                    # every volume > 0 (detect's domain)
        theirs = ep.detect(list(o), list(c), list(v), rule, dedup=1)
        ours = [i for i in QS.gap_days(o, c, n - 1, lookback=n) if i >= 2]
        assert ours == theirs


def test_t11_gap_edges():
    c = np.array([10.0, 10.0, 1.01, 10.0, 10.0, 10.0])
    o = np.array([10.0, 10.0, 10.0, 1.111, 10.999, 11.0])
    got = QS.gap_days(o, c, 5, lookback=10)
    # pc 1.01 / o 1.111 is 9.999999999999998% in float under detect's exact expression -> OUT for BOTH (parity)
    assert (1.111 - 1.01) / 1.01 * 100.0 < 10.0
    assert 3 not in got
    assert 4 not in got                                                   # 9.99% -> out
    assert 5 in got                                                       # 10.00% -> in
    ep = _load_ep_rules()
    theirs = ep.detect(list(o), list(c), [1.0] * 6, {"gap_pct_min": 10, "vol_mult_min": 0.0, "avg_window": 1,
                                                       "strict": False}, dedup=1)
    assert [i for i in got if i >= 2] == theirs
    assert QS.gap_days(o, c, 5, lookback=1) == [5]                         # (t - lookback, t]


def test_t11_neg_gap_bad_prior_close():
    c = np.array([0.0, 10.0, np.nan, 10.0])
    o = np.array([1.0, 20.0, 20.0, 20.0])
    # i=1: prior close 0 -> skipped; i=3: prior close NaN -> skipped; i=2 (prior close 10, +100%) is the only gap
    assert QS.gap_days(o, c, 3, lookback=10) == [2]
    assert QS.gap_days(o, np.full(4, np.nan), 3, lookback=10) == []


# ── T12 plan_numbers ────────────────────────────────────────────────────────────────────────────────────────────
def test_t12_plan_numbers():
    pn = QS.plan_numbers({"pivot": 50.0, "adr_pct": 4.0, "close": 48.0})
    assert pn["pivot"] == 50.0
    assert pn["stop_floor"] == pytest.approx(50.0 * (1 - QR.STOP_ADR_MULT_BREAKOUT * 0.04))
    assert pn["ceiling"] == pytest.approx(48.0 * (1 + QR.EXTENDED_ADR_MULT * 0.04))
    ep = QS.plan_numbers({"pivot": 50.0, "adr_pct": 4.0, "close": 48.0}, adr_mult=QR.STOP_ADR_MULT_EP)
    assert ep["stop_floor"] == pytest.approx(50.0 * (1 - 1.5 * 0.04))
    none = QS.plan_numbers({"pivot": 50.0, "adr_pct": None, "close": 48.0})
    assert none == {"pivot": 50.0, "stop_floor": None, "ceiling": None}
    assert QS.plan_numbers(None) == {"pivot": None, "stop_floor": None, "ceiling": None}


# ── T13 ep_pace_read ────────────────────────────────────────────────────────────────────────────────────────────
def _minutes(day="2026-12-14", start="09:00", end="10:30", vol=1000.0):
    et = pd.date_range(f"{day} {start}", f"{day} {end}", freq="1min", inclusive="left", tz="America/New_York")
    idx = et.tz_convert("UTC").tz_localize(None)                          # the loader's naive-UTC stamps
    return pd.DataFrame({"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": vol}, index=idx)


def test_t13_ep_pace_window_and_premarket_excluded():
    df = _minutes()
    out = QS.ep_pace_read(df, 10_000)
    assert out["shares"] == QR.EP_PACE_MIN * 1000.0                      # [09:30, 09:50): premarket out, 09:50 out
    assert out["pace_x"] == pytest.approx(QR.EP_PACE_MIN * 1000.0 / 10_000)
    assert out["full_by"] is True
    assert QS.ep_pace_read(df, 10_000, minutes=15)["shares"] == 15_000.0
    assert QS.ep_pace_read(df, 1e9)["full_by"] is False
    aware = df.copy()
    aware.index = aware.index.tz_localize("UTC")
    assert QS.ep_pace_read(aware, 10_000) == out


def test_t13_neg_no_bars_or_no_adv_is_none_never_zero():
    none = {"shares": None, "pace_x": None, "full_by": None}
    assert QS.ep_pace_read(None, 10_000) == none
    assert QS.ep_pace_read(pd.DataFrame(), 10_000) == none
    assert QS.ep_pace_read(_minutes(start="04:00", end="09:30"), 10_000) == none     # premarket only
    assert QS.ep_pace_read(_minutes(), None) == none
    assert QS.ep_pace_read(_minutes(), 0) == none


def test_ep_pre_read():
    df = _random_frame(12, n=200)
    a = _arrays(df)
    pc = float(df["close"].iloc[-1])
    epoch = datetime(2026, 12, 14, 13, 5, tzinfo=timezone.utc).timestamp()     # 08:05 ET
    snap = {"prev_day_close": pc, "min_av": 400_000.0, "last_trade_price": pc * 1.2}
    out = QS.ep_pre_read(snap, {"price": pc * 1.2, "epoch": epoch, "date": "2026-12-14", "session": "premarket"}, a)
    assert out["gap_pct"] == pytest.approx(20.0)
    assert out["last_trade_et"] == "08:05"
    lc = ADR.liquidity_check(df, 0, period=QR.EP_ADV_N)
    assert out["adv_shares"] == lc["avg_shares"]
    assert out["pm_vol_x"] == pytest.approx(400_000.0 / lc["avg_shares"])
    assert out["adr_pct"] == ADR.adr_pct(df, QR.ADR_N)
    assert out["dollar_vol"] == ADR.liquidity_check(df, 0, period=QR.DVOL_N)["avg_dollar_vol"]
    assert out["g3_pct"] == pytest.approx((pc / df["low"].iloc[-67:].min() - 1) * 100)
    gaps = QS.gap_days(a["o"], a["c"], len(df) - 1, lookback=QR.EP_PRIOR_LOOKBACK)
    assert out["prior_gaps"] == [a["dates"][i].isoformat() for i in gaps]
    bare = QS.ep_pre_read(snap, None, None)
    assert bare["gap_pct"] is None and bare["adv_shares"] is None and bare["prior_gaps"] == []
    assert "NaN" not in json.dumps(out)


# ── T14 thresholds read at call time ────────────────────────────────────────────────────────────────────────────
def test_t14_thresholds_read_at_call_time(monkeypatch):
    df = _base_frame()
    assert _read(df)["leg"]["ok"] is True
    monkeypatch.setattr(QR, "LEG_MIN_PCT", 60.0)
    assert _read(df)["leg"]["ok"] is False
    assert QR.thresholds()["LEG_MIN_PCT"] == 60.0
    rows = {f"S{i:03d}": _row(float(i)) for i in range(100)}
    n2 = QS.rank_lists(rows)["g1"]["candidates"]
    monkeypatch.setattr(QR, "TOP_PCT", 10.0)
    assert QS.rank_lists(rows)["g1"]["candidates"] > n2


# ── his picks 2026-12-13 ────────────────────────────────────────────────────────────────────────────────────────
def test_his_picks_2026_12_13():
    assert QR.TOP_PCT == 2.0
    assert QR.DVOL_MIN == 10_000_000
    assert QR.ADR_MIN_PCT == 5.0
    note = "HIS PICK 2026-12-13: viewer range $10–20M / 5–6%, lower edge"
    assert QR.HIS_PICKS["DVOL_MIN"] == note and QR.HIS_PICKS["ADR_MIN_PCT"] == note
    src = RULES_PATH.read_text()
    for name in ("DVOL_MIN", "ADR_MIN_PCT"):
        line = next(ln for ln in src.splitlines() if ln.startswith(f"{name} ="))
        assert note in line
    assert QR.HIS_CALL_KEYS["DVOL_MIN"] == 5 and QR.HIS_CALL_KEYS["ADR_MIN_PCT"] == 7
    assert QR.HIS_CALL_KEYS["TOP_PCT"] == 4


def test_labels_sources_and_thresholds_payload():
    assert QR.MARK == "\U0001F1F8\U0001F1EA" and len(QR.MARK) == 2
    assert QR.TAB_LABEL == QR.MARK + " Qullamaggie"
    assert QR.TAB_KEY == "qullamaggie" and QR.API_PATH == "/chart-maps/qullamaggie"
    keys = [s["key"] for s in QR.SOURCES]
    assert len(keys) == len(set(keys)) == 17                              # one per catalogue row (report :67-83)
    for s in QR.SOURCES:
        assert set(s) == {"key", "label", "url", "kind", "reliability"}
        assert s["kind"] in ("PRIMARY", "SECONDARY", "VENDOR") and s["url"].startswith("http")
    th = QR.thresholds()
    assert set(th) == set(QR.TAGS)
    json.dumps(th)
    assert th["GAIN_LOOKBACKS"] == [["g1", "1-month", 22], ["g3", "3-month", 67], ["g6", "6-month", 126]]
    assert QR.SETUP_MIN_BARS == 88 and QR.RULES_TOTAL == 5 and QR.SHORT_MIN_BARS == 23


# ── T15 AST / identity / purity ─────────────────────────────────────────────────────────────────────────────────
def _has_number(node) -> bool:
    return any(isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool)
               for n in ast.walk(node))


def _public_constants(tree):
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id.isupper():
                    out[tgt.id] = node.value
    return out


def test_t15_every_numeric_constant_is_tagged():
    consts = _public_constants(ast.parse(RULES_PATH.read_text()))
    source_keys = {s["key"] for s in QR.SOURCES} | {QR.OURS}
    numeric = [name for name, val in consts.items()
               if _has_number(val) or isinstance(getattr(QR, name), (int, float))]
    skip = {"SOURCES", "TAGS", "HIS_CALL_KEYS", "HIS_PICKS"}
    for name in numeric:
        if name in skip:
            continue
        assert name in QR.TAGS, name
    for name, (tag, src) in QR.TAGS.items():
        assert hasattr(QR, name), name
        assert tag in QR.TAG_SET, (name, tag)
        assert src in source_keys, (name, src)
        if tag in ("INFERRED", "ENGINEERING"):
            assert name in QR.HIS_CALL_KEYS, name
            assert src == QR.OURS, name
    for name, n in QR.HIS_CALL_KEYS.items():
        assert hasattr(QR, name), name
        assert isinstance(n, int) and 1 <= n <= 41, (name, n)


def test_t15_derived_and_house_identities():
    assert QR.LOOKBACK_SESSIONS is QR.GAIN_LOOKBACKS[1][2]
    from chart_maps import high_beta_tab as HB
    from sepa import entry_exit as EE
    from supply_demand import smc as SMC
    from trading import broker_alpaca as BA
    assert QR.PRICE_MIN is BA.SUB_DOLLAR_LINE and QR.BASE_PRICE_MIN is BA.SUB_DOLLAR_LINE
    assert QR.EARNINGS_SKIP_DAYS is EE.PREEARNINGS_BLOCK_DAYS
    assert QR.SWING_WINDOW is SMC.SWING_WINDOW
    assert QR.MARKET_SYMBOL is HB.QQQ_ETF
    assert QR.EVENT_DEDUP_SESSIONS is QR.BASE_MIN
    assert QR.TILE_CAP is QR.LIST_CAP
    # house constants are imported, never retyped
    src = RULES_PATH.read_text()
    for line in src.splitlines():
        for name in ("PRICE_MIN", "BASE_PRICE_MIN", "EARNINGS_SKIP_DAYS", "SWING_WINDOW", "MARKET_SYMBOL"):
            if line.startswith(f"{name} ="):
                assert "." in line.split("=", 1)[1].split("#")[0], line


def test_t15_setup_module_is_pure():
    tree = ast.parse(SETUP_PATH.read_text())
    mods = set()
    app_pkgs = ("chart_maps", "sepa", "supply_demand", "rotation", "trading", "catalysts", "daytrading",
                "market_hours", "short_interest")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if base in app_pkgs:
                mods |= {f"{base}.{a.name}" for a in node.names}
            else:
                mods.add(base)
    banned = ("pymongo", "requests", "httpx", "urllib", "socket", "motor", "massive_keys")
    for m in mods:
        assert not any(m == b or m.startswith(b + ".") for b in banned), m
    app = {m for m in mods if m.split(".")[0] in app_pkgs}
    assert app <= {"chart_maps.qulla_rules", "supply_demand.smc", "sepa.adr"}, app
    src = SETUP_PATH.read_text()
    for banned_call in ("datetime.now", "time.time", "date.today", "utcnow", "open(", "sepa.prices", "sepa.scanner"):
        assert banned_call not in src, banned_call


# ── T16 the banned word ─────────────────────────────────────────────────────────────────────────────────────────
def test_t16_no_banned_word_in_either_module():
    word = "b" + "ounce"
    for p in (RULES_PATH, SETUP_PATH):
        assert word not in p.read_text().lower(), p.name
    blob = json.dumps({"sources": QR.SOURCES, "th": QR.thresholds(), "picks": QR.HIS_PICKS}).lower()
    assert word not in blob
