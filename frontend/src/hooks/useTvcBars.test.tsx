/* ⇄ useTvcBars — transport of the TV-style chart (2026-12-06, spec tvchart rev 2 §3.5 / §4 WP fe-chart).
 * Ajay 2026-12-06: "I want you to hook up our massive data in to trader view."
 *
 * One GET per live read through tvcQueue, ONE timer of the served refresh_sec (> 0 on every live answer [C7]), history
 * only on `warm` (one page) or loadMore [C8], the merge resets [C13], the busy re-ask, the deny, abort / newest wins. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, renderHook } from '@testing-library/react';

const deny = vi.hoisted(() => vi.fn());
vi.mock('../lib/tvcStore', async (orig) => {
  const real = await orig<typeof import('../lib/tvcStore')>();
  return { ...real, tvcDeny: deny };
});

import { useTvcBars, resetTvcBarsCacheForTests } from './useTvcBars';
import { API } from '../lib/apiBase';
import { GGRC_BUSY_TRIES } from '../lib/ggRunChart';
import { TVC_WORDS, tvcPath, type TvcTf } from '../lib/tvcBars';

/* ── the §3.2 payload, served columns ── */
const X0 = Date.UTC(2026, 11, 4, 9, 30) / 1000;        // Fri 12-04 09:30 ET written as-if-UTC
const ET = 5 * 3600;
type B = { i: number; c?: number };
function pay(o: { sym?: string; tf?: TvcTf; from?: number; n?: number; refresh?: number; has_more?: boolean;
  scale?: number; state?: string; text?: string | null; retry_sec?: number; basis?: string | null } = {}): any {
  if (o.state && o.state !== 'ok') {
    return { state: o.state, symbol: o.sym ?? 'MU', tf: o.tf ?? '5m', text: o.text ?? `served ${o.state} words`,
      retry_sec: o.retry_sec ?? null };
  }
  const from = o.from ?? 0, n = o.n ?? 10, sc = o.scale ?? 1;
  const idx: B[] = Array.from({ length: n }, (_, k) => ({ i: from + k }));
  const x = idx.map((b) => X0 + b.i * 300);
  const c = idx.map((b) => (10 + b.i * 0.01) * sc);
  return {
    state: 'ok', symbol: o.sym ?? 'MU', tf: o.tf ?? '5m', bar_sec: 300,
    frames: [{ key: '1m', label: '1m' }, { key: '5m', label: '5m' }],
    bars: { t: x.map((v) => v + ET), x, o: c, h: c.map((v) => v + 0.05), l: c.map((v) => v - 0.05), c, v: c.map(() => 100), s: c.map(() => null) },
    has_more: o.has_more ?? true, forming: true, view_bars: n, right_gap_bars: 12, roll_hour: 20, tick_until: null,
    session_words: { on: '🌙 overnight', pre: 'pre-market', ah: 'after-hours' }, splits: [], basis: o.basis === undefined ? '' : o.basis,
    notes: [], as_of_et: '10:00:00', refresh_sec: o.refresh ?? 60, source: 'Massive aggregates', text: null,
  };
}
const firstT = (j: any) => j.bars.t[0];

/* ── fetch: separate queues for live and history reads; the last of each repeats; aborts reject ── */
type Ans = { json?: unknown; status?: number; reject?: boolean; hold?: Promise<void> };
let live: Ans[] = [];
let hist: Ans[] = [];
const signals: AbortSignal[] = [];
const fetchMock = vi.fn((url: string, init?: RequestInit) => {
  const q = url.includes('before=') ? hist : live;
  const a = q.length > 1 ? q.shift()! : q[0];
  const sig = init?.signal as AbortSignal | undefined;
  if (sig) signals.push(sig);
  return new Promise<Response>((resolve, reject) => {
    const go = () => {
      if (sig?.aborted) { reject(new DOMException('aborted', 'AbortError')); return; }
      if (!a || a.reject) { reject(new Error('down')); return; }
      const status = a.status ?? 200;
      resolve({ ok: status < 300, status, json: () => Promise.resolve(a.json) } as Response);
    };
    sig?.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError')));
    if (a?.hold) a.hold.then(go); else go();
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
  deny.mockClear();
  signals.length = 0;
  live = [{ json: pay() }];
  hist = [{ json: pay({ from: -10, n: 11, has_more: true, refresh: 0 }) }];
  (globalThis as any).fetch = fetchMock;
  vis = 'visible';
  Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => vis });
  resetTvcBarsCacheForTests();
});
afterEach(() => {
  vi.clearAllTimers();
  vi.useRealTimers();
});

