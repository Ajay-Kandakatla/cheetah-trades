"""🅿️ tag study — the seal, the matched contrast, bootstraps over whole DATES and whole NAMES, the size-matched
date-block placebo, the name placebo, the control model, halves, words, described tables and the artefact (design
§3.6, §3.8; WP-S, 2026-12-13). numpy only; every statistic is the house's (`RS.cell_contrast`, `RS.pooled`,
`RS.boot_draws`, `RS.ci_of`, `RS.verdict`, `RS.shuffle_lifts`). The count placebo lives in ptag_repeat (WP-B, GATED).

The seal: `frame` is the ONLY join of a word-cell label to an outcome and raises `Sealed` for a cell that floors.json
did not leave alive; `describe` cuts only by a K.DESCRIBE_BY key. A null is a valid result; a win rate is never ranked
on alone. Research only.
"""
from __future__ import annotations

import json
import math
import os
import re
from typing import Callable, Optional

import numpy as np

from scripts import pm_rotation_quick_2026_12_10 as PQ
from scripts import resiliency_study as RS

if __package__:
    from . import ptag_cohort as CO
    from . import ptag_const as K
else:                                                       # pragma: no cover — run from /tmp/ptag in the container
    import ptag_cohort as CO
    import ptag_const as K

_UID = re.compile(r'^\{"uid": "((?:[^"\\]|\\.)*)", "date": "([^"]*)"')
TIE = float(np.sqrt(np.finfo(float).eps))


class Sealed(Exception):
    """A label-to-outcome join asked for a cell floors.json sealed (→ K.EXIT_SEALED)."""


class InputsMissing(Exception):
    """A live count cell without ptag_repeat (WP-B) — never a silent skip (→ K.EXIT_INPUTS)."""


# ── numbers ──────────────────────────────────────────────────────────────────────────────────────────────────────
def rnd(x) -> Optional[float]:
    return RS._r(x, K.DP) if x is not None else None


def codes(vals) -> tuple:
    return RS._codes([str(v) for v in vals])


def rank01(x) -> np.ndarray:
    a = np.asarray(x, dtype=float)
    if len(a) < 2:
        return np.zeros(len(a))
    r = np.argsort(np.argsort(a, kind="stable"), kind="stable").astype(float)
    return r / (len(a) - 1)


def _wider(a, b):
    if a is None:
        return b
    if b is None:
        return a
    return a if (a[1] - a[0]) >= (b[1] - b[0]) else b


def _clear(ci, side) -> bool:
    if not ci or ci[0] is None or ci[1] is None:
        return False
    if side is None:
        return ci[0] > 0 or ci[1] < 0
    return ci[0] > 0 if side > 0 else ci[1] < 0


def _p(draws: np.ndarray, e: float, side=None) -> Optional[float]:
    d = np.asarray(draws, dtype=float)
    d = d[np.isfinite(d)]
    if e is None or not len(d):
        return None
    if side is None:
        k = int(np.sum(np.abs(d) >= abs(e) - TIE))
    elif side > 0:
        k = int(np.sum(d >= e - TIE))
    else:
        k = int(np.sum(d <= e + TIE))
    return (k + 1) / (len(d) + 1)


# ── the matched contrast ─────────────────────────────────────────────────────────────────────────────────────────
def unit_contrib(date_code, cell_code, label, y) -> np.ndarray:
    """Per-unit [contribution, weight]: summed by date they equal RS.cell_contrast's (num, w). A label-1 unit adds y
    (weight 1); a label-0 unit adds −y · n1 / n0 of its date × cell; a cell holding one arm adds nothing."""
    dc = np.asarray(date_code, dtype=np.int64)
    ce = np.asarray(cell_code, dtype=np.int64)
    lab = np.asarray(label, dtype=float)
    yy = np.asarray(y, dtype=float)
    out = np.zeros((2, len(dc)))
    if not len(dc):
        return out
    g_codes, g = np.unique(dc * (int(ce.max()) + 1) + ce, return_inverse=True)
    n1 = np.bincount(g, weights=lab, minlength=len(g_codes))
    n0 = np.bincount(g, minlength=len(g_codes)) - n1
    ok = (n1 > 0) & (n0 > 0)
    okg = ok[g]
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.where(n0 > 0, n1 / np.where(n0 > 0, n0, 1), 0.0)[g]
    out[0] = np.where(okg, np.where(lab > 0, yy, -yy * ratio), 0.0)
    out[1] = np.where(okg & (lab > 0), 1.0, 0.0)
    return out


def name_boot(sym_code, contrib: np.ndarray, draws: int, seed: int) -> np.ndarray:
    """The pooled contrast bootstrapped over whole NAMES (per-name sums of unit contributions)."""
    sc = np.asarray(sym_code, dtype=np.int64)
    n = int(sc.max()) + 1 if len(sc) else 0
    num = np.bincount(sc, weights=contrib[0], minlength=n)
    w = np.bincount(sc, weights=contrib[1], minlength=n)
    return RS.boot_draws([(num, w)], draws, seed)[0]


def name_placebo(sym_code, date_code, cell_code, label, y, n_dates, draws, seed) -> tuple:
    """PER-DAY label (q1.trade): PQ._placebo_p's rule on this statistic — each draw hands every name the label vector
    of another name with the SAME number of rows (names permuted inside equal-row-count strata, sorted codes), then
    recomputes the pooled matched contrast. (p two-sided, moved_share, draws array)."""
    sc = np.asarray(sym_code, dtype=np.int64)
    lab = np.asarray(label, dtype=float)
    num, w = RS.cell_contrast(date_code, cell_code, lab, y, n_dates)
    e = RS.pooled(num, w)
    rows_of: dict = {}
    for i, s in enumerate(sc.tolist()):
        rows_of.setdefault(s, []).append(i)
    strata: dict = {}
    for s in sorted(rows_of):
        strata.setdefault(len(rows_of[s]), []).append(s)
    rng = np.random.default_rng(seed)
    out = np.full(draws, np.nan)
    moved = []
    for k in range(draws):
        h = np.empty_like(lab)
        for size in sorted(strata):
            names = strata[size]
            donors = rng.permutation(len(names))
            for s, d in zip(names, donors):
                h[rows_of[s]] = lab[rows_of[names[d]]]
        moved.append(float(np.mean(h != lab)) if len(lab) else 0.0)
        if h.all() or not h.any():
            continue
        pn, pw = RS.cell_contrast(date_code, cell_code, h, y, n_dates)
        p = RS.pooled(pn, pw)
        out[k] = np.nan if p is None else p
    if e is None:
        return None, (float(np.mean(moved)) if moved else None), out
    k_ext = int(np.sum(np.abs(out[np.isfinite(out)]) >= abs(e) - TIE))
    return (k_ext + 1) / (draws + 1), (float(np.mean(moved)) if moved else None), out


