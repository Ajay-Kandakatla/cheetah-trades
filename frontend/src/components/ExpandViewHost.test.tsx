/* ⤢ The shared expanded chart, host + view (2026-12-29, spec shared-expand rev 2 §6.2 E). The REAL GgwStretch, Tile, TvcChart,
 * toolbar, guide and book slot; only the canvas engine is mocked. Ajay 2026-12-29 (relayed): "lazy-mount depth/profile only on
 * expand, teardown on close, no duplicate websocket or provider load". */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, useNavigate, type NavigateFunction } from 'react-router-dom';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

const h = vi.hoisted(() => {
  const charts: any[] = [];
  const createChart = vi.fn(() => {
    const ts: any = {
      setVisibleLogicalRange: vi.fn(), getVisibleLogicalRange: () => ({ from: 0, to: 9 }), coordinateToLogical: () => 0,
      timeToCoordinate: () => null, logicalToCoordinate: () => 0,
      subscribeVisibleLogicalRangeChange: vi.fn(), unsubscribeVisibleLogicalRangeChange: vi.fn(),
    };
    const c: any = {
      series: [], timeScale: () => ts, removeSeries: (s: any) => { c.series = c.series.filter((x: any) => x !== s); },
      subscribeCrosshairMove: vi.fn(), unsubscribeCrosshairMove: vi.fn(), subscribeClick: vi.fn(), unsubscribeClick: vi.fn(),
      applyOptions: vi.fn(), remove: vi.fn(),
    };
    const add = (kind: string) => () => {
      const s: any = {
        kind, prims: [], lines: [], data: [], update: vi.fn(), setMarkers: vi.fn(), applyOptions: vi.fn(), setData: (d: any[]) => { s.data = d; },
        attachPrimitive: (p: any) => { s.prims.push(p); p.attached?.({ chart: c, series: s, requestUpdate: () => {} }); },
        detachPrimitive: (p: any) => { s.prims = s.prims.filter((x: any) => x !== p); p.detached?.(); },
        priceScale: () => ({ applyOptions: () => {} }), createPriceLine: (p: any) => { s.lines.push(p); return p; },
        removePriceLine: (p: any) => { s.lines = s.lines.filter((x: any) => x !== p); },
        coordinateToPrice: () => 1, priceToCoordinate: (v: number) => 1000 - v, barsInLogicalRange: () => ({ barsBefore: 0, barsAfter: 0 }),
      };
      c.series.push(s);
      return s;
    };
    c.addCandlestickSeries = add('candle'); c.addLineSeries = add('line'); c.addHistogramSeries = add('hist');
    charts.push(c);
    return c;
  });
  return { charts, createChart };
});
vi.mock('lightweight-charts', () => ({ ColorType: { Solid: 'solid' }, CrosshairMode: { Normal: 0 }, createChart: h.createChart }));
const bus = vi.hoisted(() => ({ n: 0 }));
vi.mock('../lib/eventBus', () => ({ subscribe: () => { bus.n += 1; return () => { bus.n -= 1; }; } }));
const usage = vi.hoisted(() => ({ track: vi.fn() }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: usage.track }));
const who = vi.hoisted(() => ({ asked: 0 }));
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => { who.asked += 1; return { user: null, loading: false }; } }));

import board from './__fixtures__/gajjala_watch_board_2026_11_23.json';
import { publishCachedUser } from '../hooks/userCache';
import type { CurrentUser } from '../hooks/useUser';
import { EXPAND_LIVE_NOTE, EXPAND_WORDS } from '../lib/expandData';
import { closeExpandView, EXPAND_READS, openExpandView } from '../lib/expandView';
import { GGC_VPROFILE_KEY } from '../lib/gajjalaCardView';
import { resetTvcStoreForTests, TVC_CHART_KEY, TVC_TF_KEY } from '../lib/tvcStore';
import { ExpandButton } from './ExpandButton';
import ExpandViewHost from './ExpandViewHost';

