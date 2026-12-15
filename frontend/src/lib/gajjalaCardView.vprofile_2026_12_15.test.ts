/* 📊🅰️ lib/gajjalaCardView — the served card `vprofile`, the cards' OWN 📊 tick, the 🅰️ hover (2026-12-15, spec aplusvp
 * rev 2 §3.3 / §4 WP fe-wire). Ajay, verbatim: "Can I get volume profile in past A+ too please default on on all the charts".
 * REAL inputs: the 11-27 WHLR card payload (backend card_frames.build → JSON) and a served block from the 12-06 Watch
 * night fixture (backend payload.build → JSON). NEGATIVES: key absent → today's parse exactly; junk blocks → null; an error
 * answer has no key; a row never carries it; only '0' turns the tick off; never the Watch's key. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import whlr from '../components/__fixtures__/gajjala_card_frames_WHLR_2026_11_27.json';
import {
  GGC_VP_NONE, GGC_VPROFILE_KEY, ggcRow, ggcVProfileTitle, parseGgc, readGgcVProfile, saveGgcVProfile, type GgcPayload,
} from './gajjalaCardView';
import { GGW_VP_MAX_ROWS, GGW_VPROFILE_KEY, parseGgwVProfile } from './ggwVProfile';
import { TAB_META } from './chartMaps';
import type { GgTile } from './gajjala';

async function readRepo(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  return fs.readFileSync(`${(globalThis as any).process?.cwd?.() || '.'}/${rel}`, 'utf8');
}
const NIGHT: any = JSON.parse(await readRepo('src/components/__fixtures__/gajjala_watch_night_2026_12_06.json'));
const LIB_SRC = await readRepo('src/lib/gajjalaCardView.ts');
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
/** A REAL served block (CIGL — the Watch's own served shape). */
const served = (): any => clone(NIGHT.at_night.rows.find((r: any) => r.symbol === 'CIGL').vprofile);
const withVp = (vp: unknown): any => ({ ...clone(whlr as any), vprofile: vp });

function memStorage(seed: Record<string, string> = {}) {
  const m = new Map<string, string>(Object.entries(seed));
  return {
    m, get length() { return m.size; }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
  };
}
let store = memStorage();
beforeEach(() => { store = memStorage(); vi.stubGlobal('localStorage', store); });
afterEach(() => { vi.unstubAllGlobals(); });

describe('📊🅰️ parseGgc — the served `vprofile`', () => {
  it('a served valid block → the parsed object (== parseGgwVProfile of the same block)', () => {
    const p = parseGgc(withVp(served())) as GgcPayload;
    expect(p.state).toBe('ok');
    expect(p.vprofile).toEqual(parseGgwVProfile(served()));
    expect(p.vprofile!.rows.length).toBeGreaterThan(0);
  });
  it('NEGATIVE key absent → no `vprofile` key; deep-equal to the parse of the real WHLR payload as it is', () => {
    const p = parseGgc(clone(whlr as any)) as GgcPayload;
    expect('vprofile' in p).toBe(false);
    expect(p).toEqual(parseGgc(clone(whlr as any)));
    const keys = Object.keys(p);
    expect(keys).toEqual(['state', 'symbol', 'session', 'is_today', 'in_window', 'as_of_et', 'stale', 'text', 'frames', 'levels']);
  });
  it('NEGATIVE served null → vprofile null (the key kept, nothing to draw)', () => {
    const p = parseGgc(withVp(null)) as GgcPayload;
    expect('vprofile' in p).toBe(true);
    expect(p.vprofile).toBeNull();
  });
  it('NEGATIVE junk blocks → null: NaN row / a missing stored key / 41 rows / decreasing rows / px_dp 3', () => {
    const nanRow = served(); nanRow.rows[0][2] = Number.NaN;
    const missing = served(); delete missing.method;
    const tooMany = served(); while (tooMany.rows.length <= GGW_VP_MAX_ROWS) tooMany.rows.push([...tooMany.rows[tooMany.rows.length - 1]]);
    expect(tooMany.rows.length).toBe(GGW_VP_MAX_ROWS + 1);
    const decreasing = served(); decreasing.rows = [...decreasing.rows].reverse();
    const dp3 = served(); dp3.px_dp = 3;
    for (const [name, b] of [['nan', nanRow], ['missing', missing], ['41', tooMany], ['decreasing', decreasing], ['dp3', dp3]] as const) {
      const p = parseGgc(withVp(b)) as GgcPayload;
      expect(p.state, name).toBe('ok');
      expect(p.vprofile, name).toBeNull();
    }
  });
  it('NEGATIVE an `error` answer carrying the key → no vprofile key', () => {
    const e = parseGgc({ state: 'error', reason: 'served reason', vprofile: served() });
    expect(e).toEqual({ state: 'error', reason: 'served reason' });
    expect('vprofile' in (e as object)).toBe(false);
  });
  it('NEGATIVE a row never carries it — ggcRow(card, payload) has no `vprofile` key', () => {
    const p = parseGgc(withVp(served())) as GgcPayload;
    const card = { symbol: 'WHLR', lines: [], bands: [], markers: [], tf: '5m', gajjala: null } as unknown as GgTile;
    expect('vprofile' in ggcRow(card, p)).toBe(false);
    expect('vprofile' in ggcRow(card, p, 'video', { plan: false })).toBe(false);
  });
});

