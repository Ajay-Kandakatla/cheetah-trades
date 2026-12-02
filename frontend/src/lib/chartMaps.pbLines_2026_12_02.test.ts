/* 📍 Pullback lines — chart core (2026-12-02, spec pblines rev 5 §3.4 / §4.4, WP fe-core).
 * Ajay 2026-12-02: "Can you add a new logic to add good potential entry lines on these watch lists.. Like after pull
 * backs like now line vs Better entries based on the AMD or ICT type of logic please".
 * The `alt_entry` tone: teal, its label placed LAST (priority −1, [C1]) so a 📍 label moves nobody; every 📍 line carries
 * `ctx`, so it never moves the price scale. 🔴 Outside Gajjala's playbook; display only; UNMEASURED.
 * NEGATIVES: the 📍 label never moves the 9 EMA / 21 EMA / VWAP / quiet zone word, never drops GG / now; a priority-1
 * stand-in (`fib`) in the same spot DOES move an EMA label — the control that proves the y-equality test can fail. */
import { describe, expect, it } from 'vitest';
import {
  barDomain, curveLabels, EMA_BOLD, lineLabels, toneColor,
  type CmBar, type CmCurve, type CmLine, type CmLineTone, type Domain,
} from './chartMaps';
import { GGW_PB_SRC, GGW_PB_TONE } from './ggwPbLines';

const pb = (price: number, over: Partial<CmLine> = {}): CmLine => ({
  price, label: `FVG ${price}`, tone: GGW_PB_TONE, text: String(price), src: GGW_PB_SRC, kind: 'fvg', ctx: true, ...over,
});

