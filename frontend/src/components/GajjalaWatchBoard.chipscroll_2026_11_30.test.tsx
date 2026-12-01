vi.mock('../lib/ggwFrames', async (orig) => (await import('../test/ggwFramesLegacy')).ggwFramesLegacy(orig));
/* 👀 Watch ticker chips — tap = scroll to that card (2026-11-30).
 * Ajay 2026-11-30 ~22:20 ET: "When I click on these I need to you to scroll to them... to that card". HIS PICK (~22:40 ET):
 * "Tap = scroll; drop hiding". A chip tap (click; Enter / Space are the native <button> click) takes the ONE focus path
 * (joinFocus — shared with ?focus=, the add box and the 🆕 chips): a name his saved filter hides is shown again (only
 * that one), the card is outlined and scrolled to once. The focus scroll centres a card that fits under the pinned strip,
 * lands a taller card at its top, and jumps (behavior 'auto') under prefers-reduced-motion.
 * NEGATIVES: a tap never hides a name and never writes a filter / ggw.pickAt; × never scrolls; ⬆ never scrolls; no scroll
 * on load or on a poll re-render; an unknown ?focus= name → no throw, no scroll; junk sizes → centred, smooth. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import fixture from './__fixtures__/gajjala_watch_board_2026_11_15.json';
import GajjalaWatchBoard from './GajjalaWatchBoard';
import {
  GGW_PHONE_MQ, GGW_PICK_AT_KEY, GGW_PICK_KEY, GGW_REDUCED_MOTION_MQ, GGW_SEEN_KEY, ggwFocusScrollOpts,
} from '../lib/gajjalaWatch';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const SYMS = (fixture as any).rows.map((r: any) => r.symbol) as string[];
function memStorage(): Storage {
  const m = new Map<string, string>();
  return {
    get length() { return m.size; }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
  } as Storage;
}
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
const noComments = (t: string) => t.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:])\/\/[^\n]*/g, '$1');

describe('lib ggwFocusScrollOpts', () => {
  it('a card that fits under the strip → centred, smooth; taller → its top; reduced motion → instant', () => {
    expect(ggwFocusScrollOpts({ cardH: 400, viewH: 900, marginTop: 60, reduced: false })).toEqual({ block: 'center', behavior: 'smooth' });
    expect(ggwFocusScrollOpts({ cardH: 840, viewH: 900, marginTop: 60, reduced: false })).toEqual({ block: 'center', behavior: 'smooth' });
    expect(ggwFocusScrollOpts({ cardH: 841, viewH: 900, marginTop: 60, reduced: false })).toEqual({ block: 'start', behavior: 'smooth' });
    expect(ggwFocusScrollOpts({ cardH: 1400, viewH: 900, marginTop: 0, reduced: true })).toEqual({ block: 'start', behavior: 'auto' });
    expect(ggwFocusScrollOpts({ cardH: 400, viewH: 900, marginTop: 60, reduced: true })).toEqual({ block: 'center', behavior: 'auto' });
  });
  it('NEGATIVE: junk sizes (jsdom 0 × 0, NaN, a negative margin) → centred, never throws', () => {
    expect(ggwFocusScrollOpts({ cardH: 0, viewH: 0, marginTop: 0, reduced: false })).toEqual({ block: 'center', behavior: 'smooth' });
    expect(ggwFocusScrollOpts({ cardH: Number.NaN, viewH: 900, marginTop: 60, reduced: false }).block).toBe('center');
    expect(ggwFocusScrollOpts({ cardH: 500, viewH: Number.NaN, marginTop: 60, reduced: false }).block).toBe('center');
    expect(ggwFocusScrollOpts({ cardH: 880, viewH: 900, marginTop: -500, reduced: false }).block).toBe('center');
    expect(ggwFocusScrollOpts({ cardH: 880, viewH: 900, marginTop: Number.NaN, reduced: false }).block).toBe('center');
  });
});