const OWNER = { is_admin: true, is_primary_admin: true } as CurrentUser;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const days = (n: number, end = Date.UTC(2026, 11, 28)) => Array.from({ length: n }, (_, i) => {
  const c = 10 + 0.1 * i + [0.3, -0.2, 0.05][i % 3];
  return { t: new Date(end - (n - 1 - i) * 86400000).toISOString().slice(0, 10), o: c, h: c + 0.05, l: c - 0.05, c, v: 100 };
});
/* ── the api: one answer per route, each test spoils what it needs ── */
type Ans = { status?: number; body?: unknown };
let api: { cards: Ans; watch: Ans; frames: Ans; tvc: Ans };
let gate: Promise<void> | null;
let signals: AbortSignal[];
const cardsBody = (o: Record<string, unknown> = {}, sym = 'MU') => ({
  bars: 252, missing: [], failed: [], live: false,
  tiles: { [sym]: { symbol: sym, bars: days(60), bands: [{ kind: 'demand', lo: 12, hi: 13 }], lines: [{ price: 14, label: 'PWH', tone: 'key' }], curves: [], markers: [] } }, ...o,
});
const emptyFrame = (tf: string) => ({ tf, label: tf, tile: { symbol: 'MU', bars: [], curves: [] }, axis: null, empty_text: 'x' });
const framesBody = (o: Record<string, unknown> = {}) => ({
  state: 'ok', symbol: 'MU', session: '2026-12-29', is_today: true, in_window: true, as_of_et: null, stale: false, text: 'No bars',
  frames: ['15m', '5m', '1m'].map(emptyFrame), stored: true, vprofile: null, ...o,
});
/* the owner's live bars route (backend chart_maps/tvc_bars): three 5-minute bars of 2026-12-29, START-stamped */
const TVC_X = [Date.UTC(2026, 11, 29, 9, 30), Date.UTC(2026, 11, 29, 9, 35), Date.UTC(2026, 11, 29, 9, 40)].map((ms) => ms / 1000);
const tvcBody = (o: Record<string, unknown> = {}) => ({
  state: 'ok', symbol: 'MU', tf: '5m', bar_sec: 300, frames: ['1m', '5m', '15m', '1h', '1D'].map((key) => ({ key, label: key })),
  bars: { t: TVC_X.map((x) => x + 18000), x: TVC_X, o: [50, 50.2, 50.4], h: [50.3, 50.5, 50.7], l: [49.9, 50.1, 50.3], c: [50.2, 50.4, 50.6], v: [900, 800, 700], s: [null, null, null] },
  has_more: false, forming: false, view_bars: 3, right_gap_bars: 12, roll_hour: 20, tick_until: null, session_words: {}, splits: [],
  basis: null, notes: [], as_of_et: '2026-12-29 09:45', refresh_sec: 0, retry_sec: null, source: 'Massive aggregates', text: null, ...o,
});
const VP = {
  rows: [[5, 5.5, 900, 300], [5.5, 6, 200, 600]], poc_i: 0, val_i: 0, vah_i: 1, poc: 5.25, val: 5.25, vah: 5.75, lo: 5, hi: 6,
  buy: 1100, sell: 900, delta: 200, bars: 900, from_et: '2026-11-19 09:30', to_et: '2026-11-20 10:59', prev_session: '2026-11-19',
  prev_missing: false, px_dp: 2, method: 'bar_direction_1m', as_of: '11:00', stale: false, title: 'SERVED TITLE\nPOC 5.25',
  row_text: 'r', poc_text: 'p', off_text: { above: null, below: null },
};
const zoneBoard = (vprofile: unknown = VP) => {
  const b: any = clone(board);
  b.rows = b.rows.filter((r: any) => r.symbol === 'ZONE');
  for (const f of b.rows[0].frames) f.tile.ema_overlay = [{ tone: 'ema50', label: '50 EMA', values: f.tile.bars.map(() => 33.33), last: 33.33 }];
  b.rows[0].vprofile = vprofile;
  return b;
};
const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
  const u = String(url);
  if (init?.signal) signals.push(init.signal);
  if (gate) await gate;
  if (init?.signal?.aborted) throw new DOMException('aborted', 'AbortError');
  const a: Ans = u.includes('/tvc/bars/') ? api.tvc : u.includes('/card-charts') ? api.cards : u.includes('/gajjala-watch') ? api.watch : u.includes('/gajjala/frames/') ? api.frames
    : u.includes('/history') ? { body: { step_s: 15, cols: [] } } : { body: { ok: true, symbol: 'MU', evicted: null, notice: null, book: null } };
  const status = a.status ?? 200;
  return { ok: status < 300, status, json: async () => clone(a.body ?? null) } as unknown as Response;
});
const urls = () => fetchMock.mock.calls.map((c) => String(c[0]));

