/* 🅰️ Gajjala's A+ on the Chart Maps page (2026-12-13, ptag spec §3.3 / §4.3 WP fe-page). Ajay: "Can you add an A+ page in
 * Gajjalas like SI.." · "Next to Gajjala's watch gajjala A+ and need to sort it by activity again on previous day..".
 * The tab is his alone (the 👀 Watch gate): offered to the primary owner and while /auth/me loads, hidden from a loaded
 * non-owner whose ?tab=gajjala_aplus lands on the first tab with no board mounted. The tab mounts GajjalaBoard locked to
 * the past_aplus sub, keyed apart from the 🚩 board. The real page, fetch stubbed, the heavy boards stubbed (the board stub
 * records its props). NEGATIVES throughout. UNMEASURED. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

const USER = vi.hoisted(() => ({ user: null as null | Record<string, unknown>, loading: true }));
const BOARDS = vi.hoisted(() => ({ props: [] as Array<Record<string, unknown>> }));
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: USER.user, loading: USER.loading }) }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: vi.fn() }));
vi.mock('../hooks/useMyFeatures', () => ({
  useMyFeatures: () => ({ loaded: true, features: new Set(['chart-maps', 'catalysts']), catalog: [], email: null }),
}));
vi.mock('../components/ReplaysBoard', () => ({ default: () => <div data-testid="rp-stub" /> }));
vi.mock('../components/GajjalaWatchBoard', () => ({ default: () => <div data-testid="ggw-stub" /> }));
vi.mock('../components/GajjalaBoard', async () => {
  /* The stub prints what GgHeadPageContext carries (the real board prints it first inside its closed ⓘ header fold). */
  const { useContext } = await import('react');
  const { GgHeadPageContext } = await import('../components/GgFold');
  return {
    default: (p: Record<string, unknown>) => {
      BOARDS.props.push(p);
      const head = useContext(GgHeadPageContext);
      return (
        <div data-testid="gg-stub" data-lock={String(p.lockSub ?? '')} data-variant={String(p.variant ?? '')}>
          {head ? <div data-testid="gg-stub-head">{head}</div> : null}
        </div>
      );
    },
  };
});
vi.mock('../components/HotSectors', () => ({ default: () => <div data-testid="hot-stub" /> }));
vi.mock('../components/LukBoard', () => ({ default: () => <div data-testid="luk-stub" /> }));
vi.mock('../components/LongTermBoard', () => ({ default: () => <div data-testid="lt-stub" /> }));

import ChartMaps from './ChartMaps';
import { CM_TABS, DEFAULT_TAB } from '../lib/chartMaps';

