"""Pure-function tests for scripts/aplus_multiday_patterns.py (hermetic: no network, no Mongo).

Negative cases included: no bars, a split day, a name with no float, a stored-vs-computed label mismatch.
"""
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest

from scripts import aplus_multiday_patterns as M

UTC = timezone.utc


def _days(n, start=date(2026, 9, 1)):
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _flat_panel(days, px=2.0, vol=1_000_000.0):
    return {d: (px, px * 1.02, px * 0.98, px, vol) for d in days}


# ── day-bar dating ──
def test_day_bar_dated_by_utc_date_0500_and_0200():
    t05 = datetime(2026, 12, 4, 5, 0, tzinfo=UTC).timestamp() * 1000
    t02 = datetime(2026, 12, 8, 2, 0, tzinfo=UTC).timestamp() * 1000
    assert M.bar_date_utc(t05) == date(2026, 12, 4)
    assert M.bar_date_utc(t02) == date(2026, 12, 8)      # an ET conversion would say 12-07


# ── splits / adjustment ──
def test_reverse_split_adjusts_prices_before_execution_only():
    sp = [{"execution_date": "2026-10-05", "split_from": 10, "split_to": 1}]
    raw = {date(2026, 10, 2): (0.3, 0.3, 0.3, 0.3, 1000.0), date(2026, 10, 5): (3.0, 3.0, 3.0, 3.0, 100.0)}
    adj = M.adjust_daily(raw, sp)
    assert adj[date(2026, 10, 2)][3] == pytest.approx(3.0)
    assert adj[date(2026, 10, 2)][4] == pytest.approx(100.0)
    assert adj[date(2026, 10, 5)][3] == pytest.approx(3.0)
    assert M.split_factor_after(sp, date(2026, 10, 5)) == 1.0


def test_split_between_bounds():
    sp = [{"execution_date": "2026-10-05", "split_from": 1, "split_to": 2}]
    assert M.split_between(sp, date(2026, 10, 2), date(2026, 10, 5))
    assert not M.split_between(sp, date(2026, 10, 5), date(2026, 10, 9))
    assert not M.split_between(None, date(2026, 10, 1), date(2026, 10, 9))


def test_last_reverse_split_counts_sessions_and_ignores_forward_and_future():
    days = _days(80)
    cal = M.Cal(days)
    D = days[70]
    rs = [{"execution_date": days[60].isoformat(), "split_from": 20, "split_to": 1}]
    fwd = [{"execution_date": days[65].isoformat(), "split_from": 1, "split_to": 2}]
    fut = [{"execution_date": days[75].isoformat(), "split_from": 10, "split_to": 1}]
    assert M.last_reverse_split(rs, D, cal) == 10
    assert M.last_reverse_split(fwd, D, cal) is None
    assert M.last_reverse_split(fut, D, cal) is None
    assert M.last_reverse_split([], D, cal) is None


# ── costs on as-traded prices ──
def test_net_raw_reverse_split_inside_hold_equals_hand_computation():
    from chart_maps.stockfessor import rules as SFR
    e, x_raw, ratio = 0.50, 6.00, 1 / 10            # 1-for-10 inside the hold; $0.60 per original share
    ce = SFR.SF_COST_BPS + SFR.SF_SLIP_USD / e
    cx = SFR.SF_COST_BPS + SFR.SF_SLIP_USD / x_raw   # the exit slip on the price actually traded ($6), not $0.60
    want = (0.60 * (1 - cx) - e * (1 + ce)) / e * 100
    assert M.net_raw(e, x_raw, ratio) == pytest.approx(want)


def test_net_raw_bad_inputs():
    assert M.net_raw(None, 1.0) is None
    assert M.net_raw(1.0, 0) is None


# ── daily features ──
def test_daily_features_no_bars_all_none():
    f = M.daily_features({}, date(2026, 10, 20))
    assert f["n_hist"] == 0
    assert all(f[k] is None for k in M.DAILY_KEYS if k != "n_hist")


