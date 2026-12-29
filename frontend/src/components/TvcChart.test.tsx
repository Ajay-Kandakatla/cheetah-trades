/* ⇄ TvcChart — the TV-style chart (2026-12-06, spec tvchart rev 2 §3.5 / §4 WP fe-chart).
 * Ajay 2026-12-06: "Give me a toggle for traderview.. I will add the indicators manually. but I want you to hook up our
 * massive data in to trader view."
 *
 * Ajay 2026-12-07: "Can you default trading view on the top not the button on the chart itself the house button but on
 * the top. Also make it available on all Gajjals tabs and hide the gajjals audited tab.. Not using it" (spec tvdefault
 * rev 2 §3.6 / §4.2): no House / all button on the chart, a "House chart" button in the failed-read box, the runner
 * chart's price precision [C3], the [relayed] start set (9 EMA + 21 EMA + VWAP + volume, and the 50 EMA since 2026-12-28) and the card's served entry /
 * trigger and stop levels [C2].
 *
 * lightweight-charts is mocked (jsdom has no canvas — the GgRunChart.test.tsx way) with spies on the chart, its series,
 * its time scale and the primitives handed to the candles. The store is the real one (localStorage).
 * 12-07: every test before the start-set block seeds the VOLUME-ONLY list (the old default) so its fetch counts stay
 * the cost of that path; the start-set block clears it and pins the new default's cost (one warm page at open). */
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, within } from '@testing-library/react';
import { Component, type ReactNode } from 'react';

