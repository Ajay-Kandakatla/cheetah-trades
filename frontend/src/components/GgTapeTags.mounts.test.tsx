/* 🏷 GG tape + premarket tags — the mounts on the REAL boards (2026-12-10, spec tapetags §3.7 [C1] + spec tapetap §3.7
 * rev 2, WP fe-tags). Ajay 2026-12-10: "May be add tags".
 *
 * Every layout prints ONE 🅿️ and ZERO ⚖️ per card / tile before a tap: 🚩 classic, 🚩 Watch-layout card (`cw.active`,
 * the default), 👀 non-compact, 👀 compact (head only, never in the drawer), 👀 ⤢ (compact head + open drawer). The
 * batched GET is served the fixture's CODX row for every asked name; the on-tap read GET answers the read fixture's ok
 * body. Mounting fires NO read GET; one ⓘ / ⋯ tap fires ONE, for that symbol; a second card's ⓘ fires its own at once
 * [C6]; the ⤢ view (drawer mounted open) fires none until "Read tape". NEGATIVE: a Watch Tile with no `tags` and no
 * `compact` (the 🚩 card grid's call) holds no tags at all. */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import hand from './__fixtures__/gajjala_board_2026_10_13.json';
import watchFixture from './__fixtures__/gajjala_watch_board_2026_11_15.json';
import tapeFixture from './__fixtures__/gg_tape_tags_2026_12_10.json';
import readFixture from './__fixtures__/gg_tape_read_2026_12_10.json';
import { ggMemStorage } from '../test/ggCardWatchOff';
import { _resetGgTapeTagsCache } from '../hooks/useGgTapeTags';
import { _resetGgTapeReadCache } from '../hooks/useGgTapeRead';
import { GG_TAPE_PATH, GG_TAPE_READ_PATH } from '../lib/ggTapeTags';

vi.mock('./PatternChart', () => ({ PatternChart: (props: any) => <div data-testid={`chart-${props.tile?.symbol ?? 'x'}`} /> }));
vi.mock('./GrowthChip', () => ({ GrowthChip: () => <span /> }));
vi.mock('./ShortInterestChip', () => ({ ShortInterestChip: () => <span /> }));
vi.mock('./ExplosiveChip', () => ({ ExplosiveChip: () => <span /> }));
vi.mock('./EnterableChip', () => ({ EnterableChip: () => <span data-testid="enterable" /> }));
vi.mock('./RulesInfo', () => ({ RulesInfo: () => <span /> }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));

import GajjalaBoard from './GajjalaBoard';
import GajjalaWatchBoard from './GajjalaWatchBoard';
import { Tile } from './GajjalaWatchTile';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const HAND: Record<string, any> = (hand as any).boards;
const WRAW = watchFixture as any;
const TAPE = tapeFixture as any;
const READ = readFixture as any;

function tapeFor(syms: string[]) {
  const p = clone(TAPE);
  p.rows = Object.fromEntries(syms.filter(Boolean).map((s) => [s, clone(TAPE.rows.CODX)]));
  return p;
}
let tapeCalls: string[] = [];
let readCalls: string[] = [];
const readSym = (url: string) => new URL(url, 'http://x').searchParams.get('symbol') || '';
const resetAll = () => { _resetGgTapeTagsCache(); _resetGgTapeReadCache(); };
const res = (body: unknown, ok = true) => ({ ok, status: ok ? 200 : 404, json: async () => clone(body) }) as unknown as Response;
const symsOf = (url: string) => decodeURIComponent(new URL(url, 'http://x').searchParams.get('symbols') || '').split(',').filter(Boolean);

/* ---------------------------------------------------------------- 🚩 board */
function ggBoard(): any {
  const b = clone(HAND.bull_flag);
  b.session = { ...b.session, refresh_sec: 0 };
  return b;
}
function stubGg() {
  tapeCalls = [];
  readCalls = [];
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL) => {
    const url = String(u);
    const path = new URL(url, 'http://x').pathname;
    if (path.endsWith(GG_TAPE_READ_PATH)) { readCalls.push(url); return res({ ...READ.ok, symbol: readSym(url) }); }
    if (path.endsWith(GG_TAPE_PATH)) { tapeCalls.push(url); return res(tapeFor(symsOf(url))); }
    if (path.endsWith('/scan')) return res({ state: 'closed', latest_at: null, text: 'served closed line' });
    if (path.endsWith('/chart-maps/live')) return res({});
    if (path.endsWith('/chart-maps/gajjala/frames')) return res({}, false);
    if (path.includes('/chart-maps/gajjala')) return res(ggBoard());
    return res({});
  }));
}
async function mountGg(watchLayout: boolean) {
  vi.stubGlobal('localStorage', ggMemStorage(watchLayout ? {} : { 'gg-card-watch': '0' }));
  stubGg();
  const r = render(
    <MemoryRouter initialEntries={['/chart-maps?tab=gajjala&sub=bull_flag']}><GajjalaBoard variant="gajjala" /></MemoryRouter>,
  );
  await waitFor(() => expect(r.container.querySelector('.gg-board[data-state="loaded"]')).not.toBeNull());
  await waitFor(() => expect(tapeCalls.length).toBeGreaterThan(0));
  await act(async () => { await new Promise((res2) => setTimeout(res2, 20)); });
  return r;
}
const pmChips = (el: ParentNode) => el.querySelectorAll('[data-gg-tt-key="pm"].gg-tt-chip');
const buyChips = (el: ParentNode) => el.querySelectorAll('[data-gg-tt-key="buyers"].gg-tt-chip');

