"""🥇 Luk short research — exits.py (spec §3.4, package B, 2026-12-27). Every bar and price is invented. NEGATIVES are
marked. The two worked tables of the spec are pinned to 3 decimals."""
from __future__ import annotations

import copy
import random
from datetime import date, datetime, timedelta

import pytest

from chart_maps.gajjala.ledger import ET, UTC
from chart_maps.luk import constants as LC
from chart_maps.luk import short_ledger as SL
from chart_maps.luk.short_research import exits as EX
from chart_maps.luk.short_research import params as SP

PB, PA = LC.LUK_SHORT_SETUPS
D1, D2, D3, D4 = date(2026, 12, 14), date(2026, 12, 15), date(2026, 12, 16), date(2026, 12, 17)
HALF = date(2026, 12, 24)
KEYS = [v[0] for v in SP.EXIT_VARIANTS]
TARGET_KEYS = [v[0] for v in SP.EXIT_VARIANTS if v[2]]
GAP_KEYS = [v[0] for v in SP.EXIT_VARIANTS if v[3]]
OTHER_KEYS = [k for k in KEYS if k not in TARGET_KEYS]


# ── fixtures ──────────────────────────────────────────────────────────────────────────────────────────────────────
def et(d, hh, mm) -> datetime:
    return datetime(d.year, d.month, d.day, hh, mm, tzinfo=ET).astimezone(UTC)


def bar(d, hh, mm, o, h, lo, c) -> tuple:
    return (et(d, hh, mm), float(o), float(h), float(lo), float(c), 1000)


def sess(d, bars, close, ema, *, res="1m", prior_low=None, through=None, day=None, close_at=(16, 0)) -> dict:
    close_t = et(d, *close_at)
    return {"date": d.isoformat(), "res": res, "bars": bars, "open_t": et(d, 9, 30), "close_t": close_t,
            "through_t": (close_t if through is None else et(d, *through)) if res in ("1m", "5m") else None,
            "day": day, "close": close, "ema9_close": ema, "prior_low": prior_low}


def daily(d, o, h, lo, c, ema, prior_low=None) -> dict:
    return sess(d, [], c, ema, res="1d", prior_low=prior_low, day={"o": o, "h": h, "l": lo, "c": c})


def claim(setup=PB, trigger=50.0, stop=51.0, fill=50.0, at=(10, 0)) -> dict:
    return {"id": "x", "date": D1.isoformat(), "symbol": "AAAA", "setup": setup, "trigger": trigger, "stop": stop,
            "fill_px": fill, "fill_t": et(D1, *at).isoformat()}


def lows(*prices, known="2026-12-10") -> dict:
    return {"state": "ok", "why": None, "sessions_n": 250,
            "levels": [{"price": p, "kind": "swing_low", "label": "low", "date": "2026-12-07", "known_on": known}
                       for p in sorted(prices, reverse=True)]}


UNKNOWN = {"state": "unknown", "why": "parity_failed", "levels": [], "sessions_n": 0}


def s1(**kw) -> dict:
    return sess(D1, [bar(D1, 10, 0, 50.2, 50.3, 49.8, 49.9), bar(D1, 11, 0, 49.0, 49.1, 47.3, 47.6),
                     bar(D1, 15, 59, 48.0, 48.2, 48.0, 48.1)], 48.10, 50.10, **kw)


def s2() -> dict:
    return sess(D2, [bar(D2, 9, 30, 47.0, 47.2, 46.8, 46.9), bar(D2, 12, 0, 48.0, 49.0, 47.9, 48.9)], 48.90, 49.70,
                prior_low=47.30)


def s3() -> dict:
    return sess(D3, [bar(D3, 9, 30, 49.0, 49.5, 48.9, 49.4), bar(D3, 14, 0, 49.8, 50.6, 49.7, 50.3)], 50.30, 49.80,
                prior_low=46.80)


def run(key, sessions, levels=None, c=None) -> dict:
    return EX.simulate(c or claim(), sessions, lows(47.5) if levels is None else levels, key)


def shape(r) -> list:
    return [(round(x["frac"], 4), x["px"], x["why"]) for x in r["legs"]]


