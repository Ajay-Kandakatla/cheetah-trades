/* 👀 Watch List wired together (2026-12-29, watch_mine spec rev 2 §3.5, §4 fe-wire). Ajay: "I need to have a Ajays watch list
 * with removable button when I do the watch plus button please.. In the same watch list we have multiple straegies with
 * expandable Charts with Order book, and also Volume profile and 9, 21 and 50 EMA and VWAP please on a 5 min time frame by
 * default". Only the API (the shared test world, plus his list held here) and "near the window" are stand-ins. The fold and
 * history markup and today's requests below were taken from the code before this change. The page's own ➕ ships off (CW_PLUS_ON):
 * the tests of its wiring switch it on, every other test runs the shipped value. */
import { useSyncExternalStore } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { answer, type BackendBoards } from '../test/tickerTabsWorld';

const view = vi.hoisted(() => ({ near: false, subs: new Set<() => void>() }));
vi.mock('../hooks/useInView', () => ({
  CARD_CHART_PRELOAD_MARGIN: '400px 0px',
  useInView: () => useSyncExternalStore((f) => { view.subs.add(f); return () => { view.subs.delete(f); }; }, () => view.near),
}));
const sw = vi.hoisted(() => ({ plus: null as boolean | null }));                 // null = the shipped value
vi.mock('../lib/cwMine', async (orig) => {
  const real = await orig<typeof import('../lib/cwMine')>();
  return { ...real, get CW_PLUS_ON() { return sw.plus ?? real.CW_PLUS_ON; } };
});
vi.mock('lightweight-charts', () => ({ ColorType: {}, CrosshairMode: {}, createChart: vi.fn() }));
import { CommonWatchGate } from './CommonWatchGate';
import { CommonWatchChart } from './CommonWatchChart';
import { cwSources, parseCommonWatch } from '../lib/commonWatch';
import { CW_MINE_TITLE, CW_PLUS_ON } from '../lib/cwMine';
import { DS_PATH } from '../lib/dailyShortlist';
import { resetCwWatchTiles } from '../lib/cwWatchTiles';
import { resetGgwList } from '../lib/ggWatchList';
import { TvcScopeContext } from '../lib/tvcStore';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const BOARD = '/chart-maps/common-watch', MINE = `${BOARD}/mine`, LIST = '/chart-maps/gajjala-watch/symbols';
const LOAD = [BOARD, MINE, LIST, DS_PATH].sort();              // 2026-12-30: + the Daily Shortlist above the tabs, one read
const T0 = Date.parse('2026-12-28T11:02:10-05:00');
const clone = (x: unknown): Any => JSON.parse(JSON.stringify(x));
const S = (r: Any, k: string) => r.blocks.flatMap((b: Any) => b.sources).find((s: Any) => s.key === k);

let luk: Any;
let be: BackendBoards;
let board: Any;
let his: string[];                                            // his list, oldest first, as the store keeps it
let asked: string[];                                          // "GET /path?query", in order
let hold: Map<string, Promise<unknown>>;                      // a path whose answer waits
let kept: Map<string, string>;

const listBody = () => ({
  state: 'ok', symbols: [...his], max: 18, full: false, full_text: null,
  labels: { add: '➕ Watch', remove: '➖ Watch', add_title: 'Add {sym}', remove_title: 'Take {sym} off' },
});
const mineBody = () => ({
  state: 'ok', title: CW_MINE_TITLE, count: his.length, max: 18, rows: [...his].reverse().map((symbol) => ({ symbol, added_at: null })),
  words: { empty: 'No names yet.', remove_label: '✕', remove_title: 'Remove {sym} from your watch list', chart_label: 'Chart', info: ['line'] },
});
function served(method: string, url: URL): unknown {
  const p = url.pathname;
  if (p === BOARD) return board;
  if (p === MINE) return mineBody();
  if (p === LIST) return listBody();
  if (p.startsWith(`${LIST}/`) || p.startsWith(`${MINE}/`)) {
    const symbol = decodeURIComponent(p.slice(p.lastIndexOf('/') + 1));
    his = his.filter((s) => s !== symbol);
    if (method === 'POST') his = [...his, symbol];
    return { state: method === 'POST' ? 'added' : 'removed', symbols: [...his], symbol, text: 'done' };
  }
  return answer(url.href, be);
}

