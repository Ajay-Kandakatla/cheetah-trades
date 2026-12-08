"""resil_traits_rows (design 3.3-3.5, 3.7 panels): features equal the
engines, no leak, the cohort, outcomes, flags, forward panels. Synthetic
stores only - no network, no Mongo."""
from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from scripts import high_beta_study as HBS
from scripts import resil_traits_data as D
from scripts import resil_traits_rows as R

BACKEND = Path(__file__).resolve().parents[1]
N_DAYS = 420
J, T = 330, 360


def make_store(names, seed=7, n_days=N_DAYS, price=30.0):
    days = [d.date().isoformat() for d in pd.bdate_range("2021-01-04", periods=n_days)]
    rng = np.random.default_rng(seed)
    m = rng.normal(0.0003, 0.01, n_days)
    st = D.empty_store(["SPY"] + list(names), days)
    st.c[0] = 400 * np.exp(np.cumsum(m))
    for i, _ in enumerate(names):
        b = 0.4 + 1.6 * (i % 7) / 6
        lr = b * m + rng.normal(0, 0.012 + 0.004 * (i % 5), n_days)
        st.c[i + 1] = price * np.exp(np.cumsum(lr))
    st.o[:], st.h[:], st.l[:] = st.c, st.c * 1.01, st.c * 0.99
    st.v[:] = 1e6
    return st


def types_map(st, extra=None, date=None):
    t = {k: "CS" for k in st.tickers if k != "SPY"}
    t["SPY"] = "ETF"
    t.update(extra or {})
    return {"date": date or st.days[0], "types": t, "figi": {}}


def leg(j=J, t=T, c=None, start=None, kind="selloff", tier="correction", year=None, role="oos", st=None,
        open_=False):
    days = st.days
    return {"id": f"{'S' if kind == 'selloff' else 'P'}:{tier}:{days[j]}", "kind": kind, "tier": tier,
            "start": days[j], "end": days[t], "j": j, "t": t, "sessions": t - j,
            "spy_ret_pct": None, "spy_dd_pct": -10.0 if kind == "selloff" else None, "open": open_,
            "confirmed_on": days[c] if c is not None else None, "c": c if kind == "selloff" else t,
            "year": year or int(days[j][:4]), "role": role if kind == "selloff" else None,
            "first_after_low": None, "map_date": days[0]}


def build(st, windows, maps=None, **kw):
    kw.setdefault("mcap_fn", lambda syms, closes: {s: 1e9 * (1 + i) for i, s in enumerate(syms)})
    return R.build(st, windows=windows, maps=maps or [types_map(st)], log=lambda *a: None, **kw)


NAMES = [f"N{i:02d}" for i in range(24)]


@pytest.fixture(scope="module")
def world():
    st = make_store(NAMES)
    w = leg(st=st, c=T + 5)
    tile = leg(j=J - 40, t=J - 10, kind="placebo", st=st)
    rows = build(st, [w, tile])
    return st, w, tile, rows


# ---------------------------------------------------------------------------
# features == the engines
# ---------------------------------------------------------------------------
def test_features_equal_the_engines(world):
    from catalysts import promo_curate as PCU
    from chart_maps import resiliency_tab as RES
    from sepa import beta as BETA, rs_rank, stage, trend_template, volume
    st, w, _, rows = world
    df = rows["names"][w["id"]]
    for sym in ("N03", "N10"):
        r = st.rows_for[sym][0][2]
        F = R.frame_before(st, r, J)
        spyF = R.frame_before(st, 0, J)
        assert len(F) == J and F.index[-1] == pd.Timestamp(st.days[J - 1])
        assert round(df.loc[sym, "beta"], 2) == BETA.beta_from_frame(F, BETA._log_returns(spyF))
        closes = {d: float(c) for d, c in zip(st.days[:J], st.c[r, :J])}
        assert round(df.loc[sym, "sigma"], 2) == RES.sigma_pct(closes, st.days[:J])
        assert df.loc[sym, "ret_3m"] == rs_rank._return(F, 63)
        assert df.loc[sym, "ret_12m"] == rs_rank._return(F, 252)
        assert df.loc[sym, "rs_score"] == rs_rank.rs_score(F)
        vol = volume.analyze(F)
        assert df.loc[sym, "accumulation_strength"] == vol["accumulation_strength"]
        assert df.loc[sym, "stage"] == stage.classify(F, vol=vol)["stage"]
        tr = trend_template.evaluate(sym, F)
        assert df.loc[sym, "pct_below_high"] == pytest.approx(tr.pct_below_high)
        assert df.loc[sym, "dvol"] == PCU._close_and_dvol(F)[1]
        assert round(R.pct_below_high_at(st.c[r].astype(float), J - 1), 2) == pytest.approx(tr.pct_below_high)


