/* 〰️ 📅 Runner chart — the 50 EMA beside the served 9 and 21, and the three switches (2026-12-28, ema-overlay spec_all_charts
 * rev 2 §3.4, package D). lib/ggRunChart (parse, readout, note) and the overlay on a mocked lightweight-charts (jsdom has no
 * canvas). Bars from a formula, the EMA from an independent loop. NEGATIVES: no key → no line, no words; `[]` → one note;
 * junk overlay → dropped; a 50 inside `curves` is never read, so it can never be drawn twice; a switch asks for nothing,
 * sets no data and moves no range; a stored OFF opens hidden. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const h = vi.hoisted(() => ({ charts: [] as any[] }));
vi.mock('lightweight-charts', () => ({
  ColorType: { Solid: 'solid' }, CrosshairMode: { Normal: 0 },
  createChart: () => {
    const ts = { setVisibleLogicalRange: vi.fn(), getVisibleLogicalRange: vi.fn(() => ({ from: 10, to: 30 })), fitContent: vi.fn(), logicalToCoordinate: () => 0 };
    const c: any = { series: [], ts, timeScale: () => ts, removeSeries: vi.fn(), subscribeCrosshairMove: (fn: any) => { c.move = fn; },
      unsubscribeCrosshairMove: vi.fn(), applyOptions: vi.fn(), remove: vi.fn() };
    const add = (o: any) => {
      const s: any = { opts: { ...o }, setData: vi.fn(), applyOptions: vi.fn((p: any) => Object.assign(s.opts, p)), attachPrimitive: vi.fn(),
        priceScale: () => ({ applyOptions: vi.fn() }) };
      c.series.push(s);
      return s;
    };
    c.addCandlestickSeries = add; c.addLineSeries = add; c.addHistogramSeries = add;
    h.charts.push(c);
    return c;
  },
}));

import GgRunChart from './GgRunChart';
import { EMA_BOLD } from '../lib/chartMaps';
import { EMA_OVERLAY_KEY, emaOverlayStore } from '../lib/emaOverlay';
import type { EmaPeriod } from '../lib/emaTrio';
import { ggrcCurveOf, ggrcEmaNote, ggrcHover, ggrcLine, parseGgrc } from '../lib/ggRunChart';

const N = 70;
const close = (i: number) => 5 + 0.03 * i + 0.2 * Math.sin(i / 5);
const CLOSES = Array.from({ length: N }, (_, i) => close(i));
/** Independent loop: the first close seeds it; nulls before the 50th bar. */
const ema50 = (() => {
  const out: (number | null)[] = [];
  let e = CLOSES[0];
  CLOSES.forEach((c, i) => { e = i ? e + (2 / 51) * (c - e) : c; out.push(i < 49 ? null : e); });
  return out;
})();
const T0 = Date.UTC(2026, 11, 28, 9, 30) / 1000;
const NOTE = '5-min EMA 50: not enough history stored for this chart';
function raw(over: any = {}): any {
  const bars = CLOSES.map((c, i) => ({ t: `2026-12-28 ${String(9 + Math.floor((30 + 5 * i) / 60)).padStart(2, '0')}:${String((30 + 5 * i) % 60).padStart(2, '0')}`,
    x: T0 + 300 * i, o: c, h: c + 0.05, l: c - 0.05, c, v: 100 }));
  return {
    state: 'ok', symbol: 'AAA', tf: '5m', frame_min: 5, frames: [{ key: '5m', label: '5-min' }], title: 'AAA', text: null, notes: [],
    as_of_text: null, live: false, refresh_sec: 0, hint: null, words: {}, ran: null,
    sessions: [{ date: '2026-12-28', label: 'Mon 12-28', from: 0, to: N - 1, half_day: false, ran: false }], bars,
    curves: [{ tone: 'ema9', label: '9 EMA', values: CLOSES }, { tone: 'ema21', label: '21 EMA', values: CLOSES }],
    ema_overlay: [{ tone: 'ema50', label: '50 EMA', values: ema50, last: ema50[N - 1] }],
    vol_avg: null, shade: [], view: { sessions: 1, sessions_phone: 1, right_gap_bars: 5 }, ...over,
  };
}
const without = () => { const r = raw(); delete r.ema_overlay; return r; };
const on = (...p: EmaPeriod[]) => new Set<EmaPeriod>(p);

describe('lib/ggRunChart — the served 50', () => {
  it('one line of the served values, the warm-up a gap; the readout prints that bar\'s value', () => {
    const p = parseGgrc(raw())!;
    const pts = ggrcLine(p, 'ema50');
    expect(pts).toHaveLength(N - 49);
    expect(pts[0]).toEqual({ time: T0 + 300 * 49, value: ema50[49] });
    expect(ggrcHover(p, N - 1)!.ema50).toBe(ema50[N - 1]!.toFixed(2));
    expect(ggrcHover(p, 10)!.ema50).toBeNull();
    expect(p.curves.map((c) => c.tone)).toEqual(['ema9', 'ema21']);
    expect(ggrcEmaNote(p, on(9, 21, 50))).toBeNull();
  });
  it('NEGATIVE: no key → no key, no line, no words; `[]` → the one note, silent once the 50 is off', () => {
    const p = parseGgrc(without())!;
    expect('ema_overlay' in p).toBe(false);
    expect(ggrcLine(p, 'ema50')).toEqual([]);
    expect(ggrcEmaNote(p, on(9, 21, 50))).toBeNull();
    const e = parseGgrc(raw({ ema_overlay: [] }))!;
    expect(ggrcEmaNote(e, on(9, 21, 50))).toBe(NOTE);
    expect(ggrcEmaNote(e, on(9, 21))).toBeNull();
  });
  it('NEGATIVE: a wrong length, a stray tone or a 50 inside `curves` is never drawn; a non-finite value distrusts the payload', () => {
    const bad = (ema_overlay: any) => parseGgrc(raw({ ema_overlay }))!;
    expect(ggrcCurveOf(bad([{ tone: 'ema50', label: '50 EMA', values: [1, 2] }]), 'ema50')).toBeUndefined();
    expect(bad([{ tone: 'ema9', label: 'x', values: CLOSES }]).ema_overlay).toEqual([]);
    expect(ggrcCurveOf(bad([{ tone: 'ema9', label: 'x', values: CLOSES }]), 'ema9')!.label).toBe('9 EMA');
    const dup = parseGgrc({ ...without(), curves: [...raw().curves, { tone: 'ema50', label: '50 EMA', values: CLOSES }] })!;
    expect(dup.curves.map((c) => c.tone)).toEqual(['ema9', 'ema21']);
    expect(parseGgrc(raw({ ema_overlay: [{ tone: 'ema50', label: '50 EMA', values: CLOSES.map((c, i) => (i ? c : Infinity)) }] }))).toBeNull();
  });
});

