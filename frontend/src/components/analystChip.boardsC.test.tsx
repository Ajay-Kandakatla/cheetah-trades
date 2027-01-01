/* 🔭 The analyst chip on boards C, the 16 boards PR #40 still owed (2026-12-27, analyst-targets follow-up spec §3.2, F5).
 *
 * The REAL boards, the REAL chip and the REAL PatternChart. `H.reads` = the mocked hook; `H.reads = null` hands the call to
 * the REAL hook, to count requests. Round robin on every board: ok, unverified ("?" on the chip) and nothing on file.
 * NEGATIVES: chip off or a failed map read → the DOM is the same but for the chips, and the same row for row; no link in a
 * link; one request per board; one print per card on Support, POTUS and 9 EMA; nothing on file is muted, never a warning;
 * no board reads the badge, so no sort, gate or count can use it. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { ReactElement } from 'react';
import { act, cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import type { AtBadge } from '../lib/analystTargets';
import { VOYA } from '../lib/__fixtures__/cardLadder.tiles';
import LT_FIXTURE from '../lib/__fixtures__/longTerm.payload.json';
import BONDE from './__fixtures__/bonde_real_2026_09_28.json';

const SYMS = ['ZED', 'ALFA', 'MIKE', 'BETA'];

const H = vi.hoisted(() => ({ reads: {} as Record<string, unknown> | null, scan: null as any, pre: null as any }));
vi.mock('../hooks/useAnalystTargets', async () => {
  const real = await vi.importActual<typeof import('../hooks/useAnalystTargets')>('../hooks/useAnalystTargets');
  return {
    ...real,
    useAnalystTargets: (s: string) => (H.reads === null
      ? real.useAnalystTargets(s)
      : { read: H.reads[s] ?? null, loaded: true, failed: false }),
  };
});
vi.mock('../hooks/useCatalysts', () => {
  const none = () => ({ data: null, loading: false, refreshing: false, refetch: () => undefined, forceRefresh: () => undefined });
  return {
    useCatalystScan: () => ({ ...none(), data: H.scan }), usePremarketScan: () => ({ ...none(), data: H.pre }),
    useVolumeAlerts: () => ({ alerts: [], session_date: undefined }), useDeepDive: none, useInsiderSignal: none,
    useCatalystCalendar: none, useCatalystTimeline: none, useCatalystStale: none, useCatalystMultiDayAccumulators: none,
    usePredictions: none, useFrenzyRadar: none,
  };
});
vi.mock('./MarketGaugeBanner', () => ({ MarketGaugeBanner: () => null }));
vi.mock('../hooks/useMyFeatures', () => ({
  useMyFeatures: () => ({ loaded: true, features: new Set(['catalysts', 'chart-maps']), catalog: [], email: null }),
}));

import SessionBoard from './SessionBoard';
import EmaFramesBoard from './EmaFramesBoard';
import HoldingsBoard from './HoldingsBoard';
import BondeBoard from './BondeBoard';
import { SupportLevels } from './SupportLevels';
import { SignalLabBoard } from './SignalLabBoard';
import PotusBoard from './PotusBoard';
import { OvernightGappers } from './OvernightGappers';
import LongTermBoard from './LongTermBoard';
import { HottestSectors } from './HottestSectors';
import { HotPullbackBoard } from './HotPullbackBoard';
import GntBoard from './GntBoard';
import OversoldTab from './OversoldTab';
import HighAdrTab from './HighAdrTab';
import FilingsTab from './FilingsTab';
import { CatalystsBoard } from '../pages/Catalysts';
import { _resetAnalystTargetsCache } from '../hooks/useAnalystTargets';
import { _resetBounceRoomCache } from '../hooks/useBounceRoom';
import { _resetShortInterestCache } from '../hooks/useShortInterest';
import { _resetGrowthTagsCache } from '../hooks/useGrowthTags';
import { _resetPromoOriginCache } from '../hooks/usePromoOriginTags';
import { _resetSignalWatchlist } from '../hooks/useSignalWatchlist';

// ─────────────────────────────────────────────────────────── the served badges (spec §3.1 for "nothing on file")
const badge = (state: string, tone: 'muted' | 'warn', text: string, compact: string, title = 'Price: 12-24 close.'): AtBadge => ({
  state, tone, text, compact, title, band: null, discount_pct: null,
  as_of: { price: '2026-12-24', copy: '2026-12-25', single_firm_action: '2026-10-05', rating: null },
});
const NONE = badge('no_data', 'muted', '🔭 Analyst: no data on file', '🔭 Analyst: no data',
  'No target copy and no rating on file for this name. Unknown, not a low rating.');
const SERVED = [
  badge('ok', 'muted', '🔭 Analyst: Bullish · PT $16.68 · 69.3% below', '🔭 Analyst: Bullish · 69.3% below'),
  badge('unverified', 'warn', '🔭 Analyst: Bullish · PT $16.68 · 69.3% below · ⚠ split unverified', '🔭 Analyst: Bullish · 69.3% below? ⚠'),
  NONE,
];
const readsFor = (syms: string[]) => Object.fromEntries(syms.map((s, i) => [s, SERVED[i % SERVED.length]]));

// ─────────────────────────────────────────────────────────── one payload per board
const tile = (symbol: string) => ({ ...VOYA, symbol, name: symbol });
const SESSION = {
  rows: SYMS.map((symbol) => ({
    symbol, name: symbol, sources: ['deep'], last_price: null, band: null, at_band: false, mood: null, orb: null, orb_state: null,
    fair_value_gaps: [], session_gaps: [], smc: null, signal: null, bias: 'unknown', session_score: null, session: '2026-12-24',
    tf: '15m', bars: 0, unavailable: ['no intraday bars'], tile: null,
  })),
  count: 4, unreadable: 4, tf: '15m', session: '2026-12-24', live: false, disclaimer: 'd',
};
const HOLDINGS = { rows: SYMS.map((symbol) => ({ symbol, avg_cost: 10, quantity: 1, cost_basis: 10, current_price: 9, stop: null })) };
const SUPPORT = (symbol: string) => ({
  symbol, name: symbol, window: '6m', window_label: '6 months', windows: [{ key: '6m', label: '6 months', bars: 126 }],
  timeframe: 'daily', timeframe_label: 'The big picture', timeframe_bar_label: 'daily',
  timeframes: [{ key: 'daily', label: 'The big picture', bar_label: 'daily', window_label: '1 year', span: 'daily bars', bars: 252 }],
  chart_span: '126 x daily bars', levels_scope: 'daily', levels_bar_label: 'daily', recent_bars: 21, last_price: 72, bars_used: 126,
  short_history: null, board: { demand: null, supply: null }, tile: tile(symbol), supports: [], overhead: [], standing_in: null,
  levels_capped: false, signal: null, note: 'n', disclaimer: 'd',
});
const SIGNALS = {
  rows: SYMS.map((symbol) => ({ symbol, error: 'no bars today' })), count: 4, session_state: 'closed', method_note: 'm', as_of: 'x',
};
const POTUS = {
  as_of: '2026-12-24', new_days: 14, groups: { govt_investment: SYMS.slice(0, 2), govt_contractor: SYMS.slice(2) },
  entries: SYMS.map((ticker) => ({ ticker, company: `${ticker} Co`, categories: [], is_new: false })), candidates: [], watch: null,
};
const GAPPERS = {
  gappers: SYMS.map((symbol, i) => ({
    symbol, move_pct: 9 - i, direction: 'up', gap_pct: 9 - i, ext_move_pct: null, ext_label: 'O/N', move_is_ext: false, rel_vol: 1.6,
    last: 15, prev_close: 14, adr_pct: 5, dollar_vol: 1e8, rs_rank: 90,
  })),
  n_gappers: 4, n_enriched: 4, gap_min_pct: 2, rel_vol_elevated: 1.5, profile: 'aggressive', session: 'closed', live: false,
  as_of: '2026-12-24T01:30:00Z', disclaimer: 'd',
};
const hsName = (symbol: string) => ({
  symbol, name: `${symbol} Inc`, industry: 'Semiconductors', rel_1d: 0.4, rel_5d: 3.1, rel_21d: 8.2, d1_source: 'close',
  sales_yoy: 12, sales_tier: 'steady', q_eps_yoy: 30, net_margin: 11, eq_score: 90, eq_tier: 'steady',
});
const HOTTEST = {
  as_of: '2026-12-24', benchmark: 'RSP', sorted_by: 'rel_5d', sorted_dir: 'desc', sorted_then_by: [], sort_max_keys: 3,
  d1: { basis: 'close', live: false, close_as_of: '2026-12-24' }, sectors: [],
  themes: [{ group: 'quantum', n_full: 4, ranked: true, thin: false, basis: 'full membership', rel_1d: 0.1, rel_5d: 1, rel_21d: 2,
             names: SYMS.map(hsName), names_total: 4 }],
};
const PULLBACK = {
  warming: false, universe: 'full', as_of: '2026-12-24T08:12:00-05:00', zone_store_day: '2026-12-23', scanned: 2594, n: 4,
  near_miss: [], study: null, rules: [],
  rows: SYMS.map((symbol) => ({
    symbol, date: '2026-12-23', live: false, close: 20.31, change_pct: -16.35, flush_pct: -36.3, under_ma21_pct: -20.59,
    reversal: { off_low_pct: 19.46, range_pos: 0.846 }, band: { kind: 'demand', lo: 16.56, hi: 17.02, touches: 4 },
    plan: { entry_note: 'e', trigger: 20.93, stop: 16.91, risk_from_close_pct: 16.7, target: 25.58, target_pct: 26, horizon: 'h' }, misses: [],
  })),
};
const GNT = {
  handle: 'h', display: 'D', profile_url: 'https://x.com/h', usic: null, n_posts: 4, n_tickers: 4, n_fresh: 4, fresh_days: 14,
  newest_post_at: '2026-12-24T20:18:00+00:00', newest_age_days: 0, disclaimer: 'd',
  tickers: SYMS.map((symbol) => ({
    symbol, mentions: 1, flags: ['watch'], age_days: 0, fresh: true, covered: false, zone: null, growth: null,
    last_post: { id: symbol, url: 'https://x.com/h/1', created_at: '2026-12-24T19:37:00+00:00', text: 'on watch' },
  })),
};
const OVERSOLD = {
  status: 'ready', tab: 'oversold', label: 'Oversold', session: '2026-12-24', expected_as_of: '2026-12-24', built_at: null,
  stale_scan: false, scan_as_of: null, scan_session: null, scan_ahead: false, rules: [], cohorts: [], unread: [], display_only: true,
  counts: { universe: 4, read: 4, listed: 4 }, headline: 'h',
  lines: { playbook: 'p', definition: [], measured: [], unmeasured: 'u', pinned: 'p', order: 'o', data: [] },
  rows: SYMS.map((symbol) => ({
    symbol, name: symbol, cohorts: ['scan'], pinned: false, is_etf: false, state: 'ok', note: null, close: 12.5, as_of: '2026-12-24',
    n_bars: 501, rsi14: 25.5, rsi2: 40.1, sma200: 14, above_200: false, pct_vs_200: -10.71, chg_pct: -2.3, tags: ['wilder'],
    liquid: true, avg_dollar_vol: 24e6, stage: 4, rs_rank: 12, sector: 'Tech', in_scan: 'row', scan_note: null,
  })),
};
const adr = (syms: string[]) => ({
  status: 'ready', as_of: '2026-12-24T16:31:17-05:00', scan_rows: 2100, rated: 2098, min_adr: 4, momentum_min: 6, hidden_etfs: 0,
  count: syms.length, note: 'n',
  rows: syms.map((symbol) => ({
    symbol, name: symbol, last_close: 10, day_change_pct: 1.5, adr_pct: 7, liquid: true, avg_dollar_vol: 24e6, stage: 2, rs_rank: 90,
    sector: 'Tech', industry: 'Semis', is_etf: false,
  })),
});
const FILINGS = {
  tab: 'filings', label: 'Filings', note: 'n', as_of: { built_at_text: 'x', prices_text: 'x', heat_as_of: null },
  poll: { status: 'ok', stale: false, refreshing: false, reason: null, gap_texts: [], refresh_sec: 900, retry_after_sec: null, text: 't' },
  window: { sessions: 10, first_day: '2026-12-24', last_day: '2026-12-24', latest: true, older_end: null, floor_day: '2026-12-24' },
  days: [{ day: '2026-12-24', label: 'Thu 12-24', n: 4, counts: {}, text: '4 posts' }],
  rows: SYMS.map((symbol, i) => ({
    row_id: `${200 - i}:${symbol}`, id: 200 - i, of_post: 1, posted_at: '2026-12-24T15:05:00Z', posted_epoch: 1798124700 - i, time_et: '10:05',
    day_et: '2026-12-24', kind: 'insider_buy', cluster: false, what: 'Bought', symbol, symbols: [symbol], who: 'Director', body: 'b',
    px: null, heat: null, hot: false, theme_heat: null, theme_hot: false, fund: null, link: null, float: null,
  })),
  counts: { posts: { insider_buy: 4, total: 4 }, names: { total: 4 } }, small_cap: { usd: 7e8, label: 'Under $700M' },
  quality_info: null, coverage: {},
};
const cand = (ticker: string, i: number) => ({
  ticker, company_name: `${ticker} Inc`, price: 12.34, prev_close: 11, change_pct: 12.2, volume: 1e6, dollar_volume: 12e6, market_cap: 450e6,
  volume_surge_ratio: 3.2, sector: 'Tech', chatter_score: 40, evidence_score: 50, composite_score: 90 - i, quadrant: 'REAL',
  chatter: {
    ticker, stocktwits: { n_messages: 0, n_24h: 0, sentiment_pct_bullish: null, n_bullish: 0, n_bearish: 0, blurbs: [] },
    reddit: { n_posts_24h: 0, n_posts_7d: 0, top: null, subreddits: [] }, velocity_per_hour: 0, sample_blurbs: [],
  },
  evidence: {
    ticker, news: { n_total: 0, n_bullish: 0, n_bearish: 0, n_neutral: 0, bullish: [], bearish: [], neutral: [] },
    sec_filings: { n_total: 0, items: [], has_8k: false, has_offering: false, has_13d: false, has_insider_trade: false },
  },
  review: { catalyst_summary: 't', bull_pull: null, bear_pull: null, evidence_grade: 'B', is_pump_warning: false },
});
H.scan = {
  as_of: '2026-12-24T13:00:00-05:00', market: { state: 'open', is_live: true, label: 'open', next_event: '' }, candidates: SYMS.map(cand),
  by_quadrant: { REAL: SYMS, PUMP_RISK: [], OVERLOOKED: [], DEAD: [] }, n_total: 4, n_real: 4, n_pump_risk: 0, n_overlooked: 0, n_dead: 0,
  filters: { max_share_price: 20, max_market_cap: 2e9, min_abs_change_pct: 8 },
  timing: { scan_sec: 1, enrich_sec: 1, review_sec: 1, total_sec: 3 }, cached: false, cache_age_sec: 0,
};
H.pre = { window: { in_window: true, label: 'pre', minutes_until_open: 30 }, n_universe_scanned: 9, n_movers_found: 4, candidates: SYMS.map(cand) };

// ─────────────────────────────────────────────────────────── fetch
const MAP = '/chart-maps/analyst-targets/map';
let adrSyms = SYMS;
let noChart = false;
function stubFetch(map: 'ok' | 'down' = 'ok') {
  const f = vi.fn(async (u: RequestInfo | URL) => {
    const url = new URL(String(u), 'http://x');
    const send = (body: unknown, ok = true) => (
      { ok, status: ok ? 200 : 503, json: async () => JSON.parse(JSON.stringify(body)) }) as unknown as Response;
    const p = url.pathname;
    const has = (s: string) => p.includes(s);
    const sym = url.searchParams.get('symbol') || '';
    if (has(MAP)) {
      const asked = (url.searchParams.get('symbols') || '').split(',');
      return map === 'ok' ? send({ items: readsFor(asked) }) : send({}, false);
    }
    if (has('/session-board')) return send(SESSION);
    if (has('/signal-lab/watchlist')) return send({ symbols: SYMS, held: [] });
    if (has('/day/signal-lab/board')) return send(SIGNALS);
    if (has('/chart-maps/ema-frames')) {
      return send({ symbol: sym, frame: 'weekly', tile: tile(sym), periods: 2, completed_periods: 1, forming: null, curve_reason: null, error: null });
    }
    if (has('/portfolio/holdings')) return send(HOLDINGS);
    /* A holding with no chart is the only place that board's own mount prints. */
    if (has('/chart-maps/support')) return noChart ? send({ error: `No price data for ${sym}.` }) : send(SUPPORT(sym));
    if (has('/bonde/board')) return send(BONDE.board);
    if (has('/political/board')) return send(POTUS);
    if (has('/day/gappers')) return send(GAPPERS);
    if (has('/chart-maps/long-term')) return send(LT_FIXTURE);
    if (has('/hottest')) return send(HOTTEST);
    if (has('/supply-demand/hot-pullback')) return send(PULLBACK);
    if (has('/gnt')) return send(GNT);
    if (has('/chart-maps/oversold')) return send(OVERSOLD);
    if (has('/chart-maps/high-adr')) return send(adr(adrSyms));
    if (has('/chart-maps/filings')) return send(FILINGS);
    return send({}, false);
  });
  vi.stubGlobal('fetch', f);
  return f;
}
const mapCalls = (f: ReturnType<typeof stubFetch>) => f.mock.calls.map((c) => String(c[0])).filter((u) => u.includes(MAP));
const asked = (url: string) => new URL(url, 'http://x').searchParams.get('symbols')!.split(',');

