/* 👀 Watch List: the last EMA 9 / 21 / 50 as numbers on every chart kind (2026-12-28, spec ema-overlay addendum 2; all-charts
 * rev 2 §3.7). The REAL charts, fed served shapes; every average here is computed from the bars beside it. Nothing is hovered
 * in this file. NEGATIVES: no number twice; a chart whose server sent no EMA list says nothing; `[]` says why; a link, or a row
 * with no chart, shows no EMA text. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

vi.mock('../hooks/useInView', () => ({ CARD_CHART_PRELOAD_MARGIN: '400px 0px', useInView: () => true }));
import { CommonWatchChart } from './CommonWatchChart';
import { AntonacciChart } from './AntonacciCard';
import { SstRuleChart } from './SstRuleChart';
import { EMA_OVERLAY_KEY, emaOverlayStore } from '../lib/emaOverlay';
import { EMA_TRIO } from '../lib/emaTrio';
import { emaSeries } from '../lib/ema';
import { LUK_BASE } from '../lib/luk';
import { LUK_FRAMES_KEY } from '../lib/lukCharts';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const pad = (n: number) => String(n).padStart(2, '0');
const DAYS = (n: number, last = Date.UTC(2026, 11, 28)) => Array.from({ length: n }, (_, i) => new Date(last - (n - 1 - i) * 864e5).toISOString().slice(0, 10));
/** `n` closed bars ending 12-28 19:20 ET. */
const MINS = (n: number, step: number) => Array.from({ length: n }, (_, i) => { const m = 19 * 60 + 20 - (n - 1 - i) * step; return `2026-12-28 ${pad(Math.floor(m / 60))}:${pad(m % 60)}`; });
const mk = (ts: string[], from: number) => ts.map((t, i) => { const c = from + (i % 7) * 0.1 + i * 0.02; return { t, o: c, h: c + 0.1, l: c - 0.1, c, v: 1000 }; });
const avg = (bars: Any[], p: number) => emaSeries(bars.map((b) => b.c), p);
const cv = (bars: Any[], p: number) => ({ tone: `ema${p}`, label: `${p} EMA`, values: avg(bars, p) });
const last = (bars: Any[], p: number) => avg(bars, p).filter((v) => v !== null).pop()!.toFixed(2);
const tile = (bars: Any[], extra: Any = {}) => ({ symbol: 'AAAA', bars, bands: [], lines: [], markers: [], ...extra });
const live = (bars: Any[]) => tile(bars, { curves: [cv(bars, 9), cv(bars, 21)], ema_overlay: [cv(bars, 50)] });
const five = mk(MINS(80, 5), 10), one = mk(MINS(80, 1), 11), fifteen = mk(MINS(60, 15), 9), daily = mk(DAYS(120), 20);
const ref = (kind: string, more: Any = {}) => ({
  kind, url: '/chart-maps/common-watch/chart/x/AAAA?setup=s', frame: '1D', frame_label: 'Daily', params: {}, ...more,
});
const FIVE = { frame: '5m', frame_label: '5-min' };
const DAILY = tile(daily, { curves: [{ tone: 'meanrev', label: '25-day average', values: daily.map((b) => b.c) }], ema_overlay: [9, 21, 50].map((p) => cv(daily, p)) });

let store: Record<string, string>; let answers: Record<string, unknown>;
beforeEach(() => {
  store = {}; answers = {};
  vi.stubGlobal('localStorage', {
    getItem: (k: string) => store[k] ?? null, setItem: (k: string, v: string) => { store[k] = String(v); }, removeItem: (k: string) => { delete store[k]; },
  });
  vi.stubGlobal('fetch', vi.fn(async (u: string) => {
    const hit = Object.keys(answers).find((k) => String(u).includes(k));
    return { ok: true, status: 200, json: async () => (hit ? answers[hit] : {}) };
  }));
  emaOverlayStore.resetForTests();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); emaOverlayStore.resetForTests(); });

