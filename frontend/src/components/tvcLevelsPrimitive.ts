/* ⇄ TV-style chart — the card's served entry / trigger and stop lines (2026-12-07, spec tvdefault rev 2 §3.5, package
 * fe-chart) [relayed; fixed: C2, C9].
 *
 * Ajay 2026-12-06: "Since we have full night trading enabled.. Can you actually use Traderview charts please."
 * Ajay 2026-12-07: "Can you default trading view on the top not the button on the chart itself the house button but on
 * the top. Also make it available on all Gajjals tabs and hide the gajjals audited tab.. Not using it"
 * Relayed (the main session's question 3, "Yes to all"): "can you make Gajjala trigger prices on this please?"
 *
 * On the candle series, in the tvcDrawingsPrimitive.ts shape: ONE pane view on top of the candles. Per level (the row's
 * served lines, picked by lib/tvcLevels.ts — never computed here): a line across the pane at the series' own price → y,
 * dashed by the House rule, and a plate carrying the SERVED label verbatim. The plates are placed by the app's ONE plate
 * engine (`layoutPlanLabels`) and painted by the ONE plate painter (`drawPlanPlates`, ZoneChart's plan plates) — never on
 * another plate, never outside the price region, a leader back to the line when a plate had to move.
 * A level whose y is off the price region (above the pane, or down on the volume / RSI / MACD rows) is DROPPED: the
 * engine answers a number for any price (lightweight-charts 4.2.3 `priceToCoordinate`), so a level is drawn only where it
 * falls, never pinned to an edge.
 * No priceAxisViews (the engine would print its own 2-decimal number, not the served text), no hitTest (not selectable,
 * not deletable — these are the card's lines, not his drawings). Display only. */
import type {
  ISeriesApi,
  ISeriesPrimitive,
  ISeriesPrimitivePaneRenderer,
  ISeriesPrimitivePaneView,
  SeriesAttachedParameter,
  SeriesType,
  Time,
} from 'lightweight-charts';
import type { CanvasRenderingTarget2D } from 'fancy-canvas';
import { layoutPlanLabels, type LabelInput } from '../lib/labelLayout';
import { TVC_LEVEL_DASH, TVC_LEVEL_PRIORITY, type TvcLevel } from '../lib/tvcLevels';
import { PLAN_PLATE_FONT, drawPlanPlates } from './planLabelsPrimitive';

const LINE_W = 1;          // DRAWING — a level line (the only local drawing constant)

export type TvcLevelsData = {
  levels: ReadonlyArray<TvcLevel>;
  /** `tvcPaneLayout(…).price.bottom` — the share of the pane under the price region (volume, RSI, MACD). */
  priceBottom: number;
};

type Scope = { context: CanvasRenderingContext2D; mediaSize: { width: number; height: number } };

/** The price region's height in media pixels: H × (1 − priceBottom); a priceBottom that is not finite or not in [0, 1)
 *  → the whole pane. Exported 2026-12-07 (spec tvvp §3.3) so the 📊 profile primitive uses the SAME rule. */
export function tvcRegionH(h: number, priceBottom: number): number {
  return Number.isFinite(priceBottom) && priceBottom >= 0 && priceBottom < 1 ? h * (1 - priceBottom) : h;
}

class LevelsRenderer implements ISeriesPrimitivePaneRenderer {
  constructor(private readonly owner: TvcLevelsPrimitive) {}

  draw(target: CanvasRenderingTarget2D): void {
    const series = this.owner.series;
    const { levels, priceBottom } = this.owner.data;
    if (!series || !levels.length) return;
    // MEDIA space: this draws text (planLabelsPrimitive.ts explains why).
    target.useMediaCoordinateSpace((scope: Scope) => {
      const ctx = scope.context;
      const { width, height } = scope.mediaSize;
      if (!(width > 0) || !(height > 0)) return;
      const regionH = tvcRegionH(height, priceBottom);
      const live: { l: TvcLevel; y: number; i: number }[] = [];
      levels.forEach((l, i) => {
        const y = series.priceToCoordinate(l.price);
        if (typeof y === 'number' && Number.isFinite(y) && y >= 0 && y <= regionH) live.push({ l, y, i });
      });
      if (!live.length) return;

      ctx.save();
      ctx.lineWidth = LINE_W;
      for (const { l, y } of live) {
        ctx.strokeStyle = l.color;
        ctx.setLineDash(l.dashed ? [...TVC_LEVEL_DASH] : []);
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(width, y);
        ctx.stroke();
      }
      ctx.setLineDash([]);

      const items: LabelInput[] = live.map(({ l, y, i }) => ({
        key: `${l.side}:${i}`, text: l.label, color: l.color, y, priority: TVC_LEVEL_PRIORITY[l.side],
      }));
      const placed = layoutPlanLabels(items, { height: regionH });
      ctx.font = PLAN_PLATE_FONT;
      ctx.textBaseline = 'middle';
      drawPlanPlates(ctx, placed, width);
      ctx.restore();
    });
  }
}

class LevelsView implements ISeriesPrimitivePaneView {
  constructor(private readonly owner: TvcLevelsPrimitive) {}
  zOrder(): 'top' { return 'top'; }
  renderer(): ISeriesPrimitivePaneRenderer { return new LevelsRenderer(this.owner); }
}

export class TvcLevelsPrimitive implements ISeriesPrimitive<Time> {
  data: TvcLevelsData = { levels: [], priceBottom: 0 };
  series: ISeriesApi<SeriesType, Time> | null = null;
  private readonly views: ISeriesPrimitivePaneView[];
  private requestUpdate?: () => void;

  constructor() {
    this.views = [new LevelsView(this)];
  }

  attached(param: SeriesAttachedParameter<Time>): void {
    this.series = param.series as ISeriesApi<SeriesType, Time>;
    this.requestUpdate = param.requestUpdate;
  }

  detached(): void {
    this.series = null;
    this.requestUpdate = undefined;
  }

  paneViews(): readonly ISeriesPrimitivePaneView[] {
    return this.views;
  }

  setData(data: TvcLevelsData): void {
    this.data = data;
    this.requestUpdate?.();
  }
}
