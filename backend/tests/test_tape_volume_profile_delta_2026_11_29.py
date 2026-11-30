"""📊 orderflow.tape — the volume profile WITH a bar-direction delta (2026-11-29, spec vprofile §3.1, WP be).

Ajay, verbatim (2026-11-29): "Can you draw me a volume profile with Delta please on our charts in watch list from Previous
day market open to current please? Like the one on Trading view".

Pins: `volume_profile` byte-identical to the goldens captured BEFORE the value-area walk moved (step 1); ONE walk
(`_value_area`) shared by both functions; `bar_sides`; the spread over touched rows; the negatives (junk frames, junk
rows, a flat range, a halt, ties). Display only, UNMEASURED.
"""
import json
import os
import re
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from orderflow import tape as TP  # noqa: E402

SRC = open(TP.__file__, encoding="utf-8").read()


# ── step 1: the goldens of the CURRENT volume_profile (captured on 262d0998, before tape.py changed) ─────────────────
def fx_heavy():
    idx = pd.date_range("2026-07-02 14:00", periods=30, freq="1min", tz="UTC")
    close = [100.0] * 10 + [105.0] * 10 + [110.0] * 10
    vol = [100] * 10 + [10000] * 10 + [100] * 10
    return pd.DataFrame({"close": close, "volume": vol}, index=idx)


def fx_flat():
    idx = pd.date_range("2026-07-02 14:00", periods=5, freq="1min", tz="UTC")
    return pd.DataFrame({"close": [50.0] * 5, "volume": [100] * 5}, index=idx)


def fx_walk(vwap=True, seed=20261129, n=600, base=12.0):
    rng = np.random.default_rng(seed)
    close = base * np.exp(np.cumsum(rng.normal(0, 0.004, n)))
    vol = rng.integers(100, 20000, n).astype(float)
    idx = pd.date_range("2026-11-25 14:30", periods=n, freq="1min")
    df = pd.DataFrame({"close": close, "volume": vol}, index=idx)
    if vwap:
        df["vwap_bar"] = close * (1 + rng.normal(0, 0.001, n))
    return df


def fx_penny(seed=7, n=400):
    """A sub-$1 frame × 100, the way si_poc feeds the engine (PRICE_UNIT)."""
    rng = np.random.default_rng(seed)
    close = 0.12 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    vol = rng.integers(1000, 500000, n).astype(float)
    idx = pd.date_range("2026-11-25 14:30", periods=n, freq="1min")
    df = pd.DataFrame({"close": close, "volume": vol, "vwap_bar": close * (1 + rng.normal(0, 0.002, n))}, index=idx)
    df["close"] = df["close"] * 100
    df["vwap_bar"] = df["vwap_bar"] * 100
    return df


GOLDENS = {
    "heavy": {"poc": 105.12, "session_high": 110.0, "session_low": 100.0, "value_area_high": 105.12,
              "value_area_low": 105.12, "value_area_pct": 70},
    "flat": None,
    "walk_vwap": {"poc": 10.45, "session_high": 12.13, "session_low": 9.77, "value_area_high": 11.16,
                  "value_area_low": 9.8, "value_area_pct": 70},
    "walk_close": {"poc": 10.45, "session_high": 12.14, "session_low": 9.77, "value_area_high": 11.16,
                   "value_area_low": 9.8, "value_area_pct": 70},
    "penny_cents": {"poc": 8.01, "session_high": 12.05, "session_low": 7.74, "value_area_high": 10.06,
                    "value_area_low": 7.8, "value_area_pct": 70},
}
FIXTURES = {"heavy": fx_heavy, "flat": fx_flat, "walk_vwap": lambda: fx_walk(True), "walk_close": lambda: fx_walk(False),
            "penny_cents": fx_penny}


@pytest.mark.parametrize("name", list(GOLDENS))
def test_volume_profile_is_byte_identical_to_the_goldens(name):
    got = TP.volume_profile(FIXTURES[name]())
    assert json.dumps(got, sort_keys=True) == json.dumps(GOLDENS[name], sort_keys=True)


