/* depthHeat — the resting-size heat behind the candles (2026-11-29, spec l2book §3.12, fe-heat).
 *
 * Ajay: "Let's do IBKR with API please"
 *
 * 🔴 OUTSIDE Gajjala's playbook (GG reads volume bars, not the book). He chose it anyway.
 * DISPLAY ONLY · UNMEASURED · READ-ONLY. Nothing rings, gates, sorts or sizes on this picture; it is resting size by
 * price over time, drawn from the depth service's 15-second store. A resting order is not a commitment.
 *
 * Pure. The ONE price-to-y mapper is `yFor` (lib/chartMaps); nothing here retypes it.
 *
 * [fixed: C4] The work is bucketed to the PLOT grid first (`depthHeatBucketSec` + `depthHeatBuckets`): one drawn
 * column per plot unit, the time-weighted mean of the store columns under it. Then `depthHeatRects` maps cells to
 * rects, merges runs, and caps the count with a stated last step (coldest buckets first, then the newest k = 5).
 */
import { yFor, type Domain } from './chartMaps';

/** Same shape as depthBook.DepthCol: `t` epoch seconds, `dt` seconds covered, bid / ask prices and sizes. */
export type DepthHeatCol = { t: number; dt: number; bp: number[]; bs: number[]; ap: number[]; as: number[] };
export type DepthHeatInput = { cols: ReadonlyArray<DepthHeatCol>; startEpoch: number; slotSec: number };
export type DepthHeatGeom = { domain: Domain; H: number; padY: number; plotW: number; slots: number };
export type DepthHeatRect = { x: number; y: number; w: number; h: number; k: 1 | 2 | 3 | 4 | 5 };

/** Five intensity buckets, cold -> hot. */
export const DEPTH_HEAT_BUCKETS = 5;
/** The reference size = the nearest-rank 95th percentile of the kept sizes, so one giant level does not flatten the rest. */
export const DEPTH_HEAT_REF_PCTL = 0.95;
/** The most rects one heat draws (the cap, §3.12 step 9). */
export const DEPTH_HEAT_MAX_RECTS = 4000;
/** The thinnest rect, in viewBox units. */
export const DEPTH_HEAT_MIN_H = 1;
/** Five fills, cold -> hot (blue -> cyan -> yellow -> orange -> red, the Bookmap-style read). MINE (visual) — his call to move. */
export const DEPTH_HEAT_FILLS: readonly string[] = ['#1e3a8a', '#0891b2', '#facc15', '#f97316', '#ef4444'];
/** Five opacities, low -> high — under the candles, never over them. MINE (visual) — his call to move. */
export const DEPTH_HEAT_OPACITY: readonly number[] = [0.16, 0.24, 0.32, 0.42, 0.52];

const PRICE_KEY = 1e6;
const DEFAULT_TICK = 0.01;
const TOUCH_EPS = 0.01;

const fin = (x: unknown): x is number => typeof x === 'number' && Number.isFinite(x);
const pos = (x: unknown): x is number => fin(x) && x > 0;
const pkey = (p: number) => Math.round(p * PRICE_KEY);

/** The smallest positive gap between two neighbouring prices of one column (both sides, keyed to 6 dp); 0.01 when
 *  there is none. */
export function depthHeatTick(cols: ReadonlyArray<DepthHeatCol>): number {
  let best = Infinity;
  for (const c of cols || []) {
    if (!c) continue;
    const keys: number[] = [];
    for (const p of [...(c.bp || []), ...(c.ap || [])]) if (fin(p)) keys.push(pkey(p));
    keys.sort((a, b) => a - b);
    for (let i = 1; i < keys.length; i += 1) {
      const g = keys[i] - keys[i - 1];
      if (g > 0 && g < best) best = g;
    }
  }
  return Number.isFinite(best) ? best / PRICE_KEY : DEFAULT_TICK;
}

/** [fixed: C4] The seconds ONE plot unit covers: `max(1, ceil(slotSec * slots / plotW))`; 0 on junk. The three served
 *  frames share one 04:00 axis, so this is the same on the 1-, 5- and 15-min frames (F34). */
