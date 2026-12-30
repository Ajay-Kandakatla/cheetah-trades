/* 🇯🇵 BNF 25-day dip tab (2026-12-10, bnftab spec §3.C.1 / §4.3, tests F1–F12). Ajay 2026-12-09: "can you back test
 * this strategey" · 2026-12-10: "Creat a new tab for BNF's strategy". 🔴 outside GG; a LEAD, not proven.
 * The component with fetch stubbed and payloads built inline (the §3.B.2 shape): ONE GET, the served sections in the
 * served order, rows in the served order (never re-sorted), the signal / 👀 columns built from the served thresholds,
 * "Signal close" (never "Entry"), the R/R header's served note, the fold (closed, headline visible, every served line
 * inside in order), the count line, the ETF / thin / gap marks, warming re-GETs, error states.
 * NEGATIVES throughout: null / NaN never printed, no banned word, no enter / buy / trade control, no house chip, no typed
 * rule number, an unknown section never shown, no gap mark on 0 / null / absent. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import BnfDipTab, {
  BD_WARM_TRIES, BNF_DIP_PATH, bdLineGroups, bdMonthDay, bdNum, bdPct, bdPrice, bdSections, bdTimes,
  type BdPayload, type BdRow,
} from './BnfDipTab';

/* The rows' analyst chips share one module-level 60 ms timer that outlives a test: its request landed in a later test's fetch
 * count now and then (2026-12-30). This file counts the table's own requests, so the chips read nothing here. */
vi.mock('../hooks/useAnalystTargets', () => ({ useAnalystTargets: () => ({ read: null, loaded: false, failed: false }) }));

const BANNED = [
  'b' + 'ounce', 'fake', 'rebound', 'will reverse', 'poised', 'expected to', 'likely to', 'potential to', "won't drop", 'predict',
];
const BANNED_RE = new RegExp(BANNED.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|'), 'i');

const NONE = {
  close: null, sma25: null, dev_pct: null, vol_x: null, wick_pct: null, entry: null, stop: null, target: null,
  risk_pct: null, reward_pct: null, reward_risk: null,
};
const row = (symbol: string, section: string, extra: Partial<BdRow> = {}): BdRow => ({
  symbol, name: `${symbol} Inc`, is_etf: false, section, as_of: '2026-12-09', ...NONE,
  liquid: true, missing_sessions: 0, ...extra,
});
const sig = (symbol: string, extra: Partial<BdRow>): BdRow => row(symbol, 'signal', extra);
const watch = (symbol: string, extra: Partial<BdRow>): BdRow => row(symbol, 'watch', extra);

const RR_NOTE = 'Reward ÷ risk to the served average (test note RR).';
const LINES = {
  honesty: 'LEAD, not proven (test honesty line).',
  rules: ['Rule one (test R1).', 'Rule two (test R2).', 'Rule three (test R3).', 'Rule four (test R4).',
    'Rule five (test R5).', 'Rule six (test R6).'],
  measured: Array.from({ length: 10 }, (_, i) => `Measured line ${i + 1} (test M${i + 1}).`),
  data: ['Data one (test D1).', 'Data two (test D2).', 'Data three (test D3).'],
  rr_note: RR_NOTE,
  source_url: 'https://www.youtube.com/watch?v=H82q1Dk1IjI',
};

const READY: BdPayload = {
  status: 'ready', tab: 'bnf_dip', label: '\u{1F1EF}\u{1F1F5} BNF 25-day dip', session: '2026-12-10',
  expected_as_of: '2026-12-09', built_at: '2026-12-10T06:12:00-05:00', stale_scan: false,
  scan_as_of: '2026-12-09T16:32:00-05:00', display_only: true,
  headline: '\u{1F534} Outside Gajjala — LEAD, not proven.',
  thresholds: { sma_n: 25, dev_min_pct: 20, vol_n: 20, vol_mult: 2, wick_min_pct: 50, min_bars: 45 },
  sections: [
    { key: 'signal', label: '✅ Signal candle (served S)', count: 2, empty: 'No signal candle (served empty S).' },
    { key: 'watch', label: '👀 under — no signal candle on this close (served W)', count: 3, empty: 'Nothing under (served empty W).' },
  ],
  counts: {
    universe: 2100, read: 2050, no_bars: 3, short: 4, stale: 2, suspect: 3, signal: 2, watch: 3, thin: 1, gappy: 6,
    gappy_listed: 1, unread_unnamed: 0,
  },
  lines: LINES,
  measured: { verdict: 'lead' },
  rerun: null,
  rows: [
    sig('AAA', { close: 4.12, sma25: 6.01, dev_pct: -31.45, vol_x: 3.21, wick_pct: 62.5, entry: 4.12, stop: 3.85,
      target: 6.01, risk_pct: 6.55, reward_pct: 45.87, reward_risk: 7 }),
    sig('BBB', { close: 0.5321, sma25: 0.6832, dev_pct: -22.1, vol_x: 2, wick_pct: 50, entry: 0.5321, stop: 0.4987,
      target: 0.6832, risk_pct: 6.28, reward_pct: 28.4, reward_risk: 4.52 }),
    watch('CCC', { close: 12.34, sma25: 20.63, dev_pct: -40.2, vol_x: 1.2, wick_pct: 30, is_etf: true }),
    watch('DDD', { close: 0.0812, sma25: 0.11, dev_pct: -25, vol_x: null, wick_pct: null, liquid: false }),
    watch('EEE', { close: 8.5, sma25: 10.8, dev_pct: -21.3, vol_x: 0.8, wick_pct: 12.5, missing_sessions: 2 }),
  ],
  unread: [
    { symbol: 'NOB', state: 'no_bars', reason: 'no bars' },
    { symbol: 'SHO', state: 'short', reason: '30 sessions — 45 needed' },
    { symbol: 'STL', state: 'stale', reason: 'last bar 2026-12-04' },
    { symbol: 'JMP', state: 'suspect', reason: '77.65 → 12.57 on 2026-10-01 (0.16× in one session)' },
  ],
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
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=bnf_dip']}><BnfDipTab /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.bd-board:not([data-state="loading"])')).not.toBeNull());
  return r;
}
const order = (c: HTMLElement) => Array.from(c.querySelectorAll('tbody tr')).map((tr) => tr.getAttribute('data-testid')!.slice(7));
const sectionOrder = (c: HTMLElement, key: string) =>
  Array.from(c.querySelectorAll(`[data-testid="bd-section-${key}"] tbody tr`)).map((tr) => tr.getAttribute('data-testid')!.slice(7));
