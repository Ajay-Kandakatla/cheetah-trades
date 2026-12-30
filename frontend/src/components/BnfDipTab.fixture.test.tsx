/* 🇯🇵 BNF 25-day dip — the SERVED payload through the real component (2026-12-10, bnftab spec §4.4 step 4, main-session).
 * Ajay 2026-12-09: "can you back test this strategey" · 2026-12-10: "Creat a new tab for BNF's strategy".
 * 🔴 outside GG; a LEAD, not proven; display only.
 *
 * Reads the payload the backend pins `view()` against (backend/tests/fixtures/bnf_dip_served_2026_12_10.json, written by
 * backend/tests/test_bnf_dip_2026_12_10.py T14) and renders <BnfDipTab /> off it with fetch stubbed. BnfDipTab.test pins
 * the component on inline payloads; THIS file pins that the BACKEND's keys are the keys the component reads: every served
 * row in the served section and order, every served number, section label / count, threshold header, fold line, source
 * link, unread name and count reaches the DOM. No skip: a missing fixture FAILS.
 *
 * Env override for spec §5 step 1: BNF_REAL_PAYLOAD=<path to a dumped served() json> runs the same file on the REAL
 * build's payload (the fixture-only asserts — "≥ 2 signal rows", the marks present — are skipped there; every
 * row / number / line / count assert still runs).
 *
 * NEGATIVES: no NaN / undefined / null / Infinity text; no banned word; no Enter / Buy / Trade control; no "Entry"
 * header; a 👀 row has no Signal close / Stop / Target cells; marks only on the rows that carry the flag; a row whose
 * `section` key drifts (renamed) vanishes from the table — the drift is visible here, not silent. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import BnfDipTab, { BNF_DIP_PATH, bdMonthDay, bdNum, bdPct, bdPrice, bdTimes, type BdPayload } from './BnfDipTab';
import { TAB_META } from '../lib/chartMaps';

const NODE = { fs: 'node:fs', path: 'node:path', url: 'node:url' };
const REAL: string = (globalThis as { process?: { env?: Record<string, string | undefined> } }).process?.env?.BNF_REAL_PAYLOAD || '';

async function loadFixture(): Promise<BdPayload & Record<string, any>> {
  const fs = await import(/* @vite-ignore */ NODE.fs);
  const path = await import(/* @vite-ignore */ NODE.path);
  const url = await import(/* @vite-ignore */ NODE.url);
  const here = path.dirname(url.fileURLToPath(import.meta.url));
  const file: string = REAL
    ? path.resolve(REAL)
    : path.resolve(here, '../../../backend/tests/fixtures/bnf_dip_served_2026_12_10.json');
  if (!fs.existsSync(file)) throw new Error(`bnf dip served payload not found: ${file}`);
  return JSON.parse(fs.readFileSync(file, 'utf8'));
}

const BANNED = [
  'b' + 'ounce', 'fake', 'rebound', 'will reverse', 'poised', 'expected to', 'likely to', 'potential to', "won't drop", 'predict',
];
const BANNED_RE = new RegExp(BANNED.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|'), 'i');

/* The keys the component reads off the payload, off every row and off the counts — the FE half of the shape contract. */
const PAYLOAD_KEYS = ['status', 'tab', 'label', 'expected_as_of', 'stale_scan', 'display_only', 'headline', 'thresholds',
  'sections', 'counts', 'lines', 'rows', 'unread'];
const ROW_KEYS = ['symbol', 'name', 'is_etf', 'section', 'as_of', 'close', 'sma25', 'dev_pct', 'vol_x', 'wick_pct', 'entry',
  'stop', 'target', 'risk_pct', 'reward_pct', 'reward_risk', 'liquid', 'missing_sessions'];
const COUNT_KEYS = ['universe', 'read', 'no_bars', 'short', 'stale', 'suspect', 'signal', 'watch', 'gappy', 'gappy_listed',
  'unread_unnamed', 'recovered'];
const THRESHOLD_KEYS = ['sma_n', 'dev_min_pct', 'vol_n', 'vol_mult', 'wick_min_pct', 'min_bars'];
const LINE_KEYS = ['honesty', 'rules', 'measured', 'data', 'rr_note', 'source_url'];

function stub(body: unknown) {
  const f = vi.fn(async (_u: RequestInfo | URL, _init?: RequestInit) =>
    ({ ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(body)) }) as unknown as Response);
  vi.stubGlobal('fetch', f);
  return f;
}
async function mount(body: unknown) {
  const f = stub(body);
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=bnf_dip']}><BnfDipTab /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.bd-board:not([data-state="loading"])')).not.toBeNull());
  return { r, f };
}
const rowsIn = (c: HTMLElement, key: string) =>
  Array.from(c.querySelectorAll(`[data-testid="bd-table-${key}"] tbody tr`)).map((tr) => tr.getAttribute('data-testid')!.slice(7));
