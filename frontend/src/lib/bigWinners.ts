/* 🏆 Big winners — Stage 2 & Dual Momentum (2026-12-18, spec big winners rev 1 §3.8, WP-4 fe-page).
 *
 * Ajay 2026-12-18: "I wanna see all the winners like from S2 and Dual momentum and study their charts. Especially all
 * the one that have been more than double or triple... Can you give mea track record page with all winners from
 * beginning of this year please to Look at chart patterns really."
 *
 * The pure half of the page: the served payload of GET /sepa/big-winners read STRICTLY (a wrong shape → null, a
 * non-finite number → a null field, never a throw), the filter / sort / marks of the page, and three formatters. Every
 * word the page prints is served (title, lines, notes, labels); this file authors none of them except the three
 * transport words of BW_WORDS. Display only: a hindsight record, not a signal — nothing here rings, gates, scores,
 * sorts a board or adds a name to a lane. UNMEASURED. */
import type { TvcMark } from './tvcPreset';

export const BW_ROUTE = '/big-winners';
export const BW_PATH = '/sepa/big-winners';
export const BW_LINK_LABEL = '🏆 Big winners';
/** Rows drawn per "show more" in the All-members view. DRAWING — MINE. */
export const BW_PAGE_STEP = 200;
export const BW_WORDS = { loading: 'Loading the record…', failed: 'The record did not load.', retry: 'Try again' };

export type BwListKey = 'any' | 's2' | 'dm';
export type BwSortKey = 'multiple' | 'first' | 'double';
export type BwRowState = 'ok' | 'split_unadjusted' | 'no_bars';

export type BwBlock = {
  first_date: string;
  first_close: number | null;
  peak_date: string | null;
  peak_close: number | null;
  multiple: number | null;
  pct_peak: number | null;
  pct_last: number | null;
  sessions_to_peak: number | null;
  x2_date: string | null; x2_sessions: number | null;
  x3_date: string | null; x3_sessions: number | null;
  x5_date: string | null; x5_sessions: number | null;
  sessions_on: number | null;
  still_on: boolean;
  last_on: string | null;
  months_on: Array<[string, number]>;
  chart_from: string | null;
  carried: boolean;
};

export type BwRow = {
  symbol: string;
  is_etf: boolean;
  first_list: 's2' | 'dm';
  state: BwRowState;
  state_text: string | null;
  split_check: string | null;
  stale: boolean;
  stale_asof: string | null;
  ended: boolean;
  last_bar: string | null;
  last_close: number | null;
  winner: boolean;
  s2: BwBlock | null;
  dm: BwBlock | null;
};

export type BwChip = { key: string; min: number | null; label: string };
export type BwOption<K extends string> = { key: K; label: string };
export type BwMonth = { month: string; members: number | null; x2: number | null; x3: number | null; x2_pct: number | null; cmp_x2_pct: number | null };
export type BwBase = {
  members: number | null; measured: number | null; x2: number | null; x3: number | null; x5: number | null;
  withheld: number | null; unchecked: number | null; stale: number | null; one_session: number | null; carried: number | null;
  cmp: { x2_pct: number | null; x3_pct: number | null; x5_pct: number | null } | null;
  ever_rows: number | null; listed_pct: number | null; now_under_x2: number | null; now_under_first: number | null;
  by_month: BwMonth[];
  line: string | null;
};
export type BwMarkLabels = { s2: string; dm: string; carried_s2: string; carried_dm: string; x2: string; x3: string; peak: string };

export type BwPayload = {
  state: 'ok';
  year: number | null;
  prev_year: number | null;
  title: string;
  asof: string | null;
  first_session: string | null;
  carry_session: string | null;
  sessions: number | null;
  built_at: number | null;
  built_at_et: string | null;
  recorded_from: string | null;
  asof_line: string;
  hindsight_line: string;
  chips: BwChip[];
  lists: BwOption<BwListKey>[];
  sorts: BwOption<BwSortKey>[];
  base: Partial<Record<BwListKey, BwBase>>;
  labels: Record<string, string>;
  mark_labels: BwMarkLabels;
  notes: string[];
  counts: { members: number | null; winners: number | null; rows: number | null };
  rows_scope: 'all' | 'winners';
  rows: BwRow[];
  years: number[];
  chart_live_from: string | null;
};

