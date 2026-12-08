/* 📊 lib/ggwVProfile — ggwVpGeomOn, the y-agnostic body of the House geometry (2026-12-07, spec tvvp §3.1 / §4 WP-A).
 * Ajay 2026-12-07: "Also anyway to see volume profile from our Trading view chart?"
 * House byte-identity: ggwVpGeom deep-equals the golden captured from origin/main ba98c4fe BEFORE the edit (the served()
 * block of ggwVProfile.test.ts over ALL / clipped-top / clipped-bottom / flat; the real night-fixture block over its own
 * range and a half range). NEGATIVES: a null / NaN y drops that row only (rest unchanged, all finite); a NaN POC y →
 * pocY null; every bad scale / plotW / frac / p / [] → null. */
import { describe, expect, it } from 'vitest';
import { yFor, type Domain } from './chartMaps';
import {
  GGW_VP_MARK_BOTTOM, GGW_VP_MARK_TOP, ggwVpGeom, ggwVpGeomOn, parseGgwVProfile, type GgwVpScale, type GgwVProfile,
} from './ggwVProfile';
import { parseGgw } from './gajjalaWatch';

async function readRepo(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  return fs.readFileSync(`${(globalThis as any).process?.cwd?.() || '.'}/${rel}`, 'utf8');
}
const GOLD: any = JSON.parse(await readRepo('src/lib/__fixtures__/ggwVpGeom_house_2026_12_07.golden.json'));
const NIGHT: any = JSON.parse(await readRepo('src/components/__fixtures__/gajjala_watch_night_2026_12_06.json'));

const r2 = (x: number) => Math.round(x * 100) / 100;
const BUY = [100, 200, 300, 400, 1000, 600, 500, 300, 200, 100];
const SELL = [100, 100, 200, 300, 500, 1400, 400, 200, 100, 50];
const sum = (a: number[]) => a.reduce((s, x) => s + x, 0);
/** == ggwVProfile.test.ts served() (the golden was captured from this block). */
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
const FLAT = () => P({ rows: [[5, 5, 300, 100]], poc_i: 0, val_i: 0, vah_i: 0, poc: 5, val: 5, vah: 5, lo: 5, hi: 5 });
const REAL: GgwVProfile = ((parseGgw(NIGHT.at_night) as any).rows.find((r: any) => r.vprofile) as any).vprofile;
const profileOf = (src: string): GgwVProfile => (src === 'served' ? P() : src === 'flat' ? FLAT() : REAL);
const H = 190, PAD = 10, W = 560;
const ALL: Domain = { lo: 9.9, hi: 11.1 };
const houseScale = (d: Domain, h = H, pad = PAD): GgwVpScale => ({
  lo: d.lo, hi: d.hi, y: (v) => yFor(v, d, h, pad), top: pad + GGW_VP_MARK_TOP, bottom: h - pad - GGW_VP_MARK_BOTTOM,
});
function allFinite(x: unknown): boolean {
  if (typeof x === 'number') return Number.isFinite(x);
  if (Array.isArray(x)) return x.every(allFinite);
  if (x && typeof x === 'object') return Object.values(x).every(allFinite);
  return true;
}

describe('ggwVpGeom — House output byte-identical to the pre-edit golden', () => {
  it('the golden carries the six cases and the real block is the same symbol', () => {
    expect(GOLD.cases.map((c: any) => c.name)).toEqual([
      'served_all', 'served_clipped_top', 'served_clipped_bottom', 'served_flat', 'real_own_range', 'real_half_range',
    ]);
    expect(GOLD.realSymbol).toBe(((parseGgw(NIGHT.at_night) as any).rows.find((r: any) => r.vprofile) as any).symbol);
  });
  for (const name of ['served_all', 'served_clipped_top', 'served_clipped_bottom', 'served_flat', 'real_own_range', 'real_half_range']) {
    it(`${name}: ggwVpGeom deep-equals the golden (JSON round-trip identical)`, () => {
      const c = GOLD.cases.find((x: any) => x.name === name);
      const g = ggwVpGeom(profileOf(c.src), c.domain, c.H, c.padY, c.plotW);
      expect(g).not.toBeNull();
      expect(JSON.parse(JSON.stringify(g))).toEqual(c.geom);
      expect(JSON.stringify(g)).toBe(JSON.stringify(c.geom));
    });
  }
  it('the golden exercises ▲ and ▼ (the marker offsets are covered)', () => {
    expect(GOLD.cases.find((c: any) => c.name === 'served_clipped_top').geom.above).not.toBeNull();
    expect(GOLD.cases.find((c: any) => c.name === 'served_clipped_bottom').geom.below).not.toBeNull();
  });
  it('GGW_VP_MARK_TOP 7, GGW_VP_MARK_BOTTOM 2 (the old literals padY + 7 / H − padY − 2)', () => {
    expect(GGW_VP_MARK_TOP).toBe(7);
    expect(GGW_VP_MARK_BOTTOM).toBe(2);
    const g = ggwVpGeom(P(), { lo: 10.25, hi: 10.75 }, H, PAD, W)!;
    expect(g.above!.y).toBe(PAD + 7);
    expect(g.below!.y).toBe(H - PAD - 2);
  });
});

