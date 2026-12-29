/* 👀 Watch List charts and EMA 9 / 21 / 50 (2026-12-28, spec ema-overlay rev 2 §4 D). The REAL PatternChart, Watch frame and
 * Luk chart, fed the tile the backend serves (`ema_overlay` beside `curves`). Every chart opens with all three on (spec
 * all-charts rev 2). Bars are invented. NEGATIVES: a stored OFF stays off, an index fund included; no chart, a link and the
 * Luk card with no chart block have no chips. Minervini and Antonacci: CommonWatchChart.emaNumbers_2026_12_28.test.tsx. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

vi.mock('./SstRuleChart', () => ({
  SST_CHART_VIEW: { desktop: { w: 620, h: 300 }, phone: { w: 430, h: 280 } }, SstRuleChart: () => <div data-testid="sst" />,
}));
vi.mock('../hooks/useInView', () => ({ CARD_CHART_PRELOAD_MARGIN: '400px 0px', useInView: () => true }));
import { CommonWatchChart } from './CommonWatchChart';
import { EMA_OVERLAY_KEY, emaOverlayStore } from '../lib/emaOverlay';
import { EMA_TRIO } from '../lib/emaTrio';
import type { CwState } from '../lib/commonWatch';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const N = 60;
const mk = (day: boolean) => Array.from({ length: N }, (_, i) => ({
  t: day ? `2026-${i < 30 ? '10' : '11'}-${String((i % 30) + 1).padStart(2, '0')}` : `2026-12-28 ${String(9 + Math.floor(i / 60)).padStart(2, '0')}:${String(i % 60).padStart(2, '0')}`,
  o: 10, h: 10.5, l: 9.5, c: 10 + (i % 3) * 0.05, v: 1000,
}));
const curve = (tone: string, label: string, v: number) => ({ tone, label, values: Array.from({ length: N }, () => v) });
const E9 = curve('ema9', '9 EMA', 10.1), E21 = curve('ema21', '21 EMA', 10.2), E50 = curve('ema50', '50 EMA', 10.3);
const tile = (extra: Any = {}) => ({ symbol: 'AAAA', bars: mk(true), bands: [], lines: [], markers: [], ...extra });
const live = (v: number, extra: Any = {}) => tile({
  bars: mk(false), curves: [curve('ema9', '9 EMA', v), curve('ema21', '21 EMA', v + 0.1)], ema_overlay: [curve('ema50', '50 EMA', v + 0.2)], ...extra,
});
const APLUS = { markers: [{ date: '2026-12-28 09:10', kind: 'buy', label: 'A+' }] };
const GG = { state: 'ok', symbol: 'AAAA', frames: [['15m', 9.9], ['5m', 10], ['1m', 10.1]].map(([tf, v]) => ({ tf, label: `${tf}, a whole sentence`, tile: live(v as number, APLUS) })) };
const ref = (kind: string, more: Any = {}) => ({
  kind, url: '/chart-maps/common-watch/chart/x/AAAA?setup=s', frame: '1D', frame_label: 'Daily', params: {}, ...more,
});
const FIVE = { frame: '5m', frame_label: '5-min' };

let store: Record<string, string>;
beforeEach(() => {
  store = {};
  vi.stubGlobal('localStorage', {
    getItem: (k: string) => store[k] ?? null, setItem: (k: string, v: string) => { store[k] = String(v); }, removeItem: (k: string) => { delete store[k]; },
  });
  emaOverlayStore.resetForTests();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); emaOverlayStore.resetForTests(); });

const show = async (chart: Any, payload: unknown, state: CwState = 'armed') => {
  vi.stubGlobal('fetch', vi.fn(async (u: string) => ({
    ok: true, status: 200, json: async () => (String(u).includes('/common-watch/chart/') ? { state: 'ok', symbol: 'AAAA', payload } : { state: 'off' }),
  })));
  const r = render(<MemoryRouter><CommonWatchChart chart={chart} symbol="AAAA" stamp="a" state={state} /></MemoryRouter>);
  await act(async () => { await new Promise((res) => setTimeout(res, 10)); });
  return r;
};
const box = () => screen.getByTestId('cw-chart-AAAA');
const colour = (tone: string) => EMA_TRIO.find((s) => s.tone === tone)!.color;
/** How many lines of each EMA are drawn, 9 / 21 / 50. */
const lines = () => EMA_TRIO.map((s) => box().querySelectorAll(`svg polyline[stroke="${colour(s.tone)}"]`).length);
const chips = () => within(screen.getByTestId('ema-legend-AAAA')).getAllByRole('button').map((b) => b.textContent);
const tap = (name: RegExp) => fireEvent.click(within(screen.getByTestId('ema-legend-AAAA')).getByRole('button', { name }));
const noChips = () => { expect(box().querySelector('.ema-legend, .ema-chip')).toBeNull(); };

