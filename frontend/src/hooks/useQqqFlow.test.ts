/* 🚦 useQqqFlow / useQqqFlowLedger (2026-12-07, spec qqqflow rev 2 §3.8 [C3] / §4.4, WP fe-chip).
 * The poll is a setTimeout chain re-armed after EACH response from THAT response's `refresh_s` — the 2nd GET fires
 * after the 1st response's 30 s, the 3rd after the 2nd response's 300 s (a fixed interval fails this). NEGATIVES: a
 * missing / zero / negative / non-finite refresh_s → the fallback; no GET while the page is hidden; aborted on
 * unmount (and nothing after); enabled=false → zero GETs; 404 → null and the chain stops; a network error / ok:false
 * → null and the chain re-arms at the fallback; the ledger GETs only while open. */
import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { QQQ_FLOW_LEDGER_PATH, QQQ_FLOW_READ_PATH, QQQ_FLOW_REFRESH_FALLBACK_S } from '../lib/qqqFlow';
import { qqqFlowNextSec, useQqqFlow, useQqqFlowLedger } from './useQqqFlow';

const body = (refresh_s: unknown, text = 'served chip') => ({ ok: true, state: 'live', refresh_s,
  chip: { mark: '🚦', word: null, tone: 'none', text } });

type Ans = { status?: number; body?: unknown; fail?: boolean };
let queue: Ans[] = [];
let last: Ans = { body: body(30) };
let calls: { url: string; init?: RequestInit }[] = [];
function stubFetch() {
  calls = [];
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL, init?: RequestInit) => {
    calls.push({ url: String(u), init });
    const a = queue.length ? queue.shift()! : last;
    if (a.fail) throw new TypeError('network');
    const status = a.status ?? 200;
    return { ok: status >= 200 && status < 300, status, json: async () => a.body } as unknown as Response;
  }));
}
const reads = () => calls.filter((c) => c.url.endsWith(QQQ_FLOW_READ_PATH));
const flush = () => act(async () => { await vi.advanceTimersByTimeAsync(0); });
const advance = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });

let hidden = false;
function setHidden(h: boolean) {
  hidden = h;
  document.dispatchEvent(new Event('visibilitychange'));
}

beforeEach(() => {
  vi.useFakeTimers();
  queue = [];
  last = { body: body(30) };
  hidden = false;
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden });
  stubFetch();
});
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); hidden = false; });

describe('qqqFlowNextSec', () => {
  it('the served positive refresh_s wins; missing / zero / negative / NaN / text → the fallback', () => {
    expect(qqqFlowNextSec(30)).toBe(30);
    expect(qqqFlowNextSec(300)).toBe(300);
    for (const v of [undefined, null, 0, -5, Number.NaN, Number.POSITIVE_INFINITY, '30']) {
      expect(qqqFlowNextSec(v)).toBe(QQQ_FLOW_REFRESH_FALLBACK_S);
    }
    expect(QQQ_FLOW_REFRESH_FALLBACK_S).toBe(300);
  });
});

