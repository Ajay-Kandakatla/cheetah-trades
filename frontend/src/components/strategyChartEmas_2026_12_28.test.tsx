/* EMA 9 / 21 / 50 on Minervini's and Antonacci's own charts (2026-12-28, spec all-charts rev 2 §3.7). The real components, a
 * stubbed fetch, made-up bars; every average is computed here from the bars beside it. NEGATIVES: the strategy's lines, labels
 * and legend are the same with the EMAs on, off or not served; a dropped bar shifts no value; a stored OFF stays off. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { AntonacciChart, AntonacciTiming } from './AntonacciCard';
import { SstRuleChart } from './SstRuleChart';
import { ANT_SERIES, antChartTile, antTimingTile, parseAntTiming, type AntChart } from '../lib/antonacci';
import { toneColor } from '../lib/chartMaps';
import { emaSeries } from '../lib/ema';
import { EMA_OVERLAY_KEY, emaOverlayStore, underOwnLines, withEmaOverlay } from '../lib/emaOverlay';
import { EMA_TRIO, type EmaPeriod } from '../lib/emaTrio';
import { SST_LINE_COLOR, parseSstChartReply, toPlot } from '../lib/sstCharts';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const N = 80;
const DAY = (i: number) => new Date(Date.UTC(2026, 9, 1 + i)).toISOString().slice(0, 10);
const close = (i: number) => 50 + (i % 7) * 0.2 + i * 0.05;
const bars = (stamp: (i: number) => string = DAY, n = N) => Array.from({ length: n }, (_, i) => ({ t: stamp(i), o: close(i), h: close(i) + 0.4, l: close(i) - 0.4, c: close(i), v: 1000 }));
const avg = (p: number, n = N) => emaSeries(Array.from({ length: n }, (_, i) => close(i)), p);
const cv = (p: number, n = N) => ({ tone: `ema${p}`, label: `${p} EMA`, values: avg(p, n), last: avg(p, n)[n - 1] });
const TRIO = () => [cv(9), cv(21), cv(50)];
const at = (off: number) => Array.from({ length: N }, (_, i) => close(i) + off);

let answer: unknown; let store: Record<string, string>;
beforeEach(() => {
  store = {};
  vi.stubGlobal('localStorage', {
    getItem: (k: string) => store[k] ?? null, setItem: (k: string, v: string) => { store[k] = String(v); }, removeItem: (k: string) => { delete store[k]; },
  });
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => answer })));
  emaOverlayStore.resetForTests();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); emaOverlayStore.resetForTests(); });

const EMA_COLOURS = EMA_TRIO.map((s) => s.color);
const strokes = (root: Element) => [...root.querySelectorAll('svg polyline')].map((p) => p.getAttribute('stroke')!);
const emaLines = (root: Element) => EMA_COLOURS.map((c) => strokes(root).filter((x) => x === c).length);
const ownLines = (root: Element) => strokes(root).filter((c) => !EMA_COLOURS.includes(c));
const words = (root: Element) => [...root.querySelectorAll('svg text')].map((x) => x.textContent);
const chips = (sym: string) => within(screen.getByTestId(`ema-legend-${sym}`)).getAllByRole('button');
const allOff = (scope: string) => { store[EMA_OVERLAY_KEY] = JSON.stringify({ [scope]: [] }); };
const ALL = new Set<EmaPeriod>([9, 21, 50]);

/* ── Minervini ───────────────────────────────────────────────────────────────────────────────────────────────────────── */
const LINES = [
  { id: 'ma20', n: 20, kind: 'sma', label: '20-day', short: '20d', role: 'context', values: at(-0.5) },
  { id: 'ma50', n: 50, kind: 'sma', label: '50-day', short: '50d', role: 'gate', values: at(-1) },
];
const sst = (over: Any = {}) => ({
  v: 1, strategy: 'sst', symbol: 'SYNA', rule: 'SST-CH-MID', title: 'x', frame: 'D', frame_text: 'Daily candles', as_of: DAY(N - 1),
  bars: bars().map((b) => ({ ...b, t1: b.t })), lines: LINES, volume_avg: null, boxes: [], marks: [], bar_labels: [], facts: [], notes: [], missing: [],
  levels: [{ id: 'pivot', price: 54, t0: DAY(40), t1: DAY(N - 1), label: 'pivot 54.00' }, { id: 'stop', price: 52, t0: DAY(40), t1: DAY(N - 1), label: 'stop 52.00' }],
  ema_read: { frame: 'Daily', unit: 'day', ema9: 1, ema21: 2, n: N, as_of: DAY(N - 1), why: null }, ema_overlay: TRIO(), ...over,
});
const plotOf = (over?: Any) => {
  const p = parseSstChartReply({ state: 'ready', chart: sst(over) });
  if (p.phase !== 'ready') throw new Error(p.phase);
  return toPlot(p.chart);
};
const showSst = async (over?: Any) => {
  answer = { state: 'ready', chart: sst(over) };
  const r = render(<MemoryRouter><SstRuleChart rule="SST-CH-MID" symbol="SYNA" /></MemoryRouter>);
  await waitFor(() => screen.getByTestId('sst-rule-chart-svg'));
  return r;
};
const sstSvg = () => screen.getByTestId('sst-rule-chart-svg');