let calls: Array<{ url: string; method: string }> = [];
let scrolls: Array<{ id: string; testid: string | null; arg: any }> = [];
let boardNow: () => any = () => clone(fixture);
let loc = '';
function Probe() { loc = useLocation().search; return null; }
const q = () => new URLSearchParams(loc);
const flush = () => act(async () => { await vi.advanceTimersByTimeAsync(0); });
function stubAll(o: { reduced?: boolean; phone?: boolean } = {}) {
  vi.stubGlobal('localStorage', memStorage());
  vi.stubGlobal('matchMedia', (m: string) => ({
    matches: (!!o.phone && m === GGW_PHONE_MQ) || (!!o.reduced && m === GGW_REDUCED_MOTION_MQ),
    media: m, addEventListener: () => {}, removeEventListener: () => {},
  }));
  calls = [];
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL, init?: RequestInit) => {
    const url = String(u);
    const method = (init?.method || 'GET').toUpperCase();
    calls.push({ url, method });
    if (method === 'DELETE') return { ok: true, json: async () => ({ state: 'removed', symbols: [], symbol: null, text: 'served removed' }) };
    if (method === 'POST' && url.includes('/top')) return { ok: true, json: async () => ({ state: 'moved', symbol: null, text: null }) };
    return { ok: true, json: async () => boardNow() };
  }));
  scrolls = [];
  (Element.prototype as any).scrollIntoView = function (this: HTMLElement, arg: any) {
    scrolls.push({ id: this.id, testid: this.getAttribute('data-testid'), arg });
  };
}
async function mount(url = '/chart-maps?tab=gajjala_watch') {
  const r = render(<MemoryRouter initialEntries={[url]}><GajjalaWatchBoard /><Probe /></MemoryRouter>);
  for (let i = 0; i < 3; i += 1) await flush();
  return r.container;
}
const tile = (c: HTMLElement, s: string) => c.querySelector(`[data-testid="ggw-tile-${s}"]`) as HTMLElement | null;
const shown = (c: HTMLElement) => SYMS.filter((s) => tile(c, s) && !tile(c, s)!.hidden);
const chip = (s: string) => screen.getByTestId(`ggw-pager-${s}`);
/* a card of `h` px and the tiles' scroll-margin-top (the strip) of `m` px */
function cardGeometry(h: number, m: number) {
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
    const hh = this.classList.contains('ggw-tile') ? h : 0;
    return { top: 0, bottom: hh, left: 0, right: 400, width: 400, height: hh, x: 0, y: 0, toJSON: () => ({}) } as DOMRect;
  });
  const real = window.getComputedStyle.bind(window);
  vi.spyOn(window, 'getComputedStyle').mockImplementation((el: Element, pseudo?: string | null) => {
    const cs = real(el, pseudo);
    if (!el.classList.contains('ggw-tile')) return cs;
    return new Proxy(cs, {
      get: (t, k) => {
        if (k === 'scrollMarginTop') return `${m}px`;
        const v = (t as any)[k];
        return typeof v === 'function' ? v.bind(t) : v;
      },
    });
  });
}

