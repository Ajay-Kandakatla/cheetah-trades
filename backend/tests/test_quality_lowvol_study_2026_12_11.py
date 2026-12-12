"""Quality + low-vol study (scripts/quality_lowvol_study.py) — WP-STUDY of the qlv design, revision 2.

Every panel below is synthetic (the §3.9 contract built in this file); nothing reaches Mongo or the
network. NOT RUN on real data here. Negative cases are named test_NEG_*.
"""
from __future__ import annotations

import ast
import copy
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from chart_maps import resiliency_tab as RES
from scripts import high_beta_study as HBS
from scripts import quality_lowvol_data as QD
from scripts import quality_lowvol_study as QS
from supply_demand import key_levels as KL
from trading import safety_floor as SF

ET = ZoneInfo("America/New_York")
BACKEND = Path(__file__).resolve().parents[1]


# ── the synthetic panel factory (§3.9 contract) ──────────────────────────────────────────────────
def _days(start="2009-01-02", end="2013-12-31"):
    return [d.date().isoformat() for d in pd.bdate_range(start, end)]


def make_panel(n=24, *, seed=1, start="2009-01-02", end="2013-12-31", newest="2013-10-31", sig=None):
    days = _days(start, end)
    D = len(days)
    rng = np.random.default_rng(seed)
    sg = np.asarray(sig if sig is not None else rng.uniform(0.004, 0.03, n), float)
    r = rng.normal(0.0003, 1.0, (D, n)) * sg[None, :]
    r[0] = 0.0
    px = 50.0 * np.cumprod(1.0 + r, axis=0)
    ciks = [f"{i + 1:010d}" for i in range(n)]
    fund = {}
    for i, c in enumerate(ciks):
        fy, sh = [], []
        for y in range(2008, 2014):
            fy.append((f"{y + 1}-03-01", f"{y}-12-31", f"{y}-01-01", 100.0 + 10 * i, "tag", 1000.0))
            sh.append((f"{y + 1}-03-01", f"{y}-12-31", 1e8))
        fund[c] = {"sic": [("2009-03-01", "3571")], "name": f"Co {i}", "fy": fy, "shares": sh,
                   "claims": [("2009-03-01", (f"T{i}",))]}
    p = {"days": days, "cik": list(ciks), "identity": [f"{c}:T{i}" for i, c in enumerate(ciks)],
         "end_kind": ["alive"] * n, "survivor": np.ones(n, bool),
         "end_kind_alt": ["alive"] * n, "survivor_alt": np.ones(n, bool),
         "otc_handoff": np.zeros(n, bool), "name_mismatch": np.zeros(n, bool),
         "adjc": px.astype(np.float32), "unadj": px.astype(np.float32),
         "vol": np.full((D, n), 1e6, np.float32), "fund": fund,
         "ticker_at": {k: [(0, f"T{k}")] for k in range(n)}, "listing_type": {k: "CS" for k in range(n)},
         "glitch_days": {k: [] for k in range(n)}, "gap_days": {k: [] for k in range(n)},
         "split_days": {k: [] for k in range(n)},
         "meta": {"as_of": days[-1], "manifest": {"newest_filing_date": newest}, "handoff_cuts": [],
                  "rename_breaks": [], "identity_counts": {}, "limit": None}}
    rebuild_returns(p)
    spy = rng.normal(0.0004, 0.01, D)
    spy[0] = np.nan
    bil = np.full(D, 0.00005)
    bil[0] = np.nan
    p["bench"] = {"SPY": spy, "BIL": bil, **{e: spy.copy() for e in QS.REF_ETFS}}
    return p


def rebuild_returns(p):
    a = np.asarray(p["adjc"], np.float64)
    D, N = a.shape
    tr = np.full((D, N), np.nan)
    pr = np.full((D, N), np.nan)
    for n in range(N):
        idx = np.flatnonzero(np.isfinite(a[:, n]))
        if len(idx) < 2:
            continue
        v = a[idx, n]
        t = np.full(len(idx), np.nan)
        t[1:] = v[1:] / v[:-1] - 1
        tr[idx, n] = t
        q = np.full(len(idx), np.nan)
        q[1:] = 100 * (v[1:] / v[:-1] - 1)
        q[1:][np.diff(idx) != 1] = np.nan
        pr[idx, n] = q
    p["tr"] = tr.astype(np.float32)
    p["pr"] = pr.astype(np.float32)


def _f_at(p, iso_prefix):
    me = QS.month_ends(p["days"])
    return next(i for i in me if p["days"][i].startswith(iso_prefix))


@pytest.fixture(scope="module")
def panel():
    return make_panel()


def test_the_synthetic_panel_honours_the_qd_contract(panel):
    assert set(panel) == set(QD.PANEL_KEYS)
    assert panel["adjc"].dtype == np.float32 and "adj" not in panel and "alive_at_end" not in panel


# ── 1. LV ────────────────────────────────────────────────────────────────────────────────────────
def test_lv_window_is_the_house_year():
    assert QS.LV_WINDOW is KL.YEAR_BARS and QS.LV_WINDOW == 252


def test_lv_equals_the_resiliency_sigma(panel):
    f = _f_at(panel, "2012-06")
    ft = QS.features(panel, f, cache=QS.Cache(panel, [f]))
    ft2 = QS.features(panel, f)
    for n in (0, 5, 11):
        cik = panel["cik"][n]
        fr = pd.DataFrame({"close": panel["unadj"][: f + 1, n].astype(float)}, index=pd.to_datetime(panel["days"][: f + 1]))
        ref = RES.sigma_pct(RES.closes_by_day(fr), panel["days"][: f + 1], bars=QS.LV_WINDOW)
        assert abs(ft.loc[cik, "sigma"] - ref) <= 10 ** -RES.PCT_DP
        assert ft.loc[cik, "sigma"] == ft2.loc[cik, "sigma"]          # cache == the literal call, bitwise
        lit = HBS.rolling_sigma(panel["pr"][: f + 1, n].astype(np.float64), n=QS.LV_WINDOW)[-1]
        assert ft.loc[cik, "sigma"] == lit


def test_NEG_a_hole_inside_the_window_is_not_eligible(panel):
    p = copy.deepcopy(panel)
    f = _f_at(p, "2012-06")
    for k in ("adjc", "unadj", "vol"):
        p[k][f - 30, 3] = np.nan
    rebuild_returns(p)
    ft = QS.features(p, f)
    assert np.isnan(ft.loc[p["cik"][3], "sigma"]) and ft.loc[p["cik"][3], "reason"] == "E5"
    assert ft.loc[p["cik"][4], "in_w"]


def test_float64_cast_survives_a_planted_spike():
    p = make_panel(n=2, seed=3, sig=[0.002, 0.002])
    f = _f_at(p, "2013-06")
    a = np.asarray(p["adjc"], np.float64)
    a[f - 1000:, 0] *= 10.0                                           # a +900% day 1,000 sessions before f
    p["adjc"] = a.astype(np.float32)
    p["unadj"] = p["adjc"].copy()
    rebuild_returns(p)
    x = p["pr"][: f + 1, 0]
    ref = float(np.std(x[f - QS.LV_WINDOW + 1: f + 1].astype(np.float64), ddof=1))
    ours = QS.features(p, f).loc[p["cik"][0], "sigma"]
    assert abs(ours - ref) / ref < 1e-6
    raw = HBS.rolling_sigma(x, n=QS.LV_WINDOW)[-1]                   # NO cast: the fixture must bite
    assert abs(raw - ref) / ref > 0.01


# ── 2. no leak ───────────────────────────────────────────────────────────────────────────────────
def _cmp(a, b):
    pd.testing.assert_frame_equal(a.drop(columns=["type"]), b.drop(columns=["type"]))


def test_NEG_bars_after_f_never_move_a_feature(panel):
    f = _f_at(panel, "2012-09")
    base = QS.features(panel, f)
    p = copy.deepcopy(panel)
    rng = np.random.default_rng(9)
    for k in ("adjc", "unadj"):
        p[k][f + 1:] = p[k][f + 1:] * rng.uniform(0.2, 5.0, p[k][f + 1:].shape).astype(np.float32)
    p["vol"][f + 1:] = 1.0
    rebuild_returns(p)
    _cmp(base, QS.features(p, f))
    q = copy.deepcopy(panel)
    for k in ("adjc", "unadj", "vol"):
        q[k][f + 1, :] = np.nan                                       # the old E4 read f + 1
    rebuild_returns(q)
    _cmp(base, QS.features(q, f))


def test_NEG_check_no_leak_raises():
    with pytest.raises(QS.LeakError):
        QS.check_no_leak(10, [10, 11], [])
    with pytest.raises(QS.LeakError):
        QS.check_no_leak(10, [10], [11])
    QS.check_no_leak(10, [10], [12])


