"""Re-run audit fixes, 2026-12-10 — scripts/bnf_25dma_quick_study.py + chart_maps/bnf_dip_tab.py.

1. The many-draw block is also computed on the CLEAN trades (no exit across a missing session) and written as
   `multi_seed_clean`; the tab prints it next to the full one, and a json without it prints no clean number.
2. A frame the tab holds out as "suspect" (FAL._suspect, one engine) is skipped by the study and counted.

Synthetic frames only.
"""
from __future__ import annotations

import copy
import inspect
import json
import re
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from chart_maps import bnf_dip_tab as BT
from chart_maps import fallen_tab as FAL_MOD
from scripts import bnf_25dma_quick_study as S
from tests.test_bnf_25dma_quick_study_2026_12_10 import FACTS, FRAMES, _cycle_frame, _frames_ending

BACKEND = Path(__file__).resolve().parents[1]
MEASURED = BACKEND / "scripts" / "bnf_25dma_measured.json"
RESULTS = BACKEND / "scripts" / "bnf_25dma_quick_results_2026_12_09.txt"
SESSION = date(2026, 12, 10)


# ---------------------------------------------------------------------------
# the study: frames with one trade across a missing session
# ---------------------------------------------------------------------------
def _holed_frames():
    f = FRAMES["S05"]
    ev, _ = S.run({"X": f}, *S.PRIMARY)
    win = ev[ev.why == "target"].iloc[0]
    i = list(f.index).index(win.d)
    g = f.drop(f.index[i + 2])                                        # a session inside that winner's path
    return {**{k: v for k, v in FRAMES.items() if k != "S05"}, "X": g}, win


@pytest.fixture(scope="module")
def holed():
    frames, win = _holed_frames()
    text = S.report(frames, FACTS)
    return frames, win, text, S.parse_results(text)


def test_C1_clean_block_is_the_many_draw_engine_on_the_clean_trades(holed):
    frames, win, text, js = holed
    P = S.prepped_all(frames)
    ev, _ = S.run(frames, *S.PRIMARY, prepped=P)
    clean = ev[[S._hole_is(h, False) for h in ev.hole]]
    assert len(clean) < len(ev) and win.d not in set(clean[clean.sym == "X"].d)
    risk = S.signal_risk(P, ev)                                       # the placebo side: the same stop widths
    want = S.many_draws(P, clean, risk)
    mc = js["multi_seed_clean"]
    assert mc == {"seeds": S.MATCH_SEED_N, "first_seed": S.MATCH_SEED, "n": len(clean),
                  "diff_mean_pct": round(100 * want["mean"], 2), "diff_min_pct": round(100 * want["min"], 2),
                  "diff_max_pct": round(100 * want["max"], 2), "above_zero": want["above_zero"]}
    assert mc["n"] == js["path_check"]["clean"]["n"]
    full = S.many_draws(P, ev, risk)
    assert js["multi_seed"]["diff_mean_pct"] == round(100 * full["mean"], 2)
    assert want["diffs"] != full["diffs"], "the crossing trade is out of the clean block"


def test_C2_above_zero_means_the_lower_bound_is_above_zero(monkeypatch):
    frames, _ = _holed_frames()
    P = S.prepped_all(frames)
    ev, _ = S.run(frames, *S.PRIMARY, prepped=P)
    clean = ev[[S._hole_is(h, False) for h in ev.hole]]
    risk = S.signal_risk(P, ev)
    los = iter([0.01, 0.0, -0.02, 0.003] * S.MATCH_SEED_N)
    monkeypatch.setattr(S, "diff_ci", lambda e, p: (0.5, next(los), 0.9))
    md = S.many_draws(P, clean, risk)
    k = S.MATCH_SEED_N
    assert md["above_zero"] == sum(1 for x in ([0.01, 0.0, -0.02, 0.003] * k)[:k] if x > 0)


def test_C3_NEGATIVE_no_clean_trade_no_clean_line():
    old = _frames_ending(date(2024, 11, 29))                          # every path before the house calendar
    text = S.report(old, FACTS)
    js = S.parse_results(text)
    assert js["path_check"]["clean"]["n"] == 0 and isinstance(js["multi_seed"], dict)
    assert js["multi_seed_clean"] is None
    assert S.L_MD_CLEAN not in text