beforeEach(async () => {
  const fs: Any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  luk ??= JSON.parse(fs.readFileSync('../backend/tests/fixtures/luk/luk_board_golden_2026_11_01.json', 'utf8'));
  be = { luk, bnf: {} };
  board = answer(BOARD, be);
  his = ['OMH', 'NVDA'];
  asked = [];
  hold = new Map();
  kept = new Map();
  view.near = false;
  sw.plus = null;
  view.subs.clear();
  resetGgwList();
  resetCwWatchTiles();
  vi.useFakeTimers();
  vi.setSystemTime(T0);
  vi.stubGlobal('localStorage', {
    getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, v); }, removeItem: (k: string) => { kept.delete(k); },
  });
  vi.stubGlobal('fetch', vi.fn(async (u: string, init?: RequestInit) => {
    const url = new URL(String(u), 'http://x'), method = init?.method ?? 'GET';
    asked.push(`${method} ${url.pathname}${url.search}`);
    await hold.get(url.pathname);
    const body = clone(served(method, url));
    return { ok: true, status: 200, json: async () => body, text: async () => '' };
  }));
  Element.prototype.scrollIntoView = vi.fn();
});
afterEach(() => { cleanup(); resetGgwList(); resetCwWatchTiles(); vi.useRealTimers(); vi.unstubAllGlobals(); });

const flush = async () => { for (let i = 0; i < 4; i += 1) await act(async () => { await vi.advanceTimersByTimeAsync(0); }); };
const poll = async () => { await act(async () => { await vi.advanceTimersByTimeAsync(5_000); }); await flush(); };
const page = (q = '') => (
  <MemoryRouter initialEntries={[`/chart-maps?tab=gajjala_watch${q}`]}><CommonWatchGate legacy={<i data-testid="old-board" />} /></MemoryRouter>
);
async function open(q = '') { const r = render(page(q)); await flush(); return r; }
const come = async () => { act(() => { view.near = true; view.subs.forEach((f) => f()); }); await flush(); };
/** Everything read since the page's own four, without the method when it is a GET. */
const reads = () => asked.map((a) => a.replace(/^GET /, ''));
const charts = () => reads().filter((a) => !LOAD.includes(a));
const rich = () => reads().filter((a) => /rich=1|gajjala-watch\?symbols=/.test(a));
const names = () => screen.queryAllByTestId(/^cw-mine-row-/).map((e) => e.dataset.testid!.replace('cw-mine-row-', ''));
const toggle = (k: string) => fireEvent.click(screen.getByTestId(`cw-toggle-${k}`));
const rowsView = () => fireEvent.click(screen.getByRole('button', { name: 'Rows' }));
const scrolls = () => (Element.prototype.scrollIntoView as Any).mock.contexts.map((e: Element) => e.id);
const gate = () => { let go = () => {}; const p = new Promise<void>((r) => { go = r; }); return { p, go }; };

