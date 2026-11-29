/* depthHeat — the resting-size heat math (2026-11-29, spec l2book §3.12, fe-heat).
 * Ajay: "Let's do IBKR with API please". 🔴 outside Gajjala's playbook. DISPLAY ONLY · UNMEASURED · READ-ONLY.
 * Negatives are marked N. Tests pinning the critique's heat fix name it: C4. */
import { describe, expect, it } from 'vitest';
import { yFor } from './chartMaps';
import {
  DEPTH_HEAT_BUCKETS, DEPTH_HEAT_FILLS, DEPTH_HEAT_MAX_RECTS, DEPTH_HEAT_MIN_H, DEPTH_HEAT_OPACITY,
  DEPTH_HEAT_REF_PCTL, depthHeatBucketSec, depthHeatBuckets, depthHeatRects, depthHeatTick,
  type DepthHeatCol, type DepthHeatGeom,
} from './depthHeat';

const T0 = 1_764_406_800; // an epoch second, any positive one
const col = (t: number, dt: number, bids: [number, number][] = [], asks: [number, number][] = []): DepthHeatCol => ({
  t, dt, bp: bids.map((b) => b[0]), bs: bids.map((b) => b[1]), ap: asks.map((a) => a[0]), as: asks.map((a) => a[1]),
});
/* slotSec 60, 10 slots on a 100-unit plot -> sw = 10; domain 9..11 on H 100, padY 0 */
const G: DepthHeatGeom = { domain: { lo: 9, hi: 11 }, H: 100, padY: 0, plotW: 100, slots: 10 };
const run = (cols: DepthHeatCol[], g: DepthHeatGeom = G, slotSec = 60, startEpoch = T0) =>
  depthHeatRects({ cols, startEpoch, slotSec }, g);

describe('constants', () => {
  it('five buckets, five fills, five opacities rising, the stated cap / pctl / min height', () => {
    expect(DEPTH_HEAT_BUCKETS).toBe(5);
    expect(DEPTH_HEAT_FILLS).toHaveLength(5);
    expect(DEPTH_HEAT_OPACITY).toHaveLength(5);
    for (let i = 1; i < 5; i += 1) expect(DEPTH_HEAT_OPACITY[i]).toBeGreaterThan(DEPTH_HEAT_OPACITY[i - 1]);
    expect(DEPTH_HEAT_REF_PCTL).toBe(0.95);
    expect(DEPTH_HEAT_MAX_RECTS).toBe(4000);
    expect(DEPTH_HEAT_MIN_H).toBe(1);
  });
});

describe('depthHeatTick', () => {
  it('the smallest positive neighbour gap of one column, exact at 6 dp', () => {
    expect(depthHeatTick([col(T0, 15, [[10.0, 1], [9.95, 1]], [[10.05, 1], [10.15, 1]])])).toBe(0.05);
    expect(depthHeatTick([col(T0, 15, [[10.0, 1], [9.99, 1]])])).toBe(0.01);
  });
  it('N: no pair, junk, or only equal prices -> 0.01', () => {
    expect(depthHeatTick([])).toBe(0.01);
    expect(depthHeatTick([col(T0, 15, [[10, 1]])])).toBe(0.01);
    expect(depthHeatTick([col(T0, 15, [[10, 1], [10, 2]])])).toBe(0.01);
    expect(depthHeatTick([col(T0, 15, [[NaN, 1], [10, 1]])])).toBe(0.01);
  });
});

