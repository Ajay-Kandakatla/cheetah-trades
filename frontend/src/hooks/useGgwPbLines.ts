/* useGgwPbLines — 📍 Pullback lines: the ▾ checkbox's state and its board context (2026-12-02, spec pblines rev 5 §3.4,
 * WP fe-core). Ajay 2026-12-02: "Can you add a new logic to add good potential entry lines on these watch lists.. Like
 * after pull backs like now line vs Better entries based on the AMD or ICT type of logic please".
 *
 * The useGgwVProfile pattern, on its own key `ggw.pblines` (default ON). The 👀 Watch board and the 🚩 board provide
 * GgwPbCtx ({on, note}); a chart calls useGgwPbTile on the tile it draws, which hides the served `src` "pb" lines while
 * the box is unticked. No provider → the lines draw as served (the server decides who gets any). The memo keys on the
 * tile and `on` only — a board re-render must not redraw every chart. 🔴 Outside Gajjala's playbook; display only;
 * UNMEASURED. No fetch. */
import { createContext, useCallback, useContext, useMemo, useState } from 'react';
import type { CmLine } from '../lib/chartMaps';
import { ggwPbShown, readGgwPbLines, saveGgwPbLines } from '../lib/ggwPbLines';

export type GgwPbCtxValue = { on: boolean; note: string | null };
export const GgwPbCtx = createContext<GgwPbCtxValue | null>(null);

/** The 📍 box: starts at readGgwPbLines(); a toggle stores the new choice (this browser only). */
export function useGgwPbLines(): { on: boolean; toggle: () => void } {
  const [on, setOn] = useState<boolean>(() => readGgwPbLines());
  const toggle = useCallback(() => {
    setOn((o) => {
      const next = !o;
      saveGgwPbLines(next);
      return next;
    });
  }, []);
  return { on, toggle };
}

/** The tile without its 📍 lines while the board's box is unticked; otherwise (or with no provider) the SAME tile. */
export function useGgwPbTile<T extends { lines?: CmLine[] }>(tile: T): T {
  const ctx = useContext(GgwPbCtx);
  const on = ctx ? ctx.on : true;
  return useMemo(() => ggwPbShown(tile, on), [tile, on]);
}