# ── the worked tables ─────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("key,legs,gross,day", [
    ("base_replay", [(1.0, 50.3, "ema9_close")], -0.300, D3),
    ("third_low", [(0.3333, 47.5, "target"), (0.6667, 50.3, "ema9_close")], 0.633, D3),
    ("weakness", [(0.3333, 47.5, "target"), (0.6667, 46.9, "gap_cover")], 2.900, D2),
    ("weakness_3", [(0.3333, 47.5, "target"), (0.6667, 46.9, "gap_cover")], 2.900, D2),
    ("time_2", [(1.0, 48.9, "time_limit")], 1.100, D2),
    ("time_3", [(1.0, 50.3, "ema9_close")], -0.300, D3)])
def test_the_worked_table(key, legs, gross, day):
    r = run(key, [s1(), s2(), s3()])
    assert r["state"] == "closed" and shape(r) == legs
    assert round(r["gross_r"], 3) == gross
    assert r["exit_date"] == day.isoformat() and r["why"] == legs[-1][2]
    assert r["remaining"] == 0 and sum(x["frac"] for x in r["legs"]) == pytest.approx(1)


def test_the_gap_cover_leg_is_stamped_at_the_end_of_the_first_minute():
    leg = run("weakness", [s1(), s2(), s3()])["legs"][-1]
    assert leg["t"] == et(D2, 9, 31).isoformat() and leg["res"] == "1m"


def test_the_tie_row_is_the_stop_and_says_so():
    a = s1()
    a["bars"][1] = bar(D1, 11, 0, 49.0, 51.05, 47.4, 48.0)
    for key in KEYS:
        r = run(key, [a, s2(), s3()])
        assert shape(r) == [(1.0, 51.0, "stop")] and round(r["gross_r"], 3) == -1.000, key
        assert (EX.F_TIE in r["flags"]) is (key in TARGET_KEYS), key


def test_the_gap_over_the_stop_row_is_out_at_the_open():
    a = s1()
    a["bars"][1] = bar(D1, 11, 0, 49.0, 49.1, 48.0, 48.2)
    b = sess(D2, [bar(D2, 9, 30, 52.4, 52.9, 52.0, 52.5)], 52.5, 50.2, prior_low=48.0)
    for key in KEYS:
        r = run(key, [a, b])
        assert shape(r) == [(1.0, 52.4, "stop_gap")] and round(r["gross_r"], 3) == -2.400, key


def test_the_second_worked_example_marks():
    quiet = [sess(D1, [bar(D1, 10, 0, 50, 50.1, 49.9, 50)], 49.0, 50.1),
             sess(D2, [bar(D2, 9, 30, 49, 49.2, 48.8, 49)], 48.0, 49.7, prior_low=48.0),
             sess(D3, [bar(D3, 9, 30, 48, 48.1, 45, 45)], 45.0, 48.8, prior_low=48.0),
             sess(D4, [bar(D4, 9, 30, 45, 45.1, 43, 43)], 43.0, 47.6, prior_low=45.0)]
    base, t3 = run("base_replay", quiet), run("time_3", quiet)
    assert base["state"] == "open" and base["gross_r"] is None and base["exit_t"] is None and base["why"] is None
    assert base["marks"][-2:] == [(D3.isoformat(), 5.0), (D4.isoformat(), 7.0)]
    assert base["known_through"] == D4.isoformat() and base["remaining"] == 1.0 and base["sessions"] == 4
    assert t3["gross_r"] == 5.0 and t3["exit_date"] == D3.isoformat() and t3["sessions"] == 3
    assert t3["marks"][-1] == (D4.isoformat(), 5.0)             # constant after the exit
    assert t3["marks"][-1][1] - base["marks"][-1][1] == -2.0


