// ✨ 📊 Watch volume profile (Ajay 2026-11-29), rewritten the same day after: “Ignore the delta..I have to learn that
// concept for now I will stick with Gajjals.. Just do the volume profile”. Both his quotes verbatim in curly quotes, the
// numbers from the engine constants, display only; NEGATIVES below (no buy / sell / delta / approximation / green / red
// in OUR words — his quotes are excluded, they are his). Pinned by scripts/contracts.mjs ("📊 Watch volume profile
// (2026-11-29)").
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';
import { GGW_VP_MAX_ROWS, GGW_VPROFILE_WORDS } from './ggwVProfile';

const ID = 'gajjala-watch-volume-profile-2026-11-29';
const HIS = 'Can you draw me a volume profile with Delta please on our charts in watch list from Previous day market open to current please? Like the one on Trading view';
const HIS2 = 'Ignore the delta..I have to learn that concept for now I will stick with Gajjals.. Just do the volume profile';
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];
/** The label with his curly-quoted words cut out — what WE wrote. */
const ours = () => f.label.replace(/“[^”]*”/g, '“”');

describe('✨ 📊 Watch volume profile', () => {
  it('is listed once, past index 100, dated and routed to 👀 Watch', () => {
    expect(at).toBeGreaterThan(100);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(f.addedAt).toBe('2026-11-29');
    expect(f.route).toBe('/chart-maps?tab=gajjala_watch');
  });
  it('quotes him verbatim — both asks — and says what it is', () => {
    expect(f.label).toContain(`“${HIS}”`);
    expect(f.label).toContain(`“${HIS2}”`);
    expect(f.label.indexOf(HIS)).toBeLessThan(f.label.indexOf(HIS2));
    for (const w of [`${GGW_VP_MAX_ROWS} rows`, '70% value area', '09:30 open', 'one bar per price row', 'gold line is the POC',
      'stretches to fit', `“${GGW_VPROFILE_WORDS.label}”`, 'Display only: no alert, rule or push changed.',
      "🔴 Outside Gajjala's playbook.", 'UNMEASURED']) expect(f.label, w).toContain(w);
  });
  it('NEGATIVE our words never say buy / sell / delta / approximation / order-flow / green / red', () => {
    expect(ours()).not.toMatch(/\b(delta|buy(s|ing|ers?)?|sell(s|ing|ers?)?|approximation|order-flow|green|red)\b/i);
    // the cut works: his second quote DOES say delta, so the raw label matches and ours() does not
    expect(f.label).toMatch(/\bdelta\b/i);
  });
  it('NEGATIVE: no straight double quote, never the b-word, signal or edge', () => {
    expect(f.label).not.toContain('"');
    expect(f.label).not.toMatch(/bounc|\bedges?\b|\bsignals?\b/i);
  });
});