def test_daily_features_point_in_time_future_bar_moves_nothing():
    days = _days(70)
    D = days[65]
    panel = _flat_panel(days)
    a = M.daily_features(panel, D)
    spiked = dict(panel)
    spiked[days[66]] = (50.0, 90.0, 40.0, 80.0, 9e9)
    spiked[D] = (40.0, 60.0, 30.0, 55.0, 9e9)
    b = M.daily_features(spiked, D)
    assert a == b


def test_daily_features_runup_and_big_days():
    days = _days(70)
    panel = _flat_panel(days)
    panel[days[60]] = (2.0, 3.2, 2.0, 3.0, 5e6)        # a +50% close day
    for d in days[61:65]:
        panel[d] = (3.0, 3.06, 2.94, 3.0, 1e6)
    f = M.daily_features(panel, days[65])
    assert f["n_big_20"] == 1
    assert f["days_since_big"] == 5
    assert f["runup_20"] == pytest.approx((3.0 / 1.96 - 1) * 100)


# ── minute features ──
def _mb(t, o, h, l, c, v):           # noqa: E741
    return (t, o, h, l, c, v, None)


def test_minute_features_no_bars():
    f = M.minute_features([], datetime(2026, 11, 2, 15, 0, tzinfo=UTC), 1.0, 1e6, None)
    assert all(v is None for v in f.values())


def test_minute_features_spike_after_t_star_moves_nothing_and_no_float():
    t0 = datetime(2026, 11, 2, 14, 30, tzinfo=UTC)       # 09:30 ET
    bars = [_mb(t0 + timedelta(minutes=i), 1.0, 1.01, 0.99, 1.0, 1000.0) for i in range(30)]
    ts = t0 + timedelta(minutes=20)
    a = M.minute_features(bars, ts, 0.8, 1e6, None)
    spiked = bars + [_mb(ts + timedelta(minutes=1), 5.0, 9.0, 5.0, 8.0, 1e9)]
    spiked[20] = _mb(ts, 5.0, 9.0, 5.0, 8.0, 1e9)       # the bar STARTING at t* ends after t* → unseen
    b = M.minute_features(spiked, ts, 0.8, 1e6, None)
    assert a == b
    assert a["rotation_t"] is None                        # no float → no rotation, never a guess
    assert a["chg_at_t"] == pytest.approx(25.0)


def test_minute_features_with_float():
    t0 = datetime(2026, 11, 2, 14, 30, tzinfo=UTC)
    bars = [_mb(t0 + timedelta(minutes=i), 1.0, 1.0, 1.0, 1.0, 1000.0) for i in range(10)]
    f = M.minute_features(bars, t0 + timedelta(minutes=10), 1.0, 1e6, 1e5)
    assert f["rotation_t"] == pytest.approx(10000 / 1e5)


# ── forward outcomes / survivorship ──
def test_daily_forward_gone_marked_at_last_close_never_none():
    days = _days(30)
    cal = M.Cal(days)
    D = days[10]
    adj = {d: (1.0, 1.1, 0.9, 1.0, 1.0) for d in days[:14]}   # stops printing after D+3
    out = M.daily_forward(adj, cal, D, 1.0, days[-1])
    assert out["cl_d5"] == pytest.approx(0.0)
    assert out["gone_d5"] is True
    assert out["gone_d3"] is False


def test_daily_forward_censored_past_last_day():
    days = _days(30)
    cal = M.Cal(days)
    D = days[-2]
    adj = {d: (1.0, 1.1, 0.9, 1.0, 1.0) for d in days}
    out = M.daily_forward(adj, cal, D, 1.0, days[-1])
    assert out["cl_d1"] is not None
    assert out["cl_d3"] is None and out["gone_d3"] is None


def test_daily_forward_no_bars():
    days = _days(30)
    out = M.daily_forward({}, M.Cal(days), days[10], 1.0, days[-1])
    assert out["cl_d0"] is None and out["hi_d5"] is None


