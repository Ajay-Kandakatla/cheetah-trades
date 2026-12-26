import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import hand from './__fixtures__/gajjala_board_2026_10_13.json';
import trGolden from './__fixtures__/gajjala_track_record_golden_2026_10_16.json';
import watchFixture from './__fixtures__/gajjala_watch_board_2026_11_15.json';
import { GGC_PATH, GGC_STRETCH_ORDER } from '../lib/gajjalaCardView';
import { GG_TABLE_SUB } from '../lib/gajjala';
import { GGC_FRAMES_WORDS, GGW_FRAMES_WORDS } from '../lib/ggwFrames';

/* 🚩 the 🚩 / 🧪 cards on 5-min alone, like the 👀 Watch — on the REAL board (2026-11-28, spec gg5m rev 2 §4 WP cards).
 *
 * Ajay 2026-11-28: "I want 5 mins only charts here too like Watch.." · "Make the same checkboxs in expand for other times
 * but default view should be exact same as Watch list pretty much in all Gajjalas".
 *
 * The card_watch harness: the REAL board and hooks (useGgCardWatch, useGgcFrames, useCardLive), the REAL Watch Tile /
 * Frame / pager / GgwFramesMenu / GgCardView and the REAL live reducer; PatternChart is mocked (each frame's chart reports
 * its bar count, its mark count and the average-line prop — the real chart is covered in GgCardView.frames_2026_11_28);
 * the bus is hand-driven. Boards are CLONES of the frozen 2026-10-13 hand fixture; the frames answer is CLONES of the
 * 2026-11-15 Watch fixture's OMH frames relabelled 15m / 5m / 1m. Fixtures are never edited. Display only, UNMEASURED.
 * NEGATIVES: no 15m / 1m node by default; drawing writes no storage; a tick causes no GET / POST; the Watch's ggw.* keys
 * and the cards' ggc.* keys never move each other; Mode A / the 1-min page / 🏁 / 📋 / 📓 / 🎯 draw no menu. */

const busHandlers = new Map<string, Set<(e: any) => void>>();
vi.mock('../lib/eventBus', () => ({
  subscribe: (type: string, fn: (e: any) => void) => {
    let s = busHandlers.get(type);
    if (!s) { s = new Set(); busHandlers.set(type, s); }
    s.add(fn);
    return () => { busHandlers.get(type)?.delete(fn); };
  },
}));
const emit = (payload: unknown) => act(async () => {
  for (const fn of busHandlers.get('gajjala.update') || []) fn({ type: 'gajjala.update', ts: 0, payload });
});

vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
vi.mock('./PatternChart', async (importOriginal) => {
  const m: any = await importOriginal();
  return {
    ...m,
    PatternChart: (props: any) => (props.chartOnly
      ? <div data-testid="frame-chart" data-bars={props.tile.bars.length} data-marks={(props.tile.markers || []).length}
             data-volavg={props.volAvg === undefined ? 'unset' : String(props.volAvg)} />
      : <div data-testid={`chart-${props.tile.symbol}`} onClick={() => props.onOpenView?.(props.tile.symbol)} />),
  };
});
vi.mock('./GrowthChip', () => ({ GrowthChip: () => <span /> }));
vi.mock('./ShortInterestChip', () => ({ ShortInterestChip: () => <span /> }));
vi.mock('./ExplosiveChip', () => ({ ExplosiveChip: () => <span /> }));
vi.mock('./EnterableChip', () => ({ EnterableChip: () => <span /> }));
vi.mock('./RulesInfo', () => ({ RulesInfo: () => <span /> }));
vi.mock('../hooks/useBounceRoom', () => ({
  useBounceRoom: () => ({ map: new Map(), payload: null, loading: false, error: null, pending: 0 }),
}));

import GajjalaBoard from './GajjalaBoard';

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

const HAND: Record<string, any> = (hand as any).boards;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const SIX = ['PFAI', 'BKYI', 'TCRT', 'SCNI', 'CLNA', 'CLNB'];

