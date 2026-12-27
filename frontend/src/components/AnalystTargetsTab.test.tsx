/* 🔭 Analyst Targets tab (2026-12-27, spec §4 WP-4): the component with fetch stubbed and payloads built inline (§3.4
 * shape). The cross-fixture test against the server's own JSON is components/AnalystTargetsTab.fixture.test.tsx, owned by
 * WP-8 (spec §4): the served fixture is WP-2's and does not exist yet.
 * NEGATIVES throughout: only GETs, no polling, no refresh / enter / buy control, nothing re-sorted, no banned word, no
 * null / NaN printed, a stale answer dropped, a failure never blanks the list. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import AnalystTargetsTab from './AnalystTargetsTab';

vi.mock('./AnalystTargetChart', () => ({ AnalystTargetChart: ({ row }: any) => <div data-testid={`chart-${row.symbol}`} /> }));

const BANNED = ['intrin' + 'sic', 'fair' + ' value', 'under' + 'valued', 'che' + 'ap', 'barg' + 'ain', 'A' + '\\+', 'boun' + 'ce',
  'will' + ' reach', 'like' + 'ly', 'hit' + ' rate', 'track' + ' record', 'curr' + 'ent (analyst )?target', 'curr' + 'ent section',
  'confirmed' + ' split', 'consensus' + ' action', 'Bonde' + ' score'];
const BANNED_RE = new RegExp(BANNED.join('|'), 'i');

const block = (state: string, passed: boolean | null, mark: string, over: Record<string, unknown> = {}) => ({
  state, why: 'ok', passed, pending: state === 'pending', pillar_passed: passed, mark, score: 72, tier: 'strong', accelerating: true, consecutive_growth_q: 4,
  reason: `reason ${state} (served)`, yoy: { pct: 31.5, comparable: true, why: null, text: '+31.5% (served)' }, weak_base: false,
  quarter: { label: 'Q3 2026', end_day: '2026-09-30', age_days: 88, filed_day: null, filed_text: 'filing date unknown' },
  source: 'scan', source_day: '2026-12-26', source_text: 'SEPA scan of 12-26 (served)', fundamentals_read_day: null, other: null, note: null, ...over,
});
const SALES = {
  pass: block('pass', true, '✓ pass'), fail: block('fail', false, '✗ fail', { score: 0 }), pending: block('pending', null, 'pending', { score: null }),
  stale: block('stale', null, 'stale, was ✓ pass', { pillar_passed: true }), unknown: block('unknown', null, 'unknown', { score: null, tier: null }),
};

const row = (symbol: string, section = 'both_dates', over: Record<string, unknown> = {}) => ({
  symbol, name: `${symbol} Inc`, section, band: 'below_60_80',
  price: { value: 5, source: 'Massive', as_of: '2026-12-24', as_of_kind: 'close', text: 'close of 12-24' },
  target: { mean: 16, median: 15, low: 9, high: 25, source: 'Yahoo via yfinance', fetched_day: '2026-12-25', fetched_age_days: 2,
    provider_as_of: null, provider_as_of_text: 'unknown — provider gives none',
    coverage: { target_n: null, thin: null, eps_n: 6, source: '0q_row', text: 'coverage unknown (EPS-estimate count 6 shown for reference)' } },
  math: { ratio: 0.3125, discount_pct: 68.8, discount_text: '68.8% below', upside_pct: 220, midpoint: 10.5 },
  rating: { state: 'known', label: 'Bullish', score_0_10: 7.5, bullish_pct: 80, counts: { strongBuy: 2, buy: 4 }, firms: 6,
    period: '2026-12-01', period_age_days: 26, old: false, prev: null, source: 'Finnhub', read_at: '2026-12-24T22:00:00Z', text: 'x' },
  actions: { n: 1, latest_single_firm_day: '2026-10-05', latest_single_firm_age_days: 83, latest_single_firm: 'Needham', cuts: 1, raises: 0, net: -1, upgrades: 0, downgrades: 0,
    latest_change: { day: '2026-10-05', firm: 'Needham', prior: 24, new: 18, pct: -25, dir: 'cut' }, read_failed: false,
    rows: [{ day: '2026-10-05', firm: 'Needham', action: 'main', from_grade: 'Buy', to_grade: 'Buy', prior: 24, new: 18, dir: 'cut', pct: -25 }] },
  basis: section === 'split_unverified'
    ? { state: 'unverified', reason: 'no_record', split: null, record_read_day: null, text: 'split unverified: no split record on file' }
    : { state: 'ok', reason: null, split: null, record_read_day: '2026-12-26', text: 'split record checked (served)' },
  context: { market_cap: 2e9, market_cap_as_of: '2026-08-30', avg_dollar_vol: 3e8, liquidity_as_of: '2026-12-24', shares_yoy_pct: null,
    shares_yoy_reason: null, shares_yoy_period: null, shares_filed: null },
  flags: section === 'split_unverified' ? [{ key: 'split_unverified', tone: 'warn', text: 'split unverified', title: 'No split record on file.' }]
    : [{ key: 'target_cuts', tone: 'warn', text: '1 single-firm cut (served)', title: null }],
  sales: SALES.pass,
  chip: { text: `chip ${symbol}`, title: `title ${symbol}` },
  ...over,
});

const BELOW = '60–80% BELOW target';
const AT = 'Price AT 60–80% of target (20–40% below)';
const PAYLOAD = {
  status: 'ready', reason: null, tab: 'analyst_targets', label: '🔭 Analyst Targets', display_only: true,
  headline: '🔴 Outside Gajjala — a watch list, not a signal. Not measured.',
  count_line: '44 names with a checked split basis · 3 with both dates within 90 days · 55 research only, split unverified',
  generated_at: '2026-12-27T10:00:00-05:00', base_built_at: '2026-12-27T09:55:00-05:00', stale_build: false,
  session_close: '2026-12-24', action_feed_through: '2026-12-03',
  quotes: { state: 'stored_close', read_at: null, phase: 'closed', source: 'Massive', text: 'stored closes of 12-24' },
  params: { band: 'below_60_80', sort: 'discount', dir: 'desc', rating: 'all', sales: 'pass', symbol: null },
  sales_views: [{ key: 'pass', label: 'Pass', count: 28, split_unverified: 30 }, { key: 'fail', label: 'Fail', count: 9, split_unverified: 15 },
    { key: 'pending', label: 'Pending', count: 6, split_unverified: 8 }, { key: 'stale', label: 'Stale', count: 1, split_unverified: 2 },
    { key: 'unknown', label: 'Unknown', count: 0, split_unverified: 0 }, { key: 'all', label: 'All', count: 44, split_unverified: 55 }],
  sales_line: 'Bonde sales check in this band: 28 pass · 9 fail (served).',
  thresholds: { COPY_OLD_DAYS: 90 },
  bands: [
    { key: 'over_80_below', label: 'More than 80% below target', listed: true, count: 28, both_dates: 2, action_old: 1, copy_old: 25, split_unverified: 22 },
    { key: 'below_60_80', label: BELOW, listed: true, count: 44, both_dates: 3, action_old: 2, copy_old: 89, split_unverified: 55 },
    { key: 'below_40_60', label: '40–60% below target', listed: true, count: 186, both_dates: 32, action_old: 21, copy_old: 133, split_unverified: 96 },
    { key: 'at_60_80', label: AT, listed: true, count: 216, both_dates: 140, action_old: 41, copy_old: 260, split_unverified: 225 },
    { key: 'below_0_20', label: 'Less than 20% below target', listed: false, count: 587, both_dates: 364, action_old: 60, copy_old: 163, split_unverified: 378 },
    { key: 'at_or_above', label: 'At or above target', listed: false, count: 132, both_dates: 66, action_old: 22, copy_old: 44, split_unverified: 87 }],
  sorts: [{ key: 'discount', label: 'Discount' }, { key: 'action_date', label: 'Latest single-firm action' },
    { key: 'eps_count', label: 'EPS-estimate count' }, { key: 'revision', label: 'Single-firm raises minus cuts' }, { key: 'sales_score', label: 'Sales Confidence' }],
  ratings: [{ key: 'all', label: 'Any rating', count: 44, split_unverified: 55 }, { key: 'high', label: 'High rating', count: 20, split_unverified: 21 }],
  sections: [
    { key: 'both_dates', label: 'Both within 90 days (served)', count: 2, shown: 2, before_sales: 2, hidden: [], empty: 'No name has both dates (served).' },
    { key: 'action_old', label: 'Action older (served)', count: 1, shown: 1, before_sales: 3, hidden: [{ key: 'fail', label: 'Fail', count: 2 }], empty: 'None (served A).' },
    { key: 'copy_old', label: 'Copy older (served)', count: 1, shown: 1, before_sales: 1, hidden: [], empty: 'None (served C).' },
    { key: 'split_unverified', label: 'Research only (served)', count: 225, shown: 1, before_sales: 225, hidden: [], empty: 'None (served U).' }],
  counts: { docs: 1668, with_target: 1486, fetch_failed: 49, no_target: 133, quarantined: 13, split_unverified: 863 },
  /* Not alphabetical and not by discount: the served order must survive. */
  rows: [row('ZZZ'), row('AAA', 'both_dates', { math: { ratio: 0.21, discount_pct: 79, discount_text: '79.0% below', upside_pct: 376, midpoint: 11 } }),
    row('OLD', 'action_old'), row('CPY', 'copy_old'), row('UNV', 'split_unverified')],
  rows_max: 250, truncated: 0,
  quarantine: [{ symbol: 'SNDK', name: 'Sandisk', reason: 'split_after_action', text: '8-for-1 split on 11-20.', mean: 220.45,
    fetched_day: '2026-12-20', latest_single_firm_day: '2026-11-02', latest_single_firm: 'Needham', split: { execution_date: '2026-11-20', split_from: 1, split_to: 8 } }],
  quarantine_more: 12,
  scale_unverified: [{ symbol: 'SCL', name: 'Scale Co', reason: 'price_jump_live', text: 'Price scale unverified: served words. Cause not known.', mean: 100,
    fetched_day: '2026-12-21', latest_single_firm_day: '2026-11-03', latest_single_firm: null }],
  scale_unverified_more: 4,
  failed: [{ symbol: 'FAIL', text: 'target copy failed 12-12' }], failed_more: 0,
  unpriced: [{ symbol: 'NOPX', text: 'last close 12-10' }], unpriced_more: 3,
  lookup: null,
  lines: { honesty: 'Honesty (test H).', rules: ['Rule (test R).'], data: ['Data (test D).'], sources: ['Source (test S).'], gaps: ['Gap (test G).'] },
};
type P = Record<string, any>;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const res = (body: unknown, ok = true) => ({ ok, status: ok ? 200 : 503, json: async () => clone(body) }) as unknown as Response;

