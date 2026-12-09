// ✨ ✅ All rules met cleans itself (Ajay 2026-12-09: G0 "Next morning", G1 "Leave Watch entirely").
// APPENDED last, his sentence verbatim in curly quotes, says it never moves a name to ⛔🩳🔒; NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';

const ID = 'watch-allrules-broken-leave-2026-12-09';
const HIS = '“clean up the all rules met ones the break the rules”';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = () => NEW_FEATURES.find((f) => f.id === ID)!;

describe('✨ ✅ All rules met cleanup', () => {
  it('is listed once, LAST, dated 2026-12-09, routed to 👀 Watch, recent on the day', () => {
    expect(ids.filter((x) => x === ID).length).toBe(1);
    expect(ids[ids.length - 1]).toBe(ID);
    expect(entry().addedAt).toBe('2026-12-09');
    expect(entry().route).toBe('/chart-maps?tab=gajjala_watch');
    expect(isRecent('2026-12-09', new Date('2026-12-09T15:00:00'))).toBe(true);
  });
  it('quotes him and both of his answers verbatim', () => {
    for (const w of [HIS, '“Next morning”', '“Leave Watch entirely”']) expect(entry().label).toContain(w);
  });
  it('says all day, next session, comes back, and display only', () => {
    for (const w of ['all day', 'next session', 'comes back', 'Display only', 'Not advice']) expect(entry().label).toContain(w);
  });
  it('NEGATIVE: never says bounce, never promises a trade or a push, ids stay unique', () => {
    expect(entry().label.toLowerCase()).not.toContain('bounce');
    expect(entry().label).toContain('no alert, push, gate or trade changed');
    expect(new Set(ids).size).toBe(ids.length);
  });
});
