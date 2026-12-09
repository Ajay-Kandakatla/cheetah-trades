"""📖 Book lean edge study — the PURE half (no network, no Mongo, no clock).

THE ASK (Ajay 2026-12-08, relayed verbatim): "IN. my opinion the volume determins the continuation. I have been seeing
the with order book too.. Unless the orders are in 1000's I am not seeing an edge" · on record 17:15 ET "can you check
wit oder book data if we have any edge to preditct potential stocks".

🔴 OUTSIDE Gajjala (GG T2: "my chart has nothing else (no VWAP, ADR or level 2)"). MEASURE ONLY — nothing here reaches a
board, alert, gate, sort, push or the 📖 Book lean strip. Paper only. Not advice. The prior on a new signal is NULL.

Design: scratchpad bookedge/design.md rev 2 (§3.2–3.8). Every engine is the house one, imported by name:
`orderflow.depth.book_lean` (pinned equal to `vec_book_lean` by a test), `scripts.resiliency_study` (strata, contrast,
bootstrap, shuffle, verdict), `ledger.grade` (GG's trade math), `break_rule` (body close), `context.pm_levels_for`,
`runseat.from_trigger` / `reaches` (the owner's +15 % bar), `divergence.net_pct` (house costs).

Measured on top-of-book NBBO from Massive `/v3/quotes`: ONE venue's best size, round lots (floor 100 shares).
"""
from __future__ import annotations

import ast
import math
import os
import statistics
from bisect import bisect_left
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from chart_maps.gajjala import alerts as AL
from chart_maps.gajjala import break_rule as BR
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import context as CTX
from chart_maps.gajjala import divergence as DV
from chart_maps.gajjala import ledger as L
from chart_maps.gajjala_watch import constants as WC
from chart_maps.gajjala_watch import runseat as RSEAT
from daytrading import data as DD
from orderflow import depth as DEP
from orderflow import massive_pages as MP
from overnight import scan as OVS
from scripts import explosive_study as EX
from scripts import high_beta_study as HBS
from scripts import resiliency_study as RS

ET = ZoneInfo("America/New_York")
UTC = timezone.utc

# ---- TYPED BLOCK START (design §3.2: each number typed ONCE, with its source) ----------------------------------------
STUDY = "book_lean_edge_2026_12_08"
HIS_SIZE_SHARES = 1000                      # Ajay 2026-12-08: "Unless the orders are in 1000's I am not seeing an edge" — the ONE owner number
SIZE_BIN_EDGES = (500, HIS_SIZE_SHARES, 5000, 20000)   # TASK-GIVEN display bins: <500, 500-1k, 1k-5k, 5k-20k, >20k (shares)
PRICE_BUCKET_EDGES = (2.0, 5.0, 20.0)       # TASK-GIVEN: <$2, $2-5, $5-20, >$20
Q1_HORIZONS_S = (1, 5, 30, 60)              # TASK-GIVEN
AH_LAST_MIN = (60, 30)                      # TASK-GIVEN: "the last 30-60 min" before the extended close
PM_CUT_HM = (9, 25)                         # TASK-GIVEN
Q2_PRE_MIN = (1, 5, 15)                     # TASK-GIVEN: minutes before the ring
TASK_RUNNER_PCT = 20.0                      # TASK-GIVEN (workflow text); no house constant — described cell, never a verdict cell
TERCILES = 3                                # TASK-GIVEN ("terciles, not invented cut-offs")
Q5_PRICE_RANKS = 2                          # MINE [C5] — price halves inside date x price bucket, every SIZE cell
SEED = 20261208                             # MINE — the study date
POWER = 0.80                                # MINE — conventional; MDE = (z_{1-ALPHA/2} + z_POWER) x SE
Q2_PLACEBO_DRAWS = 2                        # MINE — TRANSPORT (sampling count per ring)
PLACEBO_LOOKBACK = GC.LEDGER_SPAN_SESSIONS_LONG   # by name (10): how far back the wrong-session placebo may draw
Q1_WINDOWS = ((MP.WINDOW_EDGES_ET[2], MP.WINDOW_EDGES_ET[3]), (MP.WINDOW_EDGES_ET[10], MP.WINDOW_EDGES_ET[11]))   # 09:45-10:00, 15:30-15:45 — by index
Q1_PER_BUCKET = EX.MIN_BUCKET_N             # by name (30) name-days per price bucket per date half
FREEZE_DATE = "2026-12-08"                  # design §3.3: D1 <= this; D = 2026-12-08 is NOT read; Q2 rows playing after it = pending
DUMP_SHA256 = "6fbb6fa5da00101fbac606a409400819f5607444ed5b41787396cd5fa99ab913"   # design §1.2: the frozen 11-14 scan dump
EXIT_SHA, EXIT_WRITE, EXIT_ENGINE, EXIT_SMOKE = 3, 4, 5, 6   # design §3.9 guards: sha / cohort key · write attempted · engine not under /work · smoke artefact
EXIT_REFUSED = os.EX_TEMPFAIL                               # 75 — the house clock refusal (resume later)
UNITS_PROBE = ("CHGA", "2026-12-08", (11, 15, 15), (11, 15, 45), 1.50)   # design §1.3: the known print re-run as evidence
# ---- derived, never typed [C7]
ALPHA = (100 - RS.CI_PCT) / 100             # 0.05
PRIMARY_IDS = ("Q4-AH", "Q4-PM", "Q5-AH", "Q5-PM", "Q2-L", "Q2-S")
SIDES = ("before", "after")                 # before-costs / after-costs outcome of each primary
FAMILY_N = len(PRIMARY_IDS) * len(SIDES)    # 12 tests — the Bonferroni family of the primaries
SHUFFLE_DRAWS_PRIMARY = RS.DRAWS_DEFAULT    # by name (2,000) -> smallest p 1/2001
Q1_FAMILY_N = len(Q1_HORIZONS_S) * (len(PRICE_BUCKET_EDGES) + 1)   # 16 taker cells
WORDS = ("EDGE", "NOT CONFIRMED", "SEPARATES, STILL LOSES", "BEFORE-COSTS ONLY", "FEWER TRADES ONLY", "NULL", "TOO_SMALL", "INVERTED")   # strongest -> weakest
SMOKE_WORD = "SMOKE"                        # not a word: a smoke artefact carries it in every word slot (P3)
DP = DEP.BOOK_LEAN_DP                       # by name (4): places of every stored number
N_SIZE_BINS = len(SIZE_BIN_EDGES) + 1       # 5 share bins
QUINTILES = N_SIZE_BINS                     # design §3.7: "in quintiles (5 bins, IS-frozen)" — the same count as the share bins
N_BUCKETS = len(PRICE_BUCKET_EDGES) + 1
WHY_NAMES = ("valid", DEP.BOOK_LEAN_WHY_ONE_SIDE, DEP.BOOK_LEAN_WHY_NO_SIZE, DEP.BOOK_LEAN_WHY_CROSSED, DEP.BOOK_LEAN_WHY_LOCKED)
WHY_CODE = {name: i for i, name in enumerate(WHY_NAMES)}
ISO_DATE_LEN = len(FREEZE_DATE)
MIN_N = EX.MIN_BUCKET_N                     # by name (30): units an arm, filled trades an arm, date clusters
# ---- TYPED BLOCK END ---------------------------------------------------------------------------------------------------


def check_resolution() -> None:
    """The shuffle must be able to resolve the family bar (C7): 1/(worlds+1) <= ALPHA/FAMILY_N and <= ALPHA/Q1_FAMILY_N."""
    smallest = 1 / (SHUFFLE_DRAWS_PRIMARY + 1)
    assert smallest <= ALPHA / FAMILY_N, "shuffle worlds cannot resolve ALPHA / FAMILY_N"
    assert smallest <= ALPHA / Q1_FAMILY_N, "shuffle worlds cannot resolve ALPHA / Q1_FAMILY_N"


check_resolution()

FEATURE_KEYS = ("n_quotes", "n_valid", "n_one_side", "n_no_size", "n_crossed", "n_locked", "share_time_valid",
                "share_time_unknown", "share_time_carried", "carried_in", "quotes_per_min", "lean_tw", "lean_med",
                "lean_last", "lean_buy_share", "imb_tw", "micro_dev_bps_tw", "mid_last", "spread_pct_tw",
                "spread_pct_med", "share_time_wide", "bid_sz_med", "ask_sz_med", "bid_sz_last", "ask_sz_last",
                "net_sz_med", "bid_notional_med", "bid_bin", "bid_bin_share", "truncated")
CONTROL_KEYS = ("reg_close", "cut_px", "cut_px_is_close", "cut_px_age_min", "price_bucket", "rth_change_pct", "rth_vol",
                "rth_min_vol_mean", "ah_ret_pct", "ah_high_run_pct", "ah_vol", "ah_dollar_vol", "ah_rvol",
                "pm_last", "pm_price_bucket", "pm_ret_pct", "pm_vol", "pm_dollar_vol", "pm_rvol")
OUTCOME_KEYS = ("nd_high_vs_cut_pct", "gap_vs_cut_pct", "ran_aplus", "ran_scan", "ran_his40", "ran_task20",
                "nd_oc_pct", "nd_open_to_low_pct", "nd_open_to_high_pct", "nd_ext_high_vs_cut_pct",
                "ran_aplus_pm", "ran_scan_pm", "ran_his40_pm", "ran_task20_pm", "rth_high", "rth_open", "rth_close",
                "spike")
DESCRIBED_KEYS = ("nd_high_vs_close_pct", "gap_pct", "ran_aplus_vs_close", "ran_scan_vs_close", "ran_his40_vs_close",
                  "ran_task20_vs_close")
TRADE_KEYS = ("why", "trigger", "stop", "filled", "stopped", "outcome", "fill_px", "fill_t", "exit_px", "risk",
              "r_gross", "r_net", "thin", "win15", "best_r", "b_label")
DROP_REASONS = ("no_d1_bars", "no_cut_px", "split", "no_valid_quote", "listed_after_cut", "no_listed_time", "no_pm",
                "pull_failed", "truncated", "no_placebo_session")
WINDOW_NAMES = ("AH_ALL", "AH_L60", "AH_L30", "PM")
MEASURED_KEYS = ("study", "script", "lib", "artifact", "doc", "prereg", "prereg_sha256", "as_of_et", "image_id",
                 "worktree_head", "smoke", "seed", "draws", "shuffle_draws", "alpha", "family_n", "definitions", "units",
                 "probes", "untestable", "cohort", "pull", "blanks", "oos", "q4", "q5", "q2", "q1", "verdicts",
                 "analyst_choices", "his_calls", "limits", "dropped", "not_advice")
SCRIPT = "backend/scripts/book_lean_edge_study.py"
LIB = "backend/scripts/book_lean_edge_lib.py"
ARTIFACT = "backend/scripts/book_lean_edge_measured.json"
DOC = "docs/research/book_lean_edge_2026_12_08.md"
PREREG = "docs/research/book_lean_edge_2026_12_08_prereg.md"
UNTESTABLE = ("resting walls across levels 2-20", "iceberg refills", "pulls / spoofing",
              "the opening-auction (NOII) imbalance", "hidden and off-exchange size")
