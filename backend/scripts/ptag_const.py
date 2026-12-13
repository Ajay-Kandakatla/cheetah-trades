"""🅿️ tag study — every typed value (with its source) and every imported house constant (design §3.2, 2026-12-13).

Research, read-only, paper only. INFO ONLY: the tag and its # never become a gate, sort, push, alert, lane or Auto-Pilot
input without his word. The prior on every question is NULL.

Labels: "his" = Ajay's own words · "house" = a house constant imported by name · "MINE" = typed here, an analyst
choice (design §8) · "transport" = plumbing (exit codes, file names), never a rule.
The ONLY typed numbers live in this file and only under the allow-listed names (a test walks the AST).
"""
from __future__ import annotations

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import ledger as L
from chart_maps.gajjala_watch import constants as WC
from daytrading import data as DT
from trading import broker_alpaca as BA

from scripts import explosive_study as EX
from scripts import gajjala_study as S_
from scripts import pm_rotation_quick_2026_12_10 as PQ
from scripts import resiliency_study as RS
from scripts import si_cradle_squeeze_study as CR
from scripts import strategy_lab_2026_10_29 as LAB

ASK = ("Can you add an A+ page in Gajjalas like SI..\n\n"
       "Also can you check if our P tag has any good results? Add P tag to SI and Past A+ too..\n\n"
       "Give a # to Ptag to if its was more than one for a stocks.. I notcied CABO was on our list for quite sometime I "
       "entered and exited that trade butit made good money at the end")
STUDY = "ptag_study_2026_12_13"
SCRIPT = "backend/scripts/ptag_study.py"
PREREG = "docs/gajjala/ptag_study_prereg_2026_12_13.md"
REVISION = 2
SEED = 20261213                      # MINE — the design date
REPEAT_MIN = 2                       # his words: "if its was more than one for a stocks" — the ONLY typed rule number
HORIZONS = (1, 2, 5, 10)             # MINE — the handed question's horizons, typed [C8]
PRIMARY_K = 5                        # MINE — HIS CALL 11
PARITY_TOL_PCT = 1.0                 # MINE — a parity read-out (stored chip vs rebuilt), never a rule [C8]
EXIT_OK, EXIT_PAUSED, EXIT_FREEZE, EXIT_INPUTS, EXIT_PARITY, EXIT_SEALED = 0, 75, 3, 4, 5, 6      # transport

DAILY_PERIOD = "1y"                  # transport — a PR.PERIOD_DAYS key (sepa/prices.py:51)
WIN_PCT = WC.RUNNERS_SEAT_APLUS_PCT                         # his +15%
LOOKBACK = WC.RUNNERS_KEEP_SESSIONS                         # his 10 sessions, today included
CUT_PCT = PQ.CUT_PCT                                        # the quick study's one cut
TWIN_LOOKBACK = PRIMARY_K
DRAWS, CI_PCT = RS.DRAWS_DEFAULT, RS.CI_PCT
ALPHA = round(1 - RS.CI_PCT / 100, CR.DP)
MIN_N = EX.MIN_BUCKET_N              # units AND names per arm, in each half and on ALL
MIN_DATES = EX.MIN_BUCKET_N          # contributing dates on ALL — the floor RS.verdict enforces (HIS CALL 14)
MIN_CLUSTERS = S_.MIN_CLUSTERS       # under this a HALF's date CI is flagged `below_house_floor`; the name CI decides
MDE_Z = LAB._Z975 + LAB._Z80
DP = CR.DP                           # house rounding of a study number (si_cradle DP)
Q90 = CR.FLOAT_AGE_Q                 # house p90 quantile (si_cradle FLOAT_AGE_Q) — sat_through p90 only
NULL_BOUND: dict = {}                # cell -> half-width of "no difference worth having". EMPTY = the word `null` is OFF.
                                     # HIS CALL 13 — filled only with his dated words, before `outcomes`
SUB_DOLLAR, R_MULT, PACE_SEC = BA.SUB_DOLLAR_LINE, GC.LEDGER_R_MULT, CR.FETCH_GAP_SEC
COST_BPS, SLIP_USD = GC.DIVERGENCE_COST_BPS, GC.DIVERGENCE_SLIP_USD
PLAN_OK = L.PLANS[0]
KINDS = L.KINDS
SAME = GC.LEDGER_HORIZONS[0]

