import { act, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import hand from './__fixtures__/gajjala_board_2026_10_13.json';
import { GGC_PATH, GGC_STRETCH_ORDER } from '../lib/gajjalaCardView';
import { GG_PAST_APLUS_SUB, criteriaText } from '../lib/gajjala';
import { resetGgFold } from '../lib/ggFold';

/* 🅰️ 2026-12-14 (spec lukaplus §3.4 / §4 fe-page) — the REAL GajjalaBoard locked to the past_aplus sub (the 12-13 harness,
 * copied) with another A+ system's names on the page: the served source chip is the FIRST chip of every card's chips row
 * (served text, served hover); the other system's fold sits under today's fold, after the card grid, outside the ⓘ fold;
 * the panel's two served source lines sit inside the closed ⓘ fold. Payloads hand-built from the frozen keys — every word a
 * served stand-in, no quote typed. NEGATIVES: a tile with no served src_text → no chip and the chips row as today; the 12-13
 * real fixture (no other system) → no new node anywhere; the board source holds ONE import and ONE JSX line of the chip,
 * first in the row; the real be-page payload (__fixtures__/gajjala_past_aplus_luk_2026_12_14.json) through the real board —
 * reported PENDING (skipped) while be-page has not written it; never hand-typed, never edited here. UNMEASURED. */

vi.mock('../lib/eventBus', () => ({ subscribe: () => () => undefined }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
vi.mock('../lib/ggwFrames', async (orig) => (await import('../test/ggcFramesLegacy')).ggcFramesLegacy(orig));
vi.mock('./PatternChart', async (importOriginal) => {
  const m: any = await importOriginal();
  return {
    ...m,
    PatternChart: (props: any) => (props.chartOnly
      ? <div data-testid="frame-chart" data-bars={props.tile.bars.length} />
      : <div data-testid={`chart-${props.tile.symbol}`} />),
  };
});
vi.mock('./GrowthChip', () => ({ GrowthChip: () => <span /> }));
vi.mock('./ShortInterestChip', () => ({ ShortInterestChip: () => <span /> }));
vi.mock('./ExplosiveChip', () => ({ ExplosiveChip: () => <span /> }));
vi.mock('./EnterableChip', () => ({ EnterableChip: () => <span /> }));
vi.mock('./RulesInfo', () => ({ RulesInfo: () => <span /> }));
vi.mock('./GgTapeTags', () => ({
  GgTapeTags: ({ symbol, form, testid }: any) => <span data-testid={testid ?? `tt-${symbol}`} data-form={form} />,
}));
vi.mock('./GgWatchButton', () => ({
  GgWatchButton: ({ symbol }: any) => <button type="button" data-testid={`ggw-card-btn-${symbol}`}>w</button>,
}));
vi.mock('../hooks/useBounceRoom', () => ({
  useBounceRoom: () => ({ map: new Map(), payload: null, loading: false, error: null, pending: 0 }),
}));

import GajjalaBoard from './GajjalaBoard';

async function readSource(rel: string): Promise<string | null> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  const p = `${root}/${rel}`;
  return fs.existsSync(p) ? fs.readFileSync(p, 'utf8') : null;
}
const REAL_1213 = 'src/components/__fixtures__/gajjala_past_aplus_2026_12_13.json';
const REAL_LUK = 'src/components/__fixtures__/gajjala_past_aplus_luk_2026_12_14.json';

const HAND: Record<string, any> = (hand as any).boards;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));

/* the served card order (the FE sorts nothing) — CABO first by the previous day's activity in the spec's 12-11 facts */
const CARDS = ['CABO', 'SFIX', 'ELPW', 'EVRL'];
const PILL: Record<string, string> = {
  CABO: '🎯 +28% from A+ · Fri 12/4', SFIX: '🎯 +40% from A+ · Mon 12/7', ELPW: '🎯 A+ · Tue 12/8 · not measured yet',
  EVRL: '🎯 +12% from A+ · Thu 12/10 · 3 A+',
};
const PTAG_ROW = 'A+ day Fri 12/4: served words';

function crit(sym: string): any[] {
  const n = sym === 'EVRL' ? 3 : 1;
  const rows: any[] = [];
  for (let i = 1; i <= n; i += 1) {
    rows.push({ key: `aplus_${i}`, label: '🎯 A+', value: `${sym} ring ${i} served`, need: '', ok: true });
  }
  rows.push({ key: 'activity', label: 'activity Thu 12/11', value: `${sym} activity served`, need: '', ok: null });
  rows.push({ key: 'ptag', label: '🅿️ premarket vs float', value: `${sym} ${PTAG_ROW}`, need: '', ok: null });
  return rows;
}

