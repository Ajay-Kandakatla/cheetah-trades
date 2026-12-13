/* 🇸🇪 Qullamaggie — the SERVED payload through the real component (2026-12-13, qulla spec §4 M3, main-session).
 * Ajay 2026-12-13: "Once done can you implement Quallmaggies strategy please" · "I need his setup with scanners and watch
 * list and find stocks like he does and find other pages where his strategies are mentioned".
 * 🔴 outside GG; NOT MEASURED; display only.
 *
 * The BNF fixture pattern (BnfDipTab.fixture.test.tsx). Reads the payload the backend pins `served()` against
 * (backend/tests/fixtures/qulla_served_2026_12_13.json) and renders <QullamaggieTab /> off it with fetch stubbed.
 * QullamaggieTab.test pins the component on inline payloads; THIS file pins that the BACKEND's keys are the keys the
 * component reads: every served row in every section in the served order, every served number in the component's own
 * format, every section count, header, fold line, rule line, source link and plan line reaches the DOM. No skip: a
 * missing fixture FAILS.
 *
 * Env override (spec §5 V1): QULLA_REAL_PAYLOAD=<path to a dumped served() json> runs the same file on the REAL build's
 * payload (the fixture-only asserts — both list kinds non-empty, an EP row, a tile per card — are skipped there; every
 * row / number / line / count assert still runs).
 *
 * NEGATIVES (spec F6): status "error" → the served reason, no tables; status "empty" → the served line; no NaN /
 * undefined / null / Infinity text; no banned word; no ★; no Buy / Enter / Trade / Order button; ONE GET of the tab over
 * ten minutes of fake time; rows given out of order render in the GIVEN order; a card without a tile renders its row; EP
 * `filtered.type` renders; a renamed list key drops that list (the drift shows here, not silently). */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import QullamaggieTab from './QullamaggieTab';
import { TAB_META } from '../lib/chartMaps';
import {
  QL_PATH, QL_RULE_WORD, QL_SECTIONS, QL_SECTION_LABEL, qlDollars, qlEpHeader, qlInt, qlListHeader, qlOkGlyph,
  qlP5Header, qlPct, qlRulesMet, qlTimes, type QlPayload,
} from '../lib/qullamaggie';

const NODE = { fs: 'node:fs', path: 'node:path', url: 'node:url' };
const REAL: string = (globalThis as { process?: { env?: Record<string, string | undefined> } }).process?.env?.QULLA_REAL_PAYLOAD || '';

type P = QlPayload & Record<string, any>;
async function loadFixture(): Promise<P> {
  const fs = await import(/* @vite-ignore */ NODE.fs);
  const path = await import(/* @vite-ignore */ NODE.path);
  const url = await import(/* @vite-ignore */ NODE.url);
  const here = path.dirname(url.fileURLToPath(import.meta.url));
  const file: string = REAL
    ? path.resolve(REAL)
    : path.resolve(here, '../../../backend/tests/fixtures/qulla_served_2026_12_13.json');
  if (!fs.existsSync(file)) throw new Error(`qullamaggie served payload not found: ${file}`);
  return JSON.parse(fs.readFileSync(file, 'utf8'));
}

const BANNED = ['b' + 'ounce', 'will reverse', 'poised', 'expected to', 'likely to', 'predict'];
const BANNED_RE = new RegExp(BANNED.join('|'), 'i');

/* The keys the component reads — the FE half of the shape contract. */
const PAYLOAD_KEYS = ['status', 'tab', 'label', 'display_only', 'headline', 'as_of', 'stale', 'market', 'thresholds',
  'built_under', 'lines', 'lists', 'watchlist', 'ep', 'ep_empty', 'p5'];
const LINE_KEYS = ['honesty', 'display_only', 'rules', 'measured', 'data', 'sources'];
const LIST_KEYS = ['key', 'label', 'count', 'ranked', 'filtered', 'over_cap', 'over_cap_line', 'rows', 'empty'];
const LIST_ROW_KEYS = ['symbol', 'name', 'gain_pct', 'rank_pct', 'adr_pct', 'dollar_vol', 'in_lists', 'rules_met'];
const WATCH_ROW_KEYS = ['symbol', 'name', 'rules', 'rules_met', 'flags', 'earnings', 'plan'];
const EP_ROW_KEYS = ['symbol', 'name', 'gap_pct', 'pm_vol_x', 'pace_x', 'pace_minutes', 'adr_pct', 'stop_cap_pct',
  'catalyst', 'sales_yoy_pct', 'sales_read', 'prior_gaps', 'g3_pct', 'plan'];
