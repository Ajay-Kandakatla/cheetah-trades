/* 🎓 gajjalaWatch parse keeps the Stock Fessor tag (2026-12-13, stockfessor spec rev 5 §3.7 / §3.8, WP-7) — Q9 "Everywhere"
 * (👀 Watch A+ seats). parseRow sets `sf_text` / `sf_title` from the served row (`str(...)`): absent / null / "" / number /
 * object → null. A LABEL only. NEGATIVES: a tagged row joins, keys, merges, ticks live and goes pending exactly like the
 * same row untagged; outside the GgwRow type and parseRow no code in gajjalaWatch.ts (ggwJoinable, the pager, seat, sort,
 * live list, filter) reads sf_; the Watch board / layout / tags sources read sf_ nowhere; no "bounce". */
import { describe, expect, it } from 'vitest';
import fixture from '../components/__fixtures__/gajjala_watch_board_auto_2026_11_17.json';
import {
  ggwFreshNames, ggwJoinable, ggwLiveSymbols, ggwMergeRows, ggwPendingSymbols, ggwRowsKey, parseGgw, type GgwBoard,
} from './gajjalaWatch';

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const withTags = (tag: (sym: string, i: number) => Record<string, unknown>) => {
  const raw: any = clone(fixture);
  raw.rows = raw.rows.map((r: any, i: number) => ({ ...r, ...tag(r.symbol, i) }));
  return parseGgw(raw) as GgwBoard;
};

describe('🎓 parse keeps sf_text / sf_title', () => {
  it('served strings are kept verbatim on their own row', () => {
    const b = withTags((s, i) => (i % 2 ? {} : { sf_text: `served-sf ${s}`, sf_title: `served-title ${s}` }));
    b.rows.forEach((r, i) => {
      expect(r.sf_text).toBe(i % 2 ? null : `served-sf ${r.symbol}`);
      expect(r.sf_title).toBe(i % 2 ? null : `served-title ${r.symbol}`);
    });
  });
  it('NEGATIVE: absent → null (the fixture carries no key)', () => {
    const b = parseGgw(clone(fixture)) as GgwBoard;
    expect(JSON.stringify(fixture)).not.toContain('sf_text');
    for (const r of b.rows) { expect(r.sf_text).toBeNull(); expect(r.sf_title).toBeNull(); }
  });
  it('NEGATIVE: a number / null / "" / blank / object / array / boolean → null', () => {
    for (const v of [7, 0, NaN, null, '', '   ', { text: 'x' }, ['x'], true]) {
      const b = withTags(() => ({ sf_text: v, sf_title: v }));
      for (const r of b.rows) { expect(r.sf_text).toBeNull(); expect(r.sf_title).toBeNull(); }
    }
  });
  it('a served text with a junk title keeps the text and nulls the title', () => {
    const r = withTags(() => ({ sf_text: 'served-sf', sf_title: 3 })).rows[0];
    expect(r.sf_text).toBe('served-sf');
    expect(r.sf_title).toBeNull();
  });
});

describe('🎓 NEGATIVE: a tag changes no join / key / live / pending / merge result', () => {
  const plain = parseGgw(clone(fixture)) as GgwBoard;
  const tagged = withTags((s) => ({ sf_text: `served-sf ${s}`, sf_title: 'served-title' }));
  it('ggwJoinable is the same row by row (A+ seat or not)', () => {
    expect(tagged.rows.map(ggwJoinable)).toEqual(plain.rows.map(ggwJoinable));
    const tAuto = { ...tagged.rows.find((r) => r.auto)!, sf_text: 'served-sf' };
    expect(ggwJoinable(tAuto)).toBe(false);
  });
  it('rows key, live list, pending list and fresh names are identical', () => {
    expect(ggwRowsKey(tagged.rows)).toBe(ggwRowsKey(plain.rows));
    expect(ggwLiveSymbols(tagged)).toEqual(ggwLiveSymbols(plain));
    expect(ggwPendingSymbols(tagged)).toEqual(ggwPendingSymbols(plain));
    const o = { seen: [] as string[], pickAt: null, nowMs: Date.UTC(2026, 11, 13) };
    expect(ggwFreshNames(tagged.rows, o)).toEqual(ggwFreshNames(plain.rows, o));
  });
  it('a merge keeps the board order; the partial row (the `only` poll, also tagged) carries its own tag', () => {
    const merged = ggwMergeRows(plain, { ...tagged, rows: [tagged.rows[3]] } as GgwBoard);
    expect(merged.rows.map((r) => r.symbol)).toEqual(plain.rows.map((r) => r.symbol));
    expect(merged.rows[3].sf_text).toBe(`served-sf ${plain.rows[3].symbol}`);
  });
});

describe('🎓 NEGATIVE grep: no Watch code but the type + parser reads sf_', () => {
  it('gajjalaWatch.ts: outside the GgwRow fields and parseRow, sf_ appears nowhere (ggwJoinable, pager, seat, sort, filter)', async () => {
    const src = await readSource('src/lib/gajjalaWatch.ts');
    const code = src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, '');
    const start = code.indexOf('function parseRow(');
    expect(start).toBeGreaterThan(0);
    const end = code.indexOf('\n}\n', start);
    const body = code.slice(start, end);
    expect(body).toContain('sf_text: str(v.sf_text)');
    expect(body).toContain('sf_title: str(v.sf_title)');
    const rest = (code.slice(0, start) + code.slice(end))
      .replace(/^\s*sf_text\?: string \| null;\s*$/m, '').replace(/^\s*sf_title\?: string \| null;\s*$/m, '');
    expect(rest).not.toMatch(/sf_(text|title)/);
    const join = code.slice(code.indexOf('export function ggwJoinable('), code.indexOf('export function ggwFreshNames('));
    expect(join).not.toMatch(/sf_/);
  });
  it('the Watch board / layout / tags / live sources read sf_ nowhere; no "bounce" in the tag code', async () => {
    for (const f of ['src/components/GajjalaWatchBoard.tsx', 'src/components/GajjalaWatchLayout.tsx',
      'src/components/GajjalaWatchTags.tsx', 'src/lib/ggwLive.ts']) {
      expect(await readSource(f)).not.toMatch(/sf_(text|title)/);
    }
    const tile = await readSource('src/components/GajjalaWatchTile.tsx');
    const compact = await readSource('src/components/GajjalaWatchCompact.tsx');
    const strip = (x: string) => x.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, '');
    expect(strip(tile)).not.toMatch(/sf_(text|title)/);
    expect(strip(compact)).not.toMatch(/sf_(text|title)/);
    for (const s of [tile, compact]) {
      const lines = s.split('\n').filter((l) => /GgSfChip|ggw-sf/.test(l));
      expect(lines.join('\n').toLowerCase()).not.toContain('bounce');
    }
  });
});
