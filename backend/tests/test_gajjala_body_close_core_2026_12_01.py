"""🕯 Body-close trigger — the core (WP-A be-core, 2026-12-01): break_rule.py, the five break searches, entry_event,
_resolve_break's stamps, the 🌀 moving-top scan, the constants block and the wick-era plumbing's node half.

Ajay 2026-12-01: "For triggers Ineed the candle body to go over not the wick". Runs on the SHIPPED default
(GC.BREAK_ON = "body_close") — this file is in no wick-era list except ONE node (`test_wick_era_node_entry_sees_wick`,
listed in tests/wick_era/selftest.txt). Pure: no Mongo, no network, no clock. Fixtures: tests/fixtures/gajjala/
detector_frames.py (binary-exact prices; TICK = 1/64).
"""
from __future__ import annotations

import ast
import copy
import inspect
import random
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

from chart_maps.gajjala import audited_rules as AUD
from chart_maps.gajjala import break_rule as BR
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import detectors as D
from supply_demand.timeframes import resample_ohlcv
from tests.fixtures.gajjala import detector_frames as FX

BACKEND = Path(__file__).resolve().parents[1]
TICK = 0.015625
BREAK_KEYS = (BR.STAMP_KEY, BR.CLOSE_KEY)


# ── frame helpers ─────────────────────────────────────────────────────────────────────────────────────────────────
def _bar(F, k: int, bar: tuple):
    """F with frame bar k replaced by bar = (o, h, l, c, v)."""
    G = copy.deepcopy(F)
    for name, val in zip(("o", "h", "l", "c", "v"), bar):
        getattr(G, name)[k] = val
    G.df = pd.DataFrame({"high": G.h, "low": G.l})
    return G


def _app(F, *bars):
    """F with closed bars appended (the next stamps of its frame; EMAs carry the last value)."""
    G = copy.deepcopy(F)
    step = timedelta(minutes=15 if G.frame == "15m" else 5)
    for b in bars:
        t = (datetime.strptime(G.t[-1], "%Y-%m-%d %H:%M") + step).strftime("%Y-%m-%d %H:%M")
        for name, val in zip(("o", "h", "l", "c", "v"), b):
            getattr(G, name).append(val)
        G.t.append(t)
        G.session.append(G.session[-1])
        G.ema9.append(G.ema9[-1])
        G.ema21.append(G.ema21[-1])
    G.today = range(G.today.start, len(G.c))
    G.df = pd.DataFrame({"high": G.h, "low": G.l})
    return G


def _last_bar(F) -> tuple:
    k = len(F.c) - 1
    return (F.o[k], F.h[k], F.l[k], F.c[k], F.v[k])


def _rs_read(k3_binding=True):
    def fn(F, last=None):
        return D.reversal_squeeze(F, float_read=FX.float_read(5_000_000), last=last, k3_binding=k3_binding)
    return fn


# every setup: (id, read fn, the frame whose LAST bar is the fixture's own entry bar, the state that entry reads)
CASES = [
    ("bull_flag", D.bull_flag, lambda: FX.bf_aplus(), "aplus"),
    ("kiss_fly", D.kiss_fly, lambda: FX.kf_frame(), "aplus"),
    ("near_kiss", D.kiss_fly, lambda: FX.kf_near_kiss(), "partial"),
    ("fade_5m", D.fade_on, lambda: FX.hf_frame(tf="5m"), "aplus"),
    ("fade_15m", D.fade_on, lambda: FX.hf_frame(tf="15m"), "aplus"),
    ("vcp", D.intraday_vcp, lambda: FX.vcp_frame(), "aplus"),
    ("squeeze", _rs_read(), lambda: FX.rs_frame(), "aplus"),
    ("squeeze_k3s", _rs_read(k3_binding=False), lambda: FX.rs_frame(), "aplus"),
]
IDS = [c[0] for c in CASES]


def _levels(fn, F) -> tuple:
    """(trigger, stop, entry bar index) of the fixture's own read — the same in both modes on these fixtures."""
    with BR.using(BR.WICK):
        r = fn(F)
    assert r["broke"] is True, r
    return r["trigger"], r["stop"], list(F.t).index(r["entry_bar_t"])


# ── per setup: wick over / close under, close == trigger, close above ────────────────────────────────────────────
@pytest.mark.parametrize("name,fn,mk,want", CASES, ids=IDS)
def test_NEGATIVE_a_wick_over_the_trigger_that_closes_under_is_not_a_break(name, fn, mk, want):
    F0 = mk()
    trig, stop, j = _levels(fn, F0)
    o, h, lo, _c, v = _last_bar(F0)
    F = _bar(F0, j, (o, h, lo, trig - TICK, v))
    r = fn(F)
    assert r["broke"] is False and r["entry_bar_t"] != F.t[j], (name, r["state"], r["reason"])
    assert r["state"] not in ("aplus", "triggered", "stopped")
    assert BR.CLOSE_KEY not in r and r[BR.STAMP_KEY] == BR.BODY
    with BR.using(BR.WICK):                                      # the positive control: the old rule broke on it
        w = fn(F)
    assert w["broke"] is True and w["entry_bar_t"] == F.t[j] and not set(BREAK_KEYS) & set(w)


@pytest.mark.parametrize("name,fn,mk,want", CASES, ids=IDS)
def test_NEGATIVE_a_close_exactly_at_the_trigger_is_not_a_break(name, fn, mk, want):
    F0 = mk()
    trig, stop, j = _levels(fn, F0)
    o, h, lo, _c, v = _last_bar(F0)
    r = fn(_bar(F0, j, (o, h, lo, trig, v)))
    assert r["broke"] is False and BR.CLOSE_KEY not in r and r["state"] not in ("aplus", "triggered", "stopped")


