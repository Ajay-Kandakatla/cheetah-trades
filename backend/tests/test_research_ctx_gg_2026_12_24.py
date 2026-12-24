"""Research context WP-3 — Gajjala measurements (research_context/gg_features.py, spec 2026-12-24 §2.5).

Hand-computed fixture per ratio on the detector's own 🚩 Bull Flag fixture (tests/fixtures/gajjala/detector_frames.py),
then the NEGATIVES: zero volume, zero range, a one-bar base, no red bars, median 0, 9 of 20 sessions, an after-13:00
bar on a half day, a 15-minute Fade never mixed with 5-minute bars, a changed trigger / stop / setup / entry bar →
`read_not_reproduced`, zero-distance and inverted stops, later bars change nothing, look-ahead prior days refused,
`read_all` output equal before and after the reader runs, the module never reads a criterion's text, `ema_hold` is
the only `gg_like` key it touches. Pure: no Mongo, no network, no clock. RESEARCH ONLY — UNMEASURED.
"""
from __future__ import annotations

import ast
import copy
import math
import pathlib
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import detectors as D
from chart_maps.gajjala.bars import Frame, Frames
from orderflow.signals import ema as _ema
from research_context import constants as C
from research_context import gg_features as GG
from research_context import schema as S
from research_context import sessions as SS
from tests.fixtures.gajjala import detector_frames as FX

ET = ZoneInfo("America/New_York")
SRC = pathlib.Path(GG.__file__)
DAY = date(2026, 10, 13)


# ── builders ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _stamps(day: date, start: str, n: int, step: int) -> list:
    t0 = datetime.strptime(f"{day.isoformat()} {start}", "%Y-%m-%d %H:%M")
    return [(t0 + timedelta(minutes=step * i)).strftime("%Y-%m-%d %H:%M") for i in range(n)]


def _masked(closes: list, span: int) -> list:
    s = _ema(pd.Series(closes, dtype=float), span)
    return [None if i < span - 1 else float(x) for i, x in enumerate(s)]


def frame_on(day: date, start: str, today: list, *, prior_day: date = None, tf: str = "5m") -> Frame:
    """FX.frame on any session day: 20 warm-up bars on `prior_day`, then `today` from `start`."""
    prior = FX.warm()
    step = 15 if tf == "15m" else 5
    pd_day = prior_day or (day - timedelta(days=1))
    bars = list(prior) + list(today)
    t = _stamps(pd_day, "15:05", len(prior), step) + _stamps(day, start, len(today), step)
    closes = [b[3] for b in bars]
    F = Frame(o=[b[0] for b in bars], h=[b[1] for b in bars], l=[b[2] for b in bars], c=closes,
              v=[b[4] for b in bars], t=t, session=["rth"] * len(bars), ema9=_masked(closes, GC.EMA_FAST),
              ema21=_masked(closes, GC.EMA_SLOW), today=range(len(prior), len(bars)),
              df=pd.DataFrame({"high": [b[1] for b in bars], "low": [b[2] for b in bars]}), frame=tf)
    F.minutes = {}
    return F


def day_frame(day: date, clock_vols: dict, tf: str = "5m") -> Frame:
    """One prior session's frame: one bar per {clock: volume}, all of them that session's `today` bars."""
    t = [f"{day.isoformat()} {k}" for k in sorted(clock_vols)]
    v = [float(clock_vols[k]) for k in sorted(clock_vols)]
    n = len(t)
    return Frame(o=[10.0] * n, h=[10.0] * n, l=[10.0] * n, c=[10.0] * n, v=v, t=t, session=["rth"] * n,
                 ema9=[None] * n, ema21=[None] * n, today=range(0, n), df=pd.DataFrame({"high": [10.0] * n}),
                 frame=tf)


def T_of(stamp: str) -> datetime:
    return datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(tzinfo=ET)


def alert_of(r: dict, **over) -> dict:
    a = {"setup": r["setup"], "entry_bar_t": r["entry_bar_t"], "trigger": r["trigger"], "stop": r["stop"],
         "frame": r["frame"]}
    a.update(over)
    return a


def window(day: date) -> list:
    return GG._window_days(day)


def priors(day: date, clock: str, vols: list, tf: str = "5m") -> list:
    """Prior-day frames for the last len(vols) window sessions, oldest first."""
    days = window(day)[-len(vols):] if vols else []
    return [day_frame(d, {clock: v}, tf) for d, v in zip(days, vols)]


