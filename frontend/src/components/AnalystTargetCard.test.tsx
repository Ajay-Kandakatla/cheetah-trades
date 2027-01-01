/* 🔭 One Analyst Targets card (2026-12-27, spec §4 WP-4): every served field reaches the DOM, the rating and the target sit
 * in separate labelled lines, and so do the copy day and the action day. NEGATIVES: a bare row prints unknown words and
 * no 0 / NaN / undefined, and the card carries no control but the ticker link. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { attRow, type AttRiskLegend } from '../lib/analystTargetsTab';
import { AnalystTargetCard } from './AnalystTargetCard';

vi.mock('./AnalystTargetChart', () => ({ AnalystTargetChart: ({ row }: any) => <div data-testid={`chart-${row.symbol}`} /> }));
afterEach(cleanup);

const ROW = {
  symbol: 'ONDS', name: 'Ondas Holdings', section: 'both_dates', band: 'below_60_80',
  price: { value: 5.12, source: 'Massive', as_of: '2026-12-24T13:50:00-05:00', as_of_kind: 'print', text: 'last trade 13:50 ET' },
  target: { mean: 16.68, median: 15.5, low: 9, high: 25, source: 'Yahoo via yfinance', fetched_day: '2026-12-25', fetched_age_days: 2,
    provider_as_of: null, provider_as_of_text: 'unknown — provider gives none',
    coverage: { target_n: null, thin: null, eps_n: 4, source: '0q_row', text: 'coverage unknown (EPS-estimate count 4 shown for reference)' } },
  math: { ratio: 0.307, discount_pct: 69.3, discount_text: '69.3% below', upside_pct: 225.8, midpoint: 10.9 },
  rating: { state: 'known', label: 'Bullish', score_0_10: 7.9, bullish_pct: 82, counts: { strongBuy: 3, buy: 6, hold: 2, sell: 0, strongSell: 0 },
    firms: 11, period: '2026-12-01', period_age_days: 26, old: false, prev: { period: '2026-11-01', score: 7.4 },
    source: 'Finnhub counts', read_at: '2026-12-24T22:00:00Z', text: 'Bullish 7.9/10 · 11 firms · 2026-12' },
  actions: { n: 5, latest_single_firm_day: '2026-10-05', latest_single_firm_age_days: 83, latest_single_firm: 'Needham', cuts: 2, raises: 1, net: -1, upgrades: 1, downgrades: 0,
    latest_change: { day: '2026-10-05', firm: 'Needham', prior: 24, new: 18, pct: -25, dir: 'cut' }, read_failed: false,
    rows: [
      { day: '2026-10-05', firm: 'Needham', action: 'main', from_grade: 'Buy', to_grade: 'Buy', prior: 24, new: 18, dir: 'cut', pct: -25 },
      { day: '2026-10-02', firm: 'Oppenheimer', action: 'up', from_grade: 'Hold', to_grade: 'Outperform', prior: 14, new: 20, dir: 'raise', pct: 42.9 },
      { day: '2026-10-01', firm: 'Stifel', action: 'init', from_grade: null, to_grade: 'Buy', prior: null, new: 17, dir: 'new', pct: null },
      { day: '2026-09-30', firm: 'FourthFirm', action: 'main', prior: 10, new: 9, dir: 'cut', pct: -10 },
    ] },
  basis: { state: 'unverified', reason: 'record_read_before_copy', split: null, record_read_day: '2026-12-20',
    text: 'split unverified: the split record was read before our target copy' },
  context: { market_cap: 2.1e9, market_cap_as_of: '2026-08-30', avg_dollar_vol: 3.4e8, liquidity_as_of: '2026-12-24',
    shares_yoy_pct: 61.2, shares_yoy_reason: null, shares_yoy_period: 'Q3 2026', shares_filed: '2026-11-12',
    adr_pct: 9.24, adr_as_of: '2026-12-20', adr_why: null, adr_bars_pct: 8.47, adr_bars_day: '2026-12-24' },
  risk: { line: 'On record: 2 target cuts. Unknown: cash flow (served).', facts: [
    { key: 'target_cuts', state: 'on_record', text: '2 single-firm cuts (served)', as_of: '2026-12-03' }] },
  flags: [
    { key: 'split_unverified', tone: 'warn', text: 'split unverified', title: 'Record read 2026-12-20.' },
    { key: 'target_cuts', tone: 'warn', text: '2 cuts / 1 raise in the 90 days before the copy', title: 'cuts title' },
    { key: 'rating_old', tone: 'muted', text: 'rating old (served)', title: null }],
  sales: { state: 'pass', why: 'ok', passed: true, pending: false, pillar_passed: true, mark: '✓ pass', score: 72, tier: 'strong', accelerating: true,
    consecutive_growth_q: 4, reason: 'served sales reason', yoy: { pct: 31.5, comparable: true, why: null, text: '+31.5% YoY (served)' }, weak_base: false,
    quarter: { label: 'Q3 2026', end_day: '2026-09-30', age_days: 88, filed_day: null, filed_text: 'filing date unknown' },
    source: 'scan', source_day: '2026-12-26', source_text: 'SEPA scan of 12-26 (served)', fundamentals_read_day: null, other: null, note: null,
  },
  chip: { text: '🔭 Analyst: Bullish · PT $16.68 · 69.3% below', title: 'chip title' },
};
const LEGEND: AttRiskLegend = { note: 'Dated facts, not a verdict (served).', facts: [{ key: 'target_cuts', label: 'Target cuts', source: 'Yahoo actions (served)', read: 'the action list (served)' }] };
const mount = (r: unknown = ROW, bandLabel?: string, overlapView = false) =>
  render(<MemoryRouter><AnalystTargetCard row={attRow(r)!} bandLabel={bandLabel} legend={LEGEND} overlapView={overlapView} /></MemoryRouter>);

describe('AnalystTargetCard', () => {
  it('every served value reaches the DOM', () => {
    const { container } = mount();
    const html = container.innerHTML;
    for (const s of ['ONDS', 'Ondas Holdings', '$5.12', 'last trade 13:50 ET', 'Massive', 'print 2026-12-24T13:50:00-05:00',
      '$16.68', '$15.50', '$9.00', '$25.00', 'Yahoo via yfinance', 'Yahoo gives no date for the target', 'coverage unknown (EPS-estimate count 4 shown for reference)',
      '72/100', '✓ pass', 'served sales reason', '+31.5% YoY (served)', 'tier strong', 'quarter ended 09-30', 'filing date unknown', 'Q3 2026',
      'SEPA scan of 12-26 (served)', 'mark dated 2026-12-26', 'fundamentals read day not on file', '4 growth quarters in a row',
      '0.307', '69.3% below', '+225.8%', '$10.90', 'Bullish', '7.9/10', '82% bullish', '11 firms', 'month 2026-12', '3 strong buy',
      '6 buy', '2 hold', 'was 7.4/10 in 2026-11', 'Finnhub counts', 'read 2026-12-24T22:00:00Z', '26 days old',
      '2 cuts · 1 raise', '5 actions on file', 'net -1', '1 upgrades', '0 downgrades', 'last change 10-05',
      'record_read_before_copy', 'split record read 2026-12-20', '$2.1B (08-30)', '$340M (12-24)', '+61.2%', 'Q3 2026',
      'Filed 2026-11-12', 'chip title', 'cuts title', '9.24% (2026-12-20) · our bars 8.47% (2026-12-24)', '2 single-firm cuts (served)']) expect(html, s).toContain(s);
  });

  it('rating and target are separate labelled lines', () => {
    const { getByTestId } = mount();
    const rating = getByTestId('att-rating-ONDS');
    const target = getByTestId('att-target-ONDS');
    expect(rating.querySelector('dt')!.textContent).toBe('Analyst rating');
    expect(target.querySelector('dt')!.textContent).toBe('Price target');
    expect(rating.textContent).not.toContain('$');
    expect(target.textContent).not.toContain('Bullish');
  });

  it('the copy day, the consensus date and the action day are separate labelled lines, never merged', () => {
    const { getByTestId } = mount();
    expect(getByTestId('att-copy-ONDS').textContent).toBe('Our copy:12-25 (2 days)');
    expect(getByTestId('att-consensus-date-ONDS').textContent).toBe('Consensus date:unknown — provider gives none');
    expect(getByTestId('att-action-ONDS').textContent).toBe('Latest single-firm action:10-05 (83 days) · Needham');
  });

  it('the warnings are visible text, cuts read as cuts, a first target is not a raise, three actions at most', () => {
    const { container, getByLabelText } = mount();
    const flags = Array.from(getByLabelText('Warnings').children);
    expect(flags.map((f) => [f.textContent, f.getAttribute('data-tone')])).toEqual([
      ['split unverified', 'warn'], ['2 cuts / 1 raise in the 90 days before the copy', 'warn'], ['rating old (served)', 'muted']]);
    const acts = Array.from(getByLabelText('Dated analyst actions').children).map((li) => li.textContent);
    expect(acts).toEqual([
      '10-05 · Needham · main · Buy · target cut $24.00 → $18.00 (−25.0%)',
      '10-02 · Oppenheimer · up · Hold → Outperform · target raised $14.00 → $20.00 (+42.9%)',
      '10-01 · Stifel · init · Buy · new target $17.00']);
    expect(container.textContent).not.toContain('FourthFirm');
  });

  it('the ticker opens its Analysis tab; NEG: no other link and no button on the card', () => {
    const { container } = mount();
    const links = Array.from(container.querySelectorAll('a'));
    expect(links).toHaveLength(1);
    expect(links[0].getAttribute('href')).toMatch(/^\/sepa\/ONDS\?tab=analysis/);
    expect(container.querySelector('button')).toBeNull();
    expect(container.querySelector('article')!.getAttribute('aria-label')).toContain('ONDS');
  });

  it('the band label prints only when given (the lookup)', () => {
    expect(mount().container.querySelector('.att-bandline')).toBeNull();
    cleanup();
    expect(mount(ROW, 'Band words').container.querySelector('.att-bandline')!.textContent).toBe('Band words');
  });

  it('NEG: a bare row says unknown everywhere; no 0, NaN, null or undefined', () => {
    const { container, getByTestId } = mount({ symbol: 'BARE' });
    expect(getByTestId('att-price-BARE').textContent).toBe('—');
    expect(getByTestId('att-rating-BARE').textContent).toContain('rating unknown');
    expect(getByTestId('att-target-BARE').textContent).toContain('coverage unknown');
    expect(getByTestId('att-consensus-date-BARE').textContent).toBe('Consensus date:unknown');
    expect(getByTestId('att-sales-score-BARE').querySelector('dd')!.textContent).toBe('unknown');
    expect(getByTestId('att-sales-check-BARE').querySelector('dd')!.textContent).toBe('unknown');
    expect(getByTestId('att-sales-quarter-BARE').querySelector('dd')!.textContent).toBe('unknownquarter end unknown · filing date unknown');
    expect(getByTestId('att-copy-BARE').textContent).toContain('date unknown');
    expect(getByTestId('att-action-BARE').textContent).toContain('no dated action on file');
    expect(getByTestId('att-revisions-BARE').textContent).toContain('—');
    expect(getByTestId('att-basis-BARE').textContent).toContain('split record unknown') /* §3.6 */;
    for (const k of ['cap', 'vol', 'shares']) expect(getByTestId(`att-${k}-BARE`).textContent).toContain('not on file');
    expect(getByTestId('att-adr-BARE').querySelector('dd')!.textContent).toBe('unknown · our bars unknown');
    expect(getByTestId('att-risk-BARE').querySelector('summary')!.textContent).toBe('Business-risk facts on record: unknown');
    expect(container.innerHTML).not.toMatch(/NaN|undefined|null/);
    for (const dd of Array.from(container.querySelectorAll('dd'))) expect(dd.textContent).not.toMatch(/\d/);
  });

  it('a change that may be a split is no cut: its own words, its own count, no percentage (V1)', () => {
    const across = { day: '2026-09-09', firm: 'TD Cowen', action: 'main', from_grade: null, to_grade: null, prior: 175, new: 90, dir: 'across_split', pct: null,
      split: '2-for-1 split on 2026-09-03' };
    const { getByTestId, getByLabelText } = mount({ ...ROW, actions: { ...ROW.actions, cuts: 1, raises: 0, across_split: 2, rows: [ROW.actions.rows[0], across] } });
    expect(getByTestId('att-revisions-ONDS').textContent).toContain('1 cut · 0 raises · 2 changes not counted, may be the split');
    const li = getByLabelText('Dated analyst actions').querySelectorAll('li');
    expect(li[1].textContent).toContain('target $175.00 → $90.00, may be the 2-for-1 split on 2026-09-03');
    expect(li[1].textContent).not.toMatch(/cut|raised|%/);
    expect(li[0].textContent).toContain('target cut $24.00 → $18.00');
    expect(li[0].textContent, 'NEG: a real cut names no split').not.toContain('split');
  });

  it('NEG: a failed action read never reads as none on file, and prints no counts', () => {
    const { getByTestId } = mount({ ...ROW, actions: { read_failed: true, cuts: null, raises: null, n: null, rows: [] } });
    expect(getByTestId('att-action-ONDS').textContent).toBe('Latest single-firm action:could not be read on 12-25');
    expect(getByTestId('att-revisions-ONDS').textContent).toBe('Target changes—');
  });

  it('NEG: an EPS-estimate count without the served words is never printed as coverage', () => {
    const { getByTestId } = mount({ ...ROW, target: { mean: 16.68, coverage: { eps_n: 12 } } });
    expect(getByTestId('att-target-ONDS').textContent).toContain('coverage unknown');
    expect(getByTestId('att-target-ONDS').textContent).not.toContain('12');
  });
});

