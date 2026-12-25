/* 📐 SEPA Short Term — the screen's words, types and pure helpers (spec sepa_short_term v2.1 §1, §2, §3, §7 WP-5).
 *
 * Research only. Unmeasured. Not the strict 8/8 list. The page reads three routes (GET /sepa/short-term, /rules,
 * /deals) and draws what they serve. NO rule number and NO rule text lives in this file: every pivot, stop, cut,
 * count line, banner, reason and label is served (backend sepa/short_term/rules.py is the one definitions module).
 * The words here are screen chrome only. A row never offers an order or an alert, and a Ready row never says Buy-ready.
 * Each ticker opens the strict list's own SEPA detail page [his ask 2026-12-24: "for short term tab can you add SEPA
 * detail navigation for the tickers please"] — `sstDetailHref`, the one place that route is built here.
 */

import { ANTONACCI_TITLE } from './antonacci';

// ── routes and keys ─────────────────────────────────────────────────────────────────────────────────────────────
export const SST_PATH = '/sepa/short-term';
export const SST_RULES_PATH = '/sepa/short-term/rules';
export const SST_DEALS_PATH = '/sepa/short-term/deals';
/** `/sepa?view=short_term` — the strict view stays the default. */
export const SST_VIEW_PARAM = 'view';
export const SST_VIEW = 'short_term';
/** Visibility switches, remembered in this browser only (spec §2). */
export const SST_FILTERS_KEY = 'sepa_short_term_filters_v1';
export const SST_FEATURE_ID = 'sepa-short-term-2026-12-24';

/** `/sepa?view=antonacci` — the third view (spec antonacci 2026-12-24 §3, WP-K). It exists only while the server says the
 *  Antonacci switch is on (GET /sepa/antonacci answers anything but `{"state":"off"}`); off, the value is the strict
 *  default and the switch keeps today's two buttons. */
export const ANT_VIEW = 'antonacci';

export type SepaView = 'strict' | 'short_term' | 'antonacci';
export function sepaViewOf(v: string | null | undefined, antonacciOn = false): SepaView {
  if (v === SST_VIEW) return 'short_term';
  if (v === ANT_VIEW && antonacciOn) return 'antonacci';
  return 'strict';
}
/** The buttons of the switch, in order. Off = today's two, exactly. */
export function sepaViews(antonacciOn = false): SepaView[] {
  return antonacciOn ? ['strict', 'short_term', 'antonacci'] : ['strict', 'short_term'];
}
/** The served answer of GET /sepa/antonacci read as the switch: on only for an object whose `state` is a string other
 *  than "off" (a served build error is still "on": the tab shows that error). Anything else (a failed read, a non-2xx,
 *  a non-object, no state) is OFF, so a broken read keeps today's page. */
export function antonacciServedOn(raw: unknown): boolean {
  if (raw == null || typeof raw !== 'object' || Array.isArray(raw)) return false;
  const st = (raw as Record<string, unknown>).state;
  return typeof st === 'string' && st !== '' && st !== 'off';
}

// ── screen words (chrome, not rules) ───────────────────────────────────────────────────────────────────────────
export const VIEW_WORDS: Record<SepaView, string> = { strict: 'Strict 8/8', short_term: 'SEPA Short Term', antonacci: ANTONACCI_TITLE };

// ── the ticker → the SEPA detail page ──────────────────────────────────────────────────────────────────────────
/** The SAME detail the strict 8/8 list opens (pages/Sepa.tsx `openSymbol`, SepaCandidateCard's symbol link):
 * `/sepa/:symbol` → pages/SepaCandidate.tsx. No new page. */
export function sstDetailHref(symbol: string): string {
  return `/sepa/${encodeURIComponent(symbol)}`;
}
/** Router state the detail page reads for "← Back to SEPA Short Term" (lib/navSource.resolveBack: state wins). */
export const SST_DETAIL_BACK = { from: `/sepa?${SST_VIEW_PARAM}=${SST_VIEW}`, label: VIEW_WORDS.short_term } as const;
export const sstDetailLabel = (symbol: string) => `Open the SEPA detail for ${symbol}`;
export type RowState = 'buy_ready' | 'ready' | 'watch' | 'forming' | 'pool';
export const ROW_STATES: RowState[] = ['buy_ready', 'ready', 'watch', 'forming', 'pool'];
export const PATTERN_STATES: RowState[] = ['buy_ready', 'ready', 'watch', 'forming'];
export const ELIGIBLE: RowState[] = ['buy_ready', 'ready'];
export const STATE_WORDS: Record<RowState, string> = {
  buy_ready: 'Buy-ready · broke out',
  ready: 'Ready · trigger not hit',
  watch: 'Watch',
  forming: 'Forming',
  pool: 'Pool',
};
/** Printed on every Ready row. A Ready row never carries the words Buy-ready. */
export const READY_LINE = 'Trigger not hit';
export const NO_SETUP_YET = 'no setup yet';
export const SETUP_ROW_WORD = 'Setup row';
export const UNMEASURED_WORD = 'UNMEASURED';
export const NOT_CHECKED_WORD = 'not checked';
export const UNKNOWN_WORD = 'unknown';
export const LOAD_ERROR_WORDS = 'SEPA Short Term did not load — this is an error, not an empty list.';
export const WARMING_WORDS = 'Building the list in the background (closed bars only). It refreshes by itself.';
export const NO_SWITCH_WORDS = 'Risk at the entry, the deal record and the market state have no switch: they only cap rows at Watch.';
export const CHIP_NOTE = 'Chips re-sort the names listed at the opening values; a name listed only at other values is not in this reply.';
export const LOOKS_AT_WORDS = 'Closed bars only. An after-close list; it does not follow live prices. Nothing here writes, pushes or trades.';
/** The live Cheat / High Tight Flag tab text keeps what the tab does; this line points at the book version. */
export const APP_VERSION_NOTE = "This is the app's version. The book's is in SEPA Short Term.";

