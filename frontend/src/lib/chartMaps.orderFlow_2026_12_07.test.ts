/* 🧱 Order Flow in the Chart Maps tab registry and on the page (2026-12-07, orderflow-tab spec rev 2 §3.5, WP-C).
 * Ajay 2026-12-07: "create a new tab for order flow for strategy to pick stock give me the top list of 5 based on most
 * monstrous order book". His calls: Q11 right after 🎬 Replays · owner only (the 👀 Watch gate).
 * The real page, fetch stubbed, the heavy boards stubbed. NEGATIVES: hidden for a loaded non-owner, whose
 * ?tab=order_flow lands on the first tab; not a universe board; not in the Gajjala family; replays still follows Watch. */
import { createElement } from 'react';
import { act, cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const USER = vi.hoisted(() => ({ user: null as null | Record<string, unknown>, loading: true }));
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: USER.user, loading: USER.loading }) }));
vi.mock('./usageTracker', () => ({ trackFeature: vi.fn() }));
vi.mock('../hooks/useMyFeatures', () => ({
  useMyFeatures: () => ({ loaded: true, features: new Set(['chart-maps', 'catalysts']), catalog: [], email: null }),
}));
vi.mock('../components/OrderFlowTab', () => ({ default: () => createElement('div', { 'data-testid': 'of-stub' }) }));
vi.mock('../components/ReplaysBoard', () => ({ default: () => createElement('div', { 'data-testid': 'rp-stub' }) }));
vi.mock('../components/GajjalaWatchBoard', () => ({ default: () => createElement('div', { 'data-testid': 'ggw-stub' }) }));
vi.mock('../components/GajjalaBoard', () => ({ default: () => createElement('div', { 'data-testid': 'gg-stub' }) }));
vi.mock('../components/LukBoard', () => ({ default: () => createElement('div', { 'data-testid': 'luk-stub' }) }));
vi.mock('../components/LongTermBoard', () => ({ default: () => createElement('div', { 'data-testid': 'lt-stub' }) }));

import ChartMaps from '../pages/ChartMaps';
import {
  CM_TABS, DEFAULT_TAB, ENTERABLE_KIND, GG_FAMILY_TABS, TAB_META, isBoardTab, isHiddenTab, isRetiredTab, parseTab,
} from './chartMaps';

