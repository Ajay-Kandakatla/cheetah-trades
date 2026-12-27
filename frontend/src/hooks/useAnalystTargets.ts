/* 🔭 useAnalystTargets — GET /chart-maps/analyst-targets/map?symbols=A,B,C (bulk), batched (2026-12-27, spec §3.6, WP-3).
 *
 * Ajay: "Also to explosive growth and High BETA and BNF and all the other tabs add the actual analyst rating." One 🔭 chip
 * per name on every board, so a board must cost ONE request, never one per name.
 *
 * The useShortInterest pattern without its follow-up re-ask: each chip drops its symbol into a module-level pending set, a
 * short wait flushes the set in chunks of AT_CHUNK (= the backend's MAP_MAX_SYMBOLS, contract). A failed request is
 * cached with `failed: true` and back-dated, so a later mount asks again after AT_RETRY_MS; an older good read is kept.
 * No timer re-asks a mounted chip. The route reads our own store only; nothing here starts a provider read. */
import { useEffect, useState } from 'react';
import { API } from '../lib/apiBase';
import { parseAtMap, type AtBadge } from '../lib/analystTargets';

export const AT_FLUSH_MS = 60;
/** Must equal backend analyst_targets/tab.py MAP_MAX_SYMBOLS (contract). */
export const AT_CHUNK = 200;
export const AT_TTL_MS = 600000;
export const AT_RETRY_MS = 60000;

const cache = new Map<string, { at: number; read: AtBadge | null; failed?: boolean }>();
const inflight = new Set<string>();
const pending = new Set<string>();
let flushTimer: ReturnType<typeof setTimeout> | null = null;
const listeners = new Set<() => void>();

function notifyAll() {
  listeners.forEach((fn) => fn());
}

/** Tests only — the module cache outlives a test's render. */
export function _resetAnalystTargetsCache(): void {
  cache.clear();
  inflight.clear();
  pending.clear();
  if (flushTimer != null) clearTimeout(flushTimer);
  flushTimer = null;
}

function fetchChunk(symbols: string[]) {
  symbols.forEach((s) => inflight.add(s));
  // Promise.resolve().then: a stub fetch that THROWS synchronously becomes a rejection here, never an uncaught error.
  Promise.resolve()
    .then(() => fetch(`${API}/chart-maps/analyst-targets/map?symbols=${encodeURIComponent(symbols.join(','))}`))
    .then((r) => (r && r.ok ? r.json() : Promise.reject(new Error(String(r?.status)))))
    .then((j: unknown) => {
      const now = Date.now();
      const got = parseAtMap(j);
      for (const s of symbols) cache.set(s, { at: now, read: got[s] ?? null });
    })
    .catch(() => {
      // Fail quiet: the chip renders nothing. Back-date so a later mount retries after AT_RETRY_MS; a good read stays.
      const at = Date.now() - AT_TTL_MS + AT_RETRY_MS;
      for (const s of symbols) {
        const hit = cache.get(s);
        if (!hit) cache.set(s, { at, read: null, failed: true });
        else cache.set(s, { ...hit, at: Math.max(hit.at, at) });
      }
    })
    .finally(() => {
      symbols.forEach((s) => inflight.delete(s));
      notifyAll();
    });
}

function scheduleFlush() {
  if (flushTimer != null) return;
  flushTimer = setTimeout(() => {
    flushTimer = null;
    const want: string[] = [];
    pending.forEach((s) => {
      const hit = cache.get(s);
      const fresh = hit != null && Date.now() - hit.at < AT_TTL_MS;
      if (!fresh && !inflight.has(s)) want.push(s);
    });
    pending.clear();
    for (let i = 0; i < want.length; i += AT_CHUNK) fetchChunk(want.slice(i, i + AT_CHUNK));
  }, AT_FLUSH_MS);
}

/** The served badge of one symbol. `read` null = nothing to print (loading, failed or malformed); `loaded` = the cache
 *  holds an entry; `failed` = that entry is a failed request, not an answer. */
export function useAnalystTargets(symbol: string): { read: AtBadge | null; loaded: boolean; failed: boolean } {
  const sym = (symbol || '').trim().toUpperCase();
  const [, setTick] = useState(0);

  useEffect(() => {
    const onUpdate = () => setTick((t) => t + 1);
    listeners.add(onUpdate);
    return () => { listeners.delete(onUpdate); };
  }, []);

  useEffect(() => {
    if (!sym) return;
    const hit = cache.get(sym);
    if (hit && Date.now() - hit.at < AT_TTL_MS) return;
    if (inflight.has(sym) || pending.has(sym)) return;
    pending.add(sym);
    scheduleFlush();
  }, [sym]);

  const hit = sym ? cache.get(sym) : undefined;
  return { read: hit?.read ?? null, loaded: hit != null, failed: hit?.failed === true };
}
