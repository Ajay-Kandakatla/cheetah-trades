/* Antonacci tab — the page's pure helpers (spec antonacci 2026-12-24 §3, §12, WP-J; his answers 2026-12-24 / 12-25).
 *
 * GET /sepa/antonacci (WP-I, backend/sepa/antonacci/{api,build,candidates}.py) serves the whole board: cards, leading
 * industries, the two folds, the research universe, the reads, and one chart per shown ETF and card. This file only
 * GUARDS that shape and turns a served chart into the tile the app's shared chart engine draws (PatternChart, the same
 * engine the /sepa cards and the Dual Momentum tiles use). Nothing here computes a band, a stop, a level, a gate or a
 * rank: every number is served. No fetch, no state.
 *
 * Charts (his words 2026-12-25): daily candles for 12 months with a volume pane, ONLY the lines this rule uses (EMA20,
 * Keltner 20 upper / lower, Donchian 20 upper, Donchian 40 lower, the ratcheting stop drawn only while in trend), entry /
 * exit markers, a header line and a legend that names the lower Keltner edge as display only. The chart draws the
 * served `lines` list, no 50 / 150 / 200-day average and no volume average line. EMA 9 / 21 / 50 (2026-12-28) are not the
 * rule's: they ride on the tile's own key, `ema_overlay`, and AntonacciCard draws them UNDER these lines. The Keltner band is
 * SHADED between its edges, the Donchian 20 upper is DASHED and the ratcheting stop is a STEP (PatternChart's opt-in
 * CmCurve `fillTo` / `dash` / `step`, refix 2026-12-25). On a stock card the trade stop is SEPA Short Term's
 * structural stop, drawn as a level; the channel's own stop (`channel_stop`) and its exits are drawn too, labelled
 * "channel stop, display only". Neither stop is ever drawn or printed in the other's place.
 *
 * Wording: "Pounce stock-selection adaptation — not Antonacci's original ETF strategy", and the paper caveat (the ETF
 * version earned 7.7% a year against SPY's 10.0%, p25) is shown on the page itself, in every state, never drawer-only.
 */
import type { CmBar, CmCurve, CmLine, CmLineTone, CmMarker, CmTile } from './chartMaps';
import { pxText, toneColor } from './chartMaps';
import type { CmAxis } from './chartMaps';
import { alignEmaOverlay } from './emaNumbers';

export const ANTONACCI_PATH = '/sepa/antonacci';
export const ANTONACCI_TITLE = 'Antonacci';
/** The task's subtitle, verbatim. Shown in every state (loading, error, off, ready). */
export const ANTONACCI_SUBTITLE = 'Pounce stock-selection adaptation — not Antonacci\'s original ETF strategy';
/** Shown before a reply arrives and on an error. The ready page prints the served `header`. */
export const ANTONACCI_HEADER_FALLBACK = 'Research. Unmeasured. No proven edge.';
/** The paper caveat for the states with no reply (loading / error / off). When a reply is in, the served
 *  `info.caveat` is printed instead (a test pins that both carry 7.7%, 10.0% and p25). */
export const ANTONACCI_CAVEAT_FALLBACK = 'Paper caveat: the paper\'s tradable ETF version earned 7.7% a year against '
  + 'SPY\'s 10.0% (2005-2024), p25. No guaranteed return.';
export const ANT_LOAD_ERROR = 'Antonacci did not load — this is an error, not an empty board.';
export const ANT_OFF_WORDS = 'Antonacci is switched off on the server.';
export const ANT_PARSE_ERROR = 'the reply did not parse';

/** Section words (spec §3.1). */
export const ANT_WORDS = {
  cards: 'Qualified swing candidates',
  industries: 'Leading industries',
  market_fold: 'Blocked only by the market',
  deal_fold: 'Needs a deal check',
  info: 'ⓘ Rules and caveats',
  drawer: '⋯ more',
  no_industry: 'No industry in trend.',
  /** Refix 2026-12-25: ETFs in trend whose map rows are not holdings-verified are named, never "no industry". */
  unverified_in_trend: 'in trend, holdings not verified',
  unverified_row: 'holdings not verified: not a qualifying industry',
  deal_fold_line: 'Never a card until someone checks the filings for a pending deal (his answer: unknown deal = no card).',
} as const;

/** The reference fold's title (2026-12-25, S2-1): every name the board checked, closed, last on the page, A to Z. */
export const universeTitle = (n: number): string => `${n} names checked for the cards (reference, A to Z)`;

/** Chart box. Look values, MINE, not a rule: the shared engine's default viewBox width and a taller pane so 12 months
 *  of candles plus the volume pane stay readable at 430 px. */
export const ANT_CHART_VIEW_W = 620;
export const ANT_CHART_H = 260;
/** The house 430 px pattern (SepaShortTerm's FIT): a box that shrinks and wraps a long word. */
export const ANT_FIT = { minWidth: 0, maxWidth: '100%', overflowWrap: 'anywhere' } as const;

