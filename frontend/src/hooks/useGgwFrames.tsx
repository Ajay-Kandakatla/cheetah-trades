/* useGgwFrames — 👀 Gajjala's Watch: the frames choice (board + ⤢), the average-volume opt-in and the dense pick, held
 * as state and remembered in this browser (2026-11-27, spec watch5m rev 2 §3.2, WP lib-frames). Ajay: "Give me a drop down
 * or multi select like button to toggle 1 mins and 15 mins 5 mins by default..".
 *
 * useGgwFrames takes NO argument (spec C2): the dense pick starts at readGgwDense(); the page link is never read or
 * written here. A toggle starts from ggwFramesOn (spec C7) and stores the cleaned list. useGgwGridBox measures what the
 * dense offer needs: the grid width, its two gaps and the free height — the SAME expression useGgwFitRows fits its rows
 * into (GajjalaWatchLayout.tsx), so the offer and the fitted row height never disagree. No timer, no fetch.
 *
 * 🚩 / 🧪 cards (2026-11-28, spec gg5m rev 2 §3.3, WP engine). Ajay 2026-11-28: "I want 5 mins only charts here too like
 * Watch.." · "Make the same checkboxs in expand for other times but default view should be exact same as Watch list pretty
 * much in all Gajjalas". useGgcFrames is the cards' sibling of useGgwFrames: no argument, its OWN ggc.* keys (never a
 * ggw.* key), no dense pick. Both hooks hold their frame lists through ONE private useFrameList. useGgcHeldOptions keeps
 * the last non-empty menu options so a page turn does not unmount the menu. */
import { useCallback, useEffect, useMemo, useRef, useState, type RefObject } from 'react';
import {
  ggwToggleFrame, parseGgwDense, readGgwDense, readGgwFrames, readGgwStretchFrames, readGgwVolAvg,
  saveGgwDense, saveGgwFrames, saveGgwStretchFrames, saveGgwVolAvg, type GgwDense,
} from '../lib/ggwFrames';
import {
  readGgcFrames, readGgcStretchFrames, readGgcVolAvg, saveGgcFrames, saveGgcStretchFrames, saveGgcVolAvg,
} from '../lib/ggwFrames';

export type GgwFramesCtl = {
  board: string[]; stretch: string[]; volAvg: boolean; dense: GgwDense;
  /** state + saveGgwFrames(ggwToggleFrame(…)) */
  toggleBoard: (served: ReadonlyArray<string>, tf: string) => void;
  /** state + saveGgwStretchFrames(ggwToggleFrame(…)) */
  toggleStretch: (served: ReadonlyArray<string>, tf: string) => void;
  /** state + saveGgwVolAvg */
  toggleVolAvg: () => void;
  /** state + saveGgwDense */
  setDense: (d: GgwDense) => void;
};

const sameList = (a: ReadonlyArray<string>, b: ReadonlyArray<string>) =>
  a.length === b.length && a.every((x, i) => x === b[i]);

type ToggleFrame = (served: ReadonlyArray<string>, tf: string) => void;

/** ONE frame-list state for both hooks: starts at `read()` (the imported reader, so a test seam replaces it); a toggle
 *  starts from ggwFramesOn (ggwToggleFrame, spec C7), keeps the last one on, and stores the cleaned list via `save`. */
function useFrameList(read: () => string[], save: (on: ReadonlyArray<string>) => void): [string[], ToggleFrame] {
  const [list, setList] = useState<string[]>(read);
  const toggle = useCallback((served: ReadonlyArray<string>, tf: string) => {
    setList((prev) => {
      const next = ggwToggleFrame(served, prev, tf);
      if (!next.length || sameList(next, prev)) return prev;
      save(next);
      return next;
    });
  }, [save]);
  return [list, toggle];
}

/** No argument [C2]: dense starts at readGgwDense(). */
export function useGgwFrames(): GgwFramesCtl {
  const [board, toggleBoard] = useFrameList(readGgwFrames, saveGgwFrames);
  const [stretch, toggleStretch] = useFrameList(readGgwStretchFrames, saveGgwStretchFrames);
  const [volAvg, setVolAvg] = useState<boolean>(readGgwVolAvg);
  const [dense, setDenseState] = useState<GgwDense>(readGgwDense);

  const toggleVolAvg = useCallback(() => {
    setVolAvg((prev) => { saveGgwVolAvg(!prev); return !prev; });
  }, []);
  const setDense = useCallback((d: GgwDense) => {
    const ok = parseGgwDense(d);
    if (ok == null) return;
    saveGgwDense(ok);
    setDenseState(ok);
  }, []);

  return useMemo(() => ({ board, stretch, volAvg, dense, toggleBoard, toggleStretch, toggleVolAvg, setDense }),
    [board, stretch, volAvg, dense, toggleBoard, toggleStretch, toggleVolAvg, setDense]);
}

