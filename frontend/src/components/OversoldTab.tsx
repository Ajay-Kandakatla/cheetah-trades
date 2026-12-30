/* OversoldTab — 🪫 Oversold tab on Chart Maps (2026-12-09, oversold spec §3.4).
 *
 * Ajay 2026-12-09: "can you create me an over sold tab based on RSI or some research bunch of people have been using
 * that word even Pankaj I would like to know which ones are over sold look at Long term and Explosive and some good
 * small caps you researched to be considered in for over sold tab" · "Just display only and also add SOXL in to that
 * list" · "Whole scan universe".
 *
 * TABLE ONLY — no tiles, no cards. ONE read-only GET (GET /chart-maps/oversold, backend chart_maps/oversold_tab.py) on
 * mount and again when the ETF toggle flips (?etfs=1). While the server is still building (`status: 'warming'`) it is
 * asked again after the SERVED `retry_sec`, at most OS_WARM_TRIES times; a `ready` answer is never polled.
 * Every rule, number, count, sentence and source is served: the rule chips (`rules[].chip`), the tags on each row, the
 * counts, the headline and every fold line. The FE types no RSI level, no average length and no liquidity floor — it
 * only formats, filters on served flags and sorts.
 *
 * The fold (StudyNote, closed by default) keeps the served headline visible and holds every `lines.*` sentence, the two
 * source links and the names that could not be read (grouped by state, each with its served reason). The count line
 * under it carries counts and dates only. Faults, warming and a stale scan stay outside the fold.
 *
 * Sort: the served order by default (his lists first, then the lowest RSI-14). A header tap sorts by that column (the
 * RSI columns start lowest first), a second tap flips it, a third tap returns to the served order. A missing value
 * sorts last both ways; ties go symbol A→Z. Client-side only.
 * No house chips on this tab are mounted as components — a table only: the 🩳 Short interest column prints the SERVED
 * chip text (the 📋 All strategies precedent), so the chip's own request path, which queues a share-count fetch, is never
 * called; the RSI sort orders this table, so there is no 🧨 ordering toggle either.
 * One exception: the 🔭 analyst chip, his ask 2026-12-27.
 *
 * 🩳 Short interest (2026-12-09, his "Now sort by most over sold with high short interest." · "yes"). Each row carries
 * the served `si` cell: the served mark, the house chip text verbatim, the served note and the house hover. No record →
 * an EMPTY cell (never a zero, never a dash). One more chip group, shown only when the served `si_view` is ready: All /
 * the served label. That view IS the served `si_view.order` — the FE types no cut, compares no %, reads no float flag.
 * When it is on, ONE served counts-and-dates line sits under the chips; every sentence about it is a served
 * `lines.short_interest` string inside the fold. An unread short-interest build shows the served fault outside the fold
 * and no chip group. The header tap on the column sorts by the served `si.pct` (highest first). The view is not
 * remembered: the tab always opens on the served default order.
 * Relative volume (spec_rvol): the same GET may carry `rvol`; then four served columns follow the dollar-volume
 * column (no sort on them) and one line names the shown rows that crossed. No `rvol` → nothing is added.
 * Outside Gajjala's playbook. Display only — nothing here has measured an edge. Not advice. */
import { Fragment, useEffect, useMemo, useState } from 'react';
import { API } from '../lib/apiBase';
import { TAB_META } from '../lib/chartMaps';
import { TickerLink } from './TickerLink';
import { AnalystTargetChip } from './AnalystTargetChip';
import { LeveragedBadge } from './LeveragedBadge';
import { StudyNote } from './StudyNote';
import { haDollars } from './HighAdrTab';
import { RvolCells, RvolCrossedLine, RvolFoldLines, RvolHeadCells, RvolNote } from './RvolObsCells';
import { rvolBlock, rvolFault } from '../lib/rvolObs';
import '../styles/oversold.css';

export const OVERSOLD_PATH = '/chart-maps/oversold';
/** Most re-GETs while the server builds the table (each after the served `retry_sec`). */
export const OS_WARM_TRIES = 24;

