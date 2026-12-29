/* PatternChart and the EMA 9 / 21 / 50 trio (2026-12-28, spec ema-overlay rev 2 §4 A). NEGATIVES: a tile that only carries
 * `ema_overlay` draws no EMA line; under look="video" the 50 is thin and never labelled; a flat 50 level never looks like
 * the 50 curve. */
import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { PatternChart } from './PatternChart';
import { EMA50_LEVEL_COLOR, toneColor, type CmCurve, type CmTile } from '../lib/chartMaps';
import { emaCurvesFromBars, withEmaOverlay } from '../lib/emaOverlay';
import { EMA_TRIO, type EmaTone } from '../lib/emaTrio';

const mk = (n: number) => Array.from({ length: n }, (_, i) => ({
  t: `2026-12-28 ${String(9 + Math.floor(i / 60)).padStart(2, '0')}:${String(i % 60).padStart(2, '0')}`,
  o: 10, h: 10.3, l: 9.7, c: 10 + (i % 3) * 0.05, v: 1000 + i,
}));
const N = 40;
const flat = (tone: EmaTone, v: number, label: string): CmCurve => ({ tone, label, values: Array.from({ length: N }, () => v) });
const trio = () => [flat('ema9', 10.05, '9 EMA'), flat('ema21', 9.95, '21 EMA'), flat('ema50', 9.85, '50 EMA')];
const tile = (over: Partial<CmTile> = {}): CmTile => ({
  symbol: 'QQQ', href: '/sepa/QQQ', bars: mk(N), bands: [], lines: [], markers: [], stats: [], why: '', curves: trio(), ...over,
});
const draw = (t: CmTile, props: Record<string, unknown> = {}) =>
  render(<MemoryRouter><PatternChart tile={t} {...props} /></MemoryRouter>).container;
/** The candle groups (a <g> holding exactly one wick line and one body rect). */
const candles = (c: HTMLElement) => [...c.querySelectorAll('svg > g')]
  .filter((x) => x.children.length === 2 && x.children[0].tagName === 'line' && x.children[1].tagName === 'rect');
const colour = (tone: EmaTone) => EMA_TRIO.find((s) => s.tone === tone)!.color;
const of = (c: HTMLElement, tone: EmaTone) => [...c.querySelectorAll(`polyline[stroke="${colour(tone)}"]`)];
const ALL = new Set([9, 21, 50] as const);

describe('the drawn lines', () => {
  it('bold: 50, 21, 9 in DOM order, after the candles, 2 px', () => {
    const c = draw(tile(), { emaStyle: 'bold' });
    const g = c.querySelector('g.pc-ema-bold')!;
    expect([...g.querySelectorAll('polyline')].map((p) => [p.getAttribute('data-tone'), p.getAttribute('stroke'), p.getAttribute('stroke-width')]))
      .toEqual([['ema50', colour('ema50'), '2'], ['ema21', colour('ema21'), '2'], ['ema9', colour('ema9'), '2']]);
    const all = [...c.querySelectorAll('*')];
    const lastCandle = candles(c).at(-1)!;
    expect(all.indexOf(lastCandle)).toBeGreaterThan(0);
    expect(all.indexOf(lastCandle)).toBeLessThan(all.indexOf(g));
    expect([...c.querySelectorAll('text')].find((t) => t.textContent === '50 EMA 9.85')!.getAttribute('fill')).toBe(colour('ema50'));
  });
  it('ordinary charts: one line per tone, all three at 2 px', () => {
    const c = draw(tile());
    for (const s of EMA_TRIO) {
      expect(of(c, s.tone)).toHaveLength(1);
      expect(of(c, s.tone)[0].getAttribute('stroke-width')).toBe('2');
    }
  });
  it.each([{}, { emaStyle: 'bold' }])('a null splits the line, never joined through (%o)', (props) => {
    const c50 = flat('ema50', 9.9, '50 EMA');
    c50.values[20] = null;
    expect(of(draw(tile({ curves: [c50] }), props), 'ema50')).toHaveLength(2);
  });
  it('50 bars → no 50 line and no stray 50 label; 51 → exactly one line', () => {
    const at = (n: number) => { const bars = mk(n); return draw(withEmaOverlay(tile({ bars, curves: [], ema_overlay: emaCurvesFromBars(bars) }), ALL)); };
    const c50 = at(50);
    expect(of(c50, 'ema50')).toHaveLength(0);
    expect(of(c50, 'ema21')).toHaveLength(1);
    expect(c50.textContent).not.toMatch(/50 EMA/);
    expect(of(at(51), 'ema50')).toHaveLength(1);
  });
  it("fit: 'last' — the early values outside the range are a gap; the candles keep their scale", () => {
    const values = Array.from({ length: N }, (_, i) => (i < 20 ? 10.8 : 10));
    const body = (c: HTMLElement) => candles(c)[2].children[1].getAttribute('height');
    const none = draw(tile({ curves: [] }));
    const fit = draw(tile({ curves: [{ tone: 'ema50', label: '50 EMA', values, fit: 'last' }] }));
    const plain = draw(tile({ curves: [{ tone: 'ema50', label: '50 EMA', values }] }));
    expect(of(fit, 'ema50')).toHaveLength(1);
    expect(of(fit, 'ema50')[0].getAttribute('points')!.split(' ')).toHaveLength(20);
    expect(of(plain, 'ema50')[0].getAttribute('points')!.split(' ')).toHaveLength(N);     // NEGATIVE: without fit, all of it
    expect(body(fit)).toBe(body(none));
    expect(body(plain)).not.toBe(body(none));
  });
  it('noLabel: the line draws, its right-edge label does not; the others keep theirs', () => {
    const [a, b, c50] = trio();
    const c = draw(tile({ curves: [a, b, { ...c50, noLabel: true }] }));
    expect(of(c, 'ema50')).toHaveLength(1);
    const text = [...c.querySelectorAll('svg text')].map((t) => t.textContent);
    expect(text).toContain('9 EMA 10.05');
    expect(text.some((t) => /50 EMA/.test(t || ''))).toBe(false);
  });
});

