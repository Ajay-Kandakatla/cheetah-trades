"""Matched controls and the balance table (spec rev 2 §3.5, critique C1, C15). NO outcome is read here.

A control is a cohort name on the same session as the signal, in the same dollar-volume tier, with a 20-session log return
and a log ADR% inside fixed distances of the trade's. Never the name itself, never a name with an up-cross of the arm's
pair or a signal of the same arm in the 20 sessions through that day. No control inside the limits = unmatched: an empty
list, never a zero.
"""
from __future__ import annotations

import math

import numpy as np

from short_term_cross import engine as E
from short_term_cross import vendor as V

from . import const as K

EMPTY = -1


def recent(up, own, t) -> np.ndarray:
    """Per name: an up-cross of the pair, or a signal of the arm itself, in the RECENT_SESSIONS sessions through t."""
    a = max(0, t + 1 - K.RECENT_SESSIONS)
    return up[:, a:t + 1].any(axis=1) | (own[:, a:t + 1].any(axis=1) if own is not None else False)


def bands(px, cuts) -> np.ndarray:
    return (px >= cuts[0]).astype(np.int8) + (px >= cuts[1]).astype(np.int8)


def _bins(lr20, cell) -> np.ndarray:
    """The decile of the 20-session return inside its tier × price-band cell that day (side row match_bin)."""
    out = np.full(lr20.size, -1)
    for c in np.unique(cell):
        at = np.flatnonzero((cell == c) & np.isfinite(lr20))
        if at.size:
            cuts = np.quantile(lr20[at], np.arange(1, K.MATCH_BINS) / K.MATCH_BINS)
            out[at] = np.searchsorted(cuts, lr20[at], side="right")
    return out


def pick(d, i, ok, sd, row, slow=None, k=V.N_CONTROLS) -> np.ndarray:
    """Positions of the controls of day-row `i`; `d` = the day's columns (lr20, ladr, lnpx, tier, m, ...), `ok` = rows
    allowed as a control that day. `row` = one of const.MATCH_ROWS."""
    x = {q: float(d[q][i]) for q in ("lr20", "ladr", "lnpx")}
    if not all(math.isfinite(v) for v in x.values()):
        return np.zeros(0, dtype=np.int64)
    c = np.flatnonzero(ok & (d["tier"] == d["tier"][i]))
    c = c[(c != i) & np.isfinite(d["lr20"][c]) & np.isfinite(d["ladr"][c])]
    dr, da = (d["lr20"][c] - x["lr20"]) / sd["lr20"], (d["ladr"][c] - x["ladr"]) / sd["ladr"]
    if row == "match_bin":
        near = (d["band"][c] == d["band"][i]) & (d["bin"][c] == d["bin"][i])
    else:
        near = (np.abs(dr) <= K.MATCH_RET_SD) & (np.abs(da) <= K.MATCH_ADR_SD)
    if row == "above":
        near &= d[f"above{slow}"][c]
    elif row == "ge20m":
        near &= d["ge20m"][c] & d["ge20m"][i]
    elif row == "no_fin":
        near &= ~d["fin"][c] & ~d["fin"][i]
    elif row == "match5":
        near &= np.abs((d["lr5"][c] - d["lr5"][i]) / sd["lr5"]) <= K.MATCH_RET5_SD
    elif row == "match_ind":
        near &= (d["grp"][c] == d["grp"][i]) & (d["grp"][i] >= 0)
    c, dr, da = c[near], dr[near], da[near]
    if c.size == 0:
        return c
    dist = dr ** 2 + da ** 2 + ((d["lnpx"][c] - x["lnpx"]) / sd["lnpx"]) ** 2
    return c[np.lexsort((d["m"][c], dist))[:k]]


def day_columns(pool, a, z, cuts) -> dict:
    d = {q: pool[q][a:z] for q in ("m", "tier", "above30", "above21", "ge20m", "fin", "grp")}
    d.update({q: pool[q][a:z].astype(np.float64) for q in ("lr20", "lr5", "ladr")})
    px = pool["px"][a:z].astype(np.float64)
    d["lnpx"], d["band"] = np.log(px), bands(px, cuts["price_bands"])
    d["bin"] = _bins(d["lr20"], d["tier"].astype(int) * 8 + d["band"])
    return d


