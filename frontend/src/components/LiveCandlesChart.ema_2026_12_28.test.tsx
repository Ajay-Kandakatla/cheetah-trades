/* EMA 9 / 21 / 50 on the SEPA ticker's live chart (2026-12-28, spec ema-overlay rev 2 §3.9 / §4 C).
 * lightweight-charts is mocked (jsdom has no canvas — the TvcChart.test.tsx way) with spies on each chart and its series;
 * the store is the real one over an in-memory localStorage; the live price is handed in through a mocked useLiveQuote. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';

const h = vi.hoisted(() => ({ charts: [] as any[], price: null as number | null }));

vi.mock('lightweight-charts', () => ({
  ColorType: { Solid: 'solid' },
  CrosshairMode: { Normal: 0 },
  createChart: vi.fn(() => {
    const c: any = { series: [] as any[], applyOptions: vi.fn(), remove: vi.fn(), timeScale: () => ({ fitContent: vi.fn() }) };
    const add = (kind: string) => (opts: any) => {
      const s = { kind, opts, setData: vi.fn(), update: vi.fn(), applyOptions: vi.fn(), priceScale: () => ({ applyOptions: vi.fn() }) };
      c.series.push(s);
      return s;
    };
    c.addCandlestickSeries = add('candle'); c.addLineSeries = add('line'); c.addHistogramSeries = add('hist');
    h.charts.push(c);
    return c;
  }),
}));
vi.mock('../hooks/useLiveQuote', () => ({ useLiveQuote: () => ({ last_price: h.price }) }));

import { LiveCandlesChart } from './LiveCandlesChart';
import { emaSeries, emaStep } from '../lib/ema';
import { EMA_OVERLAY_KEY, emaOverlayStore } from '../lib/emaOverlay';
import { EMA_TRIO, type EmaPeriod } from '../lib/emaTrio';
import { VOLUME_SMA_COLOR } from '../lib/volumePane';

const memStore = () => {
  const m = new Map<string, string>();
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, v); }, removeItem: (k: string) => { m.delete(k); } };
};

const PERIODS: EmaPeriod[] = [9, 21, 50];
const dayCloses = (n: number) => Array.from({ length: n }, (_, i) => 100 + i);
const minCloses = (n: number) => Array.from({ length: n }, (_, i) => 500 - i * 0.5);
const dayBars = (cs: (number | null)[]) => cs.map((c, i) => ({
  time: new Date(Date.UTC(2026, 5, 1 + i)).toISOString().slice(0, 10), open: c, high: (c ?? 0) + 1, low: (c ?? 0) - 1, close: c, volume: 100 }));
const minBars = (cs: number[]) => cs.map((c, i) => ({
  ts: new Date(Date.UTC(2026, 11, 28, 14, 30 + i)).toISOString(), o: c, h: c + 1, l: c - 1, c, v: 100 }));

let day: ReturnType<typeof dayBars>;
let min: ReturnType<typeof minBars>;
let fetchSpy: ReturnType<typeof vi.fn>;

beforeEach(() => {
  h.charts.length = 0;
  h.price = null;
  day = dayBars(dayCloses(120));
  min = minBars(minCloses(80));
  vi.stubGlobal('localStorage', memStore());
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} });
  fetchSpy = vi.fn(async (url: string) => ({ ok: true, json: async () => ({ bars: url.includes('/day/bars/') ? min : day }) }));
  vi.stubGlobal('fetch', fetchSpy);
  emaOverlayStore.resetForTests();
});
afterEach(() => { vi.unstubAllGlobals(); emaOverlayStore.resetForTests(); });

const chart = () => h.charts[h.charts.length - 1];
const spec = (p: EmaPeriod) => EMA_TRIO.find((s) => s.period === p)!;
const line = (p: EmaPeriod) => chart().series.find((s: any) => s.kind === 'line' && s.opts.title === spec(p).label);
const emaLines = () => chart().series.filter((s: any) => s.kind === 'line' && s.opts.title);
const values = (p: EmaPeriod) => line(p).setData.mock.calls.at(-1)[0].map((x: any) => x.value);
const real = (cs: number[], p: number) => emaSeries(cs, p).filter((v) => v != null);
/** What the chart shows for one line now: the option it was created with, then every applyOptions. */
const visible = (p: EmaPeriod) => line(p).applyOptions.mock.calls.reduce((v: boolean, [o]: any) => o.visible ?? v, line(p).opts.visible);
const chip = (p: EmaPeriod) => screen.getByRole('button', { name: new RegExp(`EMA ${p}\\b`) });
const open = async (interval: 'D' | '1m' = 'D') => {
  const r = render(<LiveCandlesChart symbol="QQQ" interval={interval} />);
  await screen.findByRole('group', { name: 'EMA lines' });
  return r;
};

