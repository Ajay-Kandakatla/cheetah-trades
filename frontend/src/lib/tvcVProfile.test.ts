/* ⇄📊 lib/tvcVProfile — the served profile on the TV chart's price mapping (2026-12-07, spec tvvp §3.2 / §4 WP-A).
 * Ajay 2026-12-07: "Also anyway to see volume profile from our Trading view chart?"
 * ONE ENGINE: with a linear mock series tvcVpGeom == the House ggwVpGeom over the same window. The scale maps every price
 * through the series' own priceToCoordinate (spied). Stretch to fit: the profile range first, then the levels rule.
 * Every drawing constant is pinned to components/GgwVolumeProfile.tsx's source; the hexes are derived, never typed.
 * NEGATIVES: no series / bad regionH / a null or NaN edge price / lo ≥ hi → null; autoscale keeps the SAME base object
 * for null / inside / NaN cases; an rgba colour has no hex; no "bounce" word, no email in the source. */
import { describe, expect, it, vi } from 'vitest';
import {
  GGW_VP_MARK_BOTTOM, GGW_VP_MARK_TOP, GGW_VP_POC_COLOR, GGW_VP_VA_COLOR, ggwVpGeom, ggwVpPriceRange,
  parseGgwVProfile, type GgwVProfile,
} from './ggwVProfile';
import { tvcCssHex, tvcLevelAutoscale, type TvcAutoscale, type TvcLevel } from './tvcLevels';
import {
  TVC_VP_MARK_FONT_PX, TVC_VP_MARK_INSET, TVC_VP_POC_ALPHA, TVC_VP_POC_DASH, TVC_VP_POC_HEX, TVC_VP_POC_ROW_W,
  TVC_VP_VA_ALPHA, TVC_VP_VA_DASH, TVC_VP_VA_HEX, tvcVpAutoscale, tvcVpGeom, tvcVpRange, tvcVpScale, type TvcPriceApi,
  TVC_VP_ROOM, tvcVpFirstGap, tvcVpLiveGap, tvcVpPassGap, type TvcVpPass,
} from './tvcVProfile';
import { GGW_VP_WIDTH_FRAC } from './ggwVProfile';
import { tvcInitialRange } from './tvcBars';

async function readRepo(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  return fs.readFileSync(`${(globalThis as any).process?.cwd?.() || '.'}/${rel}`, 'utf8');
}
const HOUSE_SRC = await readRepo('src/components/GgwVolumeProfile.tsx');
const OWN_SRC = await readRepo('src/lib/tvcVProfile.ts');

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

/** A linear series over [lo, hi] on [0, regionH] — the engine's mapping with no margins. */
function linear(lo: number, hi: number, regionH: number): TvcPriceApi & { p2c: any; c2p: any } {
  const p2c = vi.fn((p: number) => (1 - (p - lo) / (hi - lo)) * regionH);
  const c2p = vi.fn((y: number) => hi - (y / regionH) * (hi - lo));
  return { priceToCoordinate: p2c, coordinateToPrice: c2p, p2c, c2p };
}