export type OsState = 'ok' | 'no_bars' | 'stale' | 'suspect';

export type OsRow = {
  symbol: string;
  name?: string | null;
  cohorts: string[];
  lt_lists?: string[];
  pinned?: boolean;
  is_etf?: boolean;
  state: OsState | string;
  note?: string | null;
  close: number | null;
  as_of: string | null;
  n_bars?: number | null;
  rsi14: number | null;
  rsi2: number | null;
  sma200?: number | null;
  above_200?: boolean | null;
  pct_vs_200: number | null;
  chg_pct: number | null;
  tags: string[];
  liquid: boolean | null;
  avg_dollar_vol: number | null;
  stage: number | null;
  rs_rank?: number | null;
  sector?: string | null;
  in_scan?: 'row' | 'skipped' | 'no' | string;
  scan_note?: string | null;
  si?: OsSi | null;
};

/** The served 🩳 cell of a row (backend chart_maps/oversold_si.py `ROW_KEYS`). Printed verbatim, never recomputed. */
export type OsSi = {
  state: 'ok' | 'stale' | 'no_float' | 'no_pct' | string;
  pct: number | null;
  headline_basis?: string | null;
  high?: boolean;
  unconfirmed?: boolean;
  contested?: boolean;
  checked?: boolean;
  mark?: string | null;
  tier?: string | null;
  float_check?: string | null;
  settlement_date?: string | null;
  chip: string;
  note?: string | null;
  title?: string | null;
};

/** The served 🩳 view block (`si_view`). The FE reads `label`, `column`, `state`, `order`, `count_line`, `fault`. */
export type OsSiView = {
  key?: string;
  label: string;
  column?: string;
  state: 'ready' | 'unread' | string;
  cut_pct?: number;
  order: string[];
  counts?: Record<string, number>;
  settlements?: string[];
  next_settlement_date?: string | null;
  next_due_on?: string | null;
  past_due?: boolean;
  due_line?: string;
  count_line?: string;
  fault?: string | null;
};

export type OsRule = {
  key: string;
  chip: string;
  period?: number;
  below?: number;
  trend_sma?: number;
  exit_sma?: number;
  source?: string;
  url?: string;
};

export type OsCohort = {
  key: string;
  names?: number;
  read?: number;
  not_read?: number;
  listed?: number;
  as_of?: string | null;
  state?: string;
  reason?: string | null;
};

export type OsCounts = {
  universe?: number; read?: number; no_bars?: number; stale?: number; suspect?: number; short_200?: number;
  listed?: number; wilder?: number; connors?: number; both?: number; thin?: number; liquid?: number;
  hidden_etfs?: number; etfs_shown?: number; unread_unnamed?: number;
};

export type OsUnread = { symbol: string; cohorts?: string[]; state: string; reason?: string | null };

export type OsLines = {
  playbook?: string;
  definition?: string[];
  measured?: string[];
  unmeasured?: string;
  pinned?: string;
  order?: string;
  data?: string[];
  [k: string]: string | string[] | undefined;
};

export type OsPayload = {
  status: 'ready' | 'warming' | 'error';
  tab?: string;
  label?: string;
  session?: string;
  expected_as_of?: string | null;
  built_at?: string | null;
  stale_scan?: boolean;
  scan_as_of?: string | null;
  scan_session?: string | null;
  scan_ahead?: boolean;
  retry_sec?: number;
  reason?: string | null;
  rules?: OsRule[];
  cohorts?: OsCohort[];
  counts?: OsCounts;
  headline?: string;
  lines?: OsLines;
  rows: OsRow[];
  unread?: OsUnread[];
  display_only?: boolean;
  si_view?: OsSiView | null;
  /** The served relative-volume block (lib/rvolObs.ts reads it); absent on an older API. */
  rvol?: unknown;
};

export type OsSortKey =
  | 'symbol' | 'rsi14' | 'rsi2' | 'pct_vs_200' | 'close' | 'chg_pct' | 'avg_dollar_vol' | 'stage' | 'as_of' | 'si_pct';
