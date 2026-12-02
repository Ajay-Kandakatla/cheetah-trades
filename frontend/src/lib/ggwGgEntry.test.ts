/* 🎯 GG's own entry on the 👀 Watch card — the parser and the line cleaner (2026-12-02, spec ggentry rev 2 §3.6 / §4.4,
 * WP fe-face). Ajay 2026-12-02: "Like stem for example looks really good  to enter but pull back is what GG rules say..
 * Show me GG based entry atleast  So I stay away".
 * Every fixture reaches the types from `unknown` (JSON → parseGgw / parseGgwGgEntry / ggwCleanLines): no typed literal
 * here names a chart tone. Every word is a stand-in for a served one. NEGATIVES: junk blocks (N2), junk lines (N3), the
 * FE types no word (N4) and does no price maths (N5) in lib/ggwGgEntry.ts, an older server's row stays byte-equal. */
import { describe, expect, it } from 'vitest';
import autoFixture from '../components/__fixtures__/gajjala_watch_board_auto_2026_11_17.json';
import { parseGgw, type GgwBoard } from './gajjalaWatch';
import { ggwCleanLines, parseGgwGgEntry } from './ggwGgEntry';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

/** A §3.4 block as the server serves it (STEM-like, row 5) — `lines` are NOT in the served row block. */
const BLOCK: unknown = JSON.parse(JSON.stringify({
  state: 'broke', tone: 'warn', side: 'over',
  text: 'served-face-word', title: 'served-face-word',
  rows: ['served-row-1', 'served-row-2', 'served-as-of'],
  note: 'served-note', as_of: '10:40', stale: false,
  last: 1.87, last_text: '1.87', pct_text: '+19.9%',
  items: [
    { setup: 'reversal_squeeze', label: 'served-label', glyph: '🎾', state: 'partial', state_text: 'served-state',
      broke: true, entry: false, pullback: false, drawn: true, trigger: 1.56, trigger_text: '1.56',
      stop: 1.43, stop_text: '1.43', plan: 'served-plan' },
    { setup: 'kiss_fly', label: 'served-label-2', glyph: '💋', state: 'forming', state_text: null,
      broke: false, entry: true, pullback: true, drawn: false, trigger: 1.84, trigger_text: '1.84',
      stop: null, stop_text: null, plan: 'served-plan-2' },
  ],
}));

/** The served lines of one frame (§3.2 shape) — first pick without `ctx`, a later pick with `ctx: true`. */
const LINES: unknown = JSON.parse(JSON.stringify([
  { price: 1.56, label: 'served-trigger-label', tone: 'gg_level', text: '1.56', src: 'gg', setup: 'reversal_squeeze', kind: 'trigger' },
  { price: 1.43, label: 'served-stop-label', tone: 'stop', text: '1.43', src: 'gg', setup: 'reversal_squeeze', kind: 'stop' },
  { price: 1.84, label: 'served-entry-label', tone: 'gg_enter', text: '1.84', src: 'gg', setup: 'kiss_fly', kind: 'trigger', ctx: true },
]));

