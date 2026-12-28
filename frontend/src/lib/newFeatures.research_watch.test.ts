// ✨ 🔬 Research Watch List (Dot, for Ajay, 2026-12-28; research-watch spec §5.1). Listed once, directly above the 🔭 part-two
// entry (past every index pin), the ask quoted as Dot wrote it. It says what is off. NEGATIVES below: no ticker, no address, no
// claim, nothing said to be saved or imported.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';
import { TAB_META } from './chartMaps';

const ID = 'research-watch-list-2026-12-28';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = NEW_FEATURES.find((f) => f.id === ID)!;

describe('✨ 🔬 Research Watch List', () => {
  it('is listed once, dated, routed to the tab, directly above the 🔭 part-two entry; no index pin moves', () => {
    expect(ids.filter((x) => x === ID)).toHaveLength(1);
    expect([entry.addedAt, entry.route]).toEqual(['2026-12-28', '/chart-maps?tab=research_watch']);
    expect(ids.indexOf('analyst-targets-boards-overlap-2026-12-27')).toBe(ids.indexOf(ID) + 1);
    expect(ids.indexOf(ID)).toBeGreaterThan(103);
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
    expect(isRecent(entry.addedAt, new Date('2026-12-29T12:00:00'))).toBe(true);
    expect(isRecent(entry.addedAt, new Date('2027-03-01T12:00:00'))).toBe(false);
  });

  it('starts with the tab label, quotes the ask, and says what is off', () => {
    expect(entry.label.startsWith(TAB_META.research_watch.label)).toBe(true);
    for (const w of ['Dot asked, for you', '“a separate BNF-style shared Watch List that he and Dot can both use”',
      '“Pins survive daily ranking or filter changes until explicitly archived”', 'A pin stays until you archive it', 'unknown is never a pass',
      'The list starts empty', 'adding is switched off until you approve it', 'Dot cannot read it yet', 'Research / watch only',
      'nothing here is measured', 'no alert, push or order', "Outside Gajjala's playbook", 'Not advice.']) expect(entry.label, w).toContain(w);
  });

  it('NEGATIVE: no ticker, no address, no claim, no straight double quote, no word on the news claims', () => {
    const l = entry.label;
    /* Every short upper-case word, by name. A ticker added later fails here. */
    expect([...new Set(l.match(/\b[A-Z]{2,5}\b/g))].sort()).toEqual(['ADR', 'BNF', 'SEPA']);
    expect(l).not.toMatch(/[A-Za-z0-9._-]+@[A-Za-z0-9-]+\.[a-z]{2,}/);
    expect(l).not.toContain('"');
    expect(l).not.toMatch(/\bedges?\b|\bbuy\b|\bpredict|\blikely\b|news claim|yours only/i);
    for (const w of ['A' + '+', 'b' + 'ounce', 'hit' + ' rate', 'track' + ' record', 'under' + 'valued', 'Bonde' + ' score']) expect(l.toLowerCase(), w).not.toContain(w.toLowerCase());
  });
});
