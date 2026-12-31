/* useIpCharts — the stored mini charts of the Intraday Patterns cards (2026-12-31). One GET per (run, symbol), only for a
 * card on or near the screen (or one opened ⤢), at most IP_CHARTS_MAX at a time, dropped when the run changes. No timer, no
 * automatic retry: a failed chart is asked for again only on his tap. */
import { useCallback, useEffect, useRef, useState, type RefObject } from 'react';
import { ipChart } from '../lib/intradayPatternsApi';
import type { IpCharts, IpChartState } from '../lib/intradayPatterns';
import { GGW_NEAR_MARGIN } from '../lib/ggwScroll';

/** Transport only: how many chart reads run together. */
export const IP_CHARTS_MAX = 4;
export type IpChartEntry = { state: IpChartState; charts: IpCharts | null };
const IDLE: IpChartEntry = { state: 'idle', charts: null };

type Box = { run: string; by: Map<string, IpChartEntry>; queue: string[]; busy: number; ctl: AbortController };
const fresh = (run: string): Box => ({ run, by: new Map(), queue: [], busy: 0, ctl: new AbortController() });

/** `grid` holds one `[data-ip-symbol]` element per card of `symbols`. */
export function useIpCharts(runId: string, symbols: ReadonlyArray<string>, grid: RefObject<HTMLElement>) {
  const box = useRef<Box>(fresh(''));
  const [, redraw] = useState(0);

  const pump = useCallback(() => {
    const b = box.current;
    while (b.busy < IP_CHARTS_MAX && b.queue.length) {
      const sym = b.queue.shift()!;
      b.busy += 1;
      b.by.set(sym, { state: 'loading', charts: null });
      ipChart(sym, b.run, b.ctl.signal)
        .then((c): IpChartEntry => ({ state: 'ready', charts: c && typeof c === 'object' ? c : {} }), (): IpChartEntry => ({ state: 'error', charts: null }))
        .then((entry) => {
          if (box.current !== b || b.ctl.signal.aborted) return;       // another run, or the page is gone
          b.busy -= 1;
          b.by.set(sym, entry);
          pump();
          redraw((n) => n + 1);
        });
    }
  }, []);

  /** Ask for one symbol's chart unless it is already known, asked for or failed. `first` jumps the queue (⤢). */
  const want = useCallback((sym: string, first = false) => {
    const b = box.current;
    if (!b.run || b.by.has(sym)) return;
    b.queue = b.queue.filter((s) => s !== sym);
    if (first) b.queue.unshift(sym); else b.queue.push(sym);
    pump();
    redraw((n) => n + 1);
  }, [pump]);

  const retry = useCallback((sym: string) => {
    if (box.current.by.get(sym)?.state === 'error') { box.current.by.delete(sym); want(sym, true); }
  }, [want]);

  useEffect(() => {
    box.current = fresh(runId);
    return () => box.current.ctl.abort();
  }, [runId]);

  const key = symbols.join(',');
  useEffect(() => {
    const syms = key ? key.split(',') : [];
    if (!runId || !syms.length) return;
    box.current.queue = box.current.queue.filter((s) => syms.includes(s));      // a card he paged past is not read
    const cards = Array.from(grid.current?.querySelectorAll<HTMLElement>('[data-ip-symbol]') ?? []);
    if (GGW_NEAR_MARGIN == null || typeof IntersectionObserver !== 'function' || !cards.length) {
      syms.forEach((s) => want(s));
      return;
    }
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) {
        const sym = (e.target as HTMLElement).dataset.ipSymbol;
        if (e.isIntersecting && sym) want(sym);
      }
    }, { rootMargin: GGW_NEAR_MARGIN });
    cards.forEach((c) => io.observe(c));
    return () => io.disconnect();
  }, [key, runId, grid, want]);

  const get = useCallback((sym: string): IpChartEntry =>
    (box.current.run === runId ? box.current.by.get(sym) : undefined) ?? IDLE, [runId]);
  return { get, want, retry };
}
