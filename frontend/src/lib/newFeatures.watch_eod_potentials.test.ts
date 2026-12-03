// ✨ 🌙 EOD potentials mark (Ajay 2026-12-02 ~17:45 ET, spec eodpot rev 2 §4 main-session). His words verbatim; NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'gajjala-watch-eod-potentials-2026-12-02';
const HIS = ['Can you add a tag or make the potentials to watch list EOD automatically..', 'Use this space'];
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];

describe('✨ 🌙 EOD potentials mark', () => {
  it('is listed once past index 102, directly above the 📍 entry, dated and routed to 👀 Watch', () => {
    expect(at).toBeGreaterThan(102);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(NEW_FEATURES[at + 1].id).toBe('gajjala-watch-pullback-lines-2026-12-02');
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
    expect(f.addedAt).toBe('2026-12-02');
    expect(f.route).toBe('/chart-maps?tab=gajjala_watch');
  });
  it('quotes him verbatim and says it is a MARK and that 🌆 does the adding', () => {
    for (const q of HIS) expect(f.label).toContain(`“${q}”`);
    for (const w of ['🌆 does the adding', 'This adds the mark', 'the next session only', 'Owner only',
      'It adds no name, row or section to the Watch', 'Display only', 'UNMEASURED'])
      expect(f.label, w).toContain(w);
  });
  it('NEGATIVE: never claims a new auto-add, a section or a seat of its own', () => {
    const rest = f.label.replace(/“[^”]*”/g, '');
    expect(rest).not.toMatch(/\bnow adds\b|\bseats? (?:it|them|every)\b|own section|🌙 EOD potentials · /i);
  });
  it('NEGATIVE: no straight double quote, never the b-word, edge or signal, no digit outside his quote', () => {
    expect(f.label).not.toContain('"');
    expect(f.label).not.toMatch(/bounc|\bedges?\b|\bsignals?\b/i);
    expect(f.label.replace(/“[^”]*”/g, '')).not.toMatch(/[0-9]/);
  });
});
