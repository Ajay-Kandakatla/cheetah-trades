/* 📊 lib/ggwVProfile — parse, the toggle key, the geometry (2026-11-29, spec vprofile rev 2 §3.5 / §4 WP fe).
 * Ajay 2026-11-29: "Can you draw me a volume profile with Delta please on our charts in watch list from Previous day
 * market open to current please? Like the one on Trading view". Then: "Ignore the delta..I have to learn that concept
 * for now I will stick with Gajjals.. Just do the volume profile" — one bar per row by total volume, one opacity per
 * VA side (NEGATIVES: a legacy four-number block reads volume-only; no side field on a row or a rect).
 * Every expected number is computed from the lib's own constants and yFor (the chart's mapping) — none typed.
 * NEGATIVES: the backend served() junk list → null; all-zero → null; flat → min height, no NaN; off-domain lines → null;
 * the VA lines at the outer row edges, NOT at the served mids (C5); a decreasing row → null, equal edges parsed (C7). */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { shortVol, yFor, type Domain } from './chartMaps';
import {
  GGW_VP_LEGACY_ROW_LEN, GGW_VP_MAX_ROWS, GGW_VP_MIN_ROW_H, GGW_VP_OPACITY, GGW_VP_OUT_VA_DIM, GGW_VP_PX_DPS,
  GGW_VP_ROW_GAP, GGW_VP_ROW_LEN, GGW_VP_STORED_KEYS, GGW_VP_WIDTH_FRAC, GGW_VPROFILE_KEY, ggwVpBySymbol, ggwVpGeom, ggwVpPriceRange, parseGgwVProfile,
  readGgwVProfile, saveGgwVProfile, type GgwVProfile,
} from './ggwVProfile';

const r2 = (x: number) => Math.round(x * 100) / 100;
const VOL = [200, 300, 500, 700, 1500, 2000, 900, 500, 300, 150];
const sum = (a: number[]) => a.reduce((s, x) => s + x, 0);
/** A served block in the §3.4 shape: 10 rows 10.00 … 11.00 of [lo, hi, volume], POC row 5 (the heaviest), VA 3 … 7. */
function served(o: Record<string, unknown> = {}): any {
  const rows = VOL.map((v, i) => [r2(10 + i * 0.1), r2(10 + (i + 1) * 0.1), v]);
  return {
    rows, poc_i: 5, val_i: 3, vah_i: 7, poc: 10.55, val: 10.35, vah: 10.75, lo: 10, hi: 11, bars: 120,
    from_et: '2026-11-25 09:30', to_et: '2026-11-27 16:59', prev_session: '2026-11-25', prev_missing: false, px_dp: 2,
    method: 'volume_at_price_1m', as_of: '2026-11-27 17:00', stale: false, title: 'SERVED TITLE',
    row_text: '{lo}–{hi} · {vol} shares', poc_text: 'SERVED POC',
    off_text: { above: '▲ {pct}% ABOVE', below: '▼ {pct}% BELOW' }, ...o,
  };
}
/** The SAME profile as an older server stored / served it: four numbers per row (two parts) + sided totals. */
function legacy(o: Record<string, unknown> = {}): any {
  const rows = VOL.map((v, i) => [r2(10 + i * 0.1), r2(10 + (i + 1) * 0.1), Math.floor(v / 3), v - Math.floor(v / 3)]);
  const a = sum(rows.map((r) => r[2])); const b = sum(rows.map((r) => r[3]));
  return served({ rows, buy: a, sell: b, delta: a - b, method: 'bar_direction_1m', ...o });
}
const P = (o: Record<string, unknown> = {}) => parseGgwVProfile(served(o)) as GgwVProfile;
const H = 190;
const PAD = 10;
const ALL: Domain = { lo: 9.9, hi: 11.1 };
function allFinite(x: unknown): boolean {
  if (typeof x === 'number') return Number.isFinite(x);
  if (Array.isArray(x)) return x.every(allFinite);
  if (x && typeof x === 'object') return Object.values(x).every(allFinite);
  return true;
}
async function readRepo(rel: string): Promise<string | null> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const path = `${(globalThis as any).process?.cwd?.() || '.'}/${rel}`;
  return fs.existsSync(path) ? fs.readFileSync(path, 'utf8') : null;
}
const VPY: string | null = await readRepo('../backend/chart_maps/gajjala_watch/vprofile.py');

afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('parseGgwVProfile', () => {
  it('a valid block → typed rows of [lo, hi, volume], every served word kept', () => {
    const p = P();
    expect(p.rows).toHaveLength(10);
    expect(p.rows[5]).toEqual({ lo: 10.5, hi: 10.6, vol: 2000 });
    expect([p.poc_i, p.val_i, p.vah_i]).toEqual([5, 3, 7]);
    expect(p.title).toBe('SERVED TITLE');
    expect(p.off_text).toEqual({ above: '▲ {pct}% ABOVE', below: '▼ {pct}% BELOW' });
    expect(p.prev_missing).toBe(false);
    expect(p.stale).toBe(false);
  });
  it('NEGATIVE junk list (backend served()) → null', () => {
    for (const j of [null, undefined, 5, 'x', [], [served()]]) expect(parseGgwVProfile(j), String(j)).toBeNull();
    for (const k of GGW_VP_STORED_KEYS) {
      const b = served();
      delete b[k];
      expect(parseGgwVProfile(b), `missing ${k}`).toBeNull();
    }
    const rows = () => served().rows.map((r: number[]) => [...r]);
    const withRow = (i: number, r: unknown) => { const rs = rows(); rs[i] = r; return served({ rows: rs }); };
    expect(parseGgwVProfile(withRow(2, [10.2, 10.3])), 'row of 2').toBeNull();
    expect(parseGgwVProfile(withRow(2, [10.2, 10.3, 5, 5, 5])), 'row of 5').toBeNull();
    expect(parseGgwVProfile(withRow(2, [10.2, NaN, 5])), 'NaN in a row').toBeNull();
    expect(parseGgwVProfile(withRow(2, [10.2, 10.3, Infinity])), 'inf in a row').toBeNull();
    expect(parseGgwVProfile(withRow(2, [10.2, 10.3, '5'])), 'a string in a row').toBeNull();
    expect(parseGgwVProfile(withRow(2, [10.35, 10.3, 5])), 'lo > hi').toBeNull();
    expect(parseGgwVProfile(withRow(2, [10.2, 10.3, -1])), 'negative volume').toBeNull();
    expect(parseGgwVProfile(withRow(2, [10.2, 10.3, 5, -1])), 'a legacy row with a negative part').toBeNull();
    expect(parseGgwVProfile(withRow(2, [10.05, 10.3, 5])), 'C7: lo below the previous row lo').toBeNull();
    expect(parseGgwVProfile(withRow(2, [10.2, 10.15, 5])), 'hi below the previous row hi (and lo > hi)').toBeNull();
    expect(parseGgwVProfile(served({ rows: [] })), 'no rows').toBeNull();
    expect(parseGgwVProfile(served({ rows: 'x' })), 'rows not a list').toBeNull();
    const many = Array.from({ length: GGW_VP_MAX_ROWS + 1 }, (_, i) => [i, i + 1, 1]);
    expect(parseGgwVProfile(served({ rows: many, poc_i: 0, val_i: 0, vah_i: 0 })), 'too many rows').toBeNull();
    for (const [k, v] of [['poc_i', 10], ['val_i', -1], ['vah_i', 1.5], ['poc_i', null]] as const) {
      expect(parseGgwVProfile(served({ [k]: v })), `${k} ${v}`).toBeNull();
    }
    expect(parseGgwVProfile(served({ px_dp: 3 })), 'px_dp 3').toBeNull();
    expect(parseGgwVProfile(served({ poc: NaN })), 'NaN poc').toBeNull();
    expect(parseGgwVProfile(served({ bars: Infinity })), 'inf bars').toBeNull();
  });
  it('an OLD-shape block (four numbers per row + buy / sell / delta keys) → volume-only rows, extra keys ignored', () => {
    const old = parseGgwVProfile(legacy())!;
    expect(old).not.toBeNull();
    expect(old.rows).toEqual(P().rows);                                    // the two parts added == the volume
    for (const r of old.rows) expect(Object.keys(r).sort()).toEqual(['hi', 'lo', 'vol']);
    for (const k of ['buy', 'sell', 'delta']) expect(k in old, k).toBe(false);
    expect(GGW_VP_LEGACY_ROW_LEN).toBe(GGW_VP_ROW_LEN + 1);
  });
  it('NEGATIVE a parsed block carries no side key, even when the server sent one', () => {
    for (const k of ['buy', 'sell', 'delta']) expect(k in P({ buy: 1, sell: 2, delta: -1 }), k).toBe(false);
  });
  it('C7: duplicate neighbouring edges (non-decreasing) → parsed, not null', () => {
    const rows = [[9.5, 9.5, 15], [9.5, 9.51, 6], [9.51, 9.51, 1], [9.51, 9.52, 4]];
    const p = parseGgwVProfile(served({ rows, poc_i: 0, val_i: 0, vah_i: 1, px_dp: GGW_VP_PX_DPS[1], lo: 9.5, hi: 9.52 }));
    expect(p).not.toBeNull();
    expect(p!.rows.map((r) => r.lo)).toEqual([9.5, 9.5, 9.51, 9.51]);
  });
  it('the transport mirrors equal the backend constants (tape.PROFILE_BUCKETS, si_poc.PX_DP)', async () => {
    const tape = await readRepo('../backend/orderflow/tape.py');
    const sp = await readRepo('../backend/chart_maps/gajjala/si_poc.py');
    expect(Number(/^PROFILE_BUCKETS = (\d+)/m.exec(tape || '')?.[1])).toBe(GGW_VP_MAX_ROWS);
    expect([2, Number(/^PX_DP = (\d+)/m.exec(sp || '')?.[1])]).toEqual([...GGW_VP_PX_DPS]);
  });
  it.skipIf(!VPY)('the stored keys equal backend vprofile.STORED_KEYS (WAITING until the be package lands)', () => {
    const m = /^STORED_KEYS = \(([\s\S]*?)\)\s*$/m.exec(VPY || '');
    const keys = [...(m?.[1] || '').matchAll(/"([^"]+)"/g)].map((x) => x[1]);
    expect(keys).toEqual([...GGW_VP_STORED_KEYS]);
    expect(Number(/^ROW_LEN = (\d+)/m.exec(VPY || '')?.[1])).toBe(GGW_VP_ROW_LEN);
    expect(Number(/^LEGACY_ROW_LEN = (\d+)/m.exec(VPY || '')?.[1])).toBe(GGW_VP_LEGACY_ROW_LEN);
  });
});