describe('👀 chip tap = scroll to that card', () => {
  beforeEach(() => { vi.useFakeTimers(); boardNow = () => clone(fixture); });
  afterEach(() => {
    cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks();
    delete (Element.prototype as any).scrollIntoView;
  });

  it('a tap scrolls to THAT card once (centred, smooth) and outlines it; a re-tap scrolls again — NEGATIVE: no scroll on load, nothing hidden', async () => {
    stubAll();
    const c = await mount();
    expect(scrolls).toEqual([]);                                                // NEGATIVE: no scroll on load
    fireEvent.click(chip(SYMS[3]));
    expect(scrolls).toEqual([{ id: `ggw-${SYMS[3]}`, testid: `ggw-tile-${SYMS[3]}`, arg: { block: 'center', behavior: 'smooth' } }]);
    expect(tile(c, SYMS[3])!.classList.contains('ggw-tile-focus')).toBe(true);
    expect(shown(c)).toEqual(SYMS);
    fireEvent.click(chip(SYMS[3]));
    expect(scrolls.map((x) => x.id)).toEqual([`ggw-${SYMS[3]}`, `ggw-${SYMS[3]}`]);
    /* NEGATIVE: never the board top (the 2026-11-16 toggle scrolled .ggw-board), never a filter or a view stamp */
    expect(scrolls.some((x) => x.testid === 'ggw-board')).toBe(false);
    expect(window.localStorage.getItem(GGW_PICK_KEY)).toBeNull();
    expect(window.localStorage.getItem(GGW_PICK_AT_KEY)).toBeNull();
    expect(q().has('show')).toBe(false);
  });

  it('keyboard: the chip is a native <button type="button"> (Enter / Space click it) with no key handler of its own', async () => {
    stubAll();
    await mount();
    const b = chip(SYMS[0]) as HTMLButtonElement;
    expect(b.tagName).toBe('BUTTON');
    expect(b.type).toBe('button');
    expect(b.disabled).toBe(false);
    fireEvent.keyDown(b, { key: 'Enter' });                                     // jsdom never synthesises the click …
    expect(scrolls).toEqual([]);                                                // … and no key handler scrolls by itself
    fireEvent.click(b);                                                         // the click a browser fires for Enter / Space
    expect(scrolls.map((x) => x.id)).toEqual([`ggw-${SYMS[0]}`]);
  });

  it('a card taller than the window under the strip lands at its TOP; one that fits is centred', async () => {
    stubAll();
    cardGeometry(window.innerHeight - 59, 60);                                  // taller than innerHeight − 60
    await mount();
    fireEvent.click(chip(SYMS[1]));
    expect(scrolls[scrolls.length - 1].arg).toEqual({ block: 'start', behavior: 'smooth' });
    vi.restoreAllMocks();
    cardGeometry(window.innerHeight - 60, 60);                                  // exactly fits → centred
    fireEvent.click(chip(SYMS[2]));
    expect(scrolls[scrolls.length - 1].arg).toEqual({ block: 'center', behavior: 'smooth' });
  });

  it('prefers-reduced-motion → behavior "auto" (an instant jump), on a chip tap AND on ?focus=', async () => {
    stubAll({ reduced: true });
    await mount();
    fireEvent.click(chip(SYMS[0]));
    expect(scrolls).toEqual([{ id: `ggw-${SYMS[0]}`, testid: `ggw-tile-${SYMS[0]}`, arg: { block: 'center', behavior: 'auto' } }]);
    cleanup();
    stubAll({ reduced: true });
    await mount(`/chart-maps?tab=gajjala_watch&focus=${SYMS[2]}`);
    expect(scrolls).toEqual([{ id: `ggw-${SYMS[2]}`, testid: `ggw-tile-${SYMS[2]}`, arg: { block: 'center', behavior: 'auto' } }]);
  });

  it('his saved ggw.pick still filters; a tap on a hidden name shows ONLY it and scrolls to it — NEGATIVE: the other hidden name stays hidden, no ggw.pickAt', async () => {
    stubAll();
    window.localStorage.setItem(GGW_SEEN_KEY, SYMS.join(','));
    window.localStorage.setItem(GGW_PICK_KEY, `${SYMS[0]},${SYMS[1]}`);
    const c = await mount();
    expect(shown(c)).toEqual([SYMS[0], SYMS[1]]);                               // not vacuous: the saved pick filters
    expect(scrolls).toEqual([]);
    fireEvent.click(chip(SYMS[3]));
    expect(shown(c)).toEqual([SYMS[0], SYMS[1], SYMS[3]]);
    expect(tile(c, SYMS[2])!.hidden).toBe(true);
    expect(scrolls.map((x) => x.id)).toEqual([`ggw-${SYMS[3]}`]);
    expect(window.localStorage.getItem(GGW_PICK_KEY)!.split(',').sort()).toEqual([SYMS[0], SYMS[1], SYMS[3]].sort());
    expect(window.localStorage.getItem(GGW_PICK_AT_KEY)).toBeNull();
    fireEvent.click(chip(SYMS[3]));                                             // NEGATIVE: a second tap never hides it
    expect(tile(c, SYMS[3])!.hidden).toBe(false);
  });

  it('NEGATIVE: × removes its name and never scrolls; ⬆ on a card never scrolls; a poll re-render never scrolls', async () => {
    stubAll();
    const c = await mount();
    fireEvent.click(screen.getByTestId(`ggw-pager-x-${SYMS[2]}`));
    await flush();
    expect(calls.filter((x) => x.method === 'DELETE')).toHaveLength(1);
    expect(calls.find((x) => x.method === 'DELETE')!.url).toContain(`/symbols/${SYMS[2]}`);
    expect(scrolls).toEqual([]);
    expect(c.querySelector('.ggw-tile-focus')).toBeNull();
    const up = screen.getByTestId(`ggw-movetop-${SYMS[3]}`);
    fireEvent.click(up);
    await flush();
    expect(calls.some((x) => x.method === 'POST' && x.url.includes('/top'))).toBe(true);  // not vacuous: the ⬆ wrote
    expect(scrolls).toEqual([]);
    await act(async () => { await vi.advanceTimersByTimeAsync(((fixture as any).refresh_sec || 60) * 1000 + 10); });
    for (let i = 0; i < 3; i += 1) await flush();
    expect(calls.filter((x) => x.method === 'GET').length).toBeGreaterThan(1);  // not vacuous: the poll ran
    expect(scrolls).toEqual([]);
  });

  it('NEGATIVE: an unknown ?focus= name → no throw, no scroll, no outline, every tile shown', async () => {
    stubAll();
    const c = await mount('/chart-maps?tab=gajjala_watch&focus=ZZZZ');
    expect(scrolls).toEqual([]);
    expect(shown(c)).toEqual(SYMS);
    expect(c.querySelector('.ggw-tile-focus')).toBeNull();
  });

  it('NEGATIVE: a chip whose card is not found in the DOM → no throw, no scroll, nothing hidden', async () => {
    stubAll();
    const c = await mount();
    const gone = tile(c, SYMS[1])!;
    gone.removeAttribute('id');                                                // the focus effect finds no card
    expect(() => fireEvent.click(chip(SYMS[1]))).not.toThrow();
    expect(scrolls).toEqual([]);
    expect(shown(c)).toEqual(SYMS);
  });
});