describe('the three lines', () => {
  it('draws exactly three EMA series, all on, in the trio colours, the 9 on top', async () => {
    await open();
    expect(emaLines().map((s: any) => s.opts.title)).toEqual(['EMA 50', 'EMA 21', 'EMA 9']);
    for (const p of PERIODS) {
      expect(line(p).opts).toMatchObject({ color: spec(p).color, lineWidth: spec(p).width, visible: true, priceLineVisible: false });
      expect(values(p)).toEqual(real(dayCloses(120), p));
      expect(line(p).setData.mock.calls[0][0][0].time).toBe(day[p - 1].time);        // starts at bar p, never before
    }
  });
  it('the legend names the frame, the line and its last value', async () => {
    await open();
    expect(chip(50)).toHaveTextContent(`Daily EMA 50 ${(real(dayCloses(120), 50).at(-1) as number).toFixed(2)}`);
    expect(screen.getByRole('group', { name: 'EMA lines' }).closest('.ema-legend--over')!.parentElement).toHaveClass('ema-chart-wrap');
  });
  it('the volume columns and the 50-bar volume average are still there', async () => {
    await open();
    expect(chart().series.filter((s: any) => s.kind === 'hist')).toHaveLength(1);
    const avg = chart().series.filter((s: any) => s.kind === 'line' && s.opts.priceScaleId === '');
    expect(avg).toHaveLength(1);
    expect(avg[0].opts.color).toBe(VOLUME_SMA_COLOR);
    expect(avg[0].setData.mock.calls[0][0]).toHaveLength(71);
  });
});

describe('D → 1m', () => {
  it('the new chart reads the 1-minute closes only, and the legend says 1-min', async () => {
    const { rerender } = await open();
    rerender(<LiveCandlesChart symbol="QQQ" interval="1m" />);
    await waitFor(() => expect(chip(50)).toHaveTextContent('1-min EMA 50'));
    expect(h.charts).toHaveLength(2);
    expect(h.charts[0].remove).toHaveBeenCalledTimes(1);
    expect(emaLines()).toHaveLength(3);
    for (const p of PERIODS) {
      expect(line(p).setData).toHaveBeenCalledTimes(1);
      expect(values(p)).toEqual(real(minCloses(80), p));
    }
    expect(screen.getAllByRole('button', { name: /EMA \d/ })).toHaveLength(3);
    expect(screen.queryByText(/Daily EMA/)).toBeNull();
  });
  it('50 off, then D → 1m → still off, on the new chart from its first paint', async () => {
    const { rerender } = await open();
    fireEvent.click(chip(50));
    rerender(<LiveCandlesChart symbol="QQQ" interval="1m" />);
    await waitFor(() => expect(chip(9)).toHaveTextContent('1-min EMA 9'));
    expect(line(50).opts.visible).toBe(false);
    expect([9, 21, 50].map((p) => visible(p as EmaPeriod))).toEqual([true, true, false]);
    expect(chip(50)).toHaveAttribute('aria-pressed', 'false');
  });
});