describe('the toggle key (default ON)', () => {
  function stub(m: Map<string, string>, throws = false) {
    const s = {
      getItem: vi.fn((k: string) => { if (throws) throw new Error('blocked'); return m.has(k) ? m.get(k)! : null; }),
      setItem: vi.fn((k: string, v: string) => { m.set(k, v); }),
      removeItem: vi.fn((k: string) => { m.delete(k); }),
    };
    vi.stubGlobal('localStorage', s);
    return s;
  }
  it("absent → ON; '0' → off; 'x' → ON; getItem throws → ON", () => {
    const m = new Map<string, string>();
    stub(m);
    expect(readGgwVProfile()).toBe(true);
    m.set(GGW_VPROFILE_KEY, '0');
    expect(readGgwVProfile()).toBe(false);
    m.set(GGW_VPROFILE_KEY, 'x');
    expect(readGgwVProfile()).toBe(true);
    stub(m, true);
    expect(readGgwVProfile()).toBe(true);
  });
  it("save(false) → '0'; save(true) → removeItem", () => {
    const m = new Map<string, string>();
    const s = stub(m);
    saveGgwVProfile(false);
    expect(m.get(GGW_VPROFILE_KEY)).toBe('0');
    saveGgwVProfile(true);
    expect(s.removeItem).toHaveBeenCalledWith(GGW_VPROFILE_KEY);
    expect(m.has(GGW_VPROFILE_KEY)).toBe(false);
  });
});

