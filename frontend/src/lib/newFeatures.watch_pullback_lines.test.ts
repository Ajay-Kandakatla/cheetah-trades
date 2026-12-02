// ✨ 📍 Pullback lines (Ajay 2026-12-02, spec pblines rev 5 §4.8). His words verbatim; NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'gajjala-watch-pullback-lines-2026-12-02';
const HIS = 'Can you add a new logic to add good potential entry lines on these watch lists.. Like after pull backs like now line vs Better entries based on the AMD or ICT type of logic please';
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];

describe('✨ 📍 Pullback lines', () => {
  it('is listed once past index 102, directly above the 🎯 GG entry, dated and routed to 👀 Watch', () => {
    expect(at).toBeGreaterThan(102);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(NEW_FEATURES[at + 1].id).toBe('gajjala-watch-gg-entry-2026-12-02');
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
    expect(f.addedAt).toBe('2026-12-02');
    expect(f.route).toBe('/chart-maps?tab=gajjala_watch');
  });
  it('quotes him verbatim and says what it is', () => {
    expect(f.label).toContain(`“${HIS}”`);
    for (const w of ['FVG / AMD', 'on by default', 'untick ▾ 📍', '🔴 outside Gajjala\'s playbook',
      'not proven better than GG\'s entry', 'display only', 'UNMEASURED'])
      expect(f.label, w).toContain(w);
  });
  it('NEGATIVE: no straight double quote, never the b-word, edge or signal', () => {
    expect(f.label).not.toContain('"');
    expect(f.label).not.toMatch(/bounc|\bedges?\b|\bsignals?\b/i);
  });
  it('NEGATIVE: "better" only inside his quote or "not proven better"', () => {
    const rest = f.label.replace(/“[^”]*”/g, '').replace(/not proven better/g, '');
    expect(rest).not.toMatch(/better/i);
  });
});