class FakeES {
  static all: FakeES[] = [];
  closed = false; readyState = 1; onerror: null | (() => void) = null;
  constructor(public url: string) { FakeES.all.push(this); }
  addEventListener() {} removeEventListener() {}
  close() { this.closed = true; }
}

const settle = () => act(async () => { for (let i = 0; i < 12; i += 1) await new Promise<void>((r) => { (globalThis as any).setImmediate(r); }); });
let go: NavigateFunction;
function Nav() { go = useNavigate(); return null; }
const mount = async (entries = ['/sepa/MU'], index?: number) => {
  const r = render(
    <MemoryRouter initialEntries={entries} initialIndex={index}>
      <Nav />
      <ExpandButton symbol="MU" tf="daily" from="SEPA card" />
      <ExpandViewHost />
    </MemoryRouter>);
  await settle();
  return r;
};
const btn = () => screen.getByTestId('expand-btn-MU');
const dialog = () => screen.queryByRole('dialog');
const openBtn = async () => { btn().focus(); fireEvent.click(btn()); await settle(); };
const open = async (symbol: string, tf: string | null = 'daily') => { act(() => openExpandView({ symbol, tf, from: 'test' })); await settle(); };
const esc = async (at: Element = document.activeElement ?? document.body) => { fireEvent.keyDown(at, { key: 'Escape' }); await settle(); };
const candles = () => h.charts[h.charts.length - 1].series.find((s: any) => s.kind === 'candle').data;
const readout = () => screen.getByTestId('tvc-readout').textContent!;
const pickTf = async (key: string) => {
  fireEvent.click(screen.getByTestId('tvc-toolbar').querySelector('button')!);
  fireEvent.click(Array.from(document.querySelectorAll('.tvc-menu .tvc-item')).find((x) => x.textContent!.startsWith(key))!);
  await settle();
};
const openInd = () => fireEvent.click(Array.from(document.querySelectorAll('.tvc-toolbar .tvc-btn')).find((x) => x.textContent!.includes('Indicators'))!);

/* every listener put on document / window and not taken off again */
let live: Map<string, number>;
let keyAdds: any[];                                  // document keydown listeners, in the order they were added
let mem: Map<string, string>;
beforeAll(async () => { await import('./ExpandView'); await import('./TvcChart'); });
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval', 'Date'], now: new Date('2026-12-29T16:00:00Z') });
  mem = new Map();
  vi.stubGlobal('localStorage', { getItem: (k: string) => mem.get(k) ?? null, setItem: (k: string, v: string) => { mem.set(k, String(v)); }, removeItem: (k: string) => { mem.delete(k); } });
  vi.stubGlobal('IntersectionObserver', undefined);
  vi.stubGlobal('fetch', fetchMock); vi.stubGlobal('EventSource', FakeES);
  fetchMock.mockClear(); usage.track.mockClear(); h.charts.length = 0; FakeES.all = []; bus.n = 0; gate = null; signals = [];
  api = { cards: { body: cardsBody() }, watch: { body: { ...clone(board), rows: [] } }, frames: { body: framesBody() }, tvc: { body: tvcBody() } };
  resetTvcStoreForTests();
  live = new Map(); keyAdds = [];
  for (const [name, t] of [['document', document], ['window', window]] as const) {
    const add = t.addEventListener.bind(t), rm = t.removeEventListener.bind(t);
    const bump = (type: string, d: number) => { if (type !== 'selectionchange') live.set(`${name}:${type}`, (live.get(`${name}:${type}`) ?? 0) + d); };
    vi.spyOn(t, 'addEventListener').mockImplementation(((type: string, ...a: any[]) => {
      bump(type, 1); if (name === 'document' && type === 'keydown') keyAdds.push(a[0]); (add as any)(type, ...a);
    }) as any);
    vi.spyOn(t, 'removeEventListener').mockImplementation(((type: string, ...a: any[]) => { bump(type, -1); (rm as any)(type, ...a); }) as any);
  }
  act(() => publishCachedUser(OWNER));
});
afterEach(() => {
  act(() => closeExpandView());
  cleanup(); act(() => publishCachedUser(null));
  vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); resetTvcStoreForTests();
});
const left = () => Array.from(live).filter(([, n]) => n > 0);

