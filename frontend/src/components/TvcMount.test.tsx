/* ⇄ TvcMount — the allowed hook, the ONE top switch, the host and the boundary.
 * 2026-12-06 (spec tvchart rev 2 §3.6, WP fe-mount) — Ajay: "Give me a toggle for traderview.. I will add the indicators
 * manually."
 * 2026-12-07 (spec tvdefault rev 2 §3.7 / §4.3, WP fe-mount) — Ajay: "Can you default trading view on the top not the button
 * on the chart itself the house button but on the top." · "Also make it available on all Gajjals tabs and hide the gajjals
 * audited tab.. Not using it".
 * `./TvcChart` is mocked (a stub that records its props). NEGATIVES FIRST: no TvcScopeContext provider → not allowed and
 * no switch; `on: false` / no owner signal / denied → not allowed; an out-of-window host mounts no chart; no observer / a
 * null margin → mounted (fail open); a throwing chart takes down its own box only; the per-card chip is gone. */
import { act, cleanup, fireEvent, render, renderHook, screen } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import * as Mount from './TvcMount';
import { TvcBoundary, TvcHost, TvcTopSwitch, useTvcAllowed, useTvcShown } from './TvcMount';
import {
  TVC_CHART_KEY, TvcScopeContext, resetTvcStoreForTests, tvcDeny, useTvcCardHouse, useTvcChart, type TvcScopeValue,
} from '../lib/tvcStore';
import { TVC_WORDS } from '../lib/tvcBars';
import { GGW_STRETCH } from '../lib/gajjalaWatch';
import type { TvcLevel } from '../lib/tvcLevels';

const chart = vi.hoisted(() => ({ props: [] as any[], throwFor: new Set<string>() }));
vi.mock('./TvcChart', () => ({
  default: (p: any) => {
    chart.props.push(p);
    if (chart.throwFor.has(p.symbol)) throw new Error('boom');
    return <div data-testid={`tvc-chart-${p.symbol}`}>{`${p.symbol} ${JSON.stringify(p.levels ?? null)}`}</div>;
  },
}));
const margin = vi.hoisted(() => ({ value: '50% 0px' as string | null }));
vi.mock('../lib/ggwScroll', async (orig) => {
  const m = await orig<typeof import('../lib/ggwScroll')>();
  return { ...m, get GGW_NEAR_MARGIN() { return margin.value; } };
});

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
const noComments = (t: string) => t.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:])\/\/[^\n]*/g, '$1');

/** An IntersectionObserver stub: records instances; `fire(el, on)` reports the box in / out of the window. */
class IO {
  static all: IO[] = [];
  els: Element[] = [];
  constructor(public cb: IntersectionObserverCallback, public opts?: IntersectionObserverInit) { IO.all.push(this); }
  observe(el: Element) { this.els.push(el); }
  unobserve() {}
  disconnect() { this.els = []; }
  takeRecords() { return []; }
  static fire(el: Element, on: boolean) {
    for (const o of IO.all) if (o.els.includes(el)) {
      act(() => o.cb([{ target: el, isIntersecting: on } as unknown as IntersectionObserverEntry], o as unknown as IntersectionObserver));
    }
  }
}

function memStorage() {
  const m = new Map<string, string>();
  return { getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    get length() { return m.size; } };
}

const WATCH: TvcScopeValue = { on: true, watch: true, owner: false };
const OWNER: TvcScopeValue = { on: true, watch: false, owner: true };
const scoped = (v: TvcScopeValue | null) => ({ children }: { children?: ReactNode }) => (
  <TvcScopeContext.Provider value={v}>{children}</TvcScopeContext.Provider>
);
const inScope = (v: TvcScopeValue | null, node: ReactNode) => <TvcScopeContext.Provider value={v}>{node}</TvcScopeContext.Provider>;
const allowedIn = (v: TvcScopeValue | null) => renderHook(() => useTvcAllowed(), { wrapper: scoped(v) }).result.current;

beforeEach(() => {
  vi.stubGlobal('localStorage', memStorage());
  resetTvcStoreForTests();
  chart.props.length = 0; chart.throwFor.clear(); margin.value = '50% 0px'; IO.all = [];
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); resetTvcStoreForTests(); });

