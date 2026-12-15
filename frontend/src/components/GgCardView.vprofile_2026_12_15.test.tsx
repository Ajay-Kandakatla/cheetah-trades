/* 📊🅰️ GgCardView — the opt-in `vp` (the 🅰️ Past A+ board's tick) draws the card's OWN served profile in ⤢ (2026-12-15,
 * spec aplusvp rev 2 §3.3 / §4 WP fe-wire). Ajay, verbatim: "Can I get volume profile in past A+ too please default on on
 * all the charts".
 * The REAL GgCardView + REAL PatternChart over a routed fetch stub; the payload = the REAL 11-27 WHLR card payload
 * (backend card_frames.build → JSON) carrying a REAL served block (the 12-06 Watch night fixture's CIGL, the same price
 * range). `./TvcChart` is a stub recording its props. Positive: `vp` on → `ggw-vp` drawn, the ⤢ menu's 📊 box checked with
 * the 🅰️ hover; TV pick → the chart's `vprofile` IS the parsed object. NEGATIVES: `vp.on` false → nothing drawn, box
 * unchecked; no `vp` → no layer, no box, and the closed view's markup equals the `vp` off markup; payload `vprofile: null`
 * → nothing; no extra GET. */
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import whlr from './__fixtures__/gajjala_card_frames_WHLR_2026_11_27.json';
import { GGC_PATH, ggcVProfileTitle } from '../lib/gajjalaCardView';
import { GGW_FRAME_DEFAULT } from '../lib/ggwFrames';
import type { GgTile } from '../lib/gajjala';
import { TvcScopeContext, resetTvcStoreForTests, type TvcScopeValue } from '../lib/tvcStore';
import { tvcPickForTests } from '../test/tvcPick';

vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
const chart = vi.hoisted(() => ({ props: [] as any[] }));
vi.mock('./TvcChart', () => ({
  default: (p: any) => { chart.props.push(p); return <div data-testid={`tvc-chart-${p.symbol}`} />; },
}));
const parsed = vi.hoisted(() => ({ list: [] as any[] }));
vi.mock('../lib/gajjalaCardView', async (importOriginal) => {
  const m: any = await importOriginal();
  return { ...m, parseGgc: (raw: unknown) => { const p = m.parseGgc(raw); parsed.list.push(p); return p; } };
});

import { GgCardView } from './GgCardView';

async function readRepo(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  return fs.readFileSync(`${(globalThis as any).process?.cwd?.() || '.'}/${rel}`, 'utf8');
}
const NIGHT: any = JSON.parse(await readRepo('src/components/__fixtures__/gajjala_watch_night_2026_12_06.json'));
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const SERVED = (): any => clone(NIGHT.at_night.rows.find((r: any) => r.symbol === 'CIGL').vprofile);

let vpServed: () => unknown = SERVED;
const fetchMock = vi.fn(async (url: string) => {
  const u = new URL(String(url), 'http://x');
  if (u.pathname.startsWith(GGC_PATH + '/')) {
    const p: any = clone(whlr as any);
    const v = vpServed();
    if (v !== undefined) p.vprofile = v;
    return { ok: true, status: 200, json: async () => p };
  }
  return { ok: true, status: 200, json: async () => ({}) };
});
const frameGets = () => fetchMock.mock.calls.filter(([u]) => String(u).includes(GGC_PATH + '/')).length;

function memStorage() {
  const m = new Map<string, string>();
  return { getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    get length() { return m.size; } };
}
const card = (): GgTile => ({
  symbol: 'WHLR', name: null, href: '/sepa/WHLR?tab=supply&tf=5m_today', bars: [], lines: [], bands: [], stats: [], why: '',
  tf: '5m', gajjala: { plan_text: null }, markers: [],
} as unknown as GgTile);
const fx = () => ({ stretch: [GGW_FRAME_DEFAULT], volAvg: false, toggleStretch: vi.fn(), toggleVolAvg: vi.fn() });
const OWNER: TvcScopeValue = { on: true, watch: false, owner: true };

