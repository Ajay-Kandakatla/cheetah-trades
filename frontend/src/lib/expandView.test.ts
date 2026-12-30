/* expandView — the shared ⤢ store (2026-12-29, spec shared-expand rev 2 §3.2, §6.2 B). NEGATIVES: a non-ticker opens
 * nothing; an unknown frame is Daily with no sentence; a frame change is never stored; not the owner → not allowed. */
import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { CurrentUser } from '../hooks/useUser';
import { publishCachedUser } from '../hooks/userCache';
import { TV_INTERVAL } from './tvChart';
import {
  EXPAND_READS, closeExpandView, expandSymbol, expandTfOf, openExpandView, setExpandTf, useExpandAllowed, useExpandOpen,
} from './expandView';

const user = (over: Partial<CurrentUser>) => ({ email: 'someone@example.com', ...over }) as unknown as CurrentUser;

beforeEach(() => { closeExpandView(); publishCachedUser(null); });
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe('the shipped mode', () => {
  it('EXPAND_READS is stored (HIS CALL 1): no price-feed read', () => { expect(EXPAND_READS).toBe('stored'); });
});

describe('expandTfOf', () => {
  it('1 / 5 / 15-minute and daily keys, retired ones included, map without a sentence', () => {
    const want = {
      '1m': ['1m', '1min'], '5m': ['5m', '5m_today', '24h', '5m_live'], '15m': ['15m', '15m_open'], '1D': ['daily', '1D', 'D'],
    } as const;
    for (const [tf, keys] of Object.entries(want)) for (const k of keys) expect(expandTfOf(k), k).toEqual({ tf, note: null });
  });
  it('an hour is an hour only with live reads; stored opens on Daily and says so', () => {
    for (const k of ['60m', '1h']) {
      expect(expandTfOf(k, 'live')).toEqual({ tf: '1h', note: null });
      expect(expandTfOf(k)).toEqual({ tf: '1D', note: 'Opened on Daily: this view has no 60-minute frame.' });
    }
  });
  it('weekly / monthly → Daily plus the sentence, in both modes', () => {
    for (const reads of ['stored', 'live'] as const) for (const k of ['weekly', 'monthly']) {
      expect(expandTfOf(k, reads)).toEqual({ tf: '1D', note: `Opened on Daily: this view has no ${k} frame.` });
    }
  });
  it('every frame key a card can carry is mapped on purpose: same bar size, or a sentence', () => {
    const size: Record<string, string> = { 1: '1m', 5: '5m', 15: '15m', D: '1D' };
    for (const [k, iv] of Object.entries(TV_INTERVAL)) {
      const r = expandTfOf(k);
      if (r.note === null) expect(r.tf, k).toBe(size[iv]);
      else expect(['60', 'W', 'M'], k).toContain(iv);
    }
  });
  it('NEGATIVE: null, undefined, unknown, a prototype name → Daily and no sentence', () => {
    for (const k of [null, undefined, '', '3m', 'constructor', 'toString', 'DAILY']) expect(expandTfOf(k)).toEqual({ tf: '1D', note: null });
    expect(expandTfOf(5 as unknown as string)).toEqual({ tf: '1D', note: null });
  });
});

describe('expandSymbol', () => {
  it('trims and upper-cases; share classes pass', () => {
    expect(expandSymbol(' aapl ')).toBe('AAPL');
    expect(expandSymbol('BRK-B')).toBe('BRK-B');
    expect(expandSymbol('BRK.B')).toBe('BRK.B');
  });
  it('NEGATIVE: an index, a future, a foreign code, a phrase, junk → null', () => {
    for (const s of ['^GSPC', 'ES=F', '7203.T', 'S&P 500', '', '  ', 'ABCDEFGHIJK', null, undefined, 7, {}]) expect(expandSymbol(s)).toBeNull();
  });
});