# ── base_replay beside the ledger ─────────────────────────────────────────────────────────────────────────────────
def _path(rng, sessions=4, gap=False) -> list:
    """1-minute sessions (30 minutes each) from 50.0; each bar opens at the last close, except overnight with `gap`."""
    out, px, low = [], 50.0, None
    d = D1
    for i in range(sessions):
        start, bars, prior = (10, 0) if i == 0 else (9, 30), [], low
        if gap and i:
            px = round(px + rng.uniform(-1.2, 1.2), 2)
        t = et(d, *start)
        for _ in range(30):
            c = round(px + rng.uniform(-0.25, 0.24), 2)
            h, lo = round(max(px, c) + rng.uniform(0, 0.08), 2), round(min(px, c) - rng.uniform(0, 0.08), 2)
            bars.append((t, px, h, lo, c, 1000))
            px, t = c, t + timedelta(minutes=1)
        low = min(b[3] for b in bars)
        out.append(sess(d, bars, px, round(50.4 - 0.1 * i + rng.uniform(-0.3, 0.3), 2), prior_low=prior))
        d += timedelta(days=1)
    return out


def _ledger_walk(c, sessions) -> dict:
    days = [{"date": s["date"], "bars": [b[:5] for b in s["bars"]], "close": s["close"], "ema9_close": s["ema9_close"]}
            for s in sessions]
    return SL.walk({"trigger": c["trigger"], "stop": c["stop"]}, {"fill_px": c["fill_px"], "fill_t": c["fill_t"]}, days)


def test_base_replay_equals_the_ledger_walk_when_nothing_opens_over_the_stop():
    rng, seen = random.Random(3), set()
    for _ in range(80):
        c, days = claim(), _path(rng)
        r, w = run("base_replay", days, c=c), _ledger_walk(c, days)
        assert r["why"] == w["exit"] and r["gross_r"] == w["r"] and r["exit_date"] == w["exit_date"]
        assert w["exit"] is not None or r["marks"][-1][1] == w["r_now"]
        seen.add(w["exit"])
    assert seen == {"stop", "ema9_close", None}


def test_base_replay_is_lower_by_the_opening_gap_over_the_stop():
    c = claim(trigger=50.0, stop=50.8, fill=49.9)
    days = [sess(D1, [bar(D1, 10, 0, 49.9, 50.0, 49.5, 49.6)], 49.6, 50.0),
            sess(D2, [bar(D2, 9, 30, 51.4, 51.6, 51.2, 51.5)], 51.5, 50.0, prior_low=49.5)]
    r, w = run("base_replay", days, c=c), _ledger_walk(c, days)
    assert w["exit"] == "stop" and r["why"] == "stop_gap"
    assert w["r"] - r["gross_r"] == pytest.approx((51.4 - 50.8) / 0.8, abs=1e-4)


def test_every_variant_ends_no_later_than_base_and_never_acts_before_the_fill():
    rng, closed = random.Random(11), 0
    for _ in range(200):
        days = _path(rng, gap=True)
        lv = lows(round(50 - rng.uniform(1.0, 2.0), 2))
        res = {k: run(k, days, lv) for k in KEYS}
        base = res["base_replay"]
        for k, r in res.items():
            assert r["state"] in ("closed", "open"), (k, r["why"])
            assert all(datetime.fromisoformat(x["t"]) >= et(D1, 10, 0) for x in r["legs"])
            assert sum(x["frac"] for x in r["legs"]) + r["remaining"] == pytest.approx(1)
            assert [m[0] for m in r["marks"]] == [s["date"] for s in days]
            if r["state"] == "closed":
                closed += 1
                assert r["remaining"] == 0 and r["marks"][-1][1] == r["gross_r"]
            if base["state"] == "closed":
                assert r["state"] == "closed", k
                assert datetime.fromisoformat(r["exit_t"]) <= datetime.fromisoformat(base["exit_t"]), k
    assert closed > 400


# ── NEGATIVE: levels ──────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("levels", [UNKNOWN, None, {}])
def test_negative_levels_not_known_blinds_the_target_variants_only(levels):
    for key in KEYS:
        r = EX.simulate(claim(), [s1(), s2(), s3()], levels, key)
        if key in TARGET_KEYS:
            assert r["state"] == "not_observable" and r["why"] == "prior lows not known"
            assert r["legs"] == [] and r["gross_r"] is None and r["marks"] == [] and r["known_through"] is None
        else:
            assert r["state"] == "closed", key