describe('Minervini\'s rule chart', () => {
  it('a fresh browser: one line each, all under the rule\'s own lines, and the chips between the chart and its legend', async () => {
    await showSst();
    expect(emaLines(sstSvg())).toEqual([1, 1, 1]);
    const s = strokes(sstSvg());
    expect(s.slice(0, 3)).toEqual([...EMA_COLOURS].reverse());
    expect(s.slice(3)).toEqual(ownLines(sstSvg()));
    expect(chips('SYNA').map((c) => c.textContent)).toEqual([9, 21, 50].map((p) => `Daily EMA ${p} ${avg(p)[N - 1]!.toFixed(2)}`));
    const legend = screen.getByTestId('ema-legend-SYNA');
    expect(sstSvg().nextElementSibling).toBe(legend);
    expect(legend.nextElementSibling).toBe(screen.getByTestId('sst-rule-chart-legend'));
  });
  it('the 50-day simple average and the EMA 50 are two lines of two colours', async () => {
    await showSst();
    expect(SST_LINE_COLOR.ma50).not.toBe(toneColor('ema50'));
    expect(strokes(sstSvg()).filter((c) => c === SST_LINE_COLOR.ma50)).toHaveLength(1);
    expect(screen.getByTestId('sst-rule-chart-legend').textContent).toContain('50-day');
    expect(screen.getByTestId('sst-rule-chart-legend').textContent).not.toContain('EMA');
  });
  it('NEGATIVE: own lines, gutter labels and legend are the same with the EMAs on, off and not served', async () => {
    const seen: unknown[] = [];
    for (const [over, off] of [[{}, false], [{}, true], [{ ema_overlay: undefined }, false]] as const) {
      if (off) allOff('sst'); else delete store[EMA_OVERLAY_KEY];
      const r = await showSst(over);
      seen.push([ownLines(sstSvg()), words(sstSvg()).filter((t) => /^(20d|50d|pivot|stop) /.test(t!)), screen.getByTestId('sst-rule-chart-legend').innerHTML]);
      expect(words(sstSvg()).join(' ')).not.toContain('EMA');
      r.unmount();
    }
    expect((seen[0] as Any)[0]).toHaveLength(4);
    expect((seen[0] as Any)[1]).toHaveLength(4);
    expect(seen[1]).toEqual(seen[0]);
    expect(seen[2]).toEqual(seen[0]);
  });
  it('NEGATIVE: the plot\'s own curves, legend and overlay hold no EMA; the served list stays beside them', () => {
    const { tile, ...rest } = plotOf(), bare = plotOf({ ema_overlay: undefined });
    expect(tile.curves!.map((c) => c.label)).toEqual(['20d', '50d', 'pivot', 'stop']);
    expect(tile.curves).toEqual(bare.tile.curves);
    expect(tile.ema_overlay!.map((c) => c.tone)).toEqual(['ema9', 'ema21', 'ema50']);
    expect(rest).toEqual({ overlay: bare.overlay, legend: bare.legend, volAvg: bare.volAvg });
    expect('ema_overlay' in bare.tile).toBe(false);
  });
  it('weekly candles with a 50-DAY average: the chips say Weekly', async () => {
    await showSst({ rule: 'SST-S5W', frame: 'W', ema_read: { frame: 'Weekly', unit: 'week', ema9: 1, ema21: 2, n: 103, as_of: '2026-12-24', why: null } });
    expect(chips('SYNA').every((c) => c.textContent!.startsWith('Weekly EMA '))).toBe(true);
    expect(screen.getByTestId('ema-legend-SYNA').textContent).toContain('103 completed weeks through 12-24');
  });
  it('NEGATIVE: the unfinished week holds no value: the line ends one bar early and the number is the last completed week\'s', async () => {
    const cut = TRIO().map((c) => ({ ...c, values: [...c.values.slice(0, N - 1), null], last: c.values[N - 2] }));
    const all = bars().map((b, i) => ({ ...b, t1: b.t, dev: i === N - 1 }));
    await showSst({ frame: 'W', bars: all, ema_overlay: cut });
    const nine = [...sstSvg().querySelectorAll('svg polyline')].find((p) => p.getAttribute('stroke') === EMA_COLOURS[0])!;
    expect(nine.getAttribute('points')!.trim().split(' ')).toHaveLength(N - 1 - 8);
    expect(chips('SYNA')[0].textContent).toBe(`Weekly EMA 9 ${avg(9)[N - 2]!.toFixed(2)}`);
  });
  it('NEGATIVE: a list that repeats a tone, or holds one of another length, draws each good line once', async () => {
    await showSst({ ema_overlay: [cv(9), cv(9), { ...cv(21), values: avg(21).slice(1) }] });
    expect(emaLines(sstSvg())).toEqual([1, 0, 0]);
  });
});

