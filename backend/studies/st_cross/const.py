"""Every number the Short-Term Cross study uses (spec rev 2 §1.2, §3.3-§3.7, §7). Nothing else is typed in a stage.

Rule numbers come from `short_term_cross.engine` (his and the engine's) and `short_term_cross.vendor` (house copies).
COPIED = house numbers `vendor` does not hold; a test reads each cited line. ANALYST = this study's own choices, listed in
prereg.md. Cut points are never here: the `size` stage writes them to cutpoints.json.
"""
from __future__ import annotations

import math
from typing import NamedTuple

from short_term_cross import engine as E
from short_term_cross import vendor as V

STUDY = "2026-12-30_short_term_cross"
CONTAINER = "stx-study"

# ── his ask, by way of the engine ───────────────────────────────────────────────────────────────────────────────────
HORIZONS = E.HORIZONS
ARMS = E.ARMS
PRIMARY_ARM, PRIMARY_H = "full_pb", 10                                # spec §3.6, critique C11; HIS CALL 7

# ── one split date for all arms and holds (spec §3.3, critique C6). A test checks the three against the calendar ───────
SPAN_START = "2017-04-03"
LAST_ENTRY = "2026-11-17"
SPLIT_ENTRY = "2022-01-21"

# ── COPIED ────────────────────────────────────────────────────────────────────────────────────────────────────────────
TYPES = ("CS", "ADRC")
BOOT_CHUNK = 500
TRIM_FRAC = 0.01
CI_PCT = 95.0
TERCILES = (1 / 3, 2 / 3)
BARRIER_PCT = 10
UNSPLIT_WATCH_RATIO = 2.0
VANISH_GROSS = -100.0
MATCH_RET_BARS = 20
BANK_SIC = frozenset({"6021", "6022", "6029", "6035", "6036"})
FUND_SIC = frozenset({"6726"})
COST_LINES = ("repo", "x2u1", "stress")
VERDICT_LINE = "x2u1"
BENCH = "QQQ"

# {name: (file, line)}: under backend/, or under eod-audits/research/ when the path starts with a date
SOURCES = {
    "TYPES": ("chart_maps/gajjala/constants.py", 23, "SCAN_INSTRUMENT_TYPES"),
    "BOOT_CHUNK": ("scripts/strategy_lab_2026_10_29.py", 159, "BOOT_CHUNK"),
    "TRIM_FRAC": ("scripts/gajjala_study.py", 171, "STUDY_TRIM_FRAC"),
    "CI_PCT": ("scripts/resiliency_study.py", 117, "CI_PCT"),
    "TERCILES": ("scripts/si_cradle_squeeze_study.py", 68, "TERCILES"),
    "BARRIER_PCT": ("2026-12-16_insider_buys/ib_const.py", 98, "BARRIER_PCT"),
    "UNSPLIT_WATCH_RATIO": ("2026-12-16_insider_buys/ib_const.py", 154, "UNSPLIT_WATCH_RATIO"),
    "VANISH_GROSS": ("2026-12-16_insider_buys/ib_const.py", 155, "VANISH_GROSS"),
    "MATCH_RET_BARS": ("2026-12-16_insider_buys/ib_const.py", 127, "MATCH_RET_BARS"),
    "BANK_SIC": ("2026-12-16_insider_buys/ib_const.py", 146, "BANK_SIC"),
    "FUND_SIC": ("2026-12-16_insider_buys/ib_const.py", 147, "FUND_SIC"),
    "COST_LINES": ("2026-12-16_insider_buys/ib_const.py", 180, "COST_LINES"),
    "VERDICT_LINE": ("2026-12-16_insider_buys/ib_const.py", 181, "VERDICT_LINE"),
}

# The insider study's spread of one trade's net result, percent (results.json, H1 cell `all`, later half: date-clustered
# standard error × √trades). 10 sessions = the geometric middle of 5 and 20 (spec §3.7).
INSIDER_SD = {5: 15.7, 20: 26.1}
INSIDER_SD[10] = math.sqrt(INSIDER_SD[5] * INSIDER_SD[20])

