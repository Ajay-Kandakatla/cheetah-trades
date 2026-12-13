"""🇸🇪 Qullamaggie — the live whole-market daily store (2026-12-13, qulla spec §3.3, WP-2).

Ajay 2026-12-13 (relayed by the workflow task text):
  "I need his setup with scanners and watch list and find stocks like he does and find other pages where his
   strategies are mentioned"

🔴 Outside Gajjala. Display only — this module feeds the nightly 🇸🇪 lists; it never reaches a push, a lane or an order.

What it holds: one doc per session in Mongo `qulla_daily` (or one json.gz per session under a dir for dry runs) with
every US common stock / ADR (`QR.STORE_TYPES`) plus `QR.MARKET_SYMBOL`, from ONE grouped-daily Massive call per
session (`LE.GROUPED_URL_FMT`, the study's params `GROUPED_PARAMS`). The window is `store_sessions()` market days,
derived at call time (179 today). The first night seeds the window; every later night makes one grouped call, the
type pages (`GS.fetch_type_map`) and the split pages (`fetch_splits`).

Splits: Massive serves the grouped bars split-adjusted AS OF THE FETCH DAY, so each doc carries `fetched_on` (ET) and
`load_matrix` divides its prices (and multiplies its volume) by `QS.split_factor(splits, fetched_on)` — the splits
executed after that fetch. `raw_close` keeps the as-of column as stored (the printed close).

Old seeded days use TODAY's type map (a name delisted since is simply absent — fine for a live list, never for a
measure). A ticker renamed inside the window reads as a short history, not stitched. No GG state is read or written.
The Massive key comes from `massive_keys.stocks_key()` and never reaches a log line (`prices._scrub_key`).
"""
from __future__ import annotations

import gzip
import json
import logging
import math
import os
import re
import time
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Optional

import numpy as np
import pandas as pd

from chart_maps import board
from chart_maps import qulla_rules as QR
from chart_maps import qulla_setup as QS
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import scanner as GS
from sepa import levered_etf as LE
from sepa import prices
from sepa import symbols
from short_interest import ssr_corp as SSR
from supply_demand import key_levels as KL

log = logging.getLogger("chart_maps.qulla_store")

GROUPED_PARAMS = {"adjusted": "true", "include_otc": "false"}   # == resil_traits_data.GROUPED_PARAMS (test-pinned)
COLL = "qulla_daily"
META_ID = "meta"
_COLS = ("o", "h", "l", "c", "v")
_FRAME_COLS = (("o", "open"), ("h", "high"), ("l", "low"), ("c", "close"), ("v", "volume"))
_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def store_sessions() -> int:
    """ENGINEERING, derived at CALL time (never typed): the longest read any pass makes — the 6-month gain, the setup
    read, a tile of `board.BARS_DEFAULT` bars with its slowest SMA warmed up, the EP average-volume and prior-gap
    lookbacks. = 179 today."""
    return max(QR.GAIN_LOOKBACKS[-1][2] + 1, QR.SETUP_MIN_BARS, board.BARS_DEFAULT + QR.TILE_MA_SPECS[-1][2] - 1,
               QR.EP_ADV_N + 1, QR.EP_PRIOR_LOOKBACK + 1)


def _key(key=None) -> str:
    if key is not None:
        return key
    from massive_keys import stocks_key
    return stocks_key() or ""


def _today_et() -> date:
    return datetime.now(KL.ET).date()


def _iso(d) -> str:
    return d.isoformat() if isinstance(d, date) else str(d)[:10]


