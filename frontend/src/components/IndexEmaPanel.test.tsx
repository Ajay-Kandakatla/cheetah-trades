/* IndexEmaPanel — the facts beside each 🧭 index chart (2026-12-28, spec ema-overlay addendum §3.5, §4 V). NEGATIVES: every
 * unknown is spelled out, no verdict word in any state, the panel is never laid over the chart. */
import { describe, expect, it } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import type { ComponentProps } from 'react';
import { IndexEmaPanel } from './IndexEmaPanel';
import { emaCurvesFromBars } from '../lib/emaOverlay';
import { EMA_TRIO, type EmaPeriod } from '../lib/emaTrio';

type Props = ComponentProps<typeof IndexEmaPanel>;
const ALL = new Set<EmaPeriod>([9, 21, 50]);
/** 500 invented closes, no market data: the same formula as `made_up_closes` in backend/tests/test_index_ema_2026_12_28.py,
 *  whose own loop pins the same three numbers (311.31, 308.85, 313.07). */
const SYN = Array.from({ length: 500 }, (_, i) =>
  (20000 + 20 * i + 120 * Math.abs(((i + 55) % 120) - 60) + (((i * 37) % 11) - 5) * 20) / 100);
const curvesOf = (closes: number[]) => emaCurvesFromBars(closes.map((c) => ({ c })));
const WEEKLY = {
  week_end: '2033-03-18', weeks: 104, closes: [330, 330, 330, 330, 330, 316.6], dates: [],
  curves: [
    { tone: 'ema9', values: [320, 319, 318, 317, 315, 312.79] },
    { tone: 'ema21', values: [326, 325, 324, 323, 321, 319.36] },
    { tone: 'ema50', values: [308, 308, 308, 308, 308, 307.33] },
  ],
};
const QUOTE = { state: 'ok', px: 315.2, date: '2033-03-21', time_et: '19:10', session: 'afterhours', is_today: true };
const READ = { basis: 'stored_history', history_bars: 500, reason: null, weekly: WEEKLY, weekly_reason: null, quote: QUOTE };
const props = (over: Partial<Props> = {}): Props => ({
  symbol: 'SYN', asOf: '2033-03-18', closes: SYN, curves: curvesOf(SYN), served: true, read: READ, hasQuote: true,
  ceiling: { lo: 321.4, hi: 326.1, kind: 'demand', dist_pct: 1.52 }, floor: { lo: 309.2, hi: 315.5, kind: 'supply', dist_pct: 0.35 },
  on: ALL, ...over,
});
const draw = (over: Partial<Props> = {}) => render(<IndexEmaPanel {...props(over)} />).container;
const line = (c: HTMLElement, k: string) => c.querySelector(`[data-line="${k}"]`)?.textContent ?? null;
const rows = (c: HTMLElement) => [...c.querySelectorAll('tbody tr')].map((r) => [...r.children].map((x) => x.textContent!.trim()));
const short = (n: number, over: Partial<Props> = {}) => { const c = SYN.slice(-n); return draw({ closes: c, curves: curvesOf(c), served: false, ...over }); };