describe('📊🅰️ the cards\' OWN tick [C4]', () => {
  it('ON when absent / junk / "1"; OFF only on "0"', () => {
    expect(readGgcVProfile()).toBe(true);
    for (const v of ['1', 'junk', '', 'false', 'off', '00']) {
      store.m.set(GGC_VPROFILE_KEY, v);
      expect(readGgcVProfile(), v).toBe(true);
    }
    store.m.set(GGC_VPROFILE_KEY, '0');
    expect(readGgcVProfile()).toBe(false);
  });
  it('NEGATIVE a throwing store → ON, no throw (read and save)', () => {
    vi.stubGlobal('localStorage', {
      getItem: () => { throw new Error('blocked'); }, setItem: () => { throw new Error('blocked'); },
      removeItem: () => { throw new Error('blocked'); },
    });
    expect(readGgcVProfile()).toBe(true);
    expect(() => saveGgcVProfile(false)).not.toThrow();
    expect(() => saveGgcVProfile(true)).not.toThrow();
  });
  it('save(false) writes "0"; save(true) removes the key; neither touches the Watch\'s key', () => {
    store.m.set(GGW_VPROFILE_KEY, 'watch-own');
    saveGgcVProfile(false);
    expect(store.m.get(GGC_VPROFILE_KEY)).toBe('0');
    saveGgcVProfile(true);
    expect(store.m.has(GGC_VPROFILE_KEY)).toBe(false);
    expect(store.m.get(GGW_VPROFILE_KEY)).toBe('watch-own');
  });
  it('NEGATIVE the Watch\'s key stored "0" → the cards\' tick still ON; the two keys differ', () => {
    expect(GGC_VPROFILE_KEY).toBe('ggc.vprofile');
    expect(GGC_VPROFILE_KEY).not.toBe(GGW_VPROFILE_KEY);
    store.m.set(GGW_VPROFILE_KEY, '0');
    expect(readGgcVProfile()).toBe(true);
  });
});

describe('📊🅰️ GGC_VP_NONE [C5] and the 🅰️ hover', () => {
  it('GGC_VP_NONE is frozen and empty', () => {
    expect(Object.isFrozen(GGC_VP_NONE)).toBe(true);
    expect(Object.keys(GGC_VP_NONE)).toEqual([]);
  });
  it('ggcVProfileTitle() = the Watch\'s sentence with the tab\'s OWN label', () => {
    expect(ggcVProfileTitle()).toBe(`Volume profile on every ${TAB_META.gajjala_aplus.label} chart — remembered in this browser`);
  });
  it('NEGATIVE the lib types no "Past A+" inside that sentence — the label is read from TAB_META', () => {
    const at = LIB_SRC.indexOf('export const ggcVProfileTitle');
    expect(at).toBeGreaterThan(-1);
    const def = LIB_SRC.slice(at, LIB_SRC.indexOf(';', at));
    expect(def).toContain('TAB_META.gajjala_aplus.label');
    expect(def).not.toContain('Past A+');
    expect(def).not.toContain('\\u{1F170}');
  });
});
