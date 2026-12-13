"""🇸🇪 Qullamaggie — his numbers, ONE source (2026-12-13). No logic, no I/O.

Ajay 2026-12-13 (relayed by the workflow task text):
  "https://www.youtube.com/watch?v=HcvYyQx2rfQ Once done can you implement Quallmaggies strategy please"
  "I need his setup with scanners and watch list and find stocks like he does and find other pages where his
   strategies are mentioned"

🔴 Outside Gajjala. Display only — no alert, no lane, no order, no sizing.

Every number below carries a tag (`TAGS`) and, where it is a choice, its HIS CALL number (`HIS_CALL_KEYS`, the spec's
§7 list). Tags: STATED (his blog / FAQ) · STATED-T (his words via the auto-caption transcript) · SECONDARY (interview
notes, the book second-hand, the AI scan summary) · VENDOR · INFERRED (ours — a labelled parameter) · ENGINEERING
(storage / transport, never a rule). Report: reports/Qullamaggie setups scanners and watchlist.md.

House constants are imported BY NAME, never retyped. `chart_maps.qulla_setup` (the pure detector + the one rank) and
the study read every threshold from here at CALL time.
"""
from __future__ import annotations

from chart_maps import high_beta_tab as HB
from sepa import entry_exit as EE
from supply_demand import smc as SMC
from trading import broker_alpaca as BA

MARK = "\U0001F1F8\U0001F1EA"            # 🇸🇪 two code points — HIS CALL #3
TAB_KEY = "qullamaggie"
API_PATH = "/chart-maps/qullamaggie"
TAB_LABEL = f"{MARK} Qullamaggie"

# Ajay's answers 2026-12-13 to the spec's §7 (the value moved from the proposed default where he picked another).
HIS_PICK_FLOORS = "HIS PICK 2026-12-13: viewer range $10–20M / 5–6%, lower edge"
HIS_PICK_TOP = "HIS PICK 2026-12-13: top 2%"

# ── scanners ────────────────────────────────────────────────────────────────────────────────────────────────────
GAIN_LOOKBACKS = (("g1", "1-month", 22), ("g3", "3-month", 67), ("g6", "6-month", 126))  # STATED-T C / lowest low of 22/67/126
TOP_PCT = 2.0                  # STATED "top 1 or 2%" — HIS CALL #4 — HIS PICK 2026-12-13: top 2%
LIST_CAP = 50                  # STATED-T "shouldn't get more than 50" — shown, never auto-tightened (HIS CALL #11)
DVOL_MIN = 10_000_000          # STATED-T — HIS CALL #5 — HIS PICK 2026-12-13: viewer range $10–20M / 5–6%, lower edge
DVOL_N = 20                    # INFERRED ($-volume window unstated) — HIS CALL #6
ADR_N = 20                     # STATED FAQ ADR20
ADR_MIN_PCT = 5.0              # STATED-T — HIS CALL #7 — HIS PICK 2026-12-13: viewer range $10–20M / 5–6%, lower edge
PRICE_MIN = BA.SUB_DOLLAR_LINE  # SECONDARY scan summary "$1" — HIS CALL #8
STORE_TYPES = ("CS", "ADRC")   # INFERRED (his TC2000 "US stocks"; ETFs out) — HIS CALL #9
BASE_PRICE_MIN = BA.SUB_DOLLAR_LINE  # SECONDARY base universe price >= $1 — HIS CALL #30
BASE_SHARES_MIN = 40_000       # SECONDARY base universe volume >= 40k — HIS CALL #30
BASE_DVOL_MIN = 1_500_000      # SECONDARY base universe $-volume >= $1.5M — HIS CALL #30
BASE_ADR_MIN = 2.2             # SECONDARY base universe ADR20 >= 2.2% — HIS CALL #30
P5_N = 5                       # SECONDARY 5-day gainers / losers scans

