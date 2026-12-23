"""🥇 Luk ↓ shorts — the two pure detectors (spec 2026-12-22 §3.4, package C-short-detectors).

Synthetic minute bars only, no provider: the Frames come from `tests.test_luk_detectors.frames` (the long detectors'
own in-test builder, by import). Pins: the high-of-day stop with the 5% cap only (no minimum), the strict breakdown, the
C6 rule (the rally candle is never its own breakdown candle), the C10 rule (a trigger at or over the daily 50 EMA is
listed), the late break listed, the parabolic 10× boundary, VWAP through the house engine keyed by close stamp, and the
module's purity (no push / alerts / store / run import; only 0, 1 and 100 typed).
"""
from __future__ import annotations

import ast
from pathlib import Path

import pandas as pd
import pytest

from chart_maps.luk import constants as LC
from chart_maps.luk import detectors as DT
from chart_maps.luk import shorts as SH
from daytrading.indicators import vwap_session
from tests.test_luk_detectors import D, T, frames

SRC = Path(SH.__file__).read_text(encoding="utf-8")

# prior close 100; daily 9 / 21 / 50 EMA 101 / 103 / 104; the 9 a session earlier 101.5 (falling); 3 closes under the 50
PB_FACTS = {"close": 100.0, "ema9": 101.0, "ema21": 103.0, "ema50": 104.0, "ema150": 110.0, "prev_ema9": 101.5,
            "below50_sessions": 3, "adr20_pct": 4.0, "ext_w9_adr": 1.5, "was_parabolic": False,
            "failed_breakout_date": None}
PA_FACTS = {"close": 100.0, "ema9": 90.0, "ema21": 85.0, "ema50": 80.0, "ema150": 70.0, "prev_ema9": 89.0,
            "below50_sessions": 0, "adr20_pct": 1.5, "ext_w9_adr": 10.0, "was_parabolic": True,
            "failed_breakout_date": "2026-10-20"}

# the pullback day (open 100.5): the 09:40 five-minute bar rallies to 101.2 (≥ the 9 EMA 101) with a low of 100.6,
# the 09:43 minute trades 100.4 → the 09:45 bar is the breakdown, trigger 100.6, high of day 101.2
PB = {"09:36": (100.6, 100.8, 100.6, 100.8), "09:37": (100.8, 101.2, 100.7, 101.0),
      "09:38": (101.0, 101.0, 100.8, 100.9), "09:40": (100.9, 100.9, 100.7, 100.8),
      "09:43": (100.8, 100.8, 100.4, 100.5)}
PB_OPEN = 100.5

# the parabolic day (prior close 100, open 105): the 09:33 minute closes 104.2 under the VWAP and trades 104.0 under the
# 09:32 low 105.5 → trigger 105.5, high of day 106.5
PA = {"09:31": (105.0, 106.0, 104.8, 105.8), "09:32": (105.8, 106.5, 105.5, 106.2),
      "09:33": (106.2, 106.3, 104.0, 104.2)}
PA_OPEN = 105.0


def crit_of(r: dict, key: str) -> dict:
    return next(c for c in r["criteria"] if c["key"] == key)


def pb(now: str, bars: dict = None, facts: dict = None, *, open_px: float = PB_OPEN, pre: dict = None, **kw):
    F = frames(PB if bars is None else bars, now, open_px=open_px, pre=pre)
    return SH.pullback_short(F, dict(PB_FACTS, **(facts or {})), D, **kw)


def pa(now: str, bars: dict = None, facts: dict = None, *, open_px: float = PA_OPEN, **kw):
    F = frames(PA if bars is None else bars, now, open_px=open_px)
    return SH.parabolic_short(F, dict(PA_FACTS, **(facts or {})), D, **kw)


# ── short_stop_plan ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_stop_plan_is_the_high_of_day_with_r_above_the_trigger():
    p = SH.short_stop_plan(100.0, 102.0)
    assert (p["stop"], p["stop_src"], p["too_wide"], p["why"]) == (102.0, SH.SRC_HOD, False, None)
    assert p["r_usd"] == pytest.approx(2.0) and p["risk_pct"] == pytest.approx(2.0)


def test_stop_plan_exactly_five_pct_is_not_too_wide():
    p = SH.short_stop_plan(100.0, 105.0)
    assert p["risk_pct"] == pytest.approx(5.0) and p["too_wide"] is False


