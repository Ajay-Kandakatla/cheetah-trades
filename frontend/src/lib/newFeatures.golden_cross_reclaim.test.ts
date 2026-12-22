// ✨ 📈 "Reclaiming 200 MA" box on the Golden Cross tab (Ajay 2026-12-21, spec gc_reclaim rev 2 §3.6 / §4.3 F1-F4).
// Listed once, right below the 12-18 SEPA charts entry and right above the 12-19 DM entry (no index or neighbour pin
// moves); his ask verbatim; the tab label is TAB_META's; no count, no ticker typed. NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';
import { TAB_META } from './chartMaps';
import { GC_TAB } from './goldenCross';

const ID = 'chart-maps-golden-cross-reclaim-2026-12-21';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = NEW_FEATURES.find((f) => f.id === ID)!;
const at = ids.indexOf(ID);

describe('✨ Golden Cross reclaim — F1 listing', () => {
  it('listed once, dated 2026-12-21, routed to the tab, recent the next day', () => {
    expect(ids.filter((x) => x === ID).length).toBe(1);
    expect(entry.addedAt).toBe('2026-12-21');
    expect(entry.route).toBe('/chart-maps?tab=' + GC_TAB);
    expect(isRecent(entry.addedAt, new Date('2026-12-22T12:00:00'))).toBe(true);
  });
  it('NEGATIVE: not recent once the window has passed', () => {
    expect(isRecent(entry.addedAt, new Date('2027-03-01T12:00:00'))).toBe(false);
  });
});

describe('✨ Golden Cross reclaim — F2 placement', () => {
  it('between the 12-18 SEPA charts entry and the 12-19 DM entry; past every index pin; ids unique', () => {
    expect(ids.indexOf('sepa-card-charts-2026-12-18')).toBe(at - 1);
    expect(ids.indexOf('chart-maps-dm-next-in-line-2026-12-19')).toBe(at + 1);
    expect(at).toBeGreaterThan(102);
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
    expect(NEW_FEATURES[103].id).toBe('gajjala-past-aplus-volume-profile-2026-12-15');
    expect(new Set(ids).size).toBe(ids.length);
  });
});

describe('✨ Golden Cross reclaim — F3 words', () => {
  it('starts with the tab label and holds his ask verbatim, the box words, default off, the honest lines', () => {
    expect(entry.label.startsWith(TAB_META.golden_cross.label)).toBe(true);
    for (const w of [
      '“In the golder cross just give am filter that says reclaiming 200 MA”',
      '“Reclaiming 200 MA”', '“MACD above zero”', 'It starts unticked', 'show all', 'Not measured',
      "Outside Gajjala's playbook", 'Display only', 'no alert, push or order', 'Not advice',
    ]) expect(entry.label, w).toContain(w);
  });
});

describe('✨ Golden Cross reclaim — F4 negatives', () => {
  it('NEGATIVE: no count typed — the only digits are 200', () => {
    expect(entry.label.replace(/200/g, '')).not.toMatch(/\d/);
  });
  it('NEGATIVE: no ticker, no straight double quote', () => {
    for (const t of ['SMPL', 'NXPI', 'BXP']) expect(entry.label, t).not.toContain(t);
    expect(entry.label).not.toContain('"');
  });
  it('NEGATIVE: never b-word / because / edge / predict', () => {
    expect(entry.label).not.toMatch(/b[o]unc|because|rebound|poised|predict|expected to|likely to/i);
    expect(entry.label).not.toMatch(/\bedges?\b/i);
  });
  it('NEGATIVE: does not claim the box starts ticked or that a reclaim is a buy', () => {
    expect(entry.label).not.toMatch(/on by default|starts on|starts ticked|buy signal|entry signal/i);
  });
});