describe('level against curve', () => {
  it("Luk's flat daily 50 stays blue and dashed beside a solid orange 5-min 50", () => {
    const c = draw(tile({
      curves: [flat('ema50', 9.85, '5-min 50 EMA')],
      lines: [{ price: 10.2, label: 'daily 50 EMA 10.20', tone: 'ema50', src: 'luk_ma' }],
    }), { emaStyle: 'bold' });
    const level = c.querySelector('line[data-tone="ema50"]')!;
    expect(level.getAttribute('stroke')).toBe(EMA50_LEVEL_COLOR);
    expect(level.getAttribute('stroke-dasharray')).toBe('5,4');
    const line = of(c, 'ema50')[0];
    expect(line.getAttribute('stroke-dasharray')).toBeNull();
    const fill = (s: string) => [...c.querySelectorAll('svg text')].find((t) => t.textContent === s)!.getAttribute('fill');
    expect(fill('daily 50 EMA 10.20')).toBe(EMA50_LEVEL_COLOR);
    expect(fill('5-min 50 EMA 9.85')).toBe(toneColor('ema50'));
  });
});

describe('NEGATIVES', () => {
  it('a tile with only `ema_overlay` draws no EMA line, and renders as if the key were not there', () => {
    const base = tile({ curves: [] });
    const c = draw({ ...base, ema_overlay: trio() });
    for (const s of EMA_TRIO) expect(of(c, s.tone)).toHaveLength(0);
    const strip = (h: string) => h.replace(/:r[0-9a-z]+:/g, '');
    expect(strip(c.innerHTML)).toBe(strip(draw(base).innerHTML));
  });
  it('look="video": the 9 and 21 as before, plus one 1.2-wide 50 under them with no label', () => {
    const c = draw(tile(), { look: 'video' });
    const g = c.querySelector('g.pc-ema-bold')!;
    expect([...g.querySelectorAll('polyline')].map((p) => [p.getAttribute('data-tone'), p.getAttribute('stroke-width')]))
      .toEqual([['ema50', '1.2'], ['ema21', '2'], ['ema9', '2']]);
    const text = [...c.querySelectorAll('svg text')].map((t) => t.textContent);
    expect(text).toEqual(expect.arrayContaining(['9 EMA 10.05', '21 EMA 9.95']));
    expect(text.some((t) => /50 EMA/.test(t || ''))).toBe(false);
  });
  it('look="video" without a 50 draws no 50, and its 9 and 21 do not move when one is there', () => {
    const two = draw(tile({ curves: trio().slice(0, 2) }), { look: 'video' });
    const three = draw(tile({ curves: [...trio().slice(0, 2), { ...trio()[2], fit: 'last' as const }] }), { look: 'video' });
    expect(of(two, 'ema50')).toHaveLength(0);
    for (const t of ['ema9', 'ema21'] as const) expect(of(three, t)[0].getAttribute('points')).toBe(of(two, t)[0].getAttribute('points'));
  });
});
