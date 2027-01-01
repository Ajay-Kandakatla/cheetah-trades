"""The made-up market of prereg §7: what this test reads when there is nothing there. Real prices are never read here.

`world` writes one random market in the layout of the panel's cache folder; `shape` reads six counts of it, no outcome; `run` measures the
lean on LEAN_SEEDS, ONCE. A finished world is kept in work/lean/ and not worked out again; lean.json is never overwritten.
"""
from __future__ import annotations

import gzip
import json
import math
import multiprocessing
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from studies.luk_mod import const as PK
from studies.luk_mod import events as EV
from studies.luk_mod import run as R
from studies.luk_mod import stats as PS
from studies.st_cross import run as BR

from . import cohort as CO
from . import const as K
from . import measure as M

HERE = Path(__file__).resolve().parent
OWN_FILES = ("__init__.py", "const.py", "beta.py", "cohort.py", "measure.py", "lean.py")       # run.py and report.py compute nothing here
FIRST, LAST = date(2017, 1, 3), date(2026, 12, 15)                    # the days of the real panel
NAMES = 1200
MARKET_SD = 0.011
DOLLARS = (5e6, 22e6, 110e6)                                          # a day, one middle per dollar-volume tier
DOLLAR_LOG_SD = 0.35

# Set on SHAPE_SEEDS with `shape` only (RUN.md has the figures), then left alone.
SHAPE = {"beta": 1.07, "beta_log_sd": 0.5,                            # beta over names: median, log sd
         "own_sd": 0.022, "with_beta": 0.4, "own_log_sd": 0.6,        # own noise a day at beta 1, how it rises with beta, its log sd over names
         "stay": 0.9, "swing": 0.2,                                   # spells: the AR(1) weight of the day before, the log sd of their width
         "open": 0.375, "tail": 0.71}                                 # noise of the open, and of the high and low, over the day's sd


def sessions() -> list:
    return [FIRST + timedelta(days=i) for i in range((LAST - FIRST).days + 1) if (FIRST + timedelta(days=i)).weekday() < 5]


def spells(rng, rows, days, stay, swing) -> np.ndarray:
    """One mean-zero AR(1) per name. The value of a day comes from the day before and a draw that the day's return does not share."""
    out, kick = np.empty((rows, days)), rng.normal(0.0, swing, (rows, days))
    out[:, 0] = kick[:, 0]
    for t in range(1, days):
        out[:, t] = stay * out[:, t - 1] + math.sqrt(1.0 - stay * stay) * kick[:, t]
    return out


def world(root, seed, names=None) -> Path:
    """One market with a made-up SPY and QQQ and `names` stocks that have a beta and a range, and no signal. Each day's mean log return is
    minus half that day's variance, so no day and no name drifts up for being volatile."""
    root, n, days = Path(root), names or NAMES, sessions()
    rng, N, s = np.random.default_rng(seed), len(days), SHAPE
    market = rng.normal(0.0, MARKET_SD, N)
    beta = s["beta"] * np.exp(rng.normal(0.0, s["beta_log_sd"], n))
    level = s["own_sd"] * beta ** s["with_beta"] * np.exp(rng.normal(0.0, s["own_log_sd"], n))
    own = level[:, None] * np.exp(spells(rng, n, N, s["stay"], s["swing"]))
    var = (beta[:, None] * MARKET_SD) ** 2 + own ** 2
    ret = beta[:, None] * market + own * rng.normal(0.0, 1.0, (n, N)) - var / 2.0
    ret = np.vstack([ret, np.tile(market - MARKET_SD ** 2 / 2.0, (2, 1))])
    sd = np.vstack([np.sqrt(var), np.full((2, N), MARKET_SD)])
    c = np.exp(np.cumsum(ret, axis=1)) * rng.uniform(40, 90, n + 2)[:, None]
    c[n + 1] = c[n]                                                   # QQQ is the same market
    o = c * np.exp(rng.normal(0.0, 1.0, c.shape) * s["open"] * sd)
    h = np.maximum(o, c) * np.exp(np.abs(rng.normal(0.0, 1.0, c.shape)) * s["tail"] * sd)
    lo = np.minimum(o, c) * np.exp(-np.abs(rng.normal(0.0, 1.0, c.shape)) * s["tail"] * sd)
    dollars = np.array([DOLLARS[i % len(DOLLARS)] for i in range(n)] + [DOLLARS[-1]] * 2)
    v = dollars[:, None] * np.exp(rng.normal(0.0, DOLLAR_LOG_SD, c.shape)) / c
    symbols = [f"S{i:04d}" for i in range(n)] + [K.BENCH, "QQQ"]
    (root / "panel").mkdir(parents=True)
    for f, x in (("o", o), ("h", h), ("l", lo), ("c", c), ("v", v)):
        np.save(root / "panel" / f"{f}.npy", x.astype(np.float32))
    (root / "panel" / "symbols.json").write_text(json.dumps(symbols))
    (root / "panel" / "sessions.json").write_text(json.dumps([d.isoformat() for d in days]))
    for d in ("types", "sic"):
        (root / "massive" / d).mkdir(parents=True)
    types = {x: {"type": "CS" if i < n else "ETF"} for i, x in enumerate(symbols)}
    with gzip.open(root / "massive" / "types" / f"{PK.SPAN_START}.json.gz", "wt") as fh:
        json.dump(types, fh)
    with gzip.open(root / "massive" / "splits.json.gz", "wt") as fh:
        json.dump({"splits": {}}, fh)
    return root