const settle = () => act(async () => { await new Promise((res) => setTimeout(res, 20)); });
const show = async (chart: Any, payload?: unknown) => {
  if (payload !== undefined) answers['/common-watch/chart/'] = { state: 'ok', symbol: 'AAAA', payload };
  const r = render(<MemoryRouter><div className="cw-board"><CommonWatchChart chart={chart} symbol="AAAA" stamp="a" state="armed" /></div></MemoryRouter>);
  await settle();
  return r;
};
const box = () => screen.getByTestId('cw-chart-AAAA');
const legend = () => screen.getByTestId('ema-legend-AAAA');
const chips = () => within(legend()).getAllByRole('button').map((b) => b.textContent);
const tail = () => legend().querySelector('.ema-tail')?.textContent;
const pair = () => screen.getByTestId('cw-ema-pair-AAAA').textContent;
const colours = EMA_TRIO.map((s) => s.color);
const emaLines = () => colours.map((c) => box().querySelectorAll(`svg polyline[stroke="${c}"]`).length);
const strokes = (root: Element) => [...root.querySelectorAll('svg polyline, svg path')].map((p) => [p.getAttribute('stroke'), p.getAttribute('points')]);
const tap = (name: RegExp) => fireEvent.click(within(legend()).getByRole('button', { name }));

describe('Gajjala', () => {
  const GG = { state: 'ok', symbol: 'AAAA', frames: ([['15m', fifteen], ['5m', five], ['1m', one]] as const).map(([tf, b]) => ({ tf, label: `${tf} words`, tile: live(b) })) };
  it('5-min, 1-min, 15-min: only that frame\'s label and that frame\'s last values, which are the ends of the drawn lines', async () => {
    await show(ref('gg_frames', FIVE), GG);
    const seen = new Set<string>();
    for (const [word, bars] of [['5-min', five], ['1-min', one], ['15-min', fifteen]] as const) {
      fireEvent.click(within(screen.getByTestId('cw-frame')).getByRole('button', { name: word }));
      expect(chips()).toEqual([9, 21, 50].map((p) => `${word} EMA ${p} ${last(bars, p)}`));
      expect(emaLines()).toEqual([1, 1, 1]);
      expect(tail()).toBe('last bar 12-28 19:20 ET');
      seen.add(chips()[0]!.replace(word, ''));
    }
    expect(seen.size).toBe(3);                                          // three frames, three different numbers
  });
  it('a switched-off 21 loses its line and keeps its number on every frame', async () => {
    await show(ref('gg_frames', FIVE), GG);
    tap(/EMA 21/);
    expect(emaLines()).toEqual([1, 0, 1]);
    expect(chips()[1]).toBe(`5-min EMA 21 ${last(five, 21)}`);
    fireEvent.click(within(screen.getByTestId('cw-frame')).getByRole('button', { name: '1-min' }));
    expect(emaLines()).toEqual([1, 0, 1]);
    expect(chips()[1]).toBe(`1-min EMA 21 ${last(one, 21)}`);
  });
  it('the as-of is the stamp\'s own time, whatever zone the browser is in', async () => {
    const env = (globalThis as Any).process.env, was = env.TZ;
    try {
      env.TZ = 'Asia/Tokyo';
      expect(new Date(2026, 11, 28).getTimezoneOffset()).toBe(-540);
      await show(ref('gg_frames', FIVE), GG);
      expect(tail()).toBe('last bar 12-28 19:20 ET');
    } finally { if (was === undefined) delete env.TZ; else env.TZ = was; }
  });
});

