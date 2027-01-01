/* useFlipKeys — ↓ / j = next, ↑ / k = previous, for a list with one big chart beside it (2026-12-31, LUK-MODIFIED). A key
 * typed into a field, or with a modifier held, is left alone. */
import { useEffect, useRef } from 'react';

const STEP: Record<string, 1 | -1> = { ArrowDown: 1, j: 1, ArrowUp: -1, k: -1 };

export function useFlipKeys(flip: (d: 1 | -1) => void, on: boolean): void {
  const now = useRef(flip);
  now.current = flip;
  useEffect(() => {
    if (!on) return undefined;
    const key = (e: KeyboardEvent) => {
      const d = STEP[e.key];
      const el = e.target instanceof HTMLElement ? e.target : null;
      if (!d || e.metaKey || e.ctrlKey || e.altKey || e.shiftKey || el?.closest('input, select, textarea, [contenteditable="true"]')) return;
      e.preventDefault();
      now.current(d);
    };
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  }, [on]);
}
