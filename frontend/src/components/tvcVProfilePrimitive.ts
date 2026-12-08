/* ⇄📊 TV-style chart — the served volume profile as a series primitive (2026-12-07, spec tvvp §3.3, WP-A tvvp-core).
 * Ajay 2026-12-07: "Also anyway to see volume profile from our Trading view chart?"
 *
 * On the candle series, in the tvcLevelsPrimitive.ts shape: ONE pane view UNDER the candles (zOrder 'bottom'), drawing
 * ONLY what lib/tvcVProfile.tvcVpGeom computed — the House geometry (ggwVpGeomOn) on the series' own price mapping:
 * per row a sell (red) and a buy (green) bar anchored at the pane's RIGHT edge, the dominant side brighter, rows outside
 * the value area dimmer; the POC row outlined and a dashed gold POC line across the pane; dotted VAH / VAL lines across
 * the profile; a ▲ / ▼ when part of the profile traded off the shown price range. Price region only (tvcRegionH, the
 * levels primitive's rule): never on the volume / RSI / MACD rows.
 * No time scale, no logical index (a fractional logical answers 0 in lightweight-charts 4.2.3): rows are anchored at the
 * media width, prices mapped by the series only. No priceAxisViews, no hitTest, no words on the canvas (the STANDING
 * declutter rule; the served hovers are not drawn — HIS CALL #2).
 * Display only, 🔴 outside Gajjala's playbook, UNMEASURED: nothing reads it. */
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
import { VOL_DOWN, VOL_UP } from '../lib/volumePane';
import {
  TVC_VP_MARK_FONT_PX, TVC_VP_MARK_INSET, TVC_VP_POC_ALPHA, TVC_VP_POC_DASH, TVC_VP_POC_HEX, TVC_VP_POC_ROW_W,
  TVC_VP_VA_ALPHA, TVC_VP_VA_DASH, TVC_VP_VA_HEX, tvcVpGeom, type TvcVProfile,
} from '../lib/tvcVProfile';
import { tvcRegionH } from './tvcLevelsPrimitive';

const LINE_W = 1;          // DRAWING — the POC / VA lines (== GgwVolumeProfile.tsx strokeWidth={1})

export type TvcVpData = {
  vprofile: TvcVProfile | null;
  /** `tvcPaneLayout(…).price.bottom` — the share of the pane under the price region (volume, RSI, MACD). */
  priceBottom: number;
};

type Scope = { context: CanvasRenderingContext2D; mediaSize: { width: number; height: number } };

class VProfileRenderer implements ISeriesPrimitivePaneRenderer {
  constructor(private readonly owner: TvcVProfilePrimitive) {}

  draw(target: CanvasRenderingTarget2D): void {
    const series = this.owner.series;
    const { vprofile, priceBottom } = this.owner.data;
    if (!series || !vprofile) return;
    target.useMediaCoordinateSpace((scope: Scope) => {
      const ctx = scope.context;
      const { width, height } = scope.mediaSize;
      if (!(width > 0) || !(height > 0)) return;
      const regionH = tvcRegionH(height, priceBottom);
      const g = tvcVpGeom(vprofile, series, regionH, width);
      if (!g) return;

      ctx.save();
      for (const r of g.rects) {
        ctx.globalAlpha = r.sellOp;
        ctx.fillStyle = VOL_DOWN;
        ctx.fillRect(r.x, r.y, r.sellW, r.h);
        ctx.globalAlpha = r.buyOp;
        ctx.fillStyle = VOL_UP;
        ctx.fillRect(r.x + r.sellW, r.y, r.buyW, r.h);
        if (r.poc && TVC_VP_POC_HEX) {
          ctx.globalAlpha = 1;
          ctx.strokeStyle = TVC_VP_POC_HEX;
          ctx.lineWidth = TVC_VP_POC_ROW_W;
          ctx.setLineDash([]);
          ctx.strokeRect(r.x, r.y, r.sellW + r.buyW, r.h);
        }
      }
      const hline = (y: number, x0: number, color: string, alpha: number, dash: ReadonlyArray<number>) => {
        ctx.globalAlpha = alpha;
        ctx.strokeStyle = color;
        ctx.lineWidth = LINE_W;
        ctx.setLineDash([...dash]);
        ctx.beginPath();
        ctx.moveTo(x0, y);
        ctx.lineTo(width, y);
        ctx.stroke();
      };
      if (TVC_VP_VA_HEX) {
        if (g.vahY != null) hline(g.vahY, width - g.maxW, TVC_VP_VA_HEX, TVC_VP_VA_ALPHA, TVC_VP_VA_DASH);
        if (g.valY != null) hline(g.valY, width - g.maxW, TVC_VP_VA_HEX, TVC_VP_VA_ALPHA, TVC_VP_VA_DASH);
      }
      if (TVC_VP_POC_HEX && g.pocY != null) hline(g.pocY, 0, TVC_VP_POC_HEX, TVC_VP_POC_ALPHA, TVC_VP_POC_DASH);
      if (TVC_VP_VA_HEX && (g.above || g.below)) {
        ctx.globalAlpha = 1;
        ctx.fillStyle = TVC_VP_VA_HEX;
        ctx.font = `${TVC_VP_MARK_FONT_PX}px sans-serif`;
        ctx.textBaseline = 'alphabetic';
        if (g.above) ctx.fillText('▲', width - TVC_VP_MARK_INSET, g.above.y);
        if (g.below) ctx.fillText('▼', width - TVC_VP_MARK_INSET, g.below.y);
      }
      ctx.setLineDash([]);
      ctx.restore();
    });
  }
}

class VProfileView implements ISeriesPrimitivePaneView {
  constructor(private readonly owner: TvcVProfilePrimitive) {}
  zOrder(): 'bottom' { return 'bottom'; }
  renderer(): ISeriesPrimitivePaneRenderer { return new VProfileRenderer(this.owner); }
}

export class TvcVProfilePrimitive implements ISeriesPrimitive<Time> {
  data: TvcVpData = { vprofile: null, priceBottom: 0 };
  series: ISeriesApi<SeriesType, Time> | null = null;
  private readonly views: ISeriesPrimitivePaneView[];
  private requestUpdate?: () => void;

  constructor() {
    this.views = [new VProfileView(this)];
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

  setData(data: TvcVpData): void {
    this.data = data;
    this.requestUpdate?.();
  }
}
