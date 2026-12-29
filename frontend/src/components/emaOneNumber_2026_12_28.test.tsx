/* One EMA, one printed number (2026-12-28, review of the one-cent mismatch). A served line carries `last`, the full-precision
 * average rounded once on the server; its `values` are shorter, for drawing. Chip, panel, gutter and the Antonacci column all
 * print `last`. All series are made up. NEGATIVES: another frame's number is never borrowed, no `last` reads as before, a
 * `last` with no line behind it is not printed, a flat average is never "up". */
import { cleanup, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it } from 'vitest';
import { AntonacciTop10 } from './AntonacciTop10';
import { EmaLegend } from './EmaLegend';
import { IndexEmaPanel } from './IndexEmaPanel';
import { curveLabels, pxText, type CmCurve, type CmTile } from '../lib/chartMaps';
import { emaLastNumber } from '../lib/ema';
import { emaStatesWithNumbers } from '../lib/emaNumbers';
import { emaCurvesFromBars, emaNote, emaStates, withEmaOverlay } from '../lib/emaOverlay';
import type { EmaPeriod } from '../lib/emaTrio';
import { readEmaFrame } from '../lib/indexEmaRead';

const DAY = '2033-03-18';
const FULL = 30.7154, DRAWN = 30.715;                // the drawn value alone prints 30.71, the column 30.72
const ALL = new Set<EmaPeriod>([9, 21, 50]);
const N = 60;
const flat = (v: number, n = N) => Array.from({ length: n }, () => v);
const line = (tone: string, v: number, last?: number | null): CmCurve => ({ tone, label: tone, values: flat(v), ...(last === undefined ? {} : { last }) }) as CmCurve;
const tile = (over: Partial<CmTile> = {}, c = 30.7): CmTile => ({
  symbol: 'SYN', href: '', why: '', stats: [], markers: [], bands: [], lines: [], curves: [],
  bars: flat(c).map((x) => ({ t: DAY, o: x, h: x + 1, l: x - 1, c: x, v: 1 })), ...over,
}) as CmTile;
const chips = (t: CmTile, frame: string, on = ALL) => {
  const { container } = render(<EmaLegend rows={[{ frame, states: emaStatesWithNumbers(t, on), served: true }]} onToggle={() => {}} />);
  return [...container.querySelectorAll('.ema-chip')].map((c) => c.textContent);
};
const topRow = (ema9: number) => ({
  as_of: DAY, market: { state: 'correction', text: 'wait' }, text: null,
  rows: [{ rank: 1, symbol: 'SYN', group: 'Made up', close: 30.7, buy_above: 32, stop: 29, risk_pct: 9.4, to_go_pct: 4, status: 'ready', tag: 'Watch only',
    split_ok: false, split_text: 'split history not proven', holding: ['setup done', 'splits not proven'],
    ema_daily: { as_of: DAY, bars: 500, basis: 'price', ema9, ema21: ema9, reason: null, text: null } }],
});
afterEach(cleanup);

it('the made-up case does differ when a number is read off the drawn value', () => {
  expect([pxText(DRAWN), pxText(FULL)]).toEqual(['30.71', '30.72']);
});

