/* analystTargetsTab — types, shape guards and print helpers for the 🔭 Analyst Targets tab (2026-12-27, spec §3.4 / §3.7;
 * paging, the High ADR overlap view and the risk facts: the follow-up spec §3.3 - §3.6 and §4).
 *
 * Backend: analyst_targets/tab.py (GET /chart-maps/analyst-targets). Every ratio, percentage, midpoint, band,
 * section, flag and sentence is SERVED (the one engine is backend sepa/analyst_targets.py). Nothing here computes from a
 * price or a target: this file guards shapes and formats served values. An unknown value prints "—" or its served words,
 * never 0. The Bonde sales check and the Sales Confidence score are the server's too (§3.10): no mark, view or cutoff is
 * decided here, and a block that does not add up reads unknown. Research / watch only. Not advice. */
import { barDomain, type CmBar, type CmLine, type CmTile } from './chartMaps';
import { NEWS_RUN_PARAM, NEWS_VIEW_FUD, NEWS_VIEW_PARAM } from './newsFud';
import type { ServedCardTile } from './sepaCardChart';

export const AT_TAB_PATH = '/chart-maps/analyst-targets';
/** Dated actions printed per name (the backend's ACTIONS_SHOWN). */
export const AT_ACTIONS_SHOWN = 3;

