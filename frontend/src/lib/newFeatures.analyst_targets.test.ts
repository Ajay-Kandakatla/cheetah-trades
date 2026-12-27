// ✨ 🔭 Analyst Targets tab + chip (Ajay 2026-12-27, analyst-targets spec §4 WP-8 + Appendix D). Listed once, directly above
// the 🏆 12-18 Big winners entry (past every index pin), his asks verbatim, research / watch only; NEGATIVES below. Pinned by
// scripts/contracts.mjs ("🔭 Analyst Targets (2026-12-27)").
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';
import { TAB_META } from './chartMaps';

const ID = 'analyst-targets-tab-2026-12-27';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = () => NEW_FEATURES.find((f) => f.id === ID)!;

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

  it('starts with the tab label, quotes his asks verbatim, and says what is unknown and what is owed', () => {
    const l = entry().label;
    expect(l.startsWith(`${TAB_META.analyst_targets.label} tab`)).toBe(true);
    for (const w of [
      '“get me a list of stocks that have high analyst rating vs they are not per analyst rating yet? create a tab for me in chart maps like Gajjala”',
      '“Also to explosive growth and High BETA and BNF and all the other tabs add the actual analyst rating.”',
      '“MAKE SURE they have bonde sales check mark”', '“Add a bonde score as a column”',
      'Research / watch only', 'nothing here is measured', 'names whose split basis we could not check are listed apart',
      "the latest action is one firm's", 'target coverage is unknown', "this app's own 0–100 Sales Confidence", 'not been shown to rank returns',
      '16 more boards owed', '👀 Watch List', '📈 Antonacci', "Outside Gajjala's playbook", 'no alert, push or order', 'Not advice.',
    ]) expect(l, w).toContain(w);
  });

  it('NEGATIVE: no banned word, no claim, no word on the owner-only report line, no study figure, no e-mail, no straight double quote', () => {
    const l = entry().label;
    for (const w of ['A' + '+', 'intrin' + 'sic', 'fair' + ' value', 'under' + 'valued', 'che' + 'ap', 'barg' + 'ain', 'hit' + ' rate',
      'track' + ' record', 'will' + ' reach', 'b' + 'ounce', 'like' + 'ly', 'confirmed' + ' split', 'consensus' + ' action', 'f' + 'ud',
      '24.98', '22.96', '38.81', '46.92', '16.71']) {
      expect(l.toLowerCase(), w).not.toContain(w.toLowerCase());
    }
    expect(l).not.toMatch(/\bedges?\b|\bbuy\b|\bpredict/i);
    expect(l).not.toMatch(/(current|fresh) (target|consensus|section)/i);
    expect(l).not.toMatch(/[A-Za-z0-9._-]+@[A-Za-z0-9-]+\.[a-z]{2,}/);
    expect(l).not.toContain('"');
  });
});