# ── 3. fy_asof ───────────────────────────────────────────────────────────────────────────────────
def test_fy_asof():
    rows = [("2012-03-01", "2011-12-31", None, 1, "tag", 10), ("2012-07-01", "2010-12-31", None, 2, "tag", 10)]
    assert QS.fy_asof(rows, "2012-07-31")[1] == "2011-12-31"          # latest period end, not latest filing
    assert QS.fy_asof(rows, "2012-02-29") is None


def test_NEG_fy_filed_the_day_after_is_invisible_and_stale_is_none():
    rows = [("2012-03-02", "2011-12-31", None, 1, "tag", 10), ("2011-03-01", "2010-12-31", None, 1, "tag", 10)]
    assert QS.fy_asof(rows, "2012-03-01")[1] == "2010-12-31"
    assert QS.fy_asof([rows[1]], "2012-07-01") is None                # 2010-12 is older than 18 months


# ── 4. market cap ────────────────────────────────────────────────────────────────────────────────
def _split_panel(split_after_filing=True):
    p = make_panel(n=3, seed=4, sig=[0.01] * 3)
    f = _f_at(p, "2012-06")
    s = f - 20 if split_after_filing else _f_at(p, "2012-01")
    u = np.asarray(p["unadj"], np.float64)
    u[:s, 0] *= 4.0                                                    # 4-for-1 on day s
    p["unadj"] = u.astype(np.float32)
    p["split_days"][0] = [(s, 1.0, 4.0)]
    return p, f


def test_cap_carries_a_split_after_the_filing():
    p, f = _split_panel(True)
    ft = QS.features(p, f)
    assert ft.loc[p["cik"][0], "cap"] == pytest.approx(1e8 * 4 * float(p["unadj"][f, 0]), rel=1e-6)
    assert not ft.loc[p["cik"][0], "nonint_split"]                    # 4:1 is an integer split


def test_NEG_a_split_before_the_filing_carries_one():
    p, f = _split_panel(False)
    ft = QS.features(p, f)
    assert ft.loc[p["cik"][0], "cap"] == pytest.approx(1e8 * float(p["unadj"][f, 0]), rel=1e-6)


def test_NEG_no_shares_row_is_not_eligible(panel):
    p = copy.deepcopy(panel)
    f = _f_at(p, "2012-06")
    p["fund"][p["cik"][2]]["shares"] = []
    ft = QS.features(p, f)
    assert ft.loc[p["cik"][2], "reason"] == "E8" and not ft.loc[p["cik"][2], "in_w"]


def test_nonint_split_records():
    assert QS._nonint_split(1000, 801) and QS._nonint_split(2, 3)
    assert not QS._nonint_split(1, 4) and not QS._nonint_split(4, 1)
    p, f = _split_panel(True)
    p["split_days"][0] = [(f - 20, 1000.0, 801.0)]
    assert QS.features(p, f).loc[p["cik"][0], "nonint_split"]


# ── 5. floors ────────────────────────────────────────────────────────────────────────────────────
def test_floors_are_the_house_constants():
    assert QS.FLOOR_PRICE is SF.MIN_SHARE_PRICE and QS.FLOOR_CAP is SF.MIN_CAP_USD and QS.FLOOR_DVOL is SF.THIN_DOLLAR_VOL
    assert QS.DVOL_BARS is RES.VOL_AVG_BARS


def test_NEG_floors_cut_just_under_and_move_when_patched(panel, monkeypatch):
    f = _f_at(panel, "2012-06")
    ft = QS.features(panel, f)
    c = panel["cik"][1]
    r = ft.loc[c]
    for name, col, reason in (("FLOOR_PRICE", "price", "E6"), ("FLOOR_DVOL", "dvol", "E7"), ("FLOOR_CAP", "cap", "E8")):
        monkeypatch.setattr(QS, name, float(r[col]) * 1.0001)
        assert QS.features(panel, f).loc[c, "reason"] == reason
        monkeypatch.setattr(QS, name, float(r[col]) * 0.9999)
        assert QS.features(panel, f).loc[c, "in_w"]
        monkeypatch.undo()


def test_dvol_is_the_house_expression_on_unadjusted_series(panel):
    f = _f_at(panel, "2012-06")
    n = 6
    c = pd.Series(panel["unadj"][: f + 1, n].astype(float))
    v = pd.Series(panel["vol"][: f + 1, n].astype(float))
    want = (c * v).iloc[-50:].median()
    ft = QS.features(panel, f)
    assert ft.loc[panel["cik"][n], "dvol"] == pytest.approx(want)
    p = copy.deepcopy(panel)
    p["adjc"][:, n] *= 3.0                                            # NEG: rescaling adjc moves nothing
    assert QS.features(p, f).loc[p["cik"][n], "dvol"] == pytest.approx(want)


# ── 6. E3 / E9 ───────────────────────────────────────────────────────────────────────────────────
def test_NEG_financial_sic_and_non_common_type_are_out(panel):
    p = copy.deepcopy(panel)
    f = _f_at(p, "2012-06")
    p["fund"][p["cik"][0]]["sic"] = [("2009-03-01", "6021")]
    p["listing_type"][1] = "ETF"
    p["listing_type"][2] = "ADRC"
    p["listing_type"][3] = None
    ft = QS.features(p, f)
    assert ft.loc[p["cik"][0], "reason"] == "E3"
    assert ft.loc[p["cik"][1], "reason"] == "E9" and ft.loc[p["cik"][2], "reason"] == "E9"
    assert ft.loc[p["cik"][3], "in_w"] and ft.loc[p["cik"][3], "type_unknown"]


# ── 7. universes ─────────────────────────────────────────────────────────────────────────────────
def _no_gp_panel():
    p = make_panel(n=24, seed=7)
    c = p["cik"][0]
    p["fund"][c]["fy"] = [(a, b, s, None, None, at) for a, b, s, g, src, at in p["fund"][c]["fy"]]
    p["fund"][c]["sic"] = [("2009-03-01", "4911")]
    p["listing_type"] = dict(p["listing_type"])
    return p


def test_NEG_no_gross_profit_is_in_w_not_g():
    p = _no_gp_panel()
    f = _f_at(p, "2012-06")
    ft = QS.features(p, f)
    c = p["cik"][0]
    assert ft.loc[c, "in_w"] and not ft.loc[c, "in_g"] and ft.loc[c, "e2_out"]
    sc = QS.scores(ft)
    assert c not in sc["q"].index and c not in sc["qlv"].index and c not in sc["lv_g"].index
    assert c in sc["lv"].index


def test_NEG_a_g_basket_never_holds_a_w_only_name():
    p = _no_gp_panel()
    forms = QS.formation_days(p["days"], first=QS.MIN_START, last="2013-10-31")
    feats = [QS.features(p, f) for f in forms]
    w = QS.make_world(p, feats, forms)
    c = w["ciks"].index(p["cik"][0])
    arm = QS.run_arm(w, "qlv", table=QS.zero_table())
    bk = QS._engine(w, lambda pp, prev: QS._adjust(prev & np.isfinite(w["score"]["qlv"][pp])[None, :],
                                                   np.isfinite(w["score"]["qlv"][pp]),
                                                   int(arm["targets"][pp].sum()), np.random.default_rng(1)),
                    30, table=QS.zero_table(), keep_weights=False)
    assert not arm["targets"][:, c].any()
    bk2 = QS.run_random(w, arm, "qlv", kind="plain", table=QS.zero_table(), draws=30, seed=1)
    assert bk2["n"].shape == (30, w["T"]) and bk["n"].shape == (30, w["T"])
    lvarm = QS.run_arm(w, "lv", table=QS.zero_table())
    assert np.isfinite(w["score"]["lv"][:, c]).any() and not np.isfinite(w["score"]["qlv"][:, c]).any()
    del lvarm
    uni = QS.universe_block(p, feats, forms, {k: {"run": QS.run_arm(w, k, table=QS.zero_table())} for k in QS.ARMS})
    june = [k for k in uni["e2_missing"]][0]
    assert uni["e2_missing"][june]["names_n"] == 1 and uni["e2_missing"][june]["by_sic2"]["49"] == [1, 1]
    assert 0 < uni["e2_missing"][june]["share_of_w_cap_pct"] < 100


