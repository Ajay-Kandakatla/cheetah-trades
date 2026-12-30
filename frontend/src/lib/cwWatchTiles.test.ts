/* 👀 Watch List: one GET for every stored tile wanted together (2026-12-29, watch_mine spec rev 2 §3.4 [C10]). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import { resetCwWatchTiles, useCwWatchTile, type CwTile } from './cwWatchTiles';
import { CW_TIMEOUT_MS } from './commonWatch';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
type Ask = { names: string[]; init: RequestInit; answer: (body: unknown, status?: number) => Promise<void>; fail: () => Promise<void> };
let asks: Ask[];
const flush = async () => { await act(async () => { await vi.advanceTimersByTimeAsync(0); }); };
const row = (symbol: string, text = 'v1') => ({ symbol, state: 'ok', text, frames: [] });
const ok = (...rows: Any[]) => ({ state: 'ok', rows });

beforeEach(() => {
  vi.useFakeTimers();
  resetCwWatchTiles();
  asks = [];
  vi.stubGlobal('fetch', vi.fn((u: string, init: RequestInit) => new Promise((res, rej) => {
    const url = new URL(u, 'http://x.test');
    expect(url.pathname.endsWith('/chart-maps/gajjala-watch')).toBe(true);
    init.signal?.addEventListener('abort', () => rej(new Error('aborted')));
    asks.push({
      names: (url.searchParams.get('symbols') ?? '').split(','), init,
      answer: async (body, status = 200) => { await act(async () => { res({ ok: status === 200, status, json: async () => body }); await vi.advanceTimersByTimeAsync(0); }); },
      fail: async () => { await act(async () => { rej(new Error('down')); await vi.advanceTimersByTimeAsync(0); }); },
    });
  })));
});
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

type P = { names: string[]; want?: (s: string) => boolean; stamp?: string };
const mount = (p: P) => renderHook(({ names, want = () => true, stamp = 't1' }: P) => (
  names.map((n) => useCwWatchTile(n, want(n), stamp))   // the list never changes its length inside one test
), { initialProps: p });
const see = (t: CwTile) => [t.phase, t.row?.text ?? null];
const FIVE = ['AAAA', 'BBBB', 'CCCC', 'DDDD', 'BRK.B'];

describe('one GET', () => {
  it('five boxes in one render → one read of five names, cookies on, no write', async () => {
    const h = mount({ names: FIVE });
    expect(asks).toHaveLength(0);
    await flush();
    expect(asks).toHaveLength(1);
    expect(asks[0].names).toEqual(FIVE);
    expect(asks[0].init).toMatchObject({ credentials: 'include', cache: 'no-store' });
    expect('method' in asks[0].init).toBe(false);
    expect(h.result.current.map((t) => t.phase)).toEqual(Array(5).fill('loading'));
    await asks[0].answer(ok(...FIVE.slice(0, 4).map((s) => row(s)), row('BRK-B')));
    expect(h.result.current.map(see)).toEqual(Array(5).fill(['ok', 'v1']));    // '.' and '-' are one ticker
  });
  it('the same name in two boxes is asked once', async () => {
    mount({ names: ['AAAA', 'aaaa'] });
    await flush();
    expect(asks.map((a) => a.names)).toEqual([['AAAA']]);
  });
  it('a new stamp → one more read, the row stays meanwhile; the same stamp again → none', async () => {
    const h = mount({ names: ['AAAA', 'BBBB'] });
    await flush();
    await asks[0].answer(ok(row('AAAA'), row('BBBB')));
    h.rerender({ names: ['AAAA', 'BBBB'], stamp: 't2' });
    await flush();
    expect(asks.map((a) => a.names)).toEqual([['AAAA', 'BBBB'], ['AAAA', 'BBBB']]);
    expect(h.result.current.map(see)).toEqual([['loading', 'v1'], ['loading', 'v1']]);
    await asks[1].answer(ok(row('AAAA', 'v2'), row('BBBB', 'v2')));
    h.rerender({ names: ['AAAA', 'BBBB'], stamp: 't2' });
    h.unmount();
    mount({ names: ['AAAA', 'BBBB'], stamp: 't2' });
    await flush();
    expect(asks).toHaveLength(2);
  });
  it('NEGATIVE: a box that does not want is not in the read, at any stamp', async () => {
    const want = (s: string) => s !== 'BBBB';
    const h = mount({ names: ['AAAA', 'BBBB'], want });
    await flush();
    h.rerender({ names: ['AAAA', 'BBBB'], want, stamp: 't2' });
    await flush();
    expect(asks.map((a) => a.names)).toEqual([['AAAA'], ['AAAA']]);
    expect(h.result.current[1].phase).toBe('idle');
  });
  it('reload asks for that name alone', async () => {
    const h = mount({ names: ['AAAA', 'BBBB'] });
    await flush();
    await asks[0].answer(ok(row('AAAA'), row('BBBB')));
    act(() => h.result.current[1].reload());
    await flush();
    expect(asks[1].names).toEqual(['BBBB']);
    expect(h.result.current[0].phase).toBe('ok');
  });
});

describe('NEGATIVE: faults', () => {
  it.each<[string, (a: Ask) => Promise<void>]>([
    ['HTTP 500', (a) => a.answer({}, 500)], ['the network', (a) => a.fail()], ['owner only', (a) => a.answer({ state: 'owner_only' })],
    ['a served error', (a) => a.answer({ state: 'error', reason: 'x' })], ['junk', (a) => a.answer('x')],
  ])('%s → every asked name failed, the last row kept', async (_n, fault) => {
    const h = mount({ names: ['AAAA', 'BBBB'] });
    await flush();
    await asks[0].answer(ok(row('AAAA'), row('BBBB')));
    h.rerender({ names: ['AAAA', 'BBBB'], stamp: 't2' });
    await flush();
    await fault(asks[1]);
    expect(h.result.current.map(see)).toEqual([['failed', 'v1'], ['failed', 'v1']]);
  });
  it('no answer in time → failed', async () => {
    const h = mount({ names: ['AAAA'] });
    await flush();
    await act(async () => { await vi.advanceTimersByTimeAsync(CW_TIMEOUT_MS); });
    expect(see(h.result.current[0])).toEqual(['failed', null]);
  });
  it('a name the answer does not hold is ok with no row, never a fault', async () => {
    const h = mount({ names: ['AAAA', 'BBBB'] });
    await flush();
    await asks[0].answer(ok(row('AAAA')));
    expect(h.result.current.map(see)).toEqual([['ok', 'v1'], ['ok', null]]);
  });
  it('an older answer never overwrites a newer one', async () => {
    const h = mount({ names: ['AAAA'] });
    await flush();
    h.rerender({ names: ['AAAA'], stamp: 't2' });
    await flush();
    await asks[1].answer(ok(row('AAAA', 'new')));
    await asks[0].answer(ok(row('AAAA', 'old')));
    expect(see(h.result.current[0])).toEqual(['ok', 'new']);
  });
  it('an older fault never marks a newer answer failed, and nothing is left loading', async () => {
    const h = mount({ names: ['AAAA'] });
    await flush();
    h.rerender({ names: ['AAAA'], stamp: 't2' });
    await flush();
    await asks[1].answer(ok(row('AAAA', 'new')));
    await asks[0].fail();
    expect(see(h.result.current[0])).toEqual(['ok', 'new']);
  });
  it('an answer after a reset is dropped', async () => {
    const h = mount({ names: ['AAAA'] });
    await flush();
    act(() => resetCwWatchTiles());
    await asks[0].answer(ok(row('AAAA')));
    expect(see(h.result.current[0])).toEqual(['idle', null]);
  });
});