export const SWITCH_IDS = ['F1', 'F2', 'F3', 'F4', 'F5', 'S5W_NEW_ONLY'] as const;
export type SwitchId = typeof SWITCH_IDS[number];
export type Switches = Record<SwitchId, boolean>;
/** The rule each switch belongs to; its served title names the switch. */
export const SWITCH_RULE: Record<SwitchId, string> = {
  F1: 'SST-F1', F2: 'SST-F2', F3: 'SST-F3', F4: 'SST-F4', F5: 'SST-F5', S5W_NEW_ONLY: 'SST-S5W',
};
/** What turning the switch ON does. F2 / F4 rows are moved to Watch either way; their switch can only fold them. */
export const SWITCH_VERB: Record<SwitchId, string> = {
  F1: 'Hide', F2: 'Fold away', F3: 'Hide', F4: 'Fold away', F5: 'Hide', S5W_NEW_ONLY: 'Only names not already 8/8',
};

// ── served shapes (loose: the API is the source of truth) ─────────────────────────────────────────────────────
export type Cap = { code: string; text: string };
export type Cross = {
  state?: string | null; first_cross?: string | null; sessions_ago?: number | null; lost_since_on?: string | null;
  holds_failed_breakout?: Record<string, unknown> | null;
} | null;
/** An earlier break of the same rule that failed (backend `cross.read_all`). History only: it never sets the state. */
export type SstPrior = {
  rule?: string | null; pivot?: number | null; stop?: number | null; window_end?: string | null;
  first_cross?: string | null; outcome?: 'crossed_and_lost' | 'stopped' | string | null; failed_on?: string | null;
};
export type SstRow = {
  symbol: string;
  rule: string;
  rule_ref?: string;
  state: RowState;
  sub?: string | null;
  pivot?: number | null;
  stop?: number | null;
  close?: number | null;
  close_date?: string | null;
  last_close?: number | null;
  rs?: number | null;
  stage?: number | string | null;
  template?: { passed?: number | null; of?: number | null; fails?: string[]; reason?: string | null } | null;
  ext_pct?: number | null;
  ext_r?: number | null;
  stop_pct?: number | null;
  max_buy?: number | null;
  max_spread?: number | null;
  buy_above?: number | null;
  spread_status?: string | null;
  cross?: Cross;
  prior_breakouts?: SstPrior[] | null;
  facts?: Record<string, unknown>;
  reasons?: string[];
  tags?: string[];
  caps?: Cap[];
  also_in?: string[];
  market_only_block?: boolean;
  /** The state with ONLY the market cap lifted (backend `filters.cap`); read for the market-blocked list, never printed. */
  state_uncapped?: RowState | string | null;
  deal?: { status?: string; row_text?: string | null; evidence_url?: string | null; check?: string | null; kind?: string | null } | null;
  /** [his answer 4, 2026-12-24] Nobody checked this name for a deal: Watch, drawn in the "Needs a deal check" fold. */
  needs_deal_check?: boolean;
  // Broken Trend (section 5)
  section?: string | null;
  title?: string;
  text?: string;
  which?: string | null;
  W?: number;
  L?: number;
  by_chip?: Record<string, Record<string, string>> | null;
  not_a_setup?: string;
};
export type SstSection = {
  section: string;
  title: string;
  line?: string | null;
  rule_ids: string[];
  rules?: string[];
  legal_states: RowState[];
  buy_ready: SstRow[];
  ready: SstRow[];
  watch: SstRow[];
  forming: SstRow[];
  pool: SstRow[];
  count_line?: string;
  moved_to_watch?: Record<string, number>;
  market_only_n?: number;
  needs_deal_check_n?: number;
  total?: number;
  shown_n?: number;
};
export type SstRegime = { state: 'correction' | 'not_correction' | 'unknown'; banner: string | null; market_only_n?: number; source?: string };
export type SstReply = {
  state: 'ready';
  header: string;
  ruleset_version: string;
  rules_sha: string;
  as_of?: string | null;
  built_at?: string | null;
  regime: SstRegime;
  switches: Switches;
  default_switches: Switches;
  sections: SstSection[];
  counts?: Record<string, unknown>;
  detectors?: { present?: string[]; missing?: string[] } | null;
  deals_reviewed_at?: string | null;
  spread?: string | null;
  errors?: string[];
};
export type SstParam = { value: unknown; unit?: string | null; label: string; source?: SstSource | null; note?: string | null };
export type SstSource = { kind: string; page?: number | string | null; url?: string | null; at?: string | null; start?: string | null; end?: string | null; basis?: string | null; date?: string | null; phrase?: string | null; supports?: string | null; file?: string | null };
export type SstRule = {
  id: string; version: string; date?: string; section: string; title: string; text: string; status: string;
  sources?: SstSource[]; params: Record<string, SstParam>; entry?: string | null; invalidation?: string | null;
  notes?: string[]; applies_to?: string[] | null;
};
export type SstRules = { ruleset_version: string; effective?: string; rules_sha: string; rules: SstRule[] };
export type SstDealChip = { symbol: string; status: string; chip: string; url: string | null };