export type OsSort = { key: OsSortKey; dir: 'asc' | 'desc' };
export type OsFilter = { cohort: string; rule: string; liquidOnly: boolean };
export const OS_ALL = 'all';
export const OS_ANY = 'any';
export const OS_DEFAULT_FILTER: OsFilter = { cohort: OS_ALL, rule: OS_ANY, liquidOnly: false };

const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const str = (v: unknown): v is string => typeof v === 'string' && v.length > 0;
const arr = <T,>(v: unknown): T[] => (Array.isArray(v) ? (v as T[]) : []);

/** Keys whose value is DERIVED from the bars — never printed (and sorted as missing) on a row that was not read. */
const DERIVED: ReadonlySet<OsSortKey> = new Set<OsSortKey>(['rsi14', 'rsi2', 'pct_vs_200', 'chg_pct', 'avg_dollar_vol']);
const isRead = (r: OsRow): boolean => r.state === 'ok';

/** Client-side filter on served flags only. The three groups combine (AND). "Liquid only" keeps `liquid === true`:
 *  a `null` (too young to say) is not liquid. */
export function osFilterRows(rows: OsRow[], f: OsFilter): OsRow[] {
  return rows.filter((r) => {
    if (f.cohort !== OS_ALL && !arr<string>(r.cohorts).includes(f.cohort)) return false;
    if (f.rule !== OS_ANY && !arr<string>(r.tags).includes(f.rule)) return false;
    if (f.liquidOnly && r.liquid !== true) return false;
    return true;
  });
}

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const strOrNull = (v: unknown): string | null => (str(v) ? v : null);

export type OsSiCell = {
  text: string; note: string | null; mark: string | null; title: string | null; state: string | null; tier: string | null;
};

/** The 🩳 cell to print: null unless an object whose `chip` is a non-empty string (→ an EMPTY cell). Every string is
 *  the served one, verbatim; a non-string `note` / `mark` / `title` / `tier` / `state` → null. */
export function osSiCell(si: unknown): OsSiCell | null {
  if (!isObj(si) || !str(si.chip)) return null;
  return {
    text: si.chip, note: strOrNull(si.note), mark: strOrNull(si.mark), title: strOrNull(si.title),
    state: strOrNull(si.state), tier: strOrNull(si.tier),
  };
}

/** The served `si.pct` when it is a finite number, else null (the header sort's value; never typed, never derived). */
export function osSiPct(r: OsRow): number | null {
  const si: unknown = r?.si;
  if (!isObj(si)) return null;
  return fin(si.pct) ? si.pct : null;
}

/** The served `si_view`, or null unless an object with a non-empty string `label` and an array `order`. `order`
 *  keeps strings only; the input is never mutated. */
export function osSiView(v: unknown): OsSiView | null {
  if (!isObj(v) || !str(v.label) || !Array.isArray(v.order)) return null;
  return {
    ...(v as unknown as OsSiView),
    label: v.label,
    column: str(v.column) ? v.column : undefined,
    state: str(v.state) ? v.state : 'unread',
    order: (v.order as unknown[]).filter(str),
    count_line: str(v.count_line) ? v.count_line : undefined,
    fault: str(v.fault) ? v.fault : null,
  };
}

/** The rows the served view names, in the served `order`, each once; a symbol that is not a row is skipped. It
 *  compares no number and reads no flag — the server decided membership and order. */
export function osSiViewRows(rows: OsRow[], view: OsSiView | null): OsRow[] {
  if (!view || !Array.isArray(rows)) return [];
  const bySym = new Map<string, OsRow>();
  for (const r of rows) if (r && str(r.symbol) && !bySym.has(r.symbol)) bySym.set(r.symbol, r);
  const out: OsRow[] = [];
  const seen = new Set<string>();
  for (const s of arr<unknown>(view.order)) {
    if (!str(s) || seen.has(s)) continue;
    const r = bySym.get(s);
    if (!r) continue;
    seen.add(s);
    out.push(r);
  }
  return out;
}

