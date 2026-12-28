/* 🔭 Analyst Targets tab (2026-12-27, spec §4 WP-4) — lib/analystTargetsTab.ts: shape guards and print helpers.
 * NEGATIVES throughout: malformed blocks, null / NaN / string numbers, a missing count is never 0, a failed action read is
 * never "none on file", and the file does no arithmetic on a served price or target. */
import { describe, expect, it } from 'vitest';
import type { CmBar } from './chartMaps';
import {
  attActionText, attAdrText, attChartLines, attChartTile, attCopyText, attCounts, attDay, attDayAge,
  attFudHref, attGrades, attInt, attIsoDay, attLegMark, attLines, attOffChart, attPageText, attPair, attPayload, attPriceParts, attQuery, attRatingCounts, attRatio,
  attRevisionText, attRow, attSalesMark, attSalesState, attScore, attSectionCount, attSplit, attTargetMove, attUsd, attWebUrl,
} from './analystTargetsTab';

const BAD = [null, undefined, NaN, Infinity, '5', true, {}, []];

describe('attPayload', () => {
  it('NEG: not this tab’s answer → null', () => {
    for (const v of [null, undefined, 'x', 3, [], {}, { status: 'warming' }, { status: 1 }]) expect(attPayload(v)).toBeNull();
  });

  it('a bare ready payload has every list empty and invents no count', () => {
    const p = attPayload({ status: 'ready' })!;
    for (const k of ['bands', 'sorts', 'ratings', 'sections', 'rows', 'quarantine', 'scale_unverified', 'sales_views',
      'failed', 'unpriced', 'lines'] as const) {
      expect(p[k]).toEqual([]);
    }
    expect(p.lookup).toBeNull();
    expect(p.fud).toBeNull();
    expect(p.sales_line).toBeNull();
    /* Follow-up spec §4: rows_max / truncated are gone; one page of one list instead. */
    expect('rows_max' in p || 'truncated' in p).toBe(false);
    expect([p.page, p.overlap, p.version, p.views, p.risk_legend]).toEqual([null, null, null, [], { facts: [], note: null }]);
    expect(p.params).toEqual({});
    expect(p.stale_build).toBe(false);
  });

  it('NEG: malformed members are dropped, malformed blocks become unknown, a missing count stays null', () => {
    const p = attPayload({
      status: 'ready', rows: [null, {}, { symbol: '' }, { symbol: 'AAA', section: 'both_dates', target: 'x', flags: [{ key: 'a' }, { key: 'b', text: 'B' }] }],
      bands: [{ key: 'below_60_80', label: 'L', listed: true, count: '4' }, { label: 'no key' }],
      params: { band: 'below_60_80', symbol: null, dir: 4 }, lookup: { symbol: 'ZZZ' }, failed: [{ text: 'no symbol' }, { symbol: 'F' }],
    })!;
    expect(p.rows.map((r) => r.symbol)).toEqual(['AAA']);
    expect(p.rows[0].target).toEqual({});
    expect(p.rows[0].flags).toEqual([{ key: 'b', text: 'B' }]);
    expect(p.bands).toHaveLength(1);
    expect(p.bands[0].count).toBeNull();
    expect(p.params).toEqual({ band: 'below_60_80' });
    expect(p.lookup).toBeNull();
    expect(p.failed).toEqual([{ symbol: 'F', text: null }]);
  });

  it('the renamed and new fields: both held-out lists with the firm, section and rating counts, sales views, fud', () => {
    const h = { symbol: 'H', reason: 'r', text: 't', mean: 5, fetched_day: '2026-12-20', latest_single_firm_day: '2026-11-02', latest_single_firm: 'Needham' };
    const p = attPayload({
      status: 'ready', params: { sales: 'pass' }, quarantine: [h], scale_unverified: [{ ...h, symbol: 'S' }, { text: 'no symbol' }], scale_unverified_more: 2,
      sections: [{ key: 'both_dates', label: 'L', short: 'S', count: 1, before_sales: 3, hidden: [{ key: 'fail', label: 'Fail', count: 2 }, 'x'] }],
      ratings: [{ key: 'all', count: 4, split_unverified: 7 }], sales_views: [{ key: 'pass', label: 'Pass', count: 0, split_unverified: 1 }],
      sales_line: 'line', fud: { state: 'ok', text: 'head' }, rows: [{ symbol: 'A', sales: 'x', fud: 'x' }, { symbol: 'B', sales: { state: 'pass' }, fud: { state: 'named' } }],
    })!;
    expect(p.params).toEqual({ sales: 'pass' });
    expect([p.quarantine[0].latest_single_firm_day, p.quarantine[0].latest_single_firm]).toEqual(['2026-11-02', 'Needham']);
    expect([p.scale_unverified.map((x) => x.symbol), p.scale_unverified_more]).toEqual([['S'], 2]);
    expect(p.sections[0]).toMatchObject({ short: 'S', count: 1, before_sales: 3, hidden: [{ key: 'fail', label: 'Fail', count: 2 }] });
    expect(p.ratings[0].split_unverified).toBe(7);
    expect(p.sales_views).toEqual([{ key: 'pass', label: 'Pass', count: 0, split_unverified: 1 }]);
    expect([p.sales_line, p.fud?.text]).toEqual(['line', 'head']);
    expect(p.rows[0].sales).toEqual({});
    expect('fud' in p.rows[0]).toBe(false);
    expect(p.rows[1].fud).toEqual({ state: 'named' });
  });

  it('NEG: an old-named action day is not copied over', () => {
    const p = attPayload({ status: 'ready', quarantine: [{ symbol: 'H', ['latest_action' + '_day']: '2026-11-02' }] })!;
    expect(p.quarantine[0].latest_single_firm_day).toBeNull();
  });

  it('the follow-up keys (§4): views, page, version, legend, overlap head, a row’s risk and legs', () => {
    const p = attPayload({
      status: 'ready', version: '1.0', params: { view: 'overlap', section: 'met', ov_adr: '8', page: '3', odd: 'x' },
      views: [{ key: 'targets', label: 'By discount' }, { key: 'overlap', label: 'O', met: 1, unknown: 124 }],
      page: { section: 'met', number: 1, size: 25, total: 1, pages: 1, from: 1, to: 1 },
      risk_legend: { facts: [{ key: 'debt', label: 'Debt', source: 's', read: 'r' }, 'x'], note: 'n' },
      overlap: { honesty: 'h', limits: [{ key: 'adr', param: 'ov_adr', label: 'ADR', value: 8, default: 6, text: 't' }, { key: 'no_param' }],
        target_field: 'mean', ignored: ['cap', 4], counts: {}, line: 'l' },
      rows: [{ symbol: 'A', price: null, target: null, math: null, basis: null, band: null, section: null, risk: { line: 'x' }, overlap: { group: 'met' } }, { symbol: 'B', risk: 'x', overlap: 'x' }],
    })!;
    expect(p.params).toEqual({ view: 'overlap', section: 'met', ov_adr: '8' });
    expect(p.views[1]).toEqual({ key: 'overlap', label: 'O', met: 1, unknown: 124 });
    expect(p.views[0].met).toBeNull();
    expect(p.page).toEqual({ section: 'met', number: 1, size: 25, total: 1, pages: 1, from: 1, to: 1 });
    expect(p.risk_legend).toEqual({ facts: [{ key: 'debt', label: 'Debt', source: 's', read: 'r' }], note: 'n' });
    expect(p.overlap!.limits.map((l) => l.key)).toEqual(['adr']);
    expect([p.overlap!.ignored, p.overlap!.line, p.version]).toEqual([['cap'], 'l', '1.0']);
    expect([p.rows[0].risk.line, p.rows[0].overlap?.group, p.rows[0].price]).toEqual(['x', 'met', {}]);
    expect([p.rows[1].risk, 'overlap' in p.rows[1]]).toEqual([{}, false]);
  });

  it('NEG: a page that does not say which of how many is no page', () => {
    for (const v of [null, {}, { number: 1 }, { number: '1', pages: 4 }, []]) expect(attPayload({ status: 'ready', page: v })!.page).toBeNull();
  });

  it('keeps the served row order', () => {
    const p = attPayload({ status: 'ready', rows: [{ symbol: 'ZZ' }, { symbol: 'AA' }, { symbol: 'MM' }] })!;
    expect(p.rows.map((r) => r.symbol)).toEqual(['ZZ', 'AA', 'MM']);
  });
});