# ── breakout setup ──────────────────────────────────────────────────────────────────────────────────────────────
LOOKBACK_SESSIONS = GAIN_LOOKBACKS[1][2]   # STATED-T his 3-month = 67 sessions — HIS CALL #12
LEG_MIN_PCT = 30.0             # STATED "30-100%+" — HIS CALL #12
LEG_MAX_SESSIONS = 20          # INFERRED "a few days to a few weeks" — HIS CALL #12
BASE_MIN = 10                  # STATED "2 weeks to 2 months" (book 1-3 weeks = 5-15) — HIS CALL #13
BASE_MAX = 42                  # STATED "2 weeks to 2 months" — HIS CALL #13
SWING_WINDOW = SMC.SWING_WINDOW  # house swing window (3) — INFERRED use — HIS CALL #14
HIGHER_LOWS_MIN = 2            # INFERRED — HIS CALL #14
TIGHT_THIRDS = 3               # INFERRED: last third of the base vs the first third — HIS CALL #15
SURF_ADR_MULT = 1.0            # INFERRED "within about 1 ADR" of a rising 10/20 SMA — HIS CALL #16
SLOPE_BARS = 1                 # INFERRED "rising" = above its value 1 bar ago — HIS CALL #16 / #19
RULE_KEYS = ("leg", "base", "higher_lows", "tightening", "surfing")   # the five sub-rules — HIS CALL #17
VOL_DRY_RATIO = 0.5            # VENDOR Deepvue "-50% weekly volume" (info only, never rated) — HIS CALL #18
VOL_DRY_SESSIONS = 5           # VENDOR Deepvue "weekly" = the last 5 sessions vs the 5 before — HIS CALL #18
TILE_MA_SPECS = (("sma10", "10 SMA", 10, "sma"), ("sma20", "20 SMA", 20, "sma"), ("sma50", "50 SMA", 50, "sma"))  # STATED-T
TILE_CAP = LIST_CAP            # ENGINEERING display cap; counts stay whole — HIS CALL #32
TILE_KEEP = 10                 # ENGINEERING — nightly docs that keep their tiles — HIS CALL #32

# ── plan / skip ─────────────────────────────────────────────────────────────────────────────────────────────────
STOP_ADR_MULT_BREAKOUT = 1.0   # STATED skip if (entry - LOD) > 1.0 x ADR
STOP_ADR_MULT_EP = 1.5         # STATED EP post 1.5 x ADR — HIS CALL #22
EXTENDED_ADR_MULT = 1.0        # STATED-T skip if up more than 1 x ADR on the day — HIS CALL #21
EARNINGS_SKIP_DAYS = EE.PREEARNINGS_BLOCK_DAYS   # house 3 ET calendar days = his "about 3 days" — HIS CALL #20
PARTIAL_FRACS = ("1/3", "1/2")  # STATED sell 1/3 to 1/2 (words) — HIS CALL #23
PARTIAL_DAYS = (3, 5)          # STATED after 3-5 days (words) — HIS CALL #23
TRAIL_SMAS = (10, 20)          # STATED first close under the 10 (beginners) or 20 (words) — HIS CALL #24
RISK_PCT_WORDS = (0.3, 0.5)    # STATED FAQ (words only; nothing is sized) — HIS CALL #39

# ── market ──────────────────────────────────────────────────────────────────────────────────────────────────────
MARKET_SYMBOL = HB.QQQ_ETF     # STATED-T "for me the market is NASDAQ"; QQQ as the proxy is INFERRED — HIS CALL #19
MARKET_FAST = 10               # STATED-T NASDAQ 10 SMA > 20 SMA, both rising — HIS CALL #19
MARKET_SLOW = 20               # STATED-T — HIS CALL #19

# ── EP ──────────────────────────────────────────────────────────────────────────────────────────────────────────
EP_GAP_MIN_PCT = 10.0          # STATED EP post "gap up 10% or more"
EP_PACE_MIN = 20               # STATED EP post "15-20" (setups post 15-30) — HIS CALL #26
EP_ADV_N = 20                  # INFERRED average-volume window — HIS CALL #26
EP_PRIOR_LOOKBACK = 90         # INFERRED (sessions) prior-EP lookback — HIS CALL #28

# ── parabolic ───────────────────────────────────────────────────────────────────────────────────────────────────
PARA_STREAK_MIN = 3            # STATED "3-5+ days in a row"
PARA_LARGE_MIN_PCT = 50.0      # STATED large caps +50-100%+
PARA_SMALL_MIN_PCT = 300.0     # STATED small caps +300-1,000%+
PARA_CAP_SPLIT = 2_000_000_000  # INFERRED large / small split — HIS CALL #30
PARA_LONG_DROP_PCT = 50.0      # STATED "falls 50-60%+" in a few days

