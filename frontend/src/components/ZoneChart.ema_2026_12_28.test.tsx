/* EMA 9 / 21 / 50 on the Setup tab's zone chart: on from the start, the server's own lines first (2026-12-28, spec all-charts
 * rev 2 §3.6). Every series here is made up. NEGATIVES: a stored OFF stays off; `[]` never falls back to a browser line.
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
import { EMA_OVERLAY_KEY, emaOverlayStore } from '../lib/emaOverlay';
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

/** His stored choice for this chart. */
const stored = (...p: EmaPeriod[]) => localStorage.setItem(EMA_OVERLAY_KEY, JSON.stringify({ zone: p }));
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

describe('on by default', () => {
  it('three EMA series; three switches, all on; the candles, volume, average, plan lines and bands as before', () => {
    render(<ZoneChart data={data()} />);
    expect(drawn()).toEqual([color(50), color(21), color(9)]);
    for (const p of [9, 21, 50] as const) expect(chip(p)).toHaveAttribute('aria-pressed', 'true');
    const s = shape(chart());
    expect(s.kinds).toEqual(['candle', 'hist', 'line']);
    expect(s.lines).toHaveLength(4);
    expect(s.prims).toEqual(['ZoneBandsPrimitive', 'PlanLabelsPrimitive']);
  });
});

describe('ticking a line', () => {
  it('50 → exactly one series over these closes, on the same chart, nothing else touched', () => {
    stored();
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
    stored();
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
    stored(50);
    render(<ZoneChart data={data()} />);
    fireEvent.click(screen.getByRole('button', { name: /expand chart to full screen/i }));
    expect(h.charts.length).toBeGreaterThan(1);
    expect(drawn()).toEqual([color(50)]);
    expect(screen.getAllByRole('group', { name: 'EMA lines' })).toHaveLength(1);
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(drawn()).toEqual([color(50)]);
  });
  it('a data refresh: one line, over the new closes', () => {
    stored(50);
    const { rerender } = render(<ZoneChart data={data(140)} />);
    rerender(<ZoneChart data={data(141)} />);
    expect(h.charts).toHaveLength(2);
    expect(drawn()).toEqual([color(50)]);
    const s = chart().live.find((x: any) => x.opts.color === color(50));
    expect(s.setData.mock.calls[0][0]).toHaveLength(92);
  });
  it('a height change', () => {
    stored(50);
    const { rerender } = render(<ZoneChart data={data()} height={340} />);
    rerender(<ZoneChart data={data()} height={500} />);
    expect(h.charts).toHaveLength(2);
    expect(drawn()).toEqual([color(50)]);
  });
});

describe('NEGATIVES', () => {
  it('unmount with one on → no throw, and the removed chart is not touched again', () => {
    const { unmount } = render(<ZoneChart data={data()} />);
    const c = chart();
    c.removeSeries.mockClear();
    expect(() => unmount()).not.toThrow();
    expect(c.removed).toBe(true);
    expect(c.removeSeries).not.toHaveBeenCalled();
  });
  it('40 bars → no 50 line, a plain note, the 9 and 21 still draw', () => {
    render(<ZoneChart data={data(40)} />);
    expect(drawn()).toEqual([color(21), color(9)]);
    expect(screen.getByText('Daily EMA 50: needs 50 bars, this chart has 40')).toBeInTheDocument();
  });
  it('the live chart’s choice does not switch these off', () => {
    render(<ZoneChart data={data()} />);
    act(() => emaOverlayStore.toggle('sepa', 9));
    expect(drawn()).toHaveLength(3);
  });
  it('a stored OFF stays off on the next visit; `[]` stays empty', () => {
    const first = render(<ZoneChart data={data()} />);
    fireEvent.click(chip(50));
    first.unmount();
    emaOverlayStore.resetForTests();
    const second = render(<ZoneChart data={data()} />);
    expect(drawn()).toEqual([color(21), color(9)]);
    second.unmount();
    stored();
    render(<ZoneChart data={data()} />);
    expect(drawn()).toEqual([]);
  });
  it('too few bars to draw a chart → the message, no legend, no throw with a line on', () => {
    render(<ZoneChart data={data(1)} />);
    expect(screen.getByText(/Not enough history/)).toBeInTheDocument();
    expect(screen.queryByRole('group', { name: 'EMA lines' })).toBeNull();
    expect(h.charts).toHaveLength(0);
  });
});

describe('the served lines', () => {
  /** One value per served bar; `last` rounds differently from the drawn value on purpose. */
  const line = (p: EmaPeriod, n: number, v: number) => ({ tone: `ema${p}`, label: `${p} EMA`, values: Array.from({ length: n }, (_, i) => v + i / 1000), last: v + 0.5 });
  const served = (n = 140) => [line(9, n, 61), line(21, n, 62), line(50, n, 63)];
  const points = (p: EmaPeriod) => chart().live.find((s: any) => s.opts.color === color(p)).setData.mock.calls[0][0];
  const notes = () => [...document.querySelectorAll('.ema-note')].map((x) => x.textContent);

  it('win over the browser: every value from the first bar on, and the chip prints the served number', () => {
    render(<ZoneChart data={data(140, { ema_overlay: served() })} />);
    expect(drawn()).toEqual([color(50), color(21), color(9)]);
    expect(points(50)).toHaveLength(140);
    expect(points(50)[0]).toEqual({ time: data().series![0].date, value: 63 });
    expect(chip(50)).toHaveTextContent('Daily EMA 50 63.50');
  });
  it('a served bar that makes no candle takes its own value with it', () => {
    const d = data(140, { ema_overlay: served() }) as any;
    d.series[70].close = null;
    render(<ZoneChart data={d} />);
    const p = points(9);
    expect(p).toHaveLength(139);
    expect(p[70]).toEqual({ time: d.series[71].date, value: 61 + 71 / 1000 });
  });
  it('NEGATIVE: a tone left out → its note and no line, never a browser one; `[]` → no line and three notes', () => {
    const one = render(<ZoneChart data={data(140, { ema_overlay: served().slice(0, 2) })} />);
    expect(drawn()).toEqual([color(21), color(9)]);
    expect(notes()).toEqual(['Daily EMA 50: not enough history stored for this chart']);
    one.unmount();
    render(<ZoneChart data={data(140, { ema_overlay: [] })} />);
    expect(drawn()).toEqual([]);
    expect(notes()).toHaveLength(3);
  });
  it('NEGATIVE: a line of another length is not placed; the same line twice draws once', () => {
    render(<ZoneChart data={data(140, { ema_overlay: [line(9, 139, 61), line(21, 140, 62), line(21, 140, 40)] })} />);
    expect(drawn()).toEqual([color(21)]);
    expect(points(21)[0].value).toBe(62);
  });
  it('NEGATIVE: no key, or junk under it → the lines of the closes drawn here', () => {
    for (const ema_overlay of [undefined, null, 'x']) {
      const r = render(<ZoneChart data={data(140, { ema_overlay })} />);
      expect(points(50).map((x: any) => x.value)).toEqual(emaSeries(closes(140), 50).filter((v) => v != null));
      r.unmount();
    }
  });
});
