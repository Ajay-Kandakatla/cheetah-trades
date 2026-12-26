/* 🌙 👀 Watch — the EOD-potentials row on the real board (2026-12-02, SPEC eodpot REV 2 §3.5 / §4 WP fe-ui).
 * Ajay 2026-12-02: "Can you add a tag or make the potentials to watch list EOD automatically.. Use this space". The real
 * board, fetch stubbed. With a served 🌙 card the 🆕 strip and the 🌙 row share the board's FIRST line (`ggw-strips`, the
 * 🌙 row right of the 🆕); a 🌙 tap on a seated name takes the same focus path as a 🆕 chip (unfolds a folded phone
 * section, joins his pick, outlines, scrolls once); an unseated name navigates to its served url. The rule and the
 * left-out line live in the ⓘ fold, once each. Every word in these fixtures is a stand-in for a served one.
 * NEGATIVES: no `eodpot` (or an empty / unreadable one) → no wrapper, the 🆕 strip is the first child and the DOM is
 * byte-identical; no sixth section, the heads and the pager unchanged; the 🆕 ✓ still POSTs its one path and body and
 * never touches a 🌙 card; unreadable → ONE warn line, no strip; the board source mounts <GgwNewPotStrip once and has
 * no 'eod' literal / ggw-section-eod. */
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import fixture from './__fixtures__/gajjala_watch_board_2026_11_15.json';
import GajjalaWatchBoard from './GajjalaWatchBoard';
import boardSrc from './GajjalaWatchBoard.tsx?raw';
import { GGW_LIVE_PATH, GGW_PATH, GGW_PICK_KEY, ggwFitRowHeight } from '../lib/gajjalaWatch';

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
const NP_ITEM = (sym: string, o: Record<string, unknown> = {}) => ({
  symbol: sym, setup: 'intraday_vcp', emoji: '🌀', label: 'Intraday VCP', state: 'armed', aplus_rang: false,
  trigger: 1.4, stop: 1.28, rang_et: '16:51', broke_et: null, text: `served-np-${sym}`, url: `/served/card/${sym}`, ...o,
});
const NEWPOT = (items: unknown[]) => ({ state: 'ok', items, lead: '🆕', seen_label: '✓', seen_title: 'served-seen-title' });
const EP_ITEM = (sym: string, o: Record<string, unknown> = {}) => ({
  symbol: sym, setup: 'intraday_vcp', emoji: '🌀', label: 'Intraday VCP', kind: 'armed', live: true, trigger: 3.57,
  stop: 3.23, at_et: '16:06', text: `served-ep-${sym}`, url: `/served/eod/${sym}`, ...o,
});
const EODPOT = (items: unknown[], o: Record<string, unknown> = {}) => ({
  state: 'ok', base: '2026-12-02', lead: '🌙', title: 'served-eodpot-title', n: items.length, items,
  skipped_text: null, ...o,
});
function board(o: { newpot?: unknown; eodpot?: unknown; refresh?: number; info?: Record<string, unknown> } = {}): any {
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
  if (o.eodpot !== undefined) b.eodpot = o.eodpot;
  if (o.info) b.info = { ...b.info, ...o.info };
  return b;
}
const res = (body: unknown, ok = true, status = 200) => ({ ok, status, json: async () => body }) as unknown as Response;

type Call = { url: string; method: string; body: string | null };
let serve: () => any = () => board();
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
    if (method === 'POST' && url.includes(`${GGW_PATH}/new/`)) return res({ state: 'seen', symbol: 'VESI', text: null });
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
const card = (c: HTMLElement, s: string) => q(c, `ggw-eodpot-card-${s}`);
const tapCard = async (c: HTMLElement, s: string) => {
  // MOVED 2026-12-26 (ticker links; Ajay: "Whenever I see a ticker I need it to go to our details"): the card's own button.
  fireEvent.click(q(c, `ggw-eodpot-go-${s}`)!);
  for (let i = 0; i < 3; i += 1) await flush();
};
const nonLivePosts = () => calls.filter((x) => x.method !== 'GET' && !x.url.endsWith(GGW_LIVE_PATH));
/** The DOM with the 🌙 additions taken back out: the wrapper replaced by its 🆕 child, the strip and the ⓘ lines gone. */
function withoutEodPot(c: HTMLElement): string {
  const root = q(c, 'ggw-board')!.cloneNode(true) as HTMLElement;
  const wrap = root.querySelector('[data-testid="ggw-strips"]');
  if (wrap) {
    const np = wrap.querySelector('[data-testid="ggw-newpot"]');
    if (np) wrap.replaceWith(np); else wrap.remove();
  }
  root.querySelectorAll('[data-testid="ggw-eodpot"], [data-testid^="ggw-info-eodpot"], [data-testid="ggw-eodpot-unreadable"]')
    .forEach((e) => e.remove());
  return root.outerHTML;
}
const sectionsOf = (c: HTMLElement) => Array.from(c.querySelectorAll('[data-testid^="ggw-section-"]'))
  .map((e) => `${e.getAttribute('data-testid')}|${e.textContent}`);

