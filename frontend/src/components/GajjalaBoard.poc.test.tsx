import '../test/ggCardWatchOff';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import hand from './__fixtures__/gajjala_board_2026_10_13.json';
import { GG_DIVERGENCE_SUB, GG_DIVERGING_SUB, GG_HIGH_SI_SUB, GG_POC_SUB, GG_SUBS, GG_TABLE_SUB } from '../lib/gajjala';
import { _resetShortInterestCache } from '../hooks/useShortInterest';
import { _resetRegShoCache } from '../hooks/useRegSho';
import { _resetBorrowCache } from '../hooks/useBorrow';

/* 🎯 the POC tracker sub on 🚩 Gajjala's 5-min board (2026-11-28, spec sipoc §3.6 / §4.4, WP fe). Ajay: "Create a new tab for
 * POC and track it please.. Just to check if POC is actually working out... Track them on the SI tab stocks only.."
 * `?sub=poc` → the served panel (GgPocPanel) with its OWN cards — never the live tile grid, no bar-size toggle. A served day
 * click rides the EXISTING `span` query (the 🏁 picker's own call) and a sub change drops it. 🎯 right after 🩳 in the
 * strip, GG5 only. Every word is a SENTINEL ("served …"). NEGATIVES: the panel never draws on 🩳 / 🚩 Bull Flag; the
 * fallback strips of the 1-min / 🧪 / 🥇 pages omit 🎯; stray tiles on the poc board are never drawn; an older API → no
 * crash. */

vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
vi.mock('./PatternChart', async (importOriginal) => {
  const m: any = await importOriginal();
  return { ...m, PatternChart: (props: any) => <div data-testid={`chart-${props.tile.symbol}`} /> };
});
vi.mock('./GgWatchButton', () => ({ GgWatchButton: ({ symbol }: { symbol: string }) => <span data-testid={`ggw-${symbol}`} /> }));
vi.mock('./GrowthChip', () => ({ GrowthChip: () => <span /> }));
vi.mock('./ExplosiveChip', () => ({ ExplosiveChip: () => <span /> }));
vi.mock('./EnterableChip', () => ({ EnterableChip: () => <span /> }));
vi.mock('./RulesInfo', () => ({ RulesInfo: () => <span /> }));
vi.mock('../hooks/useBounceRoom', () => ({
  useBounceRoom: () => ({ map: new Map(), payload: null, loading: false, error: null, pending: 0 }),
}));

import GajjalaBoard from './GajjalaBoard';

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

const HAND: Record<string, any> = (hand as any).boards;
const clone = (x: any) => JSON.parse(JSON.stringify(x));

const BARS = Array.from({ length: 12 }, (_, i) => ({ t: `2026-11-24 ${String(9 + Math.floor((35 + i * 5) / 60)).padStart(2, '0')}:${String((35 + i * 5) % 60).padStart(2, '0')}`, o: 1, h: 1.1, l: 0.9, c: 1.02, v: 1000 }));
const pocCard = (sym: string, date: string) => ({
  symbol: sym, href: `/sepa/${sym}`, date, next: '2026-11-24', head_text: `served head ${sym}`, chips: [], days: [],
  other_text: null, arm_text: null, live: false, live_text: null,
  tile: { symbol: sym, name: null, href: `/sepa/${sym}`, tf: '5m', bars: clone(BARS), bands: [], lines: [], markers: [], stats: [],
    why: '', badges: [], curves: [], axis: null },
});
const BLOCK = {
  summary_text: 'served poc summary', asof_text: 'served poc asof', title: 'served poc title', honesty: 'served poc honesty',
  score_heads: [['what', 'served h what']], score_rows: [{ key: 'touch', cells: { what: 'served touch' }, verdicts: {} }],
  card_days: [
    { key: '2026-11-24', label: 'served day B', n: 1, live: false, on: true },
    { key: '2026-11-21', label: 'served day A', n: 1, live: false, on: false },
  ],
  card_day: '2026-11-24', cards: [pocCard('PCAA', '2026-11-21')], rest_text: 'served poc rest',
};
const HS_CHIP = { key: GG_HIGH_SI_SUB, emoji: '\u{1FA73}', label: 'High SI', count: 2, title: null };
const POC_CHIP = { key: GG_POC_SUB, emoji: '\u{1F3AF}', label: 'POC', count: null, title: null };
const DG_CHIP = { key: GG_DIVERGING_SUB, emoji: '\u{1F331}', label: 'Diverging', count: 1, title: null };
const DV_CHIP = { key: GG_DIVERGENCE_SUB, emoji: '\u{1F9E8}', label: 'Divergence', count: 0, title: null };

