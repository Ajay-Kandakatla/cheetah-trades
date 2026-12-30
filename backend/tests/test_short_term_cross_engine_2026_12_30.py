"""Short-Term Cross engine, vendored copies, groups.json and the served fixture (spec st_cross rev 2, WP-1, 2026-12-30).

Research only. No real price is read and no outcome is computed here: every bar is synthetic.

Re-record the served fixture (synthetic symbols, rows computed by the engine):
    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m tests.test_short_term_cross_engine_2026_12_30 --record
"""
from __future__ import annotations

import ast
import json
import math
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from short_term_cross import engine as E
from short_term_cross import groups_build as GB
from short_term_cross import vendor as V

BACKEND = Path(__file__).resolve().parents[1]
PKG = BACKEND / "short_term_cross"
FIXTURE = BACKEND / "tests" / "fixtures" / "short_term_cross_served_2026_12_30.json"
RESEARCH = Path("/Users/ajay/clinet-test/eod-audits/research")
CUTS = {"x930": {"slope_min": 0.2, "spread_max": 1.0}, "x921": {"slope_min": 0.2, "spread_max": 1.0}}   # synthetic


# ── synthetic bars ──────────────────────────────────────────────────────────────────────────────────────────────
def walk(seed, n=260, vol=0.01):
    rng, t = np.random.default_rng(seed), np.arange(n)
    c = np.exp(np.log(50) + 0.25 * np.sin(2 * np.pi * t / 70 + rng.uniform(0, 6.28)) + np.cumsum(rng.normal(0, vol, n)))
    o = c * np.exp(rng.normal(0, vol * 0.5, n))
    h = np.maximum(o, c) * np.exp(np.abs(rng.normal(0, vol * 0.4, n)))
    lo = np.minimum(o, c) * np.exp(-np.abs(rng.normal(0, vol * 0.4, n)))
    return o, h, lo, c, rng.lognormal(13, 0.4, n)


CROSS, DIP, SIG = 85, 104, 105                                  # the bars of `bars()`


def bars(after=1, start=None):
    """80 slow down days, 24 days of +0.6%, one dip day to the EMA9 on light volume, then up days. Every test of §3.2
    holds first on bar SIG, and the only dip bar in its window is DIP."""
    c = [100.0] if start is None else list(start)
    while len(c) < 80:
        c.append(c[-1] * 0.999)
    for _ in range(24):
        c.append(c[-1] * 1.006)
    c.append(c[-1] * 0.988)
    for _ in range(after):
        c.append(c[-1] * 1.008)
    c = np.array(c)
    o = np.concatenate([c[:1], c[:-1]])
    o[SIG] = c[DIP] * 1.006
    h, lo, v = np.maximum(o, c) * 1.001, np.minimum(o, c) * 0.999, np.full(c.size, 1e6)
    lo[DIP] = c[DIP] * 0.997
    v[DIP:] = 5e5
    return [o, h, lo, c, v]


def first(b, end=None, cross_i=CROSS, **kw):
    s = E.series(b[3])
    return E.first_pullback(*b, s, 30, cross_i, len(b[3]) - 1 if end is None else end, **kw)


def runs_read(idx, closes, slow=30):
    """Absolute cross bars over every clean run."""
    return [a + i for a, z in E.clean_runs(idx, closes) for i in E.up_crosses(E.series(closes[a:z]), slow)]


# ── the frozen numbers ──────────────────────────────────────────────────────────────────────────────────────────
def test_his_numbers_and_the_analyst_choices_are_pinned():
    assert (E.CROSS_FAST, E.CROSS_SLOW, E.CROSS_SLOW_ALT) == (9, 30, 21)
    assert E.HORIZONS == (5, 10, 20)
    assert (E.K, E.RS_SESSIONS, E.MIN_BARS) == (5, 21, 60)
    assert (E.RESTART_GAP_SESSIONS, E.MIN_GROUP, E.MIN_PRICE) == (20, 5, 1.0)
    assert E.PULLBACK_TESTS == ("stack", "closes_above", "fast_rising", "touch", "green_close", "light_volume",
                                "after_cross", "real_dip")


# ── vendor: every constant on its source line, every function beside its original ───────────────────────────────
def _value_at(path, line, name):
    text = path.read_text(encoding="utf-8").splitlines()[line - 1]
    try:
        node = ast.parse(text.strip()).body[0]
    except SyntaxError:
        node = None
    if isinstance(node, ast.Assign):
        target, value = node.targets[0], ast.literal_eval(node.value)
        if isinstance(target, ast.Tuple):
            return dict(zip([t.id for t in target.elts], value))[name]
        assert target.id == name, text
        return value
    got = re.search(rf"\b{re.escape(name)}\s*:\s*\w+\s*=\s*([\d_.]+)", text)      # a parameter default
    assert got, (path.name, line, text)
    return ast.literal_eval(got.group(1))


@pytest.mark.parametrize("name", sorted(V.SOURCES))
def test_vendored_constant_equals_its_source_line(name):
    path, line, there = V.SOURCES[name]
    assert _value_at(BACKEND / path, line, there) == getattr(V, name)


@pytest.mark.parametrize("name", sorted(V.RESEARCH_SOURCES))
def test_vendored_constant_equals_its_research_folder_line(name):
    path, line, there = V.RESEARCH_SOURCES[name]
    if not (RESEARCH / path).exists():
        pytest.skip("the research folder is not on this machine")
    text = (RESEARCH / path).read_text(encoding="utf-8").splitlines()[line - 1]
    if name == "X5_RECENT_SESSIONS":
        assert text.startswith(f"{name} = {there}")
        ib = (RESEARCH / "2026-12-16_insider_buys/ib_const.py").read_text(encoding="utf-8")
        assert ast.literal_eval(re.search(r"^HORIZONS = (.+)$", ib, re.M).group(1))[-1] == V.X5_RECENT_SESSIONS
    else:
        assert _value_at(RESEARCH / path, line, there) == getattr(V, name)


