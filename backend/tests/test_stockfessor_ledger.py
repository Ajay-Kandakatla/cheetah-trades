"""chart_maps/stockfessor/ledger.py — the pure grader composed on `gajjala.ledger._walk` (spec rev 5 §3.5, WP-1).

YSXT 12-11 is graded on the REAL 1-minute fixture (one read-only Massive fetch, nothing cached) and its legs are printed
beside his own fills — a report, not a gate. Every other case runs on synthetic minutes: entry 10.00 → stop 9.20,
p10 11.00, p20 12.00.
"""
from __future__ import annotations

import json
import pathlib
from datetime import date, datetime, timezone
from fractions import Fraction
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from chart_maps.gajjala import ledger as LG
from chart_maps.stockfessor import ledger as SL
from chart_maps.stockfessor import rules as SFR
from daytrading import data as DD

FIX = pathlib.Path(__file__).resolve().parent / "fixtures" / "stockfessor"
ET = ZoneInfo("America/New_York")
UTC = timezone.utc
DAY = date(2026, 12, 14)


def m(hm: str, o, h=None, l=None, c=None, day: date = DAY):          # noqa: E741
    hh, mm = (int(x) for x in hm.split(":"))
    t = datetime(day.year, day.month, day.day, hh, mm, tzinfo=ET).astimezone(UTC)
    return (t, o, o if h is None else h, o if l is None else l, o if c is None else c)


def at(hm: str, day: date = DAY) -> datetime:
    return m(hm, 1.0, day=day)[0]


def legs(w):
    return [(x["why"], datetime.fromisoformat(x["t"]).astimezone(ET).strftime("%H:%M"), x["px"], x["frac"])
            for x in w["legs"]]


THIRD, FORTY = float(Fraction(1, 3)), float(Fraction(2, 5))


# ── YSXT, real minutes ────────────────────────────────────────────────────────────────────────────────────────────
def _ysxt_bars1():
    rows = json.loads((FIX / "ysxt_2026_12_11_bars1.json").read_text())["bars"]
    df = pd.DataFrame(rows)
    df["ts_utc"] = pd.to_datetime(df["ts_utc"])
    return LG.bars_from_frame(DD._filter_sessions(df.set_index("ts_utc"), True, True))


def test_ysxt_both_exits_on_the_real_minutes_beside_his_fills(capsys):
    bars1 = _ysxt_bars1()
    entry_t = datetime(2026, 12, 11, 10, 9, tzinfo=ET).astimezone(UTC)
    w = SL.walks(5.24, entry_t, bars1, date(2026, 12, 11))
    s3, vb = w["s3_partials"], w["video_out_by"]
    assert tuple(s3) == SL.WALK_KEYS and set(w) == set(SFR.SF_EXIT_RULES)
    assert legs(s3) == [("p10", "10:25", 6.82, THIRD), ("p20", "10:25", 6.82, FORTY),
                        ("rest", "10:32", 7.48, pytest.approx(1 - THIRD - FORTY))]
    assert s3["final"] is True and s3["pct"] == pytest.approx(33.51, abs=0.01) and s3["r"] == pytest.approx(4.19, abs=0.01)
    assert legs(vb) == [("rest", "10:32", 7.48, 1.0)] and vb["pct"] == pytest.approx(42.75, abs=0.01)
    assert s3["stop_px"] == pytest.approx(4.8208) and s3["metric"] == "win"
    with capsys.disabled():
        print("\n  YSXT 12-11 (report, not a gate) — his fills: in 5.13 / 5.20, add 5.73; ⅔ at 6.88, rest 7.64")
        for rule, x in w.items():
            print(f"  ours {rule}: in 5.24 @10:09 · " + " · ".join(f"{a} {b} {c}" for a, b, c, _f in legs(x))
                  + f" · {x['pct']:+.1f}% gross")


