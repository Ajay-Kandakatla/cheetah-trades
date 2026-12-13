/* 🅿️ # — the served repeat count on the 🅿️ chip: the lib side (2026-12-13, spec ptag §3.4 / §4.4, WP fe-ptag).
 * Ajay 2026-12-13: "Give a # to Ptag to if its was more than one for a stocks.."
 *
 * Pinned: readPm keeps a served whole number >= 2 as `count` (else null) and the served `count_text`; the 🅿️ chip text
 * is the SERVED text verbatim; no served title → the title is the text; `count` rides on the chip only when served.
 * NEGATIVES: count 1 / 0 / 2.5 / "3" / NaN / Infinity / -3 → null; count_of / count_over / sessions are never read
 * into the lib's shapes; the lib still exports no sort / filter / comparator. */
import { describe, expect, it } from 'vitest';
import { ggTapeChips, ggTapePmChip, parseGgTapeRead, parseGgTapeTags, type GgTapePm } from './ggTapeTags';

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

const block = (o: Record<string, unknown> = {}) => ({
  key: 'pm', text: '🅿️ 42% #3', pct: 42.1, of: 'float', final: true, as_of_et: '09:30',
  title: 'served-title · served-count-head', lines: ['head', 'second', 'measured one', 'served count line'],
  count: 3, count_text: '#3', count_of: 4, count_over: 1,
  sessions: [{ date: '2026-12-10', text: '12%' }, { date: '2026-12-11', text: '0.3%' }, { date: '2026-12-13', text: '42%' }],
  ...o,
});
function pmOf(b: unknown): GgTapePm | null {
  const p = parseGgTapeTags({ state: 'ok', session: '2026-12-13', live: true, rows: { X: { pm: b } } });
  if (p.kind !== 'ok') throw new Error('ok');
  return p.payload.rows.X?.pm ?? null;
}

describe('🅿️ # — readPm', () => {
  it('a served count 3 → 3, count_text "#3", the text verbatim', () => {
    const pm = pmOf(block())!;
    expect(pm.count).toBe(3);
    expect(pm.count_text).toBe('#3');
    expect(pm.text).toBe('🅿️ 42% #3');
    expect(pm.lines[pm.lines.length - 1]).toBe('served count line');
  });

  it('count 2 (his "more than one") → 2; a large count stays as served', () => {
    expect(pmOf(block({ count: 2, count_text: '#2' }))!.count).toBe(2);
    expect(pmOf(block({ count: 10, count_text: '#10' }))!.count).toBe(10);
  });

  it('NEGATIVE count 1 / 0 / 2.5 / "3" / NaN / Infinity / -3 / null / true → null', () => {
    for (const c of [1, 0, 2.5, '3', NaN, Infinity, -3, null, true, [3], { n: 3 }]) {
      expect(pmOf(block({ count: c }))!.count).toBeNull();
    }
  });

  it('NEGATIVE a block without count / count_text → both null', () => {
    const b = block();
    delete (b as any).count;
    delete (b as any).count_text;
    const pm = pmOf(b)!;
    expect(pm.count).toBeNull();
    expect(pm.count_text).toBeNull();
  });

  it('NEGATIVE an empty / blank / numeric count_text → null', () => {
    for (const t of ['', '   ', 3, null]) expect(pmOf(block({ count_text: t }))!.count_text).toBeNull();
  });

  it('NEGATIVE count_of / count_over / sessions are not read into the lib shape', () => {
    const pm = pmOf(block())! as Record<string, unknown>;
    for (const k of ['count_of', 'count_over', 'sessions']) expect(k in pm).toBe(false);
  });
});

describe('🅿️ # — ggTapePmChip', () => {
  it('the chip text is the served text verbatim; count rides along; the served title is kept', () => {
    const p = parseGgTapeTags({ state: 'ok', rows: { X: { pm: block() } } });
    if (p.kind !== 'ok') throw new Error('ok');
    expect(ggTapePmChip(p.payload.rows.X)).toEqual({
      key: 'pm', text: '🅿️ 42% #3', title: 'served-title · served-count-head', tone: 'flat', tape: false, count: 3,
    });
  });

  it('no served title → the title is the served text', () => {
    for (const t of [undefined, null, '', '  ', 7]) {
      const p = parseGgTapeTags({ state: 'ok', rows: { X: { pm: block({ title: t }) } } });
      if (p.kind !== 'ok') throw new Error('ok');
      expect(ggTapePmChip(p.payload.rows.X)!.title).toBe('🅿️ 42% #3');
    }
  });

  it('NEGATIVE the FE joins nothing: a served text without "#" beside count 3 stays as served', () => {
    const p = parseGgTapeTags({ state: 'ok', rows: { X: { pm: block({ text: '🅿️ 42%' }) } } });
    if (p.kind !== 'ok') throw new Error('ok');
    const c = ggTapePmChip(p.payload.rows.X)!;
    expect(c.text).toBe('🅿️ 42%');
    expect(c.count).toBe(3);
  });

  it('NEGATIVE no count (or a bad one) → the chip carries no `count` key at all', () => {
    for (const cnt of [undefined, 1, 0, 2.5, '3', NaN]) {
      const p = parseGgTapeTags({ state: 'ok', rows: { X: { pm: block({ count: cnt, text: '🅿️ 42%' }) } } });
      if (p.kind !== 'ok') throw new Error('ok');
      const c = ggTapePmChip(p.payload.rows.X)!;
      expect('count' in c).toBe(false);
      expect(c.text).toBe('🅿️ 42%');
    }
  });

  it('NEGATIVE a pm_why row → no chip', () => {
    const p = parseGgTapeTags({ state: 'ok', rows: { X: { pm_why: 'no float on file', count: 3 } } });
    if (p.kind !== 'ok') throw new Error('ok');
    expect(p.payload.rows.X.pm).toBeNull();
    expect(ggTapePmChip(p.payload.rows.X)).toBeNull();
  });

  it('NEGATIVE the tape chips never carry a count, even when a tag is served one', () => {
    const t = parseGgTapeRead({
      state: 'ok', read: 'ok', session: '2026-12-13',
      tape: { tags: [{ key: 'buyers', text: '⚖️ 60%', tone: 'buy', count: 3, lines: [] }] },
    });
    if (t.kind !== 'ok') throw new Error('ok');
    expect(ggTapeChips(t.tape).every((c) => !('count' in c))).toBe(true);
  });
});

describe('🅿️ # — source guards', () => {
  it('NEGATIVE the lib still exports no sort / filter / comparator', async () => {
    const lib = await readSource('src/lib/ggTapeTags.ts');
    expect(/export (const|function) \w*(sort|Sort|filter|Filter|compare|Compare)/.test(lib)).toBe(false);
  });

  it('NEGATIVE the matcher bites a planted sort export', () => {
    const planted = 'export function sortByPmCount(a, b) { return 0; }';
    expect(/export (const|function) \w*(sort|Sort|filter|Filter|compare|Compare)/.test(planted)).toBe(true);
  });

  it('NEGATIVE the lib never builds a "#" itself (no template or concat with #)', async () => {
    const lib = await readSource('src/lib/ggTapeTags.ts');
    expect(lib).not.toMatch(/`#\$\{/);
    expect(lib).not.toMatch(/'#'\s*\+/);
  });
});
