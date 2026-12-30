"""Support tab, "Last 24 hours" read: the ENGINE half (2026-12-29).

Ajay on CRML: "Our calculation is wrong can make sure our logic is right please
on 24 hour time frame". This package corrected what the engine modules SAY and
added one additive hook (`price_zones.compute(touch_stamp=)`), so an intraday
touch can name its own bar. No rule, threshold or default moved, and the
negatives below carry that claim.
"""
from __future__ import annotations

import copy
import inspect

import numpy as np
import pandas as pd
import pytest

from daytrading import data as DD
from supply_demand import patterns as P
from supply_demand import price_zones as PZ
from supply_demand import smc
from supply_demand import timeframes as TF


# --- fixtures ---------------------------------------------------------------

def _frame(rows, freq="15min", index=None):
    """rows = [(open, high, low, close)]"""
    return pd.DataFrame(
        {"open": [r[0] for r in rows], "high": [r[1] for r in rows],
         "low": [r[2] for r in rows], "close": [r[3] for r in rows],
         "volume": [1_000 + i for i in range(len(rows))]},
        index=(pd.date_range("2026-01-05 14:30", periods=len(rows), freq=freq)
               if index is None else index))


def _smc_frame():
    """Flat bars, a sweep candle, then a displacement up through structure."""
    rows = [(100, 101, 99, 100.2)] * 40
    rows += [(100, 100.5, 99.5, 100)] * 5
    rows += [(100.4, 100.5, 96.0, 99.2)]
    rows += [(99.3, 106, 99.2, 105.5)] * 4
    rows += [(105.5, 106, 104.5, 105)] * 6
    return _frame(rows)


def _wave(n=90, index=None):
    """A deterministic oscillation: several swing highs and lows per side."""
    mid = 10 + np.sin(np.arange(n) / 3.0) + 0.4 * np.sin(np.arange(n) / 11.0)
    return _frame([(m, m + 0.05, m - 0.05, m + 0.01) for m in mid], index=index)


def _minutes(day, start, end, session):
    idx = pd.date_range(f"{day} {start}", f"{day} {end}", freq="1min",
                        tz="America/New_York").tz_convert("UTC")
    return pd.DataFrame({"open": 1.0, "high": 1.1, "low": 0.9, "close": 1.05,
                         "volume": 100, "session": session}, index=idx)


def _ext_raw():
    return pd.concat([_minutes("2026-09-17", "04:00", "04:29", "premarket"),
                      _minutes("2026-09-17", "09:30", "09:59", "rth"),
                      _minutes("2026-09-17", "16:00", "16:29", "afterhours")])


def _bands(out):
    """Every band the payload carries, whichever key it sits under."""
    singles = [out["nearest_resistance"], out["nearest_support"]]
    return (out["supply_zones"] + out["demand_zones"]
            + [z for z in singles if z])


def _without_dates(out):
    out = copy.deepcopy(out)
    for z in _bands(out):
        z.pop("touch_dates", None)
    return out


# --- NEGATIVE: no rule moved ------------------------------------------------

def test_no_smc_constant_moved():
    assert {k: getattr(smc, k) for k in (
        "SWING_WINDOW", "MIN_DISPLACEMENT_ATR", "SWEEP_LOOKBACK",
        "SWEEP_MAX_AGE", "BOS_MAX_BARS", "OB_MAX_BARS", "MITIGATION_NEAR_PCT",
        "STOP_BUFFER_ATR", "MIN_STOP_ATR")} == {
        "SWING_WINDOW": 3, "MIN_DISPLACEMENT_ATR": 1.2, "SWEEP_LOOKBACK": 60,
        "SWEEP_MAX_AGE": 30, "BOS_MAX_BARS": 12, "OB_MAX_BARS": 6,
        "MITIGATION_NEAR_PCT": 1.0, "STOP_BUFFER_ATR": 0.2,
        "MIN_STOP_ATR": 0.5}
    assert smc.CITED is False