def test_rs_rank_asof_equals_rs_ranks(monkeypatch):
    from sepa import rs_rank
    st = make_store(NAMES[:12])
    frames = {s: R.frame_before(st, st.rows_for[s][0][2], J) for s in NAMES[:12]}
    monkeypatch.setattr(rs_rank, "load_prices", lambda s: frames[s])
    want = rs_rank.rs_ranks(list(frames), workers=1)
    got = R.rs_rank_asof({s: rs_rank.rs_score(f) for s, f in frames.items()})
    assert got == want


def test_apply_rs_gate_equals_the_scanner():
    from types import SimpleNamespace
    src = (BACKEND / "sepa" / "scanner.py").read_text()
    assert 'tr.checks["rs_rank_at_least_70"] = bool(rs and rs >= 70)' in src
    for rs in (None, 69, 70, 99):
        a = SimpleNamespace(checks={"x": True, "rs_rank_at_least_70": True}, pass_all=True, passed=2)
        R.apply_rs_gate(a, rs)
        assert a.checks["rs_rank_at_least_70"] == bool(rs and rs >= 70)
        assert a.pass_all == all(a.checks.values()) and a.passed == sum(a.checks.values())


def test_return_legs_are_rs_score_legs():
    src = (BACKEND / "sepa" / "rs_rank.py").read_text()
    legs = {int(x) for x in re.findall(r"_return\(df, (\d+)\)", src)}
    assert {D.RET_3M, D.RET_6M, D.RET_12M} <= legs


def test_NEG_no_leak_bars_at_or_after_j(world):
    st, w, _, rows = world
    st2 = make_store(NAMES)
    st2.c[1:, J:] *= 1.7
    st2.v[1:, J:] *= 3
    rows2 = build(st2, [w])
    cols = ["beta", "sigma", "ret_3m", "ret_12m", "rs_score", "stage", "dvol", "pct_below_high"]
    a, b = rows["names"][w["id"]][cols], rows2["names"][w["id"]][cols]
    pd.testing.assert_frame_equal(a, b)
    st3 = make_store(NAMES)
    st3.c[1:, J - 1] *= 1.3
    rows3 = build(st3, [w])
    assert not np.allclose(rows3["names"][w["id"]]["ret_3m"], a["ret_3m"])


def test_NEG_feature_offset_zero_leaks(monkeypatch):
    st = make_store(NAMES[:3])
    monkeypatch.setattr(D, "FEATURE_END_OFFSET", 0)
    r = st.rows_for["N00"][0][2]
    with pytest.raises(HBS.LeakError):
        R.features_one(st, r, J, "N00", R.frame_before(st, r, J), st.c[0].astype(float))


# ---------------------------------------------------------------------------
# the cohort
# ---------------------------------------------------------------------------
def test_NEG_floors_read_before_the_start_and_history():
    st = make_store(["CHEAP", "FALLS", "HOLE", "OK"])
    r = {s: st.rows_for[s][0][2] for s in st.tickers}
    st.c[r["CHEAP"]] = 1.90
    st.c[r["FALLS"], :J] = 3.0
    st.c[r["FALLS"], J:] = 1.0
    st.v[r["FALLS"]] = 1e7
    st.c[r["HOLE"], J - 100] = np.nan
    st.o[:], st.h[:], st.l[:] = st.c, st.c, st.c
    rows = build(st, [leg(st=st)])
    wid = leg(st=st)["id"]
    names = set(rows["names"][wid].index)
    assert "CHEAP" not in names and "HOLE" not in names
    assert "FALLS" in names and "OK" in names
    dr = rows["drops"][wid]
    assert dr["floor_price"] == 1 and dr["short_history"] == 1


