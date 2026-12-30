/* 👀 Watch List: one order book for the page, owned by a box (2026-12-29, watch_mine spec rev 2 §3.4 [C8], §4 fe-rich). The REAL
 * useDepthBook, slot button and panel over a hand-written EventSource. Prices are invented. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import type { ReactNode } from 'react';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const S = vi.hoisted(() => ({ on: true, draws: 0, heat: undefined as Any }));   // eslint-disable-line @typescript-eslint/no-explicit-any
vi.mock('./PatternChart', () => ({ PATTERN_CHART_VIEW_W: 620, PatternChart: ({ depthHeat }: Any) => { S.draws += 1; S.heat = depthHeat; return <div data-testid="pc" />; } }));   // eslint-disable-line @typescript-eslint/no-explicit-any
vi.mock('../hooks/useInView', () => ({ CARD_CHART_PRELOAD_MARGIN: '400px 0px', useInView: () => true }));
vi.mock('../lib/cwRich', async (orig) => ({ ...(await orig<object>()), get CW_BOOK_ON() { return S.on; } }));
import { CommonWatchRich, CwRichProvider, type CwRichProps } from './CommonWatchRich';
import { DEPTH_HEAT_LS } from '../lib/depthBook';
import { resetCwWatchTiles } from '../lib/cwWatchTiles';
import { resetGgwList } from '../lib/ggWatchList';

class FakeES {
  static all: FakeES[] = [];
  readyState = 1; closed = false; onerror: unknown = null;
  private ls: Record<string, (e: Any) => void> = {};
  constructor(public url: string) { FakeES.all.push(this); }
  addEventListener(type: string, fn: (e: Any) => void) { this.ls[type] = fn; }
  close() { this.closed = true; }
  fire(type: string, data: unknown) { this.ls[type]?.({ data: JSON.stringify(data) }); }
}
const book = (sym: string, over: Any = {}) => ({
  symbol: sym, state: 'ok', text: null, banner: null, seq: 1, as_of_et: '10:00:00 ET', bids: [{ price: 10, size: 300, cum: 300, venues: [] }],
  asks: [{ price: 10.01, size: 200, cum: 200, venues: [] }], best_bid: 10, best_ask: 10.01, mid: 10.005, spread: 0.01, spread_pct: 0.1,
  crossed: false, agg: null, col_seq: 0, venues_seen: [], venues_note: null, sanity_note: null, ib_text: null, honesty: null, coverage: null, ...over,
});
const bars = Array.from({ length: 3 }, (_, i) => ({ t: `2026-12-29 10:0${i}`, o: 10, h: 11, l: 9, c: 10 + i, v: 5 }));
const AXIS = { slots: 10, x: [0, 1, 2], shade: [], ticks: [], start_epoch: 1000, frame_min: 5, from_et: '04:00' };
const rowOf = (symbol: string, more: Any = {}) => ({
  symbol, state: 'ok', from_session: null, as_of_et: '10:05 ET', stale: false, frames: [{ tf: '5m', label: '5m', axis: AXIS, tile: { symbol, bars } }], ...more,
});

let sub: (sym: string) => Any; let row: Any; let store: Record<string, string>;
let calls: { url: string; init?: RequestInit }[];
const settle = () => act(async () => { for (let i = 0; i < 3; i += 1) await new Promise((r) => setTimeout(r, 2)); });
const depth = () => calls.filter((c) => c.url.includes('/orderflow/depth'));
const posts = () => depth().filter((c) => c.url.endsWith('/subscribe')).map((c) => [/depth\/([^/]+)\//.exec(c.url)![1], JSON.parse(String(c.init?.body)).ref_price]);
const OWN = <p data-testid="own">the strategy chart</p>;
const box = (source: string, symbol: string, p: Partial<CwRichProps> = {}) => <CommonWatchRich source={source} symbol={symbol} stamp="a" {...p} />;
const luk = (symbol = 'AAAA') => box('luk', symbol, { own: OWN });
const wrap = (x: ReactNode) => <CwRichProvider>{x}</CwRichProvider>;
const at = (source: string, symbol = 'AAAA') => screen.getByTestId(`cw-rich-${source}-${symbol}`);
const tap = async (source: string, symbol = 'AAAA') => { fireEvent.click(at(source, symbol).querySelector('.depth-btn')!); await settle(); };
const panels = () => [...document.querySelectorAll('.depth-panel')].map((p) => [p.closest('.cw-rich')!.getAttribute('data-testid'), p.getAttribute('data-testid')]);

beforeEach(() => {
  S.on = true; S.draws = 0; S.heat = undefined;
  FakeES.all = []; calls = []; store = {}; row = {};
  sub = (sym) => ({ ok: true, symbol: sym, evicted: null, notice: null, book: book(sym) });
  vi.stubGlobal('localStorage', {
    getItem: (k: string) => store[k] ?? null, setItem: (k: string, v: string) => { store[k] = String(v); }, removeItem: (k: string) => { delete store[k]; },
  });
  resetGgwList(); resetCwWatchTiles();
  vi.stubGlobal('EventSource', FakeES);
  vi.stubGlobal('fetch', vi.fn(async (u: string, init?: RequestInit) => {
    const url = decodeURIComponent(String(u));
    calls.push({ url, init });
    const sym = /depth\/([^/]+)\//.exec(url)?.[1] ?? '';
    const reply = url.endsWith('/subscribe') ? sub(sym)
      : url.includes('/history') ? { step_s: 15, cols: [{ t: 1000, dt: 15, bp: [10], bs: [3], ap: [10.01], as: [2] }] }
        : url.includes('gajjala-watch?symbols=') ? { state: 'ok', rows: ['AAAA', 'BBBB'].map((s) => rowOf(s, row)) }
          : { state: 'empty', reason: 'no bars', payload: null };
    return typeof reply === 'number' ? { ok: false, status: reply, json: async () => ({}) } : { ok: true, status: 200, json: async () => reply };
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('📖 on the box', () => {
  it('closed → no depth request; open → one subscribe with the last close, one stream, the ladder under the box', async () => {
    render(wrap(box('mine', 'AAAA')));
    await settle();
    expect(depth()).toEqual([]);
    expect(FakeES.all).toHaveLength(0);
    await tap('mine');
    expect(posts()).toEqual([['AAAA', 12]]);
    expect(FakeES.all).toHaveLength(1);
    expect(panels()).toEqual([['cw-rich-mine-AAAA', 'depth-panel-AAAA']]);
    await tap('mine');
    expect(panels()).toEqual([]);
    expect(FakeES.all[0].closed).toBe(true);
  });
  it('it opens on the strategy view and on a box with no bars, with no price it was not given', async () => {
    render(wrap(<>{luk()}{box('gajjala', 'CCCC')}</>));
    await settle();
    expect(at('luk').dataset.view).toBe('own');
    await tap('luk');
    await tap('gajjala', 'CCCC');
    expect(posts()).toEqual([['AAAA', null], ['CCCC', null]]);
    expect(screen.getByTestId('own')).toBeTruthy();
  });
  it.each<[string, Any]>([['stale', { stale: true }], ['another session', { from_session: 'from 12-28' }], ['a stale frame', { frames: [{ ...rowOf('AAAA').frames[0], stale: true }] }]])(
    'NEGATIVE: %s bars give the book no last price', async (_n, more) => {
      row = more;
      render(wrap(box('mine', 'AAAA')));
      await settle();
      expect(screen.getByTestId('pc')).toBeTruthy();
      await tap('mine');
      expect(posts()).toEqual([['AAAA', null]]);
    });
  it('"not connected" is printed as served', async () => {
    sub = (sym) => ({ ok: true, symbol: sym, evicted: null, notice: null, book: book(sym, { state: 'not_connected', text: 'not connected, as served', bids: [], asks: [] }) });
    render(wrap(luk()));
    await tap('luk');
    expect(screen.getByTestId('depth-text').textContent).toBe('not connected, as served');
  });
});

describe('one book for the page', () => {
  it('box A then box B: A closes, one subscribe each', async () => {
    render(wrap(<>{luk('AAAA')}{luk('BBBB')}</>));
    await tap('luk', 'AAAA');
    await tap('luk', 'BBBB');
    expect(panels()).toEqual([['cw-rich-luk-BBBB', 'depth-panel-BBBB']]);
    expect(posts().map(([s]) => s)).toEqual(['AAAA', 'BBBB']);
    expect(FakeES.all.map((e) => e.closed)).toEqual([true, false]);
  });
  it('the same name in two boxes is one panel, in the box he tapped', async () => {
    render(wrap(<>{box('mine', 'AAAA')}{luk('AAAA')}</>));
    await settle();
    await tap('luk');
    expect(panels()).toEqual([['cw-rich-luk-AAAA', 'depth-panel-AAAA']]);
    await tap('mine');
    expect(panels()).toEqual([['cw-rich-mine-AAAA', 'depth-panel-AAAA']]);
    fireEvent.click(screen.getByTestId('depth-close-AAAA'));
    expect(panels()).toEqual([]);
  });
  it('a tick redraws the ladder and no chart', async () => {
    render(wrap(<>{box('mine', 'AAAA')}{box('mine', 'BBBB')}</>));
    await settle();
    await tap('mine');
    const before = S.draws;
    for (const px of [10.5, 10.6, 10.7]) {
      act(() => { FakeES.all[0].fire('book', book('AAAA', { as_of_et: `at ${px}` })); });
      expect(screen.getByTestId('depth-asof').textContent).toBe(`at ${px}`);
    }
    expect(S.draws).toBe(before);
  });
  it('the owning box leaves → the stream closes; another box leaving changes nothing', async () => {
    const r = render(wrap(<>{luk('AAAA')}{luk('BBBB')}</>));
    await tap('luk', 'AAAA');
    r.rerender(wrap(<>{luk('AAAA')}{null}</>));
    await settle();
    expect(FakeES.all[0].closed).toBe(false);
    expect(panels()).toHaveLength(1);
    r.rerender(wrap(<>{null}{null}</>));
    await settle();
    expect(FakeES.all[0].closed).toBe(true);
  });
  it('NEGATIVE: the server says no → no 📖 on any box for the rest of the visit', async () => {
    sub = () => 404;
    const r = render(wrap(<>{luk('AAAA')}{luk('BBBB')}</>));
    await tap('luk', 'AAAA');
    expect(document.querySelectorAll('.depth-btn, .depth-panel')).toHaveLength(0);
    r.rerender(wrap(<>{luk('AAAA')}{luk('CCCC')}</>));
    await settle();
    expect(document.querySelectorAll('.depth-btn')).toHaveLength(0);
    expect(depth()).toHaveLength(1);
  });
  it('NEGATIVE: switched off, or no provider → no button, no request', async () => {
    S.on = false;
    const r = render(wrap(box('mine', 'AAAA')));
    await settle();
    expect(document.querySelector('.depth-btn')).toBeNull();
    expect(screen.getByTestId('pc')).toBeTruthy();
    r.unmount();
    S.on = true;
    render(box('mine', 'AAAA'));
    await settle();
    expect(document.querySelector('.depth-btn')).toBeNull();
    expect(depth()).toEqual([]);
  });
});

describe('heat', () => {
  it('is drawn on the open box alone, and the choice is kept under the ⤢ view\'s own key', async () => {
    render(wrap(box('mine', 'AAAA')));
    await settle();
    expect(S.heat).toBeUndefined();
    await tap('mine');
    expect(S.heat).toMatchObject({ startEpoch: 1000, slotSec: 300 });
    fireEvent.click(screen.getByTestId('depth-heat'));
    expect(store[DEPTH_HEAT_LS]).toBe('0');
    expect(S.heat).toBeUndefined();
    fireEvent.click(screen.getByTestId('depth-heat'));
    expect(store[DEPTH_HEAT_LS]).toBe('1');
    expect(S.heat).toBeTruthy();
  });
  it('NEGATIVE: a stored "off" stays off', async () => {
    store[DEPTH_HEAT_LS] = '0';
    render(wrap(box('mine', 'AAAA')));
    await settle();
    await tap('mine');
    expect(S.heat).toBeUndefined();
    expect((screen.getByTestId('depth-heat') as HTMLInputElement).checked).toBe(false);
  });
});
