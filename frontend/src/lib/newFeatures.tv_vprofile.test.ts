// ✨ 📊 volume profile on the TV chart (Ajay 2026-12-07, spec tvvp). Listed once, directly above the 🚦 QQQ entry,
// his sentence verbatim; NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';

const ID = 'tv-volume-profile-2026-12-07';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = () => NEW_FEATURES.find((f) => f.id === ID)!;

describe('✨ 📊 volume profile on the TV chart', () => {
  it('is listed once, dated 2026-12-07, routed to 👀 Watch, directly above the 🚦 QQQ entry', () => {
    expect(ids.filter((x) => x === ID).length).toBe(1);
    expect(entry().addedAt).toBe('2026-12-07');
    expect(entry().route).toBe('/chart-maps?tab=gajjala_watch');
    expect(ids.indexOf(ID)).toBe(ids.indexOf('orderflow-qqq-flow-read-2026-12-07') - 1);
    expect(isRecent(entry().addedAt, new Date('2026-12-08T12:00:00'))).toBe(true);
  });
  it('quotes his sentence verbatim and says what it is', () => {
    const l = entry().label;
    expect(l).toContain('“Also anyway to see volume profile from our Trading view chart?”');
    for (const w of ['same 📊 profile', 'buyers green and sellers red', 'value-area', '📊 tick', 'Not on the 🚩 board cards', 'Display only', 'UNMEASURED', 'Not advice']) {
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
