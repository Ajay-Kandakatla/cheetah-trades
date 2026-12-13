/* 🇸🇪 Qullamaggie tab — types + pure formatters (2026-12-13, qulla spec §3.8, WP-4).
 *
 * Ajay 2026-12-13: "https://www.youtube.com/watch?v=HcvYyQx2rfQ Once done can you implement Quallmaggies strategy please"
 * · "I need his setup with scanners and watch list and find stocks like he does and find other pages where his
 * strategies are mentioned".
 *
 * 🔴 OUTSIDE Gajjala's playbook. Display only — no alert, no lane, no order. The payload is served by
 * backend chart_maps/qulla_tab.py (GET /chart-maps/qullamaggie, spec §3.6); every rule number, floor, count, sentence
 * and source on the tab comes from it. This module types NO threshold: the list header reads `payload.thresholds`
 * (PRICE_MIN, DVOL_MIN, ADR_MIN_PCT, …) and the counts read the served `filtered` / `ranked` / `count`.
 * Every formatter returns "—" for a missing or non-finite value, never "NaN" / "null" / "undefined" / "Infinity". */

export const QL_PATH = '/chart-maps/qullamaggie';

/** A watchlist card's chart height in px (layout, not a rule). */
export const QL_TILE_HEIGHT = 190;

/** The section switch, in its order (spec §3.8 item 3); default `watch`. */
export const QL_SECTIONS = ['watch', 'g1', 'g3', 'g6', 'ep', 'p5_up', 'p5_down'] as const;
export type QlSection = (typeof QL_SECTIONS)[number];

/** The switch words (spec §3.8 item 3). Lookback words only — the session counts are served in `thresholds`. */
export const QL_SECTION_LABEL: Record<QlSection, string> = {
  watch: 'Watchlist', g1: '1M', g3: '3M', g6: '6M', ep: 'EP', p5_up: '5d ↑', p5_down: '5d ↓',
};

/** The five sub-rules' card words, keyed by the served rule key (backend qulla_rules.RULE_KEYS). */
export const QL_RULE_WORD: Record<string, string> = {
  leg: 'Prior move', base: 'Base', higher_lows: 'Higher lows', tightening: 'Tightening', surfing: 'Surfing the MAs',
};

/** What each source tag means (backend qulla_rules TAGS; report tag set). */
export const QL_TAG_MEANING: Record<string, string> = {
  STATED: 'his own words (blog / FAQ)',
  'STATED-T': 'his own words (stream transcript)',
  SECONDARY: 'second-hand (interview notes, book, scan summary)',
  VENDOR: 'a vendor preset — not his',
  INFERRED: 'ours — a number he never gave',
  ENGINEERING: 'ours — storage, not a rule',
};

export type QlTag = 'STATED' | 'STATED-T' | 'SECONDARY' | 'VENDOR' | 'INFERRED' | 'ENGINEERING' | string;

export type QlRuleLine = { text: string; tag?: QlTag | null; url?: string | null };
export type QlPlanLine = QlRuleLine;

export type QlSource = { key?: string; label: string; url?: string | null; kind?: string | null; reliability?: string | null };

export type QlListRow = {
  symbol: string; name?: string | null; close?: number | null; gain_pct?: number | null; rank_pct?: number | null;
  adr_pct?: number | null; dollar_vol?: number | null; in_lists?: string[]; rules_met?: number | null; must?: boolean | null;
};

export type QlListFiltered = { price?: number; unknown?: number; dollar_vol?: number; adr?: number };

export type QlList = {
  key: string; label?: string | null; lookback?: number | null; top_pct?: number | null; ranked?: number | null;
  count?: number | null; over_cap?: boolean | null; cap?: number | null; over_cap_line?: string | null;
  filtered?: QlListFiltered | null; candidates?: number | null; rows: QlListRow[]; empty?: string | null;
};

export type QlRuleRead = { ok?: boolean | null; tag?: QlTag | null; url?: string | null; [k: string]: unknown };

