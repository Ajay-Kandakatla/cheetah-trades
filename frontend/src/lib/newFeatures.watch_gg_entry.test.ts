// ✨ 🎯 GG's own entry on the 👀 Watch card (Ajay 2026-12-02, spec ggentry rev 2 §4.6). His words verbatim; NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'gajjala-watch-gg-entry-2026-12-02';
const HIS = ['Show me GG based entry atleast', 'So I stay away'];
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];

describe('✨ 🎯 GG entry on the Watch card', () => {
  it('is listed once past index 102, directly above the 📊 📋 entry, dated and routed to 👀 Watch', () => {
    expect(at).toBeGreaterThan(102);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(NEW_FEATURES[at + 1].id).toBe('chart-maps-gajjala-all-table-volume-sort-2026-12-02');
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
    expect(f.addedAt).toBe('2026-12-02');
    expect(f.route).toBe('/chart-maps?tab=gajjala_watch');
  });
  it('quotes him verbatim and says what it does', () => {
    for (const h of HIS) expect(f.label).toContain(`“${h}”`);
    for (const w of ['the same numbers as its 🚩 card', '“GG entry”', '“GG trigger”', 'a level to watch, not an entry',
      '“under GG\'s stop”', 'A name with no 🚩 read looks exactly as before.',
      'Display only: no alert, order, rule or sort reads it.', 'UNMEASURED'])
      expect(f.label, w).toContain(w);
  });
  it('NEGATIVE: no straight double quote, no digit outside his quote, never the b-word, signal, edge or buy', () => {
    expect(f.label).not.toContain('"');
    expect(f.label.replace(/“[^”]*”/g, '')).not.toMatch(/\d/);
    expect(f.label).not.toMatch(/bounc|\bedges?\b|\bsignals?\b|\bbuy\b/i);
  });
  it('NEGATIVE: an entry look is never promised for a broken or partial read', () => {
    expect(f.label).not.toMatch(/partial[^.]*green/i);
    expect(f.label).toContain('a break with a rule missed stays grey');
  });
});
