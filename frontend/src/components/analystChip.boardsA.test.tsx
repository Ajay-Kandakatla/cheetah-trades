/* 🔭 The analyst chip on boards A (2026-12-27, analyst-targets spec §3.9, WP-5): the shared card, 🚀 Explosive Growth,
 * 🎢 High Beta, 🇯🇵 BNF, 📐 Chart Patterns and the Dual Momentum page.
 *
 * Ajay: "Also to explosive growth and High BETA and BNF and all the other tabs add the actual analyst rating."
 *
 * `H.reads` = the mocked hook; `H.reads = null` hands the call to the REAL hook, to count requests. One ok, one unverified
 * ("?" on the chip), one scale_unverified and one unknown name on every board.
 * NEGATIVES: chip off → same rows, order, cells and words; no nested link; never in High Beta's pinned column; one request
 * per board for N names; a failed map read leaves the board untouched; a chip click never fires the row's own click. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { ReactElement } from 'react';
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { PatternChart } from './PatternChart';
import { ExplosiveGrowth } from './ExplosiveGrowth';
import HighBetaBoardNote from './HighBetaBoardNote';
import BnfDipTab from './BnfDipTab';
import { PatternsBoard } from '../pages/PatternsPage';
import { DualMomentumPage } from '../pages/DualMomentum';
import { _resetAnalystTargetsCache } from '../hooks/useAnalystTargets';
import { _resetBounceRoomCache } from '../hooks/useBounceRoom';
import { _resetShortInterestCache } from '../hooks/useShortInterest';
import type { AtBadge } from '../lib/analystTargets';
import type { CmHighBetaBoard, CmHighBetaRow, HbView } from '../lib/highBeta';
import { VOYA } from '../lib/__fixtures__/cardLadder.tiles';
import HB_FIXTURE from './__fixtures__/high_beta_board_2026_10_14.json';

const H = vi.hoisted(() => ({ reads: {} as Record<string, unknown> | null }));
vi.mock('../hooks/useAnalystTargets', async () => {
  const real = await vi.importActual<typeof import('../hooks/useAnalystTargets')>('../hooks/useAnalystTargets');
  return {
    ...real,
    useAnalystTargets: (s: string) => (H.reads === null
      ? real.useAnalystTargets(s)
      : { read: H.reads[s] ?? null, loaded: true, failed: false }),
  };
});

const badge = (state: string, tone: 'muted' | 'warn', text: string, compact: string): AtBadge => ({
  state, tone, text, compact, title: 'Price: 12-24 close.', band: null, discount_pct: null,
  as_of: { price: '2026-12-24', copy: '2026-12-25', single_firm_action: '2026-10-05', rating: null },
});
const SERVED = [
  badge('ok', 'muted', '🔭 Analyst: Bullish · PT $16.68 · 69.3% below', '🔭 Analyst: Bullish · 69.3% below'),
  badge('unverified', 'warn', '🔭 Analyst: Bullish · PT $16.68 · 69.3% below · ⚠ split unverified', '🔭 Analyst: Bullish · 69.3% below? ⚠'),
  badge('scale_unverified', 'warn', '🔭 Analyst: Bullish · PT $220.45 · price scale unverified', '🔭 Analyst: Bullish · scale ? ⚠'),
  badge('no_data', 'muted', '🔭 Analyst: no data on file', '🔭 Analyst: no data on file'),
];
/** Name i gets state i, round robin, so every board shows all four. */
const readsFor = (syms: string[]) => Object.fromEntries(syms.map((s, i) => [s, SERVED[i % SERVED.length]]));

const SYMS = ['ZED', 'ALFA', 'MIKE', 'BETA'];
const HB = (HB_FIXTURE as unknown as { default: { high_beta_board: CmHighBetaBoard; rows: CmHighBetaRow[] } }).default;
const HB_SYMS = HB.rows.map((r) => r.symbol);