const h = vi.hoisted(() => {
  type Spy = ReturnType<typeof vi.fn>;
  const charts: any[] = [];
  const state = { throwOnCandleSetData: false, barsBefore: 5, price: 12.34 as number | null, logical: [2, 5] as number[] };
  const createChart: Spy = vi.fn((el: unknown, opts: unknown) => {
    const ts: any = {
      setVisibleLogicalRange: vi.fn(),
      getVisibleLogicalRange: vi.fn(() => ({ from: 10, to: 30 })),
      fitContent: vi.fn(),
      logicalToCoordinate: vi.fn((l: number) => l * 10),
      timeToCoordinate: vi.fn(() => null),
      coordinateToLogical: vi.fn(() => state.logical.shift() ?? 0),
      subscribeVisibleLogicalRangeChange: vi.fn((fn: any) => { ts.rangeFn = fn; }),
      unsubscribeVisibleLogicalRangeChange: vi.fn(),
    };
    const c: any = {
      el, opts, series: [] as any[], ts, removeSeries: vi.fn(), timeScale: () => ts,
      subscribeCrosshairMove: vi.fn((fn: any) => { c.moveFn = fn; }), unsubscribeCrosshairMove: vi.fn(),
      subscribeClick: vi.fn((fn: any) => { c.clickFn = fn; }), unsubscribeClick: vi.fn(),
      applyOptions: vi.fn(), remove: vi.fn(),
    };
    const add = (kind: string) => vi.fn((o: any) => {
      const s: any = {
        kind, opts: o, prims: [] as any[], priceLines: [] as any[],
        setData: vi.fn(() => { if (kind === 'candle' && state.throwOnCandleSetData) throw new Error('engine'); }),
        update: vi.fn(), applyOptions: vi.fn(),
        attachPrimitive: vi.fn((p: any) => { s.prims.push(p); p.attached?.({ chart: c, series: s, requestUpdate: () => {} }); }),
        ps: { applyOptions: vi.fn() },
        priceScale: () => s.ps,
        createPriceLine: vi.fn((pl: any) => { s.priceLines.push(pl); return pl; }), removePriceLine: vi.fn(),
        coordinateToPrice: vi.fn(() => state.price),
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
import { TvcDrawingsPrimitive } from './tvcDrawingsPrimitive';
import { TvcSessionsPrimitive } from './tvcSessionsPrimitive';
import { TvcLevelsPrimitive } from './tvcLevelsPrimitive';
import { TvcVProfilePrimitive } from './tvcVProfilePrimitive';
import { parseGgwVProfile, type GgwVProfile } from '../lib/ggwVProfile';
import { tvcVpAutoscale, tvcVpFirstGap, tvcVpLiveGap, tvcVpRange } from '../lib/tvcVProfile';
import { resetTvcBarsCacheForTests } from '../hooks/useTvcBars';
import { resetTvcStoreForTests, TVC_DRAW_KEY, TVC_IND_KEY, TVC_TF_KEY } from '../lib/tvcStore';
import { TVC_IND_START, TVC_SUB_MIN_BOX_PX, tvcPaneLayout } from '../lib/tvcIndicators';
import { VOL_UP } from '../lib/volumePane';
import { ggrcPrecision } from '../lib/ggRunChart';
import { BOX_H } from '../lib/labelLayout';
import { tvcLevelAutoscale, type TvcLevel } from '../lib/tvcLevels';
import { TVC_WORDS, tvcInitialRange, tvcKeepRange, type TvcTick } from '../lib/tvcBars';

/* ── the §3.2 payload ── */
const X0 = Date.UTC(2026, 11, 4, 9, 30) / 1000;
const ET = 5 * 3600;
function pay(o: { from?: number; n?: number; basis?: string | null; refresh?: number; tick_until?: number | null;
  has_more?: boolean; notes?: any[]; view_bars?: number } = {}): any {
  const from = o.from ?? 0, n = o.n ?? 30;
  const x = Array.from({ length: n }, (_, k) => X0 + (from + k) * 300);
  const c = x.map((_, k) => 10 + (from + k) * 0.01);
  return {
    state: 'ok', symbol: 'MU', tf: '5m', bar_sec: 300,
    frames: [{ key: '1m', label: '1m' }, { key: '5m', label: '5m' }, { key: '15m', label: '15m' }, { key: '1h', label: '1h' }, { key: '1D', label: '1D' }],
    bars: { t: x.map((v) => v + ET), x, o: c, h: c.map((v) => v + 0.05), l: c.map((v) => v - 0.05), c, v: c.map(() => 100), s: c.map(() => null) },
    has_more: o.has_more ?? true, forming: true, view_bars: o.view_bars ?? n, right_gap_bars: 12, roll_hour: 20,
    tick_until: o.tick_until === undefined ? X0 + 6.5 * 3600 : o.tick_until,
    session_words: { on: '🌙 overnight', pre: 'pre-market', ah: 'after-hours' }, splits: [],
    basis: o.basis === undefined ? '' : o.basis, notes: o.notes ?? [], as_of_et: '10:00:00', refresh_sec: o.refresh ?? 60,
    source: 'Massive aggregates · split-adjusted when read · times ET · display only, UNMEASURED', text: null,
  };
}
const LAST_T = X0 + 29 * 300 + ET;

type Ans = { json?: unknown; status?: number };
let live: Ans[] = [];
let hist: Ans[] = [];
const fetchMock = vi.fn((url: string, init?: RequestInit) => {
  const q = url.includes('before=') ? hist : live;
  const a = q.length > 1 ? q.shift()! : q[0];
  const sig = init?.signal as AbortSignal | undefined;
  return new Promise<Response>((resolve, reject) => {
    if (sig?.aborted || !a) { reject(new Error('aborted')); return; }
    const status = a.status ?? 200;
    resolve({ ok: status < 300, status, json: () => Promise.resolve(a.json) } as Response);
  });
});
const histUrls = () => fetchMock.mock.calls.map((c) => String(c[0])).filter((u) => u.includes('before='));
const flush = async () => { await act(async () => { for (let i = 0; i < 20; i += 1) await Promise.resolve(); }); };

/** A memory Storage (jsdom here serves no usable localStorage) — stubbed per test, unstubbed after. */
function memStorage(): Storage {
  const m = new Map<string, string>();
  return {
    get length() { return m.size; },
    clear: () => m.clear(),
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    key: (i: number) => Array.from(m.keys())[i] ?? null,
    removeItem: (k: string) => { m.delete(k); },
    setItem: (k: string, v: string) => { m.set(k, String(v)); },
  } as Storage;
}

let boxH = 400;
/** The start set before 12-07 — volume only. */
const VOL_ONLY = [{ id: 'vol-1', kind: 'vol', on: true, color: VOL_UP }];
const chart = () => h.charts[h.charts.length - 1];
const candles = () => chart().series.find((s: any) => s.kind === 'candle');
const lines = () => chart().series.filter((s: any) => s.kind === 'line');
const hists = () => chart().series.filter((s: any) => s.kind === 'hist');
const drawPrim = (): TvcDrawingsPrimitive => candles().prims.find((p: any) => p instanceof TvcDrawingsPrimitive);
const sessPrim = (): TvcSessionsPrimitive => candles().prims.find((p: any) => p instanceof TvcSessionsPrimitive);
const lvlPrim = (): TvcLevelsPrimitive => candles().prims.find((p: any) => p instanceof TvcLevelsPrimitive);
const canvas = () => screen.getByTestId('tvc-canvas-MU');

async function mount(props: Partial<{ big: boolean; visible: boolean; tick: TvcTick | null; levels: TvcLevel[]; vprofile: GgwVProfile | null }> = {}) {
  const onHouse = vi.fn();
  const r = render(<TvcChart symbol="MU" visible={props.visible ?? true} big={props.big} tick={props.tick ?? null} onHouse={onHouse}
                             levels={props.levels} vprofile={props.vprofile} />);
  await flush();
  return { ...r, onHouse };
}
async function openInd() { fireEvent.click(screen.getByTestId('tvc-ind')); await flush(); return screen.getByTestId('tvc-menu-ind'); }
async function addInd(kind: string) {
  const m = await openInd();
  fireEvent.click(within(m).getByTestId(`tvc-add-${kind}`));
  await flush();
  fireEvent.click(screen.getByTestId('tvc-ind'));
  await flush();
}
async function pickTool(t: 'hline' | 'trend') {
  fireEvent.click(screen.getByTestId('tvc-draw'));
  await flush();
  fireEvent.click(screen.getByTestId(`tvc-tool-${t}`));
  await flush();
}
async function click(param: any) { await act(async () => { chart().clickFn(param); }); await flush(); }
const storedDraws = () => JSON.parse(window.localStorage.getItem(TVC_DRAW_KEY) ?? '{}');

beforeEach(() => {
  vi.useFakeTimers();
  h.charts.length = 0;
  h.createChart.mockClear();
  h.state.throwOnCandleSetData = false;
  h.state.barsBefore = 5;
  h.state.price = 12.34;
  h.state.logical = [2, 5];
  fetchMock.mockClear();
  live = [{ json: pay() }];
  hist = [{ json: pay({ from: -10, n: 11, refresh: 0 }) }];
  (globalThis as any).fetch = fetchMock;
  (globalThis as any).ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
  Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'visible' });
  boxH = 400;
  Object.defineProperty(HTMLElement.prototype, 'clientHeight', { configurable: true, get: () => boxH });
  Object.defineProperty(HTMLElement.prototype, 'clientWidth', { configurable: true, get: () => 600 });
  vi.stubGlobal('localStorage', memStorage());
  // 12-07: the old default (volume only) — the start-set block below removes it
  window.localStorage.setItem(TVC_IND_KEY, JSON.stringify(VOL_ONLY));
  resetTvcStoreForTests();
  resetTvcBarsCacheForTests();
});
afterEach(() => {
  vi.clearAllTimers();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('TvcChart — the engine', () => {
  it('one createChart; candles at tvcDisplayTime (END stamp: +bar seconds); the served right gap; the first view', async () => {
    await mount();
    expect(h.createChart).toHaveBeenCalledTimes(1);
    const data = candles().setData.mock.calls.at(-1)[0];
    expect(data).toHaveLength(30);
    expect(data[0].time).toBe(X0 + 300);
    expect(data[29].time).toBe(X0 + 29 * 300 + 300);
    const ts = chart().applyOptions.mock.calls.map((c: any) => c[0].timeScale).filter(Boolean);
    expect(ts.at(-1)).toMatchObject({ rightOffset: 12, timeVisible: true, secondsVisible: false, shiftVisibleRangeOnNewBar: true });
    expect(chart().ts.setVisibleLogicalRange).toHaveBeenCalledWith(tvcInitialRange(30, 30, 12));
    expect(chart().opts.crosshair.mode).toBe(0);
  });

  it('a board tile: both mouse-wheel options off, no vertical touch drag; ⤢ (big) turns the wheel on', async () => {
    const a = await mount();
    expect(chart().opts.handleScroll).toMatchObject({ mouseWheel: false, vertTouchDrag: false });
    expect(chart().opts.handleScale).toMatchObject({ mouseWheel: false });
    a.unmount();
    await mount({ big: true });
    expect(chart().opts.handleScroll.mouseWheel).toBe(true);
    expect(chart().opts.handleScale.mouseWheel).toBe(true);
  });

  it('volume (a volume-only saved list — the start set before 12-07) is a histogram on tvc-vol', async () => {
    await mount();
    const v = hists();
    expect(v).toHaveLength(1);
    expect(v[0].opts.priceScaleId).toBe('tvc-vol');
    expect(v[0].setData.mock.calls.at(-1)[0]).toHaveLength(30);
  });

  it('adding RSI creates a series on tvc-rsi with the fixed 0–100 provider and the 30 / 70 lines; removing it removes the series', async () => {
    await mount();
    await addInd('rsi');
    const rsi = lines().find((s: any) => s.opts.priceScaleId === 'tvc-rsi');
    expect(rsi).toBeTruthy();
    expect(rsi.opts.autoscaleInfoProvider()).toEqual({ priceRange: { minValue: 0, maxValue: 100 } });
    expect(rsi.priceLines.map((p: any) => p.price)).toEqual([30, 70]);
    const m = await openInd();
    const row = within(m).getAllByTestId(/^tvc-ind-rsi/)[0];
    fireEvent.click(within(row).getByTestId(/^tvc-ind-x-/));
    await flush();
    expect(chart().removeSeries).toHaveBeenCalledWith(rsi);
  });

  it('an edit of a length calls setData on the SAME series — no new series', async () => {
    await mount();
    await addInd('ema');
    const before = lines().length;
    const ema = lines()[0];
    const calls = ema.setData.mock.calls.length;
    const m = await openInd();
    const len = within(m).getByTestId(/^tvc-ind-len-ema/);
    fireEvent.change(len, { target: { value: '20' } });
    await flush();
    expect(lines()).toHaveLength(before);
    expect(ema.setData.mock.calls.length).toBeGreaterThan(calls);
    expect(JSON.parse(window.localStorage.getItem(TVC_IND_KEY)!).find((i: any) => i.kind === 'ema').len).toBe(20);
  });

  it('[C5] NO point handed to any line series carries value null or NaN (EMA 50 on 30 bars → whitespace points)', async () => {
    await mount();
    await addInd('ema');
    const m = await openInd();
    fireEvent.change(within(m).getByTestId(/^tvc-ind-len-ema/), { target: { value: '50' } });
    await flush();
    fireEvent.click(screen.getByTestId('tvc-ind'));
    await flush();
    await addInd('macd');
    await addInd('bb');
    for (const s of lines()) {
      for (const call of s.setData.mock.calls) {
        for (const pt of call[0]) {
          if ('value' in pt) expect(Number.isFinite(pt.value)).toBe(true);
        }
      }
    }
    const ema = lines()[0].setData.mock.calls.at(-1)[0];
    expect(ema).toHaveLength(40);                                   // 30 live + the ONE warm page (EMA is warm)
    expect(histUrls()).toHaveLength(1);
    expect(ema.every((pt: any) => !('value' in pt))).toBe(true);
  });

  it(`[C10] a box under TVC_SUB_MIN_BOX_PX → no RSI / MACD series, their values in the readout, the words on the button + the rows`, async () => {
    boxH = TVC_SUB_MIN_BOX_PX - 1;
    await mount();
    await addInd('rsi');
    await addInd('macd');
    expect(chart().series.some((s: any) => s.opts.priceScaleId === 'tvc-rsi' || s.opts.priceScaleId === 'tvc-macd')).toBe(false);
    const ro = screen.getByTestId('tvc-readout').textContent ?? '';
    expect(ro).toContain('RSI 14');
    expect(ro).toContain('MACD 12 26 9');
    const btn = screen.getByTestId('tvc-ind');
    expect(btn.textContent).toContain('•');
    expect(btn.getAttribute('title')).toBe(TVC_WORDS.subHidden);
    const m = await openInd();
    expect(within(m).getAllByText(TVC_WORDS.subHidden)).toHaveLength(2);
  });

  it('a box at TVC_SUB_MIN_BOX_PX draws RSI and says nothing', async () => {
    boxH = TVC_SUB_MIN_BOX_PX;
    await mount();
    await addInd('rsi');
    expect(lines().some((s: any) => s.opts.priceScaleId === 'tvc-rsi')).toBe(true);
    expect(screen.getByTestId('tvc-ind').getAttribute('title')).toBeNull();
  });

  it('the readout: SYM · frame · the last bar range when not hovering', async () => {
    await mount();
    const ro = screen.getByTestId('tvc-readout').textContent ?? '';
    expect(ro.startsWith('MU · 5m · ')).toBe(true);
    expect(ro).toContain('11:55–12:00 ET');
    expect(ro).toContain(TVC_WORDS.forming);
  });
});

describe('TvcChart — scroll-back [C8]', () => {
  it('a volume-only list: NO history GET at open — the range callback fired by the FIRST draw asks nothing; after a pointerdown it asks ONCE and keeps the range', async () => {
    await mount();
    const fn = chart().ts.rangeFn;
    await act(async () => { fn({ from: 0, to: 20 }); });
    await flush();
    expect(histUrls()).toHaveLength(0);
    fireEvent.pointerDown(canvas());
    chart().ts.setVisibleLogicalRange.mockClear();
    await act(async () => { fn({ from: 0, to: 20 }); });
    await flush();
    expect(histUrls()).toHaveLength(1);
    expect(histUrls()[0]).toContain(`before=${X0 + ET}`);
    expect(chart().ts.setVisibleLogicalRange).toHaveBeenCalledWith(tvcKeepRange({ from: 10, to: 30 }, 10));
  });

  it('NEGATIVE — far from the left edge (barsBefore ≥ the trigger) → no page', async () => {
    h.state.barsBefore = 500;
    await mount();
    fireEvent.pointerDown(canvas());
    await act(async () => { chart().ts.rangeFn({ from: 0, to: 20 }); });
    await flush();
    expect(histUrls()).toHaveLength(0);
  });

  it('NEGATIVE — a page that did not line up is not re-asked until his NEXT gesture', async () => {
    hist = [{ json: { ...pay({ from: -10, n: 11, refresh: 0 }), bars: { ...pay({ from: -10, n: 11 }).bars, c: Array(11).fill(99), o: Array(11).fill(99), h: Array(11).fill(99.5), l: Array(11).fill(98) } } }];
    await mount();
    fireEvent.wheel(canvas());
    await act(async () => { chart().ts.rangeFn({ from: 0, to: 20 }); });
    await flush();
    expect(screen.getByTestId('tvc-notice').textContent).toBe(TVC_WORDS.historyWait);
    await act(async () => { chart().ts.rangeFn({ from: 0, to: 19 }); });
    await flush();
    expect(histUrls()).toHaveLength(1);
    fireEvent.touchStart(canvas());
    await act(async () => { chart().ts.rangeFn({ from: 0, to: 18 }); });
    await flush();
    expect(histUrls()).toHaveLength(2);
  });
});

describe('TvcChart — live [C3]', () => {
  it('a tick calls update (never setData) with the moved close', async () => {
    const r = await mount();
    const sets = candles().setData.mock.calls.length;
    r.rerender(<TvcChart symbol="MU" visible tick={{ price: 10.5, epoch: LAST_T + 30 }} onHouse={() => {}} />);
    await flush();
    expect(candles().update).toHaveBeenCalledTimes(1);
    expect(candles().update.mock.calls[0][0]).toMatchObject({ time: X0 + 30 * 300, close: 10.5, high: 10.5 });
    expect(candles().setData.mock.calls.length).toBe(sets);
  });

  it('NEGATIVE — a tick tvcApplyTick answers null for (an older print / past tick_until) → no engine call', async () => {
    live = [{ json: pay({ tick_until: null }) }];
    const r = await mount();
    r.rerender(<TvcChart symbol="MU" visible tick={{ price: 10.5, epoch: LAST_T - 900 }} onHouse={() => {}} />);
    await flush();
    r.rerender(<TvcChart symbol="MU" visible tick={{ price: 10.5, epoch: LAST_T + 600 }} onHouse={() => {}} />);
    await flush();
    expect(candles().update).not.toHaveBeenCalled();
  });

  it('visible false → no fetch, no timer', async () => {
    await mount({ visible: false });
    expect(fetchMock).not.toHaveBeenCalled();
    expect(vi.getTimerCount()).toBe(0);
  });

  it('unmount → chart.remove() and every listener off', async () => {
    const r = await mount();
    const c = chart();
    const el = canvas();
    const off = vi.spyOn(el, 'removeEventListener');
    r.unmount();
    expect(c.remove).toHaveBeenCalledTimes(1);
    expect(c.unsubscribeClick).toHaveBeenCalledWith(c.clickFn);
    expect(c.unsubscribeCrosshairMove).toHaveBeenCalledWith(c.moveFn);
    expect(c.ts.unsubscribeVisibleLogicalRangeChange).toHaveBeenCalledWith(c.ts.rangeFn);
    expect(off.mock.calls.map((x) => x[0]).sort()).toEqual(['pointerdown', 'touchstart', 'wheel']);
    expect(vi.getTimerCount()).toBe(0);
  });

  it('NEGATIVE — an engine setData that throws in the effect lands in an error boundary; a sibling stays mounted', async () => {
    h.state.throwOnCandleSetData = true;
    const err = vi.spyOn(console, 'error').mockImplementation(() => {});
    class B extends Component<{ children?: ReactNode }, { failed: boolean }> {
      state = { failed: false };
      static getDerivedStateFromError() { return { failed: true }; }
      render() { return this.state.failed ? <p data-testid="fault">fault</p> : this.props.children; }
    }
    render(<div><B><TvcChart symbol="MU" visible onHouse={() => {}} /></B><span data-testid="sibling">still here</span></div>);
    await flush();
    expect(screen.getByTestId('fault')).toBeTruthy();
    expect(screen.getByTestId('sibling').textContent).toBe('still here');
    err.mockRestore();
  });

  it('notes → ONE chip whose title joins the note texts, the source and the as-of time; full list only in ⤢', async () => {
    live = [{ json: pay({ notes: [{ kind: 'split', text: '🔀 1-for-22 split on 2026-12-07' }, { kind: 'dropped', text: '2 bars with a bad price were left out' }] }) }];
    const a = await mount();
    const chip = screen.getByTestId('tvc-notes-chip');
    expect(chip.textContent).toBe('🔀');
    expect(chip.getAttribute('title')).toContain('1-for-22');
    expect(chip.getAttribute('title')).toContain('left out');
    expect(chip.getAttribute('title')).toContain('Massive aggregates');
    expect(chip.getAttribute('title')).toContain('10:00:00');
    expect(screen.queryByTestId('tvc-notes')).toBeNull();
    a.unmount();
    await mount({ big: true });
    expect(screen.getByTestId('tvc-notes').querySelectorAll('li')).toHaveLength(2);
  });

  it('a served empty / error answer → the served words (↻ only on error)', async () => {
    live = [{ json: { state: 'error', symbol: 'MU', tf: '5m', text: 'The bars for MU could not be read — the price feed did not answer.' } }];
    await mount();
    expect(screen.getByTestId('tvc-msg').textContent).toContain('could not be read');
    expect(screen.getByTestId('tvc-retry')).toBeTruthy();
  });
});

describe('TvcChart — his tools', () => {
  it('hline: one click → stored with the price from coordinateToPrice, drawn, tool back to cursor', async () => {
    await mount();
    await pickTool('hline');
    expect(canvas().getAttribute('data-tool')).toBe('hline');
    await click({ point: { x: 50, y: 60 } });
    const set = storedDraws().MU;
    expect(set.items).toHaveLength(1);
    expect(set.items[0]).toMatchObject({ kind: 'hline', p: 12.34 });
    expect(drawPrim().data.items).toHaveLength(1);
    expect(canvas().getAttribute('data-tool')).toBe('cursor');
  });

  it('trend: two clicks → one trend line anchored on bar STARTs', async () => {
    await mount();
    await pickTool('trend');
    await click({ point: { x: 20, y: 60 } });
    expect(storedDraws().MU).toBeUndefined();
    await click({ point: { x: 50, y: 60 } });
    const d = storedDraws().MU.items[0];
    expect(d.kind).toBe('trend');
    expect(d.a.t).toBe(X0 + 2 * 300 + ET);
    expect(d.b.t).toBe(X0 + 5 * 300 + ET);
  });

  it('trend: Escape after the first click cancels and does NOT reach a document listener (never closes ⤢)', async () => {
    await mount();
    await pickTool('trend');
    await click({ point: { x: 20, y: 60 } });
    const spy = vi.fn();
    document.addEventListener('keydown', spy);
    fireEvent.keyDown(canvas(), { key: 'Escape' });
    await flush();
    document.removeEventListener('keydown', spy);
    expect(spy).not.toHaveBeenCalled();
    expect(canvas().getAttribute('data-tool')).toBe('cursor');
    await click({ point: { x: 50, y: 60 } });
    expect(storedDraws().MU).toBeUndefined();
  });

  it('select + Delete removes; NEGATIVE: Delete / ArrowLeft typed in a menu field remove nothing and reach no document listener', async () => {
    await mount();
    await pickTool('hline');
    await click({ point: { x: 50, y: 60 } });
    const id = storedDraws().MU.items[0].id;
    await click({ point: { x: 50, y: 60 }, hoveredObjectId: id });
    expect(drawPrim().data.selected).toBe(id);
    await addInd('ema');
    const m = await openInd();
    const field = within(m).getByTestId(/^tvc-ind-len-ema/);
    const spy = vi.fn();
    document.addEventListener('keydown', spy);
    fireEvent.keyDown(field, { key: 'Delete' });
    fireEvent.keyDown(field, { key: 'ArrowLeft' });
    document.removeEventListener('keydown', spy);
    expect(spy).not.toHaveBeenCalled();
    expect(storedDraws().MU.items).toHaveLength(1);
    fireEvent.keyDown(canvas(), { key: 'Delete' });
    await flush();
    expect(storedDraws().MU).toBeUndefined();
  });

  it('Clear all is two-step', async () => {
    await mount();
    await pickTool('hline');
    await click({ point: { x: 50, y: 60 } });
    fireEvent.click(screen.getByTestId('tvc-draw'));
    await flush();
    const btn = screen.getByTestId('tvc-clear');
    expect(btn.textContent).toBe('Clear all (1)');
    fireEvent.click(btn);
    await flush();
    expect(screen.getByTestId('tvc-clear').textContent).toBe('Clear 1?');
    expect(storedDraws().MU.items).toHaveLength(1);
    fireEvent.click(screen.getByTestId('tvc-clear'));
    await flush();
    expect(storedDraws().MU).toBeUndefined();
  });

  it('[C1] lines drawn before a split (stored "" , served a split) are not drawn and the menu says so', async () => {
    window.localStorage.setItem(TVC_DRAW_KEY, JSON.stringify({ MU: { basis: '', items: [{ id: 'h1', kind: 'hline', p: 50, color: '#38bdf8' }] } }));
    resetTvcStoreForTests();
    live = [{ json: pay({ basis: '2026-12-07:22:1' }) }];
    await mount();
    expect(drawPrim().data.items).toHaveLength(0);
    fireEvent.click(screen.getByTestId('tvc-draw'));
    await flush();
    expect(screen.getByTestId('tvc-stale').textContent).toContain('1 drawing from before the split — not drawn');
  });

  it.each([
    ['a served basis null (unknown)', null],
    ['a served basis OLDER than the stored one', '2025-01-02:2:1'],
  ])('[C1] NEGATIVE — %s → every stored line is drawn, no "from before the split" row', async (_n, served) => {
    window.localStorage.setItem(TVC_DRAW_KEY, JSON.stringify({ MU: { basis: '2026-12-07:22:1', items: [{ id: 'h1', kind: 'hline', p: 50, color: '#38bdf8' }] } }));
    resetTvcStoreForTests();
    live = [{ json: pay({ basis: served }) }];
    await mount();
    expect(drawPrim().data.items).toHaveLength(1);
    fireEvent.click(screen.getByTestId('tvc-draw'));
    await flush();
    expect(screen.queryByTestId('tvc-stale')).toBeNull();
  });

  it('the sessions primitive gets the bars, the served roll hour and the pane cuts', async () => {
    await mount();
    await addInd('rsi');
    expect(sessPrim().data.rollHour).toBe(20);
    expect(sessPrim().data.bars).toHaveLength(40);                  // RSI needs earlier bars → the ONE warm page
    expect(sessPrim().data.cuts.length).toBe(1);
  });

  /* refix 2026-12-06: 1D handed daily bars to the sessions primitive with no frame guard → a day line per candle. */
  const multiDay = (tf: string, bar_sec: number) => {
    const P = pay({ n: 30 });
    const x = P.bars.x.map((_: number, k: number) => X0 + k * 86400);
    return { ...P, tf, bar_sec, bars: { ...P.bars, x, t: x.map((v: number) => v + ET) } };
  };
  it('the 1D frame → the sessions primitive is told `daily` and draws no day lines', async () => {
    window.localStorage.setItem(TVC_TF_KEY, JSON.stringify('1D'));
    resetTvcStoreForTests();
    live = [{ json: multiDay('1D', 86400) }];
    await mount();
    expect(sessPrim().data.daily).toBe(true);
    expect(sessPrim().data.bars.length).toBeGreaterThan(1);
    expect(sessPrim().seps).toEqual([]);
  });
  it('NEGATIVE — an intraday frame over several dates keeps its day lines', async () => {
    live = [{ json: multiDay('5m', 300) }];
    await mount();
    expect(sessPrim().data.daily).toBe(false);
    expect(sessPrim().seps.length).toBeGreaterThan(0);
  });
});

describe('TvcChart — source guards', () => {
  /* the tsc-safe read of GajjalaBoard.phone.test.tsx (no node types in the app tsconfig; paths from frontend/) */
  const SRC: Record<string, string> = {};
  const files = ['TvcChart.tsx', 'TvcToolbar.tsx', 'tvcSessionsPrimitive.ts', 'tvcDrawingsPrimitive.ts', '../hooks/useTvcBars.ts', '../styles/tvc.css',
    'tvcLevelsPrimitive.ts', 'planLabelsPrimitive.ts'];
  beforeAll(async () => {
    const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const fs: any = mod?.default || mod;
    const root = (globalThis as any).process?.cwd?.() || '.';
    for (const f of files) SRC[f] = fs.readFileSync(`${root}/src/components/${f}`, 'utf8');
  });
  const src = (f: string) => SRC[f];

  it('the engine comes from lightweight-charts only; never the licensed names, the hosted script, a socket, an email or the b-word', () => {
    for (const f of files) {
      const s = src(f);
      expect(s, f).not.toMatch(/TradingViewAdvancedChart|tvDatafeed|tv\.js|tradingview\.com|\/tv\/udf/);
      expect(s, f).not.toMatch(/WebSocket|EventSource/);
      expect(s, f).not.toMatch(/[\w.+-]+@[\w-]+\.[a-z]{2,}/i);
      expect(s, f).not.toMatch(/bounc/i);
    }
    const imports = files.filter((f) => f.endsWith('.ts') || f.endsWith('.tsx'))
      .flatMap((f) => Array.from(src(f).matchAll(/from '([^']+)'/g), (m) => String(m[1])));
    const engines = imports.filter((m) => /chart/i.test(m) && !m.startsWith('.'));
    expect(new Set(engines)).toEqual(new Set(['lightweight-charts']));
  });

  it('[C6a] tvc.css holds NO .tvc-flip / .tvc-wrap / .tvc-host rule and gives .tvc-toolbar min-width: 0', () => {
    const css = src('../styles/tvc.css');
    expect(css).not.toMatch(/\.tvc-flip|\.tvc-wrap|\.tvc-host/);
    const tb = css.match(/\.tvc-toolbar\s*\{([^}]*)\}/);
    expect(tb?.[1]).toMatch(/min-width:\s*0/);
    expect(tb?.[1]).toMatch(/max-width:\s*100%/);
  });

  it('TvcChart is the only importer of tvc.css among these files', () => {
    expect(src('TvcChart.tsx')).toContain("import '../styles/tvc.css';");
    for (const f of files.slice(1, 5)) expect(src(f), f).not.toContain('tvc.css');
  });
});

/* ── a frame switch gets its own first view (refix 2026-12-06): on the render where `tf` changes the hook still holds the
 *    OLD frame's answer; the chart must neither redraw those bars under the new frame nor mark the new frame as drawn. ── */
describe('TvcChart — a frame switch', () => {
  const D0 = Date.UTC(2026, 5, 1) / 1000;
  function payDay(n = 126): any {
    const x = Array.from({ length: n }, (_, k) => D0 + k * 86400);
    const c = x.map((_, k) => 50 + k * 0.1);
    return {
      ...pay(), tf: '1D', bar_sec: 86400, view_bars: n, tick_until: null,
      bars: { t: x, x, o: c, h: c.map((v) => v + 1), l: c.map((v) => v - 1), c, v: c.map(() => 1000), s: c.map(() => null) },
    };
  }
  let dayAns: any = null;
  let dayHold: ((r: Response) => void) | null = null;
  let holdDay = false;
  const routed = vi.fn((url: string) => {
    const isDay = url.includes('tf=1D');
    const j = url.includes('before=') ? pay({ from: -10, n: 11, refresh: 0 }) : isDay ? dayAns : pay();
    const res = { ok: true, status: 200, json: () => Promise.resolve(j) } as Response;
    if (isDay && holdDay) return new Promise<Response>((resolve) => { dayHold = resolve; });
    return Promise.resolve(res);
  });
  const release = async () => {
    const r = dayHold;
    dayHold = null;
    holdDay = false;
    await act(async () => { r?.({ ok: true, status: 200, json: () => Promise.resolve(dayAns) } as Response); });
    await flush();
  };
  async function pickTf(k: string) {
    fireEvent.click(screen.getByTestId('tvc-tf'));
    await flush();
    fireEvent.click(screen.getByTestId(`tvc-tf-${k}`));
  }
  const lens = (from: number) => candles().setData.mock.calls.slice(from).map((c: any) => c[0].length);
  const ranges = (from: number) => chart().ts.setVisibleLogicalRange.mock.calls.slice(from).map((c: any) => c[0]);

  beforeEach(() => {
    dayAns = payDay();
    dayHold = null;
    holdDay = false;
    routed.mockClear();
    (globalThis as any).fetch = routed;
  });

  it('5m (30 bars) → 1D (126): the old bars are never re-sent, and the ONLY view set is the 1D first view', async () => {
    await mount();
    expect(lens(0).at(-1)).toBe(30);
    const nData = candles().setData.mock.calls.length;
    const nRange = chart().ts.setVisibleLogicalRange.mock.calls.length;
    await pickTf('1D');
    await flush();
    expect(lens(nData)).not.toContain(30);
    expect(lens(nData).at(-1)).toBe(126);
    expect(ranges(nRange)).toEqual([tvcInitialRange(126, 126, 12)]);
    expect(ranges(nRange)).toEqual([{ from: -0.5, to: 137 }]);
    expect(candles().setData.mock.calls.at(-1)[0][0].time).toBe(D0);            // 1D is never END-shifted
    expect(h.createChart).toHaveBeenCalledTimes(1);
  });

  it('while 1D is loading: the 5m candles are cleared under the Loading words; then the 1D first view', async () => {
    await mount();
    holdDay = true;
    const nData = candles().setData.mock.calls.length;
    const nRange = chart().ts.setVisibleLogicalRange.mock.calls.length;
    await pickTf('1D');
    await flush();
    expect(screen.getByTestId('tvc-msg').textContent).toContain(TVC_WORDS.loading);
    expect(lens(nData)).toEqual([0]);
    expect(ranges(nRange)).toEqual([]);
    expect(screen.queryByTestId('tvc-readout')).toBeNull();
    await release();
    expect(screen.queryByTestId('tvc-msg')).toBeNull();
    expect(lens(nData)).toEqual([0, 126]);
    expect(ranges(nRange)).toEqual([tvcInitialRange(126, 126, 12)]);
  });

  it('back to a cached 5m: its own first view again (not the 1D range kept)', async () => {
    await mount();
    await pickTf('1D');
    await flush();
    const nData = candles().setData.mock.calls.length;
    const nRange = chart().ts.setVisibleLogicalRange.mock.calls.length;
    await pickTf('5m');
    await flush();
    expect(lens(nData)).not.toContain(126);
    expect(lens(nData).at(-1)).toBe(30);
    expect(ranges(nRange)[0]).toEqual(tvcInitialRange(30, 30, 12));
  });

  it('NEGATIVE: an answer for another frame (a 5m payload under 1D) is never drawn and never marks 1D as drawn', async () => {
    await mount();
    dayAns = pay();                                                              // tf '5m', 30 bars
    const nData = candles().setData.mock.calls.length;
    const nRange = chart().ts.setVisibleLogicalRange.mock.calls.length;
    await pickTf('1D');
    await flush();
    expect(lens(nData)).not.toContain(30);
    expect(ranges(nRange)).toEqual([]);
    expect(screen.queryByTestId('tvc-readout')).toBeNull();
    dayAns = payDay();                                                           // the real 1D answer on the next read
    await act(async () => { vi.advanceTimersByTime(60_000); });
    await flush();
    expect(lens(nData).at(-1)).toBe(126);
    expect(ranges(nRange)).toEqual([tvcInitialRange(126, 126, 12)]);
  });

  it('NEGATIVE: a re-read on the SAME frame keeps the view and never clears the candles', async () => {
    await mount();
    await pickTf('1D');
    await flush();
    const nData = candles().setData.mock.calls.length;
    const nRange = chart().ts.setVisibleLogicalRange.mock.calls.length;
    await act(async () => { vi.advanceTimersByTime(60_000); });
    await flush();
    expect(routed.mock.calls.filter((c) => String(c[0]).includes('tf=1D')).length).toBeGreaterThanOrEqual(2);
    expect(lens(nData)).not.toContain(0);
    expect(ranges(nRange)).toEqual([]);
  });

  it('NEGATIVE: off screen (visible false) on the same frame — the drawn candles stay, nothing is cleared', async () => {
    const r = await mount();
    const nData = candles().setData.mock.calls.length;
    r.rerender(<TvcChart symbol="MU" visible={false} tick={null} onHouse={r.onHouse} />);
    await flush();
    expect(lens(nData)).not.toContain(0);
  });
});

/* ── refix 2026-12-07 #2 — pounce REKR 5m ~02:50 ET: the shades / day line / "Mon 12-07" label drew at x ≈ 0. The cause
 * was lightweight-charts 4.2.3 answering 0 for a half-bar logical (proven on the REAL engine in tvcPrimitives.test.ts).
 * The suspect checked here: the engine's time scale = the UNION of every series' times, so an indicator / volume series
 * holding a time the candles do not would push candle 0 off logical 0. These pin that it never does, and that both
 * primitives get the candles' own display times (they place a bar by its TIME). */
describe('TvcChart — one time scale (refix 2026-12-07)', () => {
  const removed = () => new Set(chart().removeSeries.mock.calls.map((c: any) => c[0]));
  const lastTimes = (s: any): number[] => {
    const c = s.setData.mock.calls.at(-1);
    return c ? c[0].map((pt: any) => pt.time) : [];
  };
  /** Every live series' times ⊆ the candle times, and the earliest engine point IS candle 0 (→ bar i = logical i). */
  function expectOneScale() {
    const ct = lastTimes(candles());
    const cset = new Set(ct);
    const live = chart().series.filter((s: any) => s.kind !== 'candle' && !removed().has(s));
    const union = new Set<number>(ct);
    for (const s of live) for (const t of lastTimes(s)) { expect(cset.has(t)).toBe(true); union.add(t); }
    const sorted = Array.from(union).sort((a, b) => a - b);
    expect(sorted.length).toBe(ct.length);
    if (ct.length) expect(sorted[0]).toBe(ct[0]);
    expect(sessPrim().data.times).toEqual(ct);
    expect(drawPrim().data.times).toEqual(ct);
    expect(sessPrim().data.bars).toHaveLength(ct.length);
    return ct;
  }

  it('every indicator on (EMA / SMA / VWAP / Bollinger / RSI / MACD / volume) + the warm history page: one scale, candle 0 = logical 0', async () => {
    await mount();
    for (const k of ['ema', 'sma', 'vwap', 'bb', 'rsi', 'macd']) await addInd(k);
    const ct = expectOneScale();
    expect(ct).toHaveLength(40);                                                // 30 + the 10-bar warm page prepended
    expect(ct[0]).toBe(X0 - 10 * 300 + 300);
    expect(lines().length).toBeGreaterThanOrEqual(8);
  });

  it('NEGATIVE — an EMA longer than the bars (warm-up whitespace on every point) adds no time before the first candle', async () => {
    await mount();
    await addInd('ema');
    const m = await openInd();
    fireEvent.change(within(m).getByTestId(/^tvc-ind-len-ema/), { target: { value: '200' } });
    await flush();
    const ema = lines()[0];
    const pts = ema.setData.mock.calls.at(-1)[0];
    expect(pts.every((pt: any) => !('value' in pt))).toBe(true);               // all whitespace
    expectOneScale();
  });

  it('NEGATIVE — a scroll-back page prepended: the primitives get the longer times, still one scale', async () => {
    await mount();
    expect(expectOneScale()).toHaveLength(30);
    fireEvent.pointerDown(canvas());
    await act(async () => { chart().ts.rangeFn({ from: 0, to: 20 }); });
    await flush();
    const ct = expectOneScale();
    expect(ct).toHaveLength(40);
    expect(sessPrim().data.times![10]).toBe(X0 + 300);                         // the old candle 0 is now bar 10
  });

  it('NEGATIVE — no bars (a served empty answer): the primitives get no bars and no times', async () => {
    live = [{ json: { ...pay(), state: 'empty', bars: { t: [], x: [], o: [], h: [], l: [], c: [], v: [], s: [] }, text: 'No bars.' } }];
    await mount();
    expect(sessPrim().data.bars).toEqual([]);
    expect(sessPrim().data.times).toEqual([]);
    expect(drawPrim().data.times).toEqual([]);
  });

  it('NEGATIVE — a frame switch 5m → 1h → 5m: the primitives follow each frame\'s own candles; nothing of the old frame', async () => {
    const pay1h = () => {
      const P = pay({ n: 20 });
      const x = P.bars.x.map((_: number, k: number) => X0 + k * 3600);
      return { ...P, tf: '1h', bar_sec: 3600, bars: { ...P.bars, x, t: x.map((v: number) => v + ET) } };
    };
    let hold1h: ((r: Response) => void) | null = null;
    (globalThis as any).fetch = vi.fn((url: string) => {
      const j = url.includes('before=') ? pay({ from: -10, n: 11, refresh: 0 }) : url.includes('tf=1h') ? pay1h() : pay();
      const res = { ok: true, status: 200, json: () => Promise.resolve(j) } as Response;
      if (url.includes('tf=1h') && !url.includes('before=')) return new Promise<Response>((r) => { hold1h = () => r(res); });
      return Promise.resolve(res);
    });
    await mount();
    expect(expectOneScale()[0]).toBe(X0 + 300);
    fireEvent.click(screen.getByTestId('tvc-tf'));
    await flush();
    fireEvent.click(screen.getByTestId('tvc-tf-1h'));
    await flush();
    // 1h loading: the 5m candles cleared, and no 5m times are left with the primitives
    expect(candles().setData.mock.calls.at(-1)[0]).toEqual([]);
    expect(sessPrim().data.times).toEqual([]);
    expect(drawPrim().data.times).toEqual([]);
    await act(async () => { (hold1h as any)?.(); });
    await flush();
    const ct1 = expectOneScale();
    expect(ct1).toHaveLength(20);
    expect(ct1[1] - ct1[0]).toBe(3600);
    fireEvent.click(screen.getByTestId('tvc-tf'));
    await flush();
    fireEvent.click(screen.getByTestId('tvc-tf-5m'));
    await flush();
    const ct5 = expectOneScale();
    expect(ct5[1] - ct5[0]).toBe(300);
    expect(ct5[0]).toBe(X0 + 300);
  });

  it('a drawing anchor is the hovered candle\'s own bar START when the engine names its time; the logical only without one', async () => {
    await mount();
    await pickTool('trend');
    h.state.logical = [2, 5];
    await click({ point: { x: 20, y: 60 }, time: X0 + 7 * 300 + 300 });         // candle 7's display (END) time
    await click({ point: { x: 50, y: 60 } });                                    // no time (the right gap) → the logical 5
    const d = storedDraws().MU.items[0];
    expect(d.a.t).toBe(X0 + 7 * 300 + ET);
    expect(d.b.t).toBe(X0 + 5 * 300 + ET);
  });
  it('NEGATIVE — a time the candles do not hold (e.g. a live-ticked bar) falls back to the logical', async () => {
    await mount();
    await pickTool('trend');
    h.state.logical = [3, 4];
    await click({ point: { x: 20, y: 60 }, time: X0 + 999 * 300 });
    await click({ point: { x: 50, y: 60 } });
    expect(storedDraws().MU.items[0].a.t).toBe(X0 + 3 * 300 + ET);
  });
});

/* ── 2026-12-07 (spec tvdefault rev 2 §3.6 / §4.2) ─────────────────────────────────────────────────────────────────── */

/** A payload whose closes all sit at `close` (o / h / l around it), so the last close is exactly `close`. */
function payAt(close: number, o: Parameters<typeof pay>[0] = {}): any {
  const P = pay(o);
  const n = P.bars.c.length;
  const c = Array(n).fill(close);
  return { ...P, bars: { ...P.bars, o: c, c, h: c.map((v: number) => v * 1.01), l: c.map((v: number) => v * 0.99) } };
}
const formats = () => candles().applyOptions.mock.calls.map((c: any) => c[0].priceFormat).filter(Boolean);
const providers = () => candles().applyOptions.mock.calls.map((c: any) => c[0].autoscaleInfoProvider).filter(Boolean);
const lastProvider = () => providers().at(-1) as (orig: () => any) => any;
const lv = (o: Partial<TvcLevel> = {}): TvcLevel =>
  ({ side: 'entry', price: 4.5, label: 'TRIGGER 4.50', color: '#22c55e', dashed: false, ctx: false, ...o });

describe('TvcChart — the start set [relayed] 12-07', () => {
  beforeEach(() => {
    window.localStorage.removeItem(TVC_IND_KEY);
    resetTvcStoreForTests();
  });

  it('no saved list → 9 / 21 / 50 EMA + VWAP on the price scale and volume on tvc-vol; ONE live GET + ONE history page at open', async () => {
    await mount();
    const price = lines().filter((s: any) => s.opts.priceScaleId === 'right');
    expect(price.map((s: any) => s.opts.color)).toEqual(TVC_IND_START.filter((i) => i.kind !== 'vol').map((i) => i.color));
    expect(price).toHaveLength(4);
    expect(hists().map((s: any) => s.opts.priceScaleId)).toEqual(['tvc-vol']);
    const urls = fetchMock.mock.calls.map((c) => String(c[0]));
    expect(urls.filter((u) => !u.includes('before='))).toHaveLength(1);
    expect(histUrls()).toHaveLength(1);                                    // the pinned cost of the new default
    expect(candles().setData.mock.calls.at(-1)[0]).toHaveLength(40);
  });

  const ema = (len: number, on = true) => ({ id: `e${len}`, kind: 'ema', on, color: '#123456', len });
  const VOL = { id: 'vol-1', kind: 'vol', on: true, color: '#22c55e' };
  const openWith = async (list: unknown[]) => {
    window.localStorage.setItem(TVC_IND_KEY, JSON.stringify(list));
    resetTvcStoreForTests();
    await mount();
  };
  it('2026-12-28: a saved list with an EMA on gains one 50 and still asks for ONE history page', async () => {
    await openWith([ema(9), VOL]);
    expect(lines()).toHaveLength(2);
    expect(histUrls()).toHaveLength(1);
  });
  it.each([
    ['no EMA', [VOL], 0], ['its EMAs all switched off', [ema(9, false), ema(21, false), VOL], 0],
  ] as [string, unknown[], number][])('NEGATIVE — 2026-12-28: a saved list with %s gains no 50 and asks for no history page', async (_name, list, n) => {
    await openWith(list);
    expect(lines()).toHaveLength(n);
    expect(histUrls()).toHaveLength(0);
  });

  it('NEGATIVE — a saved [] → no indicator series and no warm page', async () => {
    window.localStorage.setItem(TVC_IND_KEY, '[]');
    resetTvcStoreForTests();
    await mount();
    expect(lines()).toHaveLength(0);
    expect(hists()).toHaveLength(0);
    expect(histUrls()).toHaveLength(0);
  });
});

describe('TvcChart — price precision [C3] 12-07', () => {
  it('a last close of 0.4046 → priceFormat { type: price, ...ggrcPrecision(0.4046) } (3 decimals, minMove 0.001)', async () => {
    live = [{ json: payAt(0.4046) }];
    await mount();
    expect(formats().at(-1)).toEqual({ type: 'price', ...ggrcPrecision(0.4046) });
    expect(formats().at(-1)).toEqual({ type: 'price', precision: 3, minMove: 0.001 });
  });

  it('NEGATIVE — a last close of 5.00 → 2 decimals, minMove 0.01', async () => {
    live = [{ json: payAt(5) }];
    await mount();
    expect(formats().at(-1)).toEqual({ type: 'price', precision: 2, minMove: 0.01 });
    expect(formats().every((f: any) => f.precision === 2)).toBe(true);
  });

  it('NEGATIVE — a live tick or a re-render that keeps the precision → no second priceFormat call', async () => {
    live = [{ json: payAt(0.4046) }];
    const r = await mount();
    const n = formats().length;
    r.rerender(<TvcChart symbol="MU" visible tick={{ price: 0.41, epoch: LAST_T + 30 }} onHouse={r.onHouse} />);
    await flush();
    r.rerender(<TvcChart symbol="MU" visible big tick={{ price: 0.412, epoch: LAST_T + 40 }} onHouse={r.onHouse} />);
    await flush();
    expect(candles().update).toHaveBeenCalled();
    expect(formats()).toHaveLength(n);
  });

  it('a later read whose last close crosses $1 → exactly one more priceFormat call (2 decimals)', async () => {
    live = [{ json: payAt(0.4046) }, { json: payAt(1.25) }];
    await mount();
    const n = formats().length;
    expect(formats().at(-1).precision).toBe(3);
    await act(async () => { vi.advanceTimersByTime(60_000); });
    await flush();
    expect(candles().setData.mock.calls.at(-1)[0].at(-1).close).toBe(1.25);
    expect(formats()).toHaveLength(n + 1);
    expect(formats().at(-1)).toEqual({ type: 'price', precision: 2, minMove: 0.01 });
  });

  it('NEGATIVE — no bars → no priceFormat call with a precision other than 2', async () => {
    live = [{ json: { state: 'empty', symbol: 'MU', tf: '5m', text: 'No bars for MU yet.' } }];
    await mount();
    expect(formats().length).toBeGreaterThan(0);
    expect(formats().every((f: any) => f.precision === 2 && f.minMove === 0.01)).toBe(true);
  });
});

describe('TvcChart — the served entry / trigger and stop levels [relayed; C2] 12-07', () => {
  const ENTRY = lv();
  const STOP = lv({ side: 'stop', price: 3.4, label: 'STOP 3.40', color: '#ef4444', dashed: true });
  const BASE = () => ({ priceRange: { minValue: 3, maxValue: 4 } });

  it('the levels primitive holds the levels with priceBottom = tvcPaneLayout(…).price.bottom for this box', async () => {
    await mount({ levels: [ENTRY, STOP] });
    expect(lvlPrim()).toBeTruthy();
    expect(lvlPrim().data.levels).toEqual([ENTRY, STOP]);
    expect(lvlPrim().data.priceBottom).toBe(tvcPaneLayout(false, false, boxH).price.bottom);
  });

  it('a change of levels, or of the pane layout (an RSI added), calls setData again', async () => {
    const r = await mount({ levels: [ENTRY] });
    const spy = vi.spyOn(lvlPrim(), 'setData');
    r.rerender(<TvcChart symbol="MU" visible tick={null} onHouse={r.onHouse} levels={[ENTRY, STOP]} />);
    await flush();
    expect(spy).toHaveBeenCalledTimes(1);
    expect(lvlPrim().data.levels).toEqual([ENTRY, STOP]);
    r.rerender(<TvcChart symbol="MU" visible tick={null} onHouse={r.onHouse} levels={[ENTRY, STOP]} />);
    await flush();
    expect(spy).toHaveBeenCalledTimes(1);                                  // same levels, same layout → no call
    await addInd('rsi');
    expect(spy).toHaveBeenCalledTimes(2);
    const withRsi = tvcPaneLayout(true, false, boxH).price.bottom;
    expect(withRsi).not.toBe(tvcPaneLayout(false, false, boxH).price.bottom);
    expect(lvlPrim().data.priceBottom).toBe(withRsi);
  });

  it('the autoscaleInfoProvider answers tvcLevelAutoscale(base, levels): a level at 4.5 over 3–4 → maxValue 4.5, margins.above = BOX_H', async () => {
    await mount({ levels: [ENTRY] });
    const got = lastProvider()(BASE);
    expect(got).toEqual(tvcLevelAutoscale(BASE(), [ENTRY]));
    expect(got.priceRange.maxValue).toBe(4.5);
    expect(got.priceRange.minValue).toBe(3);
    expect(got.margins.above).toBe(BOX_H);
  });

  it('NEGATIVE — a ctx level → the base object back, untouched', async () => {
    await mount({ levels: [lv({ ctx: true })] });
    const base = BASE();
    expect(lastProvider()(() => base)).toBe(base);
    expect(base).toEqual(BASE());
  });

  it('NEGATIVE — a level at 9 (beyond one chart height) → the base object back', async () => {
    await mount({ levels: [lv({ price: 9, label: 'TRIGGER 9.00' })] });
    const base = BASE();
    expect(lastProvider()(() => base)).toBe(base);
    expect('margins' in base).toBe(false);
  });

  it('NEGATIVE — orig() null → null', async () => {
    await mount({ levels: [ENTRY] });
    expect(lastProvider()(() => null)).toBeNull();
  });

  it('NEGATIVE — no levels prop → the primitive holds [] and the provider returns the base object', async () => {
    await mount();
    expect(lvlPrim().data.levels).toEqual([]);
    const base = BASE();
    expect(lastProvider()(() => base)).toBe(base);
  });

  it('NEGATIVE — nothing sets autoScale: true (a price axis he dragged stays where he put it)', async () => {
    const r = await mount({ levels: [ENTRY, STOP], vprofile: VPB() });   // 12-07 tvvp: with a 📊 profile too
    r.rerender(<TvcChart symbol="MU" visible tick={null} onHouse={r.onHouse} levels={[STOP]} />);
    await flush();
    await addInd('rsi');
    const calls = [
      ...chart().applyOptions.mock.calls,
      ...chart().series.flatMap((x: any) => [...x.applyOptions.mock.calls, ...x.ps.applyOptions.mock.calls]),
    ].map((c: any) => JSON.stringify(c[0]));
    expect(calls.length).toBeGreaterThan(0);
    for (const c of calls) expect(c).not.toMatch(/"autoScale":true/);
    expect(chart().opts.rightPriceScale?.autoScale).not.toBe(true);
  });
});

describe('TvcChart — the message box House button 12-07', () => {
  it('a failed read → the text, ↻ retry and "House chart"; a click calls onHouse once', async () => {
    live = [{ json: { state: 'error', symbol: 'MU', tf: '5m', text: 'The bars for MU could not be read — the price feed did not answer.' } }];
    const r = await mount();
    const box = screen.getByTestId('tvc-msg');
    expect(box.textContent).toContain('could not be read');
    expect(within(box).getByTestId('tvc-retry')).toBeTruthy();
    const b = within(box).getByTestId('tvc-msg-house');
    expect(b.textContent).toBe(TVC_WORDS.houseCard);
    expect(b.textContent).toBe('House chart');
    expect(b.getAttribute('title')).toBe(TVC_WORDS.houseCardTitle);
    fireEvent.click(b);
    expect(r.onHouse).toHaveBeenCalledTimes(1);
  });

  it('a no-bars text (cannot retry) → "House chart" without ↻', async () => {
    live = [{ json: { state: 'empty', symbol: 'MU', tf: '5m', text: 'No bars for MU yet.' } }];
    await mount();
    expect(screen.getByTestId('tvc-msg').textContent).toContain('No bars for MU yet.');
    expect(screen.getByTestId('tvc-msg-house')).toBeTruthy();
    expect(screen.queryByTestId('tvc-retry')).toBeNull();
  });

  it('NEGATIVE — while loading: the loading words, no "House chart"', async () => {
    render(<TvcChart symbol="MU" visible tick={null} onHouse={() => {}} />);
    expect(screen.getByTestId('tvc-msg').textContent).toContain(TVC_WORDS.loading);
    expect(screen.queryByTestId('tvc-msg-house')).toBeNull();
    await flush();
  });

  it('NEGATIVE — bars drawn → no message box at all', async () => {
    await mount();
    expect(screen.getByTestId('tvc-readout')).toBeTruthy();
    expect(screen.queryByTestId('tvc-msg')).toBeNull();
    expect(screen.queryByTestId('tvc-msg-house')).toBeNull();
  });

  it('NEGATIVE — no tvc-house and no tvc-all anywhere in the chart (loaded, failed, menus open)', async () => {
    await mount();
    for (const id of ['tvc-tf', 'tvc-ind', 'tvc-draw']) {
      fireEvent.click(screen.getByTestId(id));
      await flush();
      expect(document.querySelector('[data-testid="tvc-house"], [data-testid="tvc-all"]')).toBeNull();
      fireEvent.click(screen.getByTestId(id));
      await flush();
    }
    live = [{ json: { state: 'error', symbol: 'MU', tf: '5m', text: 'x' } }];
    resetTvcBarsCacheForTests();
    render(<TvcChart symbol="JEM" visible tick={null} onHouse={() => {}} />);
    await flush();
    expect(document.querySelector('[data-testid="tvc-house"], [data-testid="tvc-all"]')).toBeNull();
  });
});

/* ⇄📊 2026-12-07 (spec tvvp §3.4, WP-B) — Ajay: "Also anyway to see volume profile from our Trading view chart?"
 * The served profile is drawn by TvcVProfilePrimitive (attached after the sessions primitive) and stretches the scale
 * FIRST, then the levels rule. NEGATIVES: no profile / an all-zero one → the SAME base object; the same object re-rendered
 * → no second setData; nothing sets autoScale. */
function VPB(o: Record<string, unknown> = {}): GgwVProfile {
  return parseGgwVProfile({
    rows: [[2.5, 3, 100, 50], [3, 3.5, 300, 400], [3.5, 4, 200, 100], [4, 4.5, 50, 25]], poc_i: 1, val_i: 1, vah_i: 2,
    poc: 3.25, val: 3, vah: 4, lo: 2.5, hi: 4.5, buy: 650, sell: 575, bars: 40, from_et: '2026-12-04 09:30',
    to_et: '2026-12-07 20:00', prev_session: '2026-12-04', prev_missing: false, px_dp: 2, method: 'bar_direction_1m',
    title: 'T', row_text: null, poc_text: null, off_text: null, ...o,
  })!;
}
const vpPrim = (): TvcVProfilePrimitive => candles().prims.find((p: any) => p instanceof TvcVProfilePrimitive);

describe('TvcChart — 📊 volume profile 12-07', () => {
  const BASE = () => ({ priceRange: { minValue: 3, maxValue: 4 } });

  it('a TvcVProfilePrimitive is attached to the candles AFTER the sessions primitive, holding { vprofile, priceBottom }', async () => {
    const vp = VPB();
    await mount({ vprofile: vp });
    const prims = candles().prims;
    const iv = prims.findIndex((p: any) => p instanceof TvcVProfilePrimitive);
    const is = prims.findIndex((p: any) => p instanceof TvcSessionsPrimitive);
    const il = prims.findIndex((p: any) => p instanceof TvcLevelsPrimitive);
    expect(iv).toBeGreaterThan(is);
    expect(iv).toBeGreaterThan(il);
    expect(prims.filter((p: any) => p instanceof TvcVProfilePrimitive)).toHaveLength(1);
    expect(vpPrim().data.vprofile).toBe(vp);
    expect(vpPrim().data.priceBottom).toBe(tvcPaneLayout(false, false, boxH).price.bottom);
  });

  it('stretch to fit: a profile 2.5–4.5 over base 3–4 → { minValue: 2.5, maxValue: 4.5 }', async () => {
    await mount({ vprofile: VPB() });
    const got = lastProvider()(BASE);
    expect(got.priceRange).toEqual({ minValue: 2.5, maxValue: 4.5 });
    expect('margins' in got).toBe(false);
  });

  it('with a level too it equals tvcLevelAutoscale(tvcVpAutoscale(base, range), levels) — the profile FIRST', async () => {
    const vp = VPB();
    const L = lv({ price: 6, label: 'TRIGGER 6.00' });      // within one stretched height (2) of 4.5, not of 3–4
    await mount({ vprofile: vp, levels: [L] });
    const got = lastProvider()(BASE);
    expect(got).toEqual(tvcLevelAutoscale(tvcVpAutoscale(BASE(), tvcVpRange(vp)), [L]));
    expect(got.priceRange.maxValue).toBe(6);
    expect(got.priceRange.minValue).toBe(2.5);
    expect(got.margins.above).toBe(BOX_H);
  });

  it('NEGATIVE — vprofile undefined / null → the primitive holds null and the provider returns the SAME base object', async () => {
    const r = await mount();
    expect(vpPrim().data.vprofile).toBeNull();
    const base = BASE();
    expect(lastProvider()(() => base)).toBe(base);
    r.unmount();
    await mount({ vprofile: null });
    expect(vpPrim().data.vprofile).toBeNull();
    const b2 = BASE();
    expect(lastProvider()(() => b2)).toBe(b2);
  });

  it('NEGATIVE — an all-zero-volume block → the provider returns base (nothing to stretch to)', async () => {
    const zero = VPB({ rows: [[2.5, 3, 0, 0], [3, 3.5, 0, 0], [3.5, 4, 0, 0], [4, 4.5, 0, 0]], buy: 0, sell: 0 });
    await mount({ vprofile: zero });
    const base = BASE();
    expect(lastProvider()(() => base)).toBe(base);
  });

  it('NEGATIVE — orig() null → null with a profile', async () => {
    await mount({ vprofile: VPB() });
    expect(lastProvider()(() => null)).toBeNull();
  });

  it('NEGATIVE — the same object re-rendered → no second setData; a new object → exactly one; 📊 off (null) → one more, and the scale is today\'s', async () => {
    const vp = VPB();
    const r = await mount({ vprofile: vp });
    const spy = vi.spyOn(vpPrim(), 'setData');
    r.rerender(<TvcChart symbol="MU" visible tick={null} onHouse={r.onHouse} vprofile={vp} />);
    await flush();
    r.rerender(<TvcChart symbol="MU" visible big tick={null} onHouse={r.onHouse} vprofile={vp} />);
    await flush();
    expect(spy).toHaveBeenCalledTimes(0);
    const vp2 = VPB();
    r.rerender(<TvcChart symbol="MU" visible big tick={null} onHouse={r.onHouse} vprofile={vp2} />);
    await flush();
    expect(spy).toHaveBeenCalledTimes(1);
    expect(vpPrim().data.vprofile).toBe(vp2);
    r.rerender(<TvcChart symbol="MU" visible big tick={null} onHouse={r.onHouse} vprofile={null} />);
    await flush();
    expect(spy).toHaveBeenCalledTimes(2);
    expect(vpPrim().data.vprofile).toBeNull();
    const base = BASE();
    expect(lastProvider()(() => base)).toBe(base);
  });

  it('NEGATIVE — a new object with the SAME range → the provider is not re-applied (keyed on the range)', async () => {
    const r = await mount({ vprofile: VPB() });
    const n = providers().length;
    r.rerender(<TvcChart symbol="MU" visible tick={null} onHouse={r.onHouse} vprofile={VPB()} />);
    await flush();
    expect(providers()).toHaveLength(n);
  });

  it('NEGATIVE — the chart file never re-bins: no PROFILE_BUCKETS / VALUE_AREA_PCT / ggwVpGeom in TvcChart.tsx', async () => {
    const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const fs: any = mod?.default || mod;
    const src: string = fs.readFileSync(`${(globalThis as any).process?.cwd?.() || '.'}/src/components/TvcChart.tsx`, 'utf8');
    expect(src).not.toMatch(/PROFILE_BUCKETS|VALUE_AREA_PCT|ggwVpGeom|from '\.\.\/lib\/ggwVProfile'/);
    expect(src).not.toMatch(/bounc/i);
  });
});

/* 📊 2026-12-10 (spec tvvp2 rev 2 §3.2 / §4 WP-A) — Ajay: "also can you add back volume profile to watch list please"
 * While a profile is drawn the right gap is the lib's tvcVpPassGap (the block's width), the time scale locks its bars
 * through a resize, and a first view set with the room is held until the engine's next frame (the frame clock is a
 * manual queue here — timers are faked). NEGATIVES: no profile / a zero-volume block → 12, lock off, no frame asked;
 * onRange never ends the wait; unmount cancels it; no frame clock → the live gap; an equal new profile object → nothing. */
describe('TvcChart — 📊 room for the profile 12-10', () => {
  let rafQ = new Map<number, FrameRequestCallback>();
  let rafSeq = 0;
  const raf = vi.fn((cb: FrameRequestCallback) => { rafSeq += 1; rafQ.set(rafSeq, cb); return rafSeq; });
  const caf = vi.fn((id: number) => { rafQ.delete(id); });
  const runFrames = async () => {
    await act(async () => {
      const cbs = Array.from(rafQ.values());
      rafQ.clear();
      for (const cb of cbs) cb(0);
    });
    await flush();
  };
  const tsOpts = () => chart().applyOptions.mock.calls.map((c: any) => c[0].timeScale).filter(Boolean);
  const ranges = () => chart().ts.setVisibleLogicalRange.mock.calls.map((c: any) => c[0]);
  const nextRead = async () => { await act(async () => { vi.advanceTimersByTime(60_000); }); await flush(); };
  const FIRST30 = tvcVpFirstGap(12, true, tvcInitialRange(30, 30, 0));
  const ZERO = () => VPB({ rows: [[2.5, 3, 0, 0], [3, 3.5, 0, 0], [3.5, 4, 0, 0], [4, 4.5, 0, 0]], buy: 0, sell: 0 });
  const rr = (r: any, vprofile: GgwVProfile | null, big = false) =>
    r.rerender(<TvcChart symbol="MU" visible big={big} tick={null} onHouse={r.onHouse} vprofile={vprofile} />);

  beforeEach(() => {
    rafQ = new Map();
    rafSeq = 0;
    raf.mockClear();
    caf.mockClear();
    vi.stubGlobal('requestAnimationFrame', raf);
    vi.stubGlobal('cancelAnimationFrame', caf);
  });

  it('a profile on 30 bars: rightOffset 14 (== tvcVpFirstGap), the resize lock on, the first view with 14, ONE frame asked', async () => {
    expect(FIRST30).toBe(14);
    await mount({ vprofile: VPB() });
    expect(tsOpts().at(-1)).toMatchObject({ rightOffset: 14, lockVisibleTimeRangeOnResize: true, shiftVisibleRangeOnNewBar: true });
    expect(ranges()).toEqual([tvcInitialRange(30, 30, 14)]);
    expect(raf).toHaveBeenCalledTimes(1);
  });

  it('[C2] a second list BEFORE the frame keeps 14 with no new range call and no second frame; after the frame the live gap (30 of {0, 99})', async () => {
    live = [{ json: pay() }, { json: pay({ n: 31 }) }, { json: pay({ n: 32 }) }];
    await mount({ vprofile: VPB() });
    const nR = ranges().length;
    const nO = tsOpts().length;
    await nextRead();
    expect(candles().setData.mock.calls.at(-1)[0]).toHaveLength(31);
    expect(tsOpts().length).toBeGreaterThan(nO);
    expect(tsOpts().at(-1)).toMatchObject({ rightOffset: 14, lockVisibleTimeRangeOnResize: true });
    expect(ranges()).toHaveLength(nR);
    expect(raf).toHaveBeenCalledTimes(1);
    await runFrames();
    chart().ts.getVisibleLogicalRange.mockReturnValue({ from: 0, to: 99 });
    await nextRead();
    expect(candles().setData.mock.calls.at(-1)[0]).toHaveLength(32);
    expect(tsOpts().at(-1)).toMatchObject({ rightOffset: tvcVpLiveGap(12, true, { from: 0, to: 99 }), lockVisibleTimeRangeOnResize: true });
    expect(tsOpts().at(-1).rightOffset).toBe(30);
    expect(ranges()).toHaveLength(nR);
  });

  it('[C2] NEGATIVE — onRange during the wait does NOT end it (the next list still sends 14)', async () => {
    live = [{ json: pay() }, { json: pay({ n: 31 }) }];
    await mount({ vprofile: VPB() });
    chart().ts.getVisibleLogicalRange.mockReturnValue({ from: 107, to: 231 });   // the stale read (live gap 38)
    await act(async () => { chart().ts.rangeFn({ from: 0, to: 20 }); chart().ts.rangeFn({ from: 1, to: 31 }); });
    await flush();
    await nextRead();
    expect(tsOpts().at(-1).rightOffset).toBe(14);
    expect(caf).not.toHaveBeenCalled();
  });

  it('[C2] NEGATIVE — unmount during the wait cancels that frame; the stale callback throws nothing', async () => {
    const r = await mount({ vprofile: VPB() });
    const id = raf.mock.results[0].value;
    const cb = raf.mock.calls[0][0] as FrameRequestCallback;
    r.unmount();
    expect(caf).toHaveBeenCalledWith(id);
    expect(() => cb(0)).not.toThrow();
  });

  it('[C2] NEGATIVE — no frame clock: mounts, the first view is set, the second list sends the live gap; nothing throws', async () => {
    vi.stubGlobal('requestAnimationFrame', undefined);
    live = [{ json: pay() }, { json: pay({ n: 31 }) }];
    await mount({ vprofile: VPB() });
    expect(ranges()).toEqual([tvcInitialRange(30, 30, 14)]);
    chart().ts.getVisibleLogicalRange.mockReturnValue({ from: 0, to: 99 });
    await nextRead();
    expect(tsOpts().at(-1).rightOffset).toBe(30);
    expect(caf).not.toHaveBeenCalled();
  });

  it('[C1] NEGATIVE — no profile: every time-scale call has rightOffset 12 and the lock off; tvcInitialRange(n, n, 12); NO frame asked', async () => {
    live = [{ json: pay() }, { json: pay({ n: 31 }) }];
    await mount();
    await nextRead();
    const all = tsOpts();
    expect(all.length).toBeGreaterThanOrEqual(2);
    for (const o of all) expect(o).toMatchObject({ rightOffset: 12, lockVisibleTimeRangeOnResize: false });
    expect(ranges()).toEqual([tvcInitialRange(30, 30, 12)]);
    expect(raf).not.toHaveBeenCalled();
  });

  it('[C1] 📊 unticked: the first view again with 12, the lock off, the open wait cancelled, the primitive holds null', async () => {
    const r = await mount({ vprofile: VPB() });
    const id = raf.mock.results[0].value;
    const nR = ranges().length;
    rr(r, null);
    await flush();
    expect(ranges().slice(nR)).toEqual([tvcInitialRange(30, 30, 12)]);
    expect(tsOpts().at(-1)).toMatchObject({ rightOffset: 12, lockVisibleTimeRangeOnResize: false });
    expect(caf).toHaveBeenCalledWith(id);
    expect(raf).toHaveBeenCalledTimes(1);
    expect(vpPrim().data.vprofile).toBeNull();
  });

  it('📊 ticked (null → profile): the first view with the room, exactly one range call, one frame', async () => {
    const r = await mount({ vprofile: null });
    const nR = ranges().length;
    expect(raf).not.toHaveBeenCalled();
    rr(r, VPB());
    await flush();
    expect(ranges().slice(nR)).toEqual([tvcInitialRange(30, 30, 14)]);
    expect(tsOpts().at(-1)).toMatchObject({ rightOffset: 14, lockVisibleTimeRangeOnResize: true });
    expect(raf).toHaveBeenCalledTimes(1);
  });

  it('[C6d] profile → null → profile: exactly two more range calls (12, then the room); one more render with the same profile → none', async () => {
    const vp = VPB();
    const r = await mount({ vprofile: vp });
    await runFrames();
    const nR = ranges().length;
    rr(r, null);
    await flush();
    rr(r, vp);
    await flush();
    expect(ranges().slice(nR)).toEqual([tvcInitialRange(30, 30, 12), tvcInitialRange(30, 30, 14)]);
    rr(r, vp, true);
    await flush();
    expect(ranges()).toHaveLength(nR + 2);
  });

  it('a frame switch with a profile → the new frame\'s first view with the room; a prepend → tvcKeepRange, unchanged', async () => {
    const D0 = Date.UTC(2026, 5, 1) / 1000;
    const x = Array.from({ length: 126 }, (_, k) => D0 + k * 86400);
    const c = x.map((_, k) => 50 + k * 0.1);
    const day = { ...pay(), tf: '1D', bar_sec: 86400, view_bars: 126, tick_until: null,
      bars: { t: x, x, o: c, h: c.map((v) => v + 1), l: c.map((v) => v - 1), c, v: c.map(() => 1000), s: c.map(() => null) } };
    (globalThis as any).fetch = vi.fn((url: string) => {
      const j = url.includes('before=') ? pay({ from: -10, n: 11, refresh: 0 }) : url.includes('tf=1D') ? day : pay();
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(j) } as Response);
    });
    await mount({ vprofile: VPB() });
    await runFrames();
    fireEvent.pointerDown(canvas());
    const nR = ranges().length;
    await act(async () => { chart().ts.rangeFn({ from: 0, to: 20 }); });
    await flush();
    expect(candles().setData.mock.calls.at(-1)[0]).toHaveLength(40);
    expect(ranges().slice(nR)).toEqual([tvcKeepRange({ from: 10, to: 30 }, 10)]);
    expect(raf).toHaveBeenCalledTimes(1);
    const nR2 = ranges().length;
    fireEvent.click(screen.getByTestId('tvc-tf'));
    await flush();
    fireEvent.click(screen.getByTestId('tvc-tf-1D'));
    await flush();
    const g = tvcVpFirstGap(12, true, tvcInitialRange(126, 126, 0));
    expect(g).toBe(55);
    expect(ranges().slice(nR2)).toEqual([tvcInitialRange(126, 126, g)]);
    expect(tsOpts().at(-1)).toMatchObject({ rightOffset: g, lockVisibleTimeRangeOnResize: true });
    expect(raf).toHaveBeenCalledTimes(2);
  });

  it('NEGATIVE — a zero-volume block (no stretch range): rightOffset 12, the lock off, no frame asked', async () => {
    await mount({ vprofile: ZERO() });
    expect(tsOpts().at(-1)).toMatchObject({ rightOffset: 12, lockVisibleTimeRangeOnResize: false });
    expect(ranges()).toEqual([tvcInitialRange(30, 30, 12)]);
    expect(raf).not.toHaveBeenCalled();
  });

  it('NEGATIVE — a board re-render with a NEW equal profile object: no range call, no new frame (keyed on the boolean)', async () => {
    const r = await mount({ vprofile: VPB() });
    const nR = ranges().length;
    const nO = tsOpts().length;
    rr(r, VPB());
    await flush();
    expect(ranges()).toHaveLength(nR);
    expect(tsOpts()).toHaveLength(nO);
    expect(raf).toHaveBeenCalledTimes(1);
  });

  it('[C6a] an empty first answer, then bars, WITH a profile → the first view set once, with the room', async () => {
    live = [{ json: pay({ n: 0 }) }, { json: pay() }];
    await mount({ vprofile: VPB() });
    expect(ranges()).toEqual([]);
    await nextRead();
    expect(candles().setData.mock.calls.at(-1)[0]).toHaveLength(30);
    expect(ranges()).toEqual([tvcInitialRange(30, 30, 14)]);
    expect(tsOpts().at(-1)).toMatchObject({ rightOffset: 14, lockVisibleTimeRangeOnResize: true });
  });

  it('[C6a] NEGATIVE — the same WITHOUT a profile → no range call (today)', async () => {
    live = [{ json: pay({ n: 0 }) }, { json: pay() }];
    await mount();
    await nextRead();
    expect(candles().setData.mock.calls.at(-1)[0]).toHaveLength(30);
    expect(ranges()).toEqual([]);
    expect(raf).not.toHaveBeenCalled();
  });

  it('[C6a] NEGATIVE — empty answer with a profile, 📊 unticked while empty, then bars → no range call (the no-profile path)', async () => {
    live = [{ json: pay({ n: 0 }) }, { json: pay() }];
    const r = await mount({ vprofile: VPB() });
    rr(r, null);
    await flush();
    await nextRead();
    expect(candles().setData.mock.calls.at(-1)[0]).toHaveLength(30);
    expect(ranges()).toEqual([]);
    expect(tsOpts().at(-1)).toMatchObject({ rightOffset: 12, lockVisibleTimeRangeOnResize: false });
    expect(raf).not.toHaveBeenCalled();
  });

  it('the primitive still holds the same profile object; the stretch provider is unchanged', async () => {
    const vp = VPB();
    await mount({ vprofile: vp });
    expect(vpPrim().data.vprofile).toBe(vp);
    expect(lastProvider()(() => ({ priceRange: { minValue: 3, maxValue: 4 } })).priceRange).toEqual({ minValue: 2.5, maxValue: 4.5 });
  });

  it('NEGATIVE source pin: TvcChart.tsx reads TVC_VP_ROOM &&, calls tvcVpPassGap(, imports nothing from lib/ggwVProfile', async () => {
    const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const fs: any = mod?.default || mod;
    const src: string = fs.readFileSync(`${(globalThis as any).process?.cwd?.() || '.'}/src/components/TvcChart.tsx`, 'utf8');
    expect(src).toContain('TVC_VP_ROOM &&');
    expect(src).toContain('tvcVpPassGap(');
    expect(src).toContain('lockVisibleTimeRangeOnResize: vpRoom');
    expect(src).not.toMatch(/from '\.\.\/lib\/ggwVProfile'/);
    expect(src).not.toMatch(/0\.3\b/);
  });
});
