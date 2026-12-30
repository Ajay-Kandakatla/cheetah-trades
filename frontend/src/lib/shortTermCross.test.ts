/* lib/shortTermCross — reading, filtering and sorting the served rows (spec st_cross rev 2 §3.9, WP-4, 2026-12-30). */
import { describe, expect, it } from 'vitest';
import {
  STC_BANNER, STC_NO_FILTERS, STC_TOGGLES, stcAgo, stcDay, stcDollars, stcFilter, stcNextSort, stcNum, stcPayload, stcSigned, stcSort,
  stcSpreadMax, stcYesNo, type StcRow, type StcSortKey, type StcToggle,
} from './shortTermCross';

type P = Record<string, any>;
const raw = (symbol: string, at: P = {}, rest: P = {}): P => ({
  symbol, name: `${symbol} Inc`, industry: '28', close: 10, adv50: 5e6, adr20: 3,
  crosses: { x930: { date: '2026-12-28', ago: 1 }, x921: null },
  at_cross: {
    pair: 'x930', ema: {}, slope: { 9: 0.3, 21: 0.2, 30: 0.1, 50: 0.01 }, both_rising: true, all_rising: true, spread_pct: 0.8, spread_back_pct: 1.2,
    spread_state: 'narrowing', macd_line: 0.1, macd_state: 'above', vs_qqq: 1, vs_industry: 1, ...at,
  },
  pullback: { state: 'signal', date: '2026-12-29', ago: 0, failing: [] }, arms: ['x930'], aggressive: null, ...rest,
});
const wrap = (rows: unknown, rest: P = {}): P => ({ status: 'ready', label: 'x', as_of: '2026-12-29', expected_as_of: '2026-12-29', banner: 'B', rows, ...rest });
const read = (...rows: P[]): StcRow[] => {
  const p = stcPayload(wrap(rows));
  if (!p || p.status === 'off') throw new Error('not read');
  return p.rows;
};
const names = (rows: StcRow[]) => rows.map((r) => r.symbol);

/** A row where nothing is known. */
const blank = raw('ZZNA', {
  slope: {}, both_rising: null, all_rising: null, spread_pct: null, spread_back_pct: null, spread_state: 'unknown', macd_line: null, macd_state: 'unknown',
  vs_qqq: null, vs_industry: null,
}, { name: null, industry: null, close: null, adv50: null, adr20: null, crosses: { x930: null, x921: null }, pullback: { state: 'unknown', date: null, ago: null, failing: [] } });

describe('reading the answer', () => {
  it('off, and the three states', () => {
    expect(stcPayload({ status: 'off' })).toEqual({ status: 'off' });
    for (const status of ['ready', 'building', 'error']) expect(stcPayload(wrap([], { status }))).toMatchObject({ status, banner: 'B', rows: [] });
  });
  it('NEGATIVE what is not an answer is null, and a ready answer without rows is never an empty list', () => {
    for (const j of [null, undefined, 3, 'x', [], {}, { status: 'live' }, wrap(null), wrap(undefined), wrap({})]) expect(stcPayload(j)).toBeNull();
  });
  it('NEGATIVE an answer without a banner still has one, and only a filled block counts as measured', () => {
    expect(stcPayload(wrap([], { banner: ' ' }))).toMatchObject({ banner: STC_BANNER, measured: false });
    for (const measured of [null, {}, [], 'x', true]) expect(stcPayload(wrap([], { measured }))).toMatchObject({ measured: false });
    expect(stcPayload(wrap([], { measured: { line: 'L' } }))).toMatchObject({ measured: true });
  });
  it('NEGATIVE junk in a row is unknown, and a row without a symbol is dropped', () => {
    const got = read({ symbol: 'ZZBAD', close: '10', at_cross: { vs_qqq: 'NaN', both_rising: 1 }, crosses: 'x', pullback: null, aggressive: 'yes' }, { symbol: '' }, { name: 'none' });
    expect(names(got)).toEqual(['ZZBAD']);
    expect(got[0]).toMatchObject({ close: null, aggressive: null, crosses: { x930: null, x921: null }, pullback: { state: 'unknown', failing: [] } });
    expect(got[0].at_cross).toMatchObject({ vs_qqq: null, both_rising: null, spread_state: 'unknown', macd_state: 'unknown' });
  });
});

