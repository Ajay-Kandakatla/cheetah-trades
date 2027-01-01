"""LUK-MODIFIED on high-beta stocks (prereg 2027-01-01): studies/luk_mod_hb on made-up prices.

No real price is read, no network is reachable and nothing here is a result. The worlds come from `lean.world` with seeds 201 and up:
never 1 to 20, which are kept for the one run of `lean`, and no test asserts or prints what a world with no signal in it reads.
"""
from __future__ import annotations

import ast
import copy
import importlib.util
import json
import math
import os
import re
import shutil
import socket
import subprocess
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from short_term_cross import vendor as V
from studies.luk_mod import const as PK
from studies.luk_mod import controls as PC
from studies.luk_mod import events as EV
from studies.luk_mod import formula as F
from studies.luk_mod import outcomes as O
from studies.luk_mod import run as R
from studies.luk_mod import stats as PS
from studies.luk_mod import verdict as W
from studies.luk_mod_hb import beta as BT
from studies.luk_mod_hb import cohort as CO
from studies.luk_mod_hb import const as K
from studies.luk_mod_hb import lean as L
from studies.luk_mod_hb import measure as M
from studies.luk_mod_hb import report as REP
from studies.luk_mod_hb import run as H
from studies.st_cross import const as B
from studies.st_cross import run as BR
from studies.st_cross import stats as BS

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_luk_mod_study import random_world                                                     # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
STUDY = BACKEND / "studies" / "luk_mod_hb"
RESEARCH = Path("/Users/ajay/clinet-test/eod-audits/research")
SUNDAY = datetime(2026, 12, 27, 12, 0, tzinfo=BR.ET)
LONG, SHORT = PK.LONG, PK.SHORT
PARENT, RET30 = "parent", "ret30"
CUTS_TEXT = """{
 "cross_through_min": {
  "S_bear_conf": 0.6787539720535278,
  "S_bull_conf": 0.6227318048477173
 },
 "earlier_signals": {
  "S_bear_conf": 104452,
  "S_bull_conf": 111445
 },
 "match_sd": {
  "ladr": 0.596446134216903,
  "lnpx": 1.1432103848310518,
  "lr20": 0.05539955678620257,
  "lr5": 0.0501487401490382
 },
 "price_bands": [
  23.18000030517578,
  58.709999084472656
 ],
 "run_first_min": {
  "S_bear_conf": 12.789717674255371,
  "S_bull_conf": 7.198234558105469
 },
 "split_entry": "2022-01-21",
 "stop_k": {
  "long": 1.7624388464093976,
  "short": 1.849465296728285
 },
 "tau": 0.3328358301408399,
 "zone_bars": 3024065,
 "zone_share": 0.3422525640156544
}
"""
CUTS = json.loads(CUTS_TEXT)


