import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import hand from './__fixtures__/gajjala_board_2026_10_13.json';
import trGolden from './__fixtures__/gajjala_track_record_golden_2026_10_16.json';
import fx from './__fixtures__/stockfessor_board_synthetic_2026_12_13.json';
import { GGC_PATH, GGC_STRETCH_ORDER } from '../lib/gajjalaCardView';
import { GG_STOCKFESSOR_SUB } from '../lib/gajjala';
import { resetGgFold } from '../lib/ggFold';

/* 🎓 2026-12-13 (spec stockfessor rev 5 §3.6 / §3.8, WP-6 sf-fe-tab) — Ajay 2026-12-13: HIS Q1 "Own nightly list", HIS Q9
 * "Everywhere" (the 🎓 tag on every A+ surface).
 *
 * The REAL GajjalaBoard locked to the off-strip stockfessor sub (the 🅰️ lockSub harness, GajjalaBoard.pastAplus test) and
 * the 🚩 board's two 🎓 chips. Fixtures are SYNTHETIC (stockfessor_board_synthetic_2026_12_13.json + in-file clones of the
 * existing goldens — never edited). Pinned: the GET carries sub=stockfessor, no strip; the panel's served title is the ONE
 * landing line and its folds are closed; the cards print the served state_label whatever the state; the tile chip and the
 * 🏁 row chip print the served sf_text + sf_title. NEGATIVES: ?tab=gajjala&sub=stockfessor does NOT show the panel; a null
 * block → the served fault line (gg-empty) and no panel; unread / no_list never show "No runner" even when the served
 * empty_note says it; no chip and no empty span without sf_text; no "bounce"; the board's sort / filter / focus / blink
 * code never reads sf_text (grep). Shadow. UNMEASURED. */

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

const F: any = fx;
const HAND: Record<string, any> = (hand as any).boards;
const TR: Record<string, any> = (trGolden as any).boards;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const TAG = '🎓 Stock Fessor';   // test data — the served SF_TAG_TEXT shape (spec §3.8 Q9); the board types none
const TAG_TITLE = '🎓 ▲ reclaim 10:05 · in 5.13';
const NO_RUNNER = 'No runner';

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
const tsCode = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/[^\n]*$/gm, '').replace(/(^|\s)\/\/[^\n]*/g, '$1');

/** A served 🎓 board: the house bull_flag shape, sub stockfessor, the synthetic cards as tiles, the given block. */
function sfBoard(block: any = clone(F.block), cards: any[] = F.cards, over: Record<string, any> = {}): any {
  const b = clone(HAND.bull_flag);
  b.sub = 'stockfessor';
  b.sub_resolved_from = 'param';
  b.empty_note = null;
  b.tiles = cards.map((c: any, i: number) => {
    const t = clone(HAND.bull_flag.tiles[i % HAND.bull_flag.tiles.length]);
    t.symbol = c.symbol;
    t.href = `/sepa/${c.symbol}?tab=supply`;
    t.tf = '5m';
    t.gajjala = { ...t.gajjala, setup: 'stockfessor', state: c.state, state_label: c.state_label, criteria: c.criteria,
                  missed: [], unjudged: [], plan_text: null, chips: {} };
    return t;
  });
  b.stockfessor = block;
  return { ...b, ...over };
}

function framePayload(sym: string) {
  return {
    state: 'ok', symbol: sym, session: '2026-12-11', is_today: true, in_window: true, as_of_et: '10:30', stale: false,
    text: null, frames: GGC_STRETCH_ORDER.map((tf) => ({ tf, label: tf, tile: { symbol: sym, bars: [] }, axis: null })),
  };
}

let boardFor: (sub: string | null) => any = () => sfBoard();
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
const follows = (a: Element, b: Element) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);

