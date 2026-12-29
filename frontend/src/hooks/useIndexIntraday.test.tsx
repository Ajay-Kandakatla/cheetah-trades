/* The one store of the 5-minute read (2026-12-29, spec §4.2). Synthetic answers; the clock is faked. */
import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import seedSrc from './useIndexHeader.ts?raw';
import src from './useIndexIntraday.ts?raw';

const ms = (t: string) => Date.parse(`2037-12-22T${t}-05:00`);
const TTL = 5 * 60_000;
const NOW = ms('10:36:00');
const DUE = ms('10:40:30');
const body = (server: number, next: number | null, bar = '10:35:00') => ({
  server_ms: server, frame: '5m', bar_sec: 300, settle_sec: 30, stale_print_sec: 180, retry_sec: 55, reason: null, next_ms: next,
  session: { date: '2037-12-22', open_ms: ms('09:30:00'), close_ms: ms('16:00:00'), next_open_ms: ms('09:30:00') + 86_400_000 },
  rows: Object.fromEntries(['SPY', 'QQQ'].map((s) => [s, { ok: true, reason: null, bar_ms: ms(bar), vwap: 505.3, closes: [505, 505.4], curves: [], bars: 271, ema_reason: null }])),
});
/** A server on its own clock: the next bar's label + 30 s. */
const nextDue = (now: number) => (Math.floor((now - 30_000) / TTL) + 1) * TTL + 30_000;

let hook: typeof import('./useIndexIntraday');
let get: ReturnType<typeof vi.fn>;
let answer: () => unknown;
let hidden = false;
const flush = (t = 0) => act(async () => { await vi.advanceTimersByTimeAsync(t); });
const mount = () => renderHook(() => hook.useIndexIntraday());
const show = async (h: boolean) => { hidden = h; act(() => { document.dispatchEvent(new Event('visibilitychange')); }); await flush(); };

beforeEach(async () => {
  vi.resetModules();
  vi.useFakeTimers();
  vi.setSystemTime(NOW);
  hidden = false;
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden });
  answer = () => body(Date.now(), nextDue(Date.now()));
  get = vi.fn(async () => { const b = answer(); return { ok: b !== null, json: async () => b }; });
  vi.stubGlobal('fetch', get);
  hook = await import('./useIndexIntraday');
});
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); delete (document as { hidden?: boolean }).hidden; });

