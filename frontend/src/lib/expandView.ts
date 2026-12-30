/* ⤢ expandView — which stock, on which frame, is open in the ONE shared expanded chart (2026-12-29, spec shared-expand
 * rev 2 §3.2, package B).
 *
 * Ajay 2026-12-29: reuse "the currently working Gajjala ⤢ expanded view as the single shared component ... rather than
 * designing another chart". Every card's ExpandButton writes here; the host in the app shell reads here. A module store
 * (the lib/ggRunChart openGgRunChart pattern): no component, no chart import, no fetch, no timer, no storage.
 *
 * The opening frame lives in this store ONLY. Never write it to `tvc.tf` or `ggc.stretchFrames`: those are one value
 * for every Gajjala card, so a Daily SEPA card would flip them all (spec §3.1, §10). Display only, UNMEASURED. */
import { useSyncExternalStore } from 'react';
import { useCachedUser } from '../hooks/userCache';
import type { TvcTf } from './tvcBars';

export type ExpandTf = TvcTf;                                   // '1m' | '5m' | '15m' | '1h' | '1D'
/** HIS CALL 1. 'stored' = the view asks no price feed. A test pins the shipped value. */
export const EXPAND_READS: 'stored' | 'live' = 'stored';
export type ExpandOpen = {
  symbol: string; tf: ExpandTf; from: string; note: string | null; opener: HTMLElement | null;
  /** 2026-12-30 (spec alert_links §3.4): opened from an alert, so the view starts on the alert set (hooks/useAlertChart) for
   *  this open only. The key is there only when true. */
  alert?: true;
};

/** A plain US ticker, the backend's own shape (orderflow/depth.py SYMBOL_RE == chart_maps/news_fud.py SYMBOL_RE).
 *  Indexes (^GSPC), futures (ES=F) and foreign codes (7203.T) are not. */
const PLAIN_RE = /^[A-Z][A-Z0-9.\-]{0,9}$/;

/** The upper-cased ticker, or null when it is not a plain one. */
export function expandSymbol(raw: unknown): string | null {
  if (typeof raw !== 'string') return null;
  const s = raw.trim().toUpperCase();
  return PLAIN_RE.test(s) ? s : null;
}

/** Every frame key a card can carry (lib/tvChart TV_INTERVAL, retired ones included) → a frame this view has. */
const TF_OF: Readonly<Record<string, ExpandTf>> = {
  '1m': '1m', '1min': '1m',
  '5m': '5m', '5m_today': '5m', '24h': '5m', '5m_live': '5m',
  '15m': '15m', '15m_open': '15m',
  daily: '1D', '1D': '1D', D: '1D',
};
const HOUR_KEYS: ReadonlyArray<string> = ['60m', '1h'];
const NO_FRAME: Readonly<Record<string, string>> = { '60m': '60-minute', '1h': '60-minute', weekly: 'weekly', monthly: 'monthly' };
const has = (o: object, k: string) => Object.prototype.hasOwnProperty.call(o, k);

/** A card's frame key → the frame to open on, plus the sentence when this view has no such frame. Null / unknown →
 *  Daily, no sentence. `reads` is a parameter only so both modes can be tested. */
export function expandTfOf(
  key: string | null | undefined, reads: 'stored' | 'live' = EXPAND_READS,
): { tf: ExpandTf; note: string | null } {
  if (typeof key !== 'string') return { tf: '1D', note: null };
  if (HOUR_KEYS.includes(key) && reads === 'live') return { tf: '1h', note: null };
  if (has(NO_FRAME, key)) return { tf: '1D', note: `Opened on Daily: this view has no ${NO_FRAME[key]} frame.` };
  return { tf: has(TF_OF, key) ? TF_OF[key] : '1D', note: null };
}

let current: ExpandOpen | null = null;
const listeners = new Set<() => void>();
const emit = () => { listeners.forEach((fn) => fn()); };
const subscribe = (fn: () => void) => { listeners.add(fn); return () => { listeners.delete(fn); }; };
const snap = (): ExpandOpen | null => current;

/** Open the shared view. Not a plain ticker → nothing happens. `opener` = the element that gets focus back on close. `note` =
 *  the caller's own sentence, used only when the frame brought none. */
export function openExpandView(o: {
  symbol: string; tf?: string | null; from: string; opener?: HTMLElement | null; alert?: boolean; note?: string | null;
}): void {
  const symbol = expandSymbol(o?.symbol);
  if (!symbol) return;
  const at = expandTfOf(o.tf);
  current = {
    symbol, tf: at.tf, note: at.note ?? (o.note || null), from: o.from, opener: o.opener ?? null,
    ...(o.alert === true ? { alert: true as const } : {}),
  };
  emit();
}

export function closeExpandView(): void {
  if (current === null) return;
  current = null;
  emit();
}

/** The frame of THIS open only; never stored. The "opened on Daily" sentence goes once he picks a frame himself. */
export function setExpandTf(tf: ExpandTf): void {
  if (current === null || current.tf === tf) return;
  current = { ...current, tf, note: null };
  emit();
}

export function useExpandOpen(): ExpandOpen | null {
  return useSyncExternalStore(subscribe, snap, snap);
}

/** HIS CALL 10: the owner only (the bars, tiles and book routes are owner only). Reads the /auth/me answer the
 *  navigation bar or the ⤢ host (ExpandViewHost, on every page) already fetched — never a fetch here; false while unknown. */
export function useExpandAllowed(): boolean {
  return useCachedUser()?.is_primary_admin === true;
}
