/* 📏 High ADR tab (2026-12-07). Ajay: "Can you create me a tab with high ADR next to Gajjala and gajjala watch.." ·
 * "Sort by highest ADR" · "Ignore the board cards". The component with fetch stubbed: served order (ADR desc), header
 * taps re-sort and flip, missing values last both ways, the ETF toggle refetches ?etfs=1, no_scan / error states, the
 * strong ADR tone from the SERVED momentum_min. NEGATIVES throughout (no NaN, no "bounce", no tiles). */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import HighAdrTab, { HIGH_ADR_PATH, haDollars, haNextSort, haSortRows, type HaRow } from './HighAdrTab';

const row = (symbol: string, adr: number | null, extra: Partial<HaRow> = {}): HaRow => ({
  symbol, name: `${symbol} Inc`, last_close: 10, day_change_pct: 1.5, adr_pct: adr, liquid: true,
  avg_dollar_vol: 24_000_000, stage: 2, rs_rank: 90, sector: 'Tech', industry: 'Semis', is_etf: false, ...extra,
});

const READY = {
  status: 'ready', as_of: '2026-12-07T16:31:17-05:00', scan_rows: 2100, rated: 2098, min_adr: 4.0, momentum_min: 6.0,
  hidden_etfs: 3, count: 4,
  rows: [
    row('NLST', 10.95, { liquid: false, avg_dollar_vol: 10_776_560, stage: 3, rs_rank: null, day_change_pct: 5.41 }),
    row('AAA', 6.0, { day_change_pct: -2.1 }),
    row('BBB', 5.2, { last_close: null, avg_dollar_vol: null }),
    row('CCC', 4.0, { stage: null, rs_rank: 55 }),
  ],
  note: 'MEASURED 2026-12-07 — no edge. Display only. Not advice.',
};
const WITH_ETFS = { ...READY, hidden_etfs: 0, count: 5, rows: [READY.rows[0], row('SOXL', 9.0, { is_etf: true }), ...READY.rows.slice(1)] };

type Answer = { ok: boolean; status?: number; body?: unknown };
function stub(answer: (url: string) => Answer) {
  const f = vi.fn(async (u: RequestInfo | URL) => {
    const a = answer(String(u));
    return { ok: a.ok, status: a.status ?? (a.ok ? 200 : 500), json: async () => JSON.parse(JSON.stringify(a.body ?? {})) } as unknown as Response;
  });
  vi.stubGlobal('fetch', f);
  return f;
}

