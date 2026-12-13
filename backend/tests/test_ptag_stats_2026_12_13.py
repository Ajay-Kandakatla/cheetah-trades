"""🅿️ tag study — ptag_stats (design §3.6; WP-S, 2026-12-13). Hermetic. NEGATIVE cases first-class: the seal, the
null rule, the smaller-trades trap, noise never separates."""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pytest

from scripts import pm_rotation_quick_2026_12_10 as PQ
from scripts import ptag_cohort as CO
from scripts import ptag_const as K
from scripts import ptag_stats as ST
from scripts import resiliency_study as RS

DRAWS = 199


def _world(n_dates=40, n_names=60, effect=0.0, seed=1, tight=False):
    rng = np.random.default_rng(seed)
    units = []
    for d in range(n_dates):
        for s in rng.choice(n_names, 12, replace=False):
            lab = bool(rng.random() < 0.4)
            r_pct = float(rng.uniform(2, 8)) if not (tight and lab) else float(rng.uniform(0.5, 1.5))
            y = float(rng.normal(0, 1)) + (effect if lab else 0.0) - (1.0 / r_pct if tight else 0.0)
            units.append({"date": f"2026-{10 + d // 28:02d}-{1 + d % 28:02d}", "symbol": f"N{s:03d}", "label": lab,
                          "y": y, "cell": "rth", "rang": "rth", "ln_float": float(rng.normal(15, 1)),
                          "px": float(rng.uniform(1, 9)), "gain": float(rng.normal(0, 5)),
                          "price_side": 0.0, "r_pct": r_pct, "bar_rng": float(rng.uniform(0.2, 2)),
                          "stop_out": bool(rng.random() < 0.5), "filled": True, "risk_pct": r_pct,
                          "r_gross": y + 0.1})
    return units


def test_unit_contrib_sums_to_cell_contrast():
    u = _world()
    dc, dcat = ST.codes([x["date"] for x in u])
    cc, _ = ST.codes([x["cell"] for x in u])
    lab = np.asarray([x["label"] for x in u], dtype=float)
    y = np.asarray([x["y"] for x in u])
    num, w = RS.cell_contrast(dc, cc, lab, y, len(dcat))
    con = ST.unit_contrib(dc, cc, lab, y)
    assert np.allclose(np.bincount(dc, weights=con[0], minlength=len(dcat)), num)
    assert np.allclose(np.bincount(dc, weights=con[1], minlength=len(dcat)), w)


def test_name_placebo_equals_the_quick_reads_rule():
    rng = np.random.default_rng(3)
    syms = sorted([f"S{i:02d}" for i in range(25)] * 3)[:70]
    ok = (rng.random(len(syms)) < 0.3).astype(float)
    hi = rng.random(len(syms)) < 0.4
    sc, _ = ST.codes(syms)
    p, moved, _d = ST.name_placebo(sc, np.zeros(len(syms), dtype=int), np.zeros(len(syms), dtype=int), hi.astype(float),
                                   ok, 1, DRAWS, 11)
    assert round(p, 4) == PQ._placebo_p(syms, ok, hi, 11, DRAWS)
    assert 0 <= moved <= 1


def test_planted_effect_is_recovered_and_deterministic():
    u = _world(effect=1.0)
    a = ST.cell(u, "label", "y", "cell", placebo=ST.label_swap, draws=DRAWS, seed=5)
    b = ST.cell(u, "label", "y", "cell", placebo=ST.label_swap, draws=DRAWS, seed=5)
    assert a == b
    assert a["effect"] > 0.5 and a["ci_used"][0] > 0
    assert a["p_used"] == max(a["p_block"], a["p_name"])
    widths = [c[1] - c[0] for c in (a["ci_date"], a["ci_name"])]
    assert a["ci_used"][1] - a["ci_used"][0] == pytest.approx(max(widths))
    assert a["mde"] > 0


def _cellrec(effect, ci, p=0.001, dates=K.MIN_DATES, ok=True, sym=None, ans="yes", arms=None, fresh=None):
    return {"effect": effect, "ci_name": ci, "ci_used": ci, "p_used": p, "p_used_two": p, "dates_contrib": dates,
            "floors_ok": ok, "sym_halves": sym or {"S1": {"effect": effect}, "S2": {"effect": effect}},
            "beyond": {"answer": ans}, "arms": arms or {}, "fresh": fresh}


FL = {"live": ["q1.trade"], "cells": {"q1.trade": {"alive": True}, "q2.hi.ret": {"alive": False}}}


