// ✨ 🌆 Watch end-of-session seats (Ajay 2026-11-30). Spec onwatch rev 2 §4 main-session. Placed past index 102, directly
// above the 🆕 entry (newest on top); his words verbatim in curly quotes; the words match the shipped eodwatch rules (the
// three groups demand / top / intact, judged once at the first 👀 minute of the next session, kept 2 sessions, × blocks the
// session and the next, never rings); NEGATIVES below. Pinned by scripts/contracts.mjs ("🌆 Watch end-of-session seats
// (2026-11-30)").
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'gajjala-watch-eod-seats-2026-11-30';
const HIS_1 = 'From toda, I would like you to add EOD high demand ones in to watch list... Which has a very good price acction at the end of session, Like AEHL was yesterday..';
const HIS_2 = "Don't add it as a separate tab but bake them in to watch list.. Its just a criteraia..";
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];

describe('✨ 🌆 Watch end-of-session seats (2026-11-30)', () => {
  it('is listed once, past index 102, directly above the 🆕 entry; NEW_FEATURES[102] and the 🆕 at+1 pin unchanged', () => {
    expect(at).toBeGreaterThan(102);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(f.addedAt).toBe('2026-11-30');
    expect(f.route).toBe('/chart-maps?tab=gajjala_watch');
    expect(NEW_FEATURES[at + 1].id).toBe('gajjala-watch-new-potentials-2026-11-30');
    expect(NEW_FEATURES[at + 2].id).toBe('gajjala-loud-mac-alerts-2026-11-30');
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
    expect(new Set(NEW_FEATURES.map((x) => x.id)).size).toBe(NEW_FEATURES.length);
  });

  it('quotes him in curly quotes, both messages', () => {
    expect(f.label).toContain(`“${HIS_1}”`);
    expect(f.label).toContain(`“${HIS_2}”`);
  });

  it('says what the seats do, as shipped (three groups, 04:01, 🤖 rows, 🌆 chip, two sessions, ×, never rings)', () => {
    for (const w of ['At the first 👀 minute of the next session (04:01 ET) the last session is judged once',
      "from Gajjala's stored reads",
      'your 🌙 K10 after-hours list at the last after-hours pass',
      "the top 10% of that session's Gajjala scanner names by the last after-hours read and still above the close",
      'a 🌀 Intraday VCP, ➖ Horizontal Fade or 🎾 Reversal Squeeze is still a potential at the end of the session',
      'a tile among your 🤖 rows with a 🌆 chip', 'stays for that session and the next',
      '× removes it, and it is not seated again for that session or the next',
      'Your own names and 🚫 names are never seated.', 'No new tab or section.',
      'Display only: it never rings', 'UNMEASURED.']) expect(f.label, w).toContain(w);
  });

  it('NEGATIVE: no straight double quote, never the b-word, signal or edge', () => {
    expect(f.label).not.toContain('"');
    expect(f.label).not.toMatch(/\bbounc/i);
    expect(f.label).not.toMatch(/\b(signal|edge)s?\b/i);
  });

  it('NEGATIVE: never promises a push, a separate tab, or the overnight scan (rev 1)', () => {
    expect(f.label).not.toMatch(/\b(rings|alerts?) your phone\b/i);
    expect(f.label).not.toMatch(/\bnew (tab|section|strip)\b(?! or section\.)/i);
    expect(f.label).not.toMatch(/20:00|03:50|overnight scan/i);
  });

  it('NEGATIVE: an unknown id is not listed', () => {
    expect(NEW_FEATURES.findIndex((x) => x.id === `${ID}-x`)).toBe(-1);
    expect(NEW_FEATURES.findIndex((x) => x.id === 'gajjala-watch-eod-seats')).toBe(-1);
  });
});
