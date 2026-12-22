/* 🧹 Gajjala tabs without the house ℹ️ Rules / 🎯 Enterable controls (Ajay 2026-11-28, on a screenshot of the 🎬 Replays
 * head: "remove these enterable and rules things from Gajjalas").
 *
 * Pinned on the real page (boards stubbed with a probe that prints what the 🎯 provider hands them):
 *  - every GG_FAMILY_TABS tab (🚩, 🧪 Audited, the retired 1-min, 👀 Watch, 🎬 Replays) draws no "Enterable only" box,
 *    no .cm-enterable-bar and no ℹ️ Rules pill (explosive / short_interest / enterable);
 *  - the 🎯 filter is INERT there — the provider hands enterableOnly=false, kind 'n/a' — with ?show= absent, with
 *    ?show=enterable (ON elsewhere) and with a legacy ?show=all, and the URL is never written (the stored choice is left alone);
 * NEGATIVES: zones / deep_demand / 🥇 Luk still draw the box and the pills; the provider hands them OFF by default
 * (2026-12-22, Ajay: "By default remove the enterable" → "Every Chart Maps tab"), ON under ?show=enterable and OFF
 * under a legacy ?show=all; GG_FAMILY_TABS has no luk and GAJJALA_TABS (the border rule) is unchanged. */
import { act, cleanup, render, waitFor } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { GAJJALA_TABS, GG_FAMILY_TABS, isGgFamilyTab } from '../lib/chartMaps';
import { _resetRulesInfoCache } from '../hooks/useRulesInfo';
import { ENTERABLE_ON_PARAM } from '../lib/enterable';

const USER = vi.hoisted(() => ({ user: null as null | Record<string, unknown> }));
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: USER.user, loading: false }) }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: vi.fn() }));
vi.mock('../hooks/useMyFeatures', () => ({
  useMyFeatures: () => ({ loaded: true, features: new Set(['chart-maps', 'catalysts']), catalog: [], email: null }),
}));
vi.mock('../components/PatternChart', () => ({ PatternChart: (p: any) => <div data-testid={`chart-${p.tile?.symbol}`} /> }));
vi.mock('../components/GrowthChip', () => ({ GrowthChip: () => <span /> }));
vi.mock('../components/ShortInterestChip', () => ({ ShortInterestChip: () => <span /> }));
vi.mock('../components/ExplosiveChip', () => ({ ExplosiveChip: () => <span /> }));
vi.mock('../components/EnterableChip', () => ({ EnterableChip: () => <span /> }));
vi.mock('../hooks/useBounceRoom', () => ({
  useBounceRoom: () => ({ map: new Map(), payload: null, loading: false, error: null, pending: 0 }),
}));
/* Every board the GG family (and Luk) mounts is a probe: it prints what the 🎯 provider hands it. */
vi.mock('../components/GajjalaBoard', async (orig) => {
  const real: any = await orig();
  const { useEnterableFilter } = await import('../hooks/useEnterableFilter');
  const Probe = () => { const f = useEnterableFilter(); return <div data-testid="probe" data-on={String(f.enterableOnly)} data-kind={String(f.kind)} />; };
  return { ...real, default: Probe };
});
vi.mock('../components/GajjalaWatchBoard', async () => {
  const { useEnterableFilter } = await import('../hooks/useEnterableFilter');
  return { default: () => { const f = useEnterableFilter(); return <div data-testid="probe" data-on={String(f.enterableOnly)} data-kind={String(f.kind)} />; } };
});
vi.mock('../components/ReplaysBoard', async () => {
  const { useEnterableFilter } = await import('../hooks/useEnterableFilter');
  return { default: () => { const f = useEnterableFilter(); return <div data-testid="probe" data-on={String(f.enterableOnly)} data-kind={String(f.kind)} />; } };
});
vi.mock('../components/LukBoard', async () => {
  const { useEnterableFilter } = await import('../hooks/useEnterableFilter');
  return { default: () => { const f = useEnterableFilter(); return <div data-testid="probe" data-on={String(f.enterableOnly)} data-kind={String(f.kind)} />; } };
});
vi.mock('../components/LongTermBoard', () => ({ default: () => <div data-testid="lt-stub" /> }));
vi.mock('../components/BondeBoard', () => ({ default: () => <div data-testid="bonde-stub" /> }));

import ChartMaps from './ChartMaps';

const OWNER = { email: 'owner@example.com', display_name: 'Owner', given_name: 'Owner', picture: null,
  is_default_user: false, is_admin: true, is_primary_admin: true };
