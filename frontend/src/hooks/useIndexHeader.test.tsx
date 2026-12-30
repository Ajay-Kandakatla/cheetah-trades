/* The one header store (2026-12-28, header spec rev 2 §3.6). Synthetic seed and prints; the clock is faked. */
import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import gaugeSrc from './useMarketGauge.ts?raw';
import src from './useIndexHeader.ts?raw';

const bus = vi.hoisted(() => ({ handlers: [] as Array<(e: unknown) => void>, subs: 0, offs: 0, registered: [] as string[][], ready: 1 as number | null, open: [] as Array<(n: number) => void> }));
vi.mock('../lib/eventBus', () => ({
  subscribe: (_t: string, fn: (e: unknown) => void) => {
    bus.subs += 1;
    bus.handlers.push(fn);
    return () => { bus.offs += 1; bus.handlers = bus.handlers.filter((h) => h !== fn); };
  },
  registerSymbolInterest: (s: string[]) => { bus.registered.push(s); },
  busReadyState: () => bus.ready,
  onBusOpen: (fn: (n: number) => void) => { bus.open.push(fn); return () => { bus.open = bus.open.filter((h) => h !== fn); }; },
}));

const ms = (d: string, t: string) => Date.parse(`${d}T${t}-05:00`);
const session = (date: string, prev: string, eve: string) => ({
  date, prev, overnight_open_ms: ms(eve, '20:00:00'), overnight_close_ms: ms(date, '04:00:00'),
  open_ms: ms(date, '09:30:00'), close_ms: ms(date, '16:00:00'), ext_close_ms: ms(date, '20:00:00'),
});
const SESSIONS = [session('2037-12-21', '2037-12-18', '2037-12-20'), session('2037-12-22', '2037-12-21', '2037-12-21'), session('2037-12-23', '2037-12-22', '2037-12-22')];
const row = (asOf = '2037-12-21', e = 100) => ({
  ok: true, reason: null, as_of: asOf, close: 100, prev_as_of: '2037-12-18', prev_close: 99, bars: 120,
  dates: ['2037-12-18', asOf], closes: [99, 100],
  curves: ['ema9', 'ema21', 'ema50'].map((tone) => ({ tone, values: [e, e], last: e })),
});
const NOW = ms('2037-12-22', '10:00:00');
const seedAt = (server: number, r = row()) => ({
  server_ms: server, stale_print_sec: 180, prev_close_tol_pct: 1, calendar_reason: null, sessions: SESSIONS, rows: { SPY: r, QQQ: r },
});
const frame = (price: number, tradeTs: number, symbol = 'SPY') => ({
  type: 'quote.update', ts: 1, payload: { symbol, price, source: 'massive_ws', trade_ts: tradeTs, print: { class: 'regular', prev_close: 100 } },
});
const push = (e: unknown) => act(() => { bus.handlers.forEach((h) => h(e)); });
const flush = (t = 0) => act(async () => { await vi.advanceTimersByTimeAsync(t); });

let hook: typeof import('./useIndexHeader');
let get: ReturnType<typeof vi.fn>;
let answer: () => unknown;

beforeEach(async () => {
  vi.resetModules();
  vi.useFakeTimers();
  vi.setSystemTime(NOW);
  Object.assign(bus, { handlers: [], subs: 0, offs: 0, registered: [], ready: 1, open: [] });
  answer = () => seedAt(Date.now());
  get = vi.fn(async () => { const body = answer(); return { ok: body !== null, json: async () => body }; });
  vi.stubGlobal('fetch', get);
  hook = await import('./useIndexHeader');
});
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

