// ✨ 📈 Golden Cross tab (Ajay 2026-12-20, spec golden_cross rev 2 §4 main-session). Listed once, directly above the
// first 12-20 entry (newest on top, past every index pin); his five asks verbatim; the tab label is TAB_META's; no rule
// number or measured figure typed (they are served in the ⓘ fold). NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';
import { TAB_META } from './chartMaps';
import { GC_TAB } from './goldenCross';

const ID = 'chart-maps-golden-cross-2026-12-20';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = NEW_FEATURES.find((f) => f.id === ID)!;

describe('✨ Golden Cross — placement', () => {
  it('listed once, dated 2026-12-20, right above the first 12-20 entry, right below the 12-19 DM entry; NEW_FEATURES[102] unchanged', () => {
    expect(ids.filter((x) => x === ID).length).toBe(1);
    expect(ids.indexOf('chart-maps-news-overnight-2026-12-20')).toBe(ids.indexOf(ID) + 1);
    expect(ids.indexOf('chart-maps-dm-next-in-line-2026-12-19')).toBe(ids.indexOf(ID) - 1);
    expect(ids.indexOf(ID)).toBeGreaterThan(102);
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
    expect(entry.addedAt).toBe('2026-12-20');
    expect(isRecent(entry.addedAt, new Date('2026-12-21T12:00:00'))).toBe(true);
  });
  it('NEGATIVE: not recent once the window has passed', () => {
    expect(isRecent(entry.addedAt, new Date('2027-03-01T12:00:00'))).toBe(false);
  });
});

describe('✨ Golden Cross — words', () => {
  it('routes to the tab, starts with the tab label, quotes all five asks verbatim', () => {
    expect(entry.route).toBe(`/chart-maps?tab=${GC_TAB}`);
    expect(entry.label.startsWith(`${TAB_META.golden_cross.label} tab`)).toBe(true);
    for (const w of [
      '“Also can you give me a new page for Golden cross. Where 50day MA crosses over 200 MA? I need this in chart maps left of Gajjala.. Even if the cross happened with in a week show me that..”',
      '“The cross has to be angled really well like atleast 50%”',
      '“In an uptrend”',
      '“Show all, I pick”',
      '“May be worth showing MAC D to be over the zero line? to find the right uptrends?”',
    ]) expect(entry.label).toContain(w);
  });
  it('says what is shown by default, the two filters, the unmeasured parts, outside GG, display only', () => {
    for (const w of ['right before 🚩 Gajjala', 'starts ticked as your uptrend test', '“MACD above zero”', 'min angle',
      'show all', 'a steep angle means the price already ran', 'did no better than matched names',
      'never measured', "Outside Gajjala's playbook", 'Display only', 'no alert, push or order', 'Not advice']) {
      expect(entry.label).toContain(w);
    }
  });
  it('NEGATIVE: no served count or measured figure typed, never b-word / because / edge / predict, no straight double quote', () => {
    const l = entry.label;
    for (const n of ['38', '39', '36', '25 ', '29', '$2M', '$50M', '10.1', '45°', '1%', '12-18', '2026-12-18']) {
      expect(l, n).not.toContain(n);
    }
    expect(l).not.toMatch(/b[o]unc|because|rebound|poised|predict|expected to|likely to/i);
    expect(l).not.toMatch(/\bedges?\b/i);
    expect(l).not.toContain('"');
  });
  it('NEGATIVE: does not claim a filter starts ON or that the cross is a buy', () => {
    expect(entry.label).not.toMatch(/on by default|starts on|buy signal|entry signal/i);
  });
});