def test_negative_no_level_is_a_flag_and_the_other_rules_still_run():
    r = run("weakness", [s1(), s2(), s3()], lows())
    assert r["flags"] == ["no_prior_low"] and shape(r) == [(1.0, 46.9, "gap_cover")]
    assert run("base_replay", [s1(), s2(), s3()], lows())["flags"] == []


def test_negative_a_level_closer_than_the_minimum_is_not_the_target():
    r = run("third_low", [s1(), s2(), s3()], lows(49.2, 47.5))
    assert r["legs"][0]["px"] == 47.5
    exact = run("third_low", [s1(), s2(), s3()], lows(49.0, 47.5))          # 1R under the fill counts
    assert exact["legs"][0]["px"] == 49.0
    assert run("third_low", [s1()], lows(49.2))["flags"] == ["no_prior_low"]


@pytest.mark.parametrize("known", [D1.isoformat(), D2.isoformat(), None])
def test_negative_a_level_not_known_before_the_claim_raises(known):
    for key in KEYS:
        with pytest.raises(ValueError):
            run(key, [s1()], lows(47.5, known=known))


# ── NEGATIVE: no optimistic fill ──────────────────────────────────────────────────────────────────────────────────
def test_negative_a_target_never_fills_on_the_entry_bar():
    a = sess(D1, [bar(D1, 10, 0, 50.2, 50.3, 46.0, 48.0), bar(D1, 10, 1, 48.0, 48.1, 47.9, 48.0)], 48.0, 50.1)
    r = run("third_low", [a])
    assert r["legs"] == [] and r["state"] == "open"


def test_negative_a_touch_of_the_level_is_not_a_fill():
    a = sess(D1, [bar(D1, 10, 0, 50, 50.1, 49.9, 50), bar(D1, 10, 1, 49, 49, 47.5, 48)], 48.0, 50.1)
    assert run("third_low", [a])["legs"] == []
    a["bars"][1] = bar(D1, 10, 1, 49, 49, 47.49, 48)
    assert shape(run("third_low", [a])) == [(0.3333, 47.5, "target")]


def test_negative_a_bar_that_opens_under_the_level_still_pays_the_level():
    a = sess(D1, [bar(D1, 10, 0, 50, 50.1, 49.9, 50), bar(D1, 10, 1, 46.0, 46.2, 45.0, 46.1)], 46.1, 50.1)
    assert run("third_low", [a])["legs"][0]["px"] == 47.5


def test_a_parabolic_short_covers_all_at_its_level():
    a = sess(D1, [bar(D1, 10, 0, 50, 50.1, 49.9, 50), bar(D1, 10, 1, 48, 48, 47, 47.2)], 47.2, 50.1)
    r = run("third_low", [a], c=claim(PA))
    assert shape(r) == [(1.0, 47.5, "target")] and r["gross_r"] == 2.5 and r["state"] == "closed"


def test_negative_the_gap_cover_is_never_the_open_print():
    r = run("weakness", [s1(), s2()])
    assert r["legs"][-1]["px"] == 46.9 != s2()["bars"][0][1]


def test_the_five_minute_gap_cover_waits_for_the_first_five_minutes():
    b = dict(s2(), res="5m")
    leg = run("weakness", [s1(), b])["legs"][-1]
    assert leg["t"] == et(D2, 9, 35).isoformat() and leg["res"] == "5m"


def test_negative_the_stop_beats_the_gap_cover_in_the_first_bar():
    b = s2()
    b["bars"][0] = bar(D2, 9, 30, 47.0, 51.2, 46.8, 46.9)
    r = run("weakness", [s1(), b])
    assert shape(r)[-1] == (0.6667, 51.0, "stop") and EX.F_TIE in r["flags"]


@pytest.mark.parametrize("open_px,prior_low", [(47.3, 47.3), (47.6, 47.3), (50.0, 52.0)])
def test_negative_no_gap_cover_without_an_open_under_the_low_and_the_fill(open_px, prior_low):
    b = sess(D2, [bar(D2, 9, 30, open_px, 50.2, 47.0, 47.1)], 47.1, 49.7, prior_low=prior_low)
    assert "gap_cover" not in [x["why"] for x in run("weakness", [s1(), b])["legs"]]


