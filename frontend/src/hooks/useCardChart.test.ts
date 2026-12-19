import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import {
  CARD_CHART_CACHE_MAX, CARD_CHART_CHUNK, CARD_CHART_FLUSH_MS, CARD_CHART_RETRY_MS, CARD_CHART_TTL_MS,
  __resetCardChartsForTest, useCardChart,
} from './useCardChart';

/* 📈 useCardChart (2026-12-18): one batched GET /chart-maps/card-charts per flush, asked only for symbols a mounted,
 * in-view card wants; ok only for a valid tile, empty only for a symbol the server lists in `missing`, error for
 * everything else; a drawn chart is never replaced by loading / error during or after a failed re-fetch. */

const bar = (i: number) => ({ t: `2026-12-${String(i + 1).padStart(2, '0')}`, o: 10, h: 11, l: 9, c: 10.5, v: 1000 });
const tile = (sym: string, n = 3) => ({
  symbol: sym, bars: Array.from({ length: n }, (_, i) => bar(i)), bands: [], lines: [], curves: [], markers: [],
  vol_avg: null,
});

type Body = { tiles?: Record<string, unknown>; missing?: string[]; failed?: string[]; bars?: number };
const res = (body: unknown, status = 200) =>
  ({ ok: status >= 200 && status < 300, status, json: async () => body }) as unknown as Response;

/** A fetch that answers every asked symbol with a tile, unless told otherwise per symbol. */
function serve(opts: { missing?: string[]; failed?: string[]; junk?: string[]; absent?: string[] } = {}) {
  return vi.fn(async (url: string) => {
    const syms = asked(url);
    const body: Body = { bars: 252, tiles: {}, missing: [], failed: [] };
    for (const s of syms) {
      if (opts.missing?.includes(s)) body.missing!.push(s);
      else if (opts.failed?.includes(s)) body.failed!.push(s);
      else if (opts.junk?.includes(s)) body.tiles![s] = { symbol: s, bars: [] };
      else if (opts.absent?.includes(s)) { /* in none of the three lists */ }
      else body.tiles![s] = tile(s);
    }
    return res(body);
  });
}

function asked(url: string): string[] {
  const m = /\/chart-maps\/card-charts\?symbols=([^&]*)$/.exec(url);
  if (!m) throw new Error(`unexpected url ${url}`);
  return decodeURIComponent(m[1]).split(',');
}
const calls = (f: ReturnType<typeof vi.fn>) => f.mock.calls.map((c) => asked(String(c[0])));

async function tick(ms: number) {
  await act(async () => { await vi.advanceTimersByTimeAsync(ms); });
  await act(async () => { for (let i = 0; i < 10; i += 1) await Promise.resolve(); });
}
const flush = () => tick(CARD_CHART_FLUSH_MS);

const mount = (sym: string, enabled = true) =>
  renderHook(({ s, on }: { s: string; on: boolean }) => useCardChart(s, on), { initialProps: { s: sym, on: enabled } });

