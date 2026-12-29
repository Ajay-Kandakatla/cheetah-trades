// ✨ ⤢ One expanded chart on every card (Ajay 2026-12-29, relayed; spec shared-expand rev 2). NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'shared-expand-view-2026-12-29';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = NEW_FEATURES.find((f) => f.id === ID)!;

describe('✨ ⤢ the shared expanded chart', () => {
  it('is listed once, dated, routed, past every numbered pin, above the Antonacci Top 10 entry', () => {
    expect(ids.filter((x) => x === ID)).toHaveLength(1);
    expect(entry.addedAt).toBe('2026-12-29');
    expect(entry.route).toBe('/sepa');
    expect(ids.indexOf(ID)).toBeGreaterThan(103);
    expect(ids[ids.indexOf(ID) + 1]).toBe('antonacci-top10-2026-12-25');
  });
  it('quotes the ask, says what a name without stored bars shows, and that green / red is estimated', () => {
    for (const w of ['“the currently working Gajjala ⤢ expanded view as the single shared component”', 'stored bars only',
      'no 1, 5 or 15-minute chart, VWAP or volume profile, and the view says so', 'estimated from 1-minute bars; they are not real buy and sell orders',
      'For you only', 'Display only', 'UNMEASURED', 'Not advice.']) expect(entry.label, w).toContain(w);
  });
  it('NEGATIVE: no claim of live bars, of every card or of the Watch List; no straight double quote; no edge or signal word', () => {
    expect(entry.label).not.toMatch(/\b(?:live|real[- ]time)\b|\bevery (?:card|chart|name)\b|Watch List|institution/i);
    expect(entry.label).not.toMatch(/bounc|\bedges?\b|\b(?:bullish|bearish|signals?|predict\w*|likely)\b/i);
    expect(entry.label).not.toContain('"');
    expect([...new Set(entry.label.match(/\b[A-Z]{2,5}\b/g))].sort()).toEqual(['EMA', 'IBKR', 'MACD', 'RSI', 'SEPA', 'VWAP']);
  });
});