const QUIET = [
  { symbol: 'AXG', href: '/sepa/AXG?tab=supply', text: 'AXG served list words', ptag_text: 'AXG served p words', why: 'no_chart' },
  { symbol: 'LAES', href: '/sepa/LAES?tab=supply', text: 'LAES served list words', ptag_text: null, why: 'no_chart' },
];

const BLOCK = {
  title: 'served title', window_text: 'served window', day_text: 'served day', counts_text: 'served counts',
  order_note: 'served order', rule_label: 'served rule label', rule_text: 'served rule text', shown_text: null,
  notes_fault_text: null, ptag_note: 'served p note', empty_text: null, quiet_summary: 'served quiet summary',
  quiet_open: false, quiet: QUIET, n: 6, n_cards: 4, n_over: 0, day: '2026-12-11', window_from: '2026-11-30',
  window_to: '2026-12-11',
};

function paBoard(over: Record<string, any> = {}, tiles = CARDS): any {
  const b = clone(HAND.bull_flag);
  b.sub = 'past_aplus';
  b.sub_resolved_from = 'param';
  b.empty_note = null;
  b.tiles = tiles.map((s, i) => {
    const t = clone(HAND.bull_flag.tiles[i % HAND.bull_flag.tiles.length]);
    t.symbol = s;
    t.href = `/sepa/${s}?tab=supply`;
    t.gajjala = { ...t.gajjala, setup: 'past_aplus', state: 'past_aplus', state_label: PILL[s] ?? `${s} pill`, criteria: crit(s),
                  missed: [], unjudged: [], plan_text: null };
    return t;
  });
  b.past_aplus = clone(BLOCK);
  return { ...b, ...over };
}

function payload(sym: string) {
  return {
    state: 'ok', symbol: sym, session: '2026-12-11', is_today: true, in_window: true, as_of_et: '10:30', stale: false,
    text: null, frames: GGC_STRETCH_ORDER.map((tf) => ({ tf, label: tf, tile: { symbol: sym, bars: [] }, axis: null })),
  };
}

let boardFor: (sub: string | null) => any = () => paBoard();
const fetchMock = vi.fn(async (url: string, _init?: RequestInit) => {
  const u = new URL(String(url), 'http://x');
  if (u.pathname.startsWith(GGC_PATH + '/')) {
    const sym = decodeURIComponent(u.pathname.slice(GGC_PATH.length + 1));
    return { ok: true, status: 200, json: async () => payload(sym) };
  }
  if (u.pathname.endsWith('/scan')) return { ok: true, status: 200, json: async () => ({ state: 'closed', latest_at: null, text: 'served closed line' }) };
  if (/\/chart-maps\/gajjala(-1m|-audited)?$/.test(u.pathname)) {
    return { ok: true, status: 200, json: async () => boardFor(u.searchParams.get('sub')) };
  }
  return { ok: true, status: 200, json: async () => ({}) };
});

function mem(seed: Record<string, string> = {}) {
  const m = new Map<string, string>(Object.entries(seed));
  return {
    m,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(),
  };
}

const LOC = { search: '' };
function Probe() { LOC.search = useLocation().search; return null; }

async function mount(opts: { lock?: boolean; url?: string } = {}) {
  const lock = opts.lock ?? true;
  const r = render(
    <MemoryRouter initialEntries={[opts.url ?? (lock ? '/chart-maps?tab=gajjala_aplus' : '/chart-maps?tab=gajjala')]}>
      {lock ? <GajjalaBoard key="gajjala_aplus" variant="gajjala" lockSub={GG_PAST_APLUS_SUB} /> : <GajjalaBoard />}
      <Probe />
    </MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.gg-board')?.getAttribute('data-state')).toBe('loaded'));
  await act(async () => { await new Promise((res) => setTimeout(res, 10)); });
  return r;
}
const allCards = (c: HTMLElement) => [...c.querySelectorAll('[data-testid^="gg-tile-"]')]
  .filter((e) => /^gg-tile-[A-Z.]+$/.test(e.getAttribute('data-testid') || ''))
  .map((e) => e.getAttribute('data-testid')!.slice('gg-tile-'.length));
const follows = (a: Element, b: Element) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);

