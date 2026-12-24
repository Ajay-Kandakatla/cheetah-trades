"""Daily OHLCV loader with Mongo-backed cache (parquet fallback).

Cache layers, in order of preference:
  1. MongoDB collection `price_cache` — one document per symbol with the full
     bar series. Survives container restarts and is shared across the api +
     cron services. Refreshed when older than 20 hours. Never stores less
     than DEFAULT_PERIOD (2 years, 2026-12-19); a shorter request is sliced on
     return (`_store_period`, `_window`).
  2. Local parquet under ~/.cheetah/prices/<SYMBOL>.parquet — fallback when
     Mongo is unreachable.

Provider is selected by PRICE_PROVIDER env var:
  - "massive"  (default) — Massive.com REST API. Requires MASSIVE_API_KEY.
  - "yfinance"           — yfinance fallback. No key required.
"""
from __future__ import annotations

import logging
import os
from massive_keys import stocks_key
import threading
import time
import weakref
from pathlib import Path
from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

import pandas as pd

from . import symbols

log = logging.getLogger("sepa.prices")


_APIKEY_RE = None


def _scrub_key(exc) -> str:
    """Exception text with any apiKey=... query param redacted — requests
    embeds the full URL in connection errors, which would otherwise print
    the Massive API key into the logs (leaked once, 2026-06-11; rotated)."""
    global _APIKEY_RE
    import re as _re
    if _APIKEY_RE is None:
        _APIKEY_RE = _re.compile(r"(apiKey=)[A-Za-z0-9_-]+")
    return _APIKEY_RE.sub(r"\1<redacted>", str(exc))

CACHE_DIR = Path.home() / ".cheetah" / "prices"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
CACHE_TTL_SEC = 20 * 3600

PERIOD_DAYS = {"1y": 365, "2y": 730, "3y": 1095, "5y": 1825, "max": 3650}
DEFAULT_PERIOD = "2y"   # load_prices' default — the SHORTEST window the shared cache may hold


# ---------------------------------------------------------------------------
# Mongo cache (primary)
# ---------------------------------------------------------------------------
_mongo_coll = None
_mongo_disabled = False


def _get_mongo():
    """Return the price_cache collection or None if Mongo is unavailable."""
    global _mongo_coll, _mongo_disabled
    if _mongo_disabled:
        return None
    if _mongo_coll is not None:
        return _mongo_coll
    try:
        from pymongo import MongoClient, ASCENDING
        url = os.getenv("MONGO_URL", "mongodb://localhost:27017")
        db_name = os.getenv("MONGO_DB", "cheetah")
        client = MongoClient(url, serverSelectionTimeoutMS=2000)
        client.admin.command("ping")
        coll = client[db_name].price_cache
        coll.create_index([("symbol", ASCENDING)], unique=True)
        _mongo_coll = coll
        log.info("price cache: connected to %s/%s.price_cache", url, db_name)
        return _mongo_coll
    except Exception as exc:
        log.warning("price cache: Mongo unavailable (%s) — falling back to parquet", exc)
        _mongo_disabled = True
        return None


def _mongo_get(symbol: str) -> Optional[pd.DataFrame]:
    coll = _get_mongo()
    if coll is None:
        return None
    try:
        doc = coll.find_one({"symbol": symbol.upper()})
        if not doc:
            return None
        if (time.time() - (doc.get("cached_at") or 0)) >= CACHE_TTL_SEC:
            return None
        bars = doc.get("bars") or []
        if not bars:
            return None
        df = pd.DataFrame(bars)
        df["date"] = pd.to_datetime(df["date"])
        return df.set_index("date")[["open", "high", "low", "close", "volume"]]
    except Exception as exc:
        log.warning("mongo cache read failed for %s: %s", symbol, exc)
        return None


def bulk_cached_frames(symbols) -> dict:
    """{SYM: frame} for every symbol the Mongo price cache holds — ONE find,
    NEVER a fetch.

    Built 2026-09-21 for the 📅 "since the report" board column. The board
    lesson it obeys is the AMD one (2026-09-21): 80 tiles × 1 call = 65 s, and
    the fix was ONE snapshot per board. A per-name `load_prices` on a request
    path would FETCH for a cold symbol, so this reader cannot reach the
    network at all — a missing symbol is simply an absent key and the caller
    prints that as "no cached price history", which is the honest answer.

    Same reshaping as `_mongo_get` (DatetimeIndex; open/high/low/close/volume),
    then `_cut_foreign_head` (2026-09-29) and `_drop_phantom_tail`, so a caller
    gets exactly the frame the rest of the app reads.

    NO TTL CHECK, on purpose, and this is the one place it differs from
    `_mongo_get`: a frame of CLOSED bars is a fact whatever its age, and the
    caller prints the frame's own last date as its as-of (Rule #7 — cache
    freshness is not content freshness). Note the cache is NOT closed-bars-only
    inside the session: `crontab:407` patches today's in-progress bar hourly
    (`patch_latest_closes`), so a reader that cares must drop a today-dated bar
    itself — see `trade_session` and `sepa/since_report.py`.
    """
    out: dict = {}
    syms = []
    for s in symbols or []:
        s = str(s or "").strip().upper()
        if s and s not in syms:
            syms.append(s)
    if not syms:
        return out
    coll = _get_mongo()
    if coll is None:
        return out
    try:
        for doc in coll.find({"symbol": {"$in": syms}}):
            try:
                sym = str(doc.get("symbol") or "").upper()
                bars = doc.get("bars") or []
                if not sym or not bars:
                    continue
                df = pd.DataFrame(bars)
                df["date"] = pd.to_datetime(df["date"])
                df = df.set_index("date")[["open", "high", "low", "close", "volume"]]
                df = _drop_phantom_tail(_cut_foreign_head(df, sym))
                if df is not None and len(df):
                    out[sym] = df
            except Exception as exc:                            # noqa: BLE001
                log.debug("bulk_cached_frames: bad doc skipped: %s", exc)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("bulk_cached_frames read failed: %s", exc)
        return {}
    return out


def cached_frame_meta(symbol: str) -> Optional[dict]:
    """{"frame": df, "cached_at": epoch s} of the ONE Mongo price-cache doc of
    `symbol` — a read, NEVER a fetch, NEVER a write. ADDITIVE (🥇 Luk's tab,
    2026-11-01, spec C2): `_mongo_get` / `load_prices` / `closed_daily_frame`
    are untouched.

    Why it exists: the cache doc is `{symbol, cached_at, bars}` and
    `load_prices` / `patch_latest_closes` write today's PARTIAL bar into it
    under the 20 h TTL (`closed_daily_frame`'s docstring names the trap), so a
    caller that needs CLOSED days must judge the last bar's date against WHEN
    the doc was written. `_mongo_get` hides `cached_at`; this returns it.

    Same reshaping as `bulk_cached_frames` (DatetimeIndex; open / high / low /
    close / volume, then `_cut_foreign_head` and `_drop_phantom_tail`). NO TTL
    cut — the caller judges by date. None when the doc is absent, has no bars,
    carries no numeric `cached_at`, or Mongo is down."""
    sym = str(symbol or "").strip().upper()
    if not sym:
        return None
    coll = _get_mongo()
    if coll is None:
        return None
    try:
        doc = coll.find_one({"symbol": sym})
        if not doc:
            return None
        bars = doc.get("bars") or []
        cached_at = doc.get("cached_at")
        if not bars or isinstance(cached_at, bool) or not isinstance(cached_at, (int, float)):
            return None
        df = pd.DataFrame(bars)
        df["date"] = pd.to_datetime(df["date"])
        df = df.set_index("date")[["open", "high", "low", "close", "volume"]]
        df = _drop_phantom_tail(_cut_foreign_head(df, sym))
        if df is None or df.empty:
            return None
        return {"frame": df, "cached_at": float(cached_at)}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("cached_frame_meta read failed for %s: %s", sym, _scrub_key(exc))
        return None


def _mongo_put(symbol: str, df: pd.DataFrame) -> None:
    coll = _get_mongo()
    if coll is None:
        return
    try:
        bars = [
            {
                "date": idx.to_pydatetime() if hasattr(idx, "to_pydatetime") else idx,
                "open": float(row["open"]),
                "high": float(row["high"]),
                "low": float(row["low"]),
                "close": float(row["close"]),
                "volume": float(row["volume"]),
            }
            for idx, row in df.iterrows()
        ]
        coll.update_one(
            {"symbol": symbol.upper()},
            {"$set": {"symbol": symbol.upper(), "bars": bars, "cached_at": int(time.time())}},
            upsert=True,
        )
    except Exception as exc:
        log.warning("mongo cache write failed for %s: %s", symbol, exc)


# ---------------------------------------------------------------------------
# Parquet cache (fallback)
# ---------------------------------------------------------------------------
def _cache_path(symbol: str) -> Path:
    return CACHE_DIR / f"{symbol.upper()}.parquet"


def _parquet_get(symbol: str) -> Optional[pd.DataFrame]:
    path = _cache_path(symbol)
    if not path.exists():
        return None
    if (time.time() - path.stat().st_mtime) >= CACHE_TTL_SEC:
        return None
    try:
        return pd.read_parquet(path)
    except Exception as exc:
        log.warning("parquet cache read failed for %s: %s", symbol, exc)
        return None


def _parquet_put(symbol: str, df: pd.DataFrame) -> None:
    try:
        df.to_parquet(_cache_path(symbol))
    except Exception as exc:
        log.warning("parquet cache write failed for %s: %s", symbol, exc)


# ---------------------------------------------------------------------------
# Providers
# ---------------------------------------------------------------------------
def _fetch_yfinance(symbol: str, period: str) -> Optional[pd.DataFrame]:
    import yfinance as yf
    # Yahoo spells class shares BRK-B. See sepa/symbols.py — a wrong spelling
    # returns "no data", which downstream is indistinguishable from "delisted".
    tick = symbols.for_yahoo(symbol)
    try:
        df = yf.Ticker(tick).history(period=period, auto_adjust=False)
    except Exception as exc:
        log.warning("yfinance fetch failed for %s: %s", tick, exc)
        return None
    if df is None or df.empty:
        return None
    return df.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]]


