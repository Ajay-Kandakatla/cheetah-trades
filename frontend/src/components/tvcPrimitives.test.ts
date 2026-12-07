/* ⇄ The two primitives of the TV-style chart (2026-12-06, spec tvchart rev 2 §3.5 / §4 WP fe-chart).
 * Ajay 2026-12-06: "Since we have full night trading enabled.." — the 🌙 / pre / after shading, day lines, 🔀 marks,
 * pane dividers; his lines with hit-testing and the hline price on the axis. A recording canvas stands in for jsdom's
 * missing one; the chart's scales are stubs (logical l → x = 10·l, price p → y = p).
 * Ajay 2026-12-07: "Can you default trading view on the top not the button on the chart itself the house button but on
 * the top. Also make it available on all Gajjals tabs and hide the gajjals audited tab.. Not using it" — the third
 * primitive (spec tvdefault rev 2 §3.5 / §4.2) [relayed; fixed: C2, C9]: the card's served entry / trigger and stop
 * levels, plates placed by the ONE plate engine inside the price region. */
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';
import { createChart, type IChartApi, type ISeriesApi, type Logical, type Time } from 'lightweight-charts';
import {
  TVC_DIVIDER, TVC_SHADE_TONES, TVC_SPLIT_LINE, TvcSessionsPrimitive, tvcBarXMapper, tvcSplitMarks,
} from './tvcSessionsPrimitive';
import { TvcDrawingsPrimitive } from './tvcDrawingsPrimitive';
import { tvcDaySeps, tvcDisplayTime, tvcInitialRange, tvcShadeRuns, type TvcBar, type TvcSplit } from '../lib/tvcBars';
import { TVC_HIT_PX, type TvcDrawing } from '../lib/tvcDrawings';
import { TvcLevelsPrimitive } from './tvcLevelsPrimitive';

/* The ONE plate engine, passed through unchanged — spied only to read the keys / height it is handed. */
vi.mock('../lib/labelLayout', async (orig) => {
  const m: any = await orig();
  return { ...m, layoutPlanLabels: vi.fn(m.layoutPlanLabels) };
});
import { PLAN_PLATE_FONT } from './planLabelsPrimitive';
import { BOX_H, GAP, PAD, layoutPlanLabels } from '../lib/labelLayout';
import { TVC_LEVEL_DASH, type TvcLevel } from '../lib/tvcLevels';

const at = (d: number, hh: number, mm: number) => Date.UTC(2026, 11, d, hh, mm) / 1000;
const bar = (x: number, s: TvcBar['s']): TvcBar => ({ t: x + 5 * 3600, x, o: 1, h: 1.1, l: 0.9, c: 1, v: 10, s });
/* Fri 12-04: 2 pre, 2 regular, 2 after, then 20:00 / 20:05 🌙 (tvcTradeDate: the NEXT MARKET DAY, Mon 12-07 — refix
 * 2026-12-07, was the Saturday 12-05); Mon 12-07 04:00 pre (the same trade date → no day line before it). */
const BARS: TvcBar[] = [
  bar(at(4, 9, 20), 'pre'), bar(at(4, 9, 25), 'pre'), bar(at(4, 9, 30), null), bar(at(4, 9, 35), null),
  bar(at(4, 16, 0), 'ah'), bar(at(4, 16, 5), 'ah'), bar(at(4, 20, 0), 'on'), bar(at(4, 20, 5), 'on'), bar(at(7, 4, 0), 'pre'),
];
const split = (date: string): TvcSplit => ({ date, from: 22, to: 1, adjusted: true, text: `🔀 1-for-22 split on ${date}` });

type Op = { op: string; style?: string; args: number[] };
function recorder(width = 600, height = 300) {
  const ops: Op[] = [];
  const ctx: any = {
    fillStyle: '', strokeStyle: '', lineWidth: 1, font: '', textBaseline: '',
    fillRect: (...a: number[]) => ops.push({ op: 'fillRect', style: ctx.fillStyle, args: a }),
    stroke: () => ops.push({ op: 'stroke', style: ctx.strokeStyle, args: [] }),
    fillText: (t: string, ...a: number[]) => ops.push({ op: `text:${t}`, args: a }),
    moveTo: (...a: number[]) => ops.push({ op: 'moveTo', args: a }),
    lineTo: (...a: number[]) => ops.push({ op: 'lineTo', args: a }),
    beginPath() {}, save() {}, restore() {}, setLineDash() {}, rect() {}, clip() {},
    measureText: (t: string) => ({ width: t.length }),
  };
  const use = vi.fn((cb: any) => cb({ context: ctx, bitmapSize: { width, height }, horizontalPixelRatio: 1, verticalPixelRatio: 1 }));
  return { ops, target: { useBitmapCoordinateSpace: use } as any, use };
}
const chart = { timeScale: () => ({ logicalToCoordinate: (l: number) => l * 10 }) };
const series = { priceToCoordinate: (p: number) => p, priceFormatter: () => ({ format: (p: number) => p.toFixed(2) }) };
function attach<T extends { attached: (p: any) => void }>(prim: T): T {
  prim.attached({ chart, series, requestUpdate: () => {} });
  return prim;
}
function drawAll(prim: { paneViews: () => readonly any[] }, rec: ReturnType<typeof recorder>) {
  for (const v of prim.paneViews()) v.renderer()!.draw(rec.target);
}

