/* ⇄ TvcChart — the TV-style chart (2026-12-06, spec tvchart rev 2 §3.5 / §4 WP fe-chart).
 * Ajay 2026-12-06: "Give me a toggle for traderview.. I will add the indicators manually. but I want you to hook up our
 * massive data in to trader view."
 *
 * lightweight-charts is mocked (jsdom has no canvas — the GgRunChart.test.tsx way) with spies on the chart, its series,
 * its time scale and the primitives handed to the candles. The store is the real one (localStorage). */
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
        priceScale: () => ({ applyOptions: vi.fn() }),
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
import { resetTvcBarsCacheForTests } from '../hooks/useTvcBars';
import { resetTvcStoreForTests, TVC_DRAW_KEY, TVC_IND_KEY, TVC_TF_KEY } from '../lib/tvcStore';
import { TVC_SUB_MIN_BOX_PX } from '../lib/tvcIndicators';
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
const chart = () => h.charts[h.charts.length - 1];
const candles = () => chart().series.find((s: any) => s.kind === 'candle');
const lines = () => chart().series.filter((s: any) => s.kind === 'line');
const hists = () => chart().series.filter((s: any) => s.kind === 'hist');
const drawPrim = (): TvcDrawingsPrimitive => candles().prims.find((p: any) => p instanceof TvcDrawingsPrimitive);
const sessPrim = (): TvcSessionsPrimitive => candles().prims.find((p: any) => p instanceof TvcSessionsPrimitive);
const canvas = () => screen.getByTestId('tvc-canvas-MU');

async function mount(props: Partial<{ big: boolean; visible: boolean; tick: TvcTick | null }> = {}) {
  const onHouse = vi.fn();
  const r = render(<TvcChart symbol="MU" visible={props.visible ?? true} big={props.big} tick={props.tick ?? null} onHouse={onHouse} />);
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

  it('volume (the starting indicator) is a histogram on tvc-vol', async () => {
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
  it('the range callback fired by the FIRST draw asks nothing; after a pointerdown it asks ONCE and keeps the range', async () => {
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
  const files = ['TvcChart.tsx', 'TvcToolbar.tsx', 'tvcSessionsPrimitive.ts', 'tvcDrawingsPrimitive.ts', '../hooks/useTvcBars.ts', '../styles/tvc.css'];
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