// ── served shape ─────────────────────────────────────────────────────────────────────────────────────────────────
export type AntChartBar = {
  d: string; o: number | null; h: number | null; l: number | null; c: number | null; v: number | null;
  ema20?: number | null; keltner_up?: number | null; keltner_lo?: number | null; donchian_up?: number | null;
  donchian_dn40?: number | null; stop?: number | null; channel_stop?: number | null; in_trend?: boolean;
};
export type AntChartMarker = {
  kind: string; date: string; close?: number | null; level?: number | null; on_or_before?: boolean;
  /** On a stock chart's exits: "channel, display only" (the card's stop is SST's). */
  display?: string;
};
export type AntChartHeader = {
  status?: string | null; status_reason?: string | null; first_confirmed?: string | null;
  first_confirmed_on_or_before?: boolean | null; stop?: number | null; dist_to_stop_pct?: number | null;
  mom_12_1?: number | null; as_of?: string | null; basis?: string | null; rules_version?: string | null;
  channel_status?: string | null; channel_role?: string | null; stop_source?: string | null;
  channel_stop?: number | null; channel_stop_role?: string | null;
};
export type AntChart = {
  symbol: string; role: 'etf' | 'stock' | string; bars: AntChartBar[]; markers: AntChartMarker[];
  header: AntChartHeader; legend: Record<string, string>; levels: Record<string, unknown>; lines: string[];
  closed_only?: boolean;
  /** EMA 9 / 21 / 50, one value per served bar. [] = tried, none could be computed; absent = not served. */
  ema_overlay?: CmCurve[] | null;
};
export type AntDeal = { ok: boolean; text: string; reason?: string | null; source?: string | null };
export type AntCard = {
  symbol: string; industry?: string | null; sector?: string | null; etf?: string | null; state: string;
  state_label: string; rule?: string | null; rule_title?: string | null; frame?: string | null;
  pivot?: number | null; stop?: number | null; last_close?: number | null; mom_12_1?: number | null; spy_12_1?: number | null;
  industry_12_1?: number | null; industry_diff?: number | null; etf_in_trend_since?: string | null;
  earnings?: { date?: string | null; text: string } | null; deal: AntDeal; splits_text?: string | null;
  also?: string[]; hidden_on_sst?: string | null; face: string[]; why?: string;
  drawer?: Record<string, any>; entry?: Record<string, any>;
};
export type AntIndustry = {
  labels: string[]; etf: string; qualified: boolean; reason?: string | null; holdings?: string[];
  state?: Record<string, any>; mom_12_1?: number | null; ret_12m?: number | null; spy_12m?: number | null;
  vs_spy?: number | null; dollar_vol?: number | null; vol_14?: number | null; members_n?: number;
  dist_to_stop_pct?: number | null; rotation?: unknown; note?: string | null;
};
export type AntFoldRow = {
  symbol: string; industry?: string | null; sector?: string | null; etf?: string | null;
  state_if_clear?: string | null; rule?: string | null; pivot?: number | null; stop?: number | null;
  mom_12_1?: number | null; deal?: AntDeal | null; blocked_by?: string[]; line: string;
};
export type AntGate = { pass: boolean; reason?: string | null };
export type AntUniverseRow = {
  symbol: string; industry?: string | null; sector?: string | null; etf?: string | null; outcome: string;
  first_fail?: string | null; reason?: string | null; gates?: Record<string, AntGate>; mom_12_1?: number | null;
  vs_bill?: string | null; vs_spy?: string | null; industry_diff?: number | null;
  eligibility?: { status?: string | null; reasons?: string[] | null }; sst?: { rule?: string | null; state?: string | null } | null;
};
export type AntIndustryPublic = {
  labels: string[]; etf: string; qualified: boolean; reason?: string | null; state?: string | null;
  entry_date?: string | null; vs_spy?: number | null; dollar_vol?: number | null; members_n?: number;
};
export type AntEmpty = { headline: string; code: string; text: string; counts?: Record<string, number> };
/** One fund of the display-only "Trending funds" list (backend `fund_ranking`). Served values only. */
export type AntFundRow = {
  symbol: string; group: string; group_name: string; scope: 'sector' | 'broad' | 'narrow' | string; lead?: boolean;
  trend_since?: string | null; trend_since_on_or_before?: boolean | null; mom_12_1?: number | null;
  spy_12_1?: number | null; close?: number | null; stop?: number | null; dist_to_stop_pct?: number | null;
  mapped_label?: string | null; holdings?: string | null;
};
export type AntFunds = {
  as_of?: string | null; rows: AntFundRow[]; n?: number | null; in_trend_n?: number | null; beat_spy_n?: number | null;
  stale?: { symbol: string; state?: string | null; reason?: string | null }[]; not_in_cache?: string[];
  reason?: string | null; text?: string;
};
export type AntReply = {
  state: 'ready'; header: string; subtitle?: string; as_of?: string | null; basis?: string; basis_text?: string;
  rules_version?: string; built_at?: string;
  reads: { spy_vs_bill: { state: string; text?: string; reason?: string | null; spy?: number | null; bill?: number | null };
           house_market: { state: string; reason?: string | null } };
  cards: AntCard[]; qualified_n?: number; funnel?: Record<string, number>; industries: AntIndustry[]; industries_qualifying_n?: number;
  industries_unverified_in_trend?: AntIndustry[]; industries_unverified_in_trend_n?: number;
  folds: { blocked_by_market: AntFoldRow[]; needs_deal_check: AntFoldRow[] };
  universe: { rows: AntUniverseRow[]; n: number; no_etf_industries?: { label: string; n: number }[];
              no_label_n?: number; industries_all?: AntIndustryPublic[] };
  concentration?: { lines?: string[]; warning?: string | null };
  empty_reason?: AntEmpty | null; charts: Record<string, AntChart>; info?: Record<string, string>;
  not_shown_over_max?: number; splits_reason?: string | null; funds?: AntFunds | null;
  /** SEPA Short Term's list, which the cards and the Top 10 read: ready | warming | error. `as_of` = its bars' last day. */
  sst?: { state?: string | null; reason?: string | null; as_of?: string | null } | null;
  /** "Top 10 to watch": guarded by its own component (`parseTopWatch`). Watch only. */
  top_watch?: unknown;
};
export type AntParsed =
  | { phase: 'loading'; reply: null; reason: null }
  | { phase: 'off'; reply: null; reason: null }
  | { phase: 'error'; reply: null; reason: string }
  | { phase: 'ready'; reply: AntReply; reason: null };