/** Sort a copy. `null` = the served order, untouched. Missing values LAST both ways; ties symbol A→Z. */
export function osSortRows(rows: OsRow[], sort: OsSort | null): OsRow[] {
  if (!sort) return rows.slice();
  const sign = sort.dir === 'asc' ? 1 : -1;
  const val = (r: OsRow): number | string | null => {
    if (sort.key === 'si_pct') return osSiPct(r);
    if (DERIVED.has(sort.key) && !isRead(r)) return null;
    const v = r[sort.key];
    if (sort.key === 'symbol' || sort.key === 'as_of') return str(v) ? v : null;
    return fin(v) ? v : null;
  };
  return rows.slice().sort((a, b) => {
    const va = val(a);
    const vb = val(b);
    if (va === null && vb === null) return a.symbol.localeCompare(b.symbol);
    if (va === null) return 1;
    if (vb === null) return -1;
    const c = typeof va === 'string' ? va.localeCompare(vb as string) : (va as number) - (vb as number);
    return c !== 0 ? sign * c : a.symbol.localeCompare(b.symbol);
  });
}

const START_ASC: ReadonlySet<OsSortKey> = new Set<OsSortKey>(['symbol', 'rsi14', 'rsi2']);

/** Header tap: a new column starts at its first direction (RSI and symbol ascending, the rest descending); the second
 *  tap flips it; the third returns to the served order (`null`). */
export function osNextSort(cur: OsSort | null, key: OsSortKey): OsSort | null {
  const first: OsSort['dir'] = START_ASC.has(key) ? 'asc' : 'desc';
  if (!cur || cur.key !== key) return { key, dir: first };
  if (cur.dir === first) return { key, dir: first === 'asc' ? 'desc' : 'asc' };
  return null;
}

const LINE_ORDER = ['playbook', 'definition', 'measured', 'unmeasured', 'pinned', 'order', 'data'];

/** Every served `lines.*` string, flattened, in the spec's order; any key the server adds later comes after. */
export function osLineStrings(lines: unknown): string[] {
  if (!lines || typeof lines !== 'object') return [];
  const o = lines as Record<string, unknown>;
  const keys = [...LINE_ORDER.filter((k) => k in o), ...Object.keys(o).filter((k) => !LINE_ORDER.includes(k))];
  const out: string[] = [];
  for (const k of keys) {
    const v = o[k];
    if (str(v)) out.push(v);
    else for (const s of arr<unknown>(v)) if (str(s)) out.push(s);
  }
  return out;
}

/** "12-08" from an ISO date / datetime; null when unreadable. */
export function osMonthDay(iso: unknown): string | null {
  if (!str(iso)) return null;
  const m = /^\d{4}-(\d{2})-(\d{2})/.exec(iso);
  return m ? `${m[1]}-${m[2]}` : null;
}

/** "12-09 16:32" — the scan time in ET; null when unreadable. */
export function osScanStamp(iso: unknown): string | null {
  if (!str(iso)) return null;
  const d = new Date(iso);
  if (!Number.isFinite(d.getTime())) return null;
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  }).formatToParts(d);
  const g = (t: string) => parts.find((p) => p.type === t)?.value ?? '';
  return `${g('month')}-${g('day')} ${g('hour')}:${g('minute')}`;
}

const int = (v: unknown): string => (fin(v) ? Math.round(v).toLocaleString('en-US') : '—');
const num = (v: unknown, dp = 2): string => (fin(v) ? v.toFixed(dp) : '—');
const pct = (v: unknown): string => (fin(v) ? `${v > 0 ? '+' : ''}${v.toFixed(2)}%` : '—');

const firstToken = (label: string): string => label.split(' ')[0] || label;
const COHORT_LABEL: Record<string, string> = {
  long_term: TAB_META.long_term.label,
  explosive: TAB_META.growth.label,
  added: '\u{1F4CC} Added',
  scan: 'Scan',
};
const COHORT_MARK: Record<string, string> = {
  long_term: firstToken(TAB_META.long_term.label),
  explosive: firstToken(TAB_META.growth.label),
  added: '\u{1F4CC}',
};
const cohortLabel = (k: string): string => COHORT_LABEL[k] ?? k;