def test_stop_plan_five_point_zero_one_pct_is_too_wide_with_his_sentence():
    p = SH.short_stop_plan(100.0, 105.01)
    assert p["too_wide"] is True
    assert p["why"] == "stop 5.0% above the trigger — wider than his 5% maximum"


def test_stop_plan_reads_the_cap_by_name_at_call_time(monkeypatch):
    monkeypatch.setattr(LC, "LUK_STOP_MAX_PCT", 1.0)
    assert SH.short_stop_plan(100.0, 102.0)["too_wide"] is True
    monkeypatch.setattr(LC, "LUK_SHORT_STOP_CAPPED", False)
    assert SH.short_stop_plan(100.0, 102.0)["too_wide"] is False


def test_stop_plan_a_hair_under_the_high_is_a_valid_tiny_risk_no_minimum():
    p = SH.short_stop_plan(100.0, 100.01)
    assert p["too_wide"] is False and p["r_usd"] == pytest.approx(0.01) and p["risk_pct"] == pytest.approx(0.01)


@pytest.mark.parametrize("hod", [100.0, 99.0])
def test_stop_plan_at_or_under_the_trigger_has_no_plan(hod):
    p = SH.short_stop_plan(100.0, hod)
    assert p["stop"] == hod and p["r_usd"] is None and p["risk_pct"] is None and p["too_wide"] is None


@pytest.mark.parametrize("trigger,hod", [(None, 101.0), (100.0, None), (0.0, 1.0), (float("nan"), 101.0)])
def test_stop_plan_without_inputs_is_blank(trigger, hod):
    p = SH.short_stop_plan(trigger, hod)
    assert p["stop"] is None and p["too_wide"] is None and p["r_usd"] is None


# ── first_breakdown_after ──────────────────────────────────────────────────────────────────────────────────────────
def test_first_breakdown_after_is_strict_and_skips_a_none_level():
    F = frames(PB, "09:50:45", open_px=PB_OPEN)
    f5 = F.by["5m"]
    k = f5.t.index(T("09:40"))
    j = SH.first_breakdown_after(f5, k, lambda j: f5.l[j - 1])
    assert f5.t[j] == T("09:45")
    assert SH.first_breakdown_after(f5, k, lambda j: None) is None
    assert SH.first_breakdown_after(f5, k, lambda j: f5.l[j]) is None          # an equal low never breaks


def test_first_breakdown_after_respects_the_window_end():
    F = frames(PB, "09:50:45", open_px=PB_OPEN)
    f5 = F.by["5m"]
    k = f5.t.index(T("09:40"))
    assert SH.first_breakdown_after(f5, k, lambda j: f5.l[j - 1], window_end_et=DT._open_plus(10)) is None
    assert SH.first_breakdown_after(f5, k, lambda j: f5.l[j - 1], window_end_et=DT._open_plus(15)) is not None


def test_a_break_whose_previous_bar_is_premarket_is_skipped():
    bars = {"09:31": (100.5, 100.5, 100.0, 100.1), "09:38": (100.1, 100.1, 99.9, 100.0)}
    F = frames(bars, "09:40:45", open_px=100.5)
    f5 = F.by["5m"]
    plain = SH.first_breakdown_after(f5, -1, lambda j: f5.l[j - 1])
    assert f5.t[plain] == T("09:35") and f5.session[plain - 1] != "rth"        # the bare rule would read pre-market
    j = SH.first_breakdown_after(f5, -1, SH._prev_low_level(f5))
    assert f5.t[j] == T("09:40")


# ── rth_vwap ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_rth_vwap_equals_the_house_engine_keyed_by_the_close_stamp():
    F = frames(PA, "09:40:45", open_px=PA_OPEN)
    vw = SH.rth_vwap(F)
    raw = F.raw
    et = raw.index.tz_localize("UTC").tz_convert("America/New_York")
    today = raw[[d.isoformat() == D for d in et.date]]
    eng = vwap_session(today, "rth").dropna()
    want = {(ts.tz_localize("UTC").tz_convert("America/New_York") + pd.Timedelta(minutes=1)).strftime(DT.STAMP_FMT):
            float(v) for ts, v in eng.items()}
    assert vw == pytest.approx(want)
    o, h, l, c = PA["09:31"]
    assert vw[T("09:31")] == pytest.approx((h + l + c) / 3)                  # the first regular minute anchors it
    assert T("09:30") not in vw and T("09:15") not in vw                     # no pre-market value