def test_negative_the_first_session_never_gap_covers():
    a = sess(D1, [bar(D1, 9, 30, 50, 50.1, 49.9, 50)], 49.0, 50.1, prior_low=60.0)
    assert run("weakness", [a], c=claim(at=(9, 30)))["legs"] == []


# ── NEGATIVE: the entry bar ───────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("res,flags", [("5m", ["entry_bar_order_unknown"]), ("1m", [])])
def test_negative_the_entry_bar_over_the_stop_is_the_stop(res, flags):
    a = sess(D1, [bar(D1, 9, 55, 52, 53, 50, 50.2), bar(D1, 10, 0, 50.2, 51.0, 49.8, 49.9)], 49.0, 50.1, res=res)
    r = run("base_replay", [a], c=claim(at=(10, 0)))
    assert shape(r) == [(1.0, 51.0, "stop")] and r["flags"] == flags


def test_the_five_minute_entry_bar_is_the_one_holding_the_fill_minute():
    a = sess(D1, [bar(D1, 9, 55, 52, 53, 50, 50.2), bar(D1, 10, 0, 51.5, 51.6, 49.8, 49.9)], 49.0, 50.1, res="5m")
    r = run("base_replay", [a], c=claim(at=(10, 4)))
    assert r["why"] == "stop" and r["legs"][0]["px"] == 51.0        # an entry bar opening over the stop is no stop_gap


def test_negative_bars_before_the_fill_are_ignored():
    a = sess(D1, [bar(D1, 9, 40, 52, 53, 45, 50.2), bar(D1, 10, 0, 50, 50.1, 49.9, 50)], 49.0, 50.1)
    assert run("third_low", [a])["legs"] == []


# ── NEGATIVE: coverage ────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("first,why", [
    (lambda: s1(through=(15, 0)), EX.ENTRY_CUT),
    (lambda: s1(through=(9, 50)), EX.ENTRY_CUT),
    (lambda: daily(D1, 50.5, 51, 47.3, 48.1, 50.1), EX.NO_ENTRY_BARS),
    (lambda: sess(D1, [bar(D1, 11, 0, 49, 49, 48, 48)], 48.1, 50.1), EX.NO_FILL_BAR),
    (lambda: s2(), EX.NO_ENTRY_SESSION)])
def test_negative_an_entry_session_that_cannot_be_seen(first, why):
    for key in KEYS:
        r = run(key, [first()], lows(40.0))
        assert (r["state"], r["why"]) == ("not_observable", why), key
        assert r["gross_r"] is None and r["marks"] == []


def test_negative_no_sessions_at_all_is_not_open():
    assert run("base_replay", [])["state"] == "not_observable"


def test_a_stop_seen_before_the_cut_still_counts():
    a = sess(D1, [bar(D1, 10, 0, 50, 50.1, 49.9, 50), bar(D1, 10, 1, 50, 51.2, 50, 51)], 51, 50.1, through=(10, 30))
    r = run("base_replay", [a])
    assert r["state"] == "closed" and r["gross_r"] == -1.0
    assert r["marks"] == [] and r["known_through"] is None


def test_negative_a_bar_still_forming_at_the_cut_is_not_read():
    b = sess(D2, [bar(D2, 9, 30, 47.0, 47.2, 46.8, 46.9)], 48.9, 49.7, res="5m", prior_low=47.3, through=(9, 33),
             day={"o": 47.0, "h": 49, "l": 46.8, "c": 48.9})
    r = run("weakness", [s1(), b])
    assert (r["state"], r["why"]) == ("not_observable", EX.NO_GAP_PRICE)


def test_negative_a_gap_on_a_daily_bar_has_no_observable_price():
    b = daily(D2, 47.0, 49.0, 46.8, 48.9, 49.7, prior_low=47.3)
    for key in KEYS:
        r = run(key, [s1(), b, s3()])
        if key in GAP_KEYS:
            assert (r["state"], r["why"]) == ("not_observable", EX.NO_GAP_PRICE)
            assert shape(r) == [(0.3333, 47.5, "target")] and r["gross_r"] is None and r["remaining"] < 1
            assert r["marks"] == [(D1.isoformat(), 2.1)] and r["known_through"] == D1.isoformat()
        else:
            assert r["state"] == "closed", key


