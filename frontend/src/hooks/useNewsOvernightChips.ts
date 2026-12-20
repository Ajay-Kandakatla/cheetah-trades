/* 📰 useNewsOvernightChips — ONE GET of /chart-maps/news/overnight/chips per page, shared by every SEPA card
 * (2026-12-20, spec news_track §3.4 [fixed: C8]).
 *
 * Ajay 2026-12-20: "During our scan for all stocks use this new results to have a bullish or bearish sentiment and also
 * maintaing a track record... of if the reaction is actual winrate"
 *
 * The route is owner only (stealth 404, H15 READERS); the FE mirrors it with NO_OWNER_ONLY + the CACHED /auth/me answer
 * (hooks/userCache — never hooks/useUser, which 61 test files mock with only useCurrentUser; never a fetch of its own).
 * A non-owner never asks. Module state is shared by every mounted chip: one in-flight request, one map, one listener set
 * read through useSyncExternalStore (the useShortInterest house pattern: a board of N cards costs ONE request).
 *
 * When it asks: allowed · not gated · not failed · nothing in flight · never asked yet, or older than the SERVED
 * refresh_sec (this file types no interval). Answers:
 *   - 200 + an object body → the parsed map, the served interval, the clock; a failure flag clears.
 *   - 404 → the gate's answer: an empty map, LATCHED until a page reload (never asked again).
 *   - anything else (a non-ok status, a throw, a body that is not an object) → `failed`; the older map and its clock stay
 *     on screen. No retry while a chip stays mounted (no loop); when the LAST chip unmounts the flag clears, so the next
 *     mount asks once more (a 502 during a deploy does not blank the chips for the life of the tab). */
import { useEffect, useSyncExternalStore } from 'react';
import { API } from '../lib/apiBase';
import { NO_OWNER_ONLY } from '../lib/newsOvernight';
import { NOC_PATH, parseNocMap, type NocChip } from '../lib/newsOvernightChip';
import { useCachedUser } from './userCache';

type State = {
  at: number;
  map: Record<string, NocChip>;
  refreshMs: number | null;
  gated: boolean;
  failed: boolean;
};

const INITIAL: State = { at: 0, map: {}, refreshMs: null, gated: false, failed: false };

let state: State = INITIAL;
let inflight: Promise<void> | null = null;
let timer: ReturnType<typeof setTimeout> | null = null;
let askers = 0;
let gen = 0;
const listeners = new Set<() => void>();

const isObj = (v: unknown): v is Record<string, unknown> =>
  v != null && typeof v === 'object' && !Array.isArray(v);

function set(next: Partial<State>) {
  state = { ...state, ...next };
  listeners.forEach((fn) => fn());
}

function subscribe(fn: () => void) {
  listeners.add(fn);
  return () => {
    listeners.delete(fn);
    // The LAST chip left: a failure is forgotten so the next mount asks once more. The 404 latch stays.
    if (listeners.size === 0 && state.failed) state = { ...state, failed: false };
  };
}

const snapshot = () => state;

function arm(delay: number) {
  if (timer != null) return;
  const mine = gen;
  timer = setTimeout(() => {
    timer = null;
    if (mine !== gen) return;
    if (askers > 0) maybeAsk();
  }, Math.max(0, delay));
}

function maybeAsk() {
  if (state.gated || state.failed || inflight) return;
  const now = Date.now();
  if (state.at !== 0) {
    if (state.refreshMs == null) return;
    const left = state.at + state.refreshMs - now;
    if (left > 0) { arm(left); return; }
  }
  const mine = gen;
  // Promise.resolve().then: a stub fetch that THROWS synchronously becomes a rejection here.
  inflight = Promise.resolve()
    .then(() => fetch(`${API}${NOC_PATH}`, { credentials: 'include', cache: 'no-store' }))
    .then(async (r) => {
      if (mine !== gen) return;
      if (r && r.status === 404) { set({ gated: true, map: {} }); return; }
      if (!r || !r.ok) throw new Error(String(r?.status));
      const j: unknown = await r.json();
      if (mine !== gen) return;
      if (!isObj(j)) throw new Error('body');
      const { map, refreshMs } = parseNocMap(j);
      set({ map, refreshMs, at: Date.now(), failed: false });
      if (refreshMs != null) arm(refreshMs);
    })
    .catch(() => {
      // Fail quiet: the older map stays. Latched only while a chip is mounted (cleared when the last one leaves).
      if (mine === gen) set({ failed: listeners.size > 0 });
    })
    .finally(() => {
      if (mine === gen) inflight = null;
    });
}

/** Tests only — the module state outlives a test's render. */
export function _resetNewsOvernightChips(): void {
  gen += 1;
  state = INITIAL;
  inflight = null;
  if (timer != null) clearTimeout(timer);
  timer = null;
}

/** The served chip for one symbol, or null (not the owner, not asked yet, gated, failed with no older map, or no label
 *  for the name). */
export function useNewsOvernightChip(symbol: string): NocChip | null {
  const me = useCachedUser();
  const allowed = !NO_OWNER_ONLY || me?.is_primary_admin === true;
  const s = useSyncExternalStore(subscribe, snapshot, snapshot);

  useEffect(() => {
    if (!allowed) return;
    askers += 1;
    maybeAsk();
    return () => { askers -= 1; };
  }, [allowed]);

  if (!allowed) return null;
  const key = (symbol || '').trim().toUpperCase();
  if (!key) return null;
  return Object.prototype.hasOwnProperty.call(s.map, key) ? s.map[key] : null;
}
