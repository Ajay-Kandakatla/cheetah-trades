/* 📑 Filings tab — the pure half (2026-12-16, spec `filings` §3.6, WP-C).
 *
 * Ajay 2026-12-16: "track all the filings by this channels notification ... add them to a new tab and track their
 * progress from today in that tab keep track of the price create a table" · "please have themes for them if they are
 * in hot sectors ... with all the attributes we have in hot sectors like sales and eps and quality score and explosive
 * growth".
 *
 * 🔴 Outside Gajjala's playbook — a FACT TABLE. Nothing here is measured and nothing here ranks a post.
 *
 * Payload types (backend/filing_tracker/board.py `served`, spec §3.5), the fetch URL, the re-fetch cap, the filters,
 * the in-day sort and the cell formatters. PURE: no React, no clock, no fetch. Every count is served; the only numbers
 * this file computes are the filter line (distinct post ids left on screen) and the sort. */
import { defaultDirFor, nextSortState, HS_MAX_SORT_KEYS } from './hottestSort';
import type { HsSortDir, HsSortKey, HsSortState } from './hottestSort';

export const FILINGS_PATH = '/chart-maps/filings';
/** The page query key (board.py END_PARAM). */
export const FT_END_PARAM = 'end';
/** Most re-fetches in a row while the server says `poll.refreshing` (each after the served `retry_after_sec`).
 *  MINE, transport — spec §3.6 [C13]. */
export const FT_FAST_POLLS_MAX = 15;
/** The 🔥 Hottest chip label — equals backend rotation/heat.py HOT_LABEL (a test reads the source and pins it). */
export const FT_HOT_LABEL = '\u{1F525} hot sector';

export type FtKind = 'insider_buy' | 'cluster_buy' | 'insider_sell' | 'other';
export const FT_KINDS: readonly FtKind[] = ['insider_buy', 'cluster_buy', 'insider_sell', 'other'];

export type FtPx = {
  post?: number | null; post_first?: number | null; post_at_text?: string | null; post_age_sec?: number | null;
  post_reason?: string | null; st_stamp?: number | null;
  now?: number | null; now_kind?: string | null; now_at_text?: string | null; now_reason?: string | null;
  pct?: number | null; pct_reason?: string | null;
  hi?: number | null; hi_pct?: number | null; hi_on?: string | null;
  lo?: number | null; lo_pct?: number | null; lo_on?: string | null;
  through_text?: string | null; sessions?: number | null; tracking?: string | null;
};

export type FtHeat = {
  tone?: string | null; grain?: string | null; group?: string | null;
  rel_1d?: number | null; rel_5d?: number | null; rel_21d?: number | null;
  heat_window?: string | null; percentile?: number | null; thin?: boolean | null; n?: number | null;
  as_of?: string | null; bench?: string | null; text?: string | null;
};

export type FtThemeHeat = {
  group?: string | null; tone?: string | null; rel_1d?: number | null; rel_5d?: number | null; rel_21d?: number | null;
  percentile?: number | null; thin?: boolean | null; n?: number | null; text?: string | null;
};

export type FtFloat = { shares?: number | null; as_of?: string | null; stale?: boolean | null };

export type FtRow = {
  row_id: string; id: number; of_post?: number | null;
  posted_at?: string | null; posted_epoch?: number | null; time_et?: string | null; day_et?: string | null;
  kind?: string | null; cluster?: boolean | null; what?: string | null;
  symbol?: string | null; symbols?: string[] | null; who?: string | null;
  insiders_n?: number | null; forms_n?: number | null; filed_text?: string | null;
  shares?: number | null; value_usd?: number | null; insider_price?: number | null; insider_gap_pct?: number | null;
  link?: string | null; link_host?: string | null; body?: string | null;
  px?: FtPx | null;
  sector?: string | null; industry?: string | null; theme?: string | null;
  heat?: FtHeat | null; hot?: boolean | null; theme_heat?: FtThemeHeat | null; theme_hot?: boolean | null;
  fund?: Record<string, unknown> | null;
  market_cap?: number | null; small_cap?: boolean | null; float?: FtFloat | null;
};

export type FtPoll = {
  status?: string | null; stale?: boolean | null; refreshing?: boolean | null;
  reason?: string | null; reason_code?: string | null; last_ok_at?: string | null; last_ok_text?: string | null;
  gap_texts?: string[] | null; refresh_sec?: number | null; retry_after_sec?: number | null; text?: string | null;
};