@pytest.fixture
def bf():
    F = FX.bf_aplus()
    r = D.bull_flag(F)
    assert r["state"] == "aplus" and r["entry_bar_t"] == "2026-10-13 10:10"
    return F, r


def run(F, r, prior=None, alert="same", **kw):
    a = alert_of(r) if alert == "same" else alert
    return GG.read(F, r, prior if prior is not None else [], T_of(r["entry_bar_t"]), alert=a, **kw)


ALT = [100_000, 150_000] * 10                     # median 125,000


# ── shape ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_every_field_is_an_rc1_object_and_no_score(bf):
    F, r = bf
    out = run(F, r, priors(DAY, "10:10", ALT))
    assert tuple(out) == GG.FIELDS
    for name, obj in out.items():
        assert S.is_field(obj), name
        assert obj["def"] == f"{name}@{C.RC_VERSION}"
    S.check_row(out)                              # no cut, kept word, verdict word or true-flag count
    assert set(C.SUBJECTIVE_FIELDS_GG) <= set(out)


def test_window_is_the_20_sessions_before_D():
    w = window(DAY)
    assert len(w) == C.RVOL_SAME_CLOCK_SESSIONS == 20
    assert w[0] == date(2026, 9, 15) and w[-1] == date(2026, 10, 12)


# ── hand-computed ratios (bull flag: leg D1 D2, pullback P1 P2, entry BF_E) ──────────────────────────────────────
def test_hand_computed_ratios(bf):
    F, r = bf
    out = run(F, r, priors(DAY, "10:10", ALT))
    v = {k: o["value"] for k, o in out.items()}
    assert math.isclose(v["gg.vol_run_over_pullback"], 250_000 / 90_000)       # (200k+300k)/2 ÷ (100k+80k)/2
    assert math.isclose(v["gg.base_width_pct"], (11.0 - 10.8125) / 11.0 * 100)
    assert math.isclose(v["gg.base_width_r"], 0.1875 / (10.96875 - 10.8125))    # = 1.2
    assert math.isclose(v["gg.base_width_r"], 1.2)
    assert math.isclose(v["gg.break_close_loc"], (11.2 - 10.84375) / (11.25 - 10.84375))
    assert math.isclose(v["gg.break_vol_over_base_median"], 250_000 / 90_000)
    assert math.isclose(v["gg.rvol_same_clock"], 250_000 / 125_000)
    rv = out["gg.rvol_same_clock"]["inputs"]
    assert rv["sessions_found"] == 20 and rv["zero_count"] == 0 and rv["median_vol"] == 125_000
    assert out["gg.vol_run_over_pullback"]["inputs"]["run_bars"] == 2
    assert out["gg.vol_run_over_pullback"]["kind"] == "measured"
    # both pullback bars are red (P1 11.0→10.9375, P2 10.9375→10.875): no green bar → unknown, never a number
    assert out["gg.vol_down_over_up"]["state"] == "null"
    assert out["gg.vol_down_over_up"]["reason"] == "zero_volume"
    assert out["gg.vol_down_over_up"]["inputs"]["why"] == "no_green_bars"


def test_vol_down_over_up_hand_computed(bf):
    F, r = bf
    G = copy.deepcopy(F)
    i = G.t.index("2026-10-13 10:05")             # P2 → green, same volume
    G.o[i], G.c[i] = 10.8125, 10.9375
    out = run(G, r)
    o = out["gg.vol_down_over_up"]
    assert math.isclose(o["value"], 100_000 / 80_000)
    assert o["inputs"]["n_red"] == 1 and o["inputs"]["n_green"] == 1


def test_no_red_bars_is_unknown_never_zero(bf):
    F, r = bf
    G = copy.deepcopy(F)
    for s in ("2026-10-13 10:00", "2026-10-13 10:05"):
        i = G.t.index(s)
        G.o[i], G.c[i] = G.l[i], G.h[i]           # green bars only
    o = run(G, r)["gg.vol_down_over_up"]
    assert o["value"] is None and o["reason"] == "zero_volume" and o["inputs"]["why"] == "no_red_bars"