NOT_ADVICE = "Measured on top-of-book NBBO, one venue's best size. Paper only. Not advice."


class LeakError(AssertionError):
    """A feature, control or outcome that sits on the wrong side of its cut."""


# ── small helpers ─────────────────────────────────────────────────────────────────────────────────────────────────
def _f(x) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _r(x, dp: int = DP) -> Optional[float]:
    v = _f(x)
    return None if v is None else float(round(v, dp))


def iso(d) -> str:
    return d.isoformat()[:ISO_DATE_LEN] if isinstance(d, (date, datetime)) else str(d)[:ISO_DATE_LEN]


def as_date(d) -> date:
    return d if isinstance(d, date) and not isinstance(d, datetime) else date.fromisoformat(iso(d))


def to_utc(v) -> Optional[datetime]:
    """ISO string (aware or naive = UTC) or datetime (naive = UTC) -> aware UTC (ledger._parse_at)."""
    return L._parse_at(v)


def et_at(d, hm) -> datetime:
    """Aware UTC datetime of ET clock `hm` ((h, m), "HH:MM" or a time) on day `d`."""
    if hasattr(hm, "hour"):
        h, m = hm.hour, hm.minute
    else:
        h, m = MP._hm(hm)
    dd = as_date(d)
    return datetime(dd.year, dd.month, dd.day, h, m, tzinfo=ET).astimezone(UTC)


def ns_of(t: datetime) -> int:
    return int(round(t.timestamp() * 1e9))


def dt_of_ns(ns: int) -> datetime:
    return datetime.fromtimestamp(int(ns) / 1e9, tz=UTC)


def price_bucket(px) -> Optional[int]:
    v = _f(px)
    return None if v is None or v <= 0 else int(np.searchsorted(PRICE_BUCKET_EDGES, v, side="right"))


def size_bin(x) -> Optional[int]:
    """Index of `x` shares in SIZE_BIN_EDGES (left-closed bins: [500, 1000) is bin 1; 1,000 sits in bin 2)."""
    v = _f(x)
    return None if v is None else int(np.searchsorted(SIZE_BIN_EDGES, v, side="right"))


