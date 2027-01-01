"""Every number the high-beta extension adds (prereg.md, 2027-01-01). Everything else is the parent's, read from it by name: `PK` =
studies.luk_mod.const, `B` = studies.st_cross.const, `V` = short_term_cross.vendor. No cut point is fitted here or in any stage.

SOURCES = numbers copied from the app, because the study may load no app module; a test reads each cited line.
"""
from __future__ import annotations

from typing import NamedTuple

from studies.luk_mod import const as PK
from studies.st_cross import const as B

STUDY = "2027-01-01_luk_modified_high_beta"
CONTAINER = "lukmodhb-study"

# ── the cohorts (prereg §3) ─────────────────────────────────────────────────────────────────────────────────────
LOOKBACK, BETA_DP, BENCH = 252, 2, "SPY"
B15_MIN, B20_MIN, TOP_PCT, ADR_MIN = 1.5, 2.0, 20.0, 5.0
COHORTS = ("B15", "B20", "BT20", "ADR5")

# ── the arms and the cells (prereg §6) ──────────────────────────────────────────────────────────────────────────
ARMS = tuple(f"{z}_{s}_conf" for z in ("S", "W", "N", "D", "ND", "PT") for s in ("bull", "bear"))
BASE, TQ, TQ20 = "ND_bull_conf", "TQ_ND_bull_conf", "TQ20_ND_bull_conf"
BEAR = "ND_bear_conf"
TREND_SLOW = 20                                                       # TQ20: only the EMA50 slope gets longer


class Row(NamedTuple):
    """One headline row. `match` = the limit on the 20-session return of a control; `label` = always printed with it."""
    key: str
    cohort: str
    arm: str
    h: int
    match: str
    label: str


HEADLINES = (Row("H1", "B15", BASE, 10, "parent", "Ajay's limits"),
             Row("H2", "B15", BASE, 10, "ret30", "relaxed match, chosen on counts only before any outcome"))
HEAD_COHORT, HEAD_H = HEADLINES[0].cohort, HEADLINES[0].h
LEVEL_HEADLINE = PK.LEVEL_PRIMARY                                     # 97.5, each
RET30 = B.MATCH_ADR_SD                                                # 0.30, the parent's limit for ADR% used again
N_HEADLINES = 4                                                       # two of the parent, two here: the 98.75% line
PRIMARY_LINE = r"^PRIMARY_ROW: (H1|H2)$"                              # read from prereg.md, exactly one match
N_TQ_ADDS = len(COHORTS) * len(PK.HORIZONS)
N_OTHER_CELLS = len(COHORTS) * (len(ARMS) + 1) * len(PK.HORIZONS) - 1 + N_TQ_ADDS         # 167

# ── what is read beside them ────────────────────────────────────────────────────────────────────────────────────
REGIME_BARS = 200                                                     # sepa/market_regime.py:73 rolling(200)
MIN_STOP_ATR, FLOOR_USD, FLOOR_PCT = 0.5, 0.02, 0.2                   # chart cases only (prereg §9)
MARK_MAX = B.BALANCE_MAX                                              # 0.10: marks beta and stop width; also "contraction copied"
WORST_SAME = "stop_same_low"                                          # the exits of `stop_same`, filled at that bar's low

# ── the made-up market (prereg §7) ──────────────────────────────────────────────────────────────────────────────
LEAN_SEEDS, LEAN_NO_WORD = tuple(range(1, 21)), 2                     # 2 or more words in 20 worlds: that row has no word
LEAN_SE = 2                                                           # the lean leg and the lean sentence
LEAN_DRAWS, LEAN_SETS = 1000, 40
SHAPE_SEEDS = (101, 102)                                              # the only seeds used to shape the made-up market
SHAPE_REAL = {"b15": 20.7, "b20": 7.5, "adr5": 25.0, "stop_b15": 10.3, "range_gap": -0.20, "stop_gap": -0.06}   # critic's counts

# What the planner counted for BASE at 10 sessions: {cohort: (signals earlier, later, later after thinning, share matched)}. The first
# three must come out equal in `size`; the share may move by a few tenths of a point.
PLAN = {"B15": (12896, 23046, 18694, 0.615), "B20": (1949, 8099, 6610, 0.342), "BT20": (19203, 22353, 18172, 0.605), "ADR5": (21040, 27280, 22421, 0.727)}

