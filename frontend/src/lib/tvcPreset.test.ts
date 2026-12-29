/* 🏆 tvcPreset — the locked chart preset's pure lib (2026-12-18, spec big winners rev 1 §3.7, WP-3 fe-chart). */
import { describe, expect, it } from 'vitest';
import {
  TVC_DAILY_MA_LENS, TVC_MARK_CARRY_COLOR, TVC_MARK_DM_COLOR, TVC_MARK_LEVEL_COLOR, TVC_MARK_PEAK_COLOR, TVC_MARK_S2_COLOR,
  TVC_NO_POLL, TVC_PRESET_DAILY_INDS, tvcDateX, tvcMarkers, tvcPresetView, type TvcMark,
} from './tvcPreset';
import { TVC_IND_START, tvcNewInd } from './tvcIndicators';
import type { TvcBar } from './tvcBars';

const D = (y: number, m: number, d: number) => Date.UTC(y, m - 1, d) / 1000;
/** Weekday daily bars from `from` (inclusive), `n` of them. */
function days(from: [number, number, number], n: number): TvcBar[] {
  const out: TvcBar[] = [];
  let x = D(...from);
  while (out.length < n) {
    const wd = new Date(x * 1000).getUTCDay();
    if (wd !== 0 && wd !== 6) out.push({ t: x, x, o: 1, h: 1, l: 1, c: 1, v: 1, s: null });
    x += 86400;
  }
  return out;
}

describe('tvcDateX', () => {
  it('an ISO date → Date.UTC midnight in seconds', () => {
    expect(tvcDateX('2026-01-15')).toBe(Date.UTC(2026, 0, 15) / 1000);
    expect(tvcDateX('2024-02-29')).toBe(Date.UTC(2024, 1, 29) / 1000);
  });
  it('NEGATIVE: an unreal / malformed / non-string date → null', () => {
    for (const bad of ['2026-02-30', '2025-02-29', '2026-13-01', '01-15', '', '2026-1-5', '2026-01-15T00:00', ' 2026-01-15']) {
      expect(tvcDateX(bad), bad).toBeNull();
    }
    for (const bad of [20260115, null, undefined, {}, ['2026-01-15']]) expect(tvcDateX(bad)).toBeNull();
  });
});

describe('tvcPresetView [C2]', () => {
  const bars = days([2026, 1, 5], 40);                   // Mon 01-05 ..
  it('bars from before the date → the count on / after it, settled', () => {
    const v = tvcPresetView(bars, '2026-01-15', 99, true);
    expect(v).toEqual({ viewBars: bars.filter((b) => b.x >= D(2026, 1, 15)).length, settled: true });
    expect(v.viewBars).toBe(32);
  });
  it('a weekend date counts from the next bar', () => {
    expect(tvcPresetView(bars, '2026-01-10', 99, true).viewBars).toBe(bars.filter((b) => b.x >= D(2026, 1, 12)).length);
  });
  it('bars that START after the date, more history → every bar, NOT settled; no more history → settled', () => {
    expect(tvcPresetView(bars, '2025-11-03', 7, true)).toEqual({ viewBars: 40, settled: false });
    expect(tvcPresetView(bars, '2025-11-03', 7, false)).toEqual({ viewBars: 40, settled: true });
  });
  it('the first bar ON the date is settled', () => {
    expect(tvcPresetView(bars, '2026-01-05', 7, true)).toEqual({ viewBars: 40, settled: true });
  });
  it('NEGATIVE: a null / bad date → the fallback, settled (nothing to wait for)', () => {
    expect(tvcPresetView(bars, null, 7, true)).toEqual({ viewBars: 7, settled: true });
    expect(tvcPresetView(bars, undefined, 7, true)).toEqual({ viewBars: 7, settled: true });
    expect(tvcPresetView(bars, '2026-02-30', 7, true)).toEqual({ viewBars: 7, settled: true });
  });
  it('NEGATIVE: a date after the last bar → the fallback', () => {
    expect(tvcPresetView(bars, '2027-01-04', 7, true)).toEqual({ viewBars: 7, settled: true });
  });
  it('NEGATIVE: no bars → the fallback, NOT settled', () => {
    expect(tvcPresetView([], '2026-01-15', 7, true)).toEqual({ viewBars: 7, settled: false });
    expect(tvcPresetView([], '2026-01-15', 7, false)).toEqual({ viewBars: 7, settled: false });
  });
});

