/* 📑 Filings tab — the pure half (lib/filings.ts, spec `filings` §3.6). Positives and NEGATIVES: a missing value sorts
 * last both ways, a sort never moves a row to another day, filters count POSTS, a bad payload is refused, the age line
 * picks its unit, a non-https link is refused. */
import { describe, expect, it } from 'vitest';
import {
  FILINGS_PATH, FT_FAST_POLLS_MAX, FT_NO_FILTERS, filingsUrl, ftAgeText, ftCount, ftDayGroups, ftFilter, ftFilterOn,
  ftKind, ftNextSort, ftOfPost, ftPayload, ftPct, ftPctReason, ftPostCount, ftPostReason, ftPrice, ftSafeLink,
  ftSortRows,
} from './filings';
import type { FtRow } from './filings';
import { HS_MAX_SORT_KEYS } from './hottestSort';

const row = (row_id: string, extra: Partial<FtRow> = {}): FtRow => ({
  row_id, id: Number(row_id.split(':')[0]), day_et: '2026-12-16', kind: 'insider_buy', symbol: row_id.split(':')[1] ?? null,
  ...extra,
});

describe('url, payload, kind', () => {
  it('latest page has no end; an older page carries ?end=', () => {
    expect(filingsUrl('http://x', null)).toBe(`http://x${FILINGS_PATH}`);
    expect(filingsUrl('http://x', '')).toBe(`http://x${FILINGS_PATH}`);
    expect(filingsUrl('http://x', '2026-12-15')).toBe(`http://x${FILINGS_PATH}?end=2026-12-15`);
  });
  it('NEG a payload without a rows array is refused; rows without row_id are dropped', () => {
    expect(ftPayload(null)).toBeNull();
    expect(ftPayload({ rows: 'x' })).toBeNull();
    expect(ftPayload([])).toBeNull();
    const p = ftPayload({ rows: [{ row_id: '1:A', id: 1 }, { id: 2 }, null, 'x'] });
    expect(p!.rows.map((r) => r.row_id)).toEqual(['1:A']);
  });
  it('NEG an unknown kind is Other', () => {
    expect(ftKind('insider_sell')).toBe('insider_sell');
    expect(ftKind('weird')).toBe('other');
    expect(ftKind(null)).toBe('other');
  });
  it('the fast re-fetch cap is 15 (spec §3.6)', () => {
    expect(FT_FAST_POLLS_MAX).toBe(15);
  });
});

describe('formatters', () => {
  it('age line units: s under 120 s, min under 120 min, h under 48 h, else d', () => {
    expect(ftAgeText(5)).toBe('5 s before');
    expect(ftAgeText(5700)).toBe('95 min before');
    expect(ftAgeText(14_657)).toBe('4 h before');
    expect(ftAgeText(3 * 86400)).toBe('3 d before');
  });
  it('NEG age: missing / negative / NaN -> null', () => {
    expect(ftAgeText(null)).toBeNull();
    expect(ftAgeText(-1)).toBeNull();
    expect(ftAgeText(Number.NaN)).toBeNull();
  });
  it('prices, percents and counts', () => {
    expect(ftPrice(16.3)).toBe('16.30');
    expect(ftPrice(0.8948)).toBe('0.8948');
    expect(ftPct(20)).toBe('+20.00%');
    expect(ftPct(-1.5)).toBe('-1.50%');
    expect(ftCount(4261)).toBe('4,261');
    expect(ftCount(14_700)).toBe('14.7K');
    expect(ftCount(1_020_000)).toBe('1.02M');
  });
  it('NEG only https links are drawn', () => {
    expect(ftSafeLink('https://filingtracker.ai/filing/1')).toBe(true);
    expect(ftSafeLink('http://filingtracker.ai/filing/1')).toBe(false);
    expect(ftSafeLink('javascript:alert(1)')).toBe(false);
    expect(ftSafeLink(null)).toBe(false);
  });
  it('NEG reasons: no symbol beats everything; served reason words; never an empty title', () => {
    expect(ftPostReason(row('1', { symbol: null }))).toBe('no symbol in the post');
    expect(ftPostReason(row('1:A', { px: { post_reason: 'no_bars' } }))).toBe('no bars for this symbol');
    expect(ftPostReason(row('1:A', { px: null }))).toBe('not read yet');
    expect(ftPctReason(row('1:A', { px: { post: 2, pct_reason: 'no_recent_price' } })))
      .toBe('not read since the last session — reading now');
    expect(ftPctReason(row('1:A', { px: { post: 2, pct_reason: null } }))).toBe('no trade since the post yet');
  });
  it('{i} of {n} only for a several-symbol post', () => {
    expect(ftOfPost(row('9:SYM', { of_post: 3, symbols: ['HOOD', 'SYM', 'TDW'] }))).toBe('2 of 3');
    expect(ftOfPost(row('9:SYM', { of_post: 1, symbols: ['SYM'] }))).toBeNull();
    expect(ftOfPost(row('9', { symbol: null, of_post: 3, symbols: ['A', 'B', 'C'] }))).toBeNull();
  });
});