async function mount() {
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=high_adr']}><HighAdrTab /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.ha-board:not([data-state="loading"])')).not.toBeNull());
  return r;
}
const order = (c: HTMLElement) => Array.from(c.querySelectorAll('tbody tr')).map((tr) => tr.getAttribute('data-testid')!.slice(7));

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('📏 High ADR — the table', () => {
  it('asks ONE GET on the high-adr path with etfs=0, renders rows in the served order (ADR desc)', async () => {
    const f = stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    expect(f).toHaveBeenCalledTimes(1);
    expect(String(f.mock.calls[0][0])).toContain(`${HIGH_ADR_PATH}?etfs=0`);
    expect(order(r.container)).toEqual(['NLST', 'AAA', 'BBB', 'CCC']);
    expect(r.container.querySelector('[data-testid="ha-th-adr_pct"]')!.textContent).toContain('▼');
  });

  it('header: count · served ADR floor · scan time in ET · hidden ETFs; the served note under it', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    const head = r.getByTestId('ha-head').textContent!;
    expect(head).toContain('4 names');
    expect(head).toContain('ADR ≥ 4%');
    expect(head).toContain('scan as of Dec 7, 4:31 PM ET');
    expect(head).toContain('3 ETFs hidden');
    expect(r.getByTestId('ha-note').textContent).toBe(READY.note);
  });

  it('ADR ≥ served momentum_min gets the strong tone; 4–6 does not', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    expect(r.getByTestId('ha-adr-NLST').className).toContain('ha-adr-strong');
    expect(r.getByTestId('ha-adr-AAA').className).toContain('ha-adr-strong');   // exactly 6.0
    expect(r.getByTestId('ha-adr-BBB').className).not.toContain('ha-adr-strong');
    expect(r.getByTestId('ha-adr-CCC').className).not.toContain('ha-adr-strong');
  });

  it('liquid column: "$24M", "$11M" + red thin on liquid=false; NEGATIVE: no thin on a liquid row', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    expect(r.getByTestId('ha-row-AAA').textContent).toContain('$24M');
    expect(r.getByTestId('ha-row-NLST').textContent).toContain('$11M');
    expect(r.queryByTestId('ha-thin-NLST')).not.toBeNull();
    expect(r.queryByTestId('ha-thin-AAA')).toBeNull();
  });

  it('a header tap re-sorts; the second tap flips; missing values stay last both ways', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    fireEvent.click(r.getByTestId('ha-th-rs_rank'));
    expect(order(r.container)).toEqual(['AAA', 'BBB', 'CCC', 'NLST']);   // 90,90,55 desc (ties A→Z), null last
    fireEvent.click(r.getByTestId('ha-th-rs_rank'));
    expect(order(r.container)).toEqual(['CCC', 'AAA', 'BBB', 'NLST']);   // asc, null STILL last
    fireEvent.click(r.getByTestId('ha-th-adr_pct'));
    expect(order(r.container)).toEqual(['NLST', 'AAA', 'BBB', 'CCC']);
    fireEvent.click(r.getByTestId('ha-th-adr_pct'));
    expect(order(r.container)).toEqual(['CCC', 'BBB', 'AAA', 'NLST']);
    fireEvent.click(r.getByTestId('ha-th-symbol'));
    expect(order(r.container)).toEqual(['AAA', 'BBB', 'CCC', 'NLST']);
    fireEvent.click(r.getByTestId('ha-th-last_close'));
    expect(order(r.container).at(-1)).toBe('BBB');
    fireEvent.click(r.getByTestId('ha-th-last_close'));
    expect(order(r.container).at(-1)).toBe('BBB');
  });

  it('the ETF toggle refetches with etfs=1 and shows the ETF rows; [hide] goes back to etfs=0', async () => {
    const f = stub((u) => ({ ok: true, body: u.includes('etfs=1') ? WITH_ETFS : READY }));
    const r = await mount();
    expect(r.queryByTestId('ha-row-SOXL')).toBeNull();
    fireEvent.click(r.getByTestId('ha-etf-toggle'));
    await waitFor(() => expect(r.queryByTestId('ha-row-SOXL')).not.toBeNull());
    expect(String(f.mock.calls.at(-1)![0])).toContain('etfs=1');
    expect(r.getByTestId('ha-head').textContent).toContain('ETFs shown');
    fireEvent.click(r.getByTestId('ha-etf-toggle'));
    await waitFor(() => expect(r.queryByTestId('ha-row-SOXL')).toBeNull());
    expect(String(f.mock.calls.at(-1)![0])).toContain('etfs=0');
  });

  it('NEGATIVE: no ETF toggle when none are hidden', async () => {
    stub(() => ({ ok: true, body: { ...READY, hidden_etfs: 0 } }));
    const r = await mount();
    expect(r.queryByTestId('ha-etf-toggle')).toBeNull();
    expect(r.getByTestId('ha-head').textContent).not.toContain('ETF');
  });

  it('no_scan → the no-scan line, no table', async () => {
    stub(() => ({ ok: true, body: { ...READY, status: 'no_scan', rows: [], count: 0, as_of: null } }));
    const r = await mount();
    expect(r.container.querySelector('.ha-board')!.getAttribute('data-state')).toBe('no_scan');
    expect(r.container.querySelector('table')).toBeNull();
  });

  it('error: a non-200 → the error line, no table', async () => {
    stub(() => ({ ok: false, status: 500 }));
    const r = await mount();
    expect(r.container.querySelector('.ha-board')!.getAttribute('data-state')).toBe('error');
    expect(r.container.querySelector('table')).toBeNull();
  });

  it('error: a junk body (no status) → the error line', async () => {
    stub(() => ({ ok: true, body: { rows: [] } }));
    const r = await mount();
    expect(r.container.querySelector('.ha-board')!.getAttribute('data-state')).toBe('error');
  });

  it('error: fetch rejects → the error line', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new Error('net'); }));
    const r = await mount();
    expect(r.container.querySelector('.ha-board')!.getAttribute('data-state')).toBe('error');
  });

  it('NEGATIVE: never shows NaN / undefined / Infinity / "bounce", even on junk numbers; no tiles', async () => {
    const junk = { ...READY, rows: [row('JNK', 7, { last_close: NaN as unknown as number, day_change_pct: Infinity as unknown as number,
      avg_dollar_vol: NaN as unknown as number, stage: NaN as unknown as number, rs_rank: undefined as unknown as number })] };
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => junk }) as unknown as Response));
    const r = await mount();
    const text = r.container.textContent || '';
    expect(text).not.toMatch(/NaN|undefined|Infinity/);
    expect(text).not.toMatch(new RegExp('b' + 'ounce', 'i'));
    expect(r.getByTestId('ha-row-JNK').textContent).toContain('—');
    expect(r.container.querySelector('.cm-tile, .cm-grid')).toBeNull();
  });

  it('the symbol is a ticker link to /sepa/<SYM> with the name on hover', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    const a = r.getByTestId('ha-row-NLST').querySelector('a')!;
    expect(a.getAttribute('href')).toMatch(/^\/sepa\/NLST/);
    expect(a.getAttribute('title')).toBe('NLST Inc');
  });
});

