/* useDepthBook — the IBKR slot release (2026-12-29, spec shared-expand rev 2 §3.9), with DEPTH_RELEASE_ON turned ON by
 * this file only. It ships OFF (pinned in components/DepthBookSlot.shared_2026_12_29.test.tsx): the route is not built.
 * NEGATIVES: without `release` today's exact body and no release; a subscribe still in flight, a 404 or a failed one frees nothing;
 * a retry sends one, not two. */
import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { API } from '../lib/apiBase';
import { DEPTH_RETRY_DELAYS_MS } from '../lib/depthBook';
import { useDepthBook } from './useDepthBook';

vi.mock('../lib/depthBook', async (orig) => ({ ...(await orig<typeof import('../lib/depthBook')>()), DEPTH_RELEASE_ON: true }));

class FakeES {
  static all: FakeES[] = [];
  readyState = 0; closed = false; onerror: null | (() => void) = null;
  constructor(public url: string) { FakeES.all.push(this); }
  addEventListener() {} removeEventListener() {}
  close() { this.closed = true; }
}

let fetchMock: ReturnType<typeof vi.fn>;
let sub: () => Promise<{ ok: boolean; status: number; json: () => Promise<unknown> }>;
let release: () => Promise<unknown>;
const okSub = async () => ({ ok: true, status: 200, json: async () => ({ ok: true, notice: null, book: { symbol: 'AAPL', state: 'connecting' } }) });
const calls = (part: string) => fetchMock.mock.calls.filter((c) => String(c[0]).endsWith(part));
const flush = () => act(async () => { for (let i = 0; i < 30; i += 1) await Promise.resolve(); });

beforeEach(() => {
  vi.useFakeTimers();
  FakeES.all = [];
  sub = okSub;
  release = async () => ({ ok: true, status: 200, json: async () => ({}) });
  fetchMock = vi.fn((url: string) => (String(url).endsWith('/subscribe') ? sub() : String(url).endsWith('/release') ? release()
    : Promise.resolve({ ok: true, status: 200, json: async () => ({ step_s: 15, cols: [] }) })));
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('EventSource', FakeES);
});
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

async function mount(opts?: { release?: boolean }) {
  const h = renderHook(({ s }: { s: string | null }) => useDepthBook(s, 101.5, opts), { initialProps: { s: 'AAPL' as string | null } });
  await flush();
  return h;
}

describe('release on', () => {
  it('the subscribe names its opener; closing the book sends ONE keepalive POST, then unmount sends no second', async () => {
    const h = await mount({ release: true });
    expect(JSON.parse(String((calls('/subscribe')[0][1] as RequestInit).body))).toEqual({ ref_price: 101.5, opener: 'shared' });
    expect(calls('/release')).toHaveLength(0);
    h.rerender({ s: null });
    await flush();
    const r = calls('/release');
    expect(r).toHaveLength(1);
    expect(r[0][0]).toBe(`${API}/orderflow/depth/AAPL/release`);
    expect(r[0][1]).toMatchObject({ method: 'POST', keepalive: true, credentials: 'include' });
    expect((r[0][1] as RequestInit).signal).toBeUndefined();
    h.unmount();
    await flush();
    expect(calls('/release')).toHaveLength(1);
  });

  it('a symbol change frees the old name only; closing ⤢ (unmount) frees the open one', async () => {
    const h = await mount({ release: true });
    h.rerender({ s: 'MSFT' });
    await flush();
    expect(calls('/release').map((c) => c[0])).toEqual([`${API}/orderflow/depth/AAPL/release`]);
    h.unmount();
    await flush();
    expect(calls('/release').map((c) => c[0])).toEqual([`${API}/orderflow/depth/AAPL/release`, `${API}/orderflow/depth/MSFT/release`]);
  });

  it('a re-render (a new options object) is not a close', async () => {
    const h = renderHook(({ p }) => useDepthBook('AAPL', p, { release: true }), { initialProps: { p: 1 } });
    await flush();
    h.rerender({ p: 2 }); h.rerender({ p: 3 });
    await flush();
    expect(calls('/release')).toHaveLength(0);
    expect(calls('/subscribe')).toHaveLength(1);
  });

  it('a dead stream and its retry still free the slot once, at the close', async () => {
    const h = await mount({ release: true });
    await act(async () => { FakeES.all[0].readyState = 2; FakeES.all[0].onerror?.(); await vi.advanceTimersByTimeAsync(DEPTH_RETRY_DELAYS_MS[0]); });
    await flush();
    expect(calls('/subscribe')).toHaveLength(2);
    expect(calls('/release')).toHaveLength(0);
    h.unmount();
    await flush();
    expect(calls('/release')).toHaveLength(1);
  });

  it('the answer is ignored: a 404 from an older service or a dead network throws nothing', async () => {
    for (const r of [async () => ({ ok: false, status: 404, json: async () => ({}) }), async () => { throw new TypeError('down'); }]) {
      release = r;
      const h = await mount({ release: true });
      h.unmount();
      await flush();
    }
    expect(calls('/release')).toHaveLength(2);
  });

  it("NEGATIVE: without `release` → today's exact body and no release request", async () => {
    for (const o of [undefined, {}, { release: false }]) {
      const h = await mount(o);
      h.unmount();
      await flush();
    }
    expect(calls('/subscribe').map((c) => (c[1] as RequestInit).body)).toEqual(Array(3).fill('{"ref_price":101.5}'));
    expect(calls('/release')).toHaveLength(0);
  });

  it('NEGATIVE: nothing was held → nothing is released (404, 503, a subscribe still in flight)', async () => {
    for (const s of [
      async () => ({ ok: false, status: 404, json: async () => ({}) }),
      async () => ({ ok: false, status: 503, json: async () => ({}) }),
      () => new Promise<never>(() => {}),
    ]) {
      sub = s;
      const h = await mount({ release: true });
      h.unmount();
      await flush();
    }
    expect(calls('/subscribe')).toHaveLength(3);
    expect(calls('/release')).toHaveLength(0);
  });
});