def test_ema_hold_derived_matches_definition(bf):
    F, r = bf
    out = run(F, r)
    o = out["gg.ema_hold"]
    base = [F.t.index("2026-10-13 10:00"), F.t.index("2026-10-13 10:05")]
    under = sum(1 for i in base if F.c[i] < F.ema9[i])             # bull flag → fast EMA (gg_like.EMA_HOLD)
    assert o["kind"] == "derived" and o["value"] == 2 - under and o["inputs"]["of"] == 2
    assert o["inputs"]["ema"] == "ema9"
    assert o["value"] == 2                        # 10.9375 ≥ 10.4115 and 10.875 ≥ 10.5042 by hand


def test_ema_warmup_is_null(bf):
    F, r = bf
    G = copy.deepcopy(F)
    G.ema9[G.t.index("2026-10-13 10:05")] = None
    o = run(G, r)["gg.ema_hold"]
    assert o["value"] is None and o["reason"] == "ema_warmup"


def test_k_rules_copied_verbatim_and_subjective_null(bf):
    F, r = bf
    out = run(F, r)
    assert out["gg.k_rules"]["value"] == r["criteria"] and out["gg.k_rules"]["kind"] == "copied"
    for n in C.SUBJECTIVE_FIELDS_GG:
        assert out[n]["value"] is None and out[n]["kind"] == "subjective"
        assert out[n]["reason"] == "subjective_not_measured"


# ── negatives: bars ───────────────────────────────────────────────────────────────────────────────────────────────
def test_zero_volume_base(bf):
    F, r = bf
    G = copy.deepcopy(F)
    for s in ("2026-10-13 10:00", "2026-10-13 10:05"):
        G.v[G.t.index(s)] = 0.0
    out = run(G, r)
    assert out["gg.vol_run_over_pullback"]["reason"] == "zero_volume"
    assert out["gg.vol_run_over_pullback"]["value"] is None
    assert out["gg.break_vol_over_base_median"]["reason"] == "zero_median"
    assert out["gg.break_vol_over_base_median"]["value"] is None


def test_zero_range_break_bar(bf):
    F, r = bf
    G = copy.deepcopy(F)
    j = G.t.index(r["entry_bar_t"])
    G.h[j] = G.l[j] = G.c[j] = G.o[j]
    o = run(G, r)["gg.break_close_loc"]
    assert o["value"] is None and o["reason"] == "zero_range"


def test_non_finite_bar_is_no_cached_frame(bf):
    F, r = bf
    G = copy.deepcopy(F)
    G.v[G.t.index("2026-10-13 10:00")] = float("nan")
    out = run(G, r)
    assert all(out[n]["reason"] == "no_cached_frame" for n in GG.BAR_FIELDS)


def test_one_bar_base_real_read():
    F = FX.frame(FX.bf_bars(pull=[FX.P1]))
    r = D.bull_flag(F)
    assert r["state"] == "aplus" and r["base"]["bars"] == 1
    out = run(F, r)
    p1v = 100_000
    assert math.isclose(out["gg.vol_run_over_pullback"]["value"], 250_000 / p1v)
    assert math.isclose(out["gg.break_vol_over_base_median"]["value"], 250_000 / p1v)
    assert out["gg.break_vol_over_base_median"]["inputs"]["n"] == 1
    assert math.isclose(out["gg.base_width_pct"]["value"], (11.0 - 10.875) / 11.0 * 100)
    assert out["gg.vol_down_over_up"]["value"] is None            # one red bar, no green: unknown


def test_no_base_and_no_leg(bf):
    F, r = bf
    out = run(F, dict(r, base=None))
    for n in ("gg.vol_run_over_pullback", "gg.vol_down_over_up", "gg.base_width_pct", "gg.base_width_r",
              "gg.break_vol_over_base_median", "gg.ema_hold"):
        assert out[n]["reason"] == "no_closed_base", n
    assert out["gg.break_close_loc"]["state"] == "ok"
    o = run(F, dict(r, leg=None))["gg.vol_run_over_pullback"]
    assert o["value"] is None and o["reason"] == "missing_anchor"
    o = run(F, dict(r, base={"from_t": "2026-10-13 10:00", "to_t": "2026-10-13 10:05", "bars": 5}))
    assert o["gg.base_width_pct"]["reason"] == "missing_anchor"