/* Test data only — sentinels. */
const RULES = { sections: {
  explosive: { title: 'served explosive', emoji: '\u{1F9E8}', picks: ['p'], stops: [], alerts: [], note: 'n' },
  short_interest: { title: 'served si', emoji: '\u{1FA73}', picks: ['p'], stops: [], alerts: [], note: 'n' },
  enterable: { title: 'served enterable', emoji: '\u{1F3AF}', picks: ['p'], stops: [], alerts: [], note: 'n' },
  in_demand: { title: 'served in demand', emoji: '\u{1F7E2}', picks: ['p'], stops: [], alerts: [], note: 'n' },
  deep_demand: { title: 'served deep demand', emoji: '\u{1F7E2}', picks: ['p'], stops: [], alerts: [], note: 'n' },
} };
const PAGE_BOARD = (tab: string) => ({ tab, count: 0, matched: 0, scanned: 100, tiles: [], disclaimer: 'Study board.' });

let LS = new Map<string, string>();
const fakeStorage = () => ({
  getItem: (k: string) => (LS.has(k) ? (LS.get(k) as string) : null),
  setItem: (k: string, v: string) => { LS.set(k, String(v)); },
  removeItem: (k: string) => { LS.delete(k); },
  clear: () => { LS.clear(); },
  key: (i: number) => Array.from(LS.keys())[i] ?? null,
  get length() { return LS.size; },
});

function stub() {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const u = new URL(String(url), 'http://x');
    const ok = (body: any) => ({ ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(body)) });
    if (u.pathname.endsWith('/supply-demand/rules')) return ok(RULES);
    if (u.pathname.endsWith('/chart-maps')) return ok(PAGE_BOARD(u.searchParams.get('tab') || 'zones'));
    return ok({});
  }));
}

function Loc() {
  const l = useLocation();
  return <output data-testid="loc">{l.search}</output>;
}
const page = (q: string) => render(
  <MemoryRouter initialEntries={[`/chart-maps?${q}`]}><Loc /><ChartMaps /></MemoryRouter>);
const settle = (ms = 40) => act(() => new Promise<void>((r) => setTimeout(r, ms)));
const byId = (c: HTMLElement, id: string) => c.querySelector(`[data-testid="${id}"]`) as HTMLElement | null;
const pills = (c: HTMLElement) => c.querySelectorAll('[data-testid="rules-info-pill"]');
const box = (c: HTMLElement) => c.querySelector('.cm-enterable-bar input[type="checkbox"]') as HTMLInputElement | null;
const showParam = (c: HTMLElement) => new URLSearchParams(byId(c, 'loc')!.textContent || '').get('show');

beforeEach(() => {
  LS = new Map();
  vi.stubGlobal('localStorage', fakeStorage());
  _resetRulesInfoCache();
  USER.user = OWNER;
  stub();
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  USER.user = null;
});

describe('GG_FAMILY_TABS — defined once', () => {
  it('is the three 🚩 board pages + 👀 Watch + 🅰️ A+ + 🎬 Replays; isGgFamilyTab agrees', () => {
    // RE-PINNED 2026-12-13 — 🅰️ gajjala_aplus joins the family right after 👀 Watch (ptag spec §3.3: the 🚩 board locked to one sub; no house ⓘ Rules / 🎯 Enterable)
    expect(GG_FAMILY_TABS).toEqual(['gajjala', 'gajjala_audited', 'gajjala_1m', 'gajjala_watch', 'gajjala_aplus', 'replays']);
    for (const t of GG_FAMILY_TABS) expect(isGgFamilyTab(t)).toBe(true);
  });
  it('NEGATIVE: luk / zones / null / unknown are not in it; GAJJALA_TABS (the border rule) is unchanged', () => {
    for (const t of ['luk', 'zones', 'deep_demand', 'long_term', '', 'gajjala_x']) expect(isGgFamilyTab(t)).toBe(false);
    expect(isGgFamilyTab(null)).toBe(false);
    expect(isGgFamilyTab(undefined)).toBe(false);
    expect(GAJJALA_TABS).toEqual(['gajjala', 'gajjala_audited', 'gajjala_1m']);
  });
});

describe('every Gajjala-family tab: no ℹ️ Rules, no 🎯 box, the 🎯 filter inert (2026-11-28)', () => {
  for (const tab of ['gajjala', 'gajjala_audited', 'gajjala_1m', 'gajjala_watch', 'replays']) {
    for (const show of [null, 'all', ENTERABLE_ON_PARAM] as const) {
      it(`?tab=${tab}${show ? `&show=${show}` : ''}: no pill, no box; provider OFF / n/a; ?show= untouched`, async () => {
        const { container } = page(`tab=${tab}${show ? `&show=${show}` : ''}`);
        await waitFor(() => expect(byId(container, 'probe')).not.toBeNull());
        await settle();
        expect(pills(container)).toHaveLength(0);
        expect(box(container)).toBeNull();
        expect(container.querySelector('.cm-enterable-bar')).toBeNull();
        expect(container.textContent).not.toContain('Enterable only');
        const probe = byId(container, 'probe')!;
        expect(probe.getAttribute('data-on')).toBe('false');
        expect(probe.getAttribute('data-kind')).toBe('n/a');
        // the stored choice is never rewritten on a GG tab
        expect(showParam(container)).toBe(show);
      });
    }
  }
});

