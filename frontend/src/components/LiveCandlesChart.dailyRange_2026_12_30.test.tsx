/* ATR9 / ADR9 on the SEPA ticker's live chart (2026-12-30, spec atr9-adr9 §3.6). D shows the served values and no ratio; 1m
 * folds its own regular-hours bars by the clock. The engine is mocked, the live price is handed in. Synthetic bars only. */
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const h = vi.hoisted(() => ({ charts: [] as any[], quote: null as any }));
vi.mock('lightweight-charts', () => ({
  ColorType: { Solid: 'solid' }, CrosshairMode: { Normal: 0 },
  createChart: () => {
    const c: any = { series: [] as any[], applyOptions: vi.fn(), remove: vi.fn(), timeScale: () => ({ fitContent: vi.fn() }) };
    const add = (kind: string) => (opts: any) => {
      const s = { kind, opts, setData: vi.fn(), update: vi.fn(), applyOptions: vi.fn(), priceScale: () => ({ applyOptions: vi.fn() }) };
      c.series.push(s);
      return s;
    };
    c.addCandlestickSeries = add('candle'); c.addLineSeries = add('line'); c.addHistogramSeries = add('hist');
    h.charts.push(c);
    return c;
  },
}));
vi.mock('../hooks/useLiveQuote', () => ({ useLiveQuote: () => h.quote }));

import { DR_DOWN, DR_NOT_READ, DR_NO_RANGE, drOk, drText } from '../test/drFace';
import golden from '../test/fixtures/daily_range.json';
import { LiveCandlesChart } from './LiveCandlesChart';
import { dailyRangeStore } from '../hooks/useDailyRange';
import { emaOverlayStore } from '../lib/emaOverlay';

const G = golden as unknown as Record<string, any>;
/** One /day/bars bar: a START stamp in UTC with no zone mark, as the backend serves it. 14:30 UTC = 09:30 ET. */
const m = (utc: string, o: any = {}) => ({ ts: `2026-12-17T${utc}:00`, o: 12.8, h: 13, l: 12.7, c: 12.9, v: 1, session: 'rth', ...o });
const DAY = [{ time: '2026-12-15', open: 12, high: 12.2, low: 11.7, close: 12.1, volume: 1 }, { time: '2026-12-17', open: 12, high: 99, low: 1, close: 12.9, volume: 1 }];
const MIN = [m('14:29', { h: 14, l: 12, session: 'pre' }), m('14:30', { h: 13.1 }), m('19:04', { l: 12.6 })];
let min: any[];
let block: any;
const fetchSpy = vi.fn(async (u: string) => ({
  ok: true, status: 200, json: async () => ({ bars: u.includes('/day/bars/') ? min : DAY, ...(block === undefined ? {} : { daily_range: block }) }),
}));
let kept: Map<string, string>;
beforeEach(() => {
  kept = new Map();
  h.charts.length = 0;
  h.quote = null;
  min = MIN;
  block = G.ok;
  fetchSpy.mockClear();
  vi.stubGlobal('localStorage', { getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, v); }, removeItem: () => {} });
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} });
  vi.stubGlobal('fetch', fetchSpy);
  dailyRangeStore.resetForTests();
  emaOverlayStore.resetForTests();
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

const ui = (interval: 'D' | '1m') => <LiveCandlesChart symbol="AAA" interval={interval} />;
const open = async (interval: 'D' | '1m') => {
  const r = render(ui(interval));
  await screen.findByRole('group', { name: 'EMA lines' });
  return r;
};
const text = () => drText(screen.getByTestId('daily-range-AAA'));
const candleTimes = () => h.charts.at(-1).series.find((s: any) => s.kind === 'candle').setData.mock.calls[0][0].map((b: any) => b.time);

