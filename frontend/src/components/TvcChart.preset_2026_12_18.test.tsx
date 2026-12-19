/* 🏆 TvcChart with a LOCKED preset (2026-12-18, spec big winners rev 1 §3.7, WP-3 fe-chart).
 *
 * The REAL hook over a mocked fetch (the TvcChart.test.tsx pattern) and an engine mock that HAS setMarkers. [C2] The
 * live 1D read serves only the newest 126 bars; the warm history page arrives LATER as a prepend — so the tests drive the
 * two-answer sequence (the warm page is held until released), never one all-bars answer.
 * NEGATIVES: a later scroll-back prepend keeps the range; no preset = today's path (keep-range on the prepend, no
 * setMarkers, the frame / indicator buttons, the stored frame and list); the store is never written. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen } from '@testing-library/react';

const h = vi.hoisted(() => {
  const charts: any[] = [];
  const state = { barsBefore: 5 };
  const createChart = vi.fn((el: unknown, opts: unknown) => {
    const ts: any = {
      setVisibleLogicalRange: vi.fn(),
      getVisibleLogicalRange: vi.fn(() => ({ from: 10, to: 30 })),
      fitContent: vi.fn(),
      logicalToCoordinate: vi.fn((l: number) => l * 10),
      timeToCoordinate: vi.fn(() => null),
      coordinateToLogical: vi.fn(() => 0),
      subscribeVisibleLogicalRangeChange: vi.fn((fn: any) => { ts.rangeFn = fn; }),
      unsubscribeVisibleLogicalRangeChange: vi.fn(),
    };
    const c: any = {
      el, opts, series: [] as any[], ts, removeSeries: vi.fn(), timeScale: () => ts,
      subscribeCrosshairMove: vi.fn(), unsubscribeCrosshairMove: vi.fn(),
      subscribeClick: vi.fn(), unsubscribeClick: vi.fn(),
      applyOptions: vi.fn(), remove: vi.fn(),
    };
    const add = (kind: string) => vi.fn((o: any) => {
      const s: any = {
        kind, opts: o, prims: [] as any[],
        setData: vi.fn(), update: vi.fn(), applyOptions: vi.fn(), setMarkers: vi.fn(),
        attachPrimitive: vi.fn((p: any) => { s.prims.push(p); p.attached?.({ chart: c, series: s, requestUpdate: () => {} }); }),
        ps: { applyOptions: vi.fn() },
        priceScale: () => s.ps,
        createPriceLine: vi.fn((pl: any) => pl), removePriceLine: vi.fn(),
        coordinateToPrice: vi.fn(() => 10),
        priceToCoordinate: vi.fn((p: number) => p),
        barsInLogicalRange: vi.fn(() => ({ barsBefore: state.barsBefore, barsAfter: 0 })),
        priceFormatter: () => ({ format: (p: number) => p.toFixed(2) }),
      };
      c.series.push(s);
      return s;
    });
    c.addCandlestickSeries = add('candle');
    c.addLineSeries = add('line');
    c.addHistogramSeries = add('hist');
    charts.push(c);
    return c;
  });
  return { charts, createChart, state };
});

vi.mock('lightweight-charts', () => ({
  ColorType: { Solid: 'solid' },
  CrosshairMode: { Normal: 0 },
  createChart: h.createChart,
}));

import TvcChart from './TvcChart';
import { resetTvcBarsCacheForTests } from '../hooks/useTvcBars';
import { resetTvcStoreForTests, TVC_IND_KEY, TVC_TF_KEY } from '../lib/tvcStore';
import { TVC_WORDS, tvcInitialRange, tvcKeepRange, type TvcBar } from '../lib/tvcBars';
import { VOL_UP } from '../lib/volumePane';
import { TVC_PRESET_DAILY_INDS, tvcMarkers, type TvcMark, type TvcPreset } from '../lib/tvcPreset';

/* ── 726 weekday 1D bars; the live read = the newest 126, the warm page = the 400 before (+ the boundary bar),
 *    a scroll-back page = the 200 before that (+ its boundary) ── */
