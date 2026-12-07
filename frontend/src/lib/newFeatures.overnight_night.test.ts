// ✨ 🌙 Overnight quotes + 👀 Watch night bars (Ajay 2026-12-06, spec overnight_fix rev 2 §4.5 main-session). His words
// verbatim; NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'overnight-quotes-watch-night-2026-12-06';
const HIS = ['Over night trading is enabled in US from tonight.. So Massive must be providing current date too for us..',
  "I am talking about Gajjala's watch list", 'fix those bugs..'];
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];
const ours = () => f.label.replace(/“[^”]*”/g, '');

describe('✨ 🌙 Overnight quotes + 👀 Watch night bars', () => {
  it('is listed once past index 102, directly above the 📋 12-03 entry, dated and routed to 👀 Watch', () => {
    expect(at).toBeGreaterThan(102);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(NEW_FEATURES[at + 1].id).toBe('gajjala-all-table-one-row-per-name-2026-12-03');
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
    expect(f.addedAt).toBe('2026-12-06');
    expect(f.route).toBe('/chart-maps?tab=gajjala_watch');
  });
  it('quotes him verbatim and names both fixes and the display-only promise', () => {
    for (const q of HIS) expect(f.label).toContain(`“${q}”`);
    for (const w of ['★ Watchlist', '🌙 overnight', 'no more $0.00', "👀 Gajjala's Watch", '🌙 chip', '🔀', 'no %',
      'starts the night view by itself', 'Display only', 'ring no alert', 'seat nothing', 'volume count', 'UNMEASURED'])
      expect(f.label, w).toContain(w);
  });
  it('NEGATIVE: never types the refresh cadence or a lag (served from constants, spec [C4])', () => {
    expect(ours()).not.toMatch(/\b60\b|seconds?|minutes? behind|~\s*\d/i);
  });
  it('NEGATIVE: never claims StockTwits as a source, an alert, a seat or a trade', () => {
    expect(ours()).not.toMatch(/stocktwits|blue ocean/i);
    expect(ours()).not.toMatch(/\bnow (?:rings|alerts|pushes|seats|trades)\b|\bbuy\b|\bsell\b/i);
  });
  it('NEGATIVE: no straight double quote, never the b-word, edge or signal', () => {
    expect(f.label).not.toContain('"');
    expect(f.label).not.toMatch(/bounc|\bedges?\b|\bsignals?\b/i);
  });
});
