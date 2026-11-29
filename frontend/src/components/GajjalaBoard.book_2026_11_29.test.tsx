import '../test/ggCardWatchOff';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import hand from './__fixtures__/gajjala_board_2026_10_13.json';
import watchFixture from './__fixtures__/gajjala_watch_board_2026_11_15.json';
import { GGC_PATH, GGC_STRETCH_ORDER } from '../lib/gajjalaCardView';

/* 📖 2026-11-29 (spec l2book §3.13, WP fe-wire) — Ajay: "Do we have any live order book to render something like this",
 * "2", then "Let's do IBKR with API please".
 * The board passes ONE prop down: book={user?.is_primary_admin === true} on the 🚩 / 🧪 card ⤢ (<GgCardView>). The order
 * book is owner-only (IBKR depth licensing: one non-professional subscriber), so the PRIMARY admin sees the 📖 Book toggle
 * and nobody else does. The REAL board, GgCardView, GgwStretch and DepthBookSlot; PatternChart is mocked (the
 * card_view.test.tsx pattern). 🔴 outside Gajjala's playbook; DISPLAY ONLY; UNMEASURED.
 * NEGATIVES: a co-owner (is_admin, not primary), a normal user and a signed-out read get NO 📖 toggle and no depth
 * request; the owner gets no depth request until the toggle is clicked. */

let userRet: any = null;
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: userRet, loading: false }) }));
vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
vi.mock('../lib/ggwFrames', async (orig) => (await import('../test/ggcFramesLegacy')).ggcFramesLegacy(orig));
vi.mock('./PatternChart', async (importOriginal) => {
  const m: any = await importOriginal();
  return {
    ...m,
    PatternChart: (props: any) => (props.chartOnly
      ? <div data-testid="frame-chart" data-bars={props.tile.bars.length} />
      : <div data-testid={`chart-${props.tile.symbol}`} onClick={() => props.onOpenView?.(props.tile.symbol)} />),
  };
});
vi.mock('./GrowthChip', () => ({ GrowthChip: () => <span /> }));
vi.mock('./ShortInterestChip', () => ({ ShortInterestChip: () => <span /> }));
vi.mock('./ExplosiveChip', () => ({ ExplosiveChip: () => <span /> }));
vi.mock('./EnterableChip', () => ({ EnterableChip: () => <span /> }));
vi.mock('./RulesInfo', () => ({ RulesInfo: () => <span /> }));
vi.mock('../hooks/useBounceRoom', () => ({
  useBounceRoom: () => ({ map: new Map(), payload: null, loading: false, error: null, pending: 0 }),
}));

import GajjalaBoard from './GajjalaBoard';

const HAND: Record<string, any> = (hand as any).boards;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const START = Date.UTC(2026, 10, 13, 9, 0, 0) / 1000;
const SRC_TF: Record<string, string> = { '15m': '3m', '5m': '5m', '1m': '1m' };
const SRC_MIN: Record<string, number> = { '15m': 3, '5m': 5, '1m': 1 };
function frame(sym: string, tf: string) {
  const f = clone((watchFixture as any).rows[0].frames.find((x: any) => x.tf === SRC_TF[tf]));
  f.tf = tf; f.tile.symbol = sym; f.tile.href = ''; f.tile.lines = []; f.tile.bands = []; f.tile.markers = [];
  f.axis.start_epoch = START; f.axis.frame_min = SRC_MIN[tf];
  f.ema_tail = null; f.as_of_et = '10:30'; f.stale = false; f.empty_text = null;
  return f;
}
const payload = (sym: string) => ({
  state: 'ok', symbol: sym, session: '2026-11-13', is_today: true, in_window: true, as_of_et: '10:30', stale: false,
  text: null, frames: GGC_STRETCH_ORDER.map((tf) => frame(sym, tf)),
});
const fetchMock = vi.fn(async (url: string) => {
  const u = new URL(String(url), 'http://x');
  if (u.pathname.startsWith(GGC_PATH + '/')) {
    const sym = decodeURIComponent(u.pathname.slice(GGC_PATH.length + 1));
    return { ok: true, status: 200, json: async () => payload(sym) };
  }
  if (/\/chart-maps\/gajjala(-1m|-audited)?$/.test(u.pathname)) {
    return { ok: true, status: 200, json: async () => clone(HAND[u.searchParams.get('sub') || 'bull_flag'] || HAND.bull_flag) };
  }
  return { ok: true, status: 200, json: async () => ({}) };
});
const depthCalls = () => fetchMock.mock.calls.filter(([u]) => String(u).includes('/orderflow/depth'));

const BASE = { email: 'u@x', display_name: 'u', given_name: null, picture: null, is_default_user: false };
const OWNER = { ...BASE, is_admin: true, is_primary_admin: true };
const CO_OWNER = { ...BASE, is_admin: true, is_primary_admin: false };
const NORMAL = { ...BASE, is_admin: false };

type V = 'gajjala' | 'gajjala_audited';
const mountOpen = async (variant: V) => {
  const r = render(
    <MemoryRouter initialEntries={['/chart-maps?tab=gajjala&sub=bull_flag']}>
      <GajjalaBoard variant={variant} />
    </MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.gg-board')?.getAttribute('data-state')).toBe('loaded'));
  fireEvent.click(await screen.findByTestId('chart-PFAI'));
  await screen.findByTestId('ggw-stretch-tile-PFAI');
  await waitFor(() => expect(screen.getAllByTestId('frame-chart').length).toBeGreaterThan(0));
  return r;
};

beforeEach(() => {
  fetchMock.mockClear();
  userRet = null;
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('EventSource', class {});
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); document.body.style.overflow = ''; });

describe.each([['gajjala'], ['gajjala_audited']] as Array<[V]>)('📖 Book on the %s card ⤢ — owner-only', (variant) => {
  it('the primary admin sees the 📖 Book toggle; no depth request until it is clicked', async () => {
    userRet = OWNER;
    await mountOpen(variant);
    await waitFor(() => expect(screen.queryByTestId('depth-btn-PFAI')).not.toBeNull());
    expect(depthCalls()).toHaveLength(0);
  });

  it('NEGATIVE: a co-owner (is_admin, not primary) gets NO 📖 toggle and no depth request', async () => {
    userRet = CO_OWNER;
    await mountOpen(variant);
    expect(screen.queryByTestId('depth-btn-PFAI')).toBeNull();
    expect(document.querySelector('.depth-btn')).toBeNull();
    expect(depthCalls()).toHaveLength(0);
  });

  it('NEGATIVE: a normal user gets NO 📖 toggle and no depth request', async () => {
    userRet = NORMAL;
    await mountOpen(variant);
    expect(screen.queryByTestId('depth-btn-PFAI')).toBeNull();
    expect(depthCalls()).toHaveLength(0);
  });

  it('NEGATIVE: no user read (signed out / /auth/me failed) gets NO 📖 toggle', async () => {
    userRet = null;
    await mountOpen(variant);
    expect(screen.queryByTestId('depth-btn-PFAI')).toBeNull();
    expect(depthCalls()).toHaveLength(0);
  });
});