beforeEach(() => {
  __resetCardChartsForTest();
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('useCardChart — batching', () => {
  it('3. five symbols wanted inside the flush window: ONE fetch with all five', async () => {
    const f = serve();
    vi.stubGlobal('fetch', f);
    const hooks = ['WEN', 'PRVA', 'VRDN', 'OGN', 'VRNS'].map((s) => mount(s));
    expect(hooks[0].result.current.state).toBe('loading');
    expect(f).not.toHaveBeenCalled();
    await flush();
    expect(f).toHaveBeenCalledTimes(1);
    expect(String(f.mock.calls[0][0])).toContain('/chart-maps/card-charts?symbols=');
    expect(calls(f)[0].sort()).toEqual(['OGN', 'PRVA', 'VRDN', 'VRNS', 'WEN']);
    for (const h of hooks) expect(h.result.current.state).toBe('ok');
    expect(hooks[0].result.current.tile!.bars).toHaveLength(3);
    expect(hooks[0].result.current.fullBars).toBe(252);
  });

  it('4. thirty symbols: three fetches of 12 / 12 / 6', async () => {
    const f = serve();
    vi.stubGlobal('fetch', f);
    for (let i = 0; i < 30; i += 1) mount(`S${i}`);
    await flush();
    expect(CARD_CHART_CHUNK).toBe(12);
    expect(calls(f).map((c) => c.length)).toEqual([12, 12, 6]);
    expect(new Set(calls(f).flat()).size).toBe(30);
  });

  it('a lower-case symbol is asked for upper-cased; a hook that is not enabled is idle and asks nothing', async () => {
    const f = serve();
    vi.stubGlobal('fetch', f);
    const off = mount('ko', false);
    expect(off.result.current).toEqual({ state: 'idle', tile: null, fullBars: null });
    mount('wen');
    await flush();
    expect(calls(f)).toEqual([['WEN']]);
    expect(off.result.current.state).toBe('idle');
  });
});

describe('useCardChart — negatives', () => {
  it('19. a card that leaves before the flush is not asked for; all leave: no request at all', async () => {
    const f = serve();
    vi.stubGlobal('fetch', f);
    const a = mount('AAA');
    const b = mount('BBB');
    b.rerender({ s: 'BBB', on: false });
    await flush();
    expect(calls(f)).toEqual([['AAA']]);
    expect(a.result.current.state).toBe('ok');

    const c = mount('CCC');
    const d = mount('DDD');
    c.unmount();
    d.rerender({ s: 'DDD', on: false });
    await flush();
    expect(f).toHaveBeenCalledTimes(1);
  });

  it('20. two cards want one symbol, one leaves: still fetched once', async () => {
    const f = serve();
    vi.stubGlobal('fetch', f);
    const a = mount('WEN');
    const b = mount('WEN');
    a.unmount();
    await flush();
    expect(calls(f)).toEqual([['WEN']]);
    expect(b.result.current.state).toBe('ok');
  });

  const failures: Array<[string, () => ReturnType<typeof vi.fn>]> = [
    ['fetch rejects', () => vi.fn(async () => { throw new Error('net'); })],
    ['500', () => vi.fn(async () => res({ detail: 'x' }, 500))],
    ['503', () => vi.fn(async () => res({ detail: 'price cache unavailable' }, 503))],
    ['413', () => vi.fn(async () => res({ detail: 'too many' }, 413))],
    ['invalid JSON', () => vi.fn(async () => ({ ok: true, status: 200, json: async () => { throw new SyntaxError('bad'); } }) as unknown as Response)],
    ['null body', () => vi.fn(async () => res(null))],
    ['array body', () => vi.fn(async () => res([]))],
  ];
  for (const [name, make] of failures) {
    it(`22. ${name}: error, no throw; no retry before CARD_CHART_RETRY_MS, one after`, async () => {
      const f = make();
      vi.stubGlobal('fetch', f);
      const h = mount('WEN');
      await flush();
      expect(h.result.current).toEqual({ state: 'error', tile: null, fullBars: null });
      expect(f).toHaveBeenCalledTimes(1);
      await tick(CARD_CHART_RETRY_MS - 5);
      expect(f).toHaveBeenCalledTimes(1);
      await tick(10);
      await flush();
      expect(f).toHaveBeenCalledTimes(2);
      expect(h.result.current.state).toBe('error');
    });
  }

  it('23. a symbol in `missing` is empty and is not asked again inside the TTL', async () => {
    const f = serve({ missing: ['ZZZZ'] });
    vi.stubGlobal('fetch', f);
    const h = mount('ZZZZ');
    await flush();
    expect(h.result.current).toEqual({ state: 'empty', tile: null, fullBars: 252 });
    h.unmount();
    mount('ZZZZ');
    await tick(CARD_CHART_TTL_MS - 1000);
    expect(f).toHaveBeenCalledTimes(1);
  });

  it('23. `failed`, an invalid tile, or in none of the lists: error, never empty', async () => {
    const f = serve({ failed: ['FAIL'], junk: ['JUNK'], absent: ['GONE'] });
    vi.stubGlobal('fetch', f);
    const hs = ['FAIL', 'JUNK', 'GONE'].map((s) => mount(s));
    await flush();
    for (const h of hs) expect(h.result.current.state).toBe('error');
  });

  it('21. past the TTL the old tile stays ok while the re-fetch is pending and after it fails; one retry after RETRY', async () => {
    let n = 0;
    let rejectSecond: (e: Error) => void = () => {};
    const f = vi.fn((url: string) => {
      n += 1;
      if (n === 1) return Promise.resolve(res({ bars: 252, tiles: { WEN: tile('WEN') }, missing: [], failed: [] }));
      if (n === 2) return new Promise<Response>((_, rej) => { rejectSecond = rej; });
      return Promise.resolve(res({ bars: 252, tiles: { [asked(url)[0]]: tile('WEN', 5) }, missing: [], failed: [] }));
    });
    vi.stubGlobal('fetch', f);
    const h = mount('WEN');
    await flush();
    const first = h.result.current.tile;
    expect(h.result.current.state).toBe('ok');

    // Inside the TTL: no re-fetch.
    await tick(CARD_CHART_TTL_MS - 1000);
    expect(f).toHaveBeenCalledTimes(1);

    // Past the TTL: the re-fetch is in flight; the chart stays drawn.
    await tick(1000);
    await flush();
    expect(f).toHaveBeenCalledTimes(2);
    expect(h.result.current.state).toBe('ok');
    expect(h.result.current.tile).toBe(first);

    // It fails: still ok, same tile.
    await act(async () => { rejectSecond(new Error('down')); });
    await tick(0);
    expect(h.result.current.state).toBe('ok');
    expect(h.result.current.tile).toBe(first);

    // One retry after RETRY, not before.
    await tick(CARD_CHART_RETRY_MS - 1000);
    expect(f).toHaveBeenCalledTimes(2);
    await tick(1000);
    await flush();
    expect(f).toHaveBeenCalledTimes(3);
    expect(h.result.current.tile!.bars).toHaveLength(5);
  });

  it('21. leaving view after load and coming back inside the TTL does not refetch', async () => {
    const f = serve();
    vi.stubGlobal('fetch', f);
    const h = mount('WEN');
    await flush();
    h.rerender({ s: 'WEN', on: false });
    await tick(5000);
    h.rerender({ s: 'WEN', on: true });
    await flush();
    expect(f).toHaveBeenCalledTimes(1);
    expect(h.result.current.state).toBe('ok');
  });

  it('28. past CARD_CHART_CACHE_MAX the oldest UNWANTED entry is evicted, a wanted one never', async () => {
    const f = serve();
    vi.stubGlobal('fetch', f);
    const syms = Array.from({ length: CARD_CHART_CACHE_MAX }, (_, i) => `A${i}`);
    const hooks = syms.map((s) => mount(s));
    await flush();
    expect(new Set(calls(f).flat()).size).toBe(CARD_CHART_CACHE_MAX);
    // Keep A0 (the oldest) wanted; let every other card go.
    hooks.slice(1).forEach((h) => h.unmount());
    f.mockClear();

    mount('B0');
    mount('B1');
    await flush();
    expect(calls(f).flat().sort()).toEqual(['B0', 'B1']);
    f.mockClear();

    // A0 was wanted: still cached. A1 and A2 (the oldest unwanted) were evicted; A3 was not.
    mount('A0'); mount('A1'); mount('A2'); mount('A3');
    await flush();
    expect(calls(f).flat().sort()).toEqual(['A1', 'A2']);
    expect(hooks[0].result.current.state).toBe('ok');
  });
});
