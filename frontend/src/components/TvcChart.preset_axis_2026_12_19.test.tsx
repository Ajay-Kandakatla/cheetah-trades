/* 🏆 [axis 2026-12-19] TvcChart: with the Big winners preset a price below 0 is never LABELLED (custom candle priceFormat);
 * the layout is today's — price-scale margins, autoscale answer, marks — so the first-listing mark stays above the volume
 * band. An engine mock records each series' priceScale().applyOptions, the candles' applyOptions and setMarkers.
 * NEGATIVES: no preset (👀 Watch, Past A+, Replays, cards) → today's priceFormat {type 'price'} exactly; the bottom row
 * of today's layout on a 2 → 60 run is still below 0 (the label is what the preset blanks). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, render } from '@testing-library/react';

const h = vi.hoisted(() => {
  const charts: any[] = [];
  const createChart = vi.fn((el: unknown, opts: unknown) => {
    const ts: any = {
      setVisibleLogicalRange: vi.fn(), getVisibleLogicalRange: vi.fn(() => ({ from: 10, to: 30 })), fitContent: vi.fn(),
      logicalToCoordinate: vi.fn((l: number) => l * 10), timeToCoordinate: vi.fn(() => null), coordinateToLogical: vi.fn(() => 0),
      subscribeVisibleLogicalRangeChange: vi.fn(), unsubscribeVisibleLogicalRangeChange: vi.fn(),
    };
    const c: any = {
      el, opts, series: [] as any[], ts, removeSeries: vi.fn(), timeScale: () => ts,
      subscribeCrosshairMove: vi.fn(), unsubscribeCrosshairMove: vi.fn(), subscribeClick: vi.fn(), unsubscribeClick: vi.fn(),
      applyOptions: vi.fn(), remove: vi.fn(),
    };
    const add = (kind: string) => vi.fn((o: any) => {
      const s: any = {
        kind, opts: o, setData: vi.fn(), update: vi.fn(), applyOptions: vi.fn(), setMarkers: vi.fn(),
        attachPrimitive: vi.fn((p: any) => { p.attached?.({ chart: c, series: s, requestUpdate: () => {} }); }),
        ps: { applyOptions: vi.fn() }, priceScale: () => s.ps,
        createPriceLine: vi.fn((pl: any) => pl), removePriceLine: vi.fn(),
        coordinateToPrice: vi.fn(() => 10), priceToCoordinate: vi.fn((p: number) => p),
        barsInLogicalRange: vi.fn(() => ({ barsBefore: 5, barsAfter: 0 })),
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
  return { charts, createChart };
});
vi.mock('lightweight-charts', () => ({ ColorType: { Solid: 'solid' }, CrosshairMode: { Normal: 0 }, createChart: h.createChart }));

import TvcChart from './TvcChart';
import { resetTvcBarsCacheForTests } from '../hooks/useTvcBars';
import { resetTvcStoreForTests, TVC_IND_KEY, TVC_TF_KEY } from '../lib/tvcStore';
import { tvcPaneLayout } from '../lib/tvcIndicators';
import { tvcLevelAutoscale, type TvcAutoscale, type TvcLevel } from '../lib/tvcLevels';
import { VOL_UP } from '../lib/volumePane';
import { TVC_PRESET_DAILY_INDS, tvcPresetPriceFormat, type TvcPreset } from '../lib/tvcPreset';
import { ggrcPrecision } from '../lib/ggRunChart';

/* 126 weekday 1D bars, an AXTI-shaped run 2 → 60 */
const XS: number[] = (() => {
  const out: number[] = [];
  let x = Date.UTC(2026, 5, 1) / 1000;
  while (out.length < 126) { const wd = new Date(x * 1000).getUTCDay(); if (wd !== 0 && wd !== 6) out.push(x); x += 86400; }
  return out;
})();
const C = XS.map((_, k) => 2 + (58 * k) / 125);
const PAY = {
  state: 'ok', symbol: 'AXTI', tf: '1D', bar_sec: 86400, frames: [{ key: '1D', label: '1D' }],
  bars: { t: XS, x: XS, o: C, h: C.map((v) => v * 1.02), l: C.map((v) => v * 0.98), c: C, v: C.map(() => 1e6), s: C.map(() => null) },
  has_more: false, forming: false, view_bars: 126, right_gap_bars: 12, roll_hour: 20, tick_until: null, session_words: {},
  splits: [], basis: '', notes: [], as_of_et: '16:00:00', refresh_sec: 60, source: 'Massive aggregates', text: null,
};
const fetchMock = vi.fn((url: string) => {
  const tf = decodeURIComponent(/[?&]tf=([^&]+)/.exec(url)?.[1] ?? '1D');
  return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ...PAY, tf }) } as Response);
});
const flush = async () => { await act(async () => { for (let i = 0; i < 30; i += 1) await Promise.resolve(); }); };

