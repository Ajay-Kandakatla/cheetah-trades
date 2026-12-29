// ✨ 〰️ EMA 9 / 21 / 50 on from the start (Ajay 2026-12-28 21:03 CT; spec_all_charts rev 2 §8). NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'ema-all-charts-2026-12-28';
const ids = NEW_FEATURES.map((f) => f.id);
const label = NEW_FEATURES.find((f) => f.id === ID)!.label;

describe('✨ 〰️ the three EMAs on from the start', () => {
  it('is listed once, dated, past every numbered pin, above the ticker-links entry', () => {
    expect(ids.filter((x) => x === ID)).toHaveLength(1);
    expect(ids.indexOf(ID)).toBeGreaterThan(103);
    expect(ids[ids.indexOf(ID) + 1]).toBe('ticker-links-2026-12-26');
  });
  it('quotes the ask, says how to hide one, and names what has no line', () => {
    for (const w of ['“visible by DEFAULT on ALL charts in the strategy scans”', 'it stays hidden', 'not enough history', 'Monthly charts have no 50',
      'finished replay videos stay as they are', 'Display only', 'UNMEASURED', 'Not advice.']) expect(label, w).toContain(w);
  });
  it('NEGATIVE: never says every chart is covered; no claim, no straight double quote, no ticker', () => {
    expect(label).not.toMatch(/\bevery (?:price )?chart\b|bounc|\bedges?\b|\b(?:bullish|bearish|buy|sell|signal|predict\w*|likely)\b/i);
    expect(label).not.toContain('"');
    expect([...new Set(label.match(/\b[A-Z]{2,5}\b/g))].sort()).toEqual(['ALL', 'EMA', 'SEPA']);
  });
});
