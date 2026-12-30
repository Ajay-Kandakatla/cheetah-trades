/* The A to Z fold's outcome dot (spec antonacci-dash rev 2 §9 WP-2, 2026-12-29). Made-up names. Negative cases marked N. */
import { cleanup, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it } from 'vitest';
import { AntonacciUniverse } from './AntonacciUniverse';
import type { AntReply } from '../lib/antonacci';
import type { AntTone } from '../lib/antonacciView';

afterEach(() => cleanup());
const OUT = { ZQDD: 'blocked', ZQAA: 'card', ZQCC: 'blocked_by_market', ZQBB: 'needs_deal_check', ZQEE: 'a_new_word' };
const U: AntReply['universe'] = {
  n: 5, rows: Object.entries(OUT).map(([symbol, outcome]) => ({ symbol, outcome, industry: 'Steel', etf: 'XQST', first_fail: outcome === 'blocked' ? 'industry' : null, reason: 'not in trend' })),
  industries_all: [{ labels: ['Steel'], etf: 'XQST', qualified: false, state: 'inactive', reason: 'industry ETF inactive' }], no_etf_industries: [],
};
const draw = (market?: AntTone) => render(<MemoryRouter><AntonacciUniverse universe={U} market={market} /></MemoryRouter>);
const cell = (s: string) => screen.getByTestId(`ant-u-${s}`).children[3] as HTMLElement;
const dot = (s: string) => cell(s).querySelector<HTMLElement>('.ant-dot')!;

describe('the outcome dot', () => {
  it('one tone per outcome, always beside its word', () => {
    draw('bad');
    expect(Object.keys(OUT).map((s) => [s, dot(s).dataset.antTone, cell(s).textContent])).toEqual([
      ['ZQDD', 'none', 'blocked'], ['ZQAA', 'good', 'card'], ['ZQCC', 'bad', 'blocked only by the market'],
      ['ZQBB', 'warn', 'needs a deal check'], ['ZQEE', 'none', 'a_new_word']]);
  });
  it('N: a plain "blocked" is never red, whatever the market; its first failing gate stays in words', () => {
    draw('bad');
    expect(dot('ZQDD').dataset.antTone).toBe('none');
    expect(screen.getByTestId('ant-u-ZQDD').children[4].textContent).toBe('industry ETF in trend: not in trend');
  });
  it('N: with no market tone given, "blocked by the market" is amber, not red', () => {
    draw();
    expect(dot('ZQCC').dataset.antTone).toBe('warn');
  });
  it('N: the dot is empty and hidden from a screen reader', () => {
    draw();
    for (const s of Object.keys(OUT)) expect([dot(s).textContent, dot(s).getAttribute('aria-hidden')]).toEqual(['', 'true']);
  });
});

describe('unchanged', () => {
  it('ten columns, A to Z, closed, each table in its own scroll box, the ticker still the link', () => {
    draw();
    const t = screen.getByTestId('ant-universe-table');
    expect(Array.from(t.querySelectorAll('th')).map((h) => h.textContent)).toEqual(['Symbol', 'Industry', 'ETF', 'Outcome', 'First failing gate', '12-1', 'vs bill', 'vs SPY', 'Eligibility', 'SST']);
    expect(Array.from(t.querySelectorAll('tbody tr')).map((r) => r.getAttribute('data-testid'))).toEqual(['ZQAA', 'ZQBB', 'ZQCC', 'ZQDD', 'ZQEE'].map((s) => `ant-u-${s}`));
    expect((screen.getByTestId('ant-universe') as HTMLDetailsElement).open).toBe(false);
    for (const id of ['ant-universe-table', 'ant-universe-etfs']) expect(screen.getByTestId(id).parentElement!.style.overflowX).toBe('auto');
    expect(within(screen.getByTestId('ant-u-ZQAA')).getByTestId('sst-detail-link').getAttribute('href')).toMatch(/\/sepa\/ZQAA/);
  });
});