describe('tvcSessionsPrimitive', () => {
  it('three shade tones, one per kind (🌙 the darkest), drawn under the candles', () => {
    const p = attach(new TvcSessionsPrimitive({ bars: BARS, rollHour: 20, splits: [], cuts: [] }));
    expect(p.paneViews()[0].zOrder?.()).toBe('bottom');
    const rec = recorder();
    p.paneViews()[0].renderer()!.draw(rec.target);
    const fills = rec.ops.filter((o) => o.op === 'fillRect').map((o) => o.style);
    expect(fills).toEqual([TVC_SHADE_TONES.pre, TVC_SHADE_TONES.ah, TVC_SHADE_TONES.on, TVC_SHADE_TONES.pre]);
    expect(new Set(Object.values(TVC_SHADE_TONES)).size).toBe(3);
    const alpha = (c: string) => Number(c.match(/,\s*([\d.]+)\)$/)![1]);
    expect(alpha(TVC_SHADE_TONES.on)).toBeGreaterThan(alpha(TVC_SHADE_TONES.ah));
    expect(alpha(TVC_SHADE_TONES.ah)).toBeGreaterThan(alpha(TVC_SHADE_TONES.pre));
    // the 🌙 run (indexes 6–7) spans from half a bar before 6 to half a bar after 7
    const on = rec.ops.find((o) => o.op === 'fillRect' && o.style === TVC_SHADE_TONES.on)!;
    expect(on.args[0]).toBe(55);
    expect(on.args[2]).toBe(20);
  });

  it('NEGATIVE — no session tags (1D) → no shade at all', () => {
    const p = attach(new TvcSessionsPrimitive({ bars: BARS.map((b) => ({ ...b, s: null })), rollHour: 20, splits: [], cuts: [] }));
    const rec = recorder();
    p.paneViews()[0].renderer()!.draw(rec.target);
    expect(rec.use).not.toHaveBeenCalled();
  });

  it('a 🔀 mark per served split that has a bar on or after its date; none otherwise', () => {
    expect(tvcSplitMarks(BARS, [split('2026-12-05')], 20)).toEqual([{ at: 6, label: '🔀' }]);
    expect(tvcSplitMarks(BARS, [split('2026-12-07')], 20)).toEqual([{ at: 6, label: '🔀' }]);
    expect(tvcSplitMarks(BARS, [split('2026-12-08')], 20)).toEqual([]);
    expect(tvcSplitMarks(BARS, [split('2026-12-01')], 20)).toEqual([{ at: 0, label: '🔀' }]);
    expect(tvcSplitMarks(BARS, [split('2027-01-04')], 20)).toEqual([]);
    expect(tvcSplitMarks([], [split('2026-12-07')], 20)).toEqual([]);
    const p = attach(new TvcSessionsPrimitive({ bars: BARS, rollHour: 20, splits: [split('2026-12-01'), split('2027-01-04')], cuts: [] }));
    const rec = recorder();
    p.paneViews()[1].renderer()!.draw(rec.target);
    expect(rec.ops.filter((o) => o.op === 'stroke' && o.style === TVC_SPLIT_LINE)).toHaveLength(1);
    expect(rec.ops.some((o) => o.op === 'text:🔀')).toBe(true);
  });

  it('day lines + labels at every new trade date (the Fri 20:00 🌙 bar opens MONDAY, the next market day)', () => {
    const p = attach(new TvcSessionsPrimitive({ bars: BARS, rollHour: 20, splits: [], cuts: [] }));
    expect(p.seps).toEqual([{ at: 6, label: 'Mon 12-07' }]);
    const rec = recorder();
    p.paneViews()[1].renderer()!.draw(rec.target);
    expect(rec.ops.filter((o) => o.op === 'stroke')).toHaveLength(1);
    expect(rec.ops.some((o) => o.op === 'text:Sat 12-05')).toBe(false);
    for (const s of p.seps) expect(rec.ops.some((o) => o.op === `text:${s.label}`)).toBe(true);
  });

  it('2026-12-07 — day labels print at the pane BOTTOM, never in the top band the readout owns (Ajay: text overlapping)', () => {
    const p = attach(new TvcSessionsPrimitive({ bars: BARS, rollHour: 20, splits: [split('2026-12-07')], cuts: [] }));
    const rec = recorder(600, 300);
    p.paneViews()[1].renderer()!.draw(rec.target);
    const texts = rec.ops.filter((o) => o.op.startsWith('text:'));
    expect(texts.length).toBeGreaterThan(0);
    for (const t of texts) expect(t.args[1]).toBeGreaterThan(300 - 20);
  });
  it('NEGATIVE — no label is drawn in the top 40 px (the readout\'s two lines)', () => {
    const p = attach(new TvcSessionsPrimitive({ bars: BARS, rollHour: 20, splits: [], cuts: [] }));
    const rec = recorder(600, 300);
    p.paneViews()[1].renderer()!.draw(rec.target);
    for (const t of rec.ops.filter((o) => o.op.startsWith('text:'))) expect(t.args[1]).toBeGreaterThanOrEqual(40);
  });

  it('NEGATIVE — a Thu 20:00 🌙 bar opens Friday (one day line), not a weekend date', () => {
    const bars = [bar(at(3, 19, 55), 'ah'), bar(at(3, 20, 0), 'on'), bar(at(4, 4, 0), 'pre')];
    expect(new TvcSessionsPrimitive({ bars, rollHour: 20, splits: [], cuts: [] }).seps).toEqual([{ at: 1, label: 'Fri 12-04' }]);
  });

  /* refix 2026-12-06: the 1D frame drew a dashed day line between every candle (126 daily bars → 125 lines). */
  const DAILY: TvcBar[] = Array.from({ length: 126 }, (_, k) => bar(Date.UTC(2026, 5, 1) / 1000 + k * 86400, null));
  it('1D (daily) → no day lines and no labels; the 🔀 mark and the pane dividers still draw', () => {
    const p = attach(new TvcSessionsPrimitive({ bars: DAILY, rollHour: 20, splits: [split('2026-09-01')], cuts: [0.8], daily: true }));
    expect(p.seps).toEqual([]);
    expect(p.splitMarks).toHaveLength(1);
    const rec = recorder();
    p.paneViews()[1].renderer()!.draw(rec.target);
    const strokes = rec.ops.filter((o) => o.op === 'stroke');
    expect(strokes).toHaveLength(1);
    expect(strokes[0].style).toBe(TVC_SPLIT_LINE);
    expect(rec.ops.some((o) => /^text:\w{3} \d\d-\d\d$/.test(o.op))).toBe(false);
    expect(rec.ops.filter((o) => o.op === 'fillRect' && o.style === TVC_DIVIDER)).toHaveLength(1);
  });
  it('NEGATIVE — the same daily bars without `daily` (or daily false) still get a line per new date — the flag is what stops them', () => {
    expect(new TvcSessionsPrimitive({ bars: DAILY, rollHour: 20, splits: [], cuts: [] }).seps).toHaveLength(125);
    expect(new TvcSessionsPrimitive({ bars: DAILY, rollHour: 20, splits: [], cuts: [], daily: false }).seps).toHaveLength(125);
  });
  it('NEGATIVE — an intraday frame (daily false) keeps its day lines', () => {
    const p = attach(new TvcSessionsPrimitive({ bars: BARS, rollHour: 20, splits: [], cuts: [], daily: false }));
    expect(p.seps.map((s) => s.at)).toEqual([6]);
  });
  it('a later setData without `daily` brings the day lines back (a switch 1D → 5m)', () => {
    const p = new TvcSessionsPrimitive({ bars: BARS, rollHour: 20, splits: [], cuts: [], daily: true });
    expect(p.seps).toEqual([]);
    p.setData({ bars: BARS, rollHour: 20, splits: [], cuts: [], daily: false });
    expect(p.seps.map((s) => s.at)).toEqual([6]);
  });

  it('pane dividers at `cuts`', () => {
    const p = attach(new TvcSessionsPrimitive({ bars: BARS, rollHour: 20, splits: [], cuts: [0.76, 0.81] }));
    const rec = recorder(600, 300);
    p.paneViews()[1].renderer()!.draw(rec.target);
    const div = rec.ops.filter((o) => o.op === 'fillRect' && o.style === TVC_DIVIDER);
    expect(div.map((o) => o.args[1])).toEqual([Math.round(0.76 * 300), Math.round(0.81 * 300)]);
    expect(div.every((o) => o.args[2] === 600)).toBe(true);
  });

  it('NEGATIVE — nothing is drawn when detached (or never attached)', () => {
    const p = attach(new TvcSessionsPrimitive({ bars: BARS, rollHour: 20, splits: [split('2026-12-07')], cuts: [0.8] }));
    p.detached();
    const rec = recorder();
    drawAll(p, rec);
    expect(rec.use).not.toHaveBeenCalled();
    const q = new TvcSessionsPrimitive({ bars: BARS, rollHour: 20, splits: [], cuts: [0.8] });
    drawAll(q, rec);
    expect(rec.use).not.toHaveBeenCalled();
  });

  it('setData asks the chart for a redraw', () => {
    const p = new TvcSessionsPrimitive();
    const requestUpdate = vi.fn();
    p.attached({ chart, series, requestUpdate } as any);
    p.setData({ bars: BARS, rollHour: 20, splits: [], cuts: [] });
    expect(requestUpdate).toHaveBeenCalledTimes(1);
    expect(p.runs.map((r) => r.kind)).toEqual(['pre', 'ah', 'on', 'pre']);
  });
});

