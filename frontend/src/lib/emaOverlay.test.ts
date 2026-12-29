/* EMA overlay — bars → lines, the one merge, the legend's states and notes, the remembered choice (2026-12-28, spec
 * ema-overlay rev 2 §4 A). NEGATIVES: a NaN close, a line outside the range, junk and blocked stores, no mutation. */
import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { barDomain, curveLabels, lineColor, toneColor, EMA50_LEVEL_COLOR, type CmCurve, type CmTile } from './chartMaps';
import { emaSeries } from './ema';
import { EMA_OVERLAY_KEY, EMA_SCOPE_DEFAULT, emaCurvesFromBars, emaNote, emaOverlayStore, emaStates, withEmaOverlay } from './emaOverlay';
import { useEmaOverlay } from '../hooks/useEmaOverlay';
import type { EmaPeriod } from './emaTrio';

/** An in-memory browser store (this runner has none of its own). */
const memStore = () => {
  const m = new Map<string, string>();
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, v); }, removeItem: (k: string) => { m.delete(k); } };
};
const on = (...p: EmaPeriod[]) => new Set<EmaPeriod>(p);
const ALL = on(9, 21, 50);
const bars = (n: number, c = (i: number) => 100 + (i % 5) * 0.1) => Array.from({ length: n }, (_, i) => ({
  t: `d${i}`, o: c(i), h: c(i) + 0.5, l: c(i) - 0.5, c: c(i), v: 1,
}));
const curve = (tone: string, values: (number | null)[], label = tone): CmCurve => ({ tone, label, values } as CmCurve);
const tile = (over: Partial<CmTile> = {}): CmTile => ({
  symbol: 'X', href: '/x', bars: bars(3), bands: [], lines: [], markers: [], stats: [], why: '', ...over,
});
/** The tile a browser-computed surface builds. */
const own = (n: number, c?: (i: number) => number) => { const b = bars(n, c); return tile({ bars: b, ema_overlay: emaCurvesFromBars(b) }); };
const state = (t: CmTile, p: EmaPeriod, o: ReadonlySet<EmaPeriod> = ALL) => emaStates(t, o).find((s) => s.period === p)!;
const tones = (t: CmTile) => (t.curves || []).map((c) => c.tone);

describe('emaCurvesFromBars', () => {
  it('is emaSeries over the closes, one curve per period, in order', () => {
    const b = bars(120, (i) => i + 1);
    const out = emaCurvesFromBars(b);
    expect(out.map((c) => [c.tone, c.label])).toEqual([['ema9', '9 EMA'], ['ema21', '21 EMA'], ['ema50', '50 EMA']]);
    [9, 21, 50].forEach((p, k) => expect(out[k].values).toEqual(emaSeries(b.map((x) => x.c), p)));
  });
  it('40 bars → the 9 and 21 only', () => {
    expect(emaCurvesFromBars(bars(40)).map((c) => c.tone)).toEqual(['ema9', 'ema21']);
  });
  it('NEGATIVE: a NaN / missing close or no bars → no curves, no throw', () => {
    const b = bars(120);
    b[60].c = NaN;
    expect(emaCurvesFromBars(b)).toEqual([]);
    expect(emaCurvesFromBars([...bars(60), {} as { c: number }])).toEqual([]);
    expect(emaCurvesFromBars([])).toEqual([]);
    expect(emaCurvesFromBars(undefined as unknown as [])).toEqual([]);
  });
});

