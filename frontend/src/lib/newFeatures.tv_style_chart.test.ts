// ✨ ⇄ TV-style chart on our Massive bars (Ajay 2026-12-06). Listed once, past every index pin (below the 🧾 12-04 entry),
// his words verbatim in curly quotes, says what it is and is not; NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'gajjala-tv-style-chart-2026-12-06';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = () => NEW_FEATURES.find((f) => f.id === ID)!;

describe('✨ ⇄ TV-style chart', () => {
  it('is listed once, dated 2026-12-06, routed to 👀 Watch, below the 🧾 News FUD entry (past every index pin)', () => {
    expect(ids.filter((x) => x === ID).length).toBe(1);
    expect(entry().addedAt).toBe('2026-12-06');
    expect(entry().route).toBe('/chart-maps?tab=gajjala_watch');
    expect(ids.indexOf(ID)).toBeGreaterThan(ids.indexOf('chart-maps-news-fud-2026-12-04'));
    expect(ids.indexOf('chart-maps-news-fud-2026-12-04')).toBeGreaterThan(-1);
  });
  it('quotes him verbatim and names the two surfaces, the frames, the tools and the top switch (since 12-07)', () => {
    const l = entry().label;
    expect(l).toContain('“Since we have full night trading enabled.. Can you actually use Traderview charts please. Give me a toggle for traderview.. I will add the indicators manually. but I want you to hook up our massive data in to trader view.”');
    for (const w of ['👀 Watch', '🚩', 'one TV | House switch at the top of the board', '1m · 5m · 15m · 1h · 1D', 'overnight 🌙', 'EMA', 'SMA', 'VWAP (from these bars)', 'RSI', 'MACD', 'Bollinger', 'horizontal line', 'trend line', 'this browser', 'Owner only', 'always on and shaded', 'UNMEASURED', 'Not advice.']) expect(l).toContain(w);
  });
  it('says a TV card draws the served entry / trigger and stop lines, zone marks stay on House (re-worded 12-07 [C6])', () => {
    expect(entry().label).toContain("A TV card draws the card's served entry / trigger and stop lines; zone marks, the volume profile, pullback lines and the per-frame chips stay on the House chart.");
  });
  it('NEGATIVE: no longer says tap ⇄ TV, that “all” flips every card, or that a TV card draws no trigger / stop (12-07 [C6])', () => {
    const l = entry().label;
    expect(l).not.toContain('tap ⇄ TV');
    expect(l).not.toContain('flips every card');
    expect(l).not.toContain('⇄ House brings');
    expect(l).not.toContain("does not draw the card's trigger");
  });
  it('NEGATIVE: never "edge", never the b-word, no straight double quote, never claims a real TradingView chart or a rule change', () => {
    const l = entry().label;
    expect(l).not.toMatch(/\bedge\b/i);
    expect(l.toLowerCase()).not.toMatch(/bounc/);
    expect(l).not.toContain('"');
    expect(l).not.toMatch(/real TradingView chart|TradingView's own chart|licensed library is (on|live|open)/i);
    expect(l).not.toMatch(/(rule|gate|alert|push|trigger) (changed|added|moved)/i);
    expect(l).toContain('no alert, rule or list changed');
  });
  it('NEGATIVE: the entries that were LAST before it keep their place and stay listed once; ids stay unique', () => {
    expect(ids.filter((x) => x === 'chart-maps-news-fud-2026-12-04').length).toBe(1);
    expect(ids.indexOf(ID)).toBe(ids.indexOf('chart-maps-news-fud-2026-12-04') + 1);
    expect(ids.indexOf('gajjala-tv-default-top-switch-2026-12-07')).toBe(ids.indexOf(ID) + 1);
    expect(new Set(ids).size).toBe(ids.length);
  });
});