describe('the panel text', () => {
  it('prints the three reads, each on its own date', () => {
    const c = draw();
    expect(c.querySelector('.ixe-close')!.textContent).toBe('Daily close 316.60 · 2033-03-18');
    expect(c.querySelector('.ixe-position')!.textContent).toBe('Above EMA 9, 21 and 50');
    expect(rows(c)).toEqual([
      ['EMA 9', '311.31', 'above', '+5.29', '1.70%', '↑', '↑'],
      ['EMA 21', '308.85', 'above', '+7.75', '2.51%', '↑', '↑'],
      ['EMA 50', '313.07', 'above', '+3.53', '1.13%', '↑', '↑'],
    ]);
    expect(line(c, 'spread')).toBe('Order 50 > 9 > 21 · spread 1.33% of close, narrower than 1 day ago (1.54%) and 5 days ago (2.42%)');
    expect(line(c, 'below')).toBe('Potential support below: supply band 309.20 – 315.50, 1.10 away');
    expect(line(c, 'above')).toBe('Potential resistance above: demand band 321.40 – 326.10, 4.80 away');
    expect(line(c, 'weekly')).toBe('Weekly, week ended 2033-03-18, close 316.60: above 9 (312.79) and 50 (307.33), below 21 (319.36)'
      + ' · all three lower than 5 weeks ago · 104 weeks stored');
    expect(line(c, 'quote')).toBe('Live quote 315.20 · 2033-03-21 19:10 ET, after hours · against the levels stored at the 2033-03-18 close:'
      + ' above 9 (+3.89, 1.25%), 21 (+6.35, 2.06%) and 50 (+2.13, 0.68%)');
    expect(line(c, 'basis')).toBeNull();
    expect(c.querySelector('[data-line="weekly"]')!.getAttribute('title')).toMatch(/after 104 weeks, so a longer history gives a slightly different number\.$/);
  });
  it('is a named aside with a real table; arrows carry words; only the three swatches are coloured', () => {
    const c = draw();
    const aside = screen.getByRole('complementary', { name: 'SYN EMA read' });
    expect(within(aside).getAllByRole('rowheader')).toHaveLength(3);
    expect(within(aside).getAllByRole('img', { name: 'up from 1 session ago' })).toHaveLength(3);
    expect(within(aside).getAllByRole('img', { name: 'up from 5 sessions ago' })).toHaveLength(3);
    const styled = [...c.querySelectorAll('[style]')];
    expect(styled.map((e) => e.className)).toEqual(['ixe-dot', 'ixe-dot', 'ixe-dot']);
    expect(EMA_TRIO).toHaveLength(3);
  });
  it('below, mixed: minus signs on dollars only, sides grouped', () => {
    const flat = (v: number) => Array.from({ length: 6 }, () => v);
    const c = draw({
      closes: flat(100), curves: [{ tone: 'ema9', values: flat(100) }, { tone: 'ema21', values: flat(98) }, { tone: 'ema50', values: flat(105) }],
      ceiling: null, floor: null, read: { ...READ, quote: { ...QUOTE, px: 97, is_today: false } },
    });
    expect(c.querySelector('.ixe-position')!.textContent).toBe('Above EMA 21 · at EMA 9 · below EMA 50');
    expect(rows(c)[0]).toEqual(['EMA 9', '100.00', 'at', '0.00', '0.00%', '=', '=']);
    expect(rows(c)[2]).toEqual(['EMA 50', '105.00', 'below', '−5.00', '4.76%', '=', '=']);
    expect(line(c, 'spread')).toBe('Order 50 > 9 > 21 · spread 7.00% of close, the same as 1 day ago (7.00%) and 5 days ago (7.00%)');
    expect(line(c, 'above')).toBe('Potential resistance above: EMA 50 105.00, 5.00 away');
    expect(line(c, 'below')).toBe('Potential support below: EMA 21 98.00, 2.00 away');
    expect(line(c, 'quote')).toMatch(/^Last quote 97\.00 .*: below 9 \(−3\.00, 3\.00%\), 21 \(−1\.00, 1\.02%\) and 50 \(−8\.00, 7\.62%\)$/);
  });
  it('mixed weekly directions name each average', () => {
    const w = { ...WEEKLY, curves: [WEEKLY.curves[0], WEEKLY.curves[1], { tone: 'ema50', values: [300, 301, 302, 303, 304, 307.33] }] };
    expect(line(draw({ read: { ...READ, weekly: w } }), 'weekly')).toContain('against 5 weeks ago: 9 and 21 lower, 50 higher');
  });
});

describe('NEGATIVE: every unknown is spelled out', () => {
  it.each([[8, 9], [20, 21], [40, 50]])('%i bars: EMA %i', (n, p) => {
    const c = short(n);
    const row = [...c.querySelectorAll('tbody tr')].find((r) => r.textContent!.startsWith(`EMA ${p}`))!;
    expect(row.textContent).toBe(`EMA ${p} · unknown, needs ${p} daily bars (${n} here)`);
    expect(line(c, 'spread')).toBe('Spread unknown, needs all three EMAs');
    expect(c.textContent).not.toMatch(/NaN|null|undefined/);
  });
  it('exactly 50 drawn bars → starts on the next bar, never "needs 50 (50 here)"', () => {
    expect(rows(short(50))[2][1]).toBe('· unknown, starts on the next bar');
  });
  it('under six values → the "5 days" cell is – and says what it needs', () => {
    const cell = short(12).querySelector('tbody tr')!.lastElementChild!;
    expect([cell.textContent, cell.getAttribute('title')]).toEqual(['–', 'needs 5 earlier values']);
  });
  it('an unproved history says the EMAs are the chart\'s own, and why; the weekly read is unavailable', () => {
    const why = 'stored history stops at 2026-09-01';
    const c = short(200, { read: { ...READ, basis: 'served_bars', reason: why, weekly: null, weekly_reason: why } });
    expect(line(c, 'basis')).toBe(`These EMAs start from this chart's own bars (${why})`);
    expect(line(c, 'weekly')).toBe(`Weekly unavailable: ${why}`);
  });
  it('34 weeks → the 50-week alone is unknown', () => {
    const w = { ...WEEKLY, weeks: 34, curves: WEEKLY.curves.slice(0, 2) };
    const c = draw({ read: { ...READ, weekly: w } });
    expect(line(c, 'weekly')).toContain('50-week unknown, needs 50 completed weeks (34 stored)');
    expect(line(c, 'weekly')).toContain('above 9 (312.79), below 21 (319.36)');
    expect(c.querySelector('[data-line="weekly"]')!.getAttribute('title')).toBeNull();
  });
  it('no level on a side', () => {
    const c = draw({ ceiling: null });
    expect(line(c, 'above')).toBe('No stored level above');
    const low = Array.from({ length: 6 }, () => 1);
    expect(line(draw({ closes: low, floor: null }), 'below')).toBe('No stored level below');
  });
  it.each([
    ['no_quote', 'No live quote. Closed read only.'],
    ['undated', 'The live quote has no time stamp, so it is not compared.'],
    ['same_session', 'The last trade is from the same session as the close.'],
    ['basis', 'The live quote and the stored close are on different price bases, so they are not compared.'],
  ])('quote %s', (state, text) => {
    expect(line(draw({ read: { ...READ, quote: { state } } }), 'quote')).toBe(text);
  });
  it('an older API with neither key: the browser\'s curves, no weekly, no comparison', () => {
    const c = draw({ served: false, read: undefined });
    expect(rows(c)[2][1]).toBe('313.07');
    expect(line(c, 'basis')).toBe("These EMAs start from this chart's own bars");
    expect(line(c, 'weekly')).toBe('Weekly unavailable: none was served');
    expect(line(c, 'quote')).toBe('The live quote has no time stamp, so it is not compared.');
    expect(line(draw({ served: false, read: undefined, hasQuote: false }), 'quote')).toBe('No live quote. Closed read only.');
  });
  it('a live quote never moves the closed read or its date', () => {
    const closed = (c: HTMLElement) => c.querySelector('.ixe-close')!.textContent + c.querySelector('table')!.textContent
      + ['spread', 'below', 'above', 'weekly'].map((k) => line(c, k)).join('');
    expect(closed(draw({ read: { ...READ, quote: { ...QUOTE, px: 5 } } }))).toBe(closed(draw()));
  });
});