# ── ONE walk ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_value_area_walk_exists_once_and_both_functions_call_it(monkeypatch):
    assert SRC.count("while covered / total < VALUE_AREA_PCT") == 1
    assert SRC.count("def _value_area(") == 1
    calls = []
    real = TP._value_area

    def spy(b):
        calls.append(len(b))
        return real(b)
    monkeypatch.setattr(TP, "_value_area", spy)
    TP.volume_profile(fx_heavy())
    assert len(calls) == 1
    TP.volume_profile_delta(ohlcv([(10, 11, 9, 10.5, 100), (10.5, 12, 10, 11, 200)]))
    assert len(calls) == 2


# ── bar_sides ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_bar_sides_up_down_and_flat_by_the_previous_close():
    assert TP.bar_sides([10.0], [11.0]) == [1]
    assert TP.bar_sides([11.0], [10.0]) == [-1]
    assert TP.bar_sides([10.0, 10.5], [10.2, 10.5]) == [1, 1]          # flat above the previous close → +1
    assert TP.bar_sides([10.0, 10.1], [10.2, 10.1]) == [1, -1]         # flat below the previous close → −1
    assert TP.bar_sides([10.0, 10.2], [10.2, 10.2]) == [1, 0]          # flat equal to the previous close → 0
    assert TP.bar_sides([10.0], [10.0]) == [0]                          # NEGATIVE first bar flat → 0
    assert TP.bar_sides([], []) == []


# ── helpers ──────────────────────────────────────────────────────────────────────────────────────────────────────
def ohlcv(rows, start="2026-11-25 14:30"):
    idx = pd.date_range(start, periods=len(rows), freq="1min")
    return pd.DataFrame([{"open": o, "high": h, "low": lo, "close": c, "volume": v} for o, h, lo, c, v in rows],
                        index=idx)


def walk_ohlcv(n=500, seed=3, base=20.0):
    rng = np.random.default_rng(seed)
    c = base * np.exp(np.cumsum(rng.normal(0, 0.003, n)))
    o = np.r_[c[0], c[:-1]]
    w = np.abs(rng.normal(0, 0.002, n)) * c
    return pd.DataFrame({"open": o, "high": np.maximum(o, c) + w, "low": np.minimum(o, c) - w, "close": c,
                         "volume": rng.integers(100, 9000, n).astype(float)},
                        index=pd.date_range("2026-11-25 14:30", periods=n, freq="1min"))


def total_of(p):
    return sum(r[2] + r[3] for r in p["rows"])


# ── the spread ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_one_bar_spanning_k_buckets_puts_volume_over_k_in_each():
    n = TP.PROFILE_BUCKETS
    # range 100..140 → step 1.0; the second bar spans 110.2..113.7 → buckets 10..13 (k = 4)
    df = ohlcv([(100, 100.5, 100, 100.5, 1), (111, 113.7, 110.2, 112, 400), (139, 140, 139.5, 139.6, 1)])
    p = TP.volume_profile_delta(df)
    assert len(p["rows"]) == n
    for i in range(10, 14):
        assert p["rows"][i][2] == pytest.approx(100.0)                   # an up bar → all buy
        assert p["rows"][i][3] == 0.0
    assert p["rows"][9][2] == 0.0 and p["rows"][14][2] == 0.0
    assert total_of(p) == pytest.approx(402.0, abs=1e-6)


def test_the_sum_of_every_row_equals_the_volume():
    df = walk_ohlcv()
    p = TP.volume_profile_delta(df)
    assert total_of(p) == pytest.approx(float(df["volume"].sum()), abs=1e-6)
    assert p["buy"] + p["sell"] == pytest.approx(float(df["volume"].sum()), abs=1e-6)
    assert p["bars"] == len(df)


def test_a_zero_side_bar_splits_half_and_half():
    p = TP.volume_profile_delta(ohlcv([(10, 10, 10, 10, 100), (11, 11, 11, 11, 7)]))
    assert p["rows"][0][2] == pytest.approx(50.0) and p["rows"][0][3] == pytest.approx(50.0)
    assert p["rows"][-1][2] == pytest.approx(7.0) and p["rows"][-1][3] == 0.0      # flat above the prior close → buy