def test_negative_the_prior_low_missing_blinds_a_gap_variant_only():
    b = dict(s2(), prior_low=None)
    assert run("weakness", [s1(), b])["why"] == EX.NO_PRIOR_LOW
    assert run("third_low", [s1(), b, s3()])["state"] == "closed"


def test_a_daily_bar_that_proves_nothing_happened_is_walked():
    a = s1()
    a["bars"][1] = bar(D1, 11, 0, 49.0, 49.1, 48.0, 48.2)
    b = daily(D2, 48.2, 50.9, 47.5, 48.0, 49.7, prior_low=48.0)
    for key in ("base_replay", "third_low", "weakness"):
        r = run(key, [a, b])
        assert r["state"] == "open" and r["known_through"] == D2.isoformat(), key


@pytest.mark.parametrize("high,low,blind", [(51.0, 48.0, KEYS), (50.0, 47.4, TARGET_KEYS), (None, 48.0, KEYS)])
def test_negative_a_daily_bar_that_proves_nothing_is_not_observable(high, low, blind):
    a = s1()
    a["bars"][1] = bar(D1, 11, 0, 49.0, 49.1, 48.0, 48.2)
    b = daily(D2, 48.2, high, low, 48.4, 49.7, prior_low=48.0)
    for key in KEYS:
        r = run(key, [a, b])
        assert (r["why"] == EX.SESSION_CUT) is (key in blind), key


def test_negative_a_session_with_nothing_saved_is_not_open():
    r = run("base_replay", [s1(), sess(D2, [], None, None, res=None)])
    assert r["state"] == "not_observable" and r["marks"][-1][0] == D1.isoformat()


@pytest.mark.parametrize("close,ema", [(None, 49.7), (48.9, None), (float("nan"), 49.7)])
def test_negative_a_missing_daily_close_or_average_is_not_observable(close, ema):
    b = dict(s2(), close=close, ema9_close=ema)
    r = run("base_replay", [s1(), b, s3()])
    assert (r["state"], r["why"]) == ("not_observable", EX.NO_DAILY) and len(r["marks"]) == 1


def test_a_close_exactly_at_the_average_holds():
    a = s1()
    a["ema9_close"] = a["close"]
    assert run("base_replay", [a])["state"] == "open"


def test_negative_prints_after_a_half_day_close_are_ignored():
    c = dict(claim(), date=HALF.isoformat(), fill_t=et(HALF, 10, 0).isoformat())
    bars = [bar(HALF, 10, 0, 50, 50.1, 49.9, 50) + ("rth",), bar(HALF, 12, 59, 49, 49.1, 48.9, 49) + ("rth",),
            bar(HALF, 13, 0, 49, 55, 40, 49) + ("rth",), bar(HALF, 15, 0, 49, 55, 40, 49) + ("rth",)]
    r = EX.simulate(c, [sess(HALF, bars, 49.0, 50.1, close_at=(13, 0), through=(16, 0))], lows(47.5), "third_low")
    assert r["legs"] == [] and r["state"] == "open" and r["marks"] == [(HALF.isoformat(), 1.0)]


def test_a_missing_minute_inside_a_covered_window_is_no_trade():
    assert run("base_replay", [s1()])["state"] == "open"        # three bars all day, complete to the close


def test_negative_marks_stop_at_the_first_session_not_seen_to_its_close():
    gone = sess(D3, [], None, None, res=None)
    r = run("time_2", [s1(), s2(), gone, daily(D4, 48, 49, 47, 48, 49)])
    assert r["state"] == "closed" and [m[0] for m in r["marks"]] == [D1.isoformat(), D2.isoformat()]


# ── NEGATIVE: junk in ─────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("bad", [{"stop": 50.0}, {"stop": 49.0}, {"fill_px": 51.0}, {"fill_px": None},
                                 {"fill_t": None}, {"date": None}, {"trigger": float("nan")}])
