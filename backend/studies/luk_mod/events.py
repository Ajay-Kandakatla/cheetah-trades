"""Who is in, which bars are a signal, and the cut points (prereg §1-§3, §10). NO outcome is computed in this file: every number
at session t reads bars <= t.

The cohort, the clean runs and the inputs are yesterday's (`studies.st_cross.events`, `short_term_cross.engine`); the one
difference is the floor of 252 bars since the last restart, for a signal, a control and a placebo name alike. `formula`
decides every signal. Two tables:
  pool  one row per name-day in the cohort, sorted by day, then name
  sig   {signal list: pool rows of its fresh signals}
"""
from __future__ import annotations

from collections import Counter

import numpy as np

from short_term_cross import engine as E
from short_term_cross import vendor as V
from studies.st_cross import const as B
from studies.st_cross import events as BE

from . import const as K
from . import formula as F

FIELDS, IN, Inputs, Name = BE.FIELDS, BE.IN, BE.Inputs, BE.Name
YES, NO, UNKNOWN = F.YES, F.NO, F.UNKNOWN
REASONS = BE.REASONS + ("short_252",)


class Book:
    """The tables. `names` = panel rows of the names that were ever CS or ADRC; `m` everywhere = a position in it."""


def _cohort_bars(nm, inp, by_list, a, z, t0, t1, group, reason_row) -> tuple:
    """(the bars of one run that are in the cohort, its 50-bar dollar volume); the reason of every other one goes to `reason_row`."""
    q = nm.q[a:z]
    lo, hi = int(np.searchsorted(q, t0)), int(np.searchsorted(q, t1, side="right"))
    if lo >= hi:
        return np.zeros(0, dtype=np.int64), None
    adv = BE.roll_mean(nm.dollars[a:z], V.AVG_VOL_WINDOW)
    ok = []
    for k, (p, d, t) in enumerate(zip(nm.px[a:z][lo:hi].tolist(), adv[lo:hi].tolist(), q[lo:hi].tolist()), lo):
        L = inp.list_at[t]
        typ = by_list[L] if L >= 0 else None
        why = E.cohort_reason(typ in B.TYPES, p, None if d != d else d, k, group)
        if why is None and k < F.MIN_BARS:
            why = "short_252"
        reason_row[t] = IN if why is None else REASONS.index(why)
        if why is None:
            ok.append(k)
    return np.array(ok, dtype=np.int64), adv


def _columns(nm, a, z, ok, adv, by_list, inp, bench) -> dict:
    """What is known at each cohort bar of one run."""
    q, c, h, l = nm.q[a:z], nm.c[a:z], nm.h[a:z], nm.l[a:z]                                     # noqa: E741
    x = F.lines(h, l, c)
    st = F.states(x)
    r = np.ones(c.size)
    r[1:] = c[1:] / c[:-1]
    jump = np.concatenate([[0], np.cumsum((r >= B.UNSPLIT_WATCH_RATIO) | (r <= 1 / B.UNSPLIT_WATCH_RATIO))])
    printed = nm.px[a:z] / c                                          # back to the printed prices of each day
    with np.errstate(all="ignore"):
        adr = (BE.roll_mean(h / l, V.ADR_PERIOD) - 1.0) * 100.0
        ladr = np.where(adr > 0, np.log(adr), np.nan)
        lr20, lr5 = (np.log1p(BE.back_return(c, n) / 100.0) for n in (B.MATCH_RET_BARS, E.K))
    own = BE.back_return(c, E.RS_SESSIONS)
    qqq = np.array([bench.get(t, np.nan) for t in q.tolist()], dtype=np.float64)
    opened = np.abs(nm.o[a:z] - F.lag(c, 1)) > x["atr"]
    out = {"t": q, "k": np.arange(c.size), "px": nm.px[a:z], "adv": adv, "lr20": lr20, "lr5": lr5, "ladr": ladr,
           "s9": 100.0 * x[f"s{F.BACK}_9"] / F.BACK, "g": x["g"], "G": x["G"], "vs_qqq": own - qqq,
           "vol_rec": F.volume_recovery(nm.v[a:z]), "run63": F.run_before(c), "speed": F.speed(x),
           "lo5": x["low5"] * printed, "hi5": x["high5"] * printed, "atr": x["atr"] * printed,
           "zone": st["zone"], "trend_bull": st["trend_bull"],
           "trend_bear": st["trend_bear"], "above_bull": st["fast_over"] == YES, "above_bear": st["fast_under"] == YES,
           "turn_bull": F.before(st["up3"]) == NO, "turn_bear": F.before(st["down3"]) == NO, "quiet": F.quiet(st),
           "runner": F.former_runner(h, l),
           "gap_open": opened}
    out = {k: v[ok] for k, v in out.items()}
    out["x2"] = (jump[ok + 1] - jump[np.maximum(ok + 1 - B.JUMP_BARS, 0)]) > 0
    out["adr"] = np.array([by_list[inp.list_at[t]] == B.TYPES[1] for t in q[ok]], dtype=bool)
    out["ge20m"] = adv[ok] >= V.SEPA_LIQUID_USD
    out["tier"] = np.where(adv[ok] >= V.LIQ_DEEP_USD, 3, np.where(adv[ok] >= V.LIQ_OK_USD, 2, 1))
    return out


