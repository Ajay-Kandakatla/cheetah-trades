import { describe, it, expect } from 'vitest';
import {
  BW_LINK_LABEL, BW_PATH, BW_ROUTE, bwBlock, bwChartable, bwFilter, bwMarks, bwMd, bwPct, bwSort, bwX, parseBigWinners,
  type BwRow,
} from './bigWinners';

/* 🏆 Big winners — the pure half (spec big winners rev 1 §3.8, WP-4). Fixture rows from the spec's §3.2 schema with
 * the MRNA numbers of §1.5, MU carried on both lists, CFLT / EA ended, and the negatives. */

const blk = (o: Record<string, unknown>) => ({
  first_date: '2026-01-02', first_close: 10, peak_date: '2026-06-01', peak_close: 15, multiple: 1.5, pct_peak: 50,
  pct_last: 20, sessions_to_peak: 100, x2_date: null, x2_sessions: null, x3_date: null, x3_sessions: null,
  x5_date: null, x5_sessions: null, sessions_on: 10, still_on: false, last_on: '2026-02-01',
  months_on: [['2026-01', 10]], chart_from: '2025-09-30', carried: false, ...o,
});
const row = (o: Record<string, unknown>) => ({
  symbol: 'X', is_etf: false, first_list: 's2', state: 'ok', state_text: null, split_check: 'none', stale: false,
  stale_asof: null, ended: false, last_bar: '2026-12-18', last_close: 12, winner: false, s2: blk({}), dm: null, ...o,
});

const MRNA = row({
  symbol: 'MRNA', winner: true, last_close: 240.76,
  s2: blk({ first_date: '2026-01-15', first_close: 39.36, peak_date: '2026-11-09', peak_close: 269.0, multiple: 6.8343,
    pct_peak: 583.4, pct_last: 511.7, sessions_to_peak: 205, x2_date: '2026-07-02', x2_sessions: 115,
    x3_date: '2026-08-19', x3_sessions: 148, x5_date: '2026-09-25', x5_sessions: 174, sessions_on: 167, still_on: true,
    last_on: '2026-12-18', chart_from: '2025-10-15' }),
  dm: blk({ first_date: '2026-08-19', first_close: 174.38, peak_date: '2026-11-09', peak_close: 269.0, multiple: 1.5426,
    pct_peak: 54.3, pct_last: 38.1, sessions_to_peak: 57, sessions_on: 86, still_on: true, chart_from: '2026-05-18' }),
});
const MU = row({
  symbol: 'MU', winner: true, first_list: 's2',
  s2: blk({ first_date: '2026-01-02', first_close: 315.42, multiple: 2.2208, x2_date: '2026-10-01', x2_sessions: 190, carried: true }),
  dm: blk({ first_date: '2026-01-02', first_close: 315.42, multiple: 2.2208, x2_date: '2026-10-01', x2_sessions: 190, carried: true }),
});
const CFLT = row({ symbol: 'CFLT', ended: true, last_bar: '2026-03-16', state_text: 'Last traded 2026-03-16.' });
const EA = row({ symbol: 'EA', ended: true, last_bar: '2026-08-04', state_text: 'Last traded 2026-08-04.' });
const SPLT = row({
  symbol: 'SPLT', state: 'split_unadjusted', state_text: 'Bars not adjusted for the 1-for-10 split on 2026-05-01 — multiple withheld.',
  s2: blk({ first_date: '2026-03-02', first_close: null, peak_date: null, peak_close: null, multiple: null, pct_peak: null, pct_last: null,
    sessions_to_peak: null, x2_date: '2026-05-01', x2_sessions: 40 }),
});
const NOBR = row({
  symbol: 'NOBR', state: 'no_bars', state_text: 'No daily bars at the rebuild — not measured.',
  s2: blk({ first_date: '2026-04-01', first_close: null, peak_date: null, peak_close: null, multiple: null, pct_peak: null,
    pct_last: null, sessions_to_peak: null }),
  dm: blk({ first_date: '2026-05-01', first_close: null, peak_date: null, peak_close: null, multiple: null }),
});
const EDGE2 = row({ symbol: 'TWO', s2: blk({ multiple: 2.0, x2_sessions: 50, x2_date: '2026-03-15' }) });
const EDGE199 = row({ symbol: 'NEAR', s2: blk({ multiple: 1.99 }) });

