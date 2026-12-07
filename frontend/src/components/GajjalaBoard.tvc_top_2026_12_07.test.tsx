/* ⇄ The ONE TV | House switch in the 🚩 Gajjala's (5) row (2026-12-07, spec tvdefault rev 2 §3.8 / §4.3, WP fe-mount).
 * Ajay 2026-12-07: "Can you default trading view on the top not the button on the chart itself the house button but on the
 * top." · "Also make it available on all Gajjals tabs and hide the gajjals audited tab.. Not using it".
 * The GajjalaBoard.card_watch.test.tsx harness: the REAL board + card grid + Watch tile, PatternChart and the chips mocked,
 * fetch routed, the bus hand-driven; boards are CLONES of the frozen 2026-10-13 hand fixture, the frames answer CLONES of the
 * 2026-11-15 Watch fixture. `./TvcChart` is a stub. The page's TvcScopeContext is given per test. NEGATIVES: the 1-min page,
 * a non-owner, no provider and a board with no card → no switch; the classic small cards stay PatternChart whatever the pick. */
import { act, render, screen, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import hand from './__fixtures__/gajjala_board_2026_10_13.json';
import watchFixture from './__fixtures__/gajjala_watch_board_2026_11_15.json';
import { GGC_PATH, GGC_STRETCH_ORDER, GGC_WATCH_LS } from '../lib/gajjalaCardView';
import { GGW_STRETCH } from '../lib/gajjalaWatch';
import { TvcScopeContext, resetTvcStoreForTests, type TvcScopeValue } from '../lib/tvcStore';
import { TVC_WORDS } from '../lib/tvcBars';

const busHandlers = new Map<string, Set<(e: any) => void>>();
vi.mock('../lib/eventBus', () => ({
  subscribe: (type: string, fn: (e: any) => void) => {
    let s = busHandlers.get(type);
    if (!s) { s = new Set(); busHandlers.set(type, s); }
    s.add(fn);
    return () => { busHandlers.get(type)?.delete(fn); };
  },
}));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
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
vi.mock('../hooks/useBounceRoom', () => ({
  useBounceRoom: () => ({ map: new Map(), payload: null, loading: false, error: null, pending: 0 }),
}));
vi.mock('./TvcChart', () => ({
  default: (p: any) => <div data-testid={`tvc-chart-${p.symbol}`}>{`${p.symbol} ${JSON.stringify(p.levels)}`}</div>,
}));

import GajjalaBoard from './GajjalaBoard';

const HAND: Record<string, any> = (hand as any).boards;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const OWNER: TvcScopeValue = { on: true, watch: false, owner: true };
const NONE = 'none' as const;

const START = Date.UTC(2026, 10, 13, 9, 0, 0) / 1000;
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
const payload = (sym: string) => ({
  state: 'ok', symbol: sym, session: '2026-11-13', is_today: true, in_window: true, as_of_et: '10:30', stale: false,
  text: null, frames: GGC_STRETCH_ORDER.map((tf) => frame(sym, tf)),
});

let boardFor: () => any = () => clone(HAND.bull_flag);
const emptyBoard = () => { const b = clone(HAND.bull_flag); b.tiles = []; return b; };
const fetchMock = vi.fn(async (url: string) => {
  const u = new URL(String(url), 'http://x');
  if (u.pathname.startsWith(GGC_PATH + '/')) {
    const sym = decodeURIComponent(u.pathname.slice(GGC_PATH.length + 1));
    return { ok: true, status: 200, json: async () => payload(sym) };
  }
  if (u.pathname.endsWith('/scan')) return { ok: true, status: 200, json: async () => ({ state: 'closed', latest_at: null, text: 'served closed line' }) };
  if (/\/chart-maps\/gajjala(-1m|-audited)?$/.test(u.pathname)) return { ok: true, status: 200, json: async () => boardFor() };
  return { ok: true, status: 200, json: async () => ({}) };
});

function mem(seed: Record<string, string> = {}) {
  const m = new Map<string, string>(Object.entries(seed));
  return {
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(),
  };
}

type V = 'gajjala' | 'gajjala_1m' | 'gajjala_audited';
async function mount(opts: { variant?: V; scope?: TvcScopeValue | typeof NONE } = {}) {
  const tab = opts.variant ?? 'gajjala';
  const scope = opts.scope ?? OWNER;
  const board = opts.variant ? <GajjalaBoard variant={opts.variant} /> : <GajjalaBoard />;
  const inner: ReactNode = scope === NONE ? board : <TvcScopeContext.Provider value={scope}>{board}</TvcScopeContext.Provider>;
  const r = render(<MemoryRouter initialEntries={[`/chart-maps?tab=${tab}&sub=bull_flag`]}>{inner}</MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.gg-board')?.getAttribute('data-state')).toBe('loaded'));
  await act(async () => { await vi.advanceTimersByTimeAsync(20); });
  return r;
}
const tops = (c: ParentNode) => Array.from(c.querySelectorAll('[data-testid="tvc-top"]')) as HTMLElement[];

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  busHandlers.clear();
  fetchMock.mockClear();
  boardFor = () => clone(HAND.bull_flag);
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('EventSource', class {});
  vi.stubGlobal('localStorage', mem({ [GGC_WATCH_LS]: '1' }));
  resetTvcStoreForTests();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  document.body.style.overflow = '';
  resetTvcStoreForTests();
});

