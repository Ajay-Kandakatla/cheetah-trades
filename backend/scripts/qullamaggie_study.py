"""🇸🇪 Qullamaggie study (2026-12-13) — the frozen, point-in-time, delisting-inclusive measure. CLI.

Ajay 2026-12-13 (relayed): "Once done can you implement Quallmaggies strategy please" · "I need his setup with
scanners and watch list and find stocks like he does …". 🔴 Outside Gajjala. Information for HIS decision only —
nothing here changes a gate, a push, a lane or an order.

Question (prereg docs/research/qullamaggie_2026_12_13_prereg.md, spec §3.10): on US common stocks and ADRs,
2021-07-01 -> the last complete session at freeze, do (a) his breakout and (b) his EP, traded with his ORH entry, his
LOD stop cap, his partial and his SMA trail, beat matched placebo entries with the SAME trade rules, after costs, out
of sample?

ONE engine: the rank is `chart_maps.qulla_setup.rank_lists` (the nightly's own function, price floor inside it) and
the setup is `qulla_setup.setup_at`; every number of his is read from `chart_maps.qulla_rules` at call time. The
grouped store is `scripts.resil_traits_data` (delisted names kept, renames stitched, split-adjusted, point-in-time
types). The walker is `scripts.qulla_study_sim` (ported from hr_sim + the NEW CWT ladder); the words are
`scripts.qulla_study_stats`.

Stages (python -m scripts.qullamaggie_study <stage> --out /out; a throwaway container; never 09:30-16:00 ET on a
weekday): fetch -> precount -> freeze (the main session STOPS here and reports the 1-minute budget, HIS CALL #38)
-> minute-a -> minute-b -> analyze -> render. Never writes Mongo; 1-minute bars by the DRY loader only (no cache
write); never prints a key. No key-levels import (the house import guard) — `zoneinfo` for the RTH guard.
"""
from __future__ import annotations

import argparse
import enum
import gzip
import hashlib
import json
import math
import os
import sys
import time
from datetime import date, datetime, time as dtime
from pathlib import Path
from typing import Callable, Optional
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from chart_maps import drop10_tab as D10
from chart_maps import qulla_rules as QR
from chart_maps import qulla_setup as QS
from scripts import qulla_study_sim as SIM
from scripts import qulla_study_stats as ST
from scripts import resil_traits_data as RD
from scripts import resil_traits_rows as RR

ET = ZoneInfo("America/New_York")
BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent

STUDY = "qullamaggie_2026_12_13"
PREREG = "docs/research/qullamaggie_2026_12_13_prereg.md"
ARTIFACT = "backend/scripts/qullamaggie_measured.json"
FREEZE_FILES = (PREREG, "backend/scripts/qullamaggie_study.py", "backend/scripts/qulla_study_sim.py",
                "backend/scripts/qulla_study_stats.py", "backend/chart_maps/qulla_rules.py",
                "backend/chart_maps/qulla_setup.py")
STAGES = ("fetch", "precount", "freeze", "minute-a", "minute-b", "analyze", "render")


class Exit(enum.IntEnum):
    OK = 0
    FAIL = 1
    REFUSED = 2          # 09:30-16:00 ET on a weekday
    SHA = 3              # a frozen file changed after `freeze`
    MINUTE_STOP = 4      # too many candidates lack 1-minute bars



# ── the study's own numbers (INFERRED unless tagged; each has a TAGS entry and a HIS CALL number) ────────────────
WINDOW_FROM = "2021-07-01"            # post-publication window start (his rules published 2021-01) — HIS CALL #33
FETCH_FROM = RD.FETCH_FROM            # the grouped store's first day (warm-up for his 6-month gain)
PC_HIGH_N = 20                        # P-C / P-A / P-B pivot = the 20-session high — HIS CALL #34
PB_WINDOW = 20                        # P-B: same name, a day within +/- 20 sessions — HIS CALL #34
PLACEBO_PER_EVENT_STUDY = 3           # P-C rows per event — HIS CALL #34
TERCILES = 3                          # ADR / risk terciles for matching and the risk twin — HIS CALL #34
WIDE_STOP_ADR_MULT = 2.0              # Stonks widened the stop, no width given (ours) — HIS CALL #37
MINUTE_MISSING_STOP_PCT = 10.0        # STOP when more than this share of candidates lacks 1-minute bars — HIS CALL #37
FAMILY_M = 2                          # the family: breakout, EP — HIS CALL #33
SEED = 20261213                       # the frozen draw seed (the day the study was written) — HIS CALL #33
TYPE_MAP_EVERY_MONTHS = 1             # ENGINEERING: one point-in-time type map per month (first session) — HIS CALL #38
SPY = RD.BENCH                        # R2's market (Stonks pt 2: SPY over its 140-EMA)

# replications — information only (no word, no STOP); their published numbers, SECONDARY
R1_MOVE_PCT = 50.0                    # base.report ">= 50% move"
R1_MOVE_SESSIONS = 50                 # base.report "in 50 days"
R1_ADR_MIN = 3.0                      # base.report ADR20 >= 3%
R1_BASE_MIN = 5                       # base.report 5-40-day base
R1_BASE_MAX = 40
R1_BASE_ADR_MULT = 2.0                # base.report base range inside 2 x ADR
R1_TO = "2023-03-31"                  # base.report published 2023-04-02 -> the overlap ends here
R1_PRICE_LO = 3.0                     # base.report "edge in < $3"
R1_PRICE_HI = 50.0                    # base.report "> $50" comparison bucket
R1_ADR_HI = 16.0                      # base.report "ADR 16%+"
R1_ADR_MID = (3.0, 4.0)               # base.report "ADR 3-4%" comparison bucket
R1_CLAIM_PCT = 1.76                   # base.report +1.76% a trade before costs
R2_TOP_N = 100                        # Stonks pt 2: top-100 by 3-month rate of change
R2_SPY_EMA = 140                      # Stonks pt 2: SPY > 140-EMA
R2_ROC_SESSIONS = QR.GAIN_LOOKBACKS[1][2]   # "3-month" read as his 67 sessions (ours) — HIS CALL #33

TAGS = {
    "WINDOW_FROM": ("INFERRED", QR.OURS), "FETCH_FROM": ("ENGINEERING", QR.OURS),
    "PC_HIGH_N": ("INFERRED", QR.OURS), "PB_WINDOW": ("INFERRED", QR.OURS),
    "PLACEBO_PER_EVENT_STUDY": ("INFERRED", QR.OURS), "TERCILES": ("INFERRED", QR.OURS),
    "WIDE_STOP_ADR_MULT": ("INFERRED", QR.OURS), "MINUTE_MISSING_STOP_PCT": ("INFERRED", QR.OURS),
    "FAMILY_M": ("INFERRED", QR.OURS), "SEED": ("ENGINEERING", QR.OURS),
    "TYPE_MAP_EVERY_MONTHS": ("ENGINEERING", QR.OURS), "SPY": ("SECONDARY", "stonks"),
    "R1_MOVE_PCT": ("SECONDARY", "base_report"), "R1_MOVE_SESSIONS": ("SECONDARY", "base_report"),
    "R1_ADR_MIN": ("SECONDARY", "base_report"), "R1_BASE_MIN": ("SECONDARY", "base_report"),
    "R1_BASE_MAX": ("SECONDARY", "base_report"), "R1_BASE_ADR_MULT": ("SECONDARY", "base_report"),
    "R1_TO": ("SECONDARY", "base_report"), "R1_PRICE_LO": ("SECONDARY", "base_report"),
    "R1_PRICE_HI": ("SECONDARY", "base_report"), "R1_ADR_HI": ("SECONDARY", "base_report"),
    "R1_ADR_MID": ("SECONDARY", "base_report"), "R1_CLAIM_PCT": ("SECONDARY", "base_report"),
    "R2_TOP_N": ("SECONDARY", "stonks"), "R2_SPY_EMA": ("SECONDARY", "stonks"),
    "R2_ROC_SESSIONS": ("INFERRED", QR.OURS),
    # qulla_study_sim / qulla_study_stats
    "ORH_MINUTES": ("STATED", "timeless_setups"), "MINUS_TOP": ("INFERRED", QR.OURS),
}
HIS_CALL_KEYS = {
    "WINDOW_FROM": 33, "FETCH_FROM": 38, "PC_HIGH_N": 34, "PB_WINDOW": 34, "PLACEBO_PER_EVENT_STUDY": 34,
    "TERCILES": 34, "WIDE_STOP_ADR_MULT": 37, "MINUTE_MISSING_STOP_PCT": 37, "FAMILY_M": 33, "SEED": 33,
    "TYPE_MAP_EVERY_MONTHS": 38, "SPY": 33,
    "R1_MOVE_PCT": 33, "R1_MOVE_SESSIONS": 33, "R1_ADR_MIN": 33, "R1_BASE_MIN": 33, "R1_BASE_MAX": 33,
    "R1_BASE_ADR_MULT": 33, "R1_TO": 33, "R1_PRICE_LO": 33, "R1_PRICE_HI": 33, "R1_ADR_HI": 33, "R1_ADR_MID": 33,
    "R1_CLAIM_PCT": 33, "R2_TOP_N": 33, "R2_SPY_EMA": 33, "R2_ROC_SESSIONS": 33,
    "ORH_MINUTES": 25, "MINUS_TOP": 33,
}

LIMITS = (
    "No point-in-time catalyst: the EP has no news test.",
    "No earnings skip: there are no point-in-time earnings dates.",
    "QQQ stands in for his NASDAQ.",
    "1-minute bars can be missing for delisted names (a STOP above the missing-share line).",
    "His results are self-reported.",
    "Published 2021-01; published price/volume signals lose about half out of sample (McLean & Pontiff).",
    "P-B is conditioned on the name's own event.",
    "R1: base.report's 0.75 x ADR trend-line break is not published as code; ours is a close above the base high.",
)


# ── small helpers ───────────────────────────────────────────────────────────────────────────────────────────────
def _f(x) -> Optional[float]:
    return QS._f(x)


def _jdump(obj) -> str:
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":"))