def test_word_table_rows():
    good = _cellrec(1.0, [0.5, 1.5])
    assert ST.word("q2.hi.ret", FL, None, None, None, family_k=1)["reason"] == "floor_at_freeze"
    assert ST.word("q1.trade", FL, good, _cellrec(1.0, [0.5, 1.5], ok=False), good, family_k=1)["reason"] == \
        "floor_at_open"
    assert ST.word("q1.trade", FL, good, good, good, family_k=1)["word"] == "separates"
    bad = _cellrec(-1.0, [-1.5, -0.5])
    assert ST.word("q1.trade", FL, bad, bad, bad, family_k=1)["word"] == "inverted"


def test_both_arms_lose_with_a_ci_on_zero_is_never_null():
    lose = {"1": {"ci_used": [-2.0, -1.0]}, "0": {"ci_used": [-2.1, -1.1]}}
    c = _cellrec(0.05, [-0.3, 0.4], p=0.6, arms=lose)
    w = ST.word("q1.trade", FL, c, c, c, family_k=1)
    assert w["word"] == "too_small" and w["reason"] == "could_not_see"
    assert ST.pays(c, None)["both_lose"] is True


def test_critic_c2b_input_reads_too_small():
    h1 = _cellrec(6.0, [0.8, 11.2], p=0.01)
    h2 = _cellrec(6.0, [0.8, 11.2], p=0.02)
    w = ST.word("q1.trade", FL, h1, h2, h1, family_k=K.CANDIDATE_CELLS.__len__(), bound=11.7)
    assert w["word"] == "too_small" and w["word"] != "null"


def test_null_only_inside_his_bound():
    c = _cellrec(0.01, [-0.2, 0.2], p=0.7)
    assert ST.word("q1.trade", FL, c, c, c, family_k=1)["word"] == "too_small"            # no bound declared
    assert ST.word("q1.trade", FL, c, c, c, family_k=1, bound=0.5)["word"] == "null"
    clear = _cellrec(0.4, [0.1, 0.45], p=0.7)
    assert ST.word("q1.trade", FL, clear, clear, clear, family_k=1, bound=0.5)["word"] != "null"
    short = _cellrec(0.01, [-0.2, 0.2], p=0.7, dates=K.MIN_DATES - 1)
    assert ST.word("q1.trade", FL, short, short, short, family_k=1, bound=0.5)["word"] != "null"


def test_family_level_and_wrong_side_and_h2_only():
    h1 = _cellrec(1.0, [0.5, 1.5], p=0.01)
    h2 = _cellrec(1.0, [0.5, 1.5], p=K.ALPHA)
    assert ST.word("q1.trade", FL, h1, h2, h1, family_k=1)["word"] == "separates"      # family_k 1 → level ALPHA
    assert ST.word("q1.trade", FL, h1, h2, h1, family_k=2)["word"] == "too_small"
    wrong = _cellrec(-1.0, [-1.5, -0.5], p=0.001)
    assert ST.word("q1.trade", FL, h1, wrong, h1, family_k=1)["word"] == "too_small"
    flat = _cellrec(0.0, [-0.5, 0.5], p=0.9)
    assert ST.word("q1.trade", FL, flat, h1, h1, family_k=1)["word"] == "too_small"


def test_symbol_halves_or_the_model_can_block():
    g = _cellrec(1.0, [0.5, 1.5])
    split = _cellrec(1.0, [0.5, 1.5], sym={"S1": {"effect": 1.0}, "S2": {"effect": -0.2}})
    assert ST.word("q1.trade", FL, g, g, split, family_k=1)["word"] == "too_small"
    no = _cellrec(1.0, [0.5, 1.5], ans="no")
    assert ST.word("q1.trade", FL, g, g, no, family_k=1)["word"] == "too_small"


def test_separates_with_a_losing_favoured_arm_does_not_pay():
    arms = {"1": {"ci_used": [-0.5, -0.1]}, "0": {"ci_used": [-1.5, -1.0]}}
    c = _cellrec(1.0, [0.5, 1.5], arms=arms)
    assert ST.word("q1.trade", FL, c, c, c, family_k=1)["word"] == "separates"
    pz = ST.pays(c, 1)
    assert pz["pays"] is False
    line = ST.word_line("q1.trade", {"word": "separates", "reason": "confirmed"}, c, pz)
    assert "lost less, still lost after costs" in line


def test_smoke_draws_mark_every_word():
    assert ST.word("q2.hi.ret", FL, None, None, None, family_k=1, smoke=True)["word"].startswith("SMOKE")


