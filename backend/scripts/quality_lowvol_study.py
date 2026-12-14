"""Quality + low-vol measure-study — the ARITHMETIC half (QS) and the CLI.

THE ASK (Ajay picked 'Quality + low-vol' 12-11 for a new Chart Maps tab): measure it on OUR data before
it reaches a board — a LONG-ONLY, monthly-rebalanced US-equity portfolio from (a) QUALITY = gross
profit / total assets on fundamentals as originally filed (filing_date <= formation), (b) LOW VOL =
trailing 252-day stdev of daily returns, (c) the COMBINATION (mean of the two cross-sectional ranks);
side by side with Q alone, LV alone, the equal-weight eligible universe, SPY and random same-size
baskets (an edge must clear their 95th percentile); CAGR, vol, Sharpe, max drawdown, beta, alpha vs
SPY with a block-bootstrap CI, turnover, returns after a size-tiered spread cost; in / out of sample
and 2021-2026; enter top quintile, keep until outside the top 40% (a design choice); survivorship
stated and measured. Spec: the qlv design, revision 2, §3.1, §3.3-§3.8, §3.10-§3.12.

THE PRIOR IS NULL (design §1.5). `qlv` on universe G is the ONE primary hypothesis; its verdict is the
only one a tab may pin, and it is `null` unless the CI of its net alpha sits above zero. Beating the
random baskets with a CI that holds zero is `null` (a tilt clears plain baskets in a third of
no-premium worlds). Every other arm is a diagnostic.

NOT APPLICABLE (said, not skipped): no zone (no `price_zones.compute` call), no stop (no stop-out rate,
no room / risk) — a monthly hit rate vs SPY is printed only beside the mean active return, never ranked.

CLOSED BARS ONLY: every feature reads bars <= f (the formation close); trades fill at the close of
f + EXEC_LAG; returns start the session after. `check_no_leak` raises otherwise.

RUN (outside RTH, ONE throwaway container, never the live api; see design §3.11):
  docker exec -d -w /app qlv-study sh -c 'python -u /tmp/qlv/quality_lowvol_study.py --stage <s> ...'
"""
from __future__ import annotations

import argparse
import ast
import bisect
import hashlib
import json
import math
import os
import pickle
import sys
import time
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    from scripts import quality_lowvol_data as QD  # noqa: E402
except ImportError:
    import quality_lowvol_data as QD  # noqa: E402
from chart_maps import resiliency_tab as RES  # noqa: E402
from scripts import gajjala_study as GS  # noqa: E402
from scripts import high_beta_study as HBS  # noqa: E402
from sepa import prices  # noqa: E402
from trading import safety_floor as SF  # noqa: E402

ET = ZoneInfo("America/New_York")
STUDY = "quality_lowvol_2026_12_11"
SCRIPT = "backend/scripts/quality_lowvol_study.py"
DATA_SCRIPT = "backend/scripts/quality_lowvol_data.py"
ARTIFACT = "backend/scripts/quality_lowvol_measured.json"
RESULTS = "backend/scripts/quality_lowvol_results_<run-date>.txt"
PREREG = "docs/research/quality_lowvol_2026_12_11_prereg.md"

# ── constants: each with its source tag (design §3.13) ─────────────────────────────────────────
LV_WINDOW = RES.KL.YEAR_BARS           # the ask's 252 (KL.YEAR_BARS via RES; the key-levels import guard)
LVW_WEEKS = 156                        # Blitz & van Vliet 2007 §II p.4: 3 years of weekly returns
ENTER_TOP = 0.20                       # the ask (a design choice, in neither paper)
KEEP_TOP = 0.40                        # the ask (a design choice, in neither paper)
EXEC_LAG = 1                           # analyst: rank at f's close, trade at the next session's close
FY_MAX_AGE_MONTHS = 18                 # analyst: the oldest a December year-end gets under the paper's June rule
FLOOR_PRICE = SF.MIN_SHARE_PRICE       # house floor, placeholder (HIS CALL 1)
FLOOR_CAP = SF.MIN_CAP_USD             # house floor, placeholder (HIS CALL 1)
FLOOR_DVOL = SF.THIN_DOLLAR_VOL        # house floor, placeholder (HIS CALL 1)
DVOL_BARS = RES.VOL_AVG_BARS           # the house 50-bar window (hot_pullback's median expression)
COMMON_TYPES = frozenset({"CS"})       # analyst: ADR share ratios break the cap
MIN_START = "2012-06-01"               # analyst: XBRL phase-in (design §1.2)
IS_END = "2018-12-31"                  # the ask's example cut
RECENT_START = "2020-12-31"            # the ask: 2021-2026
SPREAD_TIERS = 5                       # analyst: cap quintiles inside W
SPREAD_SAMPLE_N = 40                   # analyst
SPREAD_TIMES_ET = ((10, 30), (12, 0), (14, 30))   # analyst
SPREAD_MIN_N = 20                      # analyst
COST_STRESS_MULT = 2.0                 # analyst
RANDOM_BASKETS = 1000                  # analyst, of EACH kind
BLOCK_MONTHS = 6                       # analyst (1 and 12 shown)
DRAWS = 2000                           # analyst
SEED = 20261211                        # analyst
EDGE_PCTILE = 95                       # the ask
CI_PCT = 95.0                          # house
DIAG_ARMS = ("q", "lv", "lv_g", "lvw")
ASFILED_SAMPLE_N = 150                 # analyst
TODAY_TOP_N = 25                       # analyst
V1_STALE_END = "2025-10-31"            # design §3.8: a newer 10-K can exist
SHARE_SUSPECT_RATIO = 50               # audit 12-12 defect 1 (the OLD test, printed beside the new one only): a vX
                                       # share row <= 1/50 or >= 50x the company's own median
# audit 12-12 defect 1, the NEW test (no company median: a single-row company is tested too) — the computed cap
# is implausible against the dollars that actually trade (E7's median, `DVOL_BARS` bars ending at f):
SHARE_SUSPECT_MAX_TURNOVER = 1.0       # logical bound: the median day trades MORE than the whole cap -> shares too few
SHARE_SUSPECT_MIN_TURNOVER = 1e-4      # analyst choice, HIS CALL (design §3.13; audit 12-12 p8, raised from 2e-5 by
                                       # audit3 p10: no W row sits in the gap 8.3e-5 .. 3.7e-4): the median day trades
                                       # under 0.01% of the cap (one share in 10,000) -> shares too many (WAT $40,718B)
# STUDY rules (audit 12-12), not trading gates; HIS CALL to flip. Each is printed by stage panel and its other
# side is a sensitivity line in the results (QD.OTC_HANDOFF_AS_DELIST is the third: the panel applies it).
EXCLUDE_SHARE_SUSPECT = True           # a company-month failing the turnover test is out of W and G (rule E10);
                                       # `run` requires them excluded and counted
EXCLUDE_NAME_MISMATCH = True           # a chain whose reference name agrees with no vX name of its CIK is never
                                       # that company's (rule E11: YHOO -> FieldPoint, ARRY -> PhotoMedex)
SENS_DVOL_FLOOR = SF.MIN_DOLLAR_VOL    # HIS CALL 1's other house floor ($20M, trading/safety_floor.py:50): a
                                       # sensitivity line only; the design default FLOOR_DVOL carries the run
MNST_PRINT = "MNST"                    # audit 12-12 D6: left as the rules leave it (out by E5), printed only
GPA_TOP_N = 20                         # the GP/A outlier list printed by stage panel (DINO 1.48); caps nothing
FEATS_VERSION = 3                      # feats.pkl is recomputed when the feature columns change (3: first-filed swap 12-12)
ARMS = ("qlv", "q", "lv", "lv_g", "lvw")
ARM_UNIVERSE = {"qlv": "g", "q": "g", "lv_g": "g", "lv": "w", "lvw": "w"}
REF_ETFS = ("RSP", "IWB", "IWM", "USMV", "SPLV", "QUAL")
EXCLUSION_RULES = ("E1", "E3", "E4", "E11", "E5", "E6", "E7", "E8", "E9", "E10")
# P1 / P2 of the design (mongosh on cheetah.price_cache, 12-11) — facts, not inputs
MONGO_PRICE_CACHE_FACTS = {"docs": 6981, "avg_bars": 358, "max_bars": 1016, "delisted_checked": 7,
                           "delisted_found": 0, "earliest_first_bar": "2016-09-12",
                           "source": "design P1/P2, mongosh 2026-12-11"}
LIMITS = [
    "fundamentals as filed come from the vX snapshot (newest filing 2026-09-28); 'as filed' is checked on a "
    "sample (fundamentals_as_filed), not on every row",
    "quality and the combo run only on companies that file a gross-profit line; utilities, airlines, telecom, "
    "oil and gas are mostly absent (universe.e2_missing)",
    "spin-offs without a split-shaped record show a one-day loss the holder did not take; bounded by "
    "survivorship.gap_neutral, never corrected",
    "a company that re-registers under a new CIK is out until it has its own annual report and 252 returns",
    "losses after the last exchange bar are not in the data; bounded by survivorship.delist_zero",
    "the 252-day daily sigma is the ask's measure, not Blitz & van Vliet's (3-year weekly; arm lvw)",
    "every month is post-publication of both papers",
]


class LeakError(AssertionError):
    """A feature that reads past f, or a return that starts before the fill."""


def _now_et() -> datetime:
    return datetime.now(tz=ET)


# ── calendar ─────────────────────────────────────────────────────────────────────────────────────
def month_ends(days: list) -> list:
    """Indices of the last session of each calendar month (the final index excluded: unknown)."""
    return [i for i in range(len(days) - 1) if days[i][:7] != days[i + 1][:7]]


def formation_days(days: list, *, first: str, last: str) -> list:
    """Month-end sessions with first <= day <= last whose next month-end + EXEC_LAG exists."""
    me = month_ends(days)
    out = []
    for k, i in enumerate(me):
        if days[i] < first or days[i] > last:
            continue
        if k + 1 >= len(me) or me[k + 1] + EXEC_LAG >= len(days):
            continue
        out.append(i)
    return out


def assert_in_sample(forms: list, days: list, newest_filing: str) -> None:
    for f in forms:
        if days[f] > newest_filing:
            raise ValueError(f"formation {days[f]} is after the newest filing {newest_filing}")


def periods(days: list, forms: list) -> list:
    """[(f, e, end)] — fill at e = f + EXEC_LAG, hold to the close of the next month-end + EXEC_LAG."""
    me = month_ends(days)
    out = []
    for f in forms:
        k = me.index(f)
        out.append((f, f + EXEC_LAG, me[k + 1] + EXEC_LAG))
    return out


def check_no_leak(f: int, feature_idx, outcome_idx) -> None:
    for i in feature_idx:
        if int(i) > f:
            raise LeakError(f"a feature at formation {f} reads index {i}")
    for i in outcome_idx:
        if int(i) <= f + EXEC_LAG:
            raise LeakError(f"a return at formation {f} starts at index {i}")


def _months_before(day: str, k: int) -> str:
    d = date.fromisoformat(day)
    y, m = d.year, d.month - k
    while m <= 0:
        m += 12
        y -= 1
    import calendar
    dd = min(d.day, calendar.monthrange(y, m)[1])
    return date(y, m, dd).isoformat()


# ── fundamentals as of a day ─────────────────────────────────────────────────────────────────────
def fy_asof(fy_rows: list, day_iso: str):
    """The dated FY row filed <= day with the latest period end (ties -> latest filing); None when
    none, or when that period end is older than FY_MAX_AGE_MONTHS."""
    vis = [r for r in fy_rows or [] if r[0] <= day_iso]
    if not vis:
        return None
    best = max(vis, key=lambda r: (r[1], r[0]))
    if best[1] < _months_before(day_iso, FY_MAX_AGE_MONTHS):
        return None
    return best


def shares_asof(share_rows: list, day_iso: str):
    """(filing, end, diluted) of the latest dated row (annual or quarterly) filed <= day."""
    vis = [r for r in share_rows or [] if r[0] <= day_iso]
    return max(vis, key=lambda r: (r[0], r[1])) if vis else None


def sic_asof(sic_rows: list, day_iso: str):
    vis = [r for r in sic_rows or [] if r[0] <= day_iso]
    return vis[-1][1] if vis else None


def split_carry(adjc_col, unadj_col, i_filed: int, f: int) -> Optional[float]:
    """(unadj[P]/adjc[P]) / (unadj[f]/adjc[f]), P = the chain's last bar at or before i_filed."""
    if i_filed is None or i_filed < 0:
        return None
    a, u = np.asarray(adjc_col[: i_filed + 1], float), np.asarray(unadj_col[: i_filed + 1], float)
    ok = np.flatnonzero(np.isfinite(a) & np.isfinite(u))
    if not len(ok):
        return None
    P = int(ok[-1])
    af, uf = float(adjc_col[f]), float(unadj_col[f])
    if not (np.isfinite(af) and np.isfinite(uf) and af > 0 and uf > 0 and a[P] > 0):
        return None
    return float((u[P] / a[P]) / (uf / af))


def _nonint_split(fr: float, to: float) -> bool:
    if not (fr > 0 and to > 0):
        return False
    r = to / fr
    return not (abs(r - round(r)) < 1e-9 or abs(1 / r - round(1 / r)) < 1e-9)


# ── per-chain row features ───────────────────────────────────────────────────────────────────────
def week_end_rows(days: list, f: int) -> list:
    """The last session of each ISO week <= f (f closes its own week)."""
    out, prev = [], None
    for i in range(f + 1):
        k = date.fromisoformat(days[i]).isocalendar()[:2]
        if prev is not None and k != prev:
            out.append(i - 1)
        prev = k
    out.append(f)
    return out


