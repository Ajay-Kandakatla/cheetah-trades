// ✨ 👀 Watch chip tap scrolls to the card (Ajay 2026-11-30). His words and his pick verbatim in curly quotes; the plain
// words match the shipped behaviour (GajjalaWatchBoard.tsx jumpTo → joinFocus: outlined, a hidden name shown again, no
// hiding, × unchanged). Placed past index 102, directly above the 🌆 entry; NEGATIVES below. Pinned by
// scripts/contracts.mjs ("👀 chip tap scrolls (2026-11-30)").
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'gajjala-watch-chip-scroll-2026-11-30';
const HIS = 'When I click on these I need to you to scroll to them... to that card';
const PICK = 'Tap = scroll; drop hiding';
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];

describe('✨ 👀 Watch chip tap scrolls (2026-11-30)', () => {
  it('is listed once, past index 102, directly above the 🌆 entry; NEW_FEATURES[102] unchanged', () => {
    expect(at).toBeGreaterThan(102);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(f.addedAt).toBe('2026-11-30');
    expect(f.route).toBe('/chart-maps?tab=gajjala_watch');
    expect(NEW_FEATURES[at + 1].id).toBe('gajjala-watch-eod-seats-2026-11-30');
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
    expect(new Set(NEW_FEATURES.map((x) => x.id)).size).toBe(NEW_FEATURES.length);
  });

  it('quotes him and his pick in curly quotes', () => {
    expect(f.label).toContain(`“${HIS}”`);
    expect(f.label).toContain(`“${PICK}”`);
  });

  it('says what the tap does, as shipped', () => {
    for (const w of ['Tapping a ticker chip on 👀 Watch takes you to that card and outlines it.',
      'A name you had hidden comes back', 'Chips no longer hide names.', '× still removes a name']) {
      expect(f.label, w).toContain(w);
    }
  });

  it('NEGATIVE: no straight double quote, never the b-word, signal or edge', () => {
    expect(f.label).not.toContain('"');
    expect(f.label).not.toMatch(/\bbounc/i);
    expect(f.label).not.toMatch(/\b(signal|edge)s?\b/i);
  });

  it('NEGATIVE: never tells him a tap hides or shows/hides a name', () => {
    expect(f.label).not.toMatch(/show\/hide/i);
    expect(f.label).not.toMatch(/\btap (a ticker )?(to )?hides?\b/i);
  });

  it('NEGATIVE: the old 2026-11-16 entry is kept and now says the tap scrolls', () => {
    const old = NEW_FEATURES.find((x) => x.id === 'chart-maps-gajjala-watch-toggle-tickers-2026-11-16');
    expect(old).toBeDefined();
    expect(old!.label).toContain('(since 2026-11-30 a tap scrolls to the card instead)');
  });

  it('NEGATIVE: an unknown id is not listed', () => {
    expect(NEW_FEATURES.findIndex((x) => x.id === `${ID}-x`)).toBe(-1);
    expect(NEW_FEATURES.findIndex((x) => x.id === 'gajjala-watch-chip-scroll')).toBe(-1);
  });
});
