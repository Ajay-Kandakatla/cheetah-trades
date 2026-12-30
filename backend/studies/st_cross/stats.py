"""The study's arithmetic (spec rev 2 §3.5-§3.6). No verdict word is decided here (verdict.py) and no price is read.

`bonferroni_level` … `p2_beat` are copies of ib_const.py / ib_stats.py (insider study 2026-12-16) and of the helpers they
import, with every number passed in (critique C14); tests_ib/ runs the originals beside them. HORIZONS, the level and the
robust list are arguments with no default everywhere.
"""
from __future__ import annotations

import hashlib
import math
from statistics import NormalDist

import numpy as np

from short_term_cross import vendor as V

from . import const as K
from . import controls as C

_ND = NormalDist()
Z_POWER = _ND.inv_cdf(0.80)
CLUSTERINGS = ("date", "block", "name")


# ── copies ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def bonferroni_level(n_cells: int) -> float:
    return 100.0 * (1.0 - 0.05 / n_cells)


def z_two_sided(level_pct: float) -> float:
    return _ND.inv_cdf(1.0 - (1.0 - level_pct / 100.0) / 2.0)


def mde(n, sd, level, k=None):
    """The smallest true mean a two-sided test at `level` sees 8 times in 10; k = controls per trade."""
    if n is None or n < 2:
        return None
    return (z_two_sided(level) + Z_POWER) * sd * (math.sqrt(1.0 + 1.0 / k) if k else 1.0) / math.sqrt(n)


def trim_mean(vals, frac):
    """The mean after n × frac values leave EACH tail, the boundary value by its fraction; nothing left = the median."""
    a = np.sort(np.asarray(list(vals), dtype=float))
    n = len(a)
    if not n:
        return None
    g = n * frac
    k = int(math.floor(g + 1e-9))
    r = max(0.0, g - k)
    if not n - 2 * g > 0 or k >= n:
        return float(np.median(a))
    w = np.ones(n)
    w[:k] = 0.0
    w[n - k:] = 0.0
    w[k] -= r
    w[n - 1 - k] -= r
    return float((w * a).sum() / w.sum())


def boot_draws(series, draws, seed) -> list:
    """Whole clusters resampled; ONE index matrix for every (sum, count) series."""
    if not series:
        return []
    n = len(series[0][0])
    if n == 0:
        return [np.full(draws, np.nan) for _ in series]
    idx = np.random.default_rng(seed).integers(0, n, size=(draws, n))
    out = []
    for num, w in series:
        num, w = np.asarray(num, dtype=float), np.asarray(w, dtype=float)
        sw = w[idx].sum(axis=1)
        with np.errstate(invalid="ignore", divide="ignore"):
            out.append(np.where(sw > 0, num[idx].sum(axis=1) / np.where(sw > 0, sw, 1), np.nan))
    return out


def _draws(series, draws, seed, chunk) -> list:
    outs = [[] for _ in series]
    done = ci = 0
    while done < draws:
        m = min(chunk, draws - done)
        for k, r in enumerate(boot_draws(series, m, seed + ci)):
            outs[k].append(np.asarray(r, dtype=float))
        done += m
        ci += 1
    return [np.concatenate(o) if o else np.zeros(0) for o in outs]


def _codes(clusters):
    cl = clusters.tolist() if isinstance(clusters, np.ndarray) else list(clusters)
    at = {c: i for i, c in enumerate(sorted(set(cl), key=str))}
    return np.array([at[c] for c in cl], dtype=np.int64), len(at)


def _interval(d, mean, level) -> dict:
    """The WIDER of the percentile interval and mean ± z × se; the plain 95% beside it."""
    d = d[np.isfinite(d)]
    if d.size == 0:
        return {"lo": None, "hi": None, "lo95": None, "hi95": None, "se": None}
    se = float(d.std(ddof=1)) if d.size > 1 else 0.0
    a = (100.0 - level) / 2.0
    plo, phi = np.percentile(d, [a, 100.0 - a])
    z = z_two_sided(level)
    return {"se": se, "lo": float(min(plo, mean - z * se)), "hi": float(max(phi, mean + z * se)),
            "lo95": float(np.percentile(d, 2.5)), "hi95": float(np.percentile(d, 97.5))}