def test_negative_a_claim_without_a_plan_or_fill_raises(bad):
    with pytest.raises(ValueError):
        run("base_replay", [s1()], c=dict(claim(), **bad))


def test_negative_an_unlisted_variant_or_unordered_sessions_raise():
    with pytest.raises(ValueError):
        run("hold_forever", [s1()])
    for bad in ([s1(), s1()], [s2(), s1()]):
        with pytest.raises(ValueError):
            run("base_replay", bad)


def test_inputs_are_not_changed_and_the_reasons_are_listed():
    args = (claim(), [s1(), s2(), s3()], lows(47.5))
    before = copy.deepcopy(args)
    for key in KEYS:
        r = EX.simulate(*args, key)
        assert set(x["why"] for x in r["legs"]) <= set(EX.WHYS) and set(r["flags"]) <= set(EX.FLAGS)
    assert args == before
    assert len(set(EX.NOT_OBSERVABLE_WHYS)) == len(EX.NOT_OBSERVABLE_WHYS)


# ── a gap bar with the target still resting (2026-12-27) ─────────────────────────────────────────────────────────
def gap_day(o=47.0, h=47.2, lo=45.8, c=46.0):
    a = sess(D1, [bar(D1, 10, 0, 50, 50.1, 49.9, 50), bar(D1, 11, 0, 49.5, 49.6, 49.0, 49.0)], 49.0, 50.1)
    return [a, sess(D2, [bar(D2, 9, 30, o, h, lo, c)], 48.0, 49.7, prior_low=48.9)]


@pytest.mark.parametrize("key", ["weakness", "weakness_3"])
def test_negative_a_resting_target_on_the_gap_bar_fills_at_its_own_price_and_only_the_rest_at_the_close(key):
    r = run(key, gap_day())
    assert shape(r) == [(0.3333, 47.5, "target"), (0.6667, 46.0, "gap_cover")] and r["gross_r"] == 3.5
    assert [x["t"] for x in r["legs"]] == [et(D2, 9, 30).isoformat(), et(D2, 9, 31).isoformat()]
    assert run("third_low", gap_day())["legs"][0]["px"] == r["legs"][0]["px"]


def test_a_gap_bar_that_never_trades_through_the_target_covers_all_at_its_close():
    r = run("weakness", gap_day(o=48.0, h=48.2, lo=47.5, c=47.9))       # a touch is no fill
    assert shape(r) == [(1.0, 47.9, "gap_cover")]


def test_a_parabolic_target_on_the_gap_bar_leaves_nothing_for_the_gap_cover():
    r = run("weakness", gap_day(), c=claim(PA))
    assert shape(r) == [(1.0, 47.5, "target")] and r["gross_r"] == 2.5 and r["state"] == "closed"


def test_negative_the_stop_still_beats_both_on_the_gap_bar():
    r = run("weakness", gap_day(h=51.0))
    assert shape(r) == [(1.0, 51.0, "stop")] and r["flags"] == [EX.F_TIE]


# ── a session that is blank for a named reason ───────────────────────────────────────────────────────────────────
def test_negative_a_later_blank_session_carries_its_own_reason():
    gone = dict(sess(D2, [], None, None, res=None), blind=EX.SPLIT_OR_SQUEEZE)
    r = run("base_replay", [s1(), gone])
    assert (r["state"], r["why"], r["gross_r"]) == ("not_observable", EX.SPLIT_OR_SQUEEZE, None)
    assert r["known_through"] == D1.isoformat()


def test_the_entry_sessions_own_bars_are_read_before_the_reason_counts():
    a = dict(s1(), close=None, ema9_close=None, blind=EX.SPLIT_OR_SQUEEZE)
    assert run("base_replay", [a])["why"] == EX.SPLIT_OR_SQUEEZE
    a["bars"][1] = bar(D1, 11, 0, 49.0, 51.2, 48.0, 51.0)
    assert run("base_replay", [a])["gross_r"] == -1.0                 # the stop was seen that day: it counts
