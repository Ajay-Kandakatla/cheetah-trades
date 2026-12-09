"""A+ / 🧠 minimum-volume floor + 3-base caution — the PURE statistics library (study volbase, 2026-12-08, WP-S).

numpy / pandas only (no scipy in the image). Whole-DATE cluster bootstraps (S.cluster_ci / the S.cluster_delta_ci
resampling), symbol clusters beside them; placebos matched on session date × clock stratum (random removal of the
same count, label shuffle); a winner line stratified by clock; one computed word per question (`word`), never a word
or `pays` anywhere else. A null is a valid result. Every number is imported by name; the only derived one is the
family alpha, read off S.CI_PCT.

Research only — nothing here gates, pushes or trades.
"""
from __future__ import annotations

import math
import zlib
from bisect import bisect_right
from collections import defaultdict
from typing import Callable, Optional

import numpy as np

from chart_maps.gajjala import constants as GC
from scripts import explosive_study as EX
from scripts import gajjala_study as S
from scripts import strategy_lab_2026_10_29 as LAB

QUANTILES = 5                                             # design §3.5 step 1: fifths (typed)
CLOCK_STRATA = ("first_hour", "h15", "rest")              # = volbase_features.CLOCK_STRATA (a test pins equality)
ALPHA = (S.CI_PCT[0] + (100 - S.CI_PCT[1])) / 100         # 0.05, read off the house 95% interval
WORDS = ("TOO_SMALL", "EDGE", "INVERTED", "BEFORE_COSTS_ONLY", "NULL")
K11_MEASURES = ("v60", "peak60")                          # design §3.5: GG's floor sustained inside the hour


# ── seeds, small helpers ─────────────────────────────────────────────────────────────────────────────────────────
def seed_of(seed, *key) -> int:
    """seed + zlib.crc32 of the joined key (never hash(): PYTHONHASHSEED-free) — one generator per block."""
    return int(seed) + zlib.crc32("|".join(str(k) for k in key).encode("utf-8"))


def _fin(x) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _mean(xs) -> Optional[float]:
    xs = [x for x in (_fin(v) for v in xs) if x is not None]
    return float(np.mean(xs)) if xs else None


def _median(xs) -> Optional[float]:
    xs = [x for x in (_fin(v) for v in xs) if x is not None]
    return float(np.median(xs)) if xs else None


def _sign(x) -> Optional[int]:
    x = _fin(x)
    if x is None:
        return None
    return 1 if x > 0 else (-1 if x < 0 else 0)


def _trades(rows) -> list:
    return [r for r in rows if r.get("filled") and _fin(r.get("R_net")) is not None]


def _mv(row, measure):
    return _fin((row.get("m") or {}).get(measure))


def _gap(kept, removed, key) -> Optional[float]:
    a, b = _mean(r.get(key) for r in _trades(kept)), _mean(r.get(key) for r in _trades(removed))
    return None if a is None or b is None else a - b


# ── cells, halves, edges ─────────────────────────────────────────────────────────────────────────────────────────
def cell_keys(row) -> list:
    """Every cell a row sits in: "page|kind|seg" (A+) or "page|potential|seg|armed|building"."""
    base = f"{row.get('page')}|{row.get('kind')}|{row.get('seg')}"
    if row.get("kind") == "potential":
        return [base + "|" + ("armed" if row.get("armed") else "building")]
    return [base]


def units(rows, cell) -> list:
    return [r for r in rows if r.get("unit") and cell in cell_keys(r)]


def halves(rows, oos_from) -> tuple:
    h1 = [r for r in rows if str(r.get("date")) < str(oos_from)]
    h2 = [r for r in rows if str(r.get("date")) >= str(oos_from)]
    return h1, h2


def edges(vals, k) -> list:
    """The k − 1 inner quantile edges (numpy's default linear rule) of the finite values; [] when none."""
    v = np.array([x for x in (_fin(x) for x in vals) if x is not None], dtype=float)
    if not len(v):
        return []
    return [float(np.quantile(v, i / k)) for i in range(1, k)]


def fifth(v, edges_) -> Optional[int]:
    """0 … len(edges); a value AT an edge belongs to the upper bin (kept = measure >= cut)."""
    v = _fin(v)
    return None if v is None or not edges_ else bisect_right(list(edges_), v)


# ── bootstrap primitives ─────────────────────────────────────────────────────────────────────────────────────────
def delta_draws(a_vals, a_keys, b_vals, b_keys, *, draws, seed) -> np.ndarray:
    """mean(a) − mean(b) per draw, resampling clusters from the UNION of keys — S.cluster_delta_ci's resampling,
    returned raw (draws with an empty side dropped)."""
    uniq = sorted(set(a_keys) | set(b_keys))
    if not uniq:
        return np.array([])
    pos = {k: i for i, k in enumerate(uniq)}
    es, en, ps, pn = (np.zeros(len(uniq)) for _ in range(4))
    for v, k in zip(a_vals, a_keys):
        es[pos[k]] += float(v)
        en[pos[k]] += 1
    for v, k in zip(b_vals, b_keys):
        ps[pos[k]] += float(v)
        pn[pos[k]] += 1
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(uniq), size=(draws, len(uniq)))
    e_n, p_n = en[pick].sum(axis=1), pn[pick].sum(axis=1)
    ok = (e_n > 0) & (p_n > 0)
    return es[pick].sum(axis=1)[ok] / e_n[ok] - ps[pick].sum(axis=1)[ok] / p_n[ok]


def _pct_ci(d, pct=S.CI_PCT) -> Optional[list]:
    if d is None or not len(d):
        return None
    lo, hi = np.percentile(d, pct)
    return [float(lo), float(hi)]


