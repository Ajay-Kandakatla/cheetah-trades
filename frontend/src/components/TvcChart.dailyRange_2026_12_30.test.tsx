/* ATR9 / ADR9 on the TV-style chart: the readout and the `ƒ Indicators` entry (2026-12-30, spec atr9-adr9 §3.6). The real
 * TvcChart, toolbar and stores over a mocked engine (jsdom has no canvas). Synthetic bars only. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('lightweight-charts', () => {
  const ts = {
    setVisibleLogicalRange: () => {}, getVisibleLogicalRange: () => ({ from: 0, to: 30 }), fitContent: () => {},
    logicalToCoordinate: () => 0, timeToCoordinate: () => null, coordinateToLogical: () => 0,
    subscribeVisibleLogicalRangeChange: () => {}, unsubscribeVisibleLogicalRangeChange: () => {},
  };
  const series = () => ({
    setData: () => {}, update: () => {}, applyOptions: () => {}, attachPrimitive: () => {}, priceScale: () => ({ applyOptions: () => {} }),
    createPriceLine: () => ({}), removePriceLine: () => {}, coordinateToPrice: () => 1, priceToCoordinate: () => 1,
    barsInLogicalRange: () => ({ barsBefore: 5, barsAfter: 0 }), priceFormatter: () => ({ format: (p: number) => p.toFixed(2) }),
  });
  return {
    ColorType: { Solid: 'solid' }, CrosshairMode: { Normal: 0 },
    createChart: () => ({
      timeScale: () => ts, removeSeries: () => {}, applyOptions: () => {}, remove: () => {},
      subscribeCrosshairMove: () => {}, unsubscribeCrosshairMove: () => {}, subscribeClick: () => {}, unsubscribeClick: () => {},
      addCandlestickSeries: series, addLineSeries: series, addHistogramSeries: series,
    }),
  };
});

import { DR_DOWN, drOk, drText } from '../test/drFace';
import golden from '../test/fixtures/daily_range.json';
import TvcChart from './TvcChart';
import TvcToolbar from './TvcToolbar';
import { DailyRangeScope } from './DailyRange';
import { DAILY_RANGE_KEY, dailyRangeStore } from '../hooks/useDailyRange';
import { resetTvcBarsCacheForTests } from '../hooks/useTvcBars';
import { parseDailyRange, type DailyRange } from '../lib/dailyRange';
import { parseFrame } from '../lib/gajjalaWatch';
import { DR_STRIP_PX } from '../lib/dailyRange';
import { TVC_IND_START, TVC_SUB_MIN_BOX_PX, tvcNewInd } from '../lib/tvcIndicators';
import { TVC_IND_KEY, TVC_TF_KEY, resetTvcStoreForTests } from '../lib/tvcStore';

const G = golden as unknown as Record<string, unknown>;
const OK = parseDailyRange(G.ok)!;
/** One 5-minute bar of 2026-12-17: high 13.10, low 12.60. */
const FRAMES = [parseFrame({ tf: '5m', label: '5-min', tile: { bars: [{ t: '2026-12-17 09:35', o: 12.9, h: 13.1, l: 12.6, c: 12.9, v: 1 }] } }, 'MU')!];

/** The chart's own payload is another day and another size: 30 one-minute bars, far from the served averages. */
const X0 = Date.UTC(2026, 11, 4, 14, 30) / 1000;
const x = Array.from({ length: 30 }, (_, k) => X0 + k * 60);
const c = x.map((_, k) => 10 + k);
const payload = (tf: string) => ({
  state: 'ok', symbol: 'MU', tf, bar_sec: 60, frames: [{ key: '1m', label: '1m' }, { key: '5m', label: '5m' }, { key: '15m', label: '15m' }],
  bars: { t: x.map((v) => v - 18000), x, o: c, h: c.map((v) => v + 3), l: c.map((v) => v - 3), c, v: c.map(() => 100), s: c.map(() => null) },
  has_more: false, forming: true, view_bars: 30, right_gap_bars: 12, roll_hour: 20, tick_until: null,
  session_words: { on: 'overnight', pre: 'pre-market', ah: 'after-hours' }, splits: [], basis: '', notes: [], as_of_et: '10:00:00', refresh_sec: 0,
  source: 's', text: null,
});
const fetchMock = vi.fn((u: string) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(payload(/tf=(\w+)/.exec(u)?.[1] ?? '5m')) } as Response));
let kept: Map<string, string>;
const settle = () => act(async () => { for (let i = 0; i < 20; i += 1) await Promise.resolve(); });