const ALL: number[] = (() => {
  const out: number[] = [];
  let x = Date.UTC(2024, 0, 2) / 1000;
  while (out.length < 726) {
    const wd = new Date(x * 1000).getUTCDay();
    if (wd !== 0 && wd !== 6) out.push(x);
    x += 86400;
  }
  return out;
})();
const iso = (x: number) => new Date(x * 1000).toISOString().slice(0, 10);
const GAP = 12;

function pay(lo: number, hi: number, o: { has_more?: boolean; view_bars?: number } = {}): any {
  const x = ALL.slice(lo, hi + 1);
  const c = x.map((_, k) => 10 + (lo + k) * 0.01);
  return {
    state: 'ok', symbol: 'MU', tf: '1D', bar_sec: 86400, frames: [{ key: '5m', label: '5m' }, { key: '1D', label: '1D' }],
    bars: { t: x, x, o: c, h: c.map((v) => v + 0.05), l: c.map((v) => v - 0.05), c, v: c.map(() => 100), s: c.map(() => null) },
    has_more: o.has_more ?? true, forming: true, view_bars: o.view_bars ?? x.length, right_gap_bars: GAP, roll_hour: 20,
    tick_until: null, session_words: {}, splits: [], basis: '', notes: [], as_of_et: '10:00:00', refresh_sec: 60,
    source: 'Massive aggregates', text: null,
  };
}
const LIVE = () => pay(600, 725);                  // 126 bars
const WARM = () => pay(200, 600);                  // 400 older + the boundary bar
const MORE = (has_more = false) => pay(0, 200, { has_more });

type Ans = { json?: unknown; status?: number; hold?: Promise<void> };
let live: Ans[] = [];
let hist: Ans[] = [];
const fetchMock = vi.fn((url: string, init?: RequestInit) => {
  const q = url.includes('before=') ? hist : live;
  const a = q.length > 1 ? q.shift()! : q[0];
  const sig = init?.signal as AbortSignal | undefined;
  const tf = decodeURIComponent(/[?&]tf=([^&]+)/.exec(url)?.[1] ?? '1D');
  return new Promise<Response>((resolve, reject) => {
    const go = () => {
      if (sig?.aborted || !a) { reject(new Error('aborted')); return; }
      const status = a.status ?? 200;
      const json = a.json && typeof a.json === 'object' ? { ...(a.json as object), tf } : a.json;
      resolve({ ok: status < 300, status, json: () => Promise.resolve(json) } as Response);
    };
    if (a?.hold) a.hold.then(go); else go();
  });
});
const urls = () => fetchMock.mock.calls.map((c) => String(c[0]));
const liveUrls = () => urls().filter((u) => !u.includes('before='));
const histUrls = () => urls().filter((u) => u.includes('before='));
const flush = async () => { await act(async () => { for (let i = 0; i < 30; i += 1) await Promise.resolve(); }); };

function gate(): { hold: Promise<void>; release: () => void } {
  let release = () => {};
  const hold = new Promise<void>((r) => { release = r; });
  return { hold, release };
}

let store: Map<string, string>;
const setItem = vi.fn();
function memStorage(): Storage {
  store = new Map<string, string>();
  return {
    get length() { return store.size; },
    clear: () => store.clear(),
    getItem: (k: string) => (store.has(k) ? store.get(k)! : null),
    key: (i: number) => Array.from(store.keys())[i] ?? null,
    removeItem: (k: string) => { store.delete(k); },
    setItem: (k: string, v: string) => { setItem(k, v); store.set(k, String(v)); },
  } as Storage;
}

const chart = () => h.charts[h.charts.length - 1];
const candles = () => chart().series.find((s: any) => s.kind === 'candle');
const lines = () => chart().series.filter((s: any) => s.kind === 'line');
const hists = () => chart().series.filter((s: any) => s.kind === 'hist');
const ranges = () => chart().ts.setVisibleLogicalRange.mock.calls.map((c: any[]) => c[0]);
const bars = (lo: number, hi: number): TvcBar[] => ALL.slice(lo, hi + 1).map((x) => ({ t: x, x, o: 0, h: 0, l: 0, c: 0, v: 0, s: null }));

