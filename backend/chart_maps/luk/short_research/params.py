"""Every number of the 🥇 Luk short research. UNMEASURED, all of it. Other modules import these by name.

Tags (first words of each comment; the same words are served beside the rule):
  LUK                    he states that very rule for a short, in the video -XRflzsd2H0 (tests/fixtures/luk)
  IDEA LUK, RULE MINE    he describes the thing once, as a habit, or about something else; the test is ours
  HOUSE                  an existing constant, reused by name
  ASKED                  asked for on 2026-12-27; the test is ours
  MINE                   ours, a his-call

A time without a video id is in -XRflzsd2H0. The other videos are his own live streams, their captions read on 2026-12-27
and paraphrased. The fan page martinluk.com/qa ("Not by Martin. Built by a fan") is cited for nothing here.
"""
from __future__ import annotations

import hashlib
from fractions import Fraction

from chart_maps.gajjala import constants as GC
from chart_maps.luk import constants as LC
from chart_maps.luk import weekly_params as WP
from ict.structure import FRACTAL_WINDOW
from long_term_list import constants as LTC
from scalping.costs import DEFAULT_SLIPPAGE_BPS_PER_SIDE
from supply_demand.smc import SWING_WINDOW
from trading.pounce import params as P

_WEEK_SESSIONS = 5       # calendar: market days in a full week
_BPS_PER_PCT = 100       # a unit

