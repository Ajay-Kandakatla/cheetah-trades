"""Research context (rc1) — EVERY number of the spec in one place (WP-1, spec 2026-12-24 §5, critique C31).

RESEARCH ONLY. Nothing in the app imports this package; nothing here is a gate, a filter, a score or an A+ rule. Every
threshold below is an UNMEASURED research hypothesis.

Tags (`TAGS[name]`), one per public constant (a test pins that none is missing):
  MINE          the spec author's number (spec §6 #11) — UNMEASURED, his call to change
  HYP           accepted by Ajay 2026-12-24 14:44 CT as a research hypothesis (spec §6 #4 / #6) — still UNMEASURED
  SPEC §x       a structural number of the spec (a window, a format, a count of draws)
  SOURCE f:n    imported from the module that already owns it — NEVER retyped here

Observed latencies (§4.4a) and order sizes (§4.5) are DATA, not constants: only the quantile POINTS live here; the
values are recomputed from stored rows at the freeze. Later packages import this module and never edit it.
"""
from __future__ import annotations

from datetime import date
from typing import Dict

from chart_maps.gajjala import constants as _GC
from chart_maps.gajjala_watch import constants as _GWC
from market_hours.reminder import ALL_HOLIDAYS as _ALL_HOLIDAYS
from rotation import tracker as _ROT
from scalping import costs as _COSTS

# ── row shape / versions (§2) ──────────────────────────────────────────────────────────────────────────────────────
RC_VERSION = "rc1"
STATES = ("ok", "null")
KINDS = ("measured", "derived", "copied", "subjective")
CAPTURE_MODES = ("rebuilt", "live")
CAPTURE_MODE_BUILT = "rebuilt"                       # `live` = HIS CALL #1, NOT approved 2026-12-24
NULL_REASONS = (
    "no_cached_frame", "bar_not_final", "missing_anchor", "missing_end", "short_history", "split_suspect",
    "sector_unmapped", "etf_missing", "peers_thin", "stale", "no_closed_base", "zero_volume", "zero_range",
    "zero_median", "ema_warmup", "half_day", "minutes_not_cached", "read_not_reproduced", "engine_not_landed",
    "no_quote", "stale_quote", "quote_no_timestamp", "quote_crossed", "zero_risk", "invalid_stop",
    "no_obstacle_found", "not_covered", "not_captured_live", "feed_not_landed", "borrow_unknown", "cost_unknown",
    "subjective_not_measured",
)
CLOSED_BASIS_AFTER_CLOSE = "written_after_close"     # = MCP spec §2.0 rule 6 wording
CLOSED_BASIS_NOT_PROVABLE = "not_provable"           # = MCP spec §2.0 rule 6 wording
SEGMENT_PRE_BODY_CLOSE = "pre_body_close"            # §2.6: a row without `break_on`
EVENT_ID_FORMATS = {                                 # = MCP spec §2.2 (join key; WP-5 pins it)
    "gajjala": "gg:alert:{_id}",
    "luk_long": "luk:alert:{_id}",
    "luk_short": "luk:short:{_id}",
}
GG_SIGNAL_PREFIX = "GG:"                             # §4.4a: `GG:` rows only
GG_NON_SIGNAL_PREFIXES = ("GGD:", "GGX:", "GGS:")    # WP-5: volume-dried and cross rows are never signals
SUBJECTIVE_FIELDS_GG = ("gg.organic_pullback", "gg.clean_look", "gg.explosive_look")
RESEARCH_ONLY_LINE = "research only, unmeasured, not a reason to take or skip"   # §2.7 (HIS CALL #9 wording)
PEER_POOL_LABEL_GG = "large-cap peers, not low-float peers"                       # §2.3
AS_OF_TODAY = "today"                                # §2.3: `sector_label_as_of` / `peer_list_as_of` on rebuilt rows

# ── time rules (§2.2) ──────────────────────────────────────────────────────────────────────────────────────────────
BAR_SETTLE_SEC = _GC.BAR_SETTLE_SEC                  # SOURCE chart_maps/gajjala/constants.py:201
CALENDAR_FIRST_YEAR = min(int(d[:4]) for d in _ALL_HOLIDAYS)   # SOURCE market_hours/reminder.py:33 (2025)
CALENDAR_LAST_YEAR = max(int(d[:4]) for d in _ALL_HOLIDAYS)    # SOURCE market_hours/reminder.py (2027)
CALENDAR_FIRST_DAY = date(CALENDAR_FIRST_YEAR, 1, 1)
CALENDAR_LAST_DAY = date(CALENDAR_LAST_YEAR, 12, 31)

