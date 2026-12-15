// 🅰️ Past A+ trim + rename (Ajay 2026-12-15 "yes"). The tab label, the ⌘K row and the ✨ entry. The 🥇 trim itself is
// served (backend chart_maps/luk/aplus_rows.py KEEP_SESSIONS, pinned in test_luk_aplus_trim_2026_12_15.py).
import { describe, expect, it } from 'vitest';
import { TAB_META } from './chartMaps';
import { NEW_FEATURES } from './newFeatures';
import { EXTRA_ENTRIES as NAV_ENTRIES } from './navSearch';

const ID = 'past-aplus-trim-rename-2026-12-15';

describe('🅰️ Past A+ — renamed, 🥇 trimmed (2026-12-15)', () => {
  it('the tab is named "🅰️ Past A+"', () => {
    expect(TAB_META.gajjala_aplus.label).toBe('\u{1F170}️ Past A+');
  });
  it('NEGATIVE: the old name is gone from the tab label and the ⌘K row', () => {
    expect(TAB_META.gajjala_aplus.label).not.toContain("Gajjala's");
    const row = NAV_ENTRIES.find((e) => e.to === '/chart-maps?tab=gajjala_aplus');
    expect(row?.label).toBe('Chart Maps ▸ 🅰️ Past A+');
    expect(row?.label).not.toContain("Gajjala's A+");
  });
  it('⌘K still finds it by the old words and by Luk', () => {
    const row = NAV_ENTRIES.find((e) => e.to === '/chart-maps?tab=gajjala_aplus');
    expect(row?.keywords).toEqual(expect.arrayContaining(["gajjala's a+", 'luk a+', 'past a+']));
  });
  it('the ✨ entry quotes his questions, says 3 sessions and 🚩 untouched', () => {
    const f = NEW_FEATURES.find((x) => x.id === ID);
    expect(f).toBeDefined();
    expect(f!.addedAt).toBe('2026-12-15');
    expect(f!.route).toBe('/chart-maps?tab=gajjala_aplus');
    expect(f!.label).toContain('Should I trim it to only the last few sessions?');
    expect(f!.label).toContain('last 3 market sessions');
    expect(f!.label).toContain('keep the full 10-session window');
    expect(f!.label).not.toMatch(/bounc/i);
  });
});
