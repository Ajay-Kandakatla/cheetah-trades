/* Daily EMA 9 / Daily EMA 21 on "Top 10 to watch" (addendum spec 2026-12-28 §3.7, package F). Display only: the served order is
 * the default and `#` keeps the served rank. Rows are synthetic. jsdom has no layout, so the phone checks are DOM guards.
 * Negative cases marked N. */
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AntonacciTop10, emaCell, type AntEmaDaily, type AntTopRow } from './AntonacciTop10';

const DAY = '2026-12-28';
const ema = (ema9: unknown, ema21: unknown, over: Partial<AntEmaDaily> = {}) =>
  ({ as_of: DAY, bars: 501, basis: 'price', ema9, ema21, reason: null, text: null, ...over }) as AntEmaDaily;
const row = (rank: number, symbol: string, ema_daily?: unknown): AntTopRow => ({
  rank, symbol, group: 'Biotech', close: 67.4, buy_above: 70, stop: 60, risk_pct: 7.4, to_go_pct: 5, status: 'ready', tag: 'Check deal',
  holding: ['setup done'], ...(ema_daily === undefined ? {} : { ema_daily: ema_daily as AntEmaDaily }),
});
const SPLIT = 'possible split';
/* served order is not any column's order; two rows have no number */
const FIVE = [
  row(1, 'MIDD', ema(50.123, 40.5)), row(2, 'NONA', ema(null, null, { reason: 'split', text: SPLIT })), row(3, 'HIGH', ema(99.999, 10)),
  row(4, 'LOWW', ema(5.005, 90)), row(5, 'NONB'),
];
const SERVED = ['MIDD', 'NONA', 'HIGH', 'LOWW', 'NONB'];

function screenIs(phone: boolean) {
  vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: phone, addEventListener: () => {}, removeEventListener: () => {} })));
}
const reply = (rows: unknown, over: object = {}) => ({ as_of: DAY, rows, market: { state: 'correction', text: 'wait' }, text: null, ...over });
const mount = (top: unknown, onOpen?: (s: string) => React.ReactNode) =>
  render(<MemoryRouter><AntonacciTop10 top={top} onOpen={onOpen} /></MemoryRouter>);
const symbols = () => screen.getAllByTestId('sst-detail-link').map((a) => a.textContent);
const sortBy = (n: 9 | 21) => screen.getByRole('button', { name: `Sort by Daily EMA ${n}` });
const cells = (s: string) => within(screen.getByTestId(`ant-top10-${s}`)).getAllByRole('cell');
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('the two columns (desktop)', () => {
  it('sit right after Close, carry the list day in the header, and print to the cent', () => {
    mount(reply(FIVE));
    expect(screen.getAllByRole('columnheader').map((h) => h.textContent).slice(3, 7)).toEqual(['Close', 'Daily EMA 9 · 12-28', 'Daily EMA 21 · 12-28', 'Buy above']);
    expect(cells('MIDD').slice(3, 7).map((c) => c.textContent)).toEqual(['67.40', '50.12', '40.50', '70.00']);
    expect(cells('MIDD').slice(4, 6).map((c) => c.style.whiteSpace)).toEqual(['nowrap', 'nowrap']);
  });
  it('N: a missing value is a dash with the served reason; no key at all says "not served"', () => {
    mount(reply(FIVE));
    expect(cells('NONA').slice(4, 6).map((c) => c.textContent)).toEqual([`—${SPLIT}`, `—${SPLIT}`]);
    expect(cells('NONB').slice(4, 6).map((c) => c.textContent)).toEqual(['—not served', '—not served']);
  });
  it('a short history shows the 9 and says why the 21 is blank', () => {
    mount(reply([row(1, 'SHRT', ema(12, null, { reason: 'short', text: 'needs 21 daily bars, 15 on file' }))]));
    expect(cells('SHRT').slice(4, 6).map((c) => c.textContent)).toEqual(['12.00', '—needs 21 daily bars, 15 on file']);
  });
  it('the table scrolls inside its own box and never sets a floor on the page', () => {
    mount(reply(FIVE));
    const t = screen.getByTestId('ant-top10-table');
    const box = t.parentElement!;
    expect([t.style.minWidth.replace('px', ''), t.style.width]).toEqual(['0', '100%']);
    expect([box.style.overflowX, box.style.minWidth.replace('px', ''), box.style.maxWidth]).toEqual(['auto', '0', '100%']);
  });
  it('N: with no list day the header names none and no number is shown', () => {
    mount(reply(FIVE, { as_of: null }));
    expect(screen.getAllByRole('columnheader')[4].textContent).toBe('Daily EMA 9');
    expect(cells('MIDD')[4].textContent).toBe('—value is as of 12-28, the list not known');
  });
});

