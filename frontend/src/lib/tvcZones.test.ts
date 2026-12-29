/* ⤢ tvcZones / tvcView — the shared view's pure parts (2026-12-29, spec shared-expand rev 2 §3.6, package A). */
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { CmBand, CmLine } from './chartMaps';
import { EXPAND_ZONES_KEY, readExpandZones, saveExpandZones, tvcKeyLinesOf, tvcZonesOf } from './tvcZones';
import { tvcIsStored, tvcServedOf, tvcServedTone, tvcViewIndLabel, type TvcView } from './tvcView';
import { tvcIndLabel, type TvcInd } from './tvcIndicators';

const b = (kind: string, lo: number, hi: number, o: object = {}): CmBand => ({ kind, lo, hi, ...o } as CmBand);
const fr = (...bands: CmBand[]) => ({ tile: { bands } });

describe('tvcZonesOf', () => {
  it('board and plain bands map to their side; never an entry band', () => {
    expect(tvcZonesOf([fr(b('demand', 1, 2), b('board_demand', 3, 4), b('supply', 5, 6), b('board_supply', 7, 8))], null)).toEqual([
      { lo: 1, hi: 2, kind: 'demand', isEntry: false }, { lo: 3, hi: 4, kind: 'demand', isEntry: false },
      { lo: 5, hi: 6, kind: 'supply', isEntry: false }, { lo: 7, hi: 8, kind: 'supply', isEntry: false },
    ]);
  });
  it('the FIRST frame with zone bands wins, the daily tile is only the fallback — never both', () => {
    const daily = { bands: [b('demand', 1, 2)] };
    expect(tvcZonesOf([fr(), fr(b('board_supply', 5, 6)), fr(b('board_supply', 8, 9))], daily)).toEqual([{ lo: 5, hi: 6, kind: 'supply', isEntry: false }]);
    expect(tvcZonesOf([fr(b('gg_entry', 5, 6))], daily)).toEqual([{ lo: 1, hi: 2, kind: 'demand', isEntry: false }]);
    expect(tvcZonesOf([], daily)).toHaveLength(1);
  });
  it('NEGATIVE: other kinds, zero-height, reversed, non-finite and junk bands are skipped', () => {
    const junk = [b('base', 1, 2), b('neutral', 1, 2), b('gg_entry', 1, 2), b('toString', 1, 2), b('demand', 2, 2), b('demand', 3, 2),
      b('demand', NaN, 2), b('supply', 1, Infinity), null, 7] as unknown as CmBand[];
    expect(tvcZonesOf([fr(...junk)], { bands: junk })).toEqual([]);
    expect(tvcZonesOf(null, null)).toEqual([]);
    expect(tvcZonesOf([null, { tile: null }, { tile: {} }, { tile: { bands: 'x' } }] as any, undefined)).toEqual([]);
  });
  it('the served pad rides only when padStrip takes it: demand, below the floor — never on supply, never computed', () => {
    expect(tvcZonesOf([fr(b('board_demand', 10, 11, { pad_lo: 9.9 }))], null)[0].pad_lo).toBe(9.9);
    for (const bad of [b('board_supply', 10, 11, { pad_lo: 9.9 }), b('demand', 10, 11, { pad_lo: 10.5 }), b('demand', 10, 11, { pad_lo: null }), b('demand', 10, 11)]) {
      expect('pad_lo' in tvcZonesOf([fr(bad)], null)[0]).toBe(false);
    }
  });
  it('NEGATIVE: the served bands are not mutated', () => {
    const src = [b('demand', 1, 2, { pad_lo: 0.9 })];
    const was = JSON.stringify(src);
    tvcZonesOf([fr(...src)], null);
    expect(JSON.stringify(src)).toBe(was);
  });
});