const GROWTH = {
  rows: SYMS.map((symbol, i) => ({
    symbol, name: symbol, price: 64.77, market_cap: 3.95e9, avg_dollar_vol: 41e6, liquid: true, promo_tagged: false,
    sales_growth_pct: 145.9 - i, sales_prior_pct: 7.2, q_eps_growth_pct: 185, npm_latest_pct: 27.4, npm_expanding: true,
    sector: 'Technology', industry: 'Semiconductors', zone: { missing: true }, warnings: [],
  })),
  n: SYMS.length, groups: [], built_at: '2026-12-24T13:00:00', disclaimer: 'Discovery list, NOT a signal.',
  screen: { min_sales_growth_pct: 100, min_eps_growth_pct: 100, min_prior_sales_pct: 0, cap_floor: null, universe_mode: 'broad' },
};
const BNF = {
  status: 'ready', tab: 'bnf_dip', label: 'BNF', session: '2026-12-24', expected_as_of: '2026-12-24', stale_scan: false,
  display_only: true, headline: 'served headline', thresholds: { sma_n: 25 },
  sections: [{ key: 'signal', label: 'S', count: 2, empty: 'no S' }, { key: 'watch', label: 'W', count: 2, empty: 'no W' }],
  counts: { universe: 10, read: 10, signal: 2, watch: 2, no_bars: 0, short: 0, stale: 0, suspect: 0 },
  lines: { honesty: 'h', rules: ['r'], measured: ['m'], data: ['d'] },
  rows: SYMS.map((symbol, i) => ({
    symbol, name: symbol, is_etf: false, section: i < 2 ? 'signal' : 'watch', as_of: i === 0 ? '2026-12-23' : '2026-12-24',
    close: 4.12, sma25: 6.01, dev_pct: -31.45 + i, vol_x: 3.21, wick_pct: 62.5, entry: 4.12, stop: 3.85, target: 6.01,
    risk_pct: 6.55, reward_pct: 45.87, reward_risk: 7, liquid: true, missing_sessions: 0,
  })),
};
const LATEST = {
  ok: true, generated_at: 1789000000, validation: {},
  results: SYMS.map((symbol) => ({
    symbol, pattern: 'double_bottom', status: 'confirmed', confirmed_date: '2026-12-23', last_close: 72.82, neckline: 74.16,
    stop: 70.51, target: 78.24, ext_past_confirm_pct: 0.4, lows: [{ price: 70.1, date: '2026-12-01' }], sepa: {},
  })),
};
const VERDICTS = ['VONE', 'VTWO', 'VTRE', 'VFOR'];
const QUALS = {
  generated_at: 1789000000, n_symbols: 4,
  verdicts: VERDICTS.map((symbol) => ({
    symbol, sepa: { rs_rank: 70, stage: 2 }, matches: [], no_match: false,
    candles: { formations: [{ name: 'hammer', date: '2026-12-23', read: 'bullish_reversal_setup', note: 'n' }] },
  })),
};
const dmRow = (symbol: string, i: number) => ({
  symbol, name: symbol, return_1m: 1, return_3m: 2, return_6m: 3, return_12m: 40 - i, return_gate: 40 - i, abs_mom_pass: true,
  beats_spy: true, rs_rank: 90 - i, stage: 2, score: 1, is_sepa_candidate: i === 0, entry_setup: null, rank: i + 1,
});
const DM = {
  generated_at: 1789000000, generated_at_iso: '2026-12-24T16:00:00', duration_sec: 1, gate_lookback_days: 252,
  regime: { spy_return_12m: 12, risk_on: true, label: 'risk on' }, universe_size: 4, rows: SYMS.map(dmRow), picks: SYMS.map(dmRow),
};

const MAP = '/chart-maps/analyst-targets/map';
type MapAnswer = 'ok' | 'down';
function stubFetch(answer: MapAnswer = 'ok', names: string[] = []) {
  const f = vi.fn(async (u: RequestInfo | URL) => {
    const url = String(u);
    const send = (body: unknown, ok = true) => ({ ok, status: ok ? 200 : 503, json: async () => JSON.parse(JSON.stringify(body)) }) as unknown as Response;
    if (url.includes(MAP)) return answer === 'ok' ? send({ items: readsFor(names) }) : send({}, false);
    if (url.includes('/chart-maps/bnf-dip')) return send(BNF);
    if (url.includes('/patterns/qualifiers')) return send(QUALS);
    if (url.includes('/patterns/latest')) return send(LATEST);
    if (url.includes('/patterns/accuracy')) return send({ ok: true, patterns: {}, candles: {}, pending: 0 });
    if (url.includes('/sepa/dual-momentum')) return send(DM);
    if (url.includes('growth')) return send(GROWTH);
    return send({}, false);
  });
  vi.stubGlobal('fetch', f);
  return f;
}
const mapCalls = (f: ReturnType<typeof stubFetch>) => f.mock.calls.map((c) => String(c[0])).filter((u) => u.includes(MAP));
const asked = (url: string) => new URL(url, 'http://x').searchParams.get('symbols')!.split(',').sort();

