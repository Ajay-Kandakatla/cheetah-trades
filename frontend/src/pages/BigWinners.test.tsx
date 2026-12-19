import { describe, it, expect, vi, beforeEach, afterEach, beforeAll } from 'vitest';
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import type { TvcPreset } from '../lib/tvcPreset';
import { BW_PAGE_STEP, BW_WORDS, bwMarks, parseBigWinners } from '../lib/bigWinners';
import { EXTRA_ENTRIES } from '../lib/navSearch';
import { BigWinnersPage } from './BigWinners';
import DualMomentumBoardNote from '../components/DualMomentumBoardNote';
import { DualMomentumPage } from './DualMomentum';

/* 🏆 Big winners page (spec big winners rev 1 §3.8-3.9, WP-4 fe-page). TvcMount is mocked (a stub TvcHost that records
 * its props + useTvcAllowed read from the page's TvcScopeContext) and tvcPreset's daily list is a local stub, so these
 * tests never wait on the chart package. The fixture is the §3.2 schema with the MRNA numbers of §1.5, MU carried on
 * both lists, CFLT ended before the chart window (06-22), EA ended inside it, a stale row and a withheld split row. */

const H = vi.hoisted(() => ({
  hosts: [] as Array<{ symbol: string; preset?: TvcPreset | null }>,
  user: { user: { is_primary_admin: true } as { is_primary_admin?: boolean } | null, loading: false },
  INDS: [{ id: 'stub-sma', kind: 'sma', on: true }],
}));

vi.mock('../components/TvcMount', async () => {
  const React = await import('react');
  const { TvcScopeContext } = await import('../lib/tvcStore');
  return {
    TvcHost: (p: { symbol: string; preset?: TvcPreset | null }) => {
      H.hosts.push(p);
      return React.createElement('div', { 'data-testid': `tvc-host-${p.symbol}` });
    },
    useTvcAllowed: () => {
      const s = React.useContext(TvcScopeContext);
      return !!s && s.on && (s.owner || s.watch);
    },
  };
});
vi.mock('../lib/tvcPreset', () => ({ TVC_PRESET_DAILY_INDS: H.INDS }));
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => H.user }));

/* ── fixture ─────────────────────────────────────────────────────────── */