const headers = (c: HTMLElement, key: string) =>
  Array.from(c.querySelectorAll(`[data-testid="bd-table-${key}"] thead th`)).map((th) => th.textContent || '');
const outsideFold = (c: HTMLElement): string => {
  const copy = c.cloneNode(true) as HTMLElement;
  copy.querySelectorAll('details').forEach((d) => d.remove());
  return copy.textContent || '';
};
/* tsc-safe source read (the OversoldTab.test precedent): no node types in the app tsconfig. */
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); try { localStorage.clear(); } catch { /* none */ } });

describe('🇯🇵 BNF dip — the table', () => {
  it('F1: ONE GET on the path (credentials, no-store); served labels + counts; rows in the served order', async () => {
    const f = stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    expect(f).toHaveBeenCalledTimes(1);
    expect(String(f.mock.calls[0][0])).toContain(BNF_DIP_PATH);
    expect(BNF_DIP_PATH).toBe('/chart-maps/bnf-dip');
    expect(f.mock.calls[0][1]).toMatchObject({ credentials: 'include', cache: 'no-store' });
    expect(r.getByTestId('bd-section-head-signal').textContent).toBe('✅ Signal candle (served S) (2)');
    expect(r.getByTestId('bd-section-head-watch').textContent).toBe('👀 under — no signal candle on this close (served W) (3)');
    expect(order(r.container)).toEqual(['AAA', 'BBB', 'CCC', 'DDD', 'EEE']);
    expect(sectionOrder(r.container, 'signal')).toEqual(['AAA', 'BBB']);
    expect(sectionOrder(r.container, 'watch')).toEqual(['CCC', 'DDD', 'EEE']);
    const secs = Array.from(r.container.querySelectorAll('section')).map((s) => s.getAttribute('data-testid'));
    expect(secs).toEqual(['bd-section-signal', 'bd-section-watch']);
  });

  it('F1: NEGATIVE never re-sorted — a shuffled served order is shown as served; sections follow the served order', async () => {
    const p = clone(READY);
    p.rows = [p.rows[1], p.rows[0], p.rows[4], p.rows[2], p.rows[3]];
    p.sections = [p.sections![1], p.sections![0]];
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    expect(sectionOrder(r.container, 'signal')).toEqual(['BBB', 'AAA']);
    expect(sectionOrder(r.container, 'watch')).toEqual(['EEE', 'CCC', 'DDD']);
    const secs = Array.from(r.container.querySelectorAll('section')).map((s) => s.getAttribute('data-testid'));
    expect(secs).toEqual(['bd-section-watch', 'bd-section-signal']);
  });

  it('F1: every served number reaches the DOM in the §3.C.1 format', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    const t = (id: string) => r.getByTestId(id).textContent;
    expect(t('bd-dev-AAA')).toBe('-31.45%');
    expect(t('bd-volx-AAA')).toBe('3.21×');
    expect(t('bd-wick-AAA')).toBe('62.50%');
    expect(t('bd-entry-AAA')).toBe('4.12');
    expect(t('bd-stop-AAA')).toBe('3.85');
    expect(t('bd-target-AAA')).toBe('6.01');
    expect(t('bd-risk-AAA')).toBe('6.55%');
    expect(t('bd-reward-AAA')).toBe('+45.87%');
    expect(t('bd-rr-AAA')).toBe('7.00');
    expect(t('bd-entry-BBB')).toBe('0.5321');   // under $1 → 4 decimals
    expect(t('bd-stop-BBB')).toBe('0.4987');
    expect(t('bd-target-BBB')).toBe('0.6832');
    expect(t('bd-dev-BBB')).toBe('-22.10%');
    expect(t('bd-volx-BBB')).toBe('2.00×');
    expect(t('bd-wick-BBB')).toBe('50.00%');
    expect(t('bd-reward-BBB')).toBe('+28.40%');
    expect(t('bd-rr-BBB')).toBe('4.52');
    expect(t('bd-close-CCC')).toBe('12.34');
    expect(t('bd-close-DDD')).toBe('0.0812');
    expect(t('bd-dev-CCC')).toBe('-40.20%');
    expect(t('bd-volx-CCC')).toBe('1.20×');
    expect(t('bd-wick-EEE')).toBe('12.50%');
  });

  it('F2: signal columns incl. "Signal close"; 👀 rows carry none of them; NEGATIVE: no header reads "Entry"', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    expect(headers(r.container, 'signal')).toEqual(
      ['Symbol', 'Under 25-day %', 'Vol ×', 'Wick %', 'Signal close', 'Stop', 'Target', 'Risk %', 'Reward %', 'R/R']);
    expect(headers(r.container, 'watch')).toEqual(['Symbol', 'Under 25-day %', 'Vol ×', 'Wick %', 'Last']);
    for (const s of ['CCC', 'DDD', 'EEE']) {
      for (const k of ['entry', 'stop', 'target', 'risk', 'reward', 'rr']) expect(r.queryByTestId(`bd-${k}-${s}`)).toBeNull();
    }
    for (const s of ['AAA', 'BBB']) expect(r.queryByTestId(`bd-close-${s}`)).toBeNull();
    const all = Array.from(r.container.querySelectorAll('th')).map((th) => (th.textContent || '').trim());
    expect(all.some((h) => /^entry$/i.test(h) || /\bentry\b/i.test(h))).toBe(false);
  });

  it("F2: the R/R header's title and aria-label = the served rr_note; NEGATIVE: rr_note null → neither attribute", async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    const rr = r.getByTestId('bd-th-signal-rr');
    expect(rr.getAttribute('title')).toBe(RR_NOTE);
    expect(rr.getAttribute('aria-label')).toBe(RR_NOTE);
    for (const th of Array.from(r.container.querySelectorAll('th'))) {
      if (th !== rr) { expect(th.hasAttribute('title')).toBe(false); expect(th.hasAttribute('aria-label')).toBe(false); }
    }
    cleanup();
    const p = clone(READY);
    p.lines = { ...p.lines, rr_note: null };
    stub(() => ({ ok: true, body: p }));
    const r2 = await mount();
    const rr2 = r2.getByTestId('bd-th-signal-rr');
    expect(rr2.hasAttribute('title')).toBe(false);
    expect(rr2.hasAttribute('aria-label')).toBe(false);
  });

  it('F3: fold CLOSED by default, headline visible; honesty → rules → measured → data inside in order; the source link', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    const d = r.getByTestId('bd-note') as HTMLDetailsElement;
    expect(d.tagName).toBe('DETAILS');
    expect(d.open).toBe(false);
    expect(d.querySelector('summary')!.textContent).toContain(READY.headline!);
    const want = [LINES.honesty, ...LINES.rules, ...LINES.measured, ...LINES.data];
    const got = Array.from(d.querySelectorAll('p.bd-line[data-line]')).map((p) => p.textContent);
    expect(got).toEqual(want);
    const keys = Array.from(d.querySelectorAll('p.bd-line[data-line]')).map((p) => p.getAttribute('data-line'));
    expect(keys.indexOf('rules')).toBeGreaterThan(keys.indexOf('honesty'));
    expect(keys.indexOf('measured')).toBeGreaterThan(keys.lastIndexOf('rules'));
    expect(keys.indexOf('data')).toBeGreaterThan(keys.lastIndexOf('measured'));
    const outside = outsideFold(r.container);
    for (const s of want) expect(outside).not.toContain(s);
    expect(outside).not.toContain(RR_NOTE);
    const a = r.getByTestId('bd-source').querySelector('a')!;
    expect(d.contains(a)).toBe(true);
    expect(a.getAttribute('href')).toBe(LINES.source_url);
    expect(a.getAttribute('target')).toBe('_blank');
    expect(a.getAttribute('rel')).toBe('noopener noreferrer');
  });

  it('F3: the unread names sit inside the fold, grouped by state in order, each with its served reason; +N more', async () => {
    const p = clone(READY);
    p.counts = { ...p.counts, unread_unnamed: 7 };
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    const d = r.getByTestId('bd-note');
    const groups = Array.from(d.querySelectorAll('.bd-unread-group')).map((g) => g.getAttribute('data-testid'));
    expect(groups).toEqual(['bd-unread-no_bars', 'bd-unread-short', 'bd-unread-stale', 'bd-unread-suspect']);
    expect(r.getByTestId('bd-unread-no_bars').textContent).toContain('No cached bars');
    expect(r.getByTestId('bd-unread-short').textContent).toContain('Too few sessions');
    expect(r.getByTestId('bd-unread-short-SHO').textContent).toBe('SHO — 30 sessions — 45 needed');
    expect(r.getByTestId('bd-unread-stale').textContent).toContain('Bars end before the last session');
    expect(r.getByTestId('bd-unread-suspect').textContent).toContain('One-session price jump');
    expect(r.getByTestId('bd-unread-more').textContent).toBe('+7 more');
    expect(d.contains(r.getByTestId('bd-unread-more'))).toBe(true);
    expect(outsideFold(r.container)).not.toContain('SHO');
  });

  it('F3: NEGATIVE no "+N more" when unread_unnamed is 0; no source line when source_url is missing', async () => {
    const p = clone(READY);
    p.lines = { ...p.lines, source_url: null };
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    expect(r.queryByTestId('bd-unread-more')).toBeNull();
    expect(r.queryByTestId('bd-source')).toBeNull();
  });

  it('F4: head line = counts and the as-of date only, outside the fold', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    const head = r.getByTestId('bd-head');
    expect(head.textContent).toBe('✅ 2 · 👀 3 · closes through 12-09 · 12 not read');
    expect(r.getByTestId('bd-note').contains(head)).toBe(false);
  });

  it('F4: NEGATIVE " · N not read" is absent when no_bars + short + stale + suspect is 0', async () => {
    const p = clone(READY);
    p.counts = { ...p.counts, no_bars: 0, short: 0, stale: 0, suspect: 0 };
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    expect(r.queryByTestId('bd-not-read')).toBeNull();
    expect(r.getByTestId('bd-head').textContent).toBe('✅ 2 · 👀 3 · closes through 12-09');
  });

  it('F5: headers come from the served thresholds — a changed sma_n moves the header', async () => {
    const p = clone(READY);
    p.thresholds = { ...p.thresholds, sma_n: 30 };
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    expect(headers(r.container, 'signal')[1]).toBe('Under 30-day %');
    expect(headers(r.container, 'watch')[1]).toBe('Under 30-day %');
    expect(r.container.textContent).not.toContain('25-day');
  });

  it('F5: NEGATIVE no sma_n served → no typed number in the header', async () => {
    const p = clone(READY);
    p.thresholds = {};
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    expect(headers(r.container, 'signal')[1]).toBe('Under the average %');
  });

  it('stale_scan: a notice OUTSIDE the fold, rows still shown; NEGATIVE: no notice when false', async () => {
    const p = { ...clone(READY), stale_scan: true };
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    const n = r.getByTestId('bd-stale-scan');
    expect(r.getByTestId('bd-note').contains(n)).toBe(false);
    expect(order(r.container)).toHaveLength(5);
    cleanup();
    stub(() => ({ ok: true, body: READY }));
    const r2 = await mount();
    expect(r2.queryByTestId('bd-stale-scan')).toBeNull();
  });
});