describe('tvcMarkers', () => {
  const bars = days([2026, 1, 5], 20);
  const m = (date: string, tone: TvcMark['tone'], text: string = tone): TvcMark => ({ date, tone, text });
  it('ascending; s2 / dm / carry below (carry a circle), level / peak above; exact bar time', () => {
    const out = tvcMarkers(bars, [m('2026-01-20', 'peak'), m('2026-01-06', 's2'), m('2026-01-07', 'dm'), m('2026-01-05', 'carry'),
      m('2026-01-13', 'level')]);
    expect(out.map((o) => o.time)).toEqual([D(2026, 1, 5), D(2026, 1, 6), D(2026, 1, 7), D(2026, 1, 13), D(2026, 1, 20)]);
    expect(out[0]).toEqual({ time: D(2026, 1, 5), position: 'belowBar', shape: 'circle', color: TVC_MARK_CARRY_COLOR, text: 'carry' });
    expect(out[1]).toMatchObject({ position: 'belowBar', shape: 'arrowUp', color: TVC_MARK_S2_COLOR });
    expect(out[2]).toMatchObject({ position: 'belowBar', shape: 'arrowUp', color: TVC_MARK_DM_COLOR });
    expect(out[3]).toMatchObject({ position: 'aboveBar', shape: 'circle', color: TVC_MARK_LEVEL_COLOR });
    expect(out[4]).toMatchObject({ position: 'aboveBar', shape: 'arrowDown', color: TVC_MARK_PEAK_COLOR });
  });
  it('NEGATIVE: carry is never an entry arrow', () => {
    expect(tvcMarkers(bars, [m('2026-01-05', 'carry')])[0].shape).not.toBe('arrowUp');
  });
  it('two marks on one bar and side merge their text in input order; another side stays apart', () => {
    const out = tvcMarkers(bars, [m('2026-01-06', 'dm', 'DM'), m('2026-01-06', 's2', 'S2'), m('2026-01-06', 'peak', 'PK')]);
    expect(out).toHaveLength(2);
    const below = out.find((o) => o.position === 'belowBar')!;
    expect(below.text).toBe('DM · S2');
    expect(out.find((o) => o.position === 'aboveBar')!.text).toBe('PK');
  });
  it('NEGATIVE: a weekend date, a date before the first bar, a malformed date are dropped, never moved', () => {
    expect(tvcMarkers(bars, [m('2026-01-10', 's2'), m('2025-12-31', 'dm'), m('2026-02-30', 'peak'), m('x', 'level')])).toEqual([]);
  });
  it('NEGATIVE: null / empty / no bars → []', () => {
    expect(tvcMarkers(bars, null)).toEqual([]);
    expect(tvcMarkers(bars, undefined)).toEqual([]);
    expect(tvcMarkers(bars, [])).toEqual([]);
    expect(tvcMarkers([], [m('2026-01-06', 's2')])).toEqual([]);
  });
});

describe('TVC_PRESET_DAILY_INDS', () => {
  it('three sma 50 / 150 / 200 then one vol, all on, ids unique, colours from the add menu', () => {
    expect(TVC_DAILY_MA_LENS).toEqual([50, 150, 200]);
    expect(TVC_PRESET_DAILY_INDS.map((i) => i.kind)).toEqual(['sma', 'sma', 'sma', 'vol']);
    expect(TVC_PRESET_DAILY_INDS.slice(0, 3).map((i) => i.len)).toEqual([50, 150, 200]);
    expect(TVC_PRESET_DAILY_INDS.every((i) => i.on)).toBe(true);
    expect(new Set(TVC_PRESET_DAILY_INDS.map((i) => i.id)).size).toBe(4);
    const first = tvcNewInd('sma', [])!;
    expect(TVC_PRESET_DAILY_INDS[0].color).toBe(first.color);
    expect(TVC_PRESET_DAILY_INDS[3].color).toBe(tvcNewInd('vol', [])!.color);
  });
  it('NEGATIVE: the preset does not touch TVC_IND_START (9 / 21 / 50 EMA + VWAP + volume)', () => {
    expect(TVC_IND_START.map((i) => i.kind)).toEqual(['ema', 'ema', 'ema', 'vwap', 'vol']);
    expect(TVC_IND_START.slice(0, 3).map((i) => i.len)).toEqual([9, 21, 50]);
  });
  it('TVC_NO_POLL is the one stable object', () => {
    expect(TVC_NO_POLL).toEqual({ poll: false });
  });
});
