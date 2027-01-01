"""LUK-MODIFIED study (prereg 2026-12-31, §12 over §11 over §10 over §1-§9): studies/luk_mod on synthetic prices.

No real price is read, no network is reachable and nothing here is a result. The synthetic world is the one of the Short-Term
Cross study's tests: 240 random-walk names on the study's own calendar.
"""
from __future__ import annotations

import ast
import json
import math
import os
import shutil
import socket
import subprocess
import sys
import warnings
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from short_term_cross import vendor as V
from studies.luk_mod import cases as CA
from studies.luk_mod import const as K
from studies.luk_mod import controls as C
from studies.luk_mod import events as EV
from studies.luk_mod import formula as F
from studies.luk_mod import outcomes as O
from studies.luk_mod import report as REP
from studies.luk_mod import run as R
from studies.luk_mod import stats as S
from studies.luk_mod import verdict as W
from studies.luk_mod import walk as WK
from studies.st_cross import const as B
from studies.st_cross import controls as BC
from studies.st_cross import outcomes as BO

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_st_cross_study_2026_12_30 import (FAKE_DOCKER, FILED, GONE, UNFILED, last_print, renamed, tree_case,  # noqa: E402
                                            weekdays, world, write_world)                                       # noqa: F401

BACKEND = Path(__file__).resolve().parents[1]
STUDY = BACKEND / "studies" / "luk_mod"
RESEARCH = Path("/Users/ajay/clinet-test/eod-audits/research")
SUNDAY = datetime(2026, 12, 27, 12, 0, tzinfo=R.ET)
LONG, SHORT = K.LONG, K.SHORT