# ── study (one source; the study script imports these) ──────────────────────────────────────────────────────────
EVENT_DEDUP_SESSIONS = BASE_MIN  # INFERRED — no new event for a name within this many sessions — HIS CALL #35

# ── derived, never typed ────────────────────────────────────────────────────────────────────────────────────────
RULES_TOTAL = len(RULE_KEYS)
SHORT_MIN_BARS = GAIN_LOOKBACKS[0][2] + 1
SETUP_MIN_BARS = max(LOOKBACK_SESSIONS + LEG_MAX_SESSIONS, ADR_N, TILE_MA_SPECS[-1][2]) + SLOPE_BARS   # = 88

# ── where his strategy is described (the report's catalogue, one dict per table row) ───────────────────────────
SOURCES = (
    {"key": "timeless_setups", "label": "My 3 timeless setups — Kullamägi, 2021-01-08 (upd. 2021-04-28)",
     "url": "https://qullamaggie.com/my-3-timeless-setups-that-have-made-me-tens-of-millions/",
     "kind": "PRIMARY", "reliability": "Highest; canonical rule text"},
    {"key": "ep_post", "label": "How to master a setup: Episodic Pivots — Kullamägi, 2021-11-02",
     "url": "https://qullamaggie.com/how-to-master-a-setup-episodic-pivots/",
     "kind": "PRIMARY", "reliability": "Highest for EPs"},
    {"key": "faq", "label": "FAQ — Kullamägi, c.2021",
     "url": "https://qullamaggie.com/faq/",
     "kind": "PRIMARY", "reliability": "High; 2021-era figures"},
    {"key": "about", "label": "About and Tweetstorms — Kullamägi",
     "url": "https://qullamaggie.com/about/",
     "kind": "PRIMARY", "reliability": "High; mindset, few rules"},
    {"key": "twitch_clips", "label": "Twitch \"Momentum Scan\" and \"EP scan\" clips — Kullamägi",
     "url": "https://www.twitch.tv/qullamaggie/clip/BumblingNiceCobraBloodTrail-Vn7f9ZUtm_upkthy",
     "kind": "PRIMARY", "reliability": "High; not transcribed"},
    {"key": "how_i_scan", "label": "\"How I Scan For Stocks\" stream, via an AI summary",
     "url": "https://www.youtube.com/watch?v=reco7iZfv3Q",
     "kind": "PRIMARY", "reliability": "Numbers via summarizer only"},
    {"key": "sts_playlist", "label": "\"Swing Trading School\" playlist, via auto-caption transcript",
     "url": "https://www.youtube.com/playlist?list=PLV4rgdMPi5CgtRwngmf79U2G5LA066LNa",
     "kind": "PRIMARY", "reliability": "Good but garbled; source video unidentified"},
    {"key": "setup_videos", "label": "Setup and method videos — Kullamägi",
     "url": "https://youtu.be/RTnsckC6Vyw",
     "kind": "PRIMARY", "reliability": "Not reviewed"},
    {"key": "archives", "label": "Twitch, YouTube and X archives — Kullamägi",
     "url": "https://www.twitch.tv/qullamaggie",
     "kind": "PRIMARY", "reliability": "Raw, unindexed"},
    {"key": "cwt212", "label": "Chat With Traders ep. 212 (2021-02-26) with third-party notes",
     "url": "https://chatwithtraders.com/212",
     "kind": "PRIMARY", "reliability": "Good; paraphrase except timestamped quotes"},
    {"key": "stream_notes", "label": "Trading Resource Hub and Retail Traders Repository stream notes",
     "url": "https://tradingresourcehub.substack.com/t/qullamaggie-stream-notes",
     "kind": "SECONDARY", "reliability": "Medium"},
    {"key": "market_wizards", "label": "Market Wizards: The Next Generation (Schwager & Coyle, 2026), read second-hand",
     "url": "https://completetradersedge.com/kristjan-kullamagi-qullamaggie/",
     "kind": "SECONDARY", "reliability": "Strongest outside check on his numbers"},
    {"key": "base_report", "label": "base.report breakout study (2023-04-02)",
     "url": "https://base.report/studies/systematic-backtesting-analysis-breakout-setups",
     "kind": "SECONDARY", "reliability": "Useful; survivorship, no costs"},
    {"key": "stonks", "label": "Stonks Capital parts 1-3 (Niv Goren, 2025)",
     "url": "https://stonkscapital.substack.com/p/systemizing-kullamagis-parabolic",
     "kind": "SECONDARY", "reliability": "Useful; under-specified, no costs"},
    {"key": "deepvue", "label": "Deepvue \"Find Stocks Like Qullamaggie\" (2025-07-25)",
     "url": "https://deepvue.com/?p=13177",
     "kind": "VENDOR", "reliability": "Vendor's own thresholds"},
    {"key": "community_code", "label": "Chartmill EP screen and TradingView scripts (community and vendors)",
     "url": "https://chartmill.com/documentation/stock-screener/technical-analysis-trading-strategies/"
            "494-Mastering-the-Qullamaggie-Episodic-Pivot-Setup-A-Flexible-Stock-Screening-Approach",
     "kind": "VENDOR", "reliability": "Adaptations, not his code (his FAQ links the ADR script)"},
    {"key": "writeups", "label": "Third-party write-ups (FinancialWisdomTV, RTR, pedma7 and others)",
     "url": "https://www.financialwisdomtv.com/post/qullamaggie-breakout-setup-case-study-what-the-top-100-winning-stocks-reveal",
     "kind": "SECONDARY", "reliability": "Orientation only; several invent floors"},
)
OURS = "ours"                  # the source key of an INFERRED / ENGINEERING number (no outside page)
TAG_SET = ("STATED", "STATED-T", "SECONDARY", "INFERRED", "VENDOR", "ENGINEERING")

