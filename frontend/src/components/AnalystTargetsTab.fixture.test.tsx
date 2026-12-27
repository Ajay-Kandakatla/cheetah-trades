/* 🔭 Analyst Targets — the SERVED payload through the real component (2026-12-27, analyst-targets spec §4 WP-8, Appendix C / D).
 * Ajay: "get me a list of stocks that have high analyst rating vs they are not per analyst rating yet?" · "MAKE SURE they have
 * bonde sales check mark" · "Add a bonde score as a column". 🔴 outside GG; research only; nothing measured.
 *
 * Reads the answer the backend pins (backend/tests/fixtures/analyst_targets_served_2026_12_27.json, written by
 * tests/test_analyst_targets_tab_2026_12_27.py) and renders <AnalystTargetsTab /> off it with fetch stubbed.
 * AnalystTargetsTab.test pins the component on inline payloads; THIS file pins that the BACKEND's keys are the keys the
 * component reads. No skip: a missing fixture FAILS. The file may hold one answer or several keyed by name; every one runs.
 *
 * AT_REAL_PAYLOAD=<path to a dumped answer> runs the same file on a real one (spec §5 step 5); the asserts that need the
 * fixture's hand-picked names are skipped there.
 *
 * NEGATIVES: no FUD text from this non-reader answer; no ✓ on a stale row (the tab prints "stale, was pass"); no NaN / undefined
 * / null; no banned word; only one GET; a drifted section key or a missing sales block is visible here, never silent. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import AnalystTargetsTab from './AnalystTargetsTab';
import { TAB_META } from '../lib/chartMaps';
import { AT_CARD_PAGE, AT_TAB_PATH, attActionText, attCopyText, attPair, attSalesMark, attScore, attSectionCount } from '../lib/analystTargetsTab';

vi.mock('./AnalystTargetChart', () => ({ AnalystTargetChart: ({ row }: any) => <div data-testid={`chart-${row.symbol}`} /> }));

type P = Record<string, any>;
const NODE = { fs: 'node:fs', path: 'node:path', url: 'node:url' };
const REAL: string = (globalThis as { process?: { env?: Record<string, string | undefined> } }).process?.env?.AT_REAL_PAYLOAD || '';

/** Every answer in the file, by name. */
async function answers(): Promise<[string, P][]> {
  const fs = await import(/* @vite-ignore */ NODE.fs);
  const path = await import(/* @vite-ignore */ NODE.path);
  const url = await import(/* @vite-ignore */ NODE.url);
  const here = path.dirname(url.fileURLToPath(import.meta.url));
  const file: string = REAL ? path.resolve(REAL) : path.resolve(here, '../../../backend/tests/fixtures/analyst_targets_served_2026_12_27.json');
  if (!fs.existsSync(file)) throw new Error(`analyst targets served payload not found: ${file}`);
  const j = JSON.parse(fs.readFileSync(file, 'utf8'));
  const out = (j.status ? [['served', j]] : Object.entries(j).filter(([, v]) => !!v && typeof v === 'object' && !!(v as P).status)) as [string, P][];
  if (out.length === 0) throw new Error(`no answer in ${file}`);
  return out;
}

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const flush = () => act(async () => { for (let i = 0; i < 10; i += 1) await Promise.resolve(); });
const click = async (el: HTMLElement) => { fireEvent.click(el); await flush(); };

async function mount(body: P) {
  const get = vi.fn(async (_u: RequestInfo | URL, _i?: RequestInit) => ({ ok: true, status: 200, json: async () => clone(body) }) as unknown as Response);
  vi.stubGlobal('fetch', get);
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=analyst_targets']}><AnalystTargetsTab /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.att-board[data-state="ready"]')).not.toBeNull());
  return { r, get };
}
/** Opens every folded section. */
async function openAll(r: Awaited<ReturnType<typeof mount>>['r'], p: P) {
  for (const s of p.sections) {
    const b = r.getByTestId(`att-fold-${s.key}`);
    if (b.getAttribute('aria-expanded') !== 'true') await click(b);
  }
}
const drawn = (el: HTMLElement) => Array.from(el.querySelectorAll('article')).map((a) => a.getAttribute('data-testid')!.slice('att-card-'.length));
const norm = (s: string | null | undefined) => (s ?? '').replace(/\s+/g, ' ');

