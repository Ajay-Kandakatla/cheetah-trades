"""Broken Trend Recovery (SEPA Short Term section 5, `SST-BT`) — WP-3: the engine and the reader half.

Spec: broken_trend/spec.md (BT v2) §2, §5 WP-1 / WP-2, as amended by sepa_short_term_spec.md v2.1 §1.7 and §7 WP-3
(2026-12-24). Negative cases are mandatory (Rule #6): unknown is never a fail, a partial bar changes nothing, nothing
looks ahead, a reclaim is never a setup (every row is `pool`), a falling 200-day is never hidden.

Bars are the shared frozen SST fixtures (tests/_sst_fixtures.py; import, never copy). The five names prove behaviour;
they cannot choose W, L or any number.
"""
from __future__ import annotations

import ast
import builtins
import itertools
import json
import socket
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from tests import _sst_fixtures as FX

BACKEND = Path(__file__).resolve().parents[1]
CASES = json.loads((BACKEND / "tests" / "fixtures" / "broken_trend_2026_12_24.json").read_text())["cases"]
BT_FILES = [BACKEND / "sepa" / "broken_trend.py", BACKEND / "sepa" / "broken_trend_context.py"]
WORDS_BANNED_ON_ROWS = ("buy", "entry", "setup")
FIXED_OK = "Not a SEPA buy"


@pytest.fixture(scope="module")
def BT():
    from sepa import broken_trend
    return broken_trend


@pytest.fixture(scope="module")
def CX():
    from sepa import broken_trend_context
    return broken_trend_context


@pytest.fixture(scope="module")
def SB():
    from sepa.short_term import bars
    return bars


def _scan_row(sym):
    r = FX.scan_rows().get(sym)
    if r is None:
        return None
    return {"symbol": sym, "rs_rank": r["rs"], "is_etf": r["etf"], "passed": r["passed"], "stage": r["stage"]}


def _closed(sym, SB):
    return SB.closed(FX.meta(sym))


def _frame_closed(df, basis="written_after_close"):
    return {"closed": df, "partial": None, "closed_basis": basis, "reason": None,
            "as_of": pd.Timestamp(df.index[-1]).date()}


@pytest.fixture(scope="module")
def rows(BT, SB):
    out = {}
    for s in ("CALY", "COMP", "PTEN", "EXEL", "ONDS"):
        out[s] = BT.read(_closed(s, SB), {"symbol": s, "scan_row": _scan_row(s), "session": FX.AS_OF})
    return out


def _days(n, start=date(2025, 1, 2)):
    return FX.market_days(start, start + timedelta(days=2 * n + 30))[:n]


def _synth(closes, **kw):
    return FX.synth(_days(len(closes)), closes, **kw)


def _fresh_fall():
    """>10% under a RISING 200-day with the 150 above the 200, then a 35-day reclaim; never Stage 3/4 on file."""
    return [50.0] * 100 + list(np.linspace(50, 300, 200)) + [150.0] * 40 + [152.0]


def _dip3():
    """A steady advance, three sessions under the 50-day (Stage 3), then back above: Stage 2 again."""
    return list(np.linspace(50, 150, 300)) + [140.0, 139.0, 138.0, 151.0, 152.0]


# ═════════════════════════════════════ the five acceptance cases (BT §2.8) ═════════════════════════════════════════
def test_caly_lands_in_3b_from_the_35_day(rows):
    r, e = rows["CALY"], CASES["CALY"]
    assert (r["state"], r["section"]) == ("pool", e["section"])
    assert r["anchor"] == {"window": e["anchor_window"], "date": e["anchor_date"]}
    f = r["facts"]
    rc = f["reclaim"]["35"]
    assert rc["prior_close"]["value"] == e["prior_close"] and rc["average"]["value"] == e["average_35"]
    assert rc["prior_close_basis"]["value"] == e["prior_close_basis"]
    assert f["position"]["close"]["value"] == e["close"]
    st = f["stage"]
    assert st["last_broken"]["value"] == e["last_broken"]
    assert st["last_broken_sessions_before"]["value"] == e["last_broken_sessions_before"]
    assert f["reclaim"]["50"]["reclaim_date"]["value"] == e["ma50_reclaim_date"]
    assert f["position"]["ma200_dir_20"]["value"] == e["ma200_dir_20"]
    t = f["template"]
    assert (t["passed"]["value"], t["known"]["value"], t["failed"]) == (e["passed"], e["known"], e["failed"])
    b = f["base"]
    assert b["has_base"]["value"] is True
    assert (b["pivot"]["value"], b["stop"]["value"]) == (e["base_pivot"], e["base_stop"])
    assert b["title"] == "Base levels, not an entry"


def test_comp_lands_in_3b_with_no_base(rows):
    r, e = rows["COMP"], CASES["COMP"]
    assert (r["state"], r["section"]) == ("pool", e["section"])
    f = r["facts"]
    assert f["stage"]["last_broken"]["value"] == e["last_broken"]
    assert f["stage"]["last_broken_sessions_before"]["value"] == e["last_broken_sessions_before"]
    assert f["reclaim"]["35"]["upcrosses"]["value"] == e["upcrosses_35"]
    assert f["reclaim"]["35"]["prior_close_basis"]["value"] == e["prior_close_basis"]
    assert f["template"]["rs"]["value"] == e["rs"]
    assert (f["template"]["passed"]["value"], f["template"]["failed"]) == (e["passed"], e["failed"])
    b = f["base"]
    assert b["has_base"]["value"] is False
    assert b["pivot"]["value"] is None and b["stop"]["value"] is None
    assert b["pivot"]["reason"] == b["stop"]["reason"] == "no_base"


