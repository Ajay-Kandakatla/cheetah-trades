/* The one store of the intraday line (2026-12-29, spec rev 2 §4.1). Synthetic answers and events; the clock is faked. */
import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import seedSrc from './useIndexHeader.ts?raw';
import src from './useIndexIntraday.ts?raw';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const bus = vi.hoisted(() => ({ handlers: [] as Array<(e: unknown) => void>, open: [] as Array<(n: number) => void>, types: [] as string[], opens: 0 }));
vi.mock('../lib/eventBus', () => ({
  subscribe: (t: string, fn: (e: unknown) => void) => {
    bus.types.push(t);
    bus.handlers.push(fn);
    return () => { bus.handlers = bus.handlers.filter((h) => h !== fn); };
  },
  onBusOpen: (fn: (n: number) => void) => { bus.open.push(fn); return () => { bus.open = bus.open.filter((h) => h !== fn); }; },
}));

const ms = (t: string) => Date.parse(`2037-12-22T${t}-05:00`);
const TTL = 5 * 60_000;
const NOW = ms('10:36:00');
const row = (seq: number) => ({
  seq, vwap: { state: 'live', value: 505.3, as_of_ms: NOW - 500, minutes: 67, unconfirmed: 0, since_ms: null, next_read_ms: null, read_failed: false, silent_since_ms: null },
  m1: null, m5: { ok: true, reason: null, bar_ms: ms('10:35:00'), due_ms: null, vwap: 505.3, closes: [505, 505.4], curves: [], bars: 271, ema_reason: null },
  check: { minutes: 0, max_vwap_diff: null, lost: 0 },
});
const body = (server: number, seq = 1, symbols = ['SPY', 'QQQ'], over: Any = {}) => ({
  server_ms: server, boot: 7, frame: '5m', bar_sec: 300, settle_sec: 30, stale_print_sec: 180, reason: null,
  session: { date: '2037-12-22', open_ms: ms('09:30:00'), close_ms: ms('16:00:00'), next_open_ms: ms('09:30:00') + 86_400_000 },
  rows: Object.fromEntries(symbols.map((s) => [s, row(seq)])), ...over,
});

let hook: typeof import('./useIndexIntraday');
let get: ReturnType<typeof vi.fn>;
let answer: () => unknown;
let hidden = false;
const flush = (t = 0) => act(async () => { await vi.advanceTimersByTimeAsync(t); });
const mount = () => renderHook(() => hook.useIndexIntraday());
const push = (payload: unknown) => act(() => { bus.handlers.forEach((h) => h({ type: 'index.intraday', ts: 1, payload })); });
const opened = async () => { bus.opens += 1; act(() => { bus.open.forEach((h) => h(bus.opens)); }); await flush(); };
const show = async (h: boolean) => { hidden = h; act(() => { document.dispatchEvent(new Event('visibilitychange')); }); await flush(); };
/** The device clock moves on, the timers do not: what a suspended tab wakes up to. */
const sleep = (t: number) => vi.setSystemTime(Date.now() + t);

beforeEach(async () => {
  vi.resetModules();
  vi.useFakeTimers();
  vi.setSystemTime(NOW);
  hidden = false;
  Object.assign(bus, { handlers: [], open: [], types: [], opens: 0 });
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden });
  answer = () => body(Date.now());
  get = vi.fn(async () => { const b = answer(); return { ok: b !== null, json: async () => b }; });
  vi.stubGlobal('fetch', get);
  hook = await import('./useIndexIntraday');
});
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); delete (document as { hidden?: boolean }).hidden; });

