"""resil_traits_stats (design 3.6, 3.6b, 3.7, 3.9, 3.10): the fit, the
bootstrap, verdicts on planted and empty worlds, the literal. Synthetic
worlds only - no network, no Mongo."""
from __future__ import annotations

import copy
import math

import numpy as np
import pandas as pd
import pytest

from scripts import resil_traits_data as D
from scripts import resil_traits_rows as R
from scripts import resil_traits_stats as S
from scripts import resiliency_study as RS

TIER = D.PRIMARY_TIER
FAM = len(D.PRICE_TRAITS) + len(D.FUND_TRAITS)


# ---------------------------------------------------------------------------
# the fit, the contrast, the bootstrap
# ---------------------------------------------------------------------------
def test_slope_fit_equals_weighted_lstsq():
    rng = np.random.default_rng(1)
    n = 80
    x = rng.normal(0, 1, n)
    w = rng.integers(1, 50, n).astype(float)
    y = 0.2 + 0.7 * x + rng.normal(0, 0.3, n)
    a, b = S.slope_fit(y * w, w, x)
    sw = np.sqrt(w)
    coef, *_ = np.linalg.lstsq(np.column_stack([np.ones(n), x]) * sw[:, None], y * sw, rcond=None)
    assert a == pytest.approx(coef[0]) and b == pytest.approx(coef[1])


def test_planted_beta_leftover_goes_to_the_slope():
    x = np.random.default_rng(2).normal(0, 1, 200)
    a, b = S.slope_fit(0.3 * x, np.ones(200), x)
    assert abs(a) < 1e-9 and b == pytest.approx(0.3)


def test_NEG_too_few_sessions_is_no_fit():
    x = np.arange(D.MIN_SESSIONS - 1, dtype=float)
    assert S.slope_fit(x, np.ones_like(x), x) is None
    idx = np.zeros((5, 3), dtype=int)
    da, db = S.slope_fit(np.ones(40), np.ones(40), np.arange(40.0), idx)
    assert np.isnan(da).all()


def test_contrast_hand_computation_C5():
    a = np.array([1, 1, 0, 0, np.nan, 0], dtype=float)
    y = np.array([1.0, np.nan, 0.3, 0.4, 5.0, 9.9])
    g = np.array([0, 0, 0, 0, 0, -1])
    num, w = S.contrast(np.zeros(6), g, a, y, 1)
    assert RS.pooled(num, w) == pytest.approx(0.65)
    num_h, w_h = RS.cell_contrast(np.zeros(6, int), np.zeros(6, int), a, y, 1)
    assert RS.pooled(num_h, w_h) is None or not np.isfinite(RS.pooled(num_h, w_h))


def test_bootstrap_reproducible_and_inside_windows():
    win = np.array([0] * 10 + [1] * 7 + [2] * 3)
    a = S.mbb_index(win, 300, 5)
    b = S.mbb_index(win, 300, 5)
    assert np.array_equal(a, b) and a.shape == (300, 20)
    assert ((a[:, :10] >= 0) & (a[:, :10] < 10)).all()
    assert ((a[:, 10:17] >= 10) & (a[:, 10:17] < 17)).all()
    assert ((a[:, 17:] >= 17) & (a[:, 17:] < 20)).all()


def test_family_p_and_p_value():
    assert S.family_p(0.001, 25) == pytest.approx(0.025) and S.family_p(0.2, 25) == 1.0
    assert S.p_two_sided(np.ones(2000)) == 1.0 / D.DRAWS
    assert S.p_two_sided(np.r_[np.ones(1000), -np.ones(1000)]) == 1.0


def test_symbol_halves_are_deterministic():
    assert S.sym_half("AAPL") == S.sym_half("AAPL") and {S.sym_half(f"X{i}") for i in range(20)} == {0, 1}