describe('useTvcAllowed — fails CLOSED on the page scope', () => {
  it('NEGATIVE: no provider → false, zero fetches', () => {
    const f = vi.fn(); vi.stubGlobal('fetch', f);
    expect(renderHook(() => useTvcAllowed()).result.current).toBe(false);
    expect(f).not.toHaveBeenCalled();
  });
  it('NEGATIVE: on false → false even for the Watch and the owner', () => {
    expect(allowedIn({ on: false, watch: true, owner: true })).toBe(false);
    expect(allowedIn({ on: false, watch: false, owner: false })).toBe(false);
  });
  it('on + watch → true; on + owner → true', () => {
    expect(allowedIn(WATCH)).toBe(true);
    expect(allowedIn(OWNER)).toBe(true);
  });
  it('NEGATIVE: on, not the Watch, not the owner → false (TVC_AUDIENCE is owner)', () => {
    expect(allowedIn({ on: true, watch: false, owner: false })).toBe(false);
  });
  it('NEGATIVE: denied → false in every case', () => {
    act(() => tvcDeny());
    for (const v of [WATCH, OWNER, { on: true, watch: true, owner: true }, { on: true, watch: false, owner: false }, null]) {
      expect(allowedIn(v)).toBe(false);
    }
  });
  it('useTvcShown = allowed AND pick tv AND not fallen back; NEGATIVE: not allowed / house / fallen → false', () => {
    const shown = (sym: string, v: TvcScopeValue | null) =>
      renderHook(() => useTvcShown(sym), { wrapper: scoped(v) }).result.current;
    expect(shown('MU', WATCH)).toBe(true);                       // TV is the default — no tap
    expect(shown('MU', null)).toBe(false);
    expect(shown('MU', { on: true, watch: false, owner: false })).toBe(false);
    const c = renderHook(() => useTvcChart());
    act(() => c.result.current.setChart('house'));
    expect(shown('MU', WATCH)).toBe(false);
    act(() => c.result.current.setChart('tv'));
    const h = renderHook(() => useTvcCardHouse('MU'));
    act(() => h.result.current.fall());
    expect(shown('MU', WATCH)).toBe(false);
    expect(shown('AMD', WATCH)).toBe(true);
  });
});