describe('toneColor — alt_entry', () => {
  it('is the teal variable, through its OWN case', () => {
    expect(toneColor('alt_entry')).toBe('var(--cm-teal, #14b8a6)');
    expect(toneColor.toString()).toMatch(/tone === ["']alt_entry["']/);
  });
  it('NEGATIVE: differs from GG green / GG grey / stop red / VWAP blue / both EMA colours / the fall-through grey', () => {
    const c = toneColor('alt_entry');
    for (const t of ['gg_enter', 'gg_level', 'stop', 'vwap', 'buy', 'now'] as CmLineTone[]) expect(c, t).not.toBe(toneColor(t));
    expect(c).not.toBe(EMA_BOLD.ema9.color);
    expect(c).not.toBe(EMA_BOLD.ema21.color);
    expect(c).not.toBe('var(--text-muted, #94a3b8)');
  });
  it('GGW_PB_TONE is the alt_entry member', () => {
    expect(GGW_PB_TONE).toBe('alt_entry');
  });
});

/* The critic's case [C1]: domain 3.0–4.0, height 283; now at 3.57; 9 EMA 3.415, 21 EMA 3.40, VWAP 3.41; a quiet
 * demand-zone word at 3.405 — the PatternChart ONE lineLabels call (lines + curve labels + gutter words). */
describe('the 📍 label moves nobody [C1]', () => {
  const d: Domain = { lo: 3.0, hi: 4.0 };
  const H = 283;
  const curves: CmCurve[] = [
    { tone: 'ema9', label: '9 EMA', values: [3.415] },
    { tone: 'ema21', label: '21 EMA', values: [3.40] },
    { tone: 'vwap', label: 'VWAP', values: [3.41] },
  ];
  const zone: CmLine = { price: 3.405, label: 'demand', tone: 'zone_demand', quiet: true };
  const base: CmLine[] = [{ price: 3.57, label: 'now', tone: 'now' }, ...curveLabels(curves), zone];
  const at = (labs: ReturnType<typeof lineLabels>) => new Map(labs.map((l) => [l.text, l.y]));
  const without = at(lineLabels(base, d, H));

  const sameYs = (lines: CmLine[]) => {
    const w = at(lineLabels(lines, d, H));
    for (const [text, y] of without) {
      expect(w.has(text), text).toBe(true);
      expect(w.get(text), text).toBe(y);
    }
  };

  it('baseline: every non-📍 label is placed (now, 9 EMA, 21 EMA, VWAP, the zone word)', () => {
    expect(without.size).toBe(5);
    expect([...without.keys()]).toEqual(expect.arrayContaining(['9 EMA 3.42', '21 EMA 3.40', 'demand']));
  });
  it('📍 appended last → every other label keeps its y and its text', () => sameYs([...base, pb(3.42)]));
  it('📍 FIRST in the array → the same (array order must not matter)', () => sameYs([pb(3.42), ...base]));
  it('two 📍 lines → the same', () => sameYs([pb(3.42), ...base, pb(3.408, { kind: 'amd', label: 'AMD 3.408' })]));
  it('NEGATIVE control: a priority-1 stand-in (`fib`) at the same price DOES move an EMA label', () => {
    const w = at(lineLabels([...base, pb(3.42, { tone: 'fib' })], d, H));
    const moved = ['9 EMA 3.42', '21 EMA 3.40', 'VWAP 3.41'].filter((t) => w.get(t) !== without.get(t));
    expect(moved.length).toBeGreaterThan(0);
  });
});

describe('label pressure — GG and now hold, the 📍 label yields', () => {
  const bars: CmBar[] = Array.from({ length: 12 }, (_, i) => ({
    t: `2026-12-02 10:${String(i).padStart(2, '0')}`, o: 100, h: 102, l: 98, c: 100 + (i % 2 ? 0.5 : -0.5), v: 1000,
  }));
  const gg: CmLine = { price: 100, label: '💋 GG pull-back 100', tone: 'gg_enter', src: 'gg', kind: 'trigger' };
  const now: CmLine = { price: 100.03, label: 'now', tone: 'now' };

  it('crowded at nearly one price: the gg_enter and now labels are present; the 📍 label is nudged or dropped', () => {
    const p = pb(100.01, { label: 'FVG 100.01' });
    const d = barDomain(bars, [], [gg, now, p]);
    const alone = lineLabels([gg, now], d, 60, 8, 9.5);
    const all = lineLabels([p, gg, now], d, 60, 8, 9.5);
    const byText = new Map(all.map((l) => [l.text, l.y]));
    for (const l of alone) expect(byText.get(l.text), l.text).toBe(l.y);
    const pl = all.find((l) => l.text === 'FVG 100.01');
    if (pl) {
      const exact = lineLabels([p], d, 60, 8, 9.5)[0].y;
      expect(pl.y).not.toBe(exact);
    }
  });
  it('with room for two labels only, GG and now stay and the 📍 label goes', () => {
    const p = pb(100.01, { label: 'FVG 100.01' });
    const d = barDomain(bars, [], [gg, now, p]);
    const texts = lineLabels([p, gg, now], d, 24, 8, 9.5).map((l) => l.text);
    expect(texts).toContain('💋 GG pull-back 100');
    expect(texts.some((t) => t.startsWith('now'))).toBe(true);
    expect(texts).not.toContain('FVG 100.01');
  });
});

describe('barDomain — a 📍 line (ctx) never moves the price scale', () => {
  const bars: CmBar[] = Array.from({ length: 12 }, (_, i) => ({
    t: `2026-12-02 10:${String(i).padStart(2, '0')}`, o: 3.5, h: 3.6, l: 3.4, c: 3.5, v: 1000,
  }));
  const gg: CmLine = { price: 3.62, label: '💋 GG pull-back 3.62', tone: 'gg_enter', src: 'gg', kind: 'trigger' };
  it('a 📍 price INSIDE the candles\' range → the domain deep-equals the GG-only domain', () => {
    expect(barDomain(bars, [], [gg, pb(3.45)])).toEqual(barDomain(bars, [], [gg]));
  });
  it('a 📍 price OUTSIDE the candles\' range (within one series-height) → equal too', () => {
    expect(barDomain(bars, [], [gg, pb(3.33)])).toEqual(barDomain(bars, [], [gg]));
    expect(barDomain(bars, [], [gg, pb(3.25), pb(3.31, { kind: 'amd' })])).toEqual(barDomain(bars, [], [gg]));
  });
  it('NEGATIVE: the same line WITHOUT ctx stretches the scale (the ctx flag is what holds it)', () => {
    expect(barDomain(bars, [], [gg, pb(3.33, { ctx: undefined })])).not.toEqual(barDomain(bars, [], [gg]));
  });
});
