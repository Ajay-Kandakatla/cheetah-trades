/* Antonacci tab — Trending funds (2026-12-25): display only. fetch is stubbed; the numbers below are made up, the chart is
 * the frozen fixture's XBI chart. Negative cases marked N. */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import FX from './__fixtures__/antonacci_2026_12_24.json';
import { AntonacciFunds } from './AntonacciFunds';
import { AntonacciTab } from './AntonacciTab';
import { ANT_FUND_WORDS, antFunds, fundGroups, fundLine, parseAntFund, type AntFundRow } from '../lib/antonacci';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const row = (symbol: string, group: string, name: string, m: number, over: Partial<AntFundRow> = {}): AntFundRow => ({
  symbol, group, group_name: name, scope: 'narrow', trend_since: '2026-11-30', trend_since_on_or_before: false,
  mom_12_1: m, spy_12_1: 0.045, stop: 48.79, dist_to_stop_pct: 20.5, mapped_label: null, holdings: 'unverified', ...over,
});
const FUNDS = {
  as_of: '2026-12-24', n: 91, in_trend_n: 6, beat_spy_n: 4, reason: null, text: 'Funds only. No card uses this list.',
  rows: [row('BUG', 'cyber', 'Cybersecurity', 0.51), row('HACK', 'cyber', 'Cybersecurity', 0.459), row('CIBR', 'cyber', 'Cybersecurity', 0.296),
    row('XBI', 'biotech', 'Biotechnology', 0.35, { scope: 'broad', holdings: 'verified', mapped_label: 'Biotechnology' })],
  stale: [{ symbol: 'KRE', state: 'stale', reason: 'last bar 2026-08-14 is older than the session of 2026-12-24' }], not_in_cache: ['XYZ'],
};
let fund: () => unknown;
let status = 200;
let board: any;
const urls = () => (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.map((c) => String(c[0]));
const chart = () => ({ ...clone((FX.good as any).charts.XBI), symbol: 'BUG' });
beforeEach(() => {
  status = 200;
  fund = () => ({ state: 'ready', symbol: 'BUG', chart: chart() });
  board = { ...clone(FX.good), funds: clone(FUNDS) };
  vi.stubGlobal('fetch', vi.fn(async (u: string) => (String(u).includes('/fund/')
    ? { ok: status < 400, status, json: async () => clone(fund()) }
    : { ok: true, status: 200, json: async () => clone(board) }) as unknown as Response));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const flush = () => act(async () => { for (let i = 0; i < 4; i++) await new Promise((r) => setTimeout(r, 0)); });
const mount = async (f: unknown = FUNDS) => { render(<MemoryRouter><AntonacciFunds funds={antFunds({ funds: f })} /></MemoryRouter>); await flush(); };

describe('the list', () => {
  it('one line per theme, its best fund, in the served order; the others behind "+n more"', async () => {
    await mount();
    const sec = screen.getByTestId('ant-funds');
    expect(sec.textContent).toContain('Trending funds (4)');
    expect(screen.getByTestId('ant-funds-only').textContent).toBe('Funds only. No card uses this list.');
    expect(within(sec).getAllByTestId(/^ant-fund-group-/).map((x) => x.getAttribute('data-testid'))).toEqual(['ant-fund-group-cyber', 'ant-fund-group-biotech']);
    // 2026-12-26: the ticker is a link of its own, so the full line is the row's; the button keeps the arrow and the theme.
    expect(screen.getByTestId('ant-fund-toggle-BUG').textContent).toBe('▸ Cybersecurity');
    expect(screen.getByTestId('ant-fund-line-BUG').textContent).toBe(
      '▸ Cybersecurity · BUG · narrow · in trend since 2026-11-30 · 12-1 +51.0% vs SPY +4.5% · stop 48.79 (20.5% away) · holdings not verified');
    expect(screen.queryByTestId('ant-fund-HACK')).toBeNull();
    expect(screen.queryByTestId('ant-fund-more-biotech')).toBeNull();
    const more = screen.getByTestId('ant-fund-more-cyber');
    expect(more.textContent).toBe('+2 more');
    fireEvent.click(more);
    expect(within(sec).getAllByTestId(/^ant-fund-toggle-/).map((x) => x.getAttribute('data-testid')!.slice(16))).toEqual(['BUG', 'HACK', 'CIBR', 'XBI']);
    fireEvent.click(more);
    expect(screen.queryByTestId('ant-fund-HACK')).toBeNull();
  });
  it('funds not ranked are named with their reason, in a closed fold', async () => {
    await mount();
    const d = screen.getByTestId('ant-funds-out') as HTMLDetailsElement;
    expect(d.open).toBe(false);
    expect(d.textContent).toContain('Not ranked (2)');
    expect(d.textContent).toContain('KRE: last bar 2026-08-14 is older');
    expect(d.textContent).toContain('XYZ: no bars on file');
  });
  it('N: no ranking says why; an empty ranking says none beats SPY', async () => {
    await mount({ ...FUNDS, rows: [], reason: 'SPY 12-1 not known: no bars on file' });
    expect(screen.getByTestId('ant-funds-empty').textContent).toBe('No ranking: SPY 12-1 not known: no bars on file');
    cleanup();
    await mount({ ...FUNDS, rows: [] });
    expect(screen.getByTestId('ant-funds-empty').textContent).toBe(ANT_FUND_WORDS.none);
  });
  it.each([undefined, null, [], {}, { rows: 'x' }])('N: a reply with no usable list (%j) draws no section', async (f) => {
    render(<AntonacciFunds funds={antFunds({ funds: f })} />);
    expect(screen.queryByTestId('ant-funds')).toBeNull();
  });
  it('N: "holdings not verified" goes only when the server says verified; missing numbers read n/a', () => {
    expect(fundLine(FUNDS.rows[3])).not.toContain('not verified');
    expect(fundLine(row('A', 'a', 'A', 0.1, { holdings: null }))).toContain('holdings not verified');
    expect(fundLine(row('A', 'a', 'A', 0.1, { stop: null, dist_to_stop_pct: null, spy_12_1: null }))).toContain('vs SPY n/a · stop n/a (n/a away)');
  });
  it('the page never re-ranks: the served order stands', () => {
    const g = fundGroups([row('B', 'g', 'G', 0.1), row('A', 'g', 'G', 0.9)]);
    expect([g[0].lead.symbol, g[0].more[0].symbol]).toEqual(['B', 'A']);
  });
});

describe('a fund\'s chart is lazy', () => {
  it('N: nothing is asked until a tap; the tap asks for ONE fund and draws the daily chart', async () => {
    await mount();
    expect(urls()).toEqual([]);
    fireEvent.click(screen.getByTestId('ant-fund-toggle-BUG'));
    await flush();
    expect(urls()).toEqual([expect.stringMatching(/\/sepa\/antonacci\/fund\/BUG$/)]);
    const fig = screen.getByTestId('ant-fund-chart-BUG');
    expect(fig.getAttribute('data-role')).toBe('etf');
    expect(fig.querySelector('svg.cm-svg')).toBeTruthy();
    expect(fig.textContent).toContain('stop next session');
  });
  it('N: a failed read is an error with a retry, never a blank chart', async () => {
    status = 500;
    await mount();
    fireEvent.click(screen.getByTestId('ant-fund-toggle-BUG'));
    await flush();
    const err = screen.getByTestId('ant-fund-chart-BUG-error');
    expect(err.textContent).toContain('HTTP 500');
    status = 200;
    fireEvent.click(within(err).getByRole('button', { name: 'Try again' }));
    await flush();
    expect(screen.getByTestId('ant-fund-chart-BUG')).toBeTruthy();
  });
  it('N: a refusal is the served sentence', async () => {
    fund = () => ({ state: 'no_chart', text: 'The price cache holds no bars for BUG: no chart.' });
    await mount();
    fireEvent.click(screen.getByTestId('ant-fund-toggle-BUG'));
    await flush();
    expect(screen.getByTestId('ant-fund-chart-BUG-none').textContent).toBe('The price cache holds no bars for BUG: no chart.');
  });
  it.each([[null, 'error'], [{ state: 'ready' }, 'error'], [{ state: 'error', reason: 'x' }, 'error'], [{ state: 'off' }, 'off'],
    [{ state: 'not_in_list' }, 'none']])('N: parse %j -> %s', (raw, phase) => {
    expect(parseAntFund(raw).phase).toBe(phase);
    expect(parseAntFund(raw).chart).toBeNull();
  });
});

describe('on the tab', () => {
  const tab = async () => { render(<MemoryRouter><AntonacciTab /></MemoryRouter>); await flush(); };
  it('sits between the swing cards and the leading industries', async () => {
    await tab();
    const ids = Array.from(screen.getByTestId('ant-view').querySelectorAll('section')).map((s) => s.getAttribute('data-testid'));
    expect(ids.slice(0, 3)).toEqual(['ant-cards', 'ant-funds', 'ant-industries']);
  });
  it('N: the list changes nothing else on the page', async () => {
    await tab();
    const strip = () => { const v = screen.getByTestId('ant-view').cloneNode(true) as Element; v.querySelector('[data-testid="ant-funds"]')?.remove(); return v.innerHTML; };
    const withFunds = strip();
    cleanup();
    delete board.funds;
    await tab();
    expect(screen.queryByTestId('ant-funds')).toBeNull();
    expect(strip()).toBe(withFunds);
  });
  it('N: funds trend while the board is blocked: still no card, still the served reason', async () => {
    board = { ...clone((FX as any).bill_not_loaded), funds: clone(FUNDS) };
    await tab();
    expect(screen.getByTestId('ant-funds').textContent).toContain('BUG');
    expect(screen.getByTestId('ant-empty').textContent).toContain('No qualified setup.');
    expect(screen.queryByTestId(/^ant-card-/)).toBeNull();
  });
});