describe('Gajjala', () => {
  it('5-min, 15-min, 1-min: one line per tone, that frame\'s own values, the short frame word', async () => {
    await show(ref('gg_frames', FIVE), GG);
    expect(lines()).toEqual([1, 1, 1]);
    expect(chips()).toEqual(['5-min EMA 9 10.00', '5-min EMA 21 10.10', '5-min EMA 50 10.20']);
    fireEvent.click(screen.getByRole('button', { name: '15-min' }));
    expect(lines()).toEqual([1, 1, 1]);
    expect(chips()).toEqual(['15-min EMA 9 9.90', '15-min EMA 21 10.00', '15-min EMA 50 10.10']);
    fireEvent.click(screen.getByRole('button', { name: '1-min' }));
    expect(lines()).toEqual([1, 1, 1]);
    expect(chips()[2]).toBe('1-min EMA 50 10.30');
  });
  it('a switch holds across frames, and is written for this page\'s intraday charts only', async () => {
    await show(ref('gg_frames', FIVE), GG);
    tap(/EMA 50/);
    expect(lines()).toEqual([1, 1, 0]);
    fireEvent.click(screen.getByRole('button', { name: '1-min' }));
    expect(lines()).toEqual([1, 1, 0]);
    expect(JSON.parse(store[EMA_OVERLAY_KEY])).toEqual({ cw: [9, 21] });
  });
  it('the A+ mark still follows the row: confirmed keeps it, any other state reads "entry"', async () => {
    const words = () => [...box().querySelectorAll('svg text')].map((t) => t.textContent);
    const r = await show(ref('gg_frames', FIVE), GG, 'confirmed');
    expect(words()).toContain('A+');
    r.unmount();
    await show(ref('gg_frames', FIVE), GG, 'missed');
    expect(words()).not.toContain('A+');
    expect(words()).toContain('entry');
  });
  it('NEGATIVE: no 50 served → the plain note, no line; a frame with no bars has no chips', async () => {
    const r = await show(ref('gg_frames', FIVE), { ...GG, frames: [{ tf: '5m', label: 'x', tile: live(10, { ema_overlay: undefined }) }] });
    expect(lines()).toEqual([1, 1, 0]);
    expect(screen.getByText('5-min EMA 50: not enough history stored for this chart')).toBeTruthy();
    r.unmount();
    await show(ref('gg_frames', FIVE), { ...GG, frames: [{ tf: '5m', label: 'x', empty_text: 'no bars yet', tile: tile({ bars: [] }) }] });
    expect(screen.getByText('no bars yet')).toBeTruthy();
    noChips();
  });
});

describe('the plain charts', () => {
  it('Stock Fessor 5-min: all three on, the same switch as Gajjala\'s; the chips replace the old 9 / 21 rows', async () => {
    store[EMA_OVERLAY_KEY] = '{"cw":[9,50]}';
    await show(ref('daily', FIVE), live(10));
    expect(chips()).toEqual(['5-min EMA 9 10.00', '5-min EMA 21 10.10', '5-min EMA 50 10.20']);   // addendum 2: an off line keeps its number
    expect(lines()).toEqual([1, 0, 1]);
    expect(box().querySelector('.cw-legend')).toBeNull();
  });
  it('BNF daily opens with its 25-day line and all three EMAs; a tap takes one line off and leaves the 25-day line', async () => {
    await show(ref('daily'), tile({ curves: [curve('meanrev', '25-day average', 10)], ema_overlay: [E9, E21, E50] }));
    const plain = () => box().querySelectorAll('svg polyline').length;
    expect(lines()).toEqual([1, 1, 1]);
    const before = plain();
    expect(before).toBe(4);
    expect(chips()).toEqual(['Daily EMA 9 10.10', 'Daily EMA 21 10.20', 'Daily EMA 50 10.30']);
    expect(box().querySelector('.ema-note')).toBeNull();
    tap(/EMA 50/);
    expect(lines()).toEqual([1, 1, 0]);
    expect(plain()).toBe(before - 1);
    expect(chips()[2]).toBe('Daily EMA 50 10.30');                       // an off line keeps its number
    expect([...box().querySelectorAll('.cw-legend')].map((p) => p.textContent)).toEqual(['25-day average']);
    expect(JSON.parse(store[EMA_OVERLAY_KEY])).toEqual({ cw_daily: [9, 21] });
  });
  it.each([undefined, 'index', 'sector'])('NEGATIVE: a stored OFF stays off, on an index or sector fund too (older reply: %s)', async (ctx) => {
    store[EMA_OVERLAY_KEY] = '{"cw_daily":[]}';
    await show(ref('daily'), { tile: tile({ curves: [], ema_overlay: [E9, E21, E50], ema_context: ctx }) });
    expect(lines()).toEqual([0, 0, 0]);
    expect(chips()).toEqual(['Daily EMA 9 10.10', 'Daily EMA 21 10.20', 'Daily EMA 50 10.30']);
  });
});

