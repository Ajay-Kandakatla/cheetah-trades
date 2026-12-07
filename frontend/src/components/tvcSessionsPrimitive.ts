/* ⇄ TV-style chart — the sessions primitive (2026-12-06, spec tvchart rev 2 §3.5, package fe-chart).
 *
 * Ajay 2026-12-06: "Since we have full night trading enabled.. Can you actually use Traderview charts please."
 *
 * On the candle series, in the sessionsPrimitive.ts / zoneBandsPrimitive.ts shape:
 *   zOrder 'bottom' → the served session runs shaded, three tones (🌙 overnight the darkest, then after-hours, then
 *                     pre-market), full pane height;
 *   zOrder 'top'    → a dashed line + its "Mon 12-07" label at the first bar of every trade date after the first
 *                     (tvcDaySeps; none on the 1D frame), a 🔀 line at the first bar whose trade date is on or after each served split's date
 *                     (no such bar yet → no line; the served note still says it), and the pane dividers at `cuts`.
 * Bar indexes become pixels INSIDE draw() through the chart's own time scale, so a pan or a zoom re-places everything.
 * Holds no state beyond what it was handed; the geometry is the lib's (lib/tvcBars.ts). Computes no price.
 *
 * Refix 2026-12-07 #2 (display only): every shade, day line, label and 🔀 line drew at x ≈ 0 on pounce (REKR 5m: the
 * "Mon 12-07" label on the lightweight-charts logo, no line / no 🌙 shade where the overnight bars start). Cause: the
 * marks ask for HALF-bar edges (113.5) and lightweight-charts 4.2.3's `logicalToCoordinate` answers 0 for any
 * non-integer logical. Now `tvcBarXMapper`: a WHOLE bar → x by its display TIME (`timeToCoordinate`, so an extra time
 * point of another series can never shift it), the half → bar spacings (lib tvcPosToX). Also used by the drawings. */
import type {
  IChartApiBase,
  ISeriesPrimitive,
  ISeriesPrimitivePaneRenderer,
  ISeriesPrimitivePaneView,
  Logical,
  SeriesAttachedParameter,
  Time,
} from 'lightweight-charts';
import type { CanvasRenderingTarget2D } from 'fancy-canvas';
import { GGRC_SEP, GGRC_SHADE, GGRC_TEXT } from '../lib/ggRunChart';
import {
  tvcDaySeps, tvcPosToX, tvcShadeRuns, tvcTradeDate,
  type TvcBar, type TvcDaySep, type TvcShade, type TvcSplit,
} from '../lib/tvcBars';

/** DRAWING — MINE: three tones of the house grey; 🌙 the darkest, pre-market the lightest, after-hours = the house shade. */
export const TVC_SHADE_TONES: Record<TvcShade['kind'], string> = {
  on: 'rgba(148,163,184,0.22)',
  ah: GGRC_SHADE,
  pre: 'rgba(148,163,184,0.08)',
};
export const TVC_SPLIT_LINE = 'rgba(251,191,36,0.8)';   // DRAWING — MINE: the 🔀 line
export const TVC_DIVIDER = 'rgba(148,163,184,0.2)';     // DRAWING — = GgRunChart's BORDER
const LABEL_PX = 11;                                     // DRAWING — the axis font size
const LABEL_PAD = 4;                                     // DRAWING
const DASH = 4;                                          // DRAWING

/** `daily` (the 1D frame) → no day lines: every daily bar is its own trade date, so a line per candle says nothing
 *  (refix 2026-12-06). Shade runs are already empty on 1D (no `s`); the 🔀 marks and the pane dividers still draw. */
export type TvcSessionsData = {
  bars: ReadonlyArray<TvcBar>; rollHour: number; splits: ReadonlyArray<TvcSplit>; cuts: ReadonlyArray<number>; daily?: boolean;
  /** The candles' display times (tvcDisplayTime), one per bar — the chart hands them; absent → bar i = logical i. */
  times?: ReadonlyArray<number>;
};
export type TvcSplitMark = { at: number; label: string };