describe('📅 the overlay', () => {
  let answer: any;
  const fetchMock = vi.fn(async () => ({ ok: true, status: 200, json: async () => answer }) as unknown as Response);
  const stubStore = (seed: Record<string, string> = {}) => {
    const m = new Map(Object.entries(seed));
    vi.stubGlobal('localStorage', { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, v); }, removeItem: (k: string) => { m.delete(k); } });
    return m;
  };
  beforeEach(() => {
    h.charts.length = 0; answer = raw(); fetchMock.mockClear();
    vi.stubGlobal('fetch', fetchMock); stubStore(); emaOverlayStore.resetForTests();
  });
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
  const open = async () => {
    render(<GgRunChart symbol="AAA" onClose={() => {}} onStep={null} />);
    await act(async () => { for (let i = 0; i < 12; i += 1) await Promise.resolve(); });
  };
  const chart = () => h.charts[h.charts.length - 1];
  const s = (t: 'ema9' | 'ema21' | 'ema50') => chart().series.filter((x: any) => x.opts.color === EMA_BOLD[t].color);
  const legend = () => screen.getByTestId('ggrc-legend').textContent;
  const hud = () => screen.getByTestId('ggrc-hud').textContent;
  const chip = (n: number) => screen.getByRole('button', { name: `EMA ${n}` });

  it('fresh user: one orange 50 with the served points, visible, in the legend and the readout', async () => {
    await open();
    expect(s('ema50')).toHaveLength(1);
    expect(s('ema50')[0].setData.mock.calls.at(-1)[0]).toHaveLength(N - 49);
    for (const t of ['ema9', 'ema21', 'ema50'] as const) expect(s(t)[0].opts.visible).toBe(true);
    expect(legend()).toBe('9 EMA21 EMA50 EMA');
    expect(hud()).toContain(`50 EMA ${ema50[N - 1]!.toFixed(2)}`);
    expect(screen.queryByTestId('ggrc-ema-note')).toBeNull();
  });

  it('the 50 off: hidden everywhere and remembered; NEGATIVE: no request, no new data, his range stays', async () => {
    const m = stubStore();
    await open();
    const before = { data: chart().series.map((x: any) => x.setData.mock.calls.length), range: chart().ts.setVisibleLogicalRange.mock.calls.length };
    fireEvent.click(chip(50));
    expect(s('ema50')[0].opts.visible).toBe(false);
    expect(s('ema9')[0].opts.visible).toBe(true);
    expect(legend()).toBe('9 EMA21 EMA');
    expect(hud()).not.toContain('50 EMA');
    expect(chip(50).getAttribute('aria-pressed')).toBe('false');
    expect(JSON.parse(m.get(EMA_OVERLAY_KEY)!)).toEqual({ gg: [9, 21] });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(h.charts).toHaveLength(1);
    expect(chart().series.map((x: any) => x.setData.mock.calls.length)).toEqual(before.data);
    expect(chart().ts.setVisibleLogicalRange.mock.calls.length).toBe(before.range);
  });

  it('a stored OFF opens hidden', async () => {
    stubStore({ [EMA_OVERLAY_KEY]: JSON.stringify({ gg: [21] }) });
    await open();
    expect((['ema9', 'ema21', 'ema50'] as const).map((t) => s(t)[0].opts.visible)).toEqual([false, true, false]);
    expect(legend()).toBe('21 EMA');
  });

  it('`[]` → one note, no 50 in the legend; NEGATIVE: an older API (no key) → no note', async () => {
    answer = raw({ ema_overlay: [] });
    await open();
    expect(screen.getByTestId('ggrc-ema-note').textContent).toBe(NOTE);
    expect(s('ema50')[0].setData.mock.calls.at(-1)[0]).toEqual([]);
    cleanup();
    answer = without();
    await open();
    expect(screen.queryByTestId('ggrc-ema-note')).toBeNull();
    expect(legend()).toBe('9 EMA21 EMA');
  });

  it('the switches sit in the head as their own group: nothing nested, ✕ is still the last control', async () => {
    await open();
    const head = document.querySelector('.ggrc-head') as HTMLElement;
    const group = screen.getByRole('group', { name: 'EMA lines' });
    expect(head.contains(group)).toBe(true);
    expect(head.querySelectorAll('button button')).toHaveLength(0);
    expect([...head.querySelectorAll('button')].at(-1)).toBe(screen.getByTestId('ggrc-close'));
  });
});