# ── the parent, pinned ──────────────────────────────────────────────────────────────────────────────────────────
PARENT_SEEN = "+0.02% a trade over matched names, −0.07 to +0.12 by date (all names; the parent, already seen)"
PARENT_CUTS = "9f920df30fbe915a2da2221517d963a7f1f24dd7730d1281f0ebeba2507466d1"
PARENT_EVENTS = "cc7f6ee5f71fb09d75b2a1126d5e72f0b3f4786bd1df5973f84f5a2db94ef720"
PARENT_SHA = {
    "short_term_cross/__init__.py": "599793dca6a056aee7a76226095da2c7d934ba546364367e1ff63774ab6d70d6",
    "short_term_cross/engine.py": "d0491f62540b28a1129bc96997603c6f6299431624b2d2ae67eb9ed59f55ae3a",
    "short_term_cross/groups.json": "d40ac8e1dacdc6f45e93e52118ad05d44a1e98119f7a43faa4a35a5d89e22ccb",
    "short_term_cross/vendor.py": "9fcc9bc4b9c2f5829decc71a137ebfd5524a17b5c66061c84159061fbeb8fdcc",
    "studies/luk_mod/__init__.py": "51da1c464094364e44ecc6da3fe17bb4655240ab6db024f9d334f107ff5d87a6",
    "studies/luk_mod/cases.py": "b5142680553b93e916557a4105c651f2703eb8b552f1cdab11922a50cb6a1c70",
    "studies/luk_mod/const.py": "45c28f367717dce54756fac572dd7145630fb7e504c23fe2168efd9e6b6739b2",
    "studies/luk_mod/controls.py": "4f5707d2c1b8e988b2e639da8acf0f6c1cf1e0480dce12bc0e9cc616c50a0002",
    "studies/luk_mod/events.py": "caced1f1937c91cb106b9003e741c88d859559f145a418b304181412e57c32fc",
    "studies/luk_mod/formula.py": "8a4d06ba85335d6e5090dc6aee25734421d394c9552a2b9e99c7d479d84ec810",
    "studies/luk_mod/outcomes.py": "804cf6fdac53d64dc2e9e9bdb6a463edd3dab2a348fb027fa5896c6fd730b0fe",
    "studies/luk_mod/report.py": "a2703459bfcecadefed78cdd46c61c89feec161db285b41aa0e7cadb727c772d",
    "studies/luk_mod/run.py": "aebb71276d4fa5ff4950be93eb70648e09fbb55a354476fba763be4083fcb4d6",
    "studies/luk_mod/stats.py": "532b636e6de4823b88096a388fc645ce7a214b8e947cbadb058e01a98e0df172",
    "studies/luk_mod/verdict.py": "101ecb6aa55cf36fd0a22467ce55eee97ef28dcd1a4f0748a0ce6c8934d19ee9",
    "studies/luk_mod/walk.py": "55cc2ed8cb549a07e10184185d0ee88996dc3f835f56f5d89cbb3c4555ab7b15",
    "studies/st_cross/__init__.py": "e261d66b10f9ded42047ee14c11863957d1ed048f892e958a0a7c4295cf80c04",
    "studies/st_cross/const.py": "9b714c2c148d65e89f769906e1d1844b99ba06e715fe60e4ce3a665b0613ce74",
    "studies/st_cross/controls.py": "d5a618c202b2aa986595c9d6748c2a2dd79e86b794a2eb0633355209e5dd9b49",
    "studies/st_cross/events.py": "93b4206ca80f266ade5948b5538bc8192ef3ad7838377bbc4d8e07d429825647",
    "studies/st_cross/outcomes.py": "d20ad064e8cfe08ee9c10c900ab8423557b43d0226dc2f150005837c194540c2",
    "studies/st_cross/report.py": "7e7ac1f799bf0160e5c442efa446cdffab1b8dcf97ab698c59b3758cd5848aec",
    "studies/st_cross/run.py": "ef82463d1f62c3f12db2e98baea761b14e7f5a705a4b2a0a698e68a9e7510179",
    "studies/st_cross/stats.py": "6608d073cf0f35dd163e9d9a57522de9cc7d1af0a1d65572cb1ffa40722b1f24",
    "studies/st_cross/verdict.py": "5098351ba74e82d7e5f816848b1122b6f0d6b8898ca45b586880c84d3a365f5a",
}

# {name here: (file under backend/, line, name there)}
SOURCES = {
    "BENCH": ("sepa/beta.py", 29, "MARKET_ETF"),
    "LOOKBACK": ("sepa/beta.py", 30, "BETA_LOOKBACK"),
    "B15_MIN": ("chart_maps/high_beta_tab.py", 102, "B15_MIN"),
    "B20_MIN": ("chart_maps/high_beta_tab.py", 103, "B20_MIN"),
    "TOP_PCT": ("chart_maps/high_beta_tab.py", 104, "TOP_PCT"),
    "MIN_STOP_ATR": ("supply_demand/smc.py", 93, "MIN_STOP_ATR"),
}