def sigma_weekly(adjc, days: list, f: int) -> np.ndarray:
    """Sample stdev (%) of the last LVW_WEEKS weekly returns per chain; NaN unless every one present."""
    rows = week_end_rows(days, f)[-(LVW_WEEKS + 1):]
    if len(rows) < LVW_WEEKS + 1:
        return np.full(adjc.shape[1], np.nan)
    c = np.asarray(adjc[rows, :], np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = (c[1:] / c[:-1] - 1.0) * 100.0
        ok = np.isfinite(r).all(axis=0)
        s = np.where(ok, np.nanstd(np.where(np.isfinite(r), r, 0.0), axis=0, ddof=1), np.nan)
    return s


def chain_sigma_series(panel: dict, n: int) -> np.ndarray:
    """THE call (design §3.3): HBS.rolling_sigma on the float64 cast of pr; index t = the window ending t."""
    return HBS.rolling_sigma(np.asarray(panel["pr"][:, n]).astype(np.float64), n=LV_WINDOW)


def dvol_at(unadj_col, vol_col, f: int, bars_idx=None) -> float:
    """median of the last DVOL_BARS bars' unadjusted close x unadjusted volume ending at f."""
    if bars_idx is None:
        bars_idx = np.flatnonzero(np.isfinite(np.asarray(unadj_col[: f + 1], float)))
    k = int(np.searchsorted(bars_idx, f, side="right"))
    w = bars_idx[max(0, k - DVOL_BARS):k]
    if not len(w):
        return float("nan")
    v = np.asarray(unadj_col, float)[w] * np.asarray(vol_col, float)[w]
    return float(pd.Series(v).median())


class Cache:
    """Per-chain precomputations shared by every formation (bitwise the same values as the direct calls)."""

    def __init__(self, panel: dict, rows: list):
        self.rows = sorted(set(int(r) for r in rows))
        N = panel["unadj"].shape[1]
        un = panel["unadj"]
        self.bars_idx = [np.flatnonzero(np.isfinite(un[:, n])) for n in range(N)]
        self.sigma = {}
        sig = np.full((len(self.rows), N), np.nan)
        for n in range(N):
            if len(self.bars_idx[n]) > LV_WINDOW:
                sig[:, n] = chain_sigma_series(panel, n)[self.rows]
        for k, r in enumerate(self.rows):
            self.sigma[r] = sig[k]
        self.glitch = [np.asarray(sorted(panel["glitch_days"].get(n) or []), int) for n in range(N)]


def row_feats(panel: dict, f: int, cache: Optional[Cache] = None) -> dict:
    """Per-chain arrays at f: has_bar, price, sigma, sigma_w, dvol, glitch_in_window. Reads rows <= f."""
    un, vo = panel["unadj"], panel["vol"]
    N = un.shape[1]
    has = np.isfinite(un[f, :])
    if cache is not None and f in cache.sigma:
        sigma = cache.sigma[f].copy()
        bars = cache.bars_idx
        glitch = cache.glitch
    else:
        sigma = np.full(N, np.nan)
        for n in np.flatnonzero(has):
            sigma[n] = HBS.rolling_sigma(np.asarray(panel["pr"][: f + 1, n]).astype(np.float64), n=LV_WINDOW)[-1]
        bars = [None] * N
        glitch = [np.asarray(sorted(panel["glitch_days"].get(n) or []), int) for n in range(N)]
    gw = np.zeros(N, bool)
    dv = np.full(N, np.nan)
    for n in np.flatnonzero(has):
        g = glitch[n]
        if len(g) and np.any((g > f - LV_WINDOW) & (g <= f)):
            gw[n] = True
        bi = bars[n] if bars[n] is not None else np.flatnonzero(np.isfinite(np.asarray(un[: f + 1, n], float)))
        dv[n] = dvol_at(un[:, n], vo[:, n], f, bars_idx=bi[bi <= f] if bars[n] is not None else bi)
    sw = sigma_weekly(panel["adjc"][: f + 1], panel["days"], f)
    check_no_leak(f, [f], [])
    return {"has": has, "price": np.where(has, un[f, :].astype(float), np.nan), "sigma": sigma,
            "sigma_w": sw, "dvol": dv, "glitch": gw}


# ── features ─────────────────────────────────────────────────────────────────────────────────────
def tier_breaks(feat: pd.DataFrame) -> tuple:
    caps = feat.loc[feat["in_w"], "cap"].astype(float)
    caps = caps[np.isfinite(caps)]
    if not len(caps):
        return ()
    return tuple(float(x) for x in np.percentile(caps, [20, 40, 60, 80]))


def tier_of(cap, breaks: tuple) -> int:
    """1 = largest; below the lowest breakpoint -> SPREAD_TIERS; None / NaN cap -> SPREAD_TIERS."""
    try:
        c = float(cap)
    except (TypeError, ValueError):
        return SPREAD_TIERS
    if not np.isfinite(c) or not breaks:
        return SPREAD_TIERS
    return SPREAD_TIERS - bisect.bisect_right(list(breaks), c)


def features(panel: dict, f: int, *, cache: Optional[Cache] = None, fund_override: Optional[dict] = None) -> pd.DataFrame:
    """One row per CIK at formation f: gpa, sigma, sigma_w, price, cap, dvol, tier, in_w, in_g, reason
    (the first failed rule of E1, E3..E9, '' when in W), chain (the primary chain or -1)."""
    days = panel["days"]
    day = days[f]
    fund = panel["fund"]
    rf = row_feats(panel, f, cache)
    chains_of = defaultdict(list)
    for n, c in enumerate(panel["cik"]):
        chains_of[c].append(n)
    rows = []
    ltype = panel.get("listing_type") or {}
    mism = panel.get("name_mismatch")
    for cik in sorted(chains_of):
        ent = (fund_override or {}).get(cik) or fund.get(cik) or {}
        r = {"cik": cik, "chain": -1, "gpa": np.nan, "gp_src": None, "fy_end": None, "filed": None,
             "sigma": np.nan, "sigma_w": np.nan, "price": np.nan, "cap": np.nan, "dvol": np.nan,
             "type": None, "type_unknown": False, "nonint_split": False, "in_w": False, "in_g": False,
             "reason": "", "e2_out": False, "sic": None, "nonfund_ok": False, "share_suspect": False}
        fy = fy_asof(ent.get("fy"), day)
        sic = sic_asof(ent.get("sic"), day)
        r["sic"] = sic
        live_all = [n for n in chains_of[cik] if rf["has"][n]]
        live = [n for n in live_all if not (EXCLUDE_NAME_MISMATCH and mism is not None and bool(mism[n]))]
        if live:
            n = max(live, key=lambda k: (np.nan_to_num(rf["dvol"][k], nan=-1.0), -k))
            r.update(chain=n, sigma=rf["sigma"][n], sigma_w=rf["sigma_w"][n], price=rf["price"][n],
                     dvol=rf["dvol"][n], type=ltype.get(n))
            sh = shares_asof(ent.get("shares"), day)
            if sh is not None:
                i_f = bisect.bisect_right(days, sh[0]) - 1
                carry = split_carry(panel["adjc"][:, n], panel["unadj"][:, n], min(i_f, f), f)
                if carry is not None:
                    r["cap"] = sh[2] * carry * float(panel["unadj"][f, n])
                    for di, fr_, to_ in panel["split_days"].get(n) or []:
                        if i_f < di <= f and _nonint_split(fr_, to_):
                            r["nonint_split"] = True
        r["share_suspect"] = share_suspect_flag(r["cap"], r["dvol"])
        if fy is not None:
            r["fy_end"], r["filed"] = fy[1], fy[0]
            if fy[3] is not None and fy[5] > 0:
                r["gpa"], r["gp_src"] = fy[3] / fy[5], fy[4]
        reason = ""
        if fy is None:
            reason = "E1"
        elif sic is not None and str(sic)[:1] == "6":
            reason = "E3"
        elif not live:
            reason = "E11" if live_all else "E4"
        elif not np.isfinite(r["sigma"]) or rf["glitch"][r["chain"]]:
            reason = "E5"
        elif not (r["price"] >= FLOOR_PRICE):
            reason = "E6"
        elif not (r["dvol"] >= FLOOR_DVOL):
            reason = "E7"
        elif not (r["cap"] >= FLOOR_CAP):
            reason = "E8"
        elif r["type"] is not None and r["type"] not in COMMON_TYPES:
            reason = "E9"
        elif EXCLUDE_SHARE_SUSPECT and r["share_suspect"]:
            reason = "E10"                                    # last: a kept-suspect variant flips only this
        r["type_unknown"] = bool(live) and r["type"] is None
        r["nonfund_ok"] = bool(live) and not (sic is not None and str(sic)[:1] == "6") \
            and np.isfinite(r["sigma"]) and not rf["glitch"][r["chain"]] and r["price"] >= FLOOR_PRICE \
            and r["dvol"] >= FLOOR_DVOL and r["cap"] >= FLOOR_CAP \
            and (r["type"] is None or r["type"] in COMMON_TYPES) \
            and not (EXCLUDE_SHARE_SUSPECT and r["share_suspect"])
        r["reason"] = reason
        r["in_w"] = reason == ""
        r["e2_out"] = r["in_w"] and not np.isfinite(r["gpa"])
        r["in_g"] = r["in_w"] and np.isfinite(r["gpa"])
        rows.append(r)
    feat = pd.DataFrame(rows).set_index("cik")
    br = tier_breaks(feat)
    feat["tier"] = [tier_of(c, br) for c in feat["cap"]]
    feat.attrs["breaks"] = br
    feat.attrs["f"] = f
    return feat


def share_suspect_flag(cap, dvol) -> bool:
    """Audit 12-12 defect 1, the new test: the computed cap is implausible against the traded dollars — the
    median day's dollar volume above `SHARE_SUSPECT_MAX_TURNOVER` x cap or under `SHARE_SUSPECT_MIN_TURNOVER` x cap.
    Never reads the company's own share history. Unknown cap or dollar volume -> False."""
    try:
        c, d = float(cap), float(dvol)
    except (TypeError, ValueError):
        return False
    if not (np.isfinite(c) and np.isfinite(d)) or c <= 0:
        return False
    return bool(d > c * SHARE_SUSPECT_MAX_TURNOVER or d < c * SHARE_SUSPECT_MIN_TURNOVER)


def feat_variant(feat: pd.DataFrame, *, suspects: Optional[bool] = None, dvol_floor: Optional[float] = None) -> pd.DataFrame:
    """A sensitivity copy of one formation's features: suspects=True puts the E10 rows back into W,
    suspects=False drops every flagged W row (E10); dvol_floor drops W rows under that floor (E7). in_g,
    e2_out and the cap tiers follow."""
    ft = feat.copy()
    ft.attrs = dict(feat.attrs)
    if suspects is True:
        back = ft["reason"] == "E10"
        ft.loc[back, "reason"] = ""
    elif suspects is False:
        ft.loc[ft["in_w"] & ft["share_suspect"].astype(bool), "reason"] = "E10"
    if dvol_floor is not None:
        ft.loc[(ft["reason"] == "") & ~(ft["dvol"].astype(float) >= float(dvol_floor)), "reason"] = "E7"
    ft["in_w"] = ft["reason"] == ""
    ft["e2_out"] = ft["in_w"] & ~np.isfinite(ft["gpa"].astype(float))
    ft["in_g"] = ft["in_w"] & np.isfinite(ft["gpa"].astype(float))
    br = tier_breaks(ft)
    ft["tier"] = [tier_of(c, br) for c in ft["cap"]]
    ft.attrs["breaks"] = br
    return ft


def pct_rank(s: pd.Series) -> pd.Series:
    """Average rank / n, ties averaged, 1.0 = the highest value."""
    s = pd.Series(s, dtype=float).dropna()
    if not len(s):
        return s
    return s.rank(method="average") / float(len(s))


def scores(feat: pd.DataFrame, mask=None) -> dict:
    """{"q","qlv","lv_g"} over G; {"lv","lvw"} over W (mask = an optional CIK subset)."""
    ok = pd.Series(True, index=feat.index) if mask is None else feat.index.isin(list(mask))
    G = feat[feat["in_g"] & ok]
    W = feat[feat["in_w"] & ok]
    rq = pct_rank(G["gpa"])
    rlg = pct_rank(-G["sigma"])
    out = {"q": rq, "lv_g": rlg, "qlv": pct_rank((rq + rlg) / 2.0), "lv": pct_rank(-W["sigma"]),
           "lvw": pct_rank(-W["sigma_w"].dropna())}
    return out


def step_holdings(prev: set, rank, eligible) -> set:
    """Keep c in prev when eligible and rank >= 1 - KEEP_TOP; add any c with rank > 1 - ENTER_TOP."""
    keep = {c for c in prev if c in eligible and rank.get(c, -1.0) >= 1.0 - KEEP_TOP}
    add = {c for c in eligible if rank.get(c, -1.0) > 1.0 - ENTER_TOP}
    return keep | add


# ── period returns + the world ───────────────────────────────────────────────────────────────────
def period_returns(panel: dict, forms: list, *, delist: str = "last_close", gap: str = "raw") -> dict:
    """{"pret": [T, N] gross period return per chain (e -> next e), "has_bar_e": bool[T, N]}.
    NaN daily returns are 0 (a chain that ends is frozen at its last close); delist="zero" writes a
    `delisted` chain whose last bar falls in [e, end) to -100%; gap="neutral" zeroes every gap day."""
    days = panel["days"]
    tr_all = panel["tr"]
    gd = [(int(d), int(n)) for n, ds in (panel.get("gap_days") or {}).items() for d in (ds or [])] \
        if gap == "neutral" else []
    gd_d = np.array([d for d, n in gd], int)
    gd_n = np.array([n for d, n in gd], int)
    un = panel["unadj"]
    N = un.shape[1]
    per = periods(days, forms)
    pret = np.zeros((len(per), N))
    has = np.zeros((len(per), N), bool)
    last_bar = None
    if delist == "zero":
        fin = np.isfinite(un)
        last_bar = np.where(fin.any(0), un.shape[0] - 1 - np.argmax(fin[::-1], axis=0), -1)
        dead = np.array([k == "delisted" for k in panel["end_kind"]], bool)
    for p, (f, e, end) in enumerate(per):
        check_no_leak(f, [f], range(e + 1, end + 1))
        tr = np.nan_to_num(np.asarray(tr_all[e + 1:end + 1], np.float64), nan=0.0)   # a slice: no full copy
        if len(gd_d):
            k = (gd_d > e) & (gd_d <= end)
            tr[gd_d[k] - (e + 1), gd_n[k]] = 0.0
        pret[p] = np.prod(1.0 + tr, axis=0) - 1.0
        has[p] = np.isfinite(un[e, :])
        if delist == "zero":
            hit = dead & (last_bar >= e) & (last_bar < end)
            pret[p, hit] = -1.0
    return {"pret": pret, "has_bar_e": has, "periods": per}


def bench_period(panel: dict, per: list, sym: str) -> np.ndarray:
    tr = np.nan_to_num(np.asarray(panel["bench"][sym], np.float64), nan=0.0)
    return np.array([np.prod(1.0 + tr[e + 1:end + 1]) - 1.0 for f, e, end in per])


def bench_first_full(panel: dict, per: list, sym: str) -> int:
    tr = np.asarray(panel["bench"][sym], np.float64)
    for p, (f, e, end) in enumerate(per):
        if np.isfinite(tr[e]) and np.isfinite(tr[e + 1:end + 1]).all():
            return p
    return len(per)


def make_world(panel: dict, feats: list, forms: list, *, delist="last_close", gap="raw", mask=None,
               pr=None) -> dict:
    """The period-level inputs every arm and basket shares (CIK columns)."""
    ever = set()
    for ft in feats:
        ever |= set(ft.index[ft["in_w"]])
    ciks = sorted(ever)                     # a CIK never in W can never be held
    cidx = {c: i for i, c in enumerate(ciks)}
    T, C = len(forms), len(ciks)
    pr = pr or period_returns(panel, forms, delist=delist, gap=gap)
    chain = np.full((T, C), -1, int)
    in_w = np.zeros((T, C), bool)
    in_g = np.zeros((T, C), bool)
    tier = np.full((T, C), SPREAD_TIERS, int)
    forced = np.full((T, C), 2, int)          # 0 in W, 1 by breakpoint, 2 no cap
    sc = {a: np.full((T, C), np.nan) for a in ARMS}
    R = np.zeros((T, C))
    has = np.zeros((T, C), bool)
    for p, ft in enumerate(feats):
        ft = ft[ft.index.isin(ever)]
        ix = np.array([cidx[c] for c in ft.index], int)
        ch = ft["chain"].to_numpy(int)
        chain[p, ix] = ch
        w = ft["in_w"].to_numpy(bool)
        in_w[p, ix] = w
        in_g[p, ix] = ft["in_g"].to_numpy(bool)
        tier[p, ix] = ft["tier"].to_numpy(int)
        capok = np.isfinite(ft["cap"].to_numpy(float))
        forced[p, ix] = np.where(w, 0, np.where(capok, 1, 2))
        ok = ch >= 0
        R[p, ix[ok]] = pr["pret"][p, ch[ok]]
        has[p, ix[ok]] = pr["has_bar_e"][p, ch[ok]]
        s = scores(ft, mask=mask)
        for a in ARMS:
            v = s[a]
            if len(v):
                sc[a][p, [cidx[c] for c in v.index]] = v.to_numpy(float)
    if mask is not None:
        m = np.array([c in set(mask) for c in ciks], bool)
        in_w &= m[None, :]
        in_g &= m[None, :]
    per = pr["periods"]
    days = panel["days"]
    return {"T": T, "C": C, "ciks": ciks, "chain": chain, "in_w": in_w, "in_g": in_g, "tier": tier,
            "forced": forced, "score": sc, "R": R, "has": has, "periods": per,
            "year": np.array([int(days[e][:4]) for f, e, end in per]),
            "spy": bench_period(panel, per, "SPY"), "rf": bench_period(panel, per, "BIL")}


# ── costs ────────────────────────────────────────────────────────────────────────────────────────
def zero_table() -> dict:
    return {"bps": {}, "default": [0.0] * SPREAD_TIERS}


def bps_lookup(table: dict, year: int) -> list:
    b = table.get("bps") or {}
    if not b:
        return list(table.get("default") or [0.0] * SPREAD_TIERS)
    ys = sorted(int(y) for y in b)
    y = min(ys, key=lambda k: (abs(k - year), k))
    return list(b[str(y)] if str(y) in b else b[y])


def _cost_vec(world: dict, p: int, table: dict, mult: float = 1.0) -> np.ndarray:
    bp = np.asarray(bps_lookup(table, int(world["year"][p])), float) * mult
    return bp[world["tier"][p] - 1] / 1e4


# ── the engine (one, for every arm, both ew and the baskets) ─────────────────────────────────────
def _engine(world: dict, targets_fn, B: int, *, table: dict, mult: float = 1.0, keep_weights=False) -> dict:
    T, C = world["T"], world["C"]
    Wd = np.zeros((B, C))
    cash_d = np.ones(B)
    prev = np.zeros((B, C), bool)
    gross = np.zeros((B, T))
    net = np.zeros((B, T))
    turn = np.zeros((B, T))
    cost = np.zeros((B, T))
    nh = np.zeros((B, T))
    cnt = {"unfilled_buys": np.zeros(B, int), "stale_sells": np.zeros(B, int), "chain_switches": np.zeros(B, int),
           "forced_by_breakpoint": np.zeros(B, int), "forced_no_cap": np.zeros(B, int)}
    weights = []
    targets = []
    for p in range(T):
        Tg = targets_fn(p, prev)
        has = world["has"][p][None, :]
        filled = Tg & has
        n = Tg.sum(1).astype(float)
        inv = np.where(n > 0, 1.0 / np.maximum(n, 1.0), 0.0)
        w_new = np.where(filled, inv[:, None], 0.0)
        cash_new = 1.0 - w_new.sum(1)
        ch, chp = world["chain"][p], (world["chain"][p - 1] if p else np.full(C, -1))
        switched = (ch >= 0) & (chp >= 0) & (ch != chp)
        diff = np.where(switched[None, :], w_new + Wd, np.abs(w_new - Wd))
        turn[:, p] = 0.5 * (diff.sum(1) + np.abs(cash_new - cash_d))
        cost[:, p] = (diff * _cost_vec(world, p, table, mult)[None, :]).sum(1)
        g = (w_new * world["R"][p][None, :]).sum(1)
        gross[:, p] = g
        net[:, p] = (1.0 + g) * (1.0 - cost[:, p]) - 1.0
        nh[:, p] = filled.sum(1)
        traded = diff > 1e-12
        notw = world["forced"][p] > 0
        cnt["forced_by_breakpoint"] += (traded & (world["forced"][p] == 1)[None, :]).sum(1)
        cnt["forced_no_cap"] += (traded & (world["forced"][p] == 2)[None, :]).sum(1)
        cnt["unfilled_buys"] += (Tg & ~has & ~prev).sum(1)
        cnt["stale_sells"] += (prev & ~filled & ~has).sum(1)
        cnt["chain_switches"] += (prev & filled & switched[None, :]).sum(1)
        del notw
        denom = np.where(1.0 + g > 0, 1.0 + g, 1.0)
        Wd = w_new * (1.0 + world["R"][p][None, :]) / denom[:, None]
        Wd = np.where(1.0 + g[:, None] > 0, Wd, 0.0)
        cash_d = np.where(1.0 + g > 0, cash_new / denom, 1.0)
        if keep_weights:
            weights.append(w_new[0].copy())
            targets.append(Tg[0].copy())
        prev = filled
    out = {"gross": gross, "net": net, "turnover": turn, "cost": cost, "n": nh, "counters": cnt}
    if keep_weights:
        out["weights"] = np.array(weights)
        out["targets"] = np.array(targets)
    return out


def _arm_targets(world: dict, key: str):
    def fn(p, prev):
        r = world["score"][key][p]
        elig = np.isfinite(r)
        keep = prev[0] & elig & (np.nan_to_num(r, nan=-1.0) >= 1.0 - KEEP_TOP)
        add = elig & (np.nan_to_num(r, nan=-1.0) > 1.0 - ENTER_TOP)
        return (keep | add)[None, :]
    return fn


def run_arm(world: dict, key: str, *, table: dict, mult: float = 1.0) -> dict:
    out = _engine(world, _arm_targets(world, key), 1, table=table, mult=mult, keep_weights=True)
    out["universe"] = ARM_UNIVERSE[key]
    return out


def run_ew(world: dict, universe: str, *, table: dict, mult: float = 1.0) -> dict:
    el = world["in_g"] if universe == "g" else world["in_w"]
    out = _engine(world, lambda p, prev: el[p][None, :], 1, table=table, mult=mult, keep_weights=True)
    out["universe"] = universe
    return out


def _arm_elig(world: dict, key: str) -> np.ndarray:
    return np.isfinite(world["score"][key])


def _adjust(M: np.ndarray, cand: np.ndarray, n_target: int, rng) -> np.ndarray:
    """Per row: add random candidates / remove random members until the row count equals n_target."""
    cidx = np.flatnonzero(cand)
    for b in range(M.shape[0]):
        row = M[b]
        have = np.flatnonzero(row)
        k = len(have)
        if k < n_target:
            pool = cidx[~row[cidx]]
            if len(pool):
                row[rng.choice(pool, size=min(n_target - k, len(pool)), replace=False)] = True
        elif k > n_target:
            row[rng.choice(have, size=k - n_target, replace=False)] = False
    return M


def tier_mix_ok(members: np.ndarray, targets: np.ndarray, tiers: np.ndarray) -> bool:
    """Every row of `members` holds exactly as many tier-k names as `targets` does, for every k."""
    m = np.atleast_2d(members)
    for k in range(1, SPREAD_TIERS + 1):
        if not (m[:, tiers == k].sum(1) == int(targets[tiers == k].sum())).all():
            return False
    return True


def run_random(world: dict, arm: dict, key: str, *, kind: str, table: dict, draws: int, seed,
               mult: float = 1.0) -> dict:
    """`draws` persistent baskets of the arm's size each period from the arm's own universe;
    kind "plain" matches the count, "tier" the count inside every cap tier."""
    elig = _arm_elig(world, key)
    tg = arm["targets"]
    rng = np.random.default_rng(seed)

    def fn(p, prev):
        M = prev & elig[p][None, :]
        if kind == "plain":
            return _adjust(M, elig[p], int(tg[p].sum()), rng)
        for k in range(1, SPREAD_TIERS + 1):
            in_k = elig[p] & (world["tier"][p] == k)
            sub = M[:, in_k]
            sub = _adjust(sub, np.ones(in_k.sum(), bool), int((tg[p] & (world["tier"][p] == k)).sum()), rng)
            M[:, in_k] = sub
            M[:, (world["tier"][p] == k) & ~in_k] = False
        if not tier_mix_ok(M, tg[p], world["tier"][p]):
            raise AssertionError(f"tier basket mix differs from the arm at period {p}")
        return M
    out = _engine(world, fn, draws, table=table, mult=mult)
    out["kind"] = kind
    return out


def daily_curve(panel: dict, world: dict, run: dict) -> np.ndarray:
    """The arm's daily equity (main run only): drifting weights inside each period, cost at e."""
    vals, V = [], 1.0
    for p, (f, e, end) in enumerate(world["periods"]):
        w = run["weights"][p]
        cols = np.flatnonzero(w > 0)
        chs = world["chain"][p][cols]
        V *= (1.0 - run["cost"][0, p])
        cash = 1.0 - w.sum()
        if len(cols):
            path = np.cumprod(1.0 + np.nan_to_num(np.asarray(panel["tr"][e + 1:end + 1][:, chs], np.float64), nan=0.0), axis=0)
            curve = V * (cash + path @ w[cols])
        else:
            curve = np.full(end - e, V * 1.0)
        vals.extend(curve.tolist())
        V = float(curve[-1]) if len(curve) else V
    return np.array(vals)


# ── statistics ───────────────────────────────────────────────────────────────────────────────────
def alpha_beta(rx, mx) -> tuple:
    """(alpha_ann_pct, beta): OLS of excess returns on SPY's excess returns; alpha x 12 x 100."""
    rx, mx = np.asarray(rx, float), np.asarray(mx, float)
    if len(rx) < 3 or np.var(mx) <= 0:
        return float("nan"), float("nan")
    b = float(np.cov(rx, mx, ddof=1)[0, 1] / np.var(mx, ddof=1))
    a = float(rx.mean() - b * mx.mean())
    return a * 12 * 100, b


def _maxdd(eq) -> float:
    eq = np.asarray(eq, float)
    if not len(eq):
        return float("nan")
    peak = np.maximum.accumulate(np.concatenate([[1.0], eq]))
    return float(((np.concatenate([[1.0], eq]) / peak) - 1.0).min() * 100)


def metrics(r, spy, rf, *, daily=None) -> dict:
    r, spy, rf = (np.asarray(x, float) for x in (r, spy, rf))
    T = len(r)
    out = {"n_periods": int(T)}
    if T == 0:
        return out
    eq = np.cumprod(1.0 + r)
    out["cagr_pct"] = float((eq[-1] ** (12.0 / T) - 1.0) * 100) if eq[-1] > 0 else -100.0
    out["vol_pct"] = float(np.std(r, ddof=1) * math.sqrt(12) * 100) if T > 1 else float("nan")
    ex = r - rf
    sd = np.std(ex, ddof=1) if T > 1 else 0.0
    out["sharpe"] = float(ex.mean() / sd * math.sqrt(12)) if sd > 0 else float("nan")
    out["max_dd_monthly_pct"] = _maxdd(eq)
    out["max_dd_pct"] = _maxdd(np.asarray(daily, float) / 1.0) if daily is not None else out["max_dd_monthly_pct"]
    a, b = alpha_beta(ex, spy - rf)
    out["alpha_pct"], out["beta"] = a, b
    out["active_vs_spy_pct"] = float((r.mean() - spy.mean()) * 12 * 100)
    out["months_beating_spy_pct"] = float((r > spy).mean() * 100)
    return out


def block_boot_ci(fn, T: int, *, block: int = BLOCK_MONTHS, draws: int = DRAWS, seed=SEED,
                  level: float = CI_PCT) -> tuple:
    """Circular moving-block bootstrap over whole periods: fn(idx) on one index array per draw (every
    series of a period travels together); the (100-level)/2 and 100-(100-level)/2 percentiles."""
    if T < 2:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    nb = int(math.ceil(T / block))
    vals = []
    for _ in range(draws):
        st = rng.integers(0, T, nb)
        idx = ((st[:, None] + np.arange(block)[None, :]) % T).ravel()[:T]
        v = fn(idx)
        if v is not None and np.isfinite(v):
            vals.append(v)
    if not vals:
        return (float("nan"), float("nan"))
    lo = (100.0 - level) / 2.0
    return (float(np.percentile(vals, lo)), float(np.percentile(vals, 100.0 - lo)))


def _alpha_fn(r, spy, rf):
    def fn(idx):
        return alpha_beta(r[idx] - rf[idx], spy[idx] - rf[idx])[0]
    return fn


def _sharpe(x):
    sd = np.std(x, ddof=1)
    return x.mean() / sd * math.sqrt(12) if sd > 0 else float("nan")


def _vec_stats(R: np.ndarray, spy: np.ndarray, rf: np.ndarray) -> dict:
    """cagr, sharpe, alpha, max_dd_monthly for every row of R [B, T]."""
    T = R.shape[1]
    eq = np.cumprod(1.0 + R, axis=1)
    cagr = np.where(eq[:, -1] > 0, (np.maximum(eq[:, -1], 1e-300) ** (12.0 / T) - 1.0) * 100, -100.0)
    ex = R - rf[None, :]
    sd = ex.std(axis=1, ddof=1)
    sharpe = np.where(sd > 0, ex.mean(1) / np.where(sd > 0, sd, 1) * math.sqrt(12), np.nan)
    mx = spy - rf
    mxc = mx - mx.mean()
    with np.errstate(all="ignore"):           # numpy 2.0 + Accelerate raise spurious matmul flags
        b = ((ex - ex.mean(1, keepdims=True)) * mxc[None, :]).sum(1) / float((mxc * mxc).sum())
    alpha = (ex.mean(1) - b * mx.mean()) * 12 * 100
    e1 = np.concatenate([np.ones((R.shape[0], 1)), eq], axis=1)
    dd = ((e1 / np.maximum.accumulate(e1, axis=1)) - 1.0).min(1) * 100
    return {"cagr": cagr, "sharpe": sharpe, "alpha": alpha, "max_dd_monthly": dd}


def _pctile(dist: np.ndarray, x: float) -> float:
    d = np.asarray(dist, float)
    d = d[np.isfinite(d)]
    if not len(d) or not np.isfinite(x):
        return float("nan")
    return float(100.0 * ((d < x).mean() + 0.5 * (d == x).mean()))


def random_block(arm_g, arm_n, bk: dict, spy, rf, idx, *, pct=EDGE_PCTILE) -> dict:
    sg = _vec_stats(bk["gross"][:, idx], spy[idx], rf[idx])
    sn = _vec_stats(bk["net"][:, idx], spy[idx], rf[idx])
    ag = _vec_stats(arm_g[None, idx], spy[idx], rf[idx])
    an = _vec_stats(arm_n[None, idx], spy[idx], rf[idx])
    out = {"n": int(bk["gross"].shape[0]), "pctile": {}, "p50": {}, "p95": {}}
    for k in ("cagr", "sharpe", "alpha", "max_dd_monthly"):
        for pre, s, a in (("", sg, ag), ("net_", sn, an)):
            if pre and k == "max_dd_monthly":
                continue
            out["pctile"][pre + k] = _pctile(s[k], float(a[k][0]))
            out["p50"][pre + k] = float(np.nanpercentile(s[k], 50))
            out["p95"][pre + k] = float(np.nanpercentile(s[k], pct))
    return out


def verdict(full: dict, oos: dict) -> tuple:
    """(verdict, verdict_kind) — fixed before any outcome (design §3.6). Called ONCE per run, on the
    main qlv run; the diagnostics get the same rule through `_label`."""
    return _label(full, oos)


def _label(full: dict, oos: dict) -> tuple:
    lo, hi = (full.get("net") or {}).get("alpha_ci_pct") or (float("nan"), float("nan"))
    ci_pos = bool(np.isfinite(lo) and lo > 0)
    oos_a = (oos.get("net") or {}).get("alpha_pct")
    edge = ci_pos and bool(full.get("beats_p95")) and oos_a is not None and np.isfinite(oos_a) and oos_a > 0
    if edge:
        v = "edge"
    elif ci_pos:
        v = "lead"
    elif np.isfinite(hi) and hi < 0:
        v = "inverted"
    else:
        v = "null"
    kind = None
    if v in ("edge", "lead"):
        nc = (full.get("net") or {}).get("cagr_pct")
        rp = full.get("random") or {}
        p95s = [((rp.get(k) or {}).get("p95") or {}).get("net_cagr") for k in ("plain", "tier")]
        ok = (nc is not None and all(x is not None and nc > x for x in p95s)
              and full.get("spy_cagr_pct") is not None and nc > full["spy_cagr_pct"])
        kind = "return" if ok else "risk_only"
    return v, kind


def bonferroni_pctile() -> float:
    return 100.0 - (100.0 - EDGE_PCTILE) / len(DIAG_ARMS)


# ── evaluation of one arm over the splits ────────────────────────────────────────────────────────
def split_index(world: dict, days: list) -> dict:
    per = world["periods"]
    fdays = [days[f] for f, e, end in per]
    T = len(per)
    h = int(math.ceil(T / 2))
    return {"full": np.arange(T),
            "is": np.array([i for i, d in enumerate(fdays) if d <= IS_END], int),
            "oos": np.array([i for i, d in enumerate(fdays) if d > IS_END], int),
            "recent": np.array([i for i, d in enumerate(fdays) if d >= RECENT_START], int),
            "half1": np.arange(h), "half2": np.arange(h, T)}


def evaluate(run: dict, world: dict, sidx: dict, *, ew_net=None, baskets=None, daily=None,
             draws: int = DRAWS, seed=SEED, stress=None, ci_level: float = CI_PCT) -> dict:
    spy, rf = world["spy"], world["rf"]
    g, n = run["gross"][0], run["net"][0]
    out = {}
    for name, idx in sidx.items():
        if not len(idx):
            out[name] = {"n_periods": 0}
            continue
        m = metrics(g[idx], spy[idx], rf[idx], daily=daily if name == "full" else None)
        m["universe"] = run.get("universe")
        m["alpha_ci_pct"] = block_boot_ci(_alpha_fn(g[idx], spy[idx], rf[idx]), len(idx), draws=draws, seed=seed)
        m["turnover_pct_yr"] = float(run["turnover"][0, idx].mean() * 12 * 100)
        m["cost_pct_yr"] = float(run["cost"][0, idx].mean() * 12 * 100)
        m["avg_holdings"] = float(run["n"][0, idx].mean())
        for k, v in run["counters"].items():
            m[k] = int(v[0])
        nm = metrics(n[idx], spy[idx], rf[idx])
        m["net"] = {"cagr_pct": nm["cagr_pct"], "sharpe": nm["sharpe"], "alpha_pct": nm["alpha_pct"],
                    "alpha_ci_pct": block_boot_ci(_alpha_fn(n[idx], spy[idx], rf[idx]), len(idx),
                                                  draws=draws, seed=seed, level=ci_level),
                    "alpha_ci_block1_pct": block_boot_ci(_alpha_fn(n[idx], spy[idx], rf[idx]), len(idx),
                                                         block=1, draws=draws, seed=seed),
                    "alpha_ci_block12_pct": block_boot_ci(_alpha_fn(n[idx], spy[idx], rf[idx]), len(idx),
                                                          block=12, draws=draws, seed=seed)}
        if stress is not None:
            sm = metrics(stress["net"][0, idx], spy[idx], rf[idx])
            m["net"]["cagr_at_stress_pct"] = sm["cagr_pct"]
            m["net"]["alpha_at_stress_pct"] = sm["alpha_pct"]
        sp = metrics(spy[idx], spy[idx], rf[idx])
        m["spy_cagr_pct"] = sp["cagr_pct"]
        m["sharpe_minus_spy"] = float(m["sharpe"] - sp["sharpe"]) if np.isfinite(sp["sharpe"]) else float("nan")
        gi, si, ri = g[idx], spy[idx], rf[idx]
        m["sharpe_minus_spy_ci"] = block_boot_ci(lambda j: _sharpe(gi[j] - ri[j]) - _sharpe(si[j] - ri[j]),
                                                 len(idx), draws=draws, seed=seed)
        if ew_net is not None:
            ei = ew_net[idx]
            ni = n[idx]
            m["active_vs_ew_pct"] = float((ni.mean() - ei.mean()) * 12 * 100)
            m["active_vs_ew_ci_pct"] = block_boot_ci(lambda j: (ni[j].mean() - ei[j].mean()) * 1200,
                                                     len(idx), draws=draws, seed=seed)
        if baskets:
            m["random"] = {k: random_block(g, n, bk, spy, rf, idx) for k, bk in baskets.items()}
            a_net = m["net"]["alpha_pct"]
            m["beats_p95_plain"] = bool(a_net > m["random"]["plain"]["p95"]["net_alpha"]) if "plain" in m["random"] else None
            m["beats_p95_tier"] = bool(a_net > m["random"]["tier"]["p95"]["net_alpha"]) if "tier" in m["random"] else None
            m["beats_p95"] = bool(m["beats_p95_plain"] and m["beats_p95_tier"])
        out[name] = m
    return out


def evaluate_world_arm(world: dict, key: str, days: list, *, table: dict, baskets_n: int, draws: int,
                       seed, ew_net=None, daily=None, stress_table=None) -> dict:
    """run_arm + both basket kinds + evaluate (used by the study and by the synthetic tests)."""
    arm = run_arm(world, key, table=table)
    bk = {kind: run_random(world, arm, key, kind=kind, table=table, draws=baskets_n,
                           seed=[int(seed), ARMS.index(key), k])
          for k, kind in enumerate(("plain", "tier"))}
    stress = run_arm(world, key, table=table, mult=COST_STRESS_MULT) if stress_table else None
    ev = evaluate(arm, world, split_index(world, days), ew_net=ew_net, baskets=bk, daily=daily,
                  draws=draws, seed=seed, stress=stress)
    return {"run": arm, "baskets": bk, "eval": ev}


def breakeven_mult(world: dict, key: str, *, table: dict, lo=0.0, hi=20.0) -> Optional[float]:
    """The multiple of the cost table at which the arm's full net alpha is 0 (bisection)."""
    spy, rf = world["spy"], world["rf"]

    def a(m):
        r = run_arm(world, key, table=table, mult=m)["net"][0]
        return alpha_beta(r - rf, spy - rf)[0]
    alo, ahi = a(lo), a(hi)
    if not (np.isfinite(alo) and np.isfinite(ahi)) or alo <= 0:
        return 0.0 if np.isfinite(alo) and alo <= 0 else None
    if ahi > 0:
        return None
    for _ in range(30):
        mid = (lo + hi) / 2
        if a(mid) > 0:
            lo = mid
        else:
            hi = mid
    return round((lo + hi) / 2, 3)


# ── spreads ──────────────────────────────────────────────────────────────────────────────────────
def ticker_on(panel: dict, n: int, day_idx: int) -> Optional[str]:
    ta = (panel.get("ticker_at") or {}).get(n) or []
    out = None
    for d, t in ta:
        if d <= day_idx:
            out = t
    return out


def _ts_ns(day_iso: str, hm: tuple) -> int:
    d = date.fromisoformat(day_iso)
    return int(datetime(d.year, d.month, d.day, hm[0], hm[1], tzinfo=ET).timestamp() * 1e9)


def spread_requests(panel: dict, feats_by_f: dict, *, seed=SEED) -> list:
    """Each year's June formation: SPREAD_SAMPLE_N W names per tier (seeded), read at the execution day."""
    days = panel["days"]
    out = []
    rng = np.random.default_rng(seed)
    for f in sorted(feats_by_f):
        if days[f][5:7] != "06":
            continue
        ft = feats_by_f[f]
        e = f + EXEC_LAG
        for k in range(1, SPREAD_TIERS + 1):
            pool = sorted(ft.index[(ft["in_w"]) & (ft["tier"] == k)])
            pick = sorted(rng.choice(pool, size=min(SPREAD_SAMPLE_N, len(pool)), replace=False)) if pool else []
            for cik in pick:
                t = ticker_on(panel, int(ft.loc[cik, "chain"]), e)
                if t:
                    out.append({"year": int(days[e][:4]), "tier": k, "cik": cik, "ticker": t, "day": days[e],
                                "ts": [_ts_ns(days[e], hm) for hm in SPREAD_TIMES_ET]})
    return out


def spread_table(samples: dict, requests_: list, *, min_n: int = SPREAD_MIN_N) -> dict:
    """{year: [mean bps t1..t5]} + medians + n; a tier-year under min_n takes the nearest year with
    enough names and says so in carried_years; none at all -> ValueError (never a silent 0)."""
    by = defaultdict(list)
    for rq in requests_:
        v = samples.get((rq["ticker"], rq["day"]))
        if v is not None and np.isfinite(v):
            by[(rq["year"], rq["tier"])].append(float(v))
    years = sorted({rq["year"] for rq in requests_})
    mean, med, n, carried = {}, {}, {}, {}
    for y in years:
        mean[str(y)], med[str(y)], n[str(y)] = [], [], []
        for k in range(1, SPREAD_TIERS + 1):
            ok = [yy for yy in years if len(by[(yy, k)]) >= min_n]
            if not ok:
                raise ValueError(f"no year has {min_n} spread reads for tier {k}")
            src = y if y in ok else min(ok, key=lambda yy: (abs(yy - y), yy))
            if src != y:
                carried[f"{y}-t{k}"] = src
            vals = by[(src, k)]
            mean[str(y)].append(float(np.mean(vals)))
            med[str(y)].append(float(np.median(vals)))
            n[str(y)].append(len(by[(y, k)]))
    return {"bps": mean, "median_bps": med, "sample_n": n, "carried_years": carried}


# ── survivorship ─────────────────────────────────────────────────────────────────────────────────
def held_chain_ends(panel: dict, world: dict, run: dict) -> dict:
    un = panel["unadj"]
    fin = np.isfinite(un)
    last = np.where(fin.any(0), un.shape[0] - 1 - np.argmax(fin[::-1], axis=0), -1)
    out = {"delisted": 0, "handoff_end": 0, "rename_break": 0}
    pre = defaultdict(list)
    adjc = panel["adjc"]
    for p, (f, e, end) in enumerate(world["periods"]):
        for c in np.flatnonzero(run["weights"][p] > 0):
            n = world["chain"][p][c]
            k = panel["end_kind"][n]
            if k != "alive" and e <= last[n] < end:
                out[k] = out.get(k, 0) + 1
                lb = last[n]
                if lb - 21 >= 0 and np.isfinite(adjc[lb, n]) and np.isfinite(adjc[lb - 21, n]):
                    pre[k].append(float(adjc[lb, n] / adjc[lb - 21, n] - 1) * 100)
    return {"counts": out, "pre_end_21d_return": {k: (float(np.mean(v)) if v else None) for k, v in pre.items()}}


def largest_held_losses(panel: dict, world: dict, run: dict, top: int = 40) -> tuple:
    """The `top` largest one-day losses of held names (day, ticker, return, weight at the fill), the
    count of held gap days, and every held glitch day."""
    gaps = panel.get("gap_days") or {}
    gl = panel.get("glitch_days") or {}
    best_v = np.zeros(0)
    best_meta = np.zeros((0, 3))
    gap_n, glitches = 0, []
    for p, (f, e, end) in enumerate(world["periods"]):
        w = run["weights"][p]
        cols = np.flatnonzero(w > 0)
        if not len(cols):
            continue
        chs = world["chain"][p][cols]
        seg = np.asarray(panel["tr"][e + 1:end + 1][:, chs], np.float64)
        dd, kk = np.nonzero(np.isfinite(seg))
        v = seg[dd, kk]
        meta = np.column_stack([dd + e + 1, chs[kk], w[cols][kk]])
        allv = np.concatenate([best_v, v])
        allm = np.concatenate([best_meta, meta])
        if len(allv) > top:
            keep = np.argpartition(allv, top)[:top]
            allv, allm = allv[keep], allm[keep]
        best_v, best_meta = allv, allm
        for n in chs:
            gap_n += sum(1 for g in gaps.get(int(n)) or [] if e < g <= end)
            for g in gl.get(int(n)) or []:
                if e < g <= end:
                    glitches.append({"day": panel["days"][g], "ticker": ticker_on(panel, int(n), g)})
    order = np.argsort(best_v, kind="mergesort")
    days = panel["days"]
    out = [{"day": days[int(best_meta[i, 0])], "ticker": ticker_on(panel, int(best_meta[i, 1]), int(best_meta[i, 0])),
            "ret_pct": round(float(best_v[i]) * 100, 2), "weight_pct": round(float(best_meta[i, 2]) * 100, 3)}
           for i in order]
    return out, gap_n, glitches


# ── as-filed audit ───────────────────────────────────────────────────────────────────────────────
def _eq(a, b) -> bool:
    return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(a)), abs(float(b)))


