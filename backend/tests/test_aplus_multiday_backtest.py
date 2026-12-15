"""Pure-function tests for scripts/aplus_multiday_backtest.py (hermetic: no network, no Mongo, no cache).

Negative cases included: a missing feature never passes a rule, a scale-broken row leaves the scoring set, a bar that
touches stop and target is a loss, the fill minute's high never wins, "loses less than BASE" is not an edge, under 30
trades / 8 dates is TOO SMALL, an edited prereg refuses.
"""
import hashlib
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from scripts import aplus_multiday_backtest as B

UTC = timezone.utc
RULE = {r["key"]: r for r in B.RULES}


def _row(**kw):
    base = {"cohort": "G", "split_unchecked": "False", "close_d1": "2.0", "base_px": "2.2", "uid": "u", "D": "2026-12-01",
            "symbol": "AAA"}
    base.update({k: str(v) for k, v in kw.items()})
    return base


# ── the frozen rules ──
def test_rule_cuts_are_inclusive_and_missing_feature_fails():
    liq = RULE["G-LIQ1"]["pred"]
    assert liq(_row(px_t=1.0)) and not liq(_row(px_t=0.9999))
    assert not liq(_row(px_t=""))                                   # missing → never passes
    inp = RULE["G-INPLAY"]["pred"]
    assert inp(_row(gap_pct=5.0, chg_at_t=10.0))
    assert not inp(_row(gap_pct=4.99, chg_at_t=50))
    assert not inp(_row(gap_pct=10, chg_at_t="nan"))
    ncl = RULE["S-NOCLIMAX"]["pred"]
    assert ncl(_row(clv_d1=0.6, gap_pct=0.01)) and not ncl(_row(clv_d1=0.6, gap_pct=0.0))   # gap strictly > 0
    four = RULE["G-INPLAY-LIQ"]["pred"]
    assert not four(_row(gap_pct=6, chg_at_t=12, px_t=0.8))


def test_eight_rules_frozen_in_prereg_order():
    assert [r["key"] for r in B.RULES] == ["G-LIQ1", "G-LIQ050", "G-INPLAY", "G-INPLAY-LIQ", "S-INPLAY", "S-NOCLIMAX",
                                          "G-NOCARRY", "S-NOCARRY"]
    assert RULE["G-LIQ1"]["exit"] == "net_a" and RULE["S-INPLAY"]["exit"] == "net_b"


# ── scoring set ──
def test_scale_clean_drops_split_unchecked_and_scale_breaks():
    assert B.scale_clean(_row())
    assert not B.scale_clean(_row(split_unchecked="True"))
    assert not B.scale_clean(_row(base_px=7.0))                     # ratio 3.5 > 3
    assert not B.scale_clean(_row(base_px=0.9))                     # ratio 0.45 < 0.5
    assert not B.scale_clean(_row(close_d1=""))
    assert not B.scale_clean(_row(cohort="S", raw_over_cache=2.5))
    assert not B.scale_clean(_row(cohort="S", raw_over_cache=""))
    assert B.scale_clean(_row(cohort="S", raw_over_cache=1.0))


# ── the GG walk transplanted to the twin ──
def _bars(spec, t0=datetime(2026, 12, 1, 15, 0, tzinfo=UTC)):
    return [(t0 + timedelta(minutes=i), o, h, lo, c, 1000.0, "rth") for i, (o, h, lo, c) in enumerate(spec)]


def test_twin_walk_stop_on_fill_minute_and_both_in_one_bar_is_loss():
    t0 = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
    end = t0 + timedelta(hours=2)
    w = B.twin_walk(_bars([(10, 10.1, 8.9, 9.5)]), t0, end, 10.0, 10.0)          # stop 9.0 touched on the fill minute
    assert w == {"outcome": "loss", "x": 9.0}
    w = B.twin_walk(_bars([(10, 10, 10, 10), (10, 11.5, 8.5, 10)]), t0, end, 10.0, 10.0)
    assert w["outcome"] == "loss"                                    # a bar with both = loss


def test_twin_walk_fill_minute_high_never_wins_and_close_mark():
    t0 = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
    end = t0 + timedelta(hours=2)
    w = B.twin_walk(_bars([(10, 12, 9.5, 10), (10, 10.5, 9.6, 10.2)]), t0, end, 10.0, 10.0)
    assert w == {"outcome": "open", "x": 10.2}
    w = B.twin_walk(_bars([(10, 10, 9.5, 10), (10, 11.0, 9.6, 10.9)]), t0, end, 10.0, 10.0)
    assert w == {"outcome": "win", "x": 11.0}
    assert B.twin_walk([], t0, end, 10.0, 10.0) is None
    assert B.twin_walk(_bars([(10, 10, 10, 10)]), t0, end, 10.0, 0) is None      # no R → no walk


def test_gg_same_exit_px_matches_grade_kinds():
    assert B.gg_same_exit_px({"entry": "filled", "outcome": "win", "target_px": 1.2}, 1.0, 0.9) == 1.2
    assert B.gg_same_exit_px({"entry": "filled", "outcome": "loss"}, 1.0, 0.9) == 0.9
    assert B.gg_same_exit_px({"entry": "filled", "outcome": "open", "close_pct": 5.0}, 2.0, 1.8) == pytest.approx(2.1)
    assert B.gg_same_exit_px({"entry": "no_entry"}, 1.0, 0.9) is None


# ── statistics ──
def test_boot_mean_is_reproducible_and_brackets_the_mean():
    v = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
    c = np.array(["a", "a", "b", "c", "d", "e"])
    b1, b2 = B.boot_mean(v, c, draws=2000), B.boot_mean(v, c, draws=2000)
    assert np.array_equal(b1, b2)
    lo, hi = np.percentile(b1, [2.5, 97.5])
    assert lo < v.mean() < hi
    assert B.boot_mean(v, np.array(["a"] * 6), draws=10).size == 0        # one cluster → no CI