const START = Date.UTC(2026, 10, 13, 9, 0, 0) / 1000;
const at = (min: number, sec = 0) => START + min * 60 + sec;
const SRC_TF: Record<string, string> = { '15m': '3m', '5m': '5m', '1m': '1m' };
const SRC_MIN: Record<string, number> = { '15m': 3, '5m': 5, '1m': 1 };
const LABEL: Record<string, string> = { '15m': '15-min', '5m': '5-min', '1m': '1-min' };
function frame(sym: string, tf: string) {
  const omh = (watchFixture as any).rows[0];
  const f = clone(omh.frames.find((x: any) => x.tf === SRC_TF[tf]));
  f.tf = tf;
  f.label = LABEL[tf];
  f.tile.symbol = sym;
  f.tile.href = '';
  f.tile.lines = []; f.tile.bands = []; f.tile.markers = [];
  f.axis.start_epoch = START;
  f.axis.frame_min = SRC_MIN[tf];
  f.ema_tail = null;
  f.as_of_et = '10:30';
  f.stale = false;
  f.empty_text = null;
  return f;
}
const STORED_3M = (watchFixture as any).rows[0].frames.find((x: any) => x.tf === '3m').tile.bars.length;
let empty5 = new Set<string>();
const payload = (sym: string) => {
  const p: any = {
    state: 'ok', symbol: sym, session: '2026-11-13', is_today: true, in_window: true, as_of_et: '10:30', stale: false,
    text: null, frames: GGC_STRETCH_ORDER.map((tf) => frame(sym, tf)),
  };
  if (empty5.has(sym)) {
    const f = p.frames[1];
    f.tile.bars = []; f.tile.curves = []; f.axis = null; f.empty_text = 'served words: no 5-minute bars stored';
  }
  return p;
};
const A_PLUS = { date: '2026-11-13 07:30', kind: 'buy', label: 'A+' };

/** The 🚩 bull_flag board, six cards, every card read on 5-minute bars unless `own15` names it (then 15-minute + an A+). */
function sixBoard(own15: string[] = []): any {
  const b = clone(HAND.bull_flag);
  const extra = ['CLNA', 'CLNB'].map((s, i) => {
    const t = clone(b.tiles[i]);
    t.symbol = s;
    t.href = `/sepa/${s}?tab=supply`;
    return t;
  });
  b.tiles = [...b.tiles, ...extra];
  for (const t of b.tiles) {
    t.tf = own15.includes(t.symbol) ? '15m' : '5m';
    t.markers = own15.includes(t.symbol) ? [clone(A_PLUS)] : [];
  }
  return b;
}
function trBoard(): any { return clone((trGolden as any).boards.today); }
function tableBoard(): any {
  const b = clone(HAND.bull_flag);
  b.sub = GG_TABLE_SUB;
  b.tiles = [];
  b.empty_note = null;
  b.subs = [{ key: GG_TABLE_SUB, emoji: '\u{1F4CB}', label: 'All strategies', count: 0, title: null }, ...b.subs];
  return b;
}

let own15: string[] = [];
let boardFor: (sub: string) => any = () => sixBoard(own15);
const fetchMock = vi.fn(async (url: string, _init?: RequestInit) => {
  const u = new URL(String(url), 'http://x');
  if (u.pathname.startsWith(GGC_PATH + '/')) {
    const sym = decodeURIComponent(u.pathname.slice(GGC_PATH.length + 1));
    return { ok: true, status: 200, json: async () => payload(sym) };
  }
  if (u.pathname.endsWith('/scan')) return { ok: true, status: 200, json: async () => ({ state: 'closed', latest_at: null, text: 'served closed line' }) };
  if (/\/chart-maps\/gajjala(-1m|-audited)?$/.test(u.pathname)) {
    return { ok: true, status: 200, json: async () => boardFor(u.searchParams.get('sub') || 'bull_flag') };
  }
  return { ok: true, status: 200, json: async () => ({}) };
});
const framesSyms = () => fetchMock.mock.calls.map(([u]) => String(u)).filter((u) => u.includes(GGC_PATH + '/'))
  .map((u) => decodeURIComponent(u.split(GGC_PATH + '/')[1]));
const boardGets = () => fetchMock.mock.calls.filter(([u]) => /\/chart-maps\/gajjala(-1m|-audited)?\?/.test(String(u)));
const allPosts = () => fetchMock.mock.calls.filter(([, i]) => (i?.method || 'GET') === 'POST');

