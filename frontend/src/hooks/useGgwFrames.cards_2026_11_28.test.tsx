/* useGgcFrames / useGgcHeldOptions — 🚩 / 🧪 cards' own frames choice (2026-11-28, spec gg5m rev 2 §3.3, WP engine §4).
 * Ajay 2026-11-28: "I want 5 mins only charts here too like Watch.." · "Make the same checkboxs in expand for other times
 * but default view should be exact same as Watch list pretty much in all Gajjalas".
 * In-memory localStorage. NEGATIVES: no argument; the lone frame stays on; an unserved tf changes nothing; board and ⤢
 * never touch each other; no dense pick; with BOTH hooks mounted a card toggle never moves the Watch and the reverse;
 * an empty options list never clears the held options. */
import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  GGC_FRAMES_KEY, GGC_STRETCH_FRAMES_KEY, GGC_VOL_AVG_KEY, GGW_DENSE_KEY, GGW_FRAMES_EVERY, GGW_FRAMES_KEY,
  GGW_STRETCH_FRAMES_KEY, GGW_VOL_AVG_KEY,
} from '../lib/ggwFrames';
import { useGgcFrames, useGgcHeldOptions, useGgwFrames } from './useGgwFrames';

function memStorage(seed: Record<string, string> = {}) {
  const m = new Map<string, string>(Object.entries(seed));
  return {
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
    clear: () => m.clear(),
    key: (i: number) => Array.from(m.keys())[i] ?? null,
    get length() { return m.size; },
    _m: m,
  };
}
const SERVED = ['1m', '5m', '15m'];
const WATCH_KEYS = [GGW_FRAMES_KEY, GGW_STRETCH_FRAMES_KEY, GGW_VOL_AVG_KEY, GGW_DENSE_KEY];
const CARD_KEYS = [GGC_FRAMES_KEY, GGC_STRETCH_FRAMES_KEY, GGC_VOL_AVG_KEY];
const snap = (s: ReturnType<typeof memStorage>, keys: string[]) => keys.map((k) => [k, s._m.get(k) ?? null]);

describe('useGgcFrames', () => {
  let store: ReturnType<typeof memStorage>;
  beforeEach(() => { store = memStorage(); vi.stubGlobal('localStorage', store); });
  afterEach(() => { vi.unstubAllGlobals(); });

  it('takes no argument; defaults 5-min / 5-min / line off; no dense pick', () => {
    expect(useGgcFrames.length).toBe(0);
    const { result } = renderHook(() => useGgcFrames());
    expect(result.current.board).toEqual(['5m']);
    expect(result.current.stretch).toEqual(['5m']);
    expect(result.current.volAvg).toBe(false);
    expect(Object.keys(result.current).sort()).toEqual(
      ['board', 'stretch', 'toggleBoard', 'toggleStretch', 'toggleVolAvg', 'volAvg']);
    expect('dense' in result.current).toBe(false);
    expect('setDense' in result.current).toBe(false);
  });

  it('a toggle adds in the served order given, stores on the card keys, survives a remount', () => {
    const a = renderHook(() => useGgcFrames());
    act(() => a.result.current.toggleBoard(SERVED, '15m'));
    expect(a.result.current.board).toEqual(['5m', '15m']);
    act(() => a.result.current.toggleBoard(['15m', '5m', '1m'], '1m'));
    expect(a.result.current.board).toEqual(['15m', '5m', '1m']);
    act(() => a.result.current.toggleStretch(SERVED, '1m'));
    act(() => a.result.current.toggleVolAvg());
    expect(store._m.get(GGC_FRAMES_KEY)).toBe('15m,5m,1m');
    expect(store._m.get(GGC_STRETCH_FRAMES_KEY)).toBe('1m,5m');
    expect(store._m.get(GGC_VOL_AVG_KEY)).toBe('1');
    a.unmount();
    const b = renderHook(() => useGgcFrames());
    expect(b.result.current.board).toEqual(['15m', '5m', '1m']);
    expect(b.result.current.stretch).toEqual(['1m', '5m']);
    expect(b.result.current.volAvg).toBe(true);
    act(() => b.result.current.toggleVolAvg());
    expect(store._m.has(GGC_VOL_AVG_KEY)).toBe(false);
  });

  it('NEGATIVE: the lone frame cannot be turned off — state and storage unchanged', () => {
    const { result } = renderHook(() => useGgcFrames());
    const before = result.current.board;
    act(() => result.current.toggleBoard(SERVED, '5m'));
    act(() => result.current.toggleStretch(SERVED, '5m'));
    expect(result.current.board).toBe(before);
    expect(result.current.stretch).toEqual(['5m']);
    expect(store._m.has(GGC_FRAMES_KEY)).toBe(false);
    expect(store._m.has(GGC_STRETCH_FRAMES_KEY)).toBe(false);
  });

  it('NEGATIVE: a tf that is not served changes nothing', () => {
    const { result } = renderHook(() => useGgcFrames());
    act(() => result.current.toggleBoard(SERVED, '30m'));
    act(() => result.current.toggleBoard([], '5m'));
    expect(result.current.board).toEqual(['5m']);
    expect(store._m.size).toBe(0);
  });

  it('NEGATIVE: a stored * is replaced by a concrete list on the first toggle', () => {
    store._m.set(GGC_FRAMES_KEY, GGW_FRAMES_EVERY);
    const { result } = renderHook(() => useGgcFrames());
    expect(result.current.board).toEqual([GGW_FRAMES_EVERY]);
    act(() => result.current.toggleBoard(SERVED, '1m'));
    expect(result.current.board).toEqual(['5m', '15m']);
    expect(store._m.get(GGC_FRAMES_KEY)).toBe('5m,15m');
    expect(result.current.board).not.toContain(GGW_FRAMES_EVERY);
  });

  it('NEGATIVE: board and stretch toggles never touch each other', () => {
    const { result } = renderHook(() => useGgcFrames());
    act(() => result.current.toggleBoard(SERVED, '1m'));
    expect(result.current.stretch).toEqual(['5m']);
    expect(store._m.has(GGC_STRETCH_FRAMES_KEY)).toBe(false);
    act(() => result.current.toggleStretch(SERVED, '15m'));
    expect(result.current.board).toEqual(['1m', '5m']);
    expect(store._m.get(GGC_FRAMES_KEY)).toBe('1m,5m');
  });

  it('NEGATIVE: throwing storage → defaults and the toggles still work this visit', () => {
    vi.stubGlobal('localStorage', { getItem: () => { throw new Error('x'); }, setItem: () => { throw new Error('x'); },
      removeItem: () => { throw new Error('x'); } });
    const { result } = renderHook(() => useGgcFrames());
    expect(result.current.board).toEqual(['5m']);
    act(() => result.current.toggleBoard(SERVED, '15m'));
    act(() => result.current.toggleVolAvg());
    expect(result.current.board).toEqual(['5m', '15m']);
    expect(result.current.volAvg).toBe(true);
  });
});