let get: ReturnType<typeof vi.fn>;
const stub = (f: (url: string) => Response | Promise<Response>) => {
  get = vi.fn(async (u: RequestInfo | URL, _i?: RequestInit) => f(String(u)));
  vi.stubGlobal('fetch', get);
};
const urls = () => get.mock.calls.map((c) => String(c[0]));
const query = (i: number) => new URLSearchParams(urls()[i].split('?')[1] ?? '');

async function mount(body: P = PAYLOAD) {
  stub(() => res(body));
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=analyst_targets']}><AnalystTargetsTab /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.att-board:not([data-state="loading"])')).not.toBeNull());
  return r;
}
const flush = () => act(async () => { for (let i = 0; i < 10; i += 1) await Promise.resolve(); });
const click = async (el: HTMLElement) => { fireEvent.click(el); await flush(); };
const cards = (el: HTMLElement) => Array.from(el.querySelectorAll('article')).map((a) => a.getAttribute('data-testid')!.slice(9));

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const root = (globalThis as any).process?.cwd?.() || '.';
  return (mod?.default || mod).readFileSync(`${root}/${rel}`, 'utf8');
}
const FILES = ['src/components/AnalystTargetsTab.tsx', 'src/components/AnalystTargetCard.tsx', 'src/components/AnalystTargetChart.tsx',
  'src/lib/analystTargetsTab.ts', 'src/styles/analystTargets.css'];