# ── 8. ranks ─────────────────────────────────────────────────────────────────────────────────────
def test_pct_rank_and_scores():
    r = QS.pct_rank(pd.Series({"a": 1.0, "b": 2.0, "c": 2.0, "d": 3.0}))
    assert r["d"] == 1.0 and r["b"] == r["c"] == 2.5 / 4
    ft = pd.DataFrame({"gpa": [0.1, 0.5, 0.3, np.nan], "sigma": [1.0, 2.0, 3.0, 0.5], "sigma_w": [1, 2, 3, 4.0],
                       "in_w": [True] * 4, "in_g": [True, True, True, False]}, index=list("abcd"))
    s = QS.scores(ft)
    want = QS.pct_rank((s["q"] + s["lv_g"]) / 2)
    pd.testing.assert_series_equal(s["qlv"], want)
    assert s["lv"]["d"] == 1.0 and s["lv_g"]["a"] == 1.0              # lower sigma ranks higher
    assert "d" in s["lv"].index and "d" not in s["lv_g"].index         # NEG: a W-only name moves lv, not lv_g
    s2 = QS.scores(ft.drop(index="d"))
    assert s2["lv_g"].equals(s["lv_g"]) and not s2["lv"].equals(s["lv"].drop(index="d"))


# ── 9. holdings ──────────────────────────────────────────────────────────────────────────────────
def test_step_holdings_thresholds():
    rank = {"a": 0.81, "b": 0.80, "c": 0.60, "d": 0.59, "e": 0.75, "f": 0.95}
    elig = set(rank)
    assert "a" in QS.step_holdings(set(), rank, elig)
    assert "b" not in QS.step_holdings(set(), rank, elig)               # NEG
    h = QS.step_holdings({"c", "d", "f"}, rank, elig)
    assert "c" in h and "d" not in h                                    # NEG at 0.59
    assert "e" not in QS.step_holdings(set(), rank, elig)               # NEG: 0.75 never enters
    assert "f" not in QS.step_holdings({"f"}, rank, elig - {"f"})       # NEG: no longer eligible


def test_vectorised_targets_equal_step_holdings():
    rng = np.random.default_rng(2)
    C = 50
    score = np.where(rng.random(C) < 0.8, rng.random(C), np.nan)
    w = {"score": {"qlv": score[None, :]}}
    prev = rng.random((1, C)) < 0.3
    got = QS._arm_targets(w, "qlv")(0, prev)[0]
    rank = {i: score[i] for i in range(C) if np.isfinite(score[i])}
    want = QS.step_holdings({i for i in range(C) if prev[0, i]}, rank, set(rank))
    assert set(np.flatnonzero(got)) == want


# ── synthetic period-level worlds ────────────────────────────────────────────────────────────────
def world_from(R, score, *, spy, rf=None, has=None, tier=None, in_w=None, chain=None, start=(2012, 6)):
    T, C = R.shape
    y, m = start
    days, per = [], []
    for p in range(T):
        days.append(f"{y:04d}-{m:02d}-28")
        per.append((p, p, p))
        m += 1
        if m > 12:
            y, m = y + 1, 1
    fin = np.isfinite(score)
    return {"T": T, "C": C, "ciks": [str(i) for i in range(C)],
            "chain": np.tile(np.arange(C), (T, 1)) if chain is None else chain,
            "in_w": fin if in_w is None else in_w, "in_g": fin,
            "tier": (np.tile((np.arange(C) % 5) + 1, (T, 1)) if tier is None else tier),
            "forced": np.where(fin, 0, 2), "score": {a: score for a in QS.ARMS}, "R": R,
            "has": np.ones((T, C), bool) if has is None else has, "periods": per,
            "year": np.array([int(d[:4]) for d in days]), "spy": spy,
            "rf": np.zeros(T) if rf is None else rf, "_days": days}


# ── 10-12. execution, accounting, chain ends ─────────────────────────────────────────────────────
def test_NEG_entrant_does_not_earn_the_fill_day_move(panel):
    p = copy.deepcopy(panel)
    forms = QS.formation_days(p["days"], first=QS.MIN_START, last="2013-10-31")
    f = forms[0]
    tr = np.asarray(p["tr"], np.float64)
    tr[f + 1, 0] = 0.5
    tr[f + 2, 1] = 0.5
    p["tr"] = tr.astype(np.float32)
    pr = QS.period_returns(p, forms)
    base = QS.period_returns(panel, forms)
    assert pr["pret"][0, 0] == pytest.approx(base["pret"][0, 0])        # f + 1 is not earned
    assert pr["pret"][0, 1] > base["pret"][0, 1] + 0.3                 # f + 2 is earned


def test_NEG_unfilled_buy_stays_cash_and_stale_sell_counted():
    T, C = 3, 5
    R = np.full((T, C), 0.01)
    score = np.tile(np.array([0.9, 0.1, 0.2, 0.3, 0.95]), (T, 1))
    has = np.ones((T, C), bool)
    has[0, 4] = False                                                    # a new entrant with no bar on e
    w = world_from(R, score, spy=np.zeros(T), has=has)
    run = QS.run_arm(w, "qlv", table=QS.zero_table())
    assert run["weights"][0][4] == 0 and run["weights"][0][0] == pytest.approx(0.5)
    assert int(run["counters"]["unfilled_buys"][0]) == 1
    assert run["gross"][0, 0] == pytest.approx(0.005)                    # half in cash at 0%
    score2 = score.copy()
    score2[1:, 0] = 0.1
    has2 = np.ones((T, C), bool)
    has2[1, 0] = False                                                   # a leaver with no bar on e
    w2 = world_from(R, score2, spy=np.zeros(T), has=has2)
    run2 = QS.run_arm(w2, "qlv", table=QS.zero_table())
    assert int(run2["counters"]["stale_sells"][0]) == 1


def test_accounting_turnover_and_costs():
    rng = np.random.default_rng(5)
    T, C = 12, 40
    R = rng.normal(0.01, 0.05, (T, C))
    score = rng.random((T, C))
    w = world_from(R, score, spy=rng.normal(0.01, 0.04, T))
    z = QS.run_arm(w, "qlv", table=QS.zero_table())
    assert z["turnover"][0, 0] == pytest.approx(1.0)
    assert np.allclose(z["net"], z["gross"])
    assert np.allclose(z["weights"].sum(1), 1.0)
    t = {"bps": {"2012": [5, 6, 7, 8, 9], "2013": [5, 6, 7, 8, 9]}}
    c = QS.run_arm(w, "qlv", table=t)
    trades = c["turnover"][0] > 0
    assert (c["net"][0][trades] < c["gross"][0][trades]).all()          # NEG: never above


def test_NEG_chain_ends_frozen_or_zero_by_kind(panel):
    forms = QS.formation_days(panel["days"], first=QS.MIN_START, last="2013-10-31")
    per = QS.periods(panel["days"], forms)
    f, e, end = per[2]
    p = copy.deepcopy(panel)
    for n in (0, 1, 2):
        for k in ("adjc", "unadj", "vol"):
            p[k][e + 5:, n] = np.nan
    rebuild_returns(p)
    p["end_kind"] = ["delisted", "rename_break", "handoff_end"] + ["alive"] * (len(p["cik"]) - 3)
    lc = QS.period_returns(p, forms)
    zz = QS.period_returns(p, forms, delist="zero")
    assert zz["pret"][2, 0] == -1.0 and lc["pret"][2, 0] > -1.0
    assert zz["pret"][2, 1] == lc["pret"][2, 1] and zz["pret"][2, 2] == lc["pret"][2, 2]
    assert lc["pret"][3, 0] == 0.0 and not lc["has_bar_e"][3, 0]       # frozen, gone next period


# ── 13-14. random baskets ────────────────────────────────────────────────────────────────────────
def _rand_world(seed=3, T=10, C=60):
    rng = np.random.default_rng(seed)
    score = rng.random((T, C))
    score[rng.random((T, C)) < 0.2] = np.nan
    tier = rng.integers(1, 6, (T, C))
    return world_from(rng.normal(0.01, 0.05, (T, C)), score, spy=rng.normal(0.01, 0.04, T), tier=tier)


def test_NEG_plain_baskets_match_count_and_universe(monkeypatch):
    w = _rand_world()
    arm = QS.run_arm(w, "qlv", table=QS.zero_table())
    seen = []
    real = QS._engine

    def wrap(world, fn, B, **kw):
        def fn2(p, prev):
            M = fn(p, prev)
            seen.append((p, M.copy()))
            return M
        return real(world, fn2, B, **kw)
    monkeypatch.setattr(QS, "_engine", wrap)
    QS.run_random(w, arm, "qlv", kind="plain", table=QS.zero_table(), draws=25, seed=7)
    monkeypatch.setattr(QS, "_engine", real)
    for p, M in seen:
        assert (M.sum(1) == arm["targets"][p].sum()).all()
        assert not (M & ~np.isfinite(w["score"]["qlv"][p])[None, :]).any()
    a = QS.run_random(w, arm, "qlv", kind="plain", table=QS.zero_table(), draws=25, seed=7)
    b = QS.run_random(w, arm, "qlv", kind="plain", table=QS.zero_table(), draws=25, seed=7)
    c = QS.run_random(w, arm, "qlv", kind="plain", table=QS.zero_table(), draws=25, seed=8)
    assert np.array_equal(a["gross"], b["gross"]) and not np.array_equal(a["gross"], c["gross"])