let store = new Map<string, string>();
function mem(seed: Record<string, string> = {}) {
  store = new Map<string, string>(Object.entries(seed));
  return {
    getItem: (k: string) => (store.has(k) ? store.get(k)! : null),
    setItem: (k: string, v: string) => { store.set(k, String(v)); },
    removeItem: (k: string) => { store.delete(k); }, clear: () => store.clear(),
  };
}
const ggwSnap = () => ['ggw.frames', 'ggw.stretchFrames', 'ggw.volAvg', 'ggw.dense'].map((k) => [k, store.get(k) ?? null]);

type V = 'gajjala' | 'gajjala_1m' | 'gajjala_audited';
async function mount(opts: { variant?: V; sub?: string } = {}) {
  const tab = opts.variant ?? 'gajjala';
  const r = render(
    <MemoryRouter initialEntries={[`/chart-maps?tab=${tab}&sub=${opts.sub ?? 'bull_flag'}`]}>
      {opts.variant ? <GajjalaBoard variant={opts.variant} /> : <GajjalaBoard />}
    </MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.gg-board')?.getAttribute('data-state')).toBe('loaded'));
  return r;
}
const card = (sym: string) => screen.getByTestId(`gg-tile-${sym}`);
const shownCards = (c: HTMLElement) => [...c.querySelectorAll('[data-testid^="gg-tile-"]')]
  .filter((e) => /^gg-tile-[A-Z]+$/.test(e.getAttribute('data-testid') || '') && !(e as HTMLElement).hidden)
  .map((e) => e.getAttribute('data-testid')!.slice('gg-tile-'.length));
const tileTfs = (sym: string) => [...card(sym).querySelectorAll('.ggw-frame')].map((f) => f.getAttribute('data-tf'));
const stretchTfs = () => [...document.querySelectorAll('.ggw-stretch .ggw-frame')].map((f) => f.getAttribute('data-tf'));
const chartIn = (root: ParentNode, sym: string, tf: string) =>
  (root.querySelector(`[data-testid="ggw-frame-${sym}-${tf}"] [data-testid="frame-chart"]`) as HTMLElement);
const barsOf = (sym: string, tf: string) => Number(chartIn(document, sym, tf).getAttribute('data-bars'));
const flush = () => act(async () => { await vi.advanceTimersByTimeAsync(20); });
/** ⤢ drew `tfs` AND its menu is mounted (the held options land one commit after the frames). */
const stretchIs = (tfs: string[]) => waitFor(() => {
  expect(stretchTfs()).toEqual(tfs);
  expect(screen.queryByTestId('ggc-sframes-btn')).not.toBeNull();
});
const tick = (prefix: string, tf: string) => {
  act(() => { fireEvent.click(screen.getByTestId(`${prefix}-btn`)); });
  act(() => { fireEvent.click(screen.getByTestId(`${prefix}-${tf}`)); });
  act(() => { fireEvent.click(screen.getByTestId(`${prefix}-btn`)); });
};
const quotes = (q: Record<string, unknown>, variant = 'gajjala') => ({ kind: 'quotes', variant, quotes: q });
const qt = (price: number, asOf: number) => ({ price, as_of_epoch: asOf, vs: null, size: 700 });
async function modeB(c?: HTMLElement) {
  await waitFor(() => expect(screen.getByTestId('ggw-frame-PFAI-5m')).toBeTruthy());
  await waitFor(() => expect(screen.getByTestId('ggw-frame-BKYI-5m')).toBeTruthy());
  await waitFor(() => expect(screen.getByTestId('ggc-frames-btn')).toBeTruthy());
  await flush();
  return c;
}

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  busHandlers.clear();
  fetchMock.mockClear();
  own15 = [];
  empty5 = new Set();
  boardFor = (sub) => (sub === 'track_record' ? trBoard() : sub === GG_TABLE_SUB ? tableBoard()
    : sub === 'bull_flag' ? sixBoard(own15) : (() => { const b = clone(HAND[sub] || HAND.bull_flag); b.sub = sub; return b; })());
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('EventSource', class {});
  vi.stubGlobal('localStorage', mem({ 'gg-card-watch': '1' }));
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  document.body.style.overflow = '';
});

