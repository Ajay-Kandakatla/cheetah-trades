import { describe, it, expect } from 'vitest';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { PatternChart } from './PatternChart';
import { toneColor, type CmBar, type CmCurve, type CmMarker, type CmTile } from '../lib/chartMaps';

/* 📈 Golden Cross (2026-12-20, golden_cross spec §3.6). Ajay: "Where 50day MA crosses over 200 MA?". The served
 * `50 × 200` marker (`kind: 'ma_cross'`) draws like the SEPA card's stage_turn — the gold dashed line, the label at the
 * BOTTOM of the price pane on the side with room — under its OWN class `pc-ma-cross`. The two served curves (`sma50`,
 * `sma200`) draw as two polylines in their own tones. Every other marker kind is unchanged. */

const N = 30;
const bars: CmBar[] = Array.from({ length: N }, (_, i) => ({
  t: `2026-11-${String(i + 1).padStart(2, '0')}`, o: 100, h: 102, l: 98, c: 100 + (i % 2 ? 0.5 : -0.5), v: 1000,
}));
const curves: CmCurve[] = [
  { tone: 'sma50', label: '50 SMA', values: bars.map((_, i) => (i < 3 ? null : 99 + i * 0.05)) },
  { tone: 'sma200', label: '200 SMA', values: bars.map((_, i) => (i < 5 ? null : 100.2 - i * 0.01)) },
];
const tile = (markers: CmMarker[], withCurves = false): CmTile => ({
  symbol: 'GCX', href: '/sepa/GCX', bars, bands: [], lines: [], markers, stats: [], why: '',
  ...(withCurves ? { curves } : {}),
} as CmTile);
const draw = (t: CmTile) => render(<MemoryRouter><PatternChart tile={t} chartOnly /></MemoryRouter>);
const cross = (date: string): CmMarker => ({ date, kind: 'ma_cross', label: '50 × 200' });

describe('PatternChart — 📈 ma_cross marker', () => {
  it('a right-half cross: g.pc-ma-cross, dashed gold line, label text-anchor end, left of the line, at the bottom', () => {
    const { container } = draw(tile([cross('2026-11-28')]));
    const g = container.querySelector('g.pc-ma-cross')!;
    expect(g).toBeTruthy();
    const ln = g.querySelector('line')!;
    expect(ln.getAttribute('stroke-dasharray')).toBe('3,3');
    expect(ln.getAttribute('stroke')).toBe('var(--gold, #c9a227)');
    const tx = g.querySelector('text')!;
    expect(tx.getAttribute('text-anchor')).toBe('end');
    expect(Number(tx.getAttribute('x'))).toBeCloseTo(Number(ln.getAttribute('x1')) - 3, 5);
    expect(Number(tx.getAttribute('y'))).toBeCloseTo(Number(ln.getAttribute('y2')) - 4, 5);
    expect(tx.textContent).toBe('50 × 200');
    expect(g.querySelector('title')!.textContent).toBe('50 × 200');
    expect(container.querySelector('g.pc-stage-turn')).toBeNull();
  });

  it('a left-half cross: label text-anchor start, right of the line', () => {
    const { container } = draw(tile([cross('2026-11-03')]));
    const g = container.querySelector('g.pc-ma-cross')!;
    const ln = g.querySelector('line')!;
    const tx = g.querySelector('text')!;
    expect(tx.getAttribute('text-anchor')).toBe('start');
    expect(Number(tx.getAttribute('x'))).toBeCloseTo(Number(ln.getAttribute('x1')) + 3, 5);
  });

  it('NEGATIVE: a stage_turn marker still renders pc-stage-turn, never pc-ma-cross', () => {
    const { container } = draw(tile([{ date: '2026-11-28', kind: 'stage_turn', label: 'S1→S2' }]));
    expect(container.querySelector('g.pc-stage-turn')).toBeTruthy();
    expect(container.querySelector('g.pc-ma-cross')).toBeNull();
  });

  it('NEGATIVE: an unknown kind still draws the default marker (top label, no anchor, no ma-cross class)', () => {
    const { container } = draw(tile([{ date: '2026-11-28', kind: 'something_new', label: 'X1' }]));
    expect(container.querySelector('g.pc-ma-cross')).toBeNull();
    expect(container.querySelector('g.pc-stage-turn')).toBeNull();
    const tx = Array.from(container.querySelectorAll('svg.cm-svg text')).find((t) => t.textContent === 'X1')!;
    expect(tx).toBeTruthy();
    expect(tx.hasAttribute('text-anchor')).toBe(false);
  });

  it('NEGATIVE: a cross dated off the bars draws nothing', () => {
    const { container } = draw(tile([cross('2026-12-25')]));
    expect(container.querySelector('g.pc-ma-cross')).toBeNull();
    expect(container.textContent).not.toContain('50 × 200');
  });

  it('the two served curves draw as paths in their own tones (sma50 --cm-vcp, sma200 gold)', () => {
    const { container } = draw(tile([cross('2026-11-28')], true));
    const strokes = Array.from(container.querySelectorAll('svg.cm-svg polyline')).map((p) => p.getAttribute('stroke'));
    expect(toneColor('sma50')).toBe('var(--cm-vcp, #2563eb)');
    expect(strokes).toContain(toneColor('sma50'));
    expect(strokes).toContain(toneColor('sma200'));
    expect(toneColor('sma50')).not.toBe(toneColor('sma200'));
  });

  it('NEGATIVE: no NaN / undefined in any SVG attribute or text', () => {
    const { container } = draw(tile([cross('2026-11-28')], true));
    for (const el of Array.from(container.querySelectorAll('svg *'))) {
      for (const a of Array.from(el.attributes)) {
        expect(a.value, `${el.tagName}[${a.name}]`).not.toMatch(/NaN|undefined/);
      }
    }
    expect(container.querySelector('svg')!.textContent || '').not.toMatch(/NaN|undefined/);
  });
});