def test_NEG_tier_baskets_match_every_tier():
    w = _rand_world(seed=4)
    arm = QS.run_arm(w, "qlv", table=QS.zero_table())
    QS.run_random(w, arm, "qlv", kind="tier", table=QS.zero_table(), draws=20, seed=3)   # asserts inside
    tg, tiers = arm["targets"][0], w["tier"][0]
    good = tg[None, :].copy()
    assert QS.tier_mix_ok(good, tg, tiers)
    bad = good.copy()
    i = np.flatnonzero(tg & (tiers == 1))[0]
    j = np.flatnonzero(~tg & (tiers == 2) & np.isfinite(w["score"]["qlv"][0]))[0]
    bad[0, i], bad[0, j] = False, True                                  # right total, wrong mix
    assert bad.sum() == good.sum() and not QS.tier_mix_ok(bad, tg, tiers)


# ── 15-16. planted signal, null, the tilt trap ───────────────────────────────────────────────────
def _labels(w, *, baskets=60, draws=200, seed=1):
    r = QS.evaluate_world_arm(w, "qlv", w["_days"], table=QS.zero_table(), baskets_n=baskets, draws=draws, seed=seed)
    return QS._label(r["eval"]["full"], r["eval"]["oos"]), r["eval"]["full"]


def test_planted_signal_is_an_edge():
    rng = np.random.default_rng(11)
    T, C = 120, 300
    mkt = rng.normal(0.008, 0.04, T)
    score = rng.random((T, C))
    R = mkt[:, None] + 0.02 * (score - 0.5) + rng.normal(0, 0.05, (T, C))
    (v, k), full = _labels(world_from(R, score, spy=mkt))
    assert full["beats_p95_plain"] and full["beats_p95_tier"] and v == "edge"


def test_NEG_no_relation_rarely_labels():
    hits = 0
    for s in range(20):
        rng = np.random.default_rng(1000 + s)
        T, C = 120, 300
        mkt = rng.normal(0.008, 0.04, T)
        score = rng.random((T, C))
        R = mkt[:, None] + rng.normal(0, 0.05, (T, C))
        (v, _), _f = _labels(world_from(R, score, spy=mkt), baskets=40, draws=150, seed=s)
        hits += v in ("edge", "lead")
    assert hits <= 2


def test_NEG_the_tilt_trap_is_not_an_edge():
    labelled = beats = 0
    for s in range(40):
        rng = np.random.default_rng(2000 + s)
        T, C = 120, 400
        mkt = rng.normal(0.01, 0.045, T)
        style = rng.normal(0.0, 0.06 / np.sqrt(12), T)
        load = rng.normal(0, 1, C)
        R = mkt[:, None] + style[:, None] * load[None, :] + rng.normal(0, 0.09, (T, C))
        score = np.tile(pd.Series(load).rank().to_numpy() / C, (T, 1))
        (v, _), full = _labels(world_from(R, score, spy=mkt), baskets=40, draws=150, seed=s)
        labelled += v in ("edge", "lead")
        beats += bool(full["beats_p95_plain"])
    assert labelled <= 4
    assert beats > 4                                                     # the fixture contains the trap


# ── 17. verdict ──────────────────────────────────────────────────────────────────────────────────
def _full(lo, hi, plain=True, tier=True, cagr=10.0, spy=8.0, p95=5.0):
    return {"net": {"alpha_ci_pct": (lo, hi), "cagr_pct": cagr, "alpha_pct": (lo + hi) / 2},
            "beats_p95_plain": plain, "beats_p95_tier": tier, "beats_p95": plain and tier, "spy_cagr_pct": spy,
            "random": {"plain": {"p95": {"net_cagr": p95}}, "tier": {"p95": {"net_cagr": p95}}}}


def test_NEG_verdict_truth_table():
    oos_pos, oos_neg = {"net": {"alpha_pct": 1.0}}, {"net": {"alpha_pct": -0.1}}
    assert QS.verdict(_full(-0.5, 3.0), oos_pos)[0] == "null"                  # the trap
    assert QS.verdict(_full(0.5, 3.0, tier=False), oos_pos)[0] == "lead"
    assert QS.verdict(_full(0.5, 3.0, plain=False), oos_pos)[0] == "lead"
    assert QS.verdict(_full(0.5, 3.0), oos_neg)[0] == "lead"
    assert QS.verdict(_full(0.5, 3.0), oos_pos) == ("edge", "return")
    assert QS.verdict(_full(-3.0, -0.5), oos_pos) == ("inverted", None)
    assert QS.verdict(_full(0.5, 3.0, cagr=7.0), oos_pos) == ("edge", "risk_only")
    assert QS.bonferroni_pctile() == 100 - (100 - QS.EDGE_PCTILE) / len(QS.DIAG_ARMS) == 98.75


# ── 18-19. bootstrap, metrics ────────────────────────────────────────────────────────────────────
def test_block_bootstrap_keeps_periods_together():
    seen = []
    T = 30
    QS.block_boot_ci(lambda idx: seen.append(idx.copy()) or 0.0, T, block=6, draws=5, seed=1)
    for idx in seen:
        assert len(idx) == T
        runs = idx.reshape(-1, 6)
        assert all(((r - r[0]) % T == np.arange(6)).all() for r in runs)


def test_NEG_block_bootstrap_ci_zero_and_planted():
    rng = np.random.default_rng(3)
    T = 150
    spy = rng.normal(0.01, 0.04, T)
    rf = np.zeros(T)
    r0 = spy + rng.normal(0, 0.01, T)
    r0 = r0 - (r0 - spy).mean()
    lo, hi = QS.block_boot_ci(QS._alpha_fn(r0, spy, rf), T, draws=500)
    assert lo < 0 < hi
    lo, hi = QS.block_boot_ci(QS._alpha_fn(r0 + 0.01, spy, rf), T, draws=500)
    assert lo > 0


def test_metrics_hand_series():
    r = np.array([0.02, -0.01, 0.03, 0.0, 0.01, -0.02, 0.04, 0.01, -0.03, 0.02, 0.01, 0.0])
    spy = np.array([0.01, 0.0, 0.02, -0.01, 0.01, -0.01, 0.03, 0.0, -0.02, 0.01, 0.01, 0.01])
    rf = np.full(12, 0.001)
    m = QS.metrics(r, spy, rf)
    assert m["cagr_pct"] == pytest.approx((np.prod(1 + r) - 1) * 100, abs=1e-9)
    assert m["vol_pct"] == pytest.approx(np.std(r, ddof=1) * np.sqrt(12) * 100, abs=1e-9)
    ex = r - rf
    assert m["sharpe"] == pytest.approx(ex.mean() / ex.std(ddof=1) * np.sqrt(12), abs=1e-9)
    eq = np.cumprod(1 + r)
    pk = np.maximum.accumulate(np.concatenate([[1], eq]))
    assert m["max_dd_monthly_pct"] == pytest.approx(((np.concatenate([[1], eq]) / pk) - 1).min() * 100, abs=1e-9)
    mx = spy - rf
    b = np.polyfit(mx, ex, 1)
    assert m["beta"] == pytest.approx(b[0], abs=1e-9) and m["alpha_pct"] == pytest.approx(b[1] * 1200, abs=1e-9)


# ── 20. survivors only, per CIK ──────────────────────────────────────────────────────────────────
def test_NEG_survivors_are_per_cik():
    p = {"cik": ["A", "A", "B", "C"], "survivor": np.array([True, True, False, True])}
    assert QS.survivor_ciks(p) == ["A", "C"]                            # A's earlier rename_break chain stays
    panel = make_panel(n=24, seed=5)
    forms = QS.formation_days(panel["days"], first=QS.MIN_START, last="2013-10-31")
    feats = [QS.features(panel, f) for f in forms]
    w_all = QS.make_world(panel, feats, forms)
    w_s = QS.make_world(panel, feats, forms, mask=QS.survivor_ciks(panel))
    a = QS.run_arm(w_all, "qlv", table=QS.zero_table())["gross"]
    assert np.array_equal(a, QS.run_arm(w_s, "qlv", table=QS.zero_table())["gross"])
    panel["survivor"] = np.array([i % 3 != 0 for i in range(24)])
    w_d = QS.make_world(panel, feats, forms, mask=QS.survivor_ciks(panel))
    assert not np.array_equal(a, QS.run_arm(w_d, "qlv", table=QS.zero_table())["gross"])