def _family_pct(m) -> tuple:
    a = ALPHA / max(1, int(m))
    return (100 * a / 2, 100 * (1 - a / 2))


def mde(draws) -> Optional[float]:
    if draws is None or len(draws) < 2:
        return None
    return float((LAB._Z975 + LAB._Z80) * np.std(draws, ddof=1))


def _cci(vals, keys, *, draws, seed) -> Optional[list]:
    vals, keys = list(vals), list(keys)
    if not vals:
        return None
    return S.cluster_ci(vals, keys, draws=draws, seed=seed)


def both_sides(kept, removed) -> bool:
    """Each side holds >= EX.MIN_BUCKET_N TRADES on >= S.MIN_CLUSTERS dates holding a trade."""
    for side in (kept, removed):
        t = _trades(side)
        if len(t) < EX.MIN_BUCKET_N or len({r["date"] for r in t}) < S.MIN_CLUSTERS:
            return False
    return True


def _rate_sides_ok(kept, removed) -> bool:
    for side in (kept, removed):
        a = [r for r in side if r.get("win15") is not None]
        if len(a) < EX.MIN_BUCKET_N or len({r["date"] for r in a}) < S.MIN_CLUSTERS:
            return False
    return True


# ── the curve, the median line, the trend ────────────────────────────────────────────────────────────────────────
def _side_stats(rows, *, draws, seed, intervals=True) -> dict:
    t = _trades(rows)
    w = [r for r in rows if r.get("win15") is not None]
    out = {"n_alerts": len(rows), "n_trades": len(t), "n_dates": len({r["date"] for r in rows}),
           "n_symbols": len({r["symbol"] for r in rows}),
           "win15_rate": _mean(1.0 if r["win15"] else 0.0 for r in w), "win15_ci_date": None,
           "stop_rate": _mean(1.0 if r.get("stop_out") else 0.0 for r in t), "stop_ci_date": None,
           "R_gross": _mean(r.get("R_gross") for r in t), "R_gross_ci_date": None, "R_gross_ci_symbol": None,
           "R_net": _mean(r.get("R_net") for r in t), "R_net_ci_date": None, "R_net_ci_symbol": None,
           "R_alert_net": _mean(r.get("R_alert_net") for r in rows if _fin(r.get("R_alert_net")) is not None),
           "x3_R_gross": _mean(r.get("x3_R_gross") for r in t), "x3_R_net": _mean(r.get("x3_R_net") for r in t),
           "mfe_R_median": _median(r.get("mfe_R") for r in t), "giveback_median": _median(r.get("giveback") for r in t),
           "risk_pct_median": _median(r.get("risk_pct") for r in rows),
           "trigger_median": _median(r.get("trigger") for r in rows)}
    if intervals:
        out["win15_ci_date"] = _cci([1.0 if r["win15"] else 0.0 for r in w], [r["date"] for r in w], draws=draws,
                                    seed=seed_of(seed, "win15"))
        out["stop_ci_date"] = _cci([1.0 if r.get("stop_out") else 0.0 for r in t], [r["date"] for r in t],
                                   draws=draws, seed=seed_of(seed, "stop"))
        for key in ("R_gross", "R_net"):
            out[f"{key}_ci_date"] = _cci([r[key] for r in t if _fin(r.get(key)) is not None],
                                         [r["date"] for r in t if _fin(r.get(key)) is not None],
                                         draws=draws, seed=seed_of(seed, key, "date"))
            out[f"{key}_ci_symbol"] = _cci([r[key] for r in t if _fin(r.get(key)) is not None],
                                           [r["symbol"] for r in t if _fin(r.get(key)) is not None],
                                           draws=draws, seed=seed_of(seed, key, "symbol"))
    return out


def curve(rows, measure, edges_, *, draws, seed) -> list:
    """Per fifth of the measure (edges on the pooled cell): counts, rates and means with their intervals. A fifth
    holding fewer than EX.MIN_BUCKET_N alerts is flagged too_small and carries no interval."""
    rs = [r for r in rows if _mv(r, measure) is not None]
    if not edges_:
        return []
    bins = defaultdict(list)
    for r in rs:
        bins[fifth(_mv(r, measure), edges_)].append(r)
    out = []
    bounds = [None] + list(edges_) + [None]
    for q in range(len(edges_) + 1):
        b = bins.get(q, [])
        small = len(b) < EX.MIN_BUCKET_N
        st = _side_stats(b, draws=draws, seed=seed_of(seed, "curve", q), intervals=not small)
        out.append(dict({"q": q, "lo": bounds[q], "hi": bounds[q + 1], "too_small": small}, **st))
    return out


def median_split(rows, measure, *, draws, seed) -> Optional[dict]:
    """Under / over the pooled median — the ONE descriptive line of a cell whose fifths are too small (no word)."""
    rs = [r for r in rows if _mv(r, measure) is not None]
    if not rs:
        return None
    cut = float(np.median([_mv(r, measure) for r in rs]))
    under = [r for r in rs if _mv(r, measure) < cut]
    over = [r for r in rs if _mv(r, measure) >= cut]
    bs = both_sides(over, under)
    gap = _gap(over, under, "R_net")
    ci = None
    if bs:
        to, tu = _trades(over), _trades(under)
        ci = _pct_ci(delta_draws([r["R_net"] for r in to], [r["date"] for r in to], [r["R_net"] for r in tu],
                                 [r["date"] for r in tu], draws=draws, seed=seed_of(seed, "median")))
    return {"cut": cut, "under": _side_stats(under, draws=draws, seed=seed_of(seed, "under"), intervals=False),
            "over": _side_stats(over, draws=draws, seed=seed_of(seed, "over"), intervals=False),
            "gap_net": {"gap": gap, "ci_date": ci}, "both_sides": bs}


