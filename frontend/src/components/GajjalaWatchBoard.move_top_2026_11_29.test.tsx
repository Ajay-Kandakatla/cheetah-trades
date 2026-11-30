/* ⬆ Move to top on 👀 Gajjala's Watch — the REAL board (2026-11-29, spec ggwup §3.2 / §4 WP fe tests 1–15).
 * Ajay 2026-11-29: "Also in the watch list I want to have a custom sort like a Move Up button to move something to top".
 * The 2026-11-17 auto fixture (12 of his names, then 18 🤖 rows) + a served 🚫 block; fetch routed by method + path; the
 * ⬆ answers are held until a test releases them (deferred). Every served word is a stand-in ("served …").
 * Variant B (his pick 2026-11-29, "Separate 'moved' mark"): the server keeps a ⬆ as the row's own `moved_at`; the row's
 * `added_at` (the tile's "👤 added …" word) is served unchanged, so these served boards after a ⬆ change the ORDER and add
 * `moved_at` only.
 * Positives: ⬆ on his non-first SHOWN tiles only; the tile moves first (grid + chips) BEFORE the POST answers; ONE POST
 * to ${API}${ggwSymbolPath(SYM)}/top on the write queue, ONE full re-GET per drain; an in-flight ⬆ survives a minute GET;
 * the dense grid follows; the added word stays the ➕ time; the pick (this browser's and another browser's) survives a ⬆;
 * never `ggw.pickAt`, nothing kept in this browser.
 * NEGATIVES: refusal / 500 / network / served error snap back; a standing head line is never wiped; after ANY ⬆ tap every
 * ⬆ ignores taps until the board re-reads (the 3-column desktop grid included — his pick B, 2026-11-29); the first shown
 * under a pick has no ⬆; the add box sends nothing for "/"; only the ⬆'s own commit skips the scroll hold; the tile file
 * is untouched. UNMEASURED — display only.
 * 2026-11-29 later (tests 16–22) — Ajay on AEHL, a 🤖-added row: "Where is the button to move up"; his pick "Make it mine,
 * on top": every 🤖 row has ⬆; its tap = the EXISTING ➕ add path (ONE POST to ${API}${ggwSymbolPath(SYM)}, never /top),
 * lifted first at once, the served add words printed verbatim; a refusal / fault snaps back; the board-wide guard holds. */
const FX = vi.hoisted(() => ({ dense: false }));
const HOLD = vi.hoisted(() => ({ log: [] as boolean[] }));
vi.mock('../lib/ggwFrames', async (orig) => {
  const real = (await orig()) as Record<string, any>;
  const legacy = (await (await import('../test/ggwFramesLegacy')).ggwFramesLegacy(orig)) as Record<string, any>;
  return {
    ...legacy,
    readGgwFrames: () => (FX.dense ? real.readGgwFrames() : legacy.readGgwFrames()),
    readGgwStretchFrames: () => (FX.dense ? real.readGgwStretchFrames() : legacy.readGgwStretchFrames()),
    readGgwVolAvg: () => (FX.dense ? real.readGgwVolAvg() : legacy.readGgwVolAvg()),
  };
});
/* test 15 [C7]: the hold is recorded — skip() read from a layout effect on every commit (no layout in jsdom anyway) */
vi.mock('../hooks/useGgwScroll', async (orig) => {
  const m = (await orig()) as Record<string, any>;
  const { useLayoutEffect } = await import('react');
  return {
    ...m,
    useGgwHold: (_g: unknown, _on: boolean, _deps: unknown, skip: () => boolean) => {
      useLayoutEffect(() => { HOLD.log.push(skip()); });
    },
  };
});
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import autoFixture from './__fixtures__/gajjala_watch_board_auto_2026_11_17.json';
import golden from '../lib/__fixtures__/ggwAllRules.golden.json';
vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));
import GajjalaWatchBoard from './GajjalaWatchBoard';
import { API } from '../lib/apiBase';
import { GG_BROKER_PATH } from '../lib/gajjala';
import { GGW_LAYOUT_KEY, GGW_LIVE_PATH, GGW_PATH, GGW_PICK_AT_KEY, GGW_PICK_KEY, GGW_SEEN_KEY, ggwSymbolPath } from '../lib/gajjalaWatch';
import type { GgwBroker } from '../lib/ggwBroker';
import { GGW_MOVE_TOP_ADD_TITLE } from '../lib/ggwMoveTop';
import boardSrc from './GajjalaWatchBoard.tsx?raw';
import tileSrc from './GajjalaWatchTile.tsx?raw';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const RAW = autoFixture as any;
const HIS: string[] = RAW.rows.filter((r: any) => !r.auto).map((r: any) => r.symbol);
const MACHINE: string[] = RAW.rows.filter((r: any) => r.auto).map((r: any) => r.symbol);
const BLOCK: GgwBroker = {
  toggle: '🚫', text: '🚫 served broker word', title: 'served mark title', editable: true,
  fault_text: null, auto_text: null, auto_fault_text: null,
};
/** A served board: his rows in `order` (default the fixture's), every machine row after; `added` = {SYM: ISO} (the ➕
 *  time); `movedAt` = {SYM: ISO} (Variant B — the row's own ⬆ mark, the key absent on every other row). */
function served(order: string[] = HIS, added: Record<string, string> = {}, keepHis: string[] = HIS,
  movedAt: Record<string, string> = {}): any {
  const b = clone(RAW);
  b.broker = clone(BLOCK);
  const his = new Map<string, any>(b.rows.filter((r: any) => !r.auto).map((r: any) => [r.symbol, r]));
  const rows = order.filter((s) => keepHis.includes(s)).map((s) => his.get(s));
  b.rows = [...rows, ...b.rows.filter((r: any) => r.auto)];
  for (const r of b.rows) {
    r.broker_text = null;
    if (added[r.symbol]) r.added_at = added[r.symbol];
    if (movedAt[r.symbol]) r.moved_at = movedAt[r.symbol];
  }
  b.symbols = keepHis.slice();
  return b;
}
function memStorage(): Storage {
  const m = new Map<string, string>();
  return {
    get length() { return m.size; }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
  } as Storage;
}