@pytest.fixture(autouse=True)
def _no_socket(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("the study must not open a socket")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def app_module(path):
    """One app file by its path, without the package around it."""
    spec = importlib.util.spec_from_file_location("app_" + Path(path).stem, BACKEND / path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ── the numbers ─────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("name", sorted(K.SOURCES))
def test_a_copied_number_equals_its_source_line(name):
    path, line, there = K.SOURCES[name]
    text = (BACKEND / path).read_text(encoding="utf-8").splitlines()[line - 1]
    assert text.startswith(f"{there} = "), text
    assert ast.literal_eval(re.split(r"\s+#", text.split(" = ", 1)[1])[0]) == getattr(K, name)


def test_the_choices_of_the_prereg_are_pinned():
    assert len(K.ARMS) == 12 and set(K.ARMS) <= set(PK.ARM) and K.COHORTS == ("B15", "B20", "BT20", "ADR5") and K.ADR_MIN == 5.0
    assert K.N_OTHER_CELLS == 167 == 4 * 13 * 3 - 1 + 12 and H.LEVEL_OTHERS == pytest.approx(99.970, abs=5e-4)
    assert [(r.key, r.cohort, r.arm, r.h, r.match) for r in K.HEADLINES] == [("H1", "B15", "ND_bull_conf", 10, PARENT), ("H2", "B15", "ND_bull_conf", 10, RET30)]
    assert [r.label for r in K.HEADLINES] == ["Ajay's limits", "relaxed match, chosen on counts only before any outcome"]
    assert K.LEVEL_HEADLINE == 97.5 and BS.bonferroni_level(K.N_HEADLINES) == pytest.approx(98.75)
    assert (B.MATCH_RET_SD, K.RET30, K.MARK_MAX, K.LEAN_SE, K.LEAN_NO_WORD) == (0.20, 0.30, 0.10, 2, 2) and K.LEAN_SEEDS == tuple(range(1, 21))
    assert not set(K.SHAPE_SEEDS) & set(K.LEAN_SEEDS) and len(K.PARENT_SHA) == 25 and (K.FLOOR_USD, K.FLOOR_PCT, K.REGIME_BARS) == (0.02, 0.2, 200)
    assert "round(float(b), 2)" in (BACKEND / "sepa/beta.py").read_text(encoding="utf-8").splitlines()[85] and K.BETA_DP == 2


def noisy(seed, n=700, beta=1.4, missing=0.05):
    """Sessions, closes of a stock that misses some days, and SPY's returns per session."""
    rng = np.random.default_rng(seed)
    b = rng.normal(0, 0.011, n)
    c = 50 * np.exp(np.cumsum(beta * b + rng.normal(0, 0.02, n)))
    q = np.flatnonzero(rng.random(n) >= missing)
    bench = b.copy()
    bench[0] = np.nan
    return q, c[q], bench, 400 * np.exp(np.cumsum(b))


def frame(q, c):
    return pd.DataFrame({"close": c}, index=pd.to_datetime("2020-01-01") + pd.to_timedelta(np.asarray(q), unit="D"))


def test_beta_is_the_apps_beta_on_names_with_missing_days_through_several_cut_dates():
    app, seen = app_module("sepa/beta.py"), 0
    for seed, beta in enumerate((0.3, 1.1, 1.5, 2.4)):
        q, c, bench, spy = noisy(seed, beta=beta)
        got, lr = BT.run_beta(q, c, bench), app.log_returns(frame(np.arange(spy.size), spy))
        for k in (40, 251, 252, 253, 300, 411, 500, q.size - 1):
            want = app.beta_from_frame(frame(q[:k + 1], c[:k + 1]), lr)
            assert (want is None and math.isnan(got[k])) or want == got[k], (seed, k)
            seen += want is not None
    assert seen >= 24


def apps_categories():
    """`categories` of chart_maps/high_beta_tab.py, read from the file: importing the tab would load the whole app."""
    tree = ast.parse((BACKEND / "chart_maps/high_beta_tab.py").read_text(encoding="utf-8"))
    body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "categories"]
    assert len(body) == 1
    number = lambda x: float(x) if x is not None and math.isfinite(x) else None                  # noqa: E731
    ns = {"math": math, "B15_MIN": K.B15_MIN, "B20_MIN": K.B20_MIN, "TOP_PCT": K.TOP_PCT, "FILTER_LABELS": defaultdict(str), "_f": number}
    exec(compile(ast.Module([ast.parse("from __future__ import annotations").body[0], *body], []), "tab", "exec"), ns)                   # noqa: S102
    return ns["categories"]


def test_the_top_share_is_the_tabs_with_ties():
    cat, rng = apps_categories(), np.random.default_rng(3)
    days = [np.round(rng.normal(1.1, 0.4, n), 1) for n in (1, 2, 4, 5, 6, 33, 200)]
    beta, day_at = np.concatenate(days), np.concatenate([[0], np.cumsum([x.size for x in days])])
    inside, cut = BT.top_share(beta, day_at, K.TOP_PCT)
    for t, x in enumerate(days):
        cats, block = cat({str(i): v for i, v in enumerate(x)})
        mine = inside[day_at[t]:day_at[t + 1]]
        assert cut[t] == block["top20"]["cut_beta"] and mine.sum() == block["top20"]["n"] >= block["top20"]["k"]
        assert [bool(v) for v in mine] == ["top20" in cats.get(str(i), ()) for i in range(x.size)]
    assert inside.sum() > sum(max(1, math.ceil(x.size / 5)) for x in days)                      # ties were in


def test_NEGATIVE_unrated_names_change_neither_the_count_nor_the_cut_of_the_top_share():
    beta = np.array([1.0, 2.0, 3.0, 1.5, 0.5])
    a, cut = BT.top_share(beta, [0, 5], 20.0)
    b, cut_b = BT.top_share(np.concatenate([beta, np.full(7, np.nan)]), [0, 12], 20.0)
    assert cut[0] == cut_b[0] == 3.0 and b[:5].tolist() == a.tolist() and not b[5:].any()
    none, cut = BT.top_share(np.full(4, np.nan), [0, 4, 4], 20.0)
    assert not none.any() and np.isnan(cut).all()


def test_NEGATIVE_251_returns_are_unrated_and_252_are_rated_and_a_flat_benchmark_rates_nobody():
    q, c, bench, _ = noisy(5, n=253, missing=0)
    got = BT.run_beta(q, c, bench)
    assert np.isnan(got[:252]).all() and np.isfinite(got[252])
    assert np.isnan(BT.run_beta(q[1:], c[1:], bench)).all()           # one bar fewer: nowhere, and never 0
    assert np.isnan(BT.run_beta(q, c, np.zeros(253))).all() and np.isnan(BT.run_beta(q, c, np.full(253, np.nan))).all()
    bk = SimpleNamespace(pool={"beta": np.full(6, np.nan), "adr_pct": np.full(6, np.nan)}, day_at=np.array([0, 6]))
    assert not any(m.any() for m in CO.masks(bk).values())


def test_the_cut_is_taken_on_the_rounded_beta_as_in_the_app():
    app, (q, _, bench, spy) = app_module("sepa/beta.py"), noisy(6, missing=0)
    lr = app.log_returns(frame(np.arange(spy.size), spy))
    for raw, b15, b20 in ((1.4949, False, False), (1.4951, True, False), (1.9949, True, False), (1.9951, True, True)):
        c = 50 * np.exp(raw * np.nan_to_num(np.cumsum(np.nan_to_num(bench))))
        got = BT.run_beta(q, c, bench)
        assert got[-1] == app.beta_from_frame(frame(q, c), lr) == round(raw, 2)
        m = CO.masks(SimpleNamespace(pool={"beta": got[-1:], "adr_pct": np.array([1.0])}, day_at=np.array([0, 1])))
        assert (bool(m["B15"][0]), bool(m["B20"][0])) == (b15, b20)
    assert round(1.495, K.BETA_DP) >= K.B15_MIN > round(1.4949, K.BETA_DP)


# ── the synthetic study ─────────────────────────────────────────────────────────────────────────────────────────
N_NAMES, SEED = 300, 204


def rewrite(root, change):
    """Change the bars, tickers, types and splits of a made-up world on disk."""
    import gzip
    w = SimpleNamespace(bars={f: np.load(root / "panel" / f"{f}.npy") for f in "ohlcv"}, symbols=json.loads((root / "panel/symbols.json").read_text()), splits={})
    types = root / "massive" / "types" / f"{PK.SPAN_START}.json.gz"
    with gzip.open(types, "rt") as fh:
        w.types = json.load(fh)
    change(w)
    for f, x in w.bars.items():
        np.save(root / "panel" / f"{f}.npy", x.astype(np.float32))
    (root / "panel/symbols.json").write_text(json.dumps(w.symbols))
    with gzip.open(types, "wt") as fh:
        json.dump(w.types, fh)
    with gzip.open(root / "massive" / "splits.json.gz", "wt") as fh:
        json.dump({"splits": w.splits}, fh)
    return w


def plant(w):
    """A high-beta name that dies, one with an unfiled jump, one with a filed split, and an ETF with beta 3."""
    lr = np.diff(np.log(w.bars["c"]), axis=1)
    spy = lr[w.symbols.index("SPY")]
    beta = np.array([np.polyfit(spy, x, 1)[0] for x in lr[:N_NAMES]])
    last = w.bars["c"][:N_NAMES].min(axis=1)
    good = [i for i in np.argsort(np.abs(beta - 1.9)).tolist() if last[i] > 8][:3]
    w.gone, w.jump, w.split = (w.symbols[i] for i in good)
    days = [d.isoformat() for d in L.sessions()]
    w.t_gone, w.t_jump, w.t_split = (days.index(d) for d in ("2024-05-01", "2023-06-01", "2023-03-01"))
    for f in "ohlcv":
        w.bars[f][good[0], w.t_gone:] = np.nan
    for f in "ohlc":
        w.bars[f][good[1], w.t_jump:] *= 6
        w.bars[f][good[2], w.t_split:] /= 2
    w.bars["v"][good[1], w.t_jump:] /= 6
    w.bars["v"][good[2], w.t_split:] *= 2
    w.splits[w.split] = [{"execution_date": days[w.t_split], "split_from": 1, "split_to": 2}]
    etf = {f: w.bars[f][:1].copy() for f in "ohlcv"}
    c = 50 * np.exp(np.concatenate([[0.0], np.cumsum(3 * spy)]))
    for f, k in (("o", 1.0), ("h", 1.02), ("l", 0.98), ("c", 1.0)):
        etf[f][0] = c * k
    etf["v"][0] = 3e7 / c
    w.bars = {f: np.vstack([x, etf[f]]) for f, x in w.bars.items()}
    w.symbols.append("ETF3")
    w.types["ETF3"] = {"type": "ETF"}


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    """One dollar-volume tier, or a market this small would have no controls."""
    mp = pytest.MonkeyPatch()
    mp.setattr(L, "DOLLARS", (22e6,))
    root = L.world(tmp_path_factory.mktemp("hb") / "cache", SEED, N_NAMES)
    mp.undo()
    w = rewrite(root, plant)
    return SimpleNamespace(root=root, **vars(w))


@pytest.fixture(scope="module")
def study(made):
    inp = EV.Inputs(made.root, R.PKG / "groups.json")
    bk = EV.build(inp, tau=CUTS["tau"])
    CO.attach(bk, inp)
    of = CO.masks(bk)
    vws = CO.views(bk, of)
    cxs = {c: CO.contexts(vw, CUTS, draws=200, sets=40, relaxed=c == "B15") for c, vw in vws.items()}
    market = R.Market(made.root, bk, CUTS)
    full = {(10, side): market.tables(10, side) for side in (LONG, SHORT)}
    full[10, LONG][K.WORST_SAME] = M.worst_same(market, 10, LONG, full[10, LONG]["stop_same"])
    return SimpleNamespace(inp=inp, bk=bk, of=of, vws=vws, cxs=cxs, market=market, full=full, years=np.array([d.year for d in inp.sessions]))


def stand(study, cohort="B15", limit=PARENT, side=LONG, tables=None, ctrl=None):
    """A context of one cohort and match with the 10-session tables loaded; nothing of the shared one is changed."""
    cx = copy.copy(study.cxs[cohort][limit])
    if ctrl is not None:
        cx.ctrl = ctrl
    cx.load(10, side, M.cut_tables(tables or study.full[10, side], study.vws[cohort].rows))
    return cx


def planted(study, rows, gain, side=LONG, lines=None):
    """The full tables with `gain` percent added to some rows, on the lines named (all when none is)."""
    out = {line: {k: v.copy() for k, v in x.items()} for line, x in study.full[10, side].items()}
    for line in lines or out:
        for f in ("gross", "net", "stress", "bound_gross", "bound_net"):
            out[line][f][rows] += gain
    return out


def signal_rows(study, arm=K.BASE):
    return study.bk.sig[arm]["row"]


def lean_stub(count=(0, 0), xn=0.0, se=0.001):
    """A finished lean.json with planted numbers: no world was worked out for it."""
    line = lambda: {"xn": xn, "xn_se": se, "xg": xn, "xg_se": se}                                # noqa: E731
    lines = lambda: {q: line() for q in PK.LINES}                                                # noqa: E731
    rows = {r.key: {**L.judged([W.LEAD] * n + [W.NOT_SHOWN] * (20 - n)), **line(), "lines": lines()} for r, n in zip(K.HEADLINES, count)}
    cells = [{"cohort": c, "arm": a, "h": h, "lines": lines() if a != L.TQ_ADDS else {"stop_same": line()}}
             for c in K.COHORTS for a in (*K.ARMS, K.TQ, L.TQ_ADDS) for h in PK.HORIZONS]
    return {"seeds": list(K.LEAN_SEEDS), "rows": rows, "cells": cells, "contraction_copied": True,
            "shape": {"real": dict(K.SHAPE_REAL), "reached": dict(K.SHAPE_REAL), "set": L.SHAPE}}


OPEN = {"H1": {"coverage": None, "lean": None, "matched_share": 1.0}, "H2": {"coverage": None, "lean": None, "matched_share": 1.0}}


def heads(study, tables=None, held=None, lean=None, ctrl=None):
    """{"H1": row, "H2": row} as `run` makes them."""
    lean, out = lean or lean_stub(), {}
    for row in K.HEADLINES:
        cx = stand(study, limit=row.match, tables=tables, ctrl=(ctrl or {}).get(row.key))
        cell = H.cell_rows(cx, "B15", (K.BASE,), ((K.BASE, 10),), {})[0]
        out[row.key] = H.headline(cx, row, cell, {"rows": held or OPEN}, lean)
    return out


@pytest.fixture
def roomy(monkeypatch):
    """A market this small matches few trades; the words are tested with the parent's gates open."""
    monkeypatch.setattr(B, "MATCHED_MIN", 0.01)
    monkeypatch.setattr(B, "BALANCE_MAX", 5.0)


def same(a, b):
    """Two results of the study, equal to the last digit."""
    clean = lambda x: json.dumps(BR._finite(x), default=BR._plain, sort_keys=True)               # noqa: E731
    return clean(a) == clean(b)


# ── who is in ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_every_cohort_row_has_the_apps_beta_and_adr(study, made):
    beta, adr = app_module("sepa/beta.py"), app_module("sepa/adr.py")
    p, bk = study.bk.pool, study.bk
    lr = beta.log_returns(frame(np.arange(len(study.inp.sessions)), made.bars["c"][made.symbols.index("SPY")].astype(float)))
    rng = np.random.default_rng(0)
    for r in rng.choice(p["m"].size, 60, replace=False).tolist() + np.flatnonzero(p["m"] == bk.symbols.index(made.split))[::150].tolist():
        nm, t = EV.Name(study.inp, int(bk.names[p["m"][r]])), int(p["t"][r])
        k, a = int(np.searchsorted(nm.q, t)), next(a for a, z in nm.runs if nm.q[a] <= t <= nm.q[z - 1])
        bars = pd.DataFrame({"high": nm.h[a:k + 1], "low": nm.l[a:k + 1]})
        assert p["beta"][r] == beta.beta_from_frame(frame(nm.q[a:k + 1], nm.c[a:k + 1]), lr) and p["adr_pct"][r] == adr.adr_pct(bars)
    assert np.isfinite(p["beta"]).all() and np.array_equal(study.of["ADR5"], p["adr_pct"] >= 5.0)


def cut_off(study, t):
    """The panel as it stood at the close of session t, and the table through that day with this study's columns taken away."""
    known = {s: [x for x in xs if x["execution_date"] <= study.inp.iso[t]] for s, xs in study.inp.splits.items()}
    inp = SimpleNamespace(panel={f: np.asarray(x)[:, :t + 1] for f, x in study.inp.panel.items()}, symbols=study.inp.symbols, splits=known, ord=study.inp.ord[:t + 1],
                          sessions=study.inp.sessions[:t + 1])
    n = int(study.bk.day_at[t + 1])
    bk = EV.Book()
    bk.names, bk.M = study.bk.names, study.bk.M
    bk.pool = {k: x[:n] for k, x in study.bk.pool.items() if k not in ("beta", "adr_pct", "tq", "tq20")}
    bk.day_at = study.bk.day_at[:t + 2]
    return inp, bk, n


def test_NEGATIVE_no_bar_after_the_signal_close_changes_a_beta_a_cohort_a_flag_or_a_regime(study):
    reg = CO.regime(study.inp)
    for t in (700, 1411, 2200):
        inp, bk, n = cut_off(study, t)
        CO.attach(bk, inp)
        got = CO.masks(bk)
        assert n > 20000
        for k in ("beta", "adr_pct", "tq", "tq20"):                   # also of the name whose split is still to come
            assert np.array_equal(bk.pool[k], study.bk.pool[k][:n], equal_nan=True), k
        assert all(np.array_equal(got[c], study.of[c][:n]) for c in K.COHORTS)
        assert np.array_equal(CO.regime(inp), reg[:t + 1])


def test_NEGATIVE_a_rewritten_future_changes_no_earlier_row(study, made, tmp_path):
    t, root = 1900, tmp_path / "cache"
    shutil.copytree(made.root, root)

    def junk(w):
        w.splits = made.splits
        rng = np.random.default_rng(1)
        for f in "ohlcv":                                             # SPY and QQQ too
            w.bars[f][:, t + 1:] *= np.exp(rng.normal(0, 0.3, w.bars[f][:, t + 1:].shape))
    rewrite(root, junk)
    inp = EV.Inputs(root, R.PKG / "groups.json")
    bk = EV.build(inp, tau=CUTS["tau"])
    CO.attach(bk, inp)
    of, n = CO.masks(bk), int(study.bk.day_at[t + 1])
    assert int(bk.day_at[t + 1]) == n
    for k in bk.pool:
        assert np.array_equal(bk.pool[k][:n], study.bk.pool[k][:n], equal_nan=bk.pool[k].dtype.kind == "f"), k
    assert all(np.array_equal(of[c][:n], study.of[c][:n]) for c in K.COHORTS)
    assert np.array_equal(CO.regime(inp)[:t + 2], CO.regime(study.inp)[:t + 2])                 # the entry of t + 1 is read at the close of t
    assert not np.array_equal(of["B15"][n:n + 20000], study.of["B15"][n:n + 20000])


def test_NEGATIVE_returns_before_a_restart_never_enter_a_beta(study, made):
    bk, p = study.bk, study.bk.pool
    rows = np.flatnonzero(p["m"] == bk.symbols.index(made.jump))
    rows = rows[np.argsort(p["t"][rows])]
    t = p["t"][rows].astype(int)
    assert not np.any((t >= made.t_jump) & (t < made.t_jump + 252)) and made.t_jump + 252 in t                            # 252 bars of its own first
    nm, bench = EV.Name(study.inp, int(bk.names[bk.symbols.index(made.jump)])), CO.bench_returns(study.inp)
    after = nm.q >= made.t_jump
    first = rows[t == made.t_jump + 252][0]
    assert p["beta"][first] == BT.run_beta(nm.q[after], nm.c[after], bench)[252]
    assert not bk.jump252[rows[(t >= made.t_jump) & (t < made.t_jump + 400)]].any()
    c = nm.c.copy()
    c[~after] *= np.exp(np.random.default_rng(0).normal(0, 0.1, int((~after).sum())))
    assert BT.run_beta(nm.q[after], c[after], bench)[252] == p["beta"][first]


def test_NEGATIVE_an_etf_with_beta_3_is_in_no_cohort_and_a_broken_spy_stops_the_study(study, made, tmp_path):
    i = made.symbols.index("ETF3")
    nm = EV.Name(study.inp, i)
    assert BT.run_beta(nm.q, nm.c, CO.bench_returns(study.inp))[-1] == pytest.approx(3.0, abs=0.02) and "ETF3" not in study.bk.symbols and i not in study.bk.names
    for change in (lambda w: w.symbols.__setitem__(w.symbols.index("SPY"), "SPX"), lambda w: w.bars["c"][w.symbols.index("SPY")].__setitem__(900, np.nan)):
        root = tmp_path / str(len(list(tmp_path.iterdir())))
        shutil.copytree(made.root, root)
        rewrite(root, change)
        with pytest.raises(BR.Stop) as e:
            CO.bench_returns(EV.Inputs(root, R.PKG / "groups.json"))
        assert e.value.code == 6


def test_a_dead_name_is_in_until_it_stops_and_its_trades_are_kept_and_flagged(study, made):
    m, vw = study.bk.symbols.index(made.gone), study.vws["B15"]
    t = vw.pool["t"][vw.pool["m"] == m]
    assert t.size > 100 and made.t_gone - 30 < t.max() < made.t_gone
    o = M.cut_tables(study.full[10, LONG], vw.rows)["hold"]
    late = np.flatnonzero((vw.pool["m"] == m) & (vw.pool["t"] + 1 > made.t_gone - 10) & (vw.pool["t"] + 1 < made.t_gone))
    late = late[~o["no_stop"][late]]                                  # an open through the 5-bar stop is no trade, dead name or not
    assert late.size > 4 and o["ok"][late].all() and o["vanished"][late].all() and np.isfinite(o["net"][late]).all()


def test_a_trade_whose_name_leaves_the_cohort_runs_to_its_own_exit(study):
    vw, cx, mk, seen = study.vws["B15"], stand(study), study.market, 0
    T = R._table(cx.on("stop_same"), K.BASE)["later"]
    inside = set(zip(vw.pool["m"].tolist(), vw.pool["t"].tolist()))
    for r, m, j, net in zip(T["row"].tolist(), T["m"].tolist(), T["j"].tolist(), T["AN"].tolist()):
        if all((m, t) in inside for t in range(j, j + 9)):
            continue
        one = O.hold(mk.panel, m, j, 10, study.inp.splits.get(study.bk.symbols[m]), PK.RULES, side=LONG, line="stop_same", stop5=vw.pool["lo5"][r],
                     atr=vw.pool["atr"][r], k_same=CUTS["stop_k"]["long"])
        assert one["net"] == pytest.approx(net, abs=1e-4)
        seen += 1
    assert seen > 20


def test_a_table_cut_to_a_cohort_is_the_table_of_the_view(study, made):
    for side in (LONG, SHORT):
        got, want = R.Market(made.root, study.vws["B20"], CUTS).tables(10, side), M.cut_tables(study.full[10, side], study.vws["B20"].rows)
        for line in got:
            assert all(np.array_equal(got[line][f], want[line][f], equal_nan=got[line][f].dtype.kind == "f") for f in got[line]), line


# ── controls ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_every_control_is_in_the_cohort_on_the_same_session(study):
    for c, vw in study.vws.items():
        assert np.array_equal(vw.rows, np.flatnonzero(study.of[c])) and np.all(np.diff(vw.pool["t"]) >= 0)
        for limit, cx in study.cxs[c].items():
            for arm, tabs in cx.ctrl.items():
                for row, tab in tabs.items():
                    i, n = np.nonzero(tab >= 0)
                    r, x = cx.sig[arm]["row"][i], tab[i, n]
                    assert np.all(vw.pool["t"][r] == vw.pool["t"][x]) and np.all(vw.pool["m"][r] != vw.pool["m"][x]), (c, arm, row)
                    assert study.of[c][vw.rows[x]].all() and study.of[c][vw.rows[r]].all()
    vw, p = study.vws["B15"], study.vws["B15"].pool
    used = study.cxs["B15"][PARENT].ctrl[K.BASE]["main"]
    used = used[used >= 0]
    assert used.size > 100 and (p["beta"][used] >= 1.5).all()
    moving = [m for m in np.unique(p["m"][used]).tolist() if (study.bk.pool["beta"][study.bk.pool["m"] == m] < 1.5).any()]
    assert moving                                                     # some of them were under 1.5 on another day, and were not used then


def test_NEGATIVE_a_signal_on_a_day_outside_the_cohort_still_keeps_the_name_out_for_20_sessions(study):
    vw = study.vws["B15"]
    own, p = vw.own[K.BASE], vw.pool
    assert own is study.bk.own[K.BASE]
    tab = study.cxs["B15"][RET30].ctrl[K.BASE]["main"]
    for x in tab[tab >= 0].tolist():
        m, t = int(p["m"][x]), int(p["t"][x])
        assert not own[m, t - 19:t + 1].any()
    inside = np.zeros_like(own)
    rows = vw.sig[K.BASE]["row"]
    inside[p["m"][rows], p["t"][rows]] = True
    assert own.sum() > inside.sum()                                   # there are such signals, and they matter:
    forgetful = copy.copy(vw)
    forgetful.own = {**vw.own, K.BASE: inside}
    assert not np.array_equal(CO.match(forgetful, CUTS, RET30, (K.BASE,))[K.BASE]["main"], tab)


def test_a_view_of_everybody_is_the_parents_study(study):
    everybody = CO.view(study.bk, np.ones(study.bk.pool["m"].size, dtype=bool))
    arms = ("S_bull_conf", K.BASE)
    sig = {a: study.bk.sig[a] for a in arms}
    want, got = PC.match_all(study.bk, sig, CUTS, rows_of=PK.match_rows), CO.match(everybody, CUTS, PARENT, arms)
    assert all(np.array_equal(got[a][r], want[a][r]) for a in arms for r in want[a])
    cells = []
    for bk, ctrl, tables in ((study.bk, want, study.full[10, LONG]), (everybody, got, M.cut_tables(study.full[10, LONG], everybody.rows))):
        cx = PS.Context(bk, {a: bk.sig[a] for a in arms}, ctrl, CUTS, draws=100, sets=20, seed=PK.SEED)
        cx.load(10, LONG, tables)
        cells.append(R.cells(cx, arms=arms, primaries=PK.PRIMARIES, level_primary=97.5, level_others=99.9, robust=PK.robust_rows))
    assert same(*cells)


def plain_pick(vw, r, row, limit):
    """The match of prereg §5.1 by a plain loop over the names of that day."""
    p, sd = vw.pool, CUTS["match_sd"]
    t, m = int(p["t"][r]), int(p["m"][r])
    a, z = int(vw.day_at[t]), int(vw.day_at[t + 1])
    d = PC.day_columns(p, a, z, CUTS) if row == "match_bin" else None
    got = []
    f = lambda k, x: float(p[k][x])                                                              # noqa: E731
    for x in range(a, z):
        if x == r or vw.own[K.BASE][p["m"][x], t - 19:t + 1].any() or p["tier"][x] != p["tier"][r]:
            continue
        dr, da = (f("lr20", x) - f("lr20", r)) / sd["lr20"], (f("ladr", x) - f("ladr", r)) / sd["ladr"]
        near = abs(dr) <= limit and abs(da) <= 0.30
        if row == "match_bin":
            near = d["band"][x - a] == d["band"][r - a] and d["bin"][x - a] == d["bin"][r - a]
        near = near and {"above": bool(p["above_bull"][x]), "ge20m": bool(p["ge20m"][x] and p["ge20m"][r]), "no_fin": not p["fin"][x] and not p["fin"][r],
                         "match5": abs(f("lr5", x) - f("lr5", r)) / sd["lr5"] <= 0.20, "match_ind": p["grp"][x] == p["grp"][r] >= 0}.get(row, True)
        if near:
            dp = (math.log(f("px", x)) - math.log(f("px", r))) / sd["lnpx"]
            got.append((dr * dr + da * da + dp * dp, int(p["m"][x]), x))
    assert m == p["m"][r]
    return [x for *_, x in sorted(got)[:5]]


def test_each_headline_row_has_its_own_limit_and_the_parents_order_of_the_nearest(study):
    vw = study.vws["B15"]
    rows, seen = vw.sig[K.BASE]["row"], 0
    for limit, width in ((PARENT, 0.20), (RET30, 0.30)):
        tabs = study.cxs["B15"][limit].ctrl[K.BASE]
        assert set(tabs) == {"main", "ge20m", "no_fin", "above", "match_bin", "match5", "match_ind"}
        for i in np.random.default_rng(1).choice(rows.size, 60, replace=False).tolist():
            for row, tab in tabs.items():
                want = plain_pick(vw, int(rows[i]), row, width)
                assert tab[i][tab[i] >= 0].tolist() == want, (limit, row, i)
                seen += len(want)
    assert seen > 200
    a, b = (study.cxs["B15"][q].ctrl[K.BASE]["main"] for q in (PARENT, RET30))
    assert (b >= 0).any(axis=1).sum() > (a >= 0).any(axis=1).sum() and np.array_equal(study.cxs["B15"][PARENT].ctrl[K.BASE]["match_bin"], study.cxs["B15"][RET30].ctrl[K.BASE]["match_bin"])
    assert np.array_equal(PC.match_all(vw, {K.BASE: vw.sig[K.BASE]}, CUTS, rows_of=PK.match_rows)[K.BASE]["main"], a)
    assert set(study.cxs["B15"]) == {PARENT, RET30} and all(set(study.cxs[c]) == {PARENT} for c in ("B20", "BT20", "ADR5"))


def test_NEGATIVE_the_parents_limit_is_back_after_the_block_also_after_an_error(study):
    with CO.ret_limit(RET30):
        assert B.MATCH_RET_SD == 0.30
    assert B.MATCH_RET_SD == 0.20
    with pytest.raises(ZeroDivisionError):
        with CO.ret_limit(RET30):
            1 / 0
    assert B.MATCH_RET_SD == 0.20
    with pytest.raises(ValueError), CO.ret_limit("0.25"):
        pass
    vw = study.vws["B15"]
    CO.match(vw, CUTS, RET30, (K.BASE,))
    assert all(np.array_equal(x, study.cxs["B15"][PARENT].ctrl[K.BASE][r]) for r, x in CO.match(vw, CUTS, PARENT, (K.BASE,))[K.BASE].items())


def test_NEGATIVE_every_robust_and_side_row_of_H2_stands_on_its_own_match(study):
    empty = lambda limit: {K.BASE: {r: np.full_like(x, -1) for r, x in study.cxs["B15"][limit].ctrl[K.BASE].items()}}    # noqa: E731
    pick = lambda x: {"robust": x["robust"], "side": x["side_rows"], "split": x["split"], "over": x["later"]["XN"], "match5": x["match5"]}                     # noqa: E731
    base = heads(study)
    assert same(pick(base["H2"]), pick(heads(study, ctrl={"H1": empty(PARENT)})["H2"]))
    blank = heads(study, ctrl={"H2": empty(RET30)})
    assert same(pick(base["H1"]), pick(blank["H1"]))
    for row in ("above", "ge20m", "no_fin"):
        assert base["H2"]["robust"]["rows"][row]["n"] > base["H1"]["robust"]["rows"][row]["n"] > blank["H2"]["robust"]["rows"][row]["n"] == 0
    sides = {k: {r["row"]: r["matched"] for r in x["side_rows"]} for k, x in (("H1", base["H1"]), ("H2", base["H2"]), ("blank", blank["H2"]))}
    assert set(sides["H2"]) == {"match_bin", "match5", "match_ind", "no_unfiled_x2", "adr_only"} and set(sides["blank"].values()) == {0}
    assert sides["H2"]["match5"] > sides["H1"]["match5"] and sides["H2"]["match_bin"] == sides["H1"]["match_bin"] > 0
    with pytest.raises(KeyError):
        R._table(stand(study, limit=RET30).on("stop_same"), "S_bull_conf")


def test_H2_changes_nothing_in_H1_and_the_trades_are_the_same(study):
    first = lambda: H.cell_rows(stand(study), "B15", (K.BASE, "S_bull_conf"), ((K.BASE, 10),), {})                       # noqa: E731
    before, both = first(), heads(study)
    assert same(before, first()) and same(both["H1"]["later"], before[0]["later"])
    H.check_same_trades(both["H1"], both["H2"])
    assert both["H1"]["later"]["matched"] < both["H2"]["later"]["matched"]
    with pytest.raises(BR.Stop) as e:
        H.check_same_trades(both["H1"], {"later": {**both["H2"]["later"], "r_mean": 9.0}})
    assert e.value.code == 7


# ── outcomes beside the parent's ────────────────────────────────────────────────────────────────────────────────
def test_the_worst_fill_of_the_equal_stop_by_hand_on_both_sides_and_through_a_split():
    seen = {"split": 0, "stopped": 0, "lower": 0}
    for seed, side in ((5, LONG), (6, SHORT)):
        p, splits = random_world(seed)
        MM, t0, t1 = p["c"].shape[0], 6, 55
        t, m = (x.ravel() for x in np.meshgrid(np.arange(t0, t1 + 1), np.arange(MM), indexing="ij"))
        rng = np.random.default_rng(seed)
        px = np.nan_to_num(p["c"][m, t], nan=1.0).astype(np.float64)
        pool = {"m": m.astype(np.int32), "t": t, "atr": (px * rng.uniform(0.02, 0.06, m.size)).astype(np.float32), "lo5": (px * 0.95).astype(np.float32), "hi5": (px * 1.05).astype(np.float32)}
        bk = SimpleNamespace(pool=pool, day_at=np.searchsorted(t, np.arange(72)), t0=t0, t1=t1)
        fin = np.isfinite(p["c"])
        mk = SimpleNamespace(bk=bk, panel=p, cuts=CUTS, table=O.SplitTable(p["sessions"], splits), last=fin.shape[1] - 1 - np.argmax(fin[:, ::-1], axis=1))
        k = CUTS["stop_k"][PK.SIDE_NAME[side]]
        plain = O.of_pool(p, pool, bk.day_at, t0, t1, 10, mk.table, mk.last, PK.RULES, side=side, k_same=k)["stop_same"]
        low = M.worst_same(mk, 10, side, plain)
        assert np.array_equal(low["ok"], plain["ok"]) and np.array_equal(low["no_stop"], plain["no_stop"])
        for f in ("stopped", "held", "vanished", "glitch"):
            assert np.array_equal(low[f], plain[f]), f                # the same trades, out on the same bar
        out = ~plain["stopped"] & plain["ok"]
        assert np.allclose(low["net"][out], plain["net"][out], atol=1e-4)
        hit = plain["stopped"]
        assert (low["gross"][hit] <= plain["gross"][hit] + 1e-4).all()
        seen["lower"] += int((low["gross"][hit] < plain["gross"][hit] - 1e-3).sum())
        for r in np.flatnonzero(plain["ok"])[::7].tolist():
            i, j, mine = int(m[r]), int(t[r]) + 1, splits.get(int(m[r]))
            turn = O.split_factor(mine, p["sessions"][j - 1], p["sessions"][j])
            stop = float(p["o"][i, j]) * turn - side * k * float(pool["atr"][r])
            one = O.hold(p, i, j, 10, mine, PK.RULES, side=side, line=PK.WORST_LINE, stop5=stop, atr=float(pool["atr"][r]), k_same=k)
            assert one["status"] == "ok" and one["net"] == pytest.approx(float(low["net"][r]), abs=1e-3) and one["stopped"] == low["stopped"][r]
            seen["split"] += turn != 1.0
            seen["stopped"] += one["stopped"]
        for i, x in splits.items():                                   # the entry day of each split itself
            j = [str(d) for d in p["sessions"]].index(x[0]["execution_date"])
            r = np.flatnonzero((m == i) & (t == j - 1))
            if r.size and plain["ok"][r[0]]:
                seen["split"] += 1
                assert low["dist_a"][r[0]] == pytest.approx(k, rel=1e-4)
    assert min(seen.values()) >= 3, seen


def test_TQ_and_TQ20_by_plain_loops(study):
    bk, p = study.bk, study.bk.pool
    seen = {"tq": 0, "tq20": 0, "apart": 0}
    for m in (3, 77, 191):
        nm = EV.Name(study.inp, int(bk.names[m]))
        assert len(nm.runs) == 1
        e = {n: V.ema_series(nm.c, n) for n in (9, 21, 50)}
        for r in np.flatnonzero(p["m"] == m)[::23].tolist():
            k = int(p["k"][r])
            up = lambda n, back: e[n][k] > e[n][k - back]                                        # noqa: B023, E731
            base = nm.c[k] > e[50][k] and up(9, 5) and up(21, 5)
            assert (p["tq"][r], p["tq20"][r]) == (int(base and up(50, 5)), int(base and up(50, 20))), (m, k)
            seen["tq"] += int(p["tq"][r])
            seen["tq20"] += int(p["tq20"][r])
            seen["apart"] += int(p["tq"][r] != p["tq20"][r])
    assert min(seen.values()) > 3, seen


def test_NEGATIVE_a_flat_line_or_a_close_on_it_is_no_uptrend():
    flat = np.full(300, 50.0)
    assert not (CO._trend(flat, flat, flat)[0][60:] == F.YES).any()
    up = 50 * 1.01 ** np.arange(300)
    tq, slow = CO._trend(up * 1.01, up * 0.99, up)
    assert (tq[60:] == F.YES).all() and (slow[75:] == F.YES).all() and tq[20] == F.UNKNOWN and slow[60] == F.UNKNOWN
    c, e = up.copy(), F.ema(up, 50)
    c[200] = e[199]                                                   # the line of that bar is then the same number
    assert F.ema(c, 50)[200] == pytest.approx(c[200]) and CO._trend(c * 1.01, c * 0.99, c)[0][200] == F.NO


def test_the_filter_comes_before_the_thinning(study):
    cx = stand(study, "ADR5")
    on = M.tq_context(cx, cx.pool["tq"]).on("stop_same")
    got = {h: T["row"] for h, T in R._table(on, K.BASE).items()}
    rows = cx.sig[K.BASE]["row"]
    keep = rows[cx.pool["tq"][rows] == F.YES]
    want = PS.trades(cx.on("stop_same"), keep, cx.ctrl[K.BASE]["main"][cx.pool["tq"][rows] == F.YES])
    after = {h: T["row"][cx.pool["tq"][T["row"]] == F.YES] for h, T in R._table(cx.on("stop_same"), K.BASE).items()}
    assert all(np.array_equal(got[h], want[h]["row"]) for h in got) and got["later"].size > after["later"].size > 50
    assert np.array_equal(cx.sig[K.BASE]["row"], rows)                # the context it came from is as it was


def test_does_TQ_add_splits_the_same_thinned_trades(study):
    cx = stand(study, "ADR5")
    T, got = R._table(cx.on("stop_same"), K.BASE)["later"], M.tq_rows(cx, 95.0)
    flag = cx.pool["tq"][T["row"]]
    assert got["later"]["a"]["trades"] == (flag == F.YES).sum() > 50 and got["later"]["b"]["trades"] == (flag == F.NO).sum() > 50
    assert got["later"]["XN"]["diff"] == pytest.approx(np.nanmean(T["XN"][flag == F.YES]) - np.nanmean(T["XN"][flag == F.NO]))
    assert got["word"] in (None, W.ADDS, W.TAKES_AWAY, W.NOT_SHOWN, W.TOO_SMALL)


# ── the columns beside a cell ───────────────────────────────────────────────────────────────────────────────────
def test_the_columns_beside_a_cell_by_hand(study):
    cx = stand(study, limit=RET30)
    on = cx.on("stop_same")
    T = R._table(on, K.BASE)["later"]
    got, o = M.more(on, T), cx.tables["stop_same"]
    ctrl = [o["net"][[c for c in x if c >= 0]].astype(float).mean() for x in T["ctrl"].tolist() if max(x) >= 0]
    hit = (T["ctrl"] >= 0).any(axis=1)
    assert got["control_net"] == pytest.approx(np.mean(ctrl)) and got["own_net_matched"] - got["control_net"] == pytest.approx(np.nanmean(T["XN"]))
    assert got["own_net_unmatched"] == pytest.approx(T["AN"][~hit].mean()) and got["unmatched"] == (~hit).sum() > 0
    assert got["one_control"] == pytest.approx(((T["ctrl"] >= 0).sum(axis=1)[hit] == 1).mean())
    down = np.maximum(-T["mae"], 0)
    assert got["down_pct"] == pytest.approx([np.percentile(down, 50), np.percentile(down, 90)]) and got["down_r"][1] == pytest.approx(np.percentile(down / T["risk"], 90))
    for name, x in (("beta", cx.pool["beta"]), ("stop_pct", o["risk"])):
        mine, theirs = x[T["row"][hit]].astype(float), np.array([x[[c for c in y if c >= 0]].astype(float).mean() for y in T["ctrl"][hit].tolist()])
        g = got[name]
        assert (g["trade_mean"], g["control_mean"], g["trade_median"], g["control_median"]) == pytest.approx((mine.mean(), theirs.mean(), np.median(mine), np.median(theirs)))
        assert g["std_diff"] == pytest.approx((mine.mean() - theirs.mean()) / math.sqrt((mine.var() + theirs.var()) / 2)) and g["marked"] == (abs(g["std_diff"]) > 0.10)
    assert got["R_block"]["mean"] == pytest.approx(T["R"].mean()) and got["R_block"]["clusters"] == np.unique((T["j"] - study.bk.split) // 20).size
    none = M.more(on, PS.subset(T, np.zeros(T["j"].size, bool)))
    assert none["own_net_matched"] is None and none["down_pct"] == [None, None] and none["beta"]["std_diff"] is None and none["marks"] == []


def test_a_gap_over_the_limit_marks_the_row_and_leaves_the_word(study, roomy):
    x, rows, ctrl = np.array([2.0, 3.0, 1.0, 2.2, np.nan]), [0, 1], [[2, 3], [3, 4]]
    g = CO.gap(x, rows, ctrl)
    assert (g["trade_mean"], g["control_mean"]) == pytest.approx((2.5, 1.9)) and g["marked"]    # the unknown control is left out
    assert not CO.gap(np.array([1.0, 3.0, 1.0, 3.01]), [0, 1], [[2], [3]])["marked"] and not CO.gap(x, [], np.zeros((0, 5)))["marked"]
    plain = heads(study)["H2"]
    skew = copy.copy(study)
    wide = {c: copy.copy(v) for c, v in study.vws.items()}
    pool = {**wide["B15"].pool, "beta": wide["B15"].pool["beta"].copy()}
    pool["beta"][wide["B15"].sig[K.BASE]["row"]] += 1.0
    cxs = {}
    for limit, cx in study.cxs["B15"].items():
        cxs[limit] = copy.copy(cx)
        cxs[limit].pool = pool
    skew.cxs = {**study.cxs, "B15": cxs}
    got = heads(skew)["H2"]
    assert "beta not balanced" in got["more"]["marks"] and (got["word"], got["why"]) == (plain["word"], plain["why"])


def test_matched_beside_unmatched_by_hand(study):
    on = stand(study).on("stop_same")
    T = R._table(on, K.BASE)["later"]
    got, hit = M.matched_beside_unmatched(on, T), np.isfinite(T["XN"])
    assert got["matched"]["trades"] + got["unmatched"]["trades"] == T["j"].size and min(x["trades"] for x in got.values()) > 30
    for name, at in (("matched", hit), ("unmatched", ~hit)):
        x, r = got[name], T["R"][at]
        assert x["AN"]["date"]["mean"] == x["AN"]["block"]["mean"] == pytest.approx(T["AN"][at].mean()) and x["stopped_rate"] == pytest.approx(T["stopped"][at].mean())
        assert x["win_r"] == pytest.approx(r[r > 0].mean()) and x["loss_r"] == pytest.approx(r[r <= 0].mean()) and x["stop_pct"] == pytest.approx(T["risk"][at].mean())
        assert x["beta"] == pytest.approx(on.pool["beta"][T["row"][at]].mean()) and x["adr_pct"] == pytest.approx(on.pool["adr_pct"][T["row"][at]].mean())


def test_what_a_cell_could_see_uses_the_controls_it_has():
    one, five = np.array([[7, -1, -1, -1, -1]] * 400), np.full((400, 5), 3)
    for tab, k in ((one, 1), (five, 5)):
        assert M.detectable(400, tab, 97.5, 10) == pytest.approx(BS.mde(400, B.INSIDER_SD[10], 97.5, k=k))
    mixed = np.vstack([one, five, np.full((50, 5), -1)])
    assert M.detectable(800, mixed, 97.5, 10) == pytest.approx(BS.mde(800, B.INSIDER_SD[10], 97.5, k=1 / 0.6)) and M.one_control(mixed) == 0.5
    assert M.detectable(0, np.full((3, 5), -1), 97.5, 10) is None and M.one_control(np.full((3, 5), -1)) is None


def spy_only(c):
    n = len(c)
    return SimpleNamespace(symbols=["SPY"], panel={f: np.array([c], dtype=np.float64) for f in "ohlcv"}, splits={}, ord=np.arange(n), sessions=list(range(n)))


def test_the_regime_by_hand_and_read_at_the_signal_close():
    c = np.full(260, 100.0)
    c[220], c[230] = 101.0, 99.0
    got = CO.regime(spy_only(c))
    assert set(got[:200]) == {-1} and got[200] == 0                   # 200 closes through session 199; a close on the average is not over it
    assert got[221] == 1 and got[220] == 0 and got[231] == 0
    for j in (210, 221, 240):                                         # NEGATIVE: the entry day's own close does not move its label
        for px in (1.0, 1e6):
            d = c.copy()
            d[j] = px
            new = CO.regime(spy_only(d))
            assert np.array_equal(new[:j + 1], got[:j + 1]) and new[j + 1] == int(px > 100)
    rng = np.random.default_rng(0)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, 500)))
    got = CO.regime(spy_only(c))
    assert [got[j] for j in range(200, 500)] == [int(c[j - 1] > c[j - 200:j].mean()) for j in range(200, 500)] and {0, 1} <= set(got)