DTYPES = {"m": np.int32, "t": np.int16, "k": np.int16, "tier": np.int8, "zone": np.int8, "runner": np.int8, "trend_bull": np.int8,
          "trend_bear": np.int8, **dict.fromkeys(("x2", "adr", "ge20m", "above_bull", "above_bear", "turn_bull", "turn_bear", "quiet",
                                                  "gap_open"), bool)}


def _kept_names(inp, stride, fun) -> list:
    keep = []
    for i, s in enumerate(inp.symbols):
        if inp.ever_typed(s):
            if inp.groups.get(s) == E.SHELL:
                fun["names_shell"] += 1
            else:
                keep.append(i)
    return keep[(len(keep) - 1) % stride::stride] if stride else keep


def build(inp: Inputs, *, tau=None, stride=None, log=lambda *_: None) -> Book:
    """`tau` = the frozen gap limit in ranges; None (the `size` stage) = taken here from the earlier half's cohort bars."""
    bk, fun = Book(), Counter()
    N = len(inp.sessions)
    t0, t1 = max(0, inp.span0 - 1), inp.last - 1                      # signal sessions: the entry is the next open
    keep = _kept_names(inp, stride, fun)
    M = len(keep)
    bk.names = np.array(keep, dtype=np.int64)
    bk.symbols = [inp.symbols[i] for i in keep]
    bk.t0, bk.t1, bk.N, bk.M = t0, t1, N, M
    bk.span0, bk.split, bk.last = inp.span0, inp.split, inp.last
    bk.group_codes = codes = sorted({g for g in inp.groups.values() if g != E.SHELL})
    code_of = {g: n for n, g in enumerate(codes)}
    grp = np.array([code_of.get(inp.groups.get(s), -1) for s in bk.symbols], dtype=np.int16)
    fin = np.array([str(inp.sic(s) or "") in (B.BANK_SIC | B.FUND_SIC) for s in bk.symbols], dtype=bool)
    fun["names"] = M
    bench = BE._bench(inp)["r21"]

    # pass 1: the cohort and what is known of each of its name-days
    cols, reason = {}, np.full((M, N), 254, dtype=np.uint8)
    for m, i in enumerate(keep):
        nm = Name(inp, i)
        for a, _ in nm.runs[1:]:
            fun["restart_jump" if int(nm.q[a] - nm.q[a - 1]) <= E.RESTART_GAP_SESSIONS else "restart_gap"] += 1
        by_list = [inp.type_at(nm.sym, L) for L in range(len(inp.lists))]
        for a, z in nm.runs:
            ok, adv = _cohort_bars(nm, inp, by_list, a, z, t0, t1, inp.groups.get(nm.sym), reason[m])
            if not ok.size:
                continue
            put = _columns(nm, a, z, ok, adv, by_list, inp, bench)
            put["m"] = np.full(ok.size, m)
            for key, x in put.items():
                cols.setdefault(key, []).append(x.astype(DTYPES.get(key, np.float32)))
        if m % 2000 == 1999:
            log(f"cohort: {m + 1} of {M} names")
    if not cols:
        raise ValueError("no name-day is in the cohort")
    pool = {}
    for key in list(cols):
        pool[key] = np.concatenate(cols.pop(key))
    for code, name in enumerate(REASONS):
        fun[f"day_{name}"] = int((reason[:, t0:t1 + 1] == code).sum())
    P = pool["m"].size
    fun["day_in"] = P
    log(f"cohort: {P} name-days")
    bk.tau_from = gap_limit(pool, bk.split)
    bk.tau = bk.tau_from["tau"] if tau is None else float(tau)

    # pass 2: the fresh signals. `own` also marks a signal on a day the name was out of the cohort (price, volume, type).
    own = {s: np.zeros((M, N), dtype=bool) for s in F.SIGNALS}
    first_row = np.searchsorted(pool["m"], np.arange(M + 1))
    rows = {s: [] for s in F.SIGNALS}
    for m, i in enumerate(keep):
        r0, r1 = int(first_row[m]), int(first_row[m + 1])
        if r0 == r1:
            continue                                                  # never in the cohort: no trade, no control
        nm = Name(inp, i)
        rows_t = pool["t"][r0:r1]
        for a, z in nm.runs:
            if z - a <= F.MIN_BARS:
                continue
            q = nm.q[a:z]
            old = F.min_bars_ok(z - a)
            for s, hit in F.signals(F.states(F.lines(nm.h[a:z], nm.l[a:z], nm.c[a:z]), bk.tau)).items():
                at = q[hit & old]
                own[s][m, at] = True
                at = at[(at >= t0) & (at <= t1)]
                isin = reason[m, at] == IN
                fun[f"{s}_signals"] += int(at.size)
                fun[f"{s}_out_of_cohort"] += int((~isin).sum())
                rows[s].append(r0 + np.searchsorted(rows_t, at[isin]))
        if m % 2000 == 1999:
            log(f"signals: {m + 1} of {M} names")
    pool["grp"], pool["fin"] = grp[pool["m"]], fin[pool["m"]]

    # day order: rows of one session side by side, names ascending
    order = np.lexsort((pool["m"], pool["t"]))
    new_row = np.empty(P, dtype=np.int64)
    new_row[order] = np.arange(P)
    for key in pool:
        pool[key] = pool[key][order]
    bk.pool, bk.own = pool, own
    bk.day_at = np.searchsorted(pool["t"], np.arange(N + 1))
    bk.sig = {s: {"row": np.sort(new_row[np.concatenate(v).astype(np.int64)]) if v else np.zeros(0, np.int64), "set": s}
              for s, v in rows.items()}
    bk.funnel = dict(fun)
    return bk