describe('TvcTopSwitch — the ONE switch at the top', () => {
  it('NEGATIVE: renders nothing when not allowed (no provider, on false, no owner signal, denied)', () => {
    for (const v of [null, { on: false, watch: true, owner: true }, { on: true, watch: false, owner: false }]) {
      const { container } = render(inScope(v, <TvcTopSwitch kind="ggw" />));
      expect(container.innerHTML).toBe('');
      cleanup();
    }
    act(() => tvcDeny());
    const { container } = render(inScope(WATCH, <TvcTopSwitch kind="phase" />));
    expect(container.innerHTML).toBe('');
  });
  it('allowed → a group labelled "Chart"; TV pressed by default, House not', () => {
    render(inScope(WATCH, <TvcTopSwitch kind="ggw" />));
    const g = screen.getByTestId('tvc-top');
    expect(g.getAttribute('role')).toBe('group');
    expect(g.getAttribute('aria-label')).toBe(TVC_WORDS.topLabel);
    expect(TVC_WORDS.topLabel).toBe('Chart');
    const tv = screen.getByTestId('tvc-top-tv') as HTMLButtonElement;
    const house = screen.getByTestId('tvc-top-house') as HTMLButtonElement;
    expect(tv.type).toBe('button');
    expect(tv.textContent).toBe(TVC_WORDS.topTv);
    expect(house.textContent).toBe(TVC_WORDS.topHouse);
    expect(tv.getAttribute('aria-pressed')).toBe('true');
    expect(house.getAttribute('aria-pressed')).toBe('false');
    expect(Array.from(g.children).map((c) => c.getAttribute('data-testid'))).toEqual(['tvc-top-tv', 'tvc-top-house']);
  });
  it('a click on House flips pressed and stores "house" under tvc.chart; a remount after a reset keeps House (remembered)', () => {
    render(inScope(OWNER, <TvcTopSwitch kind="phase" />));
    fireEvent.click(screen.getByTestId('tvc-top-house'));
    expect(screen.getByTestId('tvc-top-house').getAttribute('aria-pressed')).toBe('true');
    expect(screen.getByTestId('tvc-top-tv').getAttribute('aria-pressed')).toBe('false');
    expect(localStorage.getItem(TVC_CHART_KEY)).toBe('"house"');
    cleanup();
    act(() => resetTvcStoreForTests());
    render(inScope(OWNER, <TvcTopSwitch kind="phase" />));
    expect(screen.getByTestId('tvc-top-house').getAttribute('aria-pressed')).toBe('true');
    fireEvent.click(screen.getByTestId('tvc-top-tv'));
    expect(localStorage.getItem(TVC_CHART_KEY)).toBe('"tv"');
  });
  it('kind ggw → ggw-btn ggw-layout-btn (+ is-on on the pressed one); kind phase → cm-phase-btn (+ cm-phase-on)', () => {
    const a = render(inScope(WATCH, <TvcTopSwitch kind="ggw" />));
    expect(screen.getByTestId('tvc-top-tv').className).toBe('ggw-btn ggw-layout-btn tvc-top-btn is-on');
    expect(screen.getByTestId('tvc-top-house').className).toBe('ggw-btn ggw-layout-btn tvc-top-btn');
    a.unmount();
    render(inScope(WATCH, <TvcTopSwitch kind="phase" />));
    expect(screen.getByTestId('tvc-top-tv').className).toBe('cm-phase-btn tvc-top-btn cm-phase-on');
    expect(screen.getByTestId('tvc-top-house').className).toBe('cm-phase-btn tvc-top-btn');
    expect(screen.getByTestId('tvc-top-house').className).not.toMatch(/is-on|ggw-/);
  });
  it('two switches on the page move together (one store)', () => {
    render(inScope(WATCH, <><div data-testid="a"><TvcTopSwitch kind="ggw" /></div><div data-testid="b"><TvcTopSwitch kind="phase" /></div></>));
    const pressed = () => Array.from(document.querySelectorAll('[data-testid="tvc-top-house"]')).map((b) => b.getAttribute('aria-pressed'));
    expect(pressed()).toEqual(['false', 'false']);
    fireEvent.click(screen.getByTestId('b').querySelector('[data-testid="tvc-top-house"]')!);
    expect(pressed()).toEqual(['true', 'true']);
  });
  it('[C7] stretchOnly → data-scope "stretch", ONE ⤢ mark (GGW_STRETCH.open), both titles end with topStretchOnly; still flips', () => {
    render(inScope(OWNER, <TvcTopSwitch kind="phase" stretchOnly />));
    const g = screen.getByTestId('tvc-top');
    expect(g.getAttribute('data-scope')).toBe('stretch');
    const marks = screen.getAllByTestId('tvc-top-scope');
    expect(marks).toHaveLength(1);
    expect(marks[0].textContent).toBe(GGW_STRETCH.open);
    expect(marks[0].getAttribute('aria-hidden')).toBe('true');
    expect(g.firstElementChild).toBe(marks[0]);
    expect(screen.getByTestId('tvc-top-tv').title).toBe(`${TVC_WORDS.topTvTitle} ${TVC_WORDS.topStretchOnly}`);
    expect(screen.getByTestId('tvc-top-house').title).toBe(`${TVC_WORDS.topHouseTitle} ${TVC_WORDS.topStretchOnly}`);
    fireEvent.click(screen.getByTestId('tvc-top-house'));
    expect(localStorage.getItem(TVC_CHART_KEY)).toBe('"house"');
  });
  it('NEGATIVE: without stretchOnly → data-scope "cards", no ⤢ mark, the titles are exactly topTvTitle / topHouseTitle', () => {
    render(inScope(OWNER, <TvcTopSwitch kind="phase" />));
    expect(screen.getByTestId('tvc-top').getAttribute('data-scope')).toBe('cards');
    expect(screen.queryByTestId('tvc-top-scope')).toBeNull();
    expect(screen.getByTestId('tvc-top').textContent).not.toContain(GGW_STRETCH.open);
    expect(screen.getByTestId('tvc-top-tv').title).toBe(TVC_WORDS.topTvTitle);
    expect(screen.getByTestId('tvc-top-house').title).toBe(TVC_WORDS.topHouseTitle);
  });
  it('NEGATIVE: no word beside the switch — its text is the two labels only', () => {
    render(inScope(OWNER, <TvcTopSwitch kind="phase" />));
    expect(screen.getByTestId('tvc-top').textContent).toBe(`${TVC_WORDS.topTv}${TVC_WORDS.topHouse}`);
  });
});

