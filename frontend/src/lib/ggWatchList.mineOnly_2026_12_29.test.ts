/* removeMineOnly: the list-only remove behind ✕ on Ajay's Watch List (2026-12-29). NEGATIVES: it never asks the old remove
 * route, never moves a row before the answer, never applies a served error's empty list, and never fails in silence; the old
 * remove and the ➕ / ➖ toggle never ask the new route. */
import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { CW_MINE_PATH } from './cwMine';
import {
  GGW_LIST_PATH, GGW_SAVE_FAILED, loadGgwList, removeGgw, removeMineOnly, resetGgwList, toggleGgw, useGgwList, type GgwRemoveAnswer,
} from './ggWatchList';

const LABELS = { add: '➕ Watch', remove: '➖ Watch', add_title: 'Add {sym}', remove_title: 'Remove {sym}' };
const json = (body: unknown) => ({ ok: true, json: () => Promise.resolve(body) });
let calls: string[];
let served: string[];
let write: () => unknown;
let refresh: null | (() => unknown);                           // the list read after a write, when a test holds it

async function mounted(symbols: string[]) {
  served = symbols;
  const { result } = renderHook(() => useGgwList());
  await act(async () => { await loadGgwList(); });
  expect(result.current.symbols).toEqual(symbols);
  calls = [];
  return result;
}
const remove = async (s: string) => { let a!: GgwRemoveAnswer; await act(async () => { a = await removeMineOnly(s); }); return a; };

beforeEach(() => {
  resetGgwList(); calls = []; served = []; refresh = null;
  write = () => json(null);
  vi.stubGlobal('fetch', vi.fn((url: string, init?: RequestInit) => {
    const method = init?.method ?? 'GET';
    calls.push(`${method} ${String(url).replace(/^.*(?=\/chart-maps)/, '')}`);
    if (method !== 'GET') return write();
    return refresh ? refresh() : Promise.resolve(json({ state: 'ok', symbols: served, max: 18, full: false, full_text: null, labels: LABELS }));
  }));
});
afterEach(() => { vi.unstubAllGlobals(); resetGgwList(); });