def test_NEG_unknown_type_and_etf_are_never_members():
    st = make_store(["A", "B", "C"])
    m = types_map(st, {"B": "ETF"})
    del m["types"]["C"]
    rows = build(st, [leg(st=st)], maps=[m])
    assert set(rows["names"][leg(st=st)["id"]].index) == {"A"}
    rows = build(st, [leg(st=st)], etf_massive={"A"})
    assert "A" not in rows["names"][leg(st=st)["id"]].index


def test_NEG_two_tickers_one_row_is_one_member():
    st = make_store(["A", "B"])
    st.rows_for["ALIAS"] = [(0, N_DAYS - 1, st.rows_for["A"][0][2])]
    m = types_map(st, {"ALIAS": "CS"})
    cand, drops = R.cohort_candidates(st, m, 5)
    assert sorted(cand.values()) == ["A", "B"] and drops["same_company"] == 1


def test_fb_meta_one_member_across_the_switch():
    st = make_store(["FB", "META"])
    rf, rm = st.rows_for["FB"][0][2], st.rows_for["META"][0][2]
    e = J + 10
    st.c[rm, e + 1:] = st.c[rf, e + 1:]
    st.c[rf, e + 1:] = np.nan
    st.c[rm, :e + 1] = np.nan
    st.c[rm, :5] = 15.0
    for arr in (st.o, st.h, st.l):
        arr[:] = st.c
    maps = [{"date": st.days[J], "types": {"FB": "CS", "META": "ETF", "SPY": "ETF"}, "figi": {"FB": "X", "META": "E"}},
            {"date": st.days[N_DAYS - 1], "types": {"META": "CS", "SPY": "ETF"}, "figi": {"META": "X"}}]
    st, rep = D.stitch_renames(st, maps)
    assert rep["n_links"] == 1
    w1 = leg(st=st)
    w1["map_date"] = st.days[J]
    rows = build(st, [w1], maps=maps)
    df = rows["names"][w1["id"]]
    assert list(df.index) == ["FB"] and bool(df.loc["FB", "in_panel"]) and not bool(df.loc["FB", "ended_in_window"])
    assert np.isfinite(rows["panel"][w1["id"]]["Y_raw"]).all()
    w2 = leg(j=e + 300 - 300 + 30, t=e + 50, st=st)
    w2["map_date"] = st.days[N_DAYS - 1]
    rows2 = build(st, [w2], maps=maps)
    assert list(rows2["names"][w2["id"]].index) == ["META"]


# ---------------------------------------------------------------------------
# outcomes and flags
# ---------------------------------------------------------------------------
def _window_store(paths: dict, pre_seed=3):
    """Names with random history before J and the given closes on J..T."""
    st = make_store(list(paths), seed=pre_seed)
    for s, p in paths.items():
        r = st.rows_for[s][0][2]
        p = np.asarray(p, dtype=float)
        st.c[r, J:J + len(p)] = st.c[r, J - 1] * p
        st.c[r, J + len(p):] = np.nan if len(p) < T - J + 1 else st.c[r, J + len(p):]
    st.o[:], st.h[:], st.l[:] = st.c, st.c, st.c
    return st


def _steady(total, L=T - J):
    return np.exp(np.linspace(0, math.log(1 + total), L + 1))


def test_outcomes_formulas_and_flags():
    L = T - J
    paths = {f"S{i}": _steady(x) for i, x in enumerate((-0.2, -0.15, -0.1, -0.05, 0.0, 0.05, 0.1, 0.15))}
    jump = np.ones(L + 1)
    jump[4:] = 1.4
    paths["JUMP"] = jump
    st = _window_store(paths)
    w = leg(st=st)
    rows = build(st, [w])
    df = rows["names"][w["id"]]
    r = st.rows_for["S0"][0][2]
    c = st.c[r, J:T + 1].astype(float)
    assert df.loc["S0", "held_pct"] == pytest.approx((c[-1] / c[0] - 1) * 100)
    assert df.loc["S0", "maxdd_pct"] == pytest.approx((c.min() / c[0] - 1) * 100)
    p = rows["panel"][w["id"]]
    i = p["syms"].index("S0")
    assert np.nansum(p["Y_adj"][i].astype(float)) == pytest.approx(df.loc["S0", "held_adj_pp"], abs=1e-3)
    assert bool(df.loc["JUMP", "jump_made_it"]) and bool(df.loc["JUMP", "pinned_in_window"])
    assert not bool(df.loc["S7", "jump_made_it"])
    assert df.loc["S0", "dd_mult"] == pytest.approx(df.loc["S0", "maxdd_pct"] / -10.0)


