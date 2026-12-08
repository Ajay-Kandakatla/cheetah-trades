/* ⇄📊 tvcVProfilePrimitive — the served volume profile drawn on the TV chart's canvas (2026-12-07, spec tvvp §3.3 /
 * §4 WP-A). Ajay 2026-12-07: "Also anyway to see volume profile from our Trading view chart?"
 * A media-space recording canvas (the tvcPrimitives.test.ts pattern) stands in for jsdom's missing one; the series is a
 * linear stub over the price region. REAL: the night fixture's served block → one sell + buy pair per traded row inside
 * the region. NEGATIVES: no block / not attached / a zero pane / an unmappable series → nothing, no throw; a NaN edge row
 * (parse bypassed) → no NaN in any canvas call, the rest drawn; a row on the volume rows is never drawn and ▼ shows only
 * when served; the time scale is never touched (fractional-logical trap). */
import { describe, expect, it, vi } from 'vitest';
import { VOL_DOWN, VOL_UP } from '../lib/volumePane';
import { GGW_VP_MARK_BOTTOM, GGW_VP_WIDTH_FRAC, parseGgwVProfile, type GgwVProfile } from '../lib/ggwVProfile';
import { parseGgw } from '../lib/gajjalaWatch';
import {
  TVC_VP_MARK_FONT_PX, TVC_VP_MARK_INSET, TVC_VP_POC_DASH, TVC_VP_POC_HEX, TVC_VP_POC_ROW_W, TVC_VP_VA_DASH, TVC_VP_VA_HEX,
  tvcVpGeom,
} from '../lib/tvcVProfile';
import { tvcRegionH } from './tvcLevelsPrimitive';
import { TvcVProfilePrimitive } from './tvcVProfilePrimitive';

async function readRepo(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  return fs.readFileSync(`${(globalThis as any).process?.cwd?.() || '.'}/${rel}`, 'utf8');
}
const SRC = await readRepo('src/components/tvcVProfilePrimitive.ts');
const NIGHT: any = JSON.parse(await readRepo('src/components/__fixtures__/gajjala_watch_night_2026_12_06.json'));
const REAL: GgwVProfile = ((parseGgw(NIGHT.at_night) as any).rows.find((r: any) => r.vprofile) as any).vprofile;

const r2 = (x: number) => Math.round(x * 100) / 100;
const BUY = [100, 200, 300, 400, 1000, 600, 500, 300, 200, 100];
const SELL = [100, 100, 200, 300, 500, 1400, 400, 200, 100, 50];
const sum = (a: number[]) => a.reduce((s, x) => s + x, 0);
function served(o: Record<string, unknown> = {}): any {
  const rows = BUY.map((b, i) => [r2(10 + i * 0.1), r2(10 + (i + 1) * 0.1), b, SELL[i]]);
  return {
    rows, poc_i: 5, val_i: 3, vah_i: 7, poc: 10.55, val: 10.35, vah: 10.75, lo: 10, hi: 11,
    buy: sum(BUY), sell: sum(SELL), delta: sum(BUY) - sum(SELL), bars: 120,
    from_et: '2026-11-25 09:30', to_et: '2026-11-27 16:59', prev_session: '2026-11-25', prev_missing: false, px_dp: 2,
    method: 'bar_direction_1m', as_of: '2026-11-27 17:00', stale: false, title: 'SERVED TITLE',
    row_text: '{lo}–{hi} · buy {buy} · sell {sell} · delta {delta}', poc_text: 'SERVED POC',
    off_text: { above: '▲ {pct}% ABOVE', below: '▼ {pct}% BELOW' }, ...o,
  };
}
const P = (o: Record<string, unknown> = {}) => parseGgwVProfile(served(o)) as GgwVProfile;