describe('opening', () => {
  it('the host asks who the user is on every page, closed too: a phone has no avatar in the bar to ask for it', async () => {
    who.asked = 0;
    act(() => publishCachedUser(null));
    await mount();
    expect(who.asked).toBeGreaterThan(0);
    expect(screen.queryByTestId('expand-btn-MU')).toBeNull();          // unknown user → still no button
    act(() => publishCachedUser(OWNER));
    expect(btn()).not.toBeNull();                                        // the answer lands → the button appears, no reload
  });

  it('closed: nothing is drawn, asked or timed; the shipped reads are the stored ones', async () => {
    await mount();
    expect(EXPAND_READS).toBe('stored');
    expect(dialog()).toBeNull();
    expect(fetchMock).not.toHaveBeenCalled();
    expect(vi.getTimerCount()).toBe(0);
  });

  it('⤢ on a SEPA card with no stored minutes: ONE dialog, three stored reads, Daily with EMA 9 / 21 / 50, zones and key lines', async () => {
    await mount();
    await openBtn();
    expect(screen.getAllByRole('dialog')).toHaveLength(1);
    expect(dialog()!.getAttribute('aria-modal')).toBe('true');
    expect(urls().map((u) => u.replace(/^https?:\/\/[^/]+/, ''))).toEqual([
      expect.stringMatching(/\/chart-maps\/card-charts\?symbols=MU&live=0$/),
      expect.stringMatching(/\/chart-maps\/gajjala-watch\?symbols=MU$/),
      expect.stringMatching(/\/chart-maps\/gajjala\/frames\/MU\?stored=1$/),
    ]);
    expect(candles()).toHaveLength(60);
    /* spec §6.1's browser column */
    expect(readout()).toContain('EMA 9 15.53'); expect(readout()).toContain('EMA 21 14.94'); expect(readout()).toContain('EMA 50 13.50');
    expect(screen.getByTestId('tvc-notes').textContent).toBe('Daily closes through 12-28.');
    const candle = h.charts.at(-1).series.find((s: any) => s.kind === 'candle');
    expect(candle.lines.map((l: any) => l.title)).toEqual(['PWH']);
    expect(usage.track).toHaveBeenCalledTimes(1);
    expect(FakeES.all).toHaveLength(0);
    expect(bus.n).toBe(0);
  });

  it('another frame: words in the chart, no request, `tvc.tf` untouched; MACD can be added on Daily', async () => {
    mem.set(TVC_TF_KEY, JSON.stringify('15m')); resetTvcStoreForTests();
    await mount(); await openBtn();
    expect(mem.get(TVC_TF_KEY)).toBe('"15m"');
    openInd();
    fireEvent.click(Array.from(document.querySelectorAll('.tvc-add button')).find((x) => x.textContent!.includes('MACD'))!);
    await settle();
    expect(readout()).toContain('MACD 12 26 9 -0.0048 / 0.6930 / 0.6978');
    expect(document.querySelector('[data-testid="tvc-ov-vp"]')!.textContent).toBe(EXPAND_WORDS.vpNone);
    expect(document.querySelector('[data-testid="tvc-ov-vp"]')!.getAttribute('title')).toContain('No volume profile');
    await esc();
    /* 2026-12-30, Ajay on GTLB's empty 5-minute frame: "May be give me live please". Nothing stored → ONE live read */
    expect(urls()).toHaveLength(3);
    await pickTf('5m');
    expect(urls()).toHaveLength(4);
    expect(urls()[3]).toMatch(/\/chart-maps\/tvc\/bars\/MU\?tf=5m$/);
    expect(candles()).toHaveLength(3);
    expect(screen.getByTestId('tvc-notes').textContent).toContain(EXPAND_LIVE_NOTE);
    expect(screen.queryByText(/does not ask the price feed/)).toBeNull();
    expect(mem.get(TVC_TF_KEY)).toBe('"15m"');
    await pickTf('1D');
    expect(candles().length).toBe(60);
    expect(urls()).toHaveLength(4);                                       // Daily stays stored: no further read
    expect(screen.getByTestId('tvc-notes').textContent).not.toContain(EXPAND_LIVE_NOTE);
  });

  it('NEGATIVE the live read answers nothing usable: the chart says so with a retry, never a made-up bar', async () => {
    api.cards.body = cardsBody({}, 'GTLB'); api.frames.body = framesBody({ symbol: 'GTLB' });
    api.tvc = { body: tvcBody({ state: 'error', symbol: 'GTLB', bars: null, text: 'The bars for GTLB could not be read — the price feed did not answer.' }) };
    await mount(); await open('GTLB', '5m');
    expect(urls().filter((u) => u.includes('/tvc/bars/'))).toHaveLength(1);
    expect(screen.getByTestId('tvc-msg').textContent).toContain('could not be read');
    expect(screen.queryByTestId('tvc-readout')).toBeNull();
  });

  it('NEGATIVE the stored reads failed (not "none stored"): no live read goes out', async () => {
    api.frames = { status: 503 };
    await mount(); await open('MU', '5m');
    expect(urls().some((u) => u.includes('/tvc/bars/'))).toBe(false);
    expect(screen.getByTestId('tvc-msg').textContent).toContain(EXPAND_WORDS.unread);
  });

  it('a name on the 👀 board: two reads, the SERVED averages and VWAP, the profile and its words in the guide', async () => {
    api.cards.body = cardsBody({}, 'ZONE'); api.watch.body = zoneBoard();
    await mount(); await open('ZONE', '5m');
    expect(urls()).toHaveLength(2);
    expect(urls().filter((u) => u.includes('/gajjala-watch'))).toEqual([expect.stringMatching(/\/gajjala-watch\?symbols=ZONE$/)]);
    expect(candles()).toHaveLength(84);
    expect(readout()).toContain('EMA 50 33.33');
    expect(readout()).toMatch(/VWAP \d/);
    expect(screen.getByTestId('tvc-notes').textContent).toBe(EXPAND_WORDS.minuteNote);
    fireEvent.click(screen.getByTestId('expand-guide-btn'));
    expect(screen.getByTestId('expand-guide-served').textContent).toBe('SERVED TITLEPOC 5.25');
    await esc();
    openInd(); fireEvent.click(screen.getByTestId('tvc-ov-on-vp')); await settle(); await esc();
    expect(mem.get(GGC_VPROFILE_KEY)).toBe('0');
    fireEvent.click(screen.getByTestId('expand-guide-btn'));
    expect(screen.queryByTestId('expand-guide-served')).toBeNull();
    /* a second frame and back: nothing more is asked */
    await esc(); await pickTf('1m'); await pickTf('15m');
    expect(urls()).toHaveLength(2);
  });

  const legend = () => screen.queryByTestId('expand-vp-legend');
  it('📊 the legend is on screen, inside the view, with no tap and no hover: estimated, source, window, bar size', async () => {
    api.cards.body = cardsBody({}, 'ZONE'); api.watch.body = zoneBoard();
    await mount(); await open('ZONE', '5m');
    expect(dialog()!.contains(legend())).toBe(true);
    expect(legend()!.textContent).toContain('ESTIMATED from 1-minute bar direction: not aggressor-side trades, not institutional flow.');
    expect(screen.getByTestId('expand-vp-source').textContent).toBe("Source: the app's stored profile, price feed not served");
    expect(screen.getByTestId('expand-vp-window').textContent).toBe('Window: 2026-11-19 09:30 to 2026-11-20 10:59 ET');
    expect(screen.getByTestId('expand-vp-bars').textContent).toBe('Bars behind it: 1-minute (900 bars)');
    expect(screen.queryByTestId('expand-guide')).toBeNull();
    /* the tick off: nothing drawn, nothing explained */
    openInd(); fireEvent.click(screen.getByTestId('tvc-ov-on-vp')); await settle();
    expect(legend()).toBeNull();
  });
  it('📊 NEGATIVE: what the block does not carry is "not served"; no stored profile, or nothing traded in it → no legend', async () => {
    api.cards.body = cardsBody({}, 'ZONE'); api.watch.body = zoneBoard({ ...VP, from_et: null, method: null, as_of: null });
    await mount(); await open('ZONE', '5m');
    expect(screen.getByTestId('expand-vp-window').textContent).toBe('Window: not served');
    expect(screen.getByTestId('expand-vp-bars').textContent).toBe('Bars behind it: not served (900 bars)');
    expect(screen.getByTestId('expand-vp-as_of').textContent).toBe('As of: not served');
    for (const none of [null, { ...VP, rows: [[5, 5.5, 0, 0], [5.5, 6, 0, 0]], buy: 0, sell: 0 }]) {
      await esc();
      api.watch.body = zoneBoard(none);
      await open('ZONE', '5m');
      expect(candles()).toHaveLength(84);
      expect(legend()).toBeNull();
    }
  });

  it('a saved House pick is read past, never written', async () => {
    mem.set(TVC_CHART_KEY, JSON.stringify('house')); resetTvcStoreForTests();
    await mount(); await openBtn();
    expect(screen.getByTestId('tvc-chart-MU')).toBeTruthy();
    expect(mem.get(TVC_CHART_KEY)).toBe('"house"');
  });

  it('a weekly card opens on Daily and says why', async () => {
    await mount(); await open('MU', 'weekly');
    expect(screen.getByTestId('tvc-notes').textContent).toContain('this view has no weekly frame');
  });
});

