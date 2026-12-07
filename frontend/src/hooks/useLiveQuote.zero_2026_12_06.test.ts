import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { renderHook, waitFor, act } from '@testing-library/react';

/* BUG 1 (2026-12-06, "fix those bugs.."): overnight the quote path served
   last_price 0.0. A price <= 0 never replaces a cached quote (GET /quote,
   POST /quotes, the SSE tick); with nothing cached it is stored as a miss
   (ok false, last_price null). A positive price still wins. */

const bus = vi.hoisted(() => ({ handlers: [] as Array<(e: any) => void> }));
vi.mock('../lib/eventBus', () => ({
  subscribe: (_type: string, fn: (e: any) => void) => {
    bus.handlers.push(fn);
    return () => { bus.handlers = bus.handlers.filter((h) => h !== fn); };
  },
  registerSymbolInterest: () => {},
}));

type Mod = typeof import('./useLiveQuote');
let mod: Mod;
let getBody: any;
let postBody: any;

function jsonResponse(body: any) {
  return Promise.resolve({ ok: true, json: () => Promise.resolve(body) } as any);
}

beforeEach(async () => {
  vi.resetModules();
  bus.handlers = [];
  getBody = null;
  postBody = null;
  vi.stubGlobal('fetch', vi.fn((_url: string, init?: any) =>
    jsonResponse(init?.method === 'POST' ? postBody : getBody)));
  mod = await import('./useLiveQuote');
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

/** Seed the cache with a GET /quote 12.34 through the hook itself. */
async function seed1234(sym = 'AAA') {
  getBody = { ticker: sym, symbol: sym, ok: true, last_price: 12.34, day_pct: 1.0 };
  const h = renderHook(() => mod.useLiveQuote(sym));
  await waitFor(() => expect(mod.getCachedQuote(sym)?.last_price).toBe(12.34));
  return h;
}

describe('payloadToQuote — SSE tick', () => {
  it('NEGATIVE price 0 → ok false, last_price null', () => {
    const q = mod.payloadToQuote({ symbol: 'aaa', price: 0, prev_close: 10 });
    expect(q?.ok).toBe(false);
    expect(q?.last_price).toBeNull();
    expect(q?.day_pct).toBeNull();
  });
  it('NEGATIVE negative / NaN price → ok false, last_price null', () => {
    expect(mod.payloadToQuote({ symbol: 'A', price: -1 })?.last_price).toBeNull();
    expect(mod.payloadToQuote({ symbol: 'A', price: Number.NaN })?.ok).toBe(false);
  });
  it('a positive price is ok with its day %', () => {
    const q = mod.payloadToQuote({ symbol: 'aaa', price: 11, prev_close: 10 });
    expect(q?.ok).toBe(true);
    expect(q?.last_price).toBe(11);
    expect(q?.day_pct).toBeCloseTo(10, 6);
  });
});

describe('GET /quote prefill', () => {
  it('NEGATIVE a {last_price: 0} GET does not replace a cached 12.34', async () => {
    const h = await seed1234();
    h.unmount();
    getBody = { ticker: 'AAA', ok: true, last_price: 0, day_pct: -100 };
    const t0 = Date.now();
    vi.spyOn(Date, 'now').mockReturnValue(t0 + 61_000);    // past the 60 s TTL
    const fetchMock = fetch as unknown as ReturnType<typeof vi.fn>;
    const before = fetchMock.mock.calls.length;
    const h2 = renderHook(() => mod.useLiveQuote('AAA'));
    await waitFor(() => expect(fetchMock.mock.calls.length).toBe(before + 1));
    await act(async () => { await Promise.resolve(); await Promise.resolve(); });
    expect(mod.getCachedQuote('AAA')?.last_price).toBe(12.34);
    expect(h2.result.current?.last_price).toBe(12.34);
  });

  it('NEGATIVE a {last_price: 0} GET with nothing cached is stored as a miss', async () => {
    getBody = { ticker: 'BBB', ok: true, last_price: 0 };
    renderHook(() => mod.useLiveQuote('BBB'));
    await waitFor(() => expect(mod.getCachedQuote('BBB')).not.toBeNull());
    const q = mod.getCachedQuote('BBB')!;
    expect(q.ok).toBe(false);
    expect(q.last_price).toBeNull();
  });

  it('a positive GET still replaces an older http quote', async () => {
    const h = await seed1234();
    h.unmount();
    getBody = { ticker: 'AAA', ok: true, last_price: 13.5 };
    const t0 = Date.now();
    vi.spyOn(Date, 'now').mockReturnValue(t0 + 61_000);
    renderHook(() => mod.useLiveQuote('AAA'));
    await waitFor(() => expect(mod.getCachedQuote('AAA')?.last_price).toBe(13.5));
  });
});

describe('POST /quotes bulk prefill', () => {
  it('NEGATIVE a bulk {last_price: 0} row does not replace a cached 12.34', async () => {
    await seed1234();
    postBody = { quotes: { AAA: { ticker: 'AAA', ok: true, last_price: 0, day_pct: -100 } } };
    await mod.prefillBulkQuotes(['AAA']);
    expect(mod.getCachedQuote('AAA')?.last_price).toBe(12.34);
    expect(mod.getCachedQuote('AAA')?.ok).toBe(true);
  });

  it('NEGATIVE a bulk {last_price: 0} row with nothing cached is stored as a miss', async () => {
    postBody = { quotes: { CCC: { ticker: 'CCC', ok: true, last_price: 0 } } };
    await mod.prefillBulkQuotes(['CCC']);
    const q = mod.getCachedQuote('CCC')!;
    expect(q.ok).toBe(false);
    expect(q.last_price).toBeNull();
  });

  it('NEGATIVE a negative bulk price is no price either', async () => {
    await seed1234();
    postBody = { quotes: { AAA: { ok: true, last_price: -5 } } };
    await mod.prefillBulkQuotes(['AAA']);
    expect(mod.getCachedQuote('AAA')?.last_price).toBe(12.34);
  });

  it('a positive bulk row still replaces an http quote', async () => {
    await seed1234();
    postBody = { quotes: { AAA: { ok: true, last_price: 14.2, day_pct: 2 } } };
    await mod.prefillBulkQuotes(['AAA']);
    expect(mod.getCachedQuote('AAA')?.last_price).toBe(14.2);
  });
});

describe('SSE quote.update', () => {
  it('NEGATIVE a price-0 tick does not replace a cached 12.34; a positive tick still wins', async () => {
    const h = await seed1234();
    expect(bus.handlers.length).toBeGreaterThan(0);
    act(() => { bus.handlers.forEach((fn) => fn({ payload: { symbol: 'AAA', price: 0, prev_close: 12 } })); });
    expect(mod.getCachedQuote('AAA')?.last_price).toBe(12.34);
    expect(h.result.current?.last_price).toBe(12.34);
    act(() => { bus.handlers.forEach((fn) => fn({ payload: { symbol: 'AAA', price: 12.5, prev_close: 12 } })); });
    expect(mod.getCachedQuote('AAA')?.last_price).toBe(12.5);
    expect(mod.getCachedQuote('AAA')?._source).toBe('sse');
    expect(h.result.current?.last_price).toBe(12.5);
  });
});
