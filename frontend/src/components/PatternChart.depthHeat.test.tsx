/* 📖 2026-11-29 — the resting-size heat inside PatternChart (spec l2book §3.12, fe-heat).
 * Ajay: "Let's do IBKR with API please". 🔴 outside Gajjala's playbook. DISPLAY ONLY · UNMEASURED · READ-ONLY.
 *
 * The byte-identity pins (HEAD_SHA below) were RECORDED with the PatternChart.tsx of HEAD 262d0998 (before the
 * depthHeat prop existed): the file swapped in, this file's first describe run alone, the new file put back. They are
 * never re-recorded by this change. They run FIRST in this file (React's useId counter is per process). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import * as heat from '../lib/depthHeat';
import { PatternChart } from './PatternChart';
import { DepthHeatLayer } from './DepthHeatLayer';
import type { CmAxis, CmTile } from '../lib/chartMaps';
import type { DepthHeatCol, DepthHeatInput } from '../lib/depthHeat';

vi.mock('../lib/depthHeat', async (orig) => {
  const m = await orig<typeof import('../lib/depthHeat')>();
  return { ...m, depthHeatBuckets: vi.fn(m.depthHeatBuckets), depthHeatRects: vi.fn(m.depthHeatRects) };
});

afterEach(() => cleanup());

const N = 30;
const stamp = (m: number) => `2026-11-20 ${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
const intraday = (step: number) => Array.from({ length: N }, (_, i) => ({
  t: stamp(8 * 60 + 30 + i * step), o: 4 + (i % 4) * 0.03, h: 4.2 + (i % 5) * 0.02, l: 3.9, c: 4 + ((i + 1) % 4) * 0.03,
  v: 2000 + i * 10, ...(i < 6 ? { s: 'pre' } : {}),
}));
const daily = Array.from({ length: N }, (_, i) => ({
  t: `2026-10-${String(i + 1).padStart(2, '0')}`, o: 20 + i * 0.1, h: 20.5 + i * 0.1, l: 19.6 + i * 0.1,
  c: 20 + i * 0.1 + (i % 2 ? 0.2 : -0.15), v: 50000 + i,
}));
const tile = (bars: any[]): CmTile => ({
  symbol: 'OMH', href: '/sepa/OMH', bars, bands: [], lines: [], markers: [], stats: [], why: '',
  curves: [
    { tone: 'ema9', label: '9 EMA', values: bars.map((_, i) => 4 + i * 0.002) },
    { tone: 'ema21', label: '21 EMA', values: bars.map((_, i) => 4.01 + i * 0.001) },
  ],
} as CmTile);
const axis = (slots: number, first: number): CmAxis => ({
  slots, x: Array.from({ length: N }, (_, i) => first + i),
  shade: [{ from_slot: 0, to_slot: first + 6, kind: 'pre' }],
  ticks: [{ slot: 0, label: '04:00' }, { slot: slots, label: '20:00' }],
});
const html = (el: JSX.Element) => {
  const { container } = render(<MemoryRouter>{el}</MemoryRouter>);
  const out = container.innerHTML;
  cleanup();
  return out;
};
/* cyrb53 (two 32-bit lanes) + the length: a byte-identity fingerprint without node types in the browser tsconfig */
const sha = (s: string) => {
  let h1 = 0xdeadbeef;
  let h2 = 0x41c6ce57;
  for (let i = 0; i < s.length; i += 1) {
    const ch = s.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 2654435761);
    h2 = Math.imul(h2 ^ ch, 1597334677);
  }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return `${s.length}:${(h2 >>> 0).toString(16)}${(h1 >>> 0).toString(16)}`;
};
const RECORD = !!(globalThis as any).process?.env?.DEPTH_HEAT_RECORD;

/* 04:00 ET of 2026-11-20 (any positive epoch works; the heat only reads offsets from it) */
const START = 1_763_629_200;
const heatCols = (n = 40): DepthHeatCol[] => Array.from({ length: n }, (_, i) => ({
  t: START + 4 * 3600 + 30 * 60 + i * 15, dt: 15,
  bp: [4.0, 3.98, 3.95], bs: [500 + (i % 3) * 100, 1200, 300],
  ap: [4.02, 4.05, 4.1], as: [400, 2500, 700 + (i % 5) * 50],
}));
const heatInput = (cols = heatCols()): DepthHeatInput => ({ cols, startEpoch: START, slotSec: 300 });

/* Recorded with HEAD's PatternChart.tsx — see the header. */
const HEAD_SHA = {
  daily: '18232:f0191f4c36cf099c',
  watch5: '20095:c119f1789e5f022f',
};

describe('📖 NEGATIVE: without depthHeat the markup is HEAD\'s byte for byte', () => {
  it('daily card (no axis)', () => {
    const out = html(<PatternChart tile={tile(daily)} />);
    if (RECORD) console.log('HEAD_SHA daily', sha(out));
    expect(sha(out)).toBe(HEAD_SHA.daily);
  });
  it('5-min Watch frame (chartOnly, bold, served axis, ext bars)', () => {
    const out = html(<PatternChart tile={tile(intraday(5))} chartOnly emaStyle="bold" axis={axis(192, 54)} height={180} />);
    if (RECORD) console.log('HEAD_SHA watch5', sha(out));
    expect(sha(out)).toBe(HEAD_SHA.watch5);
  });
});

