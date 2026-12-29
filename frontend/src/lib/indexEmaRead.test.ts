/* The 🧭 strip's EMA facts (2026-12-28, spec ema-overlay addendum §4 V). Hand-made series. NEGATIVES: short history, a NaN
 * close, curves of another length, a quote that must never move a closed row. */
import { describe, expect, it } from 'vitest';
import { andList, nearestLevels, readEmaFrame, readQuote, type EmaFrameIn, type EmaRow } from './indexEmaRead';
import src from './indexEmaRead.ts?raw';

type Six = number[];
/** Six closes (oldest first) with the 9 / 21 / 50 at each of them. */
const frame = (c: Six, e9: Six, e21: Six, e50: Six): EmaFrameIn => ({
  asOf: '2026-01-09', closes: c,
  curves: [{ tone: 'ema9', values: e9 }, { tone: 'ema21', values: e21 }, { tone: 'ema50', values: e50 }],
});
const six = (v: number, step = 0): Six => Array.from({ length: 6 }, (_, i) => v + (i - 5) * step);
const at = (c: number, a: number, b: number, d: number) => frame(six(c), six(a), six(b), six(d));
const row = (x: EmaFrameIn, p: number): EmaRow => readEmaFrame(x).rows.find((r) => r.period === p)!;

describe('position and distance', () => {
  it('above all, below all, mixed, and at', () => {
    expect(readEmaFrame(at(110, 100, 99, 98)).position).toBe('Above EMA 9, 21 and 50');
    expect(readEmaFrame(at(90, 100, 99, 98)).position).toBe('Below EMA 9, 21 and 50');
    expect(readEmaFrame(at(99.5, 99, 98, 100)).position).toBe('Above EMA 9 and 21 · below EMA 50');
    expect(readEmaFrame(at(99, 99, 98, 100)).position).toBe('Above EMA 21 · at EMA 9 · below EMA 50');
  });
  it('dollars = price − EMA, percent = that ÷ the EMA', () => {
    expect(row(at(110, 100, 99, 125), 9)).toMatchObject({ value: 100, side: 'above', diff: 10, pct: 10 });
    expect(row(at(110, 100, 99, 125), 50)).toMatchObject({ side: 'below', diff: -15, pct: -12 });
  });
  it('"at" is equal at the printed cent; NEGATIVE: one cent away is not at', () => {
    expect(row(at(100.004, 99.996, 1, 1), 9).side).toBe('at');
    expect(row(at(100.01, 100, 1, 1), 9)).toMatchObject({ side: 'above', diff: 0.01, pct: 0.01 });
    expect(row(at(99.99, 100, 1, 1), 9).side).toBe('below');
  });
});

describe('direction, order, spread', () => {
  it('up / down / flat against one bar back and five bars back', () => {
    const x = frame(six(100), [90, 91, 92, 93, 95, 94], six(80), [70, 60, 60, 60, 65, 70]);
    expect(row(x, 9)).toMatchObject({ vsPrev: 'down', vsBack: 'up' });
    expect(row(x, 21)).toMatchObject({ vsPrev: 'flat', vsBack: 'flat' });
    expect(row(x, 50)).toMatchObject({ vsPrev: 'up', vsBack: 'flat' });
  });
  it('order is highest first, and a tie prints =', () => {
    expect(readEmaFrame(at(100, 99, 98, 101)).order).toBe('50 > 9 > 21');
    expect(readEmaFrame(at(100, 99, 99, 101)).order).toBe('50 > 9 = 21');
    expect(readEmaFrame(at(100, 99.004, 98.996, 99)).order).toBe('9 = 21 = 50');
  });
  it('spread = (highest − lowest) ÷ that bar\'s own close', () => {
    // compression: 10 → 6 → 4 dollars, on closes of 200, 200 and 100
    const x = frame([200, 200, 200, 200, 200, 100], six(100), six(100), [110, 110, 110, 110, 106, 104]);
    expect(readEmaFrame(x).spread).toEqual({ pct: 4, prev: 3, back: 5, vsPrev: 'wider', vsBack: 'narrower' });
  });
  it('narrower than one bar back but wider than five; and the same', () => {
    const x = frame(six(100), six(100), six(100), [101, 102, 103, 104, 105, 104]);
    expect(readEmaFrame(x).spread).toMatchObject({ pct: 4, vsPrev: 'narrower', vsBack: 'wider' });
    expect(readEmaFrame(at(100, 100, 100, 104)).spread).toMatchObject({ pct: 4, vsPrev: 'same', vsBack: 'same' });
  });
});