def test_rth_vwap_restarts_today_and_never_reads_yesterday():
    F = frames(PA, "09:40:45", open_px=PA_OPEN)
    assert all(k.startswith(D) for k in SH.rth_vwap(F))


def test_rth_vwap_without_raw_is_empty():
    class _F:
        raw = None
        session = D
    assert SH.rth_vwap(_F()) == {}


# ── ↘️ pullback short: every state ─────────────────────────────────────────────────────────────────────────────────
def test_pullback_aplus_on_the_latest_closed_breakdown_candle():
    r = pb("09:45:45")
    assert r["state"] == "aplus" and r["side"] == "short" and r["frame"] == "5m"
    assert r["trigger"] == pytest.approx(100.6) and r["stop"] == pytest.approx(101.2) and r["hod"] == pytest.approx(101.2)
    assert r["stop_src"] == SH.SRC_HOD and r["entry_bar_t"] == T("09:45")
    assert r["risk_pct"] == pytest.approx(0.6 / 100.6 * 100)
    assert [c["key"] for c in r["criteria"]] == ["lost_50", "ema9_under_21", "ema9_falling", "rally",
                                                 "trigger_break", "in_window", "under_50", "stop_width"]
    assert all(c["ok"] is True for c in r["criteria"])
    assert r["facts"]["touch_bar_t"] == T("09:40") and r["facts"]["touch_ema"] == "9"
    assert all(set(c) == {"key", "label", "ok", "value", "need"} for c in r["criteria"])


def test_pullback_triggered_when_a_later_5m_bar_has_closed():
    assert pb("09:50:45")["state"] == "triggered"


def test_pullback_stopped_on_a_later_1m_high_exactly_at_the_stop():
    bars = dict(PB, **{"09:47": (100.5, 101.2, 100.5, 101.0)})
    r = pb("09:50:45", bars)
    assert r["state"] == "stopped"


def test_pullback_not_stopped_a_cent_under_the_stop():
    bars = dict(PB, **{"09:47": (100.5, 101.19, 100.5, 101.0)})
    assert pb("09:50:45", bars)["state"] == "triggered"


def test_pullback_forming_while_the_rally_candle_is_the_latest():
    r = pb("09:42:45")
    assert r["state"] == "forming" and r["trigger"] == pytest.approx(100.6) and r["stop"] == pytest.approx(101.2)
    tb = crit_of(r, "trigger_break")
    assert tb["ok"] is False and tb["value"] == "100.60 armed"
    assert crit_of(r, "under_50")["ok"] is True


def test_pullback_equal_low_is_no_breakdown():
    bars = dict(PB, **{"09:43": (100.8, 100.8, 100.6, 100.6)})
    r = pb("09:45:45", bars)
    assert r["state"] == "forming" and r["entry_bar_t"] is None


def test_c6_one_bar_that_undercuts_and_reaches_the_9_is_forming_then_the_next_bar_breaks_its_low():
    bars = {"09:36": (100.5, 100.5, 100.3, 100.4), "09:37": (100.4, 101.2, 100.4, 101.0),
            "09:38": (101.0, 101.0, 100.8, 100.9), "09:43": (100.9, 100.9, 100.2, 100.3)}
    r = pb("09:40:45", bars)
    assert r["state"] == "forming" and r["trigger"] == pytest.approx(100.3)      # the rally bar is never its own break
    r2 = pb("09:45:45", bars)
    assert r2["state"] == "aplus" and r2["trigger"] == pytest.approx(100.3) and r2["entry_bar_t"] == T("09:45")


def test_a_breakdown_before_the_rally_bar_is_not_a_trigger():
    bars = {"09:38": (100.5, 100.5, 100.0, 100.2), "09:41": (100.2, 101.2, 100.3, 101.0),
            "09:42": (101.0, 101.0, 100.3, 100.9)}
    r = pb("09:45:45", bars)
    assert r["state"] == "forming" and r["facts"]["touch_bar_t"] == T("09:45")


def test_c10_a_gap_above_9_21_and_50_is_listed_never_aplus():
    bars = {"09:36": (112.0, 112.5, 111.5, 111.6)}
    r = pb("09:40:45", bars, open_px=112.0)
    assert r["state"] == "listed" and r["trigger"] == pytest.approx(112.0)
    assert r["listed_why"] == "trigger 112.00 is at or over the daily 50 EMA 104.00 — not under the level it lost"
    assert crit_of(r, "under_50")["ok"] is False
    assert r["facts"]["gap_pct"] == pytest.approx(12.0)


