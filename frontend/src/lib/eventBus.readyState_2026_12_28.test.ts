/* eventBus.busReadyState (2026-12-28, header spec rev 2 §3.4): a read-only accessor and nothing else. The critique cut the
 * re-open / re-POST idea (C1): a stream change touches every live page and is a separate decision.
 * 2026-12-29: the hash moved for the additive onBusOpen; eventBus.onOpen_2026_12_29.test.ts proves other consumers receive identical events. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import src from './eventBus.ts?raw';

class FakeSource {
  static made: FakeSource[] = [];
  readyState = 0;
  onopen: (() => void) | null = null;
  onerror: (() => void) | null = null;
  addEventListener = vi.fn();
  constructor(public url: string) { FakeSource.made.push(this); }
}
let bus: typeof import('./eventBus');
let post: ReturnType<typeof vi.fn>;

beforeEach(async () => {
  vi.resetModules();
  vi.useFakeTimers();
  FakeSource.made = [];
  post = vi.fn(() => Promise.resolve({ ok: true }));
  vi.stubGlobal('EventSource', FakeSource);
  vi.stubGlobal('fetch', post);
  bus = await import('./eventBus');
});
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

describe('busReadyState', () => {
  it('null before the first subscriber, then the stream\'s own 0 / 1 / 2; reading opens nothing', () => {
    expect(bus.busReadyState()).toBeNull();
    expect(FakeSource.made).toHaveLength(0);
    bus.subscribe('quote.update', () => {});
    for (const s of [0, 1, 2]) {
      FakeSource.made[0].readyState = s;
      expect(bus.busReadyState()).toBe(s);
    }
    expect(FakeSource.made).toHaveLength(1);
  });

  it('NEGATIVE: an error, even a closed stream, opens no second stream and sends no second POST', async () => {
    bus.registerSymbolInterest(['AAA']);
    bus.subscribe('quote.update', () => {});
    await vi.advanceTimersByTimeAsync(1000);
    expect(post).toHaveBeenCalledTimes(1);
    FakeSource.made[0].readyState = 2;
    FakeSource.made[0].onerror!();
    expect(bus.busReadyState()).toBe(2);
    await vi.advanceTimersByTimeAsync(10 * 60_000);
    expect(FakeSource.made).toHaveLength(1);
    expect(post).toHaveBeenCalledTimes(1);
  });

  it('without the accessor the source IS the file of 341fe25c (a deliberate later change to the bus updates this hash)', async () => {
    const bare = src.replace(/\/\*\* The stream's own readyState[\s\S]*?export function busReadyState\(\)[^\n]*\n\n/, '');
    expect(bare).not.toContain('busReadyState');
    const sha = new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(bare)));
    expect(Array.from(sha, (b) => b.toString(16).padStart(2, '0')).join('')).toBe('685d74fb7bcec4b0edd1eeac6b0589e70d7b9cba24a91123b79b458075c6d92b');
  });
});