describe('filters', () => {
  const rows = [
    row('1:A', { kind: 'insider_buy', hot: true, small_cap: true }),
    row('2:B', { kind: 'insider_sell', hot: false }),
    row('3:C', { kind: 'other', theme_hot: true, of_post: 2, symbols: ['C', 'D'] }),
    row('3:D', { kind: 'other', of_post: 2, symbols: ['C', 'D'] }),
  ];
  it('none on = all rows; kinds OR, hot / small AND on top', () => {
    expect(ftFilterOn(FT_NO_FILTERS)).toBe(false);
    expect(ftFilter(rows, FT_NO_FILTERS)).toHaveLength(4);
    expect(ftFilter(rows, { kinds: ['insider_buy', 'insider_sell'], hot: false, small: false }).map((r) => r.row_id))
      .toEqual(['1:A', '2:B']);
    expect(ftFilter(rows, { kinds: ['insider_buy', 'insider_sell'], hot: true, small: false }).map((r) => r.row_id))
      .toEqual(['1:A']);
  });
  it('NEG a sell is never kept by the Buys chip', () => {
    expect(ftFilter(rows, { kinds: ['insider_buy'], hot: false, small: false }).map((r) => r.kind)).toEqual(['insider_buy']);
  });
  it('the hot chip keeps sector-hot AND theme-hot names', () => {
    expect(ftFilter(rows, { kinds: [], hot: true, small: false }).map((r) => r.row_id)).toEqual(['1:A', '3:C']);
  });
  it('NEG post count: two rows of one post = 1', () => {
    expect(ftPostCount(rows)).toBe(3);
    expect(ftPostCount(rows.slice(2))).toBe(1);
  });
});

describe('sort inside each day', () => {
  const rows = [
    row('1:A', { day_et: '2026-12-17', px: { pct: 5 } }),
    row('2:B', { day_et: '2026-12-17', px: { pct: null } }),
    row('3:C', { day_et: '2026-12-16', px: { pct: 50 } }),
    row('4:D', { day_et: '2026-12-16', px: { pct: -2 } }),
    row('5:E', { day_et: '2026-12-16', px: null }),
    row('6:F', { day_et: '2026-12-16', px: { pct: 1 } }),
  ];
  const days = [{ day: '2026-12-17', label: 'Thu 12-17' }, { day: '2026-12-16', label: 'Wed 12-16' }];
  it('null plan = the served order', () => {
    expect(ftSortRows(rows, null).map((r) => r.row_id)).toEqual(rows.map((r) => r.row_id));
  });
  it('NEG a missing value is last both ways', () => {
    const desc = ftSortRows(rows, { sort: 'pct', dir: 'desc', thenBy: [] }).map((r) => r.row_id);
    const asc = ftSortRows(rows, { sort: 'pct', dir: 'asc', thenBy: [] }).map((r) => r.row_id);
    expect(desc).toEqual(['3:C', '1:A', '6:F', '4:D', '2:B', '5:E']);
    expect(asc).toEqual(['4:D', '6:F', '1:A', '3:C', '2:B', '5:E']);
  });
  it('NEG a sort never moves a row to another day; days stay newest first', () => {
    const g = ftDayGroups(rows, days, { sort: 'pct', dir: 'desc', thenBy: [] });
    expect(g.map((d) => d.day)).toEqual(['2026-12-17', '2026-12-16']);
    expect(g[0].rows.map((r) => r.row_id)).toEqual(['1:A', '2:B']);
    expect(g[1].rows.map((r) => r.row_id)).toEqual(['3:C', '6:F', '4:D', '5:E']);
  });
  it('NEG a day the rows carry but days[] does not is still drawn (its date as label); an empty day is dropped', () => {
    const g = ftDayGroups([...rows, row('7:G', { day_et: '2026-12-18' })], [...days, { day: '2026-12-15' }], null);
    expect(g.map((d) => [d.day, d.label])).toEqual([
      ['2026-12-17', 'Thu 12-17'], ['2026-12-16', 'Wed 12-16'], ['2026-12-18', '2026-12-18']]);
  });
  it('NEG additive keys stop at HS_MAX_SORT_KEYS', () => {
    let s = ftNextSort(null, 'pct', false);
    s = ftNextSort(s, 'shares', true);
    s = ftNextSort(s, 'now', true);
    const full = ftNextSort(s, 'market_cap', true);
    expect(1 + full.thenBy.length).toBe(HS_MAX_SORT_KEYS);
    expect(full.thenBy.map((t) => t.key)).toEqual(['shares', 'now']);
  });
  it('the first click with no plan opens the key at its default direction (shift too)', () => {
    expect(ftNextSort(null, 'next_earnings', true)).toEqual({ sort: 'next_earnings', dir: 'asc', thenBy: [] });
    expect(ftNextSort(null, 'pct', false)).toEqual({ sort: 'pct', dir: 'desc', thenBy: [] });
  });
});