def test_years_and_regimes_add_up_and_the_halves_are_never_joined(study):
    cxs = {"B15": {q: stand(study, limit=q) for q in (PARENT, RET30)}, **{c: {PARENT: stand(study, c)} for c in ("B20", "BT20", "ADR5")}}
    reg = CO.regime(study.inp)
    years, regimes = H.slices(cxs, LONG, study.years, {y: str(y) for y in PK.YEARS}, None), H.slices(cxs, LONG, reg, {1: "over", 0: "at or under"}, ("earlier", "later"))
    keys = [("B15", K.BASE, PARENT), ("B15", K.BASE, RET30), ("B15", K.TQ, PARENT), ("B20", K.BASE, PARENT), ("BT20", K.BASE, PARENT), ("ADR5", K.BASE, PARENT)]
    assert list(dict.fromkeys((r["cohort"], r["arm"], r["match"]) for r in years)) == keys == list(dict.fromkeys((r["cohort"], r["arm"], r["match"]) for r in regimes))
    short = H.slices({"B15": {PARENT: stand(study, side=SHORT)}}, SHORT, study.years, {2024: "2024"}, None)
    assert [(r["arm"], r["side"]) for r in short] == [(K.BEAR, "short")]
    assert not any("word" in r or "XN_block" in r for r in years) and not any("word" in r for r in regimes)
    for c, arm, limit in keys:
        cx = cxs[c][limit]
        T = R._table((M.tq_context(cx, cx.pool["tq"]) if arm == K.TQ else cx).on("stop_same"), K.BASE)
        mine = lambda rows: [r for r in rows if (r["cohort"], r["arm"], r["match"]) == (c, arm, limit)]                   # noqa: B023, E731
        assert sum(r["trades"] for r in mine(years)) == sum(x["j"].size for x in T.values())
        assert len(mine(regimes)) == 4
        for half, x in T.items():
            both = [r for r in mine(regimes) if r["half"] == half]
            assert sum(r["trades"] for r in both) == x["j"].size and {r["learned_here"] for r in both} == {"no" if half == "later" else "yes"}
            over = next(r for r in both if r["slice"] == "over")
            at = reg[x["j"]] == 1
            assert over["net_mean"] == pytest.approx(x["AN"][at].mean()) and over["XN"]["mean"] == pytest.approx(np.nanmean(x["XN"][at]))
            assert over["control_net"] == pytest.approx(np.nanmean(x["AN"][at] - x["XN"][at]))
    y = {r["slice"]: r["learned_here"] for r in years[:10]}
    assert y["2021"] == "yes" and y["2022"] == "in part" and y["2026"] == "no" and y == {**y, "2018": "yes"}