def test_pten_lands_in_2_from_stage_3_with_the_50_reclaimed(rows):
    r, e = rows["PTEN"], CASES["PTEN"]
    assert (r["section"], r["sub"]) == (e["section"], e["sub"])
    assert r["anchor"] == {"window": e["anchor_window"], "date": e["anchor_date"]}
    st = r["facts"]["stage"]
    assert st["before_reclaim"]["value"] == e["before_reclaim"]                       # Stage 1 the session before
    assert st["last_broken"]["value"] == e["last_broken"]                             # Stage 3 three sessions before
    assert st["last_broken_date"] == e["last_broken_date"]
    assert st["last_broken_sessions_before"]["value"] == e["last_broken_sessions_before"]
    assert r["facts"]["reclaim"]["35"]["reclaim_date"]["value"] == e["other_reclaim_35_date"]
    assert r["facts"]["reclaim"]["50"]["upcrosses"]["value"] == e["upcrosses_50"]
    t = r["facts"]["template"]
    assert (t["passed"]["value"], t["failed"]) == (e["passed"], e["failed"])
    assert r["facts"]["base"]["has_base"]["value"] is False
    sl = r["facts"]["slopes"]
    for k in e["falling_slopes"]:
        assert sl[k]["5"]["value"] < 0 and sl[k]["20"]["value"] < 0, k
    for k in e["rising_slopes"]:
        assert sl[k]["5"]["value"] > 0 and sl[k]["20"]["value"] > 0, k


def test_exel_is_not_listed_no_recent_reclaim(rows):
    r = rows["EXEL"]
    assert (r["state"], r["section"], r["skip"]) == ("none", None, CASES["EXEL"]["skip"])


def test_exel_last_reclaim_and_loss_are_served_by_the_reclaim_read(BT, SB):
    df = _closed("EXEL", SB)["closed"]
    rc = BT.reclaim_read(df, 50)
    days = [str(pd.Timestamp(t).date()) for t in df.index]
    assert rc["current"] is None and rc["current_reason"] == "not_above"
    assert days[rc["last_up"]] == CASES["EXEL"]["ma50_last_reclaim"]
    assert days[rc["lost"]] == CASES["EXEL"]["ma50_lost"]


def test_exel_at_the_iex_price_lands_in_section_4(BT, SB):
    """Seven cents moves it across two categories: the case for an 'on the line' tag (BT §2.8)."""
    df = _closed("EXEL", SB)["closed"].copy()
    px = CASES["EXEL"]["variant_close_iex"]
    df.iloc[-1, df.columns.get_loc("close")] = px
    df.iloc[-1, df.columns.get_loc("high")] = max(float(df["high"].iloc[-1]), px)
    r = BT.read(_frame_closed(df), {"symbol": "EXEL", "scan_row": _scan_row("EXEL")})
    assert r["section"] == CASES["EXEL"]["variant_section"]
    assert r["facts"]["stage"]["now"]["value"] == 2
    assert r["facts"]["stage"]["before_reclaim"]["value"] == CASES["EXEL"]["variant_prior_stage"]


def test_onds_lands_in_1_with_the_fixed_text(rows):
    r, e = rows["ONDS"], CASES["ONDS"]
    assert (r["section"], r["text"]) == (e["section"], e["text"])
    f = r["facts"]
    assert r["anchor"] == {"window": e["anchor_window"], "date": e["anchor_date"]}
    assert f["reclaim"]["50"]["prior_close"]["value"] == e["prior_close"]
    assert f["reclaim"]["50"]["average"]["value"] == e["average_50"]
    assert f["stage"]["before_reclaim"]["value"] == e["before_reclaim"]
    assert round(f["position"]["ma200_change_20_pct"]["value"], 1) == e["ma200_change_20_pct"]
    assert round(f["position"]["gap_200_pct"]["value"], 1) == e["gap_200_pct"]
    assert e["earlier_50_reclaim"] in f["reclaim"]["50"]["upcross_dates"]
    assert f["template"]["passed"]["value"] == e["passed"]


def test_comp_and_onds_counts_need_the_scan_rs(BT, SB, rows):
    """evaluate() alone sets RS to True (trend_template.py:68): 7/8 and 3/8. With the scan's RS: 6/8 and 2/8."""
    from sepa import trend_template
    for s in ("COMP", "ONDS"):
        alone = trend_template.evaluate(s, _closed(s, SB)["closed"]).passed
        assert alone == CASES[s]["passed_rs_default_true"]
        assert rows[s]["facts"]["template"]["passed"]["value"] == CASES[s]["passed"]


def test_rs_unknown_leaves_both_counts_never_a_fail(BT, SB):
    for row, why in ((None, "not_in_latest_scan"), ({"symbol": "COMP", "rs_rank": None}, "rs_unknown")):
        r = BT.read(_closed("COMP", SB), {"symbol": "COMP", "scan_row": row})
        t = r["facts"]["template"]
        assert t["known"]["value"] == 7 and t["passed"]["value"] == 6        # "6 of 7 known"
        assert "rs_rank_at_least_70" in t["unknown"] and "rs_rank_at_least_70" not in t["failed"]
        assert t["rs"]["value"] is None and t["rs"]["reason"] == why


def test_relative_volume_is_null_half_day_for_all_five_on_12_24(BT, SB):
    for s in ("CALY", "COMP", "PTEN", "EXEL", "ONDS"):
        df = _closed(s, SB)["closed"]
        v = BT.rel_volume(df, len(df) - 1)
        assert v["value"] is None and v["reason"] == "half_day", s


def test_reclaim_day_volume_of_a_full_session_has_a_value(rows):
    v = rows["PTEN"]["facts"]["volume"]["reclaim_day"]                      # 12-23, a full session
    assert v["value"] is not None and v["value"] > 0 and v["as_of"] == "2026-12-23"


