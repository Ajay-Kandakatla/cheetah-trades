"""🥇 Luk short research — the frame gate and the prior lows (spec §3.2, 2026-12-27). Invented bars only."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from catalysts.medical.reaction import is_market_day
from chart_maps.luk import daily as D
from chart_maps.luk.short_research import levels as LV
from chart_maps.luk.short_research import params as SP

ET = ZoneInfo("America/New_York")
MONDAY = date(2026, 12, 21)


def days(start, end, drop=()) -> list:
    d, e, out = date.fromisoformat(start), date.fromisoformat(end), []
    while d <= e:
        if is_market_day(d) and d.isoformat() not in drop:
            out.append(d)
        d += timedelta(days=1)
    return out


def frame(ds, closes, *, spread=1.0, volume=5e6) -> pd.DataFrame:
    c = [float(x) for x in closes]
    return pd.DataFrame({"open": [x + 0.1 for x in c], "high": [x + spread for x in c], "low": [x - spread for x in c],
                         "close": c, "volume": [float(volume)] * len(c)}, index=pd.DatetimeIndex(ds))


def path(n, knots) -> list:
    """Straight lines through (sessions before the last row, close)."""
    pts = sorted((n - 1 - back, px) for back, px in knots)
    out = []
    for (a, x), (b, y) in zip(pts, pts[1:]):
        out += [x + (y - x) * (i - a) / (b - a) for i in range(a, b)]
    return out + [pts[-1][1]]


KNOTS = [(45, 120.0), (20, 92.0), (10, 104.0), (0, 97.0)]


def base(end="2026-12-18", knots=None, **kw) -> pd.DataFrame:
    ds = days("2025-12-01", end, kw.pop("drop", ()))
    return frame(ds, path(len(ds), [(len(ds) - 1, 60.0)] + (knots or KNOTS)), **kw)


def at(session=MONDAY, hh=9, mm=50) -> datetime:
    return datetime(session.year, session.month, session.day, hh, mm, tzinfo=ET)


def gate_of(df, session=MONDAY, *, facts="own", now=None, splits=None) -> tuple:
    if facts == "own":
        facts = D.facts_from_frame(D.closed_before(df, session))
    return LV.frame_gate(frame=df, facts=facts, session=session, now=now or at(session), splits=splits), facts


def lows(df, session=MONDAY, setup="pullback_short", **kw) -> dict:
    gate, facts = gate_of(df, session, **kw)
    return LV.levels_at(frame=df, facts=facts, setup=setup, gate=gate)


# ── the gate ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_good_frame_passes_and_the_gate_is_plain_json():
    gate, _ = gate_of(base())
    assert (gate["state"], gate["daily_ok"], gate["weekly_ok"], gate["why"]) == ("ok", True, True, "")
    assert gate["as_of"] == "2026-12-18" and gate["weekly"]["state"] == "split_unchecked"
    assert gate["weeks"][-1]["week"] == "2026-12-18" and all(w["complete"] for w in gate["weeks"])
    json.dumps(gate, allow_nan=False)
    assert gate_of(base(), splits=[])[0]["weekly"]["state"] == "ok"


@pytest.mark.parametrize("df,facts", [(None, {"as_of": "2026-12-18"}), (base(), None), (base().iloc[:0], "own")])
def test_no_bars_or_no_facts_is_no_frame(df, facts):
    gate, _ = gate_of(df, facts=None if facts == "own" else facts)
    assert gate["state"] == "no_frame" and gate["daily_ok"] is False
    for setup in ("pullback_short", "parabolic_short"):
        got = LV.levels_at(frame=df, facts=facts if isinstance(facts, dict) else None, setup=setup, gate=gate)
        assert (got["state"], got["levels"]) == ("unknown", [])


def test_a_frame_or_facts_one_session_old_is_stale():
    assert gate_of(base(end="2026-12-17"))[0]["state"] == "stale"
    facts = dict(D.facts_from_frame(base()), as_of="2026-12-17")
    assert gate_of(base(), facts=facts)[0]["state"] == "stale"


@pytest.mark.parametrize("key", ["close", "ema9", "ema21", "ema50"])
def test_parity_off_by_one_percent_or_missing_fails(key):
    good = D.facts_from_frame(base())
    assert gate_of(base(), facts=dict(good, **{key: good[key] * (1 + SP.PARITY_TOL / 2)}))[0]["state"] == "ok"
    for bad in (good[key] * 1.01, None, float("nan")):
        assert gate_of(base(), facts=dict(good, **{key: bad}))[0]["state"] == "parity_failed"


def test_the_150_is_not_part_of_parity():
    good = D.facts_from_frame(base())
    assert gate_of(base(), facts=dict(good, ema150=1.0))[0]["state"] == "ok"


def test_an_unadjusted_two_for_one_is_a_jump_and_a_1_8_move_is_not():
    for ratio, state in ((2.0, "jump_suspect"), (1.8, "ok")):
        for up in (False, True):
            df = base()
            cut = df.index < pd.Timestamp("2026-06-01")
            cols = ["open", "high", "low", "close"]
            df.loc[cut, cols] = df.loc[cut, cols] * (1 / ratio if up else ratio)
            gate, facts = gate_of(df)
            assert gate["state"] == state, (ratio, up)
            assert LV.levels_at(frame=df, facts=facts, setup="pullback_short", gate=gate)["state"] == (
                "ok" if state == "ok" else "unknown")


def test_a_missing_session_is_a_weekly_gap_the_daily_side_survives():
    df = base(drop=("2026-11-11",))
    gate, facts = gate_of(df)
    assert gate["daily_ok"] and not gate["weekly_ok"] and gate["weekly"]["state"] == "data_gap" and gate["weeks"] == []
    pull = LV.levels_at(frame=df, facts=facts, setup="pullback_short", gate=gate)
    assert pull["state"] == "unknown" and pull["levels"] == [] and LV.NOT_KNOWN in pull["why"]
    para = LV.levels_at(frame=df, facts=facts, setup="parabolic_short", gate=gate)
    assert para["state"] == "ok" and [x["kind"] for x in para["levels"]] == ["ema21_daily"]


def test_christmas_week_is_complete_only_after_thursday():
    thursday, monday = date(2026, 12, 24), date(2026, 12, 28)
    assert gate_of(base(end="2026-12-23"), thursday)[0]["weeks"][-1]["week"] == "2026-12-18"
    assert gate_of(base(end="2026-12-24"), monday)[0]["weeks"][-1]["through"] == "2026-12-24"


def test_the_trigger_day_and_later_bars_change_nothing():
    df = base()
    later = pd.concat([df, frame(days("2026-12-21", "2026-12-23"), [20.0, 21.0, 22.0])])
    a, facts = gate_of(df)
    b, _ = gate_of(later, facts=facts)
    assert a == b
    assert LV.levels_at(frame=later, facts=facts, setup="pullback_short", gate=b) == lows(df)


# ── the levels ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_levels_are_known_before_the_session_and_sorted():
    got = lows(base())
    assert got["state"] == "ok" and got["sessions_n"] == len(base())
    prices = [x["price"] for x in got["levels"]]
    assert prices == sorted(prices, reverse=True)
    assert {x["kind"] for x in got["levels"]} == {"swing_low", "weekly_pivot_low", "avwap_run"}
    assert all(x["date"] <= x["known_on"] < MONDAY.isoformat() for x in got["levels"])
    swing = next(x for x in got["levels"] if x["kind"] == "swing_low")
    ds = [t.date().isoformat() for t in base().index]
    assert swing["price"] == 91.0 and ds.index(swing["known_on"]) == ds.index(swing["date"]) + SP.SWING_WINDOW


def test_a_low_inside_the_last_three_bars_is_not_a_level_yet():
    for back, seen in ((SP.SWING_WINDOW - 1, False), (SP.SWING_WINDOW, True)):
        df = base(knots=[(45, 120.0), (back, 92.0), (0, 95.0)])
        assert any(x["kind"] == "swing_low" and x["price"] == 91.0 for x in lows(df)["levels"]) is seen


@pytest.mark.parametrize("last,kept", [(91.0, True), (90.9, False)])
def test_a_low_closed_under_since_is_dropped_on_both_frames(last, kept):
    got = lows(base(knots=[(45, 120.0), (20, 92.0), (10, 104.0), (0, last)]))
    assert got["state"] == "ok"
    for kind in ("swing_low", "weekly_pivot_low"):
        assert any(x["kind"] == kind and x["price"] == 91.0 for x in got["levels"]) is kept, kind


def test_a_wick_under_a_low_does_not_drop_it():
    df = base()
    df.loc[df.index[-5], "low"] = 80.0
    assert any(x["kind"] == "swing_low" and x["price"] == 91.0 for x in lows(df)["levels"])


def test_avwap_runs_from_the_low_before_the_high():
    df = base()
    df.loc[df.index[40], "low"] = 10.0
    got = next(x for x in lows(df)["levels"] if x["kind"] == "avwap_run")
    run = df.iloc[40:]
    want = (((run.high + run.low + run.close) / 3) * run.volume).sum() / run.volume.sum()
    assert got["price"] == pytest.approx(want) and got["date"] == df.index[40].date().isoformat()
    assert got["known_on"] == "2026-12-18"


def test_no_avwap_when_the_high_is_the_first_row_or_nothing_traded():
    ds = days("2025-12-01", "2026-12-18")
    falling = frame(ds, path(len(ds), [(len(ds) - 1, 200.0), (0, 80.0)]))
    got = lows(falling)
    assert got["state"] == "ok" and got["levels"] == []
    assert all(x["kind"] != "avwap_run" for x in lows(base(volume=0.0))["levels"])


def test_parabolic_has_one_level_and_needs_the_fact():
    df = base()
    facts = D.facts_from_frame(df)
    got = lows(df, setup="parabolic_short")
    assert [(x["price"], x["kind"], x["known_on"]) for x in got["levels"]] == [(facts["ema21"], "ema21_daily", "2026-12-18")]
    gate, _ = gate_of(df)
    assert LV.levels_at(frame=df, facts=dict(facts, ema21=None), setup="parabolic_short", gate=gate)["state"] == "unknown"


def test_an_unknown_setup_raises():
    gate, facts = gate_of(base())
    with pytest.raises(ValueError):
        LV.levels_at(frame=base(), facts=facts, setup="kisses", gate=gate)


def test_nearest_below_is_strict_and_honours_the_distance():
    rows = [{"price": p} for p in (50.0, 47.5, 45.0)]
    assert LV.nearest_below(rows, 50.0)["price"] == 47.5
    assert LV.nearest_below(rows, 50.0, 2.5)["price"] == 47.5
    assert LV.nearest_below(rows, 50.0, 2.51)["price"] == 45.0
    assert LV.nearest_below(rows, 45.0) is None and LV.nearest_below([], 10) is None
