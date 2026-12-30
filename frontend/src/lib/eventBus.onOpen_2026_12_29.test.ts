/* eventBus.onBusOpen (2026-12-29, header spec rev 2 §4.1): told of each open of the one stream, and nothing else. The app's
 * other live pages share this bus: what they receive must be the same with it, without it, and when it fails. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

class FakeSource {
  static made: FakeSource[] = [];
  readyState = 0;
  onopen: (() => void) | null = null;
  onerror: (() => void) | null = null;
  on: [string, (e: { data: string }) => void][] = [];
  addEventListener(t: string, fn: (e: { data: string }) => void) { this.on.push([t, fn]); }
  close = vi.fn();
  constructor(public url: string) { FakeSource.made.push(this); }
  send(t: string, data: string) { for (const [k, fn] of this.on) if (k === t) fn({ data }); }
}
let bus: typeof import('./eventBus');
let post: ReturnType<typeof vi.fn>;

async function load() {
  vi.resetModules();
  FakeSource.made = [];
  post = vi.fn(() => Promise.resolve({ ok: true }));
  vi.stubGlobal('fetch', post);
  bus = await import('./eventBus');
}
beforeEach(async () => {
  vi.useFakeTimers();
  vi.stubGlobal('EventSource', FakeSource);
  vi.spyOn(console, 'debug').mockImplementation(() => {});
  await load();
});
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('onBusOpen', () => {
  it('counts every open; one that joins late still hears the true count; unsubscribed hears no more', () => {
    const a: number[] = [];
    const b: number[] = [];
    const off = bus.onBusOpen((n) => a.push(n));
    bus.subscribe('x', () => {});
    const s = FakeSource.made[0];
    s.onopen!();
    bus.onBusOpen((n) => b.push(n));
    s.onerror!();
    s.onopen!();
    off();
    s.onopen!();
    expect([a, b]).toEqual([[1, 2], [2, 3]]);
  });

  it('NEGATIVE: by itself it opens no stream, posts nothing and starts no timer', () => {
    bus.onBusOpen(() => {});
    expect([FakeSource.made.length, post.mock.calls.length, vi.getTimerCount()]).toEqual([0, 0, 0]);
  });

  it('a handler that throws, or leaves while being told, stops none of the others', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    const heard: string[] = [];
    bus.onBusOpen(() => { throw new Error('x'); });
    const off = bus.onBusOpen(() => { heard.push('leaves'); off(); });
    bus.onBusOpen(() => heard.push('stays'));
    bus.subscribe('x', () => {});
    FakeSource.made[0].onopen!();
    FakeSource.made[0].onopen!();
    expect(heard).toEqual(['leaves', 'stays', 'stays']);
  });
});

describe('the other consumers', () => {
  /** One page's life: subscribe, register, open, frames, a cut, more frames, an unsubscribe. */
  async function life(before: () => void) {
    await load();
    const got: unknown[] = [];
    before();
    const off = bus.subscribe('quote.update', (e) => got.push(['quote', e]));
    bus.subscribe('quote.update', () => { throw new Error('a page fault'); });
    bus.subscribe('gg.card', (e) => got.push(['card', e]));
    bus.registerSymbolInterest(['aaa', 'BBB']);
    const s = FakeSource.made[0];
    const frames = (n: number) => {
      s.send('quote.update', JSON.stringify({ type: 'quote.update', ts: n, payload: { symbol: 'AAA', price: n } }));
      s.send('gg.card', JSON.stringify({ type: 'gg.card', ts: n, payload: [n] }));
      s.send('quote.update', 'not json');
      s.send('index.intraday', JSON.stringify({ type: 'index.intraday', ts: n, payload: {} }));
    };
    s.readyState = 1; s.onopen!(); frames(1);
    s.readyState = 0; s.onerror!(); frames(2);
    s.readyState = 1; s.onopen!(); frames(3);
    off();
    frames(4);
    await vi.advanceTimersByTimeAsync(1000);
    return { got, streams: FakeSource.made.map((x) => x.url), wired: s.on.map(([t]) => t), closed: s.close.mock.calls.length, posts: post.mock.calls };
  }

  it('NEGATIVE: the same events in the same order, one stream, one POST: without it, with it, and when it throws', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    const plain = await life(() => {});
    expect(plain.got.map((x) => [(x as [string, { ts: number }])[0], (x as [string, { ts: number }])[1].ts])).toEqual([
      ['quote', 1], ['card', 1], ['quote', 2], ['card', 2], ['quote', 3], ['card', 3], ['card', 4],
    ]);
    expect([plain.streams.length, plain.wired, plain.closed, plain.posts.length]).toEqual([1, ['quote.update', 'gg.card'], 0, 1]);
    let told = 0;
    expect(await life(() => { bus.onBusOpen(() => { told += 1; }); })).toEqual(plain);
    expect(told).toBe(2);
    expect(await life(() => { bus.onBusOpen(() => { throw new Error('x'); }); })).toEqual(plain);
  });
});