describe('tvcKeyLinesOf', () => {
  const l = (tone: string, price: number, label = `🔑 ${price}`): CmLine => ({ tone, price, label } as CmLine);
  it('every 🔑 line verbatim, in served order; dashed only when price is through it', () => {
    expect(tvcKeyLinesOf({ lines: [l('key', 5), l('key_broken', 4)] })).toEqual([
      { price: 5, label: '🔑 5', color: '#d946ef', dashed: false }, { price: 4, label: '🔑 4', color: '#d946ef', dashed: true },
    ]);
  });
  it('NEGATIVE: any other tone, a bad price or no label is not a key level', () => {
    expect(tvcKeyLinesOf({ lines: [l('buy', 5), l('stop', 5), l('neutral', 5, 'key low 5'), l('key', NaN), l('key', 0), l('key', -1), { tone: 'key', price: 5 } as any, null as any] })).toEqual([]);
    expect(tvcKeyLinesOf(null)).toEqual([]);
    expect(tvcKeyLinesOf({ lines: undefined as any })).toEqual([]);
  });
});

describe('expand.zones', () => {
  afterEach(() => vi.unstubAllGlobals());
  it("on unless exactly '0'; off stores '0', on removes the key", () => {
    const m = new Map<string, string>();
    vi.stubGlobal('localStorage', { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, v); }, removeItem: (k: string) => { m.delete(k); } });
    expect(readExpandZones()).toBe(true);
    saveExpandZones(false);
    expect(m.get(EXPAND_ZONES_KEY)).toBe('0');
    expect(readExpandZones()).toBe(false);
    saveExpandZones(true);
    expect(m.has(EXPAND_ZONES_KEY)).toBe(false);
    m.set(EXPAND_ZONES_KEY, 'junk');
    expect(readExpandZones()).toBe(true);
  });
  it('NEGATIVE: a blocked store reads on and never throws', () => {
    const no = () => { throw new Error('blocked'); };
    vi.stubGlobal('localStorage', { getItem: no, setItem: no, removeItem: no });
    expect(readExpandZones()).toBe(true);
    expect(() => { saveExpandZones(false); saveExpandZones(true); }).not.toThrow();
  });
});

describe('tvcView helpers', () => {
  const base: TvcView = { tf: '5m', setTf: () => {}, daily: null, zonesOn: true, overlays: [], notes: [] };
  const served = { ema9: [1] };
  const st = { p: {} as any, served, words: null, retry: null };
  it('the KEY decides stored, so a `stored` still undefined never opens the live route', () => {
    expect(tvcIsStored({ ...base, stored: st })).toBe(true);
    expect(tvcIsStored({ ...base, stored: undefined })).toBe(true);
    expect(tvcIsStored(base)).toBe(false);
    expect(tvcIsStored(null)).toBe(false);
  });
  it('served averages: stored 1 / 5 / 15-min only — NEGATIVE: Daily, live, no view → null', () => {
    for (const tf of ['1m', '5m', '15m'] as const) expect(tvcServedOf({ ...base, tf, stored: st })).toBe(served);
    expect(tvcServedOf({ ...base, tf: '1D', stored: st })).toBeNull();
    expect(tvcServedOf({ ...base, stored: undefined })).toBeNull();
    expect(tvcServedOf(base)).toBeNull();
    expect(tvcServedOf(undefined)).toBeNull();
  });
  it('which line is served: EMA of exactly 9 / 21 / 50 and VWAP — NEGATIVE: another length, an SMA 50, MACD', () => {
    expect([9, 21, 50].map((len) => tvcServedTone({ kind: 'ema', len }))).toEqual(['ema9', 'ema21', 'ema50']);
    expect(tvcServedTone({ kind: 'vwap' })).toBe('vwap');
    expect([tvcServedTone({ kind: 'ema', len: 20 }), tvcServedTone({ kind: 'sma', len: 50 }), tvcServedTone({ kind: 'macd' })]).toEqual([null, null, null]);
  });
  it('a served VWAP is not named "(from these bars)"; every other label is the lib\'s', () => {
    const vwap = { id: 'v', kind: 'vwap', on: true, color: '#fff' } as TvcInd;
    const ema = { id: 'e', kind: 'ema', on: true, color: '#fff', len: 9 } as TvcInd;
    expect(tvcViewIndLabel(vwap, served)).toBe('VWAP');
    expect(tvcViewIndLabel(vwap, null)).toBe(tvcIndLabel(vwap));
    expect(tvcViewIndLabel(ema, served)).toBe('EMA 9');
  });
});