const blk = (o: Record<string, unknown>) => ({
  first_date: '2026-01-02', first_close: 10, peak_date: '2026-06-01', peak_close: 15, multiple: 1.5, pct_peak: 50,
  pct_last: 20, sessions_to_peak: 100, x2_date: null, x2_sessions: null, x3_date: null, x3_sessions: null,
  x5_date: null, x5_sessions: null, sessions_on: 10, still_on: false, last_on: '2026-02-01',
  months_on: [['2026-01', 10]], chart_from: '2025-09-30', carried: false, ...o,
});
const row = (o: Record<string, unknown>) => ({
  symbol: 'X', is_etf: false, first_list: 's2', state: 'ok', state_text: null, split_check: 'none', stale: false,
  stale_asof: null, ended: false, last_bar: '2026-12-18', last_close: 12, winner: false, s2: blk({}), dm: null, ...o,
});
const MRNA = row({
  symbol: 'MRNA', winner: true, last_close: 240.76,
  s2: blk({ first_date: '2026-01-15', first_close: 39.36, peak_date: '2026-11-09', peak_close: 269.0, multiple: 6.8343,
    pct_peak: 583.4, pct_last: 511.7, sessions_to_peak: 205, x2_date: '2026-07-02', x2_sessions: 115,
    x3_date: '2026-08-19', x3_sessions: 148, x5_date: '2026-09-25', x5_sessions: 174, sessions_on: 167, still_on: true,
    last_on: '2026-12-18', chart_from: '2025-10-15',
    months_on: [['2026-01', 11], ['2026-02', 19], ['2026-03', 21], ['2026-04', 9], ['2026-06', 10], ['2026-07', 12],
      ['2026-08', 13], ['2026-09', 21], ['2026-10', 22], ['2026-11', 17], ['2026-12', 12]] }),
  dm: blk({ first_date: '2026-08-19', first_close: 174.38, peak_date: '2026-11-09', peak_close: 269.0, multiple: 1.5426,
    pct_peak: 54.3, pct_last: 38.1, sessions_to_peak: 57, sessions_on: 86, still_on: true, chart_from: '2026-05-18' }),
});
const MU = row({
  symbol: 'MU', winner: true,
  s2: blk({ first_date: '2026-01-02', first_close: 315.42, multiple: 2.2208, x2_date: '2026-10-01', x2_sessions: 190, carried: true, still_on: true }),
  dm: blk({ first_date: '2026-01-02', first_close: 315.42, multiple: 2.2208, x2_date: '2026-10-01', x2_sessions: 190, carried: true }),
});
const STAL = row({
  symbol: 'STAL', winner: true, stale: true, stale_asof: '2026-12-17',
  state_text: 'Bars did not load at the rebuild — numbers as of 2026-12-17.',
  s2: blk({ first_date: '2026-02-02', multiple: 2.5, x2_date: '2026-05-01', x2_sessions: 60 }),
});
const CFLT = row({ symbol: 'CFLT', ended: true, last_bar: '2026-03-16', state_text: 'Last traded 2026-03-16.' });
const EA = row({ symbol: 'EA', ended: true, last_bar: '2026-08-04', state_text: 'Last traded 2026-08-04.' });
const SPLT = row({
  symbol: 'SPLT', state: 'split_unadjusted', state_text: 'Bars not adjusted for the 1-for-10 split on 2026-05-01 — multiple withheld.',
  s2: blk({ first_date: '2026-03-02', first_close: null, peak_date: null, peak_close: null, multiple: null, pct_peak: null,
    pct_last: null, sessions_to_peak: null }),
});
const FILL = Array.from({ length: 250 }, (_, i) => row({ symbol: `F${String(i).padStart(3, '0')}`, s2: blk({ multiple: 1.1 }) }));

const BASE_ANY = '134 of 1575 at least doubled, listed close to peak close (8.5%). Any liquid name from the same dates: 5.9%. One year, hindsight.';
const BASE_DM = '58 of 402 at least doubled, listed close to peak close (14.4%). Any liquid name from the same dates: 4.6%. One year, hindsight.';
const LABELS = {
  first: 'First listed in 2026', carried: 'On the list at the start of 2026', peak: 'Peak close', now: 'now',
  sessions: 'sessions', on_list: 'Sessions on the list', still_on: 'still on', etf: 'ETF', stale: 'stale', chart: 'Chart',
  open_symbol: 'Open {symbol}', chart_owner_only: 'Charts are for the owner account.',
  chart_ended: "No chart: the last bar is older than the chart's window.", show_more: 'Show {n} more',
  s2: 'Stage 2', dm: 'Dual Momentum', tbl_month: 'Listed in', tbl_members: 'Names', tbl_x2: '≥ 2×', tbl_x3: '≥ 3×',
  tbl_cmp: 'Same dates, any liquid name ≥ 2×',
};
const MARKS = { s2: 'S2', dm: 'DM', carried_s2: 'S2 from 2025', carried_dm: 'DM from 2025', x2: '2×', x3: '3×', peak: 'Peak' };
const byMonth = [{ month: '2026-01', members: 724, x2: 108, x3: 30, x2_pct: 14.9, cmp_x2_pct: 8.8 },
  { month: '2026-09', members: 43, x2: 0, x3: 0, x2_pct: 0, cmp_x2_pct: null }];