@pytest.mark.parametrize("name,fn,mk,want", CASES, ids=IDS)
def test_a_close_above_the_trigger_is_the_break_stamped_with_its_close(name, fn, mk, want):
    F = mk()
    trig, stop, j = _levels(fn, F)
    assert F.c[j] > trig and F.l[j] >= stop                        # the fixture entry bar closes above, holds the stop
    r = fn(F)
    assert (r["state"], r["broke"], r["entry_bar_t"]) == (want, True, F.t[j])
    assert r[BR.STAMP_KEY] == BR.BODY and r[BR.CLOSE_KEY] == F.c[j]
    assert (r["trigger"], r["stop"]) == (trig, stop)
    with BR.using(BR.WICK):
        w = fn(F)
    assert {k: v for k, v in r.items() if k not in BREAK_KEYS} == w   # the same read, plus the two stamps only
    c = F.c[j]
    r2 = fn(_app(F, (c, c + TICK, c - TICK, c, 50_000)))
    assert r2["state"] == ("partial" if want == "partial" else "triggered") and r2["bars_since_entry"] == 1
    assert (r2["entry_bar_t"], r2[BR.CLOSE_KEY], r2["trigger"], r2["stop"]) == (F.t[j], c, trig, stop)


# ── the entry bar traded under the stop ──────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("name,fn,mk,want", CASES, ids=IDS)
def test_NEGATIVE_an_entry_bar_under_the_stop_that_closes_above_is_invalid(name, fn, mk, want):
    F0 = mk()
    trig, stop, j = _levels(fn, F0)
    o, h, _lo, c, v = _last_bar(F0)
    F = _bar(F0, j, (o, h, stop - TICK, c, v))
    r = fn(F)
    assert r["state"] == "invalid" and r["broke"] is False and BR.CLOSE_KEY not in r, (name, r)
    assert r["reason"] == BR.word("stop_first_reason")
    assert r["reason"] != "stopped before the break — the entry bar traded under the stop first"


@pytest.mark.parametrize("name,fn,mk,want", CASES, ids=IDS)
def test_break_bar_under_stop_valid_flip_makes_it_a_break(monkeypatch, name, fn, mk, want):
    monkeypatch.setattr(GC, "BREAK_BAR_UNDER_STOP", "valid")
    F0 = mk()
    trig, stop, j = _levels(fn, F0)
    o, h, _lo, c, v = _last_bar(F0)
    r = fn(_bar(F0, j, (o, h, stop - TICK, c, v)))
    assert r["broke"] is True and r["state"] == want and r[BR.CLOSE_KEY] == c


# ── a red bar that opens above and closes below ──────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("name,fn,mk,want", CASES, ids=IDS)
def test_NEGATIVE_a_red_bar_opening_above_and_closing_under_is_not_a_break(name, fn, mk, want):
    F0 = mk()
    trig, stop, j = _levels(fn, F0)
    _o, h, lo, _c, v = _last_bar(F0)
    red = (trig + 2 * TICK, h, lo, trig - TICK, v)
    assert red[0] <= h and red[3] >= lo
    r = fn(_bar(F0, j, red))
    assert r["broke"] is False and BR.CLOSE_KEY not in r


@pytest.mark.parametrize("name,fn,mk,want", CASES, ids=IDS)
def test_break_body_top_flip_reads_the_top_of_the_body(monkeypatch, name, fn, mk, want):
    monkeypatch.setattr(GC, "BREAK_BODY", "body_top")
    F0 = mk()
    trig, stop, j = _levels(fn, F0)
    _o, h, lo, _c, v = _last_bar(F0)
    red = (trig + 2 * TICK, h, lo, trig - TICK, v)
    r = fn(_bar(F0, j, red))
    assert r["broke"] is True and r["entry_bar_t"] == F0.t[j] and r[BR.CLOSE_KEY] == red[3]


# ── a failed wick continues the structure (reading "A") ──────────────────────────────────────────────────────────
BF_W = (10.875, 11.0, 10.84375, 10.9, 80_000)            # wicks over P2's high 10.96875, closes under it
BF_E2 = (10.9, 11.25, 10.875, 11.2, 250_000)             # closes over the wick bar's high


def test_bull_flag_a_wick_bar_joins_the_pullback_and_sets_the_next_trigger_and_stop():
    F = FX.frame(FX.bf_bars(entry=BF_W, after=[BF_E2]))
    r = D.bull_flag(F)
    assert r["state"] == "aplus" and r["entry_bar_t"] == F.t[-1]
    assert (r["trigger"], r["stop"]) == (BF_W[1], BF_W[2])
    assert r["base"]["bars"] == 3 and r["base"]["to_t"] == F.t[-2]
    k4 = next(c for c in r["criteria"] if c["key"] == "k4")
    assert k4["ok"] is True and k4["value"] == "3 bars"
    with BR.using(BR.WICK):
        w = D.bull_flag(F)
    assert w["entry_bar_t"] == F.t[-2] and w["trigger"] == FX.P2[1]          # the old rule broke on the wick


def test_NEGATIVE_bull_flag_a_wick_bar_over_the_k3_volume_cap_is_never_aplus():
    heavy = BF_W[:4] + (200_000,)                         # cap = 0.5 × mean(200k, 300k) = 125k
    r = D.bull_flag(FX.frame(FX.bf_bars(entry=heavy, after=[BF_E2])))
    assert r["state"] != "aplus" and "k3_vol" in r["missed"]