def test_NEGATIVE_under_20_blocks_there_is_no_block_interval(study):
    on = stand(study).on("stop_same")
    T = R._table(on, K.BASE)["later"]
    few = PS.subset(T, T["j"] < study.bk.split + 19 * 20)             # 19 blocks of 20 sessions
    codes = np.ones(len(study.inp.sessions))
    row = M.slice_rows(on, few, codes, {1: "x"})[0]
    assert row["blocks"] <= 19 and row["XN_block"]["lo95"] is None and row["XN"]["lo95"] is not None
    full = M.slice_rows(on, T, codes, {1: "x"})[0]
    assert full["blocks"] >= 20 and full["XN_block"]["lo95"] is not None


# ── chart cases ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_chart_floor_asks_both_stops_and_touches_no_table(study):
    good = {"entry": 100.0, "stop": 95.0, "stop_pct": 5.0, "stop_ranges": 1.76, "stop5": 97.0, "stop5_pct": 3.0, "stop5_ranges": 1.1}
    assert M.floor_ok(good)
    for bad in ({"stop5": 99.98}, {"stop": 99.98}, {"stop5_pct": 0.19}, {"stop_pct": 0.19}, {"stop5_ranges": 0.49}, {"stop_ranges": 0.49}, {"stop5_ranges": float("nan")}, {"stop5_pct": None}):
        assert not M.floor_ok({**good, **bad}), bad
    assert M.floor_ok({**good, "stop5": 99.97, "stop5_pct": 0.2, "stop5_ranges": 0.5})          # over two cents; 0.2% and half a range are in
    cx = stand(study)
    before = H.cell_rows(cx, "B15", (K.BASE,), ((K.BASE, 10),), {})
    rows = M.case_rows(cx, study.market)
    got = M.cases(rows)
    assert got["kept"] + got["left_out"] == len(rows) == before[0]["later"]["trades"] and [len(x) for x in got["cases"].values()] == [30, 30, 30]
    assert same(before, H.cell_rows(cx, "B15", (K.BASE,), ((K.BASE, 10),), {}))
    T = R._table(cx.on("stop_same"), K.BASE)["later"]
    for x, r in zip(rows, T["row"].tolist()):
        assert x["stop"] < x["entry"] and x["stop5"] < x["entry"] and x["beta"] == cx.pool["beta"][r] >= 1.5 and x["stop5_pct"] == pytest.approx(float(cx.tables["stop"]["risk"][r]))
        assert x["stop_ranges"] == pytest.approx(CUTS["stop_k"]["long"], rel=1e-4) and x["stop_pct"] == pytest.approx(float(T["risk"][rows.index(x)]), rel=1e-3) if r % 50 == 0 else True
    low = [x["R"] for x in got["cases"]["lowest"]]
    assert low == sorted(low) and max(low) <= got["cases"]["highest"][-1]["R"] and set(M.CASE_EXTRA) <= set(got["cases"]["random"][0])
    tight = [{**x, "stop5_ranges": 0.4} if i % 2 else x for i, x in enumerate(rows)]
    assert M.cases(tight)["left_out"] >= len(rows) // 2