const PRESET: TvcPreset = {
  tf: '1D', inds: TVC_PRESET_DAILY_INDS, viewFrom: null, poll: false,
  marks: [{ date: new Date(XS[3] * 1000).toISOString().slice(0, 10), text: 'S2 from 2025 · DM from 2025', tone: 's2' }],
};
const STORED = [{ id: 'sma-1', kind: 'sma', on: true, color: '#f59e0b', len: 20 }, { id: 'vol-1', kind: 'vol', on: true, color: VOL_UP }];
const LAYOUT = tvcPaneLayout(false, false, 400);
const ENGINE: TvcAutoscale = { priceRange: { minValue: 1.96, maxValue: 61.2 } };   // the engine's own answer on the run

const chart = () => h.charts[h.charts.length - 1];
const candles = () => chart().series.find((s: any) => s.kind === 'candle');
const priceSeries = () => chart().series.filter((s: any) => s.kind === 'candle' || s.kind === 'line');
const volSeries = () => chart().series.find((s: any) => s.kind === 'hist');
const lastMargins = (s: any) => s.ps.applyOptions.mock.calls.map((c: any[]) => c[0].scaleMargins).filter(Boolean).at(-1);
const priceFormats = () => candles().applyOptions.mock.calls.map((c: any[]) => c[0].priceFormat).filter(Boolean);
const provider = () => candles().applyOptions.mock.calls.map((c: any[]) => c[0].autoscaleInfoProvider).filter(Boolean).at(-1);
const bottomRow = (m: { top: number; bottom: number }, a: TvcAutoscale) => {
  const { minValue, maxValue } = a.priceRange!;
  return minValue - (m.bottom / (1 - m.top - m.bottom)) * (maxValue - minValue);
};

let store: Map<string, string>;
function memStorage(): Storage {
  store = new Map<string, string>();
  return {
    get length() { return store.size; }, clear: () => store.clear(),
    getItem: (k: string) => (store.has(k) ? store.get(k)! : null), key: (i: number) => Array.from(store.keys())[i] ?? null,
    removeItem: (k: string) => { store.delete(k); }, setItem: (k: string, v: string) => { store.set(k, String(v)); },
  } as Storage;
}