function view(vp?: { on: boolean; toggle: () => void }, scope?: TvcScopeValue) {
  const v = <GgCardView card={card()} at="WHLR" variant="gajjala" boardSeq={1} onClose={() => {}} onStep={null} fx={fx()}
                        {...(vp ? { vp } : {})} />;
  const inner: ReactNode = scope ? <TvcScopeContext.Provider value={scope}>{v}</TvcScopeContext.Provider> : v;
  return render(<MemoryRouter>{inner}</MemoryRouter>);
}
const drawn = async () => {
  await waitFor(() => expect(document.querySelectorAll('.ggw-stretch .ggw-frame svg').length).toBeGreaterThan(0));
};
const vpLayers = () => document.querySelectorAll('[data-testid="ggw-vp"]');
const openMenu = () => fireEvent.click(screen.getByTestId('ggc-sframes-btn'));
const settle = () => act(async () => { await vi.dynamicImportSettled(); await new Promise((res) => setTimeout(res, 0)); });

beforeEach(() => {
  vi.stubGlobal('localStorage', memStorage());
  vi.stubGlobal('EventSource', class {});
  vi.stubGlobal('fetch', fetchMock);
  fetchMock.mockClear();
  vpServed = SERVED;
  chart.props.length = 0;
  parsed.list.length = 0;
  tvcPickForTests('house');
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); resetTvcStoreForTests(); document.body.style.overflow = ''; });

describe('📊🅰️ GgCardView `vp`', () => {
  it('vp on → ggw-vp drawn; the ⤢ menu\'s 📊 box checked with the 🅰️ hover; a click calls toggle', async () => {
    const toggle = vi.fn();
    view({ on: true, toggle });
    await drawn();
    await waitFor(() => expect(vpLayers().length).toBeGreaterThan(0));
    openMenu();
    const box = screen.getByTestId('ggc-sframes-vprofile') as HTMLInputElement;
    expect(box.checked).toBe(true);
    expect(box.closest('label')!.getAttribute('title')).toBe(ggcVProfileTitle());
    fireEvent.click(box);
    expect(toggle).toHaveBeenCalledTimes(1);
    expect(frameGets()).toBe(1);
  });
  it('TV pick → the chart\'s vprofile IS the parsed object (identity)', async () => {
    tvcPickForTests('tv');
    view({ on: true, toggle: vi.fn() }, OWNER);
    await waitFor(() => expect(parsed.list.some((p) => p?.state === 'ok')).toBe(true));
    await settle();
    const p = parsed.list.filter((x) => x?.state === 'ok').at(-1);
    expect(p.vprofile).toBeTruthy();
    const last = chart.props.filter((c) => c.symbol === 'WHLR').at(-1);
    expect(last).toBeTruthy();
    expect(last.vprofile).toBe(p.vprofile);
  });
  it('NEGATIVE TV pick with vp off → the chart gets null', async () => {
    tvcPickForTests('tv');
    view({ on: false, toggle: vi.fn() }, OWNER);
    await waitFor(() => expect(parsed.list.some((p) => p?.state === 'ok')).toBe(true));
    await settle();
    expect(chart.props.filter((c) => c.symbol === 'WHLR').at(-1)?.vprofile).toBeNull();
  });
  it('NEGATIVE vp.on false → nothing drawn, the box unchecked', async () => {
    view({ on: false, toggle: vi.fn() });
    await drawn();
    expect(vpLayers()).toHaveLength(0);
    openMenu();
    expect((screen.getByTestId('ggc-sframes-vprofile') as HTMLInputElement).checked).toBe(false);
  });
  it('NEGATIVE no vp → no layer, no 📊 box; the closed view\'s markup equals the vp-off markup (today\'s DOM)', async () => {
    view();
    await drawn();
    expect(vpLayers()).toHaveLength(0);
    const none = document.body.innerHTML;
    openMenu();
    expect(screen.queryByTestId('ggc-sframes-vprofile')).toBeNull();
    cleanup();
    view({ on: false, toggle: vi.fn() });
    await drawn();
    expect(document.body.innerHTML).toBe(none);
  });
  it('NEGATIVE TV pick and no vp → the chart gets null though the payload carries a block', async () => {
    tvcPickForTests('tv');
    view(undefined, OWNER);
    await waitFor(() => expect(parsed.list.some((p) => p?.state === 'ok' && p.vprofile)).toBe(true));
    await settle();
    expect(chart.props.filter((c) => c.symbol === 'WHLR').at(-1)?.vprofile).toBeNull();
  });
  it('NEGATIVE payload vprofile null (or key absent) → nothing drawn with vp on', async () => {
    for (const v of [null, undefined]) {
      vpServed = () => v;
      view({ on: true, toggle: vi.fn() });
      await drawn();
      expect(vpLayers()).toHaveLength(0);
      cleanup();
    }
  });
});