describe('one store for the tab', () => {
  it('two mounts: one subscription, one registration, one GET; the last unmount removes all', async () => {
    const a = renderHook(() => hook.useIndexHeader());
    const b = renderHook(() => hook.useIndexHeader());
    await flush();
    expect([bus.subs, bus.registered, get.mock.calls.length]).toEqual([1, [['SPY', 'QQQ']], 1]);
    expect(get.mock.calls[0][0]).toMatch(/\/market\/index-ema$/);
    expect(get.mock.calls[0][1]).toEqual({ cache: 'no-store' });
    expect(b.result.current).toBe(a.result.current);
    expect(vi.getTimerCount()).toBe(2);
    a.unmount();
    expect([bus.offs, vi.getTimerCount()]).toEqual([0, 2]);
    b.unmount();
    expect([bus.offs, bus.handlers.length, vi.getTimerCount()]).toEqual([1, 0, 0]);
    await flush(20 * 60_000);
    expect(get).toHaveBeenCalledTimes(1);
  });

  it('a tick reaches the row without a request; NEGATIVE: other symbols and repeats notify nobody', async () => {
    let renders = 0;
    const h = renderHook(() => { renders += 1; return hook.useIndexHeader(); });
    await flush();
    push(frame(110, NOW - 1000));
    expect(h.result.current.rows![0]).toMatchObject({ symbol: 'SPY', price: '110.00', basis: 'now', state: 'live' });
    expect(h.result.current.rows![0].ema[0].text).toBe('102.00');                   // 100 + 2/10 × (110 − 100)
    expect(h.result.current.rows![1]).toMatchObject({ symbol: 'QQQ', state: 'no_quote' });
    const seen = renders;
    push(frame(50, NOW, 'NVDA'));
    for (let i = 0; i < 1000; i += 1) push(frame(110, NOW - 1000));
    push(frame(90, NOW - 5000));
    push({ type: 'quote.update', ts: 1, payload: null });
    expect(renders).toBe(seen);
    expect(h.result.current.rows![0].ema[0].text).toBe('102.00');
    expect(get).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE: a frame before the first seed is dropped, not guessed into a session', async () => {
    const h = renderHook(() => hook.useIndexHeader());
    push(frame(110, NOW - 1000));
    expect(h.result.current).toEqual({ rows: null, failed: false });
    await flush();
    expect(h.result.current.rows![0].state).toBe('no_quote');
  });
});

describe('the seed', () => {
  it('refreshes every TTL, the gauge\'s own', async () => {
    const ttl = (s: string) => s.match(/^const TTL = ([^;]+);/m)?.[1];
    expect(ttl(src)).toBe('5 * 60 * 1000');
    expect(ttl(src)).toBe(ttl(gaugeSrc));
    renderHook(() => hook.useIndexHeader());
    await flush(5 * 60_000 - 1);
    expect(get).toHaveBeenCalledTimes(1);
    await flush(1);
    expect(get).toHaveBeenCalledTimes(2);
  });

  it('10 remounts reuse the one seed, and the refresh stays on the first one\'s clock', async () => {
    let h = renderHook(() => hook.useIndexHeader());
    await flush();
    push(frame(110, NOW - 1000));
    for (let i = 0; i < 10; i += 1) {
      h.unmount();
      h = renderHook(() => hook.useIndexHeader());
      await flush(1000);
      expect(h.result.current.rows![0]).toMatchObject({ price: '110.00', basis: 'now', state: 'live' });
    }
    expect(get).toHaveBeenCalledTimes(1);
    expect([bus.handlers.length, vi.getTimerCount()]).toEqual([1, 2]);
    await flush(5 * 60_000 - 10_000 - 1);
    expect(get).toHaveBeenCalledTimes(1);
    await flush(1);
    expect(get).toHaveBeenCalledTimes(2);
    await flush(5 * 60_000);
    expect(get).toHaveBeenCalledTimes(3);
  });

  it('a remount shows the stream as it is now, not as it was; NEGATIVE: a seed past its TTL is asked for again', async () => {
    const a = renderHook(() => hook.useIndexHeader());
    await flush();
    push(frame(110, NOW - 1000));
    a.unmount();
    bus.ready = 2;
    const b = renderHook(() => hook.useIndexHeader());
    expect(b.result.current.rows![0].state).toBe('offline');
    expect(get).toHaveBeenCalledTimes(1);
    b.unmount();
    await flush(5 * 60_000);
    expect(get).toHaveBeenCalledTimes(1);
    renderHook(() => hook.useIndexHeader());
    await flush();
    expect(get).toHaveBeenCalledTimes(2);
  });

  it('NEGATIVE: remounts while the first read runs, or after it failed, ask no second time before the TTL', async () => {
    answer = () => null;
    let h = renderHook(() => hook.useIndexHeader());
    for (let i = 0; i < 10; i += 1) {
      h.unmount();
      h = renderHook(() => hook.useIndexHeader());
      if (i > 4) await flush();
    }
    expect(h.result.current).toEqual({ rows: null, failed: true });
    expect(get).toHaveBeenCalledTimes(1);
    answer = () => seedAt(Date.now());
    await flush(5 * 60_000);
    expect(get).toHaveBeenCalledTimes(2);
    expect(h.result.current.rows).toHaveLength(2);
  });

  it('failed only while there is none; a later failure keeps the last good one', async () => {
    answer = () => null;
    const h = renderHook(() => hook.useIndexHeader());
    await flush();
    expect(h.result.current).toEqual({ rows: null, failed: true });
    answer = () => seedAt(Date.now());
    await flush(5 * 60_000);
    expect([h.result.current.failed, h.result.current.rows!.length]).toEqual([false, 2]);
    answer = () => { throw new Error('down'); };
    await flush(5 * 60_000);
    expect([h.result.current.failed, h.result.current.rows![0].completed!.asOf]).toEqual([false, '2037-12-21']);
  });

  it('a device clock two hours wrong gives the same row', async () => {
    const rowWith = async (skew: number) => {
      vi.resetModules();
      vi.setSystemTime(NOW + skew);
      answer = () => seedAt(NOW);
      const m = await import('./useIndexHeader');
      const h = renderHook(() => m.useIndexHeader());
      await flush();
      push(frame(110, NOW - 1000));
      const out = h.result.current.rows![0];
      h.unmount();
      return out;
    };
    const right = await rowWith(0);
    expect(right.state).toBe('live');
    expect(await rowWith(2 * 3_600_000)).toEqual(right);
    expect(await rowWith(-2 * 3_600_000)).toEqual(right);
  });

  it('a new stored date moves the completed values; NEGATIVE: the clock alone does not', async () => {
    vi.setSystemTime(ms('2037-12-22', '15:59:00'));
    const h = renderHook(() => hook.useIndexHeader());
    await flush();
    push(frame(110, ms('2037-12-22', '15:58:59')));
    expect(h.result.current.rows![0].basis).toBe('now');
    await flush(60_000);
    expect(h.result.current.rows![0]).toMatchObject({ basis: '12-21', developing: null, note: 'Waiting for the stored 12-22 close' });
    await flush(9 * 3_600_000);
    expect(h.result.current.rows![0].basis).toBe('12-21');
    answer = () => seedAt(Date.now(), row('2037-12-22', 105));
    await flush(5 * 60_000);
    expect(h.result.current.rows![0]).toMatchObject({ basis: '12-22', note: "Today's EMAs start at the 9:30 ET open" });
    expect(h.result.current.rows![0].ema[0].text).toBe('105.00');
  });
});

