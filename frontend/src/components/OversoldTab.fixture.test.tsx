/* 🪫 Oversold — the SERVED payload through the real component (2026-12-09, oversold spec §4.5 main-session).
 * Ajay 2026-12-09: "can you create me an over sold tab based on RSI …" · "Just display only and also add SOXL in to that
 * list" · "Whole scan universe".
 *
 * Reads the payload the backend pins `view()` against (backend/tests/fixtures/oversold_served_2026_12_09.json, written
 * by backend/tests/test_oversold_tab_2026_12_09.py) and renders <OversoldTab /> off it with fetch stubbed. OversoldTab.test
 * pins the component on inline payloads; THIS file pins that the BACKEND's keys are the keys the component reads: every
 * served row in the served order, every served number, rule chip, note, line, source link, unread name and count reaches
 * the DOM — both sides agree on the shape. No skip: a missing fixture FAILS.
 * NEGATIVES: the pinned row the backend could not read prints its served note and "—" for every derived number (never a
 * stale RSI); no thin mark on a liquid true / null row; no scan stamp when scan_ahead is false; no "ETFs hidden" when the
 * served count is 0; no NaN / undefined / null / Infinity; no banned word; no enter / buy control; a row that drifts off
 * the served shape (the tags key renamed) loses its rule chips — the drift is visible here, not silent. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import OversoldTab, { OVERSOLD_PATH, osLineStrings, osMonthDay, type OsPayload, type OsRow } from './OversoldTab';
import { TAB_META } from '../lib/chartMaps';

const NODE = { fs: 'node:fs', path: 'node:path', url: 'node:url' };

async function loadFixture(): Promise<OsPayload & Record<string, any>> {
  const fs = await import(/* @vite-ignore */ NODE.fs);
  const path = await import(/* @vite-ignore */ NODE.path);
  const url = await import(/* @vite-ignore */ NODE.url);
  const here = path.dirname(url.fileURLToPath(import.meta.url));
  const file: string = path.resolve(here, '../../../backend/tests/fixtures/oversold_served_2026_12_09.json');
  if (!fs.existsSync(file)) throw new Error(`oversold served fixture not found: ${file}`);
  return JSON.parse(fs.readFileSync(file, 'utf8'));
}