describe('his section on the page', () => {
  it.each([['Intraday', '', 'gajjala'], ['Swing', '&cw=swing', 'minervini']])('%s: first under the strip, its header there on the first paint', async (_n, q, first) => {
    const wait = gate();
    hold.set(MINE, wait.p);
    await open(q);
    const strip = screen.getByTestId('cw-strip');
    expect(strip.nextElementSibling).toBe(screen.getByTestId('cw-mine'));
    expect(screen.getByTestId('cw-mine').nextElementSibling).toBe(screen.getByTestId(`cw-source-${first}`));
    expect(screen.getByTestId('cw-mine-toggle').textContent).toContain(CW_MINE_TITLE);
    expect(names()).toEqual([]);
    wait.go();
    await flush();
    expect(names()).toEqual(['NVDA', 'OMH']);
  });
  it('the old board is a button, first in the head, and opens view=gg', async () => {
    await open();
    const b = screen.getByTestId('cw-old-board');
    expect(b.parentElement!.classList.contains('cw-tools')).toBe(true);
    expect(b.parentElement!.firstElementChild).toBe(b);
    expect(b.className).toBe('cw-btn cw-old');
    expect(b.textContent).toBe(board.gg_watch.label);
    fireEvent.click(b);
    await flush();
    expect(screen.getByTestId('old-board')).toBeTruthy();
  });
  it('the button prints the label the server sends, the old board\'s own name; NEGATIVE: no served link → no button', async () => {
    const fs: Any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const py: string = fs.readFileSync('../backend/chart_maps/gajjala_watch/constants.py', 'utf8');
    const label = /^TAB_LABEL = "([^"]+)"/m.exec(py)![1];
    expect(label).not.toBe(board.gg_watch.label);              // the shared fixture keeps the old label: a typed one would show
    board = { ...board, gg_watch: { ...board.gg_watch, label } };
    const r = await open();
    expect(screen.getByTestId('cw-old-board').textContent).toBe(label);
    r.unmount();
    board = { ...board, gg_watch: null };
    await open();
    expect(screen.getByTestId('cw-board')).toBeTruthy();
    expect(screen.queryByTestId('cw-old-board')).toBeNull();
  });
  it('➕ on a card puts the name on top of his list, with no reload; ✕ takes it off only after the answer', async () => {
    sw.plus = true;
    await open();
    const head = screen.getByTestId('cw-card-gajjala-BBBB').querySelector<HTMLElement>('.cw-card-head')!;
    const plus = within(head).getByTestId('ggw-card-btn-BBBB');
    expect(plus.nextElementSibling!.classList.contains('cw-more')).toBe(true);
    fireEvent.click(plus);
    expect(names()).toEqual(['NVDA', 'OMH']);
    await flush();
    expect(asked).toContain(`POST ${LIST}/BBBB`);
    expect(names()).toEqual(['BBBB', 'NVDA', 'OMH']);
    expect(asked.filter((a) => a === `GET ${BOARD}`)).toHaveLength(1);
    const wait = gate();
    hold.set(`${MINE}/BBBB`, wait.p);
    fireEvent.click(screen.getByTestId('cw-mine-remove-BBBB'));
    await flush();
    expect(names()).toEqual(['BBBB', 'NVDA', 'OMH']);
    wait.go();
    await flush();
    expect(names()).toEqual(['NVDA', 'OMH']);
    expect(asked.filter((a) => a.startsWith('DELETE'))).toEqual([`DELETE ${MINE}/BBBB`]);
    expect(plus.textContent).toBe('➕ Watch');
  });
  it('his row opens the 5-min box: one stored-tile read, for that name', async () => {
    await open();
    await come();
    asked = [];
    fireEvent.click(screen.getByTestId('cw-mine-open-OMH'));
    await flush();
    expect(charts()).toEqual(['/chart-maps/gajjala-watch?symbols=OMH']);
    expect(screen.getByTestId('cw-rich-mine-OMH').dataset.view).toBe('rich');
    expect(asked.filter((u) => /depth/i.test(u))).toEqual([]);
    expect(screen.getByTestId('cw-board').querySelectorAll('.depth-btn, .depth-panel')).toHaveLength(0);
    expect(screen.getByTestId('cw-board').textContent).not.toContain('📖');
  });
});