def _log(msg: str) -> None:
    print(msg, flush=True)


def refuse_now(now: datetime) -> bool:
    """True on a weekday between 09:30 and 16:00 ET (heavy research never runs in market hours)."""
    et = now.astimezone(ET) if now.tzinfo else now.replace(tzinfo=ET)
    return et.weekday() < 5 and dtime(9, 30) <= et.time() < dtime(16, 0)


def _now(iso: Optional[str]) -> datetime:
    if iso:
        d = datetime.fromisoformat(iso)
        return d if d.tzinfo else d.replace(tzinfo=ET)
    return datetime.now(ET)


# ── the panel: the resil store + point-in-time types + split multipliers ────────────────────────────────────────
class Panel:
    """Rows = companies of the resil store (adjusted, renames stitched), columns = sessions. Every per-name read is a
    COMPACT frame (sessions with a bar only) — the same frame shape the live store hands `qulla_setup`. Memory: the
    per-row rank series are kept (float64, the engine's own values); OHLCV is sliced from the store on demand."""

    ROW_CACHE = 2048

    def __init__(self, store, maps: list, splits: list):
        self.store = store
        self.days = list(store.days)
        self.n = len(self.days)
        self.maps = sorted(maps or [], key=lambda m: m["date"])
        self.map_dates = [m["date"] for m in self.maps]
        self.ok_sets = [frozenset(t for t, ty in (m.get("types") or {}).items() if ty in QR.STORE_TYPES)
                        for m in self.maps]
        self._map_of_day = [self._map_index(i) for i in range(self.n)]
        self.events = RD.split_events(store, splits or [])
        self.segs: dict = {}
        for t, segs in store.rows_for.items():
            for s0, s1, r in segs:
                self.segs.setdefault(r, []).append((int(s0), int(s1), t))
        self._rows: dict = {}
        self._day_index = None
        self._series = None

    @property
    def n_rows(self) -> int:
        return int(self.store.c.shape[0])

    # names and types
    def name_of(self, r: int, i: int) -> str:
        for s0, s1, t in self.segs.get(r, ()):
            if s0 <= i <= s1:
                return t
        return self.store.tickers[r]

    def _map_index(self, i: int) -> Optional[int]:
        """The point-in-time type map of session i: resil `map_on_or_before` (the latest map dated on or before the
        day; a day before every map falls back to the earliest)."""
        if not self.maps:
            return None
        m = RR.map_on_or_before(self.maps, self.days[i])
        return self.map_dates.index(m["date"])

    def type_ok(self, r: int, i: int) -> bool:
        k = self._map_of_day[i]
        return k is not None and self.name_of(r, i) in self.ok_sets[k]

    def row_of(self, ticker: str) -> Optional[int]:
        return RD.row_of(self.store, ticker, self.n - 1)

    # compact arrays
    def idx(self, r: int) -> np.ndarray:
        return np.flatnonzero(np.isfinite(self.store.c[r]))

    def mult_of(self, r: int, idx: np.ndarray) -> np.ndarray:
        """resil raw_close_mult at every listed session, vectorised: prod(split_to / split_from) of the row's splits
        executed AFTER the session."""
        m = np.ones(len(idx), dtype=float)
        for ei, x in (self.events or {}).get(r, ()):
            m[idx < ei] *= x
        return m

    def row(self, r: int) -> Optional[dict]:
        got = self._rows.get(r)
        if got is not None:
            return got
        idx = self.idx(r)
        if not len(idx):
            return None
        a = {"dates": [self.days[i] for i in idx], "idx": idx}
        for k in ("o", "h", "l", "c", "v"):
            a[k] = getattr(self.store, k)[r, idx].astype(float)
        a["mult"] = self.mult_of(r, idx)
        if len(self._rows) >= self.ROW_CACHE:
            self._rows.clear()
        self._rows[r] = a
        return a

    def daily(self, r: int) -> dict:
        """The walker's daily dict: listed session indices + adjusted OHLC; gone_i = the session after the last bar
        when the company stops printing before the store ends (delisted)."""
        a = self.row(r)
        idx = a["idx"]
        return {"i": idx, "o": a["o"], "h": a["h"], "l": a["l"], "c": a["c"],
                "gone_i": int(idx[-1]) + 1 if int(idx[-1]) < self.n - 1 else None}

    def factor_of(self, r: int) -> Callable:
        return lambda i: RD.raw_close_mult(self.events, r, int(i))

    # the rank inputs (THE qulla_setup series), the EP gaps and the 20-session prior high, once per row
    def series(self) -> dict:
        if self._series is not None:
            return self._series
        out = {}
        g = {key: n for key, _l, n in QR.GAIN_LOOKBACKS}
        for r in range(self.n_rows):
            idx = self.idx(r)
            if not len(idx):
                continue
            o, h, l, c, v = (getattr(self.store, k)[r, idx].astype(float) for k in ("o", "h", "l", "c", "v"))
            s = {"adr": QS.adr_pct_series(h, l, QR.ADR_N), "dv": QS.dollar_vol_series(c, v, QR.DVOL_N),
                 "close": c * self.mult_of(r, idx),
                 "gaps": np.asarray(QS.gap_days(o, c, len(c) - 1, lookback=len(c)), dtype=np.int64),
                 "hi20": _prior_high(h, PC_HIGH_N).astype(np.float32), "h": h.astype(np.float32)}
            for key, n in g.items():
                s[key] = QS.gain_from_low(c, l, n)
            out[r] = s
        self._series = out
        return out

    def by_day(self, i: int) -> list:
        """[(row, compact k)] of every row with a bar on session i."""
        if self._day_index is None:
            R, K, I = [], [], []
            for r in range(self.n_rows):
                idx = self.idx(r)
                R.append(np.full(len(idx), r, dtype=np.int32))
                K.append(np.arange(len(idx), dtype=np.int32))
                I.append(idx)
            R, K, I = (np.concatenate(x) if x else np.array([], dtype=np.int64) for x in (R, K, I))
            order = np.argsort(I, kind="stable")
            R, K, I = R[order], K[order], I[order]
            cuts = np.searchsorted(I, np.arange(self.n + 1))
            self._day_index = (R, K, cuts)
        R, K, cuts = self._day_index
        lo, hi = cuts[i], cuts[i + 1]
        return list(zip(R[lo:hi].tolist(), K[lo:hi].tolist()))


def _prior_high(h: np.ndarray, n: int) -> np.ndarray:
    """max(h[k-n .. k-1]) at every k (NaN with fewer than n prior bars)."""
    out = np.full(len(h), np.nan)
    if len(h) > n:
        from numpy.lib.stride_tricks import sliding_window_view
        out[n:] = sliding_window_view(h, n).max(axis=1)[:len(h) - n]
    return out


def kpos(a: dict, i: int) -> Optional[int]:
    """The compact index of session i in a row (None when the row has no bar that session)."""
    idx = a["idx"]
    k = int(np.searchsorted(idx, i))
    return k if k < len(idx) and int(idx[k]) == int(i) else None


def rank_rows(P: Panel, i: int) -> tuple:
    """rows_d for QS.rank_lists on session i: every point-in-time CS/ADRC name with a bar on i. -> (rows, where)
    with where = {name: (row, k)}. close = the PRINTED close (adjusted x raw_close_mult)."""
    ser = P.series()
    rows, where = {}, {}
    for r, k in P.by_day(i):
        if not P.type_ok(r, i):
            continue
        s = ser[r]
        name = P.name_of(r, i)
        rw = {key: _f(s[key][k]) for key, _l, _n in QR.GAIN_LOOKBACKS}
        rw.update({"close": _f(s["close"][k]), "dv": _f(s["dv"][k]), "adr": _f(s["adr"][k])})
        rows[name] = rw
        where[name] = (r, k)
    return rows, where


def lists_on(P: Panel, i: int) -> dict:
    """THE rank on session i — `qulla_setup.rank_lists` itself (no second rank code)."""
    rows, _ = rank_rows(P, i)
    return QS.rank_lists(rows)


def listed_names(lists: dict) -> set:
    return {row["symbol"] for key, _l, _n in QR.GAIN_LOOKBACKS for row in lists[key]["rows"]}


def passes_floors(row: dict) -> bool:
    """The rank's floors (price, $vol, ADR) all met on one name's inputs (unknown = not met)."""
    close, dv, adr = _f(row.get("close")), _f(row.get("dv")), _f(row.get("adr"))
    if close is None or dv is None or adr is None:
        return False
    return close >= QR.PRICE_MIN and dv >= QR.DVOL_MIN and adr >= QR.ADR_MIN_PCT


def tercile_of(x, cuts) -> Optional[int]:
    if x is None or cuts is None:
        return None
    return int(np.searchsorted(cuts, x, side="right"))


def tercile_cuts(values) -> Optional[np.ndarray]:
    v = [x for x in values if x is not None]
    if len(v) < TERCILES:
        return None
    return np.percentile(v, [100.0 * q / TERCILES for q in range(1, TERCILES)])


def hi_prev(a, k: int, n: int = None) -> Optional[float]:
    """max(h[k-n .. k-1]) — the prior n-session high (None with fewer bars)."""
    n = PC_HIGH_N if n is None else n
    if k is None or k - n < 0:
        return None
    w = a["h"][k - n:k]
    return _f(np.max(w)) if np.isfinite(w).all() else None


def adr_prior(P: Panel, r: int, i: int) -> Optional[float]:
    """ADR% on the name's bar before session i (the read the card had the night before)."""
    a = P.row(r)
    k = kpos(a, i) if a is not None else None
    if k is None or k < 1:
        return None
    return _f(P.series()[r]["adr"][k - 1])


def market_on(P: Panel, i: int) -> Optional[dict]:
    r = P.row_of(QR.MARKET_SYMBOL)
    if r is None:
        return None
    a = P.row(r)
    k = kpos(a, i) if a is not None else None
    if k is None:
        return None
    return QS.market_state(a, k)