def test_every_vendored_constant_has_a_source():
    typed = {n for n, x in vars(V).items() if n.isupper() and isinstance(x, (int, float, tuple))}
    assert typed == set(V.SOURCES) | set(V.RESEARCH_SOURCES)


@pytest.mark.parametrize("name", sorted(V.FUNCTION_SOURCES))
def test_vendored_function_cites_its_original(name):
    path, line, there = V.FUNCTION_SOURCES[name]
    assert callable(getattr(V, name))
    assert (BACKEND / path).read_text(encoding="utf-8").splitlines()[line - 1].startswith(f"def {there}(")


def test_vendored_functions_equal_the_originals_on_200_random_series():
    from chart_maps import ema_reads as ER
    from chart_maps import golden_cross_tab as GC
    from chart_maps.gajjala import ema_cross as EC
    from rotation import tracker as RT
    from sepa import adr as ADR
    crosses = 0
    for seed in range(200):
        n = 10 + seed                                           # from shorter than every warm-up to long
        o, h, lo, c, v = walk(seed, n=n, vol=0.02)
        cl = c.tolist()
        for span in E.EMA_SPANS:
            assert V.ema_series(cl, span) == ER.ema_series(cl, span)
        ema = {k: V.ema_series(cl, k) for k in E.EMA_SPANS}
        spread = [V.spread_at(ema, cl, i) for i in range(-1, n + 1)]
        assert spread == [ER._spread(ema, cl, i) for i in range(-1, n + 1)]
        for a, b in zip(spread[5:] + [None, 1.0, 1.0], spread[:-5] + [1.0, None, 1.0]):
            assert V.width(a, b) == ER._width(a, b)
        got = V.crosses_from_emas(ema[9], ema[30], list(range(n)), cl)
        assert got == EC.crosses_from_emas(ema[9], ema[30], list(range(n)), cl)
        crosses += len(got)
        line, orig = V.macd_line(ema[12], ema[26])[-1], GC.macd_read(cl)
        assert (line is None) == (orig["line"] is None)
        if line is not None:
            assert round(line, 4) == orig["line"]
            if abs(line) >= 0.0001:                             # nearer to zero the original's 4 decimals decide
                assert ("above" if line > 0 else "not_above") == orig["state"]
        rows = [{"c": x} for x in cl]
        for k in (5, 21, n, n + 1):
            assert V.trailing_return(cl, n - 1, k) == RT.trailing_return(rows, k)
        assert V.adr_pct(h, lo) == ADR.adr_pct(pd.DataFrame({"high": h, "low": lo}))
    assert crosses > 50


def test_vendored_adr_and_cross_on_bad_input():
    assert V.adr_pct(None, None) is None and V.adr_pct([2.0] * 20, [1.0] * 19 + [0.0]) is None
    assert V.crosses_from_emas([1.0, None, 3.0], [2.0, 2.0, 2.0], [0, 1, 2]) == []
    assert V.crosses_from_emas([1.0, float("nan"), 3.0], [2.0, 2.0, 2.0], [0, 1, 2]) == []
    assert V.trailing_return([1.0, 2.0], 1, 5) is None and V.trailing_return([0.0, 2.0], 1, 1) is None


# ── Kell parity ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_six_tests_with_the_pair_at_10_20_answer_as_kells_own_detector(monkeypatch):
    import kell.ema_crossback as KB
    from sepa import prices
    box = {}
    monkeypatch.setattr(prices, "load_prices", lambda sym, period=None: box["df"])
    yes = no = 0
    for seed in range(60):
        b = walk(seed, n=240, vol=(0.004, 0.008, 0.015)[seed % 3])
        for end in range(75, 240, 2):
            box["df"] = pd.DataFrame(dict(zip(("open", "high", "low", "close", "volume"), (x[:end + 1] for x in b))))
            want = KB._detect("ZZTEST") is not None
            got = E.pullback_tests(*b, end, 10, 20)             # the whole series: bars after `end` must not matter
            assert list(got) == list(E.KELL_TESTS) and None not in got.values()
            assert all(got.values()) is want, (seed, end, got)
            yes, no = yes + want, no + (not want)
    assert yes >= 25 and no >= 1000


# ── crosses ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_up_cross_is_the_first_bar_over_after_at_or_under():
    s = E.series(bars()[3])
    assert E.up_crosses(s, 30) == [CROSS] and E.up_crosses(s, 21) == [84]
    assert s["ema9"][CROSS] > s["ema30"][CROSS] and s["ema9"][CROSS - 1] <= s["ema30"][CROSS - 1]
    from_equal = E.series([100.0] * 70 + [101.0, 102.0])        # equal the bar before counts as "at or under"
    assert E.up_crosses(from_equal, 30) == [70]


def test_NEGATIVE_equal_emas_and_a_down_cross_are_no_cross():
    assert E.up_crosses(E.series([100.0] * 120), 30) == []
    assert E.up_crosses(E.series([100.0 + i for i in range(80)] + [180.0 - 3 * i for i in range(30)]), 30) == []


def test_NEGATIVE_warm_up_is_never_a_cross():
    c = [100.0 - 0.2 * i for i in range(40)] + [92.0 + i for i in range(60)]
    raw = V.crosses_from_emas(E.series(c)["ema9"], E.series(c)["ema30"], range(100))
    assert [x["i"] for x in raw if x["dir"] == "up"] and all(x["i"] < E.MIN_BARS for x in raw)
    assert E.up_crosses(E.series(c), 30) == []
    s = E.series([100.0 + i for i in range(29)])
    assert s["ema30"] == [None] * 29 and s["ema9"][:8] == [None] * 8 and s["ema9"][8] is not None
    assert s["spread"] == [None] * 29 and E.up_crosses(s, 30) == [] and E.series([])["n"] == 0