# ── market context (§2.3) ──────────────────────────────────────────────────────────────────────────────────────────
INDEX_BENCHMARKS = ("SPY", "QQQ", "IWM")             # request item 1
MAIN_BENCHMARK = {"gajjala": "IWM", "luk": "QQQ"}   # §6 #6
EXCESS_WINDOWS = (5, 20)                             # request item 1; §6 #6 "20 sessions here against 21 elsewhere"
MKT_TREND_EMAS = (9, 21, 50)                         # §2.3 `mkt.*.trend`
BETA_SESSIONS = 60                                   # §6 #11
BETA_BENCH = "QQQ"                                   # §2.3 `rs.beta_60`
PEERS_MIN = _ROT.MIN_COHORT_N                        # SOURCE rotation/tracker.py:156 (8)
SECTOR_ETF_OVERRIDES = {"semiconductors": "SOXX", "gold": "GDX"}   # §6 #6 — industry basis only once EQ lands (WP-4)
SECTOR_EMA = 50                                      # §2.3 `sector.below_50`

# ── Luk flags (§2.4) ───────────────────────────────────────────────────────────────────────────────────────────────
LUK_EMAS = (9, 21, 50, 150)                          # §2.4 `luk.ema{9,21,50,150}`
PRIOR_LEADER_SESSIONS = 252                          # §6 #11
WK_FB_MAX_WEEKS_SINCE = 4                            # §6 #11 (S2)

# ── Gajjala measurements (§2.5) ────────────────────────────────────────────────────────────────────────────────────
RVOL_SAME_CLOCK_SESSIONS = 20                        # §6 #11
RVOL_SAME_CLOCK_MIN_SESSIONS = 10                    # §6 #11 (fewer than 10 of 20 → null)
PSY_LEVELS = _GC.PSY_LEVELS                          # SOURCE chart_maps/gajjala/constants.py:127 (1 / 5 / 10)

# ── execution block (§3.2) ─────────────────────────────────────────────────────────────────────────────────────────
QUOTE_MAX_AGE_SEC = 60                               # §6 #11 — older than this at P → `stale_quote`
ADV_SESSIONS = 50                                    # §3.2 `adv_usd_50`

# ── outcomes (§3.4) ────────────────────────────────────────────────────────────────────────────────────────────────
HORIZONS_MIN = (5, 15, 30, 60)                       # §6 #4 (+ the actual regular close)
HORIZON_CLOSE = "close"                              # §6 #4
LUK_HORIZON_SESSIONS = (1, 5, 10)                    # §6 #4 (closes of D+1, D+5, D+10)
OUTCOME_BAR_MIN = 1                                  # §3.4: 1-minute bars
FAILED_FT_BAR_MIN = 5                                # §6 #4: first 5-minute close back through the trigger
APLUS_WINNER_PCT = _GWC.RUNNERS_SEAT_APLUS_PCT       # SOURCE chart_maps/gajjala_watch/constants.py:342 (+15%)
LEDGER_R_MULT = _GC.LEDGER_R_MULT                    # SOURCE chart_maps/gajjala/constants.py:238 (+1R exit)

# ── data windows (§4.2) ────────────────────────────────────────────────────────────────────────────────────────────
OLDER_START = date(2025, 2, 3)                       # §4.2: first usable session on or after
OLDER_END = date(2025, 10, 14)                       # §4.2
DEV_START = {"gajjala": date(2025, 10, 15), "luk": date(2026, 11, 2)}   # §4.2
LUK_SHORT_FIRST_DAY = date(2026, 12, 23)             # §4.2: forward only
FINAL_READ_DATE = date(2027, 6, 30)                  # §6 #5
USABLE_PRIOR_SESSIONS = {"beta": 60, "excess": 20}   # §4.2
MATCH_MIN_FOUND = 0.90                               # §6 #11 — under this OLDER is not run

# ── tests, cuts, coverage, verdicts (§4.3, §4.7, §4.8) ─────────────────────────────────────────────────────────────
TESTS = {                                            # §6 #11 — field, keep direction
    "gajjala_long": (("G2", "extension_r", "low"), ("G3", "obstacle_r", "high"), ("G5", "rs.excess_20.iwm", "high")),
    "luk_long": (("L2", "extension_r", "low"), ("L3", "rs.excess_20.qqq", "high")),
    "luk_short": (("S1", "luk.prior_leader", True), ("S2", "luk.wk_failed_breakout", True),
                  ("S3", "sector.below_50", True)),
}
ALPHA_PER_COHORT = 0.05                              # §6 #11 equal split by cohort, Holm inside
CUT_MIN_ROWS = 100                                   # §6 #11 — median cut on ≥ 100 body-close rows
COVERAGE_MIN_ARM = 0.20                              # §6 #11
COVERAGE_MAX_NULL = 0.40                             # §6 #11
RECORDING_ONLY_GAP_R = 0.5                           # §6 #11 / #12
RANDOM_REMOVALS = 10000                              # §4.7
POWER = 0.80                                         # §4.8
CLUSTER_INFLATION_GUESS = 1.5                        # §4.8 MINE — to be replaced by the DEV clustering
CONCENTRATION_TOP_N = 3                              # §4.6 #7
PRICE_SPLIT_USD = 1.0                                # §4.6: under / over $1
VERDICT_WORDS = ("EDGE", "COST EFFECT", "PAYS", "NULL", "INVERTED", "TOO SMALL")   # §4.7 — study report only
KEEP_DROP_WORDS = ("kept", "dropped", "keep", "drop", "filtered_out", "filtered out")   # §2.7 — never in a row

