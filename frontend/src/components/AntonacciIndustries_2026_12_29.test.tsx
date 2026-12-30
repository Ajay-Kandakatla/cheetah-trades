/* Antonacci tab, leading industries in cells (spec antonacci-dash rev 2, 2026-12-29). The XBI row and its chart are the frozen
 * fixture's; every other row is made up. Negative cases marked N. */
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import FX from './__fixtures__/antonacci_2026_12_24.json';
import SRC from './AntonacciIndustries.tsx?raw';
import { AntonacciIndustries, industryLine } from './AntonacciIndustries';
import { cssProblems } from '../test/antonacciCss';
import type { AntIndustry } from '../lib/antonacci';

const G = FX.good as any; // eslint-disable-line @typescript-eslint/no-explicit-any
const XBI = G.industries[0] as AntIndustry;
const ind = (etf: string, ret: number | null, spy: number | null, over: Partial<AntIndustry> = {}): AntIndustry => ({
  labels: [`Label ${etf}`], etf, qualified: true, ret_12m: ret, spy_12m: spy, vs_spy: ret == null || spy == null ? null : ret - spy,
  dollar_vol: 2e8, vol_14: 0.015, dist_to_stop_pct: 9.4, state: { state: 'active', entry_date: '2031-10-01', upper_band: 63, stop_next_session: 54 }, ...over,
});
const NOTE = 'holdings not verified: not a qualifying industry; its stocks are not read';
type Props = Partial<Parameters<typeof AntonacciIndustries>[0]>;
const mount = (rows: AntIndustry[], more: Props = {}) => render(<MemoryRouter><AntonacciIndustries rows={rows} charts={G.charts} {...more} /></MemoryRouter>);
const line = (etf: string) => screen.getByTestId(`ant-ind-line-${etf}`);
const lead = (etf: string) => line(etf).querySelector('.ant-lead')!.getAttribute('data-lead');
const pill = (etf: string) => line(etf).querySelector<HTMLElement>('.ant-pill')!;
beforeEach(() => { vi.stubGlobal('fetch', vi.fn()); });
afterEach(() => { expect(fetch).not.toHaveBeenCalled(); cleanup(); vi.unstubAllGlobals(); });

describe('one row', () => {
  it('the closed XBI row: name, fund, 12-month, against SPY, stop, away, holdings', () => {
    mount([XBI]);
    expect(line('XBI').textContent).toBe('▸ Biotechnology XBI 12m +25.8%  vs SPY +18.2% stop 148.79 5.3% away holdings verified');
    expect(within(line('XBI')).getByRole('img').getAttribute('aria-label')).toBe('12-month +25.8%, SPY +7.6%: ahead of SPY');
    expect(screen.getByTestId('ant-fund-link-XBI').textContent).toBe('XBI');
    expect(screen.queryByTestId('ant-ind-facts-XBI')).toBeNull();
  });
  it('the opened row has the old line without its label and fund, then the served chart', () => {
    mount([XBI]);
    fireEvent.click(screen.getByRole('button', { name: 'XBI chart' }));
    const facts = screen.getByTestId('ant-ind-facts-XBI');
    expect(facts.tagName).toBe('DIV');
    expect(`Biotechnology · XBI · ${facts.textContent}`).toBe(industryLine(XBI));
    expect(facts.textContent).toMatch(/^in trend since 2026-11-30 · upper 162\.08 · stop 148\.79 \(5\.3% away\) · 12m \+25\.8% vs SPY \+7\.6% · vol14 \+1\.55% · \$1\.3B\/day$/);
    expect(facts.nextElementSibling!.getAttribute('data-testid')).toBe('ant-ind-chart-XBI');
  });
  it('ahead, behind and level come from the served difference', () => {
    mount([ind('AAA', 0.3, 0.08), ind('BBB', 0.02, 0.08), ind('CCC', 0.08, 0.08)]);
    expect(['AAA', 'BBB', 'CCC'].map(lead)).toEqual(['ahead', 'behind', 'level']);
    expect(line('BBB').textContent).toContain('vs SPY -6.0%');
  });
  it('N: a difference that is not served is n/a, grey, with no bar: it is not worked out here', () => {
    mount([ind('AAA', 0.3, 0.08, { vs_spy: null }), ind('BBB', null, null, { state: undefined, dist_to_stop_pct: null }), ind('CCC', 0.3, null, { vs_spy: 0.2 })]);
    expect(['AAA', 'BBB'].map(lead)).toEqual(['unknown', 'unknown']);
    expect(line('AAA').textContent).toContain('vs SPY n/a');
    expect(line('BBB').textContent).toBe('▸ Label BBB BBB 12m n/a  vs SPY n/a stop n/a n/a away holdings verified');
    expect(within(screen.getByTestId('ant-industries')).queryByRole('img')).toBeNull();
  });
  it('N: verified only on `qualified` true', () => {
    mount([ind('AAA', 0.3, 0.08), ind('BBB', 0.3, 0.08, { qualified: false }), ind('CCC', 0.3, 0.08, { qualified: 'yes' as never }), ind('DDD', 0.3, 0.08, { qualified: undefined as never })]);
    expect(['AAA', 'BBB', 'CCC', 'DDD'].map((s) => [pill(s).textContent, pill(s).hasAttribute('data-dashed')])).toEqual([
      ['holdings verified', false], ...Array(3).fill(['holdings not verified', true])]);
  });
  it('N: no green and no red; the served order stands with the lower one first', () => {
    mount([ind('LOW', 0.01, 0.08), ind('HIGH', 0.9, 0.08)], { unverified: [ind('MID', 0.4, 0.08)] });
    const sec = screen.getByTestId('ant-industries');
    expect(Array.from(sec.querySelectorAll('li[data-testid^="ant-ind-"]')).map((x) => x.getAttribute('data-testid'))).toEqual(['ant-ind-LOW', 'ant-ind-HIGH', 'ant-ind-MID']);
    expect(new Set(Array.from(sec.querySelectorAll('[data-ant-tone]')).map((e) => e.getAttribute('data-ant-tone')))).toEqual(new Set(['none']));
  });
});