describe('NEGATIVE reads', () => {
  it('an older api (no `"live": false`): the frames route is never asked and the bar dated today is dropped', async () => {
    const b: any = cardsBody(); delete b.live; b.tiles.MU.bars = days(60, Date.UTC(2026, 11, 29));
    api.cards.body = b;
    await mount(); await openBtn();
    expect(urls()).toHaveLength(2);
    expect(urls().some((u) => u.includes('/gajjala/frames/'))).toBe(false);
    expect(candles()).toHaveLength(59);
    expect(screen.getByTestId('tvc-notes').textContent).toBe('Daily closes through 12-28.');
    await pickTf('1m');
    expect(screen.getByTestId('tvc-msg').textContent).toBe(EXPAND_WORDS.oldApi);
    expect(screen.queryByTestId('tvc-retry')).toBeNull();
  });

  it('503 → "could not be read" with a try again, never "none stored"; the retry reads again', async () => {
    api.cards = { status: 503, body: { detail: 'x' } };
    await mount(); await openBtn();
    expect(screen.getByTestId('tvc-msg').textContent).toContain(EXPAND_WORDS.unread);
    expect(urls()).toHaveLength(2);
    api.cards = { body: cardsBody() };
    fireEvent.click(screen.getByTestId('tvc-retry')); await settle();
    expect(candles()).toHaveLength(60);
    expect(urls()).toHaveLength(5);
  });

  it('the 👀 read fails: the stored 🚩 frames still draw, and what is empty is "could not be read"', async () => {
    api.watch = { status: 500 };
    const z = zoneBoard().rows[0].frames.find((f: any) => f.tf === '5m');
    api.frames.body = framesBody({ frames: [emptyFrame('15m'), z, emptyFrame('1m')] });
    await mount(); await open('MU', '5m');
    expect(candles()).toHaveLength(84);
    await pickTf('1m');
    expect(screen.getByTestId('tvc-msg').textContent).toContain(EXPAND_WORDS.unread);
  });

  it.each([['junk everywhere', 7], ['empty objects', {}], ['null', null]])('%s → words, no throw', async (_n, body) => {
    api = { cards: { body }, watch: { body }, frames: { body }, tvc: { body } };
    await mount(); await openBtn();
    expect(dialog()).not.toBeNull();
    expect(screen.getByTestId('tvc-msg').textContent).toContain(EXPAND_WORDS.unread);
  });

  it('not the owner, or not known yet: no button, no view, no request, even with the store open', async () => {
    for (const u of [null, { is_admin: true, is_primary_admin: false } as CurrentUser]) {
      act(() => publishCachedUser(u));
      const r = await mount();
      expect(screen.queryByTestId('expand-btn-MU')).toBeNull();
      await open('MU');
      expect(dialog()).toBeNull();
      r.unmount();
    }
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('a late answer after close, or for the stock before, is dropped', async () => {
    let let_go = () => {};
    gate = new Promise((r) => { let_go = r; });
    await mount(); await openBtn();
    expect(screen.getByTestId('tvc-msg').textContent).toContain('Loading');
    await open('ZONE');                                                                             // another ⤢ takes the view
    expect(signals.slice(0, 2).every((s) => s.aborted)).toBe(true);
    await esc();
    expect(signals.every((s) => s.aborted)).toBe(true);
    let_go(); await settle();
    expect(dialog()).toBeNull();
    expect(urls().some((u) => u.includes('/gajjala/frames/'))).toBe(false);
  });
});

describe('Escape', () => {
  const win = vi.fn();
  beforeEach(() => { win.mockClear(); window.addEventListener('keydown', win); });
  afterEach(() => window.removeEventListener('keydown', win));

  it('no menu open → ⤢ closes and the page (window) never hears it; the next Escape reaches the page', async () => {
    await mount(); await openBtn();
    await esc();
    expect(dialog()).toBeNull();
    expect(win).not.toHaveBeenCalled();
    await esc(document.body);
    expect(win).toHaveBeenCalledTimes(1);
  });

  it('SECOND open (chart chunk already loaded): the host listens before the chart, so Escape never reaches the page', async () => {
    await mount(); await openBtn(); await esc();
    expect(dialog()).toBeNull();
    keyAdds = [];
    await openBtn();
    expect(dialog()).not.toBeNull();
    // the host's listener stops the event and leaves the closing to the chart; the chart's own would close ⤢ here
    const stop = vi.fn();
    act(() => { keyAdds[0]({ key: 'Escape', stopPropagation: stop, preventDefault: () => {} }); });
    await settle();
    expect(stop).toHaveBeenCalledTimes(1);
    expect(dialog()).not.toBeNull();
    await esc();
    expect(dialog()).toBeNull();
    expect(win).not.toHaveBeenCalled();
  });

  it('a toolbar menu open → the menu only', async () => {
    await mount(); await openBtn();
    openInd();
    expect(document.querySelector('.tvc-menu')).not.toBeNull();
    await esc();
    expect(document.querySelector('.tvc-menu')).toBeNull();
    expect(dialog()).not.toBeNull();
    expect(win).not.toHaveBeenCalled();
  });

  it('the guide open → the guide only', async () => {
    await mount(); await openBtn();
    fireEvent.click(screen.getByTestId('expand-guide-btn'));
    await esc();
    expect(screen.queryByTestId('expand-guide')).toBeNull();
    expect(dialog()).not.toBeNull();
    expect(win).not.toHaveBeenCalled();
  });

  it('⤡ and the dark margin close it too', async () => {
    await mount(); await openBtn();
    fireEvent.click(screen.getByTestId('ggw-unstretch'));
    expect(dialog()).toBeNull();
    await openBtn();
    fireEvent.click(dialog()!);
    expect(dialog()).toBeNull();
  });
});

describe('navigation', () => {
  it('another page closes it; a page rewriting its own query does not; Back between two queries does', async () => {
    await mount(['/chart-maps?tab=a', '/chart-maps?tab=b'], 1);
    await openBtn();
    act(() => go('/chart-maps?tab=b&per=2', { replace: true })); await settle();
    expect(dialog()).not.toBeNull();
    act(() => go(-1)); await settle();
    expect(dialog()).toBeNull();
    await openBtn();
    act(() => go('/sepa')); await settle();
    expect(dialog()).toBeNull();
  });

  it('a link to the page it is already on (the ticker inside ⤢) closes it', async () => {
    await mount(['/sepa/MU?tab=analysis']);
    await openBtn();
    expect(dialog()).not.toBeNull();
    act(() => go('/sepa/MU?tab=analysis')); await settle();
    expect(dialog()).toBeNull();
  });
});

describe('focus', () => {
  const tab = (shiftKey = false) => fireEvent.keyDown(document.activeElement!, { key: 'Tab', shiftKey });
  it('starts on ⤡, stays inside at both ends (menus and the guide included), and goes back to the button that opened it', async () => {
    await mount(); await openBtn();
    expect(document.activeElement).toBe(screen.getByTestId('ggw-unstretch'));
    const stops = Array.from(dialog()!.querySelectorAll<HTMLElement>('a[href], button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])'));
    stops[stops.length - 1].focus(); tab();
    expect(document.activeElement).toBe(stops[0]);
    tab(true);
    expect(document.activeElement).toBe(stops[stops.length - 1]);
    (document.activeElement as HTMLElement).blur(); tab();
    expect(document.activeElement).toBe(stops[0]);
    fireEvent.click(screen.getByTestId('expand-guide-btn'));
    stops[stops.length - 1].focus(); tab();
    expect(document.activeElement).toBe(screen.getByTestId('expand-guide'));
    tab();
    expect(document.activeElement).toBe(stops[0]);
    await esc(); await esc();
    expect(dialog()).toBeNull();
    expect(document.activeElement).toBe(btn());
  });
});

describe('teardown', () => {
  it('open with 📖, close: no timer, no listener, no stream, no bus handler, chart removed, and 10 minutes of silence', async () => {
    await mount();
    document.body.querySelector('div');                                                              // jsdom's selector engine adds two of its own, once
    live.clear();
    const timers = vi.getTimerCount();
    await openBtn();
    expect(FakeES.all).toHaveLength(0);
    expect(document.body.classList.contains('expand-view-on')).toBe(true);
    fireEvent.click(screen.getByTestId('depth-btn-MU')); await settle();
    expect(urls().some((u) => u.includes('/orderflow/depth/'))).toBe(true);
    await esc();
    expect(dialog()).toBeNull();
    expect(left()).toEqual([]);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });                               // jsdom's own 0 ms focus timers
    expect(vi.getTimerCount()).toBe(timers);
    expect(bus.n).toBe(0);
    expect(FakeES.all.every((e) => e.closed)).toBe(true);
    expect(h.charts.every((c) => c.remove.mock.calls.length === 1)).toBe(true);
    expect(document.body.classList.contains('expand-view-on')).toBe(false);
    expect(document.body.style.overflow).toBe('');
    const n = urls().length;
    await act(async () => { await vi.advanceTimersByTimeAsync(10 * 60 * 1000); });
    expect(urls()).toHaveLength(n);
    expect(urls().some((u) => u.includes('/release') || u.includes('/tvc/bars/'))).toBe(false);
  });

  it('ten minutes open on stored bars: no further request; open, close, open: no /events stream', async () => {
    await mount(); await openBtn();
    await act(async () => { await vi.advanceTimersByTimeAsync(10 * 60 * 1000); });
    expect(urls()).toHaveLength(3);
    await esc(); await openBtn();
    expect(urls()).toHaveLength(6);
    expect(FakeES.all).toHaveLength(0);
  });
});