@pytest.fixture(autouse=True)
def _no_socket(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("the study must not open a socket")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


# ── the numbers ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_choices_of_the_prereg_are_pinned():
    assert (F.FAST, F.SLOW, F.TREND) == (9, 21, 50) and (F.ZONE_PCT, F.BACK, F.WINDOW, F.TURN, F.CONFIRM) == (1.0, 5, 5, 1, 3)
    assert (F.ATR_BARS, F.STOP_BARS, F.DWELL_MIN, F.EXPIRED_PCT, F.MIN_BARS) == (14, 5, 3, 2.0, 252)
    assert (F.VOL_NOW, F.VOL_BEFORE, F.RUN_BARS, F.RUN_SKIP) == (3, 50, 63, 10)
    assert (F.RUNNER_UP, F.RUNNER_LOW, F.RUNNER_SPAN) == (1.30, 63, 189) and K.PRIMARIES == (("S_bull_conf", 10), ("ND_bull_conf", 10))
    assert (K.SEED, K.LINES, K.LEVEL_PRIMARY) == (20261231, ("stop", "hold", "stop_same"), 97.5)
    assert (K.WORD_LINE, K.OWN_LINE) == ("stop_same", "stop") and K.BIAS == "biased upward against the placebo by about +0.16% on random prices"
    assert (K.YEARS[0], K.YEARS[-1], K.YEAR_H, K.CHART_CASES) == (2017, 2026, 10, 30)
    assert K.HORIZONS == (5, 10, 20) and K.SPLIT_ENTRY == "2022-01-21" and K.MIN_STOP_USD == 0.01
    text = (BACKEND / "supply_demand/zone_store.py").read_text(encoding="utf-8").splitlines()[K.SOURCES["ATR_BARS"][1] - 1]
    assert text.startswith(f"ATR_PERIOD = {F.ATR_BARS}")
    assert K.RULES is B.RULES and (K.RULES.cost_bps, K.RULES.slip_usd) == (V.COST_BPS, V.SLIP_USD)


def test_the_arms_and_the_count_of_cells_follow_sections_10_and_11():
    assert set(K.ARM) == {"S_bull_conf", "S_bull_early", "S_bear_conf", "S_bear_early", "S_watch_long", "S_watch_short", "N_bull_conf",
                          "N_bear_conf", "D_bull_conf", "D_bear_conf", "W_bull_conf", "W_bear_conf", "R_bull", "R_bear", "x921", "ND_bull_conf",
                          "ND_bull_early", "ND_bear_conf", "ND_bear_early", "ND_watch_long", "ND_watch_short", "PT_bull_conf", "PT_bear_conf"}
    assert not any(a.startswith("T_") for a in K.ARM)                 # C7
    assert all(a.side == (SHORT if "bear" in a.key or a.key.endswith("short") else LONG) for a in K.ARMS)
    assert {a.key: a.above for a in K.ARMS if a.above != ("bear" if a.side == SHORT else "bull")} == {f"{z}_watch_{q}": None for z in ("S", "ND") for q in ("long", "short")}
    names = [f"{x} in {y}" for x, y in K.FB_SPLIT] + [f"{x} - {y}" for x, y in K.FB_BETWEEN]
    assert "zone in R_bull" in names and "zone in R_bear" in names and "S_bull_early - S_bull_conf" not in names           # C5, C6
    assert {"ND_bull_conf - PT_bull_conf", "ND_bear_conf - PT_bear_conf", "runner in S_bull_conf", "runner in ND_bull_conf"} <= set(names)
    assert K.N_OTHER_CELLS == 23 * 3 - 2 + 18 * 3 == 121
    assert S.bonferroni_level(K.N_OTHER_CELLS) == pytest.approx(99.9587, abs=1e-4)


def test_the_robust_rows_per_side():
    assert K.robust_rows(K.ARM["S_bull_conf"]) == ("above", "ge20m", "no_fin", "vanish_m100", "hold")
    assert K.robust_rows(K.ARM["S_bear_conf"]) == ("above", "ge20m", "no_fin", "hold")     # C4: −100% is a long-only row
    assert K.robust_rows(K.ARM["S_watch_long"]) == ("ge20m", "no_fin", "vanish_m100", "hold")                         # C3
    assert K.robust_rows(K.ARM["S_watch_short"]) == ("ge20m", "no_fin", "hold")
    for a in K.ARMS:
        need = {"main"} | ({r for r in K.robust_rows(a)} - {"vanish_m100", "hold"})
        assert need <= set(K.match_rows(a.sig))
    assert all("match5" in K.match_rows(K.ARM[a].sig) for a, _ in K.PRIMARIES) and "match5" not in K.match_rows("R_bull")


# ── the formula ─────────────────────────────────────────────────────────────────────────────────────────────────
def walk_bars(seed, n=900, vol=0.012):
    rng = np.random.default_rng(seed)
    c = 60 * np.exp(np.cumsum(rng.normal(0, vol, n)))
    o = c * np.exp(rng.normal(0, 0.005, n))
    h, lo = np.maximum(o, c) * np.exp(np.abs(rng.normal(0, 0.005, n))), np.minimum(o, c) * np.exp(-np.abs(rng.normal(0, 0.005, n)))
    return o, h, lo, c, rng.lognormal(12, 0.4, n)


def test_every_quantity_and_state_by_plain_loops():
    _, h, lo, c, v = walk_bars(1)
    tau = 0.33
    x, st = F.lines(h, lo, c), F.states(F.lines(h, lo, c), tau)
    e = {n: V.ema_series(c, n) for n in (9, 21, 50)}
    gap = lambda t: 100 * abs(e[9][t] - e[21][t]) / c[t]                                         # noqa: E731
    tr = [h[0] - lo[0]] + [max(h[t] - lo[t], abs(h[t] - c[t - 1]), abs(lo[t] - c[t - 1])) for t in range(1, c.size)]
    atr = lambda t: sum(tr[t - 13:t + 1]) / 14                                                   # noqa: E731
    rng_ = lambda t: abs(e[9][t] - e[21][t]) / atr(t)                                            # noqa: E731
    seen = {k: 0 for k in F.SIGNALS}

    def arms(t):
        g = lambda u: gap(u) <= 1.0 and gap(u) < gap(u - 5)                                      # noqa: E731
        sl = lambda n, k: e[n][t] / e[n][t - k] - 1                                              # noqa: E731
        up = c[t] > max(e[9][t], e[21][t]) and sl(9, 1) > 0 and sl(21, 1) > 0
        dn = c[t] < min(e[9][t], e[21][t]) and sl(9, 1) < 0 and sl(21, 1) < 0
        up3, dn3 = up and sl(9, 3) > 0 and sl(21, 3) > 0, dn and sl(9, 3) < 0 and sl(21, 3) < 0
        zn, lasted = rng_(t) <= tau and rng_(t) < rng_(t - 5), sum(gap(u) <= 1.0 for u in range(t - 4, t + 1)) >= 3
        lately, stays = any(g(u) for u in range(t - 4, t + 1)), sum(rng_(u) <= tau for u in range(t - 4, t + 1)) >= 3
        return {"S_bull_conf": g(t) and up3, "S_bull_early": g(t) and up, "S_bear_conf": g(t) and dn3, "S_bear_early": g(t) and dn,
                "S_watch": g(t) and not up and not dn, "N_bull_conf": zn and up3, "N_bear_conf": zn and dn3,
                "D_bull_conf": g(t) and lasted and up3, "D_bear_conf": g(t) and lasted and dn3, "W_bull_conf": lately and up3,
                "W_bear_conf": lately and dn3, "R_bull": up3, "R_bear": dn3,
                "ND_bull_conf": zn and stays and up3, "ND_bull_early": zn and stays and up, "ND_bear_conf": zn and stays and dn3,
                "ND_bear_early": zn and stays and dn, "ND_watch": zn and stays and not up and not dn,
                "PT_bull_conf": zn and not stays and up3, "PT_bear_conf": zn and not stays and dn3, "x921": e[9][t] > e[21][t]}
    was, sig = arms(251), F.signals(st)
    for t in range(252, c.size):
        now = arms(t)
        for k in F.SIGNALS:
            if k != "x921":
                assert (st[k][t] == F.YES) == now[k], (k, t)
            assert bool(sig[k][t]) == (now[k] and not was[k]), (k, t)  # the first bar it holds after a bar it did not
            seen[k] += bool(sig[k][t])
        was = now
        assert x["g"][t] == pytest.approx(gap(t)) and x["G"][t] == pytest.approx(rng_(t)) and x["atr"][t] == pytest.approx(atr(t))
        assert x["low5"][t] == min(lo[t - 4:t + 1]) and x["high5"][t] == max(h[t - 4:t + 1])
        assert F.volume_recovery(v)[t] == pytest.approx(v[t - 2:t + 1].mean() / v[t - 52:t - 2].mean()) if t % 97 == 0 else True
        assert F.run_before(c)[t] == pytest.approx(100 * (c[t - 10] / c[t - 73] - 1)) if t % 97 == 0 else True
    assert all(seen.values()), seen


def test_NEGATIVE_a_signal_does_not_fire_again_while_its_state_stays_true():
    _, h, lo, c, _ = walk_bars(2, 2500)
    st = F.states(F.lines(h, lo, c), 0.33)
    for k, hit in F.signals(st).items():
        at = np.flatnonzero(hit)
        assert at.size > 3
        if k != "x921":
            assert all(st[k][t - 1] == F.NO for t in at)
            assert hit[60:].sum() == np.count_nonzero(np.diff((st[k][59:] == F.YES).astype(int)) == 1)             # past the warm-up
            assert (st[k] == F.YES).sum() > at.size                   # some states last longer than their signal


def test_NEGATIVE_no_later_bar_changes_a_state_a_signal_or_a_stop():
    o, h, lo, c, v = walk_bars(3)
    for t in (300, 511, 733):
        rng = np.random.default_rng(t)
        H, L, Q, VV = (a.copy() for a in (h, lo, c, v))
        for a in (H, L, Q, VV):
            a[t + 1:] *= np.exp(rng.normal(0, 0.4, a.size - t - 1))
        A, Z = F.lines(h, lo, c), F.lines(H, L, Q)
        for k in A:
            assert np.array_equal(A[k][:t + 1], Z[k][:t + 1], equal_nan=True), k
        sa, sz = F.states(A, 0.33), F.states(Z, 0.33)
        for k in sa:
            assert np.array_equal(sa[k][:t + 1], sz[k][:t + 1], equal_nan=True), k
        fa, fz = F.signals(sa), F.signals(sz)
        assert all(np.array_equal(fa[k][:t + 1], fz[k][:t + 1]) for k in fa)
        for fn, a, z in ((F.volume_recovery, v, VV), (F.run_before, c, Q)):
            assert np.array_equal(fn(a)[:t + 1], fn(z)[:t + 1], equal_nan=True)
        assert np.array_equal(F.quiet(sa)[:t + 1], F.quiet(sz)[:t + 1])


def test_the_bear_turn_is_the_mirror_of_the_bull_turn():
    _, h, lo, c, _ = walk_bars(4)
    top = 2 * c.max()
    a, b = F.states(F.lines(h, lo, c)), F.states(F.lines(top - lo, top - h, top - c))
    for up, down in (("up", "down"), ("up3", "down3"), ("trend_bull", "trend_bear"), ("under_both", "over_both")):
        assert np.array_equal(a[up], b[down]) and np.array_equal(a[down], b[up]) and (a[up] == F.YES).any()


def test_ND_and_PT_split_N_exactly_bar_by_bar():
    n = {}
    for seed in range(10, 16):
        _, h, lo, c, _ = walk_bars(seed, 1500)
        st = F.states(F.lines(h, lo, c), 0.33)
        sig = F.signals(st)
        for q in ("bull_conf", "bear_conf"):
            N, ND, PT = (st[f"{z}_{q}"] for z in ("N", "ND", "PT"))
            assert np.array_equal(N == F.YES, (ND == F.YES) | (PT == F.YES)) and not ((ND == F.YES) & (PT == F.YES)).any()
            assert np.array_equal(ND[300:] == F.UNKNOWN, N[300:] == F.UNKNOWN)
            fn, fd, fp = (sig[f"{z}_{q}"] for z in ("N", "ND", "PT"))
            assert not (fn[300:] & ~(fd | fp)[300:]).any()            # every N signal is a signal of exactly one of them
            n[q] = n.get(q, 0) + int((fd & ~fn).sum())
            assert fd.sum() > 3 and fp.sum() > 3
    assert all(n.values())                                            # and a pass-through that stays tight turns into an ND signal later


def test_the_former_runner_by_plain_loops_and_with_no_look_ahead():
    o, h, lo, c, _ = walk_bars(21, 1400, vol=0.014)
    got = F.former_runner(h, lo)
    for t in range(251, 1400, 7):
        want = any(h[u] >= 1.30 * min(lo[u - 63:u]) for u in range(t - 188, t + 1))
        assert got[t] == want, t
    assert 0.1 < (got[251:] == F.YES).mean() < 0.95 and (got[:63] == F.UNKNOWN).all()
    for t in (400, 700, 1000):
        H, L = h.copy(), lo.copy()
        H[t + 1:], L[t + 1:] = 1e6, 0.01                              # the wildest future there is
        assert np.array_equal(F.former_runner(H, L)[:t + 1], got[:t + 1])


def test_NEGATIVE_the_runner_edges_the_189th_bar_the_63rd_low_and_the_bar_itself():
    h, lo = np.full(700, 100.0), np.full(700, 100.0)
    h[300] = 130.0
    got = F.former_runner(h, lo)
    assert got[299] == F.NO and (got[300:489] == F.YES).all() and got[489] == F.NO              # 189 sessions, then it is no longer recent
    h[300] = 129.99
    assert not (F.former_runner(h, lo) == F.YES).any()
    h[300], lo[300] = 120.0, 80.0                                     # its own low is not a low before it
    got = F.former_runner(h, lo)
    assert got[300] == F.NO and not (got == F.YES).any()
    h[330], lo[300] = 105.0, 80.0
    assert F.former_runner(h, lo)[330] == F.YES and F.former_runner(h[:330], lo[:330])[329] == F.NO
    h, lo = np.full(700, 100.0), np.full(700, 100.0)
    lo[400] = np.nan
    assert F.former_runner(h, lo)[410] == F.UNKNOWN and F.former_runner(h, lo)[399] == F.NO


def test_the_dwell_counts_the_gap_alone_and_three_bars_are_enough():
    st = F.states({**F.lines(*walk_bars(5)[1:4]), "g": np.tile([2.0, 0.9, 1.0, 0.95, 1.01, 3.0], 150)})
    assert st["dwell"][10] == 3 and st["tight"][8] == F.YES and st["narrow"][8] == F.NO         # 1.00 is in; not narrowing still counts
    assert not np.array_equal(st["D_bull_conf"], st["S_bull_conf"])
    assert np.all((st["D_bull_conf"] == F.YES) <= (st["S_bull_conf"] == F.YES))


def test_NEGATIVE_an_unknown_input_is_neither_yes_nor_no_and_starts_no_signal():
    _, h, lo, c, _ = walk_bars(6)
    h[400] = np.nan
    x, st = F.lines(h, lo, c), F.states(F.lines(h, lo, c), 0.33)
    assert np.isnan(x["atr"][400:414]).all() and np.isfinite(x["atr"][414]) and np.isfinite(x["g"][400])
    assert (st["N_bull_conf"][400:414] == F.UNKNOWN).all() and not F.signals(st)["N_bull_conf"][400:415].any()
    assert np.isnan(x["high5"][400:405]).all() and np.isfinite(x["low5"][400:405]).all()
    assert (F.states(x)["N_bear_conf"] == F.UNKNOWN).all()            # no limit given = the arm is not read
    assert F.fresh(np.array([F.UNKNOWN, F.YES, F.NO, F.YES, F.YES], dtype=np.int8)).tolist() == [False, False, False, True, False]
    with pytest.raises(ValueError):
        F.lines(h, lo, np.where(np.arange(c.size) == 9, np.nan, c))


def test_quiet_needs_five_bars_with_no_direction():
    up, down = np.zeros(12, np.int8), np.zeros(12, np.int8)
    down[3] = 1
    assert np.flatnonzero(F.quiet({"up": up, "down": down})).tolist() == [9, 10, 11]
    up[10] = 1
    assert np.flatnonzero(F.quiet({"up": up, "down": down})).tolist() == [9, 10]


# ── the synthetic study ─────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def study(world):                                                     # noqa: F811
    mp = pytest.MonkeyPatch()
    mp.setattr(R, "PKG", world.root.parent)
    inp = EV.Inputs(world.root, world.groups)
    bk = EV.build(inp)
    cuts = json.loads(json.dumps(EV.cutpoints(bk)))
    ctrl = C.match_all(bk, bk.sig, cuts, rows_of=K.match_rows)
    market = R.Market(world.root, bk, cuts)
    tables = {(h, side): market.tables(h, side) for h, side in ((5, LONG), (10, LONG), (10, SHORT))}
    mp.undo()
    return SimpleNamespace(bk=bk, cuts=cuts, ctrl=ctrl, market=market, tables=tables, inp=inp)


def context(study, h=10, side=LONG, tables=None):
    cx = S.Context(study.bk, study.bk.sig, study.ctrl, study.cuts, draws=300, sets=40, seed=K.SEED)
    cx.year_of = np.array([d.year for d in weekdays()])
    cx.load(h, side, tables or study.tables[h, side])
    return cx


def planted(study, arm, h, side, gain, lines=K.LINES):
    """The tables with `gain` percent added to every signal row of one arm, on the lines named."""
    rows, out = study.bk.sig[K.ARM[arm].sig]["row"], {}
    for line, x in study.tables[h, side].items():
        out[line] = {k: v.copy() for k, v in x.items()}
        for f in ("gross", "net", "stress", "bound_gross", "bound_net") if line in lines else ():
            out[line][f][rows] += gain
    return out


@pytest.fixture
def roomy(monkeypatch):
    """The synthetic names turn together too often for two thirds to have a control; the words are tested with the balance gate open."""
    monkeypatch.setattr(B, "MATCHED_MIN", 0.05)
    monkeypatch.setattr(B, "BALANCE_MAX", 1.0)


def one_cell(cx, arm, primary=True):
    return R.cells(cx, arms=(arm,), primaries=((arm, cx.h),) if primary else (), level_primary=K.LEVEL_PRIMARY,
                   level_others=S.bonferroni_level(K.N_OTHER_CELLS), robust=K.robust_rows)[0]


def test_NEGATIVE_nothing_under_252_bars_is_in(world, study):         # noqa: F811
    bk, t = study.bk, world.days.index(date(2023, 6, 1))
    assert bk.pool["k"].min() == 252 and bk.funnel["day_short_252"] > 0
    m = bk.symbols.index(UNFILED)                                     # its clock starts again at the unfiled jump
    days = bk.pool["t"][bk.pool["m"] == m]
    assert days.max() > t + 252 and not np.any((days >= t) & (days < t + 252)) and t + 252 in days
    assert not any(bk.own[s][m, t:t + 252].any() for s in F.SIGNALS)
    days = bk.pool["t"][bk.pool["m"] == bk.symbols.index(FILED)]      # a split on file starts nothing again
    assert np.all(np.isin(np.arange(t - 5, t + 60), days))


def test_the_signals_of_the_study_are_the_formulas(study):
    bk = study.bk
    for m in (11, 57, 123):
        nm = EV.Name(study.inp, int(bk.names[m]))
        sig = F.signals(F.states(F.lines(nm.h, nm.l, nm.c), bk.tau))
        for s in F.SIGNALS:
            rows = bk.sig[s]["row"]
            mine = bk.pool["t"][rows[bk.pool["m"][rows] == m]].tolist()
            assert mine == [int(t) for k, t in enumerate(nm.q) if sig[s][k] and k >= 252 and bk.t0 <= t <= bk.t1], s


def test_NEGATIVE_a_rewritten_future_changes_no_earlier_row_signal_or_stop(world, study, tmp_path):                       # noqa: F811
    t = world.days.index(date(2025, 3, 3))
    junk, rng = {k: v.copy() for k, v in world.bars.items()}, np.random.default_rng(1)
    for k in "ohlcv":
        junk[k][:, t + 1:] *= np.exp(rng.normal(0, 0.3, junk[k][:, t + 1:].shape))
    write_world(tmp_path / "cache", world.days, junk, world.symbols, world.splits, world.sic, world.types)
    a = EV.build(EV.Inputs(world.root, world.groups), stride=8)
    b = EV.build(EV.Inputs(tmp_path / "cache", world.groups), stride=8)
    assert a.tau == b.tau and EV.cutpoints(a) == EV.cutpoints(b)      # the earlier half only
    na, nb = (int((x.pool["t"] <= t).sum()) for x in (a, b))
    assert na == nb > 1000
    for k in a.pool:
        assert np.array_equal(a.pool[k][:na], b.pool[k][:nb], equal_nan=a.pool[k].dtype.kind == "f"), k
    for s in F.SIGNALS:
        assert np.array_equal(a.sig[s]["row"][a.sig[s]["row"] < na], b.sig[s]["row"][b.sig[s]["row"] < nb]), s


def test_a_later_split_moves_no_signal_and_no_stop(world, study, tmp_path):                                               # noqa: F811
    cut, bars = world.days.index(date(2026, 3, 2)), {k: v.copy() for k, v in world.bars.items()}
    a = EV.build(EV.Inputs(world.root, world.groups), stride=8)
    for s in a.symbols:
        for k in "ohlc":
            bars[k][world.at[s], cut:] /= 4
        bars["v"][world.at[s], cut:] *= 4
    late = [{"execution_date": "2026-03-02", "split_from": 1, "split_to": 4}]
    write_world(tmp_path / "cache", world.days, bars, world.symbols,
                {**world.splits, **{s: world.splits.get(s, []) + late for s in a.symbols}}, world.sic, world.types)
    b = EV.build(EV.Inputs(tmp_path / "cache", world.groups), stride=8)
    for s in F.SIGNALS:
        assert np.array_equal(a.sig[s]["row"], b.sig[s]["row"]), s
    before = a.pool["t"] < cut
    for k in ("lo5", "hi5", "atr"):                                   # printed prices of the signal day, on both sides of the split
        assert np.allclose(a.pool[k][before], b.pool[k][before], rtol=1e-6)
        assert np.allclose(a.pool[k][~before] / 4, b.pool[k][~before], rtol=1e-6)
    raw = world.bars["l"][a.names[a.pool["m"]], a.pool["t"]].astype(np.float32)
    assert (a.pool["lo5"] <= raw).all() and (a.pool["lo5"] == raw).any()                        # to the cent: no rounding left behind


# ── cut points ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_tau_is_the_equal_share_of_the_earlier_half_only(study):
    bk = study.bk
    early = bk.pool["t"] + 1 < bk.split
    share = (bk.pool["g"][early] <= 1).mean()
    assert study.cuts["zone_share"] == pytest.approx(share) and (bk.pool["G"][early] <= bk.tau).mean() == pytest.approx(share, abs=1e-4)
    fake = {k: bk.pool[k].copy() for k in ("t", "g", "G")}
    fake["g"][~early], fake["G"][~early] = 0.0, 99.0
    assert EV.gap_limit(fake, bk.split) == EV.gap_limit(bk.pool, bk.split)
    fake["G"][early] *= 2
    assert EV.gap_limit(fake, bk.split)["tau"] == pytest.approx(2 * bk.tau)
    frozen = EV.build(study.inp, tau=0.5, stride=40)
    assert frozen.tau == 0.5 != frozen.tau_from["tau"]                # a later stage reads the frozen limit, not its own


def test_NEGATIVE_the_other_cut_points_read_no_later_half_row(study):
    bk = study.bk
    fake = SimpleNamespace(pool={k: v.copy() for k, v in bk.pool.items()}, sig=bk.sig, split=bk.split, tau=bk.tau, tau_from=bk.tau_from)
    late = bk.pool["t"] + 1 >= bk.split
    for k in ("px", "lr20", "lr5", "ladr", "run63", "speed", "lo5", "hi5", "atr"):
        fake.pool[k][late] = 7.0
    assert EV.cutpoints(fake) == EV.cutpoints(bk)
    r = bk.sig["S_bear_conf"]["row"]
    r = r[~late[r]]
    far = (bk.pool["hi5"][r].astype(float) - bk.pool["px"][r]) / bk.pool["atr"][r]
    assert study.cuts["stop_k"]["short"] == pytest.approx(np.median(far), rel=1e-5)
    assert np.mean(bk.pool["run63"][r] >= study.cuts["run_first_min"]["S_bear_conf"]) == pytest.approx(1 / 3, abs=0.01)
    assert set(study.cuts["run_first_min"]) == set(study.cuts["cross_through_min"]) == {"S_bull_conf", "S_bear_conf"}


# ── controls ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_a_control_has_no_signal_of_the_same_arm_and_may_have_any_other(study):
    bk, p = study.bk, study.bk.pool
    other = 0
    for s in F.SIGNALS:
        rows, tab = bk.sig[s]["row"], study.ctrl[s]["main"]
        i, k = np.nonzero(tab >= 0)
        r, c = rows[i][::5], tab[i, k][::5]
        assert r.size > 20 and np.all(p["t"][r] == p["t"][c]) and np.all(p["m"][r] != p["m"][c]) and np.all(p["tier"][r] == p["tier"][c])
        for q in c.tolist():
            m, t = int(p["m"][q]), int(p["t"][q])
            assert not bk.own[s][m, t - 19:t + 1].any(), s
            other += any(bk.own[x][m, t - 19:t + 1].any() for x in F.SIGNALS if x != s)
    assert other > 1000                                               # C3: another arm, or a 9×30 cross, excludes nobody


def test_NEGATIVE_the_twentieth_session_back_excludes_and_the_twenty_first_does_not():
    own = np.zeros((3, 60), bool)
    own[1, 31], own[2, 30] = True, True
    assert C.recent(own, 50).tolist() == [False, True, False] and C.recent(own, 30).tolist() == [False, False, True]
    assert not C.recent(own, 29).any()                                # a signal still to come excludes nobody


def test_the_picks_are_the_base_studys_picks(study):
    bk, rng, seen = study.bk, np.random.default_rng(0), 0
    for t in rng.choice(np.arange(bk.split, bk.t1), 12, replace=False).tolist():
        a, z = int(bk.day_at[t]), int(bk.day_at[t + 1])
        d = C.day_columns(bk.pool, a, z, study.cuts)
        ok = rng.random(z - a) < 0.7
        for i in rng.choice(z - a, 20, replace=False).tolist():
            for side in ("bull", "bear"):
                rows = ("main", "above", "ge20m", "no_fin", "match_bin", "match5", "match_ind")
                got = C.pick_rows(d, i, ok, study.cuts["match_sd"], rows, side)
                for r in rows:
                    want = BC.pick({**d, "above30": d[f"above_{side}"]}, i, ok, study.cuts["match_sd"], r, 30)
                    assert got[r].tolist() == want.tolist(), (t, i, r)
                    seen += want.size
    assert seen > 500


def test_the_row_above_asks_the_state_of_its_own_side(study):
    p = study.bk.pool
    for s, over in (("S_bull_conf", True), ("R_bear", False), ("x921", True)):
        c = study.ctrl[s]["above"]
        c = c[c >= 0]
        assert c.size > 20 and np.all(p["above_bull" if over else "above_bear"][c])
    assert "above" not in study.ctrl["S_watch"]
    with pytest.raises(ValueError):
        C.pick_rows(C.day_columns(p, 0, 50, study.cuts), 0, np.ones(50, bool), study.cuts["match_sd"], ("nothing",), "bull")


# ── outcomes, by hand ───────────────────────────────────────────────────────────────────────────────────────────
def days_from(n):
    return [date(2024, 1, 1) + timedelta(days=i) for i in range(n)]


def panel(o, h, lo, c):
    p = {k: np.array([v], dtype=np.float32) for k, v in (("o", o), ("h", h), ("l", lo), ("c", c))}
    p["sessions"] = days_from(len(c))
    return p


def calm(n=12, **at):
    """A name at 100 all day every day; `at` = {"l": {3: 95}} changes single bars. The entry is the open of session 1."""
    b = {"o": [100.0] * n, "h": [101.0] * n, "l": [99.0] * n, "c": [100.0] * n}
    for k, x in at.items():
        for i, v in x.items():
            b[k][i] = v
    return panel(b["o"], b["h"], b["l"], b["c"])


def trade(p, side, line="stop", h=5, stop5=None, atr=2.0, k_same=1.5, splits=None, table_splits=None):
    """One trade, read by `hold` and by `hold_day`, which must agree."""
    stop5 = stop5 if stop5 is not None else (96.0 if side > 0 else 104.0)
    kw = dict(side=side, k_same=k_same)
    one = O.hold(p, 0, 1, h, splits or [], K.RULES, line=line, stop5=stop5, atr=atr, **kw)
    lines = K.LINES + (K.WORST_LINE,)
    day = O.hold_day(p, [0], 1, h, O.SplitTable(p["sessions"], {0: splits} if splits else {}), last_print(p["c"]), K.RULES,
                     stop5=np.array([stop5]), atr=np.array([atr]), lines=lines, **kw)[line]
    same(one, {k: v[0] for k, v in day.items()})
    return one


def same(one, day):
    assert bool(day["ok"]) == (one["status"] == "ok") and bool(day["no_stop"]) == (one["status"] == "no_stop"), one
    if one["status"] != "ok":
        assert np.isnan(day["net"]) and not day["vanished"] and not day["stopped"]
        return
    for k in O.FIELDS + ("held",):
        a, b = one[k], float(day[k])
        assert (a is None and math.isnan(b)) or a == pytest.approx(b, rel=1e-9, abs=1e-9), (k, one, b)
    for k in ("glitch", "vanished", "early_exit", "touch10", "unsplit_watch", "stopped", "spike"):
        assert bool(one[k]) == bool(day[k]), (k, one)


def test_a_bar_that_reaches_the_stop_exits_at_the_stop_and_a_bar_that_opens_through_it_at_the_open():
    t = trade(calm(l={3: 95.5}), LONG)
    assert t["stopped"] and t["held"] == 3 and t["gross"] == pytest.approx(-4.0) and t["risk"] == pytest.approx(4.0)
    t = trade(calm(o={3: 92.0}, l={3: 90.0}, c={3: 97.0}), LONG)
    assert t["stopped"] and t["gross"] == pytest.approx(-8.0)         # the open, not the stop and not the low
    assert trade(calm(l={3: 96.0}), LONG)["stopped"] and not trade(calm(l={3: 96.01}), LONG)["stopped"]                    # touched is hit
    t = trade(calm(l={1: 95.0}), LONG)
    assert t["held"] == 1 and t["gross"] == pytest.approx(-4.0)       # the entry day counts
    t = trade(calm(c={5: 103.0}, l={6: 50.0}), LONG)
    assert not t["stopped"] and t["held"] == 5 and t["gross"] == pytest.approx(3.0)             # after the hold nothing is read
    t = trade(calm(l={3: np.nan}, c={3: 95.0}), LONG)
    assert t["stopped"] and t["gross"] == pytest.approx(-4.0)         # no low on file: the close shows it was reached


def test_the_short_is_the_mirror_with_its_own_sign_and_pays_both_sides():
    t = trade(calm(h={3: 104.5}), SHORT)
    assert t["stopped"] and t["gross"] == pytest.approx(-4.0) and t["risk"] == pytest.approx(4.0)
    t = trade(calm(o={3: 108.0}, h={3: 110.0}), SHORT)
    assert t["gross"] == pytest.approx(-8.0)
    t = trade(calm(c={5: 90.0}), SHORT)
    cost = B.RULES.cost_bps + B.RULES.slip_usd / 100, B.RULES.cost_bps + B.RULES.slip_usd / 90
    assert t["gross"] == pytest.approx(10.0) and t["net"] == pytest.approx(10.0 - 100 * cost[0] - 100 * cost[1] * 0.9)
    up = trade(calm(c={5: 90.0}), LONG)
    assert up["gross"] == pytest.approx(-10.0) and up["net"] == pytest.approx(-10.0 - 100 * cost[0] - 100 * cost[1] * 0.9)
    assert t["net"] < t["gross"] and up["net"] < up["gross"]          # a cost is never a gain, on either side
    assert t["mae"] == pytest.approx(-1.0) and t["mfe"] == pytest.approx(1.0)


def test_NEGATIVE_no_trade_when_the_entry_is_at_or_through_the_stop_or_under_a_cent_away():
    for stop in (100.0, 100.5, 99.995, np.nan):
        assert {trade(calm(), LONG, line, stop5=stop)["status"] for line in K.LINES} == {"no_stop"}     # on every line, so the same trades
    for stop in (100.0, 99.5, 100.004, np.nan):
        assert {trade(calm(), SHORT, line, stop5=stop)["status"] for line in K.LINES} == {"no_stop"}
    assert trade(calm(), LONG, stop5=99.99)["status"] == "ok"         # one cent is a distance, float32 or not
    assert trade(calm(), SHORT, stop5=100.01)["status"] == "ok"
    p = calm(o={1: np.nan})
    assert trade(p, LONG)["status"] == "no_entry_bar"                 # not the same thing as no stop distance
    assert trade(calm(), LONG, "stop_same", atr=np.nan)["status"] == "no_stop" and trade(calm(), LONG, "stop", atr=np.nan)["status"] == "ok"


def test_stop_same_is_k_ranges_from_the_entry_for_both_sides():
    t = trade(calm(l={2: 96.9}), LONG, "stop_same", atr=2.0, k_same=1.5)
    assert t["stopped"] and t["gross"] == pytest.approx(-3.0) and t["dist_a"] == pytest.approx(1.5)
    assert not trade(calm(l={2: 97.1}), LONG, "stop_same", atr=2.0, k_same=1.5)["stopped"]
    t = trade(calm(h={2: 103.5}), SHORT, "stop_same", atr=2.0, k_same=1.5)
    assert t["stopped"] and t["gross"] == pytest.approx(-3.0)
    t = trade(calm(l={2: 1.0}), LONG, "hold")
    assert not t["stopped"] and t["gross"] == pytest.approx(0.0) and t["mae"] == pytest.approx(-99.0)


def test_the_worst_fill_leaves_at_the_far_end_of_the_stop_bar():
    low = K.WORST_LINE
    t = trade(calm(l={3: 91.0}), LONG, low)
    assert t["stopped"] and t["held"] == 3 and t["gross"] == pytest.approx(-9.0) and t["risk"] == pytest.approx(4.0)
    assert trade(calm(o={3: 92.0}, l={3: 90.0}, c={3: 97.0}), LONG, low)["gross"] == pytest.approx(-10.0)                  # not the open
    assert trade(calm(h={3: 109.0}), SHORT, low)["gross"] == pytest.approx(-9.0)
    assert trade(calm(l={3: np.nan}, c={3: 93.0}), LONG, low)["gross"] == pytest.approx(-7.0)
    a, b = (trade(calm(c={5: 103.0}), LONG, q) for q in ("stop", low))
    assert a == b                                                     # a trade that was not stopped is the same trade


def test_NEGATIVE_the_worst_fill_is_never_better_than_the_stop():
    n = 0
    for seed in (5, 6):
        p, splits = random_world(seed)
        table, M = O.SplitTable(p["sessions"], splits), p["c"].shape[0]
        for side in (LONG, SHORT):
            for j in range(6, 60, 5):
                with np.errstate(all="ignore"), warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    stop5 = np.nanmin(p["l"][:, j - 5:j], axis=1) if side > 0 else np.nanmax(p["h"][:, j - 5:j], axis=1)
                got = O.hold_day(p, np.arange(M), j, 10, table, last_print(p["c"]), K.RULES, side=side, stop5=stop5, atr=np.ones(M),
                                 k_same=1.0, lines=("stop", K.WORST_LINE))
                a, b = got["stop"], got[K.WORST_LINE]
                for k in ("ok", "no_stop", "stopped", "held", "glitch", "vanished"):
                    assert np.array_equal(a[k], b[k]), k              # the same trades, out on the same bar
                hit = a["stopped"]
                assert (b["gross"][hit] <= a["gross"][hit]).all() and np.array_equal(a["net"][~hit], b["net"][~hit], equal_nan=True)
                n += int((b["gross"][hit] < a["gross"][hit]).sum())
    assert n > 100


def test_NEGATIVE_a_flagged_jump_after_the_exit_keeps_the_trade_and_one_before_it_does_not():
    p = calm(l={2: 95.0}, c={4: 600.0}, h={4: 600.0})
    assert trade(p, LONG)["stopped"] and not trade(p, LONG)["glitch"]
    assert trade(p, LONG, "hold")["glitch"]                           # that line is still in the trade on day 4
    p = calm(c={2: 600.0}, h={2: 600.0}, l={4: 95.0})
    t = trade(p, LONG)
    assert t["stopped"] and t["held"] == 4 and t["glitch"]
    p = calm(h={2: 105.0}, c={4: 10.0}, l={4: 10.0})
    assert not trade(p, SHORT)["glitch"] and trade(p, SHORT, "hold")["glitch"]


def gone(*stop_bar):
    at = {k: {i: np.nan for i in range(4, 12)} for k in "ohlc"}
    for k, i, v in stop_bar:
        at[k][i] = v
    at["c"][3] = 80.0 if not stop_bar else 100.0
    return calm(**at)


def test_NEGATIVE_vanished_only_while_the_trade_is_open_and_never_minus_100_for_a_short():
    t = trade(gone(), LONG, stop5=60.0)
    assert t["vanished"] and t["early_exit"] and t["gross"] == pytest.approx(-20.0) and t["bound_gross"] == -100 and t["bound_net"] < -100
    t = trade(gone(("l", 2, 95.0)), LONG)
    assert t["stopped"] and not t["vanished"] and not t["early_exit"] and t["bound_gross"] == t["gross"] == pytest.approx(-4.0)
    t = trade(gone(), SHORT, stop5=140.0)
    assert t["vanished"] and t["gross"] == pytest.approx(20.0) and t["bound_gross"] == t["gross"] and t["bound_net"] == t["net"]


def test_a_split_inside_the_hold_or_on_the_entry_day_moves_the_stop_with_it():
    half = lambda n: [{"execution_date": str(days_from(12)[n]), "split_from": 1, "split_to": 2}]                         # noqa: E731

    def halved(frm, **at):
        p = calm(**at)
        for k in "ohlc":
            p[k][0, frm:] /= 2
        return p
    for frm in (1, 3):                                                # the entry day; the third session
        t = trade(halved(frm), LONG, splits=half(frm))
        assert not t["stopped"] and not t["glitch"] and t["gross"] == pytest.approx(0.0) and t["risk"] == pytest.approx(4.0)
        t = trade(halved(frm, l={4: 95.0}), LONG, splits=half(frm))
        assert t["stopped"] and t["gross"] == pytest.approx(-4.0)
        t = trade(halved(frm, h={4: 105.0}), SHORT, splits=half(frm))
        assert t["stopped"] and t["gross"] == pytest.approx(-4.0)
        assert trade(halved(frm), LONG, "stop_same", splits=half(frm))["dist_a"] == pytest.approx(1.5)
    assert trade(halved(3), LONG)["stopped"]                          # the same prices with no split on file are a fall


def random_world(seed, M=60, N=70):
    rng = np.random.default_rng(seed)
    c = rng.choice([0.7, 4.0, 40.0], M)[:, None] * np.exp(np.cumsum(rng.normal(0, 0.05, (M, N)), axis=1))
    o = c * np.exp(rng.normal(0, 0.03, c.shape))
    h, lo = np.maximum(o, c) * np.exp(np.abs(rng.normal(0, 0.03, c.shape))), np.minimum(o, c) * np.exp(-np.abs(rng.normal(0, 0.03, c.shape)))
    splits = {}
    for i in range(0, M, 4):
        at, to = int(rng.integers(5, N - 5)), float(rng.choice([2, 10, 0.1]))
        for a in (o, h, lo, c):
            a[i, at:] /= to
        splits[i] = [{"execution_date": str(days_from(N)[at]), "split_from": 1, "split_to": to}]
    for i in range(1, M, 4):
        for a in (o, h, lo, c):
            a[i, int(rng.integers(5, N - 5)):] *= float(rng.choice([3, 7, 0.1]))               # nobody filed it
    for i in range(2, M, 4):
        for a in (o, h, lo, c):
            a[i, int(rng.integers(10, N)):] = np.nan                  # it stops printing
    for a in (o, h, lo, c):
        a[rng.random(a.shape) < 0.01] = np.nan
    p = {k: a.astype(np.float32) for k, a in (("o", o), ("h", h), ("l", lo), ("c", c))}
    p["sessions"] = days_from(N)
    return p, splits


def test_a_whole_day_at_once_equals_one_trade_at_a_time_on_both_sides_and_all_lines():
    seen = {k: 0 for k in O.FLAGS}
    for seed in (1, 2):
        p, splits = random_world(seed)
        table, M = O.SplitTable(p["sessions"], splits), p["c"].shape[0]
        for side in (LONG, SHORT):
            for j in range(6, 70, 7):
                with np.errstate(all="ignore"), warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    stop5 = np.nanmin(p["l"][:, j - 5:j], axis=1) if side > 0 else np.nanmax(p["h"][:, j - 5:j], axis=1)
                    atr = np.nanmean(p["h"][:, j - 5:j] - p["l"][:, j - 5:j], axis=1)
                for h in (1, 5, 20):
                    day = O.hold_day(p, np.arange(M), j, h, table, last_print(p["c"]), K.RULES, side=side, stop5=stop5, atr=atr, k_same=1.8,
                                     lines=K.LINES + (K.WORST_LINE,))
                    for line in day:
                        for i in range(M):
                            one = O.hold(p, i, j, h, splits.get(i), K.RULES, side=side, line=line, stop5=stop5[i], atr=atr[i], k_same=1.8)
                            if one["status"] == "hold_open":
                                assert not day[line]["ok"][i] and not day[line]["no_stop"][i]
                                continue
                            same(one, {k: v[i] for k, v in day[line].items()})
                            for k in seen:
                                seen[k] += bool(day[line][k][i])
    assert all(n >= 5 for n in seen.values()), seen


def test_the_line_with_no_stop_is_yesterdays_outcome_for_a_long():
    p, splits = random_world(3)
    table, M, n = O.SplitTable(p["sessions"], splits), p["c"].shape[0], 0
    for j in range(6, 60, 5):
        mine = O.hold_day(p, np.arange(M), j, 10, table, last_print(p["c"]), K.RULES, side=LONG, stop5=np.full(M, 1e-9), atr=np.ones(M),
                          k_same=1.0)["hold"]
        base = BO.hold_day(p, np.arange(M), j, 10, table, last_print(p["c"]), B.RULES)
        for k in BO.FIELDS + BO.FLAGS:
            assert np.allclose(mine[k][base["ok"]], base[k][base["ok"]], equal_nan=True) and np.array_equal(mine["ok"], base["ok"]), k
        n += int(base["ok"].sum())
    assert n > 300


def test_NEGATIVE_bars_after_the_exit_change_nothing_on_the_stop_line():
    p, splits = random_world(4)
    M, rng, n = p["c"].shape[0], np.random.default_rng(0), 0
    for side in (LONG, SHORT):
        for i in range(M):
            lo, hi = np.nanmin(p["l"][i, 5:10]), np.nanmax(p["h"][i, 5:10])
            kw = dict(side=side, line="stop", stop5=lo if side > 0 else hi, atr=1.0, k_same=1.0)
            a = O.hold(p, i, 10, 20, splits.get(i), K.RULES, **kw)
            if not a.get("stopped"):
                continue
            q = {k: (v.copy() if k != "sessions" else v) for k, v in p.items()}
            for k in "ohlc":
                q[k][i, a["x"] + 1:] = rng.choice([np.nan, 1e4, 1e-3], q[k][i, a["x"] + 1:].size)
            assert O.hold(q, i, 10, 20, splits.get(i), K.RULES, **kw) == a
            n += 1
    assert n > 20


# ── trades, cells and words ─────────────────────────────────────────────────────────────────────────────────────
def test_the_counts_add_up_and_controls_are_traded_the_same_way(study):
    for side, arm in ((LONG, "S_bull_conf"), (SHORT, "S_bear_conf")):
        cx = context(study, 10, side)
        for line in K.LINES:
            on, o = cx.on(line), cx.tables[line]
            for T in R._table(on, arm).values():
                assert T["signals"] == T["no_entry"] + T["no_stop"] + T["flagged"] + T["overlap_skipped"] + T["j"].size
                assert T["j"].size > 100
                i = int(np.flatnonzero((T["ctrl"] >= 0).sum(axis=1) == 5)[0])
                assert T["XN"][i] == pytest.approx(float(o["net"][T["row"][i]]) - o["net"][T["ctrl"][i]].astype(float).mean())
                assert T["ctrl_stopped"][i] == pytest.approx(o["stopped"][T["ctrl"][i]].mean())
                for m in np.unique(T["m"])[:30]:                      # a stopped-out name stays occupied for the whole hold
                    assert np.all(np.diff(np.sort(T["j"][T["m"] == m])) >= 10)
        assert not cx.tables["hold"]["stopped"].any() and 0.1 < R._table(cx.on("stop"), arm)["later"]["stopped"].mean() < 0.9
        same_trades = [set(R._table(cx.on(q), arm)["later"]["row"].tolist()) for q in ("stop", "hold")]
        assert len(same_trades[0] ^ same_trades[1]) < 0.02 * len(same_trades[0])                # apart only where a jump came after an exit


def test_NEGATIVE_a_poor_match_withholds_the_word_from_a_planted_gain(study):
    c = one_cell(context(study, tables=planted(study, "S_bull_conf", 10, LONG, 4.0)), "S_bull_conf")
    assert c["balance"]["matched_share"] < 2 / 3 and c["word"] is None and "two thirds" in c["why"] and "no verdict word" in c["reads"]


def test_random_prices_make_no_edge_and_the_other_lines_stand_beside(study, roomy):
    c = one_cell(context(study), "S_bull_conf")
    assert c["word"] == W.NOT_SHOWN and "could only see about" in c["reads"] and "borrow" not in c["reads"], c["why"]
    assert c["hold_line"]["trades"] > 100 and c["hold_line"]["stopped_rate"] == 0 and c["own_stop"]["note"] == K.BIAS
    assert not any("word" in c[k] for k in ("hold_line", "own_stop", "worst_fill", "match5"))
    assert c["match5"]["trades"] > 100 and set(c["robust"]["rows"]) == set(K.robust_rows(K.ARM["S_bull_conf"]))
    b, own = c["later"], c["own_stop"]
    assert 0 < b["stopped_rate"] < 1 and 0 < b["ctrl_stopped_rate"] < 1 and b["cost_mean"] > 0 and b["r_mean"] is not None
    assert b["stop_gap"]["trade_median"] == pytest.approx(study.cuts["stop_k"]["long"], rel=1e-5) == b["stop_gap"]["control_median"]
    assert own["stop_gap"]["trade_median"] > own["stop_gap"]["control_median"]                  # C2: with their own stops the trades have the wider one
    assert c["worst_fill"]["trades"] == own["trades"] and c["worst_fill"]["net_mean"] < own["net_mean"]
    assert c["worst_fill"]["stopped_rate"] == pytest.approx(own["stopped_rate"]) and b["needs_r"] == pytest.approx((1 - b["win_share"]) / b["win_share"])
    other = one_cell(context(study), "S_bull_conf", primary=False)
    assert other["match5"] is None and other["worst_fill"] is None and other["later"]["level"] != b["level"] == 97.5
    assert other["own_stop"]["note"] == K.BIAS


def test_KNOWN_BIAS_the_stop_line_favours_the_wider_stop_even_on_random_prices(study):
    """These prices have no signal in them. The trades' 5-bar stop is wider than their controls' (C2), the noise of a day's low
    takes the nearer stop out more often, and each such exit costs: the `stop` line reads above zero with nothing there. With equal
    stops, or none, it reads zero. That is why §12 reads every word on `stop_same`."""
    c = one_cell(context(study), "S_bull_conf")
    own, same, none = c["own_stop"], c["later"]["XN"]["date"], c["hold_line"]["XN"]
    assert own["stopped_rate"] < own["ctrl_stopped_rate"] - 0.1 and own["XN"]["lo95"] > 0
    assert same["lo95"] < 0 < same["hi95"] and none["lo95"] < 0 < none["hi95"] and max(same["mean"], none["mean"]) < own["XN"]["mean"] / 2
    assert abs(c["later"]["stopped_rate"] - c["later"]["ctrl_stopped_rate"]) < 0.05             # equal stops are hit equally often


def no_signal_world(root, seed):
    """`world` with another seed and nothing planted: no split, no jump, no name that dies. Every price is a random walk."""
    days, rng, M = weekdays(), np.random.default_rng(seed), 241
    c = np.exp(np.cumsum(rng.normal(0.0002, 0.016, (M, len(days))), axis=1)) * rng.uniform(40, 90, M)[:, None]
    c = 30 + 0.5 * c
    o = c * np.exp(rng.normal(0, 0.006, c.shape))
    h, lo = np.maximum(o, c) * np.exp(np.abs(rng.normal(0, 0.006, c.shape))), np.minimum(o, c) * np.exp(-np.abs(rng.normal(0, 0.006, c.shape)))
    v = rng.lognormal(math.log(33e6), 0.35, c.shape) / c
    names = [f"S{i:03d}" for i in range(M - 1)]
    write_world(root, days, dict(o=o, h=h, l=lo, c=c, v=v), names + ["QQQ"], {}, dict.fromkeys(names, "2834"),
                {**dict.fromkeys(names, "CS"), "QQQ": "ETF"})
    (root.parent / "groups.json").write_text(json.dumps(dict.fromkeys(names, "28")))
    return root


SEEDS = range(1, 21)                                                  # §12: "across 20 seeds", the first twenty


def test_NEGATIVE_twenty_random_worlds_give_no_primary_cell_a_LEAD_or_an_EDGE(tmp_path, monkeypatch, roomy):
    """§12. The balance gate is open, or every cell would be withheld and the test would prove nothing."""
    monkeypatch.setattr(R, "PKG", tmp_path)
    got = []
    for seed in SEEDS:
        root = no_signal_world(tmp_path / "cache", seed)
        bk = EV.build(EV.Inputs(root, tmp_path / "groups.json"))
        cuts = EV.cutpoints(bk)
        sig = {a: bk.sig[a] for a, _ in K.PRIMARIES}
        ctrl = C.match_all(bk, sig, cuts, rows_of=lambda s: ("main", "above", "ge20m", "no_fin", "match5"))
        cx = S.Context(bk, sig, ctrl, cuts, draws=1000, sets=40, seed=K.SEED)
        cx.load(10, LONG, R.Market(root, bk, cuts).tables(10, LONG))
        for c in R.cells(cx, arms=tuple(sig), primaries=K.PRIMARIES, level_primary=K.LEVEL_PRIMARY, level_others=99.9, robust=K.robust_rows):
            got.append((seed, c["arm"], c["word"], round(c["later"]["XN"]["date"]["mean"], 3), round(c["hold_line"]["XN"]["mean"], 3),
                        round(c["own_stop"]["XN"]["mean"], 3), c["later"]["matched"], c["why"]))
        shutil.rmtree(root)
    for x in got:
        print("SEED", *x)
    assert len(got) == 40 and all(x[2] is not None and x[6] > 1000 for x in got)                # every cell was judged
    assert not [x for x in got if x[2] in (W.LEAD, W.EDGE)], got


def test_a_planted_gain_is_an_edge_for_a_long_and_a_lead_at_most_for_a_short(study, roomy):
    c = one_cell(context(study, tables=planted(study, "S_bull_conf", 10, LONG, 4.0)), "S_bull_conf")
    assert c["word"] == W.EDGE, c["why"]
    c = one_cell(context(study, 10, SHORT, planted(study, "S_bear_conf", 10, SHORT, 4.0)), "S_bear_conf", primary=False)
    assert c["word"] == W.LEAD and "before borrow" in c["why"] and c["reads"] == "LEAD (before borrow)"
    c = one_cell(context(study, 10, SHORT, planted(study, "S_bear_conf", 10, SHORT, -4.0)), "S_bear_conf", primary=False)
    assert c["word"] == W.INVERTED


def test_NEGATIVE_a_gain_on_the_5_bar_stop_alone_moves_no_word(study, roomy):
    plain = one_cell(context(study), "S_bull_conf")
    for line in (K.OWN_LINE, K.WORST_LINE):
        for gain in (50.0, -50.0):
            c = one_cell(context(study, tables=planted(study, "S_bull_conf", 10, LONG, gain, lines=(line,))), "S_bull_conf")
            assert (c["word"], c["why"]) == (plain["word"], plain["why"]) and c["word"] == W.NOT_SHOWN
    tables = planted(study, "R_bull", 10, LONG, 50.0, lines=(K.OWN_LINE,))
    words = lambda t: [(f["word"], f["why"]) for f in R.family_b(context(study, tables=t), split_rows=K.FB_SPLIT,               # noqa: E731
                                                                between=K.FB_BETWEEN, level=95.0)]
    assert words(tables) == words(None)                               # Family B neither


def test_NEGATIVE_a_gain_that_is_gone_with_no_stop_is_no_edge_and_no_lead(study, roomy):
    tables = planted(study, "S_bull_conf", 10, LONG, 4.0, lines=("stop", "stop_same"))
    for f in ("net", "gross"):
        tables["hold"][f][study.bk.sig["S_bull_conf"]["row"]] -= 2.0
    c = one_cell(context(study, tables=tables), "S_bull_conf")
    assert c["later"]["XN"]["date"]["lo"] > 0 and not c["robust"]["rows"]["hold"]["keeps_sign"]
    assert c["word"] == W.NOT_SHOWN and "robust rows" in c["why"]


def test_the_cap_of_a_short_touches_no_other_word():
    b = tree_case([1, 0] + [1] * 12 + [0, 0], [200] * 4, "name")
    say = lambda side, **kw: W.word({**b, **kw}, side=side, balance_fails=[], robust=b["robust"], placebo=b["placebo"],         # noqa: E731
                                    earlier={"XN": 1, "XG": 1}, limits=R.BR.limits())[0]
    assert say(LONG) == W.EDGE and say(SHORT) == W.LEAD
    for kw in ({"trades": 29}, {"flagged_share": 0.06}, {"xn_trim": -1}):
        assert say(LONG, **kw) == say(SHORT, **kw) != W.EDGE


def test_family_b_splits_the_same_thinned_trades_and_reads_its_own_side(study):
    cx = context(study)
    got = {f["row"]: f for f in R.family_b(cx, split_rows=K.FB_SPLIT, between=K.FB_BETWEEN, level=95.0)}
    assert all("bear" not in k for k in got) and len(got) == 11
    base = R._table(cx.on("stop"), "R_bull")["later"]
    f = got["zone: pass - fail inside R_bull"]["later"]
    assert f["a"]["trades"] + f["b"]["trades"] == base["j"].size and min(f["a"]["trades"], f["b"]["trades"]) > 30
    assert all(f["word"] in (W.ADDS, W.TAKES_AWAY, W.NOT_SHOWN, W.TOO_SMALL, None) for f in got.values())
    short = R.family_b(context(study, 10, SHORT), split_rows=K.FB_SPLIT, between=K.FB_BETWEEN, level=95.0)
    assert len(short) == 7 and all("bear" in f["row"] and "before borrow" in f["reads"] for f in short)


def test_the_family_flags_by_hand():
    pool = {"zone": np.array([1, 0, -1], np.int8), "runner": np.array([0, 1, -1], np.int8), "trend_bull": np.array([1, 0, 0], np.int8), "trend_bear": np.array([0, 1, 0], np.int8),
            "vs_qqq": np.array([0.1, 0.0, np.nan]), "vol_rec": np.array([1.01, 1.0, np.nan]), "run63": np.array([30.0, 29.9, np.nan]),
            "speed": np.array([0.7, 0.69, np.nan])}
    cuts = {"run_first_min": {"S_bull_conf": 30.0, "S_bear_conf": 29.0}, "cross_through_min": {"S_bull_conf": 0.7, "S_bear_conf": 0.1}}
    say = lambda name, arm: EV.flag(pool, cuts, name, arm, [0, 1, 2]).tolist()                   # noqa: E731
    assert say("runner", "ND_bull_conf") == [0, 1, -1]
    assert say("zone", "R_bull") == [1, 0, -1] and say("e50", "S_bull_conf") == [1, 0, 0] and say("e50", "S_bear_conf") == [0, 1, 0]
    for name in ("rs_qqq", "vol_recovery", "run_first", "cross_through"):
        assert say(name, "S_bull_conf") == [1, 0, -1], name
    assert say("run_first", "S_bear_conf") == [1, 1, -1]              # the bear mirror has its own cut


def test_the_side_rows_named_in_the_prereg(study):
    rows = R.side_rows(context(study)) + R.side_rows(context(study, 10, SHORT))
    names = {(r["row"], r["arm"]) for r in rows}
    assert {("true_turn", a) for a in K.CONF_ARMS} | {("quiet_watch", a) for a in K.WATCH_ARMS} <= names
    assert {(r, a) for a in K.SIDE_ARMS for r in ("no_unfiled_x2", "adr_only", "match_bin", "match5", "match_ind", "above", "ge20m",
                                                  "no_fin")} <= names
    assert not any("word" in r for r in rows)
    cx = context(study)
    p, r = cx.pool, cx.sig["S_bull_conf"]["row"]
    assert 0 < p["turn_bull"][r].mean() < 1 and p["turn_bull"][cx.sig["R_bull"]["row"]].all()   # a fresh turn is a true turn


def test_the_years_add_up_to_the_cells_and_say_where_the_cut_points_came_from(study):
    cx = context(study)
    rows = R.year_rows(cx)
    assert {r["arm"] for r in rows} == {"S_bull_conf", "ND_bull_conf", "PT_bull_conf"} and [r["year"] for r in rows[:10]] == list(K.YEARS)
    assert {r["arm"] for r in R.year_rows(context(study, 10, SHORT))} == {"S_bear_conf", "ND_bear_conf", "PT_bear_conf"}
    assert not any("word" in r for r in rows)
    for arm, line in ((a, q) for a in ("S_bull_conf", "ND_bull_conf", "PT_bull_conf") for q in ("stop_same", "stop")):
        stop = cx.on(line)
        T, mine = R._table(stop, arm), [r for r in rows if (r["arm"], r["line"]) == (arm, line)]
        assert len(mine) == 10
        assert sum(r["trades"] for r in mine) == sum(t["j"].size for t in T.values())
        y = next(r for r in mine if r["year"] == 2024)
        at = cx.year_of[T["later"]["j"]] == 2024
        r_ = T["later"]["R"][at]
        assert y["r_mean"] == pytest.approx(r_.mean()) == y["R"]["mean"] and y["win_r"] == pytest.approx(r_[r_ > 0].mean())
        assert y["loss_r"] == pytest.approx(r_[r_ <= 0].mean()) and y["loss_r"] < 0 and y["stopped_rate"] == pytest.approx(T["later"]["stopped"][at].mean())
        down = np.maximum(-T["later"]["mae"][at], 0)
        assert y["down_pct"] == pytest.approx([np.percentile(down, 50), np.percentile(down, 90)]) and y["down_r"][1] >= y["down_r"][0] >= 0
        assert y["R"]["lo95"] < y["r_mean"] < y["R"]["hi95"]
        assert ("worst_net" in y) == (arm != "PT_bull_conf" and line == "stop")
        if "worst_net" in y:
            assert y["worst_net"] < y["net_mean"] and y["worst_r"] < y["r_mean"] and y["stress_net"] < y["net_mean"]
        assert {r["year"]: r["learned_here"] for r in mine} == {**{q: "yes" for q in range(2017, 2022)}, 2022: "in part",
                                                                **{q: "no" for q in range(2023, 2027)}}
        none = S.year_row(stop, S.joined(T), 2016)                    # as 2017 on the real panel, where 252 bars end in 2018
        assert none["trades"] == 0 and none["r_mean"] is None and none["R"]["lo"] is None and none["needs_r"] is None


def test_the_break_even_line():
    got = S.win_loss([4.0, -1.0, -1.0, -1.0, -1.0])
    assert got["win_share"] == 0.2 and got["needs_r"] == pytest.approx(4.0) and got["r_mean"] == pytest.approx(0.0) and got["win_r"] == 4.0
    assert S.win_loss([-1.0, 0.0])["needs_r"] is None and S.win_loss([])["win_share"] is None
    assert REP._wins(got) == "20% (needs 4.0R)" and REP._wins(S.win_loss([])) == "n/a"


def test_the_chart_cases_are_chosen_by_rule_failures_with_winners():
    rows = [{**dict.fromkeys(R.CASE_KEYS, 0), "R": float(r), "entry_day": f"d{i:03d}", "symbol": "A", "controls": ["B"], "AN": 1.0}
            for i, r in enumerate(np.random.default_rng(0).permutation(200))]
    got = R.chart_cases(rows)
    assert [x["R"] for x in got["lowest"]] == list(range(30)) and [x["R"] for x in got["highest"]] == list(range(199, 169, -1))
    assert len(got["random"]) == 30 == len({x["R"] for x in got["random"]}) and got == R.chart_cases(rows)
    assert all(set(x) == set(R.CASE_KEYS) for part in got.values() for x in part)               # symbols, days and prices; no bars
    assert np.mean([x["R"] for x in got["random"]]) == pytest.approx(100, abs=40)
    assert [len(R.chart_cases(rows[:5])[k]) for k in got] == [5, 5, 5]


def test_one_hold_and_side_is_in_memory_at_a_time(study):
    cx = context(study)
    cx.on("stop").placebo(10)
    cx.load(5, LONG, study.tables[5, LONG])
    assert cx.on("hold").out == {5: study.tables[5, LONG]["hold"]} and not cx._p2
    with pytest.raises(KeyError):
        cx.on("stop").usable(10)


# ── the state walk ──────────────────────────────────────────────────────────────────────────────────────────────
def test_the_walk_by_hand():
    conf, ended, wide = (np.zeros(20, bool) for _ in range(3))
    conf[7], ended[9], conf[10] = True, True, True
    assert WK.after_early(conf, ended, 7, 5) == ("same_bar", 7) and WK.after_early(conf, ended, 3, 5) == ("confirmed_later", 7)
    assert WK.after_early(conf, ended, 2, 5) == ("confirmed_later", 7) and WK.after_early(conf, ended, 1, 5) == ("neither", None)
    assert WK.after_early(conf, ended, 8, 5) == ("invalidated_first", None) and WK.after_early(conf, ended, 17, 5) == ("too_few_bars", None)
    wide[8] = True
    assert WK.after_conf(ended, wide, 7, 5) == "invalidated" and WK.after_conf(ended, wide, 7, 1) == "expired"
    assert WK.after_conf(ended, wide, 10, 5) == "valid" and WK.after_conf(ended, wide, 15, 5) == WK.CUT
    assert WK.after_conf(ended, wide, 9, 5) == "valid"                # the signal's own bar is not after it


def test_the_walk_of_the_synthetic_study_adds_up_and_pairs_the_same_episodes(study):
    w = WK.walks(study.inp, study.bk, study.bk.sig)
    s = WK.summary(w)
    p, bk = study.bk.pool, study.bk
    for side, early, conf in (("long", "S_bull_early", "S_bull_conf"), ("short", "S_bear_early", "S_bear_conf")):
        later = {x: int((p["t"][bk.sig[x]["row"]] + 1 >= bk.split).sum()) for x in (early, conf)}
        x = s[side]
        assert x["early_signals"] == later[early] == sum(x[k] for k in (WK.SAME, WK.LATER, WK.ENDED, WK.NEITHER, WK.CUT))
        assert all(sum(b.values()) == later[conf] for b in x["conf"].values()) and min(x[WK.SAME], x[WK.LATER], x[WK.ENDED]) > 0
        assert x["conf"]["10"]["invalidated"] > x["conf"]["5"]["invalidated"] > 0
        assert x["waiting_cost_close_mean"] > 0                       # a close further along is what a confirmation is
    for e in w[LONG]["early"]:
        if e[1] == WK.LATER and e[2] >= 0:
            assert p["m"][e[0]] == p["m"][e[2]] and 1 <= p["t"][e[2]] - p["t"][e[0]] <= 5 and e[2] in bk.sig["S_bull_conf"]["row"]
    cx = context(study)
    got = WK.paired(cx.on("stop"), w)
    assert 0 < got["both_traded"] <= got["episodes"] and got["side"] == "long" and "word" not in got
    assert got["net_diff"]["mean"] == pytest.approx(got["early_net"] - got["conf_net"], abs=1e-6)


# ── the stages and the freeze ───────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def desk(tmp_path, monkeypatch):
    """A small cache folder, an output folder and copies of the code, all free to change."""
    code, skip = tmp_path / "backend", shutil.ignore_patterns("__pycache__")
    for name in ("st_cross", "luk_mod"):
        shutil.copytree(BACKEND / "studies" / name, code / "studies" / name, ignore=skip)
    (code / "short_term_cross").mkdir()
    for f in R.ENGINE_FILES:
        shutil.copy(BACKEND / "short_term_cross" / f, code / "short_term_cross" / f)
    for name, p in (("HERE", "studies/luk_mod"), ("BASE", "studies/st_cross"), ("PKG", "short_term_cross")):
        monkeypatch.setattr(R, name, code / p)
    monkeypatch.setattr(R, "check_closure", lambda: None)             # pytest itself is loaded here; see the subprocess test
    cache, out = tmp_path / "cache", tmp_path / "out"
    write_world(cache, [date(2026, 1, 5), date(2026, 1, 6)], {k: np.ones((1, 2)) for k in "ohlcv"}, ["AAA"], {}, {"AAA": "2834"}, {"AAA": "CS"})
    out.mkdir()
    for f in R.RULE_FILES:
        (out / f).write_text("rules\n")
    (out / "deviations.md").write_text("# Deviations\n")
    monkeypatch.setenv("STUDY_COMMIT", "a" * 40)
    monkeypatch.setenv("STUDY_IMAGE_ID", "sha256:b")
    d = SimpleNamespace(code=code, cache=cache, out=out)
    d.main = lambda *a, now=SUNDAY: R.main([*a, "--cache", str(cache), "--out", str(out)], now=now)

    def sized():
        (out / "cutpoints.json").write_text("{}")
        R.write_json(out / "sizing.json", {"stride": None, "cutpoints_sha256": R.sha256(out / "cutpoints.json"),
                                           "code": {k: R.sha256(p) for k, p in R.frozen_code().items()}})
    d.sized = sized
    return d


CHANGED = [f"studies/{s}/{p.name}" for s in ("st_cross", "luk_mod") for p in sorted((BACKEND / "studies" / s).glob("*.py"))] \
    + [f"short_term_cross/{f}" for f in R.ENGINE_FILES]


@pytest.mark.parametrize("name", CHANGED + ["out/prereg.md", "out/run.sh", "out/cutpoints.json", "cache/panel/c.npy",
                                            "cache/massive/splits.json.gz", "cache/massive/sic/AAA.json"])
def test_NEGATIVE_one_changed_byte_in_either_study_stops_it(desk, name, monkeypatch):
    ran = []
    for s in ("events", "analyze", "report"):
        monkeypatch.setattr(R, s, lambda *_a, s=s: ran.append(s))
    desk.sized()
    assert desk.main("freeze") == 0 and desk.main("run") == 0 and ran == ["events", "analyze", "report"]
    p = (desk.code / name) if name in CHANGED else (desk.out.parent / name)
    p.write_bytes(p.read_bytes() + b" ")
    ran.clear()
    assert desk.main("run") == 7 and ran == []


def test_NEGATIVE_the_guards_of_the_freeze(desk, monkeypatch):
    for stage in ("events", "analyze", "report", "run"):
        assert desk.main(stage) == 7                                  # no freeze
    assert desk.main("freeze") == 6                                   # no size
    desk.sized()
    for key, value in (("STUDY_COMMIT", "a" * 40 + "-dirty"), ("STUDY_COMMIT", ""), ("STUDY_IMAGE_ID", " ")):
        with monkeypatch.context() as mp:
            mp.setenv(key, value)
            assert desk.main("freeze") == 7
    s = json.loads((desk.out / "sizing.json").read_text())
    R.write_json(desk.out / "sizing.json", {**s, "stride": 20})
    assert desk.main("freeze") == 6
    R.write_json(desk.out / "sizing.json", s)
    (desk.code / "studies/luk_mod/extra.py").write_text("X = 1\n")
    assert desk.main("freeze") == 7                                   # a file that was not there at `size`
    (desk.code / "studies/luk_mod/extra.py").unlink()
    assert desk.main("freeze") == 0 and desk.main("freeze") == 7 and desk.main("size") == 7
    with (desk.out / "deviations.md").open("a") as fh:
        fh.write("- 2027-01-01 the reason\n")
    assert desk.main("freeze") == 0
    at = lambda *a: datetime(2026, 12, 30, *a, tzinfo=R.ET)                                      # noqa: E731
    assert all(desk.main(s, now=at(9, 30)) == 2 for s in R.STAGES)
    assert desk.main("events", "--stride", "20") == 3 and desk.main("size", "--stride", "1") == 3 and desk.main("nothing") == 3


CHAIN = """
import json, socket, sys
from datetime import datetime
def refuse(*a, **k): raise AssertionError("socket")
socket.socket.connect = refuse
from short_term_cross import vendor as V
V.BOOT_DRAWS, V.PLACEBO_SETS = 60, 10
from studies.luk_mod import run as R
now, cache, out = datetime(2026, 12, 27, 12, tzinfo=R.ET), sys.argv[1], sys.argv[2]
code = {}
for stage in ("size", "freeze", "run"):
    code[stage] = R.main([stage, "--cache", cache, "--out", out], now=now)
    if stage == "size":
        code["outcomes_in_size"] = [m for m in R.READS_OUTCOMES if m in sys.modules]
code["files"] = sorted(R.BR.loaded_app_files())
code["bad"] = sorted({m.split(".")[0] for m in sys.modules} & {"fastapi", "yfinance", "pymongo", "requests", "setups", "sepa", "push", "trading", "chart_maps"})
code["again"] = R.main(["size", "--stride", "4", "--cache", cache, "--out", out], now=now)
print("RESULT " + json.dumps(code))
"""


def test_the_whole_chain_in_a_fresh_python(world, tmp_path):          # noqa: F811
    """size, freeze, run on the synthetic world: exit 0, only frozen files loaded, no provider, every table written."""
    out, cache = tmp_path / "out", renamed(world, tmp_path / "cache")
    out.mkdir()
    for f in R.RULE_FILES:
        (out / f).write_text("rules\n")
    r = subprocess.run([sys.executable, "-B", "-c", CHAIN, str(cache), str(out)], cwd=BACKEND, capture_output=True, text=True,
                       env={**os.environ, "STUDY_COMMIT": "a" * 40, "STUDY_IMAGE_ID": "sha256:b"})
    assert "RESULT " in r.stdout, r.stdout[-2000:] + r.stderr[-3000:]
    got = json.loads(r.stdout.split("RESULT ")[1])
    assert (got["size"], got["freeze"], got["run"]) == (0, 0, 0), r.stdout[-2000:] + r.stderr[-2000:]
    assert got["outcomes_in_size"] == [] and got["bad"] == []
    assert got["again"] == 7                                          # the guard fires: outcomes are loaded by now
    frozen = json.loads((out / "freeze.json").read_text())
    assert set(got["files"]) <= set(frozen["files"]) and {"studies/luk_mod/outcomes.py", "studies/st_cross/stats.py"} <= set(got["files"])
    res, sizes = json.loads((out / "results.json").read_text()), json.loads((out / "sizing.json").read_text())
    assert [(c["arm"], c["h"]) for c in res["cells"]] == [(a, h) for a in K.ARM for h in K.HORIZONS]
    assert len(res["family_b"]) == 54 and len(res["cells"]) + len(res["family_b"]) == 2 + res["n_other_cells"] == 123
    top = [c for c in res["cells"] if c["primary"]]
    assert [(c["arm"], c["h"], c["later"]["level"]) for c in top] == [("S_bull_conf", 10, 97.5), ("ND_bull_conf", 10, 97.5)]
    assert {round(c["later"]["level"], 3) for c in res["cells"] if not c["primary"]} == {99.959} == {round(f["later"]["level"], 3) for f in res["family_b"]}
    assert all(c["side"] == "long" or (c["word"] != W.EDGE and "before borrow" in c["reads"]) for c in res["cells"])
    by_arm, cases = (json.loads((out / f).read_text()) for f in ("headline_trades.json", "chart_cases.json"))
    assert set(by_arm) == set(cases["arms"]) == set(res["hand_check"]) == {"S_bull_conf", "ND_bull_conf"}
    assert all(c["later"]["trades"] == len(by_arm[c["arm"]]) > 30 and len(res["hand_check"][c["arm"]]) == 30 for c in top)
    for a, x in cases["arms"].items():
        assert [len(v) for v in x.values()] == [30, 30, 30] and x["lowest"][0]["R"] <= x["highest"][-1]["R"]
        assert all(t["line"] == "stop" for v in x.values() for t in v) and {t["line"] for t in by_arm[a]} == {"stop_same"}
        assert all("2022-01-20" <= t["signal_day"] < t["entry_day"] <= t["exit_day"] for v in x.values() for t in v)
    trades = [t for v in by_arm.values() for t in v]
    assert all(t["signal_day"] < t["entry_day"] and t["stop"] < t["entry"] and t["symbol"] not in t["controls"] for t in trades)
    assert all(t["gross"] == pytest.approx(100 * (t["stop"] / t["entry"] - 1), abs=1e-3) or t["gross"] < 100 * (t["stop"] / t["entry"] - 1)
               for t in trades if t["stopped"])
    assert len(res["years"]) == 120 and [r["line"] for r in res["years"][:20]] == ["stop_same"] * 10 + ["stop"] * 10 and len(res["paired"]) == 6 and len(res["date_shift"]) == 12 and set(res["walk"]) == {"long", "short"}
    assert sizes["signals"]["S_bull_conf"]["later"] == top[0]["later"]["signals"]
    text, st = (out / "report.md").read_text(), (out / "sizing.md").read_text()
    assert "2 primary tests, 121 others" in text and "no edge" not in text and "bounce" not in text.lower()
    assert text.index("cut points only") < text.index("Are the controls like the trades?") < text.index("could only see about") < text.index("**Result:")
    assert all(s in text for s in ("before borrow", "State walk", "`stop_same`", "calibrated by frequency", "Both stops are ours", K.BIAS, "Every word is read with equal stops", "Year by year", "cut points were learned here",
                                    "needs over 4R per win", "not verified anywhere here", "`stop_low`"))
    assert "Tests: 2 primary at 97.5%, 121 others" in st and "no outcome" not in st.lower().replace("before any outcome", "")
    m = json.loads((out / "measured.json").read_text())
    assert m["word_line"] == "stop_same" and set(m["lines"]) == {"S_bull_conf", "ND_bull_conf"} and len(m["primaries"]) == 2 and m["shas"]["formula.py"] == R.sha256(STUDY / "formula.py")
    for f in ("results.json", "measured.json", "sizing.json", "headline_trades.json", "chart_cases.json"):
        assert "NaN" not in (out / f).read_text()


@pytest.mark.parametrize("ancestors,names,code", [("cheetah-market-app-api-1\\n", "cheetah-market-app-api-1\\n", 0), ("", "", 0),
                                                  ("some-job\\n", "", 4), ("", "stx-study\\n", 4)])
def test_the_launcher_starts_nothing_beside_another_study(tmp_path, ancestors, names, code):
    """On a fake docker and a fake git: the real ones are never called."""
    script = RESEARCH / K.STUDY / "run.sh"
    if not script.exists():
        pytest.skip("the study folder is not on this machine")
    fake, log = tmp_path / "bin", tmp_path / "log"
    fake.mkdir()
    for name, text in (("docker", FAKE_DOCKER), ("git", "#!/bin/sh\necho abc\n")):
        (fake / name).write_text(text)
        (fake / name).chmod(0o755)
    env = {"PATH": f"{fake}:/usr/bin:/bin", "FAKE_LOG": str(log), "FAKE_ANCESTORS": ancestors, "FAKE_NAMES": names, "STX_S": str(tmp_path),
           "STX_WT": str(tmp_path), "STX_FAKE_DOW": "6", "STX_FAKE_HM": "1200"}
    r = subprocess.run(["bash", str(script), "smoke"], env=env, capture_output=True, text=True)
    assert r.returncode == code, r.stderr
    runs = [x for x in log.read_text().splitlines() if x.startswith("run ")]
    assert len(runs) == (1 if code == 0 else 0)
    for x in runs:
        assert f"--name {K.CONTAINER} --network none" in x and " cheetah-api:lukmod-study-20261231 python -B -m studies.luk_mod.run size" in x
        assert "STUDY_IMAGE_ID=sha256:fake" in x and "STUDY_COMMIT=abc-dirty" in x and "--pull never" in x


def test_the_study_files_import_no_app_module():
    allowed = {"__future__", "argparse", "collections", "copy", "datetime", "json", "math", "numpy", "os", "pandas", "pathlib", "platform",
               "short_term_cross", "studies", "sys", "time", "typing"}
    for p in STUDY.glob("*.py"):
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            names = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module] if isinstance(n, ast.ImportFrom) and not n.level else []
            assert {x.split(".")[0] for x in names} <= (allowed if p.name != "formula.py" else {"__future__", "numpy", "short_term_cross"}), p.name