describe('ggwVpGeomOn', () => {
  it('with the House yFor scale it equals ggwVpGeom (one body)', () => {
    for (const d of [ALL, { lo: 9.9, hi: 10.85 }, { lo: 10.25, hi: 11.1 }]) {
      expect(ggwVpGeomOn(P(), houseScale(d), W)).toEqual(ggwVpGeom(P(), d, H, PAD, W));
    }
    const rd = { lo: REAL.lo, hi: REAL.hi };
    expect(ggwVpGeomOn(REAL, houseScale(rd, 240, 8), 400)).toEqual(ggwVpGeom(REAL, rd, 240, 8, 400));
  });
  it('the markers sit at the scale top / bottom it is given', () => {
    const s = { ...houseScale({ lo: 10.25, hi: 10.75 }), top: 3, bottom: 99 };
    const g = ggwVpGeomOn(P(), s, W)!;
    expect(g.above!.y).toBe(3);
    expect(g.below!.y).toBe(99);
  });
  it('NEGATIVE: y → null for one row\'s edge drops THAT row only; the rest unchanged; every number finite', () => {
    const base = houseScale(ALL);
    const ref = ggwVpGeomOn(P(), base, W)!;
    const s: GgwVpScale = { ...base, y: (v) => (v === 10.3 ? null : base.y(v)) };      // row 2's top / row 3's bottom
    const g = ggwVpGeomOn(P(), s, W)!;
    expect(g.rects.map((r) => r.i)).toEqual([0, 1, 4, 5, 6, 7, 8, 9]);
    expect(g.rects).toEqual(ref.rects.filter((r) => r.i !== 2 && r.i !== 3));
    expect(g.maxW).toBe(ref.maxW);
    expect(allFinite({ ...g, pocY: g.pocY ?? 0, vahY: g.vahY ?? 0, valY: g.valY ?? 0 })).toBe(true);
    expect(JSON.stringify(g)).not.toMatch(/NaN|Infinity/);
  });
  it('NEGATIVE: y → NaN / Infinity for one row drops it too (no NaN in any rect)', () => {
    const base = houseScale(ALL);
    const g = ggwVpGeomOn(P(), { ...base, y: (v) => (v === 10.1 ? NaN : v === 10.9 ? Infinity : base.y(v)) }, W)!;
    expect(g.rects.map((r) => r.i)).toEqual([2, 3, 4, 5, 6, 7]);
    for (const r of g.rects) expect(allFinite(r)).toBe(true);
  });
  it('NEGATIVE: y → NaN for the POC → pocY null (VAH / VAL kept)', () => {
    const base = houseScale(ALL);
    const g = ggwVpGeomOn(P(), { ...base, y: (v) => (v === 10.55 ? NaN : base.y(v)) }, W)!;
    expect(g.pocY).toBeNull();
    expect(g.vahY).toBe(base.y(10.8));
    expect(g.valY).toBe(base.y(10.3));
  });
  it('NEGATIVE: a non-finite lo / hi / top / bottom / plotW / frac, y not a function, p null, rows [] → null', () => {
    const s = houseScale(ALL);
    for (const k of ['lo', 'hi', 'top', 'bottom'] as const) {
      for (const bad of [NaN, Infinity, undefined as unknown as number]) {
        expect(ggwVpGeomOn(P(), { ...s, [k]: bad }, W)).toBeNull();
      }
    }
    expect(ggwVpGeomOn(P(), s, NaN)).toBeNull();
    expect(ggwVpGeomOn(P(), s, W, NaN)).toBeNull();
    expect(ggwVpGeomOn(P(), { ...s, y: null as any }, W)).toBeNull();
    expect(ggwVpGeomOn(P(), null as any, W)).toBeNull();
    expect(ggwVpGeomOn(null as any, s, W)).toBeNull();
    expect(ggwVpGeomOn({ ...P(), rows: [] }, s, W)).toBeNull();
  });
  it('NEGATIVE: the House wrapper keeps its own guards (non-finite domain / H / padY → null)', () => {
    expect(ggwVpGeom(P(), { lo: NaN, hi: 11 }, H, PAD, W)).toBeNull();
    expect(ggwVpGeom(P(), ALL, NaN, PAD, W)).toBeNull();
    expect(ggwVpGeom(P(), ALL, H, NaN, W)).toBeNull();
    expect(ggwVpGeom(P(), undefined as any, H, PAD, W)).toBeNull();
  });
});
