// ✨ 📏 ATR9 / ADR9, nine completed daily sessions (Ajay via Dot 2026-12-30). NEGATIVES below: no trade word, no claim.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'atr9-adr9-daily-2026-12-30';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = NEW_FEATURES.find((f) => f.id === ID)!;

describe('✨ 📏 ATR9 / ADR9', () => {
  it('is listed once, dated, directly under the ticker links entry', () => {
    expect(ids.filter((x) => x === ID)).toHaveLength(1);
    expect([entry.addedAt, entry.route]).toEqual(['2026-12-30', '/chart-maps?tab=gajjala_watch']);
    /* only the entry above: what stands under it differs between branches */
    expect(ids[ids.indexOf(ID) - 1]).toBe('ticker-links-2026-12-26');
  });

  it('quotes the ask; says daily, regular hours, how to hide it, and which charts have no ratio', () => {
    for (const w of ['“Add ATR(9 sessions) and ADR(9 sessions) to the indicator selector/visible numeric chart legend”', 'last nine completed sessions',
      'today left out', 'regular hours only', 'of the prior close', "without today's part", 'in amber and gives no number', 'it is off on every chart',
      'Display only', 'UNMEASURED', 'Not advice.']) expect(entry.label, w).toContain(w);
  });

  it('NEGATIVE: no trade word, no claim, no straight double quote, no ticker', () => {
    expect(entry.label).not.toMatch(/bounc|\bedges?\b|\b(?:bullish|bearish|buy|sell|signal|predict\w*|likely)\b/i);
    expect(entry.label).not.toContain('"');
    expect([...new Set(entry.label.match(/\b[A-Z]{2,5}\b/g))].sort()).toEqual(['ADR', 'ATR', 'SEPA']);
  });
});