describe('LiveCandlesChart', () => {
  it('D: the served values, no ratio, whatever its last bar says; then 1m keeps the same ATR9 and adds the ratios', async () => {
    const { rerender } = await open('D');
    expect(text()).toBe(DR_NOT_READ);
    rerender(ui('1m'));
    await waitFor(() => expect(text()).toBe(drOk('to 14:05 ET')));
  });

  it('1m counts by the clock, not by the tag: a half day tagged rth at 13:30 is left out', async () => {
    block = { ...G.ok, rth: ['09:30', '13:00'] };
    min = [m('14:30', { h: 13.1, l: 12.6 }), m('18:30', { h: 50, l: 1 })];
    await open('1m');
    expect(text()).toBe(drOk('to 09:31 ET'));
  });

  it('bars that start late say so; no regular bar yet is no range', async () => {
    min = [m('14:45', { h: 13.1, l: 12.6 })];
    const r = await open('1m');
    expect(text()).toContain('from 09:45 to 09:46 ET');
    r.unmount();
    min = [m('14:00')];
    await open('1m');
    expect(text()).toBe(DR_NO_RANGE);
  });

  it('a regular-hours price widens the range and moves the clock; NEGATIVE: an extended one, and one after 16:00, do not', async () => {
    const { rerender } = await open('1m');
    const before = text();
    const tick = async (utc: string, quote: any) => {
      vi.setSystemTime(Date.parse(`2026-12-17T${utc}:30Z`));
      expect(new Date().toISOString()).toBe(`2026-12-17T${utc}:30.000Z`);
      h.quote = quote;
      rerender(ui('1m'));
      await waitFor(() => expect(h.charts.at(-1).series[0].update).toHaveBeenCalledWith(expect.objectContaining({ close: quote.last_price })));
    };
    await tick('22:00', { last_price: 20, _extended: true });
    expect(text()).toBe(before);
    await tick('21:00', { last_price: 21 });
    expect(text()).toBe(before);
    await tick('19:20', { last_price: 13.6, _extended: false });
    expect(text()).toBe(drOk('to 14:20 ET', 'today DTR/ATR9 1.55× · range/ADR9 1.55×'));
  });

  it('NEGATIVE: a price never makes a range when no regular bar was counted', async () => {
    min = [m('14:00')];
    const { rerender } = await open('1m');
    vi.setSystemTime(Date.parse('2026-12-17T14:31:00Z'));
    h.quote = { last_price: 13 };
    rerender(ui('1m'));
    expect(text()).toContain('no range yet today');
  });

  it('opened before 09:30: the bars are read again once regular prices come, at most once a minute, until there is a range', async () => {
    min = [m('14:00')];
    const { rerender } = await open('1m');
    const drawn = candleTimes();
    const candle = h.charts.at(-1).series.find((s: any) => s.kind === 'candle');
    const tick = async (utc: string, last_price: number, asked: number, x: any = {}) => {
      vi.setSystemTime(Date.parse(`2026-12-17T${utc}Z`));
      h.quote = { last_price, ...x };
      rerender(ui('1m'));
      await waitFor(() => expect(candle.update).toHaveBeenCalledWith(expect.objectContaining({ close: last_price })));
      expect(fetchSpy).toHaveBeenCalledTimes(asked);
    };
    await tick('14:29:50', 13, 1);                         // before the open
    await tick('14:30:05', 13.01, 1, { _extended: true });
    await tick('14:30:10', 13.02, 2);                      // the 09:30 bar is not there yet
    await tick('14:30:40', 13.03, 2);
    expect(text()).toContain('no range yet today');
    min = [m('14:00'), m('14:30', { h: 13.1, l: 12.6 })];
    await tick('14:31:05', 13.04, 3);
    await waitFor(() => expect(text()).toBe(drOk('to 09:31 ET')));
    await tick('14:32:05', 13.05, 3);                      // a range is there: no more reads, the price moves it
    expect(text()).toBe(drOk('to 09:32 ET'));
    expect(candle.setData).toHaveBeenCalledTimes(1);
    expect(candleTimes()).toEqual(drawn);
  });

  it('NEGATIVE: a failed second read, no block, an unavailable one, or D never spin', async () => {
    const prices = async (r: any, interval: 'D' | '1m', stamps: string[]) => {
      for (const [i, utc] of stamps.entries()) {
        vi.setSystemTime(Date.parse(`2026-12-17T${utc}Z`));
        h.quote = { last_price: 13 + i / 100 };
        r.rerender(ui(interval));
        await waitFor(() => expect(h.charts.at(-1).series[0].update).toHaveBeenCalledWith(expect.objectContaining({ close: 13 + i / 100 })));
      }
    };
    min = [m('14:00')];
    const a = await open('1m');
    fetchSpy.mockImplementationOnce(async () => { throw new Error('down'); });
    await prices(a, '1m', ['14:31:00', '14:31:20']);
    expect(fetchSpy).toHaveBeenCalledTimes(2);
    expect(text()).toContain('no range yet today');
    a.unmount();
    for (const [b, interval] of [[undefined, '1m'], [G.store_down, '1m'], [G.ok, 'D']] as const) {
      block = b;
      h.quote = null;
      fetchSpy.mockClear();
      const r = await open(interval);
      await prices(r, interval, ['14:31:00', '14:32:00']);
      expect(fetchSpy).toHaveBeenCalledTimes(1);
      r.unmount();
    }
  });

  it('store down is amber; the switch hides the words and keeps its button', async () => {
    block = G.store_down;
    await open('1m');
    expect(text()).toBe(DR_DOWN);
    fireEvent.click(screen.getByTestId('daily-range-toggle-AAA'));
    expect(text()).toBe('ATR9 / ADR9');
    expect(screen.getByRole('group', { name: 'EMA lines' })).toBeTruthy();
  });

  it('NEGATIVE: no block → no new node; the candles\' times and the requests are the same with one', async () => {
    block = undefined;
    const a = await open('1m');
    const plain = a.container.innerHTML;
    const times = candleTimes();
    expect(plain).not.toMatch(/daily-range|dr-line/);
    expect(times).toEqual(MIN.map((b) => Date.parse(b.ts) / 1000));
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    a.unmount();
    block = G.ok;
    const b = await open('1m');
    expect(candleTimes()).toEqual(times);
    expect(fetchSpy).toHaveBeenCalledTimes(2);
    screen.getByTestId('daily-range-AAA').remove();
    expect(b.container.innerHTML).toBe(plain);
  });
});
