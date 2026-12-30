/* 🪫 Oversold on the Chart Maps page (2026-12-09, oversold spec §3.4 / §4.3). Ajay: "can you create me an over sold tab
 * based on RSI …" · "Just display only and also add SOXL in to that list" · "Whole scan universe". The real page, fetch
 * stubbed, the heavy boards stubbed (the ChartMaps.highAdr.test precedent): the tab sits once, right after 🎢 High Beta
 * with 🚩 Gajjala's right after it, ?tab=oversold mounts OversoldTab, and NO /chart-maps board fetch fires for it.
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
  CM_TABS, GAJJALA_TABS, GG_FAMILY_TABS, GG_WIDE_TABS, TAB_META, isBoardTab, isHiddenTab, isRetiredTab, parseTab,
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

describe('🪫 the registry', () => {
  // RE-PINNED 2026-12-10 — 🇯🇵 bnf_dip now sits between 🪫 and 🚩 (bnftab spec §3.C.2); 🚩 no longer directly follows 🪫
  // RE-PINNED 2026-12-20 — 📈 golden_cross now sits between 🇯🇵 bnf_dip and 🚩 gajjala (golden-cross spec §4 main-session)
  it('sits once, right after high_beta, with bnf_dip, then golden_cross, then gajjala right after it', () => {
    expect(CM_TABS.filter((t) => t === 'oversold')).toHaveLength(1);
    expect(CM_TABS.indexOf('oversold')).toBe(CM_TABS.indexOf('high_beta') + 1);
    expect(CM_TABS.indexOf('bnf_dip')).toBe(CM_TABS.indexOf('oversold') + 1);
    expect(CM_TABS.indexOf('golden_cross')).toBe(CM_TABS.indexOf('bnf_dip') + 1);
    expect(CM_TABS.indexOf('gajjala')).toBe(CM_TABS.indexOf('golden_cross') + 1);
    expect(parseTab('oversold')).toBe('oversold');
  });
  it('NEGATIVE: not a tile board; not a Gajjala page; the ⚡ pin is exempt with a reason', () => {
    expect(isBoardTab('oversold')).toBe(false);
    expect(GAJJALA_TABS).not.toContain('oversold');
    expect(GG_FAMILY_TABS).not.toContain('oversold');
    expect(GG_WIDE_TABS).not.toContain('oversold');
    expect(isRetiredTab('oversold')).toBe(false);
    expect(isHiddenTab('oversold')).toBe(false);
    expect(BURST_EXEMPT.oversold).toBeTruthy();
    expect(BURST_EXEMPT.oversold).toContain('served order');
  });
  it('TAB_META: the label; the blurb quotes his three sentences; NEGATIVE: no banned word, no buy, no rule number', () => {
    expect(TAB_META.oversold.label).toBe('\u{1FAAB} Oversold');
    const b = TAB_META.oversold.blurb;
    expect(b).toContain('Names that read oversold on a published RSI rule, in one table — display only.');
    expect(b).toContain('"can you create me an over sold tab based on RSI or some research bunch of people have been using that word even Pankaj I would like to know which ones are over sold look at Long term and Explosive and some good small caps you researched to be considered in for over sold tab"');
    expect(b).toContain('"Just display only and also add SOXL in to that list"');
    expect(b).toContain('"Whole scan universe"');
    expect(b).toContain('no measured edge');
    expect(b).not.toMatch(BANNED_RE);
    expect(b).not.toMatch(/\bbuy\b/i);
    expect(b).not.toMatch(/\b(30|10|200)\b/);
  });
});

describe('🪫 the page', () => {
  it('?tab=oversold mounts OversoldTab and fires NO /chart-maps board fetch', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: true };
    const { queryByTestId, container } = await mount('oversold');
    expect(queryByTestId('os-stub')).not.toBeNull();
    expect(boardCalls()).toEqual([]);
    const keys = tabKeys(container);
    expect(keys).toEqual(CM_TABS.filter((t) => !isRetiredTab(t) && !isHiddenTab(t)));
    expect(keys.indexOf('oversold')).toBe(keys.indexOf('high_beta') + 1);
  });
  it('offered to a loaded non-owner too (not owner-only)', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: false };
    const { queryByTestId, container } = await mount('oversold');
    expect(tabKeys(container)).toContain('oversold');
    expect(queryByTestId('os-stub')).not.toBeNull();
  });
  it('no 🧨 / 🩳 / 🎯 house Rules pills and no 🎯 Enterable box on 🪫', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: true };
    const { container } = await mount('oversold');
    expect(container.querySelectorAll('.cm-rules')).toHaveLength(0);
    expect(container.querySelector('.cm-enterable-bar')).toBeNull();
  });
  it('NEGATIVE: a board tab still fetches its board, keeps its house controls, and does not mount OversoldTab', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: true };
    const { queryByTestId, container } = await mount('zones');
    expect(boardCalls().length).toBeGreaterThan(0);
    expect(queryByTestId('os-stub')).toBeNull();
    expect(container.querySelectorAll('.cm-rules').length).toBeGreaterThanOrEqual(2);
  });
  it('NEGATIVE: ?tab=high_beta does not mount OversoldTab', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: true };
    const { queryByTestId } = await mount('high_beta');
    expect(queryByTestId('os-stub')).toBeNull();
  });
  // RE-PINNED 2026-12-10 — + 🇯🇵 bnf_dip after oversold (bnftab spec §3.C.2)
  it('NO_HOUSE_CONTROL_TABS carries oversold beside high_adr and order_flow, then bnf_dip (never a board tab)', () => {
    expect([...NO_HOUSE_CONTROL_TABS]).toEqual(['high_adr', 'order_flow', 'oversold', 'bnf_dip', 'stockfessor', 'filings', 'analyst_targets', 'research_watch', 'short_term_cross']);   // RE-PINNED 2026-12-30 — + ✂️ short_term_cross (st_cross spec §3.9): outside GG, no house rows, never a board tab; RE-PINNED 2026-12-28 — + 🔬 research_watch (research-watch spec §4): outside GG, no house rows, never a board tab; RE-PINNED 2026-12-27 — + 🔭 analyst_targets (analyst-targets spec §3.7): outside GG, no house rows, never a board tab; RE-PINNED 2026-12-16 — + 📑 filings (filings spec §1.5): outside GG, no house rows, never a board tab;   // RE-PINNED 2026-12-13 — + 🎓 stockfessor (stockfessor spec §3.8 / Q17): outside GG, no house rows, never a board tab
    for (const t of NO_HOUSE_CONTROL_TABS) expect(isBoardTab(t as never)).toBe(false);
  });
});
