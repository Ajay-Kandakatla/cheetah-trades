/* 🌙 2026-12-06 (SPEC overnight §3.4, WP fe-watch-night) — the hover tape word of an overnight bar. Ajay: "Over night
 * trading is enabled in US from tonight.." · "I am talking about Gajjala's watch list". A bar with `s: "night"` reads
 * `· 🌙 overnight` on line 1 (with and without the clock range). NEGATIVES: `ah` / `pre` / `forming` / none unchanged. */
import { describe, expect, it } from 'vitest';
import { hoverLines, type CmBar } from './chartMaps';
import { GGW_NIGHT_FLAG } from './ggwNight';

const bar = (s?: string): CmBar => ({ t: '2026-12-06 21:05', o: 1.5, h: 1.9, l: 1.45, c: 1.8, v: 50000, ...(s ? { s } : {}) });

describe('🌙 hoverLines', () => {
  it('a night bar reads "· 🌙 overnight"', () => {
    expect(hoverLines(bar(GGW_NIGHT_FLAG))[0]).toBe('2026-12-06 21:05 · 🌙 overnight');
  });
  it('with the clock range (the Watch passes barMin) the word follows the range', () => {
    const l = hoverLines(bar('night'), 5)[0];
    expect(l.endsWith(' · 🌙 overnight')).toBe(true);
    expect(l.startsWith('2026-12-06 ')).toBe(true);
  });
  it('NEGATIVE: ah / pre / forming / no flag keep their words', () => {
    expect(hoverLines(bar('ah'))[0]).toBe('2026-12-06 21:05 · AH');
    expect(hoverLines(bar('pre'))[0]).toBe('2026-12-06 21:05 · pre');
    expect(hoverLines(bar('forming'))[0]).toBe('2026-12-06 21:05 · forming');
    expect(hoverLines(bar())[0]).toBe('2026-12-06 21:05');
    expect(hoverLines(bar('Night'))[0]).toBe('2026-12-06 21:05');
  });
  it('NEGATIVE: lines 2–4 unchanged by the flag', () => {
    expect(hoverLines(bar('night')).slice(1)).toEqual(hoverLines(bar()).slice(1));
  });
});