describe('the store', () => {
  it('open → frame change → close; the sentence goes when he picks a frame', () => {
    const h = renderHook(() => useExpandOpen());
    expect(h.result.current).toBeNull();
    const opener = document.createElement('button');
    act(() => openExpandView({ symbol: 'nvda', tf: 'weekly', from: 'SEPA card', opener }));
    expect(h.result.current).toEqual({ symbol: 'NVDA', tf: '1D', from: 'SEPA card', note: 'Opened on Daily: this view has no weekly frame.', opener });
    act(() => setExpandTf('1D'));
    expect(h.result.current?.note).not.toBeNull();
    act(() => setExpandTf('5m'));
    expect(h.result.current).toMatchObject({ symbol: 'NVDA', tf: '5m', note: null });
    expect(h.result.current?.opener).toBe(opener);
    act(() => closeExpandView());
    expect(h.result.current).toBeNull();
  });
  it('no opener given → null', () => {
    const h = renderHook(() => useExpandOpen());
    act(() => openExpandView({ symbol: 'NVDA', from: 'x' }));
    expect(h.result.current).toEqual({ symbol: 'NVDA', tf: '1D', from: 'x', note: null, opener: null });
  });
  it('2026-12-30, from an alert: `alert` rides this open only and survives a frame change; its sentence goes with the frame', () => {
    const h = renderHook(() => useExpandOpen());
    act(() => openExpandView({ symbol: 'NVDA', tf: 'daily', from: 'alert:price_alert', alert: true, note: 'why Daily' }));
    expect(h.result.current).toEqual({ symbol: 'NVDA', tf: '1D', from: 'alert:price_alert', note: 'why Daily', opener: null, alert: true });
    act(() => setExpandTf('5m'));
    expect(h.result.current).toEqual({ symbol: 'NVDA', tf: '5m', from: 'alert:price_alert', note: null, opener: null, alert: true });
    act(() => openExpandView({ symbol: 'NVDA', from: 'x' }));
    expect(h.result.current).not.toHaveProperty('alert');
  });
  it('NEGATIVE: the frame\'s own sentence wins over the caller\'s; anything but `true` is not an alert open', () => {
    const h = renderHook(() => useExpandOpen());
    act(() => openExpandView({ symbol: 'NVDA', tf: 'weekly', from: 'x', note: 'mine' }));
    expect(h.result.current?.note).toBe('Opened on Daily: this view has no weekly frame.');
    for (const alert of [false, undefined, 'true', 1]) {
      act(() => openExpandView({ symbol: 'NVDA', from: 'x', alert: alert as boolean, note: '' }));
      expect(h.result.current).toEqual({ symbol: 'NVDA', tf: '1D', from: 'x', note: null, opener: null });
    }
  });
  it('NEGATIVE: a bad ticker opens nothing and leaves an open view alone; a frame with nothing open does nothing', () => {
    const h = renderHook(() => useExpandOpen());
    act(() => { openExpandView({ symbol: '^GSPC', from: 'x' }); setExpandTf('5m'); });
    expect(h.result.current).toBeNull();
    act(() => openExpandView({ symbol: 'NVDA', from: 'x' }));
    act(() => openExpandView({ symbol: 'ES=F', from: 'x' }));
    expect(h.result.current?.symbol).toBe('NVDA');
  });
  it('NEGATIVE: opening and changing the frame writes no storage and asks nothing (tvc.tf is one value for every card)', () => {
    const set = vi.fn();
    vi.stubGlobal('localStorage', { getItem: () => '5m', setItem: set, removeItem: set, clear: set, key: () => null, length: 0 });
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    act(() => { openExpandView({ symbol: 'NVDA', tf: 'daily', from: 'x' }); setExpandTf('15m'); closeExpandView(); });
    expect(set).not.toHaveBeenCalled();
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe('useExpandAllowed', () => {
  it('false before /auth/me, true once the owner lands, with no reload and no request', () => {
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    const h = renderHook(() => useExpandAllowed());
    expect(h.result.current).toBe(false);
    act(() => publishCachedUser(user({ is_primary_admin: true })));
    expect(h.result.current).toBe(true);
    act(() => publishCachedUser(null));
    expect(h.result.current).toBe(false);
    expect(fetchMock).not.toHaveBeenCalled();
  });
  it('NEGATIVE: another user, an admin who is not the owner, a non-boolean flag → false', () => {
    const h = renderHook(() => useExpandAllowed());
    for (const over of [{}, { is_admin: true }, { is_primary_admin: false }, { is_primary_admin: 'true' }]) {
      act(() => publishCachedUser(user(over as Partial<CurrentUser>)));
      expect(h.result.current).toBe(false);
    }
  });
});
