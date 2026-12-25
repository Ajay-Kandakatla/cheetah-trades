/* Antonacci tab — the read (spec antonacci 2026-12-24 WP-J). Negative cases marked N. */
import { act, cleanup, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import FX from '../components/__fixtures__/antonacci_2026_12_24.json';
import { SST_WARM_MAX_TRIES, SST_WARM_RETRY_MS } from './useSepaShortTerm';
import { antonacciTimingUrl, antonacciUrl, useAntTiming, useAntonacci } from './useAntonacci';

let resp: () => Promise<Response>;
const ok = (body: unknown) => ({ ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(body)) } as unknown as Response);
const flush = () => act(async () => { for (let i = 0; i < 4; i++) await new Promise((r) => setTimeout(r, 0)); });

beforeEach(() => {
  resp = async () => ok(FX.good);
  vi.stubGlobal('fetch', vi.fn(async () => resp()));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('useAntonacci', () => {
  it('the url: no query by default; the industry filter only when on', () => {
    expect(antonacciUrl()).toMatch(/\/sepa\/antonacci$/);
    expect(antonacciUrl({ industryFilter: true })).toMatch(/\/sepa\/antonacci\?industry_filter=true$/);
  });
  it('a served board is ready', async () => {
    const { result } = renderHook(() => useAntonacci());
    expect(result.current.phase).toBe('loading');
    await flush();
    expect(result.current.phase).toBe('ready');
    expect(result.current.reply?.cards).toHaveLength(1);
  });
  it('off is off', async () => {
    resp = async () => ok(FX.off);
    const { result } = renderHook(() => useAntonacci());
    await flush();
    expect(result.current.phase).toBe('off');
  });
  it.each([
    ['HTTP 500', async () => ({ ok: false, status: 500, json: async () => ({}) } as unknown as Response), 'HTTP 500'],
    ['network failure', async () => { throw new Error('Failed to fetch'); }, 'Failed to fetch'],
    ['a reply that does not parse', async () => ok({ state: 'ready' }), 'the reply did not parse'],
    ['a served error', async () => ok({ state: 'error', reason: 'no SEPA scan on file' }), 'no SEPA scan on file'],
  ])('N: %s is an error with its reason, never an empty board', async (_n, r, reason) => {
    resp = r as () => Promise<Response>;
    const { result } = renderHook(() => useAntonacci());
    await flush();
    expect(result.current.phase).toBe('error');
    expect(result.current.reply).toBeNull();
    expect(result.current.reason).toBe(reason);
  });
  it('reload asks again and recovers', async () => {
    resp = async () => ({ ok: false, status: 502, json: async () => ({}) } as unknown as Response);
    const { result } = renderHook(() => useAntonacci());
    await flush();
    expect(result.current.phase).toBe('error');
    resp = async () => ok(FX.good);
    act(() => result.current.reload());
    await flush();
    expect(result.current.phase).toBe('ready');
  });
});

// fix round 2026-12-25: after an api restart the setups list is still building, and the page fills in by itself
describe('useAntonacci: asks again while SEPA Short Term is still building', () => {
  const n = () => (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.length;
  const say = (state: string | null) => ok({ ...FX.good, sst: state ? { state } : null });
  const pass = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
  beforeEach(() => { vi.useFakeTimers(); resp = async () => say('warming'); });
  afterEach(() => { vi.useRealTimers(); });
  it('keeps the board on screen, asks on the timer, and stops once the list is ready', async () => {
    const { result } = renderHook(() => useAntonacci());
    await pass(0);
    expect([result.current.phase, n()]).toEqual(['ready', 1]);
    await pass(SST_WARM_RETRY_MS - 1);
    expect(n()).toBe(1);
    resp = async () => say('ready');
    await pass(1);
    expect([result.current.phase, result.current.reply?.sst?.state, n()]).toEqual(['ready', 'ready', 2]);
    await pass(SST_WARM_RETRY_MS * 5);
    expect(n()).toBe(2);
  });
  it('N: it is bounded', async () => {
    renderHook(() => useAntonacci());
    await pass(SST_WARM_RETRY_MS * (SST_WARM_MAX_TRIES + 20));
    expect(n()).toBe(SST_WARM_MAX_TRIES);
  });
  it('N: a failed re-ask keeps the board and asks again; a first ask that fails is still an error, asked once', async () => {
    const { result, unmount } = renderHook(() => useAntonacci());
    await pass(0);
    resp = async () => { throw new Error('Failed to fetch'); };
    await pass(SST_WARM_RETRY_MS);
    expect([result.current.phase, n()]).toEqual(['ready', 2]);
    resp = async () => say('ready');
    await pass(SST_WARM_RETRY_MS);
    expect([result.current.reply?.sst?.state, n()]).toEqual(['ready', 3]);
    unmount();
    resp = async () => { throw new Error('Failed to fetch'); };
    const b = renderHook(() => useAntonacci());
    await pass(SST_WARM_RETRY_MS * 3);
    expect([b.result.current.phase, n()]).toEqual(['error', 4]);
  });
  it.each([['ready'], ['error'], [null]])('N: list state %s asks once', async (state) => {
    resp = async () => say(state);
    renderHook(() => useAntonacci());
    await pass(SST_WARM_RETRY_MS * 3);
    expect(n()).toBe(1);
  });
  it('N: leaving the page stops it', async () => {
    const { unmount } = renderHook(() => useAntonacci());
    await pass(0);
    unmount();
    await pass(SST_WARM_RETRY_MS * 3);
    expect(n()).toBe(1);
  });
});

// package E 2026-12-25: the timing read asks with the board's own industry filter
describe('useAntTiming: the industry filter rides the timing request', () => {
  const urls = () => (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.map((c) => String(c[0]));
  beforeEach(() => { resp = async () => ok({ state: 'off' }); });
  it('the url: no query by default, industry_filter=true only when on', () => {
    expect(antonacciTimingUrl('CART')).toMatch(/\/sepa\/antonacci\/timing\/CART$/);
    expect(antonacciTimingUrl('CART', { industryFilter: false })).toMatch(/\/timing\/CART$/);
    expect(antonacciTimingUrl('CART', { industryFilter: true })).toMatch(/\/timing\/CART\?industry_filter=true$/);
  });
  it('the hook asks with the filter it was given, and again when the filter changes', async () => {
    const { rerender } = renderHook(({ f }) => useAntTiming('CART', true, { industryFilter: f }), { initialProps: { f: true } });
    await flush();
    expect(urls()).toEqual([expect.stringMatching(/\/timing\/CART\?industry_filter=true$/)]);
    rerender({ f: true });                       // a new options object with the same value asks nothing
    await flush();
    expect(urls()).toHaveLength(1);
    rerender({ f: false });
    await flush();
    expect(urls()[1]).toMatch(/\/timing\/CART$/);
  });
  it('N: a closed tab asks nothing, filter or not', async () => {
    renderHook(() => useAntTiming('CART', false, { industryFilter: true }));
    await flush();
    expect(urls()).toEqual([]);
  });
});
