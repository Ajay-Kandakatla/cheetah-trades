// ✨ 📐 Intraday Patterns on the Watch look (Ajay 2026-12-31, relayed). NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'intraday-patterns-watch-look-2026-12-31';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = NEW_FEATURES.find((f) => f.id === ID)!;

describe('✨ 📐 Intraday Patterns on the Watch look', () => {
  it('is listed once, dated, routed, right after the screener it redraws', () => {
    expect(ids.filter((x) => x === ID)).toHaveLength(1);
    expect([entry.addedAt, entry.route]).toEqual(['2026-12-31', '/day-trading?view=intraday-patterns']);
    expect(ids[ids.indexOf(ID) - 1]).toBe('marketwide-intraday-patterns-2026-12-31');
  });
  it('says what is missing and that no rule moved', () => {
    for (const w of ['Day gain and RVOL read n/a', 'rules are unchanged', 'Display only', 'UNMEASURED', 'Not advice.']) expect(entry.label, w).toContain(w);
  });
  it('NEGATIVE: no claim, no live claim, no trade word', () => {
    expect(entry.label).not.toMatch(/bounc|\bedges?\b|\b(?:live|real[- ]time|bullish|bearish|buy|sell|signals?|predict\w*|likely)\b/i);
  });
});
