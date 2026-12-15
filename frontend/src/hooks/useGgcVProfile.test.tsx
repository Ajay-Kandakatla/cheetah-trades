/* 📊🅰️ useGgcVProfile — the cards' OWN 📊 tick (2026-12-15, spec aplusvp rev 2 §3.3 / §4 WP fe-wire). Ajay, verbatim: "Can I
 * get volume profile in past A+ too please default on on all the charts". Starts ON with nothing stored; a toggle stores
 * '0' / removes the key. NEGATIVES [C4]: the 👀 Watch's `ggw.vprofile = '0'` leaves it ON; toggling never reads or writes
 * the Watch's key; a stored `ggc.vprofile = '0'` starts it OFF. */
import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { GGC_VPROFILE_KEY } from '../lib/gajjalaCardView';
import { GGW_VPROFILE_KEY } from '../lib/ggwVProfile';
import { useGgcVProfile } from './useGgcVProfile';

function spyStorage(seed: Record<string, string> = {}) {
  const m = new Map<string, string>(Object.entries(seed));
  const touched: string[] = [];
  return {
    m, touched, get length() { return m.size; }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    getItem: (k: string) => { touched.push(`get:${k}`); return m.has(k) ? m.get(k)! : null; },
    setItem: (k: string, v: string) => { touched.push(`set:${k}`); m.set(k, String(v)); },
    removeItem: (k: string) => { touched.push(`remove:${k}`); m.delete(k); },
  };
}
let store = spyStorage();
beforeEach(() => { store = spyStorage(); vi.stubGlobal('localStorage', store); });
afterEach(() => { vi.unstubAllGlobals(); });

describe('📊🅰️ useGgcVProfile', () => {
  it("starts ON with nothing stored; toggle → OFF and '0' stored; a remount stays OFF; toggle back → the key removed", () => {
    const a = renderHook(() => useGgcVProfile());
    expect(a.result.current.on).toBe(true);
    act(() => a.result.current.toggle());
    expect(a.result.current.on).toBe(false);
    expect(store.m.get(GGC_VPROFILE_KEY)).toBe('0');
    a.unmount();
    const b = renderHook(() => useGgcVProfile());
    expect(b.result.current.on).toBe(false);
    act(() => b.result.current.toggle());
    expect(b.result.current.on).toBe(true);
    expect(store.m.has(GGC_VPROFILE_KEY)).toBe(false);
  });
  it("NEGATIVE [C4] the Watch's ggw.vprofile = '0' stored → still ON", () => {
    store.m.set(GGW_VPROFILE_KEY, '0');
    const { result } = renderHook(() => useGgcVProfile());
    expect(result.current.on).toBe(true);
  });
  it("NEGATIVE [C4] toggling never reads or writes ggw.vprofile", () => {
    store.m.set(GGW_VPROFILE_KEY, '0');
    const { result } = renderHook(() => useGgcVProfile());
    act(() => result.current.toggle());
    act(() => result.current.toggle());
    expect(store.touched.filter((t) => t.endsWith(`:${GGW_VPROFILE_KEY}`))).toEqual([]);
    expect(store.m.get(GGW_VPROFILE_KEY)).toBe('0');
    expect(store.touched.some((t) => t === `set:${GGC_VPROFILE_KEY}`)).toBe(true);
  });
  it("NEGATIVE a stored ggc.vprofile = '0' → starts OFF", () => {
    store.m.set(GGC_VPROFILE_KEY, '0');
    const { result } = renderHook(() => useGgcVProfile());
    expect(result.current.on).toBe(false);
  });
});
