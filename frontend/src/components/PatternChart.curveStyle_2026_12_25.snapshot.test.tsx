/* Antonacci charts, 2026-12-25 — NEGATIVE byte-identity for the opt-in curve styles (Ajay: "I am hoping our app charts
 * can also show this detailed"; the preview draws a SHADED Keltner band, a DASHED Donchian-20 upper and a STEPPED
 * ratcheting stop). PatternChart gained three opt-in CmCurve fields (`fillTo`, `dash`, `step`). The snapshot file next to
 * this test was RECORDED with HEAD's PatternChart.tsx before those fields existed (`vitest -u` on this file only, before
 * the change); it is never re-recorded by this change. Every chart that sets none of them must render that markup byte
 * for byte: plain curves, a gap, a "mid" label (the old dashed rule), the Keltner tone, a bold Watch frame. */
import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { PatternChart } from './PatternChart';
import type { CmTile } from '../lib/chartMaps';

afterEach(() => cleanup());

const N = 40;
const daily = Array.from({ length: N }, (_, i) => ({
  t: `2026-${i < 28 ? '10' : '11'}-${String((i % 28) + 1).padStart(2, '0')}`,
  o: 50 + i * 0.2, h: 51 + i * 0.2, l: 49.4 + i * 0.2, c: 50 + i * 0.2 + (i % 3 ? 0.3 : -0.25), v: 90000 + i * 7,
}));
const gap = (i: number, v: number) => (i < 5 ? null : v);
const curves = [
  { tone: 'sma50', label: 'EMA20', values: daily.map((_, i) => gap(i, 50 + i * 0.19)) },
  { tone: 'keltner', label: 'KC up', values: daily.map((_, i) => gap(i, 52 + i * 0.2)) },
  { tone: 'keltner', label: 'KC lo', values: daily.map((_, i) => gap(i, 48 + i * 0.18)) },
  { tone: 'keltner', label: 'KC mid', values: daily.map((_, i) => gap(i, 50 + i * 0.19)) },
  { tone: 'fib', label: 'DC20 hi', values: daily.map((_, i) => gap(i, 52.5 + Math.floor(i / 4) * 0.8)) },
  { tone: 'stop', label: 'stop', values: daily.map((_, i) => (i > 20 && i !== 30 ? 49 + Math.floor(i / 5) * 0.5 : null)) },
];
const tile = (over: Partial<CmTile> = {}): CmTile => ({
  symbol: 'ANT', href: '', bars: daily, bands: [], lines: [], stats: [], why: '', markers: [
    { date: daily[22].t, kind: 'buy', label: '▲' }, { date: daily[30].t, kind: 'sell', label: '▼' },
  ], curves, ...over,
} as CmTile);
const html = (el: JSX.Element) => {
  const { container } = render(<MemoryRouter>{el}</MemoryRouter>);
  const out = container.innerHTML;
  cleanup();
  return out;
};

describe('NEGATIVE: a chart with no curve style option is HEAD\'s markup byte for byte', () => {
  it('daily card with channel-like curves, gaps and a mid label', () => {
    expect(html(<PatternChart tile={tile()} />)).toMatchSnapshot();
  });
  it('chartOnly, fitted viewW and height, no volume average (the Antonacci call shape)', () => {
    expect(html(<PatternChart tile={tile()} chartOnly viewW={620} height={260} volAvg={false} />)).toMatchSnapshot();
  });
  it('bold Watch frame with the same curves', () => {
    expect(html(<PatternChart tile={tile()} chartOnly emaStyle="bold" height={180} />)).toMatchSnapshot();
  });
});