/* viewFrom = ALL[426]: inside the warm page — 300 bars on / after it once the page is in, index 226 of the 526 held */
const VIEW_FROM = iso(ALL[426]);
const MARKS: TvcMark[] = [
  { date: iso(ALL[426]), text: 'S2 listed', tone: 's2' },        // in the warm page — drawn only after the prepend
  { date: iso(ALL[700]), text: 'DM', tone: 'dm' },               // in the live read
  { date: iso(ALL[720]), text: 'peak', tone: 'peak' },
];
const PRESET = (o: Partial<TvcPreset> = {}): TvcPreset => ({
  tf: '1D', inds: TVC_PRESET_DAILY_INDS, marks: MARKS, viewFrom: VIEW_FROM, poll: false, ...o,
});

function mount(preset: TvcPreset | null) {
  const onHouse = vi.fn();
  const r = render(<TvcChart symbol="MU" visible tick={null} onHouse={onHouse} preset={preset} />);
  return { ...r, onHouse };
}
/** The real sequence: the live answer renders alone, THEN the warm page (held until released — one act() would
 *  otherwise hand React both answers in one render). */
async function mountSeq(preset: TvcPreset | null) {
  const g = gate();
  hist = [{ json: WARM(), hold: g.hold }, ...hist.slice(1)];
  const r = mount(preset);
  await flush();
  g.release();
  await flush();
  return r;
}
async function scrollBack() {
  fireEvent.pointerDown(screen.getByTestId('tvc-canvas-MU'));
  await act(async () => { chart().ts.rangeFn({ from: 0, to: 20 }); });
  await flush();
}