export type AttPrice = {
  value?: number | null; source?: string | null; as_of?: string | null; as_of_kind?: string | null; text?: string | null;
};
/** `target_n` = analysts with a PRICE TARGET (none on file today → null). `eps_n` = analysts with an EPS estimate, another set. */
export type AttCoverage = {
  target_n?: number | null; thin?: boolean | null; eps_n?: number | null; source?: string | null; text?: string | null;
};
export type AttTarget = {
  mean?: number | null; median?: number | null; low?: number | null; high?: number | null; source?: string | null;
  fetched_day?: string | null; fetched_age_days?: number | null; provider_as_of?: string | null;
  provider_as_of_text?: string | null; coverage?: AttCoverage | null;
};
export type AttMath = {
  ratio?: number | null; discount_pct?: number | null; discount_text?: string | null; upside_pct?: number | null;
  midpoint?: number | null;
};
export type AttRating = {
  state?: string | null; label?: string | null; score_0_10?: number | null; bullish_pct?: number | null;
  counts?: Record<string, number | null> | null; firms?: number | null; period?: string | null;
  period_age_days?: number | null; old?: boolean | null; prev?: { period?: string | null; score?: number | null } | null;
  source?: string | null; read_at?: string | null; text?: string | null;
};
export type AttChange = {
  day?: string | null; firm?: string | null; prior?: number | null; new?: number | null; pct?: number | null;
  dir?: string | null;
};
export type AttAction = {
  day?: string | null; firm?: string | null; action?: string | null; from_grade?: string | null; to_grade?: string | null;
  prior?: number | null; new?: number | null; pct?: number | null; dir?: string | null;
  /** The split this target change may be ("2-for-1 split on 2026-09-03"). Served only then, with `dir` = across_split. */
  split?: string | null;
};
/** `across_split` = target changes that may be a split. The server leaves them out of cuts, raises and net. */
export type AttActions = {
  n?: number | null; latest_single_firm_day?: string | null; latest_single_firm_age_days?: number | null;
  latest_single_firm?: string | null; cuts?: number | null;
  raises?: number | null; net?: number | null; across_split?: number | null; upgrades?: number | null; downgrades?: number | null;
  latest_change?: AttChange | null; rows?: AttAction[] | null; read_failed?: boolean | null; text?: string | null;
};
export type AttBasis = {
  state?: string | null; reason?: string | null; split?: unknown; record_read_day?: string | null; text?: string | null;
};
export type AttContext = {
  market_cap?: number | null; market_cap_as_of?: string | null; avg_dollar_vol?: number | null;
  liquidity_as_of?: string | null; shares_yoy_pct?: number | null; shares_yoy_reason?: string | null;
  shares_yoy_period?: string | null; shares_filed?: string | null;
  /** The High ADR tab's own figure and its day; `adr_bars_*` is the same formula on our stored bars. */
  adr_pct?: number | null; adr_as_of?: string | null; adr_why?: string | null; adr_bars_pct?: number | null;
  adr_bars_day?: string | null;
};
export type AttFlag = { key: string; tone?: string | null; text: string; title?: string | null };
/** The row's hover and spoken name only; the board badge is lib/analystTargets AtBadge. */
export type AttChip = { text?: string | null; title?: string | null };
/** The Bonde sales check, as served (§3.10). `passed` is true only for a pass and false only for a fail. */
export type AttSales = {
  state?: string | null; why?: string | null; passed?: boolean | null; pending?: boolean | null; pillar_passed?: boolean | null;
  mark?: string | null; score?: number | null; tier?: string | null; accelerating?: boolean | null;
  consecutive_growth_q?: number | null; reason?: string | null;
  yoy?: { pct?: number | null; comparable?: boolean | null; why?: string | null; text?: string | null } | null;
  weak_base?: boolean | null;
  quarter?: {
    label?: string | null; end_day?: string | null; age_days?: number | null; filed_day?: string | null; filed_text?: string | null;
  } | null;
  source?: string | null; source_day?: string | null; source_text?: string | null; fundamentals_read_day?: string | null;
  other?: { source?: string | null; day?: string | null; passed?: boolean | null } | null;
  note?: string | null;
};
/** One dated company fact on record. `state` = on_record, none_on_record, unknown or not_checked; the sentence is served. */
export type AttRiskFact = { key?: string | null; state?: string | null; text?: string | null; as_of?: string | null };
export type AttRisk = { line?: string | null; facts?: AttRiskFact[] | null };
export type AttRiskLegendFact = { key: string; label: string; source: string | null; read: string | null };
/** What each fact is, where it comes from and what was read, served once per answer. */
export type AttRiskLegend = { facts: AttRiskLegendFact[]; note: string | null };
/** One limit of the High ADR overlap, judged by the server. The split-record leg is only ever `none_found` or `unknown`. */
export type AttLeg = {
  key?: string | null; label?: string | null; state?: string | null; value?: unknown; text?: string | null; source?: string | null;
  as_of?: string | null; why?: string | null;
};
export type AttOverlapAction = {
  day?: string | null; age_days?: number | null; firm?: string | null; old?: boolean | null; text?: string | null;
};
export type AttOverlap = {
  group?: string | null; legs?: AttLeg[] | null; action?: AttOverlapAction | null; missing?: string[] | null;
};
export type AttNewsLink = { host?: string | null; url?: string | null };
/** One claim of a stored news report. `standing` comes from the report's own verdict; `links` are the report's links for it. */
export type AttFudClaim = {
  title?: string | null; direction?: string | null; mechanism?: string | null; label_text?: string | null;
  verdict_text?: string | null; standing?: string | null; links?: AttNewsLink[] | null; links_more?: number | null;
  links_text?: string | null;
};
/** One name's stored news claims. Served to the reports' own readers only; the key is absent for everyone else. */
export type AttFud = {
  state?: string | null; run_id?: string | null; date?: string | null; written?: string | null; claims?: AttFudClaim[] | null;
  claims_more?: number | null; older_reports?: number | null; confirmed?: number | null; text?: string | null;
};
export type AttFudHead = {
  state?: string | null; reports?: number | null; newest_run_id?: string | null; newest_date?: string | null; text?: string | null;
};

export type AttRow = {
  symbol: string; name: string | null; section: string; band: string | null;
  price: AttPrice; target: AttTarget; math: AttMath; rating: AttRating; actions: AttActions; basis: AttBasis;
  context: AttContext; flags: AttFlag[]; chip: AttChip; sales: AttSales; risk: AttRisk; overlap?: AttOverlap; fud?: AttFud;
};

