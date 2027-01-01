"""Who is in which cohort, and the parent's table cut to one of them (prereg §3, §5, §8). NO outcome is read here: every value at
session t reads bars <= t.

A `view` is the parent's Book holding only one cohort's name-days. The parent's own functions then draw controls, random names and
shifted dates from the cohort with no change to them. `own` stays the full matrix: a signal on a day the name was out of the cohort
still keeps it out as a control.
"""
from __future__ import annotations

from contextlib import contextmanager

import numpy as np

from short_term_cross import vendor as V
from studies.luk_mod import const as PK
from studies.luk_mod import controls as PC
from studies.luk_mod import events as EV
from studies.luk_mod import formula as F
from studies.luk_mod import stats as PS
from studies.st_cross import const as B
from studies.st_cross import controls as BC
from studies.st_cross import events as BE
from studies.st_cross import run as BR

from . import beta as BT
from . import const as K

CARRIED = ("t0", "t1", "N", "M", "names", "symbols", "split", "span0", "last", "group_codes", "funnel", "tau", "own")
LIMITS = {"parent": None, "ret30": K.RET30}


def _bench(inp) -> EV.Name:
    """SPY, with a close on every session. There is no second source: a missing or broken SPY stops the study."""
    if K.BENCH not in inp.symbols:
        raise BR.Stop(6, f"{K.BENCH} is not in the panel")
    nm = EV.Name(inp, inp.symbols.index(K.BENCH))
    if nm.q.size != len(inp.sessions):
        raise BR.Stop(6, f"{K.BENCH} has no close on {len(inp.sessions) - nm.q.size} sessions")
    return nm


def bench_returns(inp) -> np.ndarray:
    nm = _bench(inp)
    return BT.log_returns(nm.q, nm.c, len(inp.sessions))


def attach(bk, inp) -> None:
    """Adds beta, adr_pct, tq and tq20 to the pool. `bk.jump252` = one of the 252 returns behind the beta is a move to double or
    more, or to half or less: counted and printed, used nowhere."""
    p, bench = bk.pool, bench_returns(inp)
    P = p["m"].size
    beta, adr, jump = np.full(P, np.nan), np.full(P, np.nan), np.zeros(P, dtype=bool)
    tq, tq20 = (np.full(P, F.UNKNOWN, dtype=np.int8) for _ in range(2))
    order = np.lexsort((p["t"], p["m"]))
    first = np.searchsorted(p["m"][order], np.arange(bk.M + 1))
    for m, i in enumerate(bk.names):
        rows = order[first[m]:first[m + 1]]
        if not rows.size:
            continue
        nm, t = EV.Name(inp, int(i)), p["t"][rows]
        for a, z in nm.runs:
            q, c = nm.q[a:z], nm.c[a:z]
            at = rows[(t >= q[0]) & (t <= q[-1])]
            if not at.size:
                continue
            k = p["k"][at].astype(np.int64)
            if not np.array_equal(q[k], p["t"][at]):
                raise ValueError(f"{nm.sym}: the table and the bars disagree")
            beta[at] = BT.run_beta(q, c, bench)[k]
            with np.errstate(all="ignore"):
                raw = (BE.roll_mean(nm.h[a:z] / nm.l[a:z], V.ADR_PERIOD) - 1.0) * 100.0
            adr[at] = [round(x, 2) for x in raw[k].tolist()]
            big = np.abs(np.diff(np.log(c))) >= np.log(2.0)
            seen = np.concatenate([[0, 0], np.cumsum(big)])           # seen[k + 1] = such returns on bars 1 … k
            jump[at] = seen[k + 1] - seen[np.maximum(k + 1 - K.LOOKBACK, 0)] > 0
            good, slow = _trend(nm.h[a:z], nm.l[a:z], c)
            tq[at], tq20[at] = good[k], slow[k]
    p.update({"beta": beta, "adr_pct": adr, "tq": tq, "tq20": tq20})
    bk.jump252 = jump


def _trend(h, l, c) -> tuple:                                                                   # noqa: E741
    """(TQ, TQ20) at each bar: close over the EMA50, the EMA9 and EMA21 over their values F.BACK bars earlier, and the EMA50 over its
    own value F.BACK (TQ) or TREND_SLOW (TQ20) bars earlier."""
    x = F.lines(h, l, c)
    c, e9, e21, e50 = (x[k] for k in ("c", "e9", "e21", "e50"))
    with np.errstate(invalid="ignore"):
        fast = F.both(F.state(e9 > F.lag(e9, F.BACK), e9, F.lag(e9, F.BACK)), F.state(e21 > F.lag(e21, F.BACK), e21, F.lag(e21, F.BACK)))
        trend = [F.state((c > e50) & (e50 > F.lag(e50, n)), e50, F.lag(e50, n)) for n in (F.BACK, K.TREND_SLOW)]
    return tuple(F.both(s, fast) for s in trend)


