"""Daily Gainers: order blocks. The engine is the house one; the broken rule is pinned to the house reader's."""
from __future__ import annotations

import json
from datetime import date

import numpy as np
import pandas as pd
import pytest

from daily_gainers import blocks as BL
from supply_demand import demand_reentry as DR
from supply_demand import smc
from tests._daily_gainers_fakes import AAAA, S, S_ISO, days_to, frame, no_net  # noqa: F401

W = smc.SWEEP_LOOKBACK
FLAT = [[10, 10.1, 9.9, 10, 1e6]]


def pin(rule):
    """(mismatches, blocks, answers) of `rule` against the real `in_ob_read`, 200 seeded random frames."""
    rng = np.random.default_rng(7)
    bad = seen = hits = 0
    for _ in range(200):
        n = int(rng.integers(30, 140))
        c = np.cumprod(1 + rng.normal(0, .04, n)) * 10
        o = np.r_[c[0], c[:-1]] * (1 + rng.normal(0, .01, n))
        h = np.maximum(o, c) * (1 + abs(rng.normal(0, .015, n)))
        lows = np.minimum(o, c) * (1 - abs(rng.normal(0, .015, n)))
        df = pd.DataFrame(dict(open=o, high=h, low=lows, close=c, volume=1e6), index=pd.date_range("2025-01-01", periods=n))
        found = smc.order_blocks(df)
        for b in found:
            mid = (b["lo"] + b["hi"]) / 2
            seen += 1
            r = DR.in_ob_read({"last_price": mid, "trend_ok": True}, df, max_age_bars=W - 5, first_touch_bars=10 ** 9)
            ok = []
            for x in found:
                if x["bars_ago"] <= W - 5 and x["lo"] <= mid <= x["hi"]:
                    st = rule(lows, c, x["idx"], x["lo"], x["hi"])
                    if st["status"] == BL.INTACT and st["touched_i"] is not None:
                        ok.append(x)
            want = max(ok, key=lambda x: x["hi"]) if ok else None
            if (r is None) != (want is None):
                bad += 1
            elif r is not None:
                hits += 1
                bad += (r["block"]["lo"], r["block"]["hi"]) != (round(want["lo"], 4), round(want["hi"], 4))
    return bad, seen, hits


def test_the_broken_rule_equals_the_house_reader():
    assert pin(BL.block_status) == (0, 848, 163)


@pytest.mark.parametrize("name, mutant", [
    ("starts on the up day itself", lambda lows, c, i, lo, hi: BL.block_status(lows, c, i - 1, lo, hi)),
    ("a low under the floor breaks it", lambda lows, c, i, lo, hi: BL.block_status(lows, lows, i, lo, hi)),
])
def test_NEGATIVE_the_pin_catches_a_wrong_rule(name, mutant):
    assert pin(mutant)[0] > 0, name


def test_a_close_exactly_at_the_floor_is_not_a_break():
    """The random frames cannot see `<=`: this one can, and the house reader agrees."""
    df = frame(FLAT * 24 + [[10, 10.1, 9.0, 9.5, 1e6], [9.5, 12, 9.4, 11.8, 1e6], [11.8, 11.9, 8.9, 9.0, 1e6],
                            [9.0, 9.7, 8.95, 9.6, 1e6]])
    b = next(x for x in smc.order_blocks(df) if x["idx"] == 24)
    assert b["lo"] == 9.0 == df["close"].iloc[-2]
    assert BL.block_status(df["low"].to_numpy(), df["close"].to_numpy(), 24, b["lo"], b["hi"])["status"] == BL.INTACT
    r = DR.in_ob_read({"last_price": 9.6, "trend_ok": True}, df, max_age_bars=W - 5, first_touch_bars=10 ** 9)
    assert r["block"]["lo"] == 9.0
    under = df.copy()
    under.iloc[-2, under.columns.get_loc("close")] = 8.9999
    st = BL.block_status(under["low"].to_numpy(), under["close"].to_numpy(), 24, b["lo"], b["hi"])
    assert (st["status"], st["broken_i"]) == (BL.BROKEN, len(df) - 2)


def test_a_low_under_the_floor_does_not_break_a_stored_block():
    rows = [list(r) for r in AAAA]
    rows[21][2] = 3.2                                                       # 12-23 trades under 3.30 and closes at 3.60
    b = BL.read(frame(rows), S, 6.0)["items"][0]
    assert (b["formed"], b["lo"], b["status"], b["broken_on"], b["broken_close"]) == ("2026-12-17", 3.3, "intact", None, None)


def test_status_unknown():
    c = [1.0, 1.0, 1.0, float("nan")]
    assert BL.block_status(c, c, 2, 1, 2)["reason"] == "no_later_close"
    got = BL.block_status(c, c, 1, 1, 2)
    assert (got["status"], got["reason"], got["broken_i"], got["touched_i"]) == ("unknown", "bad_close", None, None)


