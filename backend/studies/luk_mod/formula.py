"""LUK-MODIFIED: the merge, the turn and the stop level on completed bars (prereg 2026-12-31 §2, §3, §10, §11). Pure: no file, no
price source, no outcome. Arrays in, arrays out, so the study and a later view can share it.

Bars are daily bars of ONE name, oldest first, on ONE split basis, cut to one clean run (`short_term_cross.engine`). Every
value at bar t reads bars <= t. A state is YES, NO or UNKNOWN; a fresh signal is YES on t after a known NO on t - 1.
"""
from __future__ import annotations

import numpy as np

from short_term_cross import engine as E
from short_term_cross import vendor as V

FAST, SLOW, TREND = V.EMA_READ_SPANS                                  # 9, 21, 50
ZONE_PCT = 1.0                                                        # Ajay via Dot 2026-12-31: "normalized gap <=1%"
BACK = 5                                                              # his: "narrowing versus 5 bars earlier"; also the E50 slope
WINDOW = 5                                                            # his: "the most recent 5 completed bars"
TURN, CONFIRM = 1, 3                                                  # his: 1-bar slopes, 3-bar slopes
ATR_BARS = 14                                                         # supply_demand/zone_store.py:92 ATR_PERIOD
STOP_BARS = 5                                                         # analyst choice (prereg §4, §9): he gave no stop
DWELL_MIN = 3                                                         # §9; his for the ND arms: "at least 3 of last 5 bars" (§11)
EXPIRED_PCT = 2.0                                                     # §10 state walk: "expired (g > 2 …)"
VOL_NOW, VOL_BEFORE = V.LIGHT_VOL_WINDOW, V.AVG_VOL_WINDOW            # §10 C12: 3 bars over the 50 that end before them
RUN_BARS, RUN_SKIP = 63, 10                                           # §3: "the 63-session return to t − 10"
RUNNER_UP, RUNNER_LOW, RUNNER_SPAN = 1.30, 63, 189                    # §11, his: 30% over a 63-session low, in the last 189 sessions
MIN_BARS = 252                                                        # §1: his "1Y daily candles"

YES, NO, UNKNOWN = 1, 0, -1
SIGNALS = ("S_bull_conf", "S_bull_early", "S_bear_conf", "S_bear_early", "S_watch", "N_bull_conf", "N_bear_conf", "D_bull_conf",
           "D_bear_conf", "W_bull_conf", "W_bear_conf", "ND_bull_conf", "ND_bull_early", "ND_bear_conf", "ND_bear_early", "ND_watch",
           "PT_bull_conf", "PT_bear_conf", "R_bull", "R_bear", "x921")


# ── small tools ─────────────────────────────────────────────────────────────────────────────────────────────────
def lag(x, n) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    out = np.full(x.size, np.nan)
    if x.size > n:
        out[n:] = x[:-n]
    return out


def _windows(x, n):
    return np.lib.stride_tricks.sliding_window_view(x, n)


def roll(x, n, how) -> np.ndarray:
    """`how` ("mean", "min", "max") of the n values that end at t; unknown when one of them is."""
    x = np.asarray(x, dtype=np.float64)
    out = np.full(x.size, np.nan)
    if x.size >= n:
        out[n - 1:] = getattr(_windows(x, n), how)(axis=1)
    return out


def state(cond, *reads) -> np.ndarray:
    """YES / NO where every value in `reads` is known, else UNKNOWN."""
    known = np.logical_and.reduce([np.isfinite(r) for r in reads])
    return np.where(known, np.asarray(cond).astype(np.int8), UNKNOWN).astype(np.int8)


def both(*states) -> np.ndarray:
    """All YES; UNKNOWN when one is unknown, even if another is already NO."""
    a = np.stack(states)
    return np.where((a == UNKNOWN).any(axis=0), UNKNOWN, a.min(axis=0)).astype(np.int8)


def opposite(s) -> np.ndarray:
    return np.where(s == UNKNOWN, UNKNOWN, 1 - s).astype(np.int8)


def count5(s) -> np.ndarray:
    """How many of the bars t − 4 … t are YES, as floats; unknown when one of them is."""
    return roll(np.where(s == UNKNOWN, np.nan, s), WINDOW, "sum")


def before(s, n=1) -> np.ndarray:
    """The state n bars ago; UNKNOWN before the first bar."""
    out = np.full(s.size, UNKNOWN, dtype=np.int8)
    if s.size > n:
        out[n:] = s[:-n]
    return out


