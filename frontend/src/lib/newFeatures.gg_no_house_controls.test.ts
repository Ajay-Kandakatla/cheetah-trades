// ✨ 🧹 Gajjala tabs without the house ℹ️ Rules / 🎯 Enterable controls (Ajay 2026-11-28). Placed directly above the 🚩
// cards 5-min entry, his words verbatim in curly quotes, plain words, display only; NEGATIVES below. Pinned by
// scripts/contracts.mjs ("🚩 Gajjala tabs: no house Rules / 🎯 (2026-11-28)").
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';
import { GG_FAMILY_TABS } from './chartMaps';

const ID = 'gajjala-tabs-no-house-controls-2026-11-28';
const HIS = 'remove these enterable and rules things from Gajjalas';
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];

describe('✨ 🧹 Gajjala tabs: no house Rules / 🎯', () => {
  it('is listed once, dated, routed to 🚩 Gajjala, directly above the 🚩 cards 5-min entry, past every index pin', () => {
    expect(at).toBeGreaterThan(102);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(f.addedAt).toBe('2026-11-28');
    expect(f.route).toBe('/chart-maps?tab=gajjala');
    expect(NEW_FEATURES[at + 1].id).toBe('gajjala-cards-5m-only-2026-11-28');
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
  });
  it('quotes him verbatim in curly quotes', () => {
    expect(f.label).toContain(`“${HIS}”`);
  });
  it('names every Gajjala page it covers and says what stays, true to GG_FAMILY_TABS', () => {
    for (const w of ['ℹ️ Rules', '🎯 Enterable only', "🚩 Gajjala's", '👀 Watch', '🧪 Audited', '🎬 Replays',
      'hides nothing', 'kept for the other tabs', 'zone boards', '🥇 Luk', 'Display only']) {
      expect(f.label, w).toContain(w);
    }
    for (const t of ['gajjala', 'gajjala_audited', 'gajjala_watch', 'replays']) expect(GG_FAMILY_TABS).toContain(t);
  });
  it('NEGATIVE: no straight double quote, never the b-word, signal or edge; never claims an alert / push change', () => {
    expect(f.label).not.toContain('"');
    const l = f.label.toLowerCase();
    expect(l).not.toMatch(/\bbounc/);
    expect(l).not.toMatch(/\bsignals?\b/);
    expect(l).not.toMatch(/\bedges?\b/);
    expect(l).not.toMatch(/\bpush(es)? you\b|\balerts? you\b/);
    expect(GG_FAMILY_TABS).not.toContain('luk');
  });
  it('NEGATIVE: an unknown id is not listed', () => {
    expect(NEW_FEATURES.findIndex((x) => x.id === `${ID}-x`)).toBe(-1);
  });
});
