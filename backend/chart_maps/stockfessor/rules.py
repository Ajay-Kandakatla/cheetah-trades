"""🎓 Stock Fessor — the ONLY number / word source (spec rev 5 §3.2). One function (`enabled()`); no other logic, no I/O.

Every assignment's comment STARTS with one lead tag (tests/test_stockfessor_rules.py enforces the grammar):
  SF T [m:ss] "<phrase>"            his words, target video UuibHWRfdOw auto-captions (fixtures/stockfessor/UuibHWRfdOw.txt)
  SF D "<phrase>"                   his typed description of that video (fixtures/stockfessor/UuibHWRfdOw_description.txt)
  SF S<n> <id> [m:ss] "<phrase>"    his typed description of another video (fixtures/stockfessor/sources.md), or (no stamp)
  INFERRED · MINE · derived (a house constant by name, never retyped)
  Ajay yyyy-mm-dd: "<words>" · HIS 2026-12-13 Q<n>: "<his pick>"
optionally followed by ` · HIS 2026-12-13 Q<n> (default kept)` and/or `(HIS CALL Q<n>)` / `(7B)`.
"""
from __future__ import annotations

import os
from fractions import Fraction

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala_watch import constants as WC
from daytrading.data import ET_RTH_OPEN
from supply_demand import key_levels as KL

SF_TAB = "stockfessor"                     # MINE · HIS 2026-12-13 Q10 (default kept: right after 🥇 Luk)
SF_SUB = "stockfessor"                     # MINE — == GC.STOCKFESSOR_SUB (test pins equality)
SF_TAB_LABEL = "🎓 Stock Fessor"            # Ajay 2026-12-13: "call it stock fessor" — 🎓 MINE
SF_TAG_TEXT = "🎓 Stock Fessor"             # Ajay 2026-12-13: "tag the card with Stockfessor or something in A+" · HIS 2026-12-13 Q9b (default kept)
SF_TAG_OWNER_ONLY = True                   # MINE · HIS 2026-12-13 Q9b (default kept: "you only")
SF_TAG_SURFACES = ("sub_aplus_cards", "past_aplus_cards", "past_aplus_rows", "watch_aplus_rows",
                   "all_strategies_aplus_rows", "track_record_aplus_rows")   # HIS 2026-12-13 Q9: "Everywhere" — APPEND only
SF_ENABLED = True                          # MINE — kill switch for the nightly, the pass and the board; env SF_ENV_SWITCH="0" also stops them
SF_ENV_SWITCH = "STOCKFESSOR_ENABLED"      # MINE
SF_PUSH_MODE = "shadow"                    # Ajay 2026-10-29: "Only give me Gajjalas chart notifications from both tabs" — no push kind exists
SF_RECORD_FROM = "2026-12-14"             # MINE — no 🏁 session before it is read; the first session after the build (spec §5.5 "Mon 12-14"). No pass doc exists before the deploy, so any date ≤ the deploy date reads the same — the deploy date is HIS call


def enabled() -> bool:
    """THE one switch read: SF_ENABLED and the env switch not "0"."""
    return bool(SF_ENABLED) and os.environ.get(SF_ENV_SWITCH, "1") != "0"


# cohort — our own nightly list [rev 5]
SF_COHORTS = ("nightly_runners",)          # MINE — APPEND only
SF_COHORT = SF_COHORTS[0]                  # HIS 2026-12-13 Q1: "Own nightly list" (B)
SF_RAN_MIN_PCT = WC.RAN_MIN_PCT            # derived (40.0) — Ajay 2026-11-22 "+40% vs prior close"; his "ran big on day one" (SF T [0:30]) has no number · HIS 2026-12-13 Q1b (default kept)
SF_LIST_MIN_PRICE = GC.SCAN_MIN_PRICE      # derived (0.50) — HIS 2026-12-13 Q1: the 50¢ floor kept (Ajay 2026-12-10 "Gajjalas has a minium of 50c limit")
SF_LIST_MAX_PRICE = GC.SCAN_MAX_PRICE      # derived (100) (HIS CALL Q14)
SF_LIST_MIN_VOLUME = GC.SCAN_MIN_VOLUME    # derived (1,000,000) (HIS CALL Q14)
SF_LIST_MIN_CHANGE_PCT = GC.SCAN_MIN_CHANGE_PCT   # derived (25.0) (HIS CALL Q14) — GG's listing %, the band test of gajjala_study.superset
SF_LIST_TYPES = GC.SCAN_INSTRUMENT_TYPES   # derived ({"CS", "ADRC"}) (HIS CALL Q14) — read through GS.type_verdict, never re-typed
SF_LIST_OTC = GC.SCAN_INCLUDE_OTC          # derived (False) (HIS CALL Q14)
SF_LIST_ADJUSTED = True                    # MINE — the day-1 bar and the prior bar fetched the same night, adjusted alike
SF_LIST_FROM_ET = "20:00"                  # MINE — before this clock the nightly builds the PREVIOUS market day's list
SF_LIST_TTL_DAYS = GC.LEDGER_TTL_DAYS      # derived (30)
SF_HOLD_FRACTION = Fraction(1, 2)          # SF T [0:30] "held at least a a half of his candle"
SF_HOLD_RULES = ("mid_range", "half_high", "open_high")   # MINE — APPEND only; mid_range: c >= l + ½(h − l); half_high: c >= ½h (Ajay 2026-12-13 "kept 50% of the highs"); open_high: c >= o + ½(h − o) (SF T [4:30] "held half its candle. Check. Open")
SF_HOLD_RULE = SF_HOLD_RULES[2]            # HIS 2026-12-13 Q2: "open→high middle" (A) — SF T [4:45] "high 460 halfway about 60" = (0.59 + 4.60)/2; all three printed on every card
SF_W52_BARS = KL.YEAR_BARS                 # derived (252) — SF T [1:30] "breaks above every price in the past year"
SF_ROUND_STEP = 1.0                        # INFERRED — SF D "$5 round number" is the only example · HIS 2026-12-13 Q3 (default kept)
SF_ROUND_LIFTS_TRIGGER = False             # INFERRED — SF S2 CBZH3eY-2gs [2:27] "simply buying the break of yesterday's high" · HIS 2026-12-13 Q3 (default kept)

