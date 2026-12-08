/* useDepthRank — 🧱 the Order Flow tab's rank POST (2026-12-07, orderflow-tab spec rev 2 §3.5, WP-C rank-fe).
 * His calls: Q4 the 👀 Watch names · Q7 sample only while the tab is open (the lease) · Q3 default key on the service.
 * NEGATIVES: no POST for a non-owner or a loading user; no POST while hidden; no POST for an empty Watch; no literal
 * default key (the POSTed `by` is the pick, else the SERVED `by`, else null); nothing after unmount; 404 stops forever. */
import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { API } from '../lib/apiBase';
import { CARD_LIVE_MS } from '../lib/cardLive';
import { DEPTH_RANK_PATH } from '../lib/depthRank';
import { useDepthRank } from './useDepthRank';

type Ans = { status: number; body?: unknown } | 'reject';
let answer: () => Ans;
let fetchMock: ReturnType<typeof vi.fn>;
let hiddenFlag = false;

function payload(over: Record<string, unknown> = {}) {
  return {
    state: 'ok', text: null, fake: false, by: 'served_key', by_options: [{ key: 'served_key', label: 'Served' }],
    top_n: 5, dwell_s: 30, poll_ms: 10_000, pass_id: 1, slots: { max: 3, sampler: 3, books_open: [] },
    rows: [], rest: [], not_ranked: [], notes: {}, ...over,
  };
}

const posts = () => fetchMock.mock.calls.filter((c) => String(c[0]) === `${API}${DEPTH_RANK_PATH}`);
const bodyOf = (i: number) => JSON.parse(String((posts()[i][1] as RequestInit).body));
const flush = async () => { await act(async () => { for (let i = 0; i < 6; i += 1) await Promise.resolve(); }); };
const setHidden = async (h: boolean) => {
  hiddenFlag = h;
  await act(async () => { document.dispatchEvent(new Event('visibilitychange')); });
  await flush();
};

beforeEach(() => {
  vi.useFakeTimers();
  hiddenFlag = false;
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => hiddenFlag });
  answer = () => ({ status: 200, body: payload() });
  fetchMock = vi.fn(async () => {
    const a = answer();
    if (a === 'reject') throw new Error('net');
    return { ok: a.status >= 200 && a.status < 300, status: a.status, json: async () => a.body } as Response;
  });
  vi.stubGlobal('fetch', fetchMock);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  hiddenFlag = false;
});