def test_fade_a_wick_bar_joins_the_base_and_the_base_high_rises():
    W = (10.84375, 11.125, 10.84375, 10.90, 50_000)
    E2 = (10.9, 11.25, 10.875, 11.2, 250_000)
    for tf in ("5m", "15m"):
        F = FX.hf_frame(entry=W, after=[E2], tf=tf)
        r = D.fade_on(F)
        assert r["state"] == "aplus" and r["entry_bar_t"] == F.t[-1], (tf, r["reason"], r["missed"])
        assert (r["trigger"], r["stop"]) == (W[1], W[2]) and r["base"]["bars"] == len(FX.HF_BASE) + 1


def test_squeeze_a_wick_bar_moves_the_top_and_the_base_starts_over():
    W = (6.125, 6.5, 6.125, 6.20, 60_000)
    B = (6.25, 6.3, 6.2, 6.25, 50_000)
    E2 = (6.25, 6.75, 6.25, 6.7, 400_000)
    F = FX.rs_frame(entry=W, after=[B, E2])
    r = _rs_read()(F)
    assert r["state"] == "aplus" and r["entry_bar_t"] == F.t[-1], (r["reason"], r["missed"])
    assert (r["trigger"], r["stop"]) == (W[1], B[2]) and r["base"]["bars"] == 1
    assert r["leg"]["e_t"] == F.t[-3]                                     # the top bar is the wick bar


# ── 🌀 the real moving-top scan ───────────────────────────────────────────────────────────────────────────────────
def _vcp_cycles_at_95202547(F, e: int, last: int) -> tuple:
    """FROZEN COPY of detectors._vcp_cycles at the worktree tip 95202547 (the wick rule) — never edit."""
    from supply_demand.price_zones import _local_extrema
    w = GC.VCP_PIVOT_WINDOW
    highs, lows = _local_extrema(D._swing_df(F, e, last), w)
    highs = [e + i for i in highs]
    lows = [e + i for i in lows]
    first_low = lows[0] if lows else None
    top_to = (first_low - 1) if first_low is not None else last
    cur = max(range(e, top_to + 1), key=lambda i: (F.h[i], -i))
    events = sorted([(i, 0) for i in highs if i > cur] + [(i, 1) for i in lows if i > cur])
    cycles, cur_low, pos, j = [], None, cur, None
    for i, kind in events:
        j = next((b for b in range(pos + 1, i + 1) if F.h[b] > F.h[cur]), None)
        if j is not None:
            break
        pos = i
        if kind == 1:
            if cur_low is None or F.l[i] < F.l[cur_low]:
                cur_low = i
        elif cur_low is not None:
            cycles.append((cur, cur_low))
            cur, cur_low = i, None
    if j is None:
        j = next((b for b in range(pos + 1, last + 1) if F.h[b] > F.h[cur]), None)
    return cycles, cur, j


VCP_W14 = (10.5625, 10.875, 10.0625, 10.70, 50_000)       # wicks over H2 10.75, closes under; L2 (13) is a pivot low
VCP_I = [VCP_W14, (10.70, 10.75, 10.3, 10.5, 40_000), (10.5, 10.6, 10.35, 10.55, 40_000),
         (10.55, 11.0, 10.5, 10.95, 150_000)]            # 15, 16 pull back; 17 closes over the wick bar's high


def _vcp_i():
    return FX.vcp_frame(entry=None, after=VCP_I)


def test_vcp_i_a_wick_over_the_top_after_a_pivot_low_opens_a_cycle_and_sets_the_trigger():
    F = _vcp_i()
    r = D.intraday_vcp(F)
    with BR.using(BR.WICK):
        w = D.intraday_vcp(F)
    assert r["state"] == "aplus" and r["entry_bar_t"] == F.t[-1], (r["reason"], r["missed"])
    assert r["cycles"] == w["cycles"] + 1 == 3
    assert r["trigger"] == VCP_W14[1] and w["trigger"] == FX.VCP_BARS[11][1]
    assert r["stop"] == VCP_I[1][2] and r[BR.CLOSE_KEY] == VCP_I[3][3]


def test_vcp_ii_a_wick_over_the_top_with_no_pivot_low_between_keeps_the_count_and_moves_the_trigger():
    rows = FX.VCP_BARS[:12] + [(10.625, 10.6875, 10.4, 10.45, 50_000), (10.45, 10.5, 10.3, 10.4, 45_000),
                               (10.4, 10.875, 10.25, 10.6, 50_000), (10.6, 10.7, 10.35, 10.5, 40_000),
                               (10.5, 10.6, 10.4, 10.55, 40_000), (10.55, 11.0, 10.5, 10.95, 150_000)]
    F = FX.vcp_frame(rows, entry=None)
    TI = FX.today_index
    e = TI(F, 3)
    cyc, cur, j = D._vcp_cycles(F, e, len(F.c) - 1)
    with BR.using(BR.WICK):
        wcyc, wcur, wj = D._vcp_cycles(F, e, len(F.c) - 1)
    assert len(cyc) == len(wcyc) == 1 and cur == TI(F, 14) and wcur == TI(F, 11)
    assert j == TI(F, 17) and wj == TI(F, 14)
    r = D.intraday_vcp(F)
    assert r["state"] == "aplus" and r["cycles"] == 2 and r["trigger"] == 10.875, (r["reason"], r["missed"])