const base = (line: string, o: Record<string, unknown> = {}) => ({
  members: 1575, measured: 1575, x2: 134, x3: 35, x5: 8, withheld: 0, unchecked: 0, stale: 1, one_session: 58, carried: 324,
  cmp: { x2_pct: 5.9, x3_pct: 1.2, x5_pct: 0.3 }, ever_rows: 2421, listed_pct: 65.1, now_under_x2: 99, now_under_first: 29,
  by_month: byMonth, line, ...o,
});
const TITLE = '🏆 Big winners — Stage 2 & Dual Momentum, 2026';
const ASOF = 'Closed daily bars through Fri 2026-12-18 · 243 sessions from 2026-01-02 · rebuilt Fri 12-18 21:46 ET';
const NOTE1 = 'Stage 2 list = Stage 2 and a SEPA candidate (Trend Template with RS at least 70, and liquid) at that session\'s close.';
const top = (rows: unknown[], scope: 'all' | 'winners', o: Record<string, unknown> = {}) => ({
  state: 'ok', year: 2026, prev_year: 2025, v: 1, title: TITLE, asof: '2026-12-18', first_session: '2026-01-02',
  carry_session: '2025-12-31', sessions: 243, built_at: 1797000000, built_at_et: 'Fri 12-18 21:46 ET', recorded_from: null,
  asof_line: ASOF, hindsight_line: 'Hindsight record, not a signal. Multiple = peak close ÷ the close of the first session of 2026 the name was listed.',
  chips: [{ key: 'x2', min: 2.0, label: '≥ 2×' }, { key: 'x3', min: 3.0, label: '≥ 3×' }, { key: 'x5', min: 5.0, label: '≥ 5×' },
    { key: 'all', min: null, label: 'All members' }],
  lists: [{ key: 'any', label: 'Either list' }, { key: 's2', label: 'Stage 2' }, { key: 'dm', label: 'Dual Momentum' }],
  sorts: [{ key: 'multiple', label: 'Biggest multiple' }, { key: 'first', label: 'First listed' }, { key: 'double', label: 'Fastest to double' }],
  base: { any: base(BASE_ANY), s2: base('S2 line'), dm: base(BASE_DM, { members: 403, x2: 58 }) },
  labels: LABELS, mark_labels: MARKS, notes: [NOTE1, 'Peak and latest are closes, not intraday highs.'],
  counts: { members: 1575, winners: 134, rows: rows.length }, rows_scope: scope, rows, years: [2026],
  chart_live_from: '2026-06-22', ...o,
});
const WIN = top([MRNA, MU, STAL], 'winners');
const ALL = top([MRNA, MU, STAL, CFLT, EA, SPLT, ...FILL], 'all');

/* ── harness ─────────────────────────────────────────────────────────── */

type Route = (url: string) => unknown;
let route: Route;
let calls: string[];
const json = (b: unknown) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(b) } as Response);

beforeEach(() => {
  H.hosts.length = 0;
  H.user = { user: { is_primary_admin: true }, loading: false };
  calls = [];
  route = (u) => (u.includes('all=1') ? ALL : WIN);
  vi.stubGlobal('fetch', vi.fn((u: string) => {
    calls.push(String(u));
    const b = route(String(u));
    return b instanceof Error ? Promise.reject(b) : json(b);
  }));
});
afterEach(() => { vi.unstubAllGlobals(); });

const mount = async () => {
  const r = render(<MemoryRouter><BigWinnersPage /></MemoryRouter>);
  await screen.findByTestId('bw-title');
  return r;
};
const hostOf = (s: string) => H.hosts.filter((h) => h.symbol === s).pop();

/* ── tests ───────────────────────────────────────────────────────────── */