describe('the switch', () => {
  it('a tap hides one line without a refetch or a new chart, and a second tap shows it', async () => {
    await open();
    const calls = fetchSpy.mock.calls.length;
    fireEvent.click(chip(50));
    expect(line(50).applyOptions).toHaveBeenLastCalledWith({ visible: false });
    expect([visible(9), visible(21)]).toEqual([true, true]);
    expect(chip(50)).toHaveTextContent(/EMA 50$/);                                     // no value while it is off
    expect(JSON.parse(window.localStorage.getItem(EMA_OVERLAY_KEY)!)).toEqual({ sepa: [9, 21] });
    fireEvent.click(chip(50));
    expect(visible(50)).toBe(true);
    expect(fetchSpy.mock.calls.length).toBe(calls);
    expect(h.charts).toHaveLength(1);
    expect(line(50).setData).toHaveBeenCalledTimes(1);
  });
  it('NEGATIVE: another chart’s scope never moves this one', async () => {
    await open();
    act(() => emaOverlayStore.toggle('luk', 50));
    expect(visible(50)).toBe(true);
  });
});

describe('the live tick', () => {
  it('two ticks do not compound: each is one step from the previous bar', async () => {
    const { rerender } = await open();
    for (const px of [230, 240]) {
      h.price = px;
      rerender(<LiveCandlesChart symbol="QQQ" interval="D" />);
      for (const p of PERIODS) {
        const prev = emaSeries(dayCloses(120), p)[118] as number;
        const got = line(p).update.mock.calls.at(-1)[0];
        expect(got.time).toBe(day[119].time);
        expect(got.value).toBeCloseTo(emaStep(prev, px, p), 10);
        expect(chip(p)).toHaveTextContent(emaStep(prev, px, p).toFixed(2));            // the legend shows the drawn number
      }
    }
    for (const p of PERIODS) expect(line(p).update).toHaveBeenCalledTimes(2);
  });
  it('a hidden line keeps ticking, so it is right when he shows it again', async () => {
    const { rerender } = await open();
    fireEvent.click(chip(50));
    h.price = 230;
    rerender(<LiveCandlesChart symbol="QQQ" interval="D" />);
    expect(line(50).update).toHaveBeenCalledTimes(1);
    expect(visible(50)).toBe(false);
  });
});

describe('NEGATIVES: too little or bad history', () => {
  it('49 bars → no 50 line and no tick on it, a plain note, 9 and 21 drawn', async () => {
    day = dayBars(dayCloses(49));
    const { rerender } = await open();
    expect(values(50)).toEqual([]);
    expect(values(21)).toHaveLength(29);
    expect(screen.getByText('Daily EMA 50: needs 50 bars, this chart has 49')).toBeInTheDocument();
    h.price = 150;
    rerender(<LiveCandlesChart symbol="QQQ" interval="D" />);
    expect(line(50).update).not.toHaveBeenCalled();
    expect(line(9).update).toHaveBeenCalledTimes(1);
  });
  it('a missing close → no line at all, no throw, the candles stay', async () => {
    day = dayBars(dayCloses(120).map((c, i) => (i === 60 ? null : c)));
    await open();
    for (const p of PERIODS) expect(values(p)).toEqual([]);
    expect(chart().series.find((s: any) => s.kind === 'candle').setData).toHaveBeenCalledTimes(1);
    expect(screen.queryByText(/Couldn’t load candles/)).toBeNull();
  });
  it('no bars → the empty message as before, and no legend', async () => {
    day = [];
    render(<LiveCandlesChart symbol="ZZZZ" interval="D" />);
    expect(await screen.findByText('No daily bars cached for ZZZZ.')).toBeInTheDocument();
    expect(screen.queryByRole('group', { name: 'EMA lines' })).toBeNull();
  });
  it('unmount with the lines on → no throw', async () => {
    const { unmount } = await open();
    expect(() => unmount()).not.toThrow();
  });
  it('says nothing about direction, order or clustering', async () => {
    await open();
    const text = within(screen.getByRole('group', { name: 'EMA lines' })).getAllByRole('button').map((b) => b.textContent + (b.title || '')).join(' ');
    expect(text).not.toMatch(/bull|bear|cluster|compress|rising|falling|slope/i);
  });
});
