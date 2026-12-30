/* "Ajay's Watch List": the parser and the order of its rows (2026-12-29, watch_mine spec §3.3). */
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  CW_MINE_OPEN_KEY, CW_MINE_PATH, CW_MINE_REMOVE_TITLE, CW_MINE_TITLE, CW_PLUS_ON, cwMineRemovePath, cwMineRows, parseCwMine, readCwMineOpen, saveCwMineOpen,
} from './cwMine';

const at = '2026-12-29T14:10:00-05:00';
const RAW = {
  state: 'ok', title: "Ajay's Watch List", count: 2, max: 18,
  rows: [{ symbol: 'NVDA', added_at: at }, { symbol: 'OMH', added_at: null }],
  words: { empty: 'E', remove_label: '✕', remove_title: 'Remove {sym} from your watch list', chart_label: 'Chart', info: ['a', 'b'] },
};
const syms = (rows: { symbol: string }[]) => rows.map((r) => r.symbol);

afterEach(() => { vi.unstubAllGlobals(); });

describe('parseCwMine', () => {
  it('reads the served answer as it is', () => {
    const { state: _state, ...want } = RAW;
    expect(parseCwMine(RAW)).toEqual(want);
  });
  it('NEGATIVE: owner only, off, error, no title, no rows and junk are no list, never an empty one', () => {
    for (const bad of [null, undefined, 'x', [], {}, { state: 'owner_only' }, { state: 'off' }, { state: 'error', reason: 'X' },
      { ...RAW, state: 'error' }, { ...RAW, title: ' ' }, { ...RAW, rows: null }, { ...RAW, rows: {} }]) expect(parseCwMine(bad)).toBeNull();
  });
  it('NEGATIVE: a junk row is dropped, a junk date is no date, a junk cap is no cap', () => {
    const m = parseCwMine({ ...RAW, count: 'x', max: null, rows: [null, 3, { symbol: ' ' }, { symbol: 'AA', added_at: 5 }], words: { info: [1, 'ok', ''] } })!;
    expect(m.rows).toEqual([{ symbol: 'AA', added_at: null }]);
    expect([m.count, m.max, m.words.info]).toEqual([1, null, ['ok']]);
  });
});

describe('cwMineRows', () => {
  const served = [{ symbol: 'C', added_at: at }, { symbol: 'A', added_at: at }, { symbol: 'B', added_at: null }];
  it('keeps the served order, whatever order the store has', () => {
    expect(cwMineRows(served, ['A', 'B', 'C'])).toEqual(served);
  });
  it('puts the names just added on top, the latest first, undated', () => {
    const rows = cwMineRows(served, ['A', 'B', 'C', 'NEW1', 'NEW2']);
    expect(syms(rows)).toEqual(['NEW2', 'NEW1', 'C', 'A', 'B']);
    expect(rows[0].added_at).toBeNull();
  });
  it('NEGATIVE: a served name the store no longer holds is dropped', () => {
    expect(syms(cwMineRows(served, ['A', 'B']))).toEqual(['A', 'B']);
    expect(cwMineRows(served, [])).toEqual([]);
  });
  it('NEGATIVE: BRK.B and brk-b are one name, never two rows', () => {
    expect(syms(cwMineRows([{ symbol: 'BRK.B', added_at: at }], ['brk-b']))).toEqual(['BRK.B']);
  });
  it('NEGATIVE: neither input is changed', () => {
    const store = Object.freeze(['X', 'Y']) as readonly string[];
    expect(syms(cwMineRows(Object.freeze([...served]), store))).toEqual(['Y', 'X']);
    expect(store).toEqual(['X', 'Y']);
  });
});

describe('the constants and the remembered choice', () => {
  it('holds the route, the title, the switch (this page\'s own ➕ is held off) and a cw.* key', () => {
    expect([CW_MINE_PATH, CW_MINE_TITLE, CW_PLUS_ON]).toEqual(['/chart-maps/common-watch/mine', "Ajay's Watch List", false]);
    expect(CW_MINE_OPEN_KEY).toMatch(/^cw\./);
  });
  it('the remove path is his own list\'s, one encoded name; the ✕ says list only', () => {
    expect(cwMineRemovePath(' BRK.B ')).toBe('/chart-maps/common-watch/mine/BRK.B');
    expect(cwMineRemovePath('A/B')).toBe('/chart-maps/common-watch/mine/A%2FB');
    expect(CW_MINE_REMOVE_TITLE).toBe('Take {sym} off your list only');
  });
  it('is open unless he closed it; NEGATIVE: a blocked storage reads open and never throws', () => {
    const m = new Map<string, string>();
    vi.stubGlobal('localStorage', { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, v); } });
    expect(readCwMineOpen()).toBe(true);
    saveCwMineOpen(false);
    expect([m.get(CW_MINE_OPEN_KEY), readCwMineOpen()]).toEqual(['0', false]);
    saveCwMineOpen(true);
    expect(readCwMineOpen()).toBe(true);
    const no = () => { throw new Error('blocked'); };
    vi.stubGlobal('localStorage', { getItem: no, setItem: no });
    expect(readCwMineOpen()).toBe(true);
    expect(() => saveCwMineOpen(false)).not.toThrow();
  });
});