# ── 21. costs ────────────────────────────────────────────────────────────────────────────────────
def test_NEG_spread_table_mean_of_name_medians_and_carry():
    rq, smp = [], {}
    for y, n in ((2012, 25), (2013, 5)):
        for k in range(1, 6):
            for i in range(n):
                t = f"X{y}{k}{i}"
                rq.append({"year": y, "tier": k, "ticker": t, "day": f"{y}-07-01"})
                smp[(t, f"{y}-07-01")] = float(k * 10 + i)
    tb = QS.spread_table(smp, rq)
    assert tb["bps"]["2012"][0] == pytest.approx(np.mean([10 + i for i in range(25)]))
    assert tb["carried_years"]["2013-t1"] == 2012 and tb["bps"]["2013"] == tb["bps"]["2012"]
    with pytest.raises(ValueError):
        QS.spread_table(smp, [r for r in rq if r["year"] == 2013])     # never a silent 0


def test_forced_exit_tiers():
    br = (1e9, 2e9, 3e9, 4e9)
    assert QS.tier_of(5e8, br) == 5 and QS.tier_of(None, br) == 5 and QS.tier_of(float("nan"), br) == 5
    assert QS.tier_of(3.5e9, br) == 2 and QS.tier_of(9e9, br) == 1
    T, C = 3, 6
    score = np.tile(np.array([0.99, 0.95, 0.1, 0.2, 0.3, 0.4]), (T, 1))
    score[1:, :2] = np.nan                                               # both leave W at period 1
    w = world_from(np.full((T, C), 0.01), score, spy=np.zeros(T))
    w["forced"] = w["forced"].copy()
    w["forced"][1, 0], w["forced"][1, 1] = 1, 2
    run = QS.run_arm(w, "qlv", table=QS.zero_table())
    assert int(run["counters"]["forced_by_breakpoint"][0]) == 1 and int(run["counters"]["forced_no_cap"][0]) >= 1


# ── 22. sample bounds ────────────────────────────────────────────────────────────────────────────
def test_NEG_formations_after_the_newest_filing_are_refused(panel):
    days = panel["days"]
    forms = QS.formation_days(days, first=QS.MIN_START, last="2013-10-31")
    assert days[forms[0]] == "2012-06-29" and days[forms[-1]] <= "2013-10-31"
    with pytest.raises(ValueError):
        QS.assert_in_sample(forms + [QS.month_ends(days)[-1]], days, "2013-10-31")


# ── 23. bounds never carry the verdict ───────────────────────────────────────────────────────────
def test_NEG_gap_neutral_zeroes_only_gap_days(panel):
    p = copy.deepcopy(panel)
    forms = QS.formation_days(p["days"], first=QS.MIN_START, last="2013-10-31")
    f, e, end = QS.periods(p["days"], forms)[1]
    tr = np.asarray(p["tr"], np.float64)
    tr[e + 3, 0] = -0.40
    tr[e + 4, 1] = -0.20
    p["tr"] = tr.astype(np.float32)
    p["gap_days"] = {0: [e + 3], 1: []}
    raw = QS.period_returns(p, forms)
    neu = QS.period_returns(p, forms, gap="neutral")
    assert neu["pret"][1, 0] > raw["pret"][1, 0] + 0.3
    assert neu["pret"][1, 1] == raw["pret"][1, 1]


def test_NEG_verdict_called_once_on_the_main_run(monkeypatch):
    p = make_panel(n=24, seed=8)
    forms = QS.formation_days(p["days"], first=QS.MIN_START, last="2013-10-31")
    feats = QS.compute_feats(p, forms)
    calls = []
    real = QS.verdict
    monkeypatch.setattr(QS, "verdict", lambda full, oos: calls.append(1) or real(full, oos))
    art = QS.run_study(p, feats_by_f=feats, forms=forms, table=QS.zero_table(), baskets_n=10, draws=30)
    assert len(calls) == 1 and art["verdict"] in ("edge", "lead", "null", "inverted")
    assert set(art["survivorship"]["gap_neutral"]) >= {"qlv", "ew_w"}


# ── 24. as-filed arithmetic ──────────────────────────────────────────────────────────────────────
def test_NEG_asfiled_classes():
    assert QS.classify_row(10.0, [("a", 10.0), ("b", 12.0)]) == "vx_first"
    assert QS.classify_row(12.0, [("a", 10.0), ("b", 12.0)]) == "vx_later"
    assert QS.classify_row(11.0, [("a", 10.0), ("b", 12.0)]) == "vx_neither"
    assert QS.classify_row(10.0, [("a", 10.0), ("b", 10.0)]) == "unchanged_eq"
    assert QS.classify_row(10.0, []) == "no_sec_fact"
    fy = [("2015-03-01", "2014-12-31", "2014-01-01", 50.0, "tag", 100.0),
          ("2016-03-01", "2015-12-31", "2015-01-01", 60.0, "derived", 120.0)]
    sa = [(None, "2014-12-31", "2015-03-01", "10-K", 100.0), (None, "2015-12-31", "2016-03-01", "10-K", 110.0),
          (None, "2015-12-31", "2017-03-01", "10-K", 120.0)]
    sg = [("2014-01-01", "2014-12-31", "2015-03-01", "10-K", 50.0),
          ("2014-04-01", "2014-12-31", "2015-03-01", "10-K", 999.0)]          # another duration: ignored
    res = QS.audit_rows(fy, sa, sg)
    assert res["assets"]["unchanged_eq"] == 1 and res["assets"]["vx_later"] == 1
    assert res["gross_profit"]["unchanged_eq"] == 1 and res["gross_profit"]["derived_not_checked"] == 1
    assert res["vx_later"] and res["vx_later"][0]["end"] == "2015-12-31"
    early = [(None, "2014-12-31", "2014-12-01", "10-K", 50.0)] + sa      # NEG: stamped before the period end
    assert QS.audit_rows(fy[:1], early, [])["assets"]["unchanged_eq"] == 1


# ── 25. today's list ─────────────────────────────────────────────────────────────────────────────
def test_NEG_today_list_asks_v1_only_for_stale_names():
    p = make_panel(n=24, seed=9, end="2026-12-11", newest="2026-09-28")
    for c in p["cik"]:
        p["fund"][c]["fy"] = [(f"{y + 1}-03-01", f"{y}-12-31", f"{y}-01-01", 100.0, "tag", 1000.0) for y in range(2008, 2026)]
        p["fund"][c]["shares"] = [(f"{y + 1}-03-01", f"{y}-12-31", 1e8) for y in range(2008, 2026)]
    stale = p["cik"][0]
    p["fund"][stale]["fy"] = [r for r in p["fund"][stale]["fy"] if r[1] <= "2024-12-31"]
    calls = []

    def fake(t):
        calls.append(t)
        return {"end_date": "2025-12-31", "filing_date": "2026-03-01", "gp": 900.0, "assets": 1000.0}
    out = QS.today_list(p, as_of=p["days"][-1], fetch_v1=fake)
    assert calls == ["T0"] and out["v1_refreshed_n"] == 1
    top = {r["cik"]: r for r in out["top"]}
    assert top[stale]["gpa_src"] == "v1 latest filing"
    calls.clear()
    out2 = QS.today_list(p, as_of=p["days"][-1],
                         fetch_v1=lambda t: calls.append(t) or {"end_date": "2023-12-31", "filing_date": "2024-03-01",
                                                                "gp": 1.0, "assets": 1.0})
    assert out2["v1_refreshed_n"] == 0                                    # NEG: not newer -> ignored


def test_NEG_v1_is_reachable_only_from_today_list():
    tree = ast.parse((BACKEND / "scripts" / "quality_lowvol_study.py").read_text())
    owners = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            for sub in ast.walk(node):
                nm = getattr(sub, "attr", None) or getattr(sub, "id", None) or getattr(sub, "name", None) or getattr(sub, "module", None)
                if nm in ("fetch_v1_annual", "massive_fundamentals"):
                    owners.append(node.name)
    top = [n for n in tree.body if not isinstance(n, (ast.FunctionDef, ast.ClassDef))]
    for n in top:
        for sub in ast.walk(n):
            nm = getattr(sub, "attr", None) or getattr(sub, "id", None) or getattr(sub, "module", None)
            assert nm not in ("fetch_v1_annual", "massive_fundamentals")
    assert owners and set(owners) == {"today_list"}
    bad = ast.parse("def features():\n    return QD.fetch_v1_annual\n")
    names = [getattr(s, "attr", None) for s in ast.walk(bad)]
    assert "fetch_v1_annual" in names                                    # the scan would catch it