def classify_row(vx_val, facts: list) -> str:
    """facts = [(filed, val)] ordered by filing date."""
    if not facts:
        return "no_sec_fact"
    vals = [v for _, v in facts]
    if all(_eq(v, vals[0]) for v in vals):
        return "unchanged_eq" if _eq(vx_val, vals[0]) else "unchanged_neq"
    if _eq(vx_val, vals[0]):
        return "vx_first"
    if any(_eq(vx_val, v) for v in vals[1:]):
        return "vx_later"
    return "vx_neither"


def audit_rows(fy_rows: list, sec_assets: list, sec_gp: list) -> dict:
    """Per dated vX FY row: the SEC 10-K / 10-K/A facts of the same period end (and start, for gross
    profit), filed on or after the period end (the vX rule; sec.gov carries a few earlier-stamped
    facts, e.g. Ligand 2014: a 2014-12-01 'filing' of the 2014-12-31 balance), by filing date."""
    out = {"assets": defaultdict(int), "gross_profit": defaultdict(int), "vx_later": []}
    for fd, end, start, gp, src, assets in fy_rows:
        fa = sorted((filed, val) for s, e, filed, form, val in (sec_assets or [])
                    if e == end and str(form).startswith("10-K") and str(filed) >= end)
        out["assets"][classify_row(assets, fa)] += 1
        if classify_row(assets, fa) == "vx_later":
            out["vx_later"].append({"concept": "Assets", "end": end, "filed": fd})
        if gp is None:
            continue
        if src == "derived":
            out["gross_profit"]["derived_not_checked"] += 1
            continue
        fg = sorted((filed, val) for s, e, filed, form, val in (sec_gp or [])
                    if e == end and s == start and str(form).startswith("10-K") and str(filed) >= end)
        k = classify_row(gp, fg)
        out["gross_profit"][k] += 1
        if k == "vx_later":
            out["vx_later"].append({"concept": "GrossProfit", "end": end, "filed": fd})
    return out


