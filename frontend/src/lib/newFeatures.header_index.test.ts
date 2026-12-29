// ✨ 📊 SPY and QQQ in the header (Ajay 2026-12-28; header spec rev 2 §8). NEGATIVES below: no claim, no other ticker.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'header-spy-qqq-ema-2026-12-28';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = NEW_FEATURES.find((f) => f.id === ID)!;

describe('✨ 📊 SPY and QQQ in the header', () => {
  it('is listed once, dated, past every numbered pin, right after the Long Term entry', () => {
    expect(ids.filter((x) => x === ID)).toHaveLength(1);
    expect([entry.addedAt, entry.route]).toEqual(['2026-12-28', '/market-gauge']);
    expect(ids.indexOf(ID)).toBeGreaterThan(103);
    expect(ids[ids.indexOf(ID) - 1]).toBe('common-watch-long-term-2026-12-28');
  });

  it('quotes the ask and says what moves, what does not, and where IV went', () => {
    for (const w of ['“live QQQ and SPY quote and daily 9/21/50 EMA values visibly in the global header”', 'EMA 9, 21 and 50', 'never move them',
      'until the new close is stored', 'IV is on the Market Gauge page', 'Display only', 'Not advice.']) expect(entry.label, w).toContain(w);
    expect(NEW_FEATURES.find((f) => f.id === 'iv-badge')!.label).not.toMatch(/on every page|in the nav/);
  });

  it('NEGATIVE: no claim, no trade word, no transport word, no straight double quote, no other ticker', () => {
    expect(entry.label).not.toMatch(/bounc|\bedges?\b|\b(?:bullish|bearish|buy|sell|signal|support|predict\w*|likely|SSE|WebSocket)\b/i);
    expect(entry.label).not.toContain('"');
    expect([...new Set(entry.label.match(/\b[A-Z]{2,5}\b/g))].sort()).toEqual(['EMA', 'IV', 'QQQ', 'SEPA', 'SPY']);
  });
});