# ── 26. run log ──────────────────────────────────────────────────────────────────────────────────
def test_NEG_run_log(tmp_path):
    a = QS.run_log(tmp_path, ("h1", "s", "p"), "null", None)
    assert a["kind"] == "first" and a["prior_runs_n"] == 0
    b = QS.run_log(tmp_path, ("h1", "s", "p"), "null", None)
    assert b["kind"] == "replay" and b["prior_runs_n"] == 0
    first_line = (tmp_path / "runs.jsonl").read_text().splitlines()[0]
    c = QS.run_log(tmp_path, ("h2", "s", "p"), "null", None)
    assert c["kind"] == "post_hoc" and c["prior_runs_n"] == 1 and c["prior_runs"][0]["prereg_commit"] == "h1"
    assert (tmp_path / "runs.jsonl").read_text().splitlines()[0] == first_line


# ── 27, 29. CLI ──────────────────────────────────────────────────────────────────────────────────
RTH = datetime(2026, 12, 9, 11, 0, tzinfo=ET)
NIGHT = datetime(2026, 12, 12, 1, 0, tzinfo=ET)


def test_NEG_main_refuses_in_rth_and_without_prereg(tmp_path):
    assert QS.main(["--stage", "fund", "--out", str(tmp_path)], now=RTH) == 2
    p = make_panel(n=12, seed=2)
    import pickle
    (tmp_path / "panel.pkl").write_bytes(pickle.dumps(p))
    assert QS.main(["--stage", "run", "--out", str(tmp_path)], now=NIGHT) == 2
    assert not (tmp_path / "run.done").exists()
    assert QS.main(["--stage", "fetch", "--out", str(tmp_path), "--as-of", "2026-12-12"], now=NIGHT) == 2


def _spread_files(out: Path, p):
    rq, smp = [], {}
    for y in (2012, 2013):
        for k in range(1, 6):
            for i in range(QS.SPREAD_MIN_N):
                t = f"S{y}{k}{i}"
                rq.append({"year": y, "tier": k, "cik": "x", "ticker": t, "day": f"{y}-07-02", "ts": [1]})
                smp[(t, f"{y}-07-02")] = 3.0 + k
    (out / "spread_requests.json").write_text(json.dumps(rq))
    (out / "spread_samples.json").write_text(json.dumps([[t, d, v] for (t, d), v in smp.items()]))


def test_run_twice_is_byte_identical_and_logged(tmp_path):
    import pickle
    p = make_panel(n=20, seed=6)
    (tmp_path / "panel.pkl").write_bytes(pickle.dumps(p))
    _spread_files(tmp_path, p)
    (tmp_path / "asfiled.json").write_text(json.dumps({"vx_later_examples": [], "stopped": None,   # 12-12 run gate
                                                        "ciks": 3, "sampled": 3}))
    (tmp_path / "today.json").write_text(json.dumps({"as_of": p["meta"]["as_of"], "top": []}))
    args = ["--stage", "run", "--out", str(tmp_path), "--prereg-commit", "abc123", "--run-date", "2026-12-12",
            "--baskets", "8", "--draws", "20", "--json", str(tmp_path / "a.json"), "--results", str(tmp_path / "a.txt")]
    assert QS.main(args, now=NIGHT) == 0
    a = (tmp_path / "a.json").read_bytes()
    assert QS.main(args, now=NIGHT) == 0
    assert (tmp_path / "a.json").read_bytes() == a
    assert (tmp_path / "run.done").exists()
    lines = (tmp_path / "runs.jsonl").read_text().splitlines()
    assert [json.loads(x)["kind"] for x in lines] == ["first", "replay"]
    art = json.loads(a)
    assert art["status"] == "measured" and art["post_hoc"] is False
    lit = QS.measured_literal(art)
    assert lit["verdict"] == art["verdict"] and lit["primary"]["net_alpha_pct"] == art["arms"]["qlv"]["full"]["net"]["alpha_pct"]


def test_NEG_smoke_writes_no_log_line_and_no_verdict(tmp_path):
    import pickle
    p = make_panel(n=16, seed=6)
    p["meta"]["limit"] = 200
    (tmp_path / "panel.pkl").write_bytes(pickle.dumps(p))
    assert QS.main(["--stage", "run", "--out", str(tmp_path), "--baskets", "5", "--draws", "10"], now=NIGHT) == 0
    art = json.loads((tmp_path / "quality_lowvol_smoke.json").read_text())
    assert art["status"] == "smoke" and art["verdict"] is None
    assert not (tmp_path / "runs.jsonl").exists()


# ── 28. the served literal ───────────────────────────────────────────────────────────────────────
def test_measured_literal_reproduces_from_the_artifact():
    pth = BACKEND / "scripts" / "quality_lowvol_measured.json"
    if not pth.exists():
        pytest.skip("not run yet — pinned once scripts/quality_lowvol_measured.json lands")
    art = json.loads(pth.read_text())
    lit = QS.measured_literal(art)
    assert lit["verdict"] == art["verdict"] and lit["primary"]["net_alpha_ci_pct"] == art["arms"]["qlv"]["full"]["net"]["alpha_ci_pct"]


# ── audit 12-12 defect 1: the share-count test that never reads the company's own median ───────────
def test_share_suspect_flag_both_sides_and_the_bounds():
    assert QS.share_suspect_flag(1e9, 1.01e9) and QS.share_suspect_flag(1e12, 1e12 * QS.SHARE_SUSPECT_MIN_TURNOVER * 0.99)
    assert not QS.share_suspect_flag(1e9, 1e9)                                    # NEG: exactly the cap
    assert not QS.share_suspect_flag(1e12, 1e12 * QS.SHARE_SUSPECT_MIN_TURNOVER)  # NEG: exactly the minimum
    assert not QS.share_suspect_flag(5e9, 5e7)                                    # NEG: 1% a day
    assert not QS.share_suspect_flag(float("nan"), 1e6) and not QS.share_suspect_flag(1e9, None)
    assert not QS.share_suspect_flag(0.0, 1e6)
    assert QS.SHARE_SUSPECT_MAX_TURNOVER == 1.0 and QS.EXCLUDE_SHARE_SUSPECT is True


def _one_row_panel(shares, vol=None):
    p = make_panel(n=12, seed=4)
    c = p["cik"][0]
    p["fund"][c]["shares"] = [("2012-03-01", "2011-12-31", shares)]                # a single-row company
    if vol is not None:
        p["vol"][:, 0] = vol
    return p, c


def test_single_row_company_with_a_cap_too_large_is_out_by_E10():
    p, c = _one_row_panel(1e12)                                                     # $5e13 cap, $50M a day
    f = _f_at(p, "2012-06")
    ft = QS.features(p, f)
    assert ft.loc[c, "share_suspect"] and ft.loc[c, "reason"] == "E10" and not ft.loc[c, "in_w"]
    assert not ft.loc[c, "nonfund_ok"]
    assert QS.share_suspects(p["fund"]) == {}                                     # the OLD test sees nothing


def test_cap_too_small_in_w_range_is_out_by_E10_and_under_the_floor_stays_E8():
    p, c = _one_row_panel(2e7, vol=1e8)                                             # $1B cap, $5B a day
    f = _f_at(p, "2012-06")
    assert QS.features(p, f).loc[c, "reason"] == "E10"
    p2, c2 = _one_row_panel(1e5)                                                    # $5M cap, $50M a day
    ft = QS.features(p2, f)
    assert ft.loc[c2, "share_suspect"] and ft.loc[c2, "reason"] == "E8"


def _at_turnover(t):
    """A single-row company whose 2012-06 cap is its median dollar volume / t."""
    p, c = _one_row_panel(1e8)
    f = _f_at(p, "2012-06")
    ft0 = QS.features(p, f)
    p["fund"][c]["shares"] = [("2012-03-01", "2011-12-31", float(ft0.loc[c, "dvol"]) / t / float(ft0.loc[c, "price"]))]
    return p, c, f


def test_turnover_3e5_is_out_by_E10_under_the_raised_bound(monkeypatch):
    assert QS.SHARE_SUSPECT_MIN_TURNOVER == 1e-4                                  # audit3 p10: the empty gap 8.3e-5 .. 3.7e-4
    p, c, f = _at_turnover(3e-5)
    ft = QS.features(p, f)
    assert float(ft.loc[c, "dvol"] / ft.loc[c, "cap"]) == pytest.approx(3e-5)
    assert ft.loc[c, "share_suspect"] and ft.loc[c, "reason"] == "E10" and not ft.loc[c, "in_w"]
    monkeypatch.setattr(QS, "SHARE_SUSPECT_MIN_TURNOVER", 2e-5)                    # NEG: the old bound let it into W
    assert QS.features(p, f).loc[c, "in_w"]