describe('filters', () => {
  const FAILS: Record<StcToggle, P> = {
    rising: raw('ZZNO', { both_rising: false }), macd: raw('ZZNO', { macd_state: 'not_above' }), qqq: raw('ZZNO', { vs_qqq: 0 }),
    industry: raw('ZZNO', { vs_industry: -1 }), pullback: raw('ZZNO', {}, { pullback: { state: 'none_yet' } }),
    shrinking: raw('ZZNO', { spread_state: 'same' }), all_rising: raw('ZZNO', { all_rising: false }),
  };
  it('all start off and hide nothing', () => {
    expect(STC_NO_FILTERS).toEqual({ pair: null, on: new Set(), spread: '' });
    expect(names(stcFilter(read(raw('ZZOK'), blank), STC_NO_FILTERS))).toEqual(['ZZOK', 'ZZNA']);
  });
  it.each(STC_TOGGLES.map((t) => [t.key]))('NEGATIVE %s: a pass stays, a fail and an unknown go', (key) => {
    expect(names(stcFilter(read(raw('ZZOK'), FAILS[key], blank), { ...STC_NO_FILTERS, on: new Set([key]) }))).toEqual(['ZZOK']);
  });
  it('the pair keeps the names that show that cross', () => {
    const rows = read(raw('ZZA'), raw('ZZB', {}, { crosses: { x930: null, x921: { date: '2026-12-29', ago: 0 } } }));
    expect(names(stcFilter(rows, { ...STC_NO_FILTERS, pair: 'x930' }))).toEqual(['ZZA']);
    expect(names(stcFilter(rows, { ...STC_NO_FILTERS, pair: 'x921' }))).toEqual(['ZZB']);
  });
  it('the spread box: at most, the edge included; NEGATIVE an unknown spread never passes', () => {
    const rows = read(raw('ZZA', { spread_pct: 0.8 }), raw('ZZB', { spread_pct: 0.81 }), blank);
    expect(names(stcFilter(rows, { ...STC_NO_FILTERS, spread: '0.8' }))).toEqual(['ZZA']);
    expect(names(stcFilter(rows, { ...STC_NO_FILTERS, spread: '0' }))).toEqual([]);
  });
  it('NEGATIVE an empty box is no filter, and what is not a number filters nothing and says so', () => {
    const rows = read(raw('ZZA'), blank);
    for (const spread of ['', '  ']) {
      expect(stcSpreadMax(spread)).toEqual({ max: null, bad: false });
      expect(stcFilter(rows, { ...STC_NO_FILTERS, spread })).toHaveLength(2);
    }
    for (const spread of ['x', '-1', '1e3', '0.8%', '1.2.3', '.']) {
      expect(stcSpreadMax(spread)).toEqual({ max: null, bad: true });
      expect(stcFilter(rows, { ...STC_NO_FILTERS, spread })).toHaveLength(2);
    }
    expect(stcSpreadMax(' .5 ')).toEqual({ max: 0.5, bad: false });
  });
  it('several filters must all hold', () => {
    expect(names(stcFilter(read(raw('ZZOK'), raw('ZZA', { vs_qqq: -1 }), raw('ZZB', { macd_state: 'not_above' })),
      { pair: 'x930', on: new Set(['macd', 'qqq']), spread: '1' }))).toEqual(['ZZOK']);
  });
});

describe('sort', () => {
  const KEYS: StcSortKey[] = ['x930', 'x921', 'slope', 'spread', 'macd', 'vs_qqq', 'vs_industry', 'pullback', 'industry', 'close', 'adv50', 'adr20'];
  it.each(KEYS)('NEGATIVE %s: a missing value is last both ways', (key) => {
    const full = raw('ZZOK', {}, { crosses: { x930: { date: 'd', ago: 1 }, x921: { date: 'd', ago: 1 } } });
    for (const dir of ['asc', 'desc'] as const) expect(names(stcSort(read(blank, full), { key, dir }))).toEqual(['ZZOK', 'ZZNA']);
  });
  it('sorts both ways, ties by symbol, and leaves the served order alone when there is no sort', () => {
    const rows = read(raw('ZZC', { vs_qqq: 1 }), raw('ZZB', { vs_qqq: 3 }), raw('ZZA', { vs_qqq: 1 }));
    expect(names(stcSort(rows, { key: 'vs_qqq', dir: 'desc' }))).toEqual(['ZZB', 'ZZA', 'ZZC']);
    expect(names(stcSort(rows, { key: 'vs_qqq', dir: 'asc' }))).toEqual(['ZZA', 'ZZC', 'ZZB']);
    expect(names(stcSort(rows, null))).toEqual(['ZZC', 'ZZB', 'ZZA']);
    expect(names(rows)).toEqual(['ZZC', 'ZZB', 'ZZA']);
  });
  it('a pullback that is not there yet has no date to sort by', () => {
    const wait = raw('ZZW', {}, { pullback: { state: 'none_yet', date: null, ago: 0, failing: [] } });
    expect(names(stcSort(read(wait, raw('ZZX')), { key: 'pullback', dir: 'asc' }))).toEqual(['ZZX', 'ZZW']);
  });
  it('a header tap: first way, other way, served order', () => {
    const one = stcNextSort(null, 'slope');
    expect(one).toEqual({ key: 'slope', dir: 'desc' });
    expect(stcNextSort(one, 'slope')).toEqual({ key: 'slope', dir: 'asc' });
    expect(stcNextSort(stcNextSort(one, 'slope'), 'slope')).toBeNull();
    expect(stcNextSort(one, 'x930')).toEqual({ key: 'x930', dir: 'asc' });
  });
});

describe('words', () => {
  it('numbers, and NEGATIVE null is never 0', () => {
    expect([stcNum(null), stcSigned(null), stcDollars(null), stcDay(null), stcAgo(null), stcYesNo(null)]).toEqual(Array(6).fill('unknown'));
    expect([stcNum(1.234, 1, '%'), stcSigned(1.25, 1), stcSigned(-0.5), stcSigned(-0.001)]).toEqual(['1.2%', '+1.3', '−0.50', '0.00']);
    expect([stcDollars(94_408_061), stcDollars(2.5e9), stcDollars(12_300), stcDollars(-1)]).toEqual(['$94.4M', '$2.5B', '$12K', 'unknown']);
    expect([stcDay('2026-12-28'), stcAgo(0), stcAgo(1), stcAgo(21), stcYesNo(true), stcYesNo(false)])
      .toEqual(['12-28', 'last close', '1 session ago', '21 sessions ago', 'yes', 'no']);
  });
});