describe('the plain charts', () => {
  it('Stock Fessor: 5-min numbers', async () => {
    await show(ref('daily', FIVE), live(five));
    expect(chips().slice(0, 2)).toEqual([`5-min EMA 9 ${last(five, 9)}`, `5-min EMA 21 ${last(five, 21)}`]);
    expect(tail()).toBe('last bar 12-28 19:20 ET');
  });
  it('BNF: its 25-day line plus three; an untick takes the line, the number does not move, a tick brings it back', async () => {
    await show(ref('daily'), DAILY);
    const lines = () => box().querySelectorAll('svg polyline').length;
    const before = lines(), was = chips();
    expect(was.slice(0, 2)).toEqual([`Daily EMA 9 ${last(daily, 9)}`, `Daily EMA 21 ${last(daily, 21)}`]);
    expect(within(legend()).getAllByRole('button').map((b) => b.getAttribute('aria-pressed'))).toEqual(['true', 'true', 'true']);
    expect(emaLines()).toEqual([1, 1, 1]);
    expect(tail()).toBe('through the 12-28 close');
    tap(/EMA 21/);
    expect([emaLines(), lines(), chips()]).toEqual([[1, 0, 1], before - 1, was]);
    tap(/EMA 21/);
    expect([emaLines(), lines(), chips()]).toEqual([[1, 1, 1], before, was]);
  });
  it('Chart Patterns, no curve of its own: the numbers and the three lines', async () => {
    await show(ref('daily'), { ...DAILY, curves: [] });
    expect(chips()[0]).toBe(`Daily EMA 9 ${last(daily, 9)}`);
    expect(emaLines()).toEqual([1, 1, 1]);
  });
  it('a blank at the last bar: the as-of names the bar the number is from', async () => {
    const short = cv(daily, 21);
    short.values[daily.length - 1] = null;
    await show(ref('daily'), { ...DAILY, ema_overlay: [cv(daily, 9), short] });
    expect(chips()[1]).toBe(`Daily EMA 21 ${avg(daily, 21)[daily.length - 2]!.toFixed(2)}`);
    expect(tail()).toBe('through the 12-27 close');
  });
  it('NEGATIVE: nothing served, chips off: no number, no as-of, one reason each for the 9 and 21; none for the 50', async () => {
    store[EMA_OVERLAY_KEY] = '{"cw_daily":[]}';
    await show(ref('daily'), tile(mk(DAYS(8), 20)));
    expect(chips()).toEqual(['Daily EMA 9', 'Daily EMA 21', 'Daily EMA 50']);
    expect(tail()).toBeUndefined();
    const notes = () => [...box().querySelectorAll('.ema-note')].map((n) => n.textContent);
    const WHY = [9, 21].map((p) => `Daily EMA ${p}: not enough history stored for this chart`);
    expect(notes()).toEqual(WHY);
    tap(/EMA 9/);
    expect(notes()).toEqual(WHY);                                       // on: the legend's own note, still once
  });
});

describe('Luk', () => {
  const OPTIONS = [{ tf: '1d', label: 'Daily' }, { tf: '60m', label: '60-min' }, { tf: '5m', label: '5-min' }, { tf: '1m', label: '1-min' }];
  const hourly = mk(DAYS(60).map((d) => `${d} 15:30`), 12);
  const LUK = {
    symbol: 'AAAA', href: '/sepa/AAAA', setup: 's', state: 'forming', state_label: 'forming', bars5: five, lines: [], markers: [],
    curves5: [cv(five, 9), cv(five, 21)], ema_overlay: [cv(five, 50)], as_of_bar_t5: '2026-12-28 19:20',
  };
  const BLOCK = { tf: '5m', label: '5-min', default_tf: '5m', options: OPTIONS, order: OPTIONS.map((o) => o.tf), live_tfs: ['1m', '5m', '60m'], legend: [], frames_path: `${LUK_BASE}/frames/AAAA?setup=s` };
  it('Daily, 60-min, 5-min, 1-min: each frame\'s own label and values, one tail that names every frame', async () => {
    store[LUK_FRAMES_KEY] = '1d,60m,5m,1m';
    const by: Record<string, Any[]> = { '1d': daily, '60m': hourly, '1m': one };
    answers['/frames/AAAA'] = {
      state: 'ok', tfs: ['1d', '60m', '1m'], bar_t5: '2026-12-28 19:20', embedded_lines: null, embedded_axis: null, legend: [],
      frames: Object.entries(by).map(([tf, b]) => ({ tf, label: OPTIONS.find((o) => o.tf === tf)!.label, tile: { ...live(b), href: '', stats: [], why: '' }, axis: null })),
    };
    await show(ref('luk_tile', FIVE), { ...LUK, chart: BLOCK });
    expect(chips().filter((c) => !/EMA 50/.test(c!))).toEqual(
      ([['Daily', daily], ['60-min', hourly], ['5-min', five], ['1-min', one]] as const).flatMap(([w, b]) => [9, 21].map((p) => `${w} EMA ${p} ${last(b, p)}`)));
    expect(tail()).toBe('Daily 12-28 · 60-min 12-28 15:30 ET · 5-min 12-28 19:20 ET · 1-min 12-28 19:20 ET');
  });
  it('the 5-min face alone; off keeps the number', async () => {
    await show(ref('luk_tile', FIVE), { ...LUK, chart: { ...BLOCK, frames_path: null } });
    expect(tail()).toBe('last bar 12-28 19:20 ET');
    tap(/EMA 9/);
    expect(chips()[0]).toBe(`5-min EMA 9 ${last(five, 9)}`);
    expect(emaLines()).toEqual([0, 1, 1]);
  });
  it('no chart block: the drawn 9 and 21 as text; it draws them and has no switch', async () => {
    await show(ref('luk_tile', FIVE), LUK);
    expect(pair()).toBe(`5-min EMA 9 ${last(five, 9)} · 5-min EMA 21 ${last(five, 21)} · last bar 12-28 19:20 ET`);
    expect(emaLines()).toEqual([1, 1, 0]);
    expect(box().querySelector('.ema-chip')).toBeNull();
  });
});