describe('one store for the tab', () => {
  it('two mounts: one GET, one timer; the last unmount removes all', async () => {
    const a = mount();
    const b = mount();
    expect(a.result.current).toEqual({ read: null, failed: false, offsetMs: 0 });
    await flush();
    expect(get).toHaveBeenCalledTimes(1);
    expect(get.mock.calls[0][0]).toMatch(/\/market\/index-intraday$/);
    expect(get.mock.calls[0][1]).toEqual({ cache: 'no-store' });
    expect(b.result.current).toBe(a.result.current);
    expect(a.result.current.read!.rows.SPY.bar_ms).toBe(ms('10:35:00'));
    expect(vi.getTimerCount()).toBe(1);
    a.unmount();
    expect(vi.getTimerCount()).toBe(1);
    b.unmount();
    expect(vi.getTimerCount()).toBe(0);
    await flush(4 * TTL);
    expect(get).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE: 1,000 redraws, as trades cause, ask nothing', async () => {
    const h = mount();
    await flush();
    for (let i = 0; i < 1000; i += 1) h.rerender();
    await flush();
    expect(get).toHaveBeenCalledTimes(1);
  });

  it('10 remounts reuse the one read and its due time', async () => {
    let h = mount();
    await flush();
    for (let i = 0; i < 10; i += 1) {
      h.unmount();
      h = mount();
      expect(h.result.current.read).not.toBeNull();
      await flush(1000);
    }
    expect([get.mock.calls.length, vi.getTimerCount()]).toEqual([1, 1]);
    await flush(DUE - Date.now() - 1);
    expect(get).toHaveBeenCalledTimes(1);
    await flush(1);
    expect(get).toHaveBeenCalledTimes(2);
  });

  it('NEGATIVE: remounts while the ask runs start no second one, and its answer still arms one timer', async () => {
    let h = mount();
    for (let i = 0; i < 10; i += 1) { h.unmount(); h = mount(); }
    await flush();
    expect([get.mock.calls.length, vi.getTimerCount()]).toEqual([1, 1]);
    expect(h.result.current.read).not.toBeNull();
  });

  it('a remount after the due time asks at once', async () => {
    mount().unmount();
    await flush(TTL);
    mount();
    await flush();
    expect(get).toHaveBeenCalledTimes(2);
  });

  it('the source: one fetch, one listener, no stream, and the header\'s own TTL', () => {
    const ttl = (s: string) => s.match(/^const TTL = ([^;]+);/m)?.[1];
    expect(ttl(src)).toBe('5 * 60 * 1000');
    expect(ttl(src)).toBe(ttl(seedSrc));
    expect(src.match(/\bfetch\(/g)).toHaveLength(1);
    expect(src).not.toMatch(/eventBus|setInterval|EventSource|registerSymbolInterest/);
  });
});

describe('when it asks', () => {
  it('30 s after the next bar closes, then once per bar', async () => {
    mount();
    await flush(DUE - NOW - 1);
    expect(get).toHaveBeenCalledTimes(1);
    await flush(1);
    expect(get).toHaveBeenCalledTimes(2);
    await flush(TTL - 1);
    expect(get).toHaveBeenCalledTimes(2);
    await flush(1);
    expect(get).toHaveBeenCalledTimes(3);
    await flush(10 * TTL);
    expect(get).toHaveBeenCalledTimes(13);
  });

  it('a late bar: one more ask 55 s later, then the next bar\'s time', async () => {
    mount();
    await flush();
    let late = true;
    answer = () => { const n = Date.now(); const b = body(n, late ? n + 55_000 : nextDue(n), late ? '10:35:00' : '10:40:00'); late = false; return b; };
    await flush(DUE - NOW);
    expect(get).toHaveBeenCalledTimes(2);
    await flush(54_999);
    expect(get).toHaveBeenCalledTimes(2);
    await flush(1);
    expect(get).toHaveBeenCalledTimes(3);
    await flush(DUE + TTL - Date.now() - 1);
    expect(get).toHaveBeenCalledTimes(3);
    await flush(1);
    expect(get).toHaveBeenCalledTimes(4);
  });

  it.each([['past', () => Date.now() - 1000], ['now', () => Date.now()], ['unknown', () => null], ['far', () => Date.now() + 60 * 60_000]] as [string, () => number | null][])(
    'NEGATIVE: a served time that is %s waits the TTL, never a tight loop', async (_n, next) => {
      answer = () => body(Date.now(), next());
      mount();
      await flush(TTL - 1);
      expect(get).toHaveBeenCalledTimes(1);
      await flush(1);
      expect(get).toHaveBeenCalledTimes(2);
      await flush(12 * TTL);
      expect(get).toHaveBeenCalledTimes(14);
    });

  it.each([['an error', () => { throw new Error('down'); }], ['a bad status', () => null], ['another payload', () => ({ ok: true })]] as [string, () => unknown][])(
    'after %s the read is kept: the first failure asks after 55 s, later ones wait the TTL', async (_n, broken) => {
      const h = mount();
      await flush();
      const { read, offsetMs } = h.result.current;
      answer = broken;
      await flush(DUE - NOW);
      expect(get).toHaveBeenCalledTimes(2);
      expect(h.result.current).toEqual({ read, failed: true, offsetMs });
      await flush(54_999);
      expect(get).toHaveBeenCalledTimes(2);
      await flush(1);
      expect(get).toHaveBeenCalledTimes(3);
      await flush(TTL - 1);
      expect(get).toHaveBeenCalledTimes(3);
      answer = () => body(Date.now(), nextDue(Date.now()), '10:45:00');
      await flush(1);
      expect(get).toHaveBeenCalledTimes(4);
      expect(h.result.current.failed).toBe(false);
      expect(h.result.current.read!.rows.SPY.bar_ms).toBe(ms('10:45:00'));
    });

  it('NEGATIVE: with nothing held a failure waits the TTL', async () => {
    answer = () => null;
    const h = mount();
    await flush(TTL - 1);
    expect(get).toHaveBeenCalledTimes(1);
    expect(h.result.current).toEqual({ read: null, failed: true, offsetMs: 0 });
    await flush(1);
    expect(get).toHaveBeenCalledTimes(2);
  });

  it.each([2, -2])('a device clock %s hours wrong asks at the same moment and knows the offset', async (h2) => {
    const skew = h2 * 3_600_000;
    vi.setSystemTime(NOW + skew);
    answer = () => body(Date.now() - skew, nextDue(Date.now() - skew));
    const h = mount();
    await flush();
    expect(h.result.current.offsetMs).toBe(-skew);
    await flush(DUE - NOW - 1);
    expect(get).toHaveBeenCalledTimes(1);
    await flush(1);
    expect(get).toHaveBeenCalledTimes(2);
  });
});

describe('a tab that slept', () => {
  /** The device clock moves on, the timers do not: what a suspended tab wakes up to. */
  const sleep = (t: number) => vi.setSystemTime(Date.now() + t);

  it('overdue and shown: one GET at once, however often it is shown', async () => {
    mount();
    await flush();
    sleep(60 * 60_000);
    await show(false);
    expect(get).toHaveBeenCalledTimes(2);
    for (let i = 0; i < 10; i += 1) { await show(true); await show(false); }
    expect(get).toHaveBeenCalledTimes(2);
    expect(vi.getTimerCount()).toBe(1);
  });

  it('NEGATIVE: ten flips while the ask is in flight are one GET', async () => {
    mount();
    await flush();
    sleep(60 * 60_000);
    act(() => { for (let i = 0; i < 10; i += 1) document.dispatchEvent(new Event('visibilitychange')); });
    await flush();
    expect(get).toHaveBeenCalledTimes(2);
  });

  it('NEGATIVE: not due, or still hidden: nothing', async () => {
    mount();
    await flush();
    await show(true);
    await show(false);
    expect(get).toHaveBeenCalledTimes(1);
    sleep(60 * 60_000);
    await show(true);
    expect(get).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE: the listener goes with the last reader', async () => {
    const add = vi.spyOn(document, 'addEventListener');
    const off = vi.spyOn(document, 'removeEventListener');
    const n = (s: typeof add | typeof off) => s.mock.calls.filter(([t]) => t === 'visibilitychange').length;
    const a = mount();
    const b = mount();
    await flush();
    a.unmount();
    expect([n(add), n(off)]).toEqual([1, 0]);
    b.unmount();
    expect([n(add), n(off)]).toEqual([1, 1]);
    sleep(60 * 60_000);
    await show(false);
    expect(get).toHaveBeenCalledTimes(1);
    add.mockRestore();
    off.mockRestore();
  });
});
