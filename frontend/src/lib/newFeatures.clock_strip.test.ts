// ✨ ⏰ ET clock + time-window tag (Ajay 2026-12-09, spec ggclock rev 2 §4 main-session).
// APPENDED last (index 0 is pinned by newFeatures.clean_alerts.test.ts), his sentence verbatim in curly quotes,
// says share of burst starts beside its share of the clock — not a win rate; NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';

const ID = 'gajjala-clock-strip-2026-12-09';
const HIS = '“we have done some ideal time for trading can you add that some where on the page to show clock and may be like an indicator or tag to show our ideal time and percentage of winenrs”';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = () => NEW_FEATURES.find((f) => f.id === ID)!;

describe('✨ ⏰ clock strip', () => {
  it('is listed once, second-to-last (the 12-09 ✅ cleanup appended after it), dated 2026-12-09, routed to 🚩 Gajjala, recent on the day', () => {
    expect(ids.filter((x) => x === ID).length).toBe(1);
    expect(ids[ids.length - 2]).toBe(ID);
    expect(ids[ids.length - 1]).toBe('watch-allrules-broken-leave-2026-12-09');
    expect(entry().addedAt).toBe('2026-12-09');
    expect(entry().route).toBe('/chart-maps?tab=gajjala');
    expect(isRecent(entry().addedAt, new Date('2026-12-09T12:00:00'))).toBe(true);
  });
  it('quotes him verbatim and says what it is', () => {
    const l = entry().label;
    expect(l).toContain(HIS);
    for (const w of ['ET clock + time-window tag', 'share of burst starts beside its share of the clock, not a win rate',
      'UNMEASURED', 'Display only', 'Not advice']) {
      expect(l).toContain(w);
    }
  });
  it('NEGATIVE: index 0 is not this entry; ids stay unique', () => {
    expect(ids[0]).not.toBe(ID);
    expect(new Set(ids).size).toBe(ids.length);
  });
  it('NEGATIVE: outside his quote never always-on / bounce / win rate / ideal; no typed percent; no e-mail; no straight double quote', () => {
    const l = entry().label;
    const rest = l.replace(HIS, '');
    expect(rest).not.toMatch(/always-on/i);
    expect(rest).not.toMatch(/bounc/i);
    expect(rest).not.toMatch(/(?<!not a )win rate/i);
    expect(rest).not.toMatch(/winners win|win %/i);
    expect(rest).not.toMatch(/ideal/i);
    expect(rest).not.toMatch(/\d+(\.\d+)?\s*%/);
    expect(l).not.toMatch(/[A-Za-z0-9._-]+@[A-Za-z0-9-]+\.[a-z]{2,}/);
    expect(l).not.toContain('"');
  });
  it('NEGATIVE: not recent a month and more later', () => {
    expect(isRecent(entry().addedAt, new Date('2027-01-20T12:00:00'))).toBe(false);
  });
});