def boot_many(columns, clusters, level, *, draws, seed, chunk, min_clusters) -> list:
    """`boot` of several columns over the same rows, one shared draw. Fewer than `min_clusters` clusters = no interval."""
    cols = [np.asarray(v, dtype=float) for v in columns]
    keep = np.logical_and.reduce([np.isfinite(v) for v in cols])
    cols = [v[keep] for v in cols]
    idx, nc = _codes(np.asarray(clusters, dtype=object)[keep])
    out = [{"mean": float(v.mean()) if v.size else None, "n": int(v.size), "clusters": nc, "lo": None, "hi": None,
            "lo95": None, "hi95": None, "se": None, "level": level} for v in cols]
    if not cols[0].size or nc < min_clusters:
        return out
    w = np.bincount(idx, minlength=nc).astype(float)
    ds = _draws([(np.bincount(idx, weights=v, minlength=nc), w) for v in cols], draws, seed, chunk)
    for b, d in zip(out, ds):
        b.update(_interval(d, b["mean"], level))
    return out


def boot(values, clusters, level, **kw) -> dict:
    return boot_many([values], clusters, level, **kw)[0]


def thin(j, name, h):
    """One open trade per name: a row inside an open h-session hold is skipped; the session after the exit opens a new
    one. -> (mask of the rows kept, rows skipped)."""
    j, name = np.asarray(j, dtype=np.int64), np.asarray(name)
    keep = np.zeros(j.size, dtype=bool)
    last: dict = {}
    for i in np.lexsort((name, j)).tolist():
        n, d = int(name[i]), int(j[i])
        if d <= last.get(n, -1):
            continue
        keep[i] = True
        last[n] = d + h - 1
    return keep, int(j.size - keep.sum())


def block_of(j, width, start) -> np.ndarray:
    """Blocks of `width` sessions counted from the first session of the half."""
    return (np.asarray(j, dtype=np.int64) - start) // width


def name_half(symbol) -> int:
    return int(hashlib.sha1(str(symbol).encode()).hexdigest(), 16) % 2


def p2_beat(lo, size, an, gr, net, gross, *, sets, seed) -> dict:
    """Each set swaps every trade for one random row of its stratum (rows lo … lo + size of `net` / `gross`); beat = the
    share of sets whose mean is under the trades' own mean."""
    lo, size = np.asarray(lo, dtype=np.int64), np.asarray(size, dtype=np.int64)
    if not lo.size:
        return {"beat_net": None, "beat_gross": None, "sets": 0, "trades": 0}
    cell_net, cell_gross = float(np.mean(an)), float(np.mean(gr))
    rng = np.random.default_rng(seed)
    below_n = below_g = done = 0
    while done < sets:
        m = min(100, sets - done)
        at = lo + np.floor(rng.random((m, lo.size)) * size).astype(np.int64)
        with np.errstate(invalid="ignore"):
            below_n += int(np.sum(np.nanmean(net[at], axis=1) < cell_net))
            below_g += int(np.sum(np.nanmean(gross[at], axis=1) < cell_gross))
        done += m
    return {"beat_net": below_n / sets, "beat_gross": below_g / sets, "sets": sets, "trades": int(lo.size)}