# ── words ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_planted_gain_earns_H2_a_word_and_H1_none_while_it_is_short_of_controls(study, monkeypatch):
    tables = planted(study, signal_rows(study), 8.0)
    shares = {k: x["balance"]["matched_share"] for k, x in heads(study, tables).items()}
    monkeypatch.setattr(B, "BALANCE_MAX", 5.0)
    monkeypatch.setattr(B, "MATCHED_MIN", sum(shares.values()) / 2)
    got = heads(study, tables)
    assert shares["H1"] < B.MATCHED_MIN < shares["H2"]
    assert got["H1"]["word"] is None and "under two thirds" in got["H1"]["why"] and got["H2"]["word"] == W.EDGE, got["H2"]["why"]
    monkeypatch.setattr(B, "MATCHED_MIN", 0.01)
    got = heads(study, tables)
    assert got["H1"]["word"] == got["H2"]["word"] == W.EDGE and {x["later"]["level"] for x in got.values()} == {97.5} and got["H1"]["at_98_75"]["level"] == pytest.approx(98.75)


def test_a_short_is_LEAD_at_most(study, roomy):
    cx = stand(study, side=SHORT, tables=planted(study, signal_rows(study, K.BEAR), 8.0, SHORT))
    row = H.cell_rows(cx, "B15", (K.BEAR,), (), {})[0]
    assert row["word"] == W.LEAD and row["primary"] is False and REP.reads(row, 1.0) == "LEAD (exploratory; second look at seen data), before borrow"


def test_the_lean_leg_at_under_and_over_the_line():
    low = {"date": {"lo": 0.9}, "block": {"lo": 0.5}, "name": {"lo": 0.7}}
    cell = lambda w: {"word": w, "why": "x", "later": {"XN": low}}                               # noqa: E731
    say = lambda w, xn, se: M.headline_word(cell(w), OPEN["H1"], {"xn": xn, "xn_se": se})        # noqa: E731
    for w in (W.EDGE, W.LEAD):
        assert say(w, 0.25, 0.125) == (W.NOT_SHOWN, M.NOT_OF_LEAN)    # exactly on the line is not above it
        assert say(w, 0.26, 0.125)[0] == W.NOT_SHOWN and say(w, 0.24, 0.125) == (w, "x")
        assert say(w, None, None)[0] == W.NOT_SHOWN
    for w in (W.INVERTED, W.NOT_SHOWN, W.TOO_SMALL, None):
        assert say(w, 99.0, 1.0) == (w, "x")


def test_the_lean_leg_touches_the_headline_rows_only(study, roomy):
    tables = planted(study, signal_rows(study), 8.0)
    got = heads(study, tables, lean=lean_stub(xn=50.0))
    assert {x["word"] for x in got.values()} == {W.NOT_SHOWN} and got["H1"]["reads"] == "not shown: clear of zero, but not of what this test reads on random prices"
    leans = {("B15", K.BASE, 10): lean_stub(xn=50.0)["cells"][0]["lines"]}
    row = H.cell_rows(stand(study, tables=tables), "B15", (K.BASE,), (), leans)[0]
    assert row["word"] == W.EDGE and row["lean"]["stop_same"]["xn"] == 50.0
    assert heads(study, planted(study, signal_rows(study), -8.0), lean=lean_stub(xn=50.0))["H2"]["word"] == W.INVERTED


def test_NEGATIVE_a_row_held_at_the_freeze_has_no_word_whatever_the_run_gives(study, roomy):
    tables = planted(study, signal_rows(study), 8.0)
    held = {"H1": {"coverage": "under two thirds of trades matched", "lean": "the test leans in this cohort (3 of 20 …)"}, "H2": OPEN["H2"]}
    got = heads(study, tables, held=held)
    assert got["H1"]["word"] is None and got["H1"]["why"] == "no word: under two thirds of trades matched; the test leans in this cohort (3 of 20 …)" and got["H2"]["word"] == W.EDGE
    assert got["H1"]["parent_word"][0] == W.EDGE


def test_NEGATIVE_an_exploratory_edge_lifts_no_headline_row(study, roomy):
    plain = heads(study)
    tables = planted(study, signal_rows(study, "D_bull_conf"), 8.0)
    row = H.cell_rows(stand(study, tables=tables), "B15", ("D_bull_conf",), ((K.BASE, 10),), {})[0]
    assert row["word"] == W.EDGE and not row["primary"] and row["later"]["level"] == H.LEVEL_OTHERS
    cx = stand(study, "ADR5", tables=planted(study, signal_rows(study)[study.bk.pool["tq"][signal_rows(study)] == F.YES], 8.0))
    tq = H.cell_rows(M.tq_context(cx, cx.pool["tq"]), "ADR5", (K.BASE,), (), {}, name=K.TQ)[0]
    assert tq["arm"] == K.TQ and tq["word"] == W.EDGE and not tq["primary"] and tq["later"]["level"] == H.LEVEL_OTHERS
    assert same(plain, heads(study))


def test_NEGATIVE_a_gain_on_the_5_bar_stop_or_the_worst_fill_alone_moves_no_word(study, roomy):
    plain = heads(study)
    for line in (PK.OWN_LINE, PK.WORST_LINE, K.WORST_SAME):
        for gain in (50.0, -50.0):
            got = heads(study, planted(study, signal_rows(study), gain, lines=(line,)))
            assert [(x["word"], x["why"]) for x in got.values()] == [(x["word"], x["why"]) for x in plain.values()], line


def test_TQ20_is_numbers_only_and_needs_the_trades(study, monkeypatch):
    cx = stand(study, "ADR5")
    got = H.tq20(cx)
    assert got["run"] and "word" not in got["row"] and got["counts"]["matched"] >= 30
    monkeypatch.setattr(V, "MIN_BUCKET_N", got["counts"]["matched"] + 1)
    assert H.tq20(cx) == {"run": False, "counts": got["counts"]}


