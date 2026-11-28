import { describe, expect, it } from 'vitest';
import { lineLabels, toneColor, type CmLineTone } from './chartMaps';
import { GG_POC_SUB, GG_SUBS, parseGgSub } from './gajjala';
import { GAJJALA_ENTRIES } from './navSearch';

/* 🎯 POC tracker (2026-11-28, spec sipoc §3.6 / §4.4, WP fe). Ajay: "Create a new tab for POC and track it please.. Just to
 * check if POC is actually working out... Track them on the SI tab stocks only.." — the two new line tones, the sub's FE
 * spelling and its search words. NEGATIVES: neither tone falls to the grid grey; an unknown tone still does; the sub is
 * not the default answer to a junk key. */

const GRID_GREY = toneColor('definitely-not-a-tone' as CmLineTone);

describe('🎯 the poc / va line tones', () => {
  it('toneColor("poc") and toneColor("va") differ from the grid grey and from each other', () => {
    expect(GRID_GREY).toBe('var(--text-muted, #94a3b8)');
    expect(toneColor('poc')).not.toBe(GRID_GREY);
    expect(toneColor('va')).not.toBe(GRID_GREY);
    expect(toneColor('poc')).not.toBe(toneColor('va'));
  });

  it('POC is the Tape tab\'s POC blue; the value-area edges are slate — theme variables with a fallback', () => {
    expect(toneColor('poc')).toBe('var(--info, #38bdf8)');
    expect(toneColor('va')).toBe('var(--cm-slate, #64748b)');
  });

  it('label priority: the POC label holds its spot (2), a value-area label yields (1) like the MAs', () => {
    const d = { lo: 0, hi: 10 };
    const items = lineLabels([
      { price: 5, label: 'served POC', tone: 'poc' },
      { price: 8, label: 'served VAH', tone: 'va' },
    ], d as any, 190);
    const by = Object.fromEntries(items.map((i: any) => [i.text, i]));
    expect(by['served POC'].priority).toBe(2);
    expect(by['served VAH'].priority).toBe(1);
    expect(by['served POC'].color).toBe(toneColor('poc'));
  });
});

describe('🎯 the sub on the FE', () => {
  it("parseGgSub('poc') === 'poc' === GG_POC_SUB; NEGATIVE a junk key lands on the default, never on poc", () => {
    expect(parseGgSub('poc')).toBe('poc');
    expect(parseGgSub(' POC ')).toBe('poc');
    expect(GG_POC_SUB).toBe('poc');
    expect(parseGgSub('pocx')).not.toBe('poc');
    expect(parseGgSub(null)).toBeNull();
  });

  it('GG_SUBS: 🎯 POC right after 🩳 High SI and before ☀️ Premarket', () => {
    const keys = GG_SUBS.map((s) => s.key);
    expect(keys.indexOf('poc')).toBe(keys.indexOf('high_si') + 1);
    expect(keys.indexOf('premarket')).toBe(keys.indexOf('poc') + 1);
    const row = GG_SUBS.find((s) => s.key === 'poc')!;
    expect(row.emoji).toBe('\u{1F3AF}');
    expect(row.label).toBe('POC');
  });

  it('nav search: the 🎯 deep link carries his words (point of control, value area, volume profile)', () => {
    const e = GAJJALA_ENTRIES.find((x) => x.to.endsWith('&sub=poc'))!;
    expect(e).toBeTruthy();
    for (const w of ['poc', 'point of control', 'value area', 'volume profile', 'vah', 'val']) expect(e.keywords).toContain(w);
    // NEGATIVE: the 🩳 row does not carry the POC words
    const hs = GAJJALA_ENTRIES.find((x) => x.to.endsWith('&sub=high_si'))!;
    expect(hs.keywords).not.toContain('point of control');
  });
});
