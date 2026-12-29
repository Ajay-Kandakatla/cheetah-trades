/* ⇄ TV-style chart — what is remembered (tvchart rev 2 §3.4, fe-lib, 2026-12-06). Ajay 2026-12-06: "Give me a toggle
 * for traderview.. I will add the indicators manually." NEGATIVES: a denial is never stored, a throwing localStorage
 * (private window) never throws and keeps the choice for the visit, corrupt JSON → the defaults.
 * 2026-12-07 (tvdefault rev 2 §3.1 / §4.1, fe-lib) — Ajay 2026-12-07: "Can you default trading view on the top not the
 * button on the chart itself the house button but on the top. Also make it available on all Gajjals tabs and hide the
 * gajjals audited tab.. Not using it". The per-card mode tests are re-pinned to the ONE pick (default tv); NEGATIVES: junk
 * picks → tv, the old `tvc.mode` key never read or written, a card fall-back never stored and cleared by the top switch. */
import { act, cleanup, renderHook } from '@testing-library/react';
import { useContext } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { TVC_DEFAULT_TF } from './tvcBars';
import { TVC_IND_START, tvcNewInd } from './tvcIndicators';
import { TVC_DRAW_COLOR, type TvcDrawing } from './tvcDrawings';
import {
  TVC_AUDIENCE, TVC_CHART_DEFAULT, TVC_CHART_KEY, TVC_DRAW_KEY, TVC_EMA50_KEY, TVC_IND_KEY, TVC_TF_KEY, TvcScopeContext,
  resetTvcStoreForTests, tvcCleanChart, tvcDeny, useTvcCardHouse, useTvcChart, useTvcDrawings, useTvcIndicators, useTvcTf,
} from './tvcStore';
import { tvcPickForTests } from '../test/tvcPick';

const OLD_MODE_KEY = 'tvc.mode';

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

describe('the ONE chart pick — pure', () => {
  it('the default is tv; tv / house kept exactly', () => {
    expect(TVC_CHART_DEFAULT).toBe('tv');
    expect(tvcCleanChart('house')).toBe('house');
    expect(tvcCleanChart('tv')).toBe('tv');
  });
  it('NEGATIVE: junk, other casing, an old mode object → tv', () => {
    for (const j of [undefined, null, 'TV', 'House', 'HOUSE', ' house', 1, 0, true, false, {}, [], ['house'],
      { all: true, on: [], off: [] }]) expect(tvcCleanChart(j)).toBe('tv');
  });
  it('the keys are exactly the four tvc.* names; the audience ships owner', () => {
    expect([TVC_CHART_KEY, TVC_IND_KEY, TVC_DRAW_KEY, TVC_TF_KEY]).toEqual(['tvc.chart', 'tvc.indicators', 'tvc.drawings', 'tvc.tf']);
    expect(TVC_AUDIENCE).toBe('owner');
  });
  it('source: the literal TVC_AUDIENCE line (contract check 6) stays; no TVC_MODE_KEY and no per-card mode API', async () => {
    const src = (await import('./tvcStore.ts?raw')).default as string;
    expect(src).toContain("export const TVC_AUDIENCE: 'owner' | 'signed_in' = 'owner';");
    for (const gone of ['TVC_MODE_KEY', 'TVC_MODE_MAX', 'tvcIsOn', 'tvcFlip', 'tvcSetAll', 'tvcCleanMode', 'useTvcOn']) {
      expect(src).not.toContain(gone);
    }
  });
  it("TvcScopeContext's default is null (no provider = nowhere)", () => {
    expect(renderHook(() => useContext(TvcScopeContext)).result.current).toBeNull();
  });
});