def _ranks(x) -> np.ndarray:
    """1-based ranks, ties averaged."""
    x = np.asarray(x, dtype=float)
    order = np.argsort(x, kind="mergesort")
    _u, inv, cnt = np.unique(x[order], return_inverse=True, return_counts=True)
    cum = np.cumsum(cnt)
    avg = (cum - cnt + cum - 1) / 2 + 1
    r = np.empty(len(x))
    r[order] = avg[inv]
    return r


def spearman(x, y) -> Optional[float]:
    """Spearman rank correlation, ties averaged (numpy only)."""
    pairs = [(a, b) for a, b in zip(x, y) if _fin(a) is not None and _fin(b) is not None]
    if len(pairs) < 3:
        return None
    rx, ry = _ranks([p[0] for p in pairs]), _ranks([p[1] for p in pairs])
    if rx.std() == 0 or ry.std() == 0:
        return None
    return float(np.corrcoef(rx, ry)[0, 1])


def _rho_ci(rows, xkey: Callable, ykey: Callable, *, draws, seed) -> Optional[list]:
    by = defaultdict(list)
    for r in rows:
        by[r["date"]].append((xkey(r), ykey(r)))
    dates = sorted(by)
    if len(dates) < S.MIN_CLUSTERS:
        return None
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(dates), size=(draws, len(dates)))
    vals = []
    for p in pick:
        pts = [pt for i in p for pt in by[dates[i]]]
        rho = spearman([a for a, _ in pts], [b for _, b in pts])
        if rho is not None:
            vals.append(rho)
    return _pct_ci(np.array(vals))


def trend(rows, measure, *, draws, seed) -> dict:
    rs = [r for r in rows if _mv(r, measure) is not None]
    t = _trades(rs)
    w = [r for r in rs if r.get("win15") is not None]
    return {"rho_R_net": spearman([_mv(r, measure) for r in t], [r["R_net"] for r in t]),
            "rho_R_net_ci_date": _rho_ci(t, lambda r: _mv(r, measure), lambda r: r["R_net"], draws=draws,
                                         seed=seed_of(seed, "rho_net")),
            "rho_win15": spearman([_mv(r, measure) for r in w], [1.0 if r["win15"] else 0.0 for r in w]),
            "rho_win15_ci_date": _rho_ci(w, lambda r: _mv(r, measure), lambda r: 1.0 if r["win15"] else 0.0,
                                         draws=draws, seed=seed_of(seed, "rho_win"))}


# ── floors ───────────────────────────────────────────────────────────────────────────────────────────────────────
def floor_cuts(h1_rows, measure, *, h1_all_rows=None, cell_rows=None) -> dict:
    """{h1_q20, h1_q40, h1_q20_all, strat_q20 {stratum: cut}, win_min, win_q20, k11_hour} — every cut from the
    MEASURE of the named rows; win_min / win_q20 from H1 win15 winners (their reads are H2 only)."""
    e = edges([_mv(r, measure) for r in h1_rows], QUANTILES)
    out = {"h1_q20": e[0] if e else None, "h1_q40": e[1] if len(e) > 1 else None, "h1_q20_all": None,
           "strat_q20": None, "win_min": None, "win_q20": None,
           "k11_hour": float(GC.K11_MIN_SESSION_VOLUME) if measure in K11_MEASURES else None}
    if h1_all_rows is not None:
        ea = edges([_mv(r, measure) for r in h1_all_rows], QUANTILES)
        out["h1_q20_all"] = ea[0] if ea else None
    if cell_rows is not None:
        sq = {}
        for s in CLOCK_STRATA:
            es = edges([_mv(r, measure) for r in cell_rows if r.get("stratum") == s], QUANTILES)
            sq[s] = es[0] if es else None
        out["strat_q20"] = sq
    wins = [_mv(r, measure) for r in h1_rows if r.get("win15") is True and _mv(r, measure) is not None]
    if wins:
        out["win_min"] = float(min(wins))
        ew = edges(wins, QUANTILES)
        out["win_q20"] = ew[0] if ew else None
    return out


class Cut:
    """keep_fn of a floor: callable(row) → True (kept) / False (removed) / None (no value). `cut` = a float or
    {stratum: float}; kept = value >= cut, or value < cut when `kept_below` (the Q-B early / late split)."""

    def __init__(self, value_fn: Callable, cut, *, kept_below: bool = False, name: str = ""):
        self.value_fn, self.cut, self.kept_below, self.name = value_fn, cut, bool(kept_below), name

    def value(self, row):
        return _fin(self.value_fn(row))

    def cut_of(self, row):
        if isinstance(self.cut, dict):
            return _fin(self.cut.get(row.get("stratum")))
        return _fin(self.cut)

    def keep(self, v, c) -> bool:
        return v < c if self.kept_below else v >= c

    def __call__(self, row):
        v, c = self.value(row), self.cut_of(row)
        if v is None or c is None:
            return None
        return self.keep(v, c)


def measure_cut(measure, cut, name="") -> Cut:
    return Cut(lambda r: (r.get("m") or {}).get(measure), cut, name=name or measure)


def _split(rows, keep_fn) -> tuple:
    kept, removed = [], []
    for r in rows:
        k = keep_fn(r)
        if k is None:
            continue
        (kept if k else removed).append(r)
    return kept, removed


