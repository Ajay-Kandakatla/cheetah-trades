"""Resilience traits study (2026-12-07) - DATA: constants, bars, calendar, legs,
tiles, renames, split check. Read-only research; nothing is served.

Design: <scratchpad>/resil_traits/study/design.md, sections 3.0-3.2 and 3.13.
Every number this study types is in the 3.0 table; every other constant is
imported by name from the engine that owns it (never retyped).
"""
from __future__ import annotations

import gzip
import json
import math
import os
import time
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

import numpy as np

from chart_maps import drop10_tab as D10
from chart_maps import high_beta_tab as HB
from chart_maps import resiliency_tab as RES
from chart_maps.gajjala import constants as GC
from rotation import tracker as RT
from scripts import high_beta_study as HBS
from scripts import resiliency_study as RS
from scripts.explosive_study import MIN_BUCKET_N
from sepa import beta as BETA
from sepa import massive_fundamentals as MF
from sepa import prices
from sepa import symbols
from setups import episodic_pivot as EP
from short_interest import ssr_corp as SC
from supply_demand import hot_pullback as HP
from trading import safety_floor as SF

ET = ZoneInfo("America/New_York")

# ---------------------------------------------------------------------------
# 3.0 constants - imported by name
# ---------------------------------------------------------------------------
STUDY = "resil_traits_2026_12_07"
SCRIPT = "backend/scripts/resil_traits_study.py"
ARTIFACT = "backend/scripts/resil_traits_measured.json"
PREREG = "docs/research/resil_traits_2026_12_07_prereg.md"
BENCH = RES.BENCH
QQQ = HB.QQQ_ETF
BETA_N = BETA.BETA_LOOKBACK
SIGMA_N = RES.VOL_AVG_BARS
FEATURE_END_OFFSET = HBS.FEATURE_END_OFFSET
RET_3M = RT.WINDOW_MED
RET_6M = 2 * RT.WINDOW_MED
RET_12M = BETA.BETA_LOOKBACK
H_FWD = (2 * RT.WINDOW_FAST, RT.WINDOW_SHORT, 8 * RT.WINDOW_FAST, RT.WINDOW_MED)
H_PRIMARY = RT.WINDOW_SHORT
MIN_PRICE = SF.MIN_SHARE_PRICE
MIN_DVOL = HP.MIN_DOLLAR_VOL_USD
TYPES_OK = GC.SCAN_INSTRUMENT_TYPES
PRECRASH_DROP_PCT = D10.THRESHOLD_PCT
PRECRASH_LOOKBACK = RT.WINDOW_SHORT
PIN_MIN_SESSIONS = RT.WINDOW_FAST
JUMP_SENS = {"episodic_pivot_gap": EP._MIN_GAP_PCT, "drop10": D10.THRESHOLD_PCT,
             "gg_scanner": GC.SCAN_MIN_CHANGE_PCT}
DRAWS = RS.DRAWS_DEFAULT
CI_PCT = RS.CI_PCT
BLOCK = HBS.BLOCK_LEN
BETA_BINS = RS.BETA_BINS
SIGMA_BINS = RS.SIGMA_BINS
MIN_SESSIONS = MIN_BUCKET_N
SPLITS_URL = SC.BASE_URL + SC.SPLITS_PATH
SPLITS_PAGE_LIMIT = SC.CA_PAGE_LIMIT
SPLITS_MAX_PAGES = GC.TYPES_MAX_PAGES
TYPES_PAGE_LIMIT = GC.TYPES_PAGE_LIMIT
TYPES_MAX_PAGES = GC.TYPES_MAX_PAGES
CACHE_TOL_PCT = D10.PREV_CLOSE_TOL_PCT
PRICE_TRAITS = ("beta_low", "sigma_low", "cap_large", "dvol_high", "ret3m_high", "ret6m_high",
                "ret12m_high", "rs_high", "near_high", "stage2", "tt_pass")
FUND_TRAITS = ("net_cash_pos", "fcf_pos", "both_cash_pos")

