/* ggwFrames — 🚩 / 🧪 cards' own frames choice (2026-11-28, spec gg5m rev 2 §3.2 / §3.5, WP engine §4).
 * Ajay 2026-11-28: "I want 5 mins only charts here too like Watch.." · "Make the same checkboxs in expand for other times
 * but default view should be exact same as Watch list pretty much in all Gajjalas".
 * In-memory storage, also absent / throwing. NEGATIVES in every block: keys never shared with the Watch (both ways),
 * junk / throwing storage, an own frame that is not served / has no bars / is already ticked, no frame with bars, no
 * frames at all, the every-token never returned, the seam never typing a frame or the Watch seam's name. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import * as lib from './ggwFrames';
import {
  GGC_FRAMES_KEY, GGC_FRAMES_WORDS, GGC_STRETCH_FRAMES_KEY, GGC_VOL_AVG_KEY, GGW_DENSE_KEY, GGW_FRAME_DEFAULT,
  GGW_FRAMES_EVERY, GGW_FRAMES_KEY, GGW_STRETCH_FRAMES_KEY, GGW_VOL_AVG_KEY, ggcFrameOptions, ggcFramesFor,
  ggwFrameOptions, ggwFramesOn, ggwFramesShown, readGgcFrames, readGgcStretchFrames, readGgcVolAvg, readGgwVolAvg,
  saveGgcFrames, saveGgcStretchFrames, saveGgcVolAvg, saveGgwDense, saveGgwFrames, saveGgwStretchFrames, saveGgwVolAvg,
  type GgcDraw,
} from './ggwFrames';
import { ggcFramesLegacy } from '../test/ggcFramesLegacy';

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

function memStorage(seed: Record<string, string> = {}) {
  const m = new Map<string, string>(Object.entries(seed));
  return {
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
    clear: () => m.clear(),
    key: (i: number) => Array.from(m.keys())[i] ?? null,
    get length() { return m.size; },
    _m: m,
  };
}
const throwing = {
  getItem: () => { throw new Error('blocked'); },
  setItem: () => { throw new Error('blocked'); },
  removeItem: () => { throw new Error('blocked'); },
};

const WATCH_KEYS = [GGW_FRAMES_KEY, GGW_STRETCH_FRAMES_KEY, GGW_VOL_AVG_KEY, GGW_DENSE_KEY];
const CARD_KEYS = [GGC_FRAMES_KEY, GGC_STRETCH_FRAMES_KEY, GGC_VOL_AVG_KEY];

/* served big → small, as card_frames.build serves them */
const fr = (b15: number, b5: number, b1: number) => [
  { tf: '15m', label: '15-min', tile: { bars: Array.from({ length: b15 }, (_, i) => i) } },
  { tf: '5m', label: '5-min', tile: { bars: Array.from({ length: b5 }, (_, i) => i) } },
  { tf: '1m', label: '1-min', tile: { bars: Array.from({ length: b1 }, (_, i) => i) } },
];

/* ---- keys + readers / writers ----------------------------------------------------------------------------------- */
describe('card keys', () => {
  it('are ggc.frames / ggc.stretchFrames / ggc.volAvg', () => {
    expect(GGC_FRAMES_KEY).toBe('ggc.frames');
    expect(GGC_STRETCH_FRAMES_KEY).toBe('ggc.stretchFrames');
    expect(GGC_VOL_AVG_KEY).toBe('ggc.volAvg');
  });
  it('NEGATIVE: none equals any GGW_*_KEY', () => {
    const ggw = Object.entries(lib).filter(([k]) => /^GGW_.*_KEY$/.test(k)).map(([, v]) => v);
    expect(ggw.length).toBeGreaterThanOrEqual(4);
    for (const k of CARD_KEYS) expect(ggw).not.toContain(k);
    expect(new Set(CARD_KEYS).size).toBe(3);
  });
});