def _fetch_massive(symbol: str, period: str, *, timespan: str = "day",
                   start: Optional[str] = None, end: Optional[str] = None) -> Optional[pd.DataFrame]:
    """Massive aggregates for ``symbol`` over ``period`` (day bars, adjusted).

    timespan/start/end added 2026-09-29 for chart_maps.ath_history (monthly bars
    since the provider's floor); default call byte-identical.
    """
    import requests
    key = stocks_key()
    if not key:
        log.warning("MASSIVE_API_KEY not set — cannot fetch %s from Massive", symbol)
        return None

    days = PERIOD_DAYS.get(period, 730)
    to_date = pd.Timestamp.utcnow().normalize()
    from_date = to_date - pd.Timedelta(days=days)
    # Massive spells class shares BRK.B and returns NOTHING for BRK-B, which
    # silently pushed every class share onto the yfinance fallback. See
    # sepa/symbols.py for the measured evidence.
    tick = symbols.for_massive(symbol)
    url = (
        f"https://api.massive.com/v2/aggs/ticker/{tick}"
        f"/range/1/{timespan}/{start or from_date.date()}/{end or to_date.date()}"
    )
    try:
        r = requests.get(
            url,
            params={"adjusted": "true", "sort": "asc", "limit": 50000, "apiKey": key},
            timeout=15,
        )
        if r.status_code == 429:
            log.warning("massive rate-limited on %s", tick)
            time.sleep(2)
            r = requests.get(
                url,
                params={"adjusted": "true", "sort": "asc", "limit": 50000, "apiKey": key},
                timeout=15,
            )
        if r.status_code != 200:
            log.warning("massive %s -> HTTP %s: %s", tick, r.status_code, r.text[:200])
            return None
        results = (r.json() or {}).get("results") or []
    except Exception as exc:
        log.warning("massive fetch failed for %s: %s", symbol, _scrub_key(exc))
        return None

    if not results:
        return None

    df = pd.DataFrame(results)
    df["date"] = pd.to_datetime(df["t"], unit="ms", utc=True).dt.tz_convert(None)
    df = df.set_index("date")
    df = df.rename(columns={"o": "open", "h": "high", "l": "low", "c": "close", "v": "volume"})
    df = df[["open", "high", "low", "close", "volume"]]
    # Defensive: drop any rows where close/open/volume is zero. Massive's
    # daily aggs endpoint occasionally emits placeholder bars on the
    # current day during holidays (e.g. Memorial Day) with all zeros.
    # These corrupt RS rank and Stage classification downstream — drop them
    # at the source so they never reach the price cache.
    pre_n = len(df)
    df = df[(df["close"] > 0) & (df["open"] > 0) & (df["volume"] > 0)]
    if len(df) < pre_n:
        log.info("massive %s: dropped %d zero-priced bars", symbol, pre_n - len(df))
    return df


def last_trade_price(symbol: str) -> Optional[float]:
    """Real-time last trade price from Massive (Developer tier).

    Falls back to the most recent daily close if the live endpoint fails.
    Used by the alerts checker so stop-loss decisions use live prices."""
    import requests
    key = stocks_key()
    if key:
        # Resolve first: asking for the pre-rename symbol returns the last trade
        # from before the rename, which is a real price from a real session and
        # therefore passes every sanity check while being weeks out of date.
        tick = symbols.for_massive(symbols.resolve(symbol))
        try:
            r = requests.get(
                f"https://api.massive.com/v2/last/trade/{tick}",
                params={"apiKey": key},
                timeout=5,
            )
            if r.status_code == 200:
                results = (r.json() or {}).get("results") or {}
                price = results.get("p") or results.get("price")
                if price:
                    return float(price)
            else:
                log.warning("massive last-trade %s -> HTTP %s", symbol, r.status_code)
        except Exception as exc:
            log.warning("massive last-trade fetch failed for %s: %s", symbol, exc)
    df = load_prices(symbol)
    if df is not None and not df.empty:
        return float(df["close"].iloc[-1])
    return None


def _fetch_one(symbol: str, period: str) -> Optional[pd.DataFrame]:
    provider = os.getenv("PRICE_PROVIDER", "massive").lower()
    if provider == "massive":
        df = _fetch_massive(symbol, period)
        if df is not None:
            return df
        log.info("massive returned nothing for %s — falling back to yfinance", symbol)
        return _fetch_yfinance(symbol, period)
    return _fetch_yfinance(symbol, period)


# A rename splice is REFUSED when the boundary price jumps by more than this
# ratio. A rename is a relabelling — the price does not move because of it. A
# large jump means something else happened on that date (a reverse split, a
# spin-off, or a wrong entry in RENAMES), and inventing a continuous series
# across it would fabricate a chart Ajay sizes positions against. Refusing costs
# a short history; splicing wrongly costs a fake one.
SPLICE_MAX_JUMP_RATIO = 1.35
# Boundary sessions must be adjacent. More than this many calendar days between
# the last old bar and the first new one means the symbol was dark in between,
# which is not a clean relabelling.
SPLICE_MAX_GAP_DAYS = 10


def splice_history(old_df: Optional[pd.DataFrame], new_df: Optional[pd.DataFrame],
                   label: str = "") -> Optional[pd.DataFrame]:
    """Old bars before the rename + new bars after it, as one series. PURE.

    Massive only carries ~37 bars under ECHO, which is far too short for a
    200-day average — the continuity is the whole point, not a nicety. Returns
    ``new_df`` unchanged whenever the join would not be honest.
    """
    if new_df is None or len(new_df) == 0:
        return old_df
    if old_df is None or len(old_df) == 0:
        return new_df

    first_new = new_df.index[0]
    head = old_df[old_df.index < first_new]
    if len(head) == 0:
        return new_df

    gap_days = (pd.Timestamp(first_new) - pd.Timestamp(head.index[-1])).days
    if gap_days > SPLICE_MAX_GAP_DAYS:
        log.warning("splice %s: %d-day hole at the boundary — not splicing",
                    label, gap_days)
        return new_df

    prev_close = float(head["close"].iloc[-1])
    next_open = float(new_df["open"].iloc[0])
    if prev_close > 0 and next_open > 0:
        ratio = max(next_open / prev_close, prev_close / next_open)
        if ratio > SPLICE_MAX_JUMP_RATIO:
            log.warning("splice %s: %.2fx price jump at the boundary "
                        "(%.2f -> %.2f) — not splicing", label, ratio,
                        prev_close, next_open)
            return new_df

    out = pd.concat([head, new_df])
    return out[~out.index.duplicated(keep="last")].sort_index()