beforeEach(() => {
  vi.useFakeTimers();
  h.charts.length = 0;
  fetchMock.mockClear();
  (globalThis as any).fetch = fetchMock;
  (globalThis as any).ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
  Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'visible' });
  Object.defineProperty(HTMLElement.prototype, 'clientHeight', { configurable: true, get: () => 400 });
  Object.defineProperty(HTMLElement.prototype, 'clientWidth', { configurable: true, get: () => 600 });
  vi.stubGlobal('localStorage', memStorage());
  store.set(TVC_TF_KEY, JSON.stringify('1D'));
  store.set(TVC_IND_KEY, JSON.stringify(STORED));
  resetTvcStoreForTests();
  resetTvcBarsCacheForTests();
});
afterEach(() => { vi.clearAllTimers(); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe('🏆 preset — no label below 0, today\'s layout', () => {
  it('candles priceFormat: custom, the house precision; a negative row has no label, 0 and up are labelled', async () => {
    render(<TvcChart symbol="AXTI" visible tick={null} onHouse={() => {}} preset={PRESET} />);
    await flush();
    const pf = priceFormats();
    expect(pf.length).toBeGreaterThan(0);
    for (const f of pf) expect(f.type).toBe('custom');
    const f = pf.at(-1);
    const prec = ggrcPrecision(C[C.length - 1]);
    expect(f.minMove).toBe(prec.minMove);
    expect(f.minMove).toBe(tvcPresetPriceFormat(prec).minMove);
    for (const p of [-20, -60, -0.5]) expect(f.formatter(p)).toBe('');
    expect(f.formatter(0)).toBe((0).toFixed(prec.precision));
    expect(f.formatter(25)).toBe((25).toFixed(prec.precision));
  });

  it('candles + the three SMA lines keep today\'s layout margins; volume keeps today\'s', async () => {
    render(<TvcChart symbol="AXTI" visible tick={null} onHouse={() => {}} preset={PRESET} />);
    await flush();
    expect(priceSeries()).toHaveLength(4);
    for (const s of priceSeries()) {
      for (const c of s.ps.applyOptions.mock.calls) expect(c[0]).toEqual({ scaleMargins: LAYOUT.price });
    }
    expect(lastMargins(volSeries())).toEqual(LAYOUT.vol);
  });

  it('the autoscale is today\'s (engine object back, no floor) and the first-listing mark is still drawn below its bar', async () => {
    render(<TvcChart symbol="AXTI" visible tick={null} onHouse={() => {}} preset={PRESET} />);
    await flush();
    expect(provider()(() => ENGINE)).toBe(ENGINE);
    const mk = candles().setMarkers.mock.calls.at(-1)?.[0] ?? [];
    expect(mk).toHaveLength(1);
    expect(mk[0]).toMatchObject({ time: XS[3], position: 'belowBar', text: 'S2 from 2025 · DM from 2025' });
  });
});

describe('NEGATIVE — no preset (Watch, Past A+, Replays, cards): exactly today\'s options', () => {
  it('candles priceFormat is today\'s {type price, precision, minMove} — never custom', async () => {
    render(<TvcChart symbol="AXTI" visible tick={null} onHouse={() => {}} />);
    await flush();
    const prec = ggrcPrecision(C[C.length - 1]);
    const pf = priceFormats();
    expect(pf.length).toBeGreaterThan(0);
    for (const f of pf) expect(f).toEqual({ type: 'price', precision: prec.precision, minMove: prec.minMove });
  });

  it('candles + the stored SMA: today\'s layout margins (band below the low); volume: today\'s', async () => {
    render(<TvcChart symbol="AXTI" visible tick={null} onHouse={() => {}} />);
    await flush();
    expect(priceSeries()).toHaveLength(2);
    for (const s of priceSeries()) {
      for (const c of s.ps.applyOptions.mock.calls) expect(c[0]).toEqual({ scaleMargins: LAYOUT.price });
    }
    expect(lastMargins(volSeries())).toEqual(LAYOUT.vol);
  });

  it('the provider hands back the engine\'s own object — today\'s bottom row on the run is below 0 (the rows the preset blanks)', async () => {
    render(<TvcChart symbol="AXTI" visible tick={null} onHouse={() => {}} />);
    await flush();
    expect(provider()(() => ENGINE)).toBe(ENGINE);
    expect(bottomRow(LAYOUT.price, ENGINE)).toBeLessThan(0);
  });

  it('with levels the answer is tvcLevelAutoscale\'s exactly (a below margin is kept)', async () => {
    const levels: TvcLevel[] = [{ side: 'stop', price: 1, label: 'stop', color: '#f43f5e', dashed: false, ctx: false } as TvcLevel];
    render(<TvcChart symbol="AXTI" visible tick={null} onHouse={() => {}} levels={levels} />);
    await flush();
    const want = tvcLevelAutoscale(ENGINE, levels);
    expect(want).not.toBe(ENGINE);
    expect(want!.margins!.below).toBeGreaterThan(0);
    expect(provider()(() => ENGINE)).toEqual(want);
  });
});
