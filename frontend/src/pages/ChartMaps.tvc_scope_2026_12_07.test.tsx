/* ⇄ The page sets where the TV-style chart may draw (2026-12-07, spec tvdefault rev 2 §3.9 / §4.4, fe-page). Ajay
 * 2026-12-07: "Can you default trading view on the top not the button on the chart itself the house button but on the top.
 * Also make it available on all Gajjals tabs and hide the gajjals audited tab.. Not using it"
 * ONE <TvcScopeContext.Provider> inside the existing page context: on = isTvcTab(tab) (🚩, 🧪 by deep link, 👀 — never the
 * retired 1-min page), watch = the 👀 tab, owner = the served /auth/me is_primary_admin once loaded. The REAL
 * useCurrentUser runs against a stubbed fetch; the boards are stubs that print useContext(TvcScopeContext).
 * useCurrentUser keeps a module cache (_cached), so every case resets modules and imports the page afresh.
 * [C10] a 500 from /auth/me = not the owner for the visit, ONE read, no retry — pinned so a later retry is a deliberate
 * change. A REJECTED fetch is not tested (the hook has no .catch today; that file is in no package — spec §6 item 7).
 * NEGATIVES throughout. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import type { ComponentType } from 'react';

vi.mock('../lib/usageTracker', () => ({ trackFeature: vi.fn() }));
vi.mock('../hooks/useMyFeatures', () => ({
  useMyFeatures: () => ({ loaded: true, features: new Set(['chart-maps', 'catalysts']), catalog: [], email: null }),
}));
const S = vi.hoisted(() => ({
  /* The TvcScopeContext of the CURRENT module registry — set by mount() after each reset, so the stub reads the very
   * context object the freshly imported page provides. */
  ctx: null as unknown,
  /* A board stub that prints the scope it reads. createElement, not JSX: this runs before the file's imports. */
  stub: (testid: string) => async () => {
    const React = await import('react');
    return {
      default: (p: { variant?: string }) => React.createElement('div', {
        'data-testid': testid, 'data-variant': p.variant ?? '',
        'data-scope': JSON.stringify(React.useContext(S.ctx as import('react').Context<unknown>)),
      }),
    };
  },
}));
vi.mock('../components/GajjalaWatchBoard', () => S.stub('ggw-stub')());
vi.mock('../components/GajjalaBoard', () => S.stub('gg-stub')());
vi.mock('../components/LukBoard', () => S.stub('luk-stub')());
vi.mock('../components/LongTermBoard', () => ({ default: () => <div data-testid="lt-stub" /> }));

type Me = 'owner' | 'co' | 'pending' | 500;
const BOARD = { tab: 'zones', count: 0, matched: 0, scanned: 100, tiles: [], disclaimer: 'Study board.' };
let meCalls = 0;
function stubFetch(me: Me) {
  meCalls = 0;
  vi.stubGlobal('fetch', vi.fn((u: RequestInfo | URL) => {
    const url = String(u);
    if (url.endsWith('/auth/me')) {
      meCalls += 1;
      if (me === 'pending') return new Promise(() => { /* never answers: /auth/me still loading */ });
      if (me === 500) return Promise.resolve({ ok: false, status: 500, json: async () => ({}) } as unknown as Response);
      const user = { email: 'x', display_name: 'x', given_name: null, picture: null, is_default_user: false,
                     is_admin: true, is_primary_admin: me === 'owner' };
      return Promise.resolve({ ok: true, status: 200, json: async () => user } as unknown as Response);
    }
    return Promise.resolve({ ok: true, status: 200, json: async () => (url.includes('/chart-maps?') ? BOARD : {}) } as unknown as Response);
  }));
}