describe('useTvcChart + useTvcCardHouse', () => {
  it('no stored key → tv; setChart(house) writes "house" under tvc.chart and is remembered across a re-load', () => {
    const { result } = renderHook(() => useTvcChart());
    expect(result.current.chart).toBe('tv');
    expect(window.localStorage.getItem(TVC_CHART_KEY)).toBeNull();
    act(() => result.current.setChart('house'));
    expect(result.current.chart).toBe('house');
    expect(window.localStorage.getItem(TVC_CHART_KEY)).toBe('"house"');
    act(() => resetTvcStoreForTests());
    expect(renderHook(() => useTvcChart()).result.current.chart).toBe('house');
  });
  it('NEGATIVE: a junk stored pick → tv; a junk setChart value is refused', () => {
    window.localStorage.setItem(TVC_CHART_KEY, '"HOUSE"');
    act(() => resetTvcStoreForTests());
    const { result } = renderHook(() => useTvcChart());
    expect(result.current.chart).toBe('tv');
    act(() => result.current.setChart('nope' as 'tv'));
    expect(result.current.chart).toBe('tv');
    expect(window.localStorage.getItem(TVC_CHART_KEY)).toBe('"HOUSE"');
  });
  it('NEGATIVE: the old tvc.mode key is never read and never written', () => {
    const old = '{"all":false,"on":["JEM"],"off":[]}';
    window.localStorage.setItem(OLD_MODE_KEY, old);
    act(() => resetTvcStoreForTests());
    const { result } = renderHook(() => useTvcChart());
    expect(result.current.chart).toBe('tv');
    act(() => result.current.setChart('house'));
    act(() => result.current.setChart('tv'));
    expect(window.localStorage.getItem(OLD_MODE_KEY)).toBe(old);
    window.localStorage.setItem(OLD_MODE_KEY, '{"all":true,"on":[],"off":[]}');
    window.localStorage.removeItem(TVC_CHART_KEY);
    act(() => resetTvcStoreForTests());
    expect(renderHook(() => useTvcChart()).result.current.chart).toBe('tv');
  });
  it('a card fall-back: that card only (folded), never stored; cleared by setChart either way, also when unchanged', () => {
    const jem = renderHook(() => useTvcCardHouse('JEM'));
    const other = renderHook(() => useTvcCardHouse('MU'));
    const top = renderHook(() => useTvcChart());
    expect(jem.result.current.house).toBe(false);
    const before = JSON.stringify(Object.fromEntries(Array.from({ length: window.localStorage.length },
      (_, i) => [window.localStorage.key(i), window.localStorage.getItem(window.localStorage.key(i)!)])));
    act(() => jem.result.current.fall());
    expect(jem.result.current.house).toBe(true);
    expect(renderHook(() => useTvcCardHouse(' jem ')).result.current.house).toBe(true);
    expect(other.result.current.house).toBe(false);
    const after = JSON.stringify(Object.fromEntries(Array.from({ length: window.localStorage.length },
      (_, i) => [window.localStorage.key(i), window.localStorage.getItem(window.localStorage.key(i)!)])));
    expect(after).toBe(before);
    expect(top.result.current.chart).toBe('tv');
    act(() => top.result.current.setChart('tv'));
    expect(jem.result.current.house).toBe(false);
    act(() => jem.result.current.fall());
    act(() => top.result.current.setChart('house'));
    expect(jem.result.current.house).toBe(false);
  });
  it('BRK.B == BRK-B for a fall-back', () => {
    const a = renderHook(() => useTvcCardHouse('brk.b'));
    act(() => a.result.current.fall());
    expect(renderHook(() => useTvcCardHouse('BRK-B')).result.current.house).toBe(true);
  });
  it('NEGATIVE: fall on an empty / blank / non-string symbol changes nothing', () => {
    const watcher = renderHook(() => useTvcCardHouse('JEM'));
    for (const junk of ['', '   ', null, undefined, 5]) {
      const h = renderHook(() => useTvcCardHouse(junk as string));
      act(() => h.result.current.fall());
      expect(h.result.current.house).toBe(false);
    }
    expect(renderHook(() => useTvcCardHouse('')).result.current.house).toBe(false);
    expect(watcher.result.current.house).toBe(false);
  });
  it('NEGATIVE: a page re-load forgets every fall-back', () => {
    const h = renderHook(() => useTvcCardHouse('JEM'));
    act(() => h.result.current.fall());
    act(() => resetTvcStoreForTests());
    expect(renderHook(() => useTvcCardHouse('JEM')).result.current.house).toBe(false);
  });
  it('the test seam: tvcPickForTests seeds the pick and forgets the in-memory store', () => {
    const { result } = renderHook(() => useTvcChart());
    expect(result.current.chart).toBe('tv');
    act(() => tvcPickForTests('house'));
    expect(result.current.chart).toBe('house');
    expect(window.localStorage.getItem(TVC_CHART_KEY)).toBe('"house"');
    act(() => tvcPickForTests('tv'));
    expect(result.current.chart).toBe('tv');
  });
});