# ═════════════════════════════════════ chips: W and L, both sides ══════════════════════════════════════════════════
def test_l_boundary_both_sides_caly_and_comp(BT, SB):
    for s in ("CALY", "COMP"):
        cl = _closed(s, SB)
        n = CASES[s]["L_to_section_2"]
        below = BT.read(cl, {"symbol": s, "scan_row": _scan_row(s), "L": n - 1})
        at = BT.read(cl, {"symbol": s, "scan_row": _scan_row(s), "L": n})
        assert (below["section"], at["section"]) == ("3b", "2"), s


def test_w_boundary_both_sides_pten(BT, SB):
    cl = _closed("PTEN", SB)
    assert BT.read(cl, {"symbol": "PTEN", "W": 0})["skip"] == "no_recent_reclaim"    # 50 reclaimed 1 session ago
    assert BT.read(cl, {"symbol": "PTEN", "W": 1})["section"] == "2"


def test_a_run_that_began_before_w_is_not_recent(BT, SB):
    """CALY's 50-day run began 10-29 (39 sessions back): with only that, it is not a recent reclaim."""
    cl = _closed("CALY", SB)
    F = BT.facts(cl, {"symbol": "CALY"})
    assert F["rc"][50]["current"] is not None
    last = len(F["df"]) - 1
    assert last - F["rc"][50]["current"] > max(F["P"]["w_chips"])
    assert BT._anchor({50: F["rc"][50], 35: {**F["rc"][35], "current": None}}, last, max(F["P"]["w_chips"]),
                      F["P"]) is None


def test_two_reclaims_inside_w_the_origin_is_read_from_the_later(BT, SB, rows):
    """PTEN: the 35 on 12-18 and the 50 on 12-23 are both within W = 5; the origin comes from 12-23."""
    r = rows["PTEN"]
    assert r["facts"]["reclaim"]["35"]["sessions_ago"]["value"] <= r["W"]
    assert r["facts"]["reclaim"]["50"]["sessions_ago"]["value"] <= r["W"]
    assert r["anchor"]["date"] == "2026-12-23"


def test_by_chip_covers_every_pair_and_matches_read(BT, SB, rows):
    P = BT.params()
    for s, r in rows.items():
        assert set(r["by_chip"]) == {str(w) for w in P["w_chips"]}
        for w in P["w_chips"]:
            assert set(r["by_chip"][str(w)]) == {str(x) for x in P["l_chips"]}
            for x in P["l_chips"]:
                one = BT.read(_closed(s, SB), {"symbol": s, "scan_row": _scan_row(s), "W": w, "L": x})
                assert r["by_chip"][str(w)][str(x)] == (one["section"] or one["skip"]), (s, w, x)


def test_chips_and_opening_values_come_from_the_rules(BT, rows):
    from sepa.short_term import rules
    for r in rows.values():
        assert r["W"] == rules.param("SST-BT", "reclaim_window_open")
        assert r["L"] == rules.param("SST-BT", "origin_window_open")


def test_changing_a_rule_number_changes_the_answer(BT, SB):
    from sepa.short_term import rules
    cl = _closed("CALY", SB)
    assert BT.read(cl, {"symbol": "CALY"})["section"] == "3b"
    with rules.patched("SST-BT", "origin_window_open", 40):
        assert BT.read(cl, {"symbol": "CALY"})["section"] == "2"
    with rules.patched("SST-BT", "ma_fast_sessions", 20):
        r = BT.read(cl, {"symbol": "CALY"})
        assert "20" in r.get("facts", {}).get("reclaim", {}) or r["skip"] is not None
    assert BT.read(cl, {"symbol": "CALY"})["section"] == "3b"


# ═════════════════════════════════════ stage path ═════════════════════════════════════════════════════════════════
@pytest.mark.parametrize("sym", ["CALY", "COMP", "PTEN", "EXEL", "ONDS", "BRBR", "CUZ", "GILD", "SMMT"])
def test_fast_stage_path_equals_stage_as_of_on_every_geometric_session(BT, SB, sym):
    from sepa import stage_turn
    df = _closed(sym, SB)["closed"]
    path = BT.stage_path(df)
    n = len(df)
    for k in range(0, 60):
        ref = stage_turn.stage_as_of(df, k)
        got = path[n - 1 - k]
        if ref is None:
            assert got is None
        elif ref[1]:                                   # volume downgrade: geometry is Stage 2
            assert got == 2, (sym, k)
        else:
            assert got == ref[0], (sym, k)


def test_fast_stage_path_equals_stage_as_of_on_synthetics(BT):
    from sepa import stage_turn
    for closes in (_fresh_fall(), _dip3(), list(np.linspace(300, 50, 300)), [100.0] * 260):
        df = _synth(closes)
        path = BT.stage_path(df)
        for k in range(0, len(df) - 200):
            ref = stage_turn.stage_as_of(df, k)
            got = path[len(df) - 1 - k]
            assert (got is None) if ref is None else (got == (2 if ref[1] else ref[0]))


def test_stage_ids_are_the_live_classifier_ids(BT):
    from sepa import stage
    assert (BT.S1, BT.S2, BT.S3, BT.S4) == (1, 2, 3, 4)
    up = stage.classify(_synth(list(np.linspace(50, 150, 300))))
    dn = stage.classify(_synth(list(np.linspace(300, 50, 300))))
    assert (up["stage"], up["label"]) == (BT.S2, BT.STAGE_LABELS[BT.S2 - 1])
    assert (dn["stage"], dn["label"]) == (BT.S4, BT.STAGE_LABELS[BT.S4 - 1])