/* ── strict readers ─────────────────────────────────────────────────── */

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => !!v && typeof v === 'object' && !Array.isArray(v);
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const str = (v: unknown): string | null => (typeof v === 'string' ? v : null);
const bool = (v: unknown): boolean => v === true;
const LIST_KEYS: ReadonlyArray<BwListKey> = ['any', 's2', 'dm'];
const SORT_KEYS: ReadonlyArray<BwSortKey> = ['multiple', 'first', 'double'];

function parseBlock(raw: unknown): BwBlock | null {
  if (!isObj(raw)) return null;
  const first = str(raw.first_date);
  if (!first) return null;
  const months: Array<[string, number]> = [];
  if (Array.isArray(raw.months_on)) {
    for (const m of raw.months_on) {
      if (Array.isArray(m) && typeof m[0] === 'string' && num(m[1]) !== null) months.push([m[0], m[1] as number]);
    }
  }
  return {
    first_date: first,
    first_close: num(raw.first_close),
    peak_date: str(raw.peak_date),
    peak_close: num(raw.peak_close),
    multiple: num(raw.multiple),
    pct_peak: num(raw.pct_peak),
    pct_last: num(raw.pct_last),
    sessions_to_peak: num(raw.sessions_to_peak),
    x2_date: str(raw.x2_date), x2_sessions: num(raw.x2_sessions),
    x3_date: str(raw.x3_date), x3_sessions: num(raw.x3_sessions),
    x5_date: str(raw.x5_date), x5_sessions: num(raw.x5_sessions),
    sessions_on: num(raw.sessions_on),
    still_on: bool(raw.still_on),
    last_on: str(raw.last_on),
    months_on: months,
    chart_from: str(raw.chart_from),
    carried: bool(raw.carried),
  };
}

function parseRow(raw: unknown): BwRow | null {
  if (!isObj(raw)) return null;
  const symbol = str(raw.symbol);
  if (!symbol) return null;
  const s2 = parseBlock(raw.s2);
  const dm = parseBlock(raw.dm);
  let first: 's2' | 'dm' | null = raw.first_list === 's2' || raw.first_list === 'dm' ? raw.first_list : null;
  if (!first || (first === 's2' ? !s2 : !dm)) first = s2 ? 's2' : dm ? 'dm' : null;
  if (!first) return null;
  const state: BwRowState = raw.state === 'ok' || raw.state === 'split_unadjusted' || raw.state === 'no_bars'
    ? raw.state : 'no_bars';
  return {
    symbol,
    is_etf: bool(raw.is_etf),
    first_list: first,
    state,
    state_text: str(raw.state_text),
    split_check: str(raw.split_check),
    stale: bool(raw.stale),
    stale_asof: str(raw.stale_asof),
    ended: bool(raw.ended),
    last_bar: str(raw.last_bar),
    last_close: num(raw.last_close),
    winner: bool(raw.winner),
    s2,
    dm,
  };
}

function parseBase(raw: unknown): BwBase | null {
  if (!isObj(raw)) return null;
  const cmp = isObj(raw.cmp) ? { x2_pct: num(raw.cmp.x2_pct), x3_pct: num(raw.cmp.x3_pct), x5_pct: num(raw.cmp.x5_pct) } : null;
  const by: BwMonth[] = [];
  if (Array.isArray(raw.by_month)) {
    for (const m of raw.by_month) {
      if (!isObj(m) || typeof m.month !== 'string') continue;
      by.push({ month: m.month, members: num(m.members), x2: num(m.x2), x3: num(m.x3), x2_pct: num(m.x2_pct), cmp_x2_pct: num(m.cmp_x2_pct) });
    }
  }
  return {
    members: num(raw.members), measured: num(raw.measured), x2: num(raw.x2), x3: num(raw.x3), x5: num(raw.x5),
    withheld: num(raw.withheld), unchecked: num(raw.unchecked), stale: num(raw.stale), one_session: num(raw.one_session),
    carried: num(raw.carried), cmp, ever_rows: num(raw.ever_rows), listed_pct: num(raw.listed_pct),
    now_under_x2: num(raw.now_under_x2), now_under_first: num(raw.now_under_first), by_month: by, line: str(raw.line),
  };
}