describe('🚩 Mode B (👀 Watch layout) — the 5-min default', () => {
  it('every shown card draws ONE frame (5m) with one caption, no average line; the head button "5-min ▾"', async () => {
    const { container } = await mount();
    await modeB();
    expect(shownCards(container)).toEqual(['PFAI', 'BKYI']);
    for (const s of ['PFAI', 'BKYI']) {
      expect(tileTfs(s), s).toEqual(['5m']);
      expect(card(s).querySelectorAll('.ggw-cap'), s).toHaveLength(1);
      expect(screen.queryByTestId(`ggw-frame-${s}-15m`)).toBeNull();
      expect(screen.queryByTestId(`ggw-frame-${s}-1m`)).toBeNull();
      expect(chartIn(card(s), s, '5m').getAttribute('data-volavg')).toBe('false');
    }
    const b = screen.getByTestId('ggc-frames-btn');
    expect(b.textContent).toBe('5-min ▾');
    expect(b.getAttribute('title')).toBe(GGC_FRAMES_WORDS.boardTitle);
    expect(screen.getByTestId('ggc-frames').closest('.gg-cardwatch-head')).not.toBeNull();
    expect(container.querySelector('[data-frames]')).toBeNull();
  });

  it('[C1] a 15m card with an A+ beside 5m cards draws 15m then 5m, the A+ on its 15m; nothing is stored by drawing', async () => {
    own15 = ['PFAI'];
    await mount();
    await modeB();
    expect(tileTfs('PFAI')).toEqual(['15m', '5m']);
    expect(chartIn(card('PFAI'), 'PFAI', '15m').getAttribute('data-marks')).toBe('1');
    expect(chartIn(card('PFAI'), 'PFAI', '5m').getAttribute('data-marks')).toBe('0');
    expect(tileTfs('BKYI')).toEqual(['5m']);
    expect(screen.getByTestId('ggc-frames-btn').textContent).toBe('5-min ▾');
    expect(store.has('ggc.frames')).toBe(false);
    expect(store.has('ggc.stretchFrames')).toBe(false);
  });

  it('[C3] stored ggc.frames=3m (junk): the button reads "5-min ▾" AND every 5m card draws 5-min alone', async () => {
    vi.stubGlobal('localStorage', mem({ 'gg-card-watch': '1', 'ggc.frames': '3m' }));
    await mount();
    await modeB();
    expect(screen.getByTestId('ggc-frames-btn').textContent).toBe('5-min ▾');
    expect(tileTfs('PFAI')).toEqual(['5m']);
    expect(tileTfs('BKYI')).toEqual(['5m']);
  });

  it('never-blank: a card whose 5m frame is served empty draws all three (5m with its served words); the button unchanged', async () => {
    empty5 = new Set(['BKYI']);
    await mount();
    await waitFor(() => expect(screen.getByTestId('ggw-frame-BKYI-1m')).toBeTruthy());
    expect(tileTfs('BKYI')).toEqual(['15m', '5m', '1m']);
    expect(screen.getByTestId('ggw-frame-empty-BKYI-5m').textContent).toBe('served words: no 5-minute bars stored');
    expect(tileTfs('PFAI')).toEqual(['5m']);
    await waitFor(() => expect(screen.getByTestId('ggc-frames-btn').textContent).toBe('5-min ▾'));
  });

  it('tick 15-min → every shown card gains its 15m WITH its caption, order 15 → 5; ggc.frames = "5m,15m"', async () => {
    await mount();
    await modeB();
    tick('ggc-frames', '15m');
    for (const s of ['PFAI', 'BKYI']) {
      expect(tileTfs(s), s).toEqual(['15m', '5m']);
      expect(card(s).querySelectorAll('.ggw-cap'), s).toHaveLength(2);
    }
    expect(store.get('ggc.frames')).toBe('5m,15m');
    expect(screen.getByTestId('ggc-frames-btn').textContent).toBe('5-min · 15-min ▾');
  });

  it('NEGATIVE: the last ticked box is disabled (lastOn); a click changes nothing, storage unchanged', async () => {
    await mount();
    await modeB();
    act(() => { fireEvent.click(screen.getByTestId('ggc-frames-btn')); });
    const lone = screen.getByTestId('ggc-frames-5m') as HTMLInputElement;
    expect(lone.disabled).toBe(true);
    expect(lone.getAttribute('title')).toBe(GGW_FRAMES_WORDS.lastOn);
    act(() => { fireEvent.click(lone); });
    expect(store.has('ggc.frames')).toBe(false);
    expect(tileTfs('PFAI')).toEqual(['5m']);
  });

  it('NEGATIVE: a tick causes 0 frames GETs, 0 board GETs, 0 POSTs; the shown cards and the page do not move', async () => {
    const { container } = await mount();
    await modeB();
    const f0 = framesSyms().length;
    const b0 = boardGets().length;
    const p0 = allPosts().length;
    tick('ggc-frames', '15m');
    tick('ggc-frames', '1m');
    await flush();
    expect(framesSyms()).toHaveLength(f0);
    expect(boardGets()).toHaveLength(b0);
    expect(allPosts()).toHaveLength(p0);
    expect(shownCards(container)).toEqual(['PFAI', 'BKYI']);
  });

  it('NEGATIVE independence: the Watch\'s ggw.* stored → cards still 5-min, no line; card ticks (board AND ⤢) leave ggw.* byte-identical', async () => {
    vi.stubGlobal('localStorage', mem({
      'gg-card-watch': '1', 'ggw.frames': '1m', 'ggw.stretchFrames': '15m', 'ggw.volAvg': '1', 'ggw.dense': '12',
    }));
    const before = ggwSnap();
    await mount();
    await modeB();
    expect(tileTfs('PFAI')).toEqual(['5m']);
    expect(chartIn(card('PFAI'), 'PFAI', '5m').getAttribute('data-volavg')).toBe('false');
    tick('ggc-frames', '15m');
    act(() => { fireEvent.click(screen.getByTestId('ggc-frames-btn')); });
    act(() => { fireEvent.click(screen.getByTestId('ggc-frames-volavg')); });
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-PFAI'));
    await stretchIs(['5m']);
    tick('ggc-sframes', '1m');
    expect(ggwSnap()).toEqual(before);
    expect(store.get('ggc.frames')).toBe('5m,15m');
    expect(store.get('ggc.stretchFrames')).toBe('1m,5m');
    expect(store.get('ggc.volAvg')).toBe('1');
  });

  it('no served number changes: each card\'s text outside its charts and the drawn symbol order are identical under 5m and "*"', async () => {
    const textOf = (c: HTMLElement) => SIX.map((s) => {
      const n = c.querySelector(`[data-testid="gg-tile-${s}"]`)!.cloneNode(true) as HTMLElement;
      n.querySelectorAll('.ggw-charts').forEach((x) => x.remove());
      return n.textContent;
    });
    const pager = (c: HTMLElement) => [...c.querySelectorAll('.ggw-ptk')].map((e) => e.textContent);   // MOVED 2026-12-26: the chip's words are on its SEPA link
    const a = await mount();
    await modeB();
    const tA = textOf(a.container);
    const pA = pager(a.container);
    expect(pA.length).toBeGreaterThan(0);
    expect(pA.every(Boolean)).toBe(true);
    const oA = [...a.container.querySelectorAll('[data-testid^="gg-tile-"]')].map((e) => e.getAttribute('data-testid'));
    a.unmount();
    vi.stubGlobal('localStorage', mem({ 'gg-card-watch': '1', 'ggc.frames': '*' }));
    const b = await mount();
    await waitFor(() => expect(screen.getByTestId('ggw-frame-PFAI-1m')).toBeTruthy());
    await waitFor(() => expect(screen.getByTestId('ggw-frame-BKYI-1m')).toBeTruthy());
    expect(textOf(b.container)).toEqual(tA);
    expect(pager(b.container)).toEqual(pA);
    expect([...b.container.querySelectorAll('[data-testid^="gg-tile-"]')].map((e) => e.getAttribute('data-testid'))).toEqual(oA);
  });

  it('live: three batches inside one bucket with 15-min hidden, then 15-min on → its forming bar = a board with every frame on', async () => {
    const batches = async () => {
      await emit(quotes({ PFAI: qt(4.1, at(391, 5)) }));
      await emit(quotes({ PFAI: qt(4.3, at(391, 25)) }));
      await emit(quotes({ PFAI: qt(4.0, at(391, 45)) }));
      await flush();
    };
    const a = await mount();
    await modeB();
    await batches();
    tick('ggc-frames', '15m');
    const late = barsOf('PFAI', '15m');
    a.unmount();
    busHandlers.clear();
    vi.stubGlobal('localStorage', mem({ 'gg-card-watch': '1', 'ggc.frames': '*' }));
    await mount();
    await waitFor(() => expect(screen.getByTestId('ggw-frame-PFAI-15m')).toBeTruthy());
    await flush();
    expect(barsOf('PFAI', '15m')).toBe(STORED_3M);
    await batches();
    expect(barsOf('PFAI', '15m')).toBe(STORED_3M + 1);
    expect(late).toBe(STORED_3M + 1);
  });

  it('▶ keeps the menu mounted and the choice; unmount + mount reads the stored choice', async () => {
    const { container, unmount } = await mount();
    await modeB();
    tick('ggc-frames', '15m');
    fireEvent.click(screen.getByTestId('ggc-pager-next'));
    expect(screen.getByTestId('ggc-frames-btn').textContent).toBe('5-min · 15-min ▾');
    await waitFor(() => expect(screen.getByTestId('ggw-frame-TCRT-5m')).toBeTruthy());
    expect(shownCards(container)).toEqual(['TCRT', 'SCNI']);
    expect(tileTfs('TCRT')).toEqual(['15m', '5m']);
    unmount();
    await mount();
    await modeB();
    expect(tileTfs('PFAI')).toEqual(['15m', '5m']);
    expect(screen.getByTestId('ggc-frames-btn').textContent).toBe('5-min · 15-min ▾');
  });
});