const SECTION_KEYS = ['both_dates', 'action_old', 'copy_old', 'split_unverified'];
const VIEW_KEYS = ['pass', 'fail', 'pending', 'stale', 'unknown', 'all'];
const PAYLOAD_KEYS = ['status', 'reason', 'tab', 'label', 'display_only', 'headline', 'count_line', 'generated_at', 'base_built_at',
  'stale_build', 'session_close', 'action_feed_through', 'quotes', 'params', 'thresholds', 'bands', 'sorts', 'ratings', 'sections',
  'sales_views', 'sales_line', 'counts', 'rows', 'rows_max', 'truncated', 'quarantine', 'quarantine_more', 'scale_unverified',
  'scale_unverified_more', 'failed', 'failed_more', 'unpriced', 'unpriced_more', 'lookup', 'lines'];
const ROW_KEYS = ['symbol', 'name', 'section', 'band', 'price', 'target', 'math', 'rating', 'actions', 'basis', 'context', 'flags', 'chip', 'sales'];
/** [block, the keys the component reads there]. */
const BLOCK_KEYS: [string, string[]][] = [
  ['price', ['value', 'source', 'as_of', 'as_of_kind', 'text']],
  ['target', ['mean', 'median', 'low', 'high', 'source', 'fetched_day', 'fetched_age_days', 'provider_as_of', 'provider_as_of_text', 'coverage']],
  ['math', ['ratio', 'discount_pct', 'discount_text', 'upside_pct', 'midpoint']],
  ['rating', ['state', 'label', 'text']],
  ['actions', ['latest_single_firm_day', 'latest_single_firm_age_days', 'latest_single_firm', 'cuts', 'raises', 'rows', 'read_failed', 'text']],
  ['basis', ['state', 'reason', 'text', 'record_read_day']],
  ['context', ['market_cap', 'market_cap_as_of', 'avg_dollar_vol', 'liquidity_as_of', 'shares_yoy_pct', 'shares_yoy_reason', 'shares_filed']],
  ['sales', ['state', 'passed', 'pillar_passed', 'mark', 'score', 'tier', 'reason', 'yoy', 'weak_base', 'quarter', 'source', 'source_day', 'source_text', 'note']],
];
const BANNED = ['intrin' + 'sic', 'fair' + ' value', 'under' + 'valued', '\\bche' + 'ap', 'barg' + 'ain', 'A' + '\\+', 'boun' + 'ce', 'will' + ' reach',
  'like' + 'ly', 'hit' + ' rate', 'track' + ' record', 'curr' + 'ent target', 'fre' + 'sh target', 'confirmed' + ' split', 'consensus' + ' action',
  'Bonde' + ' score'];
const BANNED_RE = new RegExp(BANNED.join('|'), 'i');

afterEach(() => { cleanup(); vi.unstubAllGlobals(); try { localStorage.clear(); } catch { /* none */ } });

