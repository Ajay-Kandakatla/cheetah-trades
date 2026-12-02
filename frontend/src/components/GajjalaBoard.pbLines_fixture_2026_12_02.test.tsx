/* 📍 🚩 Pullback lines on the Gajjala cards — the REAL tab.build JSON through the REAL GajjalaBoard (spec pblines rev 5
 * §4.7, WP be-probe, 2026-12-02). Ajay 2026-12-02: "Can you add a new logic to add good potential entry lines on these
 * watch lists.. Like after pull backs like now line vs Better entries based on the AMD or ICT type of logic please" →
 * his pick "Watch, ⤢ and 🚩 cards".
 *
 * The fixture is written by backend/tests/test_watch_pb_lines_probe_2026_12_02.py (cards_fixture): ONE real run_pass,
 * the real tab.build of the bull_flag sub and the real card_frames.build of each carded name — no block hand-typed.
 * The REAL board, the REAL Watch tile and the REAL PatternChart; only the network and four chips are stubbed; the card
 * GETs answer the fixture's own `frames`. Defaults: the Watch layout ON, 📺 ON, 📍 ON (no stored choice).
 * NEGATIVE: the card without a block draws none; BUY / STOP draw on both; unticking ▾ 📍 removes only the teal lines;
 * the Watch layout OFF (the small cards) draws NO alt_entry line on any card [C4] while BUY / STOP still draw. 🔴 Outside
 * Gajjala's playbook; display only; UNMEASURED. No word is typed here: every expected string is read from the fixture. */
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import fixture from './__fixtures__/gajjala_cards_pb_lines_2026_12_02.json';
import { GGC_PATH } from '../lib/gajjalaCardView';
import { GGW_PB_KEY, GGW_PB_SRC, GGW_PB_TONE } from '../lib/ggwPbLines';

vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
vi.mock('./GrowthChip', () => ({ GrowthChip: () => <span /> }));
vi.mock('./ShortInterestChip', () => ({ ShortInterestChip: () => <span /> }));
vi.mock('./ExplosiveChip', () => ({ ExplosiveChip: () => <span /> }));
vi.mock('./EnterableChip', () => ({ EnterableChip: () => <span /> }));
vi.mock('./RulesInfo', () => ({ RulesInfo: () => <span /> }));
vi.mock('../hooks/useBounceRoom', () => ({
  useBounceRoom: () => ({ map: new Map(), payload: null, loading: false, error: null, pending: 0 }),
}));

import GajjalaBoard from './GajjalaBoard';

const FX = fixture as any;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const SUB = FX._meta.sub as string;
const TILES = (FX.board.tiles as any[]).filter((t) => (t.bars || []).length);
const WITH = TILES.filter((t) => t.pb_lines).map((t) => t.symbol as string);
const WITHOUT = TILES.filter((t) => !t.pb_lines).map((t) => t.symbol as string);
const cardOf = (s: string) => TILES.find((t) => t.symbol === s);

