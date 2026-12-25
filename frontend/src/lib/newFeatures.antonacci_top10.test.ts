/* The ✨ entry of the Antonacci Top 10 + Trending funds (S2-6, 2026-12-25). Negative cases marked N. */
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const got = NEW_FEATURES.filter((f) => f.id === 'antonacci-top10-2026-12-25');

describe('the Antonacci Top 10 entry', () => {
  it('is there once, on the tab, dated, with both lists named', () => {
    expect(got).toHaveLength(1);
    expect([got[0].route, got[0].addedAt]).toEqual(['/sepa?view=antonacci', '2026-12-25']);
    for (const w of ['Top 10 to watch', 'Trending funds', 'Watch only, not tested', 'Not advice']) expect(got[0].label).toContain(w);
  });
  it('N: it promises no result and no signal', () => {
    expect(got[0].label).not.toMatch(/bounce|proven|guarantee|buy now|edge/i);
  });
});