describe('the key of the bars', () => {
  const key = () => screen.queryByTestId('ant-ind-key')?.textContent ?? null;
  it('says what the mark and the colours are, over verified or unverified rows', () => {
    const want = 'SPY 12-month +8.0%: the mark on each bar. Teal: ahead of SPY. Violet: behind. Not a buy signal.';
    mount([ind('AAA', 0.3, 0.08)]);
    expect(key()).toBe(want);
    cleanup();
    mount([], { unverified: [ind('BBB', 0.3, 0.08)] });
    expect(key()).toBe(want);
  });
  it('N: no SPY return = says so and names no mark; no row = no key', () => {
    mount([ind('AAA', 0.3, null)]);
    expect(key()).toBe('SPY 12-month not known. Teal: ahead of SPY. Violet: behind. Not a buy signal.');
    cleanup();
    mount([], {});
    expect(key()).toBeNull();
  });
});

describe('in trend, holdings not verified', () => {
  it('each row has the short badge; the served note is said once', () => {
    mount([], { unverified: [ind('AAA', 0.3, 0.08, { note: NOTE }), ind('BBB', 0.2, 0.08, { note: NOTE })], unverifiedN: 2 });
    expect(screen.getByTestId('ant-ind-unverified-line').textContent).toBe('2 in trend, holdings not verified: AAA, BBB');
    expect(screen.getByTestId('ant-ind-unverified-note').textContent).toBe(NOTE);
    expect(['AAA', 'BBB'].map((s) => screen.getByTestId(`ant-ind-unverified-${s}`).textContent)).toEqual(Array(2).fill('holdings not verified'));
    expect(screen.queryByTestId('ant-ind-empty')).toBeNull();
  });
  it('different notes are all kept; a row with none gets the page\'s own words', () => {
    mount([], { unverified: [ind('AAA', 0.3, 0.08, { note: NOTE }), ind('BBB', 0.2, 0.08, { note: 'other' }), ind('CCC', 0.2, 0.08)] });
    expect(Array.from(screen.getByTestId('ant-ind-unverified-note').children).map((x) => x.textContent)).toEqual([NOTE, 'other', 'holdings not verified: not a qualifying industry']);
  });
  it('N: a row in this group is never "verified", whatever else it says', () => {
    mount([], { unverified: [ind('AAA', 0.3, 0.08, { qualified: true })] });
    expect(pill('AAA').textContent).toBe('holdings not verified');
  });
});

describe('an empty section', () => {
  const said = () => { const e = screen.getByTestId('ant-ind-empty'); return [e.textContent, e.dataset.antTone]; };
  it.each([[undefined], [null], ['']])('all read (gap %j) = "No industry in trend.", grey', (gap) => {
    mount([], { gap });
    expect(said()).toEqual(['No industry in trend.', 'none']);
  });
  it('N: a fund not read = not known, amber, never "No industry in trend."', () => {
    mount([], { gap: '2 of 5 industry funds: bars old or missing' });
    expect(said()).toEqual(['Not known: 2 of 5 industry funds: bars old or missing.', 'warn']);
  });
  it('N: the gap is not printed over rows', () => {
    mount([XBI], { gap: 'x' });
    expect(screen.queryByTestId('ant-ind-empty')).toBeNull();
    expect(screen.getByTestId('ant-industries').textContent).not.toContain('Not known');
  });
});

it('N: the source asks nothing and re-ranks nothing; the sheet breaks no rule', () => {
  expect(SRC.replace(/\/\*[\s\S]*?\*\//g, '')).not.toMatch(/fetch\(|localStorage|\.sort\(/);
  expect(SRC).not.toMatch(/bounce/i);
  expect(cssProblems('antonacciLists.css')).toEqual([]);
});