const PAYLOAD = {
  state: 'ok', year: 2026, prev_year: 2025, v: 1, title: '🏆 Big winners — Stage 2 & Dual Momentum, 2026',
  asof: '2026-12-18', first_session: '2026-01-02', carry_session: '2025-12-31', sessions: 243,
  built_at: 1797000000, built_at_et: 'Fri 12-18 21:46 ET', recorded_from: null,
  asof_line: 'Closed daily bars through Fri 2026-12-18 · 243 sessions from 2026-01-02 · rebuilt Fri 12-18 21:46 ET',
  hindsight_line: 'Hindsight record, not a signal.',
  chips: [{ key: 'x2', min: 2.0, label: '≥ 2×' }, { key: 'x3', min: 3.0, label: '≥ 3×' }, { key: 'x5', min: 5.0, label: '≥ 5×' },
    { key: 'all', min: null, label: 'All members' }],
  lists: [{ key: 'any', label: 'Either list' }, { key: 's2', label: 'Stage 2' }, { key: 'dm', label: 'Dual Momentum' }],
  sorts: [{ key: 'multiple', label: 'Biggest multiple' }, { key: 'first', label: 'First listed' }, { key: 'double', label: 'Fastest to double' }],
  base: { any: { members: 1575, measured: 1575, x2: 134, x3: 35, x5: 8, cmp: { x2_pct: 5.9, x3_pct: 1.2, x5_pct: 0.3 },
    by_month: [{ month: '2026-01', members: 724, x2: 108, x3: 30, x2_pct: 14.9, cmp_x2_pct: 8.8 }], line: 'L' } },
  labels: { first: 'First listed in 2026', carried: 'On the list at the start of 2026' },
  mark_labels: { s2: 'S2', dm: 'DM', carried_s2: 'S2 from 2025', carried_dm: 'DM from 2025', x2: '2×', x3: '3×', peak: 'Peak' },
  notes: ['n1', 'n2'], counts: { members: 1575, winners: 134, rows: 9 }, rows_scope: 'all',
  rows: [MRNA, MU, CFLT, EA, SPLT, NOBR, EDGE2, EDGE199], years: [2026], chart_live_from: '2026-06-22',
};
const P = parseBigWinners(PAYLOAD)!;
const R = (s: string): BwRow => P.rows.find((r) => r.symbol === s)!;
const ML = P.mark_labels;

describe('bigWinners — constants', () => {
  it('route, API path and link label', () => {
    expect(BW_ROUTE).toBe('/big-winners');
    expect(BW_PATH).toBe('/sepa/big-winners');
    expect(BW_LINK_LABEL).toBe('🏆 Big winners');
    expect(BW_PATH.startsWith('/sepa/')).toBe(true);
    expect(BW_ROUTE.startsWith('/sepa/')).toBe(false);   // /sepa/<x> is a ticker page elsewhere
  });
});

describe('parseBigWinners', () => {
  it('the fixture parses with every row and the served words', () => {
    expect(P).not.toBeNull();
    expect(P.rows.map((r) => r.symbol)).toEqual(['MRNA', 'MU', 'CFLT', 'EA', 'SPLT', 'NOBR', 'TWO', 'NEAR']);
    expect(R('MRNA').s2!.multiple).toBeCloseTo(6.8343);
    expect(R('MRNA').s2!.months_on).toEqual([['2026-01', 10]]);
    expect(R('MU').s2!.carried).toBe(true);
    expect(P.chart_live_from).toBe('2026-06-22');
    expect(P.base.any!.cmp!.x2_pct).toBe(5.9);
    expect(P.chips[3].min).toBeNull();
  });
  it('NEGATIVE: a wrong shape is null, never a throw', () => {
    for (const bad of [null, undefined, [], 'x', 3, {}, { state: 'ok' }, { state: 'none', rows: [] }, { state: 'ok', rows: 'x' }]) {
      expect(() => parseBigWinners(bad)).not.toThrow();
      expect(parseBigWinners(bad)).toBeNull();
    }
  });
  it('NEGATIVE: a string or non-finite multiple is a null field, the row is kept', () => {
    const p = parseBigWinners({ ...PAYLOAD, rows: [row({ symbol: 'S', s2: blk({ multiple: '6.8', pct_last: Infinity, first_close: NaN }) })] })!;
    expect(p.rows).toHaveLength(1);
    expect(p.rows[0].s2!.multiple).toBeNull();
    expect(p.rows[0].s2!.pct_last).toBeNull();
    expect(p.rows[0].s2!.first_close).toBeNull();
  });
  it('NEGATIVE: a row with no symbol or no block is dropped', () => {
    const p = parseBigWinners({ ...PAYLOAD, rows: [row({ symbol: null }), row({ symbol: 'Z', s2: null, dm: null }), 7, null] })!;
    expect(p.rows).toEqual([]);
  });
  it('no chart_live_from, no cmp, no by_month still parses (null / empty)', () => {
    const { chart_live_from: _c, ...rest } = PAYLOAD;
    const p = parseBigWinners({ ...rest, base: { any: { members: 3, x2: 1, line: 'x' } } })!;
    expect(p).not.toBeNull();
    expect(p.chart_live_from).toBeNull();
    expect(p.base.any!.cmp).toBeNull();
    expect(p.base.any!.by_month).toEqual([]);
    expect(p.base.s2).toBeUndefined();
  });
});