export function depthHeatBucketSec(slotSec: number, slots: number, plotW: number): number {
  if (!pos(slotSec) || !pos(slots) || !pos(plotW)) return 0;
  return Math.max(1, Math.ceil((slotSec * slots) / plotW));
}

/** [fixed: C4] The store columns bucketed to the plot grid. A column belongs to bucket `floor((t - startEpoch) /
 *  bucketSec)` (a negative index is skipped). A price's value in a bucket = sum(size * dt) / sum(dt) over the bucket's
 *  columns, a price missing from a column counting 0 (time-weighted). Bids and asks are kept apart; a mean of 0 is left
 *  out. Out: `t = startEpoch + index * bucketSec`, `dt = bucketSec`, prices ascending. When every column already has
 *  `dt >= bucketSec` the SAME array comes back. Junk `startEpoch` / `bucketSec` -> []. */
export function depthHeatBuckets(
  cols: ReadonlyArray<DepthHeatCol>, startEpoch: number, bucketSec: number,
): DepthHeatCol[] {
  if (!pos(startEpoch) || !pos(bucketSec) || !Array.isArray(cols)) return [];
  if (cols.every((c) => c && fin(c.dt) && c.dt >= bucketSec)) return cols as DepthHeatCol[];

  type Acc = { wsum: number; bid: Map<number, number>; ask: Map<number, number> };
  const buckets = new Map<number, Acc>();
  const add = (side: Map<number, number>, ps: number[] | undefined, ss: number[] | undefined, dt: number) => {
    const n = Math.min(ps?.length ?? 0, ss?.length ?? 0);
    for (let i = 0; i < n; i += 1) {
      const p = ps![i];
      const s = ss![i];
      if (!fin(p) || !fin(s) || s <= 0) continue;
      const k = pkey(p);
      side.set(k, (side.get(k) ?? 0) + s * dt);
    }
  };
  for (const c of cols) {
    if (!c || !fin(c.t) || !pos(c.dt)) continue;
    const idx = Math.floor((c.t - startEpoch) / bucketSec);
    if (idx < 0) continue;
    let acc = buckets.get(idx);
    if (!acc) {
      acc = { wsum: 0, bid: new Map(), ask: new Map() };
      buckets.set(idx, acc);
    }
    acc.wsum += c.dt;
    add(acc.bid, c.bp, c.bs, c.dt);
    add(acc.ask, c.ap, c.as, c.dt);
  }

  const side = (m: Map<number, number>, wsum: number) => {
    const ps: number[] = [];
    const ss: number[] = [];
    for (const k of [...m.keys()].sort((a, b) => a - b)) {
      const mean = m.get(k)! / wsum;
      if (!(mean > 0)) continue;
      ps.push(k / PRICE_KEY);
      ss.push(mean);
    }
    return { ps, ss };
  };
  const out: DepthHeatCol[] = [];
  for (const idx of [...buckets.keys()].sort((a, b) => a - b)) {
    const acc = buckets.get(idx)!;
    const b = side(acc.bid, acc.wsum);
    const a = side(acc.ask, acc.wsum);
    out.push({ t: startEpoch + idx * bucketSec, dt: bucketSec, bp: b.ps, bs: b.ss, ap: a.ps, as: a.ss });
  }
  return out;
}

type Cell = { pk: number; x: number; w: number; y: number; h: number; size: number };

/** Nearest-rank quantile of an ascending array (n >= 1). */
const nearestRank = (asc: number[], p: number) => asc[Math.min(asc.length, Math.max(1, Math.ceil(p * asc.length - 1e-9))) - 1];

/** The heat's rects. `input.cols` are ALREADY on the plot grid (depthHeatBuckets). §3.12 steps 1 and 4-10:
 *  slot geometry, tick, kept cells, the 95th-percentile reference, the run-length merge, the cap with its last step,
 *  then `k` ascending and `x` ascending (the hottest paint last). `dropped` counts every rect the cap removed. */