describe('📖 PatternChart depthHeat', () => {
  const watch = (extra: Record<string, unknown> = {}) => (
    <PatternChart tile={tile(intraday(5))} chartOnly emaStyle="bold" axis={axis(192, 54)} height={180} {...extra} />
  );

  it('N: depthHeat={null} / undefined is the same markup as no prop at all', () => {
    const a = html(watch());
    expect(html(watch({ depthHeat: null }))).toBe(a);
    expect(html(watch({ depthHeat: undefined }))).toBe(a);
    expect(a).not.toContain('pc-depth-heat');
  });

  it('N: with depthHeat but no served axis nothing is drawn (the same markup as without it)', () => {
    const a = html(<PatternChart tile={tile(daily)} />);
    const b = html(<PatternChart tile={tile(daily)} depthHeat={heatInput()} />);
    expect(b).toBe(a);
    expect(b).not.toContain('pc-depth-heat');
  });

  it('with it and a served axis: g.pc-depth-heat exists, pointer-events none, BEFORE the first candle', () => {
    const { container } = render(<MemoryRouter>{watch({ depthHeat: heatInput() })}</MemoryRouter>);
    const g = container.querySelector('g.pc-depth-heat')!;
    expect(g).not.toBeNull();
    expect(g.getAttribute('pointer-events')).toBe('none');
    expect(g.getAttribute('data-testid')).toBe('pc-depth-heat');
    expect(g.querySelectorAll('rect').length).toBeGreaterThan(0);
    /* the next sibling is the first candle: a g of one wick line and one body rect */
    const next = g.nextElementSibling!;
    expect(next.tagName.toLowerCase()).toBe('g');
    expect(next.querySelector('line')).not.toBeNull();
    expect(next.querySelectorAll('rect')).toHaveLength(1);
  });

  it('BEFORE the first candle on the 1-min look too (document order)', () => {
    const { container } = render(<MemoryRouter>{watch({ depthHeat: heatInput(), candleLook: '1m' })}</MemoryRouter>);
    const g = container.querySelector('g.pc-depth-heat')!;
    const first = container.querySelector('g.pc-candle-1m')!;
    expect(g).not.toBeNull();
    expect(first).not.toBeNull();
    expect(g.compareDocumentPosition(first) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(g.nextElementSibling).toBe(first);
  });

  it('the hover crosshair still works over a heat rect', () => {
    const { container } = render(<MemoryRouter>{watch({ depthHeat: heatInput() })}</MemoryRouter>);
    const svg = container.querySelector('svg')!;
    (svg as any).getBoundingClientRect = () => ({ left: 0, top: 0, width: 620, height: 180, right: 620, bottom: 180, x: 0, y: 0 });
    const rect = container.querySelector('g.pc-depth-heat rect')!;
    const dashedBefore = svg.querySelectorAll('line[stroke-dasharray="2,3"]').length;
    fireEvent.mouseMove(rect, { clientX: Number(rect.getAttribute('x')) + 1, clientY: Number(rect.getAttribute('y')) + 0.5 });
    expect(svg.querySelectorAll('line[stroke-dasharray="2,3"]').length).toBeGreaterThan(dashedBefore);
  });
});

describe('📖 C4 DepthHeatLayer — two memos, a price-axis change does not redo the bucketing', () => {
  const buckets = heat.depthHeatBuckets as unknown as ReturnType<typeof vi.fn>;
  const rects = heat.depthHeatRects as unknown as ReturnType<typeof vi.fn>;
  beforeEach(() => { buckets.mockClear(); rects.mockClear(); });
  const layer = (input: DepthHeatInput, lo: number, hi: number) => (
    <svg><DepthHeatLayer input={input} domain={{ lo, hi }} H={140} padY={10} plotW={560} slots={192} /></svg>
  );

  it('the SAME input.cols with a new domain -> depthHeatBuckets NOT called again, depthHeatRects is', () => {
    const input = heatInput();
    const { rerender, container } = render(layer(input, 3.8, 4.3));
    expect(buckets).toHaveBeenCalledTimes(1);
    expect(rects).toHaveBeenCalledTimes(1);
    rerender(layer(input, 3.7, 4.4));
    expect(buckets).toHaveBeenCalledTimes(1);
    expect(rects).toHaveBeenCalledTimes(2);
    expect(container.querySelector('g.pc-depth-heat')).not.toBeNull();
  });

  it('a new cols array -> both run again', () => {
    const { rerender } = render(layer(heatInput(), 3.8, 4.3));
    rerender(layer(heatInput(heatCols(41)), 3.8, 4.3));
    expect(buckets).toHaveBeenCalledTimes(2);
    expect(rects).toHaveBeenCalledTimes(2);
  });

  it('data-bucket-sec carries the bucket (300 x 192 / 560 -> 103) and data-dropped the cap count', () => {
    const { container } = render(layer(heatInput(), 3.8, 4.3));
    const g = container.querySelector('g.pc-depth-heat')!;
    expect(g.getAttribute('data-bucket-sec')).toBe(String(heat.depthHeatBucketSec(300, 192, 560)));
    expect(g.getAttribute('data-bucket-sec')).toBe('103');
    expect(g.getAttribute('data-dropped')).toBe('0');
    const r = g.querySelector('rect')!;
    expect(heat.DEPTH_HEAT_FILLS).toContain(r.getAttribute('fill'));
    expect(r.getAttribute('shape-rendering')).toBe('crispEdges');
  });

  it('N: no rects (every price off the domain) -> nothing rendered', () => {
    const { container } = render(layer(heatInput(), 10, 11));
    expect(container.querySelector('g.pc-depth-heat')).toBeNull();
  });

  it('N: junk slotSec -> nothing rendered and data-bucket-sec never 0 on screen', () => {
    const { container } = render(layer({ ...heatInput(), slotSec: 0 }, 3.8, 4.3));
    expect(container.querySelector('g.pc-depth-heat')).toBeNull();
  });
});
