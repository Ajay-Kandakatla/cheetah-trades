/* 🏆 [axis 2026-12-19] the Big winners preset's price axis never labels a price below 0 — by the label, not the layout.
 * The candles' priceFormat is custom: the house precision (ggrcPrecision), a price below 0 → ''. Margins, autoscale and
 * marks stay today's (the first-listing mark stays above the volume band).
 * NEGATIVES: negative / non-finite prices → ''; bad precision / minMove fall back to 2 decimals, never throw. */
import { describe, expect, it } from 'vitest';
import { ggrcPrecision } from './ggRunChart';
import { tvcPresetPriceFormat } from './tvcPreset';

describe('tvcPresetPriceFormat', () => {
  it('a custom format with the house precision and minMove', () => {
    for (const px of [60, 143.16, 4, 0.52, 0.0731, null]) {
      const prec = ggrcPrecision(px);
      const f = tvcPresetPriceFormat(prec);
      expect(f.type).toBe('custom');
      expect(f.minMove).toBe(prec.minMove);
      expect(f.formatter(25)).toBe((25).toFixed(prec.precision));
    }
  });
  it('labels 0 and every positive price as today (toFixed of the precision)', () => {
    const f = tvcPresetPriceFormat(ggrcPrecision(60));
    expect(f.formatter(0)).toBe('0.00');
    expect(f.formatter(-0)).toBe('0.00');
    expect(f.formatter(25)).toBe('25.00');
    expect(f.formatter(143.16)).toBe('143.16');
    expect(tvcPresetPriceFormat(ggrcPrecision(0.52)).formatter(0.5)).toBe((0.5).toFixed(ggrcPrecision(0.52).precision));
  });
  it('NEGATIVE: a price below 0 → no label (AXTI -20 / -60, BATL -5, MRNA -40)', () => {
    const f = tvcPresetPriceFormat(ggrcPrecision(60));
    for (const p of [-20, -60, -5, -10, -40, -80, -0.004, -1e-9]) expect(f.formatter(p), String(p)).toBe('');
  });
  it('NEGATIVE: non-finite price → no label', () => {
    const f = tvcPresetPriceFormat(ggrcPrecision(60));
    for (const p of [NaN, Infinity, -Infinity]) expect(f.formatter(p)).toBe('');
  });
  it('NEGATIVE: bad precision / minMove → 2 decimals, 0.01, never throws', () => {
    for (const prec of [{ precision: NaN, minMove: NaN }, { precision: -1, minMove: 0 }, { precision: 1.5, minMove: -1 },
      { precision: 1000, minMove: Infinity }]) {
      const f = tvcPresetPriceFormat(prec);
      expect(f.minMove).toBe(0.01);
      expect(f.formatter(3)).toBe('3.00');
      expect(f.formatter(-3)).toBe('');
    }
  });
});
