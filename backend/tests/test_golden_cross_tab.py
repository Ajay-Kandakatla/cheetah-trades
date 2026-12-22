"""📈 Golden Cross tab — the engine `chart_maps/golden_cross_tab.py` and its probe
`scripts/golden_cross_probe.py` (spec 2026-12-20 rev 2 §3.1 / §3.7 / §4 be-engine).

Ajay 2026-12-20: "Where 50day MA crosses over 200 MA? … Even if the cross happened
with in a week show me that.." · "In an uptrend" · "Show all, I pick" · "May be
worth showing MAC D to be over the zero line?" · 2026-12-21 "In the golder cross just
give am filter that says reclaiming 200 MA" (spec gc_reclaim rev 2 §4.1, READING L).

Positive AND negative cases. Hermetic: synthetic frames, `frames_fn` /
`universe_fn` injected, `_spawn` patched (no thread), the conftest refuses Mongo.
"""
from __future__ import annotations

import ast
import importlib.util
import inspect
import json
import math
import re
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from chart_maps import fallen_tab as FAL
from chart_maps import golden_cross_tab as GC
from sepa import prices
from supply_demand import demand_reentry as DR
from supply_demand import key_levels as KL
from supply_demand import quick_bounce as QB

ET = ZoneInfo("America/New_York")
BACKEND = Path(__file__).resolve().parents[1]
GC_PATH = BACKEND / "chart_maps" / "golden_cross_tab.py"
PROBE_PATH = BACKEND / "scripts" / "golden_cross_probe.py"

LAST = "2026-12-18"                                   # Friday
NOW = datetime(2026, 12, 18, 21, 0, tzinfo=ET)        # after the 20:00 roll
SESSION = date(2026, 12, 21)                          # -> the next market day
SESSION_RTH = date(2026, 12, 18)