describe('🚩 ⤢ from a Mode B tile', () => {
  it('5-min alone + ggc-sframes; a ⤢ tick writes ggc.stretchFrames only (and the reverse); ◀ ▶ and close + reopen keep it', async () => {
    await mount();
    await modeB();
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-PFAI'));
    const root = await screen.findByTestId('ggw-stretch');
    expect(root.getAttribute('data-kind')).toBe('card');
    await stretchIs(['5m']);
    expect(screen.getByTestId('ggc-sframes-btn').textContent).toBe('5-min ▾');
    tick('ggc-sframes', '15m');
    expect(stretchTfs()).toEqual(['15m', '5m']);
    expect(store.get('ggc.stretchFrames')).toBe('5m,15m');
    expect(store.has('ggc.frames')).toBe(false);
    expect(tileTfs('PFAI')).toEqual(['5m']);
    act(() => { fireEvent.keyDown(document, { key: 'ArrowRight' }); });
    await screen.findByTestId('ggw-stretch-tile-BKYI');
    await stretchIs(['15m', '5m']);
    act(() => { fireEvent.keyDown(document, { key: 'Escape' }); });
    expect(screen.queryByTestId('ggw-stretch')).toBeNull();
    tick('ggc-frames', '1m');
    expect(store.get('ggc.frames')).toBe('1m,5m');
    expect(store.get('ggc.stretchFrames')).toBe('5m,15m');
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-PFAI'));
    await screen.findByTestId('ggw-stretch-tile-PFAI');
    await stretchIs(['15m', '5m']);
  });
});