// ─────────────────────────────────────────────────────────── the boards
type Board = {
  name: string; file: string; el: () => ReactElement; rows: string; names?: string[]; at?: string; full?: boolean; link?: boolean;
  lead?: boolean; noChart?: boolean; cell?: string; ready?: (c: HTMLElement) => void;
};
const noop = () => undefined;
const BONDE_SYMS = Object.values(BONDE.board.sections as unknown as Record<string, { symbol: string }[]>).flat().map((r) => r.symbol);
const LT_SYMS = LT_FIXTURE.categories.flatMap((c) => c.rows.map((r) => r.symbol));
const BOARDS: Board[] = [
  { name: 'Session board', file: 'components/SessionBoard', el: () => <SessionBoard />, rows: '.sb-nodata', cell: 'sb-chip' },
  { name: '9 EMA', file: 'components/EmaFramesBoard', el: () => <EmaFramesBoard />, rows: '.cm-grid > div', lead: true },
  { name: 'My holdings', file: 'components/HoldingsBoard', el: () => <HoldingsBoard />, rows: '.cm-holdings > .cm-foot.mono > div', lead: true, noChart: true },
  { name: 'Bonde', file: 'components/BondeBoard', el: () => <BondeBoard />, rows: '.bd-row:not(.bd-hdr)', names: BONDE_SYMS, cell: 'bd-gchip' },
  { name: 'Support', file: 'components/SupportLevels', full: true, rows: '[data-testid^="sup-"]',
    el: () => <>{SYMS.map((s) => <div key={s} data-testid={`sup-${s}`}><SupportLevels symbol={s} window="6m" onSymbol={noop} onWindow={noop} /></div>)}</> },
  { name: 'Signals', file: 'components/SignalLabBoard', el: () => <SignalLabBoard />, rows: '.cm-grid > .cm-note-warn' },
  { name: 'POTUS', file: 'components/PotusBoard', el: () => <PotusBoard />, rows: '.pb-tile', lead: true },
  { name: 'Overnight gappers', file: 'components/OvernightGappers', el: () => <OvernightGappers profile="aggressive" />, rows: '.og__table tbody tr' },
  { name: 'Long Term', file: 'components/LongTermBoard', el: () => <LongTermBoard />, rows: 'tr.lt-tr', names: LT_SYMS, lead: true },
  { name: 'Hottest', file: 'components/HottestSectors', el: () => <HottestSectors />, rows: 'tr.hs-name', cell: 'hs-badge at-chip--cell',
    ready: (c) => fireEvent.click(c.querySelector('[data-testid="hs-expand-all"]')!) },
  { name: 'Hot Pullback', file: 'components/HotPullbackBoard', el: () => <HotPullbackBoard />, rows: '[data-testid=hp-row]' },
  { name: 'GnT', file: 'components/GntBoard', el: () => <GntBoard />, rows: '.gnt-table tbody tr' },
  { name: 'Oversold', file: 'components/OversoldTab', el: () => <OversoldTab />, rows: '[data-testid^="os-row-"]', link: true, cell: 'at-chip--cell' },
  { name: 'High ADR', file: 'components/HighAdrTab', el: () => <HighAdrTab />, rows: '[data-testid^="ha-row-"]', link: true, cell: 'at-chip--cell' },
  { name: 'Filings', file: 'components/FilingsTab', el: () => <FilingsTab />, rows: '[data-testid^="ft-row-"]', link: true, cell: 'at-chip--cell' },
  { name: 'Catalysts, now', file: 'pages/Catalysts', el: () => <CatalystsBoard embedded />, rows: '.cat-card', at: '/chart-maps?tab=catalysts&sub=now' },
  { name: 'Catalysts, pre-market', file: 'pages/Catalysts', el: () => <CatalystsBoard embedded />, rows: '.cat-card--premarket',
    at: '/chart-maps?tab=catalysts&sub=premarket' },
];

