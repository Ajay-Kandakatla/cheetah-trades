/* The ✨ entry of the Daily Shortlist (2026-12-30). Negative cases marked N. */
import { describe, expect, it } from 'vitest';
import fixture from '../test/fixtures/daily_shortlist.json';
import { NEW_FEATURES } from './newFeatures';

const ID = 'daily-shortlist-2026-12-30';
const got = NEW_FEATURES.filter((f) => f.id === ID);
const ids = NEW_FEATURES.map((f) => f.id);

describe('the Daily Shortlist entry', () => {
  it('is there once, on the Watch List, dated, with his words and its limits', () => {
    expect(got).toHaveLength(1);
    expect([got[0].route, got[0].addedAt]).toEqual(['/chart-maps?tab=gajjala_watch', '2026-12-30']);
    for (const w of ['“Daily Shortlist at top of Common Watch, non-evicting: mirror actual timestamped chat report, not latest scan or fabricated tickers”',
      'Saving is off until you say so', 'No scan feeds it', 'Your own 18 names do not change', 'Report as sent', 'For you only', 'Display only', 'Not advice.']) expect(got[0].label, w).toContain(w);
  });
  it('sits between the two entries it was given, past every numbered pin', () => {
    const at = ids.indexOf(ID);
    expect([ids[at - 1], ids[at + 1]]).toEqual(['daily-gainers-2026-12-29', 'ema-all-charts-2026-12-28']);
    expect(at).toBeGreaterThan(103);
  });
  it('N: no claim, no address and no ticker', () => {
    expect(got[0].label).not.toMatch(/bounc|guarantee|buy now|\bedges?\b|winner|signal|predict|@/i);
    expect([...new Set(got[0].label.match(/\b[A-Z]{2,5}\b/g))]).toEqual(['SEPA']);
    for (const s of fixture.served.report.sections) for (const g of s.groups) for (const r of g.rows) expect(got[0].label).not.toMatch(new RegExp(`\\b${r.symbol}\\b`));
  });
});