const W = 600, H = 300;
type Call = { op: string; args: any[]; alpha: number; fill: string; stroke: string; dash: number[]; lw: number; font: string };
function media(width = W, height = H) {
  const calls: Call[] = [];
  let dash: number[] = [];
  const ctx: any = {
    fillStyle: '', strokeStyle: '', lineWidth: 1, font: '', textBaseline: '', globalAlpha: 1,
    save() {}, restore() {}, closePath() {},
  };
  const rec = (op: string) => (...args: any[]) => calls.push({
    op, args, alpha: ctx.globalAlpha, fill: ctx.fillStyle, stroke: ctx.strokeStyle, dash, lw: ctx.lineWidth, font: ctx.font,
  });
  for (const op of ['fillRect', 'strokeRect', 'beginPath', 'moveTo', 'lineTo', 'stroke', 'fill', 'fillText']) ctx[op] = rec(op);
  ctx.setLineDash = (d: number[]) => { dash = [...d]; calls.push({ op: 'setLineDash', args: [[...d]], alpha: 0, fill: '', stroke: '', dash, lw: 0, font: '' }); };
  const use = vi.fn((cb: any) => cb({ context: ctx, mediaSize: { width, height } }));
  return { calls, use, target: { useMediaCoordinateSpace: use } as any, of: (op: string) => calls.filter((c) => c.op === op) };
}
/** A linear series over [lo, hi] on the price region [0, region]. */
function linear(lo: number, hi: number, region: number) {
  return {
    priceToCoordinate: vi.fn((p: number) => (1 - (p - lo) / (hi - lo)) * region),
    coordinateToPrice: vi.fn((y: number) => hi - (y / region) * (hi - lo)),
  };
}
function prim(vprofile: GgwVProfile | null, series: any, priceBottom = 0, chart: any = {}) {
  const p = new TvcVProfilePrimitive();
  const requestUpdate = vi.fn();
  p.attached({ chart, series, requestUpdate } as any);
  p.setData({ vprofile, priceBottom });
  return { p, requestUpdate };
}
function draw(p: TvcVProfilePrimitive, width = W, height = H) {
  const r = media(width, height);
  for (const v of p.paneViews()) v.renderer()!.draw(r.target);
  return r;
}
function noNaN(r: ReturnType<typeof media>) {
  for (const c of r.calls) for (const a of c.args.flat()) if (typeof a === 'number') expect(Number.isFinite(a)).toBe(true);
}

describe('TvcVProfilePrimitive — shape', () => {
  it("zOrder 'bottom' (under the candles); no hitTest, no priceAxisViews", () => {
    const p = new TvcVProfilePrimitive();
    expect(p.paneViews()).toHaveLength(1);
    expect(p.paneViews()[0].zOrder?.()).toBe('bottom');
    expect((p as any).hitTest).toBeUndefined();
    expect((p as any).priceAxisViews).toBeUndefined();
  });
  it('setData → requestUpdate; detached → series dropped', () => {
    const { p, requestUpdate } = prim(P(), linear(9.9, 11.1, H));
    expect(requestUpdate).toHaveBeenCalledTimes(1);
    p.setData({ vprofile: null, priceBottom: 0.2 });
    expect(requestUpdate).toHaveBeenCalledTimes(2);
    expect(p.data).toEqual({ vprofile: null, priceBottom: 0.2 });
    p.detached();
    expect(p.series).toBeNull();
  });
});

