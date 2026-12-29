/* ⤢ TvcChart with the shared expanded view's `view` (2026-12-29, spec shared-expand rev 2 §3.6 / §6.1 / §6.2, package A).
 * Ajay 2026-12-29 (relayed): "assert EMA values/timeframes are correct and indicators are adjustable … no duplicate
 * websocket or provider load". lightweight-charts is mocked; the numbers of §6.1 were computed by a separate script, not by
 * the code under test. */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const h = vi.hoisted(() => {
  const charts: any[] = [];
  const createChart = vi.fn(() => {
    const ts: any = {
      setVisibleLogicalRange: vi.fn(), getVisibleLogicalRange: () => ({ from: 0, to: 9 }), coordinateToLogical: () => 0,
      timeToCoordinate: () => null, logicalToCoordinate: () => 0,
      subscribeVisibleLogicalRangeChange: (fn: any) => { ts.rangeFn = fn; }, unsubscribeVisibleLogicalRangeChange: vi.fn(),
    };
    const c: any = {
      series: [], ts, removeSeries: (s: any) => { c.series = c.series.filter((x: any) => x !== s); }, timeScale: () => ts,
      subscribeCrosshairMove: (fn: any) => { c.moveFn = fn; }, unsubscribeCrosshairMove: vi.fn(),
      subscribeClick: vi.fn(), unsubscribeClick: vi.fn(), applyOptions: vi.fn(), remove: vi.fn(),
    };
    const add = (kind: string) => (o: any) => {
      const s: any = {
        kind, o, prims: [], lines: [], data: [], applied: [], update: vi.fn(), setMarkers: vi.fn(),
        applyOptions: (x: any) => { s.applied.push(x); }, setData: (d: any[]) => { s.data = d; },
        attachPrimitive: (p: any) => { s.prims.push(p); p.attached?.({ chart: c, series: s, requestUpdate: () => {} }); },
        detachPrimitive: (p: any) => { s.prims = s.prims.filter((x: any) => x !== p); p.detached?.(); },
        priceScale: () => ({ applyOptions: () => {} }), createPriceLine: (p: any) => { s.lines.push(p); return p; },
        removePriceLine: (p: any) => { s.lines = s.lines.filter((x: any) => x !== p); },
        coordinateToPrice: () => 1, priceToCoordinate: (v: number) => 1000 - v, barsInLogicalRange: () => ({ barsBefore: 0, barsAfter: 0 }),
      };
      c.series.push(s);
      return s;
    };
    c.addCandlestickSeries = add('candle');
    c.addLineSeries = add('line');
    c.addHistogramSeries = add('hist');
    charts.push(c);
    return c;
  });
  return { charts, createChart };
});
vi.mock('lightweight-charts', () => ({ ColorType: { Solid: 'solid' }, CrosshairMode: { Normal: 0 }, createChart: h.createChart }));

import TvcChart, { TvcZonesPrimitive } from './TvcChart';
import { resetTvcBarsCacheForTests } from '../hooks/useTvcBars';
import { resetTvcStoreForTests, TVC_CHART_KEY, TVC_DRAW_KEY, TVC_IND_KEY, TVC_TF_KEY } from '../lib/tvcStore';
import { TVC_WORDS, type TvcPayload, type TvcTf, type TvcTick } from '../lib/tvcBars';
import type { TvcServed, TvcStored, TvcView } from '../lib/tvcView';
import type { BandSpec } from '../lib/zoneChart';

