// ✨ 〰️ EMA 9 / 21 / 50 (Ajay 2026-12-28; ema-overlay spec §4 M and both addenda). One entry for the lines, the 🧭 panel, the
// Watch List numbers and the two Antonacci columns. NEGATIVES below: no claim, no ticker of a stock, no straight double quote.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';
import { CM_TABS } from './chartMaps';
import { EMA_TRIO } from './emaTrio';

const ID = 'ema-9-21-50-2026-12-28';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = NEW_FEATURES.find((f) => f.id === ID)!;

describe('✨ 〰️ EMA 9 / 21 / 50', () => {
  it('is listed once, dated, on a real tab, after the /sepa entry and not first; the 🔬 entry keeps its place', () => {
    expect(ids.filter((x) => x === ID)).toHaveLength(1);
    expect([entry.addedAt, entry.route]).toEqual(['2026-12-28', '/chart-maps?tab=zones']);
    expect(CM_TABS).toContain('zones');
    expect(ids.indexOf(ID)).toBeGreaterThan(103);
    expect(ids[ids.indexOf(ID) - 1]).toBe('sepa-views-always-visible-2026-12-28');
    expect(ids[ids.indexOf(ID) + 1]).toBe('research-watch-list-2026-12-28');
    expect(isRecent(entry.addedAt, new Date('2026-12-29T12:00:00'))).toBe(true);
    expect(isRecent(entry.addedAt, new Date('2027-03-01T12:00:00'))).toBe(false);
  });

  it('quotes the ask, names the three periods and every part, and says what is off', () => {
    expect(entry.label.startsWith(`〰️ EMA ${EMA_TRIO[0].period}, ${EMA_TRIO[1].period} and ${EMA_TRIO[2].period} on your charts`)).toBe(true);
    for (const w of ['“I like how he is looking for clustering 9ema, 21 ema and 50 ema. going up or going down... Can you add all three of these please in my charts.”',
      '🧭 SPY and QQQ strip', '🥇 Luk', 'tick 21 EMA and 50 EMA once', 'Tap a chip', 'as numbers', 'Daily EMA 9 and Daily EMA 21',
      'the flat daily 50 level stays blue', 'there is no 50, and the chart says so', 'Display only', 'UNMEASURED', 'Not advice.']) expect(entry.label, w).toContain(w);
  });

  it('NEGATIVE: no claim, no trade word, no straight double quote, and no ticker but the two of the strip', () => {
    const l = entry.label;
    expect(l).not.toMatch(/bounc|\bedges?\b|\b(?:bullish|bearish|buy|sell|signal|support held|predict\w*|likely)\b/i);
    expect(l).not.toContain('"');
    expect([...new Set(l.match(/\b[A-Z]{2,5}\b/g))].sort()).toEqual(['EMA', 'ETF', 'QQQ', 'SEPA', 'SPY']);
  });
});