export type QlWatchRow = {
  symbol: string; name?: string | null; as_of?: string | null; close?: number | null; rules_met?: number | null;
  rules?: Record<string, QlRuleRead> | null;
  vol_dry?: { ratio?: number | null; met?: boolean | null; tag?: QlTag | null } | null;
  pivot?: number | null; base_low?: number | null; depth_pct?: number | null; adr_pct?: number | null;
  sma10?: number | null; sma20?: number | null; sma50?: number | null; ceiling?: number | null; stop_floor?: number | null;
  earnings?: { date?: string | null; days_to?: number | null; soon?: boolean | null } | null;
  flags?: string[]; plan?: QlPlanLine[]; in_lists?: string[];
};

export type QlP5Row = {
  symbol: string; name?: string | null; close?: number | null; g5_pct?: number | null; streak?: number | null;
  streak_move_pct?: number | null; cap?: number | null; size_met?: boolean | null; drop_met?: boolean | null; tags?: string[];
};

export type QlP5List = {
  label?: string | null; count?: number | null; filtered?: Record<string, number> | null; cap_unknown?: number | null;
  rows: QlP5Row[]; empty?: string | null;
};

export type QlEpRow = {
  symbol: string; name?: string | null; gap_pct?: number | null; last?: number | null; prev_close?: number | null;
  last_trade_et?: string | null; pm_shares?: number | null; adv_shares?: number | null; pm_vol_x?: number | null;
  pace_x?: number | null; pace_minutes?: number | null; full_by?: boolean | null; adr_pct?: number | null;
  stop_cap_pct?: number | null; stop_floor?: number | null; dollar_vol?: number | null; g3_pct?: number | null;
  g6_pct?: number | null; prior_gaps?: string[]; sales_yoy_pct?: number | null; sales_read?: string | null;
  catalyst?: { kind?: string | null; date?: string | null; text?: string | null; url?: string | null } | null;
  catalyst_count?: number | null; earnings_today?: boolean | null; plan?: QlPlanLine[];
};

export type QlEp = {
  date?: string | null; pass?: string | null; built_at?: string | null; all_gappers?: number | null; count?: number | null;
  filtered?: { no_print?: number; type?: number; price?: number; no_bars?: number } | null; rows: QlEpRow[];
  empty?: string | null;
};

export type QlMarket = {
  symbol?: string | null; as_of?: string | null; close?: number | null; sma_fast?: number | null; sma_slow?: number | null;
  above?: boolean | null; rising_fast?: boolean | null; rising_slow?: boolean | null; momentum?: boolean | null;
  line?: string | null; tag?: QlTag | null;
};

export type QlLines = {
  honesty?: string | null; display_only?: string | null; rules?: QlRuleLine[]; sources?: QlSource[];
  data?: string[]; measured?: string[];
};

export type QlPayload = {
  status: 'ready' | 'empty' | 'error';
  reason?: string | null;
  tab?: string;
  label?: string;
  display_only?: boolean;
  headline?: string | null;
  verdict?: Record<string, { word?: string; lines?: string[] }> | null;
  as_of?: string | null;
  expected_as_of?: string | null;
  stale?: boolean;
  built_at?: string | null;
  ep_date?: string | null;
  ep_pass?: 'pre' | 'pace' | null;
  /** Served only when `ep` is null — why there is no EP list yet (e.g. before the 09:20 premarket pass). */
  ep_empty?: string | null;
  market?: QlMarket | null;
  lists?: QlList[];
  watchlist?: { count?: number | null; rules_total?: number | null; rows: QlWatchRow[]; tiles?: unknown[]; tile_cap?: number | null; empty?: string | null } | null;
  p5?: { gainers?: QlP5List | null; losers?: QlP5List | null } | null;
  ep?: QlEp | null;
  counts?: Record<string, number> | null;
  store?: Record<string, unknown> | null;
  thresholds?: Record<string, unknown> | null;
  built_under?: Record<string, unknown> | null;
  lines?: QlLines | null;
  unread?: { symbol: string; state: string; reason?: string | null }[];
};

