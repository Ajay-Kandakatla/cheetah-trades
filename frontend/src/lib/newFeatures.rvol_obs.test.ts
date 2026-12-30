// Relative-volume observations (Ajay 2026-12-30, spec rvol rev 2, package A5). Listed once, directly after the BNF universe
// entry and past every index pin; his words verbatim; it says what is off. NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';

const ID = 'rvol-observations-2026-12-30';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = () => NEW_FEATURES.find((f) => f.id === ID)!;

describe('the relative-volume entry', () => {
  it('is listed once, dated 2026-12-30, routed to the BNF tab, directly after the BNF universe entry', () => {
    expect(ids.filter((x) => x === ID).length).toBe(1);
    expect(entry().addedAt).toBe('2026-12-30');
    expect(entry().route).toBe('/chart-maps?tab=bnf_dip');
    expect(ids[ids.indexOf(ID) - 1]).toBe('bnf-independent-universe-2026-12-29');
    expect(isRecent(entry().addedAt, new Date('2026-12-31T12:00:00'))).toBe(true);
  });
  it('moved nothing: it sits past every index pin, and the last entry is still the last', () => {
    expect(ids.indexOf(ID)).toBeGreaterThan(103);
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
    expect(ids[ids.length - 1]).toBe('watch-allrules-broken-leave-2026-12-09');
  });
  it('quotes both asks verbatim and names the three boards', () => {
    const l = entry().label;
    expect(l).toContain('“show current RVOL, prior session RVOL and delta, threshold cross and turnover, with reversal vs selling context”');
    expect(l).toContain('“include ALL current Explosive Growth board stocks”');
    for (const w of ['BNF 25-day dip', 'Oversold', 'Explosive Growth']) expect(l).toContain(w);
  });
  it('says what is off and what it is not', () => {
    const l = entry().label;
    for (const w of ['Intraday relative volume is unavailable', 'observation log is off', 'no acceleration level is set', 'never zero',
      'not final', 'Display only', 'no rule, row, order or alert changed', 'UNMEASURED', 'Not advice.']) expect(l, w).toContain(w);
  });
  it('NEGATIVE: no typed level or count, no claim, no banned word, no e-mail address, no straight double quote', () => {
    const l = entry().label;
    for (const n of ['2×', '2x', '20 sessions', '40%', '137', '178']) expect(l, n).not.toContain(n);
    expect(l).not.toMatch(/bounc|\bedges?\b|\bsignals?\b|predict|likely to|\b(?:bullish|bearish)\b/i);
    expect(l).not.toMatch(/[A-Za-z0-9._-]+@[A-Za-z0-9-]+\.[a-z]{2,}/);
    expect(l).not.toContain('"');
  });
});
