/* 📍 useGgwPbLines / useGgwPbTile (2026-12-02, spec pblines rev 5 §3.4 / §4.4, WP fe-core). Ajay 2026-12-02: "Can you add
 * a new logic to add good potential entry lines on these watch lists.. Like after pull backs like now line vs Better
 * entries based on the AMD or ICT type of logic please". 🔴 Outside Gajjala's playbook; display only; UNMEASURED.
 * Default ON; a toggle stores '0' / '1'; NEGATIVE no provider → the served tile unchanged (the SAME object); provider on →
 * the SAME object; provider off → the 📍 lines hidden, stable across re-renders. */
import { act, renderHook } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { CmLine } from '../lib/chartMaps';
import { GGW_PB_KEY, GGW_PB_SRC, GGW_PB_TONE } from '../lib/ggwPbLines';
import { GgwPbCtx, useGgwPbLines, useGgwPbTile, type GgwPbCtxValue } from './useGgwPbLines';

function memStorage(): Storage {
  const m = new Map<string, string>();
  return {
    get length() { return m.size; }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
  } as Storage;
}
const gg = { price: 3.6, label: 'served-gg', tone: 'gg_enter', src: 'gg', kind: 'trigger' } as CmLine;
const p1 = { price: 3.42, label: 'served-pb', tone: GGW_PB_TONE, src: GGW_PB_SRC, kind: 'fvg', ctx: true } as CmLine;
const tile = { symbol: 'ZONE', lines: [gg, p1] };
const wrap = (v: GgwPbCtxValue | null) => ({ children }: { children: ReactNode }) => (
  <GgwPbCtx.Provider value={v}>{children}</GgwPbCtx.Provider>
);

beforeEach(() => { vi.stubGlobal('localStorage', memStorage()); });
afterEach(() => { vi.unstubAllGlobals(); });

describe('useGgwPbLines — the ▾ 📍 box', () => {
  it("default ON; toggle → '0' stored; a remount stays off; toggle back → '1'", () => {
    const a = renderHook(() => useGgwPbLines());
    expect(a.result.current.on).toBe(true);
    act(() => a.result.current.toggle());
    expect(a.result.current.on).toBe(false);
    expect(localStorage.getItem(GGW_PB_KEY)).toBe('0');
    a.unmount();
    const b = renderHook(() => useGgwPbLines());
    expect(b.result.current.on).toBe(false);
    act(() => b.result.current.toggle());
    expect(b.result.current.on).toBe(true);
    expect(localStorage.getItem(GGW_PB_KEY)).toBe('1');
  });
  it("NEGATIVE a stored '0' starts off", () => {
    localStorage.setItem(GGW_PB_KEY, '0');
    expect(renderHook(() => useGgwPbLines()).result.current.on).toBe(false);
  });
});

describe('useGgwPbTile', () => {
  it('NEGATIVE no provider → the served tile unchanged (the SAME object, 📍 lines kept)', () => {
    const { result } = renderHook(() => useGgwPbTile(tile));
    expect(result.current).toBe(tile);
    expect(result.current.lines).toHaveLength(2);
  });
  it('NEGATIVE provider on → the SAME object', () => {
    const { result } = renderHook(() => useGgwPbTile(tile), { wrapper: wrap({ on: true, note: null }) });
    expect(result.current).toBe(tile);
  });
  it('provider off → the 📍 lines hidden (GG\'s kept); stable across re-renders and a new ctx object; back on → the tile', () => {
    let value: GgwPbCtxValue = { on: false, note: 'served-note' };
    const Wrapper = ({ children }: { children: ReactNode }) => <GgwPbCtx.Provider value={value}>{children}</GgwPbCtx.Provider>;
    const { result, rerender } = renderHook(() => useGgwPbTile(tile), { wrapper: Wrapper });
    const first = result.current;
    expect(first).not.toBe(tile);
    expect(first.lines).toEqual([gg]);
    expect(first.lines[0]).toBe(gg);
    value = { on: false, note: 'served-note' };
    rerender();
    expect(result.current).toBe(first);
    value = { on: true, note: null };
    rerender();
    expect(result.current).toBe(tile);
    expect(tile.lines).toHaveLength(2);
  });
});
