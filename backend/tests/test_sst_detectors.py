"""SEPA Short Term WP-2 Detectors: book Power Play, book Cheats, 5-week / monthly contraction, the three screens and
the cross read (spec sepa_short_term v2.1 §1.2–§1.6, §5.1–§5.3, WP-2).

Negative cases are mandatory (Rule #6): unknown is never a fail, a developing bar never enters a measure, nothing can
look ahead, a pool never becomes a buy state, a stop more than 10% away is never Ready, a light or unknown breakout is
never Buy-ready, a possible split is never Buy-ready, a split cliff is unreadable.

The frozen names prove behaviour; they never chose a number (spec §5.1). Synthetic shapes are built on the app's own
market days (`tests/_sst_fixtures.market_days`).
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

import numpy as np
import pandas as pd
import pytest

from tests import _sst_fixtures as FX
from sepa.short_term import bars as BR
from sepa.short_term import cheat_book as CH
from sepa.short_term import contraction as CT
from sepa.short_term import cross as X
from sepa.short_term import power_play_book as PP
from sepa.short_term import rules as R
from sepa.short_term import screens as SC

RS = FX.scan_rows()
DAYS = FX.market_days(date(2025, 1, 2), date(2027, 12, 31))


# ════════════════════════════════════════════ builders ════════════════════════════════════════════════════════
def _closed(sym: str) -> dict:
    return BR.closed(FX.meta(sym))


def _ctx(sym: str, **kw) -> dict:
    return {"symbol": sym, "rs": RS.get(sym, {}).get("rs"), **kw}


def lin(n: int, a: float, z: float) -> list:
    return list(np.linspace(a, z, n))


def frame_on(days, closes, vols, pad=0.005, highs=None, lows=None) -> pd.DataFrame:
    c = np.array(closes, float)
    idx = pd.DatetimeIndex([datetime.combine(d, time(5)) for d in days], name="date")
    h = c * (1 + pad) if highs is None else np.array(highs, float)
    lo = c * (1 - pad) if lows is None else np.array(lows, float)
    return pd.DataFrame({"open": c, "high": h, "low": lo, "close": c, "volume": np.array(vols, float)}, index=idx)


def frame(closes, vols, pad=0.005, highs=None, lows=None, start=0) -> pd.DataFrame:
    return frame_on(DAYS[start:start + len(closes)], closes, vols, pad, highs, lows)


def add(df: pd.DataFrame, rows) -> pd.DataFrame:
    """Append bars (high, low, close, volume) on the next market days."""
    last = df.index[-1].date()
    days = [d for d in DAYS if d > last][:len(rows)]
    idx = pd.DatetimeIndex([datetime.combine(d, time(5)) for d in days], name="date")
    add_ = pd.DataFrame({"open": [r[2] for r in rows], "high": [r[0] for r in rows], "low": [r[1] for r in rows],
                         "close": [r[2] for r in rows], "volume": [float(r[3]) for r in rows]}, index=idx)
    return pd.concat([df, add_])


# A power play: 200 flat sessions at 20 (1M), a 30-session run to 44 (3M), a 15-session flag 3–4% deep (0.8M).
FLAG = [43.6, 43.2, 42.8, 43.0, 43.3, 43.1, 42.9, 43.2, 43.4, 43.3, 43.1, 43.2, 43.4, 43.5, 43.4]


def pp_base(start=100) -> pd.DataFrame:
    """Starts on market day `start` (default 100: the first added bar lands on 2026-05-20, a full session;
    start=0 puts it on the 2025-12-24 half day)."""
    c = [20.0] * 200 + lin(31, 20.0, 44.0)[1:] + FLAG
    v = [1e6] * 200 + [3e6] * 30 + [0.8e6] * len(FLAG)
    return frame(c, v, start=start)


PP_H = 44.0 * 1.005


def pp_shape(run_n=30, top=40.0, base=20.0, flag_n=15, flag_low_frac=0.95, flat=200, reverse=False,
             flag_level=0.97):
    """Exact (no pad) power play for the boundaries: flat at `base`, a `run_n`-session run ending on `top`, then a
    flat flag at `flag_level` × top with one low at `flag_low_frac` × top."""
    run = lin(run_n + 1, base, top)[1:]
    if reverse:
        run = run[::-1]
    fl = [top * flag_level] * flag_n
    c = [base] * flat + run + fl
    lows = list(c)
    if flag_n:
        lows[-1 - flag_n // 2] = top * flag_low_frac
    v = [1e6] * flat + [3e6] * run_n + [0.8e6] * flag_n
    return frame(c, v, pad=0, highs=c, lows=lows, start=100)


# A mid cheat: a 300-session advance 50 → 100, a 21-session decline to 75, a 2-session rally to 90, an 18-session
# pause around 88–90 with one 3% dip (the second contraction), on half the volume.
PAUSE = [89.5, 89.0, 88.5, 88.0, 87.5, 87.3, 87.6, 88.0, 88.4, 88.8, 89.0, 88.9, 88.8, 88.9, 89.0, 88.9, 88.8, 88.9]


def cheat_base() -> pd.DataFrame:
    up = lin(300, 50, 100)
    dn = lin(21, 100, 75)[1:]
    ra = [80.0, 90.0]
    c = up + dn + ra + PAUSE
    v = [2e6] * (len(up) + len(dn) + len(ra)) + [1e6] * len(PAUSE)
    return frame(c, v)


def cheat_shape(age=40, depth=20.0, pause_hi=None, pause_lo=None, n_up=300, ipo=False):
    """Exact (no pad) base for the cheat boundaries: an advance to 100, a 5-session decline to 100 × (1 − depth),
    a 5-session rally, then a flat pause to the end (high `pause_hi`, low `pause_lo`); the base high is `age`
    sessions old."""
    up = lin(n_up, 50 if not ipo else 20, 100)
    low = 100 * (1 - depth / 100)
    dn = lin(6, 100, low)[1:]
    mid_ = low + (100 - low) * 0.5
    ra = lin(6, low, mid_)[1:]
    k = age - 10
    c = up + dn + ra + [mid_] * k
    h, lo = list(c), list(c)
    if k > 0 and pause_hi is not None:
        h[-k] = pause_hi
    if k > 0 and pause_lo is not None:
        lo[-1] = pause_lo
    v = [2e6] * (len(c) - max(k, 0)) + [1e6] * max(k, 0)
    return frame(c, v, pad=0, highs=h, lows=lo)


def wk_base(widen=False, zero_vol=False) -> pd.DataFrame:
    """5 completed tight weeks (2026-09-14 … 10-16) after a fast run-up; daily pads shrink week by week (or widen)."""
    start, end = date(2026, 9, 14), date(2026, 10, 16)
    pre = [d for d in DAYS if d < start]
    win = [d for d in DAYS if start <= d <= end]
    n_slow = len(pre) - 30
    c_pre = lin(n_slow, 40, 80) + lin(31, 80, 100)[1:]
    v_pre = [2e6] * len(pre)
    pads = [0.015, 0.012, 0.010, 0.006, 0.004]
    if widen:
        pads = pads[::-1]
    c_win, h_win, l_win = [], [], []
    for d in win:
        wkn = (d - start).days // 7
        c_win.append(100.0)
        h_win.append(100 * (1 + pads[wkn]))
        l_win.append(100 * (1 - pads[wkn]))
    pre_df = frame_on(pre, c_pre, v_pre, pad=0.01)
    win_df = frame_on(win, c_win, [1e6] * len(win), highs=h_win, lows=l_win)
    if zero_vol:
        win_df.iloc[3, win_df.columns.get_loc("volume")] = 0.0
    return pd.concat([pre_df, win_df])


WK_P, WK_S = 101.5, 98.5


# ════════════════════════════════════════════ every row is legal ══════════════════════════════════════════════
def _all_rows(closed, ctx):
    return [PP.read(closed, ctx), CH.read(closed, ctx)] + CT.read(closed, ctx) + SC.read(closed, ctx)


@pytest.mark.parametrize("sym", [s for s in FX.names()])
def test_every_frozen_row_is_legal_and_carries_its_ref(sym):
    for r in _all_rows(_closed(sym), _ctx(sym)):
        assert R.is_legal(r["rule"], r["state"]), (sym, r["rule"], r["state"])
        assert r["rule_ref"] == R.ref(r["rule"])
        assert r["state"] in R.STATES


def test_pools_never_take_a_pattern_state():
    seen = set()
    for sym in FX.names():
        for r in SC.read(_closed(sym), _ctx(sym)):
            seen.add(r["state"])
            assert r["state"] in ("pool", "none", "unreadable"), (sym, r)
            assert r["pivot"] is None and r["stop"] is None and r["cross"] is None
    assert "pool" in seen


def test_row_refuses_an_illegal_state():
    for rid in ("SST-S1M", "SST-S5M", "SST-S5W"):
        for st in ("watch", "ready", "buy_ready", "forming"):
            with pytest.raises(ValueError):
                X.row(rid, symbol="X", b=None, state=st)
    with pytest.raises(ValueError):
        X.row("SST-PP", symbol="X", b=None, state="pool")


# ════════════════════════════════════════════ §5.1 named cases ════════════════════════════════════════════════
def test_brze_power_play_is_complete_and_never_buy_ready():
    r = PP.read(_closed("BRZE"), _ctx("BRZE"))
    f = r["facts"]
    assert r["state"] == "ready" and r["cross"]["state"] == "not_crossed", "the filing blocks it, not the pattern"
    assert f["flag_sessions"] == 30 and f["depth_pct"] == pytest.approx(1.35, abs=0.01)
    assert f["gain_pct"] == pytest.approx(108.8, abs=0.05)
    assert f["one_day_max_gain_pct"] == pytest.approx(51.7, abs=0.05) and "+51.7% in one session" in r["tags"]
    assert "Trigger not hit" in r["tags"] and r["state"] != "buy_ready"


def test_bmbl_flag_is_too_long():
    r = PP.read(_closed("BMBL"), _ctx("BMBL"))
    assert r["state"] == "none" and r["sub"] == "flag_too_long"
    assert r["facts"]["flag_sessions"] == 51 and "flag_too_long" in r["reasons"][0]


def test_sgry_current_flag_is_one_session_and_never_ready():
    r = PP.read(_closed("SGRY"), _ctx("SGRY"))
    cur = PP.pattern_at(X.Bars(FX.frame("SGRY")), len(FX.frame("SGRY")) - 1)
    assert cur["kind"] == "none" and cur["flag_sessions"] == 1, "high still being made: no power play today"
    assert "under 100%" in cur["why"]
    assert r["state"] not in ("ready", "buy_ready")
    assert r["facts"]["live_vcp"]["has_base"] is False, "its live VCP label is stale"


def test_brbr_is_forming_with_the_falling_200_tag():
    r = PP.read(_closed("BRBR"), _ctx("BRBR"))
    assert r["state"] == "forming" and r["reasons"] == ["flag 7 of 10"]
    assert X.FALLING_200_TAG in r["tags"]
    assert r["facts"]["low"] == {"date": "2026-10-21", "price": 8.92}, "the low comes before the high"


def test_brbr_plus_three_flat_sessions_is_watch_on_run_volume():
    df = FX.append_flat(FX.frame("BRBR"), 3)
    meta = {"frame": df, "cached_at": FX.epoch_et(df.index[-1].date(), 20)}
    r = PP.read(BR.closed(meta), _ctx("BRBR"))
    assert r["state"] == "watch" and "run volume 1.19×" in r["reasons"]
    assert X.FALLING_200_TAG in r["tags"]


def test_vrdn_power_play_and_vcp_are_two_marks():
    r = PP.read(_closed("VRDN"), _ctx("VRDN"))
    b = X.Bars(FX.frame("VRDN"))
    cur = PP.pattern_at(b, b.n - 1)
    assert cur["kind"] == "forming" and cur["flag_sessions"] == 7
    assert cur["run_sessions"] == 40 and cur["gain_pct"] == pytest.approx(117.2, abs=0.05)
    assert r["facts"]["live_vcp"]["has_base"] is True and r["facts"]["live_vcp"]["pivot_buy_price"] == 38.82
    assert r["state"] not in ("ready", "buy_ready")


def test_vrdn_forty_session_run_is_tagged_when_it_is_the_pattern():
    b = X.Bars(FX.frame("VRDN"))
    pt = PP.pattern_at(b, b.n - 1)
    with R.patched("SST-PP", "flag_early_min_sessions", 7):
        pt = PP.pattern_at(b, b.n - 1)
        assert pt["kind"] == "pattern"
        _bl, tags, _f = PP._parts(b, pt)
    assert PP.FORTY_TAG in tags


def test_repl_is_watch_under_pivot_light_run_and_far_stop():
    r = PP.read(_closed("REPL"), _ctx("REPL"))
    assert r["state"] == "watch"
    for want in ("13.6% under the pivot", "run volume 1.15×", "stop 16.4% away, over 10%"):
        assert want in r["reasons"], (want, r["reasons"])
    assert r["facts"]["flag_sessions"] == 14 and r["facts"]["depth_pct"] == pytest.approx(16.4, abs=0.05)


def test_smmt_is_watch_deep_one_session_and_blocked_by_its_stop():
    r = PP.read(_closed("SMMT"), _ctx("SMMT"))
    f = r["facts"]
    assert r["state"] == "watch"
    assert PP.DEEP_TAG in r["tags"] and any("in one session" in t for t in r["tags"])
    assert f["gain_pct"] == pytest.approx(194.7, abs=0.05) and f["run_sessions"] == 9
    assert f["depth_pct"] == pytest.approx(24.4, abs=0.05)
    assert "stop 24.4% away, over 10%" in r["reasons"]
    assert "possible split" in r["tags"], "the real +92% day gets the flag, it does not vanish"


def test_ulcc_power_play_forming_and_not_a_cheat():
    assert PP.read(_closed("ULCC"), _ctx("ULCC"))["reasons"] == ["flag 9 of 10"]
    ch = CH.read(_closed("ULCC"), _ctx("ULCC"))
    assert ch["state"] == "none" and "base high 9 sessions old" in ch["reasons"][0]


@pytest.mark.parametrize("sym,why", [("GEO", "base high 5 sessions old"), ("COMP", "base high 231 sessions old"),
                                     ("PTEN", "no pause"), ("EXEL", "base only 12.5% deep")])
def test_not_a_cheat(sym, why):
    r = CH.read(_closed(sym), _ctx(sym))
    assert r["state"] == "none" and why in r["reasons"][0], r["reasons"]


def test_caly_mid_cheat_watch_on_pause_volume():
    r = CH.read(_closed("CALY"), _ctx("CALY"))
    f = r["facts"]
    assert (r["rule"], r["state"]) == ("SST-CH-MID", "watch")
    assert "pause volume not lighter (1.21×)" in r["reasons"]
    assert f["base_depth_pct"] == pytest.approx(33.9, abs=0.05)
    assert f["pause_sessions"] == 13 and f["pause_range_pct"] == pytest.approx(9.2, abs=0.05)
    assert r["pivot"] == pytest.approx(18.175) and r["stop"] == pytest.approx(16.50)
    assert f["contraction"]["answer"] == "yes"
    assert [round(x, 1) for x in f["contraction"]["from_deepest"]] == [21.1, 14.8, 8.4]
    assert f["recovered_before_pause"] == pytest.approx(0.74, abs=0.005)
    assert CT.read_mo(_closed("CALY"), _ctx("CALY"))["state"] == "watch", "monthly contraction listed"


@pytest.mark.parametrize("sym", ["MPC", "GO", "GILD"])
def test_low_cheat_with_no_rally_is_watch(sym):
    r = CH.read(_closed(sym), _ctx(sym))
    assert (r["rule"], r["state"]) == ("SST-CH-LOW", "watch")
    assert CH.NO_RALLY in r["reasons"] and r["facts"]["sessions_low_to_pause"] == 1


@pytest.mark.parametrize("sym,pulls", [("ICUI", [18.5, 6.0, 5.3, 7.5]), ("CXW", None)])
def test_no_volatility_contraction_is_watch(sym, pulls):
    r = CH.read(_closed(sym), _ctx(sym))
    assert r["state"] == "watch" and CH.NO_CONTRACTION in r["reasons"]
    if pulls:
        assert r["rule"] == "SST-CH-MID"
        assert [round(x, 1) for x in r["facts"]["contraction"]["pullbacks"]] == pulls


def test_cxw_current_window_reads_the_spec_pullbacks():
    b = X.Bars(FX.frame("CXW"))
    pt = CH.pattern_at(b, b.n - 1, X.ma200(b))
    assert pt["kind"] == "pattern" and pt["zone"] == "mid"
    _bl, _t, f = CH._parts(b, pt)
    assert [round(x, 1) for x in f["contraction"]["from_deepest"]] == [13.8, 9.2, 10.5, 6.7]
    assert f["contraction"]["answer"] == "no"


@pytest.mark.parametrize("sym,ago", [("CBOE", 13), ("SXT", 15), ("YUM", 11)])
def test_monthly_crossed_and_lost(sym, ago):
    r = CT.read_mo(_closed(sym), _ctx(sym))
    assert r["state"] == "watch" and r["cross"]["state"] == "crossed_and_lost" and r["cross"]["sessions_ago"] == ago
    assert r["sub"] == "month of 2026-11"


def test_wtrg_monthly_broke_out_fifteen_sessions_ago():
    r = CT.read_mo(_closed("WTRG"), _ctx("WTRG"))
    assert r["state"] == "watch" and "broke out 15 sessions ago" in r["reasons"]
    assert r["cross"]["dist_pct"] == pytest.approx(0.1, abs=0.05)


def test_cuz_monthly_not_crossed_is_held_by_octobers_failed_break():
    """[his answer 1, 2026-12-24] Was Ready. October's high 29.58 (a month that missed the cut) broke on 11-02 and
    closed back under on 11-03, inside November's own sessions: November holds it, Watch, pivot unchanged."""
    r = CT.read_mo(_closed("CUZ"), _ctx("CUZ"))
    assert r["state"] == "watch" and r["cross"]["state"] == "not_crossed"
    assert r["cross"]["dist_pct"] == pytest.approx(-2.3, abs=0.05)
    assert r["reasons"] == ["holds the breakout of 2026-11-02 that failed on 2026-11-03"]
    assert X.TRIGGER_NOT_HIT not in r["tags"]