const BOARD = { tab: 'zones', count: 0, matched: 0, scanned: 100, tiles: [], disclaimer: 'Study board.' };
const fetchMock = vi.fn(async (u: RequestInfo | URL) => {
  const url = String(u);
  return { ok: true, json: async () => (url.includes('/chart-maps?') ? BOARD : {}) } as unknown as Response;
});
beforeEach(() => {
  BOARDS.props = [];
  fetchMock.mockClear();
  vi.stubGlobal('fetch', fetchMock);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

async function mount(tab: string | null) {
  const r = render(
    <MemoryRouter initialEntries={[tab ? `/chart-maps?tab=${tab}` : '/chart-maps']}><ChartMaps /></MemoryRouter>);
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

describe('🅰️ the tab is the primary owner\'s', () => {
  it('shown right after 👀 Watch; ?tab=gajjala_aplus mounts GajjalaBoard locked to past_aplus (variant gajjala)', async () => {
    owner();
    const { container, getByTestId } = await mount('gajjala_aplus');
    const keys = tabKeys(container);
    expect(keys).toContain('gajjala_aplus');
    expect(keys[keys.indexOf('gajjala_aplus') - 1]).toBe('gajjala_watch');
    expect(selected(container)).toBe('gajjala_aplus');
    const b = getByTestId('gg-stub');
    expect(b.getAttribute('data-lock')).toBe('past_aplus');
    expect(b.getAttribute('data-variant')).toBe('gajjala');
    expect(container.querySelector('.cm-page')!.className).toContain('cm-page--wide');
  });

  it('shown while /auth/me loads — a deep link never bounces', async () => {
    USER.user = null; USER.loading = true;
    const { container, getByTestId } = await mount('gajjala_aplus');
    expect(tabKeys(container)).toContain('gajjala_aplus');
    expect(getByTestId('gg-stub').getAttribute('data-lock')).toBe('past_aplus');
  });

  it('NEGATIVE: the 🚩 tab mounts the board WITHOUT a lock', async () => {
    owner();
    const { getByTestId } = await mount('gajjala');
    expect(getByTestId('gg-stub').getAttribute('data-lock')).toBe('');
    expect(BOARDS.props.every((p) => p.lockSub === undefined)).toBe(true);
  });

  it('NEGATIVE: hidden for a loaded co-owner; their ?tab=gajjala_aplus lands on the first tab, no board mounted, no board GET', async () => {
    coOwner();
    const { container, queryByTestId } = await mount('gajjala_aplus');
    expect(tabKeys(container)).not.toContain('gajjala_aplus');
    expect(selected(container)).toBe(DEFAULT_TAB);
    expect(queryByTestId('gg-stub')).toBeNull();
    expect(BOARDS.props.some((p) => p.lockSub === 'past_aplus')).toBe(false);
    expect(fetchMock.mock.calls.map(([u]) => String(u)).some((u) => u.includes('sub=past_aplus'))).toBe(false);
  });

  it('NEGATIVE: hidden when /auth/me answered nobody', async () => {
    USER.user = null; USER.loading = false;
    const { container, queryByTestId } = await mount('gajjala_aplus');
    expect(tabKeys(container)).not.toContain('gajjala_aplus');
    expect(queryByTestId('gg-stub')).toBeNull();
  });

  it('NEGATIVE: the tab is in CM_TABS once (no second slot)', () => {
    expect(CM_TABS.filter((t) => t === 'gajjala_aplus')).toHaveLength(1);
  });
});

describe('🅰️ the source keeps the pinned owner chain and keys the board', () => {
  it('the contract-pinned substring is intact, the new filter is appended, the mount carries key="gajjala_aplus"', async () => {
    const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const fs: any = mod?.default || mod;
    const root = (globalThis as any).process?.cwd?.() || '.';
    const src: string = fs.readFileSync(`${root}/src/pages/ChartMaps.tsx`, 'utf8');
    expect(src).toContain("tabsByFeature.filter((t) => t !== 'gajjala_watch' && t !== 'replays')");
    expect(src).toContain(".filter((t) => t !== 'gajjala_aplus')");
    expect(src).toMatch(/<GajjalaBoard key="gajjala_aplus" variant="gajjala" lockSub=\{GG_PAST_APLUS_SUB\} \/>/);
  });
});

/* 🅰️ 2026-12-13 refix — the A+ landing matches 🚩 (standing "no explanations on landing" rule, 2026-11-24): for the owner
 * (and while /auth/me loads) the 🔥 strip is hidden and the tab blurb rides the board's ⓘ header fold (GgHeadPageContext)
 * instead of printing above the board. The 📅 runners strip stays 🚩 only. */
describe('🅰️ the landing is decluttered like 🚩', () => {
  const blurbOutsideBoard = (c: HTMLElement) => Array.from(c.querySelectorAll('[data-testid="cm-blurb"]'))
    .filter((el) => !el.closest('[data-testid="gg-stub"]'));

  it('owner on ?tab=gajjala_aplus: 🔥 hidden (still mounted), no blurb above the board, the blurb rides the board fold', async () => {
    owner();
    const { container, getByTestId, queryByTestId } = await mount('gajjala_aplus');
    expect(getByTestId('cm-hot-wrap').hidden).toBe(true);
    expect(queryByTestId('hot-stub')).not.toBeNull();
    expect(blurbOutsideBoard(container)).toHaveLength(0);
    const head = getByTestId('gg-stub-head');
    expect(head.querySelector('[data-testid="cm-blurb"]')).not.toBeNull();
    expect(container.querySelectorAll('[data-testid="cm-blurb"]')).toHaveLength(1);
  });

  it('while /auth/me loads on ?tab=gajjala_aplus: 🔥 hidden, the blurb in the fold', async () => {
    USER.user = null; USER.loading = true;
    const { container, getByTestId } = await mount('gajjala_aplus');
    expect(getByTestId('cm-hot-wrap').hidden).toBe(true);
    expect(blurbOutsideBoard(container)).toHaveLength(0);
    expect(getByTestId('gg-stub-head').querySelector('[data-testid="cm-blurb"]')).not.toBeNull();
  });

  it('NEGATIVE: the 📅 runners strip stays 🚩 only — none on the A+ page', async () => {
    owner();
    const { queryByTestId } = await mount('gajjala_aplus');
    expect(queryByTestId('ggr-strip')).toBeNull();
  });

  it('NEGATIVE: 🚩 is unchanged — 🔥 hidden, the blurb in the fold', async () => {
    owner();
    const { container, getByTestId } = await mount('gajjala');
    expect(getByTestId('cm-hot-wrap').hidden).toBe(true);
    expect(blurbOutsideBoard(container)).toHaveLength(0);
    expect(getByTestId('gg-stub-head').querySelector('[data-testid="cm-blurb"]')).not.toBeNull();
  });

  it('NEGATIVE: 👀 Watch and the first tab keep 🔥 and the blurb above the page', async () => {
    owner();
    for (const t of ['gajjala_watch', null]) {
      const { container, getByTestId, queryByTestId, unmount } = await mount(t);
      expect(getByTestId('cm-hot-wrap').hidden).toBe(false);
      expect(blurbOutsideBoard(container).length).toBeGreaterThanOrEqual(1);
      expect(queryByTestId('gg-stub-head')).toBeNull();
      unmount();
    }
  });

  it('NEGATIVE: a loaded co-owner\'s ?tab=gajjala_aplus lands on the first tab — 🔥 shown, blurb above, no board', async () => {
    coOwner();
    const { container, getByTestId, queryByTestId } = await mount('gajjala_aplus');
    expect(getByTestId('cm-hot-wrap').hidden).toBe(false);
    expect(blurbOutsideBoard(container).length).toBeGreaterThanOrEqual(1);
    expect(queryByTestId('gg-stub')).toBeNull();
  });
});
