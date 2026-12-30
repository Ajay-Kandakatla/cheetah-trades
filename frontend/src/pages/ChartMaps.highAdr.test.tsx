/* 📏 High ADR on the Chart Maps page (2026-12-07). Ajay: "Can you create me a tab with high ADR next to Gajjala and
 * gajjala watch.." · "Ignore the board cards". The real page, fetch stubbed, the heavy boards stubbed: the tab sits
 * IMMEDIATELY before 👀 Gajjala's Watch, ?tab=high_adr mounts HighAdrTab, and NO /chart-maps board fetch fires for it.
 * NEGATIVES throughout. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

const USER = vi.hoisted(() => ({ user: null as null | Record<string, unknown>, loading: false }));
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: USER.user, loading: USER.loading }) }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: vi.fn() }));
vi.mock('../hooks/useMyFeatures', () => ({
  useMyFeatures: () => ({ loaded: true, features: new Set(['chart-maps', 'catalysts']), catalog: [], email: null }),
}));
vi.mock('../components/HighAdrTab', () => ({ default: () => <div data-testid="ha-stub" /> }));
vi.mock('../components/ReplaysBoard', () => ({ default: () => <div data-testid="rp-stub" /> }));
vi.mock('../components/GajjalaWatchBoard', () => ({ default: () => <div data-testid="ggw-stub" /> }));
vi.mock('../components/GajjalaBoard', () => ({ default: () => <div data-testid="gg-stub" /> }));
vi.mock('../components/LukBoard', () => ({ default: () => <div data-testid="luk-stub" /> }));
vi.mock('../components/LongTermBoard', () => ({ default: () => <div data-testid="lt-stub" /> }));

import ChartMaps, { NO_HOUSE_CONTROL_TABS } from './ChartMaps';
import { BURST_EXEMPT } from '../lib/momentumBurst';
import {
  CM_TABS, GAJJALA_TABS, GG_FAMILY_TABS, GG_WIDE_TABS, TAB_META, isBoardTab, isHiddenTab, isRetiredTab, parseTab,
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
const tabKeys = (c: HTMLElement) => Array.from(c.querySelectorAll('.cm-tabs > a'))
  .map((a) => new URLSearchParams(a.getAttribute('href')!.slice(1)).get('tab'));
const boardCalls = () => fetchMock.mock.calls.map((c) => String(c[0])).filter((u) => /\/chart-maps\?/.test(u));

describe('📏 the registry', () => {
  it('sits once, right after gajjala_1m and IMMEDIATELY before gajjala_watch', () => {
    expect(CM_TABS.filter((t) => t === 'high_adr')).toHaveLength(1);
    expect(CM_TABS.indexOf('high_adr')).toBe(CM_TABS.indexOf('gajjala_1m') + 1);
    expect(CM_TABS.indexOf('gajjala_watch')).toBe(CM_TABS.indexOf('high_adr') + 1);
    expect(parseTab('high_adr')).toBe('high_adr');
  });
  it('NEGATIVE: not a tile board; not a Gajjala page; the endpoint spelling is not a tab id', () => {
    expect(isBoardTab('high_adr')).toBe(false);
    expect(GAJJALA_TABS).not.toContain('high_adr');
    expect(GG_FAMILY_TABS).not.toContain('high_adr');
    expect(GG_WIDE_TABS).not.toContain('high_adr');
    expect(parseTab('high-adr')).not.toBe('high_adr');
    expect(BURST_EXEMPT.high_adr).toBeTruthy();
  });
  it('TAB_META: the label, his asks verbatim, MEASURED no edge; NEGATIVE: no "bounce", no buy', () => {
    expect(TAB_META.high_adr.label).toBe('\u{1F4CF} High ADR');
    const b = TAB_META.high_adr.blurb;
    expect(b).toContain('Can you create me a tab with high ADR next to Gajjala and gajjala watch..');
    expect(b).toContain('Sort by highest ADR');
    expect(b).toContain('MEASURED 2026-12-07: no edge');
    expect(b).not.toContain('UNMEASURED');
    expect(b).not.toMatch(new RegExp('b' + 'ounce', 'i'));
    expect(b).not.toMatch(/\bbuy\b/i);
  });
});

describe('📏 the page', () => {
  it('?tab=high_adr mounts HighAdrTab and fires NO /chart-maps board fetch', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: true };
    const { queryByTestId, container } = await mount('high_adr');
    expect(queryByTestId('ha-stub')).not.toBeNull();
    expect(boardCalls()).toEqual([]);
    const keys = tabKeys(container);
    expect(keys).toEqual(CM_TABS.filter((t) => !isRetiredTab(t) && !isHiddenTab(t)));
    expect(keys.indexOf('gajjala_watch')).toBe(keys.indexOf('high_adr') + 1);
  });
  it('offered to a loaded non-owner too (not owner-only)', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: false };
    const { queryByTestId, container } = await mount('high_adr');
    expect(tabKeys(container)).toContain('high_adr');
    expect(queryByTestId('ha-stub')).not.toBeNull();
  });
  it('NEGATIVE: a board tab still fetches its board (the exclusion is high_adr only), and does not mount HighAdrTab', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: true };
    const { queryByTestId } = await mount('zones');
    expect(boardCalls().length).toBeGreaterThan(0);
    expect(queryByTestId('ha-stub')).toBeNull();
  });
  it('no 🧨 / 🩳 / 🎯 house Rules pills and no 🎯 Enterable box on 📏 (a table, no house chips)', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: true };
    const { container } = await mount('high_adr');
    expect(container.querySelectorAll('.cm-rules')).toHaveLength(0);
    expect(container.querySelector('.cm-enterable-bar')).toBeNull();
  });
  it('NEGATIVE: a board tab (zones) keeps the house Rules pills and the 🎯 Enterable box', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: true };
    const { container } = await mount('zones');
    expect(container.querySelectorAll('.cm-rules').length).toBeGreaterThanOrEqual(2);
    expect(container.querySelector('.cm-enterable-bar')).not.toBeNull();
  });
  // RE-PINNED 2026-12-09 — + 🪫 oversold (oversold spec §3.4 / §4.5): a table only, never a board tab
  // RE-PINNED 2026-12-10 — + 🇯🇵 bnf_dip (bnftab spec §3.C.2 / §4.3): a table only, never a board tab
  it('NO_HOUSE_CONTROL_TABS is exactly high_adr + order_flow + oversold + bnf_dip (never a board tab)', () => {
    expect([...NO_HOUSE_CONTROL_TABS]).toEqual(['high_adr', 'order_flow', 'oversold', 'bnf_dip', 'stockfessor', 'filings', 'analyst_targets', 'research_watch', 'short_term_cross']);   // RE-PINNED 2026-12-30 — + ✂️ short_term_cross (st_cross spec §3.9): outside GG, no house rows, never a board tab; RE-PINNED 2026-12-28 — + 🔬 research_watch (research-watch spec §4): outside GG, no house rows, never a board tab; RE-PINNED 2026-12-27 — + 🔭 analyst_targets (analyst-targets spec §3.7): outside GG, no house rows, never a board tab; RE-PINNED 2026-12-16 — + 📑 filings (filings spec §1.5): outside GG, no house rows, never a board tab;   // RE-PINNED 2026-12-13 — + 🎓 stockfessor (stockfessor spec §3.8 / Q17): outside GG, no house rows, never a board tab
    for (const t of NO_HOUSE_CONTROL_TABS) expect(isBoardTab(t as never)).toBe(false);
  });
});