beforeEach(() => { vi.resetModules(); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

async function mount(tab: string, me: Me) {
  stubFetch(me);
  S.ctx = (await import('../lib/tvcStore')).TvcScopeContext;
  const ChartMaps = (await import('./ChartMaps')).default as ComponentType;
  const r = render(<MemoryRouter initialEntries={[`/chart-maps?tab=${tab}`]}><ChartMaps /></MemoryRouter>);
  await act(async () => { await new Promise((res) => setTimeout(res, 30)); });
  return r;
}
const scopeOf = (c: HTMLElement, testid: string) => {
  const el = c.querySelector(`[data-testid="${testid}"]`);
  expect(el).not.toBeNull();
  return JSON.parse(el!.getAttribute('data-scope')!) as { on: boolean; watch: boolean; owner: boolean } | null;
};

describe('⇄ the scope each Gajjala board reads', () => {
  it('🚩 gajjala + a loaded owner → {on: true, watch: false, owner: true}', async () => {
    const { container } = await mount('gajjala', 'owner');
    expect(scopeOf(container, 'gg-stub')).toEqual({ on: true, watch: false, owner: true });
  });
  it('NEGATIVE: 🚩 gajjala while /auth/me loads → owner false', async () => {
    const { container } = await mount('gajjala', 'pending');
    expect(scopeOf(container, 'gg-stub')).toEqual({ on: true, watch: false, owner: false });
  });
  it('NEGATIVE: 🚩 gajjala + a loaded non-owner → owner false', async () => {
    const { container } = await mount('gajjala', 'co');
    expect(scopeOf(container, 'gg-stub')).toEqual({ on: true, watch: false, owner: false });
  });
  it('NEGATIVE [C10]: /auth/me answers 500 → once loading ends owner false on 🚩, and exactly ONE /auth/me read', async () => {
    const { container } = await mount('gajjala', 500);
    expect(scopeOf(container, 'gg-stub')).toEqual({ on: true, watch: false, owner: false });
    await act(async () => { await new Promise((res) => setTimeout(res, 50)); });
    expect(meCalls).toBe(1);
    expect(scopeOf(container, 'gg-stub')!.owner).toBe(false);
  });
  it('👀 gajjala_watch → {on: true, watch: true, …} (owner loaded or not)', async () => {
    const a = await mount('gajjala_watch', 'owner');
    expect(scopeOf(a.container, 'ggw-stub')).toEqual({ on: true, watch: true, owner: true });
    cleanup(); vi.resetModules();
    const b = await mount('gajjala_watch', 'pending');
    expect(scopeOf(b.container, 'ggw-stub')).toEqual({ on: true, watch: true, owner: false });
  });
  it('🧪 ?tab=gajjala_audited (hidden, still routable) → on true', async () => {
    const { container } = await mount('gajjala_audited', 'owner');
    expect(container.querySelector('[data-testid="gg-stub"]')!.getAttribute('data-variant')).toBe('gajjala_audited');
    expect(scopeOf(container, 'gg-stub')).toEqual({ on: true, watch: false, owner: true });
  });
  it('NEGATIVE: ?tab=gajjala_1m (retired) → on false, even for the loaded owner', async () => {
    const { container } = await mount('gajjala_1m', 'owner');
    expect(container.querySelector('[data-testid="gg-stub"]')!.getAttribute('data-variant')).toBe('gajjala_1m');
    expect(scopeOf(container, 'gg-stub')).toEqual({ on: false, watch: false, owner: true });
  });
  it('NEGATIVE: 🥇 Luk → on false, never in scope', async () => {
    const { container } = await mount('luk', 'owner');
    expect(scopeOf(container, 'luk-stub')!.on).toBe(false);
  });
});

describe('⇄ the page source', () => {
  const read = async (rel: string): Promise<string> => {
    const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const fs: any = mod?.default || mod;
    return fs.readFileSync(`${(globalThis as any).process.cwd()}/${rel}`, 'utf8');
  };
  it('exactly ONE <TvcScopeContext.Provider, inside the unchanged GgHeadPageContext line', async () => {
    const src = await read('src/pages/ChartMaps.tsx');
    expect(src.split('<TvcScopeContext.Provider').length - 1).toBe(1);
    expect(src.split('</TvcScopeContext.Provider>').length - 1).toBe(1);
    const head = '<GgHeadPageContext.Provider value={ggHeadTab ? blurbEl : null}>';
    expect(src.split(head).length - 1).toBe(1);
    expect(src.indexOf('<TvcScopeContext.Provider')).toBeGreaterThan(src.indexOf(head));
    expect(src.indexOf('</TvcScopeContext.Provider>')).toBeLessThan(src.indexOf('</GgHeadPageContext.Provider>'));
    expect(src).toContain('on: isTvcTab(tab)');
    expect(src).toContain("watch: tab === 'gajjala_watch'");
    expect(src).toContain('owner: !meLoading && !!me?.is_primary_admin');
  });
  it('NEGATIVE: the retired filter text is still there, the hidden filter follows it', async () => {
    const src = await read('src/pages/ChartMaps.tsx');
    expect(src).toContain('.filter((t) => !isRetiredTab(t))');
    expect(src).toContain('.filter((t) => !isRetiredTab(t)).filter((t) => !isHiddenTab(t))');
  });
  it('NEGATIVE: no email literal in ChartMaps.tsx', async () => {
    const src = await read('src/pages/ChartMaps.tsx');
    expect(/[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}/.test(src)).toBe(false);
    expect(/gmail/i.test(src)).toBe(false);
  });
});
