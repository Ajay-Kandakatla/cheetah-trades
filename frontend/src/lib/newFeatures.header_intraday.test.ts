// ✨ 📊 The intraday line of SPY and QQQ in the header (Ajay 2026-12-29). NEGATIVES below: no trade word, no other ticker.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'header-spy-qqq-5m-read-2026-12-29';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = NEW_FEATURES.find((f) => f.id === ID)!;

describe('✨ 📊 the intraday line in the header', () => {
  it('is listed once, dated, straight after the header entry it belongs to', () => {
    expect(ids.filter((x) => x === ID)).toHaveLength(1);
    expect([entry.addedAt, entry.route]).toEqual(['2026-12-29', '/market-gauge']);
    expect(ids[ids.indexOf(ID) - 1]).toBe('header-spy-qqq-ema-2026-12-28');
  });

  it('quotes the ask, gives the whole rule, and says what is not changed', () => {
    for (const w of ['“a small clear Bullish / Bearish / Mixed intraday verdict and current regular-session VWAP”', 'last completed 5-minute bar',
      'EMA 9 is above 21 and 21 above 50', 'Anything else is Mixed', '9:30 open only', 'Three separate reads', 'completed 1-minute close',
      '≈ and no side', 'Unavailable until the bars are confirmed', 'theirs can differ', 'UNMEASURED', 'Stale', 'Closed',
      'daily EMA row above it is unchanged', 'Display only', 'Not advice.']) expect(entry.label, w).toContain(w);
  });

  it('NEGATIVE: no trade word, no claim, no transport word, no straight double quote, no other ticker', () => {
    expect(entry.label).not.toMatch(/bounc|\bedges?\b|\b(?:buy|sell|signal|support|entry|predict\w*|likely|SSE|WebSocket)\b/i);
    expect(entry.label).not.toContain('"');
    expect([...new Set(entry.label.match(/\b[A-Z]{2,5}\b/g))].sort()).toEqual(['EMA', 'QQQ', 'SPY', 'VWAP']);
  });
});
