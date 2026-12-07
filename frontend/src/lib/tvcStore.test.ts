/* ⇄ TV-style chart — what is remembered (tvchart rev 2 §3.4, fe-lib, 2026-12-06). Ajay 2026-12-06: "Give me a toggle
 * for traderview.. I will add the indicators manually." NEGATIVES: a denial is never stored, a throwing localStorage
 * (private window) never throws and keeps the choice for the visit, corrupt JSON → the defaults. */
import { act, cleanup, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { TVC_DEFAULT_TF } from './tvcBars';
import { TVC_IND_START } from './tvcIndicators';
import { TVC_DRAW_COLOR, type TvcDrawing } from './tvcDrawings';
import {
  TVC_AUDIENCE, TVC_DRAW_KEY, TVC_IND_KEY, TVC_MODE_KEY, TVC_MODE_MAX, TVC_TF_KEY, resetTvcStoreForTests, tvcCleanMode,
  tvcDeny, tvcFlip, tvcIsOn, tvcSetAll, useTvcDrawings, useTvcIndicators, useTvcOn, useTvcTf, type TvcMode,
} from './tvcStore';

const OFF: TvcMode = { all: false, on: [], off: [] };

/** A memory Storage (jsdom here serves no usable localStorage) — stubbed per test, unstubbed after. */
function memStorage(): Storage {
  const m = new Map<string, string>();
  return {
    get length() { return m.size; },
    clear: () => m.clear(),
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    key: (i: number) => [...m.keys()][i] ?? null,
    removeItem: (k: string) => { m.delete(k); },
    setItem: (k: string, v: string) => { m.set(k, String(v)); },
  };
}
/** A private window: every call throws. */
function blockedStorage(): Storage {
  const no = () => { throw new Error('SecurityError'); };
  return { get length() { return no(); }, clear: no, getItem: no, key: no, removeItem: no, setItem: no } as unknown as Storage;
}

beforeEach(() => { vi.stubGlobal('localStorage', memStorage()); resetTvcStoreForTests(); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); resetTvcStoreForTests(); });

describe('mode — pure', () => {
  it('flip one card; all on then one card off; all off clears both lists', () => {
    const one = tvcFlip(OFF, 'ABTS');
    expect(tvcIsOn(one, 'ABTS')).toBe(true);
    expect(tvcIsOn(one, 'MU')).toBe(false);
    expect(tvcIsOn(tvcFlip(one, 'ABTS'), 'ABTS')).toBe(false);
    const all = tvcSetAll(one, true);
    expect(all).toEqual({ all: true, on: [], off: [] });
    const allButMu = tvcFlip(all, 'MU');
    expect(tvcIsOn(allButMu, 'MU')).toBe(false);
    expect(tvcIsOn(allButMu, 'ABTS')).toBe(true);
    expect(tvcSetAll(allButMu, false)).toEqual(OFF);
  });
  it('BRK.B == BRK-B (folded)', () => {
    const m = tvcFlip(OFF, 'brk.b');
    expect(tvcIsOn(m, 'BRK-B')).toBe(true);
    expect(tvcIsOn(tvcFlip(m, 'BRK-B'), 'BRK.B')).toBe(false);
  });
  it('the newest TVC_MODE_MAX kept', () => {
    let m = OFF;
    for (let i = 0; i < TVC_MODE_MAX + 5; i++) m = tvcFlip(m, `S${i}`);
    expect(m.on).toHaveLength(TVC_MODE_MAX);
    expect(tvcIsOn(m, 'S0')).toBe(false);
    expect(tvcIsOn(m, `S${TVC_MODE_MAX + 4}`)).toBe(true);
  });
  it('NEGATIVE: corrupt / junk → the defaults', () => {
    for (const j of [null, 'x', 3, [], { all: 'yes', on: 'ABTS' }]) expect(tvcCleanMode(j)).toEqual(OFF);
    expect(tvcCleanMode({ all: true, on: ['abts', 'ABTS', 5], off: ['brk.b'] })).toEqual({ all: true, on: ['ABTS'], off: ['BRK-B'] });
  });
  it('the keys are exactly the four tvc.* names; the audience ships owner', () => {
    expect([TVC_MODE_KEY, TVC_IND_KEY, TVC_DRAW_KEY, TVC_TF_KEY]).toEqual(['tvc.mode', 'tvc.indicators', 'tvc.drawings', 'tvc.tf']);
    expect(TVC_AUDIENCE).toBe('owner');
  });
});