def test_tighter_stops_alone_read_no_in_the_control_model():
    u = _world(effect=0.0, tight=True, seed=9)
    naive = ST.cell(u, "label", "y", "cell", draws=DRAWS, seed=2, with_p=False)
    assert naive["effect"] < 0                                 # the tight-stop arm looks worse …
    b = ST.beyond(u, "label", "y", ["rank01:r_pct"], draws=DRAWS, seed=2)
    assert b["answer"] == "no"                                 # … nothing beyond the stop width


def test_noise_never_separates():
    hits = 0
    worlds = 40
    for s in range(worlds):
        u = _world(seed=100 + s)
        dates = sorted({x["date"] for x in u})
        h1u = [x for x in u if x["date"] in set(dates[:len(dates) // 2])]
        h2u = [x for x in u if x["date"] not in set(dates[:len(dates) // 2])]
        h1 = ST.cell(h1u, "label", "y", "cell", placebo=ST.label_swap, draws=99, seed=s)
        h1["p_used_two"], h1["floors_ok"] = h1["p_used"], True
        side = 1 if (h1["effect"] or 0) > 0 else -1
        h2 = ST.cell(h2u, "label", "y", "cell", placebo=ST.label_swap, draws=99, seed=s, side=side)
        al = ST.cell(u, "label", "y", "cell", placebo=ST.label_swap, draws=99, seed=s)
        h2["floors_ok"] = al["floors_ok"] = True
        al["sym_halves"] = {"S1": {"effect": al["effect"]}, "S2": {"effect": al["effect"]}}
        al["beyond"] = {"answer": "yes"}
        hits += ST.word("q1.trade", FL, h1, h2, al, family_k=1)["word"] in ("separates", "inverted")
    assert hits / worlds <= K.ALPHA


def test_floors_ok_on_fills():
    c = {"n1": K.MIN_N - 1, "n0": K.MIN_N, "names1": K.MIN_N, "names0": K.MIN_N, "dates_contrib": K.MIN_DATES}
    assert not ST.floors_ok_on(c, with_dates=False)
    assert ST.floors_ok_on(dict(c, n1=K.MIN_N), with_dates=True)
    assert not ST.floors_ok_on(dict(c, n1=K.MIN_N, dates_contrib=K.MIN_DATES - 1), with_dates=True)


# ── the seal ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _sealed_out(tmp_path, live):
    out = str(tmp_path)
    CO.jdump(os.path.join(out, "floors.json"), {"live": live, "family_k": len(live), "cells": {}})
    Path(out, "outcomes.jsonl").write_text("POISON — never opened\n")
    return out


def test_frame_raises_sealed_and_never_opens_outcomes(tmp_path):
    out = _sealed_out(tmp_path, [])
    for c in K.CANDIDATE_CELLS:
        with pytest.raises(ST.Sealed):
            ST.frame(out, c, ("H1",))


@pytest.mark.parametrize("key", list(K.SEALED_KEYS) + ["p_hi", "anything"])
def test_describe_refuses_count_labels(tmp_path, key):
    with pytest.raises(ST.Sealed):
        ST.describe(str(tmp_path), key, ["y"], draws=DRAWS, seed=1, units=[])


def test_h1_loader_never_parses_an_h2_line(tmp_path):
    out = str(tmp_path)
    lines = ['{"uid": "a", "date": "2026-11-02", "x": 1}', '{"uid": "b", "date": "2026-12-01", POISON']
    Path(out, "outcomes.jsonl").write_text("\n".join(lines) + "\n")
    got = list(ST.iter_outcomes(out, {"a"}))
    assert got == [{"uid": "a", "date": "2026-11-02", "x": 1}]
    with pytest.raises(json.JSONDecodeError):
        list(ST.iter_outcomes(out, {"a", "b"}))


def test_live_count_cell_without_repeat_is_inputs_missing(tmp_path, monkeypatch):
    out = str(tmp_path)
    CO.jdump(os.path.join(out, "floors.json"), {"live": ["q2.hi.ret"], "family_k": 1, "cells": {}})
    monkeypatch.setattr(ST, "__package__", "scripts_absent_pkg")
    with pytest.raises(ST.InputsMissing):
        ST.discover(out, draws=DRAWS, seed=1)


def test_merge_counts_merges_small_values_upward(monkeypatch):
    monkeypatch.setattr(K, "MIN_N", 3)
    units = [{"n_list": 1}] * 5 + [{"n_list": 2}] * 2 + [{"n_list": 3}] * 2 + [{"n_list": 4}] * 1
    got = ST._merge_counts(units, "n_list")
    assert list(got) == ["1", "2–3", "4"] and [len(v) for v in got.values()] == [5, 4, 1]