export type FtWindow = {
  sessions?: number | null; first_day?: string | null; last_day?: string | null; latest?: boolean | null;
  older_end?: string | null; floor_day?: string | null;
};

export type FtDay = { day: string; label?: string | null; n?: number | null; counts?: Record<string, number> | null;
                      text?: string | null };

export type FtCounts = {
  posts?: { insider_buy?: number; cluster_buy?: number; insider_sell?: number; other?: number; total?: number };
  names?: { total?: number; hot?: number; theme_hot?: number; hot_any?: number; small_cap?: number;
            cap_unknown?: number };
};

export type FtCoverage = {
  names?: number; fund?: number; cap?: number; float?: number; float_fresh?: number; sector?: number; heat?: number;
  hot?: number; theme?: number; theme_hot?: number;
};

export type FtPayload = {
  tab?: string; label?: string; note?: string | null;
  as_of?: { built_at_text?: string | null; prices_text?: string | null; heat_as_of?: string | null } | null;
  poll?: FtPoll | null; window?: FtWindow | null; days?: FtDay[] | null; rows: FtRow[];
  counts?: FtCounts | null; small_cap?: { usd?: number | null; label?: string | null } | null;
  quality_info?: unknown; coverage?: FtCoverage | null;
};

export const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
export const str = (v: unknown): v is string => typeof v === 'string' && v.trim().length > 0;
const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);

/** The GET for one page: no `end` = the latest page. */
export function filingsUrl(api: string, end?: string | null): string {
  return `${api}${FILINGS_PATH}${str(end) ? `?${FT_END_PARAM}=${encodeURIComponent(end)}` : ''}`;
}

/** A payload, or null unless an object with a `rows` array (rows that are not objects with a row_id are dropped). */
export function ftPayload(j: unknown): FtPayload | null {
  if (!isObj(j) || !Array.isArray(j.rows)) return null;
  const rows = (j.rows as unknown[]).filter((r): r is FtRow => isObj(r) && str(r.row_id));
  return { ...(j as unknown as FtPayload), rows };
}

/** A served kind the table knows; anything else is drawn as Other. */
export function ftKind(v: unknown): FtKind {
  return (FT_KINDS as readonly unknown[]).includes(v) ? v as FtKind : 'other';
}

/* ── blanks: the reason words of an EMPTY price cell (spec §3.6 [C11b]) ───────────────────────────────────────── */
export const FT_PCT_REASON: Record<string, string> = {
  no_trade_since_post: 'no trade since the post yet',
  no_price_at_post: 'no price at the post',
  no_price: 'no price for this symbol',
  no_recent_price: 'not read since the last session — reading now',
};
export const FT_POST_REASON: Record<string, string> = {
  not_read_yet: 'not read yet',
  no_print_before_post: 'no print before the post',
  no_bars: 'no bars for this symbol',
  no_symbol: 'no symbol in the post',
};
export const FT_NOW_REASON: Record<string, string> = { no_price: 'no price for this symbol' };
/** Words under the Now price, by the served `now_kind` (rth = the regular session, no word). */
export const FT_NOW_KIND: Record<string, string> = {
  premarket: 'Pre-Market', rth: '', afterhours: 'After Hours', last_bar: 'last bar', last_close: 'last close',
  tracking_ended: 'tracking ended',
};

const reasonOf = (map: Record<string, string>, k: unknown, dflt: string): string =>
  (typeof k === 'string' && map[k]) || dflt;

/** Why the Price-at-post cell is empty. */
export function ftPostReason(r: FtRow): string {
  if (!str(r.symbol)) return FT_POST_REASON.no_symbol;
  return reasonOf(FT_POST_REASON, r.px?.post_reason, FT_POST_REASON.not_read_yet);
}
/** Why the % since post cell is empty. */
export function ftPctReason(r: FtRow): string {
  if (!str(r.symbol)) return FT_POST_REASON.no_symbol;
  if (!r.px) return FT_POST_REASON.not_read_yet;
  return reasonOf(FT_PCT_REASON, r.px.pct_reason, fin(r.px.post) ? FT_PCT_REASON.no_trade_since_post : ftPostReason(r));
}
/** Why the Now cell is empty. */
export function ftNowReason(r: FtRow): string {
  if (!str(r.symbol)) return FT_POST_REASON.no_symbol;
  if (!r.px) return FT_POST_REASON.not_read_yet;
  return reasonOf(FT_NOW_REASON, r.px.now_reason, FT_NOW_REASON.no_price);
}
/** Why the High / Low cell is empty. */
export function ftHiLoReason(r: FtRow): string {
  if (!str(r.symbol)) return FT_POST_REASON.no_symbol;
  if (!r.px) return FT_POST_REASON.not_read_yet;
  return fin(r.px.post) ? FT_PCT_REASON.no_trade_since_post : ftPostReason(r);
}
/** Why the insider's-gap line is empty. */
export function ftGapReason(r: FtRow): string {
  if (!fin(r.insider_price)) return 'no insider price in the post';
  return fin(r.px?.post_first) ? 'no gap' : ftPostReason(r);
}

