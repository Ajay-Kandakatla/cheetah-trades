/* 🏷 useGgTapeTags — GET /chart-maps/gajjala/tape-tags?symbols=A,B,C, batched (2026-12-10, spec tapetags §3.7, WP fe-tags;
 * the useSsr.ts shape).
 *
 * Ajay 2026-12-10: "Yes please dd these love it", then "May be add tags".
 *
 * Every mounted tag drops its symbol into a module queue; the queue flushes on a MICROTASK, so every tag of one commit
 * lands in ONE GET. Chunks of GG_TAPE_CHUNK, which must equal the served `max_symbols` (backend MAP_MAX_SYMBOLS).
 * - A symbol in flight is never re-queued.
 * - An entry's life = Math.min(GG_TAPE_TTL_MS, the served ttl_sec · 1000).
 * - Fail quiet: a failed GET, a body that is not JSON, or an odd shape → no rows (that entry lives GG_TAPE_TTL_MS).
 * - LATCH: a served state `owner_only` or `off` → nothing is asked again for the page life; every tag reads null.
 * Display only — no timer, no sort, no filter.
 * Rev 2 (spec tapetap §3.7 [C2]): the row is 🅿️ only, and the hit carries the batched payload's `session` — the
 * on-tap read (useGgTapeRead) is drawn only while its own session equals this one. */
import { useEffect, useState } from 'react';
import { API } from '../lib/apiBase';
import { GG_TAPE_PATH, parseGgTapeTags, type GgTapeRow } from '../lib/ggTapeTags';

/** Must equal backend short_interest/read.py MAP_MAX_SYMBOLS (the served `max_symbols`). */
export const GG_TAPE_CHUNK = 200;
export const GG_TAPE_TTL_MS = 300000;

type Entry = { at: number; lifeMs: number; row: GgTapeRow | null; session: string | null };

export type GgTapeHit = { row: GgTapeRow | null; session: string | null };

const cache = new Map<string, Entry>();
const pending = new Set<string>();
const inflight = new Set<string>();
const mounted = new Map<string, number>();
const listeners = new Set<() => void>();
let flushQueued = false;
let latched = false;
let gen = 0;

function notifyAll() {
  listeners.forEach((fn) => fn());
}

/** Tests only — the module cache (and the latch) outlive a test's render. */
export function _resetGgTapeTagsCache(): void {
  gen += 1;
  cache.clear();
  pending.clear();
  inflight.clear();
  flushQueued = false;
  latched = false;
}

const expired = (e: Entry | undefined, now: number): boolean => e == null || now - e.at >= e.lifeMs;

function lifeOf(ttlSec: number | null): number {
  if (ttlSec == null || !(ttlSec > 0)) return GG_TAPE_TTL_MS;
  return Math.min(GG_TAPE_TTL_MS, ttlSec * 1000);
}

function fetchChunk(symbols: string[]) {
  const mine = gen;
  symbols.forEach((s) => inflight.add(s));
  Promise.resolve()
    .then(() => fetch(`${API}${GG_TAPE_PATH}?symbols=${encodeURIComponent(symbols.join(','))}`))
    .then((r) => (r && r.ok ? r.json() : Promise.reject(new Error(String(r?.status)))))
    .then((j: unknown) => {
      if (mine !== gen) return;
      const p = parseGgTapeTags(j);
      if (p.kind === 'latch') {
        latched = true;
        cache.clear();
        return;
      }
      if (p.kind === 'bad') throw new Error('not a tape-tags payload');
      const now = Date.now();
      const lifeMs = lifeOf(p.payload.ttl_sec);
      for (const s of symbols) {
        cache.set(s, { at: now, lifeMs, row: p.payload.rows[s] ?? null, session: p.payload.session });
      }
    })
    .catch(() => {
      if (mine !== gen) return;
      const now = Date.now();
      for (const s of symbols) cache.set(s, { at: now, lifeMs: GG_TAPE_TTL_MS, row: null, session: null });
    })
    .finally(() => {
      if (mine !== gen) return;
      symbols.forEach((s) => inflight.delete(s));
      notifyAll();
    });
}

function flush() {
  if (latched) { pending.clear(); return; }
  const now = Date.now();
  const want = new Set<string>();
  pending.forEach((s) => { if (mounted.has(s) && expired(cache.get(s), now)) want.add(s); });
  pending.clear();
  mounted.forEach((_n, s) => { if (expired(cache.get(s), now)) want.add(s); });
  const list = Array.from(want).filter((s) => !inflight.has(s));
  for (let i = 0; i < list.length; i += GG_TAPE_CHUNK) fetchChunk(list.slice(i, i + GG_TAPE_CHUNK));
}

function queueFlush() {
  if (flushQueued || latched) return;
  flushQueued = true;
  const mine = gen;
  Promise.resolve().then(() => {
    if (mine !== gen) return;
    flushQueued = false;
    flush();
  });
}

function useTick() {
  const [, setTick] = useState(0);
  useEffect(() => {
    const onUpdate = () => setTick((t) => t + 1);
    listeners.add(onUpdate);
    return () => { listeners.delete(onUpdate); };
  }, []);
}

const NONE: GgTapeHit = { row: null, session: null };

/** The served 🅿️ row of one symbol + the batched session; `row` null = nothing to draw (loading, not served, failed,
 *  or latched off), and then `session` is null too. */
export function useGgTapeTags(symbol: string): GgTapeHit {
  const sym = (symbol || '').trim().toUpperCase();
  useTick();

  useEffect(() => {
    if (!sym) return undefined;
    mounted.set(sym, (mounted.get(sym) ?? 0) + 1);
    return () => {
      const n = (mounted.get(sym) ?? 0) - 1;
      if (n > 0) mounted.set(sym, n);
      else mounted.delete(sym);
    };
  }, [sym]);

  useEffect(() => {
    if (!sym || latched || inflight.has(sym)) return;
    if (!expired(cache.get(sym), Date.now())) return;
    pending.add(sym);
    queueFlush();
  });

  if (latched || !sym) return NONE;
  const hit = cache.get(sym);
  if (!hit || !hit.row) return NONE;
  return { row: hit.row, session: hit.session };
}