describe('the stream opens (2026-12-29)', () => {
  const opened = async (n: number) => { act(() => { bus.open.forEach((h) => h(n)); }); await flush(); };

  it('with no seed held: one more seed GET, so a page loaded while the api restarts does not wait 5 minutes', async () => {
    answer = () => null;
    const h = renderHook(() => hook.useIndexHeader());
    await flush();
    expect(h.result.current).toEqual({ rows: null, failed: true });
    answer = () => seedAt(Date.now());
    await opened(1);
    expect(get).toHaveBeenCalledTimes(2);
    expect(h.result.current.rows).toHaveLength(2);
  });

  it('NEGATIVE: with a seed held, or while the first one is asked for, none; the last unmount stops listening', async () => {
    const h = renderHook(() => hook.useIndexHeader());
    await opened(1);
    for (let n = 2; n < 10; n += 1) await opened(n);
    expect(get).toHaveBeenCalledTimes(1);
    h.unmount();
    expect(bus.open).toHaveLength(0);
  });
});

describe('the link', () => {
  it('a drop shows within one clock step; a closed stream says offline; nothing re-subscribes', async () => {
    const h = renderHook(() => hook.useIndexHeader());
    await flush();
    push(frame(110, NOW - 1000));
    bus.ready = 0;
    await flush(30_000);
    expect(h.result.current.rows![0]).toMatchObject({ state: 'reconnecting', basis: 'at 09:59' });
    bus.ready = 2;
    await flush(30_000);
    expect(h.result.current.rows![0].state).toBe('offline');
    bus.ready = 1;
    await flush(30_000);
    expect(h.result.current.rows![0].state).toBe('live');
    expect([bus.subs, bus.registered.length, get.mock.calls.length]).toEqual([1, 1, 1]);
  });
  it('the source holds one subscription, one registration, one request', () => {
    const code = src.replace(/\/\*[\s\S]*?\*\//g, ' ').replace(/(^|[^:'"`])\/\/[^\n]*/g, '$1');
    for (const re of [/\bsubscribe\('quote\.update'/g, /\bregisterSymbolInterest\(/g, /\bfetch\(/g]) expect(code.match(re)).toHaveLength(1);
    expect(code).not.toMatch(/EventSource|useLiveQuote/);
  });
});