/* ── §6.1's closes ── */
const N = 60;
const CLOSES = Array.from({ length: N }, (_, i) => 10 + 0.1 * i + [0.3, -0.2, 0.05][i % 3]);
const SEC: Record<string, number> = { '1m': 60, '5m': 300, '15m': 900, '1h': 3600, '1D': 86400 };
const FRAMES = (['1m', '5m', '15m', '1D'] as TvcTf[]).map((key) => ({ key, label: key }));
const X0 = Date.UTC(2026, 11, 4, 4, 0) / 1000;
function pay(tf: TvcTf, o: { mult?: number; n?: number; has_more?: boolean } = {}): TvcPayload {
  const mult = o.mult ?? 1;
  const bars = CLOSES.slice(0, o.n ?? N).map((c0, i) => {
    const c = c0 * mult, x = X0 + i * SEC[tf];
    return { t: tf === '1D' ? x : x + 18000, x, o: c, h: c + 0.05, l: c - 0.05, c, v: 100, s: null };
  });
  return {
    state: 'ok', symbol: 'MU', tf, bar_sec: SEC[tf], frames: FRAMES, bars, has_more: o.has_more ?? false, forming: false, view_bars: bars.length,
    right_gap_bars: 12, roll_hour: 20, tick_until: null, session_words: {}, splits: [], basis: null, notes: [], as_of_et: '10:30',
    refresh_sec: 0, retry_sec: null, source: 'Stored bars', text: null,
  };
}
/** The same payload as the live route serves it (bars in columns). */
function wire(p: TvcPayload): any {
  const col = (k: 't' | 'x' | 'o' | 'h' | 'l' | 'c' | 'v' | 's') => p.bars.map((b) => b[k]);
  return { ...p, refresh_sec: 60, bars: { t: col('t'), x: col('x'), o: col('o'), h: col('h'), l: col('l'), c: col('c'), v: col('v'), s: col('s') } };
}
const fill = (v: number, n = N) => new Array<number | null>(n).fill(v);
/** No formula gives these from those bars. */
const SENTINEL: TvcServed = { ema9: fill(11.11), ema21: fill(22.22), ema50: fill(33.33), vwap: fill(44.44) };
const store = (tf: TvcTf, o: Partial<TvcStored> = {}): TvcStored => ({ p: pay(tf), served: SENTINEL, words: null, retry: null, ...o });
const setTf = vi.fn();
const viewOf = (tf: TvcTf, o: Partial<TvcView> = {}): TvcView => ({ tf, setTf, daily: null, zonesOn: true, overlays: [], notes: [], ...o });

const fetchMock = vi.fn(async (url: string) => {
  const tf = new URL(url, 'http://x').searchParams.get('tf') as TvcTf;
  const j = wire(pay(tf, { mult: MULT[tf] }));
  return { ok: true, status: 200, json: async () => j } as unknown as Response;
});
const MULT: Record<string, number> = { '1m': 1, '5m': 2, '15m': 3, '1D': 4, '1h': 5 };
const flush = async () => { await act(async () => { for (let i = 0; i < 20; i += 1) await Promise.resolve(); }); };
let mem = new Map<string, string>();

const el = (view: TvcView | undefined, o: { tick?: TvcTick | null; zones?: BandSpec[]; big?: boolean } = {}) => (
  <TvcChart symbol="MU" big={o.big ?? true} visible tick={o.tick ?? null} onHouse={onHouse} view={view} zones={o.zones} />
);
const onHouse = vi.fn();
const mount = async (view: TvcView | undefined, o: Parameters<typeof el>[1] = {}) => { const r = render(el(view, o)); await flush(); return r; };
const chart = () => h.charts[h.charts.length - 1];
const candles = () => chart().series.find((s: any) => s.kind === 'candle');
const lines = () => chart().series.filter((s: any) => s.kind === 'line');
const vals = (s: any): (number | null)[] => s.data.map((p: any) => ('value' in p ? p.value : null));
const readout = () => Array.from(screen.getByTestId('tvc-readout').querySelectorAll('.tvc-readout-2 span')).map((s) => s.textContent);
async function menu() { if (!screen.queryByTestId('tvc-menu-ind')) { fireEvent.click(screen.getByTestId('tvc-ind')); await flush(); } return screen.getByTestId('tvc-menu-ind'); }
const add = async (kind: string) => { fireEvent.click(within(await menu()).getByTestId(`tvc-add-${kind}`)); await flush(); };

