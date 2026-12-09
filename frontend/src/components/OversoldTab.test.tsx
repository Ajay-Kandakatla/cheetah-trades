/* 🪫 Oversold tab (2026-12-09, oversold spec §3.4 / §4.3). Ajay: "can you create me an over sold tab based on RSI …" ·
 * "Just display only and also add SOXL in to that list" · "Whole scan universe". The component with fetch stubbed and
 * payloads built inline (§3.2 shape): ONE GET, served order, the three chip groups (AND), the sort cycle back to the
 * served order, the ETF refetch, the fold (headline visible, closed, every served line inside), the count line, the
 * pinned non-ok row, warming re-GETs, error states. NEGATIVES throughout (null RSI never 0, no NaN / undefined, no
 * banned word, no enter / buy control, liquid null not kept by Liquid only, no scan stamp when scan_ahead is false). */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import OversoldTab, {
  OS_DEFAULT_FILTER, OS_WARM_TRIES, OVERSOLD_PATH, osFilterRows, osLineStrings, osMonthDay, osNextSort, osScanStamp,
  osSortRows, type OsPayload, type OsRow,
} from './OversoldTab';
import { TAB_META } from '../lib/chartMaps';

const BANNED = [
  'b' + 'ounce', 'fake', 'rebound', 'will reverse', 'poised', 'expected to', 'likely to', 'potential to', "won't drop", 'predict',
];
const BANNED_RE = new RegExp(BANNED.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|'), 'i');

const row = (symbol: string, extra: Partial<OsRow> = {}): OsRow => ({
  symbol, name: `${symbol} Inc`, cohorts: ['scan'], pinned: false, is_etf: false, state: 'ok', note: null,
  close: 12.5, as_of: '2026-12-08', n_bars: 501, rsi14: 25.5, rsi2: 40.1, sma200: 14, above_200: false,
  pct_vs_200: -10.71, chg_pct: -2.3, tags: ['wilder'], liquid: true, avg_dollar_vol: 24_000_000,
  stage: 4, rs_rank: 12, sector: 'Tech', in_scan: 'row', scan_note: null, ...extra,
});

const LINES = {
  playbook: "Gajjala's playbook has no RSI or oversold rule (test line A).",
  definition: ['Definition one (test line B).', 'Definition two (test line C).', 'Closed daily bars only (test line D).'],
  measured: ['MEASURED study one (test line E).', 'MEASURED study two (test line F).'],
  unmeasured: 'UNMEASURED: neither rule (test line G).',
  pinned: 'SOXL is listed whether or not (test line H).',
  order: 'Order: your lists first (test line I).',
  data: ['Names read (test line J).', 'Not read, so never tagged (test line K).'],
};

const READY: OsPayload = {
  status: 'ready', tab: 'oversold', label: '\u{1FAAB} Oversold', session: '2026-12-09', expected_as_of: '2026-12-08',
  built_at: '2026-12-09T09:12:00-05:00', stale_scan: false, scan_as_of: '2026-12-08T16:32:00-05:00',
  scan_session: '2026-12-08', scan_ahead: false,
  rules: [
    { key: 'wilder', chip: 'RSI-14 < 30', period: 14, below: 30, source: 'Wilder source (test)', url: 'https://example.org/rsi' },
    { key: 'connors', chip: 'RSI-2 < 10 · above 200-day', period: 2, below: 10, trend_sma: 200, exit_sma: 5,
      source: 'Connors source (test)', url: 'https://example.org/rsi2' },
  ],
  cohorts: [
    { key: 'long_term', names: 109, read: 108, not_read: 1, listed: 1, as_of: null, state: 'ready', reason: null },
    { key: 'explosive', names: 39, read: 37, not_read: 2, listed: 1, as_of: null, state: 'ready', reason: null },
    { key: 'added', names: 1, read: 1, not_read: 0, listed: 1, as_of: null, state: 'ready', reason: null },
    { key: 'scan', names: 3828, read: 3780, not_read: 48, listed: 3, as_of: null, state: 'ready', reason: null },
  ],
  counts: {
    universe: 3836, read: 3791, no_bars: 0, stale: 27, suspect: 18, short_200: 87, listed: 6, wilder: 4, connors: 2,
    both: 1, thin: 3, liquid: 2, hidden_etfs: 24, etfs_shown: 1, unread_unnamed: 0,
  },
  headline: "\u{1F534} Outside Gajjala's playbook — display only. Nothing here has measured an edge.",
  lines: LINES,
  rows: [
    row('HIMS', { cohorts: ['long_term', 'scan'], lt_lists: ['quiet_strong', 'pankaj'], rsi14: 28.4, liquid: true }),
    row('XNCR', { cohorts: ['explosive', 'scan'], rsi14: 22.1, rsi2: 4.2, tags: ['wilder', 'connors'], liquid: false,
      avg_dollar_vol: 3_100_000 }),
    row('SOXL', { cohorts: ['added', 'scan'], pinned: true, is_etf: true, rsi14: 37.22, rsi2: 14.89, tags: [],
      liquid: true, avg_dollar_vol: 1.9e9 }),
    row('AAA', { rsi14: 12.0, liquid: null, avg_dollar_vol: null, stage: null }),
    row('BBB', { rsi14: 18.0, liquid: false, avg_dollar_vol: 900_000 }),
    row('CCC', { rsi14: null, rsi2: 6.5, tags: ['connors'], above_200: true, pct_vs_200: 4.2, liquid: true }),
  ],
  unread: [
    { symbol: 'NLST', cohorts: ['explosive', 'scan'], state: 'stale', reason: 'last bar 2026-12-07' },
    { symbol: 'TGL', cohorts: ['explosive'], state: 'stale', reason: 'last bar 2026-12-04' },
    { symbol: 'CTVA', cohorts: ['scan'], state: 'suspect', reason: '77.65 → 12.57 on 2026-10-01 (0.16× in one session)' },
  ],
  display_only: true,
};

type Answer = { ok: boolean; status?: number; body?: unknown };
function stub(answer: (url: string) => Answer) {
  const f = vi.fn(async (u: RequestInfo | URL, _init?: RequestInit) => {
    const a = answer(String(u));
    return { ok: a.ok, status: a.status ?? (a.ok ? 200 : 500), json: async () => JSON.parse(JSON.stringify(a.body ?? {})) } as unknown as Response;
  });
  vi.stubGlobal('fetch', f);
  return f;
}
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));