describe('charts are read late', () => {
  it.each([['Intraday', ''], ['Swing', '&cw=swing']])('NEGATIVE: %s: page load asks for the board, his list, its order and the Daily Shortlist, once each, nothing else', async (_n, q) => {
    await open(q);
    expect(reads().sort()).toEqual(LOAD);
  });
  it('a Gajjala card near the window asks its own address with rich=1, once; Luk, closed, asks nothing', async () => {
    await open();
    await come();
    const mine = `${BOARD}/chart/gajjala/`;
    expect(charts().sort()).toEqual([`${mine}AAAA?setup=kiss_fly&rich=1`, `${mine}BBBB?setup=bull_flag&rich=1`]);
    expect(screen.getByTestId('cw-rich-gajjala-AAAA').dataset.view).toBe('rich');
  });
  it('NEGATIVE: list rows and his rows ask nothing until opened', async () => {
    kept.set('cw.view', 'rows');
    await open();
    await come();
    expect(charts()).toEqual([]);
  });
  it('NEGATIVE: a closed section and the subview off screen ask nothing', async () => {
    kept.set('cw.open', '{"gajjala":false}');
    await open();
    await come();
    expect(charts()).toEqual([]);
    expect(screen.getByTestId('cw-block-swing').childElementCount).toBe(0);
  });
  it('NEGATIVE: Minervini, Antonacci and pattern cards ask exactly what they asked before', async () => {
    await open('&cw=swing');
    await come();
    expect(charts()).toEqual([
      '/sepa/short-term/chart/SST-CH-MID/CXW', `${BOARD}/chart/x/BRK.B?setup=s`, '/sepa/antonacci/stock/CART', `${BOARD}/chart/x/MMMM?setup=s`,
    ]);
    for (const k of ['minervini-CXW', 'antonacci-CART', 'patterns-MMMM']) expect(screen.getByTestId(`cw-rich-${k}`).dataset.view).toBe('own');
  });
  it('NEGATIVE: a Luk card asks exactly what it asked before, also when the name is on his list', async () => {
    kept.set('cw.open', '{"gajjala":false,"luk":true}');
    his = ['DDDD'];
    await open();
    await come();
    expect(charts()).toEqual([
      '/chart-maps/luk/tier-boxes', `${BOARD}/chart/luk/DDDD?setup=inside_day_pdh`, '/catalysts/promo-curate/tags', '/day/signal-lab/watchlist',
    ]);
    expect(rich()).toEqual([]);
  });
  it.each([['Intraday', ''], ['Swing', '&cw=swing']])('NEGATIVE: %s: a poll with the same stamps asks for no chart again, and never for the book', async (_n, q) => {
    await open(q);
    await come();
    const before = charts();
    board.snapshot_id = 'next';                               // a new answer, drawn anew, with the same rows in it
    board.title = 'drawn again';
    await poll();
    expect(screen.getByText('drawn again')).toBeTruthy();
    expect(charts()).toEqual(before);
    expect(asked.filter((a) => a.includes('/depth'))).toEqual([]);
  });
});

describe('a new read of a row reads its chart again', () => {
  const next = async (id: string, edit: () => void) => { board.snapshot_id = id; edit(); asked = []; await poll(); };
  it.each([
    ['gajjala', 'BBBB', `${BOARD}/chart/gajjala/BBBB?setup=bull_flag&rich=1`], ['luk', 'DDDD', `${BOARD}/chart/luk/DDDD?setup=inside_day_pdh`],
  ])('%s: its new time, then its new state, one read each; the other rows none', async (source, symbol, url) => {
    kept.set('cw.open', '{"gajjala":true,"luk":true}');
    await open();
    await come();
    const row = () => S(board, source).cards.find((c: Any) => c.symbol === symbol);
    await next('b', () => { row().as_of = '2026-12-28T11:01:00-05:00'; });
    expect(charts()).toEqual([url]);
    await next('c', () => { row().state = 'observed'; });
    expect(charts()).toEqual([url]);
  });
});

