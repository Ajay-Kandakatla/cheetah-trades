import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import hand from './__fixtures__/gajjala_board_2026_10_13.json';
import watchFixture from './__fixtures__/gajjala_watch_board_2026_11_15.json';
import { GGC_PATH, GGC_STRETCH_ORDER } from '../lib/gajjalaCardView';
import { GG_LOOK_LS, GG_LOOK_VIDEO_PB_JOIN, GG_LOOK_VIDEO_TITLE } from '../lib/gajjala';
import { GGW_PB_KEY } from '../lib/ggwPbLines';
import { openViewTestId } from '../lib/cardLinks';

/* 📍 Pullback lines on the REAL 🚩 board (2026-12-02, spec pblines rev 5 §3.4 / §4.6, WP fe-gg).
 *
 * Ajay 2026-12-02: "Can you add a new logic to add good potential entry lines on these watch lists.. Like after pull
 * backs like now line vs Better entries based on the AMD or ICT type of logic please".
 *
 * 🔴 Outside Gajjala's playbook. Display only. UNMEASURED. The REAL board, hooks, Watch Tile / Frame / GgwFramesMenu /
 * GgCardView and the REAL PatternChart (wrapped only to record the tile it is handed). Boards are CLONES of the frozen
 * 2026-10-13 hand fixture; the card frames answer is CLONES of the 2026-11-15 Watch fixture's OMH frames (fixtures never
 * edited). The served 📍 block / lines / words are hand-built here in the served shape (src "pb", tone alt_entry, ctx).
 * NEGATIVES: the small-card layout NEVER draws a 📍 line (key absent, '1', '0') and shows no fold / checkbox [C4]; a board
 * without pb_toggle has no 📍 item and the exact 📺 title; 🧪 Audited draws nothing 📍 [C10]; the small card's chart gets
 * a stable tile object across renders [C10]. */