beforeEach(() => { try { localStorage.clear(); } catch { /* no storage in this host */ } });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.useRealTimers(); });

describe('load', () => {
  it('ONE GET on mount, with no parameter (the server decides what the tab opens on)', async () => {
    await mount();
    expect(get).toHaveBeenCalledTimes(1);
    expect(urls()[0]).toMatch(/\/chart-maps\/analyst-targets$/);
  });

  it('NEG: a non-ok answer, a thrown fetch and an unknown shape say so, with no list and no control', async () => {
    for (const f of [() => res({}, false), () => { throw new Error('net'); }, () => res({ hello: 1 })]) {
      stub(f as any);
      const r = render(<MemoryRouter><AnalystTargetsTab /></MemoryRouter>);
      await waitFor(() => expect(r.getByRole('alert').textContent).toBe('Could not load the analyst targets list.'));
      expect(r.container.querySelectorAll('button, article')).toHaveLength(0);
      cleanup();
    }
  });

  it('a served error prints its served reason', async () => {
    const r = await mount({ status: 'error', reason: 'The store did not answer (served).' });
    expect(r.getByRole('alert').textContent).toBe('Could not build the analyst targets list. The store did not answer (served).');
  });

  it('NEG: never polls', async () => {
    vi.useFakeTimers();
    stub(() => res(PAYLOAD));
    render(<MemoryRouter><AnalystTargetsTab /></MemoryRouter>);
    await flush();
    await act(async () => { await vi.advanceTimersByTimeAsync(60 * 60 * 1000); });
    expect(get).toHaveBeenCalledTimes(1);
  });
});