class _Arr:
    """Arrays of a block's rows (value present), in a fixed order."""

    def __init__(self, rows, keep_fn: Cut):
        self.rows = rows
        self.vals = np.array([keep_fn.value(r) for r in rows], dtype=float)
        self.cuts = np.array([keep_fn.cut_of(r) for r in rows], dtype=float)
        self.kept = np.array([bool(keep_fn(r)) for r in rows], dtype=bool)
        self.filled = np.array([bool(r.get("filled")) and _fin(r.get("R_net")) is not None for r in rows], dtype=bool)
        self.Rn = np.array([_fin(r.get("R_net")) if f else 0.0 for r, f in zip(rows, self.filled)], dtype=float)
        self.Rg = np.array([(_fin(r.get("R_gross")) or 0.0) if f else 0.0 for r, f in zip(rows, self.filled)],
                           dtype=float)
        self.kb = keep_fn.kept_below


def _groups(rows, group) -> dict:
    g = defaultdict(list)
    for i, r in enumerate(rows):
        g[tuple(r.get(k) for k in group)].append(i)
    return g


def _free_units(arr: _Arr, groups: dict) -> int:
    return int(sum(len(ix) for ix in groups.values() if arr.kept[ix].any() and (~arr.kept[ix]).any()))


def random_removal(rows, removed_ids, *, group=("date", "stratum"), sets, seed, keep_fn: Optional[Cut] = None) -> dict:
    """LAB.PLACEBO_SETS sets, each removing inside every group as many of its rows as the floor removed there, at
    random. passed = the floor's kept-mean R >= the LAB.PLACEBO_BEAT_SHARE quantile of the sets; failed_low = it is
    <= the 1 − share quantile. A cell with no group holding both sides → passed False."""
    rem = set(removed_ids)
    kept_mask = np.array([r["id"] not in rem for r in rows], dtype=bool)
    filled = np.array([bool(r.get("filled")) and _fin(r.get("R_net")) is not None for r in rows], dtype=bool)
    Rn = np.array([_fin(r.get("R_net")) if f else 0.0 for r, f in zip(rows, filled)], dtype=float)
    Rg = np.array([(_fin(r.get("R_gross")) or 0.0) if f else 0.0 for r, f in zip(rows, filled)], dtype=float)
    groups = _groups(rows, group)
    free = int(sum(len(ix) for ix in groups.values() if kept_mask[ix].any() and (~kept_mask[ix]).any()))
    rng = np.random.default_rng(seed)
    N = len(rows)
    K = np.ones((sets, N), dtype=bool)
    for _g, ix in sorted(groups.items(), key=lambda kv: str(kv[0])):
        ix = np.array(ix)
        r_g = int((~kept_mask[ix]).sum())
        if r_g == 0:
            continue
        order = np.argsort(rng.random((sets, len(ix))), axis=1)[:, :r_g]
        K[np.arange(sets)[:, None], ix[order]] = False
    out = {"matched": "date_x_stratum" if tuple(group) == ("date", "stratum") else "_x_".join(group),
           "free_units": free}
    for key, R in (("net", Rn), ("gross", Rg)):
        kf = K & filled[None, :]
        n = kf.sum(axis=1)
        means = np.where(n > 0, (kf * R[None, :]).sum(axis=1) / np.maximum(n, 1), np.nan)
        means = means[np.isfinite(means)]
        real_k = kept_mask & filled
        real = float(R[real_k].mean()) if real_k.any() else None
        if not len(means) or real is None:
            out[key] = {"beat_share": None, "q_beat": None, "q_low": None, "passed": False, "failed_low": False}
            continue
        qb = float(np.quantile(means, LAB.PLACEBO_BEAT_SHARE))
        ql = float(np.quantile(means, 1 - LAB.PLACEBO_BEAT_SHARE))
        out[key] = {"beat_share": float((means < real).mean()), "q_beat": qb, "q_low": ql,
                    "passed": bool(free > 0 and real >= qb), "failed_low": bool(free > 0 and real <= ql)}
    return out


def label_shuffle(rows, measure, cut, *, group=("date", "stratum"), sets, seed, keep_fn: Optional[Cut] = None) -> dict:
    """The measure permuted inside each group, LAB.PLACEBO_SETS times; p = share of shuffles with |gap| >= the real
    |gap| at the same cut (net and gross). A value never moves across a group."""
    kf = keep_fn if keep_fn is not None else measure_cut(measure, cut)
    rs = [r for r in rows if kf(r) is not None]
    arr = _Arr(rs, kf)
    groups = _groups(rs, group)
    free = _free_units(arr, groups)
    out = {"matched": "date_x_stratum" if tuple(group) == ("date", "stratum") else "_x_".join(group),
           "free_units": free, "p_net": None, "p_gross": None}
    if not len(rs):
        return out
    rng = np.random.default_rng(seed)
    V = np.tile(arr.vals, (sets, 1))
    for _g, ix in sorted(groups.items(), key=lambda kv: str(kv[0])):
        ix = np.array(ix)
        if len(ix) < 2:
            continue
        perm = np.argsort(rng.random((sets, len(ix))), axis=1)
        V[:, ix] = arr.vals[ix][perm]
    Kp = (V < arr.cuts[None, :]) if arr.kb else (V >= arr.cuts[None, :])
    for key, R in (("p_net", arr.Rn), ("p_gross", arr.Rg)):
        real = _gap_arr(arr.kept, arr.filled, R)
        if real is None:
            continue
        kk = Kp & arr.filled[None, :]
        rr = (~Kp) & arr.filled[None, :]
        nk, nr = kk.sum(axis=1), rr.sum(axis=1)
        ok = (nk > 0) & (nr > 0)
        g = np.full(sets, np.nan)
        g[ok] = (kk[ok] * R[None, :]).sum(axis=1) / nk[ok] - (rr[ok] * R[None, :]).sum(axis=1) / nr[ok]
        out[key] = float(np.mean(np.nan_to_num(np.abs(g), nan=-1.0) >= abs(real)))
    return out