# ── the named cases ─────────────────────────────────────────────────────────────────────────────────────────────
def json_bars(seed=7, n=420):
    o, h, lo, c, v = walk_bars(seed, n)
    days, d = [], date(2025, 5, 1)
    while len(days) < n:
        days += [d] if d.weekday() < 5 else []
        d += timedelta(days=1)
    return [{"date": x.isoformat(), "open": a, "high": b, "low": e, "close": f, "volume": g} for x, a, b, e, f, g in zip(days, o, h, lo, c, v)]


def test_the_cases_table_shows_every_bar_and_resolves_only_what_is_over(tmp_path, capsys):
    rows = json_bars()
    (tmp_path / "MRNA.json").write_text(json.dumps(rows[::-1]))
    (tmp_path / "cuts.json").write_text(json.dumps({"tau": 0.33}))
    lo, hi = rows[300]["date"], rows[-1]["date"]
    assert CA.main([str(tmp_path / "MRNA.json"), "--cuts", str(tmp_path / "cuts.json"), "--from", lo, "--to", hi]) == 0
    text = capsys.readouterr().out
    assert text.startswith("# MRNA, ") and sum(line.startswith("| 202") and line.count("|") == 19 for line in text.splitlines()) == 120
    assert "bull confirmed *" in text and " R, " in text and "before borrow" in text
    r = CA.read(rows, {"tau": 0.33})
    for k in range(260, 420):
        for side in (LONG, SHORT):
            t = CA.stop_trade(r, k, side, 20)
            if k == 419:
                assert t["status"] == "waiting"
            elif t["status"] == "ok":
                assert t["stopped"] or k + 20 <= 419                  # a hold that is not over is only settled by its stop
    assert any(CA.stop_trade(r, k, LONG, 20)["status"] == "open" for k in range(400, 419))
    cut = CA.read(rows[:350], {"tau": 0.33})                          # the same bars with the future cut off
    assert all(np.array_equal(cut["st"][k], r["st"][k][:350], equal_nan=True) for k in cut["st"])


def test_NEGATIVE_cases_without_cut_points_read_no_n_arm_and_short_histories_give_no_signal():
    rows = json_bars(8)
    text = CA.text("X", rows, lo=rows[240]["date"], hi=rows[-1]["date"])
    assert "PT arms not read" in text and "N_bull_conf" not in text and "under 252 bars" in text
    assert "| S_bull" not in CA.text("X", rows[:252], lo="2000-01-01", hi="2100-01-01")
    with pytest.raises(ValueError):
        CA.load(rows + rows[-1:])
    assert CA.text("X", []).endswith("No bar with a close in the file.\n")