def test_the_cross_needs_60_bars_before_it():
    at = lambda n: E.up_crosses(E.series([100.0] * n + [101.0]), 30)                             # noqa: E731
    assert at(59) == [] and at(60) == [60]


def test_NEGATIVE_a_missing_close_makes_every_later_read_unknown():
    for bad in (float("nan"), None, 0.0, -1.0, float("inf")):
        c = bars()[3].tolist()
        c[70] = bad
        s = E.series(c)
        assert s["ema9"][69] is not None and set(s["ema9"][70:]) == {None} and set(s["sma50"][70:]) == {None}
        assert E.up_crosses(s, 30) == []
        f = E.facts(s, c, CROSS, 30, 1.0, 1.0)
        assert f["both_rising"] is None and f["spread_pct"] is None and f["macd_state"] == "unknown"


# ── facts ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_slope_is_percent_per_session_over_five():
    assert E.slope([100.0, 0, 0, 0, 0, 105.0], 5) == pytest.approx(1.0)
    assert E.slope([100.0, 0, 0, 0, 0, 90.0], 5) == pytest.approx(-2.0)
    assert E.slope([None, 1, 1, 1, 1, 105.0], 5) is None and E.slope([1.0] * 5, 4) is None
    assert E.slope([1.0] * 6, 6) is None


def test_facts_by_hand():
    c = bars()[3]
    s = E.series(c)
    f = E.facts(s, c, CROSS, 30, qqq_ret=1.0, group_med=5.0)
    e = {k: s[f"ema{k}"] for k in E.EMA_SPANS}
    wide = lambda i: 100 * (max(e[k][i] for k in (9, 21, 50)) - min(e[k][i] for k in (9, 21, 50))) / c[i]   # noqa: E731
    assert f["pair"] == "x930" and set(f["ema"]) == set(f["slope"]) == {9, 21, 30, 50}
    assert f["spread_pct"] == pytest.approx(wide(CROSS)) and f["spread_back_pct"] == pytest.approx(wide(CROSS - 5))
    assert f["spread_state"] == "narrowing" and f["macd_state"] == "above"
    assert f["macd_line"] == e[12][CROSS] - e[26][CROSS]
    assert f["ret21"] == pytest.approx(100 * (c[CROSS] / c[CROSS - 21] - 1))
    assert f["vs_qqq"] == pytest.approx(f["ret21"] - 1.0) and f["vs_industry"] == pytest.approx(f["ret21"] - 5.0)
    assert f["both_rising"] is True and f["all_rising"] is True
    assert E.facts(s, c, 84, 21)["pair"] == "x921"


def test_rising_needs_every_line():
    c = bars()[3]
    s = E.series(c)
    s["ema50"] = [x if x is None else 100.0 - i for i, x in enumerate(s["ema50"])]
    f = E.facts(s, c, CROSS, 30)
    assert f["both_rising"] is True and f["all_rising"] is False
    s["ema30"] = [x if x is None else 100.0 for x in s["ema30"]]
    assert E.facts(s, c, CROSS, 30)["both_rising"] is False      # flat is not rising


def test_NEGATIVE_no_benchmark_is_unknown_not_zero():
    c = bars()[3]
    f = E.facts(E.series(c), c, CROSS, 30, qqq_ret=float("nan"))
    assert f["vs_qqq"] is None and f["vs_industry"] is None
    assert E.trailing_return(c, 20) is None and E.trailing_return(c, len(c)) is None


def test_group_medians():
    groups = {**{f"A{i}": "28" for i in range(5)}, **{f"B{i}": "73" for i in range(5)}, "S1": "shell"}
    ret = {"A0": 1.0, "A1": 2.0, "A2": 3.0, "A3": 4.0, "A4": 50.0, "S1": 900.0, "NOGROUP": 900.0}
    assert E.group_medians(ret, groups) == {"28": 3.0}
    assert E.group_medians({**ret, "A4": None}, groups) == {}                       # four known names: absent
    assert E.group_medians({**ret, "A4": float("nan")}, groups) == {}
    assert E.group_medians({f"S{i}": 1.0 for i in range(9)}, {f"S{i}": "shell" for i in range(9)}) == {}


# ── restarts and the cohort ─────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_an_unfiled_x5_bar_restarts_the_series():
    base = [199.0 - i for i in range(100)]                      # ends on 100
    for factor in (5.0, 528.0, 0.2, 0.01):
        c = base + [base[-1] * factor * 1.003 ** i for i in range(100)]
        idx = list(range(len(c)))
        assert E.clean_runs(idx, c) == [(0, 100), (100, 200)] and E.clean_start(idx, c) == 100
        assert not [x for x in runs_read(idx, c) if x < 100 + E.MIN_BARS]
    joined = base + [base[-1] * 5 * 1.003 ** i for i in range(100)]
    assert E.up_crosses(E.series(joined), 30) == [100]            # without the restart the bad bar IS a cross
    c = base + [base[-1] * 4.99] * 10
    assert E.clean_start(list(range(len(c))), c) == 0
    spike = base + [base[-1] * 6] + base[-1:] * 80                # one bad print: out and back, two restarts
    assert [a for a, _ in E.clean_runs(list(range(len(spike))), spike)] == [0, 100, 101]