function isObj(v: unknown): v is Record<string, any> {
  return v != null && typeof v === 'object' && !Array.isArray(v);
}
function fin(v: unknown): v is number {
  return typeof v === 'number' && Number.isFinite(v);
}

/** The reply, or a named failure. A served error, a reply of the wrong shape, or a non-object is an ERROR — never an
 *  empty board (spec WP-J "failed load = error not empty"). `{"state":"off"}` is its own phase. */
export function parseAntonacci(raw: unknown): AntParsed {
  if (!isObj(raw)) return { phase: 'error', reply: null, reason: ANT_PARSE_ERROR };
  if (raw.state === 'off') return { phase: 'off', reply: null, reason: null };
  if (raw.state === 'error') {
    return { phase: 'error', reply: null, reason: typeof raw.reason === 'string' && raw.reason ? raw.reason : 'the build failed' };
  }
  if (raw.state !== 'ready') return { phase: 'error', reply: null, reason: ANT_PARSE_ERROR };
  const f = raw.folds;
  const u = raw.universe;
  const ok = Array.isArray(raw.cards) && Array.isArray(raw.industries) && isObj(f)
    && Array.isArray(f.blocked_by_market) && Array.isArray(f.needs_deal_check)
    && isObj(u) && Array.isArray(u.rows) && isObj(raw.reads) && isObj(raw.reads.spy_vs_bill)
    && isObj(raw.reads.house_market)
    && raw.cards.every((c: unknown) => isObj(c) && typeof c.symbol === 'string' && Array.isArray(c.face)
      && isObj(c.deal) && typeof c.deal.text === 'string');
  if (!ok) return { phase: 'error', reply: null, reason: ANT_PARSE_ERROR };
  return { phase: 'ready', reply: { ...(raw as AntReply), charts: isObj(raw.charts) ? raw.charts : {} }, reason: null };
}

// ── words ────────────────────────────────────────────────────────────────────────────────────────────────────────
export function pct(x: number | null | undefined, dp = 1): string {
  return fin(x) ? `${x >= 0 ? '+' : ''}${(x * 100).toFixed(dp)}%` : 'n/a';
}
/** A value that is already a percent (dist_to_stop_pct, risk_pct_at_pivot). */
export function pctPts(x: number | null | undefined, dp = 1): string {
  return fin(x) ? `${x.toFixed(dp)}%` : 'n/a';
}
export function px(x: number | null | undefined): string {
  return fin(x) ? (pxText(x) ?? String(x)) : 'n/a';
}
export function dollars(x: number | null | undefined): string {
  if (!fin(x)) return 'n/a';
  if (x >= 1e9) return `$${(x / 1e9).toFixed(1)}B`;
  if (x >= 1e6) return `$${(x / 1e6).toFixed(0)}M`;
  return `$${Math.round(x).toLocaleString('en-US')}`;
}

/** "House market state: correction" — the house read by name (spec §3.1 #1). */
export function houseMarketLine(m: { state: string; reason?: string | null } | null | undefined): string {
  if (!m) return 'House market state: not read';
  if (m.state === 'correction') return 'House market state: correction';
  if (m.state === 'not_correction') return 'House market state: no correction';
  return `House market state: ${m.reason || 'unknown'}`;
}
/** "SPY vs bill: risk-on" — the served words; unknown never reads as risk-on. */
export function spyBillLine(s: { state: string; text?: string; reason?: string | null } | null | undefined): string {
  if (!s) return 'SPY vs bill not known';
  if (s.state === 'risk_on') return s.text || 'SPY vs bill: risk-on';
  if (s.state === 'defensive') return s.text || 'SPY below the bill';
  return `SPY vs bill not known${s.reason ? ` (${s.reason})` : ''}`;
}

