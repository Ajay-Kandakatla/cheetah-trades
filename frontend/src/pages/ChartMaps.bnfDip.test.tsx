/* 🇯🇵 BNF 25-day dip on the Chart Maps page (2026-12-10, bnftab spec §3.C.2 / §4.3). Ajay 2026-12-09: "can you back
 * test this strategey" · 2026-12-10: "Creat a new tab for BNF's strategy". The real page, fetch stubbed, the heavy boards
 * stubbed (the ChartMaps.oversold.test precedent): the tab sits once, right after 🪫 Oversold with 🚩 Gajjala's right
 * after it, ?tab=bnf_dip mounts BnfDipTab, NO /chart-maps board fetch fires for it, no house rules and no 🎯 bar.
 * 🔴 outside GG: NEGATIVES — never a Gajjala page, never hidden or retired, never a tile board. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

const USER = vi.hoisted(() => ({ user: null as null | Record<string, unknown>, loading: false }));
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: USER.user, loading: USER.loading }) }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: vi.fn() }));
vi.mock('../hooks/useMyFeatures', () => ({
  useMyFeatures: () => ({ loaded: true, features: new Set(['chart-maps', 'catalysts']), catalog: [], email: null }),
}));
vi.mock('../components/BnfDipTab', () => ({ default: () => <div data-testid="bd-stub" /> }));
vi.mock('../components/OversoldTab', () => ({ default: () => <div data-testid="os-stub" /> }));
vi.mock('../components/HighAdrTab', () => ({ default: () => <div data-testid="ha-stub" /> }));
vi.mock('../components/ReplaysBoard', () => ({ default: () => <div data-testid="rp-stub" /> }));
vi.mock('../components/GajjalaWatchBoard', () => ({ default: () => <div data-testid="ggw-stub" /> }));
vi.mock('../components/GajjalaBoard', () => ({ default: () => <div data-testid="gg-stub" /> }));
vi.mock('../components/LukBoard', () => ({ default: () => <div data-testid="luk-stub" /> }));
vi.mock('../components/LongTermBoard', () => ({ default: () => <div data-testid="lt-stub" /> }));

import ChartMaps, { NO_HOUSE_CONTROL_TABS } from './ChartMaps';
import { BURST_EXEMPT } from '../lib/momentumBurst';
import {
  CM_TABS, ENTERABLE_KIND, GAJJALA_TABS, GG_FAMILY_TABS, GG_WIDE_TABS, HIDDEN_CM_TABS, TAB_META, isBoardTab, isHiddenTab, isRetiredTab,
  parseTab,
} from '../lib/chartMaps';

const BANNED = [
  'b' + 'ounce', 'fake', 'rebound', 'will reverse', 'poised', 'expected to', 'likely to', 'potential to', "won't drop", 'predict',
];
const BANNED_RE = new RegExp(BANNED.join('|'), 'i');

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

describe('🇯🇵 the registry', () => {
  // RE-PINNED 2026-12-20 — 📈 golden_cross now sits between 🇯🇵 and 🚩 (golden-cross spec §4 main-session)
  it('sits once, right after oversold, with golden_cross right after it and gajjala right after that', () => {
    expect(CM_TABS.filter((t) => t === 'bnf_dip')).toHaveLength(1);
    expect(CM_TABS.indexOf('bnf_dip')).toBe(CM_TABS.indexOf('oversold') + 1);
    expect(CM_TABS.indexOf('golden_cross')).toBe(CM_TABS.indexOf('bnf_dip') + 1);
    expect(CM_TABS.indexOf('gajjala')).toBe(CM_TABS.indexOf('golden_cross') + 1);
    expect(CM_TABS.indexOf('gajjala')).not.toBe(CM_TABS.indexOf('bnf_dip') + 1);
    expect(parseTab('bnf_dip')).toBe('bnf_dip');
  });
  it('NEGATIVE: not a tile board; not a Gajjala page; not hidden, not retired; the ⚡ pin is exempt with a reason', () => {
    expect(isBoardTab('bnf_dip')).toBe(false);
    expect(GAJJALA_TABS).not.toContain('bnf_dip');
    expect(GG_FAMILY_TABS).not.toContain('bnf_dip');
    expect(GG_WIDE_TABS).not.toContain('bnf_dip');
    expect([...HIDDEN_CM_TABS]).not.toContain('bnf_dip');
    expect(Object.keys(ENTERABLE_KIND)).not.toContain('bnf_dip');
    expect(isRetiredTab('bnf_dip')).toBe(false);
    expect(isHiddenTab('bnf_dip')).toBe(false);
    expect(BURST_EXEMPT.bnf_dip).toBeTruthy();
    expect(BURST_EXEMPT.bnf_dip).toContain('served order');
  });
  it('TAB_META: the flag + "BNF 25-day dip"; the blurb quotes his two sentences; NEGATIVE: no banned word, no buy', () => {
    expect(TAB_META.bnf_dip.label).toBe('\u{1F1EF}\u{1F1F5} BNF 25-day dip');
    const b = TAB_META.bnf_dip.blurb;
    expect(b.startsWith('\u{1F1EF}\u{1F1F5} ')).toBe(true);
    expect(b).toContain('a LEAD, not proven');
    expect(b).toContain('"can you back test this strategey"');
    expect(b).toContain('"Creat a new tab for BNF\'s strategy"');
    expect(b).toContain('Outside Gajjala’s playbook');
    expect(b).toContain('Display only');
    expect(b).not.toMatch(BANNED_RE);
    expect(b).not.toMatch(/\bbuy\b/i);
    expect(b).not.toMatch(/\d+(\.\d+)?\s*(%|×|x\b)|\b(20|25|45|50)\b/);   // no threshold typed beyond the label
  });
  it("WP-A: 🚩 Gajjala's blurb prints the $0.50 floor; NEGATIVE: never the old $0.10", () => {
    expect(TAB_META.gajjala.blurb).toContain('$0.50–$100');
    expect(TAB_META.gajjala.blurb).not.toContain('$0.10');
  });
});

describe('🇯🇵 the page', () => {
  it('?tab=bnf_dip mounts BnfDipTab and fires NO /chart-maps board fetch', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: true };
    const { queryByTestId, container } = await mount('bnf_dip');
    expect(queryByTestId('bd-stub')).not.toBeNull();
    expect(queryByTestId('os-stub')).toBeNull();
    expect(boardCalls()).toEqual([]);
    const keys = tabKeys(container);
    expect(keys).toEqual(CM_TABS.filter((t) => !isRetiredTab(t) && !isHiddenTab(t)));
    expect(keys.indexOf('bnf_dip')).toBe(keys.indexOf('oversold') + 1);
    expect(keys.indexOf('golden_cross')).toBe(keys.indexOf('bnf_dip') + 1);   // RE-PINNED 2026-12-20 (golden-cross spec §4 main-session)
    expect(keys.indexOf('gajjala')).toBe(keys.indexOf('golden_cross') + 1);
  });
  it('offered to a loaded non-owner too (not owner-only)', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: false };
    const { queryByTestId, container } = await mount('bnf_dip');
    expect(tabKeys(container)).toContain('bnf_dip');
    expect(queryByTestId('bd-stub')).not.toBeNull();
  });
  it('no 🧨 / 🩳 / 🎯 house Rules pills and no 🎯 Enterable box on 🇯🇵', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: true };
    const { container } = await mount('bnf_dip');
    expect(container.querySelectorAll('.cm-rules')).toHaveLength(0);
    expect(container.querySelector('.cm-enterable-bar')).toBeNull();
  });
  it('NEGATIVE: a board tab still fetches its board, keeps its house controls, and does not mount BnfDipTab', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: true };
    const { queryByTestId, container } = await mount('zones');
    expect(boardCalls().length).toBeGreaterThan(0);
    expect(queryByTestId('bd-stub')).toBeNull();
    expect(container.querySelectorAll('.cm-rules').length).toBeGreaterThanOrEqual(2);
  });
  it('NEGATIVE: ?tab=oversold mounts OversoldTab, not BnfDipTab', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: true };
    const { queryByTestId } = await mount('oversold');
    expect(queryByTestId('os-stub')).not.toBeNull();
    expect(queryByTestId('bd-stub')).toBeNull();
  });
  it('NO_HOUSE_CONTROL_TABS carries bnf_dip (never a board tab)', () => {
    expect(NO_HOUSE_CONTROL_TABS).toContain('bnf_dip');
    for (const t of NO_HOUSE_CONTROL_TABS) expect(isBoardTab(t as never)).toBe(false);
  });
});