function strMap(raw: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  if (!isObj(raw)) return out;
  for (const [k, v] of Object.entries(raw)) if (typeof v === 'string') out[k] = v;
  return out;
}

/** Strict: a wrong shape → null; a non-finite number → a null field; never throws. Needs `state: 'ok'` and a `rows`
 *  array; a row with no symbol or no block is dropped. */
export function parseBigWinners(raw: unknown): BwPayload | null {
  try {
    if (!isObj(raw) || raw.state !== 'ok' || !Array.isArray(raw.rows)) return null;
    const rows: BwRow[] = [];
    for (const r of raw.rows) { const p = parseRow(r); if (p) rows.push(p); }
    const chips: BwChip[] = [];
    if (Array.isArray(raw.chips)) {
      for (const c of raw.chips) {
        if (isObj(c) && typeof c.key === 'string' && typeof c.label === 'string') chips.push({ key: c.key, min: num(c.min), label: c.label });
      }
    }
    const lists: BwOption<BwListKey>[] = [];
    if (Array.isArray(raw.lists)) {
      for (const l of raw.lists) {
        if (isObj(l) && LIST_KEYS.includes(l.key as BwListKey) && typeof l.label === 'string') lists.push({ key: l.key as BwListKey, label: l.label });
      }
    }
    const sorts: BwOption<BwSortKey>[] = [];
    if (Array.isArray(raw.sorts)) {
      for (const s of raw.sorts) {
        if (isObj(s) && SORT_KEYS.includes(s.key as BwSortKey) && typeof s.label === 'string') sorts.push({ key: s.key as BwSortKey, label: s.label });
      }
    }
    const base: Partial<Record<BwListKey, BwBase>> = {};
    if (isObj(raw.base)) {
      for (const k of LIST_KEYS) { const b = parseBase(raw.base[k]); if (b) base[k] = b; }
    }
    const ml = strMap(raw.mark_labels);
    const counts = isObj(raw.counts) ? raw.counts : {};
    const years: number[] = Array.isArray(raw.years) ? raw.years.map(num).filter((y): y is number => y !== null) : [];
    return {
      state: 'ok',
      year: num(raw.year),
      prev_year: num(raw.prev_year),
      title: str(raw.title) ?? '',
      asof: str(raw.asof),
      first_session: str(raw.first_session),
      carry_session: str(raw.carry_session),
      sessions: num(raw.sessions),
      built_at: num(raw.built_at),
      built_at_et: str(raw.built_at_et),
      recorded_from: str(raw.recorded_from),
      asof_line: str(raw.asof_line) ?? '',
      hindsight_line: str(raw.hindsight_line) ?? '',
      chips,
      lists,
      sorts,
      base,
      labels: strMap(raw.labels),
      mark_labels: {
        s2: ml.s2 ?? '', dm: ml.dm ?? '', carried_s2: ml.carried_s2 ?? '', carried_dm: ml.carried_dm ?? '',
        x2: ml.x2 ?? '', x3: ml.x3 ?? '', peak: ml.peak ?? '',
      },
      notes: Array.isArray(raw.notes) ? raw.notes.filter((n): n is string => typeof n === 'string') : [],
      counts: { members: num(counts.members), winners: num(counts.winners), rows: num(counts.rows) },
      rows_scope: raw.rows_scope === 'all' ? 'all' : 'winners',
      rows,
      years,
      chart_live_from: str(raw.chart_live_from),
    };
  } catch {
    return null;
  }
}

/* ── the page's views ───────────────────────────────────────────────── */

/** The row's block for a list; 'any' → the block of the list it was first listed on. */
export function bwBlock(row: BwRow, list: BwListKey): BwBlock | null {
  if (list === 'any') return row[row.first_list] ?? null;
  return row[list] ?? null;
}

/** Rows that HAVE the list's block; `min` null → all of them; else state ok and multiple ≥ min. */
export function bwFilter(rows: BwRow[], list: BwListKey, min: number | null): BwRow[] {
  return rows.filter((r) => {
    const b = bwBlock(r, list);
    if (!b) return false;
    if (min === null) return true;
    return r.state === 'ok' && b.multiple !== null && b.multiple >= min;
  });
}

