/* Daily Shortlist: the parser and the splitter (2026-12-30). Nothing is dropped, rounded or guessed: a bad part fails the whole
 * answer. The first fixture is Ajay's own morning sample, the second is made up in full. */
import { describe, expect, it, vi } from 'vitest';
import morning from '../test/fixtures/daily_shortlist.json';
import levels from '../test/fixtures/daily_shortlist_levels.json';
import { DS_OPEN_KEY, DS_PATH, DS_TITLE, dsSplit, dsSymbols, parseDs, readDsOpen, saveDsOpen, type DsShown } from './dailyShortlist';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const edit = (f: (r: Any) => void, from: Any = morning.served): Any => { const r = JSON.parse(JSON.stringify(from)); f(r); return r; };
const groups = (r: Any): Any[] => r.report.sections.flatMap((s: Any) => s.groups);
const text = (r: Any) => r.report.raw_text as string;

describe('the fixtures', () => {
  it('are the backend copies, byte for byte', async () => {
    const fs: Any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    for (const [ours, theirs] of [['daily_shortlist', 'daily_shortlist_2026_12_30'], ['daily_shortlist_levels', 'daily_shortlist_levels_2026_12_30']]) {
      expect(fs.readFileSync(`src/test/fixtures/${ours}.json`, 'utf8')).toBe(fs.readFileSync(`../backend/tests/fixtures/${theirs}.json`, 'utf8'));
    }
  });
  it('say they are not a real report', () => {
    for (const f of [morning, levels]) expect(f._note).toContain('Not a real report');
  });
});

describe('parseDs', () => {
  it('keeps every field of both answers as served', () => {
    for (const f of [morning, levels]) expect(parseDs(f.served)).toEqual((({ v: _v, ...rest }) => rest)(f.served as Any));
    expect((parseDs(morning.served) as DsShown).title).toBe(DS_TITLE);
    expect(DS_PATH).toBe('/chart-maps/daily-shortlist');
  });
  it('reads the empty answer, and off / error with nothing else in them', () => {
    expect(parseDs(morning.served_empty)).toMatchObject({ state: 'empty', text: 'No report stored yet. Saving is off.', report: null, history: [] });
    expect(parseDs({ state: 'off' })).toEqual({ state: 'off' });
    expect(parseDs({ state: 'error', text: 'x' })).toEqual({ state: 'error' });
  });
  it('a report with nine empty groups is still a report', () => {
    const r = edit((x) => groups(x).forEach((g) => { g.rows = []; }));
    expect(groups(parseDs(r))).toHaveLength(9);
  });

  const bad: [string, (r: Any) => void][] = [
    ['a number where text is due', (r) => { groups(r)[0].rows[0].words = 28.6; }],
    ['a row with no symbol', (r) => { groups(r)[0].rows[1].symbol = null; }],
    ['a row with a blank symbol', (r) => { groups(r)[0].rows[1].symbol = ' '; }],
    ['a row with a missing level', (r) => { delete groups(r)[3].rows[0].stop; }],
    ['a row that is a string', (r) => { groups(r)[8].rows[2] = 'WTF'; }],
    ['a group with no rows list', (r) => { delete groups(r)[1].rows; }],
    ['a group with no stated flag', (r) => { delete groups(r)[4].stated; }],
    ['a group not mentioned that has names', (r) => { groups(r)[3].stated = false; }],
    ['a group that is null', (r) => { r.report.sections[0].groups[1] = null; }],
    ['a section with no group', (r) => { r.report.sections[2].groups = []; }],
    ['no section', (r) => { r.report.sections = []; }],
    ['no raw text', (r) => { delete r.report.raw_text; }],
    ['a blank raw text', (r) => { r.report.raw_text = ''; }],
    ['no received time', (r) => { r.report.received = null; }],
    ['ready with no report', (r) => { r.report = null; }],
    ['a bad history line', (r) => { r.history[0].when = 5; }],
    ['a missing word', (r) => { delete r.words.not_stated; }],
    ['an unknown state', (r) => { r.state = 'fresh'; }],
    ['empty that carries a report', (r) => { r.state = 'empty'; r.text = 'x'; }],
  ];
  it.each(bad)('NEG: %s fails the whole answer', (_name, f) => { expect(parseDs(edit(f))).toBeNull(); });
  it.each([null, undefined, 'x', 5, [], {}])('NEG: %j is not an answer', (v) => { expect(parseDs(v)).toBeNull(); });
});

describe('dsSplit', () => {
  const symbols = (f: Any) => dsSymbols((parseDs(f.served) as DsShown).report!);
  it('joined, the pieces are the text; every ticker of the report is cut out, TSEM130.83 too', () => {
    for (const f of [morning, levels]) {
      const got = dsSplit(text(f.served), symbols(f));
      expect(got.map((p) => p.text).join('')).toBe(text(f.served));
      expect(new Set(got.flatMap((p) => p.symbol ?? []))).toEqual(new Set(symbols(f)));
    }
    const got = dsSplit('SAIL 28.60,TSEM130.83', ['SAIL', 'TSEM']);
    expect(got).toEqual([{ text: 'SAIL', symbol: 'SAIL' }, { text: ' 28.60,' }, { text: 'TSEM', symbol: 'TSEM' }, { text: '130.83' }]);
  });
  it('takes the longest name first', () => {
    expect(dsSplit('BRK.B and BRK', ['BRK', 'BRK.B']).flatMap((p) => p.symbol ?? [])).toEqual(['BRK.B', 'BRK']);
  });
  it('NEG: no symbols, no match or no text is one plain piece', () => {
    expect(dsSplit('SAIL 28.60', [])).toEqual([{ text: 'SAIL 28.60' }]);
    expect(dsSplit('nothing here', ['SAIL'])).toEqual([{ text: 'nothing here' }]);
    expect(dsSplit('', ['SAIL'])).toEqual([{ text: '' }]);
  });
  it('NEG: a part of a name, lower case or another class is not cut out', () => {
    for (const [t, s] of [['SAIL', 'SAI'], ['SAIL', 'AIL'], ['sail', 'SAIL'], ['BRK.B', 'BRK'], ['X.SAIL', 'SAIL'], ['7SAIL', 'SAIL']]) {
      expect(dsSplit(t, [s])).toEqual([{ text: t }]);
    }
  });
  it('NEG: a name with signs in it is read as text, not as a pattern', () => {
    expect(dsSplit('BRKXB', ['BRK.B'])).toEqual([{ text: 'BRKXB' }]);
    expect(dsSplit('see ^VIX', ['^VIX'])).toEqual([{ text: 'see ' }, { text: '^VIX', symbol: '^VIX' }]);
  });
});

describe('open or closed', () => {
  it('is open until he closes it, and survives a browser that keeps nothing', () => {
    const kept = new Map<string, string>();
    vi.stubGlobal('localStorage', { getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, v); } });
    expect(readDsOpen()).toBe(true);
    saveDsOpen(false);
    expect([...kept]).toEqual([[DS_OPEN_KEY, '0']]);
    expect(readDsOpen()).toBe(false);
    saveDsOpen(true);
    expect(readDsOpen()).toBe(true);
    vi.stubGlobal('localStorage', { getItem: () => { throw new Error('no'); }, setItem: () => { throw new Error('no'); } });
    expect(readDsOpen()).toBe(true);
    expect(() => saveDsOpen(false)).not.toThrow();
    vi.unstubAllGlobals();
  });
});
