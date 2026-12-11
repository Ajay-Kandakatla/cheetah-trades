// ✨ 📊 room for the volume profile on the TV chart (Ajay 2026-12-10, spec tvvp2 rev 2 §3.4). Listed once, directly above
// the 🇯🇵 BNF 12-10 entry (no index pin moves), his sentence verbatim; NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';

const ID = 'tv-volume-profile-room-2026-12-10';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = () => NEW_FEATURES.find((f) => f.id === ID)!;

describe('✨ 📊 room for the volume profile on the TV chart', () => {
  it('is listed once, dated 2026-12-10, routed to 👀 Watch, directly above the 🇯🇵 BNF 12-10 entry', () => {
    expect(ids.filter((x) => x === ID).length).toBe(1);
    expect(entry().addedAt).toBe('2026-12-10');
    expect(entry().route).toBe('/chart-maps?tab=gajjala_watch');
    expect(ids.indexOf(ID)).toBe(ids.indexOf('bnf-scan-now-2026-12-10') - 1);
    expect(isRecent(entry().addedAt, new Date('2026-12-11T12:00:00'))).toBe(true);
  });
  it('NEGATIVE: moves no index pin — the 🔕 clean-alerts entry stays first', () => {
    expect(NEW_FEATURES[0].id).toBe('gajjala-clean-alerts-2026-11-24');
    expect(NEW_FEATURES[0].id).not.toBe(ID);
    expect(ids.indexOf(ID)).toBeGreaterThan(102);
  });
  it('quotes his sentence verbatim and says what it is', () => {
    const l = entry().label;
    expect(l).toContain('“also can you add back volume profile to watch list please”');
    for (const w of ['📊 tick', 'right of the last candle', 'as wide as the profile', 'gold POC line', 'value-area lines',
      'House chart', 'untick 📊 for full-width candles', 'Display only', 'Outside Gajjala', 'UNMEASURED', 'Not advice']) {
      expect(l).toContain(w);
    }
  });
  it('NEGATIVE: never edge / bounce / signal / delta / a net number / easy to see, no e-mail address, no straight double quote', () => {
    const l = entry().label;
    expect(l).not.toMatch(/\bedges?\b/i);
    expect(l).not.toMatch(/bounc/i);
    expect(l).not.toMatch(/\bsignals?\b/i);
    expect(l).not.toMatch(/\bdelta\b/i);
    expect(l).not.toMatch(/\bnet\b/i);
    expect(l).not.toMatch(/easy to see/i);
    expect(l).not.toMatch(/[A-Za-z0-9._-]+@[A-Za-z0-9-]+\.[a-z]{2,}/);
    expect(l).not.toContain('"');
  });
});