def asfiled_audit(panel: dict, g_ever: list, *, fetch=None, n: int = ASFILED_SAMPLE_N, seed=SEED) -> dict:
    fetch = fetch or QD.sec_concept
    rng = np.random.default_rng(seed)
    pick = sorted(rng.choice(sorted(g_ever), size=min(n, len(g_ever)), replace=False)) if g_ever else []
    tot = {"assets": defaultdict(int), "gross_profit": defaultdict(int)}
    later, done, stopped = [], 0, None
    for cik in pick:
        try:
            sa = fetch(cik, "Assets")
            sg = fetch(cik, "GrossProfit")
        except QD.SecStop as exc:
            stopped = str(exc)
            break
        res = audit_rows(panel["fund"][cik]["fy"], sa or [], sg or [])
        for k in ("assets", "gross_profit"):
            for kk, v in res[k].items():
                tot[k][kk] += v
        for x in res["vx_later"]:
            later.append({"cik": cik, "name": panel["fund"][cik].get("name"), **x})
        done += 1
    keys_a = ("unchanged_eq", "unchanged_neq", "vx_first", "vx_later", "vx_neither", "no_sec_fact")
    return {"ciks": done, "sampled": len(pick), "stopped": stopped,
            "assets": {"rows": int(sum(tot["assets"].values())), **{k: int(tot["assets"].get(k, 0)) for k in keys_a}},
            "gross_profit": {"rows": int(sum(tot["gross_profit"].values())),
                             **{k: int(tot["gross_profit"].get(k, 0)) for k in keys_a + ("derived_not_checked",)}},
            "vx_later_examples": later}


# ── first-filed swap (Ajay 12-12, his pick "Use first-filed") ──────────────────────────────────────
FIRSTFILED_FORMS = ("10-K", "10-Q", "20-F", "40-F")     # the ask: original forms; "<form>/A" is an amendment
GP_REV_TAGS = ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet")  # the ask's order
GP_COST_TAGS = ("CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold")                     # the ask's order
FF_SRC_ASSETS = ("vx_firstfiled", "swapped_to_firstfiled", "vx_no_sec_fact", "vx_unverifiable", "vx_ff_ambiguous")
FF_SRC_GP = ("vx_firstfiled", "swapped_to_firstfiled", "vx_no_sec_fact", "gp_unverifiable", "vx_ff_ambiguous")
FF_SRC = tuple(dict.fromkeys(FF_SRC_ASSETS + FF_SRC_GP))
GP_COV = ("gp_checked", "gp_swapped", "gp_unverifiable", "gp_no_sec_fact")
GP_UNVERIFIABLE_WHY = ("no_match", "filed_after_vx")    # vX equals no derivation · no fact filed by the vX date


def _amendment(form) -> bool:
    return str(form).endswith("/A")


def _ff_form(form) -> bool:
    f = str(form)
    return (f[:-2] if f.endswith("/A") else f) in FIRSTFILED_FORMS


def period_facts(facts: list, end: str, start=None, *, duration: bool = False) -> list:
    """[(filed, is_amendment, form, val)] of one period (the end; the start too for a duration), the forms of
    FIRSTFILED_FORMS and their amendments, filed on or after the period end (the audit's vX rule), earliest
    first and an original before an amendment of the same day."""
    out = [(str(filed), _amendment(form), str(form), float(val)) for s_, e, filed, form, val in facts or []
           if e == end and (not duration or s_ == start) and _ff_form(form) and str(filed) >= end]
    return sorted(out, key=lambda x: (x[0], x[1]))


def filed_by(pf: list, fd: str) -> list:
    """The facts of `pf` filed on or before the vX filing date `fd` — the only ones vX can have read (12-13
    audit: a fact sec.gov first shows in a LATER filing is a restated / reclassified comparative, never the
    original filing's number). Sorted input -> a sorted prefix."""
    return [x for x in pf if x[0] <= fd]


def first_filed(pf: list) -> Optional[dict]:
    """The earliest-filed fact of `period_facts` output: {"val", "filed", "form", "tied": [vals of the same
    first slot]}; an amendment wins only when it is the first filing of the number. None when no fact."""
    if not pf:
        return None
    slot = [x for x in pf if (x[0], x[1]) == (pf[0][0], pf[0][1])]
    return {"val": pf[0][3], "filed": pf[0][0], "form": pf[0][2], "tied": [x[3] for x in slot]}


def _ff_decide(vx_val, ff: Optional[dict]) -> str:
    if ff is None:
        return "vx_no_sec_fact"
    if any(_eq(vx_val, v) for v in ff["tied"]):
        return "vx_firstfiled"
    if not all(_eq(v, ff["tied"][0]) for v in ff["tied"]):
        return "vx_ff_ambiguous"                         # two first facts disagree: vX kept, printed
    return "swapped_to_firstfiled"


def _tag_facts(facts: dict, tags: tuple, end: str, start) -> list:
    """[(filed, is_amendment, tag_index, tag, val)] of the period over EVERY tag of `tags`: earliest filing first,
    an original before an amendment, then the ask's tag order (filing date beats tag order — 12-13 audit)."""
    out = [(filed, am, i, t, val) for i, t in enumerate(tags)
           for filed, am, _form, val in period_facts(facts.get(t), end, start, duration=True)]
    return sorted(out, key=lambda x: (x[0], x[1], x[2]))


def gp_derivation(gp_vx, facts: dict, end: str, start, fd: Optional[str] = None) -> dict:
    """GP checked as revenues minus cost, for a period whose GrossProfit fact (if any) was not filed by the vX
    date `fd`. Each side is the earliest-filed fact over ALL its tags (GP_REV_TAGS, GP_COST_TAGS; the ask's
    order breaks a same-filing tie) among those filed on or before `fd` (None = no date bound).
    "gp_checked": vX equals a difference of the two first filing slots. "gp_swapped": vX equals only some other
    difference (any filing date, a later one included) -> replaced by the first-filed difference, dated the
    later of its two filings (<= fd). "gp_unverifiable" (vX kept, printed): vX equals no difference (why
    "no_match"), or both sides have facts but none filed by `fd` (why "filed_after_vx"). "gp_no_sec_fact": a
    side has no fact at all."""
    ra, ca = _tag_facts(facts, GP_REV_TAGS, end, start), _tag_facts(facts, GP_COST_TAGS, end, start)
    if not ra or not ca:
        return {"cov": "gp_no_sec_fact", "rev_tag": ra[0][3] if ra else None, "cost_tag": ca[0][3] if ca else None}
    if fd is not None and (ra[0][0] > fd or ca[0][0] > fd):      # sorted: the first fact is the earliest
        return {"cov": "gp_unverifiable", "why": "filed_after_vx", "rev_tag": ra[0][3], "cost_tag": ca[0][3]}
    r0, c0 = ra[0], ca[0]
    d0 = r0[4] - c0[4]
    out = {"rev_tag": r0[3], "cost_tag": c0[3], "derived": d0, "filed": max(r0[0], c0[0]),
           "rev_filed": r0[0], "cost_filed": c0[0]}
    ri = [i for i, x in enumerate(ra) if x[:2] == r0[:2]]           # the first filing slot of each side
    ci = [j for j, x in enumerate(ca) if x[:2] == c0[:2]]
    if any(_eq(gp_vx, ra[i][4] - ca[j][4]) for i in ri for j in ci):
        return {**out, "cov": "gp_checked"}
    if any(_eq(gp_vx, ra[i][4] - ca[j][4]) for i in range(len(ra)) for j in range(len(ca))
           if not (i in ri and j in ci)):
        return {**out, "cov": "gp_swapped"}
    return {**out, "cov": "gp_unverifiable", "why": "no_match"}


def swap_fy_row(row: tuple, facts: dict) -> tuple:
    """(new_row, provenance) for one vX FY row (fd, end, start, gp, gp_src, assets). Only facts filed on or before
    the vX filing date `fd` can replace a vX value (12-13 audit: AZZ 2013, MARA 2022). Assets: vX differs
    (`_eq`) from the earliest such fact -> swapped to it; sec.gov has facts but none by `fd` ->
    "vx_unverifiable", vX kept. Gross profit: the GrossProfit fact the same way; when it has none by `fd`, the
    revenues - cost check of `gp_derivation`. A swapped value's date is its first filing (<= fd); the row is
    available when its last value is (the max of the value dates; an unswapped value keeps the vX date)."""
    fd, end, start, gp, gsrc, assets = row
    prov = {"fd_vx": fd, "assets_vx": assets, "gp_vx": gp, "gp": None, "gp_cov": None}
    pfa = period_facts(facts.get("Assets"), end)
    ffa = first_filed(filed_by(pfa, fd))
    if ffa is not None:
        prov["assets"] = _ff_decide(assets, ffa)
        prov["assets_ff"] = [ffa["val"], ffa["filed"], ffa["form"]]
    else:
        prov["assets"] = "vx_unverifiable" if pfa else "vx_no_sec_fact"
        if pfa:
            f0 = first_filed(pfa)
            prov["assets_ff"] = [f0["val"], f0["filed"], f0["form"]]
    a_date = fd
    if prov["assets"] == "swapped_to_firstfiled":
        assets, a_date = ffa["val"], ffa["filed"]
    dates = [a_date]
    if gp is not None:
        pfg = period_facts(facts.get("GrossProfit"), end, start, duration=True)
        ffg = first_filed(filed_by(pfg, fd))
        g_date = fd
        if ffg is not None:
            prov["gp"] = _ff_decide(gp, ffg)
            prov["gp_ff"] = [ffg["val"], ffg["filed"], ffg["form"]]
            if prov["gp"] == "swapped_to_firstfiled":
                gp, g_date = ffg["val"], ffg["filed"]
        else:
            prov["gp_tag_after_vx"] = bool(pfg)
            dv = gp_derivation(gp, facts, end, start, fd)
            if dv["cov"] == "gp_no_sec_fact" and pfg:
                dv = {**dv, "cov": "gp_unverifiable", "why": "filed_after_vx"}
            prov["gp_cov"] = dv["cov"]
            prov["gp_why"] = dv.get("why")
            prov["gp"] = {"gp_checked": "vx_firstfiled", "gp_swapped": "swapped_to_firstfiled",
                          "gp_unverifiable": "gp_unverifiable", "gp_no_sec_fact": "vx_no_sec_fact"}[dv["cov"]]
            if "derived" in dv:
                prov["gp_ff"] = [dv["derived"], dv["filed"], f"{dv['rev_tag']}-{dv['cost_tag']}"]
            if dv["cov"] == "gp_swapped":
                gp, g_date = dv["derived"], dv["filed"]
        dates.append(g_date)
    new_fd = max(dates)
    return (new_fd, end, start, gp, gsrc, assets), prov


def fetch_facts(cik: str, fy_rows: list, fetch) -> Optional[dict]:
    """{concept: facts} for one CIK: Assets and GrossProfit always; EVERY revenue tag, then every cost tag, only
    when a vX gross profit has no GrossProfit fact filed by its vX date (the earliest fact over all tags is
    needed, so no tag is skipped); cost only when a revenue fact exists for such a period. None when a read
    failed (re-run resumes)."""
    facts = {}
    for c in ("Assets", "GrossProfit"):
        facts[c] = fetch(cik, c)
        if facts[c] is None:
            return None
    need = {(r[1], r[2]) for r in fy_rows if r[3] is not None
            and not filed_by(period_facts(facts["GrossProfit"], r[1], r[2], duration=True), r[0])}
    if not need:
        return facts
    for t in GP_REV_TAGS:
        facts[t] = fetch(cik, t)
        if facts[t] is None:
            return None
    if not any(_tag_facts(facts, GP_REV_TAGS, e, s) for e, s in need):
        return facts                                      # cost is asked only where a revenue fact exists
    for t in GP_COST_TAGS:
        facts[t] = fetch(cik, t)
        if facts[t] is None:
            return None
    return facts


def _ticker_of(ent: dict) -> Optional[str]:
    cl = ent.get("claims") or []
    return cl[-1][1][0] if cl and cl[-1][1] else None


def firstfiled_swap(fund: dict, ciks: list, *, fetch, log=None) -> dict:
    """Swap every FY row of `ciks` in `fund` (in place) to its first-filed values. The vX rows are kept once
    in ent["fy_vx"] and are always the input (a re-run never swaps a swapped row); ent["fy_src"] is the
    provenance aligned with the new, re-sorted ent["fy"]. A SecStop ends the pass (stopped); a failed read
    leaves that CIK as vX (unread) — the stage is complete only with neither."""
    cnt = {"assets": defaultdict(int), "gross_profit": defaultdict(int), "gp_cov": defaultdict(int),
           "gp_why": defaultdict(int), "dates": defaultdict(int)}
    swaps, unverif, a_unverif, unread, stopped, done, tag_after = [], [], [], [], None, 0, 0
    for k, cik in enumerate(ciks):
        ent = fund.get(cik)
        if ent is None:
            continue
        vx_rows = ent.get("fy_vx") if ent.get("fy_vx") is not None else list(ent.get("fy") or [])
        try:
            facts = fetch_facts(cik, vx_rows, fetch)
        except QD.SecStop as exc:
            stopped = str(exc)
            break
        if facts is None:
            unread.append(cik)
            continue
        pairs = [swap_fy_row(r, facts) for r in vx_rows]
        pairs.sort(key=lambda x: (x[0][0], x[0][1]))
        ent["fy_vx"] = vx_rows
        ent["fy"] = [r for r, _ in pairs]
        ent["fy_src"] = [pv for _, pv in pairs]
        for r, pv in pairs:
            cnt["assets"][pv["assets"]] += 1
            cnt["dates"]["later" if r[0] > pv["fd_vx"] else "earlier" if r[0] < pv["fd_vx"] else "same"] += 1
            if pv["gp"] is not None:
                cnt["gross_profit"][pv["gp"]] += 1
            if pv["gp_cov"] is not None:
                cnt["gp_cov"][pv["gp_cov"]] += 1
            if pv.get("gp_why"):
                cnt["gp_why"][pv["gp_why"]] += 1
            tag_after += bool(pv.get("gp_tag_after_vx"))
            base = {"cik": cik, "ticker": _ticker_of(ent), "name": ent.get("name"), "end": r[1],
                    "fd_vx": pv["fd_vx"], "fd_new": r[0]}
            if pv["assets"] == "swapped_to_firstfiled":
                swaps.append({**base, "concept": "Assets", "vx": pv["assets_vx"], "first_filed": pv["assets_ff"]})
            if pv["assets"] == "vx_unverifiable":
                a_unverif.append({**base, "vx": pv["assets_vx"], "first_sec_fact": pv.get("assets_ff")})
            if pv["gp"] == "swapped_to_firstfiled":
                swaps.append({**base, "concept": "GrossProfit", "vx": pv["gp_vx"], "first_filed": pv["gp_ff"],
                              "via": "derived" if pv["gp_cov"] == "gp_swapped" else "tag"})
            if pv["gp_cov"] == "gp_unverifiable":
                unverif.append({**base, "vx": pv["gp_vx"], "why": pv.get("gp_why"),
                                "derived_first_filed": pv.get("gp_ff")})
        done += 1
        if log is not None and (k + 1) % 100 == 0:
            log(f"firstfiled {k + 1}/{len(ciks)}")
    return {"ciks": len(ciks), "ciks_read": done, "unread": unread, "stopped": stopped,
            "complete": stopped is None and not unread and done == len([c for c in ciks if c in fund]),
            "rows": int(sum(cnt["assets"].values())),
            "assets": {k: int(cnt["assets"].get(k, 0)) for k in FF_SRC_ASSETS},
            "gross_profit": {"rows": int(sum(cnt["gross_profit"].values())),
                             **{k: int(cnt["gross_profit"].get(k, 0)) for k in FF_SRC_GP}},
            "gp_cov": {k: int(cnt["gp_cov"].get(k, 0)) for k in GP_COV},
            "gp_unverifiable_why": {k: int(cnt["gp_why"].get(k, 0)) for k in GP_UNVERIFIABLE_WHY},
            "gp_tag_only_after_vx": int(tag_after),
            "row_dates": {k: int(cnt["dates"].get(k, 0)) for k in ("same", "earlier", "later")},
            "swaps": swaps, "gp_unverifiable_rows": unverif, "assets_unverifiable_rows": a_unverif}


FF_LISTS = ("swaps", "gp_unverifiable_rows", "assets_unverifiable_rows")    # firstfiled.json only, never meta


def wg_ever(feats) -> list:
    """Every CIK in W or G at one formation or more (G is inside W)."""
    s = set()
    for ft in (feats.values() if isinstance(feats, dict) else feats):
        s |= set(ft.index[ft["in_w"] | ft["in_g"]])
    return sorted(s)


def firstfiled_wg_diff(panel: dict, feats_vx, feats, forms: list, *, top: int = 10) -> dict:
    """W and G rows (company x formation) the swap moved: in on the vX rows (`feats_vx`) and out on the swapped
    rows (`feats`) = lost, the reverse = gained. Each lost row by what `fy_asof` reads at that formation on
    fy vs fy_vx: "no_fy_row", "older_fy_row" (an older period end), "same_fy_row" (same end, swapped values),
    "newer_fy_row". `top` = the companies losing the most G rows, printed (a count, not a cut)."""
    days = panel["days"]
    c: dict = defaultdict(int)
    by_cik: dict = defaultdict(int)
    fa = [feats_vx[f] for f in forms] if isinstance(feats_vx, dict) else list(feats_vx)
    fb = [feats[f] for f in forms] if isinstance(feats, dict) else list(feats)
    for f, a, b in zip(forms, fa, fb):
        for col, tag in (("in_w", "w"), ("in_g", "g")):
            sa, sb = set(a.index[a[col]]), set(b.index[b[col]])
            c[f"{tag}_gained"] += len(sb - sa)
            for cik in sa - sb:
                c[f"{tag}_lost"] += 1
                ent = panel["fund"].get(cik) or {}
                vx = ent.get("fy_vx") if ent.get("fy_vx") is not None else ent.get("fy")
                r_vx, r = fy_asof(vx, days[f]), fy_asof(ent.get("fy"), days[f])
                k = ("no_fy_row" if r is None or r_vx is None else "older_fy_row" if r[1] < r_vx[1]
                     else "newer_fy_row" if r[1] > r_vx[1] else "same_fy_row")
                c[f"{tag}_lost_{k}"] += 1
                if tag == "g":
                    by_cik[cik] += 1
    keys = [f"{t}_{x}" for t in ("w", "g") for x in ("lost", "gained", "lost_no_fy_row", "lost_older_fy_row",
                                                       "lost_same_fy_row", "lost_newer_fy_row")]
    worst = sorted(by_cik.items(), key=lambda x: (-x[1], x[0]))[:top]
    return {**{k: int(c.get(k, 0)) for k in keys}, "ciks_losing_g": len(by_cik),
            "top_g_lost": [{"cik": k, "ticker": _ticker_of(panel["fund"].get(k) or {}), "g_rows": int(v)}
                           for k, v in worst]}


def firstfiled_g_shares(panel: dict, feats, forms: list, feats_vx=None) -> dict:
    """Over every G row (a company at a formation): the provenance of the FY row it read — swapped per concept,
    the GP coverage classes, and the share of G rows of each; "no_provenance" = a G row of a CIK the swap
    never read (must be 0). With `feats_vx` (the features on the vX rows) also "wg_diff", the W / G rows the
    swap moved (`firstfiled_wg_diff`)."""
    days = panel["days"]
    c = defaultdict(int)
    n = 0
    fts = [feats[f] for f in forms] if isinstance(feats, dict) else list(feats)
    for f, ft in zip(forms, fts):
        for cik in ft.index[ft["in_g"]]:
            ent = panel["fund"].get(cik) or {}
            fy = ent.get("fy") or []
            best = fy_asof(fy, days[f])
            n += 1
            src = ent.get("fy_src")
            if best is None or src is None:
                c["no_provenance"] += 1
                continue
            pv = src[next(i for i, r in enumerate(fy) if r is best)]
            c["assets_" + pv["assets"]] += 1
            c["gp_" + str(pv["gp"])] += 1
            c[pv["gp_cov"] or "gp_tag_fact"] += 1
    keys = (("assets_swapped_to_firstfiled", "assets_vx_unverifiable", "gp_swapped_to_firstfiled") + GP_COV
            + ("gp_tag_fact", "no_provenance"))
    out = {"g_rows": n, **{k: {"n": int(c.get(k, 0)), "share": round(c.get(k, 0) / n, 4) if n else None}
                           for k in keys}}
    if feats_vx is not None:
        out["wg_diff"] = firstfiled_wg_diff(panel, feats_vx, feats, forms)
    return out


