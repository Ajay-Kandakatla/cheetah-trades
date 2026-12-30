/* Synthetic boards for the relative-volume tests (spec_rvol §3.4, 2026-12-30). Invented names and numbers only: no real
 * ticker list. The block is the spec's frozen example; the builders put it beside rows of the three boards. */
import EX from './rvol_obs_example.json';
import type { BdPayload, BdRow } from '../BnfDipTab';
import type { OsPayload, OsRow } from '../OversoldTab';
import type { GrowthRow } from '../ExplosiveGrowth';

export const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
type Json = Record<string, any>;

/** The frozen BNF example: AAA signal, BBB / DDD / EEE watch, CCC recovered. */
export const bnfBlock = (): Json => clone(EX.block) as Json;
/** The frozen unreadable reads: SHRT (short), NOBR (no bars), OLDB (old bars). */
export const unreadReads = (): Json => clone(EX.unread) as Json;

/** The same block as a one-section board serves it: every crossed group under section "all". */
export function allBlock(board: 'oversold' | 'growth'): Json {
  const b = bnfBlock();
  b.board = board;
  b.crossed = [{ section: 'all', groups: b.crossed.flatMap((s: Json) => s.groups) }];
  return b;
}

const bd = (symbol: string, section: string, extra: Partial<BdRow> = {}): BdRow => ({
  symbol, name: `${symbol} Inc`, is_etf: false, section, as_of: '2026-12-29', close: 12.3, sma25: 18.1, dev_pct: -31.45,
  vol_x: 2.35, wick_pct: 62.5, entry: section === 'signal' ? 12.3 : null, stop: section === 'signal' ? 11.9 : null,
  target: section === 'signal' ? 18.1 : null, risk_pct: section === 'signal' ? 3.25 : null,
  reward_pct: section === 'signal' ? 47.15 : null, reward_risk: section === 'signal' ? 14.5 : null,
  liquid: true, missing_sessions: 0, ...extra,
});

export function bnfPayload(rvol?: unknown): BdPayload & Json {
  const p: Json = {
    status: 'ready', tab: 'bnf_dip', label: 'BNF', session: '2026-12-30', expected_as_of: '2026-12-29',
    built_at: '2026-12-30T00:25:00-05:00', stale_scan: false, display_only: true, headline: 'Served headline.',
    thresholds: { sma_n: 25, dev_min_pct: 20, vol_n: 20, vol_mult: 2, wick_min_pct: 50, min_bars: 45 },
    sections: [
      { key: 'signal', label: 'Signal candle', count: 1, empty: 'none' },
      { key: 'watch', label: 'Watch', count: 3, empty: 'none' },
      { key: 'recovered', label: 'Recovered', count: 1, empty: 'none' },
    ],
    counts: { universe: 9, read: 9, signal: 1, watch: 3, recovered: 1 },
    lines: { honesty: 'Served honesty line.', rules: ['Served rule line.'], measured: [], data: [], rr_note: 'Served note.' },
    rows: [bd('AAA', 'signal'), bd('BBB', 'watch', { vol_x: 3.1 }), bd('DDD', 'watch', { vol_x: 2.4 }),
      bd('EEE', 'watch', { vol_x: 0.31 }),
      bd('CCC', 'recovered', { vol_x: 2, last_dip_as_of: '2026-12-22', last_dip_dev_pct: -21.4 })],
    unread: [],
  };
  if (rvol !== undefined) p.rvol = rvol;
  return p as BdPayload & Json;
}

const os = (symbol: string, extra: Partial<OsRow> = {}): OsRow => ({
  symbol, name: `${symbol} Inc`, cohorts: ['scan'], pinned: false, is_etf: false, state: 'ok', note: null, close: 12.5,
  as_of: '2026-12-29', n_bars: 501, rsi14: 25.5, rsi2: 40.1, above_200: false, pct_vs_200: -10.71, chg_pct: -2.3,
  tags: ['wilder'], liquid: true, avg_dollar_vol: 24_000_000, stage: 4, in_scan: 'row', scan_note: null, ...extra,
});

export function oversoldPayload(rvol?: unknown): OsPayload & Json {
  const p: Json = {
    status: 'ready', tab: 'oversold', label: 'Oversold', session: '2026-12-30', expected_as_of: '2026-12-29',
    built_at: '2026-12-30T00:25:00-05:00', stale_scan: false, scan_ahead: false,
    rules: [{ key: 'wilder', chip: 'RSI-14 < 30', trend_sma: 200 }, { key: 'connors', chip: 'RSI-2 < 10', trend_sma: 200 }],
    cohorts: [{ key: 'scan', names: 5 }], counts: { listed: 5, thin: 1, hidden_etfs: 0 }, headline: 'Served headline.',
    lines: { playbook: 'Served playbook line.', data: ['Served data line.'] },
    rows: [os('AAA', { rsi14: 12 }), os('BBB', { rsi14: 18, liquid: false }), os('CCC', { rsi14: 21 }), os('DDD', { rsi14: 24 }),
      os('EEE', { rsi14: 27 })],
    unread: [], display_only: true,
  };
  if (rvol !== undefined) p.rvol = rvol;
  return p as OsPayload & Json;
}

const eg = (symbol: string, i: number): GrowthRow => ({
  symbol, name: `${symbol} Corp`, sector: i % 2 ? 'Technology' : 'Healthcare', industry: 'Made up',
  price: 10 + i, market_cap: 1e9 + i * 1e7, avg_dollar_vol: 5e6 + i * 1e5, liquid: true, promo_tagged: false,
  sales_growth_pct: 400 - i, sales_prior_pct: 20 + i, q_eps_growth_pct: 150 + i, npm_latest_pct: 12, npm_expanding: true,
  zone: { missing: false, in_band: i % 3 === 0, intact: i % 3 === 0 }, warnings: [], as_of: '2026-12-27',
});

/** 41 made-up members: the five example names, the three unreadable ones, and fillers. */
export const GROWTH_SYMBOLS: string[] = ['AAA', 'BBB', 'CCC', 'DDD', 'EEE', 'SHRT', 'NOBR', 'OLDB',
  ...Array.from({ length: 33 }, (_, i) => `ZQ${String.fromCharCode(65 + Math.floor(i / 26))}${String.fromCharCode(65 + (i % 26))}`)];

/** The growth block: a read for every member, the fillers unmarked and under the volume line. */
export function growthBlock(): Json {
  const b = allBlock('growth');
  Object.assign(b.reads, unreadReads());
  for (const s of GROWTH_SYMBOLS) {
    if (b.reads[s]) continue;
    b.reads[s] = { ...clone(b.reads.BBB), rvol: 0.95, prior_rvol: 0.8, delta: 0.15, above: false, crossed: false, mark_text: null,
      settled: false, asof_text: 'as of 16:30, not final', dollar_turnover: 2_100_000, context: 'mixed', context_text: 'mixed',
      minute_days: 12, minute_text: '12 of 20', title: `Served hover for ${s}.` };
  }
  return b;
}

export function growthPayload(rvol?: unknown, rows?: GrowthRow[]): Json {
  const r = rows ?? GROWTH_SYMBOLS.map(eg);
  const p: Json = {
    rows: r, n: r.length, groups: [], built_at: '2026-12-27T13:00:00', disclaimer: 'Discovery list, NOT a signal.',
    screen: { min_sales_growth_pct: 100, min_eps_growth_pct: 100, min_prior_sales_pct: 0, cap_floor: null, universe_mode: 'broad' },
  };
  if (rvol !== undefined) p.rvol = rvol;
  return p;
}
