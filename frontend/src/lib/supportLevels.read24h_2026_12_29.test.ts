import { describe, expect, it } from 'vitest';
import {
  money, overnightLine, priceAsOf, smcLegLabel, tradeStopText,
  type OvernightTouch,
} from './supportLevels';

/* The Support tab's "Last 24 hours" read (Ajay 2026-12-29): the page's words
 * have to match what the engine did. Print helpers only — no rule moved. */

const AT = '2026-09-02 06:45:00-04:00';

const line = (over: Partial<OvernightTouch>) => overnightLine({
  bars: 40, low: 198.9, low_at: AT, high: 204.1, high_at: '2026-09-02 08:10:00-04:00', last: 203.2,
  touches: [{ side: 'support', lo: 198.8, hi: 201.2, at: AT, held: false, broke: false, ...over }],
});

describe('overnightLine — which side price came from', () => {
  it('a hold that started above the band is a reversal off support', () => {
    expect(line({ held: true, from_below: false }))
      .toContain('reversal off support $198.80–$201.20 at 06:45 ✓');
  });

  it('a hold that started BELOW the band is a reclaim, with no tick', () => {
    const l = line({ held: true, from_below: true });
    expect(l).toContain('reclaimed $198.80–$201.20 from below at 06:45');
    expect(l).not.toContain('✓');
    expect(l).not.toContain('reversal');
  });

  it('NEGATIVE: an older payload without from_below reads as a reversal', () => {
    const l = line({ held: true });
    expect(l).toContain('reversal off support $198.80–$201.20 at 06:45 ✓');
    expect(l).not.toContain('reclaimed');
  });

  it('NEGATIVE: a break is a break, whichever side it came from', () => {
    for (const from_below of [true, false, undefined]) {
      const l = line({ broke: true, from_below });
      expect(l).toContain('broke support $198.80–$201.20');
      expect(l).not.toMatch(/reversal|reclaimed/);
    }
  });

  it('NEGATIVE: from_below never changes a band price is still sitting in', () => {
    const l = line({ from_below: true });
    expect(l).toContain('sitting in support $198.80–$201.20');
    expect(l).not.toMatch(/reversal|reclaimed/);
  });

  it('NEGATIVE: none of the six branches says the banned word', () => {
    for (const side of ['support', 'overhead'] as const) {
      for (const state of [{ held: true }, { broke: true }, {}]) {
        expect(line({ side, ...state })).not.toMatch(/bounc/i);
      }
    }
  });
});

describe('priceAsOf — the last minute printed', () => {
  const NOW = Date.parse('2026-08-26T18:00:00Z');
  const FIVE_AGO = NOW / 1000 - 300;

  it('prints under its own words when there is no fetch time', () => {
    expect(priceAsOf(null, null, NOW, FIVE_AGO)).toBe('Last minute printed 5m ago');
    expect(priceAsOf(null, '2026-08-26', NOW, FIVE_AGO))
      .toBe('Last minute printed 5m ago · bars through Aug 26');
  });

  it('prints when the intraday as_of is the served STRING', () => {
    expect(priceAsOf('2026-08-26 17:55:00' as never, null, NOW, FIVE_AGO))
      .toBe('Last minute printed 5m ago');
  });

  it('NEGATIVE: a real fetch time wins and prints alone', () => {
    expect(priceAsOf(NOW / 1000 - 7200, null, NOW, FIVE_AGO)).toBe('Prices fetched 2h ago');
  });

  it('NEGATIVE: an unusable last minute is not printed, and never becomes "now"', () => {
    for (const bad of [0, NaN, -5, Infinity, null, undefined]) {
      expect(priceAsOf(null, null, NOW, bad)).toBeNull();
      expect(priceAsOf(null, '2026-08-26', NOW, bad)).toBe('bars through Aug 26');
    }
  });
});

describe('tradeStopText', () => {
  it('prints the served stop when there is one', () => {
    expect(tradeStopText({ stop: 2.14, stop_shown: '$2.1351' })).toBe('$2.1351');
  });

  it('NEGATIVE: without stop_shown it prints exactly what it printed before', () => {
    expect(tradeStopText({ stop: 213.49 })).toBe(money(213.49));
    expect(tradeStopText({ stop: 213.49, stop_shown: '' })).toBe('$213.49');
  });

  it('NEGATIVE: no trade, or a trade with no stop, is a dash', () => {
    expect(tradeStopText(null)).toBe('—');
    expect(tradeStopText(undefined)).toBe('—');
    expect(tradeStopText({})).toBe('—');
  });
});

describe('smcLegLabel', () => {
  it('names the wide stop for what it is', () => {
    expect(smcLegLabel('aggressive_tight')).toBe('aggressive · stop beyond the sweep');
    expect(smcLegLabel('aggressive_tight')).not.toMatch(/tight/);
  });

  it('NEGATIVE: every other key prints as it did', () => {
    expect(smcLegLabel('aggressive')).toBe('aggressive');
    expect(smcLegLabel('conservative')).toBe('conservative');
    expect(smcLegLabel('some_new_leg')).toBe('some new leg');
  });
});
