/* useDepthBook — 📖 the IBKR order book hook (2026-11-29, spec l2book rev 2 §3.11, WP fe-book).
 * Ajay: "Let's do IBKR with API please". 🔴 outside Gajjala; DISPLAY ONLY, UNMEASURED, READ-ONLY.
 * A hand-written EventSource (records its URL, readyState, close(), addEventListener; the test fires `book` / `hb` and
 * an `error` with a chosen readyState) and vitest fake timers: no test waits on the wall clock.
 * C3 (the dead stream): CLOSED → retry 3/5/10/20/30 s then gaveUp; CONNECTING → reconnecting, ladder cleared; the `hb`
 * watchdog; ONE re-subscribe on not_subscribed, NEVER on evicted. C4 (the heat clock): history upserted on col_seq.
 * NEGATIVES: 404 → forbidden and nothing else ever; late answers print nothing; refPrice never re-subscribes; no request
 * after gaveUp / unmount; col_seq +1 × 60 → 4 GETs, not 60. */
import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { API } from '../lib/apiBase';
import {
  DEPTH_HB_EVENT, DEPTH_RESUB_MS, DEPTH_RETRY_DELAYS_MS, DEPTH_STALL_MS, depthStreamPath, type DepthCol,
} from '../lib/depthBook';
import { useDepthBook } from './useDepthBook';

class FakeES {
  static all: FakeES[] = [];
  url: string;
  readyState = 0;
  closed = false;
  onerror: ((e: Event) => void) | null = null;
  private ls = new Map<string, Set<(e: MessageEvent) => void>>();
  constructor(url: string) { this.url = url; FakeES.all.push(this); log.push(`es:${url}`); }
  addEventListener(type: string, fn: (e: MessageEvent) => void) {
    if (!this.ls.has(type)) this.ls.set(type, new Set());
    this.ls.get(type)!.add(fn);
  }
  removeEventListener(type: string, fn: (e: MessageEvent) => void) { this.ls.get(type)?.delete(fn); }
  close() { this.closed = true; this.readyState = 2; }
  fire(type: string, data: unknown) {
    this.readyState = 1;
    this.ls.get(type)?.forEach((fn) => fn({ data: JSON.stringify(data) } as MessageEvent));
  }
  error(readyState: 0 | 2) { this.readyState = readyState; this.onerror?.(new Event('error')); }
}

type Ans = { status: number; body?: unknown } | 'reject';
let log: string[] = [];
let subAns: () => Ans | Promise<Ans>;
let histAns: (url: string) => Ans | Promise<Ans>;
let bookAns: () => Ans | Promise<Ans>;
let fetchMock: ReturnType<typeof vi.fn>;

function book(over: Record<string, unknown> = {}) {
  return {
    symbol: 'AAPL', state: 'ok', text: null, provider: 'fake', fake: true, banner: 'FAKE FEED', rev: 'r', seq: 1,
    as_of_et: '10:00:00 ET', bids: [{ price: 100, size: 300, cum: 300, venues: [] }],
    asks: [{ price: 100.01, size: 200, cum: 200, venues: [] }], best_bid: 100, best_ask: 100.01, mid: 100.005,
    spread: 0.01, spread_pct: 0.01, crossed: false, agg: null, col_seq: 0, venues_seen: ['NSDQ'], venues_note: null,
    sanity_note: null, ib_text: null, honesty: 'h', coverage: 'c', ...over,
  };
}
const col = (t: number): DepthCol => ({ t, dt: 15, bp: [100], bs: [3], ap: [100.01], as: [2] });
const subBody = (over: Record<string, unknown> = {}, notice: string | null = null) =>
  ({ ok: true, symbol: 'AAPL', evicted: null, notice, book: book(over) });

const urlOf = (c: unknown[]) => String(c[0]);
const posts = () => fetchMock.mock.calls.filter((c) => urlOf(c).includes('/subscribe'));
const hists = () => fetchMock.mock.calls.filter((c) => urlOf(c).includes('/history'));
const allCalls = () => fetchMock.mock.calls.length;
const lastEs = () => FakeES.all[FakeES.all.length - 1];

