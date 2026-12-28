// ✨ 🔭 Analyst Targets tab + chip (Ajay 2026-12-27, analyst-targets spec §4 WP-8 + Appendix D). Listed once, directly above
// the 🏆 12-18 Big winners entry (past every index pin), his asks verbatim, research / watch only; NEGATIVES below. Pinned by
// scripts/contracts.mjs ("🔭 Analyst Targets (2026-12-27)").
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';
import { TAB_META } from './chartMaps';

const ID = 'analyst-targets-tab-2026-12-27';
const ID2 = 'analyst-targets-boards-overlap-2026-12-27';      // the follow-up build, directly above it
const ids = NEW_FEATURES.map((f) => f.id);
const entry = (id = ID) => NEW_FEATURES.find((f) => f.id === id)!;

describe('✨ 🔭 Analyst Targets', () => {
  it('is listed once, dated, routed to the tab, directly above 🏆 Big winners; no index pin moves', () => {
    expect(ids.filter((x) => x === ID)).toHaveLength(1);
    expect(entry().addedAt).toBe('2026-12-27');
    expect(entry().route).toBe('/chart-maps?tab=analyst_targets');
    expect(ids.indexOf('sepa-big-winners-2026-12-18')).toBe(ids.indexOf(ID) + 1);
    expect(ids.indexOf(ID)).toBeGreaterThan(103);
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
    expect(isRecent(entry().addedAt, new Date('2026-12-28T12:00:00'))).toBe(true);
    expect(isRecent(entry().addedAt, new Date('2027-03-01T12:00:00'))).toBe(false);
  });

  it('starts with the tab label, quotes his asks verbatim, and says what is unknown', () => {
    const l = entry().label;
    expect(l.startsWith(`${TAB_META.analyst_targets.label} tab`)).toBe(true);
    for (const w of [
      '“get me a list of stocks that have high analyst rating vs they are not per analyst rating yet? create a tab for me in chart maps like Gajjala”',
      '“Also to explosive growth and High BETA and BNF and all the other tabs add the actual analyst rating.”',
      '“MAKE SURE they have bonde sales check mark”', '“Add a bonde score as a column”',
      'Research / watch only', 'nothing here is measured', 'names with a split or a gap in the split record are listed apart', "no name's split basis is proven",      // follow-up spec §3.6
      "the latest action is one firm's", 'target coverage is unknown', "this app's own 0–100 Sales Confidence", 'not been shown to rank returns',
      "Outside Gajjala's playbook", 'no alert, push or order', 'Not advice.',
    ]) expect(l, w).toContain(w);
    expect(l, 'nothing is owed any more').not.toMatch(/boards owed/);
  });

  it('part two is listed once, directly above the first entry, and names the 16 boards, the paging and the overlap', () => {
    expect(ids.filter((x) => x === ID2)).toHaveLength(1);
    expect(ids.indexOf(ID)).toBe(ids.indexOf(ID2) + 1);
    expect(ids.indexOf(ID2)).toBeGreaterThan(103);
    expect([entry(ID2).addedAt, entry(ID2).route]).toEqual(['2026-12-27', '/chart-maps?tab=analyst_targets']);
    const l = entry(ID2).label;
    expect(l.startsWith(TAB_META.analyst_targets.label)).toBe(true);
    for (const w of ['“the owed 16 boards”', '“paging”', '“a configurable research-only filter on the Analyst Targets/High ADR overlap”',
      'Session', '9 EMA', 'My holdings', 'Bonde', 'Support Levels', 'Signals', 'POTUS', 'Overnight', 'Long Term', 'Hottest', 'Hot Pullback',
      'GnT', 'Oversold', 'High ADR', 'Filings', 'Catalysts', '🔭 no data: unknown, not a low rating', 'one list at a time', 'no name is cut',
      'undecided, never a pass', "no name's split basis is proven", 'business-risk facts on record', 'an empty record does not show that a risk is absent',
      'not on 👀 Watch List or 📈 Antonacci yet', 'Research / watch only', 'nothing here is measured', "Outside Gajjala's playbook", 'Not advice.']) {
      expect(l, w).toContain(w);
    }
  });

  it.each([ID, ID2])('NEGATIVE: %s: no banned word, no claim, no word on the owner-only block, no study figure, no e-mail, no straight double quote', (id) => {
    const l = entry(id).label;
    for (const w of ['A' + '+', 'intrin' + 'sic', 'fair' + ' value', 'under' + 'valued', 'che' + 'ap', 'barg' + 'ain', 'hit' + ' rate',
      'track' + ' record', 'will' + ' reach', 'b' + 'ounce', 'like' + 'ly', 'confirmed' + ' split', 'consensus' + ' action', 'f' + 'ud',
      '24.98', '22.96', '38.81', '46.92', '16.71']) {
      expect(l.toLowerCase(), w).not.toContain(w.toLowerCase());
    }
    expect(l).not.toMatch(/\bedges?\b|\bbuy\b|\bpredict/i);
    expect(l).not.toMatch(/(current|fresh) (target|consensus|section)/i);
    expect(l).not.toMatch(/[A-Za-z0-9._-]+@[A-Za-z0-9-]+\.[a-z]{2,}/);
    expect(l).not.toContain('"');
    expect(l).not.toMatch(/split (basis )?check|checked (split|name)|basis checked/i);      // follow-up spec §3.6
    expect(l).not.toMatch(/news claim|yours only/i);
  });
});