async function mount() {
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=oversold']}><OversoldTab /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.os-board:not([data-state="loading"])')).not.toBeNull());
  return r;
}
const order = (c: HTMLElement) => Array.from(c.querySelectorAll('tbody tr')).map((tr) => tr.getAttribute('data-testid')!.slice(7));
const outsideFold = (c: HTMLElement): string => {
  const copy = c.cloneNode(true) as HTMLElement;
  copy.querySelectorAll('details').forEach((d) => d.remove());
  return copy.textContent || '';
};
/* tsc-safe source read (the GajjalaBoard.legend.test precedent): no node types in the app tsconfig. */
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); try { localStorage.clear(); } catch { /* none */ } });

describe('🪫 Oversold — the table', () => {
  it('asks ONE GET on the oversold path with etfs=0 (credentials, no-store) and draws the rows in the served order', async () => {
    const f = stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    expect(f).toHaveBeenCalledTimes(1);
    expect(String(f.mock.calls[0][0])).toContain(`${OVERSOLD_PATH}?etfs=0`);
    expect(f.mock.calls[0][1]).toMatchObject({ credentials: 'include', cache: 'no-store' });
    expect(order(r.container)).toEqual(['HIMS', 'XNCR', 'SOXL', 'AAA', 'BBB', 'CCC']);
    expect(r.container.querySelectorAll('[aria-sort="ascending"], [aria-sort="descending"]')).toHaveLength(0);
  });

  it('cohort chips: All + one per SERVED cohort, labels from TAB_META; a chip filters by cohort', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    expect(r.getByTestId('os-chip-cohort-long_term').textContent).toBe(TAB_META.long_term.label);
    expect(r.getByTestId('os-chip-cohort-explosive').textContent).toBe(TAB_META.growth.label);
    fireEvent.click(r.getByTestId('os-chip-cohort-explosive'));
    expect(order(r.container)).toEqual(['XNCR']);
    fireEvent.click(r.getByTestId('os-chip-cohort-long_term'));
    expect(order(r.container)).toEqual(['HIMS']);
    fireEvent.click(r.getByTestId('os-chip-cohort-added'));
    expect(order(r.container)).toEqual(['SOXL']);
    fireEvent.click(r.getByTestId('os-chip-cohort-all'));
    expect(order(r.container)).toHaveLength(6);
  });

  it('rule chips: Any + one per served rules[].chip; a chip filters by the served tag', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    expect(r.getByTestId('os-chip-rule-wilder').textContent).toBe('RSI-14 < 30');
    expect(r.getByTestId('os-chip-rule-connors').textContent).toBe('RSI-2 < 10 · above 200-day');
    fireEvent.click(r.getByTestId('os-chip-rule-connors'));
    expect(order(r.container)).toEqual(['XNCR', 'CCC']);
    fireEvent.click(r.getByTestId('os-chip-rule-wilder'));
    expect(order(r.container)).toEqual(['HIMS', 'XNCR', 'AAA', 'BBB']);   // NEGATIVE: untagged SOXL is not a wilder row
    fireEvent.click(r.getByTestId('os-chip-rule-any'));
    expect(order(r.container)).toHaveLength(6);
  });

  it('"Liquid only" keeps liquid === true; NEGATIVE: a liquid null row and a liquid false row both go; All brings them back', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    fireEvent.click(r.getByTestId('os-chip-liq-liquid'));
    expect(order(r.container)).toEqual(['HIMS', 'SOXL', 'CCC']);
    expect(r.queryByTestId('os-row-AAA')).toBeNull();   // liquid: null
    expect(r.queryByTestId('os-row-BBB')).toBeNull();   // liquid: false
    expect(r.queryByTestId('os-row-XNCR')).toBeNull();  // liquid: false
    expect(r.getByTestId('os-chip-liq-liquid').getAttribute('aria-pressed')).toBe('true');
    fireEvent.click(r.getByTestId('os-chip-liq-all'));
    expect(order(r.container)).toEqual(['HIMS', 'XNCR', 'SOXL', 'AAA', 'BBB', 'CCC']);
  });

  it('the three chip groups combine (AND); a combination with no match says so', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    fireEvent.click(r.getByTestId('os-chip-rule-wilder'));
    fireEvent.click(r.getByTestId('os-chip-liq-liquid'));
    expect(order(r.container)).toEqual(['HIMS']);
    fireEvent.click(r.getByTestId('os-chip-cohort-explosive'));
    expect(order(r.container)).toEqual([]);
    expect(r.queryByTestId('os-empty')).not.toBeNull();
  });

  it('NEGATIVE: a payload without the Long Term cohort draws no 📅 chip', async () => {
    const p = clone(READY);
    p.cohorts = p.cohorts!.filter((c) => c.key !== 'long_term');
    p.rows = p.rows.map((x) => ({ ...x, cohorts: x.cohorts.filter((k) => k !== 'long_term') }));
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    expect(r.queryByTestId('os-chip-cohort-long_term')).toBeNull();
    expect(r.getByTestId('os-chips').textContent).not.toContain(TAB_META.long_term.label);
    expect(r.container.textContent).not.toContain('\u{1F4C5}');
  });

  it('sort cycle: RSI-14 ascending → descending → back to the served order; missing last both ways', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    const th = () => r.getByTestId('os-th-rsi14');
    fireEvent.click(th());
    expect(order(r.container)).toEqual(['AAA', 'BBB', 'XNCR', 'HIMS', 'SOXL', 'CCC']);
    expect(th().textContent).toContain('▲');
    fireEvent.click(th());
    expect(order(r.container)).toEqual(['SOXL', 'HIMS', 'XNCR', 'BBB', 'AAA', 'CCC']);   // null STILL last
    expect(th().textContent).toContain('▼');
    fireEvent.click(th());
    expect(order(r.container)).toEqual(['HIMS', 'XNCR', 'SOXL', 'AAA', 'BBB', 'CCC']);
    expect(th().textContent).not.toMatch(/[▲▼]/);
  });

  it('a non-RSI column starts high → low; $ vol missing stays last both ways', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    fireEvent.click(r.getByTestId('os-th-avg_dollar_vol'));
    expect(order(r.container)[0]).toBe('SOXL');
    expect(order(r.container).at(-1)).toBe('AAA');
    fireEvent.click(r.getByTestId('os-th-avg_dollar_vol'));
    expect(order(r.container)[0]).toBe('BBB');
    expect(order(r.container).at(-1)).toBe('AAA');
  });

  it('the vs-average header is built from the served trend_sma', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    expect(r.getByTestId('os-th-pct_vs_200').textContent).toBe('vs 200-day %');
  });

  it('the ETF toggle refetches with etfs=1; [hide] goes back to etfs=0', async () => {
    const withEtfs = { ...clone(READY), counts: { ...READY.counts, hidden_etfs: 0 },
      rows: [...READY.rows, row('XLE', { is_etf: true })] };
    const f = stub((u) => ({ ok: true, body: u.includes('etfs=1') ? withEtfs : READY }));
    const r = await mount();
    expect(r.getByTestId('os-head').textContent).toContain('24 ETFs hidden');
    expect(r.queryByTestId('os-row-XLE')).toBeNull();
    fireEvent.click(r.getByTestId('os-etf-toggle'));
    await waitFor(() => expect(r.queryByTestId('os-row-XLE')).not.toBeNull());
    expect(String(f.mock.calls.at(-1)![0])).toContain('etfs=1');
    expect(r.getByTestId('os-head').textContent).toContain('ETFs shown');
    fireEvent.click(r.getByTestId('os-etf-toggle'));
    await waitFor(() => expect(r.queryByTestId('os-row-XLE')).toBeNull());
    expect(String(f.mock.calls.at(-1)![0])).toContain('etfs=0');
  });

  it('SOXL: the leveraged badge and ETF mark; untagged pinned row prints "—" in the Rule cell', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    const soxl = r.getByTestId('os-row-SOXL');
    expect(soxl.querySelector('[data-testid="leveraged-badge"]')).not.toBeNull();
    expect(soxl.textContent).toContain('ETF');
    expect(r.getByTestId('os-rule-SOXL').textContent).toBe('—');
    expect(r.getByTestId('os-rsi14-SOXL').textContent).toBe('37.22');
    expect(r.getByTestId('os-row-HIMS').querySelector('[data-testid="leveraged-badge"]')).toBeNull();
  });

  it('rows: served chips in the Rule cell, cohort marks, lt_lists on hover, thin mark on liquid false only', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    expect(r.getByTestId('os-rule-XNCR').textContent).toContain('RSI-14 < 30');
    expect(r.getByTestId('os-rule-XNCR').textContent).toContain('RSI-2 < 10 · above 200-day');
    expect(r.getByTestId('os-list-HIMS').textContent).toContain('\u{1F4C5}');
    expect(r.getByTestId('os-list-HIMS').getAttribute('title')).toBe('quiet_strong, pankaj');
    expect(r.getByTestId('os-list-XNCR').textContent).toContain('\u{1F680}');
    expect(r.queryByTestId('os-thin-XNCR')).not.toBeNull();
    expect(r.queryByTestId('os-thin-HIMS')).toBeNull();
    expect(r.queryByTestId('os-thin-AAA')).toBeNull();   // NEGATIVE: liquid null is not "thin" either
    const a = r.getByTestId('os-row-HIMS').querySelector('a')!;
    expect(a.getAttribute('href')).toMatch(/^\/sepa\/HIMS/);
  });

  for (const [state, note] of [
    ['no_bars', 'no bars'], ['stale', 'last bar 2026-12-04'], ['suspect', '77.65 → 12.57 on 2026-10-01 (0.16× in one session)'],
  ] as const) {
    it(`pinned row with state ${state}: the served note in the Rule cell, every derived number "—"`, async () => {
      const p = clone(READY);
      p.rows = p.rows.map((x) => (x.symbol === 'SOXL'
        ? { ...x, state, note, tags: [], rsi14: 55.5, rsi2: 7.7, pct_vs_200: 3.3, chg_pct: 1.1, avg_dollar_vol: 1e9, liquid: false }
        : x));
      stub(() => ({ ok: true, body: p }));
      const r = await mount();
      expect(r.getByTestId('os-rule-SOXL').textContent).toBe(note);
      for (const id of ['os-rsi14-SOXL', 'os-rsi2-SOXL', 'os-vs200-SOXL', 'os-chg-SOXL', 'os-dvol-SOXL']) {
        expect(r.getByTestId(id).textContent).toBe('—');
      }
      expect(r.queryByTestId('os-thin-SOXL')).toBeNull();
      expect(r.getByTestId('os-row-SOXL').textContent).not.toContain('55.5');
    });
  }
});

