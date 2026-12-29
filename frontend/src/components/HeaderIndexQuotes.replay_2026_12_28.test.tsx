/* The local proof, browser half (2026-12-28, header spec rev 2 §4 FU). The fixture was written by the server's own path
 * (backend/tests/test_index_header_stream_2026_12_28.py) from synthetic prints. Here its raw text goes through a fake
 * EventSource into the real eventBus, the real store and the real component. */
import { act, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import replay from './__fixtures__/header_index_replay_synthetic_2026_12_28.json';

type Step = { now_ms: number; seed?: object; frame?: string };
const STEPS = replay.steps as Step[];

/** A browser's reading of the wire: `event:` picks the listeners, the `data:` lines are the message. */
class FakeSource {
  static all: FakeSource[] = [];
  readyState = 1;
  onopen: unknown = null;
  onerror: unknown = null;
  private on = new Map<string, ((e: { data: string }) => void)[]>();
  constructor(readonly url: string) { FakeSource.all.push(this); }
  addEventListener(t: string, fn: (e: { data: string }) => void) { this.on.set(t, [...(this.on.get(t) ?? []), fn]); }
  receive(text: string) {
    for (const block of text.split('\n\n').filter(Boolean)) {
      const field = (k: string) => block.split('\n').filter((l) => l.startsWith(`${k}:`)).map((l) => l.slice(k.length + 1).trimStart());
      for (const fn of this.on.get(field('event')[0]) ?? []) fn({ data: field('data').join('\n') });
    }
  }
}

let seed: object;
let asked: string[];
beforeEach(() => {
  vi.resetModules();
  vi.useFakeTimers();
  vi.setSystemTime(STEPS[0].now_ms);
  FakeSource.all = [];
  asked = [];
  vi.stubGlobal('EventSource', FakeSource);
  // The server stamps its own clock on every answer, so a 5-minute refresh hours later carries that hour.
  vi.stubGlobal('fetch', vi.fn(async (u: string) => { asked.push(String(u)); return { ok: true, json: async () => ({ ...seed, server_ms: Date.now() }) }; }));
});
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

const SPY = () => screen.getByRole('link', { name: /^SPY / });
const said = () => ({
  price: SPY().querySelector('.hix-px')!.textContent, tag: SPY().querySelector('.hix-tag')!.textContent,
  basis: SPY().querySelector('.hix-basis')!.textContent!.trim(),
  ema: [...SPY().querySelectorAll('.hix-num')].map((n) => n.textContent),
});
const note = () => document.querySelector('[aria-label="SPY detail"] [data-line="note"]')?.textContent ?? null;

const STORED = ['541.00', '538.84', '533.79'];
const AT_550 = ['542.80', '539.86', '534.42'];
const AT_540 = ['540.80', '538.95', '534.03'];

it('the synthetic day, step by step, from the wire to the header', async () => {
  const { HeaderIndexQuotes } = await import('./HeaderIndexQuotes');
  const step = async (n: number) => {
    const s = STEPS[n - 1];
    if (s.seed) seed = s.seed;
    const wait = s.now_ms - Date.now();
    if (n === 1) render(<MemoryRouter><HeaderIndexQuotes variant="bar" /></MemoryRouter>);
    // A long wait passes on the page's own timers, so its 5-minute seed read brings the new seed.
    await act(async () => { await vi.advanceTimersByTimeAsync(Math.max(0, wait)); });
    if (s.frame) act(() => FakeSource.all[0].receive(s.frame as string));
  };

  await step(1);
  expect(FakeSource.all).toHaveLength(1);
  act(() => { (screen.getByRole('button') as HTMLButtonElement).click(); });
  expect(said()).toEqual({ price: '542.45', tag: 'close 12-21', basis: '12-21', ema: STORED });

  await step(2);                                                 // the old 511.00 has no trade time: never shown
  expect(said()).toEqual({ price: '542.45', tag: 'close 12-21', basis: '12-21', ema: STORED });
  expect(document.body.textContent).not.toContain('511');

  await step(3);                                                 // a regular print before any day frame
  expect(said()).toMatchObject({ price: '550.00', basis: '12-21', ema: STORED });
  expect(note()).toBe("Today's EMAs wait for the prior-close check");

  await step(4);
  expect(said()).toMatchObject({ price: '550.00', basis: 'now', ema: AT_550 });
  expect(note()).toBeNull();

  await step(5);                                                 // 540 from the stored averages, not from 550's
  expect(said()).toMatchObject({ price: '540.00', basis: 'now', ema: AT_540 });

  for (const n of [6, 7, 8, 9]) {                                // older, Form T, no conditions, average price
    await step(n);
    expect(said(), `step ${n}`).toMatchObject({ basis: 'now', ema: AT_540 });
  }

  await step(10);                                                // the first print of the half second
  expect(said()).toMatchObject({ price: '550.00', basis: 'now', ema: AT_550 });
  const before = document.body.innerHTML;
  await step(11);                                                // another symbol's frame changes nothing
  expect(document.body.innerHTML).toBe(before);

  await step(12);                                                // 16:00:01
  expect(said()).toEqual({ price: '545.00', tag: 'AH 16:00', basis: '12-21', ema: STORED });
  expect(note()).toBe('Waiting for the stored 12-22 close');

  await step(13);
  await act(async () => { await vi.advanceTimersByTimeAsync(5 * 60_000); });
  expect(said()).toMatchObject({ basis: '12-22', ema: ['541.52', '539.28', '534.17'] });
  expect(note()).toBeNull();

  FakeSource.all[0].readyState = 2;
  await act(async () => { await vi.advanceTimersByTimeAsync(30_000); });
  expect(said().tag).toBe('offline 16:00');
  expect(document.body.textContent).toContain('Disconnected. Reload the page.');

  // The intraday route has only junk to give here, so its line is unavailable; one raw event on the same stream fills SPY's.
  const line3 = (s: string) => screen.getByTestId(`hix-5m-${s}`).textContent;
  expect([line3('SPY'), line3('QQQ')]).toEqual(['5m Unavailable', '5m Unavailable']);
  const [open, close] = [Date.parse('2037-12-22T09:30:00-05:00'), Date.parse('2037-12-22T16:00:00-05:00')];
  const quotes = said();
  act(() => FakeSource.all[0].receive(`event: index.intraday\ndata: ${JSON.stringify({
    type: 'index.intraday', ts: 1, payload: {
      server_ms: Date.now(), boot: 1, frame: '5m', bar_sec: 300, settle_sec: 30, stale_print_sec: 180, reason: null,
      session: { date: '2037-12-22', open_ms: open, close_ms: close, next_open_ms: open + 86_400_000 },
      rows: { SPY: {
        seq: 1, m1: null, check: { minutes: 0, max_vwap_diff: null, lost: 0 },
        vwap: { state: 'final', value: 544.5, as_of_ms: close - 1, minutes: 390, unconfirmed: 0, since_ms: null, next_read_ms: null, read_failed: false, silent_since_ms: null },
        m5: { ok: true, reason: null, bar_ms: close, due_ms: null, vwap: 544.5, closes: [544, 545], curves: [], bars: 78, ema_reason: null },
      } },
    },
  })}\n\n`));
  expect([line3('SPY'), line3('QQQ')]).toEqual(['5m Closed 16:00 above VWAP 544.50', '5m Closed']);
  expect(said()).toEqual(quotes);

  // One stream for the tab; the only requests are the seed, the intraday read, the one registration, and the app's own usage note for opening ⓘ.
  expect(FakeSource.all).toHaveLength(1);
  expect(asked.filter((u) => u.endsWith('/events/subscribe'))).toHaveLength(1);
  const own = asked.filter((u) => !u.endsWith('/usage/track'));
  expect(own.filter((u) => !/\/(market\/index-(ema|intraday)|events\/subscribe)$/.test(u))).toEqual([]);
});