describe('🔭 Analyst Targets × the served fixture', () => {
  it('both sides agree on the shape', async () => {
    for (const [name, p] of await answers()) {
      for (const k of PAYLOAD_KEYS) expect(p, `${name}: payload key ${k}`).toHaveProperty(k);
      expect(p.status, name).toBe('ready');
      expect(p.tab).toBe('analyst_targets');
      expect(p.label).toBe(TAB_META.analyst_targets.label);
      expect(p.display_only).toBe(true);
      expect(p.sections.map((s: P) => s.key)).toEqual(SECTION_KEYS);
      expect(p.sales_views.map((s: P) => s.key)).toEqual(VIEW_KEYS);
      for (const s of p.sections) for (const k of ['label', 'count', 'shown', 'before_sales', 'hidden', 'empty']) expect(s, `${name}: section ${s.key}.${k}`).toHaveProperty(k);
      for (const row of p.rows) {
        for (const k of ROW_KEYS) expect(row, `${name}: ${row.symbol}.${k}`).toHaveProperty(k);
        for (const [b, keys] of BLOCK_KEYS) for (const k of keys) expect(row[b], `${name}: ${row.symbol}.${b}.${k}`).toHaveProperty(k);
      }
      expect(p.counts.thin, 'thin is unknown, never 0').toBeNull();
    }
  });

  it('ONE GET with no parameter; the four served sections in order, only the main list open; every row once, in served order', async () => {
    for (const [name, p] of await answers()) {
      const { r, get } = await mount(p);
      expect(get, name).toHaveBeenCalledTimes(1);
      expect(String(get.mock.calls[0][0]).endsWith(AT_TAB_PATH), name).toBe(true);
      const folds = p.sections.map((s: P) => r.getByTestId(`att-fold-${s.key}`));
      expect(folds.map((f: HTMLElement) => f.getAttribute('aria-expanded'))).toEqual(['true', 'false', 'false', 'false']);
      expect(folds.map((f: HTMLElement) => f.textContent!.slice(2))).toEqual(p.sections.map((s: P) => `${s.label} (${attSectionCount(s as any)})`));
      await openAll(r, p);
      for (const s of p.sections) {
        const want = p.rows.filter((x: P) => x.section === s.key).map((x: P) => x.symbol);
        expect(drawn(r.getByTestId(`att-section-${s.key}`)), `${name}: ${s.key}`).toEqual(want.slice(0, AT_CARD_PAGE));
      }
      expect(p.rows.every((x: P) => SECTION_KEYS.includes(x.section)), name).toBe(true);
      expect(get, name).toHaveBeenCalledTimes(1);
      cleanup();
    }
  });

  it('every row: the three dates apart, the unknown coverage text, the gap, the split check and the warnings, in the table', async () => {
    for (const [name, p] of await answers()) {
      const { r } = await mount(p);
      await openAll(r, p);
      await click(r.getByText('Table'));
      for (const row of p.rows) {
        const tr = r.getByTestId(`att-row-${row.symbol}`);
        const cell = (k: string) => norm(tr.querySelector(`[data-col="${k}"]`)!.textContent);
        expect(cell('copy'), name).toBe(attCopyText(row.target));
        expect(cell('consensus_date')).toBe(row.target.provider_as_of_text);
        expect(cell('consensus_date')).toContain('unknown');
        expect(cell('action')).toBe(attActionText(row.actions, row.target.fetched_day));
        expect(cell('coverage')).toBe(row.target.coverage.text);
        expect(cell('coverage')).toMatch(/^coverage unknown/);
        expect(row.target.coverage.target_n).toBeNull();
        expect(cell('discount')).toBe(row.math.discount_text);
        expect(cell('basis')).toBe(norm(row.basis.text));
        for (const f of row.flags) expect(cell('flags')).toContain(norm(f.text));
        expect(row.basis.state, `${row.symbol}: an unverified name only in its own section`).toBe(row.section === 'split_unverified' ? 'unverified' : 'ok');
      }
      cleanup();
    }
  });

  it('both held-out lists, each name with its served sentence; the price-scale one never says split', async () => {
    let split = 0; let scale = 0;
    for (const [, p] of await answers()) {
      const { r } = await mount(p);
      for (const x of p.quarantine) { split += 1; expect(norm(r.getByTestId(`att-quarantine-${x.symbol}`).textContent)).toContain(norm(x.text)); }
      for (const x of p.scale_unverified) {
        scale += 1;
        const text = norm(r.getByTestId(`att-scale-${x.symbol}`).textContent);
        expect(text).toContain(norm(x.text));
        expect(text).not.toMatch(/split/i);
      }
      const listed = new Set(p.rows.map((x: P) => x.symbol));
      for (const x of [...p.quarantine, ...p.scale_unverified]) expect(listed.has(x.symbol), `${x.symbol} is held out, never a row`).toBe(false);
      cleanup();
    }
    if (!REAL) { expect(split).toBeGreaterThan(0); expect(scale).toBeGreaterThan(0); }
  });
});