describe('TvcVProfilePrimitive — draws the House geometry', () => {
  it('per row: a sell fillRect at VOL_DOWN with sellOp, then a buy one at VOL_UP with buyOp; right-anchored; max = frac × width', () => {
    const s = linear(9.9, 11.1, H);
    const { p } = prim(P(), s);
    const r = draw(p);
    const g = tvcVpGeom(P(), s, H, W)!;
    const fills = r.of('fillRect');
    expect(fills).toHaveLength(2 * g.rects.length);
    g.rects.forEach((row, k) => {
      const sell = fills[2 * k];
      const buy = fills[2 * k + 1];
      expect(sell.fill).toBe(VOL_DOWN);
      expect(sell.alpha).toBe(row.sellOp);
      expect(sell.args).toEqual([row.x, row.y, row.sellW, row.h]);
      expect(buy.fill).toBe(VOL_UP);
      expect(buy.alpha).toBe(row.buyOp);
      expect(buy.args).toEqual([row.x + row.sellW, row.y, row.buyW, row.h]);
      expect(row.x + row.sellW + row.buyW).toBeCloseTo(W, 9);
    });
    expect(Math.max(...g.rects.map((x) => x.sellW + x.buyW))).toBeCloseTo(GGW_VP_WIDTH_FRAC * W, 9);
    noNaN(r);
  });
  it('POC row outlined in the POC hex; POC line 0 → width at priceToCoordinate(poc), dash [4,3]; VA lines width − maxW → width at the outer row edges; dash reset', () => {
    const s = linear(9.9, 11.1, H);
    const r = draw(prim(P(), s).p);
    const g = tvcVpGeom(P(), s, H, W)!;
    const sr = r.of('strokeRect');
    expect(sr).toHaveLength(1);
    expect(sr[0].stroke).toBe(TVC_VP_POC_HEX);
    expect(sr[0].lw).toBe(TVC_VP_POC_ROW_W);
    const poc = g.rects.find((x) => x.poc)!;
    expect(sr[0].args).toEqual([poc.x, poc.y, poc.sellW + poc.buyW, poc.h]);
    const strokes = r.of('stroke');
    const moves = r.of('moveTo');
    const lines = r.of('lineTo');
    expect(strokes).toHaveLength(3);
    const pocY = s.priceToCoordinate(10.55);
    const pocIdx = moves.findIndex((m) => m.args[0] === 0);
    expect(moves[pocIdx].args[1]).toBeCloseTo(pocY, 9);
    expect(lines[pocIdx].args).toEqual([W, moves[pocIdx].args[1]]);
    expect(strokes[pocIdx].stroke).toBe(TVC_VP_POC_HEX);
    expect(strokes[pocIdx].dash).toEqual([...TVC_VP_POC_DASH]);
    const va = moves.filter((_, i) => i !== pocIdx);
    expect(va.map((m) => m.args[0])).toEqual([W - g.maxW, W - g.maxW]);
    expect(va.map((m) => m.args[1]).sort((a, b) => a - b)).toEqual(
      [s.priceToCoordinate(10.8), s.priceToCoordinate(10.3)].sort((a, b) => a - b));
    for (const i of [0, 1, 2].filter((i) => i !== pocIdx)) {
      expect(strokes[i].stroke).toBe(TVC_VP_VA_HEX);
      expect(strokes[i].dash).toEqual([...TVC_VP_VA_DASH]);
    }
    const dashes = r.of('setLineDash');
    expect(dashes.at(-1)!.args[0]).toEqual([]);
    expect(r.of('fillText')).toEqual([]);                    // the whole profile is on: no ▲ / ▼, no words
  });
  it('REAL night-fixture block (served, parsed) → one sell + buy pair per traded row inside the region', () => {
    const s = linear(REAL.lo, REAL.hi, H);
    const r = draw(prim(REAL, s).p);
    const traded = REAL.rows.filter((x) => x.buy + x.sell > 0).length;
    expect(traded).toBeGreaterThan(0);
    expect(r.of('fillRect')).toHaveLength(2 * traded);
    noNaN(r);
    const half = linear((REAL.lo + REAL.hi) / 2, REAL.hi, H);
    const r2h = draw(prim(REAL, half).p);
    const sc = { lo: (REAL.lo + REAL.hi) / 2, hi: REAL.hi };
    const inside = REAL.rows.filter((x) => x.buy + x.sell > 0 && !(x.hi < sc.lo) && !(x.lo > sc.hi)).length;
    expect(r2h.of('fillRect').length).toBe(2 * inside);
    expect(inside).toBeLessThan(traded);
  });
});