describe('useTvcBars — enable / first read', () => {
  it('enabled false → zero fetches, zero timers', async () => {
    const r = renderHook(() => useTvcBars('MU', '5m', false));
    await advance(120_000);
    expect(fetchMock).not.toHaveBeenCalled();
    expect(vi.getTimerCount()).toBe(0);
    expect(r.result.current.phase).toBe('idle');
  });

  it('one GET on enable with the exact tvcPath, credentials included, no cache', async () => {
    const r = renderHook(({ on }) => useTvcBars('MU', '5m', on), { initialProps: { on: false } });
    r.rerender({ on: true });
    await flush();
    expect(urls()).toEqual([`${API}${tvcPath('MU', '5m')}`]);
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(init.credentials).toBe('include');
    expect(init.cache).toBe('no-store');
    expect(r.result.current.phase).toBe('ok');
    expect(r.result.current.bars).toHaveLength(10);
  });
});

describe('useTvcBars — the poll [C7]', () => {
  it('re-reads at the served refresh_sec, one timer', async () => {
    renderHook(() => useTvcBars('MU', '5m', true));
    await flush();
    expect(vi.getTimerCount()).toBe(1);
    await advance(59_000);
    expect(liveUrls()).toHaveLength(1);
    await advance(1_000);
    expect(liveUrls()).toHaveLength(2);
  });

  it('a closed-market answer (1,800 s) → ONE timer of 1,800 s, a read when it fires, then the 60 s rhythm', async () => {
    live = [{ json: pay({ refresh: 1800 }) }, { json: pay({ refresh: 60 }) }];
    renderHook(() => useTvcBars('MU', '5m', true));
    await flush();
    expect(vi.getTimerCount()).toBe(1);
    await advance(1_799_000);
    expect(liveUrls()).toHaveLength(1);
    await advance(1_000);
    expect(liveUrls()).toHaveLength(2);
    await advance(60_000);
    expect(liveUrls()).toHaveLength(3);
  });

  it('NEGATIVE — no read while the document is hidden; one at once on return after longer than the wait', async () => {
    renderHook(() => useTvcBars('MU', '5m', true));
    await flush();
    await setVis('hidden');
    expect(vi.getTimerCount()).toBe(0);
    await advance(300_000);
    expect(liveUrls()).toHaveLength(1);
    await setVis('visible');
    expect(liveUrls()).toHaveLength(2);
  });

  it('back to visible BEFORE the wait is over → no read at once, the rest of the wait', async () => {
    renderHook(() => useTvcBars('MU', '5m', true));
    await flush();
    await advance(20_000);
    await setVis('hidden');
    await setVis('visible');
    expect(liveUrls()).toHaveLength(1);
    await advance(40_000);
    expect(liveUrls()).toHaveLength(2);
  });

  it('`busy` → re-asked after retry_sec, stops at GGRC_BUSY_TRIES with the words and ↻', async () => {
    live = [{ json: pay({ state: 'busy', retry_sec: 2, text: 'Still reading MU' }) }];
    const r = renderHook(() => useTvcBars('MU', '5m', true));
    await flush();
    for (let k = 0; k < GGRC_BUSY_TRIES + 2; k += 1) await advance(2_000);
    expect(liveUrls()).toHaveLength(GGRC_BUSY_TRIES);
    expect(r.result.current.phase).toBe('text');
    expect(r.result.current.canRetry).toBe(true);
    expect(vi.getTimerCount()).toBe(0);
  });
});

