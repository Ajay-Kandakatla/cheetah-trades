"""The daily relative-volume read (rvol_obs.engine), 2026-12-30 — spec_rvol A1. Synthetic frames only.

Its number IS chart_maps.bnf_dip.prep's `volx`; what differs from the BNF tab is pinned here with its reason.
"""
from __future__ import annotations

import ast
import math
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from chart_maps import bnf_dip as BD
from chart_maps import bnf_dip_tab as BT
from chart_maps import earnings as E
from mcp_rs import bars_ro as BR
from rvol_obs import constants as C
from rvol_obs import engine as EN

BACKEND = Path(__file__).resolve().parents[1]
AS_OF = date(2026, 12, 29)
PRIOR = date(2026, 12, 28)
HALF = frozenset({"2026-11-27", "2026-12-24"})
NEAR = E.MIN_CLOSE_LOC
DAYS = BT.session_days(AS_OF - timedelta(days=1), EN.vol_n())
V0 = 1_000_000.0


def frame(vols, *, dates=None, end=AS_OF, close=10.0, last=None):
    n = len(vols)
    dates = dates or BT.session_days(end, n)
    df = pd.DataFrame({"open": [close] * n, "high": [close * 1.01] * n, "low": [close * 0.99] * n, "close": [close] * n,
                       "volume": vols}, index=pd.DatetimeIndex([pd.Timestamp(d) for d in dates]))
    for k, v in (last or {}).items():
        df.iloc[-1, df.columns.get_loc(k)] = v
    return df


def read(df, **over):
    kw = dict(as_of=AS_OF, prior_days=DAYS, near_high=NEAR, bar="settled", close_loc=0.5, half_days=HALF)
    kw.update(over)
    return EN.daily_read(df, **kw)


def rand_frame(seed, n=90):
    rng = np.random.default_rng(seed)
    c = 40 * np.exp(np.cumsum(rng.normal(0, 0.03, n)))
    o = c * np.exp(rng.normal(0, 0.01, n))
    hi, lo = np.maximum(o, c) * 1.01, np.minimum(o, c) * 0.99
    return pd.DataFrame({"open": o, "high": hi, "low": lo, "close": c, "volume": rng.lognormal(13, 0.6, n)},
                        index=pd.DatetimeIndex([pd.Timestamp(d) for d in BT.session_days(AS_OF, n)]))


# ── equality with the BNF tab ────────────────────────────────────────────────────────────────────────────────────
def test_equals_the_bnf_engine_bit_for_bit_on_random_frames():
    marks = 0
    for seed in range(60):
        f = rand_frame(seed)
        r, p = read(f), BD.prep(f)["volx"]
        assert r["state"] == "ok" and r["rvol"] == BD.read_last(f)["vol_x"]
        assert r["raw_rvol"] == float(p.iloc[-1]) and r["raw_prior"] == float(p.iloc[-2])
        assert r["above"] is bool(p.iloc[-1] >= BD.VOL_MULT)
        marks += int(r["above"])
    assert marks > 0, "the seeded frames must reach the multiple"


def test_the_read_follows_the_bnf_constants(monkeypatch):
    f = frame([V0] * 30 + [1.5 * V0])
    assert read(f)["above"] is False
    monkeypatch.setattr(BD, "VOL_MULT", 1.5)
    assert EN.spike_mult() == 1.5 and read(f)["above"] is True and read(f)["crossed"] is True
    monkeypatch.setattr(BD, "VOL_N", 5)
    assert (EN.vol_n(), EN.need_bars(), EN.window_bars()) == (5, 6, 7)
    short = read(frame([V0] * 5), prior_days=DAYS[-5:])
    assert short["reason"] == "short" and short["bars_need"] == 6
    g = frame([9 * V0] * 20 + [V0] * 5 + [3 * V0])
    assert read(g, prior_days=DAYS[-5:])["rvol"] == 3.0 == BD.read_last(g)["vol_x"]