def test_monthly_stop_broken_on_the_frozen_bars():
    r = CT.read_mo(_closed("PGR"), _ctx("PGR"))
    assert r["state"] == "watch" and r["cross"]["state"] == "stop_broken"
    assert r["reasons"][0] == "stop already hit on 2026-12-11"


def test_repl_real_missing_session_blanks_the_monthly_window_only():
    assert CT.read_mo(_closed("REPL"), _ctx("REPL"))["state"] == "unreadable"
    assert "data_gap" in CT.read_mo(_closed("REPL"), _ctx("REPL"))["reasons"][0]
    assert PP.read(_closed("REPL"), _ctx("REPL"))["state"] == "watch", "the power play does not use July"


# ════════════════════════════════════════════ the contraction read ════════════════════════════════════════════
def _zig(*legs, n=7):
    out = [legs[0]]
    for a, z in zip(legs, legs[1:]):
        out += lin(n, a, z)[1:]
    return out + [legs[-1]] * n


def test_contraction_yes_from_the_deepest_on():
    r = CT.vcp_read(_zig(100, 80, 95, 85.5, 92, 87.4, 90))
    assert r["answer"] == "yes" and [round(x) for x in r["from_deepest"]] == [20, 10, 5]


def test_contraction_counts_from_the_deepest_one():
    r = CT.vcp_read(_zig(100, 95, 99, 79.2, 95, 85.5, 92, 87.4, 90))
    assert round(r["pullbacks"][0]) == 5 and r["answer"] == "yes", "an early shallow pullback before the deepest"