describe('removeMineOnly', () => {
  it('removed: one DELETE on his own list\'s route, the answer\'s list, then one list read that shows the name gone', async () => {
    const st = await mounted(['OMH', 'AMD']);
    write = () => { served = ['AMD']; return Promise.resolve(json({ state: 'removed', symbols: ['AMD'], symbol: 'OMH', text: 'OMH removed' })); };
    expect(await remove(' OMH ')).toEqual({ ok: true, state: 'removed', text: 'OMH removed' });
    expect(calls).toEqual([`DELETE ${CW_MINE_PATH}/OMH`, `GET ${GGW_LIST_PATH}`]);
    expect([st.current.symbols, st.current.busy]).toEqual([['AMD'], null]);
  });
  it('absent (another device took it off first) is ok; NEGATIVE: a name off the local list is still a DELETE, never an add', async () => {
    await mounted(['AMD']);
    write = () => Promise.resolve(json({ state: 'absent', symbols: ['AMD'], symbol: 'OMH', text: 't' }));
    expect(await remove('OMH')).toEqual({ ok: true, state: 'absent', text: 't' });
    expect(calls[0]).toBe(`DELETE ${CW_MINE_PATH}/OMH`);
  });
  it('NEGATIVE: CRML off leaves CRMX', async () => {
    const st = await mounted(['CRML', 'CRMX']);
    write = () => { served = ['CRMX']; return Promise.resolve(json({ state: 'removed', symbols: ['CRMX'], symbol: 'CRML', text: 't' })); };
    expect((await remove('CRML')).ok).toBe(true);
    expect(calls[0]).toBe(`DELETE ${CW_MINE_PATH}/CRML`);
    expect(st.current.symbols).toEqual(['CRMX']);
  });
  it('NEGATIVE: never optimistic, and a second tap while it is in flight asks nothing', async () => {
    const st = await mounted(['OMH', 'AMD']);
    let land!: (v: unknown) => void;
    write = () => new Promise((r) => { land = r; });
    let p!: Promise<unknown>;
    await act(async () => { p = removeMineOnly('OMH'); await Promise.resolve(); await Promise.resolve(); });
    expect([st.current.symbols, st.current.busy]).toEqual([['OMH', 'AMD'], 'OMH']);
    expect(await removeMineOnly('AMD')).toEqual({ ok: false, state: null, text: null });
    expect(calls).toHaveLength(1);
    served = ['AMD'];
    await act(async () => { land(json({ state: 'removed', symbols: ['AMD'], text: 't' })); await p; });
    expect(st.current.symbols).toEqual(['AMD']);
  });
  it.each<[string, () => unknown, string | null, string]>([
    ['HTTP 500', () => Promise.resolve({ ok: false, status: 500, json: () => Promise.resolve({ state: 'removed', symbols: [] }) }), null, GGW_SAVE_FAILED],
    ['HTTP 404', () => Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({}) }), null, GGW_SAVE_FAILED],
    ['the network', () => Promise.reject(new Error('down')), null, GGW_SAVE_FAILED],
    ['a sync throw', () => { throw new Error('boom'); }, null, GGW_SAVE_FAILED],
    ['non-JSON', () => Promise.resolve({ ok: true, json: () => Promise.reject(new SyntaxError('<')) }), null, GGW_SAVE_FAILED],
    ['JSON null', () => Promise.resolve(json(null)), null, GGW_SAVE_FAILED],
    ['a string', () => Promise.resolve(json('removed')), null, GGW_SAVE_FAILED],
    ['an array', () => Promise.resolve(json([])), null, GGW_SAVE_FAILED],
    ['a served error, its empty list', () => Promise.resolve(json({ state: 'error', symbols: [], text: 'served words' })), 'error', 'served words'],
    ['a served error with no words', () => Promise.resolve(json({ state: 'error', symbols: [] })), 'error', GGW_SAVE_FAILED],
    ['no list in the answer', () => Promise.resolve(json({ state: 'removed' })), 'removed', GGW_SAVE_FAILED],
  ])('NEGATIVE: %s: not ok, the sentence, the list as it was', async (_n, w, state, text) => {
    const st = await mounted(['OMH', 'AMD']);
    write = w;
    refresh = () => new Promise(() => {});                    // held: a good refresh must not hide a wrong list
    expect(await remove('OMH')).toEqual({ ok: false, state, text });
    expect([st.current.symbols, st.current.busy]).toEqual([['OMH', 'AMD'], null]);
  });
  it('NEGATIVE: a blank name or an unread list asks nothing', async () => {
    const none = { ok: false, state: null, text: null };
    expect(await removeMineOnly('OMH')).toEqual(none);
    await mounted(['OMH']);
    expect(await removeMineOnly('  ')).toEqual(none);
    expect(calls).toEqual([]);
  });
  it('NEGATIVE: a list read started before the remove never puts the name back', async () => {
    const st = await mounted(['OMH', 'AMD']);
    const land: ((v: unknown) => void)[] = [];
    refresh = () => new Promise((r) => { land.push(r); });
    write = () => Promise.resolve(json({ state: 'removed', symbols: ['AMD'], text: 't' }));
    void loadGgwList(true);
    await remove('OMH');
    await act(async () => { land[0](json({ state: 'ok', symbols: ['OMH', 'AMD'], labels: LABELS })); await Promise.resolve(); await Promise.resolve(); });
    expect(st.current.symbols).toEqual(['AMD']);
  });
});

describe('the old route is as it was', () => {
  it('NEGATIVE: removeGgw and the ➕ / ➖ toggle ask the old route, never the new one', async () => {
    await mounted(['OMH', 'AMD']);
    write = () => { served = ['AMD']; return Promise.resolve(json({ state: 'removed', symbols: ['AMD'], text: 't' })); };
    await act(async () => { await removeGgw('OMH'); });
    write = () => { served = ['AMD', 'OMH']; return Promise.resolve(json({ state: 'added', symbols: served, text: 't' })); };
    await act(async () => { await toggleGgw('OMH'); });
    write = () => { served = ['AMD']; return Promise.resolve(json({ state: 'removed', symbols: served, text: 't' })); };
    await act(async () => { await toggleGgw('OMH'); });
    expect(calls.filter((c) => !c.startsWith('GET'))).toEqual([
      `DELETE ${GGW_LIST_PATH}/OMH`, `POST ${GGW_LIST_PATH}/OMH`, `DELETE ${GGW_LIST_PATH}/OMH`,
    ]);
  });
});