describe('TvcHost — mounted only in / near the window, levels passed through', () => {
  const LV: TvcLevel[] = [
    { side: 'entry', price: 3.61, label: 'TRIGGER 3.61', color: '#22c55e', dashed: false, ctx: false },
    { side: 'stop', price: 3.4, label: 'STOP 3.40', color: '#ef4444', dashed: true, ctx: false },
  ];
  it('no IntersectionObserver → mounted (fail open), visible true, tick null, big false; levels handed over untouched', async () => {
    vi.stubGlobal('IntersectionObserver', undefined);
    render(<TvcHost symbol="MU" levels={LV} />);
    expect(await screen.findByTestId('tvc-chart-MU')).toBeTruthy();
    const p = chart.props.at(-1);
    expect(p.visible).toBe(true);
    expect(p.tick).toBeNull();
    expect(p.big).toBe(false);
    expect(p.levels).toBe(LV);
    expect(screen.getByTestId('tvc-chart-MU').textContent).toBe(`MU ${JSON.stringify(LV)}`);
  });
  it('NEGATIVE: no levels prop → the chart gets undefined (nothing invented)', async () => {
    vi.stubGlobal('IntersectionObserver', undefined);
    render(<TvcHost symbol="MU" />);
    await screen.findByTestId('tvc-chart-MU');
    expect(chart.props.at(-1).levels).toBeUndefined();
  });
  it('NEGATIVE: the loading box holds the loading words and NO House button', async () => {
    vi.stubGlobal('IntersectionObserver', undefined);
    vi.resetModules();
    vi.doMock('./TvcChart', () => new Promise(() => {}));          // the chunk never arrives: the fallback stays
    const fresh = await import('./TvcMount');
    render(<fresh.TvcHost symbol="MU" />);
    const w = await screen.findByTestId('tvc-wait-MU');
    expect(w.textContent).toBe(TVC_WORDS.loading);
    expect(w.querySelector('button')).toBeNull();
    expect(screen.queryByTestId('tvc-house-MU')).toBeNull();
    vi.doUnmock('./TvcChart');
  });
  it('NEGATIVE: an observer that has not reported / reports out → not mounted; back in → mounted; out again → unmounted', async () => {
    vi.stubGlobal('IntersectionObserver', IO);
    render(<TvcHost symbol="MU" big />);
    const host = screen.getByTestId('tvc-host-MU');
    expect(IO.all).toHaveLength(1);
    expect(IO.all[0].opts?.rootMargin).toBe('50% 0px');
    expect(IO.all[0].els).toEqual([host]);
    expect(screen.queryByTestId('tvc-chart-MU')).toBeNull();
    IO.fire(host, false);
    expect(screen.queryByTestId('tvc-chart-MU')).toBeNull();
    IO.fire(host, true);
    expect(await screen.findByTestId('tvc-chart-MU')).toBeTruthy();
    expect(chart.props.at(-1).big).toBe(true);
    IO.fire(host, false);
    expect(screen.queryByTestId('tvc-chart-MU')).toBeNull();
  });
  it('NEGATIVE: an off-page (hidden) tile whose box never intersects never mounts TvcChart', async () => {
    vi.stubGlobal('IntersectionObserver', IO);
    render(<section hidden><TvcHost symbol="MU" /></section>);
    IO.fire(screen.getByTestId('tvc-host-MU'), false);
    await act(async () => { await Promise.resolve(); });
    expect(chart.props).toHaveLength(0);
  });
  it('GGW_NEAR_MARGIN null → no observer is built and the chart mounts [C11]', async () => {
    margin.value = null;
    const ctor = vi.fn();
    vi.stubGlobal('IntersectionObserver', class { constructor() { ctor(); } observe() {} disconnect() {} });
    render(<TvcHost symbol="MU" />);
    expect(await screen.findByTestId('tvc-chart-MU')).toBeTruthy();
    expect(ctor).not.toHaveBeenCalled();
  });
  it('unmount disconnects the observer', () => {
    vi.stubGlobal('IntersectionObserver', IO);
    const { unmount } = render(<TvcHost symbol="MU" />);
    const spy = vi.spyOn(IO.all[0], 'disconnect');
    unmount();
    expect(spy).toHaveBeenCalled();
  });
  it('onHouse handed to the chart = THIS card falls back (page visit only); NEGATIVE: storage untouched, another card not', async () => {
    vi.stubGlobal('IntersectionObserver', undefined);
    render(<TvcHost symbol="MU" />);
    await screen.findByTestId('tvc-chart-MU');
    act(() => chart.props.at(-1).onHouse());
    expect(renderHook(() => useTvcCardHouse('MU')).result.current.house).toBe(true);
    expect(renderHook(() => useTvcCardHouse('AMD')).result.current.house).toBe(false);
    expect(localStorage.getItem(TVC_CHART_KEY)).toBeNull();
  });
});