# ── the study's tables ────────────────────────────────────────────────────────────────────────────────────────────────
class Context:
    """What `analyze` reads: the pool, the signals, their controls, and the outcome of every pool row per hold."""

    def __init__(self, bk, sig, ctrl, mem, cuts, out, *, draws, sets, seed):
        self.bk, self.sig, self.ctrl, self.mem, self.cuts, self.out = bk, sig, ctrl, mem, cuts, out
        self.draws, self.sets, self.seed = draws, sets, seed
        self.pool = bk.pool
        self.half = np.array([name_half(s) for s in bk.symbols], dtype=np.int8)
        band = C.bands(self.pool["px"].astype(np.float64), cuts["price_bands"]).astype(np.int64)
        self.stratum = self.pool["t"].astype(np.int64) * 16 + band * 4 + self.pool["tier"]
        self.order = np.argsort(self.stratum, kind="stable")
        self.sorted_stratum = self.stratum[self.order]
        self._p2, self._pos = {}, None

    def boot(self, columns, clusters, level):
        return boot_many(columns, clusters, level, draws=self.draws, seed=self.seed, chunk=K.BOOT_CHUNK,
                         min_clusters=V.MIN_CLUSTERS)

    def usable(self, h, gone=False):
        """Rows with an entry and no flagged jump; with `gone` (row vanish_m100), also a flagged row that then stopped printing."""
        o = self.out[h]
        return o["ok"] & (~o["glitch"] | o["vanished"] if gone else ~o["glitch"])

    def placebo(self, h):
        """Net and gross of the whole cohort in stratum order; a row with no entry or a flagged jump is unknown there,
        as it is for a trade and for a control."""
        if h not in self._p2:
            ok = self.usable(h)[self.order]
            self._p2[h] = tuple(np.where(ok, self.out[h][f][self.order].astype(np.float64), np.nan) for f in ("net", "gross"))
        return self._p2[h]

    def position(self):
        """Pool row of (name, signal session), -1 when the name is not in the cohort that day."""
        if self._pos is None:
            self._pos = np.full((self.bk.M, self.bk.t1 - self.bk.t0 + 1), -1, dtype=np.int32)
            self._pos[self.pool["m"], self.pool["t"] - self.bk.t0] = np.arange(self.pool["m"].size)
        return self._pos


def trades(cx: Context, rows, ctrl, h, gone=False) -> dict:
    """{"earlier" | "later": trades}: no-entry and flagged rows out (counted), then one open trade per name, each half on
    its own. XN / XG = trade minus the mean of its controls; NaN = unmatched, never zero. `gone` keeps a flagged trade or
    control that vanished; only the *_bound columns, which value it at -100%, may be read from that table."""
    o, p, usable = cx.out[h], cx.pool, cx.usable(h, gone)
    rows = np.asarray(rows, dtype=np.int64)
    ctrl = np.asarray(ctrl, dtype=np.int64)
    j_all = p["t"][rows].astype(np.int64) + 1
    out = {}
    for half, side in (("earlier", j_all < cx.bk.split), ("later", j_all >= cx.bk.split)):
        r, c = rows[side], ctrl[side]
        ok, use = o["ok"][r], np.flatnonzero(usable[r])
        flagged = int((ok & ~usable[r]).sum())
        kept, skipped = thin(j_all[side][use], p["m"][r[use]], h)
        use = use[kept]
        r, c = r[use], c[use]
        good = c >= 0
        good &= usable[np.where(good, c, 0)]
        n = good.sum(axis=1)

        def mean_of(field):
            x = np.where(good, o[field][np.where(good, c, 0)].astype(np.float64), 0.0).sum(axis=1)
            return np.where(n > 0, x / np.maximum(n, 1), np.nan)
        T = {"row": r, "ctrl": np.where(good, c, -1), "j": p["t"][r].astype(np.int64) + 1, "m": p["m"][r].astype(np.int64),
             "h": h, "half": half, "signals": int(side.sum()), "no_entry": int((~ok).sum()),
             "flagged": flagged, "entered": int(ok.sum()), "overlap_skipped": skipped}
        for key, field in (("AN", "net"), ("gross", "gross"), ("stress", "stress"), ("mae", "mae"), ("mfe", "mfe")):
            T[key] = o[field][r].astype(np.float64)
        for key in ("touch10", "vanished", "early_exit", "unsplit_watch"):
            T[key] = o[key][r]
        T["XN"], T["XG"] = T["AN"] - mean_of("net"), T["gross"] - mean_of("gross")
        T["XN_bound"] = o["bound_net"][r].astype(np.float64) - mean_of("bound_net")
        T["XG_bound"] = o["bound_gross"][r].astype(np.float64) - mean_of("bound_gross")
        T["ctrl_vanished"] = float(o["vanished"][c[good]].mean()) if good.any() else None
        out[half] = T
    return out


def clusters(cx, T, kind) -> np.ndarray:
    if kind == "date":
        return T["j"]
    if kind == "block":
        return block_of(T["j"], K.BLOCK_HOLDS * T["h"], cx.bk.split if T["half"] == "later" else cx.bk.span0)
    return T["m"]


def _mean(x):
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    return float(x.mean()) if x.size else None