def test_NEGATIVE_vcp_iii_a_wick_bar_that_is_itself_a_pivot_high_is_counted_once():
    from supply_demand.price_zones import _local_extrema
    F = _vcp_i()
    e, last = FX.today_index(F, 3), len(F.c) - 1
    highs, _lows = _local_extrema(D._swing_df(F, e, last), GC.VCP_PIVOT_WINDOW)
    assert FX.today_index(F, 14) - e in highs                       # the wick bar IS a confirmed pivot high
    cyc, cur, _j = D._vcp_cycles(F, e, last)
    assert len(cyc) == 2 and cur == FX.today_index(F, 14)            # one new cycle, not two
    assert len(set(cyc)) == len(cyc)


VCP_AFTER = [(10.95, 11.1, 10.9, 11.05, 60_000), (11.05, 11.2, 10.4, 10.5, 60_000), (10.5, 10.6, 10.2, 10.3, 60_000),
             (10.3, 11.5, 10.25, 11.4, 60_000)]


def test_vcp_iv_as_of_walk_cycles_rise_then_freeze_from_the_body_break():
    """Every prefix `last = k`. Before the break the count never falls on a frame whose pivot low is confirmed before
    the wick prints; from the body-break bar on cycles, H_n (the trigger), L_n (the stop) and the base never move (C8)."""
    pre = [(10.25, 10.3, 9.95, 10.1, 40_000), (10.1, 10.2, 10.0, 10.15, 40_000)]     # 14, 15: confirm L2 (13) first
    W = (10.15, 10.875, 10.1, 10.70, 50_000)                                          # 16 wick over H2
    rows = FX.VCP_BARS + pre + [W, (10.70, 10.75, 10.3, 10.5, 40_000), (10.5, 10.6, 10.35, 10.55, 40_000),
                                (10.55, 11.0, 10.5, 10.95, 150_000)]
    F = FX.vcp_frame(rows, entry=None, after=[(10.95, 11.1, 10.9, 11.05, 60_000), (11.05, 11.2, 10.95, 11.0, 60_000),
                                              (11.0, 11.1, 10.9, 11.05, 60_000)])
    jb = FX.today_index(F, 19)
    seen, frozen = [], None
    for k in range(FX.today_index(F, 6), len(F.c)):
        r = D.intraday_vcp(F, last=k)
        if k < jb:
            assert r["broke"] is False
            if r["cycles"] is not None:
                assert not seen or r["cycles"] >= seen[-1], (k, seen, r["cycles"])
                seen.append(r["cycles"])
            continue
        lv = (r["cycles"], r["trigger"], r["stop"], r["entry_bar_t"], r["base"], r.get(BR.CLOSE_KEY))
        frozen = frozen or lv
        assert lv == frozen, (k, lv, frozen)
    assert frozen[0] == 3 and frozen[1] == W[1] and frozen[3] == F.t[jb]
    assert seen and seen[-1] == 3


def test_vcp_iv_pivot_lag_a_wick_before_the_pivot_low_confirms_reads_the_completed_cycles_only():
    """PINNED AS BUILT (reported to the main session): when the wick prints before the pullback low between is a
    CONFIRMED pivot (VCP_PIVOT_WINDOW bars later), the as-of read at the wick bar is "no pullback yet — still making new
    highs" with `cycles` = the COMPLETED cycles (spec §3.3: `r["cycles"] = len(cycles)`), one less than the bar before;
    the next bar confirms the low and the count is back, one higher. The trigger never moves down."""
    F = _vcp_i()
    k13, k14, k15 = (FX.today_index(F, x) for x in (13, 14, 15))
    reads = [D.intraday_vcp(F, last=k) for k in (k13, k14, k15)]
    assert [r["cycles"] for r in reads] == [2, 1, 3]
    assert reads[1]["reason"] == "no pullback yet — still making new highs" and reads[1]["state"] == "forming"
    assert reads[0]["trigger"] < reads[1]["trigger"] == reads[2]["trigger"]


def _vcp_fixture_frames():
    out = [FX.vcp_frame(), FX.vcp_frame(after=VCP_AFTER), _vcp_i(), FX.vcp_frame(entry=None),
           FX.vcp_frame(FX.vcp_replace(r13=(10.1875, 10.25, 9.5, 10.125, 40_000))),
           FX.vcp_frame(minutes={14: [(10.5625, 10.6, 10.5, 10.55, 1), (10.55, 10.875, 10.5, 10.8, 1)]})]
    for kind in ("bf", "kf", "hf", "rs"):
        out.append({"bf": FX.bf_aplus, "kf": FX.kf_frame, "hf": FX.hf_frame, "rs": FX.rs_frame}[kind]())
    return out


def _random_frame(seed: int):
    rnd = random.Random(seed)
    p, bars = 10.0, []
    for _ in range(rnd.randint(8, 40)):
        o = p
        c = max(0.5, o + rnd.choice((-1, 1)) * rnd.randint(0, 24) / 64)
        h = max(o, c) + rnd.randint(0, 16) / 64
        lo = max(0.25, min(o, c) - rnd.randint(0, 16) / 64)
        bars.append((o, h, lo, c, rnd.randint(1, 400) * 1000))
        p = c
    return FX.frame(bars)


def test_vcp_v_wick_mode_equals_the_tree_at_95202547_on_fixtures_and_random_frames():
    frames = _vcp_fixture_frames() + [_random_frame(s) for s in range(300)]
    n = 0
    for F in frames:
        start = F.today.start
        for e in range(start, len(F.c)):
            for last in range(e, len(F.c)):
                with BR.using(BR.WICK):
                    got = D._vcp_cycles(F, e, last)
                assert got == _vcp_cycles_at_95202547(F, e, last), (e, last)
                n += 1
    assert n > 10_000