describe('useTvcBars — history [C8]', () => {
  it('warm false → NO history GET at open', async () => {
    renderHook(() => useTvcBars('MU', '5m', true, false));
    await flush();
    expect(histUrls()).toHaveLength(0);
  });

  it('warm true → exactly ONE page, before = the first bar START', async () => {
    const r = renderHook(() => useTvcBars('MU', '5m', true, true));
    await flush();
    expect(histUrls()).toEqual([`${API}${tvcPath('MU', '5m', firstT(pay()))}`]);
    expect(r.result.current.bars).toHaveLength(20);
    expect(r.result.current.added).toBe(10);
    await advance(60_000);
    expect(histUrls()).toHaveLength(1);
  });

  it('warm turning true later with no page loaded → ONE page', async () => {
    const r = renderHook(({ w }) => useTvcBars('MU', '5m', true, w), { initialProps: { w: false } });
    await flush();
    expect(histUrls()).toHaveLength(0);
    r.rerender({ w: true });
    await flush();
    expect(histUrls()).toHaveLength(1);
    r.rerender({ w: false });
    r.rerender({ w: true });
    await flush();
    expect(histUrls()).toHaveLength(1);
  });

  it('loadMore prepends; has_more false → the end words', async () => {
    hist = [{ json: pay({ from: -10, n: 11, has_more: false, refresh: 0 }) }];
    const r = renderHook(() => useTvcBars('MU', '5m', true));
    await flush();
    act(() => r.result.current.loadMore());
    await flush();
    expect(r.result.current.bars).toHaveLength(20);
    expect(r.result.current.notice).toBe(TVC_WORDS.historyEnd);
    act(() => r.result.current.loadMore());
    await flush();
    expect(histUrls()).toHaveLength(1);
  });

  it('NEGATIVE — a page whose boundary bar differs → the notice, held untouched, no loop', async () => {
    hist = [{ json: pay({ from: -10, n: 11, scale: 1.5, refresh: 0 }) }];
    const r = renderHook(() => useTvcBars('MU', '5m', true, true));
    await flush();
    expect(r.result.current.notice).toBe(TVC_WORDS.historyWait);
    expect(r.result.current.bars).toHaveLength(10);
    await advance(5_000);
    expect(histUrls()).toHaveLength(1);
  });
});

describe('useTvcBars — the merge resets [C13]', () => {
  it("a 'basis' reset (every close moved) drops the scroll-back and says so", async () => {
    live = [{ json: pay() }, { json: pay({ from: 1, n: 10, scale: 22 }) }];
    const r = renderHook(() => useTvcBars('MU', '5m', true, true));
    await flush();
    expect(r.result.current.bars).toHaveLength(20);
    await advance(60_000);
    expect(r.result.current.bars).toHaveLength(10);
    expect(r.result.current.bars[0].c).toBeCloseTo((10 + 0.01) * 22);
    expect(r.result.current.notice).toBe(TVC_WORDS.oldBasis);
  });

  it("a 'gap' reset (no overlap) drops the scroll-back with NO words", async () => {
    live = [{ json: pay() }, { json: pay({ from: 500, n: 10 }) }];
    const r = renderHook(() => useTvcBars('MU', '5m', true, true));
    await flush();
    expect(r.result.current.bars).toHaveLength(20);
    await advance(60_000);
    expect(r.result.current.bars).toHaveLength(10);
    expect(r.result.current.notice).toBeNull();
  });

  it('an equal overlap splices, history kept', async () => {
    live = [{ json: pay() }, { json: pay({ from: 1, n: 10 }) }];
    const r = renderHook(() => useTvcBars('MU', '5m', true, true));
    await flush();
    await advance(60_000);
    expect(r.result.current.bars).toHaveLength(21);
    expect(r.result.current.notice).toBeNull();
  });
});