describe('🏷 🚩 board — ONE 🅿️ + ZERO ⚖️ per card, inside gg-chips-{SYM}', { timeout: 30000 }, () => {
  beforeEach(() => { resetAll(); });
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); resetAll(); });

  for (const on of [true, false]) {
    it(`Watch card layout ${on ? 'ON (default)' : 'OFF (classic)'}`, async () => {
      const r = await mountGg(on);
      const syms: string[] = ggBoard().tiles.map((t: any) => t.symbol);
      expect(syms.length).toBeGreaterThan(0);
      const cards = syms.filter((s) => r.container.querySelector(`[data-testid="gg-tile-${s}"]`));
      expect(cards.length).toBeGreaterThan(0);
      for (const s of cards) {
        const card = r.container.querySelector(`[data-testid="gg-tile-${s}"]`) as HTMLElement;
        expect(card.classList.contains('gg-card--watch'), `${s} cw.active`).toBe(on);
        expect(card.querySelectorAll(`[data-testid="gg-tt-${s}"]`), s).toHaveLength(1);
        expect(pmChips(card), s).toHaveLength(1);
        expect(buyChips(card), s).toHaveLength(0);
        const chipsRow = within(card).getByTestId(`gg-chips-${s}`);
        expect(chipsRow.contains(within(card).getByTestId(`gg-tt-${s}`))).toBe(true);
        /* right after the Enterable chip */
        const tt = within(card).getByTestId(`gg-tt-${s}`);
        const ent = within(chipsRow).getByTestId('enterable');
        expect(ent.compareDocumentPosition(tt) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
      }
      /* the whole board: one per card, and ONE GET for every card of the commit */
      expect(pmChips(r.container)).toHaveLength(cards.length);
      expect(tapeCalls).toHaveLength(1);
      expect(symsOf(tapeCalls[0]).sort()).toEqual([...new Set(cards)].sort());
      /* the tape: nothing read on mount; ⓘ on a card → ONE read GET for THAT symbol; a second card → its own, at once */
      expect(readCalls).toHaveLength(0);
      fireEvent.click(within(r.container.querySelector(`[data-testid="gg-tile-${cards[0]}"]`) as HTMLElement)
        .getByTestId(`gg-tt-${cards[0]}-info`));
      expect(readCalls.map(readSym)).toEqual([cards[0]]);
      await act(async () => { await new Promise((res2) => setTimeout(res2, 20)); });
      const first = r.container.querySelector(`[data-testid="gg-tile-${cards[0]}"]`) as HTMLElement;
      expect(buyChips(first)).toHaveLength(1);
      expect(within(first).getByTestId(`gg-tt-${cards[0]}-asof`).textContent).toBe('as of 10:05 ET');
      const second = [...new Set(cards)].find((s) => s !== cards[0]);
      if (second) {
        const card2 = r.container.querySelector(`[data-testid="gg-tile-${second}"]`) as HTMLElement;
        expect(buyChips(card2)).toHaveLength(0);
        fireEvent.click(within(card2).getByTestId(`gg-tt-${second}-info`));
        expect(readCalls.map(readSym)).toEqual([cards[0], second]);
      }
    });
  }
});