# ---------------------------------------------------------------------------
# worlds
# ---------------------------------------------------------------------------
def _usable_world():
    for seed in range(1, 60):
        w = S.zero_alpha_world(seed)
        rows = S.sim_rows(w)
        if rows is None:
            continue
        legs = [x for x in rows["windows"] if x["kind"] == "selloff"]
        oos = [x for x in legs if x["role"] == "oos"]
        conf = [x for x in legs if x.get("c") is not None and not x["open"]]
        if len(oos) >= 3 and len({x["year"] for x in oos}) >= 2 and len({x["year"] for x in conf}) >= 2:
            return rows
    raise AssertionError("no usable world")


@pytest.fixture(scope="module")
def base_rows():
    return _usable_world()


def _plant(rows, kinds, delta, key="beta_low", only=None, name_mask_col=None):
    rows = copy.deepcopy(rows)
    for w in rows["windows"]:
        if w["kind"] not in kinds or (only and not only(w)):
            continue
        p = rows["panel"][w["id"]]
        sub = rows["names"][w["id"]].loc[p["syms"]]
        a = R.labels(sub, key) == 1
        if name_mask_col:
            a &= ~sub[name_mask_col].astype(bool).to_numpy()
        for k in ("Y_raw", "Y_adj"):
            p[k] = np.asarray(p[k], float).copy()
            p[k][a] += delta
    return rows


def _one(rows, key="beta_low", fam=FAM):
    return S.analyse_tier(rows, TIER, [key], fam)[key]


def test_planted_selloff_effect_is_found(base_rows):
    t = _one(_plant(base_rows, ("selloff",), 0.5))
    assert t["verdict"] == "selloff_specific" and t["direction"] == "a"
    Lbar = base_rows["meta"]["typical_sessions"][TIER]
    lo, hi = t["specific_ci"]
    assert lo <= 0.5 * Lbar <= hi


def test_NEG_same_amount_every_session_is_general_not_specific(base_rows):
    t = _one(_plant(base_rows, ("selloff", "placebo"), 0.5))
    assert t["verdict"] == "general_trait"


def test_NEG_in_sample_only_is_neither(base_rows):
    t = _one(_plant(base_rows, ("selloff",), 0.5, only=lambda w: w["role"] == "is"))
    assert t["verdict"] not in ("selloff_specific", "general_trait")


def test_NEG_vanishes_on_clean_ex_ante_C9(base_rows):
    rows = copy.deepcopy(base_rows)
    for wid, df in rows["names"].items():
        half = np.asarray([S.sym_half(s) == 1 for s in df.index])
        df["clean_ex_ante"] = ~half
        df["clean_ex_post"] = ~half
    t = _one(_plant(rows, ("selloff",), 1.0, name_mask_col="clean_ex_ante"))
    assert t["verdict"] != "selloff_specific"
    rows2 = copy.deepcopy(base_rows)
    for wid, df in rows2["names"].items():
        half = np.asarray([S.sym_half(s) == 1 for s in df.index])
        df["clean_ex_post"] = ~half
    t2 = _one(_plant(rows2, ("selloff",), 1.0, name_mask_col="clean_ex_post"))
    assert t2["verdict"] == "selloff_specific"


def test_NEG_all_quiet_world_measures_zero(base_rows):
    rows = copy.deepcopy(base_rows)
    for p in rows["panel"].values():
        p["Y_raw"] = np.zeros_like(np.asarray(p["Y_raw"], float))
        p["Y_adj"] = np.zeros_like(np.asarray(p["Y_adj"], float))
    t = _one(rows)
    assert t["slope_pp"] == 0 and t["slope_ci"][0] <= 0 <= t["slope_ci"][1]
    assert t["verdict"] == "no_signal"


def test_NEG_fund_slots_never_move_a_price_verdict(base_rows):
    rows = _plant(base_rows, ("selloff",), 0.5)
    a = S.analyse_tier(rows, TIER, ["beta_low"], FAM)["beta_low"]
    b = S.analyse_tier(rows, TIER, ["beta_low"] + list(D.FUND_TRAITS), FAM)["beta_low"]
    assert a["family_p"] == b["family_p"] and a["verdict"] == b["verdict"]