describe('tvcVpScale', () => {
  it('hi = coordinateToPrice(0), lo = coordinateToPrice(regionH); y goes through the series priceToCoordinate', () => {
    const s = linear(9.9, 11.1, 240);
    const sc = tvcVpScale(s, 240)!;
    expect(s.c2p.mock.calls.map((c: any[]) => c[0]).sort((a: number, b: number) => a - b)).toEqual([0, 240]);
    expect(sc.hi).toBeCloseTo(11.1, 12);
    expect(sc.lo).toBeCloseTo(9.9, 12);
    expect(sc.top).toBe(GGW_VP_MARK_TOP);
    expect(sc.bottom).toBe(240 - GGW_VP_MARK_BOTTOM);
    expect(sc.y(10.5)).toBe(s.priceToCoordinate(10.5));
  });
  it('the geometry asks the series for each clipped row edge (spy)', () => {
    const s = linear(10.25, 10.75, 240);
    const g = tvcVpGeom(P(), s, 240, 600)!;
    const asked = new Set(s.p2c.mock.calls.map((c: any[]) => c[0]));
    const sc = tvcVpScale(linear(10.25, 10.75, 240), 240)!;
    for (const r of P().rows) {
      if (r.lo > sc.hi || r.hi < sc.lo) continue;
      expect(asked.has(Math.min(r.hi, sc.hi))).toBe(true);
      expect(asked.has(Math.max(r.lo, sc.lo))).toBe(true);
    }
    expect(g.rects.length).toBeGreaterThan(0);
  });
  it('NEGATIVE: series null / undefined, regionH 0 / negative / NaN / Infinity → null', () => {
    const s = linear(9.9, 11.1, 240);
    expect(tvcVpScale(null, 240)).toBeNull();
    expect(tvcVpScale(undefined, 240)).toBeNull();
    for (const h of [0, -5, NaN, Infinity]) expect(tvcVpScale(s, h)).toBeNull();
  });
  it('NEGATIVE: an edge price null / NaN, or lo ≥ hi → null', () => {
    const mk = (c2p: (y: number) => number | null): TvcPriceApi => ({ priceToCoordinate: () => 1, coordinateToPrice: c2p });
    expect(tvcVpScale(mk(() => null), 240)).toBeNull();
    expect(tvcVpScale(mk((y) => (y === 0 ? NaN : 1)), 240)).toBeNull();
    expect(tvcVpScale(mk((y) => (y === 0 ? 11 : null)), 240)).toBeNull();
    expect(tvcVpScale(mk(() => 5), 240)).toBeNull();                                 // lo == hi
    expect(tvcVpScale(mk((y) => (y === 0 ? 4 : 5)), 240)).toBeNull();                // inverted
  });
  it('NEGATIVE: priceToCoordinate null / NaN → y null (never a NaN)', () => {
    const sc = tvcVpScale({ priceToCoordinate: (p) => (p > 10 ? null : NaN), coordinateToPrice: (y) => 11 - y / 240 }, 240)!;
    expect(sc.y(10.5)).toBeNull();
    expect(sc.y(9.5)).toBeNull();
  });
});

describe('tvcVpGeom — ONE engine with the House', () => {
  it('with a linear series it equals ggwVpGeom(p, {lo, hi}, regionH, 0, width) on several windows', () => {
    for (const [lo, hi] of [[9.9, 11.1], [9.9, 10.85], [10.25, 11.1], [10.25, 10.75]]) {
      const s = linear(lo, hi, 240);
      const tv = tvcVpGeom(P(), s, 240, 600)!;
      const house = ggwVpGeom(P(), { lo, hi }, 240, 0, 600)!;
      expect(tv.rects.length).toBe(house.rects.length);
      tv.rects.forEach((r, i) => {
        const h = house.rects[i];
        expect(r.i).toBe(h.i);
        for (const k of ['y', 'h', 'x', 'buyW', 'sellW', 'buyOp', 'sellOp'] as const) expect(r[k]).toBeCloseTo(h[k], 9);
        expect([r.inVa, r.poc, r.title]).toEqual([h.inVa, h.poc, h.title]);
      });
      expect(tv.maxW).toBe(house.maxW);
      for (const k of ['pocY', 'vahY', 'valY'] as const) {
        if (house[k] == null) expect(tv[k]).toBeNull();
        else expect(tv[k]!).toBeCloseTo(house[k]!, 9);
      }
      expect(tv.above?.title ?? null).toBe(house.above?.title ?? null);
      expect(tv.below?.title ?? null).toBe(house.below?.title ?? null);
    }
  });
  it('the longest row is GGW_VP_WIDTH_FRAC × width, anchored at the right edge', () => {
    const g = tvcVpGeom(P(), linear(9.9, 11.1, 240), 240, 600)!;
    for (const r of g.rects) expect(r.x + r.sellW + r.buyW).toBeCloseTo(600, 9);
    expect(Math.max(...g.rects.map((r) => r.buyW + r.sellW))).toBeCloseTo(g.maxW, 9);
    expect(g.maxW).toBeCloseTo(0.3 * 600, 9);
  });
  it('NEGATIVE: p null / undefined, series null, a bad region → null', () => {
    const s = linear(9.9, 11.1, 240);
    expect(tvcVpGeom(null, s, 240, 600)).toBeNull();
    expect(tvcVpGeom(undefined, s, 240, 600)).toBeNull();
    expect(tvcVpGeom(P(), null, 240, 600)).toBeNull();
    expect(tvcVpGeom(P(), s, 0, 600)).toBeNull();
    expect(tvcVpGeom(P(), s, 240, NaN)).toBeNull();
  });
});

