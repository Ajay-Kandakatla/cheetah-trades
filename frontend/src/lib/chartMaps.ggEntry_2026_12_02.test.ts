/* 🚩👀 GG's own entry on every Watch card — chart core (2026-12-02, spec ggentry §3.6 / §4.3, package fe-chart).
 * Ajay 2026-12-02: "Like stem for example looks really good to enter but pull back is what GG rules say.. Show me GG
 * based entry atleast So I stay away". Two tones (`gg_enter` green = an entry plan, `gg_level` grey = only a level),
 * their label priorities, and the ONE behaviour edit: a line with `ctx` never moves the price scale [C8].
 * NEGATIVES: a line without `ctx` behaves exactly as before; MA / VWAP labels yield, the GG labels never do. */
import { describe, expect, it } from 'vitest';
import {
  barDomain, curveLabels, lineLabels, toneColor,
  type CmBar, type CmCurve, type CmLine,
} from './chartMaps';

// candles 98 … 102 → series height 4; the no-line domain pads 6% of 4 = 0.24 each side.
const bars: CmBar[] = Array.from({ length: 12 }, (_, i) => ({
  t: `2026-12-02 10:${String(i).padStart(2, '0')}`, o: 100, h: 102, l: 98, c: 100 + (i % 2 ? 0.5 : -0.5), v: 1000,
}));
const HEIGHT = 4;

const trig = (price: number, over: Partial<CmLine> = {}): CmLine => ({
  price, label: `🎾 GG trigger ${price}`, tone: 'gg_level', text: String(price), src: 'gg',
  setup: 'reversal_squeeze', kind: 'trigger', ...over,
});
const stop = (price: number, over: Partial<CmLine> = {}): CmLine => ({
  price, label: `🎾 stop ${price}`, tone: 'stop', text: String(price), src: 'gg',
  setup: 'reversal_squeeze', kind: 'stop', ...over,
});