CANDIDATE_CELLS = ("q1.trade", "q2.hi.ret", "q2.hi.trade", "q3.hi.did")    # live subset + family_k come from floors.json
COUNT_CELLS = ("q2.hi.ret", "q2.hi.trade", "q3.hi.did")                    # need ptag_repeat (WP-B, GATED)
WORDS = ("separates", "inverted", "too_small", "null")    # the first three are RS.verdict's own; `null` is this study's
RS_WORDS = ("too_small", "separates", "inverted", "no_signal")             # RS.verdict's four; no_signal never printed
DESCRIBE_BY = ("n_list", "pct_today", "kind")             # the only keys a described table may be cut by (the seal)
SEALED_KEYS = ("n_hi", "n_hi_asof")                       # labels of the count cells — never a describe key
STAGES = ("cohort", "splits", "fill", "daily", "features", "floors", "freeze", "case", "outcomes", "discover", "confirm",
          "verify", "render")
KEY_STAGES, MONGO_STAGES = ("splits", "fill", "daily"), ("cohort", "case")
BLIND_STAGES = ("cohort", "splits", "fill", "daily", "features", "floors")
CASE_SYMBOLS = ("CABO",)             # the name in his message
DROPS = ("burn_in", "no_bars", "no_float", "no_volume", "split_rescaled", "split_unchecked", "unknown_prior",
         "no_daily_anchor", "not_due", "split_grade", "seen_after_close")
TRADE_COLLS = ("owner_trade_log", "paper_trades", "trade_journal", "trade_ledger", "gajjala_lane")   # his fills, if any
ENGINE_FILES = (
    "chart_maps/gg_tags/pm.py", "chart_maps/gg_tags/constants.py", "daytrading/indicators.py", "daytrading/data.py",
    "chart_maps/gajjala/potential.py", "chart_maps/gajjala/store.py", "chart_maps/gajjala/ledger.py",
    "chart_maps/gajjala/constants.py", "chart_maps/gajjala/divergence.py", "chart_maps/gajjala/tab.py",
    "chart_maps/gajjala_watch/runseat.py", "chart_maps/gajjala_watch/runchart.py", "chart_maps/gajjala_watch/colls.py",
    "chart_maps/gajjala_watch/constants.py", "chart_maps/drop10_tab.py", "sepa/prices.py", "sepa/symbols.py",
    "catalysts/medical/reaction.py", "trading/broker_alpaca.py", "scripts/pm_rotation_quick_2026_12_10.py",
    "scripts/resiliency_study.py", "scripts/explosive_study.py", "scripts/gajjala_study.py",
    "scripts/strategy_lab_2026_10_29.py", "scripts/si_cradle_squeeze_study.py",
)
PTAG_FILES = ("ptag_const.py", "ptag_cohort.py", "ptag_outcomes.py", "ptag_stats.py", "ptag_study.py", "ptag_repeat.py")
TYPED = ("SEED", "REVISION", "REPEAT_MIN", "HORIZONS", "PRIMARY_K", "PARITY_TOL_PCT", "EXIT_OK", "EXIT_PAUSED",
         "EXIT_FREEZE", "EXIT_INPUTS", "EXIT_PARITY", "EXIT_SEALED")          # the allow-list of typed numbers
LABELS = {
    "SEED": "MINE", "REVISION": "transport", "REPEAT_MIN": "his", "HORIZONS": "MINE", "PRIMARY_K": "MINE",
    "PARITY_TOL_PCT": "MINE", "EXIT_OK": "transport", "EXIT_PAUSED": "transport", "EXIT_FREEZE": "transport",
    "EXIT_INPUTS": "transport", "EXIT_PARITY": "transport", "EXIT_SEALED": "transport", "DAILY_PERIOD": "transport",
    "WIN_PCT": "his", "LOOKBACK": "his", "CUT_PCT": "house", "TWIN_LOOKBACK": "MINE", "DRAWS": "house",
    "CI_PCT": "house", "ALPHA": "house", "MIN_N": "house", "MIN_DATES": "house", "MIN_CLUSTERS": "house",
    "MDE_Z": "house", "DP": "house", "Q90": "house", "NULL_BOUND": "his", "SUB_DOLLAR": "house", "R_MULT": "his",
    "PACE_SEC": "house", "COST_BPS": "house", "SLIP_USD": "house",
}


def constants_block() -> dict:
    """{name: {"value", "label"}} for MEASURED.constants."""
    g = globals()
    return {k: {"value": list(g[k]) if isinstance(g[k], tuple) else g[k], "label": v} for k, v in LABELS.items()}
