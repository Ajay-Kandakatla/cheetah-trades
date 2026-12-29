/* The last EMA 9 / 21 as numbers (2026-12-28, spec ema-overlay addendum 2 §3.1). Closes 1…n: the average of a straight line
 * trails it by (period − 1) / 2, so the browser's EMA 9 of 1…120 is 116 and its EMA 21 is 110. NEGATIVES: a broken close,
 * too few bars and junk from the server give no number and a reason; a date is never read in the browser's zone. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  emaAsOf, emaAsOfTail, emaAsOfText, emaMissingNotes, emaPairFromBars, emaPairFromCurves, emaPairFromServed, emaPairMissing, emaStatesWithNumbers,
} from './emaNumbers';
import { emaCurvesFromBars, emaStates } from './emaOverlay';
import type { EmaPeriod } from './emaTrio';
import type { CmCurve, CmTile } from './chartMaps';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const day = (i: number) => new Date(Date.UTC(2026, 0, 1 + i)).toISOString().slice(0, 10);
const bars = (n: number, f: (i: number) => number = (i) => i + 1) => Array.from({ length: n }, (_, i) => ({ t: day(i), o: f(i), h: f(i), l: f(i), c: f(i), v: 1 }));
const tile = (n: number, extra: Partial<CmTile> = {}): CmTile => ({
  symbol: 'AAAA', href: '', why: '', stats: [], markers: [], bands: [], lines: [], bars: bars(n), curves: [], ...extra,
}) as CmTile;
const near = (v: number) => expect.closeTo(v, 8);
const on = (...p: EmaPeriod[]) => new Set<EmaPeriod>(p);
const curve = (tone: string, values: Array<number | null>) => ({ tone, label: tone, values }) as CmCurve;
afterEach(() => vi.restoreAllMocks());

describe('from the chart\'s own closes', () => {
  it('1…120: 116 and 110, as of the last bar', () => {
    const p = emaPairFromBars('Daily', bars(120));
    expect([p.ema9!.toFixed(8), p.ema21!.toFixed(8)]).toEqual(['116.00000000', '110.00000000']);
    expect([p.frame, p.asOf, p.why]).toEqual(['Daily', 'through the 04-30 close', null]);
  });
  it('exactly 21 closes give a number, 20 do not: the 9 still shows', () => {
    expect(emaPairFromBars('Daily', bars(21))).toMatchObject({ ema9: near(17), ema21: near(11), why: null });
    expect(emaPairFromBars('Daily', bars(20))).toMatchObject({ ema9: near(16), ema21: null, why: 'needs 21 bars, this chart has 20' });
  });
  it('NEGATIVE: under 9 bars, no bars, or one broken close: no number, no as-of, a reason, no throw', () => {
    expect(emaPairFromBars('Daily', bars(8))).toEqual({ frame: 'Daily', ema9: null, ema21: null, asOf: null, why: 'needs 9 and 21 bars, this chart has 8' });
    expect(emaPairFromBars('Daily', [])).toMatchObject({ ema9: null, ema21: null, why: 'no bars on this chart' });
    for (const bad of [NaN, Infinity, null, undefined]) {
      const b = bars(60);
      (b[3] as Any).c = bad;
      expect(emaPairFromBars('Daily', b)).toMatchObject({ ema9: null, ema21: null, asOf: null, why: 'a close is missing on this chart' });
    }
  });
});

describe('the chips\' numbers', () => {
  const t = tile(120, { ema_overlay: emaCurvesFromBars(bars(120)) });
  it('off keeps the number and the state; a line that is on reads as before', () => {
    expect(emaStatesWithNumbers(t, on(9)).map((s) => [s.period, s.state, s.last])).toEqual([[9, 'drawn', near(116)], [21, 'off', near(110)], [50, 'off', near(95.5)]]);
    expect(emaStatesWithNumbers(t, on(9, 21, 50))).toEqual(emaStates(t, on(9, 21, 50)));
    expect(t.curves).toEqual([]);                                     // the served tile is not changed
  });
  it('a 9 or 21 that is off and has no value says why; NEGATIVE: never the 50, never one that is on', () => {
    const none = tile(6);
    expect(emaMissingNotes(none, on(), 'Daily', true)).toEqual([
      'Daily EMA 9: not enough history stored for this chart', 'Daily EMA 21: not enough history stored for this chart']);
    expect(emaMissingNotes(none, on(), 'Daily', false)[0]).toBe('Daily EMA 9: needs 9 bars, this chart has 6');
    expect(emaMissingNotes(none, on(9, 21), 'Daily', true)).toEqual([]);
    expect(emaMissingNotes(t, on(), 'Daily', true)).toEqual([]);
  });
});

describe('the as-of', () => {
  it('names the bar that holds the value: the last one, or an earlier one when the last is blank', () => {
    const v = Array.from({ length: 30 }, () => 5);
    expect(emaAsOf(tile(30, { curves: [curve('ema9', v), curve('ema21', v)] }))).toBe(day(29));
    expect(emaAsOf(tile(30, { curves: [curve('ema9', v)], ema_overlay: [curve('ema21', [...v.slice(0, 28), null, null])] }))).toBe(day(27));
    expect(emaAsOf(tile(30, { curves: [curve('ema50', v)] }))).toBeNull();
    expect(emaAsOf(tile(0))).toBeNull();
  });
  it('is cut from the stamp, never parsed', () => {
    const parse = vi.spyOn(Date, 'parse');
    expect(emaAsOfText('2026-12-28 19:20')).toBe('last bar 12-28 19:20 ET');
    expect(emaAsOfText('2026-12-28T19:20:00')).toBe('last bar 12-28 19:20 ET');
    expect(emaAsOfText('2026-12-28')).toBe('through the 12-28 close');
    for (const bad of [null, '', 'junk', '12/28']) expect(emaAsOfText(bad)).toBeNull();
    expect(parse).not.toHaveBeenCalled();
  });
  it('one frame: its own words; several: each stamp with its frame', () => {
    const five = { frame: '5-min', asOf: '2026-12-28 15:55' }, daily = { frame: 'Daily', asOf: '2026-12-28' };
    expect(emaAsOfTail([five])).toBe('last bar 12-28 15:55 ET');
    expect(emaAsOfTail([five, daily])).toBe('5-min 12-28 15:55 ET · Daily 12-28');
    expect(emaAsOfTail([{ frame: '1-min', asOf: null }, daily])).toBe('Daily 12-28');
    expect([emaAsOfTail([]), emaAsOfTail([{ frame: 'x', asOf: null }]), emaAsOfTail([{ frame: 'x', asOf: null }, { frame: 'y', asOf: null }])]).toEqual([undefined, undefined, undefined]);
  });
});

describe('from the drawn curves', () => {
  it('the last drawn values; a line served beside them and not drawn does not count', () => {
    const v = (x: number) => Array.from({ length: 30 }, () => x);
    expect(emaPairFromCurves('5-min', tile(30, { curves: [curve('ema9', v(4)), curve('ema21', v(5))] })))
      .toEqual({ frame: '5-min', ema9: 4, ema21: 5, asOf: 'through the 01-30 close', why: null });
    expect(emaPairFromCurves('5-min', tile(30, { curves: [curve('ema9', v(4))], ema_overlay: [curve('ema21', v(5))] })))
      .toMatchObject({ ema9: 4, ema21: null, why: 'not enough history stored for this chart' });
    const broken = tile(30, { curves: [curve('ema9', v(4)), curve('ema21', v(5))] });
    (broken.bars[2] as Any).c = null;
    expect(emaPairFromCurves('5-min', broken)).toMatchObject({ ema9: null, ema21: null, why: 'a close is missing on this chart' });
  });
});

describe('from the server', () => {
  const W = { frame: 'Weekly', unit: 'week', ema9: 66.96, ema21: 63.04, n: 103, as_of: '2026-12-24', why: null };
  it('weekly and monthly name the completed periods, daily its close', () => {
    expect(emaPairFromServed(W)).toEqual({ frame: 'Weekly', ema9: 66.96, ema21: 63.04, asOf: '103 completed weeks through 12-24', why: null });
    expect(emaPairFromServed({ ...W, frame: 'Daily', unit: 'day', as_of: '2026-12-28' })!.asOf).toBe('through the 12-28 close');
    expect(emaPairFromServed({ ...W, frame: 'Monthly', unit: 'month', ema21: null, n: 13, as_of: '2026-11-30', why: 'needs 21 unbroken completed months, 13 on file' }))
      .toEqual({ frame: 'Monthly', ema9: 66.96, ema21: null, asOf: '13 completed months through 11-30', why: 'needs 21 unbroken completed months, 13 on file' });
  });
  it.each([
    ['missing', undefined], ['null', null], ['a list', []], ['a string', 'x'], ['no frame', { ...W, frame: undefined }], ['a unit of another frame', { ...W, unit: 'day' }],
    ['a value that is a string', { ...W, ema9: '66.96' }], ['NaN', { ...W, ema21: NaN }], ['a value not there', { ...W, ema21: undefined }], ['no count', { ...W, n: null }],
  ])('NEGATIVE: %s → null', (_n, raw) => {
    expect(emaPairFromServed(raw)).toBeNull();
  });
  it('nothing served reads "not served"', () => {
    expect(emaPairMissing('Weekly')).toEqual({ frame: 'Weekly', ema9: null, ema21: null, asOf: null, why: 'not served' });
  });
});