def test_the_allowed_differences_are_pinned_with_their_reason():
    """Part of a session is not a session; a missing volume is not a zero; an unknown save time is not "fine"."""
    f = frame([V0] * 30 + [0.4 * V0])
    assert BD.read_last(f)["vol_x"] == 0.4
    part = read(f, bar="partial")
    assert part["reason"] == "partial_bar" and part["rvol"] is None and part["settled"] is False
    assert read(f, bar="undated")["reason"] == "undated"
    zero = frame([V0] * 30 + [0.0])
    assert BD.read_last(zero)["vol_x"] == 0.0
    assert read(zero)["reason"] == "no_volume" and read(zero)["rvol"] is None


# ── how finished the bar is ──────────────────────────────────────────────────────────────────────────────────────
def _et(d, hh, mm, ss=0):
    return datetime(d.year, d.month, d.day, hh, mm, ss, tzinfo=BR.ET)


def _close(d):
    return datetime.fromtimestamp(BR.close_epoch(d), tz=BR.ET)


def test_bar_state():
    c = _close(AS_OF)
    assert (c.hour, c.minute) == (16, 0)
    for at, want in ((_et(AS_OF, 10, 26), "partial"), (_et(AS_OF, 15, 59, 59), "partial"), (c, "unsettled"),
                     (_et(AS_OF, 16, 30), "unsettled"), (_et(AS_OF, 23, 59, 59), "unsettled"),
                     (_et(date(2026, 12, 30), 9, 0), "settled"), (None, "undated")):
        assert EN.bar_state(at, c, AS_OF) == want, at
        assert want in EN.BAR_STATES
    half = date(2026, 12, 24)
    assert EN.bar_state(_et(half, 13, 5), _close(half), half) == "unsettled"
    assert EN.bar_state(_et(half, 12, 59), _close(half), half) == "partial"


# ── the cross, the delta ─────────────────────────────────────────────────────────────────────────────────────────
def test_cross_boundaries():
    m = EN.spike_mult()
    assert EN.crossed(1.99, 2.0, m) is True
    assert EN.crossed(2.0, 5.0, m) is False and EN.crossed(1.0, 1.996, m) is False
    assert EN.crossed(None, 5.0, m) is None and EN.crossed(1.0, None, m) is None


def test_exactly_two_on_a_frame_crosses_and_one_hair_under_does_not():
    at = read(frame([V0] * 30 + [2 * V0]))
    assert at["raw_rvol"] == 2.0 and at["above"] is True and at["crossed"] is True
    under = read(frame([V0] * 30 + [1.996 * V0]))
    assert under["rvol"] == 2.0 and under["above"] is False and under["crossed"] is False    # prints 2.00, is not 2
    twice = read(frame([V0] * 29 + [2 * V0, 4 * V0]))
    assert twice["raw_prior"] == 2.0 and twice["above"] is True and twice["crossed"] is False


def test_delta_is_the_difference_of_the_two_printed_numbers():
    # prior 1.99 exactly; the window then holds 19 x V0 + 1.99 x V0
    f = frame([V0] * 30 + [1.99 * V0, 2.0 * V0 * (19 + 1.99) / 20])
    r = read(f)
    assert (r["prior_rvol"], r["rvol"]) == (1.99, 2.0) and r["delta"] == 0.01
    for seed in range(20):
        r = read(rand_frame(seed))
        assert r["delta"] == round(r["rvol"] - r["prior_rvol"], 2) and len(repr(abs(r["delta"])).split(".")[1]) <= 2


# ── NEGATIVE: unavailable, never zero ────────────────────────────────────────────────────────────────────────────
NUMBERS = ("rvol", "raw_rvol", "prior_rvol", "raw_prior", "delta", "above", "crossed", "accelerated", "volume",
           "dollar_turnover", "float_turnover_pct", "chg_pct", "close_loc_pct", "close_vs_open", "context")