/* 2026-11-28 D2: the Watch layout is the default again (Ajay: “default view should be exact same as Watch list pretty
 * much in all Gajjalas”) — Mode A is now a stored '0' (the 📺 button). */
describe('🚩 default = the Watch layout; Mode A (📺 small cards) on a stored "0"', () => {
  it('nothing stored → Mode B: one 5-min chart per card, the head menu "5-min ▾"', async () => {
    vi.stubGlobal('localStorage', mem());
    const { container } = await mount();
    await modeB();
    expect(container.querySelector('.cm-grid')).toBeNull();
    expect(tileTfs('PFAI')).toEqual(['5m']);
    expect(screen.getByTestId('ggc-frames-btn').textContent).toBe('5-min ▾');
  });

  it('NEGATIVE stored "0": no ggc-frames, today\'s .cm-grid, 0 frames GETs; a click opens ⤢ on 5-min alone with the menu', async () => {
    vi.stubGlobal('localStorage', mem({ 'gg-card-watch': '0' }));
    const { container } = await mount();
    await waitFor(() => expect(container.querySelector('.cm-grid')).not.toBeNull());
    await flush();
    expect(screen.queryByTestId('ggc-frames')).toBeNull();
    expect(framesSyms()).toHaveLength(0);
    fireEvent.click(screen.getByTestId('chart-PFAI'));
    await stretchIs(['5m']);
    expect(screen.getByTestId('ggc-sframes-btn').textContent).toBe('5-min ▾');
    expect(framesSyms()).toEqual(['PFAI']);
  });

  it('[C1] a click on the 15m card opens ⤢ on 15-min over 5-min with the A+; its 15-min box ticked (ownOn); a click ticks it INTO the choice', async () => {
    own15 = ['PFAI'];
    vi.stubGlobal('localStorage', mem({ 'gg-card-watch': '0' }));
    await mount();
    fireEvent.click(screen.getByTestId('chart-PFAI'));
    await stretchIs(['15m', '5m']);
    const st = screen.getByTestId('ggw-stretch');
    expect(chartIn(st, 'PFAI', '15m').getAttribute('data-marks')).toBe('1');
    expect(screen.getByTestId('ggc-sframes-btn').textContent).toBe('5-min · 15-min ▾');
    act(() => { fireEvent.click(screen.getByTestId('ggc-sframes-btn')); });
    const b15 = screen.getByTestId('ggc-sframes-15m') as HTMLInputElement;
    expect(b15.checked).toBe(true);
    expect(b15.disabled).toBe(false);
    expect(b15.getAttribute('title')).toBe(GGC_FRAMES_WORDS.ownOn);
    expect(store.has('ggc.stretchFrames')).toBe(false);
    /* D1: the own box is a tick INTO the stored choice, never an untick */
    act(() => { fireEvent.click(b15); });
    expect(store.get('ggc.stretchFrames')).toBe('5m,15m');
    expect(stretchTfs()).toEqual(['15m', '5m']);
    const b15b = screen.getByTestId('ggc-sframes-15m') as HTMLInputElement;
    expect(b15b.checked).toBe(true);
    expect(b15b.hasAttribute('data-extra')).toBe(false);
  });
});