/* ── Antonacci ───────────────────────────────────────────────────────────────────────────────────────────────────────── */
const ant = (over: Any = {}): AntChart => ({
  symbol: 'SYNB', role: 'stock', lines: ['ema20', 'keltner_up', 'keltner_lo', 'donchian_up', 'donchian_dn40', 'channel_stop'], header: {}, markers: [{ kind: 'entry', date: DAY(30) }],
  legend: { ema20: '20-day EMA' }, levels: { pivot: 55, stop: 50 }, closed_only: true, ema_overlay: TRIO(),
  bars: bars().map((b, i) => ({ d: b.t, o: b.o, h: b.h, l: b.l, c: b.c, v: b.v, ema20: close(i) - 0.3, keltner_up: close(i) + 1, keltner_lo: close(i) - 1.6,
    donchian_up: 55, donchian_dn40: 49, channel_stop: 51, in_trend: true })), ...over,
}) as AntChart;
const drawAnt = (chart: AntChart) => render(<MemoryRouter><AntonacciChart chart={chart} testid="ant" /></MemoryRouter>);
const fig = () => screen.getByTestId('ant');
const key = (p: Element) => ['points', 'stroke', 'stroke-dasharray', 'stroke-width', 'class'].map((a) => p.getAttribute(a));

describe('Antonacci\'s chart', () => {
  it('a fresh browser: one line each; his EMA20 comes after the EMA 21 in the drawing, thinner, in its own blue', () => {
    drawAnt(ant());
    expect(emaLines(fig())).toEqual([1, 1, 1]);
    const lines = [...fig().querySelectorAll('svg polyline')];
    const his = lines.findIndex((p) => p.getAttribute('stroke') === toneColor(ANT_SERIES.ema20.tone));
    const ours = lines.findIndex((p) => p.getAttribute('stroke') === EMA_COLOURS[1]);
    expect(ours).toBeGreaterThanOrEqual(0);
    expect(his).toBeGreaterThan(ours);
    expect([lines[ours], lines[his]].map((p) => p.getAttribute('stroke-width'))).toEqual(['2', '1.1']);
    expect(strokes(fig()).slice(0, 3)).toEqual([...EMA_COLOURS].reverse());
  });
  it('NEGATIVE: Keltner, Donchian, both stops, the pivot, the tag, the gutter and the legend are the same with the EMAs on, off and not served', () => {
    const own = (over: Any, off = false) => {
      if (off) allOff('ant'); else delete store[EMA_OVERLAY_KEY];
      emaOverlayStore.resetForTests();
      const r = drawAnt(ant(over));
      const svg = fig().querySelector('svg.cm-svg')!;
      const out = {
        lines: [...svg.querySelectorAll('polyline')].filter((p) => !EMA_COLOURS.includes(p.getAttribute('stroke')!)).map(key),
        fills: [...svg.querySelectorAll('polygon.pc-curve-fill')].map((p) => p.getAttribute('points')),
        words: words(svg), legend: screen.getByTestId('ant-legend').innerHTML,
      };
      r.unmount();
      return out;
    };
    const on = own({});
    expect(on.lines).toHaveLength(6);
    expect(on.fills).toHaveLength(1);
    expect(on.words.some((w) => w!.startsWith('EMA20 '))).toBe(true);
    expect(on.words.some((w) => /^(9|21|50) EMA/.test(w!))).toBe(false);
    expect(own({}, true)).toEqual(on);
    expect(own({ ema_overlay: undefined })).toEqual(on);
  });
  it('a switched-off 50 is gone after a reload, on the timing tab too, and keeps its number', () => {
    const r = drawAnt(ant());
    fireEvent.click(chips('SYNB')[2]);
    expect(emaLines(fig())).toEqual([1, 1, 0]);
    r.unmount();
    emaOverlayStore.resetForTests();
    drawAnt(ant());
    expect(emaLines(fig())).toEqual([1, 1, 0]);
    expect(chips('SYNB')[2].textContent).toBe(`Daily EMA 50 ${avg(50)[N - 1]!.toFixed(2)}`);
    expect(JSON.parse(store[EMA_OVERLAY_KEY])).toEqual({ ant: [9, 21] });
  });
  it('NEGATIVE: a bad bar takes its own EMA value with it: every other value stays on its own day', () => {
    const c = ant();
    (c.bars[60] as Any).h = null;
    const t = antChartTile(c)!;
    expect(t.bars).toHaveLength(N - 1);
    for (const [k, p] of [9, 21, 50].entries()) {
      expect(t.ema_overlay![k].values).toHaveLength(N - 1);
      expect(t.ema_overlay![k].values[59]).toBe(avg(p)[59]);
      expect(t.ema_overlay![k].values[60]).toBe(avg(p)[61]);
    }
    expect(t.bars[60].t).toBe(DAY(61));
    expect(c.ema_overlay![0].values).toHaveLength(N);                    // the served chart is not changed
  });
  it('NEGATIVE: a list of another length → no line, never a shifted one; `[]` → three notes; no key → no chip', () => {
    let r = drawAnt(ant({ ema_overlay: TRIO().map((c) => ({ ...c, values: c.values.slice(1) })) }));
    expect(emaLines(fig())).toEqual([0, 0, 0]);
    r.unmount();
    r = drawAnt(ant({ ema_overlay: [] }));
    expect([...fig().querySelectorAll('.ema-note')].map((n) => n.textContent)).toEqual([9, 21, 50].map((p) => `Daily EMA ${p}: not enough history stored for this chart`));
    r.unmount();
    for (const none of [undefined, null]) {
      r = drawAnt(ant({ ema_overlay: none }));
      expect(fig().querySelector('.ema-legend, .ema-chip, .ema-note')).toBeNull();
      r.unmount();
    }
  });
  it('the chips sit outside every link and button, under the drawing and above his legend', () => {
    drawAnt(ant());
    expect(fig().querySelector(':is(a, button) :is(a, button)')).toBeNull();
    const [svg, legend, his] = [fig().querySelector('svg.cm-svg')!, screen.getByTestId('ema-legend-SYNB'), screen.getByTestId('ant-legend')];
    expect(svg.compareDocumentPosition(legend) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(legend.compareDocumentPosition(his) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(svg.contains(legend)).toBe(false);
  });
});

/* ── the timing tab ──────────────────────────────────────────────────────────────────────────────────────────────────── */
describe('Antonacci\'s timing tab', () => {
  const FIVE = (i: number) => `2026-12-24 ${String(4 + Math.floor((i * 5) / 60)).padStart(2, '0')}:${String((i * 5) % 60).padStart(2, '0')}`;
  const reply = (over: Any = {}) => ({ state: 'ready', symbol: 'SYNB', frame: '5m', session: '2026-12-24', from_et: '04:00', frame_min: 5, bars: bars(FIVE), axis: null, levels: { pivot: 55, stop: 50 }, ema_overlay: TRIO(), ...over });
  const show = async (over?: Any) => {
    answer = reply(over);
    const r = render(<MemoryRouter><AntonacciTiming symbol="SYNB" daily={ant()} /></MemoryRouter>);
    await waitFor(() => screen.getByTestId('ant-timing-SYNB'));
    return r;
  };
  const box = () => screen.getByTestId('ant-timing-SYNB');

  it('three 5-minute lines, never the daily ones; the copied levels stay', async () => {
    await show({ ema_overlay: TRIO().map((c) => ({ ...c, values: c.values.map((v) => (v === null ? null : v + 0.1)), last: c.last! + 0.1 })) });
    expect(emaLines(box())).toEqual([1, 1, 1]);
    expect(chips('SYNB').map((c) => c.textContent)).toEqual([9, 21, 50].map((p) => `5-min EMA ${p} ${(avg(p)[N - 1]! + 0.1).toFixed(2)}`));
    expect(screen.getByTestId('ema-legend-SYNB').textContent).toContain(`last bar 12-24 ${FIVE(N - 1).slice(11)} ET`);
    for (const w of ['PIVOT 55', 'SST STOP 50', 'CH STOP 51']) expect(words(box()).some((t) => t!.startsWith(w))).toBe(true);
  });
  it('NEGATIVE: an older server (no key) → no line and no chip; `[]` → the notes', async () => {
    const r = await show({ ema_overlay: undefined });
    expect(box().querySelectorAll('polyline')).toHaveLength(0);
    expect(box().querySelector('.ema-legend')).toBeNull();
    r.unmount();
    await show({ ema_overlay: [] });
    expect(box().querySelectorAll('polyline')).toHaveLength(0);
    expect(box().querySelectorAll('.ema-note')).toHaveLength(3);
  });
  it('NEGATIVE: a bad bar dropped by the parser shifts no value', () => {
    const raw = reply();
    (raw.bars[30] as Any).c = null;
    const p = parseAntTiming(raw);
    if (p.phase !== 'ready') throw new Error(p.phase);
    const t = antTimingTile(p.reply, ant())!;
    expect(t.bars[30].t).toBe(FIVE(31));
    expect(t.ema_overlay![0].values).toHaveLength(N - 1);
    expect(t.ema_overlay![0].values[30]).toBe(avg(9)[31]);
    expect(t.curves).toEqual([]);
  });
});

it('the switches of the two strategies are their own', async () => {
  allOff('ant');
  await showSst();
  expect(emaLines(sstSvg())).toEqual([1, 1, 1]);
  await act(async () => { emaOverlayStore.toggle('sst', 50); });
  expect(emaLines(sstSvg())).toEqual([1, 1, 0]);
  expect([...emaOverlayStore.get('ant')]).toEqual([]);
});

it('underOwnLines(withEmaOverlay()) of a chart with no list is the same tile object: no redraw, no change', () => {
  const t = antChartTile(ant({ ema_overlay: undefined }))!;
  expect(underOwnLines(withEmaOverlay(t, ALL))).toBe(t);
});