def _gap_arr(kept, filled, R) -> Optional[float]:
    k, r = kept & filled, (~kept) & filled
    if not k.any() or not r.any():
        return None
    return float(R[k].mean() - R[r].mean())


def win_line(rows, removed_ids, *, draws, seed) -> dict:
    """diff = share of win15 winners removed − share of non-winners removed, inside each clock stratum, averaged with
    the strata's unit counts (strata holding both a winner and a non-winner). Date interval by whole dates."""
    rem = set(removed_ids)
    a = [r for r in rows if r.get("win15") is not None]
    out = {"diff": None, "ci_date": None, "diff_raw": None}
    if not a:
        return out

    def counts(rs):
        c = np.zeros((len(CLOCK_STRATA), 4))
        for r in rs:
            s = CLOCK_STRATA.index(r["stratum"]) if r.get("stratum") in CLOCK_STRATA else len(CLOCK_STRATA) - 1
            w = bool(r["win15"])
            c[s, 0 if w else 2] += 1
            if r["id"] in rem:
                c[s, 1 if w else 3] += 1
        return c

    def strat(c) -> Optional[float]:
        ok = (c[..., 0] > 0) & (c[..., 2] > 0)
        wts = np.where(ok, c[..., 0] + c[..., 2], 0.0)
        d = np.where(ok, c[..., 1] / np.maximum(c[..., 0], 1) - c[..., 3] / np.maximum(c[..., 2], 1), 0.0)
        tot = wts.sum(axis=-1)
        return np.where(tot > 0, (d * wts).sum(axis=-1) / np.maximum(tot, 1), np.nan)

    c = counts(a)
    d0 = strat(c)
    out["diff"] = _fin(float(d0))
    W, NW = c[:, 0].sum(), c[:, 2].sum()
    if W > 0 and NW > 0:
        out["diff_raw"] = float(c[:, 1].sum() / W - c[:, 3].sum() / NW)
    by = defaultdict(list)
    for r in a:
        by[r["date"]].append(r)
    dates = sorted(by)
    if len(dates) < S.MIN_CLUSTERS:
        return out
    C = np.stack([counts(by[d]) for d in dates])
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(dates), size=(draws, len(dates)))
    Sm = C[pick].sum(axis=1)
    dd = strat(Sm)
    out["ci_date"] = _pct_ci(dd[np.isfinite(dd)])
    return out


def loo_flip(kept, removed) -> dict:
    """Leaving one symbol out flips the pooled gap's sign (net, gross)."""
    out = {}
    syms = sorted({r["symbol"] for r in kept + removed})
    for key, col in (("net", "R_net"), ("gross", "R_gross")):
        s0 = _sign(_gap(kept, removed, col))
        flip = False
        if s0 is not None and s0 != 0:
            for s in syms:
                g = _gap([r for r in kept if r["symbol"] != s], [r for r in removed if r["symbol"] != s], col)
                if _sign(g) is not None and _sign(g) != s0:
                    flip = True
                    break
        out[key] = flip
    return out


def _gap_block(kept, removed, col, *, m, draws, seed, intervals) -> dict:
    tk, tr = [r for r in _trades(kept) if _fin(r.get(col)) is not None], \
        [r for r in _trades(removed) if _fin(r.get(col)) is not None]
    out = {"gap": _gap(kept, removed, col), "ci_date": None, "ci_symbol": None, "ci_family_date": None, "mde": None}
    if not intervals:
        return out
    dd = delta_draws([r[col] for r in tk], [r["date"] for r in tk], [r[col] for r in tr], [r["date"] for r in tr],
                     draws=draws, seed=seed_of(seed, col, "date"))
    ds = delta_draws([r[col] for r in tk], [r["symbol"] for r in tk], [r[col] for r in tr],
                     [r["symbol"] for r in tr], draws=draws, seed=seed_of(seed, col, "symbol"))
    out["ci_date"] = _pct_ci(dd)
    out["ci_family_date"] = _pct_ci(dd, _family_pct(m))
    out["ci_symbol"] = _pct_ci(ds) if len({r["symbol"] for r in tk}) >= S.MIN_CLUSTERS and \
        len({r["symbol"] for r in tr}) >= S.MIN_CLUSTERS else None
    out["mde"] = mde(dd)
    return out


def _delta_expectancy(kept, rows, *, draws, seed, intervals) -> dict:
    tk, ta = _trades(kept), _trades(rows)
    mk, ma = _mean(r["R_net"] for r in tk), _mean(r["R_net"] for r in ta)
    out = {"delta": (mk - ma) if mk is not None and ma is not None else None, "ci_date": None}
    if not intervals:
        return out
    dates = sorted({r["date"] for r in ta})
    if len(dates) < S.MIN_CLUSTERS:
        return out
    pos = {d: i for i, d in enumerate(dates)}
    ks, kn, as_, an = (np.zeros(len(dates)) for _ in range(4))
    for r in tk:
        ks[pos[r["date"]]] += r["R_net"]
        kn[pos[r["date"]]] += 1
    for r in ta:
        as_[pos[r["date"]]] += r["R_net"]
        an[pos[r["date"]]] += 1
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(dates), size=(draws, len(dates)))
    kN, aN = kn[pick].sum(axis=1), an[pick].sum(axis=1)
    ok = (kN > 0) & (aN > 0)
    d = ks[pick].sum(axis=1)[ok] / kN[ok] - as_[pick].sum(axis=1)[ok] / aN[ok]
    out["ci_date"] = _pct_ci(d)
    return out