it('attLines: honesty, rules, data, sources, gaps in that order; non-strings skipped', () => {
  expect(attLines({ gaps: ['G'], honesty: 'H', rules: ['R1', 4, 'R2'], sources: ['S'], data: null })
    .map((l) => `${l.key}:${l.text}`)).toEqual(['honesty:H', 'rules:R1', 'rules:R2', 'sources:S', 'gaps:G']);
  expect(attLines(null)).toEqual([]);
});

it('attQuery: only parameters that carry a value; none at all for the first load', () => {
  expect(attQuery({})).toBe('');
  expect(attQuery({ band: 'at_60_80', sort: 'discount', dir: undefined, symbol: ' ' })).toBe('?band=at_60_80&sort=discount');
  expect(attQuery({ symbol: 'BRK.B' })).toBe('?symbol=BRK.B');
  expect(attQuery({ band: 'at_60_80', sales: 'fail' })).toBe('?band=at_60_80&sales=fail');
  expect(attQuery({ view: 'overlap', section: 'unknown', ov_cap: '1000', page: '2' })).toBe('?view=overlap&section=unknown&ov_cap=1000&page=2');
});

describe('print helpers', () => {
  it('prices, ratios and whole numbers', () => {
    expect([attUsd(16.6821), attUsd(1234.5), attUsd(0.5321), attUsd(1)]).toEqual(['$16.68', '$1,234.50', '$0.5321', '$1.00']);
    expect([attRatio(0.4004), attRatio(0.4), attRatio(0.307)]).toEqual(['0.4004', '0.40', '0.307']);
    for (const v of BAD) { expect(attUsd(v)).toBe('—'); expect(attRatio(v)).toBe('—'); expect(attInt(v)).toBe('—'); }
  });

  it('a price sentence that already opens with the value is not printed twice', () => {
    expect(attPriceParts({ value: 5.12, text: 'last trade 13:50 ET' })).toEqual({ value: '$5.12', note: 'last trade 13:50 ET' });
    expect(attPriceParts({ value: 5.12, text: '$5.12, close of 12-24' })).toEqual({ value: '$5.12, close of 12-24', note: null });
    expect(attPriceParts({})).toEqual({ value: '—', note: null });
  });

  it('days and ages', () => {
    expect(attDay('2026-12-25T10:00:00Z')).toBe('12-25');
    for (const v of [...BAD, '12-25', 'soon']) expect(attDay(v)).toBeNull();
    expect(attDayAge('2026-12-26', 1)).toBe('12-26 (1 day)');
    expect(attDayAge('2026-09-20', 98)).toBe('09-20 (98 days)');
    expect(attDayAge('2026-09-20', null)).toBe('09-20');
    expect(attCopyText({ fetched_day: '2026-12-25', fetched_age_days: 2 })).toBe('12-25 (2 days)');
    expect(attCopyText({})).toBe('date unknown');
  });

  it('the latest action: dated, none on file, or not read — a failed read is never "none on file"', () => {
    expect(attActionText({ latest_single_firm_day: '2026-10-05', latest_single_firm_age_days: 83, latest_single_firm: 'Needham' }, '2026-12-25'))
      .toBe('10-05 (83 days) · Needham');
    expect(attActionText({ latest_single_firm_day: '2026-12-03', latest_single_firm_age_days: 24, latest_single_firm: null }, null))
      .toBe('12-03 (24 days) · firm not named');
    expect(attActionText({}, '2026-12-25')).toBe('no dated action on file');
    expect(attActionText({ read_failed: true }, '2026-12-25')).toBe('could not be read on 12-25');
    expect(attActionText({ read_failed: true }, null)).toBe('could not be read');
  });

  it('cuts are cuts; a new target is never a raise; unknown is never 0', () => {
    expect(attRevisionText({ cuts: 2, raises: 1 })).toBe('2 cuts · 1 raise');
    expect(attRevisionText({ cuts: null, raises: null })).toBeNull();
    expect(attRevisionText({ cuts: 0, raises: 0, read_failed: true })).toBeNull();
    expect(attTargetMove('cut', 24, 18)).toBe('target cut $24.00 → $18.00');
    expect(attTargetMove('raise', 18, 24)).toBe('target raised $18.00 → $24.00');
    expect(attTargetMove('new', null, 14)).toBe('new target $14.00');
    expect(attTargetMove('none', null, null)).toBeNull();
    expect(attTargetMove('cut', 24, null)).toBeNull();
    expect(attTargetMove('odd', 24, 18)).toBeNull();
    // V1 (2026-12-27): a change that may be a split is no cut and no raise, and the server's count of them is printed apart
    expect(attTargetMove('across_split', 175, 90, '2-for-1 split on 2026-09-03')).toBe('target $175.00 → $90.00, may be the 2-for-1 split on 2026-09-03');
    expect(attTargetMove('across_split', 175, 90)).toBe('target $175.00 → $90.00, may be a split');
    expect(attTargetMove('across_split', null, 90, 'x')).toBeNull();
    expect(attTargetMove('cut', 24, 18, 'x'), 'a cut never names a split').toBe('target cut $24.00 → $18.00');
    expect(attRevisionText({ cuts: 1, raises: 0, across_split: 2 })).toBe('1 cut · 0 raises · 2 changes not counted, may be the split');
    expect(attRevisionText({ cuts: 0, raises: 0, across_split: 1 })).toBe('0 cuts · 0 raises · 1 change not counted, may be the split');
    for (const n of [0, null, undefined]) expect(attRevisionText({ cuts: 1, raises: 0, across_split: n })).toBe('1 cut · 0 raises');
    expect(attRevisionText({ cuts: null, raises: null, across_split: null, read_failed: true })).toBeNull();
  });

  it('grades, firm counts, splits and counts', () => {
    expect(attGrades({ from_grade: 'Hold', to_grade: 'Buy' })).toBe('Hold → Buy');
    expect(attGrades({ from_grade: 'Buy', to_grade: 'Buy' })).toBe('Buy');
    expect(attGrades({})).toBeNull();
    expect(attRatingCounts({ strongSell: 0, strongBuy: 8, buy: 12, hold: null })).toBe('8 strong buy · 12 buy · 0 strong sell');
    expect(attRatingCounts({})).toBeNull();
    expect(attSplit({ execution_date: '2026-11-20', split_from: 1, split_to: 8 })).toBe('1→8 on 2026-11-20') /* §3.6: with the year */;
    for (const v of [null, {}, { split_from: 1 }, 7]) expect(attSplit(v)).toBeNull();
    expect(attCounts({ docs: 1668, thin: 0, odd_key: 4, no_price: '3' }).map((c) => c.text))
      .toEqual(['1,668 names with analyst data on file', '0 thin coverage']);
    expect(attCounts({ quarantined: 1, scale_unverified: 2, price_jump_live: 1, split_ok: 3, split_unverified: 4, copy_7d: 5, copy_90d: 6,
      firm_action_90d: 7, firm_action_older: 8, firm_action_none: 9, eps_count_on_file: 10, coverage_unknown: 11, thin: null,
      sales_pass: 1, sales_fail: 2, sales_pending: 3, sales_stale: 4, sales_unknown: 0 }).map((c) => c.text)).toEqual([
      '1 held out, split on record', '2 held out, price scale unverified', '1 of those, on a live price jump', '3 no split on record in the window read',
      '4 research only, split unverified', '5 recent copies (when we read them)', '6 copies past recent, not yet old',
      '7 latest single-firm action recent', '8 latest single-firm action old', '9 no dated action', '10 with an EPS-estimate count',
      '11 target coverage unknown', '1 Bonde sales check: pass', '2 Bonde sales check: fail', '3 Bonde sales check: pending',
      '4 Bonde sales check: stale', '0 Bonde sales check: unknown']);
    expect(attCounts({ ['action' + '_90d']: 3 })).toEqual([]);
  });

  it('count pairs: no split on record + unverified; "1 of 3" behind the sales filter; no cut count any more (§3.3)', () => {
    expect([attPair(44, 55), attPair(44, null), attPair(null, null), attPair(0, 0)]).toEqual(['44 + 55 unverified', '44', '—', '0 + 0 unverified']);
    expect(attSectionCount({ count: 1, before_sales: 3 })).toBe('1 of 3');
    expect(attSectionCount({ count: 225, before_sales: 225 })).toBe('225');
    expect(attSectionCount({ count: 2, before_sales: null })).toBe('2');
    expect(attSectionCount({ count: null, before_sales: 3 })).toBe('—');
    expect(attPageText({ from: 31, to: 60, total: 108 })).toBe('31–60 of 108');
    expect(attPageText({ from: null, to: null, total: null })).toBe('—–— of —');
  });

  it('whole ISO days, and both ADR figures with their own day', () => {
    expect(attIsoDay('2026-12-20T10:00:00Z')).toBe('2026-12-20');
    for (const v of [...BAD, '12-20']) expect(attIsoDay(v)).toBeNull();
    expect(attAdrText({ adr_pct: 9.24, adr_as_of: '2026-12-20', adr_bars_pct: 8.47, adr_bars_day: '2026-12-24' }))
      .toBe('9.24% (2026-12-20) · our bars 8.47% (2026-12-24)');
    expect(attAdrText({ adr_pct: 9.24, adr_as_of: null })).toBe('9.24% (day not on file) · our bars unknown');
    expect(attAdrText({ adr_why: 'not in the latest SEPA scan', adr_bars_pct: 5, adr_bars_day: '2026-12-24' }))
      .toBe('unknown (not in the latest SEPA scan) · our bars 5.00% (2026-12-24)');
    expect(attAdrText({})).toBe('unknown · our bars unknown');
  });
});