describe('useTvcBars — NEGATIVE answers', () => {
  it('owner_only → tvcDeny() and no further GET', async () => {
    live = [{ json: { state: 'owner_only', text: 'The TV-style chart is the owner\'s only.' } }];
    const r = renderHook(() => useTvcBars('MU', '5m', true));
    await flush();
    expect(deny).toHaveBeenCalledTimes(1);
    await advance(600_000);
    expect(urls()).toHaveLength(1);
    expect(r.result.current.phase).toBe('text');
  });

  it('HTTP 500 on the FIRST read → the failed words + ↻; ↻ reads again', async () => {
    live = [{ status: 500 }, { json: pay() }];
    const r = renderHook(() => useTvcBars('MU', '5m', true));
    await flush();
    expect(r.result.current.phase).toBe('text');
    expect(r.result.current.text).toBe(TVC_WORDS.failed);
    expect(r.result.current.canRetry).toBe(true);
    act(() => r.result.current.reload());
    await flush();
    expect(r.result.current.phase).toBe('ok');
  });

  it('a rejected fetch on a RE-read keeps the chart (and keeps polling)', async () => {
    live = [{ json: pay() }, { reject: true }, { json: pay() }];
    const r = renderHook(() => useTvcBars('MU', '5m', true));
    await flush();
    await advance(60_000);
    expect(r.result.current.phase).toBe('ok');
    expect(r.result.current.bars).toHaveLength(10);
    await advance(60_000);
    expect(liveUrls()).toHaveLength(3);
  });

  it('a served error on a RE-read keeps the chart', async () => {
    live = [{ json: pay() }, { json: pay({ state: 'error' }) }];
    const r = renderHook(() => useTvcBars('MU', '5m', true));
    await flush();
    await advance(60_000);
    expect(r.result.current.phase).toBe('ok');
  });

  it.each(['bad_symbol', 'empty', 'off'])('%s → the served text, no poll', async (state) => {
    live = [{ json: pay({ state, text: `served ${state}` }) }];
    const r = renderHook(() => useTvcBars('MU', '5m', true));
    await flush();
    expect(r.result.current.phase).toBe('text');
    expect(r.result.current.text).toBe(`served ${state}`);
    expect(r.result.current.canRetry).toBe(false);
    expect(vi.getTimerCount()).toBe(0);
  });

  it('unmount aborts the read and the timer', async () => {
    const r = renderHook(() => useTvcBars('MU', '5m', true));
    await flush();
    r.unmount();
    expect(signals.every((s) => s.aborted)).toBe(true);
    expect(vi.getTimerCount()).toBe(0);
  });

  it('a symbol change discards the late answer of the old one', async () => {
    let release!: () => void;
    live = [{ json: pay({ sym: 'OLD', n: 3 }), hold: new Promise<void>((res) => { release = res; }) }, { json: pay({ sym: 'NEW', n: 7 }) }];
    const r = renderHook(({ s }) => useTvcBars(s, '5m', true), { initialProps: { s: 'OLD' } });
    await flush();
    r.rerender({ s: 'NEW' });
    await flush();
    release();
    await flush();
    expect(r.result.current.p?.symbol).toBe('NEW');
    expect(r.result.current.bars).toHaveLength(7);
  });

  it('a re-mounted card draws at once from the module cache, then refreshes', async () => {
    const a = renderHook(() => useTvcBars('MU', '5m', true));
    await flush();
    a.unmount();
    const b = renderHook(() => useTvcBars('MU', '5m', true));
    expect(b.result.current.phase).toBe('ok');
    expect(b.result.current.bars).toHaveLength(10);
    await flush();
    expect(liveUrls()).toHaveLength(2);
  });
});

/* REFIX 2026-12-06: the warm page was asked on EVERY mount (the LRU restored the extended bars, the flag did not
 * follow) — 4 mounts → 4 history GETs, bars 40 → 50 → 60 → 70. ONE warm page per (symbol, frame) (§3.5, §5.5). */