def test_NEGATIVE_a_21_session_gap_restarts_the_series_and_20_does_not():
    c = [100.0 - 0.05 * i for i in range(100)] + [95.0 + i for i in range(100)]
    idx = lambda gap: list(range(100)) + [99 + gap + i for i in range(100)]                     # noqa: E731
    assert E.clean_start(idx(20), c) == 0 and runs_read(idx(20), c)[0] < 110
    assert E.clean_start(idx(21), c) == 100
    assert not [x for x in runs_read(idx(21), c) if x < 160]
    assert E.first_pullback(*[np.array(c[100:])] * 4, np.full(100, 1e6), E.series(c[100:]), 30, 60, 99)["state"] != "signal"


def test_a_filed_split_changes_nothing():
    b = bars(after=30)
    printed = b[3].copy()
    printed[:90] *= 10                                          # 10-for-1 on bar 90: as printed
    idx = list(range(len(printed)))
    assert E.clean_start(idx, printed) == 90                    # read without the split it is a jump
    on_file = printed.copy()
    on_file[:90] /= 10
    assert E.clean_start(idx, on_file) == 0
    assert runs_read(idx, on_file) == runs_read(idx, b[3]) == [CROSS]
    later = [x * 0.1 for x in b[:4]] + [b[4] * 10]              # a split AFTER the read scales every bar alike
    s0, s1 = E.series(b[3]), E.series(later[3])
    f0, f1 = E.facts(s0, b[3], CROSS, 30), E.facts(s1, later[3], CROSS, 30)
    assert f1["slope"] == pytest.approx(f0["slope"]) and f1["spread_pct"] == pytest.approx(f0["spread_pct"])
    assert first(later) == first(b)


def test_clean_runs_on_missing_bars():
    nan = float("nan")
    assert E.clean_runs([], []) == [] and E.clean_start([], []) == 0
    assert E.clean_runs([0, 1, 2], [10.0, nan, 60.0]) == [(0, 2), (2, 3)]           # against the last printed close
    assert E.clean_runs([0, 1, 2], [10.0, nan, 11.0]) == [(0, 3)]
    with pytest.raises(ValueError):
        E.clean_runs([0, 1], [1.0])


def test_cohort_reason_in_order():
    ok = dict(type_ok=True, close=1.0, adv50=2e6, bars_since_restart=60, group="28")
    assert E.cohort_reason(**ok) is None and E.cohort_reason(**{**ok, "group": None}) is None     # no industry stays in
    for change, want in (({"type_ok": None}, "type"), ({"type_ok": False}, "type"), ({"close": 0.99}, "price"),
                         ({"close": None}, "price"), ({"close": float("nan")}, "price"), ({"adv50": 1999999.0}, "dollar_volume"),
                         ({"adv50": None}, "dollar_volume"), ({"adv50": float("nan")}, "dollar_volume"),
                         ({"bars_since_restart": 59}, "short"), ({"bars_since_restart": None}, "short"), ({"group": "shell"}, "shell")):
        assert E.cohort_reason(**{**ok, **change}) == want, change
    assert E.cohort_reason(False, 0.5, 0, 0, "shell") == "type" and E.cohort_reason(True, 0.5, 0, 0, "shell") == "price"


# ── the first healthy pullback ──────────────────────────────────────────────────────────────────────────────────
def test_the_hand_built_pullback():
    b = bars(after=4)
    assert first(b) == {"state": "signal", "i": SIG, "touch_i": DIP, "failing": []}
    assert first(b, end=SIG)["i"] == SIG
    before = first(b, end=DIP)
    assert before["state"] == "none_yet" and before["i"] is None and "green_close" in before["failing"]
    assert E.pullback_tests(*b, SIG, 9, 30) == dict.fromkeys(E.KELL_TESTS, True)


def _fails(b, only, i=SIG):
    s = E.series(b[3])
    got = first(b, end=i, cross_i=E.up_crosses(s, 30)[-1])
    assert got["state"] == "none_yet" and got["failing"] == [only], got


def test_NEGATIVE_no_touch():
    b = bars()
    b[2][DIP] = b[2][SIG] = b[3][DIP] * 1.05
    got = first(b)
    assert got["state"] == "none_yet" and got["failing"] == ["touch", "real_dip"]


def test_NEGATIVE_a_red_signal_bar():
    b = bars()
    b[0][SIG] = b[3][SIG] * 1.001
    _fails(b, "green_close")
    b[0][SIG] = b[3][SIG]                                       # open = close is not green
    _fails(b, "green_close")


def test_NEGATIVE_heavy_volume():
    b = bars()
    b[4][DIP:] = 2e6
    _fails(b, "light_volume")
    b[4][:] = 1e6                                               # equal is not lighter
    _fails(b, "light_volume")


def test_NEGATIVE_one_falling_fast_ema_day():
    b = bars()
    j = SIG - 6
    ema = E.series(b[3])["ema9"]
    b[3][j] = ema[j - 1] * 0.999                                # one close just under the line: the EMA9 dips that day
    assert E.series(b[3])["ema9"][j] < ema[j - 1]
    _fails(b, "fast_rising")


def test_NEGATIVE_sma50_over_the_slow_ema():
    b = bars(start=[200.0 - 1.4 * i for i in range(80)])        # the averages still carry the old high prices
    s = E.series(b[3])
    assert s["ema9"][SIG] > s["ema30"][SIG] and s["sma50"][SIG] > s["ema30"][SIG]
    assert E.pullback_tests(*b, SIG, 9, 30) == {**dict.fromkeys(E.KELL_TESTS, True), "stack": False}


def test_NEGATIVE_too_few_closes_over_the_fast_ema():
    b = [np.array([100.0 - 0.3 * i for i in range(100)])] * 4 + [np.full(100, 1e6)]
    got = E.pullback_tests(*b, 99, 9, 30)
    assert got["closes_above"] is False and got["fast_rising"] is False and got["stack"] is False