# ── ANALYST choices (spec §7; all listed in prereg.md) ───────────────────────────────────────────────────────────────
MATCH_RET_SD = 0.20                   # § 3.5: 20-session log return within 0.20 SD
MATCH_ADR_SD = 0.30                   # log ADR% within 0.30 SD
MATCH_RET5_SD = 0.20                  # side row match5
MATCH_BINS = 10                       # side row match_bin
RECENT_SESSIONS = V.X5_RECENT_SESSIONS
BALANCE_MAX = 0.10
MATCHED_MIN = 2 / 3
BLOCK_HOLDS = 2
PS_SHIFT = (21, 252)
UNDER_BARS = 252
JUMP_BARS = 60                        # §3.1: "an unfiled jump of 2 to 5 times in the last 60 bars"
RS_SIDE = (5, 63)
SEED = 20261230
SMOKE_STRIDE = 20

# ── the cells ────────────────────────────────────────────────────────────────────────────────────────────────────────
ROBUST_ROWS = ("above", "ge20m", "no_fin", "vanish_m100")
MATCH_ROWS = ("main", "above", "ge20m", "no_fin", "match_bin", "match5", "match_ind")
FB_SPLIT = ("rise", "fast", "macd", "rs_qqq", "rs_sector", "tight", "all3", "tight_all3", "full")
FB_BETWEEN = (("pb", "x930"), ("full_pb", "full"), ("x930", "x921"))
N_OTHER_CELLS = len(ARMS) * len(HORIZONS) - 1 + (len(FB_SPLIT) + len(FB_BETWEEN)) * len(HORIZONS)
PB_VARIANTS = {"pb": E.PULLBACK_TESTS, "pb_kell": E.KELL_TESTS,
               "pb_no_trend": ("touch", "green_close", "light_volume", "after_cross", "real_dip")}
PB_SIDE = ("pb_loose", "pb_first_touch", "pb_no_trend", "pb_kell")
SIDE_ARMS = ("x930", "full", "pb", "full_pb")
SIDE_FILTERS = ("shrink", "slopes_both", "rs_qqq_5", "rs_qqq_63", "rs_sector_5", "rs_sector_63")

FORWARD_READABLE = {5: "2027-10-22", 10: "2028-08-16", 20: "2030-04-04"}               # spec §3.7

# What §1.5 of the spec counted on this panel with the planner's probe: {arm: (later half, later half thinned at 10)}
SPEC_COUNTS = {
    "x930": (73670, 67851), "rise": (61506, 58771), "fast": (29356, 29173), "macd": (51097, 47879),
    "rs_qqq": (46944, 44364), "rs_sector": (41576, 39178), "shrink": (69040, 64098), "tight": (18561, 17223),
    "all3": (34387, 33347), "tight_all3": (12135, 11834), "full": (11654, 11620), "x921": (88305, None),
}
SPEC_X930_EARLIER, SPEC_X921_EARLIER = 68453, 82909
SPEC_PULLBACKS = {"pb": (23050, 4458), "pb_kell": (24074, 4632), "pb_first_touch": (6955, 1982),
                  "pb_no_trend": (48439, 8558), "pb_loose": (13482, 2040)}                 # (plain, full), later half
SPEC_CUTS = {"x930": {"slope_min": 0.551, "spread_max": 0.81}, "x921": {"slope_min": 0.459, "spread_max": 0.99}}


class Rules(NamedTuple):
    """The numbers `outcomes` needs, passed in (critique C14)."""
    cost_bps: float
    slip_usd: float
    cost_double_under: float
    glitch_ratio: float
    unsplit_ratio: float
    barrier_pct: float
    vanish_gross: float
    cost_lines: tuple
    verdict_line: str


RULES = Rules(V.COST_BPS, V.SLIP_USD, V.COST_DOUBLE_UNDER, V.GLITCH_RATIO, UNSPLIT_WATCH_RATIO, BARRIER_PCT, VANISH_GROSS,
              COST_LINES, VERDICT_LINE)
