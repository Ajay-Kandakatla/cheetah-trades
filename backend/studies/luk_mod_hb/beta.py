"""Beta as the app counts it (`sepa/beta.py:40-86`), one value per bar, and the top share of a session (`high_beta_tab.py:448-466`).
Pure: arrays in, arrays out. A value at bar k reads bars <= k. Unrated is NaN, never 0.
"""
from __future__ import annotations

import math

import numpy as np

from .const import BETA_DP, LOOKBACK


def log_returns(q, c, n) -> np.ndarray:
    """One number per session: ln of the name's close over its own close one bar earlier, at the session of the later bar."""
    q, c = np.asarray(q, dtype=np.int64), np.asarray(c, dtype=np.float64)
    out = np.full(n, np.nan)
    if q.size > 1:
        with np.errstate(all="ignore"):
            out[q[1:]] = np.log(c[1:] / c[:-1])
    out[~np.isfinite(out)] = np.nan
    return out


def _sums(x) -> np.ndarray:
    s = np.concatenate([[0.0], np.cumsum(x)])
    return s[LOOKBACK:] - s[:-LOOKBACK]


def run_beta(q, c, bench) -> np.ndarray:
    """One value per bar of ONE clean run: cov / var over the last LOOKBACK bars that have a return of the name and of the
    benchmark, rounded before any cut. Fewer pairs, or a benchmark that did not move, is NaN."""
    q = np.asarray(q, dtype=np.int64)
    mine, theirs = log_returns(q, c, bench.size)[q], bench[q]
    both = np.isfinite(mine) & np.isfinite(theirs)
    out, x, y = np.full(q.size, np.nan), mine[both], theirs[both]
    if x.size < LOOKBACK:
        return out
    sx, sy, sxy, syy = _sums(x), _sums(y), _sums(x * y), _sums(y * y)
    with np.errstate(all="ignore"):
        var = syy - sy * sy / LOOKBACK
        raw = np.where(var > 0, (sxy - sx * sy / LOOKBACK) / var, np.nan)
    value = np.array([round(b, BETA_DP) if math.isfinite(b) else math.nan for b in raw.tolist()])
    last = np.cumsum(both) - LOOKBACK                                 # the window that ends at the last pair at or before the bar
    out[last >= 0] = value[last[last >= 0]]
    return out


def top_share(beta, day_at, pct) -> tuple:
    """(bool mask, cut per session): the ceil(n × pct / 100) highest of the n rated rows of each session, ties at the cut in. A
    NaN is never in and never counted; a session with no rated row has no cut."""
    beta = np.asarray(beta, dtype=np.float64)
    inside, cut = np.zeros(beta.size, dtype=bool), np.full(len(day_at) - 1, np.nan)
    for t in range(cut.size):
        a, z = int(day_at[t]), int(day_at[t + 1])
        x = beta[a:z]
        known = x[np.isfinite(x)]
        if not known.size:
            continue
        k = max(1, math.ceil(known.size * pct / 100.0))
        cut[t] = np.sort(known)[known.size - k]
        with np.errstate(invalid="ignore"):
            inside[a:z] = x >= cut[t]
    return inside, cut