export type AttBand = {
  key: string; label: string; listed: boolean; count: number | null; both_dates: number | null; action_old: number | null;
  copy_old: number | null; split_unverified: number | null;
};
export type AttKeyLabel = { key: string; label: string };
export type AttRatingOption = AttKeyLabel & { count: number | null; split_unverified: number | null };
export type AttSalesView = AttKeyLabel & { count: number | null; split_unverified: number | null };
export type AttHidden = AttKeyLabel & { count: number | null };
/** One list. `short` names its chip, `label` its heading. `before_sales` = names before the sales filter, `count` = after it. */
export type AttSection = AttKeyLabel & {
  short: string; count: number | null; before_sales: number | null; hidden: AttHidden[]; empty: string | null;
};
/** `met` and `unknown` are served on the overlap view only. */
export type AttView = AttKeyLabel & { met: number | null; unknown: number | null };
/** The one page of the one list this answer carries. */
export type AttPage = {
  section: string | null; number: number; size: number | null; total: number | null; pages: number; from: number | null; to: number | null;
};
export type AttLimit = AttKeyLabel & { param: string; value: number | null; default: number | null; text: string | null };
/** The overlap's own head: its limits, its counts sentence, its honesty line and the limits that were not used. */
export type AttOverlapHead = {
  honesty: string | null; limits: AttLimit[]; target_field: string | null; ignored: string[]; line: string | null;
};
export type AttHeld = {
  symbol: string; name: string | null; reason: string | null; text: string | null; mean: number | null;
  fetched_day: string | null; latest_single_firm_day: string | null; latest_single_firm: string | null; split: unknown;
};
export type AttNamed = { symbol: string; text: string | null };
export type AttParams = {
  view?: string; section?: string; band?: string; sort?: string; dir?: string; rating?: string; sales?: string; symbol?: string;
  ov_score?: string; ov_adr?: string; ov_price?: string; ov_cap?: string; ov_ratio?: string; ov_target?: string;
};
/** What a request can carry: the served params plus the page, which is never among them. */
export type AttAsk = AttParams & { page?: string };
export type AttLookup = { symbol: string; state: string; band: string | null; row: AttRow | null; text: string | null };
export type AttQuotes = {
  state: string | null; read_at: string | null; phase: string | null; source: string | null; text: string | null;
};
export type AttLine = { key: string; text: string };

export type AttPayload = {
  status: 'ready' | 'error'; reason: string | null; headline: string; count_line: string | null;
  generated_at: string | null; base_built_at: string | null; stale_build: boolean; session_close: string | null;
  action_feed_through: string | null; quotes: AttQuotes; params: AttParams; bands: AttBand[]; sorts: AttKeyLabel[];
  version: string | null; views: AttView[]; page: AttPage | null; risk_legend: AttRiskLegend; overlap: AttOverlapHead | null;
  ratings: AttRatingOption[]; sections: AttSection[]; counts: Record<string, unknown>; rows: AttRow[];
  quarantine: AttHeld[]; quarantine_more: number;
  scale_unverified: AttHeld[]; scale_unverified_more: number; sales_views: AttSalesView[]; sales_line: string | null;
  fud: AttFudHead | null; failed: AttNamed[];
  failed_more: number; unpriced: AttNamed[]; unpriced_more: number; lookup: AttLookup | null; lines: AttLine[];
};

const DASH = '—';

export const attFin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
export const attStr = (v: unknown): v is string => typeof v === 'string' && v.trim().length > 0;
const isObj = (v: unknown): v is Record<string, unknown> => v != null && typeof v === 'object' && !Array.isArray(v);
const obj = <T extends object>(v: unknown): T => (isObj(v) ? v : {}) as T;
const strOr = (v: unknown): string | null => (attStr(v) ? v : null);
const numOr = (v: unknown): number | null => (attFin(v) ? v : null);
const list = (v: unknown): Record<string, unknown>[] => (Array.isArray(v) ? v.filter(isObj) : []);

/** One row, or null without a ticker. A missing or malformed block becomes an empty one, so it prints as unknown. */
export function attRow(v: unknown): AttRow | null {
  if (!isObj(v) || !attStr(v.symbol)) return null;
  return {
    symbol: v.symbol,
    name: strOr(v.name),
    section: strOr(v.section) ?? '',
    band: strOr(v.band),
    price: obj<AttPrice>(v.price),
    target: obj<AttTarget>(v.target),
    math: obj<AttMath>(v.math),
    rating: obj<AttRating>(v.rating),
    actions: obj<AttActions>(v.actions),
    basis: obj<AttBasis>(v.basis),
    context: obj<AttContext>(v.context),
    flags: list(v.flags).filter((f) => attStr(f.key) && attStr(f.text)) as unknown as AttFlag[],
    chip: obj<AttChip>(v.chip),
    sales: obj<AttSales>(v.sales),
    risk: obj<AttRisk>(v.risk),
    ...(isObj(v.overlap) ? { overlap: v.overlap as AttOverlap } : {}),
    ...(isObj(v.fud) ? { fud: v.fud as AttFud } : {}),
  };
}