def _blank(r, reason):
    assert r["state"] == "unavailable" and r["reason"] == reason and reason in EN.REASONS
    assert all(r[k] is None for k in NUMBERS), {k: r[k] for k in NUMBERS if r[k] is not None}
    assert r["bars_need"] == 21 and r["window"]["missing"] is None                        # not counted is not zero


@pytest.mark.parametrize("bad", [0.0, -5.0, float("nan"), None, float("inf")])
def test_NEGATIVE_last_volume(bad):
    f = frame([V0] * 30)
    f["volume"] = f["volume"].astype(object)
    f.iloc[-1, f.columns.get_loc("volume")] = bad
    _blank(read(f, float_shares=1e7), "no_volume")


def test_NEGATIVE_a_missing_volume_column_or_text_volume():
    _blank(read(frame([V0] * 30).drop(columns=["volume"])), "no_volume")
    f = frame([V0] * 30)
    f["volume"] = f["volume"].astype(object)
    f.iloc[-1, f.columns.get_loc("volume")] = "n/a"
    _blank(read(f), "no_volume")


def test_NEGATIVE_bad_average():
    f = frame([V0] * 30)
    f.iloc[-6, f.columns.get_loc("volume")] = np.nan
    _blank(read(f), "bad_average")
    z = frame([V0] * 9 + [0.0] * 20 + [V0])
    _blank(read(z), "bad_average")                                        # an all-zero average is unknown, not infinite


@pytest.mark.parametrize("n", [0, 1, 18, 20])
def test_NEGATIVE_short_history_says_how_many_bars(n):
    r = read(frame([V0] * n) if n else None)
    _blank(r, "short")
    assert r["bars"] == n
    assert read(frame([V0] * 30).iloc[:0])["bars"] == 0


def test_NEGATIVE_the_prior_session_never_blocks_the_current_number():
    r = read(frame([V0] * 20 + [3 * V0]))
    assert r["state"] == "ok" and r["rvol"] == 3.0 and r["bars"] == 21 and r["prior_reason"] == "prior_short"
    days = BT.session_days(AS_OF, 32)
    hole = read(frame([V0] * 30 + [2.4 * V0], dates=days[:-2] + days[-1:]))
    assert hole["state"] == "ok" and hole["rvol"] == 2.4 and hole["prior_reason"] == "prior_missing"
    assert hole["context"] is None and hole["context_reason"] == "no_prior_close" and hole["chg_pct"] is None
    assert hole["window"]["missing"] == 1
    f = frame([V0] * 32)
    f.iloc[-2, f.columns.get_loc("volume")] = 0.0
    r = read(f)
    assert r["state"] == "ok" and r["prior_reason"] == "prior_no_volume" and r["chg_pct"] == 0.0
    f = frame([V0] * 40)
    f.iloc[-22, f.columns.get_loc("volume")] = np.nan                     # in the prior session's window only
    r = read(f)
    assert r["state"] == "ok" and r["rvol"] == 1.0 and r["prior_reason"] == "prior_bad_average"
    for x in (r, hole):
        assert x["prior_reason"] in EN.PRIOR_REASONS
        assert x["above"] is not None
        assert all(x[k] is None for k in ("prior_rvol", "raw_prior", "delta", "crossed", "accelerated"))


def test_NEGATIVE_a_21_bar_frame_whose_prior_bar_is_another_day_has_no_prior_close():
    days = BT.session_days(AS_OF, 22)
    r = read(frame([V0] * 21, dates=days[:-2] + days[-1:]))
    assert r["state"] == "ok" and r["prior_reason"] == "prior_short" and r["chg_pct"] is None


def test_NEGATIVE_stale_and_jump():
    r = read(frame([V0] * 30, end=PRIOR))
    _blank(r, "stale_bars")
    assert r["last_bar"] == "2026-12-28"
    _blank(read(frame([V0] * 30), jump=True), "scale_jump")


