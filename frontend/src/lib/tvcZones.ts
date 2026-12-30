/* ⤢ Supply / demand zones and 🔑 key levels for the TV-style chart of the shared expanded view (2026-12-29, spec
 * shared-expand rev 2 §3.6, package A). Ajay 2026-12-29 (relayed): "Preserve S&D, current overlays".
 *
 * Re-shapes SERVED bands and lines only: no price is computed, moved or rounded. Bands go to the app's one filled-box
 * primitive (components/zoneBandsPrimitive), lines to the candle series' own price lines; neither moves the price scale.
 * Display only, UNMEASURED: no rule, gate or alert reads it. */
import type { CmBand, CmLine } from './chartMaps';
import { tvcToneHex } from './tvcLevels';
import type { BandSpec } from './zoneChart';
import { KEY_PAD_TONES, padStrip } from './zonePad';

/** The zones tick of the shared view: on unless exactly '0' (the `ggc.vprofile` rule). */
export const EXPAND_ZONES_KEY = 'expand.zones';
export function readExpandZones(): boolean {
  try { return window.localStorage.getItem(EXPAND_ZONES_KEY) !== '0'; } catch { return true; }
}
/** on → the key removed (the default); off → '0'. Never throws (a private window keeps the choice for this visit only). */
export function saveExpandZones(on: boolean): void {
  try {
    if (on) window.localStorage.removeItem(EXPAND_ZONES_KEY);
    else window.localStorage.setItem(EXPAND_ZONES_KEY, '0');
  } catch { /* private window: the choice lasts this visit */ }
}

const SIDE: Readonly<Record<string, BandSpec['kind']>> = {
  demand: 'demand', board_demand: 'demand', supply: 'supply', board_supply: 'supply',
};
const fin = (x: unknown): x is number => typeof x === 'number' && Number.isFinite(x);

function specsOf(bands: ReadonlyArray<CmBand> | null | undefined): BandSpec[] {
  const out: BandSpec[] = [];
  for (const b of Array.isArray(bands) ? bands as ReadonlyArray<CmBand> : []) {
    const kind = b && typeof b === 'object' && Object.prototype.hasOwnProperty.call(SIDE, b.kind) ? SIDE[b.kind] : null;
    /* zoneChart.bandsFor's own test: a zero-height band is not drawn as a zone */
    if (!kind || !fin(b.lo) || !fin(b.hi) || !(b.hi > b.lo)) continue;
    const spec: BandSpec = { lo: b.lo, hi: b.hi, kind, isEntry: false };
    const pad = padStrip(b);
    if (pad) spec.pad_lo = pad.lo;
    out.push(spec);
  }
  return out;
}

/** The first frame (served order) that carries a zone band, else the daily tile's. Never both. */
export function tvcZonesOf(
  frames: ReadonlyArray<{ tile?: { bands?: ReadonlyArray<CmBand> | null } | null }> | null | undefined,
  daily: { bands: ReadonlyArray<CmBand> } | null | undefined,
): BandSpec[] {
  for (const f of frames ?? []) {
    const z = specsOf(f?.tile?.bands);
    if (z.length) return z;
  }
  return specsOf(daily?.bands);
}

export type TvcKeyLine = { price: number; label: string; color: string; dashed: boolean };
/** Every served 🔑 line, verbatim, in served order; any other tone is not a key level. Dashed = price is through it, as on
 *  the House chart. */
export function tvcKeyLinesOf(daily: { lines: ReadonlyArray<CmLine> } | null | undefined): TvcKeyLine[] {
  const lines = daily?.lines;
  const out: TvcKeyLine[] = [];
  for (const l of Array.isArray(lines) ? lines as ReadonlyArray<CmLine> : []) {
    if (!l || !KEY_PAD_TONES.includes(l.tone) || !fin(l.price) || !(l.price > 0) || typeof l.label !== 'string') continue;
    const color = tvcToneHex(l.tone);
    if (color) out.push({ price: l.price, label: l.label, color, dashed: l.tone === 'key_broken' });
  }
  return out;
}
