/* DepthHeatLayer — the resting-size heat, drawn inside PatternChart's svg right before the candles
 * (2026-11-29, spec l2book §3.12, fe-heat).
 *
 * Ajay: "Let's do IBKR with API please"
 *
 * 🔴 OUTSIDE Gajjala's playbook. DISPLAY ONLY · UNMEASURED · READ-ONLY. Every number comes from lib/depthHeat; this
 * file only draws. pointer-events none, so the hover crosshair reads through it.
 *
 * [fixed: C4] Two memos: the time bucketing keys on the columns, the start and the plot grid only, so a price-axis
 * change (a new `domain`) redoes the rects and NOT the bucketing.
 */
import { memo, useMemo } from 'react';
import type { Domain } from '../lib/chartMaps';
import {
  DEPTH_HEAT_FILLS, DEPTH_HEAT_OPACITY, depthHeatBucketSec, depthHeatBuckets, depthHeatRects, type DepthHeatInput,
} from '../lib/depthHeat';

export const DepthHeatLayer = memo(function DepthHeatLayer(
  { input, domain, H, padY, plotW, slots }: {
    input: DepthHeatInput; domain: Domain; H: number; padY: number; plotW: number; slots: number;
  },
) {
  const bucketSec = depthHeatBucketSec(input.slotSec, slots, plotW);
  const bucketed = useMemo(
    () => depthHeatBuckets(input.cols, input.startEpoch, bucketSec),
    [input.cols, input.startEpoch, bucketSec],
  );
  const out = useMemo(
    () => depthHeatRects(
      { cols: bucketed, startEpoch: input.startEpoch, slotSec: input.slotSec },
      { domain, H, padY, plotW, slots },
    ),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [bucketed, input.startEpoch, input.slotSec, domain.lo, domain.hi, H, padY, plotW, slots],
  );
  if (!out.rects.length) return null;
  return (
    <g className="pc-depth-heat" data-testid="pc-depth-heat" pointerEvents="none"
       data-dropped={out.dropped} data-bucket-sec={bucketSec}>
      {out.rects.map((r, i) => (
        <rect key={i} x={r.x} y={r.y} width={r.w} height={r.h}
              fill={DEPTH_HEAT_FILLS[r.k - 1]} opacity={DEPTH_HEAT_OPACITY[r.k - 1]} shapeRendering="crispEdges" />
      ))}
    </g>
  );
});
