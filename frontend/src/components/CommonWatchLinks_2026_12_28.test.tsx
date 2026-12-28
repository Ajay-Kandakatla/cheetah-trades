/* 👀 Watch List: blocked cards link their ticker, no control sits inside another, and the keyboard reaches and follows every
 * ticker (2026-12-28). Ajay: every ticker on the Watch List opens its SEPA page. The strategies' real charts are drawn, from
 * the shared test world. The address stays put here: each link's target is recorded, so one drawing checks all of them.
 * jsdom has no Tab key and no layout: Tab is the order a browser would use, the 40 px rule is matched, not measured. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { Router } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { answer, type BackendBoards } from '../test/tickerTabsWorld';

vi.mock('../hooks/useInView', () => ({ CARD_CHART_PRELOAD_MARGIN: '400px 0px', useInView: () => true }));
vi.mock('lightweight-charts', () => ({ ColorType: {}, CrosshairMode: {}, createChart: vi.fn() }));
import { CommonWatchGate } from './CommonWatchGate';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const DAY = 'tab=gajjala_watch', SWING = 'tab=gajjala_watch&cw=swing';
const VIEWS: [string, string, 'Cards' | 'Rows'][] = [
  ['Intraday, Cards', DAY, 'Cards'], ['Intraday, Rows', DAY, 'Rows'], ['Swing, Cards', SWING, 'Cards'], ['Swing, Rows', SWING, 'Rows'],
];
const S = (r: Any, k: string) => r.blocks.flatMap((b: Any) => b.sources).find((s: Any) => s.key === k);
const sepa = (sym: string, q: string) => `/sepa/${sym}?${new URLSearchParams({ from: 'chart-maps', from_q: q })}`;
const flush = async (n = 6) => { for (let i = 0; i < n; i += 1) await act(async () => { await new Promise((r) => setTimeout(r, 0)); }); };

const FS = 'node:fs';
let read: (f: string) => string;
let be: BackendBoards;
let body: Any;
let went: string[];
beforeEach(async () => {
  const fs = await import(/* @vite-ignore */ FS);
  read = (f) => fs.readFileSync(f, 'utf8');
  be = { luk: JSON.parse(read('../backend/tests/fixtures/luk/luk_board_golden_2026_11_01.json')), bnf: {} };
  body = answer('/chart-maps/common-watch', be);
  went = [];
  const m = new Map<string, string>();
  vi.stubGlobal('localStorage', { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, v); }, removeItem: (k: string) => { m.delete(k); } });
  vi.stubGlobal('EventSource', class { close() {} addEventListener() {} removeEventListener() {} });
  Element.prototype.scrollIntoView = vi.fn();
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL) => {
    const b = String(u).endsWith('/chart-maps/common-watch') ? body : answer(String(u), be);
    return { ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(b)), text: async () => '' } as unknown as Response;
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

const href = (to: Any): string => (typeof to === 'string' ? to : `${to.pathname ?? ''}${to.search ?? ''}`);
const navigator: Any = { createHref: href, push: (to: Any) => { went.push(href(to)); }, replace: () => {}, go: () => {} };
/** The board with every section, fold, row, drawer and chart note open. */
async function open(q: string, view: 'Cards' | 'Rows') {
  render(<Router location={`/chart-maps?${q}`} navigator={navigator}><CommonWatchGate legacy={<i data-testid="old-board" />} /></Router>);
  await flush();
  fireEvent.click(screen.getByRole('button', { name: view }));
  const done = new Set<Element>();
  for (let round = 0; round < 4; round += 1) {
    for (const b of document.querySelectorAll('button[aria-expanded="false"]')) if (!done.has(b)) { done.add(b); fireEvent.click(b); }
    await flush(4);
  }
  const board = screen.getByTestId('cw-board');
  expect(board.querySelectorAll('.cw-fold-head[aria-expanded="false"], [data-testid^="cw-toggle-"][aria-expanded="false"]')).toHaveLength(0);
  return board;
}
const tickers = (root: ParentNode) => [...root.querySelectorAll<HTMLAnchorElement>('a.sym-link')];

const CONTROL = 'a, button, summary, label, input, select, textarea, [role="button"], [role="link"], [role="tab"]';
/** A box React gave a click handler to, whatever its tag. */
const clicks = (el: Element): boolean => {
  const k = Object.keys(el).find((x) => x.startsWith('__reactProps$'));
  return !!k && typeof (el as Any)[k].onClick === 'function';
};
/** Every link or button that sits in another control, or in a box that has its own click. */
const inside = (root: Element): string[] => [...root.querySelectorAll('a, button')].flatMap((el) => {
  for (let p = el.parentElement; p; p = p.parentElement) if (p.matches(CONTROL) || clicks(p)) return [`${el.outerHTML.slice(0, 80)} in <${p.tagName}>`];
  return [];
});

describe('no control sits inside another', () => {
  it('the check itself sees a link in a button, a button in a link and a link in a clickable box', () => {
    const { container } = render(
      <div>
        <div dangerouslySetInnerHTML={{ __html: '<button><a href="/x">a</a></button><a href="/x"><button>b</button></a><label><a href="/x">c</a></label>' }} />
        <div onClick={() => {}}><p><a href="/x">d</a></p></div>
        <p><a href="/x">fine</a><button type="button">fine</button></p>
      </div>);
    expect(inside(container).map((x) => x.split(' in ')[1])).toEqual(['<BUTTON>', '<A>', '<LABEL>', '<DIV>']);
  });
  it.each(VIEWS)('%s, every fold open', async (_name, q, view) => {
    const board = await open(q, view);
    expect(tickers(board).length).toBeGreaterThan(5);
    expect(board.querySelectorAll('button').length).toBeGreaterThan(5);
    expect(board.querySelectorAll(view === 'Rows' ? '.cw-row' : '.cw-card').length).toBeGreaterThan(0);
    expect(inside(board)).toEqual([]);
  });
});