def test_vcp_v_wick_mode_full_read_equals_the_old_scan_on_random_frames():
    """The whole 🌀 read in wick mode, with the frozen scan swapped in, is the same read."""
    for s in range(150):
        F = _random_frame(1_000 + s)
        with BR.using(BR.WICK):
            new = D.intraday_vcp(F)
            old_fn = D._vcp_cycles
            D._vcp_cycles = _vcp_cycles_at_95202547
            try:
                old = D.intraday_vcp(F)
            finally:
                D._vcp_cycles = old_fn
        assert new == old, s


# ── entry_event / stopped_after / no "ambiguous" in body mode ────────────────────────────────────────────────────
def _entry_event_at_95202547(F, j, trigger, stop, mins) -> tuple:
    """FROZEN COPY of detectors.entry_event at 95202547 — never edit."""
    for m, bar in enumerate(mins or []):
        hi, lo = bar[1], bar[2]
        up, down = hi > trigger, lo < stop
        if up and down:
            return ("ambiguous", None)
        if up:
            return ("break", m)
        if down:
            return ("stop", None)
    return ("break", None) if F.l[j] >= stop else ("ambiguous", None)


INTRABAR = [
    [(10.875, 11.0, 10.85, 10.99, 1), (10.99, 11.0, 10.8, 10.85, 1)],          # break, then a stop later
    [(10.875, 10.9, 10.8, 10.85, 1), (10.85, 11.0, 10.85, 10.99, 1)],          # stop first
    [(10.875, 11.0, 10.8, 10.9, 1)],                                           # both in one minute
    [(10.875, 10.9, 10.85, 10.88, 1)],                                         # neither
    [],
]


def test_entry_event_mode_wick_under_the_body_default_is_the_legacy_answer():
    assert BR.live_is_body()
    F = FX.bf_aplus()
    j = FX.today_index(F, 7)
    for mins in INTRABAR:
        for stop in (10.8125, 10.875):
            got = D.entry_event(F, j, 10.96875, stop, mins, mode="wick")
            assert got == _entry_event_at_95202547(F, j, 10.96875, stop, mins), (mins, stop)


def test_NEGATIVE_body_mode_entry_event_reads_the_bar_never_the_minutes():
    F = FX.bf_aplus()
    j = FX.today_index(F, 7)
    for mins in INTRABAR:
        assert D.entry_event(F, j, 10.96875, 10.8125, mins) == ("break", None)
        assert D.entry_event(F, j, 10.96875, 10.875, mins) == ("stop", None)       # the bar's low 10.84375 < 10.875


def test_NEGATIVE_no_ambiguous_entry_row_in_body_mode():
    F = FX.frame(FX.bf_bars(), minutes={7: INTRABAR[2]})
    r = D.bull_flag(F)
    assert r["state"] == "aplus" and "entry" not in [c["key"] for c in r["criteria"]]
    with BR.using(BR.WICK):
        w = D.bull_flag(F)
    assert "entry" in [c["key"] for c in w["criteria"]] and w["state"] == "partial"


def test_stopped_after_reads_later_bars_only_in_body_mode():
    F = FX.frame(FX.bf_bars(), minutes={7: INTRABAR[0]})
    assert D.bull_flag(F)["state"] == "aplus"                          # a minute of the entry bar is not "later"
    G = FX.frame(FX.bf_bars(after=[(11.2, 11.25, 10.75, 10.8, 100_000)]))
    assert D.bull_flag(G)["state"] == "stopped"                        # a later bar under the stop is


# ── stamps ────────────────────────────────────────────────────────────────────────────────────────────────────────
WICK_BLANK_KEYS = {"setup", "state", "frame", "ready", "broke", "leg", "base", "trigger", "stop", "risk_pct",
                   "entry_bar_t", "bars_since_entry", "criteria", "missed", "unjudged", "reason", "as_of_bar_t",
                   "meta", "grade", "variant", "red_closes", "flag_k", "cycles"}


def test_NEGATIVE_wick_reads_carry_no_break_keys():
    with BR.using(BR.WICK):
        assert set(D._blank("bull_flag", None, -1)) == WICK_BLANK_KEYS
        for name, fn, mk, _want in CASES:
            r = fn(mk())
            assert not set(BREAK_KEYS) & set(r), name
        out = D.read_all({"5m": FX.bf_aplus(), "15m": None}, {"symbol": "AAA"})
        assert all(not set(BREAK_KEYS) & set(r) for r in out.values())


def test_body_blank_has_exactly_one_more_key_last():
    b = D._blank("bull_flag", None, -1)
    assert set(b) == WICK_BLANK_KEYS | {BR.STAMP_KEY} and list(b)[-1] == BR.STAMP_KEY and b[BR.STAMP_KEY] == BR.BODY


def test_NEGATIVE_a_forming_body_read_carries_break_on_but_never_a_close():
    r = D.bull_flag(FX.frame(FX.bf_bars(entry=None)))
    assert r["state"] == "forming" and r[BR.STAMP_KEY] == BR.BODY and BR.CLOSE_KEY not in r


