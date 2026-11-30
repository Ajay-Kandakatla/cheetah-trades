/* 🆕 👀 Watch — the new-potentials strip on the real board (2026-11-30, SPEC loudmac REV 2 §3.5 / §4 WP-2).
 * Ajay 2026-11-30: "I might be missing them focused on my list already". The real board, fetch stubbed. The strip is the
 * board's FIRST child (above the head and every tile); a chip tap on a seated name takes the box-add join path (unfolds a
 * folded phone section, joins his pick, outlines, scrolls once), an unseated name navigates to its served url; ✓ hides
 * the chip at once and POSTs the exact route; a refused ✓ comes back with the served words; a ✓ on the 🧠 chip never
 * hides the later 🎯 chip [C7]. Every word in these fixtures is a stand-in for a served one. NEGATIVES: a payload without
 * `newpot` → no strip and the board DOM otherwise equal; 404 / 500 / state "error" → restored. */
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import fixture from './__fixtures__/gajjala_watch_board_2026_11_15.json';
import GajjalaWatchBoard from './GajjalaWatchBoard';
import { GGW_FETCH_FAILED, GGW_LIVE_PATH, GGW_PATH, GGW_PICK_KEY, ggwFitRowHeight } from '../lib/gajjalaWatch';

vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const RAW = fixture as any;

function memStorage(): Storage {
  const m = new Map<string, string>();
  return {
    get length() { return m.size; }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
  } as Storage;
}
const AUTO = (why: string, sym: string) => ({
  tag: why === 'rules' ? '✅' : '🤖', text: `served-auto-${why}-${sym}`, why, added_text: 'served-added-words',
  remove_title: `served-remove-title-${why}-${sym}`,
});
const ORG = (group: string, sym: string) => ({
  group, when: { bucket: 'intraday', text: `served-when-${sym}`, title: null }, setup: null, ran: null, past_winner: null,
});
function rowOf(sym: string, group: string, o: Record<string, unknown> = {}): any {
  const base = clone(RAW.rows[2]);
  base.symbol = sym;
  if (typeof base.text === 'string') base.text = base.text.split('XYZQ').join(sym);
  return { ...base, auto: null, aplus: null, added_at: null, org: ORG(group, sym), ...o };
}
const SEC = (key: string, n: number, syms: string[], o: Record<string, unknown> = {}) => ({
  key, title: `served-title-${key}`, text: `served-head-${key} · ${n}`, hint: `served-hint-${key}`, n, symbols: syms, ...o,
});
const ITEM = (sym: string, o: Record<string, unknown> = {}) => ({
  symbol: sym, setup: 'intraday_vcp', emoji: '🌀', label: 'Intraday VCP', state: 'armed', aplus_rang: false,
  trigger: 1.4, stop: 1.28, rang_et: '16:51', broke_et: null, text: `served-np-${sym}`, url: `/served/card/${sym}`, ...o,
});
const NEWPOT = (items: unknown[]) => ({ state: 'ok', items, lead: '🆕', seen_label: '✓', seen_title: 'served-seen-title' });
function board(o: { newpot?: unknown; refresh?: number; info?: Record<string, unknown> } = {}): any {
  const b = clone(RAW);
  b.rows = [rowOf('H1', 'yours'), rowOf('H2', 'yours'), rowOf('AU1', 'auto', { auto: AUTO('potential', 'AU1') }),
    rowOf('R1', 'rules', { auto: AUTO('rules', 'R1') })];
  b.symbols = ['H1', 'H2'];
  b.refresh_sec = o.refresh ?? 0;
  b.next_window_sec = null;
  delete b.pending_poll_sec;
  delete b.pending_wait_max_sec;
  b.auto = { state: 'ok', n: 1, symbols: ['AU1'], title: 'served-auto-head', hint: 'served-auto-hint', removed: [] };
  b.sections = [SEC('yours', 2, ['H1', 'H2']), SEC('auto', 1, ['AU1']), SEC('rules', 1, ['R1'], { folded_default: true })];
  if (o.newpot !== undefined) b.newpot = o.newpot;
  if (o.info) b.info = { ...b.info, ...o.info };
  return b;
}
const res = (body: unknown, ok = true, status = 200) => ({ ok, status, json: async () => body }) as unknown as Response;