describe('🇯🇵 BNF dip — NEGATIVES', () => {
  it('F6: null / NaN / missing numbers print "—"; no NaN, undefined, null or Infinity anywhere', async () => {
    const p = clone(READY) as any;
    p.rows = [
      sig('JNK', { dev_pct: NaN as any, vol_x: Infinity as any, wick_pct: undefined as any, entry: null, stop: NaN as any,
        target: undefined as any, risk_pct: null, reward_pct: -Infinity as any, reward_risk: NaN as any }),
      watch('JNW', { close: NaN as any, dev_pct: null, vol_x: undefined as any, wick_pct: null }),
    ];
    p.counts = { signal: NaN, watch: undefined, no_bars: Infinity, short: null };
    p.sections = [{ key: 'signal', label: 'S', count: NaN, empty: null }, { key: 'watch', label: 'W', count: null, empty: null }];
    p.expected_as_of = undefined;
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => p }) as unknown as Response));
    const r = await mount();
    const text = r.container.textContent || '';
    expect(text).not.toMatch(/NaN|undefined|null|Infinity/);
    for (const k of ['dev', 'volx', 'wick', 'entry', 'stop', 'target', 'risk', 'reward', 'rr']) {
      expect(r.getByTestId(`bd-${k}-JNK`).textContent).toBe('—');
    }
    for (const k of ['dev', 'volx', 'wick', 'close']) expect(r.getByTestId(`bd-${k}-JNW`).textContent).toBe('—');
    expect(r.getByTestId('bd-head').textContent).toBe('✅ — · 👀 —');
  });

  it('F7: an empty section prints its served empty string, no table for it', async () => {
    const p = clone(READY);
    p.rows = p.rows.filter((x) => x.section === 'watch');
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    expect(r.getByTestId('bd-empty-signal').textContent).toBe('No signal candle (served empty S).');
    expect(r.queryByTestId('bd-table-signal')).toBeNull();
    expect(r.getByTestId('bd-table-watch')).not.toBeNull();
    expect(r.queryByTestId('bd-empty-watch')).toBeNull();
  });

  it('F7: both empty → both served strings, no table at all', async () => {
    const p = { ...clone(READY), rows: [] };
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    expect(r.getByTestId('bd-empty-signal').textContent).toBe('No signal candle (served empty S).');
    expect(r.getByTestId('bd-empty-watch').textContent).toBe('Nothing under (served empty W).');
    expect(r.container.querySelector('table')).toBeNull();
  });

  it('F9: a row whose section is unknown is not shown; an unknown served section is not laid out', async () => {
    const p = clone(READY);
    p.rows = [...p.rows, row('ZZZ', 'later', { dev_pct: -50 }), row('YYY', '' as any, { dev_pct: -45 })];
    p.sections = [...p.sections!, { key: 'later', label: 'Later (unknown)', count: 1, empty: 'x' }];
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    expect(r.queryByTestId('bd-row-ZZZ')).toBeNull();
    expect(r.queryByTestId('bd-row-YYY')).toBeNull();
    expect(r.queryByTestId('bd-section-later')).toBeNull();
    expect(r.container.textContent).not.toContain('Later (unknown)');
    expect(order(r.container)).toEqual(['AAA', 'BBB', 'CCC', 'DDD', 'EEE']);
  });

  it("F9: a row whose as_of differs from expected_as_of shows its own date; NEGATIVE the others show none", async () => {
    const p = clone(READY);
    p.rows[2] = { ...p.rows[2], as_of: '2026-12-08' };
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    expect(r.getByTestId('bd-asof-CCC').textContent).toBe(' 12-08');
    expect(r.getByTestId('bd-row-CCC').querySelector('.bd-sym')!.contains(r.getByTestId('bd-asof-CCC'))).toBe(true);
    for (const s of ['AAA', 'BBB', 'DDD', 'EEE']) expect(r.queryByTestId(`bd-asof-${s}`)).toBeNull();
  });

  it('F10: no enter / buy / trade control, no house chip / toggle, no banned word in the DOM', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    expect(r.container.textContent || '').not.toMatch(BANNED_RE);
    expect(r.container.querySelectorAll('button')).toHaveLength(0);
    const controls = Array.from(r.container.querySelectorAll('button, a')).map((e) => e.textContent || '');
    expect(controls.length).toBeGreaterThan(4);
    for (const t of controls) expect(t).not.toMatch(/enter|buy|trade/i);
    expect(r.container.querySelector('.cm-tile, .cm-grid, .cm-rules, .cm-enterable-bar, .gc-chip')).toBeNull();
    expect(r.container.querySelectorAll('[aria-sort="ascending"], [aria-sort="descending"]')).toHaveLength(0);
  });

  it('F10 / F5 / F12: the component source — header phrases; NEGATIVE no house chip, no banned word, no typed rule number, no study word', async () => {
    const src = await readSource('src/components/BnfDipTab.tsx');
    expect(src).toContain('No house chips on this tab');
    expect(src).toContain('the served deviation order orders this table');
    expect(src).toContain('Signal close');
    expect(src).not.toMatch(/>\s*Entry\s*</);
    expect(src).not.toContain('<GrowthChip');
    expect(src).not.toContain('<ExplosiveFirstToggle');
    expect(src).not.toMatch(BANNED_RE);
    expect(src).not.toMatch(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/);
    for (const lit of ['20%', '2×', '50%', '25-day']) expect(src).not.toContain(lit);
    expect(src).not.toMatch(/\b(20|25|45|50|60)\b/);
    for (const w of ['draw', 'missing session', 'spans zero']) expect(src.toLowerCase()).not.toContain(w);
  });

  it('F11: ETF, thin and gap marks only on the rows that carry the flag; the gap title holds the served counts', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    expect(r.getByTestId('bd-etf-CCC').textContent).toBe(' ETF');
    expect(r.getByTestId('bd-thin-DDD').textContent).toBe(' thin');
    const gap = r.getByTestId('bd-gap-EEE');
    expect(gap.textContent).toBe(' gap');
    expect(gap.getAttribute('title')).toBe('2 of its last 45 sessions have no bar');
    expect(gap.className).toContain('bd-muted');
    for (const s of ['AAA', 'BBB', 'DDD', 'EEE']) expect(r.queryByTestId(`bd-etf-${s}`)).toBeNull();
    for (const s of ['AAA', 'BBB', 'CCC', 'EEE']) expect(r.queryByTestId(`bd-thin-${s}`)).toBeNull();
    for (const s of ['AAA', 'BBB', 'CCC', 'DDD']) expect(r.queryByTestId(`bd-gap-${s}`)).toBeNull();
  });

  it('F11: NEGATIVE missing_sessions 0 / null / absent → no gap mark; liquid null → no thin mark; is_etf null → no ETF', async () => {
    const p = clone(READY);
    const { missing_sessions: _drop, ...absent } = p.rows[0];
    p.rows = [
      absent as BdRow,
      { ...p.rows[1], missing_sessions: null, liquid: null, is_etf: null },
      { ...p.rows[2], missing_sessions: 0, is_etf: false },
    ];
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    expect(r.container.querySelector('[data-testid^="bd-gap-"]')).toBeNull();
    expect(r.container.querySelector('[data-testid^="bd-thin-"]')).toBeNull();
    expect(r.container.querySelector('[data-testid^="bd-etf-"]')).toBeNull();
  });

  it('F11: a gap mark with no served min_bars still prints its count, never a typed length', async () => {
    const p = clone(READY);
    p.thresholds = { ...p.thresholds, min_bars: undefined };
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    expect(r.getByTestId('bd-gap-EEE').getAttribute('title')).toBe('2 of its last sessions have no bar');
  });

  it('F12: served lines as given — 10 measured strings show 10, in order', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    const m = Array.from(r.container.querySelectorAll('p.bd-line[data-line="measured"]')).map((p) => p.textContent);
    expect(m).toEqual(LINES.measured);
  });

  it('F12: the single "has not been run" line shows as the last measured line', async () => {
    const p = clone(READY);
    const notRun = 'The re-run (served test line) has not been run.';
    p.lines = { ...p.lines, measured: [...LINES.measured.slice(0, 7), notRun] };
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    const m = Array.from(r.container.querySelectorAll('p.bd-line[data-line="measured"]')).map((x) => x.textContent);
    expect(m).toHaveLength(8);
    expect(m[m.length - 1]).toBe(notRun);
  });
});

