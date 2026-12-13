// ✨ 🇸🇪 Qullamaggie tab (Ajay 2026-12-13, qulla spec §4 M1 main-session). Listed once, directly above the 12-10 📊 volume
// profile entry (newest on top, past every index pin — the ✨-at-index-0 trap, spec §6 #25, avoided: no NEW_FEATURES[n]
// pin moves); his words verbatim; outside Gajjala, NOT MEASURED, display only. NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';
import { TAB_META } from './chartMaps';

const TAB = 'qullamaggie-tab-2026-12-13';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = (id: string) => NEW_FEATURES.find((f) => f.id === id)!;

describe('✨ the 🇸🇪 entry — placement', () => {
  it('listed once, dated 2026-12-13, directly above the 12-10 📊 entry, past index 102; NEW_FEATURES[0] and [102] unchanged', () => {
    expect(ids.filter((x) => x === TAB).length).toBe(1);
    expect(ids.indexOf('tv-volume-profile-room-2026-12-10')).toBe(ids.indexOf(TAB) + 1);
    expect(ids.indexOf(TAB)).toBeGreaterThan(102);
    expect(NEW_FEATURES[0].id).toBe('gajjala-clean-alerts-2026-11-24');
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
    expect(entry(TAB).addedAt).toBe('2026-12-13');
    expect(isRecent(entry(TAB).addedAt, new Date('2026-12-14T12:00:00'))).toBe(true);
  });
});

describe('✨ 🇸🇪 Qullamaggie tab', () => {
  it('routes to the tab and quotes both asks verbatim; names what he sees; outside Gajjala, NOT MEASURED, display only', () => {
    const t = entry(TAB);
    expect(t.route).toBe('/chart-maps?tab=qullamaggie');
    expect(t.label.startsWith(TAB_META.qullamaggie.label)).toBe(true);
    expect(t.label).toContain('“Once done can you implement Quallmaggies strategy please”');
    expect(t.label).toContain('“I need his setup with scanners and watch list and find stocks like he does and find other pages where his strategies are mentioned”');
    for (const w of ['1-, 3- and 6-month gainers', 'EP gappers', '5-day gainer and loser lists', 'watchlist',
      'breakout shape', 'his plan on the card', "Outside Gajjala's playbook", 'NOT MEASURED', 'Display only', 'Not advice']) {
      expect(t.label, w).toContain(w);
    }
  });
  it('NEGATIVE: no typed floor (the $-volume / ADR / gap / top-% floors are served), never edge / b-word / will / predict, no ★, no straight double quote', () => {
    const l = entry(TAB).label;
    for (const n of ['$10M', '$20M', '10,000,000', '5%', '6%', '10%', 'top 2%', '50 names']) expect(l, n).not.toContain(n);
    expect(l).not.toMatch(/\bedges?\b/i);
    expect(l).not.toMatch(/bounc|rebound|poised|predict|expected to|likely to|will reverse|\bmeasured edge/i);
    expect(l).not.toMatch(/[★☆]/);
    expect(l).not.toContain('"');
  });
});