export type SstPhase = 'loading' | 'warming' | 'ready' | 'error';
export type SstParsed = { phase: SstPhase; reply: SstReply | null; reason: string | null; header: string | null };

const isObj = (x: unknown): x is Record<string, unknown> => !!x && typeof x === 'object' && !Array.isArray(x);
const num = (x: unknown): number | null => (typeof x === 'number' && Number.isFinite(x) ? x : null);

/** One reply of GET /sepa/short-term → ready | warming | error. Anything that does not parse is an error. */
export function parseShortTerm(raw: unknown): SstParsed {
  if (!isObj(raw)) return { phase: 'error', reply: null, reason: 'the reply did not parse', header: null };
  const header = typeof raw.header === 'string' ? raw.header : null;
  const reason = typeof raw.reason === 'string' ? raw.reason : null;
  if (raw.state === 'warming') return { phase: 'warming', reply: null, reason, header };
  if (raw.state !== 'ready' || !Array.isArray(raw.sections) || !isObj(raw.regime)) {
    return { phase: 'error', reply: null, reason: reason ?? (raw.state === 'error' ? 'the build failed' : 'the reply did not parse'), header };
  }
  for (const s of raw.sections as unknown[]) {
    if (!isObj(s) || !Array.isArray(s.legal_states)) return { phase: 'error', reply: null, reason: 'a section did not parse', header };
    for (const st of ROW_STATES) if (!Array.isArray(s[st])) return { phase: 'error', reply: null, reason: 'a section did not parse', header };
  }
  return { phase: 'ready', reply: raw as unknown as SstReply, reason: null, header };
}

export function parseRules(raw: unknown): SstRules | null {
  if (!isObj(raw) || !Array.isArray(raw.rules) || typeof raw.rules_sha !== 'string') return null;
  return raw as unknown as SstRules;
}

/** The strict-card chip, by symbol. Only records the API gives a chip text (pending cash deal; deal form on file). */
export function parseDeals(raw: unknown): Map<string, SstDealChip> {
  const out = new Map<string, SstDealChip>();
  if (!isObj(raw) || !Array.isArray(raw.deals)) return out;
  for (const d of raw.deals as unknown[]) {
    if (!isObj(d) || typeof d.symbol !== 'string' || typeof d.chip !== 'string' || !d.chip) continue;
    const ev = Array.isArray(d.evidence) ? (d.evidence as unknown[]).find((e) => isObj(e) && typeof e.url === 'string') : null;
    out.set(d.symbol.toUpperCase(), {
      symbol: d.symbol.toUpperCase(), status: String(d.status ?? ''), chip: d.chip,
      url: isObj(ev) && typeof ev.url === 'string' ? ev.url : null,
    });
  }
  return out;
}

// ── switches ───────────────────────────────────────────────────────────────────────────────────────────────────
export function loadSwitches(): Partial<Switches> {
  try {
    const raw = typeof localStorage !== 'undefined' ? localStorage.getItem(SST_FILTERS_KEY) : null;
    if (!raw) return {};
    const o = JSON.parse(raw) as unknown;
    if (!isObj(o)) return {};
    const out: Partial<Switches> = {};
    for (const k of SWITCH_IDS) if (typeof o[k] === 'boolean') out[k] = o[k] as boolean;
    return out;
  } catch { return {}; }
}
export function saveSwitches(sw: Partial<Switches>): void {
  try { localStorage.setItem(SST_FILTERS_KEY, JSON.stringify(sw)); } catch { /* private mode */ }
}
/** Query string for the switches the user has set; unset ones fall back to the server's defaults. */
export function switchQuery(sw: Partial<Switches>): string {
  const parts: string[] = [];
  for (const k of SWITCH_IDS) if (typeof sw[k] === 'boolean') parts.push(`${k}=${sw[k] ? 'true' : 'false'}`);
  return parts.length ? `?${parts.join('&')}` : '';
}
export function switchLabel(id: SwitchId, rules: SstRules | null): string {
  const r = rules?.rules.find((x) => x.id === SWITCH_RULE[id]);
  return `${SWITCH_VERB[id]} · ${r ? r.title : SWITCH_RULE[id]}`;
}

// ── display ────────────────────────────────────────────────────────────────────────────────────────────────────
export function isPoolSection(s: SstSection): boolean {
  return s.legal_states.length > 0 && s.legal_states.every((x) => x === 'pool');
}