beforeEach(() => {
  kept = new Map();
  vi.stubGlobal('localStorage', {
    getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, String(v)); },
    removeItem: (k: string) => { kept.delete(k); }, clear: () => kept.clear(), key: () => null, length: 0,
  });
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} });
  Object.defineProperty(HTMLElement.prototype, 'clientHeight', { configurable: true, get: () => 400 });
  Object.defineProperty(HTMLElement.prototype, 'clientWidth', { configurable: true, get: () => 600 });
  fetchMock.mockClear();
  resetTvcStoreForTests();
  resetTvcBarsCacheForTests();
  dailyRangeStore.resetForTests();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const chart = (block: DailyRange | null | undefined) => (
  <DailyRangeScope block={block} frames={FRAMES}><TvcChart symbol="MU" visible tick={null} onHouse={() => {}} /></DailyRangeScope>);
const mount = async (block?: DailyRange | null) => { const r = render(chart(block)); await settle(); return r; };
const TEXT = drOk('to 09:35 ET');

describe('TvcChart readout', () => {
  it('the last line of the readout; the lines above it are the ones of before', async () => {
    await mount();
    const before = screen.getByTestId('tvc-readout').innerHTML;
    expect(before).not.toContain('ATR9');
    cleanup();
    resetTvcBarsCacheForTests();
    await mount(OK);
    const el = screen.getByTestId('daily-range-readout');
    expect(screen.getByTestId('tvc-readout').lastElementChild).toBe(el);
    expect(drText(el)).toBe(TEXT);
    el.remove();
    expect(screen.getByTestId('tvc-readout').innerHTML).toBe(before);
  });

  it('NEGATIVE: 1, 5 and 15 minutes print the same daily values, from the served block, whatever the chart draws', async () => {
    await mount(OK);
    for (const tf of ['1m', '15m', '5m']) {
      fireEvent.click(screen.getByTestId('tvc-tf'));
      fireEvent.click(screen.getByTestId(`tvc-tf-${tf}`));
      await settle();
      expect(drText(screen.getByTestId('daily-range-readout')), tf).toBe(TEXT);
    }
  });

  it('unavailable is amber words, never a 0', async () => {
    await mount(parseDailyRange(G.store_down));
    const el = screen.getByTestId('daily-range-readout');
    expect(drText(el)).toBe(DR_DOWN);
    expect(el.querySelector('.dr-part')!.className).toContain('dr-warn');
  });

  it('one request with a block, the same as without one', async () => {
    await mount();
    const n = fetchMock.mock.calls.length;
    cleanup(); resetTvcBarsCacheForTests(); fetchMock.mockClear();
    await mount(OK);
    expect(fetchMock.mock.calls.length).toBe(n);
  });
});

describe('the strip never costs a chart its RSI or MACD row', () => {
  /** A stage of `h` px laid out as dailyRange.css does: the strip off the canvas, nothing off it on a data-dr-over chart. */
  const at = async (h: number, block: DailyRange | null) => {
    let ring: (() => void)[] = [];
    vi.stubGlobal('ResizeObserver', class { constructor(f: () => void) { ring.push(f); } observe() {} unobserve() {} disconnect() {} });
    Object.defineProperty(HTMLElement.prototype, 'clientHeight', { configurable: true, get(this: HTMLElement) {
      if (!this.classList.contains('tvc-canvas')) return h;
      const strip = document.querySelector('.dr-readout') && !this.closest('.tvc-chart')!.hasAttribute('data-dr-over');
      return h - (strip ? DR_STRIP_PX : 0);
    } });
    const rsi = tvcNewInd('rsi', TVC_IND_START)!;
    kept.set(TVC_IND_KEY, JSON.stringify([...TVC_IND_START, rsi, tvcNewInd('macd', [...TVC_IND_START, rsi])]));
    resetTvcStoreForTests(); resetTvcBarsCacheForTests();
    await mount(block);
    act(() => { for (const f of ring) f(); });
    await settle();
    const root = screen.getByTestId('tvc-chart-MU');
    const got = { box: screen.getByTestId('tvc-canvas-MU').clientHeight, lost: screen.getByTestId('tvc-ind').textContent!.includes('•'),
      over: root.hasAttribute('data-dr-over'), style: root.getAttribute('style') };
    ring = []; cleanup();
    return got;
  };

  it('the same rows with the values as without them, at every height around the limit', async () => {
    for (let h = TVC_SUB_MIN_BOX_PX - 3; h <= TVC_SUB_MIN_BOX_PX + DR_STRIP_PX + 3; h += 1) {
      const off = await at(h, null);
      const on = await at(h, OK);
      expect(on.lost, `${h}`).toBe(off.lost);
      expect(off.over || !!off.style, `${h}`).toBe(false);
      if (on.over) expect(on.box, `${h}`).toBe(off.box);
      expect(on.over, `${h}`).toBe(h >= TVC_SUB_MIN_BOX_PX && h <= TVC_SUB_MIN_BOX_PX + DR_STRIP_PX);
    }
  });

  it('switched off, the mark and the room it took on the toolbar are gone', async () => {
    Object.defineProperty(HTMLElement.prototype, 'clientHeight', { configurable: true, get: () => TVC_SUB_MIN_BOX_PX });
    await mount(OK);
    const root = screen.getByTestId('tvc-chart-MU');
    expect(root.hasAttribute('data-dr-over')).toBe(true);
    act(() => dailyRangeStore.toggle());
    expect(root.hasAttribute('data-dr-over')).toBe(false);
    expect(root.getAttribute('style')).toBeNull();
  });
});