# ── the made-up market ──────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_the_seeds_of_the_one_run_are_refused_by_the_shaping():
    for seed in (1, 7, 20):
        with pytest.raises(ValueError):
            L.shape(seed, CUTS, 10)
    ast_of = ast.parse((STUDY / "lean.py").read_text(encoding="utf-8"))
    args = {a.arg for n in ast.walk(ast_of) if isinstance(n, ast.FunctionDef) and n.name == "run" for a in n.args.args}
    assert args == {"out", "workers"}                                 # no way to hand the stage other seeds


def test_the_volatility_comes_in_spells_known_the_day_before():
    s = L.spells(np.random.default_rng(201), 400, 1500, 0.9, 0.2)
    assert abs(s.mean()) < 0.01 and s.std() == pytest.approx(0.2, abs=0.01) and np.corrcoef(s[:, :-1].ravel(), s[:, 1:].ravel())[0, 1] == pytest.approx(0.9, abs=0.01)


def sized_stub(**kw):
    share = {"H1": 0.61, "H2": 0.72}
    return {"stride": None, "headlines": {k: {"matched_share": v} for k, v in share.items()}, "shape": dict(K.SHAPE_REAL), "code": {k: BR.sha256(p) for k, p in H.frozen_code().items()}, **kw}


def test_lean_runs_once_keeps_finished_worlds_and_reads_each_row_on_its_own_match(tmp_path, monkeypatch):
    """Mechanics only: nothing of what these worlds read is asserted or printed."""
    monkeypatch.setattr(K, "LEAN_SEEDS", (201, 202, 203))
    monkeypatch.setattr(L, "NAMES", 150)
    (tmp_path / "cutpoints.json").write_text(CUTS_TEXT)
    with pytest.raises(BR.Stop) as e:
        L.run(tmp_path, 1)
    assert e.value.code == 6
    for bad, code in ((sized_stub(stride=20), 6), (sized_stub(code={}), 7)):
        BR.write_json(tmp_path / "sizing.json", bad)
        with pytest.raises(BR.Stop) as e:
            L.run(tmp_path, 1)
        assert e.value.code == code
    BR.write_json(tmp_path / "sizing.json", sized_stub())
    real, asked = L.one_world, []

    def cut_short(seed, *a):
        asked.append(seed)
        if len(asked) == 2:
            raise KeyboardInterrupt
        return real(seed, *a)
    monkeypatch.setattr(L, "one_world", cut_short)
    with pytest.raises(KeyboardInterrupt):
        L.run(tmp_path, 1)
    folder = tmp_path / "work" / "lean"
    assert [p.name for p in folder.glob("*.json")] == ["seed_201.json"] and not (tmp_path / "lean.json").exists()
    kept = (folder / "seed_201.json").read_bytes()
    stale = json.loads(kept)
    BR.write_json(folder / "seed_201.json", {**stale, "code": {}})
    with pytest.raises(BR.Stop) as e:
        L.run(tmp_path, 1)
    assert e.value.code == 7
    (folder / "seed_201.json").write_bytes(kept)
    monkeypatch.setattr(L, "one_world", real)
    L.run(tmp_path, 2)                                                # two processes, for the two that are missing
    assert (folder / "seed_201.json").read_bytes() == kept and len(list(folder.glob("*.json"))) == 3
    x = json.loads((tmp_path / "lean.json").read_text())
    assert x["seeds"] == [201, 202, 203] and set(x) == {"seeds", "code", "shape", "contraction_copied", "cells", "rows"}
    assert set(x["code"]) == set(L.code_files()) and not {"studies/luk_mod_hb/run.py", "studies/luk_mod_hb/report.py"} & set(x["code"])
    assert [(c["cohort"], c["arm"], c["h"]) for c in sorted(x["cells"], key=str)] and len(x["cells"]) == 4 * 14 * 3
    assert {c["arm"] for c in x["cells"]} == {*K.ARMS, K.TQ, L.TQ_ADDS} and set(x["shape"]["reached"]) == set(K.SHAPE_REAL) == set(x["shape"]["real"])
    assert x["shape"]["reached"]["range_gap"] is not None and x["shape"]["reached"]["stop_gap"] is not None
    cell = next(c for c in x["cells"] if (c["cohort"], c["arm"], c["h"]) == ("B15", K.BASE, 10))
    assert x["rows"]["H1"]["lines"] == cell["lines"] != x["rows"]["H2"]["lines"]
    assert all(len(r["words"]) == 3 and {"count", "no_word", "xn", "xn_se", "xg", "xg_se"} <= set(r) for r in x["rows"].values())
    before = (tmp_path / "lean.json").read_bytes()
    with pytest.raises(BR.Stop) as e:
        L.run(tmp_path, 1)
    assert e.value.code == 5 and (tmp_path / "lean.json").read_bytes() == before
    assert "NaN" not in before.decode() and "Run once" in REP.lean_md(x)


def test_LEAD_EDGE_and_INVERTED_all_count_and_two_take_the_word_of_that_row_only():
    for w in (W.LEAD, W.EDGE, W.INVERTED):
        assert L.judged([w] + [W.NOT_SHOWN] * 19) == {"words": [w] + [W.NOT_SHOWN] * 19, "count": 1, "no_word": False}
        assert L.judged([w, W.LEAD] + [W.NOT_SHOWN] * 18)["no_word"]
    assert L.judged([W.NOT_SHOWN, W.TOO_SMALL, None] * 6)["count"] == 0
    got = H.held_rows(sized_stub(), lean_stub(count=(1, 2), xn=0.03, se=0.01))
    assert got["H1"] == {"matched_share": 0.61, "coverage": "under two thirds of trades matched", "lean": None}
    assert got["H2"]["coverage"] is None and got["H2"]["lean"] == "the test leans in this cohort (2 of 20 random worlds gave a word; random prices read +0.03% ± 0.02%)"


def test_when_the_contraction_counts_as_copied():
    real = {"range_gap": -0.20, "stop_gap": -0.06}
    say = lambda a, b: L.copied(real, {"range_gap": a, "stop_gap": b})                           # noqa: E731
    assert say(-0.18, -0.05) and say(-0.30, -0.16) and say(-0.10, -0.01)
    assert not say(-0.31, -0.06) and not say(-0.09, -0.06) and not say(-0.20, 0.01) and not say(None, -0.06) and not say(-0.2, -0.17)


def test_the_lean_of_a_cell_over_the_worlds_by_hand():
    w = [{"stop_same": {"xn": x, "xg": None}} for x in (1.0, 2.0, 6.0)]
    got = L._pooled(w)["stop_same"]
    assert got["xn"] == 3.0 and got["xn_se"] == pytest.approx(np.std([1, 2, 6], ddof=1) / math.sqrt(3)) and got["xg"] is None and got["xg_se"] is None


# ── the stages and the freeze ───────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def desk(tmp_path, monkeypatch):
    """A tiny cache folder, an output folder and copies of the code, all free to change."""
    code, skip = tmp_path / "backend", shutil.ignore_patterns("__pycache__")
    for name in ("st_cross", "luk_mod", "luk_mod_hb"):
        shutil.copytree(BACKEND / "studies" / name, code / "studies" / name, ignore=skip)
    (code / "short_term_cross").mkdir()
    for f in R.ENGINE_FILES:
        shutil.copy(BACKEND / "short_term_cross" / f, code / "short_term_cross" / f)
    for mod, name, p in ((R, "HERE", "studies/luk_mod"), (R, "BASE", "studies/st_cross"), (R, "PKG", "short_term_cross"), (H, "HERE", "studies/luk_mod_hb"), (L, "HERE", "studies/luk_mod_hb")):
        monkeypatch.setattr(mod, name, code / p)
    monkeypatch.setattr(H, "check_closure", lambda: None)             # pytest itself is loaded here; see the subprocess test
    cache, out = tmp_path / "cache", tmp_path / "out"
    L.world(cache, 205, 1)
    (cache / "massive" / "sic" / "S0000.json").write_text("{}")
    out.mkdir()
    (out / "prereg.md").write_text("rules\n\nPRIMARY_ROW: H1\n")
    (out / "run.sh").write_text("x\n")
    (out / "cutpoints.json").write_text(CUTS_TEXT)
    monkeypatch.setenv("STUDY_COMMIT", "a" * 40)
    monkeypatch.setenv("STUDY_IMAGE_ID", "sha256:b")
    d = SimpleNamespace(code=code, cache=cache, out=out)

    def main(stage, *a, now=SUNDAY):
        return H.main([stage, *a, "--out", str(out), *(() if stage == "lean" else ("--cache", str(cache)))], now=now)

    def ready(count=(0, 0), seeds=None, **kw):
        BR.write_json(out / "sizing.json", sized_stub(**kw))
        x = lean_stub(count)
        BR.write_json(out / "lean.json", {**x, "seeds": seeds or x["seeds"], "code": {k: BR.sha256(p) for k, p in L.code_files().items()}})
    d.main, d.ready = main, ready
    return d


def test_the_pinned_parent_is_the_frozen_parent():
    assert K.PARENT_SHA == {k: BR.sha256(p) for k, p in R.frozen_code().items()} and __import__("hashlib").sha256(CUTS_TEXT.encode()).hexdigest() == K.PARENT_CUTS
    folder = RESEARCH / PK.STUDY
    if not folder.exists():
        pytest.skip("the parent's folder is not on this machine")
    files = json.loads((folder / "freeze.json").read_text())["files"]
    assert K.PARENT_SHA == {k: v for k, v in files.items() if k not in ("cutpoints.json", "prereg.md", "run.sh")} and files["cutpoints.json"] == K.PARENT_CUTS
    assert json.loads((folder / "work" / "events.json").read_text())["npz_sha256"] == K.PARENT_EVENTS
    assert (RESEARCH / K.STUDY / "cutpoints.json").read_bytes() == (folder / "cutpoints.json").read_bytes()


def test_NEGATIVE_one_changed_byte_of_the_parent_stops_every_stage(desk):
    desk.ready()
    paths = [desk.code / k for k in K.PARENT_SHA] + [desk.out / "cutpoints.json"]
    assert len(paths) == 26
    for p in paths:
        was = p.read_bytes()
        p.write_bytes(was + b" ")
        assert all(desk.main(s) == 7 for s in H.STAGES), p
        p.write_bytes(was)
    (desk.code / "studies/luk_mod/extra.py").write_text("X = 1\n")
    assert desk.main("freeze") == 7
    (desk.code / "studies/luk_mod/extra.py").unlink()
    assert desk.main("freeze") == 0
    (desk.out / "cutpoints.json").unlink()
    assert all(desk.main(s) == 6 for s in H.STAGES)


def test_NEGATIVE_size_wants_the_parents_table_as_a_file_and_the_right_one(desk, tmp_path, monkeypatch):
    monkeypatch.setattr(EV, "build", lambda *_a, **_k: pytest.fail("nothing may be built"))
    for path, code in ((tmp_path / "missing.npz", 6), (tmp_path, 6), (desk.out / "run.sh", 7)):
        monkeypatch.setattr(H, "PARENT_NPZ", path)
        assert desk.main("size") == code == desk.main("size", "--stride", "20")


def test_NEGATIVE_a_table_that_is_not_the_parents_is_named(study, tmp_path):
    bk = copy.copy(study.bk)
    bk.pool = {k: x for k, x in study.bk.pool.items() if k not in ("beta", "adr_pct", "tq", "tq20")}
    flat = {**{f"pool.{k}": x for k, x in bk.pool.items()}, **{f"sig.{s}.row": x["row"] for s, x in bk.sig.items()}, "names": bk.names, "day_at": bk.day_at, "ctrl.S_bull_conf.main": np.zeros(3)}
    np.savez(tmp_path / "a.npz", **flat)
    assert H.differences(bk, tmp_path / "a.npz") == []
    g, r = flat["pool.g"].copy(), flat["sig.ND_bull_conf.row"][1:]
    g[5] += 1
    np.savez(tmp_path / "b.npz", **{**flat, "pool.g": g, "sig.ND_bull_conf.row": r, "pool.more": g})
    assert H.differences(bk, tmp_path / "b.npz") == ["pool.more", "pool.g", "sig.ND_bull_conf.row"]