beforeEach(() => {
  vi.useFakeTimers();
  h.charts.length = 0;
  h.createChart.mockClear();
  h.state.barsBefore = 5;
  fetchMock.mockClear();
  setItem.mockClear();
  live = [{ json: LIVE() }];
  hist = [{ json: WARM() }, { json: MORE() }];
  (globalThis as any).fetch = fetchMock;
  (globalThis as any).ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
  Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'visible' });
  Object.defineProperty(HTMLElement.prototype, 'clientHeight', { configurable: true, get: () => 400 });
  Object.defineProperty(HTMLElement.prototype, 'clientWidth', { configurable: true, get: () => 600 });
  vi.stubGlobal('localStorage', memStorage());
  resetTvcStoreForTests();
  resetTvcBarsCacheForTests();
});
afterEach(() => {
  vi.clearAllTimers();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('TvcChart preset — the first view [C2], the REAL two-answer sequence', () => {
  it('126 live bars after viewFrom → the live view; the warm page prepends 400 → ONE more range, from = the viewFrom bar − 0.5', async () => {
    const g = gate();
    hist = [{ json: WARM(), hold: g.hold }, { json: MORE() }];
    mount(PRESET());
    await flush();
    expect(liveUrls()).toHaveLength(1);
    expect(histUrls()).toHaveLength(1);                         // the warm page was asked, its answer is held
    expect(candles().setData.mock.calls.at(-1)[0]).toHaveLength(126);
    expect(ranges()).toEqual([tvcInitialRange(126, 126, GAP)]);
    g.release();
    await flush();
    expect(candles().setData.mock.calls.at(-1)[0]).toHaveLength(526);
    expect(ranges()).toHaveLength(2);
    expect(ranges()[1]).toEqual(tvcInitialRange(526, 300, GAP));
    expect(ranges()[1].from).toBe(226 - 0.5);
    expect(candles().setData.mock.calls.at(-1)[0][226].time).toBe(ALL[426]);
  });

  it('NEGATIVE: a later loadMore prepend (his scroll-back) keeps the range — the view never moves again', async () => {
    await mountSeq(PRESET());
    expect(ranges()).toHaveLength(2);
    await scrollBack();
    expect(histUrls()).toHaveLength(2);
    expect(candles().setData.mock.calls.at(-1)[0]).toHaveLength(726);
    expect(ranges()).toHaveLength(3);
    expect(ranges()[2]).toEqual(tvcKeepRange({ from: 10, to: 30 }, 200));
  });

  it('NEGATIVE: the warm page ends short of viewFrom → applied once on that prepend (every held bar), a later prepend keeps the range', async () => {
    const g = gate();
    hist = [{ json: WARM(), hold: g.hold }, { json: MORE() }];
    mount(PRESET({ viewFrom: iso(ALL[100]) }));
    await flush();
    expect(ranges()).toEqual([tvcInitialRange(126, 126, GAP)]);
    g.release();
    await flush();
    expect(ranges()).toHaveLength(2);
    expect(ranges()[1]).toEqual(tvcInitialRange(526, 526, GAP));
    expect(ranges()[1].from).toBe(-0.5);
    await scrollBack();
    expect(ranges()).toHaveLength(3);
    expect(ranges()[2]).toEqual(tvcKeepRange({ from: 10, to: 30 }, 200));
  });

  it("a re-mount from the hook's LRU (bars already reach viewFrom) → ONE range call, the same `from` bar as the two-step path", async () => {
    const a = await mountSeq(PRESET());
    expect(ranges()).toHaveLength(2);
    const twoStep = ranges()[1];
    a.unmount();
    const fetchesBefore = fetchMock.mock.calls.length;
    mount(PRESET());
    await flush();
    expect(h.charts).toHaveLength(2);
    expect(ranges()).toEqual([twoStep]);
    expect(ranges()[0].from).toBe(226 - 0.5);
    expect(histUrls().length).toBe(1);                           // the warm page is ONE per (symbol, frame)
    expect(fetchMock.mock.calls.length).toBe(fetchesBefore + 1); // the one live read
  });

  it('answer 1 with has_more false (a short history) → settled at once, no second range call, no page', async () => {
    live = [{ json: pay(600, 725, { has_more: false }) }];
    mount(PRESET());
    await flush();
    expect(histUrls()).toHaveLength(0);
    expect(ranges()).toEqual([tvcInitialRange(126, 126, GAP)]);
  });

  it('no viewFrom → the served view_bars, settled (no second range on the warm page — it keeps the range)', async () => {
    live = [{ json: pay(600, 725, { view_bars: 60 }) }];
    await mountSeq(PRESET({ viewFrom: null }));
    expect(ranges()[0]).toEqual(tvcInitialRange(126, 60, GAP));
    expect(ranges()[1]).toEqual(tvcKeepRange({ from: 10, to: 30 }, 400));
  });
});

describe('TvcChart preset — locked frame, indicators, marks, no store writes', () => {
  it("the bars hook is asked for '1D' even when the stored frame is '5m'; the store is not written", async () => {
    store.set(TVC_TF_KEY, JSON.stringify('5m'));
    resetTvcStoreForTests();
    mount(PRESET());
    await flush();
    expect(liveUrls()[0]).toContain('tf=1D');
    expect(urls().every((u) => !u.includes('tf=5m'))).toBe(true);
    expect(setItem).not.toHaveBeenCalled();
    expect(store.get(TVC_TF_KEY)).toBe(JSON.stringify('5m'));
    expect(store.has(TVC_IND_KEY)).toBe(false);
  });

  it('three SMA line series (50 / 150 / 200 colours) + the volume histogram; no other series', async () => {
    mount(PRESET());
    await flush();
    expect(lines()).toHaveLength(3);
    expect(lines().map((s: any) => s.opts.color)).toEqual(TVC_PRESET_DAILY_INDS.slice(0, 3).map((i) => i.color));
    expect(hists()).toHaveLength(1);
    expect(hists()[0].opts.priceScaleId).toBe('tvc-vol');
  });

  it('setMarkers gets the mapped marks; after the prepend it is called again with the warm-page mark', async () => {
    const g = gate();
    hist = [{ json: WARM(), hold: g.hold }];
    mount(PRESET());
    await flush();
    const first = candles().setMarkers.mock.calls.at(-1)[0];
    expect(first).toEqual(tvcMarkers(bars(600, 725), MARKS));
    expect(first.map((m: any) => m.text)).toEqual(['DM', 'peak']);
    const n = candles().setMarkers.mock.calls.length;
    g.release();
    await flush();
    expect(candles().setMarkers.mock.calls.length).toBeGreaterThan(n);
    const after = candles().setMarkers.mock.calls.at(-1)[0];
    expect(after.map((m: any) => m.text)).toEqual(['S2 listed', 'DM', 'peak']);
    expect(after[0]).toMatchObject({ time: ALL[426], position: 'belowBar', shape: 'arrowUp' });
  });

  it('the toolbar has no frame / indicator button (✎ and the stamp stay)', async () => {
    mount(PRESET());
    await flush();
    expect(screen.queryByTestId('tvc-tf')).toBeNull();
    expect(screen.queryByTestId('tvc-ind')).toBeNull();
    expect(screen.getByTestId('tvc-draw')).toBeTruthy();
    expect(screen.getByTestId('tvc-stamp')).toBeTruthy();
  });

  it('a failed read: the words + ↻, NO "House chart" button', async () => {
    live = [{ status: 500, json: {} }];
    mount(PRESET());
    await flush();
    expect(screen.getByTestId('tvc-msg').textContent).toContain(TVC_WORDS.failed);
    expect(screen.getByTestId('tvc-retry')).toBeTruthy();
    expect(screen.queryByTestId('tvc-msg-house')).toBeNull();
  });

  it('poll false: ten minutes later still one live read', async () => {
    mount(PRESET());
    await flush();
    await act(async () => { await vi.advanceTimersByTimeAsync(10 * 60_000); });
    await flush();
    expect(liveUrls()).toHaveLength(1);
  });
});

describe('NEGATIVE — TvcChart WITHOUT a preset keeps today\'s behaviour', () => {
  const STORED = [{ id: 'sma-1', kind: 'sma', on: true, color: '#f59e0b', len: 20 }, { id: 'vol-1', kind: 'vol', on: true, color: VOL_UP }];
  beforeEach(() => {
    store.set(TVC_TF_KEY, JSON.stringify('1D'));
    store.set(TVC_IND_KEY, JSON.stringify(STORED));
    resetTvcStoreForTests();
    setItem.mockClear();
  });

  it('answer 1 + the warm prepend → the served first view, then tvcKeepRange exactly as today; setMarkers never called', async () => {
    const g = gate();
    hist = [{ json: WARM(), hold: g.hold }];
    mount(null);
    await flush();
    expect(ranges()).toEqual([tvcInitialRange(126, 126, GAP)]);
    g.release();
    await flush();
    expect(ranges()).toHaveLength(2);
    expect(ranges()[1]).toEqual(tvcKeepRange({ from: 10, to: 30 }, 400));
    expect(candles().setMarkers).not.toHaveBeenCalled();
  });

  it('the frame and indicator buttons are there; the stored list is used (one SMA line + volume)', async () => {
    mount(null);
    await flush();
    expect(screen.getByTestId('tvc-tf')).toBeTruthy();
    expect(screen.getByTestId('tvc-ind')).toBeTruthy();
    expect(lines()).toHaveLength(1);
    expect(hists()).toHaveLength(1);
  });

  it("the stored frame is used ('5m' → the hook asks 5m)", async () => {
    store.set(TVC_TF_KEY, JSON.stringify('5m'));
    resetTvcStoreForTests();
    mount(null);
    await flush();
    expect(liveUrls()[0]).toContain('tf=5m');
  });

  it('a failed read still offers the "House chart" button', async () => {
    live = [{ status: 500, json: {} }];
    const { onHouse } = mount(null);
    await flush();
    fireEvent.click(screen.getByTestId('tvc-msg-house'));
    expect(onHouse).toHaveBeenCalledTimes(1);
  });

  it('it still polls: the second live read at 60 s', async () => {
    mount(null);
    await flush();
    await act(async () => { await vi.advanceTimersByTimeAsync(60_000); });
    await flush();
    expect(liveUrls()).toHaveLength(2);
  });
});

describe('source guards — the four edited files', () => {
  it('no b-word, no socket, no email-shaped string', async () => {
    const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const fs: any = mod?.default || mod;
    const root = (globalThis as any).process?.cwd?.() || '.';
    for (const f of ['components/TvcChart.tsx', 'components/TvcToolbar.tsx', 'components/TvcMount.tsx', 'hooks/useTvcBars.ts', 'lib/tvcPreset.ts']) {
      const s: string = fs.readFileSync(`${root}/src/${f}`, 'utf8');
      expect(s, f).not.toMatch(/bounc/i);
      expect(s, f).not.toMatch(/WebSocket|EventSource/);
      expect(s, f).not.toMatch(/[\w.+-]+@[\w-]+\.[a-z]{2,}/i);
    }
  });
});