def halves_of(dates) -> tuple:
    """(IS dates, OOS dates): IS = the first ceil(n/2) dates in order, OOS = the rest (declared §3.3)."""
    ds = sorted({iso(d) for d in dates})
    k = -(-len(ds) // 2)
    return ds[:k], ds[k:]


# ── cohort (C4) ───────────────────────────────────────────────────────────────────────────────────────────────────
def assert_unique(units) -> None:
    keys = [(u["date"], u["symbol"]) for u in units]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate (date, symbol) cohort key after a merge")


def cohort_units(rows) -> tuple:
    """One unit per (date, symbol). A doubled key collapses (held = the shared value, first_qualified_at = the
    earliest, sources = the set); a pair that disagrees on `held` is dropped and counted. -> (units, counts)."""
    by: dict = {}
    for r in rows or []:
        k = (iso(r.get("date")), str(r.get("symbol") or "").upper())
        if not k[1]:
            continue
        by.setdefault(k, []).append(r)
    counts = {"rows": sum(len(v) for v in by.values()), "unique": len(by), "dupes_collapsed": 0, "pair_disagree": 0}
    units = []
    for k in sorted(by):
        grp = by[k]
        counts["dupes_collapsed"] += len(grp) - 1
        helds = {bool(g.get("held")) for g in grp}
        if len(helds) > 1:
            counts["pair_disagree"] += 1
            continue
        fq = [t for t in (to_utc(g.get("first_qualified_at")) for g in grp) if t is not None]
        units.append({"date": k[0], "symbol": k[1], "held": helds.pop(),
                      "first_qualified_at": min(fq).isoformat() if fq else None,
                      "sources": sorted({str(g.get("source") or "live") for g in grp})})
    assert_unique(units)
    return units, counts


def merge_units(dump_units, live_units, live_from: Optional[str]) -> list:
    """Dump units dated before `live_from` (the first date the live collection holds) + every live unit."""
    lf = live_from or "~"
    out = [u for u in dump_units if u["date"] < lf] + list(live_units)
    out.sort(key=lambda u: (u["date"], u["symbol"]))
    assert_unique(out)
    return out


# ── windows (§3.4) ────────────────────────────────────────────────────────────────────────────────────────────────
def _hm_minus(d, t, minutes: int) -> tuple:
    x = datetime.combine(as_date(d), t) - timedelta(minutes=minutes)
    return x.hour, x.minute


def session_windows(D, D1) -> dict:
    """The four pulled windows of a Q4 unit + the feature spans, ns [gte, lt). Half days through AL._closes."""
    rc, ec = AL._closes(as_date(D))
    l60, l30 = _hm_minus(D, ec, AH_LAST_MIN[0]), _hm_minus(D, ec, AH_LAST_MIN[1])
    ah = MP.windows_for(as_date(D), (rc.hour, rc.minute), (ec.hour, ec.minute), edges=(l60, l30))
    pm = MP.windows_for(as_date(D1), (DD.ET_PREMARKET_OPEN.hour, DD.ET_PREMARKET_OPEN.minute), PM_CUT_HM, edges=())
    pulled = list(ah) + list(pm)
    spans = {"AH_ALL": (ah[0][0], ah[-1][1]), "AH_L60": (ah[1][0], ah[-1][1]), "AH_L30": ah[-1], "PM": pm[0]}
    return {"pulled": pulled, "spans": spans, "ah_n": len(ah), "rth_close": rc, "ext_close": ec,
            "ah_cut_utc": et_at(D, ec), "pm_cut_utc": et_at(D1, PM_CUT_HM), "l60_utc": dt_of_ns(ah[1][0])}


# ── the lean engine twin (§3.5) ───────────────────────────────────────────────────────────────────────────────────
def vec_book_lean(bid, ask, bid_size, ask_size) -> tuple:
    """numpy twin of orderflow.depth.book_lean, same rule order: one_side -> no_size -> crossed -> locked -> lean.
    -> (lean float64 unrounded, micro float64, why int8 index into WHY_NAMES); blank rows carry NaN."""
    bid, ask = np.asarray(bid, dtype=float), np.asarray(ask, dtype=float)
    bsz, asz = np.asarray(bid_size, dtype=float), np.asarray(ask_size, dtype=float)
    n = len(bid)
    why = np.zeros(n, dtype=np.int8)
    with np.errstate(all="ignore"):
        side_ok = np.isfinite(bid) & (bid > 0) & np.isfinite(ask) & (ask > 0)
        total = bsz + asz
        size_ok = np.isfinite(bsz) & np.isfinite(asz) & (bsz > 0) & (asz > 0) & np.isfinite(total)
        lean = bsz / total
        micro = (bid * asz + ask * bsz) / total
    why[~side_ok] = WHY_CODE[DEP.BOOK_LEAN_WHY_ONE_SIDE]
    why[side_ok & ~size_ok] = WHY_CODE[DEP.BOOK_LEAN_WHY_NO_SIZE]
    both = side_ok & size_ok
    why[both & (ask < bid)] = WHY_CODE[DEP.BOOK_LEAN_WHY_CROSSED]
    why[both & (ask == bid)] = WHY_CODE[DEP.BOOK_LEAN_WHY_LOCKED]
    ok = both & (ask > bid)
    bad = ok & ~np.isfinite(micro)
    why[bad] = WHY_CODE[DEP.BOOK_LEAN_WHY_NO_SIZE]
    ok &= ~bad
    return np.where(ok, lean, np.nan), np.where(ok, micro, np.nan), why


def carry_of(ts_ns, bid, ask, bsz, asz, *, status: str, truncated: bool) -> Optional[tuple]:
    """The LAST quote (bid, ask, bid_size, ask_size) of the adjoining earlier window; None unless status == "ok", not
    truncated, and the window holds a row."""
    if status != "ok" or truncated:
        return None
    ts = np.asarray(ts_ns)
    if len(ts) == 0:
        return None
    i = int(np.argsort(ts, kind="stable")[-1])
    return (float(np.asarray(bid, dtype=float)[i]), float(np.asarray(ask, dtype=float)[i]),
            float(np.asarray(bsz, dtype=float)[i]), float(np.asarray(asz, dtype=float)[i]))


def _wmedian(v, w) -> Optional[float]:
    v, w = np.asarray(v, dtype=float), np.asarray(w, dtype=float)
    m = np.isfinite(v) & (w > 0)
    if not m.any():
        return None
    v, w = v[m], w[m]
    o = np.argsort(v, kind="stable")
    cw = np.cumsum(w[o])
    return float(v[o][int(np.searchsorted(cw, cw[-1] / 2, side="left"))])


def window_features(ts_ns, bid, ask, bsz, asz, w0_ns: int, w1_ns: int, *, truncated: bool,
                    carry: Optional[tuple] = None) -> dict:
    """FEATURE_KEYS over [w0, w1). A quote's state holds until the next quote or w1. With `carry`, that quote's
    state stands from w0 to the first in-window quote (carried_in); without it that span is `unknown`. Blanks
    (why != valid) are counted, never dropped; every lean / size / spread number is over VALID time."""
    ts = np.asarray(ts_ns, dtype=np.int64)
    arr = [np.asarray(a, dtype=float) for a in (bid, ask, bsz, asz)]
    order = np.argsort(ts, kind="stable")
    ts = ts[order]
    arr = [a[order] for a in arr]
    m = (ts >= w0_ns) & (ts < w1_ns)
    ts_in = ts[m]
    b, a, bs, as_ = (x[m] for x in arr)
    T = float(w1_ns - w0_ns)
    out: dict = {k: None for k in FEATURE_KEYS}
    out.update(truncated=bool(truncated), carried_in=False)
    _l, _mi, why_in = vec_book_lean(b, a, bs, as_)
    out["n_quotes"] = int(len(ts_in))
    for key, name in (("n_valid", "valid"), ("n_one_side", DEP.BOOK_LEAN_WHY_ONE_SIDE),
                      ("n_no_size", DEP.BOOK_LEAN_WHY_NO_SIZE), ("n_crossed", DEP.BOOK_LEAN_WHY_CROSSED),
                      ("n_locked", DEP.BOOK_LEAN_WHY_LOCKED)):
        out[key] = int(np.sum(why_in == WHY_CODE[name]))
    out["quotes_per_min"] = _r(len(ts_in) / (T / 1e9 / 60)) if T > 0 else None
    starts = list(ts_in)
    sb, sa, sbs, sas = list(b), list(a), list(bs), list(as_)
    unknown = 0.0
    carried = 0.0
    if carry is not None:
        starts = [w0_ns] + starts
        cb, ca, cbs, cas = carry
        sb, sa, sbs, sas = [cb] + sb, [ca] + sa, [cbs] + sbs, [cas] + sas
        carried = float((ts_in[0] if len(ts_in) else w1_ns) - w0_ns)
        out["carried_in"] = True
    else:
        unknown = float((ts_in[0] if len(ts_in) else w1_ns) - w0_ns)
    out["share_time_unknown"] = _r(unknown / T) if T > 0 else None
    out["share_time_carried"] = _r(carried / T) if T > 0 else None
    if not starts:
        out["share_time_valid"] = 0.0
        return out
    st = np.asarray(starts, dtype=np.int64)
    ends = np.append(st[1:], w1_ns)
    dt = (ends - st).astype(float)
    sb, sa, sbs, sas = (np.asarray(x, dtype=float) for x in (sb, sa, sbs, sas))
    lean, micro, why = vec_book_lean(sb, sa, sbs, sas)
    valid = why == WHY_CODE["valid"]
    tv = float(dt[valid].sum())
    out["share_time_valid"] = _r(tv / T) if T > 0 else 0.0
    last_ok = bool(valid[-1]) and not truncated
    if tv <= 0:
        return out
    wv = np.where(valid, dt, 0.0)
    with np.errstate(all="ignore"):
        mid = (sb + sa) / 2
        spread_pct = (sa - sb) / mid * 100
        micro_dev = (micro - mid) / mid * 1e4
    lean_tw = float(np.nansum(np.where(valid, lean * dt, 0.0)) / tv)
    out["lean_tw"] = _r(lean_tw)
    out["imb_tw"] = _r(2 * lean_tw - 1)
    out["lean_med"] = _r(np.median(lean[valid]))
    out["lean_buy_share"] = _r(float(dt[valid & (lean > 0.5)].sum()) / tv)
    out["micro_dev_bps_tw"] = _r(float(np.nansum(np.where(valid, micro_dev * dt, 0.0)) / tv))
    out["spread_pct_tw"] = _r(float(np.nansum(np.where(valid, spread_pct * dt, 0.0)) / tv))
    out["spread_pct_med"] = _r(np.median(spread_pct[valid]))
    out["share_time_wide"] = _r(float(dt[valid & (spread_pct / 100 > OVS.QUOTE_SPREAD_MAX)].sum()) / tv)
    out["bid_sz_med"] = _wmedian(sbs, wv)
    out["ask_sz_med"] = _wmedian(sas, wv)
    out["net_sz_med"] = _wmedian(sbs - sas, wv)
    out["bid_notional_med"] = _r(_wmedian(sbs * sb, wv))
    out["bid_bin"] = size_bin(out["bid_sz_med"])
    bins = np.searchsorted(SIZE_BIN_EDGES, sbs, side="right")
    out["bid_bin_share"] = [_r(float(dt[valid & (bins == k)].sum()) / tv) for k in range(N_SIZE_BINS)]
    if last_ok:
        out["lean_last"] = _r(lean[-1])
        out["mid_last"] = _r(mid[-1], DEP.BOOK_LEAN_MICRO_DP)
        out["bid_sz_last"] = float(sbs[-1])
        out["ask_sz_last"] = float(sas[-1])
    return out


# ── point-in-time bars (§3.5) ─────────────────────────────────────────────────────────────────────────────────────
def normalise_frame(df) -> Optional[pd.DataFrame]:
    """A 1-minute frame with a NAIVE-UTC DatetimeIndex of minute STARTS, sorted, one row a minute, a `session`
    column (premarket_levels calls tz_localize("UTC") — an aware index raises, §6.17)."""
    if df is None or len(df) == 0:
        return None
    out = df.copy()
    idx = pd.DatetimeIndex(pd.to_datetime(out.index))
    if idx.tz is not None:
        idx = idx.tz_convert("UTC").tz_localize(None)
    out.index = idx
    out = out[~out.index.duplicated(keep="last")].sort_index()
    if "session" not in out.columns:
        out["session"] = [DD._classify_session(t) for t in out.index]
    return out


def _naive(t: datetime) -> pd.Timestamp:
    return pd.Timestamp(t.astimezone(UTC).replace(tzinfo=None))


def closed_slice(df_1m, cut_utc: datetime) -> pd.DataFrame:
    """bars[:j], j = searchsorted(index, cut - 1 min, side="right"): only minutes CLOSED by the cut."""
    if df_1m is None or len(df_1m) == 0:
        return df_1m.iloc[:0] if df_1m is not None else pd.DataFrame()
    j = int(df_1m.index.searchsorted(_naive(cut_utc) - pd.Timedelta(minutes=1), side="right"))
    return df_1m.iloc[:j]


def _clock_mask(df, d, lo_t, hi_t) -> np.ndarray:
    lo, hi = _naive(et_at(d, lo_t)), _naive(et_at(d, hi_t))
    return np.asarray((df.index >= lo) & (df.index < hi))


def bar_controls(df_d, df_d1, D, D1) -> dict:
    """CONTROL_KEYS from closed bars only (AH cut = the extended close of D; PM cut = PM_CUT_HM on D1), plus the
    timestamps the leak check reads (`_ts`)."""
    out: dict = {k: None for k in CONTROL_KEYS}
    ts: dict = {}
    rc, ec = AL._closes(as_date(D))
    ah_cut = et_at(D, ec)
    s = closed_slice(df_d, ah_cut) if df_d is not None else None
    if s is not None and len(s):
        rth = s[_clock_mask(s, D, DD.ET_RTH_OPEN, rc)]
        ah = s[_clock_mask(s, D, rc, ec)]
        day = s[_clock_mask(s, D, DD.ET_PREMARKET_OPEN, ec)]
        if len(rth):
            reg_close = float(rth["close"].iloc[-1])
            out["reg_close"] = reg_close
            rth_vol = float(rth["volume"].sum())
            out["rth_vol"] = rth_vol
            traded = int((rth["volume"] > 0).sum())
            out["rth_min_vol_mean"] = _r(rth_vol / traded) if traded else None
            o = _f(rth["open"].iloc[0])
            out["rth_change_pct"] = _r((reg_close / o - 1) * 100) if o else None
            last = day.iloc[-1]
            out["cut_px"] = float(last["close"])
            last_close_t = day.index[-1] + pd.Timedelta(minutes=1)
            out["cut_px_age_min"] = _r((_naive(ah_cut) - last_close_t).total_seconds() / 60)
            out["cut_px_is_close"] = bool(len(ah) == 0)
            out["price_bucket"] = price_bucket(out["cut_px"])
            out["ah_ret_pct"] = _r((out["cut_px"] / reg_close - 1) * 100)
            out["ah_vol"] = float(ah["volume"].sum()) if len(ah) else 0.0
            out["ah_dollar_vol"] = float((ah["close"] * ah["volume"]).sum()) if len(ah) else 0.0
            out["ah_high_run_pct"] = _r((float(ah["high"].max()) / reg_close - 1) * 100) if len(ah) else 0.0
            out["ah_rvol"] = _r(out["ah_vol"] / rth_vol) if rth_vol > 0 else None
            ts["ah_feature_ts_max"] = day.index[-1].to_pydatetime().replace(tzinfo=UTC)
            ts["ah_base_ts"] = ts["ah_feature_ts_max"]
    pm_cut = et_at(D1, PM_CUT_HM)
    s1 = closed_slice(df_d1, pm_cut) if df_d1 is not None else None
    if s1 is not None and len(s1):
        pm = s1[_clock_mask(s1, D1, DD.ET_PREMARKET_OPEN, DD.ET_RTH_OPEN)]
        if len(pm):
            out["pm_last"] = float(pm["close"].iloc[-1])
            out["pm_price_bucket"] = price_bucket(out["pm_last"])
            out["pm_vol"] = float(pm["volume"].sum())
            out["pm_dollar_vol"] = float((pm["close"] * pm["volume"]).sum())
            if out["reg_close"]:
                out["pm_ret_pct"] = _r((out["pm_last"] / out["reg_close"] - 1) * 100)
            if out["rth_vol"]:
                out["pm_rvol"] = _r(out["pm_vol"] / out["rth_vol"])
            ts["pm_feature_ts_max"] = pm.index[-1].to_pydatetime().replace(tzinfo=UTC)
    out["_ts"] = ts
    return out


def check_no_leak(*, feature_ts_max, base_ts, last_closed_ts, outcome_ts_min, cut) -> None:
    """(i) every feature / control bar CLOSED by the cut (start + 1 min <= cut); (ii) the outcome base is the last
    closed bar at the cut (an older base = "stale base"); (iii) every outcome bar starts at or after the cut."""
    one = timedelta(minutes=1)
    if feature_ts_max is not None and feature_ts_max + one > cut:
        raise LeakError(f"feature bar {feature_ts_max} not closed by the cut {cut}")
    if base_ts is not None and last_closed_ts is not None and base_ts != last_closed_ts:
        raise LeakError(f"stale base: {base_ts} is not the last closed bar {last_closed_ts}")
    if outcome_ts_min is not None and outcome_ts_min < cut:
        raise LeakError(f"outcome bar {outcome_ts_min} before the cut {cut}")


# ── outcomes (§3.6) ───────────────────────────────────────────────────────────────────────────────────────────────
def _pct(a, b) -> Optional[float]:
    a, b = _f(a), _f(b)
    return _r((a / b - 1) * 100) if a is not None and b else None


def _reach(high, base, pct=None) -> Optional[bool]:
    if _f(high) is None or not _f(base) or _f(base) <= 0:
        return None
    return bool(RSEAT.reaches(high, base, pct))


def outcomes(df_d1, D1, cut_px, reg_close) -> dict:
    """OUTCOME_KEYS (AH cells measured from `cut_px` [C1]; PM cells from the D1 open) + DESCRIBED_KEYS (vs the prior
    close — printed, never in a word) + `_outcome_ts_min`."""
    out: dict = {k: None for k in OUTCOME_KEYS + DESCRIBED_KEYS}
    out["_outcome_ts_min"] = None
    if df_d1 is None or len(df_d1) == 0:
        return out
    rc, ec = AL._closes(as_date(D1))
    rth = df_d1[_clock_mask(df_d1, D1, DD.ET_RTH_OPEN, rc)]
    ext = df_d1[_clock_mask(df_d1, D1, DD.ET_PREMARKET_OPEN, ec)]
    if not len(rth):
        return out
    hi, o, c, lo = float(rth["high"].max()), float(rth["open"].iloc[0]), float(rth["close"].iloc[-1]), float(rth["low"].min())
    out.update(rth_high=hi, rth_open=o, rth_close=c)
    out["_outcome_ts_min"] = rth.index[0].to_pydatetime().replace(tzinfo=UTC)
    out["nd_high_vs_cut_pct"] = _pct(hi, cut_px)
    out["gap_vs_cut_pct"] = _pct(o, cut_px)
    out["nd_ext_high_vs_cut_pct"] = _pct(float(ext["high"].max()), cut_px) if len(ext) else None
    out["ran_aplus"] = _reach(hi, cut_px)
    out["ran_scan"] = _reach(hi, cut_px, GC.SCAN_MIN_CHANGE_PCT)
    out["ran_his40"] = _reach(hi, cut_px, WC.RAN_MIN_PCT)
    out["ran_task20"] = _reach(hi, cut_px, TASK_RUNNER_PCT)
    out["nd_oc_pct"] = _pct(c, o)
    out["nd_open_to_low_pct"] = _pct(lo, o)
    out["nd_open_to_high_pct"] = _pct(hi, o)
    out["ran_aplus_pm"] = _reach(hi, o)
    out["ran_scan_pm"] = _reach(hi, o, GC.SCAN_MIN_CHANGE_PCT)
    out["ran_his40_pm"] = _reach(hi, o, WC.RAN_MIN_PCT)
    out["ran_task20_pm"] = _reach(hi, o, TASK_RUNNER_PCT)
    best_close = float(rth["close"].max())
    out["spike"] = bool(hi > 2 * best_close)
    out["nd_high_vs_close_pct"] = _pct(hi, reg_close)
    out["gap_pct"] = _pct(o, reg_close)
    out["ran_aplus_vs_close"] = _reach(hi, reg_close)
    out["ran_scan_vs_close"] = _reach(hi, reg_close, GC.SCAN_MIN_CHANGE_PCT)
    out["ran_his40_vs_close"] = _reach(hi, reg_close, WC.RAN_MIN_PCT)
    out["ran_task20_vs_close"] = _reach(hi, reg_close, TASK_RUNNER_PCT)
    return out


def t_open(df_d1, D1) -> dict:
    """Buy the D1 09:30 open, exit the regular close — described, no word, no R."""
    if df_d1 is None or len(df_d1) == 0:
        return {"gross_pct": None, "net_pct": None}
    rc, _ec = AL._closes(as_date(D1))
    rth = df_d1[_clock_mask(df_d1, D1, DD.ET_RTH_OPEN, rc)]
    if not len(rth):
        return {"gross_pct": None, "net_pct": None}
    o, c = float(rth["open"].iloc[0]), float(rth["close"].iloc[-1])
    return {"gross_pct": _pct(c, o), "net_pct": _r(DV.net_pct(c, o))}


def _blank_trade(why: str) -> dict:
    out = {k: None for k in TRADE_KEYS}
    out.update(why=why, filled=False, stopped=False)
    return out


def _trade_numbers(out: dict, fill, exit_px, risk, trigger) -> dict:
    fill, exit_px, risk = _f(fill), _f(exit_px), _f(risk)
    if fill is None or exit_px is None or not risk or risk <= 0:
        return out
    out["r_gross"] = _r((exit_px - fill) / risk)
    out["r_net"] = _r(DV.net_pct(exit_px, fill) / 100 * fill / risk)
    if _f(trigger):
        out["thin"] = bool(risk / _f(trigger) * 100 < GC.LEDGER_MIN_R_PCT)
    return out


def t_pmh(df_d1, D1) -> dict:
    """The after-costs verdict trade (§3.6 T_PMH): trigger = context.pm_levels_for(frame, D1)["high"] (the full
    pre-market, the house engine); break bar = the first 5-minute bucket after the open whose body closes above it
    with its entry minute inside the fill window (the conditions _grade_body applies); stop = the low of the bucket
    before it (GG E3); graded by ledger.grade (body-close path), same session, +LEDGER_R_MULT R."""
    frame = normalise_frame(df_d1)
    if frame is None:
        return _blank_trade("no_d1_bars")
    lv = CTX.pm_levels_for(frame, as_date(D1))
    pmh = _f((lv or {}).get("high"))
    if pmh is None or pmh <= 0:
        return _blank_trade("no_pm")
    out = _blank_trade("no_entry")
    out["trigger"] = pmh
    bars = L.bars_from_frame(frame)
    if not bars:
        return out
    open_utc = et_at(D1, DD.ET_RTH_OPEN)
    lo_t, hi_t = L.fill_window(as_date(D1))
    starts = [b[0] for b in bars]
    bks = BR.buckets(bars)
    closed_to = bars[-1][0] + timedelta(minutes=1)
    found = None
    for i, (label, o, h, lo, c) in enumerate(bks):
        if label <= open_utc or label > closed_to or not BR.over(o, h, c, pmh, mode=BR.BODY):
            continue
        e = bisect_left(starts, label + L.SETTLE)
        if e >= len(bars):
            break
        if not (lo_t <= bars[e][0].astimezone(ET).time() < hi_t):
            continue
        found = i
        break
    if found is None:
        return out
    if found == 0:
        return dict(out, why="no_plan")
    label = bks[found][0]
    _pl, _po, _ph, prev_low, _pc = bks[found - 1]
    stop = float(prev_low)
    out.update(stop=stop, b_label=label.isoformat())
    if L.plan_of(pmh, stop)[0] != L.PLANS[0]:
        return dict(out, why="no_plan")
    alert = {"at_utc": label, "trigger": pmh, "stop": stop, BR.STAMP_KEY: BR.BODY}
    bounds = L.session_bounds(as_date(D1), label)
    g = L.grade(alert, bars, bounds, GC.LEDGER_HORIZONS[0])
    out["win15"] = bool(RSEAT.from_trigger(bars, as_date(D1), label, pmh)["passed"])
    if g.get("entry") != "filled":
        return dict(out, why=g.get("reason") or "no_entry")
    fill, risk = float(g["fill_px"]), _f(g.get("r"))
    if g["outcome"] == "loss":
        exit_px = stop
    elif g["outcome"] == "win":
        exit_px = float(g["target_px"])
    else:
        end = bounds["same_end"]
        last = [b for b in bars if b[0] < end]
        _lt, _lo, _lh, _ll, last_close = last[-1]
        exit_px = float(last_close)
    out.update(why=None, filled=True, stopped=g["outcome"] == "loss", outcome=g["outcome"], fill_px=fill,
               fill_t=g.get("fill_t"), exit_px=exit_px, risk=risk)
    _trade_numbers(out, fill, exit_px, risk, pmh)
    if risk and _f(g.get("best_pct")) is not None:
        out["best_r"] = _r(float(g["best_pct"]) / 100 * fill / risk)
    return out


def ring_trade(row: dict, bars_end) -> dict:
    """A ledger ring's trade from its stored `same` block (GG's grade, never re-graded) + the recomputed +15 % win."""
    a, s = row.get("alert") or {}, row.get("same") or {}
    out = _blank_trade(None)
    out["trigger"], out["stop"] = _f(a.get("trigger")), _f(a.get("stop"))
    out["filled"] = s.get("entry") == "filled"
    out["stopped"] = s.get("outcome") == "loss"
    out["outcome"] = s.get("outcome")
    out["thin"] = bool(a.get("thin")) if a.get("thin") is not None else None
    at = to_utc(a.get("at"))
    if out["trigger"] and at is not None and s.get("end_date"):
        out["win15"] = bool(RSEAT.from_trigger(bars_end or [], as_date(s["end_date"]), at, out["trigger"])["passed"])
    if not out["filled"]:
        out["why"] = s.get("entry") or "no_entry"
        return out
    fill = _f(s.get("fill_px"))
    risk = _f(s.get("r")) if _f(s.get("r")) is not None else _f(a.get("r"))
    if s.get("outcome") == "loss":
        exit_px = out["stop"]
    elif s.get("outcome") == "win":
        exit_px = _f(s.get("target_px"))
    else:
        cp = _f(s.get("close_pct"))
        exit_px = fill * (1 + cp / 100) if fill is not None and cp is not None else None
    out.update(fill_px=fill, fill_t=s.get("fill_t"), exit_px=exit_px, risk=risk)
    thin = out["thin"]
    _trade_numbers(out, fill, exit_px, risk, out["trigger"])
    if thin is not None:
        out["thin"] = thin
    if risk and fill and _f(s.get("best_pct")) is not None:
        out["best_r"] = _r(float(s["best_pct"]) / 100 * fill / risk)
    return out


# ── statistics (§3.7, numpy only) ─────────────────────────────────────────────────────────────────────────────────
def quantile_edges(x, bucket, is_mask, k: int) -> dict:
    """{bucket: [k-1 edges]} cut on the IS rows of each price bucket (frozen for OOS)."""
    x, bucket, is_mask = np.asarray(x, dtype=float), np.asarray(bucket), np.asarray(is_mask, dtype=bool)
    out = {}
    fin = np.isfinite(x)
    for b in sorted({int(v) for v in bucket[fin & is_mask] if v == v}):
        v = x[fin & is_mask & (bucket == b)]
        if len(v):
            out[int(b)] = [float(np.quantile(v, j / k)) for j in range(1, k)]
    return out


def bin_by_edges(x, bucket, edges: dict) -> np.ndarray:
    """Bin index (number of edges strictly below x) per row; NaN where the bucket has no edges or x is missing."""
    if not isinstance(edges, dict):
        raise TypeError("edges must be keyed by price bucket (C5): one global edge pair is refused")
    x, bucket = np.asarray(x, dtype=float), np.asarray(bucket)
    out = np.full(len(x), np.nan)
    for b, e in edges.items():
        m = (bucket == b) & np.isfinite(x)
        out[m] = np.searchsorted(np.asarray(e, dtype=float), x[m], side="left")
    return out


def label_terciles(x, bucket, edges: dict) -> np.ndarray:
    """1 = top tercile, 0 = bottom, NaN = middle / unlabelled; edges keyed by price bucket (IS-frozen) [C5]."""
    if not isinstance(edges, dict):
        raise TypeError("edges must be keyed by price bucket (C5): one global edge pair is refused")
    bins = bin_by_edges(x, bucket, edges)
    lab = np.full(len(bins), np.nan)
    lab[bins == TERCILES - 1] = 1.0
    lab[bins == 0] = 0.0
    return lab


def strata_of(df: pd.DataFrame, cell_kind: str, *, price_ranks: Optional[int] = None, extra=()) -> np.ndarray:
    """Stratum code per row (the date is the cluster, so it is not in the code): price bucket; Q2 cells add kind ×
    rang; SIZE cells add `Q5_PRICE_RANKS` price halves ranked inside date × the keys before them (RS.assign_cells)."""
    if len(df) == 0:
        return np.zeros(0, dtype=int)
    keys = df["bucket"].astype(int).astype(str)
    if cell_kind.startswith("q2"):
        keys = keys + "|" + df["kind"].astype(str) + "|" + df["rang"].astype(str)
    ranks = price_ranks if price_ranks is not None else (Q5_PRICE_RANKS if cell_kind.endswith("size") else None)
    covs = ([("price", int(ranks))] if ranks else []) + list(extra)
    if covs:
        tmp = df.reset_index(drop=True).assign(_g=(df["date"].astype(str) + "|" + keys).to_numpy())
        keys = keys + "|" + pd.Series(RS.assign_cells(tmp, "_g", covs), index=df.index).astype(str)
    return pd.factorize(keys)[0].astype(int)


def _groups(cl, cell):
    cl, cell = np.asarray(cl, dtype=np.int64), np.asarray(cell, dtype=np.int64)
    if len(cl) == 0:
        return np.zeros(0, dtype=np.int64), 0
    _u, g = np.unique(cl * (int(cell.max()) + 1) + cell, return_inverse=True)
    return g, len(_u)


def contributing(cl, cell, lab) -> np.ndarray:
    """True where the unit sits in a (date, stratum) block holding BOTH arms [C2]."""
    lab = np.asarray(lab, dtype=float)
    g, ng = _groups(cl, cell)
    if ng == 0:
        return np.zeros(0, dtype=bool)
    n1 = np.bincount(g, weights=lab, minlength=ng)
    n0 = np.bincount(g, minlength=ng) - n1
    return ((n1 > 0) & (n0 > 0))[g]


def unit_contrib(cl, cell, lab, y) -> tuple:
    """Per-unit (num, w) whose sums by date equal RS.cell_contrast: top y_i (w 1), bottom −(n1/n0)·y_j (w 0)."""
    lab, y = np.asarray(lab, dtype=float), np.asarray(y, dtype=float)
    g, ng = _groups(cl, cell)
    num, w = np.zeros(len(lab)), np.zeros(len(lab))
    if ng == 0:
        return num, w
    n1 = np.bincount(g, weights=lab, minlength=ng)
    n0 = np.bincount(g, minlength=ng) - n1
    ok = ((n1 > 0) & (n0 > 0))[g]
    with np.errstate(all="ignore"):
        ratio = np.where(n0 > 0, n1 / np.where(n0 > 0, n0, 1), 0.0)[g]
    top, bot = ok & (lab == 1), ok & (lab == 0)
    num[top] = y[top]
    w[top] = 1.0
    num[bot] = -ratio[bot] * y[bot]
    return num, w


def shuffle_p(effect, worlds) -> Optional[float]:
    """Two-sided: (1 + #{worlds with |effect*| >= |effect|, NaN worlds counted in}) / (worlds + 1)."""
    if _f(effect) is None:
        return None
    w = np.asarray(worlds, dtype=float)
    k = int(np.sum(~np.isfinite(w) | (np.abs(w) >= abs(float(effect)))))
    return (1 + k) / (len(w) + 1)


def mde(se) -> Optional[float]:
    s = _f(se)
    if s is None:
        return None
    nd = statistics.NormalDist()
    return _r((nd.inv_cdf(1 - ALPHA / 2) + nd.inv_cdf(POWER)) * s)


def _width(ci) -> float:
    return (ci[1] - ci[0]) if ci and ci[0] is not None and ci[1] is not None else -1.0


def wider(ci_a, ci_b):
    """The wider of two intervals decides (a missing one never wins)."""
    return ci_a if _width(ci_a) >= _width(ci_b) else ci_b


def _codes(vals, cats=None) -> tuple:
    vals = [str(v) for v in vals]
    cats = sorted(set(vals)) if cats is None else list(cats)
    pos = {c: i for i, c in enumerate(cats)}
    return np.asarray([pos[v] for v in vals], dtype=np.int64), cats


def contrast(df: pd.DataFrame, ycol: str, strata, *, date_cats, draws: int, seed: int, sym_cats=None) -> dict:
    """The house contrast on labelled rows (`lab` 0/1, y finite): effect = RS.pooled(RS.cell_contrast(...)),
    date and symbol cluster bootstraps (the wider decides), counts on CONTRIBUTING units [C2], the MDE."""
    lab = df["lab"].to_numpy(dtype=float)
    y = df[ycol].to_numpy(dtype=float)
    cl, _ = _codes(df["date"], date_cats)
    sy, sym_cats = _codes(df["symbol"], sym_cats)
    cell = np.asarray(strata, dtype=np.int64)
    nc = len(date_cats)
    num, w = RS.cell_contrast(cl, cell, lab, y, nc)
    eff = RS.pooled(num, w)
    mask = contributing(cl, cell, lab)
    cn, cw = unit_contrib(cl, cell, lab, y)
    num_s = np.bincount(sy, weights=cn, minlength=len(sym_cats))
    w_s = np.bincount(sy, weights=cw, minlength=len(sym_cats))
    out = {"effect": _r(eff), "num": num, "w": w, "cl": cl, "cell": cell, "lab": lab, "y": y, "sy": sy,
           "cn": cn, "cw": cw, "mask": mask, "nc": nc,
           "contrib_top": int((mask & (lab == 1)).sum()), "contrib_bottom": int((mask & (lab == 0)).sum()),
           "labelled_top": int((lab == 1).sum()), "labelled_bottom": int((lab == 0).sum()),
           "dates_contrib": int((w > 0).sum()), "symbols_contrib": int(len(set(sy[mask].tolist())))}
    out["contrib_share"] = _r((out["contrib_top"] + out["contrib_bottom"]) / len(lab)) if len(lab) else None
    if draws > 0 and eff is not None:
        bd = RS.boot_draws([(num, w)], draws, seed)[0]
        bs = RS.boot_draws([(num_s, w_s)], draws, seed)[0]
        out["ci_date"], out["ci_symbol"] = RS.ci_of(bd, DP), RS.ci_of(bs, DP)
        out["ci_used"] = wider(out["ci_date"], out["ci_symbol"])
        se_d, se_s = np.nanstd(bd), np.nanstd(bs)
        out["se"] = float(max(se_d if np.isfinite(se_d) else -1.0, se_s if np.isfinite(se_s) else -1.0))
        out["mde"] = mde(out["se"]) if out["se"] >= 0 else None
        out["_draws_date"] = bd
    else:
        out.update(ci_date=None, ci_symbol=None, ci_used=None, se=None, mde=None, _draws_date=None)
    out["house"] = RS.verdict(out["dates_contrib"], out["ci_used"])
    return out


def twoway_ci(c: dict, draws: int, seed: int) -> Optional[list]:
    """The two-way (session blocks × symbols) interval of high_beta_study.weights, printed beside (decides nothing)."""
    if draws <= 0 or c.get("effect") is None or len(c["cl"]) == 0:
        return None
    ws, wy = HBS.weights(c["nc"], int(c["sy"].max()) + 1, draws, seed)
    W = ws[:, c["cl"]] * wy[:, c["sy"]]
    den = W @ c["cw"]
    with np.errstate(all="ignore"):
        d = np.where(den > 0, (W @ c["cn"]) / np.where(den > 0, den, 1), np.nan)
    return RS.ci_of(d, DP)


def strip(c: dict) -> dict:
    """The JSON-safe face of a contrast block."""
    keys = ("effect", "ci_date", "ci_symbol", "ci_used", "house", "mde", "contrib_top", "contrib_bottom",
            "labelled_top", "labelled_bottom", "dates_contrib", "symbols_contrib", "contrib_share")
    return {k: c.get(k) for k in keys}


def shuffle_of(c: dict, draws: int, seed: int) -> dict:
    """RS.shuffle_lifts worlds (labels shuffled inside each date × stratum block) and the two-sided p."""
    if draws <= 0 or c.get("effect") is None:
        return {"shuffle_p": None, "shuffle_band": None, "survives_family": False}
    worlds = RS.shuffle_lifts(c["cl"], c["cell"], c["lab"], c["y"], c["nc"], draws, seed)
    p = shuffle_p(c["effect"], worlds)
    fin = worlds[np.isfinite(worlds)]
    band = ([_r(np.percentile(fin, 100 * ALPHA / 2)), _r(np.percentile(fin, 100 - 100 * ALPHA / 2))]
            if fin.size else None)
    return {"shuffle_p": _r(p, DEP.BOOK_LEAN_MICRO_DP), "shuffle_band": band,
            "survives_family": bool(p is not None and p <= ALPHA / FAMILY_N)}


def _rank01(vals, groups) -> np.ndarray:
    s = pd.Series(np.asarray(vals, dtype=float))
    r = s.groupby(np.asarray(groups)).rank(method="average")
    n = s.groupby(np.asarray(groups)).transform("count")
    out = np.where(n > 1, (r - 1) / (n - 1).where(n > 1, 1), 0.5)
    return np.asarray(out, dtype=float)


def _fwl(CtC, Ctx, Cty, xtx, xty):
    """Frisch-Waugh: the x coefficient after partialling the controls out of x and y; None when x is (numerically)
    a function of the controls (no variation left to read — a proxy is never credited with half the coefficient)."""
    with np.errstate(all="ignore"):
        P = np.linalg.pinv(CtC)
        rxx = xtx - Ctx @ P @ Ctx
        rxy = xty - Ctx @ P @ Cty
    if not np.isfinite(rxx) or rxx <= np.finfo(float).eps * max(xtx, np.finfo(float).tiny):
        return None
    return float(rxy / rxx)


def ols_rank_partial(df: pd.DataFrame, xcol: str, ycol: str, controls, *, draws: int, seed: int) -> dict:
    """Controls gate (a): y rank inside date ~ x rank inside date × bucket + controls (as given AND ranked inside date
    × bucket like x, so a rank transform of a control is not credited as new) + bucket dummies, date fixed effects by
    demeaning inside date (Frisch-Waugh); CI of the x coefficient by date bootstrap of the per-date
    normal-equation blocks. Ranks, so no winsor cut is typed."""
    cols = [xcol, ycol, "bucket"] + list(controls)
    d = df[["date"] + cols].copy()
    d = d[np.isfinite(d[cols].to_numpy(dtype=float)).all(axis=1)]
    if len(d) == 0 or d["date"].nunique() < 2:
        return {"coef": None, "ci": None, "n": int(len(d))}
    yr = _rank01(d[ycol], d["date"])
    grp = d["date"].astype(str) + "|" + d["bucket"].astype(int).astype(str)
    xr = _rank01(d[xcol], grp)
    C = [d[c].to_numpy(dtype=float) for c in controls] + [_rank01(d[c], grp) for c in controls]   # raw AND ranked like x
    for b in sorted(d["bucket"].astype(int).unique())[1:]:
        C.append((d["bucket"].astype(int) == b).to_numpy(dtype=float))
    dcode, cats = _codes(d["date"])
    cnt = np.bincount(dcode)

    def dm(v):
        return v - (np.bincount(dcode, weights=v) / cnt)[dcode]
    Cd = np.column_stack([dm(c) for c in C]) if C else np.zeros((len(d), 0))
    xd, yd = dm(xr), dm(yr)
    nd = len(cats)
    k = Cd.shape[1]
    blk = {"CtC": np.zeros((nd, k, k)), "Ctx": np.zeros((nd, k)), "Cty": np.zeros((nd, k)),
           "xtx": np.zeros(nd), "xty": np.zeros(nd)}
    with np.errstate(all="ignore"):
        for i in range(nd):
            m = dcode == i
            c, x, y = Cd[m], xd[m], yd[m]
            blk["CtC"][i], blk["Ctx"][i], blk["Cty"][i] = c.T @ c, c.T @ x, c.T @ y
            blk["xtx"][i], blk["xty"][i] = x @ x, x @ y
    ones = np.ones(nd)

    def at(wv):
        return _fwl(np.tensordot(wv, blk["CtC"], axes=1), wv @ blk["Ctx"], wv @ blk["Cty"], wv @ blk["xtx"],
                    wv @ blk["xty"])
    coef = at(ones)
    ci = None
    if draws > 0 and coef is not None:
        rng = np.random.default_rng(seed)
        idx = rng.integers(0, nd, size=(draws, nd))
        vals = []
        for j in range(draws):
            v = at(np.bincount(idx[j], minlength=nd).astype(float))
            vals.append(np.nan if v is None else v)
        ci = RS.ci_of(vals, DP) if np.all(np.isfinite(vals)) else None   # a world with no x variation left = no CI
    return {"coef": _r(coef), "ci": ci, "n": int(len(d))}


def twins(df: pd.DataFrame, ycol: str, covs, *, date_cats, draws: int, seed: int) -> dict:
    """Controls gate (b): every top-tercile unit paired without replacement with the nearest bottom / middle unit on
    the same date and price bucket by standardised covariates (no caliper); the balance table is printed."""
    d = df[np.isfinite(df[[ycol] + list(covs)].to_numpy(dtype=float)).all(axis=1) & df["xbin"].notna()].copy()
    if len(d) == 0:
        return {"effect": None, "ci": None, "balance": {}, "pairs": 0}
    Z = d[list(covs)].to_numpy(dtype=float)
    sd = Z.std(axis=0)
    Z = (Z - Z.mean(axis=0)) / np.where(sd > 0, sd, 1)
    d = d.assign(_i=np.arange(len(d)))
    rng = np.random.default_rng(seed)
    pairs = []
    for _k, g in d.groupby(["date", "bucket"], sort=True):
        tops = g[g["xbin"] == TERCILES - 1]["_i"].to_numpy()
        pool = list(g[g["xbin"] != TERCILES - 1]["_i"].to_numpy())
        for t in rng.permutation(tops):
            if not pool:
                break
            dist = [float(np.sum((Z[t] - Z[p]) ** 2)) for p in pool]
            pairs.append((t, pool.pop(int(np.argmin(dist)))))
    if not pairs:
        return {"effect": None, "ci": None, "balance": {}, "pairs": 0}
    ti, ci_ = np.asarray([p[0] for p in pairs]), np.asarray([p[1] for p in pairs])
    yv = d[ycol].to_numpy(dtype=float)
    diff = yv[ti] - yv[ci_]
    cl, _ = _codes(d["date"].to_numpy()[ti], date_cats)
    num = np.bincount(cl, weights=diff, minlength=len(date_cats))
    w = np.bincount(cl, minlength=len(date_cats)).astype(float)
    ci = RS.ci_of(RS.boot_draws([(num, w)], draws, seed)[0], DP) if draws > 0 else None
    raw = d[list(covs)].to_numpy(dtype=float)
    bal = {}
    for j, c in enumerate(covs):
        a, b = raw[ti, j], raw[ci_, j]
        s = math.sqrt((a.var() + b.var()) / 2)
        bal[c] = _r((a.mean() - b.mean()) / s) if s > 0 else 0.0
    return {"effect": _r(RS.pooled(num, w)), "ci": ci, "balance": bal, "pairs": int(len(pairs))}


def controls_gate(effect, reg: dict, tw: dict) -> bool:
    """Passes when the rank coefficient sits on the effect's side with a CI clear of zero AND the twins agree."""
    e = _f(effect)
    if e is None or e == 0 or reg.get("coef") is None or not reg.get("ci") or tw.get("effect") is None:
        return False
    s = 1 if e > 0 else -1
    lo, hi = reg["ci"]
    ci_ok = (lo > 0) if s > 0 else (hi < 0)
    return bool(ci_ok and np.sign(reg["coef"]) == s and np.sign(tw["effect"]) == s)


def placebo_state(real_effect, pl: dict) -> str:
    """name_trait (checked first) · ok (POWERED: floors met and placebo MDE <= |real effect|) · unpowered [C10]."""
    e = _f(real_effect)
    ci = pl.get("ci_used")
    if e is not None and ci and ci[0] is not None and ci[1] is not None and (
            (e > 0 and ci[0] > 0) or (e < 0 and ci[1] < 0)):
        return "name_trait"
    powered = (e is not None and (pl.get("contrib_top") or 0) >= MIN_N and (pl.get("contrib_bottom") or 0) >= MIN_N
               and (pl.get("dates_contrib") or 0) >= MIN_N and pl.get("mde") is not None and pl["mde"] <= abs(e))
    return "ok" if powered else "unpowered"


def arm_mean(df: pd.DataFrame, ycol: str, mask, *, date_cats, draws: int, seed: int) -> dict:
    """An arm's OWN mean of `ycol` over `mask`, with the wider of the date and symbol cluster bootstraps."""
    m = np.asarray(mask, dtype=bool) & np.isfinite(df[ycol].to_numpy(dtype=float))
    if not m.any():
        return {"mean": None, "ci": None, "n": 0}
    y = df[ycol].to_numpy(dtype=float)[m]
    cl, _ = _codes(df["date"].to_numpy()[m], date_cats)
    sy, sc = _codes(df["symbol"].to_numpy()[m])
    ci = None
    if draws > 0:
        bd = RS.boot_draws([(np.bincount(cl, weights=y, minlength=len(date_cats)),
                             np.bincount(cl, minlength=len(date_cats)).astype(float))], draws, seed)[0]
        bs = RS.boot_draws([(np.bincount(sy, weights=y, minlength=len(sc)),
                             np.bincount(sy, minlength=len(sc)).astype(float))], draws, seed)[0]
        ci = wider(RS.ci_of(bd, DP), RS.ci_of(bs, DP))
    return {"mean": _r(y.mean()), "ci": ci, "n": int(m.sum())}


def gates(cell: dict) -> dict:
    """One bool or state per gate and side (§3.7). Never calls RS.verdict or a bootstrap on a half [C8]."""
    n = cell["n"]
    r_cell = bool(cell.get("r_cell"))
    b = cell["before"]
    floor = (n["contrib_top"] >= MIN_N and n["contrib_bottom"] >= MIN_N
             and RS.verdict(n["dates_contrib"], b.get("ci_used")) != "too_small")
    if r_cell:
        floor = floor and (n.get("filled_contrib_top") or 0) >= MIN_N and (n.get("filled_contrib_bottom") or 0) >= MIN_N
    g: dict = {"floor": bool(floor), "sep": {}, "inv": {}, "halves": {}, "controls": {}, "placebo": {}}
    for side in SIDES:
        S = cell.get(side)
        if not S:
            g["sep"][side] = g["inv"][side] = g["halves"][side] = g["controls"][side] = False
            g["placebo"][side] = "unpowered"
            continue
        house = RS.verdict(S.get("dates_contrib", 0), S.get("ci_used"))
        g["sep"][side] = bool(house == "separates" and S.get("survives_family"))
        g["inv"][side] = bool(house == "inverted" and S.get("survives_family"))
        e, ie, oe = _f(S.get("effect")), _f((S.get("is") or {}).get("effect")), _f((S.get("oos") or {}).get("effect"))
        pp = _f((S.get("oos") or {}).get("perm_p"))
        g["halves"][side] = bool(e and ie and oe and np.sign(e) == np.sign(ie) == np.sign(oe)
                                 and pp is not None and pp <= ALPHA)
        g["controls"][side] = bool((S.get("controls") or {}).get("passes"))
        g["placebo"][side] = (S.get("placebo") or {}).get("state") or "unpowered"
    ax = cell.get("after_extra") or {}
    pf, gp = ax.get("per_fill") or {}, ax.get("gross_per_fill") or {}
    ta = ax.get("top_arm") or {}
    g["fill"] = bool(pf.get("ci") and pf["ci"][0] is not None and pf["ci"][0] > 0)
    g["gross"] = bool(gp.get("ci") and gp["ci"][0] is not None and gp["ci"][0] > 0)
    g["gross_inv"] = bool(gp.get("house") == "inverted" and gp.get("survives_family"))
    cu, cf = ta.get("ci_unit"), ta.get("ci_fill")
    g["abs"] = bool(cu and cf and cu[0] is not None and cf[0] is not None and cu[0] > 0 and cf[0] > 0)
    return g


def word(g: dict) -> tuple:
    """(word, reasons, would_be) — a pure function of `gates`; first match wins (§3.7 ladder)."""
    if not g["floor"]:
        return "TOO_SMALL", ["floor"], None
    sep, halves, ctl, pl = g["sep"], g["halves"], g["controls"], g["placebo"]
    core = sep["after"] and halves["after"] and ctl["after"]
    edge = core and g["fill"] and g["gross"] and g["abs"]
    still = core and g["fill"] and g["gross"] and not g["abs"]
    before_ok = sep["before"] and halves["before"] and ctl["before"]
    if edge and pl["after"] == "ok":
        return "EDGE", [], None
    if still and pl["after"] == "ok":
        return "SEPARATES, STILL LOSES", ["top_arm_not_positive"], None
    if sep["after"] and halves["after"] and not g["fill"]:
        return "FEWER TRADES ONLY", ["per_fill_not_separate"], None
    if before_ok and pl["before"] == "ok":
        return "BEFORE-COSTS ONLY", [], None
    for ok, side, w in ((edge, "after", "EDGE"), (still, "after", "SEPARATES, STILL LOSES"),
                        (before_ok, "before", "BEFORE-COSTS ONLY")):
        if ok and pl[side] == "unpowered":
            return "NOT CONFIRMED", ["placebo_unpowered"], w
    if g["inv"]["before"] or g["gross_inv"]:
        return "INVERTED", [], None
    reasons = []
    if g["inv"]["after"] and not g["gross_inv"]:
        reasons.append("cost_model_only")
    for side in SIDES:
        if not sep[side]:
            reasons.append(f"no_separation_{side}")
        if sep[side] and not halves[side]:
            reasons.append("oos_fail")
        if sep[side] and not ctl[side]:
            reasons.append("proxy_of_controls")
        if pl[side] == "name_trait":
            reasons.append("name_trait")
    if core and not g["abs"]:
        reasons.append("top_arm_not_positive")
    return "NULL", sorted(set(reasons)), None


def weaker(words) -> str:
    """The weaker word by WORDS order (SMOKE wins: a smoke artefact never prints a word)."""
    ws = list(words)
    if SMOKE_WORD in ws:
        return SMOKE_WORD
    return max(ws, key=WORDS.index)


# ── one CELL, end to end ──────────────────────────────────────────────────────────────────────────────────────────
def _half_read(df_l, ycol, strata, half, date_cats, draws, seed) -> dict:
    m = (df_l["half"] == half).to_numpy()
    out = {"effect": None, "contrib_top": 0, "contrib_bottom": 0, "perm_p": None, "ci": None, "below_house_floor": True}
    if not m.any():
        return out
    sub = df_l[m]
    c = contrast(sub, ycol, np.asarray(strata)[m], date_cats=date_cats, draws=draws, seed=seed)
    out.update(effect=c["effect"], contrib_top=c["contrib_top"], contrib_bottom=c["contrib_bottom"],
               ci=c["ci_date"])
    if draws > 0 and c["effect"] is not None:
        worlds = RS.shuffle_lifts(c["cl"], c["cell"], c["lab"], c["y"], c["nc"], draws, seed)
        out["perm_p"] = _r(shuffle_p(c["effect"], worlds), DEP.BOOK_LEAN_MICRO_DP)
    return out


def labelled(df: pd.DataFrame, xcol: str, edges: dict) -> pd.DataFrame:
    d = df.copy()
    d["xbin"] = bin_by_edges(d[xcol], d["bucket"], edges)
    d["lab"] = label_terciles(d[xcol], d["bucket"], edges)
    return d


def side_block(df: pd.DataFrame, xcol: str, ycol: str, cell_kind: str, *, edges: dict, date_cats, draws: int,
               shuffle_draws: int, seed: int, controls=(), twin_covs=(), placebo_x: Optional[str] = None,
               placebo_edges: Optional[dict] = None, full: bool = True) -> dict:
    """One SIDE (§3.8) of a cell: contrast, CIs, shuffle, halves, controls gate, wrong-session placebo."""
    d = labelled(df, xcol, edges)
    d = d[np.isfinite(d[ycol].to_numpy(dtype=float)) & np.isfinite(d[xcol].to_numpy(dtype=float))]
    dl = d[d["lab"].notna()].reset_index(drop=True)
    st = strata_of(dl, cell_kind)
    c = contrast(dl, ycol, st, date_cats=date_cats, draws=draws, seed=seed)
    out = strip(c)
    out["outcome"] = ycol
    out["_c"] = c
    out["_dl"] = dl
    out["_strata"] = st
    if not full:
        return out
    out["ci_twoway"] = twoway_ci(c, draws, seed)
    out.update(shuffle_of(c, shuffle_draws, seed))
    out["is"] = _half_read(dl, ycol, st, "is", date_cats, shuffle_draws, seed)
    out["oos"] = _half_read(dl, ycol, st, "oos", date_cats, shuffle_draws, seed)
    fresh = dl[(dl["half"] == "oos") & dl["fresh"].astype(bool)] if "fresh" in dl.columns else dl.iloc[:0]
    if len(fresh):
        fc = contrast(fresh, ycol, strata_of(fresh, cell_kind), date_cats=date_cats, draws=0, seed=seed)
        out["oos_fresh_symbols"] = {"effect": fc["effect"], "contrib_top": fc["contrib_top"],
                                    "contrib_bottom": fc["contrib_bottom"], "described": True}
    else:
        out["oos_fresh_symbols"] = {"effect": None, "contrib_top": 0, "contrib_bottom": 0, "described": True}
    reg = ols_rank_partial(d, xcol, ycol, list(controls), draws=draws, seed=seed)
    tw = twins(d, ycol, list(twin_covs), date_cats=date_cats, draws=draws, seed=seed)
    out["controls"] = {"coef": reg.get("coef"), "ci": reg.get("ci"), "twins_effect": tw["effect"],
                       "twins_ci": tw["ci"], "balance": tw["balance"], "pairs": tw["pairs"],
                       "passes": controls_gate(c["effect"], reg, tw)}
    if placebo_x is not None:
        pdf = df[np.isfinite(df[placebo_x].to_numpy(dtype=float)) & np.isfinite(df[ycol].to_numpy(dtype=float))]
        pd_l = labelled(pdf, placebo_x, placebo_edges or {})
        pd_l = pd_l[pd_l["lab"].notna()].reset_index(drop=True)
        pc = contrast(pd_l, ycol, strata_of(pd_l, cell_kind), date_cats=date_cats, draws=draws, seed=seed)
        pl = strip(pc)
        pl["state"] = placebo_state(c["effect"], pl)
        diff_ci, diff = None, None
        if draws > 0 and c["effect"] is not None and pc["effect"] is not None:
            a, b = RS.boot_draws([(c["num"], c["w"]), (pc["num"], pc["w"])], draws, seed)
            diff = _r(c["effect"] - pc["effect"])
            diff_ci = RS.ci_of(a - b, DP)
        pl["real_minus_placebo"], pl["real_minus_placebo_ci"] = diff, diff_ci
        out["placebo"] = pl
    else:
        out["placebo"] = {"state": "unpowered", "effect": None, "ci_used": None, "contrib_top": 0,
                          "contrib_bottom": 0, "dates_contrib": 0, "mde": None, "missing": True}
    return out


def after_extras(df: pd.DataFrame, xcol: str, cell_kind: str, *, edges: dict, date_cats, draws: int,
                 shuffle_draws: int, seed: int, side_after: dict) -> dict:
    """per_fill (net R, filled only), gross_per_fill, both arms' OWN numbers over their contributing units [C3]."""
    dl = side_after["_dl"]
    mask = side_after["_c"]["mask"]
    out = {}
    for key, ycol in (("per_fill", "r_net_fill"), ("gross_per_fill", "r_gross_fill")):
        f = dl[dl["filled"].astype(bool) & np.isfinite(dl[ycol].to_numpy(dtype=float))].reset_index(drop=True)
        c = contrast(f, ycol, strata_of(f, cell_kind), date_cats=date_cats, draws=draws, seed=seed)
        blk = {"effect": c["effect"], "ci": c["ci_used"], "house": c["house"], "contrib_top": c["contrib_top"],
               "contrib_bottom": c["contrib_bottom"], "dates_contrib": c["dates_contrib"]}
        blk.update(shuffle_of(c, shuffle_draws, seed))
        out[key] = blk
    for arm, lv in (("top_arm", 1), ("bottom_arm", 0)):
        m = mask & (dl["lab"].to_numpy() == lv)
        filled = m & dl["filled"].astype(bool).to_numpy()
        u = arm_mean(dl, "y_after", m, date_cats=date_cats, draws=draws, seed=seed)
        fl = arm_mean(dl, "r_net_fill", filled, date_cats=date_cats, draws=draws, seed=seed)
        rg = dl["r_gross_fill"].to_numpy(dtype=float)[filled]
        rn = dl["r_net_fill"].to_numpy(dtype=float)[filled]
        br = dl["best_r"].to_numpy(dtype=float)[filled] if "best_r" in dl.columns else np.zeros(0)
        stopped = dl["stopped"].astype(bool).to_numpy()[filled]
        thin = dl["thin"].fillna(False).astype(bool).to_numpy()[filled] if "thin" in dl.columns else np.zeros(0)
        w15 = dl["win15"].to_numpy(dtype=float)[m] if "win15" in dl.columns else np.zeros(0)
        out[arm] = {"r_net_per_unit": u["mean"], "ci_unit": u["ci"], "r_net_per_fill": fl["mean"], "ci_fill": fl["ci"],
                    "fill_rate": _r(filled.sum() / m.sum()) if m.sum() else None,
                    "stop_out_rate": _r(stopped.sum() / filled.sum()) if filled.sum() else None,
                    "r_gross_per_fill": _r(np.nanmean(rg)) if np.isfinite(rg).any() else None,
                    "median_r_net": _r(np.nanmedian(rn)) if np.isfinite(rn).any() else None,
                    "best_r_median": _r(np.nanmedian(br)) if np.isfinite(br).any() else None,
                    "thin_n": int(thin.sum()),
                    "win15_rate": _r(np.nanmean(w15)) if np.isfinite(w15).any() else None,
                    "n_units": int(m.sum()), "n_filled": int(filled.sum())}
    return out


def public_side(S: dict) -> dict:
    return {k: v for k, v in S.items() if not k.startswith("_")}


def build_cell(df: pd.DataFrame, spec: dict, *, date_cats, draws: int, shuffle_draws: int, seed: int,
               is_mask_col: str = "half") -> dict:
    """A primary CELL (§3.8). `df` columns: date, symbol, bucket, price, half, fresh, x, y_before, y_after, filled,
    r_net_fill, r_gross_fill, stopped, thin, win15, best_r, controls…, xp (the wrong-session feature)."""
    is_mask = (df[is_mask_col] == "is").to_numpy()
    edges = quantile_edges(df["x"], df["bucket"], is_mask, TERCILES)
    pedges = quantile_edges(df["xp"], df["bucket"], is_mask, TERCILES) if "xp" in df.columns else {}
    kw = dict(edges=edges, date_cats=date_cats, draws=draws, shuffle_draws=shuffle_draws, seed=seed,
              controls=spec.get("controls", ()), twin_covs=spec.get("twin_covs", ()),
              placebo_x="xp" if "xp" in df.columns else None, placebo_edges=pedges)
    before = side_block(df, "x", "y_before", spec["kind"], **kw)
    after = side_block(df, "x", "y_after", spec["kind"], **kw) if spec.get("r_cell") else None
    cell = {"id": spec["id"], "feature": spec["feature"], "strata": spec["strata"], "r_cell": bool(spec.get("r_cell")),
            "edges": {str(k): [_r(e) for e in v] for k, v in edges.items()}}
    n = {"units": int(len(df)), "labelled_top": before["labelled_top"], "labelled_bottom": before["labelled_bottom"],
         "contrib_top": before["contrib_top"], "contrib_bottom": before["contrib_bottom"],
         "contrib_share": before["contrib_share"], "dates_contrib": before["dates_contrib"],
         "symbols_contrib": before["symbols_contrib"], "filled_contrib_top": None, "filled_contrib_bottom": None}
    if after is not None:
        ax = after_extras(df, "x", spec["kind"], edges=edges, date_cats=date_cats, draws=draws,
                          shuffle_draws=shuffle_draws, seed=seed, side_after=after)
        n["filled_contrib_top"] = ax["top_arm"]["n_filled"]
        n["filled_contrib_bottom"] = ax["bottom_arm"]["n_filled"]
        cell["after_extra"] = ax
    cell["n"] = n
    cell["before"] = public_side(before)
    cell["after"] = public_side(after) if after is not None else None
    g = gates(cell)
    w, reasons, would = word(g)
    cell.update(gates=g, word=w, reasons=reasons, would_be=would)
    cell["_sides"] = {"before": before, "after": after}
    return cell


def light(df: pd.DataFrame, xcol: str, ycol: str, kind: str, *, date_cats, draws: int, seed: int,
          edges: Optional[dict] = None, is_col: str = "half") -> dict:
    """A SECONDARY / sensitivity read: contrast + date and symbol CIs + contributing counts; no word above described."""
    d = df[np.isfinite(df[xcol].to_numpy(dtype=float)) & np.isfinite(df[ycol].to_numpy(dtype=float))]
    if edges is None:
        edges = quantile_edges(d[xcol], d["bucket"], (d[is_col] == "is").to_numpy(), TERCILES)
    dl = labelled(d, xcol, edges)
    dl = dl[dl["lab"].notna()].reset_index(drop=True)
    c = contrast(dl, ycol, strata_of(dl, kind), date_cats=date_cats, draws=draws, seed=seed)
    out = strip(c)
    out.update(feature=xcol, outcome=ycol, word="described")
    return out


# ── Q5 specifics ──────────────────────────────────────────────────────────────────────────────────────────────────
def curve(df: pd.DataFrame, basis: str, ycol: str, *, bins, date_cats, draws: int, seed: int) -> dict:
    """Per bin AND per price bucket: n, mean / median outcome with a date CI, mean gross and net R per unit."""
    out: dict = {}
    for b in range(N_BUCKETS):
        rows = []
        for k in range(int(np.nanmax(bins)) + 1 if np.isfinite(bins).any() else 0):
            m = (df["bucket"].to_numpy() == b) & (bins == k) & np.isfinite(df[ycol].to_numpy(dtype=float))
            am = arm_mean(df, ycol, m, date_cats=date_cats, draws=draws, seed=seed)
            sub = df[m]
            rows.append({"bin": k, "n": int(m.sum()), "mean": am["mean"], "ci": am["ci"],
                         "median": _r(sub[ycol].median()) if len(sub) else None,
                         "r_gross_mean": _r(sub["r_gross_unit"].mean()) if len(sub) and "r_gross_unit" in sub else None,
                         "r_net_mean": _r(sub["y_after"].mean()) if len(sub) and "y_after" in sub else None,
                         "dates": int(sub["date"].nunique()) if len(sub) else 0})
        out[str(b)] = rows
    return {"basis": basis, "outcome": ycol, "by_bucket": out}


def step_contrast(df: pd.DataFrame, ycol: str, lo_bin: int, *, date_cats, draws: int, seed: int, extra=(),
                  price_ranks: Optional[int] = None) -> dict:
    """bin lo_bin+1 (label 1) vs lo_bin (label 0) inside date × bucket × price half (+ extra strata)."""
    m = df["bid_bin"].isin([lo_bin, lo_bin + 1]) & np.isfinite(df[ycol].to_numpy(dtype=float))
    d = df[m].copy().reset_index(drop=True)
    d["lab"] = (d["bid_bin"] == lo_bin + 1).astype(float)
    st = strata_of(d, "size", price_ranks=price_ranks, extra=extra)
    c = contrast(d, ycol, st, date_cats=date_cats, draws=draws, seed=seed)
    out = strip(c)
    out["lo_bin"], out["_c"] = lo_bin, c
    out["too_small"] = bool(c["contrib_top"] < MIN_N or c["contrib_bottom"] < MIN_N or c["house"] == "too_small")
    return out


def boundary_test(df: pd.DataFrame, ycol: str, *, date_cats, draws: int, seed: int) -> dict:
    """The contrast at his number ([1,000, 5,000) vs [500, 1,000)) beside the other adjacent steps and the
    difference to each (one shared date bootstrap); "in the 1000s marks a break" only if it separates AND exceeds
    every measurable other step; then the proxy re-runs ($-volume terciles; TERCILES price ranks)."""
    his_lo = size_bin(HIS_SIZE_SHARES) - 1
    steps = {k: step_contrast(df, ycol, k, date_cats=date_cats, draws=draws, seed=seed) for k in range(N_SIZE_BINS - 1)}
    his = steps[his_lo]
    diffs = {}
    for k, s in steps.items():
        if k == his_lo or s["too_small"] or his["effect"] is None or s["effect"] is None or draws <= 0:
            continue
        a, b = RS.boot_draws([(his["_c"]["num"], his["_c"]["w"]), (s["_c"]["num"], s["_c"]["w"])], draws, seed)
        diffs[str(k)] = {"diff": _r(his["effect"] - s["effect"]), "ci": RS.ci_of(a - b, DP)}
    separates = (not his["too_small"]) and his["house"] == "separates"
    exceeds = bool(diffs) and all(v["ci"] and v["ci"][0] > 0 for v in diffs.values())
    brk = bool(separates and exceeds)
    proxy = {}
    if "dvol" in df.columns:
        proxy["dollar_vol"] = strip(step_contrast(df, ycol, his_lo, date_cats=date_cats, draws=draws, seed=seed,
                                                  extra=(("dvol", TERCILES),)))
    proxy["price_terciles"] = strip(step_contrast(df, ycol, his_lo, date_cats=date_cats, draws=draws, seed=seed,
                                                  price_ranks=TERCILES))
    vanished = any(p.get("house") != "separates" for p in proxy.values())
    return {"his_step": {k: v for k, v in his.items() if k != "_c"},
            "steps": {str(k): {kk: vv for kk, vv in v.items() if kk != "_c"} for k, v in steps.items()},
            "diffs": diffs, "break": brk, "proxy": proxy, "is_proxy": bool(brk and vanished),
            "reads": ("break" if brk and not vanished else "proxy" if brk else
                      "TOO_SMALL" if his["too_small"] else "no break")}


def spearman_trend(df: pd.DataFrame, xcol: str, ycol: str, *, date_cats, draws: int, seed: int) -> dict:
    """Spearman rank correlation inside each price bucket, with a date-bootstrap CI (numpy ranks)."""
    out = {}
    for b in range(N_BUCKETS):
        d = df[(df["bucket"] == b) & np.isfinite(df[xcol].to_numpy(dtype=float)) & np.isfinite(df[ycol].to_numpy(dtype=float))]
        if len(d) < 2:
            out[str(b)] = {"rho": None, "ci": None, "n": int(len(d))}
            continue
        x, y = d[xcol].rank().to_numpy(), d[ycol].rank().to_numpy()
        def rho(ix):
            xs, ys = x[ix], y[ix]
            if xs.std() == 0 or ys.std() == 0:
                return np.nan
            return float(np.corrcoef(xs, ys)[0, 1])
        r0 = rho(np.arange(len(d)))
        ci = None
        if draws > 0:
            cl, _ = _codes(d["date"])
            by = [np.where(cl == j)[0] for j in range(cl.max() + 1)]
            rng = np.random.default_rng(seed)
            vals = [rho(np.concatenate([by[j] for j in rng.integers(0, len(by), len(by))])) for _ in range(draws)]
            ci = RS.ci_of(vals, DP)
        out[str(b)] = {"rho": _r(r0), "ci": ci, "n": int(len(d))}
    return out


# ── Q1 (seconds) ──────────────────────────────────────────────────────────────────────────────────────────────────
def second_grid(ts_ns, bid, ask, bsz, asz, w0_ns: int, w1_ns: int) -> dict:
    """1-second grid over [w0, w1): the quote standing at each second (no carry: unknown before the first quote);
    per horizon h: signed mid move in half-spread units, taker long (buy the ask, sell the bid at t+h) and short
    returns in bps. NaN where the state at t or t+h is blank or unknown, or t+h leaves the window."""
    ts = np.asarray(ts_ns, dtype=np.int64)
    o = np.argsort(ts, kind="stable")
    ts = ts[o]
    b, a, bs, as_ = (np.asarray(x, dtype=float)[o] for x in (bid, ask, bsz, asz))
    m = (ts >= w0_ns) & (ts < w1_ns)
    ts, b, a, bs, as_ = ts[m], b[m], a[m], bs[m], as_[m]
    n = int((w1_ns - w0_ns) // int(1e9))
    grid = w0_ns + np.arange(n, dtype=np.int64) * int(1e9)
    idx = np.searchsorted(ts, grid, side="right") - 1
    lean, _mi, why = vec_book_lean(b, a, bs, as_)
    def at(arr):
        v = np.full(n, np.nan)
        ok = idx >= 0
        v[ok] = arr[idx[ok]]
        return v
    valid = at((why == WHY_CODE["valid"]).astype(float)) == 1
    L_ = np.where(valid, at(lean), np.nan)
    B, A = np.where(valid, at(b), np.nan), np.where(valid, at(a), np.nan)
    mid = (A + B) / 2
    hs = (A - B) / 2
    out = {"lean": L_}
    for h in Q1_HORIZONS_S:
        mv, lg, sh = np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan)
        if h < n:
            with np.errstate(all="ignore"):
                mv[:-h] = (mid[h:] - mid[:-h]) / hs[:-h]
                lg[:-h] = (B[h:] - A[:-h]) / A[:-h] * 1e4
                sh[:-h] = (B[:-h] - A[h:]) / B[:-h] * 1e4
        out[f"move_{h}"], out[f"long_{h}"], out[f"short_{h}"] = mv, lg, sh
    return out


def one_sided_p(sums, counts, draws: int, seed: int) -> tuple:
    """(mean, p) — p = (1 + #{bootstrap means <= 0}) / (draws + 1) over the given clusters (C7: Q1's statistic)."""
    sums, counts = np.asarray(sums, dtype=float), np.asarray(counts, dtype=float)
    if counts.sum() <= 0:
        return None, None
    mean = float(sums.sum() / counts.sum())
    bd = RS.boot_draws([(sums, counts)], draws, seed)[0]
    k = int(np.sum(~np.isfinite(bd) | (bd <= 0)))
    return mean, (1 + k) / (draws + 1)


# ── the artefact ──────────────────────────────────────────────────────────────────────────────────────────────────
def measured(**parts) -> dict:
    """Exactly MEASURED_KEYS (missing parts = None); unknown keys are refused."""
    extra = set(parts) - set(MEASURED_KEYS)
    if extra:
        raise KeyError(f"not a MEASURED key: {sorted(extra)}")
    return {k: parts.get(k) for k in MEASURED_KEYS}


def _fmt(v) -> str:
    if v is None:
        return "—"
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_fmt(x) for x in v) + "]"
    if isinstance(v, float):
        return repr(v)
    return str(v)