@pytest.mark.parametrize("stop_off,reason", [(0.0, "zero_risk"), (0.25, "invalid_stop")])
def test_zero_distance_and_inverted_stop(bf, stop_off, reason):
    F, r = bf
    rd = dict(r, stop=r["trigger"] + stop_off)
    out = run(F, rd)                              # the alert row carries the same levels (reproduced)
    assert out["gg.base_width_r"]["value"] is None and out["gg.base_width_r"]["reason"] == reason
    assert out["gg.base_width_pct"]["state"] == "ok"   # not a ratio in R: kept


# ── negatives: reproduction ───────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("over", [{"trigger": 10.97}, {"stop": 10.8}, {"setup": "kiss_fly"},
                                  {"entry_bar_t": "2026-10-13 10:05"}, {"frame": "15m"}, {"trigger": None}])
def test_changed_alert_is_read_not_reproduced(bf, over):
    F, r = bf
    out = run(F, r, priors(DAY, "10:10", ALT), alert=alert_of(r, **over))
    for n in GG.BAR_FIELDS:
        assert out[n]["value"] is None and out[n]["reason"] == "read_not_reproduced", n
    assert out["gg.ema_hold"]["reason"] == "read_not_reproduced"    # no stamp to copy → derived, refused


def test_no_alert_row_fails_closed(bf):
    F, r = bf
    out = GG.read(F, r, [], T_of(r["entry_bar_t"]))
    assert all(out[n]["reason"] == "read_not_reproduced" for n in GG.BAR_FIELDS)
    assert out["gg.vwap_at_break"]["inputs"]["tag"] == GG.TAG_OUTSIDE


def test_T_must_be_the_entry_close(bf):
    F, r = bf
    for t in (T_of("2026-10-13 10:15"), T_of("2026-10-13 10:05")):
        out = GG.read(F, r, [], t, alert=alert_of(r))
        assert out["gg.break_close_loc"]["reason"] == "read_not_reproduced"
    with pytest.raises(ValueError):
        GG.read(F, r, [], "not a time", alert=alert_of(r))


def test_unbroke_read_is_not_reproduced(bf):
    F, r = bf
    out = run(F, dict(r, broke=False))
    assert out["gg.k_rules"]["reason"] == "read_not_reproduced"


def test_read_built_with_later_bars_is_refused(bf):
    F, r = bf
    out = run(F, dict(r, as_of_bar_t="2026-10-13 10:20"))
    assert out["gg.break_close_loc"]["reason"] == "read_not_reproduced"


def test_rebuild_reproduces_from_bars_cut_at_T():
    Fa = FX.frame(FX.bf_bars(after=[FX.quiet(11.2)] * 3))
    assert D.bull_flag(Fa)["state"] == "triggered"                  # later bars change the live state …
    full = D.bull_flag(FX.bf_aplus())
    rr = GG.rebuild({"5m": Fa}, "bull_flag", T_of("2026-10-13 10:10"), {"symbol": "X"})
    assert rr["state"] == "aplus"                                    # … the bars cut at T do not
    for k in ("setup", "entry_bar_t", "trigger", "stop", "leg", "base", "criteria"):
        assert rr[k] == full[k], k
    assert GG.reproduction(rr, alert_of(full), T_of("2026-10-13 10:10")) == (True, "")
    ok, why = GG.reproduction(rr, alert_of(full, trigger=full["trigger"] + 0.01), T_of("2026-10-13 10:10"))
    assert ok is False and why == "trigger_differs"
    assert GG.rebuild({"5m": Fa}, "no_such_setup", T_of("2026-10-13 10:10")) is None


def test_later_bars_change_nothing(bf):
    F, r = bf
    Fa = FX.frame(FX.bf_bars(after=[(11.2, 13.0, 9.0, 12.5, 9_000_000)] * 4))
    pri = priors(DAY, "10:10", ALT)
    a = run(F, r, pri)
    b = GG.read(Fa, r, pri, T_of(r["entry_bar_t"]), alert=alert_of(r))
    assert a == b


def test_prior_days_on_or_after_D_are_refused(bf):
    F, r = bf
    pri = priors(DAY, "10:10", ALT) + [day_frame(DAY, {"10:10": 1.0}), day_frame(date(2026, 10, 14), {"10:10": 1.0})]
    o = run(F, r, pri)["gg.rvol_same_clock"]
    assert o["inputs"]["refused_on_or_after_D"] == 2
    assert math.isclose(o["value"], 2.0)                             # unchanged by the refused rows


