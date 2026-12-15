/* 📊🅰️ The 🅰️ Past A+ page draws the served volume profile on every card chart, on by default (2026-12-15, spec aplusvp
 * rev 2 §3.3 / §4 WP fe-wire). Ajay, verbatim: "Can I get volume profile in past A+ too please default on on all the charts".
 *
 * The REAL GajjalaBoard locked to past_aplus (the pastAplus_2026_12_13 harness) with the REAL PatternChart; `./TvcChart` is a
 * stub recording its props; the page's TvcScopeContext is given for the TV cases (owner). Board = the REAL be-page payload
 * `gajjala_past_aplus_luk_2026_12_14.json` (🚩 cards + a 🥇 card). Frames = the REAL 11-27 WHLR card payload (backend
 * card_frames.build → JSON) relabelled per card, carrying a REAL served block (the 12-06 Watch night fixture's CIGL, the same
 * price range); plus the probe's `gajjala_card_frames_vprofile_2026_12_15.json` when be-frames has written it (read through
 * import.meta.glob — a missing file is a skipped case, reported pending, never a red import, never hand-typed).
 * Positive: House → every card draws `ggw-vp`; TV → every chart gets its parsed object (identity); the 🥇 card too; the 📊 box
 * in the `5-min ▾` menu, checked by default, with the 🅰️ hover; ⤢ draws it.
 * NEGATIVES: the SAME board under 🧠, a setup sub and 🩳 (no lockSub), same payloads → no layer, TV `vprofile` null, no box ·
 * [C4] the Watch's `ggw.vprofile = '0'` → 🅰️ STILL draws, box checked · untick → no layer, `ggc.vprofile = '0'`, the Watch's
 * key never written · a stored `ggc.vprofile = '0'` → off · no 📊 refresh footer / POST · [C2] a `vprofile: null` card → no
 * layer on it, the others still draw · the 👀 Watch layout off (small cards) → no layer in the grid · zero extra fetch. */
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import whlr from './__fixtures__/gajjala_card_frames_WHLR_2026_11_27.json';
import realBoard from './__fixtures__/gajjala_past_aplus_luk_2026_12_14.json';
import { GGC_PATH, GGC_VPROFILE_KEY, GGC_WATCH_LS, ggcVProfileTitle } from '../lib/gajjalaCardView';
import { GG_PAST_APLUS_SUB } from '../lib/gajjala';
import { GGW_VPROFILE_KEY, GGW_VP_REFRESH_PATH } from '../lib/ggwVProfile';
import { resetGgFold } from '../lib/ggFold';
import { TvcScopeContext, resetTvcStoreForTests, type TvcScopeValue } from '../lib/tvcStore';
import { tvcPickForTests } from '../test/tvcPick';