export const GATE_WORDS: Record<string, string> = {
  industry: 'industry ETF in trend',
  momentum: '12-1 above bill and SPY',
  eligibility: 'eligible',
  structure: 'SST structure Ready',
  house_market: 'house market',
  spy_vs_bill: 'SPY vs bill',
  deal_check: 'deal checked',
};
export const OUTCOME_WORDS: Record<string, string> = {
  card: 'card',
  blocked_by_market: 'blocked only by the market',
  needs_deal_check: 'needs a deal check',
  blocked: 'blocked',
};

/** "XBI in trend since 11-30" style words for an ETF state (served dates only). */
export function inTrendWords(state: string | null | undefined, since: string | null | undefined, oob?: boolean | null): string {
  if (state !== 'active') return state ? state.replace('_', ' ') : 'state unknown';
  return since ? `in trend since ${oob ? 'on or before ' : ''}${since}` : 'in trend (date unknown)';
}

/** The ETF chart header's words for its served `stop` (= the channel's `stop_next_session`). */
export const ETF_HEADER_STOP_WORDS = 'stop next session';

/** One line under the chart's title: status · first confirmed · stop · distance to stop · 12-1 (his 12-25 list). */
export function chartHeaderLine(ch: AntChart): string {
  const h = ch.header || {};
  if (ch.role === 'stock') {
    const parts = [
      `${h.status === 'buy_ready' ? 'Buy-ready' : h.status === 'ready' ? 'Ready' : (h.status || 'state unknown')}`,
      `SST stop ${px(h.stop)} (${pctPts(h.dist_to_stop_pct)} below close)`,
      `12-1 ${pct(h.mom_12_1)}`,
      `channel ${inTrendWords(h.channel_status, h.first_confirmed, h.first_confirmed_on_or_before)}`,
    ];
    if (h.channel_status === 'active' && fin(h.channel_stop)) {
      parts.push(`${ANT_CHANNEL_STOP_NAME}: ${px(h.channel_stop)}`);
    }
    return parts.join(' · ');
  }
  const parts = [(h.status || 'state unknown').toUpperCase(), inTrendWords(h.status, h.first_confirmed, h.first_confirmed_on_or_before)];
  /* P5 2026-12-25: the ETF header's stop is the served `stop_next_session` — "stop next session", so it is never read
   * as the step line's in-force stop of the last bar. */
  if (h.status === 'active') parts.push(`${ETF_HEADER_STOP_WORDS} ${px(h.stop)} (${pctPts(h.dist_to_stop_pct)} below close)`);
  parts.push(`12-1 ${pct(h.mom_12_1)}`);
  return parts.join(' · ');
}

// ── the chart tile ───────────────────────────────────────────────────────────────────────────────────────────────
/** The served series keys this rule draws, with their engine tone and right-edge label. Look values (colour family),
 *  MINE: existing tones only, no new colour. The Keltner lower edge is NOT the stop: a different colour from the stop,
 *  and the legend says so. */
export const ANT_SERIES: Record<string, { tone: CmLineTone; label: string; swatch: string }> = {
  ema20: { tone: 'sma50', label: 'EMA20', swatch: 'var(--cm-vcp, #2563eb)' },
  keltner_up: { tone: 'keltner', label: 'KC up', swatch: 'var(--cm-amberlt, #f59e0b)' },
  keltner_lo: { tone: 'keltner', label: 'KC lo', swatch: 'var(--cm-amberlt, #f59e0b)' },
  donchian_up: { tone: 'fib', label: 'DC20 hi', swatch: 'var(--cm-teal, #14b8a6)' },
  donchian_dn40: { tone: 'meanrev', label: 'DC40 lo', swatch: 'var(--cm-slate, #64748b)' },
  stop: { tone: 'stop', label: 'stop', swatch: 'var(--negative, #ef4444)' },
  /** A stock's channel stop: display only, so NOT the trade stop's red (that is SST's level). An existing tone whose
   *  colour no other line on this chart uses (violet); a look value, MINE. */
  channel_stop: { tone: 'amd', label: 'ch stop', swatch: 'var(--cm-violet, #8b5cf6)' },
};
/** Curve looks (his 12-25 list, the preview): the Keltner band shaded between its served edges, the Donchian 20 upper
 *  dashed, both stops stepped. ANT_DASH is a LOOK value, MINE (the preview's 5 3 dash). */
export const ANT_DASH = '5,3';
export const ANT_STEP_KEYS = new Set(['stop', 'channel_stop']);
export const ANT_DASH_KEYS = new Set(['donchian_up']);
export const ENTRY_MARK = '▲';
export const EXIT_MARK = '▼';
/** A stock chart's channel exit (served `display` = "channel, display only") is tagged "▼ ch", the same "ch" as the
 *  channel stop's right-edge label; the served legend spells the words out. A short tag: five exits in 12 months must
 *  stay readable at 430 px (a tag's width grows with its text). */