describe('C4 depthHeatBucketSec — the seconds one plot unit covers', () => {
  it('300-s slots x 192 on a 1,100-unit plot -> 53', () => {
    expect(depthHeatBucketSec(300, 192, 1100)).toBe(53);
  });
  it('the 1-min grid (60 x 960) and the 15-min grid (900 x 64) on the same plot -> 53 too (F34)', () => {
    expect(depthHeatBucketSec(60, 960, 1100)).toBe(53);
    expect(depthHeatBucketSec(900, 64, 1100)).toBe(53);
  });
  it('a plot wider than the span in seconds -> 1', () => {
    expect(depthHeatBucketSec(1, 100, 1000)).toBe(1);
  });
  it('N: zero, negative or NaN input -> 0', () => {
    expect(depthHeatBucketSec(0, 192, 1100)).toBe(0);
    expect(depthHeatBucketSec(300, 0, 1100)).toBe(0);
    expect(depthHeatBucketSec(300, 192, 0)).toBe(0);
    expect(depthHeatBucketSec(-300, 192, 1100)).toBe(0);
    expect(depthHeatBucketSec(300, -1, 1100)).toBe(0);
    expect(depthHeatBucketSec(NaN, 192, 1100)).toBe(0);
    expect(depthHeatBucketSec(300, 192, Infinity)).toBe(0);
  });
});

describe('C4 depthHeatBuckets — the plot grid first, time-weighted', () => {
  const four = [
    col(T0, 15, [[10, 100], [9.98, 0]], [[10.01, 40]]),
    col(T0 + 15, 15, [[10, 200]], [[10.01, 40]]),
    col(T0 + 30, 15, [], [[10.01, 40]]), // 10.00 missing -> counts 0
    col(T0 + 45, 15, [[10, 400]], [[10.01, 40]]),
  ];
  it('four 15-s columns in one 60-s bucket -> ONE column of time-weighted means, a missing price counting 0', () => {
    const out = depthHeatBuckets(four, T0, 60);
    expect(out).toHaveLength(1);
    expect(out[0].t).toBe(T0);
    expect(out[0].dt).toBe(60);
    expect(out[0].bp).toEqual([10]);
    expect(out[0].bs[0]).toBeCloseTo((100 + 200 + 0 + 400) / 4, 9);
    expect(out[0].ap).toEqual([10.01]);
    expect(out[0].as[0]).toBeCloseTo(40, 9);
  });
  it('weights by dt, not by count', () => {
    const out = depthHeatBuckets([col(T0, 45, [[10, 100]]), col(T0 + 45, 15, [[10, 500]])], T0, 60);
    expect(out[0].bs[0]).toBeCloseTo((100 * 45 + 500 * 15) / 60, 9);
  });
  it('t sits on the bucket grid from startEpoch; bids and asks kept apart; prices ascending', () => {
    const out = depthHeatBuckets([
      col(T0 + 75, 15, [[10, 10], [9.9, 20]], [[10.2, 5], [10.1, 6]]),
      col(T0 + 10, 15, [[10, 1]]),
    ], T0, 60);
    expect(out.map((c) => c.t)).toEqual([T0, T0 + 60]);
    expect(out[1].bp).toEqual([9.9, 10]);
    expect(out[1].ap).toEqual([10.1, 10.2]);
    expect(out[1].bs[0]).toBeCloseTo(20 * 15 / 15, 9);
  });
  it('a mean of 0 is left out (a zero-size price never becomes a cell)', () => {
    const out = depthHeatBuckets(four, T0, 60);
    expect(out[0].bp).not.toContain(9.98);
  });
  it('N: a column before startEpoch is skipped', () => {
    const out = depthHeatBuckets([col(T0 - 15, 15, [[10, 999]]), col(T0, 15, [[10, 60]])], T0, 60);
    expect(out).toHaveLength(1);
    expect(out[0].bs[0]).toBeCloseTo(60 * 15 / 15, 9);
  });
  it('N: when every column has dt >= bucketSec the SAME array comes back', () => {
    const cols = [col(T0, 60, [[10, 1]]), col(T0 + 60, 120, [[10, 2]])];
    expect(depthHeatBuckets(cols, T0, 60)).toBe(cols);
  });
  it('N: junk startEpoch / bucketSec -> []', () => {
    expect(depthHeatBuckets(four, 0, 60)).toEqual([]);
    expect(depthHeatBuckets(four, T0, 0)).toEqual([]);
    expect(depthHeatBuckets(four, T0, NaN)).toEqual([]);
  });
  it('a whole day by number: 3,840 15-s columns -> at most 1,087 buckets on a 1,100-unit plot', () => {
    const day = Array.from({ length: 3840 }, (_, i) => col(T0 + i * 15, 15, [[10, 1 + (i % 7)]], [[10.01, 3]]));
    const bucketSec = depthHeatBucketSec(300, 192, 1100);
    const out = depthHeatBuckets(day, T0, bucketSec);
    expect(out.length).toBeLessThanOrEqual(1087);
    expect(out.length).toBe(Math.ceil(57_600 / 53));
  });
});