describe('the keyboard', () => {
  /** What Tab stops at, in order: nothing on this page has a positive tabindex, so it is the page's own order. */
  const stops = () => [...document.querySelectorAll<HTMLElement>('a[href], button, input, select, summary, [tabindex]')]
    .filter((e) => e.tabIndex >= 0 && !(e as HTMLButtonElement).disabled && !e.closest('[hidden]'));
  it.each(VIEWS)('%s: Tab reaches every ticker, Enter follows it', async (_name, q, view) => {
    const board = await open(q, view);
    expect(document.querySelectorAll('[tabindex]:not([tabindex="0"]):not([tabindex="-1"])')).toHaveLength(0);
    const order = stops();
    for (const a of tickers(board)) {
      expect(order, a.outerHTML).toContain(a);
      a.focus();
      expect(document.activeElement).toBe(a);
      went = [];
      if (fireEvent.keyDown(a, { key: 'Enter' })) fireEvent.click(a);          // what a browser does with Enter on a link
      expect(went).toEqual([sepa(a.textContent!, q)]);
    }
  });
  it('NEGATIVE: Tab does not stop at a ticker while its section is closed', async () => {
    await open(SWING, 'Rows');
    const row = () => stops().filter((e) => e.closest('[data-testid^="cw-row-minervini-"]'));
    expect(row().length).toBeGreaterThan(0);
    fireEvent.click(screen.getByTestId('cw-toggle-minervini'));
    expect(row()).toEqual([]);
  });
  it('the focused ticker is outlined, and no rule of these stylesheets takes the outline away', () => {
    const css = ['symbolLink', 'commonWatch'].map((f) => read(`src/styles/${f}.css`).replace(/\/\*[\s\S]*?\*\//g, '')).join('\n');
    const rules = [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map((r) => [r[1].trim(), r[2]]);
    expect(rules.filter(([s, b]) => s.split(',').some((x) => x.trim() === 'a.tk-link.sym-link:focus-visible') && /outline: 2px solid/.test(b))).toHaveLength(1);
    expect(rules.filter(([, b]) => /outline(-width|-style)?:\s*(none|0)/.test(b))).toEqual([]);
  });
});

describe('a phone (430 px)', () => {
  it.each(VIEWS)('%s: every ticker takes the rule that makes it 40 px wide and 40 px tall', async (_name, q, view) => {
    const css = read('src/styles/symbolLink.css').replace(/\/\*[\s\S]*?\*\//g, '');
    const phone = css.slice(css.indexOf('@media (max-width: 640px)')).replace(/^[^{]*\{/, '');
    const at = (want: RegExp) => [...phone.matchAll(/([^{}]+)\{([^{}]*)\}/g)].filter((r) => want.test(r[2])).map((r) => r[1].trim()).join(',');
    const board = await open(q, view);
    for (const a of tickers(board)) expect([a.matches(at(/min-width: 40px/)), a.matches(at(/min-height: 40px/))], a.outerHTML).toEqual([true, true]);
  });
});

describe('Minervini blocked by the market', () => {
  /** Nothing ready: the blocked rows are drawn as cards, each with its own chart. */
  const block = (symbols: string[]) => {
    const s = S(body, 'minervini');
    const row = s.folds.find((f: Any) => f.key === 'market_blocked').rows[0];
    s.cards = symbols.map((symbol, i) => ({
      ...row, symbol, setup_key: `b${i}`, fold: 'market_blocked', is_top: false, state_label: 'blocked: market in correction',
      chart: { kind: 'sst', url: `/sepa/short-term/chart/SST-CH-MID/${symbol}`, frame: '1D', frame_label: 'Daily', params: { rule: 'SST-CH-MID' } },
    }));
    Object.assign(s, { list_total: 0, blocked_total: symbols.length, top: { can_hold: true, setup_key: null, symbol: null, reason: 'market in correction' } });
  };
  const SYMS = ['WAAA', 'BRK.B', 'F', 'ON', 'WEEE'];
  it('each card links its ticker in the header and on its chart', async () => {
    block(SYMS);
    await open(SWING, 'Cards');
    for (const sym of SYMS) {
      const card = screen.getByTestId(`cw-card-minervini-${sym}`);
      expect(card.querySelector('.cw-state')!.textContent).toBe('blocked: market in correction');
      for (const box of ['.cw-card-head', '[data-testid^="sst-rule-chart-SST"]']) {
        expect(tickers(card.querySelector(box)!).map((a) => [a.textContent, a.getAttribute('href')]), `${sym} ${box}`).toEqual([[sym, sepa(sym, SWING)]]);
      }
    }
  });
  it('and so does each row', async () => {
    block(SYMS);
    await open(SWING, 'Rows');
    for (const sym of SYMS) expect(tickers(screen.getByTestId(`cw-row-minervini-${sym}`))[0].getAttribute('href')).toBe(sepa(sym, SWING));
  });
  it('NEGATIVE: a blocked index is printed and never linked; the empty top slot has no link', async () => {
    block(['^VIX']);
    await open(SWING, 'Cards');
    const card = screen.getByTestId('cw-card-minervini-^VIX');
    expect(card.querySelector('.cw-card-head')!.textContent).toContain('^VIX');
    expect(tickers(card)).toEqual([]);
    expect(screen.getByTestId('cw-slot-minervini').querySelector('a, button')).toBeNull();
  });
});
