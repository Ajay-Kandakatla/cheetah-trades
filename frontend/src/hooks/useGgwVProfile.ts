/* useGgwVProfile — 👀 Gajjala's Watch: the 📊 volume profile's toggle and its board context (2026-11-29, spec vprofile
 * rev 2 §3.5, WP fe). Ajay 2026-11-29: "Can you draw me a volume profile with Delta please on our charts in watch list
 * from Previous day market open to current please? Like the one on Trading view".
 *
 * A NEW hook (useGgwFrames' returned keys are pinned) on its own key `ggw.vprofile` (default ON). The Watch board
 * provides GgwVpCtx; the Watch Frame calls useGgwVpTile on its shown tile, which puts the row's served profile on the
 * tile PatternChart draws. No provider (the 🚩 / 🧪 cards, every Chart Maps board), the toggle off, or no profile for
 * the symbol → the SAME tile object back (PatternChart's memo skips the redraw; nothing is drawn). The memo keys on the
 * PROFILE object, never the context value — a board re-render (live ticks) must not redraw every chart. No fetch. */
import { createContext, useCallback, useContext, useMemo, useState } from 'react';
import { readGgwVProfile, saveGgwVProfile, type GgwVProfile } from '../lib/ggwVProfile';

export type GgwVpCtxValue = { on: boolean; by: Readonly<Record<string, GgwVProfile>> };
export const GgwVpCtx = createContext<GgwVpCtxValue | null>(null);

/** The 📊 toggle: starts at readGgwVProfile(); a toggle stores the new choice (this browser only). */
export function useGgwVProfile(): { on: boolean; toggle: () => void } {
  const [on, setOn] = useState<boolean>(() => readGgwVProfile());
  const toggle = useCallback(() => {
    setOn((o) => {
      const next = !o;
      saveGgwVProfile(next);
      return next;
    });
  }, []);
  return { on, toggle };
}

/** The tile with this symbol's served profile on it while the board's toggle is on; otherwise the SAME tile object. */
export function useGgwVpTile<T extends { symbol: string }>(tile: T): T {
  const ctx = useContext(GgwVpCtx);
  const prof = ctx?.on ? ctx.by[tile.symbol] ?? null : null;
  return useMemo(() => (prof ? { ...tile, vprofile: prof } : tile), [tile, prof]);
}