const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);

afterEach(() => { cleanup(); vi.unstubAllGlobals(); try { localStorage.clear(); } catch { /* none */ } });

describe('🇯🇵 BNF dip × the served fixture — both sides agree on the shape', () => {
  it('the payload carries every key the component reads (payload, rows, counts, thresholds, lines) and is a ready bnf_dip payload', async () => {
    const p = await loadFixture();
    for (const k of PAYLOAD_KEYS) expect(p, `payload key ${k}`).toHaveProperty(k);
    for (const k of COUNT_KEYS) expect(p.counts, `counts key ${k}`).toHaveProperty(k);
    for (const k of THRESHOLD_KEYS) expect(p.thresholds, `thresholds key ${k}`).toHaveProperty(k);
    for (const k of LINE_KEYS) expect(p.lines, `lines key ${k}`).toHaveProperty(k);
    for (const row of p.rows) for (const k of ROW_KEYS) expect(row, `${row.symbol} key ${k}`).toHaveProperty(k);
    expect(p.status).toBe('ready');
    expect(p.tab).toBe('bnf_dip');
    expect(p.label).toBe(TAB_META.bnf_dip.label);
    expect(p.display_only).toBe(true);
    expect((p.sections || []).map((s) => s.key)).toEqual(['signal', 'watch', 'recovered']);
    if (!REAL) {
      expect(p.rows.filter((x) => x.section === 'signal').length).toBeGreaterThanOrEqual(2);
      expect(p.rows.filter((x) => x.section === 'watch').length).toBeGreaterThanOrEqual(3);
    }
  });

  it('ONE GET on the bnf-dip path; every served row drawn once, under its served section, in the served order', async () => {
    const p = await loadFixture();
    const { r, f } = await mount(p);
    expect(f).toHaveBeenCalledTimes(1);
    expect(String(f.mock.calls[0][0])).toContain(BNF_DIP_PATH);
    for (const s of p.sections || []) {
      expect(rowsIn(r.container, s.key)).toEqual(p.rows.filter((x) => x.section === s.key).map((x) => x.symbol));
    }
    expect(r.container.querySelectorAll('tbody tr').length).toBe(p.rows.length);
  });

  it('each section head is the served label + the served count; an empty section prints its served sentence', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    for (const s of p.sections || []) {
      expect(r.getByTestId(`bd-section-head-${s.key}`).textContent).toBe(`${s.label} (${s.count})`);
      const has = p.rows.some((x) => x.section === s.key);
      if (has) expect(r.queryByTestId(`bd-empty-${s.key}`)).toBeNull();
      else expect(r.getByTestId(`bd-empty-${s.key}`).textContent).toBe(s.empty);
    }
  });

  it('every served number reaches its cell in the component format — signal rows six trade cells, 👀 rows the last close', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    for (const row of p.rows) {
      const s = row.symbol;
      expect(r.getByTestId(`bd-dev-${s}`).textContent).toBe(bdPct(row.dev_pct));
      expect(r.getByTestId(`bd-volx-${s}`).textContent).toBe(bdTimes(row.vol_x));
      expect(r.getByTestId(`bd-wick-${s}`).textContent).toBe(bdPct(row.wick_pct));
      if (row.section === 'signal') {
        expect(r.getByTestId(`bd-entry-${s}`).textContent).toBe(bdPrice(row.entry));
        expect(r.getByTestId(`bd-stop-${s}`).textContent).toBe(bdPrice(row.stop));
        expect(r.getByTestId(`bd-target-${s}`).textContent).toBe(bdPrice(row.target));
        expect(r.getByTestId(`bd-risk-${s}`).textContent).toBe(bdPct(row.risk_pct));
        expect(r.getByTestId(`bd-reward-${s}`).textContent).toBe(bdPct(row.reward_pct, true));
        expect(r.getByTestId(`bd-rr-${s}`).textContent).toBe(bdNum(row.reward_risk));
        expect(r.queryByTestId(`bd-close-${s}`)).toBeNull();
        // a served signal row is a whole trade — the six numbers are finite
        for (const k of ['entry', 'stop', 'target', 'risk_pct', 'reward_pct', 'reward_risk'] as const) {
          expect(fin(row[k]), `${s}.${k}`).toBe(true);
        }
      } else {
        expect(r.getByTestId(`bd-close-${s}`).textContent).toBe(bdPrice(row.close));
        // NEGATIVE: a 👀 row draws no trade cells
        for (const k of ['entry', 'stop', 'target', 'risk', 'reward', 'rr']) expect(r.queryByTestId(`bd-${k}-${s}`)).toBeNull();
      }
    }
  });

  it('the column headers come from the served thresholds; the bought-at column is "Signal close"; R/R carries the served note', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const sma = p.thresholds!.sma_n;
    for (const s of p.sections || []) {
      if (!p.rows.some((x) => x.section === s.key)) continue;
      expect(r.getByTestId(`bd-th-${s.key}-dev`).textContent).toBe(`Under ${sma}-day %`);
    }
    if (p.rows.some((x) => x.section === 'signal')) {
      expect(r.getByTestId('bd-th-signal-entry').textContent).toBe('Signal close');
      const rr = r.getByTestId('bd-th-signal-rr');
      if (typeof p.lines?.rr_note === 'string' && p.lines.rr_note) {
        expect(rr.getAttribute('title')).toBe(p.lines.rr_note);
        expect(rr.getAttribute('aria-label')).toBe(p.lines.rr_note);
      } else {
        expect(rr.hasAttribute('title')).toBe(false);
      }
    }
    // NEGATIVE: no header anywhere reads "Entry"
    for (const th of Array.from(r.container.querySelectorAll('th'))) expect(th.textContent).not.toBe('Entry');
  });

  it('the fold is closed; the served headline shows; every served line sits inside it in the served order; the source link is the served URL', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const d = r.getByTestId('bd-note') as HTMLDetailsElement;
    expect(d.open).toBe(false);
    expect(d.textContent).toContain(p.headline!);
    const want = [
      p.lines!.honesty, ...(p.lines!.rules || []), ...(p.lines!.measured || []), ...(p.lines!.data || []),
    ].filter((x): x is string => typeof x === 'string' && x.length > 0);
    const got = Array.from(d.querySelectorAll('p.bd-line[data-line]')).map((x) => x.textContent);
    expect(got).toEqual(want);
    if (!REAL) {
      expect(p.lines!.measured!.length).toBe(10);
      expect(p.lines!.rules!.length).toBeGreaterThan(0);
    }
    const a = r.getByTestId('bd-source').querySelector('a')!;
    expect(a.getAttribute('href')).toBe(p.lines!.source_url);
    expect(a.getAttribute('target')).toBe('_blank');
    expect(a.getAttribute('rel')).toBe('noopener noreferrer');
  });

  it('every served unread name sits in the fold under its state with its served reason; the "+N more" line follows the served count', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const d = r.getByTestId('bd-note');
    for (const u of p.unread || []) {
      const li = r.getByTestId(`bd-unread-${u.state}-${u.symbol}`);
      expect(d.contains(li)).toBe(true);
      expect(li.textContent).toBe(u.reason ? `${u.symbol} — ${u.reason}` : u.symbol);
    }
    if (!REAL) for (const st of ['no_bars', 'short', 'stale', 'suspect']) expect((p.unread || []).some((u) => u.state === st), st).toBe(true);
    const more = p.counts!.unread_unnamed || 0;
    if (more > 0) expect(r.getByTestId('bd-unread-more').textContent).toBe(`+${more.toLocaleString('en-US')} more`);
    else expect(r.queryByTestId('bd-unread-more')).toBeNull();
  });

  it('the head line: served ✅ / 👀 counts, the served close date, and " · N not read" from the served held counts', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const c = p.counts!;
    const head = r.getByTestId('bd-head').textContent || '';
    expect(head).toContain(`✅ ${(c.signal || 0).toLocaleString('en-US')}`);
    expect(head).toContain(`👀 ${(c.watch || 0).toLocaleString('en-US')}`);
    expect(head).toContain(`closes through ${bdMonthDay(p.expected_as_of)}`);
    const held = (c.no_bars || 0) + (c.short || 0) + (c.stale || 0) + (c.suspect || 0);
    if (held > 0) expect(r.getByTestId('bd-not-read').textContent).toBe(` · ${held.toLocaleString('en-US')} not read`);
    else expect(r.queryByTestId('bd-not-read')).toBeNull();
    // the served counts agree with the served rows
    expect(c.signal).toBe(p.rows.filter((x) => x.section === 'signal').length);
    expect(c.watch).toBe(p.rows.filter((x) => x.section === 'watch').length);
    expect(c.recovered).toBe(p.rows.filter((x) => x.section === 'recovered').length);
    for (const s of p.sections || []) expect(s.count).toBe(p.rows.filter((x) => x.section === s.key).length);
  });

  it('ETF / thin / gap marks only on the rows that carry the flag; the gap title holds the served count and min_bars', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    if (!REAL) {
      expect(p.rows.some((x) => x.is_etf === true)).toBe(false);
      expect(p.rows.some((x) => x.section === 'recovered')).toBe(true);
      expect(p.rows.some((x) => x.liquid === false)).toBe(true);
      expect(p.rows.some((x) => fin(x.missing_sessions) && x.missing_sessions > 0)).toBe(true);
    }
    for (const row of p.rows) {
      const s = row.symbol;
      expect(!!r.queryByTestId(`bd-etf-${s}`), `${s} ETF`).toBe(row.is_etf === true);
      expect(!!r.queryByTestId(`bd-thin-${s}`), `${s} thin`).toBe(row.liquid === false);
      const gaps = fin(row.missing_sessions) && row.missing_sessions > 0 ? row.missing_sessions : null;
      const g = r.queryByTestId(`bd-gap-${s}`);
      expect(!!g, `${s} gap`).toBe(gaps !== null);
      if (g) expect(g.getAttribute('title')).toBe(`${gaps} of its last ${p.thresholds!.min_bars} sessions have no bar`);
      // every served row is on the expected close → no own-date mark
      expect(row.as_of).toBe(p.expected_as_of);
      expect(r.queryByTestId(`bd-asof-${s}`)).toBeNull();
    }
  });

  it('NEGATIVE: no NaN / undefined / null / Infinity text, no banned word, no Enter / Buy / Trade control, no stale-scan notice on a fresh scan', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const text = r.container.textContent || '';
    expect(text).not.toMatch(/\bNaN\b|undefined|\bnull\b|Infinity/);
    expect(text).not.toMatch(BANNED_RE);
    for (const b of Array.from(r.container.querySelectorAll('button'))) expect(b.textContent || '').not.toMatch(/enter|buy|trade/i);
    if (p.stale_scan !== true) expect(r.queryByTestId('bd-stale-scan')).toBeNull();
  });

  it('NEGATIVE: a row whose section key drifts (renamed) vanishes from the table — the drift shows here', async () => {
    const p = await loadFixture();
    const first = p.rows[0];
    expect(first).toBeTruthy();
    const drifted = JSON.parse(JSON.stringify(p));
    const row = drifted.rows.find((x: any) => x.symbol === first.symbol);
    row.bucket = row.section;
    delete row.section;
    const { r } = await mount(drifted);
    expect(r.queryByTestId(`bd-row-${first.symbol}`)).toBeNull();
    expect(r.container.querySelectorAll('tbody tr').length).toBe(p.rows.length - 1);
  });

  it('NEGATIVE: a renamed section key on the payload (sections[].key) drops that whole section', async () => {
    const p = await loadFixture();
    const drifted = JSON.parse(JSON.stringify(p));
    drifted.sections[0].key = 'signals';
    const { r } = await mount(drifted);
    expect(r.queryByTestId(`bd-section-${p.sections![0].key}`)).toBeNull();
    expect(r.getByTestId(`bd-section-${p.sections![1].key}`)).toBeTruthy();
  });
});