export const EXIT_CHANNEL_TAG = 'ch';
export const exitLabel = (m: { display?: string }): string => (m.display ? `${EXIT_MARK} ${EXIT_CHANNEL_TAG}` : EXIT_MARK);

function goodBar(b: unknown): b is AntChartBar & { d: string; o: number; h: number; l: number; c: number } {
  return isObj(b) && typeof b.d === 'string' && fin(b.o) && fin(b.h) && fin(b.l) && fin(b.c);
}

/** The tile the shared chart engine draws, or null when nothing can be drawn. Pure; never mutates `ch`.
 *  - bars: the served closed daily bars (a bar with a missing o/h/l/c is dropped; every curve is read from the SAME
 *    kept bars, so nothing shifts);
 *  - curves: only the keys in the served `lines` list that this file knows; a stop (`stop`, or a stock's
 *    `channel_stop`) only on bars with `in_trend` true (a gap elsewhere, never joined through), drawn as a step; the
 *    Keltner upper carries `fillTo` = the served lower edge (shaded only where both are served); Donchian 20 dashed;
 *  - markers: entry ▲ under the bar, exit ▼ over it (the engine's buy / sell tags), joined by date; a stock's exit
 *    (served "channel, display only") is tagged "▼ ch";
 *  - lines: on a stock, SST's pivot and structural stop from the served `levels`; none on an ETF;
 *  - ema_overlay: the served EMA 9 / 21 / 50 on the SAME kept bars, beside `curves`, never in it. */
export function antChartTile(ch: AntChart | null | undefined): CmTile | null {
  if (!isObj(ch) || !Array.isArray(ch.bars)) return null;
  const at = ch.bars.flatMap((b, i) => (goodBar(b) ? [i] : []));
  const kept = ch.bars.filter(goodBar);
  if (!kept.length) return null;
  const emas = alignEmaOverlay(ch.ema_overlay, ch.bars.length, at);
  const bars: CmBar[] = kept.map((b) => ({ t: b.d, o: b.o, h: b.h, l: b.l, c: b.c, v: fin(b.v) && b.v >= 0 ? b.v : 0 }));
  const lineKeys = Array.isArray(ch.lines) ? ch.lines : [];
  const series = (key: string) => kept.map((b) => {
    const v = (b as Record<string, unknown>)[key];
    if (ANT_STEP_KEYS.has(key) && b.in_trend !== true) return null;
    return fin(v) ? v : null;
  });
  const curves: CmCurve[] = [];
  for (const key of lineKeys) {
    const spec = ANT_SERIES[key];
    if (!spec) continue;
    if (key === 'stop' && ch.role === 'stock') continue;      // a stock's stop is SST's level; the channel's is channel_stop
    const values = series(key);
    if (!values.some((v) => v != null)) continue;
    const curve: CmCurve = { tone: spec.tone, label: spec.label, values };
    if (key === 'keltner_up' && lineKeys.includes('keltner_lo')) curve.fillTo = series('keltner_lo');
    if (ANT_DASH_KEYS.has(key)) curve.dash = ANT_DASH;
    if (ANT_STEP_KEYS.has(key)) curve.step = true;
    curves.push(curve);
  }
  const dates = new Set(bars.map((b) => b.t));
  const markers: CmMarker[] = [];
  for (const m of Array.isArray(ch.markers) ? ch.markers : []) {
    if (!isObj(m) || typeof m.date !== 'string' || !dates.has(m.date)) continue;
    if (m.kind === 'entry') markers.push({ date: m.date, kind: 'buy', label: ENTRY_MARK });
    else if (m.kind === 'exit') markers.push({ date: m.date, kind: 'sell', label: exitLabel(m) });
  }
  const lines: CmLine[] = [];
  if (ch.role === 'stock') {
    const lv = isObj(ch.levels) ? ch.levels : {};
    if (fin(lv.pivot) && lv.pivot > 0) lines.push({ price: lv.pivot, label: `PIVOT ${px(lv.pivot)}`, tone: 'buy' });
    if (fin(lv.stop) && lv.stop > 0) lines.push({ price: lv.stop, label: `SST STOP ${px(lv.stop)}`, tone: 'stop' });
  }
  return { symbol: String(ch.symbol || ''), href: '', bars, bands: [], lines, curves, markers, stats: [], why: '',
    ...(emas ? { ema_overlay: emas } : {}) };
}

/** The one name of a stock's channel stop wherever it is drawn beside SST's trade stop (header, both legends; package E
 *  2026-12-25). The server's own legend opens with an older spelling (build.CHANNEL_STOP_LEGEND_NAME): it is replaced,
 *  never doubled. A served text that opens with neither gets the name in front. */
export const ANT_CHANNEL_STOP_NAME = 'channel stop, display only';
const SERVED_CHANNEL_STOP_NAME = 'channel stop (display only)';
export function channelStopLegend(served: string): string {
  if (served.startsWith(ANT_CHANNEL_STOP_NAME)) return served;
  if (served.startsWith(SERVED_CHANNEL_STOP_NAME)) return ANT_CHANNEL_STOP_NAME + served.slice(SERVED_CHANNEL_STOP_NAME.length);
  return `${ANT_CHANNEL_STOP_NAME}: ${served}`;
}

