/* ✂️ Short-Term Cross (2026-12-30, spec st_cross rev 2 §3.9) — what GET /chart-maps/short-term-cross serves, read safely,
 * plus the page's own filters and sort. Pure. Research only, not measured.
 *
 * MISSING IS UNKNOWN: null never passes a filter and always sorts last. No cross, line, slope or rule is worked out here; the
 * filters compare served values only, and all of them start OFF. */

export const STC_PATH = '/chart-maps/short-term-cross';
export const STC_UNKNOWN = 'unknown';

export type StcPair = 'x930' | 'x921';
export type StcSpan = '9' | '21' | '30' | '50';
export type StcStamp = { date: string | null; ago: number | null };
export type StcRow = {
  symbol: string;
  name: string | null;
  industry: string | null;
  close: number | null;
  adv50: number | null;
  adr20: number | null;
  crosses: Record<StcPair, StcStamp | null>;
  at_cross: {
    pair: StcPair | null;
    slope: Record<StcSpan, number | null>;
    both_rising: boolean | null;
    all_rising: boolean | null;
    spread_pct: number | null;
    spread_back_pct: number | null;
    spread_state: string;
    macd_line: number | null;
    macd_state: string;
    vs_qqq: number | null;
    vs_industry: number | null;
  };
  pullback: { state: string; date: string | null; ago: number | null; failing: string[] };
  aggressive: boolean | null;
};
export type StcParams = {
  fast: number | null; slow: number | null; slow_alt: number | null; k: number | null; rs_sessions: number | null; window: number | null;
};
export type StcCounts = { scanned: number | null; listed: number | null; restarted: number | null; dropped: Record<string, number> };
export type StcPayload =
  | { status: 'off' }
  | {
    status: 'ready' | 'building' | 'error';
    label: string | null; as_of: string | null; expected_as_of: string | null; built_at: string | null;
    banner: string; measured: boolean; params: StcParams; counts: StcCounts | null; rows: StcRow[];
  };

/** Shown when an answer carries no banner of its own: the page is never without one. */
export const STC_BANNER = 'Research. Not measured yet. Being on this list says nothing about what the price will do.';
export const STC_PAIR_WORD: Record<StcPair, string> = { x930: '9×30', x921: '9×21' };
export const STC_SPANS: StcSpan[] = ['9', '21', '30', '50'];

const obj = (v: unknown): Record<string, unknown> => (v && typeof v === 'object' && !Array.isArray(v) ? v as Record<string, unknown> : {});
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const text = (v: unknown): string | null => (typeof v === 'string' && v.trim() ? v : null);
const flag = (v: unknown): boolean | null => (typeof v === 'boolean' ? v : null);
const pair = (v: unknown): StcPair | null => (v === 'x930' || v === 'x921' ? v : null);

function stamp(v: unknown): StcStamp | null {
  const o = obj(v);
  const s = { date: text(o.date), ago: num(o.ago) };
  return s.date === null && s.ago === null ? null : s;
}

function row(v: unknown): StcRow | null {
  const o = obj(v);
  const symbol = text(o.symbol);
  if (!symbol) return null;
  const c = obj(o.crosses);
  const a = obj(o.at_cross);
  const s = obj(a.slope);
  const p = obj(o.pullback);
  return {
    symbol, name: text(o.name), industry: text(o.industry), close: num(o.close), adv50: num(o.adv50), adr20: num(o.adr20),
    crosses: { x930: stamp(c.x930), x921: stamp(c.x921) },
    at_cross: {
      pair: pair(a.pair), slope: { 9: num(s['9']), 21: num(s['21']), 30: num(s['30']), 50: num(s['50']) },
      both_rising: flag(a.both_rising), all_rising: flag(a.all_rising),
      spread_pct: num(a.spread_pct), spread_back_pct: num(a.spread_back_pct), spread_state: text(a.spread_state) ?? STC_UNKNOWN,
      macd_line: num(a.macd_line), macd_state: text(a.macd_state) ?? STC_UNKNOWN, vs_qqq: num(a.vs_qqq), vs_industry: num(a.vs_industry),
    },
    pullback: {
      state: text(p.state) ?? STC_UNKNOWN, date: text(p.date), ago: num(p.ago),
      failing: Array.isArray(p.failing) ? p.failing.filter((x): x is string => text(x) !== null) : [],
    },
    aggressive: flag(o.aggressive),
  };
}

