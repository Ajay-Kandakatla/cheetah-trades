import { describe, it, expect } from 'vitest';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { PatternChart } from './PatternChart';
import type { CmBar, CmMarker, CmTile } from '../lib/chartMaps';
import { STAGE_TURN_MARKER_KIND } from '../lib/sepaCardChart';

/* 🆕 The SEPA card's Stage 2 turn marker (2026-12-18). The same gold dashed line as the default marker; its label at
 * the BOTTOM of the price pane, on the side with room (`end` left of the line in the right half, `start` right of it
 * in the left half). Every other marker kind renders as before. */

const bars: CmBar[] = Array.from({ length: 30 }, (_, i) => ({
  t: `2026-11-${String(i + 1).padStart(2, '0')}`, o: 100, h: 102, l: 98, c: 100 + (i % 2 ? 0.5 : -0.5), v: 0,
}));
const tile = (markers: CmMarker[]): CmTile => ({
  symbol: 'TURN', href: '/sepa/TURN', bars, bands: [], lines: [], markers, stats: [], why: '',
});
const draw = (markers: CmMarker[]) =>
  render(<MemoryRouter><PatternChart tile={tile(markers)} chartOnly /></MemoryRouter>);

const turn = (date: string): CmMarker => ({ date, kind: STAGE_TURN_MARKER_KIND, label: '🆕 S1→S2 · Nov 28' });

describe('PatternChart — stage_turn marker', () => {
  it('6. a far-right bar: dashed gold line, label text-anchor end, left of the line, at the bottom', () => {
    const { container } = draw([turn('2026-11-29')]);
    const g = container.querySelector('g.pc-stage-turn')!;
    expect(g).toBeTruthy();
    const ln = g.querySelector('line')!;
    expect(ln.getAttribute('stroke-dasharray')).toBe('3,3');
    expect(ln.getAttribute('stroke')).toBe('var(--gold, #c9a227)');
    const tx = g.querySelector('text')!;
    expect(tx.getAttribute('text-anchor')).toBe('end');
    expect(Number(tx.getAttribute('x'))).toBeCloseTo(Number(ln.getAttribute('x1')) - 3, 5);
    expect(Number(tx.getAttribute('y'))).toBeCloseTo(Number(ln.getAttribute('y2')) - 4, 5);
    expect(tx.textContent).toBe('🆕 S1→S2 · Nov 28');
    expect(g.querySelector('title')!.textContent).toBe('🆕 S1→S2 · Nov 28');
  });

  it('6. a left-half bar: label text-anchor start, right of the line', () => {
    const { container } = draw([turn('2026-11-03')]);
    const g = container.querySelector('g.pc-stage-turn')!;
    const ln = g.querySelector('line')!;
    const tx = g.querySelector('text')!;
    expect(tx.getAttribute('text-anchor')).toBe('start');
    expect(Number(tx.getAttribute('x'))).toBeCloseTo(Number(ln.getAttribute('x1')) + 3, 5);
  });

  it('30. a marker date that is not a bar draws nothing', () => {
    const { container } = draw([turn('2026-12-25')]);
    expect(container.querySelector('g.pc-stage-turn')).toBeNull();
    expect(container.textContent).not.toContain('S1→S2');
  });

  it('31. an untyped marker keeps the default: label at x + 3 near the top, "confirmed" when unlabeled, no anchor', () => {
    const { container } = draw([{ date: '2026-11-29' }]);
    expect(container.querySelector('g.pc-stage-turn')).toBeNull();
    const texts = Array.from(container.querySelectorAll('svg.cm-svg text')).filter((t) => t.textContent === 'confirmed');
    expect(texts).toHaveLength(1);
    const tx = texts[0];
    const ln = tx.parentElement!.querySelector('line')!;
    expect(Number(tx.getAttribute('x'))).toBeCloseTo(Number(ln.getAttribute('x1')) + 3, 5);
    expect(tx.getAttribute('y')).toBe('19');
    expect(tx.hasAttribute('text-anchor')).toBe(false);
    expect(ln.getAttribute('stroke-dasharray')).toBe('3,3');
  });

  it('31. a buy marker is still the candle-anchored tag, not the turn line', () => {
    const { container } = draw([{ date: '2026-11-29', kind: 'buy', label: 'BUY' }]);
    expect(container.querySelector('g.pc-stage-turn')).toBeNull();
    const tag = Array.from(container.querySelectorAll('svg.cm-svg text')).find((t) => t.textContent === 'BUY')!;
    expect(tag.getAttribute('text-anchor')).toBe('middle');
    expect(tag.parentElement!.querySelector('rect')).toBeTruthy();
  });
});