const BOARD = { tab: 'zones', count: 0, matched: 0, scanned: 100, tiles: [], disclaimer: 'Study board.' };
let fetchMock: ReturnType<typeof vi.fn>;
beforeEach(() => {
  fetchMock = vi.fn(async (u: RequestInfo | URL) => {
    const url = String(u);
    return { ok: true, json: async () => (url.includes('/chart-maps?') ? BOARD : {}) } as unknown as Response;
  });
  vi.stubGlobal('fetch', fetchMock);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

async function mount(tab: string | null) {
  const r = render(createElement(MemoryRouter, { initialEntries: [tab ? `/chart-maps?tab=${tab}` : '/chart-maps'] },
    createElement(ChartMaps)));
  await act(async () => { await new Promise((res) => setTimeout(res, 20)); });
  return r;
}
const tabKeys = (c: HTMLElement) => Array.from(c.querySelectorAll('.cm-tabs > a'))
  .map((a) => new URLSearchParams(a.getAttribute('href')!.slice(1)).get('tab'));
const selected = (c: HTMLElement) => {
  const a = c.querySelector('.cm-tabs > a[aria-selected="true"]');
  return a ? new URLSearchParams(a.getAttribute('href')!.slice(1)).get('tab') : null;
};
const owner = () => { USER.user = { email: 'x', is_admin: true, is_primary_admin: true }; USER.loading = false; };
const coOwner = () => { USER.user = { email: 'x', is_admin: true, is_primary_admin: false }; USER.loading = false; };

describe('🧱 the registry', () => {
  it('order_flow sits once, right after replays; replays is still right after gajjala_watch', () => {
    expect(CM_TABS.filter((t) => t === 'order_flow')).toHaveLength(1);
    expect(CM_TABS.indexOf('order_flow')).toBe(CM_TABS.indexOf('replays') + 1);
    // RE-PINNED 2026-12-13 — 🅰️ gajjala_aplus between 👀 gajjala_watch and 🎬 replays (Ajay: "Next to Gajjala's watch gajjala A+ and need to sort it by activity again on previous day..", ptag spec §7 #2)
    expect(CM_TABS.indexOf('gajjala_aplus')).toBe(CM_TABS.indexOf('gajjala_watch') + 1);
    expect(CM_TABS.indexOf('replays')).toBe(CM_TABS.indexOf('gajjala_aplus') + 1);
  });

  it('the label is depth_rank.RANK_TAB_LABEL; the blurb carries his ask and the four labels', () => {
    expect(TAB_META.order_flow.label).toBe('\u{1F9F1} Order Flow');
    const b = TAB_META.order_flow.blurb;
    expect(b).toContain('top list of 5 based on most monstrous order book');
    expect(b).toContain('Owner only. \u{1F534} outside Gajjala. UNMEASURED. Not advice.');
    expect(b.toLowerCase()).not.toContain('bounce');
  });

  it('parseTab routes ?tab=order_flow', () => {
    expect(parseTab('order_flow')).toBe('order_flow');
  });

  it('NEGATIVE: not a universe board, not in the Gajjala family, no ENTERABLE_KIND entry', () => {
    expect(isBoardTab('order_flow')).toBe(false);
    expect(GG_FAMILY_TABS).not.toContain('order_flow');
    expect(Object.prototype.hasOwnProperty.call(ENTERABLE_KIND, 'order_flow')).toBe(false);
  });

  it('NEGATIVE: near-miss spellings fall to the default tab', () => {
    for (const raw of ['order-flow', 'orderflow', 'order flow', 'order_flows']) expect(parseTab(raw)).toBe(DEFAULT_TAB);
  });
});

describe('🧱 the tab is the primary owner\'s', () => {
  it('shown for is_primary_admin; ?tab=order_flow mounts the tab', async () => {
    owner();
    const { container, queryByTestId } = await mount('order_flow');
    expect(tabKeys(container)).toContain('order_flow');
    expect(tabKeys(container)).toEqual(CM_TABS.filter((t) => !isRetiredTab(t) && !isHiddenTab(t)));
    expect(selected(container)).toBe('order_flow');
    expect(queryByTestId('of-stub')).not.toBeNull();
  });

  it('NEGATIVE: the board loader never runs for this tab (no /chart-maps? universe read)', async () => {
    owner();
    await mount('order_flow');
    expect(fetchMock.mock.calls.some((c) => String(c[0]).includes('/chart-maps?') && String(c[0]).includes('order_flow'))).toBe(false);
  });

  it('NEGATIVE: hidden for a loaded co-owner; their ?tab=order_flow lands on the first tab', async () => {
    coOwner();
    const { container, queryByTestId } = await mount('order_flow');
    expect(tabKeys(container)).not.toContain('order_flow');
    expect(selected(container)).toBe(DEFAULT_TAB);
    expect(queryByTestId('of-stub')).toBeNull();
  });

  it('NEGATIVE: hidden when /auth/me answered nobody', async () => {
    USER.user = null; USER.loading = false;
    const { container, queryByTestId } = await mount('order_flow');
    expect(tabKeys(container)).not.toContain('order_flow');
    expect(queryByTestId('of-stub')).toBeNull();
  });

  it('NEGATIVE: ?tab=replays does not mount the order-flow tab', async () => {
    owner();
    const { queryByTestId } = await mount('replays');
    expect(queryByTestId('of-stub')).toBeNull();
    expect(queryByTestId('rp-stub')).not.toBeNull();
  });
});