const keyed = (v: unknown) => list(v).filter((x) => attStr(x.key))
  .map((x) => ({ x, key: x.key as string, label: strOr(x.label) ?? (x.key as string) }));
const named = (v: unknown): AttNamed[] => list(v).filter((x) => attStr(x.symbol))
  .map((x) => ({ symbol: x.symbol as string, text: strOr(x.text) }));

/** Names held out of every band, each with its own dates. */
const held = (v: unknown): AttHeld[] => list(v).filter((x) => attStr(x.symbol)).map((x) => ({
  symbol: x.symbol as string, name: strOr(x.name), reason: strOr(x.reason), text: strOr(x.text), mean: numOr(x.mean),
  fetched_day: strOr(x.fetched_day), latest_single_firm_day: strOr(x.latest_single_firm_day),
  latest_single_firm: strOr(x.latest_single_firm), split: x.split,
}));

/** The served `lines` in the spec's order: honesty, rules[], data[], sources[], gaps[]. Non-strings are skipped. */
export function attLines(v: unknown): AttLine[] {
  if (!isObj(v)) return [];
  const out: AttLine[] = [];
  for (const key of ['honesty', 'rules', 'data', 'sources', 'gaps']) {
    const x = v[key];
    for (const s of Array.isArray(x) ? x : [x]) if (attStr(s)) out.push({ key, text: s });
  }
  return out;
}

const PARAM_KEYS = ['view', 'section', 'band', 'sort', 'dir', 'rating', 'sales', 'symbol',
  'ov_score', 'ov_adr', 'ov_price', 'ov_cap', 'ov_ratio', 'ov_target'] as const;
const ASK_KEYS = [...PARAM_KEYS, 'page'] as const;

/** The served page, or null when it does not say which page of how many it is. */
const page = (v: unknown): AttPage | null => (isObj(v) && attFin(v.number) && attFin(v.pages) ? {
  section: strOr(v.section), number: v.number, size: numOr(v.size), total: numOr(v.total), pages: v.pages, from: numOr(v.from),
  to: numOr(v.to),
} : null);

const overlapHead = (v: unknown): AttOverlapHead | null => (isObj(v) ? {
  honesty: strOr(v.honesty),
  limits: keyed(v.limits).filter(({ x }) => attStr(x.param)).map(({ x, key, label }) => ({
    key, label, param: x.param as string, value: numOr(x.value), default: numOr(x.default), text: strOr(x.text),
  })),
  target_field: strOr(v.target_field),
  ignored: (Array.isArray(v.ignored) ? v.ignored : []).filter(attStr),
  line: strOr(v.line),
} : null);

const riskLegend = (v: unknown): AttRiskLegend => {
  const x = obj<Record<string, unknown>>(v);
  return {
    note: strOr(x.note),
    facts: keyed(x.facts).map((f) => ({ key: f.key, label: f.label, source: strOr(f.x.source), read: strOr(f.x.read) })),
  };
};

