// ✨ 🔔 An alert opens its chart (Ajay via Dot 2026-12-30; spec alert_links). NEGATIVES below: no claim, no missing limit.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'alert-opens-chart-2026-12-30';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = NEW_FEATURES.find((f) => f.id === ID)!;

describe('✨ 🔔 an alert opens its chart', () => {
  it('is listed once, dated, directly under the ATR9 / ADR9 entry', () => {
    expect(ids.filter((x) => x === ID)).toHaveLength(1);
    expect([entry.addedAt, entry.route]).toEqual(['2026-12-30', '/alerts']);
    expect(ids[ids.indexOf(ID) - 1]).toBe('atr9-adr9-daily-2026-12-30');
  });
  it('quotes the ask; says where a tap goes, where closing goes, what is on, and that saved choices stay', () => {
    for (const w of ['“all alerts clickable directly to exact ticker/chart and appropriate timeframe”', 'opens on daily and says so',
      'you land on the page the alert opened before', 'the ticker still opens its SEPA page', 'EMA 9, 21 and 50, VWAP, volume, volume profile, MACD',
      "the last completed session's relative volume", 'your saved choices on other charts stay as they are']) expect(entry.label, w).toContain(w);
  });
  it('NEGATIVE: says what is missing, and that nothing else moved', () => {
    for (const w of ['Not on it: order blocks', 'the one stored session', "an older alert's bar may be gone", 'Auto-Pilot pushes keep their own page',
      'For you only', 'No alert, rule or order changed', 'Display only', 'UNMEASURED', 'Not advice.']) expect(entry.label, w).toContain(w);
  });
  it('NEGATIVE: no claim, no trade word, no straight double quote, no ticker', () => {
    expect(entry.label).not.toMatch(/b[o]unc|\bedges?\b|\b(?:bullish|bearish|buy|sell|signals?|predict\w*|likely|live|real[- ]time)\b/i);
    expect(entry.label).not.toContain('"');
    expect([...new Set(entry.label.match(/\b[A-Z]{2,5}\b/g))].sort()).toEqual(['EMA', 'MACD', 'SEPA', 'VWAP']);
  });
});
