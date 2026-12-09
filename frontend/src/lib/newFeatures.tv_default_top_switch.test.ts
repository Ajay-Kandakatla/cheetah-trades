// ✨ ⇄ TV chart by default, ONE switch at the top, 🧪 Audited off the strip (Ajay 2026-12-07, spec tvdefault rev 2 §4.5).
// Listed once, LAST (past the 12-06 entry), his two sentences verbatim in curly quotes, says what a TV card does not show;
// NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'gajjala-tv-default-top-switch-2026-12-07';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = () => NEW_FEATURES.find((f) => f.id === ID)!;

describe('✨ ⇄ TV by default, one switch at the top', () => {
  it('is listed once, dated 2026-12-07, routed to 👀 Watch, third-to-last (the 12-09 ⏰ and ✅ appended after it) — right after the 12-06 TV entry', () => {
    expect(ids.filter((x) => x === ID).length).toBe(1);
    expect(entry().addedAt).toBe('2026-12-07');
    expect(entry().route).toBe('/chart-maps?tab=gajjala_watch');
    expect(ids.indexOf(ID)).toBe(ids.length - 3);
    expect(ids[ids.length - 2]).toBe('gajjala-clock-strip-2026-12-09');
    expect(ids.indexOf(ID)).toBe(ids.indexOf('gajjala-tv-style-chart-2026-12-06') + 1);
  });
  it('quotes both of his sentences verbatim', () => {
    const l = entry().label;
    expect(l).toContain('“Can you default trading view on the top not the button on the chart itself the house button but on the top.”');
    expect(l).toContain('“Also make it available on all Gajjals tabs and hide the gajjals audited tab.. Not using it”');
  });
  it('names the switch, both surfaces, the ⤢ view, the small-card case, the lines, the start set and the hidden tab', () => {
    const l = entry().label;
    for (const w of ['ONE TV | House switch', '👀 Watch', '🚩', '⤢', 'remembered in this browser', 'Watch layout off',
      "served entry / trigger and stop lines", 'ENTRY line', 'last session', 'draws no line on TV',
      '9 EMA + 21 EMA + VWAP + volume', 'saved indicators stay', '?tab=gajjala_audited', 'Owner only', 'UNMEASURED', 'Not advice.'])
      expect(l).toContain(w);
  });
  it('says in plain words what stays on the House chart only (§1.8 [C4])', () => {
    const l = entry().label;
    for (const w of ['9/21 EMA blink dot', 'base-count', 'as-of / stale', 'cross marks', 'daily zones', 'pullback lines', 'volume profile'])
      expect(l).toContain(w);
  });
  it('NEGATIVE: never "edge", never the b-word, no straight double quote, never claims a rule / gate change or a deleted tab', () => {
    const l = entry().label;
    expect(l).not.toMatch(/\bedge\b/i);
    expect(l.toLowerCase()).not.toMatch(/bounc/);
    expect(l).not.toContain('"');
    expect(l).not.toMatch(/(rule|gate|alert|push|trigger|stop) (changed|added|moved)/i);
    expect(l).not.toMatch(/Audited[^.]*(deleted|removed|retired)/i);
    expect(l).not.toContain('Gajjala trigger');
    expect(l).toContain('no alert, rule or list changed');
  });
  it('NEGATIVE: the entries before it keep their place; ids stay unique', () => {
    expect(ids.filter((x) => x === 'gajjala-tv-style-chart-2026-12-06').length).toBe(1);
    expect(ids.indexOf('gajjala-tv-style-chart-2026-12-06')).toBe(ids.indexOf('chart-maps-news-fud-2026-12-04') + 1);
    expect(new Set(ids).size).toBe(ids.length);
  });
});