def test_NEGATIVE_a_window_that_holds_the_cross_bar():
    b = bars()
    for late in (SIG - 2, SIG - 1):
        got = first(b, end=SIG, cross_i=late)
        assert got["state"] == "none_yet" and "after_cross" in got["failing"], late
    assert first(b, cross_i=SIG - 3)["state"] == "signal"       # three sessions after the cross is enough


def test_NEGATIVE_a_dip_only_against_the_bars_own_high():
    b = bars()
    prior = b[1][CROSS:DIP].max()
    b[3][DIP] = prior * 0.996
    b[1][DIP] = b[3][DIP] * 1.02                                # 2% under its own high, 0.4% under the high before it
    b[0][DIP], b[2][DIP] = b[3][DIP], E.series(b[3])["ema9"][DIP]
    b[3][SIG] = b[3][DIP] * 1.002
    b[0][SIG], b[1][SIG], b[2][SIG] = b[3][DIP], b[3][SIG] * 1.001, b[3][DIP] * 0.9995
    _fails(b, "real_dip")
    b[3][DIP] = prior * 0.995                                   # exactly 0.5% is a real dip
    b[1][DIP] = b[3][DIP] * 1.02
    b[0][DIP] = b[3][DIP]
    assert first(b)["state"] == "signal" and first(b)["touch_i"] == DIP


def test_NEGATIVE_the_cross_is_lost_first():
    b = [np.concatenate([x[:95], [y] * 15]) for x, y in zip(bars(), (88.0, 88.5, 87.5, 88.0, 1e6))]
    got = first(b)
    s = E.series(b[3])
    assert got["state"] == "cross_lost" and s["ema9"][got["i"]] <= s["ema30"][got["i"]]
    assert all(s["ema9"][k] > s["ema30"][k] for k in range(CROSS, got["i"]))


@pytest.mark.parametrize("col", range(5))
def test_NEGATIVE_a_missing_price_or_volume_is_unknown(col):
    b = bars()
    b[col][95] = float("nan")
    got = first(b)
    assert got == {"state": "unknown", "i": 95, "touch_i": None, "failing": []}
    assert first(b, end=94)["state"] == "none_yet"              # known until then


def test_NEGATIVE_a_missing_volume_before_the_cross_leaves_the_signal_unknown():
    b = bars()
    b[4][70] = float("nan")
    assert E.pullback_tests(*b, SIG, 9, 30)["light_volume"] is None
    assert first(b)["state"] == "unknown" and first(b)["i"] == SIG
    b = bars()
    b[1][CROSS] = float("nan")                                  # the high the dip is measured from
    assert first(b)["state"] == "unknown"


def test_NEGATIVE_a_restart_is_unknown():
    b = bars(after=3)
    assert first(b, end=DIP + 50)["state"] == "signal"          # found before the bars run out
    assert first([x[:DIP] for x in b], end=DIP + 50) == {"state": "unknown", "i": None, "touch_i": None, "failing": []}
    for x in b[:4]:
        x[95:] *= 6
    assert first(b)["state"] == "unknown" and first(b)["i"] == 95


def test_NEGATIVE_first_pullback_refuses_a_bad_start():
    b = bars()
    for kw in ({"cross_i": 70}, {"cross_i": CROSS, "end": CROSS - 1}, {"cross_i": len(b[3])}):
        with pytest.raises(ValueError):
            first(b, **kw)
    assert first(b, end=CROSS)["state"] == "none_yet"


def _second_writing(b, s, u, end):
    """§3.2 written again, flat, with numpy only."""
    o, h, lo, c, v = b
    arr = lambda k: np.array([np.nan if x is None else x for x in s[k]])                         # noqa: E731
    f, w, m = arr("ema9"), arr("ema30"), arr("sma50")
    for k in range(u + 1, end + 1):
        if f[k] <= w[k]:
            return "cross_lost", k, None
        d = np.diff(f[k - 10:k + 1])
        near = [j for j in (k, k - 1, k - 2) if lo[j] <= 1.01 * f[j] or lo[j] <= 1.01 * w[j]]
        dips = [j for j in near if j > u and c[j] <= 0.995 * h[u:j].max()]
        if (k >= u + 3 and w[k] > m[k] and (c[k - 14:k + 1] > f[k - 14:k + 1]).sum() >= 10 and (d >= 0).all() and (d > 0).any()
                and dips and c[k] > o[k] and c[k] > f[k] and v[k - 2:k + 1].mean() < v[k - 50:k].mean()):
            return "signal", k, dips[0]
    return "none_yet", None, None


def test_first_pullback_agrees_with_a_second_writing_of_the_rule():
    states = {}
    for seed in range(120):
        b = walk(seed, vol=(0.005, 0.01, 0.02)[seed % 3])
        s = E.series(b[3])
        for u in E.up_crosses(s, 30):
            got = E.first_pullback(*b, s, 30, u, s["n"] - 1)
            assert (got["state"], got["i"], got["touch_i"]) == _second_writing(b, s, u, s["n"] - 1), (seed, u)
            states[got["state"]] = states.get(got["state"], 0) + 1
    assert min(states.get(k, 0) for k in ("signal", "none_yet", "cross_lost")) >= 20


def test_need_picks_the_tests_of_a_side_row():
    b = bars()
    b[4][DIP:] = 2e6
    assert first(b)["state"] == "none_yet"
    assert first(b, need=tuple(t for t in E.PULLBACK_TESTS if t != "light_volume"))["i"] == SIG
    kell = first(bars(), need=E.KELL_TESTS)
    assert kell["state"] == "signal" and kell["i"] <= SIG


