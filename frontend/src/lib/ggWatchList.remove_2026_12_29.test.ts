/* removeGgw — the always-DELETE remove on the old board's route (spec watch_mine §3.2, fe-store, 2026-12-29). The ✕ of Ajay's
 * Watch List is removeMineOnly since 2026-12-29 (ggWatchList.mineOnly_2026_12_29.test.ts).
 * NEGATIVES: a name off the local list still sends DELETE, never POST; nothing moves before the answer; a served error's
 * `symbols: []` is never applied; HTTP / throw / non-JSON say GGW_REMOVE_FAILED; busy or an unread list asks nothing. */
import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { GGW_LIST_PATH, GGW_REMOVE_FAILED, loadGgwList, removeGgw, resetGgwList, toggleGgw, useGgwList } from './ggWatchList';

const LABELS = { add: '➕ Watch', remove: '➖ Watch', add_title: 'Add {sym}', remove_title: 'Remove {sym}' };
const list = (symbols: string[]) => ({ state: 'ok', symbols, max: 18, full: false, full_text: null, labels: LABELS });
const json = (body: unknown) => ({ ok: true, json: () => Promise.resolve(body) });

type Call = { url: string; method: string; init?: RequestInit };
let calls: Call[];
let served: string[];                       // what the list GET answers now
let write: () => unknown;                   // the DELETE / POST response (may throw or reject)

const writes = () => calls.filter((c) => c.method !== 'GET');
const gets = () => calls.filter((c) => c.method === 'GET');

/** A mounted reader over a good first read; `calls` then starts empty. */
async function mounted(symbols: string[]) {
  served = symbols;
  const { result } = renderHook(() => useGgwList());
  await act(async () => { await loadGgwList(); });
  expect(result.current.phase).toBe('ok');
  expect(result.current.symbols).toEqual(symbols);
  calls = [];
  return result;
}

beforeEach(() => {
  resetGgwList();
  calls = [];
  served = [];
  write = () => json(null);
  vi.stubGlobal('fetch', vi.fn((url: string, init?: RequestInit) => {
    const c = { url: String(url), method: init?.method ?? 'GET', init };
    calls.push(c);
    return c.method === 'GET' ? Promise.resolve(json(list(served))) : write();
  }));
});
afterEach(() => { vi.unstubAllGlobals(); });