def fresh(s) -> np.ndarray:
    """True on the first bar of a YES stretch: YES now, a known NO on the bar before."""
    return (s == YES) & (before(s) == NO)


# ── the lines ───────────────────────────────────────────────────────────────────────────────────────────────────
def ema(c, span) -> np.ndarray:
    return np.array([np.nan if v is None else v for v in V.ema_series(c, span)], dtype=np.float64)


def true_range(h, l, c) -> np.ndarray:                                                          # noqa: E741
    """max(H − L, |H − C₋₁|, |L − C₋₁|); the first bar has H − L only. A missing high or low is unknown."""
    h, l = np.asarray(h, dtype=np.float64), np.asarray(l, dtype=np.float64)                     # noqa: E741
    out = h - l
    if out.size > 1:
        pc = np.asarray(c, dtype=np.float64)[:-1]
        out[1:] = np.maximum(out[1:], np.maximum(np.abs(h[1:] - pc), np.abs(l[1:] - pc)))
    return out


def slope(e, n) -> np.ndarray:
    return np.asarray(e, dtype=np.float64) / lag(e, n) - 1.0


def lines(h, l, c) -> dict:                                                                     # noqa: E741
    """Every quantity of prereg §2, one array each. `c` must be known and positive on every bar (a clean run)."""
    c = np.asarray(c, dtype=np.float64)
    if c.size and not (np.isfinite(c) & (c > 0)).all():
        raise ValueError("a clean run has a close on every bar")
    if not c.size == len(h) == len(l):
        raise ValueError("bars differ in length")
    e9, e21, e50 = (ema(c, n) for n in (FAST, SLOW, TREND))
    atr = roll(true_range(h, l, c), ATR_BARS, "mean")
    apart = np.abs(e9 - e21)
    with np.errstate(all="ignore"):
        ranges = np.where(atr > 0, apart / atr, np.nan)
    return {"c": c, "e9": e9, "e21": e21, "e50": e50, "atr": atr, "g": 100.0 * apart / c, "G": ranges,
            "low5": roll(l, STOP_BARS, "min"), "high5": roll(h, STOP_BARS, "max"),
            **{f"s{n}_{k}": slope(e, n) for n in (TURN, CONFIRM, BACK) for k, e in (("9", e9), ("21", e21))}}


def states(x, tau=None) -> dict:
    """Every zone, direction and arm condition at each bar. `tau` = the gap limit in ranges; None leaves the N arms unknown."""
    c, e9, e21, e50, g, G = (x[k] for k in ("c", "e9", "e21", "e50", "g", "G"))
    a1, b1, a3, b3 = x["s1_9"], x["s1_21"], x["s3_9"], x["s3_21"]
    with np.errstate(invalid="ignore"):
        out = {
            "tight": state(g <= ZONE_PCT, g),
            "narrow": state(g < lag(g, BACK), g, lag(g, BACK)),
            "up": state((c > np.maximum(e9, e21)) & (a1 > 0) & (b1 > 0), e9, e21, a1, b1),
            "down": state((c < np.minimum(e9, e21)) & (a1 < 0) & (b1 < 0), e9, e21, a1, b1),
            "up_slopes": state((a3 > 0) & (b3 > 0), a3, b3),
            "down_slopes": state((a3 < 0) & (b3 < 0), a3, b3),
            "trend_bull": state((e50 > lag(e50, BACK)) & (c > e50), e50, lag(e50, BACK)),
            "trend_bear": state((e50 < lag(e50, BACK)) & (c < e50), e50, lag(e50, BACK)),
            "fast_over": state(e9 > e21, e9, e21),
            "fast_under": state(e9 < e21, e9, e21),
            "under_both": state(c < np.minimum(e9, e21), e9, e21),
            "over_both": state(c > np.maximum(e9, e21), e9, e21),
            "wide": state(g > EXPIRED_PCT, g),
            "x_up": state((e9 > e21) & (lag(e9, 1) <= lag(e21, 1)), e9, e21, lag(e9, 1), lag(e21, 1)),
        }
        blank = np.full(c.size, UNKNOWN, dtype=np.int8)
        tight_n = blank if tau is None else state(G <= tau, G)
        zone_n = blank if tau is None else state((G <= tau) & (G < lag(G, BACK)), G, lag(G, BACK))
    out["zone"] = both(out["tight"], out["narrow"])
    out["zone_n"] = zone_n
    out["up3"], out["down3"] = both(out["up"], out["up_slopes"]), both(out["down"], out["down_slopes"])
    dwell, seen = count5(out["tight"]), count5(out["zone"])           # C12: the dwell counts the gap alone
    out["dwell"] = dwell
    lasted, lately = state(dwell >= DWELL_MIN, dwell), state(seen >= 1, seen)
    z = out["zone"]
    out["dwell_n"] = dwell_n = count5(tight_n)
    stays = state(dwell_n >= DWELL_MIN, dwell_n)                      # §11: a merge that lasts (ND) or lines passing through (PT)
    nd, pt = both(zone_n, stays), both(zone_n, opposite(stays))
    calm = both(opposite(out["up"]), opposite(out["down"]))
    out.update({
        "S_bull_conf": both(z, out["up3"]), "S_bull_early": both(z, out["up"]),
        "S_bear_conf": both(z, out["down3"]), "S_bear_early": both(z, out["down"]),
        "S_watch": both(z, calm),
        "ND_bull_conf": both(nd, out["up3"]), "ND_bull_early": both(nd, out["up"]),
        "ND_bear_conf": both(nd, out["down3"]), "ND_bear_early": both(nd, out["down"]), "ND_watch": both(nd, calm),
        "PT_bull_conf": both(pt, out["up3"]), "PT_bear_conf": both(pt, out["down3"]),
        "N_bull_conf": both(zone_n, out["up3"]), "N_bear_conf": both(zone_n, out["down3"]),
        "D_bull_conf": both(z, lasted, out["up3"]), "D_bear_conf": both(z, lasted, out["down3"]),
        "W_bull_conf": both(lately, out["up3"]), "W_bear_conf": both(lately, out["down3"]),
        "R_bull": out["up3"], "R_bear": out["down3"],
        "x921": out["x_up"],
    })
    return out