describe('tvcVpRange / tvcVpAutoscale — stretch to fit (his House pick, carried over)', () => {
  const base = (min: number, max: number, margins?: { above: number; below: number }): TvcAutoscale =>
    (margins ? { priceRange: { minValue: min, maxValue: max }, margins } : { priceRange: { minValue: min, maxValue: max } });
  it('tvcVpRange == ggwVpPriceRange (the House rule); NEGATIVE all-zero volume / null → null', () => {
    expect(tvcVpRange(P())).toEqual(ggwVpPriceRange(P()));
    expect(tvcVpRange(P())).toEqual({ lo: 10, hi: 11 });
    const zero = P({ rows: served().rows.map((r: number[]) => [r[0], r[1], 0, 0]), buy: 0, sell: 0, delta: 0 });
    expect(tvcVpRange(zero)).toBeNull();
    expect(tvcVpRange(null)).toBeNull();
    expect(tvcVpRange(undefined)).toBeNull();
  });
  it('widens min and max; margins are kept untouched', () => {
    const b = base(3, 4, { above: 0.1, below: 0.2 });
    const got = tvcVpAutoscale(b, { lo: 2.5, hi: 4.5 })!;
    expect(got.priceRange).toEqual({ minValue: 2.5, maxValue: 4.5 });
    expect(got.margins).toBe(b.margins);
    expect(tvcVpAutoscale(base(3, 4), { lo: 3.5, hi: 4.5 })!.priceRange).toEqual({ minValue: 3, maxValue: 4.5 });
    expect('margins' in tvcVpAutoscale(base(3, 4), { lo: 2, hi: 3.5 })!).toBe(false);
  });
  it('NEGATIVE: range inside → the SAME base object; range null → SAME; base null → null; priceRange null → base', () => {
    const b = base(3, 4);
    expect(tvcVpAutoscale(b, { lo: 3.2, hi: 3.8 })).toBe(b);
    expect(tvcVpAutoscale(b, { lo: 3, hi: 4 })).toBe(b);
    expect(tvcVpAutoscale(b, null)).toBe(b);
    expect(tvcVpAutoscale(b, undefined)).toBe(b);
    expect(tvcVpAutoscale(null, { lo: 1, hi: 2 })).toBeNull();
    const nil: TvcAutoscale = { priceRange: null };
    expect(tvcVpAutoscale(nil, { lo: 1, hi: 2 })).toBe(nil);
  });
  it('NEGATIVE: a NaN / Infinity base bound or range bound → base, never replaced', () => {
    const nb = base(NaN, 4);
    expect(tvcVpAutoscale(nb, { lo: 1, hi: 5 })).toBe(nb);
    const ib = base(3, Infinity);
    expect(tvcVpAutoscale(ib, { lo: 1, hi: 5 })).toBe(ib);
    const b = base(3, 4);
    expect(tvcVpAutoscale(b, { lo: NaN, hi: 5 })).toBe(b);
  });
  it('composition: the profile FIRST, then the levels rule (its one-series-height guard sees the stretched range)', () => {
    const lv = (price: number): TvcLevel => ({ side: 'entry', price, label: `T ${price}`, color: '#22c55e', dashed: false, ctx: false });
    const b = base(3, 4);
    const range = { lo: 2.5, hi: 4.5 };                   // stretched height 2 → a level up to 6.5 pulls the scale
    const near = tvcLevelAutoscale(tvcVpAutoscale(b, range), [lv(6)])!;
    expect(near.priceRange!.maxValue).toBeGreaterThanOrEqual(6);
    expect(near.priceRange!.minValue).toBeLessThanOrEqual(2.5);
    const alone = tvcLevelAutoscale(b, [lv(6)])!;         // without the profile the guard (height 1) ignores 6
    expect(alone).toBe(b);
    const far = tvcLevelAutoscale(tvcVpAutoscale(b, range), [lv(9)])!;
    expect(far.priceRange).toEqual({ minValue: 2.5, maxValue: 4.5 });
  });
});