def test_stage3_band_is_read_from_the_live_classifier(BT, monkeypatch):
    import inspect as _inspect
    assert 0 < BT.stage3_band() < 1
    monkeypatch.setattr(BT, "_STAGE3_BAND", None)
    monkeypatch.setattr(_inspect, "getsource", lambda f: "def classify(df):\n    return None\n")
    with pytest.raises(RuntimeError):
        BT.stage3_band()                                # negative: never a guessed band


def test_stage_path_is_unknown_before_min_bars(BT):
    path = BT.stage_path(_synth(list(np.linspace(50, 150, 230))))
    assert all(p is None for p in path[:BT.params()["min_bars"] - 1])
    assert path[BT.params()["min_bars"] - 1] is not None


def test_volume_only_stage_3_is_never_from_stage_3_or_4(BT, monkeypatch):
    """A Stage 2 stack marked 3 on volume alone: the geometric path keeps it 2, and a name in that state now is
    counted `volume_only_s3`, never listed (BT §2.4, §2.5)."""
    from sepa import volume
    df = _synth(_dip3())
    real = volume.analyze

    def distributing(d):
        out = dict(real(d) or {})
        out["accumulation_strength"] = "distributing"
        return out
    monkeypatch.setattr(volume, "analyze", distributing)
    r = BT.read(_frame_closed(df), {"symbol": "SYN"})
    assert (r["state"], r["skip"]) == ("none", "volume_only_s3")
    path = BT.stage_path(df)
    assert path[-1] == 2                                # geometry: Stage 2
    assert BT._last_broken([2] * 10 + [2], 10) is None


# ═════════════════════════════════════ sections: synthetics and negatives ═════════════════════════════════════════
def test_fresh_fall_under_a_rising_200_lands_in_3a_with_the_tag_never_3b(BT):
    df = _synth(_fresh_fall())
    F = BT.facts(_frame_closed(df), {"symbol": "SYN"})
    assert F["m2"]["dir20"] == "rising" and F["m2"]["dir21"] == "rising"
    c = df["close"].astype(float)
    m200, m150 = c.rolling(200).mean(), c.rolling(150).mean()
    assert float(c.iloc[-2]) < 0.9 * float(m200.iloc[-2]) and float(m150.iloc[-2]) > float(m200.iloc[-2])
    r = BT.read(_frame_closed(df), {"symbol": "SYN"})
    assert r["section"] == "3a" and "150 still above 200" in r["tags"]
    assert r["facts"]["stage"]["before_reclaim"]["value"] == 1           # stage.py's "Stage 1 Basing"
    assert r["facts"]["stage"]["last_broken"]["value"] is None


def test_out_of_stage_2_three_sessions_and_back_is_section_4(BT):
    r = BT.read(_frame_closed(_synth(_dip3())), {"symbol": "SYN", "scan_row": {"symbol": "SYN", "rs_rank": 90,
                                                                                "stage_turn": None}})
    assert r["section"] == "4"
    assert r["facts"]["stage"]["now"]["value"] == 2
    assert r["facts"]["stage"]["before_reclaim"]["value"] == 3
    assert r["facts"]["stage"]["in_new_stage2"]["value"] is False          # copied from the scan row


def test_a_name_that_never_left_stage_2_is_stage2_steady(BT):
    r = BT.read(_frame_closed(_synth(list(np.linspace(50, 150, 300)))), {"symbol": "SYN"})
    assert (r["state"], r["skip"]) == ("none", "stage2_steady")


def test_a_35_dip_while_stage_2_held_is_stage2_steady(BT):
    """Under the 35 but above the 50 for two sessions, then back: the prior session was still Stage 2."""
    c = list(np.linspace(50, 150, 300))
    c = c[:-3] + [c[-4] * 0.952, c[-4] * 0.953, c[-1]]
    df = _synth(c)
    F = BT.facts(_frame_closed(df), {"symbol": "SYN"})
    assert F["rc"][35]["current"] == len(df) - 1                 # a 35-day reclaim today
    assert BT.stage_path(df)[-2] == 2
    assert BT.read(_frame_closed(df), {"symbol": "SYN"})["skip"] == "stage2_steady"


def test_a_falling_200_by_either_read_never_reaches_2_or_3_when_under_it(BT, SB):
    """Section 1 fires if EITHER the 20- or the code's 21-session read says falling."""
    cl = _closed("CALY", SB)
    F = BT.facts(cl, {"symbol": "CALY"})
    for d20, d21 in (("falling", "rising"), ("rising", "falling"), ("falling", "falling")):
        F2 = dict(F, m2=dict(F["m2"], dir20=d20, dir21=d21, under_now=True, falling=True))
        for L in BT.params()["l_chips"] + (10_000,):
            assert BT.classify(F2, 5, L)["section"] == "1"


def test_ma200_falling_is_the_or_of_both_reads(BT):
    """A series whose 200-day dipped over the last session only: the 21-session read says rising, a 1-session
    read says falling; `falling` must be True."""
    from sepa.short_term import rules
    c = list(np.linspace(50, 150, 300)) + [10.0]
    df = _synth(c)
    with rules.patched("SST-BT", "ma200_fall_sessions", 1):
        m2 = BT._ma200(df, BT.params())
    assert (m2["dir20"], m2["dir21"], m2["falling"]) == ("falling", "rising", True)


def test_a_close_above_a_falling_200_keeps_its_section_with_the_tag(BT, SB):
    cl = _closed("PTEN", SB)
    F = BT.facts(cl, {"symbol": "PTEN"})
    F2 = dict(F, m2=dict(F["m2"], dir20="falling", falling=True, under_now=False))
    c = BT.classify(F2, 5, 20)
    assert c["section"] == "2" and "200-day still falling" in c["tags"]