const P5_ROW_KEYS = ['symbol', 'name', 'g5_pct', 'streak', 'streak_move_pct', 'cap', 'tags'];
const SOURCE_KEYS = ['key', 'label', 'url', 'kind', 'reliability'];

function stub(body: unknown) {
  const f = vi.fn(async (_u: RequestInfo | URL, _init?: RequestInit) =>
    ({ ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(body)) }) as unknown as Response);
  vi.stubGlobal('fetch', f);
  return f;
}
/* The tab's own GETs (a served tile's PatternChart reads the app's shared tag caches — house plumbing, never this tab). */
const qlCalls = (f: ReturnType<typeof stub>) => f.mock.calls.filter((c) => String(c[0]).includes(QL_PATH));
async function mount(body: unknown) {
  const f = stub(body);
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=qullamaggie']}><QullamaggieTab /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.ql-board:not([data-state="loading"])')).not.toBeNull());
  return { r, f };
}
const pick = (r: ReturnType<typeof render>, key: string) => { fireEvent.click(r.getByTestId(`ql-sec-${key}`)); };
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const rowSyms = (c: HTMLElement, key: string) =>
  Array.from(c.querySelectorAll(`[data-testid="ql-table-${key}"] tbody tr`))
    .map((tr) => tr.getAttribute('data-testid')!.slice(`ql-row-${key}-`.length));
const cells = (r: ReturnType<typeof render>, id: string) =>
  Array.from(r.getByTestId(id).querySelectorAll('td')).map((td) => td.textContent || '');
const thOf = (p: P): Record<string, unknown> => ({ ...(p.thresholds || {}), ...(p.built_under || {}) });
const allViews = (r: ReturnType<typeof render>): string => {
  let text = '';
  for (const k of QL_SECTIONS) { pick(r, k); text += r.container.textContent || ''; }
  return text;
};

afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); try { localStorage.clear(); } catch { /* none */ } });

