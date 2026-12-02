/* GgwVolumeProfile — 👀 Gajjala's Watch: the 📊 volume profile layer inside PatternChart's svg (2026-11-29, spec vprofile
 * rev 2 §3.5, WP fe). Ajay 2026-11-29: "Can you draw me a volume profile with Delta please on our charts in watch list
 * from Previous day market open to current please? Like the one on Trading view".
 *
 * Draws ONLY what lib/ggwVProfile.ggwVpGeom computed: per row a sell (red) and a buy (green) bar anchored at the plot's
 * right end, the dominant side brighter, rows outside the value area dimmer; the POC row outlined and a dashed gold POC
 * line across the plot; dotted VAH / VAL lines across the profile at the value area's outer row edges (C5); a ▲ / ▼
 * when part of the profile traded off the chart's price range. PatternChart mounts it UNDER the volume pane, markers,
 * candles and EMAs (the candles stay readable on top), OVER the bands. Every word is a served hover (`<title>`): no text
 * on the tile face (the STANDING declutter rule). Display only. */
import { VOL_DOWN, VOL_UP } from '../lib/volumePane';
import type { Domain } from '../lib/chartMaps';
import {
  GGW_VP_POC_COLOR, GGW_VP_VA_COLOR, ggwVpGeom, type GgwVProfile,
} from '../lib/ggwVProfile';

export function GgwVolumeProfile({ profile, domain, H, padY, plotW }: {
  profile: GgwVProfile; domain: Domain; H: number; padY: number; plotW: number;
}): JSX.Element | null {
  const g = ggwVpGeom(profile, domain, H, padY, plotW);
  if (!g) return null;
  if (!g.rects.length && g.pocY == null && g.vahY == null && g.valY == null && !g.above && !g.below) return null;
  const x0 = plotW - g.maxW;
  return (
    <g className="ggw-vp" data-testid="ggw-vp">
      {g.rects.map((r) => (
        <g key={`vp-${r.i}`} data-vp-row={r.i} data-vp-va={r.inVa ? '1' : undefined} data-vp-poc={r.poc ? '1' : undefined}>
          <title>{r.title}</title>
          <rect x={r.x} y={r.y} width={r.sellW} height={r.h} fill={VOL_DOWN} fillOpacity={r.sellOp} data-vp-side="sell" />
          <rect x={r.x + r.sellW} y={r.y} width={r.buyW} height={r.h} fill={VOL_UP} fillOpacity={r.buyOp} data-vp-side="buy" />
          {r.poc ? (
            <rect x={r.x} y={r.y} width={r.buyW + r.sellW} height={r.h} fill="none" stroke={GGW_VP_POC_COLOR}
                  strokeWidth={0.8} vectorEffect="non-scaling-stroke" data-vp-side="poc" />
          ) : null}
        </g>
      ))}
      {g.vahY != null ? (
        <line x1={x0} y1={g.vahY} x2={plotW} y2={g.vahY} stroke={GGW_VP_VA_COLOR} strokeWidth={1} strokeDasharray="1,3"
              opacity={0.7} vectorEffect="non-scaling-stroke" data-vp-va-line="vah" />
      ) : null}
      {g.valY != null ? (
        <line x1={x0} y1={g.valY} x2={plotW} y2={g.valY} stroke={GGW_VP_VA_COLOR} strokeWidth={1} strokeDasharray="1,3"
              opacity={0.7} vectorEffect="non-scaling-stroke" data-vp-va-line="val" />
      ) : null}
      {g.pocY != null ? (
        <line x1={0} y1={g.pocY} x2={plotW} y2={g.pocY} stroke={GGW_VP_POC_COLOR} strokeWidth={1} strokeDasharray="4,3"
              opacity={0.85} vectorEffect="non-scaling-stroke" data-vp-poc-line="1">
          <title>{g.pocTitle}</title>
        </line>
      ) : null}
      {g.above ? (
        <text x={plotW - 6} y={g.above.y} fontSize={8} fill={GGW_VP_VA_COLOR} data-vp-off="above">
          <title>{g.above.title}</title>
          {'▲'}
        </text>
      ) : null}
      {g.below ? (
        <text x={plotW - 6} y={g.below.y} fontSize={8} fill={GGW_VP_VA_COLOR} data-vp-off="below">
          <title>{g.below.title}</title>
          {'▼'}
        </text>
      ) : null}
    </g>
  );
}