const BANNED = [
  'b' + 'ounce', 'fake', 'rebound', 'will reverse', 'poised', 'expected to', 'likely to', 'potential to', "won't drop", 'predict',
];
const BANNED_RE = new RegExp(BANNED.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|'), 'i');

/* The keys the component reads off the payload and off every row — the FE half of the shape contract. */
const PAYLOAD_KEYS = ['status', 'expected_as_of', 'scan_ahead', 'scan_as_of', 'stale_scan', 'rules', 'cohorts', 'counts',
  'headline', 'lines', 'rows', 'unread'];
const ROW_KEYS = ['symbol', 'name', 'cohorts', 'is_etf', 'state', 'close', 'as_of', 'rsi14', 'rsi2', 'pct_vs_200', 'chg_pct',
  'tags', 'liquid', 'avg_dollar_vol', 'stage', 'scan_note'];
const COUNT_KEYS = ['no_bars', 'stale', 'suspect', 'listed', 'thin', 'hidden_etfs', 'unread_unnamed'];

function stub(body: unknown) {
  const f = vi.fn(async (_u: RequestInfo | URL, _init?: RequestInit) =>
    ({ ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(body)) }) as unknown as Response);
  vi.stubGlobal('fetch', f);
  return f;
}
async function mount(body: unknown) {
  const f = stub(body);
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=oversold']}><OversoldTab /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.os-board:not([data-state="loading"])')).not.toBeNull());
  return { r, f };
}
const order = (c: HTMLElement) => Array.from(c.querySelectorAll('tbody tr')).map((tr) => tr.getAttribute('data-testid')!.slice(7));
const outsideFold = (c: HTMLElement): string => {
  const copy = c.cloneNode(true) as HTMLElement;
  copy.querySelectorAll('details').forEach((d) => d.remove());
  return copy.textContent || '';
};
const fix2 = (v: number | null) => (typeof v === 'number' ? v.toFixed(2) : '—');
const pct = (v: number | null) => (typeof v === 'number' ? `${v > 0 ? '+' : ''}${v.toFixed(2)}%` : '—');

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('🪫 Oversold × the served fixture — both sides agree on the shape', () => {
  it('the fixture carries every key the component reads (payload, rows, counts) and is a ready oversold payload', async () => {
    const p = await loadFixture();
    for (const k of PAYLOAD_KEYS) expect(p, `payload key ${k}`).toHaveProperty(k);
    for (const k of COUNT_KEYS) expect(p.counts, `counts key ${k}`).toHaveProperty(k);
    expect(p.rows.length).toBeGreaterThan(0);
    for (const row of p.rows) for (const k of ROW_KEYS) expect(row, `${row.symbol} key ${k}`).toHaveProperty(k);
    expect(p.status).toBe('ready');
    expect(p.tab).toBe('oversold');
    expect(p.label).toBe(TAB_META.oversold.label);
    expect(p.display_only).toBe(true);
  });

  it('ONE GET on the oversold path; every served row drawn once, in the served order', async () => {
    const p = await loadFixture();
    const { r, f } = await mount(p);
    expect(f).toHaveBeenCalledTimes(1);
    expect(String(f.mock.calls[0][0])).toContain(`${OVERSOLD_PATH}?etfs=0`);
    expect(order(r.container)).toEqual(p.rows.map((x) => x.symbol));
  });

  it('a read row prints its served RSI-14 / RSI-2 / vs-average / day % and the served rule chip for each served tag', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const chipOf = new Map((p.rules || []).map((x) => [x.key, x.chip]));
    const ok = p.rows.filter((x) => x.state === 'ok');
    expect(ok.length).toBeGreaterThan(0);
    for (const row of ok) {
      const s = row.symbol;
      expect(r.getByTestId(`os-rsi14-${s}`).textContent).toBe(fix2(row.rsi14));
      expect(r.getByTestId(`os-rsi2-${s}`).textContent).toBe(fix2(row.rsi2));
      expect(r.getByTestId(`os-vs200-${s}`).textContent).toBe(pct(row.pct_vs_200));
      expect(r.getByTestId(`os-chg-${s}`).textContent).toBe(pct(row.chg_pct));
      const cell = r.getByTestId(`os-rule-${s}`).textContent || '';
      for (const t of row.tags) expect(cell).toContain(chipOf.get(t)!);
      if (!row.tags.length) expect(cell).toBe('—');
    }
    // every served rule tag is used by at least one fixture row, so both chips are exercised
    for (const k of chipOf.keys()) expect(ok.some((x) => x.tags.includes(k)), `a row tagged ${k}`).toBe(true);
  });

  it('the vs-average header and the rule chips come from the served rules', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const trend = (p.rules || []).map((x) => x.trend_sma).find((v) => typeof v === 'number');
    expect(r.getByTestId('os-th-pct_vs_200').textContent).toBe(`vs ${trend}-day %`);
    for (const rule of p.rules || []) expect(r.getByTestId(`os-chip-rule-${rule.key}`).textContent).toBe(rule.chip);
    for (const c of p.cohorts || []) expect(r.getByTestId(`os-chip-cohort-${c.key}`)).toBeTruthy();
  });

  it('cohort marks and the Long Term list names on hover come from the served row', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const lt = p.rows.find((x) => x.cohorts.includes('long_term'))!;
    expect(lt).toBeTruthy();
    expect(r.getByTestId(`os-list-${lt.symbol}`).textContent).toContain('\u{1F4C5}');
    expect(r.getByTestId(`os-list-${lt.symbol}`).getAttribute('title')).toBe((lt.lt_lists || []).join(', '));
    const ex = p.rows.find((x) => x.cohorts.includes('explosive'))!;
    expect(r.getByTestId(`os-list-${ex.symbol}`).textContent).toContain('\u{1F680}');
  });

  it('thin mark on a liquid false read row only — NEGATIVE: none on liquid true or on an unread row', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    expect(p.rows.some((x) => x.state === 'ok' && x.liquid === false)).toBe(true);
    for (const row of p.rows) {
      const want = row.state === 'ok' && row.liquid === false;
      expect(r.queryByTestId(`os-thin-${row.symbol}`) !== null, `${row.symbol} thin`).toBe(want);
    }
  });

  it('NEGATIVE: the pinned SOXL row the backend could not read prints the served note and "—" for every derived number', async () => {
    const p = await loadFixture();
    const soxl = p.rows.find((x) => x.symbol === 'SOXL') as OsRow;
    expect(soxl.pinned).toBe(true);
    expect(soxl.state).not.toBe('ok');
    expect(soxl.note).toBeTruthy();
    const { r } = await mount(p);
    expect(r.getByTestId('os-rule-SOXL').textContent).toBe(soxl.note);
    for (const id of ['os-rsi14-SOXL', 'os-rsi2-SOXL', 'os-vs200-SOXL', 'os-chg-SOXL', 'os-dvol-SOXL']) {
      expect(r.getByTestId(id).textContent).toBe('—');
    }
    expect(r.getByTestId('os-row-SOXL').getAttribute('data-state')).toBe(soxl.state);
    expect(r.getByTestId('os-row-SOXL').querySelector('[data-testid="leveraged-badge"]')).not.toBeNull();
  });

  it('the fold: served headline visible, closed, every served line + both source links inside and none outside', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const d = r.getByTestId('os-note') as HTMLDetailsElement;
    expect(d.tagName).toBe('DETAILS');
    expect(d.open).toBe(false);
    expect(d.querySelector('summary')!.textContent).toContain(p.headline!);
    const all = osLineStrings(p.lines);
    expect(all.length).toBeGreaterThan(0);
    const outside = outsideFold(r.container);
    for (const s of all) {
      expect(d.textContent).toContain(s);
      expect(outside).not.toContain(s);
    }
    const links = Array.from(d.querySelectorAll('a')).map((a) => a.getAttribute('href'));
    expect(links).toEqual((p.rules || []).map((x) => x.url));
  });

  it('every served unread name sits inside the fold under its state, with its served reason', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const d = r.getByTestId('os-note');
    expect((p.unread || []).length).toBeGreaterThan(0);
    for (const u of p.unread || []) {
      const li = r.getByTestId(`os-unread-${u.state}-${u.symbol}`);
      expect(d.contains(li)).toBe(true);
      expect(r.getByTestId(`os-unread-${u.state}`).contains(li)).toBe(true);
      expect(li.textContent).toContain(u.reason!);
    }
    if (!p.counts!.unread_unnamed) expect(r.queryByTestId('os-unread-more')).toBeNull();
  });

  it('count line from the served counts; NEGATIVE: no scan stamp (scan_ahead false), no "ETFs hidden" at 0', async () => {
    const p = await loadFixture();
    const c = p.counts!;
    const { r } = await mount(p);
    const head = r.getByTestId('os-head').textContent || '';
    expect(head).toContain(`${c.listed} names`);
    expect(head).toContain(`${c.thin} thin`);
    expect(head).toContain(`closes through ${osMonthDay(p.expected_as_of)}`);
    const notRead = (c.no_bars || 0) + (c.stale || 0) + (c.suspect || 0);
    expect(notRead).toBeGreaterThan(0);
    expect(head).toContain(`${notRead} not read`);
    expect(p.scan_ahead).toBe(false);
    expect(r.queryByTestId('os-scan-stamp')).toBeNull();
    expect(c.hidden_etfs).toBe(0);
    expect(head).not.toContain('ETFs hidden');
    expect(r.getByTestId('os-note').contains(r.getByTestId('os-head'))).toBe(false);
    expect(p.stale_scan).toBe(false);
    expect(r.queryByTestId('os-stale-scan')).toBeNull();
  });

  it('NEGATIVE: no NaN / undefined / null / Infinity, no banned word, no enter / buy control anywhere', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const text = r.container.textContent || '';
    expect(text).not.toMatch(/\bNaN\b|\bundefined\b|\bnull\b|Infinity/);
    expect(text).not.toMatch(BANNED_RE);
    for (const el of Array.from(r.container.querySelectorAll('button, a'))) {
      expect(el.textContent || '').not.toMatch(/\benter\b|\bbuy\b/i);
    }
  });

  it('NEGATIVE: a row that drifts off the served shape (tags renamed) loses its rule chips — the drift shows here', async () => {
    const p = await loadFixture();
    const tagged = p.rows.find((x) => x.state === 'ok' && x.tags.length)!;
    const drifted = JSON.parse(JSON.stringify(p));
    const row = drifted.rows.find((x: any) => x.symbol === tagged.symbol);
    row.rule_tags = row.tags;
    delete row.tags;
    const { r } = await mount(drifted);
    expect(r.getByTestId(`os-rule-${tagged.symbol}`).textContent).toBe('—');
  });
});