/** The served 15-chip strip: 📋 first, 🧨 🌱 🩳 🎯 after 🎾, 🧠 / 🏁 last. */
function strip(b: any): any[] {
  const subs = b.subs.map((s: any) => ({ ...s, title: null }));
  const at = subs.findIndex((s: any) => s.key === 'reversal_squeeze') + 1;
  subs.splice(at, 0, DV_CHIP, DG_CHIP, HS_CHIP, POC_CHIP);
  return [{ key: GG_TABLE_SUB, emoji: '\u{1F4CB}', label: 'All strategies', count: 0, title: null }, ...subs,
    { key: 'potential', emoji: '\u{1F9E0}', label: 'Potential', count: 0, title: null },
    { key: 'track_record', emoji: '\u{1F3C1}', label: 'Track record', count: 0, title: null }];
}
/** A 🚩 5-min board on the 🎯 sub — with STRAY tiles (bait: the live grid must never draw on 🎯). */
function pocBoard(over: Record<string, unknown> = {}): any {
  const b = clone(HAND.bull_flag);
  b.sub = GG_POC_SUB;
  b.session = { ...b.session, refresh_sec: 0 };
  b.empty_note = null;
  b.sorts = [];
  b.subs = strip(b);
  b.poc = clone(BLOCK);
  return { ...b, ...over };
}
function subBoard(sub: string, over: Record<string, unknown> = {}): any {
  const b = clone(HAND.bull_flag);
  b.sub = sub;
  b.session = { ...b.session, refresh_sec: 0 };
  b.subs = strip(b);
  b.poc = clone(BLOCK);   // NEGATIVE bait: a stray block on another sub must never draw
  return { ...b, ...over };
}
const STRAY = () => HAND.bull_flag.tiles[0].symbol as string;

let boardFor: (sub: string | null) => any = () => pocBoard();
const fetchMock = vi.fn(async (url: string, _init?: RequestInit): Promise<any> => {
  const u = new URL(String(url), 'http://x');
  const ok = (body: any) => ({ ok: true, status: 200, json: async () => clone(body) });
  if (/\/chart-maps\/gajjala(-1m|-audited)?$/.test(u.pathname)) return ok(boardFor(u.searchParams.get('sub')));
  if (u.pathname.endsWith('/short-interest/map')) return ok({ items: {}, n: 0, max_symbols: 200 });
  return ok({});
});
const gets = () => fetchMock.mock.calls.filter(([u]) => /\/chart-maps\/gajjala\?/.test(String(u))).map(([u]) => String(u));

let lastSearch = '';
function Probe() { lastSearch = useLocation().search; return null; }
const mount = async (q: string) => {
  const r = render(<MemoryRouter initialEntries={[`/chart-maps?${q}`]}><GajjalaBoard /><Probe /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.gg-board')?.getAttribute('data-state')).toBe('loaded'));
  return r;
};
const subBtns = () => screen.getAllByRole('tab').filter((b) => b.getAttribute('data-testid')?.startsWith('gg-sub-'));

beforeEach(() => {
  _resetShortInterestCache();
  _resetRegShoCache();
  _resetBorrowCache();
  fetchMock.mockClear();
  boardFor = () => pocBoard();
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('EventSource', class { close() { /* no stream */ } addEventListener() { /* none */ } });
});
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); _resetBorrowCache(); _resetRegShoCache(); _resetShortInterestCache(); });