describe('head and fold', () => {
  it('the served count line, the sales line, the quote text and the action feed day', async () => {
    const r = await mount();
    const head = r.getByTestId('att-head').textContent!;
    expect(head).toContain('55 research only, split unverified');
    expect(r.getByTestId('att-sales-line').textContent).toBe(PAYLOAD.sales_line);
    expect(head).toContain('stored closes of 12-24');
    expect(head).toContain('broker actions on file end 12-03');
    expect(r.getByTestId('att-quotes').getAttribute('data-quotes')).toBe('stored_close');
  });

  it('the headline shows; the fold is closed and holds every line, the counts and the four name lists', async () => {
    const r = await mount();
    const note = r.getByTestId('att-note') as HTMLDetailsElement;
    expect(note.open).toBe(false);
    expect(note.querySelector('summary')!.textContent).toContain(PAYLOAD.headline);
    const fold = r.getByTestId('att-fold');
    expect(Array.from(fold.querySelectorAll('[data-line]')).map((e) => e.textContent)).toEqual([
      'Honesty (test H).', 'Rule (test R).', 'Data (test D).', 'Source (test S).', 'Gap (test G).']);
    expect(fold.textContent).toContain('49 target copy failed');
    const q = r.getByTestId('att-quarantine-SNDK').textContent!;
    for (const s of ['8-for-1 split on 11-20.', '$220.45', 'our copy 12-20', 'latest single-firm action 11-02, Needham', '1→8 on 11-20']) expect(q).toContain(s);
    expect(r.getByTestId('att-quarantine-more').textContent).toBe('+12 more');
    expect(r.getByTestId('att-quarantine').textContent).toContain('Held out: split on record');
    const scale = r.getByTestId('att-scale').textContent!;
    for (const s of ['Held out: price scale unverified', 'SCL', 'latest single-firm action 11-03, firm not named', '+4 more']) expect(scale).toContain(s);
    expect(scale).not.toMatch(/split|SNDK/i);
    expect(r.queryByTestId('att-fud-head')).toBeNull();
    expect(r.getByTestId('att-failed-FAIL').textContent).toBe('FAIL — target copy failed 12-12');
    expect(r.queryByTestId('att-failed-more')).toBeNull();
    expect(r.getByTestId('att-unpriced-NOPX').textContent).toBe('NOPX — last close 12-10');
    expect(r.getByTestId('att-unpriced-more').textContent).toBe('+3 more');
  });

  it('a stale build and a cut list say so; NEG: neither line otherwise', async () => {
    const a = await mount();
    expect(a.queryByTestId('att-stale-build')).toBeNull();
    expect(a.queryByTestId('att-truncated')).toBeNull();
    cleanup();
    const b = await mount({ ...PAYLOAD, stale_build: true, truncated: 191 });
    expect(b.getByTestId('att-stale-build').textContent).toContain('the build before it');
    expect(b.getByTestId('att-truncated').textContent).toBe('191 more in this view are not shown (at most 250 rows).');
  });
});

describe('sections', () => {
  it('four served sections in order, main list open, the older and research-only ones folded with their counts; row order kept', async () => {
    const r = await mount();
    const folds = ['both_dates', 'action_old', 'copy_old', 'split_unverified'].map((k) => r.getByTestId(`att-fold-${k}`));
    expect(folds.map((f) => f.textContent!.slice(2))).toEqual([
      'Both within 90 days (served) (2)', 'Action older (served) (1 of 3)', 'Copy older (served) (1)',
      'Research only (served) (225, 1 of 225 shown)']);
    expect(folds.map((f) => f.getAttribute('aria-expanded'))).toEqual(['true', 'false', 'false', 'false']);
    expect(Array.from(r.container.querySelectorAll('.att-section')).map((s) => s.getAttribute('data-testid')))
      .toEqual(['att-section-both_dates', 'att-section-action_old', 'att-section-copy_old', 'att-section-split_unverified']);
    expect(cards(r.container)).toEqual(['ZZZ', 'AAA']);
    await click(folds[1]);
    expect(cards(r.getByTestId('att-section-action_old'))).toEqual(['OLD']);
    expect(document.getElementById(folds[1].getAttribute('aria-controls')!)!.hidden).toBe(false);
    expect(get).toHaveBeenCalledTimes(1);
  });

  it('a research-only name is in its own section and no other, flagged on its card and on its table row', async () => {
    const r = await mount();
    for (const k of ['action_old', 'copy_old', 'split_unverified']) await click(r.getByTestId(`att-fold-${k}`));
    expect(cards(r.container)).toEqual(['ZZZ', 'AAA', 'OLD', 'CPY', 'UNV']);
    expect(cards(r.getByTestId('att-section-split_unverified'))).toEqual(['UNV']);
    expect(within(r.getByTestId('att-card-UNV')).getByLabelText('Warnings').textContent).toBe('split unverified');
    await click(r.getByText('Table'));
    expect(within(r.getByTestId('att-row-UNV')).getByLabelText('Warnings').textContent).toBe('split unverified');
    expect(within(r.getByTestId('att-table-split_unverified')).getAllByRole('row')).toHaveLength(2);
  });

  it('an empty main list prints its served sentence while the older counts still show', async () => {
    const r = await mount({ ...PAYLOAD, rows: PAYLOAD.rows.slice(2),
      sections: PAYLOAD.sections.map((s, i) => (i === 0 ? { ...s, count: 0 } : s)) });
    expect(r.getByTestId('att-empty-both_dates').textContent).toBe('No name has both dates (served).');
    expect(r.getByTestId('att-fold-copy_old').textContent).toContain('(1)');
  });

  it('NEG: a section with a count but no row in this answer never claims to be empty', async () => {
    const r = await mount({ ...PAYLOAD, rows: [], truncated: 4 });
    expect(r.getByTestId('att-empty-both_dates').textContent).toBe('Past the end of the rows shown.');
  });

  it('24 cards, then 24 more; a new view starts at 24 again', async () => {
    const many = { ...PAYLOAD, rows: Array.from({ length: 60 }, (_, i) => row(`N${i}`)) };
    const r = await mount(many);
    expect(cards(r.container)).toHaveLength(24);
    await click(r.getByTestId('att-more-both_dates'));
    expect(cards(r.container)).toHaveLength(48);
    await click(r.getByTestId('att-more-both_dates'));
    expect(cards(r.container)).toHaveLength(60);
    expect(r.queryByTestId('att-more-both_dates')).toBeNull();
    stub(() => res({ ...many, params: { ...PAYLOAD.params, band: 'at_60_80' } }));
    await click(r.getByTestId('att-band-at_60_80'));
    expect(cards(r.container)).toHaveLength(24);
  });
});

