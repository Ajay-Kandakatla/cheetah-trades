import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import hand from './__fixtures__/gajjala_board_2026_10_13.json';
import { GGC_PATH, GGC_STRETCH_ORDER, GGC_LAYOUT_KEY } from '../lib/gajjalaCardView';
import { GG_PAST_APLUS_SUB, criteriaText } from '../lib/gajjala';
import { resetGgFold } from '../lib/ggFold';

/* 🅰️ 2026-12-13 (spec ptag §3.3 / §4.3 WP fe-page) — Ajay: "Can you add an A+ page in Gajjalas like SI.." · asked which
 * list, "Next to Gajjala's watch gajjala A+ and need to sort it by activity again on previous day..".
 *
 * The REAL GajjalaBoard locked to the off-strip past_aplus sub (the GajjalaBoard.high_si_all harness): the GET carries the
 * sub, no sub strip, no sub= written to the URL, All by default, the served tiles in the served order, the served pill and
 * criteria rows (the owner's premarket row printed with a "·", never a "✓"), the tape-tag mount on every card, the panel
 * inside the closed ⓘ fold, ONE list under the cards (open only on a served boolean true), the board's own gg-empty line.
 * NEGATIVES: the 🚩 board without lockSub is unchanged (strip + write-back); an older API answering another sub draws no
 * card; a null block / junk strings print nothing; no duplicate-key warning on a multi-ring card; the real be-page payload
 * through the real board (skipped, reported pending, while the fixture file is not there — never hand-typed). UNMEASURED. */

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
const REAL_REL = 'src/components/__fixtures__/gajjala_past_aplus_2026_12_13.json';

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
const boardGets = () => fetchMock.mock.calls.map(([u]) => String(u)).filter((u) => /\/chart-maps\/gajjala\?/.test(u));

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

describe('🅰️ the locked board — the GET, no strip, no write-back', () => {
  it('the GET carries sub=past_aplus; no sub strip; the URL never gains sub=', async () => {
    await mount();
    expect(boardGets().length).toBeGreaterThan(0);
    for (const u of boardGets()) expect(new URL(u, 'http://x').searchParams.get('sub')).toBe('past_aplus');
    expect(document.querySelector('.gg-subs')).toBeNull();
    expect(screen.queryByTestId('gg-sub-bull_flag')).toBeNull();
    expect(new URLSearchParams(LOC.search).has('sub')).toBe(false);
    expect(new URLSearchParams(LOC.search).get('tab')).toBe('gajjala_aplus');
  });

  it('NEGATIVE: a stray ?sub=bull_flag in the URL is ignored — the GET still asks for past_aplus, and the URL is not rewritten', async () => {
    await mount({ url: '/chart-maps?tab=gajjala_aplus&sub=bull_flag' });
    for (const u of boardGets()) expect(new URL(u, 'http://x').searchParams.get('sub')).toBe('past_aplus');
    expect(new URLSearchParams(LOC.search).get('sub')).toBe('bull_flag');
    expect(allCards(document.body)).toEqual(CARDS);
  });

  it('NEGATIVE: the 🚩 board (no lockSub) draws its strip and writes the served sub back exactly as before', async () => {
    boardFor = (sub) => { const b = clone(HAND.bull_flag); b.sub = sub ?? 'bull_flag'; return b; };
    await mount({ lock: false });
    expect(screen.getByTestId('gg-sub-bull_flag')).toBeTruthy();
    expect(screen.queryByTestId('gg-sub-past_aplus')).toBeNull();
    await waitFor(() => expect(new URLSearchParams(LOC.search).get('sub')).toBe('bull_flag'));
    for (const u of boardGets()) expect(new URL(u, 'http://x').searchParams.get('sub')).not.toBe('past_aplus');
    expect(screen.queryByTestId('gg-pa')).toBeNull();
    expect(screen.queryByTestId('gg-pa-quiet')).toBeNull();
  });
});