def counts(cx, T) -> dict:
    hit = np.isfinite(T["XN"])
    out = {k: T[k] for k in ("h", "half", "signals", "no_entry", "flagged", "entered", "overlap_skipped")}
    out.update({"trades": int(T["j"].size), "matched": int(hit.sum()), "names": int(np.unique(T["m"]).size),
                "dates": int(np.unique(T["j"]).size), "blocks": int(np.unique(clusters(cx, T, "block")).size),
                "flagged_share": T["flagged"] / T["entered"] if T["entered"] else None})
    return out


def realised_size(boots, level):
    """The smallest true gap this cell would have seen 8 times in 10, from its widest standard error."""
    se = [b["se"] for b in boots if b.get("se")]
    return (z_two_sided(level) + Z_POWER) * max(se) if se else None


def stat_block(cx: Context, T, level) -> dict:
    """One cell, one half. `level` has no default (critique C14)."""
    b = counts(cx, T)
    b["level"] = level
    if not b["trades"]:
        return b
    hit = np.isfinite(T["XN"])
    b["XN"], b["XG"], b["AN"] = {}, {}, {}
    for kind in CLUSTERINGS:
        cl = clusters(cx, T, kind)
        b["XN"][kind], b["XG"][kind] = cx.boot([T["XN"][hit], T["XG"][hit]], cl[hit], level)
        b["AN"][kind] = cx.boot([T["AN"]], cl, level)[0]
    b["gross_mean"], b["net_mean"], b["net_median"] = _mean(T["gross"]), _mean(T["AN"]), float(np.median(T["AN"]))
    b["stress_mean"], b["xn_trim"] = _mean(T["stress"]), trim_mean(T["XN"][hit], K.TRIM_FRAC)
    b["win_rate"], b["touch10_rate"] = float((T["AN"] > 0).mean()), float(T["touch10"].mean())
    b["mae_mean"], b["mfe_mean"] = _mean(T["mae"]), _mean(T["mfe"])
    b["vanished"], b["ctrl_vanished"] = float(T["vanished"].mean()), T["ctrl_vanished"]
    b["halves_xn"] = [_mean(T["XN"][hit & (cx.half[T["m"]] == q)]) for q in (0, 1)]
    b["realised_size"] = realised_size(b["XN"].values(), level)
    return b


def robust_rows(cx: Context, tables, rows) -> dict:
    """`tables` = {row: later-half trades}; a row keeps the sign when it can be tested and its mean XN is above zero."""
    out, why = {}, []
    for row in rows:
        T = tables[row]
        n, g = ("XN_bound", "XG_bound") if row == "vanish_m100" else ("XN", "XG")
        hit = np.isfinite(T[n])
        xn, xg = cx.boot([T[n][hit], T[g][hit]], T["j"][hit], K.CI_PCT)
        testable = int(hit.sum()) >= V.MIN_BUCKET_N and int(np.unique(T["j"][hit]).size) >= V.MIN_CLUSTERS
        ok = testable and xn["mean"] is not None and xn["mean"] > 0
        if not ok:
            why.append(f"{row} {'mean not above zero' if testable else 'not testable'}")
        out[row] = {"XN": xn, "XG": xg, "n": int(hit.sum()), "testable": testable, "keeps_sign": ok}
    return {"rows": out, "pass": not why, "why": "; ".join(why) or f"all {len(rows)} keep the sign"}


def placebo_p2(cx: Context, T) -> dict:
    net, gross = cx.placebo(T["h"])
    st = cx.stratum[T["row"]]
    lo = np.searchsorted(cx.sorted_stratum, st, "left")
    hi = np.searchsorted(cx.sorted_stratum, st, "right")
    return p2_beat(lo, hi - lo, T["AN"], T["gross"], net, gross, sets=cx.sets, seed=cx.seed)