describe('a list row opens its box, whatever the strategy', () => {
  it.each([['gajjala', 'BBBB', '', 'rich'], ['luk', 'DDDD', '', 'own'], ['minervini', 'CXW', '&cw=swing', 'own'], ['antonacci', 'CART', '&cw=swing', 'own']])(
    '%s %s', async (source, symbol, q, starts) => {
      sw.plus = true;
      await open(q);
      await come();
      rowsView();
      if (screen.getByTestId(`cw-toggle-${source}`).getAttribute('aria-expanded') === 'false') toggle(source);
      await flush();
      const row = screen.getByTestId(`cw-row-${source}-${symbol}`);
      const line = row.querySelector('.cw-row-line')!;
      const go = line.querySelector<HTMLElement>('.cw-row-open')!;
      const plus = within(row).getByTestId(`ggw-card-btn-${symbol}`);
      expect(plus.parentElement).toBe(line);
      expect(go.nextElementSibling).toBe(plus);
      expect(row.querySelector('.cw-rich')).toBeNull();
      fireEvent.click(go);
      await flush();
      expect(within(row).getByTestId(`cw-rich-${source}-${symbol}`).dataset.view).toBe(starts);
      fireEvent.click(go);
      expect(row.querySelector('.cw-rich')).toBeNull();
    });
  it('NEGATIVE: a row with no chart of its own has no Strategy view to switch to', async () => {
    S(board, 'gajjala').cards[1].chart = null;
    await open();
    rowsView();
    fireEvent.click(screen.getByTestId('cw-row-gajjala-BBBB').querySelector('.cw-row-open')!);
    const box = screen.getByTestId('cw-rich-gajjala-BBBB');
    expect([box.dataset.view, within(box).queryByRole('group', { name: 'Chart view' })]).toEqual(['rich', null]);
  });
});

describe('landing on a card [C7]', () => {
  const CARD = 'cw-gajjala-BBBB';
  it('at once, before his list has answered; once more when the list fills in; never a third time', async () => {
    const wait = gate();
    hold.set(MINE, wait.p);
    await open('&focus=BBBB');
    expect(scrolls()).toEqual([CARD]);
    expect(document.activeElement!.id).toBe(CARD);
    wait.go();
    await flush();
    expect(scrolls()).toEqual([CARD, CARD]);
    await poll();
    expect(scrolls()).toHaveLength(2);
  });
  it.each(['wheel', 'touchmove', 'keydown'])('NEGATIVE: not once he moved himself (%s)', async (type) => {
    const wait = gate();
    hold.set(MINE, wait.p);
    await open('&focus=BBBB');
    fireEvent(document.body, new Event(type, { bubbles: true }));
    wait.go();
    await flush();
    expect(names()).toHaveLength(2);
    expect(scrolls()).toEqual([CARD]);
  });
  it('NEGATIVE: with nothing to land on, his list filling in moves nothing', async () => {
    await open();
    expect(names()).toHaveLength(2);
    expect(scrolls()).toEqual([]);
  });
  it('NEGATIVE: to Swing and back after a landing: he is not pulled to the card again', async () => {
    await open('&focus=BBBB');
    const n = scrolls().length;
    fireEvent.click(screen.getByTestId('cw-tab-swing'));
    await flush();
    fireEvent.click(screen.getByTestId('cw-tab-intraday'));
    await flush();
    expect(scrolls()).toHaveLength(n);
  });
});