describe('🅰️ the cards — All by default, the served order, the served words', () => {
  it('All is offered and pressed; every served tile drawn in the served order; a pick is stored under ggc.layout.past_aplus', async () => {
    const { container } = await mount();
    await waitFor(() => expect(screen.getByTestId('gg-cardwatch')).toBeTruthy());
    expect(screen.getByTestId('ggc-layout-all').getAttribute('aria-pressed')).toBe('true');
    expect(screen.getByTestId('gg-cardgrid').getAttribute('data-layout')).toBe('all');
    expect(allCards(container)).toEqual(CARDS);
    fireEvent.click(screen.getByTestId('ggc-layout-4'));
    expect(store.m.get('ggc.layout.past_aplus')).toBe('4');
    expect(store.m.has(GGC_LAYOUT_KEY)).toBe(false);
  });

  it('NEGATIVE: the FE never re-sorts — a reversed served order is drawn reversed', async () => {
    const rev = [...CARDS].reverse();
    boardFor = () => paBoard({}, rev);
    const { container } = await mount();
    expect(allCards(container)).toEqual(rev);
  });

  it('the pill = the served state_label; the tape-tag mount sits on every card', async () => {
    await mount();
    for (const s of CARDS) {
      const card = screen.getByTestId(`gg-tile-${s}`);
      expect(card.querySelector('[data-testid="gg-state"]')!.textContent).toBe(PILL[s]);
      expect(card.querySelector(`[data-testid="gg-tt-${s}"]`)).not.toBeNull();
    }
  });

  it('every ring row drawn (EVRL × 3); the premarket row prints with "·" — never a "✓"', async () => {
    await mount();
    const card = screen.getByTestId('gg-tile-EVRL');
    const items = [...card.querySelectorAll('.gg-criteria li')].map((li) => li.textContent);
    expect(items).toEqual(crit('EVRL').map((c) => criteriaText(c)));
    expect(items.filter((t) => t!.startsWith('✓ 🎯 A+'))).toHaveLength(3);
    const p = items[items.length - 1]!;
    expect(p.startsWith('· 🅿️ premarket vs float — ')).toBe(true);
    expect(p).not.toContain('✓');
  });

  it('NEGATIVE: a multi-ring card logs no React duplicate-key warning', async () => {
    const spy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    await mount();
    const dup = spy.mock.calls.filter((c) => c.map(String).join(' ').includes('same key'));
    expect(dup).toEqual([]);
  });
});

describe('🅰️ the panel — inside the closed ⓘ fold only', () => {
  it('every served line verbatim incl. the premarket note; the rule in its own <details>; the fold body hidden until opened', async () => {
    await mount();
    const panel = screen.getByTestId('gg-pa');
    const body = panel.closest('[data-testid="gg-sub-body"]') as HTMLElement;
    expect(body).not.toBeNull();
    expect(body.hidden).toBe(true);
    for (const [id, v] of [['gg-pa-title', 'served title'], ['gg-pa-window', 'served window'], ['gg-pa-day', 'served day'],
      ['gg-pa-counts', 'served counts'], ['gg-pa-order', 'served order'], ['gg-pa-ptag-note', 'served p note']]) {
      expect(screen.getByTestId(id).textContent).toBe(v);
    }
    const rule = screen.getByTestId('gg-pa-rule');
    expect(rule.tagName).toBe('DETAILS');
    expect(rule.querySelector('summary')!.textContent).toBe('served rule label');
    fireEvent.click(screen.getByTestId('gg-sub-toggle'));
    expect(body.hidden).toBe(false);
  });

  it('NEGATIVE: landing declutter — no panel line sits outside the closed fold; the open list holds names + served words only', async () => {
    boardFor = () => paBoard({ past_aplus: { ...clone(BLOCK), quiet_open: true } });
    await mount();
    const hiddenRoots = [...document.querySelectorAll('[hidden]')];
    for (const id of ['gg-pa-title', 'gg-pa-window', 'gg-pa-day', 'gg-pa-counts', 'gg-pa-order', 'gg-pa-ptag-note', 'gg-pa-rule']) {
      const el = screen.getByTestId(id);
      expect(hiddenRoots.some((h) => h.contains(el))).toBe(true);
    }
    const list = screen.getByTestId('gg-pa-quiet');
    expect(hiddenRoots.some((h) => h.contains(list))).toBe(false);
    const want = ['served quiet summary', ...QUIET.flatMap((r) => [r.symbol, r.text, r.ptag_text ?? '', 'w'])].join('');
    expect(list.textContent).toBe(want);
  });
});