def _arm(units: list, y_key: str, draws: int, seed: int) -> dict:
    ys = [u[y_key] for u in units if u.get(y_key) is not None]
    out = {"n": len(units), "names": len({u["symbol"] for u in units}), "dates": len({u["date"] for u in units}),
           "mean": None, "median": None, "mean_gross": None, "ci_used": None, "red_pct": None, "stop_out_pct": None,
           "fill_pct": None, "median_risk_pct": None, "median_room_over_risk": None, "win15_pct": None,
           "sat_through": None}
    if not ys:
        return out
    out["mean"], out["median"] = rnd(np.mean(ys)), rnd(np.median(ys))
    out["red_pct"] = rnd(100 * np.mean([y < 0 for y in ys]))
    us = [u for u in units if u.get(y_key) is not None]
    sc, _ = codes([u["symbol"] for u in us])
    dc, _ = codes([u["date"] for u in us])
    yy = np.asarray([u[y_key] for u in us], dtype=float)
    one = np.ones(len(us))
    by_name = RS.boot_draws([(np.bincount(sc, weights=yy), np.bincount(sc, weights=one))], draws, seed)[0]
    by_date = RS.boot_draws([(np.bincount(dc, weights=yy), np.bincount(dc, weights=one))], draws, seed)[0]
    out["ci_used"] = _wider(RS.ci_of(by_name, dp=K.DP), RS.ci_of(by_date, dp=K.DP))
    for key, f in (("mean_gross", "r_gross"),):
        v = [u[f] for u in us if u.get(f) is not None]
        out[key] = rnd(np.mean(v)) if v else None
    so = [u["stop_out"] for u in units if u.get("stop_out") is not None]
    out["stop_out_pct"] = rnd(100 * np.mean(so)) if so else None
    fl = [u["filled"] for u in units if u.get("filled") is not None]
    out["fill_pct"] = rnd(100 * np.mean(fl)) if fl else None
    rp = [u["risk_pct"] for u in units if u.get("risk_pct") is not None]
    out["median_risk_pct"] = rnd(np.median(rp)) if rp else None
    rr = [u["room_over_risk"] for u in units if u.get("room_over_risk") is not None]
    out["median_room_over_risk"] = rnd(np.median(rr)) if rr else None
    wv = [u["win15"] for u in units if u.get("win15") is not None]
    out["win15_pct"] = rnd(100 * np.mean(wv)) if wv else None
    st = [u["sat_through"] for u in units if u.get("sat_through") is not None]
    if st:
        out["sat_through"] = {"p50": rnd(np.median(st)), "p90": rnd(np.quantile(st, 1 - K.Q90)), "worst": rnd(min(st))}
    return out


def cell(units: list, label_key: str, y_key: str, cell_key: str, *, placebo: Optional[Callable] = None,
         draws: int, seed: int, side=None, with_p: bool = True) -> dict:
    """The matched contrast of one cell on one scope: effect (label 1 − label 0 inside the same date × cell), the
    date and name bootstraps (ci_used = the WIDER; a half under K.MIN_CLUSTERS dates → the name CI decides), the
    date-block placebo, the name placebo (`placebo` callable), p_used = the LARGER, mde, per-arm stats."""
    us = [u for u in units if u.get(y_key) is not None and u.get(label_key) is not None]
    out = {"n1": 0, "n0": 0, "names1": 0, "names0": 0, "dates_contrib": 0, "contrib_share": None, "mean1": None,
           "mean0": None, "effect": None, "ci_date": None, "ci_name": None, "ci_used": None, "below_house_floor": None,
           "p_block": None, "p_name": None, "p_used": None, "placebo": None, "moved_share": None, "placebo_n1": None,
           "fixed_names": None, "mde": None, "arms": {}}
    out["arms"] = {"1": _arm([u for u in us if u[label_key]], y_key, draws, seed),
                   "0": _arm([u for u in us if not u[label_key]], y_key, draws, seed)}
    if not us:
        return out
    dc, dcat = codes([u["date"] for u in us])
    sc, _ = codes([u["symbol"] for u in us])
    cc, _ = codes([u[cell_key] for u in us])
    lab = np.asarray([bool(u[label_key]) for u in us], dtype=float)
    y = np.asarray([u[y_key] for u in us], dtype=float)
    num, w = RS.cell_contrast(dc, cc, lab, y, len(dcat))
    con = unit_contrib(dc, cc, lab, y)
    grp_ok = _both_arms(dc, cc, lab)
    c1, c0 = grp_ok & (lab > 0), grp_ok & (lab == 0)
    out.update(n1=int(c1.sum()), n0=int(c0.sum()), names1=len(set(sc[c1].tolist())), names0=len(set(sc[c0].tolist())),
               dates_contrib=int(np.sum(w > 0)), contrib_share=rnd(float(np.mean(grp_ok))),
               mean1=rnd(y[c1].mean()) if c1.any() else None, mean0=rnd(y[c0].mean()) if c0.any() else None)
    e = RS.pooled(num, w)
    out["effect"] = rnd(e)
    if e is None:
        return out
    bd = RS.boot_draws([(num, w)], draws, seed)[0]
    bn = name_boot(sc, con, draws, seed)
    out["ci_date"], out["ci_name"] = RS.ci_of(bd, dp=K.DP), RS.ci_of(bn, dp=K.DP)
    if out["dates_contrib"] < K.MIN_CLUSTERS:
        out["below_house_floor"] = True
        out["ci_used"] = out["ci_name"]
    else:
        out["below_house_floor"] = False
        out["ci_used"] = _wider(out["ci_date"], out["ci_name"])
    fin = bn[np.isfinite(bn)]
    out["mde"] = rnd(K.MDE_Z * float(np.std(fin))) if len(fin) else None
    if not with_p:
        return out
    sh = RS.shuffle_lifts(dc, cc, lab, y, len(dcat), draws, seed)
    out["p_block"] = rnd(_p(sh, e, side))
    if placebo is not None:
        p2, moved, pdraws, extra = placebo(sc, dc, cc, lab, y, len(dcat), draws, seed)
        out["p_name"] = rnd(_p(pdraws, e, side) if side is not None else p2)
        out["moved_share"] = rnd(moved)
        out.update(extra or {})
    ps = [p for p in (out["p_block"], out["p_name"]) if p is not None]
    out["p_used"] = max(ps) if ps else None
    return out