def firstfiled_lines(ff: Optional[dict]) -> list:
    """The first-filed counts as printed beside the as-filed stage and the run gate's stop lines."""
    if not ff:
        return ["first-filed: no swap on record (stage firstfiled)"]
    g = ff.get("g_shares") or {}

    def sh(k):
        x = g.get(k) or {}
        return f"{x.get('n')} ({x.get('share')} of {g.get('g_rows')} G rows)" if x else "n/a"
    a, gp, cov = ff.get("assets") or {}, ff.get("gross_profit") or {}, ff.get("gp_cov") or {}
    why, rd = ff.get("gp_unverifiable_why") or {}, ff.get("row_dates") or {}
    out = [f"first-filed: rows swapped Assets {a.get('swapped_to_firstfiled')} · GrossProfit "
           f"{gp.get('swapped_to_firstfiled')} (of {ff.get('rows')} FY rows, {ff.get('ciks_read')}/{ff.get('ciks')} CIKs, "
           f"complete {ff.get('complete')}) · Assets unverifiable (no SEC fact by the vX date, vX kept) "
           f"{a.get('vx_unverifiable')}",
           f"first-filed GP coverage: gp_checked {cov.get('gp_checked')} · gp_swapped {cov.get('gp_swapped')} · "
           f"gp_unverifiable {cov.get('gp_unverifiable')} (no_match {why.get('no_match')}, filed_after_vx "
           f"{why.get('filed_after_vx')}) · gp_no_sec_fact {cov.get('gp_no_sec_fact')} (FY rows)",
           f"first-filed row dates vs vX: same {rd.get('same')} · earlier {rd.get('earlier')} · later {rd.get('later')}",
           f"first-filed share of G rows: gp_checked {sh('gp_checked')} · gp_swapped {sh('gp_swapped')} · "
           f"gp_unverifiable {sh('gp_unverifiable')} · gp_no_sec_fact {sh('gp_no_sec_fact')} · "
           f"Assets swapped {sh('assets_swapped_to_firstfiled')} · GP swapped {sh('gp_swapped_to_firstfiled')}"]
    d = g.get("wg_diff")
    if d:
        out.append(f"first-filed W/G rows moved (vX rows -> swapped rows): W lost {d.get('w_lost')} gained "
                   f"{d.get('w_gained')} · G lost {d.get('g_lost')} gained {d.get('g_gained')} across "
                   f"{d.get('ciks_losing_g')} companies · G lost by FY row read: older {d.get('g_lost_older_fy_row')}"
                   f" · none {d.get('g_lost_no_fy_row')} · same {d.get('g_lost_same_fy_row')} · newer "
                   f"{d.get('g_lost_newer_fy_row')}")
    return out


# ── today's list ─────────────────────────────────────────────────────────────────────────────────
def today_list(panel: dict, *, as_of: str, fetch_v1=QD.fetch_v1_annual, top_n: int = TODAY_TOP_N) -> dict:
    """Universe G at the as_of close, ranked by qlv. v1 is asked only for a CIK whose newest vX FY end
    is <= V1_STALE_END and that passes every non-fundamental rule; used when its period end is newer."""
    from sepa import massive_fundamentals as MF
    days = panel["days"]
    f = len(days) - 1
    if days[f] != as_of:
        raise ValueError(f"the panel ends {days[f]}, not {as_of}")
    pre = features(panel, f)
    override, src, unread, refreshed = {}, {}, 0, 0
    for cik, r in pre.iterrows():
        if r["chain"] < 0 or not r["nonfund_ok"]:
            continue
        fy = panel["fund"].get(cik, {}).get("fy") or []
        newest = max((x[1] for x in fy), default="")
        if newest > V1_STALE_END:
            continue
        t = ticker_on(panel, int(r["chain"]), f)
        if not t:
            continue
        try:
            v1 = fetch_v1(t)
        except MF.FinancialsUnavailable:
            v1 = None
        if v1 is None:
            unread += 1
            continue
        if not v1.get("end_date") or str(v1["end_date"]) <= newest or not v1.get("assets"):
            continue
        filed = str(v1.get("filing_date") or as_of)[:10]
        filed = min(filed, as_of)
        ent = dict(panel["fund"][cik])
        ent["fy"] = list(fy) + [(filed, str(v1["end_date"])[:10], None, v1.get("gp"), "v1", float(v1["assets"]))]
        override[cik] = ent
        src[cik] = "v1 latest filing"
        refreshed += 1
    feat = features(panel, f, fund_override=override)
    sc = scores(feat)
    q = sc["qlv"].sort_values(ascending=False, kind="mergesort")
    top = []
    for cik in q.index[:top_n]:
        r = feat.loc[cik]
        top.append({"symbol": ticker_on(panel, int(r["chain"]), f), "cik": cik, "rank": round(float(q[cik]), 4),
                    "gpa": round(float(r["gpa"]), 4), "gpa_src": src.get(cik, "vX as filed"),
                    "fy_end": r["fy_end"], "filed": r["filed"], "sigma_252_pct": round(float(r["sigma"]), 3),
                    "rank_q": round(float(sc["q"][cik]), 4), "rank_lv": round(float(sc["lv_g"][cik]), 4),
                    "cap_usd": round(float(r["cap"])), "dollar_vol_usd": round(float(r["dvol"]))})
    return {"as_of": as_of, "fundamentals_through": (panel["meta"].get("manifest") or {}).get("newest_filing_date"),
            "n_eligible": int(feat["in_g"].sum()), "n_top_quintile": int((q > 1.0 - ENTER_TOP).sum()),
            "v1_refreshed_n": refreshed, "v1_unreadable_n": unread, "top": top}


# ── run log ──────────────────────────────────────────────────────────────────────────────────────
def _sha(paths) -> str:
    h = hashlib.sha256()
    for p in paths:
        h.update(Path(p).read_bytes())
    return h.hexdigest()


def run_log(out_dir, triple: tuple, verdict_: str, verdict_kind, *, write: bool = True, utc: str = "") -> dict:
    """Append-only <out>/runs.jsonl. kind = replay (same triple seen) | first | post_hoc."""
    p = Path(out_dir) / "runs.jsonl"
    prior = []
    if p.exists():
        for line in p.read_text().splitlines():
            try:
                prior.append(json.loads(line))
            except ValueError:
                continue
    tri = list(triple)
    same = [x for x in prior if x.get("triple") == tri]
    others = []
    for x in prior:
        t = x.get("triple")
        if t != tri and t not in [o["triple"] for o in others]:
            others.append(x)
    kind = "replay" if same else ("first" if not prior else "post_hoc")
    if write:
        with open(p, "a") as fh:
            fh.write(json.dumps({"utc": utc, "triple": tri, "verdict": verdict_, "verdict_kind": verdict_kind,
                                 "kind": kind}) + "\n")
    return {"kind": kind, "prior_runs_n": len(others),
            "prior_runs": [{"prereg_commit": o["triple"][0], "verdict": o.get("verdict")} for o in others]}


# ── the study ────────────────────────────────────────────────────────────────────────────────────
def compute_feats(panel: dict, forms: list, *, extra_rows=()) -> dict:
    cache = Cache(panel, list(forms) + list(extra_rows))
    return {f: features(panel, f, cache=cache) for f in forms}


def _r(x, dp=3):
    if isinstance(x, (float, np.floating)):
        return None if not np.isfinite(x) else round(float(x), dp)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    if isinstance(x, np.ndarray):
        return [_r(v, dp) for v in x.tolist()]
    if isinstance(x, dict):
        return {str(k): _r(v, dp) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_r(v, dp) for v in x]
    return x


def _sens_arms(panel: dict, feats: list, forms: list, *, table: dict, draws: int, seed) -> dict:
    """Every arm and both ew on one variant universe: net CAGR, alpha with its block-bootstrap CI, Sharpe,
    average holdings. No baskets, no verdict (a sensitivity line, never the verdict)."""
    w = make_world(panel, feats, forms)
    out = {}
    for key in list(ARMS) + ["ew_w", "ew_g"]:
        rr = run_arm(w, key, table=table) if key in ARMS else run_ew(w, key[-1], table=table)
        n = rr["net"][0]
        m = metrics(n, w["spy"], w["rf"])
        ci = block_boot_ci(_alpha_fn(n, w["spy"], w["rf"]), w["T"], draws=draws, seed=seed)
        out[key] = {"cagr_pct": m["cagr_pct"], "alpha_pct": m["alpha_pct"], "alpha_ci_pct": ci,
                    "sharpe": m["sharpe"], "avg_holdings": float(rr["n"][0].mean())}
    return out


def _otc_other(panel: dict, feats: list, forms: list, world: dict, runs: dict, ew: dict, *, table: dict) -> dict:
    """The other OTC treatment (QD.OTC_HANDOFF_AS_DELIST flipped): the delist -100% bound and the
    survivors-only gap per arm, against the main run (the main run's own numbers do not move: an ended
    chain is frozen at its last close either way)."""
    if panel.get("end_kind_alt") is None or panel.get("survivor_alt") is None:
        return {"skipped": "the panel has no end_kind_alt"}
    pa = dict(panel)
    pa["end_kind"], pa["survivor"] = panel["end_kind_alt"], panel["survivor_alt"]
    wz = make_world(pa, feats, forms, pr=period_returns(pa, forms, delist="zero"))
    ws = make_world(pa, feats, forms, mask=survivor_ciks(pa))
    out = {}
    for key in list(ARMS) + ["ew_w", "ew_g"]:
        base = runs[key]["run"] if key in runs else ew[key[-1]]
        mb = metrics(base["net"][0], world["spy"], world["rf"])
        rz = run_arm(wz, key, table=table) if key in ARMS else run_ew(wz, key[-1], table=table)
        mz = metrics(rz["net"][0], wz["spy"], wz["rf"])
        rs = run_arm(ws, key, table=table) if key in ARMS else run_ew(ws, key[-1], table=table)
        ms = metrics(rs["net"][0], ws["spy"], ws["rf"])
        out[key] = {"delist_zero_cagr_pct": mz["cagr_pct"], "delist_zero_alpha_pct": mz["alpha_pct"],
                    "survivors_only_cagr_pp": ms["cagr_pct"] - mb["cagr_pct"],
                    "survivors_only_alpha_pp": ms["alpha_pct"] - mb["alpha_pct"]}
    return out


def sensitivity(panel: dict, feats: list, forms: list, world: dict, runs: dict, ew: dict, *, table: dict,
                draws: int, seed) -> dict:
    """The other side of each audit 12-12 study rule (a / b / e of the defaults), never the verdict."""
    otc = np.asarray(panel.get("otc_handoff") if panel.get("otc_handoff") is not None else [], bool)
    keep = bool(EXCLUDE_SHARE_SUSPECT)                       # the other side: put them back / take them out
    fk = [feat_variant(ft, suspects=keep) for ft in feats]
    ff = [feat_variant(ft, dvol_floor=SENS_DVOL_FLOOR) for ft in feats]
    flagged = sum(int((ft["share_suspect"].astype(bool) & ((ft["reason"] == "E10") | ft["in_w"])).sum())
                  for ft in feats if "share_suspect" in ft)
    return {
        "otc_other_treatment": {"rule": f"QD.OTC_HANDOFF_AS_DELIST={not QD.OTC_HANDOFF_AS_DELIST}",
                                "chains_n": int(otc.sum()), "variants_per_arm": 2,
                                "arms": _otc_other(panel, feats, forms, world, runs, ew, table=table)},
        ("share_suspects_kept" if keep else "share_suspects_dropped"):
            {"rule": f"EXCLUDE_SHARE_SUSPECT={not keep}", "company_months_n": flagged, "variants_per_arm": 1,
             "arms": _sens_arms(panel, fk, forms, table=table, draws=draws, seed=seed)},
        "dvol_floor_min_dollar_vol": {"rule": f"dollar-volume floor SF.MIN_DOLLAR_VOL {SENS_DVOL_FLOOR:,.0f}",
                                      "variants_per_arm": 1,
                                      "arms": _sens_arms(panel, ff, forms, table=table, draws=draws, seed=seed)},
    }


def run_study(panel: dict, *, feats_by_f: dict, forms: list, table: dict, baskets_n: int = RANDOM_BASKETS,
              draws: int = DRAWS, seed=SEED, smoke: bool = False, verdict_fn=None) -> dict:
    """Every arm, both ew, SPY, the baskets, the bounds; returns the artifact body (no run-log fields)."""
    verdict_fn = verdict_fn or verdict
    days = panel["days"]
    feats = [feats_by_f[f] for f in forms]
    world = make_world(panel, feats, forms)
    sidx = split_index(world, days)
    ew = {u: run_ew(world, u, table=table) for u in ("w", "g")}
    arms, runs = {}, {}
    for key in ARMS:
        ew_net = ew[ARM_UNIVERSE[key]]["net"][0]
        r = evaluate_world_arm(world, key, days, table=table, baskets_n=baskets_n, draws=draws, seed=seed,
                               ew_net=ew_net, stress_table=True)
        daily = daily_curve(panel, world, r["run"])
        r["eval"]["full"]["max_dd_pct"] = metrics(r["run"]["gross"][0], world["spy"], world["rf"],
                                                  daily=daily)["max_dd_pct"]
        runs[key] = r
        arms[key] = r["eval"]
    for u in ("w", "g"):
        e = evaluate(ew[u], world, sidx, draws=draws, seed=seed)
        e["full"]["max_dd_pct"] = metrics(ew[u]["gross"][0], world["spy"], world["rf"],
                                          daily=daily_curve(panel, world, ew[u]))["max_dd_pct"]
        arms["ew_" + u] = e
    spy_run = {"gross": world["spy"][None, :], "net": world["spy"][None, :], "turnover": np.zeros((1, world["T"])),
               "cost": np.zeros((1, world["T"])), "n": np.ones((1, world["T"])), "counters": {}, "universe": None}
    arms["spy"] = evaluate(spy_run, world, sidx, draws=draws, seed=seed)
    # verdict: qlv only, the main run only (never a bound)
    v, vk = verdict_fn(arms["qlv"]["full"], arms["qlv"]["oos"])
    for key in ARMS:
        a = arms[key]
        a["full"]["ci_pos"] = bool(np.isfinite(a["full"]["net"]["alpha_ci_pct"][0]) and a["full"]["net"]["alpha_ci_pct"][0] > 0)
        if key == "qlv":
            a["full"]["verdict"], a["full"]["verdict_kind"] = v, vk
        else:
            dv, dk = _label(a["full"], a["oos"])
            a["full"]["verdict"], a["full"]["verdict_kind"] = dv, dk
            bp = bonferroni_pctile()
            rr = runs[key]
            n = rr["run"]["net"][0]
            ci = block_boot_ci(_alpha_fn(n, world["spy"], world["rf"]), world["T"], draws=draws, seed=seed, level=bp)
            bt = [random_block(rr["run"]["gross"][0], n, rr["baskets"][k], world["spy"], world["rf"], sidx["full"], pct=bp)
                  for k in ("plain", "tier")]
            a["full"]["bonferroni_pass"] = bool(np.isfinite(ci[0]) and ci[0] > 0
                                                and all(a["full"]["net"]["alpha_pct"] > b["p95"]["net_alpha"] for b in bt))
            a["full"]["bonferroni_ci_pct"] = ci
    # halves and by-company halves (qlv)
    halves = {}
    ciks = world["ciks"]
    for par in (0, 1):
        mask = [c for c in ciks if int(c) % 2 == par]
        wm = make_world(panel, feats, forms, mask=mask)
        rr = run_arm(wm, "qlv", table=table)
        halves[f"cik_{'even' if par == 0 else 'odd'}"] = _r(metrics(rr["net"][0], wm["spy"], wm["rf"]))
    # costs: breakeven
    be = {k: breakeven_mult(world, k, table=table) for k in ("q", "lv", "lv_g", "qlv")}
    # survivorship
    surv = survivorship(panel, feats, forms, world, runs, ew, table=table, baskets_n=baskets_n, seed=seed)
    # the audit 12-12 study rules, other side
    sens = sensitivity(panel, feats, forms, world, runs, ew, table=table, draws=draws, seed=seed)
    # universe block
    uni = universe_block(panel, feats, forms, runs)
    ref = {}
    for sym in REF_ETFS:
        p0 = bench_first_full(panel, world["periods"], sym)
        if p0 >= world["T"]:
            continue
        rr = bench_period(panel, world["periods"], sym)[p0:]
        m = metrics(rr, world["spy"][p0:], world["rf"][p0:])
        corr = {}
        for k, src in (("q", runs["q"]["run"]), ("lv", runs["lv"]["run"]), ("qlv", runs["qlv"]["run"]),
                       ("ew_w", ew["w"]), ("ew_g", ew["g"])):
            x = src["gross"][0][p0:]
            corr[k] = float(np.corrcoef(rr, x)[0, 1]) if np.std(x) > 0 and np.std(rr) > 0 else None
        ref[sym] = {"from": days[world["periods"][p0][0]], "cagr_pct": m["cagr_pct"], "vol_pct": m["vol_pct"],
                    "sharpe": m["sharpe"], "max_dd_pct": m["max_dd_monthly_pct"], "corr_with": corr}
    per = world["periods"]
    T = world["T"]
    h = int(math.ceil(T / 2))
    art = {
        "verdict": None if smoke else v, "verdict_kind": None if smoke else vk,
        "sample": {"first_formation": days[forms[0]], "last_formation": days[forms[-1]], "periods": T,
                   "start_reason": "as-filed fundamentals cover only the largest filers before the XBRL phase-in "
                                   "completes in spring 2012 (design §1.2)",
                   "fundamentals_through": (panel["meta"].get("manifest") or {}).get("newest_filing_date")},
        "splits": {k: [days[per[ix[0]][0]], days[per[ix[-1]][0]], int(len(ix))] if len(ix) else [None, None, 0]
                   for k, ix in sidx.items() if k in ("is", "oos", "recent")},
        "definitions": definitions(),
        "universe": uni,
        "costs": {"half_spread_bps": table.get("bps"), "median_bps": table.get("median_bps"),
                  "sample_n": table.get("sample_n"), "carried_years": table.get("carried_years"),
                  "forced_exit": {"by_breakpoint_n": int(sum(runs[k]["run"]["counters"]["forced_by_breakpoint"][0] for k in ARMS)),
                                  "no_cap_n": int(sum(runs[k]["run"]["counters"]["forced_no_cap"][0] for k in ARMS))},
                  "stress_mult": COST_STRESS_MULT, "breakeven_mult": be},
        "arms": arms,
        "reference_etfs": ref,
        "survivorship": surv,
        "sensitivity": sens,
        "halves": {"date": [days[per[0][0]], days[per[h - 1][0]], days[per[h][0]] if h < T else None, days[per[-1][0]]],
                   **halves},
        "limits": list(LIMITS),
    }
    art["splits"]["halves"] = [h, T - h]
    art["splits"]["by_company_half"] = "CIK integer parity (qlv): halves.cik_even / halves.cik_odd"
    art["variants_looked_at"] = variants_looked_at(art)
    return _r(art)


def variants_looked_at(art: dict) -> int:
    """Every outcome number `report()` prints, one per variant: each arm x split row, its plain and tier
    basket percentiles and its 2x-stress line; each Bonferroni line; each breakeven; every survivorship
    bound (survivors-only gap, survivors-only baskets, delist -100%, gap neutral — ew_w / ew_g included);
    each company half; each reference ETF."""
    n = 0
    for blk in (art.get("arms") or {}).values():
        for sp in ("full", "is", "oos", "recent"):
            m = (blk or {}).get(sp) or {}
            if not m.get("n_periods"):
                continue
            n += 1 + len(m.get("random") or {})
            n += int("alpha_at_stress_pct" in (m.get("net") or {}))
        n += int("bonferroni_pass" in ((blk or {}).get("full") or {}))
    n += len(((art.get("costs") or {}).get("breakeven_mult")) or {})
    sv = art.get("survivorship") or {}
    for k in ("survivors_only_gap", "survivors_only_baskets", "delist_zero", "gap_neutral"):
        n += len(sv.get(k) or {})
    for blk in (art.get("sensitivity") or {}).values():
        n += len((blk or {}).get("arms") or {}) * int((blk or {}).get("variants_per_arm") or 0)
    n += sum(1 for k in (art.get("halves") or {}) if str(k).startswith("cik_"))
    n += len(art.get("reference_etfs") or {})
    return int(n)