/** The groups a section shows, in order. Belt and braces: while the market is in correction no row is shown above
 * Watch, whatever arrives (the backend caps them already). Nothing is hidden for the market. */
export function sectionGroups(s: SstSection, regime: SstRegime | null): { state: RowState; rows: SstRow[] }[] {
  if (isPoolSection(s)) return [{ state: 'pool', rows: s.pool }];
  const keep = (rows: SstRow[]) => rows.filter((r) => r.needs_deal_check !== true);
  if (regime?.state === 'correction') {
    const watch = keep([...s.buy_ready, ...s.ready, ...s.watch]);
    return [{ state: 'buy_ready', rows: [] }, { state: 'ready', rows: [] }, { state: 'watch', rows: watch },
      { state: 'forming', rows: s.forming }];
  }
  return PATTERN_STATES.map((st) => ({ state: st, rows: st === 'forming' ? s[st] : keep(s[st]) }));
}

/** [his answer 4, 2026-12-24: "unknown deal status belongs in Needs a Deal Check, never top card"] The rows nobody
 * checked for a deal. Drawn on the page face in their own fold, as Watch, never in Ready or Buy-ready (the backend
 * caps them already; a flagged row in a higher list is drawn here too, never above). */
export const NEEDS_DEAL_CHECK_TITLE = 'Needs a deal check';
export const NEEDS_DEAL_CHECK_LINE = 'nobody has checked these for a pending deal yet: never Ready until a dated review clears them';
export function needsDealCheck(s: SstSection): SstRow[] {
  if (isPoolSection(s)) return [];
  return [...s.buy_ready, ...s.ready, ...s.watch].filter((r) => r.needs_deal_check === true);
}

// ── the page's folds [his ask 2026-12-25: "500+ is a big number … hoping the list is more tighter"] ───────────────
/* The PAGE is tightened, not the rules (Common Watch spec §1.10). Each row of sections 1–3 has ONE home, the first
 * that fits, tested on served fields and cap codes only (never the reason text, never a re-derived number):
 *   needs_deal_check flag → "Needs a deal check" (the open fold of his answer 4, unchanged)
 *   a deal cap code      → Deal
 *   only the market holds it (`market_only_block`, or `state_uncapped` Ready / Buy-ready while the row is not) →
 *                          the closed one-line "Market-blocked" list
 *   cross failed         → Failed    (`cross.state` stop_broken / crossed_and_lost / touched, `lost_since_on`,
 *                                     `holds_failed_breakout`)
 *   F2                   → Extended
 *   F6_*                 → Wide risk
 *   `cross.sessions_ago` over the rule's own served `recent_breakout_max_sessions` → Stale
 *   served Buy-ready / Ready, no market correction, no blocking code → Buy-ready / Ready (the open list)
 *   served Forming, or F4 / split → Forming
 *   anything else        → Other (a row with no fold code is never Ready)
 * The codes are the backend's (`filters.py` C_*); the list order is the spec's. Every fold is closed by default and
 * a fold with no row draws nothing. */
export type SstFoldKey = 'deal' | 'failed' | 'extended' | 'wide_risk' | 'stale' | 'forming' | 'other';
export type SstHome = 'buy_ready' | 'ready' | 'market' | 'needs_deal_check' | SstFoldKey;
export const FOLD_ORDER: SstFoldKey[] = ['deal', 'failed', 'extended', 'wide_risk', 'stale', 'forming', 'other'];
export const FOLD_WORDS: Record<SstFoldKey, string> = {
  deal: 'Deal', failed: 'Failed', extended: 'Extended', wide_risk: 'Wide risk', stale: 'Stale', forming: 'Forming',
  other: 'Other',
};
/** Backend cap codes (sepa/short_term/filters.py). A pending / contested / suspect / completed deal and the tripwire;
 *  `F1_not_checked` is NOT here: an unchecked row is "Needs a deal check" when nothing else holds it. */
export const DEAL_FOLD_CODES = ['F1', 'F1_contested', 'F1_suspect', 'F1_tripwire', 'F1_stock', 'F1_mixed', 'F1_completed'];
export const EXTENDED_CODE = 'F2';
export const WIDE_RISK_CODES = ['F6_stop', 'F6_no_stop', 'F6_spread'];
export const FALLING_200_CODE = 'F4';
export const SPLIT_CODE = 'split';
export const MARKET_CODE = 'REGIME';
export const NOT_CHECKED_CODE = 'F1_not_checked';
/** backend sepa/short_term/cross.py STOP_BROKEN, CROSSED_AND_LOST, TOUCHED */
export const FAILED_CROSS_STATES = ['stop_broken', 'crossed_and_lost', 'touched'];
export const STALE_PARAM = 'recent_breakout_max_sessions';
export const STATE_RULE = 'SST-STATE';
export const MARKET_TITLE = 'Market-blocked';
export const MARKET_LINE = 'only the market holds these: technically ready, market in correction';
export const FOLDED_TITLE = 'Folded';