describe('tvcDrawingsPrimitive', () => {
  const H: TvcDrawing = { id: 'h1', kind: 'hline', p: 50, color: '#38bdf8' };
  const T: TvcDrawing = { id: 't1', kind: 'trend', a: { t: BARS[0].t, p: 100 }, b: { t: BARS[4].t, p: 140 }, color: '#f97316' };
  const data = (o: Partial<{ items: TvcDrawing[]; selected: string | null; rubber: TvcDrawing | null }> = {}) => ({
    items: o.items ?? [H, T], selected: o.selected ?? null, rubber: o.rubber ?? null, bars: BARS, barSec: 300,
  });

  it('hitTest → externalId = the drawing id within TVC_HIT_PX, null beyond', () => {
    const p = attach(new TvcDrawingsPrimitive(data()));
    expect(p.hitTest(300, 50 + TVC_HIT_PX - 1)).toMatchObject({ externalId: 'h1', zOrder: 'top' });
    expect(p.hitTest(300, 50 + TVC_HIT_PX + 1)).toBeNull();
    // the trend line runs (0, 100) → (40, 140)
    expect(p.hitTest(20, 120)?.externalId).toBe('t1');
    expect(p.hitTest(200, 120)).toBeNull();
  });

  it('an hline prints its price on the price axis; a trend line does not', () => {
    const p = attach(new TvcDrawingsPrimitive(data()));
    const v = p.priceAxisViews();
    expect(v).toHaveLength(1);
    expect(v[0].coordinate()).toBe(50);
    expect(v[0].text()).toBe('50.00');
    expect(v[0].backColor()).toBe('#38bdf8');
  });

  it('draws every line, the selected one thicker, the rubber line too', () => {
    const p = attach(new TvcDrawingsPrimitive(data({ selected: 't1', rubber: { id: 'rubber', kind: 'hline', p: 70, color: '#38bdf8' } })));
    const rec = recorder();
    const widths: number[] = [];
    const real = rec.target.useBitmapCoordinateSpace;
    rec.target.useBitmapCoordinateSpace = (cb: any) => real!((scope: any) => {
      const s = scope.context.stroke;
      scope.context.stroke = () => { widths.push(scope.context.lineWidth); s(); };
      cb(scope);
    });
    drawAll(p, rec);
    expect(rec.ops.filter((o) => o.op === 'stroke')).toHaveLength(3);
    expect(widths[1]).toBeGreaterThan(widths[0]);
  });

  it('NEGATIVE — a trend anchor left of the loaded bars waits (not drawn, not hit)', () => {
    const early: TvcDrawing = { id: 't0', kind: 'trend', a: { t: BARS[0].t - 86400, p: 100 }, b: { t: BARS[4].t, p: 140 }, color: '#fff000' };
    const p = attach(new TvcDrawingsPrimitive(data({ items: [early] })));
    const rec = recorder();
    drawAll(p, rec);
    expect(rec.ops.filter((o) => o.op === 'stroke')).toHaveLength(0);
    expect(p.hitTest(20, 120)).toBeNull();
  });

  it('NEGATIVE — detached: nothing drawn, no hit, no axis label', () => {
    const p = attach(new TvcDrawingsPrimitive(data()));
    p.detached();
    const rec = recorder();
    drawAll(p, rec);
    expect(rec.use).not.toHaveBeenCalled();
    expect(p.hitTest(300, 50)).toBeNull();
    expect(p.priceAxisViews()).toEqual([]);
  });
});