def masks(bk) -> dict:
    """{cohort: one bool per pool row}, each decided at the close of t. An unrated name is in none of the beta cohorts."""
    p = bk.pool
    top, bk.top_cut = BT.top_share(p["beta"], bk.day_at, K.TOP_PCT)
    with np.errstate(invalid="ignore"):
        return {"B15": p["beta"] >= K.B15_MIN, "B20": p["beta"] >= K.B20_MIN, "BT20": top, "ADR5": p["adr_pct"] >= K.ADR_MIN}


def view(bk, mask) -> EV.Book:
    """The cohort's own table. `rows` = the row of each of its name-days in the full table."""
    vw, rows = EV.Book(), np.flatnonzero(mask)
    for k in CARRIED:
        setattr(vw, k, getattr(bk, k))
    vw.rows = rows
    vw.pool = {k: x[rows] for k, x in bk.pool.items()}
    vw.day_at = np.searchsorted(vw.pool["t"], np.arange(bk.N + 1))
    new = np.full(mask.size, -1, dtype=np.int64)
    new[rows] = np.arange(rows.size)
    vw.sig = {}
    for s, x in bk.sig.items():
        r = new[x["row"]]
        vw.sig[s] = {"row": r[r >= 0], "set": x["set"]}
    return vw


def views(bk, of=None) -> dict:
    return {c: view(bk, m) for c, m in (of or masks(bk)).items()}


# ── controls ────────────────────────────────────────────────────────────────────────────────────────────────────
@contextmanager
def ret_limit(match):
    """The whole difference between H1 and H2. "parent" changes nothing; "ret30" widens the limit on the 20-session return while the
    block runs. The scales are not touched, so the distances and the order of the nearest stay the parent's."""
    if match not in LIMITS:
        raise ValueError(match)
    was = B.MATCH_RET_SD
    if LIMITS[match] is not None:
        B.MATCH_RET_SD = LIMITS[match]
    try:
        yield
    finally:
        B.MATCH_RET_SD = was


def match(vw, cuts, limit, arms, log=lambda *_: None) -> dict:
    """{arm: {match row: table}}, every row of PK.match_rows under one limit."""
    with ret_limit(limit):
        return PC.match_all(vw, {s: vw.sig[s] for s in arms}, cuts, rows_of=PK.match_rows, log=log)


def contexts(vw, cuts, *, draws, sets, relaxed, log=lambda *_: None) -> dict:
    """{"parent": every arm under the parent's limits}, and with `relaxed` (B15 only) "ret30": BASE alone, on its own full set of
    controls. Another arm asked of that one fails; it never falls back to the other match."""
    want = {"parent": K.ARMS, **({"ret30": (K.BASE,)} if relaxed else {})}
    return {limit: PS.Context(vw, {s: vw.sig[s] for s in arms}, match(vw, cuts, limit, arms, log), cuts, draws=draws, sets=sets, seed=PK.SEED)
            for limit, arms in want.items()}


# ── market regime and gaps ──────────────────────────────────────────────────────────────────────────────────────
def regime(inp) -> np.ndarray:
    """Per ENTRY session j: 1 = SPY closed over its REGIME_BARS-session average on the signal day j − 1, 0 = at or under it, −1 =
    not known. The entry day's own close is never read."""
    c = _bench(inp).c
    over = F.state(c > F.roll(c, K.REGIME_BARS, "mean"), F.roll(c, K.REGIME_BARS, "mean"))
    return F.before(over)


def gap(x, rows, ctrl) -> dict:
    """One column of the trades against the mean of their own controls, over the trades where both are known."""
    rows, ctrl = np.asarray(rows, dtype=np.int64), np.asarray(ctrl, dtype=np.int64)
    out = dict.fromkeys(("trade_mean", "control_mean", "trade_median", "control_median", "std_diff"))
    if not rows.size:
        return {**out, "marked": False}
    good = ctrl >= 0
    y = np.where(good, np.asarray(x)[np.where(good, ctrl, 0)].astype(np.float64), np.nan)
    known = np.isfinite(y)
    theirs = np.where(known.any(axis=1), np.where(known, y, 0.0).sum(axis=1) / np.maximum(known.sum(axis=1), 1), np.nan)
    mine = np.asarray(x)[rows].astype(np.float64)
    both = np.isfinite(mine) & np.isfinite(theirs)
    if both.any():
        out.update({"trade_mean": float(mine[both].mean()), "control_mean": float(theirs[both].mean()),
                    "trade_median": float(np.median(mine[both])), "control_median": float(np.median(theirs[both])),
                    "std_diff": BC.std_diff(mine, theirs)})
    return {**out, "marked": out["std_diff"] is not None and abs(out["std_diff"]) > K.MARK_MAX}