describe('depthHeatRects — the golden', () => {
  it('one column, one price: x, y, w, h by hand', () => {
    /* t = T0 + 120 on 60-s slots of sw 10 -> x 20, w 10; tick 0.5 (the 10.5 neighbour); price 10 on 9..11 / H 100:
     * yc 50, h = |y(9.75) - y(10.25)| = 25, y = 37.5 */
    const { rects, ref, dropped } = run([col(T0 + 120, 60, [[10, 7], [10.5, 7]])]);
    expect(dropped).toBe(0);
    expect(ref).toBe(7);
    const r = rects.find((q) => Math.abs(q.y - 37.5) < 1e-9)!;
    expect(r).toBeDefined();
    expect(r.x).toBeCloseTo(20, 9);
    expect(r.w).toBeCloseTo(10, 9);
    expect(r.h).toBeCloseTo(25, 9);
    expect(r.y).toBeCloseTo(yFor(10, G.domain, G.H, G.padY) - 12.5, 9);
    expect(r.k).toBe(5);
  });
  it('a sub-pixel tick floors at DEPTH_HEAT_MIN_H', () => {
    const { rects } = run([col(T0, 60, [[10, 1]])]);
    expect(rects[0].h).toBe(DEPTH_HEAT_MIN_H);
    expect(rects[0].y).toBeCloseTo(50 - 0.5, 9);
  });
  it('a column straddling the left border is clipped to x 0', () => {
    const { rects } = run([col(T0 - 30, 60, [[10, 1]])]);
    expect(rects).toHaveLength(1);
    expect(rects[0].x).toBe(0);
    expect(rects[0].w).toBeCloseTo(5, 9);
  });
  it('a column straddling the right border is clipped to plotW', () => {
    const { rects } = run([col(T0 + 570, 60, [[10, 1]])]);
    expect(rects[0].x).toBeCloseTo(95, 9);
    expect(rects[0].x + rects[0].w).toBeCloseTo(100, 9);
  });
});

describe('the intensity bucket from the 95th-percentile reference', () => {
  it('ref is the nearest-rank 95th percentile; one giant level does not flatten the rest', () => {
    const bids: [number, number][] = Array.from({ length: 100 }, (_, i) => [9.0 + i * 0.01, i + 1]);
    bids.push([10.5, 1_000_000]);
    const { rects, ref } = run([col(T0, 60, bids)]);
    expect(ref).toBe(96); // ceil(0.95 * 101) = 96th of 1..100, giant
    const ks = new Set(rects.map((r) => r.k));
    expect([...ks].sort()).toEqual([1, 2, 3, 4, 5]);
    const giant = rects.find((r) => Math.abs(r.y - (yFor(10.5, G.domain, 100, 0) - r.h / 2)) < 1e-9)!;
    expect(giant.k).toBe(5);
    /* against the max as the reference every normal level would be k 1 */
    expect(rects.filter((r) => r.k === 1).length).toBeLessThan(25);
  });
  it('k = min(5, max(1, ceil(5 * size / ref)))', () => {
    const bids: [number, number][] = Array.from({ length: 20 }, (_, i) => [9.5 + i * 0.01, 100]);
    bids.push([10.5, 10], [10.6, 50]);
    const { rects } = run([col(T0, 60, bids)]);
    const at = (p: number) => rects.find((r) => Math.abs(r.y + r.h / 2 - yFor(p, G.domain, 100, 0)) < 1e-9)!;
    expect(at(10.5).k).toBe(1);
    expect(at(10.6).k).toBe(3);
    expect(at(9.5).k).toBe(5);
  });
});