describe('🪫 Oversold — the fold and the count line', () => {
  it('headline visible; <details> closed by default; every lines.* string inside it and none outside', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    const d = r.getByTestId('os-note') as HTMLDetailsElement;
    expect(d.tagName).toBe('DETAILS');
    expect(d.open).toBe(false);
    expect(d.querySelector('summary')!.textContent).toContain(READY.headline!);
    const all = osLineStrings(READY.lines);
    expect(all).toHaveLength(11);
    const inside = d.textContent || '';
    const outside = outsideFold(r.container);
    for (const s of all) {
      expect(inside).toContain(s);
      expect(outside).not.toContain(s);
    }
    const links = Array.from(d.querySelectorAll('a')).map((a) => a.getAttribute('href'));
    expect(links).toEqual(['https://example.org/rsi', 'https://example.org/rsi2']);
  });

  it('the unread names sit inside the fold, grouped by state, each with its served reason; no "+N more" when 0', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    const d = r.getByTestId('os-note');
    const stale = r.getByTestId('os-unread-stale');
    const suspect = r.getByTestId('os-unread-suspect');
    expect(d.contains(stale)).toBe(true);
    expect(d.contains(suspect)).toBe(true);
    expect(r.getByTestId('os-unread-stale-NLST').textContent).toContain('last bar 2026-12-07');
    expect(r.getByTestId('os-unread-stale-TGL').textContent).toContain('last bar 2026-12-04');
    expect(suspect.textContent).toContain('CTVA');
    expect(suspect.textContent).toContain('77.65 → 12.57');
    expect(stale.textContent).not.toContain('CTVA');
    expect(r.queryByTestId('os-unread-no_bars')).toBeNull();
    expect(r.queryByTestId('os-unread-more')).toBeNull();
    expect(outsideFold(r.container)).not.toContain('NLST');
  });

  it('"+N more" when counts.unread_unnamed > 0', async () => {
    const p = clone(READY);
    p.counts = { ...p.counts, unread_unnamed: 7 };
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    expect(r.getByTestId('os-unread-more').textContent).toBe('+7 more');
    expect(r.getByTestId('os-note').contains(r.getByTestId('os-unread-more'))).toBe(true);
  });

  it('count line: listed · served thin · closes through MM-DD · N not read · ETFs hidden; NEGATIVE: no scan stamp', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    const head = r.getByTestId('os-head').textContent!;
    expect(head).toContain('6 names');
    expect(head).toContain('3 thin');
    expect(head).toContain('closes through 12-08');
    expect(head).toContain('45 not read');
    expect(head).toContain('24 ETFs hidden');
    expect(r.queryByTestId('os-scan-stamp')).toBeNull();
    expect(head).not.toContain('scan ');
    expect(r.getByTestId('os-note').contains(r.getByTestId('os-head'))).toBe(false);
  });

  it('the scan stamp shows ONLY when scan_ahead is true (time in ET)', async () => {
    const p = { ...clone(READY), scan_ahead: true, scan_as_of: '2026-12-09T10:31:00-05:00', scan_session: '2026-12-09' };
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    expect(r.getByTestId('os-scan-stamp').textContent).toBe(' · scan 12-09 10:31');
  });

  it('NEGATIVE: "not read" is absent when no_bars + stale + suspect is 0', async () => {
    const p = clone(READY);
    p.counts = { ...p.counts, no_bars: 0, stale: 0, suspect: 0 };
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    expect(r.queryByTestId('os-not-read')).toBeNull();
    expect(r.getByTestId('os-head').textContent).not.toContain('not read');
  });

  it('stale_scan: a notice OUTSIDE the fold, rows still drawn; NEGATIVE: no notice when false', async () => {
    stub(() => ({ ok: true, body: { ...clone(READY), stale_scan: true } }));
    const r = await mount();
    const n = r.getByTestId('os-stale-scan');
    expect(r.getByTestId('os-note').contains(n)).toBe(false);
    expect(order(r.container)).toHaveLength(6);
    cleanup();
    stub(() => ({ ok: true, body: READY }));
    const r2 = await mount();
    expect(r2.queryByTestId('os-stale-scan')).toBeNull();
  });
});