def test_contraction_no_when_a_later_pullback_is_larger():
    r = CT.vcp_read(_zig(100, 80, 95, 85.5, 92, 80.0, 90))
    assert r["answer"] == "no" and r["reason"]
    assert CT.vcp_read(_zig(100, 80, 95, 85.5, 92, 82.8, 90))["answer"] == "yes", "equal is no larger"


def test_contraction_no_with_one_pullback():
    r = CT.vcp_read(_zig(100, 80, 95))
    assert r["answer"] == "no" and len(r["from_deepest"]) == 1


def test_contraction_unknown_is_never_a_fail():
    assert CT.vcp_read([100.0] * 10)["answer"] == "unknown"
    assert CT.vcp_read(lin(40, 50, 100))["answer"] == "unknown", "no swing yet"
    with R.patched("SST-CONTRACTION", "min_bars", 50):
        assert CT.vcp_read(_zig(100, 80, 95, 85.5, 92, 87.4, 90))["answer"] == "unknown"


def test_contraction_tolerance_changes_the_answer():
    seq = _zig(100, 80, 95, 85.5, 92, 80.0, 90)
    assert CT.vcp_read(seq)["answer"] == "no"
    with R.patched("SST-CONTRACTION", "tolerance_pct", 5):
        assert CT.vcp_read(seq)["answer"] == "yes"


# ════════════════════════════════════════════ cross states, section 1 (5 weeks) ═══════════════════════════════
def test_5w_synthetic_base_is_ready_and_shows_the_window():
    r = CT.read_5w(wk_base(), {"symbol": "SYN"})
    f = r["facts"]
    assert r["state"] == "ready" and r["cross"]["state"] == "not_crossed"
    assert r["pivot"] == pytest.approx(WK_P) and r["stop"] == pytest.approx(WK_S)
    assert [w["start"] for w in f["weeks"]] == ["2026-09-14", "2026-09-21", "2026-09-28", "2026-10-05", "2026-10-12"]
    assert f["shrinking"] is True and f["vol_vs_run_up"] == pytest.approx(0.5)
    assert f["total_range_pct"] == pytest.approx(3.0, abs=0.05) and f["total_range_atr"] is not None
    assert f["higher_lows_of"] == 4


def _wk_post(rows):
    return CT.read_5w(add(wk_base(), rows), {"symbol": "SYN"})


def test_5w_touched():
    r = _wk_post([(102.5, 100.0, 101.0, 1e6)])
    assert r["cross"]["state"] == "touched" and r["state"] == "watch"
    assert r["reasons"][0].startswith("traded above $101.50 on 2026-10-19")


def test_5w_crossed_is_buy_ready():
    r = _wk_post([(102.3, 101.0, 102.0, 3e6)])
    assert r["cross"]["state"] == "crossed" and r["cross"]["sessions_ago"] == 0
    assert r["state"] == "buy_ready", r["reasons"]
    assert r["cross"]["breakout_vol"]["ratio"] >= R.param("SST-STATE", "breakout_vol_mult")


def test_5w_crossed_and_lost():
    r = _wk_post([(102.3, 101.0, 102.0, 3e6), (101.6, 100.5, 101.0, 1e6)])
    assert r["cross"]["state"] == "crossed_and_lost" and r["state"] == "watch"


def test_5w_stop_broken_before_a_cross():
    r = _wk_post([(99.0, 97.5, 98.0, 1e6)])
    assert r["cross"]["state"] == "stop_broken" and r["reasons"][0] == "stop already hit on 2026-10-19"


def test_5w_stop_broken_after_a_cross_outranks_crossed():
    r = _wk_post([(102.3, 101.0, 102.0, 3e6), (102.5, 98.4, 102.2, 1e6)])
    assert r["cross"]["state"] == "stop_broken" and r["cross"]["first_cross"] == "2026-10-19"