describe('useTvcBars — ONE warm page per (symbol, frame), not per mount', () => {
  it('4 mounts of a warm MU 5m card → exactly ONE history GET, the bars do not grow', async () => {
    const seen: number[] = [];
    for (let k = 0; k < 4; k += 1) {
      const r = renderHook(() => useTvcBars('MU', '5m', true, true));
      await flush();
      seen.push(r.result.current.bars.length);
      r.unmount();
    }
    expect(histUrls()).toHaveLength(1);
    expect(liveUrls()).toHaveLength(4);
    expect(seen).toEqual([20, 20, 20, 20]);
  });

  it('a frame flip and back → one page per frame, none on the return', async () => {
    const r = renderHook(({ tf }) => useTvcBars('MU', tf, true, true), { initialProps: { tf: '5m' as TvcTf } });
    await flush();
    r.rerender({ tf: '1m' });
    await flush();
    r.rerender({ tf: '5m' });
    await flush();
    expect(histUrls()).toEqual([
      `${API}${tvcPath('MU', '5m', firstT(pay()))}`,
      `${API}${tvcPath('MU', '1m', firstT(pay()))}`,
    ]);
  });

  it('NEGATIVE — a failed warm page still counts as asked: the re-mount does not re-ask', async () => {
    hist = [{ reject: true }];
    const a = renderHook(() => useTvcBars('MU', '5m', true, true));
    await flush();
    expect(histUrls()).toHaveLength(1);
    a.unmount();
    const b = renderHook(() => useTvcBars('MU', '5m', true, true));
    await flush();
    expect(histUrls()).toHaveLength(1);
    expect(b.result.current.bars).toHaveLength(10);
  });

  it('NEGATIVE — another symbol is its own (symbol, frame): it still gets its ONE page', async () => {
    const a = renderHook(() => useTvcBars('MU', '5m', true, true));
    await flush();
    a.unmount();
    live = [{ json: pay({ sym: 'ABTS' }) }];
    hist = [{ json: pay({ sym: 'ABTS', from: -10, n: 11, refresh: 0 }) }];
    renderHook(() => useTvcBars('ABTS', '5m', true, true));
    await flush();
    expect(histUrls()).toHaveLength(2);
    expect(histUrls()[1]).toContain('ABTS');
  });

  it('NEGATIVE — a cold mount (warm false) leaves no mark: a later warm re-mount still asks its ONE page', async () => {
    const a = renderHook(() => useTvcBars('MU', '5m', true, false));
    await flush();
    a.unmount();
    const b = renderHook(() => useTvcBars('MU', '5m', true, true));
    await flush();
    expect(histUrls()).toHaveLength(1);
    expect(b.result.current.bars).toHaveLength(20);
    b.unmount();
    renderHook(() => useTvcBars('MU', '5m', true, true));
    await flush();
    expect(histUrls()).toHaveLength(1);
  });

  it('his scroll (loadMore) on a re-mounted card still loads a page — only the warm one is held back', async () => {
    hist = [{ json: pay({ from: -10, n: 11, refresh: 0 }) }, { json: pay({ from: -20, n: 11, refresh: 0 }) }];
    const a = renderHook(() => useTvcBars('MU', '5m', true, true));
    await flush();
    a.unmount();
    const b = renderHook(() => useTvcBars('MU', '5m', true, true));
    await flush();
    expect(histUrls()).toHaveLength(1);
    act(() => b.result.current.loadMore());
    await flush();
    expect(histUrls()).toHaveLength(2);
    expect(b.result.current.bars).toHaveLength(30);
  });
});

/* REFIX 2026-12-07: the warm page was marked `paged` when ASKED; an unmount / frame flip aborted it in flight and the
 * mark stayed, so that (symbol, frame) never got its page (hold the history GET, mount / unmount / 3 re-mounts → 1
 * history GET, bars 10). §3.5: "no page was LOADED yet" — an aborted ask loaded nothing; it is asked again, once. */
