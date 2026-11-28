// ✨ 🚩 Gajjala cards 5-min only (Ajay 2026-11-28). Placed directly above the 🎯 POC tracker entry (spec gg5m C7), his
// two messages verbatim in curly quotes, plain words, display only; NEGATIVES below. Pinned by scripts/contracts.mjs
// ("🚩 cards 5-min only (2026-11-28)").
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';
import { GGC_WATCH_DEFAULT_ON, GGC_OWN_FRAME_ON } from './gajjalaCardView';
import { GGW_FRAMES_WORDS } from './ggwFrames';

const ID = 'gajjala-cards-5m-only-2026-11-28';
const HIS = [
  'I want 5 mins only charts here too like Watch..',
  'Make the same checkboxs in expand for other times but default view should be exact same as Watch list pretty much in all Gajjalas',
];
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];

describe('✨ 🚩 Gajjala cards 5-min only', () => {
  it('is listed once, dated, routed to 🚩 Gajjala, directly above the 🎯 POC entry and past every index pin', () => {
    expect(at).toBeGreaterThan(102);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(f.addedAt).toBe('2026-11-28');
    expect(f.route).toBe('/chart-maps?tab=gajjala');
    expect(NEW_FEATURES[at + 1].id).toBe('gajjala-poc-tracker-2026-11-28');
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
  });
  it('quotes both of his messages in curly quotes', () => {
    for (const q of HIS) expect(f.label).toContain(`“${q}”`);
  });
  it('says what changed in plain words, true to the constants', () => {
    for (const w of ['one 5-minute chart', '5-min ▾', 'inside ⤢', 'one frame always stays on', 'remembered in this browser',
      'separate from the Watch', 'average-volume line is off', '➖ Fade', '15-min chart', 'A+',
      'The Watch layout is the default again', 'tap 👀 Watch layout to go back to the small cards', 'Display only: no alert, rule or push changed.']) {
      expect(f.label, w).toContain(w);
    }
    expect(f.label).toContain(GGW_FRAMES_WORDS.volAvg);
    expect(GGC_WATCH_DEFAULT_ON).toBe(true);
    expect(GGC_OWN_FRAME_ON).toBe(true);
  });
  it('NEGATIVE: no straight double quote, never the b-word, signal or edge, never claims a push or an alert', () => {
    expect(f.label).not.toContain('"');
    const l = f.label.toLowerCase();
    expect(l).not.toMatch(/\bbounc/);
    expect(l).not.toMatch(/\bsignals?\b/);
    expect(l).not.toMatch(/\bedges?\b/);
    expect(l).not.toMatch(/\brings? your phone\b|\bpush(es)? you\b|\balerts? you\b/);
    expect(l).not.toContain('three charts per card');
  });
  it('NEGATIVE: an unknown id is not listed; the old 👀 5-min ✨ entry is untouched and still listed once', () => {
    expect(NEW_FEATURES.findIndex((x) => x.id === `${ID}-x`)).toBe(-1);
    expect(NEW_FEATURES.filter((x) => x.id === 'gajjala-watch-5m-grid-2026-11-27').length).toBe(1);
  });
});