def test_C4_NEGATIVE_the_two_many_draw_lines_never_cross_parse(holed):
    _, _, text, js = holed
    lines = text.splitlines()
    full = [ln for ln in lines if ln.startswith("matched placebo over") and S.L_MD_CLEAN not in ln]
    cl = [ln for ln in lines if ln.startswith("matched placebo over") and S.L_MD_CLEAN in ln]
    assert len(full) == 1 and len(cl) == 1
    only_clean = S.parse_results("\n".join(ln for ln in lines if ln not in full) + "\n")
    assert only_clean["multi_seed"] is None and only_clean["multi_seed_clean"] == js["multi_seed_clean"]
    only_full = S.parse_results("\n".join(ln for ln in lines if ln not in cl) + "\n")
    assert only_full["multi_seed_clean"] is None and only_full["multi_seed"] == js["multi_seed"]


def test_C5_the_12_09_artefact_carries_no_clean_block_and_no_suspect_count():
    got = S.parse_results(RESULTS.read_text(encoding="utf-8"), S.RUN_2026_12_09)
    assert got["multi_seed_clean"] is None and got["suspect_skipped_n"] is None and got["suspect_skipped"] is None
    assert got == json.loads(MEASURED.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# the study: the tab's suspect rule, one engine
# ---------------------------------------------------------------------------
def _glitched(seed=2):
    f = _cycle_frame(seed).copy()
    f.iloc[-10:, :4] = f.iloc[-10:, :4] * (FAL_MOD.GLITCH_RATIO + 1)
    return f


def test_C6_a_suspect_frame_is_skipped_and_counted():
    g = _glitched()
    pair = FAL_MOD._suspect(g)
    assert pair is not None
    assert S.prep(g) is not None and S.eligible(S.prep(g)), "it would be read without the rule"
    assert BT.read_one("JMP", g, SESSION)["state"] == "suspect", "the tab holds the same frame out"
    frames = {**FRAMES, "JMP": g}
    P, skipped = S.split_frames(frames)
    assert "JMP" not in P and skipped == [("JMP", pair["date"])] and set(P) == set(FRAMES)
    ev, pa = S.run(frames, *S.PRIMARY)
    assert "JMP" not in set(ev.sym) and "JMP" not in set(pa.sym)
    js = S.parse_results(S.report(frames, FACTS))
    assert js["suspect_skipped_n"] == 1 and js["suspect_skipped"] == [["JMP", pair["date"]]]
    assert js["frames_read"] == len(frames) and js["eligible_names"] == len(FRAMES)


def test_C7_NEGATIVE_clean_frames_skip_nothing(holed):
    P, skipped = S.split_frames(FRAMES)
    assert skipped == [] and set(P) == set(FRAMES)
    assert all(FAL_MOD._suspect(f) is None for f in FRAMES.values())
    js = holed[3]
    assert js["suspect_skipped_n"] == 0 and js["suspect_skipped"] == []


def test_C8_NEGATIVE_a_damaged_suspect_line_raises(holed):
    text = holed[2]
    bad = re.sub(r"^suspect frames skipped: n=0 \[\]$", "suspect frames skipped: n=2 [['A', '2026-10-01']]", text,
                 flags=re.M)
    assert bad != text
    with pytest.raises(ValueError):
        S.parse_results(bad)


def test_C9_one_suspect_engine():
    assert S.FAL is BT.FAL is FAL_MOD
    src = inspect.getsource(S)
    assert "FAL._suspect(" in src and "_is_scale_glitch" not in src and "GLITCH_RATIO" not in src
    assert "FAL._suspect(" in inspect.getsource(BT.read_one)


# ---------------------------------------------------------------------------
# the tab: the clean line next to the full one
# ---------------------------------------------------------------------------
def _rerun(**over):
    m = json.loads(MEASURED.read_text(encoding="utf-8"))
    m.update({"study": "bnf_25dma_quick_rerun", "verdict": None, "run_date": "2026-12-10", "end": "2026-12-09",
              "frames_read": 1990, "eligible_names": 1901, "suspect_skipped_n": 2,
              "suspect_skipped": [["AAA", "2026-10-01"], ["BBB", "2026-09-02"]]})
    m["primary"] = dict(m["primary"], n=241, avg_pct=2.47, ci_pct=[0.31, 4.88])
    m["path_check"] = {"crosses_hole_n": 3, "unchecked_n": 7, "calendar_from": "2025-01-01",
                       "clean": {"n": 231, "avg_pct": 1.83, "ci_pct": [-0.22, 3.91]}, "trades": []}
    m["multi_seed"] = {"seeds": 20, "first_seed": 9, "diff_mean_pct": 1.41, "diff_min_pct": 0.87,
                       "diff_max_pct": 1.99, "above_zero": 11}
    m["multi_seed_clean"] = {"seeds": 20, "first_seed": 9, "n": 231, "diff_mean_pct": 1.07, "diff_min_pct": 0.52,
                             "diff_max_pct": 1.63, "above_zero": 4}
    m.update(over)
    return m


def _m():
    return json.loads(MEASURED.read_text(encoding="utf-8"))


def test_C10_the_clean_sentence_reads_its_json_fields():
    r = _rerun()
    got = BT.measured_lines(_m(), r)
    assert len(got) == 10
    mc, ms = r["multi_seed_clean"], r["multi_seed"]
    ln = got[8]
    assert f"over {ms['seeds']} random draws: {ms['diff_mean_pct']:+.2f}%" in ln
    assert (f"On the {mc['n']} trades that exit on consecutive sessions only: {mc['diff_mean_pct']:+.2f}% on average, "
            f"from {mc['diff_min_pct']:+.2f}% to {mc['diff_max_pct']:+.2f}%; {mc['above_zero']} of {mc['seeds']} "
            "draws clear zero.") in ln
    assert ln.index("random draws") < ln.index("consecutive sessions only"), "next to the full one, after it"
    assert BT.CLEAN_DRAWS_NOT_RUN not in ln


@pytest.mark.parametrize("key", ["seeds", "n", "diff_mean_pct", "diff_min_pct", "diff_max_pct", "above_zero"])
def test_C11_mutating_a_clean_field_moves_line_9_only(key):
    m, r = _m(), _rerun()
    base = BT.measured_lines(m, r)
    r2 = copy.deepcopy(r)
    v = r2["multi_seed_clean"][key]
    r2["multi_seed_clean"][key] = v + 3 if isinstance(v, int) else round(v + 1.37, 2)
    moved = BT.measured_lines(m, r2)
    assert moved[8] != base[8]
    assert moved[:8] == base[:8] and moved[9:] == base[9:]


@pytest.mark.parametrize("how", ["deleted", "null"])
def test_C12_NEGATIVE_no_clean_block_no_clean_number(how):
    r = _rerun()
    if how == "deleted":
        del r["multi_seed_clean"]
    else:
        r["multi_seed_clean"] = None
    got = BT.measured_lines(_m(), r)
    full = BT.measured_lines(_m(), _rerun())
    assert len(got) == 10 and got[:8] == full[:8] and got[9:] == full[9:]
    ln = got[8]
    assert "consecutive sessions only:" not in ln
    assert ln.endswith(BT.CLEAN_DRAWS_NOT_RUN)
    assert not re.search(r"\d", BT.CLEAN_DRAWS_NOT_RUN), "the not-run words carry no number"
    assert ln[: -len(BT.CLEAN_DRAWS_NOT_RUN)].rstrip() == full[8].split(" On the ")[0]


@pytest.mark.parametrize("damage", ["field_gone", "not_a_dict", "n_not_int", "mean_text"])
def test_C13_NEGATIVE_a_damaged_clean_block_makes_the_rerun_unavailable(damage):
    r = _rerun()
    mc = r["multi_seed_clean"]
    if damage == "field_gone":
        del mc["diff_min_pct"]
    elif damage == "not_a_dict":
        r["multi_seed_clean"] = [1, 2]
    elif damage == "n_not_int":
        mc["n"] = 2.5
    else:
        mc["diff_mean_pct"] = "abc"
    m = _m()
    got = BT.measured_lines(m, r)
    assert got == BT.measured_lines(m, _rerun())[:7] + [BT.NOT_RUN_LINE]


def test_C14_measured_json_lists_the_new_keys_once():
    m = _m()
    for k in ("multi_seed_clean", "suspect_skipped_n", "suspect_skipped"):
        assert k in m and m[k] is None
    assert np.isfinite(m["primary"]["avg_pct"])
