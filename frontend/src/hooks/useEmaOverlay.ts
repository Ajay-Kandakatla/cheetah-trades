/* useEmaOverlay — which of EMA 9 / 21 / 50 are on for one kind of chart, shared by every chart of that scope on the page
 * (2026-12-28, spec ema-overlay rev 2 §3.3; the useLukFrames pattern). `on` keeps one identity until it changes. */
import { useCallback, useSyncExternalStore } from 'react';
import { emaOverlayStore, type EmaScope } from '../lib/emaOverlay';
import type { EmaPeriod } from '../lib/emaTrio';

export type EmaOverlayCtl = { on: ReadonlySet<EmaPeriod>; toggle: (period: EmaPeriod) => void };

export function useEmaOverlay(scope: EmaScope): EmaOverlayCtl {
  const read = useCallback(() => emaOverlayStore.get(scope), [scope]);
  const on = useSyncExternalStore(emaOverlayStore.subscribe, read, read);
  const toggle = useCallback((period: EmaPeriod) => emaOverlayStore.toggle(scope, period), [scope]);
  return { on, toggle };
}
