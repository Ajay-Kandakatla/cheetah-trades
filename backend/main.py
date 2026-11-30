"""
Market Stream — FastAPI Server-Sent Events backend.

Streams real-time quotes + technical indicators (RSI, VWAP) from Finnhub
to a React SPA via SSE. Also serves the Cheetah Score dataset so the SPA
has a single source of truth.

Run:
    pip install -r requirements.txt
    cp .env.example .env   # fill in FINNHUB_API_KEY
    uvicorn main:app --reload --port 8000
"""

from __future__ import annotations

import asyncio
import copy
import gzip
import json
import logging
import math
import os
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional

import httpx
import websockets
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Request, BackgroundTasks, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse, PlainTextResponse, Response
# Moved to the top so all routes (including the ones defined near the
# router-registration block, before the original line-1771 import) can
# use the user-email dependency without a NameError at module load.
from auth import current_user_email  # noqa: E402  -- intentional early import
# Connection hygiene (2026-10-06): Yahoo connections close after every transfer.
import http_hygiene  # noqa: E402
http_hygiene.install_yfinance_no_reuse()

from cheetah_data import (
    CHEETAH_STOCKS,
    ETFS,
    FORMULA_WEIGHTS,
    UNICORNS,
    get_competitor_groups,
    with_computed_scores,
)
from news import fetch_news, market_news
from sepa import (
    scanner as sepa_scanner,
    brief as sepa_brief,
    risk as sepa_risk,
    research as sepa_research,
)
from sepa.catalyst import catalyst_for as sepa_catalyst_for
from sepa.insider import insider_activity as sepa_insider
from sepa.ipo_age import age as sepa_ipo_age
from sepa.smart_money import smart_money_for as sepa_smart_money
from sepa import dual_momentum as sepa_dual_momentum
from sepa import pullback_ma as sepa_pullback_ma
from sepa.stock_analysis import analysis_for as sepa_analysis_for
from sepa.forum_chatter import chatter_for as sepa_chatter_for, chatter_universe as sepa_chatter_universe
from sepa.progress import ProgressEmitter as SepaProgressEmitter
from sepa.india_chatter import chatter_for as india_chatter_for, chatter_universe as india_chatter_universe
from sepa import india_universe

load_dotenv()

# Real-time stock feed (Massive WebSocket). Imported AFTER load_dotenv() so its
# module-level env knobs (MASSIVE_WS_URL, channels) resolve from .env in local
# runs. See backend/live_feed.py — it feeds the same QuoteCache as Finnhub did.
import live_feed  # noqa: E402
import accumulation  # noqa: E402
from events.sse_headers import SSE_HEADERS

FINNHUB_API_KEY = os.getenv("FINNHUB_API_KEY", "")
DEFAULT_SYMBOLS = os.getenv(
    "DEFAULT_SYMBOLS", "NVDA,META,AAPL,MSFT,TSLA,AMD,PLTR,CRDO,AVGO,LLY"
).split(",")
POLL_INTERVAL_SEC = int(os.getenv("POLL_INTERVAL_SEC", "5"))
# Finnhub free tier is ~30-60 quote calls/min. Under the broad universe the
# frontend registers 200+ symbols of interest, and the REST poller + one-shot
# fetches used to fire them all back-to-back → constant 429s (2026-05-31).
# Throttle per call, back off hard on a 429, and cap how many symbols the REST
# poller and on-subscribe one-shots touch (the WS feed still streams live
# prices for everything tracked; REST only fills day-context o/h/l/pc).
FINNHUB_REST_DELAY_SEC   = float(os.getenv("FINNHUB_REST_DELAY_SEC", "2.0"))
FINNHUB_REST_BACKOFF_SEC = float(os.getenv("FINNHUB_REST_BACKOFF_SEC", "60"))
FINNHUB_REST_MAX_SYMBOLS = int(os.getenv("FINNHUB_REST_MAX_SYMBOLS", "40"))
FINNHUB_ONESHOT_MAX      = int(os.getenv("FINNHUB_ONESHOT_MAX", "8"))
TICK_WINDOW = int(os.getenv("TICK_WINDOW", "64"))  # ticks kept per symbol for indicators

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
try:
    from observability.logsetup import install_file_handler as _install_file_handler
    from observability.logsetup import install_redaction as _install_redaction
    _install_file_handler()
    # httpx logs every request URL at INFO and Finnhub takes its key as a query
    # param — that put the key in cheetah.log 493 times before this landed.
    _install_redaction()
except Exception:
    pass
log = logging.getLogger("market_stream")


# ---------------------------------------------------------------------------
# Technical-indicator math
# ---------------------------------------------------------------------------
def rsi_wilder(prices: list[float], period: int = 14) -> float | None:
    """Classic Wilder RSI. Returns None if we don't yet have `period+1` prices."""
    if len(prices) < period + 1:
        return None
    gains, losses = 0.0, 0.0
    for i in range(1, period + 1):
        d = prices[i] - prices[i - 1]
        gains += max(d, 0)
        losses += max(-d, 0)
    avg_gain = gains / period
    avg_loss = losses / period
    for i in range(period + 1, len(prices)):
        d = prices[i] - prices[i - 1]
        avg_gain = (avg_gain * (period - 1) + max(d, 0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-d, 0)) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100 - (100 / (1 + rs)), 2)


def vwap(prices: list[float], volumes: list[float]) -> float | None:
    """Volume-weighted average price across the current tick window."""
    if not prices or not volumes or len(prices) != len(volumes):
        return None
    num = sum(p * v for p, v in zip(prices, volumes))
    den = sum(volumes)
    if den == 0:
        return None
    return round(num / den, 4)


# ---------------------------------------------------------------------------
# Quote cache with rolling tick window per symbol
# ---------------------------------------------------------------------------
_LIVE_CACHE_COLL = None
_LIVE_CACHE_DISABLED = False
# GG LIVE 2026-11-09 (spec §3.1, C11 — a DECLARED QuoteCache change): the Mongo persist of the latest quote per symbol
# left the awaited per-trade path. update() parks the merged doc in a latest-wins dict; ONE background task drains it
# every LIVE_CACHE_PERSIST_SEC through asyncio.to_thread. Payload, lock, indicators, `quote.update` and the restart
# re-seed are unchanged (the re-seed is at most this much older).
LIVE_CACHE_PERSIST_SEC = 1.0      # MINE


def _live_cache_mongo():
    """Mongo collection for persisting the most recent quote per symbol so a
    container restart can re-seed the in-memory cache instantly."""
    global _LIVE_CACHE_COLL, _LIVE_CACHE_DISABLED
    if _LIVE_CACHE_DISABLED:
        return None
    if _LIVE_CACHE_COLL is not None:
        return _LIVE_CACHE_COLL
    try:
        from pymongo import MongoClient, ASCENDING
        url = os.getenv("MONGO_URL", "mongodb://localhost:27017")
        db_name = os.getenv("MONGO_DB", "cheetah")
        client = MongoClient(url, serverSelectionTimeoutMS=2000)
        client.admin.command("ping")
        coll = client[db_name].live_quote_cache
        coll.create_index([("symbol", ASCENDING)], unique=True)
        _LIVE_CACHE_COLL = coll
        return _LIVE_CACHE_COLL
    except Exception as exc:
        log.warning("live cache: Mongo unavailable (%s) — restart wipes are possible", exc)
        _LIVE_CACHE_DISABLED = True
        return None


class QuoteCache:
    def __init__(self) -> None:
        self._data: dict[str, dict] = {}
        self._ticks: dict[str, deque] = {}   # deque of (price, volume)
        self._lock = asyncio.Lock()
        self._persist_pending: dict[str, dict] = {}   # symbol → the LAST merged doc (latest wins)

    async def hydrate_from_mongo(self) -> int:
        """Seed in-memory cache from the live_quote_cache collection.
        Called once at startup so a container restart doesn't show empty rows."""
        coll = _live_cache_mongo()
        if coll is None:
            return 0
        try:
            count = 0
            async with self._lock:
                for doc in coll.find({}):
                    sym = doc.get("symbol")
                    if not sym:
                        continue
                    payload = {k: v for k, v in doc.items() if k not in {"_id", "_persisted_at"}}
                    self._data[sym] = payload
                    count += 1
            log.info("live cache: hydrated %d symbols from Mongo", count)
            return count
        except Exception as exc:
            log.warning("live cache hydrate failed: %s", exc)
            return 0

    async def update(self, symbol: str, payload: dict) -> dict:
        async with self._lock:
            prev = self._data.get(symbol, {})
            merged = {**prev, **payload, "symbol": symbol, "ts": time.time()}

            # Maintain rolling window when we have price data
            if "price" in payload:
                dq = self._ticks.setdefault(symbol, deque(maxlen=TICK_WINDOW))
                dq.append((payload["price"], payload.get("volume") or 1))
                prices = [p for p, _ in dq]
                volumes = [v for _, v in dq]
                merged["rsi14"] = rsi_wilder(prices, 14)
                merged["vwap"] = vwap(prices, volumes)
                merged["sparkline"] = prices[-32:]  # last 32 prices for mini-chart
                if "price" in prev:
                    merged["change"] = round(payload["price"] - prev["price"], 4)
            self._data[symbol] = merged
        # Fan out to SSE clients. Throttled to 2 updates/s per symbol so
        # a Finnhub WS burst (many trades arriving in a single tick)
        # doesn't flood every browser tab. No-op if nobody's subscribed
        # to /events. Import inline to avoid a hard module-load
        # dependency between cache and events.
        try:
            from events import publish_throttled as _pub
            _pub("quote.update", symbol, {
                "symbol":     symbol,
                "price":      merged.get("price"),
                "change":     merged.get("change"),
                "open":       merged.get("open"),
                "high":       merged.get("high"),
                "low":        merged.get("low"),
                "prev_close": merged.get("prev_close"),
                "source":     merged.get("source"),
                "ts":         merged.get("ts"),
            }, min_interval_s=0.5)
        except Exception as exc:
            log.debug("bus publish quote.update failed for %s: %s", symbol, exc)
        # Persist is COALESCED off this path (2026-11-09, C11): the old awaited
        # per-trade upsert sat on the WS read loop. The drain task writes the
        # latest doc per symbol once per LIVE_CACHE_PERSIST_SEC.
        self._persist_pending[symbol] = merged
        return merged

    def _persist_batch(self, batch: dict) -> int:
        """Worker-thread half of the drain: one upsert per symbol (the latest doc)."""
        coll = _live_cache_mongo()
        if coll is None:
            return 0
        n = 0
        stamp = time.time()
        for symbol, merged in batch.items():
            try:
                coll.update_one({"symbol": symbol}, {"$set": {**merged, "_persisted_at": stamp}}, True)
                n += 1
            except Exception as exc:
                log.debug("live cache persist failed for %s: %s", symbol, exc)
        return n

    async def flush_persist(self) -> int:
        """Write every pending latest doc once (off the event loop). Returns how many were written."""
        if not self._persist_pending:
            return 0
        batch, self._persist_pending = self._persist_pending, {}
        try:
            return await asyncio.to_thread(self._persist_batch, batch)
        except Exception as exc:
            log.debug("live cache persist drain failed: %s", exc)
            return 0

    async def persist_drain(self, interval: float = LIVE_CACHE_PERSIST_SEC) -> None:
        """The ONE background persist task (lifespan)."""
        while True:
            await asyncio.sleep(interval)
            await self.flush_persist()

    async def snapshot(self) -> dict[str, dict]:
        async with self._lock:
            return dict(self._data)


cache = QuoteCache()


# ---------------------------------------------------------------------------
# Dynamic subscription registry — symbols the WS + REST poller are tracking.
# New symbols can be added at any time via subscribe_symbols().
# ---------------------------------------------------------------------------
tracked_symbols: set[str] = set()
_ws_subscribe_queue: asyncio.Queue[str] = asyncio.Queue()
# Phase-2 accumulation: focus symbols whose NBBO (Q channel) we want streamed on
# the single WS connection (portfolio holdings + top-N candidates + on-demand).
_ws_q_subscribe_queue: asyncio.Queue[str] = asyncio.Queue()
_rest_client: Optional[httpx.AsyncClient] = None


def _finnhub_poller_enabled() -> bool:
    """Single source of truth for the Finnhub-poller env gate. Both the
    lifespan WS+REST tasks AND the per-symbol one-shot fetches consult
    this so dev (FINNHUB_POLLER_ENABLED=false) doesn't burst Finnhub on
    container startup when subscribe_symbols(DEFAULT_SYMBOLS) fires."""
    return os.getenv("FINNHUB_POLLER_ENABLED", "true").lower() not in ("false", "0", "no", "off")


async def _rest_fetch_once(sym: str) -> None:
    """One-shot REST quote so newly-added symbols populate cache immediately."""
    global _rest_client
    if not FINNHUB_API_KEY:
        return
    # Gate one-shot fetches behind the same env var as the persistent
    # poller — otherwise dev's startup subscribe_symbols(DEFAULT_SYMBOLS)
    # fires ~10 simultaneous Finnhub calls (one per default symbol),
    # which is exactly what we're trying to avoid.
    if not _finnhub_poller_enabled():
        return
    if _rest_client is None:
        _rest_client = httpx.AsyncClient(timeout=10, limits=http_hygiene.NO_KEEPALIVE)
    try:
        from sepa import symbols as _sym
        resp = await _rest_client.get(
            "https://finnhub.io/api/v1/quote",
            params={"symbol": _sym.resolve(sym), "token": FINNHUB_API_KEY},
        )
        if resp.status_code == 200:
            d = resp.json()
            await cache.update(
                sym,
                {
                    "price": d.get("c"),
                    "open": d.get("o"),
                    "high": d.get("h"),
                    "low": d.get("l"),
                    "prev_close": d.get("pc"),
                    "pct_change": (
                        round((d["c"] - d["pc"]) / d["pc"] * 100, 3)
                        if d.get("c") and d.get("pc")
                        else None
                    ),
                    "source": "finnhub_rest",
                },
            )
    except Exception as exc:
        log.warning("One-shot REST fetch failed for %s: %s", sym, exc)


async def subscribe_symbols(symbols: list[str]) -> None:
    """Register new symbols for streaming + REST polling. Idempotent."""
    new = [s for s in symbols if s and s not in tracked_symbols]
    for s in new:
        tracked_symbols.add(s)
        await _ws_subscribe_queue.put(s)
    # Kick off one-shot REST fetches so SSE has data fast — but only for the
    # FIRST few new symbols. A bulk subscribe (broad-universe registerSymbol-
    # Interest sends 40+ at once) firing one Finnhub call each in parallel was
    # a 429 flood; the throttled REST poller backfills day-context for the
    # rest, and the WS feed streams live prices for all of them.
    for s in new[:FINNHUB_ONESHOT_MAX]:
        asyncio.create_task(_rest_fetch_once(s))


# ---------------------------------------------------------------------------
# Finnhub WebSocket (primary real-time feed)
# ---------------------------------------------------------------------------
async def finnhub_ws_consumer() -> None:
    if not FINNHUB_API_KEY:
        log.warning("FINNHUB_API_KEY not set — skipping real-time WS feed.")
        return
    url = f"wss://ws.finnhub.io?token={FINNHUB_API_KEY}"
    backoff = 2
    while True:
        try:
            async with websockets.connect(url, ping_interval=20) as ws:
                log.info("Connected to Finnhub WebSocket.")
                backoff = 2
                # Re-subscribe everything tracked (covers reconnects).
                for sym in list(tracked_symbols):
                    await ws.send(json.dumps({"type": "subscribe", "symbol": sym}))

                async def pump_subs() -> None:
                    while True:
                        sym = await _ws_subscribe_queue.get()
                        try:
                            await ws.send(json.dumps({"type": "subscribe", "symbol": sym}))
                            log.info("WS subscribed to %s", sym)
                        except Exception as exc:
                            log.warning("WS subscribe failed for %s: %s", sym, exc)
                            # Put it back so the next reconnect picks it up.
                            await _ws_subscribe_queue.put(sym)
                            raise

                pump_task = asyncio.create_task(pump_subs())
                try:
                    async for raw in ws:
                        msg = json.loads(raw)
                        if msg.get("type") != "trade":
                            continue
                        for t in msg.get("data", []):
                            await cache.update(
                                t["s"],
                                {
                                    "price": t["p"],
                                    "volume": t.get("v"),
                                    "source": "finnhub_ws",
                                    "trade_ts": t.get("t"),
                                },
                            )
                finally:
                    pump_task.cancel()
        except Exception as exc:
            log.error("Finnhub WS error: %s. Reconnecting in %ss", exc, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 60)


# ---------------------------------------------------------------------------
# REST poller for day context (open/high/low/prev close)
# ---------------------------------------------------------------------------
async def finnhub_rest_poller() -> None:
    if not FINNHUB_API_KEY:
        return
    client = httpx.AsyncClient(timeout=10, limits=http_hygiene.NO_KEEPALIVE)
    while True:
        try:
            # Only REST-poll a bounded slice (WS streams live prices for the
            # rest); throttle each call + back off hard on a 429 so we stay
            # under Finnhub's free-tier rate limit instead of flooding it.
            from sepa import symbols as _fh_sym
            for sym in list(tracked_symbols)[:FINNHUB_REST_MAX_SYMBOLS]:
                resp = await client.get(
                    "https://finnhub.io/api/v1/quote",
                    params={"symbol": _fh_sym.resolve(sym), "token": FINNHUB_API_KEY},
                )
                if resp.status_code == 429:
                    log.warning("Finnhub REST 429 — backing off %ss", FINNHUB_REST_BACKOFF_SEC)
                    await asyncio.sleep(FINNHUB_REST_BACKOFF_SEC)
                    break
                if resp.status_code == 200:
                    d = resp.json()
                    prev_cached = cache._data.get(sym, {})
                    await cache.update(
                        sym,
                        {
                            "price": d.get("c") or prev_cached.get("price"),
                            "open": d.get("o"),
                            "high": d.get("h"),
                            "low": d.get("l"),
                            "prev_close": d.get("pc"),
                            "pct_change": (
                                round((d["c"] - d["pc"]) / d["pc"] * 100, 3)
                                if d.get("c") and d.get("pc")
                                else None
                            ),
                            "source": prev_cached.get("source", "finnhub_rest"),
                        },
                    )
                # Throttle between per-symbol calls to stay under Finnhub's
                # free-tier quote limit (the whole point of this fix).
                await asyncio.sleep(FINNHUB_REST_DELAY_SEC)
        except Exception as exc:
            log.warning("REST poll error: %s", exc)
        await asyncio.sleep(POLL_INTERVAL_SEC)


# ---------------------------------------------------------------------------
# Phase-2 accumulation focus set — portfolio holdings + top-N candidates
# ---------------------------------------------------------------------------
def _portfolio_focus_symbols() -> list[str]:
    """Best-effort holding symbols for the default user (empty on any failure)."""
    try:
        from portfolio.plaid_store import get_cached_holdings
        email = os.getenv("DEFAULT_USER_EMAIL", "")
        if not email:
            return []
        resp = get_cached_holdings(email, max_age_sec=7 * 24 * 3600) or {}
        out = []
        for h in (resp.get("holdings") or []):
            sym = (h.get("symbol") or h.get("ticker") or "").upper()
            if sym:
                out.append(sym)
        return out
    except Exception as exc:
        log.debug("focus: portfolio holdings unavailable: %s", exc)
        return []


def _top_candidate_symbols(n: int) -> list[str]:
    """Top-N symbols from the latest scan, ranked by score (best first)."""
    try:
        latest = sepa_scanner.load_latest() or {}
        rows = sorted(latest.get("all_results") or [], key=lambda r: r.get("score") or 0, reverse=True)
        return [(r.get("symbol") or "").upper() for r in rows[:n] if r.get("symbol")]
    except Exception as exc:
        log.debug("focus: latest scan unavailable: %s", exc)
        return []


def _compute_focus_symbols() -> list[str]:
    """Accumulation focus = portfolio holdings + top-N candidates + defaults."""
    top_n = int(os.getenv("ACCUM_TOP_N", "5"))
    syms = _portfolio_focus_symbols() + _top_candidate_symbols(top_n)
    syms += [s.strip().upper() for s in DEFAULT_SYMBOLS if s.strip()]
    return list(dict.fromkeys(s for s in syms if s))  # dedupe, keep order


async def _accumulation_focus_refresher() -> None:
    """Periodically refresh the focus set and subscribe Q (NBBO) for new names
    (also ensuring each is T-tracked for the trade stream)."""
    interval = float(os.getenv("ACCUM_FOCUS_REFRESH_SEC", "300"))
    while True:
        try:
            added = accumulation.tracker.set_focus(_compute_focus_symbols())
            for sym in accumulation.tracker.focus:
                if sym not in tracked_symbols:
                    await subscribe_symbols([sym])
            for sym in added:
                await _ws_q_subscribe_queue.put(sym)
            if added:
                log.info("Accumulation focus +%d (%d total)", len(added), len(accumulation.tracker.focus))
        except Exception as exc:
            log.warning("focus refresh error: %s", exc)
        await asyncio.sleep(interval)


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Re-seed the in-memory live cache from Mongo so reloads + restarts don't
    # blank the UI. Skipped silently if Mongo is unreachable.
    await cache.hydrate_from_mongo()
    await subscribe_symbols([s.strip().upper() for s in DEFAULT_SYMBOLS if s.strip()])
    # Wire /events/subscribe so the SSE side can register new symbols
    # with the Finnhub WS feed. Without this, /events/subscribe returns
    # "not ready" and quote.update never fires for non-default symbols.
    from events import set_symbol_registrar
    set_symbol_registrar(subscribe_symbols)

    # FINNHUB_POLLER_ENABLED env gate (default: true).
    # The Finnhub WS subscription + REST poller share a single Finnhub
    # API key across every running api container. When the dev stack
    # (docker-compose.dev.yml) runs alongside prod, both containers
    # poll simultaneously, doubling the request rate and instantly
    # tripping the free-tier 30/min limit — every quote returns 429.
    #
    # Solution: dev compose sets FINNHUB_POLLER_ENABLED=false. Prod
    # leaves it unset (defaults to true) so the live quote cache stays
    # warm for legacy callers. Dev still serves /finnhub-v2/* via the
    # JIT layer in finnhub_client/, which has its own rate limiter.
    tasks: list = []
    if live_feed.enabled():
        # Massive Stocks Advanced WebSocket = real-time tick feed. It owns the
        # live-quote cache; the Finnhub WS + REST poller stay OFF so 15-min-
        # capable Finnhub data can't overwrite real-time Massive prices. The
        # snapshot poller backfills the day frame (open/high/low/prev_close).
        from sepa.prices import bulk_snapshot
        # Seed the accumulation focus set BEFORE the WS connects so the first
        # subscribe frame already carries Q (NBBO) for portfolio + top-N names.
        try:
            accumulation.tracker.set_focus(_compute_focus_symbols())
            for s in accumulation.tracker.focus:
                if s not in tracked_symbols:
                    await subscribe_symbols([s])
        except Exception as exc:
            log.warning("initial accumulation focus seed failed: %s", exc)
        # 🛰 GG LIVE 2026-11-09 (spec §3.1/§3.2): the hub's watch set rides THIS socket through the ONE ordered
        # control queue; `_handle` routes a hub symbol's print to the hub FIRST, then tracked → cache.
        import live_hub
        live_feed.set_views(tracked_symbols, live_hub.watched, _ws_subscribe_queue)
        tasks.append(asyncio.create_task(
            live_feed.massive_ws_consumer(cache, tracked_symbols, _ws_subscribe_queue, _ws_q_subscribe_queue)))
        tasks.append(asyncio.create_task(live_hub.run()))
        tasks.append(asyncio.create_task(
            live_feed.massive_snapshot_poller(cache, tracked_symbols, bulk_snapshot)))
        tasks.append(asyncio.create_task(_accumulation_focus_refresher()))
        log.info(
            "Live feed: Massive WebSocket (%s) — real-time; Finnhub WS/poller disabled.",
            live_feed.MASSIVE_WS_URL,
        )
    elif _finnhub_poller_enabled():
        tasks.append(asyncio.create_task(finnhub_ws_consumer()))
        tasks.append(asyncio.create_task(finnhub_rest_poller()))
    else:
        log.info(
            "FINNHUB_POLLER_ENABLED=false — skipping Finnhub WS + REST poller "
            "(legacy live-quote cache will be empty; /finnhub-v2/* layer unaffected)"
        )
    # The coalesced QuoteCache persist (2026-11-09, C11) — every feed path writes through
    # QuoteCache.update, so the drain runs whichever feed (if any) is live.
    tasks.append(asyncio.create_task(cache.persist_drain()))
    # Mac SSE drain — pulls from mac_outbox Mongo collection and fans out to
    # live native-app SSE clients. Cheap (200ms poll, single-row finds).
    from push import mac_stream as _mac_stream
    _mac_stream.start_drain_task()
    log.info("Background market feeds started for %s", sorted(tracked_symbols))
    try:
        yield
    finally:
        for t in tasks:
            t.cancel()
        try:
            await cache.flush_persist()      # the last ≤ 1 s of quotes, so a restart re-seeds them
        except Exception as exc:
            log.debug("final live cache flush failed: %s", exc)


app = FastAPI(title="Market Stream", lifespan=lifespan)

# CORS — accept localhost (dev), LAN (192.168.x.x / 10.x.x.x), Tailscale
# (100.64.0.0/10 range, plus *.ts.net MagicDNS hostnames). Regex matches
# any port so 5173 / 80 / custom all work.
#
#   Tailscale assigns devices in 100.64.0.0/10 — first octet is always 100,
#   second octet 64–127. The regex below covers that range.
# Compress JSON responses. The chart-maps board ships ~295KB raw for 24 tiles
# and ~347KB once zone tiles size their own window; gzip takes that to ~88KB.
# Cloudflare normally compresses at the edge, but /chart-maps is auth-gated and
# the Content-Encoding could not be observed through it (measured 2026-08-16),
# so this makes the win unconditional rather than dependent on the edge.
# minimum_size skips the many small payloads where the header costs more than
# it saves.
from fastapi.middleware.gzip import GZipMiddleware  # noqa: E402
app.add_middleware(GZipMiddleware, minimum_size=1024)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=(
        r"https?://("
        r"localhost|127\.0\.0\.1|0\.0\.0\.0"           # dev
        r"|192\.168\.\d{1,3}\.\d{1,3}"                  # home LAN
        r"|10\.\d{1,3}\.\d{1,3}\.\d{1,3}"               # corp LAN
        r"|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}"  # Tailscale CGNAT
        r"|[a-z0-9-]+\.ts\.net"                          # Tailscale MagicDNS
        r")(:\d+)?"
    ),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================================