def _winner_row(r) -> dict:
    return {"symbol": r["symbol"], "date": r["date"], "setup": r.get("setup"), "run_pct": _fin(r.get("run_pct"))}


def floor_block(rows, keep_fn, *, m, draws, sets, seed, placebo=True, date_only=False) -> dict:
    """The pooled FLOORBLOCK of a floor — never a `word`, never `pays`. Intervals and the MDE only when both_sides."""
    kept, removed = _split(rows, keep_fn)
    block_rows = kept + removed
    bs = both_sides(kept, removed)
    wk = [r for r in kept if r.get("win15") is True]
    wr = [r for r in removed if r.get("win15") is True]
    nw = [r for r in block_rows if r.get("win15") is False]
    nwr = [r for r in removed if r.get("win15") is False]
    removed_ids = [r["id"] for r in removed]
    out = {"n_alerts_all": len(block_rows), "n_removed": len(removed), "n_kept": len(kept),
           "n_trades_removed": len(_trades(removed)), "n_trades_kept": len(_trades(kept)),
           "n_dates_removed": len({r["date"] for r in removed}), "n_dates_kept": len({r["date"] for r in kept}),
           "both_sides": bs,
           "winners_removed": sorted((_winner_row(r) for r in wr if not r.get("flagged")),
                                     key=lambda x: (x["date"], x["symbol"], str(x["setup"]))),
           "winners_removed_n": len(wr), "winners_flagged_n": sum(1 for r in wr if r.get("flagged")),
           "winners_kept_n": len(wk),
           "win_removed_share": (len(wr) / (len(wr) + len(wk))) if (wr or wk) else None,
           "nonwin_removed_share": (len(nwr) / len(nw)) if nw else None,
           "win_vs_nonwin": win_line(block_rows, removed_ids, draws=draws, seed=seed_of(seed, "winline")),
           "stops_removed_n": sum(1 for r in _trades(removed) if r.get("stop_out")),
           "R_net_kept": _mean(r["R_net"] for r in _trades(kept)),
           "R_net_removed": _mean(r["R_net"] for r in _trades(removed)),
           "gap_net": _gap_block(kept, removed, "R_net", m=m, draws=draws, seed=seed, intervals=bs),
           "gap_gross": _gap_block(kept, removed, "R_gross", m=m, draws=draws, seed=seed, intervals=bs),
           "delta_expectancy_net": _delta_expectancy(kept, block_rows, draws=draws, seed=seed_of(seed, "dexp"),
                                                     intervals=bs),
           "total_R_removed_net": float(sum(r["R_net"] for r in _trades(removed))),
           "total_R_removed_gross": float(sum(_fin(r.get("R_gross")) or 0.0 for r in _trades(removed))),
           "clock": {}, "no_cross": None, "random_removal": None, "shuffle": None,
           "loo_flip": loo_flip(kept, removed)}
    for s in CLOCK_STRATA:
        ks, rs_ = [r for r in kept if r.get("stratum") == s], [r for r in removed if r.get("stratum") == s]
        out["clock"][s] = {"n_removed": len(rs_), "n_kept": len(ks), "n_trades_removed": len(_trades(rs_)),
                           "n_trades_kept": len(_trades(ks)), "gap_net": _gap(ks, rs_, "R_net"),
                           "gap_gross": _gap(ks, rs_, "R_gross")}
    kn, rn = [r for r in kept if not r.get("crosses_open")], [r for r in removed if not r.get("crosses_open")]
    out["no_cross"] = {"n_trades_removed": len(_trades(rn)), "n_trades_kept": len(_trades(kn)),
                       "gap_net": _gap(kn, rn, "R_net"), "gap_gross": _gap(kn, rn, "R_gross")}
    if placebo and block_rows:
        grp = ("date",) if date_only else ("date", "stratum")
        out["random_removal"] = random_removal(block_rows, removed_ids, group=grp, sets=sets,
                                               seed=seed_of(seed, "removal", *grp))
        out["shuffle"] = label_shuffle(block_rows, None, None, group=grp, sets=sets, seed=seed_of(seed, "shuffle", *grp),
                                       keep_fn=keep_fn)
    return out


def half_block(rows, keep_fn) -> dict:
    """HALFBLOCK — counts and the point gap only: no interval, MDE or placebo key exists in it."""
    kept, removed = _split(rows, keep_fn)
    return {"sign_only": True, "n_alerts_all": len(kept) + len(removed), "n_removed": len(removed),
            "n_kept": len(kept), "n_trades_removed": len(_trades(removed)), "n_trades_kept": len(_trades(kept)),
            "n_dates_removed": len({r["date"] for r in removed}), "n_dates_kept": len({r["date"] for r in kept}),
            "winners_removed_n": sum(1 for r in removed if r.get("win15") is True),
            "winners_kept_n": sum(1 for r in kept if r.get("win15") is True),
            "R_net_kept": _mean(r["R_net"] for r in _trades(kept)),
            "R_net_removed": _mean(r["R_net"] for r in _trades(removed)),
            "gap_net": _gap(kept, removed, "R_net"), "gap_gross": _gap(kept, removed, "R_gross")}