def dedupe_ok(last_accepted: dict, key, i: int) -> bool:
    """No new event for a name within EVENT_DEDUP_SESSIONS sessions of its last ACCEPTED one (past only)."""
    j = last_accepted.get(key)
    return j is None or i - j > QR.EVENT_DEDUP_SESSIONS


def pc_eligible(i: int, raw_days) -> bool:
    """P-C [C1]: excluded only for a primary candidate in [t - BASE_MAX, t] — information at t; a name that becomes
    a candidate AFTER t stays in the pool."""
    return not any(i - QR.BASE_MAX <= j <= i for j in (raw_days or ()))


def pa_eligible(setup: dict, h_t, h20) -> bool:
    """P-A: one of his listed names breaking its PC_HIGH_N-session high with rules_met < RULES_TOTAL (isolates the
    base)."""
    return (setup.get("rules_met", 0) < QR.RULES_TOTAL and h20 is not None and h_t is not None
            and float(h_t) > float(h20))


def draw_pc(pool: list, rec: dict, rng) -> list:
    """PLACEBO_PER_EVENT_STUDY P-C rows for one event: same date (the pool is the day's), same ADR tercile, another
    name; without replacement, from the frozen rng."""
    same = [p for p in pool if p["tercile"] == rec["tercile"] and p["row"] != rec["row"]]
    k = min(PLACEBO_PER_EVENT_STUDY, len(same))
    pick = sorted(rng.choice(len(same), size=k, replace=False).tolist()) if k else []
    return [same[j] for j in pick]


# ── precount (daily only, outcome-blind) ────────────────────────────────────────────────────────────────────────
ARMS = ("primary", "must", "ungated")


def ep_gappers(P: Panel, t0: int) -> list:
    """Every >= EP_GAP_MIN_PCT open gap (the house EP detector's expression, via QS.gap_days) on a point-in-time
    CS/ADRC name whose PRINTED prior close >= PRICE_MIN, from session t0 on; one per name per
    EVENT_DEDUP_SESSIONS. An UPPER bound: the volume rule needs minutes."""
    ser = P.series()
    out = []
    for r in sorted(ser):
        s = ser[r]
        idx = P.idx(r)
        last: dict = {}
        for k in s["gaps"].tolist():
            i = int(idx[k])
            if i < t0 or not P.type_ok(r, i):
                continue
            pcl = _f(s["close"][k - 1])
            if pcl is None or pcl < QR.PRICE_MIN or not dedupe_ok(last, r, i):
                continue
            last[r] = i
            out.append({"day": P.days[i], "i": i, "row": int(r), "symbol": P.name_of(r, i),
                        "adr": _f(s["adr"][k - 1])})
    out.sort(key=lambda g: (g["i"], g["symbol"], g["row"]))
    return out


def precount(P: Panel, *, window_from: str = WINDOW_FROM, seed: int = SEED) -> dict:
    """Breakout candidates per arm, EP gappers (an upper bound), the breakout placebo draws, OOS_FROM, pool sizes
    and the 1-minute budget. Reads bars <= each candidate's t only; P-B is drawn as an OFFSET (resolved at analyze,
    so the precount never reads a bar after t)."""
    t0 = max(1, next((i for i, d in enumerate(P.days) if d >= window_from), P.n))
    rng = np.random.default_rng(seed)
    last = {arm: {} for arm in ARMS}
    raw_primary: dict = {}                       # row -> [sessions] (pre-dedupe) for the P-C exclusion
    cands = {arm: [] for arm in ARMS}
    union: dict = {}
    pc_sizes, pa_sizes = [], []
    draws: dict = {}
    ser = P.series()
    for i in range(t0, P.n):
        prev = i - 1
        rows_prev, where_prev = rank_rows(P, prev)
        L = QS.rank_lists(rows_prev)
        listed = listed_names(L)
        mkt = market_on(P, prev)
        mom = bool(mkt and mkt.get("momentum"))
        floor_pass = {nm for nm, rw in rows_prev.items() if passes_floors(rw)}
        cuts = tercile_cuts(rows_prev[nm]["adr"] for nm in sorted(floor_pass))
        day_c, pa_pool = [], []
        for nm in sorted(listed):
            r, k = where_prev[nm]
            s_r = ser[r]
            kt = k + 1
            if kt >= len(s_r["h"]) or int(P.idx(r)[kt]) != i:
                continue
            a = P.row(r)
            s = QS.setup_at(a, k)
            pivot = _f(s.get("pivot"))
            full = s["rules_met"] == QR.RULES_TOTAL
            if pivot is not None and a["h"][kt] > pivot:
                hit = {"primary": full and mom, "must": bool(s["must"]) and mom, "ungated": full}
                if hit["primary"]:
                    raw_primary.setdefault(r, []).append(i)
                for arm in ARMS:
                    if hit[arm] and dedupe_ok(last[arm], r, i):
                        last[arm][r] = i
                        rec = {"day": P.days[i], "i": i, "row": int(r), "symbol": P.name_of(r, i),
                               "pivot": pivot, "adr": _f(s["adr_pct"]), "rules_met": int(s["rules_met"]),
                               "tercile": tercile_of(_f(s["adr_pct"]), cuts)}
                        cands[arm].append(rec)
                        day_c.append(rec)
            h20 = _f(s_r["hi20"][kt])
            if pa_eligible(s, _f(s_r["h"][kt]), h20):
                pa_pool.append({"row": int(r), "symbol": P.name_of(r, i), "pivot": h20})
        if not day_c:
            continue
        # P-C pool: floors passed at t-1, not listed, no primary candidate in [t - BASE_MAX, t], a 20-day-high break
        pc_pool = []
        for nm in sorted(floor_pass - listed):
            r, k = where_prev[nm]
            if not pc_eligible(i, raw_primary.get(r)):
                continue
            s_r = ser[r]
            kt = k + 1
            if kt >= len(s_r["h"]) or int(P.idx(r)[kt]) != i:
                continue
            h20 = _f(s_r["hi20"][kt])
            if h20 is None or not s_r["h"][kt] > h20:
                continue
            pc_pool.append({"row": int(r), "symbol": P.name_of(r, i), "pivot": h20,
                            "tercile": tercile_of(rows_prev[nm]["adr"], cuts)})
        pc_sizes.append(len(pc_pool))
        pa_sizes.append(len(pa_pool))
        for rec in sorted(day_c, key=lambda x: (x["symbol"], x["row"])):
            key = f"{rec['day']}|{rec['row']}"
            if key in union:
                continue
            union[key] = rec
            pc_pick = draw_pc(pc_pool, rec, rng)
            pa_same = [p for p in pa_pool if p["row"] != rec["row"]]
            pa_pick = [pa_same[int(rng.integers(0, len(pa_same)))]] if pa_same else []
            off = int(rng.integers(1, PB_WINDOW + 1)) * (1 if rng.random() < 0.5 else -1)
            draws[key] = {"pc": pc_pick, "pa": pa_pick, "pb_offset": off}
    gappers = ep_gappers(P, t0)
    ep_pool_sizes = []
    for i in sorted({g["i"] for g in gappers}):
        n_pool = 0
        for r, kt in P.by_day(i):
            if kt < 1 or not P.type_ok(r, i):
                continue
            s = ser[r]
            if (_f(s["close"][kt - 1]) or 0) >= QR.PRICE_MIN and kt not in set(s["gaps"].tolist()):
                n_pool += 1
        ep_pool_sizes.append(n_pool)
    return summarize_precount(P, cands, union, draws, gappers, pc_sizes, pa_sizes, ep_pool_sizes, window_from)