describe('both hooks mounted — the choices never cross', () => {
  let store: ReturnType<typeof memStorage>;
  beforeEach(() => {
    store = memStorage({ [GGW_FRAMES_KEY]: '1m,5m', [GGW_DENSE_KEY]: '9', [GGC_STRETCH_FRAMES_KEY]: '15m' });
    vi.stubGlobal('localStorage', store);
  });
  afterEach(() => { vi.unstubAllGlobals(); });

  it('NEGATIVE: a card toggle leaves useGgwFrames state and every ggw.* key untouched', () => {
    const { result } = renderHook(() => ({ w: useGgwFrames(), c: useGgcFrames() }));
    const w0 = result.current.w;
    const keys0 = snap(store, WATCH_KEYS);
    act(() => result.current.c.toggleBoard(SERVED, '15m'));
    act(() => result.current.c.toggleStretch(SERVED, '1m'));
    act(() => result.current.c.toggleVolAvg());
    expect(result.current.w).toBe(w0);
    expect(result.current.w.board).toEqual(['1m', '5m']);
    expect(result.current.w.volAvg).toBe(false);
    expect(snap(store, WATCH_KEYS)).toEqual(keys0);
  });

  it('NEGATIVE: a Watch toggle leaves useGgcFrames state and every ggc.* key untouched', () => {
    const { result } = renderHook(() => ({ w: useGgwFrames(), c: useGgcFrames() }));
    const c0 = result.current.c;
    const keys0 = snap(store, CARD_KEYS);
    act(() => result.current.w.toggleBoard(SERVED, '15m'));
    act(() => result.current.w.toggleStretch(SERVED, '1m'));
    act(() => result.current.w.toggleVolAvg());
    act(() => result.current.w.setDense(12));
    expect(result.current.c).toBe(c0);
    expect(result.current.c.board).toEqual(['5m']);
    expect(result.current.c.stretch).toEqual(['15m']);
    expect(snap(store, CARD_KEYS)).toEqual(keys0);
  });

  it('useGgwFrames keeps zero parameters and its returned shape', () => {
    expect(useGgwFrames.length).toBe(0);
    const { result } = renderHook(() => useGgwFrames());
    expect(Object.keys(result.current).sort()).toEqual(
      ['board', 'dense', 'setDense', 'stretch', 'toggleBoard', 'toggleStretch', 'toggleVolAvg', 'volAvg']);
  });
});

describe('useGgcHeldOptions', () => {
  const A = [{ tf: '1m', label: '1-min' }, { tf: '5m', label: '5-min' }, { tf: '15m', label: '15-min' }];
  const B = [{ tf: '5m', label: '5-min' }];

  it('starts at the list given', () => {
    const { result } = renderHook(({ now }) => useGgcHeldOptions(now), { initialProps: { now: A } });
    expect(result.current).toEqual(A);
  });
  it('NEGATIVE: [] after a non-empty list keeps the list', () => {
    const { result, rerender } = renderHook(({ now }) => useGgcHeldOptions(now), { initialProps: { now: A } });
    const held = result.current;
    rerender({ now: [] });
    expect(result.current).toEqual(A);
    expect(result.current).toBe(held);
  });
  it('a different non-empty list replaces it; the same list (new array) keeps the same reference', () => {
    const { result, rerender } = renderHook(({ now }) => useGgcHeldOptions(now), { initialProps: { now: A } });
    const held = result.current;
    rerender({ now: A.map((o) => ({ ...o })) });
    expect(result.current).toBe(held);
    rerender({ now: B });
    expect(result.current).toEqual(B);
    rerender({ now: [] });
    expect(result.current).toEqual(B);
  });
  it('NEGATIVE: starting empty stays empty until a non-empty list arrives', () => {
    const { result, rerender } = renderHook(({ now }) => useGgcHeldOptions(now),
      { initialProps: { now: [] as typeof A } });
    expect(result.current).toEqual([]);
    rerender({ now: A });
    expect(result.current).toEqual(A);
  });
  it('NEGATIVE: a changed label alone replaces the held list', () => {
    const { result, rerender } = renderHook(({ now }) => useGgcHeldOptions(now), { initialProps: { now: B } });
    rerender({ now: [{ tf: '5m', label: '5 min' }] });
    expect(result.current).toEqual([{ tf: '5m', label: '5 min' }]);
  });
});
