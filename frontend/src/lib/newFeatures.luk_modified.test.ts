/* The LUK-MODIFIED entry (2026-12-31): listed once, never last, honest words. */
import { describe, expect, it } from 'vitest';
import { isRecent, NEW_FEATURES } from './newFeatures';
import { TAB_META } from './chartMaps';
import { LKM_FEATURE_ID } from './lukModified';

const ids = NEW_FEATURES.map((f) => f.id);
const entry = NEW_FEATURES.find((f) => f.id === LKM_FEATURE_ID)!;

describe('new feature: LUK-MODIFIED', () => {
  it('once, dated, routed to the tab, named as the tab is', () => {
    expect(ids.filter((x) => x === LKM_FEATURE_ID)).toHaveLength(1);
    expect(entry.route).toBe('/chart-maps?tab=luk_modified');
    expect(entry.label.startsWith(TAB_META.luk_modified.label)).toBe(true);
    expect(isRecent(entry.addedAt, new Date('2027-01-02T12:00:00'))).toBe(true);
  });
  it('NEGATIVE: not last (another branch appends there) and past every index pin', () => {
    expect(ids.indexOf(LKM_FEATURE_ID)).toBeLessThan(ids.length - 1);
    expect(ids.indexOf(LKM_FEATURE_ID)).toBeGreaterThan(103);
  });
  it('says research only, nothing measured, no alert or order', () => {
    for (const w of ['Research only', 'nothing is measured yet', 'nothing here sends an alert or an order', 'failures beside winners', 'Not advice.']) expect(entry.label).toContain(w);
  });
  it('NEGATIVE: no claim', () => { expect(entry.label).not.toMatch(/b[o]unc|\bedges?\b|A\+|win rate|proven|\d%/i); });
});
