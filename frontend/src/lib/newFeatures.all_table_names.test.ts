import { describe, it, expect } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

describe('✨ 📋 one row per name (2026-12-03)', () => {
  const e = NEW_FEATURES.find((f) => f.id === 'gajjala-all-table-one-row-per-name-2026-12-03');
  it('is listed once, dated, routed to the 🚩 tab', () => {
    expect(e).toBeTruthy();
    expect(NEW_FEATURES.filter((f) => f.id === e!.id)).toHaveLength(1);
    expect(e!.addedAt).toBe('2026-12-03');
    expect(e!.route).toBe('/chart-maps?tab=gajjala');
  });
  it('quotes him and says display only; NEGATIVE: never "bounce", never a guessed time', () => {
    expect(e!.label).toContain('consolidate them');
    expect(e!.label).toContain('Display only');
    expect(e!.label.toLowerCase()).not.toContain('bounce');
    expect(e!.label).toContain('never a guessed one');
  });
});