# ── prefix property in body mode ─────────────────────────────────────────────────────────────────────────────────
def _prefix_cases():
    return [("bull_flag", D.bull_flag, FX.frame(FX.bf_bars(entry=BF_W, after=[BF_E2, (11.2, 11.3, 11.1, 11.25,
                                                                                         100_000)] * 1))),
            ("kiss_fly", D.kiss_fly, _app(FX.kf_frame(), (10.6, 10.65, 10.55, 10.6, 50_000))),
            ("fade", D.fade_on, FX.hf_frame(entry=(10.84375, 11.125, 10.84375, 10.90, 50_000),
                                            after=[(10.9, 11.25, 10.875, 11.2, 250_000)] * 2)),
            ("vcp", D.intraday_vcp, FX.vcp_frame(entry=None, after=VCP_I + VCP_AFTER)),
            ("squeeze", _rs_read(), FX.rs_frame(entry=(6.125, 6.5, 6.125, 6.20, 60_000),
                                                after=[(6.25, 6.3, 6.2, 6.25, 50_000),
                                                       (6.25, 6.75, 6.25, 6.7, 400_000)] * 2))]


@pytest.mark.parametrize("name,fn,F", _prefix_cases(), ids=[c[0] for c in _prefix_cases()])
def test_body_mode_prefix_property_a_later_bar_never_changes_an_earlier_read(name, fn, F):
    for k in range(F.today.start, len(F.c)):
        cut = fn(FX.prefix(F, k))
        assert fn(F, last=k) == cut, (name, k)
        assert cut[BR.STAMP_KEY] == BR.BODY


# ── break_rule: mode / using / stamped / copy_stamp ──────────────────────────────────────────────────────────────
def test_NEGATIVE_junk_mode_reads_body_close(monkeypatch):
    monkeypatch.setattr(GC, "BREAK_ON", "junk")
    assert BR.mode() == BR.BODY and BR.live_is_body()
    monkeypatch.setattr(GC, "BREAK_ON", None)
    assert BR.mode() == BR.BODY
    assert BR.mode("nonsense") == BR.BODY and BR.mode("wick") == BR.WICK


def test_using_restores_on_an_exception_and_refuses_an_unknown_mode():
    before = GC.BREAK_ON
    with pytest.raises(RuntimeError):
        with BR.using(BR.WICK):
            assert GC.BREAK_ON == BR.WICK and not BR.live_is_body()
            raise RuntimeError("x")
    assert GC.BREAK_ON == before
    with pytest.raises(ValueError):
        with BR.using("close"):
            pass
    assert GC.BREAK_ON == before


def test_NEGATIVE_no_env_var_reads_the_mode():
    src = Path(BR.__file__).read_text()
    assert "environ" not in src and "getenv" not in src
    cblock = Path(GC.__file__).read_text()
    i = cblock.index("BREAK_MODES = ")
    assert "environ" not in cblock[i - 1500:i + 2500] and "getenv" not in cblock[i - 1500:i + 2500]


@pytest.mark.parametrize("obj", [None, {}, "x", {"break_on": "wick"}, {"break_on": None}, ["break_on"],
                                 {"break_close": 2.0}])
def test_NEGATIVE_stamped_is_false_on_anything_unstamped_while_the_live_mode_is_body(obj):
    assert BR.live_is_body()
    assert BR.stamped(obj) is False and BR.copy_stamp(obj) == {}


def test_stamped_and_copy_stamp_on_a_stamped_object():
    assert BR.stamped({"break_on": "body_close"}) is True
    assert BR.copy_stamp({"break_on": "body_close", "break_close": 1.99, "x": 1}) == {"break_on": "body_close",
                                                                                      "break_close": 1.99}
    assert BR.copy_stamp({"break_on": "body_close", "break_close": None}) == {"break_on": "body_close"}


def test_live_is_body_takes_no_argument_and_stamp_follows_the_live_mode():
    assert list(inspect.signature(BR.live_is_body).parameters) == []
    assert BR.stamp() == {BR.STAMP_KEY: BR.BODY}
    with BR.using(BR.WICK):
        assert BR.stamp() == {}
    assert BR.read_stamp(1.5) == {BR.CLOSE_KEY: 1.5}


IS_BODY_CALL = re.compile(r"(?<![A-Za-z_])is_body\(")


def test_NEGATIVE_no_bare_is_body_call_anywhere():
    bad = []
    for sub in ("chart_maps", "trading", "supply_demand", "scripts"):
        for p in (BACKEND / sub).rglob("*.py"):
            if IS_BODY_CALL.search(p.read_text(encoding="utf-8", errors="replace")):
                bad.append(str(p))
    assert bad == []


def test_NEGATIVE_the_is_body_guard_bites():
    assert IS_BODY_CALL.search("x = is_body(doc)") and IS_BODY_CALL.search("BR.is_body(None)")
    assert not IS_BODY_CALL.search("live_is_body()") and not IS_BODY_CALL.search("BR.live_is_body()")


# ── the predicate ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_over_is_strict_in_both_modes():
    assert BR.over(1.0, 2.0, 1.5, 1.9, mode="wick") is True
    assert BR.over(1.0, 2.0, 1.5, 2.0, mode="wick") is False                    # high == level
    assert BR.over(1.0, 2.0, 1.5, 1.9, mode="body_close") is False              # the wick only
    assert BR.over(1.0, 2.0, 1.9, 1.9, mode="body_close") is False              # close == level
    assert BR.over(1.0, 2.0, 1.95, 1.9, mode="body_close") is True
    assert BR.over(1.0, 2.0, 1.95, 1.9) is True                                  # the live default


def test_body_top_reads_the_higher_of_open_and_close(monkeypatch):
    assert BR.over(1.95, 2.0, 1.85, 1.9, mode="body_close") is False
    monkeypatch.setattr(GC, "BREAK_BODY", "body_top")
    assert BR.body_px(1.95, 1.85) == 1.95 and BR.over(1.95, 2.0, 1.85, 1.9, mode="body_close") is True
    monkeypatch.setattr(GC, "BREAK_BODY", "junk")
    assert BR.body_px(1.95, 1.85) == 1.85