describe('the overlap legs and the source links', () => {
  it('pass, fail and unknown on a limit; the split record is a circle or unknown', () => {
    expect(['pass', 'fail', 'unknown'].map((state) => attLegMark({ key: 'adr', state }).mark)).toEqual(['✓', '✗', '?']);
    expect(attLegMark({ key: 'basis', state: 'none_found' })).toEqual({ state: 'none_found', mark: '○', words: 'no split on record, not proven' });
    expect(attLegMark({ key: 'basis', state: 'unknown' }).mark).toBe('?');
  });

  it('NEG: the split record never reads pass or fail, a limit never reads "no split on record", junk is unknown', () => {
    for (const state of ['pass', 'fail', 'ok', '', null, 1, 'constructor'] as any[]) expect(attLegMark({ key: 'basis', state }).mark).toBe('?');
    for (const state of ['none_found', 'ok', null, true, 'constructor', '__proto__'] as any[]) expect(attLegMark({ key: 'cap', state }).mark).toBe('?');
  });

  it('NEG: only a web address is opened', () => {
    expect([attWebUrl('https://a.b/c'), attWebUrl('http://a.b')]).toEqual(['https://a.b/c', 'http://a.b']);
    for (const v of [...BAD, 'javascript:alert(1)', 'data:text/html,x', '//a.b', 'httpx', ' https://a.b']) expect(attWebUrl(v)).toBeNull();
  });
});