const origScroll = (Element.prototype as any).scrollIntoView;
beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(Date.parse('2026-12-03T14:52:00.000Z'));
  vi.stubGlobal('localStorage', memStorage());
  vi.stubGlobal('EventSource', function EventSource() {} as unknown as typeof EventSource);
  serve = () => board({ newpot: NEWPOT([NP_ITEM('VESI')]), eodpot: EODPOT([EP_ITEM('BFRG'), EP_ITEM('R1'), EP_ITEM('H2'), EP_ITEM('VESI')]) });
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

describe('🌙 the EOD row on the board', { timeout: 20000 }, () => {
  it('NEGATIVE: no `eodpot` → no wrapper; the 🆕 strip is the FIRST child (the 11-30 pin shape)', async () => {
    serve = () => board({ newpot: NEWPOT([NP_ITEM('VESI')]) });
    const c = await mount();
    expect(q(c, 'ggw-strips')).toBeNull();
    expect(q(c, 'ggw-eodpot')).toBeNull();
    expect(q(c, 'ggw-board')!.firstElementChild!.getAttribute('data-testid')).toBe('ggw-newpot');
  });
  it.each([
    ['an empty ok block', () => EODPOT([])],
    ['an off block with items', () => EODPOT([EP_ITEM('BFRG')], { state: 'off' })],
    ['junk', () => ({ items: [EP_ITEM('BFRG')] })],
  ])('NEGATIVE: %s → the board DOM is byte-identical to the board without the key', async (_n, ep) => {
    serve = () => board({ newpot: NEWPOT([NP_ITEM('VESI')]) });
    const a = q(await mount(), 'ggw-board')!.outerHTML;
    cleanup();
    serve = () => board({ newpot: NEWPOT([NP_ITEM('VESI')]), eodpot: ep() });
    const c = await mount();
    expect(q(c, 'ggw-board')!.outerHTML).toBe(a);
  });
  it('NEGATIVE: with the block, taking the wrapper + strip back out gives exactly the board without it', async () => {
    const withIt = withoutEodPot(await mount());
    cleanup();
    serve = () => board({ newpot: NEWPOT([NP_ITEM('VESI')]) });
    const c = await mount();
    expect(withIt).toBe(q(c, 'ggw-board')!.outerHTML);
  });
  it('with the block: `ggw-strips` is the first child, the 🆕 strip first inside it, then the 🌙 row in served order', async () => {
    const c = await mount();
    const root = q(c, 'ggw-board')!;
    const wrap = root.firstElementChild as HTMLElement;
    expect(wrap.getAttribute('data-testid')).toBe('ggw-strips');
    expect(wrap.className).toBe('ggw-strips');
    expect(Array.from(wrap.children).map((e) => e.getAttribute('data-testid'))).toEqual(['ggw-newpot', 'ggw-eodpot']);
    expect(Array.from(q(c, 'ggw-eodpot')!.querySelectorAll('.ggw-eodpot-card')).map((e) => e.getAttribute('data-testid')))
      .toEqual(['ggw-eodpot-card-BFRG', 'ggw-eodpot-card-R1', 'ggw-eodpot-card-H2', 'ggw-eodpot-card-VESI']);
    expect(wrap.compareDocumentPosition(c.querySelector('.ggw-head')!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
  it('with the 🆕 strip empty the wrapper holds the 🌙 row alone', async () => {
    serve = () => board({ eodpot: EODPOT([EP_ITEM('BFRG')]) });
    const c = await mount();
    const wrap = q(c, 'ggw-board')!.firstElementChild as HTMLElement;
    expect(wrap.getAttribute('data-testid')).toBe('ggw-strips');
    expect(Array.from(wrap.children).map((e) => e.getAttribute('data-testid'))).toEqual(['ggw-eodpot']);
  });
  it('the 🆕 ✓ still hides only its own chip and POSTs the one path with the one body; the 🌙 cards are untouched', async () => {
    const c = await mount();
    fireEvent.click(q(c, 'ggw-newpot-seen-VESI')!);
    for (let i = 0; i < 3; i += 1) await flush();
    expect(q(c, 'ggw-newpot-chip-VESI')).toBeNull();
    expect(nonLivePosts().map((x) => [x.method, x.url.replace(/^.*?(\/chart-maps)/, '$1'), x.body])).toEqual([
      ['POST', '/chart-maps/gajjala-watch/new/VESI/seen', JSON.stringify({ broke_et: null })]]);
    expect(card(c, 'VESI')).not.toBeNull();                                        // the same name's 🌙 card stays
    expect(c.querySelectorAll('.ggw-eodpot-card')).toHaveLength(4);
    expect(q(c, 'ggw-board')!.firstElementChild!.getAttribute('data-testid')).toBe('ggw-strips');
  });
  it('NEGATIVE: a 🌙 tap never writes (no POST / DELETE / PUT), seated or not', async () => {
    const c = await mount();
    await tapCard(c, 'H2');
    await tapCard(c, 'R1');
    expect(nonLivePosts()).toEqual([]);
  });
  it('a 🌙 tap on a name in the folded ✅ section (phone, org mode) unfolds it, outlines it and scrolls once', async () => {
    const c = await mount();
    expect(isShown(c, 'R1')).toBe(false);
    await tapCard(c, 'R1');
    expect(isShown(c, 'R1')).toBe(true);
    expect(tile(c, 'R1')!.classList.contains('ggw-tile-focus')).toBe(true);
    expect(scrolled.filter((x) => x === 'ggw-R1')).toHaveLength(1);
    expect(q(c, 'loc')!.textContent).toBe('/chart-maps');                         // never navigates for a seated name
  });
  it('a 🌙 tap on a name hidden by his pick joins the pick, never clears it (desktop)', async () => {
    phoneNow = false;
    window.localStorage.setItem(GGW_PICK_KEY, 'H1');
    const c = await mount();
    expect(isShown(c, 'H2')).toBe(false);
    await tapCard(c, 'H2');
    expect(isShown(c, 'H2')).toBe(true);
    expect(isShown(c, 'H1')).toBe(true);
    expect(tile(c, 'H2')!.classList.contains('ggw-tile-focus')).toBe(true);
    expect(scrolled.filter((x) => x === 'ggw-H2')).toHaveLength(1);
    expect(window.localStorage.getItem(GGW_PICK_KEY)!.split(',').sort()).toEqual(['H1', 'H2']);
    expect(window.localStorage.getItem('ggw.pickAt')).toBeNull();
  });
  it('an unseated 🌙 card navigates to its served url', async () => {
    const c = await mount();
    await tapCard(c, 'BFRG');
    expect(q(c, 'loc')!.textContent).toBe('/served/eod/BFRG');
  });
  it('NEGATIVE: the section list, the heads and the pager are equal with and without the block (no sixth section)', async () => {
    const c1 = await mount();
    const secA = sectionsOf(c1);
    const pagerA = q(c1, 'ggw-pager')!.outerHTML;
    cleanup();
    serve = () => board({ newpot: NEWPOT([NP_ITEM('VESI')]) });
    const c2 = await mount();
    expect(secA).toEqual(sectionsOf(c2));
    expect(secA.length).toBeGreaterThan(0);
    expect(secA.some((s) => /eod/i.test(s))).toBe(false);
    expect(pagerA).toBe(q(c2, 'ggw-pager')!.outerHTML);
  });
  it('[C6] the ⓘ fold shows eodpot_text and skipped_text once each; no rule sentence outside it', async () => {
    serve = () => board({ newpot: NEWPOT([NP_ITEM('VESI')]),
      eodpot: EODPOT([EP_ITEM('BFRG')], { skipped_text: 'served-eodpot-skipped' }),
      info: { eodpot_text: 'served-eodpot-rule' } });
    const c = await mount();
    const rule = q(c, 'ggw-info-eodpot')!;
    const skip = q(c, 'ggw-info-eodpot-skipped')!;
    expect(rule.textContent).toBe('served-eodpot-rule');
    expect(skip.textContent).toBe('served-eodpot-skipped');
    expect(rule.closest('details.ggw-info')).not.toBeNull();
    expect(skip.closest('details.ggw-info')).not.toBeNull();
    const all = q(c, 'ggw-board')!.textContent!;
    expect(all.split('served-eodpot-rule')).toHaveLength(2);
    expect(all.split('served-eodpot-skipped')).toHaveLength(2);
    const fold = c.querySelector('details.ggw-info')!;
    const prev = fold.querySelector('[data-testid="ggw-info-eod"]');
    if (prev) expect(prev.compareDocumentPosition(rule) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(rule.compareDocumentPosition(skip) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(q(c, 'ggw-strips')!.textContent).not.toContain('served-eodpot-rule');
  });
  it('a 0-card day: the strip is absent but the ⓘ fold still names who was left out', async () => {
    serve = () => board({ eodpot: EODPOT([], { skipped_text: 'served-eodpot-skipped' }), info: { eodpot_text: 'served-eodpot-rule' } });
    const c = await mount();
    expect(q(c, 'ggw-strips')).toBeNull();
    expect(q(c, 'ggw-eodpot')).toBeNull();
    expect(q(c, 'ggw-info-eodpot-skipped')!.textContent).toBe('served-eodpot-skipped');
  });
  it('unreadable → ONE warn line with the served words, no strip, no wrapper', async () => {
    serve = () => board({ newpot: NEWPOT([NP_ITEM('VESI')]),
      eodpot: { state: 'unreadable', text: 'served-eodpot-fault', items: [EP_ITEM('BFRG')] } });
    const c = await mount();
    const w = c.querySelectorAll('[data-testid="ggw-eodpot-unreadable"]');
    expect(w).toHaveLength(1);
    expect(w[0].textContent).toBe('served-eodpot-fault');
    expect(w[0].className).toBe('ggw-line ggw-warn');
    expect(q(c, 'ggw-eodpot')).toBeNull();
    expect(q(c, 'ggw-strips')).toBeNull();
    expect(q(c, 'ggw-board')!.firstElementChild!.getAttribute('data-testid')).toBe('ggw-newpot');
    expect(q(c, 'ggw-board')!.textContent!.split('served-eodpot-fault')).toHaveLength(2);
  });
  it('the fitted grid re-measures when the 🌙 row leaves (no strip-height gap)', async () => {
    phoneNow = false;
    serve = () => board({ refresh: 60, eodpot: EODPOT([EP_ITEM('BFRG')]) });
    const STRIP = 40;
    vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
      const top = this.classList.contains('ggw-board') ? 100
        : 180 + (document.querySelector('[data-testid="ggw-strips"]') ? STRIP : 0);
      return { width: 800, height: 150, top, left: 0, x: 0, y: top, right: 800, bottom: top + 150, toJSON: () => ({}) } as DOMRect;
    });
    const c = await mount();
    const rowH = () => (c.querySelector('.ggw-grid') as HTMLElement).style.getPropertyValue('--ggw-row-h');
    const vh = window.innerHeight;
    const fits = (top: number) => [1, 2, 3, 4].map((n) => `${ggwFitRowHeight({ vh, top, below: 0, gap: 0 }, n)}px`);
    const before = rowH();
    const n = fits(120).indexOf(before);
    expect(n).toBeGreaterThanOrEqual(0);                                           // measured with the 🌙 row above
    serve = () => board({ refresh: 60 });
    await act(async () => { await vi.advanceTimersByTimeAsync(60_000); });
    for (let i = 0; i < 3; i += 1) await flush();
    expect(q(c, 'ggw-strips')).toBeNull();
    expect(rowH()).toBe(fits(80)[n]);
    expect(rowH()).not.toBe(before);
  });
});

describe('🌙 board source negatives (contract shape)', () => {
  const src = boardSrc as string;
  it('<GgwNewPotStrip is written exactly once; <GgwEodPotStrip exactly once', () => {
    expect(src.split('<GgwNewPotStrip')).toHaveLength(2);
    expect(src.split('<GgwEodPotStrip')).toHaveLength(2);
  });
  it("NEGATIVE: no 'eod' literal, no ggw-section-eod, no eod section key", () => {
    expect(src).not.toMatch(/'eod'/);
    expect(src).not.toContain('ggw-section-eod');
    expect(src).not.toMatch(/key: 'eod'|sec\.key === 'eod'/);
  });
});