type Call = { url: string; method: string };
type Reply = { status: number; body?: unknown } | 'reject';
let calls: Call[] = [];
let serve: () => any = () => served();
let addReply: (sym: string) => unknown = () => ({ state: 'added', symbols: HIS, symbol: null, text: null });
/** the held ⬆ answers, in POST order */
let tops: Array<{ sym: string; reply: (r: Reply) => void }> = [];
/** holdAdds → every ➕ POST (the add path) waits in `adds` until a test releases it; addReply may answer 'reject' */
let holdAdds = false;
let adds: Array<{ sym: string; reply: (r: Reply) => void }> = [];
/** holdGets → every full board GET waits until a test releases it (the "board re-read" of the tap guard) */
let holdGets = false;
let heldGets: Array<() => void> = [];
const moved = (sym: string, at: string) => ({ status: 200, body: {
  state: 'moved', symbols: HIS, symbol: sym, text: `⬆ ${sym} served moved words`, moved_at: at } });

async function mount(board: () => any = () => served()) {
  vi.stubGlobal('matchMedia', (q: string) => ({ matches: false, media: q, addEventListener: () => {}, removeEventListener: () => {} }));
  calls = [];
  tops = [];
  adds = [];
  holdAdds = false;
  holdGets = false;
  heldGets = [];
  serve = board;
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL, init?: RequestInit) => {
    const url = String(u);
    const method = (init?.method ?? 'GET').toUpperCase();
    calls.push({ url, method });
    const ok = (j: unknown) => ({ ok: true, status: 200, json: async () => j } as unknown as Response);
    if (method === 'POST' && url.endsWith('/top')) {
      const sym = decodeURIComponent(url.slice(0, -'/top'.length).split('/').pop()!);
      return new Promise<Response>((res, rej) => {
        tops.push({ sym, reply: (r) => {
          if (r === 'reject') rej(new TypeError('network'));
          else res({ ok: r.status === 200, status: r.status, json: async () => r.body } as unknown as Response);
        } });
      });
    }
    if (method === 'POST' && url.endsWith(GGW_LIVE_PATH)) return ok({ state: 'ok', stream: { on: true, state: 'live' }, symbols: [] });
    if (method === 'POST' && url.endsWith(GG_BROKER_PATH)) return ok({ state: 'ok', symbols: [] });
    if (method === 'POST' && url.includes(`${GGW_PATH}/symbols/`)) {
      const sym = decodeURIComponent(url.split('/').pop()!);
      if (holdAdds) {
        return new Promise<Response>((res, rej) => {
          adds.push({ sym, reply: (r) => {
            if (r === 'reject') rej(new TypeError('network'));
            else res({ ok: r.status === 200, status: r.status, json: async () => r.body } as unknown as Response);
          } });
        });
      }
      const a = addReply(sym);
      if (a === 'reject') throw new TypeError('network');
      return ok(a);
    }
    if (method === 'POST') return ok({ items: {}, rows: {} });
    if (url.includes('/short-interest/') || url.includes('/growth/')) return ok({ items: {}, tags: {} });
    if (url.includes('?symbols=')) return ok({ ...serve(), rows: [] });
    if (holdGets) return new Promise<Response>((res) => { heldGets.push(() => res(ok(serve()))); });
    return ok(serve());
  }));
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala_watch']}><GajjalaWatchBoard /></MemoryRouter>);
  for (let i = 0; i < 4; i += 1) await act(async () => { await vi.advanceTimersByTimeAsync(0); });
  return r.container;
}
const flush = async () => { for (let i = 0; i < 6; i += 1) await act(async () => { await vi.advanceTimersByTimeAsync(0); }); };
const answer = async (i: number, r: Reply) => { await act(async () => { tops[i].reply(r); }); await flush(); };
const answerAdd = async (i: number, r: Reply) => { await act(async () => { adds[i].reply(r); }); await flush(); };
const minute = async () => { await act(async () => { await vi.advanceTimersByTimeAsync(61_000); }); await flush(); };
const tile = (c: ParentNode, s: string) => c.querySelector(`[data-testid="ggw-tile-${s}"]`) as HTMLElement;
const upBtn = (c: ParentNode, s: string) => c.querySelector(`[data-testid="ggw-movetop-${s}"]`) as HTMLButtonElement | null;
const tap = (c: ParentNode, s: string) => { fireEvent.click(upBtn(c, s)!); };
const gridOrder = (c: ParentNode) => Array.from((c.querySelector('.ggw-grid') as HTMLElement).children)
  .map((e) => e.getAttribute('data-testid') ?? '').filter((t) => t.startsWith('ggw-tile-')).map((t) => t.slice('ggw-tile-'.length));
const shownOrder = (c: ParentNode) => gridOrder(c).filter((s) => !tile(c, s).hidden);
const chipOrder = (c: ParentNode) => Array.from(c.querySelectorAll('.ggw-pager-sym'))
  .map((e) => (e.getAttribute('data-testid') ?? '').slice('ggw-pager-'.length));
const topPosts = () => calls.filter((x) => x.method === 'POST' && x.url.endsWith('/top'));
/** the ➕ add path POSTs (the symbol route, never /top) */
const addPosts = () => calls.filter((x) => x.method === 'POST' && x.url.includes(`${GGW_PATH}/symbols/`) && !x.url.endsWith('/top'));
/** the served board after a ➕ of the 🤖 row `sym`: it is his now (no `auto`), first among his */
function servedMine(sym: string): any {
  const b = served();
  const at = b.rows.findIndex((r: any) => r.symbol === sym);
  const [r] = b.rows.splice(at, 1);
  r.auto = null;
  b.rows.unshift(r);
  b.symbols = [sym, ...b.symbols];
  return b;
}
const fullGets = () => calls.filter((x) => x.method === 'GET' && x.url === `${API}${GGW_PATH}`);
const msgText = () => screen.queryByTestId('ggw-msg')?.textContent ?? null;
const ups = (c: ParentNode) => Array.from(c.querySelectorAll('.ggw-movetop')).map((e) => (e.getAttribute('data-testid') ?? '').slice('ggw-movetop-'.length));
/** the served order with `s` first among his */
const first = (s: string, base: string[] = HIS) => [s, ...base.filter((x) => x !== s)];
const LAST = HIS[HIS.length - 1];
/** §5.2: the live board JSON path (read once by the main session); unset → the live block is skipped */
const LIVE_JSON: string | undefined = (globalThis as any).process?.env?.GGW_LIVE_JSON;
const REPLACED = '➕ ZZZ served added words — served replaced OMH';