vi.mock('../lib/eventBus', () => ({ subscribe: () => () => undefined }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
vi.mock('./GrowthChip', () => ({ GrowthChip: () => <span /> }));
vi.mock('./ShortInterestChip', () => ({ ShortInterestChip: () => <span /> }));
vi.mock('./ExplosiveChip', () => ({ ExplosiveChip: () => <span /> }));
vi.mock('./EnterableChip', () => ({ EnterableChip: () => <span /> }));
vi.mock('./RulesInfo', () => ({ RulesInfo: () => <span /> }));
vi.mock('./GgTapeTags', () => ({
  GgTapeTags: ({ symbol, testid }: any) => <span data-testid={testid ?? `tt-${symbol}`} />,
}));
vi.mock('./GgWatchButton', () => ({
  GgWatchButton: ({ symbol }: any) => <button type="button" data-testid={`ggw-card-btn-${symbol}`}>w</button>,
}));
vi.mock('../hooks/useBounceRoom', () => ({
  useBounceRoom: () => ({ map: new Map(), payload: null, loading: false, error: null, pending: 0 }),
}));
const chart = vi.hoisted(() => ({ props: [] as any[] }));
vi.mock('./TvcChart', () => ({
  default: (p: any) => { chart.props.push(p); return <div data-testid={`tvc-chart-${p.symbol}`} />; },
}));
const parsed = vi.hoisted(() => ({ list: [] as any[] }));
vi.mock('../lib/gajjalaCardView', async (importOriginal) => {
  const m: any = await importOriginal();
  return { ...m, parseGgc: (raw: unknown) => { const p = m.parseGgc(raw); parsed.list.push(p); return p; } };
});

import GajjalaBoard from './GajjalaBoard';

async function readRepo(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  return fs.readFileSync(`${(globalThis as any).process?.cwd?.() || '.'}/${rel}`, 'utf8');
}
const NIGHT: any = JSON.parse(await readRepo('src/components/__fixtures__/gajjala_watch_night_2026_12_06.json'));
/* the probe's REAL card payloads (be-frames writes it) — absent → {} → the cases below that need it skip. The project does
 * not reference `vite/client` types, so this file declares the one Vite call it uses (Vite rewrites the literal call). */
declare global {
  interface ImportMeta { glob: (pattern: string, opts: { eager: true }) => Record<string, unknown> }
}
const PROBE_MODS = import.meta.glob('./__fixtures__/gajjala_card_frames_vprofile_2026_12_15.json', { eager: true }) as Record<string, any>;
const PROBE: any = Object.values(PROBE_MODS)[0]?.default ?? Object.values(PROBE_MODS)[0] ?? null;

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const SERVED = (): any => clone(NIGHT.at_night.rows.find((r: any) => r.symbol === 'CIGL').vprofile);
const BOARD: any = realBoard as any;
const CARDS: string[] = BOARD.tiles.filter((t: any) => t.bars?.length).map((t: any) => t.symbol);
const GOLD = BOARD.tiles.find((t: any) => typeof t.src_text === 'string' && !t.src_text.includes('🚩'))?.symbol as string;

/** A real card payload relabelled to `sym`; `vp` = the served key (undefined → key absent). */
function relabel(src: any, sym: string, vp?: unknown): any {
  const p = clone(src);
  p.symbol = sym;
  for (const f of p.frames ?? []) if (f?.tile) f.tile.symbol = sym;
  if (vp === undefined) delete p.vprofile; else p.vprofile = vp;
  return p;
}
let frameFor: (sym: string) => any = (sym) => relabel(whlr, sym, SERVED());
let boardFor: (sub: string | null) => any = () => clone(BOARD);
const fetchMock = vi.fn(async (url: string, _init?: RequestInit) => {
  const u = new URL(String(url), 'http://x');
  if (u.pathname.startsWith(GGC_PATH + '/')) {
    const sym = decodeURIComponent(u.pathname.slice(GGC_PATH.length + 1));
    return { ok: true, status: 200, json: async () => frameFor(sym) };
  }
  if (u.pathname.endsWith('/scan')) return { ok: true, status: 200, json: async () => ({ state: 'closed', latest_at: null, text: 'served closed line' }) };
  if (/\/chart-maps\/gajjala(-1m|-audited)?$/.test(u.pathname)) {
    return { ok: true, status: 200, json: async () => boardFor(u.searchParams.get('sub')) };
  }
  return { ok: true, status: 200, json: async () => ({}) };
});
const urls = () => fetchMock.mock.calls.map(([u, init]) => `${(init as RequestInit | undefined)?.method ?? 'GET'} ${new URL(String(u), 'http://x').pathname}`);
const frameGets = () => urls().filter((u) => u.includes(GGC_PATH + '/'));

function mem(seed: Record<string, string> = {}) {
  const m = new Map<string, string>(Object.entries(seed));
  const writes: string[] = [];
  return {
    m, writes, get length() { return m.size; }, key: (i: number) => Array.from(m.keys())[i] ?? null,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    setItem: (k: string, v: string) => { writes.push(k); m.set(k, String(v)); },
    removeItem: (k: string) => { writes.push(k); m.delete(k); }, clear: () => m.clear(),
  };
}
const OWNER: TvcScopeValue = { on: true, watch: false, owner: true };

/** lock: the 🅰️ page (default); otherwise the 🚩 board on `sub` (the same payloads, its served sub set to it). */
async function mount(opts: { sub?: string; scope?: TvcScopeValue } = {}) {
  const locked = !opts.sub;
  if (!locked) boardFor = (sub) => { const b = clone(BOARD); b.sub = sub ?? opts.sub; return b; };
  const el = locked
    ? <GajjalaBoard key="gajjala_aplus" variant="gajjala" lockSub={GG_PAST_APLUS_SUB} />
    : <GajjalaBoard />;
  const inner: ReactNode = opts.scope ? <TvcScopeContext.Provider value={opts.scope}>{el}</TvcScopeContext.Provider> : el;
  const url = locked ? '/chart-maps?tab=gajjala_aplus' : `/chart-maps?tab=gajjala&sub=${opts.sub}`;
  const r = render(<MemoryRouter initialEntries={[url]}>{inner}</MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.gg-board')?.getAttribute('data-state')).toBe('loaded'));
  await act(async () => { await new Promise((res) => setTimeout(res, 20)); });
  return r;
}
const tileOf = (sym: string) => document.querySelector(`[data-testid="gg-tile-${sym}"]`) as HTMLElement | null;
const layersIn = (el: ParentNode | null) => (el ? el.querySelectorAll('[data-testid="ggw-vp"]').length : 0);
const allLayers = () => document.querySelectorAll('[data-testid="ggw-vp"]').length;
const settle = () => act(async () => { await vi.dynamicImportSettled(); await new Promise((res) => setTimeout(res, 0)); });
/** every shown card's 5-min frame has drawn (frames GETs landed) */
const cardsDrawn = async (syms: string[] = CARDS) => {
  await waitFor(() => { for (const s of syms) expect(tileOf(s)?.querySelector('.ggw-frame svg'), s).toBeTruthy(); });
};
const lastTv = (sym: string) => chart.props.filter((p) => p.symbol === sym).at(-1);
const parsedOk = (sym: string) => parsed.list.filter((p) => p?.state === 'ok' && p.symbol === sym).at(-1);
const openCardMenu = () => fireEvent.click(screen.getByTestId('ggc-frames-btn'));

let store = mem();
beforeEach(() => {
  fetchMock.mockClear();
  frameFor = (sym) => relabel(whlr, sym, SERVED());
  boardFor = () => clone(BOARD);
  store = mem();
  chart.props.length = 0;
  parsed.list.length = 0;
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('EventSource', class {});
  vi.stubGlobal('localStorage', store);
  tvcPickForTests('house');
  resetGgFold();
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  resetTvcStoreForTests();
  resetGgFold();
  document.body.style.overflow = '';
});

describe('📊🅰️ the real board and payloads', () => {
  it('the board is the real be-page payload (sub past_aplus, a 🥇 card among the barred cards); the served block is real', () => {
    expect(BOARD.sub).toBe(GG_PAST_APLUS_SUB);
    expect(CARDS.length).toBeGreaterThan(1);
    expect(GOLD).toBeTruthy();
    expect(CARDS).toContain(GOLD);
    expect(SERVED().rows.length).toBeGreaterThan(0);
  });
});

describe('📊🅰️ the 🅰️ page — on by default on every chart', () => {
  it('House: every shown card draws ggw-vp, the 🥇 card too; one frames GET per card, nothing else new', async () => {
    await mount();
    await cardsDrawn();
    await waitFor(() => { for (const s of CARDS) expect(layersIn(tileOf(s)), s).toBeGreaterThan(0); });
    expect(layersIn(tileOf(GOLD))).toBeGreaterThan(0);
    expect(frameGets().sort()).toEqual(CARDS.map((s) => `GET ${GGC_PATH}/${s}`).sort());
  });
  it('TV: every card\'s chart gets its parsed object (identity), the 🥇 card too', async () => {
    tvcPickForTests('tv');
    await mount({ scope: OWNER });
    await waitFor(() => { for (const s of CARDS) expect(parsedOk(s), s).toBeTruthy(); });
    await settle();
    for (const s of CARDS) {
      const p = parsedOk(s);
      expect(p.vprofile, s).toBeTruthy();
      expect(lastTv(s)?.vprofile, s).toBe(p.vprofile);
    }
  });
  it('the 📊 box sits in the `5-min ▾` menu, checked by default, with the 🅰️ hover', async () => {
    await mount();
    await cardsDrawn();
    expect(screen.getByTestId('ggc-frames-btn').textContent).toBe('5-min ▾');
    openCardMenu();
    const box = screen.getByTestId('ggc-frames-vprofile') as HTMLInputElement;
    expect(box.checked).toBe(true);
    expect(box.closest('label')!.getAttribute('title')).toBe(ggcVProfileTitle());
  });
  it('⤢ draws it, and its own menu carries the checked 📊 box', async () => {
    await mount();
    await cardsDrawn();
    fireEvent.click(screen.getByTestId(`ggw-stretch-btn-${CARDS[0]}`));
    const st = await screen.findByTestId(`ggw-stretch-tile-${CARDS[0]}`);
    await waitFor(() => expect(layersIn(st)).toBeGreaterThan(0));
    fireEvent.click(screen.getByTestId('ggc-sframes-btn'));
    expect((screen.getByTestId('ggc-sframes-vprofile') as HTMLInputElement).checked).toBe(true);
  });
});

describe('📊🅰️ NEGATIVES — scope lock: every other sub draws nothing', () => {
  for (const sub of ['potential', 'bull_flag', 'high_si']) {
    it(`${sub}: the SAME payloads → no ggw-vp, no 📊 box`, async () => {
      await mount({ sub });
      await waitFor(() => expect(frameGets().length).toBeGreaterThan(0));
      const asked = frameGets().map((u) => u.slice(`GET ${GGC_PATH}/`.length));
      await cardsDrawn(asked);
      expect(allLayers()).toBe(0);
      const btn = screen.queryByTestId('ggc-frames-btn');
      if (btn) fireEvent.click(btn);
      expect(document.querySelector('[data-testid$="-vprofile"]')).toBeNull();
      fireEvent.click(screen.getByTestId(`ggw-stretch-btn-${asked[0]}`));
      const st = await screen.findByTestId(`ggw-stretch-tile-${asked[0]}`);
      await waitFor(() => expect(st.querySelector('.ggw-frame svg')).toBeTruthy());
      expect(allLayers()).toBe(0);
      fireEvent.click(screen.getByTestId('ggc-sframes-btn'));
      expect(screen.queryByTestId('ggc-sframes-vprofile')).toBeNull();
    });
  }
  it('TV on 🧠: the chart gets null though the payload carries a block', async () => {
    tvcPickForTests('tv');
    await mount({ sub: 'potential', scope: OWNER });
    await waitFor(() => expect(frameGets().length).toBeGreaterThan(0));
    const asked = frameGets().map((u) => u.slice(`GET ${GGC_PATH}/`.length));
    await waitFor(() => { for (const s of asked) expect(parsedOk(s)?.vprofile, s).toBeTruthy(); });
    await settle();
    for (const s of asked) expect(lastTv(s)?.vprofile, s).toBeNull();
  });
});

describe('📊🅰️ NEGATIVES — the cards\' own tick [C4]', () => {
  it('the Watch\'s ggw.vprofile = "0" stored → 🅰️ STILL draws every profile and the box is checked', async () => {
    store.m.set(GGW_VPROFILE_KEY, '0');
    await mount();
    await cardsDrawn();
    await waitFor(() => { for (const s of CARDS) expect(layersIn(tileOf(s)), s).toBeGreaterThan(0); });
    openCardMenu();
    expect((screen.getByTestId('ggc-frames-vprofile') as HTMLInputElement).checked).toBe(true);
  });
  it('untick → no ggw-vp; ggc.vprofile = "0" stored; the Watch\'s key never written', async () => {
    await mount();
    await cardsDrawn();
    await waitFor(() => expect(allLayers()).toBeGreaterThan(0));
    openCardMenu();
    fireEvent.click(screen.getByTestId('ggc-frames-vprofile'));
    await waitFor(() => expect(allLayers()).toBe(0));
    expect(store.m.get(GGC_VPROFILE_KEY)).toBe('0');
    expect(store.writes).not.toContain(GGW_VPROFILE_KEY);
    expect((screen.getByTestId('ggc-frames-vprofile') as HTMLInputElement).checked).toBe(false);
  });
  it('a stored ggc.vprofile = "0" at mount → off: no layer, box unchecked', async () => {
    store.m.set(GGC_VPROFILE_KEY, '0');
    await mount();
    await cardsDrawn();
    expect(allLayers()).toBe(0);
    openCardMenu();
    expect((screen.getByTestId('ggc-frames-vprofile') as HTMLInputElement).checked).toBe(false);
  });
});

describe('📊🅰️ NEGATIVES — what the page never does', () => {
  it('no 📊 refresh footer / button and no refresh POST', async () => {
    tvcPickForTests('tv');
    await mount({ scope: OWNER });
    await cardsDrawn([]);
    await settle();
    expect(document.querySelector('[data-testid^="ggw-vp-foot-"]')).toBeNull();
    expect(document.querySelector('[data-testid^="ggw-vp-btn-"]')).toBeNull();
    expect(urls().some((u) => u.includes(GGW_VP_REFRESH_PATH) || u.startsWith('POST'))).toBe(false);
  });
  it('[C2] a `vprofile: null` card → no layer on it; the others still draw', async () => {
    const off = CARDS[1];
    frameFor = (sym) => relabel(whlr, sym, sym === off ? null : SERVED());
    await mount();
    await cardsDrawn();
    await waitFor(() => { for (const s of CARDS) if (s !== off) expect(layersIn(tileOf(s)), s).toBeGreaterThan(0); });
    expect(layersIn(tileOf(off))).toBe(0);
  });
  it('the 👀 Watch layout off (small cards) → no ggw-vp in the grid and no frames GET', async () => {
    store.m.set(GGC_WATCH_LS, '0');
    await mount();
    await act(async () => { await new Promise((res) => setTimeout(res, 20)); });
    expect(screen.queryByTestId('gg-cardwatch')).toBeNull();
    expect(allLayers()).toBe(0);
    expect(frameGets()).toEqual([]);
  });
  it('zero extra fetch — the request list equals the same mount with no served key and the tick off', async () => {
    const a = await mount();
    await cardsDrawn();
    await waitFor(() => expect(allLayers()).toBeGreaterThan(0));
    const withVp = urls().sort();
    a.unmount();
    fetchMock.mockClear();
    frameFor = (sym) => relabel(whlr, sym);
    store = mem({ [GGC_VPROFILE_KEY]: '0' });
    vi.stubGlobal('localStorage', store);
    await mount();
    await cardsDrawn();
    expect(allLayers()).toBe(0);
    expect(urls().sort()).toEqual(withVp);
  });
});

describe('📊🅰️ the probe\'s REAL card payloads (PENDING until be-frames writes the fixture)', () => {
  it('watch / on-demand payloads draw on every card; the stopped payload draws none', async (ctx) => {
    if (!PROBE) { ctx.skip(); return; }
    const srcs = (['watch', 'on_demand'] as const).map((k) => PROBE[k]).filter((p: any) => p && p.vprofile);
    expect(srcs.length).toBeGreaterThan(0);
    expect(/NaN|Infinity/.test(JSON.stringify(PROBE))).toBe(false);
    const stopped = PROBE.stopped ?? PROBE.none ?? null;
    const off = stopped ? CARDS[CARDS.length - 1] : null;
    frameFor = (sym) => (sym === off ? relabel(stopped, sym, null) : relabel(srcs[CARDS.indexOf(sym) % srcs.length], sym, srcs[CARDS.indexOf(sym) % srcs.length].vprofile));
    await mount();
    await waitFor(() => { for (const s of CARDS) expect(parsedOk(s), s).toBeTruthy(); });
    await waitFor(() => { for (const s of CARDS) if (s !== off) expect(layersIn(tileOf(s)), s).toBeGreaterThan(0); });
    if (off) {
      expect(stopped.vprofile ?? null).toBeNull();
      expect(layersIn(tileOf(off))).toBe(0);
    }
  });
  it('TV: every chart gets the probe payload\'s parsed object (identity)', async (ctx) => {
    if (!PROBE) { ctx.skip(); return; }
    const src = PROBE.watch?.vprofile ? PROBE.watch : PROBE.on_demand;
    expect(src?.vprofile).toBeTruthy();
    frameFor = (sym) => relabel(src, sym, src.vprofile);
    tvcPickForTests('tv');
    await mount({ scope: OWNER });
    await waitFor(() => { for (const s of CARDS) expect(parsedOk(s), s).toBeTruthy(); });
    await settle();
    for (const s of CARDS) expect(lastTv(s)?.vprofile, s).toBe(parsedOk(s).vprofile);
  });
});
