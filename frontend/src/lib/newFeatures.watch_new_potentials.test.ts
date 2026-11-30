// ✨ 🆕 New potentials on top of 👀 Watch (Ajay 2026-11-30). Spec loudmac REV 2 §4 main-session. Placed past index 102,
// directly above the 🔊 entry; his words verbatim in curly quotes; the words match the shipped newpot rules (🎯 only when
// the A+ alert rang, NEWPOT_APLUS_LINGER_MIN = 15, ✓ comes back on a later break, 🚫 left out); NEGATIVES below.
// Pinned by scripts/contracts.mjs ("🆕 Watch new potentials (2026-11-30)").
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'gajjala-watch-new-potentials-2026-11-30';
const HIS = 'I might be missing them focused on my list already';
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];

describe('✨ 🆕 Watch new potentials (2026-11-30)', () => {
  it('is listed once, past index 102, directly above the 🔊 entry; NEW_FEATURES[102] unchanged', () => {
    expect(at).toBeGreaterThan(102);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(f.addedAt).toBe('2026-11-30');
    expect(f.route).toBe('/chart-maps?tab=gajjala_watch');
    expect(NEW_FEATURES[at + 1].id).toBe('gajjala-loud-mac-alerts-2026-11-30');
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
  });

  it('quotes him in curly quotes and says what the strip does, as shipped', () => {
    expect(f.label).toContain(`“${HIS}”`);
    for (const w of ['Bull flag, Kiss & fly or Intraday VCP that rang today', 'sits above your list', 'ring time, trigger and stop',
      'until it stops being a potential', '✓ hides one for today (it comes back if its A+ breaks later)',
      'it stays 15 minutes, with 🎯 when the A+ alert rang, then leaves', '🚫 names are left out.',
      'Display only: no alert, rule or push changed.']) expect(f.label, w).toContain(w);
  });

  it('NEGATIVE: no straight double quote, never the b-word, signal or edge', () => {
    expect(f.label).not.toContain('"');
    expect(f.label).not.toMatch(/\bbounc/i);
    expect(f.label).not.toMatch(/\b(signal|edge)s?\b/i);
  });

  it('NEGATIVE: never says ✓ clears for good or that every break shows 🎯', () => {
    expect(f.label).not.toMatch(/✓ clears/);
    expect(f.label).not.toMatch(/shows 🎯 for/);
    expect(NEW_FEATURES.findIndex((x) => x.id === `${ID}-x`)).toBe(-1);
  });
});