def test_5w_light_breakout_volume_is_watch_not_failed():
    r = _wk_post([(102.3, 101.0, 102.0, 1.2e6)])
    assert r["cross"]["state"] == "crossed" and r["state"] == "watch"
    assert any(x.startswith("light volume") for x in r["reasons"])


def test_5w_unknown_breakout_volume_is_watch():
    r = _wk_post([(102.3, 101.0, 102.0, 0.0)])
    assert r["state"] == "watch" and "breakout volume unknown" in r["reasons"]


def test_5w_widening_ranges_is_watch():
    r = CT.read_5w(wk_base(widen=True), {"symbol": "SYN"})
    assert r["state"] == "watch" and "ranges not shrinking" in r["reasons"]


def test_5w_zero_volume_session_is_volume_unknown_not_a_fail():
    r = CT.read_5w(wk_base(zero_vol=True), {"symbol": "SYN"})
    assert r["state"] == "watch" and "volume unknown" in r["reasons"]


def test_5w_cut_is_read_from_rules():
    assert CT.read_5w(wk_base(), {"symbol": "SYN"})["state"] == "ready"
    with R.patched("SST-5W", "total_range_max_pct", 2):
        r = CT.read_5w(wk_base(), {"symbol": "SYN"})
        assert r["state"] == "none" and "over 2%" in r["reasons"][0]


def test_5w_frozen_fast_and_its_cut():
    assert CT.read_5w(_closed("FAST"), _ctx("FAST"))["state"] == "ready"
    with R.patched("SST-5W", "total_range_max_pct", 1):
        assert CT.read_5w(_closed("FAST"), _ctx("FAST"))["state"] == "none"


def test_5w_window_includes_the_christmas_week_at_four_of_four():
    r = CT.read_5w(_closed("FAST"), _ctx("FAST"))
    last = r["facts"]["weeks"][-1]
    assert (last["start"], last["sessions_n"], last["market_days_n"], last["half_days_n"]) == ("2026-12-21", 4, 4, 1)


def test_5w_gap_inside_the_window_is_unreadable():
    m = FX.meta("FAST")
    df = m["frame"]
    g = {"frame": df[[ts.date() != date(2026, 12, 9) for ts in df.index]], "cached_at": m["cached_at"]}
    r = CT.read_5w(BR.closed(g), _ctx("FAST"))
    assert r["state"] == "unreadable" and "2026-12-09" in r["reasons"][0]


def test_5w_under_a_falling_200_day_is_not_listed():
    df = wk_base()
    k = len(df) - 25
    c = lin(k, 160, 100) + [100.0] * 25
    bad = frame_on([ts.date() for ts in df.index], c, list(df["volume"]), pad=0.004)
    r = CT.read_5w(bad, {"symbol": "SYN"})
    assert r["state"] == "none" and r["reasons"][0] in ("price under the 200-day", "200-day not rising")


# ════════════════════════════════════════════ cross states, section 2 (power play) ════════════════════════════
def test_pp_synthetic_base_is_ready():
    r = PP.read(pp_base(), {"symbol": "SYN"})
    assert r["state"] == "ready" and r["cross"]["state"] == "not_crossed", r["reasons"]
    assert r["pivot"] == pytest.approx(PP_H) and r["facts"]["flag_sessions"] == len(FLAG)


def test_pp_crossed_is_buy_ready():
    r = PP.read(add(pp_base(), [(44.7, 43.9, 44.6, 6e6)]), {"symbol": "SYN"})
    assert r["cross"]["state"] == "crossed" and r["state"] == "buy_ready", r["reasons"]
    assert r["pivot"] == pytest.approx(PP_H), "the pivot comes from sessions before the break"


def test_pp_touched():
    r = PP.read(add(pp_base(), [(45.0, 43.6, 44.0, 2e6)]), {"symbol": "SYN"})
    assert r["cross"]["state"] == "touched" and r["state"] == "watch"


def test_pp_crossed_and_lost():
    """[his answer 2026-12-24 evening] An earlier flag that broke and closed back under is history, not the row: the
    row is the current read (no power play today), the failed break sits in prior_breakouts."""
    r = PP.read(add(pp_base(), [(44.7, 43.9, 44.6, 6e6), (44.6, 43.8, 44.0, 1e6)]), {"symbol": "SYN"})
    assert r["cross"] is None and r["state"] not in ("ready", "buy_ready")
    assert [(p["outcome"], p["pivot"]) for p in r["prior_breakouts"]] == [("crossed_and_lost", pytest.approx(PP_H))]


def test_pp_stop_broken_after_a_cross():
    """[his answer 2026-12-24 evening] A stop hit after the break: history (`stopped`), never the row's state."""
    r = PP.read(add(pp_base(), [(44.7, 43.9, 44.6, 6e6), (44.8, 42.0, 44.5, 1e6)]), {"symbol": "SYN"})
    assert r["cross"] is None and r["state"] not in ("ready", "buy_ready")
    assert [p["outcome"] for p in r["prior_breakouts"]] == ["stopped"]


def test_pp_cross_five_and_six_sessions_old():
    up = [(44.7, 43.9, 44.6, 6e6)] + [(44.9, 44.4, 44.7, 1e6)] * 4
    r5 = PP.read(add(pp_base(), up + [(44.9, 44.4, 44.7, 1e6)]), {"symbol": "SYN"})
    r6 = PP.read(add(pp_base(), up + [(44.9, 44.4, 44.7, 1e6)] * 2), {"symbol": "SYN"})
    assert r5["cross"]["sessions_ago"] == 5 and r5["state"] == "buy_ready", r5["reasons"]
    assert r6["cross"]["sessions_ago"] == 6 and r6["state"] == "watch"
    assert "broke out 6 sessions ago" in r6["reasons"]


def test_pp_light_breakout_is_never_buy_ready():
    r = PP.read(add(pp_base(), [(44.7, 43.9, 44.6, 2e6)]), {"symbol": "SYN"})
    assert r["cross"]["state"] == "crossed" and r["state"] == "watch"


def test_pp_breakout_on_a_half_day_is_volume_unknown():
    df = add(pp_base(start=0), [(44.7, 43.9, 44.6, 6e6)])
    assert df.index[-1].date() == date(2025, 12, 24)
    r = PP.read(df, {"symbol": "SYN"})
    assert r["cross"]["state"] == "crossed" and r["state"] == "watch"
    assert "breakout volume unknown" in r["reasons"], "unknown, never a failed breakout"
    assert r["cross"]["breakout_vol"]["reason"] == "half day"


def test_pp_no_tighter_stop_is_invented():
    df = pp_shape(flag_low_frac=0.88)
    r = PP.read(df, {"symbol": "SYN"})
    assert r["stop"] == pytest.approx(40.0 * 0.88), "the stop is the flag low"
    assert r["state"] == "watch" and "stop 12.0% away, over 10%" in r["reasons"]


# ════════════════════════════════════════════ cross states, section 3 (cheat) ═════════════════════════════════
def test_cheat_synthetic_base_is_a_ready_mid_cheat():
    r = CH.read(cheat_base(), {"symbol": "SYN"})
    assert (r["rule"], r["state"]) == ("SST-CH-MID", "ready"), r["reasons"]
    assert r["facts"]["contraction"]["answer"] == "yes"
    assert r["pivot"] == pytest.approx(90 * 1.005)


def _ch_post(rows):
    return CH.read(add(cheat_base(), rows), {"symbol": "SYN"})


def test_cheat_crossed_is_buy_ready():
    r = _ch_post([(91.6, 90.2, 91.4, 4e6)])
    assert r["cross"]["state"] == "crossed" and r["state"] == "buy_ready", r["reasons"]


def test_cheat_touched_then_the_pause_ends():
    r = _ch_post([(99.0, 88.4, 89.9, 1e6)])
    assert r["cross"]["state"] == "touched" and r["state"] == "watch"