describe('what the page drew before is drawn the same', () => {
  it.each([['antonacci', 'CART'], ['minervini', 'CXW']])('%s %s: the strategy chart is the same element, first paint and filled in', async (source, symbol) => {
    const q = '&cw=swing';
    view.near = true;
    const wait = gate();
    const path = source === 'antonacci' ? '/sepa/antonacci/stock/CART' : '/sepa/short-term/chart/SST-CH-MID/CXW';
    hold.set(path, wait.p);
    const row = cwSources(parseCommonWatch(clone(board))!).find((s) => s.key === source)!.cards.find((r) => r.symbol === symbol)!;
    await open(q);
    const alone = render(
      <MemoryRouter initialEntries={[`/chart-maps?tab=gajjala_watch${q}`]}><TvcScopeContext.Provider value={{ on: false, watch: false, owner: false }}>
        <CommonWatchChart chart={row.chart} symbol={symbol} stamp={`${row.setup_key}|${row.as_of ?? ''}`} state={row.state} />
      </TvcScopeContext.Provider></MemoryRouter>);
    const card = screen.getByTestId(`cw-card-${source}-${symbol}`);
    const id = `cw-chart-${symbol}`;
    /* React numbers its generated ids by place in the tree; nothing else may differ */
    const html = (e: HTMLElement) => e.outerHTML.replace(/:r[0-9a-z]+:/g, ':r:');
    const same = () => expect(html(within(card).getByTestId(id))).toBe(html(within(alone.container).getByTestId(id)));
    same();
    const waiting = within(card).getByTestId(id).outerHTML;
    wait.go();
    await flush();
    same();
    expect(within(card).getByTestId(id).outerHTML).not.toBe(waiting);
  });

  const link = (s: string, q: string) => `<a class="tk-link sym-link sym-link--tap" aria-label="Open ${s} on the SEPA page" href="/sepa/${s}?from=chart-maps&amp;from_q=tab%3Dgajjala_watch${q}">${s}</a>`;
  const long = '<span class="cw-side" role="img" aria-label="long">↑</span>';
  const FOLDS: [string, string, string, string][] = [
    ['a day fold row', '', 'cw-fold-gajjala-failed',
      `<li class="cw-row" data-testid="cw-row-gajjala-CCCC" data-state="invalidated"><div class="cw-row-line"><b class="cw-sym">${link('CCCC', '')}</b>${long}`
      + '<span class="cw-setup">Reversal Squeeze</span><span class="cw-state" data-state="invalidated">stopped</span>'
      + '<span class="cw-plan mono">trigger <b>2.10</b> · stop <b>1.98</b></span><span class="cw-muted">stop traded after the 10:35 bar</span></div></li>'],
    ['a swing fold row', '&cw=swing', 'cw-fold-minervini-market_blocked',
      `<li class="cw-row" data-testid="cw-row-minervini-EEEE" data-state="watching"><div class="cw-row-line"><b class="cw-sym">${link('EEEE', '%26cw%3Dswing')}</b>`
      + `<button type="button" class="cw-row-open" aria-expanded="false" aria-label="EEEE chart: 5-week contraction, Watch only">${long}`
      + '<span class="cw-setup">5-week contraction</span><span class="cw-state" data-state="watching">Watch only</span>'
      + '<span class="cw-plan mono">pivot <b>52.10</b> · stop <b>48.90</b></span><span class="cw-muted">market in correction</span></button></div></li>'],
    ['a history row', '', 'cw-history-luk',
      `<li class="cw-row cw-row-line cw-muted"><b>${link('KKKK', '')}</b> <span role="img" aria-label="long">↑</span><span>Intraday VCP</span><span>stopped</span>`
      + '<span class="mono">trigger 4.79 · stop 4.77</span><span>12-24 14:35 ET</span></li>'],
  ];
  it.each(FOLDS)('%s, character for character', async (_n, q, fold, was) => {
    kept.set('cw.open', '{"luk":true}');
    await open(q);
    const box = screen.getByTestId(fold);
    fireEvent.click(box.querySelector('.cw-fold-head')!);
    expect(box.querySelector('li')!.outerHTML).toBe(was);
  });
  it('NEGATIVE: an open swing fold row draws the strategy chart alone: no box, no ➕, no read for the 5-min view', async () => {
    sw.plus = true;
    await open('&cw=swing');
    await come();
    const box = screen.getByTestId('cw-fold-minervini-market_blocked');
    fireEvent.click(box.querySelector('.cw-fold-head')!);
    fireEvent.click(box.querySelector('.cw-row-open')!);
    await flush();
    expect(within(box).getByTestId('cw-chart-EEEE')).toBeTruthy();
    expect(box.querySelector('.cw-rich, .cw-row-line .ggw-card-btn')).toBeNull();
    expect(rich()).toEqual([]);
  });
});