# The numbers this study types (design 3.0 table) - nothing else.
TIERS = {"pullback": 5.0, "correction": 10.0, "bear": 20.0}
PRIMARY_TIER = "correction"
BOOK_DD_MULTS = (2.0, 2.5, 3.0)
BOOK_NEAR_HIGH_PCT = 15.0
BOOK_OFF_RADAR_PCT = 60.0
TERCILES = 3
RS_GATE = 70
FETCH_FROM = "2020-12-01"
SEED = 20261207

GROUPED_URL = "https://api.massive.com/v2/aggs/grouped/locale/us/market/stocks/{d}"
GROUPED_PARAMS = {"adjusted": "true", "include_otc": "false"}
REF_TICKERS_URL = "https://api.massive.com/v3/reference/tickers"

# the stocks the owner named (design 3.12 / 5.1) - symbols, not thresholds
WATCH = ("BE", "AXTI", "AAOI", "LQDA")


class GateError(RuntimeError):
    """A data gate failed (validation or completeness): the stage stops."""


# ---------------------------------------------------------------------------
# HTTP (read-only; the key is a param only, never logged)
# ---------------------------------------------------------------------------
def _key(key=None) -> str:
    if key is not None:
        return key
    from massive_keys import stocks_key
    return stocks_key() or ""


def _get(url, params, *, http=None, timeout=60):
    """GET with the fundamentals module's retry rule. -> (status, body|None, err|None)."""
    http = http or prices._http()
    status, err = None, None
    for attempt in range(MF.MAX_ATTEMPTS):
        try:
            r = http.get(url, params=params, timeout=timeout)
        except Exception as exc:                                   # noqa: BLE001
            return None, None, prices._scrub_key(exc)
        status = r.status_code
        if status == 200:
            try:
                return status, (r.json() or {}), None
            except Exception as exc:                               # noqa: BLE001
                return status, None, prices._scrub_key(exc)
        if status in MF.RETRY_STATUSES and attempt + 1 < MF.MAX_ATTEMPTS:
            time.sleep(MF.BACKOFF_SEC * (2 ** attempt))
            continue
        err = f"HTTP {status}"
        break
    return status, None, err


def _finite_pos(x) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def parse_grouped(body: dict) -> dict:
    """{TICKER: (o, h, l, c, v)}; a bar with a non-finite field, or a zero
    close / open / volume (the `_fetch_massive` guard), is dropped."""
    out = {}
    for x in (body or {}).get("results") or []:
        t = (x or {}).get("T")
        if not t:
            continue
        vals = [_finite_pos(x.get(k)) for k in ("o", "h", "l", "c", "v")]
        if any(v is None for v in vals):
            continue
        o, h, l, c, v = vals
        if c <= 0 or o <= 0 or v <= 0:
            continue
        out[str(t)] = (o, h, l, c, v)
    return out


def fetch_grouped(day: str, *, http=None, key=None) -> Optional[dict]:
    k = _key(key)
    if not k:
        return None
    status, body, err = _get(GROUPED_URL.format(d=day), {**GROUPED_PARAMS, "apiKey": k}, http=http)
    if body is None:
        return None
    return parse_grouped(body)


def fetch_type_map_asof(date_iso=None, *, http=None, key=None, max_pages=TYPES_MAX_PAGES) -> tuple:
    """`scanner.fetch_type_map`'s loop, plus `date=` and each row's
    `share_class_figi`. -> (types {MASSIVE_TICKER: type}, figi {TICKER: figi|None},
    complete, calls)."""
    k = _key(key)
    if not k:
        return {}, {}, False, 0
    http = http or prices._http()
    types, figi = {}, {}
    url = REF_TICKERS_URL
    params = {"market": "stocks", "active": "true", "limit": TYPES_PAGE_LIMIT, "apiKey": k}
    if date_iso:
        params["date"] = date_iso
    calls = 0
    while url and calls < max_pages:
        calls += 1
        try:
            r = http.get(url, params=params, timeout=30)
        except Exception as exc:                                   # noqa: BLE001
            _ = prices._scrub_key(exc)
            return types, figi, False, calls
        if r.status_code != 200:
            return types, figi, False, calls
        body = r.json() or {}
        for it in body.get("results") or []:
            t = str((it or {}).get("ticker") or "").strip().upper()
            if t and it.get("type"):
                types[t] = str(it["type"])
                figi[t] = it.get("share_class_figi") or None
        url = body.get("next_url")
        params = {"apiKey": k}
    return types, figi, url is None, calls