describe('the charts that bring their own chips', () => {
  const WORD = { D: ['Daily', 'day'], W: ['Weekly', 'week'], M: ['Monthly', 'month'] } as const;
  const own = mk(DAYS(60), 60);
  const sst = (frame: 'D' | 'W' | 'M', more: Any = {}) => ({
    v: 1, strategy: 'sst', symbol: 'AAAA', rule: 'SST-5W', title: 'x', frame, frame_text: 'candles', as_of: '2026-12-28',
    bars: own.map((b) => ({ ...b, t1: b.t })),
    lines: [{ id: 'ma50', n: 50, kind: 'sma', label: '50-day', short: '50d', role: 'context', values: own.map(() => 60) }],
    volume_avg: null, boxes: [], levels: [], marks: [], bar_labels: [], facts: [], notes: [], missing: [], ema_overlay: [cv(own, 9), cv(own, 21), cv(own, 50)], ...more,
  });
  const read = (f: 'D' | 'W' | 'M', more: Any = {}) => ({ frame: WORD[f][0], unit: WORD[f][1], ema9: 66.96, ema21: 63.04, n: 103, as_of: '2026-12-24', why: null, ...more });
  const showSst = (f: 'D' | 'W' | 'M', more: Any = {}) => {
    answers['/sepa/short-term/chart/'] = { v: 1, state: 'ready', reason: null, chart: sst(f, { ema_read: read(f), ...more }), missing: null };
    return show(ref('sst', { url: '/sepa/short-term/chart/SST-5W/AAAA', params: { rule: 'SST-5W' }, frame_label: WORD[f][0] }));
  };
  const notes = () => [...box().querySelectorAll('.ema-note')].map((n) => n.textContent);
  /** Each EMA number is on screen once: in its chip. */
  const once = (p: number, bars: Any[]) => expect(box().textContent!.split(`EMA ${p} ${last(bars, p)}`)).toHaveLength(2);

  it.each([
    ['D', 'through the 12-24 close'], ['W', '103 completed weeks through 12-24'], ['M', '103 completed months through 12-24'],
  ] as const)('Minervini %s: three chips on first sight, with the notes closed; each number once, no text pair', async (f, asOf) => {
    await showSst(f);
    expect(chips()).toEqual([9, 21, 50].map((p) => `${WORD[f][0]} EMA ${p} ${last(own, p)}`));
    expect(tail()).toBe(asOf);
    expect(emaLines()).toEqual([1, 1, 1]);
    for (const p of [9, 21, 50]) once(p, own);
    expect(screen.queryByTestId('cw-ema-pair-AAAA')).toBeNull();
    expect(screen.getByTestId('cw-own-AAAA').dataset.words).toBe('0');
    expect(legend().dataset.testid).not.toMatch(/-(legend|role)$/);      // commonWatch.css closes those until "Chart notes"
    expect(notes()).toEqual([]);
  });
  it('NEGATIVE: Minervini monthly with 23 months: no 50 line, the count in one sentence', async () => {
    await showSst('M', { ema_overlay: [cv(own, 9), cv(own, 21)], ema_read: read('M', { n: 23, as_of: '2026-11-30' }) });
    expect(emaLines()).toEqual([1, 1, 0]);
    expect(notes()).toEqual(['Monthly EMA 50: needs 50 unbroken completed months, 23 on file']);
    expect(tail()).toBe('23 completed months through 11-30');
  });
  it('NEGATIVE: no list served → no EMA word at all, and the rule\'s chart draws', async () => {
    for (const junk of [undefined, null, 'x']) {
      const j = await showSst('W', { ema_overlay: junk });
      expect(emaLines()).toEqual([0, 0, 0]);
      expect(box().textContent).not.toContain('EMA');
      expect(screen.getByTestId('sst-rule-chart-svg').querySelector('svg')).toBeTruthy();
      j.unmount();
    }
  });
  it('Minervini: the same chart as on its own tab', async () => {
    const r = await showSst('W');
    const here = strokes(screen.getByTestId('sst-rule-chart-svg'));
    r.unmount();
    render(<MemoryRouter><SstRuleChart rule="SST-5W" symbol="AAAA" /></MemoryRouter>);
    await settle();
    expect(strokes(screen.getByTestId('sst-rule-chart-svg'))).toEqual(here);
  });

  const ant = (n: number, over: Any = {}) => {
    const b = mk(DAYS(n), 50);
    return {
      symbol: 'AAAA', role: 'stock', lines: ['ema20'], markers: [], header: {}, legend: {}, levels: {}, closed_only: true,
      bars: b.map((x) => ({ d: x.t, o: x.o, h: x.h, l: x.l, c: x.c, v: x.v, ema20: 50 })), ema_overlay: [cv(b, 9), cv(b, 21), cv(b, 50)], ...over,
    };
  };
  const showAnt = (chart: Any) => {
    answers['/sepa/antonacci/stock/'] = { state: 'ready', chart };
    return show(ref('antonacci', { url: '/sepa/antonacci/stock/AAAA' }));
  };
  it('Antonacci: three chips, each number once, no text pair; the drawing equals the chart on his own tab', async () => {
    const c = ant(252), bars = mk(DAYS(252), 50);
    const r = await showAnt(c);
    expect(chips()).toEqual([9, 21, 50].map((p) => `Daily EMA ${p} ${last(bars, p)}`));
    expect(tail()).toBe('through the 12-28 close');
    expect(emaLines()).toEqual([1, 1, 1]);
    for (const p of [9, 21, 50]) once(p, bars);
    expect(screen.queryByTestId('cw-ema-pair-AAAA')).toBeNull();
    const here = strokes(screen.getByTestId('cw-ant-AAAA'));
    r.unmount();
    render(<MemoryRouter><AntonacciChart chart={c as Any} testid="own" /></MemoryRouter>);
    expect(strokes(screen.getByTestId('own'))).toEqual(here);
  });
  it('NEGATIVE: Antonacci with `[]` (a missing close on the server) → three notes, no line; with no key → no EMA word; with no chart', async () => {
    let r = await showAnt(ant(60, { ema_overlay: [] }));
    expect(emaLines()).toEqual([0, 0, 0]);
    expect(notes()).toEqual([9, 21, 50].map((p) => `Daily EMA ${p}: not enough history stored for this chart`));
    expect(tail()).toBeUndefined();
    r.unmount();
    r = await showAnt(ant(60, { ema_overlay: undefined }));
    expect(emaLines()).toEqual([0, 0, 0]);
    expect(box().querySelector('.ema-legend, .ema-note, .cw-ema-pair')).toBeNull();
    r.unmount();
    answers['/sepa/antonacci/stock/'] = { state: 'no_chart', text: 'No chart for it.' };
    await show(ref('antonacci', { url: '/sepa/antonacci/stock/AAAA' }));
    expect(screen.getByText('No chart for it.')).toBeTruthy();
    expect(box().textContent).not.toContain('EMA');
  });
});

