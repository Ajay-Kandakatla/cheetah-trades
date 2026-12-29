/* EMA 9 / 21 / 50 on the Setup tab's zone chart: off until he ticks one (2026-12-28, spec ema-overlay rev 2 §3.9 / §4 C).
 * lightweight-charts is mocked with a chart that, like the real one, throws when it is touched after `remove()`. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen } from '@testing-library/react';

const h = vi.hoisted(() => ({ charts: [] as any[] }));

vi.mock('lightweight-charts', () => ({
  ColorType: { Solid: 'solid' },
  CrosshairMode: { Normal: 0 },
  LineStyle: { Dashed: 2, Solid: 0 },
  createChart: vi.fn(() => {
    const c: any = { live: [] as any[], removed: false };
    const guard = () => { if (c.removed) throw new Error('Object is disposed'); };
    const add = (kind: string) => vi.fn((opts: any) => {
      guard();
      const s = { kind, opts, setData: vi.fn(), createPriceLine: vi.fn(), attachPrimitive: vi.fn(), priceScale: () => ({ applyOptions: vi.fn() }) };
      c.live.push(s);
      return s;
    });
    c.addCandlestickSeries = add('candle'); c.addLineSeries = add('line'); c.addHistogramSeries = add('hist');
    c.removeSeries = vi.fn((s: any) => { guard(); c.live = c.live.filter((x: any) => x !== s); });
    c.timeScale = () => ({ fitContent: vi.fn() });
    c.subscribeCrosshairMove = vi.fn(); c.unsubscribeCrosshairMove = vi.fn(); c.applyOptions = vi.fn();
    c.remove = vi.fn(() => { guard(); c.removed = true; });
    h.charts.push(c);
    return c;
  }),
}));

import { ZoneChart } from './ZoneChart';
import { emaSeries } from '../lib/ema';
import { emaOverlayStore } from '../lib/emaOverlay';
import { EMA_TRIO, type EmaPeriod } from '../lib/emaTrio';
import type { ZoneMapPayload } from '../lib/zonePlan';

const memStore = () => {
  const m = new Map<string, string>();
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, v); }, removeItem: (k: string) => { m.delete(k); } };
};
const closes = (n: number) => Array.from({ length: n }, (_, i) => 60 + Math.sin(i / 7) * 3);
const data = (n = 140, over: object = {}) => ({
  symbol: 'QQQ', name: 'Invesco QQQ', last_price: 64.4, supply_zones: [],
  demand_zones: [{ kind: 'demand', lo: 64.41, hi: 66.08, mid: 65.2, touches: 3, volume: 1e6, bars_since_test: 4, strength: 60 }],
  nearest_resistance: null, nearest_support: null, in_demand_band: true, is_reentry: true, fell_from_pct: 9, bars_since_above: 6,
  trend_ok: true, zone_quality_ok: true, zone_broken: false,
  entry_zone: { kind: 'demand', lo: 64.41, hi: 66.08, mid: 65.2, touches: 3, volume: 1e6, bars_since_test: 4, strength: 60 },
  plan: { entry_low: 64.41, entry_high: 66.08, entry_ref: 66.08, stop: 63.44, risk_pct: 4, target: 70.88, reward_pct: 7.3, rr: 1.8,
          risk_exceeds_max: false, max_stop_pct: 10, stop_recently_hit: true },
  series: closes(n).map((c, i) => ({ date: new Date(Date.UTC(2026, 0, 1 + i)).toISOString().slice(0, 10),
                                     open: c, high: c + 1, low: c - 1, close: c, volume: 1e6 })),
  ...over,
} as unknown as ZoneMapPayload);

beforeEach(() => {
  h.charts.length = 0;
  vi.stubGlobal('localStorage', memStore());
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} });
  emaOverlayStore.resetForTests();
});
afterEach(() => { vi.unstubAllGlobals(); emaOverlayStore.resetForTests(); });

const chart = () => h.charts[h.charts.length - 1];
const color = (p: EmaPeriod) => EMA_TRIO.find((s) => s.period === p)!.color;
const drawn = () => chart().live.filter((s: any) => EMA_TRIO.some((e) => e.color === s.opts.color)).map((s: any) => s.opts.color);
const chip = (p: EmaPeriod) => screen.getByRole('button', { name: new RegExp(`EMA ${p}\\b`) });
const shape = (c: any) => {
  const base = c.live.filter((s: any) => !EMA_TRIO.some((e) => e.color === s.opts.color));
  return {
    kinds: base.map((s: any) => s.kind),
    data: base.map((s: any) => s.setData.mock.calls),
    lines: base[0].createPriceLine.mock.calls,
    prims: base[0].attachPrimitive.mock.calls.map(([p]: any) => p.constructor.name),
  };
};

describe('off by default', () => {
  it('no EMA series; three switches, all off; the candles, volume, average, plan lines and bands as before', () => {
    render(<ZoneChart data={data()} />);
    expect(drawn()).toEqual([]);
    for (const p of [9, 21, 50] as const) expect(chip(p)).toHaveAttribute('aria-pressed', 'false');
    const s = shape(chart());
    expect(s.kinds).toEqual(['candle', 'hist', 'line']);
    expect(s.lines).toHaveLength(4);
    expect(s.prims).toEqual(['ZoneBandsPrimitive', 'PlanLabelsPrimitive']);
  });
});

describe('ticking a line', () => {
  it('50 → exactly one series over these closes, on the same chart, nothing else touched', () => {
    render(<ZoneChart data={data()} />);
    const before = shape(chart());
    fireEvent.click(chip(50));
    expect(h.charts).toHaveLength(1);
    expect(drawn()).toEqual([color(50)]);
    const s = chart().live.find((x: any) => x.opts.color === color(50));
    expect(s.opts).toMatchObject({ lineWidth: 2, priceLineVisible: false, lastValueVisible: false });
    const pts = s.setData.mock.calls[0][0];
    expect(pts.map((x: any) => x.value)).toEqual(emaSeries(closes(140), 50).filter((v) => v != null));
    expect(pts[0].time).toBe(data().series![49].date);
    expect(chip(50)).toHaveTextContent(`Daily EMA 50 ${pts.at(-1).value.toFixed(2)}`);
    expect(shape(chart())).toEqual(before);
  });
  it('all three → one each, the 9 on top; untick → removed', () => {
    render(<ZoneChart data={data()} />);
    for (const p of [9, 21, 50] as const) fireEvent.click(chip(p));
    expect(drawn()).toEqual([color(50), color(21), color(9)]);
    fireEvent.click(chip(50));
    expect(drawn()).toEqual([color(21), color(9)]);
    fireEvent.click(chip(9)); fireEvent.click(chip(21));
    expect(drawn()).toEqual([]);
    expect(h.charts).toHaveLength(1);
  });
});

describe('a rebuilt chart keeps exactly one', () => {
  it('open full screen and close it again', () => {
    render(<ZoneChart data={data()} />);
    fireEvent.click(chip(50));
    fireEvent.click(screen.getByRole('button', { name: /expand chart to full screen/i }));
    expect(h.charts.length).toBeGreaterThan(1);
    expect(drawn()).toEqual([color(50)]);
    expect(screen.getAllByRole('group', { name: 'EMA lines' })).toHaveLength(1);
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(drawn()).toEqual([color(50)]);
  });
  it('a data refresh: one line, over the new closes', () => {
    const { rerender } = render(<ZoneChart data={data(140)} />);
    fireEvent.click(chip(50));
    rerender(<ZoneChart data={data(141)} />);
    expect(h.charts).toHaveLength(2);
    expect(drawn()).toEqual([color(50)]);
    const s = chart().live.find((x: any) => x.opts.color === color(50));
    expect(s.setData.mock.calls[0][0]).toHaveLength(92);
  });
  it('a height change', () => {
    const { rerender } = render(<ZoneChart data={data()} height={340} />);
    fireEvent.click(chip(50));
    rerender(<ZoneChart data={data()} height={500} />);
    expect(h.charts).toHaveLength(2);
    expect(drawn()).toEqual([color(50)]);
  });
});

describe('NEGATIVES', () => {
  it('unmount with one on → no throw, and the removed chart is not touched again', () => {
    const { unmount } = render(<ZoneChart data={data()} />);
    fireEvent.click(chip(50));
    const c = chart();
    c.removeSeries.mockClear();
    expect(() => unmount()).not.toThrow();
    expect(c.removed).toBe(true);
    expect(c.removeSeries).not.toHaveBeenCalled();
  });
  it('40 bars, 50 on → no 50 line, a plain note, the 21 still draws', () => {
    render(<ZoneChart data={data(40)} />);
    fireEvent.click(chip(50)); fireEvent.click(chip(21));
    expect(drawn()).toEqual([color(21)]);
    expect(screen.getByText('Daily EMA 50: needs 50 bars, this chart has 40')).toBeInTheDocument();
  });
  it('the live chart’s choice does not switch these on', () => {
    render(<ZoneChart data={data()} />);
    act(() => emaOverlayStore.toggle('sepa', 9));
    expect(drawn()).toEqual([]);
  });
  it('too few bars to draw a chart → the message, no legend, no throw with a line on', () => {
    emaOverlayStore.toggle('zone', 50);
    render(<ZoneChart data={data(1)} />);
    expect(screen.getByText(/Not enough history/)).toBeInTheDocument();
    expect(screen.queryByRole('group', { name: 'EMA lines' })).toBeNull();
    expect(h.charts).toHaveLength(0);
  });
});