def fetch_splits_range(since_iso, until_iso, *, http=None, key=None) -> tuple:
    """Every split executed in [since, until]. -> (rows, complete, calls)."""
    k = _key(key)
    if not k:
        return [], False, 0
    url = SPLITS_URL
    params = {"execution_date.gte": since_iso, "execution_date.lte": until_iso, "order": "asc",
              "limit": SPLITS_PAGE_LIMIT, "apiKey": k}
    rows, calls = [], 0
    while url and calls < SPLITS_MAX_PAGES:
        calls += 1
        status, body, err = _get(url, params, http=http, timeout=30)
        if body is None:
            return rows, False, calls
        for x in body.get("results") or []:
            fr, to = _finite_pos((x or {}).get("split_from")), _finite_pos((x or {}).get("split_to"))
            if x.get("ticker") and fr and to and fr != to:
                rows.append({"ticker": str(x["ticker"]).upper(),
                             "execution_date": str(x.get("execution_date"))[:10],
                             "split_from": fr, "split_to": to})
        url = body.get("next_url")
        params = {"apiKey": k}
    return rows, url is None, calls


def session_days(key=None, start=FETCH_FROM, end=None) -> tuple:
    """ONE `_fetch_massive(BENCH, ...)` call; its dates are the calendar.
    -> (days, closes)."""
    df = prices._fetch_massive(BENCH, "max", start=start, end=end)
    if df is None or len(df) == 0:
        return [], []
    days = RS.frame_days(df)
    closes = [float(c) for c in df["close"].to_numpy()]
    return days, closes


# ---------------------------------------------------------------------------
# file cache
# ---------------------------------------------------------------------------
class Cache:
    def __init__(self, root, offline=False, *, http=None, key=None):
        self.root = Path(root)
        self.offline = offline
        self.http = http
        self.key = key
        self.stats = {"grouped_hit": 0, "grouped_fetch": 0, "grouped_fail": 0,
                      "types_calls": 0, "splits_calls": 0}
        for sub in ("grouped", "types", "splits"):
            (self.root / "cache" / sub).mkdir(parents=True, exist_ok=True)

    def _gpath(self, day):
        return self.root / "cache" / "grouped" / f"{day}.json.gz"

    def grouped(self, day) -> Optional[dict]:
        p = self._gpath(day)
        if p.exists():
            self.stats["grouped_hit"] += 1
            with gzip.open(p, "rt", encoding="utf-8") as fh:
                return {k: tuple(v) for k, v in json.load(fh).items()}
        if self.offline:
            return None
        got = fetch_grouped(day, http=self.http, key=self.key)
        if got is None:
            self.stats["grouped_fail"] += 1
            return None
        self.stats["grouped_fetch"] += 1
        tmp = p.with_suffix(".tmp")
        with gzip.open(tmp, "wt", encoding="utf-8") as fh:
            json.dump(got, fh)
        os.replace(tmp, p)
        return got

    def types(self, date_iso=None) -> tuple:
        p = self.root / "cache" / "types" / f"{date_iso or 'today'}.json"
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            return d["types"], d["figi"], d["complete"], 0
        if self.offline:
            return {}, {}, False, 0
        t, f, complete, calls = fetch_type_map_asof(date_iso, http=self.http, key=self.key)
        self.stats["types_calls"] += calls
        if complete:
            p.write_text(json.dumps({"types": t, "figi": f, "complete": True}), encoding="utf-8")
        return t, f, complete, calls

    def splits(self, year: int, until_iso: Optional[str] = None) -> tuple:
        p = self.root / "cache" / "splits" / f"{year}.json"
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            return d["rows"], d["complete"], 0
        if self.offline:
            return [], False, 0
        since = max(f"{year}-01-01", FETCH_FROM)
        until = f"{year}-12-31" if until_iso is None else min(f"{year}-12-31", until_iso)
        rows, complete, calls = fetch_splits_range(since, until, http=self.http, key=self.key)
        self.stats["splits_calls"] += calls
        if complete:
            p.write_text(json.dumps({"rows": rows, "complete": True}), encoding="utf-8")
        return rows, complete, calls


