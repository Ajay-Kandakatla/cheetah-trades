/* ⓘ The guide button on Gajjala's own two ⤢ views (2026-12-29, spec shared-expand rev 2 §3.8, package E): 🚩 cards and the old
 * 👀 board. NEGATIVES: anyone but the owner sees today's ⤢; no profile drawn → no profile words; opening it asks nothing. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import hand from './__fixtures__/gajjala_board_2026_10_13.json';
import watch from './__fixtures__/gajjala_watch_board_2026_11_23.json';
import { publishCachedUser } from '../hooks/userCache';
import { EXPAND_GUIDE_HOUSE_TAIL } from '../lib/expandGuide';
import { GGC_WATCH_LS } from '../lib/gajjalaCardView';
import { GGW_VPROFILE_KEY } from '../lib/ggwVProfile';
import { resetTvcStoreForTests, TVC_CHART_KEY, TvcScopeContext } from '../lib/tvcStore';

let user: any = null;
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user, loading: false }) }));
vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
vi.mock('./TvcChart', () => ({ default: () => <div data-testid="tv-chart" /> }));
vi.mock('./PatternChart', async (orig) => ({
  ...(await orig<object>()),
  PatternChart: (p: any) => <div data-testid={p.chartOnly ? 'frame-chart' : `chart-${p.tile.symbol}`} onClick={() => p.onOpenView?.(p.tile.symbol)} />,
}));

import GajjalaBoard from './GajjalaBoard';
import GajjalaWatchBoard from './GajjalaWatchBoard';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const VP = {
  rows: [[5, 6, 900, 300]], poc_i: 0, val_i: 0, vah_i: 0, poc: 5.5, val: 5, vah: 6, lo: 5, hi: 6, buy: 900, sell: 300, delta: 600, bars: 9,
  from_et: null, to_et: '2026-11-20 10:59', prev_session: null, prev_missing: false, px_dp: 2, method: 'm', as_of: '11:00', stale: false,
  title: 'SERVED TITLE', row_text: null, poc_text: null, off_text: {},
};
const board = () => { const b: any = clone(watch); b.rows.find((r: any) => r.symbol === 'ZONE').vprofile = VP; return b; };
const fetchMock = vi.fn(async (url: string) => {
  const p = new URL(String(url), 'http://x').pathname;
  const body = p.endsWith('/chart-maps/gajjala') ? (hand as any).boards.bull_flag : p.endsWith('/chart-maps/gajjala-watch') ? board() : {};
  return { ok: true, status: 200, json: async () => clone(body) } as unknown as Response;
});
const settle = () => act(async () => { for (let i = 0; i < 12; i += 1) await new Promise<void>((r) => { (globalThis as any).setImmediate(r); }); });
const show = async (el: JSX.Element, tv: boolean) => {
  render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala&sub=bull_flag']}>
    <TvcScopeContext.Provider value={{ on: tv, watch: false, owner: true }}>{el}</TvcScopeContext.Provider></MemoryRouter>);
  await settle();
};
const macd = () => { fireEvent.click(screen.getByTestId('expand-guide-btn')); return screen.getByTestId('expand-guide-macd').textContent!; };
let mem: Map<string, string>;
const scroll = (Element.prototype as any).scrollIntoView;
beforeEach(() => {
  mem = new Map([[GGC_WATCH_LS, '0']]); user = { email: 'u@x', is_admin: true, is_primary_admin: true };
  vi.stubGlobal('localStorage', { getItem: (k: string) => mem.get(k) ?? null, setItem: (k: string, v: string) => { mem.set(k, String(v)); }, removeItem: (k: string) => { mem.delete(k); } });
  vi.stubGlobal('fetch', fetchMock); vi.stubGlobal('EventSource', class {}); vi.stubGlobal('IntersectionObserver', undefined);
  (Element.prototype as any).scrollIntoView = () => {};
  vi.spyOn(window, 'scrollBy').mockImplementation(() => {});
  resetTvcStoreForTests(); publishCachedUser(user);
});
afterEach(() => { cleanup(); publishCachedUser(null); vi.unstubAllGlobals(); vi.restoreAllMocks(); resetTvcStoreForTests(); (Element.prototype as any).scrollIntoView = scroll; });

describe('🚩 card ⤢', () => {
  const open = async (tv: boolean) => {
    await show(<GajjalaBoard />, tv);
    fireEvent.click(screen.getByTestId('chart-PFAI')); await settle();
    expect(screen.getByTestId('ggw-stretch')).toBeTruthy();
  };
  it.each([[true, false], [false, true]])('TV %s → the House sentence %s; opening it asks nothing', async (tv, tail) => {
    await open(tv);
    const n = fetchMock.mock.calls.length;
    expect(macd().endsWith(EXPAND_GUIDE_HOUSE_TAIL)).toBe(tail);
    expect(screen.queryByTestId('expand-guide-served')).toBeNull();
    expect(fetchMock.mock.calls).toHaveLength(n);
  });
  it.each([null, { email: 'u@x', is_admin: true, is_primary_admin: false }])('NEGATIVE %j → no guide button', async (u) => {
    user = u; publishCachedUser(u as any);
    await open(false);
    expect(screen.queryByTestId('expand-guide-btn')).toBeNull();
  });
});

describe('old 👀 board ⤢', () => {
  const open = async () => { await show(<GajjalaWatchBoard />, true); fireEvent.click(screen.getByTestId('ggw-stretch-btn-ZONE')); await settle(); };
  it('the served profile words while 📊 is on; House picked → the House sentence', async () => {
    mem.set(TVC_CHART_KEY, JSON.stringify('house')); resetTvcStoreForTests();
    await open();
    expect(macd().endsWith(EXPAND_GUIDE_HOUSE_TAIL)).toBe(true);
    expect(screen.getByTestId('expand-guide-served').textContent).toBe('SERVED TITLE');
  });
  it('NEGATIVE 📊 off → no profile words', async () => {
    mem.set(GGW_VPROFILE_KEY, '0');
    await open();
    expect(macd().endsWith(EXPAND_GUIDE_HOUSE_TAIL)).toBe(false);
    expect(screen.queryByTestId('expand-guide-served')).toBeNull();
  });
});