# day 2
SF_LEVEL = "PDH"                           # SF T [2:15] "the break of yesterday's high" — KL.LABELS[("day","high")], the REGULAR high · HIS 2026-12-13 Q3 (default kept)
SF_FRAME = GC.RUN_BASE_FRAME               # derived ("5m")
SF_FRAME_MIN = GC.BREAK_FRAME_MIN          # derived (5)
SF_RECLAIM_MODE = GC.BREAK_MODES[1]        # Ajay 2026-12-01: "For triggers Ineed the candle body to go over not the wick" — body_close
SF_PUSH_FAILS = ("red_close_at_or_under", "close_at_or_under", "over_then_red_close")   # MINE — APPEND only
SF_PUSH_FAIL = SF_PUSH_FAILS[2]            # HIS 2026-12-13 Q4: "went over yesterday's high, then a red 5-min close back at or under it" (A) — SF T [6:00] "pushed uh through 460 uh and pretty much failed"
SF_PUSH_WICK_IN_FAIL_BAR = True            # MINE · HIS 2026-12-13 Q4b (default kept) — one bucket over P that closes red ≤ P is the push AND its fail
SF_HELD_OVER_ENTRY = False                 # INFERRED — SF T [5:45] "Don't buy the first push" · HIS 2026-12-13 Q4c (default kept)
SF_ENTRY_PX = GC.BREAK_ENTRY_PX            # derived ("next_open")
SF_WINDOW_FROM_ET = ET_RTH_OPEN            # MINE — SF T [6:15] "the 9:30 push usually fails"; his 07:00 shown, never applied · HIS 2026-12-13 Q8 (default kept)
SF_WINDOW_TO_ET = "10:30"                  # SF S10 YnKROIdjPfM (no stamp) "Otherwise 7:00 to 10:30" · SF S3 uxs0K5urmoc [1:56] "between 7:00 and 10:30"
SF_MAX_DAY_GAIN_PCT = 100.0                # SF T [9:45] "I try not to buy tickers up more than 100% uh on the day" · HIS 2026-12-13 Q5 (default kept)
SF_TRIES_PER_NAME = 1                      # MINE (7B) — SF S9 "red on the same ticker twice in a row … stop" would allow 2

# his float filter — a HARD FILTER on the live tab; the study never applied it (no float history by date)
SF_FLOAT_MAX = 20_000_000                  # SF S3 uxs0K5urmoc [3:40] "float under 20 million" · Ajay 2026-12-14: "Yes make it hard filter please"

# his other videos — SHOWN with the source, never a gate (HIS 2026-12-13 Q8 default kept)
SF_UP_AT_ENTRY_S3_PCT = 20.0               # SF S3 uxs0K5urmoc [3:40] "up under 20% at entry"
SF_UP_AT_ENTRY_S8_PCT = 50.0               # SF S8 g0JkPEgB7Z4 (no stamp) "up more than 50% unless we're in a hot market"
SF_SPX_DOWN_PCT = 0.5                      # SF S8 g0JkPEgB7Z4 (no stamp) "down more than half a percent"
SF_SPX_SYMBOL = "SPY"                      # MINE (7B) — his "S&P 500" read off SPY
SF_PRICE_BAND = (1.0, 20.0)                # SF S11 izmFguohUNo (no stamp) "between $1 and $20"
SF_HIS_WINDOW_FROM_ET = "07:00"            # SF S10 YnKROIdjPfM (no stamp) "Otherwise 7:00 to 10:30"

