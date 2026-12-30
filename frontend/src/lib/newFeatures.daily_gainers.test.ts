/* The ✨ entry of Daily Gainers · previous session (2026-12-29). Negative cases marked N. */
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const got = NEW_FEATURES.filter((f) => f.id === 'daily-gainers-2026-12-29');

describe('the Daily Gainers entry', () => {
  it('is there once, on the Watch List, dated, with his words and its limits', () => {
    expect(got).toHaveLength(1);
    expect([got[0].route, got[0].addedAt]).toEqual(['/chart-maps?tab=gajjala_watch', '2026-12-29']);
    for (const w of ['Do this everyday please and add it to Ajay Watch list section with Orderblock value and Volume profile charts.. remove them the next day.',
      'not the whole market', 'The nightly build is off until you say so', 'For you only', 'Display only', 'Not advice.']) expect(got[0].label).toContain(w);
  });
  it('N: it promises no result, claims no resting orders and names no address', () => {
    expect(got[0].label).not.toMatch(/bounce|guarantee|buy now|edge|institution|resting|winner|@/i);
  });
  it('N: the pairs other entries pin stay together', () => {
    const ids = NEW_FEATURES.map((f) => f.id);
    expect(ids.indexOf('ticker-links-2026-12-26') - ids.indexOf('ema-all-charts-2026-12-28')).toBe(1);
    expect(ids.indexOf('daily-gainers-2026-12-29') - ids.indexOf('header-spy-qqq-5m-read-2026-12-29')).toBe(1);
  });
});