describe('run-length merge', () => {
  const ten = (sizes: number[], skip: number | null = null) => sizes
    .map((s, i) => (i === skip ? null : col(T0 + i * 60, 60, [[10, s]])))
    .filter((c): c is DepthHeatCol => c != null);
  it('ten touching columns with one unchanged level give ONE rect', () => {
    const { rects } = run(ten(Array(10).fill(100)));
    expect(rects).toHaveLength(1);
    expect(rects[0].x).toBe(0);
    expect(rects[0].w).toBeCloseTo(100, 9);
  });
  it('N: a gap in time splits it', () => {
    const { rects } = run(ten(Array(10).fill(100), 4));
    expect(rects).toHaveLength(2);
    expect(rects.map((r) => r.w).sort((a, b) => a - b)).toEqual([40, 50].map((v) => expect.closeTo(v, 9)));
  });
  it('N: a changed bucket splits it', () => {
    const sizes = Array(10).fill(100);
    sizes[5] = 10; // ref stays 100 -> k 1 for this column
    const { rects } = run(ten(sizes));
    expect(rects).toHaveLength(3);
    expect(rects.filter((r) => r.k === 5)).toHaveLength(2);
    expect(rects.filter((r) => r.k === 1)).toHaveLength(1);
  });
  it('output order: k ascending, then x (the hottest paint last)', () => {
    const sizes = [100, 10, 100, 10, 100, 10, 100, 10, 100, 100];
    const { rects } = run(ten(sizes));
    for (let i = 1; i < rects.length; i += 1) {
      const a = rects[i - 1];
      const b = rects[i];
      expect(a.k < b.k || (a.k === b.k && a.x <= b.x)).toBe(true);
    }
  });
});

describe('C4 the cap, with a stated last step', () => {
  /* 100 non-touching columns (every other slot) x 50 prices = 5,000 cells = 5,000 rects (no merge) */
  const GC: DepthHeatGeom = { domain: { lo: 9, hi: 11 }, H: 400, padY: 0, plotW: 2000, slots: 200 };
  const grid = (sizeOf: (i: number, j: number) => number, nCols = 100) => Array.from({ length: nCols }, (_, i) => col(
    T0 + 2 * i * 60, 60, Array.from({ length: 50 }, (_, j) => [10 + j * 0.01, sizeOf(i, j)] as [number, number]),
  ));
  it('above the cap the coldest bucket goes first and `dropped` counts it', () => {
    /* 30% size 1 (k 1), 70% size 100 (k 5): ref 100 */
    const { rects, dropped } = run(grid((_i, j) => (j < 15 ? 1 : 100)), GC);
    expect(dropped).toBe(1500);
    expect(rects).toHaveLength(3500);
    expect(rects.every((r) => r.k === 5)).toBe(true);
  });
  it('the next-coldest goes only when the coldest was not enough', () => {
    /* 10% k1 (size 1), 10% k2 (size 40), 80% k5 (size 100) = 500 + 500 + 4000: after k1 out, 4500 > cap; after k2, 4000 */
    const { rects, dropped } = run(grid((_i, j) => (j < 5 ? 1 : j < 10 ? 40 : 100)), GC);
    expect(dropped).toBe(1000);
    expect(rects).toHaveLength(4000);
    expect(rects.every((r) => r.k === 5)).toBe(true);
  });
  it('N: under the cap nothing is dropped', () => {
    const { rects, dropped } = run(grid((_i, j) => (j < 15 ? 1 : 100), 60), GC);
    expect(dropped).toBe(0);
    expect(rects).toHaveLength(3000);
  });
  it('the LAST step: every rect k 5 and more than the cap -> exactly the cap, every kept newer than every dropped', () => {
    const { rects, dropped } = run(grid(() => 100), GC);
    expect(rects).toHaveLength(DEPTH_HEAT_MAX_RECTS);
    expect(dropped).toBe(5000 - DEPTH_HEAT_MAX_RECTS);
    /* the 20 oldest columns (ends 10 .. 390) are the dropped 1,000; the kept start at column 20 (x 800) */
    const keptEnds = rects.map((r) => r.x + r.w);
    const droppedEnds = Array.from({ length: 20 }, (_, i) => 20 * i + 10);
    expect(Math.min(...keptEnds)).toBeGreaterThan(Math.max(...droppedEnds));
    expect(new Set(rects.map((r) => r.x)).size).toBe(80);
  });
  it('the LAST step tie rule: in the boundary column the LOWER y is kept first', () => {
    /* 81 columns x 50 + one extra price (9.99, the lowest = the largest y) on column 1 = 4,051 -> drop 51 =
     * all of column 0 (the oldest, x 0) + the largest-y rect of column 1 (x 20) */
    const cols = grid(() => 100, 81);
    cols[1] = col(cols[1].t, 60, [...cols[1].bp.map((p) => [p, 100] as [number, number]), [9.99, 100]]);
    const { rects, dropped } = run(cols, GC);
    expect(rects).toHaveLength(DEPTH_HEAT_MAX_RECTS);
    expect(dropped).toBe(51);
    expect(rects.some((r) => r.x === 0)).toBe(false);
    const col1 = rects.filter((r) => Math.abs(r.x - 20) < 1e-9);
    expect(col1).toHaveLength(50);
    const y999 = yFor(9.99, GC.domain, GC.H, 0);
    expect(col1.some((r) => Math.abs(r.y + r.h / 2 - y999) < 1e-9)).toBe(false);
  });
  it('N: the result is never empty when the input had a cell, and never above the cap', () => {
    for (const sizeOf of [() => 100, (_i: number, j: number) => (j < 25 ? 1 : 100), (i: number, j: number) => 1 + ((i * 7 + j) % 100)]) {
      const { rects } = run(grid(sizeOf, 120), GC);
      expect(rects.length).toBeGreaterThan(0);
      expect(rects.length).toBeLessThanOrEqual(DEPTH_HEAT_MAX_RECTS);
    }
    expect(run([col(T0, 60, [[10, 1]])]).rects).toHaveLength(1);
  });
});