beforeEach(() => {
  vi.useFakeTimers();
  h.charts.length = 0;
  fetchMock.mockClear(); setTf.mockClear(); onHouse.mockClear();
  mem = new Map();
  vi.stubGlobal('localStorage', { getItem: (k: string) => mem.get(k) ?? null, setItem: (k: string, v: string) => { mem.set(k, String(v)); },
    removeItem: (k: string) => { mem.delete(k); }, clear: () => mem.clear() });
  vi.stubGlobal('fetch', fetchMock);
  Object.defineProperty(HTMLElement.prototype, 'clientHeight', { configurable: true, get: () => 600 });
  Object.defineProperty(HTMLElement.prototype, 'clientWidth', { configurable: true, get: () => 800 });
  resetTvcStoreForTests();
  resetTvcBarsCacheForTests();
});
afterEach(() => { cleanup(); vi.clearAllTimers(); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe('the browser engine — §6.1 numbers, as handed to each series', () => {
  const check = (m: number) => {
    const [e9, e21, e50] = lines().map(vals);
    expect(e9.at(-1)!).toBeCloseTo(15.533607 * m, 4);
    expect(e21.at(-1)!).toBeCloseTo(14.942631 * m, 4);
    expect(e50.at(-1)!).toBeCloseTo(13.499012 * m, 4);
    if (m === 1) {
      expect(Math.abs(e9.at(-1)! - 15.533607)).toBeLessThan(1e-5);
      expect(Math.abs(e21.at(-1)! - 14.942631)).toBeLessThan(1e-5);
      expect(Math.abs(e50.at(-1)! - 13.499012)).toBeLessThan(1e-5);
    }
    expect(e50[48]).toBeNull();
    expect(e50[49]! / m).toBeCloseTo(12.5, 5);
  };
  it('stored Daily: 9 / 21 / 50 by value and as printed', async () => {
    await mount(viewOf('1D', { stored: store('1D', { served: null }) }));
    check(1);
    expect(readout()).toEqual(['EMA 9 15.53', 'EMA 21 14.94', 'EMA 50 13.50', 'VWAP (from these bars) –']);
  });
  it('NEGATIVE: 49 daily bars have no EMA 50 at all — a dash, never a guess', async () => {
    await mount(viewOf('1D', { stored: { ...store('1D'), served: null, p: pay('1D', { n: 49 }) } }));
    expect(vals(lines()[2]).every((v) => v === null)).toBe(true);
    expect(readout()[2]).toBe('EMA 50 –');
  });
  it.each([['1m', '13.50'], ['5m', '27.00'], ['15m', '40.50'], ['1D', '54.00']] as const)(
    'live %s reads its OWN frame: EMA 50 prints %s', async (tf, want) => {
      await mount(viewOf(tf));
      expect(fetchMock).toHaveBeenCalled();
      expect(String(fetchMock.mock.calls[0][0])).toContain(`tf=${tf}`);
      check(MULT[tf]);
      expect(readout()[2]).toBe(`EMA 50 ${want}`);
    });
  it('MACD 12 / 26 / 9: first line at bar 25, first signal at 33, the last three numbers', async () => {
    await mount(viewOf('1D', { stored: store('1D', { served: null }) }));
    await add('macd');
    const on = chart().series.filter((s: any) => s.o.priceScaleId === 'tvc-macd');
    const hist = vals(on.find((s: any) => s.kind === 'hist'));
    const [line, signal] = on.filter((s: any) => s.kind === 'line').map(vals);
    expect([line.findIndex((v: any) => v !== null), signal.findIndex((v: any) => v !== null)]).toEqual([25, 33]);
    expect(Math.abs(line.at(-1)! - 0.692977)).toBeLessThan(1e-5);
    expect(Math.abs(signal.at(-1)! - 0.697781)).toBeLessThan(1e-5);
    expect(Math.abs(hist.at(-1)! + 0.004805)).toBeLessThan(1e-5);
  });
});

describe('which engine is drawn — stored 1 / 5 / 15-min take the server\'s lines', () => {
  it.each(['1m', '5m', '15m'] as const)('%s draws and prints the served sentinels', async (tf) => {
    await mount(viewOf(tf, { stored: store(tf) }));
    expect(lines().map((s: any) => new Set(vals(s)))).toEqual([new Set([11.11]), new Set([22.22]), new Set([33.33]), new Set([44.44])]);
    expect(readout()).toEqual(['EMA 9 11.11', 'EMA 21 22.22', 'EMA 50 33.33', 'VWAP 44.44']);
  });
  it('one length edited to 20 is computed here again; the others stay served', async () => {
    await mount(viewOf('5m', { stored: store('5m') }));
    fireEvent.change(within(await menu()).getAllByTestId(/^tvc-ind-len-ema/)[1], { target: { value: '20' } });
    await flush();
    const [a, b, c] = readout();
    expect([a, c]).toEqual(['EMA 9 11.11', 'EMA 50 33.33']);
    expect(b).toMatch(/^EMA 20 1[45]\.\d\d$/);
  });
  it('NEGATIVE: Daily ignores served lines, and so does a live view', async () => {
    const a = await mount(viewOf('1D', { stored: store('1D') }));
    expect(readout()[2]).toBe('EMA 50 13.50');
    a.unmount();
    await mount(viewOf('5m'));
    expect(readout()[2]).toBe('EMA 50 27.00');
  });
  it('NEGATIVE: a tone not sent, or not 1:1 with the bars, draws nothing and prints a dash', async () => {
    await mount(viewOf('5m', { stored: store('5m', { served: { ema9: SENTINEL.ema9, ema21: fill(22.22, 59) } }) }));
    expect(vals(lines()[0]).every((v) => v === 11.11)).toBe(true);
    for (const i of [1, 2, 3]) expect(vals(lines()[i]).every((v) => v === null)).toBe(true);
    expect(readout()).toEqual(['EMA 9 11.11', 'EMA 21 –', 'EMA 50 –', 'VWAP –']);
  });
  it('the newest bar prints the served `last`; an earlier bar prints its drawn value; no `last` → the drawn value', async () => {
    await mount(viewOf('5m', { stored: store('5m', { last: { ema50: 33.36, ema21: null } }) }));
    expect(readout().slice(1, 3)).toEqual(['EMA 21 22.22', 'EMA 50 33.36']);
    expect(vals(lines()[2]).at(-1)).toBe(33.33);
    await act(async () => { chart().moveFn({ time: candles().data[10].time }); });
    expect(readout()[2]).toBe('EMA 50 33.33');
  });
  it('NEGATIVE: a `last` with no value on the newest bar is not printed there', async () => {
    const late = fill(33.33); late[N - 1] = null;
    await mount(viewOf('5m', { stored: store('5m', { served: { ...SENTINEL, ema50: late }, last: { ema50: 33.36 } }) }));
    expect(readout()[2]).toBe('EMA 50 –');
  });
});

describe('stored bars ask nothing', () => {
  it('no request, no timer, no scroll-back after a drag, no live print folded', async () => {
    const v = viewOf('5m', { stored: { ...store('5m'), p: { ...pay('5m'), has_more: true, refresh_sec: 60 } } });
    const r = await mount(v);
    fireEvent.pointerDown(screen.getByTestId('tvc-canvas-MU'));
    await act(async () => { chart().ts.rangeFn({ from: 0, to: 5 }); });
    r.rerender(el(v, { tick: { price: 99, epoch: v.stored!.p.bars[N - 1].t + 10 } }));
    await act(async () => { vi.advanceTimersByTime(10 * 60_000); });
    await flush();
    expect(fetchMock).not.toHaveBeenCalled();
    expect(vi.getTimerCount()).toBe(0);
    expect(candles().update).not.toHaveBeenCalled();
    expect(candles().data).toHaveLength(N);
  });
  it('NEGATIVE: `stored` still undefined → the loading words, and still no request', async () => {
    await mount(viewOf('5m', { stored: undefined }));
    expect(screen.getByTestId('tvc-msg').textContent).toBe(TVC_WORDS.loading);
    expect(fetchMock).not.toHaveBeenCalled();
  });
  it('NEGATIVE: a stored frame that is not the frame asked for is not drawn', async () => {
    await mount(viewOf('5m', { stored: store('15m') }));
    expect(candles().data).toEqual([]);
    expect(screen.getByTestId('tvc-msg')).toBeTruthy();
  });
  it('words: no candle, no House button, a retry only when one is given — and the other frames stay in the menu', async () => {
    const retry = vi.fn();
    const words = 'No 5m bars are stored for MU. This view does not ask the price feed for them.';
    const r = await mount(viewOf('5m', { stored: store('5m', { words }) }));
    expect(screen.getByTestId('tvc-msg').textContent).toBe(words);
    expect(candles().data).toEqual([]);
    expect(screen.queryByTestId('tvc-msg-house')).toBeNull();
    expect(screen.queryByTestId('tvc-retry')).toBeNull();
    fireEvent.click(screen.getByTestId('tvc-tf'));
    fireEvent.click(screen.getByTestId('tvc-tf-1D'));
    expect(setTf).toHaveBeenCalledWith('1D');
    r.rerender(el(viewOf('5m', { stored: store('5m', { words: 'The stored bars could not be read.', retry }) })));
    fireEvent.click(screen.getByTestId('tvc-retry'));
    expect(retry).toHaveBeenCalledTimes(1);
    expect(fetchMock).not.toHaveBeenCalled();
  });
  it('NEGATIVE: a failed LIVE read in the shared view offers a retry and no House chart', async () => {
    fetchMock.mockImplementationOnce(async () => ({ ok: false, status: 500, json: async () => null } as unknown as Response));
    await mount(viewOf('5m'));
    expect(screen.getByTestId('tvc-retry')).toBeTruthy();
    expect(screen.queryByTestId('tvc-msg-house')).toBeNull();
  });
  it('the view\'s notes follow the payload\'s; a daily stamp is not called a clock', async () => {
    const p = { ...pay('1D'), notes: [{ kind: 'a', text: 'payload note' }], as_of_et: 'Daily closes through 12-28' };
    await mount(viewOf('1D', { stored: store('1D', { p, served: null }), notes: [{ kind: 'b', text: 'view note' }] }));
    expect(Array.from(screen.getByTestId('tvc-notes').children).map((n) => n.textContent)).toEqual(['payload note', 'view note']);
    expect(screen.getByTestId('tvc-notes-chip').title).toBe('payload note\nview note\nStored bars · Daily closes through 12-28');
  });
});

describe('the frame and the saved choices', () => {
  it('the frame is the caller\'s: tvc.tf is neither read nor written, on any frame', async () => {
    mem.set(TVC_TF_KEY, JSON.stringify('5m'));
    mem.set(TVC_CHART_KEY, JSON.stringify('house'));
    resetTvcStoreForTests();
    const r = await mount(viewOf('1D', { stored: store('1D', { served: null }) }));
    expect(screen.getByTestId('tvc-tf').textContent).toBe('1D ▾');
    fireEvent.click(screen.getByTestId('tvc-tf'));
    fireEvent.click(screen.getByTestId('tvc-tf-15m'));
    expect(setTf).toHaveBeenCalledWith('15m');
    r.rerender(el(viewOf('15m', { stored: store('15m') })));
    await flush();
    expect(screen.getByTestId('tvc-tf').textContent).toBe('15m ▾');
    expect(readout()[0]).toBe('EMA 9 11.11');
    expect(mem.get(TVC_TF_KEY)).toBe(JSON.stringify('5m'));
    expect(mem.get(TVC_CHART_KEY)).toBe(JSON.stringify('house'));
  });
  it('MACD added, closed, opened again → still 12 / 26 / 9; an EMA 50 he removed stays removed', async () => {
    const v = viewOf('1D', { stored: store('1D', { served: null }) });
    const r = await mount(v);
    await add('macd');
    fireEvent.click(within(await menu()).getByTestId('tvc-ind-x-ema-3'));
    await flush();
    r.unmount();
    resetTvcStoreForTests();
    await mount(v);
    const saved = JSON.parse(mem.get(TVC_IND_KEY)!);
    expect(saved.find((i: any) => i.kind === 'macd')).toMatchObject({ on: true, fast: 12, slow: 26, signal: 9 });
    const names = readout().map((t) => t!);
    for (const n of ['EMA 9 ', 'EMA 21 ', 'VWAP ', 'MACD 12 26 9 ']) expect(names.some((t) => t.startsWith(n)), n).toBe(true);
    expect(names.some((t) => t.startsWith('EMA 50'))).toBe(false);
    expect(names).toHaveLength(4);
  });
  it('a saved line survives a payload with an unknown share-count basis', async () => {
    const set = { MU: { basis: '2026-06-01:1:10', items: [{ id: 'd1', kind: 'hline', p: 12, color: '#38bdf8' }] } };
    mem.set(TVC_DRAW_KEY, JSON.stringify(set));
    resetTvcStoreForTests();
    await mount(viewOf('5m', { stored: store('5m') }));
    const drawn = candles().prims.find((p: any) => p.data?.items);
    expect(drawn.data.items).toHaveLength(1);
    expect(JSON.parse(mem.get(TVC_DRAW_KEY)!)).toEqual(set);
  });
});

describe('zones and 🔑 lines', () => {
  const ZONES: BandSpec[] = [{ lo: 12, hi: 13, kind: 'demand', isEntry: false }, { lo: 900, hi: 950, kind: 'supply', isEntry: false }];
  const DAILY = { bands: [], lines: [{ price: 15, label: '🔑 PWH 15.00', tone: 'key' }, { price: 700, label: '🔑 PMH 700.00', tone: 'key_broken' },
    { price: 14, label: 'BUY 14', tone: 'buy' }] } as unknown as TvcView['daily'];
  const zonePrim = (): TvcZonesPrimitive | undefined => candles().prims.find((p: any) => p instanceof TvcZonesPrimitive);
  const scale = () => candles().applied.filter((x: any) => x.autoscaleInfoProvider).at(-1)
    .autoscaleInfoProvider(() => ({ priceRange: { minValue: 10, maxValue: 16 } }));

  it('the bands reach the one zone primitive and every 🔑 line is drawn with its served label', async () => {
    await mount(viewOf('5m', { stored: store('5m'), daily: DAILY }), { zones: ZONES });
    expect(zonePrim()!.bands).toBe(ZONES);
    expect(candles().lines.map((l: any) => [l.price, l.title, l.color, l.lineStyle])).toEqual([[15, '🔑 PWH 15.00', '#d946ef', 0], [700, '🔑 PMH 700.00', '#d946ef', 2]]);
  });
  it('NEGATIVE: a far zone and a far line leave the price scale exactly as without them', async () => {
    const a = await mount(viewOf('5m', { stored: store('5m') }));
    const without = scale();
    a.unmount();
    await mount(viewOf('5m', { stored: store('5m'), daily: DAILY }), { zones: ZONES });
    expect(scale()).toEqual(without);
    expect((zonePrim() as any).autoscaleInfo).toBeUndefined();
  });
  it('one tick takes both off and puts both back; nothing piles up', async () => {
    const s = store('5m');
    const v = (zonesOn: boolean) => el(viewOf('5m', { stored: s, daily: DAILY, zonesOn }), { zones: ZONES });
    const r = render(v(true)); await flush();
    r.rerender(v(false)); await flush();
    expect(zonePrim()!.bands).toEqual([]);
    expect(candles().lines).toEqual([]);
    r.rerender(v(true)); await flush();
    expect(zonePrim()!.bands).toBe(ZONES);
    expect(candles().lines).toHaveLength(2);
  });
  it('NEGATIVE: no view → no zone primitive and no line, even when zones are handed over', async () => {
    await mount(undefined, { zones: ZONES });
    expect(zonePrim()).toBeUndefined();
    expect(candles().lines).toEqual([]);
  });
  it('the paint is cut at the price region: never over volume / RSI / MACD', () => {
    const p = new TvcZonesPrimitive();
    p.attached({ series: { priceToCoordinate: (v: number) => 1000 - v }, requestUpdate: () => {} } as any);
    p.setZones([{ lo: 100, hi: 900, kind: 'demand', isEntry: false }], 0.25);
    const calls: any[] = [];
    const ctx: any = { fillStyle: '' };
    for (const k of ['save', 'beginPath', 'rect', 'clip', 'fillRect', 'restore']) ctx[k] = (...a: number[]) => { calls.push([k, ...a]); };
    const target = { useBitmapCoordinateSpace: (f: any) => f({ context: ctx, bitmapSize: { width: 800, height: 1000 }, horizontalPixelRatio: 1, verticalPixelRatio: 1 }) };
    const views = p.paneViews();
    expect(views).toBe(p.paneViews());
    expect(views[0].zOrder!()).toBe('bottom');
    views[0].renderer()!.draw(target as any);
    expect(calls).toEqual([['save'], ['beginPath'], ['rect', 0, 0, 800, 750], ['clip'], ['fillRect', 0, 100, 800, 800], ['restore']]);
  });
});

describe('the ƒ menu', () => {
  it('overlays lead the menu as checkboxes with their hover; a tick calls onToggle', async () => {
    const vp = vi.fn(), zones = vi.fn();
    await mount(viewOf('5m', { stored: store('5m'), overlays: [
      { key: 'vp', label: '📊 Volume profile', on: false, onToggle: vp, title: 'No volume profile: none stored' },
      { key: 'zones', label: 'Supply / demand', on: true, onToggle: zones }] }));
    const m = await menu();
    expect(Array.from(m.children).slice(0, 3).map((c) => c.getAttribute('data-testid'))).toEqual(['tvc-ov-vp', 'tvc-ov-zones', 'tvc-ind-ema-1']);
    expect(screen.getByTestId('tvc-ov-vp').title).toBe('No volume profile: none stored');
    expect(screen.getByTestId('tvc-ov-zones').hasAttribute('title')).toBe(false);
    expect((screen.getByTestId('tvc-ov-on-vp') as HTMLInputElement).checked).toBe(false);
    expect((screen.getByTestId('tvc-ov-on-zones') as HTMLInputElement).checked).toBe(true);
    fireEvent.click(screen.getByTestId('tvc-ov-on-vp'));
    expect(vp).toHaveBeenCalledTimes(1);
    expect(zones).not.toHaveBeenCalled();
    expect(within(m).getByTestId('tvc-ind-vwap-1').textContent).toContain('VWAP');
    expect(within(m).getByTestId('tvc-ind-vwap-1').textContent).not.toContain('from these bars');
  });
  it('📊 NEGATIVE: the profile legend stands beside a drawn profile of the shared view only; Gajjala\'s own ⤢ has none', async () => {
    const vp: any = { rows: [{ lo: 10, hi: 11, buy: 5, sell: 3 }], poc_i: 0, val_i: 0, vah_i: 0, poc: 10.5, val: 10.5, vah: 10.5, lo: 10, hi: 11, buy: 5,
      sell: 3, delta: 2, bars: 8, from_et: 'A', to_et: 'B', prev_session: null, prev_missing: false, px_dp: 2, as_of: null, stale: false, title: 'T',
      row_text: null, poc_text: null, off_text: { above: null, below: null }, method: 'bar_direction_1m' };
    const draw = async (view: TvcView | undefined, vprofile: any) => {
      const r = render(<TvcChart symbol="MU" big visible tick={null} onHouse={onHouse} view={view} vprofile={vprofile} />);
      await flush();
      const got = screen.queryByTestId('expand-vp-legend')?.textContent ?? null;
      r.unmount();
      return got;
    };
    const stored = viewOf('5m', { stored: store('5m') });
    expect(await draw(stored, vp)).toContain('ESTIMATED from 1-minute bar direction');
    expect(await draw(undefined, vp)).toBeNull();
    expect(await draw(stored, null)).toBeNull();
    expect(await draw(viewOf('5m', { stored: store('5m', { words: 'none' }) }), vp)).toBeNull();      // words, no chart: nothing to explain
  });
  it('NEGATIVE: no view → no overlay row', async () => {
    await mount(undefined);
    expect((await menu()).querySelector('[data-testid^="tvc-ov-"]')).toBeNull();
  });
});