/* ── formatters ─────────────────────────────────────────────────────────────────────────────────────────────── */
/** A price: 2 decimals at $1 and over, 4 below. Callers only pass a finite number (a blank is decided before). */
export function ftPrice(v: number): string {
  return Math.abs(v) >= 1 ? v.toFixed(2) : v.toFixed(4);
}
/** Signed percent with 2 decimals ("+20.00%"). */
export function ftPct(v: number): string {
  return `${v >= 0 ? '+' : ''}${v.toFixed(2)}%`;
}
/** Compact count: 4,261 · 14.7K · 1.02M · 3.1B. */
export function ftCount(v: number): string {
  const a = Math.abs(v);
  if (a >= 1e9) return `${+(v / 1e9).toFixed(2)}B`;
  if (a >= 1e6) return `${+(v / 1e6).toFixed(2)}M`;
  if (a >= 1e4) return `${+(v / 1e3).toFixed(1)}K`;
  return Math.round(v).toLocaleString('en-US');
}
/** How old our base bar was at the post: "5 s before" · "95 min before" · "4 h before" · "2 d before".
 *  A unit holds until two of the next unit (120 s, 120 min, 48 h). Null for a missing / negative age. */
export function ftAgeText(sec: unknown): string | null {
  if (!fin(sec) || sec < 0) return null;
  if (sec < 120) return `${Math.round(sec)} s before`;
  if (sec < 120 * 60) return `${Math.round(sec / 60)} min before`;
  if (sec < 48 * 3600) return `${Math.round(sec / 3600)} h before`;
  return `${Math.round(sec / 86400)} d before`;
}

/* ── filters (spec §3.6) ────────────────────────────────────────────────────────────────────────────────────── */
export type FtFilters = { kinds: FtKind[]; hot: boolean; small: boolean };
export const FT_NO_FILTERS: FtFilters = { kinds: [], hot: false, small: false };

export const ftFilterOn = (f: FtFilters): boolean => f.kinds.length > 0 || f.hot || f.small;

/** Kind chips OR together (none on = every kind); the hot and small-cap chips AND on top. The hot chip keeps a name
 *  whose sector is hot OR whose curated theme is hot. */
export function ftFilter(rows: FtRow[], f: FtFilters): FtRow[] {
  return rows.filter((r) => (f.kinds.length === 0 || f.kinds.includes(ftKind(r.kind)))
    && (!f.hot || r.hot === true || r.theme_hot === true)
    && (!f.small || r.small_cap === true));
}

/** Distinct POSTS among the rows (three rows of one several-symbol post = 1). */
export function ftPostCount(rows: FtRow[]): number {
  return new Set(rows.map((r) => r.id)).size;
}

/* ── sort (inside each day) ─────────────────────────────────────────────────────────────────────────────────── */
export type FtSortKey = 'time' | 'symbol' | 'shares' | 'value_usd' | 'insider_price' | 'post' | 'now' | 'pct'
  | 'hilo' | 'heat' | 'sales_yoy' | 'q_eps_yoy' | 'net_margin' | 'eq_score' | 'next_earnings' | 'market_cap'
  | 'float';
export type FtSortState = { sort: FtSortKey; dir: HsSortDir; thenBy: { key: FtSortKey; dir: HsSortDir }[] };

/** One header click on the 🔥 Hottest rule (lib/hottestSort.nextSortState, unchanged): plain = this key alone,
 *  additive (shift / ⌘ / ctrl) = a tie-break, up to HS_MAX_SORT_KEYS. No sort yet = the served order, so the first
 *  click of either kind starts at the key's default direction. */