describe('hooks + localStorage', () => {
  it('NEGATIVE: tvcDeny() → denied true, never written to localStorage; a fresh page load forgets it', () => {
    const { result } = renderHook(() => useTvcChart());
    expect(result.current.denied).toBe(false);
    act(() => tvcDeny());
    expect(result.current.denied).toBe(true);
    for (let i = 0; i < window.localStorage.length; i++) {
      expect(window.localStorage.getItem(window.localStorage.key(i)!)).not.toMatch(/denied/);
    }
    act(() => resetTvcStoreForTests());
    expect(renderHook(() => useTvcChart()).result.current.denied).toBe(false);
  });
  it('NEGATIVE: a throwing localStorage (private window) → no throw, the choice lasts the visit', () => {
    vi.stubGlobal('localStorage', blockedStorage());
    act(() => resetTvcStoreForTests());
    const { result } = renderHook(() => useTvcChart());
    expect(result.current.chart).toBe('tv');
    expect(() => act(() => result.current.setChart('house'))).not.toThrow();
    expect(result.current.chart).toBe('house');
    const card = renderHook(() => useTvcCardHouse('ABTS'));
    expect(() => act(() => card.result.current.fall())).not.toThrow();
    expect(card.result.current.house).toBe(true);
    expect(() => act(() => tvcPickForTests('house'))).not.toThrow();
    const tf = renderHook(() => useTvcTf());
    act(() => tf.result.current[1]('1h'));
    expect(tf.result.current[0]).toBe('1h');
  });
  it('NEGATIVE: corrupt JSON in every key → the defaults', () => {
    for (const k of [TVC_CHART_KEY, TVC_IND_KEY, TVC_DRAW_KEY, TVC_TF_KEY]) window.localStorage.setItem(k, '{not json');
    act(() => resetTvcStoreForTests());
    expect(renderHook(() => useTvcChart()).result.current).toMatchObject({ chart: 'tv', denied: false });
    expect(renderHook(() => useTvcIndicators()).result.current.list).toEqual(TVC_IND_START);
    expect(renderHook(() => useTvcDrawings('ABTS')).result.current.set).toEqual({ basis: null, items: [] });
    expect(renderHook(() => useTvcTf()).result.current[0]).toBe(TVC_DEFAULT_TF);
    window.localStorage.setItem(TVC_TF_KEY, JSON.stringify('3m'));
    act(() => resetTvcStoreForTests());
    expect(renderHook(() => useTvcTf()).result.current[0]).toBe(TVC_DEFAULT_TF);
  });
  it('useTvcIndicators [relayed]: starts at 9 / 21 / 50 EMA + VWAP + volume; add / edit / remove are written; a second RSI is refused', () => {
    const { result } = renderHook(() => useTvcIndicators());
    expect(result.current.list).toEqual(TVC_IND_START);
    expect(result.current.list.map((i) => i.id)).toEqual(['ema-1', 'ema-2', 'ema-3', 'vwap-1', 'vol-1']);
    act(() => result.current.add('rsi'));
    act(() => result.current.add('rsi'));
    expect(result.current.list.map((i) => i.kind)).toEqual(['ema', 'ema', 'ema', 'vwap', 'vol', 'rsi']);
    const id = result.current.list[5].id;
    act(() => result.current.edit(id, { len: 7 }));
    expect(result.current.list[5].len).toBe(7);
    expect(JSON.parse(window.localStorage.getItem(TVC_IND_KEY)!)[5].len).toBe(7);
    act(() => result.current.remove(id));
    expect(result.current.list).toEqual(TVC_IND_START);
  });
  it('NEGATIVE [relayed]: a stored [] stays []; a stored volume-only list stays exactly that list', () => {
    window.localStorage.setItem(TVC_IND_KEY, '[]');
    act(() => resetTvcStoreForTests());
    expect(renderHook(() => useTvcIndicators()).result.current.list).toEqual([]);
    const volOnly = [tvcNewInd('vol', [])!];
    window.localStorage.setItem(TVC_IND_KEY, JSON.stringify(volOnly));
    act(() => resetTvcStoreForTests());
    expect(renderHook(() => useTvcIndicators()).result.current.list).toEqual(volOnly);
  });
  describe('the one-time 50 EMA on a saved list (2026-12-28)', () => {
    const ema = (len: number, on = true) => ({ id: `e${len}`, kind: 'ema' as const, on, color: '#123456', len });
    const lens = (l: { kind: string; len?: number }[]) => l.map((i) => (i.kind === 'ema' ? i.len : i.kind));
    const open = (list: unknown) => {
      window.localStorage.setItem(TVC_IND_KEY, JSON.stringify(list));
      act(() => resetTvcStoreForTests());
      return renderHook(() => useTvcIndicators()).result;
    };
    const reload = () => { act(() => resetTvcStoreForTests()); return renderHook(() => useTvcIndicators()).result; };

    it('is in memory only: nothing is written until he edits; his edit writes the list and the marker', () => {
      const saved = [ema(9), ema(21), tvcNewInd('vol', [])!];
      const r = open(saved);
      expect(lens(r.current.list)).toEqual([9, 21, 50, 'vol']);
      expect(JSON.parse(window.localStorage.getItem(TVC_IND_KEY)!)).toEqual(saved);
      expect(window.localStorage.getItem(TVC_EMA50_KEY)).toBeNull();
      act(() => r.current.edit('e9', { len: 10 }));
      expect(window.localStorage.getItem(TVC_EMA50_KEY)).not.toBeNull();
      expect(lens(reload().current.list)).toEqual([10, 21, 50, 'vol']);
    });
    it('NEGATIVE: a 50 he removes, or switches off, never comes back', () => {
      const r = open([ema(9), ema(21)]);
      act(() => r.current.remove(r.current.list[2].id));
      expect(lens(reload().current.list)).toEqual([9, 21]);
      window.localStorage.removeItem(TVC_EMA50_KEY);
      const again = open([ema(9), ema(21)]);
      act(() => again.current.edit(again.current.list[2].id, { on: false }));
      expect(reload().current.list.map((i) => [i.len, i.on])).toEqual([[9, true], [21, true], [50, false]]);
    });
    it('NEGATIVE: a new browser that removes the starting 50 keeps it removed', () => {
      const { result } = renderHook(() => useTvcIndicators());
      act(() => result.current.remove('ema-3'));
      expect(lens(reload().current.list)).toEqual([9, 21, 'vwap', 'vol']);
    });
    it('NEGATIVE: EMAs all off, or a 50 already there → exactly the saved list', () => {
      for (const l of [[ema(9, false), ema(21, false)], [ema(9), ema(50)], [ema(9), ema(50, false)]]) expect(open(l).current.list).toEqual(l);
    });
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