export function depthHeatRects(
  input: DepthHeatInput, g: DepthHeatGeom,
): { rects: DepthHeatRect[]; ref: number; dropped: number } {
  const none = { rects: [] as DepthHeatRect[], ref: 0, dropped: 0 };
  if (!input || !g) return none;
  const { startEpoch, slotSec } = input;
  const { plotW, slots, domain } = g;
  if (!pos(startEpoch) || !pos(slotSec) || !pos(plotW) || !pos(slots)) return none;
  if (!domain || !fin(domain.lo) || !fin(domain.hi)) return none;
  const cols = (Array.isArray(input.cols) ? input.cols : []).filter((c) => c && fin(c.t) && pos(c.dt));
  if (!cols.length) return none;

  const sw = plotW / slots;
  const tick = depthHeatTick(cols);
  const yOf = (p: number) => yFor(p, domain, g.H, g.padY);

  /* cells, per column in time order */
  const sorted = [...cols].sort((a, b) => a.t - b.t);
  const perCol: Cell[][] = [];
  const sizes: number[] = [];
  for (const c of sorted) {
    const x0 = ((c.t - startEpoch) / slotSec) * sw;
    const x1 = x0 + (c.dt / slotSec) * sw;
    if (x1 <= 0 || x0 >= plotW) continue;
    const x = Math.max(0, x0);
    const w = Math.min(plotW, x1) - x;
    if (!(w > 0)) continue;
    const cells: Cell[] = [];
    const take = (ps: number[] | undefined, ss: number[] | undefined) => {
      const n = Math.min(ps?.length ?? 0, ss?.length ?? 0);
      for (let i = 0; i < n; i += 1) {
        const p = ps![i];
        const s = ss![i];
        if (!fin(p) || p < domain.lo || p > domain.hi) continue;
        if (!fin(s) || s <= 0) continue;
        const yc = yOf(p);
        const h = Math.max(DEPTH_HEAT_MIN_H, Math.abs(yOf(p - tick / 2) - yOf(p + tick / 2)));
        if (!fin(yc) || !fin(h)) continue;
        cells.push({ pk: pkey(p), x, w, y: yc - h / 2, h, size: s });
        sizes.push(s);
      }
    };
    take(c.bp, c.bs);
    take(c.ap, c.as);
    if (cells.length) perCol.push(cells);
  }
  if (!sizes.length) return none;

  const ref = nearestRank([...sizes].sort((a, b) => a - b), DEPTH_HEAT_REF_PCTL);
  const kOf = (s: number) => Math.min(DEPTH_HEAT_BUCKETS, Math.max(1, Math.ceil((DEPTH_HEAT_BUCKETS * s) / ref))) as DepthHeatRect['k'];

  /* run-length merge: same price (6 dp) + same k in touching columns -> one rect */
  const rects: DepthHeatRect[] = [];
  const open = new Map<string, DepthHeatRect>();
  for (const cells of perCol) {
    for (const c of cells) {
      const k = kOf(c.size);
      const key = `${c.pk}|${k}`;
      const prev = open.get(key);
      if (prev && c.x <= prev.x + prev.w + TOUCH_EPS) {
        prev.w = Math.max(prev.x + prev.w, c.x + c.w) - prev.x;
        continue;
      }
      const r: DepthHeatRect = { x: c.x, y: c.y, w: c.w, h: c.h, k };
      rects.push(r);
      open.set(key, r);
    }
  }

  /* the cap, with a stated last step [fixed: C4] */
  let kept = rects;
  let dropped = 0;
  for (let cold = 1; kept.length > DEPTH_HEAT_MAX_RECTS && cold < DEPTH_HEAT_BUCKETS; cold += 1) {
    const rest = kept.filter((r) => r.k !== cold);
    if (!rest.length) break; // the hottest bucket left is never dropped whole (never empties the picture)
    dropped += kept.length - rest.length;
    kept = rest;
  }
  if (kept.length > DEPTH_HEAT_MAX_RECTS) {
    const newest = [...kept].sort((a, b) => (b.x + b.w) - (a.x + a.w) || a.y - b.y);
    dropped += newest.length - DEPTH_HEAT_MAX_RECTS;
    kept = newest.slice(0, DEPTH_HEAT_MAX_RECTS);
  }

  const out = [...kept].sort((a, b) => a.k - b.k || a.x - b.x || a.y - b.y);
  return { rects: out, ref, dropped };
}