def test_NEGATIVE_the_guards_of_the_freeze(desk, monkeypatch):
    ran = []
    monkeypatch.setattr(H, "run", lambda *_a: ran.append(1))
    assert desk.main("run") == 7 and desk.main("freeze") == 6         # no freeze; no size
    desk.ready()
    lean = (desk.out / "lean.json").read_bytes()
    (desk.out / "lean.json").unlink()
    assert desk.main("freeze") == 6
    desk.ready(seeds=list(range(1, 20)))
    assert desk.main("freeze") == 6
    desk.ready(stride=20)
    assert desk.main("freeze") == 6
    desk.ready()
    assert (desk.out / "lean.json").read_bytes() == lean
    for key, value in (("STUDY_COMMIT", "a" * 40 + "-dirty"), ("STUDY_COMMIT", ""), ("STUDY_IMAGE_ID", " ")):
        with monkeypatch.context() as mp:
            mp.setenv(key, value)
            assert desk.main("freeze") == 7
    p = desk.code / "studies/luk_mod_hb/cohort.py"
    was = p.read_bytes()
    p.write_bytes(was + b"\n")
    assert desk.main("freeze") == 7                                   # not the code of `size`
    BR.write_json(desk.out / "sizing.json", sized_stub())
    assert desk.main("freeze") == 7                                   # the code of `size` again, but not of the one run of `lean`
    p.write_bytes(was)
    q = desk.code / "studies/luk_mod_hb/report.py"
    q.write_bytes(q.read_bytes() + b"\n")
    assert desk.main("freeze") == 7
    BR.write_json(desk.out / "sizing.json", sized_stub())
    (desk.out / "stages.log").write_text("2027-01-01 02:00:00 ET size abc\n2027-01-01 03:00:00 ET lean abc\n2027-01-01 03:30:00 ET lean abc-dirty\n")
    assert desk.main("freeze") == 0                                   # a wording fix needs `size` again, never `lean`
    z = json.loads((desk.out / "freeze.json").read_text())
    assert z["parent_outcomes_seen"] is True and z["outcomes_seen"] is False and z["primary_row"] == "H1" and z["lean_starts"] == 2
    assert {"lean.json", "sizing.json", "prereg.md", "run.sh", "cutpoints.json", "studies/luk_mod_hb/measure.py"} <= set(z["files"]) and len(z["files"]) == 25 + 8 + 5
    assert z["rows"]["H1"]["coverage"] and z["rows"]["H2"] == {"matched_share": 0.72, "coverage": None, "lean": None}
    assert desk.main("run") == 0 and ran == [1]
    for f in ("lean.json", "sizing.json", "prereg.md", "run.sh"):
        was = (desk.out / f).read_bytes()
        (desk.out / f).write_bytes(was + b" ")
        assert desk.main("run") == 7
        (desk.out / f).write_bytes(was)
    assert desk.main("freeze") == 7 and desk.main("size") == 7        # after a freeze only with a dated line
    (desk.out / "deviations.md").write_text("- 2027-01-02 the reason\n")
    assert desk.main("freeze") == 0


@pytest.mark.parametrize("count,lean", [((0, 0), (None, None)), ((1, 1), (None, None)), ((2, 0), (1, None)), ((0, 5), (None, 1))])
def test_a_leaning_row_never_stops_the_freeze(desk, count, lean):
    desk.ready(count)
    assert desk.main("freeze") == 0
    rows = json.loads((desk.out / "freeze.json").read_text())["rows"]
    assert [bool(rows[k]["lean"]) for k in ("H1", "H2")] == [bool(x) for x in lean]


def test_the_primary_is_one_line_of_the_prereg(desk, monkeypatch):
    monkeypatch.setattr(H, "run", lambda *_a: None)
    desk.ready()
    rules = desk.out / "prereg.md"
    for text in ("no line\n", "PRIMARY_ROW: H1\nPRIMARY_ROW: H2\n", "PRIMARY_ROW: H3\n", "the line PRIMARY_ROW: H1\n", "PRIMARY_ROW: H1 \n"):
        rules.write_text(text)
        assert desk.main("freeze") == 6, text
    rules.write_text("a\nPRIMARY_ROW: H2\nb\n")
    assert desk.main("freeze") == 0 and json.loads((desk.out / "freeze.json").read_text())["primary_row"] == "H2" and desk.main("run") == 0
    rules.write_text("a\nPRIMARY_ROW: H1\nb\n")
    assert desk.main("run") == 7
    if (RESEARCH / K.STUDY / "prereg.md").exists():
        assert H.primary_row(RESEARCH / K.STUDY) in ("H1", "H2")


def test_NEGATIVE_session_hours_and_bad_arguments(desk):
    at = lambda *a: datetime(2026, 12, 30, *a, tzinfo=BR.ET)                                     # noqa: E731
    assert all(desk.main(s, now=at(9, 30)) == 2 == desk.main(s, now=at(16, 4)) for s in H.STAGES)
    for argv in (["size", "--stride", "1"], ["freeze", "--stride", "20"], ["size", "--workers", "2"], ["lean", "--workers", "0"], ["lean", "--cache", "x"], ["nothing"], ["lean", "--seeds", "21"]):
        assert H.main([*argv, "--out", str(desk.out), *(() if argv[0] == "lean" else ("--cache", str(desk.cache)))], now=SUNDAY) == 3, argv
    assert H.main(["size", "--out", str(desk.out)], now=SUNDAY) == 3


CHAIN = """
import json, shutil, socket, sys
from datetime import datetime
from pathlib import Path
def refuse(*a, **k): raise AssertionError("socket")
socket.socket.connect = refuse
import numpy as np
from short_term_cross import vendor as V
V.BOOT_DRAWS, V.PLACEBO_SETS = 60, 10
from studies.luk_mod import events as EV, run as R
from studies.luk_mod_hb import const as K, lean as L, run as H
now, top = datetime(2026, 12, 27, 12, tzinfo=H.BR.ET), Path(sys.argv[1])
out, swap, cache = top / "out", top / "swap", top / "cache"
L.DOLLARS = (22e6,)
L.world(cache, 206, 220)
cuts = json.loads((out / "cutpoints.json").read_text())
bk = EV.build(EV.Inputs(cache, R.PKG / "groups.json"), tau=cuts["tau"])
np.savez(top / "events.npz", names=bk.names, day_at=bk.day_at, **{f"pool.{k}": v for k, v in bk.pool.items()}, **{f"sig.{s}.row": x["row"] for s, x in bk.sig.items()})
K.PARENT_EVENTS, H.PARENT_NPZ = H.sha256(top / "events.npz"), top / "events.npz"
def never(*a): raise AssertionError("a cut point was fitted")
EV.cutpoints = never
go = lambda stage, to: H.main([stage, "--cache", str(cache), "--out", str(to)], now=now)
code = {"smoke": H.main(["size", "--stride", "4", "--cache", str(cache), "--out", str(out)], now=now), "size": go("size", out)}
code["outcomes_in_size"] = [m for m in R.READS_OUTCOMES if m in sys.modules]
lean = json.loads((top / "lean_stub.json").read_text())
H.write_json(out / "lean.json", {**lean, "code": {k: H.sha256(p) for k, p in L.code_files().items()}})
shutil.copytree(out, swap)
p = swap / "prereg.md"
p.write_text(p.read_text().replace("PRIMARY_ROW: H1", "PRIMARY_ROW: H2"))
for to in (out, swap):
    code[to.name] = [go("freeze", to), go("run", to)]
code["files"] = sorted(H.BR.loaded_app_files())
code["bad"] = sorted({m.split(".")[0] for m in sys.modules} & {"fastapi", "yfinance", "pymongo", "requests", "setups", "sepa", "push", "trading", "chart_maps", "supply_demand"})
code["again"] = go("size", top / "other")
print("RESULT " + json.dumps(code))
"""


@pytest.fixture(scope="module")
def chain(tmp_path_factory):
    """size, freeze, run in a fresh Python on a made-up market, and the same again with the primary swapped. lean.json is planted."""
    top = tmp_path_factory.mktemp("chain")
    out = top / "out"
    out.mkdir()
    (top / "other").mkdir()
    (top / "other" / "cutpoints.json").write_text(CUTS_TEXT)
    (out / "prereg.md").write_text("rules\n\nPRIMARY_ROW: H1\n")
    (out / "run.sh").write_text("x\n")
    (out / "cutpoints.json").write_text(CUTS_TEXT)
    BR.write_json(top / "lean_stub.json", lean_stub(count=(0, 2), xn=0.5, se=0.1))
    r = subprocess.run([sys.executable, "-B", "-c", CHAIN, str(top)], cwd=BACKEND, capture_output=True, text=True, env={**os.environ, "STUDY_COMMIT": "a" * 40, "STUDY_IMAGE_ID": "sha256:b"})
    assert "RESULT " in r.stdout, r.stdout[-2000:] + r.stderr[-3000:]
    read = lambda d, f: json.loads((top / d / f).read_text())                                    # noqa: E731
    return SimpleNamespace(top=top, out=out, code=json.loads(r.stdout.split("RESULT ")[1]), log=r.stdout + r.stderr, read=read, res=read("out", "results.json"), text=(out / "report.md").read_text())


def test_the_whole_chain_in_a_fresh_python(chain):
    c = chain.code
    assert (c["smoke"], c["size"], c["out"], c["swap"]) == (0, 0, [0, 0], [0, 0]), chain.log[-3000:]
    assert c["outcomes_in_size"] == [] and c["bad"] == [] and c["again"] == 7                    # the guard of `size` fires: outcomes are loaded by now
    frozen, res, sizes = chain.read("out", "freeze.json"), chain.res, chain.read("out", "sizing.json")
    assert set(c["files"]) <= set(frozen["files"]) and {"studies/luk_mod/outcomes.py", "studies/luk_mod_hb/measure.py"} <= set(c["files"])
    assert sizes["same_as_parent"] is True and chain.read("out/smoke", "sizing.json")["same_as_parent"] is None and frozen["lean_starts"] == 0
    assert set(res) == {"headlines", "primary_row", "cells", "tq_adds", "side_rows", "years", "regimes", "cohorts", "tq20", "floor", "hand_check", "funnel", "n_other_cells", "level_headline",
                        "level_others", "frozen_at", "seconds"}
    assert [(x["cohort"], x["arm"], x["h"]) for x in res["cells"]] == [(q, a, h) for q in K.COHORTS for a in (*K.ARMS, K.TQ) for h in PK.HORIZONS if (q, a, h) != ("B15", K.BASE, 10)]
    assert len(res["cells"]) + len(res["tq_adds"]) == 167 == res["n_other_cells"] and not any(x["primary"] for x in res["cells"])
    assert {round(x["later"]["level"], 3) for x in res["cells"] + res["tq_adds"]} == {99.97} and {x["match"] for x in res["cells"]} == {PARENT}
    assert all(x["side"] == "long" or x["word"] != W.EDGE for x in res["cells"]) and not any("note" in x["own_stop"] for x in res["cells"])
    assert all(x["lean"] and x["more"] for x in res["cells"])
    for f in ("results.json", "sizing.json", "headline_trades.json", "chart_cases.json", "freeze.json"):
        assert "NaN" not in (chain.out / f).read_text() and "Infinity" not in (chain.out / f).read_text()
    assert not (chain.out / "measured.json").exists() and (chain.out / "cutpoints.json").read_text() == CUTS_TEXT


def test_the_headline_rows_of_the_chain(chain):
    h, trades = chain.res["headlines"], chain.read("out", "headline_trades.json")
    need = {"label", "match", "more", "split", "lean", "held", "side_rows", "stress", "at_98_75", "date_shift", "word", "why", "reads", "robust", "later", "earlier", "balance"}
    assert set(h) == {"H1", "H2"} and all(need <= set(x) for x in h.values()) and [x["match"] for x in h.values()] == [PARENT, RET30]
    assert all(h["H1"]["later"][k] == h["H2"]["later"][k] for k in H.SAME_TRADES) and h["H1"]["later"]["trades"] == len(trades) > 30
    assert h["H2"]["word"] is None and "leans in this cohort (2 of 20" in h["H2"]["why"]         # the planted lean
    assert len(chain.res["hand_check"]) == 30 and all(set(x["controls"]) == {"H1", "H2"} and x["symbol"] not in x["controls"]["H2"] for x in trades)
    assert np.mean([x["XN"]["H2"] for x in trades if x["XN"]["H2"] is not None]) == pytest.approx(h["H2"]["later"]["XN"]["date"]["mean"])
    assert sum(bool(x["controls"]["H2"]) for x in trades) == h["H2"]["later"]["matched"] > h["H1"]["later"]["matched"] == sum(bool(x["controls"]["H1"]) for x in trades)
    cases = chain.read("out", "chart_cases.json")
    assert cases["floor"]["kept"] + cases["floor"]["left_out"] == len(trades) and [len(cases[k]) for k in ("lowest", "highest", "random")] == [30, 30, 30]
    assert all({"symbol", "signal_day", "entry", "stop", "stop5", "stop_pct", "stop5_pct", "stop_ranges", "stop5_ranges", "exit", "R", "beta", "adr_pct"} <= set(x) for x in cases["lowest"])