describe('card storage', () => {
  afterEach(() => { vi.unstubAllGlobals(); });

  it('nothing stored → the default; a round trip; * honoured', () => {
    const s = memStorage();
    vi.stubGlobal('localStorage', s);
    expect(readGgcFrames()).toEqual([GGW_FRAME_DEFAULT]);
    expect(readGgcStretchFrames()).toEqual([GGW_FRAME_DEFAULT]);
    expect(readGgcVolAvg()).toBe(false);
    saveGgcFrames(['5m', '15m']);
    saveGgcStretchFrames(['1m', '5m']);
    expect(s._m.get(GGC_FRAMES_KEY)).toBe('5m,15m');
    expect(s._m.get(GGC_STRETCH_FRAMES_KEY)).toBe('1m,5m');
    expect(readGgcFrames()).toEqual(['5m', '15m']);
    expect(readGgcStretchFrames()).toEqual(['1m', '5m']);
    s._m.set(GGC_FRAMES_KEY, GGW_FRAMES_EVERY);
    expect(readGgcFrames()).toEqual([GGW_FRAMES_EVERY]);
  });
  it('NEGATIVE: junk → the default', () => {
    for (const junk of ['', '5', '<x>', '5m;1m', '**', ',', '1234m']) {
      vi.stubGlobal('localStorage', memStorage({ [GGC_FRAMES_KEY]: junk, [GGC_STRETCH_FRAMES_KEY]: junk }));
      expect(readGgcFrames()).toEqual([GGW_FRAME_DEFAULT]);
      expect(readGgcStretchFrames()).toEqual([GGW_FRAME_DEFAULT]);
    }
  });
  it('NEGATIVE: a throwing storage → defaults, no throw on read or write', () => {
    vi.stubGlobal('localStorage', throwing);
    expect(readGgcFrames()).toEqual([GGW_FRAME_DEFAULT]);
    expect(readGgcStretchFrames()).toEqual([GGW_FRAME_DEFAULT]);
    expect(readGgcVolAvg()).toBe(false);
    expect(() => saveGgcFrames(['1m'])).not.toThrow();
    expect(() => saveGgcStretchFrames(['1m'])).not.toThrow();
    expect(() => saveGgcVolAvg(true)).not.toThrow();
    expect(() => saveGgcVolAvg(false)).not.toThrow();
  });
  it('readGgcVolAvg: only "1" → true; saveGgcVolAvg(false) removes the key', () => {
    const s = memStorage();
    vi.stubGlobal('localStorage', s);
    saveGgcVolAvg(true);
    expect(s._m.get(GGC_VOL_AVG_KEY)).toBe('1');
    expect(readGgcVolAvg()).toBe(true);
    saveGgcVolAvg(false);
    expect(s._m.has(GGC_VOL_AVG_KEY)).toBe(false);
    expect(readGgcVolAvg()).toBe(false);
    for (const v of ['0', 'true', 'yes', ' 1', '1 ', '']) {
      s._m.set(GGC_VOL_AVG_KEY, v);
      expect(readGgcVolAvg()).toBe(false);
    }
  });
  it('the Watch vol-avg pair keeps its exact behaviour on the shared flag helper', () => {
    const s = memStorage();
    vi.stubGlobal('localStorage', s);
    saveGgwVolAvg(true);
    expect(s._m.get(GGW_VOL_AVG_KEY)).toBe('1');
    expect(readGgwVolAvg()).toBe(true);
    saveGgwVolAvg(false);
    expect(s._m.has(GGW_VOL_AVG_KEY)).toBe(false);
    s._m.set(GGW_VOL_AVG_KEY, 'true');
    expect(readGgwVolAvg()).toBe(false);
  });

  it('NEGATIVE: the card writers leave every ggw.* key byte-identical', () => {
    const seed: Record<string, string> = { [GGW_FRAMES_KEY]: '1m,15m', [GGW_STRETCH_FRAMES_KEY]: '*', [GGW_VOL_AVG_KEY]: '1', [GGW_DENSE_KEY]: '12' };
    const s = memStorage(seed);
    vi.stubGlobal('localStorage', s);
    saveGgcFrames(['5m', '15m']);
    saveGgcStretchFrames(['1m']);
    saveGgcVolAvg(true);
    saveGgcVolAvg(false);
    for (const k of WATCH_KEYS) expect(s._m.get(k)).toBe(seed[k]);
  });
  it('NEGATIVE: the Watch writers leave every ggc.* key byte-identical', () => {
    const seed: Record<string, string> = { [GGC_FRAMES_KEY]: '5m,1m', [GGC_STRETCH_FRAMES_KEY]: '15m', [GGC_VOL_AVG_KEY]: '1' };
    const s = memStorage(seed);
    vi.stubGlobal('localStorage', s);
    saveGgwFrames(['15m']);
    saveGgwStretchFrames(['1m', '5m']);
    saveGgwVolAvg(true);
    saveGgwVolAvg(false);
    saveGgwDense(9);
    for (const k of CARD_KEYS) expect(s._m.get(k)).toBe(seed[k]);
  });
});

