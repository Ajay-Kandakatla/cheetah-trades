/* EMA 9 / 21 / 50 — the one definition and the math under it (2026-12-28, spec ema-overlay rev 2 §4 A).
 * Known answers by hand; NEGATIVES: no look-ahead, nothing before the seed, no tone outside the trio. */
import { describe, expect, it } from 'vitest';
import { emaSeries } from './ema';
import { EMA_DRAW_ORDER, EMA_TRIO, isEmaTone } from './emaTrio';

const ramp = Array.from({ length: 120 }, (_, i) => i + 1);

describe('the trio', () => {
  it('9, 21, 50 in that order, each with its tone, words, colour and 2 px', () => {
    expect(EMA_TRIO.map((s) => [s.period, s.tone, s.label, s.curveLabel, s.color, s.width])).toEqual([
      [9, 'ema9', 'EMA 9', '9 EMA', '#FACC15', 2],
      [21, 'ema21', 'EMA 21', '21 EMA', '#BE78FF', 2],
      [50, 'ema50', 'EMA 50', '50 EMA', '#FF8A3D', 2],
    ]);
  });
  it('draws the slow line first and the 9 on top; every tone once', () => {
    expect(EMA_DRAW_ORDER).toEqual(['ema50', 'ema21', 'ema9']);
  });
  it('isEmaTone — NEGATIVE: the 150, the simple averages, VWAP and junk are not in it', () => {
    for (const s of EMA_TRIO) expect(isEmaTone(s.tone)).toBe(true);
    for (const t of ['ema150', 'sma50', 'sma20', 'vwap', 'ema', '', null, undefined, 9]) expect(isEmaTone(t)).toBe(false);
  });
});

describe('the math', () => {
  it('closes 2,4,6,8,10 at period 3 → blank, blank, 4, 6, 8', () => {
    expect(emaSeries([2, 4, 6, 8, 10], 3)).toEqual([null, null, 4, 6, 8]);
  });
  it.each(EMA_TRIO.map((s) => s.period))('closes 1…120: EMA %i at bar t = t − (p−1)/2 from bar p on, blank before', (p) => {
    const out = emaSeries(ramp, p);
    out.forEach((v, i) => {
      const t = i + 1;
      if (t < p) expect(v).toBeNull();
      else expect(v as number).toBeCloseTo(t - (p - 1) / 2, 9);
    });
  });
  it.each(EMA_TRIO.map((s) => s.period))('NEGATIVE — no look-ahead: later bars never change an earlier EMA %i', (p) => {
    const full = emaSeries(ramp, p);
    expect(emaSeries(ramp.slice(0, 80), p)).toEqual(full.slice(0, 80));
    expect(emaSeries([...ramp.slice(0, 80), ...ramp.slice(80).map(() => 9999)], p).slice(0, 80)).toEqual(full.slice(0, 80));
  });
});