type Call = { url: string; method: string; body: string | null };
let serve: () => any = () => board();
let onSeen: () => Response = () => res({ state: 'seen', symbol: 'X', text: null });
let calls: Call[] = [];
let scrolled: string[] = [];
let phoneNow = true;
const flush = () => act(async () => { await vi.advanceTimersByTimeAsync(0); });

function Loc() {
  const l = useLocation();
  return <span data-testid="loc">{l.pathname}</span>;
}
async function mount() {
  vi.stubGlobal('matchMedia', (qq: string) => ({ matches: phoneNow, media: qq, addEventListener: () => {}, removeEventListener: () => {} }));
  calls = [];
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL, init?: RequestInit) => {
    const url = String(u);
    const method = (init?.method || 'GET').toUpperCase();
    calls.push({ url, method, body: typeof init?.body === 'string' ? init.body : null });
    if (method === 'POST' && url.endsWith(GGW_LIVE_PATH)) return res({ state: 'ok', stream: { on: true, state: 'live' }, symbols: [] });
    if (method === 'POST' && url.includes(`${GGW_PATH}/new/`)) return onSeen();
    if (url.includes(GGW_PATH)) return res(serve());
    return res({}, false, 404);
  }));
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala_watch']}><GajjalaWatchBoard /><Loc /></MemoryRouter>);
  for (let i = 0; i < 5; i += 1) await flush();
  return r.container;
}
const q = (c: HTMLElement, id: string) => c.querySelector(`[data-testid="${id}"]`) as HTMLElement | null;
const tile = (c: HTMLElement, s: string) => q(c, `ggw-tile-${s}`);
const isShown = (c: HTMLElement, s: string) => !!tile(c, s) && !tile(c, s)!.hidden;
const chip = (c: HTMLElement, s: string) => q(c, `ggw-newpot-chip-${s}`);
const tap = async (c: HTMLElement, s: string) => {
  fireEvent.click(chip(c, s)!.querySelector('.ggw-newpot-main')!);
  for (let i = 0; i < 3; i += 1) await flush();
};
const seenPosts = () => calls.filter((x) => x.method === 'POST' && x.url.includes(`${GGW_PATH}/new/`));

const origScroll = (Element.prototype as any).scrollIntoView;
beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(Date.parse('2026-11-27T21:52:00.000Z'));
  vi.stubGlobal('localStorage', memStorage());
  vi.stubGlobal('EventSource', function EventSource() {} as unknown as typeof EventSource);
  serve = () => board({ newpot: NEWPOT([ITEM('VESI'), ITEM('R1'), ITEM('H2')]) });
  onSeen = () => res({ state: 'seen', symbol: 'VESI', text: null });
  scrolled = [];
  phoneNow = true;
  (Element.prototype as any).scrollIntoView = function (this: HTMLElement) { if (this.id) scrolled.push(this.id); };
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  (Element.prototype as any).scrollIntoView = origScroll;
});