describe('🎯 the poc sub on the board', () => {
  it('?tab=gajjala&sub=poc draws the panel and its own card; no tile grid, no bar-size toggle; the GET carries sub=poc', async () => {
    const { container } = await mount(`tab=gajjala&sub=${GG_POC_SUB}`);
    expect(gets()[0]).toContain(`sub=${GG_POC_SUB}`);
    expect(screen.getByTestId('gg-poc')).toBeTruthy();
    expect(screen.getByTestId('gg-poc-summary').textContent).toBe('served poc summary');
    expect(screen.getByTestId('gg-poc-card-PCAA-2026-11-21')).toBeTruthy();
    expect(screen.getByTestId('chart-PCAA')).toBeTruthy();
    expect(container.querySelector('.cm-grid')).toBeNull();
    expect(screen.queryByTestId(/^gg-tile-/)).toBeNull();
    expect(screen.queryByTestId(`chart-${STRAY()}`)).toBeNull();
    expect(container.querySelector('[data-testid^="gg-tf-"]')).toBeNull();
    const chip = screen.getByTestId(`gg-sub-${GG_POC_SUB}`);
    expect(chip).toHaveAttribute('aria-selected', 'true');
    expect(chip.textContent).toBe('\u{1F3AF} POC');   // count null → no " · n"
  });

  it('the served strip shows 🎯 right after 🩳', async () => {
    await mount(`tab=gajjala&sub=${GG_POC_SUB}`);
    const ids = subBtns().map((b) => b.getAttribute('data-testid'));
    expect(ids.indexOf(`gg-sub-${GG_POC_SUB}`)).toBe(ids.indexOf(`gg-sub-${GG_HIGH_SI_SUB}`) + 1);
  });

  it('the panel sits inside the sub fold context: its ⓘ toggles the panel body (title hidden by default)', async () => {
    await mount(`tab=gajjala&sub=${GG_POC_SUB}`);
    expect(screen.getByTestId('gg-poc-title')).not.toBeVisible();
    expect(screen.getByTestId('gg-poc-cards')).toBeVisible();
    fireEvent.click(screen.getByTestId('gg-poc-toggle'));
    expect(screen.getByTestId('gg-poc-title')).toBeVisible();
    fireEvent.click(screen.getByTestId('gg-poc-toggle'));
  });

  it('a day click puts span=<served key> in the URL, keeps sub=poc, and the next GET carries it', async () => {
    await mount(`tab=gajjala&sub=${GG_POC_SUB}`);
    const before = gets().length;
    fireEvent.click(screen.getByTestId('gg-poc-day-2026-11-21'));
    await waitFor(() => expect(lastSearch).toContain('span=2026-11-21'));
    expect(lastSearch).toContain(`sub=${GG_POC_SUB}`);
    expect(lastSearch).toContain('tab=gajjala');
    await waitFor(() => expect(gets().length).toBeGreaterThan(before));
    const last = gets()[gets().length - 1];
    expect(last).toContain('span=2026-11-21');
    expect(last).toContain(`sub=${GG_POC_SUB}`);
  });

  it('NEGATIVE: a click on another sub drops span', async () => {
    await mount(`tab=gajjala&sub=${GG_POC_SUB}&span=2026-11-21`);
    expect(gets()[0]).toContain('span=2026-11-21');
    boardFor = (s) => subBoard(s || 'bull_flag');
    fireEvent.click(screen.getByTestId(`gg-sub-${GG_HIGH_SI_SUB}`));
    await waitFor(() => expect(lastSearch).toContain(`sub=${GG_HIGH_SI_SUB}`));
    expect(lastSearch).not.toContain('span=');
    await waitFor(() => expect(gets()[gets().length - 1]).toContain(`sub=${GG_HIGH_SI_SUB}`));
    expect(gets()[gets().length - 1]).not.toContain('span=');
  });

  it('NEGATIVE: the panel never draws on 🩳 or 🚩 Bull Flag (even with a stray poc block served)', async () => {
    for (const sub of [GG_HIGH_SI_SUB, 'bull_flag']) {
      boardFor = () => subBoard(sub);
      const r = await mount(`tab=gajjala&sub=${sub}`);
      expect(screen.queryByTestId('gg-poc'), sub).toBeNull();
      expect(screen.queryByTestId('gg-poc-note'), sub).toBeNull();
      r.unmount();
    }
  });

  it('NEGATIVE: a poc: null board (the read faulted) → the served empty_note only, no panel, no card', async () => {
    boardFor = () => pocBoard({ poc: null, empty_note: 'served fault note' });
    await mount(`tab=gajjala&sub=${GG_POC_SUB}`);
    expect(screen.getByTestId('gg-poc-note').textContent).toBe('served fault note');
    expect(screen.queryByTestId('gg-poc')).toBeNull();
    expect(screen.queryByTestId(/^gg-tile-/)).toBeNull();
    expect(screen.queryByTestId('gg-empty')).toBeNull();
  });

  it('NEGATIVE: an older API that answers the sub with no `poc` key → no panel, no crash, no tile grid', async () => {
    boardFor = () => { const b = pocBoard(); delete b.poc; return b; };
    const { container } = await mount(`tab=gajjala&sub=${GG_POC_SUB}`);
    expect(screen.queryByTestId('gg-poc')).toBeNull();
    expect(container.querySelector('.cm-grid')).toBeNull();
  });

  it('NEGATIVE: an older API that answers bull_flag → the URL adopts the served sub, no panel, no crash', async () => {
    boardFor = () => { const b = clone(HAND.bull_flag); b.session = { ...b.session, refresh_sec: 0 }; return b; };
    await mount(`tab=gajjala&sub=${GG_POC_SUB}`);
    await waitFor(() => expect(lastSearch).toContain('sub=bull_flag'));
    expect(screen.queryByTestId('gg-poc')).toBeNull();
  });
});

