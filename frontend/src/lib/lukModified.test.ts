/* LUK-MODIFIED, the pure half (2026-12-31). Every symbol, price and date is invented. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import FX from '../components/__fixtures__/luk_modified_2026_12_31.json';
import {
  dollars, fixed, isLkmChart, lkmArmVariant, LKM_SORTS, LkmChartQueue, lkmBarRead, lkmCasesInOrder, lkmEpisodeMarks, lkmFilter, lkmIntradayWindow,
  lkmMarkers, lkmSort, lkmStoredWords, lkmTile, price, readLkmLayout, readLkmMarks, saveLkmLayout, saveLkmMarks, sideWord, signed, yesNo, type LkmCase, type LkmChart, type LkmRow,
} from './lukModified';
import { curveLabels, lineLabels, type CmCurve } from './chartMaps';

const ROWS = FX.scan.rows as unknown as LkmRow[];
const CHART = FX.chart as unknown as LkmChart;
const STUDY = FX.study_chart as unknown as LkmChart;
const syms = (r: LkmRow[]) => r.map((x) => x.symbol).join();
function memStore(): Storage {
  const m = new Map<string, string>();
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, v); }, removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(), key: () => null, length: 0 } as Storage;
}
afterEach(() => vi.unstubAllGlobals());

describe('the fixture follows the contract', () => {
  it('row, context and slope keys', () => {
    for (const r of ROWS) {
      expect(Object.keys(r)).toEqual(['symbol', 'state', 'kind', 'fresh', 'bar_date', 'stale', 'close', 'e9', 'e21', 'e50', 'atr14', 'gap_pct',
        'gap_pct_5ago', 'gap_atr', 'gap_atr_5ago', 'dwell', 'slopes', 'merge_date', 'turn_date', 'invalidation', 'context']);
      expect(Object.keys(r.context)).toEqual(['e50_side', 'rs_qqq_21', 'vol_ratio_3_50', 'former_runner', 'avg_dollar_vol_50', 'sector']);
      expect([Object.keys(r.slopes.e9), Object.keys(r.slopes.e21), Object.keys(r.slopes.e50)]).toEqual([['1', '3', '5'], ['1', '3', '5'], ['5']]);
    }
    expect(CHART.bars).toHaveLength(252);
    for (const v of Object.values(CHART.curves)) expect(v).toHaveLength(252);
    expect(STUDY.after).toHaveLength(20);
    expect(STUDY.bars[251].t).toBe(STUDY.as_of);
    expect(STUDY.after![0].t > STUDY.as_of!).toBe(true);
  });
  it('NEGATIVE: no symbol in it is a listed one', () => {
    const all = JSON.stringify(FX).match(/"symbol": ?"([^"]+)"/g) ?? [];
    expect(all.length).toBeGreaterThan(5);
    for (const s of all) expect(s).toMatch(/"(AAA|BBB)\d"$/);
  });
});

describe('words', () => {
  it('NEGATIVE: an absent value is "unknown", never 0', () => {
    for (const f of [fixed, signed, price, dollars]) for (const v of [null, undefined, NaN]) expect(f(v)).toBe('unknown');
    expect([sideWord(null), yesNo(null), yesNo(false), yesNo(true)]).toEqual(['unknown', 'unknown', 'no', 'yes']);
  });
  it('a real zero stays a zero', () => { expect([fixed(0), signed(0)]).toEqual(['0.00', '0.00']); });
  it('numbers', () => { expect([signed(4.2, 1, '%'), signed(-0.31), dollars(61e6), dollars(2.5e9), dollars(900e3)]).toEqual(['+4.2%', '-0.31', '$61.0M', '$2.5B', '$900K']); });
});

describe('list', () => {
  it('filters by state, kind and text; nothing is hidden by default', () => {
    const none = { state: null, kind: null, find: '' } as const;
    expect(lkmFilter(ROWS, none)).toHaveLength(5);
    expect(syms(lkmFilter(ROWS, { ...none, kind: 'pass_through' }))).toBe('AAA2');
    expect(syms(lkmFilter(ROWS, { ...none, state: 'bear_conf' }))).toBe('AAA4');
    expect(syms(lkmFilter(ROWS, { ...none, find: ' aaa3 ' }))).toBe('AAA3');
  });
  it('sorts every offered way, and Reverse turns it round', () => {
    expect(syms(lkmSort(ROWS, 'state'))).toBe('AAA1,AAA2,AAA3,AAA5,AAA4');
    expect(syms(lkmSort(ROWS, 'gap_pct'))).toBe('AAA2,AAA1,AAA4,AAA3,AAA5');
    expect(syms(lkmSort(ROWS, 'slope_e9_1'))).toBe('AAA2,AAA1,AAA3,AAA5,AAA4');
    expect(syms(lkmSort(ROWS, 'symbol', true))).toBe('AAA5,AAA4,AAA3,AAA2,AAA1');
    for (const s of LKM_SORTS.flatMap((g) => g.items)) expect(lkmSort(ROWS, s.key)).toHaveLength(5);
  });
  it('NEGATIVE: an unknown value is last in both directions, and the input is not touched', () => {
    const before = syms(ROWS);
    for (const key of ['rs', 'volume', 'dollar_volume']) for (const flip of [false, true]) expect(lkmSort(ROWS, key, flip)[4].symbol).toBe('AAA5');
    expect(syms(ROWS)).toBe(before);
  });
  it('the intraday window is at most 20 and holds the name on the chart', () => {
    const many = Array.from({ length: 47 }, (_, i) => `S${i}`);
    expect(lkmIntradayWindow(many, null)).toEqual(many.slice(0, 20));
    expect(lkmIntradayWindow(many, 'S35')).toEqual(many.slice(20, 40));
    expect(lkmIntradayWindow(many, 'S46')).toHaveLength(7);
    expect(lkmIntradayWindow(many, 'GONE')).toEqual(many.slice(0, 20));
    expect(lkmIntradayWindow([], null)).toEqual([]);
  });
  it('an arm names its variant by its first word only', () => {
    expect(['S_bull_conf', 'W_bear_conf', 'N_bull_conf', 'D_bull_conf', 'ND_bull_early'].map(lkmArmVariant)).toEqual(['S', 'W', 'N', 'D', 'ND']);
  });
  it('NEGATIVE: an arm of no variant names none', () => {
    for (const a of ['PT_bull_conf', 'R_bull', 'x921', 'SX_bull', '', 'nd_bull_conf']) expect(lkmArmVariant(a)).toBeNull();
  });
  it('study cases: failures first', () => {
    expect(lkmCasesInOrder([...(FX.study.cases as LkmCase[])].reverse()).map((c) => c.bucket)).toEqual(['worst', 'worst', 'best', 'best', 'random', 'random']);
  });
  it('inside a bucket the cases that can be drawn come first, the rest in their own order', () => {
    expect(lkmCasesInOrder(FX.study.cases as LkmCase[]).map((c) => c.symbol)).toEqual(['BBB1', 'BBB2', 'BBB3', 'BBB4', 'BBB6', 'BBB5']);
    const c = (symbol: string, stored: boolean | null) => ({ ...FX.study.cases[0], symbol, stored }) as LkmCase;
    expect(lkmCasesInOrder([c('a', false), c('b', true), c('c', false), c('d', true)]).map((x) => x.symbol).join('')).toBe('bdac');
    expect(lkmCasesInOrder([c('a', null), c('b', null)]).map((x) => x.symbol).join('')).toBe('ab');
  });
  it('how many can be drawn; NEGATIVE: not known is never a count', () => {
    const all = FX.study.cases as LkmCase[];
    expect(lkmStoredWords(all)).toBe('5 of 6 can be drawn; older ones have no stored bars');
    expect(lkmStoredWords(all.filter((c) => c.stored))).toBe('5 of 5 can be drawn');
    for (const stored of [null, undefined]) expect(lkmStoredWords(all.map((c) => ({ ...c, stored }) as LkmCase))).toBe('How many of 6 can be drawn is unknown: stored bars could not be read.');
  });
});

describe('chart tile', () => {
  it('three EMA lines, the invalidation line, and the last 80 bars on zoom', () => {
    const t = lkmTile(CHART, { line: { price: 47.1, label: 'INVALIDATION' } });
    expect(t.bars).toHaveLength(252);
    expect(t.curves!.map((c) => c.tone)).toEqual(['ema9', 'ema21', 'ema50']);
    expect(t.lines).toEqual([{ price: 47.1, label: 'INVALIDATION 47.10', tone: 'stop' }]);
    const z = lkmTile(CHART, { zoom: true });
    expect(z.bars).toEqual(CHART.bars.slice(-80));
    expect(z.curves![0].values).toEqual(CHART.curves.ema9.slice(-80));
  });
  it('NEGATIVE: no level, no line; a curve of the wrong length is left out; later bars are never added by themselves', () => {
    expect(lkmTile(CHART, { line: { price: null, label: 'X' } }).lines).toEqual([]);
    expect(lkmTile({ ...CHART, curves: { ...CHART.curves, ema21: [1, 2] } }).curves!.map((c) => c.tone)).toEqual(['ema9', 'ema50']);
    expect(lkmTile(STUDY).bars).toHaveLength(252);
  });
  it('the later bars follow the signal bar, and the served EMA lines go on through them', () => {
    const t = lkmTile(STUDY, { after: STUDY.after, curvesAfter: STUDY.curves_after });
    expect(t.bars).toHaveLength(272);
    for (const c of t.curves!) expect(c.values).toEqual([...STUDY.curves[c.tone as 'ema9'], ...STUDY.curves_after![c.tone as 'ema9']]);
    expect(lkmTile(STUDY, { after: STUDY.after, curvesAfter: STUDY.curves_after, zoom: true }).curves![0].values).toHaveLength(100);
  });
  it('NEGATIVE: lines after the signal never come without their bars, and a line of another length is not drawn there', () => {
    expect(lkmTile(STUDY, { curvesAfter: STUDY.curves_after }).curves![0].values).toHaveLength(252);
    const t = lkmTile(STUDY, { after: STUDY.after, curvesAfter: { ...STUDY.curves_after!, ema9: [1] } });
    expect(t.curves![0].values.slice(252).every((v) => v === null)).toBe(true);
    expect(t.curves![1].values[271]).toBe(STUDY.curves_after!.ema21[19]);
  });
  it('NEGATIVE: with no served lines there is none on the later bars', () => {
    const t = lkmTile(STUDY, { after: STUDY.after });
    for (const c of t.curves!) { expect(c.values).toHaveLength(272); expect(c.values.slice(252).every((v) => v === null)).toBe(true); }
  });
  const EP = { merge_date: '2037-12-15', turn_date: '2037-12-21' };
  const drawn = (o: object) => lkmTile(CHART, o).markers.map((m) => [m.date, m.label, m.faint ?? false]);
  it('only the marks of the episode the row is in, with their words; All marks adds the earlier ones, thin and wordless', () => {
    expect(drawn({ episode: EP })).toEqual([['2037-12-15', '', false], ['2037-12-21', 'Merge · Bull turn', false]]);
    expect(drawn({ episode: EP, allMarks: true })).toEqual([['2037-06-22', '', true], ['2037-06-26', '', true], ['2037-07-20', '', true],
      ['2037-12-15', '', false], ['2037-12-21', 'Merge · Bull turn', false]]);
  });
  it('a small chart has the episode marks only, without words, whatever All marks says', () => {
    expect(drawn({ episode: EP, mini: true, allMarks: true })).toEqual([['2037-12-15', '', false], ['2037-12-21', '', false]]);
  });
  it('a study case: the signal has its word, the rest follow All marks', () => {
    const extraMarkers = [{ date: STUDY.as_of!, word: 'Signal' }];
    expect(lkmTile(STUDY, { extraMarkers }).markers.map((m) => m.label)).toEqual(['Signal']);
    const all = lkmTile(STUDY, { extraMarkers, allMarks: true }).markers;
    expect([all.length, all.filter((m) => m.faint && !m.label).length]).toEqual([6, 5]);
  });
  it('zoomed in, an earlier mark outside the bars is not drawn', () => { expect(drawn({ episode: EP, allMarks: true, zoom: true })).toHaveLength(2); });
  it('the newest invalidation after both dates belongs to the episode; NEGATIVE: one on or before the turn does not', () => {
    const m = (date: string, kind: string) => ({ date, kind }) as LkmChart['markers'][number];
    const all = [m('2037-01-04', 'merge'), m('2037-02-02', 'merge'), m('2037-02-03', 'invalidated'), m('2037-02-03', 'turn_bear'), m('2037-02-05', 'invalidated'), m('2037-02-09', 'invalidated')];
    const of = (merge_date: string | null, turn_date: string | null, n = all.length) => lkmEpisodeMarks(all.slice(0, n), { merge_date, turn_date }).map((x) => `${x.date.slice(5)} ${x.kind}`);
    expect(of('2037-02-02', '2037-02-03')).toEqual(['02-02 merge', '02-03 turn_bear', '02-09 invalidated']);
    expect(of('2037-02-02', '2037-02-03', 4)).toEqual(['02-02 merge', '02-03 turn_bear']);
    expect(of('2037-02-02', null, 3)).toEqual(['02-02 merge', '02-03 invalidated']);
    expect([of(null, null), lkmEpisodeMarks(all, null)]).toEqual([[], []]);
  });
  const near = (...v: number[]): CmCurve[] => (['ema9', 'ema21', 'ema50'] as const).map((tone, i) => ({ tone, label: `${[9, 21, 50][i]} EMA`, values: [v[i]] }));
  const LINE = { price: 50.01, label: 'INVALIDATION 50.01', tone: 'stop' as const };
  it('the three EMA labels are all there when the lines touch, a gap apart and in price order', () => {
    for (const v of [[50, 50.01, 50.02], [50.02, 50, 50.01], [50, 50, 50]]) {
      const kept = lineLabels([...curveLabels(near(...v).map((c) => ({ ...c, keepLabel: true as const }))), LINE], { lo: 40, hi: 60 }, 240);
      expect(kept).toHaveLength(4);
      kept.slice(1).forEach((l, i) => { expect(l.y - kept[i].y).toBeGreaterThanOrEqual(11.5); expect(l.y0!).toBeGreaterThanOrEqual(kept[i].y0!); });
    }
    expect(lkmTile(CHART).curves!.map((c) => [c.keepLabel, c.noLabel])).toEqual(Array(3).fill([true, undefined]));
    expect(lkmTile(CHART, { mini: true }).curves!.map((c) => [c.keepLabel, c.noLabel])).toEqual(Array(3).fill([undefined, true]));
  });
  it('NEGATIVE: without keepLabel the labels of every other chart are laid out as before', () => {
    const lines = curveLabels(near(50, 50.01, 50.02));
    expect(lines.every((l) => !('keep' in l))).toBe(true);
    expect(lineLabels([...lines, LINE], { lo: 40, hi: 60 }, 240).length).toBeLessThan(4);
  });
  it('date lines that sit together share one word list; every date keeps its line', () => {
    const bars = CHART.bars;
    const m = lkmMarkers(bars, [{ date: bars[246].t, word: 'Merge' }, { date: bars[250].t, word: 'Bull turn' }, { date: bars[100].t, word: 'Merge' }]);
    expect(m).toHaveLength(3);
    expect(m.filter((x) => x.label).map((x) => [x.date, x.label])).toEqual(expect.arrayContaining([[bars[250].t, 'Merge · Bull turn'], [bars[100].t, 'Merge']]));
    expect(m.every((x) => x.kind === 'ma_cross')).toBe(true);
  });
  it('NEGATIVE: a date outside the drawn bars draws nothing', () => { expect(lkmMarkers(CHART.bars, [{ date: '1999-01-04', word: 'Merge' }])).toEqual([]); });
  it('reads one bar; the last one when nothing is pointed at', () => {
    const t = lkmTile(CHART);
    const r = lkmBarRead(t, 100)!;
    expect(r.bar).toBe(t.bars[100]);
    expect(r.gap).toBeCloseTo((100 * Math.abs(r.e9! - r.e21!)) / r.bar.c, 10);
    expect(lkmBarRead(t, null)!.bar.t).toBe(CHART.as_of);
    expect(lkmBarRead(t, 3)!.gap).toBeNull();          // the 21 EMA has not started
    expect(lkmBarRead(t, 9999)).toBeNull();
  });
  it('tells a chart from a refusal', () => { expect([isLkmChart(CHART), isLkmChart(FX.study_chart_unavailable), isLkmChart(null), isLkmChart({ bars: [] })]).toEqual([true, false, false, false]); });
});

describe('chart queue', () => {
  const gate = () => { let go!: (v: string) => void; let fail!: (e: Error) => void; const p = new Promise<string>((a, b) => { go = a; fail = b; }); return { p, go, fail }; };
  const settle = async () => { for (let i = 0; i < 5; i += 1) await Promise.resolve(); };
  it('at most four at once, in order; each key once; remembered', async () => {
    const q = new LkmChartQueue<string>();
    const g = Array.from({ length: 6 }, gate);
    const run = g.map((x) => vi.fn(() => x.p));
    const all = g.map((_, i) => q.load(`live|r|${i}`, run[i]));
    q.load('live|r|0', run[0]);
    expect(run.map((r) => r.mock.calls.length)).toEqual([1, 1, 1, 1, 0, 0]);
    g[0].go('a'); await settle();
    expect(run[4]).toHaveBeenCalledTimes(1);
    expect(run[5]).not.toHaveBeenCalled();
    g.forEach((x) => x.go('z')); await Promise.all(all);
    await q.load('live|r|0', run[0]);
    expect(run[0]).toHaveBeenCalledTimes(1);
    expect(q.peek('live|r|0')).toBe('a');
  });
  it('NEGATIVE: a dropped turn is never asked; a failure is not remembered; another run forgets', async () => {
    const q = new LkmChartQueue<string>(1);
    const first = gate();
    const a = q.load('live|r|a', () => first.p);
    const late = vi.fn(async () => 'b');
    void q.load('live|r|b', late);
    q.drop('live|r|b');
    first.fail(new Error('no')); await expect(a).rejects.toThrow('no'); await settle();
    expect(late).not.toHaveBeenCalled();
    await expect(q.load('live|r|a', async () => 'again')).resolves.toBe('again');
    await q.load('study|x', async () => 's');
    q.keep('live|r2|');
    expect([q.peek('live|r|a'), q.peek('study|x')]).toEqual([undefined, 's']);
  });
});

describe('the saved All marks choice', () => {
  it('is off at first and round-trips; junk or a blocked store reads as off', () => {
    vi.stubGlobal('localStorage', memStore());
    expect(readLkmMarks()).toBe(false);
    saveLkmMarks(true); expect([readLkmMarks(), window.localStorage.getItem('lkm.marks')]).toEqual([true, 'on']);
    saveLkmMarks(false); expect(readLkmMarks()).toBe(false);
    window.localStorage.setItem('lkm.marks', 'junk'); expect(readLkmMarks()).toBe(false);
    vi.stubGlobal('localStorage', { getItem() { throw new Error('blocked'); }, setItem() { throw new Error('blocked'); } });
    expect(() => saveLkmMarks(true)).not.toThrow();
    expect(readLkmMarks()).toBe(false);
  });
});

describe('the saved layout', () => {
  it('round-trips; junk or a blocked store reads as Book', () => {
    vi.stubGlobal('localStorage', memStore());
    saveLkmLayout('grid'); expect(readLkmLayout()).toBe('grid');
    window.localStorage.setItem('lkm.layout', 'junk'); expect(readLkmLayout()).toBe('book');
    vi.stubGlobal('localStorage', { getItem() { throw new Error('blocked'); }, setItem() { throw new Error('blocked'); } });
    expect(() => saveLkmLayout('grid')).not.toThrow();
    expect(readLkmLayout()).toBe('book');
  });
});
