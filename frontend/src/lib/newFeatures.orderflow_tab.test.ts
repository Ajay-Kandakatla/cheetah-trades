// ✨ 🧱 Order Flow tab (Ajay 2026-12-07, spec orderflow_tab rev 2). Listed once, directly above the 📊 TV-profile
// entry, his sentence verbatim; NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';

const ID = 'orderflow-tab-2026-12-07';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = () => NEW_FEATURES.find((f) => f.id === ID)!;

describe('✨ 🧱 Order Flow tab', () => {
  it('is listed once, dated 2026-12-07, routed to the tab, directly above the 📊 TV-profile entry', () => {
    expect(ids.filter((x) => x === ID).length).toBe(1);
    expect(entry().addedAt).toBe('2026-12-07');
    expect(entry().route).toBe('/chart-maps?tab=order_flow');
    expect(ids.indexOf(ID)).toBe(ids.indexOf('tv-volume-profile-2026-12-07') - 1);
    expect(isRecent(entry().addedAt, new Date('2026-12-08T12:00:00'))).toBe(true);
  });
  it('quotes his sentence verbatim and says what it is', () => {
    const l = entry().label;
    expect(l).toContain('“I am just finding an alternative way so we should be good just built it”');
    for (const w of ['👀 Watch names', 'untouched wall', 'only while the tab is open', 'free book slots', 'nothing is stored', 'Display only', 'UNMEASURED', 'Not advice']) {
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