def test_the_example_frame():
    got = BL.read(frame(AAAA), S, 6.0)
    assert {k: v for k, v in got.items() if k != "items"} == {
        "state": "ok", "timeframe": "1D", "as_of": S_ISO, "scan_bars": 25, "scan_from": "2026-11-23", "found": 2, "intact": 1,
        "broken": 1, "unknown": 0, "nearest": 0, "note": None}
    assert got["items"] == [
        {"lo": 3.3, "hi": 3.6, "timeframe": "1D", "formed": "2026-12-17", "age_bars": 7, "age_sessions": 7, "status": "intact",
         "reason": None, "broken_on": None, "broken_close": None, "touched_on": "2026-12-22", "invalidation": 3.3, "as_of": S_ISO},
        {"lo": 4.1, "hi": 4.35, "timeframe": "1D", "formed": "2026-12-08", "age_bars": 14, "age_sessions": 14, "status": "broken",
         "reason": None, "broken_on": "2026-12-11", "broken_close": 4.0, "touched_on": "2026-12-10", "invalidation": 4.1,
         "as_of": S_ISO}]
    assert "displacement" not in json.dumps(got)


def test_a_missing_day_makes_the_two_ages_differ():
    b = BL.read(frame(AAAA).drop(pd.Timestamp("2026-12-24")), S, 6.0)["items"][0]
    assert (b["formed"], b["age_bars"], b["age_sessions"]) == ("2026-12-17", 6, 7)


def test_a_block_formed_on_the_last_bar_but_one_is_too_new():
    got = BL.read(frame(FLAT * 24 + [[10, 10.1, 9.0, 9.5, 1e6], [9.5, 12, 9.4, 11.8, 1e6]]), S, 11.8)
    assert (got["unknown"], got["nearest"], got["items"][0]["status"], got["items"][0]["reason"]) == (1, 0, "unknown", "no_later_close")


def test_more_than_four_blocks_are_all_kept_newest_first():
    rows, p = FLAT * 20, 10.0
    for _ in range(7):                                                      # a red day, then a big green one
        rows += [[p, p + .1, p - .6, p - .5, 1e6], [p - .5, p + 2.1, p - .6, p + 1, 1e6]]
        p += 1
    df = frame(rows)
    got = BL.read(df, S, p)
    assert got["found"] == len(got["items"]) == len(smc.order_blocks(df)) == 7
    assert [b["formed"] for b in got["items"]] == sorted((b["formed"] for b in got["items"]), reverse=True)


def test_nearest_skips_broken_blocks_and_a_tie_goes_to_the_newest(monkeypatch):
    df = frame(AAAA)
    assert BL.read(df, S, 4.2)["nearest"] == 0                              # 4.10-4.35 is nearer, and broken
    monkeypatch.setattr(smc, "order_blocks", lambda d: [{"idx": 20, "lo": 1.0, "hi": 1.5}, {"idx": 19, "lo": 0.5, "hi": 1.0}])
    assert BL.read(df, S, 1.0)["nearest"] == 0


def test_a_price_scale_jump_in_the_window_stops_the_read():
    rows = [[x / 10 for x in r[:4]] + r[4:] if i < 13 else r for i, r in enumerate(AAAA)]
    got = BL.read(frame(rows), S, 6.0)
    assert (got["state"], got["note"], got["items"], got["nearest"]) == ("scale_break", "2026-12-11", [], None)


def test_an_older_scale_jump_outside_the_window_does_not():
    rows = [[.5, .51, .49, .5, 1e6]] * 5 + FLAT * W
    assert BL.scale_break(frame(rows)) is None and BL.read(frame(rows), S, 10)["state"] == "none"
    assert BL.scale_break(frame(rows[:-1])) == days_to(S, W + 4)[5]


def test_the_engines_own_floor_is_asked_not_typed(monkeypatch):
    """`smc.order_blocks` answers [] under its floor. If the engine moves it, the words move with it."""
    assert [n for n in range(W + 1) if BL.enough_bars(n)] == list(range(20, W + 1))
    real = smc.order_blocks
    monkeypatch.setattr(smc, "order_blocks", lambda df: real(df) if len(df) >= 30 else [])
    BL.enough_bars.cache_clear()
    assert not BL.enough_bars(29) and BL.enough_bars(30)
    monkeypatch.undo()
    BL.enough_bars.cache_clear()


def test_NEGATIVE_too_few_bars_no_session_bar_and_no_frame():
    short = BL.read(frame(AAAA[-19:]), S, 6.0)
    assert (short["state"], short["scan_bars"], short["found"]) == ("none", 19, 0)
    assert BL.read(frame(AAAA, date(2026, 12, 28)), S, 6.0)["state"] == "no_bars"
    assert BL.read(None, S, 6.0) == BL.empty("no_bars", S)