/** The answer, or null when it is not one. A `ready` answer without a list of rows is not one: never an empty list. */
export function stcPayload(j: unknown): StcPayload | null {
  const o = obj(j);
  if (o.status === 'off') return { status: 'off' };
  if (o.status !== 'ready' && o.status !== 'building' && o.status !== 'error') return null;
  if (o.status === 'ready' && !Array.isArray(o.rows)) return null;
  const p = obj(o.params);
  const c = obj(o.counts);
  const dropped = Object.entries(obj(c.dropped)).filter((e): e is [string, number] => num(e[1]) !== null);
  return {
    status: o.status, label: text(o.label), as_of: text(o.as_of), expected_as_of: text(o.expected_as_of), built_at: text(o.built_at),
    banner: text(o.banner) ?? STC_BANNER, measured: Object.keys(obj(o.measured)).length > 0,
    params: { fast: num(p.fast), slow: num(p.slow), slow_alt: num(p.slow_alt), k: num(p.k), rs_sessions: num(p.rs_sessions), window: num(p.window) },
    counts: Object.keys(c).length === 0 ? null
      : { scanned: num(c.scanned), listed: num(c.listed), restarted: num(c.restarted), dropped: Object.fromEntries(dropped) },
    rows: (Array.isArray(o.rows) ? o.rows : []).map(row).filter((r): r is StcRow => r !== null),
  };
}

/* ── filters ─────────────────────────────────────────────────────────────────────────────────────────────────────── */
export type StcToggle = 'rising' | 'macd' | 'qqq' | 'industry' | 'pullback' | 'shrinking' | 'all_rising';
export type StcFilters = { pair: StcPair | null; on: ReadonlySet<StcToggle>; spread: string };
export const STC_NO_FILTERS: StcFilters = { pair: null, on: new Set(), spread: '' };

const over = (v: number | null): boolean => v !== null && v > 0;
export const STC_TOGGLES: { key: StcToggle; label: string; passes: (r: StcRow) => boolean }[] = [
  { key: 'rising', label: 'Both EMAs rising', passes: (r) => r.at_cross.both_rising === true },
  { key: 'macd', label: 'MACD line above 0', passes: (r) => r.at_cross.macd_state === 'above' },
  { key: 'qqq', label: 'Stronger than QQQ', passes: (r) => over(r.at_cross.vs_qqq) },
  { key: 'industry', label: 'Stronger than its industry', passes: (r) => over(r.at_cross.vs_industry) },
  { key: 'pullback', label: 'Healthy pullback', passes: (r) => r.pullback.state === 'signal' },
  { key: 'shrinking', label: '9/21/50 spread shrinking', passes: (r) => r.at_cross.spread_state === 'narrowing' },
  { key: 'all_rising', label: '9, 21 and 50 all rising', passes: (r) => r.at_cross.all_rising === true },
];

/** The "spread at most" box. Empty = no filter. Anything but a plain number of 0 or more is `bad`, and filters nothing. */
export function stcSpreadMax(typed: string): { max: number | null; bad: boolean } {
  const t = typed.trim();
  if (!t) return { max: null, bad: false };
  return /^(\d+\.?\d*|\.\d+)$/.test(t) ? { max: Number(t), bad: false } : { max: null, bad: true };
}

export function stcFilter(rows: StcRow[], f: StcFilters): StcRow[] {
  const { max } = stcSpreadMax(f.spread);
  const wanted = STC_TOGGLES.filter((t) => f.on.has(t.key));
  return rows.filter((r) => (f.pair === null || r.crosses[f.pair] !== null)
    && wanted.every((t) => t.passes(r))
    && (max === null || (r.at_cross.spread_pct !== null && r.at_cross.spread_pct <= max)));
}

/* ── sort ────────────────────────────────────────────────────────────────────────────────────────────────────────── */
export type StcSortKey = 'symbol' | 'x930' | 'x921' | 'slope' | 'spread' | 'macd' | 'vs_qqq' | 'vs_industry' | 'pullback'
  | 'industry' | 'close' | 'adv50' | 'adr20';
export type StcSort = { key: StcSortKey; dir: 'asc' | 'desc' };

