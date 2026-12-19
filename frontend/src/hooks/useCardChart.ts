/* useCardChart — the served 1-year tile for one /sepa card (2026-12-18; spec docs/sepa/sepa_card_charts_2026_12_18.md).
 *
 * Module cache + batch queue, modelled on useAnalystMap: every card in view drops its symbol into one pending set; a
 * short wait (CARD_CHART_FLUSH_MS) flushes the set in chunks as GET /chart-maps/card-charts?symbols=A,B,C. A symbol is asked for only
 * while at least one mounted hook wants it — a card that leaves view (or unmounts) before the flush is not in the
 * request.
 *
 * States, per asked symbol on a 200:
 *   ok    — the served tile passes validServedTile;
 *   empty — the server lists the symbol in `missing` (no cached frame): the ONLY "no price history" case;
 *   error — anything else (`failed`, a tile that fails validation, the symbol in none of the lists), and every symbol
 *           of a chunk whose request fails (network, non-200 incl. 503, a body that is not an object).
 * `error` is re-asked after CARD_CHART_RETRY_MS by the mounted hooks' own timer. A symbol that already holds an `ok`
 * tile keeps it — and `state: 'ok'` — while a re-fetch after the TTL is in flight and after that re-fetch fails: the
 * drawn chart is never replaced by `loading` or `error`. */
import { useEffect, useState } from 'react';
import { API } from '../lib/apiBase';
import { validServedTile, type ServedCardTile } from '../lib/sepaCardChart';

/** Symbols per request (about 0.2 s measured for 12). */
export const CARD_CHART_CHUNK = 12;
/** = useAnalystMap FLUSH_MS. */
export const CARD_CHART_FLUSH_MS = 60;
/** = useAnalystMap TTL_MS. */
export const CARD_CHART_TTL_MS = 10 * 60 * 1000;
/** = useAnalystMap RETRY_MS. */
export const CARD_CHART_RETRY_MS = 60 * 1000;
/** Tiles kept in memory (about 39 KB of JSON each). */
export const CARD_CHART_CACHE_MAX = 120;

export type CardChartState = 'idle' | 'loading' | 'ok' | 'empty' | 'error';

type Entry = {
  state: 'ok' | 'empty' | 'error';
  tile: ServedCardTile | null;
  full: number | null;
  /** Epoch ms after which the symbol may be asked for again (TTL for ok / empty, RETRY after a failure). */
  next: number;
};

const cache = new Map<string, Entry>();
const inflight = new Set<string>();
const pending = new Set<string>();
const wants = new Map<string, number>();
const listeners = new Map<string, Set<() => void>>();
let flushTimer: ReturnType<typeof setTimeout> | null = null;

function isObj(v: unknown): v is Record<string, unknown> {
  return v != null && typeof v === 'object' && !Array.isArray(v);
}

function wanted(sym: string): boolean {
  return (wants.get(sym) ?? 0) > 0;
}

function notify(sym: string) {
  listeners.get(sym)?.forEach((fn) => fn());
}

/** Over the cap: drop the oldest entries no mounted hook wants; a wanted one is never dropped. */
function evict() {
  if (cache.size <= CARD_CHART_CACHE_MAX) return;
  for (const key of Array.from(cache.keys())) {
    if (cache.size <= CARD_CHART_CACHE_MAX) break;
    if (wanted(key) || inflight.has(key)) continue;
    cache.delete(key);
    notify(key);
  }
}

function put(sym: string, e: Entry) {
  cache.delete(sym);          // re-insert: insertion order is the age order eviction reads
  cache.set(sym, e);
}

function fail(sym: string, now: number) {
  const prev = cache.get(sym);
  if (prev && prev.state === 'ok' && prev.tile) {
    put(sym, { ...prev, next: now + CARD_CHART_RETRY_MS });
  } else {
    put(sym, { state: 'error', tile: null, full: prev?.full ?? null, next: now + CARD_CHART_RETRY_MS });
  }
}

