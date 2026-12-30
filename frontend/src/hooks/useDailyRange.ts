/* useDailyRange — is the ATR9 / ADR9 line shown? One switch for every chart (2026-12-30, spec atr9-adr9 §3.5; the
 * lib/emaOverlay emaOverlayStore pattern). Its own key: no other chart choice is read or written here. */
import { useEffect, useSyncExternalStore } from 'react';

/** '0' = off; anything else, absent included = on. */
export const DAILY_RANGE_KEY = 'cm.dailyRange.v1';

let memRaw: string | null = null;   // set only when the browser store refused a write (private window: this visit only)
const listeners = new Set<() => void>();

function get(): boolean {
  if (memRaw !== null) return memRaw !== '0';
  try { return window.localStorage.getItem(DAILY_RANGE_KEY) !== '0'; } catch { return true; }
}

function toggle(): void {
  const raw = get() ? '0' : '1';
  try {
    window.localStorage.setItem(DAILY_RANGE_KEY, raw);
    memRaw = null;
  } catch {
    memRaw = raw;
  }
  listeners.forEach((cb) => cb());
}

export const dailyRangeStore = {
  get,
  toggle,
  subscribe(cb: () => void): () => void {
    listeners.add(cb);
    const onStorage = (e: StorageEvent) => { if (e.key == null || e.key === DAILY_RANGE_KEY) cb(); };
    if (typeof window !== 'undefined') window.addEventListener('storage', onStorage);
    return () => {
      listeners.delete(cb);
      if (typeof window !== 'undefined') window.removeEventListener('storage', onStorage);
    };
  },
  /** Forgets what this module remembers; the browser store itself is the test's to clear. */
  resetForTests(): void { memRaw = null; listeners.clear(); },
};

export function useDailyRangeOn(): { on: boolean; toggle: () => void } {
  const on = useSyncExternalStore(dailyRangeStore.subscribe, get, get);
  return { on, toggle };
}

/* ── is there a served block on this page? (the /sepa pill) ── */
let marks = 0;
const seenListeners = new Set<() => void>();
const mark = (n: number) => { marks += n; seenListeners.forEach((cb) => cb()); };
const seen = () => marks > 0;
const onSeen = (cb: () => void) => { seenListeners.add(cb); return () => { seenListeners.delete(cb); }; };

/** A mounted line says it was served a block, shown or switched off. */
export function useMarkDailyRange(served: boolean): void {
  useEffect(() => {
    if (!served) return undefined;
    mark(1);
    return () => mark(-1);
  }, [served]);
}
export function useDailyRangeSeen(): boolean { return useSyncExternalStore(onSeen, seen, seen); }