def test_no_patterns_constant_moved_and_no_second_atr_period():
    assert {k: getattr(P, k) for k in (
        "MIN_DISPLACEMENT_ATR", "MIN_GAP_PCT", "MAX_FILL_PCT", "FVG_LOOKBACK",
        "STOP_BUFFER_ATR", "MIN_STOP_BUFFER_PCT", "DEFAULT_TARGET_R")} == {
        "MIN_DISPLACEMENT_ATR": 0.8, "MIN_GAP_PCT": 0.15, "MAX_FILL_PCT": 50.0,
        "FVG_LOOKBACK": 120, "STOP_BUFFER_ATR": 0.25,
        "MIN_STOP_BUFFER_PCT": 0.10, "DEFAULT_TARGET_R": 2.0}
    assert "ATR_PERIOD" not in vars(P)


def test_the_bound_defaults_a_sentence_will_read_are_the_constants():
    """The tab's sentences read these off the signatures, because a default is
    bound at import and the module constant beside it is not what runs."""
    def default(fn, name):
        return inspect.signature(fn).parameters[name].default
    assert default(smc.order_blocks, "lookback") == smc.SWEEP_LOOKBACK
    assert default(P.atr, "period") == 14
    assert default(P.trade_levels, "buffer_atr") == P.STOP_BUFFER_ATR


# --- smc: the words -----------------------------------------------------------

def test_source_note_says_unscored_and_uncited():
    note = smc.SOURCE_NOTE
    assert "no canonical text" in note.lower()
    assert "not written to the forward ledger" in note
    assert "UNMEASURED" in note
    assert "scored forward" not in note
    assert "measured rather than assumed" not in note


def test_nothing_here_records_a_setup_so_the_note_stays_true():
    """If someone starts recording, this fails and forces the words to change."""
    assert "record_observation" not in inspect.getsource(smc)


def test_every_setup_carries_the_note():
    setups = smc.find_setups(_smc_frame())
    assert setups
    assert all(s["note"] == smc.SOURCE_NOTE for s in setups)


def test_docstrings_drop_the_two_false_claims():
    assert "strict" not in smc.swing_points.__doc__
    assert "which is tighter" not in smc.__doc__
    assert "never closer to the entry" in smc.__doc__


# --- smc: the behaviour those words describe ----------------------------------

def test_tied_lows_are_each_a_swing():
    rows = [(10, 10.5, 9.8, 10)] * 5 + [(10, 10.5, 9.0, 10)] * 3 \
        + [(10, 10.5, 9.8, 10)] * 5
    lows, _ = smc.swing_points(_frame(rows))
    assert [i for i, p in lows if p == 9.0] == [5, 6, 7]


def test_first_break_is_choch_and_later_closes_repeat_the_level():
    """One swing high at bar 5, one swing low at bar 10, then three closes
    above that same high: three events, ONE level."""
    rows = [(10, 10.2, 9.8, 10)] * 5
    rows += [(10, 11.0, 9.8, 10)]
    # highs step down after bar 5, because a tie would be a swing of its own
    rows += [(10, 10.2 - i * 0.01, 9.0 if i == 4 else 9.8, 10) for i in range(9)]
    rows += [(11.1, 11.3 + i * 0.1, 11.0, 11.2 + i * 0.1) for i in range(3)]
    breaks = smc.structure_breaks(_frame(rows))
    assert len(breaks) == 3
    assert {(b["level_idx"], b["direction"]) for b in breaks} == {(5, "bullish")}
    assert breaks[-1]["kind"] == "CHoCH"           # newest first: oldest is last
    assert [b["kind"] for b in breaks[:-1]] == ["BOS", "BOS"]


def test_stop_tight_is_never_closer_than_the_full_stop():
    setups = smc.find_setups(_smc_frame(), limit=50)
    assert setups
    assert all(s["stop_tight"] <= s["stop"] for s in setups)


# --- timeframes ---------------------------------------------------------------

def test_ext_session_span_is_built_from_the_session_constants(monkeypatch):
    assert TF.ext_session_span() == (
        f"{DD.ET_PREMARKET_OPEN:%H:%M}–{DD.ET_AFTERHOURS_CLOSE:%H:%M} ET")
    assert TF.ext_session_span() == "04:00–20:00 ET"
    monkeypatch.setattr(DD, "ET_AFTERHOURS_CLOSE",
                        DD.ET_AFTERHOURS_CLOSE.replace(hour=17))
    assert TF.ext_session_span() == "04:00–17:00 ET"