describe('toneColor — the two GG tones', () => {
  it('gg_enter is the positive (BUY) green variable', () => {
    expect(toneColor('gg_enter')).toBe('var(--positive, #22c55e)');
    expect(toneColor('gg_enter')).toBe(toneColor('buy'));
  });
  it('gg_level is the muted grey through its OWN case (the source names it)', () => {
    expect(toneColor('gg_level')).toBe('var(--text-muted, #94a3b8)');
    expect(toneColor.toString()).toMatch(/tone === ["']gg_level["']/);
    expect(toneColor.toString()).toMatch(/tone === ["']gg_enter["']/);
  });
  it('NEGATIVE: gg_level is not the entry green and gg_enter is not the stop red', () => {
    expect(toneColor('gg_level')).not.toBe(toneColor('gg_enter'));
    expect(toneColor('gg_enter')).not.toBe(toneColor('stop'));
  });
});

describe('barDomain — a ctx line never moves the price scale [C8]', () => {
  const none = barDomain(bars, [], []);

  it('a ctx line one half series-height above the bars leaves the domain EQUAL to the no-line domain', () => {
    expect(barDomain(bars, [], [trig(102 + HEIGHT / 2, { ctx: true })])).toEqual(none);
    expect(barDomain(bars, [], [stop(98 - HEIGHT / 2, { ctx: true })])).toEqual(none);
  });

  it('NEGATIVE: the same line WITHOUT ctx stretches it (today\'s behaviour, unchanged)', () => {
    const moved = barDomain(bars, [], [trig(104)]);
    expect(moved).not.toEqual(none);
    expect(moved.hi).toBeCloseTo(104 + (104 - 98) * 0.06, 9);
    expect(moved.lo).toBeCloseTo(98 - (104 - 98) * 0.06, 9);
  });

  it('NEGATIVE: ctx: false behaves like an absent ctx (moves the scale)', () => {
    expect(barDomain(bars, [], [trig(104, { ctx: false })])).toEqual(barDomain(bars, [], [trig(104)]));
  });

  it('one pair without ctx at ± one series-height → a span of 3× the bars\' (before the pad) — the documented worst case', () => {
    const d = barDomain(bars, [], [trig(102 + HEIGHT), stop(98 - HEIGHT)], 0);
    expect(d.hi - d.lo).toBeCloseTo(3 * HEIGHT, 9);
    expect(d).toEqual({ lo: 94, hi: 106 });
  });

  it('a second pair WITH ctx adds nothing to the worst case', () => {
    const first = [trig(102 + HEIGHT), stop(98 - HEIGHT)];
    const second = [trig(106 + HEIGHT / 2, { ctx: true, setup: 'kiss_fly' }), stop(94 - HEIGHT / 2, { ctx: true, setup: 'kiss_fly' })];
    expect(barDomain(bars, [], [...first, ...second], 0)).toEqual(barDomain(bars, [], first, 0));
  });

  it('NEGATIVE: a GG line farther than one series-height leaves the domain equal to the no-line domain', () => {
    expect(barDomain(bars, [], [trig(102 + HEIGHT + 0.5)])).toEqual(none);
    expect(barDomain(bars, [], [stop(98 - HEIGHT - 0.5)])).toEqual(none);
  });

  it('a ctx line already inside the domain keeps its label (lineLabels draws it)', () => {
    const lines = [trig(101, { ctx: true, tone: 'gg_enter', label: '💋 GG pull-back 101' })];
    const d = barDomain(bars, [], lines);
    expect(d).toEqual(none);
    expect(lineLabels(lines, d, 200).map((l) => l.text)).toEqual(['💋 GG pull-back 101']);
  });

  it('NEGATIVE: a ctx line outside the domain gets no label', () => {
    const lines = [trig(104, { ctx: true })];
    expect(lineLabels(lines, barDomain(bars, [], lines), 200)).toEqual([]);
  });
});

describe('label pressure — MA / VWAP labels yield, the GG labels never do', () => {
  // Every level within cents of each other on a short tile: more labels than the gutter has rows.
  const at = (v: number) => Array.from({ length: 12 }, () => v);
  const curves: CmCurve[] = [
    { tone: 'ema9', label: '9 EMA', values: at(100.02) },
    { tone: 'ema21', label: '21 EMA', values: at(99.98) },
    { tone: 'sma20', label: '20 SMA', values: at(100.04) },
    { tone: 'vwap', label: 'VWAP', values: at(99.96) },
  ];
  const gg: CmLine[] = [
    trig(100, { tone: 'gg_enter', label: '💋 GG pull-back 100' }),
    stop(99.9),
    trig(100.1, { ctx: true, setup: 'kiss_fly', label: '💋 GG trigger 100.1' }),
  ];

  it('every gg_enter / gg_level / stop label survives; the dropped ones are only MA / VWAP', () => {
    const d = barDomain(bars, [], gg);
    const lab = lineLabels([...gg, ...curveLabels(curves)], d, 60, 8, 9.5);
    const texts = lab.map((l) => l.text);
    for (const l of gg) expect(texts).toContain(l.label);
    const maTexts = curveLabels(curves).map((l) => l.label);
    const dropped = maTexts.filter((t) => !texts.includes(t));
    expect(dropped.length).toBeGreaterThan(0);
    expect(lab.length).toBe(gg.length + maTexts.length - dropped.length);
  });

  it('with room for two labels only, gg_level is still kept (priority 2 pins) and every MA / VWAP label goes', () => {
    const d = barDomain(bars, [], gg);
    const texts = lineLabels([...curveLabels(curves), ...gg], d, 24, 8, 9.5).map((l) => l.text);
    expect(texts.sort()).toEqual(gg.map((l) => l.label).sort());
  });

  it('NEGATIVE: the same GG trigger on the tone-less `neutral` (priority 1) is dropped — the gg tones are what hold it', () => {
    const neutral = gg.map((l) => (l.tone === 'gg_level' ? { ...l, tone: 'neutral' as const } : l));
    const d = barDomain(bars, [], neutral);
    const texts = lineLabels([...curveLabels(curves), ...neutral], d, 24, 8, 9.5).map((l) => l.text);
    expect(texts).toContain('💋 GG pull-back 100');
    expect(texts).toContain('🎾 stop 99.9');
    expect(texts).not.toContain('💋 GG trigger 100.1');
  });
});