def _vt(**kw):
    t = {"no_fit": False, "n_oos_legs": 3, "n_oos_years": 2, "specific_ci": [0.5, 1.0], "slope_ci": [0.4, 1.0],
         "oos_ci": [0.2, 1.0], "placebo_ci": [-0.2, 0.2], "clean_ci": [0.1, 0.9], "family_p": 0.001,
         "general_family_p": 0.5, "by_year": {2022: 0.5, 2023: 0.4}, "lolo": {"a": 0.3, "b": 0.4, "c": 0.5},
         "placebo_by_year": {2023: 0.1}, "slope_pp": 0.6}
    t.update(kw)
    return t


def test_verdict_rule_C4():
    assert S.verdict_of(_vt())[0] == "selloff_specific"
    assert S.verdict_of(_vt(by_year={2022: 0.5, 2023: -0.1}))[0] != "selloff_specific"
    assert S.verdict_of(_vt(lolo={"a": 0.3, "b": -0.1, "c": 0.5}))[0] != "selloff_specific"
    assert S.verdict_of(_vt(n_oos_years=1))[0] == "too_small"
    assert S.verdict_of(_vt(n_oos_legs=1))[0] == "too_small"
    assert S.verdict_of(_vt(family_p=0.06))[0] != "selloff_specific"
    assert S.verdict_of(_vt(clean_ci=[-0.1, 0.9]))[0] != "selloff_specific"
    assert S.verdict_of(_vt(no_fit=True))[0] == "too_small"


# ---------------------------------------------------------------------------
# after the low
# ---------------------------------------------------------------------------
def _plant_fwd(rows, key, delta, cols=None):
    rows = copy.deepcopy(rows)
    for w in rows["windows"]:
        if w["kind"] != "selloff":
            continue
        fp = rows[key].get(w["id"])
        if fp is None:
            continue
        a = np.asarray(fp["held_tercile"]) == 0
        sl = slice(None) if cols is None else cols(w, fp)
        for k in ("Y_raw", "Y_adj"):
            fp[k] = np.asarray(fp[k], float).copy()
            blk = fp[k][a]
            blk[:, sl] += delta
            fp[k][a] = blk
    return rows


def test_after_low_hardest_hit_lead_is_found(base_rows):
    al = S.after_low(_plant_fwd(base_rows, "fwd", 1.0))
    assert al["verdict"] == "hardest_hit_lead"
    assert al["stop_out_rate"] is None and al["no_stop"] == S.NO_STOP


def test_NEG_effect_between_low_and_confirmation_is_no_signal(base_rows):
    rows = _plant_fwd(base_rows, "fwd_low", 1.0, cols=lambda w, fp: slice(0, max(1, (w["c"] or w["t"]) - w["t"])))
    al = S.after_low(rows)
    assert al["verdict"] in ("no_signal", "too_small")
    assert al[f"h{D.H_PRIMARY}"]["from_low"]["slope_pp"] < 0


def test_only_the_primary_word_C2(base_rows):
    for lab in S.LABELINGS[1:]:
        assert S.after_low(base_rows, labeling=lab, word=False)["verdict"] is None
    al = S.after_low(base_rows)
    assert al["verdict_line"] == "from_confirmed, slope, h21"
    assert set(k for k in al if k.startswith("h")) == {f"h{h}" for h in D.H_FWD}


# ---------------------------------------------------------------------------
# empty worlds (3.6b)
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def sim():
    return S.sim_null(seeds=range(1, 31))


def test_sim_null_reads_estimated_beta_only():
    w = S.zero_alpha_world(3)
    del w["beta"]
    rows = S.sim_rows(w) or S.sim_rows(S.zero_alpha_world(1))
    assert rows is None or rows["windows"]


def test_sim_null_rule_counts(sim):
    assert sim["worlds"] >= 10 and sim["beta_abs_gap"] > 0
    assert sim["in_window_fired"] == {"beta_low": 0, "sigma_low": 0, "ret12m_high": 0}
    for k in ("beta_low", "sigma_low"):
        assert sim["in_window_specific_excl0"][k] * 2 <= sim["in_window_rev1_excl0"][k]
    assert sim["after_low_fired"] <= math.ceil(2 * S.ALPHA * sim["worlds"])
    assert sim["after_low_raw_rule_fired"] * 3 >= sim["worlds"]


