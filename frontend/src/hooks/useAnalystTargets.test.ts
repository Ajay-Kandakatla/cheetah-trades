import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { act, render, renderHook } from '@testing-library/react';
import { createElement } from 'react';
import {
  useAnalystTargets, _resetAnalystTargetsCache, AT_CHUNK, AT_FLUSH_MS, AT_RETRY_MS, AT_TTL_MS,
} from './useAnalystTargets';

/* 🔭 useAnalystTargets — one request per board, never one per name (2026-12-27, spec §3.6 / WP-3 tests). */

const block = (sym: string) => ({
  state: 'ok', tone: 'muted', text: `🔭 ${sym} full`, compact: `🔭 ${sym}`, title: 'served', band: null, discount_pct: null,
  as_of: { price: '2026-12-24', copy: '2026-12-25', single_firm_action: '2026-10-05', rating: '2026-12' },
});
const answer = (body: unknown) => vi.fn(async () => ({ ok: true, json: async () => body }) as unknown as Response);
const down = () => vi.fn(async () => { throw new Error('down'); });

function okFetch() {
  return vi.fn(async (url: string) => {
    const items: Record<string, unknown> = {};
    for (const s of decodeURIComponent(String(url).split('symbols=')[1] || '').split(',').filter(Boolean)) items[s] = block(s);
    return { ok: true, json: async () => ({ items }) } as unknown as Response;
  });
}
const symsOf = (f: ReturnType<typeof vi.fn>, i: number) => decodeURIComponent(String(f.mock.calls[i][0]).split('symbols=')[1]).split(',');

function Probe({ s }: { s: string }) { useAnalystTargets(s); return null; }
const many = (syms: string[]) => createElement('div', null, syms.map((s, i) => createElement(Probe, { key: i, s })));
const names = (n: number) => Array.from({ length: n }, (_, i) => `S${i}`);

async function flush() {
  await act(async () => { await vi.advanceTimersByTimeAsync(AT_FLUSH_MS + 1); });
  await act(async () => { await Promise.resolve(); await Promise.resolve(); });
}
const wait = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });

/** Mount one name, flush, hand back its last value, unmount. */
async function once(sym: string) {
  const h = renderHook(() => useAnalystTargets(sym));
  await flush();
  const v = h.result.current;
  h.unmount();
  return v;
}

describe('useAnalystTargets', () => {
  beforeEach(() => { vi.useFakeTimers(); _resetAnalystTargetsCache(); });
  afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

  it('constants: chunk 200, 10 min TTL, 1 min retry', () => {
    expect([AT_CHUNK, AT_TTL_MS, AT_RETRY_MS, AT_FLUSH_MS]).toEqual([200, 600000, 60000, 60]);
  });

  it('80 chips → ONE GET carrying 80 symbols', async () => {
    const f = okFetch(); vi.stubGlobal('fetch', f);
    render(many(names(80)));
    await flush();
    expect(f).toHaveBeenCalledTimes(1);
    expect(String(f.mock.calls[0][0])).toContain('/chart-maps/analyst-targets/map?symbols=');
    expect(f.mock.calls[0]).toHaveLength(1);
    expect(symsOf(f, 0).sort()).toEqual(names(80).sort());
  });

  it('200 chips → 1 request; 201 → 2 (200 + 1)', async () => {
    const f = okFetch(); vi.stubGlobal('fetch', f);
    const a = render(many(names(200)));
    await flush();
    expect(f).toHaveBeenCalledTimes(1);
    a.unmount();
    _resetAnalystTargetsCache();
    f.mockClear();
    render(many(names(201)));
    await flush();
    expect(f).toHaveBeenCalledTimes(2);
    expect([symsOf(f, 0).length, symsOf(f, 1).length]).toEqual([200, 1]);
  });

  it('a duplicate symbol, any case, is asked once', async () => {
    const f = okFetch(); vi.stubGlobal('fetch', f);
    render(many(['ONDS', 'onds', ' ONDS ', 'ONDS']));
    await flush();
    expect(f).toHaveBeenCalledTimes(1);
    expect(symsOf(f, 0)).toEqual(['ONDS']);
  });

  it('a remount inside the TTL asks nothing; after it, once more', async () => {
    const f = okFetch(); vi.stubGlobal('fetch', f);
    const { read } = await once('ONDS');
    expect(read?.text).toBe('🔭 ONDS full');
    expect(read?.as_of).toEqual(block('ONDS').as_of);
    await once('ONDS');
    expect(f).toHaveBeenCalledTimes(1);
    await wait(AT_TTL_MS + 1);
    await once('ONDS');
    expect(f).toHaveBeenCalledTimes(2);
  });

  it('NEGATIVE: a mounted chip never re-asks by itself (no polling)', async () => {
    const f = okFetch(); vi.stubGlobal('fetch', f);
    renderHook(() => useAnalystTargets('ONDS'));
    await flush();
    await wait(3 * AT_TTL_MS);
    expect(f).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE: a failure is quiet and flagged, waits AT_RETRY_MS, then a good answer clears it', async () => {
    const f = down(); vi.stubGlobal('fetch', f);
    expect(await once('ONDS')).toEqual({ read: null, loaded: true, failed: true });
    await once('ONDS');
    expect(f).toHaveBeenCalledTimes(1);
    await wait(AT_RETRY_MS + 1);
    vi.stubGlobal('fetch', okFetch());
    const v = await once('ONDS');
    expect(v.failed).toBe(false);
    expect(v.read?.compact).toBe('🔭 ONDS');
  });

  it('NEGATIVE: an expired good read whose re-ask fails keeps its read', async () => {
    vi.stubGlobal('fetch', okFetch());
    await once('ONDS');
    await wait(AT_TTL_MS + 1);
    const f = down(); vi.stubGlobal('fetch', f);
    expect((await once('ONDS')).read?.text).toBe('🔭 ONDS full');
    await once('ONDS');
    expect(f).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE: HTTP 503 / 413 / 422, bad JSON and a synchronous throw are failures, not answers', async () => {
    const stubs = [503, 413, 422].map((status) => vi.fn(async () => ({ ok: false, status, json: async () => ({ items: { X: block('X') } }) }) as unknown as Response));
    const all: ReturnType<typeof vi.fn>[] = [...stubs,
      vi.fn(async () => ({ ok: true, json: async () => { throw new SyntaxError('bad'); } }) as unknown as Response),
      vi.fn(() => { throw new Error('sync'); })];
    for (const f of all) {
      _resetAnalystTargetsCache();
      vi.stubGlobal('fetch', f);
      expect(await once('X')).toEqual({ read: null, loaded: true, failed: true });
    }
  });

  it('NEGATIVE: {}, a list and a malformed block → no read', async () => {
    for (const body of [{}, [], null, { items: [] }, { items: {} }, { items: { X: { state: 'ok' } } }]) {
      _resetAnalystTargetsCache();
      vi.stubGlobal('fetch', answer(body));
      expect((await once('X')).read).toBeNull();
    }
  });

  it("NEGATIVE: '' and whitespace never ask", async () => {
    const f = okFetch(); vi.stubGlobal('fetch', f);
    expect(await once('')).toEqual({ read: null, loaded: false, failed: false });
    await once('   ');
    expect(f).not.toHaveBeenCalled();
  });
});
