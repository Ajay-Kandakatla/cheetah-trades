/* The reader behind the current price of a Luk tier row (2026-12-30). The bus is faked and so is the clock; prices are synthetic. */
import { act, renderHook } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { parseTierBoxes, type LtbRow } from '../lib/lukTierBoxes';
import fixture from '../components/__fixtures__/luk_tier_now_2026_12_30.json';
import headerSrc from './useIndexHeader.ts?raw';
import src from './useLukTierNow.ts?raw';

const bus = vi.hoisted(() => ({ handlers: [] as Array<(e: unknown) => void>, subs: 0, registered: 0, ready: 1 as number | null, open: [] as Array<(n: number) => void>, opens: 1 }));
vi.mock('../lib/eventBus', () => ({
  subscribe: (_t: string, fn: (e: unknown) => void) => {
    bus.subs += 1;
    bus.handlers.push(fn);
    return () => { bus.handlers = bus.handlers.filter((h) => h !== fn); };
  },
  registerSymbolInterest: () => { bus.registered += 1; },
  busReadyState: () => bus.ready,
  onBusOpen: (fn: (n: number) => void) => { bus.open.push(fn); return () => { bus.open = bus.open.filter((h) => h !== fn); }; },
}));
import { LukTierNowContext, useLukTierNow, type NowStamped } from './useLukTierNow';

const DAY = '2026-12-30';
const ms = (t: string, d = DAY) => Date.parse(`${d}T${t}-05:00`);
const T0 = ms('10:00:00');
const ROWS = (parseTierBoxes(fixture)?.boxes ?? []).flatMap((b) => b.sectors.flatMap((s) => s.names)).filter((r) => ['LIVE', 'FIVE'].includes(r.symbol)) as LtbRow[];
type Body = Record<string, unknown>;
const nameOf = (stored: { price: number; at_ms: number } | null, read: number, why: string | null = null) => ({
  stored, stored_why: why, read_ms: read, cached: null, vwap: null, vwap_why: why ?? 'no_volume', plan: null, split_today: false });
const served = (server: number, names: Body = {}, more: Body = {}): Body => ({
  ...fixture.now, server_ms: server, names: { LIVE: nameOf(null, server, 'no_bar'), FIVE: nameOf({ price: 51, at_ms: ms('09:55:00') }, server), ...names }, ...more });
const stamp = (raw: unknown, at = Date.now()): NowStamped => ({ raw, at });

let seen: 'visible' | 'hidden';
let get: ReturnType<typeof vi.fn>;
let answer: () => unknown;
const flush = (t = 0) => act(async () => { await vi.advanceTimersByTimeAsync(t); });
const goto = (at: number) => flush(at - Date.now());
const push = (price: number, at = Date.now(), symbol = 'LIVE') =>
  act(() => { bus.handlers.forEach((h) => h({ type: 'quote.update', ts: 1, payload: { symbol, price, ts: at / 1000, source: 'massive_ws' } })); });
const cut = () => { bus.ready = 0; };
const reopen = () => act(() => { bus.ready = 1; bus.opens += 1; bus.open.forEach((h) => h(bus.opens)); });
const show = (v: 'visible' | 'hidden') => act(() => { seen = v; document.dispatchEvent(new Event('visibilitychange')); });
const mount = (own: NowStamped | null = stamp(served(T0)), rows: readonly LtbRow[] = ROWS) =>
  renderHook((p: { own: NowStamped | null; rows: readonly LtbRow[] }) => useLukTierNow(p.own, p.rows), { initialProps: { own, rows } });