describe('hooks + localStorage', () => {
  it('useTvcOn: a flip is written and survives a re-load; setAll', () => {
    const { result } = renderHook(() => useTvcOn('ABTS'));
    expect(result.current.on).toBe(false);
    act(() => result.current.flip());
    expect(result.current.on).toBe(true);
    expect(JSON.parse(window.localStorage.getItem(TVC_MODE_KEY)!)).toEqual({ all: false, on: ['ABTS'], off: [] });
    act(() => resetTvcStoreForTests());
    const again = renderHook(() => useTvcOn('abts'));
    expect(again.result.current.on).toBe(true);
    act(() => again.result.current.setAll(true));
    expect(again.result.current.all).toBe(true);
    expect(renderHook(() => useTvcOn('MU')).result.current.on).toBe(true);
  });
  it('NEGATIVE: tvcDeny() → denied true, never written to localStorage; a fresh page load forgets it', () => {
    const { result } = renderHook(() => useTvcOn('ABTS'));
    expect(result.current.denied).toBe(false);
    act(() => tvcDeny());
    expect(result.current.denied).toBe(true);
    for (let i = 0; i < window.localStorage.length; i++) {
      expect(window.localStorage.getItem(window.localStorage.key(i)!)).not.toMatch(/denied/);
    }
    act(() => resetTvcStoreForTests());
    expect(renderHook(() => useTvcOn('ABTS')).result.current.denied).toBe(false);
  });
  it('NEGATIVE: a throwing localStorage (private window) → no throw, the choice lasts the visit', () => {
    vi.stubGlobal('localStorage', blockedStorage());
    act(() => resetTvcStoreForTests());
    const { result } = renderHook(() => useTvcOn('ABTS'));
    expect(() => act(() => result.current.flip())).not.toThrow();
    expect(result.current.on).toBe(true);
    const tf = renderHook(() => useTvcTf());
    act(() => tf.result.current[1]('1h'));
    expect(tf.result.current[0]).toBe('1h');
  });
  it('NEGATIVE: corrupt JSON in every key → the defaults', () => {
    for (const k of [TVC_MODE_KEY, TVC_IND_KEY, TVC_DRAW_KEY, TVC_TF_KEY]) window.localStorage.setItem(k, '{not json');
    act(() => resetTvcStoreForTests());
    expect(renderHook(() => useTvcOn('ABTS')).result.current).toMatchObject({ on: false, all: false });
    expect(renderHook(() => useTvcIndicators()).result.current.list).toEqual(TVC_IND_START);
    expect(renderHook(() => useTvcDrawings('ABTS')).result.current.set).toEqual({ basis: null, items: [] });
    expect(renderHook(() => useTvcTf()).result.current[0]).toBe(TVC_DEFAULT_TF);
    window.localStorage.setItem(TVC_TF_KEY, JSON.stringify('3m'));
    act(() => resetTvcStoreForTests());
    expect(renderHook(() => useTvcTf()).result.current[0]).toBe(TVC_DEFAULT_TF);
  });
  it('useTvcIndicators: starts at volume; add / edit / remove are written; a second RSI is refused', () => {
    const { result } = renderHook(() => useTvcIndicators());
    expect(result.current.list).toEqual(TVC_IND_START);
    act(() => result.current.add('rsi'));
    act(() => result.current.add('rsi'));
    expect(result.current.list.map((i) => i.kind)).toEqual(['vol', 'rsi']);
    const id = result.current.list[1].id;
    act(() => result.current.edit(id, { len: 7 }));
    expect(result.current.list[1].len).toBe(7);
    expect(JSON.parse(window.localStorage.getItem(TVC_IND_KEY)!)[1].len).toBe(7);
    act(() => result.current.remove(id));
    expect(result.current.list.map((i) => i.kind)).toEqual(['vol']);
  });
  it('useTvcDrawings: per symbol (folded), add / remove / clear written', () => {
    const d: TvcDrawing = { id: 'h1', kind: 'hline', p: 1.5, color: TVC_DRAW_COLOR };
    const { result } = renderHook(() => useTvcDrawings('BRK.B'));
    act(() => result.current.add(d, ''));
    expect(result.current.set).toEqual({ basis: '', items: [d] });
    expect(renderHook(() => useTvcDrawings('MU')).result.current.set.items).toEqual([]);
    expect(Object.keys(JSON.parse(window.localStorage.getItem(TVC_DRAW_KEY)!))).toEqual(['BRK-B']);
    act(() => resetTvcStoreForTests());
    const again = renderHook(() => useTvcDrawings('brk-b'));
    expect(again.result.current.set.items).toEqual([d]);
    act(() => again.result.current.remove('h1'));
    expect(again.result.current.set.items).toEqual([]);
    act(() => again.result.current.add(d, null));
    act(() => again.result.current.clear('2026-12-07:22:1'));
    expect(again.result.current.set.items).toEqual([]);
  });
  it('useTvcTf: ONE last-used frame for every card, remembered', () => {
    const a = renderHook(() => useTvcTf());
    expect(a.result.current[0]).toBe(TVC_DEFAULT_TF);
    act(() => a.result.current[1]('15m'));
    const b = renderHook(() => useTvcTf());
    expect(b.result.current[0]).toBe('15m');
    expect(JSON.parse(window.localStorage.getItem(TVC_TF_KEY)!)).toBe('15m');
  });
});