describe('the Bonde sales check and the news report link', () => {
  it('a score of 0 is 0/100; only a missing score is unknown', () => {
    expect([attScore(72), attScore(0)]).toEqual(['72/100', '0/100']);
    for (const v of BAD) expect(attScore(v)).toBe('unknown');
  });

  it('the served mark is printed for a pass and a fail', () => {
    expect(attSalesMark({ state: 'pass', passed: true, mark: '✓ pass' })).toBe('✓ pass');
    expect(attSalesMark({ state: 'fail', passed: false, mark: '✗ fail' })).toBe('✗ fail');
  });

  it('NEG: pending, stale, unknown, missing and contradictory blocks never print ✓ and are never a pass', () => {
    const cases: [any, string][] = [
      [{ state: 'pending', passed: null, mark: 'pending' }, 'pending'],
      [{ state: 'stale', passed: null, pillar_passed: true, mark: 'stale, was ✓ pass' }, 'stale, was pass'],
      [{ state: 'stale', passed: null, mark: 'stale, was ✗ fail' }, 'stale, was fail'],
      [{ state: 'unknown', mark: 'unknown' }, 'unknown'],
      [{}, 'unknown'], [{ mark: '✓ pass', passed: true }, 'unknown'], [{ state: 4, mark: '✓ pass' }, 'unknown'],
      [{ state: 'pending', mark: '✓ pass', passed: true }, 'pending'],
      [{ state: 'pass', mark: '✓ pass', passed: null }, 'unknown'], [{ state: 'pass', mark: '✓ pass' }, 'unknown'],
    ];
    for (const [s, want] of cases) {
      expect(attSalesMark(s), JSON.stringify(s)).toBe(want);
      expect(attSalesState(s)).not.toBe('pass');
    }
  });

  it('the link opens that one report', () => {
    expect(attFudHref('2026-12-21')).toBe('/chart-maps?tab=news&view=fud&run=2026-12-21');
    expect(attFudHref('a&b=c')).toBe('/chart-maps?tab=news&view=fud&run=a%26b%3Dc');
  });
});