describe('🪫 Oversold — states and polling', () => {
  it('warming → re-GET after the served retry_sec; stops after OS_WARM_TRIES re-GETs', async () => {
    vi.useFakeTimers();
    const f = stub(() => ({ ok: true, body: { status: 'warming', retry_sec: 5, rows: [] } }));
    const r = render(<MemoryRouter><OversoldTab /></MemoryRouter>);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(f).toHaveBeenCalledTimes(1);
    expect(r.container.querySelector('.os-board')!.getAttribute('data-state')).toBe('warming');
    await act(async () => { await vi.advanceTimersByTimeAsync(4_900); });
    expect(f).toHaveBeenCalledTimes(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(200); });
    expect(f).toHaveBeenCalledTimes(2);
    for (let i = 0; i < OS_WARM_TRIES + 5; i += 1) {
      await act(async () => { await vi.advanceTimersByTimeAsync(5_000); });
    }
    expect(f).toHaveBeenCalledTimes(1 + OS_WARM_TRIES);
    expect(r.getByTestId('os-warming').textContent).toContain('Still building');
  });

  it('warming then ready: the table draws and polling stops', async () => {
    vi.useFakeTimers();
    let n = 0;
    const f = stub(() => { n += 1; return { ok: true, body: n === 1 ? { status: 'warming', retry_sec: 3, rows: [] } : READY }; });
    const r = render(<MemoryRouter><OversoldTab /></MemoryRouter>);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    await act(async () => { await vi.advanceTimersByTimeAsync(3_000); });
    expect(f).toHaveBeenCalledTimes(2);
    expect(r.container.querySelector('.os-board')!.getAttribute('data-state')).toBe('ready');
    await act(async () => { await vi.advanceTimersByTimeAsync(120_000); });
    expect(f).toHaveBeenCalledTimes(2);
  });

  it('ready → timers advance, still ONE GET', async () => {
    vi.useFakeTimers();
    const f = stub(() => ({ ok: true, body: READY }));
    render(<MemoryRouter><OversoldTab /></MemoryRouter>);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    await act(async () => { await vi.advanceTimersByTimeAsync(600_000); });
    expect(f).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE: warming without a usable retry_sec → no re-GET', async () => {
    vi.useFakeTimers();
    const f = stub(() => ({ ok: true, body: { status: 'warming', rows: [] } }));
    render(<MemoryRouter><OversoldTab /></MemoryRouter>);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    await act(async () => { await vi.advanceTimersByTimeAsync(120_000); });
    expect(f).toHaveBeenCalledTimes(1);
  });

  it('error status → the served reason, no table', async () => {
    stub(() => ({ ok: true, body: { status: 'error', reason: 'RuntimeError: no frames', rows: [] } }));
    const r = await mount();
    expect(r.container.querySelector('.os-board')!.getAttribute('data-state')).toBe('error');
    expect(r.getByTestId('os-error').textContent).toContain('RuntimeError: no frames');
    expect(r.container.querySelector('table')).toBeNull();
  });

  it('HTTP failure / junk body / rejected fetch → the error line, no table', async () => {
    stub(() => ({ ok: false, status: 500 }));
    let r = await mount();
    expect(r.container.querySelector('.os-board')!.getAttribute('data-state')).toBe('error');
    expect(r.container.querySelector('table')).toBeNull();
    cleanup();
    stub(() => ({ ok: true, body: { rows: [] } }));
    r = await mount();
    expect(r.container.querySelector('.os-board')!.getAttribute('data-state')).toBe('error');
    cleanup();
    vi.stubGlobal('fetch', vi.fn(async () => { throw new Error('net'); }));
    r = await mount();
    expect(r.container.querySelector('.os-board')!.getAttribute('data-state')).toBe('error');
  });
});

