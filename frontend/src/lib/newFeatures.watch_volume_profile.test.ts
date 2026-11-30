// ✨ 📊 Watch volume profile with delta (Ajay 2026-11-29). His words verbatim in curly quotes, the numbers from the engine
// constants, display only; NEGATIVES below. Pinned by scripts/contracts.mjs ("📊 Watch volume profile (2026-11-29)").
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'gajjala-watch-volume-profile-2026-11-29';
const HIS = 'Can you draw me a volume profile with Delta please on our charts in watch list from Previous day market open to current please? Like the one on Trading view';
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];

describe('✨ 📊 Watch volume profile', () => {
  it('is listed once, past index 100, dated and routed to 👀 Watch', () => {
    expect(at).toBeGreaterThan(100);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(f.addedAt).toBe('2026-11-29');
    expect(f.route).toBe('/chart-maps?tab=gajjala_watch');
  });
  it('quotes him verbatim and says what it is', () => {
    expect(f.label).toContain(`“${HIS}”`);
    for (const w of ['40 rows', '70% value area', '09:30', 'approximation from 1-minute bars', 'not true order-flow delta',
      'Display only: no alert, rule or push changed.', "🔴 Outside Gajjala's playbook.", 'UNMEASURED']) expect(f.label, w).toContain(w);
  });
  it('NEGATIVE: no straight double quote, never the b-word, signal or edge', () => {
    expect(f.label).not.toContain('"');
    expect(f.label).not.toMatch(/bounc|\bedges?\b|\bsignals?\b/i);
  });
});