describe('emaCell', () => {
  it.each([[NaN], [Infinity], [-Infinity], ['50.12'], [null], [undefined], [{}]])('N: %s is never a number on the page', (v) => {
    expect(emaCell(row(1, 'A', ema(v, 1)), 'ema9', DAY)).toEqual({ value: null, why: 'not known' });
  });
  it.each([['a list', []], ['a word', 'x'], ['null', null]])('N: a read that is %s is not served', (_n, bad) => {
    expect(emaCell(row(1, 'A', bad), 'ema9', DAY)).toEqual({ value: null, why: 'not served' });
  });
  it('N: a value of another day than the list is not shown, and says both days', () => {
    expect(emaCell(row(1, 'A', ema(50, 40, { as_of: '2026-12-24' })), 'ema9', DAY)).toEqual({ value: null, why: 'value is as of 12-24, the list 12-28' });
    expect(emaCell(row(1, 'A', ema(50, 40, { as_of: null })), 'ema21', DAY).value).toBeNull();
    expect(emaCell(row(1, 'A', ema(50, 40, { as_of: 'soon' })), 'ema21', 'soon').value).toBeNull();
  });
  it('the served reason wins when bars are stale', () => {
    const text = 'bars stop at 12-24, the list is as of 12-28';
    expect(emaCell(row(1, 'A', ema(null, null, { as_of: '2026-12-24', text })), 'ema9', DAY)).toEqual({ value: null, why: text });
  });
});

describe.each([['desktop', false], ['phone', true]])('sorting on %s', (_n, phone) => {
  it('N: the served order is the default, before any click', () => {
    screenIs(phone);
    mount(reply(FIVE));
    expect(symbols()).toEqual(SERVED);
    expect(sortBy(9).getAttribute('aria-pressed')).toBe('false');
  });
  it('high to low, low to high, then the served order again; blanks stay last both ways', () => {
    screenIs(phone);
    mount(reply(FIVE));
    fireEvent.click(sortBy(9));
    expect(symbols()).toEqual(['HIGH', 'MIDD', 'LOWW', 'NONA', 'NONB']);
    expect(sortBy(9).textContent).toBe('Daily EMA 9 ▼');
    fireEvent.click(sortBy(9));
    expect(symbols()).toEqual(['LOWW', 'MIDD', 'HIGH', 'NONA', 'NONB']);
    fireEvent.click(sortBy(9));
    expect(symbols()).toEqual(SERVED);
    expect(sortBy(9).textContent).toBe('Daily EMA 9');
    fireEvent.click(sortBy(9));
    expect(symbols()[0]).toBe('HIGH');
  });
  it('the other column starts high to low on its own values', () => {
    screenIs(phone);
    mount(reply(FIVE));
    fireEvent.click(sortBy(9));
    fireEvent.click(sortBy(9));
    fireEvent.click(sortBy(21));
    expect(symbols()).toEqual(['LOWW', 'MIDD', 'HIGH', 'NONA', 'NONB']);
    expect(sortBy(9).getAttribute('aria-pressed')).toBe('false');
    expect(sortBy(21).getAttribute('aria-pressed')).toBe('true');
  });
  it('`#` keeps the served rank, an open row stays open, and a sort opens nothing', () => {
    screenIs(phone);
    mount(reply(FIVE), (s) => <div data-testid="chart">{s}</div>);
    fireEvent.click(sortBy(9));
    expect(screen.queryByTestId('chart')).toBeNull();
    expect(screen.getAllByTestId(/^ant-top10-toggle-/).map((b) => b.textContent)).toEqual(['▸ 3', '▸ 1', '▸ 4', '▸ 2', '▸ 5']);
    fireEvent.click(screen.getByTestId('ant-top10-toggle-LOWW'));
    fireEvent.click(sortBy(9));
    expect(screen.getByTestId('chart').textContent).toBe('LOWW');
  });
  it('N: a new mount starts on the served order: nothing is stored', () => {
    screenIs(phone);
    mount(reply(FIVE));
    fireEvent.click(sortBy(9));
    cleanup();
    mount(reply(FIVE));
    expect(symbols()).toEqual(SERVED);
  });
  it('N: a value of another day sorts with the blanks', () => {
    screenIs(phone);
    mount(reply([row(1, 'OLDD', ema(500, 500, { as_of: '2026-12-24' })), row(2, 'NEWW', ema(1, 1))]));
    fireEvent.click(sortBy(9));
    expect(symbols()).toEqual(['NEWW', 'OLDD']);
  });
  it('N: the cut to ten is the served ten: a sort never brings in the eleventh', () => {
    screenIs(phone);
    mount(reply(Array.from({ length: 11 }, (_, i) => row(i + 1, `T${i}X`, ema(i + 1, i + 1)))));
    fireEvent.click(sortBy(9));
    expect(symbols()).toHaveLength(10);
    expect(symbols()).not.toContain('T10X');
  });
  it.each([['empty', reply([])], ['broken', { rows: 'x' }], ['missing', null]])('N: an %s list has no sort button', (_s, top) => {
    screenIs(phone);
    mount(top);
    expect(screen.queryByRole('button', { name: /Sort by/ })).toBeNull();
  });
});