const Where = () => <i data-testid="where">{useLocation().pathname}</i>;
const highBeta = (view: HbView) => (
  <HighBetaBoardNote board={HB.high_beta_board} rows={HB.rows} view={view} onSort={vi.fn()} onHeaderSort={vi.fn()} onView={vi.fn()} />
);
type Board = { name: string; el: () => ReactElement; syms: string[]; rows: string; compact: boolean; link: boolean };
const BOARDS: Board[] = [
  { name: 'the shared card', el: () => <>{SYMS.map((s) => <PatternChart key={s} tile={{ ...VOYA, symbol: s }} />)}</>,
    syms: SYMS, rows: '.cm-tile', compact: false, link: false },
  { name: '🚀 Explosive Growth', el: () => <ExplosiveGrowth />, syms: SYMS, rows: 'tbody tr', compact: true, link: true },
  { name: '🎢 High Beta, Price', el: () => highBeta('price'), syms: HB_SYMS, rows: '[data-testid^="cm-hb-row-"]', compact: true, link: true },
  { name: '🎢 High Beta, Sales', el: () => highBeta('sales'), syms: HB_SYMS, rows: '[data-testid^="cm-hb-row-"]', compact: true, link: true },
  { name: '🇯🇵 BNF', el: () => <BnfDipTab />, syms: SYMS, rows: 'tbody tr', compact: true, link: true },
  { name: 'Dual Momentum page', el: () => <DualMomentumPage />, syms: SYMS, rows: '.dm-table tbody tr', compact: true, link: true },
];

const draw = (el: ReactElement) => render(<MemoryRouter initialEntries={['/start']}>{el}<Where /></MemoryRouter>).container;
const chipsIn = (el: Element) => Array.from(el.querySelectorAll<HTMLElement>('[data-testid=at-chip]'));
const rowsOf = (c: Element, sel: string) => Array.from(c.querySelectorAll<HTMLElement>(sel));
const shape = (c: Element, sel: string) => rowsOf(c, sel).map((r) => {
  const copy = r.cloneNode(true) as HTMLElement;
  copy.querySelectorAll('.at-chip-link, [data-testid=at-chip]').forEach((n) => n.remove());
  return { cells: r.querySelectorAll(':scope > td').length, text: copy.textContent };
});
async function drawn(b: Board) {
  const c = draw(b.el());
  await waitFor(() => expect(rowsOf(c, b.rows)).toHaveLength(b.syms.length));
  return c;
}