/** The payload with every list a list, or null when it is not this tab's answer. */
export function attPayload(v: unknown): AttPayload | null {
  if (!isObj(v) || (v.status !== 'ready' && v.status !== 'error')) return null;
  const q = obj<Record<string, unknown>>(v.quotes);
  const p = obj<Record<string, unknown>>(v.params);
  const params: AttParams = {};
  for (const k of PARAM_KEYS) {
    const x = p[k];
    if (attStr(x)) params[k] = x;
  }
  const l = isObj(v.lookup) && attStr(v.lookup.symbol) && attStr(v.lookup.state) ? v.lookup : null;
  return {
    status: v.status,
    reason: strOr(v.reason),
    headline: strOr(v.headline) ?? '',
    count_line: strOr(v.count_line),
    generated_at: strOr(v.generated_at),
    base_built_at: strOr(v.base_built_at),
    stale_build: v.stale_build === true,
    session_close: strOr(v.session_close),
    action_feed_through: strOr(v.action_feed_through),
    quotes: {
      state: strOr(q.state), read_at: strOr(q.read_at), phase: strOr(q.phase), source: strOr(q.source), text: strOr(q.text),
    },
    params,
    version: strOr(v.version),
    views: keyed(v.views).map(({ x, key, label }) => ({ key, label, met: numOr(x.met), unknown: numOr(x.unknown) })),
    page: page(v.page),
    risk_legend: riskLegend(v.risk_legend),
    overlap: overlapHead(v.overlap),
    bands: keyed(v.bands).map(({ x, key, label }) => ({
      key, label, listed: x.listed === true, count: numOr(x.count), both_dates: numOr(x.both_dates),
      action_old: numOr(x.action_old), copy_old: numOr(x.copy_old), split_unverified: numOr(x.split_unverified),
    })),
    sorts: keyed(v.sorts).map(({ key, label }) => ({ key, label })),
    ratings: keyed(v.ratings).map(({ x, key, label }) => ({
      key, label, count: numOr(x.count), split_unverified: numOr(x.split_unverified),
    })),
    sections: keyed(v.sections).map(({ x, key, label }) => ({
      key, label, short: strOr(x.short) ?? label, count: numOr(x.count), before_sales: numOr(x.before_sales), empty: strOr(x.empty),
      hidden: keyed(x.hidden).map((h) => ({ key: h.key, label: h.label, count: numOr(h.x.count) })),
    })),
    sales_views: keyed(v.sales_views).map(({ x, key, label }) => ({
      key, label, count: numOr(x.count), split_unverified: numOr(x.split_unverified),
    })),
    sales_line: strOr(v.sales_line),
    fud: isObj(v.fud) ? (v.fud as AttFudHead) : null,
    counts: obj<Record<string, unknown>>(v.counts),
    rows: (Array.isArray(v.rows) ? v.rows : []).map(attRow).filter((r): r is AttRow => r !== null),
    quarantine: held(v.quarantine),
    quarantine_more: numOr(v.quarantine_more) ?? 0,
    scale_unverified: held(v.scale_unverified),
    scale_unverified_more: numOr(v.scale_unverified_more) ?? 0,
    failed: named(v.failed),
    failed_more: numOr(v.failed_more) ?? 0,
    unpriced: named(v.unpriced),
    unpriced_more: numOr(v.unpriced_more) ?? 0,
    lookup: l ? {
      symbol: l.symbol as string, state: l.state as string, band: strOr(l.band), row: attRow(l.row), text: strOr(l.text),
    } : null,
    lines: attLines(v.lines),
  };
}

/** The GET's query: only the parameters that carry a value. None at all on the first load, so the server's own defaults
 *  decide what the tab opens on. */
export function attQuery(p: AttAsk): string {
  const q = new URLSearchParams();
  for (const k of ASK_KEYS) {
    const v = p[k];
    if (attStr(v)) q.set(k, v.trim());
  }
  const s = q.toString();
  return s ? `?${s}` : '';
}

/** "$16.68"; 4 decimals under $1; unknown → "—". */
export function attUsd(v: unknown): string {
  if (!attFin(v)) return DASH;
  const dp = Math.abs(v) >= 1 ? 2 : 4;
  return `$${v.toLocaleString('en-US', { minimumFractionDigits: dp, maximumFractionDigits: dp })}`;
}

/** The served price sentence. When it already opens with the dollar value it is printed alone, never twice. */
export function attPriceParts(p: AttPrice): { value: string; note: string | null } {
  if (attStr(p.text) && p.text.startsWith('$')) return { value: p.text, note: null };
  return { value: attUsd(p.value), note: strOr(p.text) };
}

/** The served P/T, up to its 4 served decimals: 0.4004 never prints as 0.40. */
export function attRatio(v: unknown): string {
  return attFin(v) ? v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 4 }) : DASH;
}