describe('controls', () => {
  it('both 60–80 bands under their own served labels and counts; the unlisted bands are counted, not offered', async () => {
    const r = await mount();
    expect(r.getByTestId('att-band-below_60_80').textContent).toBe(`${BELOW} (44 + 55 unverified)`);
    expect(r.getByTestId('att-band-at_60_80').textContent).toBe(`${AT} (216 + 225 unverified)`);
    expect(r.getByTestId('att-band-below_60_80').getAttribute('aria-pressed')).toBe('true');
    expect(r.getByTestId('att-band-at_60_80').getAttribute('aria-pressed')).toBe('false');
    expect(r.queryByTestId('att-band-at_or_above')).toBeNull();
    expect(r.getByTestId('att-unlisted').textContent).toBe(
      'Counted, not listed: Less than 20% below target (587 + 378 unverified) · At or above target (132 + 87 unverified)');
  });

  it('a band, a rating and a sort change are one GET each, carrying the served view', async () => {
    const r = await mount();
    await click(r.getByTestId('att-band-at_60_80'));
    expect(Object.fromEntries(query(1))).toEqual({ band: 'at_60_80', sort: 'discount', dir: 'desc', rating: 'all', sales: 'pass' });
    await click(r.getByTestId('att-rating-high'));
    expect(query(2).get('rating')).toBe('high');
    fireEvent.change(r.getByLabelText('Sort'), { target: { value: 'eps_count' } });
    await flush();
    expect(query(3).get('sort')).toBe('eps_count');
    expect(query(3).has('dir')).toBe(false);
    expect(get).toHaveBeenCalledTimes(4);
  });

  it('every control has a name', async () => {
    const r = await mount();
    for (const n of ['Price against target', 'Analyst rating', 'Bonde sales check', 'View']) expect(r.getByRole('group', { name: n })).toBeTruthy();
    expect(r.getByLabelText('Ticker lookup').tagName).toBe('INPUT');
    expect(r.getByRole('search')).toBeTruthy();
    for (const b of r.getAllByRole('button')) expect((b.textContent || '').trim()).not.toBe('');
  });

  it('NEG: a failed change keeps the list and says it is the one before', async () => {
    const r = await mount();
    stub(() => res({}, false));
    await click(r.getByTestId('att-band-at_60_80'));
    expect(r.getByRole('alert').textContent).toBe('Could not load the analyst targets list. The list below is the one before it.');
    expect(cards(r.container)).toEqual(['ZZZ', 'AAA']);
    expect(r.getByTestId('att-band-below_60_80').getAttribute('aria-pressed')).toBe('true');
  });

  it('NEG: a slow older answer never replaces a newer one', async () => {
    const r = await mount();
    const wait: ((x: Response) => void)[] = [];
    stub(() => new Promise<Response>((ok) => { wait.push(ok); }));
    fireEvent.click(r.getByTestId('att-band-at_60_80'));
    fireEvent.click(r.getByTestId('att-band-below_40_60'));
    wait[1](res({ ...PAYLOAD, rows: [row('NEWER')], params: { ...PAYLOAD.params, band: 'below_40_60' } }));
    await flush();
    wait[0](res({ ...PAYLOAD, rows: [row('OLDER')], params: { ...PAYLOAD.params, band: 'at_60_80' } }));
    await flush();
    expect(cards(r.container)).toEqual(['NEWER']);
  });
});