def _book(root, cuts):
    """The study's own code on one world: signals with the parent's frozen gap limit, beta, cohorts."""
    inp = EV.Inputs(root, R.PKG / "groups.json")
    bk = EV.build(inp, tau=cuts["tau"])
    CO.attach(bk, inp)
    return bk, CO.masks(bk)


def shape(seed, cuts, names=None) -> dict:
    """The six figures of SHAPE_REAL on one world. Loads no outcome module and refuses the seeds the lean is measured on."""
    if seed in K.LEAN_SEEDS:
        raise ValueError(f"seed {seed} is kept for the one run of `lean`")
    with tempfile.TemporaryDirectory() as tmp:
        bk, of = _book(world(Path(tmp) / "cache", seed, names), cuts)
    vw = CO.view(bk, of["B15"])
    return M.shape_figures(bk, of, vw, CO.match(vw, cuts, "parent", (K.BASE,))[K.BASE]["main"], cuts)


# ── one world ───────────────────────────────────────────────────────────────────────────────────────────────────
def _means(cx, arm=K.BASE) -> dict:
    """{line: mean net and gross over controls, both halves together} of one arm at the loaded hold."""
    out = {}
    for line in PK.LINES:
        T = PS.joined(R._table(cx.on(line), arm))
        out[line] = {"xn": M.mean(T["XN"]), "xg": M.mean(T["XG"])}
    return out


def _tq_adds(cx) -> dict:
    T = PS.joined(R._table(cx.on(PK.WORD_LINE), K.BASE))
    flag = cx.pool["tq"][T["row"]]
    both = {q: [M.mean(T[k][flag == want]) for want in (EV.YES, EV.NO)] for q, k in (("xn", "XN"), ("xg", "XG"))}
    return {PK.WORD_LINE: {q: None if None in x else x[0] - x[1] for q, x in both.items()}}


def _word(cx) -> str:
    """The word of one headline row with the coverage, balance and lean rules set aside."""
    from studies.luk_mod import verdict as W
    c = R.cells(cx, arms=(K.BASE,), primaries=((K.BASE, K.HEAD_H),), level_primary=K.LEVEL_HEADLINE, level_others=K.LEVEL_HEADLINE,
                robust=PK.robust_rows)[0]
    return W.word(c["later"], side=cx.side, balance_fails=[], robust=c["robust"], placebo=c["placebo"], earlier=c["earlier"],
                  limits=BR.limits())[0]


def one_world(seed, cuts, names=None) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = world(Path(tmp) / "cache", seed, names)
        bk, of = _book(root, cuts)
        market, vws = R.Market(root, bk, cuts), CO.views(bk, of)
    cxs = {c: CO.contexts(vw, cuts, draws=K.LEAN_DRAWS, sets=K.LEAN_SETS, relaxed=c == K.HEAD_COHORT) for c, vw in vws.items()}
    got = {"seed": seed, "shape": M.shape_figures(bk, of, vws[K.HEAD_COHORT], cxs[K.HEAD_COHORT]["parent"].ctrl[K.BASE]["main"], cuts), "cells": [], "words": {}, "rows": {}}
    M.let_go(bk, vws)
    put = lambda c, arm, h, x: got["cells"].append({"cohort": c, "arm": arm, "h": h, "lines": x})                       # noqa: E731
    for h, side in M.loaded(market, vws, cxs, stress=False):
        for c, group in cxs.items():
            cx = group["parent"]
            for arm in K.ARMS:
                if PK.ARM[arm].side == side:
                    put(c, arm, h, _means(cx, arm))
            if side == PK.ARM[K.BASE].side:
                put(c, K.TQ, h, _means(M.tq_context(cx, cx.pool["tq"])))
                put(c, TQ_ADDS, h, _tq_adds(cx))
        for row in K.HEADLINES:
            if (h, side) == (row.h, PK.ARM[row.arm].side):
                cx = cxs[row.cohort][row.match]
                got["rows"][row.key], got["words"][row.key] = _means(cx), _word(cx)
    return got


TQ_ADDS = "TQ_adds"                                                   # pass minus fail inside BASE: one of the 167, so it has a lean too