type Hook = ReturnType<typeof mount>;
const live = (h: Hook) => h.result.current.views.get('LIVE');

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(T0);
  Object.assign(bus, { handlers: [], subs: 0, registered: 0, ready: 1, open: [], opens: 1 });
  seen = 'visible';
  vi.spyOn(document, 'visibilityState', 'get').mockImplementation(() => seen);
  answer = () => ({ state: 'ok', now: served(Date.now()) });
  get = vi.fn(async () => { const body = answer(); return { ok: body !== null, json: async () => body }; });
  vi.stubGlobal('fetch', get);
});
afterEach(() => {
  expect(bus.registered).toBe(0);                               // never, in any test
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('attaching', () => {
  it('no block: no listener, no timer, nothing drawn; NEGATIVE: junk is no block', () => {
    for (const own of [null, stamp(null), stamp({ state: 'off' }), stamp({ ...served(T0), stream_sec: 0 })]) {
      const h = mount(own);
      expect(h.result.current).toMatchObject({ block: null, counts: null });
      expect([h.result.current.views.size, bus.subs, bus.open.length, vi.getTimerCount()]).toEqual([0, 0, 0, 0]);
      h.unmount();
    }
    expect(get).not.toHaveBeenCalled();
  });

  it('NEGATIVE: with no stream on the page it subscribes to nothing; it joins on the clock tick once one is open', async () => {
    bus.ready = null;
    const h = mount();
    await flush(90_000);
    expect([bus.subs, bus.open.length]).toEqual([0, 0]);
    expect(h.result.current.views.get('FIVE')?.state).toBe('dated');
    bus.ready = 1;
    await flush(30_000);
    expect([bus.subs, bus.open.length]).toEqual([1, 1]);
    await flush(120_000);
    expect(bus.subs).toBe(1);
  });

  it('unmount leaves no listener and no timer, also with a repaint pending and an ask in flight', async () => {
    const gone = { doc: vi.spyOn(document, 'removeEventListener'), win: vi.spyOn(window, 'removeEventListener') };
    const h = mount();
    await goto(ms('10:06:00'));
    let land: (v: unknown) => void = () => undefined;
    get.mockImplementation(() => new Promise((r) => { land = r; }));
    reopen();
    expect(get).toHaveBeenCalledTimes(1);
    push(10);
    push(11);
    expect(vi.getTimerCount()).toBe(2);
    h.unmount();
    expect([bus.handlers.length, bus.open.length, vi.getTimerCount()]).toEqual([0, 0, 0]);
    expect(gone.doc.mock.calls.filter(([t]) => t === 'visibilitychange')).toHaveLength(1);
    expect(gone.win.mock.calls.filter(([t]) => t === 'pageshow')).toHaveLength(1);
    land({ ok: true, json: async () => ({ now: served(Date.now()) }) });
    await flush(600_000);
    expect(vi.getTimerCount()).toBe(0);
  });

  it('source: the clock is the header\'s, one request, no stream or registration of its own', () => {
    const clock = (s: string) => s.match(/^const CLOCK_MS = ([^;]+);/m)?.[1];
    expect(clock(src)).toBe(clock(headerSrc));
    expect(src.match(/fetch\(/g)).toHaveLength(1);
    expect(src).toContain('?part=now`');
    expect(src).not.toMatch(/registerSymbolInterest|EventSource|method:/);
  });
});

describe('frames', () => {
  it('a price change shows within a second; a flood is one repaint; an unchanged view keeps its object', async () => {
    let renders = 0;
    const own = stamp(served(T0));
    const h = renderHook(() => { renders += 1; return useLukTierNow(own, ROWS); });
    const five = h.result.current.views.get('FIVE');
    const base = renders;
    push(10);
    await flush(1000);
    expect(renders).toBe(base);                                                          // a baseline says nothing
    for (let i = 0; i < 200; i += 1) push(11 + i / 100);
    push(99, Date.now(), 'NVDA');
    expect(renders).toBe(base);
    await flush(1000);
    expect(renders).toBe(base + 1);
    expect(h.result.current.views.get('LIVE')?.price_text).toBe('Now $12.99 at 10:00 ET · live stream');
    expect(h.result.current.views.get('FIVE')).toBe(five);
    expect(h.result.current.views.has('NVDA')).toBe(false);
    expect(h.result.current.counts).toBe('Current prices: 1 live now · 1 dated');
  });

  it('NEGATIVE flat price: re-published for 10 minutes it is "no price change", and stale once the frames stop', async () => {
    const h = mount();
    push(10);
    await flush(15_000);
    push(11);
    for (let i = 0; i < 40; i += 1) { await flush(15_000); push(11); }
    await flush(1000);
    expect(live(h)).toMatchObject({ state: 'unchanged', price_text: 'No price change seen since 10:00 ET: $11.00 · live stream' });
    await flush(240_000);
    expect(live(h)?.state).toBe('stale');
    expect(get).not.toHaveBeenCalled();
  });

  it('NEGATIVE disconnect: stale at the next repaint; the stored close keeps its own age', async () => {
    const h = mount();
    push(10);
    await flush(5000);
    push(11);
    await flush(1000);
    expect(live(h)?.state).toBe('fresh');
    cut();
    await flush(30_000);
    expect(live(h)?.price_text).toBe('Stale, live stream disconnected · last live price at 10:00 ET: $11.00');
    expect(h.result.current.views.get('FIVE')?.state).toBe('dated');
    bus.ready = 2;
    await flush(30_000);
    expect(live(h)?.state).toBe('stale');
  });

  it('NEGATIVE 90-second reconnect: stale on the re-open itself and through the same price again; the next change is live', async () => {
    const h = mount();
    push(10, T0 - 1000);
    push(11, T0);
    await flush(1000);
    expect(live(h)?.state).toBe('fresh');
    await goto(T0 + 10_000);
    cut();
    await goto(T0 + 90_000);
    reopen();
    const old = 'Stale, from before the stream reconnected · last live price at 09:59 ET: $11.00';
    expect(live(h)?.price_text).toBe(old);
    push(11);
    await flush(2000);
    expect(live(h)?.price_text).toBe(old);
    push(12);
    await flush(2000);
    expect(live(h)?.price_text).toBe('Now $12.00 at 10:01 ET · live stream');
  });

  it('NEGATIVE: a different FIRST price after the reconnect is only a baseline; the change after it is live', async () => {
    const h = mount();
    push(10, T0 - 1000);
    push(11, T0);
    await goto(T0 + 10_000);
    cut();
    await goto(T0 + 90_000);
    reopen();
    push(12);
    await flush(1000);
    expect(live(h)?.price_text).toMatch(/^Stale, from before the stream reconnected .*\$11\.00$/);
    await flush(4000);
    push(12.5);
    await flush(1000);
    expect(live(h)?.price_text).toBe('Now $12.50 at 10:01 ET · live stream');
  });

  it('NEGATIVE delayed resume: a 40-minute sleep is stale at once, before any network, and an old price stays old', async () => {
    const h = mount();
    push(10);
    push(11, T0 + 1000);
    await flush(1000);
    expect(live(h)?.state).toBe('fresh');
    get.mockImplementation(() => new Promise(() => undefined));
    act(() => { seen = 'hidden'; document.dispatchEvent(new Event('visibilitychange')); });
    vi.setSystemTime(ms('10:40:00'));
    show('visible');
    expect(live(h)).toMatchObject({ state: 'stale', price_text: 'Stale, 40 min old · last live price at 10:00 ET: $11.00' });
    expect(h.result.current.views.get('FIVE')?.state).toBe('stale');
    cut();
    reopen();
    push(11);
    await flush(1000);
    expect(live(h)?.price_text).toMatch(/^Stale, from before the stream reconnected/);
    push(13);
    await flush(1000);
    expect(live(h)?.price_text).toBe('Now $13.00 at 10:40 ET · live stream');
  });

  it('pageshow repaints too', () => {
    const h = mount();
    vi.setSystemTime(ms('10:40:00'));
    act(() => { window.dispatchEvent(new Event('pageshow')); });
    expect(h.result.current.views.get('FIVE')?.state).toBe('stale');
  });
});

describe('answers and the clock', () => {
  it('NEGATIVE remount: a 4-minute-old block is 4 minutes old, on a device clock that is an hour wrong', async () => {
    const wrong = 3_600_000;
    vi.setSystemTime(T0 + wrong);
    const cached = { ...nameOf(null, T0), cached: { price: 20, at_ms: T0 } };
    const board = stamp(served(T0, { LIVE: cached }));
    const wrapper = ({ children }: { children: ReactNode }) => <LukTierNowContext.Provider value={board}>{children}</LukTierNowContext.Provider>;
    const a = renderHook(() => useLukTierNow(null, ROWS), { wrapper });
    expect(a.result.current.views.get('LIVE')?.state).toBe('dated');
    a.unmount();
    await flush(240_000);
    const b = renderHook(() => useLukTierNow(null, ROWS), { wrapper });
    expect(b.result.current.views.get('LIVE')?.price_text).toBe('Stale, 4 min old · last cached trade at 10:00 ET: $20.00');
  });

  it('NEGATIVE delayed resume with the ask in flight: served 10:00, landed 10:40 is dropped; at 11:15 the row does not say Now', async () => {
    vi.setSystemTime(ms('09:54:00'));
    const h = mount(stamp(served(ms('09:54:00'), { FIVE: nameOf({ price: 50, at_ms: ms('09:50:00') }, ms('09:54:00')) })));
    await goto(ms('10:00:00'));
    let land: (v: unknown) => void = () => undefined;
    get.mockImplementationOnce(() => new Promise((r) => { land = r; }));
    reopen();
    expect(get).toHaveBeenCalledTimes(1);
    const late = served(ms('10:00:00'));                                                 // FIVE $51 of 09:55
    get.mockImplementation(async () => ({ ok: false, json: async () => ({}) }));         // the owed ask fails: nothing may heal it
    vi.setSystemTime(ms('10:40:00'));
    land({ ok: true, json: async () => ({ now: late }) });
    await flush();
    expect(h.result.current.block?.server_ms).toBe(ms('09:54:00'));
    push(10);
    push(11);
    await flush(1000);
    expect(live(h)?.price_text).toBe('Now $11.00 at 10:40 ET · live stream');
    expect(h.result.current.views.get('FIVE')).toMatchObject({ state: 'stale' });
    await goto(ms('11:15:00'));
    expect(live(h)).toMatchObject({ state: 'stale', price_text: 'Stale, 35 min old · last live price at 10:40 ET: $11.00' });
    expect(get).toHaveBeenCalledTimes(2);                                                // the one it owed, and no more
  });

  it('a mount answer held up by a sleep is dropped, and the one ask it owes brings the rows', async () => {
    const h = mount(null);
    const late = served(T0);
    vi.setSystemTime(ms('10:40:00'));
    answer = () => ({ now: served(Date.now(), { FIVE: nameOf({ price: 53, at_ms: ms('10:35:00') }, Date.now()) }) });
    h.rerender({ own: stamp(late), rows: ROWS });
    expect(h.result.current.block).toBeNull();
    await flush();
    expect(h.result.current.views.get('FIVE')?.price_text).toBe('5-minute close at 10:35 ET: $53.00');
    await goto(ms('11:15:00'));
    expect(get).toHaveBeenCalledTimes(1);
  });

  it('on its way for exactly stream_sec is taken; 1 ms more is dropped, and the ask waits for reask_sec', async () => {
    for (const [over, asks] of [[0, 0], [1, 1]]) {
      vi.setSystemTime(T0);
      get.mockClear();
      const h = mount(null);
      vi.setSystemTime(T0 + 180_000 + over);
      h.rerender({ own: stamp(served(T0)), rows: ROWS });
      expect(h.result.current.block === null).toBe(over === 1);
      await goto(T0 + 299_000);
      expect(get).not.toHaveBeenCalled();
      await goto(T0 + 360_000);
      expect(get).toHaveBeenCalledTimes(asks);
      h.unmount();
    }
  });

  it('NEGATIVE: a late board answer replaces nothing and asks nothing; the board has its own reads', async () => {
    let board: NowStamped = stamp(served(T0));
    const wrapper = ({ children }: { children: ReactNode }) => <LukTierNowContext.Provider value={board}>{children}</LukTierNowContext.Provider>;
    const h = renderHook(() => useLukTierNow(null, ROWS), { wrapper });
    vi.setSystemTime(ms('10:40:00'));
    board = { raw: served(T0 + 60_000), at: Date.now(), asked: T0 + 60_000 };
    h.rerender();
    await flush(600_000);
    expect(h.result.current.block?.server_ms).toBe(T0);
    expect(h.result.current.views.get('FIVE')?.state).toBe('stale');
    expect(get).not.toHaveBeenCalled();
  });

  it('a new board answer updates the rows and never asks; an unavailable one replaces nothing', async () => {
    let board = stamp(served(T0));
    const wrapper = ({ children }: { children: ReactNode }) => <LukTierNowContext.Provider value={board}>{children}</LukTierNowContext.Provider>;
    const h = renderHook(() => useLukTierNow(null, ROWS), { wrapper });
    await flush(360_000);
    board = stamp(served(Date.now(), { FIVE: nameOf({ price: 52, at_ms: ms('10:05:00') }, Date.now()) }));
    h.rerender();
    expect(h.result.current.views.get('FIVE')?.price_text).toBe('5-minute close at 10:05 ET: $52.00');
    board = stamp({ ...served(Date.now()), state: 'unavailable', names: {} });
    h.rerender();
    expect(h.result.current.views.get('FIVE')?.price_text).toBe('5-minute close at 10:05 ET: $52.00');
    board = stamp(null);
    h.rerender();
    reopen();
    show('hidden');
    show('visible');
    await goto(ms('04:10:00', '2026-12-31'));
    expect(h.result.current.block).not.toBeNull();
    expect(get).not.toHaveBeenCalled();
  });

  it('a name that is not in the block says so', () => {
    const h = mount(stamp(served(T0)), [...ROWS, { ...ROWS[0], symbol: 'GONE' }]);
    expect(h.result.current.views.get('GONE')?.price_text).toBe('Current price unavailable: not on the newest saved Luk list');
  });
});

describe('the one owed ask', () => {
  it('mounted 10:00, cut 10:01, back 10:04: nothing at 10:04, one at the first tick from 10:05, none after', async () => {
    const h = mount();
    await goto(ms('10:01:00'));
    cut();
    await goto(ms('10:04:00'));
    reopen();
    await goto(ms('10:04:59'));
    expect(get).not.toHaveBeenCalled();
    await goto(ms('10:05:30'));
    expect(get).toHaveBeenCalledTimes(1);
    expect(get.mock.calls[0][0]).toMatch(/\/chart-maps\/luk\/tier-boxes\?part=now$/);
    expect(get.mock.calls[0][1]).toEqual({ credentials: 'include', cache: 'no-store' });
    expect(h.result.current.block?.server_ms).toBeGreaterThanOrEqual(ms('10:05:00'));
    await goto(ms('11:00:00'));
    expect(get).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE: a failed ask (error answer or no network) is not asked again', async () => {
    for (const fail of [async () => ({ ok: false, json: async () => ({}) }), async () => { throw new Error('down'); }]) {
      vi.setSystemTime(T0);
      get.mockReset();
      get.mockImplementation(fail);
      const h = mount(stamp(served(T0)));
      await flush(360_000);
      reopen();
      await flush(1_800_000);
      expect(get).toHaveBeenCalledTimes(1);
      expect(h.result.current.views.get('FIVE')?.state).toBe('stale');
      h.unmount();
    }
  });

  it('a return to a visible tab after the wait asks at once; the next return inside the wait is owed, not dropped', async () => {
    mount();
    await flush(360_000);
    show('hidden');
    show('visible');
    expect(get).toHaveBeenCalledTimes(1);
    await flush(60_000);
    show('hidden');
    show('visible');
    expect(get).toHaveBeenCalledTimes(1);
    await flush(300_000);
    expect(get).toHaveBeenCalledTimes(2);
  });

  it('new session: none until next_session_ms, then one; the same session answered again is not repeated; new-day frames then show', async () => {
    const h = mount();
    push(10);
    answer = () => ({ state: 'ok', now: served(Date.now()) });
    await goto(ms('03:59:59', '2026-12-31'));
    expect(get).not.toHaveBeenCalled();
    expect(h.result.current.views.get('FIVE')?.price_text).toMatch(/^Session over · 5-minute close at 12-30 09:55 ET/);
    await flush(31_000);
    expect(get).toHaveBeenCalledTimes(1);
    await goto(ms('05:00:00', '2026-12-31'));
    expect(get).toHaveBeenCalledTimes(1);
    const d = '2026-12-31';
    const next = { session: d, open_ms: ms('09:30:00', d), first_bar_ms: ms('09:35:30', d), close_ms: ms('16:00:00', d), next_session_ms: ms('04:00:00', '2027-01-04') };
    push(20);
    push(21, Date.now() + 1000);
    await flush(1000);
    expect(live(h)?.ext_text).toBeNull();
    answer = () => ({ state: 'ok', now: served(Date.now(), { LIVE: nameOf(null, Date.now(), 'read_early'), FIVE: nameOf(null, Date.now(), 'read_early') }, next) });
    show('hidden');
    show('visible');
    await flush();
    expect(get).toHaveBeenCalledTimes(2);
    expect(h.result.current.block?.session).toBe(d);
    expect(live(h)).toMatchObject({ state: 'not_yet', ext_text: 'Pre-market 12-31: $21.00 at 05:00 ET · live stream' });
  });

  it('NEGATIVE: 10 re-opens in a minute = one ask; 30 idle minutes = none', async () => {
    mount();
    await flush(1_800_000);
    expect(get).not.toHaveBeenCalled();
    for (let i = 0; i < 10; i += 1) { reopen(); await flush(6000); }
    expect(get).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE: the first open of the page\'s stream is not a re-open', async () => {
    bus.ready = 0;
    bus.opens = 0;
    mount();
    await flush(360_000);
    reopen();
    await flush(600_000);
    expect(get).not.toHaveBeenCalled();
  });

  it('NEGATIVE: never while hidden; it stays owed and is asked once on the return', async () => {
    mount();
    show('hidden');
    await flush(360_000);
    reopen();
    await flush(600_000);
    expect(get).not.toHaveBeenCalled();
    show('visible');
    expect(get).toHaveBeenCalledTimes(1);
    await flush(600_000);
    expect(get).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE: one in flight at most', async () => {
    get.mockImplementation(() => new Promise(() => undefined));
    mount();
    await flush(360_000);
    reopen();
    await flush(360_000);
    reopen();
    await flush(360_000);
    expect(get).toHaveBeenCalledTimes(1);
  });
});
