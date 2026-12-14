import { act, cleanup, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import hand from './__fixtures__/gajjala_board_2026_10_13.json';
import golden from './__fixtures__/stockfessor_board_2026_12_13.json';
import { GGC_PATH, GGC_STRETCH_ORDER } from '../lib/gajjalaCardView';
import { GG_STOCKFESSOR_SUB } from '../lib/gajjala';
import { resetGgFold } from '../lib/ggFold';

/* 🎓 2026-12-13 (spec stockfessor rev 5 §4 shared) — the REAL served 🎓 payload through the REAL GajjalaBoard.
 *
 * __fixtures__/stockfessor_board_2026_12_13.json is a BYTE copy of backend tests/fixtures/stockfessor/stockfessor_board_golden.json
 * (WP-5: the served block + its tiles, built by stockfessor.board.block from SYNTHETIC day docs — the day docs are synthetic,
 * every word and tile is the real server code's output; pinned byte-equal below). Each state is placed on the board exactly as
 * gajjala/tab.build's stockfessor branch serves it: out["stockfessor"] = block, out["tiles"] = its tiles, out["empty_note"] =
 * block.empty_text. The rest of the board is the house hand fixture (bull_flag), sub "stockfessor".
 * Pinned: the served title is the one landing line; the cards in the served order, each printing its served state_label; the
 * quiet list and the 🏁 head as served; every read state prints its served words. NEGATIVES: no "No runner" on unread /
 * no_list / fault / off; no "%" in the 🏁 table; no "bounce", no BUY, never his 92 as a number (spec §7D); the 🎓 board's own cards carry
 * no 🎓 chip (the tag is never applied on its own sub). Shadow. UNMEASURED. */

vi.mock('../lib/eventBus', () => ({ subscribe: () => () => undefined }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
vi.mock('../lib/ggwFrames', async (orig) => (await import('../test/ggcFramesLegacy')).ggcFramesLegacy(orig));
vi.mock('./PatternChart', async (importOriginal) => {
  const m: any = await importOriginal();
  return {
    ...m,
    PatternChart: (props: any) => (props.chartOnly
      ? <div data-testid="frame-chart" data-bars={props.tile.bars.length} />
      : <div data-testid={`chart-${props.tile.symbol}`} />),
  };
});
vi.mock('./GgTimeWindow', () => ({ GgTimeWindow: () => null }));
vi.mock('./GrowthChip', () => ({ GrowthChip: () => <span /> }));
vi.mock('./ShortInterestChip', () => ({ ShortInterestChip: () => <span /> }));
vi.mock('./ExplosiveChip', () => ({ ExplosiveChip: () => <span /> }));
vi.mock('./EnterableChip', () => ({ EnterableChip: () => <span /> }));
vi.mock('./RulesInfo', () => ({ RulesInfo: () => <span /> }));
vi.mock('./GgTapeTags', () => ({ GgTapeTags: ({ testid }: any) => <span data-testid={testid} /> }));
vi.mock('./GgWatchButton', () => ({
  GgWatchButton: ({ symbol }: any) => <button type="button" data-testid={`ggw-card-btn-${symbol}`}>w</button>,
}));
vi.mock('../hooks/useBounceRoom', () => ({
  useBounceRoom: () => ({ map: new Map(), payload: null, loading: false, error: null, pending: 0 }),
}));

import GajjalaBoard from './GajjalaBoard';

const G: Record<string, { block: any; tiles: any[] }> = golden as any;
const HAND: Record<string, any> = (hand as any).boards;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const NO_RUNNER = 'No runner';

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

/** The board the server sends for one golden state (gajjala/tab.build's stockfessor branch). */
function served(state: string): any {
  const g = clone(G[state]);
  const b = clone(HAND.bull_flag);
  b.sub = 'stockfessor';
  b.sub_resolved_from = 'param';
  b.stockfessor = g.block;
  b.tiles = g.tiles;
  b.empty_note = g.block ? g.block.empty_text : null;
  return b;
}

function framePayload(sym: string) {
  return {
    state: 'ok', symbol: sym, session: '2026-12-11', is_today: true, in_window: true, as_of_et: '10:30', stale: false,
    text: null, frames: GGC_STRETCH_ORDER.map((tf) => ({ tf, label: tf, tile: { symbol: sym, bars: [] }, axis: null })),
  };
}

let boardFor: (sub: string | null) => any = () => served('ok');
const fetchMock = vi.fn(async (url: string, _init?: RequestInit) => {
  const u = new URL(String(url), 'http://x');
  if (u.pathname.startsWith(GGC_PATH + '/')) {
    return { ok: true, status: 200, json: async () => framePayload(decodeURIComponent(u.pathname.slice(GGC_PATH.length + 1))) };
  }
  if (u.pathname.endsWith('/scan')) return { ok: true, status: 200, json: async () => ({ state: 'closed', latest_at: null, text: 'served closed line' }) };
  if (u.pathname.includes('/chart-maps/gajjala/broker-flags')) return { ok: true, status: 200, json: async () => ({}) };
  if (/\/chart-maps\/gajjala(-1m|-audited)?$/.test(u.pathname)) {
    return { ok: true, status: 200, json: async () => clone(boardFor(u.searchParams.get('sub'))) };
  }
  return { ok: true, status: 200, json: async () => ({}) };
});
const boardGets = () => fetchMock.mock.calls.map(([u]) => String(u)).filter((u) => /\/chart-maps\/gajjala\?/.test(u));

function mem() {
  const m = new Map<string, string>();
  return {
    m, getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(),
  };
}

const LOC = { search: '' };
function Probe() { LOC.search = useLocation().search; return null; }

async function mount(opts: { lock?: boolean; url?: string } = {}) {
  const lock = opts.lock ?? true;
  const r = render(
    <MemoryRouter initialEntries={[opts.url ?? (lock ? '/chart-maps?tab=stockfessor' : '/chart-maps?tab=gajjala&sub=bull_flag')]}>
      {lock ? <GajjalaBoard key="stockfessor" variant="gajjala" lockSub={GG_STOCKFESSOR_SUB} /> : <GajjalaBoard />}
      <Probe />
    </MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.gg-board')?.getAttribute('data-state')).toBe('loaded'));
  await act(async () => { await new Promise((res) => setTimeout(res, 10)); });
  return r;
}
const allCards = (c: ParentNode) => [...c.querySelectorAll('[data-testid^="gg-tile-"]')]
  .filter((e) => /^gg-tile-[A-Z.]+$/.test(e.getAttribute('data-testid') || ''))
  .map((e) => e.getAttribute('data-testid')!.slice('gg-tile-'.length));
const isHiddenOrFolded = (el: Element) => {
  for (let p: Element | null = el; p; p = p.parentElement) {
    if ((p as HTMLElement).hidden) return true;
    if (p.tagName === 'DETAILS' && !(p as HTMLDetailsElement).open && p !== el) return true;
  }
  return false;
};

beforeEach(() => {
  fetchMock.mockClear();
  boardFor = () => served('ok');
  LOC.search = '';
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('EventSource', class {});
  vi.stubGlobal('localStorage', mem());
  resetGgFold();
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  resetGgFold();
});

describe('🎓 golden — the fixture IS the backend golden', () => {
  it('byte-equal to backend tests/fixtures/stockfessor/stockfessor_board_golden.json; six states', async () => {
    const fe = await readSource('src/components/__fixtures__/stockfessor_board_2026_12_13.json');
    const be = await readSource('../backend/tests/fixtures/stockfessor/stockfessor_board_golden.json');
    expect(fe).toBe(be);
    expect(Object.keys(G).sort()).toEqual(['fault', 'no_list', 'off', 'ok', 'ok_empty', 'unread']);
    expect(G.ok.tiles.length).toBeGreaterThan(0);
  });
});

describe('🎓 golden ok — the served board through the real board', () => {
  it('the GET carries sub=stockfessor; the served title is the one visible panel line; the folds are closed', async () => {
    await mount();
    for (const u of boardGets()) expect(new URL(u, 'http://x').searchParams.get('sub')).toBe('stockfessor');
    const title = screen.getByTestId('gg-sf-title');
    expect(title.textContent).toBe(G.ok.block.title);
    expect(isHiddenOrFolded(title)).toBe(false);
    for (const d of screen.getByTestId('gg-sf').querySelectorAll('details')) expect((d as HTMLDetailsElement).open).toBe(false);
    for (const id of ['gg-sf-day', 'gg-sf-counts', 'gg-sf-rule-text', 'gg-sf-sources', 'gg-sf-honesty']) {
      expect(isHiddenOrFolded(screen.getByTestId(id)), id).toBe(true);
    }
    expect(screen.getByTestId('gg-sf-honesty').textContent).toBe(G.ok.block.honesty_text);
    expect(screen.queryByTestId('gg-sf-read')).toBeNull();
    expect(screen.queryByTestId('gg-empty')).toBeNull();
  });

  it('the cards in the served order, each printing its served state_label; every tile is 5-minute', async () => {
    const { container } = await mount();
    expect(allCards(container)).toEqual(G.ok.tiles.map((t) => t.symbol));
    for (const t of G.ok.tiles) {
      expect(t.tf).toBe('5m');
      expect(screen.getByTestId(`gg-tile-${t.symbol}`).querySelector('[data-testid="gg-state"]')!.textContent)
        .toBe(t.gajjala.state_label);
    }
  });

  it('the quiet list and the 🏁 head as served — NEGATIVE: no "%" in the 🏁 table', async () => {
    await mount();
    for (const q of G.ok.block.quiet) expect(screen.getByTestId(`gg-sf-text-${q.symbol}`).textContent).toBe(q.text);
    expect(screen.getByTestId('gg-sf-quiet-summary').textContent).toBe(G.ok.block.quiet_summary);
    expect(screen.getByTestId('gg-sf-track-head').textContent).toBe(G.ok.block.track.head_text);
    const table = screen.getByTestId('gg-sf-track-table');
    expect(table.querySelectorAll('tr')).toHaveLength(G.ok.block.track.rows.length);
    expect(table.textContent).not.toContain('%');
  });

  it('NEGATIVE: the 🎓 board\'s own cards carry no 🎓 chip (never tagged on its own sub)', async () => {
    await mount();
    for (const t of G.ok.tiles) expect(screen.queryByTestId(`gg-sf-tile-${t.symbol}`)).toBeNull();
  });
});

describe('🎓 golden read states', () => {
  for (const [k, key] of [['unread', 'unread_text'], ['no_list', 'no_list_text'], ['fault', 'fault_text'], ['off', 'off_text']]) {
    it(`${k} → its served ${key}, visible; NEGATIVE: never "No runner", no card, no gg-empty`, async () => {
      boardFor = () => served(k);
      const { container } = await mount();
      expect(screen.getByTestId('gg-sf-read').textContent).toBe(G[k].block[key]);
      expect(isHiddenOrFolded(screen.getByTestId('gg-sf-read'))).toBe(false);
      expect(container.textContent).not.toContain(NO_RUNNER);
      expect(allCards(container)).toEqual([]);
      expect(screen.queryByTestId('gg-empty')).toBeNull();
    });
  }

  it('ok with 0 runners → the served empty_text, printed ONCE', async () => {
    boardFor = () => served('ok_empty');
    const { container } = await mount();
    expect(screen.getByTestId('gg-sf-read').textContent).toBe(G.ok_empty.block.empty_text);
    expect(container.textContent!.split(NO_RUNNER).length - 1).toBe(1);
  });
});

describe('🎓 golden NEGATIVES — every state', () => {
  for (const k of ['ok', 'ok_empty', 'unread', 'no_list', 'fault', 'off']) {
    it(`${k}: no "bounce", no BUY, never his 92 as a number on the rendered board`, async () => {
      boardFor = () => served(k);
      const { container } = await mount();
      const txt = container.textContent || '';
      expect(txt.toLowerCase()).not.toContain('bounce');
      expect(txt).not.toMatch(/\bBUY\b|\b92\b/);
    });
  }
});