describe('states and notes', () => {
  it('49 bars → short, "needs 50 bars, this chart has 49"', () => {
    const s = state(own(49), 50);
    expect(s).toEqual({ period: 50, state: 'short', have: 49, last: null });
    expect(emaNote(s, 'Daily', false)).toBe('Daily EMA 50: needs 50 bars, this chart has 49');
    expect(state(own(49), 21).state).toBe('drawn');
  });
  it('exactly 50 bars → short, "starts on the next bar"; 51 → drawn, no note, the last value', () => {
    const s = state(own(50), 50);
    expect(s.state).toBe('short');
    expect(emaNote(s, 'Daily', false)).toBe('Daily EMA 50: starts on the next bar');
    const t = own(51);
    const d = state(t, 50);
    expect(d.state).toBe('drawn');
    expect(d.last).toBe(t.ema_overlay![2].values[50]);
    expect(emaNote(d, 'Daily', false)).toBeNull();
  });
  it('served and missing, or served with one value → the one stored-history sentence', () => {
    const want = '5-min EMA 50: not enough history stored for this chart';
    expect(emaNote(state(tile({ bars: bars(60) }), 50), '5-min', true)).toBe(want);
    const b = bars(3);
    const one = state(tile({ bars: b, ema_overlay: [curve('ema50', [null, null, 100])] }), 50);
    expect(one.state).toBe('short');
    expect(emaNote(one, '5-min', true)).toBe(want);
  });
  it('NEGATIVE: bars enough but a NaN close → never the false "needs 50 bars, this chart has 120"', () => {
    const s = state(own(120, (i) => (i === 60 ? NaN : 100)), 50);
    expect(s).toMatchObject({ state: 'short', have: 120 });
    expect(emaNote(s, 'Daily', false)).not.toMatch(/needs 50 bars/);
  });
  it('off → no value and no note, whatever the bars', () => {
    const s = state(own(120), 50, on(9, 21));
    expect(s).toMatchObject({ state: 'off', last: null });
    expect(emaNote(s, 'Daily', false)).toBeNull();
  });
  it('values outside the drawn range → scale, with the value in the note', () => {
    const b = bars(60);
    const s = state(tile({ bars: b, ema_overlay: [curve('ema50', b.map(() => 8.12))] }), 50);
    expect(s).toMatchObject({ state: 'scale', last: 8.12 });
    expect(emaNote(s, '5-min', true)).toBe("5-min EMA 50 (8.12) is outside this chart's price range");
  });
  it('two values with a gap between them are not a line → short', () => {
    expect(state(tile({ ema_overlay: [curve('ema50', [100, null, 100])] }), 50).state).toBe('short');
  });
});

describe('withEmaOverlay', () => {
  const others = ['ema150', 'sma20', 'sma50', 'sma200', 'vwap', 'keltner', 'meanrev'].map((t) => curve(t, [1, 2, 3]));
  it('9 / 21 already in curves + 9 / 21 / 50 served → one curve per tone, the chart\'s own 9 and 21 kept', () => {
    const c9 = curve('ema9', [1, 1, 1]); const c21 = curve('ema21', [2, 2, 2]);
    const t = tile({ curves: [c9, c21, ...others], ema_overlay: [curve('ema9', [9, 9, 9]), curve('ema21', [9, 9, 9]), curve('ema50', [5, 5, 5]), curve('ema50', [6, 6, 6])] });
    const out = withEmaOverlay(t, ALL);
    expect(tones(out)).toEqual(['ema9', 'ema21', ...others.map((c) => c.tone), 'ema50']);
    expect(out.curves![0]).toBe(c9);
    expect(out.curves![1]).toBe(c21);
    others.forEach((c, i) => expect(out.curves![2 + i]).toBe(c));
    expect(out.curves!.at(-1)).toEqual({ ...curve('ema50', [5, 5, 5]), fit: 'last' });
    expect('ema_overlay' in out).toBe(false);
    expect(out.bars).toBe(t.bars);
    expect(withEmaOverlay(out, ALL)).toBe(out);                 // merging twice adds nothing
  });
  it('a period that is off is dropped from curves and never added; the rest of the look survives', () => {
    const t = tile({ curves: [curve('ema9', [1, 1, 1]), curve('sma50', [1, 1, 1])], ema_overlay: [curve('ema21', [2, 2, 2]), { ...curve('ema50', [5, 5, 5]), noLabel: true }] });
    expect(tones(withEmaOverlay(t, on(50)))).toEqual(['sma50', 'ema50']);
    expect(withEmaOverlay(t, on(50)).curves![1].noLabel).toBe(true);
    expect(tones(withEmaOverlay(t, on()))).toEqual(['sma50']);
  });
  it('NEGATIVE: nothing to change → the same object; the input is never mutated; junk served curves are ignored', () => {
    const plain = tile({ curves: others });
    expect(withEmaOverlay(plain, ALL)).toBe(plain);
    expect(withEmaOverlay(plain, on())).toBe(plain);
    const t = tile({ curves: [curve('ema9', [1, 1, 1])], ema_overlay: [curve('ema50', [5, 5, 5])] });
    const before = JSON.stringify(t);
    withEmaOverlay(t, on(50));
    expect(JSON.stringify(t)).toBe(before);
    const junk = tile({ ema_overlay: [null, { tone: 'ema50' }, curve('sma20', [1, 1, 1])] as unknown as CmCurve[] });
    expect(tones(withEmaOverlay(junk, ALL))).toEqual([]);
    expect(withEmaOverlay(tile({ ema_overlay: null }), ALL)).not.toHaveProperty('ema_overlay');
  });
});