describe('📏 High ADR — pure helpers', () => {
  it('haSortRows: nulls last both ways, ties A→Z, input untouched', () => {
    const rows = [row('ZZ', 5), row('AA', 5), row('NN', null), row('MM', 9)];
    const before = JSON.stringify(rows);
    expect(haSortRows(rows, { key: 'adr_pct', dir: 'desc' }).map((r) => r.symbol)).toEqual(['MM', 'AA', 'ZZ', 'NN']);
    expect(haSortRows(rows, { key: 'adr_pct', dir: 'asc' }).map((r) => r.symbol)).toEqual(['AA', 'ZZ', 'MM', 'NN']);
    expect(JSON.stringify(rows)).toBe(before);
  });
  it('haNextSort: same header flips, a new header starts desc (symbol A→Z)', () => {
    expect(haNextSort({ key: 'adr_pct', dir: 'desc' }, 'adr_pct')).toEqual({ key: 'adr_pct', dir: 'asc' });
    expect(haNextSort({ key: 'adr_pct', dir: 'asc' }, 'adr_pct')).toEqual({ key: 'adr_pct', dir: 'desc' });
    expect(haNextSort({ key: 'adr_pct', dir: 'asc' }, 'rs_rank')).toEqual({ key: 'rs_rank', dir: 'desc' });
    expect(haNextSort({ key: 'adr_pct', dir: 'desc' }, 'symbol')).toEqual({ key: 'symbol', dir: 'asc' });
  });
  it('haDollars: $B / $M / $K; NEGATIVE: missing, NaN, negative → —', () => {
    expect(haDollars(1.25e9)).toBe('$1.3B');
    expect(haDollars(24_000_000)).toBe('$24M');
    expect(haDollars(10_776_560)).toBe('$11M');
    expect(haDollars(4_560_000)).toBe('$4.6M');
    expect(haDollars(480_000)).toBe('$480K');
    for (const v of [null, undefined, NaN, Infinity, -5, '24']) expect(haDollars(v)).toBe('—');
  });
});

