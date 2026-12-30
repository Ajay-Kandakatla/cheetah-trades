/* ⤢ The shared expanded view — NEGATIVE: without its opt-in props the Gajjala ⤢ is what it was (2026-12-29, shared-expand
 * spec rev 2 §3.6 / §6.2 A). The stored snapshots were written by the code BEFORE `view` / `guide` existed (base 51c9ca54):
 * Tile, GgwStretch, GgCardView on the House chart and on the TV chart (the real TvcChart, its toolbar and menus), plus what
 * the engine was asked for. A diff here = Gajjala's view changed: fix the code, never refresh the snapshot. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import type { ReactNode } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import board23 from './__fixtures__/gajjala_watch_board_2026_11_23.json';

const h = vi.hoisted(() => {
  const charts: any[] = [];
  const createChart = vi.fn((_el: unknown, opts: any) => {
    const ts = {
      setVisibleLogicalRange: vi.fn(), getVisibleLogicalRange: () => ({ from: 0, to: 9 }), coordinateToLogical: () => 0,
      timeToCoordinate: () => null, logicalToCoordinate: () => 0,
      subscribeVisibleLogicalRangeChange: vi.fn(), unsubscribeVisibleLogicalRangeChange: vi.fn(),
    };
    const c: any = {
      opts, series: [], ts, removeSeries: vi.fn(), timeScale: () => ts, subscribeCrosshairMove: vi.fn(),
      unsubscribeCrosshairMove: vi.fn(), subscribeClick: vi.fn(), unsubscribeClick: vi.fn(), applyOptions: vi.fn(), remove: vi.fn(),
    };
    const add = (kind: string) => (o: any) => {
      const s: any = {
        kind, o, prims: [], lines: [], data: [], applyOptions: vi.fn(), update: vi.fn(), setMarkers: vi.fn(),
        setData: (d: any[]) => { s.data = d; }, attachPrimitive: (p: any) => { s.prims.push(p.constructor.name); },
        priceScale: () => ({ applyOptions: () => {} }), createPriceLine: (p: any) => { s.lines.push(p); return p; },
        removePriceLine: vi.fn(), coordinateToPrice: () => 1, priceToCoordinate: () => 1, barsInLogicalRange: () => null,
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
vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));

import { GgwStretch, Tile } from './GajjalaWatchTile';
import { GgCardView } from './GgCardView';
import { GGC_STRETCH_ORDER } from '../lib/gajjalaCardView';
import { parseGgw, type GgwBoard, type GgwRow } from '../lib/gajjalaWatch';
import type { GgTile } from '../lib/gajjala';
import { resetTvcBarsCacheForTests } from '../hooks/useTvcBars';
import { resetTvcStoreForTests, TvcScopeContext, TVC_CHART_KEY } from '../lib/tvcStore';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const N = 6;
/** The real 11-23 ZONE row, every frame cut to its first bars so the snapshot stays readable. */
function rawRow(): any {
  const r = clone((board23 as any).rows.find((x: any) => x.symbol === 'ZONE'));
  for (const f of r.frames) {
    f.tile.bars = f.tile.bars.slice(0, N);
    f.tile.curves = (f.tile.curves ?? []).map((c: any) => ({ ...c, values: c.values.slice(0, N) }));
    if (f.axis && Array.isArray(f.axis.x)) f.axis.x = f.axis.x.slice(0, N);
  }
  return r;
}
const row = (): GgwRow => (parseGgw({ ...clone(board23), rows: [rawRow()] }) as GgwBoard).rows[0];
const card = { symbol: 'ZONE', name: null, href: '/sepa/ZONE?tab=supply&tf=5m_today', bars: [], lines: [], bands: [], stats: [],
  why: '', tf: '5m', gajjala: { plan_text: 'served plan' }, markers: [] } as unknown as GgTile;

