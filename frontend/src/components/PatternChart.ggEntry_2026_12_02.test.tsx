/* 🚩👀 GG's own entry lines on the chart (2026-12-02, spec ggentry §3.6 / §4.3, package fe-chart).
 * Ajay 2026-12-02: "Like stem for example looks really good to enter but pull back is what GG rules say.. Show me GG
 * based entry atleast So I stay away". PatternChart is NOT edited: the served `gg_level` / `gg_enter` / `stop` lines
 * draw dashed with their served labels, a `ctx` line never moves the scale, and an empty `lines` renders exactly as
 * before. NEGATIVES: a far line or an outside `ctx` line draws nothing and leaves the markup unchanged. */
import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { PatternChart } from './PatternChart';
import type { CmLine, CmTile } from '../lib/chartMaps';

// candles 98 … 102 → series height 4.
const bars = Array.from({ length: 30 }, (_, i) => ({
  t: `2026-11-${String(i + 1).padStart(2, '0')}`, o: 100, h: 102, l: 98, c: 100 + (i % 2 ? 0.5 : -0.5), v: 1000,
}));

const trig = (price: number, over: Partial<CmLine> = {}): CmLine => ({
  price, label: `🎾 GG trigger ${price.toFixed(2)}`, tone: 'gg_level', text: price.toFixed(2), src: 'gg',
  setup: 'reversal_squeeze', kind: 'trigger', ...over,
});
const stop = (price: number, over: Partial<CmLine> = {}): CmLine => ({
  price, label: `🎾 stop ${price.toFixed(2)}`, tone: 'stop', text: price.toFixed(2), src: 'gg',
  setup: 'reversal_squeeze', kind: 'stop', ...over,
});

const tile = (lines: CmLine[]): CmTile => ({
  symbol: 'STEM', href: '/sepa/STEM', bars, bands: [], markers: [], stats: [], why: '', lines,
});

const draw = (t: CmTile) => render(<MemoryRouter><PatternChart tile={t} /></MemoryRouter>);
const svg = (c: HTMLElement) => c.querySelector('svg.cm-svg') as SVGSVGElement;
const lineOf = (c: HTMLElement, tone: string) =>
  Array.from(c.querySelectorAll(`svg.cm-svg line[data-tone="${tone}"]`));
const gutter = (c: HTMLElement) =>
  Array.from(c.querySelectorAll('svg.cm-svg text')).map((t) => t.textContent || '');
const markup = (t: CmTile) => {
  const { container, unmount } = draw(t);
  const html = svg(container).outerHTML;
  unmount();
  return html;
};

describe('PatternChart — 🚩👀 GG entry lines', () => {
  it('a gg_level trigger + a stop draw dashed 5,4 with the served labels, character for character', () => {
    const { container } = draw(tile([trig(101.56), stop(98.43)]));
    const [lv] = lineOf(container, 'gg_level');
    const [st] = lineOf(container, 'stop');
    expect(lv.getAttribute('stroke-dasharray')).toBe('5,4');
    expect(st.getAttribute('stroke-dasharray')).toBe('5,4');
    expect(lv.getAttribute('stroke')).toBe('var(--text-muted, #94a3b8)');
    expect(st.getAttribute('stroke')).toBe('var(--negative, #ef4444)');
    expect(gutter(container)).toContain('🎾 GG trigger 101.56');
    expect(gutter(container)).toContain('🎾 stop 98.43');
  });

  it('a gg_enter line draws green and dashed with its served label', () => {
    const { container } = draw(tile([trig(101.84, { tone: 'gg_enter', label: '💋 GG pull-back 101.84' })]));
    const [ln] = lineOf(container, 'gg_enter');
    expect(ln.getAttribute('stroke')).toBe('var(--positive, #22c55e)');
    expect(ln.getAttribute('stroke-dasharray')).toBe('5,4');
    expect(gutter(container)).toContain('💋 GG pull-back 101.84');
  });

  it('NEGATIVE: gg_enter is dashed, unlike the solid BUY of the same colour', () => {
    const { container } = draw(tile([
      trig(101, { tone: 'gg_enter', label: '💋 GG pull-back 101.00' }),
      { price: 99, label: 'BUY 99', tone: 'buy' },
    ]));
    expect(lineOf(container, 'buy')[0].hasAttribute('stroke-dasharray')).toBe(false);
    expect(lineOf(container, 'gg_enter')[0].getAttribute('stroke-dasharray')).toBe('5,4');
  });

  it('two pairs inside the bars\' range (the second ctx) → all four lines and all four labels', () => {
    const lines = [
      trig(101.5), stop(98.5),
      trig(101, { ctx: true, setup: 'kiss_fly', label: '💋 GG trigger 101.00' }),
      stop(99, { ctx: true, setup: 'kiss_fly', label: '💋 stop 99.00' }),
    ];
    const { container } = draw(tile(lines));
    expect(lineOf(container, 'gg_level')).toHaveLength(2);
    expect(lineOf(container, 'stop')).toHaveLength(2);
    for (const l of lines) expect(gutter(container)).toContain(l.label);
  });

  it('a ctx line that already falls inside the domain is drawn with its label', () => {
    const { container } = draw(tile([trig(100.5, { ctx: true })]));
    expect(lineOf(container, 'gg_level')).toHaveLength(1);
    expect(gutter(container)).toContain('🎾 GG trigger 100.50');
  });

  it('a non-ctx line half a height above the bars moves the scale and draws (today\'s behaviour)', () => {
    const { container } = draw(tile([trig(104)]));
    expect(lineOf(container, 'gg_level')).toHaveLength(1);
    expect(gutter(container)).toContain('🎾 GG trigger 104.00');
    expect(markup(tile([trig(104)]))).not.toBe(markup(tile([])));
  });

  it('NEGATIVE: the same line WITH ctx is outside the domain → no line, no label, markup equal to no lines', () => {
    const { container } = draw(tile([trig(104, { ctx: true })]));
    expect(lineOf(container, 'gg_level')).toHaveLength(0);
    expect(gutter(container)).not.toContain('🎾 GG trigger 104.00');
    expect(markup(tile([trig(104, { ctx: true })]))).toBe(markup(tile([])));
  });

  it('NEGATIVE: a GG line farther than one series-height draws nothing and leaves the y-domain (markup) unchanged', () => {
    const far = [trig(106.5), stop(93.5)];
    const { container } = draw(tile(far));
    expect(lineOf(container, 'gg_level')).toHaveLength(0);
    expect(lineOf(container, 'stop')).toHaveLength(0);
    expect(gutter(container).some((t) => t.includes('GG trigger') || t.includes('stop'))).toBe(false);
    expect(markup(tile(far))).toBe(markup(tile([])));
  });

  it('NEGATIVE: lines: [] renders the same markup every time, with no plan line and no GG label', () => {
    const a = markup(tile([]));
    const b = markup(tile([]));
    expect(a).toBe(b);
    const { container } = draw(tile([]));
    expect(container.querySelectorAll('svg.cm-svg line[data-tone]')).toHaveLength(0);
    expect(gutter(container).some((t) => t.includes('GG'))).toBe(false);
  });
});