const VALUE: Record<StcSortKey, (r: StcRow) => number | string | null> = {
  symbol: (r) => r.symbol, x930: (r) => r.crosses.x930?.ago ?? null, x921: (r) => r.crosses.x921?.ago ?? null,
  slope: (r) => r.at_cross.slope['9'], spread: (r) => r.at_cross.spread_pct, macd: (r) => r.at_cross.macd_line,
  vs_qqq: (r) => r.at_cross.vs_qqq, vs_industry: (r) => r.at_cross.vs_industry,
  pullback: (r) => (r.pullback.state === 'signal' ? r.pullback.ago : null),
  industry: (r) => r.industry, close: (r) => r.close, adv50: (r) => r.adv50, adr20: (r) => r.adr20,
};
const START_ASC: ReadonlySet<StcSortKey> = new Set<StcSortKey>(['symbol', 'x930', 'x921', 'pullback', 'industry', 'spread']);

/** Sort a copy. `null` = the served order. A missing value is last both ways; ties go by symbol. */
export function stcSort(rows: StcRow[], sort: StcSort | null): StcRow[] {
  if (!sort) return rows.slice();
  const of = VALUE[sort.key];
  const sign = sort.dir === 'asc' ? 1 : -1;
  return rows.slice().sort((a, b) => {
    const x = of(a);
    const y = of(b);
    if (x === null || y === null) return x === y ? a.symbol.localeCompare(b.symbol) : x === null ? 1 : -1;
    const c = typeof x === 'string' ? x.localeCompare(String(y)) : x - Number(y);
    return c !== 0 ? sign * c : a.symbol.localeCompare(b.symbol);
  });
}

/** Header tap: first its own direction, then the other, then back to the served order. */
export function stcNextSort(cur: StcSort | null, key: StcSortKey): StcSort | null {
  const first: StcSort['dir'] = START_ASC.has(key) ? 'asc' : 'desc';
  if (!cur || cur.key !== key) return { key, dir: first };
  return cur.dir === first ? { key, dir: first === 'asc' ? 'desc' : 'asc' } : null;
}

/* ── words ───────────────────────────────────────────────────────────────────────────────────────────────────────── */
/** Words only: the limits themselves live in the engine, so none is typed again here. */
export const STC_TEST_WORD: Record<string, string> = {
  stack: 'EMA9 over EMA30 over the 50-day average', closes_above: 'most recent closes above the EMA9', fast_rising: 'an EMA9 that has not dipped lately',
  touch: 'a low near the EMA9 or EMA30', green_close: 'a close above its open and above the EMA9', light_volume: 'lighter volume than usual',
  after_cross: 'enough sessions after the cross', real_dip: 'a real dip from the high',
};
export const STC_DROP_WORD: Record<string, string> = {
  type: 'not a common stock or an ADR, or the type is unknown', price: 'under the price floor', dollar_volume: 'too few dollars traded a day',
  short: 'too few bars', shell: 'blank-check company', no_bars: 'no saved bars', stale: 'no bar of this session on file',
  split_unreadable: 'saved bars miss a split',
};

export function stcNum(v: number | null, dp = 2, unit = ''): string {
  return v === null ? STC_UNKNOWN : `${v.toFixed(dp)}${unit}`;
}
/** With its sign; what rounds to zero has none. */
export function stcSigned(v: number | null, dp = 2, unit = ''): string {
  if (v === null) return STC_UNKNOWN;
  const s = Math.abs(v).toFixed(dp);
  return `${Number(s) === 0 ? '' : v > 0 ? '+' : '−'}${s}${unit}`;
}
export function stcDollars(v: number | null): string {
  if (v === null || v < 0) return STC_UNKNOWN;
  if (v >= 1e9) return `$${(v / 1e9).toFixed(1)}B`;
  return v >= 1e6 ? `$${(v / 1e6).toFixed(1)}M` : `$${Math.round(v / 1e3)}K`;
}
/** "12-28" */
export function stcDay(iso: string | null): string {
  return /^\d{4}-(\d{2}-\d{2})/.exec(iso ?? '')?.[1] ?? STC_UNKNOWN;
}
export function stcAgo(ago: number | null): string {
  if (ago === null) return STC_UNKNOWN;
  return ago === 0 ? 'last close' : `${ago} session${ago === 1 ? '' : 's'} ago`;
}
export const stcYesNo = (v: boolean | null): string => (v === null ? STC_UNKNOWN : v ? 'yes' : 'no');
