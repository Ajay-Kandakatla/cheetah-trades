/* useLiveQuote — SSE-driven price hook.
 *
 * Replaces the per-component fetch('/quote/<sym>') pattern with:
 *   1. Initial HTTP prefill so first render has data immediately
 *      (SSE pushes only when prices actually change — first paint
 *      shouldn't have to wait for the next tick).
 *   2. Subscription to the `quote.update` SSE event for live updates.
 *   3. registerSymbolInterest(...) so the backend adds the ticker
 *      to its Finnhub WS feed if it isn't already streaming.
 *
 * Side benefits vs. the old useQuote:
 *   - SEPA list with N cards = 1 SSE connection + 1 batch subscribe POST
 *     instead of N independent GET /quote requests racing the 6-per-
 *     origin browser cap.
 *   - When you flip back to the SEPA list after closing a ticker page,
 *     prices are already current — no "loading" flash.
 */
import { useEffect, useRef, useState } from 'react';
import { API } from '../lib/apiBase';
import { subscribe as busSubscribe, registerSymbolInterest, type BusEvent } from '../lib/eventBus';

export type LiveQuote = {
  symbol:      string;
  ok:          boolean;
  last_price?: number | null;
  day_pct?:    number | null;
  as_of?:      string | null;
  _source?:    string | null;
  _extended?:  boolean;
  _ext_type?:  string | null;
};

// Shared in-memory cache so multiple components requesting the same
// symbol piggyback on one HTTP prefill + one SSE handler. Cleared only
// on tab reload (intentional — SSE keeps it fresh).
const _quoteState = new Map<string, LiveQuote>();
const _prefillInFlight = new Map<string, Promise<void>>();
const PREFILL_TTL_MS = 60_000;
const _prefillAt = new Map<string, number>();

// Concurrency cap for per-card prefill GETs. Under the broad universe the
// SEPA list can mount 500+ cards at once; without a cap, each card's
// prefillOnce fires fetch('/quote/<sym>') simultaneously and the browser
// trips net::ERR_INSUFFICIENT_RESOURCES (it ran out of connection slots).
// We queue them so at most MAX_CONCURRENT_PREFILL are in flight; the rest
// wait their turn. The bulk POST /quotes path still covers the top of the
// list fast — this just keeps the stragglers from flooding. (2026-05-30)
const MAX_CONCURRENT_PREFILL = 6;

// 2026-12-06 BUG 1 ("fix those bugs.."): overnight the quote path served
// `last_price 0.0`. A response whose price is a number <= 0 (or not finite)
// is no price: it never replaces a cached quote, and with nothing cached it
// is stored as a miss (`ok: false`, `last_price: null`) — never as $0.00.
function _isNonPositivePrice(v: unknown): boolean {
  return typeof v === 'number' && !(Number.isFinite(v) && v > 0);
}
let _activePrefills = 0;
const _prefillWaiters: Array<() => void> = [];

function _acquirePrefillSlot(): Promise<void> {
  if (_activePrefills < MAX_CONCURRENT_PREFILL) {
    _activePrefills += 1;
    return Promise.resolve();
  }
  return new Promise<void>((resolve) => _prefillWaiters.push(resolve));
}
function _releasePrefillSlot() {
  const next = _prefillWaiters.shift();
  if (next) {
    next();                 // hand the slot straight to the next waiter
  } else {
    _activePrefills = Math.max(0, _activePrefills - 1);
  }
}

async function prefillOnce(symbol: string) {
  const at = _prefillAt.get(symbol) || 0;
  if (Date.now() - at < PREFILL_TTL_MS) return;
  let inflight = _prefillInFlight.get(symbol);
  if (inflight) return inflight;
  inflight = (async () => {
    // Gate the actual network call behind the concurrency limiter. The
    // dedup above already prevents duplicate symbols; this bounds the TOTAL
    // number of simultaneous GETs.
    await _acquirePrefillSlot();
    try {
      const r = await fetch(`${API}/quote/${encodeURIComponent(symbol)}`);
      const j: LiveQuote = await r.json();
      // Don't clobber a fresher SSE-pushed quote with the HTTP fallback.
      const cur = _quoteState.get(symbol);
      if (_isNonPositivePrice(j?.last_price)) {
        if (!cur) _quoteState.set(symbol, { ...j, ok: false, last_price: null, _source: 'http_prefill' });
      } else if (!cur || (cur._source && cur._source.startsWith('http'))) {
        _quoteState.set(symbol, { ...j, _source: 'http_prefill' });
      }
      _prefillAt.set(symbol, Date.now());
    } catch {
      // Swallow — SSE will eventually deliver something. No state update.
    } finally {
      _releasePrefillSlot();
      _prefillInFlight.delete(symbol);
    }
  })();
  _prefillInFlight.set(symbol, inflight);
  return inflight;
}

/** Bulk-prefill the client quote cache from one POST /quotes call.
 *
 *  Call this from any page that knows up-front which N symbols will
 *  render (SEPA list, watchlist, portfolio). Per-card useLiveQuote
 *  will then find the symbol already seeded and skip its individual
 *  GET /quote/<sym>. Combined with /events/subscribe, this drops the
 *  SEPA list from N+1 HTTP requests to 2 (bulk prices + bulk subscribe),
 *  plus the single SSE stream.
 *
 *  Best-effort — failures are swallowed and the per-card prefill path
 *  remains as a fallback.
 */