/** The first bar whose trade date is on or after each split's date; a split with no such bar yet → no mark. */
export function tvcSplitMarks(bars: ReadonlyArray<TvcBar>, splits: ReadonlyArray<TvcSplit>, rollHour: number): TvcSplitMark[] {
  const out: TvcSplitMark[] = [];
  if (!bars.length) return out;
  const dates = bars.map((b) => tvcTradeDate(b.x, rollHour));
  for (const s of splits) {
    if (typeof s.date !== 'string' || !s.date) continue;
    const at = dates.findIndex((d) => d >= s.date);
    if (at >= 0) out.push({ at, label: '🔀' });
  }
  return out;
}

export type ToX = (pos: number) => number | null;

/** A bar POSITION (bar index, half-bar edge, fraction) → x through the chart's own time scale (refix 2026-12-07).
 *  A whole bar j → `timeToCoordinate(times[j])` (the candle's own time; null when the engine does not hold it — a stale
 *  mark after a frame switch draws nothing); no `times` → `logicalToCoordinate(j)`. `times` of another length than the
 *  bars → nothing (never a mark on the wrong candle). The spacing = x(logical 1) − x(logical 0): WHOLE logicals, which
 *  the engine answers for any index. The rest is tvcPosToX. */
export function tvcBarXMapper(chart: IChartApiBase<Time>, n: number, times?: ReadonlyArray<number>): ToX {
  if (times && times.length !== n) return () => null;
  const ts = chart.timeScale();
  const l0 = ts.logicalToCoordinate(0 as Logical), l1 = ts.logicalToCoordinate(1 as Logical);
  const spacing = l0 != null && l1 != null ? l1 - l0 : null;
  const barX = times
    ? (j: number) => ts.timeToCoordinate(times[j] as Time)
    : (j: number) => ts.logicalToCoordinate(j as Logical);
  return (pos: number) => tvcPosToX(pos, n, barX, spacing);
}

type Scope = {
  context: CanvasRenderingContext2D;
  bitmapSize: { width: number; height: number };
  horizontalPixelRatio: number;
  verticalPixelRatio: number;
};

class ShadeRenderer implements ISeriesPrimitivePaneRenderer {
  constructor(private readonly owner: TvcSessionsPrimitive) {}

  draw(target: CanvasRenderingTarget2D): void {
    const toX = this.owner.toX();
    const runs = this.owner.runs;
    if (!toX || !runs.length) return;
    target.useBitmapCoordinateSpace((scope: Scope) => {
      const { context: ctx, bitmapSize, horizontalPixelRatio: hpr } = scope;
      for (const r of runs) {
        const a = toX(r.from - 0.5);
        const b = toX(r.to + 0.5);
        if (a == null || b == null) continue;
        const x0 = Math.round(Math.min(a, b) * hpr);
        const x1 = Math.round(Math.max(a, b) * hpr);
        if (x1 < 0 || x0 > bitmapSize.width) continue;
        ctx.fillStyle = TVC_SHADE_TONES[r.kind];
        ctx.fillRect(x0, 0, Math.max(1, x1 - x0), bitmapSize.height);
      }
    });
  }
}

class MarksRenderer implements ISeriesPrimitivePaneRenderer {
  constructor(private readonly owner: TvcSessionsPrimitive) {}