def definitions() -> dict:
    return {"lv_window": [LV_WINDOW, "the ask (KL.YEAR_BARS)"], "lvw_weeks": [LVW_WEEKS, "Blitz & van Vliet 2007 p.4"],
            "enter_top": [ENTER_TOP, "the ask, design choice"], "keep_top": [KEEP_TOP, "the ask, design choice"],
            "exec_lag": [EXEC_LAG, "analyst"], "fy_max_age_months": [FY_MAX_AGE_MONTHS, "analyst"],
            "floors": {"price": [FLOOR_PRICE, "SF.MIN_SHARE_PRICE, placeholder HIS CALL 1"],
                       "cap_usd": [FLOOR_CAP, "SF.MIN_CAP_USD, placeholder HIS CALL 1"],
                       "dollar_vol_usd": [FLOOR_DVOL, "SF.THIN_DOLLAR_VOL, placeholder HIS CALL 1"],
                       "dollar_vol_bars": [DVOL_BARS, "RES.VOL_AVG_BARS"]},
            "common_types": [sorted(COMMON_TYPES), "analyst"], "block_months": [BLOCK_MONTHS, "analyst"],
            "draws": [DRAWS, "analyst"], "seed": [SEED, "analyst"], "random_baskets": [RANDOM_BASKETS, "analyst"],
            "basket_kinds": [["plain", "tier"], "the ask + analyst (C3)"], "edge_pctile": [EDGE_PCTILE, "the ask"],
            "ci_pct": [CI_PCT, "house"], "diag_arms": [list(DIAG_ARMS), "analyst"],
            "bonferroni_pctile": [bonferroni_pctile(), "computed from DIAG_ARMS"],
            "handoff_window_days": [prices.SPLICE_MAX_GAP_DAYS, "prices.SPLICE_MAX_GAP_DAYS"],
            "study_rules": {"otc_handoff_as_delist": [QD.OTC_HANDOFF_AS_DELIST, "audit 12-12, HIS CALL"],
                            "exclude_share_suspect": [EXCLUDE_SHARE_SUSPECT, "audit 12-12, HIS CALL"],
                            "share_suspect_turnover": [[SHARE_SUSPECT_MIN_TURNOVER, SHARE_SUSPECT_MAX_TURNOVER],
                                                       "analyst (design §3.13) / logical bound"],
                            "exclude_name_mismatch": [EXCLUDE_NAME_MISMATCH, "audit 12-12, HIS CALL"],
                            "sens_dollar_vol_usd": [SENS_DVOL_FLOOR, "SF.MIN_DOLLAR_VOL, sensitivity only"]}}


def universe_block(panel: dict, feats: list, forms: list, runs: dict) -> dict:
    days = panel["days"]
    out = {}
    for u, col in (("w", "in_w"), ("g", "in_g")):
        ns = [int(ft[col].sum()) for ft in feats]
        by_year = defaultdict(list)
        for f, n in zip(forms, ns):
            by_year[days[f][:4]].append(n)
        out[u] = {"avg_eligible_n": float(np.mean(ns)), "min_eligible_n": int(min(ns)),
                  "by_year": {y: float(np.mean(v)) for y, v in sorted(by_year.items())}}
    exc = defaultdict(int)
    for ft in feats:
        for k, v in ft["reason"].value_counts().items():
            if k:
                exc[k] += int(v)
    out["w"]["exclusions"] = {k: int(exc.get(k, 0)) for k in EXCLUSION_RULES}
    out["w"]["type_unknown_n"] = int(sum(int((ft["in_w"] & ft["type_unknown"]).sum()) for ft in feats))
    out["g"]["exclusions"] = {"E2": int(sum(int(ft["e2_out"].sum()) for ft in feats))}
    out["e2_missing"] = e2_table(panel, feats, forms)
    out["cap_carry_nonint_n"] = int(sum(int((ft["nonint_split"] & ft["in_w"]).sum()) for ft in feats))
    out["avg_holdings"] = {k: float(runs[k]["run"]["n"][0].mean()) for k in ARMS}
    return out


def e2_table(panel: dict, feats: list, forms: list) -> dict:
    """Each June formation: W names without gross profit on file, their share of W names and cap, by SIC2."""
    days = panel["days"]
    e2 = {}
    for f, ft in zip(forms, feats):
        if days[f][5:7] != "06":
            continue
        W = ft[ft["in_w"]]
        miss = W[W["e2_out"]]
        cap_w = float(np.nansum(W["cap"]))
        by = defaultdict(lambda: [0, 0])
        for cik, r in W.iterrows():
            s2 = str(r["sic"] or "??")[:2]
            by[s2][1] += 1
            if r["e2_out"]:
                by[s2][0] += 1
        e2[days[f]] = {"names_n": int(len(miss)), "share_of_w_names_pct": 100.0 * len(miss) / max(1, len(W)),
                       "share_of_w_cap_pct": 100.0 * float(np.nansum(miss["cap"])) / cap_w if cap_w > 0 else None,
                       "by_sic2": {k: v for k, v in sorted(by.items())}}
    return e2


def share_suspects(fund: dict, *, ratio: float = SHARE_SUSPECT_RATIO) -> dict:
    """{(cik, filed, end): {"shares", "median", "x", "side"}} — a vX diluted-share row at or under
    median / ratio ("low") or at or over median x ratio ("high") of that company's own rows. Counted, never
    repaired (the repair rule is HIS CALL)."""
    out = {}
    for cik, ent in (fund or {}).items():
        rows = [r for r in ent.get("shares") or [] if r[2] and r[2] > 0]
        if len(rows) < 2:
            continue
        med = float(np.median([r[2] for r in rows]))
        for fd, ed, v in rows:
            x = float(v) / med
            if x * ratio <= 1.0 or x >= ratio:
                out[(cik, fd, ed)] = {"shares": float(v), "median": med, "x": x, "side": "low" if x < 1 else "high"}
    return out


def suspect_months(panel: dict, feats: list, forms: list, suspects: Optional[dict] = None) -> dict:
    """Company-months whose cap reads a suspect share row: out by E8 on a low row, in W on any row."""
    sus = share_suspects(panel["fund"]) if suspects is None else suspects
    days = panel["days"]
    e8, w, e8c, wc, ex = 0, 0, set(), set(), []
    if not sus:
        return {"rows_n": 0, "ciks_n": 0, "e8_low_months": 0, "e8_low_ciks": 0, "w_months": 0, "w_ciks": 0,
                "examples": []}
    sus_ciks = {k[0] for k in sus}
    for f, ft in zip(forms, feats):
        sub = ft[ft.index.isin(sus_ciks) & (ft["in_w"] | (ft["reason"] == "E8"))]
        for cik, r in sub.iterrows():
            sh = shares_asof((panel["fund"].get(cik) or {}).get("shares"), days[f])
            hit = sus.get((cik, sh[0], sh[1])) if sh is not None else None
            if hit is None:
                continue
            if r["in_w"]:
                w += 1
                wc.add(cik)
            elif hit["side"] == "low":
                e8 += 1
                e8c.add(cik)
            else:
                continue
            if len(ex) < 12 and (not ex or ex[-1][0] != cik):
                ex.append((cik, days[f], ticker_on(panel, int(r["chain"]), f) if r["chain"] >= 0 else None,
                           hit["shares"], hit["x"], bool(r["in_w"]), r["cap"]))
    return {"rows_n": len(sus), "ciks_n": len(sus_ciks), "e8_low_months": e8, "e8_low_ciks": len(e8c),
            "w_months": w, "w_ciks": len(wc), "examples": ex}


def turnover_suspects(panel: dict, feats: list, forms: list, *, top: int = 12) -> dict:
    """The NEW share-count test (audit 12-12 defect 1) over every formation row with a cap: company-months
    by where they sit — `w` (passed every other rule: E10 when excluded, in W when not), `e8` (cap under the
    floor), `other`; by side (`low_cap` = dollar volume above the cap, `high_cap` = under the minimum
    turnover); companies; companies with at most one vX share row (the old test could not see them); and
    the largest-cap examples."""
    days = panel["days"]
    fund = panel.get("fund") or {}
    out = {"w_months": 0, "e8_months": 0, "other_months": 0, "low_cap_months": 0, "high_cap_months": 0}
    wc, allc, ex = set(), set(), []
    for f, ft in zip(forms, feats):
        if "share_suspect" not in ft:
            continue
        sub = ft[ft["share_suspect"].astype(bool)]
        for cik, r in sub.iterrows():
            allc.add(cik)
            if r["reason"] == "E10" or r["in_w"]:
                out["w_months"] += 1
                wc.add(cik)
            elif r["reason"] == "E8":
                out["e8_months"] += 1
            else:
                out["other_months"] += 1
            low = float(r["dvol"]) > float(r["cap"]) * SHARE_SUSPECT_MAX_TURNOVER
            out["low_cap_months" if low else "high_cap_months"] += 1
            ex.append((float(r["cap"]), cik, days[f], ticker_on(panel, int(r["chain"]), f) if r["chain"] >= 0 else None,
                       float(r["dvol"]), "low_cap" if low else "high_cap", r["reason"] or "W"))
    single = {c for c in allc if len([x for x in (fund.get(c) or {}).get("shares") or [] if x[2] and x[2] > 0]) <= 1}
    seen, top_ex = set(), []
    for e in sorted(ex, key=lambda x: (-x[0], x[1], x[2])) if top > 0 else []:
        if e[1] in seen:
            continue
        seen.add(e[1])
        top_ex.append(e)
        if len(top_ex) >= top:
            break
    out.update({"ciks_n": len(allc), "w_ciks_n": len(wc), "single_row_ciks_n": len(single), "examples": top_ex})
    return out


def suspect_gate(panel: dict, feats: list, *, labels: Optional[list] = None) -> list:
    """Why a stage must not start on these formation rows: a flagged share count read in W (audit 12-12:
    the run requires them excluded — EXCLUDE_SHARE_SUSPECT — and counted), or a name-mismatched chain
    chosen as a W company's primary chain while EXCLUDE_NAME_MISMATCH is on."""
    why = []
    mism = panel.get("name_mismatch")
    n_sus, n_mm, where = 0, 0, []
    for k, ft in enumerate(feats):
        if "share_suspect" in ft:
            m = int((ft["in_w"] & ft["share_suspect"].astype(bool)).sum())
            n_sus += m
            if m and labels:
                where.append(labels[k])
        if EXCLUDE_NAME_MISMATCH and mism is not None:
            ch = ft.loc[ft["in_w"], "chain"].to_numpy(int)
            n_mm += int(sum(bool(mism[c]) for c in ch if c >= 0))
    if n_sus:
        why.append(f"share-count suspects read in W: {n_sus} company-months"
                   + (f" (incl. {', '.join(where[:3])})" if where else "")
                   + f" — EXCLUDE_SHARE_SUSPECT is {EXCLUDE_SHARE_SUSPECT}: they must be excluded (HIS CALL)")
    if n_mm:
        why.append(f"name-mismatched chains used in W: {n_mm} company-months")
    return why


def today_gate(panel: dict, as_of: str) -> list:
    """Why stage `today` must not start (empty = go): the panel must end on as_of (its last session, its
    meta) and the as_of row must pass `suspect_gate`."""
    why = []
    days = panel["days"]
    if days[-1] != as_of or panel["meta"].get("as_of") != as_of:
        why.append(f"panel ends {days[-1]} (meta as_of {panel['meta'].get('as_of')}), not {as_of}")
        return why
    why += suspect_gate(panel, [features(panel, len(days) - 1)], labels=[f"as_of {as_of}"])
    return why


def survivor_ciks(panel: dict) -> list:
    """Per CIK (design §3.2 step 8): a renamed live company keeps its earlier chains."""
    return sorted({c for c, s in zip(panel["cik"], panel["survivor"]) if bool(s)})


def survivorship(panel: dict, feats: list, forms: list, world: dict, runs: dict, ew: dict, *, table: dict,
                 baskets_n: int, seed) -> dict:
    days = panel["days"]
    surv_ciks = survivor_ciks(panel)
    ws = make_world(panel, feats, forms, mask=surv_ciks)
    gap, dz, gn, held, losses, glitches = {}, {}, {}, {}, {}, {}
    prz = period_returns(panel, forms, delist="zero")
    prn = period_returns(panel, forms, gap="neutral")
    wz = make_world(panel, feats, forms, pr=prz)
    wn = make_world(panel, feats, forms, pr=prn)
    spy, rf = world["spy"], world["rf"]

    def ca(run, w):
        m = metrics(run["net"][0], w["spy"], w["rf"])
        return m["cagr_pct"], m["alpha_pct"]
    for key in list(ARMS) + ["ew_w", "ew_g"]:
        base = runs[key]["run"] if key in runs else ew[key[-1]]
        b_c, b_a = ca(base, world)
        rs = run_arm(ws, key, table=table) if key in ARMS else run_ew(ws, key[-1], table=table)
        s_c, s_a = ca(rs, ws)
        gap[key] = {"cagr_pp": s_c - b_c, "alpha_pp": s_a - b_a}
        rz = run_arm(wz, key, table=table) if key in ARMS else run_ew(wz, key[-1], table=table)
        z_c, z_a = ca(rz, wz)
        ends = held_chain_ends(panel, world, base)
        dz[key] = {"cagr_pct": z_c, "alpha_pct": z_a, "events_n": ends["counts"].get("delisted", 0)}
        rn = run_arm(wn, key, table=table) if key in ARMS else run_ew(wn, key[-1], table=table)
        n_c, n_a = ca(rn, wn)
        lst, gapn, gl = largest_held_losses(panel, world, base)
        gn[key] = {"cagr_pct": n_c, "alpha_pct": n_a, "held_gap_days_n": gapn}
        held[key] = ends
        losses[key] = lst
        glitches[key] = gl
    bsk = {}
    for key in ARMS:
        for k, kind in enumerate(("plain", "tier")):
            arm_s = run_arm(ws, key, table=table)
            bk = run_random(ws, arm_s, key, kind=kind, table=table, draws=baskets_n, seed=[int(seed), 99, ARMS.index(key), k])
            st_s = _vec_stats(bk["net"], ws["spy"], ws["rf"])
            st_f = _vec_stats(runs[key]["baskets"][kind]["net"], spy, rf)
            bsk[f"{key}_{kind}"] = {"alpha_p50_pp": float(np.median(st_s["alpha"]) - np.median(st_f["alpha"])),
                                    "cagr_p50_pp": float(np.median(st_s["cagr"]) - np.median(st_f["cagr"]))}
    ever_w = set()
    for ft in feats:
        ever_w |= set(ft.index[ft["in_w"]])
    by_year = defaultdict(lambda: {"delisted": 0, "handoff_end": 0, "rename_break": 0})
    lastc = {}
    fin = np.isfinite(panel["unadj"])
    lastbar = np.where(fin.any(0), panel["unadj"].shape[0] - 1 - np.argmax(fin[::-1], axis=0), -1)
    for n, c in enumerate(panel["cik"]):
        if c in ever_w and (c not in lastc or lastbar[n] > lastbar[lastc[c]]):
            lastc[c] = n
    for c, n in lastc.items():
        k = panel["end_kind"][n]
        if k != "alive" and lastbar[n] >= 0:
            by_year[days[lastbar[n]][:4]][k] += 1
    # re-registration gap
    cuts = panel["meta"].get("handoff_cuts") or []
    inw = {f: set(ft.index[ft["in_w"]]) for f, ft in zip(forms, feats)}
    nm, cuts_n = 0, 0
    for cu in cuts:
        old, new = cu.get("key_before"), cu.get("key_after")
        k = bisect.bisect_left([days[f] for f in forms], cu["cut_day"])
        if k == 0 or old not in inw.get(forms[k - 1], set()):
            continue
        cuts_n += 1
        for f in forms[k:]:
            if new in inw[f]:
                break
            nm += 1
    tot = sum(len(v) for v in inw.values())
    sg = {k: v for k, v in gap.items()}
    qg = sg.get("qlv", {}).get("cagr_pp")
    direction = ("survivors-only flatters qlv" if qg is not None and qg > 0 else
                 "survivors-only understates qlv" if qg is not None and qg < 0 else "no gap")
    note = (f"A today's-universe backtest would have shown qlv CAGR {qg:+.2f} pp vs the full panel; "
            f"the delisting -100% bound and the spin-off bound are beside it, never the verdict."
            if qg is not None else "no survivorship numbers")
    return {"mongo_price_cache": MONGO_PRICE_CACHE_FACTS, "panel_includes_delisted": True,
            "ended_ciks_by_year": dict(sorted(by_year.items())),
            "held_chain_ends": {k: v["counts"] for k, v in held.items()},
            "pre_end_21d_return": {k: v["pre_end_21d_return"] for k, v in held.items()},
            "survivors_only_gap": sg, "survivors_only_baskets": bsk, "delist_zero": dz, "gap_neutral": gn,
            "largest_held_losses": losses, "held_glitch_days": glitches,
            "reregistration_gap": {"cuts_n": cuts_n, "name_months_n": nm,
                                   "share_of_name_months_pct": 100.0 * nm / tot if tot else None},
            "unmapped_usable_ciks_n": (panel["meta"].get("identity_counts") or {}).get("unmapped_usable_ciks_n"),
            "missing_stretches_n": panel["meta"].get("missing_stretches_n"),
            "ambiguous_stretches_n": panel["meta"].get("ambiguous_stretches_n"),
            "direction": direction, "note": note}


# ── projection + report ──────────────────────────────────────────────────────────────────────────
PRIMARY_KEYS = ("n_periods", "cagr_pct", "vol_pct", "sharpe", "max_dd_pct", "beta", "turnover_pct_yr")


def measured_literal(art: dict) -> dict:
    """The dict a later `chart_maps/quality_lowvol_measured.py` pastes — a pure projection."""
    arms = art.get("arms") or {}

    def blk(a, split):
        x = ((arms.get(a) or {}).get(split)) or {}
        net = x.get("net") or {}
        rnd = x.get("random") or {}
        out = {k: x.get(k) for k in PRIMARY_KEYS}
        out.update({"net_alpha_pct": net.get("alpha_pct"), "net_alpha_ci_pct": net.get("alpha_ci_pct"),
                    "net_cagr_pct": net.get("cagr_pct"),
                    "pctile_net_alpha_plain": ((rnd.get("plain") or {}).get("pctile") or {}).get("net_alpha"),
                    "pctile_net_alpha_tier": ((rnd.get("tier") or {}).get("pctile") or {}).get("net_alpha")})
        return out
    lvf = (arms.get("lv") or {}).get("full") or {}
    sv = art.get("survivorship") or {}
    return {"status": art.get("status"), "script": art.get("script"), "artifact": art.get("artifact"),
            "prereg_commit": art.get("prereg_commit"), "prior_runs_n": art.get("prior_runs_n"),
            "post_hoc": art.get("post_hoc"), "run_date": art.get("run_date"), "as_of": art.get("as_of"),
            "verdict": art.get("verdict"), "verdict_kind": art.get("verdict_kind"), "sample": art.get("sample"),
            "primary": blk("qlv", "full"), "oos": blk("qlv", "oos"), "recent": blk("qlv", "recent"),
            "spy": blk("spy", "full"), "ew": blk("ew_g", "full"),
            "lv_wide": {"verdict": lvf.get("verdict"), "net_alpha_pct": (lvf.get("net") or {}).get("alpha_pct"),
                        "net_alpha_ci_pct": (lvf.get("net") or {}).get("alpha_ci_pct")},
            "survivorship": {"survivors_only_gap": (sv.get("survivors_only_gap") or {}).get("qlv"),
                             "gap_neutral": (sv.get("gap_neutral") or {}).get("qlv"), "direction": sv.get("direction")},
            "limits": art.get("limits")}


def _fmt(x, dp=2):
    if x is None:
        return "—"
    if isinstance(x, (list, tuple)):
        return "[" + ", ".join(_fmt(v, dp) for v in x) + "]"
    if isinstance(x, float):
        return f"{x:.{dp}f}"
    return str(x)


