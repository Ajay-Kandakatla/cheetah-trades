/* 🔬 Research Watch List on the Chart Maps page (2026-12-28, research-watch spec §4, §5.1). Dot, for Ajay: "a separate BNF-style
 * shared Watch List that he and Dot can both use". The real page AND the real tab, fetch stubbed: the tab sits once between
 * 🔭 Analyst Targets and 🆕 IPOs, and only the primary owner reaches it, in both places a tab can be reached (the strip and the
 * ?tab= link). NEGATIVES: a loaded non-owner lands on the first tab and nothing is asked of the server for this list; never a
 * Gajjala page, never a tile board; the add link's parameters do not travel to another tab. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

const USER = vi.hoisted(() => ({ user: null as null | Record<string, unknown>, loading: false }));
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: USER.user, loading: USER.loading }) }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: vi.fn() }));
vi.mock('../hooks/useMyFeatures', () => ({
  useMyFeatures: () => ({ loaded: true, features: new Set(['chart-maps', 'catalysts']), catalog: [], email: null }),
}));
vi.mock('../components/AnalystTargetsTab', () => ({ default: () => <div data-testid="att-stub" /> }));
vi.mock('../components/SupportLevels', () => ({ SupportLevels: () => <div data-testid="sl-stub" />, default: () => <div data-testid="sl-stub" /> }));

import ChartMaps, { NO_HOUSE_CONTROL_TABS } from './ChartMaps';
import { BURST_EXEMPT } from '../lib/momentumBurst';
import {
  CM_TABS, DEFAULT_TAB, ENTERABLE_KIND, GAJJALA_TABS, GG_FAMILY_TABS, GG_WIDE_TABS, HIDDEN_CM_TABS, TAB_META, isBoardTab, isHiddenTab,
  isRetiredTab, parseTab, tabSearch,
} from '../lib/chartMaps';
import { RW_OWN_PARAMS } from '../lib/researchWatch';

const TAB = 'research_watch';
const BOARD = { tab: 'zones', count: 0, matched: 0, scanned: 100, tiles: [], disclaimer: 'Study board.' };
const ANSWER = {
  status: 'ready', headline: 'served headline', writes: { on: true }, limits: { reason_max: 40, note_max: 30, label_max: 20 },
  counts: { archived: 0, line: '0 pins (served)' }, groups: [{ key: 'one', label: 'One', active: 0, archived: 0, line: 'no active pin' }],
  params: { group: 'one', status: 'active' }, lines: {},
  list: { group: 'one', status: 'active', page: { number: 1, pages: 1, size: 25, total: 0, from: 0, to: 0 }, rows: [] },
};
let calls: ReturnType<typeof vi.fn>;
beforeEach(() => {
  calls = vi.fn(async (u: RequestInfo | URL) => {
    const url = String(u);
    const body = url.includes('/chart-maps/research-watch') ? ANSWER : url.includes('/chart-maps?') ? BOARD : {};
    return { ok: true, status: 200, json: async () => body } as unknown as Response;
  });
  vi.stubGlobal('fetch', calls);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

async function mount(search = `?tab=${TAB}`) {
  const r = render(<MemoryRouter initialEntries={[`/chart-maps${search}`]}><ChartMaps /></MemoryRouter>);
  await act(async () => { await new Promise((res) => setTimeout(res, 20)); });
  return r;
}
const links = (c: HTMLElement) => Array.from(c.querySelectorAll<HTMLAnchorElement>('.cm-tabs > a'));
const keyOf = (a: HTMLAnchorElement) => new URLSearchParams(a.getAttribute('href')!.slice(1)).get('tab');
const tabKeys = (c: HTMLElement) => links(c).map(keyOf);
const selected = (c: HTMLElement) => { const a = links(c).find((x) => x.getAttribute('aria-selected') === 'true'); return a ? keyOf(a) : null; };
const mine = () => calls.mock.calls.filter((c) => String(c[0]).includes('research-watch'));
const owner = () => { USER.user = { email: 'x', is_admin: true, is_primary_admin: true }; USER.loading = false; };
const coOwner = () => { USER.user = { email: 'x', is_admin: true, is_primary_admin: false }; USER.loading = false; };

describe('🔬 the registry', () => {
  it('sits once, right after analyst_targets and right before ipo', () => {
    expect(CM_TABS.filter((t) => t === TAB)).toHaveLength(1);
    expect(CM_TABS.indexOf(TAB)).toBe(CM_TABS.indexOf('analyst_targets') + 1);
    expect(CM_TABS.indexOf('ipo')).toBe(CM_TABS.indexOf(TAB) + 1);
    expect(parseTab(TAB)).toBe(TAB);
  });
  it('NEGATIVE: near-miss spellings do not open it', () => {
    for (const raw of ['research', 'research-watch', 'researchwatch', 'watch', 'watch_list']) expect(parseTab(raw)).toBe(DEFAULT_TAB);
  });
  it('NEGATIVE: not a tile board, not a Gajjala page, not hidden, not retired, no 🎯 read; the ⚡ pin is exempt with a reason', () => {
    expect(isBoardTab(TAB)).toBe(false);
    for (const g of [GAJJALA_TABS, GG_FAMILY_TABS, GG_WIDE_TABS, HIDDEN_CM_TABS]) expect(g).not.toContain(TAB);
    expect(Object.keys(ENTERABLE_KIND)).not.toContain(TAB);
    expect([isRetiredTab(TAB), isHiddenTab(TAB)]).toEqual([false, false]);
    expect(BURST_EXEMPT[TAB]).toContain('served order');
    expect(NO_HOUSE_CONTROL_TABS).toContain(TAB);
  });
  it('the label and the blurb: the ask as Dot wrote it, research only; NEGATIVE: no address, no figure, no claim', () => {
    expect(TAB_META[TAB].label).toBe('\u{1F52C} Research Watch List');
    const b = TAB_META[TAB].blurb;
    for (const w of ['Dot, for you', 'a separate BNF-style shared Watch List that he and Dot can both use', 'A pin stays until you archive it',
      'nothing here is measured', 'Shown to the account owner only', 'Outside Gajjala’s playbook', 'Display only', 'Not advice']) expect(b, w).toContain(w);
    expect(b).not.toMatch(/@|\bbuy\b|\blikely\b|\d+\s*%|\$\d/i);
  });
});

describe('🔬 the owner gate, in both places', () => {
  it('the owner: on the strip, the link opens it, one read of its own and no board read', async () => {
    owner();
    const { container, queryByTestId } = await mount();
    expect(tabKeys(container)).toEqual(CM_TABS.filter((t) => !isRetiredTab(t) && !isHiddenTab(t)));
    expect(selected(container)).toBe(TAB);
    expect(queryByTestId('rw-count-line')!.textContent).toBe('0 pins (served)');
    expect(queryByTestId('sl-stub')).toBeNull();
    expect(mine()).toHaveLength(1);
    expect(calls.mock.calls.some((c) => /\/chart-maps\?/.test(String(c[0])))).toBe(false);
  });
  it('while the account loads the link does not bounce', async () => {
    USER.user = null; USER.loading = true;
    expect(selected((await mount()).container)).toBe(TAB);
  });
  it('NEGATIVE: a loaded co-owner has no such tab; the link, a filled-in one too, lands on the first tab and asks nothing', async () => {
    coOwner();
    for (const search of [`?tab=${TAB}`, `?tab=${TAB}&rw_add=ZZAB&rw_group=one&rw_reason=look`]) {
      const { container } = await mount(search);
      expect(tabKeys(container)).not.toContain(TAB);
      expect(selected(container)).toBe(DEFAULT_TAB);
      expect(container.querySelector('.rw-board')).toBeNull();
      expect(container.textContent).not.toContain('Research Watch List');
      expect(mine()).toEqual([]);
      cleanup();
    }
  });
  it('NEGATIVE: the same when nobody is signed in', async () => {
    USER.user = null; USER.loading = false;
    const { container } = await mount();
    expect(tabKeys(container)).not.toContain(TAB);
    expect(selected(container)).toBe(DEFAULT_TAB);
    expect(mine()).toEqual([]);
  });
  it('NEGATIVE: only this tab is taken away: a co-owner still gets 🔭 beside it, and 🔭 does not open it', async () => {
    coOwner();
    const { container, queryByTestId } = await mount('?tab=analyst_targets');
    expect(tabKeys(container)).toContain('analyst_targets');
    expect(queryByTestId('att-stub')).not.toBeNull();
    expect(mine()).toEqual([]);
  });
});

describe('🔬 the page around it', () => {
  it('no 🧨 / 🩳 / 🎯 house controls; NEGATIVE: a board tab keeps them', async () => {
    owner();
    const a = (await mount()).container;
    expect(a.querySelectorAll('.cm-rules')).toHaveLength(0);
    expect(a.querySelector('.cm-enterable-bar')).toBeNull();
    cleanup();
    expect((await mount('?tab=zones')).container.querySelectorAll('.cm-rules').length).toBeGreaterThanOrEqual(2);
  });
  it('a filled-in link opens the form and sends nothing; changing tab drops its three parameters', async () => {
    owner();
    const { container } = await mount(`?tab=${TAB}&rw_add=ZZAB&rw_group=one&rw_reason=look&universe=full`);
    expect(Array.from(container.querySelectorAll('input')).some((i) => i.value === 'ZZAB')).toBe(true);
    expect(calls.mock.calls.some((c) => c[1]?.method === 'POST')).toBe(false);
    const next = links(container).find((a) => keyOf(a) === 'analyst_targets')!;
    expect(next.getAttribute('href')).not.toContain('rw_');
    expect(next.getAttribute('href')).toContain('universe=full');
    await act(async () => { fireEvent.click(next); await new Promise((res) => setTimeout(res, 20)); });
    expect(selected(container)).toBe('analyst_targets');
    expect(links(container).some((a) => a.getAttribute('href')!.includes('rw_'))).toBe(false);
  });
  it('tabSearch: dropped on the way in and out, kept on the tab itself; NEGATIVE: another crossing leaves them alone', () => {
    const q = (tab: string) => new URLSearchParams(`tab=${tab}&${RW_OWN_PARAMS.map((k) => `${k}=x`).join('&')}`);
    const left = (from: string, to: Parameters<typeof tabSearch>[1]) => RW_OWN_PARAMS.filter((k) => new URLSearchParams(tabSearch(q(from), to)).has(k));
    expect(left(TAB, 'zones')).toEqual([]);
    expect(left('zones', TAB)).toEqual([]);
    expect(left(TAB, TAB)).toEqual([...RW_OWN_PARAMS]);
    expect(left('vcp', 'zones')).toEqual([...RW_OWN_PARAMS]);
  });
});
