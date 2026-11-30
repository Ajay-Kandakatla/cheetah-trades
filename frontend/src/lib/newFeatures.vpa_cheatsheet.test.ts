// ✨ 📑 VPA cheat sheet (Ajay 2026-11-29). Both his messages verbatim in curly quotes; display only; NEGATIVES below.
// Pinned by scripts/contracts.mjs ("📑 VPA cheat sheet (2026-11-29)").
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'chart-maps-playbook-vpa-cheatsheet-2026-11-29';
const A = 'Also Can you create a cheat sheet off sell off and Buying and put the images on next to the videos here? like I wanna see the candles adn volume here in the excamples. Same for Selling off too';
const B = 'So on thie table I wanna see what the Candle is like and volume is like';
const C = 'Can you add some write up on the left here on what happening here with Sellers and Buyers? Like a narrative?';
const STORY = ' Each row also tells the story on the left — what the sellers and the buyers are doing, what it means, and what to watch next — you said: “' + C + '”.';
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
  it('2026-11-29 story: ends with the appended sentence and his third message verbatim; everything before is kept', () => {
    expect(f.label.endsWith(STORY)).toBe(true);
    expect(f.label).toContain(`“${C}”`);
    const head = f.label.slice(0, f.label.length - STORY.length);
    expect(head.endsWith('Display only — not a signal. UNMEASURED.')).toBe(true);
    expect(head.startsWith('📑 VPA cheat sheet beside the videos — you said: “')).toBe(true);
    expect(f.label.split(`“${C}”`).length - 1).toBe(1);
  });
  it('NEGATIVE: a label missing the story sentence or with his words reworded fails', () => {
    const cut = f.label.slice(0, f.label.length - STORY.length);
    expect(cut.endsWith(STORY)).toBe(false);
    expect(f.label.replace('what happening here', 'what is happening here')).not.toContain(`“${C}”`);
  });
});
