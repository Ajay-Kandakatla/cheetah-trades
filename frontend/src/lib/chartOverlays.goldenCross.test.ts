import { describe, it, expect } from 'vitest';
import { DEFAULT_ON, OVERLAY_GROUPS, defaultHidden, filterTile, hiddenForTab, presentGroups, tabFamilies,
         tabFamily } from './chartOverlays';
import { toneColor } from './chartMaps';

/* 📈 Golden Cross (2026-12-20, golden_cross spec §3.6). Ajay: "Where 50day MA crosses over 200 MA?". The tab exists for
 * TWO lines, so both families are forced visible and locked there via `tabFamilies`; `tabFamily` itself is unchanged
 * (turningBullish.test.ts:98), and every other tab still honours his saved boxes. */

const curveTile = () => ({
  symbol: 'GCX', href: '/sepa/GCX', bars: [], bands: [], lines: [], markers: [],
  curves: [
    { tone: 'sma50', label: '50 SMA', values: [1, 2, 3] },
    { tone: 'sma200', label: '200 SMA', values: [1, 2, 3] },
    { tone: 'ema9', label: '9 EMA', values: [1, 2, 3] },
  ],
}) as any;

describe('chartOverlays — 📈 Golden Cross families', () => {
  it('tabFamilies(golden_cross) = [sma50, sma200]; other tabs get tabFamily\'s one or none', () => {
    expect(tabFamilies('golden_cross')).toEqual(['sma50', 'sma200']);
    expect(tabFamilies('keltner')).toEqual(['keltner']);
    expect(tabFamilies('amd')).toEqual(['amd']);
    expect(tabFamilies('key_levels')).toEqual(['key_levels']);
    expect(tabFamilies('vcp')).toEqual([]);
    expect(tabFamilies('doji_sweep')).toEqual([]);
  });

  it('NEGATIVE: tabFamily(golden_cross) is undefined — tabFamily is unchanged', () => {
    expect(tabFamily('golden_cross')).toBeUndefined();
    expect(tabFamily('keltner')).toBe('keltner');
  });

  it('hiddenForTab returns the SAME set when nothing is forced', () => {
    const h = new Set(['amd', 'fib']);
    expect(hiddenForTab(h, 'golden_cross')).toBe(h);
    expect(hiddenForTab(h, 'vcp')).toBe(h);
    const empty = new Set<string>();
    expect(hiddenForTab(empty, 'golden_cross')).toBe(empty);
  });

  it('both families saved hidden: on golden_cross neither stays hidden, the rest does, the saved set is untouched', () => {
    const h = new Set(['sma50', 'sma200', 'ema9', 'amd']);
    const out = hiddenForTab(h, 'golden_cross');
    expect(out).not.toBe(h);
    expect(out.has('sma50')).toBe(false);
    expect(out.has('sma200')).toBe(false);
    expect(out.has('ema9')).toBe(true);
    expect(out.has('amd')).toBe(true);
    expect([...h].sort()).toEqual(['amd', 'ema9', 'sma200', 'sma50']);
    const drawn = filterTile(curveTile(), out);
    expect(drawn.curves.map((c: any) => c.tone)).toEqual(['sma50', 'sma200']);
  });

  it('only one family saved hidden: golden_cross still forces it visible', () => {
    const h = new Set(['sma200']);
    const out = hiddenForTab(h, 'golden_cross');
    expect(out.has('sma200')).toBe(false);
    expect(out.size).toBe(0);
  });

  it('NEGATIVE: on another tab a hidden sma200 (and sma50) stays hidden — the same set comes back', () => {
    const h = new Set(['sma50', 'sma200']);
    for (const tab of ['vcp', 'ath', 'doji_sweep', 'keltner', 'gajjala']) {
      expect(hiddenForTab(h, tab)).toBe(h);
    }
    const drawn = filterTile(curveTile(), hiddenForTab(h, 'ath'));
    expect(drawn.curves.map((c: any) => c.tone)).toEqual(['ema9']);
  });

  it('the sma50 group: after sma200, its tone, the --cm-vcp swatch == toneColor, ON by default', () => {
    const keys = OVERLAY_GROUPS.map((g) => g.key);
    expect(keys.indexOf('sma50')).toBe(keys.indexOf('sma200') + 1);
    const g = OVERLAY_GROUPS.find((x) => x.key === 'sma50')!;
    expect(g.label).toBe('50 SMA');
    expect(g.lineTones).toEqual(['sma50']);
    expect(g.swatch).toBe(toneColor('sma50'));
    expect(g.always).toBeFalsy();
    expect(DEFAULT_ON).toContain('sma50');
    expect(defaultHidden().has('sma50')).toBe(false);
  });

  it('NEGATIVE: every line tone is owned by exactly one family; group keys are unique', () => {
    const tones = OVERLAY_GROUPS.flatMap((g) => g.lineTones || []);
    expect(new Set(tones).size).toBe(tones.length);
    const keys = OVERLAY_GROUPS.map((g) => g.key);
    expect(new Set(keys).size).toBe(keys.length);
  });

  it('presentGroups offers the 50 SMA box only where a tile carries the sma50 curve', () => {
    expect(presentGroups([curveTile()]).map((g) => g.key)).toContain('sma50');
    const no50 = curveTile();
    no50.curves = no50.curves.filter((c: any) => c.tone !== 'sma50');
    expect(presentGroups([no50]).map((g) => g.key)).not.toContain('sma50');
  });

  it('a hidden sma50 removes only the 50 SMA curve off the Golden Cross tab', () => {
    const drawn = filterTile(curveTile(), new Set(['sma50']));
    expect(drawn.curves.map((c: any) => c.tone)).toEqual(['sma200', 'ema9']);
  });
});