# ── the one run ─────────────────────────────────────────────────────────────────────────────────────────────────
def code_files() -> dict:
    """{name: path} of every code file this stage loads besides run.py."""
    return {**R.frozen_code(), **{f"studies/luk_mod_hb/{f}": HERE / f for f in OWN_FILES}}


def _job(args):
    """One world in its own process: worked out, written, and not kept in memory."""
    seed, cuts, names, code, path = args
    t = time.time()
    BR.write_json(path, {**one_world(seed, cuts, names), "code": code, "seconds": round(time.time() - t, 1)})
    return seed


def _spread(xs) -> tuple:
    """(mean, standard error over the worlds that have a number)."""
    x = np.array([v for v in xs if v is not None], dtype=float)
    return (float(x.mean()) if x.size else None, float(x.std(ddof=1) / math.sqrt(x.size)) if x.size > 1 else None)


def _pooled(per_world) -> dict:
    """{line: {xn, xn_se, xg, xg_se}} of one cell over the worlds."""
    out = {}
    for line in per_world[0]:
        for q in ("xn", "xg"):
            out.setdefault(line, {}).update(zip((q, f"{q}_se"), _spread([w[line][q] for w in per_world])))
    return out


def copied(real, reached) -> bool:
    """Do the made-up prices have the real range contraction? Both gaps within MARK_MAX of the real one and of the same sign."""
    def near(k):
        a, b = real.get(k), reached.get(k)
        return a is not None and b is not None and round(abs(a - b), 12) <= K.MARK_MAX and a * b > 0
    return near("range_gap") and near("stop_gap")


def judged(words) -> dict:
    """{"count", "no_word"} of one headline row: LEAD, EDGE and INVERTED all count."""
    from studies.luk_mod import verdict as W
    n = sum(w in (W.LEAD, W.EDGE, W.INVERTED) for w in words)
    return {"words": list(words), "count": n, "no_word": n >= K.LEAN_NO_WORD}


def summary(worlds, real) -> dict:
    """lean.json from the finished worlds, in the order of their seeds."""
    reached = {k: _spread([w["shape"][k] for w in worlds])[0] for k in K.SHAPE_REAL}
    keys = [(c["cohort"], c["arm"], c["h"]) for c in worlds[0]["cells"]]
    at = [{(c["cohort"], c["arm"], c["h"]): c["lines"] for c in w["cells"]} for w in worlds]
    rows = {}
    for row in K.HEADLINES:
        lines = _pooled([w["rows"][row.key] for w in worlds])
        rows[row.key] = {**judged([w["words"][row.key] for w in worlds]), **lines[PK.WORD_LINE], "lines": lines}
    return {"seeds": [w["seed"] for w in worlds], "shape": {"real": {k: real.get(k) for k in K.SHAPE_REAL}, "reached": reached, "set": SHAPE},
            "contraction_copied": copied(real, reached), "rows": rows,
            "cells": [{"cohort": c, "arm": a, "h": h, "lines": _pooled([w[c, a, h] for w in at])} for c, a, h in keys]}


def run(out, workers):
    out = Path(out)
    if (out / "lean.json").exists():
        raise BR.Stop(5, "`lean` has run: lean.json stays as it is")
    sizing = BR.read_json(out / "sizing.json")
    if not sizing or sizing.get("stride"):
        raise BR.Stop(6, "run `size` first, on every name")
    cuts, code = BR.read_json(out / "cutpoints.json"), {k: BR.sha256(p) for k, p in code_files().items()}
    if {k: sizing["code"].get(k) for k in code} != code:
        raise BR.Stop(7, "the code `lean` uses changed since `size`: run `size` again before the one run of `lean`")
    folder, todo = out / BR.WORK / "lean", []
    for seed in K.LEAN_SEEDS:
        path = folder / f"seed_{seed:02d}.json"
        old = BR.read_json(path)
        if old is None:
            todo.append((seed, cuts, NAMES, code, str(path)))
        elif old["code"] != code:
            raise BR.Stop(7, f"{path.name} was worked out with other code")
    BR.say(f"lean: {len(todo)} of {len(K.LEAN_SEEDS)} worlds to work out, {workers} at a time")
    if workers > 1 and len(todo) > 1:                                 # fresh processes for each group; one that dies stops the stage, and the
        for n in range(0, len(todo), workers):                        # worlds already written stay
            with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn")) as pool:
                for seed in pool.map(_job, todo[n:n + workers]):
                    BR.say(f"lean: world {seed} done")
    else:
        for job in todo:
            BR.say(f"lean: world {_job(job)} done")
    worlds = [BR.read_json(folder / f"seed_{seed:02d}.json") for seed in K.LEAN_SEEDS]
    BR.write_json(out / "lean.json", {**summary(worlds, sizing["shape"]), "code": code})