function deferred<T>() {
  let resolve!: (v: T) => void;
  const p = new Promise<T>((r) => { resolve = r; });
  return { p, resolve };
}
async function flush() {
  await act(async () => { for (let i = 0; i < 30; i += 1) await Promise.resolve(); });
}
async function tick(ms: number) {
  await act(async () => { await vi.advanceTimersByTimeAsync(ms); });
  await flush();
}
async function fire(type: string, data: unknown) {
  await act(async () => { lastEs().fire(type, data); });
  await flush();
}
async function err(readyState: 0 | 2) {
  await act(async () => { lastEs().error(readyState); });
  await flush();
}

beforeEach(() => {
  vi.useFakeTimers();
  log = [];
  FakeES.all = [];
  subAns = () => ({ status: 200, body: subBody() });
  histAns = () => ({ status: 200, body: { step_s: 15, cols: [] } });
  bookAns = () => ({ status: 200, body: book() });
  fetchMock = vi.fn(async (url: string) => {
    log.push(`fetch:${url}`);
    const a = await (url.includes('/subscribe') ? subAns() : url.includes('/history') ? histAns(url) : bookAns());
    if (a === 'reject') throw new TypeError('network down');
    return { ok: a.status >= 200 && a.status < 300, status: a.status, json: async () => a.body } as unknown as Response;
  });
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('EventSource', FakeES);
});
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

async function mount(sym: string | null = 'AAPL', ref: number | null = 101.5) {
  const h = renderHook(({ s, r }) => useDepthBook(s, r), { initialProps: { s: sym, r: ref } });
  await flush();
  return h;
}

describe('the happy path', () => {
  it('200 subscribe → history GET carrying step=15 → one EventSource on the stream path; a book event updates the book', async () => {
    const h = await mount();
    expect(log[0]).toBe(`fetch:${API}/orderflow/depth/AAPL/subscribe`);
    expect(log[1]).toBe(`fetch:${API}/orderflow/depth/AAPL/history?step=15`);
    expect(log[2]).toBe(`es:${API}${depthStreamPath('AAPL')}`);
    expect(FakeES.all).toHaveLength(1);
    const init = posts()[0][1] as RequestInit;
    expect(init.method).toBe('POST');
    expect(init.credentials).toBe('include');
    expect(init.cache).toBe('no-store');
    expect(JSON.parse(String(init.body))).toEqual({ ref_price: 101.5 });
    expect(h.result.current.book?.symbol).toBe('AAPL');
    await fire('book', book({ seq: 9, bids: [{ price: 99, size: 1, cum: 1, venues: [] }] }));
    expect(h.result.current.phase).toBe('live');
    expect(h.result.current.book?.seq).toBe(9);
    expect(h.result.current.book?.bids[0].price).toBe(99);
  });

  it('the served notice comes through', async () => {
    subAns = () => ({ status: 200, body: subBody({}, 'served limit notice') });
    const h = await mount();
    expect(h.result.current.notice).toBe('served limit notice');
  });

  it('null symbol → idle, nothing asked', async () => {
    const h = await mount(null);
    expect(h.result.current.phase).toBe('idle');
    expect(allCalls()).toBe(0);
    expect(FakeES.all).toHaveLength(0);
  });

  it('NEGATIVE: a 404 on subscribe → forbidden, no GET, no EventSource, and NO retry however long the timers run', async () => {
    subAns = () => ({ status: 404 });
    const h = await mount();
    expect(h.result.current.phase).toBe('forbidden');
    expect(h.result.current.book).toBeNull();
    await tick(10 * 60 * 1000);
    expect(allCalls()).toBe(1);
    expect(hists()).toHaveLength(0);
    expect(FakeES.all).toHaveLength(0);
  });

  it('unmount closes the stream', async () => {
    const h = await mount();
    const es = lastEs();
    h.unmount();
    expect(es.closed).toBe(true);
  });

  it('a symbol change closes the old stream first', async () => {
    const h = await mount();
    const old = lastEs();
    h.rerender({ s: 'MSFT', r: 300 });
    expect(old.closed).toBe(true);
    await flush();
    expect(FakeES.all).toHaveLength(2);
    expect(lastEs().url).toBe(`${API}${depthStreamPath('MSFT')}`);
    expect(urlOf(posts()[1])).toContain('/MSFT/subscribe');
  });

  it('NEGATIVE: a late answer after close prints nothing and schedules nothing', async () => {
    const d = deferred<Ans>();
    subAns = () => d.p;
    const h = await mount();
    h.unmount();
    d.resolve({ status: 200, body: subBody() });
    await flush();
    expect(FakeES.all).toHaveLength(0);
    expect(hists()).toHaveLength(0);
    const d2 = deferred<Ans>();
    subAns = () => d2.p;
    const h2 = await mount('AAPL');
    subAns = () => ({ status: 200, body: { ...subBody({ symbol: 'MSFT' }), symbol: 'MSFT' } });
    h2.rerender({ s: 'MSFT', r: 1 });
    await flush();
    d2.resolve({ status: 200, body: subBody({ symbol: 'AAPL', seq: 777 }) });
    await flush();
    expect(h2.result.current.book?.symbol).toBe('MSFT');
    expect(FakeES.all.map((e) => e.url)).toEqual([`${API}${depthStreamPath('MSFT')}`]);
  });

  it('NEGATIVE: refPrice changing does NOT re-subscribe', async () => {
    const h = await mount('AAPL', 100);
    h.rerender({ s: 'AAPL', r: 100.5 });
    h.rerender({ s: 'AAPL', r: 101 });
    await flush();
    expect(posts()).toHaveLength(1);
    expect(FakeES.all).toHaveLength(1);
  });

  it('no EventSource in the runtime: one GET book, no stream', async () => {
    vi.stubGlobal('EventSource', undefined);
    const h = await mount();
    const books = fetchMock.mock.calls.filter((c) => urlOf(c).endsWith('/book'));
    expect(books).toHaveLength(1);
    expect(h.result.current.phase).toBe('live');
    expect(FakeES.all).toHaveLength(0);
  });
});

