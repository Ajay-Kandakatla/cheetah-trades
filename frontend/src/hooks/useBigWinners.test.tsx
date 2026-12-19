import { describe, it, expect, vi, afterEach } from 'vitest';
import { renderHook, waitFor, act } from '@testing-library/react';
import { bwUrl, useBigWinners } from './useBigWinners';

/* 🏆 Big winners — the page's one read (spec big winners rev 1 §3.8, WP-4). */

const OK = {
  state: 'ok', year: 2026, title: 'T', asof_line: 'A', rows: [
    { symbol: 'MRNA', first_list: 's2', state: 'ok', s2: { first_date: '2026-01-15', multiple: 6.83 }, dm: null },
  ],
};
const res = (body: unknown, ok = true, status = 200) => Promise.resolve({ ok, status, json: () => Promise.resolve(body) } as Response);

afterEach(() => { vi.unstubAllGlobals(); });

describe('useBigWinners', () => {
  it('builds the URL: all=0|1 and an optional year', () => {
    expect(bwUrl(false)).toMatch(/\/sepa\/big-winners\?all=0$/);
    expect(bwUrl(true)).toMatch(/\/sepa\/big-winners\?all=1$/);
    expect(bwUrl(false, 2026)).toMatch(/\?all=0&year=2026$/);
    expect(bwUrl(false, NaN)).toMatch(/\?all=0$/);
  });

  it('ok → phase ok with the parsed payload; one fetch, no timer', async () => {
    const f = vi.fn(() => res(OK));
    vi.stubGlobal('fetch', f);
    const { result } = renderHook(() => useBigWinners(false));
    expect(result.current.phase).toBe('loading');
    await waitFor(() => expect(result.current.phase).toBe('ok'));
    expect(result.current.data!.rows[0].symbol).toBe('MRNA');
    expect(f).toHaveBeenCalledTimes(1);
    expect(String((f.mock.calls[0] as unknown[])[0])).toMatch(/all=0$/);
  });

  it('served state none → phase none with the served text', async () => {
    vi.stubGlobal('fetch', vi.fn(() => res({ state: 'none', text: 'No big-winners record is built yet.', years: [] })));
    const { result } = renderHook(() => useBigWinners(false));
    await waitFor(() => expect(result.current.phase).toBe('none'));
    expect(result.current.text).toBe('No big-winners record is built yet.');
    expect(result.current.data).toBeNull();
  });

  it('NEGATIVE: an HTTP failure, a network failure and a payload that does not parse are all phase error', async () => {
    for (const f of [() => res({}, false, 500), () => Promise.reject(new TypeError('net')), () => res({ state: 'ok' })]) {
      vi.stubGlobal('fetch', vi.fn(f));
      const { result, unmount } = renderHook(() => useBigWinners(false));
      await waitFor(() => expect(result.current.phase).toBe('error'));
      expect(result.current.data).toBeNull();
      unmount();
    }
  });

  it('a param change refetches with all=1 and aborts the first; reload refetches', async () => {
    const signals: AbortSignal[] = [];
    const f = vi.fn((_u: string, init?: RequestInit) => { signals.push(init!.signal!); return res(OK); });
    vi.stubGlobal('fetch', f);
    const { result, rerender } = renderHook(({ all }) => useBigWinners(all), { initialProps: { all: false } });
    rerender({ all: true });
    expect(signals[0].aborted).toBe(true);
    await waitFor(() => expect(result.current.phase).toBe('ok'));
    expect(String((f.mock.calls[1] as unknown[])[0])).toMatch(/all=1$/);
    act(() => result.current.reload());
    await waitFor(() => expect(f).toHaveBeenCalledTimes(3));
  });

  it('NEGATIVE: unmount aborts the read and nothing is set after', async () => {
    const signals: AbortSignal[] = [];
    vi.stubGlobal('fetch', vi.fn((_u: string, init?: RequestInit) => { signals.push(init!.signal!); return new Promise(() => {}); }));
    const { unmount } = renderHook(() => useBigWinners(false));
    unmount();
    expect(signals[0].aborted).toBe(true);
  });
});