# ---------------------------------------------------------------------------
# the store (3.13)
# ---------------------------------------------------------------------------
@dataclass
class Store:
    tickers: list
    days: list
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray  # noqa: E741
    c: np.ndarray
    v: np.ndarray
    rows_for: dict = field(default_factory=dict)
    row_tickers: list = field(default_factory=list)
    maps: list = field(default_factory=list)
    splits: list = field(default_factory=list)

    def __post_init__(self):
        self.index = {d: i for i, d in enumerate(self.days)}


def empty_store(tickers, days) -> Store:
    n, m = len(tickers), len(days)
    arr = lambda: np.full((n, m), np.nan, dtype=np.float32)       # noqa: E731
    st = Store(list(tickers), list(days), arr(), arr(), arr(), arr(), arr())
    st.rows_for = {t: [(0, m - 1, i)] for i, t in enumerate(tickers)}
    st.row_tickers = [(t,) for t in tickers]
    return st


def build_store(cache, days, keep) -> Store:
    tickers = sorted({str(t).upper() for t in keep})
    st = empty_store(tickers, days)
    pos = {t: i for i, t in enumerate(tickers)}
    missing = []
    for d_i, d in enumerate(days):
        g = cache.grouped(d)
        if g is None:
            missing.append(d)
            continue
        for t, bar in g.items():
            r = pos.get(t)
            if r is None:
                continue
            st.o[r, d_i], st.h[r, d_i], st.l[r, d_i], st.c[r, d_i], st.v[r, d_i] = bar
    st.missing_days = missing
    return st


def row_of(store, ticker, day_index) -> Optional[int]:
    for a, b, r in store.rows_for.get(str(ticker).upper(), ()):
        if a <= day_index <= b:
            return r
    return None


def _has(store, r, i) -> bool:
    return r is not None and 0 <= i < len(store.days) and bool(np.isfinite(store.c[r, i]))


def _move_to_new_row(store, src, upto) -> int:
    """Move sessions [0, upto] of row `src` into a NEW row (appended); every
    `rows_for` segment of `src` that ends by `upto` points at the new row,
    one that straddles it is cut in two. -> the new row index."""
    N = store.c.shape[0]
    for name in ("o", "h", "l", "c", "v"):
        arr = getattr(store, name)
        add = np.full((1, arr.shape[1]), np.nan, dtype=arr.dtype)
        add[0, :upto + 1] = arr[src, :upto + 1]
        arr[src, :upto + 1] = np.nan
        setattr(store, name, np.vstack([arr, add]))
    store.tickers.append(store.tickers[src])
    store.row_tickers.append(tuple(store.row_tickers[src]))
    for t, segs in list(store.rows_for.items()):
        if not any(r == src for _, _, r in segs):
            continue
        new = []
        for s0, s1, r in segs:
            if r != src or s0 > upto:
                new.append((s0, s1, r))
            elif s1 <= upto:
                new.append((s0, s1, N))
            else:
                new += [(s0, upto, N), (upto + 1, s1, src)]
        store.rows_for[t] = new
    return N


def _rebase_mult(splits_of_b, after_day, before_day=None) -> float:
    """prod(split_from / split_to) over the new ticker's splits executed after
    the switch day (and before the map that stops carrying the company under
    it): the factor that puts the old ticker's bars on the new ticker's basis."""
    f = 1.0
    for s in splits_of_b:
        d = str(s.get("execution_date") or "")[:10]
        if d > after_day and (before_day is None or d < before_day):
            f *= float(s["split_from"]) / float(s["split_to"])
    return f