/* 2026-11-28 D1 — the stuck-box trap (verifier): on a card READ ON 5-MIN the own-frame rule no longer fires, so the card
 * draws exactly the ticked frames and every box stays reachable. */
describe('🚩 D1 no stuck box — a 5m-read card draws exactly the ticked frames', () => {
  it('board head: tick 15-min, untick 5-min → the 5m cards draw 15-min alone and the 5-min box is unticked AND enabled', async () => {
    await mount();
    await modeB();
    tick('ggc-frames', '15m');
    tick('ggc-frames', '5m');
    expect(store.get('ggc.frames')).toBe('15m');
    for (const s of ['PFAI', 'BKYI']) expect(tileTfs(s), s).toEqual(['15m']);
    expect(screen.getByTestId('ggc-frames-btn').textContent).toBe('15-min ▾');
    act(() => { fireEvent.click(screen.getByTestId('ggc-frames-btn')); });
    const b5 = screen.getByTestId('ggc-frames-5m') as HTMLInputElement;
    expect(b5.checked).toBe(false);
    expect(b5.disabled).toBe(false);
    act(() => { fireEvent.click(b5); });
    expect(store.get('ggc.frames')).toBe('5m,15m');
  });

  it('NEGATIVE: a 15m-read card still keeps its 15-min when only 1-min is stored; the 5m cards draw 1-min alone', async () => {
    own15 = ['PFAI'];
    vi.stubGlobal('localStorage', mem({ 'gg-card-watch': '1', 'ggc.frames': '1m' }));
    await mount();
    await waitFor(() => expect(screen.getByTestId('ggw-frame-PFAI-15m')).toBeTruthy());
    await waitFor(() => expect(screen.getByTestId('ggw-frame-BKYI-1m')).toBeTruthy());
    expect(tileTfs('PFAI')).toEqual(['15m', '1m']);
    expect(tileTfs('BKYI')).toEqual(['1m']);
  });
});