# name -> (tag, source key). Covers every public constant that holds a number (AST-pinned).
TAGS = {
    "GAIN_LOOKBACKS": ("STATED-T", "sts_playlist"),
    "TOP_PCT": ("STATED", "timeless_setups"),
    "LIST_CAP": ("STATED-T", "sts_playlist"),
    "DVOL_MIN": ("STATED-T", "sts_playlist"),
    "DVOL_N": ("INFERRED", OURS),
    "ADR_N": ("STATED", "faq"),
    "ADR_MIN_PCT": ("STATED-T", "sts_playlist"),
    "PRICE_MIN": ("SECONDARY", "how_i_scan"),
    "STORE_TYPES": ("INFERRED", OURS),
    "BASE_PRICE_MIN": ("SECONDARY", "how_i_scan"),
    "BASE_SHARES_MIN": ("SECONDARY", "how_i_scan"),
    "BASE_DVOL_MIN": ("SECONDARY", "how_i_scan"),
    "BASE_ADR_MIN": ("SECONDARY", "how_i_scan"),
    "P5_N": ("SECONDARY", "how_i_scan"),
    "LOOKBACK_SESSIONS": ("STATED-T", "sts_playlist"),
    "LEG_MIN_PCT": ("STATED", "timeless_setups"),
    "LEG_MAX_SESSIONS": ("INFERRED", OURS),
    "BASE_MIN": ("STATED", "timeless_setups"),
    "BASE_MAX": ("STATED", "timeless_setups"),
    "SWING_WINDOW": ("INFERRED", OURS),
    "HIGHER_LOWS_MIN": ("INFERRED", OURS),
    "TIGHT_THIRDS": ("INFERRED", OURS),
    "SURF_ADR_MULT": ("INFERRED", OURS),
    "SLOPE_BARS": ("INFERRED", OURS),
    "RULE_KEYS": ("INFERRED", OURS),
    "VOL_DRY_RATIO": ("VENDOR", "deepvue"),
    "VOL_DRY_SESSIONS": ("VENDOR", "deepvue"),
    "TILE_MA_SPECS": ("STATED-T", "sts_playlist"),
    "TILE_CAP": ("ENGINEERING", OURS),
    "TILE_KEEP": ("ENGINEERING", OURS),
    "STOP_ADR_MULT_BREAKOUT": ("STATED", "timeless_setups"),
    "STOP_ADR_MULT_EP": ("STATED", "ep_post"),
    "EXTENDED_ADR_MULT": ("STATED-T", "sts_playlist"),
    "EARNINGS_SKIP_DAYS": ("STATED-T", "sts_playlist"),
    "PARTIAL_FRACS": ("STATED", "timeless_setups"),
    "PARTIAL_DAYS": ("STATED", "timeless_setups"),
    "TRAIL_SMAS": ("STATED", "timeless_setups"),
    "RISK_PCT_WORDS": ("STATED", "faq"),
    "MARKET_SYMBOL": ("STATED-T", "sts_playlist"),
    "MARKET_FAST": ("STATED-T", "sts_playlist"),
    "MARKET_SLOW": ("STATED-T", "sts_playlist"),
    "EP_GAP_MIN_PCT": ("STATED", "ep_post"),
    "EP_PACE_MIN": ("STATED", "ep_post"),
    "EP_ADV_N": ("INFERRED", OURS),
    "EP_PRIOR_LOOKBACK": ("INFERRED", OURS),
    "PARA_STREAK_MIN": ("STATED", "timeless_setups"),
    "PARA_LARGE_MIN_PCT": ("STATED", "timeless_setups"),
    "PARA_SMALL_MIN_PCT": ("STATED", "timeless_setups"),
    "PARA_CAP_SPLIT": ("INFERRED", OURS),
    "PARA_LONG_DROP_PCT": ("STATED", "timeless_setups"),
    "EVENT_DEDUP_SESSIONS": ("INFERRED", OURS),
    "RULES_TOTAL": ("INFERRED", OURS),
    "SHORT_MIN_BARS": ("ENGINEERING", OURS),
    "SETUP_MIN_BARS": ("ENGINEERING", OURS),
}