const chipsIn = (el: Element) => Array.from(el.querySelectorAll<HTMLElement>('[data-testid=at-chip]'));
const rowsOf = (c: Element, sel: string) => Array.from(c.querySelectorAll<HTMLElement>(sel));
const settle = (ms = 20) => act(async () => { await new Promise((r) => { setTimeout(r, ms); }); });
async function drawn(b: Board) {
  noChart = b.noChart === true;
  const c = render(<MemoryRouter initialEntries={[b.at ?? '/start']}>{b.el()}</MemoryRouter>).container;
  if (b.ready) { await waitFor(() => expect(c.querySelector('[data-testid="hs-expand-all"]')).not.toBeNull()); await settle(); b.ready(c); }
  await waitFor(() => expect(rowsOf(c, b.rows)).toHaveLength((b.names ?? SYMS).length));
  await settle();
  return c;
}
/** Which name a row is: the longest listed name in its text (the text starts with it on every board but Bonde / Long Term). */
const nameOf = (b: Board, row: Element) => {
  const words = (row.textContent || '').split(/[^A-Z0-9.]+/);
  const own = row.querySelector('[data-testid^="bd-today-"]')?.getAttribute('data-testid')?.slice(9)
    ?? row.getAttribute('data-testid')?.match(/^lt-row-(.+)$/)?.[1];
  return own ?? (b.names ?? SYMS).find((s) => words.includes(s) || row.textContent!.includes(s))!;
};
/** React's own counter ids (chart gradients) differ between two renders; nothing else may. */
const html = (root: HTMLElement) => root.innerHTML.replace(/:r[0-9a-z]+:/g, ':id:');
/** The DOM with every chip, its link and its own leading space taken out. */
function stripped(root: HTMLElement, lead?: boolean) {
  const copy = root.cloneNode(true) as HTMLElement;
  for (const chip of chipsIn(copy)) {
    const el = chip.closest('.at-chip-link') ?? chip;
    if (lead && !chip.closest('.cm-tile')) {
      expect(el.previousSibling?.textContent).toBe(' ');
      el.previousSibling!.remove();
    }
    el.remove();
  }
  return html(copy);
}