function board(): any {
  const b = clone(FX.board);
  if (b.session && typeof b.session === 'object') b.session = { ...b.session, refresh_sec: 0 };
  return b;
}
function mem(seed: Record<string, string> = {}) {
  const m = new Map<string, string>(Object.entries(seed));
  return {
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(),
    peek: (k: string) => (m.has(k) ? m.get(k)! : null),
  };
}
let store: ReturnType<typeof mem>;
function stub(seed: Record<string, string>) {
  store = mem(seed);
  vi.stubGlobal('localStorage', store);
  vi.stubGlobal('EventSource', class {});
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const u = new URL(String(url), 'http://x');
    const ok = (body: any) => ({ ok: true, status: 200, json: async () => clone(body) });
    if (u.pathname.startsWith(GGC_PATH + '/')) {
      const sym = decodeURIComponent(u.pathname.slice(GGC_PATH.length + 1));
      return ok(FX.frames[sym] || {});
    }
    if (u.pathname.endsWith('/scan')) return ok({ state: 'closed', latest_at: null, text: 'served closed line' });
    if (u.pathname.endsWith('/chart-maps/gajjala')) return ok(board());
    return ok({});
  }));
}
async function mount(seed: Record<string, string> = { 'gg-card-watch': '1' }) {
  stub(seed);
  const r = render(
    <MemoryRouter initialEntries={[`/chart-maps?tab=gajjala&sub=${SUB}`]}>
      <GajjalaBoard variant="gajjala" />
    </MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.gg-board[data-state="loaded"]')).not.toBeNull());
  return r;
}
const cardEl = (s: string) => screen.getByTestId(`gg-tile-${s}`);
const svgs = (el: Element) => Array.from(el.querySelectorAll('svg.cm-svg'));
const toneCount = (el: Element, tone: string) => el.querySelectorAll(`line[data-tone="${tone}"]`).length;
async function watchCharts(s: string) {
  await waitFor(() => expect(cardEl(s).querySelector('.ggw-frame svg.cm-svg')).not.toBeNull());
  return Array.from(cardEl(s).querySelectorAll('.ggw-frame svg.cm-svg'));
}

beforeEach(() => { vi.useFakeTimers({ shouldAdvanceTime: true }); });
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('📍 the fixture (backend → JSON, real builders)', () => {
  it('NEGATIVE NaN-free; one card WITH a block, one WITHOUT; the 📍 lines come after BUY / STOP', () => {
    expect(/NaN|Infinity/.test(JSON.stringify(FX))).toBe(false);
    expect(WITH.length).toBeGreaterThanOrEqual(1);
    expect(WITHOUT.length).toBeGreaterThanOrEqual(1);
    for (const s of WITH) {
      const srcs = (cardOf(s).lines as any[]).map((l) => l.src ?? null);
      const first = srcs.indexOf(GGW_PB_SRC);
      expect(first).toBeGreaterThan(0);
      expect(srcs.slice(first).every((x) => x === GGW_PB_SRC)).toBe(true);
      expect((cardOf(s).lines as any[]).slice(0, first).map((l) => l.tone)).toEqual(['buy', 'stop']);
    }
    expect(typeof FX.board.pb_text).toBe('string');
    expect(FX.board.pb_toggle.label).toBeTruthy();
  });
});

describe('📍 the Watch layout + 📺 (both defaults)', () => {
  it('the card with a block draws alt_entry on every drawn frame and BUY / STOP; the closed fold prints the served rows', async () => {
    await mount();
    for (const s of WITH) {
      const charts = await watchCharts(s);
      const n = (cardOf(s).lines as any[]).filter((l) => l.src === GGW_PB_SRC).length;
      for (const svg of charts) {
        expect(toneCount(svg, GGW_PB_TONE), s).toBe(n);
        expect(toneCount(svg, 'buy'), s).toBeGreaterThan(0);
        expect(toneCount(svg, 'stop'), s).toBeGreaterThan(0);
      }
      const fold = cardEl(s).querySelector(`[data-testid="ggw-pb-fold-${s}"]`) as HTMLDetailsElement;
      expect(fold, s).not.toBeNull();
      expect(fold.open).toBe(false);
      expect(Array.from(fold.querySelectorAll('[data-testid="ggw-pb-row"]')).map((p) => p.textContent))
        .toEqual((cardOf(s).pb_lines.rows as any[]).map((r) => r.text));
      expect(fold.querySelector('[data-testid="ggw-pb-note"]')!.textContent).toBe(FX.board.pb_text);
    }
    expect(store.peek(GGW_PB_KEY)).toBeNull();
  });

  it('NEGATIVE the card without a block draws no alt_entry and no fold; BUY / STOP still draw', async () => {
    await mount();
    for (const s of WITHOUT) {
      const charts = await watchCharts(s);
      for (const svg of charts) {
        expect(toneCount(svg, GGW_PB_TONE), s).toBe(0);
        expect(toneCount(svg, 'buy') + toneCount(svg, 'stop'), s).toBeGreaterThan(0);
      }
      expect(cardEl(s).querySelector(`[data-testid^="ggw-pb-fold-"]`)).toBeNull();
    }
  });

  it('NEGATIVE untick ▾ 📍 → no alt_entry line on any card, BUY / STOP stay; the one browser key stores "0"', async () => {
    const { container } = await mount();
    for (const s of WITH) await watchCharts(s);
    await waitFor(() => expect(screen.queryByTestId('ggc-frames-btn')).not.toBeNull());
    fireEvent.click(screen.getByTestId('ggc-frames-btn'));
    const box = screen.getByTestId('ggc-frames-pblines') as HTMLInputElement;
    expect(box.checked).toBe(true);
    expect(box.closest('label')!.textContent).toContain(FX.board.pb_toggle.label);
    fireEvent.click(box);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(container.querySelectorAll(`line[data-tone="${GGW_PB_TONE}"]`)).toHaveLength(0);
    expect(container.querySelectorAll('[data-testid^="ggw-pb-fold-"]')).toHaveLength(0);
    for (const s of TILES.map((t) => t.symbol)) {
      const n = svgs(cardEl(s)).reduce((a, svg) => a + toneCount(svg, 'buy') + toneCount(svg, 'stop'), 0);
      expect(n, s).toBeGreaterThan(0);
    }
    expect(store.peek(GGW_PB_KEY)).toBe('0');
  });
});

describe('📍 NEGATIVE the small-card layout (Watch layout OFF) draws NO 📍 line [C4]', () => {
  it('the same payload: no alt_entry line on any card; BUY / STOP still drawn; no fold', async () => {
    const { container } = await mount({ 'gg-card-watch': '0' });
    await waitFor(() => expect(container.querySelector('.cm-grid .gg-card svg.cm-svg')).not.toBeNull());
    expect(screen.queryByTestId('gg-cardwatch')).toBeNull();
    for (const s of TILES.map((t) => t.symbol)) {
      const svg = cardEl(s).querySelector('svg.cm-svg') as SVGSVGElement;
      expect(svg, s).not.toBeNull();
      expect(toneCount(svg, GGW_PB_TONE), s).toBe(0);
      expect(toneCount(svg, 'buy') + toneCount(svg, 'stop'), s).toBeGreaterThan(0);
    }
    expect(container.querySelectorAll(`line[data-tone="${GGW_PB_TONE}"]`)).toHaveLength(0);
    expect(container.querySelectorAll('[data-testid^="ggw-pb-fold-"]')).toHaveLength(0);
  });
});