/* ---- menu options ----------------------------------------------------------------------------------------------- */
describe('ggcFrameOptions', () => {
  it('served 15 / 5 / 1 → 1 / 5 / 15 with the served labels', () => {
    expect(ggcFrameOptions([{ frames: fr(1, 1, 1) }])).toEqual([
      { tf: '1m', label: '1-min' }, { tf: '5m', label: '5-min' }, { tf: '15m', label: '15-min' },
    ]);
  });
  it('the same set as ggwFrameOptions (first row with frames), only reordered', () => {
    const rows = [{ frames: [] }, { frames: fr(0, 3, 0) }, { frames: [{ tf: '30m', label: 'x' }] }];
    const a = ggcFrameOptions(rows);
    const b = ggwFrameOptions(rows);
    expect([...a].sort((x, y) => x.tf.localeCompare(y.tf))).toEqual([...b].sort((x, y) => x.tf.localeCompare(y.tf)));
  });
  it('stable: equal minutes keep their served order; already-sorted input unchanged', () => {
    const rows = [{ frames: [{ tf: '5m', label: 'b' }, { tf: '1m', label: 'a' }, { tf: '5m', label: 'c' }] }];
    expect(ggcFrameOptions(rows)).toEqual([{ tf: '1m', label: 'a' }, { tf: '5m', label: 'b' }, { tf: '5m', label: 'c' }]);
    const sorted = [{ frames: [{ tf: '1m', label: '1-min' }, { tf: '5m', label: '5-min' }, { tf: '15m', label: '15-min' }] }];
    expect(ggcFrameOptions(sorted)).toEqual(sorted[0].frames);
  });
  it('NEGATIVE: no row with frames → []', () => {
    expect(ggcFrameOptions([])).toEqual([]);
    expect(ggcFrameOptions([{ frames: [] }, { frames: [] }])).toEqual([]);
  });
  it('NEGATIVE: a token that does not match keeps its served place at the end', () => {
    const rows = [{ frames: [{ tf: 'D', label: 'Daily' }, { tf: '15m', label: '15-min' }, { tf: '1h', label: 'Hour' },
      { tf: '1m', label: '1-min' }] }];
    expect(ggcFrameOptions(rows).map((o) => o.tf)).toEqual(['1m', '15m', 'D', '1h']);
  });
  it('NEGATIVE: the input row is never mutated', () => {
    const rows = [{ frames: fr(1, 1, 1) }];
    const before = JSON.stringify(rows);
    ggcFrameOptions(rows);
    expect(JSON.stringify(rows)).toBe(before);
  });
});