def stitch_renames(store, maps, splits=()) -> tuple:
    """One row per company across a ticker change (design 3.1, C8). `maps` =
    [{"date", "types", "figi"}] ascending; `splits` = the split table already
    fetched (`fetch_splits_range` rows). -> (store, report).

    Fixes 2026-12-07 (audit): (1) the old ticker's bars are put on the basis of
    the new ticker's splits executed after the switch day BEFORE the scale
    check (WSTG->CLMB, ERJ->EMBJ); (2) the overlap test reads the old row only
    on sessions e+1 .. the later map's session, and when the old string is
    reused after that (FB from 2025-06-26) the company gets its own new row."""
    maps = sorted(maps, key=lambda m: m["date"])
    store.maps = maps
    report = {"links": [], "not_linked": {"gap": 0, "overlap": 0, "scale": 0, "no_figi": 0,
                                          "no_row": 0}, "rebased": 0, "own_row": 0}
    n = len(store.days)
    by_t = {}
    for s in splits or ():
        by_t.setdefault(str(s.get("ticker") or "").upper(), []).append(s)
    # figi -> [(map_i, ticker)] in map order
    seen = {}
    no_figi = set()
    for mi, m in enumerate(maps):
        for t, f in (m.get("figi") or {}).items():
            if (m.get("types") or {}).get(t) not in TYPES_OK:
                continue
            if not f:
                no_figi.add(t)
                continue
            seen.setdefault(f, []).append((mi, str(t).upper()))
    report["not_linked"]["no_figi"] = len(no_figi)
    cands = []
    for f, occ in seen.items():
        for (mi, a), (mj, b) in zip(occ, occ[1:]):
            if a != b:
                cands.append((maps[mj]["date"], a, b, f, mj))
    for later_date, a, b, f, mj in sorted(cands):
        later_i = next((i for i, d in enumerate(store.days) if d >= later_date), n)
        e = None
        for i in range(min(later_i, n) - 1, -1, -1):
            if _has(store, row_of(store, a, i), i):
                e = i
                break
        if e is None:
            report["not_linked"]["no_row"] += 1
            continue
        R = row_of(store, a, e)
        rb = row_of(store, b, e + 1) if e + 1 < n else None
        if rb is None or not _has(store, rb, e + 1):
            report["not_linked"]["gap"] += 1
            continue
        rb_e = row_of(store, b, e)
        upto = min(later_i, n - 1)
        if _has(store, rb_e, e) or np.isfinite(store.c[R, e + 1:upto + 1]).any():
            report["not_linked"]["overlap"] += 1
            continue
        b_end = None
        for k in range(mj + 1, len(maps)):
            mk = maps[k]
            if b not in (mk.get("types") or {}) or (mk.get("figi") or {}).get(b) not in (None, f):
                b_end = mk["date"]
                break
        mult = _rebase_mult(by_t.get(b, ()), store.days[e], b_end)
        if prices._is_scale_glitch(float(store.c[rb, e + 1]), float(store.c[R, e]) * mult):
            report["not_linked"]["scale"] += 1
            continue
        reused = bool(np.isfinite(store.c[R, upto + 1:]).any())
        if reused:
            R = _move_to_new_row(store, R, e)
            store.tickers[row_of(store, a, n - 1)] = a
            store.row_tickers[row_of(store, a, n - 1)] = (a,)
            report["own_row"] += 1
        if mult != 1.0:
            for arr in (store.o, store.h, store.l, store.c):
                arr[R, :e + 1] = arr[R, :e + 1] * mult
            store.v[R, :e + 1] = store.v[R, :e + 1] / mult
            report["rebased"] += 1
        for arr in (store.o, store.h, store.l, store.c, store.v):
            arr[R, e + 1:] = arr[rb, e + 1:]
            arr[rb, e + 1:] = np.nan
        new_b = []
        for s0, s1, r in store.rows_for.get(b, []):
            if s1 <= e:
                new_b.append((s0, s1, r))
            elif s0 <= e:
                new_b.append((s0, e, r))
        new_b.append((e + 1, n - 1, R))
        store.rows_for[b] = new_b
        new_a = []
        for s0, s1, r in store.rows_for.get(a, []):
            if s0 <= e:
                new_a.append((s0, min(s1, e), r))
            elif reused:
                new_a.append((s0, s1, r))
        store.rows_for[a] = new_a
        store.row_tickers[R] = tuple(store.row_tickers[R]) + (b,)
        store.tickers[R] = b
        report["links"].append({"from": a, "to": b, "figi": f, "switch_day": store.days[e],
                                "rebase": None if mult == 1.0 else round(mult, 6), "own_row": reused})
    report["n_links"] = len(report["links"])
    return store, report