def test_c10_a_trigger_exactly_at_the_50_is_listed_and_a_cent_under_is_judged():
    bars = {"09:36": (112.0, 112.5, 111.5, 111.6)}
    at = pb("09:40:45", bars, {"ema50": 112.0}, open_px=112.0)
    assert at["state"] == "listed" and "daily 50 EMA 112.00" in at["listed_why"]
    under = pb("09:40:45", bars, {"ema50": 112.01}, open_px=112.0)
    assert under["state"] == "aplus" and crit_of(under, "under_50")["ok"] is True


def test_pullback_too_wide_is_listed_and_the_21_touch_is_named():
    bars = dict(PB, **{"09:37": (100.8, 106.0, 100.7, 101.0)})
    r = pb("09:45:45", bars)
    assert r["state"] == "listed" and r["listed_why"].startswith("stop 5.4% above the trigger")
    assert r["facts"]["touch_ema"] == "21" and crit_of(r, "stop_width")["ok"] is False


def test_a_late_break_is_listed_never_aplus():
    bars = {"10:32": (100.5, 101.2, 100.6, 101.0), "10:33": (101.0, 101.0, 100.7, 100.8),
            "10:38": (100.8, 100.8, 100.4, 100.5)}
    r = pb("10:40:45", bars)
    assert r["state"] == "listed" and r["listed_why"] == "broke down after his first 60 minutes"
    assert crit_of(r, "in_window")["ok"] is False


def test_a_premarket_print_over_the_9_is_not_a_rally():
    r = pb("09:50:45", {}, pre={"09:10": (100.5, 102.0, 100.5, 100.5)})
    assert r["state"] == "none" and r["reason"] == "no rally into the daily 9 EMA today"
    assert all(c["key"] != "under_50" for c in r["criteria"])


@pytest.mark.parametrize("facts,key", [({"ema9": 103.0, "ema21": 103.0}, "ema9_under_21"),
                                       ({"below50_sessions": 0}, "lost_50"),
                                       ({"below50_sessions": LC.LUK_SHORT_BREAK_LOOKBACK_SESSIONS + 1}, "lost_50"),
                                       ({"prev_ema9": 101.0}, "ema9_falling")])
def test_pullback_daily_tests_fail_to_none(facts, key):
    r = pb("09:45:45", None, facts)
    assert r["state"] == "none" and crit_of(r, key)["ok"] is False
    assert r["reason"] == "daily test not met — " + crit_of(r, key)["label"]
    assert SH.daily_context(dict(PB_FACTS, **facts))["pullback_short"] is False


def test_pullback_lookback_edges_pass():
    for n in (1, LC.LUK_SHORT_BREAK_LOOKBACK_SESSIONS):
        assert pb("09:45:45", None, {"below50_sessions": n})["state"] == "aplus"


@pytest.mark.parametrize("missing", ["ema9", "ema21", "prev_ema9", "ema50", "below50_sessions"])
def test_pullback_missing_fact_is_not_ready(missing):
    f = dict(PB_FACTS)
    f.pop(missing)
    r = SH.pullback_short(frames(PB, "09:45:45", open_px=PB_OPEN), f, D)
    assert r["state"] == "none" and r["reason"] == SH.NOT_READY
    assert SH.daily_context(f)["pullback_short"] is False


def test_pullback_no_plan_when_the_high_is_the_trigger():
    r = SH._judge(SH._blank("pullback_short", None), None, SH.short_stop_plan(100.0, 100.0), in_window=True,
                  late_why="", over_50_why=None, fresh=True)
    assert r["state"] == "none" and r["reason"] == SH.NO_PLAN_REASON


def test_under_50_on_every_pullback_read_that_reached_a_rally():
    for now in ("09:42:45", "09:45:45", "09:50:45"):
        r = pb(now)
        assert r["facts"]["touch_bar_t"] is not None and "under_50" in [c["key"] for c in r["criteria"]]


