/* ⇄ TV-style chart — his lines (2026-12-06, spec tvchart rev 2 §3.5, package fe-chart).
 *
 * Ajay 2026-12-06: "I will add the indicators manually." — and the horizontal / trend lines he draws himself.
 *
 * On the candle series, in the zoneBandsPrimitive.ts shape: every drawing it is handed (the chart hands it
 * `tvcDrawShown(set, served basis)` — a set drawn on another share count is never handed, never rescaled), the selected
 * one thicker, the rubber line of a trend being placed, an hline's price on the price axis (`priceAxisViews`) and
 * `hitTest` → `externalId` = the drawing id (the chart reads it back as `hoveredObjectId`).
 * Anchors are bar START epoch seconds + price → x through `tvcLogicalOf` and the chart's own time scale, y through the
 * series' own price scale, both inside draw(). Holds no state beyond what it was handed.
 *
 * Refix 2026-12-07 #2 (display only): an anchor between two bars / past the last bar (a fractional logical — e.g. a line
 * drawn on 5m seen on 1h, or in the right gap) drew at x = 0 (lightweight-charts 4.2.3 `logicalToCoordinate` answers 0
 * for a non-integer logical). x now comes from the sessions primitive's `tvcBarXMapper`: whole bars by their TIME,
 * the fraction in bar spacings. */
import type {
  IChartApiBase,
  ISeriesApi,
  ISeriesPrimitive,
  ISeriesPrimitiveAxisView,
  ISeriesPrimitivePaneRenderer,
  ISeriesPrimitivePaneView,
  PrimitiveHoveredItem,
  SeriesAttachedParameter,
  SeriesType,
  Time,
} from 'lightweight-charts';
import type { CanvasRenderingTarget2D } from 'fancy-canvas';
import type { TvcBar } from '../lib/tvcBars';
import { tvcHit, tvcLogicalOf, type TvcDrawing } from '../lib/tvcDrawings';
import { tvcBarXMapper } from './tvcSessionsPrimitive';

const LINE_W = 1;          // DRAWING — a line
const LINE_W_SEL = 3;      // DRAWING — the selected line
const AXIS_TEXT = '#0f172a';   // DRAWING — dark text on the line's own colour

export type TvcDrawingsData = {
  items: ReadonlyArray<TvcDrawing>; selected: string | null; rubber: TvcDrawing | null;
  bars: ReadonlyArray<TvcBar>; barSec: number;
  /** The candles' display times, one per bar (see TvcSessionsData.times); absent → bar i = logical i. */
  times?: ReadonlyArray<number>;
};

type Scope = {
  context: CanvasRenderingContext2D;
  bitmapSize: { width: number; height: number };
  horizontalPixelRatio: number;
  verticalPixelRatio: number;
};

type Conv = { toX: (t: number) => number | null; toY: (p: number) => number | null };

class DrawRenderer implements ISeriesPrimitivePaneRenderer {
  constructor(private readonly owner: TvcDrawingsPrimitive) {}

  draw(target: CanvasRenderingTarget2D): void {
    const conv = this.owner.conv();
    const { items, rubber, selected } = this.owner.data;
    const all = rubber ? [...items, rubber] : [...items];
    if (!conv || !all.length) return;
    target.useBitmapCoordinateSpace((scope: Scope) => {
      const { context: ctx, bitmapSize, horizontalPixelRatio: hpr, verticalPixelRatio: vpr } = scope;
      ctx.save();
      for (const d of all) {
        const w = Math.max(1, Math.round((d.id === selected ? LINE_W_SEL : LINE_W) * hpr));
        ctx.strokeStyle = d.color;
        ctx.lineWidth = w;
        ctx.setLineDash(d === rubber ? [4 * hpr, 4 * hpr] : []);
        if (d.kind === 'hline') {
          const y = conv.toY(d.p);
          if (y == null) continue;
          const py = Math.round(y * vpr) + (w % 2 ? 0.5 : 0);
          ctx.beginPath();
          ctx.moveTo(0, py);
          ctx.lineTo(bitmapSize.width, py);
          ctx.stroke();
        } else {
          const xa = conv.toX(d.a.t), ya = conv.toY(d.a.p), xb = conv.toX(d.b.t), yb = conv.toY(d.b.p);
          if (xa == null || ya == null || xb == null || yb == null) continue;   // an anchor not loaded yet waits
          ctx.beginPath();
          ctx.moveTo(Math.round(xa * hpr), Math.round(ya * vpr));
          ctx.lineTo(Math.round(xb * hpr), Math.round(yb * vpr));
          ctx.stroke();
        }
      }
      ctx.restore();
    });
  }
}

