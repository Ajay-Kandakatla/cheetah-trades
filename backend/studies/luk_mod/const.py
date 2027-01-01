"""Every number the LUK-MODIFIED study uses (prereg.md, §12 over §11 over §10 over §1-§9). The numbers of the signal itself live in formula.py.

Everything prereg §1, §2, §4, §5, §6 leaves unchanged comes from `studies.st_cross.const` and `short_term_cross.vendor` by name.
Cut points are never here: the `size` stage writes them to cutpoints.json.
"""
from __future__ import annotations

from typing import NamedTuple, Optional

from short_term_cross import vendor as V
from studies.st_cross import const as B

from . import formula as F

STUDY = "2026-12-31_luk_modified"
CONTAINER = "lukmod-study"
SEED = 20261231

HORIZONS = B.HORIZONS
SPAN_START, SPLIT_ENTRY, LAST_ENTRY = B.SPAN_START, B.SPLIT_ENTRY, B.LAST_ENTRY
CI_PCT = B.CI_PCT
RULES = B.RULES
SMOKE_STRIDE = B.SMOKE_STRIDE
TOP_THIRD = B.TERCILES[1]
LONG, SHORT = 1, -1
SIDE_NAME = {LONG: "long", SHORT: "short"}


class Arm(NamedTuple):
    """One arm of the report: the signal list it reads, the side it trades, and which state the robust row `above` asks of a
    control (C3): the EMA9 over the EMA21 for bull arms, under it for bear arms, none for the watch arms."""
    key: str
    sig: str
    side: int
    above: Optional[str]


def _arm(sig):
    bear = "bear" in sig
    return Arm(sig, sig, SHORT if bear else LONG, "bear" if bear else "bull")


ARMS = (_arm("S_bull_conf"), _arm("S_bull_early"), _arm("S_bear_conf"), _arm("S_bear_early"),
        Arm("S_watch_long", "S_watch", LONG, None), Arm("S_watch_short", "S_watch", SHORT, None),
        _arm("ND_bull_conf"), _arm("ND_bull_early"), _arm("ND_bear_conf"), _arm("ND_bear_early"),
        Arm("ND_watch_long", "ND_watch", LONG, None), Arm("ND_watch_short", "ND_watch", SHORT, None),
        *(_arm(s) for s in ("PT_bull_conf", "PT_bear_conf", "N_bull_conf", "N_bear_conf", "D_bull_conf", "D_bear_conf", "W_bull_conf",
                            "W_bear_conf", "R_bull", "R_bear", "x921")))
ARM = {a.key: a for a in ARMS}
PRIMARIES = (("S_bull_conf", 10), ("ND_bull_conf", 10))               # §11: two primary tests
LEVEL_PRIMARY = 97.5                                                  # §11: each at 97.5%

# ── stops (§4, C2) ──────────────────────────────────────────────────────────────────────────────────────────────
LINES = ("stop", "hold", "stop_same")
WORD_LINE = "stop_same"                                               # §12: every word is read with equal stops
OWN_LINE = "stop"                                                     # §12: the 5-bar stop, a description with no word
BIAS = "biased upward against the placebo by about +0.16% on random prices"               # §12, printed beside every cell
WORST_LINE = "stop_low"                                               # §11: a stress row, read for the primary cells only
MIN_STOP_USD = 0.01                                                   # §4: "a distance under one cent" is no trade
STOP_K_FROM = {"long": "S_bull_conf", "short": "S_bear_conf"}
SPIKE_LOW, SPIKE_HIGH = 0.80, 1.25                                    # critique C18: a low 20% under / a high 25% over the body; counted only

# ── the cells ───────────────────────────────────────────────────────────────────────────────────────────────────
CUT_ARMS = ("S_bull_conf", "S_bear_conf")                             # C12: the top thirds are taken over these two
SIDE_ARMS = CUT_ARMS + ("ND_bull_conf", "ND_bear_conf")               # the primary arms and their bear mirrors
YEAR_ARMS = SIDE_ARMS + ("PT_bull_conf", "PT_bear_conf")              # §11
YEARS, YEAR_H = tuple(range(2017, 2027)), 10                          # §11
CHART_CASES = 30                                                      # §11: 30 lowest, 30 highest, 30 random
CONF_ARMS = tuple(a.key for a in ARMS if a.key.endswith("_conf"))
WATCH_ARMS = ("S_watch_long", "S_watch_short")                        # C9 names S_watch only
FB_SPLIT = (("zone", "R_bull"), ("zone", "R_bear"), ("e50", "S_bull_conf"), ("e50", "S_bear_conf"), ("rs_qqq", "S_bull_conf"),
            ("vol_recovery", "S_bull_conf"), ("run_first", "S_bull_conf"), ("run_first", "S_bear_conf"),
            ("cross_through", "S_bull_conf"), ("cross_through", "S_bear_conf"), ("runner", "S_bull_conf"), ("runner", "ND_bull_conf"))
FB_BETWEEN = (("D_bull_conf", "S_bull_conf"), ("D_bear_conf", "S_bear_conf"), ("N_bull_conf", "S_bull_conf"),
              ("N_bear_conf", "S_bear_conf"), ("ND_bull_conf", "PT_bull_conf"), ("ND_bear_conf", "PT_bear_conf"))
VOL_RECOVERED = 1.0                                                   # critique C12 fix: "ratio > 1"
N_OTHER_CELLS = len(ARMS) * len(HORIZONS) - len(PRIMARIES) + (len(FB_SPLIT) + len(FB_BETWEEN)) * len(HORIZONS)
WALK_CONFIRM = F.BACK                                                 # §3 state walk: "within 5 bars"
WALK_VALID = (5, 10)                                                  # §10 state walk: "by 5 / 10 bars"


def robust_rows(arm: Arm) -> tuple:
    """The robust rows of one arm: `above` per side (C3), `hold` (§12: EDGE and LEAD need it to keep the sign),
    `vanish_m100` for longs only (C4)."""
    return ((("above",) if arm.above else ()) + ("ge20m", "no_fin") + (("vanish_m100",) if arm.side == LONG else ())
            + ("hold",))


def match_rows(sig) -> tuple:
    """The control sets wanted for one signal list."""
    arm = next(a for a in ARMS if a.sig == sig)
    return (("main", "ge20m", "no_fin") + (("above",) if arm.above else ())
            + (("match_bin", "match5", "match_ind") if sig in SIDE_ARMS else ()))


# What the critique counted on this panel with its own probe (later half: fresh signals, after thinning at 10).
PROBE_COUNTS = {"S_bull_conf": (132646, 103791), "S_bull_early": (173886, 120509), "S_bear_conf": (126682, 100437),
                "S_watch": (64299, 49539), "R_bull": (233795, 158009), "W_bull_conf": (158905, None)}
PROBE_TAU = 0.33

SOURCES = {"ATR_BARS": ("supply_demand/zone_store.py", 92, "ATR_PERIOD")}

assert V.EMA_READ_LOOKBACK == F.BACK