/** The rule's own served `recent_breakout_max_sessions`, else the shared SST-STATE one; null when not served (then no
 *  row is called Stale). */
export function staleMaxOf(rule: string, rules: SstRules | null): number | null {
  const pick = (id: string) => num(rules?.rules.find((x) => x.id === id)?.params?.[STALE_PARAM]?.value);
  return pick(rule.split('@')[0]) ?? pick(STATE_RULE);
}

const codesOf = (row: SstRow): Set<string> => new Set((row.caps ?? []).map((c) => c?.code).filter((c): c is string => typeof c === 'string'));

/** Does only the market hold this row? The served flag, or the served uncapped state is Ready / Buy-ready while the
 *  row is not (or the market is in correction). */
export function marketOnly(row: SstRow, regime: SstRegime | null): boolean {
  if (row.market_only_block === true) return true;
  const un = row.state_uncapped;
  return !!un && ELIGIBLE.includes(un as RowState) && (!ELIGIBLE.includes(row.state) || regime?.state === 'correction');
}

export function crossFailed(row: SstRow): boolean {
  const cx = row.cross;
  if (!cx) return false;
  return FAILED_CROSS_STATES.includes(String(cx.state)) || !!cx.lost_since_on || !!cx.holds_failed_breakout;
}

/** The one home of a row of sections 1–3 (see the table above). */
export function sstHome(row: SstRow, regime: SstRegime | null, staleMax: number | null): SstHome {
  const codes = codesOf(row);
  if (row.needs_deal_check === true) return 'needs_deal_check';
  if (DEAL_FOLD_CODES.some((c) => codes.has(c))) return 'deal';
  if (marketOnly(row, regime)) return 'market';
  if (crossFailed(row)) return 'failed';
  if (codes.has(EXTENDED_CODE)) return 'extended';
  if (WIDE_RISK_CODES.some((c) => codes.has(c))) return 'wide_risk';
  const ago = num(row.cross?.sessions_ago);
  if (ago != null && staleMax != null && ago > staleMax) return 'stale';
  if (ELIGIBLE.includes(row.state) && regime?.state !== 'correction'
      && ![MARKET_CODE, FALLING_200_CODE, NOT_CHECKED_CODE].some((c) => codes.has(c))
      && !(row.state === 'buy_ready' && codes.has(SPLIT_CODE))) return row.state as 'buy_ready' | 'ready';
  if (row.state === 'forming' || codes.has(FALLING_200_CODE) || codes.has(SPLIT_CODE)) return 'forming';
  return 'other';
}

export type SstPage = {
  buy_ready: SstRow[]; ready: SstRow[]; market: SstRow[]; needs_deal_check: SstRow[];
  folds: { key: SstFoldKey; rows: SstRow[] }[];
  folded_n: number;
};
/** A pattern section laid out for the page: the open list, the market-blocked list, the deal-check fold, and the
 *  folds by reason (only those with rows, in FOLD_ORDER). Served order is kept inside each. A pool section has none. */
export function sectionPage(s: SstSection, regime: SstRegime | null, rules: SstRules | null): SstPage {
  const out: SstPage = { buy_ready: [], ready: [], market: [], needs_deal_check: [], folds: [], folded_n: 0 };
  if (isPoolSection(s)) return out;
  const by = new Map<SstFoldKey, SstRow[]>();
  for (const st of PATTERN_STATES) for (const r of s[st] ?? []) {
    const h = sstHome(r, regime, staleMaxOf(r.rule, rules));
    if (h === 'buy_ready' || h === 'ready' || h === 'market' || h === 'needs_deal_check') out[h].push(r);
    else by.set(h, [...(by.get(h) ?? []), r]);
  }
  out.folds = FOLD_ORDER.filter((k) => (by.get(k) ?? []).length > 0).map((k) => ({ key: k, rows: by.get(k)! }));
  out.folded_n = out.folds.reduce((n, f) => n + f.rows.length, 0);
  return out;
}

/** The page headline: rows (not names) open as Buy-ready / Ready vs folded, over sections 1–3. */
export function headlineCounts(reply: SstReply, rules: SstRules | null) {
  const c = { buy_ready: 0, ready: 0, market: 0, needs_deal_check: 0, by_reason: 0 };
  for (const s of reply.sections) {
    if (isPoolSection(s)) continue;
    const p = sectionPage(s, reply.regime, rules);
    c.buy_ready += p.buy_ready.length; c.ready += p.ready.length; c.market += p.market.length;
    c.needs_deal_check += p.needs_deal_check.length; c.by_reason += p.folded_n;
  }
  return { ...c, folded: c.market + c.by_reason };
}
/** "Rows: 0 Buy-ready · 3 Ready · 2 need a deal check · 13 folded (1 market-blocked · 12 by reason)". The deal-check
 *  fold is on the page face, so it is counted apart from the folded rows. */
export function headlineText(c: ReturnType<typeof headlineCounts>): string {
  const parts = [c.market ? `${c.market} market-blocked` : '', c.by_reason ? `${c.by_reason} by reason` : ''].filter(Boolean);
  const needs = c.needs_deal_check ? ` · ${c.needs_deal_check} need a deal check` : '';
  return `Rows: ${c.buy_ready} Buy-ready · ${c.ready} Ready${needs} · ${c.folded} folded${parts.length ? ` (${parts.join(' · ')})` : ''}`;
}

