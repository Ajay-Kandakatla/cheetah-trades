/* LukModifiedChart — the two charts of the LUK-MODIFIED tab: the big one with its read-out line, and the card's small one
 * (2026-12-31, spec §3). Both are PatternChart; this file only sizes them, asks for the bars (lib/lukModifiedApi, four at a
 * time, once a run) and prints the numbers of the bar under the pointer. */
import { useCallback, useEffect, useMemo, useRef, useState, type RefObject } from 'react';
import { PATTERN_CHART_VIEW_W, PatternChart, type PcOverlay } from './PatternChart';
import { shortVol, type CmLine } from '../lib/chartMaps';
import { ggwFitViewBoxH, ggwFitViewW } from '../lib/gajjalaWatch';
import type { CmBar } from '../lib/chartMaps';
import {
  fixed, isLkmChart, lkmBarRead, lkmTile, price, readLkmMarks, saveLkmMarks, type LkmChart, type LkmChartAnswer, type LkmEpisode,
} from '../lib/lukModified';
import { lkmCharts, lkmRequest } from '../lib/lukModifiedApi';

/** The bars behind `path`, remembered under `key`. null key → asks nothing. */
export function useLkmChart(key: string | null, path: string): { data: LkmChartAnswer | null; error: string; again: () => void } {
  const [got, setGot] = useState<{ key: string; data: LkmChartAnswer | null; error: string } | null>(null);
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    if (!key) return undefined;
    let active = true;
    const q = lkmCharts();
    q.load(key, () => lkmRequest<LkmChartAnswer>(path)).then(
      (data) => { if (active) setGot({ key, data, error: '' }); },
      (e: unknown) => { if (active) setGot({ key, data: null, error: e instanceof Error ? e.message : String(e) }); },
    );
    return () => { active = false; q.drop(key); };
  }, [key, path, turn]);
  const again = useCallback(() => { setGot(null); setTurn((n) => n + 1); }, []);
  const mine = got && got.key === key ? got : null;
  return { data: mine?.data ?? (key ? lkmCharts().peek(key) ?? null : null), error: mine?.error ?? '', again };
}

function useBox(ref: RefObject<HTMLElement>): { w: number; h: number } | null {
  const [box, setBox] = useState<{ w: number; h: number } | null>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const measure = () => {
      const r = el.getBoundingClientRect();
      const [w, h] = [Math.round(r.width), Math.round(r.height)];
      setBox((p) => (w <= 0 ? null : p && p.w === w && p.h === h ? p : { w, h }));
    };
    measure();
    const ro = typeof ResizeObserver === 'function' ? new ResizeObserver(measure) : null;
    ro?.observe(el);
    return () => ro?.disconnect();
  }, [ref]);
  return box;
}

/** Why there is no chart, in words. Null when there is one. */
export function ChartNote({ data, error, onAgain }: { data: LkmChartAnswer | null; error: string; onAgain?: () => void }) {
  if (error) {
    return (
      <p className="lkm-note" role="alert">
        Chart did not load: {error} {onAgain ? <button type="button" className="ggw-btn" onClick={onAgain}>Try again</button> : null}
      </p>
    );
  }
  if (!data) return <p className="lkm-note">Loading chart…</p>;
  if (isLkmChart(data)) return null;
  return <p className="lkm-note">{'unavailable' in data && data.unavailable ? `No chart: ${data.unavailable}.` : 'No stored bars.'}</p>;
}

/** The "All marks" choice, kept in this browser. Both charts read it when they open. */
export function useLkmMarks(): [boolean, () => void] {
  const [on, setOn] = useState(readLkmMarks);
  return [on, () => { saveLkmMarks(!on); setOn(!on); }];
}
export function MarksButton({ on, onToggle }: { on: boolean; onToggle: () => void }) {
  return <button type="button" className={`ggw-btn${on ? ' is-on' : ''}`} aria-pressed={on} onClick={onToggle}>All marks</button>;
}

export function LkmBigChart({ chart, zoom, line, extraLines, after, curvesAfter, extraMarkers, episode, allMarks }: {
  chart: LkmChart; zoom: boolean; episode?: LkmEpisode; allMarks: boolean; line: { price: number | null; label: string } | null;
  extraLines?: CmLine[]; after?: ReadonlyArray<CmBar>; curvesAfter?: LkmChart['curves_after']; extraMarkers?: { date: string; word: string }[];
}) {
  const ref = useRef<HTMLDivElement>(null);
  const box = useBox(ref);
  const narrow = !!box && box.w < PATTERN_CHART_VIEW_W;
  /* one unit per CSS px on a phone, so the labels stay readable; the 👀 Watch's own text scale above that */
  const viewW = !box ? PATTERN_CHART_VIEW_W : narrow ? Math.max(300, box.w) : ggwFitViewW(box.w, PATTERN_CHART_VIEW_W);
  const tile = useMemo(() => lkmTile(chart, { zoom, line, extraLines, after, curvesAfter, extraMarkers, episode, allMarks, viewW }),
    [chart, zoom, line, extraLines, after, curvesAfter, extraMarkers, episode, allMarks, viewW]);
  const nAfter = after?.length ?? 0;
  const overlay = useMemo<PcOverlay>(() => ({
    aria: `${chart.symbol} daily candles and volume, ${tile.bars.length} bars`,
    ...(nAfter ? { spans: [{ i0: tile.bars.length - nAfter, i1: tile.bars.length - 1, kind: 'window', label: 'After the signal' }] } : {}),
  }), [chart.symbol, tile.bars.length, nAfter]);
  const [at, setAt] = useState<number | null>(null);
  const read = lkmBarRead(tile, at) ?? lkmBarRead(tile, null);
  return (
    <div ref={ref} className="lkm-chart" data-testid="lkm-chart" data-bars={tile.bars.length}>
      <PatternChart tile={tile} chartOnly viewW={viewW} height={Math.round(viewW * (narrow ? 0.85 : 0.5))} overlay={overlay} onHoverBar={setAt} />
      {read ? (
        <p className="lkm-hover" data-testid="lkm-hover">
          <b>{read.bar.t}</b> O {price(read.bar.o)} H {price(read.bar.h)} L {price(read.bar.l)} C {price(read.bar.c)}
          <span> EMA 9 / 21 / 50: {price(read.e9)} / {price(read.e21)} / {price(read.e50)}</span>
          <span> Volume {shortVol(read.bar.v)}</span>
          <span> Gap {fixed(read.gap, 2, '%')}</span>
        </p>
      ) : null}
    </div>
  );
}

/** The card's small chart: same lines, the marks of the row's own episode only, no words on it. */
export function LkmMiniChart({ chartKey, path, invalidation, mergeDate, turnDate }: {
  chartKey: string; path: string; invalidation: number | null; mergeDate: string | null; turnDate: string | null;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const box = useBox(ref);
  const { data, error } = useLkmChart(chartKey, path);
  const chart = isLkmChart(data) ? data : null;
  const viewW = box ? Math.max(260, box.w) : PATTERN_CHART_VIEW_W;
  const tile = useMemo(() => (chart ? lkmTile(chart, {
    mini: true, viewW, line: { price: invalidation, label: '' }, episode: { merge_date: mergeDate, turn_date: turnDate },
  }) : null), [chart, viewW, invalidation, mergeDate, turnDate]);
  const height = box && box.h > 60 ? ggwFitViewBoxH(box.w, box.h, viewW) ?? 190 : 190;
  return (
    <div ref={ref} className="lkm-mini">
      {tile ? <PatternChart tile={tile} chartOnly viewW={viewW} height={height} /> : <ChartNote data={data} error={error} />}
    </div>
  );
}