describe('useDepthRank', () => {
  it('owner + Watch names → one POST on mount with {symbols, by}, then one per served poll_ms', async () => {
    const { result } = renderHook(() => useDepthRank(['AAA', 'BBB'], true, null));
    await flush();
    expect(posts()).toHaveLength(1);
    const init = posts()[0][1] as RequestInit;
    expect(init.method).toBe('POST');
    expect(init.credentials).toBe('include');
    expect(bodyOf(0)).toEqual({ symbols: ['AAA', 'BBB'], by: null });
    expect(result.current.phase).toBe('ok');
    expect(result.current.rank?.by).toBe('served_key');
    await act(async () => { vi.advanceTimersByTime(9_999); });
    await flush();
    expect(posts()).toHaveLength(1);
    await act(async () => { vi.advanceTimersByTime(1); });
    await flush();
    expect(posts()).toHaveLength(2);
  });

  it('the next POST sends the SERVED by; a pick overrides it', async () => {
    const { rerender } = renderHook(({ by }) => useDepthRank(['AAA'], true, by), { initialProps: { by: null as string | null } });
    await flush();
    await act(async () => { vi.advanceTimersByTime(10_000); });
    await flush();
    expect(bodyOf(1).by).toBe('served_key');
    rerender({ by: 'picked_key' });
    await flush();
    expect(bodyOf(posts().length - 1).by).toBe('picked_key');
  });

  it('NEGATIVE: no POST for a non-owner (incl. a loading user, owner=false)', async () => {
    const { result } = renderHook(() => useDepthRank(['AAA'], false, null));
    await flush();
    await act(async () => { vi.advanceTimersByTime(5 * CARD_LIVE_MS); });
    await flush();
    expect(posts()).toHaveLength(0);
    expect(result.current.phase).toBe('idle');
    expect(result.current.rank).toBeNull();
  });

  it('NEGATIVE: an empty Watch sends no POST', async () => {
    renderHook(() => useDepthRank([], true, 'picked_key'));
    await flush();
    await act(async () => { vi.advanceTimersByTime(5 * CARD_LIVE_MS); });
    await flush();
    expect(posts()).toHaveLength(0);
  });

  it('NEGATIVE: no POST while hidden; visible again → one POST at once', async () => {
    hiddenFlag = true;
    renderHook(() => useDepthRank(['AAA'], true, null));
    await flush();
    await act(async () => { vi.advanceTimersByTime(5 * CARD_LIVE_MS); });
    await flush();
    expect(posts()).toHaveLength(0);
    await setHidden(false);
    expect(posts()).toHaveLength(1);
  });

  it('hidden mid-run stops the timer (the lease lapses); nothing is sent until visible', async () => {
    renderHook(() => useDepthRank(['AAA'], true, null));
    await flush();
    expect(posts()).toHaveLength(1);
    await setHidden(true);
    await act(async () => { vi.advanceTimersByTime(10 * CARD_LIVE_MS); });
    await flush();
    expect(posts()).toHaveLength(1);
    await setHidden(false);
    expect(posts()).toHaveLength(2);
  });

  it('NEGATIVE: nothing is sent after unmount', async () => {
    const { unmount } = renderHook(() => useDepthRank(['AAA'], true, null));
    await flush();
    unmount();
    await act(async () => { vi.advanceTimersByTime(10 * CARD_LIVE_MS); });
    await flush();
    expect(posts()).toHaveLength(1);
  });

  it('NEGATIVE: 404 → forbidden and nothing more ever (also across a by change)', async () => {
    answer = () => ({ status: 404 });
    const { result, rerender } = renderHook(({ by }) => useDepthRank(['AAA'], true, by), { initialProps: { by: null as string | null } });
    await flush();
    expect(result.current.phase).toBe('forbidden');
    await act(async () => { vi.advanceTimersByTime(10 * CARD_LIVE_MS); });
    rerender({ by: 'picked_key' });
    await flush();
    expect(posts()).toHaveLength(1);
  });

  it('a failed read keeps the last good rank on screen and retries after CARD_LIVE_MS', async () => {
    const { result } = renderHook(() => useDepthRank(['AAA'], true, null));
    await flush();
    expect(result.current.rank).not.toBeNull();
    answer = () => 'reject';
    await act(async () => { vi.advanceTimersByTime(10_000); });
    await flush();
    expect(result.current.phase).toBe('failed');
    expect(result.current.rank?.by).toBe('served_key');
    const n = posts().length;
    await act(async () => { vi.advanceTimersByTime(CARD_LIVE_MS); });
    await flush();
    expect(posts().length).toBe(n + 1);
  });

  it('NEGATIVE: a junk 200 body is a failure, not a rank', async () => {
    answer = () => ({ status: 200, body: { rows: 'x' } });
    const { result } = renderHook(() => useDepthRank(['AAA'], true, null));
    await flush();
    expect(result.current.phase).toBe('failed');
    expect(result.current.rank).toBeNull();
  });

  it('a served poll_ms above the lease half is capped at CARD_LIVE_MS', async () => {
    answer = () => ({ status: 200, body: payload({ poll_ms: 10 * CARD_LIVE_MS }) });
    renderHook(() => useDepthRank(['AAA'], true, null));
    await flush();
    await act(async () => { vi.advanceTimersByTime(CARD_LIVE_MS); });
    await flush();
    expect(posts()).toHaveLength(2);
  });
});