describe('C4 the heat clock', () => {
  it('col_seq moving by less than the step → no GET; by the step → ONE GET with since = last.t - 1; none while in flight; going DOWN → one GET', async () => {
    subAns = () => ({ status: 200, body: subBody({ col_seq: 100 }) });
    histAns = () => ({ status: 200, body: { step_s: 15, cols: [col(1000), col(1015)] } });
    const h = await mount();
    expect(hists()).toHaveLength(1);
    expect(h.result.current.cols.map((c) => c.t)).toEqual([1000, 1015]);
    for (let s = 101; s <= 114; s += 1) await fire('book', book({ col_seq: s }));
    expect(hists()).toHaveLength(1);
    const d = deferred<Ans>();
    histAns = () => d.p;
    await fire('book', book({ col_seq: 115 }));
    expect(hists()).toHaveLength(2);
    expect(urlOf(hists()[1])).toBe(`${API}/orderflow/depth/AAPL/history?since=1014&step=15`);
    await fire('book', book({ col_seq: 131 }));
    expect(hists()).toHaveLength(2);
    d.resolve({ status: 200, body: { step_s: 15, cols: [{ ...col(1015), bs: [9] }, col(1030)] } });
    await flush();
    expect(h.result.current.cols.map((c) => c.t)).toEqual([1000, 1015, 1030]);
    expect(h.result.current.cols[1].bs).toEqual([9]);
    histAns = () => ({ status: 200, body: { step_s: 15, cols: [] } });
    await fire('book', book({ col_seq: 3 }));
    expect(hists()).toHaveLength(3);
    expect(urlOf(hists()[2])).toContain('since=1029');
  });

  it('cols keeps its identity on a book event that brought no history', async () => {
    histAns = () => ({ status: 200, body: { step_s: 15, cols: [col(0)] } });
    const h = await mount();
    const before = h.result.current.cols;
    await fire('book', book({ col_seq: 1 }));
    await fire('book', book({ col_seq: 2 }));
    expect(h.result.current.cols).toBe(before);
  });

  it('NEGATIVE: an empty history answer leaves cols the same object', async () => {
    histAns = () => ({ status: 200, body: { step_s: 15, cols: [col(0)] } });
    const h = await mount();
    const before = h.result.current.cols;
    histAns = () => ({ status: 200, body: { step_s: 15, cols: [] } });
    await fire('book', book({ col_seq: 15 }));
    expect(hists()).toHaveLength(2);
    expect(h.result.current.cols).toBe(before);
  });

  it('NEGATIVE: 60 book events with col_seq +1 each → 4 history GETs after the first, not 60', async () => {
    const h = await mount();
    expect(hists()).toHaveLength(1);
    for (let s = 1; s <= 60; s += 1) await fire('book', book({ col_seq: s }));
    expect(hists()).toHaveLength(5);
    expect(h.result.current.phase).toBe('live');
  });

  it('the store step is the served step: 30 → refresh at +30 with step=30', async () => {
    histAns = () => ({ status: 200, body: { step_s: 30, cols: [] } });
    await mount();
    await fire('book', book({ col_seq: 15 }));
    expect(hists()).toHaveLength(1);
    await fire('book', book({ col_seq: 30 }));
    expect(hists()).toHaveLength(2);
    expect(urlOf(hists()[1])).toContain('step=30');
  });

  it('a failed history is not fatal: the ladder stays live', async () => {
    histAns = () => 'reject';
    const h = await mount();
    await fire('book', book({ col_seq: 1 }));
    expect(h.result.current.phase).toBe('live');
    expect(h.result.current.book).not.toBeNull();
  });
});