describe('the price scale and the labels', () => {
  const b = bars(4);
  const far = [100.9, 100.8, 100.7, 100.2];
  it("fit: 'last' → a far early 50 leaves the domain as if it were not there", () => {
    const noCurve = barDomain(b);
    expect(barDomain(b, [], [], 6, [{ ...curve('ema50', [101.2, 101.1, null, 100.2]), fit: 'last' }])).toEqual(noCurve);
    expect(barDomain(b, [], [], 6, [{ ...curve('ema50', [100, 100, 101.2, null]), fit: 'last' }]).hi).toBeGreaterThan(noCurve.hi);
  });
  it('NEGATIVE: without fit every value still stretches it', () => {
    expect(barDomain(b, [], [], 6, [curve('ema50', [101.2, 101.1, null, 100.2])]).hi).toBeGreaterThan(barDomain(b).hi);
  });
  it('noLabel → no right-edge label; NEGATIVE: every other curve keeps its own', () => {
    const c = curve('ema50', far, '50 EMA');
    expect(curveLabels([c]).map((l) => l.label)).toEqual(['50 EMA 100.20']);
    expect(curveLabels([{ ...c, noLabel: true }, curve('ema9', far, '9 EMA')]).map((l) => l.label)).toEqual(['9 EMA 100.20']);
  });
  it('a flat 50 level keeps its blue, the 50 curve is orange; NEGATIVE: 9 / 21 levels and a label with no src are unmoved', () => {
    expect(lineColor({ tone: 'ema50', src: 'luk_ma' })).toBe(EMA50_LEVEL_COLOR);
    expect(EMA50_LEVEL_COLOR).not.toBe(toneColor('ema50'));
    expect(lineColor(curveLabels([curve('ema50', far, '50 EMA')])[0])).toBe(toneColor('ema50'));
    for (const t of ['ema9', 'ema21', 'ema150', 'stop'] as const) expect(lineColor({ tone: t, src: 'luk_ma' })).toBe(toneColor(t));
  });
});

describe('the remembered choice', () => {
  beforeEach(() => { vi.stubGlobal('localStorage', memStore()); emaOverlayStore.resetForTests(); });
  afterEach(() => { vi.unstubAllGlobals(); emaOverlayStore.resetForTests(); });
  const list = (s: Parameters<typeof emaOverlayStore.get>[0]) => [...emaOverlayStore.get(s)];

  it('defaults: all three, but none on the daily Watch charts and the zone chart', () => {
    for (const s of ['index', 'luk', 'cw', 'sepa'] as const) expect(list(s), s).toEqual([9, 21, 50]);
    for (const s of ['cw_daily', 'zone'] as const) expect(list(s), s).toEqual([]);
    expect(window.localStorage.getItem(EMA_OVERLAY_KEY)).toBeNull();
  });
  it('a tap persists, writes only the scope he touched, and never moves another scope', () => {
    const cw = emaOverlayStore.get('cw');
    emaOverlayStore.toggle('luk', 50);
    expect(JSON.parse(window.localStorage.getItem(EMA_OVERLAY_KEY)!)).toEqual({ luk: [9, 21] });
    expect(emaOverlayStore.get('cw')).toBe(cw);
    emaOverlayStore.toggle('zone', 50);
    emaOverlayStore.resetForTests();                            // a reload
    expect(list('luk')).toEqual([9, 21]);
    expect(list('zone')).toEqual([50]);
    emaOverlayStore.toggle('luk', 50);
    expect(list('luk')).toEqual([9, 21, 50]);
  });
  it('all three off is a choice, not junk', () => {
    window.localStorage.setItem(EMA_OVERLAY_KEY, '{"index":[]}');
    expect(list('index')).toEqual([]);
  });
  it.each(['not json', '[]', '7', 'null', '{"luk":"9"}', '{"luk":[9,10]}', '{"luk":{"9":true}}'])('NEGATIVE: junk %s → the default', (raw) => {
    window.localStorage.setItem(EMA_OVERLAY_KEY, raw);
    expect(list('luk')).toEqual([...EMA_SCOPE_DEFAULT.luk]);
  });
  it('NEGATIVE: a blocked store → the default, and a tap still works for this visit', () => {
    const no = () => { throw new Error('blocked'); };
    vi.stubGlobal('localStorage', { getItem: no, setItem: no });
    expect(list('index')).toEqual([9, 21, 50]);
    emaOverlayStore.toggle('index', 50);
    expect(list('index')).toEqual([9, 21]);
  });
  it('useEmaOverlay: two charts of one scope move together; `on` keeps its identity when another scope moves', () => {
    const a = renderHook(() => useEmaOverlay('index')); const b = renderHook(() => useEmaOverlay('index'));
    const before = a.result.current;
    act(() => emaOverlayStore.toggle('luk', 9));
    expect(a.result.current.on).toBe(before.on);
    act(() => a.result.current.toggle(50));
    expect([...a.result.current.on]).toEqual([9, 21]);
    expect(b.result.current.on).toBe(a.result.current.on);
    expect(a.result.current.toggle).toBe(before.toggle);
  });
});
