/* useLukFrames — 🥇 Luk's cards: the ONE remembered frames choice (board + ⤢) and the average-volume opt-in, shared by
 * every card on the page (2026-12-23, spec lukcharts rev 2 §3.6). A useSyncExternalStore over lib/lukCharts'
 * lukFramesStore, so a tick on one card moves every card with no board edit. Luk's own luk.* keys only. */
import { useMemo, useSyncExternalStore } from 'react';
import { lukFramesStore } from '../lib/lukCharts';

export type LukFramesCtl = {
  board: string[]; stretch: string[]; volAvg: boolean;
  toggleBoard: (served: ReadonlyArray<string>, tf: string, embeddedTf: string) => void;
  toggleStretch: (served: ReadonlyArray<string>, tf: string) => void;
  toggleVolAvg: () => void;
};

export function useLukFrames(): LukFramesCtl {
  const s = useSyncExternalStore(lukFramesStore.subscribe, lukFramesStore.get, lukFramesStore.get);
  return useMemo(() => ({
    board: s.board, stretch: s.stretch, volAvg: s.volAvg,
    toggleBoard: lukFramesStore.toggleBoard, toggleStretch: lukFramesStore.toggleStretch,
    toggleVolAvg: lukFramesStore.toggleVolAvg,
  }), [s]);
}
