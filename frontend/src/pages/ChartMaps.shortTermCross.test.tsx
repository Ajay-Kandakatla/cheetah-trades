/* ✂️ Short-Term Cross on the Chart Maps page (2026-12-30, st_cross spec rev 2 §3.9, WP-5). Ajay via Dot: "plan/build
 * research-only Short-Term Cross view" · "do not deploy unvalidated research". The real page AND the real tab, fetch stubbed: the
 * tab is in the order between 🏛️ POTUS and Catalysts but on nobody's strip, and only its link opens it. NEGATIVES: no other tab
 * mounts it or asks for it, a near-miss spelling does not open it, never a tile board or a Gajjala page, no ✨ entry while hidden. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

const USER = vi.hoisted(() => ({ user: null as null | Record<string, unknown>, loading: false }));
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: USER.user, loading: USER.loading }) }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: vi.fn() }));
vi.mock('../hooks/useMyFeatures', () => ({
  useMyFeatures: () => ({ loaded: true, features: new Set(['chart-maps', 'catalysts']), catalog: [], email: null }),
}));
vi.mock('../components/PotusBoard', () => ({ PotusBoard: () => <div data-testid="pt-stub" />, default: () => <div data-testid="pt-stub" /> }));
vi.mock('../components/SupportLevels', () => ({ SupportLevels: () => <div data-testid="sl-stub" />, default: () => <div data-testid="sl-stub" /> }));

import ChartMaps, { NO_HOUSE_CONTROL_TABS } from './ChartMaps';
import { BURST_EXEMPT } from '../lib/momentumBurst';
import { NEW_FEATURES } from '../lib/newFeatures';
import {
  CM_TABS, DEFAULT_TAB, ENTERABLE_KIND, GAJJALA_TABS, GG_FAMILY_TABS, GG_WIDE_TABS, HIDDEN_CM_TABS, TAB_META, isBoardTab, isHiddenTab,
  isRetiredTab, isTvcTab, parseTab,
} from '../lib/chartMaps';

const TAB = 'short_term_cross';
const BOARD = { tab: 'zones', count: 0, matched: 0, scanned: 100, tiles: [], disclaimer: 'Study board.' };
const FIXTURE = '../backend/tests/fixtures/short_term_cross_served_2026_12_30.json';
const FS = 'node:fs';
let served: Record<string, any>;   // eslint-disable-line @typescript-eslint/no-explicit-any
let body: unknown;
let calls: ReturnType<typeof vi.fn>;
beforeEach(async () => {
  const fs = await import(/* @vite-ignore */ FS);
  served = JSON.parse(fs.readFileSync(FIXTURE, 'utf8'));
  body = served.off;
  calls = vi.fn(async (u: RequestInfo | URL) => {
    const url = String(u);
    const answer = url.includes('/chart-maps/short-term-cross') ? body : url.includes('/chart-maps?') ? BOARD : {};
    return { ok: true, status: 200, json: async () => answer } as unknown as Response;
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
const tabKeys = (c: HTMLElement) => links(c).map((a) => new URLSearchParams(a.getAttribute('href')!.slice(1)).get('tab'));
const mine = () => calls.mock.calls.filter((c) => String(c[0]).includes('short-term-cross'));
const owner = () => { USER.user = { email: 'x', is_admin: true, is_primary_admin: true }; USER.loading = false; };
const coOwner = () => { USER.user = { email: 'x', is_admin: true, is_primary_admin: false }; USER.loading = false; };
const loading = () => { USER.user = null; USER.loading = true; };
const nobody = () => { USER.user = null; USER.loading = false; };

describe('✂️ the registry', () => {
  it('sits once, between potus and catalysts, hidden and not retired', () => {
    expect(CM_TABS.filter((t) => t === TAB)).toHaveLength(1);
    expect(CM_TABS.indexOf(TAB)).toBe(CM_TABS.indexOf('potus') + 1);
    expect(CM_TABS.indexOf('catalysts')).toBe(CM_TABS.indexOf(TAB) + 1);
    expect(HIDDEN_CM_TABS).toContain(TAB);
    expect([isHiddenTab(TAB), isRetiredTab(TAB)]).toEqual([true, false]);
    expect(parseTab(TAB)).toBe(TAB);
  });
  it('NEGATIVE: near-miss spellings do not open it', () => {
    for (const raw of ['short-term-cross', 'shorttermcross', 'short_term', 'cross', 'st_cross']) expect(parseTab(raw)).toBe(DEFAULT_TAB);
  });
  it('NEGATIVE: not a tile board, not a Gajjala page, no 🎯 read; the ⚡ pin is exempt with a reason', () => {
    expect(isBoardTab(TAB)).toBe(false);
    expect(isTvcTab(TAB)).toBe(false);
    for (const g of [GAJJALA_TABS, GG_FAMILY_TABS, GG_WIDE_TABS]) expect(g).not.toContain(TAB);
    expect(Object.keys(ENTERABLE_KIND)).not.toContain(TAB);
    expect(BURST_EXEMPT[TAB]).toContain('served order');
    expect(NO_HOUSE_CONTROL_TABS).toContain(TAB);
  });
  it('the label and the blurb: the ask as Dot wrote it, not measured; NEGATIVE: no figure, no claim, not Golden Cross', () => {
    expect(TAB_META[TAB].label).toBe('✂️ Short-Term Cross');
    const b = TAB_META[TAB].blurb;
    for (const w of ['Dot, for you', 'research-only Short-Term Cross view', 'not measured', 'says nothing about what the price will do',
      'Shown to the account owner only', 'Outside Gajjala’s playbook', 'Display only', 'Not advice']) expect(b, w).toContain(w);
    expect(b).not.toMatch(/@|\bbuy\b|\blikely\b|\d+\s*%|\$\d|bounce/i);
    expect(TAB_META.golden_cross.label).toBe('\u{1F4C8} Golden Cross');
  });
  it('NEGATIVE: no ✨ entry names it or links to it while it is hidden', () => {
    expect(NEW_FEATURES.length).toBeGreaterThan(0);
    expect(JSON.stringify(NEW_FEATURES)).not.toMatch(/short_term_cross|short-term-cross|Short-Term Cross/i);
  });
});

describe('✂️ the strip has no such tab', () => {
  it.each([['the owner', owner], ['a co-owner', coOwner], ['while the account loads', loading], ['nobody signed in', nobody]])('%s: not on the strip, not asked for', async (_who, as) => {
    as();
    const { container } = await mount('');
    expect(tabKeys(container).length).toBeGreaterThan(0);
    expect(tabKeys(container)).not.toContain(TAB);
    expect(links(container).some((a) => (a.textContent || '').includes('Short-Term Cross'))).toBe(false);
    expect(mine()).toEqual([]);
  });
  it('NEGATIVE: nothing else left the strip: potus and catalysts are now neighbours on it, winners is last', async () => {
    owner();
    const keys = tabKeys((await mount('')).container);
    expect(keys).toEqual(CM_TABS.filter((t) => !isRetiredTab(t) && !isHiddenTab(t)));
    expect(keys.indexOf('catalysts')).toBe(keys.indexOf('potus') + 1);
    expect(keys[keys.length - 1]).toBe('winners');
  });
});

describe('✂️ ?tab=short_term_cross', () => {
  it('as shipped the server says off: one read, one line, no table, no board read, no tab selected', async () => {
    owner();
    const { container, queryByTestId } = await mount();
    const board = container.querySelector<HTMLElement>('.stc-board')!;
    expect(board.dataset.state).toBe('off');
    expect(board.textContent).toBe('This view is off.');
    expect(container.querySelector('table')).toBeNull();
    expect(queryByTestId('sl-stub')).toBeNull();
    expect(mine()).toHaveLength(1);
    expect(calls.mock.calls.some((c) => /\/chart-maps\?/.test(String(c[0])))).toBe(false);
    expect(tabKeys(container)).not.toContain(TAB);
    expect(container.querySelector('.cm-tabs > a[aria-selected="true"]')).toBeNull();
  });
  it('a co-owner gets the same page: hidden is not owner-gated, the server answers off', async () => {
    coOwner();
    expect((await mount()).container.querySelector<HTMLElement>('.stc-board')!.dataset.state).toBe('off');
  });
  it('a ready answer draws its rows under the not-measured banner, with no 🧨 / 🩳 / 🎯 house controls', async () => {
    owner();
    body = served.ready;
    const { container, getByTestId } = await mount();
    expect(getByTestId('stc-banner').textContent).toBe(served.ready.banner);
    expect(container.querySelectorAll('.stc-board tbody tr')).toHaveLength(served.ready.rows.length);
    expect(container.querySelectorAll('.cm-rules')).toHaveLength(0);
    expect(container.querySelector('.cm-enterable-bar')).toBeNull();
  });
  it('NEGATIVE: its neighbour potus mounts its own board and never asks for this list', async () => {
    owner();
    const { container, queryByTestId } = await mount('?tab=potus');
    expect(queryByTestId('pt-stub')).not.toBeNull();
    expect(container.querySelector('.stc-board')).toBeNull();
    expect(mine()).toEqual([]);
  });
});
