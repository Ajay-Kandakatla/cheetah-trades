/* "Top 10 to watch" on the Antonacci tab (S2-1, S2-2): its place, its lazy chart, and the closed reference fold last.
 * fetch is stubbed; the rows are made up, the chart is the frozen fixture's CART chart. Negative cases marked N. */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import FX from './__fixtures__/antonacci_2026_12_24.json';
import { AntonacciTab } from './AntonacciTab';
import { TOP10_WORDS } from './AntonacciTop10';
import { ANT_STOCK_ERROR } from '../lib/antonacci';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const row = (rank: number, symbol: string) => ({
  rank, symbol, group: 'Biotech', fund: 'XBI', close: 50.6, buy_above: 53.15, stop: 49.23, risk_pct: 7.4, to_go_pct: 5.04,
  setup: 'Five-week base', setup_state: 'ready', status: 'ready', tag: 'Check deal', holding: ['setup done', 'deal not checked'],
  deal_ok: false, deal_text: 'deal not checked', split_ok: false, split_text: 'split history not proven',
});
const TOP = { as_of: '2026-12-24', rows: [row(1, 'ZZTA'), row(2, 'AATB')], market: { state: 'correction', text: 'Market in correction: wait. Watch only.' }, text: null };
let board: any;
let stock: () => unknown;
let status = 200;
const urls = () => (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.map((c) => String(c[0]));
beforeEach(() => {
  status = 200;
  board = { ...clone(FX.good), funds: { rows: [{ symbol: 'BUG', group: 'c', group_name: 'Cyber', scope: 'narrow' }] }, top_watch: clone(TOP) };
  stock = () => {
    const c = clone((FX.good as any).charts.CART);
    return { state: 'ready', symbol: 'ZZTA', chart: { ...c, symbol: 'ZZTA', header: { ...c.header, status: 'Check deal' } } };
  };
  vi.stubGlobal('fetch', vi.fn(async (u: string) => (String(u).includes('/stock/')
    ? { ok: status < 400, status, json: async () => clone(stock()) }
    : { ok: true, status: 200, json: async () => clone(board) }) as unknown as Response));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const flush = () => act(async () => { for (let i = 0; i < 4; i++) await new Promise((r) => setTimeout(r, 0)); });
const tab = async () => { render(<MemoryRouter><AntonacciTab /></MemoryRouter>); await flush(); };

describe('its place on the page', () => {
  it('a card is served: status, key, Qualified, then the Top 10 (2026-12-29); the reference fold is last and closed', async () => {
    await tab();
    const view = screen.getByTestId('ant-view');
    const ids = Array.from(view.children).map((c) => c.getAttribute('data-testid') ?? c.tagName);
    expect(ids).toEqual(['H2', 'ant-subtitle', 'ant-header', 'ant-reads', 'ant-caveat', 'ant-status', 'ant-key', 'ant-cards', 'ant-top10',
      'ant-market-fold', 'ant-gates', 'ant-funds', 'ant-industries', 'ant-info', 'ant-universe']);
    for (const id of ['ant-market-fold', 'ant-gates', 'ant-info', 'ant-universe']) expect((screen.getByTestId(id) as HTMLDetailsElement).open).toBe(false);
    expect(within(screen.getByTestId('ant-top10')).getAllByTestId('sst-detail-link').map((a) => a.textContent)).toEqual(['ZZTA', 'AATB']);
  });
  it('N: no card served: no Qualified section, one status line, and the Top 10 is the first list', async () => {
    board = { ...clone((FX as any).bill_not_loaded), top_watch: clone(TOP) };
    await tab();
    const ids = Array.from(screen.getByTestId('ant-view').children).map((c) => c.getAttribute('data-testid'));
    const at = ids.indexOf('ant-status');
    expect(ids.slice(at, at + 4)).toEqual(['ant-status', 'ant-empty', 'ant-key', 'ant-top10']);
    expect(ids).not.toContain('ant-cards');
    expect(within(screen.getByTestId('ant-top10')).getAllByTestId('sst-detail-link').map((a) => a.textContent)).toEqual(['ZZTA', 'AATB']);
  });
  it('the reference fold says how many and is sorted A to Z, whatever the served order', async () => {
    const u = board.universe.rows[0];
    board.universe = { ...board.universe, n: 3, rows: ['MMM', 'AAA', 'ZZZ'].map((symbol) => ({ ...u, symbol })) };
    await tab();
    const f = screen.getByTestId('ant-universe');
    expect(f.querySelector('summary')!.textContent).toBe('3 names checked for the cards (reference, A to Z)');
    expect(within(f).getAllByTestId('sst-detail-link').map((a) => a.textContent)).toEqual(['AAA', 'MMM', 'ZZZ']);
  });
  it('N: a reply with no Top 10 key keeps the page as it was; the list changes nothing else', async () => {
    await tab();
    const strip = () => { const v = screen.getByTestId('ant-view').cloneNode(true) as Element; v.querySelector('[data-testid="ant-top10"]')?.remove(); return v.innerHTML; };
    const withTop = strip();
    cleanup();
    delete board.top_watch;
    await tab();
    expect(screen.queryByTestId('ant-top10')).toBeNull();
    expect(strip()).toBe(withTop);
  });
  it('N: a Top 10 of the wrong shape is an error in its own section; the board still shows', async () => {
    board.top_watch = null;
    await tab();
    expect(screen.getByTestId('ant-top10-error').textContent).toBe(TOP10_WORDS.error);
    expect(screen.getByTestId('ant-card-CART')).toBeTruthy();
  });
  it('N: an empty list says why, and pads nothing', async () => {
    board.top_watch = { ...TOP, rows: [], text: 'SPY 12-1 not known' };
    await tab();
    expect(screen.getByTestId('ant-top10-empty').textContent).toBe('SPY 12-1 not known');
  });
});

describe('the setups list behind it is not ready (fix round 2026-12-25)', () => {
  const none = { ...TOP, rows: [], text: 'SEPA Short Term list not ready: still building' };
  it.each(['warming', 'error'])('%s: a "Try again" beside the reason asks for the board again and the list fills in', async (state) => {
    board = { ...board, sst: { state }, top_watch: none };
    await tab();
    const sec = screen.getByTestId('ant-top10');
    expect(sec.textContent).toContain('still building Try again');
    board = { ...board, sst: { state: 'ready' }, top_watch: clone(TOP) };
    fireEvent.click(within(sec).getByRole('button', { name: 'Try again' }));
    await flush();
    expect(urls()).toHaveLength(2);
    expect(screen.getByTestId('ant-top10-ZZTA')).toBeTruthy();
  });
  it('N: a ready list that is empty has nothing to retry', async () => {
    board = { ...board, sst: { state: 'ready' }, top_watch: { ...none, text: 'No stock passes today.' } };
    await tab();
    expect(within(screen.getByTestId('ant-top10')).queryByRole('button')).toBeNull();
  });
  it('N: a chart asked too early prints the true reason with a retry, never "not on the list"', async () => {
    stock = () => ({ state: 'error', symbol: 'ZZTA', reason: 'SEPA Short Term list not ready: still building' });
    await tab();
    fireEvent.click(screen.getByTestId('ant-top10-toggle-ZZTA'));
    await flush();
    const err = screen.getByTestId('ant-stock-chart-ZZTA-error');
    expect(err.textContent).toContain('still building');
    expect(within(err).getByRole('button', { name: 'Try again' })).toBeTruthy();
  });
  it('more than five cards point at the fold by the name it has now', async () => {
    board.not_shown_over_max = 2;
    await tab();
    const t = screen.getByTestId('ant-cards').textContent!;
    expect(t).toContain('see the A to Z list at the bottom.');
    expect(t).not.toContain('research universe');
  });
});

describe('a row\'s chart is lazy', () => {
  it('N: nothing is asked until a tap; the tap asks for ONE stock, daily, and the header says the row\'s own tag', async () => {
    await tab();
    expect(urls().filter((u) => u.includes('/stock/'))).toEqual([]);
    fireEvent.click(screen.getByTestId('ant-top10-toggle-ZZTA'));
    await flush();
    expect(urls().slice(1)).toEqual([expect.stringMatching(/\/sepa\/antonacci\/stock\/ZZTA$/)]);
    const fig = screen.getByTestId('ant-stock-chart-ZZTA');
    expect(fig.getAttribute('data-role')).toBe('stock');
    expect(within(fig).getByTestId('ant-stock-chart-ZZTA-header').textContent).toMatch(/^ZZTA · Check deal · SST stop/);
    const labels = Array.from(fig.querySelectorAll('svg text')).map((x) => x.textContent ?? '');
    expect(labels.some((l) => l.startsWith('PIVOT'))).toBe(true);
    expect(labels.some((l) => l.startsWith('SST STOP'))).toBe(true);
  });
  it('N: a failed read is an error with a retry, never a blank chart', async () => {
    status = 500;
    await tab();
    fireEvent.click(screen.getByTestId('ant-top10-toggle-ZZTA'));
    await flush();
    const err = screen.getByTestId('ant-stock-chart-ZZTA-error');
    expect(err.textContent).toContain(ANT_STOCK_ERROR);
    expect(err.textContent).toContain('HTTP 500');
    status = 200;
    fireEvent.click(within(err).getByRole('button', { name: 'Try again' }));
    await flush();
    expect(screen.getByTestId('ant-stock-chart-ZZTA')).toBeTruthy();
  });
  it('N: a stock that left the list is the served sentence', async () => {
    stock = () => ({ state: 'not_in_list', text: 'ZZTA is not on the Top 10 list now: no chart.' });
    await tab();
    fireEvent.click(screen.getByTestId('ant-top10-toggle-ZZTA'));
    await flush();
    expect(screen.getByTestId('ant-stock-chart-ZZTA-none').textContent).toBe('ZZTA is not on the Top 10 list now: no chart.');
  });
});

describe('430 px', () => {
  it('N: stacked rows, no table, and nothing in the section refuses to shrink with a chart open', async () => {
    vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: true, addEventListener() {}, removeEventListener() {} })));
    await tab();
    fireEvent.click(screen.getByTestId('ant-top10-toggle-ZZTA'));
    await flush();
    const sec = screen.getByTestId('ant-top10');
    expect(sec.querySelector('table')).toBeNull();
    expect(screen.getByTestId('ant-stock-chart-ZZTA').querySelector('svg.cm-svg')!.getAttribute('width')).toBeNull();
    for (const el of Array.from(sec.querySelectorAll<HTMLElement>('*'))) {
      expect(el.style?.whiteSpace ?? '').not.toBe('nowrap');
      expect(el.style?.width ?? '').not.toMatch(/px$/);
      if (el.style?.display === 'flex') expect(el.style.flexWrap).toBe('wrap');
    }
  });
});