it('an EMA switched off keeps its row, greyed, and every fact still uses it', () => {
  const c = draw({ on: new Set<EmaPeriod>([9, 21]) });
  const off = c.querySelector('tr[data-off]')!;
  expect(c.querySelectorAll('tr[data-off]')).toHaveLength(1);
  expect(off.textContent).toMatch(/^EMA 50 line off313\.07above/);
  expect(line(c, 'spread')).toMatch(/^Order 50 > 9 > 21/);
  expect(c.querySelector('.ixe-position')!.textContent).toBe('Above EMA 9, 21 and 50');
});

it('NEGATIVE: no verdict word in any state, text or title', () => {
  const states = [
    draw(), draw({ served: false, read: undefined }), draw({ on: new Set() }), draw({ ceiling: null, floor: null }), short(5), short(40), short(50),
    ...['no_quote', 'undated', 'same_session', 'basis'].map((state) => draw({ read: { ...READ, quote: { state } } })),
    draw({ read: { ...READ, weekly: { ...WEEKLY, weeks: 34, curves: [] } } }),
  ];
  const banned = /\b(bullish|bearish|strong|weak|held|holds|reversal|bounce|short|long|buy|sell|signal|testing|near|edge|will|should|entry|target|forecast|predict|recommend|backtest)\b/i;
  for (const c of states) {
    expect(c.textContent).not.toMatch(banned);
    for (const e of c.querySelectorAll('[title],[aria-label]')) expect(`${e.getAttribute('title')} ${e.getAttribute('aria-label')}`).not.toMatch(banned);
  }
});

describe('the layout rules', () => {
  /** Read from disk: this runner serves a stylesheet as an empty module, `?raw` included. */
  const sheet = async (path: string): Promise<string> => {
    const { readFileSync } = await import(/* @vite-ignore */ ['node', 'fs'].join(':')) as { readFileSync: (p: string, e: string) => string };
    const cwd = (globalThis as unknown as { process: { cwd: () => string } }).process.cwd();
    return readFileSync(`${cwd}/src/${path}`, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/\s+/g, ' ');
  };
  it('cards one per row; body two columns, one at 900 px and under; nothing laid over the chart', async () => {
    const cards = (await sheet('styles.css')).match(/\.iz-cards \{[^}]*\}/g)!;
    expect(cards).toHaveLength(1);
    expect(cards[0]).toContain('grid-template-columns: minmax(0, 1fr);');
    const f = await sheet('styles/indexEma.css');
    const phone = f.indexOf('@media (max-width: 900px)');
    expect(phone).toBeGreaterThan(0);
    expect(f.slice(0, phone)).toContain('.iz-body { display: grid; grid-template-columns: minmax(0, 1fr) 20rem;');
    expect(f.slice(phone)).toContain('.iz-body { grid-template-columns: minmax(0, 1fr); }');
    expect(f).not.toMatch(/position: (absolute|fixed)|#[0-9a-f]{3,8}\b/i);
    expect(f).toMatch(/\.ixe-table \{ width: 100%; min-width: 0;/);   // the app's bare `table` rule is 1400 px wide
  });
});