def _load_probe():
    spec = importlib.util.spec_from_file_location("golden_cross_probe_under_test", PROBE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


PROBE = _load_probe()


# --------------------------------------------------------------------------
# builders
# --------------------------------------------------------------------------
def _market_days(end: str, n: int) -> list:
    from market_hours.reminder import ALL_HOLIDAYS
    out, d = [], pd.Timestamp(end)
    while len(out) < n:
        if d.weekday() < 5 and d.strftime("%Y-%m-%d") not in ALL_HOLIDAYS:
            out.append(d)
        d -= pd.Timedelta(days=1)
    return sorted(out)


def _frame(closes, *, end=LAST, vol=1_000_000.0) -> pd.DataFrame:
    c = np.asarray(closes, dtype=float)
    idx = pd.DatetimeIndex(_market_days(end, len(c)))
    return pd.DataFrame({"open": c, "high": c * 1.01, "low": c * 0.99, "close": c,
                         "volume": vol}, index=idx)


def _next_session(day) -> date:
    d = pd.Timestamp(day).date()
    return KL.levels_session(datetime(d.year, d.month, d.day, 21, 0, tzinfo=ET))


def _ups(df) -> list:
    """Independent of the module: the up-cross bars of the rounded pair."""
    c = df["close"].astype(float)
    f = c.rolling(GC.SMA_FAST).mean().to_numpy()
    s = c.rolling(GC.SMA_SLOW).mean().to_numpy()
    out = []
    for i in range(GC.SMA_SLOW, len(c)):
        a, b, pa, pb = round(f[i], 4), round(s[i], 4), round(f[i - 1], 4), round(s[i - 1], 4)
        if a > b and pa <= pb:
            out.append(i)
    return out


def _base_closes(*, top=150.0, low=80.0, high=160.0, down=250, up=150) -> np.ndarray:
    return np.r_[np.linspace(top, low, down), np.linspace(low, high, up)]


BASE = _frame(_base_closes())
CX = _ups(BASE)[-1]                                   # the base frame's one up-cross


def _cut(k: int, df=BASE, cx=CX, *, end=LAST) -> pd.DataFrame:
    """The base frame ending `k` bars after its cross, re-dated to end on `end`."""
    sub = df.iloc[:cx + 1 + k].copy()
    sub.index = pd.DatetimeIndex(_market_days(end, len(sub)))
    return sub


def _read(df, sym="AAA", session=SESSION):
    return GC.read(sym, df, session=session)


def _build(frames, *, session=SESSION):
    return GC.build("full", session, universe_fn=lambda u: list(frames),
                    frames_fn=lambda syms: {s: frames[s] for s in syms if s in frames})


def _row(sym, *, ago=0, angle=10.0, state="above", above50=True, d="rising", adv=5e6):
    return {"symbol": sym, "status": "fired", "sessions_ago": ago, "angle_deg": angle,
            "cross_date": "2026-12-16", "date": LAST, "macd": {"line": 1.0, "state": state},
            "close_above_sma50": above50, "sma200_dir": d, "adv50": adv}


@pytest.fixture(autouse=True)
def _clean_memo():
    with GC._lock:
        GC._memo.clear()
        GC._warming.clear()
        GC._failures.clear()
    yield
    with GC._lock:
        GC._memo.clear()
        GC._warming.clear()
        GC._failures.clear()


def test_00_the_base_frame_has_exactly_one_up_cross():
    assert _ups(BASE) == [CX] and 300 <= CX < len(BASE) - 10


# --------------------------------------------------------------------------
# constants
# --------------------------------------------------------------------------
def test_01_constants_pinned():
    assert (GC.SMA_FAST, GC.SMA_SLOW, GC.CROSS_WINDOW_SESSIONS) == (50, 200, 5)
    assert GC.SLOPE_SESSIONS == GC.CROSS_WINDOW_SESSIONS
    assert (GC.MACD_FAST, GC.MACD_SLOW, GC.MACD_SIGNAL) == (12, 26, 9)
    assert GC.ANGLE_UNIT_PCT == 1.0 and GC.MIN_BARS == 201 and GC.PX_DP == 4
    assert GC.READ_SPAN == GC.SMA_SLOW + GC.CROSS_WINDOW_SESSIONS + GC.SLOPE_SESSIONS
    assert GC.MACD_DEFAULT_ON is True
    assert (GC.ANGLE_MIN_DEG, GC.ANGLE_MAX_DEG, GC.ANGLE_DEFAULT_DEG) == (0, 90, 0)
    assert GC.MEASURED_ADV_MIN_USD is DR.LIQ_THIN_USD
    assert GC.MEASURED_ADV_MAX_USD is DR.LIQ_DEEP_USD
    assert GC.MEMO_TTL_SEC == FAL.MEMO_TTL_SEC and GC.FAIL_RETRY_SEC == FAL.FAIL_RETRY_SEC
    assert GC.TAB_KEY == "golden_cross" and GC.TAB_LABEL == "\U0001F4C8 Golden Cross"
    assert GC.BLOCK_KEY == "golden_cross_board" and GC.TILE_KEY == "golden_cross"
    assert GC.MARKER_KIND == "ma_cross"
    assert GC.COUNT_KEYS == ("scanned",) + GC.STATUSES
    assert GC.MEASURED_ON == "2026-12-18" and GC.MEASURED_HORIZONS == (1, 5, 20)


def test_02_extra_ma_has_the_board_spec_shape_and_default_sort_matches_the_board():
    from chart_maps import board as B
    assert GC.DEFAULT_SORT == B.DEFAULT_SORT
    (spec,) = GC.EXTRA_MA
    assert spec == ("sma50", "50 SMA", 50, "sma")
    assert len(spec) == len(B.MA_SPECS[0]) and [type(x) for x in spec] == [type(x) for x in B.MA_SPECS[0]]
    assert spec[0] not in {m[0] for m in B.MA_SPECS}


@pytest.mark.parametrize("const, value, fns", [
    ("SMA_FAST", 49, ("cross_line", "angle_line")),
    ("CROSS_WINDOW_SESSIONS", 6, ("cross_line", "empty_note", "reclaim_line")),
    ("SMA_SLOW", 199, ("reclaim_line",)),
    ("MACD_FAST", 11, ("macd_line",)),
    ("MEASURED_ADV_MAX_USD", 60_000_000.0, ("honesty_line",)),
])
def test_03_every_sentence_is_built_from_its_constant_at_call_time(monkeypatch, const, value, fns):
    counts = {"fired": 0, "listed": 0, "macd_above": 2, "macd_not_above": 1}

    def _call(name):
        fn = getattr(GC, name)
        if name == "empty_note":
            return fn(counts, as_of=LAST, min_tier_label="Tradeable")
        if name in ("macd_line", "honesty_line"):
            return fn(counts)
        return fn()

    before = {n: _call(n) for n in fns}
    monkeypatch.setattr(GC, const, value)
    for n in fns:
        assert _call(n) != before[n], n


def test_04_NEG_no_module_level_sentence_constant():
    for name in ("HEADER", "EMPTY_NOTE", "CROSS_LINE", "ANGLE_LINE", "MACD_LINE", "NOT_LISTED",
                 "HONESTY_LINE", "WARMING_NOTE", "ORDER_LABEL", "ERROR_NOTE"):
        assert not hasattr(GC, name), name
    tree = ast.parse(GC_PATH.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, (ast.Constant, ast.JoinedStr)):
            val = node.value
            text = val.value if isinstance(val, ast.Constant) else ast.unparse(val)
            if isinstance(text, str):
                assert len(text) < 40, ast.unparse(node)


# --------------------------------------------------------------------------
# the cross
# --------------------------------------------------------------------------
@pytest.mark.parametrize("k", [0, 1, 2, 3, 4])
def test_10_a_cross_in_the_last_five_closed_sessions_fires(k):
    r = _read(_cut(k))
    assert r["status"] == "fired" and r["sessions_ago"] == k
    assert r["cross_date"] == _market_days(LAST, CX + 1 + k)[CX].date().isoformat()
    assert r["date"] == LAST


@pytest.mark.parametrize("k", [5, 6])
def test_11_NEG_a_cross_five_or_six_sessions_ago_is_not_listed(k):
    assert _read(_cut(k))["status"] == "no_cross"


@pytest.mark.parametrize("closes", [np.linspace(50, 150, 320), np.linspace(150, 50, 320)],
                         ids=["always_above", "always_below"])
def test_12_NEG_never_crossed(closes):
    assert _read(_frame(closes))["status"] == "no_cross"


def test_13_NEG_crossed_then_closed_back_under_is_crossed_back_and_not_listed():
    df = _cut(1)
    df.iloc[-1, df.columns.get_loc("close")] = float(df["close"].iloc[-1]) * 0.45
    assert _ups(df) == [CX]
    r = _read(df)
    assert r["status"] == "crossed_back"
    e = _build({"BACK": df, "OK": _cut(1)})
    assert set(e["rows"]) == {"OK"} and e["counts"]["crossed_back"] == 1


def test_14_up_back_up_inside_the_window_fires_on_the_latest_cross():
    n = 210
    slow = [None] * 199 + [100.0] * (n - 199)
    fast = [None] * 49 + [99.0] * (n - 49)
    fast[206], fast[207], fast[208], fast[209] = 101.0, 99.0, 101.0, 102.0
    assert GC.find_cross(fast, slow) == ("fired", 208)
    fast[209] = 99.5
    assert GC.find_cross(fast, slow) == ("crossed_back", 208)


def test_15_NEG_the_live_bar_never_makes_a_cross():
    df = _cut(0, end=LAST)                            # the cross bar is dated 2026-12-18
    r_rth = _read(df, session=SESSION_RTH)            # 12-18 is the session: its bar is dropped
    assert r_rth["status"] == "no_cross"
    r_next = _read(df, session=SESSION)
    assert r_next["status"] == "fired" and r_next["sessions_ago"] == 0


def test_16_NEG_stale_and_short_history():
    stale = _cut(2, end="2026-12-16")
    assert _read(stale)["status"] == "stale"
    assert _read(_frame([100.0] * 200))["status"] == "short_history"
    assert _read(_frame([]))["status"] == "no_bars"
    assert _read(None)["status"] == "no_bars"


def test_17_201_bars_crossing_on_the_last_bar_fires_equal_then_above():
    r = _read(_frame([100.0] * 200 + [110.0]))
    assert r["status"] == "fired" and r["sessions_ago"] == 0 and r["n_bars"] == 201
    assert r["below_sessions"] == 1 and r["below_capped"] is True
    assert r["slope200_pct"] is None and r["angle200_deg"] is None and r["sma200_dir"] == "unknown"
    r2 = _read(_frame([10.0] * 300 + [11.0]))
    assert r2["status"] == "fired" and r2["below_sessions"] >= 1


@pytest.mark.parametrize("px", [10.0, 10.1])
def test_18_NEG_flat_averages_never_cross(px):
    assert _read(_frame([px] * 320))["status"] == "no_cross"


@pytest.mark.parametrize("bad", [float("nan"), 0.0, -1.0])
def test_19_NEG_a_bad_close_inside_the_read_span_is_bad_bars(bad):
    df = _cut(2)
    df.iloc[-GC.READ_SPAN, df.columns.get_loc("close")] = bad
    assert _read(df)["status"] == "bad_bars"
    ok = _cut(2)
    ok.iloc[-GC.READ_SPAN - 1, ok.columns.get_loc("close")] = 50.0     # outside the span: still read
    assert _read(ok)["status"] == "fired"


def test_20_NEG_a_scale_glitch_that_creates_a_cross_is_held_out():
    df = _frame([100.0] * 300 + [1000.0])
    assert _ups(df) == [300]
    r = _read(df)
    assert r["status"] == "data_suspect" and r["suspect"]["ratio"] == 10.0
    e = _build({"GLCH": df, "OK": _cut(0)})
    assert "GLCH" not in e["rows"] and e["counts"]["data_suspect"] == 1
    assert [s["symbol"] for s in e["suspects"]] == ["GLCH"]


# --------------------------------------------------------------------------
# sessions at or below before the cross
# --------------------------------------------------------------------------
def _lists(n, run, *, eq_at=()):
    slow = [None] * 199 + [100.0] * (n - 199)
    fast = [None] * 49 + [101.0] * (n - 49)
    for j in range(n - 1 - run, n - 1):
        fast[j] = 99.0
    for j in eq_at:
        fast[j] = 100.0
    fast[n - 1] = 101.0
    return fast, slow


def test_21_below_sessions_counts_the_run_right_before_the_cross():
    fast, slow = _lists(300, 37)
    assert GC.find_cross(fast, slow) == ("fired", 299)
    assert GC.below_run(fast, slow, 299) == (37, False)


def test_22_NEG_a_recross_after_one_session_below_is_one_never_zero():
    fast, slow = _lists(300, 1)
    assert GC.find_cross(fast, slow) == ("fired", 299)
    assert GC.below_run(fast, slow, 299) == (1, False)


def test_23_equal_sessions_count_as_at_or_below():
    fast, slow = _lists(300, 5, eq_at=(296, 297))
    assert GC.below_run(fast, slow, 299) == (5, False)


def test_24_a_run_to_the_first_200_day_value_is_capped():
    n = 230
    slow = [None] * 199 + [100.0] * (n - 199)
    fast = [None] * 49 + [99.0] * (n - 49)
    fast[n - 1] = 101.0
    assert GC.below_run(fast, slow, n - 1) == (n - 1 - 199, True)
    assert GC.below_text(n - 1 - 199, True).endswith("+ sessions at or below")
    assert GC.below_text(1, True) == "1+ sessions at or below"
    assert GC.below_text(1, False) == "1 session at or below"
    assert GC.below_text(37, False) == "37 sessions at or below"
    slow[210] = None                                  # a hole in the readable history also ends the walk
    assert GC.below_run(fast, slow, n - 1) == (n - 1 - 211, True)


def test_25_below_sessions_on_a_real_frame():
    capped = _read(_cut(0))                           # the base frame falls from its first bar
    assert capped["below_capped"] is True
    assert GC.tile_stats(capped)[0]["v"].endswith(f"after {capped['below_sessions']}+ sessions at or below")
    df = _frame(np.r_[np.linspace(60, 150, 250), np.linspace(150, 80, 150), np.linspace(80, 170, 150)])
    cx = _ups(df)[-1]
    r = _read(_cut(0, df, cx))
    assert r["status"] == "fired" and r["below_capped"] is False and r["below_sessions"] >= 20
    st = {s["k"]: s["v"] for s in GC.tile_stats(r)}
    assert st["Cross"].endswith(f"after {r['below_sessions']} sessions at or below")


# --------------------------------------------------------------------------
# slope / angle / 200-day direction
# --------------------------------------------------------------------------
def test_30_slope_and_angle():
    grow = [100.0 * 1.01 ** j for j in range(20)]
    assert GC.slope_pct(grow, 10) == pytest.approx(1.0)
    assert round(GC.angle_deg(GC.slope_pct(grow, 10)), 2) == 45.0
    assert GC.slope_pct([5.0] * 20, 10) == 0.0 and GC.angle_deg(0.0) == 0.0
    fall = [100.0 * 0.99 ** j for j in range(20)]
    assert GC.slope_pct(fall, 10) < 0 and GC.angle_deg(GC.slope_pct(fall, 10)) < 0
    assert GC.angle_deg(None) is None


def test_31_NEG_slope_is_none_on_a_hole_or_a_short_window():
    vals = [None] * 5 + [10.0] * 10
    assert GC.slope_pct(vals, 9) is None and GC.slope_pct(vals, 10) == 0.0
    assert GC.slope_pct([10.0] * 4, 3) is None                       # i - k < 0
    assert GC.slope_pct([10.0, 0.0, 10.0, 10.0, 10.0, 10.0, 10.0], 6) is None


def test_32_sma200_slope_none_under_the_first_readable_bar():
    df = _frame(np.r_[np.full(200, 100.0), np.linspace(100, 104, 10)])
    _, slow = GC.sma_pair(df["close"])
    first = GC.SMA_SLOW - 1 + GC.SLOPE_SESSIONS
    assert GC.slope_pct(slow, first - 1) is None
    assert GC.slope_pct(slow, first) is not None


def test_33_sma200_dir_is_the_sign_of_the_served_slope():
    assert GC.sma200_dir(0.0412) == "rising"
    assert GC.sma200_dir(-0.01) == "falling"
    assert GC.sma200_dir(GC._r(0.00004, 4)) == "flat"                 # NEG — not "rising"
    assert GC.sma200_dir(GC._r(-0.00004, 4)) == "flat"
    assert GC.sma200_dir(None) == "unknown" and GC.sma200_dir(float("nan")) == "unknown"


def _random_fired_rows(n_frames=200, seed=11):
    rng = np.random.default_rng(seed)
    rows = []
    for _ in range(n_frames):
        top = float(rng.uniform(90, 200))
        low = float(rng.uniform(40, 85))
        base = _base_closes(top=top, low=low, high=float(rng.uniform(120, 220)),
                            down=int(rng.integers(230, 280)), up=150)
        closes = base * np.exp(np.cumsum(rng.normal(0, 0.002, len(base))))
        df = _frame(closes, vol=float(rng.uniform(1e4, 5e6)))
        ups = _ups(df)
        if not ups:
            continue
        rows.append((df, ups[-1], int(rng.integers(0, 5))))
    return rows


RANDOM = _random_fired_rows()


def test_34_property_badge_dir_and_served_slope_always_agree():
    seen = 0
    dirs = set()
    for df, cx, k in RANDOM:
        r = _read(_cut(k, df, cx))
        if r["status"] != "fired":
            continue
        seen += 1
        s = r["slope200_pct"]
        d = r["sma200_dir"]
        dirs.add(d)
        if s is None:
            assert d == "unknown"
        else:
            assert d == ("rising" if s > 0 else "falling" if s < 0 else "flat")
        badge = GC.tile_badges(r)[2]["text"]
        assert badge == (f"200-day {d}" if d != "unknown" else "200-day — not enough history")
    assert seen >= 100 and {"rising", "falling"} <= dirs


# --------------------------------------------------------------------------
# extension
# --------------------------------------------------------------------------
def test_40_extension_hand_computed():
    df = _cut(3)
    r = _read(df)
    c = df["close"].astype(float)
    s50, s200, last = c.tail(50).mean(), c.tail(200).mean(), float(c.iloc[-1])
    assert r["ext50_pct"] == round((last / s50 - 1) * 100, 2)
    assert r["ext200_pct"] == round((last / s200 - 1) * 100, 2)
    assert r["gap_pct"] == round((s50 / s200 - 1) * 100, 3)
    assert r["close_above_sma50"] is True
    st = {s["k"]: s["v"] for s in GC.tile_stats(r)}
    assert st["Close vs 200 SMA"] == f"{r['ext200_pct']:+.1f}%"


def test_41_NEG_close_equal_to_the_50_day_at_px_dp_is_not_above():
    x = 4910.0 / 49.0
    r = _read(_frame([100.0] * 300 + [110.0, x]))
    assert r["status"] == "fired" and r["sessions_ago"] == 1
    assert r["close"] == r["sma50"]
    assert r["close_above_sma50"] is False


# --------------------------------------------------------------------------
# MACD
# --------------------------------------------------------------------------
def _ema(xs, span):
    a = 2.0 / (span + 1.0)
    out = [xs[0]]
    for x in xs[1:]:
        out.append(a * x + (1 - a) * out[-1])
    return out


def test_50_macd_equals_a_hand_rolled_recursive_ema():
    rng = np.random.default_rng(3)
    xs = list(50.0 * np.exp(np.cumsum(rng.normal(0, 0.02, 120))))
    line = [a - b for a, b in zip(_ema(xs, 12), _ema(xs, 26))]
    sig = _ema(line, 9)
    m = GC.macd_read(pd.Series(xs))
    assert m["line"] == round(line[-1], 4)
    assert m["signal"] == round(sig[-1], 4)
    assert m["hist"] == round(line[-1] - sig[-1], 4)
    assert m["state"] == ("above" if m["line"] > 0 else "not_above")


def test_51_macd_states():
    assert GC.macd_read(np.linspace(10, 50, 60))["state"] == "above"
    assert GC.macd_read(np.linspace(50, 10, 60))["state"] == "not_above"
    flat = GC.macd_read([20.0] * 60)
    assert flat["line"] == 0.0 and flat["state"] == "not_above"


def test_52_NEG_macd_unknown_under_the_slow_span_and_signal_needs_its_span():
    short = GC.macd_read([20.0 + i for i in range(GC.MACD_SLOW - 1)])
    assert short == {"line": None, "signal": None, "hist": None, "state": "unknown"}
    at_slow = GC.macd_read([20.0 + i for i in range(GC.MACD_SLOW)])
    assert at_slow["state"] == "above" and at_slow["signal"] is None and at_slow["hist"] is None
    full = GC.macd_read([20.0 + i for i in range(GC.MACD_SLOW + GC.MACD_SIGNAL - 1)])
    assert full["signal"] is not None and full["hist"] is not None


def test_53_NEG_a_line_that_rounds_to_zero_is_not_above():
    xs = [100.0] * 80 + [100.0004]
    raw = _ema(xs, 12)[-1] - _ema(xs, 26)[-1]
    assert 0 < raw < 5e-5
    m = GC.macd_read(xs)
    assert m["line"] == 0.0 and m["state"] == "not_above"


# --------------------------------------------------------------------------
# cohort counts
# --------------------------------------------------------------------------
def test_60_cohort_families_sum_to_the_rows_and_the_agreement_count():
    rows = [_row("A", state="above", above50=True, d="rising"),
            _row("B", state="above", above50=False, d="falling"),
            _row("C", state="not_above", above50=False, d="flat"),
            _row("D", state="not_above", above50=True, d="unknown"),
            _row("E", state="unknown", above50=True, d=None)]
    c = GC.cohort_counts(rows)
    assert set(c) == set(GC.COHORT_KEYS)
    assert c["macd_above"] + c["macd_not_above"] + c["macd_unknown"] == len(rows)
    assert c["sma200_rising"] + c["sma200_falling"] + c["sma200_flat"] + c["sma200_unknown"] == len(rows)
    assert (c["macd_above"], c["macd_not_above"], c["macd_unknown"]) == (2, 2, 1)
    assert c["macd_same_as_close50"] == 2                            # A and C; E (unknown) never counted
    assert (c["sma200_rising"], c["sma200_falling"], c["sma200_flat"], c["sma200_unknown"]) == (1, 1, 1, 2)
    assert GC.cohort_counts([]) == {k: 0 for k in GC.COHORT_KEYS}


def test_61_outside_measured_boundaries():
    rows = [_row("IN", adv=DR.LIQ_THIN_USD), _row("EDGE", adv=DR.LIQ_DEEP_USD),
            _row("NONE", adv=None), _row("THIN", adv=DR.LIQ_THIN_USD - 1),
            _row("MID", adv=DR.LIQ_DEEP_USD - 1)]
    assert GC.cohort_counts(rows)["outside_measured"] == 3            # EDGE, NONE, THIN


def test_62_NEG_macd_line_prints_no_agreement_sentence_when_nothing_is_known():
    no = GC.macd_line({"macd_above": 0, "macd_not_above": 0, "macd_unknown": 4})
    assert "same answer" not in no
    yes = GC.macd_line({"macd_above": 26, "macd_not_above": 13, "macd_same_as_close50": 37})
    assert "Of the 39 listed names with a MACD read, 37 give the same answer" in yes


# --------------------------------------------------------------------------
# build
# --------------------------------------------------------------------------
def test_70_build_counts_sum_to_scanned_and_lists_only_fired():
    frames = {"F0": _cut(0), "F4": _cut(4), "OLD": _cut(5), "SHORT": _frame([100.0] * 150),
              "STALE": _cut(1, end="2026-12-15"), "JUNK": "not a frame"}
    e = GC.build("full", SESSION, universe_fn=lambda u: list(frames) + ["MISSING", "f0"],
                 frames_fn=lambda syms: {s: frames[s] for s in syms if s in frames})
    c = e["counts"]
    assert sum(c[s] for s in GC.STATUSES) == c["scanned"] == 7
    assert set(e["rows"]) == {"F0", "F4"} and c["fired"] == 2
    assert c["no_bars"] == 2 and c["no_cross"] == 1 and c["short_history"] == 1 and c["stale"] == 1
    assert e["as_of"] == LAST and e["session"] == SESSION.isoformat() and e["ukey"] == "full"
    assert isinstance(e["built_at"], str)


def test_71_NEG_build_raises_on_an_empty_frames_read_and_is_never_memoised():
    with pytest.raises(RuntimeError):
        GC.build("full", SESSION, universe_fn=lambda u: ["AAA"], frames_fn=lambda s: {})
    assert GC._memo == {}


def test_72_NEG_build_never_fetches_or_writes(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("a fetch / write path was called")
    for name in ("load_prices", "_fetch", "_mongo_put", "_parquet_put"):
        if hasattr(prices, name):
            monkeypatch.setattr(prices, name, boom)
    calls = []

    def bulk(syms):
        calls.append(list(syms))
        return {"AAA": _cut(0)}
    monkeypatch.setattr(prices, "bulk_cached_frames", bulk)
    e = GC.build("full", SESSION, universe_fn=lambda u: ["AAA", "BBB"])
    assert calls == [["AAA", "BBB"]] and set(e["rows"]) == {"AAA"}


# --------------------------------------------------------------------------
# order
# --------------------------------------------------------------------------
def test_80_order_newest_then_steepest_none_last_symbol_tiebreak():
    rows = {r["symbol"]: r for r in [_row("OLD", ago=3, angle=80.0), _row("NEWLO", ago=0, angle=5.0),
                                     _row("NEWHI", ago=0, angle=30.0), _row("NONE", ago=0, angle=None),
                                     _row("BBB", ago=1, angle=10.0), _row("AAA", ago=1, angle=10.0)]}
    out = [r["symbol"] for r in GC.rank({"rows": rows})]
    assert out == ["NEWHI", "NEWLO", "NONE", "AAA", "BBB", "OLD"]


def test_81_order_never_parses_the_served_iso_cross_date():
    rows = [_row("A", ago=1), _row("B", ago=0)]
    rows[0]["cross_date"] = "2026-12-17"
    rows[1]["cross_date"] = "not-a-date"
    assert [r["symbol"] for r in GC.rank({"rows": rows})] == ["B", "A"]
    assert "toordinal" not in inspect.getsource(GC.order_key)


def test_82_NEG_rank_hands_out_copies_never_the_memo_rows():
    entry = {"rows": {"A": _row("A")}}
    out = GC.rank(entry)
    out[0]["macd"]["state"] = "changed"
    assert entry["rows"]["A"]["macd"]["state"] == "above"
    assert GC.served_sorts() == [{"key": GC.DEFAULT_SORT, "label": GC.order_label()}]


# --------------------------------------------------------------------------
# memo
# --------------------------------------------------------------------------
def _patch_build(monkeypatch, frames):
    real = GC.build
    monkeypatch.setattr(GC, "build", lambda u, s, **kw: real(
        "full", s, universe_fn=lambda _u: list(frames), frames_fn=lambda syms: dict(frames)))


def test_90_memo_warming_then_ready_and_a_fresh_hit_does_not_rebuild(monkeypatch):
    spawned = []
    monkeypatch.setattr(GC, "_spawn", lambda target, name: spawned.append((target, name)))
    _patch_build(monkeypatch, {"AAA": _cut(0)})
    first = GC.cached_or_warm("full", now=NOW)
    assert first["state"] == "warming" and len(spawned) == 1
    assert spawned[0][1] == f"golden-cross-tab-{SESSION.isoformat()}-full"
    assert GC.cached_or_warm("full", now=NOW)["state"] == "warming" and len(spawned) == 1
    spawned[0][0]()
    ready = GC.cached_or_warm("full", now=NOW)
    assert ready["state"] == "ready" and set(ready["entry"]["rows"]) == {"AAA"}
    monkeypatch.setattr(GC, "build", lambda *a, **k: (_ for _ in ()).throw(AssertionError("rebuilt")))
    again = GC.cached_or_warm("full", now=NOW)
    assert again["entry"] is ready["entry"] and len(spawned) == 1


def test_91_NEG_a_failing_build_is_an_error_with_a_safe_reason_retried_after_the_backoff(monkeypatch):
    spawned = []
    monkeypatch.setattr(GC, "_spawn", lambda target, name: spawned.append(target))

    def boom(u, s, **kw):
        raise RuntimeError("cache down")
    monkeypatch.setattr(GC, "build", boom)
    assert GC.cached_or_warm("full", now=NOW)["state"] == "warming"
    spawned[0]()
    err = GC.cached_or_warm("full", now=NOW)
    assert err["state"] == "error" and err["reason"] == "cache down"
    assert len(spawned) == 1
    key = (SESSION.isoformat(), "full")
    GC._failures[key] = (GC.time.time() - GC.FAIL_RETRY_SEC - 1, "cache down")
    GC.cached_or_warm("full", now=NOW)
    assert len(spawned) == 2

    def leak(u, s, **kw):
        raise RuntimeError("bad api_key=XYZ")
    monkeypatch.setattr(GC, "build", leak)
    spawned[-1]()
    assert "XYZ" not in GC._failures[key][1]


def test_92_a_session_roll_evicts_the_old_session_and_late_builds_are_dropped():
    with GC._lock:
        assert GC._store(("2026-12-18", "full"), {"built_ts": 1.0})
        assert GC._store(("2026-12-21", "full"), {"built_ts": 2.0})
        assert set(GC._memo) == {("2026-12-21", "full")}
        assert not GC._store(("2026-12-18", "full"), {"built_ts": 3.0})
        assert set(GC._memo) == {("2026-12-21", "full")}


def test_93_sync_builds_inline(monkeypatch):
    monkeypatch.setattr(GC, "_spawn", lambda *a, **k: (_ for _ in ()).throw(AssertionError("spawned")))
    _patch_build(monkeypatch, {"AAA": _cut(1)})
    out = GC.cached_or_warm("full", now=NOW, sync=True)
    assert out["state"] == "ready" and out["entry"]["rows"]["AAA"]["sessions_ago"] == 1


# --------------------------------------------------------------------------
# header / empty note
# --------------------------------------------------------------------------
def _counts(**kw):
    base = {k: 0 for k in GC.COUNT_KEYS + GC.COHORT_KEYS}
    base.update(scanned=2740, listed=34, fired=39, shown=34)
    base.update(kw)
    return base


def test_100_header_clauses():
    h = GC.header_text(_counts(stale=10, sma200_falling=22), as_of=LAST, min_tier_label="Tradeable · ≥$10M/day")
    assert h.startswith(f"34 fresh 50-over-200 crosses · closes through {LAST}")
    assert "10 of 2,740 names lack that bar" in h and "22 crossed a falling 200-day" in h
    one = GC.header_text(_counts(listed=1), as_of=LAST, min_tier_label="x")
    assert one.startswith("1 fresh 50-over-200 cross ·")
    full = GC.header_text(_counts(dropped_thin=5, cut=3, shown=80, not_drawn=2), as_of=LAST,
                          min_tier_label="Tradeable · ≥$10M/day")
    assert "5 under the Tradeable · ≥$10M/day liquidity floor not drawn" in full
    assert "showing the first 80" in full and "2 without cached bars not drawn" in full


def test_101_NEG_header_has_no_zero_clauses():
    h = GC.header_text(_counts(), as_of=LAST, min_tier_label="x")
    for frag in ("lack that bar", "falling", "liquidity floor", "showing the first", "without cached bars"):
        assert frag not in h


def test_102_empty_note_states():
    none = GC.empty_note(_counts(fired=0, listed=0, shown=0), as_of=LAST, min_tier_label="Tradeable")
    assert none == "No 50-over-200 cross in the last 5 closed sessions."
    thin = GC.empty_note(_counts(fired=4, listed=0, shown=0), as_of=LAST, min_tier_label="Tradeable")
    assert "No 50-over-200 cross" not in thin                       # NEG
    assert thin.startswith("4 fresh 50-over-200 crosses in the last 5 closed sessions")
    assert "Tradeable liquidity floor" in thin
    undrawn = GC.empty_note(_counts(fired=4, listed=3, shown=0), as_of=LAST, min_tier_label="Tradeable")
    assert undrawn.startswith("3 fresh 50-over-200 crosses listed, none could be drawn")
    for c in (_counts(fired=0, listed=0, shown=0, stale=10), _counts(fired=4, listed=0, shown=0, stale=10),
              _counts(fired=4, listed=3, shown=0, stale=10)):
        assert GC.empty_note(c, as_of=LAST, min_tier_label="T").endswith(
            f" 10 of 2,740 names have no bar for {LAST}.")
    assert "have no bar" not in none


# --------------------------------------------------------------------------
# blocks, words, NaN
# --------------------------------------------------------------------------
def _entry():
    return GC.build("full", SESSION, universe_fn=lambda u: ["AAA", "BBB"],
                    frames_fn=lambda syms: {"AAA": _cut(0), "BBB": _cut(2)})


def test_110_blocks_are_json_safe_and_carry_the_served_keys():
    e = _entry()
    rows = GC.rank(e)
    counts = dict(e["counts"], listed=len(rows), shown=len(rows), **GC.cohort_counts(rows))
    b = GC.ready_block(counts, entry=e, min_tier_label="Tradeable")
    json.dumps(b, allow_nan=False)
    assert b["state"] == "ready" and b["tab"] == GC.TAB_KEY and b["label"] == GC.TAB_LABEL
    assert len(b["info"]) == 7 and b["info"] == GC.info_lines(counts, as_of=LAST)
    assert b["info"][3] == GC.reclaim_line()
    assert b["macd"]["default_on"] is True and (b["macd"]["fast"], b["macd"]["slow"], b["macd"]["signal"]) == (12, 26, 9)
    assert (b["angle"]["min_deg"], b["angle"]["max_deg"], b["angle"]["default_deg"]) == (0, 90, 0)
    assert b["angle"]["slope_sessions"] == 5 and b["angle"]["unit_pct"] == 1.0
    assert "{deg}" in b["angle"]["hidden_fmt"]
    assert "{hidden}" in b["hidden_fmt"] and "{total}" in b["hidden_fmt"] and "drawn" in b["hidden_fmt"]
    assert b["measured"] == {"on": "2026-12-18", "adv_min_usd": 2_000_000.0, "adv_max_usd": 50_000_000.0,
                             "horizons": [1, 5, 20]}
    assert "filters_off_text" not in b and b["as_of"] == LAST and b["universe"] == "full"
    for blk in (GC.warming_block(now=NOW), GC.error_block("cache down", now=NOW)):
        json.dumps(blk, allow_nan=False)
        assert set(blk) == {"state", "tab", "label", "header"}
    assert GC.warming_block(now=NOW)["header"] == GC.warming_note()
    assert "cache down" in GC.error_block("cache down", now=NOW)["header"]


def test_111_NaN_is_never_served_on_a_row_with_nan_volume():
    df = _cut(1)
    df["volume"] = float("nan")
    r = _read(df)
    assert r["status"] == "fired" and r["adv50"] is None
    for piece in (r, GC.tile_block(r), GC.tile_badges(r), GC.tile_stats(r), GC.tile_markers(r)):
        json.dumps(piece, allow_nan=False)
    assert GC.RECLAIM_KEY in GC.tile_block(r)
    for junk in ("yes", 1, 0, float("nan")):
        json.dumps(GC.tile_block(dict(r, **{GC.RECLAIM_KEY: junk})), allow_nan=False)
    assert GC.cohort_counts([r])["outside_measured"] == 1


def test_112_tile_words():
    r = _read(_cut(2))
    badges = GC.tile_badges(r)
    assert badges[0] == {"text": "\U0001F4C8 crossed 2 sessions ago", "tone": "muted"}
    assert badges[1]["text"].startswith("MACD +") and badges[1]["text"].endswith("· above zero")
    assert badges[1]["tone"] == "good"
    assert GC.tile_markers(r) == [{"date": r["cross_date"], "label": "50 × 200", "kind": GC.MARKER_KIND}]
    assert GC.why_text(r) == f"50-day SMA closed above the 200-day SMA on {r['cross_date']} (2 sessions ago)."
    assert [s["k"] for s in GC.tile_stats(r)] == ["Cross", "Angle", "200 SMA slope", "Gap", "Close vs 200 SMA"]
    blk = GC.tile_block(r)
    assert blk["asof"] == LAST and blk["cross_date"] == r["cross_date"] and blk["macd"]["state"] == "above"
    assert GC.ago_text(0) == "at the latest close" and GC.ago_text(1) == "1 session ago"


def test_113_macd_and_direction_badge_variants():
    def b(**kw):
        return GC.tile_badges(dict(_row("X"), **kw))
    assert b(macd={"line": -0.004, "state": "not_above"})[1] == {"text": "MACD -0.0040 · at or below zero",
                                                                 "tone": "muted"}
    assert b(macd={"line": None, "state": "unknown"})[1] == {"text": "MACD — not enough history", "tone": "muted"}
    assert b(sma200_dir="falling")[2] == {"text": "200-day falling", "tone": "warn"}
    assert b(sma200_dir="rising")[2]["tone"] == "good" and b(sma200_dir="flat")[2]["tone"] == "muted"
    assert {x["tone"] for x in b()} <= {"good", "warn", "muted"}
    assert "200 SMA slope" not in [s["k"] for s in GC.tile_stats(dict(_row("X"), slope200_pct=None))]


def test_114_honesty_line():
    h = GC.honesty_line({"outside_measured": 26, "listed": 34})
    assert GC.MEASURED_ON in h and "$2M" in h and "$50M" in h and "not measured" in h
    assert "26 of the 34 listed here" in h and "1, 5 or 20 sessions" in h
    assert "%" not in h and "win" not in h.lower()


def _all_served_strings():
    c = _counts(stale=3, sma200_falling=2, sma200_unknown=1, dropped_thin=1, cut=1, not_drawn=1,
                macd_above=3, macd_not_above=1, macd_same_as_close50=4)
    e = _entry()
    rows = GC.rank(e)
    out = [GC.header_text(c, as_of=LAST, min_tier_label="T"), GC.warming_note(), GC.error_note("x"),
           GC.order_label(), *GC.info_lines(c, as_of=LAST)]
    for cc in (_counts(fired=0, listed=0, shown=0), _counts(listed=0, shown=0), _counts(shown=0)):
        out.append(GC.empty_note(cc, as_of=LAST, min_tier_label="T"))
    out.append(json.dumps(GC.ready_block(c, entry=e, min_tier_label="T"), ensure_ascii=False))
    for r in rows:
        out += [b["text"] for b in GC.tile_badges(r)] + [s["k"] + s["v"] for s in GC.tile_stats(r)]
        out += [GC.why_text(r)] + [m["label"] for m in GC.tile_markers(r)]
    return out


def test_115_NEG_no_served_string_says_bounce():
    for s in _all_served_strings():
        assert "bounce" not in s.lower(), s


def test_116_NEG_the_engine_imports_no_push_and_writes_nothing():
    tree = ast.parse(GC_PATH.read_text(encoding="utf-8"))
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names += [node.module or ""] + [a.name for a in node.names]
    for n in names:
        for bad in ("push", "send_to_all", "notify", "alert"):
            assert bad not in n.lower(), n
    src = GC_PATH.read_text(encoding="utf-8")
    for bad in ("insert_one", "insert_many", "update_one", "update_many", "replace_one", "delete_one",
                "delete_many", "load_prices(", "_mongo_put(", "_parquet_put(", "write_text"):
        assert bad not in src, bad


# --------------------------------------------------------------------------
# reclaim — "Reclaiming 200 MA" (Ajay 2026-12-21; spec gc_reclaim rev 2 §4.1 R1-R20)
# --------------------------------------------------------------------------
PRIOR = GC.CROSS_WINDOW_SESSIONS - 1      # READING L. READING E (HIS CALL 2): GC.CROSS_WINDOW_SESSIONS


def _dip(df, pos, mult=0.98):
    """One close set under its own 200-day: `mult ×` the frame's 200-day at that bar (taken before the edit)."""
    out = df.copy()
    s200 = out["close"].astype(float).rolling(GC.SMA_SLOW).mean()
    out.iloc[pos, out.columns.get_loc("close")] = mult * float(s200.iloc[pos])
    return out


def _reclaim_indep(df):
    """Independent of the module (no _rd, no sma_pair, no reclaim_read, no _reclaim_prior): pandas rolling mean and
    Python round — the `_ups` way, never pandas .round()."""
    c = df["close"].astype(float)
    s = c.rolling(GC.SMA_SLOW).mean()
    k = PRIOR + 1
    if len(c) < k:
        return None
    pairs = []
    for cv, sv in zip(c.iloc[-k:].tolist(), s.iloc[-k:].tolist()):
        if cv != cv or sv != sv:
            return None
        pairs.append((round(cv, GC.PX_DP), round(sv, GC.PX_DP)))
    if not pairs[-1][0] > pairs[-1][1]:
        return False
    return any(a < b for a, b in pairs[:-1])


_PAT_CLOSE = {"A": 101.0, "B": 99.0, "=": 100.0, "?": 101.0}


def _pat(p: str) -> tuple:
    """Pattern old -> new: A close 101 / B 99 / = 100 against a 200-day of 100; ? = 200-day None; x = close None.
    Padded in front with A to 12."""
    p = "A" * max(0, 12 - len(p)) + p
    closes = [None if ch == "x" else _PAT_CLOSE[ch] for ch in p]
    slow = [None if ch == "?" else 100.0 for ch in p]
    return closes, slow


R2_TRUE = ["B" + "A" * PRIOR, "ABAAA", "AABAA", "AAABA", "BBBBA"]
R3_FALSE = ["A" * (PRIOR + 1)]
R4_FALSE = ["AAAAB", "BBBBB", "ABABB", "AAAA="]
R5_FALSE = ["B" + "A" * (PRIOR + 1)]
R6_FALSE = ["=AAAA", "A===A"]
R7_NONE = ["A?AAA", "?" + "A" * PRIOR, "AAAA?", "AxAAA"]
R7B = [("?" + "A" * (PRIOR + 1), False), ("?B" + "A" * PRIOR, True)]
R8_NONE = ["B?AAA", "A?AAB"]
R9_SHORT = [([101.0] * PRIOR, [100.0] * PRIOR), ([99.0] + [101.0] * (PRIOR - 1), [100.0] * PRIOR), ([], []),
            ([101.0] * (PRIOR + 1), [100.0] * PRIOR)]


def _reclaim_lists() -> list:
    """Every R2-R9 (closes, slow) pair, for the probe equality (R18)."""
    pats = R2_TRUE + R3_FALSE + R4_FALSE + R5_FALSE + R6_FALSE + R7_NONE + [p for p, _ in R7B] + R8_NONE
    return [_pat(p) for p in pats] + [(list(c), list(s)) for c, s in R9_SHORT]


def test_R1_reclaim_constants_and_no_second_window_number():
    assert GC.RECLAIM_KEY == "reclaim200" and GC.RECLAIM_DEFAULT_ON is False
    assert GC._reclaim_prior() == PRIOR and type(GC._reclaim_prior()) is int
    assert not [n for n in dir(GC) if n.startswith("RECLAIM_WINDOW")]
    tree = ast.parse(GC_PATH.read_text(encoding="utf-8"))
    fns = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    assert "CROSS_WINDOW_SESSIONS" in {x.id for x in ast.walk(fns["_reclaim_prior"]) if isinstance(x, ast.Name)}
    for name in ("_reclaim_prior", "reclaim_read"):
        ints = [x.value for x in ast.walk(fns[name]) if isinstance(x, ast.Constant) and type(x.value) is int]
        assert 4 not in ints and 5 not in ints, (name, ints)
    calls = {x.func.id for x in ast.walk(fns["reclaim_read"]) if isinstance(x, ast.Call)
             and isinstance(x.func, ast.Name)}
    assert "_reclaim_prior" in calls


@pytest.mark.parametrize("p", R2_TRUE)
def test_R2_below_on_an_earlier_session_read_and_above_today_is_true(p):
    v = GC.reclaim_read(*_pat(p))
    assert v is True and type(v) is bool


@pytest.mark.parametrize("p", R3_FALSE + R4_FALSE + R5_FALSE + R6_FALSE)
def test_R3_R4_R5_R6_NEG_never_below_below_today_at_the_line_one_further_back_or_equal_is_false(p):
    v = GC.reclaim_read(*_pat(p))
    assert v is False and type(v) is bool


@pytest.mark.parametrize("p", R7_NONE + R8_NONE)
def test_R7_R8_NEG_a_hole_on_a_session_read_is_unknown_never_false_never_true(p):
    assert GC.reclaim_read(*_pat(p)) is None


@pytest.mark.parametrize("p, want", R7B)
def test_R7b_NEG_a_hole_just_outside_the_read_is_not_unknown(p, want):
    assert GC.reclaim_read(*_pat(p)) is want


@pytest.mark.parametrize("c, sl", R9_SHORT)
def test_R9_NEG_too_few_values_is_unknown(c, sl):
    assert GC.reclaim_read(c, sl) is None


def test_R9b_NEG_a_negative_prior_is_unknown(monkeypatch):
    monkeypatch.setattr(GC, "_reclaim_prior", lambda: -1)
    assert GC.reclaim_read(*_pat("BBBBA")) is None


@pytest.mark.parametrize("value", [6, 2])
def test_R10_the_read_follows_the_window_constant(monkeypatch, value):
    w0 = GC.CROSS_WINDOW_SESSIONS
    monkeypatch.setattr(GC, "CROSS_WINDOW_SESSIONS", value)
    p = GC._reclaim_prior()
    assert p == value - (w0 - PRIOR)
    assert GC.reclaim_read(*_pat("B" + "A" * p)) is True
    assert GC.reclaim_read(*_pat("B" + "A" * (p + 1))) is False


def test_R11_read_on_frames_dipped_inside_and_one_past_the_read():
    plain = _read(_cut(4))
    assert plain["status"] == "fired" and plain["reclaim200"] is False
    for back in range(1, PRIOR + 1):
        r = _read(_dip(_cut(4), -1 - back))
        assert r["status"] == "fired", back
        assert r["reclaim200"] is True, back
    edge = _read(_dip(_cut(4), -1 - (PRIOR + 1)))
    assert edge["status"] == "fired"
    assert edge["reclaim200"] is False


def _short_frames() -> list:
    return [_frame([100.0] * (n - 1) + [110.0]) for n in range(GC.SMA_SLOW + 1, GC.SMA_SLOW + PRIOR)]


def test_R12_read_too_few_bars_is_unknown_then_known():
    frames = _short_frames()
    assert len(frames) == PRIOR - 1
    for df in frames:
        r = _read(df)
        assert r["status"] == "fired" and r["reclaim200"] is None, len(df)
    first = _read(_frame([100.0] * (GC.SMA_SLOW + PRIOR - 1) + [110.0]))
    assert first["status"] == "fired" and first["reclaim200"] is False


def test_R13_property_dipped_random_frames_equal_the_independent_read():
    seen = set()
    per_back = Counter()
    for df, cx, k in RANDOM[:60]:
        base = _cut(k, df, cx)
        for back in range(1, PRIOR + 3):
            cut = _dip(base, -1 - back)
            r = _read(cut)
            if r["status"] != "fired":
                continue
            v = r["reclaim200"]
            assert v is _reclaim_indep(cut), (k, back)
            assert v is True or v is False or v is None
            if v is True:
                assert r["close"] > r["sma200"]
            assert v is (back <= PRIOR), (k, back, v)
            per_back[back] += 1
            seen.add(v)
    assert sum(per_back.values()) >= 300, per_back
    assert all(per_back[b] >= 40 for b in range(1, PRIOR + 3)), per_back
    plain = 0
    for df, cx, k in RANDOM:
        cut = _cut(k, df, cx)
        r = _read(cut)
        if r["status"] != "fired":
            continue
        plain += 1
        assert r["reclaim200"] is False and _reclaim_indep(cut) is False
        seen.add(r["reclaim200"])
    assert plain >= 100
    for df in _short_frames():
        r = _read(df)
        assert r["reclaim200"] is None
        seen.add(r["reclaim200"])
    assert seen == {True, False, None}, seen


def test_R14_tile_block_is_strictly_tri_state():
    r = _read(_dip(_cut(4), -3))
    assert r[GC.RECLAIM_KEY] is True and GC.tile_block(r)[GC.RECLAIM_KEY] is True
    assert GC.tile_block(dict(r, reclaim200=False))[GC.RECLAIM_KEY] is False
    no_key = {k: v for k, v in r.items() if k != GC.RECLAIM_KEY}
    assert GC.RECLAIM_KEY in GC.tile_block(no_key) and GC.tile_block(no_key)[GC.RECLAIM_KEY] is None
    for junk in ("yes", 1, 0, float("nan"), "false", None, np.bool_(True)):
        blk = GC.tile_block(dict(r, reclaim200=junk))
        assert blk[GC.RECLAIM_KEY] is None, junk
        json.dumps(blk, allow_nan=False)


def test_R15_ready_block_serves_the_reclaim_words():
    e = _entry()
    rows = GC.rank(e)
    counts = dict(e["counts"], listed=len(rows), shown=len(rows), **GC.cohort_counts(rows))
    b = GC.ready_block(counts, entry=e, min_tier_label="Tradeable")
    json.dumps(b, allow_nan=False)
    assert b["reclaim"] == {"label": "Reclaiming 200 MA", "default_on": False, "prior_sessions": PRIOR,
                            "hidden_text": "not reclaiming the 200 MA",
                            "unknown_text": "not enough history for the 200 MA reclaim (shown)"}
    assert b["reclaim"]["default_on"] is False and type(b["reclaim"]["prior_sessions"]) is int
    assert "window_sessions" not in b["reclaim"]
    assert b["window_sessions"] == GC.CROSS_WINDOW_SESSIONS
    assert b["macd"]["default_on"] is True
    assert len(b["info"]) == 7 and b["info"][3] == GC.reclaim_line()


def test_R16_reclaim_line_words():
    line = GC.reclaim_line()
    assert line.startswith("“Reclaiming 200 MA”") and GC._reclaim_label() in line
    assert "not measured" in line.lower() and "shown and counted, never hidden" in line
    assert f"one of the {PRIOR} closed daily sessions before it" in line
    assert "Off until you tick it" in line
    for bad in ("%", "same week", "the cross uses"):
        assert bad not in line, bad
    assert "win" not in line.lower() and not re.search(r"b[o]unc", line, re.I)
    nums = {int(x) for x in re.findall(r"\d+", line)}
    assert nums and nums <= {GC.SMA_SLOW, GC.CROSS_WINDOW_SESSIONS, PRIOR}, nums


def test_R17_NEG_the_read_moves_no_order_count_header_or_honesty_word():
    a, b = dict(_row("AAA"), reclaim200=True), dict(_row("BBB"), reclaim200=False)
    c = dict(_row("CCC"), reclaim200=None)
    assert GC.order_key(a)[:-1] == GC.order_key(b)[:-1] == GC.order_key(c)[:-1]
    assert [r["symbol"] for r in GC.rank({"rows": [b, a, c]})] == ["AAA", "BBB", "CCC"]
    assert GC.COHORT_KEYS == ("macd_above", "macd_not_above", "macd_unknown", "macd_same_as_close50",
                              "sma200_rising", "sma200_falling", "sma200_flat", "sma200_unknown",
                              "outside_measured")
    assert not [k for k in GC.COHORT_KEYS if "reclaim" in k]
    flipped = [dict(r, reclaim200=v) for r, v in zip((a, b, c), (False, None, True))]
    assert GC.cohort_counts([a, b, c]) == GC.cohort_counts(flipped)
    assert set(GC.cohort_counts([a, b, c])) == set(GC.COHORT_KEYS)
    h1 = GC.header_text(_counts(**GC.cohort_counts([a, b, c])), as_of=LAST, min_tier_label="T")
    h2 = GC.header_text(_counts(**GC.cohort_counts(flipped)), as_of=LAST, min_tier_label="T")
    assert h1 == h2 and "reclaim" not in h1.lower()
    hon = GC.honesty_line({"outside_measured": 1, "listed": 3})
    assert hon.endswith("The angle, the 200-day direction and the MACD filter are not measured. Display only — "
                        "nothing here alerts, sizes or enters.")
    assert "reclaim" not in hon.lower()
    assert [x["text"] for x in GC.tile_badges(a)] == [x["text"] for x in GC.tile_badges(b)]
    assert GC.tile_stats(a) == GC.tile_stats(b)


def test_R17b_NEG_no_docstring_line_starts_with_an_import_word():
    """contracts.mjs §8 reads every line matching ^\\s*(from|import)\\s — only real import statements may match."""
    src = GC_PATH.read_text(encoding="utf-8")
    real = {n.lineno for n in ast.walk(ast.parse(src)) if isinstance(n, (ast.Import, ast.ImportFrom))}
    for i, line in enumerate(src.splitlines(), start=1):
        if re.match(r"^\s*(?:from|import)\s", line):
            assert i in real, (i, line)


def test_R20_kept_buckets_report_helper():
    out = PROBE.kept_buckets({"d1": 0, "d2": 1, "d3": 2, "d4": 3, "d5": 7}, ["d1", "d2", "d3", "d4", "d5", "d6"])
    assert out == {"sessions": 6, "0": 2, "1-2": 2, "3+": 2}
    assert PROBE.kept_buckets({"d1": 5, "zz": 9}, ["d1"]) == {"sessions": 1, "0": 0, "1-2": 0, "3+": 1}
    assert PROBE.kept_buckets({"d1": 5}, []) == {"sessions": 0, "0": 0, "1-2": 0, "3+": 0}
    assert PROBE.HISTORY_BANNER == ("DESCRIPTIVE — current names only (survivors), no forward return; "
                                    "nothing here says a filter pays.")
    assert not hasattr(GC, "RECLAIM_KEPT_BUCKETS") and not hasattr(GC, "kept_buckets")


def _probe_load_stub(frames):
    def _load():
        return NOW, SESSION, date(2026, 12, 18), list(frames), dict(frames), 0.0, 0.0
    return _load


def _probe_universe():
    return {"RCL": _dip(_cut(4), -3), "AAA": _cut(4), "NEW": _frame([100.0] * GC.SMA_SLOW + [110.0]),
            "OLD": _cut(6)}


def test_R20b_probe_history_reports_the_reclaim_counts(monkeypatch):
    monkeypatch.setattr(PROBE, "_load", _probe_load_stub(_probe_universe()))
    monkeypatch.setattr(PROBE, "_guard_writes", lambda: Counter())
    out = PROBE.run_history()
    rc = out["reclaim200_of_name_days"]
    assert set(rc) == {"true", "false", "unknown", "true_pct"}
    assert rc["true"] + rc["false"] + rc["unknown"] == out["name_days_at_floor"] > 0
    assert rc["true"] >= 1 and rc["false"] >= 1 and rc["unknown"] >= 1
    one = out["sessions_by_names_the_reclaim_box_keeps"]
    both = out["sessions_by_names_reclaim_and_macd_boxes_keep"]
    for blk in (one, both):
        assert set(blk) == {"sessions", "0", "1-2", "3+"}
        assert blk["0"] + blk["1-2"] + blk["3+"] == blk["sessions"] == out["dates_with_a_listing"][0]
    assert both["0"] >= one["0"]
    assert out["banner"] == PROBE.HISTORY_BANNER
    json.dumps(out, allow_nan=False)


def test_R20c_probe_default_reports_the_reclaim_counts(monkeypatch):
    monkeypatch.setattr(PROBE, "_load", _probe_load_stub(_probe_universe()))
    monkeypatch.setattr(PROBE, "_guard_writes", lambda: Counter())
    out = PROBE.run_default()
    assert out["listed_all"]["reclaim200"] == {"true": 1, "false": 1, "unknown": 1}
    assert out["listed_at_house_floor"]["reclaim200"] == {"true": 1, "false": 1, "unknown": 1}
    assert {r["s"]: r["rc"] for r in out["rows"]} == {"RCL": True, "AAA": False, "NEW": None}


# --------------------------------------------------------------------------
# the probe — its own copy, pinned equal to the module
# --------------------------------------------------------------------------
def test_120_probe_numbers_equal_the_module():
    for name in ("SMA_FAST", "SMA_SLOW", "CROSS_WINDOW_SESSIONS", "SLOPE_SESSIONS", "MACD_FAST", "MACD_SLOW",
                 "MACD_SIGNAL", "ANGLE_UNIT_PCT", "MIN_BARS", "READ_SPAN", "PX_DP", "STATUSES", "COHORT_KEYS"):
        assert getattr(PROBE, name) == getattr(GC, name), name
    assert PROBE.ADV_BARS == inspect.signature(QB.avg_dollar_vol).parameters["bars"].default
    assert PROBE._measured_range() == (GC.MEASURED_ADV_MIN_USD, GC.MEASURED_ADV_MAX_USD)
    assert PROBE.HISTORY_BANNER == ("DESCRIPTIVE — current names only (survivors), no forward return; "
                                    "nothing here says a filter pays.")


def _probe_frames():
    out = [_cut(k) for k in range(7)]
    out += [_frame([100.0] * 200 + [110.0]), _frame([100.0] * 300 + [1000.0]), _frame([100.0] * 200),
            _cut(2, end="2026-12-16"), _frame([10.0] * 320), _frame([100.0] * 300 + [110.0, 4910.0 / 49.0])]
    bad = _cut(2)
    bad.iloc[-3, bad.columns.get_loc("close")] = float("nan")
    out.append(bad)
    nanv = _cut(1)
    nanv["volume"] = float("nan")
    out.append(nanv)
    out += [_dip(_cut(4), -3), _dip(_cut(4), -1 - (PRIOR + 1))]          # reclaim True / the boundary frame
    out += [_cut(k, df, cx) for df, cx, k in RANDOM[:60]]
    return out


def test_121_probe_read_equals_the_module_read():
    seen = set()
    for df in _probe_frames():
        for session in (SESSION, SESSION_RTH):
            mod = GC.read("aaa", df, session=session)
            assert PROBE.read("aaa", df, session=session) == mod
            if mod["status"] == "fired":
                seen.add(mod[GC.RECLAIM_KEY])
    assert seen == {True, False, None}, seen
    assert PROBE._reclaim_prior() == GC._reclaim_prior()
    for c, sl in _reclaim_lists():
        assert PROBE.reclaim_read(c, sl) is GC.reclaim_read(c, sl)
    for xs in ([20.0] * 10, [20.0 + i for i in range(40)], list(np.linspace(50, 10, 60))):
        assert PROBE.macd_read(xs) == GC.macd_read(xs)
    for n in (1, 37):
        f, s = _lists(300, n)
        assert PROBE.find_cross(f, s) == GC.find_cross(f, s)
        assert PROBE.below_run(f, s, 299) == GC.below_run(f, s, 299)
    for v in (0.0412, -0.01, 0.00004, None):
        assert PROBE.sma200_dir(v) == GC.sma200_dir(v)


def test_122_probe_cohort_counts_equal_the_module():
    rows = [_row("A", state="above", above50=True, d="rising", adv=DR.LIQ_THIN_USD),
            _row("B", state="unknown", above50=False, d=None, adv=None),
            _row("C", state="not_above", above50=True, d="falling", adv=DR.LIQ_DEEP_USD)]
    assert PROBE.cohort_counts(rows, DR.LIQ_THIN_USD, DR.LIQ_DEEP_USD) == GC.cohort_counts(rows)


@pytest.mark.parametrize("pick", [0, 7, 23])
def test_123_probe_history_walk_equals_the_module_read_on_every_cut(pick):
    df0, cx, _k = RANDOM[pick]
    df = df0.iloc[:cx + 12].copy()
    df.index = pd.DatetimeIndex(_market_days(LAST, len(df)))
    hist = {h["date"]: h for h in PROBE.history_rows("aaa", df, session=SESSION)}
    fired = {}
    for i in range(GC.MIN_BARS - 1, len(df)):
        cut = df.iloc[:i + 1]
        r = GC.read("aaa", cut, session=_next_session(cut.index[-1]))
        if r["status"] == "fired":
            fired[r["date"]] = r
    assert fired and set(hist) == set(fired)
    for d, r in fired.items():
        h = hist[d]
        assert h["cross_date"] == r["cross_date"] and h["sessions_ago"] == r["sessions_ago"]
        assert (h["below_sessions"], h["below_capped"]) == (r["below_sessions"], r["below_capped"])
        assert h["sma200_dir"] == r["sma200_dir"] and h["macd_state"] == r["macd"]["state"]
        assert h["close_above_sma50"] == r["close_above_sma50"] and h["adv50"] == r["adv50"]
        assert h["angle_deg"] == r["angle_deg"]
        assert h["reclaim200"] is r["reclaim200"]


def test_123b_probe_history_reclaim_equals_the_module_on_dipped_frames():
    """Picks 0 / 7 / 23 × one close dipped under its 200-day at cx - 1 and at cx + 2, on the cx + 12 frame: the
    walk's dates are the module's fired cuts and its reclaim200 IS the module's on every one; over the six variants
    both True and False occur."""
    vals = set()
    for pick in (0, 7, 23):
        df0, cx, _k = RANDOM[pick]
        for pos in (cx - 1, cx + 2):
            df = df0.iloc[:cx + 12].copy()
            df.index = pd.DatetimeIndex(_market_days(LAST, len(df)))
            df = _dip(df, pos)
            hist = {h["date"]: h for h in PROBE.history_rows("aaa", df, session=SESSION)}
            fired = {}
            for i in range(GC.MIN_BARS - 1, len(df)):
                cut = df.iloc[:i + 1]
                r = GC.read("aaa", cut, session=_next_session(cut.index[-1]))
                if r["status"] == "fired":
                    fired[r["date"]] = r
            assert fired and set(hist) == set(fired), (pick, pos)
            for d, r in fired.items():
                assert hist[d]["reclaim200"] is r["reclaim200"], (pick, pos, d)
                vals.add(r["reclaim200"])
    assert {True, False} <= vals, vals


def test_124_NEG_probe_history_skips_bad_and_glitched_days():
    assert PROBE.history_rows("x", _frame([100.0] * 300 + [1000.0]), session=SESSION) == []
    bad = _cut(2)
    bad.iloc[-3, bad.columns.get_loc("close")] = float("nan")
    assert [h for h in PROBE.history_rows("x", bad, session=SESSION) if h["date"] >= bad.index[-3].date().isoformat()] == []
    assert PROBE.history_rows("x", _frame([100.0] * 150), session=SESSION) == []


def test_125_probe_is_import_safe_and_read_only():
    src = PROBE_PATH.read_text(encoding="utf-8")
    assert 'if __name__ == "__main__":' in src
    assert "never inside the live" in src and "09:30-16:00 ET" in src and "--cpus 2" in src
    assert "bulk_cached_frames" in src
    for bad in ("insert_one", "insert_many", "update_one", "update_many", "replace_one",
                "delete_one", "delete_many", "write_text", "load_prices(", "open("):
        assert bad not in src, bad
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert "golden_cross_tab" not in (node.module or "")
            for a in node.names:
                assert "push" not in a.name and "notify" not in a.name


def test_126_probe_main_prints_the_history_banner_first(monkeypatch, capsys):
    monkeypatch.setattr(PROBE, "run_history", lambda: {"ok": 1})
    monkeypatch.setattr(PROBE, "run_default", lambda: {"ok": 0})
    assert PROBE.main(["--history"]) == 0
    first = capsys.readouterr().out.splitlines()[0]
    assert first == PROBE.HISTORY_BANNER
    PROBE.main([])
    assert capsys.readouterr().out.splitlines()[0] == PROBE.DEFAULT_BANNER


def test_127_probe_guard_blocks_fetch_and_put(monkeypatch):
    for name in ("_fetch", "_mongo_put", "_parquet_put"):
        monkeypatch.setattr(prices, name, lambda *a, **k: None, raising=False)
    blocked = PROBE._guard_writes()
    with pytest.raises(RuntimeError):
        prices._fetch("AAA")
    assert blocked["_fetch"] == 1


# --- no-turnover drops are named, never called thin (verify:2 miss, fixed 2026-12-20) ---
def test_header_names_no_turnover_drops():
    h = GC.header_text({"fired": 3, "listed": 2, "no_turnover": 1, "dropped_thin": 0, "scanned": 100, "shown": 2},
                       as_of="2026-12-18", min_tier_label="OK")
    assert "1 with no turnover to check not drawn" in h
    assert "liquidity floor" not in h


def test_header_silent_on_turnover_when_zero():
    h = GC.header_text({"fired": 2, "listed": 2, "no_turnover": 0, "dropped_thin": 0, "scanned": 100, "shown": 2},
                       as_of="2026-12-18", min_tier_label="OK")
    assert "turnover" not in h


def test_empty_note_all_no_turnover_never_says_under_floor():
    n = GC.empty_note({"fired": 1, "listed": 0, "no_turnover": 1, "dropped_thin": 0, "scanned": 100},
                      as_of="2026-12-18", min_tier_label="OK")
    assert "none with turnover to check" in n and "under the OK liquidity floor" not in n


def test_empty_note_mixed_drops_names_both():
    n = GC.empty_note({"fired": 3, "listed": 0, "no_turnover": 1, "dropped_thin": 2, "scanned": 100},
                      as_of="2026-12-18", min_tier_label="OK")
    assert "2 under the OK liquidity floor" in n and "1 with no turnover to check" in n


def test_empty_note_all_thin_unchanged():
    n = GC.empty_note({"fired": 2, "listed": 0, "no_turnover": 0, "dropped_thin": 2, "scanned": 100},
                      as_of="2026-12-18", min_tier_label="OK")
    assert "all under the OK liquidity floor" in n and "turnover" not in n