describe('ƒ Indicators', () => {
  it('its last row, by keyboard too; his saved indicators and frame are not touched', async () => {
    await mount(OK);
    kept.set(TVC_TF_KEY, '"5m"');
    const before = [...kept];
    fireEvent.click(screen.getByTestId('tvc-ind'));
    const box = screen.getByTestId('tvc-daily-range') as HTMLInputElement;
    expect(screen.getByTestId('tvc-menu-ind').lastElementChild).toBe(box.closest('label'));
    expect(box.closest('label')!.textContent).toBe('ATR9 / ADR9 (daily, 9 sessions)');
    expect(box.tabIndex).toBe(0);
    box.focus();
    expect(document.activeElement).toBe(box);
    fireEvent.keyDown(box, { key: ' ' });
    fireEvent.click(box);   // what a browser does on Space
    expect(screen.queryByTestId('daily-range-readout')).toBeNull();
    expect(screen.getByTestId('tvc-readout')).toBeTruthy();
    expect([...kept].filter(([k]) => k !== DAILY_RANGE_KEY)).toEqual(before);
    expect(kept.get(TVC_IND_KEY) ?? '').not.toMatch(/atr|adr/i);
    fireEvent.click(box);
    expect(screen.getByTestId('daily-range-readout')).toBeTruthy();
  });

  it('Escape closes the menu and never reaches the expanded view', async () => {
    const under = vi.fn();
    document.addEventListener('keydown', under);
    await mount(OK);
    fireEvent.click(screen.getByTestId('tvc-ind'));
    fireEvent.keyDown(screen.getByTestId('tvc-daily-range'), { key: 'Escape' });
    expect(screen.queryByTestId('tvc-menu-ind')).toBeNull();
    expect(under).not.toHaveBeenCalled();
    document.removeEventListener('keydown', under);
  });

  const inds = () => ({ list: [], add: vi.fn(), edit: vi.fn(), remove: vi.fn() });
  const bar = (i: ReturnType<typeof inds>, o: any = {}) => (
    <TvcToolbar tf="5m" frames={null} onTf={() => {}} inds={i} subHidden={false} tool="cursor" onTool={() => {}} selected={null}
                onDeleteSelected={() => {}} drawCount={0} staleCount={0} onClear={() => {}} {...o} />);

  it('a tick never adds or edits an indicator', () => {
    const i = inds();
    render(<DailyRangeScope block={OK} frames={[]}>{bar(i)}</DailyRangeScope>);
    fireEvent.click(screen.getByTestId('tvc-ind'));
    fireEvent.click(screen.getByTestId('tvc-daily-range'));
    for (const f of [i.add, i.edit, i.remove]) expect(f).not.toHaveBeenCalled();
  });

  it('NEGATIVE: no entry without a served block, outside a scope, or on a locked preset', () => {
    for (const ui of [bar(inds()), <DailyRangeScope block={null} frames={[]}>{bar(inds())}</DailyRangeScope>]) {
      render(ui);
      fireEvent.click(screen.getByTestId('tvc-ind'));
      expect(screen.getByTestId('tvc-menu-ind')).toBeTruthy();
      expect(screen.queryByTestId('tvc-daily-range')).toBeNull();
      cleanup();
    }
    render(<DailyRangeScope block={OK} frames={[]}>{bar(inds(), { locked: true })}</DailyRangeScope>);
    expect(screen.queryByTestId('tvc-ind')).toBeNull();
    expect(screen.queryByTestId('tvc-daily-range')).toBeNull();
  });
});