describe('the Bonde sales check × the served fixture', () => {
  it('the default view is Pass, its views and sentence are served, and it shows passes only', async () => {
    const all = await answers();
    const p = all.map(([, x]) => x).find((x) => x.params.sales === 'pass');
    if (REAL && !p) return;
    expect(p, 'the fixture carries the default (Pass) answer').toBeTruthy();
    const { r } = await mount(p!);
    expect(r.getByTestId('att-sales-pass').getAttribute('aria-pressed')).toBe('true');
    for (const v of p!.sales_views) expect(r.getByTestId(`att-sales-${v.key}`).textContent).toBe(`${v.label} (${attPair(v.count, v.split_unverified)})`);
    expect(r.getByTestId('att-sales-line').textContent).toBe(p!.sales_line);
    expect(p!.rows.every((x: P) => x.sales.state === 'pass' && x.sales.passed === true)).toBe(true);
  });

  it('each state on its card and row; ✓ only on a pass, ✗ only on a fail; a stale old pass says so without the tick', async () => {
    const seen = new Set<string>();
    let zero = 0;
    let weak = 0;
    for (const [name, p] of await answers()) {
      const extra = p.lookup?.state === 'row' && p.lookup.row ? [p.lookup.row] : [];
      for (const x of [...p.rows, ...extra]) seen.add(x.sales.state);
      const { r } = await mount(p);
      await openAll(r, p);
      const check = (el: HTMLElement, s: P, where: string) => {
        const text = norm(el.textContent);
        expect(el.querySelector('[data-sales]')!.getAttribute('data-sales'), where).toBe(s.state);
        expect(text, where).toContain(attSalesMark(s as any));
        if (s.state !== 'pass') expect(text, where).not.toContain('✓');
        if (s.state !== 'fail') expect(text, where).not.toContain('✗');
        /* No score on a stale row = its quarters were not confirmed: the server drops the old answer too. */
        if (s.state === 'stale' && s.pillar_passed === true && s.score !== null) expect(text, where).toContain('stale, was pass');
        if (s.weak_base) { weak += 1; expect(text, where).toContain(norm(s.note)); }
      };
      for (const el of Array.from(r.container.querySelectorAll('article'))) {
        const sym = el.getAttribute('data-testid')!.slice('att-card-'.length);
        const s = [...p.rows, ...extra].find((x: P) => x.symbol === sym)!.sales;
        check(within(el as HTMLElement).getByTestId(`att-sales-check-${sym}`), s, `${name}: ${sym} card`);
      }
      await click(r.getByText('Table'));
      for (const row of p.rows) {
        const tr = r.getByTestId(`att-row-${row.symbol}`);
        check(tr.querySelector('[data-col="sales_check"]') as HTMLElement, row.sales, `${name}: ${row.symbol} row`);
        const score = tr.querySelector('[data-col="sales_score"]')!.textContent;
        expect(score).toBe(attScore(row.sales.score));
        if (row.sales.score === 0) { zero += 1; expect(score).toBe('0/100'); }
        if (row.sales.score === null) expect(score).toBe('unknown');
        expect(norm(tr.querySelector('[data-col="sales_quarter"]')!.textContent)).toContain('filing date unknown');
      }
      cleanup();
    }
    if (!REAL) {
      expect([...seen].sort()).toEqual(['fail', 'pass', 'pending', 'stale', 'unknown']);
      expect(zero, 'a real score of 0').toBeGreaterThan(0);
      expect(weak, 'a pass on a very small year-ago quarter').toBeGreaterThan(0);
    }
  });

  it('a section the filter empties prints its served sentence and one button per hidden state', async () => {
    let emptied = 0;
    for (const [name, p] of await answers()) {
      const { r } = await mount(p);
      await openAll(r, p);
      for (const s of p.sections.filter((x: P) => x.count === 0)) {
        if (s.empty) expect(r.getByTestId(`att-empty-${s.key}`).textContent, `${name}: ${s.key}`).toBe(s.empty);
        if (s.hidden.length === 0) { expect(r.queryByTestId(`att-hidden-${s.key}`)).toBeNull(); continue; }
        emptied += 1;
        const buttons = within(r.getByTestId(`att-hidden-${s.key}`)).getAllByRole('button').map((b) => b.textContent);
        expect(buttons).toEqual([...s.hidden.map((h: P) => `Show ${h.count} ${h.label.toLowerCase()}`), 'Show all']);
      }
      cleanup();
    }
    if (!REAL) expect(emptied, 'the fixture has a section the sales filter empties').toBeGreaterThan(0);
  });
});

describe('NEGATIVES on the served fixture', () => {
  it('no FUD key or text, no null / NaN, no banned word (the served honesty line aside), no order control', async () => {
    for (const [name, p] of await answers()) {
      expect(JSON.stringify(p), name).not.toMatch(/fud/i);
      const { r } = await mount(p);
      await openAll(r, p);
      for (const view of ['Cards', 'Table']) {
        await click(r.getByText(view));
        const honesty = norm(p.lines.honesty);
        const text = norm(r.container.textContent);
        expect(text, name).toContain(honesty);
        expect(text).not.toMatch(/FUD/);
        expect(text).not.toMatch(/\b(NaN|undefined|null|Infinity)\b/);
        expect(text.replace(honesty, ' ').match(BANNED_RE), `${name}: ${view}`).toBeNull();
        for (const b of Array.from(r.container.querySelectorAll('button'))) expect(b.textContent).not.toMatch(/\b(enter|buy|sell|trade|refresh|alert|watch)\b/i);
      }
      cleanup();
    }
  });

  it('a drifted section key drops the row; a missing sales block reads unknown, never a pass', async () => {
    const found = (await answers()).find(([, x]) => x.rows.length > 0);
    expect(found).toBeTruthy();
    const p = found![1];
    const sym = p.rows[0].symbol as string;
    const drift = clone(p);
    drift.rows[0].section = 'renamed';
    const a = await mount(drift);
    await openAll(a.r, drift);
    await click(a.r.getByText('Table'));
    expect(a.r.queryByTestId(`att-row-${sym}`)).toBeNull();
    cleanup();
    const bare = clone(p);
    delete bare.rows[0].sales;
    const b = await mount(bare);
    await openAll(b.r, bare);
    await click(b.r.getByText('Table'));
    const cell = b.r.getByTestId(`att-row-${sym}`).querySelector('[data-col="sales_check"]')!;
    expect(cell.querySelector('[data-sales]')!.getAttribute('data-sales')).toBe('unknown');
    expect(cell.textContent).not.toMatch(/✓|pass/);
  });
});