describe('table', () => {
  it('the same rows with the warning visible, sortable headers as buttons, and its own scroll box', async () => {
    const r = await mount();
    await click(r.getByText('Table'));
    expect(get).toHaveBeenCalledTimes(1);
    const table = r.getByTestId('att-table-both_dates');
    expect(Array.from(table.querySelectorAll('tbody tr')).map((t) => t.getAttribute('data-testid'))).toEqual(['att-row-ZZZ', 'att-row-AAA']);
    const tr = r.getByTestId('att-row-ZZZ');
    expect(within(tr).getByLabelText('Warnings').textContent).toBe('1 single-firm cut (served)');
    const cell = (k: string) => tr.querySelector(`[data-col="${k}"]`)!.textContent;
    expect(cell('discount')).toBe('68.8% below');
    expect(cell('ratio')).toBe('0.3125');
    expect(cell('copy')).toBe('12-25 (2 days)');
    expect(cell('consensus_date')).toBe('unknown — provider gives none');
    expect(cell('action')).toBe('10-05 (83 days) · Needham');
    expect(cell('coverage')).toBe('coverage unknown (EPS-estimate count 6 shown for reference)');
    expect([cell('sales_score'), cell('sales_check')]).toEqual(['72/100', '✓ pass · reason pass (served)']);
    expect(cell('sales_quarter')).toBe('+31.5% (served) · tier strongquarter ended 09-30 · filing date unknown');
    expect(Array.from(table.querySelectorAll('thead th')).slice(2, 6).map((h) => h.textContent))
      .toEqual(['Warnings', 'Sales Confidence', 'Bonde sales check', "Latest quarter's revenue, YoY"]);
    expect(cell('actions')).toContain('target cut $24.00 → $18.00');
    expect(cell('shares')).toBe('not on file');
    expect(tr.querySelector('a')!.getAttribute('href')).toMatch(/^\/sepa\/ZZZ\?tab=analysis/);
    const box = table.parentElement!;
    expect([box.className, box.getAttribute('role'), box.getAttribute('tabindex')]).toEqual(['att-table-wrap', 'region', '0']);
    expect(Array.from(table.querySelectorAll('th[aria-sort]')).map((h) => [h.querySelector('button')!.textContent, h.getAttribute('aria-sort')]))
      .toEqual([['Sales Confidence', 'none'], ['Against target ▼', 'descending'], ['Latest single-firm action', 'none'],
        ['Single-firm target changes', 'none'], ['EPS-estimate count', 'none']]);
  });

  it('the sorted header flips the served direction; another header asks for its sort', async () => {
    const r = await mount();
    await click(r.getByText('Table'));
    stub(() => res({ ...PAYLOAD, params: { ...PAYLOAD.params, dir: 'asc' } }));
    await click(r.getByRole('button', { name: /Against target/ }));
    expect([query(0).get('sort'), query(0).get('dir')]).toEqual(['discount', 'asc']);
    expect(r.getByRole('columnheader', { name: /Against target/ }).getAttribute('aria-sort')).toBe('ascending');
    await click(r.getByRole('button', { name: 'Single-firm target changes' }));
    expect([query(1).get('sort'), query(1).has('dir')]).toEqual(['revision', false]);
  });
});

describe('ticker lookup', () => {
  const look = async (lookup: P) => {
    const r = await mount();
    stub(() => res({ ...PAYLOAD, params: { ...PAYLOAD.params, symbol: lookup.symbol }, lookup }));
    fireEvent.change(r.getByLabelText('Ticker lookup'), { target: { value: ` ${String(lookup.symbol).toLowerCase()} ` } });
    fireEvent.submit(r.getByRole('search'));
    await flush();
    return r;
  };

  it('a listed name: one GET, its card and its own band', async () => {
    const r = await look({ symbol: 'MU', state: 'row', band: 'at_60_80', row: row('MU'), text: 'MU is listed (served).' });
    expect(get).toHaveBeenCalledTimes(1);
    expect(query(0).get('symbol')).toBe('MU');
    const box = r.getByTestId('att-lookup');
    expect(cards(box)).toEqual(['MU']);
    expect(box.textContent).toContain(AT);
  });

  it('every other state prints its served sentence and no card', async () => {
    for (const state of ['quarantine', 'scale_unverified', 'unpriced', 'fetch_failed', 'no_target', 'not_on_file']) {
      const r = await look({ symbol: 'QQX', state, band: null, row: null, text: `Served words for ${state}.` });
      const box = r.getByTestId('att-lookup');
      expect(box.getAttribute('data-state')).toBe(state);
      expect(box.querySelector('[role="status"]')!.textContent).toBe(`QQX — Served words for ${state}.`);
      expect(cards(box)).toEqual([]);
      expect(box.querySelector('[data-testid^="chart-"]')).toBeNull();
      cleanup();
    }
  });

  it('clear drops the symbol; NEG: an empty lookup sends nothing', async () => {
    const r = await look({ symbol: 'QQX', state: 'not_on_file', band: null, row: null, text: 'Not on file (served).' });
    stub(() => res(PAYLOAD));
    await click(r.getByText('Clear lookup'));
    expect(query(0).has('symbol')).toBe(false);
    expect(r.queryByTestId('att-lookup')).toBeNull();
    fireEvent.submit(r.getByRole('search'));
    await flush();
    expect(get).toHaveBeenCalledTimes(1);
  });
});