def split_events(store, splits) -> dict:
    """{row: [(session index, split_to / split_from)]} for every split whose
    ticker means a stored row on its execution session (a stitched row
    collects the splits of every ticker it carried)."""
    out = {}
    days = np.asarray(store.days)
    n = len(store.days)
    for s in splits or ():
        d = str(s.get("execution_date") or "")[:10]
        i = int(np.searchsorted(days, d))
        if i >= n:
            continue
        r = row_of(store, s.get("ticker"), i)
        if r is None:
            continue
        out.setdefault(r, []).append((i, float(s["split_to"]) / float(s["split_from"])))
    return out


def raw_close_mult(events, row, session) -> float:
    """adjusted close x this = the close as it printed that session:
    prod(split_to / split_from) over the row's splits executed AFTER it."""
    f = 1.0
    for i, m in (events or {}).get(row, ()):
        if i > session:
            f *= m
    return f


def save_store(store, path) -> None:
    np.savez_compressed(path, o=store.o, h=store.h, l=store.l, c=store.c, v=store.v,
                        meta=np.array(json.dumps({
                            "tickers": store.tickers, "days": store.days,
                            "rows_for": store.rows_for, "row_tickers": store.row_tickers,
                            "maps": store.maps, "splits": list(store.splits or [])})))


def load_store(path) -> Store:
    z = np.load(path, allow_pickle=False)
    meta = json.loads(str(z["meta"]))
    st = Store(meta["tickers"], meta["days"], z["o"], z["h"], z["l"], z["c"], z["v"])
    st.rows_for = {k: [tuple(x) for x in v] for k, v in meta["rows_for"].items()}
    st.row_tickers = [tuple(x) for x in meta["row_tickers"]]
    st.maps = meta["maps"]
    st.splits = meta.get("splits") or []
    return st


def screen_universe() -> list:
    """The screen's list (design 1.1): full + microcap, in app spelling."""
    from sepa import universe as U
    from supply_demand import demand_reentry as DR
    full = [str(s).upper() for s in (DR._resolve_universe("full")[0] or [])]
    try:
        micro = [str(s).upper() for s in (U.fetch_microcap() or [])]
    except Exception:                                              # noqa: BLE001
        micro = []
    return list(dict.fromkeys(full + micro))


def massive_spelling(sym) -> str:
    return symbols.for_massive(symbols.resolve(str(sym).upper()))


# ---------------------------------------------------------------------------
# validation gates
# ---------------------------------------------------------------------------
def validate_against_cache(store, frames, as_of) -> dict:
    """Closes of the store vs the Mongo cache, on days strictly BEFORE the
    as-of (fix 2026-12-07: the cache can hold a partial in-session bar for the
    as-of day). Each name is read on the row that carries its ticker TODAY
    (the stitched company row) - the cache's frame is today's company, not
    whatever the string meant on each past day."""
    agree_all, checked, bad = 0, 0, []
    last = len(store.days) - 1
    for sym, fr in (frames or {}).items():
        if fr is None or len(fr) == 0:
            continue
        cd = {d: c for d, c in RES.closes_by_day(fr).items() if d < as_of}
        ms = massive_spelling(sym)
        r = row_of(store, ms, last)
        if r is None:
            continue
        n_ok, n_tot, glitch = 0, 0, False
        for d, cc in cd.items():
            i = store.index.get(d)
            if i is None:
                continue
            if not np.isfinite(store.c[r, i]) or not cc:
                continue
            sc = float(store.c[r, i])
            n_tot += 1
            if abs(sc / float(cc) - 1.0) * 100.0 <= CACHE_TOL_PCT:
                n_ok += 1
            if prices._is_scale_glitch(sc, float(cc)) or prices._is_scale_glitch(float(cc), sc):
                glitch = True
        if n_tot == 0:
            continue
        checked += 1
        if n_ok == n_tot and not glitch:
            agree_all += 1
        else:
            bad.append({"sym": ms, "agree_share": round(n_ok / n_tot, 4), "glitch": glitch})
    share = agree_all / checked if checked else None
    return {"names_checked": checked, "names_agree_every_day": agree_all,
            "share": None if share is None else round(share, 4),
            "gate_ok": bool(checked and agree_all * 100 >= 99 * checked),
            "disagree": bad}