describe('🇯🇵 BNF dip — loading states', () => {
  it('F8: warming → re-GET after the served retry_sec; stops after BD_WARM_TRIES re-GETs', async () => {
    vi.useFakeTimers();
    const f = stub(() => ({ ok: true, body: { status: 'warming', retry_sec: 5, rows: [] } }));
    const r = render(<MemoryRouter><BnfDipTab /></MemoryRouter>);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(f).toHaveBeenCalledTimes(1);
    expect(r.container.querySelector('.bd-board')!.getAttribute('data-state')).toBe('warming');
    expect(r.getByTestId('bd-warming').textContent).toBe('Building the BNF dip table…');
    await act(async () => { await vi.advanceTimersByTimeAsync(4_900); });
    expect(f).toHaveBeenCalledTimes(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(200); });
    expect(f).toHaveBeenCalledTimes(2);
    for (let i = 0; i < BD_WARM_TRIES + 5; i++) {
      await act(async () => { await vi.advanceTimersByTimeAsync(5_000); });
    }
    expect(f).toHaveBeenCalledTimes(BD_WARM_TRIES + 1);
    expect(r.getByTestId('bd-warming').textContent).toContain('Still building');
  });

  it('F8: warming then ready — the table shows and polling stops', async () => {
    vi.useFakeTimers();
    let n = 0;
    const f = stub(() => { n += 1; return { ok: true, body: n === 1 ? { status: 'warming', retry_sec: 3, rows: [] } : READY }; });
    const r = render(<MemoryRouter><BnfDipTab /></MemoryRouter>);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    await act(async () => { await vi.advanceTimersByTimeAsync(3_000); });
    expect(f).toHaveBeenCalledTimes(2);
    expect(order(r.container)).toHaveLength(5);
    await act(async () => { await vi.advanceTimersByTimeAsync(120_000); });
    expect(f).toHaveBeenCalledTimes(2);
  });

  it('F8: NEGATIVE ready is never polled', async () => {
    vi.useFakeTimers();
    const f = stub(() => ({ ok: true, body: READY }));
    render(<MemoryRouter><BnfDipTab /></MemoryRouter>);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    await act(async () => { await vi.advanceTimersByTimeAsync(600_000); });
    expect(f).toHaveBeenCalledTimes(1);
  });

  it('F8: NEGATIVE warming without a usable retry_sec → no re-GET', async () => {
    vi.useFakeTimers();
    const f = stub(() => ({ ok: true, body: { status: 'warming', retry_sec: 0, rows: [] } }));
    const r = render(<MemoryRouter><BnfDipTab /></MemoryRouter>);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    await act(async () => { await vi.advanceTimersByTimeAsync(120_000); });
    expect(f).toHaveBeenCalledTimes(1);
    expect(r.getByTestId('bd-warming').textContent).toContain('Still building');
  });

  it('F8: error status → the served reason, no table', async () => {
    stub(() => ({ ok: true, body: { status: 'error', reason: 'frames read failed (test)', rows: [] } }));
    const r = await mount();
    expect(r.getByTestId('bd-error').textContent).toBe('Could not build the BNF dip table. frames read failed (test)');
    expect(r.container.querySelector('table')).toBeNull();
  });

  it('F8: NEGATIVE HTTP failure / non-JSON / unknown status / rejected fetch → the failed line, no table', async () => {
    const cases: Array<() => void> = [
      () => stub(() => ({ ok: false, status: 503 })),
      () => vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => { throw new SyntaxError('x'); } }) as unknown as Response)),
      () => stub(() => ({ ok: true, body: { status: 'later', rows: [] } })),
      () => stub(() => ({ ok: true, body: 'not an object' })),
      () => vi.stubGlobal('fetch', vi.fn(async () => { throw new Error('offline'); })),
    ];
    for (const set of cases) {
      set();
      const r = await mount();
      expect(r.container.querySelector('.bd-board')!.getAttribute('data-state')).toBe('error');
      expect(r.container.textContent).toBe('Could not load the BNF dip table.');
      cleanup();
      vi.unstubAllGlobals();
    }
  });
});