# ── 🎢 parabolic short: every state ────────────────────────────────────────────────────────────────────────────────
def test_parabolic_aplus_on_a_fresh_1m_close_under_vwap_and_the_prior_low():
    r = pa("09:33:45")
    assert r["state"] == "aplus" and r["side"] == "short" and r["frame"] == "1m"
    assert r["trigger"] == pytest.approx(105.5) and r["stop"] == pytest.approx(106.5)
    assert r["entry_bar_t"] == T("09:33") and r["facts"]["gap_pct"] == pytest.approx(5.0)
    assert r["facts"]["vwap"] == pytest.approx(SH.rth_vwap(frames(PA, "09:33:45", open_px=PA_OPEN))[T("09:33")])
    assert [c["key"] for c in r["criteria"]] == ["extended", "gap_up", "trigger_break", "in_window", "stop_width"]
    assert r["facts"]["ext_w9_adr"] == 10.0 and r["facts"]["was_parabolic"] is True and r["facts"]["fb9"] is True


def test_parabolic_triggered_when_the_break_bar_was_seen_by_the_previous_pass():
    assert pa("09:35:45", prev_through_1m=T("09:33"))["state"] == "triggered"
    assert pa("09:35:45", prev_through_1m=T("09:32"))["state"] == "aplus"


def test_parabolic_stopped_on_a_later_1m_high_at_the_stop():
    bars = dict(PA, **{"09:35": (104.2, 106.5, 104.2, 105.0)})
    assert pa("09:36:45", bars)["state"] == "stopped"


def test_parabolic_close_under_vwap_that_holds_the_prior_low_is_no_trigger():
    bars = {"09:31": (105.0, 106.0, 104.4, 105.8), "09:32": (105.8, 105.9, 104.5, 104.9),
            "09:33": (104.9, 105.0, 104.6, 104.7)}
    F = frames(bars, "09:33:45", open_px=PA_OPEN)
    assert F.by["1m"].c[-1] < SH.rth_vwap(F)[T("09:33")]                    # the close IS under the VWAP
    r = SH.parabolic_short(F, PA_FACTS, D)
    assert r["state"] == "forming" and r["trigger"] == pytest.approx(104.6)


def test_parabolic_a_new_low_that_closes_over_vwap_is_no_trigger():
    bars = {"09:31": (105.0, 106.0, 104.8, 105.8), "09:32": (105.8, 107.0, 105.6, 106.8),
            "09:33": (106.8, 107.5, 105.5, 107.2)}
    F = frames(bars, "09:33:45", open_px=PA_OPEN)
    assert F.by["1m"].c[-1] > SH.rth_vwap(F)[T("09:33")]
    assert SH.parabolic_short(F, PA_FACTS, D)["state"] == "forming"


def test_parabolic_ten_times_passes_and_nine_point_nine_nine_does_not():
    assert SH.daily_context(dict(PA_FACTS, ext_w9_adr=10.0))["parabolic_short"] is True
    assert SH.daily_context(dict(PA_FACTS, ext_w9_adr=9.99))["parabolic_short"] is False
    r = pa("09:33:45", facts={"ext_w9_adr": 9.99})
    assert r["state"] == "none" and crit_of(r, "extended")["ok"] is False


def test_parabolic_multiple_follows_the_constant(monkeypatch):
    monkeypatch.setattr(LC, "LUK_PARABOLIC_ADR_MULT", 12)
    assert SH.daily_context(dict(PA_FACTS, ext_w9_adr=11.0))["parabolic_short"] is False


def test_parabolic_no_gap_up_is_none():
    r = pa("09:33:45", {}, open_px=100.0)
    assert r["state"] == "none" and r["reason"] == "no gap up today" and crit_of(r, "gap_up")["ok"] is False


def test_parabolic_missing_facts_are_not_ready():
    assert pa("09:33:45", facts={"ext_w9_adr": None})["reason"] == SH.NOT_READY
    assert pa("09:33:45", facts={"close": None})["reason"] == SH.NOT_READY
    assert SH.daily_context({})["parabolic_short"] is False


def test_parabolic_late_break_is_listed_never_aplus():
    bars = {"09:31": (105.0, 105.5, 105.0, 105.0), "10:06": (105.0, 105.0, 104.5, 104.6)}
    r = pa("10:06:45", bars)
    assert r["state"] == "listed" and r["listed_why"] == "broke down after his first 30 minutes"
    assert r["trigger"] == pytest.approx(105.0) and crit_of(r, "in_window")["ok"] is False


def test_parabolic_no_breakdown_after_the_window_is_none_inside_it_forming():
    bars = {"09:31": (105.0, 105.5, 105.0, 105.0)}
    assert pa("09:50:45", bars)["state"] == "forming"
    r = pa("10:10:45", bars)
    assert r["state"] == "none" and r["reason"] == "no breakdown inside his first 30 minutes"