let store = mem();
beforeEach(() => {
  fetchMock.mockClear();
  boardFor = () => paBoard();
  store = mem();
  LOC.search = '';
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('EventSource', class {});
  vi.stubGlobal('localStorage', store);
  resetGgFold();
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  resetGgFold();
});

/* ---- 2026-12-14: the page with another system ("k1") — served stand-ins only ---- */
const SRC: Record<string, { text: string; title: string } | null> = {
  CABO: { text: 'tagA', title: 'CABO src title' }, SFIX: { text: 'tagA tagB', title: 'SFIX src title' },
  ELPW: null, EVRL: { text: 'tagB', title: 'EVRL src title' },
};
const QUIET2 = [
  { symbol: 'AXG', href: '/sepa/AXG?tab=supply', text: 'AXG served list words', ptag_text: 'AXG served p words', why: 'no_chart',
    section: 'gg', src_text: 'tagA tagB', src_title: 'AXG src title', other_text: 'AXG other pill served' },
  { symbol: 'ONE', href: '/sepa/ONE?tab=supply', text: 'ONE served pill', ptag_text: null, why: 'no_chart',
    section: 'k1', src_text: 'tagB', src_title: 'ONE src title', other_text: null },
];
const OTHERS = [{ key: 'k1', tag: 'tagB', name: 'nameB', state: 'ok', n: 3, n_only: 2, n_both: 2, n_cards: 1, n_rows: 1,
  n_over: 0, summary: 'served k1 summary', open: false, fault_text: null, empty_text: null, partial_text: null }];

function srcBoard(): any {
  const b = paBoard();
  for (const t of b.tiles) {
    const s = SRC[t.symbol];
    if (s) { t.src_text = s.text; t.src_title = s.title; }
  }
  b.past_aplus = { ...b.past_aplus, quiet: clone(QUIET2), others: clone(OTHERS), src_counts_text: 'served src counts',
    src_note: 'served src note', n_gg: 4 };
  return b;
}
const chipsOf = (sym: string) => screen.getByTestId(`gg-chips-${sym}`);

describe('🅰️ 12-14 the source chip on the cards', () => {
  it('the served chip is the FIRST chip of the chips row — served text, served hover', async () => {
    boardFor = () => srcBoard();
    await mount();
    for (const sym of ['CABO', 'SFIX', 'EVRL']) {
      const chip = screen.getByTestId(`gg-src-tile-${sym}`);
      expect(chipsOf(sym).firstElementChild).toBe(chip);
      expect(chip.textContent).toBe(SRC[sym]!.text);
      expect(chip.getAttribute('title')).toBe(SRC[sym]!.title);
      expect(chip.className).toBe('cm-badge cm-badge-muted gg-src');
    }
  });

  it('NEGATIVE: a tile with no served src_text → no chip, the chips row starts as today', async () => {
    boardFor = () => srcBoard();
    await mount();
    expect(screen.queryByTestId('gg-src-tile-ELPW')).toBeNull();
    expect(chipsOf('ELPW').querySelector('.gg-src')).toBeNull();
  });

  it('NEGATIVE: junk src_text (number / NaN / "" / null / object) on a tile → no chip, never "NaN" / "null" in the row', async () => {
    const junk = [5, Number.NaN, '', null];
    boardFor = () => { const b = paBoard(); b.tiles.forEach((t: any, i: number) => { t.src_text = junk[i % junk.length]; t.src_title = 'x'; }); return b; };
    await mount();
    for (const sym of CARDS) {
      expect(screen.queryByTestId(`gg-src-tile-${sym}`)).toBeNull();
      expect(chipsOf(sym).textContent).not.toMatch(/NaN|null|undefined/);
    }
  });
});