describe('controls', () => {
  it('NEGATIVE: as shipped, no card and no row of either subview has a ➕, every section and box open, and the page makes no POST', async () => {
    expect(CW_PLUS_ON).toBe(false);
    for (const q of ['', '&cw=swing']) for (const how of ['Cards', 'Rows']) {
      const r = await open(q);
      await come();
      fireEvent.click(screen.getByRole('button', { name: how }));
      const done = new Set<Element>();
      for (let i = 0; i < 3; i += 1) {
        for (const b of document.querySelectorAll('button[aria-expanded="false"]')) if (!done.has(b)) { done.add(b); fireEvent.click(b); }
        await flush();
      }
      expect(screen.queryAllByTestId(how === 'Cards' ? /^cw-card-/ : /^cw-row-/).length).toBeGreaterThan(0);
      expect(names()).toEqual(['NVDA', 'OMH']);                // his section still lists the names added elsewhere
      /* a strategy's own chart may bring its shared head's button; this page's css hides it (last test below) */
      expect(screen.queryAllByTestId(/^ggw-card-btn-/).filter((b) => !b.closest('.cw-chart'))).toEqual([]);
      r.unmount();
    }
    expect(asked.filter((a) => !a.startsWith('GET '))).toEqual([]);
  });
  it.each([['Cards', ''], ['Rows', ''], ['Cards', '&cw=swing'], ['Rows', '&cw=swing']])('NEGATIVE: %s %s: none sits inside another, every box open', async (how, q) => {
    sw.plus = true;
    await open(q);
    await come();
    fireEvent.click(screen.getByRole('button', { name: how }));
    const done = new Set<Element>();
    for (let i = 0; i < 3; i += 1) {
      for (const b of document.querySelectorAll('button[aria-expanded="false"]')) if (!done.has(b)) { done.add(b); fireEvent.click(b); }
      await flush();
    }
    expect(document.querySelectorAll('.cw-rich').length).toBeGreaterThan(2);
    expect(document.querySelectorAll('.cw-board :is(a, button) :is(a, button, input, select)')).toHaveLength(0);
  });
  it('430 px: the old-board button and every ➕ take a 40 px rule; the one ➕ of a card is in its own head', async () => {
    const fs: Any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const css = (fs.readFileSync('src/styles/commonWatch.css', 'utf8') as string).replace(/\/\*[\s\S]*?\*\//g, '');
    const phone = css.slice(css.indexOf('@media (max-width: 640px)')).replace(/^[^{]*\{/, '');
    const tall = [...phone.matchAll(/([^{}]+)\{([^{}]*)\}/g)].filter((r) => /min-height: 40px/.test(r[2]) && /min-width: 40px/.test(r[2])).map((r) => r[1].trim());
    const wide = tall.join(',');
    const btn = [...phone.matchAll(/([^{}]+)\{([^{}]*)\}/g)].filter((r) => /min-height: 40px/.test(r[2])).map((r) => r[1].trim()).join(',');
    sw.plus = true;
    await open();
    expect(screen.getByTestId('cw-old-board').matches(btn)).toBe(true);
    const plus = screen.getAllByTestId(/^ggw-card-btn-/).filter((b) => !b.closest('.cw-chart'));
    expect(plus.length).toBeGreaterThan(0);
    for (const b of plus) expect(b.matches(wide)).toBe(true);
    rowsView();
    for (const b of screen.getAllByTestId(/^ggw-card-btn-/)) expect(b.matches(wide)).toBe(true);
    expect(css).toMatch(/\.cw-chart \.ggw-card-btn[^{]*\{ display: none; \}/);
  });
});