type Key = number | string | null;
function cmpKey(a: Key, b: Key): number {
  if (a === b) return 0;
  if (a === null) return 1;      // nulls last
  if (b === null) return -1;
  return a < b ? -1 : 1;
}
const neg = (v: number | null): number | null => (v === null ? null : -v);

/** Stable, on the list's block, nulls last in every key. multiple (−multiple, first_date, symbol) · first (first_date,
 *  −multiple, symbol) · double (x2_sessions, −multiple, symbol). A row with no block for the list goes last. */
export function bwSort(rows: BwRow[], list: BwListKey, key: BwSortKey): BwRow[] {
  const keyed = rows.map((r, i) => {
    const b = bwBlock(r, list);
    let k: Key[];
    if (!b) k = [null, null, null];
    else if (key === 'first') k = [b.first_date, neg(b.multiple), r.symbol];
    else if (key === 'double') k = [b.x2_sessions, neg(b.multiple), r.symbol];
    else k = [neg(b.multiple), b.first_date, r.symbol];
    return { r, i, k, none: !b };
  });
  keyed.sort((a, b) => {
    if (a.none !== b.none) return a.none ? 1 : -1;
    for (let j = 0; j < a.k.length; j++) {
      const c = cmpKey(a.k[j], b.k[j]);
      if (c) return c;
    }
    return a.i - b.i;
  });
  return keyed.map((x) => x.r);
}

function firstMark(b: BwBlock, which: 's2' | 'dm', labels: BwMarkLabels): TvcMark {
  if (b.carried) return { date: b.first_date, text: which === 's2' ? labels.carried_s2 : labels.carried_dm, tone: 'carry' };
  return { date: b.first_date, text: which === 's2' ? labels.s2 : labels.dm, tone: which };
}

/** The chart marks of a row for a list: the first listing (tone `carry` when carried from the prior year), 2× / 3× and
 *  the peak from the list's block, then the OTHER list's first listing. A row whose state is not ok: listing marks only. */
export function bwMarks(row: BwRow, list: BwListKey, labels: BwMarkLabels): TvcMark[] {
  const own: 's2' | 'dm' = list === 'any' ? row.first_list : list;
  const b = row[own];
  const out: TvcMark[] = [];
  if (b) {
    out.push(firstMark(b, own, labels));
    if (row.state === 'ok') {
      if (b.x2_date) out.push({ date: b.x2_date, text: labels.x2, tone: 'level' });
      if (b.x3_date) out.push({ date: b.x3_date, text: labels.x3, tone: 'level' });
      if (b.peak_date) out.push({ date: b.peak_date, text: `${labels.peak} ${bwX(b.multiple)}`, tone: 'peak' });
    }
  }
  const other: 's2' | 'dm' = own === 's2' ? 'dm' : 's2';
  const ob = row[other];
  if (ob) out.push(firstMark(ob, other, labels));
  return out;
}

/** [C9] False only when the name ended before the chart's live window (the bars route would answer `empty`). */
export function bwChartable(row: BwRow, liveFrom: string | null): boolean {
  return !(row.ended && row.last_bar && liveFrom && row.last_bar < liveFrom);
}

/* ── formatters ─────────────────────────────────────────────────────── */

const DASH = '—';
const MINUS = '−';

/** 6.8343 → "×6.83"; null / non-finite → "—". */
export function bwX(m: number | null): string {
  return typeof m === 'number' && Number.isFinite(m) ? `×${m.toFixed(2)}` : DASH;
}

/** 583.4 → "+583%"; −87.2 → "−87%"; 0 → "0%"; null → "—". */
export function bwPct(p: number | null): string {
  if (typeof p !== 'number' || !Number.isFinite(p)) return DASH;
  const r = Math.round(p);
  if (r === 0) return '0%';
  return r > 0 ? `+${r}%` : `${MINUS}${Math.abs(r)}%`;
}

/** "2026-01-15" → "01-15"; null / malformed → "—". */
export function bwMd(iso: string | null): string {
  if (typeof iso !== 'string') return DASH;
  const m = /^\d{4}-(\d{2})-(\d{2})$/.exec(iso);
  return m ? `${m[1]}-${m[2]}` : DASH;
}