describe('🏆 Big winners page — defaults and served words', () => {
  it('default = chip x2, list any, sort multiple; one read with all=0', async () => {
    await mount();
    expect(screen.getByTestId('bw-chip-btn-x2').getAttribute('aria-pressed')).toBe('true');
    expect(screen.getByTestId('bw-chip-btn-all').getAttribute('aria-pressed')).toBe('false');
    expect(screen.getByTestId('bw-list-btn-any').getAttribute('aria-pressed')).toBe('true');
    expect((screen.getByTestId('bw-sort') as HTMLSelectElement).value).toBe('multiple');
    expect(calls.filter((c) => c.includes('/sepa/big-winners'))).toHaveLength(1);
    expect(calls[0]).toMatch(/\/sepa\/big-winners\?all=0$/);
    expect(screen.getByTestId('bw-chip-btn-x2').textContent).toBe('≥ 2× 134');
  });

  it('[C3] title, as-of line and the count line WITH its comparison are printed verbatim; the page adds no number', async () => {
    await mount();
    expect(screen.getByTestId('bw-title').textContent).toBe(TITLE);
    expect(screen.getByTestId('bw-asof').textContent).toBe(ASOF);
    const line = screen.getByTestId('bw-base-line');
    expect(line.textContent).toBe(BASE_ANY);
    expect(line.getAttribute('role')).toBe('status');
    expect(line.textContent).toContain('5.9%');
    fireEvent.click(screen.getByTestId('bw-list-btn-dm'));
    expect(screen.getByTestId('bw-base-line').textContent).toBe(BASE_DM);
  });

  it('the notes and the by-month table are inside the ⓘ fold only, not in the page body', async () => {
    const { container } = await mount();
    expect(screen.queryByTestId('bw-by-month')).toBeNull();
    expect(container.textContent).not.toContain(NOTE1);
    expect(container.textContent).not.toContain('Hindsight record');
    fireEvent.click(screen.getByLabelText(`What is ${TITLE}?`));
    const dlg = screen.getByRole('dialog');
    const table = within(dlg).getByTestId('bw-by-month');
    expect(dlg.textContent).toContain(NOTE1);
    expect(dlg.textContent).toContain('Hindsight record, not a signal.');
    expect(table.querySelector('thead')!.textContent).toBe('Listed inNames≥ 2×≥ 3×Same dates, any liquid name ≥ 2×');
    const rows = table.querySelectorAll('tbody tr');
    expect(rows[0].textContent).toBe('2026-01724108 (14.9%)308.8%');
    expect(rows[1].lastElementChild!.textContent).toBe('—');   // a null cmp prints "—"
    expect(screen.getByTestId('bw-grid').querySelector('table')).toBeNull();
  });
});

