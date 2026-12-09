"""volbase WP-F — the pure feature + outcome library (scripts/volbase_features.py). Mongo-free, no network."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

from chart_maps.gajjala import bars as B
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import divergence as DV
from chart_maps.gajjala import ledger as L
from chart_maps.gajjala import run_bases as RB
from chart_maps.gajjala import time_windows as TW
from chart_maps.gajjala_watch import constants as WC
from chart_maps.gajjala_watch import runseat as RS_
from scripts import gajjala_study as S
from scripts import volbase_features as VF

UTC = timezone.utc
_R = Path(__file__).parent / "fixtures" / "gajjala" / "replay_cache_2026_10_12" / "minutes"
SESSION = "2026-12-01"


def _load(d, s):
    j = json.loads((_R / d / f"{s}.json").read_text())
    idx = pd.to_datetime(j["t"], unit="ms")
    return pd.DataFrame({"open": j["o"], "high": j["h"], "low": j["l"], "close": j["c"], "volume": j["v"]}, index=idx)


def _mins(session=SESSION, start="04:00", end="20:00", vol=1000.0, px=1.0):
    """A synthetic as-printed minute day (naive UTC STARTs), one bar a minute."""
    lo = S.utc_naive(pd.Timestamp(f"{session} {start}", tz="America/New_York"))
    hi = S.utc_naive(pd.Timestamp(f"{session} {end}", tz="America/New_York"))
    idx = pd.date_range(lo, hi, freq="1min", inclusive="left")
    n = len(idx)
    return pd.DataFrame({"open": [px] * n, "high": [px * 1.01] * n, "low": [px * 0.99] * n, "close": [px] * n,
                         "volume": [vol] * n}, index=idx)


def _clock(hhmm, kind="potential", session=SESSION):
    T = S.utc_naive(pd.Timestamp(f"{session} {hhmm}", tz="America/New_York"))
    T0 = T - pd.Timedelta(minutes=5) if kind == "aplus" else T
    return {"T": T, "T0": T0, "T_et": f"{session} {hhmm}", "j": 0}


# ── windows ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_window_uses_minute_starts_half_open():
    m = _mins()
    lo, hi = _clock("10:00")["T"] - pd.Timedelta(minutes=60), _clock("10:00")["T"]
    w = VF.window_sum(m, lo, hi)
    assert w["n_min"] == 60 and w["v"] == 60_000.0


def test_NEGATIVE_minute_starting_at_hi_is_out():
    m = _mins()
    hi = _clock("10:00")["T"]
    assert VF.window_sum(m, hi - pd.Timedelta(minutes=1), hi)["n_min"] == 1
    assert VF.window_sum(m, hi, hi)["n_min"] == 0


def test_NEGATIVE_bars_at_or_after_T_change_no_feature():
    m = _mins()
    ck = _clock("11:00")
    base = VF.volume_features(m[m.index < ck["T"]], ck, SESSION, flt=5e6, kind="potential")
    mut = m.copy()
    mut.loc[mut.index >= ck["T"], "volume"] = 9e9
    assert VF.volume_features(mut, ck, SESSION, flt=5e6, kind="potential") == base


def test_aplus_T0_excludes_entry_bar_and_only_break_moves():
    m = _mins()
    ck = _clock("11:00", kind="aplus")
    a = VF.volume_features(m, ck, SESSION, kind="aplus")
    mut = m.copy()
    mut.loc[(mut.index >= ck["T0"]) & (mut.index < ck["T"]), "volume"] = 50_000.0
    b = VF.volume_features(mut, ck, SESSION, kind="aplus")
    moved = {k for k in a if a[k] != b[k]}
    assert moved == {"v_break", "brk_x"}
    assert a["v60"] == 60_000.0 and b["v_break"] == 250_000.0


def test_NEGATIVE_float_missing_zero_nonfinite_rot_none():
    m = _mins()
    ck = _clock("11:00")
    for f in (None, 0, float("nan"), float("inf"), -5):
        x = VF.volume_features(m, ck, SESSION, flt=f, kind="potential")
        assert x["rot60"] is None and x["rot_sess"] is None
    assert VF.volume_features(m, ck, SESSION, flt=1e6, kind="potential")["rot60"] == pytest.approx(0.06)


def test_acc_dry_peak_and_first_sighting():
    m = _mins()
    m.loc[m.index < _clock("09:00")["T"], "volume"] = 3000.0
    ck = _clock("11:00")
    x = VF.volume_features(m, ck, SESSION, kind="potential", first_T=_clock("10:00")["T"])
    assert x["acc"] == pytest.approx(1.0)
    assert x["peak60"] == pytest.approx(180_000.0)
    assert x["dry60"] == pytest.approx(60_000.0 / 180_000.0)
    assert x["fs_v60"] == pytest.approx(60_000.0)
    assert VF.volume_features(m, ck, SESSION, kind="potential", first_T=ck["T"])["fs_v60"] is None


# ── rvol ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _prior(n, vol=500.0):
    days = pd.bdate_range(end="2026-11-30", periods=n)
    return [(d.date().isoformat(), _mins(d.date().isoformat(), vol=vol)) for d in days]


def test_rvol_same_clock_mean():
    m = _mins(vol=1000.0)
    ck = _clock("11:00")
    x = VF.rvol_features(m, _prior(VF.RVOL_SESSIONS), ck, SESSION)
    assert x["rvol60"] == pytest.approx(2.0) and x["rvol30"] == pytest.approx(2.0)


def test_NEGATIVE_rvol_own_session_never_in_baseline_and_short_history_none():
    m = _mins(vol=1000.0)
    ck = _clock("11:00")
    pr = _prior(VF.RVOL_SESSIONS - 1) + [(SESSION, _mins(vol=1e9))]
    assert VF.rvol_features(m, pr, ck, SESSION) == {"rvol60": None, "rvol30": None, "rvol_day": None}


def test_NEGATIVE_rvol_no_print_session_counts_zero():
    m = _mins(vol=1000.0)
    ck = _clock("11:00")
    pr = _prior(VF.RVOL_SESSIONS)
    pr[0] = (pr[0][0], None)
    x = VF.rvol_features(m, pr, ck, SESSION)
    assert x["rvol60"] == pytest.approx(60_000 / (500 * 60 * (VF.RVOL_SESSIONS - 1) / VF.RVOL_SESSIONS))


def test_listed_prior_drops_sessions_before_the_first_print():
    pr = _prior(VF.RVOL_SESSIONS)
    first = pr[6][0]
    got = VF.listed_prior(pr, first)
    assert [d for d, _ in got] == [d for d, _ in pr[6:]]
    assert VF.listed_prior(pr, pr[0][0]) == pr                         # listed before the window: nothing dropped
    m = _mins(vol=1000.0)
    assert VF.rvol_features(m, got, _clock("11:00"), SESSION) == {"rvol60": None, "rvol30": None, "rvol_day": None}


def test_NEGATIVE_listed_prior_never_printed_is_empty_and_keeps_a_later_no_print_session():
    pr = _prior(VF.RVOL_SESSIONS)
    assert VF.listed_prior(pr, None) == []
    pr[5] = (pr[5][0], None)                                           # a no-print session AFTER the listing stays (0)
    assert len(VF.listed_prior(pr, pr[0][0])) == VF.RVOL_SESSIONS


# ── clock strata ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_clock_stratum_bounds():
    assert VF.clock_stratum("2026-12-01 10:25") == "first_hour"
    assert VF.clock_stratum("2026-12-01 10:30") == "rest"
    assert VF.clock_stratum("2026-12-01 15:00") == "h15"
    assert VF.clock_stratum("2026-12-01 16:00") == "rest"


def test_clock_stratum_reads_time_windows(monkeypatch):
    monkeypatch.setattr(TW, "W1_BUCKET", "first hour 09:30-10:00")
    assert VF.clock_stratum("2026-12-01 10:25") == "rest"


def test_NEGATIVE_no_clock_literal_in_source():
    src = Path(VF.__file__).read_text()
    assert "10:30" not in src and "15:00" not in src


def test_potential_first_hour_iff_crosses_open():
    m = _mins()
    fr = B.build_frames("X", SESSION, pd.Timestamp(f"{SESSION} 23:59", tz="UTC"), None, m)
    F = RB.frame_of(fr)
    seen = 0
    for j in F.today:
        hm = F.t[j][11:16]
        if not ("09:35" <= hm <= "16:00"):
            continue
        ck = VF.clock_at(F, j, "potential", SESSION)
        assert (ck["stratum"] == "first_hour") == ck["crosses_open"], hm
        seen += 1
    assert seen > 70


# ── base counts ──────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def wff():
    at = datetime(2026, 10, 9, 23, 59, tzinfo=UTC)
    return VF.ring_frames("WFF", "2026-10-09", at, _load("2026-10-08", "WFF"), _load("2026-10-09", "WFF"), None)


def test_D0_equals_shipped_and_claim_fields(wff):
    assert VF.RB_DEFS["D0"] == {"RUN_BASE_MIN_BARS": GC.RUN_BASE_MIN_BARS, "RUN_BASE_RESTART": GC.RUN_BASE_RESTART}
    F = RB.frame_of(wff)
    for j in list(F.today)[::7]:
        ck = VF.clock_at(F, j, "potential", "2026-10-09")
        st = RB.claim_fields(wff, F.t[j])
        k = VF._base_of(wff, F, ck)
        assert (k["n"], k["forming"]) == (st["run_base_n"], st["run_base_forming"])


def test_base_features_card_and_day(wff):
    ck = VF.ring_clock(wff, "potential")
    k = VF.base_features(wff, ck)
    assert set(k) == set(VF.RB_DEFS)
    # the 11-15 doc row (test_gajjala_run_bases): WFF 10-09 at the close = n 1, forming → the chip says 2nd base
    assert (k["D0"]["n"], k["D0"]["forming"], k["D0"]["card"]) == (1, True, 2)


def test_NEGATIVE_rb_definition_restores_even_on_exception():
    before = {k: getattr(GC, k) for k in VF.RB_SWITCHES}
    with pytest.raises(ZeroDivisionError):
        with VF.rb_definition("D3"):
            assert GC.RUN_BASE_MIN_BARS == GC.K4_BF_PULL_MIN and GC.RUN_BASE_RESTART is False
            1 / 0
    assert {k: getattr(GC, k) for k in VF.RB_SWITCHES} == before


def test_NEGATIVE_rb_definition_off_main_thread_raises_untouched():
    before = {k: getattr(GC, k) for k in VF.RB_SWITCHES}
    got = []

    def run():
        try:
            with VF.rb_definition("D1"):
                got.append("entered")
        except RuntimeError:
            got.append("raised")
    t = threading.Thread(target=run)
    t.start()
    t.join()
    assert got == ["raised"]
    assert {k: getattr(GC, k) for k in VF.RB_SWITCHES} == before


# ── outcomes ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _bars(rows):
    return [(pd.Timestamp(t, tz="America/New_York").tz_convert("UTC").to_pydatetime(), o, h, l, c)
            for t, o, h, l, c in rows]


def _alert(trigger=1.0, stop=0.9, at="2026-12-01 10:00:40"):
    return {"id": "a", "date": SESSION, "symbol": "X", "setup": "bull_flag", "kind": "potential",
            "at_utc": pd.Timestamp(at, tz="America/New_York").tz_convert("UTC").to_pydatetime(),
            "trigger": trigger, "stop": stop, "plan": "ok", "r": trigger - stop}


def test_outcomes_win_and_grade_unchanged():
    bars = _bars([(f"{SESSION} 10:01", 0.99, 1.0, 0.98, 0.99), (f"{SESSION} 10:02", 1.0, 1.05, 0.99, 1.04),
                  (f"{SESSION} 10:03", 1.04, 1.2, 1.03, 1.15)])
    al = _alert()
    o = VF.outcomes(al, bars)
    g = L.grade(al, bars, L.session_bounds(SESSION, al["at_utc"]), GC.LEDGER_HORIZONS[0])
    assert o["g"] == g and o["outcome"] == "win" and o["filled"] and o["entry"] == g["entry"] == "filled"
    risk = o["fill_px"] - 0.9
    assert o["R_gross"] == pytest.approx((g["target_px"] - o["fill_px"]) / risk)
    assert o["R_net"] == pytest.approx(DV.net_pct(g["target_px"], o["fill_px"]) / 100 * o["fill_px"] / risk)
    assert o["mfe_R"] == pytest.approx(g["best_pct"] / 100 * o["fill_px"] / risk)


def test_stop_is_minus_one_gross_and_gap_twin_not_better():
    bars = _bars([(f"{SESSION} 10:02", 1.0, 1.01, 0.99, 1.0), (f"{SESSION} 10:03", 0.85, 0.86, 0.80, 0.82)])
    o = VF.outcomes(_alert(), bars)
    assert o["outcome"] == "loss" and o["stop_out"] is True
    assert o["R_gross"] == pytest.approx(-1.0)
    assert o["R_gap_gross"] <= o["R_gross"]
    assert o["R_net"] < o["R_gross"]


def test_NEGATIVE_no_entry_is_not_a_trade():
    bars = _bars([(f"{SESSION} 10:01", 0.95, 0.96, 0.94, 0.95)])
    o = VF.outcomes(_alert(), bars)
    assert o["filled"] is False and o["R_gross"] is None and o["R_net"] is None
    assert o["entry"] != "filled" and o["entry"] == o["g"]["entry"]


def test_win15_boundary_reads_owner_number():
    assert VF.WIN_PCT is WC.RUNNERS_SEAT_APLUS_PCT
    trig = 1.0
    at_bar = trig * (100 + WC.RUNNERS_SEAT_APLUS_PCT) / 100
    for hi, want in ((at_bar, True), (at_bar - 0.0001, False)):
        bars = _bars([(f"{SESSION} 10:02", 1.0, 1.0, 0.95, 1.0), (f"{SESSION} 10:30", 1.0, hi, 0.95, 1.0)])
        o = VF.outcomes(_alert(stop=0.5), bars)
        assert o["win15"] is want
        assert RS_.reaches(hi, trig) is want


def test_net_R_equals_house_cost_line():
    assert VF.net_R(1.2, 1.0, 0.9) == pytest.approx(DV.net_pct(1.2, 1.0) / 100 * 1.0 / 0.1)
    assert VF.net_R(1.2, 1.0, 1.0) is None


def _stored_of(o, **kw):
    st = {k: o["g"].get(k) for k in ("entry", "outcome", "fill_px", "exit_t")}
    st.update(kw)
    return st


def test_regrade_fill_px_equal_at_four_decimals_is_kept():
    assert VF.FILL_PX_DP == 4
    assert VF.same_fill_px(0.12341, 0.12344) is True
    assert VF.same_fill_px(0.1234, 0.12340000001) is True
    assert VF.same_fill_px(None, None) is True
    bars = _bars([(f"{SESSION} 10:01", 0.99, 1.0, 0.98, 0.99), (f"{SESSION} 10:02", 1.0, 1.05, 0.99, 1.04),
                  (f"{SESSION} 10:03", 1.04, 1.2, 1.03, 1.15)])
    o0 = VF.outcomes(_alert(), bars)
    fp = o0["g"]["fill_px"]
    o = VF.outcomes(_alert(), bars, stored_same=_stored_of(o0, fill_px=fp + 0.00002))
    assert o["regrade_equal"] is True
    assert VF.outcomes(_alert(), bars, stored_same=_stored_of(o0))["regrade_equal"] is True


def test_NEGATIVE_regrade_fill_px_one_tick_apart_is_a_mismatch():
    assert VF.same_fill_px(0.1234, 0.1235) is False
    assert VF.same_fill_px(0.1234, None) is False and VF.same_fill_px(None, 0.1234) is False
    assert VF.same_fill_px("x", 0.1234) is False
    bars = _bars([(f"{SESSION} 10:01", 0.99, 1.0, 0.98, 0.99), (f"{SESSION} 10:02", 1.0, 1.05, 0.99, 1.04),
                  (f"{SESSION} 10:03", 1.04, 1.2, 1.03, 1.15)])
    o0 = VF.outcomes(_alert(), bars)
    fp = o0["g"]["fill_px"]
    assert VF.outcomes(_alert(), bars, stored_same=_stored_of(o0, fill_px=round(fp, 4) + 0.0001))["regrade_equal"] \
        is False
    assert VF.outcomes(_alert(), bars, stored_same=_stored_of(o0, outcome="loss"))["regrade_equal"] is False


# ── defer ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _frame(m, session=SESSION):
    fr = B.build_frames("X", session, pd.Timestamp(f"{session} 23:59", tz="UTC"), None, m)
    return RB.frame_of(fr)


def test_defer_first_clearing_label():
    m = _mins(vol=100.0)
    F = _frame(m)
    ck = _clock("11:00")
    base = VF.window_sum(m, ck["T"] - pd.Timedelta(minutes=60), ck["T"])["v"]
    hot = (m.index >= ck["T"]) & (m.index < ck["T"] + pd.Timedelta(minutes=15))
    m2 = m.copy()
    m2.loc[hot, "volume"] = 1000.0
    m2.loc[hot, "close"] = 1.3
    F2 = _frame(m2)
    cut = base + 14 * 900.0
    d = VF.defer(ck, "potential", F2, m2, cut, trigger=1.2, stop=1.0, session=SESSION)
    assert d["defer_t"] == f"{SESSION} 11:15" and d["wait_min"] == 15
    assert d["px"] == pytest.approx(1.3)
    assert d["px_vs_trigger_R"] == L.r_past(1.2, 1.0, d["px"])
    assert d["past_target"] == (d["px_vs_trigger_R"] >= GC.LEDGER_R_MULT)


def test_NEGATIVE_defer_never_and_no_bar_at_or_before_T():
    m = _mins(vol=100.0)
    F = _frame(m)
    ck = _clock("11:00")
    d = VF.defer(ck, "potential", F, m, 1e12, trigger=1.2, stop=1.0, session=SESSION)
    assert d["never"] is True and d["px"] is None and d["px_vs_trigger_R"] is None and d["defer_t"] is None
    d0 = VF.defer(ck, "potential", F, m, 0.0, trigger=1.2, stop=1.0, session=SESSION)
    assert d0["defer_t"] == f"{SESSION} 11:05"


def test_NEGATIVE_defer_half_day_ends_at_close():
    day = "2026-11-27"
    m = _mins(day, vol=100.0)
    m.loc[m.index >= S.utc_naive(pd.Timestamp(f"{day} 13:00", tz="America/New_York")), "volume"] = 1e9
    F = _frame(m, day)
    ck = _clock("11:00", session=day)
    d = VF.defer(ck, "potential", F, m, 1e8, trigger=1.2, stop=1.0, session=day)
    assert d["never"] is True


# ── matched bars ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_matched_bars_never_near_a_ring_and_stop_matched(wff):
    today = _load("2026-10-09", "WFF")
    F = _frame(today, "2026-10-09") if False else RB.frame_of(wff)
    T = F.df.index[list(F.today)[40]]
    unit = {"id": "u", "symbol": "WFF", "date": "2026-10-09", "kind": "aplus", "trigger": 14.4, "stop": 10.68,
            "T": T}
    rings = [T]
    out = VF.matched_bars(unit, F, today, rings)
    step = pd.Timedelta(minutes=5)
    for mb in out:
        lab = pd.Timestamp(F.df.index[F.t.index(mb["entry_bar_t"])])
        assert abs(lab - T) > step
        assert mb["stop"] == S.matched_stop(mb["trigger"], S.event_risk_pct({"trigger": 14.4, "stop": 10.68}))
    assert len(out) <= S.PLACEBO_PER_EVENT


# ── pins ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_constant_identity_pins():
    assert VF.RVOL_SESSIONS is GC.DIVERGING_BAR_VOL_LOOKBACK
    assert VF.RB_DEFS["D1"]["RUN_BASE_MIN_BARS"] is GC.K4_BF_PULL_MIN
    assert VF.RB_DEFS["D2"]["RUN_BASE_MIN_BARS"] is GC.K4_HF_BASE_MIN


def test_no_b_word():
    assert "bounce" not in Path(VF.__file__).read_text().lower()