describe('NEGATIVES: no chart, no number', () => {
  it.each([['a link', ref('link', { url: '/chart-maps?tab=longterm', frame_label: 'Open Long Term' })], ['no chart', null]])('%s shows no EMA text', async (_n, chart) => {
    await show(chart);
    expect(box().textContent).not.toContain('EMA');
  });
});

describe('at 430 px', () => {
  it('the chips render once, outside any other control', async () => {
    vi.stubGlobal('matchMedia', (q: string) => ({ matches: /max-width/.test(q), media: q, addEventListener: () => {}, removeEventListener: () => {}, addListener: () => {}, removeListener: () => {} }));
    const r = await show(ref('daily'), DAILY);
    expect(chips()).toHaveLength(3);
    expect(box().querySelector(':is(a, button) :is(a, button)')).toBeNull();
    r.unmount();
    const b = mk(DAYS(60), 50);
    answers['/sepa/antonacci/stock/'] = { state: 'ready', chart: { symbol: 'AAAA', role: 'stock', lines: [], markers: [], header: {}, legend: {}, levels: {}, bars: b.map((x) => ({ ...x, d: x.t })), ema_overlay: [cv(b, 9)] } };
    await show(ref('antonacci', { url: '/sepa/antonacci/stock/AAAA' }));
    expect(box().querySelectorAll('.ema-legend')).toHaveLength(1);
    expect(box().querySelector(':is(a, button) .ema-legend, :is(a, button) :is(a, button)')).toBeNull();
  });
});