export const attInt = (v: unknown): string => (attFin(v) ? Math.round(v).toLocaleString('en-US') : DASH);

/** "44 + 55 unverified": the names with no split on record, then the unverified ones, which are never inside that count. */
export const attPair = (count: unknown, unverified: unknown): string =>
  `${attInt(count)}${attFin(unverified) ? ` + ${attInt(unverified)} unverified` : ''}`;

/** "3", and "1 of 3" when the sales filter hides some. */
export function attSectionCount(s: Pick<AttSection, 'count' | 'before_sales'>): string {
  const { count, before_sales: before } = s;
  return attFin(count) && attFin(before) && before > count ? `${attInt(count)} of ${attInt(before)}` : attInt(count);
}

/** "31–60 of 108", from the served figures. */
export const attPageText = (g: Pick<AttPage, 'from' | 'to' | 'total'>): string =>
  `${attInt(g.from)}–${attInt(g.to)} of ${attInt(g.total)}`;

/** The whole ISO day, year included: "2026-12-20"; null when unreadable. */
export function attIsoDay(iso: unknown): string | null {
  const m = attStr(iso) ? /^\d{4}-\d{2}-\d{2}/.exec(iso) : null;
  return m ? m[0] : null;
}

/** "12-25" from an ISO day or stamp; null when unreadable. */
export function attDay(iso: unknown): string | null {
  const m = attStr(iso) ? /^\d{4}-(\d{2}-\d{2})/.exec(iso) : null;
  return m ? m[1] : null;
}

/** "12-25 (2 days)"; the age only when served; null without a day. */
export function attDayAge(iso: unknown, age: unknown): string | null {
  const d = attDay(iso);
  if (!d) return null;
  return attFin(age) ? `${d} (${attInt(age)} ${age === 1 ? 'day' : 'days'})` : d;
}

/** When we copied the target. Never merged with the analysts' own dates. */
export function attCopyText(t: AttTarget): string {
  return attDayAge(t.fetched_day, t.fetched_age_days) ?? 'date unknown';
}

/** The firm behind the latest single-firm action, or that Yahoo names none. */
export const attFirm = (firm: unknown): string => (attStr(firm) ? firm : 'firm not named');

/** The latest single-firm action with its firm, or why there is none. One firm's action: it does not date the consensus
 *  target. A failed read never reads as "none on file". */
export function attActionText(a: AttActions, copyDay: unknown): string {
  if (a.read_failed === true) {
    const d = attDay(copyDay);
    return `could not be read${d ? ` on ${d}` : ''}`;
  }
  const d = attDayAge(a.latest_single_firm_day, a.latest_single_firm_age_days);
  return d ? `${d} · ${attFirm(a.latest_single_firm)}` : 'no dated action on file';
}

/** "2 cuts · 1 raise" (cuts first), then the changes that may be a split; null when neither count is served. */
export function attRevisionText(a: AttActions): string | null {
  if (a.read_failed === true || (!attFin(a.cuts) && !attFin(a.raises))) return null;
  const one = (v: unknown, w: string) => `${attInt(v)} ${w}${v === 1 ? '' : 's'}`;
  const apart = attFin(a.across_split) && a.across_split > 0 ? ` · ${one(a.across_split, 'change')} not counted, may be the split` : '';
  return `${one(a.cuts, 'cut')} · ${one(a.raises, 'raise')}${apart}`;
}

const CHANGE_WORD: Record<string, string> = { cut: 'target cut', raise: 'target raised', same: 'target kept', new: 'new target' };

/** "target cut $24.00 → $18.00"; a new target has no "from"; null when no target came with the action. A change that may be a
 *  split is no cut and no raise: "target $175.00 → $90.00, may be the 2-for-1 split on 2026-09-03". */
export function attTargetMove(kind: unknown, prior: unknown, next: unknown, split?: unknown): string | null {
  if (kind === 'across_split') {
    return attFin(prior) && attFin(next)
      ? `target ${attUsd(prior)} → ${attUsd(next)}, may be ${attStr(split) ? `the ${split}` : 'a split'}` : null;
  }
  const word = attStr(kind) ? CHANGE_WORD[kind] : undefined;
  if (!word || !attFin(next)) return null;
  return attFin(prior) ? `${word} ${attUsd(prior)} → ${attUsd(next)}` : `${word} ${attUsd(next)}`;
}