describe('🏆 Big winners page — tiles', () => {
  it('[C11] MRNA: first listed 01-15 @ $39.36, ×6.83 with "now +512%" right beside it, DM first date 08-19', async () => {
    await mount();
    const first = screen.getByTestId('bw-first-MRNA').textContent!;
    expect(first).toContain(LABELS.first);
    expect(first).toContain('01-15');
    expect(first).toContain('$39.36');
    const mult = screen.getByTestId('bw-mult-MRNA');
    expect(mult.textContent).toBe('×6.83');
    expect(mult.nextElementSibling).toBe(screen.getByTestId('bw-now-MRNA'));
    expect(screen.getByTestId('bw-now-MRNA').textContent).toBe('now +512%');
    expect(screen.getByTestId('bw-other-MRNA').textContent).toContain('08-19');
    expect(screen.getByTestId('bw-other-MRNA').textContent).toContain('Dual Momentum');
    expect(screen.getByTestId('bw-levels-MRNA').textContent).toBe('2× 115 sessions (07-02) · 3× 148 sessions (08-19) · 5× 174 sessions (09-25)');
    expect(screen.getByTestId('bw-peak-MRNA').textContent).toBe('Peak close $269.00 11-09 (205 sessions)');
    const tile = screen.getByTestId('bw-tile-MRNA');
    expect(tile.querySelector('details summary')!.textContent).toBe('Sessions on the list: 167 · still on');
    expect(tile.querySelectorAll('details li')).toHaveLength(11);
    expect(within(tile).getByText('MRNA').getAttribute('href')).toBe('/sepa/MRNA');
  });

  it('[C4] MU shows the carried label, never the first-listed label', async () => {
    await mount();
    const t = screen.getByTestId('bw-first-MU').textContent!;
    expect(t).toContain(LABELS.carried);
    expect(t).not.toContain(LABELS.first);
    expect(screen.getByTestId('bw-other-MU').textContent).toContain(LABELS.carried);
  });

  it('rows come biggest multiple first; the multiple chips do not refetch', async () => {
    await mount();
    const order = Array.from(screen.getByTestId('bw-grid').children).map((e) => e.getAttribute('data-testid'));
    expect(order).toEqual(['bw-tile-MRNA', 'bw-tile-STAL', 'bw-tile-MU']);
    fireEvent.click(screen.getByTestId('bw-chip-btn-x5'));
    expect(Array.from(screen.getByTestId('bw-grid').children).map((e) => e.getAttribute('data-testid'))).toEqual(['bw-tile-MRNA']);
    fireEvent.change(screen.getByTestId('bw-sort'), { target: { value: 'first' } });
    fireEvent.click(screen.getByTestId('bw-chip-btn-x2'));
    expect(Array.from(screen.getByTestId('bw-grid').children).map((e) => e.getAttribute('data-testid'))).toEqual(['bw-tile-MU', 'bw-tile-MRNA', 'bw-tile-STAL']);
    expect(calls.filter((c) => c.includes('/sepa/big-winners'))).toHaveLength(1);
  });

  it('owner: TvcHost gets tf 1D, the daily list, poll false, viewFrom = chart_from, and the marks', async () => {
    await mount();
    const h = hostOf('MRNA')!;
    expect(h.preset!.tf).toBe('1D');
    expect(h.preset!.poll).toBe(false);
    expect(h.preset!.inds).toBe(H.INDS);
    expect(h.preset!.viewFrom).toBe('2025-10-15');
    const p = parseBigWinners(WIN)!;
    expect(h.preset!.marks).toEqual(bwMarks(p.rows[0], 'any', p.mark_labels));
    expect(hostOf('MU')!.preset!.marks!.filter((m) => m.tone === 'carry')).toHaveLength(2);
    expect(screen.getByTestId('tvc-host-MRNA')).toBeTruthy();
  });

  it('[C12c] a stale row shows the stale chip and its state_text', async () => {
    await mount();
    expect(screen.getByTestId('bw-stale-STAL').textContent).toBe('stale');
    expect(screen.getByTestId('bw-state-STAL').textContent).toBe('Bars did not load at the rebuild — numbers as of 2026-12-17.');
    expect(screen.queryByTestId('bw-stale-MRNA')).toBeNull();
  });
});