describe('bwBlock / bwFilter', () => {
  it("'any' is the first list's block", () => {
    expect(bwBlock(R('MRNA'), 'any')).toBe(R('MRNA').s2);
    expect(bwBlock(R('MRNA'), 'dm')).toBe(R('MRNA').dm);
    expect(bwBlock(R('CFLT'), 'dm')).toBeNull();
  });
  it('x2 keeps 2.0 and drops 1.99', () => {
    const s = bwFilter(P.rows, 'any', 2).map((r) => r.symbol);
    expect(s).toContain('TWO');
    expect(s).not.toContain('NEAR');
    expect(s).toEqual(expect.arrayContaining(['MRNA', 'MU']));
  });
  it('NEGATIVE: split_unadjusted is never in a multiple chip and IS in all', () => {
    for (const m of [2, 3, 5]) expect(bwFilter(P.rows, 'any', m).map((r) => r.symbol)).not.toContain('SPLT');
    expect(bwFilter(P.rows, 'any', null).map((r) => r.symbol)).toContain('SPLT');
    expect(bwFilter(P.rows, 'any', null).map((r) => r.symbol)).toContain('NOBR');
  });
  it('NEGATIVE: under dm MRNA (x1.54) is not in x2; a row with no dm block is absent from dm', () => {
    expect(bwFilter(P.rows, 'dm', 2).map((r) => r.symbol)).not.toContain('MRNA');
    expect(bwFilter(P.rows, 'dm', null).map((r) => r.symbol)).toContain('MRNA');
    expect(bwFilter(P.rows, 'dm', null).map((r) => r.symbol)).not.toContain('CFLT');
    expect(bwFilter(P.rows, 's2', 5).map((r) => r.symbol)).toEqual(['MRNA']);
  });
});

describe('bwSort', () => {
  const syms = (rs: BwRow[]) => rs.map((r) => r.symbol);
  it('multiple: biggest first, nulls last', () => {
    const s = syms(bwSort(P.rows, 'any', 'multiple'));
    expect(s.slice(0, 3)).toEqual(['MRNA', 'MU', 'TWO']);
    expect(s.slice(3, 6)).toEqual(['NEAR', 'CFLT', 'EA']);   // ties on multiple → first_date → symbol
    expect(s.slice(-2)).toEqual(['SPLT', 'NOBR']);           // null multiples last, then by first_date
  });
  it('first: earliest listed first, ties by −multiple then symbol', () => {
    const s = syms(bwSort(P.rows, 'any', 'first'));
    expect(s[0]).toBe('MU');               // 01-02, ×2.22 beats the other 01-02 rows
    expect(s.indexOf('MRNA')).toBeGreaterThan(s.indexOf('EA'));
  });
  it('double: never-doubled rows go after every doubled one', () => {
    const s = syms(bwSort(P.rows, 'any', 'double'));
    const doubled = P.rows.filter((r) => bwBlock(r, 'any')!.x2_sessions !== null).map((r) => r.symbol);
    const firstNever = s.findIndex((x) => !doubled.includes(x));
    expect(s.slice(0, doubled.length).sort()).toEqual([...doubled].sort());
    expect(firstNever).toBe(doubled.length);
    expect(s[0]).toBe('SPLT');   // 40 sessions (a withheld row keeps its served sessions)
  });
  it('stable: equal keys keep input order; input not mutated; rows with no block last', () => {
    const a = row({ symbol: 'A', s2: blk({ multiple: 2 }) });
    const b = row({ symbol: 'A', s2: blk({ multiple: 2 }), last_close: 99 });
    const p = parseBigWinners({ ...PAYLOAD, rows: [a, b] })!;
    const out = bwSort(p.rows, 'any', 'multiple');
    expect(out[0]).toBe(p.rows[0]);
    expect(out[1]).toBe(p.rows[1]);
    const before = syms(P.rows);
    bwSort(P.rows, 'dm', 'multiple');
    expect(syms(P.rows)).toEqual(before);
    const dmSorted = syms(bwSort(P.rows, 'dm', 'multiple'));
    expect(dmSorted.slice(0, 2)).toEqual(['MU', 'MRNA']);
    expect(dmSorted.indexOf('CFLT')).toBeGreaterThan(dmSorted.indexOf('NOBR'));
  });
});