describe('🅰️ 12-14 the folds and the panel on the real board', () => {
  it('today\'s fold, then the other system\'s fold — both after the card grid and outside the ⓘ fold; chips on rows of both', async () => {
    boardFor = () => srcBoard();
    await mount();
    const gg = screen.getByTestId('gg-pa-quiet');
    const k1 = screen.getByTestId('gg-pa-other-k1') as HTMLDetailsElement;
    expect(follows(screen.getByTestId('gg-cardgrid'), gg)).toBe(true);
    expect(follows(gg, k1)).toBe(true);
    expect(k1.closest('[data-testid="gg-sub-body"]')).toBeNull();
    expect(k1.open).toBe(false);
    expect(screen.getByTestId('gg-pa-other-summary-k1').textContent).toBe('served k1 summary');
    expect(gg.querySelector('[data-testid="gg-pa-row-AXG"]')).not.toBeNull();
    expect(k1.querySelector('[data-testid="gg-pa-row-ONE"]')).not.toBeNull();
    expect(screen.getByTestId('gg-src-pa-AXG').textContent).toBe('tagA tagB');
    expect(screen.getByTestId('gg-src-pa-ONE').textContent).toBe('tagB');
    expect(screen.getByTestId('gg-pa-text-AXG').textContent).toBe('AXG served list words');
    expect(screen.getByTestId('gg-pa-other-text-AXG').textContent).toBe('AXG other pill served');
  });

  it('the two served source lines sit inside the closed ⓘ fold, after the counts', async () => {
    boardFor = () => srcBoard();
    await mount();
    const body = screen.getByTestId('gg-pa').closest('[data-testid="gg-sub-body"]') as HTMLElement;
    expect(body.hidden).toBe(true);
    const counts = screen.getByTestId('gg-pa-counts');
    const sc = screen.getByTestId('gg-pa-src-counts');
    const sn = screen.getByTestId('gg-pa-src-note');
    expect([sc.textContent, sn.textContent]).toEqual(['served src counts', 'served src note']);
    expect(body.contains(sc) && body.contains(sn)).toBe(true);
    expect(follows(counts, sc) && follows(sc, sn)).toBe(true);
  });

  it('a fault entry and no row at all → the fault line still prints under the cards', async () => {
    boardFor = () => {
      const b = srcBoard();
      b.past_aplus = { ...b.past_aplus, quiet: [], others: [{ key: 'k1', state: 'fault', fault_text: 'served k1 fault' }] };
      return b;
    };
    await mount();
    expect(screen.getByTestId('gg-pa-other-fault-k1').textContent).toBe('served k1 fault');
    expect(screen.queryByTestId('gg-pa-quiet')).toBeNull();
    expect(follows(screen.getByTestId('gg-cardgrid'), screen.getByTestId('gg-pa-other-fault-k1'))).toBe(true);
  });

  it('NEGATIVE: no duplicate-key warning with two folds', async () => {
    boardFor = () => srcBoard();
    const spy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    await mount();
    expect(spy.mock.calls.filter((c) => c.map(String).join(' ').includes('same key'))).toEqual([]);
  });
});

describe('🅰️ 12-14 NEGATIVE — the 12-13 real fixture (no other system) draws no new node', () => {
  it('no source chip, no other fold / line, no source panel line anywhere', async () => {
    const raw = await readSource(REAL_1213);
    expect(raw).not.toBeNull();
    const fx = JSON.parse(raw as string);
    boardFor = () => clone(fx);
    const { container } = await mount();
    expect(allCards(container)).toEqual(fx.tiles.map((t: any) => t.symbol));
    expect(container.querySelectorAll('[data-testid^="gg-src-"]')).toHaveLength(0);
    expect(container.querySelectorAll('[data-testid^="gg-pa-other-"]')).toHaveLength(0);
    expect(container.querySelectorAll('[data-testid^="gg-pa-src-"]')).toHaveLength(0);
    expect(container.querySelectorAll('.gg-src')).toHaveLength(0);
    expect(container.querySelectorAll('[data-testid="gg-pa-quiet"]')).toHaveLength(1);
  });
});

describe('🅰️ 12-14 the board source — one import, one JSX line, first in the chips row', () => {
  it('ONE import of GgSrcChip and ONE <GgSrcChip …> in GajjalaBoard.tsx, the line right after the chips-row <div>', async () => {
    const src = (await readSource('src/components/GajjalaBoard.tsx')) as string;
    expect((src.match(/^import \{ GgSrcChip \} from '\.\/GgSrcChip';/gm) || []).length).toBe(1);
    expect((src.match(/<GgSrcChip /g) || []).length).toBe(1);
    const lines = src.split('\n');
    const at = lines.findIndex((l) => l.includes('<div className="cm-tile-chips" data-testid={`gg-chips-${t.symbol}`}>'));
    expect(at).toBeGreaterThan(-1);
    expect(lines[at + 1].trim()).toBe('<GgSrcChip row={t} testid={`gg-src-tile-${t.symbol}`} />');
    expect(lines[at + 2].trim()).toBe('<GrowthChip symbol={t.symbol} />');
  });

  it('NEGATIVE: the chip line is not repeated in another row (a 2nd mount would put the tag twice on a card)', async () => {
    const src = (await readSource('src/components/GajjalaBoard.tsx')) as string;
    expect((src.match(/gg-src-/g) || []).length).toBe(1);
  });
});