/** a standing head line: a box add answered `replaced` (its served words print) */
async function standingLine(c: HTMLElement) {
  addReply = (sym) => ({ state: 'replaced', symbols: HIS, symbol: sym, text: REPLACED, replaced: 'OMH' });
  fireEvent.change(c.querySelector('.ggw-input')!, { target: { value: 'ZZZ' } });
  fireEvent.submit(c.querySelector('.ggw-add')!);
  await flush();
  expect(msgText()).toBe(REPLACED);
}

describe('⬆ Move to top on the 👀 Watch board', { timeout: 30000 }, () => {
  beforeEach(() => {
    FX.dense = false;
    HOLD.log = [];
    addReply = () => ({ state: 'added', symbols: HIS, symbol: null, text: null });
    vi.useFakeTimers();
    vi.stubGlobal('localStorage', memStorage());
    vi.stubGlobal('EventSource', function EventSource() {} as unknown as typeof EventSource);
  });
  afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); document.body.style.overflow = ''; });

  /* PIN MOVED 2026-11-29 (his pick: make it mine) — was "NEGATIVE: none on machine rows"; every 🤖 row now has ⬆. */
  it('1. ⬆ on every his name but the first (no pick) and on every 🤖 row; NEGATIVE: none on his first, none inside ⤢', async () => {
    const c = await mount();
    expect(ups(c)).toEqual([...HIS.slice(1), ...MACHINE]);
    expect(upBtn(c, HIS[0])).toBeNull();
    for (const s of MACHINE) expect(upBtn(c, s), s).not.toBeNull();
    fireEvent.click(screen.getByTestId(`ggw-stretch-btn-${HIS[1]}`));
    await flush();
    const st = screen.getByTestId('ggw-stretch');
    expect(st.querySelector('.ggw-movetop')).toBeNull();
    expect(upBtn(tile(c, HIS[1]), HIS[1])).not.toBeNull();
  });

  it('2. tap ⬆ on his last → first tile AND first chip BEFORE the POST answers; ONE POST to …/top; ONE full re-GET on drain', async () => {
    const c = await mount();
    calls.length = 0;
    tap(c, LAST);
    expect(gridOrder(c)[0]).toBe(LAST);
    expect(gridOrder(c)).toEqual([...first(LAST), ...MACHINE]);
    expect(chipOrder(c)[0]).toBe(LAST);
    await flush();
    expect(topPosts()).toEqual([{ url: `${API}${ggwSymbolPath(LAST)}/top`, method: 'POST' }]);
    expect(fullGets()).toHaveLength(0);
    serve = () => served(first(LAST), {}, HIS, { [LAST]: '2026-11-29T15:02:01.123+00:00' });
    await answer(0, moved(LAST, '2026-11-29T15:02:01.123+00:00'));
    expect(fullGets()).toHaveLength(1);
    expect(topPosts()).toHaveLength(1);
    expect(gridOrder(c)[0]).toBe(LAST);
    expect(chipOrder(c)[0]).toBe(LAST);
  });

  it('3. NEGATIVE: a served `absent` with an empty head line → snaps back at once; ggw-msg = the served text verbatim', async () => {
    const c = await mount();
    tap(c, LAST);
    await flush();
    expect(gridOrder(c)[0]).toBe(LAST);
    expect(msgText()).toBeNull();
    await answer(0, { status: 200, body: { state: 'absent', symbols: HIS, symbol: LAST, text: `${LAST} is not on your watch` } });
    expect(gridOrder(c)).toEqual([...HIS, ...MACHINE]);
    expect(msgText()).toBe(`${LAST} is not on your watch`);
  });

  it('3b. NEGATIVE [C4]: a standing "replaced" line survives an `absent` ⬆; the order snaps back', async () => {
    const c = await mount();
    await standingLine(c);
    tap(c, LAST);
    await flush();
    await answer(0, { status: 200, body: { state: 'absent', symbols: HIS, symbol: LAST, text: `${LAST} is not on your watch` } });
    expect(msgText()).toBe(REPLACED);
    expect(gridOrder(c)).toEqual([...HIS, ...MACHINE]);
  });

  for (const fault of ['reject', 500] as const) {
    it(`4. NEGATIVE: ${fault === 'reject' ? 'a network reject' : 'HTTP 500'} → snaps back; an empty head line stays empty; a standing line stays [C4]`, async () => {
      const c = await mount();
      tap(c, LAST);
      await flush();
      await answer(0, fault === 'reject' ? 'reject' : { status: 500, body: { detail: 'served detail' } });
      expect(gridOrder(c)).toEqual([...HIS, ...MACHINE]);
      expect(msgText()).toBeNull();
      await standingLine(c);
      tap(c, HIS[3]);
      expect(gridOrder(c)[0]).toBe(HIS[3]);
      await flush();
      await answer(1, fault === 'reject' ? 'reject' : { status: 500, body: { detail: 'served detail' } });
      expect(gridOrder(c)).toEqual([...HIS, ...MACHINE]);
      expect(msgText()).toBe(REPLACED);
      expect(c.textContent).not.toContain('served detail');
    });
  }

  it('4b. NEGATIVE: a served `error` → snaps back; ggw-msg = the served error text (a save fault always prints)', async () => {
    const c = await mount();
    await standingLine(c);
    tap(c, LAST);
    await flush();
    await answer(0, { status: 200, body: { state: 'error', symbols: HIS, symbol: LAST, text: 'served could-not-save words' } });
    expect(gridOrder(c)).toEqual([...HIS, ...MACHINE]);
    expect(msgText()).toBe('served could-not-save words');
  });

  it('4c. NEGATIVE: junk answer → snaps back, nothing printed', async () => {
    const c = await mount();
    tap(c, LAST);
    await flush();
    await answer(0, { status: 200, body: ['moved'] });
    expect(gridOrder(c)).toEqual([...HIS, ...MACHINE]);
    expect(msgText()).toBeNull();
  });

  it('5. success `moved` → no ggw-msg when none was showing; a standing line stays verbatim [C4]', async () => {
    const c = await mount();
    serve = () => served(first(LAST), {}, HIS, { [LAST]: '2026-11-29T15:02:01.123+00:00' });
    tap(c, LAST);
    await flush();
    await answer(0, moved(LAST, '2026-11-29T15:02:01.123+00:00'));
    expect(msgText()).toBeNull();
    expect(c.textContent).not.toContain('served moved words');
    await standingLine(c);
    serve = () => served(first(HIS[5], first(LAST)), {}, HIS,
      { [LAST]: '2026-11-29T15:02:01.123+00:00', [HIS[5]]: '2026-11-29T15:03:01.000+00:00' });
    tap(c, HIS[5]);
    await flush();
    await answer(1, moved(HIS[5], '2026-11-29T15:03:01.000+00:00'));
    expect(msgText()).toBe(REPLACED);
    expect(gridOrder(c)[0]).toBe(HIS[5]);
  });

  /* PIN MOVED 2026-11-29 (his pick: Variant B — and his tap-guard call B): was "two quick ⬆ (B then C) → two POSTs in
   * order"; after ANY ⬆ tap every ⬆ now ignores taps until the board re-reads, so the second quick tap sends nothing. */
  it('6. two quick ⬆ (B then C) → ONE POST; a minute GET with the OLD order does not undo B; after the re-read C works', async () => {
    const [A, B, C] = HIS;
    const c = await mount();
    calls.length = 0;
    tap(c, B);
    tap(c, C);
    expect(gridOrder(c).slice(0, 3)).toEqual([B, A, C]);
    await flush();
    expect(topPosts().map((x) => x.url)).toEqual([`${API}${ggwSymbolPath(B)}/top`]);
    await minute();
    expect(fullGets().length).toBeGreaterThanOrEqual(1);
    expect(gridOrder(c).slice(0, 3)).toEqual([B, A, C]);
    expect(topPosts()).toHaveLength(1);
    serve = () => served(first(B), {}, HIS, { [B]: '2026-11-29T15:02:01.000+00:00' });
    const gets = fullGets().length;
    await answer(0, moved(B, '2026-11-29T15:02:01.000+00:00'));
    expect(fullGets()).toHaveLength(gets + 1);
    expect(gridOrder(c).slice(0, 3)).toEqual([B, A, C]);
    tap(c, C);
    expect(gridOrder(c).slice(0, 3)).toEqual([C, B, A]);
    await flush();
    expect(topPosts().map((x) => x.url)).toEqual([`${API}${ggwSymbolPath(B)}/top`, `${API}${ggwSymbolPath(C)}/top`]);
  });

  it('7. dense grid 6 per screen (one frame on) with 8 his names: ⬆ on the 8th → the first tile and the first chip', async () => {
    FX.dense = true;
    const EIGHT = HIS.slice(0, 8);
    const c = await mount(() => served(EIGHT, {}, EIGHT));
    const g = c.querySelector('.ggw-grid') as HTMLElement;
    expect(g.getAttribute('data-frames')!.split(',')).toHaveLength(1);
    expect(g.getAttribute('data-layout')).toBe('6');
    tap(c, EIGHT[7]);
    expect(gridOrder(c)[0]).toBe(EIGHT[7]);
    expect(chipOrder(c)[0]).toBe(EIGHT[7]);
    expect(gridOrder(c)).toEqual([...first(EIGHT[7], EIGHT), ...MACHINE]);
  });

  /* PIN MOVED 2026-11-29 (his pick: Variant B): was "the pick survives this browser's own ⬆ stamps (`ggw.moved`)". The
   * server no longer re-stamps `added_at` on a ⬆, so EVERY browser's pick rules are untouched by it — nothing is kept in
   * this browser (no `ggw.moved` key at all). */
  describe('8. the pick (this browser\'s and another browser\'s) survives a ⬆ — Variant B', () => {
    const P = '2026-11-29T15:00:00.000+00:00';
    const T1 = '2026-11-29T15:10:00.123+00:00';
    const T2 = '2026-11-29T15:11:00.456+00:00';
    const OLD = '2026-11-20T15:00:00.000+00:00';
    const [, , C, B] = HIS;                         // C = XYZQ (shown first under the pick), B = NVDA
    const base = () => Object.fromEntries(HIS.map((s) => [s, OLD]));
    const prime = () => {
      window.localStorage.setItem(GGW_PICK_AT_KEY, String(Date.parse(P)));
      window.localStorage.setItem(GGW_PICK_KEY, `${C},${B}`);
      window.localStorage.setItem(GGW_SEEN_KEY, [...HIS, ...MACHINE].join(','));
    };
    /** pickAt + pick byte for byte; ggw.seen as a SET (it is re-saved in served order on any re-order — a ➕ again too) */
    const keys = () => [window.localStorage.getItem(GGW_PICK_AT_KEY), window.localStorage.getItem(GGW_PICK_KEY),
      (window.localStorage.getItem(GGW_SEEN_KEY) ?? '').split(',').sort().join(',')];
    it('8. ⬆ B then ⬆ C here, marks served after ggw.pickAt → the pick is still [B, C]; pick / pickAt / seen byte-equal; nothing else kept', async () => {
      prime();
      const c = await mount(() => served(HIS, base()));
      expect(shownOrder(c)).toEqual([C, B]);
      const before = keys();
      serve = () => served(first(B), base(), HIS, { [B]: T1 });
      tap(c, B);
      await flush();
      await answer(0, moved(B, T1));
      expect(shownOrder(c)).toEqual([B, C]);
      serve = () => served(first(C, first(B)), base(), HIS, { [B]: T1, [C]: T2 });
      tap(c, C);
      await flush();
      await answer(1, moved(C, T2));
      expect(shownOrder(c)).toEqual([C, B]);
      expect(gridOrder(c).filter((s) => !tile(c, s).hidden)).toHaveLength(2);
      expect(keys()).toEqual(before);
      expect(window.localStorage.getItem('ggw.moved')).toBeNull();
      const stored = Array.from({ length: window.localStorage.length }, (_, i) => window.localStorage.key(i) ?? '');
      expect(stored.filter((k) => /mov|top/i.test(k))).toEqual([]);
      /* 8b. NEGATIVE (the 11-22 residual still works): a later ➕ time on both (a ➕ again elsewhere) → the pick is dropped */
      serve = () => served(first(C, first(B)), { ...base(), [B]: '2026-11-29T16:00:00.000+00:00', [C]: '2026-11-29T16:00:01.000+00:00' });
      await minute();
      expect(shownOrder(c)).toEqual(gridOrder(c));
      expect(gridOrder(c).length).toBe(HIS.length + MACHINE.length);
    });
    it('8c. another browser: a served ⬆ (new order + moved_at after ggw.pickAt, added_at unchanged) → the pick, ggw.seen and ggw.pickAt are untouched', async () => {
      prime();
      const c = await mount(() => served(HIS, base()));
      expect(shownOrder(c)).toEqual([C, B]);
      const before = keys();
      serve = () => served(first(B, first(C)), base(), HIS, { [C]: T1, [B]: T2 });   // his phone ⬆ C then ⬆ B
      await minute();
      expect(gridOrder(c).slice(0, 2)).toEqual([B, C]);
      expect(shownOrder(c)).toEqual([B, C]);
      expect(keys()).toEqual(before);
      expect(topPosts()).toHaveLength(0);
    });
    it('8d. NEGATIVE control: the same served order with RE-STAMPED added_at (what the old one-stamp build served) drops the pick', async () => {
      prime();
      const c = await mount(() => served(HIS, base()));
      expect(shownOrder(c)).toEqual([C, B]);
      serve = () => served(first(B, first(C)), { ...base(), [C]: T1, [B]: T2 });
      await minute();
      expect(shownOrder(c)).toEqual(gridOrder(c));
    });
    it('8e. in flight: a minute GET that already serves B first (its mark) before B\'s POST answers → the pick is kept', async () => {
      prime();
      const c = await mount(() => served(HIS, base()));
      tap(c, B);
      await flush();
      serve = () => served(first(B), base(), HIS, { [B]: T1 });
      await minute();
      expect(tops).toHaveLength(1);
      expect(shownOrder(c)).toEqual([B, C]);
      await answer(0, moved(B, T1));
      expect(shownOrder(c)).toEqual([B, C]);
      expect(window.localStorage.getItem(GGW_PICK_AT_KEY)).toBe(String(Date.parse(P)));
    });
  });

  it('8f. the "👤 added" word stays the ➕ time after a ⬆ (golden payload); no ⬆ word on the tile face', async () => {
    const g = golden as any;
    const his = g.rows.filter((r: any) => !r.auto).map((r: any) => r.symbol);
    const [H0, H1] = his;
    const c = await mount(() => clone(g));
    const when = () => (screen.getByTestId(`ggw-when-${H1}`).textContent ?? '');
    const word = when();
    expect(word).toBe(g.rows.find((r: any) => r.symbol === H1).org.when.text);
    const face = (tile(c, H1).textContent ?? '').replace('⬆', '');      // its ⬆ leaves with the top seat
    tap(c, H1);
    expect(when()).toBe(word);
    const after = clone(g);
    const r1 = after.rows.find((r: any) => r.symbol === H1);
    r1.moved_at = '2026-11-29T15:02:01.123+00:00';
    after.rows = [r1, ...after.rows.filter((r: any) => r.symbol !== H1)];
    serve = () => clone(after);
    await flush();
    await answer(0, moved(H1, '2026-11-29T15:02:01.123+00:00'));
    expect(gridOrder(c)[0]).toBe(H1);
    expect(when()).toBe(word);
    expect(tile(c, H1).textContent).toBe(face);
    expect(tile(c, H1).textContent).not.toMatch(/moved|2026-11-29T15:02/);
    expect(upBtn(c, H0)).not.toBeNull();
  });

  it('9. the top tile\'s ⬆: absent on his first; after ⬆ on another name the OLD first gains it and the new first loses it', async () => {
    const [A, B] = HIS;
    const c = await mount();
    expect(upBtn(c, A)).toBeNull();
    expect(upBtn(c, B)).not.toBeNull();
    tap(c, B);
    expect(upBtn(c, B)).toBeNull();
    expect(upBtn(c, A)).not.toBeNull();
    serve = () => served(first(B), {}, HIS, { [B]: '2026-11-29T15:02:01.000+00:00' });
    await flush();
    await answer(0, moved(B, '2026-11-29T15:02:01.000+00:00'));
    expect(upBtn(c, B)).toBeNull();
    expect(upBtn(c, A)).not.toBeNull();
  });

  /* PIN MOVED 2026-11-29 (his pick: make it mine) — was "zero on 🎯 / 🤖 / ✅ rows"; they now carry ⬆ (the ➕ path). */
  it('10. the real payload (ggwAllRules golden) → ⬆ on his non-first rows AND every 🎯 / 🤖 / ✅ row; none on his first', async () => {
    const g = golden as any;
    const c = await mount(() => clone(g));
    const his = g.rows.filter((r: any) => !r.auto).map((r: any) => r.symbol);
    expect(his.length).toBeGreaterThanOrEqual(2);
    expect(ups(c)).toEqual(g.rows.map((r: any) => r.symbol).filter((s: string) => s !== his[0]));
    expect(upBtn(c, his[0])).toBeNull();
    for (const r of g.rows.filter((x: any) => x.auto)) expect(upBtn(c, r.symbol)!.title, r.symbol).toBe(GGW_MOVE_TOP_ADD_TITLE);
    tap(c, his[his.length - 1]);
    expect(gridOrder(c).filter((s) => his.includes(s))[0]).toBe(his[his.length - 1]);
  });

  describe.skipIf(!LIVE_JSON)('10 live. the live board JSON (GGW_LIVE_JSON) through the board', () => {
    /* PIN MOVED 2026-11-29 (his pick: make it mine) — 🤖 rows now carry ⬆ too. */
    it('⬆ on his non-first rows and every 🤖 row; tap on his last → first', async () => {
      const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
      const fs: any = mod?.default || mod;
      const live = JSON.parse(fs.readFileSync(LIVE_JSON!, 'utf8'));
      const c = await mount(() => clone(live));
      const his = live.rows.filter((r: any) => !r.auto).map((r: any) => r.symbol);
      expect(ups(c)).toEqual(live.rows.map((r: any) => r.symbol).filter((s: string) => s !== his[0]));
      for (const r of live.rows.filter((x: any) => x.auto)) expect(upBtn(c, r.symbol), r.symbol).not.toBeNull();
      if (his.length > 1) {
        tap(c, his[his.length - 1]);
        expect(gridOrder(c)[0]).toBe(his[his.length - 1]);
      }
    });
  });

  /* PIN MOVED 2026-11-29 (his tap-guard call B): was "the slid-in tile ignores its ⬆"; the guard is now board-wide. */
  it('12. NEGATIVE board-wide guard: ⬆ D, then ⬆ of C (slid in) AND of F (not slid in) BEFORE the answer → ignored; after the re-read it works', async () => {
    const SIX = HIS.slice(0, 6);
    const [A, B, C, D, E, F] = SIX;
    const c = await mount(() => served(SIX, {}, SIX));
    tap(c, D);
    expect(gridOrder(c).slice(0, 6)).toEqual([D, A, B, C, E, F]);
    tap(c, C);
    tap(c, F);
    tap(c, B);
    await flush();
    expect(gridOrder(c).slice(0, 6)).toEqual([D, A, B, C, E, F]);
    expect(topPosts()).toHaveLength(1);
    serve = () => served(first(D, SIX), {}, SIX, { [D]: '2026-11-29T15:02:01.000+00:00' });
    await answer(0, moved(D, '2026-11-29T15:02:01.000+00:00'));
    expect(topPosts()).toHaveLength(1);
    expect(tops).toHaveLength(1);
    tap(c, C);
    expect(gridOrder(c).slice(0, 6)).toEqual([C, D, A, B, E, F]);
    await flush();
    expect(topPosts().map((x) => x.url)).toEqual([`${API}${ggwSymbolPath(D)}/top`, `${API}${ggwSymbolPath(C)}/top`]);
  });

  it('12c. NEGATIVE 3-column grid (layout 9, the 1920 desktop case): two quick ⬆ → exactly ONE move request; blocked until the re-read COMPLETES; re-armed after', async () => {
    window.localStorage.setItem(GGW_LAYOUT_KEY, '9');
    const SIX = HIS.slice(0, 6);
    const [A, B, C, D, E, F] = SIX;
    const c = await mount(() => served(SIX, {}, SIX));
    expect((c.querySelector('.ggw-grid') as HTMLElement).getAttribute('data-layout')).toBe('9');
    calls.length = 0;
    tap(c, F);                                       // FOFO
    tap(c, E);                                       // VESI — whatever ⬆ ended under the finger
    await flush();
    expect(topPosts().map((x) => x.url)).toEqual([`${API}${ggwSymbolPath(F)}/top`]);
    expect(gridOrder(c).slice(0, 6)).toEqual([F, A, B, C, D, E]);
    holdGets = true;
    serve = () => served(first(F, SIX), {}, SIX, { [F]: '2026-11-29T15:02:01.000+00:00' });
    await answer(0, moved(F, '2026-11-29T15:02:01.000+00:00'));
    expect(heldGets.length).toBeGreaterThanOrEqual(1);   // the drain re-read is issued, not yet back
    tap(c, E);
    tap(c, B);
    await flush();
    expect(topPosts()).toHaveLength(1);              // still blocked: the re-read has not completed
    holdGets = false;
    await act(async () => { for (const go of heldGets.splice(0)) go(); });
    await flush();
    tap(c, E);
    expect(gridOrder(c).slice(0, 6)).toEqual([E, F, A, B, C, D]);
    await flush();
    expect(topPosts().map((x) => x.url)).toEqual([`${API}${ggwSymbolPath(F)}/top`, `${API}${ggwSymbolPath(E)}/top`]);
  });

  it('12b. [C1] D refused (`absent`) → the snap back clears the guard → the ⬆ of C works at once', async () => {
    const SIX = HIS.slice(0, 6);
    const [A, B, C, D, E, F] = SIX;
    const c = await mount(() => served(SIX, {}, SIX));
    tap(c, D);
    await flush();
    await answer(0, { status: 200, body: { state: 'absent', symbols: SIX, symbol: D, text: `${D} is not on your watch` } });
    expect(gridOrder(c).slice(0, 6)).toEqual([A, B, C, D, E, F]);
    tap(c, C);
    expect(gridOrder(c).slice(0, 6)).toEqual([C, A, B, D, E, F]);
    await flush();
    expect(topPosts()).toHaveLength(2);
    expect(tops.map((t) => t.sym)).toEqual([D, C]);
  });

  it('13. NEGATIVE first shown under a pick [C6]: his [A,B,C], pick [B,C] → B has no ⬆, C has; ⬆ C → C, B; then C has none, B has', async () => {
    const THREE = HIS.slice(0, 3);
    const [A, B, C] = THREE;
    window.localStorage.setItem(GGW_PICK_KEY, `${B},${C}`);
    const c = await mount(() => served(THREE, {}, THREE));
    expect(shownOrder(c)).toEqual([B, C]);
    expect(upBtn(c, A)).toBeNull();
    expect(upBtn(c, B)).toBeNull();
    expect(upBtn(c, C)).not.toBeNull();
    tap(c, C);
    expect(shownOrder(c)).toEqual([C, B]);
    expect(upBtn(c, C)).toBeNull();
    expect(upBtn(c, B)).not.toBeNull();
    await flush();
    expect(topPosts().map((x) => x.url)).toEqual([`${API}${ggwSymbolPath(C)}/top`]);
  });

  it('14. NEGATIVE add box "/" [C5]: "AMD/top" and "BRK/B" send nothing, keep the draft, print nothing; "AMD" → ONE POST', async () => {
    const c = await mount();
    const input = c.querySelector('.ggw-input') as HTMLInputElement;
    for (const v of ['AMD/top', 'BRK/B', ' /x ']) {
      calls.length = 0;
      fireEvent.change(input, { target: { value: v } });
      fireEvent.submit(c.querySelector('.ggw-add')!);
      await flush();
      expect(calls.filter((x) => x.url.includes('/symbols/')), v).toHaveLength(0);
      expect(input.value).toBe(v);
      expect(msgText()).toBeNull();
    }
    calls.length = 0;
    fireEvent.change(input, { target: { value: 'AMD' } });
    fireEvent.submit(c.querySelector('.ggw-add')!);
    await flush();
    expect(calls.filter((x) => x.url.includes('/symbols/'))).toEqual([{ url: `${API}${ggwSymbolPath('AMD')}`, method: 'POST' }]);
  });

  it('15. hold skip [C7]: the ⬆\'s commit skips the hold; the next minute-GET commit does not', async () => {
    const c = await mount();
    expect(HOLD.log.length).toBeGreaterThan(0);
    expect(HOLD.log.every((x) => x === false)).toBe(true);
    HOLD.log = [];
    tap(c, LAST);
    expect(HOLD.log[0]).toBe(true);
    await flush();
    HOLD.log = [];
    await minute();
    expect(HOLD.log.length).toBeGreaterThan(0);
    expect(HOLD.log.every((x) => x === false)).toBe(true);
  });

  /* ── 2026-11-29 later: ⬆ on a 🤖 row = the ➕ add path (his pick "Make it mine, on top") ── */
  it('16. ⬆ on a 🤖 row: add title; tap → first tile + first chip BEFORE the answer; exactly ONE POST to the ➕ path, never /top; ONE re-GET', async () => {
    const c = await mount();
    holdAdds = true;
    for (const s of MACHINE) expect(upBtn(c, s)!.title, s).toBe(GGW_MOVE_TOP_ADD_TITLE);
    for (const s of HIS.slice(1)) expect(upBtn(c, s)!.title, s).toBe('Move to top');
    const X = MACHINE[MACHINE.length - 1];
    fireEvent.change(c.querySelector('.ggw-input')!, { target: { value: 'QQQ' } });   // a draft he is typing
    calls.length = 0;
    tap(c, X);
    expect(gridOrder(c)).toEqual([X, ...HIS, ...MACHINE.filter((s) => s !== X)]);
    expect(chipOrder(c)[0]).toBe(X);
    await flush();
    expect(addPosts()).toEqual([{ url: `${API}${ggwSymbolPath(X)}`, method: 'POST' }]);
    expect(topPosts()).toHaveLength(0);
    expect(fullGets()).toHaveLength(0);
    serve = () => servedMine(X);
    await answerAdd(0, { status: 200, body: { state: 'added', symbols: [X, ...HIS], symbol: X, text: `➕ ${X} served added words` } });
    expect(msgText()).toBe(`➕ ${X} served added words`);
    expect(addPosts()).toHaveLength(1);
    expect(topPosts()).toHaveLength(0);
    expect(fullGets()).toHaveLength(1);
    expect(gridOrder(c)[0]).toBe(X);
    expect(upBtn(c, X)).toBeNull();                                   // his first now
    expect((c.querySelector('.ggw-input') as HTMLInputElement).value).toBe('QQQ');   // NEGATIVE: the box draft is kept
  });

  it('17. NEGATIVE: ⬆ on his own row still POSTs /top only (unchanged) — no ➕ POST', async () => {
    const c = await mount();
    calls.length = 0;
    tap(c, LAST);
    await flush();
    expect(topPosts().map((x) => x.url)).toEqual([`${API}${ggwSymbolPath(LAST)}/top`]);
    expect(addPosts()).toHaveLength(0);
  });

  it('18. a `replaced` answer: the lift stays; the served replaced words print verbatim (the cap rule is the server\'s)', async () => {
    const c = await mount();
    holdAdds = true;
    const X = MACHINE[1];
    tap(c, X);
    await flush();
    serve = () => servedMine(X);
    await answerAdd(0, { status: 200, body: { state: 'replaced', symbols: [X, ...HIS], symbol: X, text: REPLACED, replaced: 'OMH' } });
    expect(msgText()).toBe(REPLACED);
    expect(gridOrder(c)[0]).toBe(X);
    expect(addPosts()).toHaveLength(1);
  });

  for (const [name, reply, words] of [
    ['a served `full`', { status: 200, body: { state: 'full', symbols: HIS, symbol: 'X', text: 'served full words' } }, 'served full words'],
    ['a served `bad_symbol`', { status: 200, body: { state: 'bad_symbol', symbols: HIS, symbol: 'X', text: 'served bad words' } }, 'served bad words'],
    ['a served `error`', { status: 200, body: { state: 'error', symbols: HIS, symbol: 'X', text: 'served error words' } }, 'served error words'],
    ['HTTP 500', { status: 500, body: null }, null],
    ['junk', { status: 200, body: 'added' }, null],
    ['a network reject', 'reject', null],
  ] as Array<[string, Reply, string | null]>) {
    it(`19. NEGATIVE ${name} on the add path → snaps back to its served place and row; head line = ${words ? 'the served words verbatim' : 'none'}; the guard re-arms`, async () => {
      const c = await mount();
      holdAdds = true;
      const X = MACHINE[2];
      const before = tile(c, X).textContent;
      tap(c, X);
      await flush();
      expect(gridOrder(c)[0]).toBe(X);
      await answerAdd(0, reply);
      expect(gridOrder(c)).toEqual([...HIS, ...MACHINE]);
      expect(tile(c, X).textContent).toBe(before);
      expect(msgText()).toBe(words);
      expect(upBtn(c, X)).not.toBeNull();
      tap(c, LAST);                                                   // the refusal cleared the guard at once
      expect(gridOrder(c)[0]).toBe(LAST);
      await flush();
      expect(topPosts()).toHaveLength(1);
      expect(addPosts()).toHaveLength(1);
    });
  }

  it('20. NEGATIVE board-wide guard on a 🤖 tap: other 🤖 / his ⬆ taps before the re-read are ignored (ONE POST); after the re-read it works', async () => {
    const c = await mount();
    holdAdds = true;
    const [X, Y] = [MACHINE[0], MACHINE[1]];
    tap(c, X);
    tap(c, Y);
    tap(c, LAST);
    await flush();
    expect(addPosts().map((x) => x.url)).toEqual([`${API}${ggwSymbolPath(X)}`]);
    expect(topPosts()).toHaveLength(0);
    expect(gridOrder(c)[0]).toBe(X);
    expect(gridOrder(c)[1]).toBe(HIS[0]);
    holdGets = true;
    serve = () => servedMine(X);
    await answerAdd(0, { status: 200, body: { state: 'added', symbols: [X, ...HIS], symbol: X, text: null } });
    expect(heldGets.length).toBeGreaterThanOrEqual(1);
    tap(c, Y);
    await flush();
    expect(addPosts()).toHaveLength(1);                               // still blocked: the re-read has not completed
    holdGets = false;
    await act(async () => { for (const go of heldGets.splice(0)) go(); });
    await flush();
    tap(c, Y);
    expect(gridOrder(c).slice(0, 2)).toEqual([Y, X]);
    await flush();
    expect(addPosts().map((x) => x.url)).toEqual([`${API}${ggwSymbolPath(X)}`, `${API}${ggwSymbolPath(Y)}`]);
  });

  it('21. in flight: a minute GET with the OLD order does not undo the 🤖 lift', async () => {
    const c = await mount();
    holdAdds = true;
    const X = MACHINE[3];
    tap(c, X);
    await flush();
    await minute();
    expect(gridOrder(c)[0]).toBe(X);
    expect(addPosts()).toHaveLength(1);
  });

  it('22. no ⬆ words on the tile face; the 🤖 ⬆ is icon only in .ggw-actions with the house class (the hover-only rule unchanged)', async () => {
    const c = await mount();
    const X = MACHINE[0];
    const t = tile(c, X);
    expect(t.textContent).not.toMatch(/adds it to your names|Move to top/);
    const b = upBtn(c, X)!;
    expect(b.textContent).toBe('⬆');
    expect(b.className).toBe('ggw-btn ggw-movetop');
    expect(b.parentElement!.classList.contains('ggw-actions')).toBe(true);
    const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const fs: any = mod?.default || mod;
    const css = fs.readFileSync(`${(globalThis as any).process.cwd()}/src/styles/ggwFrames.css`, 'utf8');
    expect(css).toContain('.ggw-grid--fit .ggw-tile--one:not(:hover):not(:focus-within) .ggw-actions > :not(.ggw-drawer-btn):not(.ggw-stretch-btn):not(.ggw-remove) { display: none; }');
    expect(css).not.toMatch(/ggw-movetop/);
  });
});

