// ✨ 📊 Watch volume profile refresh button (Ajay 2026-12-02). His words verbatim; NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'gajjala-watch-vprofile-refresh-2026-12-02';
const HIS = [
  'The new build you are doing can you make it on demand to re calculate for newly added Stock from Zeonddo live..',
  'So I can refresh it if the volume profile is stale like the rules button give me a volume profile button. at the bottom',
];
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];

describe('✨ 📊 Watch volume profile refresh', () => {
  it('is listed once, dated and routed to 👀 Watch', () => {
    expect(at).toBeGreaterThan(100);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(f.addedAt).toBe('2026-12-02');
    expect(f.route).toBe('/chart-maps?tab=gajjala_watch');
  });
  it('quotes him verbatim and says what it does', () => {
    for (const h of HIS) expect(f.label).toContain(`“${h}”`);
    for (const w of ['📊 Volume profile', 'Display only: no alert, rule or push changed.', "🔴 Outside Gajjala's playbook.", 'UNMEASURED'])
      expect(f.label, w).toContain(w);
  });
  it('NEGATIVE: no straight double quote, never the b-word, signal or edge', () => {
    expect(f.label).not.toContain('"');
    expect(f.label).not.toMatch(/bounc|\bedges?\b|\bsignals?\b/i);
  });
});