/* ---------------------------------------------------------------- 👀 Watch board */
const AUTO = { tag: '🤖', text: 'served-auto', why: 'potential', added_text: 'served-added-words' };
const ORG = (group: string, sym: string) => ({
  group, when: { bucket: 'intraday', text: `served-when-${sym}`, title: `served-when-title-${sym}` },
  setup: null, ran: null, past_winner: null,
});
function rowOf(sym: string, o: Record<string, unknown> = {}): any {
  const base = clone(WRAW.rows[2]);
  base.symbol = sym;
  if (typeof base.text === 'string') base.text = base.text.split('XYZQ').join(sym);
  return { ...base, auto: null, aplus: null, added_at: null, ...o };
}
function watchBoard(org: boolean): any {
  const b = clone(WRAW);
  const rows = org
    ? [rowOf('H1', { org: ORG('yours', 'H1') }), rowOf('AU1', { auto: AUTO, org: ORG('auto', 'AU1') })]
    : [rowOf('H1'), rowOf('H2')];
  b.rows = rows;
  b.symbols = rows.filter((r: any) => !r.auto).map((r: any) => r.symbol);
  b.refresh_sec = 0;
  b.next_window_sec = null;
  delete b.pending_poll_sec;
  delete b.pending_wait_max_sec;
  if (org) {
    b.auto = { state: 'ok', n: 1, symbols: ['AU1'], title: 'served-auto-head', hint: 'served-auto-hint', removed: [] };
    b.sections = [
      { key: 'yours', title: 't', text: 'served-head-yours · 1', hint: 'h', n: 1, symbols: ['H1'] },
      { key: 'auto', title: 't', text: 'served-head-auto · 1', hint: 'h', n: 1, symbols: ['AU1'] },
    ];
  }
  return b;
}
function stubWatch(org: boolean) {
  tapeCalls = [];
  readCalls = [];
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL, init?: RequestInit) => {
    const url = String(u);
    const method = (init?.method || 'GET').toUpperCase();
    const path = new URL(url, 'http://x').pathname;
    if (path.endsWith(GG_TAPE_READ_PATH)) { readCalls.push(url); return res({ ...READ.ok, symbol: readSym(url) }); }
    if (path.endsWith(GG_TAPE_PATH)) { tapeCalls.push(url); return res(tapeFor(symsOf(url))); }
    if (method === 'GET' && path.endsWith('/chart-maps/gajjala-watch')) {
      const b = watchBoard(org);
      const q = symsOf(url);
      return res(q.length ? { ...b, rows: b.rows.filter((r: any) => q.includes(r.symbol)) } : b);
    }
    return res({}, false);
  }));
}
const flush = () => act(async () => { await vi.advanceTimersByTimeAsync(0); });
async function mountWatch(org: boolean) {
  vi.stubGlobal('matchMedia', (q: string) => ({ matches: false, media: q, addEventListener: () => {}, removeEventListener: () => {} }));
  vi.stubGlobal('EventSource', function EventSource() {} as unknown as typeof EventSource);
  stubWatch(org);
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala_watch']}><GajjalaWatchBoard /></MemoryRouter>);
  for (let i = 0; i < 5; i += 1) await flush();
  await act(async () => { await vi.advanceTimersByTimeAsync(50); });
  for (let i = 0; i < 5; i += 1) await flush();
  return r;
}
const wtile = (c: ParentNode, s: string) => c.querySelector(`[data-testid="ggw-tile-${s}"]`) as HTMLElement;