/** The legend under a chart: one entry per drawn series, in the served words, then the markers. The served legend
 *  already names the lower Keltner edge "display only, NOT the stop"; on a stock the channel stop says "channel,
 *  display only" and SST's structural stop (a level) has its own served entry. */
export function antLegend(ch: AntChart | null | undefined): { key: string; text: string; swatch: string }[] {
  if (!isObj(ch)) return [];
  const leg = isObj(ch.legend) ? ch.legend : {};
  const out: { key: string; text: string; swatch: string }[] = [];
  for (const key of Array.isArray(ch.lines) ? ch.lines : []) {
    const spec = ANT_SERIES[key];
    if (!spec || typeof leg[key] !== 'string') continue;
    out.push({ key, text: key === 'channel_stop' ? channelStopLegend(leg[key]) : leg[key], swatch: spec.swatch });
  }
  if (ch.role === 'stock' && typeof leg.sst_stop === 'string') out.push({ key: 'sst_stop', text: leg.sst_stop, swatch: ANT_SERIES.stop.swatch });
  if (typeof leg.markers === 'string') out.push({ key: 'markers', text: `${ENTRY_MARK} / ${EXIT_MARK} ${leg.markers}`, swatch: 'transparent' });
  out.push({ key: 'frame', text: 'closed daily bars, 12 months (the paper reads daily closes); volume below', swatch: 'transparent' });
  return out;
}

/** Card line 1 from the served fields (the symbol is a link): must read as the served face[0]. */
export function cardTitleRest(c: AntCard): string {
  return ` · ${c.industry || 'industry unknown'} · ${c.state_label}`;
}

// ── trending funds (2026-12-25): a display-only list ─────────────────────────────────────────────────────────────────
/* `reply.funds`: funds in trend whose 12-1 beats SPY's, by theme, each theme's best fund first. No stock, card, gate or
 * fold reads it. A fund's chart is GET /sepa/antonacci/fund/{symbol}, asked ONLY when its row is tapped. */
export const ANT_FUND_WORDS = {
  title: 'Trending funds',
  only: 'Funds only. No card uses this list.',
  unverified: 'holdings not verified',
  none: 'No fund in trend beats SPY.',
  not_ranked: 'Not ranked',
  loading: 'Reading the chart…',
  error: 'The fund chart did not load.',
} as const;
export const ANT_STOCK_ERROR = 'The stock chart did not load.';
export const antonacciStockPath = (symbol: string): string => `${ANTONACCI_PATH}/stock/${encodeURIComponent(symbol)}`;
export const antonacciFundPath = (symbol: string): string => `${ANTONACCI_PATH}/fund/${encodeURIComponent(symbol)}`;

/** The served list, or null when the reply has none or it is not the right shape (the section is then not drawn). */
export function antFunds(reply: { funds?: unknown } | null | undefined): AntFunds | null {
  const f = reply?.funds;
  if (!isObj(f) || !Array.isArray(f.rows)) return null;
  return { ...(f as AntFunds), rows: f.rows.filter((r: unknown) => isObj(r) && typeof r.symbol === 'string' && typeof r.group === 'string') };
}

/** The rows by theme, in the served order (the server puts each theme's best fund first). Never re-ranked here. */
export function fundGroups(rows: AntFundRow[]): { group: string; name: string; lead: AntFundRow; more: AntFundRow[] }[] {
  const by = new Map<string, AntFundRow[]>();
  for (const r of rows) by.set(r.group, [...(by.get(r.group) ?? []), r]);
  return [...by.entries()].map(([group, rs]) => ({ group, name: rs[0].group_name || group, lead: rs[0], more: rs.slice(1) }));
}

/** One fund's line. "holdings not verified" unless the server says verified. */
export function fundLine(r: AntFundRow): string {
  return [
    r.symbol,
    r.scope,
    inTrendWords('active', r.trend_since, r.trend_since_on_or_before),
    `12-1 ${pct(r.mom_12_1)} vs SPY ${pct(r.spy_12_1)}`,
    `stop ${px(r.stop)} (${pctPts(r.dist_to_stop_pct)} away)`,
    ...(r.holdings === 'verified' ? [] : [ANT_FUND_WORDS.unverified]),
  ].join(' · ');
}

export type AntFundParsed =
  | { phase: 'idle' | 'loading' | 'off'; chart: null; text: null }
  | { phase: 'error' | 'none'; chart: null; text: string }
  | { phase: 'ready'; chart: AntChart; text: null };

/** A lazy chart reply (one fund's, one Top 10 stock's), or a named failure. A refusal (`not_in_list`, `no_chart`) is the served sentence. */
export function parseAntFund(raw: unknown): AntFundParsed {
  if (!isObj(raw)) return { phase: 'error', chart: null, text: ANT_PARSE_ERROR };
  if (raw.state === 'off') return { phase: 'off', chart: null, text: null };
  if (raw.state === 'error') return { phase: 'error', chart: null, text: typeof raw.reason === 'string' && raw.reason ? raw.reason : 'the build failed' };
  if (raw.state === 'not_in_list' || raw.state === 'no_chart') {
    return { phase: 'none', chart: null, text: typeof raw.text === 'string' && raw.text ? raw.text : 'No chart.' };
  }
  if (raw.state !== 'ready' || !isObj(raw.chart) || !Array.isArray(raw.chart.bars)) return { phase: 'error', chart: null, text: ANT_PARSE_ERROR };
  return { phase: 'ready', chart: raw.chart as AntChart, text: null };
}