def test_the_auditors_table_holds_what_the_study_used(chain):
    with np.load(chain.out / "work" / "cohorts.npz") as z:
        inside, rows, tab = z["in.B15"], z["sig.B15"], z["ctrl.B15.ret30.main"]
        assert inside[rows].all() and inside[tab[tab >= 0]].all() and (z["beta"][tab[tab >= 0]] >= 1.5).all() and tab.shape == (rows.size, 5)
        i, n = np.nonzero(tab >= 0)
        assert np.array_equal(z["t"][rows[i]], z["t"][tab[i, n]])
        assert {"m", "t", "beta", "adr_pct", "tq", "tq20", *(f"in.{c}" for c in K.COHORTS), "ctrl.ADR5.parent.main", "ctrl.B15.parent.match5"} <= set(z.files) and "ctrl.B20.ret30.main" not in z.files


def test_a_swap_moves_the_order_and_the_name_and_no_number(chain):
    a, b = chain.res, chain.read("swap", "results.json")
    drop = lambda x: {k: v for k, v in x.items() if k not in ("primary_row", "frozen_at", "seconds")}                    # noqa: E731
    assert (a["primary_row"], b["primary_row"]) == ("H1", "H2") and drop(a) == drop(b)
    assert all((chain.top / "swap" / f).read_bytes() == (chain.out / f).read_bytes() for f in ("sizing.json", "lean.json", "headline_trades.json"))
    text = (chain.top / "swap" / "report.md").read_text()
    assert text.index("With the relaxed match:") < text.index("With Ajay's limits:") and chain.text.index("With Ajay's limits:") < chain.text.index("With the relaxed match:")
    assert f"The primary is {REP.who('H2')}" in text and f"The primary is {REP.who('H1')}" in chain.text and ": the primary" in text
    assert text.index(f"### {REP.who('H2')}: the primary") < text.index(f"### {REP.who('H1')}")


# ── the texts ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_wording_of_the_report(chain):
    text, st = chain.text, (chain.out / "sizing.md").read_text()
    for x in (text, st, REP.lean_md(chain.read("out", "lean.json"))):
        assert "no edge" not in x.lower() and "bounce" not in x.lower() and PK.BIAS not in x
        for at in re.finditer(r"H2", x):
            assert x[at.start():].startswith(REP.who("H2")), x[at.start() - 40:at.start() + 60]
    for want in ("Two agreeing rows are one fact seen twice", "third and fourth headline tests", "−0.09% (−0.18 to −0.01)", "chosen on counts, by someone who had seen these figures", K.PARENT_SEEN,
                 "not gated, as in the parent.", "Numbers describe ", "by date only; blocks would be 2 to 3 times wider", "the parent's audit read about +0.25%", "a description with no word; on random prices this row reads",
                 "matched or not, the same list for both rows", "Sector confluence", "support confluence", "before borrow", "98.75%", "the trades are the same", "up to about 10%"):
        assert want in text, want
    order = ["With Ajay's limits:", "## What was already seen", "## The cohorts", "## The two headline rows", "could only see about", "**Result:", "## The four cohorts side by side", "### Does TQ add?",
             "## The other arms", "## Year by year", "## Market regime", "## Chart cases", "## Limits", "## Future research"]
    assert [text.index(x) for x in order] == sorted(text.index(x) for x in order)
    assert "; the test leans in this cohort (2 of 20 random worlds gave a word; random prices read +0.50% ± 0.20%)" in text
    assert "Signals equal the parent's saved table" in st and "this is a smoke" in (chain.out / "smoke" / "sizing.md").read_text()


def test_the_headline_sentence_and_the_lean_sentence():
    row = lambda w, share, lean=None, cover=None: {"word": w, "balance": {"matched_share": share}, "held": {"lean": lean, "coverage": cover}}               # noqa: E731
    res = {"primary_row": "H1", "headlines": {"H1": row(None, 0.613, cover="x"), "H2": row("not shown", 0.72)}}
    assert REP.headline_sentence(res) == "With Ajay's limits: no word (61% matched). With the relaxed match: not shown."
    assert REP.headline_sentence({**res, "primary_row": "H2"}) == "With the relaxed match: not shown. With Ajay's limits: no word (61% matched)."
    res["headlines"] = {"H1": row("LEAD", 0.7), "H2": row(None, 0.72, lean="y")}
    assert REP.headline_sentence(res) == "With Ajay's limits: LEAD. With the relaxed match: no word: the test leans in this cohort (72% matched)."
    x = {"xn": 0.03, "xn_se": 0.01}
    assert REP.lean_line(0.9, x, True) == "Random prices read +0.03% ± 0.02% here."
    for result in (0.05, 0.02, -0.03, 0.0):                           # inside the lean ± 2 se, or smaller than the lean
        assert REP.lean_line(result, x, True).endswith("**No larger than what this test reads on random prices.**"), result
    assert "No larger" not in REP.lean_line(-0.05, x, True)
    assert REP.lean_line(0.9, x, False) == "Random prices read +0.03% ± 0.02% here; the made-up prices do not copy the range contraction."
    say = lambda w, side="long": REP.reads({"word": w, "reads": f"<{w}>", "side": side}, 0.5)    # noqa: E731
    assert say("EDGE") == "EDGE (exploratory; second look at seen data)" and say("adds") == "adds (exploratory; second look at seen data)" and say("not shown") == "<not shown>"
    assert say(None) == "<None>. Numbers describe 50% of trades."


# ── the launcher ────────────────────────────────────────────────────────────────────────────────────────────────
FAKE = """#!/bin/sh
echo "$*" >> "$FAKE_LOG"
case "$*" in
  "ps -a "*) ;;
  *ancestor=*) printf "$FAKE_ANCESTORS" ;;
  *"{{.Image}}"*) printf "$FAKE_IMAGES" ;;
  "ps "*) printf "$FAKE_IMAGES" | cut -d' ' -f1 ;;
  *inspect*) echo sha256:fake ;;
esac
"""
LIVE = "cheetah-market-app-api-1 cheetah-api:latest\\ncheetah-market-app-cron-1 cheetah-api:latest\\ncheetah-market-app-mongo-1 mongo:7\\n"


@pytest.fixture
def launcher(tmp_path):
    script = RESEARCH / K.STUDY / "run.sh"
    if not script.exists():
        pytest.skip("the study folder is not on this machine")
    fake, log = tmp_path / "bin", tmp_path / "log"
    fake.mkdir()
    for name, text in (("docker", FAKE), ("git", "#!/bin/sh\ncase \"$*\" in *status*) ;; *) echo abc ;; esac\n")):
        (fake / name).write_text(text)
        (fake / name).chmod(0o755)
    (tmp_path / "sizing.json").write_text('{\n "stride": null\n}\n')
    (tmp_path / "events.npz").write_text("x")

    def go(stage, dow="6", hm="1200", images=LIVE, ancestors="cheetah-market-app-api-1\\ncheetah-market-app-cron-1\\n"):
        log.write_text("")
        env = {"PATH": f"{fake}:/usr/bin:/bin", "FAKE_LOG": str(log), "FAKE_ANCESTORS": ancestors, "FAKE_IMAGES": images, "STX_S": str(tmp_path), "STX_WT": str(tmp_path),
               "STX_NPZ": str(tmp_path / "events.npz"), "STX_FAKE_DOW": dow, "STX_FAKE_HM": hm}
        r = subprocess.run(["bash", str(script), stage], env=env, capture_output=True, text=True)
        calls = log.read_text().splitlines()
        assert not [x for x in calls if x.split()[0] not in ("ps", "run", "image")]             # it never stops or removes anything
        return r.returncode, [x for x in calls if x.startswith("run ")]
    return SimpleNamespace(go=go, folder=tmp_path)


def test_the_launcher_hours(launcher):
    for stage in ("test", "smoke", "size", "lean", "run"):
        assert [launcher.go(stage, "5", hm)[0] for hm in ("0844", "0845", "0930", "1604", "1605")] == [0, 2, 2, 2, 0], stage
    assert [launcher.go("freeze", "5", hm)[0] for hm in ("0845", "0929", "0930", "1604", "1605")] == [0, 0, 2, 2, 0]
    assert launcher.go("run", "7", "1200")[0] == 0 and launcher.go("nothing")[0] == 3
    log = (launcher.folder / "stages.log").read_text().splitlines()
    assert len(log) == 5 * 2 + 3 + 1 and H.lean_starts(launcher.folder) == 2 and all(x.endswith(" abc") for x in log)             # only the starts that passed


def test_the_launcher_starts_nothing_beside_another_job(launcher):
    for extra in ("lkm-suite python:3.11", "stx-study x", "a-replay x", "one-run x", "job cheetah-api:old", "cheetah-market-app-api-run-1 cheetah-api:latest"):
        assert launcher.go("test", images=LIVE + extra + "\\n") == (4, []), extra
    assert launcher.go("test", ancestors="some-job\\n") == (4, []) and launcher.go("test")[0] == 0 and launcher.go("test", images="", ancestors="")[0] == 0


def test_what_the_launcher_hands_each_stage(launcher):
    for stage in ("test", "smoke", "size", "lean", "freeze", "run"):
        code, (line,) = launcher.go(stage)
        assert code == 0 and f"--name {K.CONTAINER} --network none --cpus 4 --memory 8g" in line and "--pull never" in line and "STUDY_COMMIT=abc " in line and "STUDY_IMAGE_ID=sha256:fake" in line
        assert ("/cache:/insider:ro" in line) == (stage in ("smoke", "size", "freeze", "run")) and ("/parent/events.npz:ro" in line) == (stage in ("smoke", "size"))
        assert "/backend:/app:ro" in line and f"{PK.STUDY}:" not in line and f"{PK.STUDY}/:" not in line and " cheetah-api:lukmod-study-20261231 python -B -m " in line
    assert "--cache" not in launcher.go("lean")[1][0] and "--stride 20" in launcher.go("smoke")[1][0] and "--stride" not in launcher.go("size")[1][0]


def test_NEGATIVE_the_launcher_wants_what_a_stage_stands_on(launcher):
    f = launcher.folder
    (f / "sizing.json").write_text('{\n "stride": 20\n}\n')
    assert launcher.go("lean") == (6, [])
    (f / "sizing.json").unlink()
    assert launcher.go("lean") == (6, [])
    (f / "lean.json").write_text("{}")
    assert launcher.go("lean") == (5, [])
    (f / "events.npz").unlink()
    (f / "events.npz").mkdir()
    assert launcher.go("size") == (6, []) == launcher.go("smoke") and H.lean_starts(f) == 0


# ── the files ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_study_files_import_no_app_module():
    allowed = {"__future__", "argparse", "concurrent", "contextlib", "copy", "datetime", "gzip", "json", "math", "multiprocessing", "numpy", "pathlib", "re", "short_term_cross", "studies", "sys", "tempfile", "time", "typing"}
    for p in STUDY.glob("*.py"):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for n in ast.walk(tree):
            names = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module] if isinstance(n, ast.ImportFrom) and not n.level else []
            assert {x.split(".")[0] for x in names} <= (allowed if p.name != "beta.py" else {"__future__", "math", "numpy"}), p.name
        top = [a.name for n in tree.body if isinstance(n, ast.ImportFrom) for a in n.names]
        assert not {"outcomes", "verdict"} & set(top), p.name         # only inside functions: `size` must not load them