const chartProps: any[] = [];
vi.mock('../lib/eventBus', () => ({ subscribe: () => () => undefined }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
vi.mock('./PatternChart', async (importOriginal) => {
  const m: any = await importOriginal();
  const Real = m.PatternChart;
  return { ...m, PatternChart: (props: any) => { chartProps.push(props); return <Real {...props} />; } };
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

const HAND: Record<string, any> = (hand as any).boards;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));

/* The served shapes (backend chart_maps/gajjala_watch/pb_lines): the lines ride in the card's `lines` after BUY / STOP. */
const PB_LINES = [
  { price: 4.05, label: 'FVG 4.05', tone: 'alt_entry', src: 'pb', ctx: true },
  { price: 4.0, label: 'AMD 4.00', tone: 'alt_entry', src: 'pb', ctx: true },
];
const PB_BLOCK = {
  title: 'served 📍 title · 5-min bar 10:25', as_of: '10:27',
  rows: [{ kind: 'fvg', text: 'served FVG row words' }, { kind: 'amd', text: 'served AMD row words' }],
};
const PB_TEXT = 'served UNMEASURED note words';
const PB_TOGGLE = { label: '📍 served checkbox label', title: 'served checkbox title' };

type BoardOpts = { pb?: boolean; toggle?: boolean; tab?: string };
/** The 🚩 bull_flag board; PFAI carries the 📍 block + lines when `pb`; the board words when `toggle`. */
function board(o: BoardOpts = {}): any {
  const b = clone(HAND.bull_flag);
  b.session = { ...b.session, refresh_sec: 0 };
  if (o.tab) b.tab = o.tab;
  if (o.pb !== false) {
    b.tiles[0].lines = [...b.tiles[0].lines, ...clone(PB_LINES)];
    b.tiles[0].pb_lines = clone(PB_BLOCK);
  }
  if (o.toggle !== false && o.pb !== false) {
    b.pb_text = PB_TEXT;
    b.pb_toggle = clone(PB_TOGGLE);
  }
  return b;
}

/* The card frames answer — OMH's frames relabelled 15m / 5m / 1m (the cards5m harness). */
const START = Date.UTC(2026, 10, 13, 9, 0, 0) / 1000;
const SRC_TF: Record<string, string> = { '15m': '3m', '5m': '5m', '1m': '1m' };
const SRC_MIN: Record<string, number> = { '15m': 3, '5m': 5, '1m': 1 };
const LABEL: Record<string, string> = { '15m': '15-min', '5m': '5-min', '1m': '1-min' };
function frame(sym: string, tf: string) {
  const f = clone((watchFixture as any).rows[0].frames.find((x: any) => x.tf === SRC_TF[tf]));
  f.tf = tf; f.label = LABEL[tf];
  f.tile.symbol = sym; f.tile.href = '';
  f.tile.lines = []; f.tile.bands = []; f.tile.markers = [];
  f.axis.start_epoch = START; f.axis.frame_min = SRC_MIN[tf];
  f.ema_tail = null; f.as_of_et = '10:30'; f.stale = false; f.empty_text = null;
  return f;
}
const framesAnswer = (sym: string) => ({
  state: 'ok', symbol: sym, session: '2026-11-13', is_today: true, in_window: true, as_of_et: '10:30', stale: false,
  text: null, frames: GGC_STRETCH_ORDER.map((tf) => frame(sym, tf)),
});

let boardFor: () => any = () => board();
const fetchMock = vi.fn(async (url: string) => {
  const u = new URL(String(url), 'http://x');
  const ok = (body: any) => ({ ok: true, status: 200, json: async () => body });
  if (u.pathname.startsWith(GGC_PATH + '/')) return ok(framesAnswer(decodeURIComponent(u.pathname.slice(GGC_PATH.length + 1))));
  if (u.pathname.endsWith('/scan')) return ok({ state: 'closed', latest_at: null, text: 'served closed line' });
  if (/\/chart-maps\/gajjala(-1m|-audited)?$/.test(u.pathname)) return ok(boardFor());
  return ok({});
});

let store = new Map<string, string>();
function mem(seed: Record<string, string> = {}) {
  store = new Map<string, string>(Object.entries(seed));
  return {
    getItem: (k: string) => (store.has(k) ? store.get(k)! : null),
    setItem: (k: string, v: string) => { store.set(k, String(v)); },
    removeItem: (k: string) => { store.delete(k); }, clear: () => store.clear(),
  };
}

type V = 'gajjala' | 'gajjala_audited';
function ui(variant: V) {
  return (
    <MemoryRouter initialEntries={[`/chart-maps?tab=${variant}&sub=bull_flag`]}>
      <GajjalaBoard variant={variant} />
    </MemoryRouter>
  );
}
async function mount(variant: V = 'gajjala') {
  const r = render(ui(variant));
  await waitFor(() => expect(r.container.querySelector('.gg-board')?.getAttribute('data-state')).toBe('loaded'));
  return r;
}
/** The 👀 Watch layout is up: PFAI's 5-min frame drew its chart and the card ▾ menu is mounted. */
async function watchLayout() {
  await waitFor(() => expect(screen.getByTestId('ggw-frame-PFAI-5m').querySelector('svg.cm-svg')).not.toBeNull());
  await waitFor(() => expect(screen.getByTestId('ggc-frames-btn')).toBeTruthy());
}
/** The small-card layout is up: PFAI's own chart is drawn. */
async function smallCards() {
  await waitFor(() => expect(screen.getByTestId('gg-tile-PFAI').querySelector('svg.cm-svg')).not.toBeNull());
}
const card = (sym: string) => screen.getByTestId(`gg-tile-${sym}`);
const tones = (root: ParentNode, tone: string) => root.querySelectorAll(`line[data-tone="${tone}"]`).length;
const lookBtn = () => screen.getByTestId('gg-look-video');
const openMenu = () => act(() => { fireEvent.click(screen.getByTestId('ggc-frames-btn')); });

beforeEach(() => {
  chartProps.length = 0;
  fetchMock.mockClear();
  boardFor = () => board();
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('EventSource', class {});
  vi.stubGlobal('localStorage', mem());
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  document.body.style.overflow = '';
});

describe('📍 the 👀 Watch layout (default ON) + 📺 (default ON), storage absent', () => {
  it('the card draws alt_entry lines; the fold shows the served rows + pb_text; the ▾ menu shows the 📍 checkbox', async () => {
    await mount();
    await watchLayout();
    const pf = card('PFAI');
    const fr = screen.getByTestId('ggw-frame-PFAI-5m');
    expect(tones(fr, 'alt_entry')).toBe(2);
    expect(tones(fr, 'buy')).toBe(1);
    expect(tones(fr, 'stop')).toBe(1);
    const fold = within(pf).getByTestId('ggw-pb-fold-PFAI');
    expect(fold.tagName).toBe('DETAILS');
    expect((fold as HTMLDetailsElement).open).toBe(false);
    expect(within(fold).getAllByTestId('ggw-pb-row').map((e) => e.textContent)).toEqual(['served FVG row words', 'served AMD row words']);
    expect(within(fold).getByTestId('ggw-pb-note').textContent).toBe(PB_TEXT);
    /* NEGATIVE: the card without a block draws none and has no fold */
    expect(tones(card('BKYI'), 'alt_entry')).toBe(0);
    expect(screen.queryByTestId('ggw-pb-fold-BKYI')).toBeNull();
    openMenu();
    const box = screen.getByTestId('ggc-frames-pblines') as HTMLInputElement;
    expect(box.checked).toBe(true);
    expect(box.closest('label')!.textContent).toContain(PB_TOGGLE.label);
    expect(box.closest('label')!.getAttribute('title')).toBe(PB_TOGGLE.title);
    expect(store.has(GGW_PB_KEY)).toBe(false);                     // drawing writes no storage
  });

  it('unticking removes the lines and the fold and writes ggw.pblines = "0"; BUY / STOP stay', async () => {
    await mount();
    await watchLayout();
    openMenu();
    act(() => { fireEvent.click(screen.getByTestId('ggc-frames-pblines')); });
    await waitFor(() => expect(tones(screen.getByTestId('ggw-frame-PFAI-5m'), 'alt_entry')).toBe(0));
    expect(tones(screen.getByTestId('ggw-frame-PFAI-5m'), 'buy')).toBe(1);
    expect(tones(screen.getByTestId('ggw-frame-PFAI-5m'), 'stop')).toBe(1);
    expect(screen.queryByTestId('ggw-pb-fold-PFAI')).toBeNull();
    expect(store.get(GGW_PB_KEY)).toBe('0');
    expect((screen.getByTestId('ggc-frames-pblines') as HTMLInputElement).checked).toBe(false);
  });

  it('a stored "0" starts unticked: no line, no fold', async () => {
    vi.stubGlobal('localStorage', mem({ [GGW_PB_KEY]: '0' }));
    await mount();
    await watchLayout();
    expect(tones(card('PFAI'), 'alt_entry')).toBe(0);
    expect(screen.queryByTestId('ggw-pb-fold-PFAI')).toBeNull();
  });

  it('⤢ GgCardView (mocked GET) shows the lines + the fold', async () => {
    await mount();
    await watchLayout();
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-PFAI'));
    const root = await screen.findByTestId('ggw-stretch');
    await waitFor(() => expect(root.querySelector('svg.cm-svg')).not.toBeNull());
    expect(tones(root, 'alt_entry')).toBeGreaterThanOrEqual(2);
    expect(within(root).getByTestId('ggw-pb-fold-PFAI')).toBeTruthy();
  });

  it('📺 title with pb_toggle in the Watch layout = GG_LOOK_VIDEO_TITLE + GG_LOOK_VIDEO_PB_JOIN + the served label', async () => {
    await mount();
    await watchLayout();
    expect(lookBtn().getAttribute('title')).toBe(`${GG_LOOK_VIDEO_TITLE}${GG_LOOK_VIDEO_PB_JOIN}${PB_TOGGLE.label}`);
  });
});

describe('📍 NEGATIVES — boards that do not serve it', () => {
  it('a board without pb_toggle → no 📍 item in the card menu; the 📺 title is exactly GG_LOOK_VIDEO_TITLE', async () => {
    boardFor = () => board({ toggle: false });
    await mount();
    await watchLayout();
    openMenu();
    expect(screen.getByTestId('ggc-frames-menu')).toBeTruthy();
    expect(screen.queryByTestId('ggc-frames-pblines')).toBeNull();
    expect(lookBtn().getAttribute('title')).toBe(GG_LOOK_VIDEO_TITLE);
  });

  it('🧪 Audited (no served block) → no line, no checkbox, no fold; the 📺 title exact', async () => {
    boardFor = () => board({ pb: false, tab: 'gajjala_audited' });
    await mount('gajjala_audited');
    await watchLayout();
    expect(document.querySelectorAll('line[data-tone="alt_entry"]').length).toBe(0);
    expect(document.querySelector('[data-testid^="ggw-pb-fold-"]')).toBeNull();
    openMenu();
    expect(screen.queryByTestId('ggc-frames-pblines')).toBeNull();
    expect(lookBtn().getAttribute('title')).toBe(GG_LOOK_VIDEO_TITLE);
  });
});

describe('📍 [C4] the small-card layout NEVER draws a 📍 line', () => {
  for (const seed of [null, '1', '0'] as const) {
    it(`ggw.pblines ${seed === null ? 'absent' : `'${seed}'`}: no alt_entry, no FVG / AMD label, BUY / STOP as baseline, no fold / checkbox`, async () => {
      vi.stubGlobal('localStorage', mem(seed === null
        ? { 'gg-card-watch': '0' } : { 'gg-card-watch': '0', [GGW_PB_KEY]: seed }));
      await mount();
      await smallCards();
      const pf = card('PFAI');
      expect(tones(pf, 'alt_entry')).toBe(0);
      expect(document.querySelectorAll('line[data-tone="alt_entry"]').length).toBe(0);
      expect(pf.textContent).not.toContain('FVG 4.05');
      expect(pf.textContent).not.toContain('AMD 4.00');
      expect(screen.queryByTestId('ggw-pb-fold-PFAI')).toBeNull();
      expect(screen.queryByTestId('ggc-frames-btn')).toBeNull();
      expect(screen.queryByTestId('ggc-frames-pblines')).toBeNull();
      const buy = tones(pf, 'buy');
      const stop = tones(pf, 'stop');
      expect(buy).toBeGreaterThan(0);
      expect(stop).toBeGreaterThan(0);
      /* the 📺 title in this layout, WITH pb_toggle served: exact */
      expect(lookBtn().getAttribute('title')).toBe(GG_LOOK_VIDEO_TITLE);
    });
  }

  it('BUY / STOP on the small card are the same counts as a board with no 📍 at all (look on and off)', async () => {
    const counts = async (pb: boolean, look: string) => {
      boardFor = () => board({ pb });
      vi.stubGlobal('localStorage', mem({ 'gg-card-watch': '0', [GG_LOOK_LS]: look }));
      const r = await mount();
      await smallCards();
      const pf = card('PFAI');
      const out = [tones(pf, 'buy'), tones(pf, 'stop'), tones(pf, 'alt_entry')];
      r.unmount();
      return out;
    };
    for (const look of ['1', '0']) {
      const base = await counts(false, look);
      const withPb = await counts(true, look);
      expect(withPb, `look ${look}`).toEqual(base);
      expect(withPb[2]).toBe(0);
    }
  });

  it('opening ⤢ from that small card DOES show the lines + the fold', async () => {
    vi.stubGlobal('localStorage', mem({ 'gg-card-watch': '0' }));
    await mount();
    await smallCards();
    fireEvent.click(within(card('PFAI')).getByTestId(openViewTestId('PFAI')));
    const root = await screen.findByTestId('ggw-stretch');
    await waitFor(() => expect(root.querySelector('svg.cm-svg')).not.toBeNull());
    expect(tones(root, 'alt_entry')).toBeGreaterThanOrEqual(2);
    expect(within(root).getByTestId('ggw-pb-fold-PFAI')).toBeTruthy();
  });

  it('[C10] memo: the small card\'s chart gets the SAME tile object across renders (nothing to hide → the card itself)', async () => {
    vi.stubGlobal('localStorage', mem({ 'gg-card-watch': '0' }));
    const r = await mount();
    await smallCards();
    const last = (sym: string) => [...chartProps].reverse().find((p) => !p.chartOnly && p.tile?.symbol === sym)?.tile;
    const pf1 = last('PFAI');
    const bk1 = last('BKYI');
    expect(pf1.lines.some((l: any) => l.src === 'pb')).toBe(false);
    expect(pf1.lines.map((l: any) => l.tone)).toEqual(['buy', 'stop']);
    expect(bk1.lines.some((l: any) => l.src === 'pb')).toBe(false);
    const n = chartProps.length;
    r.rerender(ui('gajjala'));
    await waitFor(() => expect(chartProps.length).toBeGreaterThan(n));
    expect(Object.is(last('PFAI'), pf1)).toBe(true);                // the cached filtered copy, not a new one
    expect(Object.is(last('BKYI'), bk1)).toBe(true);                // nothing to hide → the same tile
  });
});

describe('📺 the title words [C10]', () => {
  it('GG_LOOK_VIDEO_TITLE is unchanged: no 📍 / Pullback; still names 4 AM + Reversal Squeeze; no edge / bounce / better entr', () => {
    expect(GG_LOOK_VIDEO_TITLE).not.toContain('📍');
    expect(GG_LOOK_VIDEO_TITLE).not.toMatch(/pullback/i);
    expect(GG_LOOK_VIDEO_TITLE).toContain('4 AM');
    expect(GG_LOOK_VIDEO_TITLE).toContain('Reversal Squeeze');
    for (const w of ['edge', 'bounce', 'better entr']) expect(GG_LOOK_VIDEO_TITLE.toLowerCase()).not.toContain(w);
  });
  it('NEGATIVE: GG_LOOK_VIDEO_PB_JOIN holds none of edge / bounce / better / signal, and names no stock word', () => {
    expect(GG_LOOK_VIDEO_PB_JOIN.trim().length).toBeGreaterThan(0);
    for (const w of ['edge', 'bounce', 'better', 'signal', 'fvg', 'amd']) expect(GG_LOOK_VIDEO_PB_JOIN.toLowerCase()).not.toContain(w);
  });
});
