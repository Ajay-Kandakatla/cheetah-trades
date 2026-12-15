// ✨ 📊 Volume profile on 🅰️ Past A+ (Ajay 2026-12-15). His words verbatim; NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';
import { TAB_META } from './chartMaps';
import { GGW_VPROFILE_WORDS } from './ggwVProfile';

const ID = 'gajjala-past-aplus-volume-profile-2026-12-15';
const HIS = 'Can I get volume profile in past A+ too please default on on all the charts';
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];

describe('✨ 📊 Volume profile on 🅰️ Past A+', () => {
  it('is listed once, dated and routed to 🅰️ Past A+', () => {
    expect(at).toBeGreaterThan(100);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(f.addedAt).toBe('2026-12-15');
    expect(f.route).toBe('/chart-maps?tab=gajjala_aplus');
  });
  it('sits on top of the 12-15 group — no NEW_FEATURES[n] pin moves', () => {
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
    expect(at).toBe(103);
    expect(NEW_FEATURES[at + 1].id).toBe('watch-all-cards-live-2026-12-15');
  });
  it('quotes him verbatim and names the tab and the menu item by their served labels', () => {
    expect(f.label).toContain(`“${HIS}”`);
    expect(f.label).toContain(TAB_META.gajjala_aplus.label);
    expect(f.label).toContain(GGW_VPROFILE_WORDS.label);
  });
  it('says its own tick, on by default, and the honest words', () => {
    for (const w of ['its own tick in the 5-min ▾ menu', 'on by default', 'leaves the Watch', 'approximation from 1-minute bars',
      'Display only: no alert, rule or push changed.', "🔴 Outside Gajjala's playbook.", 'UNMEASURED'])
      expect(f.label, w).toContain(w);
  });
  it('says where no profile is drawn (HIS CALL 1 and 3)', () => {
    expect(f.label).toContain('left the Watch today');
    expect(f.label).toContain('small cards');
  });
  it('NEGATIVE: no straight double quote, never the b-word, signal or edge, never claims a measure', () => {
    expect(f.label).not.toContain('"');
    expect(f.label).not.toMatch(/bounc|\bedges?\b|\bsignals?\b/i);
    expect(f.label).not.toMatch(/\bwin rate\b|\bexpectancy\b|\bbacktest/i);
  });
  it('NEGATIVE: not the 👀 Watch entry — its own id and route', () => {
    expect(f.route).not.toBe('/chart-maps?tab=gajjala_watch');
    expect(NEW_FEATURES.find((x) => x.id === 'gajjala-watch-volume-profile-2026-11-29')?.route).toBe('/chart-maps?tab=gajjala_watch');
  });
});