describe('👀 chip scroll — CSS and source', () => {
  it('CSS: every Watch card (phone grid too) stops under the pinned strip — scroll-margin-top = --sticky-top + 0.5rem', async () => {
    const css = await readSource('src/styles/gajjalaWatch.css');
    expect(css).toContain('.ggw-grid > .ggw-tile[id] { scroll-margin-top: calc(var(--sticky-top, 0px) + 0.5rem); }');
    expect(css).toContain('.ggw-grid--all > .ggw-tile { scroll-margin-top: calc(var(--sticky-top, 0px) + 0.5rem); }');
  });
  it('source: ONE focus path — the chip, ?focus=, the add box and the 🆕 chip all call joinFocus; ONE focus scroll call — NEGATIVE: no chip toggle, no board-top scroll on a tap', async () => {
    const src = noComments(await readSource('src/components/GajjalaWatchBoard.tsx'));
    expect(src).toContain('const jumpTo = (sym: string) => joinFocus(p.rows, sym);');
    expect(src).toContain('onToggle={jumpTo}');
    expect(src).toContain('joinFocus(load.p.rows, focus);');                    // ?focus=
    expect(src).toContain('joinFocus(rows, rows[idx].symbol);');                // the box add
    expect(src).toContain('if (row) joinFocus(p.rows, row.symbol);');           // the 🆕 chip
    expect(src.split('el.scrollIntoView?.(ggwFocusScrollOf(el));').length - 1).toBe(1);
    expect(src).not.toContain('ggwToggleShown');
    expect(src).not.toContain("el.scrollIntoView?.({ block: 'center', behavior: 'smooth' })");
    /* the board top is scrolled to only by the ← → keys */
    expect(src.split('boardRef.current').length - 1).toBe(1);
  });
});