describe('ggwVpBySymbol', () => {
  it('symbol → block; rows with null / no block are left out', () => {
    const p = P();
    expect(ggwVpBySymbol([{ symbol: 'A', vprofile: p }, { symbol: 'B', vprofile: null }, { symbol: 'C' }])).toEqual({ A: p });
  });
});

describe('ggwVpGeom', () => {
  for (const plotW of [560, 1180]) {
    it(`plotW ${plotW}: POC row width == maxW == frac × plotW; ONE width per row ∝ its volume; inside [plotW − maxW, plotW]`, () => {
      const p = P();
      const g = ggwVpGeom(p, ALL, H, PAD, plotW)!;
      const maxW = GGW_VP_WIDTH_FRAC * plotW;
      expect(g.maxW).toBeCloseTo(maxW, 9);
      expect(g.rects).toHaveLength(10);
      const maxT = Math.max(...VOL);
      const poc = g.rects.find((r) => r.poc)!;
      expect(poc.i).toBe(5);
      expect(poc.w).toBeCloseTo(maxW, 9);
      for (const r of g.rects) {
        expect(r.w).toBeCloseTo((VOL[r.i] / maxT) * maxW, 9);
        expect(r.x).toBeCloseTo(plotW - r.w, 9);
        expect(r.x).toBeGreaterThanOrEqual(plotW - maxW - 1e-9);
        expect(r.x + r.w).toBeLessThanOrEqual(plotW + 1e-9);
      }
      expect(allFinite(g)).toBe(true);
    });
  }
  it('rows wholly above / below the domain are not drawn and make ▲ / ▼; a partial row is clipped to the domain', () => {
    const p = P();
    const d: Domain = { lo: 10.25, hi: 10.75 };
    const g = ggwVpGeom(p, d, H, PAD, 560)!;
    const drawn = g.rects.map((r) => r.i);
    expect(drawn).toEqual([2, 3, 4, 5, 6, 7]);
    const total = sum(VOL);
    const below = VOL[0] + VOL[1];
    const above = VOL[8] + VOL[9];
    expect(g.below!.title).toBe(`▼ ${Math.round((100 * below) / total)}% BELOW`);
    expect(g.above!.title).toBe(`▲ ${Math.round((100 * above) / total)}% ABOVE`);
    expect(g.above!.y).toBe(PAD + 7);
    expect(g.below!.y).toBe(H - PAD - 2);
    /* row 2 (10.20–10.30) clipped at the bottom to 10.25 */
    const r2c = g.rects.find((r) => r.i === 2)!;
    const yTop = yFor(10.3, d, H, PAD);
    const yBot = yFor(10.25, d, H, PAD);
    const h = Math.max(yBot - yTop - GGW_VP_ROW_GAP, GGW_VP_MIN_ROW_H);
    expect(r2c.h).toBeCloseTo(h, 9);
    expect(r2c.y).toBeCloseTo((yTop + yBot) / 2 - h / 2, 9);
    for (const r of g.rects) {
      expect(r.y).toBeGreaterThanOrEqual(PAD - 1e-9);
      expect(r.y + r.h).toBeLessThanOrEqual(H - PAD + 1e-9);
    }
  });
  it("an off share that rounds to 0 prints '<1'; NEGATIVE no off volume → no marker; a null off_text → no marker", () => {
    const rows = served().rows.map((r: number[]) => [...r]);
    rows[9] = [10.9, 11, 1];
    const p = P({ rows });
    const g = ggwVpGeom(p, { lo: 9.9, hi: 10.85 }, H, PAD, 560)!;
    expect(g.above!.title).toBe('▲ <1% ABOVE');
    expect(g.below).toBeNull();
    const g2 = ggwVpGeom(P({ off_text: { above: null, below: null } }), { lo: 10.25, hi: 10.75 }, H, PAD, 560)!;
    expect(g2.above).toBeNull();
    expect(g2.below).toBeNull();
  });
  it('NEGATIVE flat (1 row, lo == hi) → h == GGW_VP_MIN_ROW_H, no NaN', () => {
    const p = P({ rows: [[5, 5, 400]], poc_i: 0, val_i: 0, vah_i: 0, poc: 5, val: 5, vah: 5, lo: 5, hi: 5 });
    const g = ggwVpGeom(p, { lo: 4.9, hi: 5.1 }, H, PAD, 560)!;
    expect(g.rects).toHaveLength(1);
    expect(g.rects[0].h).toBe(GGW_VP_MIN_ROW_H);
    expect(g.pocY).toBeCloseTo(yFor(5, { lo: 4.9, hi: 5.1 }, H, PAD), 9);
    expect(allFinite(g)).toBe(true);
    expect(JSON.stringify(g)).not.toMatch(/NaN|Infinity/);
  });
  it('NEGATIVE all-zero rows → null', () => {
    const rows = served().rows.map((r: number[]) => [r[0], r[1], 0]);
    expect(ggwVpGeom(P({ rows }), ALL, H, PAD, 560)).toBeNull();
  });
  it('NEGATIVE POC / VAH / VAL outside the domain → null y', () => {
    const g = ggwVpGeom(P(), { lo: 10, hi: 10.29 }, H, PAD, 560)!;
    expect(g.pocY).toBeNull();
    expect(g.vahY).toBeNull();
    expect(g.valY).toBeNull();
  });
  it('C5: vahY == yFor(rows[vah_i].hi), valY == yFor(rows[val_i].lo) — NEGATIVE ≠ yFor(vah) / yFor(val) (the mids)', () => {
    const p = P();
    const g = ggwVpGeom(p, ALL, H, PAD, 560)!;
    expect(g.vahY).toBeCloseTo(yFor(p.rows[p.vah_i].hi, ALL, H, PAD), 9);
    expect(g.valY).toBeCloseTo(yFor(p.rows[p.val_i].lo, ALL, H, PAD), 9);
    expect(Math.abs(g.vahY! - yFor(p.vah, ALL, H, PAD))).toBeGreaterThan(1);
    expect(Math.abs(g.valY! - yFor(p.val, ALL, H, PAD))).toBeGreaterThan(1);
    expect(g.pocY).toBeCloseTo(yFor(p.poc, ALL, H, PAD), 9);
  });
  it('opacity: every VA row GGW_VP_OPACITY, every row outside it × GGW_VP_OUT_VA_DIM — nothing else moves it', () => {
    const g = ggwVpGeom(P(), ALL, H, PAD, 560)!;
    for (const r of g.rects) {
      if (r.inVa) expect(r.op, `row ${r.i}`).toBe(GGW_VP_OPACITY);
      else expect(r.op, `row ${r.i}`).toBeCloseTo(GGW_VP_OPACITY * GGW_VP_OUT_VA_DIM, 12);
    }
    expect(new Set(g.rects.filter((r) => r.inVa).map((r) => r.op)).size).toBe(1);
    expect(new Set(g.rects.filter((r) => !r.inVa).map((r) => r.op)).size).toBe(1);
  });
  it('NEGATIVE a rect carries no side field; an OLD-shape block draws the SAME rects as the new shape', () => {
    const g = ggwVpGeom(P(), ALL, H, PAD, 560)!;
    for (const r of g.rects) for (const k of ['buyW', 'sellW', 'buyOp', 'sellOp']) expect(k in r, k).toBe(false);
    const old = ggwVpGeom(parseGgwVProfile(legacy())!, ALL, H, PAD, 560)!;
    expect(old.rects.map(({ title: _t, ...r }) => r)).toEqual(g.rects.map(({ title: _t, ...r }) => r));
  });
  it('inVa by INDEX: a row whose edges straddle the served val but whose index is outside VA stays out', () => {
    const g = ggwVpGeom(P({ val: 10.25 }), ALL, H, PAD, 560)!;
    const at = (i: number) => g.rects.find((r) => r.i === i)!;
    expect(at(2).inVa).toBe(false);
    expect(g.rects.filter((r) => r.inVa).map((r) => r.i)).toEqual([3, 4, 5, 6, 7]);
  });
  it('titles: the served row_text with its numbers filled + the served title; the POC title = poc_text + title', () => {
    const p = P();
    const g = ggwVpGeom(p, ALL, H, PAD, 560)!;
    const r5 = g.rects.find((r) => r.i === 5)!;
    expect(r5.title).toBe(`10.50–10.60 · ${shortVol(2000)} shares\nSERVED TITLE`);
    const r4 = g.rects.find((r) => r.i === 4)!;
    expect(r4.title.startsWith(`10.40–10.50 · ${shortVol(1500)} shares`)).toBe(true);
    for (const r of g.rects) expect(r.title).not.toMatch(/\b(buy|sell|delta)\b/i);
    expect(g.pocTitle).toBe('SERVED POC\nSERVED TITLE');
    const g4 = ggwVpGeom(P({ px_dp: GGW_VP_PX_DPS[1] }), ALL, H, PAD, 560)!;
    expect(g4.rects[0].title.startsWith((10).toFixed(GGW_VP_PX_DPS[1]))).toBe(true);
    const gn = ggwVpGeom(P({ row_text: null }), ALL, H, PAD, 560)!;
    expect(gn.rects[0].title).toBe('SERVED TITLE');
  });
  it('NEGATIVE a zero-volume row draws nothing; JSON of every output is NaN-free', () => {
    const rows = served().rows.map((r: number[]) => [...r]);
    rows[1] = [10.1, 10.2, 0];
    const g = ggwVpGeom(P({ rows }), ALL, H, PAD, 560)!;
    expect(g.rects.map((r) => r.i)).not.toContain(1);
    for (const d of [ALL, { lo: 10.25, hi: 10.75 }, { lo: 5, hi: 5 }, { lo: 20, hi: 30 }]) {
      const out = ggwVpGeom(P(), d, H, PAD, 560);
      expect(allFinite(out), JSON.stringify(d)).toBe(true);
    }
  });
});