describe('🎯 parseGgwGgEntry — the served block, as served', () => {
  it('round-trips every typed key of the §3.4 block', () => {
    const b = BLOCK as any;
    const e = parseGgwGgEntry(BLOCK)!;
    expect(e).not.toBeNull();
    const keys = ['state', 'tone', 'side', 'text', 'title', 'rows', 'note', 'as_of', 'stale', 'items'] as const;
    expect(Object.keys(e).sort()).toEqual([...keys].sort());
    for (const k of keys) expect(e[k], k).toEqual(b[k]);
  });
  it('a block without title / note / as_of / side keeps them null; rows keeps only served non-blank strings', () => {
    const e = parseGgwGgEntry({ text: 'served-face-word', rows: ['a', '', 5, null, 'b'] })!;
    expect(e.title).toBeNull();
    expect(e.note).toBeNull();
    expect(e.as_of).toBeNull();
    expect(e.side).toBeNull();
    expect(e.rows).toEqual(['a', 'b']);
    expect(e.items).toEqual([]);
    expect(e.stale).toBe(false);
  });
  it('NEGATIVE N2: null / {} / text "" / text 5 / blank text / an array / a string → null', () => {
    for (const v of [null, undefined, {}, { text: '' }, { text: 5 }, { text: '   ' }, [BLOCK], 'served-face-word', 7, true]) {
      expect(parseGgwGgEntry(v), JSON.stringify(v)).toBeNull();
    }
  });
  it('NEGATIVE: stale is true ONLY on a served boolean true', () => {
    for (const s of ['true', 1, 'yes', null]) expect(parseGgwGgEntry({ text: 'x', stale: s })!.stale).toBe(false);
    expect(parseGgwGgEntry({ text: 'x', stale: true })!.stale).toBe(true);
  });
  it('NEGATIVE: a junk item is dropped (no setup, trigger missing / bool / 0 / negative / NaN-like / text, no trigger_text); its valid neighbour kept', () => {
    const good = (BLOCK as any).items[0];
    const junk = [
      null, 5, 'x', [],
      { ...good, setup: '' }, { ...good, setup: undefined },
      { ...good, trigger: true }, { ...good, trigger: 0 }, { ...good, trigger: -1.5 }, { ...good, trigger: '1.56' },
      { ...good, trigger: null }, { ...good, trigger_text: '' }, { ...good, trigger_text: null },
    ];
    const e = parseGgwGgEntry({ text: 'x', items: [...junk, good] })!;
    expect(e.items).toEqual([good]);
  });
  it('NEGATIVE: a stop that is not a number above zero → stop and stop_text null (the plan stays as served)', () => {
    const good = (BLOCK as any).items[0];
    for (const stop of [0, -1, true, '1.43', null]) {
      const it0 = parseGgwGgEntry({ text: 'x', items: [{ ...good, stop }] })!.items[0];
      expect(it0.stop, String(stop)).toBeNull();
      expect(it0.stop_text).toBeNull();
      expect(it0.plan).toBe('served-plan');
    }
  });
  it('NEGATIVE: an item flag is true ONLY on a served boolean true', () => {
    const good = (BLOCK as any).items[0];
    const it0 = parseGgwGgEntry({ text: 'x', items: [{ ...good, broke: 'true', entry: 1, pullback: 'yes', drawn: null }] })!.items[0];
    expect([it0.broke, it0.entry, it0.pullback, it0.drawn]).toEqual([false, false, false, false]);
  });
});

describe('🎯 ggwCleanLines — the served frame lines, as served', () => {
  it('keeps every served key (ctx / src / setup / kind) and the served order', () => {
    expect(ggwCleanLines(LINES)).toEqual(LINES);
    expect(ggwCleanLines([])).toEqual([]);
  });
  it('NEGATIVE N3: a non-array → []', () => {
    for (const v of [null, undefined, {}, 'x', 5, { 0: (LINES as any[])[0], length: 1 }]) expect(ggwCleanLines(v)).toEqual([]);
  });
  it('NEGATIVE N3: price null / NaN / Infinity / 0 / negative / string / bool, a missing label or tone, a non-object → dropped; valid neighbours kept', () => {
    const ok = (LINES as any[])[0];
    const junk = [
      { ...ok, price: null }, { ...ok, price: NaN }, { ...ok, price: Infinity }, { ...ok, price: 0 }, { ...ok, price: -1.56 },
      { ...ok, price: '1.56' }, { ...ok, price: true }, { ...ok, label: undefined }, { ...ok, label: 5 },
      { ...ok, tone: undefined }, { ...ok, tone: null }, null, 'x', 7, [ok],
    ];
    const ok2 = (LINES as any[])[1];
    expect(ggwCleanLines([junk[0], ok, ...junk.slice(1), ok2])).toEqual([ok, ok2]);
  });
});