# his exit (the 🏁 and the study)
SF_EXIT_RULES = ("s3_partials", "video_out_by")   # MINE — APPEND only; BOTH walked and stored on every triggered doc
SF_EXIT_RULE = SF_EXIT_RULES[0]            # MINE · HIS 2026-12-13 Q7 (default kept: S3 partials)
SF_STOP_PCT = 8.0                          # INFERRED — the top of SF S9 261iME1xnnA (no stamp) "5 to 8% below the entry" · HIS 2026-12-13 Q6 (default kept)
SF_PARTIALS = ((10.0, Fraction(1, 3)), (20.0, Fraction(40, 100)))   # SF S3 uxs0K5urmoc [9:56] "sell a third at +10%, sell 40% at +20%, and let the rest run"
SF_REST_EXIT_ET = "10:30"                  # SF T [9:00] "take profits into strength, sell by 10:30" · HIS 2026-12-13 Q7 (default kept)
SF_STOP_MOVES = False                      # MINE (7B)
SF_GAP_FILL = "open"                       # MINE (7B) — a minute OPENING through the stop or a target fills at its open [C5]
SF_WIN_UP_PCT = 20.0                       # SF T [2:30] "to hit uh plus 20% or more"
SF_WIN_DOWN_PCT = 8.0                      # SF T [2:30] "before it hit um uh minus eight" (unit % INFERRED) — NEVER tied to SF_STOP_PCT [C4]
SF_METRIC_END = "regular_close"            # MINE (7B) — LG.fill_window(session)[1]

# study only
SF_EXCLUDE = (("YSXT", "2026-12-11"),)     # MINE — the trade that motivated the idea; out of every study cohort, reported with/without [C8]

# transport
SF_PASS_OPEN_ET = GC.PASS_OPEN_ET          # derived (04:00)
SF_PASS_CLOSE_ET = "16:05"                 # MINE (7B)
SF_PASS_CADENCE_SEC = GC.PASS_CADENCE_SEC  # derived (300) — the crontab step (the integration test pins "/5" × 60 == it)
SF_MAX_NAMES = GC.TILE_LIMIT_DEFAULT       # derived (24) — held names whose minute bars one pass loads
SF_PASS_BUDGET_SEC = 120                   # MINE (7B)
SF_GRADE_LOOKBACK_SESSIONS = GC.LEDGER_GRADE_LOOKBACK_SESSIONS   # derived (10)
SF_TRACK_SPAN_SESSIONS = GC.LEDGER_SPAN_SESSIONS                 # derived (5)
SF_DAYS_TTL_DAYS = GC.LEDGER_TTL_DAYS      # derived (30) — the day docs; an older 🏁 row carries no 🎓 (Q15)
SF_COST_BPS = GC.DIVERGENCE_COST_BPS       # derived — study only
SF_SLIP_USD = GC.DIVERGENCE_SLIP_USD       # derived — study only
SF_VERSION = 1                             # MINE — doc schema version

ANSWERED = {                               # MINE — == every constant whose tag carries "HIS 2026-12-13 Q#" (test pins), value = that Q
    "SF_TAB": "Q10", "SF_TAG_TEXT": "Q9b", "SF_TAG_OWNER_ONLY": "Q9b", "SF_TAG_SURFACES": "Q9",
    "SF_COHORT": "Q1", "SF_RAN_MIN_PCT": "Q1b", "SF_LIST_MIN_PRICE": "Q1", "SF_HOLD_RULE": "Q2",
    "SF_ROUND_STEP": "Q3", "SF_ROUND_LIFTS_TRIGGER": "Q3", "SF_LEVEL": "Q3",
    "SF_PUSH_FAIL": "Q4", "SF_PUSH_WICK_IN_FAIL_BAR": "Q4b", "SF_HELD_OVER_ENTRY": "Q4c",
    "SF_WINDOW_FROM_ET": "Q8", "SF_MAX_DAY_GAIN_PCT": "Q5", "SF_EXIT_RULE": "Q7", "SF_STOP_PCT": "Q6", "SF_REST_EXIT_ET": "Q7",
}
OPEN_HIS_CALL_KEYS = ("SF_LIST_MAX_PRICE", "SF_LIST_MIN_VOLUME", "SF_LIST_MIN_CHANGE_PCT", "SF_LIST_TYPES", "SF_LIST_OTC")   # MINE — == every "(HIS CALL Q#)" tag (Q14)
DEFAULT_7B_KEYS = ("SF_TRIES_PER_NAME", "SF_SPX_SYMBOL", "SF_STOP_MOVES", "SF_GAP_FILL", "SF_METRIC_END",
                   "SF_PASS_CLOSE_ET", "SF_PASS_BUDGET_SEC")   # MINE — == every "(7B)" tag
STATED_KEYS = ("SF_HOLD_FRACTION", "SF_LEVEL", "SF_WINDOW_TO_ET", "SF_MAX_DAY_GAIN_PCT", "SF_PARTIALS", "SF_REST_EXIT_ET",
               "SF_WIN_UP_PCT", "SF_WIN_DOWN_PCT", "SF_FLOAT_MAX", "SF_UP_AT_ENTRY_S3_PCT", "SF_UP_AT_ENTRY_S8_PCT",
               "SF_SPX_DOWN_PCT", "SF_PRICE_BAND", "SF_HIS_WINDOW_FROM_ET")   # MINE — == every SF T / SF D / SF S lead tag (frozen, rev 4)