# ── cut points: the earlier half only ───────────────────────────────────────────────────────────────────────────
def gap_limit(pool, split) -> dict:
    """τ (§3): the gap in ranges that as many earlier-half cohort bars are under as have a gap of 1% or less."""
    at = (pool["t"].astype(np.int64) + 1 < split) & np.isfinite(pool["g"]) & np.isfinite(pool["G"])
    if not at.any():
        raise ValueError("no earlier-half bar to take the gap limit from")
    share = float((pool["g"][at] <= F.ZONE_PCT).mean())
    return {"tau": float(np.quantile(pool["G"][at].astype(np.float64), share)), "zone_share": share, "bars": int(at.sum())}


def signal_stop(pool, side) -> np.ndarray:
    """The 5-bar stop distance from the SIGNAL close, in ranges: known before the entry, so `size` may read it."""
    far = pool["px"].astype(np.float64) - pool["lo5"] if side == K.LONG else pool["hi5"].astype(np.float64) - pool["px"]
    with np.errstate(all="ignore"):
        return np.where(pool["atr"] > 0, far / pool["atr"], np.nan)


def cutpoints(bk) -> dict:
    """cutpoints.json. Reads no row whose entry is in the later half."""
    p = bk.pool
    early = {s: bk.sig[s]["row"][p["t"][bk.sig[s]["row"]].astype(np.int64) + 1 < bk.split] for s in K.CUT_ARMS}
    if not all(r.size for r in early.values()):
        raise ValueError("no earlier-half signal to take the cut points from")
    rows = early[K.CUT_ARMS[0]]                                       # critique, module table: the match scales of the headline signal
    px = p["px"][rows].astype(np.float64)
    sd = lambda k: float(np.nanstd(p[k][rows].astype(np.float64)))                               # noqa: E731
    top = lambda k, s: float(np.nanquantile(p[k][early[s]].astype(np.float64), K.TOP_THIRD))     # noqa: E731
    return {"tau": bk.tau, "zone_share": bk.tau_from["zone_share"], "zone_bars": bk.tau_from["bars"],
            "price_bands": [float(np.quantile(px, q)) for q in B.TERCILES],
            "match_sd": {"lr20": sd("lr20"), "lr5": sd("lr5"), "ladr": sd("ladr"), "lnpx": float(np.log(px).std())},
            "stop_k": {name: float(np.nanmedian(signal_stop(p, side)[early[K.STOP_K_FROM[name]]]))
                       for side, name in K.SIDE_NAME.items()},
            "run_first_min": {s: top("run63", s) for s in K.CUT_ARMS}, "cross_through_min": {s: top("speed", s) for s in K.CUT_ARMS},
            "split_entry": K.SPLIT_ENTRY, "earlier_signals": {s: int(r.size) for s, r in early.items()}}


# ── Family B flags ──────────────────────────────────────────────────────────────────────────────────────────────
def flag(pool, cuts, name, arm, rows) -> np.ndarray:
    """YES / NO / UNKNOWN of one Family B split at the signal bars `rows` of `arm`."""
    rows = np.asarray(rows, dtype=np.int64)
    if name in ("zone", "runner"):
        return pool[name][rows]
    if name == "e50":
        return pool["trend_bull" if K.ARM[arm].side == K.LONG else "trend_bear"][rows]
    column, test = {"rs_qqq": ("vs_qqq", lambda x: x > 0), "vol_recovery": ("vol_rec", lambda x: x > K.VOL_RECOVERED),
                    "run_first": ("run63", lambda x: x >= cuts["run_first_min"][arm]),
                    "cross_through": ("speed", lambda x: x >= cuts["cross_through_min"][arm])}[name]
    x = pool[column][rows].astype(np.float64)
    with np.errstate(invalid="ignore"):
        return F.state(test(x), x)
