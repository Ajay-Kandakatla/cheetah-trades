/* 🏆 useTvcBars — the `poll: false` option of a LOCKED chart preset (2026-12-18, spec big winners rev 1 §3.7, WP-3).
 * With `{ poll: false }`: the first read, the one warm page and his scroll-back behave as today; no timer re-reads, and
 * coming back to a visible tab reads nothing. NEGATIVE: without the option the 60 s re-read happens as today. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, renderHook } from '@testing-library/react';

vi.mock('../lib/tvcStore', async (orig) => {
  const real = await orig<typeof import('../lib/tvcStore')>();
  return { ...real, tvcDeny: vi.fn() };
});

import { useTvcBars, resetTvcBarsCacheForTests } from './useTvcBars';
import { TVC_NO_POLL } from '../lib/tvcPreset';

const X0 = Date.UTC(2026, 11, 4) / 1000;
function pay(o: { from?: number; n?: number; refresh?: number; has_more?: boolean; state?: string; retry_sec?: number } = {}): any {
  if (o.state && o.state !== 'ok') return { state: o.state, symbol: 'MU', tf: '1D', text: `served ${o.state}`, retry_sec: o.retry_sec ?? null };
  const from = o.from ?? 0, n = o.n ?? 10;
  const x = Array.from({ length: n }, (_, k) => X0 + (from + k) * 86400);
  const c = x.map((_, k) => 10 + (from + k) * 0.01);
  return {
    state: 'ok', symbol: 'MU', tf: '1D', bar_sec: 86400, frames: [{ key: '1D', label: '1D' }],
    bars: { t: x, x, o: c, h: c.map((v) => v + 0.05), l: c.map((v) => v - 0.05), c, v: c.map(() => 100), s: c.map(() => null) },
    has_more: o.has_more ?? true, forming: true, view_bars: n, right_gap_bars: 12, roll_hour: 20, tick_until: null,
    session_words: {}, splits: [], basis: '', notes: [], as_of_et: '10:00:00', refresh_sec: o.refresh ?? 60,
    source: 'Massive aggregates', text: null,
  };
}

type Ans = { json?: unknown };
let live: Ans[] = [];
let hist: Ans[] = [];
const fetchMock = vi.fn((url: string, init?: RequestInit) => {
  const q = url.includes('before=') ? hist : live;
  const a = q.length > 1 ? q.shift()! : q[0];
  const sig = init?.signal as AbortSignal | undefined;
  return new Promise<Response>((resolve, reject) => {
    if (sig?.aborted || !a) { reject(new Error('aborted')); return; }
    resolve({ ok: true, status: 200, json: () => Promise.resolve(a.json) } as Response);
  });
});
const urls = () => fetchMock.mock.calls.map((c) => String(c[0]));
const liveUrls = () => urls().filter((u) => !u.includes('before='));
const histUrls = () => urls().filter((u) => u.includes('before='));
const flush = async () => { await act(async () => { for (let i = 0; i < 20; i += 1) await Promise.resolve(); }); };
const advance = async (ms: number) => { await act(async () => { await vi.advanceTimersByTimeAsync(ms); }); await flush(); };

let vis = 'visible';
const setVis = async (v: string) => {
  vis = v;
  await act(async () => { document.dispatchEvent(new Event('visibilitychange')); });
  await flush();
};

beforeEach(() => {
  vi.useFakeTimers();
  fetchMock.mockClear();
  live = [{ json: pay({ from: 0, n: 10 }) }];
  hist = [{ json: pay({ from: -20, n: 21, has_more: true, refresh: 0 }) }];
  (globalThis as any).fetch = fetchMock;
  vis = 'visible';
  Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => vis });
  resetTvcBarsCacheForTests();
});
afterEach(() => {
  vi.clearAllTimers();
  vi.useRealTimers();
});

describe('useTvcBars — poll: false', () => {
  it('refresh_sec 60, warm: ONE live read + the ONE warm page, no timer; 10 minutes later still the same two GETs', async () => {
    const r = renderHook(() => useTvcBars('MU', '1D', true, true, TVC_NO_POLL));
    await flush();
    expect(r.result.current.phase).toBe('ok');
    expect(liveUrls()).toHaveLength(1);
    expect(histUrls()).toHaveLength(1);
    expect(r.result.current.bars).toHaveLength(30);          // the page prepended
    expect(vi.getTimerCount()).toBe(0);
    await advance(10 * 60_000);
    expect(liveUrls()).toHaveLength(1);
    expect(histUrls()).toHaveLength(1);
  });

  it('NEGATIVE: back to visible after longer than refresh_sec reads nothing', async () => {
    renderHook(() => useTvcBars('MU', '1D', true, false, TVC_NO_POLL));
    await flush();
    await setVis('hidden');
    await advance(5 * 60_000);
    await setVis('visible');
    expect(liveUrls()).toHaveLength(1);
    expect(vi.getTimerCount()).toBe(0);
  });

  it('hidden at mount: the FIRST read still happens on return (it is not a re-read)', async () => {
    vis = 'hidden';
    renderHook(() => useTvcBars('MU', '1D', true, false, TVC_NO_POLL));
    await flush();
    expect(fetchMock).not.toHaveBeenCalled();
    await setVis('visible');
    expect(liveUrls()).toHaveLength(1);
  });

  it('a busy answer is still retried after retry_sec (the first read is owed)', async () => {
    live = [{ json: pay({ state: 'busy', retry_sec: 5 }) }, { json: pay() }];
    const r = renderHook(() => useTvcBars('MU', '1D', true, false, TVC_NO_POLL));
    await flush();
    expect(liveUrls()).toHaveLength(1);
    await advance(5_000);
    expect(liveUrls()).toHaveLength(2);
    expect(r.result.current.phase).toBe('ok');
    await advance(10 * 60_000);
    expect(liveUrls()).toHaveLength(2);
  });

  it('loadMore (his scroll-back) still asks a page', async () => {
    hist = [{ json: pay({ from: -20, n: 21, has_more: true, refresh: 0 }) }, { json: pay({ from: -40, n: 21, has_more: false, refresh: 0 }) }];
    const r = renderHook(() => useTvcBars('MU', '1D', true, true, TVC_NO_POLL));
    await flush();
    expect(histUrls()).toHaveLength(1);
    act(() => r.result.current.loadMore());
    await flush();
    expect(histUrls()).toHaveLength(2);
    expect(r.result.current.bars).toHaveLength(50);
  });

  it('NEGATIVE: without the option the second live read happens at 60 s (today)', async () => {
    renderHook(() => useTvcBars('MU', '1D', true, true));
    await flush();
    expect(liveUrls()).toHaveLength(1);
    expect(vi.getTimerCount()).toBe(1);
    await advance(59_000);
    expect(liveUrls()).toHaveLength(1);
    await advance(1_000);
    expect(liveUrls()).toHaveLength(2);
  });

  it('NEGATIVE: { poll: true } behaves like no option', async () => {
    renderHook(() => useTvcBars('MU', '1D', true, false, { poll: true }));
    await flush();
    await advance(60_000);
    expect(liveUrls()).toHaveLength(2);
  });
});