def test_cheat_crossed_and_lost():
    """[his answer 2026-12-24 evening] The failed break is history; the row is the pause as read today (pivot now the
    break day's high), held at Watch because it still holds the failed break."""
    r = _ch_post([(91.6, 90.2, 91.4, 4e6), (91.0, 89.5, 89.8, 1e6)])
    assert r["state"] == "watch" and r["cross"]["state"] == "not_crossed" and r["pivot"] == pytest.approx(91.6)
    assert [p["outcome"] for p in r["prior_breakouts"]] == ["crossed_and_lost"]
    assert any(x.startswith(X.HOLDS_FAILED) for x in r["reasons"])


def test_cheat_stop_broken_after_a_cross():
    """[his answer 2026-12-24 evening] Stopped out after the break: history, and the re-read pause is never Ready."""
    r = _ch_post([(91.6, 90.2, 91.4, 4e6), (91.0, 86.0, 90.6, 1e6)])
    assert r["state"] == "watch" and r["cross"]["state"] == "not_crossed"
    assert [p["outcome"] for p in r["prior_breakouts"]] == ["stopped"]
    assert any(x.startswith(X.HOLDS_FAILED) for x in r["reasons"])


def test_cheat_extended_is_watch():
    r = _ch_post([(93.6, 90.2, 93.5, 4e6)])
    assert r["cross"]["state"] == "crossed" and r["state"] == "watch"
    assert any(x.startswith("extended 3.4%") for x in r["reasons"])


def test_cheat_no_rally_cut_is_his_call_and_read_from_rules():
    assert R.param("SST-CH-MID", "rally_min_recovered_frac") is None
    with R.patched("SST-CH-MID", "rally_min_recovered_frac", 0.9):
        r = CH.read(cheat_base(), {"symbol": "SYN"})
        assert r["state"] == "watch" and CH.NO_RALLY in r["reasons"]


# ════════════════════════════════════════════ which window wins ═══════════════════════════════════════════════
def _w(start, end, pivot, stop, current=False):
    return {"start": start, "end": end, "pivot": pivot, "stop": stop, "current": current}


def _bars_from(closes, highs=None, lows=None):
    return X.Bars(frame(closes, [1e6] * len(closes), pad=0, highs=highs, lows=lows))


def test_earliest_cross_wins_and_its_pivot_is_frozen():
    c = [10.0] * 10 + [10.5, 11.0, 11.2, 11.4]
    b = _bars_from(c)
    cx = X.read([_w(2, 8, 10.2, 9.5), _w(3, 10, 10.8, 9.6), _w(4, 13, 11.4, 10.0, current=True)], b)
    assert cx["pivot"] == 10.2 and cx["first_cross"] == b.day(10) and cx["state"] == "crossed"


def test_a_new_pattern_after_the_cross_is_judged_alone():
    c = [10.0] * 10 + [10.5, 11.0, 11.0, 11.0, 11.0, 11.0]
    b = _bars_from(c)
    cx = X.read([_w(2, 8, 10.2, 9.5), _w(11, 15, 11.0, 10.9, current=True)], b)
    assert cx["pivot"] == 11.0 and cx["state"] == "not_crossed"


def test_an_earlier_window_that_broke_its_stop_is_dropped():
    c = [10.0] * 10 + [9.0, 9.2, 9.3]
    b = _bars_from(c)
    cx = X.read([_w(2, 8, 10.2, 9.5), _w(10, 12, 9.4, 8.9, current=True)], b)
    assert cx["pivot"] == 9.4 and cx["state"] == "not_crossed"


def test_a_stale_not_crossed_window_never_outlives_the_current_read():
    b = _bars_from([10.0] * 12)
    assert X.read([_w(2, 8, 10.2, 9.5)], b) is None
    assert X.read([], b) is None


def test_two_look_back_days_crossed_on_the_same_day_the_last_before_the_break_wins():
    c = [10.0] * 10 + [10.35, 10.6, 10.7]
    b = _bars_from(c)
    cx = X.read([_w(2, 7, 10.3, 9.5), _w(3, 9, 10.1, 9.6), _w(4, 12, 10.7, 9.8, current=True)], b)
    assert cx["first_cross"] == b.day(10)
    assert cx["pivot"] == 10.1, "same break day: the pattern as it stood the day before the break is frozen"


def test_an_older_window_crossed_first_beats_a_newer_lower_pivot():
    c = [10.0] * 8 + [10.25, 10.2, 10.15, 10.3]
    b = _bars_from(c)
    cx = X.read([_w(1, 6, 10.2, 9.5), _w(2, 9, 10.1, 9.6), _w(3, 11, 10.3, 9.9, current=True)], b)
    assert cx["pivot"] == 10.2 and cx["first_cross"] == b.day(8)


def test_cross_search_reads_every_bar_not_just_the_last_five():
    c = [10.0] * 5 + [10.5] + [10.1] * 12
    b = _bars_from(c)
    cx = X.read([_w(0, 4, 10.2, 9.0, current=True)], b)
    assert cx["state"] == "crossed_and_lost" and cx["first_cross"] == b.day(5)


# ════════════════════════════════════════════ §1.2 state rules and the R caps ═════════════════════════════════
def _cx(state="crossed", P=100.0, S=98.0, last=101.0, ago=0, lost=None, bv=2.0, known=True):
    risk = P - S
    entry = last if state in ("crossed", "crossed_and_lost", "stop_broken") and ago is not None else P
    return {"state": state, "first_cross": "2026-12-01", "sessions_ago": ago, "pivot": P, "stop": S,
            "touched_on": "2026-12-01", "stop_broken_on": "2026-12-01", "lost_since_on": lost,
            "last_close": last, "dist_pct": (last / P - 1) * 100, "ext_r": (last - P) / risk if risk > 0 else None,
            "stop_pct": (entry - S) / entry * 100, "stop_valid": risk > 0,
            "breakout_vol": {"ratio": bv, "known": known}}


def test_one_percent_over_a_tight_stop_is_extended():
    st, rs = X.decide(_cx(S=98.0, last=101.0), complete=True)
    assert st == "watch" and "extended 1.0%, 0.5R" in rs


def test_one_percent_over_a_wide_stop_is_not_extended():
    st, rs = X.decide(_cx(S=91.0, last=101.0), complete=True)
    assert st == "buy_ready", rs


def test_ext_r_at_and_just_over():
    lim = R.param("SST-F2", "ext_max_r")
    assert X.decide(_cx(S=94.0, last=100 + 6 * lim), complete=True)[0] == "buy_ready"
    assert X.decide(_cx(S=94.0, last=100 + 6 * lim + 0.01), complete=True)[0] == "watch"


def test_three_percent_ceiling_at_and_over():
    with R.patched("SST-F2", "ext_max_r", 10), R.patched("SST-F6", "stop_max_pct", 50):
        assert X.decide(_cx(S=90.0, last=103.0), complete=True)[0] == "buy_ready"
        st, rs = X.decide(_cx(S=90.0, last=103.01), complete=True)
        assert st == "watch" and rs[0].startswith("extended 3.0%")


def test_with_both_r_caps_the_three_percent_line_never_binds():
    """Measured on the spec's own numbers: ext ≤ 0.33R and a stop ≤ 10% from the close leave at most ~2.6% above
    the pivot, so a 3%-extended row is always blocked by R first (reported, not changed)."""
    best = 0.0
    for e in np.arange(0.0, 0.035, 0.0005):
        for r_ in np.arange(0.005, 0.2, 0.0005):
            st, _ = X.decide(_cx(S=100 * (1 - r_), last=100 * (1 + e)), complete=True)
            if st == "buy_ready":
                best = max(best, e)
    assert 0.024 < best < 0.03


def test_stop_ten_percent_passes_ten_point_one_is_watch():
    assert X.decide(_cx(state="not_crossed", P=100.0, S=90.0, last=99.0, ago=None), complete=True)[0] == "ready"
    st, rs = X.decide(_cx(state="not_crossed", P=100.0, S=89.9, last=99.0, ago=None), complete=True)
    assert st == "watch" and "stop 10.1% away, over 10%" in rs


def test_stop_at_or_over_the_pivot_is_never_ready():
    for S in (100.0, 101.0):
        st, rs = X.decide(_cx(state="not_crossed", P=100.0, S=S, last=99.0, ago=None), complete=True)
        assert st == "watch" and "no stop under the pivot" in rs


