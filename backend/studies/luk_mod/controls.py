"""Matched controls (prereg §5, §10 C3). NO outcome is read here. The distances, the limits and the balance table are
yesterday's (`studies.st_cross.controls`). What is new: a control has no signal of THE SAME ARM in the 20 sessions through t
(never the EMA30 cross), and `above` is asked per side.
"""
from __future__ import annotations

import math

import numpy as np

from short_term_cross import vendor as V
from studies.st_cross import const as B
from studies.st_cross import controls as C

from . import const as K

EMPTY = C.EMPTY
balance, balance_fails, std_diff, bands = C.balance, C.balance_fails, C.std_diff, C.bands


def recent(own, t) -> np.ndarray:
    """Per name: a signal of the arm itself in the RECENT_SESSIONS sessions through t."""
    return own[:, max(0, t + 1 - B.RECENT_SESSIONS):t + 1].any(axis=1)


def day_columns(pool, a, z, cuts) -> dict:
    d = {q: pool[q][a:z] for q in ("m", "tier", "above_bull", "above_bear", "ge20m", "fin", "grp")}
    d.update({q: pool[q][a:z].astype(np.float64) for q in ("lr20", "lr5", "ladr")})
    px = pool["px"][a:z].astype(np.float64)
    d["lnpx"], d["band"] = np.log(px), C.bands(px, cuts["price_bands"])
    d["bin"] = C._bins(d["lr20"], d["tier"].astype(int) * 8 + d["band"])
    return d


def pick_rows(d, i, ok, sd, rows, above, k=V.N_CONTROLS) -> dict:
    """`st_cross.controls.pick` for several match rows of one signal at once; equal to it row by row (tested)."""
    none = np.zeros(0, dtype=np.int64)
    x = {q: float(d[q][i]) for q in ("lr20", "ladr", "lnpx")}
    if not all(math.isfinite(v) for v in x.values()):
        return {r: none for r in rows}
    same = ok & (d["tier"] == d["tier"][i])
    dr, da = (d["lr20"] - x["lr20"]) / sd["lr20"], (d["ladr"] - x["ladr"]) / sd["ladr"]
    near = np.flatnonzero(same & (np.abs(dr) <= B.MATCH_RET_SD) & (np.abs(da) <= B.MATCH_ADR_SD))
    near = near[near != i]
    out = {}
    for r in rows:
        c = near
        if r == "match_bin":
            c = np.flatnonzero(same & np.isfinite(dr) & np.isfinite(da) & (d["band"] == d["band"][i]) & (d["bin"] == d["bin"][i]))
            c = c[c != i]
        elif r == "above":
            c = c[d[f"above_{above}"][c]]
        elif r == "ge20m":
            c = c[d["ge20m"][c] & d["ge20m"][i]]
        elif r == "no_fin":
            c = c[~d["fin"][c] & ~d["fin"][i]]
        elif r == "match5":
            c = c[np.abs((d["lr5"][c] - d["lr5"][i]) / sd["lr5"]) <= B.MATCH_RET5_SD]
        elif r == "match_ind":
            c = c[(d["grp"][c] == d["grp"][i]) & (d["grp"][i] >= 0)]
        elif r != "main":
            raise ValueError(r)
        if c.size:
            dist = dr[c] ** 2 + da[c] ** 2 + ((d["lnpx"][c] - x["lnpx"]) / sd["lnpx"]) ** 2
            c = c[np.lexsort((d["m"][c], dist))[:k]]
        out[r] = c
    return out


def match_all(bk, sig, cuts, *, rows_of, log=lambda *_: None) -> dict:
    """{signal list: {match row: int32 (signals × 5) pool rows, -1 = none}}."""
    pool, sd, out = bk.pool, cuts["match_sd"], {}
    for s in sig:
        out[s] = {r: np.full((sig[s]["row"].size, V.N_CONTROLS), EMPTY, dtype=np.int32) for r in rows_of(s)}
    above = {a.sig: a.above for a in K.ARMS}
    at = {s: np.searchsorted(sig[s]["row"], bk.day_at) for s in sig}
    for t in range(bk.t0, bk.t1 + 1):
        a, z = int(bk.day_at[t]), int(bk.day_at[t + 1])
        live = [s for s in sig if at[s][t + 1] > at[s][t]]
        if a == z or not live:
            continue
        d = day_columns(pool, a, z, cuts)
        for s in live:
            ok = ~recent(bk.own[s], t)[d["m"]]
            for n in range(int(at[s][t]), int(at[s][t + 1])):
                for r, got in pick_rows(d, int(sig[s]["row"][n]) - a, ok, sd, tuple(out[s]), above[s]).items():
                    out[s][r][n, :got.size] = got + a
        if (t - bk.t0) % 500 == 499:
            log(f"controls: session {t - bk.t0 + 1} of {bk.t1 - bk.t0 + 1}")
    return out


def stop_gap(dist, rows, ctrl) -> dict:
    """The stop distance of the trades against the mean of their own controls, in ranges (C2). Printed, never a gate."""
    rows, ctrl = np.asarray(rows, dtype=np.int64), np.asarray(ctrl, dtype=np.int64)
    if not rows.size:
        return {"trade_median": None, "control_median": None, "std_diff": None}
    good = ctrl >= 0
    x = np.where(good, dist[np.where(good, ctrl, 0)].astype(np.float64), np.nan)
    known = np.isfinite(x)
    mean = np.where(known.any(axis=1), np.where(known, x, 0).sum(axis=1) / np.maximum(known.sum(axis=1), 1), np.nan)
    mine = dist[rows].astype(np.float64)
    both = np.isfinite(mine) & np.isfinite(mean)
    med = lambda v: float(np.median(v[both])) if both.any() else None                            # noqa: E731
    return {"trade_median": med(mine), "control_median": med(mean), "std_diff": std_diff(mine, mean)}
