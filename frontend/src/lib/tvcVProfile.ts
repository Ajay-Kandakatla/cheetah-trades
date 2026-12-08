/* ⇄📊 TV-style chart — the served volume profile on the TV chart (2026-12-07, spec tvvp §3.2, WP-A tvvp-core).
 * Ajay 2026-12-07: "Also anyway to see volume profile from our Trading view chart?"
 *
 * The ONE TV-side door to lib/ggwVProfile.ts: the TV chart, its mount and the canvas primitive import THIS file only.
 * ONE ENGINE: the block is the one the backend serves on each 👀 Watch row (orderflow/tape.volume_profile_delta via
 * chart_maps/gajjala_watch/vprofile.py) — never re-binned here, never a second profile. The geometry is the House's own
 * (ggwVpGeomOn, the body of ggwVpGeom), laid on the candle series' OWN price mapping (`priceToCoordinate` /
 * `coordinateToPrice`) — no time scale, no logical index (lightweight-charts 4.2.3 answers 0 for a fractional logical).
 * Stretch to fit (his 11-29 House pick #8, carried over — HIS CALL #1): the profile's whole range is folded into the
 * autoscale BEFORE the levels rule, as House folds it into barDomain before the lines.
 * Display only, 🔴 outside Gajjala's playbook, UNMEASURED: no alert, gate, sort, seat or push reads it. */
import {
  GGW_VP_MARK_BOTTOM, GGW_VP_MARK_TOP, GGW_VP_POC_COLOR, GGW_VP_VA_COLOR, ggwVpGeomOn, ggwVpPriceRange,
  type GgwVpGeom, type GgwVpScale, type GgwVProfile,
} from './ggwVProfile';
import { tvcCssHex, type TvcAutoscale } from './tvcLevels';

/** The served block, as the TV side names it (a type re-export: one parse, lib/gajjalaWatch → parseGgwVProfile). */
export type TvcVProfile = GgwVProfile;
export type { GgwVpGeom as TvcVpGeom } from './ggwVProfile';
/** The two price-mapping methods of a lightweight-charts series the profile needs (structural, for tests). */
export type TvcPriceApi = {
  priceToCoordinate(price: number): number | null;
  coordinateToPrice(y: number): number | null;
};

/** == components/GgwVolumeProfile.tsx literals (a test reads that file and pins each). */
export const TVC_VP_POC_DASH: ReadonlyArray<number> = [4, 3];
export const TVC_VP_POC_ALPHA = 0.85;
export const TVC_VP_VA_DASH: ReadonlyArray<number> = [1, 3];
export const TVC_VP_VA_ALPHA = 0.7;
export const TVC_VP_POC_ROW_W = 0.8;
export const TVC_VP_MARK_FONT_PX = 8;
export const TVC_VP_MARK_INSET = 6;
/** A canvas cannot read a CSS var: the hex inside the House colour (null → that stroke is skipped, never a typed colour). */
export const TVC_VP_POC_HEX: string | null = tvcCssHex(GGW_VP_POC_COLOR);
export const TVC_VP_VA_HEX: string | null = tvcCssHex(GGW_VP_VA_COLOR);

const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);

/** The price region of the TV pane as a profile scale: hi = coordinateToPrice(0), lo = coordinateToPrice(regionH),
 *  y = the series' priceToCoordinate (null / non-finite → null), markers at GGW_VP_MARK_TOP and regionH −
 *  GGW_VP_MARK_BOTTOM. null: no series, regionH not finite or ≤ 0, an edge price null / non-finite, lo ≥ hi. */
export function tvcVpScale(series: TvcPriceApi | null | undefined, regionH: number): GgwVpScale | null {
  if (!series || !fin(regionH) || !(regionH > 0)) return null;
  const hi = series.coordinateToPrice(0);
  const lo = series.coordinateToPrice(regionH);
  if (!fin(hi) || !fin(lo) || !(lo < hi)) return null;
  return {
    lo, hi,
    y: (v: number) => {
      const y = series.priceToCoordinate(v);
      return fin(y) ? y : null;
    },
    top: GGW_VP_MARK_TOP,
    bottom: regionH - GGW_VP_MARK_BOTTOM,
  };
}

/** The House geometry on the TV pane: ggwVpGeomOn(p, tvcVpScale(series, regionH), width) — null when either is null. */
export function tvcVpGeom(
  p: TvcVProfile | null | undefined, series: TvcPriceApi | null | undefined, regionH: number, width: number,
): GgwVpGeom | null {
  if (!p) return null;
  const s = tvcVpScale(series, regionH);
  if (!s) return null;
  return ggwVpGeomOn(p, s, width);
}

/** The stretch range: == ggwVpPriceRange (the House rule — null for junk or a profile with no volume). */
export function tvcVpRange(p: TvcVProfile | null | undefined): { lo: number; hi: number } | null {
  return ggwVpPriceRange(p);
}

/** Stretch to fit on the TV scale. base null / its priceRange null / range null / a non-finite bound → base, the SAME
 *  object; range already inside → base (SAME object); else { ...base, priceRange: { min(lo), max(hi) } } — margins
 *  untouched (the levels rule after it adds its own). Never sets autoScale. */
export function tvcVpAutoscale(
  base: TvcAutoscale | null, range: { lo: number; hi: number } | null | undefined,
): TvcAutoscale | null {
  if (!base || !base.priceRange || !range) return base;
  const pr = base.priceRange;
  if (!fin(pr.minValue) || !fin(pr.maxValue) || !fin(range.lo) || !fin(range.hi)) return base;
  const minValue = Math.min(pr.minValue, range.lo);
  const maxValue = Math.max(pr.maxValue, range.hi);
  if (minValue === pr.minValue && maxValue === pr.maxValue) return base;
  return { ...base, priceRange: { minValue, maxValue } };
}