def test_lqda_like_precrash_reversal():
    L = T - J
    paths = {f"S{i}": _steady(x) for i, x in enumerate((-0.1, 0.0, 0.1))}
    st = _window_store(paths)
    r = st.rows_for["S1"][0][2]
    base = float(st.c[r, J - 6])
    st.c[r, J - 5] = base
    st.c[r, J - 4:J] = base * 0.43
    st.c[r, J:T + 1] = base * 0.43 * _steady(0.3, L)
    st.o[:], st.h[:], st.l[:] = st.c, st.c, st.c
    rows = build(st, [leg(st=st)])
    df = rows["names"][leg(st=st)["id"]]
    assert bool(df.loc["S1", "pre_window_crash"]) and bool(df.loc["S1", "reversal_of_precrash"])
    assert not bool(df.loc["S1", "clean_ex_ante"])
    assert not bool(df.loc["S0", "pre_window_crash"])


def test_NEG_quiet_name_above_spy_sigma_is_not_pinned(world):
    st, w, _, rows = world
    df = rows["names"][w["id"]]
    spy_sig = R.sigma_at(st.c[0].astype(float), J - 1)
    above = df[df["sigma"] > spy_sig]
    assert len(above) and not above["pinned_at_start"].astype(bool).any()


def test_pinned_at_start_when_quieter_than_spy():
    st = make_store(["PIN", "A", "B"])
    r = st.rows_for["PIN"][0][2]
    st.c[r] = 25.0 * (1 + 0.0001 * np.sin(np.arange(N_DAYS)))
    st.o[:], st.h[:], st.l[:] = st.c, st.c, st.c
    rows = build(st, [leg(st=st)])
    df = rows["names"][leg(st=st)["id"]]
    assert bool(df.loc["PIN", "pinned_at_start"]) and not bool(df.loc["PIN", "clean_ex_ante"])


def test_ended_name_stays_to_its_last_print():
    L = T - J
    p = _steady(0.0)
    p_end = p[:13]
    st = _window_store({"END": p_end, "A": p, "B": _steady(0.1)})
    w = leg(st=st)
    rows = build(st, [w])
    df = rows["names"][w["id"]]
    assert bool(df.loc["END", "in_panel"]) and bool(df.loc["END", "ended_in_window"])
    assert df.loc["END", "last_k"] == 12
    i = rows["panel"][w["id"]]["syms"].index("END")
    y = rows["panel"][w["id"]]["Y_raw"][i]
    assert np.isfinite(y[:12]).all() and np.isnan(y[12:]).all() and len(y) == L
    assert math.isnan(df.loc["END", "held_pct"]) and np.isfinite(df.loc["END", "held_pct_last"])


def test_pinned_at_last_print_cash_deal_and_NEG_bankrupt_slide():
    spy = 400 * np.exp(np.cumsum(np.random.default_rng(2).normal(0, 0.01, 200)))
    deal = np.full(200, 10.0)
    deal[150:] = 14.0
    assert R.pinned_at_last_print(deal, spy, 190) is True
    slide = 10 * np.exp(np.cumsum(np.random.default_rng(3).normal(-0.02, 0.06, 200)))
    assert R.pinned_at_last_print(slide, spy, 190) is False


def test_NEG_hole_before_last_print_is_dropped_and_counted():
    st = _window_store({"H": _steady(0.0), "A": _steady(0.1), "B": _steady(-0.1)})
    r = st.rows_for["H"][0][2]
    st.c[r, J + 5] = np.nan
    rows = build(st, [leg(st=st)])
    df = rows["names"][leg(st=st)["id"]]
    assert bool(df.loc["H", "hole_in_window"]) and not bool(df.loc["H", "in_panel"])
    assert "H" not in rows["panel"][leg(st=st)["id"]]["syms"]


def test_NEG_dd_mult_is_none_on_a_tile(world):
    st, _, tile, rows = world
    df = rows["names"][tile["id"]]
    assert df["dd_mult"].isna().all() and df["within_2x"].isna().all()