describe('C3 the dead stream', () => {
  it('error CLOSED → book null, failed, stream closed; after [0] a NEW POST and a NEW EventSource; a book event → live and the counter returns to 0', async () => {
    const h = await mount();
    await fire('book', book());
    const es1 = lastEs();
    await err(2);
    expect(h.result.current.book).toBeNull();
    expect(h.result.current.phase).toBe('failed');
    expect(es1.closed).toBe(true);
    await tick(DEPTH_RETRY_DELAYS_MS[0] - 1);
    expect(posts()).toHaveLength(1);
    await tick(1);
    expect(posts()).toHaveLength(2);
    expect(FakeES.all).toHaveLength(2);
    await fire('book', book());
    expect(h.result.current.phase).toBe('live');
    await err(2);
    await tick(DEPTH_RETRY_DELAYS_MS[0] - 1);
    expect(posts()).toHaveLength(2);
    await tick(1);
    expect(posts()).toHaveLength(3);
  });

  it('five failed runs wait 3, 5, 10, 20, 30 s; then gaveUp; NEGATIVE no request of any kind for the next 10 minutes', async () => {
    const h = await mount();
    subAns = () => ({ status: 500 });
    await err(2);
    for (let i = 0; i < DEPTH_RETRY_DELAYS_MS.length; i += 1) {
      const n = posts().length;
      expect(h.result.current.phase).toBe('failed');
      await tick(DEPTH_RETRY_DELAYS_MS[i] - 1);
      expect(posts()).toHaveLength(n);
      await tick(1);
      expect(posts()).toHaveLength(n + 1);
    }
    expect(h.result.current.phase).toBe('gaveUp');
    expect(h.result.current.book).toBeNull();
    const calls = allCalls();
    const streams = FakeES.all.length;
    await tick(10 * 60 * 1000);
    expect(allCalls()).toBe(calls);
    expect(FakeES.all).toHaveLength(streams);
    expect(h.result.current.phase).toBe('gaveUp');
  });

  it('a subscribe POST answering 500, 429 or a network error takes the same path; NEGATIVE 404 does not', async () => {
    for (const a of [{ status: 500 }, { status: 429 }, 'reject'] as Ans[]) {
      fetchMock.mockClear();
      FakeES.all = [];
      subAns = () => a;
      const h = await mount();
      expect(h.result.current.phase).toBe('failed');
      expect(FakeES.all).toHaveLength(0);
      subAns = () => ({ status: 200, body: subBody() });
      await tick(DEPTH_RETRY_DELAYS_MS[0]);
      expect(posts()).toHaveLength(2);
      expect(FakeES.all).toHaveLength(1);
      h.unmount();
    }
    fetchMock.mockClear();
    subAns = () => ({ status: 404 });
    const h = await mount();
    expect(h.result.current.phase).toBe('forbidden');
    await tick(DEPTH_RETRY_DELAYS_MS[0] * 10);
    expect(posts()).toHaveLength(1);
  });

  it('error CONNECTING → reconnecting, book null, NO new POST; the next book event restores live', async () => {
    const h = await mount();
    await fire('book', book());
    await err(0);
    expect(h.result.current.phase).toBe('reconnecting');
    expect(h.result.current.book).toBeNull();
    expect(lastEs().closed).toBe(false);
    await tick(10000);
    expect(posts()).toHaveLength(1);
    await fire('book', book({ seq: 5 }));
    expect(h.result.current.phase).toBe('live');
    expect(h.result.current.book?.seq).toBe(5);
  });

  it('the watchdog: no book and no hb for DEPTH_STALL_MS → the retry path', async () => {
    const h = await mount();
    await fire('book', book());
    const es = lastEs();
    await tick(DEPTH_STALL_MS - 1000);
    expect(h.result.current.phase).toBe('live');
    await tick(6000);
    expect(h.result.current.phase).toBe('failed');
    expect(h.result.current.book).toBeNull();
    expect(es.closed).toBe(true);
    await tick(DEPTH_RETRY_DELAYS_MS[0]);
    expect(posts()).toHaveLength(2);
  });

  it('NEGATIVE: hb events every 15 s for 5 minutes keep it live with no POST', async () => {
    const h = await mount();
    await fire('book', book());
    for (let i = 0; i < 20; i += 1) {
      await tick(15000);
      await fire(DEPTH_HB_EVENT, {});
    }
    expect(h.result.current.phase).toBe('live');
    expect(posts()).toHaveLength(1);
    expect(FakeES.all).toHaveLength(1);
  });

  it('a not_subscribed frame → exactly ONE re-POST, the stream NOT reopened; NEGATIVE 40 more inside DEPTH_RESUB_MS → still one; after it a further one', async () => {
    const h = await mount();
    const ns = book({ state: 'not_subscribed', text: 'not subscribed', bids: [], asks: [] });
    await fire('book', ns);
    expect(posts()).toHaveLength(2);
    expect(FakeES.all).toHaveLength(1);
    expect(lastEs().closed).toBe(false);
    for (let i = 0; i < 40; i += 1) {
      await tick(200);
      await fire('book', ns);
    }
    expect(posts()).toHaveLength(2);
    await tick(DEPTH_RESUB_MS);
    await fire('book', ns);
    expect(posts()).toHaveLength(3);
    expect(FakeES.all).toHaveLength(1);
    expect(h.result.current.phase).toBe('live');
  });

  it('NEGATIVE: an evicted frame → NO POST, ever', async () => {
    await mount();
    const ev = book({ state: 'evicted', text: 'served limit words', bids: [], asks: [] });
    for (let i = 0; i < 30; i += 1) {
      await fire('book', ev);
      await tick(DEPTH_RESUB_MS);
    }
    expect(posts()).toHaveLength(1);
  });

  it('NEGATIVE: unmount during a pending retry → no POST after it', async () => {
    const h = await mount();
    await err(2);
    h.unmount();
    await tick(10 * 60 * 1000);
    expect(posts()).toHaveLength(1);
    expect(FakeES.all).toHaveLength(1);
  });

  it('cols survives a retry', async () => {
    histAns = () => ({ status: 200, body: { step_s: 15, cols: [col(0), col(15)] } });
    const h = await mount();
    const before = h.result.current.cols;
    await err(2);
    expect(h.result.current.cols).toBe(before);
    histAns = () => ({ status: 200, body: { step_s: 15, cols: [] } });
    await tick(DEPTH_RETRY_DELAYS_MS[0]);
    expect(posts()).toHaveLength(2);
    expect(h.result.current.cols).toBe(before);
    expect(urlOf(hists()[1])).toContain('since=14');
  });
});