def signals(st) -> dict:
    """{arm: True on its fresh bars} (prereg §3). The plain cross is an event by itself."""
    return {k: (st[k] == YES) if k == "x921" else fresh(st[k]) for k in SIGNALS}


# ── what is read beside a signal (Family B, side rows, walk) ────────────────────────────────────────────────────
def volume_recovery(v) -> np.ndarray:
    """Mean volume of t − 2 … t over the mean of the 50 bars that end at t − 3 (C12)."""
    v = np.asarray(v, dtype=np.float64)
    base = lag(roll(v, VOL_BEFORE, "mean"), VOL_NOW)
    with np.errstate(all="ignore"):
        return np.where(base > 0, roll(v, VOL_NOW, "mean") / base, np.nan)


def run_before(c) -> np.ndarray:
    """Percent return of the RUN_BARS bars that end at t − RUN_SKIP."""
    return 100.0 * (lag(c, RUN_SKIP) / lag(c, RUN_SKIP + RUN_BARS) - 1.0)


def speed(x) -> np.ndarray:
    """|one-bar slope of the EMA9|, percent: how fast the lines cross through each other."""
    return 100.0 * np.abs(x["s1_9"])


def former_runner(h, l) -> np.ndarray:                                                          # noqa: E741
    """§11, his definition: some bar u of the RUNNER_SPAN bars that end at t has a high at least 30% over the lowest low of the
    RUNNER_LOW bars before u. One known such bar is enough; with none, an unknown bar leaves it unknown."""
    low = lag(roll(l, RUNNER_LOW, "min"), 1)
    with np.errstate(invalid="ignore"):
        ran = state(np.asarray(h, dtype=np.float64) >= RUNNER_UP * low, h, low)
    hits, blanks = (roll((ran == k).astype(float), RUNNER_SPAN, "sum") for k in (YES, UNKNOWN))
    return np.where(hits > 0, YES, np.where(blanks == 0, NO, UNKNOWN)).astype(np.int8)


def quiet(st) -> np.ndarray:
    """True when none of the WINDOW bars before t was up or down (C9); an unknown bar is not quiet."""
    calm = both(opposite(st["up"]), opposite(st["down"]))
    return count5(before(calm)) == WINDOW


def invalid(st, side) -> np.ndarray:
    """A bull state ends on a close under both lines, a bear state on a close over both."""
    return (st["under_both"] if side > 0 else st["over_both"]) == YES


def min_bars_ok(n_bars) -> np.ndarray:
    """True on the bars with at least MIN_BARS bars before them in the run."""
    return np.arange(n_bars) >= MIN_BARS


assert (FAST, SLOW) == (E.CROSS_FAST, E.CROSS_SLOW_ALT)               # the plain cross and the merge are the same two lines