/* ── refix 2026-12-07 #2 — on the REAL engine (lightweight-charts 4.2.3; jsdom has no canvas, so only matchMedia and
 * getContext are stubbed — the time scale is the library's own). Pounce, REKR 5m ~02:50 ET: the "Mon 12-07" label sat
 * at x ≈ 4 px (on the logo), no dashed line and no 🌙 shade where the overnight bars start. ── */
describe('tvc primitives on the real lightweight-charts time scale (refix 2026-12-07)', () => {
  const W = 600, HT = 300, SEC = 300;
  let mm: unknown, gc: unknown;
  beforeAll(() => {
    mm = (window as any).matchMedia;
    gc = HTMLCanvasElement.prototype.getContext;
    (window as any).matchMedia = (q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {},
      addListener() {}, removeListener() {} });
    (HTMLCanvasElement.prototype as any).getContext = () => null;
  });
  afterAll(() => {
    (window as any).matchMedia = mm;
    (HTMLCanvasElement.prototype as any).getContext = gc;
  });

  /* REKR-shaped: 120 bars — Fri 12-04 pre 0–27, regular 28–103, after-hours 104–113, then Sun 12-06 20:00 🌙 114–119
   * (trade date Mon 12-07). == the served payload's tvcShadeRuns / tvcDaySeps (scratchpad rekr.json). */
  const rekr = (): TvcBar[] => {
    const out: TvcBar[] = [];
    const add = (d: number, hh: number, mm0: number, k: number, s: TvcBar['s']) => {
      for (let i = 0; i < k; i++) out.push(bar(at(d, hh, mm0) + i * SEC, s));
    };
    add(4, 4, 0, 28, 'pre');
    add(4, 9, 30, 76, null);
    add(4, 16, 0, 10, 'ah');
    add(6, 20, 0, 6, 'on');
    return out;
  };
  const timesOf = (bars: TvcBar[]) => bars.map((b) => tvcDisplayTime(b, SEC, '5m'));

  function mountChart(bars: TvcBar[], o: { earlier?: number[]; gap?: number } = {}) {
    const el = document.createElement('div');
    document.body.appendChild(el);
    const c: IChartApi = createChart(el, { width: W, height: HT, timeScale: { rightOffset: o.gap ?? 12 } });
    const candles: ISeriesApi<'Candlestick', Time> = c.addCandlestickSeries();
    const times = timesOf(bars);
    candles.setData(bars.map((b, i) => ({ time: times[i] as Time, open: b.o, high: b.h, low: b.l, close: b.c })));
    if (o.earlier) {
      // an indicator line carrying whitespace times BEFORE the first candle — the "union of series" suspect
      const line = c.addLineSeries();
      line.setData([...o.earlier.map((t) => ({ time: t as Time })), ...times.map((t) => ({ time: t as Time, value: 1 }))]);
    }
    const r = tvcInitialRange(bars.length, 120, o.gap ?? 12);
    if (r) c.timeScale().setVisibleLogicalRange({ from: r.from as Logical, to: r.to as Logical });
    const sess = new TvcSessionsPrimitive();
    const drw = new TvcDrawingsPrimitive();
    candles.attachPrimitive(sess);
    candles.attachPrimitive(drw);
    return { c, candles, sess, drw, times, el };
  }
  const candleX = (c: IChartApi, t: number) => c.timeScale().timeToCoordinate(t as Time)!;

  it('PROOF — the engine answers 0 for a half-bar logical; a whole bar is a real x', () => {
    const { c } = mountChart(rekr());
    const ts = c.timeScale();
    expect(ts.logicalToCoordinate(113.5 as Logical)).toBe(0);                   // the bug: every half-bar edge → x 0
    expect(ts.logicalToCoordinate(114 as Logical)).toBeGreaterThan(100);
    c.remove();
  });

  it('REKR 5m: the runs / day line equal the served payload\'s; the 🌙 shade, the dashed line and "Mon 12-07" sit AT the overnight candles', () => {
    const bars = rekr();
    expect(tvcShadeRuns(bars)).toEqual([{ from: 0, to: 27, kind: 'pre' }, { from: 104, to: 113, kind: 'ah' }, { from: 114, to: 119, kind: 'on' }]);
    expect(tvcDaySeps(bars, 20)).toEqual([{ at: 114, label: 'Mon 12-07' }]);
    const { c, sess, times } = mountChart(bars);
    sess.setData({ bars, times, rollHour: 20, splits: [], cuts: [] });
    const x113 = candleX(c, times[113]), x114 = candleX(c, times[114]), x119 = candleX(c, times[119]);
    const sp = x114 - x113;
    expect(sp).toBeGreaterThan(1);
    const mid = (x113 + x114) / 2;
    expect(mid).toBeGreaterThan(100);                                          // far from the logo corner
    // shades
    const sh = recorder(W, HT);
    sess.paneViews()[0].renderer()!.draw(sh.target);
    const on = sh.ops.find((o) => o.op === 'fillRect' && o.style === TVC_SHADE_TONES.on)!;
    expect(on.args[0]).toBe(Math.round(mid));
    expect(on.args[0] + on.args[2]).toBe(Math.round(x119 + sp / 2));
    const ah = sh.ops.find((o) => o.op === 'fillRect' && o.style === TVC_SHADE_TONES.ah)!;
    expect(ah.args[0] + ah.args[2]).toBe(Math.round(mid));                     // after-hours ends where 🌙 starts
    // the dashed line + its label at the pane bottom (2026-12-07 rule kept)
    const mk = recorder(W, HT);
    sess.paneViews()[1].renderer()!.draw(mk.target);
    const line = mk.ops.find((o) => o.op === 'moveTo')!;
    expect(line.args[0]).toBe(Math.round(mid) + 0.5);
    const lab = mk.ops.find((o) => o.op === 'text:Mon 12-07')!;
    expect(lab.args[0]).toBe(Math.round(mid + 4));
    expect(lab.args[0]).toBeGreaterThan(20);                                   // NOT the x ≈ 4 of the bug
    expect(lab.args[1]).toBeGreaterThan(HT - 20);
    c.remove();
  });

  it('NEGATIVE — an indicator with warm-up whitespace BEFORE the first candle: bar i ≠ logical i, the marks still sit at the candles', () => {
    const bars = rekr();
    const first = timesOf(bars)[0];
    const { c, sess, times } = mountChart(bars, { earlier: [first - 3 * SEC, first - 2 * SEC, first - SEC] });
    expect(c.timeScale().logicalToCoordinate(114 as Logical)).not.toBe(candleX(c, times[114]));   // logical is off by 3
    sess.setData({ bars, times, rollHour: 20, splits: [], cuts: [] });
    const mk = recorder(W, HT);
    sess.paneViews()[1].renderer()!.draw(mk.target);
    const mid = (candleX(c, times[113]) + candleX(c, times[114])) / 2;
    expect(mk.ops.find((o) => o.op === 'moveTo')!.args[0]).toBe(Math.round(mid) + 0.5);
    c.remove();
  });

  it('NEGATIVE — a history page prepended: the line follows its candle (now bar 154)', () => {
    const bars = rekr();
    const page = Array.from({ length: 40 }, (_, k) => bar(at(3, 9, 30) + k * SEC, null));
    const all = [...page, ...bars];
    const { c, candles, sess } = mountChart(bars);
    const times = timesOf(all);
    candles.setData(all.map((b, i) => ({ time: times[i] as Time, open: b.o, high: b.h, low: b.l, close: b.c })));
    sess.setData({ bars: all, times, rollHour: 20, splits: [], cuts: [] });
    expect(sess.seps.map((s) => s.at)).toEqual([40, 154]);
    const mk = recorder(W, HT);
    sess.paneViews()[1].renderer()!.draw(mk.target);
    const xs = mk.ops.filter((o) => o.op === 'moveTo').map((o) => o.args[0]);
    expect(xs).toContain(Math.round((candleX(c, times[153]) + candleX(c, times[154])) / 2) + 0.5);
    c.remove();
  });

  it('NEGATIVE — the right gap: a drawing anchor 3 bars past the last candle and one between two bars land in bar spacings, never at 0', () => {
    const bars = rekr();
    const { c, drw, times } = mountChart(bars, { gap: 12 });
    const last = bars[bars.length - 1];
    drw.setData({ items: [{ id: 't', kind: 'trend', a: { t: bars[100].t + SEC / 2, p: 1 }, b: { t: last.t + 3 * SEC, p: 1 }, color: '#fff' }],
      selected: null, rubber: null, bars, barSec: SEC, times });
    const conv = drw.conv()!;
    const sp = candleX(c, times[101]) - candleX(c, times[100]);
    expect(conv.toX(last.t + 3 * SEC)).toBeCloseTo(candleX(c, times[119]) + 3 * sp, 6);
    expect(conv.toX(bars[100].t + SEC / 2)).toBeCloseTo(candleX(c, times[100]) + sp / 2, 6);
    expect(conv.toX(bars[100].t + SEC / 2)).not.toBe(0);
    c.remove();
  });

  it('NEGATIVE — a frame switch 5m → 1h → 5m: marks still holding the OLD frame draw nothing (no stray line at x 0); the new frame\'s are right', () => {
    const bars = rekr();
    const { c, candles, sess, times } = mountChart(bars);
    sess.setData({ bars, times, rollHour: 20, splits: [], cuts: [] });
    const h1 = Array.from({ length: 30 }, (_, k) => bar(at(3, 4, 0) + k * 3600, k >= 26 ? 'on' : null));
    const t1 = h1.map((b) => tvcDisplayTime(b, 3600, '1h'));
    candles.setData(h1.map((b, i) => ({ time: t1[i] as Time, open: b.o, high: b.h, low: b.l, close: b.c })));
    const stale = recorder(W, HT);
    drawAll(sess, stale);                                                      // primitive still on the 5m bars
    expect(stale.ops.filter((o) => o.op === 'moveTo' || (o.op === 'fillRect' && o.style !== TVC_DIVIDER))).toEqual([]);
    sess.setData({ bars: h1, times: t1, rollHour: 20, splits: [], cuts: [] });
    const r1 = recorder(W, HT);
    sess.paneViews()[0].renderer()!.draw(r1.target);
    const on1 = r1.ops.find((o) => o.style === TVC_SHADE_TONES.on)!;
    expect(on1.args[0]).toBe(Math.round((candleX(c, t1[25]) + candleX(c, t1[26])) / 2));
    candles.setData(bars.map((b, i) => ({ time: times[i] as Time, open: b.o, high: b.h, low: b.l, close: b.c })));
    sess.setData({ bars, times, rollHour: 20, splits: [], cuts: [] });
    const r5 = recorder(W, HT);
    sess.paneViews()[1].renderer()!.draw(r5.target);
    expect(r5.ops.find((o) => o.op === 'moveTo')!.args[0]).toBe(Math.round((candleX(c, times[113]) + candleX(c, times[114])) / 2) + 0.5);
    c.remove();
  });

  it('NEGATIVE — no bars: nothing drawn, nothing thrown; times of another length than the bars → nothing', () => {
    const { c, sess, drw, times } = mountChart(rekr());
    sess.setData({ bars: [], times: [], rollHour: 20, splits: [], cuts: [] });
    const rec = recorder(W, HT);
    drawAll(sess, rec);
    expect(rec.ops).toEqual([]);
    expect(tvcBarXMapper(c, 0, [])(0)).toBeNull();
    const bars = rekr();
    sess.setData({ bars, times: times.slice(1), rollHour: 20, splits: [], cuts: [] });
    const rec2 = recorder(W, HT);
    drawAll(sess, rec2);
    expect(rec2.ops.filter((o) => o.op === 'moveTo' || o.op === 'fillRect')).toEqual([]);
    drw.setData({ items: [], selected: null, rubber: null, bars: [], barSec: SEC, times: [] });
    expect(drw.hitTest(10, 10)).toBeNull();
    c.remove();
  });
});