def test_ready_window_minus_five_percent_at_and_under():
    assert X.decide(_cx(state="not_crossed", S=95.0, last=95.0, ago=None), complete=True)[0] == "ready"
    st, rs = X.decide(_cx(state="not_crossed", S=93.0, last=94.99, ago=None), complete=True)
    assert st == "watch" and rs[0] == "5.0% under the pivot"


def test_a_missing_part_keeps_watch_and_names_it():
    st, rs = X.decide(_cx(state="not_crossed", last=99.0, ago=None), complete=False, blockers=["volume unknown"])
    assert st == "watch" and rs == ["volume unknown"]


def test_possible_split_is_never_buy_ready_but_ready_stays():
    assert X.decide(_cx(S=91.0), complete=True, no_buy_ready=["possible split"])[0] == "watch"
    assert X.decide(_cx(state="not_crossed", last=99.0, ago=None), complete=True,
                    no_buy_ready=["possible split"])[0] == "ready"


def test_lost_since_the_break_is_never_buy_ready():
    st, rs = X.decide(_cx(S=91.0, lost="2026-12-02"), complete=True)
    assert st == "watch" and any("since the break" in x for x in rs)


def test_touched_and_stop_broken_are_watch_whatever_else():
    assert X.decide(_cx(state="touched", ago=None), complete=True)[0] == "watch"
    assert X.decide(_cx(state="stop_broken"), complete=True)[0] == "watch"
    assert X.decide(_cx(state="crossed_and_lost"), complete=True)[0] == "watch"


def test_detectors_never_return_ready_with_a_far_stop():
    for sym in FX.names():
        for r in [PP.read(_closed(sym), _ctx(sym)), CH.read(_closed(sym), _ctx(sym))] + CT.read(_closed(sym),
                                                                                                   _ctx(sym)):
            if r["state"] in ("ready", "buy_ready"):
                assert X.le(r["cross"]["stop_pct"], R.param("SST-F6", "stop_max_pct")), (sym, r["rule"])
                assert r["cross"]["stop_valid"]


# ════════════════════════════════════════════ boundaries, both sides ══════════════════════════════════════════
def _pt(df):
    b = X.Bars(df)
    return PP.pattern_at(b, b.n - 1)


def test_run_forty_passes_forty_one_does_not():
    assert _pt(pp_shape(run_n=40, top=40.0))["kind"] == "pattern"
    assert _pt(pp_shape(run_n=40, top=40.0))["run_sessions"] == 40
    assert _pt(pp_shape(run_n=41, top=40.0))["kind"] == "none"


def test_run_one_hundred_percent_passes_ninety_nine_point_nine_does_not():
    assert _pt(pp_shape(top=40.0))["kind"] == "pattern"
    r = _pt(pp_shape(top=39.98))
    assert r["kind"] == "none" and "under 100%" in r["why"]


def test_flag_nine_ten_thirty_thirty_one():
    assert _pt(pp_shape(flag_n=9))["kind"] == "forming"
    p10 = _pt(pp_shape(flag_n=10))
    assert p10["kind"] == "pattern" and p10["flag_sessions"] == 10
    p30 = _pt(pp_shape(flag_n=30, flag_level=0.995))
    assert p30["kind"] == "pattern" and p30["flag_sessions"] == 30
    p31 = _pt(pp_shape(flag_n=31, flag_level=0.995))
    assert p31["kind"] == "too_long" and p31["flag_sessions"] == 31


def test_early_flag_is_tagged():
    b = X.Bars(pp_shape(flag_n=10))
    _bl, tags, _f = PP._parts(b, PP.pattern_at(b, b.n - 1))
    assert PP.EARLY_TAG in tags
    b = X.Bars(pp_shape(flag_n=15))
    _bl, tags, _f = PP._parts(b, PP.pattern_at(b, b.n - 1))
    assert PP.EARLY_TAG not in tags


def test_depth_twenty_and_twenty_five():
    for frac, kind, tag in [(0.80, "pattern", False), (0.799, "pattern", True), (0.75, "pattern", True),
                            (0.749, "none", None)]:
        df = pp_shape(flag_low_frac=frac)
        pt = _pt(df)
        assert pt["kind"] == kind, frac
        if kind == "pattern":
            b = X.Bars(df)
            _bl, tags, _f = PP._parts(b, pt)
            assert (PP.DEEP_TAG in tags) is tag, frac


def test_chronology_low_after_high_is_no_run():
    assert _pt(pp_shape(reverse=True))["kind"] == "none"


def _cp(df):
    b = X.Bars(df)
    return CH.pattern_at(b, b.n - 1, X.ma200(b))


@pytest.mark.parametrize("age,ok", [(14, False), (15, True), (225, True), (226, False)])
def test_base_high_age_boundaries(age, ok):
    pt = _cp(cheat_shape(age=age))
    assert ("outside" in (pt["why"] or "")) is (not ok), (age, pt["why"])


@pytest.mark.parametrize("depth,why", [(14.99, "under 15%"), (15.0, None), (50.0, None), (50.01, "over 50%"),
                                       (60.01, "too deep")])
def test_base_depth_boundaries(depth, why):
    pt = _cp(cheat_shape(depth=depth))
    if why is None:
        assert "deep" not in (pt["why"] or ""), (depth, pt["why"])
    else:
        assert why in pt["why"], (depth, pt["why"])


def test_pause_ten_percent_passes_just_over_does_not():
    mid_ = 90.0
    ok = _cp(cheat_shape(pause_hi=mid_, pause_lo=mid_ * 0.90))
    assert ok["kind"] == "pattern" and ok["pause_range_pct"] == pytest.approx(10.0)
    bad = _cp(cheat_shape(pause_hi=mid_, pause_lo=mid_ * 0.8999))
    assert bad["kind"] == "none" and "no pause" in bad["why"], "every pause holds the 10.01% bar"


def test_zones_come_from_rules():
    base = _cp(cheat_base())
    assert base["zone"] == "mid"
    with R.patched("SST-CH-MID", "zone_low_max_frac", 0.9):
        b = X.Bars(cheat_base())
        assert CH.pattern_at(b, b.n - 1, X.ma200(b))["zone"] == "low"


# ════════════════════════════════════════════ §5.3 history: splits and new listings ═══════════════════════════
def _scale_before(df, k, f):
    df = df.copy()
    for col in ("open", "high", "low", "close"):
        df.iloc[:k, df.columns.get_loc(col)] = df.iloc[:k][col].to_numpy() * f
    return df


def test_ten_for_one_cliff_is_unreadable_everywhere():
    df = _scale_before(pp_base(), len(pp_base()) - 20, 10.0)
    assert PP.read(df, {"symbol": "SYN"})["state"] == "unreadable"
    dfc = _scale_before(cheat_base(), len(cheat_base()) - 30, 10.0)
    r = CH.read(dfc, {"symbol": "SYN"})
    assert r["state"] == "unreadable" and "split cliff" in r["reasons"][0]
    assert all(x["state"] == "unreadable" for x in SC.read(dfc, {"symbol": "SYN", "rs": 90}))


def test_a_listed_split_that_explains_the_jump_is_unreadable():
    df = cheat_base()
    k = 100
    dfs = _scale_before(df, k, 0.5)
    day = dfs.index[k].date().isoformat()
    split = [{"execution_date": day, "split_from": 2, "split_to": 1}]
    r = CH.read(dfs, {"symbol": "SYN", "splits": split})
    assert r["state"] == "unreadable" and "split on file" in r["reasons"][0]
    r2 = CH.read(dfs, {"symbol": "SYN"})
    assert r2["state"] != "unreadable" and "possible split" in r2["tags"], "no split on file: a flag only"


def test_a_split_on_file_for_another_day_does_not_hide_a_jump():
    df = cheat_base()
    k = 100
    dfs = _scale_before(df, k, 0.5)
    other = dfs.index[k - 40].date().isoformat()
    r = CH.read(dfs, {"symbol": "SYN", "splits": [{"execution_date": other, "split_from": 2, "split_to": 1}]})
    assert r["state"] != "unreadable"