describe('🅰️ the list under the cards', () => {
  it('ONE <details> AFTER the card grid, outside the fold, closed on quiet_open false; rows = link + served text + served p span + Watch', async () => {
    await mount();
    const list = screen.getByTestId('gg-pa-quiet');
    expect(document.querySelectorAll('[data-testid="gg-pa-quiet"]')).toHaveLength(1);
    expect(list.tagName).toBe('DETAILS');
    expect((list as HTMLDetailsElement).open).toBe(false);
    expect(follows(screen.getByTestId('gg-cardgrid'), list)).toBe(true);
    expect(list.closest('[data-testid="gg-sub-body"]')).toBeNull();
    expect(screen.getByTestId('gg-pa-quiet-summary').textContent).toBe('served quiet summary');
    expect(screen.getByTestId('gg-pa-link-AXG').getAttribute('href')).toContain('/sepa/AXG');
    expect(screen.getByTestId('gg-pa-text-AXG').textContent).toBe('AXG served list words');
    expect(screen.getByTestId('gg-pa-ptag-AXG').textContent).toBe('AXG served p words');
    expect(screen.queryByTestId('gg-pa-ptag-LAES')).toBeNull();
    for (const r of QUIET) expect(screen.getByTestId(`gg-pa-row-${r.symbol}`).querySelector(`[data-testid="ggw-card-btn-${r.symbol}"]`)).not.toBeNull();
  });

  it('no card + a served empty_note → the board\'s gg-empty line prints it ABOVE the open list', async () => {
    boardFor = () => paBoard({ empty_note: 'served no-card line', past_aplus: { ...clone(BLOCK), quiet_open: true, n_cards: 0 } }, []);
    const { container } = await mount();
    expect(allCards(container)).toEqual([]);
    const empty = screen.getByTestId('gg-empty');
    expect(empty.textContent).toBe('served no-card line');
    const list = screen.getByTestId('gg-pa-quiet') as HTMLDetailsElement;
    expect(list.open).toBe(true);
    expect(follows(empty, list)).toBe(true);
  });

  it('NEGATIVE: quiet_open "true" / 1 / null → closed (only the boolean true opens it)', async () => {
    for (const v of ['true', 1, null]) {
      boardFor = () => paBoard({ past_aplus: { ...clone(BLOCK), quiet_open: v } });
      const r = await mount();
      expect((screen.getByTestId('gg-pa-quiet') as HTMLDetailsElement).open).toBe(false);
      r.unmount();
    }
  });

  it('NEGATIVE: quiet [] → no list at all', async () => {
    boardFor = () => paBoard({ past_aplus: { ...clone(BLOCK), quiet: [] } });
    await mount();
    expect(screen.queryByTestId('gg-pa-quiet')).toBeNull();
  });
});

