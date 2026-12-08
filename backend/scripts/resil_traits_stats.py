"""Resilience traits study (2026-12-07) - STATS: contrasts, the SPY-return fit,
the moving-block bootstrap over whole sessions, verdicts, the after-the-low
read, the empty-world run, the names-today selection and the literal
(design 3.6, 3.6b, 3.7, 3.9, 3.10). Read-only research; nothing is served.

Unit of evidence: a SESSION inside a window. Intervals resample blocks of
consecutive sessions inside each window (never across a window edge).
No stop exists in this read: there is no stop-out rate and no room-to-risk.
"""
from __future__ import annotations

import json
import math
import zlib
from typing import Optional

import numpy as np
import pandas as pd

from scripts import high_beta_study as HBS
from scripts import resil_traits_data as D
from scripts import resil_traits_rows as R
from scripts import resiliency_study as RS

SIM_WORLD = {"days": 1514, "names": 900, "calm": (0.0009, 0.0070), "stress": (-0.0035, 0.0170),
             "enter": 0.992, "leave": 0.965, "beta": (1.05, 0.45, 0.1, 2.6),
             "sigma": (0.008, 0.012, 0.006, 0.006), "min_legs": 4, "min_tiles": 3}
SIM_SEEDS = 200

ALPHA = 1 - D.CI_PCT / 100.0
NO_STOP = ("No stop exists in this read, so there is no stop-out rate and no room-to-risk "
           "(that needs an entry, a stop and a target).")
STANDING = ("{k} sell-offs in {y} calendar years; the interval covers day-to-day variation inside "
            "them, not sell-offs differing from one another.")
LIMITS = [
    "price returns on split-adjusted grouped daily bars; dividends are not added back",
    "market cap uses today's share count and sector is today's: those traits are survivors-only",
    "RS rank is inside the window's cohort, not the scanner's universe of that day",
    "the interval covers day-to-day variation inside the sell-offs, not sell-offs differing from one another",
    "the after-the-low interval is about a fifth too narrow (blocks of 5 inside 21 sessions); read the "
    "word beside the empty-world count",
    "a delisting return is unknown: dropped, flat and total loss are printed as the two ends",
    "corporate actions that are not splits (cash deals, spin-offs) read as price crashes, a few rows per "
    "leg (BHVN 2022-10-04 inside the 2022-08-16 leg; CTVA and NCI just before 2026-10-06; MIC in 2021)",
    "the contamination flags miss most of the owner's hand list on the 2026-10-06 leg: jump_made_it "
    "catches SLS only (not GDYN, GKOS, BGS); pinned_in_window catches BMBL, ADT, BRZE but not SGRY; "
    "pinned_at_start catches none - the clean set keeps BMBL, ADT, SGRY, GDYN, GKOS, BGS (his call)",
    NO_STOP,
]


# ---------------------------------------------------------------------------
# contrast, fit, bootstrap
# ---------------------------------------------------------------------------
def contrast(k, g, a, y, L):
    """Drop rows with a non-finite y or a, or g < 0; then RS.cell_contrast."""
    k, g = np.asarray(k, dtype=np.int64), np.asarray(g, dtype=np.int64)
    a, y = np.asarray(a, dtype=float), np.asarray(y, dtype=float)
    ok = np.isfinite(y) & np.isfinite(a) & (g >= 0)
    return RS.cell_contrast(k[ok], g[ok], a[ok], y[ok], L)


def slope_fit(num, w, x, idx=None):
    """Weighted LS of y = num/w on (1, x), weights w. -> (a, b), None when
    unfit; with idx, arrays per draw (NaN where unfit)."""
    num, w, x = (np.asarray(v, dtype=float) for v in (num, w, x))
    with np.errstate(invalid="ignore", divide="ignore"):
        y = np.where(w > 0, num / np.where(w > 0, w, 1.0), 0.0)
    if idx is None:
        W, X, Y = w, x, y
        ax = None
    else:
        idx = np.asarray(idx)
        W, X, Y = w[idx], x[idx], y[idx]
        ax = 1
    cnt = (W > 0).sum(axis=ax)
    Sw, Sx, Sy = W.sum(axis=ax), (W * X).sum(axis=ax), (W * Y).sum(axis=ax)
    Sxx, Sxy = (W * X * X).sum(axis=ax), (W * X * Y).sum(axis=ax)
    den = Sw * Sxx - Sx * Sx
    with np.errstate(invalid="ignore", divide="ignore"):
        a = (Sy * Sxx - Sx * Sxy) / den
        b = (Sw * Sxy - Sx * Sy) / den
    bad = (cnt < D.MIN_SESSIONS) | ~(den > 0)
    if idx is None:
        if bool(bad):
            return None
        return float(a), float(b)
    return np.where(bad, np.nan, a), np.where(bad, np.nan, b)


def pooled_draws(num, w, idx):
    num, w = np.asarray(num, dtype=float), np.asarray(w, dtype=float)
    sw = w[idx].sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(sw > 0, num[idx].sum(axis=1) / np.where(sw > 0, sw, 1.0), np.nan)


