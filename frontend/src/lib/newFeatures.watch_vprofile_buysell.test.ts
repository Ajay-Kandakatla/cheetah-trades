// ✨ 📊 Watch volume profile buy / sell back (Ajay 2026-11-30 + 2026-12-01). His words verbatim; NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'gajjala-watch-vprofile-buy-sell-2026-12-01';
const HIS = [
  'On volume profile can we show buy vs sell at that level?',
  'ok anyway for us to differentiate and also tell sellers vs buyers with green and red on the charts?',
];
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];

describe('✨ 📊 Watch volume profile buy / sell', () => {
  it('is listed once, dated and routed to 👀 Watch', () => {
    expect(at).toBeGreaterThan(100);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(f.addedAt).toBe('2026-12-01');
    expect(f.route).toBe('/chart-maps?tab=gajjala_watch');
  });
  it('quotes him verbatim and says it is an approximation', () => {
    for (const h of HIS) expect(f.label).toContain(`“${h}”`);
    for (const w of ['approximation from 1-minute bars', 'not true order-flow delta', 'Display only: no alert, rule or push changed.',
      "🔴 Outside Gajjala's playbook.", 'UNMEASURED']) expect(f.label, w).toContain(w);
  });
  it('NEGATIVE: no straight double quote, never the b-word, signal or edge', () => {
    expect(f.label).not.toContain('"');
    expect(f.label).not.toMatch(/bounc|\bedges?\b|\bsignals?\b/i);
  });
});
