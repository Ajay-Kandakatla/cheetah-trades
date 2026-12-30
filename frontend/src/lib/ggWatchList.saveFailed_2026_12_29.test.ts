/* A ➕ / ➖ whose save failed, the read a page makes when he comes back to it, and two names that share their first letters
 * (Ajay's Watch List acceptance checks, 2026-12-29). NEGATIVES: a failed save never moves the list and always says so; no
 * second read while one is out; CRML never answers for CRMX. */
import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cwMineRows } from './cwMine';
import {
  GGW_ROUTINE_STATES, GGW_SAVE_FAILED, ggwHas, loadGgwList, refreshGgwList, removeGgw, resetGgwList, toggleGgw, useGgwList,
} from './ggWatchList';

const LABELS = { add: '➕ Watch', remove: '➖ Watch', add_title: 'Add {sym}', remove_title: 'Remove {sym}' };
const list = (symbols: string[]) => ({ state: 'ok', symbols, max: 18, full: false, full_text: null, labels: LABELS });
const json = (body: unknown, ok = true) => ({ ok, json: () => Promise.resolve(body) });

let methods: string[];
let served: string[];
let write: () => unknown;
const gets = () => methods.filter((m) => m === 'GET').length;

async function mounted(symbols: string[]) {
  served = symbols;
  const { result } = renderHook(() => useGgwList());
  await act(async () => { await loadGgwList(); });
  expect(result.current).toMatchObject({ phase: 'ok', symbols });
  methods = [];
  return result;
}
beforeEach(() => {
  resetGgwList();
  methods = [];
  write = () => json(null);
  vi.stubGlobal('fetch', vi.fn((_u: string, init?: RequestInit) => {
    const m = init?.method ?? 'GET';
    methods.push(m);
    return m === 'GET' ? Promise.resolve(json(list(served))) : write();
  }));
});
afterEach(() => { vi.unstubAllGlobals(); });