describe('the chart', () => {
  const bar = (t: string, l: number, h: number): CmBar => ({ t, o: l, h, l, c: h, v: 1 });
  const bars = [bar('2026-12-22', 9, 11), bar('2026-12-23', 10, 12)];
  const row = (over: Record<string, unknown> = {}) => attRow({
    symbol: 'AAA', target: { mean: 12.5 }, math: { ratio: 0.8, midpoint: 11.25 }, basis: { state: 'ok' }, ...over,
  })!;

  it('only the mean target and the midpoint, in their two tones', () => {
    expect(attChartLines(row())).toEqual([
      { price: 12.5, label: 'Mean target', tone: 'target' }, { price: 11.25, label: 'Midpoint', tone: 'neutral' }]);
  });

  it('NEG: any basis but ok / unverified, or no math → no lines; an unverified split basis keeps them', () => {
    for (const state of ['quarantined', 'scale_unverified', null, 'odd']) expect(attChartLines(row({ basis: { state } }))).toEqual([]);
    expect(attChartLines(row({ math: null }))).toEqual([]);
    expect(attChartLines(row({ basis: { state: 'unverified' } }))).toHaveLength(2);
  });

  it('the served bands, lines and curves are emptied and the cached tile is not mutated', () => {
    const served: any = {
      symbol: 'AAA', bars, bands: [{ kind: 'demand', lo: 1, hi: 2 }], lines: [{ price: 5, label: 'BUY', tone: 'buy' }],
      curves: [{ tone: 'sma200', label: '200', values: [1, 2] }], markers: [], vol_avg: null,
    };
    const before = JSON.stringify(served);
    const t = attChartTile(served, attChartLines(row()));
    expect(t.bands).toEqual([]);
    expect(t.curves).toEqual([]);
    expect(t.lines.map((l) => l.label)).toEqual(['Mean target', 'Midpoint']);
    expect(JSON.stringify(served)).toBe(before);
  });

  it('a line outside the scale is said in words; one inside is not', () => {
    const far = attChartLines(row({ target: { mean: 40 }, math: { ratio: 0.3, midpoint: 26 } }));
    expect(attOffChart(bars, far)).toEqual(['Mean target $40.00 is above this chart', 'Midpoint $26.00 is above this chart']);
    expect(attOffChart(bars, [{ price: 1, label: 'Mean target', tone: 'target' }])).toEqual(['Mean target $1.00 is below this chart']);
    expect(attOffChart(bars, attChartLines(row()))).toEqual([]);
    expect(attOffChart([], far)).toEqual([]);
  });
});