describe('TvcBoundary', () => {
  it('a throwing child → the fault box (words, House chart, ↻); a sibling stays; ↻ mounts again; logs the error NAME only', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});
    let bad = true;
    const Kid = () => { if (bad) throw new TypeError('secret detail'); return <i data-testid="kid" />; };
    const onHouse = vi.fn();
    render(<div><b data-testid="sib" /><TvcBoundary symbol="MU" onHouse={onHouse}><Kid /></TvcBoundary></div>);
    const f = screen.getByTestId('tvc-fault-MU');
    expect(f.tagName).toBe('P');
    expect(f.className).toBe('tvc-fault');
    expect(f.textContent).toContain(TVC_WORDS.fault);
    const house = screen.getByTestId('tvc-house-MU');
    expect(house.textContent).toBe(TVC_WORDS.houseCard);
    expect(house.textContent).toBe('House chart');
    expect(house.getAttribute('title')).toBe(TVC_WORDS.houseCardTitle);
    expect(screen.getByTestId('sib')).toBeTruthy();
    expect(warn.mock.calls.flat().join(' ')).toContain('TypeError');
    expect(warn.mock.calls.flat().join(' ')).not.toContain('secret detail');
    fireEvent.click(house);
    expect(onHouse).toHaveBeenCalledTimes(1);
    bad = false;
    fireEvent.click(screen.getByTestId('tvc-retry-MU'));
    expect(screen.getByTestId('kid')).toBeTruthy();
    expect(screen.queryByTestId('tvc-fault-MU')).toBeNull();
  });
  it('inside TvcHost: "House chart" → useTvcCardHouse(SYM).house true; NEGATIVE: the pick stays tv; retry mounts again', async () => {
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});
    vi.stubGlobal('IntersectionObserver', undefined);
    chart.throwFor.add('MU');
    render(<TvcHost symbol="MU" />);
    await screen.findByTestId('tvc-fault-MU');
    fireEvent.click(screen.getByTestId('tvc-house-MU'));
    expect(renderHook(() => useTvcCardHouse('MU')).result.current.house).toBe(true);
    expect(renderHook(() => useTvcChart()).result.current.chart).toBe('tv');
    chart.throwFor.clear();
    fireEvent.click(screen.getByTestId('tvc-retry-MU'));
    expect(await screen.findByTestId('tvc-chart-MU')).toBeTruthy();
  });
  it('a symbol change clears the fault (the host keys the boundary by symbol)', async () => {
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});
    vi.stubGlobal('IntersectionObserver', undefined);
    chart.throwFor.add('MU');
    const { rerender } = render(<TvcHost symbol="MU" />);
    expect(await screen.findByTestId('tvc-fault-MU')).toBeTruthy();
    rerender(<TvcHost symbol="AMD" />);
    expect(await screen.findByTestId('tvc-chart-AMD')).toBeTruthy();
    expect(screen.queryByTestId('tvc-fault-AMD')).toBeNull();
  });
});