RENDER_COLS = (("word", ("word",)), ("before effect", ("before", "effect")), ("before CI", ("before", "ci_used")),
               ("shuffle p", ("before", "shuffle_p")), ("contrib top", ("n", "contrib_top")),
               ("contrib bottom", ("n", "contrib_bottom")), ("contrib share", ("n", "contrib_share")),
               ("dates", ("n", "dates_contrib")), ("after effect", ("after", "effect")),
               ("after CI", ("after", "ci_used")), ("top arm net R / unit", ("after_extra", "top_arm", "r_net_per_unit")),
               ("top arm gross R / fill", ("after_extra", "top_arm", "r_gross_per_fill")),
               ("top arm fill rate", ("after_extra", "top_arm", "fill_rate")),
               ("top arm stop-out", ("after_extra", "top_arm", "stop_out_rate")),
               ("bottom arm net R / unit", ("after_extra", "bottom_arm", "r_net_per_unit")),
               ("placebo", ("before", "placebo", "state")))


def _dig(d, path):
    for p in path:
        if not isinstance(d, dict):
            return None
        d = d.get(p)
    return d


def render(art: dict) -> str:
    """The tables block of the doc, built from the artefact only (nothing retyped). Refuses a smoke artefact."""
    if art.get("smoke"):
        raise ValueError("render refuses a smoke artefact")
    lines = ["| question | word | cells |", "|---|---|---|"]
    for q in ("Q4", "Q5", "Q2", "Q1"):
        v = (art.get("verdicts") or {}).get(q) or {}
        cells = ", ".join(f"{k}: {w}" for k, w in sorted((v.get("cells") or {}).items()))
        lines.append(f"| {q} | **{_fmt(v.get('word'))}** | {cells or '—'} |")
    lines += ["", "| cell | " + " | ".join(c for c, _p in RENDER_COLS) + " |",
              "|---" * (len(RENDER_COLS) + 1) + "|"]
    for q in ("q4", "q5", "q2"):
        for cid, cell in sorted(((art.get(q) or {}).get("primary") or {}).items()):
            lines.append(f"| {cid} | " + " | ".join(_fmt(_dig(cell, p)) for _c, p in RENDER_COLS) + " |")
    return "\n".join(lines) + "\n"


def literal_numbers_outside_block(path: str) -> list:
    """(line, value) of every numeric literal outside the typed block (the AST pin of §3.2 reads this)."""
    src = open(path, encoding="utf-8").read()
    lines = src.splitlines()
    try:
        a = next(i for i, ln in enumerate(lines, 1) if ln.startswith("# ---- TYPED BLOCK START"))
        b = next(i for i, ln in enumerate(lines, 1) if ln.startswith("# ---- TYPED BLOCK END"))
    except StopIteration:
        a = b = 0
    out = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            if not (a <= node.lineno <= b):
                out.append((node.lineno, node.value))
    return out
