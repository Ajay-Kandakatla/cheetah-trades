import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  GGC_ALL, GGC_ALL_SHAPE, GGC_ALL_SUBS, GGC_LAYOUT_KEY, ggcGridTiles, ggcSubLayoutKey, parseGgcSubPick, readGgcSubPick,
  saveGgcSubPick,
} from './gajjalaCardView';
import { GG_HIGH_SI_SUB, GG_PAST_APLUS_SUB } from './gajjala';
import { GGW_LAYOUTS } from './gajjalaWatch';

/* 🩳 2026-11-30 (spec sisort §3.2 / §4 WP fe-all, test 1) — Ajay, verbatim: "Can you show all cards on SI tab please by
 * deafult no filter view for # of cards..". The lib half of the All pick: the per-sub key, its parser (anything but an exact
 * 1 / 2 / 4 / 9 → All), storage that never throws and never touches the shared ggc.layout, and the near gate's tile
 * picker. NEGATIVES throughout. Display only, UNMEASURED. */

function mem(seed: Record<string, string> = {}) {
  const m = new Map<string, string>(Object.entries(seed));
  return {
    m,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(),
  };
}
const blocked = () => ({
  getItem: () => { throw new Error('blocked'); }, setItem: () => { throw new Error('blocked'); },
  removeItem: () => undefined, clear: () => undefined,
});

afterEach(() => { vi.unstubAllGlobals(); document.body.innerHTML = ''; });

describe('🩳 All pick — constants', () => {
  /* RE-PINNED 2026-12-13 (spec ptag §3.3 / §4.3) — Ajay: "Can you add an A+ page in Gajjalas like SI..": the 🅰️ past-A+
   * page opens on All like 🩳, so the list is the two subs (🩳 first, unchanged). */
  it('GGC_ALL_SUBS is exactly [GG_HIGH_SI_SUB, GG_PAST_APLUS_SUB]; the key is ggc.layout.high_si; All draws the 9 pick\'s shape', () => {
    expect(GGC_ALL_SUBS).toEqual([GG_HIGH_SI_SUB, GG_PAST_APLUS_SUB]);
    expect(ggcSubLayoutKey(GG_PAST_APLUS_SUB)).toBe('ggc.layout.past_aplus');
    expect(ggcSubLayoutKey('high_si')).toBe('ggc.layout.high_si');
    expect(ggcSubLayoutKey(GG_HIGH_SI_SUB)).toBe(`${GGC_LAYOUT_KEY}.${GG_HIGH_SI_SUB}`);
    expect(GGC_ALL).toBe('all');
    expect(GGC_ALL_SHAPE).toBe(9);
    expect(GGW_LAYOUTS[GGC_ALL_SHAPE].cols).toBe(3);
  });

  it('NEGATIVE: no other sub offers All', () => {
    for (const s of ['bull_flag', 'potential', 'reversal_squeeze', 'kiss_fly', 'track_record', 'table', '']) {
      expect(GGC_ALL_SUBS.includes(s)).toBe(false);
    }
  });
});

describe('🩳 parseGgcSubPick', () => {
  it('an exact 1 / 2 / 4 / 9 (whitespace aside, string or number) → that number', () => {
    expect(parseGgcSubPick('1')).toBe(1);
    expect(parseGgcSubPick(' 4 ')).toBe(4);
    expect(parseGgcSubPick(9)).toBe(9);
    expect(parseGgcSubPick('2')).toBe(2);
  });

  it('NEGATIVE: all / absent / null / junk / 3 / 7 / empty → All (never the shared default 2)', () => {
    for (const v of ['all', undefined, null, 'junk', '3', 7, '', '  ', '2.0', '02x', true, {}, []]) {
      expect(parseGgcSubPick(v)).toBe(GGC_ALL);
    }
  });
});

describe('🩳 readGgcSubPick / saveGgcSubPick', () => {
  it('nothing stored → All; a stored 4 → 4; save writes the sub key only', () => {
    const s = mem();
    vi.stubGlobal('localStorage', s);
    expect(readGgcSubPick('high_si')).toBe(GGC_ALL);
    saveGgcSubPick('high_si', 4);
    expect(s.m.get('ggc.layout.high_si')).toBe('4');
    expect(readGgcSubPick('high_si')).toBe(4);
    saveGgcSubPick('high_si', GGC_ALL);
    expect(s.m.get('ggc.layout.high_si')).toBe('all');
    expect(readGgcSubPick('high_si')).toBe(GGC_ALL);
    expect(s.m.has(GGC_LAYOUT_KEY)).toBe(false);
  });

  it('NEGATIVE: the shared ggc.layout = 1 is never read as the 🩳 pick, and never written', () => {
    const s = mem({ [GGC_LAYOUT_KEY]: '1' });
    vi.stubGlobal('localStorage', s);
    expect(readGgcSubPick('high_si')).toBe(GGC_ALL);
    saveGgcSubPick('high_si', 9);
    expect(s.m.get(GGC_LAYOUT_KEY)).toBe('1');
  });

  it('NEGATIVE: a throwing storage → All, and save never throws', () => {
    vi.stubGlobal('localStorage', blocked());
    expect(readGgcSubPick('high_si')).toBe(GGC_ALL);
    expect(() => saveGgcSubPick('high_si', 4)).not.toThrow();
    expect(() => saveGgcSubPick('high_si', GGC_ALL)).not.toThrow();
  });
});

describe('🩳 ggcGridTiles — the near gate\'s observed tiles', () => {
  it('returns each .gg-card child\'s own .ggw-tile, in grid order', () => {
    const g = document.createElement('div');
    g.innerHTML = [
      '<div class="gg-card"><div class="cm-tile-chips"></div><section class="ggw-tile" id="ggw-AAA"></section></div>',
      '<div class="gg-card"><section class="ggw-tile" id="ggw-BBB"></section></div>',
    ].join('');
    expect(ggcGridTiles(g).map((t) => t.id)).toEqual(['ggw-AAA', 'ggw-BBB']);
  });

  it('NEGATIVE: a .ggw-section header, a bare .ggw-tile child, a nested (portal-like) tile, a card with no tile → not returned; null → []', () => {
    const g = document.createElement('div');
    g.innerHTML = [
      '<h3 class="ggw-section ggw-tile" id="ggw-HEAD"></h3>',
      '<section class="ggw-tile" id="ggw-BARE"></section>',
      '<div class="gg-card"><div class="wrap"><section class="ggw-tile" id="ggw-NEST"></section></div></div>',
      '<div class="gg-card"><div class="cm-tile-chips"></div></div>',
      '<div class="other"><section class="ggw-tile" id="ggw-OTHER"></section></div>',
      '<div class="gg-card"><section class="ggw-tile" id="ggw-OK"></section></div>',
    ].join('');
    expect(ggcGridTiles(g).map((t) => t.id)).toEqual(['ggw-OK']);
    expect(ggcGridTiles(null)).toEqual([]);
    expect(ggcGridTiles(document.createElement('div'))).toEqual([]);
  });
});