# ── the word ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _lo(ci):
    return ci[0] if isinstance(ci, list) and len(ci) == 2 and ci[0] is not None else None


def _hi(ci):
    return ci[1] if isinstance(ci, list) and len(ci) == 2 and ci[1] is not None else None


def _edge_line(block, h1, h2, *, m, gross: bool, mirror: bool) -> bool:
    g = "gap_gross" if gross else "gap_net"
    rr = ((block.get("random_removal") or {}).get("gross" if gross else "net") or {})
    p = (block.get("shuffle") or {}).get("p_gross" if gross else "p_net")
    gb = block.get(g) or {}
    fam, sym = gb.get("ci_family_date"), gb.get("ci_symbol")
    signs = [_sign((h1 or {}).get(g)), _sign((h2 or {}).get(g)), _sign((block.get("no_cross") or {}).get(g))]
    wl = (block.get("win_vs_nonwin") or {}).get("ci_date")
    loo = (block.get("loo_flip") or {}).get("gross" if gross else "net")
    alpha = ALPHA / max(1, int(m))
    if p is None or loo is None or loo:
        return False
    if not mirror:
        return bool(_lo(fam) is not None and _lo(fam) > 0 and _lo(sym) is not None and _lo(sym) > 0
                    and rr.get("passed") is True and p <= alpha and all(s == 1 for s in signs)
                    and _hi(wl) is not None and _hi(wl) < 0)
    return bool(_hi(fam) is not None and _hi(fam) < 0 and _hi(sym) is not None and _hi(sym) < 0
                and rr.get("failed_low") is True and p <= alpha and all(s == -1 for s in signs)
                and _lo(wl) is not None and _lo(wl) > 0)


def word(block, h1, h2, *, m) -> str:
    """TOO_SMALL · EDGE · INVERTED · BEFORE_COSTS_ONLY · NULL (design §3.5). block = a pooled FLOORBLOCK; h1 / h2 =
    HALFBLOCKs (sign checks)."""
    if not block or not block.get("both_sides"):
        return WORDS[0]
    if _edge_line(block, h1, h2, m=m, gross=False, mirror=False):
        return WORDS[1]
    if _edge_line(block, h1, h2, m=m, gross=False, mirror=True):
        return WORDS[2]
    if _edge_line(block, h1, h2, m=m, gross=True, mirror=False):
        return WORDS[3]
    return WORDS[4]


def pays(kept, *, draws, seed) -> bool:
    """The kept trades' own R_net date interval sits above 0."""
    t = _trades(kept)
    ci = _cci([r["R_net"] for r in t], [r["date"] for r in t], draws=draws, seed=seed)
    return bool(ci is not None and ci[0] > 0)


# ── defer, bases ─────────────────────────────────────────────────────────────────────────────────────────────────
def defer_block(defers, removed_rows) -> dict:
    """DEFERBLOCK — facts of a HOLD-type floor on the removed rings, graded: False. `defers` = {row id: VF.defer}."""
    ds = [(r, defers.get(r["id"])) for r in removed_rows if isinstance(defers.get(r["id"]), dict)]
    dd = [(r, d) for r, d in ds if not d.get("never")]
    nv = [(r, d) for r, d in ds if d.get("never")]

    def share(key):
        xs = [d.get(key) for _r, d in dd if d.get(key) is not None]
        return (sum(1 for x in xs if x) / len(xs)) if xs else None

    waits = [d["wait_min"] for _r, d in dd if _fin(d.get("wait_min")) is not None]
    q = (np.percentile(waits, [25, 50, 75]).tolist() if waits else [None, None, None])
    return {"graded": False, "n_removed": len(removed_rows), "n_defer": len(dd), "n_never": len(nv),
            "wait_min": {"median": q[1], "q25": q[0], "q75": q[2]},
            "px_vs_trigger_pct_median": _median(d.get("px_vs_trigger_pct") for _r, d in dd),
            "px_vs_trigger_R_median": _median(d.get("px_vs_trigger_R") for _r, d in dd),
            "past_trigger_share": share("past_trigger"), "past_target_share": share("past_target"),
            "under_stop_share": share("under_stop"), "after_fill_share": share("after_fill"),
            "after_exit_share": share("after_exit"),
            "R_net_removed": {"defer": {"n_trades": len(_trades([r for r, _d in dd])),
                                        "mean": _mean(r["R_net"] for r in _trades([r for r, _d in dd]))},
                              "never": {"n_trades": len(_trades([r for r, _d in nv])),
                                        "mean": _mean(r["R_net"] for r in _trades([r for r, _d in nv]))}}}


def base_block(rows, D, read, *, climax_n, m, draws, sets, seed) -> dict:
    """Q-B: early = ordinal 1 … climax_n − 1 (kept), late = ordinal >= climax_n (removed), no counted base a third
    line. The FLOORBLOCK of that split — never a word."""
    def ordv(r):
        return _fin(((r.get("k") or {}).get(D) or {}).get(read))

    has = [r for r in rows if ordv(r) is not None and ordv(r) >= 1]
    none = [r for r in rows if ordv(r) is None or ordv(r) < 1]
    kf = Cut(ordv, float(climax_n), kept_below=True, name=f"{D}:{read}")
    early = [r for r in has if ordv(r) < climax_n]
    late = [r for r in has if ordv(r) >= climax_n]
    return {"early": len(early), "late": len(late), "none": len(none),
            "block": floor_block(has, kf, m=m, draws=draws, sets=sets, seed=seed)}


