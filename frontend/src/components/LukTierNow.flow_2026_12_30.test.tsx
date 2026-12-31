/* 🥇 Luk tier boxes end to end (2026-12-30): the served fixture through the REAL reader (useLukTierNow), the REAL rules
 * (lib/lukTierNow) and the REAL boxes. Only the bus, the network and the clock are faked. Ajay via Dot: "test stale/disconnect/
 * delayed resume; no new provider calls or forced scan". Prices are synthetic. */
import { act, cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { LukTierNowContext, type NowStamped } from '../hooks/useLukTierNow';
import { LUK_TIER_BOXES_PATH } from '../lib/lukTierBoxes';
import fixture from './__fixtures__/luk_tier_now_2026_12_30.json';
import { LukTierBoxes } from './LukTierBoxes';

const bus = vi.hoisted(() => ({ handlers: [] as Array<(e: unknown) => void>, registered: 0, ready: 1 as number | null, open: [] as Array<(n: number) => void>, opens: 1 }));
vi.mock('../lib/eventBus', () => ({
  subscribe: (_t: string, fn: (e: unknown) => void) => { bus.handlers.push(fn); return () => { bus.handlers = bus.handlers.filter((h) => h !== fn); }; },
  registerSymbolInterest: () => { bus.registered += 1; },
  busReadyState: () => bus.ready,
  onBusOpen: (fn: (n: number) => void) => { bus.open.push(fn); return () => { bus.open = bus.open.filter((h) => h !== fn); }; },
}));

const ms = (t: string) => Date.parse(`2026-12-30T${t}-05:00`);
const T0 = fixture.now.server_ms;                                // 10:10:00 ET
const MOUNT = LUK_TIER_BOXES_PATH;
const ASK = `${LUK_TIER_BOXES_PATH}?part=now`;

let seen: 'visible' | 'hidden';
let urls: string[];
let answerNow: () => Promise<unknown>;
const flush = (t = 0) => act(async () => { await vi.advanceTimersByTimeAsync(t); });
const goto = (t: string) => flush(ms(t) - Date.now());
/** One frame. `ts` is the server's merge time, so an old price comes back under a new one. */
const push = (price: number, symbol = 'LIVE') =>
  act(() => { bus.handlers.forEach((h) => h({ type: 'quote.update', ts: 1, payload: { symbol, price, ts: Date.now() / 1000, source: 'massive_ws' } })); });
const cut = () => { bus.ready = 0; };
const reopen = () => act(() => { bus.ready = 1; bus.opens += 1; bus.open.forEach((h) => h(bus.opens)); });
const show = (v: 'visible' | 'hidden') => act(() => { seen = v; document.dispatchEvent(new Event('visibilitychange')); });
const price = (s: string) => screen.getByTestId(`ltn-price-${s}`).textContent;
const state = (s: string) => screen.getByTestId(`ltn-${s}`).getAttribute('data-state');
const saysNow = () => [...document.querySelectorAll('[data-testid^="ltn-price-"]')].filter((e) => /\bnow\b/i.test(e.textContent ?? '')).map((e) => e.textContent);
/** What the daily read printed: it must be the same at the end of every run. */
const daily = () => ['lead', 'mediocre', 'lag'].map((t) => `${t} ${screen.getByTestId(`ltb-n-${t}`).textContent} ${
  [...screen.getByTestId(`ltb-box-${t}`).querySelectorAll('[data-testid^="ltb-close-"]')].map((e) => `${e.getAttribute('data-testid')} ${e.textContent}`).join()}`).join('|');

async function mount(board?: NowStamped) {
  const boxes = <MemoryRouter><LukTierBoxes /></MemoryRouter>;
  render(board ? <LukTierNowContext.Provider value={board}>{boxes}</LukTierNowContext.Provider> : boxes);
  await flush();
}
/** A trade seen at 10:10:08, no older than the frame of 10:10:05. */
async function livePrint() {
  await goto('10:10:05');
  push(181.2);
  await goto('10:10:08');
  push(181.3);
  await flush(1000);
  expect([state('LIVE'), price('LIVE')]).toEqual(['fresh', 'Now $181.30 at 10:10 ET · live stream']);
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(T0);
  Object.assign(bus, { handlers: [], registered: 0, ready: 1, open: [], opens: 1 });
  seen = 'visible';
  urls = [];
  vi.spyOn(document, 'visibilityState', 'get').mockImplementation(() => seen);
  answerNow = async () => null;
  vi.stubGlobal('fetch', vi.fn(async (u: unknown) => {
    const url = String(u);
    urls.push(url.slice(url.indexOf(LUK_TIER_BOXES_PATH)));
    if (!url.endsWith('?part=now')) return { ok: true, json: async () => fixture };
    const body = await answerNow();
    return { ok: body !== null, json: async () => body };
  }));
});
afterEach(() => {
  cleanup();
  expect(bus.registered).toBe(0);                                // no name is ever registered on the stream
  expect([bus.handlers.length, bus.open.length, vi.getTimerCount()]).toEqual([0, 0, 0]);
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('as served, 10:10 ET', () => {
  it('each row keeps its dated close and says what today holds, each with its own time; one GET; NEGATIVE: nothing says Now', async () => {
    await mount();
    expect(screen.getByTestId('ltb-close-LIVE').textContent).toBe('Close 12-29 $179.83');
    expect(price('LIVE')).toBe('5-minute close at 10:05 ET: $181.00');
    expect([state('CACH'), price('CACH')]).toEqual(['dated', 'Last cached trade at 10:08 ET: $14.40']);
    expect(screen.getByTestId('ltn-plan-CACH').textContent).toBe("Luk's stored pullback levels, 12-30 09:37 ET: trigger $14.33 · stop $14.17");
    expect([state('LATE'), price('LATE')]).toEqual(['stale', 'Stale, 25 min old · 5-minute close at 09:45 ET: $31.00 · no newer 5-minute close as of 10:06 ET']);
    expect([state('NOBR'), price('NOBR')]).toEqual(['no_print', 'No regular-session print up to 10:06 ET']);
    expect([state('MSTR'), price('MSTR')]).toEqual(['not_read', 'Not read since 04:06 ET']);
    expect([state('BB'), price('BB')]).toEqual(['not_read', 'Not read since 09:26 ET']);
    expect([state('NRED'), price('NRED')]).toEqual(['unavailable', "Current price unavailable: no read by Luk's pass for the 12-30 session"]);
    expect([state('GONE'), price('GONE')]).toEqual(['unavailable', 'Current price unavailable: not on the newest saved Luk list']);
    expect(screen.getByTestId('ltn-note-SPLT').textContent).toBe('Split today: the daily averages are not compared');
    expect(state('YNG')).toBe('dated');                           // not placed in a box: it still has its price
    expect(saysNow()).toEqual([]);
    expect(urls).toEqual([MOUNT]);
  });
});

describe('stale', () => {
  it('a live print ages out: the same price re-sent every 15 s is never fresh again, and is stale once the frames stop', async () => {
    await mount();
    const was = daily();
    await livePrint();
    for (let i = 0; i < 40; i += 1) {                             // ten minutes of the same price under new times
      await flush(15_000);
      push(181.3);
      if (Date.now() - ms('10:10:05') > 210_000) expect(state('LIVE'), String(i)).toBe('unchanged');
    }
    expect(price('LIVE')).toBe('No price change seen since 10:10 ET: $181.30 · live stream');
    expect(screen.getByTestId('ltn-head-LIVE').textContent).toBe('At 10:10 ET:');
    await goto('10:24:30');                                       // the frames stop too
    expect([state('LIVE'), price('LIVE')]).toEqual(['stale', 'Stale, 14 min old · last live price at 10:10 ET: $181.30']);
    expect(daily()).toBe(was);
    expect(urls).toEqual([MOUNT]);                                // sitting on the page asks for nothing
  });

  it('a stored close and a cached trade go stale on their own clocks and never say Now', async () => {
    await mount();
    await goto('10:12:00');
    expect([state('FIVE'), state('CACH')]).toEqual(['dated', 'stale']);
    expect(price('CACH')).toBe('Stale, 3 min old · last cached trade at 10:08 ET: $14.40');
    await goto('10:21:00');
    expect([state('FIVE'), price('FIVE')]).toEqual(['stale', 'Stale, 16 min old · 5-minute close at 10:05 ET: $51.00 · no newer 5-minute close as of 10:06 ET']);
    await goto('10:26:00');
    expect(price('FIVE')).toBe('Stale, 21 min old · 5-minute close at 10:05 ET: $51.00 · this page last asked at 10:10 ET');
    expect(saysNow()).toEqual([]);
  });
});

describe('delayed resume with the mount GET in flight', () => {
  it('NEGATIVE: the answer of 10:10 landing at 10:50 dates nothing; one late ask does, and 35 minutes on nothing says Now', async () => {
    let land: (v: unknown) => void = () => undefined;
    vi.mocked(fetch).mockImplementationOnce((u) => { urls.push(String(u).slice(String(u).indexOf(LUK_TIER_BOXES_PATH))); return new Promise((r) => { land = r as typeof land; }); });
    await mount();
    let release: (v: unknown) => void = () => undefined;
    answerNow = () => new Promise((r) => { release = r; });
    vi.setSystemTime(ms('10:50:00'));
    land({ ok: true, json: async () => fixture });
    await flush();
    expect(screen.getByTestId('ltb-close-LIVE').textContent).toBe('Close 12-29 $179.83');   // the daily read is used
    expect(screen.queryByTestId('ltn-price-LIVE')).toBeNull();
    expect(urls).toEqual([MOUNT, ASK]);
    release({ now: { ...fixture.now, server_ms: Date.now() } });
    await flush();
    expect(state('LIVE')).toBe('stale');                          // the 10:05 close, 45 minutes old
    push(181.2);
    push(181.3);
    await flush(1000);
    expect(saysNow()).toEqual(['Now $181.30 at 10:50 ET · live stream']);
    await goto('11:25:00');
    expect([state('LIVE'), saysNow()]).toEqual(['stale', []]);
    expect(urls).toEqual([MOUNT, ASK]);
  });
});

describe('disconnect and a 90-second reconnect', () => {
  it('stale while cut, stale after the re-open, stale on the re-sent price; fresh only on a change seen by the new connection', async () => {
    await mount();
    const was = daily();
    await livePrint();
    await goto('10:10:10');
    cut();
    await goto('10:10:40');                                       // the next repaint notices
    expect([state('LIVE'), price('LIVE')]).toEqual(['stale', 'Stale, live stream disconnected · last live price at 10:10 ET: $181.30']);
    expect(price('FIVE')).toBe('5-minute close at 10:05 ET: $51.00');   // a stored close is judged by its own age only

    await goto('10:11:40');
    reopen();                                                     // 95 s old, under the 180 s limit
    const before = 'Stale, from before the stream reconnected · last live price at 10:10 ET: $181.30';
    expect([state('LIVE'), price('LIVE')]).toEqual(['stale', before]);
    push(181.3);                                                  // the old price under a brand-new time
    await flush(1000);
    expect(price('LIVE')).toBe(before);
    expect(saysNow()).toEqual([]);

    await goto('10:11:50');
    push(181.9);
    await flush(1000);
    expect([state('LIVE'), price('LIVE')]).toEqual(['fresh', 'Now $181.90 at 10:11 ET · live stream']);
    expect(saysNow()).toHaveLength(1);
    expect(daily()).toBe(was);
    expect(urls).toEqual([MOUNT]);
  });

  it('NEGATIVE: a DIFFERENT first price after the re-open is a baseline, not a print', async () => {
    await mount();
    await livePrint();
    cut();
    await goto('10:11:40');
    reopen();
    push(190);
    await flush(1000);
    expect(state('LIVE')).toBe('stale');
    expect(price('LIVE')).not.toContain('190');
    push(190.5);
    await flush(1000);
    expect([state('LIVE'), price('LIVE')]).toEqual(['fresh', 'Now $190.50 at 10:11 ET · live stream']);
  });

  it('the re-open owes one ask on the Watch List, not before its time and once; a failed answer changes nothing', async () => {
    await mount();
    reopen();
    await goto('10:14:30');
    expect(urls).toEqual([MOUNT]);
    await goto('10:15:30');
    expect(urls).toEqual([MOUNT, ASK]);
    expect(price('LIVE')).toBe('5-minute close at 10:05 ET: $181.00');
    await goto('10:45:00');
    expect(urls).toEqual([MOUNT, ASK]);
  });
});

describe('delayed resume', () => {
  it('a 40-minute sleep: stale before any network answer, then the new stored close, and fresh only on a new change', async () => {
    await mount();
    const was = daily();
    await livePrint();
    show('hidden');
    let land: (v: unknown) => void = () => undefined;
    answerNow = () => new Promise((r) => { land = r; });
    vi.setSystemTime(ms('10:50:08'));                             // the machine slept: no timer ran
    expect(state('LIVE')).toBe('fresh');                          // what the frozen page still shows
    show('visible');
    expect([state('LIVE'), price('LIVE')]).toEqual(['stale', 'Stale, 40 min old · last live price at 10:10 ET: $181.30']);
    expect(saysNow()).toEqual([]);
    expect(urls).toEqual([MOUNT, ASK]);                           // one ask, for the stored block only

    const now = Date.now();
    land({ state: 'ok', now: { ...fixture.now, server_ms: now, names: { ...fixture.now.names,
      LIVE: { ...fixture.now.names.LIVE, stored: { price: 183, at_ms: ms('10:45:00') }, vwap: { value: 182, at_ms: ms('10:45:00') }, read_ms: ms('10:46:00') } } } });
    await flush();
    expect([state('LIVE'), price('LIVE')]).toEqual(['dated', '5-minute close at 10:45 ET: $183.00']);
    expect(screen.getByTestId('ltn-vwap-LIVE').textContent).toBe('RTH VWAP $182.00 to 10:45 ET, from 5-minute bars');

    reopen();
    push(181.3);                                                  // the pre-sleep price, re-sent
    await flush(1000);
    expect(price('LIVE')).toBe('5-minute close at 10:45 ET: $183.00');
    push(183.4);
    await flush(1000);
    expect([state('LIVE'), price('LIVE')]).toEqual(['fresh', 'Now $183.40 at 10:50 ET · live stream']);
    expect(daily()).toBe(was);
    expect(urls).toEqual([MOUNT, ASK]);
  });

  it('NEGATIVE: under the Luk board the boxes ask for nothing after a cut, a re-open or a return', async () => {
    await mount({ raw: fixture.now, at: Date.now() });
    cut();
    await goto('10:16:00');
    reopen();
    show('hidden');
    show('visible');
    await goto('10:40:00');
    expect(urls).toEqual([MOUNT]);
    expect(state('LIVE')).toBe('stale');
  });
});