describe('🇯🇵 BNF dip — pure helpers', () => {
  it('bdPrice: 2 decimals at $1 and over, 4 below; NEGATIVE junk → "—"', () => {
    expect(bdPrice(1)).toBe('1.00');
    expect(bdPrice(12.3456)).toBe('12.35');
    expect(bdPrice(0.99994)).toBe('0.9999');
    expect(bdPrice(0.0812)).toBe('0.0812');
    for (const v of [null, undefined, NaN, Infinity, '4.1', {}]) expect(bdPrice(v)).toBe('—');
  });
  it('bdPct: plus only when asked and positive; bdTimes; bdNum; NEGATIVE junk → "—"', () => {
    expect(bdPct(-31.454)).toBe('-31.45%');
    expect(bdPct(6.55)).toBe('6.55%');
    expect(bdPct(45.87, true)).toBe('+45.87%');
    expect(bdPct(0, true)).toBe('0.00%');
    expect(bdPct(-2, true)).toBe('-2.00%');
    expect(bdTimes(2.345)).toBe('2.35×');
    expect(bdNum(7)).toBe('7.00');
    for (const v of [null, undefined, NaN, -Infinity]) {
      expect(bdPct(v)).toBe('—');
      expect(bdTimes(v)).toBe('—');
      expect(bdNum(v)).toBe('—');
    }
  });
  it('bdMonthDay; NEGATIVE junk → null', () => {
    expect(bdMonthDay('2026-12-09')).toBe('12-09');
    expect(bdMonthDay('2026-12-09T16:32:00-05:00')).toBe('12-09');
    for (const v of [null, undefined, '', '12/09/2026', 5]) expect(bdMonthDay(v)).toBeNull();
  });
  it('bdSections: served order, known keys once; NEGATIVE unknown / duplicate / junk dropped', () => {
    const s = bdSections([
      { key: 'watch', label: 'W', count: 3, empty: 'e' }, { key: 'signal', label: 'S', count: NaN },
      { key: 'watch', label: 'dup' }, { key: 'later', label: 'L' }, null, 'x', { label: 'no key' },
    ]);
    expect(s).toEqual([
      { key: 'watch', label: 'W', count: 3, empty: 'e' }, { key: 'signal', label: 'S', count: null, empty: null },
    ]);
    expect(bdSections(undefined)).toEqual([]);
  });
  it('bdLineGroups: honesty → rules → measured → data; NEGATIVE rr_note / source_url and junk are not fold lines', () => {
    const g = bdLineGroups({ data: ['d'], measured: ['m', 3, null], rules: ['r'], honesty: 'h', rr_note: 'rr', source_url: 'u' });
    expect(g).toEqual([
      { key: 'honesty', text: 'h' }, { key: 'rules', text: 'r' }, { key: 'measured', text: 'm' }, { key: 'data', text: 'd' },
    ]);
    expect(bdLineGroups(null)).toEqual([]);
    expect(bdLineGroups(['x'])).toEqual([]);
  });
});