describe('🏆 Big winners page — All members', () => {
  it('chip all refetches with all=1; charts sit behind the per-row button; rows come BW_PAGE_STEP at a time', async () => {
    await mount();
    fireEvent.click(screen.getByTestId('bw-chip-btn-all'));
    await screen.findByTestId('bw-more');
    expect(calls.some((c) => /\?all=1$/.test(c))).toBe(true);
    const grid = screen.getByTestId('bw-grid');
    expect(grid.children).toHaveLength(BW_PAGE_STEP);
    const total = 6 + FILL.length;
    expect(screen.getByTestId('bw-more').textContent).toBe(`Show ${total - BW_PAGE_STEP} more`);
    H.hosts.length = 0;
    expect(screen.queryByTestId('tvc-host-MRNA')).toBeNull();
    fireEvent.click(screen.getByTestId('bw-chart-btn-MRNA'));
    expect(screen.getByTestId('tvc-host-MRNA')).toBeTruthy();
    expect(H.hosts.map((h) => h.symbol)).toEqual(['MRNA']);
    fireEvent.click(screen.getByTestId('bw-more'));
    expect(screen.getByTestId('bw-grid').children).toHaveLength(total);
    expect(screen.queryByTestId('bw-more')).toBeNull();
  });

  it('[C9] NEGATIVE: CFLT (owner, ended before the window) → no TvcHost, the served chart_ended words, its state_text and the link', async () => {
    await mount();
    fireEvent.click(screen.getByTestId('bw-chip-btn-all'));
    await screen.findByTestId('bw-chart-btn-CFLT');
    H.hosts.length = 0;
    fireEvent.click(screen.getByTestId('bw-chart-btn-CFLT'));
    expect(screen.queryByTestId('tvc-host-CFLT')).toBeNull();
    expect(H.hosts).toHaveLength(0);
    const words = screen.getByTestId('bw-chart-ended-CFLT');
    expect(words.textContent).toContain(LABELS.chart_ended);
    expect(within(words).getByText('Open CFLT').getAttribute('href')).toBe('/sepa/CFLT');
    expect(screen.getByTestId('bw-state-CFLT').textContent).toBe('Last traded 2026-03-16.');
    fireEvent.click(screen.getByTestId('bw-chart-btn-EA'));            // ended 08-04, inside the window → drawn
    expect(screen.getByTestId('tvc-host-EA')).toBeTruthy();
  });

  it('NEGATIVE: a withheld split row prints its state_text and "—", and is in All only', async () => {
    await mount();
    expect(screen.queryByTestId('bw-tile-SPLT')).toBeNull();
    fireEvent.click(screen.getByTestId('bw-chip-btn-all'));
    fireEvent.click(await screen.findByTestId('bw-more'));      // a null multiple sorts last: past the first page
    await screen.findByTestId('bw-tile-SPLT');
    const order = Array.from(screen.getByTestId('bw-grid').children).map((e) => e.getAttribute('data-testid'));
    expect(order[order.length - 1]).toBe('bw-tile-SPLT');
    expect(screen.getByTestId('bw-mult-SPLT').textContent).toBe('—');
    expect(screen.getByTestId('bw-now-SPLT').textContent).toBe('now —');
    expect(screen.getByTestId('bw-state-SPLT').textContent).toContain('multiple withheld');
  });
});

describe('🏆 Big winners page — negatives', () => {
  it('NEGATIVE: not the owner → no TvcHost at all, the served owner-only words and the /sepa/MRNA link', async () => {
    H.user = { user: { is_primary_admin: false }, loading: false };
    await mount();
    expect(H.hosts).toHaveLength(0);
    expect(screen.queryByTestId('tvc-host-MRNA')).toBeNull();
    const w = screen.getByTestId('bw-chart-owner-MRNA');
    expect(w.textContent).toContain('Charts are for the owner account.');
    expect(within(w).getByText('Open MRNA').getAttribute('href')).toBe('/sepa/MRNA');
  });

  it('NEGATIVE: while /auth/me loads, or with no user, nothing mounts a chart', async () => {
    H.user = { user: { is_primary_admin: true }, loading: true };
    const r = await mount();
    expect(H.hosts).toHaveLength(0);
    r.unmount();
    H.user = { user: null, loading: false };
    await mount();
    expect(H.hosts).toHaveLength(0);
  });

  it('NEGATIVE: state none → the served text, no tiles', async () => {
    route = () => ({ state: 'none', text: 'No big-winners record is built yet.', years: [] });
    render(<MemoryRouter><BigWinnersPage /></MemoryRouter>);
    expect((await screen.findByTestId('bw-none')).textContent).toBe('No big-winners record is built yet.');
    expect(screen.queryByTestId('bw-grid')).toBeNull();
  });

  it('NEGATIVE: a failed fetch → BW_WORDS.failed + retry; retry reads again', async () => {
    route = () => new Error('net');
    render(<MemoryRouter><BigWinnersPage /></MemoryRouter>);
    const err = await screen.findByTestId('bw-error');
    expect(err.textContent).toContain(BW_WORDS.failed);
    route = () => WIN;
    fireEvent.click(within(err).getByText(BW_WORDS.retry));
    await screen.findByTestId('bw-title');
    expect(calls.filter((c) => c.includes('/sepa/big-winners'))).toHaveLength(2);
  });

  it('NEGATIVE: years of one → no year select; two years → the select, and a pick refetches with &year=', async () => {
    await mount();
    expect(screen.queryByTestId('bw-year')).toBeNull();
    route = (u) => (u.includes('year=2026') ? WIN : top([MRNA], 'winners', { years: [2026, 2027], year: 2027 }));
    H.hosts.length = 0;
    const r2 = render(<MemoryRouter><BigWinnersPage /></MemoryRouter>);
    const sel = await within(r2.container).findByTestId('bw-year');
    expect((sel as HTMLSelectElement).value).toBe('2027');
    fireEvent.change(sel, { target: { value: '2026' } });
    await waitFor(() => expect(calls.some((c) => /\?all=0&year=2026$/.test(c))).toBe(true));
  });
});

