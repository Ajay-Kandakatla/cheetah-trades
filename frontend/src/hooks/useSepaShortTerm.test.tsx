/* 📐 SEPA Short Term — the reads (spec v2.1 §3, §7 WP-5). Negative cases marked N. */
import { act, cleanup, render, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import FX from '../components/__fixtures__/sst_2026_12_24.json';
import { SST_WARM_MAX_TRIES, SST_WARM_RETRY_MS, _resetSstDeals, sstUrl, useSepaShortTerm, useSstDeals } from './useSepaShortTerm';
import { SST_DEALS_PATH, SST_PATH } from '../lib/sepaShortTerm';

let fetchSpy: ReturnType<typeof vi.fn>;
let dealsBody: unknown = FX.deals;
let dealsStatus = 200;
let view: () => unknown = () => FX.correction;
const flush = () => act(async () => { for (let i = 0; i < 4; i++) await new Promise((r) => setTimeout(r, 0)); });

beforeEach(() => {
  _resetSstDeals();
  dealsBody = FX.deals;
  dealsStatus = 200;
  view = () => FX.correction;
  fetchSpy = vi.fn(async (u: string) => {
    const p = String(u).split('?')[0];
    if (p.endsWith(SST_DEALS_PATH)) return { ok: dealsStatus < 400, status: dealsStatus, json: async () => dealsBody } as unknown as Response;
    if (p.endsWith(SST_PATH)) return { ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(view())) } as unknown as Response;
    return { ok: true, status: 200, json: async () => null } as unknown as Response;
  });
  vi.stubGlobal('fetch', fetchSpy);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.useRealTimers(); _resetSstDeals(); });

const dealCalls = () => fetchSpy.mock.calls.filter((c) => String(c[0]).endsWith(SST_DEALS_PATH)).length;

describe('useSstDeals — the strict cards\' chip', () => {
  it('ONE read per page load, shared by every card; the map holds only chip records', async () => {
    let seen: Map<string, unknown> = new Map();
    function Card() { const m = useSstDeals(); seen = m; return null; }
    render(<><Card /><Card /><Card /></>);
    await flush();
    expect(dealCalls()).toBe(1);
    expect(seen.has('BRZE')).toBe(true);
    expect(seen.has('AAPL')).toBe(false);
  });
  it('N: a failed deals read gives no chip and breaks nothing', async () => {
    dealsStatus = 500;
    const { result } = renderHook(() => useSstDeals());
    await flush();
    expect(result.current.size).toBe(0);
  });
});

describe('useSepaShortTerm', () => {
  it('the switches ride the query string', () => {
    expect(sstUrl({ F1: false })).toMatch(/\/sepa\/short-term\?F1=false$/);
    expect(sstUrl({})).toMatch(/\/sepa\/short-term$/);
  });
  it('N: a list that never finishes building ends as an error, not a spinner forever and not an empty list', async () => {
    view = () => ({ state: 'warming', header: 'H', sections: null });
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { result } = renderHook(() => useSepaShortTerm({}));
    await flush();
    expect(result.current.phase).toBe('warming');
    for (let i = 0; i < SST_WARM_MAX_TRIES; i++) {
      await act(async () => { vi.advanceTimersByTime(SST_WARM_RETRY_MS); });
      await flush();
    }
    expect(result.current.phase).toBe('error');
    expect(result.current.reply).toBeNull();
    const n = fetchSpy.mock.calls.length;
    await act(async () => { vi.advanceTimersByTime(SST_WARM_RETRY_MS * 3); });
    expect(fetchSpy.mock.calls.length).toBe(n);
  });
});