/* 📐 2026-11-29 — his pick on HIS CALL #8 (D5): "stretch to fit" while 📊 is on. ggwVpPriceRange is the profile's whole
 * range that PatternChart folds into its domain; junk → null (the domain then stays exactly today's). */
describe('ggwVpPriceRange (stretch to fit, his pick 2026-11-29)', () => {
  it('the lowest row lo .. the highest row hi', () => {
    const p = P();
    expect(ggwVpPriceRange(p)).toEqual({ lo: p.rows[0].lo, hi: p.rows[p.rows.length - 1].hi });
    expect(ggwVpPriceRange(p)).toEqual({ lo: 10, hi: 11 });
  });
  it('a flat single row (lo == hi) is a range of one price', () => {
    expect(ggwVpPriceRange(P({ rows: [[5, 5, 10]], poc_i: 0, val_i: 0, vah_i: 0 }))).toEqual({ lo: 5, hi: 5 });
  });
  it('NEGATIVE null / undefined / no rows / non-array rows → null', () => {
    expect(ggwVpPriceRange(null)).toBeNull();
    expect(ggwVpPriceRange(undefined)).toBeNull();
    expect(ggwVpPriceRange({ ...P(), rows: [] })).toBeNull();
    expect(ggwVpPriceRange({ ...P(), rows: 'junk' as any })).toBeNull();
  });
  it('NEGATIVE a NaN / Infinity edge or an inverted row (lo > hi) → null, never a partial range', () => {
    const base = P();
    const bad = (i: number, row: Record<string, number>) => ({ ...base, rows: base.rows.map((r, j) => (j === i ? { ...r, ...row } : r)) });
    expect(ggwVpPriceRange(bad(0, { lo: NaN }))).toBeNull();
    expect(ggwVpPriceRange(bad(9, { hi: Infinity }))).toBeNull();
    expect(ggwVpPriceRange(bad(4, { lo: 10.6, hi: 10.4 }))).toBeNull();
    expect(ggwVpPriceRange({ ...base, rows: [null as any, ...base.rows] })).toBeNull();
  });
  it('NEGATIVE no volume at all (ggwVpGeom draws nothing) → null — the scale never stretches to an empty layer', () => {
    const z = P({ rows: VOL.map((_, i) => [r2(10 + i * 0.1), r2(10 + (i + 1) * 0.1), 0]) });
    expect(ggwVpGeom(z, ALL, H, PAD, 560)).toBeNull();
    expect(ggwVpPriceRange(z)).toBeNull();
  });
});