# ── trade model, latency, costs (§4.4, §4.4a, §4.5) ────────────────────────────────────────────────────────────────
FILL_DELAY_QUANTILES = (10, 25, 50, 75, 90)          # §4.4 — points of the OBSERVED distribution, never the values
LATENCY_REPORT_QUANTILES = (10, 50, 90)              # §4.4a / §4.6 #6
FILL_QUOTE_WAIT_SEC = 60                             # §4.4 MINE — wait at most this long for a quote
ORDER_SIZE_QUANTILES = (10, 50, 90)                  # §4.5 — of `gajjala_lane.notional` (data); p50 primary
ORDER_SIZE_PRIMARY_Q = 50                            # §4.5
SLIP_DEPTH_MULT = 1.0                                # §4.5 MINE — UNMEASURED
SLIP_VOLUME_MULT = 1.0                               # §4.5 MINE — UNMEASURED
SLIP_VOLUME_BARS = 5                                 # §4.5: last five closed 1-minute bars before the fill
SENS_FIXED_DELAY_SEC = 30                            # §4.5 sensitivity row (1): the old fixed assumption, ONE row
SENS_FIXED_BPS_PER_SIDE = _COSTS.DEFAULT_SLIPPAGE_BPS_PER_SIDE   # SOURCE scalping/costs.py:27 (5 bps)

# ── where it runs (§3.1, §4.10) ────────────────────────────────────────────────────────────────────────────────────
STORE_DIR = "/Users/ajay/clinet-test/eod-audits/research-context"           # §3.1 append-only JSONL chain
STUDY_OUT_DIR = "/Users/ajay/clinet-test/eod-audits/research/2026-12-24_research_context"   # WP-6
COMPUTE_MEM = "512m"                                 # §3.1 throwaway container
COMPUTE_CPUS = 1                                     # §3.1
EXIT_VERIFY_BROKEN = 2                               # §3.1 `verify`
EXIT_SCOPE_NOT_APPROVED = 3                          # §4.10
SCOPE_NOT_APPROVED = "scope_not_approved"            # §4.10

# Imported lazily (PEP 562): `scripts/gajjala_study.py` pulls the detectors, too heavy for a constants module.
_LAZY = {
    "MIN_CLUSTERS": ("scripts.gajjala_study", "MIN_CLUSTERS"),   # SOURCE scripts/gajjala_study.py:167 (20)
    "BOOT_DRAWS": ("scripts.gajjala_study", "BOOT_DRAWS"),       # SOURCE scripts/gajjala_study.py:165 (2,000)
    "CI_PCT": ("scripts.gajjala_study", "CI_PCT"),               # SOURCE scripts/gajjala_study.py:169 (95%)
}


def __getattr__(name: str):
    spec = _LAZY.get(name)
    if spec is None:
        raise AttributeError(name)
    import importlib
    return getattr(importlib.import_module(spec[0]), spec[1])