# ── matched bars, base-break forward paths, the family shuffle ───────────────────────────────────────────────────
def matched_block(unit_rows, bar_rows, keep_fn, *, draws, seed) -> dict:
    """The same floor's gap among the matched bars (same names, same clock, not a ring) and unit gap − bar gap with a
    whole-date interval — is the separation specific to rings? Printed beside; never part of the word."""
    uk, ur = _split(unit_rows, keep_fn)
    bk, br = _split(bar_rows, keep_fn)
    out = {"n_units": len(uk) + len(ur), "n_bars": len(bk) + len(br), "gap": _gap(bk, br, "R_net"),
           "ci_date": None, "unit_minus_bar": None, "unit_minus_bar_ci_date": None}
    ug = _gap(uk, ur, "R_net")
    if ug is not None and out["gap"] is not None:
        out["unit_minus_bar"] = ug - out["gap"]
    sides = [_trades(x) for x in (uk, ur, bk, br)]
    dates = sorted({r["date"] for side in sides for r in side})
    if len(dates) < S.MIN_CLUSTERS:
        return out
    pos = {d: i for i, d in enumerate(dates)}
    sums = np.zeros((4, len(dates)))
    cnts = np.zeros((4, len(dates)))
    for k, side in enumerate(sides):
        for r in side:
            sums[k, pos[r["date"]]] += r["R_net"]
            cnts[k, pos[r["date"]]] += 1
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(dates), size=(draws, len(dates)))
    Ssum, Scnt = sums[:, pick].sum(axis=2), cnts[:, pick].sum(axis=2)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = Ssum / Scnt
    bar_gap = mean[2] - mean[3]
    um = (mean[0] - mean[1]) - bar_gap
    out["ci_date"] = _pct_ci(bar_gap[np.isfinite(bar_gap)])
    out["unit_minus_bar_ci_date"] = _pct_ci(um[np.isfinite(um)])
    return out


def hour_weighted_gap(late, early, key, *, draws, seed) -> dict:
    """Σ_h n_late,h (mean_late,h − mean_early,h) / Σ_h n_late,h over ET clock hours holding both; whole-date CI."""
    def est(lt, er):
        by_l, by_e = defaultdict(list), defaultdict(list)
        for r in lt:
            if _fin(r.get(key)) is not None:
                by_l[r["hour"]].append(r[key])
        for r in er:
            if _fin(r.get(key)) is not None:
                by_e[r["hour"]].append(r[key])
        hs = [h for h in by_l if h in by_e]
        tot = sum(len(by_l[h]) for h in hs)
        if not tot:
            return None
        return sum(len(by_l[h]) * (np.mean(by_l[h]) - np.mean(by_e[h])) for h in hs) / tot

    out = {"gap": _fin(est(late, early)), "ci_date": None}
    dates = sorted({r["date"] for r in late + early})
    if len(dates) < S.MIN_CLUSTERS or out["gap"] is None:
        return out
    byd_l, byd_e = defaultdict(list), defaultdict(list)
    for r in late:
        byd_l[r["date"]].append(r)
    for r in early:
        byd_e[r["date"]].append(r)
    rng = np.random.default_rng(seed)
    vals = []
    for p in rng.integers(0, len(dates), size=(draws, len(dates))):
        g = est([r for i in p for r in byd_l[dates[i]]], [r for i in p for r in byd_e[dates[i]]])
        if g is not None:
            vals.append(g)
    out["ci_date"] = _pct_ci(np.array(vals))
    return out


def family_shuffle(rows, cuts: dict, *, group=("date", "stratum"), sets, seed) -> dict:
    """P(at least one measure reaches its real |gap| | shuffled): ONE permutation of the rows inside each group per set,
    applied to every measure's values jointly (net R). `cuts` = {measure: cut}. Printed, never the word."""
    ms = [m for m, c in cuts.items() if _fin(c) is not None]
    out = {"n_measures": len(ms), "shuffle_p_any": None}
    if not ms or not rows:
        return out
    filled = np.array([bool(r.get("filled")) and _fin(r.get("R_net")) is not None for r in rows], dtype=bool)
    R = np.array([_fin(r.get("R_net")) if f else 0.0 for r, f in zip(rows, filled)], dtype=float)
    groups = _groups(rows, group)
    rng = np.random.default_rng(seed)
    P = np.tile(np.arange(len(rows)), (sets, 1))
    for _g, ix in sorted(groups.items(), key=lambda kv: str(kv[0])):
        ix = np.array(ix)
        if len(ix) < 2:
            continue
        P[:, ix] = ix[np.argsort(rng.random((sets, len(ix))), axis=1)]
    any_hit = np.zeros(sets, dtype=bool)
    used = 0
    for m in ms:
        v = np.array([_mv(r, m) if _mv(r, m) is not None else np.nan for r in rows], dtype=float)
        c = float(cuts[m])
        ok = np.isfinite(v)
        real = _gap_arr(np.where(ok, v >= c, False)[ok], filled[ok], R[ok])
        if real is None:
            continue
        used += 1
        Vp = v[P]
        okp = np.isfinite(Vp) & filled[None, :]
        kk = okp & (Vp >= c)
        rr = okp & (Vp < c)
        nk, nr = kk.sum(axis=1), rr.sum(axis=1)
        good = (nk > 0) & (nr > 0)
        g = np.full(sets, np.nan)
        g[good] = (kk[good] * R[None, :]).sum(axis=1) / nk[good] - (rr[good] * R[None, :]).sum(axis=1) / nr[good]
        any_hit |= np.nan_to_num(np.abs(g), nan=-1.0) >= abs(real)
    out["n_measures"] = used
    out["shuffle_p_any"] = float(any_hit.mean()) if used else None
    return out