describe('one store for the tab', () => {
  it('two mounts: one GET, one subscription, no timer; the last unmount removes all', async () => {
    const a = mount();
    const b = mount();
    expect(a.result.current).toEqual({ read: null, failed: false, offsetMs: 0, checking: true });
    await flush();
    expect(get).toHaveBeenCalledTimes(1);
    expect(get.mock.calls[0][0]).toMatch(/\/market\/index-intraday$/);
    expect(get.mock.calls[0][1]).toEqual({ cache: 'no-store', signal: expect.any(AbortSignal) });
    expect(b.result.current).toBe(a.result.current);
    expect([a.result.current.checking, a.result.current.read!.rows.SPY.m5.bar_ms]).toEqual([false, ms('10:35:00')]);
    expect([bus.types, bus.handlers.length, bus.open.length, vi.getTimerCount()]).toEqual([['index.intraday'], 1, 1, 0]);
    a.unmount();
    expect([bus.handlers.length, bus.open.length]).toEqual([1, 1]);
    b.unmount();
    expect([bus.handlers.length, bus.open.length, vi.getTimerCount()]).toEqual([0, 0, 0]);
    sleep(60 * 60_000);
    await show(false);
    await flush(4 * TTL);
    expect(get).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE: no loop: an hour with the page open is one GET', async () => {
    mount();
    await flush(60 * 60_000);
    expect(get).toHaveBeenCalledTimes(1);
  });

  it('10 remounts reuse the held read; a remount after 30 quiet seconds asks once', async () => {
    let h = mount();
    await flush();
    for (let i = 0; i < 10; i += 1) {
      h.unmount();
      h = mount();
      expect(h.result.current.read).not.toBeNull();
      await flush(1000);
    }
    expect(get).toHaveBeenCalledTimes(1);
    h.unmount();
    await flush(30_000);
    mount();
    await flush();
    expect(get).toHaveBeenCalledTimes(2);
  });

  it('NEGATIVE: remounts while the ask runs start no second one', async () => {
    let h = mount();
    for (let i = 0; i < 10; i += 1) { h.unmount(); h = mount(); }
    await flush();
    expect(get).toHaveBeenCalledTimes(1);
    expect(h.result.current.read).not.toBeNull();
  });

  it('the source: one fetch, one subscription, no loop, and the header\'s own TTL', () => {
    const code = src.replace(/\/\*[\s\S]*?\*\//g, ' ');
    const ttl = (s: string) => s.match(/^const TTL = ([^;]+);/m)?.[1];
    expect(ttl(src)).toBe('5 * 60 * 1000');
    expect(ttl(src)).toBe(ttl(seedSrc));
    for (const re of [/\bfetch\(/g, /\bsubscribe\('index\.intraday'/g, /\bsubscribe\(/g, /\bonBusOpen\(/g]) expect(code.match(re), String(re)).toHaveLength(1);
    expect(code.match(/\bsetTimeout\([^;]*/g)).toEqual([expect.stringContaining('ask()'), expect.stringContaining('ctl.abort()')]);   // the one retry, the one limit
    expect(code).not.toMatch(/setInterval|EventSource|registerSymbolInterest/);
  });
});

describe('the events', () => {
  it('a frame moves its symbol without a request; NEGATIVE: repeats, older ones and junk notify nobody', async () => {
    let renders = 0;
    const h = renderHook(() => { renders += 1; return hook.useIndexIntraday(); });
    await flush();
    push(body(NOW + 1, 2, ['SPY']));
    const held = h.result.current;
    expect([held.read!.rows.SPY.seq, held.read!.rows.QQQ.seq]).toEqual([2, 1]);
    const seen = renders;
    for (let i = 0; i < 1000; i += 1) push(body(NOW + 1, 2, ['SPY']));
    push(body(NOW, 1, ['SPY']));
    for (const junk of [null, undefined, 'x', {}, { ...body(NOW, 9), frame: '1m' }, body(NOW, 9, ['SPY'], { session: 'x' }), { ...body(NOW, 9), rows: { SPY: {} } }]) push(junk);
    expect(renders).toBe(seen);
    expect(h.result.current).toBe(held);
    expect(get).toHaveBeenCalledTimes(1);
  });

  it('a frame before the first answer is held, and the answer does not undo a newer one', async () => {
    let give: (v: unknown) => void = () => {};
    get.mockImplementationOnce(() => new Promise((ok) => { give = ok; }));
    const h = mount();
    push(body(NOW + 5, 3, ['SPY']));
    expect([h.result.current.checking, h.result.current.read!.rows.SPY.seq]).toEqual([true, 3]);
    give({ ok: true, json: async () => body(NOW, 2) });
    await flush();
    expect([h.result.current.read!.rows.SPY.seq, h.result.current.read!.rows.QQQ.seq]).toEqual([3, 2]);
  });
});

describe('when it asks again', () => {
  it('each stream open after the first is one GET; NEGATIVE: the first is none', async () => {
    mount();
    await flush();                                                // answered: only the rule itself can hold back a second ask
    await opened();
    expect(get).toHaveBeenCalledTimes(1);
    await opened();
    expect(get).toHaveBeenCalledTimes(2);
    await opened();
    expect(get).toHaveBeenCalledTimes(3);
  });

  it('the first open asks too while nothing is held: a page loaded while the api restarts; NEGATIVE: once, not after the answer', async () => {
    answer = () => null;
    const h = mount();
    await flush();
    expect([h.result.current.failed, h.result.current.read]).toEqual([true, null]);
    answer = () => body(Date.now());
    await opened();
    expect(get).toHaveBeenCalledTimes(2);
    expect([h.result.current.failed, h.result.current.read!.rows.SPY.seq, vi.getTimerCount()]).toEqual([false, 1, 0]);
    await flush(2 * TTL);
    expect(get).toHaveBeenCalledTimes(2);
  });

  it('NEGATIVE: the first open while the first ask runs is no second one', async () => {
    mount();
    await opened();
    expect(get).toHaveBeenCalledTimes(1);
  });

  /** A server that never answers: only the abort ends the request. */
  const hang = (_url: string, { signal }: RequestInit) => new Promise((_ok, no) => { signal!.addEventListener('abort', () => no(new Error('aborted'))); });

  it('a GET without an answer is given up after 30 s, not before: `checking` ends, the read stays, the next open asks again', async () => {
    const h = mount();
    await flush();
    const { read, offsetMs } = h.result.current;
    await opened();
    get.mockImplementationOnce(hang as Any);
    await opened();
    expect(get).toHaveBeenCalledTimes(2);
    await flush(29_999);
    expect(h.result.current.checking).toBe(true);
    await flush(1);
    expect(h.result.current).toEqual({ read, failed: true, offsetMs, checking: false });
    expect(vi.getTimerCount()).toBe(0);
    answer = () => body(Date.now(), 9);
    await opened();
    expect(get).toHaveBeenCalledTimes(3);
    expect([h.result.current.failed, h.result.current.read!.rows.SPY.seq]).toEqual([false, 9]);
  });

  it('a first GET without an answer: given up after 30 s, asked again after the TTL', async () => {
    get.mockImplementationOnce(hang as Any);
    const h = mount();
    await flush(30_000);
    expect(h.result.current).toEqual({ read: null, failed: true, offsetMs: 0, checking: false });
    await flush(TTL - 1);
    expect(get).toHaveBeenCalledTimes(1);
    await flush(1);
    expect(get).toHaveBeenCalledTimes(2);
    expect(h.result.current.read).not.toBeNull();
  });

  it('NEGATIVE: an answer after 29 s is taken, and nothing aborts it later', async () => {
    get.mockImplementationOnce(() => new Promise((ok) => { setTimeout(() => ok({ ok: true, json: async () => body(Date.now(), 4) }), 29_000); }));
    const h = mount();
    await flush(29_000);
    expect([h.result.current.checking, h.result.current.read!.rows.SPY.seq, vi.getTimerCount()]).toEqual([false, 4, 0]);
    expect((get.mock.calls[0][1] as RequestInit).signal!.aborted).toBe(false);
  });

  it('NEGATIVE: never two at once, however many opens and wakes; `checking` is on while it runs', async () => {
    const h = mount();
    await flush();
    let give: (v: unknown) => void = () => {};
    get.mockImplementationOnce(() => new Promise((ok) => { give = ok; }));
    sleep(60_000);
    for (let i = 0; i < 10; i += 1) { await opened(); await show(false); }
    expect(get).toHaveBeenCalledTimes(2);
    expect(h.result.current.checking).toBe(true);
    give({ ok: true, json: async () => body(Date.now(), 5) });
    await flush();
    expect([h.result.current.checking, h.result.current.read!.rows.SPY.seq]).toEqual([false, 5]);
  });

  it('shown after 30 quiet seconds: one GET, however often it is shown; NEGATIVE: not sooner, not while hidden', async () => {
    mount();
    await flush();
    sleep(29_999);
    await show(false);
    expect(get).toHaveBeenCalledTimes(1);
    sleep(1);
    await show(true);
    expect(get).toHaveBeenCalledTimes(1);
    for (let i = 0; i < 10; i += 1) { await show(false); await show(true); }
    expect(get).toHaveBeenCalledTimes(2);
  });

  it('NEGATIVE: frames keep it from being quiet', async () => {
    mount();
    await flush();
    for (let i = 0; i < 10; i += 1) { sleep(20_000); push(body(Date.now(), 2 + i)); await show(false); }
    expect(get).toHaveBeenCalledTimes(1);
  });

  it.each([['an error', () => { throw new Error('down'); }], ['a bad status', () => null], ['another payload', () => ({ ok: true })]] as [string, () => unknown][])(
    '%s with nothing held: one more GET after the TTL, not before', async (_n, broken) => {
      answer = broken;
      const h = mount();
      await flush(TTL - 1);
      expect(get).toHaveBeenCalledTimes(1);
      expect(h.result.current).toEqual({ read: null, failed: true, offsetMs: 0, checking: false });
      answer = () => body(Date.now());
      await flush(1);
      expect(get).toHaveBeenCalledTimes(2);
      expect([h.result.current.failed, h.result.current.read!.rows.SPY.seq]).toEqual([false, 1]);
      expect(vi.getTimerCount()).toBe(0);
    });

  it('NEGATIVE: a failure with a read held keeps it and starts no timer', async () => {
    const h = mount();
    await flush();
    const { read, offsetMs } = h.result.current;
    answer = () => null;
    await opened();
    await opened();
    expect(h.result.current).toEqual({ read, failed: true, offsetMs, checking: false });
    expect(vi.getTimerCount()).toBe(0);
  });

  it('the wait after a failure outlives a remount', async () => {
    answer = () => null;
    const h = mount();
    await flush(60_000);
    h.unmount();
    mount();
    await flush(TTL - 60_000 - 1);
    expect(get).toHaveBeenCalledTimes(1);
    await flush(1);
    expect(get).toHaveBeenCalledTimes(2);
  });

  it.each([2, -2])('a device clock %s hours wrong: the offset is known, and frames leave it alone', async (h2) => {
    const skew = h2 * 3_600_000;
    vi.setSystemTime(NOW + skew);
    answer = () => body(Date.now() - skew);
    const h = mount();
    await flush();
    expect(h.result.current.offsetMs).toBe(-skew);
    push(body(NOW + 1, 2));
    expect(h.result.current.offsetMs).toBe(-skew);
  });
});