// ── the timing tab (P5 2026-12-25; his pick "Strategy frame + timing tab") ───────────────────────────────────────────
/* A swing card's second tab: GET /sepa/antonacci/timing/{symbol}, asked ONLY when the tab opens. One session of 5-minute
 * bars from 04:00 ET for TIMING ONLY. The levels drawn on it are the DAILY card's own (its tile's PIVOT / SST STOP lines,
 * the same objects, and the value its channel-stop step line ends on), labelled as copied from the daily (swing) frame: the 5-minute chart
 * makes no signal, no level and no stop. No bars = a plain sentence, never an empty chart. */
export const ANTONACCI_TIMING_PATH = '/sepa/antonacci/timing';
/** Refix 2026-12-25: `industryFilter` (the board's filter as the card was shown) rides the query only when on, the same
 *  as the board's own path, so a card shown with the filter on finds its own timing. */
export const antonacciTimingPath = (symbol: string, opts?: { industryFilter?: boolean }): string =>
  `${ANTONACCI_TIMING_PATH}/${encodeURIComponent(symbol)}${opts?.industryFilter ? '?industry_filter=true' : ''}`;
export const ANT_TIMING_WORDS = {
  tab_daily: 'Daily channel',
  tab_timing: 'Timing (5-min)',
  loading: 'Reading 5-minute bars…',
  only: 'Timing only: 5-minute bars from 04:00 ET. The pivot and stops are the daily (swing) frame\'s, copied; this '
    + 'chart makes no signal, no level and no stop.',
  copied: 'copied from the daily (swing) frame',
  moved: 'The daily levels changed since this page loaded; the lines drawn are this page\'s. Reload for the new ones.',
  error: 'The timing chart did not load — this is an error, not "no bars".',
  off: 'Antonacci is switched off on the server.',
} as const;
/** Bar size of the timing tab, in minutes (the served `frame_min`; this is only the fallback when it is missing). */
export const ANT_TIMING_MIN = 5;

export type AntTimingLevels = {
  pivot?: number | null; stop?: number | null; stop_source?: string | null; state?: string | null;
  channel_stop?: number | null; channel_stop_label?: string | null; channel_status?: string | null;
  channel_stop_role?: string | null;
};
export type AntTimingReply = {
  state: 'ready'; symbol: string; frame: string; session: string; from_et?: string; frame_min?: number;
  bars: CmBar[]; axis?: CmAxis | null; levels: AntTimingLevels; levels_source?: string;
  words?: string; daily_as_of?: string | null;
  /** EMA 9 / 21 / 50 of these 5-minute bars, warmed on the prior session by the server; one value per bar. */
  ema_overlay?: CmCurve[] | null;
};
export type AntTimingParsed =
  | { phase: 'idle' | 'loading' | 'off'; reply: null; text: null }
  | { phase: 'error'; reply: null; text: string }
  | { phase: 'none'; reply: null; text: string }
  | { phase: 'ready'; reply: AntTimingReply; text: null };

/** The timing reply, or a named failure. `not_a_card` / `no_bars` are the served plain sentence (phase `none`); a
 *  reply that says `ready` with no drawable bar is `none` too (never an empty chart). */
export function parseAntTiming(raw: unknown): AntTimingParsed {
  if (!isObj(raw)) return { phase: 'error', reply: null, text: ANT_PARSE_ERROR };
  if (raw.state === 'off') return { phase: 'off', reply: null, text: null };
  if (raw.state === 'error') return { phase: 'error', reply: null, text: typeof raw.reason === 'string' && raw.reason ? raw.reason : 'the build failed' };
  if (raw.state === 'not_a_card' || raw.state === 'no_bars') {
    return { phase: 'none', reply: null, text: typeof raw.text === 'string' && raw.text ? raw.text : 'No 5-minute bars. No timing chart.' };
  }
  if (raw.state !== 'ready' || !Array.isArray(raw.bars) || !isObj(raw.levels)) return { phase: 'error', reply: null, text: ANT_PARSE_ERROR };
  const good = (b: unknown) => isObj(b) && typeof b.t === 'string' && fin(b.o) && fin(b.h) && fin(b.l) && fin(b.c);
  const bars = raw.bars.filter(good);
  const emas = alignEmaOverlay(raw.ema_overlay, raw.bars.length, raw.bars.flatMap((b: unknown, i: number) => (good(b) ? [i] : [])));
  if (!bars.length) return { phase: 'none', reply: null, text: timingNoBarsText(String(raw.symbol || ''), raw.session) };
  return { phase: 'ready', reply: { ...(raw as AntTimingReply), bars, ema_overlay: emas }, text: null };
}