describe('🇸🇪 Qullamaggie × the served fixture — both sides agree on the shape', () => {
  it('the payload carries every key the component reads and is a ready qullamaggie payload', async () => {
    const p = await loadFixture();
    for (const k of PAYLOAD_KEYS) expect(p, `payload key ${k}`).toHaveProperty(k);
    for (const k of LINE_KEYS) expect(p.lines, `lines key ${k}`).toHaveProperty(k);
    expect(p.status).toBe('ready');
    expect(p.tab).toBe('qullamaggie');
    expect(p.label).toBe(TAB_META.qullamaggie.label);
    expect(p.display_only).toBe(true);
    expect((p.lists || []).map((l: any) => l.key)).toEqual(QL_SECTIONS.filter((k) => /^g\d$/.test(k)));
    for (const l of p.lists || []) {
      for (const k of LIST_KEYS) expect(l, `list ${l.key} key ${k}`).toHaveProperty(k);
      for (const row of l.rows) for (const k of LIST_ROW_KEYS) expect(row, `${l.key}/${row.symbol} key ${k}`).toHaveProperty(k);
    }
    for (const row of p.watchlist!.rows) for (const k of WATCH_ROW_KEYS) expect(row, `watch/${row.symbol} key ${k}`).toHaveProperty(k);
    if (p.ep) for (const row of p.ep.rows) for (const k of EP_ROW_KEYS) expect(row, `ep/${row.symbol} key ${k}`).toHaveProperty(k);
    for (const side of ['gainers', 'losers'] as const) {
      for (const row of p.p5![side]!.rows) for (const k of P5_ROW_KEYS) expect(row, `${side}/${row.symbol} key ${k}`).toHaveProperty(k);
    }
    for (const s of p.lines!.sources!) for (const k of SOURCE_KEYS) expect(s, `source ${s.key} key ${k}`).toHaveProperty(k);
    if (!REAL) {
      expect(p.watchlist!.rows.length).toBeGreaterThanOrEqual(2);
      expect(p.watchlist!.tiles!.map((t: any) => t.symbol)).toEqual(p.watchlist!.rows.map((x: any) => x.symbol));
      expect(p.lists!.every((l: any) => l.rows.length > 0)).toBe(true);
      expect(p.ep!.rows.length).toBeGreaterThan(0);
      expect(p.p5!.gainers!.rows.length).toBeGreaterThan(0);
      expect(p.p5!.losers!.rows.length).toBeGreaterThan(0);
    }
  });

  it('ONE GET on the qullamaggie path; the landing row is the served headline, market line, tone and as-of', async () => {
    const p = await loadFixture();
    const { r, f } = await mount(p);
    expect(qlCalls(f)).toHaveLength(1);
    expect(r.getByTestId('ql-headline').textContent).toBe(p.headline);
    const m = r.getByTestId('ql-market');
    expect(m.textContent).toBe(p.market!.line);
    expect(m.getAttribute('data-tone')).toBe(p.market!.momentum === true ? 'go' : 'wait');
    expect(r.getByTestId('ql-asof').textContent).toBe(`as of ${p.as_of}`);
    expect(!!r.queryByTestId('ql-stale')).toBe(p.stale === true);
  });

  it('the section switch: served order, served counts, default Watchlist; the counts agree with the served rows', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const served: Record<string, unknown> = {
      watch: p.watchlist?.count, ep: p.ep?.count, p5_up: p.p5?.gainers?.count, p5_down: p.p5?.losers?.count,
      ...Object.fromEntries((p.lists || []).map((l: any) => [l.key, l.count])),
    };
    const got = Array.from(r.getByTestId('ql-switch').querySelectorAll('button')).map((b) => b.textContent);
    expect(got).toEqual(QL_SECTIONS.map((k) => `${QL_SECTION_LABEL[k]} (${qlInt(served[k])})`));
    expect(r.getByTestId('ql-sec-watch').getAttribute('aria-selected')).toBe('true');
    expect(r.queryByTestId('ql-view-watch')).not.toBeNull();
    expect(p.watchlist!.count).toBe(p.watchlist!.rows.length);
    for (const l of p.lists || []) if (!l.over_cap) expect(l.count, l.key).toBe(l.rows.length);
    if (p.ep) expect(p.ep.count).toBe(p.ep.rows.length);
  });

  it('the ⓘ fold is closed; every served line sits inside it in the served order; rule lines carry their tag + link', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const d = r.getByTestId('ql-note') as HTMLDetailsElement;
    expect(d.open).toBe(false);
    const L = p.lines!;
    const want = [L.honesty, L.display_only, ...(L.measured || []), ...(L.data || [])]
      .filter((x): x is string => typeof x === 'string' && x.length > 0);
    const got = Array.from(d.querySelectorAll('p.ql-line[data-line]')).map((x) => x.textContent);
    expect(got).toEqual(want);
    const rules = (L.rules || []) as Array<{ text: string; tag?: string | null; url?: string | null }>;
    if (!REAL) expect(rules.length).toBeGreaterThan(0);
    rules.forEach((ln, i) => {
      const li = r.getByTestId(`ql-rule-${i}`);
      expect(d.contains(li)).toBe(true);
      expect(li.textContent).toContain(ln.text);
      if (ln.tag) expect(li.querySelector('.ql-tag')!.textContent).toBe(ln.tag);
      const a = li.querySelector('a');
      if (ln.url) expect(a!.getAttribute('href')).toBe(ln.url);
      else expect(a).toBeNull();
    });
    // NEGATIVE: the universe line is in the fold, never on the landing
    const uni = (L.data || [])[0];
    if (uni) {
      const copy = r.container.cloneNode(true) as HTMLElement;
      copy.querySelectorAll('details').forEach((x) => x.remove());
      expect(copy.textContent).not.toContain(uni);
    }
  });

  it('every served source is a link with its kind and reliability, in the served order', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const src = p.lines!.sources!;
    if (!REAL) expect(src.length).toBeGreaterThan(10);
    expect(r.getByTestId('ql-sources').querySelectorAll('li')).toHaveLength(src.length);
    src.forEach((s: any, i: number) => {
      const li = r.getByTestId(`ql-source-${i}`);
      const a = li.querySelector('a');
      if (s.url) {
        expect(a!.textContent).toBe(s.label);
        expect(a!.getAttribute('href')).toBe(s.url);
        expect(a!.getAttribute('target')).toBe('_blank');
        expect(a!.getAttribute('rel')).toBe('noopener noreferrer');
      } else expect(a).toBeNull();
      if (s.kind) expect(li.querySelector(`[data-kind="${s.kind}"]`)).not.toBeNull();
      if (s.reliability) expect(li.textContent).toContain(s.reliability);
    });
  });

  it('watchlist: every served card in the served order — rules met, ✓ / ✗ / ? chips with tags, a tile when served, the plan fold', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const w = p.watchlist!;
    const cards = Array.from(r.container.querySelectorAll('.ql-card')).map((c) => c.getAttribute('data-testid'));
    expect(cards).toEqual(w.rows.map((x: any) => `ql-card-${x.symbol}`));
    const tiled = new Set((w.tiles || []).map((t: any) => t.symbol));
    const keys: string[] = (p.thresholds as any).RULE_KEYS;
    for (const row of w.rows as any[]) {
      const s = row.symbol;
      const card = r.getByTestId(`ql-card-${s}`);
      expect(card.textContent).toContain(s);
      expect(r.getByTestId(`ql-met-${s}`).textContent).toBe(qlRulesMet(row.rules_met, w.rules_total));
      expect(card.getAttribute('data-tile')).toBe(tiled.has(s) ? 'yes' : 'no');
      expect(!!card.querySelector('svg')).toBe(tiled.has(s));
      for (const k of keys) {
        const chip = r.getByTestId(`ql-rule-${s}-${k}`);
        const rr = row.rules?.[k] || {};
        expect(chip.textContent).toBe(`${qlOkGlyph(rr.ok)} ${QL_RULE_WORD[k] ?? k}`);
        if (rr.tag) expect(chip.getAttribute('title')).toContain(rr.tag);
      }
      const met = keys.filter((k) => row.rules?.[k]?.ok === true).length;
      expect(row.rules_met, `${s} rules_met = the ✓ count`).toBe(met);
      expect(!!r.queryByTestId(`ql-flag-earn-${s}`)).toBe(row.earnings?.soon === true || (row.flags || []).includes('earnings_soon'));
      expect(!!r.queryByTestId(`ql-flag-ext-${s}`)).toBe((row.flags || []).includes('extended_last'));
      const plan = (row.plan || []).filter((l: any) => l && l.text);
      if (plan.length === 0) { expect(r.queryByTestId(`ql-plan-${s}`)).toBeNull(); continue; }
      const fold = r.getByTestId(`ql-plan-${s}`) as HTMLDetailsElement;
      expect(fold.open).toBe(false);
      plan.forEach((l: any, i: number) => {
        const li = r.getByTestId(`ql-plan-${s}-${i}`);
        expect(li.textContent).toContain(l.text);
        if (l.tag) expect(li.querySelector('.ql-tag')!.textContent).toBe(l.tag);
        if (l.url) expect(li.querySelector('a')!.getAttribute('href')).toBe(l.url);
      });
      expect(fold.querySelectorAll('li')).toHaveLength(plan.length);
    }
  });

  it('1M / 3M / 6M: the served header, the over-cap line only when over cap, every row in the served order with its numbers', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    for (const l of p.lists as any[]) {
      pick(r, l.key);
      expect(r.getByTestId(`ql-list-head-${l.key}`).textContent).toBe(qlListHeader(l, thOf(p)));
      expect(!!r.queryByTestId(`ql-over-cap-${l.key}`)).toBe(l.over_cap === true && !!l.over_cap_line);
      if (l.rows.length === 0) {
        expect(r.getByTestId(`ql-empty-${l.key}`).textContent).toBe(l.empty || '');
        continue;
      }
      expect(rowSyms(r.container, l.key)).toEqual(l.rows.map((x: any) => x.symbol));
      for (const row of l.rows) {
        const c = cells(r, `ql-row-${l.key}-${row.symbol}`);
        expect(c[0]).toContain(row.symbol);
        expect(c[1]).toBe(qlPct(row.gain_pct, true, 1));
        expect(c[2]).toBe(typeof row.rank_pct === 'number' ? row.rank_pct.toFixed(1) : '—');
        expect(c[3]).toBe(qlPct(row.adr_pct));
        expect(c[4]).toBe(qlDollars(row.dollar_vol));
        expect(c[5]).toBe((row.in_lists || []).join(' '));
        expect(c[6]).toBe(typeof row.rules_met === 'number' ? qlRulesMet(row.rules_met, p.watchlist!.rules_total) : '—');
      }
    }
  });

  it('EP: the served as-of and pass, the header (incl. filtered.type), every row in the served order with its numbers and plan', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    pick(r, 'ep');
    const ep = p.ep as any;
    if (!ep) { expect(r.getByTestId('ql-empty-ep').textContent).toBe(p.ep_empty || ''); return; }
    const asof = r.getByTestId('ql-ep-asof').textContent || '';
    expect(asof).toContain(ep.date);
    expect(asof).toContain(`(${ep.pass})`);
    const head = r.getByTestId('ql-ep-head').textContent;
    expect(head).toBe(qlEpHeader(ep, p.thresholds));
    expect(head).toContain(`${qlInt(ep.filtered.type)} not a US common stock or ADR`);
    if (ep.rows.length === 0) { expect(r.getByTestId('ql-empty-ep').textContent).toBe(ep.empty || ''); return; }
    expect(rowSyms(r.container, 'ep')).toEqual(ep.rows.map((x: any) => x.symbol));
    for (const row of ep.rows) {
      const c = cells(r, `ql-row-ep-${row.symbol}`);
      expect(c[0]).toContain(row.symbol);
      expect(c[1]).toBe(qlPct(row.gap_pct, true, 1));
      expect(c[2]).toBe(qlTimes(row.pm_vol_x));
      expect(c[3]).toBe(qlTimes(row.pace_x));
      expect(c[4]).toBe(qlPct(row.adr_pct));
      expect(c[5]).toBe(qlPct(row.stop_cap_pct));
      expect(c[6]).toBe(row.catalyst?.text ? row.catalyst.text : 'nothing on file');
      expect(c[7]).toBe(typeof row.sales_yoy_pct === 'number' ? qlPct(row.sales_yoy_pct, true, 1) : (row.sales_read || '—'));
      expect(c[8]).toBe(row.prior_gaps?.length ? row.prior_gaps[row.prior_gaps.length - 1] : '—');
      expect(c[9]).toBe(qlPct(row.g3_pct, true, 1));
      const plan = (row.plan || []).filter((l: any) => l && l.text);
      plan.forEach((l: any, i: number) => expect(r.getByTestId(`ql-plan-${row.symbol}-${i}`).textContent).toContain(l.text));
    }
  });

  it('5-day ↑ / ↓: the served label, header and no-cap line; every row in the served order with its numbers and tags', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    for (const [key, side] of [['p5_up', 'gainers'], ['p5_down', 'losers']] as const) {
      pick(r, key);
      const l = p.p5![side] as any;
      expect(r.getByTestId(`ql-p5-label-${key}`).textContent).toBe(l.label);
      expect(r.getByTestId(`ql-p5-head-${key}`).textContent).toBe(qlP5Header(l, thOf(p)));
      if (l.cap_unknown > 0) expect(r.getByTestId(`ql-cap-unknown-${key}`).textContent).toBe(`${qlInt(l.cap_unknown)} without a cached cap`);
      else expect(r.queryByTestId(`ql-cap-unknown-${key}`)).toBeNull();
      if (l.rows.length === 0) { expect(r.getByTestId(`ql-empty-${key}`).textContent).toBe(l.empty || ''); continue; }
      expect(rowSyms(r.container, key)).toEqual(l.rows.map((x: any) => x.symbol));
      for (const row of l.rows) {
        const c = cells(r, `ql-row-${key}-${row.symbol}`);
        expect(c[0]).toContain(row.symbol);
        expect(c[1]).toBe(qlPct(row.g5_pct, true, 1));
        const streak = typeof row.streak === 'number' ? `${qlInt(row.streak)}d` : '—';
        const move = typeof row.streak_move_pct === 'number' ? ` (${qlPct(row.streak_move_pct, true, 1)})` : '';
        expect(c[2]).toBe(`${streak}${move}`);
        expect(c[3]).toBe(qlDollars(row.cap));
        expect(c[4]).toBe((row.tags || []).join(''));
      }
    }
  });
});