# ── no lookahead ────────────────────────────────────────────────────────────────────────────────────────────────
def _read_at(b, t):
    """Everything the engine says at the close of bar t."""
    idx = list(range(len(b[3])))
    s = E.series(b[3])
    ups = {k: [u for u in E.up_crosses(s, k) if u <= t] for k in (30, 21)}
    out = {"ups": ups, "lines": {k: v[t] for k, v in s.items() if k != "n"}, "facts": E.facts(s, b[3], t, 30, 1.0, 2.0),
           "tests": E.pullback_tests(*b, t, 9, 30), "runs": [a for a, _ in E.clean_runs(idx, b[3]) if a <= t]}
    out["pullbacks"] = [E.first_pullback(*b, s, 30, u, t) for u in ups[30]]
    out["arms"] = [E.arms(E.facts(s, b[3], u, 30, 1.0, 2.0), p, CUTS) for u, p in zip(ups[30], out["pullbacks"])]
    return out


def test_NEGATIVE_bars_after_t_never_change_the_read_at_t():
    crosses = signals = 0
    for seed in range(12):
        b = walk(seed, vol=0.008)
        rng = np.random.default_rng(1000 + seed)
        for t in list(range(70, 260, 17)) + [SIG]:
            cut = [x[:t + 1] for x in b]
            tail = rng.uniform(0.01, 500, (5, 40))              # wild bars: jumps, new highs, crosses
            wild = [np.concatenate([x, y]) for x, y in zip(cut, tail)]
            holes = [np.concatenate([x, np.full(9, np.nan)]) for x in cut]
            want = _read_at(cut, t)
            assert _read_at(b, t) == want and _read_at(wild, t) == want and _read_at(holes, t) == want
            crosses += len(want["ups"][30])
            signals += sum(p["state"] == "signal" for p in want["pullbacks"])
    assert crosses > 100 and signals > 20


# ── arms ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _facts(**kw):
    base = {"pair": "x930", "ema": {}, "slope": {9: 0.6, 21: 0.1, 30: 0.1, 50: 0.1}, "both_rising": True, "all_rising": True,
            "spread_pct": 0.5, "spread_back_pct": 0.9, "spread_state": "narrowing", "macd_line": 0.1, "macd_state": "above",
            "ret21": 3.0, "vs_qqq": 1.0, "vs_industry": 1.0}
    return {**base, **kw}


SIGNALLED, WAITING = {"state": "signal"}, {"state": "none_yet"}


def test_every_arm_true_when_every_input_holds():
    got = E.arms(_facts(), SIGNALLED, CUTS)
    assert set(got) == set(E.ARMS) - {"x921"} and set(got.values()) == {True}
    assert E.arms(_facts(pair="x921"), SIGNALLED, CUTS) == {"x921": True}
    assert set(E.filters(_facts(pair="x921"), CUTS)) == set(E.FILTERS)


@pytest.mark.parametrize("change, arm", [
    ({"both_rising": False}, "rise"), ({"slope": {9: 0.19}}, "fast"), ({"macd_state": "not_above"}, "macd"),
    ({"vs_qqq": 0.0}, "rs_qqq"), ({"vs_industry": -0.1}, "rs_sector")])
def test_NEGATIVE_one_failing_filter_fails_full(change, arm):
    got = E.arms(_facts(**change), SIGNALLED, CUTS)
    assert got[arm] is False and got["full"] is False and got["full_pb"] is False and got["x930"] is True


def test_cuts_are_inclusive_and_tight_needs_both_legs():
    assert E.arms(_facts(slope={9: 0.2}, spread_pct=1.0), WAITING, CUTS)["fast"] is True
    assert E.arms(_facts(spread_pct=1.0), WAITING, CUTS)["tight"] is True
    assert E.arms(_facts(spread_pct=1.01), WAITING, CUTS)["tight"] is False
    for state in ("widening", "same"):
        assert E.arms(_facts(spread_state=state), WAITING, CUTS)["tight"] is False
    got = E.arms(_facts(all_rising=False), WAITING, CUTS)
    assert got["tight"] is True and got["all3"] is False and got["tight_all3"] is False


def test_NEGATIVE_no_industry_is_none_never_false():
    got = E.arms(_facts(vs_industry=None), SIGNALLED, CUTS)
    assert got["rs_sector"] is None and got["full"] is None and got["full_pb"] is None
    assert got["rise"] is True and got["pb"] is True and got["tight_all3"] is True
    also_fails = E.arms(_facts(vs_industry=None, macd_state="not_above"), WAITING, CUTS)
    assert also_fails["macd"] is False and also_fails["full"] is None and also_fails["full_pb"] is None


def test_NEGATIVE_cuts_or_pullback_not_read_is_none():
    for cuts in (None, {}, {"x921": CUTS["x921"]}):
        got = E.arms(_facts(), SIGNALLED, cuts)
        assert got["fast"] is None and got["tight"] is None and got["full"] is None and got["rise"] is True
    for pb in (None, {"state": "unknown"}):
        got = E.arms(_facts(), pb, CUTS)
        assert got["pb"] is None and got["full"] is True and got["full_pb"] is None
    for state in ("none_yet", "cross_lost"):
        got = E.arms(_facts(), {"state": state}, CUTS)
        assert got["pb"] is False and got["full_pb"] is False


# ── closure ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_fresh_python_imports_the_engine_without_any_app_or_provider_module():
    code = ("import sys, json; import short_term_cross.engine, short_term_cross.groups_build; "
            "print(json.dumps(sorted({m.split('.')[0] for m in sys.modules})))")
    r = subprocess.run([sys.executable, "-B", "-c", code], cwd=BACKEND, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-400:]
    loaded = set(json.loads(r.stdout))
    assert "short_term_cross" in loaded
    assert not loaded & {"fastapi", "yfinance", "pymongo", "requests", "setups", "sepa", "push", "trading"}
    app = {p.name for p in BACKEND.iterdir() if p.is_dir()} | {p.stem for p in BACKEND.glob("*.py")}
    assert loaded & app == {"short_term_cross"}


