"""🥇 Luk weekly context — every research parameter of `weekly.py` (BUILD SPEC entry-quality 2026-12-23 §5 A1).

DISPLAY ONLY. Nothing here triggers a short, gates a push, sizes or orders. Weekly weakness is evidence for his manual
pre-open review ("I don't have a particular scans for the shorts" -XRflzsd2H0 [2:14:02]); the ranked list and every
numeric definition below are OURS, never his, and NOTHING here is measured — every value is labelled UNMEASURED.

Provenance tag on each assignment line (tests/test_luk_weekly_2026_12_23.py::test_thresholds_are_named_params reads
them): the cite of his words or the constant it is derived from by name, or MINE plus the spec §8 HIS CALL number, and
the word UNMEASURED. Other modules IMPORT these, never retype one.
"""
from __future__ import annotations

from chart_maps.luk import constants as LC

# ── switches (both default OFF; flipping either is HIS CALL) ─────────────────────────────────────────────────────
LUK_WEEKLY_ON = False                       # MINE (HIS CALL #2) — the brief: prototype off until tested; False = no weekly key written, no split read, no step 7c. UNMEASURED
LUK_HALF_DAY_CLOSE_ON = False               # MINE (HIS CALL #28) — the brief's calendar item: `daily.close_epoch` reads `reaction.rth_close_time` (13:00 on HALF_DAYS) only when True; it also moves the 🏁 settle (`ledger.py:493`). UNMEASURED

# ── the weekly bars ──────────────────────────────────────────────────────────────────────────────────────────────
LUK_WK_EMAS = (LC.LUK_WEEKLY_EMA, LC.LUK_SHORT_PULLBACK_EMAS[1])   # 9 = LUK -XRflzsd2H0.txt:220 [0:08:54] "above the weekly 9MA" (LC.LUK_WEEKLY_EMA); 21 MINE (HIS CALL #3) by analogy to his 9/21 pair (LC.LUK_SHORT_PULLBACK_EMAS). UNMEASURED
LUK_WK_RVOL_WEEKS = LC.LUK_AVG_VOL_SESSIONS  # MINE (HIS CALL #4) — his "10D" (LC.LUK_AVG_VOL_SESSIONS) is days; 10 complete weeks here by analogy. UNMEASURED
LUK_WK_RVOL_BASIS = "per_session"           # MINE (HIS CALL #34) — week volume ÷ its sessions vs the same over the prior LUK_WK_RVOL_WEEKS complete weeks (a 4-day holiday week is not low volume); "total" = the raw week sum. UNMEASURED
LUK_WK_RVOL_BASES = ("per_session", "total")   # MINE (HIS CALL #34) — the two bases `weekly.py` knows; any other value serves no rvol. UNMEASURED

# ── change of character (components, never a grade) ─────────────────────────────────────────────────────────────
LUK_WK_RVOL_MIN = 1.0                       # MINE (HIS CALL #35) — "elevated volume" = rvol strictly above its own average; his "the volume starting to increase" -XRflzsd2H0 [1:22:23] names no number. UNMEASURED
LUK_WK_RANGE_PRIOR_WEEKS = 1                # MINE (HIS CALL #35) — "bear range expansion" = the last complete week's range over the max range of this many prior complete weeks, closing under its open. UNMEASURED
LUK_WK_CLOSE_DETERIORATION = ("below_prior_low", "below_w9")   # MINE (HIS CALL #35) — the close-deterioration rules: under the prior complete week's low / under the weekly LC.LUK_WEEKLY_EMA EMA. UNMEASURED
LUK_WK_CLOSE_DETERIORATION_MODE = "any"     # MINE (HIS CALL #35) — "any" of LUK_WK_CLOSE_DETERIORATION ("all" = every one). UNMEASURED
LUK_WK_EXT_ADR_MULT = None                  # MINE (HIS CALL #6) — "extended before": value only (ok None) while None; LC.LUK_PARABOLIC_ADR_MULT = 10 is from ONE gold trade and is not reused. UNMEASURED

# ── failed weekly breakout ───────────────────────────────────────────────────────────────────────────────────────
LUK_WK_RESIST = "horizon_high"              # MINE (HIS CALL #5) — our definition of his "a daily or like a weekly um resistance level" -XRflzsd2H0 [1:32:28]: the max high of the prior complete weeks in the frame. UNMEASURED
LUK_WK_RESIST_MIN_WEEKS = max(LUK_WK_EMAS)  # derived by name, MINE (HIS CALL #36) — the longest weekly EMA (21): fewer prior complete weeks → no level. UNMEASURED
FB_DEFINITION = "wk_fb_v1: high above the prior complete weeks' high, close at/under it"   # MINE — the served definition string of LUK_WK_RESIST "horizon_high" (spec A1, verbatim). UNMEASURED

# ── tier history ─────────────────────────────────────────────────────────────────────────────────────────────────
LUK_WK_TIER_MIN_BARS = max(LC.LUK_TIER_EMAS)   # derived by name (HIS CALL #36) — the 150 EMA span of `tiers.tier_of`: a day is judged only with this many bars before it. UNMEASURED

# ── sector / bench / relative performance ────────────────────────────────────────────────────────────────────────
LUK_WK_REL_WINDOWS = ("1w", LC.LUK_PERF_1M_SESSIONS)   # MINE (HIS CALL #7) — one complete week + his frame "Perf % 1M" (LC.LUK_PERF_1M_SESSIONS = 21 sessions, MINE #10). UNMEASURED
LUK_WK_SECTOR_ETFS = (("semiconductor", LC.LUK_SHORT_ETFS_HIS[0]), ("gold", LC.LUK_SHORT_ETFS_HIS[1]))   # MINE (HIS CALL #8) — industry substring → his own ETF (SOXX -XRflzsd2H0 [1:33:51], GDX [2:18:56]; LC.LUK_SHORT_ETFS_HIS); else rotation.tracker.SECTOR_ETF by GICS sector. The industry strings are VERIFY-LIVE. UNMEASURED
LUK_WK_BENCH = LC.LUK_INDEX_SYMBOLS[0]      # LUK VKNEJA5r8zw.txt:4809-4818 [3:47:19] "cues and IWM" (QQQ, LC.LUK_INDEX_SYMBOLS); SPY not added (HIS CALL #9). UNMEASURED

# ── liquidity / the watchlist (read by run.py step 7c, A3) ───────────────────────────────────────────────────────
LUK_WK_LIQUID_MIN_USD = LC.LUK_WATCH_PXVOL_SPLIT_USD[0]   # LUK -XRflzsd2H0.txt:2938-2940 [2:11:39] "between 100 to 500 million dollar volume" — his lower band; using it as a cut is MINE (HIS CALL #10). UNMEASURED
LUK_WK_RANK_KEY = ("liquid", "former_lead", "failed_weekly_breakout", "deterioration_n", "adv_usd")   # MINE (HIS CALL #11) — the ranking order, no score. UNMEASURED
LUK_WK_WATCH_MAX = LC.LUK_SHORT_SHORTLIST_MAX   # derived by name — LC.LUK_SHORT_SHORTLIST_MAX (25, MINE #38). UNMEASURED
LUK_WK_WARM_PRIOR_WATCH = True              # MINE (HIS CALL #37) — the brief's "warm their daily facts": the prior session's watchlist names at the tail of the warm order; acts only when LUK_WEEKLY_ON. UNMEASURED

WK_VERSION = 1                              # MINE — the schema version of `weekly.context`