describe('TvcVProfilePrimitive — NEGATIVES', () => {
  it('vprofile null → zero fills / strokes / text', () => {
    const r = draw(prim(null, linear(9.9, 11.1, H)).p);
    expect(r.calls).toEqual([]);
  });
  it('not attached → nothing, no throw', () => {
    const p = new TvcVProfilePrimitive();
    p.setData({ vprofile: P(), priceBottom: 0 });
    expect(() => draw(p)).not.toThrow();
    expect(draw(p).calls).toEqual([]);
  });
  it('width or height 0 → nothing', () => {
    const { p } = prim(P(), linear(9.9, 11.1, H));
    expect(draw(p, 0, H).calls).toEqual([]);
    expect(draw(p, W, 0).calls).toEqual([]);
  });
  it('priceToCoordinate always null, or coordinateToPrice null → nothing, no throw', () => {
    const a = prim(P(), { priceToCoordinate: () => null, coordinateToPrice: (y: number) => 11.1 - y / 250 }).p;
    expect(() => draw(a)).not.toThrow();
    expect(draw(a).of('fillRect')).toEqual([]);
    expect(draw(a).of('stroke')).toEqual([]);
    const b = prim(P(), { priceToCoordinate: (p: number) => p, coordinateToPrice: () => null }).p;
    expect(() => draw(b)).not.toThrow();
    expect(draw(b).calls).toEqual([]);
  });
  it('a hand-built block with one NaN edge row (parse bypassed) → no throw, no NaN in any canvas call, the rest drawn', () => {
    const p0 = P();
    const bad: GgwVProfile = { ...p0, rows: p0.rows.map((x, i) => (i === 2 ? { ...x, hi: NaN } : x)) };
    const s = linear(9.9, 11.1, H);
    const { p } = prim(bad, s);
    let r!: ReturnType<typeof media>;
    expect(() => { r = draw(p); }).not.toThrow();
    noNaN(r);
    expect(r.of('fillRect')).toHaveLength(2 * 9);
  });
  it('priceBottom 0.25: a row on the volume rows is not drawn below tvcRegionH; ▼ at regionH − GGW_VP_MARK_BOTTOM only when served', () => {
    const region = tvcRegionH(H, 0.25);
    expect(region).toBe(225);
    const s = linear(10.25, 11.1, region);                 // rows 0, 1 sit under the price region
    const r = draw(prim(P(), s, 0.25).p);
    for (const f of r.of('fillRect')) expect(f.args[1] + f.args[3]).toBeLessThanOrEqual(region + 1e-9);
    const below = r.of('fillText');
    expect(below).toHaveLength(1);
    expect(below[0].args).toEqual(['▼', W - TVC_VP_MARK_INSET, region - GGW_VP_MARK_BOTTOM]);
    expect(below[0].fill).toBe(TVC_VP_VA_HEX);
    expect(below[0].font).toBe(`${TVC_VP_MARK_FONT_PX}px sans-serif`);
    const q = draw(prim(P({ off_text: { above: null, below: null } }), linear(10.25, 11.1, region), 0.25).p);
    expect(q.of('fillText')).toEqual([]);
  });
  it('never touches the time scale (no fractional logical): a throwing timeScale spy is never called; source has neither', () => {
    const timeScale = vi.fn(() => { throw new Error('timeScale used'); });
    const { p } = prim(P(), linear(9.9, 11.1, H), 0, { timeScale });
    expect(() => draw(p)).not.toThrow();
    expect(timeScale).not.toHaveBeenCalled();
    expect(SRC).not.toMatch(/logicalToCoordinate/);
    expect(SRC).not.toMatch(/timeScale\(/);
    expect(SRC).not.toMatch(/bounc/i);
    expect(SRC).not.toMatch(/@gmail/);
  });
});