# ── negatives: same-clock RVOL ────────────────────────────────────────────────────────────────────────────────────
def test_rvol_nine_of_twenty_is_short_history_ten_is_valued(bf):
    F, r = bf
    o9 = run(F, r, priors(DAY, "10:10", [100_000] * 9))["gg.rvol_same_clock"]
    assert o9["value"] is None and o9["reason"] == "short_history" and o9["inputs"]["sessions_found"] == 9
    o10 = run(F, r, priors(DAY, "10:10", [100_000] * C.RVOL_SAME_CLOCK_MIN_SESSIONS))["gg.rvol_same_clock"]
    assert math.isclose(o10["value"], 2.5) and o10["inputs"]["sessions_found"] == 10


def test_rvol_other_clock_bars_are_not_found(bf):
    F, r = bf
    o = run(F, r, priors(DAY, "10:05", ALT))["gg.rvol_same_clock"]
    assert o["reason"] == "short_history" and o["inputs"]["sessions_found"] == 0


def test_rvol_median_zero(bf):
    F, r = bf
    o = run(F, r, priors(DAY, "10:10", [0.0] * 20))["gg.rvol_same_clock"]
    assert o["value"] is None and o["reason"] == "zero_median" and o["inputs"]["zero_count"] == 20


def test_rvol_never_infinite(bf):
    F, r = bf
    vols = [0.0] * 11 + [100_000.0] * 9                             # median 0 with real volume elsewhere
    o = run(F, r, priors(DAY, "10:10", vols))["gg.rvol_same_clock"]
    assert o["value"] is None and o["reason"] == "zero_median"


def _bf_at(day: date, start: str, prior_day: date):
    F = frame_on(day, start, FX.bf_bars(), prior_day=prior_day)
    r = D.bull_flag(F)
    assert r["state"] == "aplus"
    return F, r


def test_after_13_on_a_half_day_is_half_day():
    assert SS.is_half_day(date(2026, 12, 24)) and SS.is_half_day(date(2026, 11, 27))
    F, r = _bf_at(date(2026, 12, 24), "12:30", date(2026, 12, 23))                # entry bar 13:00–13:05
    assert r["entry_bar_t"] == "2026-12-24 13:05"
    clock = "13:05"
    o = run(F, r, priors(date(2026, 12, 24), clock, ALT))["gg.rvol_same_clock"]
    assert o["value"] is None and o["reason"] == "half_day" and "2026-12-24" in o["inputs"]["half_day_sessions"]


def test_before_13_on_a_half_day_is_valued():
    F, r = _bf_at(date(2026, 12, 24), "12:20", date(2026, 12, 23))                # entry bar 12:50–12:55
    assert r["entry_bar_t"] == "2026-12-24 12:55"
    o = run(F, r, priors(date(2026, 12, 24), "12:55", ALT))["gg.rvol_same_clock"]
    assert o["state"] == "ok" and math.isclose(o["value"], 2.0)


def test_after_13_with_a_half_day_inside_the_window():
    D0 = date(2026, 12, 1)
    assert date(2026, 11, 27) in window(D0)
    F, r = _bf_at(D0, "13:00", date(2026, 11, 30))                                # entry bar 13:30–13:35
    o = run(F, r, priors(D0, "13:35", ALT))["gg.rvol_same_clock"]
    assert o["reason"] == "half_day" and o["inputs"]["half_day_sessions"] == ["2026-11-27"]


# ── negatives: timeframe ──────────────────────────────────────────────────────────────────────────────────────────
def test_fifteen_minute_fade_never_reads_five_minute_bars(bf):
    F, r = bf
    r15 = dict(r, setup="horizontal_fade", frame="15m")
    a15 = alert_of(r15)
    out = GG.read(F, r15, [], T_of(r["entry_bar_t"]), alert=a15)                   # a 5m Frame for a 15m read
    assert all(out[n]["reason"] == "no_cached_frame" for n in GG.BAR_FIELDS)
    out = GG.read(Frames("X", DAY.isoformat(), {"5m": F}, None), r15, [], T_of(r["entry_bar_t"]), alert=a15)
    assert all(out[n]["reason"] == "no_cached_frame" for n in GG.BAR_FIELDS)
    F15 = copy.deepcopy(F)
    F15.frame = "15m"
    out = GG.read(Frames("X", DAY.isoformat(), {"5m": F, "15m": F15}, None), r15,
                  priors(DAY, "10:10", ALT, tf="5m"), T_of(r["entry_bar_t"]), alert=a15)
    assert out["gg.break_close_loc"]["state"] == "ok"                              # its own 15m frame is read
    rv = out["gg.rvol_same_clock"]
    assert rv["reason"] == "short_history" and rv["inputs"]["frame_mismatch"] == 20 # 5m prior days never pooled