describe('the Bonde sales check', () => {
  const each = Object.entries(SALES);
  const states = { ...PAYLOAD, rows: each.map(([k, sales]) => row(k.toUpperCase(), 'both_dates', { sales })) };

  it('the served views with their counts; the served one is on; a tap sends it and keeps band, rating and sort', async () => {
    const r = await mount();
    const group = r.getByRole('group', { name: 'Bonde sales check' });
    expect(Array.from(group.querySelectorAll('button')).map((b) => [b.textContent, b.getAttribute('aria-pressed')])).toEqual([
      ['Pass (28 + 30 unverified)', 'true'], ['Fail (9 + 15 unverified)', 'false'], ['Pending (6 + 8 unverified)', 'false'],
      ['Stale (1 + 2 unverified)', 'false'], ['Unknown (0 + 0 unverified)', 'false'], ['All (44 + 55 unverified)', 'false']]);
    await click(r.getByTestId('att-sales-fail'));
    expect(Object.fromEntries(query(1))).toEqual({ band: 'below_60_80', sort: 'discount', dir: 'desc', rating: 'all', sales: 'fail' });
  });

  it('every state on its card and on its table row; NEG: ✓ only on the pass', async () => {
    const r = await mount(states);
    for (const v of ['card', 'row']) {
      if (v === 'row') await click(r.getByText('Table'));
      for (const [k] of each) {
        const el = r.getByTestId(`att-${v}-${k.toUpperCase()}`);
        const mark = el.querySelector('[data-sales]')!;
        expect(mark.getAttribute('data-sales')).toBe(k);
        expect(mark.textContent).toContain(`reason ${k} (served)`);
        expect((el.textContent || '').includes('✓'), `${v} ${k}`).toBe(k === 'pass');
      }
      expect(r.getByTestId(`att-${v}-FAIL`).textContent).toContain('0/100');
      expect(r.getByTestId(`att-${v}-PENDING`).textContent).not.toMatch(/\d\/100/);
    }
    expect(r.getByTestId('att-row-PENDING').querySelector('[data-col="sales_score"]')!.textContent).toBe('unknown');
  });

  it('NEG: a missing or malformed block is unknown, never a pass', async () => {
    const r = await mount({ ...PAYLOAD, rows: [undefined, null, 'pass', { state: 'pass' }].map((sales, i) => row(`M${i}`, 'both_dates', { sales })) });
    for (let i = 0; i < 4; i += 1) {
      expect(r.getByTestId(`att-card-M${i}`).querySelector('[data-sales]')!.getAttribute('data-sales')).toBe('unknown');
    }
    expect(r.container.textContent).not.toContain('✓');
  });

  it('the header asks the server for sort=sales_score and carries aria-sort; the served order is kept', async () => {
    const r = await mount(states);
    await click(r.getByText('Table'));
    stub(() => res({ ...states, params: { ...PAYLOAD.params, sort: 'sales_score' } }));
    await click(r.getByRole('button', { name: 'Sales Confidence' }));
    expect([query(0).get('sort'), query(0).has('dir')]).toEqual(['sales_score', false]);
    expect(r.getByRole('columnheader', { name: /Sales Confidence/ }).getAttribute('aria-sort')).toBe('descending');
    expect(Array.from(r.getByTestId('att-table-both_dates').querySelectorAll('tbody tr')).map((t) => t.getAttribute('data-testid')))
      .toEqual(each.map(([k]) => `att-row-${k.toUpperCase()}`));
  });

  it('an empty list behind the filter: the served sentence, one button per hidden view, and Show all', async () => {
    const r = await mount({ ...PAYLOAD, rows: [], sections: [{ key: 'both_dates', label: 'Main', count: 0, shown: 0, before_sales: 3, empty: 'Hidden: 1 fail · 2 pending (served).',
      hidden: [{ key: 'fail', label: 'Fail', count: 1 }, { key: 'pending', label: 'Pending', count: 2 }] }] });
    expect(r.getByTestId('att-fold-both_dates').textContent).toContain('Main (0 of 3)');
    expect(r.getByTestId('att-empty-both_dates').textContent).toBe('Hidden: 1 fail · 2 pending (served).');
    const buttons = () => Array.from(r.getByTestId('att-hidden-both_dates').querySelectorAll('button'));
    expect(buttons().map((b) => b.textContent)).toEqual(['Show 1 fail', 'Show 2 pending', 'Show all']);
    await click(buttons()[0]);
    await click(buttons()[2]);
    expect([query(1).get('sales'), query(2).get('sales')]).toEqual(['fail', 'all']);
  });

  it('NEG: a list that is empty before the filter offers no other view', async () => {
    const r = await mount({ ...PAYLOAD, rows: [], sections: [{ key: 'both_dates', label: 'Main', count: 0, shown: 0, before_sales: 0, hidden: [], empty: 'Nothing (served).' }] });
    expect(r.getByTestId('att-empty-both_dates').textContent).toBe('Nothing (served).');
    expect(r.queryByTestId('att-hidden-both_dates')).toBeNull();
  });

  it('green only on a pass, red only on a fail', async () => {
    const css = await readSource('src/styles/analystTargets.css');
    expect(css.match(/var\(--positive/g)).toHaveLength(1);
    expect(css).toMatch(/\[data-sales="pass"\] \.att-mark \{ color: var\(--positive/);
    expect(css).toMatch(/\[data-sales="fail"\] \.att-mark \{ color: var\(--negative/);
    expect(css).not.toMatch(/data-sales="(pending|stale|unknown)"/);
  });
});

describe('the FUD column', () => {
  const named = { state: 'named', run_id: '2026-12-21', date: '2026-12-21', claims: [], claims_more: 0, older_reports: 0, text: 'named in FUD report 2026-12-21 (served)' };
  const none = { state: 'not_named', run_id: null, date: null, claims: [], text: 'no stored FUD report names it — not proof of no negative news' };

  it('with `fud` in the payload: the head sentence, a last column, a card line and a link; never a sort or a filter', async () => {
    const r = await mount({ ...PAYLOAD, fud: { state: 'ok', reports: 9, newest_run_id: '2026-12-21', newest_date: '2026-12-21', text: 'Not a news check (served).' },
      rows: [row('ZZZ', 'both_dates', { fud: named }), row('AAA', 'both_dates', { fud: none })] });
    expect(r.getByTestId('att-fud-head').textContent).toBe('Not a news check (served).');
    expect(r.getByTestId('att-fud-ZZZ').textContent).toContain(named.text);
    await click(r.getByText('Table'));
    const heads = Array.from(r.getByTestId('att-table-both_dates').querySelectorAll('thead th'));
    expect(heads[heads.length - 1].textContent).toBe('FUD reports (yours only)');
    expect(heads[heads.length - 1].querySelector('button')).toBeNull();
    const cell = (s: string) => r.getByTestId(`att-row-${s}`).querySelector('[data-col="fud"]')!;
    expect(cell('ZZZ').querySelector('a')!.getAttribute('href')).toBe('/chart-maps?tab=news&view=fud&run=2026-12-21');
    expect(cell('AAA').textContent).toBe(none.text);
    expect(cell('AAA').querySelector('a')).toBeNull();
  });

  it('NEG: no `fud` in the payload → no FUD text anywhere, on cards or in the table', async () => {
    const r = await mount();
    expect(r.container.innerHTML).not.toMatch(/fud/i);
    await click(r.getByText('Table'));
    expect(r.container.innerHTML).not.toMatch(/fud/i);
  });
});

describe('what the tab must never do', () => {
  it('NEG: only GETs; no refresh, enter, buy or watch control; no banned word; nothing unprintable', async () => {
    const r = await mount({ ...PAYLOAD, rows: [...PAYLOAD.rows, { symbol: 'BARE', section: 'both_dates' }] });
    for (const v of ['cards', 'table']) {
      if (v === 'table') await click(r.getByText('Table'));
      for (const e of Array.from(r.container.querySelectorAll('button, a'))) {
        expect(e.textContent || '').not.toMatch(/refresh|reload|rescan|\benter\b|\bbuy\b|\btrade\b|☆|★|watch/i);
      }
      expect(r.container.textContent).not.toMatch(BANNED_RE);
      expect(r.container.textContent).not.toMatch(/\bfresh\b/i);
      expect(r.container.innerHTML).not.toMatch(/NaN|undefined|\bnull\b/);
    }
    await click(r.getByTestId('att-band-at_60_80'));
    for (const c of get.mock.calls) expect((c[1] as RequestInit | undefined)?.method ?? 'GET').toBe('GET');
  });

  it('NEG: the sources — no write, no timer, no provider route, no arithmetic on a served number, no banned word', async () => {
    for (const f of FILES) {
      const src = await readSource(f);
      expect(src, f).not.toMatch(/method:|setInterval|setTimeout|AnalystPulseModal|\/sepa\/analyst\/|WatchlistButton/);
      expect(src, f).not.toMatch(BANNED_RE);
      const code = src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, '');
      expect(code, f).not.toMatch(/\b(mean|median|price|value|ratio|midpoint|discount_pct|upside_pct)\b\)?\s[-+*/]\s/);
      expect(code, f).not.toMatch(/\b(tier|score|growth_yoy_pct)\b\)?\s*([<>]=?|[=!]==?)\s*\d/);
      for (const w of ['latest' + '_day', 'latest_action' + '_day', 'n_' + 'analysts', 'pt_' + 'change']) expect(src, f).not.toContain(w);
      expect(code, f).not.toMatch(/\bfresh\b/i);
      expect(code, f).not.toMatch(/\s[-+*/]\s\(?[\w.]*\.(mean|price|value|ratio|midpoint|discount_pct|upside_pct)\b/);
    }
  });

  it('the tab file states its own rules', async () => {
    const src = await readSource(FILES[0]);
    for (const s of ['No house chips on this tab', 'the served order orders this list', 'Display only: no alert, no lane, no order.']) {
      expect(src).toContain(s);
    }
  });

  it('430 px: one card column, stacked controls, and the table scrolls in its own box', async () => {
    const css = await readSource('src/styles/analystTargets.css');
    const phone = css.slice(css.indexOf('@media (max-width: 430px)'));
    expect(phone).toMatch(/\.att-cards \{ grid-template-columns: minmax\(0, 1fr\); \}/);
    expect(phone).toMatch(/\.att-controls \{ flex-direction: column;/);
    expect(css).toMatch(/\.att-table-wrap \{[^}]*max-width: 100%;[^}]*overflow-x: auto;/);
  });
});