def test_NEG_turnover_2e4_stays_in_w():
    p, c, f = _at_turnover(2e-4)
    ft = QS.features(p, f)
    assert not ft.loc[c, "share_suspect"] and ft.loc[c, "in_w"] and ft.loc[c, "reason"] == ""


def _cache_dir(tmp_path):
    (tmp_path / "panel.pkl").write_bytes(b"panel")                                 # only its size and mtime are read
    return tmp_path


@pytest.mark.parametrize("name,value", [("EXCLUDE_SHARE_SUSPECT", False), ("EXCLUDE_NAME_MISMATCH", False),
                                        ("SHARE_SUSPECT_MIN_TURNOVER", 2e-5), ("SHARE_SUSPECT_MAX_TURNOVER", 2.0),
                                        ("FLOOR_PRICE", 1.0), ("FLOOR_CAP", 1.0), ("FLOOR_DVOL", 1.0)])
def test_NEG_feats_cache_is_stale_when_a_study_rule_changes(tmp_path, monkeypatch, name, value):
    p, c = _one_row_panel(1e12)
    forms = [_f_at(p, "2012-06")]
    out = _cache_dir(tmp_path)
    first = QS._feats_cached(out, p, forms)
    assert first[forms[0]].loc[c, "reason"] == "E10"
    monkeypatch.setattr(QS, name, value)
    calls = []
    real = QS.compute_feats
    monkeypatch.setattr(QS, "compute_feats", lambda *a, **k: calls.append(1) or real(*a, **k))
    again = QS._feats_cached(out, p, forms)
    assert calls == [1]                                                           # recomputed, never the stale rows
    if name == "EXCLUDE_SHARE_SUSPECT":
        assert again[forms[0]].loc[c, "in_w"] and again[forms[0]].loc[c, "in_w"] == QS.features(p, forms[0]).loc[c, "in_w"]


def test_feats_cache_is_reused_when_nothing_changes(tmp_path, monkeypatch):
    p, c = _one_row_panel(1e12)
    forms = [_f_at(p, "2012-06")]
    out = _cache_dir(tmp_path)
    QS._feats_cached(out, p, forms)
    monkeypatch.setattr(QS, "compute_feats", lambda *a, **k: (_ for _ in ()).throw(AssertionError("recomputed")))
    assert QS._feats_cached(out, p, forms)[forms[0]].loc[c, "reason"] == "E10"
    assert QS._load_pickle(out / "feats.pkl")["rules"] == QS.feats_rules()


def test_NEG_suspects_stay_in_w_when_the_rule_is_off_and_clean_names_never_flag(monkeypatch):
    p, c = _one_row_panel(1e12)
    f = _f_at(p, "2012-06")
    monkeypatch.setattr(QS, "EXCLUDE_SHARE_SUSPECT", False)
    ft = QS.features(p, f)
    assert ft.loc[c, "in_w"] and ft.loc[c, "share_suspect"]
    monkeypatch.undo()
    clean = QS.features(make_panel(n=12, seed=4), f)
    assert not clean["share_suspect"].any() and not (clean["reason"] == "E10").any()


def test_feat_variant_keeps_or_drops_suspects_and_raises_the_floor():
    p, c = _one_row_panel(1e12)
    f = _f_at(p, "2012-06")
    ft = QS.features(p, f)
    kept = QS.feat_variant(ft, suspects=True)
    assert kept.loc[c, "in_w"] and kept.loc[c, "in_g"] and kept["in_w"].sum() == ft["in_w"].sum() + 1
    assert not ft.loc[c, "in_w"]                                                  # NEG: the original is untouched
    assert QS.feat_variant(kept, suspects=False).loc[c, "reason"] == "E10"
    hi = QS.feat_variant(ft, dvol_floor=float(ft["dvol"].max()) * 2)
    assert hi["in_w"].sum() == 0 and set(hi.loc[ft["in_w"], "reason"]) == {"E7"}
    assert QS.feat_variant(ft, dvol_floor=0.0)["in_w"].sum() == ft["in_w"].sum()    # NEG: a zero floor moves nothing
    assert QS.SENS_DVOL_FLOOR is SF.MIN_DOLLAR_VOL


def test_turnover_suspects_counts_single_rows_and_both_sides():
    p, c = _one_row_panel(1e12)
    p["fund"][p["cik"][1]]["shares"] = [("2012-03-01", "2011-12-31", 2e7)]
    p["vol"][:, 1] = 1e8
    forms = QS.formation_days(p["days"], first="2012-06-01", last="2013-10-31")
    feats = [QS.features(p, f) for f in forms]
    ts = QS.turnover_suspects(p, feats, forms)
    assert ts["w_ciks_n"] == 2 and ts["single_row_ciks_n"] == 2 and ts["w_months"] == 2 * len(forms)
    assert ts["high_cap_months"] == len(forms) and ts["low_cap_months"] == len(forms)
    assert ts["examples"][0][1] == c                                              # largest cap first
    clean = make_panel(n=12, seed=4)
    assert QS.turnover_suspects(clean, [QS.features(clean, f) for f in forms], forms)["ciks_n"] == 0


# ── audit 12-12 defect 2: a name-mismatched chain is never the company's ───────────────────────────
def test_name_mismatch_chain_is_E11_or_gives_way_to_the_company_chain(monkeypatch):
    p = make_panel(n=12, seed=4)
    f = _f_at(p, "2012-06")
    c = p["cik"][0]
    p["name_mismatch"] = np.zeros(12, bool)
    p["name_mismatch"][0] = True
    ft = QS.features(p, f)
    assert ft.loc[c, "reason"] == "E11" and not ft.loc[c, "nonfund_ok"]
    p["cik"][1] = c                                                                # the company's own chain too
    ft = QS.features(p, f)
    assert ft.loc[c, "chain"] == 1 and ft.loc[c, "in_w"]
    monkeypatch.setattr(QS, "EXCLUDE_NAME_MISMATCH", False)                       # NEG: rule off -> the old pick
    p["vol"][:, 0] = 1e7
    assert QS.features(p, f).loc[c, "chain"] == 0


# ── audit 12-12 defect 3: the run gate and the today gate ──────────────────────────────────────────
def _gate_dir(tmp_path, p, *, asf=None, today_as_of="same"):
    (tmp_path / "asfiled.json").write_text(json.dumps(asf if asf is not None else
                                                      {"vx_later_examples": [], "stopped": None, "ciks": 5, "sampled": 5}))
    (tmp_path / "today.json").write_text(json.dumps({"as_of": p["meta"]["as_of"] if today_as_of == "same" else today_as_of,
                                                     "top": []}))


def _gate(tmp_path, p):
    forms = QS._forms_for(p)
    return QS.run_gate(tmp_path, p, [QS.features(p, f) for f in forms], forms)


def test_run_gate_goes_when_everything_holds_with_suspects_excluded(tmp_path):
    p, _ = _one_row_panel(1e12)
    _gate_dir(tmp_path, p)
    assert _gate(tmp_path, p) == []


@pytest.mark.parametrize("asf", [{"ciks": 0, "sampled": 0}, {"ciks": 4, "sampled": 5}, {"ciks": None, "sampled": 5}, {}])
def test_NEG_run_gate_needs_every_sampled_cik_read(tmp_path, asf):
    p = make_panel(n=12, seed=4)
    _gate_dir(tmp_path, p, asf={"vx_later_examples": [], "stopped": None, **asf})
    why = _gate(tmp_path, p)
    assert len(why) == 1 and "as-filed audit read" in why[0]


def test_NEG_run_gate_refuses_a_stale_today_list(tmp_path):
    p = make_panel(n=12, seed=4)
    _gate_dir(tmp_path, p, today_as_of="2013-12-30")
    assert any("today.json is as of 2013-12-30" in x for x in _gate(tmp_path, p))
    (tmp_path / "today.json").write_text(json.dumps({"top": []}))
    assert any("today.json is as of None" in x for x in _gate(tmp_path, p))


def test_NEG_run_gate_reads_the_as_of_row(tmp_path, monkeypatch):
    p = make_panel(n=12, seed=4)
    c = p["cik"][0]
    p["fund"][c]["shares"] = p["fund"][c]["shares"] + [("2013-11-15", "2013-09-30", 1e12)]   # after the last formation
    _gate_dir(tmp_path, p)
    assert _gate(tmp_path, p) == []                                               # excluded on the as_of row
    monkeypatch.setattr(QS, "EXCLUDE_SHARE_SUSPECT", False)
    why = _gate(tmp_path, p)
    assert len(why) == 1 and "1 company-months" in why[0] and f"as_of {p['days'][-1]}" in why[0]