/** "Hold → Buy", or the one grade on file; null when neither. */
export function attGrades(a: AttAction): string | null {
  const from = strOr(a.from_grade); const to = strOr(a.to_grade);
  return from && to && from !== to ? `${from} → ${to}` : (to ?? from);
}

const COUNT_ORDER: readonly (readonly [string, string])[] = [
  ['strongBuy', 'strong buy'], ['buy', 'buy'], ['hold', 'hold'], ['sell', 'sell'], ['strongSell', 'strong sell'],
];

/** "8 strong buy · 12 buy · 3 hold", the served firm counts in Finnhub's order. */
export function attRatingCounts(v: unknown): string | null {
  if (!isObj(v)) return null;
  const parts = COUNT_ORDER.filter(([k]) => attFin(v[k])).map(([k, w]) => `${attInt(v[k])} ${w}`);
  return parts.length ? parts.join(' · ') : null;
}

/** "1→8 on 2026-11-20" from a split record {execution_date, split_from, split_to}, or a served string. */
export function attSplit(v: unknown): string | null {
  if (attStr(v)) return v;
  if (!isObj(v) || !attFin(v.split_from) || !attFin(v.split_to)) return null;
  const d = attIsoDay(v.execution_date);
  return `${v.split_from}→${v.split_to}${d ? ` on ${d}` : ''}`;
}

/* ── the Bonde sales check and the news report link (§3.10) ─────────────────────── */

/** "72/100", and "0/100" for a real zero; only a missing score is "unknown". */
export const attScore = (v: unknown): string => (attFin(v) ? `${v}/100` : 'unknown');

/** The served state. A pass must also carry `passed: true` and a fail `passed: false`; anything else is unknown. */
export function attSalesState(s: AttSales): string {
  if (!attStr(s.state)) return 'unknown';
  if (s.state === 'pass') return s.passed === true ? s.state : 'unknown';
  if (s.state === 'fail') return s.passed === false ? s.state : 'unknown';
  return s.state;
}

/** The served mark. Only a pass or a fail keeps its ✓ / ✗: a stale old pass prints "stale, was pass". */
export function attSalesMark(s: AttSales): string {
  const state = attSalesState(s);
  const mark = strOr(s.mark);
  if (state === 'pass' || state === 'fail') return mark ?? state;
  return mark && mark.startsWith(state) ? mark.replace(/[✓✗]\s*/g, '') : state;
}

/** One stored news report inside the 📰 News tab. */
export const attFudHref = (runId: string): string =>
  `/chart-maps?${new URLSearchParams([['tab', 'news'], [NEWS_VIEW_PARAM, NEWS_VIEW_FUD], [NEWS_RUN_PARAM, runId]])}`;

/** The served counts with plain labels, in reading order; a count that was not served is left out. */
const COUNT_LABELS: readonly (readonly [string, string])[] = [
  ['docs', 'names with analyst data on file'], ['with_target', 'with a target'], ['fetch_failed', 'target copy failed'],
  ['no_target', 'no target'], ['quarantined', 'held out, split on record'],
  ['scale_unverified', 'held out, price scale unverified'], ['price_jump_live', 'of those, on a live price jump'],
  ['no_price', 'no price'], ['split_ok', 'no split on record in the window read'], ['split_unverified', 'research only, split unverified'],
  ['priced_live', 'on a live quote'], ['priced_close', 'on a stored close'],
  ['copy_7d', 'recent copies (when we read them)'], ['copy_90d', 'copies past recent, not yet old'], ['copy_older', 'old copies'],
  ['firm_action_90d', 'latest single-firm action recent'], ['firm_action_older', 'latest single-firm action old'],
  ['firm_action_none', 'no dated action'], ['rating_known', 'rating known'], ['rating_high', 'rating high'],
  ['eps_count_on_file', 'with an EPS-estimate count'], ['coverage_unknown', 'target coverage unknown'], ['thin', 'thin coverage'],
  ['sales_pass', 'Bonde sales check: pass'], ['sales_fail', 'Bonde sales check: fail'],
  ['sales_pending', 'Bonde sales check: pending'], ['sales_stale', 'Bonde sales check: stale'],
  ['sales_unknown', 'Bonde sales check: unknown'],
];
export function attCounts(v: unknown): { key: string; text: string }[] {
  if (!isObj(v)) return [];
  return COUNT_LABELS.filter(([k]) => attFin(v[k])).map(([k, w]) => ({ key: k, text: `${attInt(v[k])} ${w}` }));
}