def test_under_stop_kills_and_entry_model_fail_closed(monkeypatch):
    assert BR.under_stop_kills() is True and BR.entry_model() == "next_open"
    monkeypatch.setattr(GC, "BREAK_BAR_UNDER_STOP", "junk")
    assert BR.under_stop_kills() is True
    monkeypatch.setattr(GC, "BREAK_BAR_UNDER_STOP", "valid")
    assert BR.under_stop_kills() is False
    monkeypatch.setattr(GC, "BREAK_ENTRY_PX", "close")
    assert BR.entry_model() == GC.BREAK_ENTRY_PXS[0]
    monkeypatch.setattr(GC, "BREAK_ENTRY_PX", "trigger")
    assert BR.entry_model() == "trigger"


def test_close_risk_pct_and_its_junk():
    assert BR.close_risk_pct(2.0, 1.5) == 25.0
    for c, s in ((0, 1), (-1, 1), (None, 1), ("x", 1), (2.0, None), (float("nan"), 1)):
        assert BR.close_risk_pct(c, s) is None, (c, s)


def test_g1_pass_close_half_equals_the_body_close_predicate():
    F = FX.bf_aplus()
    j = FX.today_index(F, 7)
    idx = [FX.today_index(F, 5), FX.today_index(F, 6)]
    for trig in (F.c[j] - TICK, F.c[j], F.c[j] + TICK):
        g1 = AUD.g1_pass(F, j, trig, idx, k=0)                       # k = 0: the volume half is always true
        assert g1 is BR.over(F.o[j], F.h[j], F.c[j], trig, mode="body_close"), trig
    src = inspect.getsource(AUD.g1_pass)
    assert "D.gt(LG._D(F.c[j]), LG._D(trigger))" in src and "BR." not in src and "break_rule" not in src


# ── buckets == resample_ohlcv ────────────────────────────────────────────────────────────────────────────────────
def _minute_rows():
    rnd = random.Random(7)
    rows, t = [], datetime(2026, 11, 30, 9, 0, tzinfo=timezone.utc)      # 04:00 ET premarket
    p = 2.0
    while t < datetime(2026, 12, 1, 1, 0, tzinfo=timezone.utc):           # through 20:00 ET after-hours
        if rnd.random() < 0.3:                                             # gaps: minutes that never traded
            t += timedelta(minutes=rnd.choice((1, 3, 7, 40)))
            continue
        o = p
        c = round(o + rnd.randint(-8, 8) / 64, 6)
        rows.append((t, o, max(o, c) + rnd.randint(0, 4) / 64, min(o, c) - rnd.randint(0, 4) / 64, c))
        p = c
        t += timedelta(minutes=1)
    return rows


def test_buckets_equal_resample_ohlcv_on_gaps_premarket_and_after_hours():
    rows = _minute_rows()
    df = pd.DataFrame([r[1:] for r in rows], columns=["open", "high", "low", "close"],
                      index=pd.DatetimeIndex([r[0] for r in rows]))
    ref = resample_ohlcv(df, f"{GC.BREAK_FRAME_MIN}min")
    got = BR.buckets(list(reversed(rows)))                              # order-proof
    assert len(got) == len(ref) > 50
    for (lab, o, h, lo, c), (ts, row) in zip(got, ref.iterrows()):
        assert lab == ts.to_pydatetime(), (lab, ts)
        assert (o, h, lo, c) == (row["open"], row["high"], row["low"], row["close"]), lab
    first = got[0][0]
    assert first == rows[0][0] + timedelta(minutes=GC.BREAK_FRAME_MIN)    # left-closed, right-labelled
    assert BR.buckets([]) == [] and BR.buckets(None) == []


# ── words ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_track_and_rules_lines_are_built_from_the_constants(monkeypatch):
    t = BR.track_line()
    assert GC.BREAK_ASK in t and "UNMEASURED" in t and "enter in the next bar" in t and "never filled before" in t
    assert f"{GC.BREAK_FRAME_MIN}-minute" in t and f"{GC.BAR_SETTLE_SEC} s" in t
    assert re.findall(r"\d+", t.replace(GC.BREAK_ASK, "")) == [str(GC.BREAK_FRAME_MIN), "1", str(GC.BAR_SETTLE_SEC),
                                                               "09", "45", "16", "00"]
    monkeypatch.setattr(GC, "BREAK_ENTRY_PX", "trigger")
    t2 = BR.track_line()
    assert BR.WORDS["track_trigger"] in t2 and "next bar" not in t2
    r = BR.rules_line()
    assert re.findall(r"\d+", r) == [str(GC.BREAK_FRAME_MIN)] and "UNMEASURED" in r and "GG's default" in r
    assert "GG's entry" not in " ".join(BR.WORDS.values())


def test_every_word_formats_with_its_own_placeholders():
    kw = dict(close="1.99", trigger="1.98", tx="1.98", armed="armed", n=3, m=9, unmeasured="UNMEASURED",
              frame="5m", hhmm="10:05", risk="7.0%", at_et="10:05", stop="1.85", spelled="A B C", words="bull flag",
              lo="09:45", hi="16:00", settle=30, date="2026-12-02")
    for k in BR.WORDS:
        out = BR.word(k, **kw)
        assert "{" not in out and "}" not in out, k