describe('🆕 the strip on the board', { timeout: 20000 }, () => {
  it('is the board\'s FIRST child, above the head and the tiles', async () => {
    const c = await mount();
    const root = q(c, 'ggw-board')!;
    expect(root.firstElementChild!.getAttribute('data-testid')).toBe('ggw-newpot');
    const strip = q(c, 'ggw-newpot')!;
    expect(strip.compareDocumentPosition(c.querySelector('.ggw-head')!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(strip.compareDocumentPosition(c.querySelector('.ggw-grid')!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(chip(c, 'VESI')!.textContent).toContain('served-np-VESI');
  });
  it('a chip tap on a name in the folded ✅ section (phone, org mode) unfolds it, outlines it and scrolls once', async () => {
    const c = await mount();
    expect(isShown(c, 'R1')).toBe(false);
    await tap(c, 'R1');
    expect(isShown(c, 'R1')).toBe(true);
    expect(tile(c, 'R1')!.classList.contains('ggw-tile-focus')).toBe(true);
    expect(scrolled.filter((x) => x === 'ggw-R1')).toHaveLength(1);
    expect(q(c, 'loc')!.textContent).toBe('/chart-maps');                         // never navigates for a seated name
  });
  it('a tap on a name hidden by his pick joins the pick (desktop)', async () => {
    phoneNow = false;
    window.localStorage.setItem(GGW_PICK_KEY, 'H1');
    const c = await mount();
    expect(isShown(c, 'H1')).toBe(true);
    expect(isShown(c, 'H2')).toBe(false);
    await tap(c, 'H2');
    expect(isShown(c, 'H2')).toBe(true);
    expect(isShown(c, 'H1')).toBe(true);
    expect(window.localStorage.getItem(GGW_PICK_KEY)!.split(',').sort()).toEqual(['H1', 'H2']);   // joined, the joined name first
    expect(window.localStorage.getItem('ggw.pickAt')).toBeNull();                 // never stamps ggw.pickAt
  });
  it('an unseated chip navigates to its served url', async () => {
    const c = await mount();
    await tap(c, 'VESI');
    expect(q(c, 'loc')!.textContent).toBe('/served/card/VESI');
  });
  it('✓ → optimistic hide + POST to the exact path', async () => {
    const c = await mount();
    fireEvent.click(q(c, 'ggw-newpot-seen-VESI')!);
    expect(chip(c, 'VESI')).toBeNull();
    await flush();
    expect(seenPosts().map((x) => x.url.replace(/^.*?(\/chart-maps)/, '$1'))).toEqual(['/chart-maps/gajjala-watch/new/VESI/seen']);
    for (let i = 0; i < 3; i += 1) await flush();
    expect(chip(c, 'VESI')).toBeNull();
    expect(q(c, 'ggw-msg')).toBeNull();
  });
  it.each([
    ['404', () => res({ detail: 'Not Found' }, false, 404), GGW_FETCH_FAILED],
    ['500', () => res({}, false, 500), GGW_FETCH_FAILED],
    ['state error', () => res({ state: 'error', symbol: 'VESI', text: 'served-seen-error' }), 'served-seen-error'],
  ])('NEGATIVE: a %s ✓ answer restores the chip with the served words', async (_n, ans, words) => {
    onSeen = ans;
    const c = await mount();
    fireEvent.click(q(c, 'ggw-newpot-seen-VESI')!);
    expect(chip(c, 'VESI')).toBeNull();
    for (let i = 0; i < 4; i += 1) await flush();
    expect(chip(c, 'VESI')).not.toBeNull();
    expect(q(c, 'ggw-msg')!.textContent).toBe(words);
  });
  it('[C7] ✓ on the 🧠 chip, then a refreshed payload with the same name broke → the 🎯 chip shows', async () => {
    serve = () => board({ refresh: 60, newpot: NEWPOT([ITEM('VESI')]) });
    const c = await mount();
    fireEvent.click(q(c, 'ggw-newpot-seen-VESI')!);
    for (let i = 0; i < 3; i += 1) await flush();
    expect(q(c, 'ggw-newpot')).toBeNull();
    serve = () => board({ refresh: 60, newpot: NEWPOT([ITEM('VESI', { state: 'aplus', broke_et: '16:56', aplus_rang: true,
      text: 'served-np-broke' })]) });
    await act(async () => { await vi.advanceTimersByTimeAsync(60_000); });
    for (let i = 0; i < 3; i += 1) await flush();
    expect(chip(c, 'VESI')!.textContent).toContain('served-np-broke');
    expect(chip(c, 'VESI')!.className).toContain('ggw-newpot-chip--aplus');
  });
  it('NEGATIVE: a payload without `newpot` → no strip, the board DOM otherwise equal', async () => {
    const withStrip = await mount();
    withStrip.querySelector('[data-testid="ggw-newpot"]')!.remove();
    const a = q(withStrip, 'ggw-board')!.outerHTML;
    cleanup();
    serve = () => board();
    const c = await mount();
    expect(q(c, 'ggw-newpot')).toBeNull();
    expect(q(c, 'ggw-board')!.outerHTML).toBe(a);
  });
  it('the ⓘ fold shows the served newpot_text; the landing carries no rule sentence', async () => {
    serve = () => board({ newpot: NEWPOT([ITEM('VESI')]), info: { newpot_text: 'served-newpot-rule' } });
    const c = await mount();
    expect(q(c, 'ggw-info-newpot')!.textContent).toBe('served-newpot-rule');
    expect(q(c, 'ggw-info-newpot')!.closest('details.ggw-info')).not.toBeNull();
    expect(q(c, 'ggw-newpot')!.textContent).not.toContain('served-newpot-rule');
  });

  it('review fix: the ✓ POST names the chip — broke_et null on the live chip, its clock on the 🎯 chip', async () => {
    serve = () => board({ newpot: NEWPOT([ITEM('VESI'), ITEM('AZI', { state: 'aplus', broke_et: '16:56', aplus_rang: true })]) });
    const c = await mount();
    fireEvent.click(q(c, 'ggw-newpot-seen-VESI')!);
    fireEvent.click(q(c, 'ggw-newpot-seen-AZI')!);
    await flush();
    expect(seenPosts().map((x) => [x.url.replace(/^.*\/new\//, ''), x.body ? JSON.parse(x.body) : null])).toEqual([
      ['VESI/seen', { broke_et: null }], ['AZI/seen', { broke_et: '16:56' }]]);
  });
  it('NEGATIVE (the 10:40 race): ✓ on a chip still live while its A+ broke that minute → the 🎯 chip still shows', async () => {
    serve = () => board({ refresh: 60, newpot: NEWPOT([ITEM('VESI')]) });
    const c = await mount();
    fireEvent.click(q(c, 'ggw-newpot-seen-VESI')!);                               // the board still shows it live
    for (let i = 0; i < 3; i += 1) await flush();
    expect(JSON.parse(seenPosts()[0].body!)).toEqual({ broke_et: null });         // never "everything before now"
    serve = () => board({ refresh: 60, newpot: NEWPOT([ITEM('VESI', { state: 'aplus', broke_et: '16:51', aplus_rang: true,
      text: 'served-np-broke-same-minute' })]) });
    await act(async () => { await vi.advanceTimersByTimeAsync(60_000); });
    for (let i = 0; i < 3; i += 1) await flush();
    expect(chip(c, 'VESI')!.textContent).toContain('served-np-broke-same-minute');
  });
  it('NIT fix: the last ✓ closes the strip and the fitted grid re-measures at once (no strip-height gap)', async () => {
    phoneNow = false;
    serve = () => board({ newpot: NEWPOT([ITEM('VESI')]) });
    const STRIP = 40;
    vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
      const top = this.classList.contains('ggw-board') ? 100
        : 180 + (document.querySelector('[data-testid="ggw-newpot"]') ? STRIP : 0);
      return { width: 800, height: 150, top, left: 0, x: 0, y: top, right: 800, bottom: top + 150, toJSON: () => ({}) } as DOMRect;
    });
    const c = await mount();
    const rowH = () => (c.querySelector('.ggw-grid') as HTMLElement).style.getPropertyValue('--ggw-row-h');
    const vh = window.innerHeight;
    const fits = (top: number) => [1, 2, 3, 4].map((n) => `${ggwFitRowHeight({ vh, top, below: 0, gap: 0 }, n)}px`);
    const before = rowH();
    const n = fits(120).indexOf(before);
    expect(n).toBeGreaterThanOrEqual(0);                                          // measured with the strip above
    fireEvent.click(q(c, 'ggw-newpot-seen-VESI')!);
    for (let i = 0; i < 3; i += 1) await flush();
    expect(q(c, 'ggw-newpot')).toBeNull();
    expect(rowH()).toBe(fits(80)[n]);                                             // re-measured without it
    expect(rowH()).not.toBe(before);
  });
});