describe('the same average prints the same on every surface', () => {
  const served = tile({ ema_overlay: [line('ema9', DRAWN, FULL), line('ema21', DRAWN, FULL), line('ema50', DRAWN, FULL)] });
  it('chip = Antonacci column, line on or off, and the "splits not proven" label stays beside it', () => {
    const want = ['Daily EMA 9 30.72', 'Daily EMA 21 30.72', 'Daily EMA 50 30.72'];
    expect(chips(served, 'Daily')).toEqual(want);
    expect(chips(served, 'Daily', new Set())).toEqual(want);
    render(<MemoryRouter><AntonacciTop10 top={topRow(FULL)} /></MemoryRouter>);
    const row = screen.getByTestId('ant-top10-SYN');
    expect(within(row).getAllByRole('cell').slice(4, 6).map((c) => c.textContent)).toEqual(['30.72', '30.72']);
    expect(row.textContent).toContain('splits not proven');
  });
  it('the label in the chart\'s price gutter agrees with the chip; the line is still drawn at its own value', () => {
    const [l] = curveLabels(withEmaOverlay(served, ALL).curves);
    expect([l.label, l.price]).toEqual(['ema9 30.72', DRAWN]);
  });
  it('the index panel: daily level, quote and week', () => {
    const { container } = render(<IndexEmaPanel symbol="SYN" asOf={DAY} closes={flat(30.8)} curves={served.ema_overlay!} served hasQuote ceiling={null} floor={null} on={ALL}
      read={{ basis: 'stored_history', history_bars: 500, reason: null, weekly_reason: null, quote: { state: 'ok', px: 31, date: '2033-03-21', time_et: '10:00', session: 'rth', is_today: true },
        weekly: { week_end: DAY, weeks: 100, closes: flat(30.8, 6), dates: [], curves: [{ tone: 'ema9', values: flat(DRAWN, 6), last: FULL }] } }} />);
    const rows = [...container.querySelectorAll('tbody tr')].map((r) => [...r.children].map((x) => x.textContent!.trim()));
    expect(rows[0].slice(0, 4)).toEqual(['EMA 9', '30.72', 'above', '+0.08']);
    expect(rows[0].slice(5)).toEqual(['=', '=']);                  // NEGATIVE: a flat average is not "up" from its drawn past
    expect(container.querySelector('[data-line="weekly"]')!.textContent).toContain('above 9 (30.72)');
    expect(container.querySelector('[data-line="quote"]')!.textContent).toContain('above 9 (+0.28');
  });
  it('the note of a line outside the chart prints the same number', () => {
    const far = tile({ ema_overlay: [line('ema50', 8.115, 8.1154)] });
    expect(emaNote(emaStates(far, ALL)[2], '5-min', true)).toBe("5-min EMA 50 (8.12) is outside this chart's price range");
  });
});

describe('NEGATIVE', () => {
  it('a 5-min chip never borrows the daily number, nor a number served beside a line the chart draws itself', () => {
    const daily = tile({ ema_overlay: [line('ema9', DRAWN, FULL)] });
    const five = tile({ curves: [line('ema9', 30.5)], ema_overlay: [line('ema9', DRAWN, FULL), line('ema50', 30.4, 30.4)] });
    expect(chips(daily, 'Daily')[0]).toBe('Daily EMA 9 30.72');
    cleanup();
    expect(chips(five, '5-min')).toEqual(['5-min EMA 9 30.50', '5-min EMA 21', '5-min EMA 50 30.40']);
  });
  it('no `last` (an older API, or a line computed here) → the newest value, same label, as before', () => {
    expect(chips(tile({ ema_overlay: [line('ema9', 30.5)] }), 'Daily')[0]).toBe('Daily EMA 9 30.50');
    cleanup();
    for (const junk of [null, NaN, Infinity, '30.9' as never]) expect(emaLastNumber({ values: [30.4, 30.5], last: junk })).toBe(30.5);
    const own = emaCurvesFromBars(flat(FULL).map((c) => ({ c })));
    expect(own.every((c) => !('last' in c))).toBe(true);
    expect(chips(tile({ ema_overlay: own }), 'Daily')).toEqual(['Daily EMA 9 30.72', 'Daily EMA 21 30.72', 'Daily EMA 50 30.72']);
  });
  it('a `last` with no value behind it is not printed', () => {
    expect(emaLastNumber({ values: [null, null], last: 5 })).toBeNull();
    expect([emaLastNumber(null), emaLastNumber({ last: 5 }), emaLastNumber({ values: [] })]).toEqual([null, null, null]);
    expect(chips(tile({ ema_overlay: [{ ...line('ema9', 1, 5), values: flat(1).map(() => null) }] }), 'Daily')[0]).toBe('Daily EMA 9');
  });
  it('the panel keeps a blank last bar unknown, and a line of another length out, whatever `last` says', () => {
    const c = { tone: 'ema9', values: [30, 30, null], last: 30 };
    expect(readEmaFrame({ asOf: DAY, closes: [30, 30, 30], curves: [c] }).rows[0].value).toBeNull();
    expect(readEmaFrame({ asOf: DAY, closes: [30, 30], curves: [c] }).rows[0].value).toBeNull();
  });
  it('a line that is not an EMA keeps its own label, whatever it carries', () => {
    expect(curveLabels([{ tone: 'sma20', label: '20 SMA', values: [10], last: 11 } as CmCurve])[0].label).toBe('20 SMA 10.00');
  });
});
