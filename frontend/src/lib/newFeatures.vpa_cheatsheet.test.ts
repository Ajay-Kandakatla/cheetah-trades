// ✨ 📑 VPA cheat sheet (Ajay 2026-11-29). Both his messages verbatim in curly quotes; display only; NEGATIVES below.
// Pinned by scripts/contracts.mjs ("📑 VPA cheat sheet (2026-11-29)").
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'chart-maps-playbook-vpa-cheatsheet-2026-11-29';
const A = 'Also Can you create a cheat sheet off sell off and Buying and put the images on next to the videos here? like I wanna see the candles adn volume here in the excamples. Same for Selling off too';
const B = 'So on thie table I wanna see what the Candle is like and volume is like';
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];

describe('✨ 📑 VPA cheat sheet', () => {
  it('is listed once past every index pin, dated, routed to 📚 Playbook learning', () => {
    expect(at).toBeGreaterThan(102);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(f.addedAt).toBe('2026-11-29');
    expect(f.route).toBe('/chart-maps?tab=replays&playbook=1');
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
  });
  it('quotes both messages verbatim and says what it is', () => {
    expect(f.label).toContain(`“${A}”`);
    expect(f.label).toContain(`“${B}”`);
    for (const w of ['📚 Playbook learning', 'sketch', 'Only you see it.', 'UNMEASURED', 'not a signal']) expect(f.label, w).toContain(w);
  });
  it('NEGATIVE: no straight double quote, never the b-word or edge; a label without his words fails the matcher', () => {
    expect(f.label).not.toContain('"');
    expect(f.label).not.toMatch(/bounc|\bedges?\b/i);
    expect(f.label.replace(`“${B}”`, '')).not.toContain(`“${B}”`);
  });
});