describe('constants — pinned to the House component, hexes derived', () => {
  it('each drawing constant == the literal in components/GgwVolumeProfile.tsx', () => {
    expect(HOUSE_SRC).toMatch(new RegExp(`stroke=\\{GGW_VP_POC_COLOR\\}[^>]*strokeDasharray="${TVC_VP_POC_DASH.join(',')}"`));
    expect(HOUSE_SRC).toMatch(new RegExp(`strokeDasharray="${TVC_VP_POC_DASH.join(',')}"\\s+opacity=\\{${TVC_VP_POC_ALPHA}\\}`));
    expect(HOUSE_SRC).toMatch(new RegExp(`strokeDasharray="${TVC_VP_VA_DASH.join(',')}"\\s+opacity=\\{${TVC_VP_VA_ALPHA}\\}`));
    expect(HOUSE_SRC).toMatch(new RegExp(`stroke=\\{GGW_VP_POC_COLOR\\}\\s+strokeWidth=\\{${TVC_VP_POC_ROW_W}\\}`));
    expect(HOUSE_SRC).toMatch(new RegExp(`fontSize=\\{${TVC_VP_MARK_FONT_PX}\\}`));
    expect(HOUSE_SRC).toMatch(new RegExp(`plotW - ${TVC_VP_MARK_INSET}\\}`));
    expect(TVC_VP_POC_DASH).toEqual([4, 3]);
    expect(TVC_VP_VA_DASH).toEqual([1, 3]);
  });
  it('the hexes are the ones inside the House CSS colours (derived, not typed); NEGATIVE rgba → null', () => {
    expect(TVC_VP_POC_HEX).toBe(/#[0-9a-f]{3,8}/i.exec(GGW_VP_POC_COLOR)![0]);
    expect(TVC_VP_VA_HEX).toBe(/#[0-9a-f]{3,8}/i.exec(GGW_VP_VA_COLOR)![0]);
    expect(TVC_VP_POC_HEX).toBe(tvcCssHex(GGW_VP_POC_COLOR));
    expect(tvcCssHex('rgba(1,2,3,0.5)')).toBeNull();
    expect(tvcCssHex(null)).toBeNull();
    expect(tvcCssHex(undefined)).toBeNull();
    expect(tvcCssHex('')).toBeNull();
  });
  it('source: no "bounce" word, no email, never re-bins (no PROFILE_BUCKETS / VALUE_AREA_PCT logic here)', () => {
    expect(OWN_SRC).not.toMatch(/bounc/i);
    expect(OWN_SRC).not.toMatch(/@gmail|@[a-z0-9-]+\.(com|dev)/i);
    expect(OWN_SRC).not.toMatch(/logicalToCoordinate|timeScale\(/);
  });
});

/* ── 📊 room for the profile (2026-12-10, spec tvvp2 rev 2 §3.1 / §4 WP-A) ──
 * Ajay 2026-12-10: "also can you add back volume profile to watch list please"
 * The check values of §3.1, the first-view rule (smallest whole gap), the live gap of the first view's own span == the
 * first gap, the pass chooser's order. NEGATIVES: room off / junk span / junk frac / junk served → served unchanged; the
 * defect the wait prevents (waiting null → 38); no 0.3 literal and no delta / order-flow / b-word in the added code. */
describe('📊 room — tvcVpFirstGap / tvcVpLiveGap / tvcVpPassGap (12-10 tvvp2)', () => {
  const first = (n: number, served = 12) => tvcVpFirstGap(served, true, tvcInitialRange(n, n, 0));
  const pass = (o: Partial<TvcVpPass>): TvcVpPass => ({
    served: 12, room: true, fresh: false, zeroGap: tvcInitialRange(232, 232, 0), waiting: null, visible: null, ...o,
  });

  it('the §3.1 check values (served 12)', () => {
    expect(first(232)).toBe(100);
    expect(first(30)).toBe(14);
    expect(tvcVpLiveGap(12, true, { from: -0.5, to: 331 })).toBe(100);
    expect(tvcVpLiveGap(12, true, { from: 107, to: 231 })).toBe(38);
    expect(tvcVpLiveGap(12, true, { from: 10, to: 30 })).toBe(12);
    expect(tvcVpLiveGap(12, true, { from: 0, to: 99 })).toBe(30);
  });

  it('first-view rule: the smallest whole gap with gap ≥ frac × (c0 + gap); the live gap of that view == the first gap', () => {
    const f = GGW_VP_WIDTH_FRAC;
    for (const n of [1, 2, 30, 126, 232, 288, 1000]) {
      const z = tvcInitialRange(n, n, 0)!;
      const c0 = z.to - z.from + 1;
      const g = tvcVpFirstGap(0, true, z);
      expect(g, `n ${n}`).toBeGreaterThanOrEqual(f * (c0 + g));
      expect(g - 1, `n ${n}`).toBeLessThan(f * (c0 + g - 1));
      const v = tvcInitialRange(n, n, g)!;
      expect(tvcVpLiveGap(0, true, v), `n ${n}`).toBe(g);
      expect(first(n), `n ${n}`).toBe(Math.max(12, g));
    }
  });

  it('default frac is GGW_VP_WIDTH_FRAC (another argument → the answer follows); TVC_VP_ROOM is on', () => {
    const z = tvcInitialRange(232, 232, 0);
    expect(tvcVpFirstGap(12, true, z)).toBe(tvcVpFirstGap(12, true, z, GGW_VP_WIDTH_FRAC));
    expect(tvcVpFirstGap(12, true, z, 0.5)).toBe(233);                       // ceil(0.5 × 232.5 / 0.5)
    expect(tvcVpLiveGap(12, true, { from: 0, to: 99 }, 0.5)).toBe(50);
    expect(tvcVpPassGap(pass({ fresh: true }), 0.5)).toBe(233);
    expect(TVC_VP_ROOM).toBe(true);
  });

  it('NEGATIVE — room off / null span / NaN or Infinity bound / to < from → servedGap unchanged', () => {
    const z = tvcInitialRange(232, 232, 0);
    expect(tvcVpFirstGap(12, false, z)).toBe(12);
    expect(tvcVpLiveGap(12, false, { from: 0, to: 99 })).toBe(12);
    expect(tvcVpFirstGap(12, true, null)).toBe(12);
    expect(tvcVpLiveGap(12, true, null)).toBe(12);
    for (const bad of [{ from: NaN, to: 99 }, { from: 0, to: NaN }, { from: -Infinity, to: 99 }, { from: 0, to: Infinity }, { from: 99, to: 0 }]) {
      expect(tvcVpFirstGap(12, true, bad), JSON.stringify(bad)).toBe(12);
      expect(tvcVpLiveGap(12, true, bad), JSON.stringify(bad)).toBe(12);
    }
  });

  it('NEGATIVE — frac 0 / 1 / −1 / NaN → servedGap; servedGap NaN → NaN back (unchanged); never below servedGap', () => {
    const z = tvcInitialRange(232, 232, 0);
    for (const fr of [0, 1, -1, NaN, Infinity]) {
      expect(tvcVpFirstGap(12, true, z, fr), String(fr)).toBe(12);
      expect(tvcVpLiveGap(12, true, { from: 0, to: 99 }, fr), String(fr)).toBe(12);
    }
    expect(tvcVpFirstGap(NaN, true, z)).toBeNaN();
    expect(tvcVpLiveGap(NaN, true, { from: 0, to: 99 })).toBeNaN();
    expect(tvcVpFirstGap(500, true, tvcInitialRange(30, 30, 0))).toBe(500);
    expect(tvcVpLiveGap(500, true, { from: 0, to: 5 })).toBe(500);
    expect(tvcVpFirstGap(Infinity, true, z)).toBe(Infinity);
  });

  it('tvcVpPassGap: fresh → the first gap whatever waiting / visible say; a held wait wins over the live span', () => {
    expect(tvcVpPassGap(pass({ fresh: true }))).toBe(100);
    expect(tvcVpPassGap(pass({ fresh: true, waiting: 7, visible: { from: 107, to: 231 } }))).toBe(100);
    expect(tvcVpPassGap(pass({ fresh: true, waiting: 500, visible: { from: 0, to: 99 } }))).toBe(100);
    expect(tvcVpPassGap(pass({ waiting: 100, visible: { from: 107, to: 231 } }))).toBe(100);
    expect(tvcVpPassGap(pass({ visible: { from: 0, to: 99 } }))).toBe(30);
  });

  it('NEGATIVE — tvcVpPassGap: no wait → the live gap 38 (the defect the wait prevents)', () => {
    expect(tvcVpPassGap(pass({ waiting: null, visible: { from: 107, to: 231 } }))).toBe(38);
  });

  it('NEGATIVE — tvcVpPassGap: room off → served for every combination', () => {
    for (const fresh of [true, false]) {
      for (const waiting of [null, 100, NaN]) {
        for (const visible of [null, { from: 107, to: 231 }, { from: -0.5, to: 331 }]) {
          expect(tvcVpPassGap(pass({ room: false, fresh, waiting, visible })), JSON.stringify({ fresh, waiting, visible })).toBe(12);
        }
      }
    }
    expect(tvcVpPassGap(pass({ room: false, served: NaN, fresh: true }))).toBeNaN();
  });

  it('NEGATIVE — tvcVpPassGap: waiting NaN / Infinity / below served → ignored (live gap)', () => {
    for (const waiting of [NaN, Infinity, -Infinity, 11, 0]) {
      expect(tvcVpPassGap(pass({ waiting, visible: { from: 107, to: 231 } })), String(waiting)).toBe(38);
    }
    expect(tvcVpPassGap(pass({ waiting: 12, visible: { from: 107, to: 231 } }))).toBe(12);    // == served is a held gap
  });

  it('NEGATIVE — tvcVpPassGap: not fresh, no wait, visible null → served, never the first gap', () => {
    expect(tvcVpPassGap(pass({ visible: null }))).toBe(12);
    expect(tvcVpPassGap(pass({ visible: null }))).not.toBe(tvcVpFirstGap(12, true, tvcInitialRange(232, 232, 0)));
  });

  it('NEGATIVE source pins: the added code holds no 0.3 literal and no delta / order-flow / b-word', () => {
    const at = OWN_SRC.indexOf('room for the profile (2026-12-10');
    expect(at).toBeGreaterThan(0);
    const added = OWN_SRC.slice(at);
    expect(OWN_SRC).not.toMatch(/(^|[^\d.])0?\.3(?!\d)/m);
    expect(added).not.toMatch(/delta|order-?flow|bounc/i);
    expect(added).toMatch(/GGW_VP_WIDTH_FRAC/);
    expect(OWN_SRC).toMatch(/import \{[^}]*GGW_VP_WIDTH_FRAC[^}]*\} from '\.\/ggwVProfile'/);
  });
});