/* ---- the draw rule ---------------------------------------------------------------------------------------------- */
describe('ggcFramesFor — every row of the §3.2 table', () => {
  type Row = { name: string; frames: ReturnType<typeof fr> | []; on: string[]; own: string | null | undefined; want: GgcDraw };
  const TABLE: Row[] = [
    { name: 'WHLR 52/142/413, 5m, own 15m', frames: fr(52, 142, 413), on: ['5m'], own: '15m',
      want: { tfs: ['15m', '5m'], extra: ['15m'], why: 'own' } },
    { name: 'FOFO 23/40/83, 5m, own 5m', frames: fr(23, 40, 83), on: ['5m'], own: '5m',
      want: { tfs: ['5m'], extra: [], why: null } },
    { name: 'junk 3m stored, own 5m', frames: fr(23, 40, 83), on: ['3m'], own: '5m',
      want: { tfs: ['5m'], extra: [], why: null } },
    { name: '* , own 15m', frames: fr(23, 40, 83), on: ['*'], own: '15m',
      want: { tfs: ['15m', '5m', '1m'], extra: [], why: null } },
    { name: '5m+15m, own 15m', frames: fr(52, 142, 413), on: ['5m', '15m'], own: '15m',
      want: { tfs: ['15m', '5m'], extra: [], why: null } },
    { name: '1m, own 15m', frames: fr(52, 142, 413), on: ['1m'], own: '15m',
      want: { tfs: ['15m', '1m'], extra: ['15m'], why: 'own' } },
    { name: '10/0/30, 5m, own 5m → every', frames: fr(10, 0, 30), on: ['5m'], own: '5m',
      want: { tfs: ['15m', '5m', '1m'], extra: ['15m', '1m'], why: 'every' } },
    { name: '0/0/30, 5m, own 15m → every', frames: fr(0, 0, 30), on: ['5m'], own: '15m',
      want: { tfs: ['15m', '5m', '1m'], extra: ['15m', '1m'], why: 'every' } },
    { name: '0/40/30, 5m, own 15m (own has no bars)', frames: fr(0, 40, 30), on: ['5m'], own: '15m',
      want: { tfs: ['5m'], extra: [], why: null } },
    ...([null, undefined, '', '5m', '15m', '1m', '9m'] as const).map((own) => ({
      name: `0/0/0, 5m, own ${String(own)}`, frames: fr(0, 0, 0), on: ['5m'], own,
      want: { tfs: ['5m'], extra: [], why: null } as GgcDraw })),
    ...([['5m'], ['*'], ['3m']] as string[][]).flatMap((on) => ([null, '15m'] as const).map((own) => ({
      name: `no frames, ${on.join(',')}, own ${String(own)}`, frames: [] as [], on, own,
      want: { tfs: [], extra: [], why: null } as GgcDraw }))),
  ];
  it.each(TABLE.map((r) => [r.name, r] as const))('%s', (_n, r) => {
    expect(ggcFramesFor(r.frames, r.on, r.own)).toEqual(r.want);
  });
});

describe('ggcFramesFor — named cases', () => {
  it('[C1] WHLR shape: the 15-minute card keeps its 15-min beside the ticked 5-min', () => {
    const d = ggcFramesFor(fr(52, 142, 413), ['5m'], '15m');
    expect(d).toEqual({ tfs: ['15m', '5m'], extra: ['15m'], why: 'own' });
  });
  it('NEGATIVE [C1]: ownTf 5m → one frame, no extra', () => {
    expect(ggcFramesFor(fr(52, 142, 413), ['5m'], '5m')).toEqual({ tfs: ['5m'], extra: [], why: null });
  });
  it('NEGATIVE [C1]: ownTf null / undefined / "" / not served → rule C', () => {
    for (const own of [null, undefined, '', '9m', '30m', '*']) {
      expect(ggcFramesFor(fr(52, 142, 413), ['5m'], own)).toEqual({ tfs: ['5m'], extra: [], why: null });
    }
    expect(ggcFramesFor(fr(52, 142, 413), ['5m'])).toEqual({ tfs: ['5m'], extra: [], why: null });
  });
  /* 11-28 D1 (the verifier's stuck-box trap): a card READ ON the 5-min frame draws exactly the ticked frames — the
   * own-frame rule never fires for GGW_FRAME_DEFAULT, so 5-min can be unticked and ticked back like on a Watch tile. */
  it('NEGATIVE [D1]: ownTf 5m with 5m unticked → exactly the ticked frames (15m alone, 1m alone, 15m+1m), never own', () => {
    expect(ggcFramesFor(fr(52, 142, 413), ['15m'], '5m')).toEqual({ tfs: ['15m'], extra: [], why: null });
    expect(ggcFramesFor(fr(52, 142, 413), ['1m'], '5m')).toEqual({ tfs: ['1m'], extra: [], why: null });
    expect(ggcFramesFor(fr(52, 142, 413), ['15m', '1m'], GGW_FRAME_DEFAULT)).toEqual({ tfs: ['15m', '1m'], extra: [], why: null });
  });
  it('[D1] a 15m / 1m own frame still keeps its frame (the ➖ Fade 15-minute card)', () => {
    expect(ggcFramesFor(fr(52, 142, 413), ['1m'], '15m')).toEqual({ tfs: ['15m', '1m'], extra: ['15m'], why: 'own' });
    expect(ggcFramesFor(fr(52, 142, 413), ['15m'], '1m')).toEqual({ tfs: ['15m', '1m'], extra: ['1m'], why: 'own' });
  });
  it('NEGATIVE [C1]: own frame served with NO bars → not added', () => {
    expect(ggcFramesFor(fr(0, 142, 413), ['5m'], '15m')).toEqual({ tfs: ['5m'], extra: [], why: null });
  });
  it('NEGATIVE [C1]: own frame already ticked → no extra', () => {
    expect(ggcFramesFor(fr(52, 142, 413), ['15m'], '15m')).toEqual({ tfs: ['15m'], extra: [], why: null });
  });
  it('[C3] on 3m → 5m, equal to ggwFramesOn(served, on) — the menu and the card agree', () => {
    const frames = fr(23, 40, 83);
    const d = ggcFramesFor(frames, ['3m'], '5m');
    expect(d.tfs).toEqual(['5m']);
    expect(d.tfs).toEqual(ggwFramesOn(frames.map((f) => f.tf), ['3m']));
  });
  it('never blank: 5m empty + 1m has bars → every served tf, why every, extra = served − ticked', () => {
    const d = ggcFramesFor(fr(0, 0, 30), ['5m'], null);
    expect(d).toEqual({ tfs: ['15m', '5m', '1m'], extra: ['15m', '1m'], why: 'every' });
  });
  it('NEGATIVE: no frame has bars → the ticked frames; [] frames → []', () => {
    expect(ggcFramesFor(fr(0, 0, 0), ['1m', '15m'], null)).toEqual({ tfs: ['15m', '1m'], extra: [], why: null });
    expect(ggcFramesFor([], ['5m'], '15m')).toEqual({ tfs: [], extra: [], why: null });
  });
  it('NEGATIVE: a duplicate served tf counts once (first occurrence)', () => {
    const frames = [...fr(52, 142, 413), { tf: '5m', label: '5-min', tile: { bars: [] } }];
    expect(ggcFramesFor(frames, ['5m'], '15m')).toEqual({ tfs: ['15m', '5m'], extra: ['15m'], why: 'own' });
  });
});

