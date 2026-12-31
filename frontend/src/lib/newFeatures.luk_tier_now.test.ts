// ✨ 🥇 Luk tiers: the price of today beside the dated daily close (Ajay via Dot 2026-12-30). Listed once, in the only slot that
// splits no pinned pair; says what is stored, what "Now" means, what is not shown and that nobody measured it. NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';

const ID = 'luk-tier-freshness-2026-12-30';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = NEW_FEATURES.find((f) => f.id === ID)!;
const at = ids.indexOf(ID);

describe('✨ Luk tier freshness', () => {
  it('listed once, dated 2026-12-30, and its route opens the 🥇 Luk tab', () => {
    expect(ids.filter((x) => x === ID)).toHaveLength(1);
    expect(entry.addedAt).toBe('2026-12-30');
    expect(entry.route).toBe('/chart-maps?tab=luk');
    expect(isRecent(entry.addedAt, new Date('2026-12-31T12:00:00'))).toBe(true);
  });
  it('sits between the four EMA reads and the tier boxes, and splits no pinned pair', () => {
    expect(ids[at - 1]).toBe('ema-four-reads-2026-12-28');
    expect(ids[at + 1]).toBe('luk-tier-boxes-2026-12-28');
    expect(ids[ids.indexOf('luk-undercut-reclaim-2026-12-30') + 1]).toBe('ema-four-reads-2026-12-28');
    expect(ids[ids.indexOf('luk-orh-alerts-draft-2026-12-30') - 1]).toBe('luk-tier-boxes-2026-12-28');
    expect(new Set(ids).size).toBe(ids.length);
  });
  it('quotes the ask and says what is stored, what is missing and that it is unmeasured', () => {
    for (const w of ['“Preserve completed daily tier/prior close as dated historical, show separate cached/WS current price + RTH VWAP, timestamp”',
      'now carries its date', 'stored prices, each with its own time', 'trigger and stop, unchanged', '“Now” is said only of a print on the open live stream',
      'Stale, not read, no print and unavailable', 'near stays off until you give a percent', 'no intraday sector momentum is stored',
      'No new request to a data provider and no new subscription', 'about every 5 minutes', 'Display only', 'no tier, alert or order', 'UNMEASURED',
      'Not advice.']) expect(entry.label, w).toContain(w);
  });
  it('NEGATIVE: past every numbered pin, and not recent once the window has passed', () => {
    expect(at).toBeGreaterThan(103);
    expect(isRecent(entry.addedAt, new Date('2027-03-01T12:00:00'))).toBe(false);
  });
  it('NEGATIVE: claims nothing, names no ticker, has no straight double quote', () => {
    expect(entry.label).not.toMatch(/b[o]unc|\bedges?\b|\b(?:buy|sell|entry|entries)\b|predict|likely to|real[- ]time|is live|now live|by the second/i);
    expect(entry.label).not.toContain('"');
    expect([...new Set(entry.label.match(/\b[A-Z]{2,}\b/g))].sort()).toEqual(['RTH', 'UNMEASURED', 'VWAP', 'WS']);
  });
});