def _pos(x) -> Optional[float]:
    """finite and > 0, else None."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and v > 0 else None


# ── fetches (read-only; the key is a param only, never logged) ──────────────────────────────────────────────────
def fetch_day(day, *, http=None, key=None) -> Optional[dict]:
    """ONE grouped-daily GET of `day` -> {YAHOO_SYMBOL: (o, h, l, c, v)}. A bar is kept only when o, h, l, c are
    finite and > 0 and v is finite and >= 0. None on any failure (no key, an exception, a non-200, a bad body, an
    empty result) — the status is logged, the key scrubbed."""
    k = _key(key)
    iso = _iso(day)
    if not k:
        log.warning("qulla_store grouped %s: no stocks key", iso)
        return None
    http = http or prices._http()
    try:
        r = http.get(LE.GROUPED_URL_FMT.format(day=iso), params={**GROUPED_PARAMS, "apiKey": k},
                     timeout=LE.HTTP_TIMEOUT_SEC)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("qulla_store grouped %s: %s", iso, prices._scrub_key(exc))
        return None
    status = getattr(r, "status_code", None)
    if status != 200:
        log.warning("qulla_store grouped %s: HTTP %s", iso, status)
        return None
    try:
        body = r.json() or {}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("qulla_store grouped %s: bad body %s", iso, type(exc).__name__)
        return None
    out: dict = {}
    for it in (body.get("results") or []) if isinstance(body, dict) else []:
        if not isinstance(it, dict):
            continue
        tk = str(it.get("T") or "").strip().upper()
        if not tk:
            continue
        o, h, l, c = (_pos(it.get(f)) for f in ("o", "h", "l", "c"))
        if o is None or h is None or l is None or c is None:
            continue
        try:
            v = float(it.get("v"))
        except (TypeError, ValueError):
            continue
        if not math.isfinite(v) or v < 0:
            continue
        out[symbols.for_yahoo(tk)] = (o, h, l, c, v)
    if not out:
        log.warning("qulla_store grouped %s: empty result", iso)
        return None
    return out


def fetch_splits(since_iso, until_iso, *, http=None, key=None) -> tuple:
    """Every split executed in [since, until] -> (rows, complete, calls). `SSR.BASE_URL + SSR.SPLITS_PATH`, paginated
    by `next_url`, at most `SSR.CA_MAX_PAGES` pages of `SSR.CA_PAGE_LIMIT`; a page cut short leaves `complete` False.
    Rows {ticker (yahoo spelling), execution_date, split_from, split_to}; a row with a non-finite or non-positive
    ratio side is dropped. Never raises; the key never reaches a log line."""
    k = _key(key)
    if not k:
        log.warning("qulla_store splits: no stocks key")
        return [], False, 0
    http = http or prices._http()
    url: Optional[str] = SSR.BASE_URL + SSR.SPLITS_PATH
    params: dict = {"execution_date.gte": _iso(since_iso), "execution_date.lte": _iso(until_iso),
                    "limit": SSR.CA_PAGE_LIMIT, "apiKey": k}
    rows: list = []
    calls = 0
    while url and calls < SSR.CA_MAX_PAGES:
        calls += 1
        try:
            r = http.get(url, params=params, timeout=SSR.CA_HTTP_TIMEOUT_SEC)
        except Exception as exc:                                # noqa: BLE001
            log.warning("qulla_store splits: %s", prices._scrub_key(exc))
            return rows, False, calls
        status = getattr(r, "status_code", None)
        if status != 200:
            log.warning("qulla_store splits: HTTP %s", status)
            return rows, False, calls
        try:
            body = r.json() or {}
        except Exception as exc:                                # noqa: BLE001
            log.warning("qulla_store splits: bad body %s", type(exc).__name__)
            return rows, False, calls
        for it in body.get("results") or []:
            it = it if isinstance(it, dict) else {}
            tk = str(it.get("ticker") or "").strip().upper()
            ex = str(it.get("execution_date") or "")[:10]
            fr, to = _pos(it.get("split_from")), _pos(it.get("split_to"))
            if tk and _ISO_RE.match(ex) and fr is not None and to is not None:
                rows.append({"ticker": symbols.for_yahoo(tk), "execution_date": ex,
                             "split_from": fr, "split_to": to})
        url = body.get("next_url")
        params = {"apiKey": k}                                  # next_url carries its own cursor
    return rows, url is None, calls


def _default_types() -> tuple:
    return GS.fetch_type_map(max_pages=GC.TYPES_MAX_PAGES)


# ── the session window ──────────────────────────────────────────────────────────────────────────────────────────
def window(expected: date, n=None) -> list:
    """`n` (default `store_sessions()`) market days ending at `expected`, oldest first (`KL.prev_market_day` walk)."""
    n = store_sessions() if n is None else int(n)
    if n <= 0:
        return []
    out = [expected]
    while len(out) < n:
        out.append(KL.prev_market_day(out[-1]))
    return out[::-1]


# ── backends: same six methods ──────────────────────────────────────────────────────────────────────────────────
class MongoDaily:
    """`qulla_daily` in the house Mongo (`sepa.history._get_db()`). One doc per session (`_id` = ISO date) + one meta
    doc (`_id` = META_ID)."""

    def __init__(self, db=None):
        self._db = db

    def _coll(self):
        if self._db is None:
            from sepa import history
            self._db = history._get_db()
        if self._db is None:
            raise RuntimeError("qulla_store: mongo unavailable")
        return self._db[COLL]

    def get(self, iso):
        return self._coll().find_one({"_id": _iso(iso)})

    def put(self, doc) -> None:
        self._coll().replace_one({"_id": doc["_id"]}, doc, upsert=True)

    def days(self) -> list:
        return sorted(str(d["_id"]) for d in self._coll().find({"_id": {"$ne": META_ID}}, {"_id": 1})
                      if _ISO_RE.match(str(d.get("_id"))))

    def prune(self, keep_isos) -> int:
        keep = sorted({_iso(x) for x in keep_isos})
        res = self._coll().delete_many({"_id": {"$nin": keep + [META_ID]}})
        return int(getattr(res, "deleted_count", 0) or 0)

    def get_meta(self):
        return self._coll().find_one({"_id": META_ID})

    def put_meta(self, doc) -> None:
        doc = {**doc, "_id": META_ID}
        self._coll().replace_one({"_id": META_ID}, doc, upsert=True)


class DirDaily:
    """One json.gz per session under `path` (dry runs, V1, V7) + `meta.json.gz`. Never Mongo."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.mkdir(parents=True, exist_ok=True)

    def _file(self, name: str) -> Path:
        return self.path / f"{name}.json.gz"

    def _read(self, name: str):
        p = self._file(name)
        if not p.exists():
            return None
        try:
            with gzip.open(p, "rt", encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None

    def _write(self, name: str, doc) -> None:
        p = self._file(name)
        tmp = p.with_name(p.name + ".tmp")
        with gzip.open(tmp, "wt", encoding="utf-8") as fh:
            json.dump(doc, fh, allow_nan=False)
        os.replace(tmp, p)

    def get(self, iso):
        return self._read(_iso(iso))

    def put(self, doc) -> None:
        self._write(str(doc["_id"]), doc)

    def days(self) -> list:
        out = []
        for p in self.path.glob("*.json.gz"):
            name = p.name[: -len(".json.gz")]
            if _ISO_RE.match(name):
                out.append(name)
        return sorted(out)

    def prune(self, keep_isos) -> int:
        keep = {_iso(x) for x in keep_isos}
        n = 0
        for iso in self.days():
            if iso not in keep:
                self._file(iso).unlink(missing_ok=True)
                n += 1
        return n

    def get_meta(self):
        return self._read(META_ID)

    def put_meta(self, doc) -> None:
        self._write(META_ID, {**doc, "_id": META_ID})


# ── the nightly top-up ──────────────────────────────────────────────────────────────────────────────────────────
def _build_doc(iso: str, bars: dict, types: dict, fetched_on: str, types_complete: bool) -> dict:
    keep = []
    dropped = {"type_other": 0, "type_unknown": 0}
    for s in sorted(bars):
        t = types.get(s)
        if s == QR.MARKET_SYMBOL or t in QR.STORE_TYPES:
            keep.append(s)
        elif t is None:
            dropped["type_unknown"] += 1
        else:
            dropped["type_other"] += 1
    doc = {"_id": iso, "fetched_on": fetched_on, "syms": keep, "n": len(keep), "dropped": dropped,
           "types_complete": bool(types_complete)}
    for j, k in enumerate(_COLS):
        doc[k] = [float(bars[s][j]) for s in keep]
    return doc


def update(expected, *, backend, fetch_day_fn: Optional[Callable] = None, types_fn: Optional[Callable] = None,
           splits_fn: Optional[Callable] = None, today: Optional[date] = None) -> dict:
    """Top the store up to `expected` (resumable: a session that already has a doc is never fetched again).
    1. the type map (`types_fn`, default `GS.fetch_type_map`) — no GG state read or write; an EMPTY map fetches no
       day (every name would be dropped) and lists every gap as missing.
    2. every window day with no doc -> ONE `fetch_day` -> a doc keeping `QR.STORE_TYPES` + `QR.MARKET_SYMBOL`; other
       types counted `type_other`, names the map does not know counted `type_unknown` (never kept by guess). A failed
       day (or a day after `today`) is listed in `missing`, never a partial doc.
    3. meta {types_as_of, types_complete, splits, splits_complete, calls}.
    4. docs outside the window pruned.
    -> {"calls","fetched","missing","types_complete","splits_complete","seconds","type_unknown","pruned"}."""
    t0 = time.monotonic()
    fetch_day_fn = fetch_day_fn or fetch_day
    types_fn = types_fn or _default_types
    splits_fn = splits_fn or fetch_splits
    today = today or _today_et()
    days = window(expected)
    isos = [d.isoformat() for d in days]

    types, types_complete, calls = types_fn()
    types = dict(types or {})
    types_complete = bool(types_complete) and bool(types)
    calls = int(calls or 0)

    have = set(backend.days())
    fetched, missing = [], []
    exp_iso = _iso(expected)
    type_unknown = None
    for d, iso in zip(days, isos):
        if iso in have:
            continue
        if d > today or not types:
            missing.append(iso)
            continue
        calls += 1
        bars = fetch_day_fn(d)
        if not bars:
            missing.append(iso)
            continue
        doc = _build_doc(iso, bars, types, today.isoformat(), types_complete)
        backend.put(doc)
        fetched.append(iso)
        if iso == exp_iso:
            type_unknown = doc["dropped"]["type_unknown"]

    rows, splits_complete, s_calls = splits_fn(isos[0], today.isoformat()) if isos else ([], False, 0)
    calls += int(s_calls or 0)
    backend.put_meta({"types_as_of": today.isoformat(), "types_complete": types_complete,
                      "splits": list(rows or []), "splits_complete": bool(splits_complete), "calls": calls})
    pruned = backend.prune(isos)

    if type_unknown is None and exp_iso in have:
        prev = backend.get(exp_iso) or {}
        type_unknown = (prev.get("dropped") or {}).get("type_unknown")
    report = {"calls": calls, "fetched": fetched, "missing": missing, "types_complete": types_complete,
              "splits_complete": bool(splits_complete), "seconds": round(time.monotonic() - t0, 3),
              "type_unknown": type_unknown, "pruned": pruned}
    log.info("qulla_store update %s: calls %d fetched %d missing %d pruned %d types_complete %s splits_complete %s "
             "%.1fs", exp_iso, calls, len(fetched), len(missing), pruned, types_complete, bool(splits_complete),
             report["seconds"])
    return report


# ── reads ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _doc_ok(doc) -> bool:
    if not isinstance(doc, dict) or not isinstance(doc.get("syms"), list):
        return False
    n = len(doc["syms"])
    return all(isinstance(doc.get(k), list) and len(doc[k]) == n for k in _COLS)


def load_matrix(expected, *, backend) -> dict:
    """{"days": [iso], "syms": [...], "o","h","l","c","v": 2-D float arrays shaped (len(syms), len(days)) with NaN
    where a name has no bar, "raw_close": the as-of column as stored (NaN when `expected` has no doc), "row_of":
    {sym: row}, "skipped": [iso of a damaged doc]}. Only the window days that have a doc are columns (oldest first).
    Each doc's bars of a symbol are divided (volume multiplied) by `QS.split_factor(that symbol's splits,
    doc.fetched_on)`."""
    exp_iso = _iso(expected)
    have = set(backend.days())
    docs, skipped = [], []
    for d in window(expected):
        iso = d.isoformat()
        if iso not in have:
            continue
        doc = backend.get(iso)
        if _doc_ok(doc):
            docs.append(doc)
        else:
            skipped.append(iso)
    meta = backend.get_meta() or {}
    splits_by: dict = {}
    for s in meta.get("splits") or []:
        if isinstance(s, dict) and s.get("ticker"):
            splits_by.setdefault(str(s["ticker"]), []).append(s)

    syms = sorted(set().union(*[set(doc["syms"]) for doc in docs])) if docs else []
    row_of = {s: i for i, s in enumerate(syms)}
    shape = (len(syms), len(docs))
    arr = {k: np.full(shape, np.nan, dtype=float) for k in _COLS}
    raw_close = np.full(len(syms), np.nan, dtype=float)
    factors: dict = {}
    for j, doc in enumerate(docs):
        rows = np.fromiter((row_of[s] for s in doc["syms"]), dtype=int, count=len(doc["syms"]))
        vals = {k: np.asarray(doc[k], dtype=float) for k in _COLS}
        if str(doc["_id"]) == exp_iso:
            raw_close[rows] = vals["c"]
        fetched_on = str(doc.get("fetched_on") or doc["_id"])[:10]
        for pos, s in enumerate(doc["syms"]):
            if s not in splits_by:
                continue
            key = (s, fetched_on)
            if key not in factors:
                factors[key] = QS.split_factor(splits_by[s], fetched_on)
            f = factors[key]
            if f != 1.0:
                for k in ("o", "h", "l", "c"):
                    vals[k][pos] = vals[k][pos] / f
                vals["v"][pos] = vals["v"][pos] * f
        for k in _COLS:
            arr[k][rows, j] = vals[k]
    return {"days": [str(doc["_id"]) for doc in docs], "syms": syms, **arr, "raw_close": raw_close,
            "row_of": row_of, "skipped": skipped}


def frame_of(mx, sym) -> Optional[pd.DataFrame]:
    """open/high/low/close/volume on a DatetimeIndex, rows where `sym` has a bar (finite o/h/l/c) only; None when the
    name is absent or has no bar."""
    if not mx:
        return None
    row_of = mx.get("row_of")
    i = row_of.get(sym) if isinstance(row_of, dict) else (mx["syms"].index(sym) if sym in mx.get("syms", []) else None)
    if i is None:
        return None
    cols = {name: np.asarray(mx[k][i], dtype=float) for k, name in _FRAME_COLS}
    mask = np.isfinite(cols["open"]) & np.isfinite(cols["high"]) & np.isfinite(cols["low"]) & np.isfinite(cols["close"])
    if not mask.any():
        return None
    idx = pd.DatetimeIndex(pd.to_datetime([d for d, m in zip(mx["days"], mask) if m]))
    return pd.DataFrame({name: v[mask] for name, v in cols.items()}, index=idx)