# ── source guards and the constants block ────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("mod", [D, BR], ids=["detectors", "break_rule"])
def test_NEGATIVE_no_numeric_literal_beyond_indexing_and_percent(mod):
    tree = ast.parse(Path(mod.__file__).read_text())
    bad = [(n.lineno, n.value) for n in ast.walk(tree)
           if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool)
           and n.value not in (0, 1, 2, 100)]
    assert bad == []


def test_break_rule_imports_constants_and_the_standard_library_only():
    tree = ast.parse(Path(BR.__file__).read_text())
    mods = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    mods |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert mods == {"__future__", "contextlib", "datetime", "chart_maps.gajjala"}
    names = {a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module == "chart_maps.gajjala"
             for a in n.names}
    assert names == {"constants"}


def test_the_five_searches_ask_the_one_predicate():
    src = Path(D.__file__).read_text()
    calls = [n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
             and n.func.attr == "bar_over" and isinstance(n.func.value, ast.Name) and n.func.value.id == "BR"]
    assert len(calls) == 5
    assert "F.h[i] > F.h[i - 1]" not in src and "F.h[i] <= F.h[i - 1]" not in src
    assert "from chart_maps.gajjala import constants as GC" in src


def test_constants_block_values_and_place():
    assert GC.BREAK_MODES == ("wick", "body_close") and GC.BREAK_ON == "body_close"
    assert GC.BREAK_BODY == "close" and GC.BREAK_BAR_UNDER_STOP == "invalid" and GC.BREAK_ENTRY_PX == "next_open"
    assert GC.BREAK_STUDY_ON is GC.BREAK_MODES[0]
    assert GC.BREAK_FRAME_MIN == int(GC.RUN_BASE_FRAME.rstrip("m"))
    assert GC.BREAK_ASK == "For triggers Ineed the candle body to go over not the wick"
    for v, opts in ((GC.BREAK_BODY, GC.BREAK_BODIES), (GC.BREAK_BAR_UNDER_STOP, GC.BREAK_BAR_UNDER_STOPS),
                    (GC.BREAK_ENTRY_PX, GC.BREAK_ENTRY_PXS), (GC.BREAK_ON, GC.BREAK_MODES)):
        assert v in opts
    tree = ast.parse(Path(GC.__file__).read_text())
    names = [n.targets[0].id for n in tree.body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)]
    assert names.index("BREAK_ASK") < names.index("BLINK_NARROW_BARS")
    assert names.index("BREAK_MODES") > names.index("MY_CLOSED_TEXT") > names.index("RUN_BASE_FRAME")


def test_NEGATIVE_no_close_fill_model_and_no_winner_base_or_from_date():
    assert "close" not in GC.BREAK_ENTRY_PXS
    for gone in ("BREAK_WINNER_BASES", "BREAK_WINNER_BASE", "BREAK_BODY_CLOSE_FROM"):
        assert not hasattr(GC, gone), gone


# ── the wick-era node entry (tests/wick_era/selftest.txt lists exactly the first of these two) ───────────────────
def test_wick_era_node_entry_sees_wick():
    assert GC.BREAK_ON == GC.BREAK_MODES[0] and not BR.live_is_body()


def test_NEGATIVE_wick_era_node_neighbour_sees_the_shipped_default():
    assert GC.BREAK_ON == "body_close" and BR.live_is_body()


# ── docs honesty (refix 2026-12-01): the doc never cites a script or a reader that is not in the tree ─────────────────
DOC = BACKEND.parent / "docs" / "gajjala" / "body_close_trigger_2026_12_01.md"
_PENDING = "not built yet"


def _doc_unbuilt_claims(text: str) -> list:
    """Every `scripts/<name>.py` the text cites that is missing under backend/scripts, on a line (or its continuation)
    that does not say it is not built yet."""
    out = []
    lines = text.splitlines()
    for n, line in enumerate(lines):
        for m in re.finditer(r"scripts/([A-Za-z0-9_]+\.py)", line):
            near = " ".join(lines[n:n + 2])
            if not (BACKEND / "scripts" / m.group(1)).exists() and _PENDING not in near:
                out.append((n + 1, m.group(0)))
    return out


def test_doc_cites_no_missing_script_as_existing():
    assert _doc_unbuilt_claims(DOC.read_text()) == []


def test_NEGATIVE_doc_check_flags_a_missing_script_cited_as_existing():
    bad = "the count tool `scripts/gajjala_no_such_tool_xyz.py` runs before the deploy."
    assert _doc_unbuilt_claims(bad) == [(1, "scripts/gajjala_no_such_tool_xyz.py")]
    assert _doc_unbuilt_claims(bad.replace("runs", f"({_PENDING}) runs")) == []
    assert _doc_unbuilt_claims("`scripts/gajjala_study.py` wraps its reads") == []


def test_doc_says_break_study_on_is_not_read_while_no_script_names_it():
    readers = [p for p in (BACKEND / "scripts").glob("*.py") if "BREAK_STUDY_ON" in p.read_text(errors="ignore")]
    row = next(ln for ln in DOC.read_text().splitlines() if ln.startswith("| `BREAK_STUDY_ON`"))
    if not readers:
        assert _PENDING in row, row
    else:
        assert _PENDING not in row, (row, readers)


def test_doc_names_the_vcp_as_of_dip_and_its_pin_exists():
    text = DOC.read_text()
    assert "2 → 1 → 3" in text and "MAIN SESSION'S CALL" in text
    assert "test_vcp_iv_pivot_lag_a_wick_before_the_pivot_low_confirms_reads_the_completed_cycles_only" in globals()