describe('🏷 👀 Watch board', { timeout: 30000 }, () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(Date.UTC(2026, 11, 10, 15, 7, 0));
    vi.stubGlobal('localStorage', ggMemStorage());
    resetAll();
  });
  afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); resetAll(); document.body.style.overflow = ''; });

  it('non-compact: ONE card-form tag per tile (🅿️ once, ⚖️ none), no read GET; ⓘ → ONE', async () => {
    const r = await mountWatch(false);
    for (const s of ['H1', 'H2']) {
      const t = wtile(r.container, s);
      expect(t, s).toBeTruthy();
      expect(t.classList.contains('ggw-tile--compact')).toBe(false);
      expect(t.querySelectorAll(`[data-testid="ggw-tt-${s}"]`)).toHaveLength(1);
      expect(t.querySelector(`[data-testid="ggw-tt-${s}"]`)!.classList.contains('gg-tt--card')).toBe(true);
      expect(pmChips(t)).toHaveLength(1);
      expect(buyChips(t)).toHaveLength(0);
    }
    expect(tapeCalls.length).toBeGreaterThan(0);
    expect(readCalls).toHaveLength(0);
    fireEvent.click(within(wtile(r.container, 'H2')).getByTestId('ggw-tt-H2-info'));
    expect(readCalls.map(readSym)).toEqual(['H2']);
    for (let i = 0; i < 5; i += 1) await flush();
    expect(buyChips(wtile(r.container, 'H2'))).toHaveLength(1);
    expect(buyChips(wtile(r.container, 'H1'))).toHaveLength(0);
  });

  it('compact: ONE 🅿️ in the head, none in the drawer; the drawer holds the fold row; closed → no read GET; ⋯ → ONE', async () => {
    const r = await mountWatch(true);
    for (const s of ['H1', 'AU1']) {
      const t = wtile(r.container, s);
      expect(t, s).toBeTruthy();
      expect(t.classList.contains('ggw-tile--compact')).toBe(true);
      const head = t.querySelector('.ggw-tile-head') as HTMLElement;
      expect(pmChips(head)).toHaveLength(1);
      expect(buyChips(head)).toHaveLength(0);
      expect(pmChips(t)).toHaveLength(1);
      expect(buyChips(t)).toHaveLength(0);
      const drawer = within(t).getByTestId(`ggw-drawer-${s}`);
      expect(drawer.hidden).toBe(true);
      expect(pmChips(drawer)).toHaveLength(0);
      expect(within(drawer).getByTestId(`ggw-tt-drawer-${s}`).classList.contains('ggw-drawer-row')).toBe(true);
      expect(drawer.querySelectorAll('[data-gg-tt-key="dark"].gg-tt-chip')).toHaveLength(0);
      /* never the non-compact card form on a compact tile */
      expect(t.querySelector('.gg-tt--card')).toBeNull();
    }
    expect(readCalls).toHaveLength(0);
    fireEvent.click(within(wtile(r.container, 'H1')).getByTestId('ggw-drawer-btn-H1'));
    for (let i = 0; i < 5; i += 1) await flush();
    expect(readCalls.map(readSym)).toEqual(['H1']);
    const d1 = within(wtile(r.container, 'H1')).getByTestId('ggw-drawer-H1');
    expect(d1.hidden).toBe(false);
    expect(d1.querySelectorAll('[data-gg-tt-key="dark"].gg-tt-chip')).toHaveLength(1);
    expect(pmChips(d1)).toHaveLength(0);
    expect(pmChips(wtile(r.container, 'H1'))).toHaveLength(1);
    /* closing asks nothing */
    fireEvent.click(within(wtile(r.container, 'H1')).getByTestId('ggw-drawer-btn-H1'));
    for (let i = 0; i < 3; i += 1) await flush();
    expect(readCalls).toHaveLength(1);
  });

  it('⤢ view (compact + drawerOpen): ONE 🅿️, ZERO ⚖️, NO read GET on open; the "Read tape" button; one tap → ONE GET', async () => {
    const r = await mountWatch(true);
    fireEvent.click(within(wtile(r.container, 'H1')).getByTestId('ggw-stretch-btn-H1'));
    for (let i = 0; i < 3; i += 1) await flush();
    const st = screen.getByTestId('ggw-stretch-tile-H1');
    expect(pmChips(st)).toHaveLength(1);
    expect(buyChips(st)).toHaveLength(0);
    const drawer = st.querySelector('.ggw-drawer') as HTMLElement;
    expect(drawer.hidden).toBe(false);
    expect(drawer.querySelector('[data-testid="ggw-tt-drawer-H1"]')).toBeTruthy();
    expect(readCalls).toHaveLength(0);
    const btn = within(drawer).getByTestId('ggw-tt-drawer-H1-tape-read');
    fireEvent.click(btn);
    expect(readCalls.map(readSym)).toEqual(['H1']);
    for (let i = 0; i < 5; i += 1) await flush();
    expect(buyChips(st)).toHaveLength(1);
    expect(pmChips(st)).toHaveLength(1);
  });
});

/* ---------------------------------------------------------------- the 🚩 card grid's Tile call */
describe('🏷 NEGATIVE — a Watch Tile with no `tags` and no `compact` holds no tags', () => {
  beforeEach(() => { resetAll(); });
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); resetAll(); });

  it('the 🚩 grid call (stack, no tags, no compact) → no gg-tt node and no tape GET', async () => {
    stubWatch(false);
    vi.stubGlobal('matchMedia', (q: string) => ({ matches: false, media: q, addEventListener: () => {}, removeEventListener: () => {} }));
    const row = rowOf('NOTAG');
    const r = render(
      <MemoryRouter>
        <Tile row={row} phone={false} fit={false} removeLabel="remove" busy={false} focused={false}
              onRemove={() => {}} offPage={false} stack />
      </MemoryRouter>,
    );
    await act(async () => { await new Promise((res2) => setTimeout(res2, 20)); });
    expect(r.container.querySelector('[data-testid="ggw-tile-NOTAG"]')).toBeTruthy();
    expect(r.container.querySelector('.gg-tt')).toBeNull();
    expect(tapeCalls).toHaveLength(0);
    expect(readCalls).toHaveLength(0);
  });
});