describe('tvcLevelsPrimitive [relayed; C2, C9] 12-07', () => {
  const W = 600, H = 300, PB = 0.2, REGION = H * (1 - PB);      // the price region: 240 px
  type Path = { op: string; args: number[] }[];
  type Rec = { kind: 'stroke' | 'fill' | 'text'; path: Path; style: string; dash: number[]; text?: string; font?: string; args?: number[] };

  /** A media-space recorder that keeps each path with the stroke / fill that ends it. */
  function media(width = W, height = H) {
    const out: Rec[] = [];
    const dashes: number[][] = [];
    let path: Path = [];
    let dash: number[] = [];
    const ctx: any = {
      fillStyle: '', strokeStyle: '', lineWidth: 1, font: '', textBaseline: '', globalAlpha: 1,
      save() {}, restore() {}, closePath() {},
      beginPath: () => { path = []; },
      moveTo: (...a: number[]) => path.push({ op: 'moveTo', args: a }),
      lineTo: (...a: number[]) => path.push({ op: 'lineTo', args: a }),
      arcTo: (...a: number[]) => path.push({ op: 'arcTo', args: a }),
      arc: (...a: number[]) => path.push({ op: 'arc', args: a }),
      setLineDash: (d: number[]) => { dash = [...d]; dashes.push([...d]); },
      stroke: () => out.push({ kind: 'stroke', path: [...path], style: ctx.strokeStyle, dash }),
      fill: () => out.push({ kind: 'fill', path: [...path], style: ctx.fillStyle, dash }),
      fillText: (t: string, ...a: number[]) => out.push({ kind: 'text', path: [], style: ctx.fillStyle, dash, text: t, font: ctx.font, args: a }),
      measureText: (t: string) => ({ width: t.length * 6 }),
    };
    const use = vi.fn((cb: any) => cb({ context: ctx, mediaSize: { width, height } }));
    const r = {
      out, dashes, use, target: { useMediaCoordinateSpace: use } as any,
      /** level lines: a stroke straight across the pane */
      lines: () => out.filter((o) => o.kind === 'stroke' && o.path.length === 2 && o.path[0].args[0] === 0 && o.path[1].args[0] === width),
      /** leader elbows: moveTo + two lineTo */
      leaders: () => out.filter((o) => o.kind === 'stroke' && o.path.length === 3),
      /** plates: a filled rounded rect → { top, bottom, centre } from its first arcTo */
      plates: () => out.filter((o) => o.kind === 'fill' && o.path.some((x) => x.op === 'arcTo')).map((o) => {
        const a = o.path.find((x) => x.op === 'arcTo')!.args;
        return { top: a[1], bottom: a[3], centre: (a[1] + a[3]) / 2, style: o.style };
      }),
      texts: () => out.filter((o) => o.kind === 'text'),
    };
    return r;
  }
  const L = (o: Partial<TvcLevel> & { price: number }): TvcLevel =>
    ({ side: 'entry', label: `TRIGGER ${o.price}`, color: '#22c55e', dashed: false, ctx: false, ...o });
  function prim(levels: TvcLevel[], priceBottom = PB, toY: (p: number) => number | null = (p) => p) {
    const p = new TvcLevelsPrimitive();
    p.attached({ chart: {}, series: { priceToCoordinate: toY }, requestUpdate: () => {} } as any);
    p.setData({ levels, priceBottom });
    return p;
  }
  /** Draw and check the rule of the whole file: no plate rectangle ever reaches below the price region. */
  function draw(p: TvcLevelsPrimitive, height = H, region = REGION) {
    const r = media(W, height);
    for (const v of p.paneViews()) v.renderer()!.draw(r.target);
    for (const pl of r.plates()) expect(pl.bottom).toBeLessThanOrEqual(region);
    return r;
  }

  it('one line per level at priceToCoordinate; dashed → TVC_LEVEL_DASH, solid → []; each served label drawn once, verbatim, in PLAN_PLATE_FONT', () => {
    const entry = L({ price: 60, label: 'TRIGGER 3.61' });
    const stop = L({ side: 'stop', price: 200, label: 'STOP 3.40', color: '#ef4444', dashed: true });
    const p = prim([entry, stop]);
    expect(p.paneViews()[0].zOrder?.()).toBe('top');
    const r = draw(p);
    const lines = r.lines();
    expect(lines.map((l) => l.path[0].args[1])).toEqual([60, 200]);
    expect(lines.map((l) => l.style)).toEqual(['#22c55e', '#ef4444']);
    expect(lines[0].dash).toEqual([]);
    expect(lines[1].dash).toEqual([...TVC_LEVEL_DASH]);
    expect(r.dashes.at(-1)).toEqual([]);                                    // the dash is reset after the lines
    expect(r.texts().map((t) => t.text).sort()).toEqual(['STOP 3.40', 'TRIGGER 3.61']);
    for (const t of r.texts()) expect(t.font).toBe(PLAN_PLATE_FONT);
    expect(r.plates().map((x) => x.style).sort()).toEqual(['#22c55e', '#ef4444']);
  });

  it('[C2] a level at y = 0 → its line on row 0, its plate wholly inside (top ≥ PAD) with a leader; at y = 240 → plate bottom ≤ 240 − PAD', () => {
    const r = draw(prim([L({ price: 0, label: 'TRIGGER top' })]));
    expect(r.lines().map((l) => l.path[0].args[1])).toEqual([0]);
    expect(r.plates()).toHaveLength(1);
    expect(r.plates()[0].top).toBeGreaterThanOrEqual(PAD);
    expect(r.leaders()).toHaveLength(1);
    expect(r.leaders()[0].path[2].args[1]).toBe(0);                        // the leader ends ON the line
    const b = draw(prim([L({ side: 'stop', price: REGION, label: 'STOP low', color: '#ef4444', dashed: true })]));
    expect(b.lines().map((l) => l.path[0].args[1])).toEqual([REGION]);
    expect(b.plates()[0].bottom).toBeLessThanOrEqual(REGION - PAD);
    expect(b.leaders()).toHaveLength(1);
  });

  it('[C2] NEGATIVE — a level at y = −5 and one at y = 245 (on the volume rows) draw NOTHING: no line, no plate, no text', () => {
    const r = draw(prim([L({ price: -5, label: 'TRIGGER above' }), L({ side: 'stop', price: 245, label: 'STOP vol', dashed: true })]));
    expect(r.use).toHaveBeenCalledTimes(1);
    expect(r.out).toEqual([]);
    // beside a level that does fall: only that one
    const m = draw(prim([L({ price: -5, label: 'TRIGGER above' }), L({ price: 120, label: 'TRIGGER in' }), L({ side: 'stop', price: 245, label: 'STOP vol' })]));
    expect(m.lines()).toHaveLength(1);
    expect(m.texts().map((t) => t.text)).toEqual(['TRIGGER in']);
    expect(m.plates()).toHaveLength(1);
  });

  it('[C9] two pairs one pixel apart → four plates, centres ≥ BOX_H + GAP apart, a leader per displaced plate, each label once', () => {
    const lv = [
      L({ price: 100, label: 'TRIGGER 3.61' }), L({ side: 'stop', price: 180, label: 'STOP 3.40', color: '#ef4444', dashed: true }),
      L({ price: 101, label: 'TRIGGER 3.60' }), L({ side: 'stop', price: 181, label: 'STOP 3.39', color: '#ef4444', dashed: true }),
    ];
    const r = draw(prim(lv));
    expect(r.lines()).toHaveLength(4);
    const plates = r.plates().sort((a, b) => a.centre - b.centre);
    expect(plates).toHaveLength(4);
    for (let i = 1; i < plates.length; i += 1) expect(plates[i].centre - plates[i - 1].centre).toBeGreaterThanOrEqual(BOX_H + GAP);
    expect(r.leaders()).toHaveLength(4);                                    // every plate of a 1 px pair had to move
    expect(r.texts().map((t) => t.text).sort()).toEqual(['STOP 3.39', 'STOP 3.40', 'TRIGGER 3.60', 'TRIGGER 3.61']);
  });

  it('[C9] the engine is handed one key per level (two pairs never share one) and the price region as its height', () => {
    const spy = vi.mocked(layoutPlanLabels);
    spy.mockClear();
    draw(prim([L({ price: 100 }), L({ side: 'stop', price: 180 }), L({ price: 101 }), L({ side: 'stop', price: 181 })]));
    expect(spy).toHaveBeenCalledTimes(1);
    const [items, opts] = spy.mock.calls[0];
    const keys = (items ?? []).map((i) => i.key);
    expect(new Set(keys).size).toBe(4);
    expect(opts).toEqual({ height: REGION });
  });

  it('a region too short for four plates → fewer plates than lines, the stops survive before any entry; every line still drawn', () => {
    // priceBottom 0.85 → a 45 px region: room for two plates
    const lv = [
      L({ price: 5, label: 'TRIGGER a' }), L({ side: 'stop', price: 15, label: 'STOP a', color: '#ef4444' }),
      L({ price: 25, label: 'TRIGGER b' }), L({ side: 'stop', price: 35, label: 'STOP b', color: '#ef4444' }),
    ];
    const r = draw(prim(lv, 0.85), H, H * 0.15);
    expect(r.lines()).toHaveLength(4);
    expect(r.plates().length).toBeLessThan(4);
    expect(r.texts().map((t) => t.text).sort()).toEqual(['STOP a', 'STOP b']);
    // one plate of room → one stop, never an entry
    const one = draw(prim(lv, 0.9), H, H * 0.1);
    expect(one.lines()).toHaveLength(3);                                    // y 35 is under a 30 px region
    expect(one.texts().map((t) => t.text)).toHaveLength(1);
    expect(String(one.texts()[0].text).startsWith('STOP')).toBe(true);
  });

  it.each([NaN, 1, -1, Infinity])('priceBottom %s → the whole pane is the price region (no throw)', (pb) => {
    const r = draw(prim([L({ price: 280, label: 'TRIGGER low' })], pb), H, H);
    expect(r.lines()).toHaveLength(1);
    expect(r.texts().map((t) => t.text)).toEqual(['TRIGGER low']);
  });

  it('NEGATIVE — a null (or NaN) coordinate → that level draws nothing', () => {
    const r = draw(prim([L({ price: 50, label: 'TRIGGER gone' }), L({ price: 70, label: 'TRIGGER nan' }), L({ price: 90, label: 'TRIGGER here' })],
      PB, (p) => (p === 50 ? null : p === 70 ? NaN : p)));
    expect(r.lines().map((l) => l.path[0].args[1])).toEqual([90]);
    expect(r.texts().map((t) => t.text)).toEqual(['TRIGGER here']);
  });

  it('NEGATIVE — not attached (or detached) → no draw, no throw; levels [] → no canvas call', () => {
    const p = new TvcLevelsPrimitive();
    p.setData({ levels: [L({ price: 50 })], priceBottom: PB });
    const r = media();
    expect(() => { for (const v of p.paneViews()) v.renderer()!.draw(r.target); }).not.toThrow();
    expect(r.use).not.toHaveBeenCalled();
    const q = prim([L({ price: 50 })]);
    q.detached();
    for (const v of q.paneViews()) v.renderer()!.draw(r.target);
    expect(r.use).not.toHaveBeenCalled();
    const e = prim([]);
    for (const v of e.paneViews()) v.renderer()!.draw(r.target);
    expect(r.use).not.toHaveBeenCalled();
    expect(new TvcLevelsPrimitive().data).toEqual({ levels: [], priceBottom: 0 });
  });

  it('setData asks the chart for a redraw', () => {
    const p = new TvcLevelsPrimitive();
    const requestUpdate = vi.fn();
    p.attached({ chart: {}, series: { priceToCoordinate: (x: number) => x }, requestUpdate } as any);
    p.setData({ levels: [L({ price: 50 })], priceBottom: PB });
    expect(requestUpdate).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE — not selectable, nothing on the price axis: no hitTest, no priceAxisViews', () => {
    const p = prim([L({ price: 50 })]) as any;
    expect(p.hitTest).toBeUndefined();
    expect(p.priceAxisViews?.() ?? []).toEqual([]);
  });

  it('NEGATIVE — source: no fillText of its own, no typed plate size / font / gap; it imports the ONE engine and painter', async () => {
    const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const fs: any = mod?.default || mod;
    const root = (globalThis as any).process?.cwd?.() || '.';
    const src: string = fs.readFileSync(`${root}/src/components/tvcLevelsPrimitive.ts`, 'utf8');
    const code = src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/[^\n]*/g, '');
    expect(code).not.toMatch(/fillText\(/);
    expect(code).not.toMatch(/\d+px/);
    expect(code).not.toMatch(/\bfont\s*=\s*['"`]/);
    // the only number literals in the code are 0 and 1 (the price-region bounds and the 1 px line)
    const nums = Array.from(code.matchAll(/(?<![\w.])(\d+(?:\.\d+)?)(?![\w])/g), (m) => m[1]);
    expect(new Set(nums)).toEqual(new Set(['0', '1']));
    expect(code).toMatch(/import \{[^}]*layoutPlanLabels[^}]*\} from '\.\.\/lib\/labelLayout'/);
    expect(code).toMatch(/import \{[^}]*drawPlanPlates[^}]*\} from '\.\/planLabelsPrimitive'/);
    expect(code).toMatch(/PLAN_PLATE_FONT/);
  });
});