describe('useTvcBars — an ABORTED warm page is asked again, once', () => {
  const held = (): Ans => ({ json: pay({ from: -10, n: 11, refresh: 0 }), hold: new Promise<void>(() => {}) });

  it('aborted on unmount → the next mount asks it exactly once and loads it; later mounts ask nothing', async () => {
    hist = [held(), { json: pay({ from: -10, n: 11, refresh: 0 }) }];
    const a = renderHook(() => useTvcBars('MU', '5m', true, true));
    await flush();
    expect(histUrls()).toHaveLength(1);
    expect(a.result.current.loadingMore).toBe(true);
    a.unmount();
    const b = renderHook(() => useTvcBars('MU', '5m', true, true));
    await flush();
    expect(histUrls()).toHaveLength(2);
    expect(histUrls()[1]).toBe(`${API}${tvcPath('MU', '5m', firstT(pay()))}`);
    expect(b.result.current.bars).toHaveLength(20);
    expect(b.result.current.loadingMore).toBe(false);
    b.unmount();
    for (let k = 0; k < 3; k += 1) {
      const c = renderHook(() => useTvcBars('MU', '5m', true, true));
      await flush();
      expect(c.result.current.bars).toHaveLength(20);
      c.unmount();
    }
    expect(histUrls()).toHaveLength(2);
  });

  it('aborted on EVERY mount → each mount asks exactly one (no burst, no loop)', async () => {
    hist = [held(), held(), held(), held(), held()];
    for (let k = 0; k < 4; k += 1) {
      const r = renderHook(() => useTvcBars('MU', '5m', true, true));
      await flush();
      await advance(5_000);
      expect(histUrls()).toHaveLength(k + 1);
      r.unmount();
    }
  });

  it('aborted on a frame flip → asked again on the return to that frame; the other frame keeps its one', async () => {
    hist = [held(), { json: pay({ tf: '1m', from: -10, n: 11, refresh: 0 }) }, { json: pay({ from: -10, n: 11, refresh: 0 }) }];
    const r = renderHook(({ tf }) => useTvcBars('MU', tf, true, true), { initialProps: { tf: '5m' as TvcTf } });
    await flush();
    r.rerender({ tf: '1m' });
    await flush();
    r.rerender({ tf: '5m' });
    await flush();
    expect(histUrls()).toEqual([
      `${API}${tvcPath('MU', '5m', firstT(pay()))}`,
      `${API}${tvcPath('MU', '1m', firstT(pay()))}`,
      `${API}${tvcPath('MU', '5m', firstT(pay()))}`,
    ]);
    expect(r.result.current.bars).toHaveLength(20);
    r.rerender({ tf: '1m' });
    await flush();
    expect(histUrls()).toHaveLength(3);
  });

  it('NEGATIVE — a live re-read landing while the page is in flight does not make the abort stick', async () => {
    hist = [held(), { json: pay({ from: -10, n: 11, refresh: 0 }) }];
    const a = renderHook(() => useTvcBars('MU', '5m', true, true));
    await flush();
    await advance(60_000);
    expect(liveUrls()).toHaveLength(2);
    a.unmount();
    renderHook(() => useTvcBars('MU', '5m', true, true));
    await flush();
    expect(histUrls()).toHaveLength(2);
  });

  it('NEGATIVE — a page that LOADED, then a scroll page aborted on unmount → the re-mount asks NO warm page', async () => {
    hist = [{ json: pay({ from: -10, n: 11, refresh: 0 }) }, held(), { json: pay({ from: -20, n: 11, refresh: 0 }) }];
    const a = renderHook(() => useTvcBars('MU', '5m', true, true));
    await flush();
    expect(a.result.current.bars).toHaveLength(20);
    act(() => a.result.current.loadMore());
    await flush();
    expect(histUrls()).toHaveLength(2);
    expect(a.result.current.loadingMore).toBe(true);
    a.unmount();
    const b = renderHook(() => useTvcBars('MU', '5m', true, true));
    await flush();
    expect(histUrls()).toHaveLength(2);
    expect(b.result.current.bars).toHaveLength(20);
  });

  it('NEGATIVE — a real failure (rejected / HTTP 500 / refused answer) keeps the mark: no re-ask on re-mount or poll', async () => {
    for (const a of [{ reject: true }, { status: 500 }, { json: pay({ state: 'error' }) }] as Ans[]) {
      resetTvcBarsCacheForTests();
      fetchMock.mockClear();
      hist = [a];
      const x = renderHook(() => useTvcBars('MU', '5m', true, true));
      await flush();
      await advance(60_000);
      expect(histUrls()).toHaveLength(1);
      expect(x.result.current.loadingMore).toBe(false);
      x.unmount();
      const y = renderHook(() => useTvcBars('MU', '5m', true, true));
      await flush();
      expect(histUrls()).toHaveLength(1);
      y.unmount();
    }
  });

  it('NEGATIVE — a real failure is retried only by his next gesture (loadMore), once per gesture', async () => {
    hist = [{ reject: true }, { json: pay({ from: -10, n: 11, refresh: 0 }) }];
    const r = renderHook(() => useTvcBars('MU', '5m', true, true));
    await flush();
    await advance(120_000);
    expect(histUrls()).toHaveLength(1);
    act(() => r.result.current.loadMore());
    await flush();
    expect(histUrls()).toHaveLength(2);
    expect(r.result.current.bars).toHaveLength(20);
  });
});