def validate_splits(store, splits, *, complete=True) -> dict:
    """Is the split basis adjusted? (design 3.1, C12)."""
    out = {"checked": 0, "flagged": 0, "too_small_to_tell": 0, "no_bars": 0, "by_year": {},
           "flagged_list": [], "complete": bool(complete)}
    for s in splits or []:
        t, d = str(s.get("ticker") or "").upper(), str(s.get("execution_date") or "")[:10]
        i = store.index.get(d)
        if i is None or i == 0:
            out["no_bars"] += 1
            continue
        r = row_of(store, t, i)
        if r is None or row_of(store, t, i - 1) != r or not _has(store, r, i) or not _has(store, r, i - 1):
            out["no_bars"] += 1
            continue
        p, q = float(store.c[r, i - 1]), float(store.c[r, i])
        step = math.log(q / p)
        raw = math.log(float(s["split_from"]) / float(s["split_to"]))
        lo = max(1, i - SIGMA_N)
        seg = store.c[r, lo - 1:i].astype(float)
        with np.errstate(invalid="ignore", divide="ignore"):
            ls = np.abs(np.diff(np.log(seg)))
        ls = ls[np.isfinite(ls)]
        biggest = float(ls.max()) if ls.size else 0.0
        if abs(raw) <= biggest:
            out["too_small_to_tell"] += 1
            continue
        out["checked"] += 1
        y = d[:4]
        yb = out["by_year"].setdefault(y, {"checked": 0, "flagged": 0})
        yb["checked"] += 1
        if abs(step - raw) < abs(step):
            out["flagged"] += 1
            yb["flagged"] += 1
            out["flagged_list"].append({"ticker": t, "execution_date": d})
    out["gate_ok"] = bool(out["complete"] and out["flagged"] * 100 <= out["checked"])
    return out


def as_of(days, now_et) -> Optional[str]:
    return RS.default_as_of(days, now_et)


def refuse_now(now_et, force=False) -> bool:
    return RS.refused_window(now_et) and not force


def check_complete(meta: dict) -> None:
    """`analyse` refuses incomplete bars or a failed gate."""
    if not meta.get("complete"):
        raise GateError("fetch_meta says the bars are incomplete")
    for k in ("cache_validation", "split_validation"):
        if not (meta.get(k) or {}).get("gate_ok"):
            raise GateError(f"{k} gate failed")


# ---------------------------------------------------------------------------
# 3.2 windows
# ---------------------------------------------------------------------------
def _turns(closes, x_pct) -> tuple:
    x = x_pct / 100.0
    pts = []
    state = None
    hi = lo = (0, closes[0])
    for d in range(1, len(closes)):
        c = closes[d]
        if state is None:
            if c > hi[1]:
                hi = (d, c)
            if c < lo[1]:
                lo = (d, c)
            if c <= hi[1] * (1 - x):
                pts.append(("peak",) + hi)
                state = "down"
                lo = (d, c)
            elif c >= lo[1] * (1 + x):
                pts.append(("trough",) + lo)
                state = "up"
                hi = (d, c)
        elif state == "down":
            if c < lo[1]:
                lo = (d, c)
            elif c >= lo[1] * (1 + x):
                pts.append(("trough",) + lo)
                state = "up"
                hi = (d, c)
        else:
            if c > hi[1]:
                hi = (d, c)
            elif c <= hi[1] * (1 - x):
                pts.append(("peak",) + hi)
                state = "down"
                lo = (d, c)
    return pts, state, lo


def selloff_legs(days, closes, x_pct, tier=None) -> list:
    """The reversal filter of design 3.2. Legs whose peak has no feature
    history are returned with `dropped: "no_history"`."""
    closes = [float(c) for c in closes]
    if len(closes) < 2:
        return []
    x = x_pct / 100.0
    pts, state, lo = _turns(closes, x_pct)
    legs = []
    for k, p in enumerate(pts):
        if p[0] != "peak":
            continue
        nxt = pts[k + 1] if k + 1 < len(pts) else None
        if nxt is not None:
            j, t = p[1], nxt[1]
            conf = next((i for i in range(t + 1, len(closes)) if closes[i] >= closes[t] * (1 + x)), None)
            leg = {"open": False, "confirmed_on": days[conf] if conf is not None else None, "c": conf}
        elif state == "down":
            j, t = p[1], lo[0]
            leg = {"open": True, "confirmed_on": None, "c": None}
        else:
            continue
        leg.update({"tier": tier, "peak": days[j], "trough": days[t], "j": j, "t": t,
                    "sessions": t - j, "spy_dd_pct": round((closes[t] / closes[j] - 1) * 100, 2),
                    "year": int(days[j][:4])})
        if j < BETA_N + 1 + FEATURE_END_OFFSET:
            leg["dropped"] = "no_history"
        legs.append(leg)
    return legs