def report(art: dict) -> str:
    L = [f"QUALITY + LOW-VOL — {art.get('status')} · run {art.get('run_date')} · as of {art.get('as_of')}",
         f"prereg {art.get('prereg_commit')} · prior runs {art.get('prior_runs_n')} · post-hoc {art.get('post_hoc')}",
         f"VERDICT (qlv, net of cost): {art.get('verdict')}  kind: {art.get('verdict_kind')}", ""]
    s = art.get("sample") or {}
    L.append(f"sample {s.get('first_formation')} -> {s.get('last_formation')} · {s.get('periods')} periods")
    if art.get("panel_sanity"):
        L.append("")
        L.append("PANEL SANITY")
        for line in art["panel_sanity"]:
            L.append("  " + line)
    L.append("")
    L.append(f"{'arm':6} {'split':7} {'n':>4} {'CAGR':>7} {'netCAGR':>8} {'vol':>6} {'Sharpe':>6} {'maxDD':>7} "
             f"{'beta':>5} {'alpha':>7} {'net alpha [CI]':>24} {'pct plain/tier':>15} {'turn':>6}")
    for a, blk in (art.get("arms") or {}).items():
        for sp in ("full", "is", "oos", "recent"):
            m = (blk or {}).get(sp) or {}
            if not m.get("n_periods"):
                continue
            net = m.get("net") or {}
            rnd = m.get("random") or {}
            pp = "/".join(_fmt(((rnd.get(k) or {}).get("pctile") or {}).get("net_alpha"), 0) for k in ("plain", "tier")) if rnd else "—"
            L.append(f"{a:6} {sp:7} {m.get('n_periods'):>4} {_fmt(m.get('cagr_pct')):>7} {_fmt(net.get('cagr_pct')):>8} "
                     f"{_fmt(m.get('vol_pct')):>6} {_fmt(m.get('sharpe')):>6} {_fmt(m.get('max_dd_pct')):>7} "
                     f"{_fmt(m.get('beta')):>5} {_fmt(m.get('alpha_pct')):>7} "
                     f"{_fmt(net.get('alpha_pct')) + ' ' + _fmt(net.get('alpha_ci_pct')):>24} {pp:>15} "
                     f"{_fmt(m.get('turnover_pct_yr'), 0):>6}")
        f = (blk or {}).get("full") or {}
        if f.get("verdict"):
            L.append(f"       verdict {f.get('verdict')} ({f.get('verdict_kind')}) · beats_p95 plain {f.get('beats_p95_plain')} "
                     f"tier {f.get('beats_p95_tier')} · months beating SPY {_fmt(f.get('months_beating_spy_pct'), 0)}% "
                     f"beside active vs SPY {_fmt(f.get('active_vs_spy_pct'))} pp/yr · bonferroni {f.get('bonferroni_pass')}")
        st = {sp: ((blk or {}).get(sp) or {}).get("net", {}).get("alpha_at_stress_pct")
              for sp in ("full", "is", "oos", "recent") if "alpha_at_stress_pct" in (((blk or {}).get(sp) or {}).get("net") or {})}
        if st:
            L.append(f"       net alpha at {COST_STRESS_MULT:g}x cost: " + " · ".join(f"{k} {_fmt(v)}" for k, v in st.items()))
    sv = art.get("survivorship") or {}
    L += ["", "SURVIVORSHIP", f"  direction: {sv.get('direction')}", f"  {sv.get('note')}",
          f"  survivors-only gap: {json.dumps(sv.get('survivors_only_gap'))}",
          f"  survivors-only baskets (p50 vs full): {json.dumps(sv.get('survivors_only_baskets'))}",
          f"  delist -100% bound: {json.dumps(sv.get('delist_zero'))}",
          f"  spin-off bound (gap neutral): {json.dumps(sv.get('gap_neutral'))}",
          f"  held glitch days: {json.dumps(sv.get('held_glitch_days'))}"]
    sn = art.get("sensitivity") or {}
    if sn:
        L += ["", "SENSITIVITY (the other side of each study rule; never the verdict)"]
        for k, blk in sn.items():
            L.append(f"  {k} [{(blk or {}).get('rule')}]: "
                     + json.dumps({kk: vv for kk, vv in (blk or {}).items() if kk not in ("rule", "arms")}))
            for a, v in ((blk or {}).get("arms") or {}).items():
                L.append(f"    {a}: {json.dumps(v)}")
    c = art.get("costs") or {}
    L += ["", "COSTS (half-spread bps by year, tiers 1..5)", f"  {json.dumps(c.get('half_spread_bps'))}",
          f"  carried: {json.dumps(c.get('carried_years'))} · breakeven x: {json.dumps(c.get('breakeven_mult'))}"]
    hv = {k: v for k, v in (art.get("halves") or {}).items() if str(k).startswith("cik_")}
    if hv:
        L += ["", "COMPANY HALVES (qlv, net)"] + [f"  {k}: {json.dumps(v)}" for k, v in hv.items()]
    re_ = art.get("reference_etfs") or {}
    if re_:
        L += ["", "REFERENCE ETFs"] + [f"  {k}: {json.dumps(v)}" for k, v in re_.items()]
    L.append(f"variants looked at: {art.get('variants_looked_at')}")
    t = art.get("today") or {}
    if t:
        L += ["", f"TODAY ({t.get('as_of')}, G n={t.get('n_eligible')}, top quintile {t.get('n_top_quintile')})"]
        for r in t.get("top") or []:
            L.append(f"  {r['symbol']:6} rank {r['rank']:.3f} gpa {r['gpa']:.3f} ({r['gpa_src']}) "
                     f"sigma {r['sigma_252_pct']:.2f}% cap {r['cap_usd'] / 1e9:.1f}B")
    L += ["", "LIMITS"] + ["  - " + x for x in art.get("limits") or []]
    return "\n".join(L) + "\n"


# ── panel sanity (printed by stage panel, and at the top of the results txt) ─────────────────────
KNOWN_HANDOFFS = {"AA": "2016-11-01", "IAC": "2020-07-01", "NWSA": "2013-07-01", "GCI": "2015-06-29",
                  "MSG": "2015-10-01", "FOXA": "2019-03-19", "ARNC": "2020-04-01"}


# design §5.3 literals (facts the panel must reproduce, never inputs)
HANS_MNST = ("HANS", "MNST", "2012-01-09", 0.57)
PCS_TMUS = ("PCS", "TMUS")
AAPL_VOL = ("AAPL", "2012-06-29", 15051433)
GAP_CHECKS = (("ABT", "2013-01-02"), ("HPQ", "2015-11-02"))
CIK_4281 = ("0000004281", "2012", "2016")
TOP_CAP_MONTHS = ("2015-06", "2020-06", "2026-08")
TOP_CAP_N = 20
EW_REFS = ("IWB", "RSP", "IWM")


def _day_ix(panel: dict, day: str) -> Optional[int]:
    i = bisect.bisect_left(panel["days"], day)
    return i if i < len(panel["days"]) and panel["days"][i] == day else None


def chains_of_ticker(panel: dict, ticker: str) -> list:
    return [n for n, ta in sorted((panel.get("ticker_at") or {}).items()) if any(t == ticker for _, t in ta or [])]


def _chain_on(panel: dict, ticker: str, d: Optional[int]) -> Optional[int]:
    if d is None:
        return None
    for n in chains_of_ticker(panel, ticker):
        if ticker_on(panel, n, d) == ticker and np.isfinite(float(panel["unadj"][d, n])):
            return n
    return None


def sanity_checks(panel: dict) -> list:
    """The §5.3 identity lines that need only the panel: (label, ok, detail)."""
    out = []
    old, new, day, want = HANS_MNST
    d = _day_ix(panel, day)
    n = _chain_on(panel, new, d)
    if n is None:
        out.append((f"{old} -> {new}", False, f"no {new} bar on {day}"))
    else:
        names = [t for _, t in panel["ticker_at"].get(n) or []]
        pr = float(panel["pr"][d, n])
        gl = d in set(panel["glitch_days"].get(n) or [])
        ok = old in names and np.isfinite(pr) and round(pr, 2) == want and not gl
        out.append((f"{old} -> {new}", ok, f"chain {'>'.join(names)} · pr {day} {pr:.2f}% (design +{want}%) · "
                                           f"glitch {gl}"))
    old, new = PCS_TMUS
    rb = [r for r in panel["meta"].get("rename_breaks") or [] if r.get("from") == old and r.get("to") == new]
    out.append((f"{old} -> {new} in rename_breaks", bool(rb), json.dumps(rb[:1])))
    t, day, want = AAPL_VOL
    d = _day_ix(panel, day)
    n = _chain_on(panel, t, d)
    v = float(panel["vol"][d, n]) if n is not None else float("nan")
    out.append((f"{t} vol {day}", n is not None and v == want, f"{v:,.0f} (design {want:,})"))
    for t, day in GAP_CHECKS:
        d = _day_ix(panel, day)
        n = _chain_on(panel, t, d)
        ok = n is not None and d in set(panel["gap_days"].get(n) or [])
        out.append((f"{t} {day} in gap_days", ok, f"chain {n}"))
    cik, y0, y1 = CIK_4281
    fin = [np.flatnonzero(np.isfinite(panel["unadj"][:, n])) for n, c in enumerate(panel["cik"]) if c == cik]
    fin = [x for x in fin if len(x)]
    if fin:
        a, b = panel["days"][min(int(x[0]) for x in fin)], panel["days"][max(int(x[-1]) for x in fin)]
        out.append((f"CIK {cik} bars", a[:4] <= y0 and b[:4] >= y1, f"{a} -> {b} (design {y0} to {y1})"))
    else:
        out.append((f"CIK {cik} bars", False, "no bars"))
    return out


def sanity_feats(panel: dict, feats: list, forms: list) -> list:
    """The §5.3 lines that need the formation features (printed by stage panel, before `run`)."""
    days = panel["days"]
    out = []
    sm = suspect_months(panel, feats, forms)
    out.append(f"share-count suspects OLD test (x{SHARE_SUSPECT_RATIO} off the company's own median; replaced, "
               f"printed for comparison): {sm['rows_n']} rows / {sm['ciks_n']} companies · E8 on a low row "
               f"{sm['e8_low_months']} company-months / {sm['e8_low_ciks']} companies · W {sm['w_months']} / {sm['w_ciks']}")
    ts = turnover_suspects(panel, feats, forms)
    f_last = len(days) - 1
    ft_last = features(panel, f_last)
    ts_last = turnover_suspects(panel, [ft_last], [f_last], top=0)
    in_w_left = sum(int((ft["in_w"] & ft["share_suspect"].astype(bool)).sum()) for ft in list(feats) + [ft_last])
    out.append(f"share-count suspects NEW test (50-day median $vol > {SHARE_SUSPECT_MAX_TURNOVER:g}x cap or < "
               f"{SHARE_SUSPECT_MIN_TURNOVER:g}x cap; no own median): {ts['w_months']} company-months / "
               f"{ts['w_ciks_n']} companies past every other rule · E8 {ts['e8_months']} · other {ts['other_months']} · "
               f"{ts['ciks_n']} companies ({ts['single_row_ciks_n']} with <= 1 share row) · cap too small "
               f"{ts['low_cap_months']} / too large {ts['high_cap_months']} · as_of row {ts_last['w_months']} past "
               f"every other rule · EXCLUDE_SHARE_SUSPECT={EXCLUDE_SHARE_SUSPECT} -> "
               + ("excluded (E10)" if EXCLUDE_SHARE_SUSPECT else "kept in W")
               + f" · left in W {in_w_left}" + (" · STOP: suspects read in W (HIS CALL)" if in_w_left else ""))
    for cap, cik, day, t, dv, side, where in ts["examples"]:
        nm = ((panel.get("fund") or {}).get(cik) or {}).get("name")
        out.append(f"  suspect {t or '?'} {cik} {nm} {day}: cap ${cap / 1e9:,.1f}B vs median $vol "
                   f"${dv / 1e6:,.1f}M ({side}) · {where}")
    e11 = sum(int((ft["reason"] == "E11").sum()) for ft in feats)
    e11c = len(set().union(*[set(ft.index[ft["reason"] == "E11"]) for ft in feats])) if feats else 0
    out.append(f"name-mismatch exclusions (E11, EXCLUDE_NAME_MISMATCH={EXCLUDE_NAME_MISMATCH}): {e11} company-months / "
               f"{e11c} companies with no other chain that day")
    ck = None
    for n in chains_of_ticker(panel, MNST_PRINT):
        ck = panel["cik"][n]
        break
    if ck is None:
        out.append(f"{MNST_PRINT}: no chain")
    else:
        rs = [(days[f], ft.loc[ck, "reason"]) for f, ft in zip(forms, feats) if ck in ft.index]
        e5 = [d for d, r in rs if r == "E5"]
        first_w = next((d for d, r in rs if r == ""), None)
        out.append(f"{MNST_PRINT} (CIK {ck}): out by E5 at {len(e5)} formations"
                   + (f" ({e5[0]} -> {e5[-1]})" if e5 else "") + f" · first in W {first_w} · the rules leave it so "
                   f"(audit 12-12 D6)")
    for mo in TOP_CAP_MONTHS:
        k = next((i for i, f in enumerate(forms) if days[f].startswith(mo)), None)
        if k is None:
            out.append(f"top caps {mo}: no formation")
            continue
        ft, f = feats[k], forms[k]
        W = ft[ft["in_w"] & np.isfinite(ft["cap"].astype(float))]
        tot = float(W["cap"].sum())
        top = W.sort_values("cap", ascending=False, kind="mergesort").head(TOP_CAP_N)
        names = ", ".join(f"{ticker_on(panel, int(r['chain']), f) or c} ${float(r['cap']) / 1e9:,.0f}B"
                          f" ({100.0 * float(r['cap']) / tot:.1f}%)" for c, r in top.iterrows())
        out.append(f"top {TOP_CAP_N} W caps {days[f]}: {names}")
    by = defaultdict(lambda: [[], []])
    for f, ft in zip(forms, feats):
        by[days[f][:4]][0].append(int(ft["in_w"].sum()))
        by[days[f][:4]][1].append(int(ft["in_g"].sum()))
    out.append("eligible W/G by year: " + " ".join(f"{y} {np.mean(w):.0f}/{np.mean(g):.0f}"
                                                   for y, (w, g) in sorted(by.items())))
    byf = defaultdict(lambda: [[], []])
    for f, ft in zip(forms, feats):
        v = feat_variant(ft, dvol_floor=SENS_DVOL_FLOOR)
        byf[days[f][:4]][0].append(int(v["in_w"].sum()))
        byf[days[f][:4]][1].append(int(v["in_g"].sum()))
    out.append(f"eligible W/G by year at SF.MIN_DOLLAR_VOL ${SENS_DVOL_FLOOR / 1e6:,.0f}M (sensitivity; the run "
               f"uses ${FLOOR_DVOL / 1e6:,.0f}M): " + " ".join(f"{y} {np.mean(w):.0f}/{np.mean(g):.0f}"
                                                            for y, (w, g) in sorted(byf.items())))
    best = {}
    for f, ft in zip(forms, feats):
        G = ft[ft["in_g"]]
        for cik, r in G.iterrows():
            g = float(r["gpa"])
            if np.isfinite(g) and (cik not in best or g > best[cik][0]):
                best[cik] = (g, days[f], ticker_on(panel, int(r["chain"]), f))
    tops = sorted(best.items(), key=lambda kv: (-kv[1][0], kv[0]))[:GPA_TOP_N]
    out.append(f"top {GPA_TOP_N} GP/A in G (each company's highest; nothing capped): " + ", ".join(
        f"{t or c} {((panel.get('fund') or {}).get(c) or {}).get('name')} {g:.2f} ({d})" for c, (g, d, t) in tops))
    for d, e in e2_table(panel, feats, forms).items():
        worst = sorted(e["by_sic2"].items(), key=lambda kv: (-kv[1][0], kv[0]))[:6]
        cap = e["share_of_w_cap_pct"]
        out.append(f"E2 {d}: {e['names_n']} W names without GP ({e['share_of_w_names_pct']:.1f}% of names, "
                   f"{'—' if cap is None else f'{cap:.1f}'}% of cap) · SIC2 missing/W: "
                   + ", ".join(f"{k} {a}/{b}" for k, (a, b) in worst))
    world = make_world(panel, feats, forms)
    ew = run_ew(world, "w", table=zero_table())["gross"][0]
    for sym in EW_REFS:
        if sym not in (panel.get("bench") or {}):
            out.append(f"ew_w vs {sym}: no bench series")
            continue
        p0 = bench_first_full(panel, world["periods"], sym)
        if p0 >= world["T"]:
            out.append(f"ew_w vs {sym}: no full period")
            continue
        rr, x = bench_period(panel, world["periods"], sym)[p0:], ew[p0:]
        c = float(np.corrcoef(rr, x)[0, 1]) if np.std(rr) > 0 and np.std(x) > 0 else float("nan")
        out.append(f"ew_w vs {sym}: monthly corr {c:.2f} over {world['T'] - p0} periods from {days[world['periods'][p0][0]]}")
    return out


def run_gate(out: Path, panel: dict, feats: list, forms: list) -> list:
    """Why a non-smoke `run` must not start (empty = go): the as-filed audit on disk with every sampled CIK
    read (ciks == sampled > 0), no vx_later row, not stopped; today's list on disk for the panel's as_of;
    the panel ending on as_of; and `suspect_gate` on every formation AND the as_of row (audit 12-12 defect 3)."""
    why = []
    as_of = panel["meta"].get("as_of")
    asf = out / "asfiled.json"
    if not asf.exists():
        why.append("asfiled.json missing (stage asfiled)")
    else:
        a = json.loads(asf.read_text())
        if a.get("vx_later_examples"):
            why.append(f"as-filed audit has {len(a['vx_later_examples'])} vx_later rows")
        if a.get("stopped"):
            why.append(f"as-filed audit stopped: {a.get('stopped')}")
        ck, sm_ = a.get("ciks"), a.get("sampled")
        if not (isinstance(ck, int) and isinstance(sm_, int) and sm_ > 0 and ck == sm_):
            why.append(f"as-filed audit read {ck} of {sm_} sampled CIKs (needs all of them, more than 0)")
    tp = out / "today.json"
    if not tp.exists():
        why.append("today.json missing (stage today)")
    else:
        t_as_of = json.loads(tp.read_text()).get("as_of")
        if t_as_of != as_of:
            why.append(f"today.json is as of {t_as_of}, the panel is as of {as_of}")
    if panel["days"][-1] != as_of:
        why.append(f"panel ends {panel['days'][-1]}, not as_of {as_of}")
    f_last = len(panel["days"]) - 1
    why += suspect_gate(panel, list(feats) + [features(panel, f_last)],
                        labels=[panel["days"][f] for f in forms] + [f"as_of {panel['days'][f_last]}"])
    return why