export const money = (x: unknown): string => { const v = num(x); return v == null ? '—' : `$${v.toFixed(2)}`; };
export const signedPct = (x: unknown): string => {
  const v = num(x);
  if (v == null) return '—';
  const s = v.toFixed(1);
  return `${v > 0 ? '+' : v < 0 ? '−' : ''}${s.replace('-', '')}%`;
};
export const plainPct = (x: unknown): string => { const v = num(x); return v == null ? '—' : `${v.toFixed(1)}%`; };
export const inR = (x: unknown): string => { const v = num(x); return v == null ? '—' : `${v.toFixed(2)}R`; };

/** "7/8, fails …" — the detector's own text when served, else built from the row's template. */
export function templateText(row: SstRow): string {
  const t = isObj(row.facts) && isObj(row.facts.template) ? row.facts.template : null;
  if (t && typeof t.text === 'string') return t.text;
  const p = row.template?.passed, of = row.template?.of;
  if (p == null || of == null) return row.template?.reason ? `${UNKNOWN_WORD} (${row.template.reason})` : UNKNOWN_WORD;
  const fails = row.template?.fails ?? [];
  return fails.length ? `${p}/${of}, fails ${fails.join(', ')}` : `${p}/${of}`;
}

export type RowLine = { label: string; value: string; key: string };
/** The fixed row of spec §1.2: close and date, pivot, stop, risk %, distance to pivot, extension in R, RS, template,
 * stage. Flags and reasons are listed apart. */
export function rowLines(row: SstRow): RowLine[] {
  const close = row.close ?? row.last_close;
  return [
    { key: 'close', label: 'Close', value: `${money(close)}${row.close_date ? ` · ${row.close_date}` : ''}` },
    { key: 'pivot', label: 'Pivot', value: money(row.pivot) },
    { key: 'stop', label: 'Stop', value: money(row.stop) },
    { key: 'risk', label: 'Risk', value: plainPct(row.stop_pct) },
    { key: 'dist', label: 'vs pivot', value: signedPct(row.ext_pct) },
    { key: 'ext_r', label: 'Ext', value: inR(row.ext_r) },
    { key: 'rs', label: 'RS', value: num(row.rs) == null ? UNKNOWN_WORD : String(row.rs) },
    { key: 'tpl', label: 'Template', value: templateText(row) },
    { key: 'stage', label: 'Stage', value: row.stage == null ? UNKNOWN_WORD : String(row.stage) },
  ];
}

/** Buy limits, printed on every Ready and Buy-ready row (spec §1.2). The extension and spread caps are UNMEASURED. */
export function buyLimits(row: SstRow): string[] {
  if (!ELIGIBLE.includes(row.state)) return [];
  const out: string[] = [];
  if (row.state === 'ready' && num(row.buy_above ?? row.pivot) != null) out.push(`Buy only above ${money(row.buy_above ?? row.pivot)}`);
  if (num(row.max_buy) != null) out.push(`No higher than ${money(row.max_buy)} (${UNMEASURED_WORD} cap in R)`);
  if (num(row.max_spread) != null) out.push(`Skip if the spread is over ${money(row.max_spread)} (${UNMEASURED_WORD})`);
  out.push(`Spread: ${row.spread_status || NOT_CHECKED_WORD}`);
  return out;
}

// ── earlier failed breakouts (history, folded) [his answer 2026-12-24 evening] ───────────────────────────────────
export const PRIOR_OUTCOME_WORDS: Record<string, string> = { crossed_and_lost: 'closed back under', stopped: 'stop hit' };
export const PRIOR_NOTE = 'History only: an earlier break that failed never sets this row or makes it Ready.';
const priors = (row: SstRow): SstPrior[] => (Array.isArray(row.prior_breakouts) ? row.prior_breakouts : []);
/** The one short history line: "History: 2 earlier breakouts failed · last 2026-12-23". Null when there is none. */
export function priorSummary(row: SstRow): string | null {
  const p = priors(row);
  if (!p.length) return null;
  const last = p[p.length - 1];
  const word = p.length === 1 ? 'earlier breakout failed' : 'earlier breakouts failed';
  return `History: ${p.length} ${word}${last.first_cross ? ` · last ${last.first_cross}` : ''}`;
}
/** One line per entry, oldest first: "$31.60 · broke 2026-12-02 · closed back under 2026-12-07 · SST-CH-LOW". */
export function priorLines(row: SstRow): string[] {
  return priors(row).map((p) => {
    const how = PRIOR_OUTCOME_WORDS[String(p.outcome)] ?? String(p.outcome ?? UNKNOWN_WORD);
    return [money(p.pivot), `broke ${p.first_cross ?? UNKNOWN_WORD}`, `${how} ${p.failed_on ?? UNKNOWN_WORD}`, p.rule ?? '']
      .filter(Boolean).join(' · ');
  });
}