def usable(legs) -> list:
    return [g for g in legs if not g.get("dropped")]


def in_leg_mask(days, legs) -> np.ndarray:
    """True on (peak, trough] of every leg given (the lowest tier's)."""
    m = np.zeros(days if isinstance(days, int) else len(days), dtype=bool)
    for g in legs:
        m[g["j"] + 1:g["t"] + 1] = True
    return m


def placebo_tiles(days, closes, legs_lowest_tier, length) -> tuple:
    n = len(days)
    inside = in_leg_mask(n, legs_lowest_tier)
    troughs = {g["t"] for g in legs_lowest_tier}
    tiles = []
    counts = {"kept": 0, "spy_down": 0, "short_remainder": 0, "no_history": 0}
    i = 0
    length = int(length)
    while i < n:
        if inside[i]:
            i += 1
            continue
        k = i
        while k < n and not inside[k]:
            k += 1
        s = i
        while s + length < k:
            t = s + length
            if s < BETA_N + 1 + FEATURE_END_OFFSET:
                counts["no_history"] += 1
            elif closes[t] < closes[s]:
                counts["spy_down"] += 1
            else:
                tiles.append({"j": s, "t": t, "start": days[s], "end": days[t], "sessions": length,
                              "spy_ret_pct": round((closes[t] / closes[s] - 1) * 100, 2),
                              "year": int(days[s][:4]), "first_after_low": (s - 1 in troughs or s in troughs),
                              "c": t})
                counts["kept"] += 1
            s += length
        if k - s > 0:
            counts["short_remainder"] += 1
        i = k
    return tiles, counts


def forward_anchors(windows, H, n_days, *, thin=False) -> list:
    """Anchor `c` per window (None = left out); thin=True for tiles (kept
    anchors at least H apart). Forward sessions c+1..stop, stop never past
    the next kept anchor (design 3.2, C2)."""
    ws = sorted([w for w in windows if w.get("c") is not None], key=lambda w: w["c"])
    kept = []
    for w in ws:
        if thin and kept and w["c"] - kept[-1]["c"] < H:
            continue
        kept.append(w)
    out = []
    for k, w in enumerate(kept):
        c = int(w["c"])
        nxt = kept[k + 1]["c"] if k + 1 < len(kept) else None
        stop = min(c + H, n_days - 1) if nxt is None else min(c + H, int(nxt), n_days - 1)
        stop = max(stop, c)
        out.append({"window_id": w.get("id"), "c": c, "stop": stop, "n": stop - c, "cut": H - (stop - c)})
    seen = set()
    for a in out:
        s = set(range(a["c"] + 1, a["stop"] + 1))
        assert not (s & seen), "a forward session belongs to two anchors"
        seen |= s
    return out


def windows_by_year(legs, tiles) -> dict:
    out = {}
    for g in legs:
        y = out.setdefault(int(g["year"]), {"legs": 0, "leg_sessions": 0, "tiles": 0, "tile_sessions": 0})
        y["legs"] += 1
        y["leg_sessions"] += int(g["sessions"])
    for t in tiles:
        y = out.setdefault(int(t["year"]), {"legs": 0, "leg_sessions": 0, "tiles": 0, "tile_sessions": 0})
        y["tiles"] += 1
        y["tile_sessions"] += int(t["sessions"])
    return dict(sorted(out.items()))


def now_et(now=None) -> datetime:
    return (now or datetime.now(tz=ET)).astimezone(ET)


def iso(d) -> str:
    return d.isoformat() if isinstance(d, (date, datetime)) else str(d)[:10]
