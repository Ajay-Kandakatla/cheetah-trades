/* 📊 useGgwVProfile / useGgwVpTile (2026-11-29, spec vprofile rev 2 §3.5 / §4 WP fe).
 * Ajay 2026-11-29: "Can you draw me a volume profile with Delta please on our charts in watch list from Previous day
 * market open to current please? Like the one on Trading view".
 * Default ON; a toggle stores '0' / removes the key; NEGATIVE the SAME tile object back with no provider / provider off /
 * no profile for the symbol; on → {...tile, vprofile}, stable across re-renders with the same profile. */
import { act, renderHook } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { GGW_VPROFILE_KEY, parseGgwVProfile, type GgwVProfile } from '../lib/ggwVProfile';
import { GgwVpCtx, useGgwVProfile, useGgwVpOf, useGgwVpTile, type GgwVpCtxValue } from './useGgwVProfile';

function memStorage(): Storage {
  const m = new Map<string, string>();
  return {
    get length() { return m.size; }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
  } as Storage;
}
const PROF: GgwVProfile = parseGgwVProfile({
  rows: [[1, 2, 10, 5]], poc_i: 0, val_i: 0, vah_i: 0, poc: 1.5, val: 1.5, vah: 1.5, lo: 1, hi: 2, buy: 10, sell: 5,
  bars: 3, from_et: null, to_et: null, prev_session: null, prev_missing: false, px_dp: 2, method: 'bar_direction_1m',
  title: 'T', row_text: null, poc_text: null, off_text: null,
})!;
const tile = { symbol: 'ZONE', bars: [] as unknown[] };
const wrap = (v: GgwVpCtxValue | null) => ({ children }: { children: ReactNode }) => (
  <GgwVpCtx.Provider value={v}>{children}</GgwVpCtx.Provider>
);

beforeEach(() => { vi.stubGlobal('localStorage', memStorage()); });
afterEach(() => { vi.unstubAllGlobals(); });

describe('useGgwVProfile — the toggle', () => {
  it("default ON; toggle → '0' stored; a remount stays off; toggle back → the key removed", () => {
    const a = renderHook(() => useGgwVProfile());
    expect(a.result.current.on).toBe(true);
    act(() => a.result.current.toggle());
    expect(a.result.current.on).toBe(false);
    expect(localStorage.getItem(GGW_VPROFILE_KEY)).toBe('0');
    a.unmount();
    const b = renderHook(() => useGgwVProfile());
    expect(b.result.current.on).toBe(false);
    act(() => b.result.current.toggle());
    expect(b.result.current.on).toBe(true);
    expect(localStorage.getItem(GGW_VPROFILE_KEY)).toBeNull();
  });
});

describe('useGgwVpTile', () => {
  it('NEGATIVE no provider → the SAME tile object', () => {
    const { result } = renderHook(() => useGgwVpTile(tile));
    expect(result.current).toBe(tile);
  });
  it('NEGATIVE provider off → the SAME tile object', () => {
    const { result } = renderHook(() => useGgwVpTile(tile), { wrapper: wrap({ on: false, by: { ZONE: PROF } }) });
    expect(result.current).toBe(tile);
    expect('vprofile' in result.current).toBe(false);
  });
  it('NEGATIVE no profile for the symbol → the SAME tile object', () => {
    const { result } = renderHook(() => useGgwVpTile(tile), { wrapper: wrap({ on: true, by: { OTHER: PROF } }) });
    expect(result.current).toBe(tile);
  });
  it('on → {...tile, vprofile}; the object is stable across re-renders with the same profile (a new ctx value too)', () => {
    let value: GgwVpCtxValue = { on: true, by: { ZONE: PROF } };
    const Wrapper = ({ children }: { children: ReactNode }) => <GgwVpCtx.Provider value={value}>{children}</GgwVpCtx.Provider>;
    const { result, rerender } = renderHook(() => useGgwVpTile(tile), { wrapper: Wrapper });
    const first = result.current as typeof tile & { vprofile?: GgwVProfile };
    expect(first).not.toBe(tile);
    expect(first.vprofile).toBe(PROF);
    expect(first.symbol).toBe('ZONE');
    expect(first.bars).toBe(tile.bars);
    value = { on: true, by: { ZONE: PROF } };
    rerender();
    expect(result.current).toBe(first);
    value = { on: false, by: { ZONE: PROF } };
    rerender();
    expect(result.current).toBe(tile);
  });
});

/* ⇄📊 2026-12-07 (spec tvvp §3.4, WP-B) — Ajay: "Also anyway to see volume profile from our Trading view chart?"
 * useGgwVpOf: the ONE rule the House tile and the TV chart both read. */
describe('useGgwVpOf (12-07 tvvp)', () => {
  it('provider on + a block for the symbol → THAT object (identity, never a copy)', () => {
    const { result } = renderHook(() => useGgwVpOf('ZONE'), { wrapper: wrap({ on: true, by: { ZONE: PROF } }) });
    expect(result.current).toBe(PROF);
  });
  it('NEGATIVE: no provider → null', () => {
    const { result } = renderHook(() => useGgwVpOf('ZONE'));
    expect(result.current).toBeNull();
  });
  it('NEGATIVE: provider null value → null', () => {
    const { result } = renderHook(() => useGgwVpOf('ZONE'), { wrapper: wrap(null) });
    expect(result.current).toBeNull();
  });
  it('NEGATIVE: 📊 tick off (on:false) → null even with a block', () => {
    const { result } = renderHook(() => useGgwVpOf('ZONE'), { wrapper: wrap({ on: false, by: { ZONE: PROF } }) });
    expect(result.current).toBeNull();
  });
  it('NEGATIVE: symbol absent from the board map → null', () => {
    const { result } = renderHook(() => useGgwVpOf('ZONE'), { wrapper: wrap({ on: true, by: { OTHER: PROF } }) });
    expect(result.current).toBeNull();
  });
  it('useGgwVpTile reads the same rule: on → the tile carries the SAME object useGgwVpOf answers', () => {
    const w = wrap({ on: true, by: { ZONE: PROF } });
    const a = renderHook(() => ({ of: useGgwVpOf('ZONE'), t: useGgwVpTile(tile) }), { wrapper: w });
    expect((a.result.current.t as any).vprofile).toBe(a.result.current.of);
  });
});
