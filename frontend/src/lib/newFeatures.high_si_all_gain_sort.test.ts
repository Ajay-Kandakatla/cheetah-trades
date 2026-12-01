// ✨ 🩳 High SI all cards + gain order (Ajay 2026-11-30). Spec sisort rev 2 §4 main-session. Placed past index 102,
// directly above the 🌆 entry (newest on top); his words verbatim in curly quotes; the words match the shipped code
// (GGC_ALL_SUBS / ggcSubLayoutKey on the FE, high_si.gain_order before closeout_order, broker_bottom after the cut);
// NEGATIVES below. Pinned by scripts/contracts.mjs ("🩳 High SI all cards + gain order (2026-11-30)").
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'gajjala-high-si-all-cards-gain-sort-2026-11-30';
const HIS_1 = 'Can you show all cards on SI tab please by deafult no filter view for # of cards..';
const HIS_2 = 'Also sort them my percentage gain in a day or over night the most gained one currently in the day..';
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];

describe('✨ 🩳 High SI all cards + gain order (2026-11-30)', () => {
  it('is listed once, past index 102, directly above the 🌆 entry; NEW_FEATURES[102] and the 🌆 / 🆕 pins unchanged', () => {
    expect(at).toBeGreaterThan(102);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(f.addedAt).toBe('2026-11-30');
    expect(f.route).toBe('/chart-maps?tab=gajjala&sub=high_si');
    expect(NEW_FEATURES[at + 1].id).toBe('gajjala-watch-chip-scroll-2026-11-30');  // REBASED 2026-11-30: the 👀 chip-scroll entry landed first, between this and 🌆
    expect(NEW_FEATURES[at + 2].id).toBe('gajjala-watch-eod-seats-2026-11-30');  // REBASED 2026-11-30
    expect(NEW_FEATURES[at + 3].id).toBe('gajjala-watch-new-potentials-2026-11-30');
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
    expect(NEW_FEATURES.findIndex((x) => x.id === 'gajjala-high-si-sub-2026-11-23')).toBeLessThan(14);
    expect(new Set(NEW_FEATURES.map((x) => x.id)).size).toBe(NEW_FEATURES.length);
  });

  it('quotes him in curly quotes, both messages', () => {
    expect(f.label).toContain(`“${HIS_1}”`);
    expect(f.label).toContain(`“${HIS_2}”`);
  });

  it('says what ships: All by default, 1/2/4/9 kept for 🩳, live % biggest first, 🔒 first, 🚫 last, no price last', () => {
    for (const w of ['The 🩳 tab now opens on All: every card on one page that you scroll, with no pager',
      '1 · 2 · 4 · 9 per screen are still there beside All, and the pick you make is remembered for 🩳 alone',
      "ordered by today's % gain at the live price",
      'premarket or after-hours counting, against the prior regular close — biggest first',
      'The 🔒 Reg SHO close-out names you asked to lift on 11-24 stay first',
      '🚫 names stay last.',
      'A name with no price today, or whose split took effect today, goes last with no %.',
      'Display order only', 'UNMEASURED']) expect(f.label, w).toContain(w);
  });

  it('NEGATIVE: no straight double quote, never the b-word, signal or edge', () => {
    expect(f.label).not.toContain('"');
    expect(f.label).not.toMatch(/\bbounc/i);
    expect(f.label).not.toMatch(/\b(signal|edge)s?\b/i);
  });

  it('NEGATIVE: promises no per-screen count, no ring, and never says gain beats the 🔒 lift', () => {
    expect(f.label).not.toMatch(/\b\d+ cards\b/i);
    expect(f.label).not.toMatch(/\bfits? \d+/i);
    expect(f.label).not.toMatch(/\b(rings|alerts?) your phone\b/i);
    expect(f.label).not.toMatch(/gain (first )?(above|over|before) (the )?🔒/i);
    expect(f.label).not.toMatch(/🔒[^.]*(no longer|now after|moved below)/i);
  });

  it('NEGATIVE: an unknown or truncated id is not listed', () => {
    expect(NEW_FEATURES.findIndex((x) => x.id === `${ID}-x`)).toBe(-1);
    expect(NEW_FEATURES.findIndex((x) => x.id === 'gajjala-high-si-all-cards-gain-sort')).toBe(-1);
  });
});