# Auth gate (added 2026-05-18)
# ----------------------------------------------------------------------------
# Why this exists: when we broadened OAUTH2_PROXY_SKIP_AUTH_ROUTES to
# wildcard so password users could reach /signin, oauth2-proxy stopped
# rejecting anonymous requests. That left the API publicly accessible
# unless individual route handlers happened to call
# Depends(current_user_email) AND OAUTH2_REQUIRED was set — most
# endpoints don't, so most endpoints became open.
#
# This middleware re-establishes the gate at the backend layer:
# anonymous requests get 401 except for an explicit public allowlist.
# Authenticated requests (via oauth2-proxy header OR local session
# cookie) pass through, and individual routes still use
# current_user_email to read the identity.
#
# The frontend's installAuthRedirect monkeypatch catches the 401 and
# routes the browser to /signin so unauthenticated users land on
# something useful instead of seeing blank pages.

# Exact paths that don't require auth.
_PUBLIC_API_PATHS = {
    # Health probes — used by docker compose healthcheck + admin spot-check.
    "/health",
    "/llm/health",
    # Local-auth endpoints — by definition the caller doesn't have auth
    # yet when hitting login/signup.
    "/auth/local/signup",
    "/auth/local/login",
    "/auth/local/logout",
    "/auth/local/me",
    # 📬 Push delivery receipt (2026-10-21, push/receipts.py). The service
    # worker POSTs it when the page is closed and its session cookie may be
    # gone; the credential is the device's own subscription endpoint, which
    # the route validates against push_subscriptions (unknown → 404). It
    # writes one receipt onto a push_history row and nothing else.
    "/push/receipt",
}

# Path prefixes that don't require auth. Kept short — every entry
# here is a potential bypass, so add things carefully.
_PUBLIC_API_PREFIXES = (
    # OAuth handshake — these are served by oauth2-proxy at nginx, not
    # by this backend, but in case routing ever changes we don't want
    # the auth gate blocking the Google flow.
    "/oauth2/",
    # Finnhub v2 diagnostics — /finnhub-v2/health is unauth so dev curl
    # tests + uptime probes can verify the layer is reachable without
    # needing a session cookie. Data endpoints (/finnhub-v2/quote/...,
    # /finnhub-v2/profile/..., etc.) stay gated below.
    #
    # Just the /health subpath — the rest of /finnhub-v2/* require auth.
    # We can't use a literal "/finnhub-v2/health" in the exact-path set
    # because middleware order makes prefixes cheaper to check. Adding
    # the full subtree here is intentional: data endpoints are still
    # gated by the per-handler `current_user_email` dependency when we
    # wire UI consumers, and during dev curl tests the user passes
    # `-H "X-User-Email: ajay..."` to authenticate.
)
_PUBLIC_API_PATHS_FINNHUB_V2 = {"/finnhub-v2/health"}


@app.middleware("http")
async def require_auth_middleware(request, call_next):
    """Reject anonymous requests to non-public API paths with 401.

    Order of checks (cheap → expensive):
      1. OPTIONS preflight — always allowed
      2. Public allowlist (exact path) — always allowed
      3. Public prefix allowlist — always allowed
      4. X-User-Email header from oauth2-proxy — allowed
      5. pounce_local_session signed cookie — allowed
      6. Otherwise → 401
    """
    # CORS preflight carries no credentials by spec — let it through so
    # the browser can complete the preflight before the real request.
    if request.method == "OPTIONS":
        return await call_next(request)

    path = request.url.path
    if path in _PUBLIC_API_PATHS:
        return await call_next(request)
    if path in _PUBLIC_API_PATHS_FINNHUB_V2:
        return await call_next(request)
    if any(path.startswith(p) for p in _PUBLIC_API_PREFIXES):
        return await call_next(request)

    # Path 1: oauth2-proxy header. Present when the user has a valid
    # Google session and the request reached the backend through
    # nginx → oauth2-proxy.
    if (request.headers.get("X-User-Email") or "").strip():
        return await call_next(request)

    # Path 2: local-auth session cookie. Validated via HMAC signature
    # against OAUTH2_PROXY_COOKIE_SECRET-derived key.
    try:
        from local_auth import session as _local_sess
        raw = request.cookies.get(_local_sess.COOKIE_NAME)
        if _local_sess.parse_cookie(raw):
            return await call_next(request)
    except Exception:
        # Local-auth module failure shouldn't 500 the request — just
        # treat it as no auth and let the 401 fall through. The admin
        # will see import errors in the api logs.
        pass

    return JSONResponse(
        {"detail": "not authenticated"},
        status_code=401,
    )


# Day-trading module — intraday signals, walk-forward backtest, AI second-opinion.
from daytrading.api import router as daytrading_router  # noqa: E402
app.include_router(daytrading_router)

# Scalping module — Phase-1 documented intraday patterns (ORB / shock-fade /
# intraday-momentum regime) with a live spread gate + net-of-cost honesty layer.
from scalping.api import router as scalping_router  # noqa: E402
app.include_router(scalping_router)

# Patterns module — on-demand bullish-reversal pattern scan (double bottom,
# inverse H&S) over the SEPA universe's cached daily frames, self-validated.
from patterns.api import router as patterns_router  # noqa: E402
app.include_router(patterns_router)

# Morning brief — synthesizes regime + day-trade + swing into one answer.
from morning.brief import router as morning_router  # noqa: E402
app.include_router(morning_router)
from desk.api import router as desk_router  # noqa: E402
app.include_router(desk_router)

# Overnight tracker — premarket gappers + catalyst attachment.
from overnight.api import router as overnight_router  # noqa: E402
app.include_router(overnight_router)

# Supply/Demand module — sector classification + S&P dependency graph.
from supply_demand.api import router as supply_demand_router  # noqa: E402
app.include_router(supply_demand_router)

# Chart Maps — charts-only study board (strong VCPs, demand-zone pullbacks,
# past pattern winners). Read-only: composes the scan cache, the demand board
# cache and the pattern ledger; never kicks off a scan of its own.
from chart_maps.api import router as chart_maps_router  # noqa: E402
app.include_router(chart_maps_router)

from rotation.api import router as rotation_router  # noqa: E402
app.include_router(rotation_router)

# Explosive-growth tracker — the 100%+ sales AND 100%+ quarterly EPS screen
# (Ajay 2026-09-11). Its own board, its own alert kind, and DELIBERATELY no
# market-cap floor ("remove the 700M rule for this page"); the rows the trading
# engine will refuse to buy carry that in their own warnings.
from growth.api import router as growth_router  # noqa: E402
app.include_router(growth_router)
from long_term_list.api import router as long_term_router  # noqa: E402  📅 Long Term (2026-11-12), owner-only
app.include_router(long_term_router)
# 👀 Gajjala's Watch (2026-11-15), owner-only: his own tickers on 1/3/5-min charts + the 1-min 9/21 EMA cross push.
from chart_maps.gajjala_watch.api import router as gajjala_watch_router  # noqa: E402
app.include_router(gajjala_watch_router)
from chart_maps.gajjala.accountability_api import router as gajjala_my_trades_router  # noqa: E402  🧾 My trades vs GG (2026-11-23), owner-only
app.include_router(gajjala_my_trades_router)
from chart_maps.gajjala.loud_api import router as gajjala_loud_router  # noqa: E402  🔊 loud Mac alerts feed (2026-11-30), owner-only
app.include_router(gajjala_loud_router)
from chart_maps.replays.api import router as replays_router  # noqa: E402  🎬 Replays (2026-11-17), owner-only
app.include_router(replays_router)

# Bonde board (Ajay 2026-09-13: "create me a Bonde tab ... I wanna see
# explicitly new ones getting added"). Pradeep Bonde's own screen — his sales
# tiers are the universe, his Episodic Pivot is the entry, and the board is the
# INTERSECTION because either leg alone is unusable: the sales gate passes 50.6%
# of the scan, and the Pivot alone carries names with declining sales. Calls the
# existing cited modules, re-derives nothing, gates nothing.
from sepa.bonde_api import router as bonde_router  # noqa: E402
app.include_router(bonde_router)

# 📌 Public traders this app tracks (Ajay 2026-09-12: "create a tab for me. I
# wanna track his stocks for investing"). One public X account, read-only, no
# key. His calls, never advice — and never a gate on anything.
from traders.api import router as traders_router  # noqa: E402
app.include_router(traders_router)

# Giants module — full per-fund 13F portfolios from SEC EDGAR: "where the
# giants are buying" aggregate leaderboard + per-symbol money rotation.
from giants.api import router as giants_router  # noqa: E402
app.include_router(giants_router)

# Minervini Brain — BM25 RAG over the two books (TLSW + TTLAC): persona
# chat grounding (/brain/ask) + book citations inside chart analysis.
# HARD BOUNDARY: the Auto-Pilot trading engine NEVER consumes the brain —
# no retrieval/LLM in the trade loop (tests/test_brain_contracts.py).
from brain.api import router as brain_router  # noqa: E402
app.include_router(brain_router)

# Trading Auto-Pilot — Minervini risk-managed exit engine + entries
# (TLSW pp.291-315 via trading/risk_rules.py). Stops/targets rest AT Alpaca
# as bracket/GTC legs; ALL buys flow through trading.entries.enter (manual
# POST /trading/enter or the in-tick auto-entry pass, which requires
# armed=true AND auto_entry=true) and armed=false places no orders anywhere.
from trading.api import router as trading_router  # noqa: E402
app.include_router(trading_router)


# Catalysts — tiny-stock catalyst + chatter scanner (RYOJ-style names).
from catalysts.api import router as catalysts_router  # noqa: E402
app.include_router(catalysts_router)


# Options Pulse — Schaeffer's Open Interest Ratio (SOIR) + Expectational Analysis.
# Three-pillar contrarian framework: trend + fundamentals + sentiment.
from options.api import router as options_router  # noqa: E402
app.include_router(options_router)

# Order flow ("Tape") — per-ticker raw-print analytics (delta, big prints,
# bursts, volume profile) + the deterministic BUY/WAIT/AVOID checklist with
# its forward accuracy ledger. Powers the ticker page's Tape tab.
from orderflow.api import router as orderflow_router  # noqa: E402
app.include_router(orderflow_router)

# Short-volume foundation (2026-05-24). Shared by SEPA scorer, whales
# chip, and accumulation/distribution classifier — exposes /short/{symbol}
# debug endpoint and the time-series for sparkline rendering.
from short_interest.api import router as short_router  # noqa: E402
app.include_router(short_router)


# Lifeboard (Mac deal scrapers) removed 2026-05-15 — user purchased
# their target Mac so the watchlist is no longer needed. The whole
# backend/lifeboard/ directory was deleted along with this import.


# House — owner-only real-estate dashboard. Every route inside is gated
# by auth.require_house_owner (HOUSE_OWNER_EMAIL env, defaults to ajay's
# email) so other authenticated users can't see this data.
from house.api import router as house_router  # noqa: E402
app.include_router(house_router)


# Food — family meal planner (Hyderabadi / Telangana-tuned, iron-aware).
# User-scoped via current_user_email so each household keeps its own
# menu history, preferences, and grocery list.
from food.api import router as food_router  # noqa: E402
app.include_router(food_router)


# Kids — daughter activity planner. Household-gated like /food and /house.
# Activities use household items (lentils, paper cups, cardboard) and are
# grounded in real parenting research (Montessori, RIE, Big Little Feelings,
# Whole-Brain Child, Reggio Emilia, Tinkergarten).
from kids.api import router as kids_router  # noqa: E402
app.include_router(kids_router)


# Portfolio — what the user actually owns. User-scoped (each email sees
# their own holdings). Surfaced at the top of the morning brief so it
# stays in the user's face every trading morning.
from portfolio.api import router as portfolio_router  # noqa: E402
app.include_router(portfolio_router)


# Analytics — page-view + dwell time tracking. Ingestion is open to any
# authenticated user (logs their own activity). Dashboard read endpoint
# is gated to ADMIN_EMAILS (defaults to ajaykandakatla@gmail.com).
from analytics.api import router as analytics_router  # noqa: E402
app.include_router(analytics_router)


# Events — single SSE stream replacing per-resource polling loops.
# Browser tabs open GET /events once; backend modules call
# events.publish(type, payload) to push updates (alert fires, scan
# completions, launch refreshes). See backend/events/ for details.
from events import router as events_router  # noqa: E402
app.include_router(events_router)


# Access — per-user feature visibility. Admin (Ajay) decides which menu
# items each signed-in user can see via the matrix at /admin/access.
# The NavBar fetches /me/features on mount and filters the menu.
from access import router as access_router  # noqa: E402
app.include_router(access_router)


# Macro — Claude-generated per-ticker macro brief (geopolitics,
# futures, bear case, sector). Backed by 6h Mongo cache so spamming
# the 🌍 chip on a candidate card doesn't ring up repeat Claude bills.
from macro import router as macro_router  # noqa: E402
# NOTE: macro_router exposes a CATCH-ALL `/macro/{symbol}` route. It must be
# included AFTER the specific `/macro/calendar` route is registered, otherwise
# it swallows `/macro/calendar` (matched as symbol="calendar") and returns the
# LLM macro-brief shape instead of the calendar — which hard-crashed the Market
# Gauge page (2026-06-07, `s.macro.length` of undefined). The include now lives
# right after the `/macro/calendar` handler below.


# Finnhub v2 — JIT (just-in-time) Finnhub access. Frontend cards call
# these endpoints when they enter the viewport; backend hits cache first,
# falls through to a rate-limited Finnhub call only on miss. Eliminates
# the burst-then-429 pattern of the old eager-warming approach.
# Mounted at /finnhub-v2/* — legacy direct Finnhub callers untouched.
from finnhub_client import router as finnhub_v2_router  # noqa: E402
app.include_router(finnhub_v2_router)


# Local auth — password-based signin for users who don't have a Google
# account. oauth2-proxy still handles the Google OAuth handshake; this
# adds a parallel path for the allowlisted-but-non-Google folks. See
# backend/local_auth/__init__.py for the architecture comment.
from local_auth import router as local_auth_router  # noqa: E402
app.include_router(local_auth_router)


# Setups — bull-regime intraday + short-swing setups (PEG / ORB / Inside-Day).
# Three scanners that read off the SEPA candidate list and produce
# concrete buy-stop + stop-loss + target triplets the user can place at
# Fidelity in 60 seconds. See setups/__init__.py for the architecture
# comment + each scanner's docstring for the setup definition.
from setups import router as setups_router  # noqa: E402
app.include_router(setups_router)


# Chat — in-app Claude assistant. The floating chat widget on every page
# POSTs to /chat with the conversation history + a snapshot of what the
# user is currently looking at. Backend forwards to the Anthropic
# Messages API with a system prompt that frames Claude as "the
# assistant inside Pounce" + the page context. See chat/__init__.py.
from chat import router as chat_router  # noqa: E402
app.include_router(chat_router)


# `backend/flashcards/` was DELETED 2026-09-20 — Ajay: "Delete Flashcards
# please". The router, the card bank, the chart quiz and the /learn +
# /chart-school pages are gone from the tree; only the
# `minervini_flashcards` LABEL survives (frontend/src/lib/alertKinds.ts) so
# the push_history rows still under their 90-day TTL render a name.


# Volleyball — personal fitness module. 7-day workout plan tuned to
# Ajay's right-shoulder rehab + right-finger plantar plate + supplement
# stack (Magnesium Glycinate, Moringa, D3/K2) + gear (Viktry insoles,
# Jumplete knee braces). Education card bank of its own — it imports
# nothing from the deleted flashcards module.
# See backend/volleyball/__init__.py. Retired (dark) since 2026-09-20.
from volleyball import router as volleyball_router  # noqa: E402
app.include_router(volleyball_router)


# Per-user alert thresholds — granular control over the -12% intraday
# emergency level, the early-warning percentage, and the stop-buffer
# bell. Each user picks their own risk tolerance; defaults match
# Minervini's published rules.
@app.get("/alert-settings")
async def alert_settings_get(email: str = Depends(current_user_email)):
    from users import store as user_store
    return JSONResponse(user_store.get_alert_settings(email))


@app.post("/alert-settings")
async def alert_settings_post(
    payload: dict,
    email: str = Depends(current_user_email),
):
    from users import store as user_store
    return JSONResponse(user_store.set_alert_settings(email, payload))


@app.get("/llm/health")
async def llm_health():
    """Probe the configured local LLM endpoint (LM Studio / Ollama / etc)."""
    import llm
    return JSONResponse(llm.health())


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.get("/health")
async def health() -> dict:
    snap = await cache.snapshot()
    return {
        "status": "ok",
        "cached_symbols": list(snap.keys()),
        "finnhub_configured": bool(FINNHUB_API_KEY),
        "time": time.time(),
    }


@app.get("/universe/changes")
async def universe_changes(days: int = Query(90, ge=1, le=730),
                           limit: int = Query(50, ge=1, le=200)) -> dict:
    """Recent index membership changes — who joined or left the S&P 500 / 400 /
    600, the Nasdaq-100, and the Russell 1000 / 2000 / 3000.

    Ajay 2026-08-16: "Latest tickers as they change like getting added to SP 500
    or Russel 3000 and Nasdaq." Written by the Sunday `sepa.universe_changes`
    cron; this only reads. An index add is a liquidity event (forced index-fund
    buying), NOT a setup — see docs/sepa/universe_changes.md.

    russell2000 is DERIVED (Russell 3000 minus Russell 1000), is short of the
    full index, and its diffs cannot be attributed to a parent — read
    `coverage.russell2000` before quoting it."""
    from sepa import universe_changes as uc
    d = days if isinstance(days, int) else 90
    n = limit if isinstance(limit, int) else 50
    rows = await asyncio.to_thread(uc.recent, d, n)
    cov = await asyncio.to_thread(uc.tracked_coverage)
    return {"days": d, "n": len(rows), "changes": rows,
            "tracked": list(uc.TRACKED),
            "tracked_labels": {k: (v or {}).get("label") for k, v in cov.items()},
            "coverage": cov}


@app.get("/health/engine")
async def health_engine() -> dict:
    """Alert-engine freshness for the UI 'paused' banner. Tells the frontend
    (which runs on the user's phone, not the frozen host) whether the alert cron
    has actually run recently during market hours. DISPLAY-only; see
    backend/observability/engine_heartbeat.py."""
    try:
        from observability.engine_heartbeat import engine_status
        return await asyncio.to_thread(engine_status)
    except Exception as exc:  # never break the page on a freshness read
        log.warning("health/engine failed: %s", exc)
        return {"market_open": False, "stale": False, "stale_reason": None,
                "error": str(exc)}


@app.get("/health/audit")
async def health_audit_get(
    run: bool = Query(False, description="Run a fresh audit (no alert) instead of the cached one"),
):
    """Fail-safe health audit — silent-failure observability across the data +
    compute layer (scan freshness, price cache, Mongo, gauge, app-log errors,
    disk). Returns the cron's latest result; ?run=true recomputes on the spot
    without pushing an alert. See backend/observability/health_audit.py."""
    from observability import health_audit
    if run:
        return JSONResponse(_scrub_nan(await asyncio.to_thread(health_audit.run_audit, False, False)))
    cached = health_audit.load_latest_audit()
    if cached is None:
        cached = await asyncio.to_thread(health_audit.run_audit, False, False)
    return JSONResponse(_scrub_nan(cached))


async def _quote_from_sepa_cache(sym: str) -> Optional[dict]:
    """Synthesize a quote payload from SEPA's daily-bar cache as a last-resort
    fallback when the live in-memory cache has no data for a symbol.

    Used when Finnhub is unreachable, the API container just restarted (cache
    empty), or the user added a ticker outside market hours. Returns None if
    SEPA's price cache also has nothing for this symbol.
    """
    try:
        from sepa import prices as sepa_prices
    except Exception:
        return None
    df = await asyncio.to_thread(sepa_prices.load_prices, sym)
    if df is None or df.empty:
        return None
    last = df.iloc[-1]
    prev = df.iloc[-2] if len(df) >= 2 else None
    last_close = float(last["close"])
    prev_close = float(prev["close"]) if prev is not None else None
    pct = round((last_close - prev_close) / prev_close * 100, 3) if prev_close else None
    last_ts = df.index[-1]
    try:
        last_ts_iso = last_ts.isoformat() if hasattr(last_ts, "isoformat") else str(last_ts)
    except Exception:
        last_ts_iso = None
    return {
        "symbol": sym,
        "price": last_close,
        "open": float(last["open"]),
        "high": float(last["high"]),
        "low": float(last["low"]),
        "volume": float(last["volume"]),
        "prev_close": prev_close,
        "pct_change": pct,
        "source": "sepa_cache",
        "last_bar_iso": last_ts_iso,
        "ts": time.time(),
        "stale": True,
    }


@app.get("/snapshot")
async def snapshot(
    symbols: Optional[str] = Query(None, description="Optional comma-separated list to fill from SEPA cache when absent"),
) -> dict:
    """Return the live-cache snapshot.

    If `?symbols=` is supplied, any requested symbol that is missing from the
    live cache is filled from the SEPA daily-bar cache (yesterday's close as
    a last-resort fallback). Lets the Live Stream UI show last-known data
    even when Finnhub is rate-limited or the markets are closed.
    """
    snap = await cache.snapshot()
    if not symbols:
        return snap
    needed = [s.strip().upper() for s in symbols.split(",") if s.strip()]
    out = dict(snap)
    for s in needed:
        if s in out:
            continue
        fallback = await _quote_from_sepa_cache(s)
        if fallback:
            out[s] = fallback
    return out


@app.get("/cheetah")
async def cheetah() -> JSONResponse:
    """Cheetah Score dataset — computed fresh from FORMULA_WEIGHTS each request.
    Click "Rerun formulas" on the dashboard to refetch."""
    return JSONResponse(
        {
            "weights": FORMULA_WEIGHTS,
            "stocks": with_computed_scores(CHEETAH_STOCKS),
            "computedAt": time.time(),
        }
    )


@app.get("/competitors")
async def competitors() -> JSONResponse:
    """Growing direct competitors for anchor cheetahs (NVDA, CRDO, ...)."""
    return JSONResponse(get_competitor_groups())


@app.get("/unicorns")
async def unicorns() -> JSONResponse:
    """Rapidly-growing private unicorns (Tier 2 — not publicly tradable)."""
    return JSONResponse(UNICORNS)


@app.get("/etfs")
async def etfs() -> JSONResponse:
    """Thematic ETFs riding the same tailwinds as the Cheetahs."""
    return JSONResponse(ETFS)


_symbol_search_cache: dict[str, tuple[float, list[dict]]] = {}
_SYMBOL_SEARCH_TTL = 6 * 3600  # 6 hours


@app.get("/symbol-search")
async def symbol_search(
    q: str = Query(..., min_length=1, max_length=32, description="Free-text query — ticker or company name"),
):
    """Proxy Finnhub's free-tier symbol-search.

    Lets the Live Stream typeahead resolve any ticker the user can type
    (not just symbols in the curated 148-mover list). Cached 6 h per query
    string in-process to stay under Finnhub's free-tier rate limit.
    """
    if not FINNHUB_API_KEY:
        return JSONResponse({"q": q, "results": [], "error": "FINNHUB_API_KEY not set"})

    key = q.strip().upper()
    if not key:
        return JSONResponse({"q": q, "results": []})

    now = time.time()
    hit = _symbol_search_cache.get(key)
    if hit and (now - hit[0]) < _SYMBOL_SEARCH_TTL:
        return JSONResponse({"q": q, "results": hit[1], "cached": True})

    global _rest_client
    if _rest_client is None:
        _rest_client = httpx.AsyncClient(timeout=10, limits=http_hygiene.NO_KEEPALIVE)
    try:
        r = await _rest_client.get(
            "https://finnhub.io/api/v1/search",
            params={"q": key, "token": FINNHUB_API_KEY, "exchange": "US"},
        )
        if r.status_code != 200:
            return JSONResponse({"q": q, "results": [], "error": f"finnhub {r.status_code}"})
        data = r.json() or {}
        # Finnhub returns {count, result: [{description, displaySymbol, symbol, type}]}
        results = []
        for row in (data.get("result") or [])[:25]:
            sym = row.get("symbol") or row.get("displaySymbol")
            if not sym or "." in sym:  # skip non-US ADR-style alt-listings
                continue
            results.append({
                "symbol": sym.upper(),
                "display_symbol": (row.get("displaySymbol") or sym).upper(),
                "name": row.get("description") or "",
                "type": row.get("type") or "Common Stock",
            })
        _symbol_search_cache[key] = (now, results)
        return JSONResponse({"q": q, "results": results, "cached": False})
    except Exception as exc:
        log.warning("symbol-search failed for %s: %s", q, exc)
        return JSONResponse({"q": q, "results": [], "error": str(exc)})


@app.get("/news")
async def news(symbol: str = Query(default="", description="Ticker; leave blank for market news")):
    """Aggregated real-time headlines from Finnhub + Yahoo RSS + Google News RSS."""
    if symbol.strip():
        items = await fetch_news(symbol.strip().upper())
    else:
        items = await market_news()
    return JSONResponse({"symbol": symbol.upper() or None, "items": items, "fetchedAt": time.time()})


async def sse_event_generator(
    request: Request, symbols: list[str]
) -> AsyncGenerator[str, None]:
    last_sent: dict[str, float] = {}
    snap = await cache.snapshot()
    for sym in symbols:
        if sym in snap:
            yield f"event: quote\ndata: {json.dumps(snap[sym])}\n\n"
            last_sent[sym] = snap[sym].get("ts", 0)

    while True:
        if await request.is_disconnected():
            log.info("SSE client disconnected.")
            break
        current = await cache.snapshot()
        for sym in symbols:
            q = current.get(sym)
            if not q:
                continue
            if q.get("ts", 0) > last_sent.get(sym, 0):
                yield f"event: quote\ndata: {json.dumps(q)}\n\n"
                last_sent[sym] = q["ts"]
        yield ": heartbeat\n\n"
        await asyncio.sleep(1)


