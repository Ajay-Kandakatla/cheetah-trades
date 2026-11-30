// ✨ 🔊 Loud Mac alerts (Ajay 2026-11-30). Spec loudmac REV 2 §4 main-session. Placed past index 102, right above the 📑 VPA
// cheat-sheet entry; his words verbatim in curly quotes; the dialog + voice are "on the Mac that runs the app", the sticky
// card "in Chrome on any Mac" (REWORDED 2026-11-30 review — iOS ignores requireInteraction);
// NEGATIVES below. Pinned by scripts/contracts.mjs ("🔊 Loud Mac alerts (2026-11-30)").
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'gajjala-loud-mac-alerts-2026-11-30';
const HIS_1 = 'Add mac notifications for me on the Bull and Kiss and fly for new intraday entries..';
const HIS_2 = 'I need special attention on such stocks...';
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];

describe('✨ 🔊 Loud Mac alerts (2026-11-30)', () => {
  it('is listed once, past index 102, right above the 📑 VPA cheat-sheet entry; NEW_FEATURES[102] unchanged', () => {
    expect(at).toBeGreaterThan(102);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(f.addedAt).toBe('2026-11-30');
    expect(f.route).toBe('/chart-maps?tab=gajjala_watch');
    expect(NEW_FEATURES[at + 1].id).toBe('chart-maps-playbook-vpa-cheatsheet-2026-11-29');
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
  });

  it('quotes him in curly quotes and names the three setups, both moments and both places', () => {
    expect(f.label).toContain(`“${HIS_1}”`);
    expect(f.label).toContain(`“${HIS_2}”`);
    for (const w of ['🚩 Bull flag', '💋 Kiss & fly', '🌀 Intraday VCP', '🧠 heads-up', '🎯 A+',
      'on the Mac that runs the app the alert stays until you click it', 'a sixth closes the oldest',
      'that Mac says the ticker and trigger (09:30–20:00 ET)', 'in Chrome on any Mac the card stays until you click it',
      'Your phone alerts are unchanged.']) expect(f.label, w).toContain(w);
  });

  it('NEGATIVE: no straight double quote, never the b-word, signal or edge', () => {
    expect(f.label).not.toContain('"');
    expect(f.label).not.toMatch(/\bbounc/i);
    expect(f.label).not.toMatch(/\b(signal|edge)s?\b/i);
  });

  it('NEGATIVE: never promises "stays on screen" bare; the dialog "stays" on the Mac that runs the app, the card in Chrome on any Mac', () => {
    expect(f.label).not.toMatch(/stays on (the )?screen|until you act/i);
    const stays = [...f.label.matchAll(/stays/g)].map((m) => f.label.slice(Math.max(0, m.index! - 40), m.index!));
    expect(stays.length).toBe(2);
    expect(stays[0]).toContain('on the Mac that runs the app the alert');
    expect(stays[1]).toContain('in Chrome on any Mac the card');
  });
  it('NEGATIVE (review 2026-11-30): never says the dialog / voice come on every Mac ("on your Mac the alert")', () => {
    expect(f.label).not.toMatch(/on your Mac the alert|the Mac says|any Mac the alert|any Mac says/);
  });

  it('NEGATIVE: never says the phone gets the loud alert, and an unknown id is not listed', () => {
    expect(f.label).not.toMatch(/(iphone|phone)[^.]*(stays|says)/i);
    expect(NEW_FEATURES.findIndex((x) => x.id === `${ID}-x`)).toBe(-1);
  });
});