def test_possible_split_blocks_buy_ready_only():
    df = add(pp_base(), [(44.7, 43.9, 44.6, 6e6)])
    assert PP.read(df, {"symbol": "SYN"})["state"] == "buy_ready"
    k = 170
    df2 = df.copy()
    for col in ("open", "high", "low", "close"):
        df2.iloc[k, df2.columns.get_loc(col)] = df2.iloc[k][col] * 1.95
    r = PP.read(df2, {"symbol": "SYN"})
    assert r["state"] == "watch" and "possible split" in r["tags"]
    assert any(x.startswith("possible split on") for x in r["reasons"])


def test_new_listing_cheat_with_a_fourteen_session_base_is_possible():
    up = lin(46, 20, 40)
    dn = lin(5, 40, 32)[1:]
    ra = [34.0, 36.0]
    pz = [36.2, 36.0, 35.8, 36.1, 36.3, 36.0, 36.1, 36.2]
    c = up + dn + ra + pz
    assert len(c) == 60
    v = [2e6] * (len(c) - len(pz)) + [1e6] * len(pz)
    df = frame(c, v)
    r = CH.read(df, {"symbol": "IPO", "rs": None})
    assert r["state"] in ("watch", "ready"), r["reasons"]
    assert X.NEW_LISTING_TAG in r["tags"] and "IPO price not checked" in r["tags"]
    assert r["facts"]["base_age_sessions"] == 14
    assert r["facts"]["template"]["known"] is False
    assert any(t.startswith("prior advance not checked") for t in r["tags"])


def test_new_listing_with_a_nine_session_base_is_no_cheat():
    up = lin(51, 20, 40)
    c = up + lin(5, 40, 32)[1:] + [34.0, 36.0, 36.1, 36.0, 36.2]
    r = CH.read(frame(c, [1e6] * len(c)), {"symbol": "IPO"})
    assert r["state"] == "none" and "9 sessions old" in r["reasons"][0]


def test_two_hundred_to_two_twenty_bars_say_direction_unknown():
    df = cheat_base()
    df = df.iloc[len(df) - 210:]
    m = X.ma200(X.Bars(df))
    assert m["value"] is not None and m["rising"] is None and not m["new_listing"]
    r = CH.read(df, {"symbol": "SYN"})
    assert X.DIR_UNKNOWN_TAG in r["tags"]
    assert r["state"] != "none" or "200-day" not in r["reasons"][0], "unknown is never a fail"


# ════════════════════════════════════════════ bars and time ═══════════════════════════════════════════════════
def _core(r):
    c = r["cross"] or {}
    return (r["rule"], r["state"], r["sub"], r["pivot"], r["stop"], c.get("state"), c.get("first_cross"),
            tuple(r["reasons"]))


@pytest.mark.parametrize("sym", ["VRDN", "CALY", "BRZE", "WTRG", "CUZ"])
@pytest.mark.parametrize("cut", [date(2026, 11, 3), date(2026, 11, 25), date(2026, 12, 9)])
def test_no_look_ahead_as_of_equals_a_frame_that_ends_there(sym, cut):
    full = FX.meta(sym)
    df = full["frame"]
    short = {"frame": df[[ts.date() <= cut for ts in df.index]], "cached_at": FX.epoch_et(cut, 20)}
    a = _all_rows(BR.closed(full, as_of=cut), _ctx(sym))
    b = _all_rows(BR.closed(short), _ctx(sym))
    assert [_core(x) for x in a] == [_core(x) for x in b]
    assert [x["facts"].get("flag_start") for x in a] == [x["facts"].get("flag_start") for x in b]


def test_adding_later_bars_leaves_a_cross_date_unchanged():
    df = add(pp_base(), [(44.7, 43.9, 44.6, 6e6)])
    a = PP.read(df, {"symbol": "SYN"})
    longer = add(df, [(44.9, 44.4, 44.7, 1e6)] * 3)
    cut = df.index[-1].date()
    b = PP.read(BR.closed({"frame": longer, "cached_at": FX.epoch_et(longer.index[-1].date(), 20)}, as_of=cut),
                {"symbol": "SYN"})
    assert _core(a) == _core(b)
    c = PP.read(longer, {"symbol": "SYN"})
    assert c["cross"]["first_cross"] == a["cross"]["first_cross"] and c["pivot"] == a["pivot"]


def test_developing_bar_enters_no_measure():
    m = FX.meta("FAST")
    early = {"frame": m["frame"], "cached_at": FX.epoch_et(FX.AS_OF, 12, 59)}
    df2 = m["frame"].copy()
    df2.iloc[-1, df2.columns.get_loc("high")] *= 3
    df2.iloc[-1, df2.columns.get_loc("volume")] *= 50
    early2 = {"frame": df2, "cached_at": early["cached_at"]}
    a = CT.read(BR.closed(early), _ctx("FAST"))
    b = CT.read(BR.closed(early2), _ctx("FAST"))
    assert [_core(x) for x in a] == [_core(x) for x in b]
    w5 = a[0]["facts"]["weeks"]
    assert w5[-1]["start"] == "2026-12-14", "the 12-21 week is developing at 12:59 and is not in the window"
    assert a[0]["facts"]["developing"]["start"] == "2026-12-21"
    assert all(x["close_date"] == "2026-12-23" for x in a), "the partial bar is not a closed bar"


def test_gap_eight_months_ago_changes_nothing():
    m = FX.meta("CALY")
    df = m["frame"]
    g = {"frame": df[[ts.date() != date(2026, 4, 15) for ts in df.index]], "cached_at": m["cached_at"]}
    for fn in (CT.read_5w, CT.read_mo, CH.read):
        a, b = fn(BR.closed(m), _ctx("CALY")), fn(BR.closed(g), _ctx("CALY"))
        assert (a["rule"], a["state"], a["pivot"], a["stop"], (a["cross"] or {}).get("state")) == \
               (b["rule"], b["state"], b["pivot"], b["stop"], (b["cross"] or {}).get("state")), fn


def test_empty_or_missing_history_is_unreadable_not_zero():
    for c in (BR.closed(None), {"closed": None, "partial": None, "reason": "no history"}):
        for r in _all_rows(c, {"symbol": "NONE"}):
            assert r["state"] == "unreadable" and r["reasons"], r["rule"]


# ════════════════════════════════════════════ section 4: the screens ══════════════════════════════════════════
def test_one_month_is_eight_of_eight_with_the_five_month_read_false():
    r = SC.read_s1m(_closed("VRDN"), _ctx("VRDN"))
    assert r["state"] == "pool" and r["facts"]["template"]["five_month"] is False
    assert SC.read_s5m(_closed("VRDN"), _ctx("VRDN"))["state"] == "none"


def test_five_month_is_eight_of_eight_with_the_five_month_read_true():
    r = SC.read_s5m(_closed("CUZ"), _ctx("CUZ"))
    assert r["state"] == "pool" and r["facts"]["template"]["five_month"] is True and "subset of 8/8" in r["tags"]
    assert SC.read_s1m(_closed("CUZ"), _ctx("CUZ"))["state"] == "none"


def test_rs_is_always_overwritten_from_the_scan():
    lo = SC.read_s5m(_closed("CUZ"), _ctx("CUZ", rs=50))
    assert lo["state"] == "none" and SC.RS_CHECK in lo["facts"]["template"]["fails"]
    assert SC.read_s5w(_closed("CUZ"), _ctx("CUZ", rs=50))["state"] == "pool", "RS is relaxed on the wide screen"


def test_rs_unknown_is_seven_of_seven_known_never_a_fail():
    r = SC.read_s5m(_closed("CUZ"), _ctx("CUZ", rs=None))
    assert r["state"] == "pool" and "RS unknown" in r["tags"]
    assert r["facts"]["template"]["text"].startswith("7 of 7 known")


