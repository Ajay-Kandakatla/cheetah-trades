/* 🔬 One Research Watch List card (2026-12-28, spec §5 R4): the served words of a pin, its label, its facts and its folds.
 * Tickers are made up. Negatives: a missing block prints unknown, never ✓ and never a zero; no star; typed markup is text. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { rwRow } from '../lib/researchWatch';
import { ResearchWatchCard } from './ResearchWatchCard';

vi.mock('./AnalystTargetChart', () => ({ AnalystTargetChart: ({ row }: any) => <div data-testid={`chart-${row.symbol}`} /> }));
afterEach(cleanup);

const part = (key: string, label: string, state = 'pass', why: string | null = null) => ({ key, label, state, text: `${key} words`, as_of: '2026-12-24', why });
const PARTS = [part('price', 'Price'), part('adr', 'ADR'), part('sales', 'Sales check', 'pass', 'small base last year (served)'), part('etf', 'Not an ETF')];
const FACTS = {
  symbol: 'ZZAA', name: 'Made Up Co',
  price: { value: 7.5, as_of: '2026-12-24', as_of_kind: 'close', source: 'stored', text: 'close of 12-24' },
  target: { mean: 12.4, fetched_day: '2026-12-20', fetched_age_days: 8, coverage: { text: 'coverage unknown (served)' } },
  math: { ratio: 0.6, discount_text: '39.5% below' },
  sales: { state: 'pass', passed: true, mark: '✓ pass', score: 100, reason: 'served sales reason', note: 'weak revenue base (served)' },
  context: { market_cap: 1.4e9, market_cap_as_of: '2026-12-01', adr_pct: 7.1, adr_as_of: '2026-12-26', adr_bars_pct: 6.9, adr_bars_day: '2026-12-24' },
  basis: { state: 'ok', text: 'no split on record (served)' },
  risk: { line: 'On record: 1 target cut (served).', facts: [{ key: 'debt', state: 'unknown', text: 'debt unknown (served)' }] },
  overlap: { group: 'unknown', legs: [{ key: 'adr', label: 'ADR leg', state: 'unknown', text: 'sides differ (served)' }], missing: ['ADR'] },
};
const ROW = {
  symbol: 'ZZAA', name: 'Made Up Co', group: 'sensors', groups: [{ key: 'sensors', label: 'Sensors' }, { key: 'named', label: 'Named watches' }],
  pin: { status: 'active', reason: 'why it is here', asked: null, listing_note: null, flags: [{ key: 'weak_base', text: 'weak revenue base that day' }],
    origin_text: 'From the scan of 2026-12-26 · weak revenue base that day', added_day: '2026-12-28', archived_day: null, archive_note: null,
    review: { day: '2026-12-29', note: 'looked again' }, review_text: 'reviewed 2026-12-29' },
  listing: { state: 'on_file', exchange: 'NMS', text: 'On file, exchange code NMS' },
  now: { state: 'met', text: 'Meets the cohort rules now · weak revenue base', weak_base: true, days_text: 'close of 2026-12-24, scan of 2026-12-28', parts: PARTS },
  strict: { group: 'unknown', text: 'Undecided: ADR missing (served)' },
  chart: { stage: 2, rs_rank: 88, day: '2026-12-28', text: 'Stage 2, RS rank 88, scan of 2026-12-28' }, facts: FACTS,
};
const LEGEND = { facts: [{ key: 'debt', label: 'Debt', source: 'served source', read: null }], note: 'Dated facts (served).' };
const mount = (over: object = {}) => render(
  <MemoryRouter initialEntries={['/chart-maps?tab=research_watch']}><ResearchWatchCard row={rwRow({ ...ROW, ...over })!} legend={LEGEND} /></MemoryRouter>);
const text = (r: ReturnType<typeof mount>, id: string) => r.getByTestId(`rw-${id}-ZZAA`).textContent;

describe('a full card', () => {
  it('prints the served words of the pin and its facts', () => {
    const r = mount();
    expect(text(r, 'price')).toBe('$7.50 close of 12-24');
    expect(text(r, 'reason')).toBe('why it is here');
    expect(text(r, 'also')).toBe('also in: Named watches');
    expect(text(r, 'dates')).toBe('Added 2026-12-28 · reviewed 2026-12-29 · looked again');
    expect(text(r, 'chart-text')).toBe(ROW.chart.text);
    const lines = { 'sales-check': '✓ pass · served sales reason', 'sales-score': '100/100', adr: '7.10% (2026-12-26) · our bars 6.90% (2026-12-24)',
      cap: '$1.4B (12-01)', target: 'mean $12.40our copy: 12-20 (8 days)', against: '39.5% below', coverage: 'coverage unknown (served)', basis: 'no split on record (served)' };
    for (const [k, v] of Object.entries(lines)) expect(text(r, k), k).toContain(v);
    expect(r.getByTestId('chart-ZZAA')).toBeTruthy();
  });

  it('the weak base is printed with "now"; the origin line prints its flag words once', () => {
    const r = mount();
    const now = r.container.querySelector('[data-now]') as HTMLDetailsElement;
    expect(now.querySelector('summary')!.textContent).toBe('✓ Meets the cohort rules now · weak revenue baseclose of 2026-12-24, scan of 2026-12-28');
    expect(now.dataset).toMatchObject({ now: 'met', weak: 'true' });
    expect(now.open).toBe(false);
    expect(now.querySelector('[data-part="sales"]')!.textContent).toContain('small base last year (served)');
    expect(text(r, 'origin')).toBe(ROW.pin.origin_text);
  });

  it('a flag the origin line does not hold is still printed', () => {
    expect(text(mount({ pin: { ...ROW.pin, origin_text: 'From the scan of 2026-12-26' } }), 'origin')).toBe('From the scan of 2026-12-26weak revenue base that day');
  });

  it('the ticker opens its own page and carries no star', () => {
    const r = mount();
    const a = within(r.getByTestId('rw-card-ZZAA')).getByRole('link', { name: 'ZZAA' });
    expect(a.getAttribute('href')).toMatch(/^\/sepa\/ZZAA(\?|$)/);
    expect(r.container.querySelectorAll('button')).toHaveLength(0);
  });

  it('the folds are closed; news claims are drawn only when served', () => {
    const r = mount();
    for (const d of Array.from(r.container.querySelectorAll('details'))) expect(d.open).toBe(false);
    expect(text(r, 'strict')).toContain('Strict filter: Undecided: ADR missing (served)');
    expect(text(r, 'strict')).toContain('sides differ (served)');
    expect(text(r, 'risk')).toContain('Business-risk facts on record: On record: 1 target cut (served).');
    expect(r.queryByTestId('rw-fud-ZZAA')).toBeNull();
    cleanup();
    const n = mount({ facts: { ...FACTS, fud: { state: 'named', text: 'one claim names it (served)' } } });
    expect(text(n, 'fud')).toBe('News claims on file (yours only)one claim names it (served)');
    expect(text(n, 'risk')).not.toContain('one claim names it');
  });
});

describe('NEG: what is missing', () => {
  it('no facts, no label, no pin block: every line unknown, no ✓, no zero, nothing unprintable', () => {
    for (const over of [{ facts: null, now: null, strict: null, chart: null, listing: null, pin: null, groups: null, name: null },
      { facts: { symbol: 'ZZAA', price: 4, target: [], sales: 'x', context: null }, now: { state: 'met', text: 'Meets the cohort rules now' }, strict: {}, chart: {}, listing: 'on_file', pin: {}, name: 5 }]) {
      const r = mount(over);
      const all = r.container.textContent!;
      expect(all).not.toMatch(/✓|✗|\bNaN\b|undefined|null|\$0|Meets/);
      expect(text(r, 'price')).toBe('price unknown');
      for (const k of ['sales-check', 'sales-score', 'adr', 'target', 'against', 'coverage', 'basis', 'strict', 'reason']) expect(text(r, k), k).toMatch(/unknown/);
      expect(text(r, 'cap')).toBe('Market capnot on file');
      expect(text(r, 'dates')).toBe('Added: day unknown · review unknown');
      cleanup();
    }
  });

  it('a row without the judged limits prints the strict words alone', () => {
    const r = mount({ strict: { group: 'not_judged', text: 'Not judged: an ETF' }, facts: { ...FACTS, overlap: undefined } });
    expect(text(r, 'strict')).toBe('Strict filter: Not judged: an ETF');
    expect(r.getByTestId('rw-strict-ZZAA').tagName).toBe('P');
  });

  it('a ticker our stores do not know: its words and note once, and no chart is asked for', () => {
    const said = 'ZZAA is not a ticker in our stores. Nothing is known about it here. Two classes exist (note).';
    const r = mount({ listing: { state: 'not_on_file', exchange: null, text: said }, pin: { ...ROW.pin, asked: 'ZZQ', listing_note: 'Two classes exist (note).' } });
    expect(text(r, 'listing')).toBe(`${said} · asked as ZZQ`);
    expect(r.queryByTestId('chart-ZZAA')).toBeNull();
  });

  it('a price or a cap without a day says so', () => {
    const r = mount({ facts: { ...FACTS, price: { value: 7.5 }, context: { market_cap: 1.4e9 } } });
    expect(text(r, 'price')).toBe('$7.50 day not on file');
    expect(text(r, 'cap')).toContain('(day not on file)');
    cleanup();
    expect(text(mount({ facts: { ...FACTS, price: { value: 7.5, as_of: '2026-12-24', text: '$7.50, close of 12-24' } } }), 'price')).toBe('$7.50, close of 12-24');
  });

  it('markup in his words is printed as text', () => {
    const r = mount({ pin: { ...ROW.pin, reason: '<img src=x onerror=1><b>bold</b>' } });
    expect(text(r, 'reason')).toBe('<img src=x onerror=1><b>bold</b>');
    expect(r.container.querySelector('img, b')).toBeNull();
  });

  it('an archived pin says when and why', () => {
    expect(text(mount({ pin: { ...ROW.pin, status: 'archived', archived_day: '2026-12-30', archive_note: 'done with it' } }), 'dates')).toContain('archived 2026-12-30 · done with it');
    cleanup();
    expect(text(mount({ pin: { ...ROW.pin, status: 'archived' } }), 'dates')).toContain('archived, day unknown');
  });
});
