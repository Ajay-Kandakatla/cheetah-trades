/* LUK-MODIFIED on the Chart Maps page (2026-12-31): ?tab=luk_modified mounts its own tab, asks for no board, and the strip
 * lists it once between 9 EMA · W/M and Bonde. Owner only, like the six tabs before it: its routes answer nobody else. */
import { act, cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

const USER = vi.hoisted(() => ({ user: null as null | Record<string, unknown>, loading: false }));
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: USER.user, loading: USER.loading }) }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: vi.fn() }));
vi.mock('../hooks/useMyFeatures', () => ({ useMyFeatures: () => ({ loaded: true, features: new Set(['chart-maps']), catalog: [], email: null }) }));
vi.mock('../components/LukModified', () => ({ default: () => <div data-testid="lkm-stub" /> }));
vi.mock('../components/SupportLevels', () => ({ SupportLevels: () => <div data-testid="sl-stub" />, default: () => <div data-testid="sl-stub" /> }));

import ChartMaps, { NO_HOUSE_CONTROL_TABS } from './ChartMaps';
import { CM_TABS, DEFAULT_TAB, isBoardTab, parseTab } from '../lib/chartMaps';

const BOARD = { tab: 'zones', count: 0, matched: 0, scanned: 100, tiles: [], disclaimer: 'Study board.' };
const rule = (title: string) => ({ title, picks: ['p'], stops: [], alerts: [], note: 'n' });
const RULES = { sections: { explosive: rule('a'), short_interest: rule('b'), enterable: rule('c') } };      // served, so a chip that is mounted shows
let calls: ReturnType<typeof vi.fn>;
beforeEach(() => {
  USER.user = { email: 'x', is_admin: true, is_primary_admin: true }; USER.loading = false;
  calls = vi.fn(async (u: RequestInfo | URL) => ({ ok: true, status: 200, json: async () => (String(u).includes('/chart-maps?') ? BOARD : String(u).endsWith('/supply-demand/rules') ? RULES : {}) }) as unknown as Response);
  vi.stubGlobal('fetch', calls);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
async function mount(tab: string) {
  const r = render(<MemoryRouter initialEntries={[`/chart-maps?tab=${tab}`]}><ChartMaps /></MemoryRouter>);
  await act(async () => { await new Promise((res) => setTimeout(res, 20)); });
  return r;
}

it('mounts its own tab, not the ticker tool, and asks for no board', async () => {
  const r = await mount('luk_modified');
  expect(r.getByTestId('lkm-stub')).toBeInTheDocument();
  expect(r.queryByTestId('sl-stub')).toBeNull();
  expect(calls.mock.calls.some((c) => String(c[0]).includes('/chart-maps?'))).toBe(false);
  const tabs = [...r.container.querySelectorAll('.cm-tabs > a')].filter((a) => a.textContent?.includes('LUK-MODIFIED'));
  expect(tabs).toHaveLength(1);
  expect(tabs[0]).toHaveAttribute('aria-selected', 'true');
});
const strip = (c: HTMLElement) => [...c.querySelectorAll('.cm-tabs > a')].map((a) => new URLSearchParams(a.getAttribute('href')!.slice(1)).get('tab'));
const chrome = (c: HTMLElement) => [c.querySelectorAll('[data-testid="rules-info-pill"]').length, c.querySelectorAll('.cm-enterable-bar').length];
it('draws none of the board chrome: no Rules chip, no Enterable only', async () => {
  const { container } = await mount('luk_modified');
  expect(NO_HOUSE_CONTROL_TABS).toContain('luk_modified');
  expect(chrome(container)).toEqual([0, 0]);
  expect(container.textContent).not.toContain('Enterable only');
});
it.each(['ema_frames', 'luk', 'zones'])('NEGATIVE: %s keeps its own', async (tab) => {
  const [pills, bars] = chrome((await mount(tab)).container);
  expect([pills, bars]).toEqual([3, 1]);
});
it('while the account loads the link does not bounce', async () => {
  USER.user = null; USER.loading = true;
  expect((await mount('luk_modified')).getByTestId('lkm-stub')).toBeInTheDocument();
});
it.each([['a loaded co-owner', { email: 'x', is_admin: true, is_primary_admin: false }], ['a friend', { email: 'x', is_admin: false, is_primary_admin: false }], ['nobody signed in', null]])(
  'NEGATIVE: %s has no such tab, and the link lands on the first tab', async (_who, user) => {
    USER.user = user;
    const r = await mount('luk_modified');
    expect(strip(r.container)).not.toContain('luk_modified');
    expect(strip(r.container)).toContain('bonde');
    expect(r.queryByTestId('lkm-stub')).toBeNull();
    const on = r.container.querySelector('.cm-tabs > a[aria-selected="true"]')!;
    expect(new URLSearchParams(on.getAttribute('href')!.slice(1)).get('tab')).toBe(DEFAULT_TAB);
    expect(calls.mock.calls.some((c) => String(c[0]).includes('luk-modified'))).toBe(false);
  });
it('NEGATIVE: near-miss spellings open the first tab', async () => {
  for (const t of ['luk-modified', 'lukmodified', 'luk_mod']) expect(parseTab(t)).toBe(DEFAULT_TAB);
  expect((await mount('luk-modified')).queryByTestId('lkm-stub')).toBeNull();
});
it('the slot', () => {
  const i = CM_TABS.indexOf('luk_modified');
  expect([CM_TABS[i - 1], CM_TABS[i + 1], isBoardTab('luk_modified')]).toEqual(['ema_frames', 'bonde', false]);
});