  draw(target: CanvasRenderingTarget2D): void {
    const toX = this.owner.toX();
    if (!toX) return;
    const seps = this.owner.seps;
    const splits = this.owner.splitMarks;
    const cuts = this.owner.data.cuts;
    if (!seps.length && !splits.length && !cuts.length) return;
    target.useBitmapCoordinateSpace((scope: Scope) => {
      const { context: ctx, bitmapSize, horizontalPixelRatio: hpr, verticalPixelRatio: vpr } = scope;
      const lw = Math.max(1, Math.round(hpr));
      const vline = (x: number) => {
        const px = Math.round(x * hpr) + (lw % 2 ? 0.5 : 0);
        ctx.beginPath();
        ctx.moveTo(px, 0);
        ctx.lineTo(px, bitmapSize.height);
        ctx.stroke();
      };
      ctx.save();
      ctx.lineWidth = lw;
      // the pane dividers (RSI / MACD sub-scales)
      ctx.fillStyle = TVC_DIVIDER;
      for (const c of cuts) {
        if (!Number.isFinite(c)) continue;
        ctx.fillRect(0, Math.round(c * bitmapSize.height), bitmapSize.width, lw);
      }
      // the day lines + labels
      ctx.strokeStyle = GGRC_SEP;
      ctx.setLineDash([DASH * hpr, DASH * hpr]);
      const placed: { x: number; label: string }[] = [];
      for (const s of seps) {
        const x = toX(s.at - 0.5);
        if (x == null) continue;
        vline(x);
        placed.push({ x, label: s.label });
      }
      ctx.setLineDash([]);
      // the 🔀 lines
      ctx.strokeStyle = TVC_SPLIT_LINE;
      for (const m of splits) {
        const x = toX(m.at - 0.5);
        if (x == null) continue;
        vline(x);
        placed.push({ x, label: m.label });
      }
      ctx.fillStyle = GGRC_TEXT;
      ctx.font = `${Math.round(LABEL_PX * vpr)}px sans-serif`;
      // 2026-12-07 — labels sit at the pane's BOTTOM edge: the readout (the chart stylesheet .tvc-readout, top: 2px) owns the
      // top-left, and a top label printed under it (Ajay: "Text is overlapping in few places like this").
      ctx.textBaseline = 'bottom';
      const labelY = bitmapSize.height - Math.round(LABEL_PAD * vpr);
      let prevEnd = -Infinity;
      for (const p of placed.sort((a, b) => a.x - b.x)) {
        const bx = Math.round((p.x + LABEL_PAD) * hpr);
        if (bx < prevEnd) continue;                        // never two labels on top of each other
        ctx.fillText(p.label, bx, labelY);
        prevEnd = bx + ctx.measureText(p.label).width;
      }
      ctx.restore();
    });
  }
}

class ShadeView implements ISeriesPrimitivePaneView {
  constructor(private readonly owner: TvcSessionsPrimitive) {}
  zOrder(): 'bottom' { return 'bottom'; }
  renderer(): ISeriesPrimitivePaneRenderer { return new ShadeRenderer(this.owner); }
}

class MarksView implements ISeriesPrimitivePaneView {
  constructor(private readonly owner: TvcSessionsPrimitive) {}
  zOrder(): 'top' { return 'top'; }
  renderer(): ISeriesPrimitivePaneRenderer { return new MarksRenderer(this.owner); }
}

export class TvcSessionsPrimitive implements ISeriesPrimitive<Time> {
  data: TvcSessionsData;
  runs: TvcShade[] = [];
  seps: TvcDaySep[] = [];
  splitMarks: TvcSplitMark[] = [];
  chart: IChartApiBase<Time> | null = null;
  private readonly views: ISeriesPrimitivePaneView[];
  private requestUpdate?: () => void;

  constructor(data?: TvcSessionsData) {
    this.data = { bars: [], rollHour: 0, splits: [], cuts: [] };   // no bars → the roll hour is never read; the SERVED roll_hour arrives with setData
    this.views = [new ShadeView(this), new MarksView(this)];
    if (data) this.setData(data);
  }

  attached(param: SeriesAttachedParameter<Time>): void {
    this.chart = param.chart;
    this.requestUpdate = param.requestUpdate;
  }

  detached(): void {
    this.chart = null;
    this.requestUpdate = undefined;
  }

  paneViews(): readonly ISeriesPrimitivePaneView[] {
    return this.views;
  }

  /** A bar position → x, asked at draw time (tvcBarXMapper); null when not attached. */
  toX(): ToX | null {
    const chart = this.chart;
    if (!chart) return null;
    return tvcBarXMapper(chart, this.data.bars.length, this.data.times);
  }

  setData(data: TvcSessionsData): void {
    this.data = data;
    this.runs = tvcShadeRuns(data.bars);
    this.seps = data.daily ? [] : tvcDaySeps(data.bars, data.rollHour);
    this.splitMarks = tvcSplitMarks(data.bars, data.splits, data.rollHour);
    this.requestUpdate?.();
  }
}