def _both_arms(dc, cc, lab) -> np.ndarray:
    g_codes, g = np.unique(np.asarray(dc) * (int(np.max(cc)) + 1) + np.asarray(cc), return_inverse=True)
    n1 = np.bincount(g, weights=lab, minlength=len(g_codes))
    n0 = np.bincount(g, minlength=len(g_codes)) - n1
    return ((n1 > 0) & (n0 > 0))[g]


def label_swap(sc, dc, cc, lab, y, n_dates, draws, seed):
    """The per-day name placebo (q1.trade) in cell()'s callable shape."""
    p, moved, d = name_placebo(sc, dc, cc, lab, y, n_dates, draws, seed)
    return p, moved, d, {"placebo": "label_swap"}


# ── the control model ────────────────────────────────────────────────────────────────────────────────────────────
def _ols_a(X: np.ndarray, y: np.ndarray, dc: np.ndarray) -> Optional[float]:
    if len(y) <= X.shape[1]:
        return None
    Xd, yd = X.copy(), y.copy()
    for d in np.unique(dc):
        m = dc == d
        Xd[m] -= Xd[m].mean(axis=0)
        yd[m] -= yd[m].mean()
    keep = np.any(Xd != 0, axis=0)
    if not keep[0]:
        return None
    coef, *_ = np.linalg.lstsq(Xd[:, keep], yd, rcond=None)
    return float(coef[0])


def beyond(units: list, label_key: str, y_key: str, extras: list, *, draws: int, seed: int, side=None) -> dict:
    """y ~ a·label + ln_float + ln(px) + gain + price_side + extras, date fixed effects by demeaning inside the date;
    CI of `a` by name bootstrap and by date bootstrap, the wider used. answer: too_small / yes / no."""
    base = ["ln_float", "ln_px", "gain", "price_side"]
    us = []
    for u in units:
        if u.get(y_key) is None or u.get(label_key) is None:
            continue
        v = dict(u)
        v["ln_px"] = math.log(u["px"]) if u.get("px") else None
        if any(v.get(c) is None for c in base) or any(v.get(c) is None for c in extras if not c.startswith("rank01:")
                                                      and not c.startswith("dummy:")):
            continue
        us.append(v)
    out = {"a": None, "ci": None, "answer": "too_small", "n": len(us), "names": len({u["symbol"] for u in us})}
    if len(us) < 2 * K.MIN_N or out["names"] < K.MIN_N:
        return out
    cols = [np.asarray([float(bool(u[label_key])) for u in us])]
    cols += [np.asarray([float(u[c]) for u in us]) for c in base]
    for c in extras:
        if c.startswith("rank01:"):
            f = c.split(":", 1)[1]
            vals = np.asarray([u.get(f) if u.get(f) is not None else np.nan for u in us], dtype=float)
            fill = np.nanmedian(vals) if np.isfinite(vals).any() else 0.0
            cols.append(rank01(np.where(np.isfinite(vals), vals, fill)))
        elif c.startswith("dummy:"):
            f = c.split(":", 1)[1]
            levels = sorted({str(u.get(f)) for u in us})
            for lv in levels[1:]:
                cols.append(np.asarray([float(str(u.get(f)) == lv) for u in us]))
        else:
            cols.append(np.asarray([float(u[c]) for u in us]))
    X = np.column_stack(cols)
    y = np.asarray([u[y_key] for u in us], dtype=float)
    dc, _ = codes([u["date"] for u in us])
    sc, _ = codes([u["symbol"] for u in us])
    a = _ols_a(X, y, dc)
    out["a"] = rnd(a)
    if a is None:
        return out
    rng = np.random.default_rng(seed)
    cis = []
    for grp in (sc, dc):
        ids = np.unique(grp)
        idx_of = {g: np.where(grp == g)[0] for g in ids}
        bs = []
        for _ in range(draws):
            pick = rng.choice(ids, len(ids))
            rows = np.concatenate([idx_of[g] for g in pick])
            b = _ols_a(X[rows], y[rows], dc[rows])
            if b is not None:
                bs.append(b)
        cis.append(RS.ci_of(bs, dp=K.DP) if bs else None)
    out["ci"] = _wider(cis[0], cis[1])
    out["answer"] = "yes" if _clear(out["ci"], side) else "no"
    return out


# ── halves ───────────────────────────────────────────────────────────────────────────────────────────────────────
def halves(units: list, k: int, cal_idx: Optional[dict] = None) -> dict:
    """{"H1", "H2", "embargoed"} — dates sorted, first len // 2 = H1; an H1 unit whose window reaches H2 is dropped."""
    if cal_idx is None:
        cal_idx = {d: i for i, d in enumerate(sorted({u["anchor"] for u in units} | {u["date"] for u in units}))}
    sc = CO.scopes(units, k, cal_idx)
    return {"H1": sc["H1"], "H2": sc["H2"], "embargoed": sc["embargoed"]}