def test_still_stage_3_is_tagged(BT, SB):
    F = BT.facts(_closed("PTEN", SB), {"symbol": "PTEN"})
    F2 = dict(F, now=(3, False))
    c = BT.classify(F2, 5, 20)
    assert c["section"] == "2" and "still Stage 3" in c["tags"]


def test_prior_close_equal_to_the_average_is_at_or_below_and_last_equal_is_not_a_reclaim(BT):
    flat = [100.0] * 10
    rc = BT.reclaim_read(_synth(flat + [101.0]), 5)
    assert rc["current"] == 10 and rc["above"][9] is False                # prior close == average → at or below
    rc2 = BT.reclaim_read(_synth(flat), 5)
    assert rc2["current"] is None and rc2["current_reason"] == "not_above"   # last close == average → not above


def test_equal_at_four_decimals_counts_as_not_above(BT):
    assert BT._above(100.00004, 100.0, 4) is False
    assert BT._above(100.0001, 100.0, 4) is True
    assert BT._above(None, 100.0, 4) is None


def test_a_reclaim_lost_today_is_not_listed(BT, SB):
    df = _closed("CALY", SB)["closed"]
    lost = FX.append_flat(df, 1)
    lost.iloc[-1, lost.columns.get_loc("close")] = 16.9                      # back under the 35-day (17.0154)
    lost.iloc[-1, lost.columns.get_loc("low")] = 16.9
    r = BT.read(_frame_closed(lost), {"symbol": "CALY"})
    assert r["skip"] == "no_recent_reclaim" and r["state"] == "none"


def test_held_and_retests_are_counts_not_verdicts(BT):
    c = [100.0] * 10 + [101.0, 102.0, 103.0, 104.0]
    df = _synth(c, low_pad=0.0)
    df.iloc[12, df.columns.get_loc("low")] = 100.0                           # touches the 5-day average, closes above
    rc = BT.reclaim_read(df, 5)
    assert rc["held"] == 4 and rc["retests"] == 1 and rc["retest_last"] == 12


def test_upcrosses_count_only_the_window(BT):
    from sepa.short_term import rules
    c = ([100.0] * 5 + [99.0] * 3 + [102.0] * 2) * 8
    with rules.patched("SST-BT", "upcross_window_sessions", 20):
        rc = BT.reclaim_read(_synth(c), 5)
    assert 0 < len(rc["upcrosses"]) <= 2


# ═════════════════════════════════════ bars and time ═════════════════════════════════════════════════════════════
def test_prior_close_basis_by_stamp_hour(BT):
    c = list(np.linspace(50, 150, 300)) + [140.0, 139.0, 138.0, 151.0]
    for hour, want in ((0, "not_provable"), (4, "full_fetch"), (2, "full_fetch"), (5, "full_fetch"),
                       (13, "not_provable")):
        df = _synth(c)
        idx = list(df.index)
        idx[-2] = idx[-2].replace(hour=hour)
        df.index = pd.DatetimeIndex(idx)
        r = BT.read(_frame_closed(df), {"symbol": "SYN"})
        assert r["facts"]["reclaim"]["50"]["prior_close_basis"]["value"] == want, hour
        assert r["facts"]["last_close_basis"]["value"] == "written_after_close"   # the last bar proven either way


def test_partial_bar_changes_nothing_and_the_half_day_close_rule(BT, SB):
    """A 12-24 bar cached before 13:00 + settle is partial: it leaves the frame, and any value it has changes
    nothing. Cached after close + settle it is closed."""
    from mcp_rs import bars_ro
    m = FX.meta("PTEN")
    close_at = bars_ro.close_epoch(FX.AS_OF) + bars_ro.settle_sec()
    early = SB.closed({"frame": m["frame"], "cached_at": close_at - 1})
    late = SB.closed({"frame": m["frame"], "cached_at": close_at + 1})
    noon = SB.closed({"frame": m["frame"], "cached_at": FX.epoch_et(FX.AS_OF, 12, 59)})
    assert early["partial"] is not None and noon["partial"] is not None and late["partial"] is None
    assert late["as_of"] == FX.AS_OF and early["as_of"] == date(2026, 12, 23)
    ref = BT.read(SB.closed(m, as_of=date(2026, 12, 23)), {"symbol": "PTEN", "session": date(2026, 12, 23)})
    f2 = m["frame"].copy()
    f2.iloc[-1, f2.columns.get_loc("close")] = 1.0
    f2.iloc[-1, f2.columns.get_loc("low")] = 1.0
    moved = BT.read(SB.closed({"frame": f2, "cached_at": close_at - 1}), {"symbol": "PTEN",
                                                                          "session": date(2026, 12, 23)})
    for r in (moved, BT.read(early, {"symbol": "PTEN", "session": date(2026, 12, 23)})):
        assert r["section"] == ref["section"] and r["anchor"] == ref["anchor"] and r["as_of"] == "2026-12-23"
        assert r["facts"]["stage"] == ref["facts"]["stage"]


def test_no_look_ahead_adding_later_bars_changes_nothing(BT, SB):
    m = FX.meta("PTEN")
    cut = date(2026, 12, 18)
    ref = BT.read(SB.closed(m, as_of=cut), {"symbol": "PTEN"})
    more = {"frame": FX.append_flat(m["frame"], 3), "cached_at": m["cached_at"]}
    again = BT.read(SB.closed(more, as_of=cut), {"symbol": "PTEN"})
    assert again == ref


def test_stale_last_bar_is_counted_not_listed(BT, SB):
    r = BT.read(SB.closed(FX.meta("CALY"), as_of=date(2026, 12, 22)), {"symbol": "CALY", "session": FX.AS_OF})
    assert (r["state"], r["skip"]) == ("unreadable", "stale")