const DASH = '—';
export const qlFin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
export const qlStr = (v: unknown): v is string => typeof v === 'string' && v.length > 0;

/** A percent, 2 decimals by default; `plus` adds a "+" on a positive value. Missing / non-finite → "—". */
export function qlPct(v: unknown, plus = false, dp = 2): string {
  if (!qlFin(v)) return DASH;
  return `${plus && v > 0 ? '+' : ''}${v.toFixed(dp)}%`;
}

/** A price: 2 decimals at $1 and over, 4 below. Missing / non-finite → "—". */
export function qlPrice(v: unknown): string {
  if (!qlFin(v)) return DASH;
  return Math.abs(v) >= 1 ? v.toFixed(2) : v.toFixed(4);
}

/** Dollars in $K / $M / $B (one decimal under 100 of the unit, none from 100). Missing / non-finite → "—". */
export function qlDollars(v: unknown): string {
  if (!qlFin(v)) return DASH;
  const a = Math.abs(v);
  const sign = v < 0 ? '-' : '';
  const unit = (n: number, s: string) => `${sign}$${n >= 100 ? n.toFixed(0) : n.toFixed(1)}${s}`;
  if (a >= 1e9) return unit(a / 1e9, 'B');
  if (a >= 1e6) return unit(a / 1e6, 'M');
  if (a >= 1e3) return unit(a / 1e3, 'K');
  return `${sign}$${a.toFixed(0)}`;
}

/** A multiple: "1.35×". Missing / non-finite → "—". */
export function qlTimes(v: unknown): string {
  return qlFin(v) ? `${v.toFixed(2)}×` : DASH;
}

/** A whole count with thousands separators; missing → "—". */
export function qlInt(v: unknown): string {
  return qlFin(v) ? Math.round(v).toLocaleString('en-US') : DASH;
}

/** "rules met n/5" (HIS CALL #17 — a count of the five sub-rules, never his own ★ rating). */
export function qlRulesMet(n: unknown, total: unknown): string {
  return `rules met ${qlFin(n) ? Math.round(n) : DASH}/${qlFin(total) ? Math.round(total) : DASH}`;
}

/** The chip text of a source tag and its meaning, for a title: "STATED — his own words (blog / FAQ)". */
export function qlTagLabel(tag: unknown): string {
  if (!qlStr(tag)) return '';
  const m = QL_TAG_MEANING[tag];
  return m ? `${tag} — ${m}` : tag;
}

/** "HH:MM ET" from a served ET ISO stamp; null when unreadable. */
export function qlClockEt(iso: unknown): string | null {
  if (!qlStr(iso)) return null;
  const m = /T(\d{2}):(\d{2})/.exec(iso);
  return m ? `${m[1]}:${m[2]} ET` : null;
}

/** The served number of a threshold, or null. */
export function qlThreshold(th: unknown, key: string): number | null {
  if (!th || typeof th !== 'object') return null;
  const v = (th as Record<string, unknown>)[key];
  return qlFin(v) ? v : null;
}

/** The list header (spec §3.8 item 5): "n listed of N ranked · filtered: a under $1 · b unknown · c under $10.0M $vol ·
 *  d under 5% ADR". Every number is served — the floors come from `thresholds`; a missing floor reads "the … floor". */
export function qlListHeader(list: QlList, thresholds: unknown): string {
  const f = list.filtered || {};
  const price = qlThreshold(thresholds, 'PRICE_MIN');
  const dvol = qlThreshold(thresholds, 'DVOL_MIN');
  const adr = qlThreshold(thresholds, 'ADR_MIN_PCT');
  const parts = [
    `${qlInt(f.price)} under ${price !== null ? `$${qlPrice(price)}` : 'the price floor'}`,
    `${qlInt(f.unknown)} unknown`,
    `${qlInt(f.dollar_vol)} under ${dvol !== null ? `${qlDollars(dvol)} $vol` : 'the $-volume floor'}`,
    `${qlInt(f.adr)} under ${adr !== null ? `${adr}% ADR` : 'the ADR floor'}`,
  ];
  return `${qlInt(list.count)} listed of ${qlInt(list.ranked)} ranked · filtered: ${parts.join(' · ')}`;
}