describe('🇸🇪 Qullamaggie × the served fixture — NEGATIVES', () => {
  it('no NaN / undefined / null / Infinity text, no banned word, no ★, no Buy / Enter / Trade / Order button — in every view', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const text = allViews(r);
    expect(text).not.toMatch(/\bNaN\b|undefined|\bnull\b|Infinity/);
    expect(text).not.toMatch(BANNED_RE);
    expect(text).not.toMatch(/[★☆]/);
    for (const b of Array.from(r.container.querySelectorAll('button'))) {
      expect(b.textContent || '').not.toMatch(/\b(buy|enter|trade|order)\b/i);
    }
  });

  it('ONE GET of the tab over ten minutes of fake time', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const p = await loadFixture();
    const { f } = await mount(p);
    await act(async () => { vi.advanceTimersByTime(10 * 60 * 1000); });
    expect(qlCalls(f)).toHaveLength(1);
  });

  it('status "error" → the served reason, no section switch, no table', async () => {
    const p = clone(await loadFixture());
    p.status = 'error';
    p.reason = 'The nightly scan doc is unreadable (served).';
    const { r } = await mount(p);
    expect(r.getByTestId('ql-error').textContent).toContain('The nightly scan doc is unreadable (served).');
    expect(r.queryByTestId('ql-switch')).toBeNull();
    expect(r.container.querySelector('table')).toBeNull();
  });

  it('status "empty" → the served line, no section switch, no table', async () => {
    const p = clone(await loadFixture());
    p.status = 'empty';
    p.reason = 'No nightly Qullamaggie pass yet (served).';
    const { r } = await mount(p);
    expect(r.getByTestId('ql-empty').textContent).toBe('No nightly Qullamaggie pass yet (served).');
    expect(r.queryByTestId('ql-switch')).toBeNull();
    expect(r.container.querySelector('table')).toBeNull();
  });

  it('rows given out of order render in the GIVEN order — cards, every list, EP and both 5-day lists', async () => {
    const p = clone(await loadFixture());
    p.watchlist!.rows = [...p.watchlist!.rows].reverse();
    for (const l of p.lists as any[]) l.rows = [...l.rows].reverse();
    if (p.ep) p.ep.rows = [...p.ep.rows].reverse();
    p.p5!.gainers!.rows = [...p.p5!.gainers!.rows].reverse();
    p.p5!.losers!.rows = [...p.p5!.losers!.rows].reverse();
    const { r } = await mount(p);
    expect(Array.from(r.container.querySelectorAll('.ql-card')).map((c) => c.getAttribute('data-testid')))
      .toEqual(p.watchlist!.rows.map((x: any) => `ql-card-${x.symbol}`));
    for (const l of p.lists as any[]) {
      if (l.rows.length === 0) continue;
      pick(r, l.key);
      expect(rowSyms(r.container, l.key)).toEqual(l.rows.map((x: any) => x.symbol));
    }
    if (p.ep && p.ep.rows.length) { pick(r, 'ep'); expect(rowSyms(r.container, 'ep')).toEqual(p.ep.rows.map((x: any) => x.symbol)); }
    for (const [key, side] of [['p5_up', 'gainers'], ['p5_down', 'losers']] as const) {
      if (!p.p5![side]!.rows.length) continue;
      pick(r, key);
      expect(rowSyms(r.container, key)).toEqual(p.p5![side]!.rows.map((x: any) => x.symbol));
    }
  });

  it('a card whose tile is not served still renders its row — no svg, its rules and its rules-met count', async () => {
    const p = clone(await loadFixture());
    const first = p.watchlist!.rows[0] as any;
    expect(first).toBeTruthy();
    p.watchlist!.tiles = (p.watchlist!.tiles || []).filter((t: any) => t.symbol !== first.symbol);
    const { r } = await mount(p);
    const card = r.getByTestId(`ql-card-${first.symbol}`);
    expect(card.getAttribute('data-tile')).toBe('no');
    expect(card.querySelector('svg')).toBeNull();
    expect(r.getByTestId(`ql-met-${first.symbol}`).textContent).toBe(qlRulesMet(first.rules_met, p.watchlist!.rules_total));
    expect(r.getByTestId(`ql-rules-${first.symbol}`).querySelectorAll('.ql-rule').length).toBe((p.thresholds as any).RULE_KEYS.length);
  });

  it('a renamed list key drops that list from its section (the drift shows here, not silently)', async () => {
    const p = clone(await loadFixture());
    const k = (p.lists as any[])[0].key;
    (p.lists as any[])[0].key = `${k}_renamed`;
    const { r } = await mount(p);
    expect(r.getByTestId(`ql-sec-${k}`).textContent).toBe(`${QL_SECTION_LABEL[k as keyof typeof QL_SECTION_LABEL]} (—)`);
    pick(r, k);
    expect(r.queryByTestId(`ql-table-${k}`)).toBeNull();
    expect(r.queryByTestId(`ql-list-head-${k}`)).toBeNull();
  });
});