export const anchorId = (rule: string, symbol: string): string => `sst-${rule}-${symbol}`.replace(/[^A-Za-z0-9_-]/g, '-');

export type SetupLink = { rule: string; title: string; state: RowState | null; anchor: string | null };
/** A pool row (sections 4 and 5) reaches Ready or Buy-ready only through its own row in sections 1–3. */
export function setupLinks(row: SstRow, reply: SstReply, rules: SstRules | null): SetupLink[] {
  const patternRules = new Set<string>();
  for (const s of reply.sections) if (!isPoolSection(s)) for (const r of s.rule_ids) patternRules.add(r);
  const shown = new Map<string, RowState>();
  for (const s of reply.sections) {
    if (isPoolSection(s)) continue;
    for (const st of PATTERN_STATES) for (const r of s[st]) shown.set(`${r.rule}|${r.symbol}`, r.state);
  }
  return (row.also_in ?? []).filter((r) => patternRules.has(r)).map((r) => {
    const st = shown.get(`${r}|${row.symbol}`) ?? null;
    return { rule: r, title: ruleTitle(r, rules), state: st, anchor: st ? anchorId(r, row.symbol) : null };
  });
}

export function ruleTitle(id: string, rules: SstRules | null): string {
  const bare = id.split('@')[0];
  return rules?.rules.find((x) => x.id === bare)?.title ?? bare;
}

/** Moves to Watch are counted apart; they hide nothing. */
export function movedLine(s: SstSection): string | null {
  const m = s.moved_to_watch;
  if (!m) return null;
  const parts = Object.entries(m).filter(([, n]) => typeof n === 'number' && n > 0).map(([k, n]) => `${k === 'REGIME' ? 'market' : k} ${n}`);
  return parts.length ? `Moved to Watch: ${parts.join(' · ')}` : null;
}

// ── tap-open facts ─────────────────────────────────────────────────────────────────────────────────────────────
const isField = (x: unknown): x is { value: unknown; reason?: unknown } => isObj(x) && 'value' in x && 'reason' in x;

function leaf(x: unknown): string {
  if (x == null) return UNKNOWN_WORD;
  if (typeof x === 'number') return Number.isFinite(x) ? String(Math.round(x * 10000) / 10000) : UNKNOWN_WORD;
  if (typeof x === 'boolean') return x ? 'yes' : 'no';
  return String(x);
}

/** Flattens served facts to "path: value" lines. A `{value, reason, as_of}` field with no value prints "unknown"
 * and its reason — null is never false and never zero. */
export function factLines(facts: unknown, prefix = '', depth = 0, out: string[] = []): string[] {
  if (!isObj(facts)) return out;
  for (const [k, v] of Object.entries(facts)) {
    const path = prefix ? `${prefix} · ${k}` : k;
    if (isField(v)) {
      out.push(v.value == null ? `${path}: ${UNKNOWN_WORD}${v.reason ? ` (${String(v.reason)})` : ''}` : `${path}: ${Array.isArray(v.value) ? v.value.map(leaf).join(', ') : leaf(v.value)}`);
    } else if (Array.isArray(v)) {
      if (v.every((e) => !isObj(e) && !Array.isArray(e))) out.push(`${path}: ${v.length ? v.map(leaf).join(', ') : '—'}`);
      else if (depth < 2) v.forEach((e, i) => factLines(e, `${path} ${i + 1}`, depth + 1, out));
    } else if (isObj(v)) {
      if (depth < 3) factLines(v, path, depth + 1, out);
    } else {
      out.push(`${path}: ${leaf(v)}`);
    }
  }
  return out;
}