/** The EP header: "n gappers · filtered: a no premarket print · b not a US common stock / ADR · c under $1 · d no daily bars". */
export function qlEpHeader(ep: QlEp, thresholds: unknown): string {
  const f = ep.filtered || {};
  const price = qlThreshold(thresholds, 'PRICE_MIN');
  const gap = qlThreshold(thresholds, 'EP_GAP_MIN_PCT');
  const parts = [
    `${qlInt(f.no_print)} no premarket print today`,
    `${qlInt(f.type)} not a US common stock or ADR`,
    `${qlInt(f.price)} under ${price !== null ? `$${qlPrice(price)}` : 'the price floor'}`,
    `${qlInt(f.no_bars)} no daily bars`,
  ];
  const head = gap !== null ? `gapping ${gap}%+` : 'gapping';
  return `${qlInt(ep.count)} listed of ${qlInt(ep.all_gappers)} ${head} · filtered: ${parts.join(' · ')}`;
}

/** The 5-day header: "filtered: a under $1 · b unknown · c under 40,000 shares · d under $1.5M $vol · e under 2.2% ADR". */
export function qlP5Header(p: QlP5List, thresholds: unknown): string {
  const f = (p.filtered || {}) as Record<string, unknown>;
  const price = qlThreshold(thresholds, 'BASE_PRICE_MIN');
  const shares = qlThreshold(thresholds, 'BASE_SHARES_MIN');
  const dvol = qlThreshold(thresholds, 'BASE_DVOL_MIN');
  const adr = qlThreshold(thresholds, 'BASE_ADR_MIN');
  const parts = [
    `${qlInt(f.price)} under ${price !== null ? `$${qlPrice(price)}` : 'the price floor'}`,
    `${qlInt(f.unknown)} unknown`,
    `${qlInt(f.shares)} under ${shares !== null ? `${qlInt(shares)} shares` : 'the share floor'}`,
    `${qlInt(f.dollar_vol)} under ${dvol !== null ? `${qlDollars(dvol)} $vol` : 'the $-volume floor'}`,
    `${qlInt(f.adr)} under ${adr !== null ? `${adr}% ADR` : 'the ADR floor'}`,
  ];
  return `filtered: ${parts.join(' · ')}`;
}

/** The section counts for the switch: watchlist.count, each list's count, ep.count, the two p5 counts (null = absent). */
export function qlSectionCounts(p: QlPayload): Record<QlSection, number | null> {
  const listCount = (k: string): number | null => {
    const l = (Array.isArray(p.lists) ? p.lists : []).find((x) => x && x.key === k);
    return l && qlFin(l.count) ? l.count : null;
  };
  const n = (v: unknown): number | null => (qlFin(v) ? v : null);
  return {
    watch: n(p.watchlist?.count),
    g1: listCount('g1'),
    g3: listCount('g3'),
    g6: listCount('g6'),
    ep: n(p.ep?.count),
    p5_up: n(p.p5?.gainers?.count),
    p5_down: n(p.p5?.losers?.count),
  };
}

/** The rule keys in their served order: `thresholds.RULE_KEYS` when served, else the row's own key order. */
export function qlRuleKeys(thresholds: unknown, rules: unknown): string[] {
  const served = thresholds && typeof thresholds === 'object' ? (thresholds as Record<string, unknown>).RULE_KEYS : null;
  if (Array.isArray(served) && served.every(qlStr)) return served as string[];
  return rules && typeof rules === 'object' ? Object.keys(rules as object) : [];
}

/** ✓ / ✗ / ? for a rule's served `ok` (true / false / anything else = unknown, never counted). */
export function qlOkGlyph(ok: unknown): '✓' | '✗' | '?' {
  return ok === true ? '✓' : ok === false ? '✗' : '?';
}