beforeEach(() => { _resetAnalystTargetsCache(); _resetBounceRoomCache(); _resetShortInterestCache(); H.reads = {}; stubFetch(); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe.each(BOARDS)('🔭 $name', (b) => {
  it('prints the served chip once per name, in every state, unknown included', async () => {
    H.reads = readsFor(b.syms);
    const c = await drawn(b);
    rowsOf(c, b.rows).forEach((r, i) => {
      const want = SERVED[i % SERVED.length];
      const got = chipsIn(r);
      expect(got, b.syms[i]).toHaveLength(1);
      expect(got[0].textContent).toBe(b.compact ? want.compact : want.text);
      expect(got[0].getAttribute('data-at-state')).toBe(want.state);
      const link = got[0].closest('a.cm-tile, .at-chip-link a');
      if (b.link) expect(link?.getAttribute('href')).toBe(`/sepa/${b.syms[i]}?tab=analysis`);
    });
    expect(c.textContent).toContain('🔭 Analyst: no data on file');
  });

  it('NEGATIVE: chip off → same row order, cell count and words; and no link inside a link', async () => {
    const off = await drawn(b);
    const before = shape(off, b.rows);
    expect(chipsIn(off)).toHaveLength(0);
    before.forEach((r, i) => expect(r.text).toContain(b.syms[i]));
    cleanup();
    H.reads = readsFor(b.syms);
    const on = await drawn(b);
    expect(chipsIn(on)).toHaveLength(b.syms.length);
    expect(shape(on, b.rows)).toEqual(before);
    expect(on.querySelectorAll('a a')).toHaveLength(0);
  });

  it('one map request for the whole board, never one per name', async () => {
    H.reads = null;
    const f = stubFetch('ok', b.syms);
    const c = await drawn(b);
    await waitFor(() => expect(chipsIn(c)).toHaveLength(b.syms.length));
    expect(mapCalls(f)).toHaveLength(1);
    expect(asked(mapCalls(f)[0])).toEqual([...b.syms].sort());
  });

  it('NEGATIVE: the map read fails → no chip, the board stands', async () => {
    H.reads = null;
    const f = stubFetch('down');
    const c = await drawn(b);
    await waitFor(() => expect(mapCalls(f)).toHaveLength(1));
    await new Promise((r) => { setTimeout(r, 20); });
    expect(chipsIn(c)).toHaveLength(0);
    expect(rowsOf(c, b.rows)).toHaveLength(b.syms.length);
  });
});

describe('🔭 placement', () => {
  it.each(['price', 'sales'] as const)('High Beta %s: in the 2nd (Leveraged ETFs) cell, NEVER in the pinned symbol cell', (view) => {
    H.reads = readsFor(HB_SYMS);
    const c = draw(highBeta(view));
    for (const s of HB_SYMS) {
      const cells = c.querySelectorAll(`[data-testid="cm-hb-row-${s}"] > td`);
      expect(cells[1].getAttribute('data-testid')).toBe(`cm-hb-cell-levered-${s}`);
      expect(chipsIn(cells[1])).toHaveLength(1);
      expect(chipsIn(cells[1])[0].className).toContain('at-chip--cell');
      expect(cells[0].getAttribute('data-testid')).toBe(`cm-hb-cell-symbol-${s}`);
      expect(chipsIn(cells[0])).toHaveLength(0);
    }
  });

  it('Explosive Growth and BNF: the wrapping cell form, in the first cell', async () => {
    H.reads = readsFor(SYMS);
    for (const b of BOARDS.filter((x) => /Explosive|BNF/.test(x.name))) {
      const c = await drawn(b);
      for (const r of rowsOf(c, b.rows)) {
        const [chip] = chipsIn(r.querySelector('td')!);
        expect(chip.className, b.name).toContain('at-chip--cell');
      }
      cleanup();
    }
  });

  it('Dual Momentum: in the Flags cell; a chip click never opens the row\'s own page', async () => {
    H.reads = readsFor(SYMS);
    const c = await drawn(BOARDS[5]);
    const chip = chipsIn(c.querySelector('.dm-table tbody tr td.dm-flags')!)[0];
    const rowClick = vi.fn();
    c.querySelector('.dm-table tbody')!.addEventListener('click', rowClick);
    fireEvent.click(chip);
    expect(c.querySelector('[data-testid=where]')!.textContent).toBe('/sepa/ZED');
    fireEvent.click(c.querySelectorAll('.dm-table tbody tr')[1].querySelector('.dm-name')!);
    expect(c.querySelector('[data-testid=where]')!.textContent).toBe('/sepa/ALFA');
  });
});

describe('🔭 📐 Chart Patterns page', () => {
  const ALL = [...SYMS, ...VERDICTS];
  const ready = async () => {
    const c = draw(<PatternsBoard />);
    await waitFor(() => { for (const s of ALL) expect(c.textContent).toContain(s); });
    return c;
  };
  const words = (c: Element) => {
    const copy = c.cloneNode(true) as HTMLElement;
    copy.querySelectorAll('.at-chip-link').forEach((n) => n.remove());
    return copy.textContent;
  };

  it('pattern cards and verdict rows: the full served chip, once per name, unknown included', async () => {
    H.reads = readsFor(ALL);
    const c = await ready();
    const hrefs = chipsIn(c).map((el) => el.closest('a')!.getAttribute('href'));
    expect([...hrefs].sort()).toEqual(ALL.map((s) => `/sepa/${s}?tab=analysis`).sort());
    expect(chipsIn(c).filter((el) => el.textContent === '🔭 Analyst: no data on file')).toHaveLength(2);
    expect(chipsIn(c).filter((el) => el.textContent === SERVED[1].text)).toHaveLength(2);
  });

  it('NEGATIVE: chip off → the same page, name for name; and no link inside a link', async () => {
    const before = words(await ready());
    cleanup();
    H.reads = readsFor(ALL);
    const on = await ready();
    expect(words(on)).toBe(before);
    expect(on.querySelectorAll('a a')).toHaveLength(0);
  });

  /* Two blocks off two separate reads (cards, verdicts): at most one map request for each. */
  it('every name is asked once; never one request per name', async () => {
    H.reads = null;
    const f = stubFetch('ok', ALL);
    const c = await ready();
    await waitFor(() => expect(chipsIn(c)).toHaveLength(ALL.length));
    expect(mapCalls(f).flatMap(asked).sort()).toEqual([...ALL].sort());
    expect(mapCalls(f).length).toBeLessThanOrEqual(2);
  });
});