def test_walks_reads_one_bar_list_and_never_loads(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("a loader was called")
    monkeypatch.setattr(DD, "load_intraday", boom)
    monkeypatch.setattr(DD, "_fetch_massive_minute", boom)
    bars = [m("10:00", 10.0), m("10:01", 10.5), m("10:30", 10.6), m("16:00", 10.6)]
    w = SL.walks(10.0, at("10:00"), bars, DAY)
    assert w["video_out_by"]["legs"][0]["px"] == 10.6


# ── synthetic ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_s3_partials_then_rest_at_the_1030_open():
    bars = [m("10:00", 10.0), m("10:05", 10.5, h=11.0), m("10:10", 11.5, h=12.1, l=11.4), m("10:30", 12.5), m("16:00", 12.0)]
    w = SL.walk(10.0, at("10:00"), bars, DAY, "s3_partials")
    assert legs(w) == [("p10", "10:05", 11.0, THIRD), ("p20", "10:10", 12.0, FORTY),
                       ("rest", "10:30", 12.5, pytest.approx(1 - THIRD - FORTY))]
    assert w["final"] and w["pct"] == pytest.approx(100 * (THIRD * 0.1 + FORTY * 0.2 + (1 - THIRD - FORTY) * 0.25))


def test_video_out_by_all_out_at_the_1030_open_or_the_stop():
    up = [m("10:00", 10.0), m("10:05", 10.5, h=13.0), m("10:31", 12.2), m("16:00", 12.0)]
    assert legs(SL.walk(10.0, at("10:00"), up, DAY, "video_out_by")) == [("rest", "10:31", 12.2, 1.0)]   # mult=inf never wins
    dn = [m("10:00", 10.0), m("10:05", 9.5, l=9.1), m("10:31", 12.2)]
    assert legs(SL.walk(10.0, at("10:00"), dn, DAY, "video_out_by")) == [("stop", "10:05", 9.2, 1.0)]


def test_an_open_over_both_targets_sells_both_at_the_open():
    bars = [m("10:00", 10.0), m("10:05", 12.4, h=12.5, l=12.3), m("10:30", 12.0)]
    assert legs(SL.walk(10.0, at("10:00"), bars, DAY))[:2] == [("p10", "10:05", 12.4, THIRD), ("p20", "10:05", 12.4, FORTY)]


def test_neg_open_under_p20_high_over_it_no_p20_that_minute():
    bars = [m("10:00", 10.0), m("10:05", 11.5, h=12.5, l=11.4), m("10:06", 11.8, h=11.9, l=11.7), m("10:30", 11.0)]
    lg = legs(SL.walk(10.0, at("10:00"), bars, DAY))
    assert lg[0] == ("p10", "10:05", 11.5, THIRD) and all(x[0] != "p20" for x in lg)
    assert lg[-1][0] == "rest" and lg[-1][3] == pytest.approx(1 - THIRD)


def test_open_under_the_stop_fills_at_the_open():
    bars = [m("10:00", 10.0), m("10:04", 8.5, h=8.6, l=8.4), m("10:30", 9.0)]
    assert legs(SL.walk(10.0, at("10:00"), bars, DAY)) == [("stop", "10:04", 8.5, 1.0)]


def test_stop_and_target_in_one_minute_is_the_stop():
    bars = [m("10:00", 10.0), m("10:05", 10.0, h=11.5, l=9.0), m("10:30", 11.0)]
    assert legs(SL.walk(10.0, at("10:00"), bars, DAY)) == [("stop", "10:05", 9.2, 1.0)]


def test_the_entry_minute_never_takes_a_partial_but_counts_for_the_stop():
    up = [m("10:00", 10.0, h=12.5), m("10:01", 10.2), m("10:30", 10.4)]
    assert legs(SL.walk(10.0, at("10:00"), up, DAY)) == [("rest", "10:30", 10.4, 1.0)]
    dn = [m("10:00", 10.0, l=9.1), m("10:30", 10.4)]
    assert legs(SL.walk(10.0, at("10:00"), dn, DAY)) == [("stop", "10:00", 9.2, 1.0)]


def test_a_minute_at_a_target_sells():
    bars = [m("10:00", 10.0), m("10:05", 10.5, h=11.0), m("10:30", 10.8)]
    assert legs(SL.walk(10.0, at("10:00"), bars, DAY))[0] == ("p10", "10:05", 11.0, THIRD)
    miss = [m("10:00", 10.0), m("10:05", 10.5, h=10.99), m("10:30", 10.8)]
    assert legs(SL.walk(10.0, at("10:00"), miss, DAY))[0][0] == "rest"


def test_parity_with_the_house_walk_on_a_single_target_path(monkeypatch):
    monkeypatch.setattr(SFR, "SF_PARTIALS", ((10.0, Fraction(1)),))
    bars = [m("10:00", 10.0), m("10:03", 10.4, h=10.6), m("10:07", 10.8, h=11.2), m("10:30", 11.0)]
    w = SL.walk(10.0, at("10:00"), bars, DAY, "s3_partials")
    fill = LG._D(10.0)
    stop = fill * (1 - LG._D(SFR.SF_STOP_PCT) / 100)
    house = LG._walk({}, bars[:3], 0, fill, fill - stop, 10.0 / SFR.SF_STOP_PCT, stop, True)
    assert house["outcome"] == "win" and w["legs"][0]["t"] == house["exit_t"]
    assert w["legs"][0]["px"] == max(10.8, house["target_px"]) and len(w["legs"]) == 1


def test_the_race_moves_with_win_down_never_with_the_stop(monkeypatch):
    bars = [m("10:00", 10.0), m("10:05", 9.5, l=9.4), m("11:00", 12.0, h=12.1), m("16:00", 12.0)]
    assert SL.walk(10.0, at("10:00"), bars, DAY)["metric"] == "win"
    monkeypatch.setattr(SFR, "SF_STOP_PCT", 5.0)
    w = SL.walk(10.0, at("10:00"), bars, DAY)
    assert w["metric"] == "win" and w["legs"][0]["why"] == "stop"
    monkeypatch.setattr(SFR, "SF_STOP_PCT", 8.0)
    monkeypatch.setattr(SFR, "SF_WIN_DOWN_PCT", 5.0)
    w = SL.walk(10.0, at("10:00"), bars, DAY)
    assert w["metric"] == "loss" and all(x["why"] != "stop" for x in w["legs"])


def test_race_open_while_printing_flat_after_the_close():
    bars = [m("10:00", 10.0), m("10:30", 10.5)]
    assert SL.walk(10.0, at("10:00"), bars, DAY)["metric"] == "open"
    assert SL.walk(10.0, at("10:00"), bars + [m("16:00", 10.5)], DAY)["metric"] == "flat"


def test_half_day_2026_12_24_closes_at_13_00():
    d = date(2026, 12, 24)
    bars = [m("10:00", 10.0, day=d), m("10:20", 10.1, day=d), m("12:59", 10.3, c=10.35, day=d), m("13:00", 15.0, h=16, day=d)]
    w = SL.walk(10.0, at("10:00", d), bars, d, "video_out_by")
    assert legs(w) == [("rest", "12:59", 10.3, 1.0)]                  # the first minute ≥ 10:30 is 12:59; 13:00 is after hours
    assert w["best_pct"] == pytest.approx(3.0)                         # the 13:00 print never counts
    halted = [m("10:00", 10.0, day=d), m("10:20", 10.1, c=10.15, day=d), m("13:01", 15.0, day=d)]
    assert legs(SL.walk(10.0, at("10:00", d), halted, d, "video_out_by")) == [("close", "10:20", 10.15, 1.0)]


def test_neg_bars_ending_early_are_not_final():
    bars = [m("10:00", 10.0), m("10:05", 10.5, h=11.0), m("10:20", 10.6)]
    w = SL.walk(10.0, at("10:00"), bars, DAY)
    assert w["final"] is False and w["pct"] is None and w["r"] is None
    assert legs(w) == [("p10", "10:05", 11.0, THIRD)] and w["metric"] == "open"
    assert datetime.fromisoformat(w["through_t"]).astimezone(ET).strftime("%H:%M") == "10:20"


def test_neg_empty_elig_never_calls_the_house_walk(monkeypatch):
    monkeypatch.setattr(LG, "_walk", lambda *a, **k: (_ for _ in ()).throw(AssertionError("_walk called")))
    w = SL.walk(10.0, at("10:00"), [], DAY)
    assert w["legs"] == [] and w["final"] is False and w["metric"] == "open" and w["best_pct"] is None
    w = SL.walk(10.0, at("10:00"), [m("09:00", 10.0), m("16:05", 10.0)], DAY)     # no regular-hours minute at all
    assert w["final"] is False and w["metric"] == "flat"


def test_net_pct_is_under_the_gross_pct():
    bars = [m("10:00", 10.0), m("10:05", 10.5, h=11.0), m("10:30", 10.8)]
    w = SL.walk(10.0, at("10:00"), bars, DAY)
    net = SL.net_pct(w["legs"], 10.0, bps=SFR.SF_COST_BPS, slip_usd=SFR.SF_SLIP_USD)
    assert net is not None and net < w["pct"]
    assert SL.net_pct([], 10.0, bps=SFR.SF_COST_BPS, slip_usd=SFR.SF_SLIP_USD) is None
    assert SL.net_pct(w["legs"], 0, bps=SFR.SF_COST_BPS, slip_usd=SFR.SF_SLIP_USD) is None


def test_net_pct_is_the_house_divergence_formula():
    from chart_maps.gajjala import divergence as DV
    leg = [{"why": "rest", "t": None, "px": 11.0, "frac": 1.0}]
    assert SL.net_pct(leg, 10.0, bps=SFR.SF_COST_BPS, slip_usd=SFR.SF_SLIP_USD) == pytest.approx(DV.net_pct(11.0, 10.0))


def test_keys_are_frozen():
    assert SL.WALK_KEYS == ("rule", "stop_px", "legs", "pct", "r", "metric", "metric_t", "best_pct", "through_t", "final")
    assert SL.LEG_KEYS == ("why", "t", "px", "frac")
    w = SL.walk(10.0, at("10:00"), [m("10:00", 10.0), m("10:30", 10.0)], DAY)
    assert tuple(w) == SL.WALK_KEYS and all(tuple(x) == SL.LEG_KEYS for x in w["legs"])
    with pytest.raises(ValueError):
        SL.walk(10.0, at("10:00"), [], DAY, "two_thirds_into_the_spike")


def test_an_open_exactly_at_the_second_target_sells_both():
    bars = [m("10:00", 10.0), m("10:05", 12.0, h=12.0, l=11.9), m("10:30", 12.0)]
    assert legs(SL.walk(10.0, at("10:00"), bars, DAY))[:2] == [("p10", "10:05", 12.0, THIRD), ("p20", "10:05", 12.0, FORTY)]