# ── VWAP ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def _raw(extra_after: bool = False) -> pd.DataFrame:
    t0 = pd.Timestamp("2026-10-13 13:30")                              # 09:30 ET (EDT) as naive UTC bar START
    rows, idx = [], []
    for i in range(40):                                                # 09:30 … 10:09
        p, v = (10.0, 1000.0) if i < 20 else (11.0, 3000.0)
        idx.append(t0 + pd.Timedelta(minutes=i))
        rows.append((p, p, p, p, v, "rth"))
    if extra_after:
        for i in range(40, 46):                                        # 10:10 … 10:15 — after T
            idx.append(t0 + pd.Timedelta(minutes=i))
            rows.append((50.0, 50.0, 50.0, 50.0, 1e9, "rth"))
    return pd.DataFrame(rows, index=pd.DatetimeIndex(idx),
                        columns=["open", "high", "low", "close", "volume", "session"])


def test_vwap_at_break_hand_computed_and_no_look_ahead(bf):
    F, r = bf
    want = (20 * 10.0 * 1000 + 20 * 11.0 * 3000) / (20 * 1000 + 20 * 3000)          # 10.75
    for raw in (_raw(), _raw(extra_after=True)):
        o = run(Frames("X", DAY.isoformat(), {"5m": F}, raw), r)["gg.vwap_at_break"]
        assert o["kind"] == "derived" and o["inputs"]["tag"] == "outside_gg_rules"
        assert math.isclose(o["value"]["vwap"], want)
        assert math.isclose(o["value"]["distance_pct"], (11.2 - want) / want * 100)


def test_vwap_without_minutes_is_null(bf):
    F, r = bf
    o = run(F, r)["gg.vwap_at_break"]
    assert o["value"] is None and o["reason"] == "minutes_not_cached" and o["inputs"]["tag"] == "outside_gg_rules"
    empty = _raw().iloc[0:0]
    o = run(Frames("X", DAY.isoformat(), {"5m": F}, empty), r)["gg.vwap_at_break"]
    assert o["reason"] == "minutes_not_cached"


# ── ema_hold copy: the ONE gg_like key ────────────────────────────────────────────────────────────────────────────
class Rec(dict):
    """A dict that records every key read through get / [] (the module reads stamps only that way)."""

    def __init__(self, *a, log=None, **kw):
        super().__init__(*a, **kw)
        self.log = log if log is not None else []

    def get(self, k, default=None):
        self.log.append(k)
        return super().get(k, default)

    def __getitem__(self, k):
        self.log.append(k)
        return super().__getitem__(k)


def _stamp(r, under=1, bars=2, verdict="not"):
    return {"v": 1, "setup": r["setup"], "frame": "5m", "as_of": r["entry_bar_t"], "entry_bar_t": r["entry_bar_t"],
            "verdict": verdict, "failed": ["near_high"], "unknown": [],
            "checks": [{"key": "base_bars", "ok": True, "value": 2, "need": 2},
                       {"key": "near_high", "ok": False, "value": 30.0, "need": 15.0},
                       {"key": "ema_hold", "ok": under == 0, "value": under, "need": "fast", "bars": bars},
                       {"key": "lower_highs", "ok": None, "value": 9}]}


def test_ema_hold_copied_from_the_stamp_only(bf):
    F, r = bf
    out = run(F, r, alert=alert_of(r, gg_like=_stamp(r, under=1, bars=2)))
    o = out["gg.ema_hold"]
    assert o["kind"] == "copied" and o["value"] == 1 and o["inputs"]["of"] == 2 and o["inputs"]["under"] == 1
    assert set(o["inputs"]) == {"of", "under", "ema", "rule"}
    rest = repr({k: v for k, v in out.items() if k != "gg.k_rules"})
    assert "'not'" not in rest and "near_high" not in rest and "'verdict'" not in rest and "'failed'" not in rest