def _day_index(df: pd.DataFrame) -> pd.DatetimeIndex:
    """The frame's index as tz-naive calendar days. PURE.

    Massive frames are naive UTC stamps (04:00/05:00 = the ET session date);
    yfinance frames are tz-aware ET. Dropping the tz keeps the wall-clock date
    of each, so both compare correctly against an ISO session date.
    """
    idx = pd.DatetimeIndex(df.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    return idx.normalize()


def _store_period(period: str) -> str:
    """The period a WRITTEN fetch covers (2026-12-19). PURE.

    The cache holds one doc per symbol, whatever period filled it. 🥇 Luk's
    `load_prices(sym, "1y", force=True)` stored 252 bars over the 2-year doc
    the scan reads, and 252 bars cannot give a 12-month return (needs 253) —
    105 scan rows had no 12m and no RS rank on 2026-12-18. Only a
    `PERIOD_DAYS` key shorter than `DEFAULT_PERIOD` is widened (today: "1y");
    longer keys and strings `PERIOD_DAYS` does not know ("6mo", "10y") come
    back unchanged.
    """
    days = PERIOD_DAYS.get(period)
    if days is not None and days < PERIOD_DAYS[DEFAULT_PERIOD]:
        return DEFAULT_PERIOD
    return period


def _window(df, period: str, now=None):
    """`df` cut to the rows a `period` fetch would have returned (2026-12-19). PURE.

    Same edge as `_fetch_massive` (UTC today − PERIOD_DAYS[period], inclusive),
    by UTC day (`_day_index`), so 02:00 / 04:00 / 05:00 stamps and tz-aware
    yfinance frames all compare by their date. Periods at or above
    `DEFAULT_PERIOD`, unknown periods and empty frames come back as the SAME
    object; so does a frame with nothing outside the window.
    """
    days = PERIOD_DAYS.get(period)
    if df is None or len(df) == 0 or days is None or days >= PERIOD_DAYS[DEFAULT_PERIOD]:
        return df
    today = pd.Timestamp.utcnow() if now is None else pd.Timestamp(now)
    if today.tzinfo is not None:
        today = today.tz_convert("UTC").tz_localize(None)
    start = today.normalize() - pd.Timedelta(days=days)
    keep = _day_index(df) >= start
    return df if bool(keep.all()) else df[keep]


def _cut_foreign_head(df: Optional[pd.DataFrame], symbol: str) -> Optional[pd.DataFrame]:
    """Drop bars that belong to a DIFFERENT security under the same ticker. PURE.

    Built 2026-09-29 from the Dual Momentum data audit. Ajay's page showed WOLF
    +2,248.76%, BNY +1,435% and SPCX +474.95% for 12 months: each frame began
    with another security's bars (Wolfspeed's cancelled pre-Chapter-11 equity,
    the BlackRock NY Muni fund, the SPAC ETF), so the return was the ratio of
    two companies' prices. Two CURATED sources, never inference:

    1. ``symbols.first_session(symbol)`` (FIRST_SESSION: reorg / ticker reuse
       with no history to splice) → keep bars on or after that date,
       unconditionally.
    2. ``symbols.rename_effective(symbol)`` (the symbol is a RENAMES target) →
       split at ``effective``. The head is KEPT only when it passes
       ``splice_history``'s own two tests — calendar gap
       ≤ ``SPLICE_MAX_GAP_DAYS`` and boundary ratio ≤ ``SPLICE_MAX_JUMP_RATIO``
       (the new security's first open against the head's last close). A head
       that passes is either a clean splice of the old symbol (BK+BNY after
       the refetch) or a provider back-fill of the same company (Yahoo
       serves renamed tickers' full history under the new symbol), and must
       survive. A head behind a hole or a jump is the previous holder of the
       ticker and is dropped.

    Anything else comes back as the SAME object. The cut never adds, reorders
    or edits a bar; the output index is always a subset of the input.

    Applied at FETCH time (on the live frame before the splice loop) AND at
    READ time (every ``load_prices`` return and ``bulk_cached_frames``) — the
    ``_drop_phantom_tail`` precedent: ``patch_latest_closes`` keeps cached
    frames alive past the TTL, so a fetch-only fix would never reach today's
    cached WOLF / SPCX / BNY. The read-time cut is app-wide by design: the
    scan, RS ranks, the zone build, lanes and charts all read these frames.
    """
    if df is None or len(df) == 0 or not symbol:
        return df
    try:
        first = symbols.first_session(symbol)
        if first:
            keep = _day_index(df) >= pd.Timestamp(first)
            return df if bool(keep.all()) else df[keep]
        eff = symbols.rename_effective(symbol)
        if not eff:
            return df
        days = _day_index(df)
        eff_ts = pd.Timestamp(eff)
        head = df[days < eff_ts]
        tail = df[days >= eff_ts]
        if len(head) == 0 or len(tail) == 0:
            return df
        gap_days = (_day_index(tail)[0] - _day_index(head)[-1]).days
        if gap_days > SPLICE_MAX_GAP_DAYS:
            log.info("foreign head %s: %d-day hole before %s — cut %d bars",
                     symbol, gap_days, eff, len(head))
            return tail
        prev_close = float(head["close"].iloc[-1])
        next_open = float(tail["open"].iloc[0])
        if prev_close > 0 and next_open > 0:
            ratio = max(next_open / prev_close, prev_close / next_open)
            if ratio > SPLICE_MAX_JUMP_RATIO:
                log.info("foreign head %s: %.2fx jump at %s — cut %d bars",
                         symbol, ratio, eff, len(head))
                return tail
        return df
    except (KeyError, ValueError, TypeError, IndexError) as exc:
        log.debug("foreign head cut skipped for %s: %s", symbol, exc)
        return df


def _fetch(symbol: str, period: str) -> Optional[pd.DataFrame]:
    """Fetch under the symbol that trades today, splicing in any former name.

    EchoStar renamed SATS -> ECHO on 2026-06-24. Asking either provider for
    SATS returns a series that simply stops that day, which ``is_stale`` reads —
    correctly, on the data it was given — as "this stopped trading", and the UI
    then tells Ajay the company was acquired. It was trading at $91.89.
    """
    live = symbols.resolve(symbol)
    # 2026-09-29: drop a reused ticker's foreign head BEFORE splicing.
    # splice_history keeps only old bars dated before the new frame's first
    # bar, and Massive's BNY / GOLD frames begin with the PREVIOUS holder's
    # bars (a muni fund, Barrick) — so without this cut the head is empty and
    # the reused-ticker frame comes back unchanged. See _cut_foreign_head.
    df = _cut_foreign_head(_fetch_one(live, period), live)

    olds = symbols.former_names(live)
    if not olds:
        return df

    for old in olds:
        prior = _fetch_one(old, period)
        df = splice_history(prior, df, label=f"{old}->{live}")
    return df


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------
def _drop_phantom_tail(df: Optional[pd.DataFrame]) -> Optional[pd.DataFrame]:
    """Drop a trailing phantom bar that exactly duplicates the prior session.

    A pre-session bulk snapshot can echo the previous day's completed aggregate
    into a bar stamped with *today's* date, leaving two adjacent bars with
    byte-identical close AND volume. Two real daily sessions never share volume
    to the exact share, so an identical (close, volume) tail is a placeholder,
    not a session. Left in place it makes the breakout test
    ``last_close > recent_high`` impossible (the duplicate close already sits
    inside ``recent_high``), which zeros ``high_vol_breakout`` for the entire
    universe and collapses ``is_buyable`` (book pp.198-203). Read-time guard so
    the existing cache self-heals on the next scan without a repair pass — and
    so the stored bar survives to be overwritten in place when the real session
    prints. Conservative: drops at most one trailing bar, only on an exact match.
    """
    if df is None or len(df) < 2:
        return df
    try:
        last, prev = df.iloc[-1], df.iloc[-2]
        lc, pc = float(last["close"]), float(prev["close"])
        lv, pv = float(last["volume"]), float(prev["volume"])
        # CAUGHT 2026-09-14, and it had every pre-market surface in the app
        # reading FLAT. Ajay, looking at Hot Sectors at 09:22 ET: "This can't
        # be true all of them have 0.1%?" — every member of every group showed
        # +0.1%, because each one's 1-day return was exactly 0.00.
        #
        # The echo is written with a ROUNDED volume, so byte-equality missed
        # it: AMKR held 3,064,207.847861 on Friday and 3,064,208.0 stamped
        # today. An exact `==` compares those as different sessions, keeps the
        # placeholder, and every trailing_return(bars, 1) comes back 0.0.
        #
        # A relative tolerance is still unambiguous. Two real sessions sharing
        # a close to the cent AND a volume to within one share in 100,000 does
        # not happen; a float round-trip through the cache produces exactly
        # this. Conservative as before: at most one trailing bar, and only when
        # BOTH legs match.
        # The CLOSE carries the weight, not the volume. AMKR's echo differed by
        # a float round-trip (0.15 shares) but NVDA's differed by 1,415 shares —
        # a late-reported restatement of Friday's aggregate — so any tolerance
        # tight enough to be "rounding" misses half of them. Two consecutive
        # real sessions closing at a byte-identical price is already vanishingly
        # rare; requiring the volume to also land within 0.5% makes a false
        # positive essentially impossible while catching both shapes.
        if lc == pc and abs(lv - pv) <= max(1.0, abs(pv) * 5e-3):
            return df.iloc[:-1]
    except (KeyError, ValueError, TypeError):
        pass
    return df


def _is_phantom_echo(prev: dict, bar: dict) -> bool:
    """True when `bar` echoes the stored bar `prev` — the ONE test (`_drop_phantom_tail`) on the 2-row frame.

    2026-12-19: the append guard in `patch_latest_closes` compared close AND
    volume with an exact `==`. `settle_closed_bars` now writes the aggregate's
    DECIMAL volume into yesterday's bar (AVPT 2605319.252575) while the
    pre-open snapshot echoes it as an INTEGER (2605319.0), so the exact test
    would never fire again. The band lives only in `_drop_phantom_tail`; a
    None / unparseable field is "not an echo" (that guard swallows TypeError).
    """
    frame = pd.DataFrame([{"close": prev.get("close"), "volume": prev.get("volume")},
                          {"close": bar.get("close"), "volume": bar.get("volume")}])
    out = _drop_phantom_tail(frame)
    return out is not None and len(out) < len(frame)


# Scale-discontinuity threshold for the decimal-shift guard (2026-06-15).
# A real, already-cached, already-liquid name never moves anywhere near this
# in a single session — even a limit move is <2x. The only things that produce
# a >=5x close ratio between two adjacent sessions are (a) a stored history left
# at the wrong decimal scale by an earlier bad full-history fetch, or (b) a
# split Massive hasn't reflected yet. For BOTH the correct response is a full,
# clean refetch (adjusted=true), never blindly stacking a correct-scale snapshot
# bar on top of a wrong-scale series. 5x sits well clear of the most violent
# real microcap squeeze, and — critically — even a false positive is harmless:
# the only consequence is one extra full refetch, which returns the real series.
_SCALE_GLITCH_RATIO = 5.0


def _is_scale_glitch(new_close, prev_close) -> bool:
    """True when ``new_close`` is discontinuous from ``prev_close`` by a factor
    no real daily session can produce (>= _SCALE_GLITCH_RATIO either direction).

    This is the signature of a decimal-shift / split-adjustment artifact. It is
    exactly what corrupted KLAC's served scan on 2026-06-12: a correct 254.54
    snapshot bar got appended onto a stored prior-session bar sitting at ~2413
    (~10x scale), so day_change_pct = 254.54 / 2413 - 1 collapsed to -89.45%
    (and the 200-day MA inflated, flipping dist_200_pct to -81.83%). Pure
    function — no Mongo, no network — so it unit-tests like ``_drop_phantom_tail``.
    Returns False (i.e. "not a glitch") on any non-positive or unparseable input,
    so a data hiccup never trips the guard on a legitimate bar.
    """
    try:
        a, b = float(new_close), float(prev_close)
    except (TypeError, ValueError):
        return False
    if a <= 0 or b <= 0:
        return False
    r = a / b
    return r >= _SCALE_GLITCH_RATIO or r <= 1.0 / _SCALE_GLITCH_RATIO


# Staleness is judged primarily in TRADING days (market sessions missed), not
# calendar days. A delisted/halted name that stopped ~12 calendar days ago is
# ~8 market sessions stale — but 12 < 14, so the old calendar-only guard let it
# leak onto the scan / Breakouts board with a frozen, weeks-old "breakout" (KALV,
# Chiesi M&A 2026-06; CFLT before it). The trading-day gate catches it while
# staying clear of normal weekend / holiday gaps (a name is at most 1-2 sessions
# behind even after the longest holiday stretch). The calendar value is kept as
# an outer ceiling.
STALE_MAX_TRADING_DAYS = 6        # > 6 missed market sessions = stale
STALE_MAX_CALENDAR_DAYS = 14      # outer ceiling (kept for the sane-bounds lock)


def is_stale(
    df: Optional[pd.DataFrame],
    asof: Optional[pd.Timestamp] = None,
    max_days: int = STALE_MAX_CALENDAR_DAYS,
    max_trading_days: int = STALE_MAX_TRADING_DAYS,
) -> bool:
    """True when the newest bar is more than ``max_trading_days`` MARKET SESSIONS
    old (or past the ``max_days`` calendar ceiling) — the symbol has stopped
    printing daily bars (delisted, halted, renamed, or a persistent data gap).
    Such a name has no live price and no chart, and must not surface in the scan
    or the buyable tier: a frozen last bar reads as a pocket pivot / breakout and
    leaks into is_buyable and the Breakouts board (KALV, last real bar ~12
    calendar / ~8 trading days back after the Chiesi acquisition — fresh under
    the old 14-calendar guard, stale under the 6-trading-day one; CFLT before
    it). ``asof`` defaults to today (ET). Conservative: returns False on any
    error so a parsing hiccup never silently empties the scan."""
    if df is None or len(df) == 0:
        return True
    try:
        last_ts = pd.Timestamp(df.index[-1]).normalize()
        if asof is None:
            asof = pd.Timestamp.now(tz="America/New_York").tz_localize(None).normalize()
        else:
            asof = pd.Timestamp(asof).normalize()
        cal_gap = (asof - last_ts).days
        if cal_gap <= 0:
            return False                       # current / future bar — fresh
        # Market sessions between the last bar and asof (Mon-Fri; holidays
        # over-count harmlessly, well within the 6-session margin).
        trading_gap = max(0, len(pd.bdate_range(last_ts, asof)) - 1)
        return trading_gap > max_trading_days or cal_gap > max_days
    except Exception:
        return False


def load_prices(symbol: str, period: str = DEFAULT_PERIOD, force: bool = False) -> Optional[pd.DataFrame]:
    """Return a DataFrame indexed by date with [open, high, low, close, volume].

    Cache order: Mongo → parquet → fetch. None on failure (delisted, no data).
    A trailing phantom-duplicate bar is stripped at read time (see
    ``_drop_phantom_tail``) so detectors never see a placeholder last session,
    and a curated foreign head (another security's bars under a reused ticker,
    2026-09-29) is dropped on every return path (see ``_cut_foreign_head``).

    Store floor (2026-12-19): a fetch is made and STORED at
    ``_store_period(period)`` — never less than ``DEFAULT_PERIOD`` — so a "1y"
    caller can no longer shorten the shared doc the scan reads. The fetch path
    returns the ``_window`` slice for ``period``: a "1y" caller gets the same 1-year slice
    it always got. A cache hit returns the stored frame as before."""
    if not force:
        df = _mongo_get(symbol)
        if df is not None:
            return _drop_phantom_tail(_cut_foreign_head(df, symbol))
        df = _parquet_get(symbol)
        if df is not None:
            # Backfill Mongo so subsequent reads stay there
            _mongo_put(symbol, df)
            return _drop_phantom_tail(_cut_foreign_head(df, symbol))

    df = _fetch(symbol, _store_period(period))
    if df is None or df.empty:
        return None

    _mongo_put(symbol, df)
    _parquet_put(symbol, df)
    return _window(_drop_phantom_tail(_cut_foreign_head(df, symbol)), period)


# ---------------------------------------------------------------------------
# Real-time upgrades — bulk snapshot (2026-05-25)
# ---------------------------------------------------------------------------

_SNAP_CHUNK = 250  # Massive allows up to 250 tickers per snapshot call

# Keep-alive HTTP (2026-09-21). A bare `requests.get` opens a fresh TLS
# connection per call. Measured in-container on 2026-09-21 (see
# backend/scripts/snapshot_cost_probe.py): a one-symbol bulk_snapshot took
# ~0.65 s on bare requests vs ~0.22 s on a reused Session — the handshake is
# most of a per-tile call. The Session is thread-local because bulk_snapshot
# runs inside ThreadPoolExecutor workers (chart_maps.board._attach_bars) and
# requests' Session is not documented as thread-safe.
#
# Recycled sessions (2026-10-06). Docker Desktop's gvisor forwarder never
# retires a flow the REMOTE side closes first, and an idle keep-alive socket is
# exactly that: the provider times it out and the forwarder keeps the entry
# forever (~14,750 after 10.5 days, 2026-10-05). So WE close the session first
# (see backend/http_hygiene.py for the rule):
#   IDLE_RECYCLE_SEC  a session idle this long is closed — above the 15 s
#                     live_feed poller cadence (keeps the keep-alive gain),
#                     below typical 60-75 s provider idle timeouts.
#   MAX_AGE_SEC       a busy session is recycled after 10 min — under
#                     server-side keep-alive request / time limits.
#   REAP_EVERY_SEC    one daemon reaper closes idle sessions, so a thread that
#                     stops calling still sends our FIN within 20 + 5 = 25 s.
IDLE_RECYCLE_SEC = 20.0
MAX_AGE_SEC = 600.0
REAP_EVERY_SEC = 5.0
_now = time.monotonic     # tests monkeypatch prices._now
_HTTP = threading.local()
_POOLS: list = []
_POOLS_LOCK = threading.Lock()
_REAPER_LOCK = threading.Lock()
_REAPER_STARTED = False


def _new_session():
    """A keep-alive `requests.Session` with a 4x16 HTTPS pool."""
    import requests as _req
    from requests.adapters import HTTPAdapter

    sess = _req.Session()
    sess.mount("https://", HTTPAdapter(pool_connections=4, pool_maxsize=16))
    return sess


class _Pooled:
    """One thread's recycled keep-alive Session. Only .get() is supported."""

    def __init__(self):
        self.lock = threading.Lock()
        self.sess = None
        self.born = 0.0
        self.last = 0.0
        self.owner = weakref.ref(threading.current_thread())

    def _stale(self, now) -> bool:
        return self.sess is not None and (now - self.last >= IDLE_RECYCLE_SEC
                                          or now - self.born >= MAX_AGE_SEC)

    def _close(self) -> None:
        s, self.sess = self.sess, None
        if s is not None:
            try:
                s.close()
            except Exception as exc:
                log.debug("prices._http: close failed: %s", exc)

    def get(self, url, **kw):
        if kw.get("stream"):
            raise ValueError("prices._http() sessions are recycled; stream=True is not supported")
        with self.lock:
            now = _now()
            if self._stale(now):
                self._close()
            if self.sess is None:
                self.sess, self.born = _new_session(), now
            try:
                return self.sess.get(url, **kw)
            except Exception:
                self._close()            # a failed connection is not reused
                raise
            finally:
                self.last = _now()


def _reap_once(now=None) -> int:
    """Close every stale pool whose lock is free (busy pools are skipped, never
    waited on). Drop pools whose owner thread is gone once they are closed.
    Returns how many sessions it closed."""
    if now is None:
        now = _now()
    closed = 0
    with _POOLS_LOCK:
        for p in list(_POOLS):
            if not p.lock.acquire(blocking=False):
                continue
            try:
                if p._stale(now):
                    p._close()
                    closed += 1
                t = p.owner()
                if p.sess is None and (t is None or not t.is_alive()):
                    _POOLS.remove(p)
            finally:
                p.lock.release()
    return closed


def _reaper_loop() -> None:
    while True:
        time.sleep(REAP_EVERY_SEC)
        try:
            _reap_once()
        except Exception as exc:
            log.debug("prices._http reaper: %s", exc)


def _ensure_reaper() -> None:
    """Start ONE daemon thread 'prices-http-reaper' (lazily, guarded by
    _REAPER_LOCK + _REAPER_STARTED) that sleeps REAP_EVERY_SEC then calls
    _reap_once() forever; exceptions are logged at DEBUG and swallowed."""
    global _REAPER_STARTED
    with _REAPER_LOCK:
        if _REAPER_STARTED:
            return
        t = threading.Thread(target=_reaper_loop, name="prices-http-reaper", daemon=True)
        t.start()
        _REAPER_STARTED = True


def _http() -> _Pooled:
    """The calling thread's recycled keep-alive session (created lazily)."""
    p = getattr(_HTTP, "pooled", None)
    if p is None:
        p = _HTTP.pooled = _Pooled()
        with _POOLS_LOCK:
            _POOLS.append(p)
        _ensure_reaper()
    return p


def with_today_bar(df, symbol: str, snap: Optional[dict] = None):
    """(frame, info): the daily frame with TODAY's live bar appended when the
    cached frame ends on an earlier session.

    Ajay 2026-09-03 (CHPT): the Supply/Demand tab read "nearest support 1.4%
    below" off the 09-02 close of 5.19 while the tape printed 9.14 (+76%) —
    the daily parquet is refreshed by the 4:30pm fast-scan, so every
    intraday read of the frame is a day stale. This overlays the Massive
    snapshot's day bar (open/high/low/close/volume) as one more row so zone
    reads, verdicts and charts see the session in progress. Nothing is
    written back: the cached frame stays closed-bars-only, the scanner never
    sees a partial bar, and the overlay is recomputed per read.

    Silent no-op (info["appended"] False) when there is no frame, no
    snapshot, the snapshot has no usable OHLC (pre-market zeros), or the frame
    already holds the snapshot's date (after the close + fast-scan).

    Two more rejections (2026-09-05, Ajay: "yes please fix the bugs"), both
    reusing guards `patch_latest_closes` already applies to the cache and
    that this overlay had skipped: a WEEKEND-dated bar (bulk_snapshot falls
    back to today-ET when `day.t` is absent, so a Saturday read stamps
    Friday's aggregate with Saturday's date), and a PHANTOM echo — the
    pre-session snapshot carrying the prior session's completed aggregate
    under today's date, detected exactly as `_drop_phantom_tail` does (same
    close AND same volume as the last closed bar). Either would have
    duplicated the last session for every zone / ATR / gap read and flagged
    it as today's live bar. A rejected snapshot reports `reason`.

    Extended hours (Ajay 2026-09-08: "enable pre market pricing and let me scan
    premarket hours … Also after hours"): the snapshot's last trade keeps
    printing from 04:00 ET while the day aggregate is still zero, and again
    after 16:00 while it is frozen. Pre-market → a flat synthetic bar at the
    print, opened at yesterday's close (info["source"] "premarket"); after-hours → the day bar's close
    (high/low widened) whether that bar is appended here or already in the
    frame ("afterhours", info["adjusted"]). info["session"] names the session
    the print came from; prints from another day or outside 04:00–20:00 ET
    change nothing.
    """
    info = {"appended": False, "adjusted": False, "date": None, "last_price": None,
            "source": "frame", "as_of_epoch": None, "reason": None, "session": None,
            # `partial` (2026-09-14): the LAST ROW of the returned frame is a
            # session still in progress — a structure reader must drop it.
            # True for an appended RTH / pre-market bar AND for the case the
            # 2026-09-05 closed-bars rule missed: the hourly `vcp-watch` cron
            # patches today's in-progress bar INTO the shared cache from
            # ~10:00 ET (`patch_latest_closes`), so from then until the 16:30
            # fast-scan the cache's last row IS today, `snap_date <= last_date`
            # held, this returned the frame untouched, and every "closed"
            # read — swings, ATR, gaps, the verdict price — used a partial bar
            # that was also up to an hour stale (NVDA repro: verdict at 210.96
            # 'into supply +1.4%' while the tape printed 216.50 inside it).
            "partial": False}
    if df is None or len(df) == 0:
        return df, info
    sym = (symbol or "").upper().strip()
    if snap is None:
        try:
            snap = (bulk_snapshot([sym]) or {}).get(sym) if sym else None
        except Exception as exc:                                # pragma: no cover
            log.debug("with_today_bar: snapshot failed for %s: %s", sym, exc)
            snap = None
    if not snap:
        return df, info
    try:
        o, h, l, c = (float(snap.get(k) or 0) for k in ("open", "high", "low", "close"))
        v = float(snap.get("volume") or 0)
        snap_date = str(snap.get("date") or "")[:10]
    except (TypeError, ValueError):
        return df, info
    try:
        last_date = pd.Timestamp(df.index[-1]).date().isoformat()
    except Exception:                                           # pragma: no cover
        return df, info
    lt = extended_print(snap)
    day_ok = bool(snap_date) and min(o, h, l, c) > 0
    if not day_ok:
        # Pre-market (2026-09-08): the day aggregate is all zeros until the
        # open, so the only price is the last trade. A pre-market print dated
        # after the frame's last bar becomes a synthetic GAP bar — open at
        # yesterday's close, close at the print, high/low the span between
        # them, volume 0 — so zones, room and charts read the pre-market tape
        # AND the chart shows the move (Ajay 2026-09-08 IONS, −10% pre-market:
        # the first cut drew a flat o=h=l=c tick that was invisible beside the
        # close, so "Maps are not accurate"). The snapshot carries no
        # pre-market high/low, so the span is the honest extent of what is
        # known; `s: "pre"` on the bar tells the chart to shade it. Yesterday's
        # after-hours print, a weekend stamp or a print before 04:00 ET add
        # nothing.
        if lt and lt["session"] == "premarket" and lt["date"] > last_date:
            try:
                prev = float(snap.get("prev_day_close") or 0)
            except (TypeError, ValueError):
                prev = 0.0
            o_ = prev if prev > 0 else lt["price"]
            out = _append_row(df, lt["date"], o_, max(o_, lt["price"]), min(o_, lt["price"]),
                              lt["price"], 0.0)
            if out is not None:
                info.update(appended=True, date=lt["date"], last_price=lt["price"],
                            source="premarket", session="premarket", as_of_epoch=lt["epoch"],
                            partial=True)
                return out, info
        return df, info
    if snap_date <= last_date:
        info.update(date=last_date)
        # After-hours on a day the frame already holds (after the 16:30
        # fast-scan): the last closed bar is extended in the RETURNED copy —
        # close = the print, high/low widened — never in the cache.
        if lt and lt["session"] == "afterhours" and lt["date"] == last_date == snap_date:
            out = df.copy()
            _extend_last_row(out, lt["price"])
            info.update(adjusted=True, last_price=lt["price"], source="afterhours",
                        session="afterhours", as_of_epoch=lt["epoch"])
            return out, info
        # Regular hours on a day the frame already holds (2026-09-14): the
        # hourly cache patch put today's IN-PROGRESS bar there. Refresh that
        # row from the snapshot in the RETURNED copy (the cache stays as it
        # is) and say the row is partial, so the reader prices off the live
        # print and reads structure off the bars before it.
        if lt and lt["session"] == "rth" and lt["date"] == last_date == snap_date:
            out = df.copy()
            try:
                for k, val in (("open", o), ("high", h), ("low", l),
                               ("close", c), ("volume", v)):
                    if k in out.columns:
                        out.iloc[-1, out.columns.get_loc(k)] = val
            except Exception as exc:                            # pragma: no cover
                log.debug("with_today_bar: rth refresh failed for %s: %s", sym, exc)
                out = df
            info.update(adjusted=True, partial=True, last_price=c,
                        source="rth_refresh", session="rth", as_of_epoch=lt["epoch"])
            return out, info
        return df, info
    try:
        if pd.Timestamp(snap_date).weekday() >= 5:            # 5 = Sat, 6 = Sun
            info.update(reason=f"weekend-dated snapshot bar ({snap_date}) rejected")
            return df, info
    except (TypeError, ValueError):
        info.update(reason=f"unparseable snapshot date ({snap_date!r})")
        return df, info
    out = _append_row(df, snap_date, o, h, l, c, v)
    if out is None:
        info.update(reason="snapshot echoes the prior session (phantom duplicate "
                           "close+volume) — not appended")
        return df, info
    as_of = lt["epoch"] if lt else _trade_epoch(snap.get("last_trade_ts_ms"))
    source, session, last_price = "snapshot", "rth", c
    if lt and lt["date"] == snap_date:
        session = lt["session"]
        if session == "afterhours":
            # 16:00–20:00 ET before the fast-scan: the day bar is complete and
            # the tape has moved on — carry the after-hours print as the close.
            _extend_last_row(out, lt["price"])
            source, last_price = "afterhours", lt["price"]
    # An appended bar is a session in progress unless the print says the day
    # is over (after-hours): the day bar is then complete and may be read.
    info.update(appended=True, date=snap_date, last_price=last_price, source=source,
                session=session, as_of_epoch=as_of,
                partial=(session != "afterhours"))
    return out, info


def _append_row(df, date: str, o: float, h: float, l: float, c: float, v: float):
    """`df` + one bar at `{date} 04:00` (the frame's convention), or None when
    the bar is a phantom echo of the last closed bar (same close AND volume —
    the test `_drop_phantom_tail` applies to the cache)."""
    cols = list(df.columns)
    row = {k: None for k in cols}
    for k, val in (("open", o), ("high", h), ("low", l), ("close", c), ("volume", v)):
        if k in row:
            row[k] = val
    ts = pd.Timestamp(f"{date} 04:00:00")
    if getattr(df.index, "tz", None) is not None:
        ts = ts.tz_localize(df.index.tz)
    out = pd.concat([df, pd.DataFrame([row], index=[ts], columns=cols)])
    out.index.name = df.index.name
    healed = _drop_phantom_tail(out)
    if healed is None or len(healed) < len(out):
        return None
    return out


def _extend_last_row(out, px: float) -> None:
    """Carry an after-hours print into the frame's last bar: close = print,
    high/low widened to include it. Mutates `out` (always a copy)."""
    i = out.index[-1]
    out.loc[i, "close"] = float(px)
    if "high" in out.columns:
        out.loc[i, "high"] = max(float(out.loc[i, "high"] or 0), float(px))
    if "low" in out.columns:
        lo = out.loc[i, "low"]
        out.loc[i, "low"] = float(px) if not lo or lo <= 0 else min(float(lo), float(px))


def _trade_epoch(ts_ms) -> Optional[float]:
    """Massive's last-trade stamp → epoch seconds (ns and ms stamps both seen)."""
    try:
        ts = float(ts_ms)
    except (TypeError, ValueError):
        return None
    if ts <= 0:
        return None
    return ts / 1e9 if ts > 1e15 else ts / 1e3


def trade_session(et) -> str:
    """Which session an ET wall-clock stamp falls in: 'premarket' 04:00–09:30,
    'rth' 09:30–16:00, 'afterhours' 16:00–20:00, else 'closed' (weekends
    closed). On an NYSE half day (`supply_demand.timeframes.HALF_DAYS`) the
    regular session ends 13:00 and the extended one 17:00
    (`market_hours.session_hours`, 2026-12-24). Exchange hours only: the
    FULL-holiday calendar is NOT applied — the callers that gate on trading
    days apply that themselves (a holiday at 11:00 still reads 'rth')."""
    if et.weekday() >= 5:
        return "closed"
    m = et.hour * 60 + et.minute
    if 240 <= m < 570:
        return "premarket"
    if 570 <= m < 960:
        s = "rth"
    elif 960 <= m < 1200:
        s = "afterhours"
    else:
        return "closed"
    if m < 780:
        return s                    # before 13:00 no calendar read (runs per row over the whole market)
    try:
        from market_hours.session_hours import extended_close, is_half_day, regular_close
        d = et.date()
        if not is_half_day(d):
            return s
        ext, reg = extended_close(d), regular_close(d)
    except Exception as exc:
        log.warning("trade_session: half-day calendar unavailable, ordinary hours: %s", exc)
        return s
    if m >= ext.hour * 60 + ext.minute:
        return "closed"
    if s == "rth" and m >= reg.hour * 60 + reg.minute:
        return "afterhours"
    return s


def extended_print(snap: Optional[dict]) -> Optional[dict]:
    """{price, epoch, date, session} of the snapshot's last trade (the print
    that keeps moving through pre-market and after-hours while the day
    aggregate is zero or frozen), or None without a priced, stamped trade."""
    if not snap:
        return None
    try:
        px = float(snap.get("last_trade_price") or 0)
    except (TypeError, ValueError):
        return None
    epoch = _trade_epoch(snap.get("last_trade_ts_ms"))
    if px <= 0 or epoch is None:
        return None
    try:
        et = datetime.fromtimestamp(epoch, tz=ZoneInfo("America/New_York"))
    except (OverflowError, OSError, ValueError):
        return None
    return {"price": px, "epoch": epoch, "date": et.date().isoformat(),
            "session": trade_session(et)}

def _snapshot_row(item: dict) -> dict:
    """One Massive snapshot `tickers[]` item -> the row every caller reads.

    Extracted 2026-10-13 from `bulk_snapshot` (byte-identical output, pinned in
    tests/test_prices_market_snapshot.py) so the whole-market call
    `market_snapshot` maps an item through the SAME code — two mappers for one
    payload would drift the first time Massive adds a field. PURE."""
    day = item.get("day") or {}
    # Use the start-of-day timestamp from `day.t`; fall back to today-ET.
    # IMPORTANT (2026-05-27): normalize in US/Eastern, not UTC.
    # Calling .normalize() directly on a UTC Timestamp truncates to
    # midnight UTC, which rolls over to "tomorrow" any time after
    # 8 PM ET (= midnight UTC). That bug appended future-dated bars
    # every evening and silently broke VCP / Kell detectors that
    # read the tail of the series. Convert to America/New_York
    # before normalizing so a bar timestamped at any point during
    # the May 27 ET session always stores as 2026-05-27.
    day_t = day.get("t")
    if day_t:
        bar_date = (
            pd.Timestamp(day_t, unit="ms", tz="UTC")
            .tz_convert("America/New_York")
            .normalize()
            .tz_localize(None)
        )
    else:
        bar_date = (
            pd.Timestamp.now(tz="America/New_York")
            .normalize()
            .tz_localize(None)
        )
    # Extended-hours surface (2026-05-26): expose lastTrade +
    # prevDay so the frontend can render pre-market / after-hours
    # prints with a session badge. Display-only — SEPA scoring
    # still uses `close` (the regular-session close).
    last_trade = item.get("lastTrade") or {}
    prev_day = item.get("prevDay") or {}
    # Massive's latest minute bar (2026-09-30, the 🛡️ Resiliency tab's
    # pre-market volume): `av` = the day's accumulated shares so far,
    # `t` = that minute's stamp in MILLISECONDS (lastTrade.t is ns).
    # Pre-open the `day` bar is all zeros (probe 2026-09-30), so this is
    # the only pre-market volume the snapshot carries. Additive — never
    # read by the SEPA scorer.
    mn = item.get("min") or {}
    return {
        "open":             day.get("o"),
        "high":             day.get("h"),
        "low":              day.get("l"),
        "close":            day.get("c"),
        "volume":           day.get("v"),
        "vwap":             day.get("vw"),
        "date":             bar_date,
        "change_pct":       item.get("todaysChangePerc"),
        # Extended-hours fields (additive — never read by SEPA scorer)
        "last_trade_price": last_trade.get("p"),
        "last_trade_ts_ms": last_trade.get("t"),
        "prev_day_close":   prev_day.get("c"),
        "todays_change":    item.get("todaysChange"),
        "min_av":           mn.get("av"),
        "min_t_ms":         mn.get("t"),
    }


def _wire_map(syms) -> dict:
    """{massive spelling: what the caller asked for} — upper-cased, blanks dropped, first asker wins. PURE.

    Moved out of `bulk_snapshot` 2026-12-19 (byte-identical) so the spelling
    rule (`symbols.for_massive(symbols.resolve(sym))`) is written once."""
    asked: dict[str, str] = {}
    for s in syms:
        canon = (s or "").strip().upper()
        if canon:
            asked.setdefault(symbols.for_massive(symbols.resolve(canon)), canon)
    return asked


def bulk_snapshot(syms: list[str]) -> dict[str, dict]:
    """Fetch today's OHLCV snapshot for up to N tickers in one Massive call.

    Massive endpoint: GET /v2/snapshot/locale/us/markets/stocks/tickers
    Returns {SYMBOL: {open, high, low, close, volume, vwap, date, change_pct}}
    Missing or errored symbols are simply absent from the dict.

    Keys come back in OUR spelling, not Massive's. The request goes out as
    BRK.B / ECHO and the response is mapped back to BRK-B / SATS, so a caller
    that asked for a symbol always finds that symbol in the result — a live
    quote silently filed under a name nobody asked for is the same as no quote.
    """
    key = stocks_key()
    if not key:
        return {}
    try:
        import requests as _req
    except ImportError:
        return {}

    # {massive spelling -> what the caller asked for}
    asked = _wire_map(syms)
    wire = list(asked)

    result: dict[str, dict] = {}
    chunks = [wire[i : i + _SNAP_CHUNK] for i in range(0, len(wire), _SNAP_CHUNK)]
    for chunk in chunks:
        try:
            r = _http().get(
                "https://api.massive.com/v2/snapshot/locale/us/markets/stocks/tickers",
                params={"tickers": ",".join(chunk), "apiKey": key},
                timeout=15,
            )
            if r.status_code != 200:
                log.warning("bulk_snapshot: HTTP %s for chunk of %d", r.status_code, len(chunk))
                continue
            for item in (r.json() or {}).get("tickers") or []:
                sym = (item.get("ticker") or "").upper()
                sym = asked.get(sym, sym)
                if not sym:
                    continue
                result[sym] = _snapshot_row(item)
        except Exception as exc:
            log.warning("bulk_snapshot: chunk failed: %s", _scrub_key(exc))

    log.info("bulk_snapshot: fetched %d/%d symbols", len(result), len(wire))
    return result


# ---------------------------------------------------------------------------
# Whole-market snapshot (2026-10-13, the Gajjala's tab)
# ---------------------------------------------------------------------------
_MARKET_SNAPSHOT_URL = "https://api.massive.com/v2/snapshot/locale/us/markets/stocks/tickers"


def market_snapshot_with_meta(include_otc: bool = False) -> tuple[dict, dict]:
    """(rows, meta) for EVERY US stock Massive lists — ONE call, no `tickers`.

    Measured 2026-10-13 08:23 / 08:38 ET: HTTP 200 in 0.49–0.56 s, ~5.7 MB
    decoded, 13,268 tickers — against 54 calls of `_SNAP_CHUNK` through
    `bulk_snapshot`. Each item goes through `_snapshot_row` (the bulk mapper),
    keyed in our dash spelling (`symbols.for_yahoo`: BRK.B → BRK-B).

    `meta = {http, wall_s, bytes, n}` (+ `error` on a failure). A non-200, a
    transport error or no key returns `({}, meta)` and never raises; the
    exception text goes through `_scrub_key` (the URL carries the key)."""
    meta: dict = {"http": None, "wall_s": None, "bytes": 0, "n": 0}
    key = stocks_key()
    if not key:
        meta["error"] = "no stocks key"
        return {}, meta
    t0 = time.perf_counter()
    try:
        r = _http().get(_MARKET_SNAPSHOT_URL,
                        params={"apiKey": key, "include_otc": "true" if include_otc else "false"},
                        timeout=30)
        meta["http"] = r.status_code
        meta["wall_s"] = round(time.perf_counter() - t0, 3)
        if r.status_code != 200:
            meta["error"] = f"HTTP {r.status_code}"
            log.warning("market_snapshot: HTTP %s", r.status_code)
            return {}, meta
        try:
            meta["bytes"] = len(r.content or b"")
        except Exception:                                       # noqa: BLE001
            meta["bytes"] = 0
        rows: dict[str, dict] = {}
        for item in (r.json() or {}).get("tickers") or []:
            if not isinstance(item, dict):
                continue
            sym = symbols.for_yahoo((item.get("ticker") or "").strip().upper())
            if sym:
                rows[sym] = _snapshot_row(item)
        meta["n"] = len(rows)
        return rows, meta
    except Exception as exc:                                    # noqa: BLE001
        meta["wall_s"] = round(time.perf_counter() - t0, 3)
        meta["error"] = _scrub_key(exc)
        log.warning("market_snapshot: failed: %s", _scrub_key(exc))
        return {}, meta


def market_snapshot(include_otc: bool = False) -> dict:
    """`market_snapshot_with_meta(...)[0]` — the rows only."""
    return market_snapshot_with_meta(include_otc=include_otc)[0]


def closed_daily_frame(symbol: str, *, now=None, period: str = "1y",
                       use_cache: bool = True) -> Optional[pd.DataFrame]:
    """Daily bars dated BEFORE today (ET) — and NOTHING is written to any cache.

    For off-universe small caps (the Gajjala's 🎾 squeeze-history chip):
    `load_prices` on a cache miss stores the fetch — today's PARTIAL bar
    included — under the 20 h TTL, and every daily reader then sees a
    half-session as a closed day. Here the cached frame is used only when it
    already holds the last MARKET day before today (a stale cache would hide the
    recent sessions the chip counts); otherwise `_fetch` and drop the copy.
    "Last market day" is the house calendar's `prev_market_day` — `BDay`
    ignores holidays, so on the session after a weekday holiday the cache
    never held the "last weekday" and every call re-fetched.
    `now` (ET clock, injectable) decides "today". None on no data.

    `use_cache=False` (2026-10-15, supply_demand.index_zones for TLT / UUP /
    GLD): skip the cache READ too and always `_fetch`. The default accepts a
    cached frame that holds the last market day, and an intraday-written cache
    bar (an in-session `load_prices` fetch) does hold it — so `use_cache=False`
    is the only setting an unfinished cached bar cannot reach. Nothing is
    written on either setting, and a failed fetch is None, never a cache
    fallback."""
    try:
        et_now = pd.Timestamp.now(tz="America/New_York") if now is None else pd.Timestamp(now)
        if et_now.tzinfo is not None:                           # a naive `now` is read as ET
            et_now = et_now.tz_convert("America/New_York").tz_localize(None)
        today = et_now.normalize()
        if use_cache:
            from catalysts.medical.reaction import prev_market_day
            last_session = pd.Timestamp(prev_market_day(today.date()))
            df = _mongo_get(symbol)
            if df is None:
                df = _parquet_get(symbol)
            if df is None or df.empty or pd.Timestamp(df.index.max()).normalize() < last_session:
                df = _fetch(symbol, period)
        else:
            df = _fetch(symbol, period)
        if df is None or df.empty:
            return None
        df = _drop_phantom_tail(_cut_foreign_head(df, symbol))
        if df is None or df.empty:
            return None
        idx = pd.DatetimeIndex(df.index)
        if idx.tz is not None:
            idx = idx.tz_convert("America/New_York").tz_localize(None)
        out = df[idx.normalize() < today]
        return out if not out.empty else None
    except Exception as exc:                                    # noqa: BLE001
        log.warning("closed_daily_frame %s: %s", symbol, _scrub_key(exc))
        return None


# ---------------------------------------------------------------------------
# Closed-day settle (2026-12-19)
# ---------------------------------------------------------------------------
# The 16:30 fast-scan's patch stores volume as of 16:30, and nothing corrected
# it until the weekend's full refetch: 2 of 3 scan names sat below the final
# tape on 12-14..12-17 (AVPT 12-14: 1,341,730 stored vs 2,605,319 final). Each
# patch call now first settles the last CLOSED market day against Massive's
# grouped-daily FINAL bar — one call, explicit date.
_PATCH_TAIL_BARS = 5     # stored tail read by the patcher and the settle (was the literal `$slice: -5`)
_GROUPED_URL_FMT = "https://api.massive.com/v2/aggs/grouped/locale/us/market/stocks/{day}"   # == sepa.levered_etf.GROUPED_URL_FMT (test-pinned)
_SETTLE_VOL_EPS = 1.0    # shares — the snapshot's integer `v` vs the aggregate's decimal volume (12-18: 1,751 of 1,751 within 1 share)
_SETTLE_PX_EPS = 1e-6    # float noise, not a price rule


def _stored_day(b: dict) -> str:
    """ISO day of a stored cache bar ("" when it has no date). PURE.

    Lifted 2026-12-19 from `patch_latest_closes` (it was the nested `_bar_iso`,
    same body). A stored bar's stamp is 00:00 (snapshot), 02:00 / 04:00 / 05:00
    (full fetch) — the DAY is what identifies the session."""
    d = b.get("date")
    if d is None:
        return ""
    if hasattr(d, "date"):
        return d.date().isoformat()
    return str(d)[:10]


def _iso_day(day) -> str:
    """`datetime.date` / datetime / Timestamp / ISO string -> 'YYYY-MM-DD'. Raises on garbage."""
    from datetime import date as _date
    if isinstance(day, str):
        return _date.fromisoformat(day.strip()[:10]).isoformat()
    if isinstance(day, datetime):              # pd.Timestamp is a datetime
        return day.date().isoformat()
    if isinstance(day, _date):
        return day.isoformat()
    raise TypeError(f"not a day: {day!r}")


def grouped_daily(day, *, http=None, key=None) -> tuple:
    """({WIRE: {"open","high","low","close","volume"}}, ok) — Massive's grouped-daily FINAL bars for ONE day.

    The ONE full-bar grouped reader (`sepa.levered_etf.fetch_grouped` keeps only
    [v, vw, c]); `settle_closed_bars` and `sepa.repair_price_history` call it.
    ONE GET of `_GROUPED_URL_FMT` (adjusted=true, timeout 30 s) through
    `_http()` unless `http` is passed. Keys are Massive's spelling (`T`) as sent;
    a row whose `T` is not already upper case is DROPPED, never upper-cased —
    Massive spells preferreds in mixed case (`TpC` = AT&T pref C next to `TPC`
    = Tutor Perini, 12-18), so upper-casing merged them and the last row won.
    Lookups go through `for_massive(resolve())`, always upper case. A row with a missing or non-positive open, close or volume is dropped (the
    `_fetch_massive` rule). The key is checked BEFORE any HTTP: no key ->
    ({}, False) with zero calls. Non-200 / bad body / empty / exception ->
    ({}, False); never raises; exception text through `_scrub_key`."""
    if key is None:
        key = stocks_key()
    if not key:
        return {}, False
    try:
        iso = _iso_day(day)
        sess = http if http is not None else _http()
        r = sess.get(_GROUPED_URL_FMT.format(day=iso),
                     params={"adjusted": "true", "apiKey": key}, timeout=30)
        if r.status_code != 200:
            log.warning("grouped_daily %s: HTTP %s", iso, r.status_code)
            return {}, False
        results = (r.json() or {}).get("results") or []
        out: dict = {}
        for row in results:
            try:
                sym = str(row.get("T") or "").strip()
                if not sym or sym != sym.upper():
                    continue
                o, h, l, c, v = (row.get(k) for k in ("o", "h", "l", "c", "v"))
                if o is None or c is None or v is None:
                    continue
                bar = {"open": float(o), "high": float(h), "low": float(l),
                       "close": float(c), "volume": float(v)}
            except (AttributeError, TypeError, ValueError):
                continue
            if bar["open"] <= 0 or bar["close"] <= 0 or bar["volume"] <= 0:
                continue
            out[sym] = bar
        if not out:
            log.warning("grouped_daily %s: no rows", iso)
            return {}, False
        return out, True
    except Exception as exc:                                    # noqa: BLE001
        log.warning("grouped_daily %s: failed: %s", day, _scrub_key(exc))
        return {}, False


def settle_closed_bars(syms, *, day=None, now=None, final=None, coll=None) -> dict:
    """Overwrite each name's stored bar for the last CLOSED market day with Massive's final bar.

    Returns {"ok", "day", "checked", "settled", "unchanged", "no_bar",
    "no_final", "scale_glitch", "bad", "raced"} (+ "reason" when ok is False).

    `day` defaults to `prev_market_day(today ET)`; a `date` or ISO string is
    accepted (the catch-up line). A day on or after today is refused ("not
    closed"). ONE grouped-daily call (`final` injectable), ONE find of the
    stored tail (`_PATCH_TAIL_BARS` bars). Per doc: no bar for the day ->
    no_bar; no row in the final map -> no_final; a `_is_scale_glitch` close ->
    cached_at 0 and no overwrite (the patcher's own response); equal within
    `_SETTLE_VOL_EPS` shares and `_SETTLE_PX_EPS` -> unchanged; else the bar
    is replaced in place (stamp kept, `cached_at` NOT touched). Final wins in
    both directions. A doc that raises is counted `bad` and the rest go on; a
    write that matched nothing (a full fetch re-stamped the day meanwhile) is
    `raced`. Never appends, never touches any other day.

    Guaranteed: after a patch call whose settle returned `ok`, the last closed
    market day is Massive's final bar for every name in that call that has the
    day in its last `_PATCH_TAIL_BARS` stored bars and a row in the grouped
    response.
    Not guaranteed: an older day (the grouped call failed and was swallowed,
    host asleep, Docker down), or a name that was in no patch call that day.
    Those stay as of 16:30 until the weekend's full refetch — or the catch-up
    line (`settle_closed_bars(syms, day="YYYY-MM-DD")`).
    Today's bar is "as of the scan", as before.
    """
    out = {"ok": False, "day": None, "checked": 0, "settled": 0, "unchanged": 0, "no_bar": 0,
           "no_final": 0, "scale_glitch": 0, "bad": 0, "raced": 0}

    def _refuse(reason: str) -> dict:
        out["reason"] = reason
        log.warning("settle_closed_bars: day=%s NOT settled (%s) — bars stay as of the last scan "
                    "until the next patch or the weekend refetch", out["day"], reason)
        return out

    et_now = pd.Timestamp.now(tz="America/New_York") if now is None else pd.Timestamp(now)
    if et_now.tzinfo is not None:                               # a naive `now` is read as ET
        et_now = et_now.tz_convert("America/New_York").tz_localize(None)
    today = et_now.date()
    if day is None:
        from catalysts.medical.reaction import prev_market_day
        day = prev_market_day(today)
    day_iso = _iso_day(day)
    out["day"] = day_iso
    if day_iso >= today.isoformat():
        return _refuse("not closed")

    if coll is None:
        coll = _get_mongo()
    if coll is None:
        return _refuse("no mongo")
    asked = sorted({(s or "").strip().upper() for s in (syms or [])} - {""})
    if not asked:
        out["ok"] = True
        return out

    if final is None:
        final, got = grouped_daily(day_iso)
        if not got:
            return _refuse("no final bars")
    if not final:
        return _refuse("no final bars")

    docs = list(coll.find({"symbol": {"$in": asked}},
                          {"symbol": 1, "bars": {"$slice": -_PATCH_TAIL_BARS}}))
    out["checked"] = len(docs)
    for doc in docs:
        sym = doc.get("symbol") if isinstance(doc, dict) else None
        try:
            stored = next((b for b in (doc.get("bars") or []) if _stored_day(b) == day_iso), None)
            if stored is None:
                out["no_bar"] += 1
                continue
            row = final.get(symbols.for_massive(symbols.resolve(sym)))
            if row is None:
                out["no_final"] += 1
                continue
            if _is_scale_glitch(row["close"], stored.get("close")):
                log.warning("settle_closed_bars: scale glitch for %s on %s (final close=%s vs stored %s) — "
                            "expiring cache to force a clean full refetch",
                            sym, day_iso, row["close"], stored.get("close"))
                coll.update_one({"symbol": sym}, {"$set": {"cached_at": 0}})
                out["scale_glitch"] += 1
                continue
            new_bar = {
                "date":   stored["date"],
                "open":   float(row["open"]),
                "high":   float(row["high"]),
                "low":    float(row["low"]),
                "close":  float(row["close"]),
                "volume": float(row["volume"]),
            }
            # Every stored field is parsed (no short-circuit): a stored bar with a
            # None / string field raises here and is counted `bad`.
            d_vol = abs(new_bar["volume"] - float(stored["volume"]))
            d_px = max(abs(new_bar[k] - float(stored[k])) for k in ("open", "high", "low", "close"))
            if d_vol <= _SETTLE_VOL_EPS and d_px <= _SETTLE_PX_EPS:
                out["unchanged"] += 1
                continue
            res = coll.update_one({"symbol": sym, "bars.date": stored["date"]},
                                  {"$set": {"bars.$": new_bar}})
            if getattr(res, "matched_count", 0) == 1:
                out["settled"] += 1
            else:
                out["raced"] += 1
        except Exception as exc:                                # noqa: BLE001
            out["bad"] += 1
            log.warning("settle_closed_bars: %s on %s skipped: %s", sym, day_iso, _scrub_key(exc))

    out["ok"] = True
    log.info("settle_closed_bars: day=%s checked=%d settled=%d unchanged=%d no_bar=%d no_final=%d "
             "scale_glitch=%d bad=%d raced=%d", day_iso, out["checked"], out["settled"], out["unchanged"],
             out["no_bar"], out["no_final"], out["scale_glitch"], out["bad"], out["raced"])
    return out


def patch_latest_closes(syms: list[str]) -> dict:
    """Append today's close to every already-cached symbol using bulk snapshot.

    Instead of re-downloading 2 years of history when the 20h TTL expires,
    we grab just the latest bar for every ticker in one bulk API call and
    append it to the existing Mongo-cached series. The TTL is also reset so
    the scan workers see a fresh cache hit and skip the full re-fetch.

    Symbols not yet cached are left alone — the scan worker will do a full
    history fetch for them as usual.

    2026-12-19, three changes:
      - FIRST, before the snapshot, `settle_closed_bars(syms)` overwrites the
        last CLOSED market day with Massive's grouped-daily final bar (one
        call). A failure is logged and the patch proceeds. Guaranteed / not
        guaranteed: see `settle_closed_bars`. Today's bar stays "as of the scan".
      - Today's stored bar is matched by its DAY (`_stored_day`) and the update
        filters on the stored bar's OWN stamp, so a bar a full fetch wrote
        (02:00 / 04:00 / 05:00 UTC) is overwritten too, stamp preserved. Before,
        the filter used the 00:00 snapshot date, matched nothing, and the
        mid-session bar froze (KOD 12-18: 123.43 stored, 121.08 real).
      - The append guard uses the read guard's echo test (`_is_phantom_echo` ->
        `_drop_phantom_tail`), so a settled DECIMAL volume does not switch it off.

    Returns stats dict: {patched, already_current, no_cache, total_snapshot}
    (+ phantom_skipped, scale_glitch_healed when a snapshot came back) and,
    always, {settled, settle_day, settle_ok} from the settle.
    """
    settle = {"ok": False, "day": None, "settled": 0}
    try:
        settle = settle_closed_bars(syms)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("patch_latest_closes: settle failed (%s) — proceeding", _scrub_key(exc))
    settle_keys = {
        "settled":    settle.get("settled", 0),
        "settle_day": settle.get("day"),
        "settle_ok":  bool(settle.get("ok")),
    }

    snaps = bulk_snapshot(syms)
    if not snaps:
        return {"patched": 0, "already_current": 0, "no_cache": 0, "total_snapshot": 0, **settle_keys}

    coll = _get_mongo()
    patched = already_current = no_cache = phantom_skipped = scale_glitch_healed = 0

    for sym, bar in snaps.items():
        # Skip bars with any missing or zero price field (0 = no session today,
        # i.e. weekend/holiday response from Massive).
        if any(not bar.get(k) for k in ("open", "high", "low", "close", "volume")):
            continue
        bar_date: pd.Timestamp = bar["date"]
        if bar_date is None:
            continue
        bar_iso = bar_date.date().isoformat()

        # Safety net (2026-05-27): refuse to store bars dated in the future.
        # With the TZ fix in bulk_snapshot() above this should be impossible,
        # but the guard makes a regression in date handling fail loud instead
        # of silently corrupting the cache.
        et_today_iso = (
            pd.Timestamp.now(tz="America/New_York").normalize().date().isoformat()
        )
        if bar_iso > et_today_iso:
            log.warning(
                "patch_latest_closes: refusing future-dated bar for %s (%s > %s)",
                sym, bar_iso, et_today_iso,
            )
            continue

        # Reject WEEKEND-dated bars (2026-05-31). On a Saturday/Sunday run,
        # Massive returns the last (Friday) session's OHLCV, but when `day.t`
        # is absent the date falls back to "today" — so it appends a phantom
        # weekend bar: a near-duplicate of Friday with a drifted volume. The
        # future-date guard above misses it (Sat bar dated today-is-Sat is not
        # "future"). That phantom bar shifts every symbol's 25-bar volume
        # window by one and flips borderline distribution calls (e.g. BB
        # sitting on the 3/4 distribution-day threshold → wrong S2/S3). Real
        # daily bars only ever fall Mon–Fri.
        if bar_date.weekday() >= 5:  # 5 = Saturday, 6 = Sunday
            log.warning(
                "patch_latest_closes: skipping weekend-dated bar for %s (%s, weekday %d)",
                sym, bar_iso, bar_date.weekday(),
            )
            continue

        # Load just the tail of the stored series (last 5 rows is enough to
        # check whether today is already present).
        doc = None
        if coll is not None:
            try:
                doc = coll.find_one({"symbol": sym}, {"bars": {"$slice": -_PATCH_TAIL_BARS}, "cached_at": 1})
            except Exception:
                pass

        if not doc or not doc.get("bars"):
            no_cache += 1
            continue

        # Check if today is already in the tail (by DAY — module-level since 2026-12-19)
        _bar_iso = _stored_day

        # Decimal-shift / scale-glitch guard (2026-06-15). Compare today's
        # snapshot close against the most recent stored bar from a PRIOR session
        # (strictly before bar_iso). If they differ by a factor no real session
        # can produce, the stored history is at the wrong decimal scale (left by
        # an earlier bad full-history fetch) — appending or overwriting a
        # correct-scale bar on top yields the KLAC 2026-06-12 signature:
        # day_change_pct = correct / wrong-scale-prev - 1 ~= -89% plus an
        # inflated 200-day MA (dist_200_pct -81.83%). Don't stack a mismatched
        # bar onto a corrupt series; expire cached_at so the next load_prices()
        # does a full clean _fetch -> _mongo_put (rewrites the WHOLE array,
        # healing dist_200 / stage / RS too), and skip this symbol for now.
        prior_session = next(
            (b for b in reversed(doc["bars"]) if _bar_iso(b) and _bar_iso(b) < bar_iso),
            None,
        )
        if prior_session is not None and _is_scale_glitch(
            bar["close"], prior_session.get("close")
        ):
            log.warning(
                "patch_latest_closes: scale glitch for %s (snapshot %s close=%.4f vs "
                "stored prior session %s close=%.4f) — stored history is wrong-scale; "
                "expiring cache to force a clean full refetch",
                sym, bar_iso, float(bar["close"]),
                _bar_iso(prior_session), float(prior_session.get("close") or 0.0),
            )
            if coll is not None:
                try:
                    coll.update_one({"symbol": sym}, {"$set": {"cached_at": 0}})
                except Exception as exc:
                    log.warning("patch_latest_closes: %s cache-expire failed: %s", sym, exc)
            scale_glitch_healed += 1
            continue

        stored_today = next((b for b in doc["bars"] if _bar_iso(b) == bar_iso), None)
        if stored_today is not None:
            stored_date = stored_today.get("date")
            # Today's bar already exists — OVERWRITE its OHLCV with the
            # latest snapshot (2026-05-27 fix). Pre-fix behavior was to
            # bump the TTL and skip the update, which meant a 9 AM
            # partial / pre-market snapshot got frozen as the "daily"
            # bar and was never updated to end-of-day values. That
            # corrupted volume + range for the trailing bar, breaking
            # VCP's tight_right_side check + vol_drying ratio. Now we
            # rewrite the bar in place so subsequent calls (cron at 16:30
            # ET, on-demand scans, etc.) always settle to the latest
            # Massive snapshot.
            #
            # 2026-12-19: filter and write on the STORED bar's own stamp. A bar
            # a full fetch wrote is stamped 02:00 / 04:00 / 05:00 UTC, the
            # snapshot's date is 00:00, so `bars.date: bar_date` matched
            # nothing and the mid-session bar froze (76 scan names on 12-18).
            if coll is not None:
                try:
                    updated_bar = {
                        "date":   stored_date,
                        "open":   float(bar["open"]),
                        "high":   float(bar["high"]),
                        "low":    float(bar["low"]),
                        "close":  float(bar["close"]),
                        "volume": float(bar["volume"]),
                    }
                    coll.update_one(
                        {"symbol": sym, "bars.date": stored_date},
                        {"$set": {
                            "bars.$":    updated_bar,
                            "cached_at": int(time.time()),
                        }},
                    )
                except Exception as exc:
                    log.warning("patch_latest_closes: %s overwrite failed: %s", sym, exc)
            already_current += 1
            continue

        # Phantom-rollover guard (2026-06-02): before the regular session
        # prints, the bulk snapshot can echo the PREVIOUS day's completed
        # aggregate but stamp it with today's date (day.t missing -> falls
        # back to now-ET). Appending it creates two adjacent bars with
        # byte-identical close AND volume. Two real sessions never share
        # volume to the exact share, and the duplicate close makes the
        # breakout test `last_close > recent_high` impossible (the dup close
        # already sits inside recent_high), which zeros high_vol_breakout
        # across the WHOLE universe and collapses is_buyable to ~0. Skip the
        # phantom; the real bar lands via the overwrite-in-place branch above
        # once the session actually trades.
        #
        # 2026-12-19: ONE echo test with the read guard (`_is_phantom_echo` ->
        # `_drop_phantom_tail`). The settle writes yesterday's DECIMAL volume and
        # the pre-open echo carries an INTEGER one, so the old exact `==` never
        # fired again.
        prev_stored = doc["bars"][-1]
        if _is_phantom_echo(prev_stored, bar):
            log.info(
                "patch_latest_closes: skip phantom dup bar for %s "
                "(close=%.4f vol=%.0f duplicates prior session)",
                sym, float(bar["close"]), float(bar["volume"]),
            )
            phantom_skipped += 1
            continue

        # Append the new bar and reset TTL
        new_bar = {
            "date":   bar_date.to_pydatetime(),
            "open":   float(bar["open"]),
            "high":   float(bar["high"]),
            "low":    float(bar["low"]),
            "close":  float(bar["close"]),
            "volume": float(bar["volume"]),
        }
        if coll is not None:
            try:
                coll.update_one(
                    {"symbol": sym},
                    {"$push": {"bars": new_bar}, "$set": {"cached_at": int(time.time())}},
                )
                patched += 1
            except Exception as exc:
                log.warning("patch_latest_closes: %s failed: %s", sym, exc)

    log.info(
        "patch_latest_closes: patched=%d already_current=%d no_cache=%d "
        "phantom_skipped=%d scale_glitch_healed=%d",
        patched, already_current, no_cache, phantom_skipped, scale_glitch_healed,
    )
    return {
        "patched":        patched,
        "already_current": already_current,
        "no_cache":       no_cache,
        "phantom_skipped": phantom_skipped,
        "scale_glitch_healed": scale_glitch_healed,
        "total_snapshot": len(snaps),
        **settle_keys,
    }


def purge_weekend_bars() -> dict:
    """One-off repair: drop any Saturday/Sunday-dated bar from every cached
    symbol. These are phantom bars a weekend run of patch_latest_closes wrote
    before the weekday guard existed (2026-05-31) — a near-dup of Friday with
    a drifted volume that corrupts the trailing 25-bar volume window.

    Idempotent and safe to re-run. Returns
    {symbols_scanned, symbols_fixed, bars_removed}.
    """
    coll = _get_mongo()
    if coll is None:
        return {"symbols_scanned": 0, "symbols_fixed": 0, "bars_removed": 0}
    scanned = fixed = removed = 0
    for doc in coll.find({}, {"symbol": 1, "bars": 1}):
        scanned += 1
        bars = doc.get("bars") or []
        kept = [
            b for b in bars
            if not (hasattr(b.get("date"), "weekday") and b["date"].weekday() >= 5)
        ]
        drop = len(bars) - len(kept)
        if drop:
            try:
                coll.update_one({"_id": doc["_id"]}, {"$set": {"bars": kept}})
                fixed += 1
                removed += drop
            except Exception as exc:
                log.warning("purge_weekend_bars: %s failed: %s", doc.get("symbol"), exc)
    log.info("purge_weekend_bars: fixed %d/%d symbols, removed %d bars",
             fixed, scanned, removed)
    return {"symbols_scanned": scanned, "symbols_fixed": fixed, "bars_removed": removed}


def bulk_live_prices(syms: list[str], snaps: Optional[dict] = None) -> dict[str, dict]:
    """Real-time last prices for the given symbols.

    Returns {SYMBOL: {price, change_pct, volume, last_trade_price,
    last_trade_ts_ms, prev_day_close}} — suitable for fast intraday card
    refreshes without re-running the full SEPA scan.

    Extended-hours fields (last_trade_price / last_trade_ts_ms /
    prev_day_close) are surfaced so the frontend can render pre-market
    and after-hours prints with a session badge. Display-only — SEPA
    scoring still uses the regular-session close.

    `snaps` = a raw `bulk_snapshot` map already fetched for these symbols —
    the reshape without the fetch; the caller restricts it to the symbols it
    wants. `None` (the default) fetches as before.
    """
    snaps = bulk_snapshot(syms) if snaps is None else snaps
    return {
        sym: {
            "price":            bar.get("close"),
            "change_pct":       bar.get("change_pct"),
            "volume":           bar.get("volume"),
            # NEW: extended-hours data
            "last_trade_price": bar.get("last_trade_price"),
            "last_trade_ts_ms": bar.get("last_trade_ts_ms"),
            "prev_day_close":   bar.get("prev_day_close"),
            # the day's low / open (2026-09-08): "falling into" vs "bouncing off"
            "low":              bar.get("low"),
            "open":             bar.get("open"),
            # the day's high (2026-09-25, additive): the 🔑 key-level break
            # read needs the session extreme on the resistance side too.
            "high":             bar.get("high"),
        }
        for sym, bar in snaps.items()
        # Surface a ticker if it has ANY usable price:
        #   - close (regular session)
        #   - last_trade_price (extended-hours pre/after print)
        #   - prev_day_close (so the "closed" / weekend / holiday UI can
        #     still display the previous regular close, which is what
        #     the user explicitly asked for in the closed-market UX rules)
        if bar.get("close") or bar.get("last_trade_price") or bar.get("prev_day_close")
    }
