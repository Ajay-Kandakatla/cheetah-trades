/* 🥇 Luk strategy charts — tones (2026-12-23, spec luk_charts §3.4 / §4.2, WP fe-tones).
 * Ajay 2026-12-23: "I need base on strategy.. like for short he said it need to be blow 50 day ma i was see that too with
 * the correct moving averages on the charts".
 * `ema50` / `ema150`: own colours (existing variables, no new hex — HIS CALL 4), label priority 1 like the other MAs.
 * NEGATIVES: an unknown tone stays the grey fall-through; the existing tones are byte-unchanged; BUY / STOP keep the
 * gutter against the new tones; a priority-2 control in the same spot is NOT dropped (proves the drop test can fail). */
import { describe, expect, it } from 'vitest';
import { EMA_BOLD, lineLabels, toneColor, type CmLine, type CmLineTone, type Domain } from './chartMaps';

const GREY = toneColor('zz' as CmLineTone);
const varName = (c: string) => (/^var\((--[a-z0-9-]+),\s*#[0-9a-fA-F]{6}\)$/.exec(c) || [])[1] ?? null;

describe('toneColor — ema50 / ema150', () => {
  it('neither falls through to the muted grey', () => {
    expect(GREY).toBe('var(--text-muted, #94a3b8)');
    expect(toneColor('ema50')).not.toBe(GREY);
    expect(toneColor('ema150')).not.toBe(GREY);
  });
  it('differ from each other and from the bold 9 / 21 EMA', () => {
    const c50 = toneColor('ema50');
    const c150 = toneColor('ema150');
    expect(c50).not.toBe(c150);
    for (const c of [c50, c150]) {
      expect(c).not.toBe(EMA_BOLD.ema9.color);
      expect(c).not.toBe(EMA_BOLD.ema21.color);
    }
  });
  it('both are an EXISTING var(--…) another tone already wears (no new token)', () => {
    const existing = (['buy', 'stop', 'target', 'now', 'amd', 'fib', 'meanrev', 'keltner', 'cost', 'ownstop', 'sma20',
      'sma200', 'sma50', 'key', 'vwap', 'poc', 'va', 'alt_entry'] as CmLineTone[]).map((t) => varName(toneColor(t)));
    for (const t of ['ema50', 'ema150'] as CmLineTone[]) {
      const v = varName(toneColor(t));
      expect(v, t).not.toBeNull();
      expect(existing, t).toContain(v);
    }
  });
});

describe('toneColor — NEGATIVES', () => {
  it('an unknown tone still returns the grey fall-through', () => {
    expect(toneColor('ema51' as CmLineTone)).toBe('var(--text-muted, #94a3b8)');
    expect(toneColor('' as CmLineTone)).toBe('var(--text-muted, #94a3b8)');
  });
  it('the existing tones are unchanged (literal pins)', () => {
    expect(toneColor('ema9')).toBe('#FACC15');
    expect(toneColor('ema21')).toBe('#BE78FF');
    expect(toneColor('sma50')).toBe('var(--cm-vcp, #2563eb)');
    expect(toneColor('vwap')).toBe('var(--info, #38bdf8)');
    expect(toneColor('buy')).toBe('var(--positive, #22c55e)');
    expect(toneColor('stop')).toBe('var(--negative, #ef4444)');
  });
});

describe('label priority — BUY / STOP beat the new tones', () => {
  const d: Domain = { lo: 99, hi: 101 };
  const H = 40;
  const plan: CmLine[] = [
    { price: 100, label: 'BUY 100.00', tone: 'buy' },
    { price: 100.02, label: 'STOP 100.02', tone: 'stop' },
  ];
  const crowd = (tone: CmLineTone): CmLine[] => [
    { price: 100.01, label: 'A 100.01', tone },
    { price: 100.03, label: 'B 100.03', tone },
    { price: 99.99, label: 'C 99.99', tone },
  ];
  const texts = (lines: CmLine[]) => lineLabels(lines, d, H).map((l) => l.text);

  for (const tone of ['ema50', 'ema150'] as CmLineTone[]) {
    it(`a crowded gutter of ${tone} keeps BUY and STOP, and a ${tone} label yields`, () => {
      const out = texts([...crowd(tone), ...plan]);
      expect(out).toContain('BUY 100.00');
      expect(out).toContain('STOP 100.02');
      expect(out.length).toBeLessThan(5);
    });
    it(`array order does not matter for ${tone} (plan first → the same set)`, () => {
      expect(new Set(texts([...plan, ...crowd(tone)]))).toEqual(new Set(texts([...crowd(tone), ...plan])));
    });
  }

  it('NEGATIVE control: an unknown tone (fall-through priority 2) in the same spot is never dropped', () => {
    const out = texts([...crowd('zz' as CmLineTone), ...plan]);
    expect(out.length).toBe(5);
  });
});
