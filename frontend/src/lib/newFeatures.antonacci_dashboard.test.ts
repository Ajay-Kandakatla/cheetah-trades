/* The ✨ entry of the Antonacci dashboard (spec antonacci-dash rev 2, 2026-12-29). Negative cases marked N. */
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';

const ID = 'antonacci-dashboard-2026-12-29';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = NEW_FEATURES.find((f) => f.id === ID)!;

describe('the Antonacci dashboard entry', () => {
  it('is there once, on the tab, dated, directly above the /sepa entry', () => {
    expect(ids.filter((x) => x === ID)).toHaveLength(1);
    expect([entry.route, entry.addedAt]).toEqual(['/sepa?view=antonacci', '2026-12-29']);
    expect(ids[ids.indexOf(ID) + 1]).toBe('sepa-views-always-visible-2026-12-28');
    expect(isRecent(entry.addedAt, new Date('2026-12-30T12:00:00'))).toBe(true);
  });
  it('quotes him, names each colour, and says what did not change', () => {
    for (const w of ['“Its hard to comprehend what to read and what to expect... its like a paper notes or a journal no color which is good which is bad.”',
      'Green: a qualified card, or a market check that passed', 'Blue: setup ready, watch only', 'Amber: watch, or not known yet', 'Red: blocked or failed',
      'Grey: no data', 'No list, rule or alert changed.', 'Not advice.']) expect(entry.label, w).toContain(w);
  });
  it('N: few words, no result, no claim, no trade word', () => {
    expect(entry.label.length).toBeLessThan(700);
    expect(entry.label).not.toMatch(/bounc|\bedges?\b|proven|guarantee|\b(?:buy|sell|signal|bullish|bearish|outperform\w*|beats?)\b|%/i);
    expect(entry.label).not.toContain('"');
  });
});