class DrawView implements ISeriesPrimitivePaneView {
  constructor(private readonly owner: TvcDrawingsPrimitive) {}
  zOrder(): 'top' { return 'top'; }
  renderer(): ISeriesPrimitivePaneRenderer { return new DrawRenderer(this.owner); }
}

class HlineAxisView implements ISeriesPrimitiveAxisView {
  constructor(private readonly y: number, private readonly label: string, private readonly color: string) {}
  coordinate(): number { return this.y; }
  text(): string { return this.label; }
  textColor(): string { return AXIS_TEXT; }
  backColor(): string { return this.color; }
  visible(): boolean { return true; }
  tickVisible(): boolean { return true; }
}

export class TvcDrawingsPrimitive implements ISeriesPrimitive<Time> {
  data: TvcDrawingsData;
  chart: IChartApiBase<Time> | null = null;
  series: ISeriesApi<SeriesType, Time> | null = null;
  private readonly views: ISeriesPrimitivePaneView[];
  private requestUpdate?: () => void;

  constructor(data?: TvcDrawingsData) {
    this.data = data ?? { items: [], selected: null, rubber: null, bars: [], barSec: 0 };
    this.views = [new DrawView(this)];
  }

  attached(param: SeriesAttachedParameter<Time>): void {
    this.chart = param.chart;
    this.series = param.series as ISeriesApi<SeriesType, Time>;
    this.requestUpdate = param.requestUpdate;
  }

  detached(): void {
    this.chart = null;
    this.series = null;
    this.requestUpdate = undefined;
  }

  paneViews(): readonly ISeriesPrimitivePaneView[] {
    return this.views;
  }

  /** time → x and price → y through the chart's own scales; null when not attached. */
  conv(): Conv | null {
    const chart = this.chart, series = this.series;
    if (!chart || !series) return null;
    const { bars, barSec, times } = this.data;
    const xOf = tvcBarXMapper(chart, bars.length, times);
    return {
      toX: (t: number) => {
        const l = tvcLogicalOf(bars, t, barSec);
        return l == null ? null : xOf(l);
      },
      toY: (p: number) => series.priceToCoordinate(p),
    };
  }

  priceAxisViews(): readonly ISeriesPrimitiveAxisView[] {
    const series = this.series;
    if (!series) return [];
    const out: ISeriesPrimitiveAxisView[] = [];
    for (const d of this.data.items) {
      if (d.kind !== 'hline') continue;
      const y = series.priceToCoordinate(d.p);
      if (y == null) continue;
      let label: string;
      try { label = series.priceFormatter().format(d.p); } catch { label = String(d.p); }
      out.push(new HlineAxisView(y, label, d.color));
    }
    return out;
  }

  hitTest(x: number, y: number): PrimitiveHoveredItem | null {
    const conv = this.conv();
    if (!conv) return null;
    for (let i = this.data.items.length - 1; i >= 0; i -= 1) {
      const d = this.data.items[i];
      if (tvcHit(d, x, y, conv.toX, conv.toY)) return { externalId: d.id, zOrder: 'top', cursorStyle: 'pointer' };
    }
    return null;
  }

  setData(data: TvcDrawingsData): void {
    this.data = data;
    this.requestUpdate?.();
  }
}