describe('🚩 the other boards and subs', () => {
  it('🧪 Audited: Mode B one chart per card; ⤢ one chart', async () => {
    await mount({ variant: 'gajjala_audited' });
    await modeB();
    expect(tileTfs('PFAI')).toEqual(['5m']);
    expect(screen.getByTestId('ggc-frames-btn').textContent).toBe('5-min ▾');
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-PFAI'));
    await stretchIs(['5m']);
  });

  it('NEGATIVE the 1-min page: no board menu; its ⤢ draws three frames and no menu, even with ggc.* stored', async () => {
    vi.stubGlobal('localStorage', mem({ 'gg-card-watch': '1', 'ggc.frames': '5m', 'ggc.stretchFrames': '5m', 'ggc.volAvg': '0' }));
    const { container } = await mount({ variant: 'gajjala_1m' });
    await waitFor(() => expect(container.querySelector('.cm-grid')).not.toBeNull());
    expect(screen.queryByTestId('ggc-frames')).toBeNull();
    fireEvent.click(screen.getByTestId('chart-PFAI'));
    await waitFor(() => expect(stretchTfs()).toEqual(['15m', '5m', '1m']));
    expect(screen.queryByTestId('ggc-sframes')).toBeNull();
  });

  it('NEGATIVE 🏁 / 📋 / 📓 / 🎯 subs: no menu, no frames GET', async () => {
    for (const sub of ['track_record', GG_TABLE_SUB, 'playbook', 'poc']) {
      const r = await mount({ sub });
      await flush();
      expect(screen.queryByTestId('ggc-frames'), sub).toBeNull();
      expect(screen.queryByTestId('gg-cardwatch'), sub).toBeNull();
      r.unmount();
    }
    expect(framesSyms()).toHaveLength(0);
  });

  it('phone (640 px): the menu in the head, the per-screen pick not, one frame per tile', async () => {
    vi.stubGlobal('matchMedia', (q: string) => ({
      matches: q.includes('max-width: 640px'), media: q, addEventListener: () => {}, removeEventListener: () => {},
      addListener: () => {}, removeListener: () => {}, onchange: null, dispatchEvent: () => false,
    }));
    const { container } = await mount();
    await waitFor(() => expect(screen.getByTestId('ggw-frame-PFAI-5m')).toBeTruthy());
    await waitFor(() => expect(screen.getByTestId('ggc-frames')).toBeTruthy());
    expect(shownCards(container)).toEqual(['PFAI']);
    const head = container.querySelector('.gg-cardwatch-head')!;
    expect(within(head as HTMLElement).getByTestId('ggc-frames')).toBeTruthy();
    expect(screen.queryByTestId('ggc-layout')).toBeNull();
    expect(head.querySelector('[data-testid^="ggc-layout"]')).toBeNull();
    expect(tileTfs('PFAI')).toEqual(['5m']);
  });
});

describe('🚩 source guards', () => {
  it('the cards never name the Watch\'s readers; the Watch never names the cards\' keys; the fold stays ungated; fx= last', async () => {
    const board = await readSource('src/components/GajjalaBoard.tsx');
    const grid = await readSource('src/components/GgCardGrid.tsx');
    const view = await readSource('src/components/GgCardView.tsx');
    for (const [name, src] of [['GajjalaBoard', board], ['GgCardGrid', grid], ['GgCardView', view]] as const) {
      for (const bad of ['useGgwFrames(', 'readGgwFrames', 'readGgwStretchFrames', 'readGgwVolAvg']) {
        expect(src.includes(bad), `${name} ${bad}`).toBe(false);
      }
    }
    for (const [name, src] of [['GgCardGrid', grid], ['GgCardView', view]] as const) {
      expect(src.includes('tags='), name).toBe(false);
      expect(/bounce/i.test(src), name).toBe(false);
      expect(src.includes('04:00'), name).toBe(false);
    }
    expect(view.includes('siNote')).toBe(false);
    const hook = await readSource('src/hooks/useGgCardWatch.ts');
    expect(hook.includes('ggwFrameMetas(')).toBe(true);
    expect(hook.includes('ggcFrames')).toBe(false);
    const watch = await readSource('src/components/GajjalaWatchBoard.tsx');
    expect(watch.includes('useGgcFrames')).toBe(false);
    expect(watch.includes('ggc.')).toBe(false);
    expect(board.includes("boardSeq={boardSeq} look={lookOn ? 'video' : undefined}")).toBe(true);
    const tag = board.slice(board.indexOf('<GgCardView '), board.indexOf('/>', board.indexOf('<GgCardView ')));
    expect(tag.indexOf('fx=')).toBeGreaterThan(tag.indexOf('onStep='));
    expect(tag.indexOf('onStep=')).toBeGreaterThan(0);
  });
});