describe('N: no rect from junk', () => {
  const ok = [col(T0, 60, [[10, 5]])];
  it('the valid control draws', () => {
    expect(run(ok).rects).toHaveLength(1);
  });
  it('a price outside the domain', () => {
    expect(run([col(T0, 60, [[11.5, 5], [8.5, 5]])]).rects).toHaveLength(0);
  });
  it('a column outside the axis (before the start, at or after the right border)', () => {
    expect(run([col(T0 - 60, 60, [[10, 5]])]).rects).toHaveLength(0);
    expect(run([col(T0 + 600, 60, [[10, 5]])]).rects).toHaveLength(0);
  });
  it('a NaN price, a NaN size, a zero or negative size', () => {
    expect(run([col(T0, 60, [[NaN, 5]])]).rects).toHaveLength(0);
    expect(run([col(T0, 60, [[10, NaN]])]).rects).toHaveLength(0);
    expect(run([col(T0, 60, [[10, 0]])]).rects).toHaveLength(0);
    expect(run([col(T0, 60, [[10, -3]])]).rects).toHaveLength(0);
  });
  it('a non-positive or NaN slotSec, startEpoch, plotW or slots', () => {
    expect(run(ok, G, 0).rects).toHaveLength(0);
    expect(run(ok, G, -60).rects).toHaveLength(0);
    expect(run(ok, G, NaN).rects).toHaveLength(0);
    expect(run(ok, G, 60, 0).rects).toHaveLength(0);
    expect(run(ok, G, 60, -1).rects).toHaveLength(0);
    expect(run(ok, { ...G, plotW: 0 }).rects).toHaveLength(0);
    expect(run(ok, { ...G, plotW: NaN }).rects).toHaveLength(0);
    expect(run(ok, { ...G, slots: 0 }).rects).toHaveLength(0);
    expect(run(ok, { ...G, slots: -10 }).rects).toHaveLength(0);
  });
  it('no columns at all -> no rects, ref 0, dropped 0', () => {
    expect(run([])).toEqual({ rects: [], ref: 0, dropped: 0 });
  });
});