describe('ggcFramesFor — invariants over a generated grid', () => {
  const PATTERNS: Array<[number, number, number]> = [];
  for (const a of [0, 7]) for (const b of [0, 9]) for (const c of [0, 11]) PATTERNS.push([a, b, c]);
  const ONS: string[][] = [['5m'], ['15m'], ['1m'], ['5m', '15m'], [GGW_FRAMES_EVERY], ['3m']];
  const OWNS = [null, '5m', '15m', '1m', '9m'];
  const cases: Array<{ frames: ReturnType<typeof fr> | []; on: string[]; own: string | null }> = [];
  for (const p of PATTERNS) for (const on of ONS) for (const own of OWNS) cases.push({ frames: fr(...p), on, own });
  for (const on of ONS) for (const own of OWNS) cases.push({ frames: [], on, own });

  it(`holds on all ${PATTERNS.length * ONS.length * OWNS.length + ONS.length * OWNS.length} cases`, () => {
    for (const { frames, on, own } of cases) {
      const before = JSON.stringify({ frames, on, own });
      const served = frames.map((f) => f.tf);
      const d = ggcFramesFor(frames, on, own);
      const ticked = served.length ? ggwFramesOn(served, on) : [];
      for (const tf of d.tfs) expect(served).toContain(tf);
      expect(d.tfs).not.toContain(GGW_FRAMES_EVERY);
      for (const tf of ticked) expect(d.tfs).toContain(tf);
      expect(d.extra).toEqual(d.tfs.filter((tf) => !ticked.includes(tf)));
      expect(d.why === null).toBe(d.extra.length === 0);
      /* D1: a 5m-read card never takes the own-frame rule */
      if (own === GGW_FRAME_DEFAULT) expect(d.why).not.toBe('own');
      expect(d.tfs.length === 0).toBe(served.length === 0);
      /* served order */
      expect(d.tfs).toEqual(served.filter((tf) => d.tfs.includes(tf)));
      expect(JSON.stringify({ frames, on, own })).toBe(before);
      if (served.length) {
        expect(ggwFramesShown(frames, d.tfs)).toEqual(frames.filter((f) => d.tfs.includes(f.tf)));
      }
    }
  });
});