describe('🅰️ NEGATIVE — an older API, a null block, junk strings', () => {
  it('the API answers another sub → no card, the "not served yet" line; never Bull Flag cards under 🅰️', async () => {
    boardFor = () => clone(HAND.bull_flag);
    const { container } = await mount();
    expect(allCards(container)).toEqual([]);
    for (const t of HAND.bull_flag.tiles) expect(screen.queryByTestId(`gg-tile-${t.symbol}`)).toBeNull();
    expect(screen.getByTestId('gg-error').textContent).toBe('This page is not served yet');
    expect(screen.queryByTestId('gg-pa')).toBeNull();
    expect(screen.queryByTestId('gg-pa-quiet')).toBeNull();
    expect(new URLSearchParams(LOC.search).has('sub')).toBe(false);
  });

  it('past_aplus null + a served empty_note → the note, no panel, no list, no crash', async () => {
    boardFor = () => paBoard({ past_aplus: null, empty_note: 'served fault line' }, []);
    await mount();
    expect(screen.getByTestId('gg-empty').textContent).toBe('served fault line');
    expect(screen.queryByTestId('gg-pa')).toBeNull();
    expect(screen.queryByTestId('gg-pa-quiet')).toBeNull();
    expect(screen.queryByTestId('gg-error')).toBeNull();
  });

  it('NaN / number / empty served strings print nothing — never "NaN" / "null" / "undefined"', async () => {
    boardFor = () => paBoard({
      past_aplus: {
        ...clone(BLOCK), title: Number.NaN, window_text: 7, day_text: '', ptag_note: null, quiet_summary: '  ',
        quiet: [{ symbol: 'AXG', href: null, text: Number.NaN, ptag_text: 3, why: null }, { symbol: '', text: 'orphan' }],
      },
    });
    const { container } = await mount();
    expect(screen.queryByTestId('gg-pa-title')).toBeNull();
    expect(screen.queryByTestId('gg-pa-window')).toBeNull();
    expect(screen.queryByTestId('gg-pa-day')).toBeNull();
    expect(screen.queryByTestId('gg-pa-ptag-note')).toBeNull();
    expect(screen.queryByTestId('gg-pa-ptag-AXG')).toBeNull();
    expect(screen.queryByTestId('gg-pa-text-AXG')).toBeNull();
    expect(screen.queryByTestId('gg-pa-link-AXG')).toBeNull();
    expect(screen.getByTestId('gg-pa-plain-AXG').textContent).toBe('AXG');
    expect(container.textContent).not.toMatch(/NaN|undefined|null|orphan/);
  });
});

describe('🅰️ the unserved guard sits at the FRONT of the tiles ternary (the 🎯 POC contract line survives)', () => {
  it('the tiles memo opens with "unserved ? [] :" and the pinned 🎯 substring is intact', async () => {
    const src = await readSource('src/components/GajjalaBoard.tsx');
    expect(src).not.toBeNull();
    const line = (src as string).split('\n').find((l) => l.includes('(board?.tiles || [])') && l.includes('GG_POC_SUB')) || '';
    expect(line).toMatch(/\(\) => \(unserved \? \[\] : activeSub === 'playbook'/);
    expect(/activeSub === GG_POC_SUB \? \[\] : \(board\?\.tiles \|\| \[\]\)/.test(src as string)).toBe(true);
  });

  it('NEGATIVE: no "unserved ? [] :" wedged between the 🎯 branch and the served tiles; the guard appears once', async () => {
    const src = (await readSource('src/components/GajjalaBoard.tsx')) as string;
    expect(src).not.toMatch(/GG_POC_SUB \? \[\] : unserved \? \[\] :/);
    expect((src.match(/unserved \? \[\] :/g) || []).length).toBe(1);
  });
});

describe('🅰️ the real be-page payload through the real board', () => {
  it('cards and list names equal the fixture\'s, in its order; every ring row drawn; no duplicate-key warning (PENDING until be-page writes the fixture)', async (ctx) => {
    const raw = await readSource(REAL_REL);
    if (raw == null) { ctx.skip(); return; }
    const fx = JSON.parse(raw);
    const real = fx && Array.isArray(fx.tiles) ? fx : fx?.board ?? fx;
    boardFor = () => clone(real);
    const spy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const { container } = await mount();
    expect(real.sub).toBe(GG_PAST_APLUS_SUB);
    const tiles: any[] = Array.isArray(real.tiles) ? real.tiles : [];
    expect(allCards(container)).toEqual(tiles.map((t) => t.symbol));
    const quiet = (real.past_aplus?.quiet ?? []).filter((q: any) => typeof q?.symbol === 'string' && q.symbol.trim());
    const rows = [...container.querySelectorAll('[data-testid^="gg-pa-row-"]')].map((e) => e.getAttribute('data-testid')!.slice('gg-pa-row-'.length));
    expect(rows).toEqual(quiet.map((q: any) => q.symbol));
    for (const t of tiles) {
      const rings = (t.gajjala?.criteria ?? []).filter((c: any) => String(c.key).startsWith('aplus_'));
      const items = [...screen.getByTestId(`gg-tile-${t.symbol}`).querySelectorAll('.gg-criteria li')].map((li) => li.textContent);
      for (const c of rings) expect(items).toContain(criteriaText(c));
    }
    expect(spy.mock.calls.filter((c) => c.map(String).join(' ').includes('same key'))).toEqual([]);
  });
});