def _median_day(days: list) -> Optional[str]:
    d = sorted(days)
    return d[len(d) // 2] if d else None


def summarize_precount(P, cands, union, draws, gappers, pc_sizes, pa_sizes, ep_pool_sizes, window_from) -> dict:
    def per_year(rows):
        out: dict = {}
        for x in rows:
            out[x["day"][:4]] = out.get(x["day"][:4], 0) + 1
        return dict(sorted(out.items()))

    n_union = len(union)
    budget_a = n_union * (1 + PLACEBO_PER_EVENT_STUDY + 2) + len(gappers)
    return {
        "study": STUDY, "window": [window_from, P.days[-1] if P.days else None],
        "store": {"sessions": P.n, "rows": int(P.store.c.shape[0]), "maps": len(P.maps)},
        "breakout": {arm: {"n": len(cands[arm]), "per_year": per_year(cands[arm]),
                           "weeks": len({ST.week_key(x["day"]) for x in cands[arm]}),
                           "symbols": len({x["row"] for x in cands[arm]})} for arm in ARMS},
        "ep": {"gappers": len(gappers), "per_year": per_year(gappers),
               "weeks": len({ST.week_key(x["day"]) for x in gappers}), "symbols": len({x["row"] for x in gappers}),
               "upper_bound": True},
        "oos_from": {"breakout": _median_day([x["day"] for x in cands["primary"]]),
                     "ep": _median_day([x["day"] for x in gappers])},
        "pools": {"pc_median": float(np.median(pc_sizes)) if pc_sizes else None,
                  "pa_median": float(np.median(pa_sizes)) if pa_sizes else None,
                  "ep_pc_median": float(np.median(ep_pool_sizes)) if ep_pool_sizes else None},
        "budget": {"minute_a": budget_a, "minute_b_upper": len(gappers) * PLACEBO_PER_EVENT_STUDY,
                   "breakout_union": n_union},
        "candidates": {arm: cands[arm] for arm in ARMS},
        "union": [union[k] for k in sorted(union)],
        "draws": {k: draws[k] for k in sorted(draws)},
        "gappers": gappers,
    }


def precount_md(feat: dict) -> str:
    b, e = feat["breakout"], feat["ep"]
    lines = [f"# Qullamaggie study — precount ({feat['study']})", "",
             f"Window {feat['window'][0]} -> {feat['window'][1]} · store {feat['store']['sessions']} sessions, "
             f"{feat['store']['rows']} rows, {feat['store']['maps']} type maps.", "",
             "| arm | candidates | weeks | symbols | per year |", "|---|---|---|---|---|"]
    for arm in ARMS:
        x = b[arm]
        lines.append(f"| breakout {arm} | {x['n']} | {x['weeks']} | {x['symbols']} | {x['per_year']} |")
    lines.append(f"| EP gappers (upper bound) | {e['gappers']} | {e['weeks']} | {e['symbols']} | {e['per_year']} |")
    lines += ["", f"OOS_FROM breakout {feat['oos_from']['breakout']} · EP {feat['oos_from']['ep']}",
              f"Pools (median a day): P-C {feat['pools']['pc_median']} · P-A {feat['pools']['pa_median']} · "
              f"EP P-C {feat['pools']['ep_pc_median']}",
              f"1-minute budget: minute-a {feat['budget']['minute_a']} fetches "
              f"(breakout union {feat['budget']['breakout_union']} x (1 + {PLACEBO_PER_EVENT_STUDY} + 2) + EP gappers); "
              f"minute-b <= {feat['budget']['minute_b_upper']}.",
              "", "STOP here: the main session reports this budget (HIS CALL #38)."]
    return "\n".join(lines) + "\n"


# ── freeze ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def freeze_map(out: Path, root: Path = REPO) -> dict:
    m = {rel: _sha(root / rel) for rel in FREEZE_FILES}
    m["features.json"] = _sha(out / "features.json")
    return m


def freeze(out: Path, root: Path = REPO) -> dict:
    m = freeze_map(out, root)
    (out / "freeze.sha256").write_text("\n".join(f"{v}  {k}" for k, v in sorted(m.items())) + "\n", encoding="utf-8")
    return m


def freeze_ok(out: Path, root: Path = REPO) -> tuple:
    p = out / "freeze.sha256"
    if not p.exists():
        return False, ["freeze.sha256 missing"]
    want = {}
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            v, k = line.split("  ", 1)
            want[k] = v
    try:
        got = freeze_map(out, root)
    except OSError as exc:
        return False, [str(exc)]
    bad = sorted(k for k in set(want) | set(got) if want.get(k) != got.get(k))
    return not bad, bad


def frozen_sha12(out: Path) -> str:
    return hashlib.sha256((out / "freeze.sha256").read_bytes()).hexdigest()[:12]


# ── 1-minute bars (DRY loader, file cache under /out; never Mongo) ──────────────────────────────────────────────
def dry_minute(sym: str, day: str):
    """The GG `_dry_load_day` pattern: `_fetch_massive_minute` + `_filter_sessions` (premarket + RTH); no cache
    write, any day. The key never leaves `massive_keys`."""
    from daytrading.data import _fetch_massive_minute, _filter_sessions, last_fetch_failed
    d = date.fromisoformat(day)
    df = _fetch_massive_minute(sym, d, d)
    if df is None or df.empty:
        if last_fetch_failed():
            # Audit defect 4 (amendment 2026-12-13): a provider failure (timeout, breaker, non-200) is a `fail`, not
            # "no bars that day" — raised so MinuteCache counts it as fail and writes no cache file (a re-run retries).
            raise ProviderFailed(f"provider failed for {sym} {day}")
        return None
    return _filter_sessions(df, True, False)


class ProviderFailed(RuntimeError):
    """The 1-minute provider gave up (daytrading.data.last_fetch_failed) — counted `fail`, never cached."""


class MinuteCache:
    def __init__(self, out: Path, loader: Callable = None, offline: bool = False):
        self.root = Path(out) / "cache" / "minute"
        self.root.mkdir(parents=True, exist_ok=True)
        self.loader = loader or dry_minute
        self.offline = offline
        self.stats = {"hit": 0, "fetch": 0, "missing": 0, "fail": 0}

    def _p(self, sym, day) -> Path:
        return self.root / day / f"{sym.replace('/', '_')}.json.gz"

    def has(self, sym, day) -> bool:
        return self._p(sym, day).exists()

    def get(self, sym: str, day: str, *, fetch: bool = True) -> Optional[dict]:
        p = self._p(sym, day)
        if p.exists():
            self.stats["hit"] += 1
            with gzip.open(p, "rt", encoding="utf-8") as fh:
                d = json.load(fh)
            if d.get("missing"):
                return None
            return {k: np.asarray(d[k], dtype=np.int64 if k == "t" else float) for k in ("t", "o", "h", "l", "c", "v")}
        if self.offline or not fetch:
            return None
        try:
            frame = self.loader(sym, day)
        except Exception as exc:                                   # noqa: BLE001
            from sepa.prices import _scrub_key
            _log(f"minute fail {sym} {day}: {_scrub_key(exc)}")
            self.stats["fail"] += 1
            return None
        a = SIM.minute_arrays(frame)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        with gzip.open(tmp, "wt", encoding="utf-8") as fh:
            if a is None:
                json.dump({"missing": True}, fh)
            else:
                json.dump({k: a[k].tolist() for k in ("t", "o", "h", "l", "c", "v")}, fh)
        os.replace(tmp, p)
        self.stats["fetch"] += 1
        if a is None:
            self.stats["missing"] += 1
        return a


def minute_keys_a(P: Panel, feat: dict) -> tuple:
    """(candidate keys, placebo keys): every breakout candidate + its P-C / P-A / P-B days + every EP gapper."""
    cand, plac = set(), set()
    for rec in feat["union"]:
        cand.add((rec["symbol"], rec["day"]))
        dr = feat["draws"].get(f"{rec['day']}|{rec['row']}") or {}
        for p in dr.get("pc", []) + dr.get("pa", []):
            plac.add((p["symbol"], rec["day"]))
        j = rec["i"] + int(dr.get("pb_offset") or 0)
        if 0 <= j < P.n and j != rec["i"]:
            plac.add((P.name_of(rec["row"], j), P.days[j]))
    for g in feat["gappers"]:
        cand.add((g["symbol"], g["day"]))
    return sorted(cand), sorted(plac - cand)


def missing_share(mc: MinuteCache, keys) -> float:
    keys = list(keys)
    if not keys:
        return 0.0
    miss = sum(1 for s, d in keys if mc.get(s, d, fetch=False) is None)
    return 100.0 * miss / len(keys)


def minute_stop(share: float) -> bool:
    return share > MINUTE_MISSING_STOP_PCT


# ── trades ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _prev_k(a, i):
    k = kpos(a, i) if a is not None else None
    return None if k is None or k < 1 else k


# ── 1-minute bars on the daily store's basis (audit defect 1, prereg amendment 2026-12-13, §14) ─────────────────
# The 1-minute bars are fetched `adjusted=true` as of the fetch; the daily store is split-adjusted by the study's own
# split list. For most names the two agree; for some they do not (one side printed, the other adjusted). E and S0 come
# from the minute bars and the walker exits and costs on the store, so the bars are put on the store's basis first.
# The basis is read on the session's RTH 1-minute OPEN (the first RTH bar), HIGH and LOW against the store's
# open / high / low — prices known at or after the fill, never the closing auction. The tolerance is
# drop10_tab.PREV_CLOSE_TOL_PCT (the grouped store's own cache-vs-store check, resil_traits_data.CACHE_TOL_PCT) —
# reused, no new number. The factor is the walker's own cost factor (Panel.factor_of = resil raw_close_mult) — no
# second adjustment code. Events and placebos go through the SAME test.
SCALE_TOL_PCT = D10.PREV_CLOSE_TOL_PCT
SCALE_MISMATCH = "scale_mismatch"
BASIS_AS_IS, BASIS_RESCALED, BASIS_REFUSED, BASIS_NO_RTH = "as_is", "rescaled", "refused", "no_rth"
BASIS_KEYS = (BASIS_AS_IS, BASIS_RESCALED, BASIS_REFUSED, BASIS_NO_RTH)


def minute_rth_ohl(a_min, day) -> Optional[tuple]:
    """(the first RTH 1-minute open, the RTH high, the RTH low) of `day`; None when the day has no RTH bar."""
    if a_min is None or not len(a_min["t"]):
        return None
    b = SIM.bounds_ms(day)
    m = (a_min["t"] >= b["open"]) & (a_min["t"] < b["close"])
    if not m.any():
        return None
    return _f(a_min["o"][m][0]), _f(np.max(a_min["h"][m])), _f(np.min(a_min["l"][m]))


def _agrees(x, y) -> bool:
    return x is not None and y is not None and y > 0 and abs(x / y - 1.0) * 100.0 <= SCALE_TOL_PCT


def _ohl_agrees(mins: tuple, store: tuple, f: float = 1.0) -> bool:
    return all(s is not None and _agrees(m, s * f) for m, s in zip(mins, store))


def basis_of(P: Panel, r: int, i: int, a_min) -> tuple:
    """-> (arrays on the store basis | None, BASIS_*). The session's RTH 1-minute open / high / low against the
    store's open / high / low of session i:
    - all three within SCALE_TOL_PCT of the store -> BASIS_AS_IS, returned unchanged;
    - else all three within it of the PRINTED store (x P.factor_of(r)(i), factor != 1) -> BASIS_RESCALED:
      prices / factor, volume x factor;
    - else BASIS_REFUSED (None) — events and placebos alike.
    No RTH bar -> BASIS_NO_RTH, unchanged (the entry finders skip that day as before)."""
    mins = minute_rth_ohl(a_min, P.days[i])
    if mins is None:
        return a_min, BASIS_NO_RTH
    a = P.row(r)
    k = kpos(a, i) if a is not None else None
    if k is None:
        return None, BASIS_REFUSED
    store = tuple(_f(a[x][k]) for x in ("o", "h", "l"))
    if _ohl_agrees(mins, store):
        return a_min, BASIS_AS_IS
    f = float(P.factor_of(r)(i))
    if f != 1.0 and _ohl_agrees(mins, store, f):
        out = dict(a_min)
        for x in ("o", "h", "l", "c"):
            out[x] = np.asarray(a_min[x], dtype=float) / f
        out["v"] = np.asarray(a_min["v"], dtype=float) * f
        return out, BASIS_RESCALED
    return None, BASIS_REFUSED


def on_store_basis(P: Panel, r: int, i: int, a_min) -> tuple:
    """-> (arrays on the store basis, None) | (None, SCALE_MISMATCH) — basis_of without the status word."""
    if a_min is None:
        return None, None
    got, st = basis_of(P, r, i, a_min)
    return (None, SCALE_MISMATCH) if st == BASIS_REFUSED else (got, None)


def new_basis_tally() -> dict:
    return {k: 0 for k in BASIS_KEYS}


def _minutes(P: Panel, r: int, i: int, mc: MinuteCache, tally: dict = None) -> tuple:
    """(arrays on the store basis, None) | (None, "no_minutes") | (None, SCALE_MISMATCH). `tally` (optional) counts
    the basis status of every session read."""
    a_min = mc.get(P.name_of(r, i), P.days[i], fetch=False)
    if a_min is None:
        return None, "no_minutes"
    got, st = basis_of(P, r, i, a_min)
    if tally is not None:
        tally[st] = tally.get(st, 0) + 1
    return (None, SCALE_MISMATCH) if st == BASIS_REFUSED else (got, None)


def breakout_trade(P: Panel, r: int, i: int, pivot: float, adr, mc: MinuteCache, *, entry: str = "ladder",
                   hold: dict = None, wide: bool = False, tally: dict = None) -> dict:
    """One breakout-style entry on session i at `pivot` (events AND placebos: the SAME rules). entry = "ladder"
    (primary) | "orh1" | "orh5" | "orh30" | "close". Skips: extended (above prior close + 1 x ADR), stop wider than
    STOP_ADR_MULT_BREAKOUT x ADR (or, `wide`, a stop placed WIDE_STOP_ADR_MULT x ADR under the entry)."""
    a = P.row(r)
    k = _prev_k(a, i)
    if k is None:
        return {"skip": "no_prior_session"}
    pc = float(a["c"][k - 1])
    day = P.days[i]
    hold = hold or SIM.primary_hold()
    if entry == "close":
        E, S0, a_min, j = float(a["c"][k]), float(a["l"][k]), None, None
        if not E > S0:
            return {"skip": "no_risk"}
        ent = {"E": E, "S0": S0, "risk_pct": (E - S0) / E * 100}
    else:
        a_min, why = _minutes(P, r, i, mc, tally)
        if a_min is None:
            return {"skip": why}
        if entry == "ladder":
            ent = SIM.ladder_entry(a_min, day, pivot=pivot, pc=pc)
        else:
            ent = SIM.find_entry(a_min, day, orh_min=int(entry[3:]), pc=pc)
            if ent.get("ok") and ent["E"] < pivot:
                return {"skip": "under_pivot"}
        if not ent.get("ok"):
            return {"skip": ent.get("why") or "no_entry"}
        E, S0, j = ent["E"], ent["S0"], ent["j"]
    ext = SIM.extended_ok(E, pc, adr)
    if ext is None:
        return {"skip": "adr_unknown"}
    if not ext:
        return {"skip": "extended"}
    if wide:
        S0 = E * (1 - WIDE_STOP_ADR_MULT * adr / 100)
    else:
        ok = SIM.adr_ok(ent, adr, QR.STOP_ADR_MULT_BREAKOUT)
        if ok is None:
            return {"skip": "adr_unknown"}
        if not ok:
            return {"skip": "stop_wide"}
    return _settled(P, r, i, a_min, j, E, S0, hold, entry)


def _settled(P, r, i, a_min, j, E, S0, hold, entry) -> dict:
    D = P.daily(r)
    if a_min is None:
        k = kpos(P.row(r), i)
        day0 = {"px": None, "k": None, "reason": None, "low_min": float(P.row(r)["l"][k])}
        tr = SIM.hold_k(D, i, E, S0, day0, rth=lambda _t: None, days=hold["days"], frac=hold["frac"], ma=hold["ma"],
                        ma_kind=hold["ma_kind"], ma_fill=hold["ma_fill"], gone_px=hold["gone_px"], end_i=P.n - 1,
                        ma_gate_s0=hold.get("ma_gate_s0", False))
        st = SIM.settle(tr, factor_of=P.factor_of(r))
    else:
        st = SIM.run_trade(a_min, P.days[i], j, E, S0, D, i, end_i=P.n - 1, factor_of=P.factor_of(r), spec=hold)
    return {"skip": None, "E": E, "S0": S0, "entry": entry, "r": st["r"]["house"], "pct": st["net"]["house"],
            "r_zero": st["r"]["zero"], "pct_zero": st["net"]["zero"], "r_lab": st["r"]["lab"],
            "risk_pct": st["risk_pct"], "stop_out": st["stop_out"], "hold": st["hold"], "thin": st["thin_r"],
            "gone": st["gone"], "exit": st["exit"], "censored": st["censored"]}


def ep_trade(P: Panel, r: int, i: int, mc: MinuteCache, *, vol_rule: bool = True, hold: dict = None,
             tally: dict = None) -> dict:
    """His EP on session i: 1-minute ORH entry, K's volume rule (shares 04:00 -> break bar >= ADV over EP_ADV_N
    prior sessions), stop cap STOP_ADR_MULT_EP x ADR."""
    a = P.row(r)
    k = _prev_k(a, i)
    if k is None:
        return {"skip": "no_prior_session"}
    pc = float(a["c"][k - 1])
    adr = _f(QS.adr_pct_series(a["h"][:k], a["l"][:k], QR.ADR_N)[k - 1])
    adv = _f(QS.avg_shares_series(a["v"][:k], QR.EP_ADV_N)[k - 1])
    day = P.days[i]
    a_min, why = _minutes(P, r, i, mc, tally)
    if a_min is None:
        return {"skip": why}
    ent = SIM.find_entry(a_min, day, orh_min=SIM.ORH_MINUTES[0], pc=pc)
    if not ent.get("ok"):
        return {"skip": ent.get("why") or "no_entry"}
    ok, why = SIM.ep_ok(ent, pc=pc, adv=adv, vol_rule=vol_rule)
    if not ok:
        return {"skip": why, "vol_before": ent["vol_before"], "adv": adv}
    cap = SIM.adr_ok(ent, adr, QR.STOP_ADR_MULT_EP)
    if cap is None:
        return {"skip": "adr_unknown"}
    if not cap:
        return {"skip": "stop_wide"}
    out = _settled(P, r, i, a_min, ent["j"], ent["E"], ent["S0"], hold or SIM.primary_hold(), "orh1")
    out["adv"], out["vol_before"] = adv, ent["vol_before"]
    return out


def pace_full(a_min, adv) -> Optional[bool]:
    """The 20-minute pace twin through the tab's own engine (QS.ep_pace_read)."""
    if a_min is None:
        return None
    df = pd.DataFrame({"volume": a_min["v"]}, index=pd.to_datetime(a_min["t"], unit="ms"))
    return QS.ep_pace_read(df, adv, minutes=QR.EP_PACE_MIN)["full_by"]


# ── minute-b: EP events and their P-C draws ─────────────────────────────────────────────────────────────────────
def ep_events_and_draws(P: Panel, feat: dict, mc: MinuteCache, *, seed: int = SEED) -> dict:
    """Fix the EP events (the volume rule up to the break bar) and draw PLACEBO_PER_EVENT_STUDY same-day
    non-gappers past the price floor in the same ADR tercile."""
    rng = np.random.default_rng(seed + 1)
    ser = P.series()
    events, draws, fail_vol = [], {}, []
    by_day: dict = {}
    for g in feat["gappers"]:
        t = ep_trade(P, g["row"], g["i"], mc)
        if t.get("skip") in ("no_big_volume", "adv_unknown"):
            fail_vol.append(g)
            continue
        if t.get("skip") == "no_minutes":
            continue
        events.append(g)
        by_day.setdefault(g["i"], []).append(g)
    for i in sorted(by_day):
        pool = []
        for r, kt in P.by_day(i):
            if kt < 1 or not P.type_ok(r, i):
                continue
            a = P.row(r)
            if QS.gap_days(a["o"], a["c"], kt, lookback=1):
                continue
            pcl = _f(ser[r]["close"][kt - 1])
            if pcl is None or pcl < QR.PRICE_MIN:
                continue
            pool.append({"row": int(r), "symbol": P.name_of(r, i), "adr": _f(ser[r]["adr"][kt - 1])})
        cuts = tercile_cuts([p["adr"] for p in pool] + [g["adr"] for g in by_day[i]])
        for g in sorted(by_day[i], key=lambda x: (x["symbol"], x["row"])):
            tg = tercile_of(g["adr"], cuts)
            same = [p for p in pool if tercile_of(p["adr"], cuts) == tg]
            k = min(PLACEBO_PER_EVENT_STUDY, len(same))
            pick = sorted(rng.choice(len(same), size=k, replace=False).tolist()) if k else []
            draws[f"{g['day']}|{g['row']}"] = [same[j] for j in pick]
    return {"events": events, "fail_volume": fail_vol, "draws": draws}


def ep_placebo_trade(P: Panel, r: int, i: int, mc: MinuteCache, hold=None, tally: dict = None) -> dict:
    """EP P-C: the same ORH1 entry and 1.5 x ADR stop cap on a same-day non-gapper (no volume rule)."""
    a = P.row(r)
    k = _prev_k(a, i)
    if k is None:
        return {"skip": "no_prior_session"}
    pc = float(a["c"][k - 1])
    adr = _f(QS.adr_pct_series(a["h"][:k], a["l"][:k], QR.ADR_N)[k - 1])
    a_min, why = _minutes(P, r, i, mc, tally)
    if a_min is None:
        return {"skip": why}
    ent = SIM.find_entry(a_min, P.days[i], orh_min=SIM.ORH_MINUTES[0], pc=pc)
    if not ent.get("ok"):
        return {"skip": ent.get("why") or "no_entry"}
    cap = SIM.adr_ok(ent, adr, QR.STOP_ADR_MULT_EP)
    if cap is None:
        return {"skip": "adr_unknown"}
    if not cap:
        return {"skip": "stop_wide"}
    return _settled(P, r, i, a_min, ent["j"], ent["E"], ent["S0"], hold or SIM.primary_hold(), "orh1")


# ── analyze ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _ev_row(rec, t) -> dict:
    return dict(t, id=f"{rec['day']}|{rec['row']}", day=rec["day"], symbol=rec["symbol"], week=ST.week_key(rec["day"]))


def _tallies(basis: Optional[dict]) -> tuple:
    """(events, placebos, controls) tallies of a `basis` dict (None -> no counting). placebos = the matched P-C draws;
    controls = the other arms (breakout P-A / P-B, EP fail-volume P-A)."""
    if basis is None:
        return None, None, None
    return tuple(basis.setdefault(k, new_basis_tally()) for k in ("events", "placebos", "controls"))


def breakout_family(P, feat, mc, *, arm="primary", entry="ladder", hold=None, wide=False, basis=None) -> tuple:
    t_ev, t_pc, t_ctl = _tallies(basis)
    skips: dict = {}
    events, matched, pa = [], {}, {}
    pb = {}
    raw_days = {}
    for x in feat["candidates"]["primary"]:
        raw_days.setdefault(x["row"], set()).add(x["i"])
    for rec in feat["candidates"][arm]:
        t = breakout_trade(P, rec["row"], rec["i"], rec["pivot"], rec["adr"], mc, entry=entry, hold=hold, wide=wide,
                           tally=t_ev)
        if t.get("skip"):
            skips[t["skip"]] = skips.get(t["skip"], 0) + 1
            continue
        ev = _ev_row(rec, t)
        events.append(ev)
        dr = feat["draws"].get(ev["id"]) or {}
        rows = []
        for p in dr.get("pc", []):
            tp = breakout_trade(P, p["row"], rec["i"], p["pivot"], adr_prior(P, p["row"], rec["i"]), mc,
                                entry=entry, hold=hold, wide=wide, tally=t_pc)
            if not tp.get("skip"):
                rows.append(tp)
        matched[ev["id"]] = rows
        pa_rows = []
        for p in dr.get("pa", []):
            tp = breakout_trade(P, p["row"], rec["i"], p["pivot"], adr_prior(P, p["row"], rec["i"]), mc,
                                entry=entry, hold=hold, wide=wide, tally=t_ctl)
            if not tp.get("skip"):
                pa_rows.append(tp)
        pa[ev["id"]] = pa_rows
        j = rec["i"] + int(dr.get("pb_offset") or 0)
        ar = P.row(rec["row"])
        kj = kpos(ar, j) if 0 <= j < P.n else None
        if j != rec["i"] and kj is not None and kj >= 1 and j not in raw_days.get(rec["row"], ()):
            h20 = hi_prev(ar, kj)
            adr_b = adr_prior(P, rec["row"], j)
            if h20 is not None:
                tb = breakout_trade(P, rec["row"], j, h20, adr_b, mc, entry=entry, hold=hold, wide=wide, tally=t_ctl)
                if not tb.get("skip"):
                    pb[ev["id"]] = [tb]
    return events, matched, pa, pb, skips


def ep_family(P, feat, mc, epx, *, hold=None, filt=None, basis=None) -> tuple:
    t_ev, t_pc, t_ctl = _tallies(basis)
    skips: dict = {}
    events, matched, pa = [], {}, {}
    fails = {f"{g['day']}|{g['row']}" for g in epx["fail_volume"]}
    by_day_fail: dict = {}
    for g in epx["fail_volume"]:
        by_day_fail.setdefault(g["i"], []).append(g)
    for g in feat["gappers"]:
        key = f"{g['day']}|{g['row']}"
        if key in fails:
            skips["no_big_volume"] = skips.get("no_big_volume", 0) + 1
            continue
        if filt is not None and not filt(g):
            skips["twin_filter"] = skips.get("twin_filter", 0) + 1
            continue
        t = ep_trade(P, g["row"], g["i"], mc, hold=hold, tally=t_ev)
        if t.get("skip"):
            skips[t["skip"]] = skips.get(t["skip"], 0) + 1
            continue
        ev = _ev_row(g, t)
        events.append(ev)
        rows = []
        for p in epx["draws"].get(key, []):
            tp = ep_placebo_trade(P, p["row"], g["i"], mc, hold=hold, tally=t_pc)
            if not tp.get("skip"):
                rows.append(tp)
        matched[key] = rows
        pa_rows = []
        for f in by_day_fail.get(g["i"], [])[:1]:
            tp = ep_placebo_trade(P, f["row"], g["i"], mc, hold=hold, tally=t_ctl)
            if not tp.get("skip"):
                pa_rows.append(tp)
        pa[key] = pa_rows
    return events, matched, pa, skips


def fail_volume_basis(P: Panel, mc: MinuteCache, epx: dict) -> dict:
    """Information only (§14): the basis the frozen minute-b fail-volume rows (ep_events.json) were read on. Nothing is
    re-frozen; the rows stay as they are. -> the tally + the rows on the printed basis."""
    tally, printed = new_basis_tally(), []
    for g in epx["fail_volume"]:
        a_min = mc.get(P.name_of(g["row"], g["i"]), P.days[g["i"]], fetch=False)
        if a_min is None:
            continue
        _got, st = basis_of(P, g["row"], g["i"], a_min)
        tally[st] += 1
        if st == BASIS_RESCALED:
            printed.append({"symbol": P.name_of(g["row"], g["i"]), "day": P.days[g["i"]]})
    return dict(tally, printed_rows=printed)


def _twin(key, family, events, matched) -> dict:
    d = ST.per_event_delta(events, matched, "r")
    return {"key": key, "family": family, "n": len(events),
            "r_net": ST._mean(e["r"] for e in events), "delta": ST._mean(x["delta"] for x in d)}


def r1_bases(h, l, adr) -> tuple:
    """base.report's base on every bar k (vectorised): the LONGEST B in [R1_BASE_MIN, R1_BASE_MAX] whose window
    [k-B+1 .. k] ranges (max h / min l - 1) at most R1_BASE_ADR_MULT x ADR%(k). -> (B array, base-high array), 0 /
    NaN where none."""
    from numpy.lib.stride_tricks import sliding_window_view
    n = len(h)
    blen = np.zeros(n, dtype=np.int64)
    bhi = np.full(n, np.nan)
    lim = R1_BASE_ADR_MULT * np.asarray(adr, dtype=float)
    for B in range(R1_BASE_MAX, R1_BASE_MIN - 1, -1):
        if n < B:
            continue
        hi = np.full(n, np.nan)
        lo = np.full(n, np.nan)
        hi[B - 1:] = sliding_window_view(h, B).max(axis=1)
        lo[B - 1:] = sliding_window_view(l, B).min(axis=1)
        with np.errstate(invalid="ignore", divide="ignore"):
            ok = (lo > 0) & ((hi / lo - 1) * 100 <= lim) & (blen == 0)
        blen[ok] = B
        bhi[ok] = hi[ok]
    return blen, bhi


def replication_r1(P: Panel) -> dict:
    """base.report (information only): >= 50% in 50 days, ADR20 >= 3%, a 5-40-day base inside 2 x ADR, close
    entry on the close above the base high, LOD stop, SMA10 exit at the next open, no costs, <= R1_TO."""
    t0 = max(1, next((i for i, d in enumerate(P.days) if d >= WINDOW_FROM), P.n))
    t1 = max((i for i, d in enumerate(P.days) if d <= R1_TO), default=-1)
    hold = dict(SIM.primary_hold(), days=P.n + 1)
    ser = P.series()
    trades = []
    for r in sorted(ser):
        idx = P.idx(r)
        if not len(idx) or int(idx[-1]) < t0 or int(idx[0]) > t1:
            continue
        a = P.row(r)
        adr = ser[r]["adr"]
        blen, bhi = r1_bases(a["h"], a["l"], adr)
        last: dict = {}
        brk = np.flatnonzero((np.arange(len(idx)) >= 1) & (idx >= t0) & (idx <= t1))
        for kt in brk.tolist():
            k = kt - 1
            i = int(idx[kt])
            B, hi = int(blen[k]), _f(bhi[k])
            ad = _f(adr[k])
            if B == 0 or hi is None or ad is None or ad < R1_ADR_MIN or not a["c"][kt] > hi:
                continue
            st = k - B + 1
            if st - R1_MOVE_SESSIONS + 1 < 0 or not P.type_ok(r, i) or not dedupe_ok(last, r, i):
                continue
            hh, ll = a["h"][st - R1_MOVE_SESSIONS + 1:st + 1], a["l"][st - R1_MOVE_SESSIONS + 1:st + 1]
            if float(ll.min()) <= 0 or int(np.argmin(ll)) >= int(np.argmax(hh)) \
                    or (hh.max() / ll.min() - 1) * 100 < R1_MOVE_PCT:
                continue
            price = float(ser[r]["close"][k])
            if price < QR.PRICE_MIN:
                continue
            E, S0 = float(a["c"][kt]), float(a["l"][kt])
            if not E > S0:
                continue
            last[r] = i
            t = _settled(P, r, i, None, None, E, S0, hold, "close")
            trades.append({"day": P.days[i], "pct": t["pct_zero"], "gone": t["gone"], "price": price, "adr": ad})

    def mean(xs):
        return ST._mean(xs)
    by_year: dict = {}
    for t in trades:
        by_year.setdefault(t["day"][:4], []).append(t["pct"])
    ours = mean(t["pct"] for t in trades)
    out_only = mean(t["pct"] for t in trades if not t["gone"])
    lo3 = mean(t["pct"] for t in trades if t["price"] < R1_PRICE_LO)
    hi50 = mean(t["pct"] for t in trades if t["price"] > R1_PRICE_HI)
    a16 = mean(t["pct"] for t in trades if t["adr"] >= R1_ADR_HI)
    a34 = mean(t["pct"] for t in trades if R1_ADR_MID[0] <= t["adr"] <= R1_ADR_MID[1])
    read = "n/a" if ours is None else ("same sign" if (ours > 0) == (R1_CLAIM_PCT > 0) else "opposite")
    return {"key": "R1_base_report", "claim": f"+{R1_CLAIM_PCT}% a trade before costs; 2008 and 2022 negative; "
            f"edge in < ${R1_PRICE_LO:g} and ADR {R1_ADR_HI:g}%+",
            "ours": {"n": len(trades), "mean_pct": ours, "mean_pct_delisted_out": out_only,
                     "per_year": {y: {"n": len(v), "mean": mean(v), "sign": None if mean(v) is None else
                                      ("+" if mean(v) > 0 else "-")} for y, v in sorted(by_year.items())},
                     "under_3": lo3, "over_50": hi50, "adr_16_plus": a16, "adr_3_4": a34},
            "read": read}


def replication_r2(P: Panel, feat: dict) -> dict:
    """Stonks pt 2 (signs only): top-R2_TOP_N by the 3-month rate of change, his 30% prior move, SPY over its
    R2_SPY_EMA-EMA; daily entry at max(pivot, open), LOD stop vs the WIDE stop; day-3 partial vs none."""
    from chart_maps import ema_frames as EF
    rs = P.row_of(SPY)
    spy = P.row(rs) if rs is not None else None
    if spy is None:
        return {"key": "R2_stonks", "claim": "the breakout pays only with a wider stop and no day-3 partial",
                "ours": {"n": 0}, "read": "n/a"}
    ema = EF.ema_values([float(x) for x in spy["c"]], R2_SPY_EMA, R2_SPY_EMA)
    t0 = max(1, next((i for i, d in enumerate(P.days) if d >= WINDOW_FROM), P.n))
    res = {"lod": [], "wide": [], "partial": [], "none": []}
    last = {}
    for i in range(t0, P.n):
        prev = i - 1
        ks = kpos(spy, prev)
        if ks is None or ema[ks] is None or not spy["c"][ks] > ema[ks]:
            continue
        roc = []
        for r, k in P.by_day(prev):
            if not P.type_ok(r, prev) or k < R2_ROC_SESSIONS:
                continue
            a = P.row(r)
            if a["c"][k] * a["mult"][k] < QR.PRICE_MIN or not a["c"][k - R2_ROC_SESSIONS] > 0:
                continue
            roc.append((-(a["c"][k] / a["c"][k - R2_ROC_SESSIONS] - 1), P.name_of(r, prev), r, k))
        for _neg, _nm, r, k in sorted(roc)[:R2_TOP_N]:
            a = P.row(r)
            kt = kpos(a, i)
            if kt is None or not dedupe_ok(last, r, i):
                continue
            s = QS.setup_at(a, k)
            pv, ad = _f(s["pivot"]), _f(s["adr_pct"])
            if s["leg"]["ok"] is not True or pv is None or ad is None or not a["h"][kt] > pv:
                continue
            last[r] = i
            E = max(pv, float(a["o"][kt]))
            for key, S0, hold in (("lod", float(a["l"][kt]), SIM.primary_hold()),
                                  ("wide", E * (1 - WIDE_STOP_ADR_MULT * ad / 100), SIM.primary_hold()),
                                  ("partial", float(a["l"][kt]), SIM.primary_hold()),
                                  ("none", float(a["l"][kt]), dict(SIM.primary_hold(), days=P.n + 1))):
                if not E > S0:
                    continue
                res[key].append(_settled(P, r, i, None, None, E, S0, hold, "daily")["pct_zero"])
    m = {k: ST._mean(v) for k, v in res.items()}
    d_wide = None if m["wide"] is None or m["lod"] is None else m["wide"] - m["lod"]
    d_part = None if m["none"] is None or m["partial"] is None else m["none"] - m["partial"]
    if d_wide is None or d_part is None:
        read = "n/a"
    else:
        read = "same sign" if (d_wide > 0 and d_part > 0) else "opposite"
    return {"key": "R2_stonks", "claim": "the breakout pays only with a wider stop and no day-3 partial",
            "ours": {"n": len(res["lod"]), "mean_pct": m, "wide_minus_lod": d_wide, "none_minus_partial": d_part},
            "read": read}


def analyze(P: Panel, feat: dict, mc: MinuteCache, epx: dict) -> dict:
    res = {"study": STUDY, "families": {}, "extra": {}, "twins": [], "replications": [], "limits": list(LIMITS),
           "basis": {"breakout": {}, "ep": {}}}
    ev, mt, pa, pb, sk = breakout_family(P, feat, mc, basis=res["basis"]["breakout"])
    blk, extra = ST.family_numbers(ev, mt, pa, oos_from=feat["oos_from"]["breakout"] or "9999",
                                   family_m=FAMILY_M, n_candidates=feat["breakout"]["primary"]["n"], skips=sk)
    res["families"]["breakout"] = blk
    res["extra"]["breakout"] = dict(extra, pb_delta=ST._mean(x["delta"] for x in ST.per_event_delta(ev, pb, "r")))
    eev, emt, epa, esk = ep_family(P, feat, mc, epx, basis=res["basis"]["ep"])
    res["basis"]["ep"]["fail_volume"] = fail_volume_basis(P, mc, epx)
    blk, extra = ST.family_numbers(eev, emt, epa, oos_from=feat["oos_from"]["ep"] or "9999", family_m=FAMILY_M,
                                   n_candidates=feat["ep"]["gappers"], skips=esk)
    res["families"]["ep"] = blk
    res["extra"]["ep"] = extra
    # twins — no word
    for key, kw in (("entry_orh1", {"entry": "orh1"}), ("entry_orh5", {"entry": "orh5"}),
                    ("entry_orh30", {"entry": "orh30"}), ("entry_close", {"entry": "close"}),
                    ("stop_wide_2adr", {"wide": True})):
        e, m, _pa, _pb, _sk = breakout_family(P, feat, mc, **kw)
        res["twins"].append(_twin(key, "breakout", e, m))
    for key, h in SIM.hold_twins().items():
        e, m, _pa, _pb, _sk = breakout_family(P, feat, mc, hold=h)
        res["twins"].append(_twin(f"hold_{key}", "breakout", e, m))
        e2, m2, _p2, _s2 = ep_family(P, feat, mc, epx, hold=h)
        res["twins"].append(_twin(f"hold_{key}", "ep", e2, m2))
    for arm in ("must", "ungated"):
        e, m, _pa, _pb, _sk = breakout_family(P, feat, mc, arm=arm)
        res["twins"].append(_twin(f"arm_{arm}", "breakout", e, m))
    res["twins"].append({"key": "cost_zero", "family": "breakout", "n": len(ev),
                         "r_net": ST._mean(e["r_zero"] for e in ev), "delta": None})
    res["twins"].append({"key": "cost_lab", "family": "breakout", "n": len(ev),
                         "r_net": ST._mean(e["r_lab"] for e in ev), "delta": None})
    ser = P.series()

    def _prior(g, fn):
        a = P.row(g["row"])
        k = kpos(a, g["i"]) - 1
        return fn(a, k)

    ep_twins = {
        "ep_pace": lambda g: pace_full(_minutes(P, g["row"], g["i"], mc)[0],
                                       _f(QS.avg_shares_series(P.row(g["row"])["v"], QR.EP_ADV_N)
                                          [kpos(P.row(g["row"]), g["i"]) - 1])) is True,
        "ep_no_prior_gap": lambda g: _prior(g, lambda a, k: not QS.gap_days(a["o"], a["c"], k,
                                                                             lookback=QR.EP_PRIOR_LOOKBACK)),
        "ep_rested": lambda g: _prior(g, lambda a, k: (_f(ser[g["row"]]["g3"][k]) or 0) < QR.LEG_MIN_PCT),
        "ep_dvol_floor": lambda g: _prior(g, lambda a, k: (_f(ser[g["row"]]["dv"][k]) or 0) >= QR.DVOL_MIN),
    }
    for key, fn in ep_twins.items():
        e, m, _p, _s = ep_family(P, feat, mc, epx, filt=fn)
        res["twins"].append(_twin(key, "ep", e, m))
    res["replications"] = [replication_r1(P), replication_r2(P, feat)]
    return res


MEASURED_FAMILY_KEYS = ("word", "n_candidates", "n", "weeks", "symbols", "r_net", "pct_net", "delta", "delta_pct",
                        "win_pct", "stop_pct", "median_pct", "hold_median", "longest_losing_streak", "skips",
                        "halves", "minus_top", "risk_terciles", "flags")
MEASURED_KEYS = ("study", "run_date", "window", "frozen_sha12", "families", "twins", "replications", "limits")


def _clean(x):
    """NaN / inf -> None, numpy -> python, tuples -> lists (the measured json is allow_nan=False)."""
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if isinstance(x, (int, np.integer)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        v = float(x)
        return v if math.isfinite(v) else None
    return x


def measured(results: dict, *, run_date: str, window: list, sha12: str) -> dict:
    fams = {k: {f: results["families"][k][f] for f in MEASURED_FAMILY_KEYS} for k in ("breakout", "ep")}
    return _clean({"study": STUDY, "run_date": run_date, "window": list(window), "frozen_sha12": sha12,
                   "families": fams, "twins": [{k: t[k] for k in ("key", "family", "n", "r_net", "delta")}
                                               for t in results["twins"]],
                   "replications": [{k: r[k] for k in ("key", "claim", "ours", "read")}
                                    for r in results["replications"]],
                   "limits": list(results["limits"])})


def basis_lines(b: Optional[dict]) -> list:
    """The §14 basis counts of one family: events / placebos / controls (as-is, rescaled, refused, no RTH bar)."""
    if not b:
        return ["basis (§14): not in this results.json"]
    out = []
    for grp in ("events", "placebos", "controls", "fail_volume"):
        t = b.get(grp)
        if t is None:
            continue
        line = (f"basis (§14) {grp}: as-is {t.get(BASIS_AS_IS, 0)} · rescaled {t.get(BASIS_RESCALED, 0)} · refused "
                f"{t.get(BASIS_REFUSED, 0)} · no RTH bar {t.get(BASIS_NO_RTH, 0)}")
        if grp == "fail_volume":
            rows = t.get("printed_rows") or []
            syms = sorted({x["symbol"] for x in rows})
            line += f" · on the printed basis {len(rows)} rows ({', '.join(syms) or 'none'})"
        out.append(line)
    return out


def results_txt(m: dict, results: dict) -> str:
    def ci(x):
        return "n/a" if not x else f"[{x[0]:+.3f}, {x[1]:+.3f}]"

    def num(x, fmt="+.3f"):
        return "n/a" if x is None else format(x, fmt)

    out = [f"Qullamaggie study {m['study']} · run {m['run_date']} · window {m['window'][0]} -> {m['window'][1]} · "
           f"frozen {m['frozen_sha12']}", ""]
    for fam in ("breakout", "ep"):
        b = m["families"][fam]
        ex = results.get("extra", {}).get(fam, {})
        out += [f"== {fam.upper()}: {b['word']} ==",
                f"candidates {b['n_candidates']} · events {b['n']} · weeks {b['weeks']} · symbols {b['symbols']}",
                f"R net {num(b['r_net']['mean'])} {ci(b['r_net']['ci'])} · % net {num(b['pct_net']['mean'])} "
                f"{ci(b['pct_net']['ci'])}",
                f"Δ R {num(b['delta']['mean'])} week {ci(b['delta']['ci_week'])} symbol {ci(b['delta']['ci_symbol'])}"
                f" · Δ % net {num(b['delta_pct']['mean'])} week {ci(b['delta_pct']['ci_week'])}",
                f"median % {num(b['median_pct'])} · win {num(b['win_pct'], '.1f')}% · stop-out "
                f"{num(b['stop_pct'], '.1f')}% · median hold {b['hold_median']} · longest losing streak "
                f"{b['longest_losing_streak']}",
                f"$ per $100 risked {num(ex.get('usd_per_100_risked'), '+.2f')} · before-costs R "
                f"{num(ex.get('before_costs_r'))} · thin {num(ex.get('thin_share'), '.3f')} · gone "
                f"{num(ex.get('gone_share'), '.3f')}",
                f"skips {b['skips']} · flags {b['flags']} · failed clauses {ex.get('failed')}"]
        out += basis_lines((results.get("basis") or {}).get(fam)) + [""]
    out.append("Twins (no word):")
    for t in m["twins"]:
        out.append(f"  {t['family']:8s} {t['key']:22s} n {t['n']:5d} · R net {num(t['r_net'])} · Δ {num(t['delta'])}")
    out += ["", "Replications (information only — no word, no STOP):"]
    for r in m["replications"]:
        out.append(f"  {r['key']}: {r['read']} · claim: {r['claim']} · ours: {json.dumps(r['ours'], default=str)}")
    out += ["", "Published 2021-01; published price/volume signals lose about half out of sample (McLean & Pontiff).",
            "", "Limits:"] + [f"  - {x}" for x in m["limits"]]
    return "\n".join(out) + "\n"


# ── data stages ─────────────────────────────────────────────────────────────────────────────────────────────────
def map_dates(days: list) -> list:
    """The first session of every TYPE_MAP_EVERY_MONTHS-th month in the store, oldest first."""
    out, seen = [], set()
    for d in days:
        y, m = int(d[:4]), int(d[5:7])
        key = (y * 12 + m - 1) // TYPE_MAP_EVERY_MONTHS
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out


def stage_fetch(out: Path, *, days_fn=None, cache=None, until: Optional[str] = None) -> dict:
    """Grouped days + point-in-time type maps + splits into /out/cache (resumable). Prints calls, fails, seconds."""
    t_start = time.time()
    cache = cache or RD.Cache(out)
    if days_fn is None:
        days, _ = RD.session_days(end=until)
    else:
        days = days_fn()
    days = [d for d in days if d >= FETCH_FROM and (until is None or d <= until)]
    (out / "cache").mkdir(parents=True, exist_ok=True)
    (out / "cache" / "days.json").write_text(json.dumps(days), encoding="utf-8")
    maps, map_fail = [], []
    for d in map_dates(days):
        t, f, complete, _calls = cache.types(d)
        if not complete:
            map_fail.append(d)
        maps.append({"date": d, "types": t, "figi": f})
    splits, split_fail = [], []
    for y in sorted({int(d[:4]) for d in days}):
        rows, complete, _calls = cache.splits(y, days[-1] if days else None)
        splits += rows
        if not complete:
            split_fail.append(y)
    missing = [d for d in days if cache.grouped(d) is None]
    rep = {"days": len(days), "maps": len(maps), "maps_incomplete": map_fail, "splits": len(splits),
           "splits_incomplete": split_fail, "grouped_missing": missing, "calls": dict(cache.stats),
           "seconds": round(time.time() - t_start, 1)}
    _log(f"fetch: {_jdump(rep)}")
    return rep


def load_panel(out: Path, *, cache=None) -> Panel:
    """Build the store from /out/cache (offline): keep = every ticker typed CS/ADRC in any map + QQQ + SPY."""
    cache = cache or RD.Cache(out, offline=True)
    days = json.loads((out / "cache" / "days.json").read_text(encoding="utf-8"))
    maps = []
    for d in map_dates(days):
        t, f, _complete, _ = cache.types(d)
        maps.append({"date": d, "types": t, "figi": f})
    splits = []
    for y in sorted({int(d[:4]) for d in days}):
        rows, _c, _ = cache.splits(y, days[-1] if days else None)
        splits += rows
    keep = {t for m in maps for t, ty in m["types"].items() if ty in QR.STORE_TYPES} | {QR.MARKET_SYMBOL, SPY}
    store = RD.build_store(cache, days, keep)
    store, _rep = RD.stitch_renames(store, maps, splits)
    store.splits = splits
    return Panel(store, maps, splits)


# ── CLI ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def run_stage(stage: str, out: Path, *, now: datetime, root: Path = REPO, panel: Panel = None,
              minute_loader: Callable = None, days_fn=None, cache=None) -> int:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if refuse_now(now):
        _log(f"{stage}: refused — 09:30-16:00 ET on a weekday (heavy research never runs in market hours)")
        return Exit.REFUSED
    t_start = time.time()
    if stage == "fetch":
        stage_fetch(out, days_fn=days_fn, cache=cache)
        return Exit.OK
    if stage == "precount":
        P = panel or load_panel(out)
        feat = precount(P)
        (out / "features.json").write_text(_jdump(_clean(feat)), encoding="utf-8")
        (out / "precount.md").write_text(precount_md(feat), encoding="utf-8")
        _log(f"precount: {feat['budget']} · {round(time.time() - t_start, 1)}s")
        return Exit.OK
    if stage == "freeze":
        m = freeze(out, root)
        _log(f"freeze: {len(m)} files · sha12 {frozen_sha12(out)} — STOP: report the 1-minute budget (HIS CALL #38)")
        return Exit.OK
    ok, bad = freeze_ok(out, root)
    if not ok:
        _log(f"{stage}: freeze mismatch {bad} — exit {Exit.SHA}")
        return Exit.SHA
    feat = json.loads((out / "features.json").read_text(encoding="utf-8"))
    mc = MinuteCache(out, minute_loader)
    if stage == "minute-a":
        P = panel or load_panel(out)
        cand, plac = minute_keys_a(P, feat)
        for s, d in cand + plac:
            mc.get(s, d)
        share = missing_share(mc, cand)
        rep = {"candidates": len(cand), "placebos": len(plac), "missing_pct": round(share, 2), "calls": mc.stats,
               "seconds": round(time.time() - t_start, 1)}
        (out / "minute_a.json").write_text(_jdump(rep), encoding="utf-8")
        if minute_stop(share):
            (out / "minute_stop.md").write_text(
                f"STOP: {share:.2f}% of candidates lack 1-minute bars (> {MINUTE_MISSING_STOP_PCT}%). Nothing dropped "
                "silently — report to the main session.\n", encoding="utf-8")
            _log(f"minute-a: STOP {_jdump(rep)}")
            return Exit.MINUTE_STOP
        _log(f"minute-a: {_jdump(rep)}")
        return Exit.OK
    if stage == "minute-b":
        P = panel or load_panel(out)
        epx = ep_events_and_draws(P, feat, mc)
        keys = sorted({(p["symbol"], g["day"]) for g in epx["events"]
                       for p in epx["draws"].get(f"{g['day']}|{g['row']}", [])})
        for s, d in keys:
            mc.get(s, d)
        (out / "ep_events.json").write_text(_jdump(_clean(epx)), encoding="utf-8")
        _log(f"minute-b: events {len(epx['events'])} · fail volume {len(epx['fail_volume'])} · fetches {len(keys)}")
        return Exit.OK
    if stage == "analyze":
        P = panel or load_panel(out)
        epx = json.loads((out / "ep_events.json").read_text(encoding="utf-8"))
        res = analyze(P, feat, mc, epx)
        res["window"] = feat["window"]
        (out / "results.json").write_text(_jdump(_clean(res)), encoding="utf-8")
        _log(f"analyze: breakout {res['families']['breakout']['word']} · ep {res['families']['ep']['word']} · "
             f"{round(time.time() - t_start, 1)}s")
        return Exit.OK
    if stage == "render":
        res = json.loads((out / "results.json").read_text(encoding="utf-8"))
        m = measured(res, run_date=now.astimezone(ET).date().isoformat(), window=res["window"],
                     sha12=frozen_sha12(out))
        (out / "qullamaggie_measured.json").write_text(json.dumps(m, indent=1, allow_nan=False), encoding="utf-8")
        (out / "qullamaggie_results.txt").write_text(results_txt(m, res), encoding="utf-8")
        _log("render: qullamaggie_measured.json + qullamaggie_results.txt")
        return Exit.OK
    _log(f"unknown stage {stage}")
    return Exit.FAIL


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m scripts.qullamaggie_study")
    ap.add_argument("stage", choices=STAGES)
    ap.add_argument("--out", required=True)
    ap.add_argument("--now", default=None, help="ISO time (tests / replays); default = now ET")
    args = ap.parse_args(argv)
    return run_stage(args.stage, Path(args.out), now=_now(args.now))


if __name__ == "__main__":
    sys.exit(main())