describe('Luk', () => {
  const LUK = {
    symbol: 'AAAA', href: '/sepa/AAAA', setup: 's', state: 'forming', state_label: 'forming', bars5: mk(false), lines: [], markers: [],
    curves5: [E9, E21], ema_overlay: [{ ...E50, label: '5-min 50 EMA' }],
  };
  const BLOCK = { tf: '5m', label: '5-min', default_tf: '5m', options: [{ tf: '5m', label: '5-min' }], order: ['5m'], legend: [] };
  it('the card draws and switches as on his own tab', async () => {
    await show(ref('luk_tile', FIVE), { ...LUK, chart: BLOCK });
    expect(lines()).toEqual([1, 1, 1]);
    tap(/EMA 50/);
    expect(lines()).toEqual([1, 1, 0]);
    expect(JSON.parse(store[EMA_OVERLAY_KEY])).toEqual({ luk: [9, 21] });
  });
  it('NEGATIVE: with no chart block it is the chart it was: 9 and 21, their two rows, no chips, no 50', async () => {
    await show(ref('luk_tile', FIVE), LUK);
    expect(lines()).toEqual([1, 1, 0]);
    expect([...box().querySelectorAll('.cw-legend')].map((p) => p.textContent)).toEqual(['9 EMA', '21 EMA']);
    noChips();
  });
});

describe('NEGATIVES: no chart, no chips', () => {
  it.each([
    ['Minervini', ref('sst', { url: '/sepa/short-term/chart/SST-5W/AAAA', params: { rule: 'SST-5W' } })],
    ['Antonacci', ref('antonacci', { url: '/sepa/antonacci/stock/AAAA' })],
  ])('%s, before a chart is drawn, has no chips', async (_n, chart) => {
    await show(chart, null);
    expect(screen.getByTestId('cw-own-AAAA')).toBeTruthy();
    noChips();
  });
  it('Long Term is still a link', async () => {
    await show(ref('link', { url: '/chart-maps?tab=longterm', frame_label: 'Open Long Term' }), null);
    expect(screen.getByRole('link', { name: 'Open Long Term' }).getAttribute('href')).toBe('/chart-maps?tab=longterm');
    noChips();
    expect(box().querySelector('svg')).toBeNull();
  });
  it('a chart with no bars says its words and has no chips', async () => {
    await show(ref('daily'), tile({ bars: [], reason: 'no daily bars' }));
    expect(screen.getByText('no daily bars')).toBeTruthy();
    noChips();
  });
});

describe('at 430 px', () => {
  const css = async (file: string): Promise<string> => {
    const mod: Any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const text: string = (mod?.default || mod).readFileSync(`${(globalThis as Any).process?.cwd?.() || '.'}/src/styles/${file}.css`, 'utf8');
    return text.replace(/\/\*[\s\S]*?\*\//g, '');
  };
  it('the chips are there once, wrap, and are 40 px each way on this page; no control sits inside another', async () => {
    vi.stubGlobal('matchMedia', (q: string) => ({ matches: /max-width/.test(q), media: q, addEventListener: () => {}, removeEventListener: () => {}, addListener: () => {}, removeListener: () => {} }));
    await show(ref('gg_frames', FIVE), GG);
    expect(box().querySelectorAll('.ema-legend')).toHaveLength(1);
    expect(box().querySelectorAll('.ema-chip')).toHaveLength(3);
    expect(box().querySelector(':is(a, button) :is(a, button)')).toBeNull();
    expect(await css('emaLegend')).toMatch(/\.ema-legend \{[^}]*flex-wrap: wrap;/);
    const all = await css('commonWatch');
    const at = all.indexOf('@media (max-width: 640px)');
    expect(all.slice(at)).toMatch(/\.cw-chart \.ema-chip \{ min-height: 40px; min-width: 40px; \}/);
    expect(all.slice(0, at)).not.toContain('.ema-chip');        // NEGATIVE: a wide screen keeps the small chips
  });
});
