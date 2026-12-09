// ✨ 🪫 Oversold tab (Ajay 2026-12-09, oversold spec §4.5). Listed once, directly above the 📖 12-08 Book lean entry (newest
// on top, past every index pin), his first ask and both answers verbatim; NEGATIVES below. Pinned by scripts/contracts.mjs
// ("🪫 Oversold tab (2026-12-09)").
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';
import { TAB_META } from './chartMaps';

const ID = 'oversold-tab-2026-12-09';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = () => NEW_FEATURES.find((f) => f.id === ID)!;
const ASK = 'can you create me an over sold tab based on RSI or some research bunch of people have been using that word even Pankaj I would like to know which ones are over sold look at Long term and Explosive and some good small caps you researched to be considered in for over sold tab';
const BANNED = [
  'b' + 'ounce', 'fake', 'rebound', 'will reverse', 'poised', 'expected to', 'likely to', 'potential to', "won't drop", 'predict',
];

describe('✨ 🪫 Oversold tab', () => {
  it('is listed once, dated 2026-12-09, routed to the tab, directly above the 📖 12-08 entry', () => {
    expect(ids.filter((x) => x === ID).length).toBe(1);
    expect(entry().addedAt).toBe('2026-12-09');
    expect(entry().route).toBe('/chart-maps?tab=oversold');
    expect(ids.indexOf(ID)).toBe(ids.indexOf('orderflow-book-lean-2026-12-08') - 1);
    expect(ids.indexOf(ID)).toBeGreaterThan(102);   // past every NEW_FEATURES[n] / first-N pin (the 🌙 12-06 precedent)
    expect(isRecent(entry().addedAt, new Date('2026-12-10T12:00:00'))).toBe(true);
  });

  it('quotes his first ask and both answers verbatim (curly quotes) and says what it is', () => {
    const l = entry().label;
    expect(l.startsWith(TAB_META.oversold.label)).toBe(true);
    expect(l).toContain(`“${ASK}”`);
    expect(l).toContain('“Just display only and also add SOXL in to that list”');
    expect(l).toContain('“Whole scan universe”');
    for (const w of ['High Beta', 'one table', 'Wilder', 'Connors', 'SOXL', 'Long Term', 'Explosive Growth', 'thin',
      'Liquid only', 'ETFs are hidden by default', 'Outside Gajjala', 'Display only', 'UNMEASURED', 'Not advice']) {
      expect(l).toContain(w);
    }
  });

  it('NEGATIVE: never edge / signal / the b-word or a banned word, no buy, no e-mail address, no straight double quote', () => {
    const l = entry().label;
    expect(l).not.toMatch(/\bedges?\b/i);
    expect(l).not.toMatch(/\bsignals?\b/i);
    expect(l).not.toMatch(/\bbuy(ing|s)?\b/i);
    for (const w of BANNED) expect(l.toLowerCase()).not.toContain(w);
    expect(l).not.toMatch(/[A-Za-z0-9._-]+@[A-Za-z0-9-]+\.[a-z]{2,}/);
    expect(l).not.toContain('"');
  });
});