describe('🎯 parseGgw — the row key and the frame lines', () => {
  const raw = () => clone(autoFixture) as any;
  const xxii = (b: GgwBoard) => b.rows.find((r) => r.symbol === 'XXII')!;

  it('a served block → row.gg_entry parsed; the served lines ride on all three frames with ctx / src / setup / kind', () => {
    const r = raw();
    const row = r.rows.find((x: any) => x.symbol === 'XXII');
    row.gg_entry = clone(BLOCK);
    for (const f of row.frames) f.tile.lines = clone(LINES);
    const p = xxii(parseGgw(r) as GgwBoard);
    expect(p.gg_entry).toEqual(parseGgwGgEntry(BLOCK));
    expect(p.frames).toHaveLength(3);
    for (const f of p.frames) {
      expect(f.tile.lines).toEqual(LINES);
      expect((f.tile.lines as any[]).map((l) => [l.src, l.setup, l.kind, l.ctx])).toEqual([
        ['gg', 'reversal_squeeze', 'trigger', undefined],
        ['gg', 'reversal_squeeze', 'stop', undefined],
        ['gg', 'kiss_fly', 'trigger', true],
      ]);
    }
  });
  it('NEGATIVE: a row without the key has NO gg_entry key (an older server\'s rows stay byte-equal)', () => {
    const b = parseGgw(raw()) as GgwBoard;
    for (const row of b.rows) expect('gg_entry' in row, row.symbol).toBe(false);
  });
  it('NEGATIVE: a served junk block → gg_entry null (served, nothing to draw)', () => {
    for (const junk of [null, {}, { text: '' }, { text: 5 }, 'x']) {
      const r = raw();
      r.rows.find((x: any) => x.symbol === 'XXII').gg_entry = junk;
      expect(xxii(parseGgw(r) as GgwBoard).gg_entry, JSON.stringify(junk)).toBeNull();
    }
  });
  it('NEGATIVE: a frame whose lines are junk → [] / the junk entries only dropped', () => {
    const r = raw();
    const row = r.rows.find((x: any) => x.symbol === 'XXII');
    row.frames[0].tile.lines = 'junk';
    row.frames[1].tile.lines = [{ price: 0, label: 'x', tone: 'stop' }, (LINES as any[])[1]];
    delete row.frames[2].tile.lines;
    const p = xxii(parseGgw(r) as GgwBoard);
    expect(p.frames.map((f) => f.tile.lines)).toEqual([[], [(LINES as any[])[1]], []]);
  });
});

/** The source minus its comments (block and line), so a quoted ask in a comment is not read as code. */
function code(src: string): string {
  return src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:])\/\/.*$/gm, '$1');
}
/** Every string literal ('…', "…", `…`) of a code text. */
function literals(src: string): string[] {
  return Array.from(code(src).matchAll(/'([^'\\\n]*(?:\\.[^'\\\n]*)*)'|"([^"\\\n]*(?:\\.[^"\\\n]*)*)"|`([^`]*)`/g))
    .map((m) => m[1] ?? m[2] ?? m[3] ?? '');
}
const GGW_GGENTRY_BANNED = /trigger|entry |pull|over|under|stop|stay|wait/i;

describe('🎯 NEGATIVE N4 / N5: lib/ggwGgEntry.ts types no word and does no price maths', () => {
  it('N4: no string literal holds a stock word', async () => {
    const lits = literals(await readSource('src/lib/ggwGgEntry.ts'));
    expect(lits.length).toBeGreaterThan(0);
    for (const s of lits) expect(GGW_GGENTRY_BANNED.test(s), s).toBe(false);
  });
  it('N5: no toFixed, no Math., no division or multiplication', async () => {
    const c = code(await readSource('src/lib/ggwGgEntry.ts'));
    for (const bad of ['toFixed', 'Math.', ' / ', ' * ']) expect(c.includes(bad), bad).toBe(false);
  });
  it('the module imports nothing from gajjalaWatch.ts (no cycle) and only a TYPE from chartMaps', async () => {
    const c = code(await readSource('src/lib/ggwGgEntry.ts'));
    expect(c).not.toMatch(/from '\.\/gajjalaWatch'/);
    expect(c).toMatch(/import type \{ CmLine \} from '\.\/chartMaps';/);
    expect((c.match(/^import /gm) || []).length).toBe(1);
  });
});