# ── context ──────────────────────────────────────────────────────────────────────────────────────────────────────
CTX_VERSION = 1                                                     # MINE — moves when a context rule's code changes without a number. UNMEASURED
WK_LOOKBACK_WEEKS = -(-LC.LUK_SHORT_BREAK_LOOKBACK_SESSIONS // _WEEK_SESSIONS)   # HOUSE — 21 sessions as whole weeks (5). UNMEASURED
DAILY_EMAS = LC.LUK_SHORT_PULLBACK_EMAS + (LC.LUK_SHORT_BREAK_EMA,)  # LUK 1:27:16-1:27:33 (9 turning down, under the 21, after the 50 is lost); 21 and 50 falling = ASKED. UNMEASURED
REL_WINDOWS = (5, 20)                                               # ASKED — sessions. UNMEASURED
REL_REQUIRED = 20                                                   # MINE — a rally into the averages lifts the 5-session number, so only 20 is asked. UNMEASURED
LIQUID_MIN_USD = WP.LUK_WK_LIQUID_MIN_USD                           # MINE — a research default; he splits his watch list at $100M and $500M (-XRflzsd2H0 2:11:32), never a rule on shorts. UNMEASURED
EARN_BLOCK_SESSIONS = 5                                             # IDEA LUK, RULE MINE — YXWBRbXQGBk 20:41: about five days, about 95% of the time, on any trade; day type not said, sessions are ours. UNMEASURED
ROOM_MIN_R = LC.LUK_PARTIAL_R[0]                                    # MINE — by analogy to his long partial (3R). UNMEASURED
NO_CHASE_DAY_PCT = LC.LUK_NO_CHASE_PCT                              # MINE — his long rule mirrored: at most this far under the high of day. UNMEASURED
EXT_DOWN_MAX_ADR = 3.0                                              # IDEA LUK, RULE MINE — YXWBRbXQGBk 35:24: shorting an already extended name is a little like chasing; no distance given, this many daily ranges under the weekly 9 is ours. UNMEASURED
FLUSH_DROP_ADR = 2.0                                                # IDEA LUK, RULE MINE — QGPxe8TH27Y 1:00:10: he prefers not to short one week after a panic flush; what a panic day is, this many daily ranges down, is ours. UNMEASURED
FLUSH_LOOKBACK = LC.LUK_SHORT_BREAK_LOOKBACK_SESSIONS               # HOUSE — sessions searched for a panic day. UNMEASURED
FLUSH_WAIT_WEEKS = 2                                                # IDEA LUK, RULE MINE — QGPxe8TH27Y 1:00:10: he prefers a longer base or a stronger rally first; no number of weeks given, this one is ours. UNMEASURED

# ── levels and the frame gate (both fingerprints) ────────────────────────────────────────────────────────────────
AVWAP_LOOKBACK = 252                                                # MINE — his anchor choice is not specified. UNMEASURED
PARITY_TOL = 1e-4                                                   # MINE — largest relative gap between a rebuilt and a stored daily fact. UNMEASURED
SPLIT_JUMP_RATIO = 1.9                                              # MINE — an adjacent close ratio at or over this reads as an unadjusted split. UNMEASURED
DAILY_CLOSE_TOL_PCT = 0.5                                           # MINE — daily close vs the last regular 1-minute close; a wider gap is doubted only with a second sign (inputs._close_doubted). UNMEASURED

# ── exits ────────────────────────────────────────────────────────────────────────────────────────────────────────
EXIT_VERSION = 3                                                    # MINE — moves when an exit rule's code changes without a number; 3 = 2026-12-27, before the first holdout session: a split after the entry is looked up without a daily bar too. UNMEASURED
EXIT_TARGET_FRAC = {"pullback_short": Fraction(1, 3),               # IDEA LUK, RULE MINE — enPWrvGoE60 2:29:54: about a third on a gap-down into prior swing lows, ONE recalled trade; the resting level is ours; on another short about 15% first (QGPxe8TH27Y 29:48). UNMEASURED
                    "parabolic_short": Fraction(1, 1)}              # MINE — a reading of LUK 0:11:48, the daily 21 EMA as the target. UNMEASURED
EXIT_L1_MIN_R = 1.0                                                 # MINE — the nearest prior low or AVWAP at least this far under the fill. UNMEASURED
EXIT_TIME_SESSIONS = (2, 3)                                         # IDEA LUK, RULE MINE — 0:12:33 "maybe", after the gold / silver trades; entry day = session 1. UNMEASURED
EXIT_VARIANTS = (                                                   # MINE — key, label, target, gap cover, max sessions. UNMEASURED
    ("base_replay", "Current rule, replayed", False, False, None),
    ("third_low", "⅓ at the prior low", True, False, None),
    ("weakness", "Into weakness", True, True, None),
    ("time_2", "2-day limit", False, False, EXIT_TIME_SESSIONS[0]),
    ("time_3", "3-day limit", False, False, EXIT_TIME_SESSIONS[1]),
    ("weakness_3", "Into weakness, 3-day limit", True, True, EXIT_TIME_SESSIONS[1]))
EXIT_BASE = EXIT_VARIANTS[0][0]                                     # MINE — the partner of every exit difference, never the baseline cell. UNMEASURED
EXIT_PRIMARY = "weakness_3"                                         # MINE — named before any holdout row exists; the rest are secondary. UNMEASURED

# ── costs ────────────────────────────────────────────────────────────────────────────────────────────────────────
ENTRY_SLIP_PCT = DEFAULT_SLIPPAGE_BPS_PER_SIDE / _BPS_PER_PCT       # HOUSE — assumed. UNMEASURED
EXIT_SLIP_PCT = P.POUNCE_INTRADAY_SLIPPAGE_PCT                      # HOUSE — assumed, on stop / close / time covers. UNMEASURED
GAP_SLIP_PCT = P.POUNCE_GAP_SLIPPAGE_PCT                            # HOUSE — assumed, on covers after a gap. UNMEASURED
COST_SPREAD_GRID_PCT = (0.05, 0.1, 0.25, 0.5, 1.0)                  # MINE — assumed full spreads; the real one is not stored. UNMEASURED

# ── comparison ───────────────────────────────────────────────────────────────────────────────────────────────────
CMP_MIN_DATES = 10                                                  # MINE — entry dates before a range is printed. UNMEASURED
CMP_FLOOR_WEEKS = LC.MEASURE_FLOOR_WEEKS                            # HOUSE — holdout entry weeks before any verdict word (30). UNMEASURED
CMP_CI_PCT = LTC.FORWARD_CI_PCT                                     # HOUSE. UNMEASURED
CMP_DRAWS = LTC.FORWARD_BOOT_DRAWS                                  # HOUSE. UNMEASURED
CMP_PLACEBO_DRAWS = LTC.FORWARD_PLACEBO_DRAWS                       # HOUSE. UNMEASURED
CMP_SEED = 20261227                                                 # MINE — the random seed. UNMEASURED
HOLDOUT_FROM = "2026-12-28"                                         # MINE — first session after these numbers were frozen; exit lines only. UNMEASURED

# ── transport ────────────────────────────────────────────────────────────────────────────────────────────────────
RECORD_BUDGET_SEC = 8                                               # MINE — the recorder's whole budget per pass. UNMEASURED
RECORD_MAX_TIME_MS = 2000                                           # MINE — one recorder read. UNMEASURED
MEMO_SEC = GC.LEDGER_TODAY_MEMO_SEC                                 # HOUSE. UNMEASURED
MAX_CLAIMS = LC.LUK_LEDGER_ROWS_MAX                                 # HOUSE. UNMEASURED
SCREEN_MAX = LC.LUK_SHORT_SHORTLIST_MAX                             # HOUSE. UNMEASURED

# ── fingerprints: which rules a stored or compared row was judged by ─────────────────────────────────────────────
_BOTH = ("SWING_WINDOW", "FRACTAL_WINDOW", "AVWAP_LOOKBACK", "PARITY_TOL", "SPLIT_JUMP_RATIO")
_EXIT = ("EXIT_VERSION", "EXIT_TARGET_FRAC", "EXIT_L1_MIN_R", "EXIT_TIME_SESSIONS", "EXIT_VARIANTS", "EXIT_BASE",
         "EXIT_PRIMARY", "ENTRY_SLIP_PCT", "EXIT_SLIP_PCT", "GAP_SLIP_PCT", "DAILY_CLOSE_TOL_PCT")
_CONTEXT = ("CTX_VERSION", "WK_LOOKBACK_WEEKS", "DAILY_EMAS", "REL_WINDOWS", "REL_REQUIRED", "LIQUID_MIN_USD",
            "EARN_BLOCK_SESSIONS", "ROOM_MIN_R", "NO_CHASE_DAY_PCT", "EXT_DOWN_MAX_ADR", "FLUSH_DROP_ADR",
            "FLUSH_LOOKBACK", "FLUSH_WAIT_WEEKS")
_ENGINE = (("LC", "LUK_PARABOLIC_ADR_MULT"), ("LC", "LUK_WEEKLY_EMA"), ("LC", "LUK_TIER_EMAS"),
           ("LC", "LUK_ADR_SESSIONS"), ("LC", "LUK_AVG_VOL_SESSIONS"), ("WP", "WK_VERSION"), ("WP", "LUK_WK_RESIST"),
           ("WP", "LUK_WK_RESIST_MIN_WEEKS"), ("WP", "LUK_WK_TIER_MIN_BARS"))     # engine numbers the context reads
FINGERPRINT_PARTS = {"context": _BOTH + _CONTEXT, "exit": _BOTH + _EXIT}


def fingerprint(part: str) -> str:
    """12 hex digits over the numbers of one part ("context" | "exit"). Flags, seed, transport and comparison settings
    are left out: they change no row."""
    names = FINGERPRINT_PARTS[part]
    g = globals()
    vals = [(n, repr(g[n])) for n in names]
    if part == "context":
        mods = {"LC": LC, "WP": WP}
        vals += [(f"{m}.{n}", repr(getattr(mods[m], n))) for m, n in _ENGINE]
    return hashlib.sha256(repr(sorted(vals)).encode("utf-8")).hexdigest()[:12]


EXIT_FP_FROZEN = "a7cbb10f3a4e"                                          # MINE — fingerprint("exit") on 2026-12-27; an exit number that moves needs a new value here AND a later HOLDOUT_FROM. UNMEASURED