def match_all(bk, sig, cuts, *, rows_of, log=lambda *_: None) -> dict:
    """{control set: {row name: int32 (signals × 5) pool rows, -1 = none}}. `rows_of(set)` = the match rows wanted."""
    sets = sorted({s["set"] for s in sig.values()})
    out, pool = {}, bk.pool
    sd = cuts["match_sd"]
    own = {}
    for name in sets:
        rows = sig[name]["row"]
        out[name] = {r: np.full((rows.size, V.N_CONTROLS), EMPTY, dtype=np.int32) for r in rows_of(name)}
        if name not in E.PAIRS:                                       # a plain cross is already in `up`
            own[name] = np.zeros((bk.M, bk.N), dtype=bool)
            own[name][pool["m"][rows], pool["t"][rows]] = True
    at = {name: np.searchsorted(sig[name]["row"], bk.day_at) for name in sets}
    for t in range(bk.t0, bk.t1 + 1):
        a, z = int(bk.day_at[t]), int(bk.day_at[t + 1])
        if a == z or not any(at[n][t + 1] > at[n][t] for n in sets):
            continue
        d = day_columns(pool, a, z, cuts)
        for name in sets:
            lo, hi = int(at[name][t]), int(at[name][t + 1])
            if lo == hi:
                continue
            slow = E.PAIRS.get(name, E.CROSS_SLOW)
            ok = ~recent(bk.up[slow], own.get(name), t)[d["m"]]
            for n in range(lo, hi):
                i = int(sig[name]["row"][n]) - a
                for r in out[name]:
                    got = pick(d, i, ok, sd, r, slow)
                    out[name][r][n, :got.size] = got + a
        if (t - bk.t0) % 500 == 499:
            log(f"controls: session {t - bk.t0 + 1} of {bk.t1 - bk.t0 + 1}")
    return out


def lookup(sig, ctrl, arm, row="main") -> np.ndarray:
    """The control table of `arm`, one line per signal of it (`sig[arm]`), from its control set."""
    s = sig[arm]
    if s["set"] == arm:
        return ctrl[arm][row]
    base = sig[s["set"]]
    order = np.argsort(base["cross"])
    return ctrl[s["set"]][row][order[np.searchsorted(base["cross"], s["cross"], sorter=order)]]


# ── balance ───────────────────────────────────────────────────────────────────────────────────────────────────────────
GATED = ("ret20", "price", "adr", "dollar_volume")                    # spec §3.5: "the first four"
SHOWN = GATED + ("ret5", "slope9")


def features(pool, rows) -> dict:
    p = {k: pool[k][rows].astype(np.float64) for k in ("lr20", "lr5", "ladr", "px", "adv", "s9")}
    return {"ret20": 100.0 * np.expm1(p["lr20"]), "price": np.log(p["px"]), "adr": p["ladr"],
            "dollar_volume": np.log(p["adv"]), "ret5": 100.0 * np.expm1(p["lr5"]), "slope9": p["s9"]}


def std_diff(a, b):
    """(mean a − mean b) / the root of the mean variance, over the pairs both sides know."""
    k = np.isfinite(a) & np.isfinite(b)
    a, b = a[k], b[k]
    if a.size == 0:
        return None
    gap, sd = float(a.mean() - b.mean()), math.sqrt((a.var() + b.var()) / 2.0)
    return gap / sd if sd > 0 else (0.0 if gap == 0 else math.copysign(math.inf, gap))


def balance(pool, rows, ctrl) -> dict:
    """Trades against the mean of their own controls. `ctrl` rows of only -1 = unmatched, counted, left out of the rest."""
    rows, ctrl = np.asarray(rows, dtype=np.int64), np.asarray(ctrl, dtype=np.int64)
    has = (ctrl >= 0).any(axis=1) if rows.size else np.zeros(0, dtype=bool)
    out = {"trades": int(rows.size), "matched": int(has.sum()), "matched_share": float(has.mean()) if rows.size else None,
           "std_diff": {k: None for k in SHOWN}, "means": {}, "industry_gap": None, "industries": {}}
    if not has.any():
        return out
    r, c = rows[has], ctrl[has]
    good = c >= 0
    mine, theirs = features(pool, r), features(pool, np.where(good, c, 0).ravel())
    for k in SHOWN:
        x = np.where(good, theirs[k].reshape(c.shape), np.nan)
        known = np.isfinite(x)
        with np.errstate(invalid="ignore"):
            mean = np.where(known.any(axis=1), np.where(known, x, 0).sum(axis=1) / known.sum(axis=1), np.nan)
        out["std_diff"][k] = std_diff(mine[k], mean)
        both = np.isfinite(mine[k]) & np.isfinite(mean)
        if both.any():
            out["means"][k] = [float(mine[k][both].mean()), float(mean[both].mean())]
    n_grp = int(pool["grp"].max()) + 2                                # shift by one: position 0 = no industry on file
    a = np.bincount(pool["grp"][r].astype(np.int64) + 1, minlength=n_grp) / r.size
    w = (good / good.sum(axis=1, keepdims=True))[good]
    b = np.bincount(pool["grp"][c[good]].astype(np.int64) + 1, weights=w, minlength=n_grp) / r.size
    out["industry_gap"] = float(np.abs(a - b).sum() / 2)
    out["industries"] = {int(g) - 1: [float(a[g]), float(b[g])] for g in np.argsort(-np.abs(a - b), kind="stable")[:5]}
    return out


def balance_fails(b) -> list:
    """Why this cell gets no verdict word (spec §3.5, §3.7); empty = it may have one. An unknown number fails."""
    if b.get("trades") == 0:
        return ["no trades"]
    why = []
    for k in GATED:
        x = b["std_diff"][k]
        if x is None:
            why.append(f"{k} unknown")
        elif not abs(x) <= K.BALANCE_MAX:
            why.append(f"{k} {x:.3f} over {K.BALANCE_MAX}")
    if b["matched_share"] is None or b["matched_share"] < K.MATCHED_MIN:
        why.append("under two thirds of trades matched")
    return why