# ── negatives ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_junk_frames_answer_None_without_raising():
    assert TP.volume_profile_delta(None) is None
    assert TP.volume_profile_delta(pd.DataFrame()) is None
    df = walk_ohlcv(20)
    for c in ("open", "high", "low", "close", "volume"):
        assert TP.volume_profile_delta(df.drop(columns=[c])) is None
    nan = df.copy()
    nan[:] = np.nan
    assert TP.volume_profile_delta(nan) is None
    zero = df.copy()
    zero["volume"] = 0.0
    assert TP.volume_profile_delta(zero) is None


def test_NEGATIVE_a_flat_range_is_one_row_and_its_own_value_area():
    p = TP.volume_profile_delta(ohlcv([(5.0, 5.0, 5.0, 5.0, 100)] * 6))
    assert len(p["rows"]) == 1
    assert p["rows"][0][:2] == (5.0, 5.0)
    assert (p["poc_index"], p["val_index"], p["vah_index"]) == (0, 0, 0)
    assert p["poc"] == p["value_area_low"] == p["value_area_high"] == 5.0
    assert p["buy"] + p["sell"] == pytest.approx(600.0)


def test_NEGATIVE_junk_rows_are_dropped_and_the_answer_equals_the_clean_one():
    clean = walk_ohlcv(120)
    junk = ohlcv([(np.nan, 20, 19, 19.5, 100), (20, 21, 19, 20, np.inf), (20, 21, 19, 20, 0), (20, 21, 19, 20, -5),
                  (1, 2, 0, 1, 100), (1, 2, -1, 1, 100), (20, 19, 21, 20, 100), (20, "x", 19, 20, 100)],
                 start="2026-11-25 20:00")
    both = pd.concat([clean, junk]).sort_index()
    assert json.dumps(TP.volume_profile_delta(both), sort_keys=True) == \
        json.dumps(TP.volume_profile_delta(clean), sort_keys=True)


def test_a_halted_stretch_is_no_error_and_bars_counts_the_rows_present():
    a = walk_ohlcv(60)
    b = walk_ohlcv(60, seed=4)
    b.index = b.index + pd.Timedelta(minutes=60 + 45)
    p = TP.volume_profile_delta(pd.concat([a, b]))
    assert p is not None and p["bars"] == 120


def test_ties_pick_the_lower_index_like_the_old_engine():
    # two equal heaviest rows at the bottom and the top
    p = TP.volume_profile_delta(ohlcv([(10, 10.1, 10, 10.1, 500), (19.9, 20, 19.9, 20, 500), (15, 15.1, 15, 15.1, 1)]))
    tot = [r[2] + r[3] for r in p["rows"]]
    heavy = [i for i, t in enumerate(tot) if t == max(tot)]
    assert len(heavy) >= 2 and p["poc_index"] == min(heavy)


def test_keys_rounding_and_no_nan():
    p = TP.volume_profile_delta(walk_ohlcv())
    assert tuple(p) == TP.PROFILE_DELTA_KEYS
    json.dumps(p, allow_nan=False)
    for r in p["rows"]:
        assert r[0] == round(r[0], 2) and r[1] == round(r[1], 2)
    for k in ("poc", "value_area_low", "value_area_high", "session_low", "session_high"):
        assert p[k] == round(p[k], 2)
    assert p["value_area_pct"] == int(TP.VALUE_AREA_PCT * 100)
    assert p["val_index"] <= p["poc_index"] <= p["vah_index"]
    lows = [r[0] for r in p["rows"]]
    assert lows == sorted(lows)


def test_the_bucket_count_is_the_engines_constant(monkeypatch):
    monkeypatch.setattr(TP, "PROFILE_BUCKETS", 7)
    assert len(TP.volume_profile_delta(walk_ohlcv())["rows"]) == 7


def test_the_new_function_types_no_bucket_count_or_share():
    body = re.search(r"def volume_profile_delta\([\s\S]*?(?=\ndef )", SRC).group(0)
    code = re.sub(r'"""[\s\S]*?"""', "", body)
    assert not re.search(r"(?<![\w.])(40|0\.70?)(?![\w.])", code)