export async function prefillBulkQuotes(symbols: string[]): Promise<void> {
  if (!symbols.length) return;
  const list = Array.from(new Set(
    symbols.map(s => (s || '').toUpperCase().trim()).filter(Boolean),
  )).slice(0, 300);
  if (!list.length) return;
  try {
    const r = await fetch(`${API}/quotes`, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify(list),
    });
    if (!r.ok) return;
    const j: { quotes?: Record<string, any> } = await r.json();
    const now = Date.now();
    for (const sym of list) {
      const q = j.quotes?.[sym];
      if (!q) continue;
      // Don't overwrite an SSE-pushed value that may already be newer
      // (e.g. user navigated away and back; SSE kept updating in
      // background, bulk POST is now stale).
      const cur = _quoteState.get(sym);
      if (cur && cur._source === 'sse') continue;
      if (_isNonPositivePrice(q.last_price)) {
        if (!cur) {
          _quoteState.set(sym, {
            symbol:     sym,
            ok:         false,
            last_price: null,
            day_pct:    null,
            as_of:      q.as_of,
            _source:    'http_bulk_prefill',
            _extended:  q._extended ?? false,
            _ext_type:  q._ext_type ?? null,
          });
        }
        _prefillAt.set(sym, now);
        continue;
      }
      _quoteState.set(sym, {
        symbol:     sym,
        ok:         q.ok ?? (q.last_price != null),
        last_price: q.last_price,
        day_pct:    q.day_pct,
        as_of:      q.as_of,
        _source:    'http_bulk_prefill',
        _extended:  q._extended ?? false,
        _ext_type:  q._ext_type ?? null,
      });
      // Block per-card prefillOnce for the next TTL window.
      _prefillAt.set(sym, now);
    }
  } catch {
    // Swallow — per-card fallback covers us.
  }
}

/** Convert a `quote.update` SSE payload into the LiveQuote shape that
 *  components already know how to render. The backend sends `price`
 *  + `prev_close`; useQuote consumers expect `last_price` + `day_pct`. */
export function getCachedQuote(symbol: string): LiveQuote | null {
  return _quoteState.get((symbol || '').toUpperCase()) ?? null;
}

export function payloadToQuote(payload: any): LiveQuote | null {
  if (!payload || typeof payload !== 'object') return null;
  const symbol = String(payload.symbol || '').toUpperCase();
  if (!symbol) return null;
  // A price <= 0 (or not finite) is no price → ok false, last_price null.
  const price = typeof payload.price === 'number' && Number.isFinite(payload.price)
    && payload.price > 0 ? payload.price : null;
  const prev  = typeof payload.prev_close === 'number' ? payload.prev_close : null;
  const dayPct = (price != null && prev) ? ((price - prev) / prev) * 100 : null;
  return {
    symbol,
    ok:         price != null,
    last_price: price,
    day_pct:    dayPct,
    as_of:      payload.ts ? new Date(payload.ts * 1000).toISOString() : null,
    _source:    payload.source || 'sse',
    _extended:  false,
  };
}

export function useLiveQuote(ticker: string | null | undefined): LiveQuote | null {
  const [quote, setQuote] = useState<LiveQuote | null>(() => {
    if (!ticker) return null;
    return _quoteState.get(ticker.toUpperCase()) ?? null;
  });
  const symRef = useRef<string | null>(null);

  useEffect(() => {
    if (!ticker) {
      symRef.current = null;
      return;
    }
    const s = ticker.toUpperCase();
    symRef.current = s;

    // 1. Tell backend we want live updates for this symbol.
    registerSymbolInterest([s]);

    // 2. Show whatever the cache has immediately (could be stale from a
    //    previous mount; SSE will overwrite within a tick).
    const cached = _quoteState.get(s);
    if (cached) setQuote(cached);

    // 3. Prefill via HTTP so we don't render blank while waiting for
    //    the next price tick. Cheap — server keeps a 60s cache.
    prefillOnce(s).then(() => {
      if (symRef.current !== s) return;          // unmounted before resolve
      const after = _quoteState.get(s);
      if (after) setQuote(after);
    });

    // 4. Subscribe to live updates. Filters by symbol so the bus's
    //    broadcast-everyone-then-filter strategy stays cheap on the
    //    receive side.
    const off = busSubscribe('quote.update', (evt: BusEvent) => {
      const lq = payloadToQuote(evt.payload);
      if (!lq) return;
      if (lq.symbol !== s) return;
      // A priceless tick (price <= 0) never replaces a cached quote.
      if (!lq.ok && _quoteState.has(s)) return;
      _quoteState.set(s, lq);
      if (symRef.current === s) setQuote(lq);
    });

    // 5. Safety net (2026-06-11: "these are not realtime") — if the SSE
    //    stream silently dies, the price would freeze at the prefill value
    //    forever. Re-run the HTTP prefill every 30s; prefillOnce's own 60s
    //    TTL + concurrency cap keep this cheap, and SSE-sourced values are
    //    never clobbered by older HTTP ones.
    const fallback = setInterval(() => {
      _prefillAt.delete(s);              // allow a refetch past the TTL gate
      prefillOnce(s).then(() => {
        if (symRef.current !== s) return;
        const after = _quoteState.get(s);
        if (after) setQuote(after);
      });
    }, 30_000);

    return () => {
      off();
      clearInterval(fallback);
      symRef.current = null;
    };
  }, [ticker]);

  return quote;
}