def mbb_index(win_of_session, draws=D.DRAWS, seed=D.SEED, block=D.BLOCK) -> np.ndarray:
    """Moving blocks of min(block, L) sessions inside each window run."""
    w = np.asarray(win_of_session)
    rng = np.random.default_rng(seed)
    n = len(w)
    if n == 0:
        return np.zeros((draws, 0), dtype=np.int64)
    cuts = [0] + [i for i in range(1, n) if w[i] != w[i - 1]] + [n]
    cols = []
    for s, e in zip(cuts, cuts[1:]):
        L = e - s
        b = min(block, L)
        nb = -(-L // b)
        starts = rng.integers(0, L - b + 1, size=(draws, nb))
        idx = (starts[:, :, None] + np.arange(b)[None, None, :]).reshape(draws, -1)[:, :L]
        cols.append(idx + s)
    return np.concatenate(cols, axis=1).astype(np.int64)


def _ci(draws, dp=3):
    return RS.ci_of(draws, dp)


def _excl(ci) -> bool:
    return bool(ci) and (ci[0] > 0 or ci[1] < 0)


def _sgn(ci) -> int:
    if not ci:
        return 0
    return 1 if ci[0] > 0 else (-1 if ci[1] < 0 else 0)


def p_two_sided(draws) -> Optional[float]:
    d = np.asarray(draws, dtype=float)
    d = d[np.isfinite(d)]
    if not d.size:
        return None
    p = 2 * min(float((d <= 0).mean()), float((d >= 0).mean()))
    return max(p, 1.0 / D.DRAWS)


def family_p(p, size) -> Optional[float]:
    return None if p is None else min(1.0, p * size)


def _r(v, dp=2):
    return None if v is None or not np.isfinite(v) else round(float(v), dp)


def sym_half(sym) -> int:
    return zlib.crc32(str(sym).encode("utf-8")) % 2


# ---------------------------------------------------------------------------
# units: one window (or one forward anchor) -> (num, w, x) per session
# ---------------------------------------------------------------------------
def unit_series(Y, x, a, g, ncols=None):
    Y = np.asarray(Y, dtype=float)
    if ncols is not None:
        Y = Y[:, :ncols]
    n, L = Y.shape
    xx = np.asarray(x, dtype=float)[:L]
    if n == 0 or L == 0:
        return np.zeros(L), np.zeros(L), xx
    k = np.tile(np.arange(L), n)
    num, w = contrast(k, np.repeat(g, L), np.repeat(a, L), Y.ravel(), L)
    return num, w, xx


def stack(units):
    """units = [(wid, num, w, x)] -> dict with concatenated arrays + win index."""
    if not units:
        z = np.zeros(0)
        return {"num": z, "w": z, "x": z, "win": np.zeros(0, int), "wids": []}
    wids = [u[0] for u in units]
    win = np.concatenate([np.full(len(u[1]), i) for i, u in enumerate(units)])
    return {"num": np.concatenate([u[1] for u in units]), "w": np.concatenate([u[2] for u in units]),
            "x": np.concatenate([u[3] for u in units]), "win": win, "wids": wids}


VARIANTS = ("raw", "adj", "matched", "clean", "clean_post", "trim", "sym_even", "sym_odd", "survivors")


def window_units(rows, wid, key, cache=None):
    """Every variant's (num, w, x) for one window and trait."""
    names, panel = rows["names"][wid], rows["panel"][wid]
    syms = list(panel["syms"])
    if not syms:
        L = len(panel["x"])
        z = (np.zeros(L), np.zeros(L), np.asarray(panel["x"], float))
        return {v: z for v in VARIANTS}, 0, 0, 0
    sub = names.loc[syms]
    a = R.labels(sub, key)
    g = R.cells(sub, key)
    one = np.zeros(len(sub), dtype=int)
    x = panel["x"]
    Yr, Ya = panel["Y_raw"], panel["Y_adj"]
    out = {"raw": unit_series(Yr, x, a, one), "adj": unit_series(Ya, x, a, one),
           "matched": unit_series(Ya, x, a, g)}

    def masked(mask):
        aa = a.copy()
        aa[~np.asarray(mask, bool)] = np.nan
        return unit_series(Ya, x, aa, g)
    col = lambda c: np.asarray([bool(v) if v is not None and v == v else False      # noqa: E731
                                for v in sub[c]]) if c in sub.columns else np.ones(len(sub), bool)
    out["clean"] = masked(col("clean_ex_ante"))
    out["clean_post"] = masked(col("clean_ex_post"))
    Yt = np.asarray(Ya, dtype=float).copy()
    for i, (bk, wk) in enumerate(zip(panel["best_k"], panel["worst_k"])):
        if bk >= 0:
            Yt[i, bk] = np.nan
        if wk >= 0:
            Yt[i, wk] = np.nan
    out["trim"] = unit_series(Yt, x, a, g)
    halves = np.asarray([sym_half(s) for s in syms])
    out["sym_even"] = masked(halves == 0)
    out["sym_odd"] = masked(halves == 1)
    out["survivors"] = masked(col("in_screen_universe"))
    return out, int(np.nansum(a == 1)), int(np.nansum(a == 0)), R.n_unknown(sub, key)


def _fitd(st, idx, cols=None, scale=1.0):
    """Point and draws of the intercept and slope on a stacked set."""
    if cols is not None:
        m = np.isin(st["win"], cols)
        num, w, x = st["num"] * m, st["w"] * m, st["x"]
        ii = idx[:, m] if idx is not None else None
    else:
        num, w, x, ii = st["num"], st["w"], st["x"], idx
    pt = slope_fit(num, w, x)
    if ii is None or ii.shape[1] == 0:
        da = db = np.full(D.DRAWS, np.nan)
    else:
        da, db = slope_fit(num, w, x, ii)
    a = None if pt is None else pt[0] * scale
    b = None if pt is None else pt[1]
    return a, b, np.asarray(da) * scale, np.asarray(db)


def _pool(st, idx, scale, cols=None):
    if cols is not None:
        m = np.isin(st["win"], cols)
        num, w = st["num"] * m, st["w"] * m
        ii = idx[:, m]
    else:
        num, w, ii = st["num"], st["w"], idx
    p = RS.pooled(num, w)
    d = pooled_draws(num, w, ii) * scale if ii.shape[1] else np.full(D.DRAWS, np.nan)
    return (None if p is None else p * scale), d


def _resid_pooled(st, b, scale, cols):
    if b is None:
        return None
    m = np.isin(st["win"], cols)
    num, w, x = st["num"] * m, st["w"] * m, st["x"]
    p = RS.pooled(num - b * x * w, w)
    return None if p is None else p * scale


# ---------------------------------------------------------------------------
# 3.6 one trait on one tier
# ---------------------------------------------------------------------------
def tier_windows(rows, tier):
    S = sorted([w for w in rows["windows"] if w["kind"] == "selloff" and w["tier"] == tier
                and w["id"] in rows["panel"]], key=lambda w: w["j"])
    P = sorted([w for w in rows["windows"] if w["kind"] == "placebo" and w["tier"] == tier
                and w["id"] in rows["panel"]], key=lambda w: w["j"])
    return S, P


def analyse_trait(rows, key, tier, idxS, idxP, fam_size, *, S=None, P=None, scale=None) -> dict:
    if S is None:
        S, P = tier_windows(rows, tier)
    Lbar = scale or float(rows["meta"]["typical_sessions"].get(tier) or 1.0)
    uS, uP, na, nb, nu = {v: [] for v in VARIANTS}, {v: [] for v in VARIANTS}, [], [], []
    for sets, target in ((S, uS), (P, uP)):
        for w in sets:
            u, a_n, b_n, n_unk = window_units(rows, w["id"], key)
            for v in VARIANTS:
                target[v].append((w["id"],) + tuple(u[v]))
            if sets is S:
                na.append(a_n), nb.append(b_n), nu.append(n_unk)
    st = {v: stack(uS[v]) for v in VARIANTS}
    sp = {v: stack(uP[v]) for v in VARIANTS}
    out = {"key": key, "tier": tier, "cohort": R.trait_spec(key)["cohort"],
           "n_a": int(np.median(na)) if na else 0, "n_b": int(np.median(nb)) if nb else 0,
           "n_unknown": int(np.median(nu)) if nu else 0,
           "n_legs": len(S), "n_tiles": len(P),
           "n_sessions": int((st["matched"]["w"] > 0).sum()),
           "n_placebo_sessions": int((sp["matched"]["w"] > 0).sum())}
    if rows["meta"].get("cohort") == "survivors_only":
        out["cohort"] = "survivors_only"
    for v in ("raw", "adj", "matched"):
        pS, dS = _pool(st[v], idxS, Lbar)
        out[f"{v}_pp"], out[f"{v}_ci"] = _r(pS), _ci(dS)
        if v == "matched":
            pP, dP = _pool(sp[v], idxP, Lbar)
            out["matched_placebo_pp"], out["matched_placebo_ci"] = _r(pP), _ci(dP)
            out["rev1_specific_ci"] = _ci(dS - dP, 6) if pS is not None and pP is not None else None
    out["raw_separates"] = _excl(_ci(_pool(st["raw"], idxS, Lbar)[1], 6))
    aS, bS, daS, dbS = _fitd(st["matched"], idxS, scale=Lbar)
    aP, bP, daP, dbP = _fitd(sp["matched"], idxP, scale=Lbar)
    out["no_fit"] = aS is None or aP is None
    spec = daS - daP
    out.update({"slope_pp": _r(aS), "slope_ci": _ci(daS), "placebo_pp": _r(aP), "placebo_ci": _ci(daP),
                "specific_pp": _r(None if out["no_fit"] else aS - aP), "specific_ci": _ci(spec),
                "beta_shift": _r(None if out["no_fit"] else bS - bP, 4), "beta_shift_ci": _ci(dbS - dbP, 4),
                "b_S": _r(bS, 4), "b_P": _r(bP, 4)})
    p_spec = p_two_sided(spec)
    pa, pb = p_two_sided(daS), p_two_sided(daP)
    p_gen = None if pa is None or pb is None else max(pa, pb)
    out["p_specific"], out["p_general"] = p_spec, p_gen
    out["family_p"], out["general_family_p"] = family_p(p_spec, fam_size), family_p(p_gen, fam_size)
    # sub-reads (slope series)
    pos = {w["id"]: i for i, w in enumerate(S)}
    ppos = {w["id"]: i for i, w in enumerate(P)}
    is_c = [pos[w["id"]] for w in S if w.get("role") == "is"]
    oos_w = [w for w in S if w.get("role") != "is"]
    oos_c = [pos[w["id"]] for w in oos_w]
    a_is, _, d_is, _ = _fitd(st["matched"], idxS, is_c, Lbar) if is_c else (None, None, np.full(D.DRAWS, np.nan), None)
    a_oos, b_oos, d_oos, _ = _fitd(st["matched"], idxS, oos_c, Lbar) if oos_c else \
        (None, None, np.full(D.DRAWS, np.nan), None)
    out.update({"is_pp": _r(a_is), "is_ci": _ci(d_is), "oos_pp": _r(a_oos), "oos_ci": _ci(d_oos),
                "b_oos": _r(b_oos, 4)})
    for v in ("clean", "clean_post", "trim", "sym_even", "sym_odd", "survivors"):
        a_v, _, d_v, _ = _fitd(st[v], idxS, scale=Lbar)
        out[f"{v}_pp"], out[f"{v}_ci"] = _r(a_v), _ci(d_v)
        if v in ("clean", "clean_post"):
            a_vp, _, d_vp, _ = _fitd(sp[v], idxP, scale=Lbar)
            out[f"{v}_placebo_pp"], out[f"{v}_placebo_ci"] = _r(a_vp), _ci(d_vp)
            out[f"{v}_specific_ci"] = _ci(d_v - d_vp)
    nf = [ppos[w["id"]] for w in P if not w.get("first_after_low")]
    a_nf, _, d_nf, _ = _fitd(sp["matched"], idxP, nf, Lbar) if nf else (None, None, np.full(D.DRAWS, np.nan), None)
    out["no_first_tile_pp"], out["no_first_tile_ci"] = _r(a_nf), _ci(d_nf)
    leg_years = sorted({int(w["year"]) for w in S})
    sy = [ppos[w["id"]] for w in P if int(w["year"]) in leg_years]
    a_sy, _, d_sy, _ = _fitd(sp["matched"], idxP, sy, Lbar) if sy else (None, None, np.full(D.DRAWS, np.nan), None)
    out["placebo_same_years_pp"], out["placebo_same_years_ci"] = _r(a_sy), _ci(d_sy)
    # points only
    by_year = {}
    for y in sorted({int(w["year"]) for w in oos_w}):
        cols = [pos[w["id"]] for w in oos_w if int(w["year"]) == y]
        v = _resid_pooled(st["matched"], b_oos, Lbar, cols)
        if v is not None:
            by_year[y] = _r(v)
    lolo = {}
    for w in oos_w:
        cols = [c for c in oos_c if c != pos[w["id"]]]
        pt = slope_fit(*(_masked(st["matched"], cols))) if cols else None
        lolo[w["start"]] = None if pt is None else _r(pt[0] * Lbar)
    per_leg = {w["start"]: _r(_resid_pooled(st["matched"], bS, Lbar, [pos[w["id"]]])) for w in S}
    pby = {}
    for y in sorted({int(w["year"]) for w in P}):
        cols = [ppos[w["id"]] for w in P if int(w["year"]) == y]
        v = _resid_pooled(sp["matched"], bP, Lbar, cols)
        if v is not None:
            pby[y] = _r(v)
    sgn_a = 0 if aS is None else int(np.sign(aS))
    vals = [v for v in per_leg.values() if v is not None]
    out.update({"by_year": by_year, "lolo": lolo, "per_leg": per_leg, "placebo_by_year": pby,
                "same_sign": f"{sum(1 for v in vals if np.sign(v) == sgn_a and sgn_a != 0)}/{len(vals)}"})
    carry = [w for w in oos_w if float(np.sum(st["matched"]["w"][st["matched"]["win"] == pos[w["id"]]])) > 0]
    out["n_oos_legs"] = len(carry)
    out["n_oos_years"] = len({int(w["year"]) for w in carry})
    out["_draws"] = {"aS": daS, "aP": daP}
    return out


def _masked(st, cols):
    m = np.isin(st["win"], cols)
    return st["num"] * m, st["w"] * m, st["x"]


def _all_sign(d: dict, s: int) -> bool:
    v = [x for x in d.values() if x is not None]
    return bool(v) and s != 0 and all(np.sign(x) == s for x in v)


def verdict_of(t: dict) -> tuple:
    """-> (verdict, direction, years_agree, lolo_agree) on the 3.6 rule."""
    if t.get("no_fit") or t.get("n_oos_legs", 0) < 2 or t.get("n_oos_years", 0) < 2:
        return "too_small", None, False, False
    fam = t.get("family_p")
    s = _sgn(t.get("specific_ci"))
    ya, la = _all_sign(t["by_year"], s), _all_sign(t["lolo"], s)
    if (s != 0 and _sgn(t.get("slope_ci")) == s and _sgn(t.get("oos_ci")) == s and ya and la
            and fam is not None and fam < ALPHA and _sgn(t.get("clean_ci")) == s):
        return "selloff_specific", ("a" if s > 0 else "b"), ya, la
    g = _sgn(t.get("slope_ci"))
    gfam = t.get("general_family_p")
    yg, lg = _all_sign(t["by_year"], g), _all_sign(t["lolo"], g)
    if (g != 0 and _sgn(t.get("placebo_ci")) == g and not _excl(t.get("specific_ci"))
            and _sgn(t.get("oos_ci")) == g and yg and lg and _all_sign(t["placebo_by_year"], g)
            and gfam is not None and gfam < ALPHA and _sgn(t.get("clean_ci")) == g):
        return "general_trait", ("a" if g > 0 else "b"), yg, lg
    s0 = s or g or (0 if t.get("slope_pp") is None else int(np.sign(t["slope_pp"])))
    return "no_signal", (None if s0 == 0 else ("a" if s0 > 0 else "b")), \
        _all_sign(t["by_year"], s0), _all_sign(t["lolo"], s0)


def set_index(rows, S, P, seed=D.SEED, draws=D.DRAWS):
    winS = np.concatenate([np.full(len(rows["panel"][w["id"]]["x"]), i) for i, w in enumerate(S)]) \
        if S else np.zeros(0, int)
    winP = np.concatenate([np.full(len(rows["panel"][w["id"]]["x"]), i) for i, w in enumerate(P)]) \
        if P else np.zeros(0, int)
    return mbb_index(winS, draws, seed), mbb_index(winP, draws, seed + 1)


def analyse_tier(rows, tier, keys, fam_size, *, seed=D.SEED, verdicts=True) -> dict:
    S, P = tier_windows(rows, tier)
    idxS, idxP = set_index(rows, S, P, seed)
    out = {}
    for key in keys:
        t = analyse_trait(rows, key, tier, idxS, idxP, fam_size, S=S, P=P)
        v, d, ya, la = verdict_of(t)
        t["verdict"] = v if verdicts else None
        t["direction"], t["years_agree"], t["lolo_agree"] = d, ya, la
        out[key] = t
    return out


# ---------------------------------------------------------------------------
# 3.7 after the low
# ---------------------------------------------------------------------------
LABELINGS = ("held", "hard_hit_high_beta", "book_p185", "book_mult")


def fwd_labels(fp, labeling) -> np.ndarray:
    ht = np.asarray(fp["held_tercile"])
    top = D.TERCILES - 1
    n = len(ht)
    a = np.full(n, np.nan)
    if labeling == "held":
        a[ht == top], a[ht == 0] = 1.0, 0.0
    elif labeling == "hard_hit_high_beta":
        bt = np.asarray(fp["start_beta_tercile"])
        ok = (ht >= 0) & (bt >= 0)
        a[ok] = 0.0
        a[ok & (bt == top) & (ht == 0)] = 1.0
    elif labeling == "book_p185":
        pb = np.asarray(fp["pct_below_high_c"], dtype=float)
        ok = ht >= 0
        a[ok] = 0.0
        a[ok & (ht == top) & np.isfinite(pb) & (pb <= D.BOOK_NEAR_HIGH_PCT)] = 1.0
    elif labeling == "book_mult":
        w2, dm = np.asarray(fp["within_2x"], float), np.asarray(fp["dd_mult"], float)
        a[np.isfinite(dm) & (dm > D.BOOK_DD_MULTS[-1])] = 0.0
        a[np.isfinite(w2) & (w2 == 1)] = 1.0
    return a


def fwd_cells(fp) -> np.ndarray:
    b, s = np.asarray(fp["beta_c"], float), np.asarray(fp["sigma_c"], float)
    df = pd.DataFrame({"beta": b, "sigma": s}, index=list(fp["syms"]))
    return R.cells(df, "dvol_high")                      # beta tercile x sigma quintile


def fwd_units(rows, panels_key, anchors, labeling, H, *, variant="matched", outside_later=False):
    units, years, cuts, in_later = [], [], 0, 0
    wmap = {w["id"]: w for w in rows["windows"]}
    for an in anchors:
        fp = rows[panels_key].get(an["window_id"])
        if fp is None:
            continue
        n = min(an["n"], int(fp["n_fwd"]))
        cuts += max(0, H - n)
        if n <= 0:
            continue
        a = fwd_labels(fp, labeling)
        g = fwd_cells(fp) if variant == "matched" else np.zeros(len(a), int)
        Y = fp["Y_raw"] if variant == "raw" else fp["Y_adj"]
        num, w, x = unit_series(Y, fp["x"], a, g, n)
        il = np.asarray(fp["in_later_leg"][:n], bool)
        in_later += int(il.sum())
        if outside_later:
            num, w = np.where(il, 0.0, num), np.where(il, 0.0, w)
        units.append((an["window_id"], num, w, x))
        years.append(int(wmap[an["window_id"]]["year"]))
    return units, years, cuts, in_later


def _groups(rows, panels_key, anchors, labeling):
    """Simple-return group tables on the forward sessions (3.7)."""
    acc = {"best": {"main": [], "low": [], "flat": [], "loss": [], "ended": 0},
           "worst": {"main": [], "low": [], "flat": [], "loss": [], "ended": 0}}
    for an in anchors:
        fp = rows[panels_key].get(an["window_id"])
        if fp is None:
            continue
        n = min(an["n"], int(fp["n_fwd"]))
        if n <= 0:
            continue
        a = fwd_labels(fp, labeling)
        Y = np.asarray(fp["Y_raw"], dtype=float)[:, :n]
        for i in range(len(a)):
            if not np.isfinite(a[i]):
                continue
            grp = acc["best" if a[i] == 1 else "worst"]
            row = Y[i]
            fin = np.isfinite(row)
            cum = np.cumsum(np.where(fin, row, 0.0)) / 100.0
            if fin.all():
                ret = math.exp(cum[-1]) - 1
                grp["main"].append(ret)
                grp["low"].append(min(0.0, math.exp(cum.min()) - 1))
                grp["flat"].append(ret)
                grp["loss"].append(ret)
            else:
                grp["ended"] += 1
                last = int(np.where(~fin)[0][0])
                flat = math.exp(cum[last - 1]) - 1 if last > 0 else 0.0
                grp["flat"].append(flat)
                grp["loss"].append(flat if bool(fp["pinned_at_last_print"][i]) else -1.0)

    def tab(kind):
        o = {}
        for side in ("best", "worst"):
            v = np.asarray(acc[side][kind], dtype=float) * 100
            o[f"{side}_mean_pct"] = _r(v.mean()) if v.size else None
            o[f"{side}_median_pct"] = _r(np.median(v)) if v.size else None
            o[f"{side}_up_share_pct"] = _r((v > 0).mean() * 100) if v.size else None
            o[f"n_{side}"] = int(v.size)
        return o
    main = tab("main")
    for side in ("best", "worst"):
        lo = np.asarray(acc[side]["low"], dtype=float) * 100
        main[f"{side}_low_pct"] = _r(lo.mean()) if lo.size else None
    ended = {"n_best": acc["best"]["ended"], "n_worst": acc["worst"]["ended"],
             "dropped": tab("main"), "flat": tab("flat"), "total_loss": tab("loss")}
    return main, ended


def after_low(rows, tier=D.PRIMARY_TIER, *, labeling="held", seed=D.SEED, word=True) -> dict:
    S, P = tier_windows(rows, tier)
    n_days = int(rows["meta"]["n_days"])
    out = {"verdict": None, "verdict_line": "from_confirmed, slope, h21", "stop_out_rate": None,
           "no_stop": NO_STOP}
    for H in D.H_FWD:
        aS = D.forward_anchors([{"id": w["id"], "c": w.get("c")} for w in S if not w.get("open")], H, n_days)
        aP = D.forward_anchors([{"id": w["id"], "c": w.get("c")} for w in P], H, n_days, thin=True)
        blk = {}
        uS, yS, cutS, ilS = fwd_units(rows, "fwd", aS, labeling, H)
        uP, _, _, _ = fwd_units(rows, "fwd", aP, labeling, H)
        st, sp = stack(uS), stack(uP)
        iS = mbb_index(st["win"], D.DRAWS, seed + 10 * H)
        iP = mbb_index(sp["win"], D.DRAWS, seed + 10 * H + 1)
        a_s, b_s, da_s, db_s = _fitd(st, iS, scale=H)
        a_p, b_p, da_p, db_p = _fitd(sp, iP, scale=H)
        spec = da_s - da_p
        per_leg = {}
        for i, (wid, num, w, x) in enumerate(uS):
            if b_s is None or float(np.sum(w)) <= 0:
                continue
            p = RS.pooled(num - b_s * x * w, w)
            per_leg[wid] = None if p is None else _r(p * H)
        lolo = {}
        for i, (wid, *_r_) in enumerate(uS):
            cols = [k for k in range(len(uS)) if k != i]
            pt = slope_fit(*_masked(st, cols)) if cols else None
            lolo[wid] = None if pt is None else _r(pt[0] * H)
        sgn = 0 if a_s is None else int(np.sign(a_s))
        vals = [v for v in per_leg.values() if v is not None]
        fc = {"slope_pp": _r(a_s), "slope_ci": _ci(da_s), "placebo_pp": _r(a_p), "placebo_ci": _ci(da_p),
              "specific_pp": _r(None if a_s is None or a_p is None else a_s - a_p), "specific_ci": _ci(spec),
              "beta_shift": _r(None if b_s is None or b_p is None else b_s - b_p, 4),
              "beta_shift_ci": _ci(db_s - db_p, 4),
              "same_sign": f"{sum(1 for v in vals if sgn != 0 and np.sign(v) == sgn)}/{len(vals)}",
              "lolo_agree": _all_sign(lolo, sgn), "n_legs": len(vals), "n_tiles": len(uP),
              "n_sessions": int((st["w"] > 0).sum()), "n_cut": int(cutS), "n_in_later_leg": int(ilS),
              "per_leg": per_leg,
              "legs_years": sorted({int(wy) for (wid, *_u), wy in zip(uS, yS) if per_leg.get(wid) is not None}),
              "_draws_sd": float(np.nanstd(da_s)) if np.isfinite(da_s).any() else None}
        blk["from_confirmed"] = fc
        uSo, _, _, _ = fwd_units(rows, "fwd", aS, labeling, H, outside_later=True)
        uPo, _, _, _ = fwd_units(rows, "fwd", aP, labeling, H, outside_later=True)
        sto, spo = stack(uSo), stack(uPo)
        ao, _, dao, _ = _fitd(sto, iS[:, :len(sto["num"])] if len(sto["num"]) == len(st["num"]) else
                              mbb_index(sto["win"], D.DRAWS, seed), scale=H)
        apo, _, dapo, _ = _fitd(spo, iP[:, :len(spo["num"])] if len(spo["num"]) == len(sp["num"]) else
                                mbb_index(spo["win"], D.DRAWS, seed + 1), scale=H)
        blk["outside_later_legs"] = {"slope_pp": _r(ao), "slope_ci": _ci(dao),
                                     "specific_pp": _r(None if ao is None or apo is None else ao - apo),
                                     "specific_ci": _ci(dao - dapo), "n_sessions": int((sto["w"] > 0).sum())}
        aL = D.forward_anchors([{"id": w["id"], "c": w["t"]} for w in S], H, n_days)
        fl = {"description_only": True}
        for v, nm in (("raw", "raw"), ("adj", "adj"), ("matched", "slope")):
            uL, _, _, _ = fwd_units(rows, "fwd_low", aL, labeling, H, variant=v)
            sl = stack(uL)
            iL = mbb_index(sl["win"], D.DRAWS, seed + 7)
            if nm == "slope":
                aa, _, dd, _ = _fitd(sl, iL, scale=H)
            else:
                aa, dd = _pool(sl, iL, H)
            fl[f"{nm}_pp"], fl[f"{nm}_ci"] = _r(aa), _ci(dd)
            fl["n_legs"] = len(uL)
        blk["from_low"] = fl
        blk["groups"], blk["ended"] = _groups(rows, "fwd", aS, labeling)
        out[f"h{H}"] = blk
        if H == D.H_PRIMARY and word:
            out["verdict"] = after_low_word(fc, a_s is None or a_p is None)
    return out


def after_low_word(fc, no_fit) -> str:
    if no_fit or fc["n_legs"] < 2 or len(fc["legs_years"]) < 2:
        return "too_small"
    k, K = (int(x) for x in fc["same_sign"].split("/"))
    s = _sgn(fc["slope_ci"])
    if s > 0 and _sgn(fc["specific_ci"]) > 0 and k == K and fc["lolo_agree"]:
        return "held_best_lead"
    if s < 0 and _sgn(fc["specific_ci"]) < 0 and k == K and fc["lolo_agree"]:
        return "hardest_hit_lead"
    return "no_signal"


def rev1_after_low(rows, tier=D.PRIMARY_TIER, seed=D.SEED) -> bool:
    """Revision 1's rule: raw series from the low, one cell, H_PRIMARY."""
    S, P = tier_windows(rows, tier)
    H = D.H_PRIMARY
    uS, uP = [], []
    for w in S:
        fp = rows["fwd_low"].get(w["id"])
        if fp is not None and fp["n_fwd"] >= H:
            uS.append((w["id"],) + unit_series(fp["Y_raw"], fp["x"], fwd_labels(fp, "held"),
                                               np.zeros(len(fp["syms"]), int), H))
    for w in P:
        fp = rows["fwd"].get(w["id"])
        if fp is not None and fp["n_fwd"] >= H:
            uP.append((w["id"],) + unit_series(fp["Y_raw"], fp["x"], fwd_labels(fp, "held"),
                                               np.zeros(len(fp["syms"]), int), H))
    if len(uS) < 3 or len(uP) < 2:
        return False
    st, sp = stack(uS), stack(uP)
    iS, iP = mbb_index(st["win"], D.DRAWS, seed), mbb_index(sp["win"], D.DRAWS, seed + 1)
    dS, dP = pooled_draws(st["num"], st["w"], iS), pooled_draws(sp["num"], sp["w"], iP)
    oos = list(range(len(uS) - 1))
    m = np.isin(st["win"], oos)
    dO = pooled_draws(st["num"] * m, st["w"] * m, iS[:, m])
    cs, cp, co = _ci(dS, 6), _ci(dS - dP, 6), _ci(dO, 6)
    return (_sgn(cs) != 0 and _sgn(cs) == _sgn(cp) == _sgn(co))


# ---------------------------------------------------------------------------
# description: joint fit, scalars, rank correlations, contamination
# ---------------------------------------------------------------------------
JOINT_CONT = ("beta", "sigma", "mcap", "dvol", "ret_3m", "ret_6m", "ret_12m", "rs_rank", "pct_below_high")


def joint_design(names_df) -> tuple:
    """Rank-centred continuous traits + unknown dummies, stage2, tt_pass, sectors."""
    n = len(names_df)
    cols, X = [], []
    for c in JOINT_CONT:
        v = R._num(names_df, c)
        ok = np.isfinite(v)
        r = np.zeros(n)
        if ok.sum():
            r[ok] = (pd.Series(v[ok]).rank().to_numpy() / ok.sum()) - 0.5
        cols += [c, f"{c}_unknown"]
        X += [r, (~ok).astype(float)]
    st = R._num(names_df, "stage")
    cols += ["stage2", "stage_unknown"]
    X += [np.where(np.isfinite(st) & (st == 2), 1.0, 0.0), (~np.isfinite(st)).astype(float)]
    tt = [x for x in (names_df["tt_pass_all"] if "tt_pass_all" in names_df.columns else [None] * n)]
    cols += ["tt_pass", "tt_unknown"]
    X += [np.asarray([1.0 if (x is not None and x == x and bool(x)) else 0.0 for x in tt]),
          np.asarray([1.0 if (x is None or x != x) else 0.0 for x in tt])]
    sec = [s if isinstance(s, str) and s else None for s in
           (names_df["sector"] if "sector" in names_df.columns else [None] * n)]
    known = pd.Series([s for s in sec if s]).value_counts()
    ref = known.index[0] if len(known) else None
    for s in sorted(known.index):
        if s == ref:
            continue
        cols.append("sector:" + s)
        X.append(np.asarray([1.0 if x == s else 0.0 for x in sec]))
    cols.append("sector_unknown")
    X.append(np.asarray([1.0 if x is None else 0.0 for x in sec]))
    M = np.column_stack([np.ones(n)] + X) if n else np.zeros((0, len(cols) + 1))
    keep = [0] + [i + 1 for i in range(len(cols)) if M[:, i + 1].std() > 0] if n else [0]
    return M[:, keep], ["const"] + [cols[i - 1] for i in keep[1:]]


def joint(rows, tier, seed=D.SEED) -> dict:
    S, _ = tier_windows(rows, tier)
    Lbar = float(rows["meta"]["typical_sessions"].get(tier) or 1.0)
    coefs, xs, wins = {}, [], []
    total = 0
    for wi, w in enumerate(S):
        pnl = rows["panel"][w["id"]]
        if not len(pnl["syms"]):
            continue
        sub = rows["names"][w["id"]].loc[pnl["syms"]]
        M, names = joint_design(sub)
        Y = np.asarray(pnl["Y_adj"], dtype=float)
        for k in range(Y.shape[1]):
            ok = np.isfinite(Y[:, k])
            if ok.sum() <= M.shape[1]:
                continue
            beta_k, *_ = np.linalg.lstsq(M[ok], Y[ok, k], rcond=None)
            for nm, b in zip(names[1:], beta_k[1:]):
                coefs.setdefault(nm, {})[total] = b
            xs.append(float(pnl["x"][k]))
            wins.append(wi)
            total += 1
    if not total:
        return {}
    x, win = np.asarray(xs), np.asarray(wins)
    idx = mbb_index(win, D.DRAWS, seed + 3)
    out = {}
    for nm, d in coefs.items():
        num = np.asarray([d.get(i, 0.0) for i in range(total)])
        w = np.asarray([1.0 if i in d else 0.0 for i in range(total)])
        pt = slope_fit(num, w, x)
        da, _ = slope_fit(num, w, x, idx)
        mult = Lbar * (2.0 / 3.0 if nm in JOINT_CONT else 1.0)
        out[nm] = {"pp": _r(None if pt is None else pt[0] * mult), "ci": _ci(da * mult)}
    return out


def rank_corr(rows, tier) -> dict:
    S, _ = tier_windows(rows, tier)
    out = {}
    for w in S:
        df = rows["names"][w["id"]]
        cols = [c for c in JOINT_CONT if c in df.columns]
        if len(df) and cols:
            m = df[cols].apply(pd.to_numeric, errors="coerce").corr(method="spearman")
            out[w["start"]] = {a: {b: _r(m.loc[a, b]) for b in cols} for a in cols}
    return out


def scalars(rows, tier, keys, seed=D.SEED) -> dict:
    """Per leg and bucket: plain description, names resampled inside one sell-off."""
    S, _ = tier_windows(rows, tier)
    rng = np.random.default_rng(seed + 2)
    out = {}
    for w in S:
        df = rows["names"][w["id"]]
        if not len(df):
            continue
        pn = df[df["in_panel"].astype(bool)]
        for key in keys:
            a = R.labels(pn, key)
            blk = {}
            for nm, sel in (("a", a == 1), ("b", a == 0)):
                g = pn[sel]
                blk[nm] = {c: {"mean": _r(R._num(g, c)[np.isfinite(R._num(g, c))].mean())
                               if np.isfinite(R._num(g, c)).any() else None,
                               "median": _r(np.nanmedian(R._num(g, c))) if np.isfinite(R._num(g, c)).any() else None}
                           for c in ("held_pct", "maxdd_pct", "held_adj_pp", "maxdd_adj_pp", "held_pct_last")}
                for c in ("within_2x", "within_2_5x", "within_3x"):
                    v = R._num(g, c)
                    blk[nm][c + "_share_pct"] = _r(np.nanmean(v) * 100) if np.isfinite(v).any() else None
                blk[nm]["n"] = int(len(g))
                blk[nm]["n_ended"] = int(g["ended_in_window"].astype(bool).sum()) if len(g) else 0
            va, vb = R._num(pn[a == 1], "held_pct"), R._num(pn[a == 0], "held_pct")
            va, vb = va[np.isfinite(va)], vb[np.isfinite(vb)]
            if va.size and vb.size:
                da = rng.choice(va, (D.DRAWS, va.size)).mean(1) - rng.choice(vb, (D.DRAWS, vb.size)).mean(1)
                blk["a_minus_b_held_pp"] = _r(va.mean() - vb.mean())
                blk["a_minus_b_held_ci"] = _ci(da)
                blk["note"] = "names resampled inside one sell-off; it does not cover the market path"
            out.setdefault(w["start"], {})[key] = blk
    return out


FLAG_COLS = ("jump_made_it", "crash_made_it", "pinned_at_start", "pinned_in_window", "pre_window_crash",
             "reversal_of_precrash")
OWNER_PINS = ("BMBL", "ADT", "BRZE", "SGRY")
OWNER_JUMPS = ("TLS", "GDYN", "SLS", "CRCT", "GTN", "GKOS", "BGS")


def contamination(rows, tier) -> tuple:
    S, _ = tier_windows(rows, tier)
    summary, names = {}, {}
    for w in S:
        df = rows["names"][w["id"]]
        if not len(df):
            continue
        pn = df[df["in_panel"].astype(bool)]
        b = {c: int(sum(1 for x in pn[c] if x is not None and x == x and bool(x))) for c in FLAG_COLS}
        top = pn[pn["held_tercile"] == D.TERCILES - 1]
        any_flag = np.zeros(len(top), bool)
        for c in FLAG_COLS[:5]:
            any_flag |= np.asarray([bool(x) if x is not None and x == x else False for x in top[c]])
        b["top_tercile_flagged_pct"] = _r(any_flag.mean() * 100) if len(top) else None
        b["n"] = int(len(pn))
        b["n_clean_ex_ante"] = int(pn["clean_ex_ante"].astype(bool).sum())
        b["n_clean_ex_post"] = int(pn["clean_ex_post"].astype(bool).sum())
        b["jump_sensitivity"] = {k: int((R._num(pn, "best_day_pct") >= v).sum()) for k, v in D.JUMP_SENS.items()}
        own = {}
        for s in OWNER_PINS + OWNER_JUMPS + ("LQDA",):
            hit = [i for i in pn.index if str(pn.loc[i, "latest_ticker"] if "latest_ticker" in pn.columns else i) == s
                   or str(i) == s]
            if not hit:
                own[s] = "not in the panel"
                continue
            r = pn.loc[hit[0]]
            own[s] = [c for c in FLAG_COLS if r[c] is not None and r[c] == r[c] and bool(r[c])] or ["missed"]
        b["owner_list"] = own
        summary[w["start"]] = b
        names[w["start"]] = {c: sorted(str(i) for i, x in zip(pn.index, pn[c])
                                       if x is not None and x == x and bool(x)) for c in FLAG_COLS}
    return summary, names


# ---------------------------------------------------------------------------
# 3.6b the empty worlds
# ---------------------------------------------------------------------------
def zero_alpha_world(seed) -> dict:
    """The critic's generator (critic_sim.py:72-81) with SIM_WORLD's numbers."""
    W = SIM_WORLD
    T, N = W["days"], W["names"]
    rng = np.random.default_rng(seed)
    z = rng.standard_normal(T)
    m = np.empty(T)
    st = 0
    u = rng.random(T)
    for t in range(T):
        if st == 0 and u[t] > W["enter"]:
            st = 1
        elif st == 1 and u[t] > W["leave"]:
            st = 0
        mu, sd = W["calm"] if st == 0 else W["stress"]
        m[t] = mu + sd * z[t]
    spy = 100 * np.exp(np.cumsum(m))
    bm, bs, blo, bhi = W["beta"]
    beta = np.clip(rng.normal(bm, bs, N), blo, bhi)
    s0, s1, s2, smin = W["sigma"]
    sig = np.clip(s0 + s1 * beta + rng.normal(0, s2, N), smin, None)
    lr = beta[:, None] * m[None, :] + sig[:, None] * rng.standard_normal((N, T))
    px = 50 * np.exp(np.cumsum(lr, axis=1))
    days = [d.date().isoformat() for d in pd.bdate_range(D.FETCH_FROM, periods=T)]
    return {"seed": seed, "days": days, "spy": spy, "m": m, "px": px, "lr": lr, "beta": beta}


def sim_rows(world) -> Optional[dict]:
    """The `rows` shape (3.13) for three traits + the forward panels, read
    with estimated beta / sigma only (never the world's true beta)."""
    days, spy, px = world["days"], world["spy"], world["px"]
    m = np.log(spy[1:] / spy[:-1])
    n_days, N = len(days), px.shape[0]
    legs = {t: D.selloff_legs(days, spy, x, t) for t, x in D.TIERS.items()}
    prim = D.usable(legs[D.PRIMARY_TIER])
    low = legs[min(D.TIERS, key=D.TIERS.get)]
    if len(prim) < SIM_WORLD["min_legs"]:
        return None
    Lmed = int(round(float(np.median([g["sessions"] for g in prim]))))
    tiles, _ = D.placebo_tiles(days, spy, low, Lmed)
    if len(tiles) < SIM_WORLD["min_tiles"]:
        return None
    spy_lr = np.concatenate([[np.nan], m])
    lr = np.concatenate([np.full((N, 1), np.nan), np.log(px[:, 1:] / px[:, :-1])], axis=1)
    rp = np.concatenate([np.full((N, 1), np.nan), (px[:, 1:] / px[:, :-1] - 1) * 100], axis=1)
    rb = np.array([HBS.rolling_beta(lr[i], spy_lr, D.BETA_N) for i in range(N)])
    rs = np.array([HBS.rolling_sigma(rp[i], D.SIGMA_N) for i in range(N)])
    syms = [f"N{i:04d}" for i in range(N)]
    wins = R.window_list(days, spy, {D.PRIMARY_TIER: legs[D.PRIMARY_TIER]}, {D.PRIMARY_TIER: tiles})
    last_leg = max((w for w in wins if w["kind"] == "selloff"), key=lambda w: w["j"])
    in_leg = D.in_leg_mask(n_days, low)
    rows = {"meta": {"as_of": days[-1], "cohort": "point_in_time_listed", "smoke": False, "tiers": D.TIERS,
                     "typical_sessions": {D.PRIMARY_TIER: float(np.mean([g["sessions"] for g in prim]))},
                     "sectors": [], "family_keys": R.family_keys([]), "n_days": n_days},
            "windows": [], "names": {}, "panel": {}, "fwd": {}, "fwd_low": {}}
    for w in wins:
        w = dict(w)
        w["role"] = ("is" if w["id"] == last_leg["id"] else "oos") if w["kind"] == "selloff" else None
        rows["windows"].append(w)
        j, t, e = w["j"], w["t"], w["j"] - D.FEATURE_END_OFFSET
        b, s = rb[:, e], rs[:, e]
        Yr = 100 * lr[:, j + 1:t + 1]
        x = 100 * m[j:t]
        Ya = Yr - b[:, None] * x[None, :]
        held = (px[:, t] / px[:, j] - 1) * 100
        df = pd.DataFrame({"beta": b, "sigma": s, "ret_12m": px[:, e] / px[:, e - D.RET_12M] - 1,
                           "held_pct": held, "held_adj_pp": Ya.sum(1), "in_panel": True,
                           "clean_ex_ante": True, "clean_ex_post": True, "in_screen_universe": True,
                           "within_2x": np.nan, "dd_mult": np.nan}, index=syms)
        rows["names"][w["id"]] = df
        rows["panel"][w["id"]] = {"syms": syms, "x": x, "Y_raw": Yr, "Y_adj": Ya,
                                  "best_k": np.argmax(Yr, 1), "worst_k": np.argmin(Yr, 1)}
        for key, c in (("fwd", w.get("c")), ("fwd_low", t if w["kind"] == "selloff" else None)):
            if c is None or (key == "fwd" and w.get("open")):
                continue
            hmax = min(max(D.H_FWD), n_days - 1 - c)
            if hmax <= 0:
                continue
            bc = rb[:, c]
            Fr = 100 * lr[:, c + 1:c + hmax + 1]
            fx = 100 * m[c:c + hmax]
            sy = np.asarray(syms)
            rows[key][w["id"]] = {
                "c": c, "syms": syms, "beta_c": bc, "sigma_c": rs[:, c],
                "held_tercile": R.bins_known(held, D.TERCILES, sy),
                "held_adj_tercile": R.bins_known(df["held_adj_pp"].to_numpy(), D.TERCILES, sy),
                "pct_below_high_c": np.full(N, np.nan), "start_beta_tercile": R.bins_known(b, D.TERCILES, sy),
                "within_2x": np.full(N, np.nan), "dd_mult": np.full(N, np.nan),
                "pinned_at_last_print": np.zeros(N, bool), "n_fwd": hmax, "x": fx,
                "in_later_leg": in_leg[c + 1:c + hmax + 1], "Y_raw": Fr, "Y_adj": Fr - bc[:, None] * fx[None, :]}
    return rows


SIM_TRAITS = ("beta_low", "sigma_low", "ret12m_high")


def sim_null(seeds=None, family_size=None) -> dict:
    seeds = list(seeds if seeds is not None else range(1, SIM_SEEDS + 1))
    fam = family_size or (len(D.PRICE_TRAITS) + len(D.FUND_TRAITS))
    out = {"worlds": 0, "seeds": [seeds[0], seeds[-1]] if seeds else [], "skipped": 0,
           "in_window_fired": {k: 0 for k in SIM_TRAITS}, "in_window_specific_excl0": {k: 0 for k in SIM_TRAITS},
           "in_window_rev1_excl0": {k: 0 for k in SIM_TRAITS},
           "after_low_fired": 0, "after_low_raw_rule_fired": 0, "after_low_spread_ratio": None,
           "beta_abs_gap": None}
    pts, sds, gaps = [], [], []
    for sd in seeds:
        world = zero_alpha_world(sd)
        rows = sim_rows(world)
        if rows is None:
            out["skipped"] += 1
            continue
        out["worlds"] += 1
        w0 = rows["windows"][0]
        gaps.append(float(np.nanmean(np.abs(rows["names"][w0["id"]]["beta"].to_numpy() - world["beta"]))))
        res = analyse_tier(rows, D.PRIMARY_TIER, SIM_TRAITS, fam, seed=D.SEED + 2 * sd)
        for k, t in res.items():
            out["in_window_fired"][k] += int(t["verdict"] in ("selloff_specific", "general_trait"))
            out["in_window_specific_excl0"][k] += int(_excl(t["specific_ci"]))
            out["in_window_rev1_excl0"][k] += int(_excl(t.get("rev1_specific_ci")))
        al = after_low(rows, seed=D.SEED + 2 * sd)
        out["after_low_fired"] += int(al["verdict"] in ("held_best_lead", "hardest_hit_lead"))
        out["after_low_raw_rule_fired"] += int(rev1_after_low(rows, seed=D.SEED + 2 * sd))
        fc = al[f"h{D.H_PRIMARY}"]["from_confirmed"]
        if fc["slope_pp"] is not None and fc["_draws_sd"]:
            pts.append(fc["slope_pp"])
            sds.append(fc["_draws_sd"])
    if len(pts) >= 2 and sds:
        out["after_low_spread_ratio"] = _r(float(np.std(pts, ddof=1)) / float(np.mean(sds)), 3)
    out["beta_abs_gap"] = _r(float(np.mean(gaps)), 4) if gaps else None
    return out


# ---------------------------------------------------------------------------
# 3.9 names today: the selection rule + the file head
# ---------------------------------------------------------------------------
def today_lists(traits: dict) -> dict:
    l1 = {k: t["direction"] for k, t in traits.items() if t.get("verdict") == "selloff_specific"}
    l2 = {k: t["direction"] for k, t in traits.items() if t.get("verdict") == "general_trait"}
    return {"selloff_specific": l1, "general_trait": l2}


def on_side(names_df, key, direction) -> np.ndarray:
    a = R.labels(names_df, key)
    return (a == 1) if direction == "a" else (a == 0)


def select_names(names_df, trait_dirs: dict) -> list:
    if not trait_dirs or not len(names_df):
        return []
    ok = np.ones(len(names_df), bool)
    for k, d in trait_dirs.items():
        ok &= on_side(names_df, k, d)
    return [s for s, f in zip(names_df.index, ok) if f]


def today_head(as_of, legs_primary, spy_closes_by_day) -> dict:
    open_leg = next((g for g in legs_primary if g.get("open")), None)
    pct = D.TIERS[D.PRIMARY_TIER]
    if open_leg:
        ol = {"peak": open_leg["peak"], "low_so_far": open_leg["trough"], "spy_dd_pct": open_leg["spy_dd_pct"],
              "confirmed": False}
        sent = (f"Read at the close of {as_of}. That day is not the start of a sell-off: the {pct:g}% leg "
                f"that began {open_leg['peak']} is still open (low so far {open_leg['trough']}, not "
                f"confirmed). The study measured traits read the session before a sell-off began.")
        return {"read_on": as_of, "open_leg": ol, "sentence": sent}
    closes = [c for d, c in sorted(spy_closes_by_day.items()) if d <= as_of]
    off = _r((closes[-1] / max(closes) - 1) * 100) if closes else None
    sent = (f"Read at the close of {as_of}. No {pct:g}% leg is open; SPY is {off}% from its high. "
            f"The study measured traits read the session before a sell-off began.")
    return {"read_on": as_of, "open_leg": None, "spy_off_peak_pct": off, "sentence": sent}


# ---------------------------------------------------------------------------
# 3.10 the literal + the report
# ---------------------------------------------------------------------------
TRAIT_KEYS = ("verdict", "direction", "cohort", "n_unknown", "raw_separates", "raw_pp", "raw_ci", "adj_pp",
              "adj_ci", "matched_pp", "matched_ci", "matched_placebo_pp", "matched_placebo_ci", "slope_pp",
              "slope_ci", "placebo_pp", "placebo_ci", "specific_pp", "specific_ci", "beta_shift",
              "beta_shift_ci", "family_p", "general_family_p", "is_pp", "is_ci", "oos_pp", "oos_ci", "by_year",
              "placebo_by_year", "years_agree", "lolo_agree", "same_sign", "clean_pp", "clean_ci", "n_a", "n_b",
              "n_sessions")
FC_KEYS = ("slope_pp", "slope_ci", "placebo_pp", "placebo_ci", "specific_pp", "specific_ci", "beta_shift",
           "beta_shift_ci", "same_sign", "lolo_agree", "n_legs", "n_tiles", "n_sessions", "n_cut", "n_in_later_leg")


def _pick(d, keys):
    d = d if isinstance(d, dict) else {}
    return {k: d.get(k) for k in keys}


def _al_literal(al: dict) -> dict:
    if not isinstance(al, dict):
        return {}
    out = {"verdict": al.get("verdict"), "verdict_line": al.get("verdict_line"), "stop_out_rate": None}
    for H in D.H_FWD:
        b = al.get(f"h{H}") or {}
        out[f"h{H}"] = {"from_confirmed": _pick(b.get("from_confirmed"), FC_KEYS),
                        "outside_later_legs": _pick(b.get("outside_later_legs"),
                                                    ("slope_pp", "slope_ci", "specific_pp", "specific_ci",
                                                     "n_sessions")),
                        "from_low": _pick(b.get("from_low"), ("raw_pp", "raw_ci", "adj_pp", "adj_ci", "slope_pp",
                                                              "slope_ci", "n_legs", "description_only")),
                        "groups": b.get("groups"), "ended": b.get("ended")}
    return out


def measured_literal(art: dict) -> dict:
    prim = (art.get("tiers") or {}).get(D.PRIMARY_TIER) or {}
    traits = prim.get("traits") or {}
    return {"status": "measured", "study": D.STUDY, "script": D.SCRIPT, "artifact": D.ARTIFACT,
            "prereg": D.PREREG, "prereg_commit": art.get("prereg_commit"), "run_date": art.get("run_date"),
            "as_of": art.get("as_of"), "cohort": art.get("cohort"), "tier": D.PRIMARY_TIER,
            "tier_pct": D.TIERS[D.PRIMARY_TIER],
            "legs": [_pick(g, ("peak", "trough", "sessions", "spy_dd_pct", "open", "confirmed_on", "role", "year",
                               "n_names")) for g in prim.get("legs") or []],
            "windows_by_year": prim.get("windows_by_year"),
            **_pick(prim, ("n_legs", "n_oos_legs", "n_oos_years", "n_tiles", "n_selloff_sessions",
                           "n_placebo_sessions", "typical_sessions")),
            "family": art.get("family"),
            "traits": {k: _pick(t, TRAIT_KEYS) for k, t in traits.items()},
            "ranking": prim.get("ranking"),
            "after_low": _al_literal(art.get("after_low")),
            "after_low_hard_hit_high_beta": _al_literal(art.get("after_low_hard_hit_high_beta")),
            "after_low_book_p185": _al_literal(art.get("after_low_book_p185")),
            "after_low_book_mult": _al_literal(art.get("after_low_book_mult")),
            "contamination": art.get("contamination"), "survivorship": art.get("survivorship"),
            "sim_null": _pick(art.get("sim_null"), ("worlds", "seeds", "skipped", "in_window_fired",
                                                    "in_window_specific_excl0", "after_low_fired",
                                                    "after_low_raw_rule_fired", "after_low_spread_ratio")),
            "today": _pick(art.get("today"), ("read_on", "open_leg", "sentence")),
            "fund": art.get("fund") or {"status": "not_run"}, "requests": art.get("requests"),
            "limits": list(art.get("limits") or LIMITS), "attempted_writes": art.get("attempted_writes") or []}


def _fmt(v, ci=None):
    if v is None:
        return "n/a"
    return f"{v:+.2f}" + (f" [{ci[0]:+.2f}, {ci[1]:+.2f}]" if ci else "")


def report_tables(art: dict) -> str:
    """The owner-facing tables (words: 'reversal' / 'after the low'; no advice word)."""
    prim = (art.get("tiers") or {}).get(D.PRIMARY_TIER) or {}
    traits = prim.get("traits") or {}
    L = [f"# Resilience traits - {art.get('as_of')} (study {D.STUDY})", "",
         f"Cohort: {art.get('cohort')}. Tier: {D.TIERS[D.PRIMARY_TIER]:g}% legs. Not advice.", "",
         STANDING.format(k=prim.get("n_legs"),
                         y=sum(1 for b in (prim.get("windows_by_year") or {}).values() if b.get("legs"))), ""]
    L.append("| year | legs | leg sessions | tiles | tile sessions |")
    L.append("|---|---|---|---|---|")
    for y, b in (prim.get("windows_by_year") or {}).items():
        L.append(f"| {y} | {b['legs']} | {b['leg_sessions']} | {b['tiles']} | {b['tile_sessions']} |")
    L += ["", "Where a year has no tile, `specific` also compares that year with the others.", ""]
    L.append("| trait | cohort | raw | adj | matched | slope (in sell-offs) | placebo | specific | beta shift | "
             "same sign | by year | n A / B | unknown | verdict |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for k in prim.get("ranking") or []:
        t = traits[k]
        L.append(f"| {k} | {t['cohort']} | {_fmt(t['raw_pp'], t['raw_ci'])} | {_fmt(t['adj_pp'], t['adj_ci'])} | "
                 f"{_fmt(t['matched_pp'], t['matched_ci'])} | {_fmt(t['slope_pp'], t['slope_ci'])} | "
                 f"{_fmt(t['placebo_pp'], t['placebo_ci'])} | {_fmt(t['specific_pp'], t['specific_ci'])} | "
                 f"{t['beta_shift']} | {t['same_sign']} | {t['by_year']} | {t['n_a']} / {t['n_b']} | "
                 f"{t['n_unknown']} | {t['verdict']} |")
    al = art.get("after_low") or {}
    sn = art.get("sim_null") or {}
    L += ["", f"After the low (21 sessions from the confirmation day): **{al.get('verdict')}** - in "
          f"{sn.get('worlds')} worlds with nothing in them this word appeared {sn.get('after_low_fired')} times.",
          "", NO_STOP, ""]
    return "\n".join(L) + "\n"


BANNED = ("bounce", "rebound", "buy", "should")


def banned_words(text: str) -> list:
    import re
    low = text.lower()
    hits = [w for w in BANNED if re.search(rf"\b{w}\b", low)]
    if re.search(r"\bsell\b(?!-off)", low):
        hits.append("sell")
    return hits


def clean_json(obj):
    """Strip private draw arrays and make the tree JSON-safe."""
    if isinstance(obj, dict):
        return {str(k): clean_json(v) for k, v in obj.items() if not str(k).startswith("_")}
    if isinstance(obj, (list, tuple)):
        return [clean_json(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        return None if not np.isfinite(obj) else float(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.ndarray):
        return clean_json(obj.tolist())
    return obj


def dumps(obj) -> str:
    return json.dumps(clean_json(obj), indent=1, allow_nan=False, default=str)
