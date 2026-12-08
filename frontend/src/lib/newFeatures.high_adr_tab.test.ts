// ✨ 📏 High ADR tab (Ajay 2026-12-07, high-ADR). Listed once, directly above the 🧱 Order Flow
// entry, his sentence verbatim; NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';

const ID = 'high-adr-tab-2026-12-07';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = () => NEW_FEATURES.find((f) => f.id === ID)!;

describe('✨ 📏 High ADR tab', () => {
  it('is listed once, dated 2026-12-07, routed to the tab, directly above the 🧱 Order Flow entry', () => {
    expect(ids.filter((x) => x === ID).length).toBe(1);
    expect(entry().addedAt).toBe('2026-12-07');
    expect(entry().route).toBe('/chart-maps?tab=high_adr');
    expect(ids.indexOf(ID)).toBe(ids.indexOf('orderflow-tab-2026-12-07') - 1);
    expect(isRecent(entry().addedAt, new Date('2026-12-08T12:00:00'))).toBe(true);
  });
  it('quotes his sentence verbatim and says what it is', () => {
    const l = entry().label;
    expect(l).toContain('“Can you create me a tab with high ADR next to Gajjala and gajjala watch..”');
    for (const w of ['“Sort by highest ADR”', 'widest first', 'no cards', 'ADR ≥ 4%', 'no —', '51%', '19%', 'Display only', 'Not advice']) {
      expect(l).toContain(w);
    }
  });
  it('NEGATIVE: never edge / bounce / signal, no e-mail address, no straight double quote', () => {
    const l = entry().label;
    expect(l).not.toMatch(/\bedges?\b/i);
    expect(l).not.toMatch(/bounc/i);
    expect(l).not.toMatch(/\bsignals?\b/i);
    expect(l).not.toMatch(/[A-Za-z0-9._-]+@[A-Za-z0-9-]+\.[a-z]{2,}/);
    expect(l).not.toContain('"');
  });
});