const STATE_ORDER = ['no_bars', 'stale', 'suspect'];
const STATE_HEAD: Record<string, string> = {
  no_bars: 'No cached bars',
  stale: 'Bars end before the last session',
  suspect: 'One-session price jump',
};

type Load =
  | { phase: 'loading' }
  | { phase: 'failed' }
  | { phase: 'warming'; exhausted: boolean }
  | { phase: 'loaded'; p: OsPayload };

type Col = { key: string; label: string; sort?: OsSortKey; cls?: string };

export default function OversoldTab() {
  const [etfs, setEtfs] = useState(false);
  const [load, setLoad] = useState<Load>({ phase: 'loading' });
  const [sort, setSort] = useState<OsSort | null>(null);
  const [filter, setFilter] = useState<OsFilter>(OS_DEFAULT_FILTER);
  const [siOn, setSiOn] = useState(false);

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let tries = 0;
    const get = () => {
      fetch(`${API}${OVERSOLD_PATH}?etfs=${etfs ? 1 : 0}`, { credentials: 'include', cache: 'no-store' })
        .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
        .then((j) => {
          if (!alive) return;
          const ok = j && typeof j === 'object'
            && (j.status === 'ready' || j.status === 'warming' || j.status === 'error');
          if (!ok) { setLoad({ phase: 'failed' }); return; }
          if (j.status === 'warming') {
            const sec = fin(j.retry_sec) && j.retry_sec > 0 ? j.retry_sec : null;
            if (sec !== null && tries < OS_WARM_TRIES) {
              tries += 1;
              setLoad({ phase: 'warming', exhausted: false });
              timer = setTimeout(get, sec * 1000);
            } else {
              setLoad({ phase: 'warming', exhausted: true });
            }
            return;
          }
          setLoad({ phase: 'loaded', p: { ...j, rows: arr<OsRow>(j.rows) } });
        })
        .catch(() => { if (alive) setLoad({ phase: 'failed' }); });
    };
    setLoad({ phase: 'loading' });
    get();
    return () => { alive = false; if (timer) clearTimeout(timer); };
  }, [etfs]);

  const p = load.phase === 'loaded' ? load.p : null;
  const rules = useMemo(() => arr<OsRule>(p?.rules).filter((r) => r && str(r.key) && str(r.chip)), [p]);
  const ruleChip = useMemo(() => new Map(rules.map((r) => [r.key, r.chip])), [rules]);
  const siv = useMemo(() => osSiView(p?.si_view), [p]);
  const siReady = siv !== null && siv.state === 'ready';
  const siViewOn = siOn && siReady;
  const rows = useMemo(() => {
    if (!p) return [];
    const base = siViewOn ? osSiViewRows(p.rows, siv) : p.rows;
    return osSortRows(osFilterRows(base, filter), sort);
  }, [p, filter, sort, siViewOn, siv]);

  if (load.phase === 'loading') {
    return <div className="os-board" data-state="loading"><p className="os-muted">Loading the Oversold table…</p></div>;
  }
  if (load.phase === 'warming') {
    return (
      <div className="os-board" data-state="warming">
        <p className="os-muted" data-testid="os-warming">
          {load.exhausted ? 'Still building the Oversold table — reopen the tab in a minute.' : 'Building the Oversold table…'}
        </p>
      </div>
    );
  }
  if (load.phase === 'failed' || !p) {
    return <div className="os-board" data-state="error"><p className="os-error">Could not load the Oversold table.</p></div>;
  }
  if (p.status === 'error') {
    return (
      <div className="os-board" data-state="error">
        <p className="os-error" data-testid="os-error">
          Could not build the Oversold table.{str(p.reason) ? ` ${p.reason}` : ''}
        </p>
      </div>
    );
  }

  const c: OsCounts = p.counts && typeof p.counts === 'object' ? p.counts : {};
  const notRead = (fin(c.no_bars) ? c.no_bars : 0) + (fin(c.stale) ? c.stale : 0) + (fin(c.suspect) ? c.suspect : 0);
  const through = osMonthDay(p.expected_as_of);
  const scanStamp = p.scan_ahead === true ? osScanStamp(p.scan_as_of) : null;
  const hidden = fin(c.hidden_etfs) ? c.hidden_etfs : 0;
  const unnamed = fin(c.unread_unnamed) ? c.unread_unnamed : 0;
  const lineStrings = osLineStrings(p.lines);
  const cohorts = arr<OsCohort>(p.cohorts).filter((x) => x && str(x.key));
  const unread = arr<OsUnread>(p.unread).filter((u) => u && str(u.symbol));
  const unreadStates = [...STATE_ORDER, ...unread.map((u) => u.state).filter((s) => !STATE_ORDER.includes(s))]
    .filter((s, i, a) => a.indexOf(s) === i)
    .filter((s) => unread.some((u) => u.state === s));
  const trendSma = rules.map((r) => r.trend_sma).find(fin);
  const cols: Col[] = [
    { key: 'symbol', label: 'Symbol', sort: 'symbol' },
    { key: 'list', label: 'List' },
    { key: 'rsi14', label: 'RSI-14', sort: 'rsi14', cls: 'os-num' },
    { key: 'rsi2', label: 'RSI-2', sort: 'rsi2', cls: 'os-num' },
    { key: 'pct_vs_200', label: trendSma !== undefined ? `vs ${trendSma}-day %` : 'vs trend average %', sort: 'pct_vs_200', cls: 'os-num' },
    { key: 'rule', label: 'Rule' },
    { key: 'close', label: 'Last', sort: 'close', cls: 'os-num' },
    { key: 'chg_pct', label: 'Day %', sort: 'chg_pct', cls: 'os-num' },
    { key: 'avg_dollar_vol', label: '$ vol 50d', sort: 'avg_dollar_vol', cls: 'os-num' },
    { key: 'stage', label: 'Stage', sort: 'stage', cls: 'os-num' },
    { key: 'as_of', label: 'As of', sort: 'as_of', cls: 'os-num' },
    { key: 'si', label: siv?.column ?? 'Short interest', sort: 'si_pct', cls: 'os-si-head' },
  ];
  const rv = rvolBlock(p.rvol);
  const siFault = siv !== null && !siReady && str(siv.fault) ? siv.fault : null;
  const chip = (on: boolean, testId: string, label: string, onClick: () => void) => (
    <button key={testId} type="button" className={`os-chip${on ? ' os-chip-on' : ''}`} aria-pressed={on}
            data-testid={testId} onClick={onClick}>{label}</button>
  );

  return (
    <div className="os-board" data-state="ready">
      {p.stale_scan === true ? (
        <p className="os-notice" data-testid="os-stale-scan">
          Rebuilding from the newest scan — these rows come from the scan before it.
        </p>
      ) : null}
      <StudyNote id="oversold-note" testId="os-note" className="os-note" headline={str(p.headline) ? p.headline : ''}>
        <div data-testid="os-fold">
          {lineStrings.map((s, i) => <p key={i} className="os-line">{s}</p>)}
          {rules.some((r) => str(r.source)) ? (
            <p className="os-line" data-testid="os-sources">
              Sources:{' '}
              {rules.filter((r) => str(r.source)).map((r, i) => (
                <span key={r.key}>
                  {i > 0 ? ' · ' : ''}
                  {str(r.url) ? <a href={r.url} target="_blank" rel="noopener noreferrer">{r.source}</a> : r.source}
                </span>
              ))}
            </p>
          ) : null}
          {unreadStates.length > 0 || unnamed > 0 ? (
            <div className="os-unread" data-testid="os-unread">
              <p className="os-line"><strong>Not read, so never tagged</strong></p>
              {unreadStates.map((s) => (
                <div key={s} className="os-unread-group" data-testid={`os-unread-${s}`}>
                  <span className="os-unread-head">{STATE_HEAD[s] ?? s}</span>
                  <ul>
                    {unread.filter((u) => u.state === s).map((u) => (
                      <li key={`${s}-${u.symbol}`} data-testid={`os-unread-${s}-${u.symbol}`}>
                        {u.symbol}
                        {arr<string>(u.cohorts).map((k) => COHORT_MARK[k]).filter(Boolean).map((m) => ` ${m}`).join('')}
                        {str(u.reason) ? ` — ${u.reason}` : ''}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
              {unnamed > 0 ? <p className="os-muted" data-testid="os-unread-more">+{int(unnamed)} more</p> : null}
            </div>
          ) : null}
          {rv ? <RvolFoldLines block={rv} /> : null}
        </div>
      </StudyNote>

      <div className="os-head" data-testid="os-head">
        <span>{int(c.listed)} names</span>
        <span> · {int(c.thin)} thin</span>
        {through ? <span> · closes through {through}</span> : null}
        {notRead > 0 ? <span data-testid="os-not-read"> · {int(notRead)} not read</span> : null}
        {scanStamp ? <span data-testid="os-scan-stamp"> · scan {scanStamp}</span> : null}
        {etfs ? (
          <span> · ETFs shown <button type="button" className="os-link" data-testid="os-etf-toggle"
                                      onClick={() => setEtfs(false)}>[hide]</button></span>
        ) : hidden > 0 ? (
          <span> · {int(hidden)} ETFs hidden <button type="button" className="os-link" data-testid="os-etf-toggle"
                                                     onClick={() => setEtfs(true)}>[show]</button></span>
        ) : null}
      </div>

      <div className="os-chips" data-testid="os-chips">
        <div className="os-chip-group" role="group" aria-label="List">
          {chip(filter.cohort === OS_ALL, 'os-chip-cohort-all', 'All', () => setFilter((f) => ({ ...f, cohort: OS_ALL })))}
          {cohorts.map((k) => chip(filter.cohort === k.key, `os-chip-cohort-${k.key}`, cohortLabel(k.key),
            () => setFilter((f) => ({ ...f, cohort: k.key }))))}
        </div>
        <div className="os-chip-group" role="group" aria-label="Rule">
          {chip(filter.rule === OS_ANY, 'os-chip-rule-any', 'Any', () => setFilter((f) => ({ ...f, rule: OS_ANY })))}
          {rules.map((r) => chip(filter.rule === r.key, `os-chip-rule-${r.key}`, r.chip,
            () => setFilter((f) => ({ ...f, rule: r.key }))))}
        </div>
        <div className="os-chip-group" role="group" aria-label="Liquidity">
          {chip(!filter.liquidOnly, 'os-chip-liq-all', 'All', () => setFilter((f) => ({ ...f, liquidOnly: false })))}
          {chip(filter.liquidOnly, 'os-chip-liq-liquid', 'Liquid only', () => setFilter((f) => ({ ...f, liquidOnly: true })))}
        </div>
        {siReady ? (
          <div className="os-chip-group" role="group" aria-label="Short interest">
            {chip(!siViewOn, 'os-chip-si-all', 'All', () => setSiOn(false))}
            {chip(siViewOn, 'os-chip-si-high', siv.label, () => setSiOn(true))}
          </div>
        ) : null}
      </div>

      {siViewOn && str(siv.count_line) ? <p className="os-si-line" data-testid="os-si-line">{siv.count_line}</p> : null}
      {siFault ? <p className="os-notice os-si-fault" data-testid="os-si-fault">{siFault}</p> : null}

      <RvolNote block={rv} fault={rvolFault(p.rvol)} />
      {rv ? <RvolCrossedLine block={rv} shown={rows.map((r) => r.symbol)} fromLabel="Oversold" /> : null}

      <div className="os-table-wrap">
        <table className="os-table">
          <thead>
            <tr>
              {cols.map((col) => {
                const on = col.sort !== undefined && sort?.key === col.sort;
                return (
                  <Fragment key={col.key}>
                    <th className={col.cls}
                        aria-sort={on ? (sort!.dir === 'asc' ? 'ascending' : 'descending') : 'none'}>
                      {col.sort ? (
                        <button type="button" className="os-th" data-testid={`os-th-${col.key}`}
                                onClick={() => setSort((s) => osNextSort(s, col.sort!))}>
                          {col.label}{on ? (sort!.dir === 'desc' ? ' ▼' : ' ▲') : ''}
                        </button>
                      ) : col.label}
                    </th>
                    {rv && col.key === 'avg_dollar_vol' ? <RvolHeadCells block={rv} /> : null}
                  </Fragment>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const read = isRead(r);
              const tags = arr<string>(r.tags);
              const chg = read && fin(r.chg_pct) ? r.chg_pct : null;
              const marks = arr<string>(r.cohorts).map((k) => COHORT_MARK[k]).filter(Boolean);
              const lists = arr<string>(r.lt_lists).filter(str);
              const si = osSiCell(r.si);
              return (
                <tr key={r.symbol} data-testid={`os-row-${r.symbol}`} data-state={read ? 'ok' : r.state}>
                  <td className="os-sym">
                    <TickerLink ticker={r.symbol} fromLabel="Oversold" showWatchlist={false}
                                title={str(r.name) ? r.name : undefined} />
                    <LeveragedBadge symbol={r.symbol} name={r.name} compact />
                    {r.is_etf ? <span className="os-muted"> ETF</span> : null}
                    <AnalystTargetChip symbol={r.symbol} className="at-chip--cell" compact link />
                  </td>
                  <td className="os-list" data-testid={`os-list-${r.symbol}`}
                      title={lists.length ? lists.join(', ') : undefined}>
                    {marks.length ? marks.join(' ') : <span className="os-muted">scan</span>}
                  </td>
                  <td className={`os-num${read && tags.includes('wilder') ? ' os-hit' : ''}`}
                      data-testid={`os-rsi14-${r.symbol}`}>{read ? num(r.rsi14) : '—'}</td>
                  <td className={`os-num${read && tags.includes('connors') ? ' os-hit' : ''}`}
                      data-testid={`os-rsi2-${r.symbol}`}>{read ? num(r.rsi2) : '—'}</td>
                  <td className="os-num" data-testid={`os-vs200-${r.symbol}`}>{read ? pct(r.pct_vs_200) : '—'}</td>
                  <td className="os-rule" data-testid={`os-rule-${r.symbol}`}>
                    {!read
                      ? <span className="os-note-cell">{str(r.note) ? r.note : '—'}</span>
                      : tags.length
                        ? tags.map((t) => <span key={t} className="os-tag">{ruleChip.get(t) ?? t}</span>)
                        : '—'}
                  </td>
                  <td className="os-num">{num(r.close)}</td>
                  <td className={`os-num ${chg === null ? '' : chg > 0 ? 'os-pos' : chg < 0 ? 'os-neg' : ''}`}
                      data-testid={`os-chg-${r.symbol}`}>{read ? pct(r.chg_pct) : '—'}</td>
                  <td className="os-num" data-testid={`os-dvol-${r.symbol}`}>
                    {read ? haDollars(r.avg_dollar_vol) : '—'}
                    {read && r.liquid === false
                      ? <span className="os-thin" data-testid={`os-thin-${r.symbol}`}> thin</span> : null}
                  </td>
                  {rv ? <RvolCells block={rv} symbol={r.symbol} /> : null}
                  <td className="os-num" title={str(r.scan_note) ? r.scan_note : undefined}>{int(r.stage)}</td>
                  <td className="os-num">{osMonthDay(r.as_of) ?? '—'}</td>
                  <td className={si ? `os-si${si.state ? ` os-si-${si.state}` : ''}` : 'os-si'} data-testid={`os-si-${r.symbol}`}
                      data-si-state={si?.state ?? undefined} data-si-tier={si?.tier ?? undefined}
                      title={si?.title ?? undefined}>
                    {si ? (
                      <>
                        {si.mark ? <span className="os-si-mark" data-testid={`os-si-mark-${r.symbol}`}>{si.mark}</span> : null}
                        {si.text}
                        {si.note ? <>{' · '}<span className="os-si-note" data-testid={`os-si-note-${r.symbol}`}>{si.note}</span></> : null}
                      </>
                    ) : null}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {rows.length === 0 ? <p className="os-muted" data-testid="os-empty">No rows match these chips.</p> : null}
      </div>
    </div>
  );
}