beforeEach(() => {
  fetchMock.mockClear();
  boardFor = () => sfBoard();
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

describe('🎓 the locked board — the GET, the panel, the cards', () => {
  it('the GET carries sub=stockfessor; no sub strip; the URL never gains sub=', async () => {
    await mount();
    expect(boardGets().length).toBeGreaterThan(0);
    for (const u of boardGets()) expect(new URL(u, 'http://x').searchParams.get('sub')).toBe('stockfessor');
    expect(document.querySelector('.gg-subs')).toBeNull();
    expect(new URLSearchParams(LOC.search).has('sub')).toBe(false);
  });

  it('the served title is the ONE visible panel line (on the landing, before the cards); every other panel line is folded', async () => {
    await mount();
    const panel = screen.getByTestId('gg-sf');
    expect(panel.closest('[data-testid="gg-sub-body"]')).toBeNull();
    const title = screen.getByTestId('gg-sf-title');
    expect(title.textContent).toBe(F.block.title);
    expect(isHiddenOrFolded(title)).toBe(false);
    expect(follows(panel, screen.getByTestId('gg-cardgrid'))).toBe(true);
    for (const d of panel.querySelectorAll('details')) expect((d as HTMLDetailsElement).open).toBe(false);
    for (const id of ['gg-sf-day', 'gg-sf-counts', 'gg-sf-rule-text', 'gg-sf-sources', 'gg-sf-honesty', 'gg-sf-track-table',
      'gg-sf-track-summary', 'gg-sf-rows']) {
      expect(isHiddenOrFolded(screen.getByTestId(id)), id).toBe(true);
    }
    expect(screen.queryByTestId('gg-sf-read')).toBeNull();
    expect(screen.queryByTestId('gg-empty')).toBeNull();
  });

  it('the 🏁 table and the quiet list render from the block — NEGATIVE: no "%" in the rendered 🏁 table', async () => {
    const blk = clone(F.block);
    blk.track.rows[0].pct = 55.5;
    blk.track.rows[0].best_pct = '+55.5%';
    boardFor = () => sfBoard(blk);
    await mount();
    const table = screen.getByTestId('gg-sf-track-table');
    expect(table.querySelectorAll('tr')).toHaveLength(F.block.track.rows.length);
    expect(table.textContent).not.toContain('%');
    expect(screen.getByTestId('gg-sf-track-head').textContent).toBe(F.block.track.head_text);
    for (const q of F.block.quiet) expect(screen.getByTestId(`gg-sf-text-${q.symbol}`).textContent).toBe(q.text);
  });

  it('the cards in the served order, each printing its served state_label — a no_push / unknown state included', async () => {
    const cards = [...F.cards, { symbol: 'NEWX', state: 'some_future_state', state_label: '🎓 a newer served label', criteria: [] }];
    boardFor = () => sfBoard(clone(F.block), cards);
    const { container } = await mount();
    expect(allCards(container)).toEqual(cards.map((c: any) => c.symbol));
    for (const c of cards) {
      expect(screen.getByTestId(`gg-tile-${c.symbol}`).querySelector('[data-testid="gg-state"]')!.textContent).toBe(c.state_label);
    }
    expect(screen.getByTestId('gg-tile-NOPU').querySelector('[data-testid="gg-state"]')!.textContent).toBe('🎓 never over 3.10 by 10:30');
  });

  it('NEGATIVE: an older API answering another sub draws no card and no panel', async () => {
    boardFor = () => { const b = clone(HAND.bull_flag); b.sub = 'bull_flag'; return b; };
    const { container } = await mount();
    expect(allCards(container)).toEqual([]);
    expect(screen.queryByTestId('gg-sf')).toBeNull();
  });
});

describe('🎓 read states and faults through the board', () => {
  it('NEGATIVE: block null → no panel; the served fault words print once (gg-empty)', async () => {
    boardFor = () => sfBoard(null, [], { empty_note: F.block.fault_text });
    await mount();
    expect(screen.queryByTestId('gg-sf')).toBeNull();
    expect(screen.getByTestId('gg-empty').textContent).toBe(F.block.fault_text);
  });

  for (const [k, key] of [['unread', 'unread_text'], ['no_list', 'no_list_text'], ['fault', 'fault_text'], ['off', 'off_text']]) {
    it(`read_state ${k} → its served ${key}; NEGATIVE: never "No runner", even when the served empty_note says it`, async () => {
      const blk = clone(F.read_states[k]);
      boardFor = () => sfBoard(blk, [], { empty_note: F.read_states.ok_empty.empty_text });
      const { container } = await mount();
      expect(screen.getByTestId('gg-sf-read').textContent).toBe(blk[key]);
      expect(isHiddenOrFolded(screen.getByTestId('gg-sf-read'))).toBe(false);
      expect(container.textContent).not.toContain(NO_RUNNER);
      expect(screen.queryByTestId('gg-empty')).toBeNull();
    });
  }

  it('ok with 0 runners → the served empty_text, printed ONCE', async () => {
    const blk = clone(F.read_states.ok_empty);
    boardFor = () => sfBoard(blk, [], { empty_note: blk.empty_text });
    const { container } = await mount();
    expect(screen.getByTestId('gg-sf-read').textContent).toBe(blk.empty_text);
    expect(container.textContent!.split(NO_RUNNER).length - 1).toBe(1);
  });
});

describe('🎓 NEGATIVE: the 🚩 tab never shows the panel', () => {
  it('?tab=gajjala&sub=stockfessor → the GET asks the default sub; even a served stockfessor block draws no panel', async () => {
    boardFor = () => sfBoard();
    await mount({ lock: false, url: '/chart-maps?tab=gajjala&sub=stockfessor' });
    for (const u of boardGets()) expect(new URL(u, 'http://x').searchParams.get('sub')).not.toBe('stockfessor');
    expect(screen.queryByTestId('gg-sf')).toBeNull();
    expect(screen.queryByTestId('gg-sf-title')).toBeNull();
    expect(screen.queryByTestId('gg-sub-stockfessor')).toBeNull();
  });
});

describe('🎓 the two board chips (served sf_text / sf_title)', () => {
  it('tile chip: the served text + title, in the chip row right after the trader chip; untagged tiles → nothing', async () => {
    const b = clone(HAND.bull_flag);
    b.tiles[0].sf_text = TAG;
    b.tiles[0].sf_title = TAG_TITLE;
    b.tiles[0].trader_text = 'served trader';
    boardFor = () => b;
    const { container } = await mount({ lock: false });
    const sym = b.tiles[0].symbol;
    const chip = screen.getByTestId(`gg-sf-tile-${sym}`);
    expect(chip.textContent).toBe(TAG);
    expect(chip.getAttribute('title')).toBe(TAG_TITLE);
    expect(within(screen.getByTestId(`gg-chips-${sym}`)).getByTestId(`gg-sf-tile-${sym}`)).toBe(chip);
    expect(follows(screen.getByTestId(`gg-trader-tile-${sym}`), chip)).toBe(true);
    expect(container.querySelectorAll('.gg-sf')).toHaveLength(1);
    for (const t of b.tiles.slice(1)) expect(screen.queryByTestId(`gg-sf-tile-${t.symbol}`)).toBeNull();
  });

  it('NEGATIVE: no chip and no empty span without a served sf_text ("" / whitespace / null / number / title only)', async () => {
    for (const v of ['', '   ', null, 5]) {
      const b = clone(HAND.bull_flag);
      b.tiles[0].sf_text = v;
      b.tiles[0].sf_title = TAG_TITLE;
      boardFor = () => b;
      const { container, unmount } = await mount({ lock: false });
      expect(screen.queryByTestId(`gg-sf-tile-${b.tiles[0].symbol}`)).toBeNull();
      expect(container.querySelectorAll('.gg-sf')).toHaveLength(0);
      expect(container.textContent).not.toContain(TAG_TITLE);
      unmount();
    }
  });

  it('🏁 row chip: the served text + title in the symbol cell; every other row → nothing', async () => {
    const b = clone(TR['5d']);
    const rows = b.track_record.days.flatMap((d: any) => d.rows);
    const row = rows.find((x: any) => x.symbol === 'XLAB');
    row.sf_text = TAG;
    row.sf_title = TAG_TITLE;
    boardFor = () => b;
    const { container } = await mount({ lock: false, url: '/chart-maps?tab=gajjala&sub=track_record&span=5d' });
    const chip = await screen.findByTestId(`gg-sf-tr-${row.key}`);
    expect(chip.textContent).toBe(TAG);
    expect(chip.getAttribute('title')).toBe(TAG_TITLE);
    expect(screen.getByTestId(`gg-tr-row-${row.key}`).contains(chip)).toBe(true);
    expect(chip.closest('td')!.querySelector('a')!.textContent).toBe('XLAB');
    expect(container.querySelectorAll('.gg-sf')).toHaveLength(1);
    for (const r of rows) if (r !== row) expect(screen.queryByTestId(`gg-sf-tr-${r.key}`)).toBeNull();
  });

  it('NEGATIVE: a 🏁 row with an empty sf_text → no chip, no empty span', async () => {
    const b = clone(TR['5d']);
    const row = b.track_record.days.flatMap((d: any) => d.rows).find((x: any) => x.symbol === 'XLAB');
    row.sf_text = '';
    row.sf_title = TAG_TITLE;
    boardFor = () => b;
    const { container } = await mount({ lock: false, url: '/chart-maps?tab=gajjala&sub=track_record&span=5d' });
    await screen.findByTestId(`gg-tr-row-${row.key}`);
    expect(screen.queryByTestId(`gg-sf-tr-${row.key}`)).toBeNull();
    expect(container.querySelectorAll('.gg-sf')).toHaveLength(0);
  });
});

describe('🎓 words + grep', () => {
  it('NEGATIVE: no "bounce" anywhere on the 🎓 page (every read state too)', async () => {
    for (const blk of [clone(F.block), ...Object.values(F.read_states).map((x) => clone(x))]) {
      boardFor = () => sfBoard(blk);
      const { container, unmount } = await mount();
      expect(container.textContent!.toLowerCase()).not.toContain('bounce');
      unmount();
    }
  });

  it('NEGATIVE grep: the board (sort / filter / focus / blink / order code) and lib/gajjala never read sf_text / sf_title — only GgSfChip does', async () => {
    const board = tsCode(await readSource('src/components/GajjalaBoard.tsx'));
    const lib = tsCode(await readSource('src/lib/gajjala.ts'));
    for (const src of [board, lib]) {
      expect(src).not.toMatch(/sf_text|sf_title|sfOf\(/);
    }
    expect(board.match(/<GgSfChip /g)).toHaveLength(2);
    expect(board).toMatch(/<GgSfChip row=\{t\} testid=\{`gg-sf-tile-\$\{t\.symbol\}`\} \/>/);
    expect(board).toMatch(/<GgSfChip row=\{row\} testid=\{`gg-sf-tr-\$\{row\.key\}`\} \/>/);
    const panel = tsCode(await readSource('src/components/GgStockfessor.tsx'));
    expect(panel).not.toMatch(/sf_text|sf_title|\.sort\(|\.reverse\(/);
  });
});