function settle(symbols: string[], body: unknown) {
  const now = Date.now();
  if (!isObj(body)) {
    symbols.forEach((s) => fail(s, now));
    return;
  }
  const tiles = isObj(body.tiles) ? body.tiles : {};
  const missing = new Set(
    (Array.isArray(body.missing) ? body.missing : [])
      .filter((s): s is string => typeof s === 'string')
      .map((s) => s.toUpperCase()),
  );
  const full = typeof body.bars === 'number' && Number.isFinite(body.bars) && body.bars > 0 ? body.bars : null;
  for (const s of symbols) {
    const tile = validServedTile(tiles[s]);
    if (tile) put(s, { state: 'ok', tile, full, next: now + CARD_CHART_TTL_MS });
    else if (missing.has(s)) put(s, { state: 'empty', tile: null, full, next: now + CARD_CHART_TTL_MS });
    else fail(s, now);
  }
}

function fetchChunk(symbols: string[]) {
  symbols.forEach((s) => inflight.add(s));
  fetch(`${API}/chart-maps/card-charts?symbols=${encodeURIComponent(symbols.join(','))}`)
    .then((r) => (r && r.ok ? r.json() : Promise.reject(new Error(String(r?.status)))))
    .then(
      (body: unknown) => settle(symbols, body),
      () => { const now = Date.now(); symbols.forEach((s) => fail(s, now)); },
    )
    .catch(() => { const now = Date.now(); symbols.forEach((s) => fail(s, now)); })
    .finally(() => {
      symbols.forEach((s) => inflight.delete(s));
      evict();
      symbols.forEach(notify);
    });
}

function scheduleFlush() {
  if (flushTimer != null) return;
  flushTimer = setTimeout(() => {
    flushTimer = null;
    const ask = Array.from(pending).filter((s) => wanted(s) && !inflight.has(s));
    pending.clear();
    for (let i = 0; i < ask.length; i += CARD_CHART_CHUNK) {
      fetchChunk(ask.slice(i, i + CARD_CHART_CHUNK));
    }
  }, CARD_CHART_FLUSH_MS);
}

function ask(sym: string) {
  if (!wanted(sym)) return;
  const e = cache.get(sym);
  if (e && Date.now() < e.next) return;
  if (inflight.has(sym) || pending.has(sym)) return;
  pending.add(sym);
  scheduleFlush();
}

function want(sym: string) {
  wants.set(sym, (wants.get(sym) ?? 0) + 1);
}

function unwant(sym: string) {
  const n = (wants.get(sym) ?? 0) - 1;
  if (n > 0) { wants.set(sym, n); return; }
  wants.delete(sym);
  pending.delete(sym);
}

export function useCardChart(symbol: string, enabled: boolean):
  { state: CardChartState; tile: ServedCardTile | null; fullBars: number | null } {
  const sym = (symbol || '').trim().toUpperCase();
  const [, setTick] = useState(0);

  useEffect(() => {
    if (!sym) return;
    const fn = () => setTick((t) => t + 1);
    let set = listeners.get(sym);
    if (!set) { set = new Set(); listeners.set(sym, set); }
    set.add(fn);
    return () => {
      const s = listeners.get(sym);
      if (!s) return;
      s.delete(fn);
      if (s.size === 0) listeners.delete(sym);
    };
  }, [sym]);

  useEffect(() => {
    if (!sym || !enabled) return;
    want(sym);
    ask(sym);
    return () => unwant(sym);
  }, [sym, enabled]);

  const entry = sym ? cache.get(sym) : undefined;
  const next = entry?.next ?? null;

  // The re-ask timer: an error after CARD_CHART_RETRY_MS, an ok / empty tile after the TTL — only while wanted.
  useEffect(() => {
    if (!sym || !enabled || next == null) return;
    const id = setTimeout(() => ask(sym), Math.max(0, next - Date.now()));
    return () => clearTimeout(id);
  }, [sym, enabled, next]);

  if (!entry) return { state: enabled && sym ? 'loading' : 'idle', tile: null, fullBars: null };
  return { state: entry.state, tile: entry.state === 'ok' ? entry.tile : null, fullBars: entry.full };
}

export function __resetCardChartsForTest(): void {
  cache.clear();
  inflight.clear();
  pending.clear();
  wants.clear();
  listeners.clear();
  if (flushTimer != null) clearTimeout(flushTimer);
  flushTimer = null;
}