@app.get("/stream")
async def stream(
    request: Request,
    symbols: str = Query(
        default=",".join(DEFAULT_SYMBOLS),
        description="Comma-separated tickers, e.g. NVDA,META,PLTR",
    ),
):
    syms = [s.strip().upper() for s in symbols.split(",") if s.strip()]
    if not syms:
        raise HTTPException(400, "At least one symbol required")
    await subscribe_symbols(syms)
    return StreamingResponse(
        sse_event_generator(request, syms),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


# ---------------------------------------------------------------------------
# Market regime — composite uptrend/pressure/correction classifier
# ---------------------------------------------------------------------------
@app.get("/market/regime")
async def market_regime_get(force: bool = Query(False, description="Bypass 15-min cache")):
    """IBD-style market regime label.

    Composite of: SPY+QQQ trend templates, Russell-1000 breadth (from latest
    scan), distribution day count, VIX percentile. Cached 15 minutes.
    See backend/sepa/regime_backtest_10y.json for backtested accuracy.
    """
    from sepa import market_regime as mr

    def _regime() -> dict:
        # Shared parse (once per scan write) and off the event loop: this is
        # polled by every open page (HTTP 524 incident 2026-09-30).
        rows = (sepa_scanner.load_latest_shared() or {}).get("all_results") or []
        return mr.regime(scan_rows=rows, force=force)
    return JSONResponse(await asyncio.to_thread(_regime))


@app.get("/market/macro-risk")
async def market_macro_risk_get():
    """Macro / geopolitical RISK read (war, sanctions, oil, rates, debt …) layered
    on top of the SEPA score. Returns the cached market-wide assessment + per-stock
    scores for any ?symbols=AAA,BBB. Higher = more macro risk. Refreshed by cron;
    this never blocks on a fresh compute. Analytical gauge, not advice."""
    from sepa import macro_risk as mrisk
    market = mrisk.get_market()
    return JSONResponse({"market": market, "stale": (market or {}).get("stale", True)})


@app.post("/market/macro-risk/refresh")
async def market_macro_risk_refresh(email: str = Depends(current_user_email)):
    """Recompute the macro-risk read now (regime + headlines + optional LLM).
    Owner-only — also runs hourly via cron."""
    import auth
    if email not in getattr(auth, "HOUSE_OWNER_EMAILS", set()):
        return JSONResponse({"error": "owner only"}, status_code=403)
    from sepa import macro_risk as mrisk
    out = await mrisk.refresh_market()
    return JSONResponse({"ok": True, "market": out})


@app.get("/market/posture")
async def market_posture():
    """Top-down DEFENSIVE posture for the portfolio — combines our macro regime,
    market trend-confirmation (S&P/Nasdaq), and breadth into
    risk_off / caution / constructive. The same read drives the market-aware
    hold/sell overlay in position_lens. Analytical gauge, not advice."""
    from sepa import position_lens
    return JSONResponse(await asyncio.to_thread(position_lens._market_posture))


@app.get("/market/gauge")
async def market_gauge_get(force: bool = Query(False, description="Bypass the 5-min cache")):
    """Pounce Market Gauge — our own book-grounded read of the general market's
    health: a 0-100 score + Constructive / Caution / Risk-Off + a Minervini
    exposure band. Composes the index Trend Template (SPY/QQQ, p.79), the macro
    regime, breadth, and an index distribution-day / follow-through read.
    Educational, NOT advice. See docs/sepa/market_gauge_methodology.md."""
    from sepa import market_gauge
    return JSONResponse(_scrub_nan(await asyncio.to_thread(market_gauge.get_gauge, force)))


@app.get("/market/iv")
async def market_iv_get(force: bool = Query(False, description="Bypass the 3-min cache")):
    """Market implied-volatility read for the nav badge beside the Market Gauge
    (Ajay 2026-09-06): VIX level, day change, 252-day percentile, term
    structure (9D / 30D / 3M) and VVIX. House read on the VIX family — the
    same source and cut points the gauge's volatility pillar uses. Not advice."""
    from sepa import iv_read
    return JSONResponse(_scrub_nan(await asyncio.to_thread(iv_read.get, force)))


@app.get("/market/gauge/history")
async def market_gauge_history(days: int = Query(90, ge=2, le=365)):
    """Daily market-gauge trend — one point per ET day (Ajay 2026-06-13). History
    accumulates from 2026-06-13 onward; older reads weren't retained."""
    from sepa import market_gauge
    return JSONResponse(_scrub_nan(await asyncio.to_thread(market_gauge.history, days)))


@app.get("/market/fear-greed")
async def market_fear_greed_get(force: bool = Query(False, description="Bypass the cache")):
    """Fear & Greed index — CNN Business's published index surfaced in-app: the
    0-100 score + rating, previous close / 1wk / 1mo / 1yr, the seven component
    sub-indices, and a recent trend. Attribution travels in the payload (`source`
    = CNN Business). Sentiment context for the Market Gauge page — NOT advice."""
    from sepa import fear_greed
    return JSONResponse(_scrub_nan(await asyncio.to_thread(fear_greed.get, force)))


@app.get("/market/macro-indicators")
async def market_macro_indicators_get(force: bool = Query(False, description="Bypass the 6h cache")):
    """Live macro dashboard for the Market Gauge page — CPI & Core CPI (YoY),
    unemployment, Fed funds and the 10y-3m curve, each with the latest value, the
    change vs the prior print, a ~24-point trend, and the next scheduled release
    date (real FRED release calendar). Educational context, NOT a forecast."""
    import macro_indicators
    return JSONResponse(_scrub_nan(await asyncio.to_thread(macro_indicators.get, force)))


@app.post("/usage/track")
async def usage_track(payload: dict, email: str = Depends(current_user_email)):
    """Record a batch of usage events (page views + feature interactions) for the
    /usage heatmap. Owner-only; stores route/feature NAMES only — no PII."""
    import usage
    events = (payload or {}).get("events") or []
    return JSONResponse(await asyncio.to_thread(usage.record_events, events))


@app.get("/macro/calendar")
async def macro_calendar_get(days: int = Query(14, ge=7, le=30),
                             force: bool = Query(False, description="Bypass the 6h cache"),
                             email: str = Depends(current_user_email)):
    """Tiered macro calendar for the regime check — upcoming data releases (real
    FRED release dates + the Federal Reserve's own calendar) bucketed T1 market-movers / T2 trend-shapers / T3
    context, plus earnings ahead for tracked names. Educational, NOT a forecast."""
    import macro_calendar
    return JSONResponse(_scrub_nan(await asyncio.to_thread(macro_calendar.get_macro_calendar, force, days)))


# Catch-all `/macro/{symbol}` (LLM macro brief) is registered HERE — AFTER the
# specific `/macro/calendar` route above — so it does NOT swallow it. Moving
# this include back up next to its import re-breaks the Market Gauge page.
app.include_router(macro_router)


@app.get("/longterm/summary")
async def longterm_summary(force: bool = Query(False, description="Bypass the 5-min cache"),
                           email: str = Depends(current_user_email)):
    """Live tracker for the ZONETRADER618 Long-Term Stocks report card — the
    author's frozen entry/gain numbers enriched with current price, gain-now,
    demand-zone state (our engine), 10% trailing-stop status, and SEPA
    leaderboard/pullback cross-refs. Educational tracking, NOT advice."""
    import longterm
    return JSONResponse(_scrub_nan(await asyncio.to_thread(longterm.get_longterm, force)))


@app.get("/usage/summary")
async def usage_summary(days: int = Query(30, ge=1, le=180),
                        email: str = Depends(current_user_email)):
    """Aggregated usage — top pages/features + a weekday×hour heatmap of when YOU
    use the app (page data from the existing analytics; feature clicks from
    usage_stats). Powers /usage."""
    import usage
    return JSONResponse(_scrub_nan(await asyncio.to_thread(usage.summary, email, days)))


@app.get("/market/overview")
async def market_overview():
    """Overall-market context for the heatmap header: the major index ETFs with
    today's % move + breadth across the scanned universe (how many names are up vs
    down today) — so a holder can see it's the whole tape, not just their names."""
    from portfolio import quotes
    from sepa import scanner
    INDICES = [("SPY", "S&P 500"), ("QQQ", "Nasdaq 100"), ("DIA", "Dow"), ("IWM", "Russell 2000")]

    def _run():
        qm = quotes.fetch_quotes([s for s, _ in INDICES]) or {}
        idx = []
        for sym, label in INDICES:
            q = qm.get(sym) or {}
            last, prev, dc = q.get("last"), q.get("prev_close"), q.get("day_change")
            pct = None
            if last is not None and prev:
                pct = round((last / prev - 1) * 100, 2)
            elif dc is not None and prev:
                pct = round(dc / prev * 100, 2)
            idx.append({"symbol": sym, "label": label, "last": last, "day_pct": pct})

        # Breadth across the latest scan (today's day_change_pct per name).
        rows = (scanner.load_latest_shared() or {}).get("all_results") or []
        ch = [r.get("day_change_pct") for r in rows if r.get("day_change_pct") is not None]
        breadth = None
        if ch:
            down = sum(1 for x in ch if x < 0)
            breadth = {
                "total": len(ch), "down": down, "up": sum(1 for x in ch if x > 0),
                "down_pct": round(100 * down / len(ch)),
                "avg_pct": round(sum(ch) / len(ch), 2),
            }
        return {"indices": idx, "breadth": breadth}

    return JSONResponse(_scrub_nan(await asyncio.to_thread(_run)))


@app.get("/portfolio/diagnosis/{symbol}")
async def portfolio_diagnosis_symbol(symbol: str,
                                     force: bool = Query(False),
                                     writeup: bool = Query(True, description="false = fast scorecard, skip the LLM"),
                                     provider: str = Query("anthropic", description="anthropic | local"),
                                     email: str = Depends(current_user_email)):
    """'What's driving this move?' — a factor scorecard (macro / sector / distribution
    / liquidity / stock-specific / trend) + a sector-tailored LLM write-up. Cached 3h.
    writeup=false returns the scorecard instantly (no LLM); a cache hit returns the
    full read either way. When the caller HOLDS the name the read is personalized to
    their cost basis (P&L, R-multiple, hold-until-signal). Not advice."""
    from portfolio import diagnosis as dg
    from portfolio import store as pstore
    # Resolve the caller's blended cost basis server-side (never in the URL — it's
    # personal financial data); a name can sit across accounts so aggregate.
    entry = shares = None
    try:
        hs = [h for h in pstore.list_holdings(email)
              if (h.get("ticker") or "").upper() == symbol.upper()]
        tot_sh = sum(float(h.get("shares") or 0) for h in hs)
        tot_cost = sum(float(h.get("cost_basis") or 0) for h in hs)
        if tot_sh > 0 and tot_cost > 0:
            entry = round(tot_cost / tot_sh, 4)
            shares = tot_sh
    except Exception:
        pass
    out = await asyncio.to_thread(dg.diagnose, symbol, entry=entry, shares=shares,
                                  use_llm=writeup, force=force, provider=provider)
    return JSONResponse(_scrub_nan(out))


@app.get("/portfolio/diagnosis")
async def portfolio_diagnosis_all(email: str = Depends(current_user_email),
                                  provider: str = Query("anthropic")):
    """Diagnose every holding in the caller's portfolio."""
    from portfolio import diagnosis as dg
    out = await asyncio.to_thread(dg.diagnose_portfolio, email, provider=provider)
    return JSONResponse(_scrub_nan(out))


# ---------------------------------------------------------------------------
# SEPA (Minervini) endpoints
# ---------------------------------------------------------------------------

import math as _math

def _scrub_nan(o):
    """Recursively replace NaN/Inf floats with None so JSONResponse can
    serialize them. Added 2026-05-28 after the is_candidate semantics fix
    (book p.79) exposed NaN values latent in scanner outputs — the old
    1-candidate state never hit them, but with the wider 230-name watchlist
    one of the rows has a NaN that crashes strict JSON encoding.
    Recursive but cheap — payload is ~1.2MB / 230 candidates."""
    if isinstance(o, float):
        if _math.isnan(o) or _math.isinf(o):
            return None
        return o
    if isinstance(o, dict):
        return {k: _scrub_nan(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_scrub_nan(v) for v in o]
    if isinstance(o, tuple):
        return tuple(_scrub_nan(v) for v in o)
    return o

@app.get("/sepa/scan")
async def sepa_scan_get(
    request: Request,
    slim: bool = Query(False, description="Drop all_results (~95% payload reduction). Use for fast phone first-paint."),
):
    """Return the most recent persisted scan (no recompute).

    The full payload is ~4MB because all_results carries every analyzed
    symbol. Pass ``?slim=true`` to receive ONLY candidates + market context
    + scan metadata — drops to ~150KB. The frontend uses slim by default
    for fast phone first-paint and only fetches the full payload on demand
    (when the user toggles 'show all analyzed').
    """
    built = await asyncio.to_thread(_sepa_scan_body, bool(slim))
    if built is None:
        return JSONResponse({"candidates": [], "message": "no scan yet — POST /sepa/scan"},
                            status_code=200)
    body, gz = built
    if "gzip" in (request.headers.get("accept-encoding") or "").lower():
        # Pre-compressed off the loop; GZipMiddleware passes a response that
        # already has Content-Encoding through untouched (level-9 gzip of the
        # 24 MB body on the loop cost ~1.1 s per fetch).
        return Response(content=gz, media_type="application/json",
                        headers={"Content-Encoding": "gzip", "Vary": "Accept-Encoding"})
    return Response(content=body, media_type="application/json")


_SCAN_BODY_LOCK = threading.Lock()
_SCAN_BODY_BUILD = threading.Lock()
_SCAN_BODY: dict = {}


def _sepa_scan_payload(latest: dict, slim: bool) -> dict:
    if not slim:
        return _scrub_nan(latest)
    # Build a slim payload — same shape minus the heavy all_results
    # array. If candidates is empty (typical: scanner stores only
    # all_results), filter from all_results so the UI has something
    # to render immediately. Includes top-rated analyzed names
    # (BUY/STRONG_BUY/WATCH) so 'show all' isn't blank pre-loadFull.
    all_r = latest.get("all_results") or []
    cands = latest.get("candidates") or [
        c for c in all_r if c.get("is_candidate")
    ]
    # If still empty, surface the top-rated names so the page paints
    # with SOMETHING — slim payload should be useful, not blank.
    if not cands:
        cands = [
            c for c in all_r
            if (c.get("rating") or "").upper() in ("STRONG_BUY", "BUY", "WATCH")
        ]
    slim_payload = {k: v for k, v in latest.items() if k != "all_results"}
    slim_payload["candidates"] = cands
    slim_payload["_slim"] = True
    slim_payload["_full_count"] = len(all_r)
    # Scrub NaN/Inf — strict JSON encoder can't emit them. Exposed
    # 2026-05-28 by book-aligned is_candidate semantics fix that
    # widened the candidate list from 1 to 230.
    return _scrub_nan(slim_payload)


def _sepa_scan_body(slim: bool) -> Optional[tuple]:
    """(json bytes, gzip bytes) for /sepa/scan, built ONCE per scan write
    (keyed by latest.json's mtime + size), single-flight, in a worker thread.
    The full payload is ~24 MB at the full universe: parsing, scrubbing,
    encoding and gzipping it on the event loop froze every request (HTTP 524
    incident 2026-09-30). Reads the SHARED parse — _sepa_scan_payload only
    builds new dicts/lists (_scrub_nan copies), it never mutates it."""
    key = sepa_scanner.latest_key()
    if key is None:
        return None
    with _SCAN_BODY_LOCK:
        hit = _SCAN_BODY.get(slim)
        if hit and hit[0] == key:
            return hit[1], hit[2]
    with _SCAN_BODY_BUILD:
        with _SCAN_BODY_LOCK:
            hit = _SCAN_BODY.get(slim)
            if hit and hit[0] == key:
                return hit[1], hit[2]
        latest = sepa_scanner.load_latest_shared()
        if not latest:
            return None
        body = JSONResponse(_sepa_scan_payload(latest, slim)).body
        gz = gzip.compress(body, compresslevel=6)
        with _SCAN_BODY_LOCK:
            _SCAN_BODY[slim] = (key, body, gz)
        return body, gz


@app.post("/sepa/scan")
async def sepa_scan_post(
    with_catalyst: bool = Query(False),
    no_catalyst: Optional[bool] = Query(None, deprecated=True),
    fast: bool = Query(False, description="Use cached research blobs (fast path)"),
    mode: Optional[str] = Query(None, description="Universe mode: curated/sp500/russell1000/expanded"),
):
    """Run a fresh scan across the universe.

    Two paths:
      - default (heavy)       — full per-symbol analysis. ~3-15min on a large
                                universe. Refreshes research as a side-effect.
      - ?fast=true            — joins cached research with today's prices.
                                Typical ~20-30s. Falls back to full analysis
                                for symbols missing from the cache.

    Pass ?with_catalyst=true on a heavy scan to also fetch news/earnings.
    Legacy ?no_catalyst=bool still accepted (inverted).
    """
    include = (not no_catalyst) if no_catalyst is not None else with_catalyst
    if fast:
        result = await asyncio.to_thread(
            sepa_scanner.scan_universe_fast, None, True, mode, True
        )
    else:
        symbols = None
        if mode:
            from sepa.universe import load_universe
            symbols = await asyncio.to_thread(load_universe, mode)
        result = await asyncio.to_thread(
            sepa_scanner.scan_universe, symbols, include, True, None, True,  # defer_insider_sweep
        )
        # Broad insider sweep runs in the background + pushes insider.update SSE.
        _kick_background_insider_sweep((result or {}).get("deferred_insider_symbols"))
    return JSONResponse(result)


# ── Post-scan background insider sweep (Ajay 2026-06-17) ─────────────────────
# The broad EDGAR insider sweep used to run INSIDE the scan, blocking it for
# minutes (and storming SEC with 429s). It's now deferred to this detached task:
# the scan returns as soon as price-side + top-20 enrichment are done, and this
# fetches each remaining candidate's insider data — globally rate-limited in
# sepa/insider._edgar_get — pushing an `insider.update` SSE event per symbol so
# the cards' 🟢 Cluster / Insider chips fill in LIVE while the app stays usable.
_insider_bg_tasks: set = set()


async def _run_background_insider_sweep(symbols: List[str]) -> None:
    if not symbols:
        return
    from sepa import card_enrichment
    from events import publish
    sem = asyncio.Semaphore(int(os.getenv("INSIDER_BG_CONCURRENCY", "3") or 3))
    done = {"n": 0}
    total = len(symbols)
    log.info("background insider sweep starting: %d candidates", total)

    async def one(sym: str) -> None:
        async with sem:
            try:
                insider = await card_enrichment.refresh_insider(sym)
                publish("insider.update", {"symbol": sym, "insider": insider})
            except Exception as exc:
                log.warning("background insider sweep %s failed: %s", sym, exc)
            done["n"] += 1

    try:
        await asyncio.gather(*(one(s) for s in symbols))
        publish("insider.sweep_done", {"count": done["n"], "total": total})
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        log.warning("background insider sweep errored: %s", exc)
    log.info("background insider sweep complete: %d/%d", done["n"], total)


def _kick_background_insider_sweep(symbols: Optional[List[str]]) -> None:
    """Fire-and-forget — DETACHED from the scan request so it survives the SSE
    stream closing / the user navigating away (the live updates arrive on the
    separate global /events stream, not the scan stream)."""
    syms = [s for s in (symbols or []) if s]
    if not syms:
        return
    task = asyncio.create_task(_run_background_insider_sweep(syms))
    _insider_bg_tasks.add(task)            # hold a ref so it isn't GC'd mid-flight
    task.add_done_callback(_insider_bg_tasks.discard)


@app.get("/sepa/scan/stream")
async def sepa_scan_stream(
    request: Request,
    with_catalyst: bool = Query(False),
    fast: bool = Query(False),
    mode: Optional[str] = Query(None),
):
    """Server-Sent Events stream for a live scan.

    Same parameters as POST /sepa/scan. Opens an event stream that emits:

      event: phase     — phase transitions (loading_universe / rs / scanning /
                         enriching / writing / market_context)
      event: ticker    — per-symbol completion (current/total/symbol/analyzed/
                         candidate_count). Fires on actual completion order
                         (uses concurrent.futures.as_completed).
      event: candidate — when a hit is found mid-scan (symbol/score/rating)
      event: enrich    — per-candidate catalyst/insider/CANSLIM pass progress
      event: log       — freeform info/warn lines
      event: heartbeat — every 15s when idle, keeps proxies from killing the
                         connection during long ticker-level work
      event: done      — final scan payload (same shape as POST /sepa/scan)
      event: error     — terminal failure with message

    Heartbeats stop on `done` or `error`. Client should close the EventSource
    when it sees one of those.
    """
    loop = asyncio.get_event_loop()
    emitter = SepaProgressEmitter(loop=loop)

    async def run_scan():
        try:
            if fast:
                result = await asyncio.to_thread(
                    sepa_scanner.scan_universe_fast,
                    None, True, mode, True, emitter,
                )
            else:
                symbols = None
                if mode:
                    from sepa.universe import load_universe
                    symbols = await asyncio.to_thread(load_universe, mode)
                result = await asyncio.to_thread(
                    sepa_scanner.scan_universe,
                    symbols, with_catalyst, True, emitter, True,  # defer_insider_sweep
                )
            emitter.emit("done", result=result)
            # Hand the deferred insider sweep to a detached background task — the
            # scan is DONE, the app is usable, and `insider.update` SSE events
            # fill in the cluster/insider chips live as EDGAR data lands.
            if not fast:
                _kick_background_insider_sweep((result or {}).get("deferred_insider_symbols"))
        except Exception as exc:
            log.exception("scan stream failed: %s", exc)
            emitter.emit("error", message=str(exc))
        finally:
            emitter.close()

    task = asyncio.create_task(run_scan())

    async def event_stream():
        import json as _json
        try:
            async for ev in emitter.stream(heartbeat_sec=15.0):
                # Bail out if client disconnected mid-stream
                if await request.is_disconnected():
                    log.info("SSE client disconnected — cancelling scan task")
                    task.cancel()
                    return
                event_type = ev.pop("type", "message")
                # Scrub NaN/Inf — json.dumps default allow_nan=True emits
                # literal NaN/Infinity which is invalid JSON per spec, so
                # the FE's JSON.parse throws on the 'done' event's payload
                # (it contains the full scan result with 230+ candidates;
                # any NaN in volume/dual_momentum sinks the parse). When
                # parse fails inside the try/catch, setState({scanning:
                # false}) never runs and the button stays stuck on
                # "Scanning..." after the scan actually finished. Fixed
                # 2026-05-29 by scrubbing the event payload + emitting
                # strict JSON.
                clean = _scrub_nan(ev)
                yield f"event: {event_type}\ndata: {_json.dumps(clean, default=str, allow_nan=False)}\n\n"
        finally:
            # Make sure the underlying scan is cancelled if the stream is closing
            if not task.done():
                task.cancel()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@app.get("/sepa/moat/{symbol}/peers")
async def sepa_moat_peers(symbol: str, limit: int = Query(6, ge=1, le=15)):
    """Same-industry peer comparison for the Buffett-style moat score.

    Drives the clickable moat-chip modal — shows the user *why* a stock
    scored where it did, relative to peers doing the same thing. Reads
    moat data from the latest cached scan; falls back to a fresh
    compute for the target only if it isn't in the scan."""
    from sepa import moat_peers
    return JSONResponse(
        await asyncio.to_thread(moat_peers.find_peers, symbol, limit)
    )


@app.get("/sepa/research/status")
async def sepa_research_status():
    """Cache freshness for the research layer (drives the UI banner)."""
    return JSONResponse(await asyncio.to_thread(sepa_research.status))


@app.post("/sepa/research/refresh")
async def sepa_research_refresh(
    mode: Optional[str] = Query(None),
    no_canslim: bool = Query(False),
    workers: int = Query(6, ge=1, le=16),
):
    """Heavy weekly batch — re-runs VCP/Power Play/CANSLIM across the universe.

    Designed for the Sunday cron. Costs ~10-30 min on Russell 1000.
    Returns immediately with the run summary; doesn't block on Mongo writes.
    """
    from sepa.universe import load_universe
    syms = await asyncio.to_thread(load_universe, mode)
    result = await asyncio.to_thread(
        sepa_research.refresh_universe,
        syms,
        max_workers=workers,
        with_canslim=not no_canslim,
    )
    return JSONResponse(result)


@app.get("/sepa/brief")
async def sepa_brief_get():
    """Return the cached morning brief. Regenerate via POST /sepa/brief."""
    b = sepa_brief.load_brief()
    if not b:
        return JSONResponse({"message": "no brief yet — POST /sepa/brief"},
                            status_code=200)
    return JSONResponse(b)


@app.post("/sepa/brief")
async def sepa_brief_post():
    result = await asyncio.to_thread(sepa_brief.generate_brief, True)
    return JSONResponse(result)


_profile_cache: dict[str, dict] = {}


async def _company_profile(sym: str) -> dict:
    """Lightweight company profile (name + exchange) from Finnhub. Cached in-process."""
    if sym in _profile_cache:
        return _profile_cache[sym]
    if not FINNHUB_API_KEY:
        return {}
    global _rest_client
    if _rest_client is None:
        _rest_client = httpx.AsyncClient(timeout=10, limits=http_hygiene.NO_KEEPALIVE)
    try:
        # Finnhub keys profiles by the LIVE ticker: profile2?symbol=SQ returns
        # {} while XYZ returns "Block Inc". The cache stays keyed by what the
        # caller asked for. See sepa/symbols.py.
        from sepa import symbols as _sym
        r = await _rest_client.get(
            "https://finnhub.io/api/v1/stock/profile2",
            params={"symbol": _sym.resolve(sym), "token": FINNHUB_API_KEY},
        )
        if r.status_code == 200:
            d = r.json() or {}
            profile = {
                "name": d.get("name"),
                "exchange": d.get("exchange"),
                "industry": d.get("finnhubIndustry"),
                "country": d.get("country"),
                "logo": d.get("logo"),
                "weburl": d.get("weburl"),
            }
            _profile_cache[sym] = profile
            return profile
    except Exception as exc:
        log.warning("profile fetch failed for %s: %s", sym, exc)
    return {}


@app.get("/sepa/live-prices")
async def sepa_live_prices():
    """Real-time prices for all current SEPA candidates via Massive bulk snapshot.

    Returns within 2-3s. Frontend polls this every 2 min during market hours
    to keep price/change_pct fresh without re-running the full SEPA scan.

    Response: {updated_at, prices: {SYMBOL: {price, change_pct, volume}}}
    """
    from sepa import prices as sepa_prices, scanner as sepa_sc
    latest = await asyncio.to_thread(sepa_sc.load_latest_shared) or {}
    # Pool all_results symbols so we cover watchlist + non-candidates too
    symbols = [r["symbol"] for r in (latest.get("all_results") or [])]
    if not symbols:
        return {"updated_at": int(time.time()), "prices": {}}

    live = await asyncio.to_thread(sepa_prices.bulk_live_prices, symbols)
    return {"updated_at": int(time.time()), "prices": live}


@app.get("/sepa/live-gate/{symbol}")
async def sepa_live_gate(symbol: str):
    """Live Trend Template + relative volume recomputed against the CURRENT
    quote (Ajay 2026-06-11: KIM sat at 7/8, failing 30%-above-low by a hair
    on the cached close — a live tick can flip it). Same book checks, live
    price. Powers the live SEPA gate strip on the ticker detail page."""
    from sepa import live_gate
    return JSONResponse(_scrub_nan(await asyncio.to_thread(live_gate.live_gate, symbol)))


@app.get("/sepa/live-price/{symbol}")
async def sepa_live_price(symbol: str):
    """Single-symbol real-time quote (Massive). Powers the live-price tag
    next to the TradingView embed, which is ~15-min delayed by design
    (anonymous embed) — this keeps the REAL number on screen anyway."""
    from sepa import prices as sepa_prices
    from sepa.quote_view import quote_view
    live = await asyncio.to_thread(sepa_prices.bulk_live_prices, [symbol.upper()])
    q = live.get(symbol.upper()) or {}
    # `view` = regular close + day change AND the extended-hours print vs the
    # close, StockTwits-style (Ajay 2026-09-02).
    return JSONResponse({"updated_at": int(time.time()), **q, "view": quote_view(q)})


@app.get("/live/feed-status")
async def live_feed_status(events: int = Query(0), email: str = Depends(current_user_email)):
    """Health of the real-time quote feed — which source is active, whether the
    Massive WebSocket is connected/authenticated, and how fresh the last tick is.

    Use after a deploy to confirm prod is genuinely live: ``active_source``
    should be ``massive_ws`` and ``last_trade_age_s`` a few seconds during RTH.

    2026-11-09 (GG LIVE §3.1): + kicks / blind seconds / resume / lag / message
    rate, the served ``state`` + ``word`` (printed on /alerts). ``admin_word``
    and ``?events=1`` (the last kick-timeline rows) for admins only. The stocks
    key never appears (live_feed.status_payload scrubs every string).
    """
    from auth import is_admin_email
    on = live_feed.enabled()
    return live_feed.status_payload(
        tracked_n=len(tracked_symbols),
        admin=is_admin_email(email),
        events=bool(events),
        active_source=("massive_ws" if on else ("finnhub" if _finnhub_poller_enabled() else "none")),
        is_enabled=on,
    )


@app.get("/live/accumulation")
async def live_accumulation():
    """Real-time accumulation/distribution for every focus symbol.

    Each entry classifies the live trade tape against the NBBO (buy = lifted
    offer, sell = hit bid) and splits flow lit vs dark-pool (off-exchange).
    """
    return {
        "updated_at": int(time.time()),
        "focus": sorted(accumulation.tracker.focus),
        "accumulation": accumulation.tracker.snapshot_all(),
    }


@app.get("/live/accumulation/{symbol}")
async def live_accumulation_symbol(symbol: str):
    """Real-time accumulation/distribution for one stock.

    If the symbol isn't already in the focus set, it's added on demand (its Q
    feed is subscribed) and a ``warming_up`` flag is returned — poll again in a
    few seconds during market hours and it'll be populated.
    """
    sym = symbol.upper()
    snap = accumulation.tracker.snapshot(sym)
    if snap is None:
        if accumulation.tracker.add_focus(sym):
            if sym not in tracked_symbols:
                await subscribe_symbols([sym])
            await _ws_q_subscribe_queue.put(sym)
        return {"symbol": sym, "warming_up": True,
                "message": "subscribed — accumulation populates within seconds during market hours"}
    return snap


def _clean_json_floats(obj):
    """Recursively replace NaN / +Inf / -Inf with None for JSON safety.

    Python's stdlib json encoder (used by FastAPI's JSONResponse) rejects
    these values with ``ValueError: Out of range float values are not
    JSON compliant`` and the request 500s. NaN typically slips in when a
    derived metric divides by zero (e.g. revenue/shares for a freshly
    public ticker, or EPS growth when the prior quarter was zero).

    Strategy: walk dicts, lists, and tuples in place; replace bad floats
    with None at leaf nodes. Everything else (str, int, bool, None) is
    returned unchanged. Cost is one pass over the response object — cheap
    even for big candidate payloads (~5KB).

    Added 2026-05-27 after AVR's /sepa/candidate response 500'd on a NaN.
    """
    if isinstance(obj, dict):
        return {k: _clean_json_floats(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean_json_floats(v) for v in obj]
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None
    return obj


@app.get("/sepa/card-enrichment/{symbol}")
async def sepa_card_enrichment(
    symbol: str,
    refresh: bool = Query(False, description="Bypass 24h cache"),
):
    """JIT enrichment for SEPA cards: cluster insider buy + valuation signal.

    Cards on the SEPA list call this when they enter the viewport
    (IntersectionObserver in React). Cached 24h in Mongo so subsequent
    scrolls and quick re-renders don't hit EDGAR / yfinance again.

    See backend/sepa/card_enrichment.py for the signal definitions and
    cache semantics. Returns {symbol, insider, valuation, cached_at}.
    """
    from sepa import card_enrichment as _ce
    payload = await _ce.enrich(symbol.upper(), force_refresh=refresh)
    return JSONResponse(_clean_json_floats(payload))


@app.get("/sepa/longterm/{symbol}")
async def sepa_longterm(symbol: str):
    """The ten long-term fundamentals + the sector-relative score for one name.

    Ajay 2026-09-14: *"Move them to fundamentals tab in the individual ticker
    and give a score on the fundamentals ranking for longterm."*

    Its own endpoint rather than another block on `/sepa/candidate/{symbol}`:
    the Fundamentals tab is one of fourteen and most page loads never open it,
    while this call reaches the provider for the filed annual statements and
    pages the trade tape for block share. Bolting it onto the detail payload
    would put that cost on every ticker view.

    Answers 200 with `ok: false` and a reason rather than erroring — a name
    with no filed financials (a recent IPO, an ETF, a trust) is a normal case
    on this endpoint, not a fault.
    """
    from sepa import longterm as LT
    sym = (symbol or "").upper().strip()
    if not sym:
        return JSONResponse({"ok": False, "reason": "no symbol"}, status_code=200)
    try:
        return JSONResponse(_scrub_nan(LT.score_for(sym)))
    except Exception as exc:                                   # noqa: BLE001
        log.warning("sepa/longterm %s failed: %s", sym, exc)
        return JSONResponse({"ok": False, "symbol": sym,
                             "reason": f"{type(exc).__name__}"}, status_code=200)


@app.get("/sepa/candidate/{symbol}")
async def sepa_candidate_detail(symbol: str):
    """Deep-dive on a single candidate: trend + catalyst + insider + IPO age.

    If the ticker isn't in the latest scan's results (e.g. a user-searched
    name like RYOJ that wasn't in the universe, or a name like NOK that
    dropped out of liquidity gates), we auto-fall-back to an on-demand
    analyze. That way the detail page never renders a chipless head — the
    chips strip is the most important UI on this page since it lets the
    user see WHY a score was assigned. Added 2026-05-22.
    """
    sym = symbol.upper()
    # Shared parse, off the loop (HTTP 524 incident 2026-09-30). It is
    # READ-ONLY: the row is deep-copied, and the persist path below reads its
    # own private copy before it writes.
    latest = await asyncio.to_thread(sepa_scanner.load_latest_shared) or {}
    base = next(
        (c for c in (latest.get("all_results") or []) if c["symbol"] == sym),
        None,
    )
    if base is not None:
        base = copy.deepcopy(base)

    # Fallback path — symbol isn't in the latest scan, so run a one-shot
    # analyze. Mirrors POST /sepa/analyze/{symbol} but inline so the GET
    # endpoint is self-healing. We don't enrich with catalyst/insider here
    # because those are already fetched below in their own tasks.
    if base is None:
        try:
            from sepa import prices, rs_rank, scanner as sc, research as research_mod
            # PERF (Ajay 2026-06-18): use cached prices (cron keeps them warm —
            # was force=True, a ~2s refetch every load) and rank just THIS symbol
            # against a per-scan-cached universe-score distribution instead of
            # re-scoring all ~3000 names per request (was ~5s). rank_one returns
            # the same 1-99 percentile rs_ranks would; rs_map carries only `sym`,
            # which is all _analyze_symbol reads.
            await asyncio.to_thread(prices.load_prices, sym, "2y", False)
            universe_syms = [r["symbol"] for r in (latest.get("all_results") or [])] or [sym]
            rs_one = await asyncio.to_thread(
                rs_rank.rank_one, sym, universe_syms,
                cache_key=latest.get("generated_at"),
            )
            rs_map = {sym: rs_one} if rs_one is not None else {}
            # Pre-earnings blackout (entry_exit.PREEARNINGS_BLOCK_DAYS) — the
            # same one-read calendar the scan uses (2026-09-29, MU).
            earnings_map = await asyncio.to_thread(sc._earnings_map)
            analyzed = await asyncio.to_thread(
                sc._analyze_symbol, sym, rs_map,
                require_liquidity=False, require_min_adr=0.0,
                earnings_map=earnings_map,
            )
            if analyzed is not None:
                base = analyzed
                # Persist into latest scan so subsequent calls hit the fast path.
                try:
                    latest = await asyncio.to_thread(sepa_scanner.load_latest) or {}
                    all_res = [r for r in (latest.get("all_results") or []) if r["symbol"] != sym]
                    all_res.append(analyzed)
                    latest["all_results"] = all_res
                    if analyzed.get("is_candidate"):
                        cands = [r for r in (latest.get("candidates") or []) if r["symbol"] != sym]
                        cands.append(analyzed)
                        latest["candidates"] = cands
                    from pathlib import Path
                    Path(sepa_scanner.LATEST_PATH).write_text(json.dumps(latest, default=str))
                except Exception as exc:
                    log.warning("on-demand candidate persist failed for %s: %s", sym, exc)
                # Best-effort research blob refresh so the page picks up
                # technical/fundamental summaries on the analysis tab.
                try:
                    await asyncio.to_thread(research_mod.compute_research, sym)
                except Exception as exc:
                    log.warning("on-demand research compute failed for %s: %s", sym, exc)
        except Exception as exc:
            log.warning("on-demand candidate analyze failed for %s: %s", sym, exc)

    profile_task = asyncio.create_task(_company_profile(sym))
    smart_task = asyncio.create_task(sepa_smart_money(sym))
    catalyst = await sepa_catalyst_for(sym)
    # Detail-page only: grounded plain-English catalyst summary (cached per day,
    # local LLM / heuristic fallback). Never run in the multi-ticker scan.
    try:
        from sepa.catalyst import summarize_catalyst
        catalyst["summary"] = await asyncio.to_thread(summarize_catalyst, catalyst)
    except Exception:
        catalyst["summary"] = None
    insider = await sepa_insider(sym)
    ipo = await asyncio.to_thread(sepa_ipo_age, sym)
    profile = await profile_task
    smart_money = await smart_task
    # Sanitize NaN/Inf floats — Python's stdlib json rejects them as
    # "Out of range float values are not JSON compliant" and returns 500.
    # Encountered on AVR 2026-05-27 where the candidate base had a NaN
    # in one of its derived numeric fields (likely a per-share metric
    # divided by zero shares for a recent IPO / spin-off). Cleaner to
    # convert NaN→null universally than to chase down every division.
    # Delisted / halted detection: a known ticker whose daily bars stopped
    # printing (KALV after the Chiesi acquisition) has no live price and no
    # chart — TradingView shows "symbol doesn't exist" and our candles come up
    # empty. Flag it so the detail page shows a clean "no live data" state
    # instead of broken charts (Ajay 2026-06-23). Uses the same is_stale guard
    # the scan uses; prices are already cached (cron / the fallback above).
    stale_data = False
    last_bar = None
    try:
        from sepa import prices as _prices
        _df = await asyncio.to_thread(_prices.load_prices, sym)
        stale_data = bool(_prices.is_stale(_df))
        if _df is not None and len(_df):
            last_bar = str(_df.index[-1])[:10]
    except Exception as exc:                     # never let detection 500 the page
        log.debug("stale-data check failed for %s: %s", sym, exc)

    # Ajay 2026-08-16: this said "SATS looks delisted or acquired" while SATS
    # traded at $91.89 — EchoStar had renamed to ECHO and our series simply
    # stopped. Say what we actually observed (data stops on a date) and list
    # the possible causes; do not assert a corporate action we have not
    # verified. See sepa/symbols.py.
    from sepa import symbols as _symbols
    renamed = _symbols.rename_of(sym)
    if not stale_data:
        stale_reason = None
    elif renamed:
        stale_reason = (f"{sym} now trades as {renamed['to']} (since "
                        f"{renamed['effective']}). Charts follow the new symbol.")
    else:
        since = f" since {last_bar}" if last_bar else ""
        stale_reason = (f"Our price provider has returned no bars{since}. That "
                        "usually means the symbol was delisted, acquired or "
                        "renamed — but it can also be a data gap, so check "
                        "before acting on it.")

    payload = _clean_json_floats({
        "symbol": sym,
        "profile": profile,
        "base": base,
        "catalyst": catalyst,
        "insider": insider,
        "ipo_age": ipo,
        "smart_money": smart_money,
        "stale_data": stale_data,
        "stale_last_bar": last_bar,
        "renamed_to": (renamed or {}).get("to"),
        "stale_reason": stale_reason,
        # Page "as of" facts (2026-10-21, Ajay "Dated info."): the closed
        # session the SEPA read came from — as stamped on the row by the scan
        # that built it (None when that bar was in progress, or the row
        # predates the field) — and the served re-rate note from ONE constant.
        "as_of_close": (base or {}).get("as_of_close"),
        "rerate_text": sepa_scanner.rerate_text(),
    })
    return JSONResponse(payload)


def _analyze_for_verdict(sym: str, latest: dict):
    """Minimal on-demand analyze for the batch-verdict endpoint — the same
    rank_one + _analyze_symbol path the candidate page uses, but side-effect
    free (no persist / research). Returns the analyzed row or None."""
    try:
        from sepa import prices, rs_rank, scanner as sc
        prices.load_prices(sym, "2y", False)
        universe = [r["symbol"] for r in (latest.get("all_results") or [])] or [sym]
        rs_one = rs_rank.rank_one(sym, universe, cache_key=latest.get("generated_at"))
        rs_map = {sym: rs_one} if rs_one is not None else {}
        # 2026-09-29: the Portfolio / Auto-Pilot position cards read this
        # verdict too — without the calendar they never showed the
        # pre-earnings blackout (same gap the scanner call sites had).
        earnings_map = sc._earnings_map()
        return sc._analyze_symbol(sym, rs_map, require_liquidity=False, require_min_adr=0.0,
                                  earnings_map=earnings_map)
    except Exception as exc:
        log.warning("verdict analyze %s failed: %s", sym, exc)
        return None


@app.get("/sepa/verdicts")
async def sepa_verdicts(symbols: str, analyze: bool = True):
    """Batch Cheetah-Verdict (Minervini SEPA + Bonde) for a set of symbols —
    powers the Auto-Pilot positions table and the Portfolio cards so the user
    sees the same buy verdict the Analysis tab shows, per holding.

    Cache-first (instant for universe names); a bounded on-demand analyze fills
    held names not in today's scan. Returns {symbol: slim_verdict | null}.
    """
    from sepa.verdict_batch import parse_symbols, slim_verdict
    syms = parse_symbols(symbols)
    latest = sepa_scanner.load_latest() or {}
    by_sym = {c["symbol"]: c for c in (latest.get("all_results") or []) if c.get("symbol")}

    out: dict = {}
    misses: list[str] = []
    for s in syms:
        if s in by_sym:
            out[s] = slim_verdict(by_sym[s])
        else:
            misses.append(s)

    analyzed_n = 0
    if analyze and misses:
        capped = misses[:10]                      # bound the on-demand cost
        # Pre-warm the shared universe-score cache ONCE so the concurrent
        # analyzes below all hit it warm. Otherwise, on a cold container each
        # miss re-scores the whole ~3000-name universe in parallel (thundering
        # herd). Cheap no-op when already warm (keyed by the scan's generated_at).
        try:
            from sepa import rs_rank
            warm_universe = [r["symbol"] for r in (latest.get("all_results") or [])] or capped
            await asyncio.to_thread(rs_rank._universe_scores, warm_universe,
                                    cache_key=latest.get("generated_at"))
        except Exception as exc:
            log.debug("verdict pre-warm failed: %s", exc)
        rows = await asyncio.gather(*[
            asyncio.to_thread(_analyze_for_verdict, s, latest) for s in capped
        ])
        for s, row in zip(capped, rows):
            out[s] = slim_verdict(row)
        analyzed_n = len(capped)
        for s in misses[10:]:
            out[s] = None
    else:
        for s in misses:
            out[s] = None

    return JSONResponse(_clean_json_floats({
        "verdicts": out,
        "as_of": latest.get("generated_at"),
        "analyzed_misses": analyzed_n,
    }))


@app.get("/sepa/dual-momentum")
async def sepa_dual_momentum_get(
    top_n: int = Query(15, ge=1, le=50),
    lookback_days: int = Query(252, ge=21, le=504),
    min_rs_rank: int = Query(0, ge=0, le=99),
):
    """Antonacci's dual momentum ranking against the latest scan universe.

    Reuses the most recent /sepa/scan results — universe, names, RS rank — and
    recomputes 1/3/6/12-month returns from cached daily bars (no extra fetches).
    Run /sepa/scan first if you've never scanned.
    """
    result = await asyncio.to_thread(
        sepa_dual_momentum.compute, top_n, lookback_days, min_rs_rank
    )
    return JSONResponse(result)


@app.get("/sepa/pullback-ma")
async def sepa_pullback_ma_get(top_n: int = Query(20, ge=1, le=100)):
    """Minervini Stage-2 pullback-to-50-day-MA scanner.

    Serves the cron pre-warmed list (`sepa.cli pullback-scan`) when present;
    otherwise derives it on the fly from the latest /sepa/scan. Reuses the scan
    universe + cached daily bars — no extra provider calls. Book: Minervini,
    Trade Like a Stock Market Wizard, pp.72, 79, 237-238.
    """
    cached = sepa_pullback_ma.load_latest_pullback()
    if cached and not cached.get("error"):
        rows = cached.get("rows") or []
        cached = {**cached, "picks": rows[: top_n]}
        return JSONResponse(_scrub_nan(cached))
    result = await asyncio.to_thread(sepa_pullback_ma.compute, top_n)
    return JSONResponse(_scrub_nan(result))


@app.get("/sepa/money-movement")
async def sepa_money_movement_get(force: bool = Query(False, description="Bypass the 10-min cache")):
    """Money Movement — fund-centric 13F flows: for each giant, the stocks it's
    moving money into, grouped Hedge Funds / Institutional / Whales, each stock
    flagged when it also hits the SEPA or Pullback-to-MA list. Inverts the
    whales_cache; scanner.py untouched. See backend/sepa/money_movement.py."""
    from sepa import money_movement
    return JSONResponse(_scrub_nan(await asyncio.to_thread(money_movement.get_money_movement, force)))


@app.get("/sepa/cross-junctions")
async def sepa_cross_junctions_get(force: bool = Query(False, description="Bypass the 5-min cache")):
    """Cross Junctions — names where Pullback-to-MA, the SEPA qualifier list, AND
    a consistent SEPA rank all meet at once (S&P 500 first, Russell 1000 fallback
    on the pullback leg). Returns full candidate rows (so the cards keep all their
    chips) + a junction score. Derived from the latest scan + the rank
    leaderboard. See backend/sepa/cross_junctions.py."""
    from sepa import cross_junctions
    return JSONResponse(_scrub_nan(await asyncio.to_thread(cross_junctions.get_cross_junctions, force)))


@app.get("/sepa/confluence")
async def sepa_confluence_get(force: bool = Query(False, description="Bypass the 5-min cache")):
    """Top Confluence — the SEPA candidates that match the MOST of our screens at
    once (pullback, consistent rank, VCP, accumulation, whales, insider/13D,
    rating, political), ranked by weighted match score. Returns the top picks as
    full candidate rows + a matched-signal list. See backend/sepa/confluence.py."""
    from sepa import confluence
    return JSONResponse(_scrub_nan(await asyncio.to_thread(confluence.get_confluence, force)))


@app.get("/sepa/at-pivot")
async def sepa_at_pivot_get(force: bool = Query(False, description="Bypass the 2-min cache")):
    """At-the-pivot — SEPA candidates sitting AT or just under their buy point today
    (Stage 2, not extended, not climaxing), with a LIVE-price overlay flagging which
    are still at the pivot vs. already gapped over it. The low-risk Minervini entry
    is the breakout at the pivot (p.203), not chasing. See backend/sepa/at_pivot.py."""
    from sepa import at_pivot
    return JSONResponse(_scrub_nan(await asyncio.to_thread(at_pivot.get_at_pivot, force)))


@app.get("/sepa/analysis/{symbol}")
async def sepa_analysis_endpoint(
    symbol: str,
    refresh: bool = Query(False, description="Bypass the 60-min Mongo cache"),
):
    """Fidelity-style multi-panel stock analysis.

    Returns four panels: fundamental (S&P-style), technical sentiment
    (Trading-Central-style), ESG (MSCI-style), and analyst consensus
    (LSEG-StarMine-style). Cached 60 min in Mongo `stock_analysis_cache`;
    schema-versioned so deploys with new fields auto-invalidate. Pass
    `?refresh=true` to bust the cache manually.
    """
    return JSONResponse(
        await asyncio.to_thread(sepa_analysis_for, symbol.upper(), refresh)
    )


@app.get("/sepa/smartmoney/{symbol}")
async def sepa_smart_money_endpoint(symbol: str):
    """Smart Money tab data — analyst consensus + curated blogs + filtered Reddit.
    Cached 15 min in Mongo (smart_money_cache)."""
    return JSONResponse(await sepa_smart_money(symbol.upper()))


@app.get("/sepa/chatter/{symbol}/history")
async def sepa_chatter_history(
    symbol: str,
    days: int = Query(60, ge=7, le=120,
                      description="How many days of history to return"),
):
    """Historical chatter snapshots for one ticker.

    Returns the timeline of every chatter fetch we've stored for this
    symbol over the last `days` days, oldest first. Used by the
    ChatterMomentumDrillModal to render the trend sparkline + table
    showing how the momentum label was computed over time.

    Empty list is expected when:
      - the ticker has never been visited AND isn't in the daily
        prewarm top-20 (cron runs at 5:30 AM ET — see backend/crontab)
      - history is being collected forward from 2026-05-20; older data
        wasn't captured because the previous cache was upsert-only.
    """
    from sepa import forum_chatter
    rows = await asyncio.to_thread(forum_chatter.get_history, symbol, days)
    return JSONResponse({
        "symbol": symbol.upper().strip(),
        "days":   days,
        "rows":   rows,
        "count":  len(rows),
    })


@app.get("/sepa/chatter/{symbol}")
async def sepa_chatter_one(
    symbol: str,
    refresh: bool = Query(False, description="Bypass the 15-min Mongo cache"),
):
    """Forum chatter for one ticker.

    Aggregates four lanes — Reddit Thoughtful (SecurityAnalysis/ValueInvesting/
    investing/stocks/options), Reddit Momentum (wallstreetbets/StockMarket/
    pennystocks/Daytrading/swingtrading), StockTwits (Bullish/Bearish ratio),
    and Hacker News (last 30 days). Includes mention-velocity (this week vs
    last week) and a momentum label. Cached 15 min in Mongo
    (forum_chatter_cache); pass `?refresh=true` to bust.
    """
    sym = symbol.upper()
    name = None
    try:
        from sepa.company_names import name_for
        name = name_for(sym)
    except Exception:
        pass
    return JSONResponse(await sepa_chatter_for(sym, company_name=name, refresh=refresh))


@app.get("/sepa/chatter")
async def sepa_chatter_universe_get(
    top_n: int = Query(20, ge=5, le=100),
    max_fetch: int = Query(12, ge=0, le=30,
                            description="Max live fetches per call — caps Reddit-API burn"),
):
    """Universe-wide chatter ranking against the latest SEPA scan.

    Reads `forum_chatter_cache` for instant rows; cache-misses are fetched
    live up to `max_fetch` per call to stay under Reddit's free-tier rate
    limit. Run /sepa/scan first if you've never scanned.
    """
    latest = sepa_scanner.load_latest() or {}
    rows = latest.get("all_results") or []
    if not rows:
        return JSONResponse({
            "error": "no_scan",
            "message": "Run /sepa/scan first — chatter reuses the SEPA universe.",
            "rows": [],
            "n_total": 0, "n_cached": 0, "n_fetched": 0, "n_stale": 0,
        })

    # Take top_n by composite score (already the ranking the user trusts)
    top = rows[:top_n]
    symbols = [r.get("symbol") for r in top if r.get("symbol")]
    names = {r["symbol"]: r.get("name") for r in top if r.get("symbol") and r.get("name")}

    result = await sepa_chatter_universe(symbols, name_lookup=names, max_fetch=max_fetch)
    return JSONResponse(result)


@app.get("/sepa/chatter-in/{symbol}")
async def sepa_chatter_in_one(
    symbol: str,
    refresh: bool = Query(False, description="Bypass the 15-min Mongo cache"),
):
    """Indian forum chatter for one Nifty-50 ticker.

    Aggregates three lanes — Reddit India (IndianStockMarket / IndiaInvestments
    / NSEbets / StockMarketIndia / DalalStreetTalks), ValuePickr (Discourse
    forum search), and MoneyControl news. No StockTwits or Hacker News —
    those are US-centric. Cached 15 min in Mongo (india_chatter_cache);
    pass `?refresh=true` to bust.
    """
    return JSONResponse(await india_chatter_for(symbol.upper(), refresh=refresh))


@app.get("/sepa/chatter-in")
async def sepa_chatter_in_universe(
    max_fetch: int = Query(12, ge=0, le=30,
                            description="Max live fetches per call — caps Reddit + ValuePickr + MoneyControl burn"),
):
    """Universe-wide Indian chatter ranking against the Nifty 50.

    Reads `india_chatter_cache` for instant rows; cache-misses fetched live
    up to `max_fetch` per call. Universe is hardcoded — see india_universe.py.
    """
    result = await india_chatter_universe(max_fetch=max_fetch)
    return JSONResponse(result)


@app.get("/sepa/india-universe")
async def sepa_india_universe():
    """List the Nifty 50 universe — useful for client-side typeahead / picklists."""
    return JSONResponse({"symbols": india_universe.NIFTY_50})


@app.get("/sepa/pioneers")
async def sepa_pioneers_endpoint():
    """Pioneer breakthrough ranker — themed + auto-discovered tickers.

    Reads the latest SEPA scan, fetches per-ticker breakthrough news, scores
    each headline, and returns:

      - `themes` — curated breakthrough categories (AI infra, AI storage,
        SMR nuclear, quantum, GLP-1, etc.) with their constituent tickers
        ranked by pioneer_score
      - `discoveries` — off-theme tickers with unusually dense breakthrough
        news flow (catches "Seagate moments")
      - `score_index` — { symbol: { score, themes, news_count } } so the SEPA
        page can sort/filter by pioneer score

    News fetching is bounded-concurrent (8 in flight) and cached 30 min per
    ticker. First call: ~30-60s for ~100 tickers. Cached calls: <1s.
    """
    from sepa import pioneers
    latest = sepa_scanner.load_latest() or {}
    rows = latest.get("all_results") or []
    if not rows:
        return JSONResponse({
            "error": "no_scan",
            "message": "Run /sepa/scan first — pioneers reuses the SEPA universe.",
            "themes": [], "discoveries": [],
        })
    payload = await pioneers.pioneers_for_scan(rows)
    return JSONResponse(payload)


@app.post("/sepa/rescan/{symbol}")
async def sepa_rescan(symbol: str):
    """Force a fresh price pull + re-analyze a single ticker."""
    from sepa import prices, rs_rank, scanner as sc
    sym = symbol.upper()
    await asyncio.to_thread(prices.load_prices, sym, "2y", True)
    # Mini RS across universe to contextualize this symbol
    rs_map = await asyncio.to_thread(rs_rank.rs_ranks, [sym])
    # Pre-earnings blackout — same one-read calendar as the scan (2026-09-29).
    earnings_map = await asyncio.to_thread(sc._earnings_map)
    res = await asyncio.to_thread(sc._analyze_symbol, sym, rs_map,
                                  earnings_map=earnings_map)
    return JSONResponse(res or {"error": "no data"})


@app.post("/sepa/analyze/{symbol}")
async def sepa_analyze_one(symbol: str, with_catalyst: bool = Query(False)):
    """Run full SEPA analysis for a single ticker on demand.

    Unlike `/sepa/rescan` (which only re-analyzes universe members), this
    works for **any** valid ticker — even one not in the curated list. Pulls
    2y of prices fresh, computes RS rank against the latest scan's universe
    so the rank is contextualized, runs the full Trend Template / Stage /
    VCP / Power Play / fundamentals stack, and optionally enriches with
    catalyst + insider data.

    Also writes the analyzed record into the latest scan cache so subsequent
    `/sepa/candidate/{symbol}` calls return the fresh result.
    """
    from sepa import prices, rs_rank, scanner as sc, research as research_mod
    sym = symbol.upper()

    # Force a fresh price pull (might be a brand-new ticker we've never seen)
    await asyncio.to_thread(prices.load_prices, sym, "2y", True)

    # Build an RS context from the latest scan's universe so RS rank is
    # comparable to other candidates. If no scan has run, fall back to a
    # single-symbol "RS map" of {sym: 99} so the gate still passes.
    latest = sepa_scanner.load_latest() or {}
    universe_syms = [r["symbol"] for r in (latest.get("all_results") or [])] or [sym]
    if sym not in universe_syms:
        universe_syms.append(sym)
    rs_map = await asyncio.to_thread(rs_rank.rs_ranks, universe_syms)

    # Pre-earnings blackout — same one-read calendar as the scan. Without it the
    # Rescan button (this endpoint) wrote a blackout-free row back into the
    # latest scan and wiped the WAIT (2026-09-29, MU).
    earnings_map = await asyncio.to_thread(sc._earnings_map)
    res = await asyncio.to_thread(sc._analyze_symbol, sym, rs_map,
                                  require_liquidity=False, require_min_adr=0.0,
                                  earnings_map=earnings_map)
    if res is None:
        return JSONResponse(
            {"error": f"insufficient price history for {sym}"},
            status_code=404,
        )

    # Best-effort catalyst + insider + fundamentals enrichment
    if with_catalyst:
        try:
            res["catalyst"] = await sepa_catalyst_for(sym)
            # Single-symbol analyze path: attach the grounded catalyst summary.
            from sepa.catalyst import summarize_catalyst
            res["catalyst"]["summary"] = await asyncio.to_thread(summarize_catalyst, res["catalyst"])
        except Exception as exc:
            log.warning("catalyst enrichment failed for %s: %s", sym, exc)
        try:
            res["insider"] = await sepa_insider(sym)
        except Exception as exc:
            log.warning("insider enrichment failed for %s: %s", sym, exc)
        try:
            from sepa import canslim
            res["fundamentals"] = await asyncio.to_thread(canslim.fundamentals_for, sym)
        except Exception as exc:
            log.warning("fundamentals enrichment failed for %s: %s", sym, exc)

    # Minervini-buyable + Bonde-sales verdict (additive, DISPLAY-only). Computed
    # after the optional fundamentals enrich so the Bonde pillar is populated on
    # the +catalyst path; Minervini-only (sales pending) otherwise.
    try:
        from sepa import buyable_verdict
        res["buy_verdict"] = buyable_verdict.compute(res)
    except Exception as exc:
        log.warning("buy_verdict failed for %s: %s", sym, exc)

    # Persist the analyzed record alongside the latest scan so subsequent
    # /sepa/candidate/{symbol} calls find it. Also persist a research blob
    # so the next fast-scan picks it up automatically.
    try:
        latest = sepa_scanner.load_latest() or {"all_results": [], "candidates": []}
        all_res = [r for r in (latest.get("all_results") or []) if r["symbol"] != sym]
        all_res.append(res)
        latest["all_results"] = all_res
        if res.get("is_candidate"):
            cands = [r for r in (latest.get("candidates") or []) if r["symbol"] != sym]
            cands.append(res)
            latest["candidates"] = cands
        from pathlib import Path
        Path(sepa_scanner.LATEST_PATH).write_text(json.dumps(latest, default=str))
    except Exception as exc:
        log.warning("on-demand persist failed for %s: %s", sym, exc)

    try:
        await asyncio.to_thread(research_mod.compute_research, sym)
    except Exception as exc:
        log.warning("on-demand research compute failed for %s: %s", sym, exc)

    return JSONResponse(res)


@app.get("/sepa/watchlist")
async def sepa_watchlist_get():
    return JSONResponse(sepa_scanner.load_watchlist())


@app.post("/sepa/watchlist")
async def sepa_watchlist_add(symbol: str = Query(...),
                              entry: float = Query(...),
                              stop: float = Query(...),
                              shares: float = Query(0.0)):
    items = sepa_scanner.add_to_watchlist(symbol, entry, stop, shares)
    return JSONResponse(items)


@app.post("/sepa/notify/test")
async def sepa_notify_test():
    """Sends a test push to every subscribed device."""
    from sepa import notify
    ok = notify.send_alert(
        title="Pounce test ✓",
        body="Backend → push delivery is working.",
        url="/notifications", kind="generic",
    )
    return JSONResponse({"sent": ok})


# ---------------------------------------------------------------------------
# SEPA top picks — "what do I buy right now" shortlist for the portfolio page
# ---------------------------------------------------------------------------
@app.get("/sepa/top-picks")
async def sepa_top_picks(n: int = Query(3, ge=1, le=10)):
    """Top `n` actionable SEPA buys from the latest scan (reused cache, so it
    refreshes on every scan). Feeds the portfolio page's investment indicator."""
    from sepa import top_picks as _tp
    data = await asyncio.to_thread(_tp.top_picks, n)
    return JSONResponse(data)


@app.get("/sepa/company-names")
async def sepa_company_names():
    """The whole cached {SYMBOL: company name} map (≈6k names, warmed daily by
    sepa.warm_names). One fetch per FE session — powers the tiny company-name
    label under every clickable ticker app-wide (Ajay 2026-06-10)."""
    from sepa import company_names as _cn
    names = await asyncio.to_thread(_cn.all_names)
    return JSONResponse({"names": names, "n": len(names)})


@app.get("/sepa/earnings-map")
async def sepa_earnings_map():
    """Bulk {SYMBOL: {date, days_to, when}} for names with earnings inside
    30 days (Ajay 2026-06-11, after ATEX reported the evening he bought it).
    Powers the ER chips + the "hide earnings <=7d" filter."""
    from sepa import earnings_watch
    return JSONResponse(await asyncio.to_thread(earnings_watch.bulk_map))


@app.get("/sepa/earnings-upcoming")
async def sepa_earnings_upcoming(days: int = 14):
    """Names reporting in the next `days`, grouped by date, with SEPA context
    (Ajay 2026-06-11: "add upcoming post-earnings tabs by dates"). Powers the
    Upcoming tab in the Earnings Report Picks section."""
    from sepa import earnings_watch
    return JSONResponse(_scrub_nan(await asyncio.to_thread(earnings_watch.upcoming, days)))


@app.get("/sepa/earnings-picks")
async def sepa_earnings_picks():
    """Earnings-report picks: names whose last report was good AND the tape
    agreed (reaction +3%+ on 1.5x volume, still holding). The ATEX lesson's
    bull side (Ajay 2026-06-11) — surfaced on Portfolio/SEPA/Leaderboard/
    Scalping. Self-heals when stale."""
    from sepa import earnings_picks
    return JSONResponse(_scrub_nan(await asyncio.to_thread(earnings_picks.latest)))


@app.get("/sepa/racing")
async def sepa_racing(max_rows: int = Query(40, ge=1, le=100)):
    """Racing to R1/R2 — qualifier names that broke their PIVOT and sit
    between pivot and R2 (Ajay 2026-06-12). R ladder reuses the position_lens
    convention (risk = pivot - stop; R1 = pivot + risk; R2 = pivot + 2*risk);
    `in_buy_range` mirrors scanner.BUYABLE_MAX_EXT_PCT. Display-only — feeds
    no score, Auto-Pilot does not trade off it. 60s in-process cache."""
    from sepa import racing
    return JSONResponse(_scrub_nan(await asyncio.to_thread(racing.get_board, max_rows)))


@app.get("/sepa/breakout-leaders")
async def sepa_breakout_leaders(top: int = Query(30, ge=1, le=100)):
    """How OFTEN each name actually breaks out — top names by count of distinct
    volume-confirmed breakouts over the trailing ~year (book p.203). Display-only,
    feeds no score. Powers the Leaderboard 'Breakout leaders' board."""
    from sepa import breakout
    return JSONResponse(_scrub_nan(await asyncio.to_thread(breakout.leaders, top)))


@app.get("/sepa/breakout-board")
async def sepa_breakout_board(top: int = Query(250, ge=1, le=500),
                              min_count: int = Query(1, ge=0, le=50),
                              stages: bool = Query(False,
                                  description="apply the stage gate: S2 only, "
                                              "plus an explosive grower at S1/S3. "
                                              "OFF by default since 2026-09-12 "
                                              "(\"May show any stage\")"),
                              sort: str = Query("qoq",
                                  pattern="^(qoq|recent)$",
                                  description="qoq = income + growth, quarter "
                                              "over quarter (default); "
                                              "recent = most recent breakout")):
    """Dedicated /breakouts page feed (Ajay 2026-06-16): every name that has
    broken out, each carrying the Minervini+Bonde buy_verdict + RS/stage/
    day-change context plus a summary of the pass/fail mix. Display-only —
    feeds no score.

    Ranked by INCOME + GROWTH, QUARTER OVER QUARTER since 2026-09-12 ("May show
    any stage but prioritize income and growth only quarter over quarter").
    Sequential Q0-vs-Q1 revenue and EPS, blended by percentile so one +5,000%
    print cannot own rank 1, with names that actually earned money last quarter
    ranking as a block above names that did not. `sort=recent` restores the
    recency order from earlier the same day. Both the ranking and the
    fundamentals it reads are computed BEFORE the top-N cut — ranking after a
    cut reorders a list that already discarded the answer.

    `stages` keeps stage 2 plus an explosive grower at stage 1 or 3, stage 4
    never excepted. It is OFF by default since he asked for any stage to show;
    `stages=true` restores it and `n_stage_dropped` says what it removed.

    `qoq_scored` / `qoq_income` / `qoq_growth` report how much of the ranking
    could actually be answered — a board ordered by income where most names
    have no income must say so."""
    from sepa import breakout
    return JSONResponse(_scrub_nan(
        await asyncio.to_thread(breakout.board, top, min_count, stages, sort)))


@app.get("/sepa/breakout-breadth")
async def sepa_breakout_breadth(days: int = Query(30, ge=5, le=60)):
    """Breakout breadth — daily count of volume-confirmed breakouts + the
    graded follow-through/failure record and the book's exposure read
    (TLSW p.164/p.303/p.307; TTLAC §5-§7). EXPOSURE GUIDANCE ONLY — never an
    entry gate (TLSW p.165), never consumed by the scanner / auto-entry /
    Market Gauge score. Powers the Breakouts page breadth strip."""
    from sepa import breakout_breadth
    return JSONResponse(_scrub_nan(await asyncio.to_thread(breakout_breadth.summary, days)))


@app.get("/sepa/breakout-audit")
async def sepa_breakout_audit(email: str = Depends(current_user_email)):
    """Integrity tripwire — independently re-derive 'broke out today' from raw
    bars (book p.203) for every scanned name and compare to the persisted flag,
    returning any false-positive / false-negative discrepancies. Owner-only: it
    loads the whole universe's prices. Also runs daily post-close via cron."""
    import auth
    if email not in getattr(auth, "HOUSE_OWNER_EMAILS", set()):
        return JSONResponse({"error": "owner only"}, status_code=403)
    from sepa import breakout_audit
    return JSONResponse(_scrub_nan(await asyncio.to_thread(breakout_audit.audit_latest)))


@app.get("/sepa/breakout/{symbol}")
async def sepa_breakout_symbol(symbol: str):
    """Per-symbol breakout read (count + ACTUAL last/avg volume) — used by the
    Portfolio holding chip, since a held name isn't always in the latest scan."""
    from sepa import breakout
    return JSONResponse(_scrub_nan(await asyncio.to_thread(breakout.for_symbol, symbol)))


@app.get("/sepa/breakout/{symbol}/history")
async def sepa_breakout_history(symbol: str):
    """Per-symbol breakout HISTORY — trailing-year close/volume series + the
    breakout markers (where each volume-confirmed breakout fired). Powers the
    BreakoutHistoryModal opened from the 🚀 chip."""
    from sepa import breakout
    return JSONResponse(_scrub_nan(await asyncio.to_thread(breakout.history_for_symbol, symbol)))


@app.get("/sepa/volume-movers")
async def sepa_volume_movers(
    top: int = Query(25, ge=1, le=100),
    sort: str = Query("volume", description="volume | rvol | dollar_vol | change"),
):
    """The day's biggest-volume names with price change, RELATIVE volume, dollar
    volume, total shares (float) and TURNOVER % (vol ÷ float = how much of the
    supply traded). Powers the Volume Movers board on the Leaderboard."""
    from sepa import volume_movers
    return JSONResponse(_scrub_nan(await asyncio.to_thread(volume_movers.movers, top, sort)))


@app.get("/sepa/shares/{symbol}")
async def sepa_shares(symbol: str):
    """Total shares of a company — shares outstanding / float / market cap
    (yfinance, cached weekly). Powers the float·turnover chip on SEPA cards.
    Returns {ok, symbol, shares_outstanding, float_shares, market_cap}."""
    from sepa import volume_movers
    sh = await asyncio.to_thread(volume_movers.shares_for, symbol)
    out = {"ok": bool(sh), "symbol": (symbol or "").upper().strip(), **(sh or {})}
    return JSONResponse(_scrub_nan(out))


@app.get("/sepa/analyst-map")
async def sepa_analyst_map(symbols: str = Query(..., description="comma-separated tickers, max 100")):
    """Bulk per-symbol analyst read {SYM: {verdict, implied_upside_pct, ...}}
    from the analyst_pulse cache (TLSW p.124-125 estimate revisions; p.89
    trap gating for non-Stage-2 names; targets are data, not methodology —
    Ch.4 p.41/p.44). Display + tracking only — never feeds the score."""
    from sepa import analyst_pulse
    syms = [s.strip().upper() for s in (symbols or "").split(",") if s.strip()][:100]
    return JSONResponse(_scrub_nan(await asyncio.to_thread(analyst_pulse.get_map, syms)))


@app.get("/sepa/analyst/{symbol}")
async def sepa_analyst_detail(symbol: str):
    """Full analyst-pulse doc + book read + last-report surprise join (from
    the earnings_calendar cache) for the drill modal. Stale (>18h) kicks a
    background refresh and returns cached data immediately."""
    from sepa import analyst_pulse
    return JSONResponse(_scrub_nan(await asyncio.to_thread(analyst_pulse.get_detail, symbol)))


@app.get("/sepa/analyze-chart/{symbol}")
async def sepa_analyze_chart(symbol: str):
    """On-demand AI chart analysis (Ajay 2026-06-11): Claude Sonnet
    synthesizes OUR system's facts — pattern verdict, scan row, live Massive
    price, market gauge — into a buyable-signal verdict (BUY_NOW /
    BUY_ON_CLOSE_CONFIRM / WAIT / PASS). Facts ship alongside so the verdict
    is checkable. Cached 10 min per symbol+price; owner-pressed button only."""
    from sepa import chart_analysis
    return JSONResponse(_scrub_nan(await asyncio.to_thread(chart_analysis.analyze, symbol)))


@app.get("/sepa/leaderboard")
async def sepa_leaderboard(n: int = Query(12, ge=1, le=30),
                           days: int = Query(14, ge=1, le=45)):
    """Day-level rank leaderboard / honourable mentions — names that have scored
    high across the lookback window (with rank volatility + 'primed' flags), for
    the portfolio page. Built from scan history."""
    from sepa import leaderboard as _lb
    data = await asyncio.to_thread(_lb.leaderboard, n, days)
    return JSONResponse(data)


@app.get("/sepa/top-picks/tracker")
async def sepa_top_picks_tracker(n: int = Query(5, ge=1, le=12),
                                 days: int = Query(14, ge=1, le=45),
                                 granularity: str = Query("daily")):
    """How the Top-Picks set has churned over time — streak / first-seen / score
    trend for the current picks, plus per-scan (or per-day) entered/dropped.
    Reconstructed from scan history (same data as the leaderboard); feeds the
    Leaderboard page's Top-Picks tracker tabs."""
    from sepa import top_picks_history as _tph
    data = await asyncio.to_thread(_tph.top_picks_tracker, n, days, granularity)
    return JSONResponse(data)


@app.get("/sepa/rank-history/{symbol}")
async def sepa_rank_history(symbol: str,
                            days: int = Query(30, ge=1, le=45),
                            granularity: str = Query("daily")):
    """Per-symbol rank trajectory (+ score, price, events) for the detail page's
    'Ranking' tab. Derived from scan history; rank = #qualifiers scoring higher +1."""
    from sepa import rank_history as _rh
    data = await asyncio.to_thread(_rh.rank_history, symbol, days, granularity)
    return JSONResponse(data)


@app.get("/sepa/rank-history-batch")
async def sepa_rank_history_batch(symbols: str = Query(..., description="comma-separated tickers"),
                                  days: int = Query(30, ge=1, le=45),
                                  granularity: str = Query("daily")):
    """Rank trajectories for several symbols on one shared date axis — feeds the
    multi-stock rank-compare chart on the portfolio page."""
    from sepa import rank_history as _rh
    syms = [s for s in (symbols or "").split(",") if s.strip()]
    data = await asyncio.to_thread(_rh.rank_history_batch, syms, days, granularity)
    return JSONResponse(data)


# ---------------------------------------------------------------------------
# Research — bullish vs bearish pattern mining (the /research page)
# ---------------------------------------------------------------------------
@app.get("/research/patterns")
async def research_patterns():
    """Mine which app signals separate winners from losers. Cohorts are defined
    by trailing 3-month return (computed from price_cache); each pattern's
    prevalence is measured in the bullish vs bearish cohort. Live + fast. The
    slow insider thesis (live EDGAR) is served from its 24h Mongo cache."""
    from sepa import pattern_research as pr
    from sepa import prices as _prices

    def _run():
        latest = sepa_scanner.load_latest() or {}
        records = latest.get("all_results") or latest.get("candidates") or []
        out = pr.get_research(records, _prices.load_prices)
        out["scan_generated_at"] = latest.get("generated_at")
        out["universe_size"] = latest.get("universe_size")
        return out

    return JSONResponse(await asyncio.to_thread(_run))


@app.get("/pankaj/picks")
async def pankaj_picks_endpoint():
    """Pankaj's curated picks (VG / OKE / MRVL …) surfaced WITH the app's own SEPA
    indicators + a live price + where price sits vs each of his levels. These are
    Pankaj's discretionary calls, shown for context — not advice from the app."""
    from sepa import pankaj_picks as pk
    from sepa import prices as _prices

    def _run():
        picks = pk.load_picks()
        latest = sepa_scanner.load_latest() or {}
        by_sym = {r.get("symbol"): r for r in (latest.get("all_results") or []) if r.get("symbol")}
        syms = [p["symbol"] for p in picks]

        live: dict = {}
        try:
            live = _prices.bulk_live_prices(syms) or {}
        except Exception:
            live = {}

        out = []
        for p in picks:
            sym = p["symbol"]
            row = by_sym.get(sym) or {}
            lv = live.get(sym) or {}
            price = lv.get("price") or lv.get("last_trade_price")
            if price is None:
                try:
                    price = _prices.last_trade_price(sym)
                except Exception:
                    price = None
            if price is None:
                price = row.get("last_close")

            if row:
                stage = row.get("stage") or {}
                trend = row.get("trend") or {}
                es = row.get("entry_setup") or {}
                indicators = {
                    "in_scan": True,
                    "score": row.get("score"),
                    "rating": row.get("rating"),
                    "rs_rank": row.get("rs_rank"),
                    "stage": stage.get("label") if isinstance(stage, dict) else stage,
                    "trend_pass_all": trend.get("pass_all"),
                    "trend_passed": trend.get("passed"),
                    "pivot": es.get("pivot"),
                    "is_candidate": row.get("is_candidate"),
                    "is_buyable": row.get("is_buyable"),
                    "day_change_pct": lv.get("change_pct") if lv.get("change_pct") is not None else row.get("day_change_pct"),
                }
            else:
                indicators = {
                    "in_scan": False,
                    "day_change_pct": lv.get("change_pct"),
                }

            setups = [{**s, "status": pk.setup_status(s, price)} for s in p.get("setups", [])]

            out.append({
                "symbol": sym,
                "name": p.get("name") or row.get("name"),
                "analyst": p.get("analyst"),
                "updated": p.get("updated"),
                "horizon": p.get("horizon"),
                "thesis": p.get("thesis"),
                "price": round(price, 2) if isinstance(price, (int, float)) else None,
                "indicators": indicators,
                "setups": setups,
            })

        return {
            "ok": True,
            "analyst": pk.ANALYST,
            "generated_at": int(time.time()),
            "scan_generated_at": latest.get("generated_at"),
            "picks": out,
            "disclaimer": "Pankaj's discretionary calls, shown alongside the app's own "
                          "indicators for context. Not financial advice.",
        }

    return JSONResponse(await asyncio.to_thread(_run))


@app.post("/research/insider-refresh")
async def research_insider_refresh(email: str = Depends(current_user_email)):
    """Recompute the insider thesis (live EDGAR, slow) and cache it. Owner-only —
    it makes dozens of SEC calls. Also runs nightly via cron."""
    import auth
    if email not in getattr(auth, "HOUSE_OWNER_EMAILS", set()):
        return JSONResponse({"error": "owner only"}, status_code=403)
    from sepa import pattern_research as pr
    from sepa import prices as _prices
    latest = sepa_scanner.load_latest() or {}
    records = latest.get("all_results") or latest.get("candidates") or []
    thesis = await pr.refresh_insider_thesis(records, _prices.load_prices, per_cohort=12)
    return JSONResponse({"ok": thesis.get("ok", False), "thesis": thesis})


# ---------------------------------------------------------------------------
# On-demand price alerts
# ---------------------------------------------------------------------------
@app.post("/sepa/alerts/price")
async def sepa_alerts_price_create(symbol: str = Query(...),
                                   kind: str = Query(...),
                                   level: float = Query(...),
                                   channels: Optional[str] = Query("push,browser"),
                                   note: Optional[str] = Query(None),
                                   email: str = Depends(current_user_email)):
    """Create an on-demand price alert.

    Runs in a thread because ``price_alerts.create`` does TWO sync calls
    that would otherwise park the event loop:
      • ``requests.get`` to Massive for the live last-trade price (up to 5s).
      • ``pymongo.insert_one`` for the alert document (~100ms but blocking).
    Without ``to_thread`` here, clicking three preset buttons in a row
    serializes every other in-flight request behind them — exactly the
    "pending" stack visible in the network tab.
    """
    from sepa import price_alerts
    chan_list = [c.strip() for c in (channels or "").split(",") if c.strip()]
    try:
        doc = await asyncio.to_thread(
            price_alerts.create, symbol, kind, level, chan_list, note, email,
        )
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    if doc is None:
        return JSONResponse({"error": "mongo unavailable"}, status_code=503)
    return JSONResponse(doc)


@app.get("/sepa/alerts/price")
async def sepa_alerts_price_list():
    """List active price alerts. ``list_active`` is sync pymongo —
    push to threadpool so the GET doesn't park the loop while Mongo
    serializes the query."""
    from sepa import price_alerts
    rows = await asyncio.to_thread(price_alerts.list_active)
    return JSONResponse(rows)


@app.delete("/sepa/alerts/price/{alert_id}")
async def sepa_alerts_price_delete(alert_id: str):
    from sepa import price_alerts
    deleted = await asyncio.to_thread(price_alerts.delete, alert_id)
    return JSONResponse({"deleted": deleted})


@app.get("/sepa/alerts/recent")
async def sepa_alerts_recent(since: int = Query(0)):
    """Recent fires feed. Now mostly redundant with the SSE
    ``alert.fired`` push — this endpoint stays as a 5-min safety-net
    backfill. Threaded so the safety-net call can't block the loop."""
    from sepa import price_alerts
    fires = await asyncio.to_thread(price_alerts.recent_fires, since)
    return JSONResponse({"fires": fires})


@app.delete("/sepa/watchlist/{symbol}")
async def sepa_watchlist_remove(symbol: str):
    items = sepa_scanner.remove_from_watchlist(symbol)
    return JSONResponse(items)


@app.get("/sepa/history/runs")
async def sepa_history_runs(limit: int = Query(30, ge=1, le=200)):
    """List of recent scan runs (date, market regime, candidate count)."""
    from sepa import history
    return JSONResponse(_scrub_nan({"runs": history.get_recent_runs(limit)}))


@app.get("/sepa/history/diff")
async def sepa_history_diff(from_date: str = Query(..., alias="from"),
                             to_date: str = Query(..., alias="to")):
    """Symbols entered/exited the candidate list and score deltas between two dates."""
    from sepa import history
    return JSONResponse(_scrub_nan(history.diff_dates(from_date, to_date)))


@app.get("/sepa/history/date/{date_et}")
async def sepa_history_by_date(date_et: str):
    """Full scan as it stood on the given Eastern date (YYYY-MM-DD)."""
    from sepa import history
    run = history.get_scan_by_date(date_et)
    if not run:
        raise HTTPException(404, f"no scan stored for {date_et}")
    # Scrub NaN/Inf — strict JSON encoder rejects them. Persisted scans
    # from before the 2026-05-28 fix may have NaN values in dual_momentum
    # / volume / etc. fields. Browser sees a 500 otherwise.
    return JSONResponse(_scrub_nan(run))


@app.get("/sepa/history/{symbol}")
async def sepa_history_symbol(symbol: str, days: int = Query(30, ge=1, le=365)):
    """Trajectory of one ticker — score, RS, stage, setup over the last N days."""
    from sepa import history
    return JSONResponse(_scrub_nan({
        "symbol":    symbol.upper(),
        "days":      days,
        "snapshots": history.get_symbol_history(symbol, days),
    }))


@app.get("/sepa/price-bars/{symbol}")
async def sepa_price_bars(symbol: str, days: int = Query(250, ge=20, le=1500)):
    """Daily OHLCV candles from the price cache, for the native (live) chart.
    Lightweight-Charts daily series take a 'YYYY-MM-DD' time. The current day's
    candle ticks live on the client from the SSE last price."""
    from sepa import prices as _prices

    def _run():
        df = _prices.load_prices(symbol.upper())
        if df is None or df.empty:
            return {"symbol": symbol.upper(), "bars": []}
        tail = df.tail(days)
        bars = []
        for ts, row in tail.iterrows():
            try:
                bars.append({
                    "time":   ts.strftime("%Y-%m-%d"),
                    "open":   round(float(row["open"]), 4),
                    "high":   round(float(row["high"]), 4),
                    "low":    round(float(row["low"]), 4),
                    "close":  round(float(row["close"]), 4),
                    "volume": float(row["volume"]),
                })
            except Exception:
                continue
        return {"symbol": symbol.upper(), "bars": bars}

    return JSONResponse(await asyncio.to_thread(_run))


# ============================================================================
# TradingView Charting Library — UDF datafeed (backs the licensed library so it
# can carry custom CANSLIM studies). Sourced from our price cache. See
# docs/tradingview_charting_library.md and backend/tv_datafeed.py.
# ============================================================================
@app.get("/tv/udf/config")
async def tv_udf_config():
    import tv_datafeed
    return JSONResponse(tv_datafeed.udf_config())


@app.get("/tv/udf/time")
async def tv_udf_time():
    import tv_datafeed
    return PlainTextResponse(str(tv_datafeed.server_time()))


@app.get("/tv/udf/symbols")
async def tv_udf_symbols(symbol: str):
    import tv_datafeed
    return JSONResponse(tv_datafeed.resolve_symbol(symbol))


@app.get("/tv/udf/search")
async def tv_udf_search(query: str = "", limit: int = Query(30, ge=1, le=50),
                        type: str = "", exchange: str = ""):
    import tv_datafeed
    from sepa import scanner
    latest = scanner.load_latest() or {}
    universe = [r.get("symbol") for r in (latest.get("all_results") or []) if r.get("symbol")]
    return JSONResponse(await asyncio.to_thread(tv_datafeed.search_symbols, query, universe, limit=limit))


@app.get("/tv/udf/history")
async def tv_udf_history(symbol: str, resolution: str = "1D",
                         from_: int = Query(None, alias="from"),
                         to: int = Query(None),
                         countback: int = Query(None)):
    import tv_datafeed
    out = await asyncio.to_thread(tv_datafeed.history, symbol, resolution, from_, to, countback)
    return JSONResponse(out)


# ============================================================================
# Learning / calibration endpoints
# ============================================================================
@app.get("/learning/headline")
async def learning_headline():
    """Single-number summary: out of every signal we've graded, what % hit?
    Returns hit rate over the 7d / 30d / all-time windows."""
    from learning.observations import _get_db
    db = _get_db()
    if db is None:
        return JSONResponse({"ok": False, "reason": "db unavailable"})
    rows = list(db.signal_calibration.find(
        {"source": "ALL"},
        projection={"_id": 0},
    ))
    by_window = {r["window_days"]: r for r in rows}
    return JSONResponse({"ok": True, "by_window": by_window})


@app.get("/learning/scoreboard")
async def learning_scoreboard(window: int = Query(30, ge=1, le=365)):
    """Per-source accuracy table for the chosen rolling window."""
    from learning.observations import _get_db
    db = _get_db()
    if db is None:
        return JSONResponse({"ok": False, "reason": "db unavailable"})
    rows = list(db.signal_calibration.find(
        {"window_days": window},
        projection={"_id": 0},
    ))
    rows.sort(key=lambda r: -(r.get("hit_rate") or 0))
    return JSONResponse({"window_days": window, "rows": rows})


@app.get("/learning/history")
async def learning_history(source: str = Query("ALL"),
                           window: int = Query(30, ge=1, le=365),
                           days: int = Query(60, ge=1, le=365)):
    """Daily accuracy timeline — for the line chart on the Track page."""
    from learning.observations import _get_db
    from datetime import datetime, timezone, timedelta
    db = _get_db()
    if db is None:
        return JSONResponse({"ok": False, "reason": "db unavailable"})
    cutoff = (datetime.now(tz=timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    rows = list(db.signal_calibration_history.find(
        {"source": source, "window_days": window, "date_et": {"$gte": cutoff}},
        projection={"_id": 0},
    ).sort("date_et", 1))
    return JSONResponse({"source": source, "window_days": window, "rows": rows})


@app.get("/learning/recent")
async def learning_recent(status: str = Query("miss"),
                          source: str = Query(None),
                          ticker: str = Query(None),
                          enrich: bool = Query(True),
                          limit: int = Query(20, ge=1, le=500)):
    """Recent observations matching status/source/ticker.

    When ``enrich=True`` (default), each row is augmented with the matching
    candidate_snapshot context (score, RS, stage, gates, market regime) plus
    a synthesized ``reason`` narrative — used by the accordion drill-in.
    """
    from learning.observations import _get_db
    from learning.reasons import enrich_many
    db = _get_db()
    if db is None:
        return JSONResponse({"ok": False, "reason": "db unavailable"})
    q: dict = {}
    if status and status != "all":
        q["status"] = status
    else:
        q["status"] = {"$in": ["hit", "miss", "partial"]}
    if source:
        q["source"] = source
    if ticker:
        q["ticker"] = ticker.upper()
    rows = list(db.signal_observations.find(
        q, projection={"_id": 0},
    ).sort("resolved_at", -1).limit(limit))
    if enrich:
        rows = enrich_many(rows)
    return JSONResponse({"rows": rows})


@app.get("/learning/top_winners")
async def learning_top_winners(limit: int = Query(10, ge=1, le=100),
                               days: int = Query(30, ge=1, le=365)):
    """Tickers with the most hits in the window — highlights setups that worked."""
    from learning.observations import _get_db
    from datetime import datetime, timezone, timedelta
    db = _get_db()
    if db is None:
        return JSONResponse({"ok": False, "reason": "db unavailable"})
    cutoff = int((datetime.now(tz=timezone.utc) - timedelta(days=days)).timestamp())
    pipeline = [
        {"$match": {"status": "hit", "ts": {"$gte": cutoff}}},
        {"$group": {
            "_id": "$ticker",
            "hits": {"$sum": 1},
            "avg_pct": {"$avg": "$actual_pct"},
            "best_pct": {"$max": "$actual_pct"},
            "sources": {"$addToSet": "$source"},
            "last_date": {"$max": "$date_et"},
        }},
        {"$sort": {"hits": -1, "avg_pct": -1}},
        {"$limit": limit},
    ]
    rows = [{**r, "ticker": r.pop("_id")} for r in db.signal_observations.aggregate(pipeline)]

    # Attach the most recent observed actual_price per ticker (cheap lookup,
    # avoids hammering yfinance for every winner). Falls back to None if the
    # ticker hasn't been graded since baseline.
    for r in rows:
        latest = db.signal_observations.find_one(
            {"ticker": r["ticker"], "actual_price": {"$ne": None}},
            sort=[("ts", -1)],
            projection={"actual_price": 1, "ts": 1, "date_et": 1},
        )
        r["last_price"] = latest.get("actual_price") if latest else None
        r["last_price_date"] = latest.get("date_et") if latest else None
    return JSONResponse({"rows": rows, "days": days})


@app.get("/learning/market_history")
async def learning_market_history(days: int = Query(60, ge=1, le=365),
                                  symbol: str = Query("SPY")):
    """SPY (or specified) daily %-change over the same date range as the
    accuracy timeline — used to plot 'our predictions vs the market'."""
    import yfinance as yf
    from datetime import datetime, timezone, timedelta
    end = datetime.now(tz=timezone.utc)
    start = end - timedelta(days=days + 5)
    try:
        t = symbols.yf_ticker(symbol)
        hist = t.history(start=start.strftime("%Y-%m-%d"),
                         end=end.strftime("%Y-%m-%d"),
                         auto_adjust=False)
        if hist.empty:
            return JSONResponse({"rows": [], "symbol": symbol})
        closes = hist["Close"].astype(float).tolist()
        idx = [d.strftime("%Y-%m-%d") if hasattr(d, "strftime") else str(d)[:10]
               for d in hist.index]
        rows = []
        for i, d in enumerate(idx):
            close = closes[i]
            prev = closes[i - 1] if i > 0 else closes[i]
            day_pct = (close - prev) / prev * 100.0 if prev else 0.0
            cum_pct = (close - closes[0]) / closes[0] * 100.0 if closes[0] else 0.0
            rows.append({
                "date_et": d,
                "close": round(close, 2),
                "day_pct": round(day_pct, 3),
                "cum_pct": round(cum_pct, 3),
            })
        return JSONResponse({"symbol": symbol, "days": days, "rows": rows})
    except Exception as exc:
        return JSONResponse({"ok": False, "reason": str(exc), "rows": []})


@app.get("/learning/insights")
async def learning_insights(window: int = Query(30, ge=1, le=365)):
    """Extract actionable learnings from the observation data.

    Computes patterns like:
      - tier hit-rate spread (BUY vs WATCH)
      - RS bucket performance (high RS vs low RS)
      - score bucket performance (high score vs low score)
      - market-context correlation (uptrend days vs caution days)
      - hot streaks (tickers with N consecutive hits)
    """
    from learning.observations import _get_db
    from datetime import datetime, timezone, timedelta
    from collections import defaultdict

    db = _get_db()
    if db is None:
        return JSONResponse({"ok": False, "reason": "db unavailable"})

    cutoff = int((datetime.now(tz=timezone.utc) - timedelta(days=window)).timestamp())

    # Pull all graded observations in window — small enough to process in Python
    rows = list(db.signal_observations.find(
        {"status": {"$in": ["hit", "miss", "partial"]}, "ts": {"$gte": cutoff}},
        projection={"_id": 0, "source": 1, "ticker": 1, "ts": 1, "date_et": 1,
                     "status": 1, "actual_pct": 1, "score": 1},
    ))

    def _bucket_stats(items):
        n = len(items)
        if n == 0:
            return None
        h = sum(1 for r in items if r["status"] == "hit")
        return {"n": n, "hits": h, "hit_rate": round(h / n, 3)}

    insights: list[dict] = []

    # Tier comparison (BUY vs WATCH within sepa_tier_*)
    by_tier: dict[str, list] = defaultdict(list)
    for r in rows:
        src = r.get("source") or ""
        if src.startswith("sepa_tier_"):
            tier = src.replace("sepa_tier_", "")
            by_tier[tier].append(r)
    if "BUY" in by_tier and "WATCH" in by_tier:
        b = _bucket_stats(by_tier["BUY"])
        w = _bucket_stats(by_tier["WATCH"])
        if b and w:
            spread = round((b["hit_rate"] - w["hit_rate"]) * 100, 1)
            insights.append({
                "kind": "tier_spread",
                "title": f"BUY tier outperforms WATCH by {spread:+.1f}pp",
                "detail": (f"BUY: {b['hit_rate']*100:.1f}% ({b['n']} obs) vs "
                           f"WATCH: {w['hit_rate']*100:.1f}% ({w['n']} obs). "
                           f"Higher conviction is paying off — keep the score floor on."),
                "tone": "good" if spread > 3 else "neutral",
            })

    # Score buckets — augment rows with score from candidate_snapshots if missing
    # (the backfilled obs have score directly on them; live ones may not)
    # We'll only use the rows where score is present.
    rows_with_score = [r for r in rows if r.get("score") is not None]
    if not rows_with_score:
        # Try joining from candidate_snapshots
        for r in rows:
            snap = db.candidate_snapshots.find_one(
                {"symbol": r["ticker"], "date_et": r["date_et"]},
                sort=[("generated_at", -1)],
                projection={"score": 1},
            )
            if snap and snap.get("score") is not None:
                r["score"] = snap["score"]
                rows_with_score.append(r)

    if rows_with_score:
        high = [r for r in rows_with_score if (r.get("score") or 0) >= 75]
        low = [r for r in rows_with_score if (r.get("score") or 0) < 65]
        h_stats = _bucket_stats(high)
        l_stats = _bucket_stats(low)
        if h_stats and l_stats and h_stats["n"] >= 5 and l_stats["n"] >= 5:
            spread = round((h_stats["hit_rate"] - l_stats["hit_rate"]) * 100, 1)
            insights.append({
                "kind": "score_spread",
                "title": f"High-score (≥75) hits {spread:+.1f}pp better than low-score (<65)",
                "detail": (f"High-score: {h_stats['hit_rate']*100:.1f}% ({h_stats['n']} obs) vs "
                           f"low-score: {l_stats['hit_rate']*100:.1f}% ({l_stats['n']} obs). "
                           f"Score >75 is where edge starts."),
                "tone": "good" if spread > 5 else "neutral" if spread > 0 else "bad",
            })

    # Hot streaks — tickers with 3+ consecutive hits
    by_ticker_dates: dict[str, list] = defaultdict(list)
    for r in rows:
        if r.get("status") in ("hit", "miss", "partial"):
            by_ticker_dates[r["ticker"]].append((r["date_et"], r["status"]))
    streaks = []
    for ticker, items in by_ticker_dates.items():
        items.sort()
        cur = 0
        best = 0
        for _, st in items:
            if st == "hit":
                cur += 1
                best = max(best, cur)
            else:
                cur = 0
        if best >= 3:
            streaks.append((ticker, best))
    if streaks:
        streaks.sort(key=lambda x: -x[1])
        top = streaks[:5]
        names = ", ".join(f"{t} ({n}×)" for t, n in top)
        insights.append({
            "kind": "hot_streaks",
            "title": f"Hot streaks — {len(streaks)} ticker(s) with 3+ consecutive hits",
            "detail": (f"Multi-hit names: {names}. "
                       f"Theme momentum is real — when one of these fires, watch the rest."),
            "tone": "good",
        })

    # Win/loss skew — average gain on hits vs average loss on misses
    hit_pcts = [r.get("actual_pct") or 0 for r in rows if r.get("status") == "hit"]
    miss_pcts = [r.get("actual_pct") or 0 for r in rows if r.get("status") == "miss"]
    if hit_pcts and miss_pcts:
        avg_win = sum(hit_pcts) / len(hit_pcts)
        avg_loss = sum(miss_pcts) / len(miss_pcts)
        ratio = abs(avg_win / avg_loss) if avg_loss != 0 else None
        title = f"Avg win {avg_win:+.2f}% vs avg loss {avg_loss:+.2f}%"
        if ratio:
            title += f" — payoff ratio {ratio:.2f}×"
        tone = "good" if ratio and ratio > 1.0 else "neutral"
        insights.append({
            "kind": "skew",
            "title": title,
            "detail": (f"Even at sub-50% hit rate, a payoff ratio above 1.0× means "
                       f"the wins more than offset losses. Yours is "
                       f"{'above' if ratio and ratio > 1 else 'around or below'} parity."),
            "tone": tone,
        })

    # Headline: total
    n = len(rows)
    h = sum(1 for r in rows if r["status"] == "hit")
    p = sum(1 for r in rows if r["status"] == "partial")
    return JSONResponse({
        "window_days": window,
        "total_n": n,
        "total_hits": h,
        "total_partials": p,
        "insights": insights,
    })


# ============================================================================
# Company info — cached yfinance summary per ticker (longBusinessSummary etc.)
# ============================================================================
@app.get("/company/{symbol}")
async def company_info(symbol: str, force: bool = Query(False)):
    """Return cached company info: summary, sector, industry, website,
    employees, CEO, etc. yfinance once → 30-day Mongo cache."""
    from companies import store as companies_store
    info = companies_store.get(symbol, force=force)
    # Strip Mongo's _id and any other internal fields before returning
    if "_id" in info:
        info.pop("_id", None)
    return JSONResponse(info)


# ============================================================================
# Ravi's Strategy — high-beta + trend screen (a friend's ToS study, ported).
# NOT Minervini — beta(lookback, vs SPY) >= min_beta AND close > SMA(trend).
# ============================================================================
@app.get("/ravi/scan")
async def ravi_scan(
    breakout_thresh: float = Query(2.0, description="volZ ≥ this flags a volume breakout"),
    min_rank: float = Query(0.0, description="Drop rows with rank below this (0-100)"),
    min_close: float = Query(10.0, description="Minimum share price"),
    min_dollar_vol: float = Query(5_000_000.0, description="Minimum daily $ volume"),
    mode: str = Query("broad", description="Universe mode (broad/russell1000/curated/...)"),
):
    """Run Ravi's volume-surge rank (volume z-score formula, 0-100). Computed off
    cached daily bars; 15-min server cache, so the first call on the broad
    universe is slow but repeat calls are instant."""
    from sepa import ravi
    rows = await asyncio.to_thread(
        ravi.scan, universe_mode=mode, min_close=min_close,
        min_dollar_vol=min_dollar_vol, breakout_thresh=breakout_thresh,
        min_rank=min_rank,
    )
    return JSONResponse({
        "n": len(rows),
        "rows": rows,
        "params": {"breakout_thresh": breakout_thresh, "min_rank": min_rank,
                   "min_close": min_close, "min_dollar_vol": min_dollar_vol, "mode": mode},
    })


# ============================================================================
# Tiny Stocks — Pounce Tiny Score (PTS)
# ============================================================================
@app.get("/tiny/list")
async def tiny_list(min_tier: str = Query("TINY_WATCH"),
                    limit: int = Query(50, ge=1, le=500)):
    """Return tickers from the latest SEPA scan ranked by PTS, filtered to
    the chosen minimum tier (TINY_STRONG / TINY_BUY / TINY_WATCH)."""
    import json
    from pathlib import Path
    LATEST = Path("/root/.cheetah/scans/latest.json")
    if not LATEST.exists():
        return JSONResponse({"rows": [], "reason": "no scan available"})
    try:
        scan = json.loads(LATEST.read_text())
    except Exception:
        return JSONResponse({"rows": [], "reason": "scan unreadable"})

    tier_rank = {"TINY_STRONG": 3, "TINY_BUY": 2, "TINY_WATCH": 1, "IGNORE": 0}
    cutoff = tier_rank.get(min_tier, 1)
    rows = []
    for c in scan.get("all_results") or scan.get("candidates") or []:
        tier = c.get("tiny_tier")
        if tier_rank.get(tier, 0) < cutoff:
            continue
        rows.append({
            "symbol": c.get("symbol"),
            "name": c.get("name"),
            "tiny_score": c.get("tiny_score"),
            "tiny_tier": tier,
            "tiny_components": c.get("tiny_components") or {},
            "tiny_narrative": c.get("tiny_narrative") or "",
            # Surface a few SEPA fields for context
            "rs_rank": c.get("rs_rank"),
            "last_close": c.get("last_close"),
            "day_change_pct": c.get("day_change_pct"),
            "adr_pct": c.get("adr_pct"),
            "rating": c.get("rating"),
            "score": c.get("score"),
            "stage": c.get("stage"),
            "pioneer_themes": c.get("pioneer_themes") or [],
            "is_pioneer": c.get("is_pioneer", False),
            "catalyst": c.get("catalyst"),
            "entry_setup": c.get("entry_setup"),
        })
    rows.sort(key=lambda r: -(r.get("tiny_score") or 0))
    rows = rows[:limit]
    return JSONResponse({
        "generated_at": scan.get("generated_at"),
        "n": len(rows),
        "rows": rows,
    })


@app.get("/tiny/methodology")
async def tiny_methodology():
    """Return the PTS methodology spec (component weights + citations).
    Used by the InfoButton on the /tiny page."""
    from tiny_stocks import scorer
    return JSONResponse(scorer.explain_methodology())


# ============================================================================
# Auth — current user identity (from oauth2-proxy via X-User-Email header)
# ============================================================================
from auth import current_user_email
from fastapi import Depends


@app.get("/auth/me")
async def auth_me(
    email: str = Depends(current_user_email),
    x_access_token: Optional[str] = Header(None, alias="X-Access-Token"),
):
    """Returns the authenticated user's profile.

    On first sign-in (or once a week thereafter), fetches the user's Google
    display_name + picture from /oauth2/v3/userinfo and caches in Mongo.
    Subsequent calls serve from cache — fast.
    """
    import os
    from users import store as user_store
    from auth import is_admin_email
    profile = user_store.get_or_fetch(email, access_token=x_access_token)
    # resolve_display_name honors DISPLAY_NAME_OVERRIDES_JSON (env-driven,
    # server-side only) so personal-nickname overrides stay out of the
    # frontend bundle. Falls through to Google profile name, then to a
    # title-cased email handle.
    display_name = user_store.resolve_display_name(email, profile.get("display_name"))
    return JSONResponse({
        "email": email,
        "display_name": display_name,
        "given_name": profile.get("given_name"),
        "picture": profile.get("picture"),
        "is_default_user": email == os.getenv("DEFAULT_USER_EMAIL", "ajay@example.com"),
        # Server-side admin check — replaces the 6 hardcoded ADMIN_EMAIL
        # constants that used to live in App.tsx, NavBar.tsx,
        # AdminAccess/Push/Todos.tsx, Notifications.tsx.
        "is_admin": is_admin_email(email),
        # ONE address, not the house-owner set above. Gates /ollama — see
        # ollama_chat/api.py for why the two flags must stay separate.
        "is_primary_admin": _ollama_is_primary_admin(email),
    })


# ============================================================================
# Todos (personal task list with optional push reminders) — per-user scoped
# ============================================================================
@app.get("/todos")
async def todos_list(status: str = Query("all"),
                     important_only: bool = Query(False),
                     workspace: str = Query("all", regex="^(all|personal|work)$"),
                     email: str = Depends(current_user_email)):
    """List todos for the current user. `workspace` filters between the
    'personal' and 'work' buckets — 'all' returns both."""
    from todos import store
    return JSONResponse({"rows": store.list_todos(
        user_email=email,
        status=status,
        important_only=important_only,
        workspace=workspace if workspace != "all" else None,
    )})


@app.get("/todos/dashboard")
async def todos_dashboard(email: str = Depends(current_user_email)):
    """Aggregated counts for the dashboard widget at the top of /todos."""
    from todos import store
    stats = await asyncio.to_thread(store.dashboard_stats, email)
    return JSONResponse(stats)


@app.get("/todos/brief-slice")
async def todos_brief_slice(email: str = Depends(current_user_email)):
    """Important + today's todos — used by the Morning Brief page."""
    from todos import store
    return JSONResponse(store.list_for_brief(user_email=email))


@app.post("/todos")
async def todos_add(payload: dict, email: str = Depends(current_user_email)):
    """Body: {text, due_at?, notify_at?, ticker?, important?, workspace?, ai_task?, source?}

    Optional fields (2026-05-17):
      - workspace: 'personal' | 'work' (default personal)
      - ai_task:   if true, the LLM runner cron will pick it up and
                   write a research note to ai_result
      - source:    free-form tag (e.g. 'manual', 'claude', 'cron');
                   surfaced as a small badge in the UI
    """
    from todos import store
    return JSONResponse(store.add_todo(
        text=payload.get("text") or "",
        user_email=email,
        due_at=payload.get("due_at"),
        notify_at=payload.get("notify_at"),
        ticker=payload.get("ticker"),
        important=bool(payload.get("important")),
        workspace=(payload.get("workspace") or "personal"),
        ai_task=bool(payload.get("ai_task")),
        source=(payload.get("source") or "manual"),
    ))


@app.patch("/todos/{todo_id}")
async def todos_update(todo_id: str, payload: dict,
                       email: str = Depends(current_user_email)):
    from todos import store
    return JSONResponse(store.update_todo(todo_id, payload, user_email=email))


@app.delete("/todos/{todo_id}")
async def todos_delete(todo_id: str, email: str = Depends(current_user_email)):
    from todos import store
    return JSONResponse(store.delete_todo(todo_id, user_email=email))


@app.post("/todos/reminder/run")
async def todos_reminder_run():
    """Manual trigger for the reminder dispatcher (also runs every minute via cron)."""
    from todos import reminder
    return JSONResponse(reminder.fire_due())


@app.post("/todos/{todo_id}/run-ai")
async def todos_run_ai(todo_id: str, email: str = Depends(current_user_email)):
    """Manually trigger the LLM runner on a single todo. Useful right
    after adding an AI task — the cron only runs every 15 min, so this
    lets the user get results immediately without waiting for the next
    tick. Sync (we await the LLM round-trip in a threadpool slot) so
    the response carries the result.

    The user can only run this on their own todos — the underlying
    store call sets status by id, but we look it up first under
    user_email to confirm ownership and 404 otherwise.
    """
    from todos import store, llm_runner
    from bson import ObjectId
    db = store._get_db()
    if db is None:
        return JSONResponse({"ok": False, "reason": "db unavailable"}, status_code=503)
    try:
        oid = ObjectId(todo_id)
    except Exception:
        return JSONResponse({"ok": False, "reason": "bad id"}, status_code=400)
    doc = db.todos.find_one({"_id": oid, "user_email": email.lower()})
    if not doc:
        return JSONResponse({"ok": False, "reason": "not found"}, status_code=404)
    if not doc.get("ai_task"):
        return JSONResponse({"ok": False, "reason": "todo is not flagged as ai_task"}, status_code=400)
    doc["_id"] = str(doc["_id"])
    # Force re-process even if already done — user explicitly clicked the button.
    store.set_ai_status(doc["_id"], status="pending")
    result = await asyncio.to_thread(llm_runner._process_one, doc)
    return JSONResponse(result)


@app.post("/todos/llm-runner/run")
async def todos_llm_runner_run(email: str = Depends(current_user_email)):
    """Manual trigger for the LLM runner batch — same path the cron
    takes. Picks up the next N pending AI tasks across ALL users. The
    gate is loose on purpose: any authenticated user can poke the
    runner, but the runner itself only processes that user's tasks via
    its own filters... actually no — it processes any pending. Keep
    this admin-gated."""
    if not _is_admin_email_check(email):
        raise HTTPException(404, "Not Found")
    from todos import llm_runner
    return JSONResponse(await asyncio.to_thread(llm_runner.run_once))


# ----------------------------------------------------------------------------
# Recurring todo rules — day-of-week scheduled templates that materialize
# into real todos every morning at 6 AM ET (see backend/todos/daily_recurring.py).
# Each rule belongs to one user; the /todos page UI lets each user manage
# their own rules. No cross-user reads or writes.
# ----------------------------------------------------------------------------
@app.get("/todos/recurring")
async def todos_recurring_list(email: str = Depends(current_user_email)):
    from todos import recurring_store
    rules = await asyncio.to_thread(recurring_store.list_rules, email)
    return JSONResponse({"rules": rules})


@app.post("/todos/recurring")
async def todos_recurring_create(
    payload: dict,
    email: str = Depends(current_user_email),
):
    """Body: {text, days_of_week: [0..6], hour, minute, important?, ticker?}"""
    from todos import recurring_store
    result = await asyncio.to_thread(
        recurring_store.create_rule,
        email,
        text=payload.get("text") or "",
        days_of_week=payload.get("days_of_week") or [],
        hour=payload.get("hour", 9),
        minute=payload.get("minute", 0),
        important=bool(payload.get("important")),
        ticker=payload.get("ticker"),
    )
    if not result.get("ok"):
        return JSONResponse(result, status_code=400)
    return JSONResponse(result)


@app.patch("/todos/recurring/{rule_id}")
async def todos_recurring_update(
    rule_id: str,
    payload: dict,
    email: str = Depends(current_user_email),
):
    from todos import recurring_store
    result = await asyncio.to_thread(
        recurring_store.update_rule, rule_id, email, payload,
    )
    if not result.get("ok"):
        return JSONResponse(result, status_code=400)
    return JSONResponse(result)


@app.delete("/todos/recurring/{rule_id}")
async def todos_recurring_delete(
    rule_id: str,
    email: str = Depends(current_user_email),
):
    from todos import recurring_store
    return JSONResponse(await asyncio.to_thread(
        recurring_store.delete_rule, rule_id, email,
    ))


@app.post("/todos/recurring/materialize")
async def todos_recurring_materialize(
    email: str = Depends(current_user_email),
):
    """Manually run the materializer for today — useful right after
    adding a new rule whose fire-time is later today, since the cron
    won't run again until tomorrow morning. Idempotent."""
    from todos import daily_recurring
    return JSONResponse(await asyncio.to_thread(daily_recurring.materialize_for_today))


# ----------------------------------------------------------------------------
# Admin: add a todo on behalf of another user (e.g. Ajay adds a todo to
# Vineetha's list). Strict allowlist on the target email — we don't want
# the admin endpoint to be a generic "create a todo for anyone, ever"
# escape hatch. The recipient pool is the same as HOUSE_OWNER_EMAILS
# (configured via env) so spouses/co-owners can ping each other but
# strangers can't.
# ----------------------------------------------------------------------------
# Admin check is now sourced from auth.is_admin_email which consults
# HOUSE_OWNER_EMAILS (env-driven). The previous hardcoded constant
# kept Ajay's personal Gmail in the Python source as a default — moved
# to the env-config path along with the frontend ADMIN_EMAIL cleanup.
from auth import is_admin_email as _is_admin_email_check  # noqa: E402


def _admin_allowed_recipients() -> list[str]:
    """The set of emails this admin can post todos to.

    Source: HOUSE_OWNER_EMAILS from backend/auth.py — covers Ajay + any
    co-owners. We deliberately don't grant access to every email in
    oauth2-emails.txt so a misuse / typo can't ping any signed-up user.
    """
    from auth import HOUSE_OWNER_EMAILS
    return [e.lower() for e in HOUSE_OWNER_EMAILS]


@app.get("/admin/todos/recipients")
async def admin_todos_recipients(email: str = Depends(current_user_email)):
    """List the email allowlist the admin can post todos to. Used by the
    frontend admin page to render its recipient picker.

    404s non-admins (stealth — keeps the endpoint's existence opaque to
    the rest of the email allowlist)."""
    if not _is_admin_email_check(email):
        raise HTTPException(404, "Not Found")
    return JSONResponse({"recipients": _admin_allowed_recipients()})


@app.post("/admin/todos")
async def admin_todos_add(
    payload: dict,
    email: str = Depends(current_user_email),
):
    """Admin-only: insert a todo on behalf of another user.

    Body: {
      text:        str,
      user_email:  str — recipient; must be on the recipients allowlist,
      due_at:      int? (epoch seconds),
      notify_at:   int? (epoch seconds),
      ticker:      str?,
      important:   bool?,
    }

    Threaded — store.add_todo + push delivery are both sync pymongo /
    sync HTTP and would otherwise park the event loop on each click.
    """
    if not _is_admin_email_check(email):
        raise HTTPException(404, "Not Found")

    target = (payload.get("user_email") or "").strip().lower()
    if not target:
        return JSONResponse({"ok": False, "error": "user_email required"}, status_code=400)
    if target not in _admin_allowed_recipients():
        # Stealth-style — don't echo the allowlist back.
        return JSONResponse({"ok": False, "error": "recipient not allowed"}, status_code=403)

    text = (payload.get("text") or "").strip()
    if not text:
        return JSONResponse({"ok": False, "error": "text required"}, status_code=400)

    from todos import store
    result = await asyncio.to_thread(
        store.add_todo,
        text=text,
        user_email=target,
        due_at=payload.get("due_at"),
        notify_at=payload.get("notify_at"),
        ticker=payload.get("ticker"),
        important=bool(payload.get("important")),
    )

    # Push-notify the recipient so they see it on their phone immediately
    # instead of waiting for their next visit. Best-effort — a failed
    # push doesn't roll back the todo (the row is already in Mongo, and
    # they'll see it on /todos when they next open the app).
    if result.get("ok") and target != email.lower():
        try:
            await asyncio.to_thread(_admin_todo_push, target, text, result["todo"])
        except Exception as exc:
            log.warning("admin todo push failed for %s: %s", target, exc)

    return JSONResponse(result)


def _admin_todo_push(target_email: str, text: str, todo_doc: dict) -> None:
    """Sync helper — fires a single Web Push to the recipient announcing
    the new todo. Routed through the `todo_reminder` category so the
    recipient's category toggles still apply (they can opt out).
    """
    from push import sender
    sender.send_to_user(
        target_email,
        {
            "title": "📌 New todo from Ajay",
            "body":  text[:140],
            "tag":   f"admin-todo-{todo_doc.get('_id')}",
            "url":   "/todos",
            "kind":  "todo_reminder",
        },
        kind="todo_reminder",
    )


# ----------------------------------------------------------------------------
# Admin: push-subscription visibility
#
# Read-only window into who has push set up. Useful for:
#   1. Confirming someone's iPhone PWA actually registered after install
#   2. Auditing which categories they have enabled (so missing pings can
#      be diagnosed before assuming a delivery bug)
#   3. Seeing who in the OAuth allowlist has NEVER subscribed any device
# ----------------------------------------------------------------------------
@app.get("/admin/push/users")
async def admin_push_users(email: str = Depends(current_user_email)):
    """Per-user push setup overview.

    Returns one row per email in the OAuth allowlist (plus any emails
    that appear only in `push_subscriptions` — that catches users who
    were removed from the allowlist but still have devices on file).
    Each row carries:
      - `devices`: list of registered subscriptions with kind, label,
        truncated endpoint, created_at, and the pref toggles.
      - `category_summary`: per-category booleans aggregated across the
        user's devices (`True` if any device has it on). Lets the admin
        page render a single tick column per category instead of one
        column per (device, category).

    Sorted by email so the admin sees a stable layout.
    """
    if not _is_admin_email_check(email):
        raise HTTPException(404, "Not Found")

    def _gather() -> dict:
        from push import subs as psubs
        db = psubs._get_db()
        if db is None:
            return {"users": [], "categories": [], "store_available": False}

        # Pull every subscription (web + mac). The store's
        # list_subscriptions excludes kind=mac on purpose for delivery
        # paths; the admin view wants the full picture.
        all_docs = list(db.push_subscriptions.find({}))

        # Build the canonical user universe: OAuth allowlist file ∪
        # emails currently present in push_subscriptions.
        emails: set[str] = set()
        try:
            with open("oauth2-emails.txt") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    emails.add(line.lower())
        except FileNotFoundError:
            pass
        for d in all_docs:
            ue = (d.get("user_email") or "").lower()
            if ue:
                emails.add(ue)

        # Group docs by user.
        by_email: dict[str, list[dict]] = {e: [] for e in emails}
        for d in all_docs:
            ue = (d.get("user_email") or "").lower()
            if ue not in by_email:
                by_email[ue] = []
            endpoint = d.get("endpoint") or ""
            by_email[ue].append({
                "kind":        d.get("kind") or "web",
                "label":       d.get("label") or "",
                # Trim the endpoint to its last 24 chars — full URLs are
                # ~300 chars of opaque token and dominate the row width.
                "endpoint_short": endpoint[-24:] if endpoint else "",
                "device_id":   d.get("device_id"),
                "created_at":  d.get("created_at"),
                "updated_at":  d.get("updated_at"),
                "prefs":       d.get("prefs") or {},
            })

        # Aggregate category prefs per user — True if ANY device has it
        # on, since a single phone is enough to receive the push.
        users_out: list[dict] = []
        for ue in sorted(by_email.keys()):
            devices = by_email[ue]
            category_summary: dict[str, bool] = {}
            for d in devices:
                for k, v in (d.get("prefs") or {}).items():
                    if isinstance(v, bool):
                        category_summary[k] = category_summary.get(k, False) or v
            # Server-resolve display_name so the admin page renders
            # "Ajay" / "Vineetha" without the personal-name override
            # map living in the JS bundle. See users.store.resolve_display_name.
            try:
                from users import store as _user_store
                prof = _user_store.get_or_fetch(ue, access_token=None) or {}
                dn = _user_store.resolve_display_name(ue, prof.get("display_name"))
            except Exception:
                dn = ue.split("@", 1)[0]
            users_out.append({
                "email":            ue,
                "display_name":     dn,
                "device_count":     len(devices),
                "devices":          devices,
                "category_summary": category_summary,
            })

        # Pull the canonical category catalog so the frontend doesn't have
        # to hardcode it. We derive it from the union of pref keys across
        # all known subscriptions — gives us whatever's actually in use
        # without duplicating the list maintained in push/subs.py.
        cats: set[str] = set()
        for u in users_out:
            for k in u["category_summary"].keys():
                cats.add(k)
        return {
            "users":            users_out,
            "categories":       sorted(cats),
            "store_available":  True,
        }

    out = await asyncio.to_thread(_gather)
    return JSONResponse(out)


@app.post("/admin/push/test")
async def admin_push_test(
    payload: dict,
    email: str = Depends(current_user_email),
):
    """Send a single test push to a SPECIFIC user — proves to the admin
    that scoping is working before they trust private content (love
    notes, household reminders) to the system.

    Body: ``{"user_email": "...", "title": "...", "body": "..."}``
    title/body default to harmless test strings if omitted, so a
    casual admin click can't accidentally fire embarrassing content.

    Threaded — uses sync pymongo + pywebpush under the hood.
    """
    if not _is_admin_email_check(email):
        raise HTTPException(404, "Not Found")

    target = (payload.get("user_email") or "").strip().lower()
    if not target:
        return JSONResponse({"ok": False, "error": "user_email required"}, status_code=400)

    title = (payload.get("title") or "🔬 Pounce test push").strip()[:80]
    body  = (payload.get("body")  or "If you see this on YOUR phone only, scoping works.").strip()[:280]

    def _fire() -> dict:
        from push import sender
        return sender.send_to_user(
            target,
            {
                "title": title,
                "body":  body,
                "tag":   "admin-test-push",
                "url":   "/notifications",
                "kind":  "todo_reminder",   # use a per-user kind; test push
                                            # respects the recipient's category toggle
            },
            kind="todo_reminder",
        )

    result = await asyncio.to_thread(_fire)
    return JSONResponse({"ok": True, "target": target, **result})


@app.get("/admin/push/audit")
async def admin_push_audit(email: str = Depends(current_user_email)):
    """Surface rows in ``push_subscriptions`` that might mis-route a
    user-scoped notification:

      - rows with empty/missing ``user_email`` (would never match a
        scoped send_to_user query — silent black-hole)
      - rows whose ``user_email`` isn't in the OAuth allowlist
        (stale, removed user; their devices may still receive system
        broadcasts)

    The admin should inspect anything that comes back and either
    delete the row via Mongo or re-register the device under the
    correct user. No write actions here — this is pure read.
    """
    if not _is_admin_email_check(email):
        raise HTTPException(404, "Not Found")

    def _audit() -> dict:
        from push import subs as psubs
        db = psubs._get_db()
        if db is None:
            return {"missing_user_email": [], "stale_user_email": [], "store_available": False}

        # Allowlist from oauth2-emails.txt
        allowed: set[str] = set()
        try:
            with open("oauth2-emails.txt") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        allowed.add(line.lower())
        except FileNotFoundError:
            pass

        missing: list[dict] = []
        stale:   list[dict] = []
        for d in db.push_subscriptions.find({}):
            ue = (d.get("user_email") or "").strip().lower()
            endpoint = d.get("endpoint") or ""
            row = {
                "kind":           d.get("kind") or "web",
                "user_email":     ue,
                "label":          d.get("label") or "",
                "endpoint_short": endpoint[-24:] if endpoint else "",
                "device_id":      d.get("device_id"),
                "created_at":     d.get("created_at"),
            }
            if not ue:
                missing.append(row)
            elif allowed and ue not in allowed:
                stale.append(row)
        return {
            "missing_user_email": missing,
            "stale_user_email":   stale,
            "allowlist_size":     len(allowed),
            "store_available":    True,
        }

    out = await asyncio.to_thread(_audit)
    return JSONResponse(out)


# ============================================================================
# Push notifications (Web Push, VAPID)
# ============================================================================
@app.get("/push/public-key")
async def push_public_key():
    """Frontend uses this base64url public key in serviceWorker.subscribe().
    Generated once on first call, then persisted in Mongo."""
    from push import keys
    return JSONResponse({"public_key": keys.public_key()})


@app.post("/push/subscribe")
async def push_subscribe(payload: dict, email: str = Depends(current_user_email)):
    """Register a push subscription tied to the authenticated user.
    Body: {subscription, label?, prefs?}"""
    from push import subs
    sub = payload.get("subscription") or {}
    label = payload.get("label")
    prefs = payload.get("prefs")
    return JSONResponse(subs.add_subscription(sub, label=label, prefs=prefs,
                                                user_email=email))


@app.post("/push/unsubscribe")
async def push_unsubscribe(payload: dict):
    from push import subs
    return JSONResponse(subs.remove_subscription(payload.get("endpoint", "")))


@app.post("/push/prefs")
async def push_update_prefs(payload: dict):
    """Update notification preferences for a registered endpoint."""
    from push import subs
    return JSONResponse(subs.update_prefs(payload.get("endpoint", ""),
                                            payload.get("prefs") or {}))


@app.get("/push/subscriptions")
async def push_list_subscriptions(email: str = Depends(current_user_email)):
    """List registered devices for the current user only.

    Returns full `endpoint` so the management UI can update prefs / remove
    devices. Authenticated + user-scoped — only your own endpoints are
    revealed, and the push-service URL alone isn't a credential (you also
    need the VAPID private key to send notifications)."""
    from push import subs
    web_rows = subs.list_subscriptions(user_email=email)
    mac_rows = subs.list_mac_subscriptions(user_email=email)
    out = []
    for r in web_rows:
        out.append({
            "kind": r.get("kind") or "web",
            "endpoint": r.get("endpoint"),
            "endpoint_short": r.get("endpoint", "")[-30:],
            "label": r.get("label"),
            "prefs": r.get("prefs"),
            "created_at": r.get("created_at"),
            "updated_at": r.get("updated_at"),
        })
    for r in mac_rows:
        out.append({
            "kind": "mac",
            "device_id": r.get("device_id"),
            "endpoint": f"mac:{r.get('device_id') or ''}",
            "endpoint_short": f"mac:{(r.get('device_id') or '')[-12:]}",
            "label": r.get("label"),
            "prefs": r.get("prefs"),
            "created_at": r.get("created_at"),
            "updated_at": r.get("updated_at"),
        })
    return JSONResponse({"rows": out})


# GET /notifications/recent lives in push/recent.py since 2026-09-05 (the
# /alerts page needed it filterable by kinds / since / ticker, and main.py
# cannot be imported by the py3.9 test venv, so the route had no test). Same
# path, same row shape, same default behaviour; see that module's docstring.
from push.recent import router as notifications_recent_router  # noqa: E402
app.include_router(notifications_recent_router)
# 📬 POST /push/receipt (2026-10-21): the service worker's "I showed it" — see
# push/receipts.py. Public path (above): the subscription endpoint is the credential.
from push.receipts import router as push_receipts_router  # noqa: E402
app.include_router(push_receipts_router)

# Private chat with the local Ollama model (Ajay only, 404 to everyone else).
from ollama_chat.api import router as ollama_router  # noqa: E402
from ollama_chat.api import is_primary_admin as _ollama_is_primary_admin  # noqa: E402
app.include_router(ollama_router)
# Agent mode: the same page, through Hermes Agent's tools (Ajay only).
from ollama_chat.hermes import router as hermes_router  # noqa: E402
app.include_router(hermes_router)

# 🏛️ POTUS / federal-stake list + watch candidates (2026-09-20). Read-only:
# a JSON file plus one Mongo read of `political_candidates`; neither route
# runs the watch (that is the 06:35 cron, political/watch.py).
from political.api import router as political_router  # noqa: E402
app.include_router(political_router)
# ⚖️ Two-sided bull/bear read on one ticker (2026-09-20). POST may call the
# model once per ET date per name; GET serves the stored read only.
from news_search.api import router as news_search_router  # noqa: E402
app.include_router(news_search_router)


@app.get("/push/history")
async def push_history_get(
    limit: int = Query(25, ge=1, le=200,
                       description="Max rows to return; UI defaults to 25"),
    kind: Optional[str] = Query(None,
                                description="Optional filter by push kind (e.g. 'demand_alert')"),
    email: str = Depends(current_user_email),
):
    """Return the caller's recent push notifications.

    Visibility: pushes scoped to this user (private price alerts, todo
    reminders, etc.) PLUS all broadcast pushes (breakouts, morning brief).
    The frontend renders this on /notifications so the user can re-read
    alerts whose body got clipped on the lock-screen.

    Pushes self-prune after 90 days via the push_history collection's
    TTL index — see backend/push/history.py.
    """
    from push import history
    rows = await asyncio.to_thread(history.list_recent, email, limit, kind)
    return JSONResponse({"rows": rows, "count": len(rows)})


@app.get("/push/scope")
async def push_scope_diag():
    """Show which tickers are currently alert-eligible.

    Default scope = top-5 SEPA candidates (latest scan, ranked by rating →
    score) ∪ watchlist. Override with env ``ALERT_SCOPE`` (top5_watchlist /
    watchlist / universe) and ``ALERT_TOP_N`` for the count.
    """
    from push import scope as push_scope
    return JSONResponse(push_scope.current_allowlist())


@app.post("/push/test")
async def push_test(payload: dict):
    """Send a test notification to one endpoint — used by the Settings page."""
    from push import sender
    return JSONResponse(sender.test_send(payload.get("endpoint", "")))


# ----------------------------------------------------------------------------
# Native macOS app — SSE-based delivery (no APNs, no Apple Developer account).
# See backend/push/mac_stream.py for the rationale and full architecture.
# ----------------------------------------------------------------------------
@app.post("/push/mac-register")
async def push_mac_register(payload: dict, email: str = Depends(current_user_email)):
    """Register/upsert the native Pounce.app as a push target for this user.
    Body: {device_id, label?, prefs?}. Idempotent — Pounce.app calls this on
    every launch, and the server upserts. ``device_id`` is a stable uuid kept
    in ~/Library/Application Support/Pounce/device_id."""
    from push import subs
    device_id = (payload.get("device_id") or "").strip()
    if not device_id:
        return JSONResponse({"ok": False, "reason": "device_id required"},
                             status_code=400)
    return JSONResponse(subs.add_mac_subscription(
        device_id=device_id,
        user_email=email,
        label=payload.get("label"),
        prefs=payload.get("prefs"),
    ))


@app.post("/push/mac-unregister")
async def push_mac_unregister(payload: dict, email: str = Depends(current_user_email)):
    """Remove a kind=mac subscription. Body: {device_id}."""
    from push import subs
    device_id = (payload.get("device_id") or "").strip()
    if not device_id:
        return JSONResponse({"ok": False, "reason": "device_id required"},
                             status_code=400)
    # Verify the device belongs to this user before deleting (multi-user safety).
    existing = subs._get_db()
    if existing is not None:
        row = existing.push_subscriptions.find_one(
            {"endpoint": f"mac:{device_id}", "kind": "mac"}
        )
        if row and (row.get("user_email") or "").lower() != email.lower():
            return JSONResponse({"ok": False, "reason": "not your device"},
                                 status_code=403)
    return JSONResponse(subs.remove_mac_subscription(device_id))


@app.get("/push/mac-stream")
async def push_mac_stream(
    request: Request,
    device_id: str = Query(..., description="Stable per-install uuid"),
    email: str = Depends(current_user_email),
):
    """SSE stream — the native Pounce.app holds this open and fires local
    UNUserNotificationCenter notifications for each ``alert`` event.

    Auto-registration: if no kind=mac row exists yet for this device, create
    one with default prefs, so the very first connection works without a
    separate /push/mac-register POST."""
    from push import mac_stream, subs
    if not subs._get_db().push_subscriptions.find_one(
        {"endpoint": f"mac:{device_id}", "kind": "mac",
         "user_email": email.lower()}
    ):
        subs.add_mac_subscription(device_id=device_id, user_email=email)
    return StreamingResponse(
        mac_stream.event_stream(email, device_id, request),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@app.post("/push/mac-test")
async def push_mac_test(payload: dict, email: str = Depends(current_user_email)):
    """Send a test event to a Mac device's SSE stream. Body: {device_id}.
    Used by the /notifications page's per-device 'Test' button."""
    from push import mac_stream
    device_id = (payload.get("device_id") or "").strip()
    if not device_id:
        return JSONResponse({"ok": False, "reason": "device_id required"},
                             status_code=400)
    queued = mac_stream.enqueue_for_outbox(
        {
            "title": "Pounce test ✓",
            "body": "Mac push channel is working — SEPA alerts will fire here.",
            "tag": "test",
            "url": "/notifications",
            "kind": "generic",
        },
        kind=None,
    )
    return JSONResponse({"ok": True, "queued": queued})


# ============================================================================
# Breakout / rising-momentum alerts
# ============================================================================
@app.get("/sepa/breakouts")
async def sepa_breakouts(since: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200)):
    """Active (un-dismissed) breakout alerts since the given epoch.

    Threaded — ``list_active`` is sync pymongo. Without this the safety-net
    poll on the frontend (every 5 min) would briefly park the loop on
    every fire."""
    from sepa import breakouts
    rows = await asyncio.to_thread(breakouts.list_active, since, limit)
    return JSONResponse({"alerts": rows})


@app.post("/sepa/breakouts/scan")
async def sepa_breakouts_scan():
    """Manually run both breakout detectors (normally runs every 15 min via cron)."""
    from sepa import breakouts
    return JSONResponse(breakouts.detect_all())


@app.post("/sepa/breakouts/{alert_id}/dismiss")
async def sepa_breakouts_dismiss(alert_id: str):
    from sepa import breakouts
    ok = await asyncio.to_thread(breakouts.dismiss, alert_id)
    return JSONResponse({"ok": ok})


@app.post("/sepa/breakouts/dismiss-all")
async def sepa_breakouts_dismiss_all():
    from sepa import breakouts
    n = await asyncio.to_thread(breakouts.dismiss_all)
    return JSONResponse({"dismissed": n})


# ============================================================================
# Watchlist endpoints
# ============================================================================
@app.get("/watchlist")
async def watchlist_list():
    """Return every ticker on the watchlist plus its research status."""
    from watchlist import store
    return JSONResponse({"rows": store.list_entries()})


@app.post("/watchlist")
async def watchlist_add(ticker: str = Query(...),
                        background_tasks: BackgroundTasks = None,
                        expand_competitors: bool = Query(True)):
    """Add a ticker to the watchlist. Spawns a background research task that
    fetches yfinance info, looks up SEPA score, finds industry peers, and
    auto-adds those peers as derived watchlist entries."""
    from watchlist import store, research
    result = store.add_entry(ticker, added_via="manual")
    if not result.get("ok"):
        raise HTTPException(400, result.get("reason", "add failed"))
    # Bust the alert-scope cache so the new ticker becomes alert-eligible
    # immediately (otherwise it'd take up to ALLOWLIST_TTL_SEC to apply).
    try:
        from push import scope as push_scope
        push_scope.invalidate()
    except Exception:
        pass
    if not result.get("existing") and background_tasks is not None:
        background_tasks.add_task(
            research.research_ticker,
            ticker.upper(),
            expand_competitors=expand_competitors,
        )
    return JSONResponse(result)


@app.delete("/watchlist/{ticker}")
async def watchlist_remove(ticker: str):
    """Remove a ticker. If it was a user-added primary, also clears its
    auto-added competitors so the list doesn't accumulate stale peers."""
    from watchlist import store
    res = store.remove_entry(ticker)
    try:
        from push import scope as push_scope
        push_scope.invalidate()
    except Exception:
        pass
    return JSONResponse(res)


@app.post("/watchlist/{ticker}/refresh")
async def watchlist_refresh(ticker: str,
                            background_tasks: BackgroundTasks = None):
    """Re-run research for a ticker (status flips to 'researching' until done)."""
    from watchlist import store, research
    if store.get_entry(ticker) is None:
        raise HTTPException(404, "not on watchlist")
    if background_tasks is not None:
        background_tasks.add_task(research.research_ticker, ticker.upper(),
                                   expand_competitors=False)
    return JSONResponse({"ok": True, "ticker": ticker.upper()})


# ============================================================================
# Generic quote endpoint — live price for any ticker (for the price badges
# we sprinkle next to ticker names across the app). 60s in-process cache.
# ============================================================================
_quote_cache: dict[str, tuple[int, dict]] = {}
_QUOTE_TTL = 60  # seconds


def _stocktwits_scrape_quote(ticker: str) -> Optional[dict]:
    """Scrape live overnight (Blue Ocean ATS) price from stocktwits.com.

    The /api/2/* JSON endpoints only expose the 8pm after-hours close,
    NOT the live 8pm-4am Blue Ocean session. The page HTML embeds the
    full quote with `session_type: OVERNIGHT_PRE_MARKET` — we regex
    out that block.

    This is brittle by nature (HTML scraping always is) — if StockTwits
    restructures their page, this returns None and the caller falls back
    to the cheaper batch endpoint. The format we look for:

      "quote":{"symbol":"AMD","timestamp":"2026-05-05T16:00:00-04:00",
       "open":351.51,"high":359.5716,"low":344.88,"last":355.26,
       "previous_close":341.54,"previous_close_date":"2026-05-04",
       "change":13.72,"percent_change":4.017,"volume":64235117,
       "extended_hours":{"price":418.6,"change":63.34,
       "percent_change":17.829,"timestamp":"2026-05-06T01:31:01-04:00",
       "session_type":"OVERNIGHT_PRE_MARKET"}}

    Caller is responsible for caching — page is ~250KB so we don't want
    to hit it more than once per minute per ticker.
    """
    try:
        import requests
        import re
        import json as _json
    except ImportError:
        return None
    try:
        r = requests.get(
            f"https://stocktwits.com/symbol/{ticker.upper()}",
            headers={
                # Realistic UA — StockTwits sometimes serves stripped HTML to default UAs.
                "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                               "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"),
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "en-US,en;q=0.9",
            },
            timeout=8,
        )
        if r.status_code != 200:
            return None
        html = r.text
        # The page has multiple "quote" objects; the one we want has
        # extended_hours nested with session_type. Match the most-recent
        # one (last occurrence) by greedy-ish regex.
        # Pattern: capture one "extended_hours":{...} block including
        # the price/change/percent_change/timestamp/session_type fields.
        ext_pattern = re.compile(
            r'"extended_hours"\s*:\s*\{'
            r'\s*"price"\s*:\s*(?P<price>[0-9.]+)\s*,'
            r'\s*"change"\s*:\s*(?P<change>-?[0-9.]+)\s*,'
            r'\s*"percent_change"\s*:\s*(?P<pct>-?[0-9.]+)\s*,'
            r'\s*"timestamp"\s*:\s*"(?P<ts>[^"]+)"\s*,'
            r'\s*"session_type"\s*:\s*"(?P<session>[^"]+)"'
        )
        # Pull the regular last + previous_close from the same nearby block
        last_pattern = re.compile(
            r'"symbol"\s*:\s*"' + re.escape(ticker.upper()) + r'"\s*,'
            r'.*?"last"\s*:\s*(?P<last>[0-9.]+)\s*,'
            r'.*?"previous_close"\s*:\s*(?P<prev>[0-9.]+)',
            re.DOTALL,
        )

        # Use the LAST extended_hours match (most recent in DOM order)
        ext_matches = list(ext_pattern.finditer(html))
        if not ext_matches:
            return None
        ext = ext_matches[-1]
        # Pair it with the closest preceding `last` quote
        last_match = last_pattern.search(html)
        regular_last = float(last_match.group("last")) if last_match else None
        prev_close = float(last_match.group("prev")) if last_match else None

        ext_price = float(ext.group("price"))
        ext_pct = float(ext.group("pct"))
        ext_ts = ext.group("ts")
        ext_session = ext.group("session")

        # Combined % move = from yesterday's close to current overnight price
        combined_pct = ((ext_price - prev_close) / prev_close * 100) if (prev_close and prev_close > 0) else ext_pct

        return {
            "ticker":     ticker.upper(),
            "ok":         True,
            "last_price": round(ext_price, 2),
            "day_pct":    round(combined_pct, 3),
            "as_of":      ext_ts[:10],
            "_source":    "stocktwits_scrape",
            "_extended":  True,
            "_ext_type":  ext_session,             # e.g. "OVERNIGHT_PRE_MARKET"
            "_ext_ts":    ext_ts,                   # full timestamp of the print
            "_regular_last": round(regular_last, 2) if regular_last else None,
            "_prev_close":   round(prev_close, 2) if prev_close else None,
        }
    except Exception as exc:
        log.debug("stocktwits scrape failed for %s: %s", ticker, exc)
        return None


async def _stocktwits_scrape_many(tickers: list[str],
                                   max_concurrent: int = 10) -> dict[str, dict]:
    """Concurrent overnight scrape for many tickers — used by /quotes bulk
    during 8pm-4am ET to populate live Blue Ocean prices for the SEPA list.

    Each ticker's HTML page is ~250KB, so 100 tickers = ~25MB per refresh.
    We:
      • Cap concurrency at 10 to avoid hammering StockTwits
      • Run scrapes in threads (sync requests) via to_thread
      • Return a dict of {ticker: payload} only for successful scrapes;
        callers fall back to the cheaper batch endpoint for the rest
    """
    if not tickers:
        return {}
    sem = asyncio.Semaphore(max_concurrent)

    async def _one(sym: str) -> tuple[str, Optional[dict]]:
        async with sem:
            return sym, await asyncio.to_thread(_stocktwits_scrape_quote, sym)

    results = await asyncio.gather(*(_one(t.upper()) for t in tickers),
                                    return_exceptions=True)
    out: dict[str, dict] = {}
    for r in results:
        if isinstance(r, BaseException):
            continue
        sym, payload = r
        if payload and payload.get("ok"):
            out[sym] = payload
    return out


def _stocktwits_batch(tickers: list[str]) -> dict[str, dict]:
    """Bulk variant of _stocktwits_quote. ONE HTTP call returns prices for
    every requested ticker — including extended-hours / overnight prints.

    StockTwits' ql.stocktwits.com/batch accepts comma-separated symbols.
    No documented hard cap, but we chunk to 40 per request for safety.
    """
    out: dict[str, dict] = {}
    if not tickers:
        return out
    try:
        import requests
    except ImportError:
        return out
    CHUNK = 40
    for i in range(0, len(tickers), CHUNK):
        chunk = [t.upper() for t in tickers[i:i + CHUNK]]
        try:
            r = requests.get(
                "https://ql.stocktwits.com/batch",
                params={"symbols": ",".join(chunk)},
                headers={"User-Agent": "Mozilla/5.0 (Pounce/1.0)"},
                timeout=6,
            )
            if r.status_code != 200:
                continue
            body = r.json() or {}
            for t in chunk:
                row = body.get(t)
                if not row or row.get("Outcome") != "Success":
                    continue
                regular_last = row.get("Last")
                ext_price = row.get("ExtendedHoursPrice")
                ext_dt = row.get("ExtendedHoursDateTime")
                regular_dt = row.get("DateTime")
                use_extended = bool(ext_price) and bool(ext_dt) and ext_dt > (regular_dt or "")
                last_price = float(ext_price) if use_extended else float(regular_last or 0)
                day_pct = (
                    float(row.get("CombinedPercentChange") or 0)
                    if use_extended else
                    float(row.get("PercentChange") or 0)
                )
                out[t] = {
                    "ticker":     t,
                    "ok":         True,
                    "last_price": round(last_price, 2),
                    "day_pct":    round(day_pct, 3),
                    "as_of":      row.get("PreviousCloseDate") or (row.get("DateTime") or "")[:10],
                    "_source":    "stocktwits",
                    "_extended":  use_extended,
                    "_ext_type":  row.get("ExtendedHoursType") if use_extended else None,
                }
        except Exception as exc:
            log.debug("stocktwits batch chunk failed: %s", exc)
    return out


def _stocktwits_quote(ticker: str) -> Optional[dict]:
    """Pull current quote (incl. extended-hours / overnight price) from
    StockTwits' public batch endpoint.

    StockTwits aggregates regular session + extended hours (after-hours +
    Blue Ocean overnight ATS) into a single payload. We use this as the
    overnight fallback during 8pm-4am ET when Massive's lastTrade only
    sees the after-hours close.

    Free, no API key. ~15-min delay. Rate-limited generously enough that
    a 60s server-side cache per ticker is well within fair-use.

    Returned shape (when extended hours active):
      {
        last_price: float,       # extended price if available, else regular close
        day_pct:    float,       # combined regular + extended change %
        as_of:      ISO date,
        _extended:  bool,        # true when we returned the overnight price
        _ext_type:  str,         # "PostMarket" / "PreMarket" / etc
      }
    """
    try:
        import requests
    except ImportError:
        return None
    try:
        r = requests.get(
            "https://ql.stocktwits.com/batch",
            params={"symbols": ticker.upper()},
            headers={"User-Agent": "Mozilla/5.0 (Pounce/1.0)"},
            timeout=4,
        )
        if r.status_code != 200:
            return None
        body = r.json() or {}
        row = body.get(ticker.upper())
        if not row or row.get("Outcome") != "Success":
            return None

        regular_last = row.get("Last")
        ext_price = row.get("ExtendedHoursPrice")
        ext_pct = row.get("ExtendedHoursPercentChange")
        combined_pct = row.get("CombinedPercentChange")

        # Use extended price when present AND it's more recent than regular
        # close (i.e. we're after 4pm or before 9:30am next day).
        ext_dt = row.get("ExtendedHoursDateTime")
        regular_dt = row.get("DateTime")
        use_extended = bool(ext_price) and bool(ext_dt) and ext_dt > (regular_dt or "")

        last_price = float(ext_price) if use_extended else float(regular_last or 0)
        # CombinedPercentChange = regular session + after-hours combined.
        # When we're showing the extended price, the user wants total move
        # from yesterday's close — that's combined.
        day_pct = (
            float(combined_pct) if use_extended and combined_pct is not None
            else float(row.get("PercentChange") or 0)
        )
        as_of = row.get("PreviousCloseDate") or row.get("DateTime", "")[:10]
        return {
            "ticker":     ticker.upper(),
            "ok":         True,
            "last_price": round(last_price, 2),
            "day_pct":    round(day_pct, 3),
            "as_of":      as_of,
            "_source":    "stocktwits",
            "_extended":  use_extended,
            "_ext_type":  row.get("ExtendedHoursType") if use_extended else None,
        }
    except Exception as exc:
        log.debug("stocktwits quote failed for %s: %s", ticker, exc)
        return None


def _market_phase_et() -> str:
    """Cheap classifier — 'overnight' / 'regular' / 'closed'. Used to decide
    whether the overnight-fallback path is even worth trying."""
    try:
        from zoneinfo import ZoneInfo
        now = datetime.now(ZoneInfo("America/New_York"))
    except Exception:
        return "regular"
    if now.weekday() >= 5:
        return "closed"
    minutes = now.hour * 60 + now.minute
    if 4 * 60 <= minutes < 16 * 60:        # 4:00 AM – 4:00 PM
        return "regular"
    return "overnight"                      # 4:00 PM – 4:00 AM


def _quotes_from_massive(tickers: list[str]) -> dict[str, dict]:
    """Real-time quotes via the Massive bulk snapshot — unlimited calls, no
    Yahoo/yfinance rate limit ("Too Many Requests"). Returns
    {TICKER: {ticker, ok, last_price, day_pct, as_of, _source}} ONLY for the
    symbols Massive could price; the caller falls back for the rest.
    """
    from datetime import datetime, timezone
    out: dict[str, dict] = {}
    try:
        from sepa import prices as sepa_prices
        live = sepa_prices.bulk_live_prices([t.upper().strip() for t in tickers if t and t.strip()])
        as_of = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for t, bar in (live or {}).items():
            last = bar.get("price")
            if last is None:
                last = bar.get("last_trade_price")
            if last is None:
                continue
            prev = bar.get("prev_day_close")
            day_pct = bar.get("change_pct")
            if day_pct is None and prev:
                day_pct = (last - prev) / prev * 100.0
            out[t] = {
                "ticker": t, "ok": True,
                "last_price": round(float(last), 2),
                "day_pct": round(float(day_pct), 3) if day_pct is not None else 0.0,
                "as_of": as_of,
                "_source": "massive",
                "_extended": False,
            }
    except Exception as exc:
        log.debug("massive quotes failed: %s", exc)
    return out


@app.get("/quote/{ticker}")
async def quote_ticker(ticker: str):
    """Return last price + day-change % for one ticker. Cached 60s.

    During 4pm-4am ET (extended hours + overnight), prefers StockTwits'
    extended-hours feed which captures after-hours + Blue Ocean ATS
    overnight prints. yfinance daily bars only update at session close,
    so without this fallback the "Live" badge stalls at yesterday's
    close until 9:30am next day even when a stock has gapped 18%.
    """
    import time
    from datetime import datetime, timezone
    ticker = ticker.upper()
    now_ts = int(time.time())
    cached = _quote_cache.get(ticker)
    if cached and now_ts - cached[0] < _QUOTE_TTL:
        return JSONResponse(cached[1])

    phase = _market_phase_et()

    # Overnight path: scrape stocktwits.com FIRST for the live Blue Ocean
    # price (the only feed that has the 8pm-4am ATS prints), fall back
    # progressively if scrape fails or is slow:
    #   1. _stocktwits_scrape_quote → live overnight (~250KB HTML, ~1-2s)
    #   2. _stocktwits_quote        → batch endpoint (8pm extended close only)
    #   3. yfinance daily close     → final fallback
    if phase == "overnight":
        # Run scrape in a thread so we don't block the event loop on the
        # 1-2s HTML fetch (lets concurrent /quote calls proceed in parallel).
        scraped = await asyncio.to_thread(_stocktwits_scrape_quote, ticker)
        if scraped and scraped.get("ok"):
            _quote_cache[ticker] = (now_ts, scraped)
            return JSONResponse(scraped)
        # Scrape failed (timeout, structure changed, etc.) — try the
        # cheaper batch endpoint. Will return at most the 8pm post-market
        # close, but better than nothing during overnight.
        # Threaded — `_stocktwits_quote` uses sync `requests` and would
        # otherwise park the event loop on the overnight fallback path.
        st = await asyncio.to_thread(_stocktwits_quote, ticker)
        if st and st.get("ok"):
            _quote_cache[ticker] = (now_ts, st)
            return JSONResponse(st)

    # Primary intraday/extended-hours source: Massive (real-time, unlimited).
    # Replaces yfinance as the default so the Mac mini's server IP stops
    # tripping Yahoo's "Too Many Requests" rate limit. yfinance stays below as
    # the final fallback for anything Massive can't price.
    massive = await asyncio.to_thread(_quotes_from_massive, [ticker])
    if ticker in massive:
        _quote_cache[ticker] = (now_ts, massive[ticker])
        return JSONResponse(massive[ticker])

    # yfinance is fully sync — `fast_info` and `history()` both hit
    # the network synchronously. Push the whole block to the threadpool
    # so concurrent /quote requests don't serialize through a single
    # event loop. Single-threaded yfinance was the dominant tail
    # latency contributor before this change.
    def _yfinance_fetch() -> dict:
        try:
            import yfinance as yf
            t = symbols.yf_ticker(ticker)
            fi = t.fast_info
            last = fi.get("last_price") or fi.get("lastPrice")
            prev = fi.get("previous_close") or fi.get("previousClose")
            if last is None:
                # fast_info missed — fall back to history daily close.
                hist = t.history(period="5d", auto_adjust=False)
                if hist.empty:
                    return {"ticker": ticker, "ok": False, "reason": "no data"}
                last = float(hist["Close"].iloc[-1])
                prev = float(hist["Close"].iloc[-2]) if len(hist) >= 2 else last
                as_of = str(hist.index[-1])[:10]
                source_tag = "yfinance_history_fallback"
            else:
                last = float(last)
                prev = float(prev) if prev is not None else last
                as_of = datetime.now(timezone.utc).isoformat(timespec="seconds")
                source_tag = "yfinance_fast_info"
            day_pct = ((last - prev) / prev * 100.0) if prev else 0.0
            return {
                "ticker": ticker, "ok": True,
                "last_price": round(last, 2),
                "day_pct": round(day_pct, 3),
                "as_of": as_of,
                "_source": source_tag,
                "_extended": False,
            }
        except Exception as exc:
            return {"ticker": ticker, "ok": False, "reason": str(exc)}

    payload = await asyncio.to_thread(_yfinance_fetch)
    _quote_cache[ticker] = (now_ts, payload)
    return JSONResponse(payload)


@app.post("/quotes")
async def quote_batch(tickers: list[str]):
    """Bulk version — returns prices for many tickers at once.
    Used by pages that render lists (SEPA Movers, Top Wins, SEPA candidate cards).

    During 4pm-4am ET (overnight + after-hours), this endpoint uses
    StockTwits' batch feed first — ONE HTTP call per 40 symbols, including
    extended-hours / Blue Ocean overnight prints. Falls back to yfinance
    daily-bar download for any symbols StockTwits couldn't price.
    """
    import time
    from datetime import datetime, timezone
    out: dict[str, dict] = {}
    now_ts = int(time.time())
    fresh_needed: list[str] = []
    for t in tickers:
        t = t.upper().strip()
        if not t:
            continue
        cached = _quote_cache.get(t)
        if cached and now_ts - cached[0] < _QUOTE_TTL:
            out[t] = cached[1]
        else:
            fresh_needed.append(t)

    # Overnight pass — two-tier strategy so the SEPA list shows live
    # Blue Ocean prices like StockTwits' UI without hammering them:
    #
    #   1. CONCURRENT SCRAPE (10 workers) — gets live overnight prices
    #      for everything we have time for. This is the "real-time like
    #      StockTwits" feed the user explicitly asked for.
    #   2. BATCH FALLBACK — for any ticker the scrape couldn't price
    #      (timeout, structure mismatch), use the lighter ql.stocktwits.com
    #      batch endpoint which gives the 8pm post-market close (still
    #      fresher than yfinance's daily bars).
    if fresh_needed and _market_phase_et() == "overnight":
        # Cap scrape pool at 50 tickers per request so a giant SEPA bulk
        # call doesn't blow through StockTwits rate limits in one burst.
        scrape_targets = fresh_needed[:50]
        scrape_results = await _stocktwits_scrape_many(scrape_targets, max_concurrent=10)
        for t, payload in scrape_results.items():
            _quote_cache[t] = (now_ts, payload)
            out[t] = payload
        fresh_needed = [t for t in fresh_needed if t not in scrape_results]
        # Batch fallback for the rest. _stocktwits_batch is sync requests —
        # threaded so the overnight path doesn't park the loop on a
        # several-hundred-ms upstream call.
        if fresh_needed:
            st_results = await asyncio.to_thread(_stocktwits_batch, fresh_needed)
            for t, payload in st_results.items():
                _quote_cache[t] = (now_ts, payload)
                out[t] = payload
            fresh_needed = [t for t in fresh_needed if t not in st_results]

    # Primary source for everything still unpriced: Massive bulk snapshot —
    # ONE call for all symbols, real-time, unlimited (no Yahoo rate limit).
    if fresh_needed:
        massive = await asyncio.to_thread(_quotes_from_massive, fresh_needed)
        for t, payload in massive.items():
            _quote_cache[t] = (now_ts, payload)
            out[t] = payload
        fresh_needed = [t for t in fresh_needed if t not in massive]

    if fresh_needed:
        phase_now = _market_phase_et()
        # During regular market hours, yfinance daily bars lag intraday —
        # the SEPA card "Live" badge would freeze at yesterday's close
        # until 4pm. Use fast_info instead (live intraday last trade).
        # After close + pre-market, daily bars are correct and faster as
        # one batched call.
        #
        # The whole yfinance block is sync — fast_info and yf.download
        # both make blocking HTTP calls. Wrap in to_thread so this
        # batch endpoint stops being the dominant event-loop blocker
        # on the SEPA list pre-warm path.
        use_fast_info = (phase_now == "regular")
        symbols_for_thread = list(fresh_needed)

        def _yf_batch_fetch() -> dict[str, dict]:
            results: dict[str, dict] = {}
            try:
                import yfinance as yf
                if use_fast_info:
                    # ~8 tickers ≈ 1-2s total. yfinance pools connections
                    # under the hood, so this isn't N round trips end-to-end.
                    bundle = yf.Tickers(" ".join(symbols_for_thread))
                    for t in symbols_for_thread:
                        try:
                            tk = bundle.tickers.get(t)
                            if tk is None:
                                results[t] = {"ticker": t, "ok": False, "reason": "no ticker"}
                                continue
                            fi = tk.fast_info
                            last = fi.get("last_price") or fi.get("lastPrice")
                            prev = fi.get("previous_close") or fi.get("previousClose")
                            if last is None:
                                results[t] = {"ticker": t, "ok": False, "reason": "no live price"}
                                continue
                            last = float(last)
                            prev = float(prev) if prev is not None else last
                            day_pct = ((last - prev) / prev * 100.0) if prev else 0.0
                            results[t] = {
                                "ticker": t, "ok": True,
                                "last_price": round(last, 2),
                                "day_pct": round(day_pct, 3),
                                "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                "_source": "yfinance_fast_info",
                                "_extended": False,
                            }
                        except Exception:
                            results[t] = {"ticker": t, "ok": False, "reason": "parse"}
                else:
                    data = yf.download(symbols_for_thread, period="5d", group_by="ticker",
                                       progress=False, auto_adjust=False)
                    for t in symbols_for_thread:
                        try:
                            if len(symbols_for_thread) == 1:
                                sub = data
                            else:
                                sub = data[t]
                            sub = sub.dropna(subset=["Close"])
                            if sub.empty:
                                results[t] = {"ticker": t, "ok": False, "reason": "no data"}
                            else:
                                last = float(sub["Close"].iloc[-1])
                                prev = float(sub["Close"].iloc[-2]) if len(sub) >= 2 else last
                                day_pct = ((last - prev) / prev * 100.0) if prev else 0.0
                                results[t] = {"ticker": t, "ok": True,
                                              "last_price": round(last, 2),
                                              "day_pct": round(day_pct, 3),
                                              "as_of": str(sub.index[-1])[:10],
                                              "_source": "yfinance_history"}
                        except Exception:
                            results[t] = {"ticker": t, "ok": False, "reason": "parse"}
            except Exception as exc:
                for t in symbols_for_thread:
                    results[t] = {"ticker": t, "ok": False, "reason": str(exc)}
            return results

        # Run the whole sync yfinance pass off the event loop.
        yf_results = await asyncio.to_thread(_yf_batch_fetch)
        for t, payload in yf_results.items():
            if payload.get("ok"):
                _quote_cache[t] = (now_ts, payload)
            out[t] = payload
    return JSONResponse({"quotes": out})


@app.get("/learning/ticker/{ticker}")
async def learning_ticker(ticker: str, limit: int = Query(50, ge=1, le=500)):
    """Every observation for one ticker — drill-in view."""
    from learning.observations import _get_db
    db = _get_db()
    if db is None:
        return JSONResponse({"ok": False, "reason": "db unavailable"})
    rows = list(db.signal_observations.find(
        {"ticker": ticker.upper(),
         "status": {"$in": ["hit", "miss", "partial", "pending"]}},
        projection={"_id": 0},
    ).sort("ts", -1).limit(limit))
    summary = {
        "n": len(rows),
        "hits": sum(1 for r in rows if r["status"] == "hit"),
        "partials": sum(1 for r in rows if r["status"] == "partial"),
        "misses": sum(1 for r in rows if r["status"] == "miss"),
        "pending": sum(1 for r in rows if r["status"] == "pending"),
    }
    if summary["n"] - summary["pending"] > 0:
        summary["hit_rate"] = summary["hits"] / (summary["n"] - summary["pending"])
    return JSONResponse({"ticker": ticker.upper(), "summary": summary, "rows": rows})


@app.post("/learning/backfill")
async def learning_backfill(max_tickers: int = Query(500, ge=1, le=5000)):
    """One-shot retroactive grade against existing SEPA snapshots."""
    from learning import backfill
    result = backfill.backfill_sepa(max_tickers=max_tickers)
    return JSONResponse(result)


@app.post("/learning/resolve")
async def learning_resolve(limit: int = Query(500, ge=1, le=5000)):
    """Manually trigger the resolver (normally runs hourly via cron)."""
    from learning import resolver
    return JSONResponse(resolver.resolve_pending(limit=limit))


@app.post("/learning/calibrate")
async def learning_calibrate(snapshot: bool = Query(False)):
    """Manually trigger the calibrator (normally runs daily via cron)."""
    from learning import calibrator
    return JSONResponse(calibrator.aggregate(snapshot=snapshot))


@app.get("/sepa/position-lens/{symbol}")
async def sepa_position_lens(
    symbol: str,
    entry: float = Query(..., gt=0, description="Your average entry price per share"),
    shares: Optional[float] = Query(None, ge=0, description="Optional share count for $ P&L"),
    stop: Optional[float] = Query(None, gt=0, description="Optional override for your actual stop"),
):
    """Hold/Sell verdict for an existing position. Reuses sell_signals +
    stage classifier + trade_plan from the latest scan to answer "what
    should I do today?" given my entry + size — different question than
    the SEPA composite score (which is for fresh buyers).
    """
    from sepa import position_lens
    return JSONResponse(
        await asyncio.to_thread(
            position_lens.evaluate, symbol, entry,
            shares=shares, user_stop=stop,
        )
    )


@app.post("/sepa/position-plan")
async def sepa_position_plan(entry: float = Query(...),
                              stop: float = Query(...),
                              account_size: float = Query(...),
                              risk_per_trade_pct: float = Query(1.0),
                              max_stop_pct: float = Query(10.0)):
    plan = sepa_risk.plan_position(entry, stop, account_size,
                                    risk_per_trade_pct, max_stop_pct)
    if not plan:
        raise HTTPException(400, "invalid inputs")
    return JSONResponse(plan.to_dict())


