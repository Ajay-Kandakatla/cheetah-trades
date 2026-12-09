// ✨ 🚦 QQQ order flow on 👀 Watch (Ajay 2026-12-07, spec qqqflow rev 2 §4.5 main-session).
// Listed once, directly above the 🧾 news-fud entry (outside the 🧾 → ⇄ → ⇄ tail chain the ⇄ tests pin LAST), his two
// sentences verbatim in curly quotes, the numbers it states match the served constants' values; NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';

const ID = 'orderflow-qqq-flow-read-2026-12-07';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = () => NEW_FEATURES.find((f) => f.id === ID)!;

describe('✨ 🚦 QQQ order flow on 👀 Watch', () => {
  it('is listed once, dated 2026-12-07, routed to 👀 Watch, directly above the 🧾 news-fud entry', () => {
    expect(ids.filter((x) => x === ID).length).toBe(1);
    expect(entry().addedAt).toBe('2026-12-07');
    expect(entry().route).toBe('/chart-maps?tab=gajjala_watch');
    expect(ids.indexOf(ID)).toBe(ids.indexOf('chart-maps-news-fud-2026-12-04') - 1);
    expect(isRecent(entry().addedAt, new Date('2026-12-08T12:00:00'))).toBe(true);
  });
  it('quotes both of his sentences verbatim', () => {
    const l = entry().label;
    expect(l).toContain('“Also can you tell where the order book is moving to? today is it going to be bullish toward to qqq or bearish? bake this automation please”');
    expect(l).toContain('“But QQQ is based on tech you need to look at major AI and Chip and tech related to stocks to constitute that”');
  });
  it('says what it is: owner only, the basket, the times, the primary read, and UNMEASURED', () => {
    const l = entry().label;
    for (const w of ['for you only', "QQQ's 20 heaviest AI, chip and tech holdings", 'Invesco', 'from 09:02 ET',
      'last 30 minutes', '09:25, 10:00 and 15:30', 'the 10:00 read → that day\'s close', 'until 20 days',
      'IBKR depth) is not used', 'UNMEASURED', 'Display only', 'Not advice']) {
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
  it('NEGATIVE: the ⇄ tail chain is untouched — the 12-07 TV entry stays last of the chain (the 12-09 ⏰ appended after it), ids stay unique', () => {
    expect(ids[ids.length - 3]).toBe('gajjala-tv-default-top-switch-2026-12-07');
    expect(ids[ids.length - 2]).toBe('gajjala-clock-strip-2026-12-09');
    expect(ids.indexOf('gajjala-tv-style-chart-2026-12-06')).toBe(ids.indexOf('chart-maps-news-fud-2026-12-04') + 1);
    expect(new Set(ids).size).toBe(ids.length);
  });
});