it('aria-sort follows the click', () => {
  mount(reply(FIVE));
  const state = () => screen.getAllByRole('columnheader').map((h) => h.getAttribute('aria-sort')).slice(3, 7);
  expect(state()).toEqual([null, 'none', 'none', null]);
  fireEvent.click(sortBy(21));
  expect(state()).toEqual([null, 'none', 'descending', null]);
  fireEvent.click(sortBy(21));
  expect(state()).toEqual([null, 'none', 'ascending', null]);
  fireEvent.click(sortBy(21));
  expect(state()).toEqual([null, 'none', 'none', null]);
});

describe('430 px', () => {
  it('stays stacked rows: Close, Daily EMA 9, Daily EMA 21 lead the grid; the sort row names the day', () => {
    screenIs(true);
    mount(reply(FIVE));
    expect(screen.queryByRole('table')).toBeNull();
    const grid = Array.from(screen.getByTestId('ant-top10-MIDD').querySelectorAll<HTMLElement>('div')).find((d) => d.style.display === 'grid')!;
    expect(Array.from(grid.children).map((c) => c.textContent)).toEqual(
      ['Close67.40', 'Daily EMA 950.12', 'Daily EMA 2140.50', 'Buy above70.00', 'Stop60.00', 'Risk7.4%', 'To go5.0%']);
    expect(screen.getByTestId('ant-top10-NONA').textContent).toContain(`Daily EMA 9—${SPLIT}`);
    const bar = screen.getByTestId('ant-top10-sort');
    expect(bar.textContent).toBe('Daily EMAs through 12-28 · sort:Daily EMA 9Daily EMA 21');
    expect(bar.style.flexWrap).toBe('wrap');
    expect([9, 21].map((n) => sortBy(n as 9 | 21).style.minHeight)).toEqual(['40px', '40px']);
  });
  it('N: nothing can push the page sideways: no nowrap, no fixed or minimum width, every box may shrink', () => {
    screenIs(true);
    mount(reply([row(1, 'LONG', ema(null, null, { text: 'W'.repeat(200) })), ...FIVE.slice(1)]));
    for (const el of Array.from(screen.getByTestId('ant-top10').querySelectorAll<HTMLElement>('*'))) {
      expect(el.style.whiteSpace).not.toBe('nowrap');
      expect(el.style.width).toBe('');
      expect(el.style.minWidth.replace('px', '')).toMatch(/^0?$/);
      if (el.parentElement?.style.display === 'grid') expect([el.style.maxWidth, el.style.overflowWrap]).toEqual(['100%', 'anywhere']);
    }
  });
});