/* ---- words ------------------------------------------------------------------------------------------------------ */
describe('GGC_FRAMES_WORDS', () => {
  it('three non-empty phrases', () => {
    expect(Object.keys(GGC_FRAMES_WORDS).sort()).toEqual(['boardTitle', 'everyOn', 'ownOn']);
    for (const w of Object.values(GGC_FRAMES_WORDS)) expect(w.trim().length).toBeGreaterThan(0);
  });
  it('NEGATIVE: none contains "bounce", a ticker-like token or a digit', () => {
    for (const w of Object.values(GGC_FRAMES_WORDS)) {
      expect(w).not.toMatch(/bounce/i);
      expect(w).not.toMatch(/\b[A-Z]{2,5}\b/);
      expect(w).not.toMatch(/\d/);
    }
  });
});

/* ---- the card seam ---------------------------------------------------------------------------------------------- */
describe('ggcFramesLegacy', () => {
  afterEach(() => { vi.unstubAllGlobals(); });
  beforeEach(() => {
    vi.stubGlobal('localStorage', memStorage({ [GGC_FRAMES_KEY]: '5m', [GGC_VOL_AVG_KEY]: '0', [GGW_FRAMES_KEY]: '5m' }));
  });

  it('the three card readers return the lib\'s own token / true; every other export is the same reference', async () => {
    const m = await ggcFramesLegacy(async () => lib) as Record<string, any>;
    expect(m.readGgcFrames()).toEqual([GGW_FRAMES_EVERY]);
    expect(m.readGgcStretchFrames()).toEqual([GGW_FRAMES_EVERY]);
    expect(m.readGgcVolAvg()).toBe(true);
    const over = ['readGgcFrames', 'readGgcStretchFrames', 'readGgcVolAvg'];
    for (const k of Object.keys(lib)) {
      if (over.includes(k)) continue;
      expect(m[k]).toBe((lib as Record<string, unknown>)[k]);
    }
    expect(m.readGgwFrames).toBe(lib.readGgwFrames);
    expect(m.readGgwStretchFrames).toBe(lib.readGgwStretchFrames);
    expect(m.readGgwVolAvg).toBe(lib.readGgwVolAvg);
    expect(Object.keys(m).sort()).toEqual(Object.keys(lib).sort());
    /* under the seam rule C draws every served frame; the own-frame rule adds nothing */
    expect(ggcFramesFor(fr(52, 142, 413), m.readGgcFrames(), '15m')).toEqual({ tfs: ['15m', '5m', '1m'], extra: [], why: null });
  });
  it('NEGATIVE: its source types no frame literal and never the Watch seam\'s name', async () => {
    const src = await readSource('src/test/ggcFramesLegacy.ts');
    expect(src).not.toMatch(/'\d+m'/);
    expect(src).not.toMatch(/"\d+m"/);
    expect(src).not.toContain('ggwFramesLegacy');
  });
});

/* ---- source guards (raw files, comments included) --------------------------------------------------------------- */
describe('source guards', () => {
  it('NEGATIVE: lib/ggwFrames.ts types no 50 / 200 and never names either seam', async () => {
    const src = await readSource('src/lib/ggwFrames.ts');
    expect(src).not.toMatch(/\b50\b/);
    expect(src).not.toMatch(/\b200\b/);
    expect(src).not.toContain('ggwFramesLegacy');
    expect(src).not.toContain('ggcFramesLegacy');
    expect(src).toMatch(/import \{ GGW_FIT_ROW_MIN_PX \} from '\.\/gajjalaWatch'/);
  });
  it('NEGATIVE: the hook holds no location / history. / URLSearchParams / useSearchParams, never names either seam', async () => {
    const src = await readSource('src/hooks/useGgwFrames.tsx');
    expect(src).not.toMatch(/location/);
    expect(src).not.toMatch(/history\./);
    expect(src).not.toMatch(/URLSearchParams|useSearchParams/);
    expect(src).not.toContain('ggwFramesLegacy');
    expect(src).not.toContain('ggcFramesLegacy');
  });
  it('NEGATIVE: ggcFramesFor\'s body never returns the every-token as a list', async () => {
    const src = await readSource('src/lib/ggwFrames.ts');
    const at = src.indexOf('export function ggcFramesFor(');
    expect(at).toBeGreaterThan(0);
    const body = src.slice(at, src.indexOf('\n}\n', at));
    expect(body).not.toContain('[GGW_FRAMES_EVERY]');
  });
});