function memStorage() {
  const m = new Map<string, string>();
  return {
    getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(), key: () => null, length: 0,
  };
}
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  return fs.readFileSync(`${(globalThis as any).process?.cwd?.() || '.'}/${rel}`, 'utf8');
}
const resetCaches = () => {
  _resetAnalystTargetsCache(); _resetBounceRoomCache(); _resetShortInterestCache(); _resetGrowthTagsCache(); _resetPromoOriginCache();
  _resetSignalWatchlist();
  vi.stubGlobal('localStorage', memStorage());
  vi.stubGlobal('sessionStorage', memStorage());
};

beforeEach(() => { resetCaches(); H.reads = {}; adrSyms = SYMS; stubFetch(); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe.each(BOARDS)('🔭 $name', (b) => {
  const names = b.names ?? SYMS;

  it('prints the served chip once per row: ok, split unverified and nothing on file alike', async () => {
    H.reads = readsFor(names);
    const c = await drawn(b);
    const seen = new Set<string>();
    for (const r of rowsOf(c, b.rows)) {
      const s = nameOf(b, r);
      const want = SERVED[names.indexOf(s) % SERVED.length];
      const got = chipsIn(r);
      expect(got, s).toHaveLength(1);
      expect(got[0].textContent, s).toBe(b.full ? want.text : want.compact);
      expect(got[0].className).toBe(`${b.cell ?? 'cm-badge'} at-chip at-chip--${want.tone}`);
      const a = got[0].closest('a');
      if (b.link) expect(a!.getAttribute('href')).toBe(`/sepa/${s}?tab=analysis`);
      else expect(a).toBeNull();
      seen.add(want.state);
    }
    expect([...seen].sort()).toEqual(['no_data', 'ok', 'unverified']);
    expect(chipsIn(c)).toHaveLength(rowsOf(c, b.rows).length);
  });

  it('NEGATIVE: nothing on file is compact and muted, says it is unknown, and never reads as a failed rating', async () => {
    H.reads = Object.fromEntries(names.map((s) => [s, NONE]));
    const c = await drawn(b);
    for (const chip of chipsIn(c)) {
      expect(chip.textContent).toBe(b.full ? '🔭 Analyst: no data on file' : '🔭 Analyst: no data');
      expect(chip.className).toContain('at-chip--muted');
      expect(chip.className).not.toContain('at-chip--warn');
      expect(chip.getAttribute('title')).toContain('Unknown, not a low rating.');
      expect(`${chip.textContent} ${chip.getAttribute('title')}`).not.toMatch(/fail|bad|weak|⚠|bearish/i);
    }
    expect(chipsIn(c)).toHaveLength(rowsOf(c, b.rows).length);
  });

  it('NEGATIVE: the DOM with the chip taken out is the DOM without it: rows, order, columns; no link in a link', async () => {
    const off = await drawn(b);
    expect(chipsIn(off)).toHaveLength(0);
    const before = html(off);
    const order = rowsOf(off, b.rows).map((r) => [nameOf(b, r), r.querySelectorAll(':scope > td').length]);
    cleanup(); resetCaches();
    H.reads = readsFor(names);
    const on = await drawn(b);
    expect(rowsOf(on, b.rows).map((r) => [nameOf(b, r), r.querySelectorAll(':scope > td').length])).toEqual(order);
    expect(on.querySelectorAll('a a')).toHaveLength(0);
    expect(stripped(on, b.lead)).toBe(before);
  });

  it('one map request for the whole board, every name in it once', async () => {
    H.reads = null;
    const f = stubFetch();
    const c = await drawn(b);
    await waitFor(() => expect(chipsIn(c)).toHaveLength(rowsOf(c, b.rows).length));
    await settle(100);
    expect(mapCalls(f)).toHaveLength(1);
    expect(asked(mapCalls(f)[0]).sort()).toEqual([...new Set(names)].sort());
  });

  it('NEGATIVE: a failed map read leaves the DOM as if the chip were not there', async () => {
    const before = html(await drawn(b));
    cleanup(); resetCaches();
    H.reads = null;
    const f = stubFetch('down');
    const c = await drawn(b);
    await waitFor(() => expect(mapCalls(f)).toHaveLength(1));
    await settle();
    expect(html(c)).toBe(before);
  });
});

describe('🔭 batching', () => {
  it('201 names on one board → 2 requests, no name twice', async () => {
    H.reads = null;
    adrSyms = Array.from({ length: 201 }, (_, i) => `N${String.fromCharCode(65 + Math.floor(i / 26), 65 + (i % 26))}`);
    const f = stubFetch();
    const c = await drawn({ ...BOARDS.find((x) => x.name === 'High ADR')!, names: adrSyms });
    await waitFor(() => expect(chipsIn(c)).toHaveLength(201));
    expect(mapCalls(f).map((u) => asked(u).length)).toEqual([200, 1]);
    expect(new Set(mapCalls(f).flatMap(asked)).size).toBe(201);
  });
});

describe('🔭 placement', () => {
  const get = (name: string) => BOARDS.find((x) => x.name === name)!;

  it.each([['Support', '[data-testid="sl-group-analyst"]'], ['POTUS', '.pb-tile__head'], ['9 EMA', '.cm-tile-chips']])(
    '%s: the head prints it, the tile under it does not', async (name, head) => {
      H.reads = readsFor(SYMS);
      const c = await drawn(get(name));
      const tiles = rowsOf(c, '.cm-tile');
      expect(tiles).toHaveLength(4);
      for (const t of tiles) expect(chipsIn(t)).toHaveLength(0);
      for (const h of rowsOf(c, head).filter((x) => !x.closest('.cm-tile'))) expect(chipsIn(h)).toHaveLength(1);
    });

  it('My holdings: a name with a chart prints it once, on the tile', async () => {
    H.reads = readsFor(SYMS);
    const c = await drawn({ ...get('My holdings'), noChart: false, rows: '.cm-tile' });
    for (const t of rowsOf(c, '.cm-tile')) expect(chipsIn(t)).toHaveLength(1);
    expect(chipsIn(c)).toHaveLength(4);
  });

  it('Filings: outside the nowrap ticker span, in the same cell', async () => {
    H.reads = readsFor(SYMS);
    const c = await drawn(get('Filings'));
    for (const s of rowsOf(c, '.ft-sym')) {
      expect(chipsIn(s)).toHaveLength(0);
      expect(chipsIn(s.closest('td')!)).toHaveLength(1);
    }
    expect(rowsOf(c, '.ft-sym')).toHaveLength(4);
  });

  it('Hot Pullback: in the head line, NEVER in the entry / stop plan', async () => {
    H.reads = readsFor(SYMS);
    const c = await drawn(get('Hot Pullback'));
    for (const r of rowsOf(c, '[data-testid=hp-row]')) {
      expect(chipsIn(r.querySelector('.hp-row__head')!)).toHaveLength(1);
      expect(chipsIn(r.querySelector('[data-testid=hp-plan]')!)).toHaveLength(0);
    }
  });
});

describe('🔭 context only', () => {
  it('NEGATIVE: the 16 files mount the chip and read nothing of it, so no order, gate or count can use it', async () => {
    const files = [...new Set(BOARDS.map((b) => b.file))];
    expect(files).toHaveLength(16);
    for (const f of files) {
      const src = await readSource(`src/${f}.tsx`);
      expect(src.match(/<AnalystTargetChip /g), f).toHaveLength(f.endsWith('Catalysts') ? 2 : 1);
      expect(src, f).not.toMatch(/useAnalystTargets|lib\/analystTargets|analyst-targets\/map/);
    }
  });

  it('Oversold and High ADR keep the "no house chips" line and name the one exception', async () => {
    for (const f of ['OversoldTab', 'HighAdrTab']) {
      const src = await readSource(`src/components/${f}.tsx`);
      expect(src).toContain('No house chips on this tab');
      expect(src).toContain('One exception: the 🔭 analyst chip, his ask 2026-12-27.');
    }
  });

  it('430 px: the chip wraps under the three nowrap board classes', async () => {
    expect(await readSource('src/styles/analystTargetChip.css'))
      .toMatch(/\.hs-badge\.at-chip, \.bd-gchip\.at-chip, \.sb-chip\.at-chip \{ white-space: normal; \}/);
  });
});