def test_prand_demeaned_zero_when_rule_takes_every_trade_of_its_dates():
    bv = np.array([1.0, -3.0, 5.0, 7.0])
    bd = np.array(["d1", "d1", "d2", "d2"])
    dm = B.prand_demeaned(bv, bd, bv, bd)
    assert dm.mean() == pytest.approx(0.0)
    dm2 = B.prand_demeaned(np.array([1.0]), np.array(["d1"]), bv, bd)
    assert dm2[0] == pytest.approx(2.0)                              # 1 − mean(1, −3)


def test_prand_worlds_take_same_count_per_date_and_match_expectation():
    pools = {"d1": np.array([0.0, 10.0]), "d2": np.array([4.0, 4.0, 4.0])}
    w = B.prand_worlds({"d1": 1, "d2": 2}, pools, worlds=4000)
    assert np.all(np.isin(np.round(w * 3, 6), [8.0, 18.0]))           # (0|10 + 4 + 4) / 3
    assert w.mean() == pytest.approx((5 + 8) / 3, abs=0.15)


def test_holm_is_step_down_and_monotone():
    h = B.holm([0.01, 0.04, 0.03, 0.5])
    assert h[0] == pytest.approx(0.04) and h[2] == pytest.approx(0.09) and h[1] == pytest.approx(0.09)
    assert h[3] == pytest.approx(0.5)


def test_max_dd():
    assert B.max_dd([5, -3, -4, 2]) == pytest.approx(-7)
    assert B.max_dd([]) is None


# ── words ──
def _arm(n=40, dates=10, mean=1.0, median=0.5, ci=(0.2, 2.0)):
    return {"n": n, "dates": dates, "mean": mean, "median": median, "ci_date": list(ci)}


def test_too_small_on_trades_or_dates():
    pr = {"diff": 3.0, "ci_date": [1.0, 5.0]}
    assert B.word_filter(_arm(n=29), pr, {"diff": 1}, 0.001, 5, "G") == "TOO SMALL"
    assert B.word_filter(_arm(dates=7), pr, {"diff": 1}, 0.001, 5, "G") == "TOO SMALL"


def test_edge_needs_every_leg_and_losing_less_is_not_an_edge():
    pr = {"diff": 3.0, "ci_date": [1.0, 5.0]}
    assert B.word_filter(_arm(), pr, {"diff": 1.0}, 0.001, 5, "G") == "EDGE"
    assert B.word_filter(_arm(), pr, {"diff": 1.0}, 0.2, 5, "G") != "EDGE"                    # Holm fails
    assert B.word_filter(_arm(), pr, {"diff": -1.0}, 0.001, 5, "G") != "EDGE"                 # loses to the twin
    assert B.word_filter(_arm(), pr, None, 0.001, 5, "S") == "EDGE"                           # S has no twin leg
    loses_less = _arm(mean=-0.5, median=-0.2, ci=(-1.5, 0.4))
    assert B.word_filter(loses_less, pr, {"diff": 1.0}, 0.001, 5, "G") == "NOT SHOWN"
    assert B.word_filter(_arm(median=-0.1), pr, {"diff": 1.0}, 0.001, 5, "G") != "EDGE"       # median must be > 0


def test_inverted_and_null_words():
    assert B.word_filter(_arm(), {"diff": -3.0, "ci_date": [-5.0, -1.0]}, None, 0.5, 5, "S") == "INVERTED"
    assert B.word_filter(_arm(), {"diff": 0.5, "ci_date": [-2.0, 3.0]}, None, 0.5, 5, "S") == "NULL"
    assert B.word_filter(_arm(), {"diff": 2.0, "ci_date": [-2.0, 3.0]}, None, 0.5, 5, "S") == "NOT SHOWN"


def test_carry_words():
    c = {"n": 50, "dates": 12, "mean": 2.0, "median": 1.0, "ci_date": [0.5, 3.0], "mean_drop_top2": 1.0,
         "median_drop_top2": 0.5, "base_exit_sd": 10.0}
    assert B.word_carry(c, 0.01) == "CARRY PAYS"
    assert B.word_carry(dict(c, mean_drop_top2=-0.5), 0.01) != "CARRY PAYS"        # dies without the top-2 names
    assert B.word_carry(dict(c, mean=-5.0, median=-4.0, ci_date=[-8.0, -2.0]), 0.01) == "INVERTED"
    assert B.word_carry(dict(c, n=20), 0.01) == "TOO SMALL"


def test_four_word_mapping():
    assert B.four_word("EDGE", "filter", 1, 1) == "EDGE"
    assert B.four_word("TOO SMALL", "filter", 1, 1) == "TOO_SMALL"
    assert B.four_word("NOT SHOWN", "filter", 1.0, 0.5) == "LEAN"
    assert B.four_word("NOT SHOWN", "filter", -1.0, 0.5) == "NULL"                  # losing less is not a lean
    assert B.four_word("INVERTED", "carry", -3, None) == "NULL"


# ── freeze ──
def test_freeze_refuses_an_edited_prereg(tmp_path):
    (tmp_path / "prereg.md").write_text("edited")
    (tmp_path / "prereg.sha256").write_text(f"{hashlib.sha256(b'edited').hexdigest()}  prereg.md\n")
    with pytest.raises(B.Refused):
        B.check_freeze(tmp_path, tmp_path, None)


def test_freeze_refuses_without_sha_file(tmp_path):
    with pytest.raises(B.Refused):
        B.check_freeze(tmp_path, tmp_path, None)