describe('the Bonde sales check', () => {
  const sales = (over: Record<string, unknown>) => mount({ ...ROW, sales: { ...ROW.sales, ...over } });
  const mark = (c: HTMLElement) => c.querySelector('[data-sales]')!;

  it('three labelled lines; the quarter end and the source day sit in separate elements', () => {
    const { container, getByTestId } = mount();
    expect(getByTestId('att-sales-score-ONDS').textContent).toBe('Sales Confidence72/100');
    expect(getByTestId('att-sales-check-ONDS').textContent).toBe('Bonde sales check✓ pass · served sales reason');
    expect(getByTestId('att-sales-quarter-ONDS').textContent)
      .toBe("Latest quarter's revenue, YoY+31.5% YoY (served) · tier strongquarter ended 09-30 · filing date unknown");
    expect(mark(container).getAttribute('data-sales')).toBe('pass');
    expect(getByTestId('att-sales-quarter-ONDS').outerHTML).not.toContain('12-26');
    expect(getByTestId('att-sales-check-ONDS').outerHTML).not.toContain('09-30');
  });

  it('a score of 0 prints 0/100; a null score prints unknown', () => {
    expect(sales({ state: 'fail', passed: false, mark: '✗ fail', score: 0 }).getByTestId('att-sales-score-ONDS').textContent).toBe('Sales Confidence0/100');
    cleanup();
    expect(sales({ score: null }).getByTestId('att-sales-score-ONDS').textContent).toBe('Sales Confidenceunknown');
  });

  it('NEG: only a pass prints ✓; a stale old pass, pending, unknown and a malformed block do not', () => {
    for (const [over, state, text] of [
      [{ state: 'fail', passed: false, mark: '✗ fail' }, 'fail', '✗ fail'],
      [{ state: 'pending', passed: null, mark: 'pending' }, 'pending', 'pending'],
      [{ state: 'stale', passed: null, mark: 'stale, was ✓ pass' }, 'stale', 'stale, was pass'],
      [{ state: 'unknown', passed: null, mark: 'unknown', score: null }, 'unknown', 'unknown'],
      [{ state: null }, 'unknown', 'unknown'], [{ passed: null }, 'unknown', 'unknown'],
    ] as const) {
      const { container } = sales(over);
      expect(mark(container).getAttribute('data-sales')).toBe(state);
      expect(mark(container).querySelector('strong')!.textContent).toBe(text);
      expect(container.innerHTML).not.toContain('✓');
      cleanup();
    }
  });

  it('the weak-base note is visible; a second read that differs is in the title; no comparable YoY prints its reason', () => {
    const { container, getByTestId } = sales({ weak_base: true, note: 'Weak base note (served).', other: { source: 'research_cache', day: '2026-12-20', passed: false },
      yoy: { pct: null, comparable: false, why: 'base too small (served)', text: null } });
    expect(getByTestId('att-sales-check-ONDS').textContent).toContain('Weak base note (served).');
    expect(mark(container).getAttribute('title')).toContain('other read, research_cache 2026-12-20: fail');
    expect(getByTestId('att-sales-quarter-ONDS').textContent).toContain('base too small (served)');
  });
});

