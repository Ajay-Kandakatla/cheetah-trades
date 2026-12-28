/* 🔭 Analyst Targets on the Chart Maps page (2026-12-27, analyst-targets spec §4 WP-8). Ajay: "get me a list of stocks that
 * have high analyst rating vs they are not per analyst rating yet? create a tab for me in chart maps like Gajjala". The real
 * page, fetch stubbed, the heavy boards stubbed (the ChartMaps.bnfDip.test precedent): the tab sits once, between 📅 Long Term
 * and 🆕 IPOs, ?tab=analyst_targets mounts AnalystTargetsTab, NO /chart-maps board fetch fires for it, no house rules and no
 * 🎯 bar. 🔴 outside GG: NEGATIVES — never a Gajjala page, never hidden or retired, never a tile board. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

const USER = vi.hoisted(() => ({ user: null as null | Record<string, unknown>, loading: false }));
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: USER.user, loading: USER.loading }) }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: vi.fn() }));
vi.mock('../hooks/useMyFeatures', () => ({
  useMyFeatures: () => ({ loaded: true, features: new Set(['chart-maps', 'catalysts']), catalog: [], email: null }),
}));
vi.mock('../components/AnalystTargetsTab', () => ({ default: () => <div data-testid="att-stub" /> }));
vi.mock('../components/SupportLevels', () => ({ SupportLevels: () => <div data-testid="sl-stub" />, default: () => <div data-testid="sl-stub" /> }));
vi.mock('../components/LongTermBoard', () => ({ default: () => <div data-testid="lt-stub" /> }));

import ChartMaps, { NO_HOUSE_CONTROL_TABS } from './ChartMaps';
import { BURST_EXEMPT } from '../lib/momentumBurst';
import {
  CM_TABS, ENTERABLE_KIND, GAJJALA_TABS, GG_FAMILY_TABS, GG_WIDE_TABS, HIDDEN_CM_TABS, TAB_META, isBoardTab, isHiddenTab, isRetiredTab,
  parseTab,
} from '../lib/chartMaps';

const BANNED = ['b' + 'ounce', 'intrin' + 'sic', 'fair' + ' value', 'under' + 'valued', 'che' + 'ap', 'barg' + 'ain', 'A' + '\\+',
  'will' + ' reach', 'like' + 'ly', 'hit' + ' rate', 'track' + ' record', 'Bonde' + ' score', 'F' + 'UD'];
const BANNED_RE = new RegExp(BANNED.join('|'));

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

describe('🔭 the registry', () => {
  it('sits once, right after long_term and right before research_watch, which ipo follows', () => {
    expect(CM_TABS.filter((t) => t === 'analyst_targets')).toHaveLength(1);
    expect(CM_TABS.indexOf('analyst_targets')).toBe(CM_TABS.indexOf('long_term') + 1);
    // RE-PINNED 2026-12-28 — 🔬 research_watch between 🔭 analyst_targets and 🆕 ipo (research-watch spec §5.1)
    expect(CM_TABS.indexOf('research_watch')).toBe(CM_TABS.indexOf('analyst_targets') + 1);
    expect(CM_TABS.indexOf('ipo')).toBe(CM_TABS.indexOf('research_watch') + 1);
    expect(parseTab('analyst_targets')).toBe('analyst_targets');
  });
  it('NEGATIVE: near-miss spellings do not open it', () => {
    for (const raw of ['analyst', 'analyst-targets', 'analysttargets', 'analyst_target', 'targets']) expect(parseTab(raw)).not.toBe('analyst_targets');
  });
  it('NEGATIVE: not a tile board, not a Gajjala page, not hidden, not retired, no 🎯 read; the ⚡ pin is exempt with a reason', () => {
    expect(isBoardTab('analyst_targets')).toBe(false);
    for (const group of [GAJJALA_TABS, GG_FAMILY_TABS, GG_WIDE_TABS, [...HIDDEN_CM_TABS]]) expect(group).not.toContain('analyst_targets');
    expect(Object.keys(ENTERABLE_KIND)).not.toContain('analyst_targets');
    expect(isRetiredTab('analyst_targets')).toBe(false);
    expect(isHiddenTab('analyst_targets')).toBe(false);
    expect(BURST_EXEMPT.analyst_targets).toContain('served order');
    expect(NO_HOUSE_CONTROL_TABS).toContain('analyst_targets');
  });
  it('TAB_META: the label, his asks, research only; NEGATIVE: no banned word, no buy, no percentage typed', () => {
    expect(TAB_META.analyst_targets.label).toBe('\u{1F52D} Analyst Targets');
    const b = TAB_META.analyst_targets.blurb;
    expect(b.startsWith('\u{1F52D} ')).toBe(true);
    for (const w of ['get me a list of stocks that have high analyst rating vs they are not per analyst rating yet?',
      'MAKE SURE they have bonde sales check mark', 'nothing here is measured', 'Outside Gajjala’s playbook', 'Display only', 'Not advice']) {
      expect(b).toContain(w);
    }
    expect(b).not.toMatch(BANNED_RE);
    expect(b).not.toMatch(/\bbuy\b|\bsignals?\b(?! *—)|\d+\s*%/i);
  });
});

describe('🔭 the page', () => {
  it('?tab=analyst_targets mounts the tab, not the Support fallback, and fires NO /chart-maps board fetch', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: true };
    const { queryByTestId, container } = await mount('analyst_targets');
    expect(queryByTestId('att-stub')).not.toBeNull();
    expect(queryByTestId('sl-stub')).toBeNull();
    expect(boardCalls()).toEqual([]);
    const keys = tabKeys(container);
    expect(keys).toEqual(CM_TABS.filter((t) => !isRetiredTab(t) && !isHiddenTab(t)));
    expect(keys.indexOf('analyst_targets')).toBe(keys.indexOf('long_term') + 1);
  });
  it('offered to a loaded non-owner too (not owner-only)', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: false };
    const { queryByTestId, container } = await mount('analyst_targets');
    expect(tabKeys(container)).toContain('analyst_targets');
    expect(queryByTestId('att-stub')).not.toBeNull();
  });
  it('no 🧨 / 🩳 / 🎯 house Rules pills and no 🎯 Enterable box', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: true };
    const { container } = await mount('analyst_targets');
    expect(container.querySelectorAll('.cm-rules')).toHaveLength(0);
    expect(container.querySelector('.cm-enterable-bar')).toBeNull();
  });
  it('NEGATIVE: a board tab still fetches its board and keeps its house controls; 📅 Long Term still mounts its own board', async () => {
    USER.user = { email: 'x', is_admin: true, is_primary_admin: true };
    const a = await mount('zones');
    expect(boardCalls().length).toBeGreaterThan(0);
    expect(a.queryByTestId('att-stub')).toBeNull();
    expect(a.container.querySelectorAll('.cm-rules').length).toBeGreaterThanOrEqual(2);
    cleanup();
    const b = await mount('long_term');
    expect(b.queryByTestId('lt-stub')).not.toBeNull();
    expect(b.queryByTestId('att-stub')).toBeNull();
  });
});
