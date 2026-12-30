// ✨ 🔔 Luk alerts (draft) (Ajay via Dot 2026-12-30): built, recording only, and it says so. NEGATIVES below: no claim that it rings.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'luk-orh-alerts-draft-2026-12-30';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = NEW_FEATURES.find((f) => f.id === ID)!;

describe('✨ 🔔 Luk alerts (draft)', () => {
  it('is listed once, dated, right after the Luk tier boxes, and splits no pinned pair', () => {
    expect(ids.filter((x) => x === ID)).toHaveLength(1);
    expect([entry.addedAt, entry.route]).toEqual(['2026-12-30', '/chart-maps?tab=luk']);
    expect(ids[ids.indexOf(ID) - 1]).toBe('luk-tier-boxes-2026-12-28');
    expect(ids[ids.indexOf('header-spy-qqq-ema-2026-12-28') - 1]).toBe('common-watch-long-term-2026-12-28');
  });

  it('quotes the ask and says what it is today', () => {
    for (const w of ['“implement LUK opening-range breakout alerts, intraday new watchlist additions, and potential A+ forming alerts”',
      'recording only since your word on 30 Dec', 'keeps its own record and rings nothing', 'about 4 minutes after its candle', 'A potential is not an A+',
      'No A+ rule, stop or order changed', 'no edge shown']) expect(entry.label, w).toContain(w);
  });

  it('NEGATIVE: never says it is live, never the banned words, no ticker', () => {
    expect(entry.label).not.toMatch(/bounc|\bfresh\b|real[- ]?time|\b(?:live|buy|sell|signal|instant\w*)\b/i);
    expect(entry.label.match(/\bedges?\b/gi)).toEqual(['edge']);
    expect(entry.label).not.toContain('"');
    expect([...new Set(entry.label.match(/\b[A-Z]{2,5}\b/g))]).toEqual(['LUK']);
  });
});