const X0 = Date.UTC(2026, 11, 4, 9, 30) / 1000;
function tvcPay(): any {
  const x = Array.from({ length: 8 }, (_, k) => X0 + k * 300);
  const c = x.map((_, k) => 10 + k * 0.01);
  return {
    state: 'ok', symbol: 'ZONE', tf: '5m', bar_sec: 300, frames: [{ key: '5m', label: '5m' }, { key: '1D', label: '1D' }],
    bars: { t: x.map((v) => v + 18000), x, o: c, h: c.map((v) => v + 0.05), l: c.map((v) => v - 0.05), c, v: c.map(() => 100), s: c.map(() => null) },
    has_more: false, forming: true, view_bars: 8, right_gap_bars: 12, roll_hour: 20, tick_until: null, session_words: {}, splits: [],
    basis: '', notes: [{ kind: 'dropped', text: 'served note' }], as_of_et: '10:00:00', refresh_sec: 0, source: 'served source', text: null,
  };
}
let tvcAnswer: () => any = tvcPay;
const flush = async () => { await act(async () => { for (let i = 0; i < 20; i += 1) await Promise.resolve(); await new Promise((r) => setTimeout(r, 0)); }); };
const OWNER = { on: true, watch: false, owner: true };
const wrap = (node: ReactNode) => <MemoryRouter><TvcScopeContext.Provider value={OWNER}>{node}</TvcScopeContext.Provider></MemoryRouter>;
const stretch = () => <GgwStretch kind="card" row={row()} order={GGC_STRETCH_ORDER} phone={false} removeLabel={null} onClose={() => {}} onStep={null} />;
const cardView = () => <GgCardView card={card} at="ZONE" variant="gajjala" boardSeq={1} onClose={() => {}} onStep={null} />;
const engine = () => h.charts.map((c) => ({
  opts: { ...c.opts, localization: undefined },
  series: c.series.map((s: any) => ({ kind: s.kind, scale: s.o.priceScaleId ?? null, color: s.o.color ?? null, prims: s.prims, lines: s.lines, data: s.data })),
}));

function memStorage() {
  const m = new Map<string, string>();
  return { getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(), key: () => null, length: 0 };
}

beforeEach(() => {
  h.charts.length = 0;
  tvcAnswer = tvcPay;
  vi.stubGlobal('localStorage', memStorage());
  vi.stubGlobal('IntersectionObserver', undefined);
  vi.stubGlobal('EventSource', class {});
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const u = String(url);
    const j = u.includes('/tvc/bars/') ? tvcAnswer()
      : u.includes('/gajjala/frames/') ? { state: 'ok', symbol: 'ZONE', session: '2026-11-23', is_today: true, in_window: true,
        as_of_et: '10:30', stale: false, text: null, frames: rawRow().frames } : null;
    return { ok: j != null, status: j != null ? 200 : 404, json: async () => j };
  }));
  resetTvcStoreForTests();
  resetTvcBarsCacheForTests();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); document.body.style.overflow = ''; });
const house = () => { window.localStorage.setItem(TVC_CHART_KEY, JSON.stringify('house')); resetTvcStoreForTests(); };

describe('NEGATIVE: no `view`, no `guide` → the DOM from before they existed', () => {
  it('Tile on the board, House', async () => {
    house();
    const { container } = render(wrap(<Tile row={row()} phone={false} fit={false} removeLabel="Remove" focused={false} busy={false}
      stack order={GGC_STRETCH_ORDER} />));
    await flush();
    expect(container).toMatchSnapshot();
  });
  it('GgwStretch, House', async () => {
    house();
    render(wrap(stretch()));
    await flush();
    expect(screen.getByTestId('ggw-stretch')).toMatchSnapshot();
    expect(h.createChart).not.toHaveBeenCalled();
  });
  it('GgwStretch, TV chart: the DOM, the ƒ menu, the frame menu and what the engine was handed', async () => {
    render(wrap(stretch()));
    await flush();
    expect(await screen.findByTestId('tvc-readout')).toBeTruthy();
    expect(screen.getByTestId('ggw-stretch')).toMatchSnapshot('dom');
    fireEvent.click(screen.getByTestId('tvc-ind'));
    expect(screen.getByTestId('tvc-menu-ind')).toMatchSnapshot('indicator menu');
    fireEvent.click(screen.getByTestId('tvc-tf'));
    expect(screen.getByTestId('tvc-menu-tf')).toMatchSnapshot('frame menu');
    expect(engine()).toMatchSnapshot('engine');
  });
  it('GgwStretch, TV chart, a failed read: the words and both buttons', async () => {
    tvcAnswer = () => ({ state: 'error', symbol: 'ZONE', tf: '5m', text: 'served error words' });
    render(wrap(stretch()));
    await flush();
    expect(await screen.findByTestId('tvc-msg')).toMatchSnapshot();
  });
  it('GgCardView, TV chart and House', async () => {
    const a = render(wrap(cardView()));
    await flush();
    expect(await screen.findByTestId('tvc-readout')).toBeTruthy();
    expect(screen.getByTestId('ggw-stretch')).toMatchSnapshot('tv');
    a.unmount();
    house();
    render(wrap(cardView()));
    await flush();
    expect(screen.getByTestId('ggw-stretch')).toMatchSnapshot('house');
  });
});
