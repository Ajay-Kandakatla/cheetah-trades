/* 🎓 Stock Fessor on the Chart Maps page (2026-12-13, spec stockfessor rev 5 §3.8 / §4 shared). Ajay: "Look at his setup as
 * a standalone but tag the card with Stockfessor or something in A+ for me to distinguish". The tab is his alone (the 👀 /
 * 🅰️ gate): offered to the primary owner and while /auth/me loads, hidden from a loaded non-owner whose ?tab=stockfessor
 * lands on the first tab with no board mounted. It mounts GajjalaBoard locked to the stockfessor sub, keyed apart from the
 * 🚩 and 🅰️ boards; no house ℹ️ Rules / 🎯 Enterable rows (NO_HOUSE_CONTROL_TABS, outside GG); the landing like 🅰️. The
 * real page, fetch stubbed, the heavy boards stubbed (the board stub records its props). NEGATIVES throughout. UNMEASURED. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render, waitFor } from '@testing-library/react';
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

import ChartMaps, { NO_HOUSE_CONTROL_TABS } from './ChartMaps';
import { DEFAULT_TAB } from '../lib/chartMaps';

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

describe('🎓 the tab is the primary owner\'s', () => {
  it('shown right after 🥇 Luk; ?tab=stockfessor mounts GajjalaBoard locked to stockfessor (variant gajjala), wide page', async () => {
    owner();
    const { container, getByTestId } = await mount('stockfessor');
    const keys = tabKeys(container);
    expect(keys).toContain('stockfessor');
    expect(keys[keys.indexOf('stockfessor') - 1]).toBe('luk');
    expect(keys[keys.indexOf('stockfessor') + 1]).toBe('doji_sweep');
    expect(selected(container)).toBe('stockfessor');
    const b = getByTestId('gg-stub');
    expect(b.getAttribute('data-lock')).toBe('stockfessor');
    expect(b.getAttribute('data-variant')).toBe('gajjala');
    expect(container.querySelector('.cm-page')!.className).toContain('cm-page--wide');
  });

  it('shown while /auth/me loads — a deep link never lands elsewhere', async () => {
    USER.user = null; USER.loading = true;
    const { container, getByTestId } = await mount('stockfessor');
    expect(tabKeys(container)).toContain('stockfessor');
    expect(getByTestId('gg-stub').getAttribute('data-lock')).toBe('stockfessor');
  });

  it('NEGATIVE: the 🚩 tab mounts the board WITHOUT a lock; the 🅰️ tab keeps past_aplus', async () => {
    owner();
    const r1 = await mount('gajjala');
    expect(r1.getByTestId('gg-stub').getAttribute('data-lock')).toBe('');
    r1.unmount();
    const r2 = await mount('gajjala_aplus');
    expect(r2.getByTestId('gg-stub').getAttribute('data-lock')).toBe('past_aplus');
    expect(BOARDS.props.some((p) => p.lockSub === 'stockfessor')).toBe(false);
  });

  it('NEGATIVE: hidden for a loaded co-owner; their ?tab=stockfessor lands on the first tab, no board mounted, no board GET', async () => {
    coOwner();
    const { container, queryByTestId } = await mount('stockfessor');
    expect(tabKeys(container)).not.toContain('stockfessor');
    expect(selected(container)).toBe(DEFAULT_TAB);
    expect(queryByTestId('gg-stub')).toBeNull();
    expect(BOARDS.props.some((p) => p.lockSub === 'stockfessor')).toBe(false);
    expect(fetchMock.mock.calls.map(([u]) => String(u)).some((u) => u.includes('sub=stockfessor'))).toBe(false);
  });

  it('NEGATIVE: hidden when /auth/me answered nobody', async () => {
    USER.user = null; USER.loading = false;
    const { container, queryByTestId } = await mount('stockfessor');
    expect(tabKeys(container)).not.toContain('stockfessor');
    expect(queryByTestId('gg-stub')).toBeNull();
  });
});

describe('🎓 no house controls (outside GG, Q17)', () => {
  const pills = (c: HTMLElement) => c.querySelectorAll('[data-testid="rules-info-pill"]');
  it('NO_HOUSE_CONTROL_TABS carries stockfessor; the page draws no ℹ️ Rules pill and no 🎯 Enterable bar', async () => {
    expect(NO_HOUSE_CONTROL_TABS).toContain('stockfessor');
    owner();
    const { container } = await mount('stockfessor');
    expect(pills(container)).toHaveLength(0);
    expect(container.querySelector('.cm-enterable-bar')).toBeNull();
    expect(container.textContent).not.toContain('Enterable only');
  });
  it('NEGATIVE: a house tab still draws its controls (the list is scoped)', async () => {
    owner();
    for (const t of ['zones', 'luk']) {
      const { container, unmount } = await mount(t);
      await waitFor(() => expect(container.querySelectorAll('.cm-enterable-bar')).toHaveLength(1));
      unmount();
    }
  });
});

describe('🎓 the landing is decluttered like 🅰️', () => {
  const blurbOutsideBoard = (c: HTMLElement) => Array.from(c.querySelectorAll('[data-testid="cm-blurb"]'))
    .filter((el) => !el.closest('[data-testid="gg-stub"]'));

  it('owner on ?tab=stockfessor: 🔥 hidden, no blurb above the board, the blurb rides the board fold', async () => {
    owner();
    const { container, getByTestId } = await mount('stockfessor');
    expect(getByTestId('cm-hot-wrap').hidden).toBe(true);
    expect(blurbOutsideBoard(container)).toHaveLength(0);
    expect(getByTestId('gg-stub-head').querySelector('[data-testid="cm-blurb"]')).not.toBeNull();
    expect(container.querySelectorAll('[data-testid="cm-blurb"]')).toHaveLength(1);
  });

  it('NEGATIVE: the 📅 runners strip stays 🚩 only — none on the 🎓 page', async () => {
    owner();
    const { queryByTestId } = await mount('stockfessor');
    expect(queryByTestId('ggr-strip')).toBeNull();
  });

  it('NEGATIVE: 🥇 Luk keeps 🔥 and its blurb above the page', async () => {
    owner();
    const { container, getByTestId } = await mount('luk');
    expect(getByTestId('cm-hot-wrap').hidden).toBe(false);
    expect(blurbOutsideBoard(container).length).toBeGreaterThanOrEqual(1);
  });
});

describe('🎓 the source keeps the pinned owner chain and keys the board', () => {
  it('the contract-pinned substring is intact, the new filter is appended, the mount carries key="stockfessor"', async () => {
    const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const fs: any = mod?.default || mod;
    const root = (globalThis as any).process?.cwd?.() || '.';
    const src: string = fs.readFileSync(`${root}/src/pages/ChartMaps.tsx`, 'utf8');
    expect(src).toContain("tabsByFeature.filter((t) => t !== 'gajjala_watch' && t !== 'replays')");
    expect(src).toContain(".filter((t) => t !== 'gajjala_aplus').filter((t) => t !== SF_TAB)");
    expect(src).toMatch(/<GajjalaBoard key="stockfessor" variant="gajjala" lockSub=\{GG_STOCKFESSOR_SUB\} \/>/);
    expect(src.split('key="stockfessor"').length - 1).toBe(1);
  });
});