describe('useQqqFlow — the served cadence', () => {
  it('2nd GET after the 1st response\'s refresh_s (30), 3rd after the 2nd response\'s (300)', async () => {
    queue = [{ body: body(30, 'first') }, { body: body(300, 'second') }, { body: body(300, 'third') }];
    const { result } = renderHook(() => useQqqFlow(true));
    await flush();
    expect(reads()).toHaveLength(1);
    expect(result.current?.chip.text).toBe('first');
    const init = reads()[0].init!;
    expect(init.credentials).toBe('include');
    expect(init.cache).toBe('no-store');
    await advance(29_999);
    expect(reads()).toHaveLength(1);
    await advance(1);
    expect(reads()).toHaveLength(2);
    expect(result.current?.chip.text).toBe('second');
    await advance(30_000);                                    // a fixed 30 s interval would fire here
    expect(reads()).toHaveLength(2);
    await advance(299_999 - 30_000);
    expect(reads()).toHaveLength(2);
    await advance(1);
    expect(reads()).toHaveLength(3);
    expect(result.current?.chip.text).toBe('third');
  });

  it.each([['missing', undefined], ['zero', 0], ['negative', -12]])('NEGATIVE: %s refresh_s → the 300 s fallback', async (_l, v) => {
    last = { body: body(v) };
    renderHook(() => useQqqFlow(true));
    await flush();
    expect(reads()).toHaveLength(1);
    await advance(QQQ_FLOW_REFRESH_FALLBACK_S * 1000 - 1);
    expect(reads()).toHaveLength(1);
    await advance(1);
    expect(reads()).toHaveLength(2);
  });

  it('NEGATIVE: enabled=false → zero requests, ever', async () => {
    const { result } = renderHook(() => useQqqFlow(false));
    await flush();
    await advance(3_600_000);
    expect(calls).toHaveLength(0);
    expect(result.current).toBeNull();
  });

  it('NEGATIVE: no request while the page is hidden; the due GET runs when it is shown', async () => {
    hidden = true;
    renderHook(() => useQqqFlow(true));
    await flush();
    await advance(600_000);
    expect(reads()).toHaveLength(0);
    await act(async () => { setHidden(false); });
    await flush();
    expect(reads()).toHaveLength(1);
    await act(async () => { setHidden(true); });
    await advance(30_000);                                    // the next GET comes due while hidden → held
    expect(reads()).toHaveLength(1);
    await advance(600_000);
    expect(reads()).toHaveLength(1);
    await act(async () => { setHidden(false); });
    await flush();
    expect(reads()).toHaveLength(2);
  });

  it('NEGATIVE: shown again with nothing due → no extra GET', async () => {
    renderHook(() => useQqqFlow(true));
    await flush();
    await act(async () => { setHidden(true); });
    await act(async () => { setHidden(false); });
    await flush();
    expect(reads()).toHaveLength(1);
  });

  it('aborts on unmount and never GETs again', async () => {
    const { unmount } = renderHook(() => useQqqFlow(true));
    await flush();
    const sig = reads()[0].init!.signal as AbortSignal;
    expect(sig.aborted).toBe(false);
    unmount();
    expect(sig.aborted).toBe(true);
    await advance(3_600_000);
    expect(reads()).toHaveLength(1);
  });

  it('NEGATIVE: 404 → null and the chain stops', async () => {
    last = { status: 404, body: { detail: 'Not Found' } };
    const { result } = renderHook(() => useQqqFlow(true));
    await flush();
    expect(result.current).toBeNull();
    await advance(3_600_000);
    expect(reads()).toHaveLength(1);
  });

  it('NEGATIVE: a network error or ok:false → null, then one retry at the fallback', async () => {
    queue = [{ fail: true }, { body: { ok: false, state: 'error' } }, { body: body(30, 'back') }];
    const { result } = renderHook(() => useQqqFlow(true));
    await flush();
    expect(result.current).toBeNull();
    await advance(QQQ_FLOW_REFRESH_FALLBACK_S * 1000);
    expect(reads()).toHaveLength(2);
    expect(result.current).toBeNull();
    await advance(QQQ_FLOW_REFRESH_FALLBACK_S * 1000);
    expect(reads()).toHaveLength(3);
    expect(result.current?.chip.text).toBe('back');
  });

  it('NEGATIVE: a good read followed by a failure drops to null (no stale words kept)', async () => {
    queue = [{ body: body(30, 'good') }, { status: 500, body: null }];
    const { result } = renderHook(() => useQqqFlow(true));
    await flush();
    expect(result.current?.chip.text).toBe('good');
    await advance(30_000);
    expect(result.current).toBeNull();
  });
});

describe('useQqqFlowLedger — lazy', () => {
  it('NEGATIVE: closed → no request; open → ONE GET; closed again → null and no new GET', async () => {
    last = { body: { ok: true, kind: 'qqq_flow_ledger', lines: ['Primary — served line'] } };
    const { result, rerender } = renderHook(({ open }) => useQqqFlowLedger(open), { initialProps: { open: false } });
    await flush();
    await advance(600_000);
    expect(calls).toHaveLength(0);
    expect(result.current).toBeNull();
    rerender({ open: true });
    await flush();
    expect(calls.map((c) => c.url.endsWith(QQQ_FLOW_LEDGER_PATH))).toEqual([true]);
    expect(result.current?.lines[0]).toBe('Primary — served line');
    rerender({ open: false });
    await flush();
    expect(result.current).toBeNull();
    await advance(600_000);
    expect(calls).toHaveLength(1);
  });
  it('NEGATIVE: ok:false / no lines → null', async () => {
    last = { body: { ok: false } };
    const { result } = renderHook(() => useQqqFlowLedger(true));
    await flush();
    expect(result.current).toBeNull();
  });
});