def test_short_history_is_unreadable(BT):
    r = BT.read(_frame_closed(_synth(list(np.linspace(50, 150, 220)))), {"symbol": "SYN"})
    assert (r["state"], r["skip"]) == ("unreadable", "short_history")


def test_no_bars_and_bad_history_are_unreadable(BT):
    for cl in (None, {}, {"closed": None, "reason": "this price history was marked bad"},
               {"closed": _synth([1.0])[:0]}):
        r = BT.read(cl, {"symbol": "X"})
        assert (r["state"], r["skip"]) == ("unreadable", "no_bars")


def test_a_bad_bar_is_unreadable(BT):
    df = _synth(list(np.linspace(50, 150, 300)))
    df.iloc[100, df.columns.get_loc("close")] = float("nan")
    assert BT.read(_frame_closed(df), {"symbol": "X"})["skip"] == "bad_bars"
    df2 = _synth(list(np.linspace(50, 150, 300)))
    df2.iloc[100, df2.columns.get_loc("low")] = 0.0
    assert BT.read(_frame_closed(df2), {"symbol": "X"})["skip"] == "bad_bars"


def test_a_split_jump_is_not_listed(BT):
    c = [x * 10 for x in np.linspace(50, 150, 200)] + list(np.linspace(150, 160, 60)) + [140.0, 152.0]
    r = BT.read(_frame_closed(_synth(c)), {"symbol": "X"})
    assert (r["state"], r["skip"]) == ("unreadable", "split_suspect")


def test_unknown_200_day_is_unreadable_never_a_section(BT):
    from sepa.short_term import rules
    with rules.patched("SST-BT", "min_bars", 150):
        r = BT.read(_frame_closed(_synth(list(np.linspace(150, 50, 190)) + [60.0])), {"symbol": "X"})
    assert (r["state"], r["skip"]) == ("unreadable", "ma200_unknown")


def test_etf_is_left_out_and_no_row_is_type_unknown(BT, SB):
    r = BT.read(_closed("ONDS", SB), {"symbol": "ONDS", "scan_row": {"symbol": "ONDS", "is_etf": True}})
    assert (r["state"], r["skip"]) == ("none", "etf")
    r2 = BT.read(_closed("ONDS", SB), {"symbol": "ONDS", "scan_row": None})
    assert r2["section"] == "1" and "type unknown" in r2["tags"]


def test_half_day_volume_is_null_and_zero_volume_is_null(BT):
    df = _synth([100.0] * 60 + [101.0], volume=1e6)
    df.index = pd.DatetimeIndex(list(df.index[:-1]) + [pd.Timestamp("2026-11-27 05:00")])
    assert BT.rel_volume(df, len(df) - 1)["reason"] == "half_day"
    df2 = _synth([100.0] * 60 + [101.0])
    df2.iloc[-1, df2.columns.get_loc("volume")] = 0.0
    v = BT.rel_volume(df2, len(df2) - 1)
    assert v["value"] is None and v["reason"] == "zero_volume"
    df3 = _synth([100.0] * 60 + [101.0])
    df3.iloc[-1, df3.columns.get_loc("volume")] = 3e6
    assert BT.rel_volume(df3, len(df3) - 1)["value"] == 3.0                  # its own bar left out of the average


# ═════════════════════════════════════ pool only, words, literals ═════════════════════════════════════════════════
def test_every_row_is_pool_or_a_counted_skip_never_a_buy_state(BT, SB):
    from sepa.short_term import rules
    P = BT.params()
    seen = set()
    for s in FX.names():
        cl = _closed(s, SB)
        for w, x in itertools.product(P["w_chips"], P["l_chips"]):
            r = BT.read(cl, {"symbol": s, "scan_row": _scan_row(s), "W": w, "L": x})
            assert r["state"] in ("pool", "none", "unreadable"), (s, r["state"])
            assert rules.is_legal("SST-BT", r["state"])
            assert r["pivot"] is None and r["stop"] is None and r["cross"] is None
            assert r["rule"] == rules.ref("SST-BT")
            seen.add(r["state"])
    assert "pool" in seen and "none" in seen
    for bad in ("watch", "ready", "buy_ready", "forming"):
        assert not rules.is_legal("SST-BT", bad)


def _row_texts(r):
    out = [r.get("sub") or "", r.get("which") or "", r.get("title") or "", r.get("text") or ""]
    out += list(r.get("tags") or []) + list(r.get("reasons") or [])
    return out


def test_no_buy_entry_or_setup_on_a_row_except_the_fixed_text(BT, SB):
    for s in FX.names():
        r = BT.read(_closed(s, SB), {"symbol": s, "scan_row": _scan_row(s)})
        for t in _row_texts(r):
            low = t.replace(FIXED_OK, "").lower()
            for w in WORDS_BANNED_ON_ROWS:
                assert w not in low, (s, t)


def test_fixed_words(BT):
    assert BT.NOT_A_SETUP == "A reclaim is not a setup. It needs a pivot and a stop."
    assert "our experimental metric, not a Minervini rule" in BT.OURS_35
    assert BT.SECTION_TEXT["1"] == "Under a falling 200-day average. Not a SEPA buy."
    assert BT.SECTION_ORDER == ("1", "2", "3a", "3b", "4")


def test_never_the_b_word():
    for p in BT_FILES + [BACKEND.parent / "docs" / "sepa" / "broken_trend_recovery.md"]:
        assert "bounce" not in p.read_text().lower(), p


def _literals(src: str) -> list:
    out = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            if node.value not in (0, 1, 100):
                out.append((node.lineno, node.value))
    return out