export type GgcFramesCtl = {
  board: string[]; stretch: string[]; volAvg: boolean;
  /** state + saveGgcFrames(ggwToggleFrame(…)) */
  toggleBoard: ToggleFrame;
  /** state + saveGgcStretchFrames(ggwToggleFrame(…)) */
  toggleStretch: ToggleFrame;
  /** state + saveGgcVolAvg */
  toggleVolAvg: () => void;
};

/** 🚩 / 🧪 cards: no argument. Never reads or writes a ggw.* key. No dense pick. A tick always flips the STORED choice;
 *  what a card draws beyond it (ggcFramesFor's `extra`) is never written. */
export function useGgcFrames(): GgcFramesCtl {
  const [board, toggleBoard] = useFrameList(readGgcFrames, saveGgcFrames);
  const [stretch, toggleStretch] = useFrameList(readGgcStretchFrames, saveGgcStretchFrames);
  const [volAvg, setVolAvg] = useState<boolean>(readGgcVolAvg);
  const toggleVolAvg = useCallback(() => {
    setVolAvg((prev) => { saveGgcVolAvg(!prev); return !prev; });
  }, []);
  return useMemo(() => ({ board, stretch, volAvg, toggleBoard, toggleStretch, toggleVolAvg }),
    [board, stretch, volAvg, toggleBoard, toggleStretch, toggleVolAvg]);
}

type FrameOpt = { tf: string; label: string };
const optsKey = (o: ReadonlyArray<FrameOpt>) => o.map((x) => `${x.tf}:${x.label}`).join('|');

/** The last NON-EMPTY options: a page turn, ◀ ▶ or a reload hands [] for a moment and the menu must not unmount.
 *  State + an effect keyed on the `tf:label` string; an empty list never clears it. */
export function useGgcHeldOptions(now: ReadonlyArray<FrameOpt>): FrameOpt[] {
  const [held, setHeld] = useState<FrameOpt[]>(() => now.map((o) => ({ tf: o.tf, label: o.label })));
  const key = optsKey(now);
  const latest = useRef(now);
  latest.current = now;
  useEffect(() => {
    const cur = latest.current;
    if (!cur.length) return;
    setHeld((prev) => (optsKey(prev) === key ? prev : cur.map((o) => ({ tf: o.tf, label: o.label }))));
  }, [key]);
  return held;
}

export type GgwGridBox = { width: number; colGap: number; rowGap: number; free: number };

const sameBox = (a: GgwGridBox | null, b: GgwGridBox | null) =>
  a === b || (!!a && !!b && a.width === b.width && a.colGap === b.colGap && a.rowGap === b.rowGap && a.free === b.free);

/** The grid's width, its two gaps and the free height (window.innerHeight − (grid top − `.ggw-board` top) — the SAME
 *  expression as useGgwFitRows). Re-read on window resize and when the head resizes (ResizeObserver on `head`) or `key`
 *  changes; state is set ONLY when a value changed. null when `on` is false, with no grid, or width 0 (jsdom). */
export function useGgwGridBox(grid: RefObject<HTMLElement>, head: RefObject<HTMLElement>, on: boolean,
                              key: unknown): GgwGridBox | null {
  const [box, setBox] = useState<GgwGridBox | null>(null);
  const last = useRef<GgwGridBox | null>(null);
  useEffect(() => {
    const put = (b: GgwGridBox | null) => {
      if (sameBox(last.current, b)) return;
      last.current = b;
      setBox(b);
    };
    if (!on || typeof window === 'undefined') { put(null); return; }
    const measure = () => {
      const g = grid.current;
      if (!g) { put(null); return; }
      const r = g.getBoundingClientRect();
      if (!(r.width > 0)) { put(null); return; }
      const cs = getComputedStyle(g);
      const colGap = parseFloat(cs.columnGap) || 0;
      const rowGap = parseFloat(cs.rowGap) || 0;
      const b = g.closest('.ggw-board');
      const boardTop = b ? b.getBoundingClientRect().top : r.top;
      /* ggwFitRowHeight clamps the top at 0 the same way — the two readers agree (spec §6.15). */
      put({ width: r.width, colGap, rowGap, free: window.innerHeight - Math.max(0, r.top - boardTop) });
    };
    measure();
    window.addEventListener('resize', measure);
    const ro = typeof ResizeObserver === 'function' ? new ResizeObserver(measure) : null;
    if (ro && head.current) ro.observe(head.current);
    return () => { window.removeEventListener('resize', measure); ro?.disconnect(); };
  }, [on, grid, head, key]);
  return box;
}