it('independent coverage and recovered watches display separately without trade controls', async () => {
  const p = clone(READY);
  p.counts = { ...p.counts, recovered: 1 };
  p.coverage = { cached_symbols: 3000, eligible: 2500, unknown_type: 50, excluded_type: 450,
    reference_without_cache: 1500, type_as_of: '2026-12-08', type_complete: false };
  p.sections!.push({ key: 'recovered', label: 'Recently recovered — watch only', count: 1 });
  p.rows.push(row('REC', 'recovered', { close: 3.50, dev_pct: -14.6, last_dip_as_of: '2026-12-08', last_dip_dev_pct: -27.3 }));
  stub(() => ({ ok: true, body: p }));
  const r = await mount();
  expect(r.getByTestId('bd-coverage').textContent).toContain('450 other types excluded, 50 unknown');
  expect(r.getByTestId('bd-coverage').textContent).toContain('(partial) (stale)');
  expect(r.getByTestId('bd-head').textContent).toContain('Recovered 1');
  expect(sectionOrder(r.container, 'recovered')).toEqual(['REC']);
  expect(r.getByTestId('bd-lastdip-REC').textContent).toBe('2026-12-08');
  expect(r.getByTestId('bd-lastdipdev-REC').textContent).toBe('-27.30%');
  expect(r.queryByTestId('bd-entry-REC')).toBeNull();
  expect(r.queryByTestId('bd-stop-REC')).toBeNull();
});