describe('🪫 Oversold — NEGATIVES', () => {
  it('a null RSI prints "—", never "0"', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    expect(r.getByTestId('os-rsi14-CCC').textContent).toBe('—');
    expect(r.getByTestId('os-rsi14-CCC').textContent).not.toMatch(/0/);
    expect(r.getByTestId('os-rsi2-CCC').textContent).toBe('6.50');
  });

  it('no NaN / undefined / Infinity in the DOM, even on junk numbers', async () => {
    const p = clone(READY) as any;
    p.rows = [row('JNK', { rsi14: NaN as any, rsi2: Infinity as any, pct_vs_200: undefined as any, chg_pct: NaN as any,
      close: Infinity as any, avg_dollar_vol: NaN as any, stage: NaN as any, as_of: undefined as any, cohorts: undefined as any,
      tags: undefined as any })];
    p.counts = { listed: NaN, thin: undefined, hidden_etfs: Infinity };
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => p }) as unknown as Response));
    const r = await mount();
    const text = r.container.textContent || '';
    expect(text).not.toMatch(/NaN|undefined|Infinity/);
    expect(r.getByTestId('os-row-JNK').textContent).toContain('—');
  });

  it('no banned word in the DOM; no button or link whose text says enter / buy', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    expect(r.container.textContent || '').not.toMatch(BANNED_RE);
    const controls = Array.from(r.container.querySelectorAll('button, a')).map((e) => e.textContent || '');
    expect(controls.length).toBeGreaterThan(5);
    for (const t of controls) expect(t).not.toMatch(/enter|buy/i);
    expect(r.container.querySelector('.cm-tile, .cm-grid, .cm-rules, .cm-enterable-bar')).toBeNull();
  });

  it('the component source: header phrases present; no e-mail address, no banned word, no house chips', async () => {
    const src = await readSource('src/components/OversoldTab.tsx');
    expect(src).toContain('No house chips on this tab');
    expect(src).toContain('the RSI sort orders this table');
    expect(src).not.toMatch(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/);
    expect(src).not.toMatch(BANNED_RE);
    expect(src).not.toMatch(/\b(30|10|200)\b/);   // the rule numbers are served, never typed
  });
});