export function ftNextSort(s: FtSortState | null, key: FtSortKey, additive: boolean): FtSortState {
  if (!s) return { sort: key, dir: defaultDirFor(key), thenBy: [] };
  return nextSortState(s as HsSortState, key, additive, HS_MAX_SORT_KEYS) as FtSortState;
}

const num = (v: unknown): number | null => (fin(v) ? v : null);
const fundNum = (r: FtRow, k: string): number | null => (isObj(r.fund) ? num(r.fund[k]) : null);

/** The value a column sorts on; null = missing (sorts last both ways). */
export function ftSortValue(r: FtRow, key: FtSortKey): number | string | null {
  switch (key) {
    case 'time': return num(r.posted_epoch);
    case 'symbol': return str(r.symbol) ? r.symbol : null;
    case 'shares': return num(r.shares);
    case 'value_usd': return num(r.value_usd);
    case 'insider_price': return num(r.insider_price);
    case 'post': return num(r.px?.post);
    case 'now': return num(r.px?.now);
    case 'pct': return num(r.px?.pct);
    case 'hilo': return num(r.px?.hi_pct);
    case 'heat': return num(r.heat?.rel_5d);
    case 'sales_yoy': case 'q_eps_yoy': case 'net_margin': case 'eq_score': return fundNum(r, key);
    case 'next_earnings': {
      const v = isObj(r.fund) ? r.fund.next_earnings : null;
      return str(v) ? v : null;
    }
    case 'market_cap': return num(r.market_cap);
    case 'float': return num(r.float?.shares);
    default: return null;
  }
}

/** Rows ordered by the plan; a missing value is LAST in both directions (the rotation/hottest.py rule); ties keep
 *  the served order. Null plan = the served order. Never drops or adds a row. */
export function ftSortRows(rows: FtRow[], s: FtSortState | null): FtRow[] {
  if (!s) return rows.slice();
  const keys: HsSortKey[] = [{ key: s.sort, dir: s.dir }, ...s.thenBy];
  const idx = new Map(rows.map((r, i) => [r, i]));
  return rows.slice().sort((a, b) => {
    for (const k of keys) {
      const va = ftSortValue(a, k.key as FtSortKey);
      const vb = ftSortValue(b, k.key as FtSortKey);
      if (va === null && vb === null) continue;
      if (va === null) return 1;
      if (vb === null) return -1;
      const c = typeof va === 'number' && typeof vb === 'number'
        ? va - vb : String(va).localeCompare(String(vb));
      if (c !== 0) return k.dir === 'asc' ? c : -c;
    }
    return (idx.get(a) ?? 0) - (idx.get(b) ?? 0);
  });
}

export type FtDayGroup = { day: string; label: string; text: string | null; rows: FtRow[] };

/** Day groups, newest first: the served `days` order, then any day the rows carry that `days` does not (newest
 *  first). The sort runs INSIDE each day — a row never moves to another day. A day with no row left is dropped. */
export function ftDayGroups(rows: FtRow[], days: FtDay[] | null | undefined, s: FtSortState | null): FtDayGroup[] {
  const by = new Map<string, FtRow[]>();
  for (const r of rows) {
    const d = str(r.day_et) ? r.day_et : '';
    if (!by.has(d)) by.set(d, []);
    by.get(d)!.push(r);
  }
  const served = (Array.isArray(days) ? days : []).filter((d) => isObj(d) && str(d.day));
  const order = served.map((d) => d.day);
  const extra = [...by.keys()].filter((d) => !order.includes(d)).sort().reverse();
  const meta = new Map(served.map((d) => [d.day, d]));
  return [...order, ...extra]
    .filter((d) => (by.get(d) ?? []).length > 0)
    .map((d) => {
      const m = meta.get(d);
      return {
        day: d,
        label: m && str(m.label) ? m.label : d,
        text: m && str(m.text) ? m.text : null,
        rows: ftSortRows(by.get(d) ?? [], s),
      };
    });
}

/** "{i} of {n}" for a row of a several-symbol post (its place in the post's symbols), else null. */
export function ftOfPost(r: FtRow): string | null {
  const n = r.of_post;
  if (!fin(n) || n < 2 || !str(r.symbol) || !Array.isArray(r.symbols)) return null;
  const i = r.symbols.indexOf(r.symbol);
  return i >= 0 ? `${i + 1} of ${n}` : null;
}

/** A link we may draw: https only. */
export const ftSafeLink = (v: unknown): v is string => typeof v === 'string' && v.startsWith('https://');