/** Refix 2026-12-25: the no-bars sentence names the session the tab shows and says the cache holds no bars for it (the
 *  server's build.NO_BARS_TEXT words); never an empty chart. */
export function timingNoBarsText(symbol: string, session: unknown): string {
  return typeof session === 'string' && session
    ? `The 5-minute cache holds no bars for ${symbol} on ${session} (for example a holiday, or before 04:00 ET). No timing chart.`
    : `No 5-minute bars on file for ${symbol}. No timing chart.`;
}

/** The value the daily chart's violet channel-stop step line ENDS on: the last value of the daily tile's own
 *  `channel_stop` curve (drawn only on in-trend bars), or null when the step is not in force on the last bar. Refix
 *  2026-12-25: it was the header's `channel_stop` = stop_next_session = max(stop, lower[T]), while the step's last value
 *  is max(stop, lower[T-1]); the timing tab now draws exactly the daily line. Read from the tile, never computed. */
export function dailyChannelStop(daily: AntChart | null | undefined): number | null {
  const tile = antChartTile(daily);
  const curve = (tile?.curves ?? []).find((c) => c.label === ANT_SERIES.channel_stop.label && c.tone === ANT_SERIES.channel_stop.tone);
  const last = curve && curve.values.length ? curve.values[curve.values.length - 1] : null;
  return fin(last) ? last : null;
}

/** The lines the timing tab draws: the daily tile's own PIVOT / SST STOP lines (same price, label and tone) and the
 *  daily chart's in-force channel stop (`dailyChannelStop`: violet, "channel stop, display only" in the legend). Copied,
 *  never computed. */
export function antTimingLines(daily: AntChart | null | undefined): CmLine[] {
  const base = antChartTile(daily);
  const out: CmLine[] = base ? base.lines.map((l) => ({ ...l })) : [];
  const cs = dailyChannelStop(daily);
  if (cs != null) out.push({ price: cs, label: `CH STOP ${px(cs)}`, tone: ANT_SERIES.channel_stop.tone });
  return out;
}

/** True when the served timing levels are the daily chart's (pivot, SST stop, channel stop as drawn). */
export function timingLevelsMatch(lv: AntTimingLevels | null | undefined, daily: AntChart | null | undefined): boolean {
  if (!isObj(lv) || !isObj(daily)) return false;
  const d = isObj(daily.levels) ? daily.levels : {};
  const same = (a: unknown, b: unknown) => (fin(a) ? a : null) === (fin(b) ? b : null);
  const servedCs = fin(lv.channel_stop) ? lv.channel_stop : null;
  return same(lv.pivot, d.pivot) && same(lv.stop, d.stop) && same(servedCs, dailyChannelStop(daily));
}

/** The tile the shared engine draws on the timing tab: the served 5-minute bars, NO curve of the rule, NO marker, the daily
 *  lines, and the served EMA 9 / 21 / 50 of these bars beside them. */
export function antTimingTile(t: AntTimingReply | null | undefined, daily: AntChart | null | undefined): CmTile | null {
  if (!isObj(t) || !Array.isArray(t.bars) || !t.bars.length) return null;
  const bars: CmBar[] = t.bars.map((b) => ({ t: b.t, o: b.o, h: b.h, l: b.l, c: b.c, v: fin(b.v) && b.v >= 0 ? b.v : 0,
    ...(typeof b.s === 'string' ? { s: b.s } : {}) }));
  const emas = alignEmaOverlay(t.ema_overlay, bars.length);
  return { symbol: String(t.symbol || ''), href: '', bars, bands: [], lines: antTimingLines(daily), curves: [], markers: [],
    stats: [], why: '', ...(emas ? { ema_overlay: emas } : {}) };
}

/** The timing tab's legend: one entry per copied level, each saying where it came from. */
export function antTimingLegend(daily: AntChart | null | undefined): { key: string; text: string; swatch: string }[] {
  const lv = isObj(daily) && isObj(daily.levels) ? daily.levels : {};
  const out: { key: string; text: string; swatch: string }[] = [];
  if (fin(lv.pivot) && lv.pivot > 0) out.push({ key: 'pivot', text: `pivot ${px(lv.pivot)}, ${ANT_TIMING_WORDS.copied}`, swatch: toneColor('buy') });
  if (fin(lv.stop) && lv.stop > 0) out.push({ key: 'sst_stop', text: `SEPA Short Term structural stop ${px(lv.stop)} (the trade stop), ${ANT_TIMING_WORDS.copied}`, swatch: toneColor('stop') });
  const cs = dailyChannelStop(daily);
  if (cs != null) out.push({ key: 'channel_stop', text: `${ANT_CHANNEL_STOP_NAME}: ${px(cs)}, ${ANT_TIMING_WORDS.copied}`, swatch: toneColor(ANT_SERIES.channel_stop.tone) });
  out.push({ key: 'frame', text: 'closed 5-minute bars from 04:00 ET, one session; timing only', swatch: 'transparent' });
  return out;
}