/* Follow-up spec §3.5 / §4: the facts and the news claims are two blocks with their own titles. */
describe('the facts and the news claims', () => {
  const FUD = { state: 'named', run_id: '2026-12-21', date: '2026-12-21', written: '2026-12-21 21:42 ET', claims: [
    { title: 'Claim T', direction: 'hit', mechanism: 'Mech', label_text: 'label: mixed', verdict_text: 'confirmed by the report', standing: 'confirmed', links: [], links_more: 0, links_text: 'no link stored' }],
  claims_more: 0, older_reports: 0, confirmed: 1, text: 'named in the news report of 2026-12-21: Claim T' };

  it('two separate elements, each with its title; the news one after the facts', () => {
    const { getByTestId } = mount({ ...ROW, fud: FUD });
    const risk = getByTestId('att-risk-ONDS'); const news = getByTestId('att-fud-ONDS');
    expect(risk.textContent).toContain('Business-risk facts on record: On record: 2 target cuts. Unknown: cash flow (served).');
    expect(news.textContent).toContain('News claims on file (yours only)');
    expect(risk.contains(news) || news.contains(risk)).toBe(false);
    expect(risk.compareDocumentPosition(news) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(risk.textContent).not.toContain('Claim T');
    expect(news.textContent).not.toContain('single-firm cuts');
    expect(news.textContent).not.toMatch(/fud/i);
  });

  it('the facts are folded on the list and open on the overlap view, which also prints the limits', () => {
    const a = mount();
    expect(a.container.querySelector('details')!.open).toBe(false);
    expect(a.queryByTestId('att-legs-ONDS')).toBeNull();
    cleanup();
    const b = mount({ ...ROW, overlap: { group: 'met', legs: [{ key: 'cap', label: 'Market cap', state: 'pass', text: '$564.6M (served)', source: 'Yahoo', as_of: '2026-11-09' }] } }, undefined, true);
    expect(b.container.querySelector('details')!.open).toBe(true);
    expect(b.getByTestId('att-legs-ONDS').textContent).toContain('$564.6M (served)');
  });

  it('NEG: without the key there is no news block and no such word at all', () => {
    const b = mount();
    expect(b.queryByTestId('att-fud-ONDS')).toBeNull();
    expect(b.container.innerHTML).not.toMatch(/fud|news/i);
  });

  it('a name without a target copy still draws: price, target, math and basis are null (§3.4)', () => {
    const { container, getByTestId } = mount({ symbol: 'RXRX', section: null, band: null, price: null, target: null, math: null, basis: null,
      overlap: { group: 'unknown', legs: [{ key: 'target', label: 'Price against target', state: 'unknown', value: null, text: 'no target copy on file', source: null, as_of: null, why: null }],
        action: null, missing: ['target'] } }, undefined, true);
    expect(getByTestId('att-legs-RXRX').textContent).toContain('no target copy on file');
    expect(getByTestId('att-legs-RXRX').textContent).toContain('Missing: target');
    expect(container.innerHTML).not.toMatch(/NaN|undefined|null|✓/);
  });
});