// ── rules panel ────────────────────────────────────────────────────────────────────────────────────────────────
export function paramValue(p: SstParam): string {
  const v = p.value;
  const s = Array.isArray(v) ? v.map(leaf).join(' / ') : leaf(v);
  return p.unit ? `${s} ${p.unit}` : s;
}
/** A video source's stamp as served: `start`–`end` (the rules module), or the older `at`. */
export function sourceStamp(s: SstSource | null | undefined): string {
  if (!s) return '';
  if (s.start) return s.end && s.end !== s.start ? `${s.start}–${s.end}` : s.start;
  return s.at ?? '';
}
export function sourceText(s: SstSource | null | undefined): string {
  if (!s) return '';
  const stamp = sourceStamp(s);
  const where = s.page != null ? ` p.${s.page}` : stamp ? ` ${stamp}` : s.date ? ` ${s.date}` : s.file ? ` ${s.file}` : '';
  return `${s.kind}${where}${s.phrase ? ` “${s.phrase}”` : ''}`;
}
/** "m:ss" or "h:mm:ss" → seconds; anything else → null. */
export function stampSeconds(t: string | null | undefined): number | null {
  if (!t || !/^\d+(:\d{1,2}){1,2}$/.test(t)) return null;
  return t.split(':').reduce((acc, x) => acc * 60 + Number(x), 0);
}
/** The served link, opened at the clip's start on YouTube; null when no http(s) link is served. */
export function sourceHref(s: SstSource | null | undefined): string | null {
  const u = s?.url;
  if (!u || !/^https?:\/\//.test(u)) return null;
  const sec = stampSeconds(s?.start ?? s?.at);
  if (sec == null || !/^https?:\/\/(www\.)?(youtube\.com|youtu\.be)\//.test(u) || /[?&]t=/.test(u)) return u;
  return `${u}${u.includes('?') ? '&' : '?'}t=${sec}s`;
}
/** (rule id, param name) of every UNMEASURED number in the served rules. */
export function unmeasuredParams(rules: SstRules | null): [string, string][] {
  const out: [string, string][] = [];
  for (const r of rules?.rules ?? []) for (const [k, p] of Object.entries(r.params ?? {})) if (p.label === UNMEASURED_WORD) out.push([r.id, k]);
  return out;
}

// ── Broken Trend (section 5) ───────────────────────────────────────────────────────────────────────────────────
/** BT §2.5 sections, in screen order (codes, not numbers of a rule). */
export const BT_SECTION_ORDER = ['1', '2', '3a', '3b', '4'];
export const BT_ANY = 'any';
export const BT_EITHER = 'either';

/** The served fast average, from the rules (no number typed here). */
export function btFastAverage(rules: SstRules | null): string | null {
  const p = rules?.rules.find((r) => r.id === 'SST-BT')?.params?.ma_fast_sessions;
  return p && (typeof p.value === 'number' || typeof p.value === 'string') ? String(p.value) : null;
}
export function oursLine(rules: SstRules | null): string {
  const fast = btFastAverage(rules);
  return fast
    ? `The ${fast}-day average is our experimental metric, not a Minervini rule.`
    : 'The fast average is our experimental metric, not a Minervini rule.';
}

const numSort = (a: string, b: string) => Number(a) - Number(b);
export function btChips(rows: SstRow[]): { w: string[]; l: string[]; wOpen: string | null; lOpen: string | null } {
  const first = rows.find((r) => isObj(r.by_chip));
  const w = first?.by_chip ? Object.keys(first.by_chip).sort(numSort) : [];
  const l = first?.by_chip && w.length ? Object.keys(first.by_chip[w[0]] ?? {}).sort(numSort) : [];
  const r0 = rows[0];
  return { w, l, wOpen: r0?.W != null ? String(r0.W) : (w[0] ?? null), lOpen: r0?.L != null ? String(r0.L) : (l[0] ?? null) };
}
export function btAverages(rows: SstRow[]): string[] {
  const r = rows.find((x) => isObj(x.facts) && isObj(x.facts.reclaim));
  return r ? Object.keys((r.facts as Record<string, Record<string, unknown>>).reclaim).sort(numSort) : [];
}
export function btPassedOptions(rows: SstRow[]): { value: string; label: string }[] {
  const seen = new Map<number, number | null>();
  for (const r of rows) {
    const p = btPassed(r);
    if (p != null) seen.set(p, r.template?.of ?? null);
  }
  return [...seen.entries()].sort((a, b) => b[0] - a[0]).map(([p, of]) => ({ value: String(p), label: of != null ? `${p}/${of} or more` : `${p} or more` }));
}
function btPassed(r: SstRow): number | null {
  const t = isObj(r.facts) && isObj(r.facts.template) ? r.facts.template : null;
  const v = t && isField(t.passed) ? num(t.passed.value) : null;
  return v ?? num(r.template?.passed);
}
function sessionsAgo(r: SstRow, avg: string): number | null {
  const rec = isObj(r.facts) && isObj(r.facts.reclaim) ? (r.facts.reclaim as Record<string, unknown>)[avg] : null;
  return isObj(rec) && isField(rec.sessions_ago) ? num(rec.sessions_ago.value) : null;
}

export type BtGroup = { code: string; title: string; text: string; rows: SstRow[] };
/** Sections at the chosen chips. A name whose section at those chips is a skip is counted, not listed. */
export function btGroups(rows: SstRow[], w: string | null, l: string | null, avg: string, minPassed: string):
  { groups: BtGroup[]; notListed: number; filtered: number } {
  const titles = new Map<string, { title: string; text: string }>();
  for (const r of rows) if (r.section && r.title) titles.set(r.section, { title: r.title, text: r.text ?? '' });
  const by = new Map<string, SstRow[]>();
  let notListed = 0, filtered = 0;
  for (const r of rows) {
    const code = (w && l && r.by_chip?.[w]?.[l]) || r.section || null;
    if (!code || !BT_SECTION_ORDER.includes(code)) { notListed++; continue; }
    if (avg !== BT_EITHER && w != null) {
      const ago = sessionsAgo(r, avg);
      if (ago == null || ago > Number(w)) { filtered++; continue; }
    }
    if (minPassed !== BT_ANY) {
      const p = btPassed(r);
      if (p == null || p < Number(minPassed)) { filtered++; continue; }
    }
    by.set(code, [...(by.get(code) ?? []), r]);
  }
  const groups = BT_SECTION_ORDER.filter((c) => by.has(c)).map((c) => ({
    code: c, title: titles.get(c)?.title ?? `Section ${c}`, text: titles.get(c)?.text ?? '', rows: by.get(c) ?? [],
  }));
  return { groups, notListed, filtered };
}
