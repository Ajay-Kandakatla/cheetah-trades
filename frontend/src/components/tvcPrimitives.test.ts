/* ⇄ The two primitives of the TV-style chart (2026-12-06, spec tvchart rev 2 §3.5 / §4 WP fe-chart).
 * Ajay 2026-12-06: "Since we have full night trading enabled.." — the 🌙 / pre / after shading, day lines, 🔀 marks,
 * pane dividers; his lines with hit-testing and the hline price on the axis. A recording canvas stands in for jsdom's
 * missing one; the chart's scales are stubs (logical l → x = 10·l, price p → y = p). */
import { describe, expect, it, vi } from 'vitest';
import {
  TVC_DIVIDER, TVC_SHADE_TONES, TVC_SPLIT_LINE, TvcSessionsPrimitive, tvcSplitMarks,
} from './tvcSessionsPrimitive';
import { TvcDrawingsPrimitive } from './tvcDrawingsPrimitive';
import type { TvcBar, TvcSplit } from '../lib/tvcBars';
import { TVC_HIT_PX, type TvcDrawing } from '../lib/tvcDrawings';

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