def panel_sanity(panel: dict, feats: Optional[list] = None, forms: Optional[list] = None) -> list:
    m = panel["meta"]
    out = [f"identity: {json.dumps(m.get('identity_counts'))}",
           f"chains {len(panel['cik'])} · days {len(panel['days'])} {panel['days'][0]} -> {panel['days'][-1]}"
           + ("" if panel["days"][-1] == m.get("as_of") else f" · STOP: SPY's last bar {panel['days'][-1]} "
                                                              f"is before as_of {m.get('as_of')}"),
           f"cuts into / out of REF_NONE: {sum(1 for c in m.get('handoff_cuts') or [] if c.get('key_after') == QD.REF_NONE)}"
           f" / {sum(1 for c in m.get('handoff_cuts') or [] if c.get('key_before') == QD.REF_NONE)}",
           f"end kinds: {json.dumps({str(k): int(v) for k, v in pd.Series(panel['end_kind']).value_counts().items()})}",
           f"survivor chains: {int(np.asarray(panel['survivor']).sum())} · dropped dividends {m.get('dropped_dividends_n')}"]
    cuts = m.get("handoff_cuts") or []
    have = {(c["ticker"], c["cut_day"]) for c in cuts}
    for t, d in KNOWN_HANDOFFS.items():
        seen = [c["cut_day"] for c in cuts if c["ticker"] == t]
        out.append(f"handoff {t} {d}: {'OK' if (t, d) in have else 'NOT FOUND'} (cuts on {seen})")
    out.append(f"handoff cuts {len(cuts)} · rename breaks {len(m.get('rename_breaks') or [])}")
    otc = np.asarray(panel.get("otc_handoff") if panel.get("otc_handoff") is not None else [], bool)
    if len(otc):
        sv, sa = np.asarray(panel["survivor"], bool), np.asarray(panel.get("survivor_alt", panel["survivor"]), bool)
        moved = len({c for c, a_, b_ in zip(panel["cik"], sv, sa) if a_ != b_})
        flag = m.get("otc_handoff_as_delist", QD.OTC_HANDOFF_AS_DELIST)
        out.append(f"OTC handoffs (chain ends at a cut into REF_NONE): {int(otc.sum())} chains / "
                   f"{len({c for c, o in zip(panel['cik'], otc) if o})} companies · OTC_HANDOFF_AS_DELIST={flag} -> "
                   + ("delisted (the -100% bound applies), never a survivor" if flag else "handoff_end")
                   + f" · {moved} companies change survivor status under the other treatment (a sensitivity in run)")
    mm = m.get("name_mismatches")
    if mm is not None:
        rc = m.get("ref_name_counts") or {}
        out.append(f"name mismatches (reference name agrees with no vX name of the CIK): {len(mm)} chains / "
                   f"{len({r['cik'] for r in mm})} companies · unknown (no name) {m.get('name_unknown_chains_n')} · "
                   f"reference names {json.dumps(rc, sort_keys=True)} · EXCLUDE_NAME_MISMATCH={EXCLUDE_NAME_MISMATCH}")
        for r in mm:
            out.append(f"  mismatch {r['tickers']} {r['cik']} {r['first']} -> {r['last']}: ref {r['ref_names']} "
                       f"vs vX {r['vx_names']}")
    for s in ("SPY", "BIL"):
        tr = np.nan_to_num(np.asarray(panel["bench"][s], float), nan=0.0)
        yrs = len(panel["days"]) / 252.0
        out.append(f"{s} total-return CAGR {((np.prod(1 + tr)) ** (1 / yrs) - 1) * 100:.2f}% over {yrs:.1f}y")
    gl = sum(len(v) for v in (panel.get("glitch_days") or {}).values())
    gp = sum(len(v) for v in (panel.get("gap_days") or {}).values())
    out.append(f"glitch days {gl} · gap days {gp}")
    out.append(f"study rules: OTC_HANDOFF_AS_DELIST={QD.OTC_HANDOFF_AS_DELIST} · EXCLUDE_SHARE_SUSPECT="
               f"{EXCLUDE_SHARE_SUSPECT} · EXCLUDE_NAME_MISMATCH={EXCLUDE_NAME_MISMATCH} · dollar-volume floor "
               f"${FLOOR_DVOL / 1e6:,.0f}M (sensitivity ${SENS_DVOL_FLOOR / 1e6:,.0f}M) · {MNST_PRINT} left as the "
               f"rules leave it · GP/A capped nowhere")
    for label, ok, detail in sanity_checks(panel):
        out.append(f"{label}: {'OK' if ok else 'FAIL'} · {detail}")
    if feats is not None and forms is not None:
        out.extend(sanity_feats(panel, feats, forms))
    return out


# ── CLI ──────────────────────────────────────────────────────────────────────────────────────────
STAGES = ("fund", "fetch", "panel", "firstfiled", "asfiled", "spread", "today", "run")


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="Quality + low-vol measure-study (read-only).")
    ap.add_argument("--stage", choices=STAGES, required=True)
    ap.add_argument("--vx", default="/vx")
    ap.add_argument("--out", required=True)
    ap.add_argument("--as-of", default=None)
    ap.add_argument("--prereg-commit", default=None)
    ap.add_argument("--run-date", default=None)
    ap.add_argument("--limit", type=int, default=None, help="SMOKE: a stride of usable CIKs — never quotable")
    ap.add_argument("--json", default=None)
    ap.add_argument("--results", default=None)
    ap.add_argument("--force-window", action="store_true")
    ap.add_argument("--baskets", type=int, default=RANDOM_BASKETS)
    ap.add_argument("--draws", type=int, default=DRAWS)
    return ap.parse_args(argv)


def _done(out: Path, stage: str, t0: float, **kw) -> None:
    (out / f"{stage}.done").write_text(json.dumps({"stage": stage, "seconds": round(time.time() - t0, 1), **kw},
                                                  default=str))


def _load_pickle(p: Path):
    with open(p, "rb") as fh:
        return pickle.load(fh)


def _forms_for(panel: dict) -> list:
    newest = (panel["meta"].get("manifest") or {}).get("newest_filing_date") or panel["meta"].get("newest_filing")
    forms = formation_days(panel["days"], first=MIN_START, last=newest)
    assert_in_sample(forms, panel["days"], newest)
    return forms


def feats_rules() -> dict:
    """The study rules `features()` reads: a cached feats.pkl built under any other value is stale."""
    return {"EXCLUDE_SHARE_SUSPECT": bool(EXCLUDE_SHARE_SUSPECT), "EXCLUDE_NAME_MISMATCH": bool(EXCLUDE_NAME_MISMATCH),
            "SHARE_SUSPECT_MIN_TURNOVER": float(SHARE_SUSPECT_MIN_TURNOVER),
            "SHARE_SUSPECT_MAX_TURNOVER": float(SHARE_SUSPECT_MAX_TURNOVER),
            "FLOOR_PRICE": float(FLOOR_PRICE), "FLOOR_CAP": float(FLOOR_CAP), "FLOOR_DVOL": float(FLOOR_DVOL)}


def _feats_cached(out: Path, panel: dict, forms: list) -> dict:
    p = out / "feats.pkl"
    pp = out / "panel.pkl"
    stamp = [pp.stat().st_size, int(pp.stat().st_mtime)] if pp.exists() else None
    rules = feats_rules()
    if p.exists():
        d = _load_pickle(p)
        if (d.get("stamp") == stamp and d.get("forms") == forms and d.get("version") == FEATS_VERSION
                and d.get("rules") == rules):
            return d["feats"]
    feats = compute_feats(panel, forms)
    with open(p, "wb") as fh:
        pickle.dump({"stamp": stamp, "forms": forms, "feats": feats, "version": FEATS_VERSION, "rules": rules},
                    fh, protocol=4)
    return feats


def _refused(a, msg: str) -> None:
    """Every REFUSED line carries the --prereg-commit it was asked under (12-12)."""
    print(f"REFUSED: {msg} [prereg-commit {(a.prereg_commit or '').strip() or 'none'}]", file=sys.stderr, flush=True)


def _write_feats(out: Path, forms: list, feats: dict) -> None:
    pp = out / "panel.pkl"
    stamp = [pp.stat().st_size, int(pp.stat().st_mtime)] if pp.exists() else None
    with open(out / "feats.pkl.tmp", "wb") as fh:
        pickle.dump({"stamp": stamp, "forms": forms, "feats": feats, "version": FEATS_VERSION, "rules": feats_rules()},
                    fh, protocol=4)
    os.replace(out / "feats.pkl.tmp", out / "feats.pkl")


def _write_pickle(p: Path, obj) -> None:
    tmp = p.with_name(p.name + ".tmp")
    with open(tmp, "wb") as fh:
        pickle.dump(obj, fh, protocol=4)
    os.replace(tmp, p)


FF_ENT_KEYS = ("fy", "fy_vx", "fy_src")


def stage_firstfiled(out: Path, panel: dict, *, fetch=None, log=print) -> dict:
    """Swap the FY rows of every CIK in W or G at any formation to their first-filed values (sec.gov
    companyconcept, cached under out/sec_cache, resumable); repeat while the rebuilt features bring a CIK
    into W or G the swap has not read. Complete -> fund.pkl and panel.pkl carry the swap (meta "firstfiled")
    and feats.pkl is rebuilt; incomplete -> nothing but firstfiled.json is written."""
    t0 = time.time()
    stats: dict = {}
    cache = out / QD.SEC_CACHE
    fetch = fetch or (lambda cik, c: QD.sec_concept_cached(cik, c, cache, stats=stats))
    res = _load_pickle(out / "fund.pkl")
    forms = _forms_for(panel)
    swapped_before = False
    for fund in (res["fund"], panel["fund"]):                  # a re-run starts from the vX rows everywhere
        for ent in fund.values():
            if ent.get("fy_vx") is not None:
                ent["fy"] = list(ent["fy_vx"])
                ent.pop("fy_src", None)
                swapped_before = True
    feats_vx = compute_feats(panel, forms) if swapped_before else _feats_cached(out, panel, forms)
    feats = feats_vx
    ciks: list = []
    rounds = 0
    while True:
        rounds += 1
        ciks = sorted(set(ciks) | set(wg_ever(feats)))
        summ = firstfiled_swap(res["fund"], ciks, fetch=fetch, log=log)
        if not summ["complete"]:
            break
        for cik in ciks:
            if cik in panel["fund"] and cik in res["fund"]:
                for k in FF_ENT_KEYS:
                    panel["fund"][cik][k] = res["fund"][cik][k]
        feats = compute_feats(panel, forms)
        if not (set(wg_ever(feats)) - set(ciks)):
            break
    summ.update(rounds=rounds, requests=int(stats.get("requests", 0)), cache_hits=int(stats.get("cache_hits", 0)),
                seconds=round(time.time() - t0, 1), utc=datetime.utcnow().isoformat(timespec="seconds"))
    if summ["complete"]:
        summ["g_shares"] = firstfiled_g_shares(panel, feats, forms, feats_vx=feats_vx)
        meta = {k: v for k, v in summ.items() if k not in FF_LISTS}
        res["firstfiled"] = meta
        panel["meta"]["firstfiled"] = meta
        _write_pickle(out / "fund.pkl", res)
        _write_pickle(out / "panel.pkl", panel)
        _write_feats(out, forms, feats)
    (out / "firstfiled.json").write_text(json.dumps(summ, indent=1, default=str))
    return summ


def main(argv=None, *, now: Optional[datetime] = None) -> int:
    a = parse_args(argv)
    if a.stage == "run":
        print(f"prereg-commit: {(a.prereg_commit or '').strip() or 'none'}", flush=True)
    now_et = (now or _now_et()).astimezone(ET)
    if GS.refused_window(now_et) and not a.force_window:
        _refused(a, f"{now_et:%a %H:%M} ET is inside RTH; pass --force-window to override.")
        return 2
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    today = now_et.date().isoformat()
    if a.as_of and a.as_of >= today:
        _refused(a, f"as_of {a.as_of} is not a closed day before {today} ET.")
        return 2
    t0 = time.time()
    if a.stage == "fund":
        res = QD.parse_vx(a.vx)
        with open(out / "fund.pkl", "wb") as fh:
            pickle.dump(res, fh, protocol=4)
        print(json.dumps(res["counts"]), flush=True)
        _done(out, "fund", t0, rows=res["counts"].get("fy_rows"), ciks=len(res["fund"]),
              usable_w=len(QD.usable_ciks(res["fund"])))
        return 0
    if a.stage == "fetch":
        if not a.as_of:
            _refused(a, "fetch needs --as-of")
            return 2
        res = _load_pickle(out / "fund.pkl")
        ident = QD.fetch_all(res["fund"], out, end=a.as_of, limit=a.limit)
        _done(out, "fetch", t0, rows=ident["tickers_n"], failures=len(ident["failed"]))
        return 0
    if a.stage == "panel":
        if not a.as_of:
            _refused(a, "panel needs --as-of")
            return 2
        res = _load_pickle(out / "fund.pkl")
        fund = res["fund"]
        if any("names" not in e for e in fund.values()):          # a fund.pkl written before `names`
            nm = QD.vx_names(a.vx)
            for c, e in fund.items():
                e["names"] = nm.get(c) or ([e["name"]] if e.get("name") else [])
        panel = QD.build_panel(out, fund, as_of=a.as_of, write=False, ref_get=QD.http_get)
        panel["meta"]["manifest"] = res["manifest"]
        panel["meta"]["firstfiled"] = res.get("firstfiled")   # the swap rides in fund.pkl (stage firstfiled)
        with open(out / "panel.pkl.tmp", "wb") as fh:
            pickle.dump(panel, fh, protocol=4)
        os.replace(out / "panel.pkl.tmp", out / "panel.pkl")
        forms = _forms_for(panel)
        feats = _feats_cached(out, panel, forms)
        san = panel_sanity(panel, [feats[f] for f in forms], forms)
        print("\n".join(san), flush=True)
        _done(out, "panel", t0, rows=len(panel["cik"]), sanity=san)
        return 0
    panel = _load_pickle(out / "panel.pkl")
    smoke = a.limit is not None or panel["meta"].get("limit") is not None
    if a.stage == "firstfiled":
        summ = stage_firstfiled(out, panel)
        print(json.dumps({k: v for k, v in summ.items() if k not in FF_LISTS}, default=str),
              flush=True)
        if not summ["complete"]:
            _refused(a, f"first-filed swap incomplete — stopped {summ['stopped']}, unread {len(summ['unread'])} CIKs; "
                        "re-run the stage (the cache resumes it)")
            return 3
        _done(out, "firstfiled", t0, rows=summ["rows"], requests=summ["requests"], cache_hits=summ["cache_hits"])
        return 0
    if a.stage == "asfiled":
        ffm = panel["meta"].get("firstfiled")
        if not smoke and not (ffm and ffm.get("complete")):
            _refused(a, "asfiled reads the first-filed fundamentals — run stage firstfiled first")
            return 2
        forms = _forms_for(panel)
        feats = _feats_cached(out, panel, forms)
        g_ever = sorted(set().union(*[set(ft.index[ft["in_g"]]) for ft in feats.values()])) if feats else []
        cache = out / QD.SEC_CACHE
        res = asfiled_audit(panel, g_ever, n=ASFILED_SAMPLE_N,
                            fetch=lambda cik, c: QD.sec_concept_cached(cik, c, cache))
        if ffm:
            res["firstfiled"] = {**ffm, "g_shares": {**firstfiled_g_shares(panel, feats, forms),
                                                     "wg_diff": (ffm.get("g_shares") or {}).get("wg_diff")}}
        (out / "asfiled.json").write_text(json.dumps(res, indent=1, default=str))
        print(json.dumps({k: res[k] for k in ("ciks", "assets", "gross_profit", "stopped")}), flush=True)
        print("\n".join(firstfiled_lines(res.get("firstfiled"))), flush=True)
        _done(out, "asfiled", t0, rows=res["ciks"], vx_later=len(res["vx_later_examples"]))
        return 0
    if a.stage == "spread":
        forms = _forms_for(panel)
        feats = _feats_cached(out, panel, forms)
        rq = spread_requests(panel, feats, seed=SEED)
        smp = QD.sample_spreads([(r["ticker"], r["day"], r["ts"]) for r in rq], out / "spread_samples.json")
        (out / "spread_requests.json").write_text(json.dumps(rq))
        read = sum(1 for v in smp.values() if v is not None)
        _done(out, "spread", t0, rows=len(rq), read=read)
        return 0
    if a.stage == "today":
        as_of = a.as_of or panel["meta"]["as_of"]
        if not smoke:
            why = today_gate(panel, as_of)
            if why:
                _refused(a, "today's prerequisites — " + "; ".join(why))
                return 2
        res = today_list(panel, as_of=as_of)
        (out / "today.json").write_text(json.dumps(_r(res), indent=1))
        _done(out, "today", t0, rows=len(res["top"]))
        return 0
    # run
    if not smoke and not (a.prereg_commit or "").strip():
        _refused(a, "run needs --prereg-commit (commit the prereg first).")
        return 2
    forms = _forms_for(panel)
    feats = _feats_cached(out, panel, forms)
    if not smoke:
        why = run_gate(out, panel, [feats[f] for f in forms], forms)
        if why:
            _refused(a, "run's prerequisites — " + "; ".join(why))
            asf_ = json.loads((out / "asfiled.json").read_text()) if (out / "asfiled.json").exists() else {}
            print("\n".join(firstfiled_lines(asf_.get("firstfiled"))), file=sys.stderr, flush=True)
            return 2
    rq = json.loads((out / "spread_requests.json").read_text()) if (out / "spread_requests.json").exists() else []
    smp = {}
    if (out / "spread_samples.json").exists():
        smp = {(t, d): v for t, d, v in json.loads((out / "spread_samples.json").read_text())}
    if rq:
        try:
            table = spread_table(smp, rq)
        except ValueError:
            if not smoke:
                raise
            table = spread_table(smp, rq, min_n=1)
            table["smoke_min_n"] = 1
    elif smoke:
        table = zero_table()
        table["smoke_no_spread_stage"] = True
    else:
        _refused(a, "run needs the spread stage first.")
        return 2
    body = run_study(panel, feats_by_f=feats, forms=forms, table=table, baskets_n=a.baskets, draws=a.draws,
                     smoke=smoke)
    run_date = a.run_date or today
    script_paths = [Path(__file__).resolve(), Path(QD.__file__).resolve()]
    triple = ((a.prereg_commit or None), _sha(script_paths), _sha([out / "panel.pkl"]))
    if smoke:
        rl = {"kind": "smoke", "prior_runs_n": None, "prior_runs": []}
        status = "smoke"
    else:
        rl = run_log(out, triple, body["verdict"], body["verdict_kind"],
                     utc=datetime.utcnow().isoformat(timespec="seconds"))
        status = "measured (post-hoc re-run)" if rl["prior_runs_n"] > 0 else "measured"
    asf = json.loads((out / "asfiled.json").read_text()) if (out / "asfiled.json").exists() else None
    tod = json.loads((out / "today.json").read_text()) if (out / "today.json").exists() else None
    ident = panel["meta"].get("identity_counts") or {}
    cuts = panel["meta"].get("handoff_cuts") or []
    art = {"study": STUDY, "status": status, "verdict": body["verdict"], "verdict_kind": body["verdict_kind"],
           "script": SCRIPT, "data_script": DATA_SCRIPT, "artifact": ARTIFACT, "results": RESULTS, "prereg": PREREG,
           "prereg_commit": a.prereg_commit, "prior_runs_n": rl["prior_runs_n"],
           "post_hoc": bool(rl["prior_runs_n"]) if rl["prior_runs_n"] is not None else None,
           "prior_runs": rl["prior_runs"],
           "ask": "Quality + low-vol (12-11): long-only monthly US equities, GP/A as filed, 252-day sigma, combo; "
                  "vs SPY, the eq-weight universe and random baskets",
           "run_date": run_date, "as_of": panel["meta"]["as_of"], "triple": list(triple),
           "panel_sanity": panel_sanity(panel, [feats[f] for f in forms], forms),
           "identity": {**ident, "handoff_cuts_n": len(cuts),
                        "handoff_cuts_top": [{"ticker": c["ticker"], "cut_day": c["cut_day"], "ratio": c["ratio"]}
                                             for c in sorted(cuts, key=lambda c: -(c.get("ratio") or 0))[:20]],
                        "rename_breaks_n": len(panel["meta"].get("rename_breaks") or [])},
           "fundamentals_as_filed": asf, "today": tod, "his_call": HIS_CALL}
    art.update({k: v for k, v in body.items() if k not in art or k in ("verdict", "verdict_kind")})
    art = _r(art)
    js = json.dumps(art, indent=1, sort_keys=True, default=str)
    jp = Path(a.json) if a.json else out / ("quality_lowvol_smoke.json" if smoke else "quality_lowvol_measured.json")
    rp = Path(a.results) if a.results else out / ("quality_lowvol_smoke.txt" if smoke else f"quality_lowvol_results_{run_date}.txt")
    jp.write_text(js)
    rp.write_text(report(art))
    print(report(art), flush=True)
    print("MEASURED_LITERAL = " + json.dumps(measured_literal(art), sort_keys=True), flush=True)
    _done(out, "run", t0, rows=art["sample"]["periods"], verdict=art["verdict"], status=status)
    return 0


HIS_CALL = [
    "1 universe floor (price $2, cap $700M, 50-day median $ volume $5M THIN_DOLLAR_VOL or $20M MIN_DOLLAR_VOL)",
    "2 in at top 20%, out below top 40% (design choice)", "3 252-day daily sigma vs the paper's 3-year weekly",
    "4 a filing counts from its filing date; 18-month staleness", "5 financials out of both universes",
    "6 equal weight", "7 start 2012-07, cut 2019-01-01", "8 measured half-spread cost", "9 the pass bar",
    "10 trade at the next close; unfilled buys stay cash", "11 dividends in, BIL as cash", "12 common stock only",
    "13 bootstrap block 6 months", "14 delisting at the last close (-100% bound shown)", "15 today's list top 25",
    "16 takeover pins listed, not filtered", "17 where the price dump lives", "18 whether a tab is built at all",
    "19 companies without gross profit on file", "20 which low vol a tab shows", "21 spin-offs",
    "22 re-registered companies", "23 re-runs: replace or sit beside",
]


if __name__ == "__main__":
    sys.exit(main())