def test_NEG_revision_1_statistic_fails_in_empty_worlds(sim):
    assert max(sim["in_window_rev1_excl0"]["beta_low"], sim["in_window_rev1_excl0"]["sigma_low"]) >= 5


# ---------------------------------------------------------------------------
# joint, names today, the literal, words
# ---------------------------------------------------------------------------
def test_NEG_joint_keeps_rows_with_unknowns():
    df = pd.DataFrame({"beta": [1, 2, np.nan, 4], "sigma": [1, 2, 3, 4], "mcap": [np.nan, 1, 2, np.nan],
                       "stage": [2, 1, None, 2], "tt_pass_all": [True, None, False, True],
                       "sector": ["A", None, "B", "A"]}, index=list("wxyz"))
    M, names = S.joint_design(df)
    assert M.shape[0] == 4 and "sector_unknown" in names and "mcap_unknown" in names


def test_today_head_and_selection():
    legs = [{"open": True, "peak": "2026-10-06", "trough": "2026-11-20", "spy_dd_pct": -11.46}]
    h = S.today_head("2026-12-07", legs, {})
    assert h["read_on"] == "2026-12-07" and h["open_leg"]["confirmed"] is False
    assert "is not the start of a sell-off" in h["sentence"] and not S.banned_words(h["sentence"])
    df = pd.DataFrame({"beta": [0.1, 0.5, 1.0, 1.5, 2.0, 2.5], "sigma": [1, 2, 3, 4, 5, 6]},
                      index=list("ABCDEF"))
    assert S.select_names(df, {"beta_low": "a"}) == ["A", "B"]
    assert S.select_names(df, {"beta_low": "a", "sigma_low": "b"}) == []
    assert S.today_lists({"x": {"verdict": "no_signal"}}) == {"selloff_specific": {}, "general_trait": {}}


def _art():
    t = {k: i for i, k in enumerate(S.TRAIT_KEYS)}
    return {"as_of": "2026-12-04", "run_date": "2026-12-07", "prereg_commit": "abc", "cohort": "point_in_time_listed",
            "tiers": {TIER: {"traits": {"beta_low": dict(t)}, "ranking": ["beta_low"], "legs": [],
                             "windows_by_year": {}, "n_legs": 5, "n_tiles": 4}},
            "after_low": {"verdict": "no_signal", "verdict_line": "from_confirmed, slope, h21",
                          **{f"h{h}": {"from_confirmed": {"slope_pp": h}} for h in D.H_FWD}},
            "sim_null": {"worlds": 3}, "today": {"read_on": "2026-12-04", "open_leg": None, "sentence": "s"}}


def test_literal_round_trips_the_artifact():
    art = _art()
    lit = S.measured_literal(art)
    for k in S.TRAIT_KEYS:
        assert lit["traits"]["beta_low"][k] == art["tiers"][TIER]["traits"]["beta_low"][k]
    assert lit["after_low"]["stop_out_rate"] is None
    assert lit["after_low"]["h21"]["from_confirmed"]["slope_pp"] == 21
    assert lit["after_low_book_mult"] == {}
    assert lit["n_legs"] == 5 and lit["tier_pct"] == 10.0 and lit["fund"] == {"status": "not_run"}


def test_NEG_words_in_the_report():
    art = _art()
    art["tiers"][TIER]["traits"]["beta_low"].update({"raw_pp": 1.0, "raw_ci": [0.1, 2.0], "cohort": "x"})
    for k in ("adj", "matched", "slope", "placebo", "specific"):
        art["tiers"][TIER]["traits"]["beta_low"][f"{k}_pp"] = 0.5
        art["tiers"][TIER]["traits"]["beta_low"][f"{k}_ci"] = [0.1, 0.9]
    txt = S.report_tables(art)
    assert S.banned_words(txt) == [] and S.NO_STOP in txt
    assert S.banned_words("you should buy") == ["buy", "should"]
    assert S.banned_words("sell it") == ["sell"] and S.banned_words("a sell-off") == []
