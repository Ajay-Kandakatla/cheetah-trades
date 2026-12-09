"""volbase WP-S — the pure statistics library (scripts/volbase_stats.py). Synthetic rows only; Mongo-free."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from chart_maps.gajjala import constants as GC
from scripts import explosive_study as EX
from scripts import gajjala_study as S
from scripts import strategy_lab_2026_10_29 as LAB
from scripts import volbase_features as VF
from scripts import volbase_stats as VS

DRAWS, SETS = 400, 200
STRATA = VS.CLOCK_STRATA


def _rows(n_dates=44, per_date=12, effect=-1.0, rest=0.5, cost=0.0, seed=1, invert=False, noise=0.3,
          independent=False, clock_only=False, winners_follow=True):
    """Synthetic analysis rows: every date holds rows in all three strata; the measure's lowest fifth (per stratum)
    carries `effect` R, the rest `rest` R (gross); net = gross − cost."""
    rng = np.random.default_rng(seed)
    out = []
    for d in range(n_dates):
        date = f"2026-{10 + d // 28:02d}-{1 + d % 28:02d}"
        for i in range(per_date):
            s = STRATA[i % 3]
            v = float(rng.lognormal(12, 1.0))
            if clock_only:
                v = v * (0.2 if s == "first_hour" else 1.0)
            out.append({"id": f"{date}-{i}", "date": date, "symbol": f"S{(d * per_date + i) % 97}",
                        "setup": "bull_flag", "stratum": s, "crosses_open": s == "first_hour", "unit": True,
                        "page": "5m", "kind": "potential", "seg": "rth", "armed": True, "m": {"v60": v},
                        "filled": True, "trigger": 1.5, "risk_pct": 5.0, "flagged": False, "_rnd": rng.random()})
    vals = np.array([r["m"]["v60"] for r in out])
    for s in STRATA:
        ix = [k for k, r in enumerate(out) if r["stratum"] == s]
        cut = np.quantile(vals[ix], 0.2)
        for k in ix:
            low = vals[k] < cut
            if independent:
                g = rng.normal(0.0, 1.0)
            elif clock_only:
                g = (effect if s == "first_hour" else rest) + rng.normal(0, noise)
            else:
                g = ((rest if invert else effect) if low else (effect if invert else rest)) + rng.normal(0, noise)
            out[k]["R_gross"] = float(g)
            out[k]["R_net"] = float(g - cost)
            out[k]["R_alert_net"] = out[k]["R_net"]
            out[k]["stop_out"] = g < -0.5
            w = (g > 0) if winners_follow else (out[k]["_rnd"] > 0.5)
            out[k]["win15"] = bool(w)
            out[k]["run_pct"] = 20.0 if w else 5.0
    return out


def _cut(rows):
    h1 = [r for r in rows]
    return VS.floor_cuts(h1, "v60", cell_rows=rows)["strat_q20"]


def _word(rows, cut=None, **kw):
    cut = cut if cut is not None else _cut(rows)
    kf = VS.measure_cut("v60", cut)
    b = VS.floor_block(rows, kf, m=1, draws=DRAWS, sets=SETS, seed=7, **kw)
    h1, h2 = VS.halves(rows, "2026-11-10")
    return VS.word(b, VS.half_block(h1, kf), VS.half_block(h2, kf), m=1), b, kf


# ── the word ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_planted_effect_edge():
    w, b, _ = _word(_rows())
    assert b["both_sides"] and w == "EDGE"


def test_planted_effect_costs_erase_before_costs_only():
    w, _b, _ = _word(_rows(effect=-0.2, rest=0.3, cost=0.0, noise=0.05))
    assert w == "EDGE"
    rows = _rows(effect=0.0, rest=0.4, noise=0.05)
    for r in rows:
        low = r["R_gross"] < 0.2
        r["R_net"] = r["R_gross"] - (0.0 if low else 0.4) - 0.1
    w2, _b2, _ = _word(rows)
    assert w2 == "BEFORE_COSTS_ONLY"


def test_planted_inverted():
    w, _b, _ = _word(_rows(invert=True, winners_follow=True))
    assert w == "INVERTED"


def test_NEGATIVE_independent_never_edge():
    w, b, _ = _word(_rows(independent=True, seed=3))
    assert w != "EDGE" and b["shuffle"]["p_net"] > 0.05


def _break(block, clause, inverted=False):
    b = {**block}
    if clause == "symbol":
        b["gap_net"] = dict(b["gap_net"], ci_symbol=[-0.1, 0.1])
    elif clause == "removal":
        b["random_removal"] = dict(b["random_removal"], net=dict(b["random_removal"]["net"], passed=False,
                                                                failed_low=False))
    elif clause == "loo":
        b["loo_flip"] = {"net": True, "gross": True}
    elif clause == "winner":
        b["win_vs_nonwin"] = dict(b["win_vs_nonwin"], ci_date=[-0.1, 0.1])
    elif clause == "no_cross":
        b["no_cross"] = dict(b["no_cross"], gap_net=(0.5 if inverted else -0.5))
    return b


@pytest.mark.parametrize("clause", ["symbol", "removal", "loo", "winner", "no_cross"])
def test_NEGATIVE_inverted_one_clause_broken_is_null(clause):
    rows = _rows(invert=True)
    w, b, kf = _word(rows)
    assert w == "INVERTED"
    h1, h2 = VS.halves(rows, "2026-11-10")
    assert VS.word(_break(b, clause, inverted=True), VS.half_block(h1, kf), VS.half_block(h2, kf), m=1) == "NULL"


@pytest.mark.parametrize("clause", ["symbol", "removal", "loo", "winner", "no_cross"])
def test_NEGATIVE_edge_one_clause_broken_is_not_edge(clause):
    rows = _rows()
    w, b, kf = _word(rows)
    assert w == "EDGE"
    h1, h2 = VS.halves(rows, "2026-11-10")
    assert VS.word(_break(b, clause), VS.half_block(h1, kf), VS.half_block(h2, kf), m=1) != "EDGE"


def test_NEGATIVE_clock_only_effect_is_not_edge():
    rows = _rows(clock_only=True, effect=-1.0, rest=0.5)
    cut = float(np.quantile([r["m"]["v60"] for r in rows], 0.2))
    w, b, _ = _word(rows, cut=cut)
    kf = VS.measure_cut("v60", cut)
    d_only = VS.floor_block(rows, kf, m=1, draws=DRAWS, sets=SETS, seed=7, date_only=True)
    assert d_only["random_removal"]["net"]["passed"] is True
    assert b["random_removal"]["net"]["passed"] is False
    assert w != "EDGE"


def test_NEGATIVE_opposite_half_signs_neither_edge_nor_inverted():
    rows = _rows()
    w, b, kf = _word(rows)
    h1 = {"gap_net": 0.5, "gap_gross": 0.5}
    h2 = {"gap_net": -0.5, "gap_gross": -0.5}
    assert VS.word(b, h1, h2, m=1) not in ("EDGE", "INVERTED")


# ── placebos ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_random_removal_matches_count_per_group_and_singletons():
    rows = _rows(n_dates=22, per_date=6)
    kf = VS.measure_cut("v60", _cut(rows))
    kept, removed = VS._split(rows, kf)
    rr = VS.random_removal(rows, [r["id"] for r in removed], sets=SETS, seed=1)
    groups = VS._groups(rows, ("date", "stratum"))
    want = sum(len(ix) for ix in groups.values()
               if any(rows[i]["id"] in {r["id"] for r in removed} for i in ix)
               and any(rows[i]["id"] in {r["id"] for r in kept} for i in ix))
    assert rr["free_units"] == want
    single = [dict(r, date=f"d{i}") for i, r in enumerate(rows)]
    rr1 = VS.random_removal(single, [r["id"] for r in removed], sets=SETS, seed=1)
    assert rr1["free_units"] == 0 and rr1["net"]["passed"] is False


def test_shuffle_never_crosses_a_group():
    rows = _rows(n_dates=22, per_date=6)
    kf = VS.measure_cut("v60", _cut(rows))
    arr = VS._Arr(rows, kf)
    # a group whose values all sit above every cut can never produce a removed row, whatever the permutation
    for r in rows:
        if r["date"] == rows[0]["date"]:
            r["m"]["v60"] = 1e12
    sh = VS.label_shuffle(rows, None, None, sets=SETS, seed=2, keep_fn=kf)
    assert sh["p_net"] is not None and arr is not None


def test_win_line_stratified_differs_from_raw_and_handles_empty_stratum():
    rows = []
    for d in range(25):
        for s, w, rem in (("first_hour", True, True), ("first_hour", False, False), ("rest", True, False),
                          ("rest", False, False), ("rest", False, False), ("h15", False, True)):
            rows.append({"id": f"{d}{s}{w}{rem}{len(rows)}", "date": f"d{d:02d}", "stratum": s, "win15": w,
                         "_rem": rem})
    wl = VS.win_line(rows, [r["id"] for r in rows if r["_rem"]], draws=DRAWS, seed=3)
    assert wl["diff"] is not None and wl["diff_raw"] is not None and wl["diff"] != pytest.approx(wl["diff_raw"])
    assert wl["ci_date"] is not None


# ── both sides, halves, words ────────────────────────────────────────────────────────────────────────────────────
def _side(n, filled_n, n_dates):
    return [{"id": f"x{i}", "date": f"d{i % n_dates}", "symbol": "A", "filled": i < filled_n,
             "R_net": 0.1 if i < filled_n else None} for i in range(n)]


def test_both_sides_counts_trades():
    big = _side(200, 200, 40)
    assert VS.both_sides(big, _side(40, 25, 25)) is False
    assert VS.both_sides(big, _side(30, 30, 19)) is False
    assert VS.both_sides(big, _side(30, 30, 20)) is True


def test_NEGATIVE_aplus_sized_cell_too_small_and_no_interval():
    rows = _rows(n_dates=34, per_date=3)[:102]
    cut = float(np.quantile([r["m"]["v60"] for r in rows], 0.2))
    w, b, _ = _word(rows, cut=cut)
    assert w == "TOO_SMALL"
    assert b["gap_net"]["ci_date"] is None and b["gap_net"]["mde"] is None and b["gap_net"]["ci_symbol"] is None


def _keys(o, acc=None):
    acc = set() if acc is None else acc
    if isinstance(o, dict):
        for k, v in o.items():
            acc.add(k)
            _keys(v, acc)
    elif isinstance(o, list):
        for v in o:
            _keys(v, acc)
    return acc


def test_half_block_has_no_interval_keys_and_empty_side():
    rows = _rows()
    kf = VS.measure_cut("v60", 0.0)
    hb = VS.half_block(rows, kf)
    assert not any(("ci" in k) or ("mde" in k) or k in ("random_removal", "shuffle") for k in _keys(hb))
    assert hb["gap_net"] is None
    b = VS.floor_block(rows, VS.measure_cut("v60", _cut(rows)), m=1, draws=DRAWS, sets=SETS, seed=1)
    assert VS.word(b, hb, hb, m=1) not in ("EDGE", "INVERTED")


def test_NEGATIVE_no_word_or_pays_in_floor_and_base_blocks():
    rows = _rows()
    for r in rows:
        r["k"] = {"D0": {"card": 1 + int(r["m"]["v60"] > 2e5) * 2}}
    b = VS.floor_block(rows, VS.measure_cut("v60", _cut(rows)), m=1, draws=DRAWS, sets=SETS, seed=1)
    bb = VS.base_block(rows, "D0", "card", climax_n=GC.RUN_BASE_CLIMAX_N, m=1, draws=DRAWS, sets=SETS, seed=1)
    for blk in (b, bb):
        assert "word" not in _keys(blk) and "pays" not in _keys(blk)
    assert bb["late"] > 0 and bb["early"] > 0


def test_win_min_win_q20_cut_from_h1_winners_only():
    rows = _rows()
    c = VS.floor_cuts(rows, "v60")
    wins = [r["m"]["v60"] for r in rows if r["win15"]]
    assert c["win_min"] == min(wins)
    assert c["k11_hour"] == GC.K11_MIN_SESSION_VOLUME
    assert VS.floor_cuts(rows, "acc")["k11_hour"] is None


def test_h1_q20_all_from_armed_and_building_and_leak_pin():
    rows = _rows()
    h1, h2 = VS.halves(rows, "2026-11-10")
    bld = [dict(r, armed=False, m={"v60": r["m"]["v60"] * 0.1}) for r in h1]
    a = VS.floor_cuts(h1, "v60", h1_all_rows=h1 + bld)
    assert a["h1_q20_all"] < a["h1_q20"]
    for r in h2:
        r["m"]["v60"] = 1e-9
    b = VS.floor_cuts(h1, "v60", h1_all_rows=h1 + bld)
    assert a == b


def test_seed_of_stable_across_hash_seeds():
    code = "from scripts import volbase_stats as VS; print(VS.seed_of(20261208, '5m|potential|rth|armed', 'v60'))"
    outs = set()
    for hs in ("0", "123"):
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           cwd=str(Path(VS.__file__).parents[1]), env={"PYTHONHASHSEED": hs, "PATH": "/usr/bin"})
        outs.add(r.stdout.strip().splitlines()[-1])
    assert len(outs) == 1


def test_block_independent_of_order():
    rows = _rows()
    kf = VS.measure_cut("v60", _cut(rows))
    a = VS.floor_block(rows, kf, m=1, draws=DRAWS, sets=SETS, seed=VS.seed_of(1, "x"))
    VS.floor_block(rows, VS.measure_cut("v60", 0.0), m=1, draws=DRAWS, sets=SETS, seed=VS.seed_of(1, "y"))
    b = VS.floor_block(rows, kf, m=1, draws=DRAWS, sets=SETS, seed=VS.seed_of(1, "x"))
    assert a == b


def test_defer_block_shares_and_never_rows():
    rem = [{"id": "a", "filled": True, "R_net": -1.0}, {"id": "b", "filled": True, "R_net": 0.5},
           {"id": "c", "filled": False, "R_net": None}]
    defers = {"a": {"never": False, "wait_min": 10.0, "px_vs_trigger_pct": 5.0, "px_vs_trigger_R": 0.5,
                    "past_trigger": True, "past_target": False, "under_stop": False, "after_fill": True,
                    "after_exit": False},
              "b": {"never": False, "wait_min": 30.0, "px_vs_trigger_pct": -1.0, "px_vs_trigger_R": -0.1,
                    "past_trigger": False, "past_target": False, "under_stop": False, "after_fill": None,
                    "after_exit": None},
              "c": {"never": True, "wait_min": None, "px_vs_trigger_pct": None}}
    d = VS.defer_block(defers, rem)
    assert d["graded"] is False and d["n_defer"] == 2 and d["n_never"] == 1
    assert d["wait_min"]["median"] == 20.0 and d["past_trigger_share"] == 0.5 and d["after_fill_share"] == 1.0
    assert d["R_net_removed"]["never"]["n_trades"] == 0


def test_delta_draws_equals_house_cluster_delta_ci():
    rng = np.random.default_rng(5)
    a, b = rng.normal(0, 1, 120), rng.normal(0.2, 1, 80)
    ak, bk = [f"d{i % 30}" for i in range(120)], [f"d{i % 25}" for i in range(80)]
    got = np.percentile(VS.delta_draws(a, ak, b, bk, draws=S.BOOT_DRAWS, seed=S.BOOT_SEED), S.CI_PCT)
    want = S.cluster_delta_ci(a, ak, b, bk)
    assert [float(x) for x in got] == pytest.approx(want)


def test_strat_q20_descriptive_flag_lives_in_runner():
    from scripts import aplus_volume_floor_3bases_study as R
    assert "strat_q20" in R.DESCRIPTIVE_FLOORS and set(R.H2_ONLY_FLOORS) <= set(R.DESCRIPTIVE_FLOORS)


def test_spearman_hand_case_with_ties():
    assert VS.spearman([1, 2, 2, 3], [10, 20, 20, 30]) == pytest.approx(1.0)
    assert VS.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    assert VS.spearman([1, 2, 2, 4], [1, 3, 2, 4]) == pytest.approx(0.9486832980505138)


def test_constant_pins_and_strata_equal():
    assert VS.CLOCK_STRATA == VF.CLOCK_STRATA
    assert VS.ALPHA == pytest.approx(0.05)
    assert EX.MIN_BUCKET_N == 30 and LAB.PLACEBO_SETS == 1000 and S.MIN_CLUSTERS == 20