describe('module + source guards', () => {
  it('NEGATIVE: the module exports no TvcFlipChip / TVC_FLIP_*; it exports the five pieces', () => {
    const keys = Object.keys(Mount);
    expect(keys).not.toContain('TvcFlipChip');
    expect(keys).not.toContain('TVC_FLIP_LABEL');
    expect(keys).not.toContain('TVC_FLIP_TITLE');
    for (const k of ['useTvcAllowed', 'useTvcShown', 'TvcTopSwitch', 'TvcHost', 'TvcBoundary']) expect(keys).toContain(k);
  });
  it('source: lazyWithReload(() => import(\'./TvcChart\')); NEGATIVE: no raw lazy(, no static import of ./TvcChart, no ../lib/ggWatchList', async () => {
    const raw = await readSource('src/components/TvcMount.tsx');
    const t = noComments(raw);
    expect(t).toMatch(/lazyWithReload\(\s*\(\)\s*=>\s*import\(\s*'\.\/TvcChart'\s*\)\s*\)/);
    expect(t).not.toMatch(/(^|[^A-Za-z])lazy\(/);
    expect(t).not.toMatch(/import\s+[^;]*from\s+'\.\/TvcChart'/);
    expect(raw).not.toMatch(/\.\.\/lib\/ggWatchList/);
    expect(t).not.toMatch(/useGgwListPhase|useGgwList\b|loadGgwList/);
    expect(t).not.toMatch(/TvcFlipChip|tvc-flip/);
  });
  it('NEGATIVE: the Suspense fallback carries the loading words only (no House button)', async () => {
    const t = noComments(await readSource('src/components/TvcMount.tsx'));
    const fb = t.slice(t.indexOf('fallback='), t.indexOf('<TvcChart '));
    expect(fb).toMatch(/TVC_WORDS\.loading/);
    expect(fb).not.toMatch(/HouseBtn|tvc-house/);
  });
});

describe('CSS — styled before the chunk arrives [C6a]', () => {
  it('TvcMount statically imports ../styles/tvcMount.css; the sheet holds the switch / host / fault rules', async () => {
    const t = await readSource('src/components/TvcMount.tsx');
    expect(t).toMatch(/^import '\.\.\/styles\/tvcMount\.css';$/m);
    const css = (await readSource('src/styles/tvcMount.css')).replace(/\/\*[\s\S]*?\*\//g, '');
    expect(css).toMatch(/\.tvc-top\s*\{[^}]*display:\s*inline-flex/);
    expect(css).toMatch(/\.tvc-top-scope\s*\{/);
    const host = css.match(/\.tvc-host\s*\{([^}]*)\}/)![1];
    expect(host).toMatch(/min-width:\s*0/);
    expect(host).toMatch(/max-width:\s*100%/);
    expect(css).toMatch(/\.tvc-fault/);
    expect(css).not.toMatch(/z-index/);
  });
  it('NEGATIVE: no .tvc-flip rule, no :has(> .tvc-flip), no hover media blocks', async () => {
    const css = (await readSource('src/styles/tvcMount.css')).replace(/\/\*[\s\S]*?\*\//g, '');
    expect(css).not.toMatch(/\.tvc-flip/);
    expect(css).not.toMatch(/:has\(\s*>\s*\.tvc-flip\)/);
    expect(css).not.toMatch(/@media \(hover:/);
  });
  it('NEGATIVE: no "bounc", no tradingview.com, no email literal, never "TradingView chart" in the mount', async () => {
    const t = await readSource('src/components/TvcMount.tsx');
    const css = await readSource('src/styles/tvcMount.css');
    for (const s of [t, css]) {
      expect(s.toLowerCase()).not.toContain('bounc');
      expect(s).not.toMatch(/tradingview\.com|\/tv\/udf/);
      expect(s).not.toMatch(/@[a-z0-9-]+\.[a-z]{2,}/i);
      expect(s).not.toMatch(/TradingView chart/);
    }
  });
});

/* ⇄📊 2026-12-07 (spec tvvp §3.4, WP-B) — Ajay: "Also anyway to see volume profile from our Trading view chart?"
 * The host hands the Watch row's served profile to the chart untouched. */
describe('TvcHost — 📊 vprofile passed through (12-07 tvvp)', () => {
  const VP = { rows: [{ lo: 1, hi: 2, buy: 10, sell: 5 }], poc: 1.5 } as any;
  it('vprofile is handed to the chart untouched (identity)', async () => {
    vi.stubGlobal('IntersectionObserver', undefined);
    render(<TvcHost symbol="MU" vprofile={VP} />);
    await screen.findByTestId('tvc-chart-MU');
    expect(chart.props.at(-1).vprofile).toBe(VP);
  });
  it('NEGATIVE: no vprofile prop → the chart gets undefined; null stays null (nothing invented)', async () => {
    vi.stubGlobal('IntersectionObserver', undefined);
    const r = render(<TvcHost symbol="MU" />);
    await screen.findByTestId('tvc-chart-MU');
    expect(chart.props.at(-1).vprofile).toBeUndefined();
    r.unmount();
    render(<TvcHost symbol="MU" vprofile={null} />);
    await screen.findByTestId('tvc-chart-MU');
    expect(chart.props.at(-1).vprofile).toBeNull();
  });
  it('NEGATIVE: an out-of-window host mounts no chart even with a vprofile', () => {
    class Never { observe() {} unobserve() {} disconnect() {} takeRecords() { return []; } }
    vi.stubGlobal('IntersectionObserver', Never as any);
    render(<TvcHost symbol="MU" vprofile={VP} />);
    expect(screen.queryByTestId('tvc-chart-MU')).toBeNull();
    expect(chart.props).toHaveLength(0);
  });
});

/* 👀 2026-12-15 — Ajay: "Can you make all watch list live charts please?" → "👀 Watch: load all cards". */
describe('TvcHost — on the 👀 Watch tab every card mounts at once and stays mounted', () => {
  it('TVC_WATCH_EAGER is on', () => {
    expect(Mount.TVC_WATCH_EAGER).toBe(true);
  });
  it('Watch scope: no observer is built, the chart mounts before any report, and an "out" report never unmounts it', async () => {
    vi.stubGlobal('IntersectionObserver', IO);
    render(inScope(WATCH, <TvcHost symbol="MU" />));
    expect(IO.all).toHaveLength(0);
    expect(await screen.findByTestId('tvc-chart-MU')).toBeTruthy();
    expect(chart.props.at(-1).visible).toBe(true);
  });
  it('Watch scope: an off-page (hidden) card mounts too', async () => {
    vi.stubGlobal('IntersectionObserver', IO);
    render(inScope(WATCH, <section hidden><TvcHost symbol="MU" /></section>));
    expect(await screen.findByTestId('tvc-chart-MU')).toBeTruthy();
  });
  it('NEGATIVE: another board (owner scope, watch false) keeps the near-the-window mount', async () => {
    vi.stubGlobal('IntersectionObserver', IO);
    render(inScope(OWNER, <TvcHost symbol="MU" />));
    expect(IO.all).toHaveLength(1);
    await act(async () => { await Promise.resolve(); });
    expect(screen.queryByTestId('tvc-chart-MU')).toBeNull();
  });
  it('NEGATIVE: no scope provider → the near-the-window mount (never eager by default)', async () => {
    vi.stubGlobal('IntersectionObserver', IO);
    render(<TvcHost symbol="MU" />);
    expect(IO.all).toHaveLength(1);
    await act(async () => { await Promise.resolve(); });
    expect(screen.queryByTestId('tvc-chart-MU')).toBeNull();
  });
});