/* ── source guards ── */
const noComments = (t: string) => t.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:'"`])\/\/[^\n]*/g, '$1');
describe('⬆ source guards', () => {
  it('11. GajjalaWatchTile.tsx is untouched — no ⬆ in it', () => {
    expect(tileSrc.length).toBeGreaterThan(1000);
    expect(tileSrc).not.toMatch(/movetop|MoveTop|GGW_MOVE_TOP/);
  });
  it('15. the only `moveSkip.current = true` sits inside the `next !== cur` branch; useGgwHold( once; no ggw.pickAt write by ⬆', () => {
    const code = noComments(boardSrc);
    expect(code.match(/moveSkip\.current = true/g)).toHaveLength(1);
    expect(code).toMatch(/if \(cur && next && next !== cur\) \{ moveSkip\.current = true;/);
    expect(boardSrc.split('useGgwHold(').length - 1).toBe(1);
    expect(code.match(/saveGgwPickAt\(/g)).toHaveLength(1);              // markView only
    const wt = code.slice(code.indexOf('const writeTop'), code.indexOf('const mark = useGgwBrokerMark'));
    expect(wt.length).toBeGreaterThan(200);
    expect(wt).not.toMatch(/saveGgwPickAt|setBusy|setMsg\(null\)/);
    expect(code).not.toMatch(/ggwMoved|GgwMoved|ggwUndatedMoves|ggwSlidIn/);        // Variant B: nothing kept here
  });
  it('2026-11-29 later: a 🤖 row\'s ⬆ goes through the SAME add write (write(\'POST\', sym, true)) — no second add route', () => {
    const code = noComments(boardSrc);
    const wt = code.slice(code.indexOf('const writeTop'), code.indexOf('const mark = useGgwBrokerMark'));
    expect(wt).toMatch(/if \(viaAdd\) \{ write\('POST', sym, true\); return; \}/);
    expect(code.match(/ggwSymbolPath\(sym\)/g)).toHaveLength(1);          // the one add/remove fetch
  });
  it('the board mounts <GgwMoveTopButton once, inside the tile actions slot (never on <GgwStretch); the add box refuses "/"', () => {
    const code = noComments(boardSrc);
    expect(code.match(/<GgwMoveTopButton\b/g)).toHaveLength(1);
    expect(code).toMatch(/actions=\{<>[\s\S]*?<GgwMoveTopButton\b/);
    expect(code).toMatch(/sym\.includes\('\/'\)/);
    const stretch = code.slice(code.indexOf('<GgwStretch '));
    expect(stretch.slice(0, stretch.indexOf('/>'))).not.toMatch(/actions=|GgwMoveTop/);
  });
});
