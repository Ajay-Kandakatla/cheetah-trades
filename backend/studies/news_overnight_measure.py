"""🌙 Overnight news label — forward measurement (spec 2026-12-20 §3.4). Re-runnable, fixed seed.

Ajay 2026-12-20: "I need you to look in to Alejandro lopez lira research ... over night new and reaction ..."

What it measures: does the local model's Lopez-Lira & Tang label (YES / NO / UNKNOWN, scored by the app per
ticker and session) line up with that session's open→close move? The label ships UNMEASURED; this script is the
only thing that may write a verdict, and only at pre-set sample sizes.

Inputs (read-only, THREE collections, NO price engine — the reaction docs are the settle step's final bars):
  - news_overnight_labels   at C.NO_PROMPT_VERSION only (check rows are never read)
  - news_overnight_reactions (gap / oc as FRACTIONS, Massive final daily bars)
  - news_overnight_runs      kind "settle" docs (the census of live coverage by publish hour)

Statistics (every return a FRACTION; percent only through C.frac_to_pct into *_pct fields and the report text):
  - long-short (drives the verdict): per session mean oc of bullish names − mean oc of bearish names, each leg
    >= MIN_LEG_NAMES names, averaged over sessions; net pays 2 round trips of C.bps_to_frac(bps).
  - long-only: per session mean oc of bullish names − mean oc of ALL news names; net pays 1 round trip.
  - placebos (two-sided, (1 + #{|placebo| >= |observed|}) / (draws + 1)): `total` permuted within session, and
    within session × publisher key. A permutation p tests whether the label carries information; a cost is a
    constant shift of the statistic, so both p are read on the GROSS statistic and gate both EDGE words.
  - bootstrap CIs clustered by symbol and by session; net CIs = gross CIs shifted by the cost.
  - verdict read ONLY at LOOK_SESSIONS (60 · 2^k, NO_LOOKS looks) on exactly the first L study sessions, at
    ALPHA / NO_LOOKS; `--write` writes once per look. Before the first look: `too_small`, descriptive only.

RUN (container, outside RTH; writes nothing without --write):
  python -m studies.news_overnight_measure --out /out/<date>_news_overnight_measure.md --json /out/<date>.json
  python -m studies.news_overnight_measure --write          # one news_overnight_verdicts doc (once per look)
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime, time, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from chart_maps import news_overnight_core as C

NO_MIN_SESSIONS, NO_MIN_NAMES, NO_MIN_SYMBOLS = 60, 200, 30      # H14
MIN_LEG_NAMES = 2                  # the paper: each leg needs at least 2 names (REPORT §1 step 6)
NO_LOOKS = 5                                                      # H33
LOOK_SESSIONS = tuple(NO_MIN_SESSIONS * 2 ** k for k in range(NO_LOOKS))     # 60, 120, 240, 480, 960
ALPHA = 0.05
ALPHA_LOOK = ALPHA / NO_LOOKS                                     # 0.01 — split across the looks
PLACEBO_DRAWS, BOOT_DRAWS, SEED = 1000, 2000, 20261220
COSTS_BPS, VERDICT_COST_BPS = (5, 10, 20), 10
PRICE_SPLIT_USD = 5.0
STUDY_CUT_ET = time(9, 0)
VERDICTS = ("too_small", "NULL", "EDGE_BEFORE_COSTS", "EDGE")
POPULATION_LINE = ("Population: the news feed only. Labels from opinion pages, the two retired law-firm labels and "
                   "StockTwits-linked labels are not in this measure (rule of 2026-12-21).")

_PCT_DP = 4                        # display precision of the *_pct fields (0.0034 → 0.34, not 0.33999999999999997)
_CHUNK = 100                       # draws per vectorised block (memory bound only; results do not depend on it)
_ROUND_TRIPS = {"long_short": 2, "long_only": 1}
_RNG_TAGS = {"ls_place_s": 1, "ls_place_sp": 2, "ls_boot_sym": 3, "ls_boot_sess": 4,
             "lo_place_s": 5, "lo_place_sp": 6, "lo_boot_sym": 7, "lo_boot_sess": 8}


# ── small helpers ──────────────────────────────────────────────────────────────────────────────────────────────
def _skey(s: Any) -> Optional[str]:
    """A session as its ISO string (label / reaction docs may carry a date or a string)."""
    if isinstance(s, datetime):
        return s.date().isoformat()
    if isinstance(s, date):
        return s.isoformat()
    if isinstance(s, str) and s.strip():
        return s.strip()[:10]
    return None


def _sdate(s: str) -> Optional[date]:
    try:
        return date.fromisoformat(s)
    except (TypeError, ValueError):
        return None


def _finite(x: Any) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _pct(x: Any) -> Optional[float]:
    v = _finite(x)
    if v is None:
        return None
    p = C.frac_to_pct(v)
    return None if p is None else round(float(p), _PCT_DP)


def _rng(seed: int, tag: str) -> np.random.Generator:
    """One independent stream per component, so no number depends on which other block ran first."""
    return np.random.default_rng([int(seed), _RNG_TAGS[tag]])


def _clean(o: Any) -> Any:
    """JSON-safe: numpy → python, non-finite → None, dates → ISO."""
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (bool, np.bool_)):
        return bool(o)
    if isinstance(o, (int, np.integer)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        v = float(o)
        return v if math.isfinite(v) else None
    if isinstance(o, (date, datetime)):
        return o.isoformat()
    return o


# ── rows ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _guard_ok(models: Iterable[Any], session: str) -> bool:
    """The session is >= the guard date of every model that labelled it (C.cutoff_guard, live rule: an unknown
    model has no floor)."""
    d = _sdate(session)
    if d is None:
        return False
    return all(C.cutoff_guard(m if isinstance(m, str) else None, d, backfill=False)[0] for m in models)


def build_rows(labels, reactions, *, cut_et=None, feed=C.NO_FEED_MASSIVE) -> Tuple[list, dict]:
    """One row per (session, symbol) with n > 0, from C.aggregate of that session's labels at C.NO_PROMPT_VERSION.

    ONE feed only: a label with C.feed_of(d) != feed is skipped before grouping (`feed` None → every feed; no caller
    uses it). The default is the original news feed, so the frozen measure never reads a StockTwits-linked label.
    Kept only when the session is >= every one of its labels' model guard dates and its reaction doc is final.
    """
    by_sess: Dict[str, list] = {}
    for d in labels or ():
        if not isinstance(d, dict) or d.get("prompt_version") != C.NO_PROMPT_VERSION:
            continue
        if feed is not None and C.feed_of(d) != feed:
            continue
        s = _skey(d.get("session"))
        if s is None:
            continue
        by_sess.setdefault(s, []).append(d)
    react: Dict[Tuple[str, str], dict] = {}
    for r in reactions or ():
        if not isinstance(r, dict):
            continue
        s, sym = _skey(r.get("session")), r.get("symbol")
        if s is not None and isinstance(sym, str):
            react.setdefault((s, sym), r)

    drops = {"before_guard": 0, "unsettled": 0, "no_bars": 0}
    coverage = {side: {"name_sessions": 0, "final": 0, "no_bars": 0, "unsettled": 0} for side in ("bull", "bear")}
    rows: list = []
    for s in sorted(by_sess):
        sess_labels = by_sess[s]
        models_of: Dict[str, set] = {}
        for d in sess_labels:
            models_of.setdefault(d.get("ticker"), set()).add(d.get("model"))
        agg = C.aggregate(sess_labels, cut_et=cut_et)
        for row in list(agg.get("bullish") or []) + list(agg.get("bearish") or []) + list(agg.get("no_read") or []):
            n = int(row.get("n") or 0)
            if n <= 0:
                continue
            sym = row.get("symbol")
            if not _guard_ok(models_of.get(sym, ()), s):
                drops["before_guard"] += 1
                continue
            total = int(row.get("total") or 0)
            side = "bull" if total > 0 else ("bear" if total < 0 else None)
            if side:
                coverage[side]["name_sessions"] += 1
            rdoc = react.get((s, sym))
            if rdoc is None:
                drops["unsettled"] += 1
                if side:
                    coverage[side]["unsettled"] += 1
                continue
            oc = _finite(rdoc.get("oc"))
            if rdoc.get("state") != "final" or oc is None:
                drops["no_bars"] += 1
                if side:
                    coverage[side]["no_bars"] += 1
                continue
            if side:
                coverage[side]["final"] += 1
            rows.append({"session": s, "symbol": sym, "total": total, "score": row.get("score"),
                         "gap": _finite(rdoc.get("gap")), "oc": oc, "prev_close": _finite(rdoc.get("prev_close")),
                         "live": bool(row.get("all_before_open")), "pub_key": row.get("pub_key") or ""})
    rows.sort(key=lambda r: (r["session"], r["symbol"]))
    return rows, {"drops": drops, "coverage": coverage}


def _leg_counts(rows) -> Dict[str, Dict[str, int]]:
    out: Dict[str, Dict[str, int]] = {}
    for r in rows:
        c = out.setdefault(r["session"], {"bull": 0, "bear": 0, "all": 0})
        c["all"] += 1
        if r["total"] > 0:
            c["bull"] += 1
        elif r["total"] < 0:
            c["bear"] += 1
    return out


def study_sessions(rows) -> list:
    """Ascending sessions where BOTH legs hold >= MIN_LEG_NAMES names."""
    lc = _leg_counts(rows)
    return sorted(s for s, c in lc.items() if c["bull"] >= MIN_LEG_NAMES and c["bear"] >= MIN_LEG_NAMES)


def look_for(n_sessions) -> Optional[int]:
    """The largest L in LOOK_SESSIONS with L <= n_sessions, else None."""
    hit = [L for L in LOOK_SESSIONS if L <= int(n_sessions)]
    return max(hit) if hit else None


# ── vectorised engine (one kernel for the point estimate, the placebos and the bootstraps) ─────────────────────
class _Panel:
    """Rows sorted by (session, symbol) as arrays; sessions are contiguous blocks."""

    def __init__(self, rows, field: str = "oc"):
        rs = sorted((r for r in rows if _finite(r.get(field)) is not None), key=lambda r: (r["session"], r["symbol"]))
        self.rows = rs
        self.n = len(rs)
        self.sessions = sorted({r["session"] for r in rs})
        s_pos = {s: i for i, s in enumerate(self.sessions)}
        self.s_idx = np.array([s_pos[r["session"]] for r in rs], dtype=np.int64)
        self.n_s = len(self.sessions)
        self.starts = (np.searchsorted(self.s_idx, np.arange(self.n_s)) if self.n else np.zeros(0, dtype=np.int64))
        self.total = np.array([float(r["total"]) for r in rs], dtype=float)
        self.val = np.array([float(r[field]) for r in rs], dtype=float)
        syms = sorted({r["symbol"] for r in rs})
        y_pos = {y: i for i, y in enumerate(syms)}
        self.y_idx = np.array([y_pos[r["symbol"]] for r in rs], dtype=np.int64)
        self.n_y = len(syms)

    def strata(self, kind: str) -> np.ndarray:
        if kind == "session":
            return self.s_idx.copy()
        if kind == "session_publisher":
            keys = sorted({(r["session"], r.get("pub_key") or "") for r in self.rows})
            pos = {k: i for i, k in enumerate(keys)}
            return np.array([pos[(r["session"], r.get("pub_key") or "")] for r in self.rows], dtype=np.int64)
        raise ValueError("unknown strata %r" % (kind,))

    def _sum(self, x: np.ndarray) -> np.ndarray:
        return np.add.reduceat(x, self.starts, axis=1)

    def kernel(self, kind: str, total2d: np.ndarray, w2d: Optional[np.ndarray] = None,
               sw2d: Optional[np.ndarray] = None) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Per draw: (statistic, valid-session count, per-session values, valid mask). Gross, a fraction."""
        D = total2d.shape[0]
        w = np.ones_like(total2d) if w2d is None else w2d
        bull = (total2d > 0) * w
        cb, sb = self._sum(bull), self._sum(bull * self.val)
        if kind == "long_short":
            bear = (total2d < 0) * w
            cr, sr = self._sum(bear), self._sum(bear * self.val)
            valid = (cb >= MIN_LEG_NAMES) & (cr >= MIN_LEG_NAMES)
            with np.errstate(divide="ignore", invalid="ignore"):
                per = np.where(valid, sb / np.where(cb > 0, cb, 1) - sr / np.where(cr > 0, cr, 1), 0.0)
        elif kind == "long_only":
            ca, sa = self._sum(w), self._sum(w * self.val)
            valid = (cb >= MIN_LEG_NAMES) & (ca > 0)
            with np.errstate(divide="ignore", invalid="ignore"):
                per = np.where(valid, sb / np.where(cb > 0, cb, 1) - sa / np.where(ca > 0, ca, 1), 0.0)
        else:
            raise ValueError("unknown statistic %r" % (kind,))
        sw = np.ones((D, self.n_s)) if sw2d is None else sw2d
        num = (per * sw * valid).sum(axis=1)
        den = (sw * valid).sum(axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            stat = np.where(den > 0, num / np.where(den > 0, den, 1), np.nan)
        return stat, valid.sum(axis=1), per, valid

    def point(self, kind: str) -> Tuple[Optional[float], int, np.ndarray, np.ndarray]:
        if self.n == 0:
            return None, 0, np.zeros(0), np.zeros(0, dtype=bool)
        stat, nv, per, valid = self.kernel(kind, self.total[None, :])
        v = float(stat[0])
        return (v if math.isfinite(v) else None), int(nv[0]), per[0], valid[0]


def _kind(stat) -> str:
    if stat is long_short or stat == "long_short":
        return "long_short"
    if stat is long_only or stat == "long_only":
        return "long_only"
    raise ValueError("stat must be long_short or long_only")


def long_short(rows, cost_bps=0, *, field: str = "oc") -> Tuple[Optional[float], int]:
    """Mean over sessions of (mean oc bull − mean oc bear) − 2 × cost. Sessions with a leg < MIN_LEG_NAMES skipped."""
    v, n, _, _ = _Panel(rows, field).point("long_short")
    return (None if v is None else v - 2 * C.bps_to_frac(cost_bps)), n


def long_only(rows, cost_bps=0, *, field: str = "oc") -> Tuple[Optional[float], int]:
    """Mean over sessions of (mean oc bull − mean oc ALL news names) − cost."""
    v, n, _, _ = _Panel(rows, field).point("long_only")
    return (None if v is None else v - C.bps_to_frac(cost_bps)), n


def _permuted_totals(P: _Panel, strata: np.ndarray, rng: np.random.Generator, draws: int) -> np.ndarray:
    """draws × n totals, each row a permutation of `total` WITHIN every stratum."""
    base = np.argsort(strata, kind="stable")
    keys = rng.random((draws, P.n)) * 0.5             # < 0.5, so an integer stratum code + key never rounds up
    order = np.argsort(strata[None, :].astype(float) + keys, axis=1, kind="stable")
    out = np.empty((draws, P.n))
    out[:, base] = P.total[order]
    return out


def _movable(strata: np.ndarray) -> float:
    if strata.size == 0:
        return 0.0
    _, inv, cnt = np.unique(strata, return_inverse=True, return_counts=True)
    return float((cnt[inv] >= 2).mean())


def _placebo(P: _Panel, kind: str, rng: np.random.Generator, strata: str, draws: int) -> Tuple[float, float]:
    st = P.strata(strata)
    mov = _movable(st)
    obs, _, _, _ = P.point(kind)
    if obs is None:
        return 1.0, mov
    hits = 0
    done = 0
    while done < draws:
        k = min(_CHUNK, draws - done)
        perm = _permuted_totals(P, st, rng, k)
        vals, _, _, _ = P.kernel(kind, perm)
        hits += int(np.sum(np.isfinite(vals) & (np.abs(vals) >= abs(obs))))
        done += k
    return (1 + hits) / (draws + 1), mov


def placebo_p(rows, stat, rng, *, strata="session", draws=PLACEBO_DRAWS) -> Tuple[float, float]:
    """(two-sided permutation p on the GROSS statistic, movable share). strata: session | session_publisher."""
    return _placebo(_Panel(rows), _kind(stat), rng, strata, int(draws))


def _boot_dist(P: _Panel, kind: str, rng: np.random.Generator, cluster: str, draws: int) -> np.ndarray:
    """Bootstrap distribution of the GROSS statistic (finite draws only)."""
    if P.n == 0:
        return np.zeros(0)
    _, _, _, valid = P.point(kind)
    out: List[np.ndarray] = []
    done = 0
    if cluster == "session":
        vs = np.flatnonzero(valid)
        if vs.size == 0:
            return np.zeros(0)
    elif cluster != "symbol":
        raise ValueError("unknown cluster %r" % (cluster,))
    while done < draws:
        k = min(_CHUNK, draws - done)
        if cluster == "symbol":
            pick = rng.integers(0, P.n_y, size=(k, P.n_y))
            cnt = np.bincount((pick + np.arange(k)[:, None] * P.n_y).ravel(), minlength=k * P.n_y)
            w = cnt.reshape(k, P.n_y)[:, P.y_idx].astype(float)
            vals, _, _, _ = P.kernel(kind, np.broadcast_to(P.total, (k, P.n)), w2d=w)
        else:
            pick = vs[rng.integers(0, vs.size, size=(k, vs.size))]
            cnt = np.bincount((pick + np.arange(k)[:, None] * P.n_s).ravel(), minlength=k * P.n_s)
            sw = cnt.reshape(k, P.n_s).astype(float)
            vals, _, _, _ = P.kernel(kind, np.broadcast_to(P.total, (k, P.n)), sw2d=sw)
        out.append(vals[np.isfinite(vals)])
        done += k
    return np.concatenate(out) if out else np.zeros(0)


def _ci(dist: np.ndarray, level: float, shift: float = 0.0) -> Tuple[Optional[float], Optional[float]]:
    if dist.size == 0:
        return None, None
    tail = (1.0 - level) / 2.0 * 100.0
    lo, hi = np.percentile(dist, [tail, 100.0 - tail])
    return float(lo) - shift, float(hi) - shift


def boot_ci(rows, stat, rng, *, cluster="symbol", level=0.95, draws=BOOT_DRAWS) -> Tuple[Optional[float], Optional[float]]:
    """Percentile CI of the GROSS statistic, resampling symbols (or sessions) with replacement."""
    return _ci(_boot_dist(_Panel(rows), _kind(stat), rng, cluster, int(draws)), level)


# ── decision ───────────────────────────────────────────────────────────────────────────────────────────────────
def _gt0(x) -> bool:
    v = _finite(x)
    return v is not None and v > 0


def _lt(x, alpha) -> bool:
    v = _finite(x)
    return v is not None and v < alpha


def _too_small(counts: dict) -> bool:
    return (int(counts.get("sessions") or 0) < NO_MIN_SESSIONS
            or int(counts.get("bull_names") or 0) < NO_MIN_NAMES
            or int(counts.get("bear_names") or 0) < NO_MIN_NAMES
            or int(counts.get("bull_symbols") or 0) < NO_MIN_SYMBOLS
            or int(counts.get("bear_symbols") or 0) < NO_MIN_SYMBOLS)


def decide(primary: dict, counts: dict, *, alpha) -> str:
    """too_small / EDGE (five tests net of 10 bps) / EDGE_BEFORE_COSTS (the five gross) / NULL."""
    if _too_small(counts):
        return "too_small"
    p_ok = _lt(primary.get("placebo_p"), alpha) and _lt(primary.get("placebo_pub_p"), alpha)
    if p_ok and _gt0(primary.get("net10")) and _gt0(primary.get("ci_lo")) and _gt0(primary.get("ci_sess_lo")):
        return "EDGE"
    if p_ok and _gt0(primary.get("gross")) and _gt0(primary.get("gross_ci_lo")) \
            and _gt0(primary.get("gross_ci_sess_lo")):
        return "EDGE_BEFORE_COSTS"
    return "NULL"


def inverted(primary: dict, *, alpha) -> bool:
    """Both gross CIs entirely below 0 and both p under alpha — reported, the verdict stays NULL."""
    hi1, hi2 = _finite(primary.get("gross_ci_hi")), _finite(primary.get("gross_ci_sess_hi"))
    return (hi1 is not None and hi1 < 0 and hi2 is not None and hi2 < 0
            and _lt(primary.get("placebo_p"), alpha) and _lt(primary.get("placebo_pub_p"), alpha))


# ── census ─────────────────────────────────────────────────────────────────────────────────────────────────────
def census_table(settle_runs, *, sessions=None) -> list:
    """Per ET publish hour (window order 16 → 09): eligible, scored before the open, missed.

    From the EARLIEST settle run doc carrying a census per session; `sessions` (a set of ISO strings) keeps only
    the sessions that hold at least one counted label at C.NO_PROMPT_VERSION (measure(): news feed, not read-excluded).
    """
    earliest: Dict[str, dict] = {}
    for d in settle_runs or ():
        if not isinstance(d, dict) or d.get("kind") != "settle" or not isinstance(d.get("census"), dict):
            continue
        s = _skey(d.get("session"))
        if s is None or (sessions is not None and s not in sessions):
            continue
        t = _finite(d.get("started_at_epoch"))
        t = t if t is not None else _finite(d.get("ended_at_epoch"))
        t = t if t is not None else math.inf
        cur = earliest.get(s)
        if cur is None or t < cur[0]:
            earliest[s] = (t, d)
    hours: Dict[int, Dict[str, int]] = {}
    for _, d in earliest.values():
        for h in d["census"].get("by_hour") or ():
            if not isinstance(h, dict):
                continue
            try:
                hr = int(h.get("hour_et"))
            except (TypeError, ValueError):
                continue
            c = hours.setdefault(hr, {"eligible": 0, "live_scored": 0})
            c["eligible"] += int(h.get("eligible") or 0)
            c["live_scored"] += int(h.get("live_scored") or 0)
    out = []
    for hr in sorted(hours, key=lambda x: ((x - 16) % 24, x)):
        c = hours[hr]
        out.append({"hour_et": hr, "eligible": c["eligible"], "live_scored": c["live_scored"],
                    "missed": c["eligible"] - c["live_scored"]})
    return out


# ── one block of numbers ───────────────────────────────────────────────────────────────────────────────────────
def _counts(rows) -> dict:
    bull = [r for r in rows if r["total"] > 0]
    bear = [r for r in rows if r["total"] < 0]
    _, n_s, _, _ = _Panel(rows).point("long_short")
    return {"sessions": n_s, "bull_names": len(bull), "bear_names": len(bear),
            "bull_symbols": len({r["symbol"] for r in bull}), "bear_symbols": len({r["symbol"] for r in bear})}


def _block(rows, kind: str, seed: int, alpha: float) -> dict:
    """Every number of one statistic, as FRACTIONS (gross, net of each cost, CIs at 95% and at 1 − alpha, p)."""
    P = _Panel(rows)
    pre = "ls" if kind == "long_short" else "lo"
    gross, n_s, per, valid = P.point(kind)
    rt = _ROUND_TRIPS[kind]
    c10 = rt * C.bps_to_frac(VERDICT_COST_BPS)
    p_s, mov_s = _placebo(P, kind, _rng(seed, pre + "_place_s"), "session", PLACEBO_DRAWS)
    p_sp, mov_sp = _placebo(P, kind, _rng(seed, pre + "_place_sp"), "session_publisher", PLACEBO_DRAWS)
    d_sym = _boot_dist(P, kind, _rng(seed, pre + "_boot_sym"), "symbol", BOOT_DRAWS)
    d_ses = _boot_dist(P, kind, _rng(seed, pre + "_boot_sess"), "session", BOOT_DRAWS)
    lvl = 1.0 - alpha
    g_lo, g_hi = _ci(d_sym, lvl)
    gs_lo, gs_hi = _ci(d_ses, lvl)
    n_lo, n_hi = _ci(d_sym, lvl, c10)
    ns_lo, ns_hi = _ci(d_ses, lvl, c10)
    g95 = _ci(d_sym, 0.95)
    gs95 = _ci(d_ses, 0.95)
    per_v = per[valid] if gross is not None else np.zeros(0)
    cnt = _counts(rows)
    return {
        "stat": kind, "gross": gross, "net10": None if gross is None else gross - c10,
        "net": {str(b): (None if gross is None else gross - rt * C.bps_to_frac(b)) for b in COSTS_BPS},
        "ci_lo": n_lo, "ci_hi": n_hi, "ci_sess_lo": ns_lo, "ci_sess_hi": ns_hi,
        "gross_ci_lo": g_lo, "gross_ci_hi": g_hi, "gross_ci_sess_lo": gs_lo, "gross_ci_sess_hi": gs_hi,
        "gross_ci95": list(g95), "gross_ci95_sess": list(gs95),
        "placebo_p": p_s, "placebo_movable": mov_s, "placebo_pub_p": p_sp, "placebo_pub_movable": mov_sp,
        "session_hit_rate": (float((per_v > 0).mean()) if per_v.size else None),
        "n_sessions": n_s, "n_long": cnt["bull_names"], "n_short": cnt["bear_names"],
        "n_symbols_long": cnt["bull_symbols"], "n_symbols_short": cnt["bear_symbols"],
    }


def _side_stats(rows, field: str = "oc") -> dict:
    out = {}
    for side, pick, good in (("bull", lambda t: t > 0, lambda v: v > 0), ("bear", lambda t: t < 0, lambda v: v < 0)):
        vals = [r[field] for r in rows if pick(r["total"]) and _finite(r.get(field)) is not None]
        out[side] = {"n": len(vals), "mean": (float(np.mean(vals)) if vals else None),
                     "hit_rate": (float(np.mean([good(v) for v in vals])) if vals else None)}
    return out


def _quick(rows) -> dict:
    ls, n_ls = long_short(rows)
    lo, n_lo = long_only(rows)
    return {"long_short": ls, "long_short_sessions": n_ls, "long_only": lo, "long_only_sessions": n_lo,
            "names": len(rows)}


_DOC_FRAC_KEYS = (("gross", "gross_pct"), ("net10", "net10_pct"), ("ci_lo", "ci_lo_pct"), ("ci_hi", "ci_hi_pct"),
                  ("ci_sess_lo", "ci_sess_lo_pct"), ("ci_sess_hi", "ci_sess_hi_pct"),
                  ("gross_ci_lo", "gross_ci_lo_pct"), ("gross_ci_hi", "gross_ci_hi_pct"),
                  ("gross_ci_sess_lo", "gross_ci_sess_lo_pct"), ("gross_ci_sess_hi", "gross_ci_sess_hi_pct"))
_DOC_PLAIN_KEYS = ("placebo_p", "placebo_pub_p", "placebo_pub_movable", "n_sessions", "n_long", "n_short",
                   "n_symbols_long", "n_symbols_short")


def _doc_block(b: dict) -> dict:
    out: Dict[str, Any] = {"stat": b["stat"]}
    for k, kp in _DOC_FRAC_KEYS:
        out[kp] = _pct(b.get(k))
    for k in _DOC_PLAIN_KEYS:
        out[k] = _clean(b.get(k))
    return out


# ── the whole measurement ──────────────────────────────────────────────────────────────────────────────────────
def measure(labels, reactions, settle_runs, *, seed: int = SEED, now: Optional[datetime] = None) -> dict:
    labels = [d for d in (labels or ()) if isinstance(d, dict) and d.get("prompt_version") == C.NO_PROMPT_VERSION]
    now = now or datetime.now(timezone.utc)
    rows_all, info = build_rows(labels, reactions)
    S = study_sessions(rows_all)
    L = look_for(len(S))
    if L is None:
        read_rows, alpha, look_index = rows_all, ALPHA, None
        since_rows: list = []
    else:
        keep = set(S[:L])
        read_rows = [r for r in rows_all if r["session"] in keep]
        last = S[L - 1]
        since_rows = [r for r in rows_all if r["session"] > last]
        alpha, look_index = ALPHA_LOOK, LOOK_SESSIONS.index(L)
    read_sessions = sorted({r["session"] for r in read_rows})
    primary = _block(read_rows, "long_short", seed, alpha)
    lonly = _block(read_rows, "long_only", seed, alpha)
    counts = _counts(read_rows)
    verdict = "too_small" if L is None else decide(primary, counts, alpha=alpha)
    inv = L is not None and verdict == "NULL" and inverted(primary, alpha=alpha)

    rs = set(read_sessions)
    cut_rows, _ = build_rows(labels, reactions, cut_et=STUDY_CUT_ET)
    cut_rows = [r for r in cut_rows if r["session"] in rs]
    splits = {
        "live": _quick([r for r in read_rows if r["live"]]),
        "backfill": _quick([r for r in read_rows if not r["live"]]),
        "price_le_5": _quick([r for r in read_rows if r["prev_close"] is not None and r["prev_close"] <= PRICE_SPLIT_USD]),
        "price_gt_5": _quick([r for r in read_rows if r["prev_close"] is not None and r["prev_close"] > PRICE_SPLIT_USD]),
        "cut_0900": _quick(cut_rows),
        "cut_0930": _quick(read_rows),
    }
    gap_rows = [r for r in read_rows if r["gap"] is not None]
    gap = {"long_short": long_short(gap_rows, field="gap")[0], "long_only": long_only(gap_rows, field="gap")[0],
           "sides": _side_stats(gap_rows, "gap")}
    # The stamp, the models and the census sessions read the same population as the rows: the news feed, minus the
    # labels C.read_excluded drops at read time (spec 3.6) — a linked or opinion label never moves them.
    counted = [d for d in labels if C.feed_of(d) == C.NO_FEED_MASSIVE and C.read_excluded(d) is None]
    label_sessions = {_skey(d.get("session")) for d in counted} - {None}
    as_of = max(label_sessions) if label_sessions else None
    models = sorted({d.get("model") for d in counted if isinstance(d.get("model"), str)})
    doc = {
        "kind": "verdict", "written_at_iso": C.iso_z(now.timestamp()), "as_of_session": as_of,
        "prompt_version": C.NO_PROMPT_VERSION, "models": models, "verdict": verdict,
        "look_sessions": L, "look_index": look_index, "alpha": alpha,
        "ci_level_pct": int(round((1.0 - alpha) * 100)),
        "primary": _doc_block(primary), "long_only": _doc_block(lonly),
        "coverage": _clean(info["coverage"]),
        "min_required": {"sessions": NO_MIN_SESSIONS, "names": NO_MIN_NAMES, "symbols": NO_MIN_SYMBOLS},
        "seed": int(seed), "draws": {"placebo": PLACEBO_DRAWS, "boot": BOOT_DRAWS},
    }
    return _clean({
        "doc": doc, "verdict": verdict, "inverted": inv, "look_sessions": L, "alpha": alpha,
        "study_sessions": len(S), "read_sessions": len(read_sessions), "counts": counts,
        "drops": info["drops"], "coverage": info["coverage"],
        "thin_leg_sessions": len({r["session"] for r in read_rows}) - counts["sessions"],
        "primary": primary, "long_only": lonly, "sides": _side_stats(read_rows),
        "gap": gap, "splits": splits,
        "since_look": (_quick(since_rows) if L is not None else None),
        "census": census_table(settle_runs, sessions=label_sessions),
    })


# ── report ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _fp(x, dp: int = 3) -> str:
    v = _finite(x)
    if v is None:
        return "—"
    p = C.frac_to_pct(v)
    return ("%+." + str(dp) + "f%%") % p


def _fr(x, dp: int = 3) -> str:
    v = _finite(x)
    return "—" if v is None else ("%." + str(dp) + "f") % v


def _ci_txt(pair) -> str:
    if not pair or pair[0] is None or pair[1] is None:
        return "—"
    return "%s to %s" % (_fp(pair[0]), _fp(pair[1]))


def _block_md(title: str, b: dict, alpha: float) -> List[str]:
    lvl = int(round((1.0 - alpha) * 100))
    lines = ["### " + title, "",
             "| | value |", "|---|---|",
             "| sessions | %d |" % int(b.get("n_sessions") or 0),
             "| gross (a session) | %s |" % _fp(b.get("gross"))]
    for bps, v in (b.get("net") or {}).items():
        lines.append("| net of %s bps | %s |" % (bps, _fp(v)))
    lines += [
        "| session hit rate (> 0) | %s |" % _fr(b.get("session_hit_rate")),
        "| 95%% CI gross, symbol-clustered (descriptive) | %s |" % _ci_txt(b.get("gross_ci95")),
        "| 95%% CI gross, session-clustered (descriptive) | %s |" % _ci_txt(b.get("gross_ci95_sess")),
        "| %d%% CI gross, symbol / session | %s · %s |" % (lvl, _ci_txt((b.get("gross_ci_lo"), b.get("gross_ci_hi"))),
                                                         _ci_txt((b.get("gross_ci_sess_lo"), b.get("gross_ci_sess_hi")))),
        "| %d%% CI net of %d bps, symbol / session | %s · %s |" % (
            lvl, VERDICT_COST_BPS, _ci_txt((b.get("ci_lo"), b.get("ci_hi"))),
            _ci_txt((b.get("ci_sess_lo"), b.get("ci_sess_hi")))),
        "| placebo p, within session (movable) | %s (%s) |" % (_fr(b.get("placebo_p")), _fr(b.get("placebo_movable"), 2)),
        "| placebo p, within session × publisher (movable) | %s (%s) |" % (
            _fr(b.get("placebo_pub_p")), _fr(b.get("placebo_pub_movable"), 2)),
        ""]
    return lines


def _quick_md(name: str, q: Optional[dict]) -> str:
    if not q:
        return "| %s | — | — | — | — |" % name
    return "| %s | %d | %s (%d) | %s (%d) | |" % (name, int(q.get("names") or 0), _fp(q.get("long_short")),
                                                 int(q.get("long_short_sessions") or 0), _fp(q.get("long_only")),
                                                 int(q.get("long_only_sessions") or 0))


def report_md(result: dict) -> str:
    doc = result.get("doc") or {}
    alpha = float(result.get("alpha") or ALPHA)
    L = result.get("look_sessions")
    verdict = result.get("verdict")
    look_txt = ("look %d of %d at %d sessions (alpha %.3f a look, %d%% CIs)"
                % ((doc.get("look_index") or 0) + 1, NO_LOOKS, L, alpha, doc.get("ci_level_pct") or 0)
                if L is not None else "before the first look (%d sessions) — descriptive only, no inference"
                % LOOK_SESSIONS[0])
    c = result.get("counts") or {}
    cov = result.get("coverage") or {}
    out = ["# 🌙 Overnight news label — measurement (Lopez-Lira & Tang prompt, %s)" % C.NO_PROMPT_VERSION, "",
           "UNMEASURED until a look reads a verdict. Display only: nothing here gates, pushes, sorts or sizes.", "",
           POPULATION_LINE, "",
           "- As-of session: %s" % (doc.get("as_of_session") or "—"),
           "- The look: %s" % look_txt,
           "- Study sessions (both legs >= %d names): %d · read: %d · thin-leg sessions skipped: %d"
           % (MIN_LEG_NAMES, int(result.get("study_sessions") or 0), int(result.get("read_sessions") or 0),
              int(result.get("thin_leg_sessions") or 0)),
           "- Name-sessions: bullish %d (%d symbols) · bearish %d (%d symbols)"
           % (int(c.get("bull_names") or 0), int(c.get("bull_symbols") or 0), int(c.get("bear_names") or 0),
              int(c.get("bear_symbols") or 0)),
           "- Floors: %d sessions · %d name-sessions a side · %d symbols a side"
           % (NO_MIN_SESSIONS, NO_MIN_NAMES, NO_MIN_SYMBOLS),
           "- Models: %s" % (", ".join(doc.get("models") or []) or "—"),
           "", "## Verdict: **%s**%s" % (verdict, " — inverted (both CIs below 0, both p under alpha)"
                                         if result.get("inverted") else ""), ""]
    vv = C.verdict_view(doc)
    if vv and vv.get("line"):
        out += ["> " + str(vv["line"]), ""]
    out += ["## Coverage per side", "", "| side | name-sessions | final | no bars | unsettled |", "|---|---|---|---|---|"]
    for side in ("bull", "bear"):
        s = cov.get(side) or {}
        out.append("| %s | %d | %d | %d | %d |" % (side, int(s.get("name_sessions") or 0), int(s.get("final") or 0),
                                                 int(s.get("no_bars") or 0), int(s.get("unsettled") or 0)))
    d = result.get("drops") or {}
    out += ["", "Dropped: before the model guard %d · unsettled %d · no bars %d"
            % (int(d.get("before_guard") or 0), int(d.get("unsettled") or 0), int(d.get("no_bars") or 0)), ""]
    sides = result.get("sides") or {}
    out += ["## Open→close per side (mean with hit rate)", "", "| side | n | mean | hit rate |", "|---|---|---|---|"]
    for side in ("bull", "bear"):
        s = sides.get(side) or {}
        out.append("| %s | %d | %s | %s |" % (side, int(s.get("n") or 0), _fp(s.get("mean")), _fr(s.get("hit_rate"))))
    out.append("")
    out += ["## Open→close statistics", ""]
    out += _block_md("Long-short (drives the verdict; net pays 2 round trips)", result.get("primary") or {}, alpha)
    out += _block_md("Long-only (bullish vs all news names; net pays 1 round trip)", result.get("long_only") or {}, alpha)
    g = result.get("gap") or {}
    gs = g.get("sides") or {}
    out += ["## Gap (prior close → open) — NON-TRADABLE", "",
            "The move before the open cannot be bought at the prior close; reported as a record only.", "",
            "- long-short %s · long-only %s" % (_fp(g.get("long_short")), _fp(g.get("long_only"))),
            "- bullish mean %s (hit %s) · bearish mean %s (hit %s)" % (
                _fp((gs.get("bull") or {}).get("mean")), _fr((gs.get("bull") or {}).get("hit_rate")),
                _fp((gs.get("bear") or {}).get("mean")), _fr((gs.get("bear") or {}).get("hit_rate"))), ""]
    sp = result.get("splits") or {}
    out += ["## Splits (reported only, no separate verdict)", "",
            "| split | names | long-short (sessions) | long-only (sessions) | |", "|---|---|---|---|---|",
            _quick_md("live (all labels scored before the open)", sp.get("live")),
            _quick_md("backfill", sp.get("backfill")),
            _quick_md("prior close <= $%.0f" % PRICE_SPLIT_USD, sp.get("price_le_5")),
            _quick_md("prior close > $%.0f" % PRICE_SPLIT_USD, sp.get("price_gt_5")),
            _quick_md("09:00 cut (the paper)", sp.get("cut_0900")),
            _quick_md("09:30 (built)", sp.get("cut_0930")), ""]
    out += ["## Live coverage by publish hour (earliest settle census per session)", "",
            "| hour ET | eligible | scored before the open | missed |", "|---|---|---|---|"]
    cen = result.get("census") or []
    for h in cen:
        out.append("| %02d | %d | %d | %d |" % (h["hour_et"], h["eligible"], h["live_scored"], h["missed"]))
    if not cen:
        out.append("| — | 0 | 0 | 0 |")
    out.append("")
    if L is not None:
        out += ["## Since the look — descriptive, no verdict", "", "| block | names | long-short (sessions) | "
                "long-only (sessions) | |", "|---|---|---|---|---|", _quick_md("after the look", result.get("since_look")), ""]
    out += ["## Sample size", "",
            "t ≈ Sharpe × √years. At the paper's 2024 size (Sharpe 1.22) t ≈ 2 needs ~677 sessions (~2.7 years); "
            "the long leg alone (Sharpe 0.78) ~1,650 (~6.6 years). Looks: %s sessions, alpha %.2f split to %.3f a look."
            % (", ".join(str(x) for x in LOOK_SESSIONS), ALPHA, ALPHA_LOOK), "",
            "Seed %d · placebo draws %d · bootstrap draws %d." % (int(doc.get("seed") or SEED), PLACEBO_DRAWS,
                                                                  BOOT_DRAWS), ""]
    return "\n".join(out)


# ── CLI ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _write(verdicts, doc: dict) -> dict:
    L = doc.get("look_sessions")
    if L is not None:
        prior = verdicts.find_one({"kind": "verdict", "prompt_version": doc["prompt_version"], "look_sessions": L})
        if prior is not None:
            return {"written": False, "reason": "look_already_written"}
    verdicts.insert_one(dict(doc))
    return {"written": True, "reason": None}


def main(argv=None, *, stdout=None, labels=None, reactions=None, runs=None, verdicts=None,
         now: Optional[datetime] = None) -> int:
    out = stdout or sys.stdout
    ap = argparse.ArgumentParser(prog="python -m studies.news_overnight_measure")
    ap.add_argument("--out", help="markdown report path")
    ap.add_argument("--json", dest="json_path", help="full result as JSON")
    ap.add_argument("--write", action="store_true", help="write one news_overnight_verdicts doc (once per look)")
    ap.add_argument("--seed", type=int, default=SEED)
    try:
        a = ap.parse_args(list(argv) if argv is not None else None)
    except SystemExit:
        out.write(json.dumps({"ok": False, "reason": "bad_args"}) + "\n")
        return 2
    labels = labels if labels is not None else C.coll(C.LABELS)
    reactions = reactions if reactions is not None else C.coll(C.REACTIONS)
    runs = runs if runs is not None else C.coll(C.RUNS)
    if a.write and verdicts is None:
        verdicts = C.coll(C.VERDICTS)
    if labels is None or reactions is None or runs is None or (a.write and verdicts is None):
        out.write(json.dumps({"ok": False, "reason": "store_down"}) + "\n")
        return 3
    res = measure(list(labels.find({"prompt_version": C.NO_PROMPT_VERSION})), list(reactions.find({})),
                  list(runs.find({"kind": "settle"})), seed=a.seed, now=now)
    line: Dict[str, Any] = {"ok": True, "verdict": res["verdict"], "look_sessions": res["look_sessions"],
                            "study_sessions": res["study_sessions"]}
    if a.write:
        line.update(_write(verdicts, res["doc"]))
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(report_md(res))
        line["out"] = a.out
    if a.json_path:
        with open(a.json_path, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(res, sort_keys=True, allow_nan=False, ensure_ascii=False))
        line["json"] = a.json_path
    out.write(json.dumps(_clean(line), sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":                                       # pragma: no cover
    sys.exit(main())
