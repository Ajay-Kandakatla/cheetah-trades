/* 🇸🇪 Qullamaggie on the Chart Maps page (2026-12-13, qulla spec §3.8 / §4 WP-4 F8). Ajay 2026-12-13: "Once done can
 * you implement Quallmaggies strategy please" · "I need his setup with scanners and watch list and find stocks like he
 * does and find other pages where his strategies are mentioned". The real page, fetch stubbed, the heavy boards stubbed
 * (the ChartMaps.bnfDip.test precedent): the tab sits once, right after 🇯🇵 BNF with 🚩 Gajjala's right after it,
 * ?tab=qullamaggie mounts QullamaggieTab, NO /chart-maps board fetch fires for it, no house Rules pair and no 🎯 bar, the
 * strip label is TAB_META.qullamaggie.label. 🔴 outside GG: NEGATIVES — never a Gajjala page, never hidden or retired,
 * never a tile board. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

const USER = vi.hoisted(() => ({ user: null as null | Record<string, unknown>, loading: false }));
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: USER.user, loading: USER.loading }) }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: vi.fn() }));
vi.mock('../hooks/useMyFeatures', () => ({
  useMyFeatures: () => ({ loaded: true, features: new Set(['chart-maps', 'catalysts']), catalog: [], email: null }),
}));
vi.mock('../components/QullamaggieTab', () => ({ default: () => <div data-testid="ql-stub" /> }));
vi.mock('../components/BnfDipTab', () => ({ default: () => <div data-testid="bd-stub" /> }));
vi.mock('../components/OversoldTab', () => ({ default: () => <div data-testid="os-stub" /> }));
vi.mock('../components/HighAdrTab', () => ({ default: () => <div data-testid="ha-stub" /> }));
vi.mock('../components/ReplaysBoard', () => ({ default: () => <div data-testid="rp-stub" /> }));
vi.mock('../components/GajjalaWatchBoard', () => ({ default: () => <div data-testid="ggw-stub" /> }));
vi.mock('../components/GajjalaBoard', () => ({ default: () => <div data-testid="gg-stub" /> }));
vi.mock('../components/LukBoard', () => ({ default: () => <div data-testid="luk-stub" /> }));
vi.mock('../components/LongTermBoard', () => ({ default: () => <div data-testid="lt-stub" /> }));

import ChartMaps, { NO_HOUSE_CONTROL_TABS } from './ChartMaps';
import {
  CM_TABS, ENTERABLE_KIND, GAJJALA_TABS, GG_FAMILY_TABS, GG_WIDE_TABS, HIDDEN_CM_TABS, TAB_META, isBoardTab, isHiddenTab,
  isRetiredTab, parseTab,
} from '../lib/chartMaps';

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

async function mount(tab: string) {
  const r = render(<MemoryRouter initialEntries={[`/chart-maps?tab=${tab}`]}><ChartMaps /></MemoryRouter>);
  await act(async () => { await new Promise((res) => setTimeout(res, 20)); });
  return r;
}
const tabLinks = (c: HTMLElement) => Array.from(c.querySelectorAll('.cm-tabs > a'));
const tabKeys = (c: HTMLElement) => tabLinks(c).map((a) => new URLSearchParams(a.getAttribute('href')!.slice(1)).get('tab'));
const boardCalls = () => fetchMock.mock.calls.map((c) => String(c[0])).filter((u) => /\/chart-maps\?/.test(u));

describe('🇸🇪 the registry', () => {
  it('sits once, right after bnf_dip, with gajjala right after it', () => {
    expect(CM_TABS.filter((t) => t === 'qullamaggie')).toHaveLength(1);
    expect(CM_TABS.indexOf('qullamaggie')).toBe(CM_TABS.indexOf('bnf_dip') + 1);
    expect(CM_TABS.indexOf('gajjala')).toBe(CM_TABS.indexOf('qullamaggie') + 1);
    expect(parseTab('qullamaggie')).toBe('qullamaggie');
  });
  it('NEGATIVE: not a tile board; not a Gajjala page; not hidden, not retired; no 🎯 kind', () => {
    expect(isBoardTab('qullamaggie')).toBe(false);
    expect(GAJJALA_TABS).not.toContain('qullamaggie');
    expect(GG_FAMILY_TABS).not.toContain('qullamaggie');
    expect(GG_WIDE_TABS).not.toContain('qullamaggie');
    expect([...HIDDEN_CM_TABS]).not.toContain('qullamaggie');
    expect(Object.keys(ENTERABLE_KIND)).not.toContain('qullamaggie');
    expect(isRetiredTab('qullamaggie')).toBe(false);
    expect(isHiddenTab('qullamaggie')).toBe(false);
  });
  it('NO_HOUSE_CONTROL_TABS carries qullamaggie (never a board tab)', () => {
    expect(NO_HOUSE_CONTROL_TABS).toContain('qullamaggie');
    for (const t of NO_HOUSE_CONTROL_TABS) expect(isBoardTab(t as never)).toBe(false);
  });
});

describe('🇸🇪 the page', () => {
  it('?tab=qullamaggie mounts QullamaggieTab and fires NO /chart-maps board fetch; the strip label is TAB_META', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: true };
    const { queryByTestId, container } = await mount('qullamaggie');
    expect(queryByTestId('ql-stub')).not.toBeNull();
    expect(queryByTestId('bd-stub')).toBeNull();
    expect(boardCalls()).toEqual([]);
    const keys = tabKeys(container);
    expect(keys).toEqual(CM_TABS.filter((t) => !isRetiredTab(t) && !isHiddenTab(t)));
    expect(keys.indexOf('qullamaggie')).toBe(keys.indexOf('bnf_dip') + 1);
    expect(keys.indexOf('gajjala')).toBe(keys.indexOf('qullamaggie') + 1);
    const link = tabLinks(container)[keys.indexOf('qullamaggie')];
    expect(link.textContent).toContain(TAB_META.qullamaggie.label);
  });
  it('offered to a loaded non-owner too (not owner-only)', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: false };
    const { queryByTestId, container } = await mount('qullamaggie');
    expect(tabKeys(container)).toContain('qullamaggie');
    expect(queryByTestId('ql-stub')).not.toBeNull();
  });
  it('no house ℹ️ Rules pair and no 🎯 Enterable bar on 🇸🇪', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: true };
    const { container } = await mount('qullamaggie');
    expect(container.querySelectorAll('.cm-rules')).toHaveLength(0);
    expect(container.querySelector('.cm-enterable-bar')).toBeNull();
  });
  it('NEGATIVE: ?tab=bnf_dip mounts BnfDipTab, not QullamaggieTab; a board tab still fetches its board', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: true };
    const r = await mount('bnf_dip');
    expect(r.queryByTestId('bd-stub')).not.toBeNull();
    expect(r.queryByTestId('ql-stub')).toBeNull();
    cleanup();
    const z = await mount('zones');
    expect(boardCalls().length).toBeGreaterThan(0);
    expect(z.queryByTestId('ql-stub')).toBeNull();
    expect(z.container.querySelectorAll('.cm-rules').length).toBeGreaterThanOrEqual(2);
  });
});
