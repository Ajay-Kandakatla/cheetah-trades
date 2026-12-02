// ✨ 📊 📋 All strategies — highest volume from the open on top (Ajay 2026-12-02). His words verbatim; NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'chart-maps-gajjala-all-table-volume-sort-2026-12-02';
const HIS = ['I need the top list by volume here', 'Highest volume traded from open is what I want to be on top'];
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];

describe('✨ 📊 All strategies volume sort', () => {
  it('is listed once, dated and routed to 🚩 Gajjala', () => {
    expect(at).toBeGreaterThan(100);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(f.addedAt).toBe('2026-12-02');
    expect(f.route).toBe('/chart-maps?tab=gajjala');
  });
  it('quotes him verbatim and says what it does', () => {
    for (const h of HIS) expect(f.label).toContain(`“${h}”`);
    for (const w of ['since 09:30', 'pre-market not counted', 'Display order only: no alert, rule or push changed.', 'UNMEASURED'])
      expect(f.label, w).toContain(w);
  });
  it('NEGATIVE: no straight double quote, never the b-word, signal or edge', () => {
    expect(f.label).not.toContain('"');
    expect(f.label).not.toMatch(/bounc|\bedges?\b|\bsignals?\b/i);
  });
});