def test_parabolic_no_candle_yet_is_none():
    r = pa("09:30:45")
    assert r["state"] == "none" and r["reason"] == "no regular-session 1-minute candle yet"


# ── daily_context / read_all / shape ───────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("facts", [PB_FACTS, PA_FACTS, dict(PB_FACTS, ema9=104.0), dict(PA_FACTS, ext_w9_adr=3.0), {},
                                   None])
def test_daily_context_equals_step_one_of_each_detector(facts):
    ctx = SH.daily_context(facts)
    F = frames(PB, "09:45:45", open_px=PB_OPEN)
    p = SH.pullback_short(F, facts, D)
    q = SH.parabolic_short(F, facts, D)
    step1 = (SH.NOT_READY, "daily test not met", "not extended")
    assert ctx["pullback_short"] is (not p["reason"].startswith(step1) or p["state"] != "none")
    assert ctx["parabolic_short"] is (not q["reason"].startswith(step1) or q["state"] != "none")


def test_read_all_every_short_setup_with_side_short():
    out = SH.read_all(frames(PB, "09:45:45", open_px=PB_OPEN), PB_FACTS, D)
    assert tuple(out) == LC.LUK_SHORT_SETUPS == SH.SETUPS
    for setup, r in out.items():
        assert r["setup"] == setup and r["side"] == "short" and r["state"] in DT.STATES
        assert set(DT._blank(setup, None)) <= set(r) and {"side", "hod"} <= set(r)
        assert {"gap_pct", "touch_ema", "touch_bar_t", "vwap", "ext_w9_adr", "fb9", "was_parabolic", "window_text",
                "frame_text"} <= set(r["facts"])


def test_read_all_a_raising_detector_reads_none(monkeypatch):
    def boom(*a, **k):
        raise ValueError("x")
    monkeypatch.setitem(SH.DETECTORS, "parabolic_short", boom)
    out = SH.read_all(frames(PB, "09:45:45", open_px=PB_OPEN), PB_FACTS, D)
    assert out["parabolic_short"]["state"] == "none" and out["parabolic_short"]["side"] == "short"
    assert out["parabolic_short"]["reason"] == "read failed: ValueError"
    assert out["pullback_short"]["state"] == "aplus"


def test_short_setups_are_never_long_setups():
    assert not set(SH.SETUPS) & set(LC.SETUPS)
    assert set(SH.DETECTORS) == set(LC.LUK_SHORT_SETUPS)


def test_no_buy_word_and_no_banned_words_in_served_strings():
    reads = [pb(n) for n in ("09:42:45", "09:45:45", "10:40:45")] + [pa(n) for n in ("09:33:45", "10:10:45")]
    for r in reads:
        blob = repr(r).lower()
        assert "buy" not in blob and ("b" + "ounc") not in blob and " edge" not in blob


# ── purity guards (with planted-string negatives) ─────────────────────────────────────────────────────────────────
FORBIDDEN_MODS = ("push", "alerts", "store", "run")


def import_hits(src: str) -> list:
    hits = []
    for node in ast.walk(ast.parse(src)):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""] + [f"{node.module or ''}.{a.name}" for a in node.names]
        for n in names:
            parts = n.split(".")
            hits += [n for p in parts if p in FORBIDDEN_MODS or p == "socket"]
    return hits


def typed_numbers(src: str) -> set:
    return {n.value for n in ast.walk(ast.parse(src))
            if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool)}


def test_module_imports_no_push_alerts_store_or_run():
    assert import_hits(SRC) == []


@pytest.mark.parametrize("planted", ["import push.hooks", "from chart_maps.luk import alerts as AL",
                                     "from chart_maps.luk import store", "from chart_maps.luk.run import x",
                                     "import socket"])
def test_import_guard_catches_a_planted_import(planted):
    assert import_hits(SRC + "\n" + planted + "\n") != []


def test_module_types_only_0_1_and_100():
    assert typed_numbers(SRC) <= {0, 1, 100}


def test_number_guard_catches_a_planted_threshold():
    assert typed_numbers(SRC + "\nX = 30\n") - {0, 1, 100} == {30}


def test_vwap_goes_through_the_one_engine():
    assert "from daytrading.indicators import vwap_session" in SRC
    assert "cumsum" not in SRC and "typical" not in SRC.split('"""', 2)[2]