def sym_halves(units: list, seed: int) -> dict:
    names = sorted({u["symbol"] for u in units})
    perm = np.random.default_rng(seed).permutation(len(names))
    s1 = {names[i] for i in perm[:len(names) // 2]}
    return {"S1": [u for u in units if u["symbol"] in s1], "S2": [u for u in units if u["symbol"] not in s1]}


# ── the seal and the frame ───────────────────────────────────────────────────────────────────────────────────────
SPEC = {
    "q1.trade": {"y": "r_net", "cell": "rang", "placebo": "label_swap",
                 "extras": ["rank01:bar_rng", "rank01:r_pct", "dummy:rang"]},
    "q2.hi.ret": {"y": f"ret_net_{K.PRIMARY_K}", "cell": "cell", "placebo": "prior_history",
                  "extras": ["log1p_pct_today", "n_list"]},
    "q2.hi.trade": {"y": "r_net", "cell": "cell", "placebo": "prior_history",
                    "extras": ["log1p_pct_today", "n_list", "rank01:r_pct"]},
    "q3.hi.did": {"y": f"delta_{K.PRIMARY_K}", "cell": "cell", "placebo": "prior_history",
                  "extras": ["log1p_pct_today", "n_list", "rank01:r_pct"]},
}
RING_KEEP = ("r_gross", "r_net", "stop_out", "filled", "risk_pct", "room_over_risk", "win15", "triggered", "house_net",
             "split_grade", "graded")


def floors_of(out: str) -> dict:
    return CO.jload(CO.path(out, "floors.json"))


def iter_outcomes(out: str, allowed: Optional[set] = None):
    """Yields parsed outcome rows; a row whose uid is outside `allowed` is NEVER parsed (the prefix is read only)."""
    with open(CO.path(out, "outcomes.jsonl"), encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            m = _UID.match(line)
            if m is None:
                raise ValueError("outcomes.jsonl line without the uid/date prefix")
            if allowed is not None and json.loads(f'"{m.group(1)}"') not in allowed:
                continue
            yield json.loads(line)


def _ctx(out: str) -> tuple:
    feats = CO.jsonl_read(CO.path(out, "features.jsonl"))
    lists = CO.jload(CO.path(out, "lists.json"))
    cal = lists["cal"]
    cidx = CO.cal_index(cal)
    win = lists.get("window") or {}
    return feats, cal, cidx, CO.last_daily_of(out) or win.get("last_daily"), win.get("last_graded_same")


def frame(out: str, cell_name: str, halves_: tuple, *, floors: Optional[dict] = None) -> list:
    """THE ONLY join of a word-cell label to an outcome. Raises Sealed for a cell outside floors["live"]; never returns
    (or parses) an outcome outside `halves_` ⊂ {"H1", "H2", "ALL"} (H1 = minus the embargoed units; ALL = every unit)."""
    fl = floors if floors is not None else floors_of(out)
    if cell_name not in (fl.get("live") or []):
        raise Sealed(cell_name)
    feats, cal, cidx, last_daily, last_same = _ctx(out)
    base = CO.cell_units(feats, cell_name, cal, cidx, last_daily, last_same)
    sc = CO.scopes(base, CO.CELL_K[cell_name], cidx)
    h2_dates = {u["date"] for u in sc["H2"]}
    half_of: dict = {}
    for h in halves_:
        for u in sc[h]:
            half_of.setdefault(u["uid"], h if h != "ALL" else ("H2" if u["date"] in h2_dates else "H1"))
    keep = [u for u in base if u["uid"] in half_of]
    by_uid = {u["uid"]: u for u in feats}
    outs = {r["uid"]: r for r in iter_outcomes(out, set(half_of))}
    spec = SPEC[cell_name]
    rows = []
    for u in keep:
        f, o = by_uid[u["uid"]], outs.get(u["uid"])
        if o is None:
            continue
        v = _unit(f, o, spec["y"])
        if v is None:
            continue
        v.update(label=u["label"], anchor=u["anchor"], half=half_of[u["uid"]])
        rows.append(v)
    return rows


def _unit(f: dict, o: dict, y_key: str) -> Optional[dict]:
    """One unit for the statistics: the features the models need + the outcome fields of the arm line."""
    if f["type"] == "ring":
        if not o.get("filled") or o.get("r_net") is None:
            return None
    y = o.get(y_key)
    if y is None:
        return None
    v = {"uid": f["uid"], "date": f["date"], "symbol": f["symbol"], "y": y, y_key: y, "cell": f.get("cell"),
         "rang": f.get("rang"), "ln_float": f.get("ln_float"), "px": f.get("px"), "gain": f.get("gain"),
         "price_side": None if f.get("price_side") is None else float(bool(f["price_side"])),
         "bar_rng": f.get("bar_rng"), "r_pct": f.get("r_pct"), "n_list": f.get("n_list"),
         "pct_today": f.get("pct_today") if f["type"] == "ring" else f.get("pct")}
    v["log1p_pct_today"] = math.log1p(v["pct_today"]) if v.get("pct_today") is not None else None
    for k in RING_KEEP:
        if k in o:
            v[k] = o[k]
    v["sat_through"] = o.get(f"sat_through_{K.PRIMARY_K}")
    return v


# ── described (no word, no p) ────────────────────────────────────────────────────────────────────────────────────
def describe(out: str, by: str, ys: list, *, draws: int, seed: int, units: Optional[list] = None) -> dict:
    """A described table cut by `by` ∈ K.DESCRIBE_BY ONLY (never n_hi / n_hi_asof): {value: {y: ARM}}."""
    if by in K.SEALED_KEYS or by not in K.DESCRIBE_BY:
        raise Sealed(f"describe by {by!r} is refused")
    if units is None:
        units = described_units(out)
    tab: dict = {}
    for u in units:
        if u.get(by) is not None:
            tab.setdefault(u[by], []).append(u)
    return {str(k): {y: _arm(v, y, draws, seed) for y in ys} for k, v in sorted(tab.items(), key=lambda kv: kv[0])}


def described_units(out: str) -> list:
    """Every list-day (not burn-in) joined to its outcome + its first ring's outcome; every ring with its own. The
    count labels (n_hi, n_hi_asof) are DROPPED here — a described table can never be cut by them."""
    feats, cal, cidx, last_daily, last_same = _ctx(out)
    outs = {r["uid"]: r for r in iter_outcomes(out)}
    r1_of = {f["ld_uid"]: f for f in feats if f["type"] == "ring" and f.get("r1") and f.get("ld_uid")}
    rows = []
    for f in feats:
        o = outs.get(f["uid"]) or {}
        v = {k: x for k, x in f.items() if k not in K.SEALED_KEYS and k not in ("p_hi", "known_prior_hi")}
        if f["type"] == "ld":
            v["p_hi_today"] = None
        v.update({k: x for k, x in o.items() if k not in ("uid", "date", "type")})
        if f["type"] == "ld" and f["uid"] in r1_of:
            r = r1_of[f["uid"]]
            ro = outs.get(r["uid"]) or {}
            v["ring"] = {k: ro.get(k) for k in ro if k not in ("uid", "date", "type")}
            v["ring"]["risk_pct"] = r.get("r_pct")
        rows.append(v)
    return rows


def _merge_counts(units: list, key: str) -> dict:
    """{bucket: [units]} by `key` = 1, 2, 3, … — a value under K.MIN_N units is merged upward (into the next value);
    the last bucket takes the rest."""
    vals = sorted({u[key] for u in units if u.get(key) is not None})
    out: dict = {}
    carry: list = []
    for i, v in enumerate(vals):
        bucket = carry + [u for u in units if u.get(key) == v]
        last = i == len(vals) - 1
        if len(bucket) < K.MIN_N and not last:
            carry = bucket
            continue
        lab = f"{carry[0][key]}–{v}" if carry and carry[0][key] != v else str(v)
        out[lab] = bucket
        carry = []
    return out


def dose_table(units: list, *, draws: int, seed: int) -> list:
    lds = [u for u in units if u["type"] == "ld" and not u.get("burn_in")]
    rows = []
    for lab, us in _merge_counts(lds, "n_list").items():
        row = {"n_list": lab, "n": len(us), "names": len({u["symbol"] for u in us}),
               "dates": len({u["date"] for u in us}),
               "chip_share_pct": rnd(100 * np.mean([bool(u.get("p_any")) for u in us])),
               "n_any_mean": rnd(np.mean([u.get("n_any") or 0 for u in us])),
               "ret_net": {}, "runup": {}, "dd": {}}
        for k in K.HORIZONS:
            row["ret_net"][str(k)] = _arm(us, f"ret_net_{k}", draws, seed)
            row["runup"][str(k)] = _arm(us, f"runup_{k}", draws, seed)
            row["dd"][str(k)] = _arm(us, f"dd_{k}", draws, seed)
        rs = [dict(u["ring"], symbol=u["symbol"], date=u["date"]) for u in us if u.get("ring")]
        fills = [r for r in rs if r.get("filled") and r.get("r_net") is not None]
        row["win15"] = _arm([r for r in rs if r.get("triggered")], "win15", draws, seed)
        row["r_gross"] = _arm(fills, "r_gross", draws, seed)
        row["r_net"] = _arm(fills, "r_net", draws, seed)
        row["stop_out"] = rnd(100 * np.mean([bool(r["stop_out"]) for r in fills])) if fills else None
        rp = [r["risk_pct"] for r in fills if r.get("risk_pct") is not None]
        row["median_risk_pct"] = rnd(np.median(rp)) if rp else None
        row["hold"], row["hold_stop"], row["delta"] = {}, {}, {}
        for k in (0,) + tuple(K.HORIZONS):
            for name, f in (("hold", "hold_net"), ("hold_stop", "hold_stop_net"), ("delta", "delta")):
                tmp = [dict(r, sat_through=r.get(f"sat_through_{k}")) for r in fills]
                row[name][str(k)] = _arm(tmp, f"{f}_{k}", draws, seed)
        rows.append(row)
    return rows


def two_plus_vs_one(units: list, *, draws: int, seed: int) -> dict:
    lds = [dict(u, two=bool(u["n_list"] >= K.REPEAT_MIN)) for u in units
           if u["type"] == "ld" and not u.get("burn_in") and u.get("n_list") is not None]
    out = {}
    for k in K.HORIZONS:
        c = cell(lds, "two", f"ret_net_{k}", "cell_all", draws=draws, seed=seed, with_p=False)
        out[f"ret_net_{k}"] = {x: c.get(x) for x in ("n1", "n0", "names1", "names0", "dates_contrib", "mean1", "mean0",
                                                     "effect", "ci_date", "ci_name", "ci_used", "mde", "arms")}
    return out


def q1_reach(units: list, *, draws: int, seed: int, pct_key: str = "pct_asof") -> dict:
    rs = [dict(u, hi=bool(u[pct_key] >= K.CUT_PCT)) for u in units
          if u["type"] == "ring" and u.get("r1") and u.get(pct_key) is not None and u.get("triggered")
          and u.get("win15") is not None]
    for u in rs:
        u["win15f"] = float(u["win15"]) * 100
    c = cell(rs, "hi", "win15f", "rang", draws=draws, seed=seed, with_p=False)
    return {x: c.get(x) for x in ("n1", "n0", "names1", "names0", "dates_contrib", "mean1", "mean0", "effect",
                                  "ci_date", "ci_name", "ci_used", "mde", "arms")}


def hold_all_fills(units: list, *, draws: int, seed: int) -> dict:
    fills = [u for u in units if u["type"] == "ring" and u.get("r1") and u.get("filled") and u.get("r_net") is not None]
    out = {}
    for k in (0,) + tuple(K.HORIZONS):
        tmp = [dict(u, sat_through=u.get(f"sat_through_{k}")) for u in fills]
        out[str(k)] = {"hold": _arm(tmp, f"hold_net_{k}", draws, seed),
                       "hold_stop": _arm(tmp, f"hold_stop_net_{k}", draws, seed),
                       "delta": _arm(tmp, f"delta_{k}", draws, seed)}
    return out


# ── words ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _side(e) -> Optional[int]:
    if e is None or e == 0:
        return None
    return 1 if e > 0 else -1


def word(cell_name: str, floors: dict, h1: Optional[dict], h2: Optional[dict], all_: Optional[dict], *,
         family_k: int, bound=None, smoke: bool = False) -> dict:
    """The word table of §3.6, first match: too_small/floor_at_freeze · too_small/floor_at_open · separates /
    inverted · null/ruled_out (only inside HIS bound) · too_small/could_not_see. Never a word from 'both lose'."""
    rec = (floors.get("cells") or {}).get(cell_name) or {}
    b = bound if bound is not None else K.NULL_BOUND.get(cell_name)

    def done(w, reason, side=None):
        return {"word": (f"SMOKE {w}" if smoke else w), "reason": reason, "side": side, "null_bound": b,
                "family_k": family_k}

    if cell_name not in (floors.get("live") or []) or not rec.get("alive"):
        return done("too_small", "floor_at_freeze")
    if any(c is None or not c.get("floors_ok") for c in (h1, h2, all_)):
        return done("too_small", "floor_at_open")
    side = _side(h1.get("effect"))
    h1_ok = (side is not None and h1.get("p_used_two") is not None and h1["p_used_two"] <= K.ALPHA
             and _clear(h1.get("ci_name"), side))
    level = K.ALPHA / max(family_k, 1)
    h2_ok = (h1_ok and h2.get("p_used") is not None and h2["p_used"] <= level and _clear(h2.get("ci_name"), side)
             and _fresh_ok(h2.get("fresh"), side))
    if h2_ok:
        v = RS.verdict(all_.get("dates_contrib"), all_.get("ci_used"))
        want = "separates" if side > 0 else "inverted"
        sh = all_.get("sym_halves") or {}
        sym_ok = all(_side((sh.get(s) or {}).get("effect")) == side for s in ("S1", "S2"))
        if v == want and sym_ok and (all_.get("beyond") or {}).get("answer") == "yes":
            return done(want, "confirmed", side)
    if b is not None and RS.verdict(all_.get("dates_contrib"), all_.get("ci_used")) == "no_signal":
        ci = all_.get("ci_used")
        if ci and -b < ci[0] and ci[1] < b:
            return done("null", "ruled_out")
    return done("too_small", "could_not_see")


def _fresh_ok(fresh: Optional[dict], side) -> bool:
    if not fresh or not fresh.get("floors_ok"):
        return True
    return _side(fresh.get("effect")) == side


def pays(all_: Optional[dict], side) -> dict:
    """`pays` (beside the word, never a word): the favoured arm's own ALL net mean has ci_used wholly above zero;
    both_lose when both arms' ci_used sit wholly below zero."""
    arms = (all_ or {}).get("arms") or {}
    fav = "1" if (side or 1) > 0 else "0"
    ci_f = (arms.get(fav) or {}).get("ci_used")
    both = all(((arms.get(a) or {}).get("ci_used") or [None, None])[1] is not None
               and arms[a]["ci_used"][1] < 0 for a in ("1", "0"))
    return {"pays": bool(ci_f and ci_f[0] is not None and ci_f[0] > 0), "both_lose": bool(both)}


def floors_ok_on(c: dict, *, with_dates: bool) -> bool:
    ok = all((c.get(k) or 0) >= K.MIN_N for k in ("n1", "n0", "names1", "names0"))
    return ok and (not with_dates or (c.get("dates_contrib") or 0) >= K.MIN_DATES)


# ── discover / confirm ───────────────────────────────────────────────────────────────────────────────────────────
def _placebo_for(cell_name: str):
    if SPEC[cell_name]["placebo"] == "label_swap":
        return label_swap
    raise InputsMissing(cell_name)


def _repeat():
    from importlib import import_module
    try:
        return import_module(f"{__package__}.ptag_repeat") if __package__ else import_module("ptag_repeat")
    except ImportError as exc:
        raise InputsMissing("ptag_repeat (WP-B) is absent for a live count cell") from exc


def _cell_on(units, cell_name, *, draws, seed, side=None, placebo=None):
    spec = SPEC[cell_name]
    c = cell(units, "label", "y", spec["cell"], placebo=placebo, draws=draws, seed=seed, side=side)
    return c


def discover(out: str, *, draws: int, seed: int) -> dict:
    """Opens H1 of the LIVE cells only → discovery.json (effect, side, two-sided p). Sealed cells are never opened."""
    fl = floors_of(out)
    body = {"cells": {}, "draws": draws, "seed": seed}
    for cell_name in fl.get("live") or []:
        if cell_name in K.COUNT_CELLS:
            rep = _repeat()
            h1 = rep.count_cell(out, cell_name, ("H1",), draws=draws, seed=seed, side=None)
        else:
            units = frame(out, cell_name, ("H1",), floors=fl)
            h1 = _cell_on(units, cell_name, draws=draws, seed=seed, placebo=_placebo_for(cell_name))
        h1["p_used_two"] = h1.get("p_used")
        h1["floors_ok"] = floors_ok_on(h1, with_dates=False)
        body["cells"][cell_name] = {"h1": h1, "side": _side(h1.get("effect"))}
    CO.jdump(CO.path(out, "discovery.json"), body)
    return body


def confirm(out: str, *, draws: int, seed: int, write: bool = True) -> dict:
    """Opens H2, then ALL of the live cells on the side frozen in discovery.json, then the described tables."""
    fl = floors_of(out)
    disc = CO.jload(CO.path(out, "discovery.json"))
    family_k = int(fl.get("family_k") or 0)
    smoke = draws < K.DRAWS
    res: dict = {"cells": {}, "words": {}}
    for cell_name in K.CANDIDATE_CELLS:
        if cell_name not in (fl.get("live") or []):
            res["words"][cell_name] = dict(word(cell_name, fl, None, None, None, family_k=family_k, smoke=smoke),
                                           pays=None, both_lose=None, line=sealed_line(fl, cell_name))
            continue
        d = disc["cells"][cell_name]
        side = d["side"]
        h1 = d["h1"]
        if cell_name in K.COUNT_CELLS:
            rep = _repeat()
            h2 = rep.count_cell(out, cell_name, ("H2",), draws=draws, seed=seed, side=side)
            all_ = rep.count_cell(out, cell_name, ("ALL",), draws=draws, seed=seed, side=None)
            u_all = frame(out, cell_name, ("ALL",), floors=fl)
            u_h2 = [u for u in u_all if u["half"] == "H2"]
        else:
            pl = _placebo_for(cell_name)
            u_h2 = frame(out, cell_name, ("H2",), floors=fl)
            u_all = frame(out, cell_name, ("ALL",), floors=fl)
            h2 = _cell_on(u_h2, cell_name, draws=draws, seed=seed, side=side, placebo=pl)
            all_ = _cell_on(u_all, cell_name, draws=draws, seed=seed, placebo=pl)
        h2["floors_ok"] = floors_ok_on(h2, with_dates=False)
        all_["floors_ok"] = floors_ok_on(all_, with_dates=True)
        h1_names = {u["symbol"] for u in u_all if u["half"] == "H1"}
        fresh_units = [u for u in u_h2 if u["symbol"] not in h1_names]
        fr = _cell_on(fresh_units, cell_name, draws=draws, seed=seed, placebo=None)
        fr["floors_ok"] = floors_ok_on(fr, with_dates=False)
        h2["fresh"] = {k: fr.get(k) for k in ("n1", "n0", "names1", "names0", "effect", "ci_used", "floors_ok")}
        sh = sym_halves(u_all, seed)
        all_["sym_halves"] = {s: {k: v for k, v in _cell_on(sh[s], cell_name, draws=draws, seed=seed).items()
                                  if k in ("n1", "n0", "effect", "ci_used")} for s in ("S1", "S2")}
        all_["beyond"] = beyond(u_all, "label", "y", SPEC[cell_name]["extras"], draws=draws, seed=seed, side=side)
        w = word(cell_name, fl, h1, h2, all_, family_k=family_k, smoke=smoke)
        pz = pays(all_, side)
        all_["halves"] = {"H1": _brief(h1), "H2": _brief(h2), "embargoed": (fl["cells"][cell_name] or {}).get("embargoed")}
        res["cells"][cell_name] = all_
        res["words"][cell_name] = dict(w, **pz, arm_seen_before=(cell_name == "q1.trade"),
                                       line=word_line(cell_name, w, all_, pz))
    if write:
        CO.jdump(CO.path(out, "confirm.json"), res)
    return res


def _brief(c: dict) -> dict:
    return {k: c.get(k) for k in ("n1", "n0", "names1", "names0", "dates_contrib", "effect", "ci_name", "ci_used",
                                  "p_block", "p_name", "p_used", "mde", "floors_ok")}


# ── lines (every number .format()-ed from the artefact) ─────────────────────────────────────────────────────────
def sealed_line(floors: dict, cell_name: str) -> str:
    rec = (floors.get("cells") or {}).get(cell_name) or {}
    a = rec.get("ALL") or {}
    names = min(a.get("names1") or 0, a.get("names0") or 0)
    tf = rec.get("testable_from")
    return ("{cell}: too_small (floor_at_freeze) · too few sessions to test — {dates} dates of {md} needed, {names} names of {mn}; "
            "testable from {tf}").format(cell=cell_name, dates=a.get("dates_contrib"), md=floors.get("date_floor"),
                                          names=names, mn=floors.get("name_floor"),
                                          tf=tf if tf else "no date can be promised (a name floor fails)")


def word_line(cell_name: str, w: dict, c: dict, pz: dict) -> str:
    a1, a0 = (c.get("arms") or {}).get("1") or {}, (c.get("arms") or {}).get("0") or {}
    base = ("{cell}: {word} ({reason}) · effect {e} CI {ci} · smallest visible {mde} · arm 1 {m1} gross {g1} risk {r1}% "
            "stopped {s1}% · arm 0 {m0} gross {g0} risk {r0}% stopped {s0}% · pays: {pays}").format(
        cell=cell_name, word=w["word"], reason=w["reason"], e=c.get("effect"), ci=c.get("ci_used"), mde=c.get("mde"),
        m1=a1.get("mean"), g1=a1.get("mean_gross"), r1=a1.get("median_risk_pct"), s1=a1.get("stop_out_pct"),
        m0=a0.get("mean"), g0=a0.get("mean_gross"), r0=a0.get("median_risk_pct"), s0=a0.get("stop_out_pct"),
        pays="yes" if pz.get("pays") else "no")
    if w["word"].endswith("separates") and not pz.get("pays"):
        base += " · lost less, still lost after costs"
    if w["reason"] == "could_not_see":
        base += " · nothing shown; the smallest difference this sample could have shown is {mde}".format(mde=c.get("mde"))
    return base


# ── the artefact ─────────────────────────────────────────────────────────────────────────────────────────────────
ANALYST_CHOICES = [
    "A1 list = 🧠 tracker list-days; a 🅿️ = the chip's own functions on the cached minutes and the card's frozen float",
    "A2 four candidate word cells; the family is what floors leaves alive (family_k frozen at freeze 1); days on our "
    "list described only",
    "A3 more than one = count >= REPEAT_MIN vs exactly one; 1 / 2 / 3 described only",
    "A4 the window counts market sessions, today included; the first LOOKBACK - 1 sessions are burn-in",
    "A5 a list-day with an unknown prior tag is out of the tested population; dropped counts printed",
    "A6 primary horizon PRIMARY_K (MINE)",
    "A7 forward returns from the regular close of the play day of the first sighting; the 09:30-open anchor a twin",
    "A8 matched cell = date x price side x day-gain half (rang for Q1); edges cut before any outcome",
    "A9 the trade = the Track record's stored same-session grade, after house costs; gross R beside net R",
    "A10 hold arms start at the stored fill; hold has no stop; hold_stop keeps the card stop",
    "A11 CI = the wider of date and name bootstraps; p = the larger of the date-block and the name placebo",
    "A12 H1 sets the direction, H2 confirms at ALPHA / family_k, ALL + both symbol halves + the control model agree",
    "A13 null only inside HIS declared bound; both arms losing is pays: no, never a word",
    "A14 gone names: last close carried (0%), -100% as the floor read; never dropped",
    "A15 a split-rescaled minute day is unknown, never repaired",
    "A16 the A+ subset is declared too_small before any outcome",
    "A17 CABO's own numbers are the autopsy's yardstick; no threshold typed",
    "A18 q1.reach described only (seen_before)",
    "A19 Q1's control model holds the 1-minute bar range before the ring and the ring's own risk %",
    "A20 floors: units and names per arm >= MIN_N in each half and on ALL; dates on ALL >= MIN_DATES",
    "A21 a sealed cell is not described either",
    "A22 the smoke reads no outcome",
    "A23 the count machinery (WP-B) is built only for a live count cell",
    "A24 the count placebo holds today's tag and the unit set real",
]
HIS_CALLS = [
    "1 what a 🅿️ day is for the # (any chip = days on our list, or >= 25% of float)",
    "2 the # window (10 sessions used, 5, all-time)", "3 which list counts (🧠 tracker only used, or 👀 / 📅 too)",
    "4 his CABO fills (none on file)", "5 when the Massive stages run", "6 the 🅿️ ⓘ text (keep 12-10 or refresh)",
    "7 winner clock for the headline", "8 float for the headline (card's that day used, or today's)",
    "9 any use of the # beyond a number on the chip", "10 the mis-scaled Track-record rows",
    "11 the primary horizon (5 used, or 10)", "12 a frozen forward test before any separates is believed",
    "13 the null bound (none declared = the word null is OFF)", "14 the date floor (30 used, or 20)",
    "15 the sealed # cells: wait (default) or open as a described table",
]
LIMITS = [
    "the 🅿️ history is a reconstruction on the 🧠 tracker's names with the card's float — what the chip would have "
    "shown, not what he saw (the chip went live 12-11)",
    "cached minutes are adjusted as of their fetch: a split-rescaled day is unknown and listed",
    "a count is partly mechanical (a running name stays on the list); days on our list sits in the control model",
    "survivorship kept: a name with no later bar is 'gone' (0% main, -100% floor)",
    "CABO is one name picked after it worked; its rank is described, never evidence",
    "q1.reach was already read on 12-10 (seen_before); only the trade contrast is new",
]


def _sealed_block(fl: dict, cell_name: str) -> dict:
    rec = (fl.get("cells") or {}).get(cell_name) or {}
    return {"sealed": True, "floors": {k: rec.get(k) for k in ("H1", "H2", "ALL", "failed", "short_by",
                                                               "dropped_unknown_prior", "embargoed")},
            "testable_from": rec.get("testable_from"), "line": sealed_line(fl, cell_name)}


def quick_blocks(out: str, *, draws: int) -> dict:
    """Q1 like for like: the shipped CSVs must reproduce PQ.ACCEPT; then PQ.measure on the rebuilt dump (through the
    last graded session) and the same rows cut at the shipped window's end (today's float alone moved)."""
    m = PQ.measure(*PQ.read_rows())
    bad = PQ.acceptance(m)
    res = {"quick_csv": {"matches_accept": not bad, "mismatches": [list(map(str, b)) for b in bad]}}
    dp, fp = CO.path(out, "quick", "dump.pkl"), CO.path(out, "quick", "floats.pkl")
    if os.path.exists(dp):
        rows = PQ.rows_from_dump(dp, fp)
        try:
            res["quick_refresh"] = PQ.measure(*rows, n_boot=draws, n_perm=draws)
        except Exception as exc:                                # noqa: BLE001
            res["quick_refresh"] = {"error": type(exc).__name__}
        shipped = json.loads(PQ.OUT_JSON.read_text(encoding="utf-8")) if PQ.OUT_JSON.exists() else {}
        to = (shipped.get("window") or {}).get("to")
        if to:
            cut_rows = [[r for r in part if r.get("date") and r["date"] <= to] for part in rows]
            try:
                res["quick_old_window_refloat"] = PQ.measure(*cut_rows, n_boot=draws, n_perm=draws)
            except Exception as exc:                            # noqa: BLE001
                res["quick_old_window_refloat"] = {"error": type(exc).__name__}
        res["new_sessions_after"] = to
    return res


def measured(out: str, *, draws: int, seed: int, meta: dict) -> dict:
    """The artefact (§3.8). Written by the `confirm` stage, re-derived by `verify`; never hand-edited."""
    fl = floors_of(out)
    conf = CO.jload(CO.path(out, "confirm.json"))
    lists = CO.jload(CO.path(out, "lists.json"))
    guards = CO.jload(CO.path(out, "guards.json"))
    cmeta = CO.jload(CO.path(out, "cohort_meta.json"))
    units = described_units(out)
    lds = [u for u in units if u["type"] == "ld"]
    rings = [u for u in units if u["type"] == "ring"]
    smoke = draws < K.DRAWS or bool(cmeta.get("smoke"))
    q1 = quick_blocks(out, draws=draws)
    q1["reach"] = dict(q1_reach(units, draws=draws, seed=seed), seen_before=True)
    to = q1.get("new_sessions_after")
    new = sorted({u["date"] for u in rings if to and u["date"] > to})
    q1["new_sessions"] = {"dates": new, "n": len(new)}
    q1["trade"] = conf["cells"].get("q1.trade") or _sealed_block(fl, "q1.trade")
    q1["line"] = (conf["words"].get("q1.trade") or {}).get("line")
    dose = dose_table(units, draws=draws, seed=seed)
    list_days = {"dose": dose, "two_plus_vs_one": two_plus_vs_one(units, draws=draws, seed=seed),
                 "hold_all_fills": hold_all_fills(units, draws=draws, seed=seed),
                 "aplus": {"n": sum(1 for u in rings if u.get("ra")), "word": "too_small"},
                 "line": "days on our list — described, not tested"}
    repeat_hi = {}
    for c in K.COUNT_CELLS:
        repeat_hi[c] = (_sealed_block(fl, c) if c not in (fl.get("live") or [])
                        else {"sealed": False, "cell": conf["cells"].get(c)})
    case = CO.jload(CO.path(out, "case.json")) if os.path.exists(CO.path(out, "case.json")) else {}
    for sym, rec in case.items():
        rec.update(case_ranks(sym, lds))
    pm = {"any": sum(1 for u in lds if u.get("p_any")), "hi": sum(1 for u in lds if (u.get("pct") or 0) >= K.CUT_PCT),
          "no_volume": sum(1 for u in lds if u.get("reason") == "no_volume"),
          "unknown": sum(1 for u in lds if u.get("unknown"))}
    nl: dict = {}
    for u in lds:
        nl[str(u.get("n_list"))] = nl.get(str(u.get("n_list")), 0) + 1
    fates: dict = {}
    for k in K.HORIZONS:
        fates[str(k)] = {f: sum(1 for u in lds if u.get(f"fate_{k}") == f) for f in ("ok", "stale_mark", "gone")}
    art = {"study": K.STUDY, "revision": K.REVISION, "script": K.SCRIPT, "built_at": meta.get("built_at"),
           "image": cmeta.get("image"), "head": meta.get("head"), "prereg_commit": meta.get("prereg_commit"),
           "prereg_sha256": meta.get("prereg_sha256"),
           "freeze1": meta.get("freeze1"), "freeze2": meta.get("freeze2"), "seed": seed, "draws": draws,
           "smoke": smoke, "ask": K.ASK, "window": lists.get("window"), "constants": K.constants_block(),
           "cohort": {"list_days": len(lds), "symbols": len({u["symbol"] for u in lds}),
                      "seat_only_days": len(lists.get("seat_days") or []),
                      "rings": {k: sum(1 for u in rings if u["kind"] == k) for k in K.KINDS},
                      "r1": sum(1 for u in rings if u.get("r1")), "ra": sum(1 for u in rings if u.get("ra")),
                      "fills": sum(1 for u in rings if u.get("r1") and u.get("filled")),
                      "float": {"card": sum(1 for u in lds if u.get("float_card")),
                                "none": sum(1 for u in lds if not u.get("float_card"))},
                      "pm": pm, "counts": {"n_list": nl}, "drops": guards.get("reasons"),
                      "filled_minute_days": cmeta.get("filled_minute_days"),
                      "scale": {"split_rescaled": guards.get("split_rescaled"),
                                "split_unchecked": guards.get("split_unchecked")}, "fates": fates},
           "floors": fl, "parity": meta.get("parity") or {}, "q1": q1, "list_days": list_days,
           "repeat_hi": repeat_hi, "case": case, "words": conf["words"], "analyst_choices": ANALYST_CHOICES,
           "his_calls": HIS_CALLS, "limits": LIMITS}
    return art


def case_ranks(sym: str, lds: list) -> dict:
    """CABO typical or survivor: among list-days with CABO's days-on-list count on each CABO list-day — CABO's
    percentile on ret_net / runup / dd per horizon; the share with a run-up ≥ CABO's, a drawdown at least as deep,
    both; how many names produce that share. CABO's own numbers are the yardstick (no threshold typed)."""
    mine = [u for u in lds if u["symbol"] == sym and not u.get("burn_in")]
    out = {"in_hi_cohort": sum(1 for u in lds if u["symbol"] == sym and (u.get("pct") or 0) >= K.CUT_PCT),
           "percentiles": {}, "shares": {}}
    for u in mine:
        peers = [v for v in lds if v.get("n_list") == u.get("n_list") and not v.get("burn_in")]
        rec, sh = {}, {}
        for k in K.HORIZONS:
            for f in ("ret_net", "runup", "dd"):
                x = u.get(f"{f}_{k}")
                vals = [v.get(f"{f}_{k}") for v in peers if v.get(f"{f}_{k}") is not None]
                rec[f"{f}_{k}"] = rnd(100 * np.mean([v <= x for v in vals])) if x is not None and vals else None
            ru, dd = u.get(f"runup_{k}"), u.get(f"dd_{k}")
            if ru is not None and dd is not None:
                ps = [v for v in peers if v.get(f"runup_{k}") is not None and v.get(f"dd_{k}") is not None]
                a = [v for v in ps if v[f"runup_{k}"] >= ru]
                b = [v for v in ps if v[f"dd_{k}"] <= dd]
                both = [v for v in a if v[f"dd_{k}"] <= dd]
                sh[str(k)] = {"n": len(ps), "runup_ge_pct": rnd(100 * len(a) / len(ps)) if ps else None,
                              "dd_as_deep_pct": rnd(100 * len(b) / len(ps)) if ps else None,
                              "both_pct": rnd(100 * len(both) / len(ps)) if ps else None,
                              "both_names": len({v["symbol"] for v in both})}
        out["percentiles"][u["date"]] = rec
        out["shares"][u["date"]] = sh
    return out