describe('🪫 Oversold — pure helpers', () => {
  const rows = [
    row('ZZ', { rsi14: 20 }), row('AA', { rsi14: 20 }), row('NN', { rsi14: null }), row('MM', { rsi14: 9 }),
    row('PP', { rsi14: 3, state: 'stale', note: 'last bar 2026-12-04' }),
  ];
  it('osSortRows: null = served order; nulls (and unread rows on derived keys) last both ways; ties A→Z; input untouched', () => {
    const before = JSON.stringify(rows);
    expect(osSortRows(rows, null).map((r) => r.symbol)).toEqual(['ZZ', 'AA', 'NN', 'MM', 'PP']);
    expect(osSortRows(rows, { key: 'rsi14', dir: 'asc' }).map((r) => r.symbol)).toEqual(['MM', 'AA', 'ZZ', 'NN', 'PP']);
    expect(osSortRows(rows, { key: 'rsi14', dir: 'desc' }).map((r) => r.symbol)).toEqual(['AA', 'ZZ', 'MM', 'NN', 'PP']);
    expect(JSON.stringify(rows)).toBe(before);
  });
  it('osNextSort: RSI and symbol start ascending, others descending; 2nd tap flips; 3rd returns null', () => {
    expect(osNextSort(null, 'rsi14')).toEqual({ key: 'rsi14', dir: 'asc' });
    expect(osNextSort({ key: 'rsi14', dir: 'asc' }, 'rsi14')).toEqual({ key: 'rsi14', dir: 'desc' });
    expect(osNextSort({ key: 'rsi14', dir: 'desc' }, 'rsi14')).toBeNull();
    expect(osNextSort(null, 'rsi2')).toEqual({ key: 'rsi2', dir: 'asc' });
    expect(osNextSort(null, 'symbol')).toEqual({ key: 'symbol', dir: 'asc' });
    expect(osNextSort({ key: 'rsi14', dir: 'desc' }, 'chg_pct')).toEqual({ key: 'chg_pct', dir: 'desc' });
    expect(osNextSort({ key: 'chg_pct', dir: 'desc' }, 'chg_pct')).toEqual({ key: 'chg_pct', dir: 'asc' });
    expect(osNextSort({ key: 'chg_pct', dir: 'asc' }, 'chg_pct')).toBeNull();
  });
  it('osFilterRows: default keeps all; Liquid only drops null and false; NEGATIVE: missing cohorts / tags never match', () => {
    const rs = [row('T', { liquid: true }), row('F', { liquid: false }), row('N', { liquid: null }),
      row('X', { cohorts: undefined as any, tags: undefined as any })];
    expect(osFilterRows(rs, OS_DEFAULT_FILTER)).toHaveLength(4);
    expect(osFilterRows(rs, { ...OS_DEFAULT_FILTER, liquidOnly: true }).map((r) => r.symbol)).toEqual(['T', 'X']);
    expect(osFilterRows(rs, { ...OS_DEFAULT_FILTER, cohort: 'scan' }).map((r) => r.symbol)).toEqual(['T', 'F', 'N']);
    expect(osFilterRows(rs, { ...OS_DEFAULT_FILTER, rule: 'wilder' }).map((r) => r.symbol)).toEqual(['T', 'F', 'N']);
  });
  it('osLineStrings: every string in order; unknown keys after; NEGATIVE: junk ignored', () => {
    expect(osLineStrings({ data: ['d'], playbook: 'p', extra: 'x', measured: ['m', 3, null] })).toEqual(['p', 'm', 'd', 'x']);
    expect(osLineStrings(null)).toEqual([]);
    expect(osLineStrings('str')).toEqual([]);
  });
  it('osMonthDay / osScanStamp; NEGATIVE: junk → null', () => {
    expect(osMonthDay('2026-12-08')).toBe('12-08');
    expect(osMonthDay('2026-12-08T16:32:00-05:00')).toBe('12-08');
    expect(osScanStamp('2026-12-08T16:32:00-05:00')).toBe('12-08 16:32');
    expect(osScanStamp('2026-12-08T21:32:00Z')).toBe('12-08 16:32');
    for (const v of [null, undefined, '', 'junk', 5]) {
      expect(osMonthDay(v)).toBeNull();
      expect(osScanStamp(v)).toBeNull();
    }
  });
});
