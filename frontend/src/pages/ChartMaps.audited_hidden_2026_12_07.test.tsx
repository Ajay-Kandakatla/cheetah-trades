/* 🙈 The 🧪 Gajjala · Audited tab leaves the strip (2026-12-07, spec tvdefault rev 2 §3.9 / §4.4, fe-page). Ajay 2026-12-07:
 * "Also make it available on all Gajjals tabs and hide the gajjals audited tab.. Not using it". Hide, not delete: the strip
 * drops it (isHiddenTab, a second list beside the retired one), ?tab=gajjala_audited still mounts its board on the same
 * read path. The real page, fetch stubbed, the heavy boards stubbed (the ChartMaps.retired_1m.test.tsx harness).
 * NEGATIVES throughout. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

const USER = vi.hoisted(() => ({ user: null as null | Record<string, unknown>, loading: true }));
const GG = vi.hoisted(() => ({ variants: [] as (string | undefined)[] }));
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: USER.user, loading: USER.loading }) }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: vi.fn() }));
vi.mock('../hooks/useMyFeatures', () => ({
  useMyFeatures: () => ({ loaded: true, features: new Set(['chart-maps', 'catalysts']), catalog: [], email: null }),
}));
vi.mock('../components/GajjalaWatchBoard', () => ({ default: () => <div data-testid="ggw-stub" /> }));
vi.mock('../components/GajjalaBoard', () => ({
  default: (p: { variant?: string }) => { GG.variants.push(p.variant); return <div data-testid="gg-stub" data-variant={p.variant ?? ''} />; },
}));
vi.mock('../components/LukBoard', () => ({ default: () => <div data-testid="luk-stub" /> }));
vi.mock('../components/LongTermBoard', () => ({ default: () => <div data-testid="lt-stub" /> }));

import ChartMaps from './ChartMaps';
import { CM_TABS, TAB_META } from '../lib/chartMaps';
import { ggBase } from '../components/ggVariant';

const BOARD = { tab: 'zones', count: 0, matched: 0, scanned: 100, tiles: [], disclaimer: 'Study board.' };
beforeEach(() => {
  GG.variants = [];
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL) => {
    const url = String(u);
    return { ok: true, json: async () => (url.includes('/chart-maps?') ? BOARD : {}) } as unknown as Response;
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

async function mount(tab: string | null) {
  const r = render(
    <MemoryRouter initialEntries={[tab ? `/chart-maps?tab=${tab}` : '/chart-maps']}><ChartMaps /></MemoryRouter>);
  await act(async () => { await new Promise((res) => setTimeout(res, 20)); });
  return r;
}
const anchors = (c: HTMLElement) => Array.from(c.querySelectorAll('.cm-tabs > a'));
const tabKeys = (c: HTMLElement) => anchors(c).map((a) => new URLSearchParams(a.getAttribute('href')!.slice(1)).get('tab'));
const tabTexts = (c: HTMLElement) => anchors(c).map((a) => (a.textContent || '').trim());
const owner = () => { USER.user = { email: 'x', is_admin: true, is_primary_admin: true }; USER.loading = false; };
const coOwner = () => { USER.user = { email: 'x', is_admin: true, is_primary_admin: false }; USER.loading = false; };
const loading = () => { USER.user = null; USER.loading = true; };
const noAudited = (c: HTMLElement) => {
  expect(tabKeys(c)).not.toContain('gajjala_audited');
  expect(tabTexts(c).some((t) => t.includes(TAB_META.gajjala_audited.label))).toBe(false);
};

describe('🙈 the strip has no 🧪 Audited tab (2026-12-07)', () => {
  it('owner: no Audited tab; the strip = CM_TABS minus the retired 1-min page minus Audited, same order', async () => {
    owner();
    const { container } = await mount(null);
    noAudited(container);
    expect(tabKeys(container)).toEqual(CM_TABS.filter((t) => t !== 'gajjala_1m' && t !== 'gajjala_audited' && t !== 'short_term_cross'));
    expect(tabKeys(container)).toEqual(expect.arrayContaining(['gajjala', 'gajjala_watch']));
  });
  it('a loaded non-owner: no Audited tab (and no Watch / Replays, the existing rule)', async () => {
    coOwner();
    const { container } = await mount(null);
    noAudited(container);
    expect(tabKeys(container)).toEqual(CM_TABS.filter((t) => !['gajjala_1m', 'gajjala_audited', 'short_term_cross', 'gajjala_watch', 'replays', 'order_flow', 'gajjala_aplus', 'stockfessor', 'research_watch'].includes(t)));   // RE-PINNED 2026-12-28: 🔬 research_watch owner-only (research-watch spec §4) · RE-PINNED 2026-12-13: 🎓 Stock Fessor owner-only (stockfessor spec §3.8) · RE-PINNED 2026-12-13: 🅰️ Gajjala's A+ is owner-only too (ptag spec §3.3); 2026-12-07: 🧱 Order Flow is owner-only too (orderflow-tab spec §3.5)
  });
  it('while /auth/me loads: no Audited tab', async () => {
    loading();
    const { container } = await mount(null);
    noAudited(container);
    expect(tabKeys(container)).toContain('gajjala_watch');   // permissive while loading, unchanged
  });
  it('NEGATIVE: the other strip tabs are the same list in the same order, minus exactly one', async () => {
    owner();
    const { container } = await mount(null);
    const before = CM_TABS.filter((t) => t !== 'gajjala_1m' && t !== 'short_term_cross');   // the strip before 2026-12-07
    const now = tabKeys(container);
    expect(now).toHaveLength(before.length - 1);
    expect(before.filter((t) => t !== 'gajjala_audited')).toEqual(now);
  });
});

describe('🙈 ?tab=gajjala_audited still routes', () => {
  it('owner: the deep link mounts the audited board, though the strip has no tab for it', async () => {
    owner();
    const { container, queryByTestId } = await mount('gajjala_audited');
    expect(queryByTestId('gg-stub')).not.toBeNull();
    expect(queryByTestId('gg-stub')!.getAttribute('data-variant')).toBe('gajjala_audited');
    noAudited(container);
    expect(container.querySelector('.cm-tabs > a[aria-selected="true"]')).toBeNull();
  });
  it('NEGATIVE: the board\'s read path for the deep link is unchanged (/chart-maps/gajjala-audited)', async () => {
    owner();
    await mount('gajjala_audited');
    expect(GG.variants.length).toBeGreaterThan(0);
    expect(GG.variants.every((v) => v === 'gajjala_audited')).toBe(true);
    expect(ggBase(GG.variants[0])).toBe('/chart-maps/gajjala-audited');
  });
  it('a loaded non-owner\'s deep link mounts it too (hidden is not owner-gated)', async () => {
    coOwner();
    const { queryByTestId } = await mount('gajjala_audited');
    expect(queryByTestId('gg-stub')!.getAttribute('data-variant')).toBe('gajjala_audited');
  });
  it('NEGATIVE: the 1-min page is still hidden AND still routable', async () => {
    owner();
    const { container, queryByTestId } = await mount('gajjala_1m');
    expect(tabKeys(container)).not.toContain('gajjala_1m');
    expect(queryByTestId('gg-stub')!.getAttribute('data-variant')).toBe('gajjala_1m');
  });
  it('NEGATIVE: ?tab=gajjala still mounts the 🚩 board with no variant, and its tab is selected', async () => {
    owner();
    const { container, queryByTestId } = await mount('gajjala');
    expect(queryByTestId('gg-stub')!.getAttribute('data-variant')).toBe('');
    const sel = container.querySelector('.cm-tabs > a[aria-selected="true"]');
    expect(new URLSearchParams(sel!.getAttribute('href')!.slice(1)).get('tab')).toBe('gajjala');
  });
});