describe('removeGgw', () => {
  it('removed → one DELETE, the store takes the answer list, then one forced list GET', async () => {
    const st = await mounted(['OMH', 'AMD']);
    write = () => { served = ['AMD']; return Promise.resolve(json({ state: 'removed', symbols: ['AMD'], symbol: 'OMH', text: 'OMH removed' })); };
    let ans: unknown;
    await act(async () => { ans = await removeGgw(' OMH '); });
    expect(ans).toEqual({ ok: true, state: 'removed', text: 'OMH removed' });
    expect(writes()).toHaveLength(1);
    expect(writes()[0].method).toBe('DELETE');
    expect(writes()[0].url.endsWith(`${GGW_LIST_PATH}/OMH`)).toBe(true);
    expect(writes()[0].init).toMatchObject({ credentials: 'include', cache: 'no-store' });
    expect(gets()).toHaveLength(1);
    expect(gets()[0].url.endsWith(GGW_LIST_PATH)).toBe(true);
    expect(calls.map((c) => c.method)).toEqual(['DELETE', 'GET']);
    expect(st.current.symbols).toEqual(['AMD']);
    expect(st.current.busy).toBeNull();
  });

  it('the store takes the DELETE answer itself, even when the refresh after it fails', async () => {
    const st = await mounted(['OMH', 'AMD']);
    write = () => {
      vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new Error('down'))));
      return Promise.resolve(json({ state: 'removed', symbols: ['AMD'], symbol: 'OMH', text: 't' }));
    };
    await act(async () => { await removeGgw('OMH'); });
    expect(st.current.phase).toBe('ok');
    expect(st.current.symbols).toEqual(['AMD']);
  });

  it('NEGATIVE: a name NOT on the local list still sends DELETE, never POST; absent → ok', async () => {
    await mounted(['AMD']);
    write = () => Promise.resolve(json({ state: 'absent', symbols: ['AMD'], symbol: 'OMH', text: 'OMH was not on your watch' }));
    let ans: unknown;
    await act(async () => { ans = await removeGgw('OMH'); });
    expect(ans).toEqual({ ok: true, state: 'absent', text: 'OMH was not on your watch' });
    expect(writes().map((c) => c.method)).toEqual(['DELETE']);
  });

  it('dismissed (off his list, an auto seat pulled) → ok with the served text [C6]', async () => {
    const st = await mounted(['AMD']);
    write = () => Promise.resolve(json({ state: 'dismissed', symbols: ['AMD'], symbol: 'OMH', text: 'OMH taken off' }));
    let ans: unknown;
    await act(async () => { ans = await removeGgw('OMH'); });
    expect(ans).toEqual({ ok: true, state: 'dismissed', text: 'OMH taken off' });
    expect(st.current.symbols).toEqual(['AMD']);
  });

  it('NEGATIVE: never optimistic — the name stays, busy, until the answer lands', async () => {
    const st = await mounted(['OMH', 'AMD']);
    let land!: (v: unknown) => void;
    write = () => new Promise((res) => { land = res; });
    let p!: Promise<unknown>;
    await act(async () => { p = removeGgw('OMH'); await Promise.resolve(); await Promise.resolve(); });
    expect(writes()).toHaveLength(1);
    expect(st.current.symbols).toEqual(['OMH', 'AMD']);
    expect(st.current.busy).toBe('OMH');
    served = ['AMD'];
    await act(async () => { land(json({ state: 'removed', symbols: ['AMD'], text: 't' })); await p; });
    expect(st.current.symbols).toEqual(['AMD']);
    expect(st.current.busy).toBeNull();
  });

  /** Every symbols list the store showed from here on: the forced GET must not mask a wrong write. */
  async function removeAndWatch(st: { current: { symbols: string[] } }, sym: string) {
    let hold!: (v: unknown) => void;
    const inner = globalThis.fetch as unknown as (u: string, i?: RequestInit) => unknown;
    vi.stubGlobal('fetch', vi.fn((u: string, i?: RequestInit) => {
      if ((i?.method ?? 'GET') !== 'GET') return inner(u, i);
      calls.push({ url: String(u), method: 'GET', init: i });
      return new Promise((res) => { hold = res; });                    // the refresh is held back
    }));
    let ans: unknown;
    await act(async () => { ans = await removeGgw(sym); });
    await act(async () => { await Promise.resolve(); });
    const beforeRefresh = st.current.symbols;
    await act(async () => { hold(json(list(served))); await Promise.resolve(); });
    return { ans, beforeRefresh };
  }

  it('NEGATIVE: a served error → not ok, its text, and its symbols: [] is never applied', async () => {
    const st = await mounted(['OMH', 'AMD']);
    const text = 'The watch list could not be saved — try again';
    write = () => Promise.resolve(json({ state: 'error', symbols: [], symbol: 'OMH', text }));
    const { ans, beforeRefresh } = await removeAndWatch(st, 'OMH');
    expect(ans).toEqual({ ok: false, state: 'error', text });
    expect(beforeRefresh).toEqual(['OMH', 'AMD']);
    expect(gets()).toHaveLength(1);
  });

  it('NEGATIVE: a non-error state whose list still holds the name (any spelling) → not ok', async () => {
    const st = await mounted(['BRK.B', 'AMD']);
    write = () => Promise.resolve(json({ state: 'removed', symbols: ['BRK.B', 'AMD'], text: 'said removed' }));
    const { ans, beforeRefresh } = await removeAndWatch(st, 'brk-b');
    expect(ans).toEqual({ ok: false, state: 'removed', text: 'said removed' });
    expect(beforeRefresh).toEqual(['BRK.B', 'AMD']);
  });

  it('NEGATIVE: no state, or no symbols list, is never ok', async () => {
    await mounted(['OMH']);
    for (const body of [{ symbols: [] }, { state: 7, symbols: [] }, { state: 'removed' }, { state: 'removed', symbols: 'AMD' }]) {
      write = () => Promise.resolve(json(body));
      let ans: { ok: boolean } | undefined;
      await act(async () => { ans = await removeGgw('OMH'); });
      expect(ans?.ok).toBe(false);
    }
  });

  it.each<[string, () => unknown]>([
    ['HTTP 500', () => Promise.resolve({ ok: false, status: 500, json: () => Promise.resolve({ state: 'removed', symbols: [] }) })],
    ['HTTP 404', () => Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({ detail: 'Not Found' }) })],
    ['a network reject', () => Promise.reject(new Error('down'))],
    ['a sync throw', () => { throw new Error('boom'); }],
    ['non-JSON', () => Promise.resolve({ ok: true, json: () => Promise.reject(new SyntaxError('<html>')) })],
    ['JSON null', () => Promise.resolve(json(null))],
    ['a JSON string', () => Promise.resolve(json('removed'))],
    ['a JSON array', () => Promise.resolve(json([]))],
  ])('NEGATIVE: %s → GGW_REMOVE_FAILED, the list as it was, busy cleared, one refresh', async (_name, w) => {
    const st = await mounted(['OMH', 'AMD']);
    write = w;
    const { ans, beforeRefresh } = await removeAndWatch(st, 'OMH');
    expect(ans).toEqual({ ok: false, state: null, text: GGW_REMOVE_FAILED });
    expect(beforeRefresh).toEqual(['OMH', 'AMD']);
    expect((st.current as unknown as { busy: string | null }).busy).toBeNull();
    expect(writes().map((c) => c.method)).toEqual(['DELETE']);
    expect(gets()).toHaveLength(1);
  });

  it('NEGATIVE: a blank symbol, an unread list and a hidden (owner_only) list ask nothing', async () => {
    const none = { ok: false, state: null, text: null };
    expect(await removeGgw('OMH')).toEqual(none);                       // idle
    expect(calls).toHaveLength(0);
    await mounted(['OMH']);
    expect(await removeGgw('   ')).toEqual(none);
    expect(calls).toHaveLength(0);
    resetGgwList();
    vi.stubGlobal('fetch', vi.fn((url: string, init?: RequestInit) => {
      calls.push({ url: String(url), method: init?.method ?? 'GET' });
      return Promise.resolve(json({ state: 'owner_only', reason: 'r', title: 't' }));
    }));
    await act(async () => { await loadGgwList(); });
    expect(await removeGgw('OMH')).toEqual(none);
    expect(writes()).toHaveLength(0);
  });

  it('NEGATIVE: while a write is in flight a second remove asks nothing', async () => {
    const st = await mounted(['OMH', 'AMD']);
    let land!: (v: unknown) => void;
    write = () => new Promise((res) => { land = res; });
    let p!: Promise<unknown>;
    await act(async () => { p = removeGgw('OMH'); await Promise.resolve(); });
    expect(await removeGgw('AMD')).toEqual({ ok: false, state: null, text: null });
    expect(writes()).toHaveLength(1);
    expect(st.current.busy).toBe('OMH');                                // the refusal never clears the first one's busy
    served = ['AMD'];
    await act(async () => { land(json({ state: 'removed', symbols: ['AMD'], text: 't' })); await p; });
    expect(st.current.symbols).toEqual(['AMD']);
  });

  it('NEGATIVE: a list read started before the remove never puts the name back', async () => {
    const st = await mounted(['OMH', 'AMD']);
    const pending: Array<(v: unknown) => void> = [];
    vi.stubGlobal('fetch', vi.fn((_u: string, i?: RequestInit) => ((i?.method ?? 'GET') === 'GET'
      ? new Promise((res) => { pending.push(res); })
      : Promise.resolve(json({ state: 'removed', symbols: ['AMD'], text: 't' })))));
    void loadGgwList(true);
    await act(async () => { await removeGgw('OMH'); });
    await act(async () => { await Promise.resolve(); });
    expect(pending).toHaveLength(2);
    await act(async () => { pending[1](json(list(['AMD']))); await Promise.resolve(); });
    await act(async () => { pending[0](json(list(['OMH', 'AMD']))); await Promise.resolve(); await Promise.resolve(); });
    expect(st.current.symbols).toEqual(['AMD']);
  });

  it('toggleGgw is unchanged: off the list it still POSTs, on the list it still DELETEs', async () => {
    await mounted(['AMD']);
    write = () => { served = ['AMD', 'OMH']; return Promise.resolve(json({ state: 'added', symbols: served, text: 't' })); };
    await act(async () => { await toggleGgw('OMH'); });
    write = () => { served = ['AMD']; return Promise.resolve(json({ state: 'removed', symbols: served, text: 't' })); };
    await act(async () => { await toggleGgw('OMH'); });
    expect(writes().map((c) => c.method)).toEqual(['POST', 'DELETE']);
  });
});