def test_ema_hold_is_the_only_gg_like_key_touched(bf):
    F, r = bf
    st = _stamp(r)
    blk_log, chk_logs = [], []
    checks = []
    for c in st["checks"]:
        lg = []
        chk_logs.append(lg)
        checks.append(Rec(c, log=lg))
    blk = Rec(dict(st, checks=checks), log=blk_log)
    GG.read(F, r, [], T_of(r["entry_bar_t"]), alert=alert_of(r, gg_like=blk))
    assert set(blk_log) <= {"entry_bar_t", "as_of", "checks"}
    assert "verdict" not in blk_log and "failed" not in blk_log and "unknown" not in blk_log
    assert set(chk_logs[0]) == {"key"} and set(chk_logs[1]) == {"key"}           # other checks: only their key
    assert "key" in chk_logs[2] and set(chk_logs[2]) <= {"key", "ok", "value", "bars", "need"}
    assert chk_logs[3] == []                                                    # never reached


def test_ema_hold_stamp_of_another_bar_or_after_T_is_not_copied(bf):
    F, r = bf
    other = dict(_stamp(r), entry_bar_t="2026-10-13 10:05")
    assert run(F, r, alert=alert_of(r, gg_like=other))["gg.ema_hold"]["kind"] == "derived"
    late = dict(_stamp(r), as_of="2026-10-13 10:30")
    assert run(F, r, alert=alert_of(r, gg_like=late))["gg.ema_hold"]["kind"] == "derived"
    na = _stamp(r)
    na["checks"][2] = {"key": "ema_hold", "ok": None, "value": None, "need": "fast", "why": "ema_warming"}
    assert run(F, r, alert=alert_of(r, gg_like=na))["gg.ema_hold"]["kind"] == "derived"
    bad = _stamp(r, under=5, bars=2)
    assert run(F, r, alert=alert_of(r, gg_like=bad))["gg.ema_hold"]["kind"] == "derived"


# ── purity ────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_read_all_output_equal_before_and_after_the_reader(bf):
    F, _ = bf
    frames = {"5m": F}
    out = D.read_all(frames, {"symbol": "X"})
    snap = copy.deepcopy(out)
    bars = (list(F.o), list(F.h), list(F.l), list(F.c), list(F.v), list(F.t), list(F.ema9))
    pri = priors(DAY, "10:10", ALT)
    for setup, rr in out.items():
        a = alert_of(rr) if rr.get("broke") else None
        GG.read(F, rr, pri, T_of("2026-10-13 10:10"), alert=a)
    GG.rebuild(frames, "bull_flag", T_of("2026-10-13 10:10"))
    assert out == snap
    assert (list(F.o), list(F.h), list(F.l), list(F.c), list(F.v), list(F.t), list(F.ema9)) == bars


def test_never_reads_a_criterions_text(bf):
    F, r = bf
    scrambled = copy.deepcopy(r)
    for c in scrambled["criteria"]:
        c["label"], c["value"], c["need"] = "zzz 999", "0.0001 bars", "≥ 12345"
    a, b = run(F, r), run(F, scrambled)
    for n in GG.FIELDS:
        if n != "gg.k_rules":
            assert a[n] == b[n], n
    src = SRC.read_text()
    assert src.count('"criteria"') == 1 and 'get("criteria")' in src              # copied whole, never indexed


def test_module_is_pure_and_imports_no_io():
    tree = ast.parse(SRC.read_text())
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            mods.add(node.module or "")
    banned = ("pymongo", "requests", "httpx", "urllib", "socket", "aiohttp", "research_context.outcomes",
              "research_context.store", "research_context.snapshot", "orderflow.massive_pages", "scalping.nbbo")
    assert not [m for m in mods if any(m == b or m.startswith(b + ".") for b in banned)]


def test_pre_2025_session_is_refused():
    F = frame_on(date(2024, 10, 15), "09:35", FX.bf_bars(), prior_day=date(2024, 10, 14))
    r = D.bull_flag(F)
    assert r["state"] == "aplus"
    with pytest.raises(SS.CalendarError):
        GG.read(F, r, [], T_of(r["entry_bar_t"]), alert=alert_of(r))
