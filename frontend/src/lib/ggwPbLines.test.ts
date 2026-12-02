/* 📍 lib/ggwPbLines — the served block / toggle parsers, the browser choice and the ONE line filter (2026-12-02, spec
 * pblines rev 5 §3.4 / §4.4, WP fe-core). Ajay 2026-12-02: "Can you add a new logic to add good potential entry lines on
 * these watch lists.. Like after pull backs like now line vs Better entries based on the AMD or ICT type of logic please".
 * 🔴 Outside Gajjala's playbook; display only; UNMEASURED. Every word below is a stand-in for a served one.
 * NEGATIVES: junk blocks / toggles → null; the filter keeps GG's and unsourced lines, filters by `src` never tone, returns
 * the SAME object when there is nothing to hide, caches its copy per tile [C10], never mutates; storage falls back to the
 * default; the module types no word and does no arithmetic; its storage key is unique in src/. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { CmLine } from './chartMaps';
import {
  GGW_PB_DEFAULT_ON, GGW_PB_KEY, GGW_PB_SRC, GGW_PB_TONE, ggwPbShown, parseGgwPbLines, parseGgwPbToggle,
  readGgwPbLines, saveGgwPbLines,
} from './ggwPbLines';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));

async function fsMod(): Promise<any> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  return mod?.default || mod;
}
const root = (): string => (globalThis as any).process?.cwd?.() || '.';

function memStorage(): Storage {
  const m = new Map<string, string>();
  return {
    get length() { return m.size; }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
  } as Storage;
}
const throwing = (): Storage => ({
  get length() { return 0; }, clear: () => { throw new Error('x'); }, key: () => { throw new Error('x'); },
  getItem: () => { throw new Error('blocked'); }, setItem: () => { throw new Error('blocked'); },
  removeItem: () => { throw new Error('blocked'); },
} as Storage);

const BLOCK = {
  rows: [
    { kind: 'fvg', text: 'served-row-fvg' },
    { kind: 'amd', text: 'served-row-amd' },
  ],
  title: 'served-title', as_of: '10:35',
};
const TOGGLE = { label: 'served-label', title: 'served-title' };

describe('parseGgwPbLines', () => {
  it('a valid block → the exact object', () => {
    expect(parseGgwPbLines(clone(BLOCK))).toEqual({
      rows: [{ kind: 'fvg', text: 'served-row-fvg' }, { kind: 'amd', text: 'served-row-amd' }],
      title: 'served-title', as_of: '10:35',
    });
  });
  it('title / as_of absent or blank → null; extra keys are not carried', () => {
    expect(parseGgwPbLines({ rows: BLOCK.rows, title: '  ', extra: 1 })).toEqual({ rows: BLOCK.rows, title: null, as_of: null });
  });
  it('NEGATIVE junk / null / an array / no valid row → null', () => {
    for (const j of [null, undefined, 'x', 5, true, [], [BLOCK], {}, { rows: 'x' }, { rows: [] },
      { rows: [null, 3, 'x', { text: '' }, { text: '   ' }, { text: 7 }] }]) {
      expect(parseGgwPbLines(j), JSON.stringify(j)).toBeNull();
    }
  });
  it('NEGATIVE a row with non-string text is dropped; the rest stay in order', () => {
    const p = parseGgwPbLines({ ...clone(BLOCK), rows: [{ kind: 'fvg', text: 3.42 }, BLOCK.rows[1], { kind: 'x' }] });
    expect(p!.rows).toEqual([{ kind: 'amd', text: 'served-row-amd' }]);
  });
  it('a row with no kind keeps its text (kind "")', () => {
    expect(parseGgwPbLines({ rows: [{ text: 'served' }] })!.rows).toEqual([{ kind: '', text: 'served' }]);
  });
});

describe('parseGgwPbToggle', () => {
  it('a valid toggle → {label, title}', () => {
    expect(parseGgwPbToggle({ ...TOGGLE, extra: 1 })).toEqual(TOGGLE);
  });
  it('NEGATIVE no label / no title / blank / non-string / junk → null', () => {
    for (const j of [null, 'x', [], [TOGGLE], {}, { label: 'a' }, { title: 'b' }, { label: ' ', title: 'b' },
      { label: 'a', title: '' }, { label: 1, title: 'b' }, { label: 'a', title: null }]) {
      expect(parseGgwPbToggle(j), JSON.stringify(j)).toBeNull();
    }
  });
});

describe('storage — ggw.pblines', () => {
  beforeEach(() => { vi.stubGlobal('localStorage', memStorage()); });
  afterEach(() => { vi.unstubAllGlobals(); });

  it('GGW_PB_DEFAULT_ON is true; absent → the default', () => {
    expect(GGW_PB_DEFAULT_ON).toBe(true);
    expect(readGgwPbLines()).toBe(GGW_PB_DEFAULT_ON);
  });
  it("'0' → off; '1' → on; junk → the default", () => {
    localStorage.setItem(GGW_PB_KEY, '0');
    expect(readGgwPbLines()).toBe(false);
    localStorage.setItem(GGW_PB_KEY, '1');
    expect(readGgwPbLines()).toBe(true);
    localStorage.setItem(GGW_PB_KEY, 'junk');
    expect(readGgwPbLines()).toBe(GGW_PB_DEFAULT_ON);
  });
  it("save stores '1' / '0' and reads back", () => {
    saveGgwPbLines(false);
    expect(localStorage.getItem(GGW_PB_KEY)).toBe('0');
    expect(readGgwPbLines()).toBe(false);
    saveGgwPbLines(true);
    expect(localStorage.getItem(GGW_PB_KEY)).toBe('1');
    expect(readGgwPbLines()).toBe(true);
  });
  it('NEGATIVE a throwing store → the default, and save does not throw', () => {
    vi.stubGlobal('localStorage', throwing());
    expect(readGgwPbLines()).toBe(GGW_PB_DEFAULT_ON);
    expect(() => saveGgwPbLines(false)).not.toThrow();
  });
});

describe('ggwPbShown — the ONE filter (src, never tone)', () => {
  const gg = { price: 3.6, label: 'served-gg', tone: 'gg_enter', src: 'gg', kind: 'trigger' } as CmLine;
  const plain = { price: 3.5, label: 'served-buy', tone: 'buy' } as CmLine;
  const p1 = { price: 3.42, label: 'served-pb-1', tone: GGW_PB_TONE, src: GGW_PB_SRC, kind: 'fvg', ctx: true } as CmLine;
  const p2 = { price: 3.3, label: 'served-pb-2', tone: GGW_PB_TONE, src: GGW_PB_SRC, kind: 'amd', ctx: true } as CmLine;
  const mk = () => ({ symbol: 'ZONE', lines: [gg, p1, plain, p2] });

  it('off removes exactly the src "pb" lines; GG\'s and unsourced lines stay, same order, same references', () => {
    const t = mk();
    const out = ggwPbShown(t, false);
    expect(out).not.toBe(t);
    expect(out.symbol).toBe('ZONE');
    expect(out.lines).toHaveLength(2);
    expect(out.lines[0]).toBe(gg);
    expect(out.lines[1]).toBe(plain);
  });
  it('NEGATIVE on → the SAME object', () => {
    const t = mk();
    expect(Object.is(ggwPbShown(t, true), t)).toBe(true);
  });
  it('NEGATIVE off with no 📍 line → the SAME object', () => {
    const t = { symbol: 'ZONE', lines: [gg, plain] };
    expect(Object.is(ggwPbShown(t, false), t)).toBe(true);
  });
  it('NEGATIVE off with `lines` absent → the SAME object', () => {
    const t: { symbol: string; lines?: CmLine[] } = { symbol: 'ZONE' };
    expect(Object.is(ggwPbShown(t, false), t)).toBe(true);
  });
  it('NEGATIVE a src "gg" line whose tone is alt_entry is NOT removed (the filter is src, never tone)', () => {
    const odd = { ...gg, tone: GGW_PB_TONE } as CmLine;
    const t = { lines: [odd, p1] };
    const out = ggwPbShown(t, false);
    expect(out.lines).toEqual([odd]);
    expect(out.lines[0]).toBe(odd);
  });
  it('NEGATIVE cache [C10]: the same tile → the SAME copy every call; an equal second tile → its own copy', () => {
    const t = mk();
    const a = ggwPbShown(t, false);
    expect(Object.is(a, ggwPbShown(t, false))).toBe(true);
    const t2 = mk();
    const b = ggwPbShown(t2, false);
    expect(b).not.toBe(a);
    expect(b).toEqual(a);
  });
  it('NEGATIVE the input tile and its lines array are never mutated', () => {
    const t = mk();
    const before = clone(t);
    const arr = t.lines;
    ggwPbShown(t, false);
    ggwPbShown(t, false);
    ggwPbShown(t, true);
    expect(t).toEqual(before);
    expect(t.lines).toBe(arr);
    expect(t.lines).toHaveLength(4);
  });
});

describe('source guard — lib/ggwPbLines.ts', () => {
  it('NEGATIVE no arithmetic: no toFixed(, Math., * 100, / 100', async () => {
    const fs = await fsMod();
    const code = fs.readFileSync(`${root()}/src/lib/ggwPbLines.ts`, 'utf8')
      .replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/[^\n]*/g, '');
    for (const bad of ['toFixed(', 'Math.', '* 100', '/ 100']) expect(code.includes(bad), bad).toBe(false);
  });
  it('NEGATIVE types no word about a stock: no string literal carries one (the GG "no typed words" rule)', async () => {
    const fs = await fsMod();
    const code = fs.readFileSync(`${root()}/src/lib/ggwPbLines.ts`, 'utf8')
      .replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/[^\n]*/g, '').replace(/^import [^\n]*$/gm, '');
    const WORDS = /\b(GG|GG's|trigger|entry|stop|pull|pull-back|pullback|now|over|under|wait|broke|partial|forming|ready|read|level|A\+|buy|not|FVG|AMD|gap|risk|fills?|better|edge|signal|bounce)\b/i;
    const lits = [...code.matchAll(/'([^'\n]*)'|"([^"\n]*)"|`([^`]*)`/g)].map((m) => m[1] ?? m[2] ?? m[3]);
    expect(lits.length).toBeGreaterThan(0);
    for (const lit of lits) expect(WORDS.test(lit), lit).toBe(false);
  });
  it('NEGATIVE GGW_PB_KEY is not any other ggw. / ggc. / gg- storage key in src/', async () => {
    const fs = await fsMod();
    const keys = new Map<string, string[]>();
    const walk = (dir: string) => {
      for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
        const p = `${dir}/${e.name}`;
        if (e.isDirectory()) { if (e.name !== 'node_modules' && e.name !== '__fixtures__') walk(p); continue; }
        if (!/\.(ts|tsx)$/.test(e.name) || /\.test\.tsx?$/.test(e.name)) continue;
        /* comments dropped: only a key the code USES counts (a comment naming ggw.pblines is not a second key) */
        const s = fs.readFileSync(p, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:'"`])\/\/[^\n]*/g, '$1');
        for (const m of s.matchAll(/['"`]((?:ggw\.|ggc\.|gg-)[A-Za-z0-9_.-]+)['"`]/g)) {
          keys.set(m[1], [...(keys.get(m[1]) ?? []), p.replace(`${root()}/`, '')]);
        }
      }
    };
    walk(`${root()}/src`);
    expect(keys.get(GGW_PB_KEY)).toEqual(['src/lib/ggwPbLines.ts']);
    expect(keys.size).toBeGreaterThan(3);
  });
});