describe('bwMarks', () => {
  it('MRNA under any: S2 01-15, 2× 07-02, 3× and DM on 08-19, Peak 11-09', () => {
    const m = bwMarks(R('MRNA'), 'any', ML);
    expect(m).toEqual([
      { date: '2026-01-15', text: 'S2', tone: 's2' },
      { date: '2026-07-02', text: '2×', tone: 'level' },
      { date: '2026-08-19', text: '3×', tone: 'level' },
      { date: '2026-11-09', text: 'Peak ×6.83', tone: 'peak' },
      { date: '2026-08-19', text: 'DM', tone: 'dm' },
    ]);
    expect(m.filter((x) => x.date === '2026-08-19')).toHaveLength(2);
  });
  it('[C4] MU carried: tone carry with the served texts, never s2 / dm', () => {
    const m = bwMarks(R('MU'), 'any', ML);
    const firsts = m.filter((x) => x.date === '2026-01-02');
    expect(firsts).toEqual([
      { date: '2026-01-02', text: 'S2 from 2025', tone: 'carry' },
      { date: '2026-01-02', text: 'DM from 2025', tone: 'carry' },
    ]);
    expect(m.some((x) => x.tone === 's2' || x.tone === 'dm')).toBe(false);
  });
  it('under dm the DM listing leads and the S2 listing follows', () => {
    const m = bwMarks(R('MRNA'), 'dm', ML);
    expect(m[0]).toEqual({ date: '2026-08-19', text: 'DM', tone: 'dm' });
    expect(m[m.length - 1]).toEqual({ date: '2026-01-15', text: 'S2', tone: 's2' });
  });
  it('NEGATIVE: a no_bars / split_unadjusted row gets the listing marks only', () => {
    expect(bwMarks(R('NOBR'), 'any', ML)).toEqual([
      { date: '2026-04-01', text: 'S2', tone: 's2' }, { date: '2026-05-01', text: 'DM', tone: 'dm' }]);
    expect(bwMarks(R('SPLT'), 'any', ML)).toEqual([{ date: '2026-03-02', text: 'S2', tone: 's2' }]);
  });
});

describe('bwChartable [C9]', () => {
  it('CFLT (ended 03-16, window from 06-22) → false; EA (ended 08-04) → true; a live name → true', () => {
    expect(bwChartable(R('CFLT'), '2026-06-22')).toBe(false);
    expect(bwChartable(R('EA'), '2026-06-22')).toBe(true);
    expect(bwChartable(R('MRNA'), '2026-06-22')).toBe(true);
  });
  it('NEGATIVE: liveFrom null → true for all', () => {
    for (const r of P.rows) expect(bwChartable(r, null)).toBe(true);
  });
});

describe('formatters', () => {
  it('bwX', () => {
    expect(bwX(6.8343)).toBe('×6.83');
    expect(bwX(2)).toBe('×2.00');
    expect(bwX(null)).toBe('—');
    expect(bwX(NaN)).toBe('—');
  });
  it('bwPct incl. negatives', () => {
    expect(bwPct(583.4)).toBe('+583%');
    expect(bwPct(511.7)).toBe('+512%');
    expect(bwPct(-87.2)).toBe('−87%');
    expect(bwPct(0)).toBe('0%');
    expect(bwPct(-0.3)).toBe('0%');
    expect(bwPct(null)).toBe('—');
    expect(bwPct(Infinity)).toBe('—');
  });
  it('bwMd', () => {
    expect(bwMd('2026-01-15')).toBe('01-15');
    expect(bwMd(null)).toBe('—');
    expect(bwMd('01-15')).toBe('—');
    expect(bwMd('')).toBe('—');
  });
});