# name -> the spec's §7 HIS CALL number. Every INFERRED / ENGINEERING constant, and every STATED one where his
# sources disagree (or where he picked a value on 2026-12-13).
HIS_CALL_KEYS = {
    "MARK": 3, "TAB_LABEL": 3,
    "TOP_PCT": 4, "DVOL_MIN": 5, "DVOL_N": 6, "ADR_MIN_PCT": 7, "PRICE_MIN": 8,
    "STORE_TYPES": 9, "SHORT_MIN_BARS": 9,
    "LIST_CAP": 11,
    "LOOKBACK_SESSIONS": 12, "LEG_MIN_PCT": 12, "LEG_MAX_SESSIONS": 12, "SETUP_MIN_BARS": 12,
    "BASE_MIN": 13, "BASE_MAX": 13,
    "SWING_WINDOW": 14, "HIGHER_LOWS_MIN": 14,
    "TIGHT_THIRDS": 15,
    "SURF_ADR_MULT": 16, "SLOPE_BARS": 16,
    "RULE_KEYS": 17, "RULES_TOTAL": 17,
    "VOL_DRY_RATIO": 18, "VOL_DRY_SESSIONS": 18,
    "MARKET_SYMBOL": 19, "MARKET_FAST": 19, "MARKET_SLOW": 19,
    "EARNINGS_SKIP_DAYS": 20, "EXTENDED_ADR_MULT": 21, "STOP_ADR_MULT_EP": 22,
    "PARTIAL_FRACS": 23, "PARTIAL_DAYS": 23, "TRAIL_SMAS": 24,
    "EP_PACE_MIN": 26, "EP_ADV_N": 26, "EP_PRIOR_LOOKBACK": 28,
    "BASE_PRICE_MIN": 30, "BASE_SHARES_MIN": 30, "BASE_DVOL_MIN": 30, "BASE_ADR_MIN": 30, "PARA_CAP_SPLIT": 30,
    "TILE_CAP": 32, "TILE_KEEP": 32, "TILE_MA_SPECS": 32,
    "EVENT_DEDUP_SESSIONS": 35,
    "RISK_PCT_WORDS": 39,
}

# name -> his 2026-12-13 answer, where it moved or fixed a value (the docs print these beside the number).
HIS_PICKS = {
    "TOP_PCT": HIS_PICK_TOP,
    "DVOL_MIN": HIS_PICK_FLOORS,
    "ADR_MIN_PCT": HIS_PICK_FLOORS,
}


def _plain(v):
    """Tuples -> lists (recursively) so the payload is JSON as-is."""
    if isinstance(v, (tuple, list)):
        return [_plain(x) for x in v]
    return v


def thresholds() -> dict:
    """Every tagged constant by name, read NOW (a monkeypatched value shows), for the payload — the FE never types a
    number."""
    g = globals()
    return {name: _plain(g[name]) for name in TAGS}