_SRC = "SOURCE "
TAGS: Dict[str, str] = {
    "RC_VERSION": "SPEC §2", "STATES": "SPEC §2.1", "KINDS": "SPEC §2.1", "CAPTURE_MODES": "SPEC §3.1",
    "CAPTURE_MODE_BUILT": "SPEC §3.1 (live = HIS CALL #1, not approved)", "NULL_REASONS": "SPEC §2.1",
    "CLOSED_BASIS_AFTER_CLOSE": "SPEC §2.2 #4 (MCP rule 6)", "CLOSED_BASIS_NOT_PROVABLE": "SPEC §2.2 #4 (MCP rule 6)",
    "SEGMENT_PRE_BODY_CLOSE": "SPEC §2.6", "EVENT_ID_FORMATS": "SPEC §1.2 (MCP §2.2)",
    "GG_SIGNAL_PREFIX": "SPEC §4.4a", "GG_NON_SIGNAL_PREFIXES": "SPEC §5 WP-5", "SUBJECTIVE_FIELDS_GG": "SPEC §2.5",
    "RESEARCH_ONLY_LINE": "SPEC §2.7", "PEER_POOL_LABEL_GG": "SPEC §2.3", "AS_OF_TODAY": "SPEC §2.3",
    "BAR_SETTLE_SEC": _SRC + "chart_maps/gajjala/constants.py:201",
    "CALENDAR_FIRST_YEAR": _SRC + "market_hours/reminder.py:33", "CALENDAR_LAST_YEAR": _SRC + "market_hours/reminder.py",
    "CALENDAR_FIRST_DAY": _SRC + "market_hours/reminder.py:33", "CALENDAR_LAST_DAY": _SRC + "market_hours/reminder.py",
    "INDEX_BENCHMARKS": "SPEC §1.1 (request item 1)", "MAIN_BENCHMARK": "HYP §6 #6",
    "EXCESS_WINDOWS": "HYP §6 #6 (request item 1)", "MKT_TREND_EMAS": "SPEC §2.3", "BETA_SESSIONS": "MINE §6 #11",
    "BETA_BENCH": "SPEC §2.3", "PEERS_MIN": _SRC + "rotation/tracker.py:156", "SECTOR_ETF_OVERRIDES": "HYP §6 #6",
    "SECTOR_EMA": "SPEC §2.3", "LUK_EMAS": "SPEC §2.4", "PRIOR_LEADER_SESSIONS": "MINE §6 #11",
    "WK_FB_MAX_WEEKS_SINCE": "MINE §6 #11", "RVOL_SAME_CLOCK_SESSIONS": "MINE §6 #11",
    "RVOL_SAME_CLOCK_MIN_SESSIONS": "MINE §6 #11", "PSY_LEVELS": _SRC + "chart_maps/gajjala/constants.py:127",
    "QUOTE_MAX_AGE_SEC": "MINE §6 #11", "ADV_SESSIONS": "SPEC §3.2", "HORIZONS_MIN": "HYP §6 #4",
    "HORIZON_CLOSE": "HYP §6 #4", "LUK_HORIZON_SESSIONS": "HYP §6 #4", "OUTCOME_BAR_MIN": "SPEC §3.4",
    "FAILED_FT_BAR_MIN": "MINE §6 #4", "APLUS_WINNER_PCT": _SRC + "chart_maps/gajjala_watch/constants.py:342",
    "LEDGER_R_MULT": _SRC + "chart_maps/gajjala/constants.py:238", "OLDER_START": "SPEC §4.2",
    "OLDER_END": "SPEC §4.2", "DEV_START": "SPEC §4.2", "LUK_SHORT_FIRST_DAY": "SPEC §4.2",
    "FINAL_READ_DATE": "MINE §6 #5", "USABLE_PRIOR_SESSIONS": "SPEC §4.2", "MATCH_MIN_FOUND": "MINE §6 #11",
    "TESTS": "MINE §6 #11", "ALPHA_PER_COHORT": "MINE §6 #11", "CUT_MIN_ROWS": "MINE §6 #11",
    "COVERAGE_MIN_ARM": "MINE §6 #11", "COVERAGE_MAX_NULL": "MINE §6 #11", "RECORDING_ONLY_GAP_R": "MINE §6 #11",
    "RANDOM_REMOVALS": "SPEC §4.7", "POWER": "SPEC §4.8", "CLUSTER_INFLATION_GUESS": "MINE §4.8",
    "CONCENTRATION_TOP_N": "SPEC §4.6", "PRICE_SPLIT_USD": "SPEC §4.6", "VERDICT_WORDS": "SPEC §4.7",
    "KEEP_DROP_WORDS": "SPEC §2.7", "FILL_DELAY_QUANTILES": "SPEC §4.4", "LATENCY_REPORT_QUANTILES": "SPEC §4.4a",
    "FILL_QUOTE_WAIT_SEC": "MINE §4.4", "ORDER_SIZE_QUANTILES": "SPEC §4.5", "ORDER_SIZE_PRIMARY_Q": "SPEC §4.5",
    "SLIP_DEPTH_MULT": "MINE §4.5", "SLIP_VOLUME_MULT": "MINE §4.5", "SLIP_VOLUME_BARS": "SPEC §4.5",
    "SENS_FIXED_DELAY_SEC": "SPEC §4.5 sensitivity row (old fixed assumption)",
    "SENS_FIXED_BPS_PER_SIDE": _SRC + "scalping/costs.py:27", "STORE_DIR": "SPEC §3.1", "STUDY_OUT_DIR": "SPEC §5 WP-6",
    "COMPUTE_MEM": "SPEC §3.1", "COMPUTE_CPUS": "SPEC §3.1", "EXIT_VERIFY_BROKEN": "SPEC §3.1",
    "EXIT_SCOPE_NOT_APPROVED": "SPEC §4.10", "SCOPE_NOT_APPROVED": "SPEC §4.10",
    "MIN_CLUSTERS": _SRC + "scripts/gajjala_study.py:167", "BOOT_DRAWS": _SRC + "scripts/gajjala_study.py:165",
    "CI_PCT": _SRC + "scripts/gajjala_study.py:169",
}