def test_clean_sets_C9():
    base = pd.DataFrame({"pinned_at_start": [False], "pre_window_crash": [False], "jump_made_it": [False],
                         "crash_made_it": [False], "pinned_in_window": [None]})
    c0 = R.clean_sets(base)
    assert bool(c0["clean_ex_ante"].iloc[0]) and bool(c0["clean_ex_post"].iloc[0])
    for col in ("jump_made_it", "crash_made_it", "pinned_in_window"):
        b = base.copy()
        b[col] = [True]
        c = R.clean_sets(b)
        assert bool(c["clean_ex_ante"].iloc[0]) and not bool(c["clean_ex_post"].iloc[0])
    b = base.copy()
    b["pinned_at_start"] = [True]
    assert not bool(R.clean_sets(b)["clean_ex_ante"].iloc[0])


# ---------------------------------------------------------------------------
# labels, bins, cells
# ---------------------------------------------------------------------------
def test_bins_known_C5():
    got = R.bins_known([5, np.nan, 1, np.nan, 3, np.nan, 2, 4, np.nan], 3)
    assert list(got) == [2, -1, 0, -1, 1, -1, 0, 1, -1]


def test_trait_cohorts_C6():
    assert R.trait_spec("cap_large")["cohort"] == "survivors_only"
    assert R.trait_spec("sector:Energy")["cohort"] == "survivors_only"
    for k in D.FUND_TRAITS:
        assert R.trait_spec(k)["cohort"] == "survivors_only"
    for k in D.PRICE_TRAITS:
        if k != "cap_large":
            assert R.trait_spec(k)["cohort"] == "point_in_time_listed"
    assert len(R.family_keys(["A", "B"])) == len(D.PRICE_TRAITS) + 2 + len(D.FUND_TRAITS)


def test_NEG_unknown_mcap_is_on_neither_side_and_bad_beta_has_no_cell():
    df = pd.DataFrame({"mcap": [9e12, np.nan, 1e6, 2e6, 3e6, 4e6], "beta": [1, 1, 1, 1, np.nan, 1.2],
                       "sigma": [1, 2, 3, 4, 5, 6]}, index=list("ABCDEF"))
    a = R.labels(df, "cap_large")
    assert np.isnan(a[1]) and a[0] == 1.0
    assert R.n_unknown(df, "cap_large") == 1
    g = R.cells(df, "dvol_high")
    assert g[4] == -1 and (g[[0, 1, 2, 3, 5]] >= 0).all()


def test_sector_label_needs_enough_members():
    df = pd.DataFrame({"sector": ["Energy"] * 2 + ["Tech"] * 40 + [None]}, index=[f"X{i}" for i in range(43)])
    assert np.isnan(R.labels(df, "sector:Energy")).all()
    a = R.labels(df, "sector:Tech")
    assert np.nansum(a == 1) == 40 and np.nansum(a == 0) == 2 and np.isnan(a[-1])


# ---------------------------------------------------------------------------
# forward panels
# ---------------------------------------------------------------------------
def test_fwd_anchors_and_shapes(world):
    st, w, tile, rows = world
    f = rows["fwd"][w["id"]]
    assert f["c"] == w["c"] and rows["fwd"][tile["id"]]["c"] == tile["t"]
    assert len(f["x"]) == len(f["in_later_leg"]) == f["Y_raw"].shape[1] == f["n_fwd"]
    assert rows["fwd_low"][w["id"]]["c"] == w["t"]


def test_NEG_open_leg_has_no_fwd_and_after_c_does_not_move_labels():
    st = make_store(NAMES)
    w = leg(st=st, c=None, open_=True)
    rows = build(st, [w])
    assert w["id"] not in rows["fwd"]
    w2 = leg(st=st, c=T + 5)
    r1 = build(st, [w2])["fwd"][w2["id"]]
    st2 = make_store(NAMES)
    st2.c[1:, T + 6:] *= 0.5
    r2 = build(st2, [w2])["fwd"][w2["id"]]
    for k in ("beta_c", "sigma_c", "held_tercile", "held_adj_tercile"):
        assert np.array_equal(np.asarray(r1[k]), np.asarray(r2[k]), equal_nan=True)


def test_stride_sample_is_not_the_first_n():
    rows = list(range(100))
    s = R.stride_rows(rows, 10, must={99})
    assert s[:3] == [0, 10, 20] and 99 in s and s != rows[:10]