describe('a save that failed', () => {
  const FAULTS: [string, () => unknown][] = [
    ['the request is rejected', () => Promise.reject(new Error('down'))], ['the request throws', () => { throw new Error('x'); }],
    ['HTTP 500', () => json({ state: 'added', symbols: ['OMH', 'AMD'], text: 't' }, false)], ['no JSON', () => ({ ok: true, json: () => Promise.reject(new Error('x')) })],
    ['null', () => json(null)], ['a word', () => json('ok')], ['a list', () => json([])],
  ];
  it.each(FAULTS)('NEGATIVE: %s: an add keeps the list and says so', async (_n, bad) => {
    const st = await mounted(['OMH']);
    const seen: string[][] = [];
    write = () => { seen.push(st.current.symbols); return bad(); };
    await act(async () => { await toggleGgw('AMD'); });
    expect(st.current).toMatchObject({ symbols: ['OMH'], busy: null, msg: { sym: 'AMD', text: GGW_SAVE_FAILED, on: false } });
    expect(seen).toEqual([['OMH']]);
    expect(GGW_ROUTINE_STATES).not.toContain(st.current.msg!.state);          // a routine state would not be printed
  });
  it('NEGATIVE: a failed ➖ keeps the name on, and its line still belongs to the card', async () => {
    const st = await mounted(['OMH', 'AMD']);
    write = () => Promise.reject(new Error('down'));
    await act(async () => { await toggleGgw('AMD'); });
    expect(methods).toEqual(['DELETE', 'GET']);
    expect(st.current).toMatchObject({ symbols: ['OMH', 'AMD'], msg: { sym: 'AMD', text: GGW_SAVE_FAILED, on: true } });
  });
  it('a later good add works and the line is gone', async () => {
    const st = await mounted(['OMH']);
    write = () => Promise.reject(new Error('down'));
    await act(async () => { await toggleGgw('AMD'); });
    write = () => { served = ['OMH', 'AMD']; return json({ state: 'added', symbols: served, text: 'AMD added' }); };
    await act(async () => { await toggleGgw('AMD'); });
    expect(st.current).toMatchObject({ symbols: ['OMH', 'AMD'], msg: { text: 'AMD added', state: 'added', on: true } });
  });
  it('NEGATIVE: a served refusal keeps its own words', async () => {
    const st = await mounted(['OMH']);
    write = () => json({ state: 'error', symbols: [], text: 'served words' });
    await act(async () => { await toggleGgw('AMD'); });
    expect(st.current).toMatchObject({ symbols: ['OMH'], msg: { text: 'served words', state: 'error' } });
  });
  it("the sentence is the backend's own, for an add and a remove alike", async () => {
    const fs: any = await import(/* @vite-ignore */ ('node:' + 'fs'));   // eslint-disable-line @typescript-eslint/no-explicit-any
    const py: string = fs.readFileSync('../backend/chart_maps/gajjala_watch/payload.py', 'utf8');
    const block = /^STORE_TEXT = \{\n([\s\S]*?)^\}/m.exec(py)![1];
    expect([...block.matchAll(/^ {4}"error": "([^"]+)"/gm)].map((m) => m[1])).toEqual([GGW_SAVE_FAILED]);
  });
});

describe('refreshGgwList', () => {
  it('reads again after a good read, and brings what changed elsewhere', async () => {
    const st = await mounted(['OMH']);
    served = ['OMH', 'AMD'];
    await act(async () => { await refreshGgwList(); });
    expect(methods).toEqual(['GET']);
    expect(st.current.symbols).toEqual(['OMH', 'AMD']);
  });
  it('NEGATIVE: nothing is asked while a read is out; after it, one more is', async () => {
    const st = await mounted(['OMH']);
    let land!: (v: unknown) => void;
    vi.stubGlobal('fetch', vi.fn(() => { methods.push('GET'); return new Promise((r) => { land = r; }); }));
    let first!: Promise<void>;
    await act(async () => { first = refreshGgwList(); void refreshGgwList(); void refreshGgwList(); });
    expect(gets()).toBe(1);
    await act(async () => { land(json(list(['AMD']))); await first; });
    expect(st.current.symbols).toEqual(['AMD']);
    await act(async () => { void refreshGgwList(); });
    expect(gets()).toBe(2);
  });
  it('NEGATIVE: a refresh that fails keeps the list on screen', async () => {
    const st = await mounted(['OMH']);
    vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new Error('down'))));
    await act(async () => { await refreshGgwList(); });
    expect(st.current).toMatchObject({ phase: 'ok', symbols: ['OMH'] });
  });
  it.each([
    ['a served read fault', { state: 'error', reason: 'the list could not be read' }],
    ['an answer that is not a list', { state: 'ok' }],
    ['null', null],
  ])('NEGATIVE: %s on a refresh keeps the last good list', async (_n, body) => {
    const st = await mounted(['OMH', 'AMD']);
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(json(body))));
    await act(async () => { await refreshGgwList(); });
    expect(st.current).toMatchObject({ phase: 'ok', symbols: ['OMH', 'AMD'] });
  });
  it('NEGATIVE: owner_only on a refresh still hides the list', async () => {
    const st = await mounted(['OMH']);
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(json({ state: 'owner_only', reason: 'private' }))));
    await act(async () => { await refreshGgwList(); });
    expect(st.current).toMatchObject({ phase: 'hidden', symbols: [] });
  });
  it('NEGATIVE: the ordinary forced read is unchanged: a served fault hides, as before', async () => {
    const st = await mounted(['OMH']);
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(json({ state: 'error', reason: 'x' }))));
    await act(async () => { await loadGgwList(true); });
    expect(st.current).toMatchObject({ phase: 'hidden', symbols: [] });
  });
});

describe('CRML and CRMX', () => {
  it('ggwHas: each answers for itself; NEGATIVE: CRM is neither', () => {
    expect([ggwHas(['CRML'], 'CRML'), ggwHas(['CRML'], 'CRMX'), ggwHas(['CRMX'], 'CRML'), ggwHas(['CRML', 'CRMX'], 'CRM')]).toEqual([true, false, false, false]);
  });
  it('cwMineRows: two rows; NEGATIVE: one gone from the store takes only its own row', () => {
    const rows = [{ symbol: 'CRMX', added_at: null }, { symbol: 'CRML', added_at: null }];
    expect(cwMineRows(rows, ['CRML', 'CRMX'])).toEqual(rows);
    expect(cwMineRows(rows, ['CRMX'])).toEqual([rows[0]]);
    expect(cwMineRows([rows[0]], ['CRMX', 'CRML']).map((r) => r.symbol)).toEqual(['CRML', 'CRMX']);
  });
  it('removeGgw: removing one keeps the other', async () => {
    const st = await mounted(['CRML', 'CRMX']);
    write = () => { served = ['CRMX']; return json({ state: 'removed', symbols: served, text: 't' }); };
    let a: unknown;
    await act(async () => { a = await removeGgw('CRML'); });
    expect(a).toMatchObject({ ok: true });
    expect(st.current.symbols).toEqual(['CRMX']);
    expect(String(vi.mocked(fetch).mock.calls.find((c) => c[1]?.method === 'DELETE')![0])).toMatch(/\/symbols\/CRML$/);
  });
});