def test_five_month_unknown_under_309_bars():
    df = FX.frame("CUZ").iloc[-280:]
    t = SC.template(df, 80)
    assert t["known"] and t["five_month"] is None
    r = SC.read_s1m(df, {"symbol": "CUZ", "rs": 80})
    if t["pass_all"]:
        assert r["state"] == "pool" and any(x.startswith("5-month read unknown") for x in r["tags"])
    assert SC.read_s5m(df, {"symbol": "CUZ", "rs": 80})["state"] == "none"


def test_wide_screen_tags_eight_to_ten_under_the_fifty_day():
    r = SC.read_s5w(_closed("GO"), _ctx("GO"))
    assert r["state"] == "pool" and any("under the 50-day (8–10%)" in t for t in r["tags"])
    assert r["facts"]["rs_relaxed"] is True


def test_wide_screen_limit_is_read_from_rules():
    with R.patched("SST-S5W", "below_ma50_max_pct", 5):
        r = SC.read_s5w(_closed("GO"), _ctx("GO"))
        assert r["state"] == "none" and "over 5%" in r["reasons"][0]


def test_template_under_220_bars_is_unreadable():
    df = FX.frame("CUZ").iloc[-200:]
    for r in SC.read(df, {"symbol": "CUZ", "rs": 80}):
        assert r["state"] == "unreadable" and "no template read" in r["reasons"][0]


def test_template_count_is_printed_on_pattern_rows_never_used_to_drop():
    rr = PP.read(_closed("REPL"), _ctx("REPL"))
    assert rr["facts"]["template"]["text"].startswith("8/8")
    sm = PP.read(_closed("SMMT"), _ctx("SMMT"))
    assert sm["facts"]["template"]["text"].startswith("6/8, fails") and sm["state"] == "watch"
    ch = CH.read(_closed("CALY"), _ctx("CALY"))
    assert ch["facts"]["template"]["text"].startswith("7/8, fails")


# ════════════════════════════════════════════ reads only ══════════════════════════════════════════════════════
def test_detectors_never_fetch_or_write(monkeypatch):
    from sepa import prices

    def boom(*a, **k):
        raise AssertionError("no fetch, no write")

    for name in ("load_prices", "_get_mongo", "bulk_cached_frames"):
        if hasattr(prices, name):
            monkeypatch.setattr(prices, name, boom)
    for sym in ("VRDN", "CALY", "CUZ"):
        _all_rows(BR.closed(FX.meta(sym)), _ctx(sym))


def test_detectors_do_not_import_the_live_scanner_or_trade_paths():
    import ast
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "sepa" / "short_term"
    banned = ("sepa.scanner", "setups", "trading", "push", "chart_maps", "sepa.cheat", "sepa.market_regime")
    for f in ("power_play_book", "cheat_book", "contraction", "screens", "cross"):
        tree = ast.parse((root / f"{f}.py").read_text())
        for node in ast.walk(tree):
            mods = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                mods = [(node.module or "")] + [f"{node.module}.{a.name}" for a in node.names]
            for m in mods:
                assert not any(m == b or m.startswith(b + ".") for b in banned), (f, m)


def test_never_the_b_word_in_detector_text():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "sepa" / "short_term"
    for f in ("power_play_book", "cheat_book", "contraction", "screens", "cross"):
        assert "bounce" not in (root / f"{f}.py").read_text().lower(), f


# ════════════════════════════════════════════ refix 2026-12-24 ════════════════════════════════════════════════
# Finding WP-2/WP-4 #1: a frame whose last closed bar is older than the last session never reads as a fresh break.
def _stale_buy_ready():
    """The synthetic power play of `test_possible_split_blocks_buy_ready_only`: Buy-ready on its own last bar."""
    return add(pp_base(), [(44.7, 43.9, 44.6, 6e6)])


def test_stale_frame_is_unreadable_in_every_section_1_to_4_detector():
    df = _stale_buy_ready()
    last = df.index[-1].date()
    assert PP.read(df, {"symbol": "SYN"})["state"] == "buy_ready", "control: Buy-ready with no session given"
    assert PP.read(df, {"symbol": "SYN", "session": last})["state"] == "buy_ready", "control: fresh on its session"
    later = date(2026, 12, 24)
    assert last < later
    rows = [PP.read(df, {"symbol": "SYN", "session": later}), CH.read(df, {"symbol": "SYN", "session": later})]
    rows += CT.read(df, {"symbol": "SYN", "session": later}) + SC.read(df, {"symbol": "SYN", "rs": 90,
                                                                          "session": later})
    assert len(rows) == 7
    for r in rows:
        assert r["state"] == "unreadable", r["rule"]
        assert r["reasons"][0].startswith(X.STALE + ":") and later.isoformat() in r["reasons"][0], r["reasons"]
        assert r["pivot"] is None and r["stop"] is None and r["cross"] is None


def test_NEGATIVE_stale_reason_is_none_without_a_session_or_on_the_session():
    b = X.Bars(_stale_buy_ready())
    assert X.stale_reason(b, {}) is None and X.stale_reason(b, None) is None
    assert X.stale_reason(b, {"session": b.days[-1]}) is None
    assert X.stale_reason(b, {"session": b.days[-1].isoformat()}) is None
    assert X.stale_reason(b, {"session": b.days[-1] + timedelta(days=1)}).startswith(X.STALE)
    assert X.stale_reason(b, {"session": "not a date"}) is None


# Finding WP-2 #2: the split read spans the earliest run low of every window, not only the current one.
def _pp_jump_then_break(jump: bool, run_n: int, flag_n: int) -> pd.DataFrame:
    """200 flat sessions at 20, a `run_n`-session run whose FIRST day is a +101% jump (or a smooth ramp), a
    `flag_n`-session flag at 43.2 whose low (40.5) is its last day, then a break on 5M. After the break the current
    flag restarts on the break day, and its 40-session low is the flag low: the jump is outside that span."""
    run = ([40.2] + lin(run_n - 1, 40.4, 44.0)) if jump else lin(run_n + 1, 20.0, 44.0)[1:]
    c = [20.0] * 200 + run + [43.2] * (flag_n - 1) + [40.5] + [44.6]
    v = [1e6] * 200 + [3e6] * run_n + [0.8e6] * flag_n + [5e6]
    return frame(c, v, pad=0, highs=[x * 1.005 for x in c], lows=[x * 0.995 for x in c], start=100)


@pytest.mark.parametrize("run_n,flag_n", [(32, 20), (37, 26)])
def test_NEGATIVE_a_one_day_double_in_an_earlier_windows_run_is_never_buy_ready(run_n, flag_n):
    df = _pp_jump_then_break(True, run_n, flag_n)
    b = X.Bars(df)
    cur = PP.pattern_at(b, b.n - 1)
    old_span = X.split_read(b, cur["low_i"] - R.param("SST-PP", "run_vol_prior_sessions"), None)
    assert old_span["possible"] == [], "the current window's span alone misses the jump (the defect)"
    r = PP.read(df, {"symbol": "SYN"})
    assert r["state"] == "watch" and "possible split" in r["tags"], (r["state"], r["tags"], r["reasons"])
    assert any(x.startswith("possible split on") and "2.01×" in x for x in r["reasons"])


@pytest.mark.parametrize("run_n,flag_n", [(32, 20), (37, 26)])
def test_the_same_shape_with_no_jump_is_buy_ready(run_n, flag_n):
    r = PP.read(_pp_jump_then_break(False, run_n, flag_n), {"symbol": "SYN"})
    assert r["state"] == "buy_ready" and "possible split" not in r["tags"], (r["state"], r["reasons"])


def test_a_split_on_file_in_an_earlier_windows_run_is_unreadable():
    df = _pp_jump_then_break(True, 32, 20)
    jump_day = df.index[200].date().isoformat()
    r = PP.read(df, {"symbol": "SYN", "splits": [{"execution_date": jump_day, "split_from": 2, "split_to": 1}]})
    assert r["state"] == "unreadable" and "split on file" in r["reasons"][0]