def _imports(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    return names | {f"{'.' * n.level}{n.module or ''}" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}


def test_the_pure_files_import_only_what_they_may():
    assert _imports(PKG / "engine.py") == {"__future__", "typing", "numpy", "."}
    assert _imports(PKG / "vendor.py") == {"__future__", "typing", "math", "statistics", "pandas"}
    assert _imports(PKG / "groups_build.py") == {"__future__", "argparse", "json", "sys", "pathlib"}
    assert _imports(PKG / "__init__.py") == set()


# ── groups.json ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_groups_json_shape_and_counts():
    text = (PKG / "groups.json").read_text(encoding="utf-8")
    groups = json.loads(text)
    assert text == GB.text_of(groups)
    assert len(groups) == 8509 and sum(g == "shell" for g in groups.values()) == 922
    assert all(g == "shell" or re.fullmatch(r"\d\d", g) for g in groups.values())
    assert all(s == s.strip().upper() for s in groups) and GB.SHELL == E.SHELL
    assert groups["AAPL"] == "35" and groups["AMD"] == "36"


def test_groups_json_equals_a_rebuild_from_the_saved_files():
    src = RESEARCH / "2026-12-16_insider_buys/cache/massive/sic"
    if not src.exists():
        pytest.skip("the insider study cache is not on this machine")
    assert GB.main(["--sic-dir", str(src), "--check"]) == 0


def test_groups_build_on_small_folders(tmp_path):
    src, out = tmp_path / "sic", tmp_path / "groups.json"
    src.mkdir()
    for name, sic in (("ZZA", "2834"), ("ZZB", "6770"), ("ZZC", None), ("BRK.B", "0100")):
        (src / f"{name}.json").write_text(json.dumps({"sic": sic}))
    assert GB.main(["--sic-dir", str(src), "--out", str(out)]) == 0
    assert json.loads(out.read_text()) == {"BRK.B": "01", "ZZA": "28", "ZZB": "shell"}
    assert GB.main(["--sic-dir", str(src), "--out", str(out), "--check"]) == 0
    out.write_text("{}\n")
    assert GB.main(["--sic-dir", str(src), "--out", str(out), "--check"]) == 1 and out.read_text() == "{}\n"


def test_NEGATIVE_groups_build_refuses_bad_input(tmp_path):
    with pytest.raises(FileNotFoundError):
        GB.build(tmp_path)
    for bad in ("283", "28AB", 2834, "28345"):
        with pytest.raises(ValueError):
            GB.group_of(bad)


# ── the served fixture (spec §3.9) ──────────────────────────────────────────────────────────────────────────────
BANNER = "Research. Not measured yet. Being on this list says nothing about what the price will do."
AS_OF, WINDOW = date(2026, 12, 29), V.CROSS_WINDOW_SESSIONS
PAYLOAD_KEYS = ["status", "key", "label", "as_of", "expected_as_of", "built_at", "banner", "params", "counts", "measured", "rows"]
ROW_KEYS = ["symbol", "name", "industry", "close", "adv50", "adr20", "crosses", "at_cross", "pullback", "arms", "aggressive"]
AT_CROSS_KEYS = ["pair", "ema", "slope", "both_rising", "all_rising", "spread_pct", "spread_back_pct", "spread_state",
                 "macd_line", "macd_state", "vs_qqq", "vs_industry"]


def _sessions(n):
    out, d = [], AS_OF
    while len(out) < n:
        if d.weekday() < 5 and d not in (date(2026, 11, 26), date(2026, 12, 25)):
            out.append(d.isoformat())
        d -= timedelta(days=1)
    return out                                                  # newest first: index = sessions ago


def _row(symbol, name, industry, b, cuts, *, qqq=1.0, med=2.0):
    o, h, lo, c, v = b
    s, last, days = E.series(c), len(c) - 1, _sessions(80)
    stamp = lambda i: {"date": days[last - i], "ago": last - i}                                  # noqa: E731
    standing = {}
    for pair, slow in E.PAIRS.items():
        ups = E.up_crosses(s, slow)
        standing[pair] = ups[-1] if ups and s["ema9"][last] > s[f"ema{slow}"][last] else None
    pull = {"state": "unknown", "i": None, "touch_i": None, "failing": []}
    if standing["x930"] is not None:
        pull = E.first_pullback(*b, s, 30, standing["x930"], last)
    fresh = lambda i: i is not None and last - i < WINDOW                                       # noqa: E731
    shown = {"x930": standing["x930"] if fresh(standing["x930"]) or (pull["state"] == "signal" and fresh(pull["i"])) else None,
             "x921": standing["x921"] if fresh(standing["x921"]) else None}
    pair = "x930" if shown["x930"] is not None else "x921"
    read = {p: E.facts(s, c, i, E.PAIRS[p], qqq, med if industry else None) for p, i in shown.items() if i is not None}
    held = {k: x for p in read for k, x in E.arms(read[p], pull if p == "x930" else None, cuts).items()}
    at = {k: read[pair][k] for k in AT_CROSS_KEYS}
    at.update({k: {str(n): x for n, x in at[k].items()} for k in ("ema", "slope")})
    if pair == "x921":
        pull = {"state": "unknown", "i": None, "touch_i": None, "failing": []}
    return {"symbol": symbol, "name": name, "industry": industry, "close": float(c[last]),
            "adv50": float((c * v)[-50:].mean()), "adr20": V.adr_pct(h, lo),
            "crosses": {p: None if i is None else stamp(i) for p, i in shown.items()}, "at_cross": at,
            "pullback": {"state": pull["state"], **({"date": None, "ago": None} if pull["i"] is None else stamp(pull["i"])),
                         "failing": pull["failing"]},
            "arms": [a for a in E.ARMS if held.get(a) is True], "aggressive": E.filters(read[pair], cuts)["fast"]}


def served_fixture() -> dict:
    """Synthetic names only. The rows come out of the engine, so the shape and the words are the real ones."""
    def payload(status, cuts=None, rows=(), counts=None):
        served = status == "ready"
        out = dict.fromkeys(PAYLOAD_KEYS)
        out.update(status=status, key="short_term_cross", label="✂️ Short-Term Cross", expected_as_of=AS_OF.isoformat(),
                   banner=BANNER, counts=counts, rows=list(rows),
                   params={"fast": E.CROSS_FAST, "slow": E.CROSS_SLOW, "slow_alt": E.CROSS_SLOW_ALT, "k": E.K,
                           "rs_sessions": E.RS_SESSIONS, "window": WINDOW, "cuts": cuts})
        if served:
            out.update(as_of=AS_OF.isoformat(), built_at="2026-12-29T16:20:00-05:00")
        return out

    def rows(cuts):
        cut = lambda b, i: [x[:i + 1] for x in b]                                                # noqa: E731
        slow_rise = [np.concatenate([x[:80], x[79] * np.cumprod(np.full(9, 1.0025))]) for x in bars()[:4]] + [np.full(89, 1e5)]
        got = [_row("ZZTA", "Synthetic Alpha", "28", cut(bars(), CROSS + 1), cuts),
               _row("ZZTB", "Synthetic Bravo", "73", cut(bars(), CROSS - 1), cuts, qqq=None),
               _row("ZZTC", None, None, cut(bars(), CROSS + 3), cuts),
               _row("ZZTD", "Synthetic Delta", "36", bars(after=2), cuts, qqq=5.0),
               _row("ZZTE", "Synthetic Echo", "28", slow_rise, cuts, med=-3.0)]
        ago = lambda r: min(x["ago"] for x in r["crosses"].values() if x)                       # noqa: E731
        return sorted(got, key=lambda r: (ago(r), -r["at_cross"]["slope"]["9"], r["symbol"]))

    counts = {"scanned": 40, "listed": 5, "x930": 4, "x921": 4, "pullback": 1, "no_industry": 1, "restarted": 1,
              "dropped": {"type": 6, "price": 2, "dollar_volume": 9, "short": 1, "shell": 3, "no_bars": 1, "stale": 2,
                          "split_unreadable": 1}}
    return {"ready": payload("ready", None, rows(None), counts), "ready_with_cuts": payload("ready", CUTS, rows(CUTS), counts),
            "building": payload("building"), "error": payload("error"), "off": {"status": "off"}}


def _same(a, b, where="$"):
    if isinstance(a, dict):
        assert isinstance(b, dict) and list(a) == list(b), where
        for k in a:
            _same(a[k], b[k], f"{where}.{k}")
    elif isinstance(a, list):
        assert isinstance(b, list) and len(a) == len(b), where
        for i, (x, y) in enumerate(zip(a, b)):
            _same(x, y, f"{where}[{i}]")
    elif isinstance(a, float) and isinstance(b, float):
        assert a == pytest.approx(b, rel=1e-9, abs=1e-12), where
    else:
        assert type(a) is type(b) and a == b, where


def test_the_served_fixture_is_what_the_engine_says():
    _same(json.loads(json.dumps(served_fixture())), json.loads(FIXTURE.read_text(encoding="utf-8")))


def test_the_served_fixture_covers_the_cases_the_view_must_show():
    fx = json.loads(FIXTURE.read_text(encoding="utf-8"),
                    parse_constant=lambda x: pytest.fail(f"{x} in the served fixture"))
    assert list(fx) == ["ready", "ready_with_cuts", "building", "error", "off"] and fx["off"] == {"status": "off"}
    for name in ("ready", "ready_with_cuts", "building", "error"):
        assert list(fx[name]) == PAYLOAD_KEYS and fx[name]["measured"] is None and fx[name]["banner"] == BANNER
    rows, cut = fx["ready"]["rows"], fx["ready_with_cuts"]["rows"]
    c = fx["ready"]["counts"]
    assert all(list(r) == ROW_KEYS and list(r["at_cross"]) == AT_CROSS_KEYS for r in rows + cut)
    assert c["listed"] == len(rows) and [c[p] for p in ("x930", "x921")] == [sum(r["crosses"][p] is not None for r in rows)
                                                                             for p in ("x930", "x921")]
    assert c["scanned"] >= c["listed"] + sum(c["dropped"].values()) and c["no_industry"] == sum(r["industry"] is None for r in rows)
    assert c["pullback"] == sum(r["pullback"]["state"] == "signal" for r in rows)
    by = {r["symbol"]: r for r in rows}
    assert {r["aggressive"] for r in rows} == {None} and {r["aggressive"] for r in cut} == {True, False}
    assert not any("fast" in r["arms"] or "tight" in r["arms"] or "full" in r["arms"] for r in rows)
    assert by["ZZTB"]["crosses"]["x930"] is None and by["ZZTB"]["arms"] == ["x921"] and by["ZZTB"]["at_cross"]["vs_qqq"] is None
    assert by["ZZTC"]["industry"] is None and by["ZZTC"]["at_cross"]["vs_industry"] is None and "rs_sector" not in by["ZZTC"]["arms"]
    assert by["ZZTD"]["pullback"]["state"] == "signal" and by["ZZTD"]["crosses"]["x930"]["ago"] > WINDOW
    assert any("full" in r["arms"] for r in cut) and all(re.fullmatch(r"ZZT[A-E]", r["symbol"]) for r in rows)


if __name__ == "__main__":
    if sys.argv[1:] != ["--record"]:
        sys.exit("use --record")
    FIXTURE.write_text(json.dumps(served_fixture(), indent=1, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    print(f"wrote {FIXTURE}")
