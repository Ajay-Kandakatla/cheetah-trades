/* The last EMA 9 / 21 / 50 as numbers, and a served list on the drawn bars (2026-12-28, spec ema-overlay addendum 2 §3.1). Closes 1…n: the average of a straight line
 * trails it by (period − 1) / 2, so the browser's EMA 9 of 1…120 is 116 and its EMA 21 is 110. NEGATIVES: a broken close,
 * too few bars and junk from the server give no number and a reason; a date is never read in the browser's zone. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  alignEmaOverlay, emaAsOf, emaAsOfTail, emaAsOfText, emaChips, emaMissingNotes, emaPairFromCurves, emaStatesWithNumbers,
} from './emaNumbers';
import { emaCurvesFromBars, emaNote, emaStates } from './emaOverlay';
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

describe('alignEmaOverlay: one value per drawn bar', () => {
  const c = curve('ema9', [1, 2, 3, 4]);
  it('a dropped bar takes its own value; nothing dropped → the same curve', () => {
    expect(alignEmaOverlay([{ ...c, last: 4.5 }], 4, [0, 2, 3])).toEqual([{ ...c, last: 4.5, values: [1, 3, 4] }]);
    expect(alignEmaOverlay([c], 4)![0]).toBe(c);
    expect(c.values).toEqual([1, 2, 3, 4]);
  });
  it('NEGATIVE: not a list → undefined (nobody tried); `[]` stays `[]`; a curve that does not fit, or is not of the trio, is left out', () => {
    for (const raw of [undefined, null, 'x', {}]) expect(alignEmaOverlay(raw, 4)).toBeUndefined();
    expect(alignEmaOverlay([], 4)).toEqual([]);
    expect(alignEmaOverlay([curve('ema21', [1, 2, 3]), curve('sma50', [1, 2, 3, 4]), null, { tone: 'ema50' }, c], 4)).toEqual([c]);
  });
});

describe('emaChips: what stands under one chart', () => {
  const t = tile(120, { ema_overlay: emaCurvesFromBars(bars(120)) });
  const W = { frame: 'Weekly', unit: 'week' as const, ema9: 1, ema21: 2, n: 103, as_of: '2026-12-24', why: null };
  const M = { ...W, frame: 'Monthly', unit: 'month' as const, n: 23, as_of: '2026-11-30' };
  const months = tile(24, { ema_overlay: emaCurvesFromBars(bars(23)).map((c) => ({ ...c, values: [...c.values, null] })) });
  it('without a read: the bars\' own as-of', () => {
    expect(emaChips(t, on(9, 21, 50), 'Daily')).toEqual({ rows: [{ frame: 'Daily', served: true, states: emaStates(t, on(9, 21, 50)) }], tail: 'through the 04-30 close', notes: [] });
  });
  it('with Minervini\'s: his completed periods, and the chips\' own numbers, never the read\'s', () => {
    const v = emaChips(t, on(9, 21, 50), 'Weekly', W);
    expect(v.tail).toBe('103 completed weeks through 12-24');
    expect(v.rows[0].states.map((s) => s.last)).toEqual([near(116), near(110), near(95.5)]);
    expect(emaChips(t, on(9), 'Daily', { ...W, frame: 'Daily', unit: 'day' }).tail).toBe('through the 12-24 close');
  });
  it('23 months: the 50 says its count, once, and is not called drawn or off', () => {
    const v = emaChips(months, on(9, 21, 50), 'Monthly', M);
    expect(v.notes).toEqual(['Monthly EMA 50: needs 50 unbroken completed months, 23 on file']);
    expect(v.rows[0].states.map((s) => s.state).slice(0, 2)).toEqual(['drawn', 'drawn']);
    expect(['drawn', 'off', 'scale', 'short']).not.toContain(v.rows[0].states[2].state);
    expect(emaNote(v.rows[0].states[2], 'Monthly', true)).toBeNull();
  });
  it('NEGATIVE: a switched-off 50 is not named; a switched-off 21 with no number is, once', () => {
    expect(emaChips(months, on(9, 21), 'Monthly', M).notes).toEqual([]);
    const few = tile(16, { ema_overlay: emaCurvesFromBars(bars(16)) });
    expect(emaChips(few, on(9), 'Monthly', { ...M, n: 16 }).notes).toEqual(['Monthly EMA 21: needs 21 unbroken completed months, 16 on file']);
  });
  it('NEGATIVE: a broken close is named as that; no read, or no reason in it, leaves the legend its own sentence', () => {
    const none = tile(60, { ema_overlay: [] });
    expect(emaChips(none, on(9, 21, 50), 'Daily', { ...W, frame: 'Daily', unit: 'day', n: 60, why: 'a close is missing' }).notes)
      .toEqual([9, 21, 50].map((p) => `Daily EMA ${p}: a close is missing`));
    for (const read of [null, { ...W, n: 60 }]) {
      const v = emaChips(none, on(9, 21, 50), 'Weekly', read);
      expect([v.tail, v.notes, v.rows[0].states.map((s) => s.state)]).toEqual([undefined, [], ['short', 'short', 'short']]);
    }
  });
});