def test_the_engine_holds_no_rule_number():
    """Spec §4: a numeric literal other than 0, 1 or 100 in broken_trend.py fails (also in test_sst_core)."""
    assert _literals((BACKEND / "sepa" / "broken_trend.py").read_text()) == []


def test_reads_every_number_through_rules_param(BT):
    from sepa.short_term import rules
    P = BT.params()
    assert P["fast"] == rules.param("SST-BT", "ma_fast_sessions")
    assert P["min_bars"] == rules.param("SST-BT", "min_bars")
    assert P["rs_min"] == rules.param("SST-F3", "rs_min")
    assert P["liq_min"] == rules.param("SST-F5", "min_dollar_vol")
    assert rules.param_meta("SST-BT", "ma_fast_sessions")["label"] == "UNMEASURED"   # the 35-day is ours


# ═════════════════════════════════════ isolation ══════════════════════════════════════════════════════════════════
FORBIDDEN_NAMES = ("load_prices", "trade_plan", "stage_transitions")


def test_never_imports_the_forbidden_modules_or_names():
    for p in BT_FILES:
        tree = ast.parse(p.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                assert not mod.startswith("setups"), (p, mod)
                assert "trade_plan" not in mod and "stage_transitions" not in mod, (p, mod)
                assert not any(a.name in FORBIDDEN_NAMES for a in node.names), (p, mod)
                assert not (mod == "sepa" and any(a.name == "scanner" for a in node.names)), p
            if isinstance(node, ast.Import):
                assert not any(a.name.startswith(("setups", "sepa.scanner", "trading", "push")) for a in node.names)
            if isinstance(node, ast.Attribute):
                assert node.attr not in FORBIDDEN_NAMES, (p, node.attr)


def test_no_trading_push_or_scanner_module_imports_broken_trend():
    files = sorted((BACKEND / "trading").rglob("*.py")) + sorted((BACKEND / "push").rglob("*.py")) + [
        BACKEND / "sepa" / "scanner.py"]
    files = [f for f in files if f.exists()]
    assert len(files) > 5
    bad = [str(f) for f in files if "broken_trend" in f.read_text(errors="replace")]
    assert not bad


@pytest.fixture()
def no_io(monkeypatch):
    """Network, Mongo writes, file writes and the fetching price path all raise."""
    def boom(*a, **k):
        raise AssertionError("I/O attempted")
    monkeypatch.setattr(socket.socket, "connect", boom)
    from pymongo.collection import Collection
    for name in ("insert_one", "insert_many", "update_one", "update_many", "replace_one", "delete_one",
                 "delete_many", "find_one_and_update", "bulk_write", "find", "find_one"):
        monkeypatch.setattr(Collection, name, boom)
    real_open = builtins.open

    def ro_open(file, mode="r", *a, **k):
        if any(m in str(mode) for m in ("w", "a", "x", "+")):
            raise AssertionError(f"file write attempted: {file}")
        return real_open(file, mode, *a, **k)
    monkeypatch.setattr(builtins, "open", ro_open)
    from sepa import prices
    monkeypatch.setattr(prices, "load_prices", boom)
    from analysis import trade_plan
    for n in dir(trade_plan):
        if callable(getattr(trade_plan, n)) and not n.startswith("_"):
            monkeypatch.setattr(trade_plan, n, boom, raising=False)


def _scan(names):
    rows = []
    for s in names:
        r = _scan_row(s)
        if r is not None:
            rows.append(r)
    return {"generated_at": 1798146082, "all_results": rows,
            "permanent_failures": [{"symbol": s, "error": "insufficient history (80 bars < 220)", "skipped": True}
                                   for s in names if _scan_row(s) is None]}


def _gathered():
    return {"next": {"PTEN": {"date": "2027-01-02", "days_to": 2, "when": "bmo"}},
            "last": {"PTEN": {"date": "2026-10-20", "when": "amc"}},
            "dilution": {"PTEN": {"shares_yoy": {"pct": -3.2, "reason": None, "period": "2026Q3"}}},
            "errors": {}}


def test_section_builds_with_every_io_path_raising(CX, no_io):
    names = FX.names()
    metas = {s: FX.meta(s) for s in names}
    out = CX.section(metas, _scan(names), session=FX.AS_OF, gathered=_gathered(), etf_list=["SPY"])
    assert out["scanned"] == len(names) - 1 and out["etf"] == 1                # SPY has no row: static ETF list
    assert sum(out["counts"].values()) == out["scanned"]
    assert out["listed"] == len(out["rows"]) == sum(out["counts"][k] for k in ("1", "2", "3a", "3b", "4"))
    assert {r["state"] for r in out["rows"]} == {"pool"}


def test_section_rows_are_ordered_by_section_then_latest_reclaim_then_symbol(CX):
    names = FX.names()
    out = CX.section({s: FX.meta(s) for s in names}, _scan(names), session=FX.AS_OF, gathered=_gathered(),
                     etf_list=["SPY"])
    keys = [CX._sort_key(r) for r in out["rows"]]
    assert keys == sorted(keys)
    secs = [r["section"] for r in out["rows"]]
    assert secs == sorted(secs, key=("1", "2", "3a", "3b", "4").index)


def test_universe_is_the_scan_rows_plus_its_skipped_names(CX):
    scan = {"all_results": [{"symbol": "AAA", "is_etf": False}, {"symbol": "XLK", "is_etf": True},
                            {"symbol": "aaa"}],
            "permanent_failures": [{"symbol": "BBB", "error": "insufficient history"},
                                   {"symbol": "SPY", "error": "benchmark ETF — excluded from scan by design"},
                                   {"symbol": "AAA", "error": "dup"}]}
    before = json.dumps(scan, sort_keys=True)
    U = CX.universe(scan, etf_list=["SPY", "XLK"])
    assert U["symbols"] == ["AAA", "BBB"] and sorted(U["etf"]) == ["SPY", "XLK"]
    assert U["skipped"] == {"BBB": "insufficient history", "SPY": "benchmark ETF — excluded from scan by design"}
    assert json.dumps(scan, sort_keys=True) == before                            # never mutated


def test_no_scan_and_empty_price_read_are_errors_never_zero_names(CX):
    with pytest.raises(CX.BrokenTrendUnavailable):
        CX.section({"CALY": FX.meta("CALY")}, None)
    with pytest.raises(CX.BrokenTrendUnavailable):
        CX.section({}, _scan(["CALY", "PTEN"]))
    empty = CX.section({}, {"all_results": [], "permanent_failures": []})
    assert empty["scanned"] == 0 and empty["rows"] == []


def test_a_name_missing_from_the_cache_is_counted_no_bars(CX):
    out = CX.section({"CALY": FX.meta("CALY")}, _scan(["CALY", "PTEN"]), session=FX.AS_OF, gathered=_gathered())
    assert out["counts"]["no_bars"] == 1 and out["scanned"] == 2
    assert sum(out["counts"].values()) == 2


def test_a_name_under_the_liquidity_floor_is_served_with_its_label(CX):
    from sepa.short_term import rules
    with rules.patched("SST-F5", "min_dollar_vol", 10 ** 12):
        out = CX.section({"PTEN": FX.meta("PTEN")}, _scan(["PTEN"]), session=FX.AS_OF, gathered=_gathered())
    r = out["rows"][0]
    assert r["section"] == "2"
    assert r["facts"]["liquidity"]["liquid"]["value"] is False
    assert r["facts"]["liquidity"]["avg_dollar_vol"]["value"] > 0


def test_a_skipped_name_without_a_scan_row_is_read_and_tagged(CX):
    scan = {"all_results": [], "permanent_failures": [{"symbol": "ONDS", "error": "below institutional floor"}]}
    out = CX.section({"ONDS": FX.meta("ONDS")}, scan, session=FX.AS_OF, gathered=_gathered(), etf_list=[])
    r = out["rows"][0]
    assert r["section"] == "1" and "type unknown" in r["tags"]
    assert r["facts"]["template"]["rs"]["reason"] == "not_in_latest_scan"


def test_context_fields_with_data(CX):
    f = CX.fields("PTEN", _gathered(), "2026-12-24")
    assert f["earnings"]["next"]["value"]["date"] == "2027-01-02"
    assert f["earnings"]["in_blackout"]["value"] is True                         # 2 days ≤ the 3-day blackout
    assert f["earnings"]["last_report"]["value"]["date"] == "2026-10-20"
    assert f["dilution"]["shares_yoy_pct"]["value"] == -3.2


def test_missing_context_gives_a_reason_never_zero_or_none(CX):
    for g in (_gathered(), {"next": None, "last": None, "dilution": None, "errors": {}}, None):
        f = CX.fields("ZZZ", g, "2026-12-24")
        leaves = [f["earnings"]["next"], f["earnings"]["last_report"], f["earnings"]["in_blackout"],
                  f["catalyst"], f["dilution"]["shares_yoy_pct"], f["sector_rs"]["5"], f["sector_rs"]["20"]]
        for leaf in leaves:
            assert leaf["value"] is None and leaf["reason"], leaf
            assert leaf["reason"] not in ("none", "0", "no dilution", "no earnings")
    f = CX.fields("ZZZ", _gathered(), "2026-12-24")
    assert f["earnings"]["next"]["reason"] == "none_on_file_within_30_days"
    assert f["dilution"]["shares_yoy_pct"]["reason"] == "not_covered"
    assert f["sector_rs"]["5"]["reason"] == "engine_not_landed"                  # never a QQQ fallback
    assert f["catalyst"]["reason"] == "not_covered"


def test_dilution_refusal_reason_is_passed_through(CX):
    g = {"next": {}, "last": {}, "dilution": {"X": {"shares_yoy": {"pct": None, "reason": "split_in_window"}}}}
    assert CX.fields("X", g, None)["dilution"]["shares_yoy_pct"]["reason"] == "split_in_window"


def test_gather_records_a_failed_store_as_a_reason(CX):
    def down(*a):
        raise ConnectionError("x")
    g = CX.gather(["PTEN"], next_reader=down, last_reader=lambda s: {"PTEN": {"date": "2026-10-20"}},
                  dilution_reader=down)
    assert g["next"] is None and g["dilution"] is None and g["last"]["PTEN"]["date"] == "2026-10-20"
    assert set(g["errors"]) == {"next", "dilution"}
    f = CX.fields("PTEN", g, None)
    assert f["earnings"]["next"]["reason"] == "store_unavailable"


def test_section_header_counts_add_up_and_carry_the_rules(CX):
    from sepa.short_term import rules
    names = ["CALY", "COMP", "PTEN", "EXEL", "ONDS"]
    out = CX.section({s: FX.meta(s) for s in names}, _scan(names), session=FX.AS_OF, gathered=_gathered())
    assert out["counts"]["3b"] == 2 and out["counts"]["2"] == 1 and out["counts"]["1"] == 1
    assert out["counts"]["no_recent_reclaim"] == 1
    assert out["header"]["scanned"] == 5 and out["header"]["listed"] == 4
    assert out["header"]["skipped_by_reason"] == {"no_recent_reclaim": 1}
    assert out["rules_sha"] == rules.sha() and out["rule"] == rules.ref("SST-BT")
    assert out["not_a_setup"] == "A reclaim is not a setup. It needs a pivot and a stop."
    json.dumps(out, allow_nan=False)                                             # NaN never reaches a reply
