// ✨ 🎯 POC tracker (Ajay 2026-11-28). Placed right above the 👀 Watch ⋯ drawer entry, his words verbatim.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';
import { GG_POC_SUB, GG_SUBS } from './gajjala';

const ID = 'gajjala-poc-tracker-2026-11-28';
const HIS = 'Create a new tab for POC and track it please.. Just to check if POC is actually working out... Track them on the SI tab stocks only..';
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];

describe('✨ 🎯 POC tracker', () => {
  it('is listed once, dated, routed to the 🎯 sub, right above the 👀 drawer entry, past every index pin', () => {
    expect(at).toBeGreaterThan(102);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(f.addedAt).toBe('2026-11-28');
    expect(f.route).toBe(`/chart-maps?tab=gajjala&sub=${GG_POC_SUB}`);
    expect(GG_SUBS.some((s) => s.key === GG_POC_SUB)).toBe(true);
    expect(NEW_FEATURES[at + 1].id).toBe('gajjala-watch-drawer-unsquish-2026-11-28');
  });
  it('quotes his words verbatim and says what it is and what it is not', () => {
    expect(f.label).toContain(`“${HIS}”`);
    for (const w of ['right after 🩳 High SI', 'same name-days', 'middle of the prior day', 'another 🩳 name', 'at least 20 names and 20 days',
      'too few names or days', '20:15 ET', 'not part of Gajjala', 'Display and record only', 'UNMEASURED. Not advice.']) {
      expect(f.label, w).toContain(w);
    }
  });
  it('NEGATIVE: no straight double quote, never the b-word, signal or edge, never claims a push, alert or gate', () => {
    expect(f.label).not.toContain('"');
    const l = f.label.toLowerCase();
    expect(l).not.toMatch(/\bbounc/);
    expect(l).not.toMatch(/\b(signal|edge)s?\b/);
    expect(l).not.toMatch(/\b(new push|new alert|gate changed|pushes you)\b/);
    expect(l).not.toMatch(/\b(works|predicts|proven)\b/);
    expect(NEW_FEATURES.findIndex((x) => x.id === `${ID}-x`)).toBe(-1);
  });
});