/* ── ADR, the overlap legs and the news links (follow-up spec §3.4 / §3.5) ── */

const adrOne = (pct: unknown, day: unknown, why: unknown): string => {
  const note = [attIsoDay(day) ?? (attFin(pct) ? 'day not on file' : null), strOr(why)].filter(attStr).join(', ');
  return `${attFin(pct) ? `${attRatio(pct)}%` : 'unknown'}${note ? ` (${note})` : ''}`;
};
/** Both ADR figures, each with its own day: "9.24% (2026-12-20) · our bars 8.47% (2026-12-24)". */
export const attAdrText = (c: AttContext): string =>
  `${adrOne(c.adr_pct, c.adr_as_of, c.adr_why)} · our bars ${adrOne(c.adr_bars_pct, c.adr_bars_day, null)}`;

const LEG_MARK: Record<string, { state: string; mark: string; words: string }> = {
  pass: { state: 'pass', mark: '✓', words: 'pass' },
  fail: { state: 'fail', mark: '✗', words: 'fail' },
  none_found: { state: 'none_found', mark: '○', words: 'no split on record, not proven' },
};
const LEG_UNKNOWN = { state: 'unknown', mark: '?', words: 'unknown' };
const BASIS_LEG = 'basis';
/** The served leg state as a mark and its spoken words. The split-record leg never reads pass or fail, whatever is served,
 *  and only that leg can read "no split on record". */
export function attLegMark(leg: AttLeg): { state: string; mark: string; words: string } {
  const m = attStr(leg.state) && Object.hasOwn(LEG_MARK, leg.state) ? LEG_MARK[leg.state] : undefined;
  return m && (leg.key === BASIS_LEG) === (m === LEG_MARK.none_found) ? m : LEG_UNKNOWN;
}

/** A stored link is opened only when it is a web address. */
export const attWebUrl = (url: unknown): string | null => (attStr(url) && /^https?:\/\//.test(url) ? url : null);

/* ── the card chart ───────────────────────────────────────────────────────── */

const MEAN_WORD = 'Mean target';
const MID_WORD = 'Midpoint';

/** The only two lines on the chart (HC13): the served mean target and the served midpoint. None unless the
 *  basis is held out for neither a split nor its price scale, and none without math. */
export function attChartLines(row: Pick<AttRow, 'target' | 'math' | 'basis'>): CmLine[] {
  if ((row.basis.state !== 'ok' && row.basis.state !== 'unverified') || !attFin(row.math.ratio)) return [];
  const out: CmLine[] = [];
  if (attFin(row.target.mean)) out.push({ price: row.target.mean, label: MEAN_WORD, tone: 'target' });
  if (attFin(row.math.midpoint)) out.push({ price: row.math.midpoint, label: MID_WORD, tone: 'neutral' });
  return out;
}

/** The served daily tile with its own bands, lines and curves emptied and only `lines` drawn. Never mutates `served`
 *  (it lives in a shared cache). */
export function attChartTile(served: ServedCardTile, lines: CmLine[]): CmTile {
  return { ...served, href: '', stats: [], why: '', bands: [], curves: [], lines };
}

/** One sentence per line that falls outside the chart's own scale (PatternChart's barDomain, same arguments). */
export function attOffChart(bars: CmBar[], lines: CmLine[]): string[] {
  if (!bars.length) return [];
  const d = barDomain(bars, [], lines);
  return lines.filter((l) => l.price > d.hi || l.price < d.lo)
    .map((l) => `${l.label} ${attUsd(l.price)} is ${l.price > d.hi ? 'above' : 'below'} this chart`);
}