def test_the_order_of_the_reasons():
    """Peel one fault at a time; what is left first is what is said."""
    short, stale, zero = frame([V0] * 18, end=PRIOR), frame([V0] * 30 + [0.0], end=PRIOR), frame([V0] * 30 + [0.0])
    zero.iloc[-6, zero.columns.get_loc("volume")] = np.nan
    seq = [read(short, bar="undated", jump=True), read(stale, bar="undated", jump=True),
           read(stale, bar="partial", jump=True), read(zero, bar="partial", jump=True), read(zero, jump=True),
           read(zero)]
    last = zero.copy()
    last.iloc[-1, last.columns.get_loc("volume")] = V0
    seq.append(read(last))
    assert [r["reason"] for r in seq] == list(EN.REASONS)


def test_no_nan_inf_or_invented_zero_ever():
    rng = np.random.default_rng(11)
    for k in range(200):
        f = rand_frame(k, n=int(rng.integers(1, 60)))
        if k % 3 == 0:
            f.iloc[rng.integers(len(f)), f.columns.get_loc("volume")] = [np.nan, 0.0, -1.0][k % 9 // 3]
        r = read(f, close_loc=None if k % 4 == 0 else 0.7)
        for key, v in r.items():
            if isinstance(v, float):
                assert math.isfinite(v), key
        if r["state"] != "ok":
            _blank(r, r["reason"])


# ── context ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_all_nine_cells_and_both_cuts_inclusive():
    hi, lo, mid = NEAR, 1 - NEAR, 0.5
    want = {(1.0, hi): "up_high", (1.0, lo): "up_low", (1.0, mid): "mixed", (-1.0, hi): "down_high",
            (-1.0, lo): "down_low", (-1.0, mid): "mixed", (0.0, hi): "mixed", (0.0, lo): "mixed", (0.0, mid): "mixed"}
    for (chg, loc), w in want.items():
        assert EN.context_of(chg, loc, near_high=NEAR) == w, (chg, loc)
        assert w in C.CONTEXTS
    assert EN.context_of(1.0, hi - 0.0001, near_high=NEAR) == "mixed" == EN.context_of(-1.0, lo + 0.0001, near_high=NEAR)
    assert EN.context_of(None, hi, near_high=NEAR) is None and EN.context_of(1.0, None, near_high=NEAR) is None


def test_NEGATIVE_zero_range_and_missing_open():
    r = read(frame([V0] * 30, last={"close": 11.0}), close_loc=None)
    assert r["state"] == "ok" and r["context"] is None and r["context_reason"] == "no_range" and r["chg_pct"] == 10.0
    r = read(frame([V0] * 30, last={"close": 11.0, "open": np.nan}), close_loc=0.9)
    assert r["close_vs_open"] is None and r["context"] == "up_high" and r["context_reason"] is None
    assert read(frame([V0] * 30, last={"close": 9.0}), close_loc=0.9)["close_vs_open"] == "down"
    assert read(frame([V0] * 30))["close_vs_open"] == "flat"


def test_a_bnf_signal_candle_on_a_down_day_closed_near_the_high_is_down_high():
    f = frame([V0] * 59 + [3 * V0], close=100.0, last={"open": 71.0, "high": 71.7, "low": 61.7, "close": 70.0})
    assert bool(BD.signal_mask(BD.prep(f)).iloc[-1]) is True
    last = f.iloc[-1]
    loc = E.close_location(float(last["high"]), float(last["low"]), float(last["close"]))
    assert loc == 0.83
    r = read(f, close_loc=loc)
    assert r["context"] == "down_high" and r["close_loc_pct"] == 83.0 and r["chg_pct"] == -30.0


# ── turnover, half days, acceleration ────────────────────────────────────────────────────────────────────────────
def test_turnover():
    r = read(frame([V0] * 30), float_shares=5e7)
    assert r["dollar_turnover"] == 10.0 * V0 and r["float_turnover_pct"] == 2.0 and r["volume"] == V0
    for bad in (None, 0, -1, float("nan"), float("inf")):
        assert read(frame([V0] * 30), float_shares=bad)["float_turnover_pct"] is None


def test_half_days_are_flagged_and_the_number_is_not_changed():
    r = read(frame([V0] * 30))
    assert r["window"] == {"missing": 0, "half_days": 1} and r["half_day"] == {"now": False, "prior": False}
    assert r["rvol"] == read(frame([V0] * 30), half_days=frozenset())["rvol"]
    pd_ = BT.session_days(PRIOR - timedelta(days=1), EN.vol_n())
    r = read(frame([V0] * 30, end=PRIOR), as_of=PRIOR, prior_days=pd_)
    assert r["prior_as_of"] == "2026-12-24" and r["half_day"] == {"now": False, "prior": True}


def test_acceleration_is_off_until_a_level_is_set(monkeypatch):
    f = frame([V0] * 30 + [1.8 * V0])
    assert C.ACCEL_DELTA_MIN is None and read(f)["accelerated"] is None
    monkeypatch.setattr(C, "ACCEL_DELTA_MIN", 0.5)
    assert read(f)["accelerated"] is True and read(frame([V0] * 30))["accelerated"] is False
    assert read(frame([V0] * 20 + [3 * V0]))["accelerated"] is None                      # no prior -> unknown
    assert EN.accelerated(1.0, 1.5, 0.5) is True and EN.accelerated(1.0, 1.49, 0.5) is False
    assert EN.accelerated(1.0, 9.0, None) is None and EN.accelerated(None, 9.0, 0.5) is None


def test_full_days_skips_and_counts_half_days():
    newest = BT.session_days(AS_OF, 30)[::-1]
    days, skipped = EN.full_days(newest, HALF, 20)
    assert len(days) == 20 and days == sorted(days) and days[-1] == AS_OF and skipped == 1
    assert date(2026, 12, 24) not in days and days[0] == date(2026, 11, 30)
    deep, skipped = EN.full_days(newest, HALF, 22)
    assert skipped == 2 and date(2026, 11, 27) not in deep and len(deep) == 22
    assert EN.full_days(newest[:2], HALF, 20)[0] == newest[:2][::-1]                      # fewer than asked: said, not padded


# ── constants, imports ───────────────────────────────────────────────────────────────────────────────────────────
def test_constants_as_shipped(monkeypatch):
    assert (C.MODE, C.ACCEL_DELTA_MIN, C.COOLDOWN_SESSIONS) == ("off", None, None) and C.mode() == "off"
    monkeypatch.setattr(C, "MODE", "shadow")
    assert C.mode() == "shadow"
    monkeypatch.setattr(C, "MODE", "live")
    assert C.mode() == "off"
    tags = [C.tag("bnf_dip", s) for s in BT.DISPLAY_SECTIONS] + [C.tag("oversold", "all"), C.tag("growth", "all")]
    assert tags == ["bnf:signal", "bnf:watch", "bnf:recovered", "oversold", "growth"]
    assert [C.board_of(t) for t in tags] == ["bnf_dip"] * 3 + ["oversold", "growth"]
    assert set(C.board_of(t) for t in tags) == set(C.BOARDS)


def test_the_engine_imports_only_its_list_and_types_neither_number():
    tree = ast.parse((BACKEND / "rvol_obs" / "engine.py").read_text(encoding="utf-8"))
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            mods |= {f"{node.module}.{a.name}" for a in node.names}
    assert {m for m in mods if m.split(".")[0] not in ("__future__", "datetime", "typing")} == {
        "pandas", "chart_maps.bnf_dip", "rvol_obs.constants"}
    nums = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, (int, float))
            and not isinstance(n.value, bool)}
    assert 20 not in nums and 21 not in nums and 22 not in nums and 2.0 not in {x for x in nums if isinstance(x, float)}