describe('🅰️ 12-14 the real be-page payload through the real board', () => {
  it('cards / chips / folds / rows equal the fixture\'s; no NaN / undefined; no duplicate key (PENDING until be-page writes the fixture)', async (ctx) => {
    const raw = await readSource(REAL_LUK);
    if (raw == null) { ctx.skip(); return; }
    const fx = JSON.parse(raw);
    const real = fx && Array.isArray(fx.tiles) ? fx : fx?.board ?? fx;
    boardFor = () => clone(real);
    const spy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const { container } = await mount();
    expect(real.sub).toBe(GG_PAST_APLUS_SUB);
    const tiles: any[] = Array.isArray(real.tiles) ? real.tiles : [];
    expect(allCards(container)).toEqual(tiles.map((t) => t.symbol));
    for (const t of tiles) {
      if (typeof t.src_text === 'string' && t.src_text.trim()) {
        const chip = screen.getByTestId(`gg-src-tile-${t.symbol}`);
        expect(chipsOf(t.symbol).firstElementChild).toBe(chip);
        expect(chip.textContent).toBe(t.src_text);
      } else {
        expect(screen.queryByTestId(`gg-src-tile-${t.symbol}`)).toBeNull();
      }
      const items = [...screen.getByTestId(`gg-tile-${t.symbol}`).querySelectorAll('.gg-criteria li')].map((li) => li.textContent);
      for (const c of t.gajjala?.criteria ?? []) expect(items).toContain(criteriaText(c));
    }
    const pa = real.past_aplus ?? {};
    const others: any[] = (Array.isArray(pa.others) ? pa.others : []).filter((o: any) => typeof o?.key === 'string' && o.key.trim());
    const keys = new Set(others.map((o) => o.key));
    const quiet: any[] = (pa.quiet ?? []).filter((q: any) => typeof q?.symbol === 'string' && q.symbol.trim());
    const gg = screen.queryByTestId('gg-pa-quiet');
    const ggRows = gg ? [...gg.querySelectorAll('[data-testid^="gg-pa-row-"]')].map((e) => e.getAttribute('data-testid')) : [];
    expect(ggRows).toEqual(quiet.filter((q) => !keys.has(q.section)).map((q) => `gg-pa-row-${q.symbol}`));
    for (const o of others) {
      const mine = quiet.filter((q) => q.section === o.key);
      const fold = screen.queryByTestId(`gg-pa-other-${o.key}`);
      if (mine.length) {
        expect(fold).not.toBeNull();
        expect([...fold!.querySelectorAll('[data-testid^="gg-pa-row-"]')].map((e) => e.getAttribute('data-testid')))
          .toEqual(mine.map((q) => `gg-pa-row-${q.symbol}`));
        if (typeof o.summary === 'string' && o.summary.trim()) {
          expect(screen.getByTestId(`gg-pa-other-summary-${o.key}`).textContent).toBe(o.summary);
        }
      } else {
        expect(fold).toBeNull();
      }
      if (o.state === 'fault' && typeof o.fault_text === 'string' && o.fault_text.trim()) {
        expect(screen.getByTestId(`gg-pa-other-fault-${o.key}`).textContent).toBe(o.fault_text);
      }
    }
    for (const q of quiet) {
      expect(container.querySelectorAll(`[data-testid="gg-pa-row-${q.symbol}"]`)).toHaveLength(1);
      if (typeof q.other_text === 'string' && q.other_text.trim()) {
        expect(screen.getByTestId(`gg-pa-other-text-${q.symbol}`).textContent).toBe(q.other_text);
      }
      if (typeof q.text === 'string' && q.text.trim()) expect(screen.getByTestId(`gg-pa-text-${q.symbol}`).textContent).toBe(q.text);
    }
    expect(container.textContent).not.toMatch(/\bNaN\b|\bundefined\b/);
    expect(spy.mock.calls.filter((c) => c.map(String).join(' ').includes('same key'))).toEqual([]);
  });
});
