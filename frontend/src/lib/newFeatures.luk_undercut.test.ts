// ✨ 🥇 Luk undercut / reclaim (Ajay via Dot 2026-12-30, luk undercut spec S1). Listed once, right below the Watch List entry and
// above the EMA-reads / tier-box ones; says it is off, what it does not cover and that nobody measured it. NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';

const ID = 'luk-undercut-reclaim-2026-12-30';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = NEW_FEATURES.find((f) => f.id === ID)!;
const at = ids.indexOf(ID);

describe('✨ Luk undercut / reclaim', () => {
  it('listed once, dated 2026-12-30, routed to the Luk tab, recent the next day', () => {
    expect(ids.filter((x) => x === ID)).toHaveLength(1);
    expect(entry.addedAt).toBe('2026-12-30');
    expect(entry.route).toBe('/chart-maps?tab=luk');
    expect(isRecent(entry.addedAt, new Date('2026-12-31T12:00:00'))).toBe(true);
  });
  it('sits between the Watch List entry and the EMA reads; ids stay unique', () => {
    // on the release line Ajay's Watch List entry (PR 58) sits between the two
    expect(['common-watch-2026-12-26', 'watch-mine-rich-2026-12-29']).toContain(ids[at - 1]);
    expect(ids[at + 1]).toBe('ema-four-reads-2026-12-28');
    expect(new Set(ids).size).toBe(ids.length);
  });
  it('quotes the ask and says what it is, what it is not and that it is off', () => {
    for (const w of ['“add undercut and reclaim alerts on the persistent Luk strong-stock watchlist”', 'switched off until you say so',
      'needs the background reader rebuilt', 'Undercut · reclaim: off', 'not the full Hot Sectors / high-beta list', 'Golden Cross', 'for research',
      'daily read', 'intraday read only where the bars are already loaded', 'minutes behind', 'rings nothing', 'no A+ rule, watch list or order',
      'not a signal', 'UNMEASURED', 'Not advice.']) expect(entry.label, w).toContain(w);
  });
  it('NEGATIVE: not first, and not recent once the window has passed', () => {
    expect(at).toBeGreaterThan(0);
    expect(isRecent(entry.addedAt, new Date('2027-03-01T12:00:00'))).toBe(false);
  });
  it('NEGATIVE: claims nothing, names no ticker, has no straight double quote', () => {
    expect(entry.label).not.toMatch(/b[o]unc|\bedges?\b|\bbuy\b|\bsell\b|predict|likely to|real[- ]time|is live|now live/i);
    expect(entry.label).not.toMatch(/\b(?:CHWY|GPGI|MDLN|RKT|AMTM|PLNT|DOO|TNGX)\b/);
    expect(entry.label).not.toContain('"');
  });
});