@pytest.mark.parametrize("tf", [TF.M1_TODAY, TF.M5_TODAY, TF.H24])
def test_ext_source_makes_no_claim_about_what_is_read(tf):
    raw = _ext_raw()
    df, meta = TF.frame_for("CRML", tf, raw=raw, allow_ext=True)
    assert df is not None and len(df)
    bar_label = TF.tf_spec(tf)["bar_label"]
    assert meta["source"] == (
        f"1-minute bars resampled to {bar_label}, pre/post market drawn")
    for word in ("structure", "RTH", "read"):
        assert word not in meta["source"]
    assert meta["as_of"] == str(raw.index[-1])      # untouched, still a string


@pytest.mark.parametrize("tf", [TF.M15, TF.H1])
def test_a_regular_hours_frame_still_says_rth_only(tf):
    raw = _minutes("2026-09-17", "09:30", "15:59", "rth")
    _df, meta = TF.frame_for("CRML", tf, raw=raw)
    assert meta["source"].endswith("RTH only")
    assert "pre/post" not in meta["source"]


def test_ext_frames_are_still_refused_without_the_opt_in():
    df, meta = TF.frame_for("CRML", TF.H24, raw=_ext_raw())
    assert df is None and meta["available"] is False


def test_there_is_still_one_resample_call():
    src = inspect.getsource(TF)
    assert src.count(".resample(") == 1
    assert "structure from RTH" not in src


# --- price_zones: touch_stamp ---------------------------------------------------

def test_no_stamp_is_the_old_answer():
    df = _wave()
    out = PZ.compute(df)
    assert out == PZ.compute(df, touch_stamp=None)
    days = {ts.strftime("%Y-%m-%d") for ts in df.index}
    assert _bands(out)
    assert all(z["touch_dates"] and set(z["touch_dates"]) <= days
               for z in _bands(out))


def test_a_stamp_changes_touch_dates_and_nothing_else():
    df = _wave()
    plain = PZ.compute(df)
    out = PZ.compute(df, touch_stamp=lambda ts: "S" + str(ts))
    stamps = {"S" + str(ts) for ts in df.index}
    for z in _bands(out):
        assert len(z["touch_dates"]) == z["touches"]
        assert set(z["touch_dates"]) <= stamps
    assert _without_dates(out) == _without_dates(plain)
    assert "touch_stamp" not in out["params"]


def test_the_stamp_names_the_bar_inside_a_zoomed_window():
    """`lookback_bars` slices the frame first: the stamp must follow the slice."""
    df = _wave()
    out = PZ.compute(df, lookback_bars=40, touch_stamp=str)
    tail = {str(ts) for ts in df.index[-40:]}
    assert _bands(out)
    assert all(set(z["touch_dates"]) <= tail for z in _bands(out))


def test_a_raising_stamp_loses_the_dates_not_the_bands():
    def boom(_ts):
        raise ValueError("no clock")
    df = _wave()
    out = PZ.compute(df, touch_stamp=boom)
    assert _bands(out)
    assert all(z["touch_dates"] is None for z in _bands(out))
    assert _without_dates(out) == _without_dates(PZ.compute(df))


def test_a_range_index_is_never_stamped():
    """An integer handed to an ET stamp would serve "1969-12-31 19:00"."""
    calls = []

    def stamp(ts):
        calls.append(ts)
        return "1969-12-31 19:00"
    out = PZ.compute(_wave(index=pd.RangeIndex(90)), touch_stamp=stamp)
    assert _bands(out)
    assert all(z["touch_dates"] is None for z in _bands(out))
    assert calls == []


def test_a_string_dated_index_keeps_its_ten_characters():
    index = [f"{d:%Y-%m-%d}T00:00:00"
             for d in pd.date_range("2026-01-05", periods=90)]
    out = PZ.compute(_wave(index=index), touch_stamp=lambda ts: "S" + str(ts))
    days = {s[:10] for s in index}
    assert _bands(out)
    assert all(z["touch_dates"] and set(z["touch_dates"]) <= days
               for z in _bands(out))