describe('🏆 Big winners — links and search', () => {
  it('the 🏎️ tab note carries the link; its page link still points at /dual-momentum', () => {
    render(<MemoryRouter><DualMomentumBoardNote board={{ header: 'h' } as never} sorts={[]} sort="default" onSort={() => {}} /></MemoryRouter>);
    expect(screen.getByTestId('cm-dm-winners-link').getAttribute('href')).toBe('/big-winners');
    expect(screen.getByTestId('cm-dm-winners-link').textContent).toBe('🏆 Big winners');
    expect(screen.getByTestId('cm-dm-page-link').getAttribute('href')).toBe('/dual-momentum');
  });

  it('the /dual-momentum head carries the link', () => {
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})));
    render(<MemoryRouter><DualMomentumPage /></MemoryRouter>);
    expect(screen.getByTestId('dm-big-winners-link').getAttribute('href')).toBe('/big-winners');
  });

  it('the search index has exactly one /big-winners entry, under SEPA', () => {
    const e = EXTRA_ENTRIES.filter((x) => x.to === '/big-winners');
    expect(e).toHaveLength(1);
    expect(e[0].parent).toBe('sepa');
    expect(e[0].label).toBe('SEPA ▸ 🏆 Big winners');
    expect(e[0].keywords).toEqual(expect.arrayContaining(['big winners', 'doubled', 'tripled', 'multibagger']));
  });
});

describe('🏆 Big winners — source guards', () => {
  const SRC: Record<string, string> = {};
  const files = ['pages/BigWinners.tsx', 'lib/bigWinners.ts', 'hooks/useBigWinners.ts', 'styles/bigWinners.css', 'pages/Sepa.tsx', 'App.tsx'];
  beforeAll(async () => {
    const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const fs: any = mod?.default || mod;
    const root = (globalThis as any).process?.cwd?.() || '.';
    for (const f of files) SRC[f] = fs.readFileSync(`${root}/src/${f}`, 'utf8');
  });

  it('the SEPA head carries the link, and the route sits behind feature sepa', () => {
    expect(SRC['pages/Sepa.tsx']).toMatch(/<Link to=\{BW_ROUTE\} data-testid="sepa-big-winners-link"[^>]*>\{BW_LINK_LABEL\}<\/Link>/);
    expect(SRC['App.tsx']).toMatch(/<Route path="\/big-winners"\s+element=\{<FeatureRoute feature="sepa"><BigWinnersPage \/><\/FeatureRoute>\} \/>/);
    expect(SRC['App.tsx']).toMatch(/const BigWinnersPage\s+= lazyWithReload\(\(\) => import\('\.\/pages\/BigWinners'\)/);
  });

  it('the new files: no b-word, no email-shaped string, and the page imports no chart library', () => {
    for (const f of files.slice(0, 4)) {
      expect(SRC[f], f).not.toMatch(/bounc/i);
      expect(SRC[f], f).not.toMatch(/[\w.+-]+@[\w-]+\.[a-z]{2,}/i);
      expect(SRC[f], f).not.toMatch(/\bedge\b|predict/i);
    }
    const imports = Array.from(SRC['pages/BigWinners.tsx'].matchAll(/from '([^']+)'/g), (m) => String(m[1]));
    expect(imports.filter((m) => !m.startsWith('.'))).toEqual(['react', 'react-router-dom']);
    expect(SRC['pages/BigWinners.tsx']).not.toMatch(/lightweight-charts|TvcChart'/);
  });
});
