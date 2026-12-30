// ✨ 🥇 Luk · ⤵️ Undercut subtab (Ajay via Dot 2026-12-30, undercut tab spec U5). Listed once, between the 🔔 draft and the Long
// Term entry; says which sectors, what CONFIRMED does not mean and that nobody measured it. NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { LUK_UC_SUB, lukUcScope } from './lukSectorUndercuts';
import { NEW_FEATURES, isRecent } from './newFeatures';

const ID = 'luk-undercut-tab-2026-12-30';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = NEW_FEATURES.find((f) => f.id === ID)!;
const at = ids.indexOf(ID);

describe('✨ Luk ⤵️ Undercut subtab', () => {
  it('listed once, dated 2026-12-30, and its route opens the default list', () => {
    expect(ids.filter((x) => x === ID)).toHaveLength(1);
    expect(entry.addedAt).toBe('2026-12-30');
    expect(entry.route).toBe(`/chart-maps?tab=luk&sub=${LUK_UC_SUB}`);
    expect(lukUcScope(new URLSearchParams(entry.route!.split('?')[1]).get('sub'))).toBe('long');
    expect(isRecent(entry.addedAt, new Date('2026-12-31T12:00:00'))).toBe(true);
  });
  it('sits between the 🔔 draft and the Long Term entry, and splits no pinned pair', () => {
    expect(ids[at - 1]).toBe('luk-orh-alerts-draft-2026-12-30');
    expect(ids[at + 1]).toBe('common-watch-long-term-2026-12-28');
    expect(ids[ids.indexOf('luk-undercut-reclaim-2026-12-30') + 1]).toBe('ema-four-reads-2026-12-28');
    expect(ids[ids.indexOf('luk-orh-alerts-draft-2026-12-30') - 1]).toBe('luk-tier-boxes-2026-12-28');
    expect(ids[ids.indexOf('header-spy-qqq-ema-2026-12-28') - 1]).toBe('common-watch-long-term-2026-12-28');
    expect(new Set(ids).size).toBe(ids.length);
  });
  it('quotes the ask and says which sectors, which closes, what CONFIRMED is not, and that it is unmeasured', () => {
    for (const w of ['“build a distinct UNDERCUT subtab within LUK, deep-linkable”', 'Leading sectors first, then Mediocre ones (our word',
      'Lagging sectors are left out', 'their own research view', 'ahead of QQQ and its sector over 21 sessions and above its own 50 and 150 EMA',
      'a view filter, unmeasured', 'The others are one tap away', 'stored tier and its 5-session rank disagree', 'completed daily closes', 'fixed before the session',
      "only that Luk's own pullback A+ was recorded", 'It does not mean the level was reclaimed', 'will often be empty', 'not live',
      'the 1-minute read is not computed yet', 'rings nothing', 'no A+ rule, watch list or order', 'not a signal', 'UNMEASURED', 'Not advice.']) expect(entry.label, w).toContain(w);
  });
  it('NEGATIVE: past every numbered pin, and not recent once the window has passed', () => {
    expect(at).toBeGreaterThan(103);
    expect(isRecent(entry.addedAt, new Date('2027-03-01T12:00:00'))).toBe(false);
  });
  it('NEGATIVE: claims nothing, names no ticker but the index, no longer says there is no filter, has no straight double quote', () => {
    expect(entry.label).not.toMatch(/b[o]unc|\bedges?\b|\b(?:buy|sell|entry|entries)\b|predict|likely to|real[- ]time|is live|now live/i);
    expect(entry.label).not.toContain('"');
    expect(entry.label).not.toMatch(/No strength gate|you have not chosen one/);
    expect([...new Set(entry.label.match(/\b[A-Z]{2,}\b/g))].sort()).toEqual(['CONFIRMED', 'EMA', 'LUK', 'QQQ', 'UNDERCUT', 'UNMEASURED']);
  });
});