def test_NEG_run_gate_catches_a_mismatched_chain_left_in_w(tmp_path, monkeypatch):
    p = make_panel(n=12, seed=4)
    _gate_dir(tmp_path, p)
    forms = QS._forms_for(p)
    feats = [QS.features(p, f) for f in forms]                                    # built before the flag (a stale cache)
    p["name_mismatch"] = np.zeros(12, bool)
    p["name_mismatch"][0] = True
    assert any("name-mismatched chains used in W" in x for x in QS.run_gate(tmp_path, p, feats, forms))
    assert QS.run_gate(tmp_path, p, [QS.features(p, f) for f in forms], forms) == []


def test_today_gate(monkeypatch):
    p = make_panel(n=12, seed=4)
    assert QS.today_gate(p, p["days"][-1]) == []
    assert "not 2013-12-30" in QS.today_gate(p, "2013-12-30")[0]                  # NEG: not the panel's last session
    p["meta"]["as_of"] = "2026-12-11"
    assert QS.today_gate(p, p["days"][-1])                                         # NEG: meta disagrees
    p["meta"]["as_of"] = p["days"][-1]
    c = p["cik"][0]
    p["fund"][c]["shares"] = [("2013-11-15", "2013-09-30", 1e12)]
    assert QS.today_gate(p, p["days"][-1]) == []
    monkeypatch.setattr(QS, "EXCLUDE_SHARE_SUSPECT", False)
    assert "share-count suspects read in W" in QS.today_gate(p, p["days"][-1])[0]


def test_NEG_today_stage_refuses_before_any_fetch(tmp_path, capsys, monkeypatch):
    import pickle
    p = make_panel(n=12, seed=4)
    p["meta"]["as_of"] = "2026-12-11"
    (tmp_path / "panel.pkl").write_bytes(pickle.dumps(p))
    monkeypatch.setattr(QS, "today_list", lambda *a, **k: pytest.fail("today_list must not run"))
    assert QS.main(["--stage", "today", "--out", str(tmp_path)], now=NIGHT) == 2
    assert "REFUSED: today's prerequisites" in capsys.readouterr().err and not (tmp_path / "today.json").exists()


# ── the printed block (a-f) and the sensitivity lines ──────────────────────────────────────────────
def _audit_panel():
    p = make_panel(n=12, seed=4, start="2011-01-03", end="2016-12-30", newest="2016-10-31")
    c = p["cik"][0]
    p["fund"][c]["shares"] = [("2012-03-01", "2011-12-31", 1e12)]
    p["ticker_at"][1] = [(0, "MNST")]
    p["otc_handoff"][2] = True
    p["end_kind"][2], p["end_kind_alt"][2] = "delisted", "handoff_end"
    p["survivor"][2], p["survivor_alt"][2] = False, True
    p["meta"]["otc_handoff_as_delist"] = True
    p["meta"]["name_mismatches"] = [{"chain": 3, "cik": p["cik"][3], "tickers": "YHOO", "first": "2012-01-03",
                                     "last": "2013-06-28", "ref_names": ["Yahoo! Inc."],
                                     "vx_names": ["FIELDPOINT PETROLEUM CORP"]}]
    p["meta"]["name_unknown_chains_n"] = 0
    p["meta"]["ref_name_counts"] = {"from_px": 12}
    p["name_mismatch"][3] = True
    return p


def test_panel_sanity_prints_every_audit_line():
    p = _audit_panel()
    forms = QS._forms_for(p)
    lines = QS.panel_sanity(p, [QS.features(p, f) for f in forms], forms)
    txt = "\n".join(lines)
    for want in ("OTC handoffs (chain ends at a cut into REF_NONE): 1 chains / 1 companies · OTC_HANDOFF_AS_DELIST=True",
                 "1 companies change survivor status", "name mismatches (reference name agrees with no vX name of the CIK): 1 chains",
                 "  mismatch YHOO", "share-count suspects OLD test", "share-count suspects NEW test",
                 "EXCLUDE_SHARE_SUSPECT=True -> excluded (E10) · left in W 0", "name-mismatch exclusions (E11",
                 "MNST (CIK", "out by E5 at", "eligible W/G by year at SF.MIN_DOLLAR_VOL $20M",
                 "top 20 GP/A in G", "study rules: OTC_HANDOFF_AS_DELIST=True"):
        assert want in txt, want
    assert "STOP" not in txt                                                       # NEG: excluded suspects are no stop
    new = next(x for x in lines if x.startswith("share-count suspects NEW test"))
    feats = [QS.features(p, f) for f in forms]
    n10 = sum(int((ft["reason"] == "E10").sum()) for ft in feats)
    assert n10 > 0 and new.split(": ", 1)[1].startswith(f"{n10} company-months / 1 companies")


def test_NEG_panel_sanity_stops_when_suspects_are_kept(monkeypatch):
    p = _audit_panel()
    monkeypatch.setattr(QS, "EXCLUDE_SHARE_SUSPECT", False)
    forms = QS._forms_for(p)
    lines = QS.sanity_feats(p, [QS.features(p, f) for f in forms], forms)
    assert any("kept in W" in x and "STOP" in x for x in lines)


def test_gpa_top_list_is_sorted_and_caps_nothing():
    p = _audit_panel()
    c = p["cik"][5]
    p["fund"][c]["fy"] = [(a, b, s, 1480.0, src, 1000.0) for a, b, s, g, src, aa in p["fund"][c]["fy"]]   # GP/A 1.48
    forms = QS._forms_for(p)
    feats = [QS.features(p, f) for f in forms]
    line = next(x for x in QS.sanity_feats(p, feats, forms) if x.startswith("top 20 GP/A"))
    assert line.split(": ", 1)[1].startswith("T5 Co 5 1.48")
    assert any(ft.loc[c, "in_g"] and ft.loc[c, "gpa"] == pytest.approx(1.48) for ft in feats)


def test_run_study_reports_each_rule_s_other_side():
    p = _audit_panel()
    forms = QS._forms_for(p)
    fb = QS.compute_feats(p, forms)
    art = QS.run_study(p, feats_by_f=fb, forms=forms, table=QS.zero_table(), baskets_n=4, draws=20, smoke=True)
    sn = art["sensitivity"]
    assert set(sn) == {"otc_other_treatment", "share_suspects_kept", "dvol_floor_min_dollar_vol"}
    assert sn["otc_other_treatment"]["chains_n"] == 1 and sn["share_suspects_kept"]["company_months_n"] > 0
    for k in sn:
        assert set(sn[k]["arms"]) == set(QS.ARMS) | {"ew_w", "ew_g"}
    assert sn["share_suspects_kept"]["rule"] == "EXCLUDE_SHARE_SUSPECT=False"
    kept, main = sn["share_suspects_kept"]["arms"]["ew_w"], art["arms"]["ew_w"]["full"]
    assert kept["cagr_pct"] != main["net"]["cagr_pct"]                              # the suspect is back in ew_w
    floor = sn["dvol_floor_min_dollar_vol"]["arms"]["ew_w"]                          # a higher floor never adds a name
    assert floor["avg_holdings"] < kept["avg_holdings"]
    base = QS.variants_looked_at({**art, "sensitivity": {}})
    assert QS.variants_looked_at(art) == base + 7 * 2 + 7 + 7
    assert "SENSITIVITY" in QS.report(art)


def test_NEG_otc_other_side_moves_only_the_bounds():
    p = _audit_panel()
    forms = QS._forms_for(p)
    feats = [QS.features(p, f) for f in forms]
    world = QS.make_world(p, feats, forms)
    runs = {k: {"run": QS.run_arm(world, k, table=QS.zero_table())} for k in QS.ARMS}
    ew = {u: QS.run_ew(world, u, table=QS.zero_table()) for u in ("w", "g")}
    same = dict(p)
    same["end_kind_alt"], same["survivor_alt"] = list(p["end_kind"]), p["survivor"].copy()
    o = QS._otc_other(same, feats, forms, world, runs, ew, table=QS.zero_table())
    s_main = QS.make_world(p, feats, forms, mask=QS.survivor_ciks(p))
    want = QS.metrics(QS.run_arm(s_main, "qlv", table=QS.zero_table())["net"][0], s_main["spy"], s_main["rf"])["cagr_pct"]
    got = QS.metrics(runs["qlv"]["run"]["net"][0], world["spy"], world["rf"])["cagr_pct"] + o["qlv"]["survivors_only_cagr_pp"]
    assert got == pytest.approx(want)
    alt = QS._otc_other(p, feats, forms, world, runs, ew, table=QS.zero_table())
    assert alt["ew_w"]["survivors_only_cagr_pp"] != o["ew_w"]["survivors_only_cagr_pp"]
    assert QS._otc_other({k: v for k, v in p.items() if k != "end_kind_alt"}, feats, forms, world, runs, ew,
                         table=QS.zero_table()) == {"skipped": "the panel has no end_kind_alt"}