describe('nearest levels', () => {
  const rows = (c: number, a: number, b: number, d: number) => readEmaFrame(at(c, a, b, d)).rows;
  const band = (lo: number, hi: number, kind = 'supply') => ({ lo, hi, kind });
  it('an EMA wins, then a band wins, measured to its near side', () => {
    expect(nearestLevels(100, rows(100, 98, 95, 103), band(105, 107), band(94, 97, 'demand'))).toEqual({
      above: { source: 'EMA 50', lo: 103, hi: 103, away: 3 }, below: { source: 'EMA 9', lo: 98, hi: 98, away: 2 },
    });
    expect(nearestLevels(100, rows(100, 98, 95, 103), band(102, 107, 'demand'), band(94, 99))).toEqual({
      above: { source: 'demand band', lo: 102, hi: 107, away: 2 }, below: { source: 'supply band', lo: 94, hi: 99, away: 1 },
    });
  });
  it('NEGATIVE: a band that holds or touches the close, and an EMA at the close, are on neither side', () => {
    const r = rows(100, 100, 100, 100);
    expect(nearestLevels(100, r, band(99, 101), band(98, 100))).toEqual({ above: null, below: null });
  });
  it('NEGATIVE: nothing above, nothing below, no close, half a band', () => {
    expect(nearestLevels(100, rows(100, 98, 97, 96), null, undefined).above).toBeNull();
    expect(nearestLevels(100, rows(100, 101, 102, 103), null, null).below).toBeNull();
    expect(nearestLevels(null, rows(100, 98, 97, 96), band(105, 107), null)).toEqual({ above: null, below: null });
    expect(nearestLevels(100, [], { lo: null, hi: 107, kind: 'supply' }, null)).toEqual({ above: null, below: null });
  });
});

describe('NEGATIVE: unknown stays unknown', () => {
  it('40 bars → the 50 and the spread unknown, the 9 and 21 still read', () => {
    const x = frame(Array(40).fill(100), Array(40).fill(99), Array(40).fill(98), []);
    const f = readEmaFrame({ ...x, curves: x.curves.slice(0, 2) });
    expect(f.rows[2]).toEqual({ period: 50, tone: 'ema50', value: null, side: 'unknown', diff: null, pct: null, vsPrev: 'unknown', vsBack: 'unknown', have: 40 });
    expect([f.spread, f.order, f.position]).toEqual([null, null, 'Above EMA 9 and 21']);
  });
  it('a NaN close → no side and no spread, never 0, no throw', () => {
    const f = readEmaFrame(frame([100, 100, 100, 100, 100, NaN], six(99), six(98), six(97)));
    expect([f.close, f.position, f.spread]).toEqual([null, null, null]);
    expect(f.rows.map((r) => [r.side, r.diff, r.value])).toEqual([['unknown', null, 99], ['unknown', null, 98], ['unknown', null, 97]]);
  });
  it('fewer than six values → five back unknown, one back read', () => {
    const f = readEmaFrame(frame([1, 2, 3, 4, 5, 6], [null, null, 1, 2, 3, 4] as never, six(2), six(1)));
    expect(f.rows[0]).toMatchObject({ vsPrev: 'up', vsBack: 'unknown' });
    expect(f.spread).toMatchObject({ back: null, vsBack: 'unknown' });
  });
  it('a curve of another length is another set of bars; an empty frame reads nothing', () => {
    expect(row(frame(six(100), [99, 99], six(98), six(97)), 9).value).toBeNull();
    expect(readEmaFrame({ asOf: null, closes: [], curves: [] })).toMatchObject({ close: null, position: null, order: null, spread: null });
  });
});

describe('the live quote', () => {
  const x = at(100, 99, 98, 101);
  const ok = { state: 'ok', px: 98.5, date: '2026-01-12', time_et: '19:10', session: 'afterhours', is_today: true };
  it('reads against the stored levels under its own date; "Last" when it is not today\'s', () => {
    const q = readQuote(ok, readEmaFrame(x).rows);
    expect(q.head).toBe('Live quote 98.50 · 2026-01-12 19:10 ET, after hours');
    expect(q.rows!.map((r) => [r.period, r.side, r.diff])).toEqual([[9, 'below', -0.5], [21, 'above', 0.5], [50, 'below', -2.5]]);
    expect(readQuote({ ...ok, is_today: false, session: 'closed' }, []).head).toBe('Last quote 98.50 · 2026-01-12 19:10 ET');
  });
  it('NEGATIVE: a quote changes no closed row, whatever it is', () => {
    const f = readEmaFrame(x);
    const before = JSON.stringify(f);
    for (const px of [1, 98.5, 5000]) readQuote({ ...ok, px }, f.rows);
    expect(JSON.stringify(f)).toBe(before);
    expect(f.asOf).toBe('2026-01-09');
  });
  it.each([
    ['no_quote', 'No live quote. Closed read only.'],
    ['undated', 'The live quote has no time stamp, so it is not compared.'],
    ['same_session', 'The last trade is from the same session as the close.'],
    ['basis', 'The live quote and the stored close are on different price bases, so they are not compared.'],
    ['something_new', 'The live quote has no time stamp, so it is not compared.'],
  ])('NEGATIVE: %s → a note, no comparison', (state, note) => {
    const q = readQuote({ ...ok, state }, readEmaFrame(x).rows);
    expect(q.note).toBe(note);
    expect([q.rows, q.head]).toEqual([undefined, undefined]);
  });
  it('NEGATIVE: "ok" without a price, a date or a time is not compared', () => {
    for (const cut of ['px', 'date', 'time_et']) expect(readQuote({ ...ok, [cut]: undefined }, []).rows).toBeUndefined();
    expect(readQuote(null, []).state).toBe('undated');
  });
});

it('andList; and the module imports only ./ema (the shared number) and ./emaTrio, with no EMA math of its own', () => {
  expect([[9], [9, 21], [9, 21, 50]].map(andList)).toEqual(['9', '9 and 21', '9, 21 and 50']);
  expect([...src.matchAll(/from '([^']+)'/g)].map((m) => m[1])).toEqual(['./ema', './emaTrio']);
  expect(src).not.toMatch(/emaSeries|emaStep/);
});