def date_shift(cx: Context, T) -> dict:
    """PS, a side row that gates nothing (critique C5). Per set ONE shift of 21 to 252 sessions, forward only, never
    wrapped. The score of a row = its net (gross) minus the mean of its own day × price band × tier. A trade whose shifted
    day is past the end of the half, or whose name is out of the cohort or has no entry that day, is dropped and counted."""
    if not T["row"].size:
        return {"sets": 0, "trades": 0, "beat_net": None, "beat_gross": None}
    ok = cx.usable(T["h"])
    _, sid = np.unique(cx.stratum, return_inverse=True)
    score = {}
    for f in ("net", "gross"):
        x = np.where(ok, cx.out[T["h"]][f].astype(np.float64), 0.0)
        mean = np.bincount(sid, weights=x) / np.maximum(np.bincount(sid, weights=ok.astype(float)), 1)
        score[f] = np.where(ok, x - mean[sid], np.nan)
    pos, t = cx.position(), T["j"] - 1
    end = (cx.bk.t1 if T["half"] == "later" else cx.bk.split - 2) - cx.bk.t0
    rng = np.random.default_rng(cx.seed)
    mine = {f: float(np.nanmean(score[f][T["row"]])) for f in score}
    means, dropped = {f: [] for f in score}, []
    for s in rng.integers(K.PS_SHIFT[0], K.PS_SHIFT[1] + 1, size=cx.sets).tolist():
        to = t - cx.bk.t0 + s
        inside = to <= end
        rows = pos[T["m"][inside], to[inside]]
        rows = rows[rows >= 0]
        rows = rows[ok[rows]]
        dropped.append(1.0 - rows.size / t.size)
        for f in score:
            means[f].append(float(score[f][rows].mean()) if rows.size else np.nan)
    out = {"sets": cx.sets, "trades": int(t.size), "dropped_share": float(np.mean(dropped))}
    for f in score:
        x = np.array(means[f])
        x = x[np.isfinite(x)]
        out[f"score_{f}"], out[f"shifted_{f}"] = mine[f], float(x.mean()) if x.size else None
        out[f"beat_{f}"] = float((x < mine[f]).mean()) if x.size else None
    return out


# ── Family B: does it add to the plain cross? ─────────────────────────────────────────────────────────────────────────
def difference(cx: Context, A, B, level) -> dict:
    """mean XN of A minus mean XN of B (and XG), one half, whole clusters of both resampled with one shared draw."""
    fa, fb = np.isfinite(A["XN"]), np.isfinite(B["XN"])
    out = {"level": level}
    for tag, T, f in (("a", A, fa), ("b", B, fb)):
        out[tag] = {"trades": int(T["j"].size), "matched": int(f.sum()), "dates": int(np.unique(T["j"][f]).size),
                    "blocks": int(np.unique(clusters(cx, T, "block")[f]).size), "XN": _mean(T["XN"]), "XG": _mean(T["XG"])}
    for s in ("XN", "XG"):
        a, b = out["a"][s], out["b"][s]
        out[s] = {"diff": None if a is None or b is None else a - b}
    if out["XN"]["diff"] is None:
        return out
    for kind in CLUSTERINGS:
        ca, cb = clusters(cx, A, kind)[fa], clusters(cx, B, kind)[fb]
        idx, nc = _codes(np.concatenate([ca, cb]))
        ia, ib = idx[:ca.size], idx[ca.size:]
        if nc < V.MIN_CLUSTERS:
            for s in ("XN", "XG"):
                out[s][kind] = {"lo": None, "hi": None, "lo95": None, "hi95": None, "se": None, "clusters": nc}
            continue
        wa, wb = (np.bincount(i, minlength=nc).astype(float) for i in (ia, ib))
        series = []
        for s in ("XN", "XG"):
            series += [(np.bincount(ia, weights=A[s][fa], minlength=nc), wa), (np.bincount(ib, weights=B[s][fb], minlength=nc), wb)]
        d = _draws(series, cx.draws, cx.seed, K.BOOT_CHUNK)
        for n, s in enumerate(("XN", "XG")):
            out[s][kind] = dict(_interval(d[2 * n] - d[2 * n + 1], out[s]["diff"], level), clusters=nc)
    out["realised_size"] = realised_size([out["XN"][k] for k in CLUSTERINGS], level)
    return out


def subset(T, mask) -> dict:
    """The trades of `T` under a mask; the counts of the whole table do not travel along."""
    out = {k: (v[mask] if isinstance(v, np.ndarray) else v) for k, v in T.items()}
    out.update({"signals": None, "no_entry": None, "flagged": 0, "entered": int(mask.sum()), "overlap_skipped": None,
                "ctrl_vanished": None})
    return out
