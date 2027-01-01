"""The tables of one hold and side, over the three stop lines (prereg §4-§6, §10-§12). The arithmetic (bootstrap, thinning, P2, date
shift, trimmed mean, levels) is yesterday's `studies.st_cross.stats`, called, not copied. No word is decided here.
"""
from __future__ import annotations

import copy

import numpy as np

from studies.st_cross import stats as S

from . import const as K
from . import controls as C

CLUSTERINGS = S.CLUSTERINGS
bonferroni_level, mde, subset, difference, date_shift, robust_rows, placebo_p2 = (
    S.bonferroni_level, S.mde, S.subset, S.difference, S.date_shift, S.robust_rows, S.placebo_p2)


class Context(S.Context):
    """Yesterday's context with one (hold, side) loaded at a time, so that only three outcome tables are in memory. What
    `out[h]` means to the functions of `st_cross.stats` is the table of the line this context stands on."""

    def __init__(self, bk, sig, ctrl, cuts, *, draws, sets, seed):
        super().__init__(bk, sig, ctrl, {}, cuts, {}, draws=draws, sets=sets, seed=seed)
        self.h = self.side = self.line = None
        self.tables = {}

    def load(self, h, side, tables):
        """`tables` = outcomes.of_pool for (h, side); what was loaded before is let go."""
        self.h, self.side, self.tables = h, side, tables
        self.out, self._p2, self.line = {}, {}, None

    def on(self, line):
        """The same context standing on one line."""
        cx = copy.copy(self)
        cx.line, cx.out, cx._p2 = line, {self.h: self.tables[line]}, {}
        return cx


def trades(cx: Context, rows, ctrl, gone=False) -> dict:
    """`st_cross.stats.trades` on this line, plus what a stop adds. A stopped-out trade keeps its name occupied for the whole
    hold, as before, so the three lines are thinned by the same rule."""
    rows, ctrl = np.asarray(rows, dtype=np.int64), np.asarray(ctrl, dtype=np.int64)
    got, o = S.trades(cx, rows, ctrl, cx.h, gone), cx.out[cx.h]
    j = cx.pool["t"][rows].astype(np.int64) + 1
    for half, T in got.items():
        mine = rows[j < cx.bk.split if half == "earlier" else j >= cx.bk.split]
        T["no_stop"] = int(o["no_stop"][mine].sum())
        T["no_entry"] -= T["no_stop"]
        r, c = T["row"], T["ctrl"]
        for k in ("stopped", "spike", "held"):
            T[k] = o[k][r]
        for k in ("risk", "dist_a"):
            T[k] = o[k][r].astype(np.float64)
        T["R"] = T["AN"] / T["risk"]
        good = c >= 0
        T["ctrl_stopped"] = np.where(good.any(axis=1), np.where(good, o["stopped"][np.where(good, c, 0)], False).sum(axis=1)
                                     / np.maximum(good.sum(axis=1), 1), np.nan)
    return got


def stat_block(cx, T, level) -> dict:
    """`st_cross.stats.stat_block` plus the stop's own numbers. R and the stopped-out shares are printed, never compared (C2)."""
    b = S.stat_block(cx, T, level)
    b["no_stop"] = T["no_stop"]
    if not b["trades"]:
        return b
    b["R"] = cx.boot([T["R"]], T["j"], K.CI_PCT)[0]                    # by date, no word
    b.update({**win_loss(T["R"]), "stopped_rate": float(T["stopped"].mean()), "ctrl_stopped_rate": S._mean(T["ctrl_stopped"]),
              "spike_stops": int(T["spike"].sum()), "r_median": float(np.median(T["R"])),
              "risk_median": float(np.median(T["risk"])), "cost_mean": S._mean(T["gross"] - T["AN"]),
              "held_mean": S._mean(T["held"]), "xn_median": middle(T["XN"]),
              "stop_gap": C.stop_gap(cx.out[cx.h]["dist_a"], T["row"], T["ctrl"])})
    return b


def win_loss(r) -> dict:
    """The share of trades with a net R above zero, the mean R of each side, and the average win that share needs to break even
    when a loss is 1R, before costs (§11: 20% needs over 4R)."""
    r = np.asarray(r, dtype=float)
    up, n = r > 0, r.size
    share = float(up.mean()) if n else None
    return {"win_share": share, "win_r": S._mean(r[up]), "loss_r": S._mean(r[~up]), "r_mean": S._mean(r),
            "needs_r": (1.0 - share) / share if share else None}


def middle(x):
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    return float(np.median(x)) if x.size else None


def beside(cx, T) -> dict:
    """A line printed beside the word, 95% by date, no word of its own."""
    hit = np.isfinite(T["XN"])
    xn, xg = cx.boot([T["XN"][hit], T["XG"][hit]], T["j"][hit], K.CI_PCT)
    n = int(T["j"].size)
    return {"trades": n, "matched": int(hit.sum()), "flagged": T["flagged"], "XN": xn, "XG": xg, "net_mean": S._mean(T["AN"]),
            "gross_mean": S._mean(T["gross"]), "net_median": middle(T["AN"]), "stopped_rate": float(T["stopped"].mean()) if n else None,
            "ctrl_stopped_rate": S._mean(T["ctrl_stopped"]), **win_loss(T["R"]), "r_median": middle(T["R"]),
            "stress_mean": S._mean(T["stress"]), "stop_gap": C.stop_gap(cx.out[cx.h]["dist_a"], T["row"], T["ctrl"])}


# ── year by year (§11) ──────────────────────────────────────────────────────────────────────────────────────────
def joined(tables) -> dict:
    """The trades of both halves in one table. Each half was thinned on its own, so the years add up to the cells."""
    a, b = tables["earlier"], tables["later"]
    return {k: np.concatenate([v, b[k]]) for k, v in a.items() if isinstance(v, np.ndarray)}


def year_row(cx, T, year, worst=None) -> dict:
    """One entry year of one arm on the line `cx` stands on, no word. `worst` = the same trades on `stop_low`, for a primary arm
    on the `stop` line."""
    at = cx.year_of[T["j"]] == year
    r, hit = T["R"][at], at & np.isfinite(T["XN"])
    n, split = int(at.sum()), cx.bk.split
    down = np.maximum(-T["mae"][at], 0.0)
    down = down[np.isfinite(down)]
    down_r = np.maximum(-T["mae"][at] / T["risk"][at], 0.0)
    down_r = down_r[np.isfinite(down_r)]
    q = lambda x, p: float(np.percentile(x, p)) if x.size else None                              # noqa: E731
    first, last = (int(f(np.flatnonzero(cx.year_of == year))) if (cx.year_of == year).any() else -1 for f in (min, max))
    out = {"year": year, "trades": n, "matched": int(hit.sum()), **win_loss(r), "stopped_rate": S._mean(T["stopped"][at]),
           "learned_here": "no" if first >= split else ("yes" if last < split else "in part"),
           "R": cx.boot([r], T["j"][at], K.CI_PCT)[0], "XN": cx.boot([T["XN"][hit]], T["j"][hit], K.CI_PCT)[0],
           "net_mean": S._mean(T["AN"][at]), "down_pct": [q(down, 50), q(down, 90)], "down_r": [q(down_r, 50), q(down_r, 90)]}
    if worst is not None:
        both = at & np.isfinite(worst["XN"])
        out.update({"stress_net": S._mean(T["stress"][at]), "stress_r": S._mean(T["stress"][at] / T["risk"][at]),
                    "worst_net": S._mean(worst["AN"][at]), "worst_r": S._mean(worst["R"][at]), "worst_xn": S._mean(worst["XN"][both])})
    return out