describe('🎯 the pre-board fallback strip (GG5 only)', () => {
  const never = () => new Promise<any>(() => { /* the first board never lands */ });
  it("🚩 Gajjala's before its first board: GG_SUBS.length chips, 🎯 right after 🩳", () => {
    fetchMock.mockImplementation(never);
    render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala']}><GajjalaBoard /></MemoryRouter>);
    const ids = subBtns().map((b) => b.getAttribute('data-testid'));
    expect(ids).toHaveLength(GG_SUBS.length);
    expect(ids.indexOf(`gg-sub-${GG_POC_SUB}`)).toBe(ids.indexOf(`gg-sub-${GG_HIGH_SI_SUB}`) + 1);
  });

  for (const v of ['gajjala_1m', 'gajjala_audited', 'luk'] as const) {
    it(`NEGATIVE: the ${v} page omits 🎯`, () => {
      fetchMock.mockImplementation(never);
      render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala']}><GajjalaBoard variant={v} /></MemoryRouter>);
      const ids = subBtns().map((b) => b.getAttribute('data-testid'));
      expect(ids.length).toBeGreaterThan(0);
      expect(ids).not.toContain(`gg-sub-${GG_POC_SUB}`);
      expect(ids).not.toContain(`gg-sub-${GG_HIGH_SI_SUB}`);
    });
  }
});

describe('🎯 source guards', () => {
  it('the board chains ONE 🎯 GG5-only filter right after the 🩳 one, and draws the panel in ONE branch with the span call', async () => {
    const src = await readSource('src/components/GajjalaBoard.tsx');
    expect(src).toMatch(/\.filter\(\(s\) => vkey === 'gajjala' \|\| s\.key !== GG_HIGH_SI_SUB\)[^\n]*\n\s*\.filter\(\(s\) => vkey === 'gajjala' \|\| s\.key !== GG_POC_SUB\)/);
    expect((src.match(/s\.key !== GG_POC_SUB/g) || []).length).toBe(1);
    expect((src.match(/<GgPocPanel /g) || []).length).toBe(1);
    expect(src).toMatch(/activeSub === GG_POC_SUB \? \(\s*(\/\*[\s\S]*?\*\/\s*)?<GgPocPanel block=\{board\?\.poc \?\? null\} emptyNote=\{board\?\.empty_note \?\? null\}\s*onDay=\{\(k\) => setParam\(GG_SPAN_PARAM, k\)\} \/>/);
    // the 🎯 branch sits AHEAD of the 🏁 branch
    expect(src.indexOf('activeSub === GG_POC_SUB ? (')).toBeLessThan(src.indexOf(") : activeSub === 'track_record' ? ("));
    // pickSub still drops span on a sub change (unchanged)
    expect(src).toMatch(/const pickSub = \(s: GgSub\) => setParam\(GG_SUB_PARAM, s, \[[^\]]*GG_SPAN_PARAM[^\]]*\]\);/);
    expect(src).toMatch(/const cardSub = [^\n]*activeSub !== GG_POC_SUB/);
    expect(src).not.toMatch(/'poc'/);
  });

  it("the lib spells the sub ONCE as a value (GG_POC_SUB); the query builder is untouched (no poc / day param)", async () => {
    const lib = await readSource('src/lib/gajjala.ts');
    const code = lib.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/[^\n]*/g, '');
    expect((code.match(/'poc'/g) || []).length).toBe(3);   // the GgSub member, the GG_SUBS row, GG_POC_SUB
    expect(lib).toMatch(/^export const GG_POC_SUB: GgSub = 'poc';$/m);
    const q = /export function ggQuery[\s\S]*?\n\}/.exec(lib)![0];
    expect(q).not.toMatch(/poc|\bday\b/);
  });
});