describe('NEGATIVE: non-Gajjala tabs and 🥇 Luk keep both controls (2026-11-28)', () => {
  for (const tab of ['zones', 'deep_demand']) {
    it(`?tab=${tab}: the 🎯 box (unticked by default, no ?show=) and the explosive / short_interest / enterable pills are there`, async () => {
      const { container } = page(`tab=${tab}`);
      await waitFor(() => expect(pills(container).length).toBeGreaterThanOrEqual(3));
      await waitFor(() => expect(box(container)).not.toBeNull());
      expect(box(container)!.checked).toBe(false);
      expect(container.querySelectorAll('.cm-enterable-bar')).toHaveLength(1);
      expect(showParam(container)).toBeNull();
    });

    it(`?tab=${tab}&show=${ENTERABLE_ON_PARAM}: the 🎯 box is ticked and the URL keeps the ON value`, async () => {
      const { container } = page(`tab=${tab}&show=${ENTERABLE_ON_PARAM}`);
      await waitFor(() => expect(box(container)).not.toBeNull());
      expect(box(container)!.checked).toBe(true);
      expect(container.querySelectorAll('.cm-enterable-bar')).toHaveLength(1);
      expect(showParam(container)).toBe(ENTERABLE_ON_PARAM);
    });
  }

  it('?tab=luk: the box and the three house pills are still there; the provider hands Luk OFF by default, not n/a', async () => {
    const { container } = page('tab=luk');
    await waitFor(() => expect(byId(container, 'probe')).not.toBeNull());
    await waitFor(() => expect(pills(container).length).toBeGreaterThanOrEqual(3));
    expect(box(container)).not.toBeNull();
    expect(box(container)!.checked).toBe(false);
    const probe = byId(container, 'probe')!;
    expect(probe.getAttribute('data-on')).toBe('false');
    expect(probe.getAttribute('data-kind')).not.toBe('n/a');
    expect(showParam(container)).toBeNull();
  });

  it(`?tab=luk&show=${ENTERABLE_ON_PARAM}: the provider hands Luk ON, not n/a (the GG inert rule does not leak)`, async () => {
    const { container } = page(`tab=luk&show=${ENTERABLE_ON_PARAM}`);
    await waitFor(() => expect(byId(container, 'probe')).not.toBeNull());
    await waitFor(() => expect(box(container)).not.toBeNull());
    expect(box(container)!.checked).toBe(true);
    const probe = byId(container, 'probe')!;
    expect(probe.getAttribute('data-on')).toBe('true');
    expect(probe.getAttribute('data-kind')).not.toBe('n/a');
  });

  it('?tab=luk&show=all: a legacy ?show=all still reads OFF on Luk', async () => {
    const { container } = page('tab=luk&show=all');
    await waitFor(() => expect(byId(container, 'probe')).not.toBeNull());
    await waitFor(() => expect(box(container)).not.toBeNull());
    expect(box(container)!.checked).toBe(false);
    expect(byId(container, 'probe')!.getAttribute('data-on')).toBe('false');
  });

  it('the stored choice survives a GG visit: ?show=enterable stays ON on zones, no ?show= / ?show=all stays OFF', async () => {
    const ggOn = page(`tab=gajjala&show=${ENTERABLE_ON_PARAM}`);
    await waitFor(() => expect(byId(ggOn.container, 'probe')).not.toBeNull());
    await settle();
    expect(showParam(ggOn.container)).toBe(ENTERABLE_ON_PARAM);
    cleanup();
    const zOn = page(`tab=zones&show=${ENTERABLE_ON_PARAM}`);
    await waitFor(() => expect(box(zOn.container)).not.toBeNull());
    expect(box(zOn.container)!.checked).toBe(true);
    cleanup();
    const gg = page('tab=gajjala');
    await waitFor(() => expect(byId(gg.container, 'probe')).not.toBeNull());
    await settle();
    expect(showParam(gg.container)).toBeNull();
    cleanup();
    const z = page('tab=zones');
    await waitFor(() => expect(box(z.container)).not.toBeNull());
    expect(box(z.container)!.checked).toBe(false);
    cleanup();
    const ggOff = page('tab=gajjala&show=all');
    await waitFor(() => expect(byId(ggOff.container, 'probe')).not.toBeNull());
    await settle();
    expect(showParam(ggOff.container)).toBe('all');
    cleanup();
    const zOff = page('tab=zones&show=all');
    await waitFor(() => expect(box(zOff.container)).not.toBeNull());
    expect(box(zOff.container)!.checked).toBe(false);
  });
});