# ── labels ──
def test_label_precedence():
    comp = {"measured": True, "passed": True}
    assert M.choose_label(False, True, comp) == (False, "stored_ledger")
    assert M.choose_label(None, False, comp) == (False, "replay_sidecar")
    assert M.choose_label(None, None, comp) == (True, "computed_same_engine")
    assert M.choose_label(None, None, {"measured": False}) == (None, "unmeasurable")


def test_parity_check_flags_mismatch_and_run_pct_drift():
    rows = [{"id": "a", "ref_passed": True, "ref_run_pct": 20.0, "got_passed": True, "got_run_pct": 20.05},
            {"id": "b", "ref_passed": True, "ref_run_pct": 20.0, "got_passed": False, "got_run_pct": 9.0},
            {"id": "c", "ref_passed": False, "ref_run_pct": 5.0, "got_passed": False, "got_run_pct": 5.3},
            {"id": "d", "ref_passed": None, "got_passed": True}]
    miss = {r["id"] for r in M.parity_check(rows)}
    assert miss == {"b", "c"}


def test_scale_gate():
    at = datetime(2026, 11, 2, 16, 0, tzinfo=UTC)
    bars = [_mb(at - timedelta(minutes=i), 1, 1, 1, 1.0, 1) for i in range(1, 30)]
    assert M.scale_gate(bars, at, 1.2) is True
    assert M.scale_gate(bars, at, 10.0) is False         # a post-split scale: excluded
    assert M.scale_gate([], at, 1.2) is None


# ── C1 eligibility ──
def test_c1_eligibility_listed_after_t_star_or_rung_before_is_never_eligible():
    ts = datetime(2026, 11, 2, 16, 0, tzinfo=UTC)
    ok = {"symbol": "AAA", "first_qualified_at": (ts - timedelta(minutes=5)).isoformat()}
    late = {"symbol": "AAA", "first_qualified_at": (ts + timedelta(minutes=5)).isoformat()}
    assert M.c1_eligible(ok, "UNIT", ts, [])
    assert not M.c1_eligible(late, "UNIT", ts, [])
    assert not M.c1_eligible(ok, "UNIT", ts, [ts - timedelta(minutes=1)])
    assert M.c1_eligible(ok, "UNIT", ts, [ts + timedelta(minutes=1)])
    assert not M.c1_eligible(dict(ok, symbol="UNIT"), "UNIT", ts, [])
    assert not M.c1_eligible({"symbol": "AAA", "first_qualified_at": None}, "UNIT", ts, [])


# ── stats ──
def test_cluster_boot_and_wilson():
    rng = np.random.default_rng(0)
    va, vb = rng.normal(1, 1, 60), rng.normal(0, 1, 60)
    ca = np.array([f"s{i % 20}" for i in range(60)])
    cb = np.array([f"s{i % 20}" for i in range(60)])
    b = M.cluster_boot_diff(va, ca, vb, cb, draws=300, seed=1)
    assert np.nanmean(b) > 0.5
    lo, hi = M.wilson(5, 10)
    assert lo < 0.5 < hi
    assert M.wilson(0, 0) == (None, None)


def test_t_bucket_edges():
    et_0945 = datetime(2026, 11, 2, 14, 45, tzinfo=UTC)  # 09:45 ET (EST)
    assert M.t_bucket(et_0945) == "a_le0945"
    assert M.t_bucket(et_0945 + timedelta(minutes=1)) == "b_0945_1030"


def test_refuse_check_rth_and_after_0830():
    et = M.ET
    with pytest.raises(M.Refused):
        M.refuse_check(datetime(2026, 12, 15, 10, 0, tzinfo=et))
    with pytest.raises(M.Refused):
        M.refuse_check(datetime(2026, 12, 15, 8, 45, tzinfo=et))
    M.refuse_check(datetime(2026, 12, 15, 1, 0, tzinfo=et))
    M.refuse_check(datetime(2026, 12, 19, 10, 0, tzinfo=et))   # Saturday