describe('🚩 (5) row — the ONE switch', () => {
  it('default board, {on, owner}: exactly ONE tvc-top in the (5) row, right after gg-card-watch, data-scope "cards", no ⤢ mark', async () => {
    const { container } = await mount();
    await waitFor(() => expect(screen.getByTestId('gg-cardwatch')).toBeTruthy());
    const t = tops(container);
    expect(t).toHaveLength(1);
    const row = container.querySelector('.cm-phase') as HTMLElement;
    expect(row.contains(t[0])).toBe(true);
    const toggle = screen.getByTestId('gg-card-watch');
    expect(toggle.nextElementSibling).toBe(t[0]);
    expect(t[0].getAttribute('data-scope')).toBe('cards');
    expect(t[0].querySelector('[data-testid="tvc-top-scope"]')).toBeNull();
    expect((t[0].querySelector('[data-testid="tvc-top-tv"]') as HTMLElement).className).toBe('cm-phase-btn tvc-top-btn cm-phase-on');
    expect((t[0].querySelector('[data-testid="tvc-top-tv"]') as HTMLElement).title).toBe(TVC_WORDS.topTvTitle);
  });
  it('the Watch-layout cards draw the TV chart once their frames are in (TV is the default)', async () => {
    const { container } = await mount();
    await waitFor(() => expect(container.querySelector('[data-testid="gg-cardwatch"] [data-testid^="tvc-host-"]')).toBeTruthy());
    expect(container.querySelector('[data-testid^="tvc-flip-"]')).toBeNull();
  });
  it('variant gajjala_audited under the scope → the switch is there', async () => {
    const { container } = await mount({ variant: 'gajjala_audited' });
    expect(tops(container)).toHaveLength(1);
  });
  it('NEGATIVE: variant gajjala_1m → no switch (the Watch layout is not offered there)', async () => {
    const { container } = await mount({ variant: 'gajjala_1m' });
    expect(screen.queryByTestId('gg-card-watch')).toBeNull();
    expect(tops(container)).toHaveLength(0);
  });
  it('NEGATIVE: {on, owner: false} → no switch, and the cards draw the House frames', async () => {
    const { container } = await mount({ scope: { on: true, watch: false, owner: false } });
    await waitFor(() => expect(container.querySelector('[data-testid="gg-cardwatch"] figure.ggw-frame')).toBeTruthy());
    expect(tops(container)).toHaveLength(0);
    expect(container.querySelector('[data-testid^="tvc-host-"]')).toBeNull();
  });
  it('NEGATIVE: no provider → no switch, no TV chart', async () => {
    const { container } = await mount({ scope: NONE });
    await waitFor(() => expect(container.querySelector('[data-testid="gg-cardwatch"] figure.ggw-frame')).toBeTruthy());
    expect(tops(container)).toHaveLength(0);
    expect(container.innerHTML).not.toContain('tvc-');
  });
});

describe('[C7] 🚩 Watch layout OFF — the classic small cards', () => {
  it('a stored "0" → the cards stay PatternChart (no tvc-host in the grid); the switch carries the ⤢ mark and the words', async () => {
    vi.stubGlobal('localStorage', mem({ [GGC_WATCH_LS]: '0' }));
    const { container } = await mount();
    await waitFor(() => expect(container.querySelector('.cm-grid')).not.toBeNull());
    expect(container.querySelector('.cm-grid [data-testid^="tvc-host-"]')).toBeNull();
    expect(container.querySelector('[data-testid^="tvc-host-"]')).toBeNull();
    const sym = clone(HAND.bull_flag).tiles[0].symbol;
    expect(screen.getByTestId(`chart-${sym}`)).toBeTruthy();
    const t = tops(container);
    expect(t).toHaveLength(1);
    expect(t[0].getAttribute('data-scope')).toBe('stretch');
    const marks = t[0].querySelectorAll('[data-testid="tvc-top-scope"]');
    expect(marks).toHaveLength(1);
    expect(marks[0].textContent).toBe(GGW_STRETCH.open);
    expect((t[0].querySelector('[data-testid="tvc-top-tv"]') as HTMLElement).title).toBe(`${TVC_WORDS.topTvTitle} ${TVC_WORDS.topStretchOnly}`);
    expect((t[0].querySelector('[data-testid="tvc-top-house"]') as HTMLElement).title).toBe(`${TVC_WORDS.topHouseTitle} ${TVC_WORDS.topStretchOnly}`);
  });
  it('NEGATIVE: a board with no card → no switch, Watch layout ON and OFF', async () => {
    boardFor = emptyBoard;
    const a = await mount();
    expect(screen.getByTestId('gg-card-watch')).toBeTruthy();
    expect(tops(a.container)).toHaveLength(0);
    a.unmount();
    vi.stubGlobal('localStorage', mem({ [GGC_WATCH_LS]: '0' }));
    const b = await mount();
    expect(screen.getByTestId('gg-card-watch')).toBeTruthy();
    expect(tops(b.container)).toHaveLength(0);
  });
});
