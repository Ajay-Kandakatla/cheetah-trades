/* BnfDipTab — 🇯🇵 BNF dip tab on Chart Maps (2026-12-10, bnftab spec §3.C.1).
 *
 * Ajay 2026-12-09: "can you back test this strategey" · 2026-12-10: "Creat a new tab for BNF's strategy".
 * 🔴 OUTSIDE Gajjala's playbook. A LEAD, not proven. Display only — no alert, no lane, no order.
 *
 * TABLE ONLY — no tiles, no cards. ONE read-only GET (GET /chart-maps/bnf-dip, backend chart_maps/bnf_dip_tab.py) on
 * mount. While the server is still building (`status: 'warming'`) it is asked again after the SERVED `retry_sec`, at
 * most BD_WARM_TRIES times; a `ready` answer is never polled (only the chain after a scan tap re-reads it).
 * Every rule, number, count, sentence and source is served: the section labels and their empty sentences, the column
 * thresholds (`thresholds.*`), the head counts, the headline and every fold line. The FE types no rule number — it only
 * formats served values and lays the served sections out in the served order.
 *
 * The fold (StudyNote, closed by default) keeps the served headline visible and holds every `lines.*` sentence (honesty,
 * rules, measured, data — in that order), the source link and the names that could not be read (grouped by state, each
 * with its served reason). The count line under it carries counts and dates only. Faults, warming and a stale scan stay
 * outside the fold.
 *
 * No house chips on this tab — a table only; no 🧨 ordering toggle either: the served deviation order orders this table
 * (deepest under the average first inside each section). No client sort, no chips, no Enter control.
 * One exception: the 🔭 analyst chip, his ask 2026-12-27.
 * "Signal close" is the price the measured trade was bought at — it has passed; the payload key stays `entry`.
 * Not advice.
 *
 * 🔄 The scan button (2026-12-10, bnfscan spec §3.4). Ajay: "Can you give me a scan button on BNF page please".
 * Propless, no user hook: the button exists only when a payload carried a `scan` block with a label (the server serves
 * that block to the house owners only). The block is STICKY for this mount — a payload without one never takes the
 * button or the result line away. A tap sends ONE ref-guarded POST to BNF_DIP_SCAN_PATH; every answer prints its served
 * `text` on the result line (role=status, outside the fold). A `started` / `waiting` answer re-reads the same GET after
 * the served `poll_sec` until the served block state stops saying `scanning` (E1), or BD_WARM_TRIES re-reads have
 * passed (E2 — the served `stalled` sentence). A chain that ends on the warming screen hands back to the warming poll.
 * The FE types no scan sentence and no number: every word on the line, the hover and the fold is served.
 *
 * Relative volume (2026-12-30, spec_rvol): the same GET may carry `rvol`; then each section gets four served columns at the
 * END of its table and one line of the names that crossed. Rows, order and the trade columns do not change; no `rvol` →
 * nothing is added. Display only. */
import { API } from '../lib/apiBase';
import { useEffect, useRef, useState, type MutableRefObject } from 'react';
import { SymbolLink } from './SymbolLink';
import { TickerLink } from './TickerLink';
import { AnalystTargetChip } from './AnalystTargetChip';
import { LeveragedBadge } from './LeveragedBadge';
import { StudyNote } from './StudyNote';
import { RvolCells, RvolCrossedLine, RvolFoldLines, RvolHeadCells, RvolNote } from './RvolObsCells';
import { rvolBlock, rvolFault } from '../lib/rvolObs';
import '../styles/bnfDip.css';

export const BNF_DIP_PATH = '/chart-maps/bnf-dip';
/** The owner-only POST behind the scan button (backend chart_maps/bnf_dip_scan.py). */
export const BNF_DIP_SCAN_PATH = '/chart-maps/bnf-dip/scan';
/** Most re-GETs while the server builds the table (each after the served `retry_sec`); also the scan chain's cap. */
export const BD_WARM_TRIES = 24;

export type BdRow = {
  symbol: string;
  name?: string | null;
  is_etf?: boolean | null;
  section: 'signal' | 'watch' | 'recovered' | string;
  last_dip_as_of?: string | null;
  last_dip_dev_pct?: number | null;
  as_of?: string | null;
  close?: number | null;
  sma25?: number | null;
  dev_pct?: number | null;
  vol_x?: number | null;
  wick_pct?: number | null;
  entry?: number | null;
  stop?: number | null;
  target?: number | null;
  risk_pct?: number | null;
  reward_pct?: number | null;
  reward_risk?: number | null;
  liquid?: boolean | null;
  missing_sessions?: number | null;
};

export type BdSection = { key: 'signal' | 'watch' | string; label: string; count?: number | null; empty?: string | null };

export type BdThresholds = {
  sma_n?: number; dev_min_pct?: number; vol_n?: number; vol_mult?: number; wick_min_pct?: number; min_bars?: number;
};

export type BdCounts = {
  universe?: number; read?: number; no_bars?: number; short?: number; stale?: number; suspect?: number;
  signal?: number; watch?: number; recovered?: number; thin?: number; gappy?: number; gappy_listed?: number; unread_unnamed?: number;
};

export type BdLines = {
  honesty?: string | null;
  rules?: string[];
  measured?: string[];
  data?: string[];
  rr_note?: string | null;
  source_url?: string | null;
};

export type BdUnread = { symbol: string; state: string; reason?: string | null };

export type BdPayload = {
  status: 'ready' | 'warming' | 'error';
  tab?: string;
  label?: string;
  session?: string;
  expected_as_of?: string | null;
  built_at?: string | null;
  stale_scan?: boolean;
  scan_as_of?: string | null;
  display_only?: boolean;
  headline?: string;
  retry_sec?: number;
  reason?: string | null;
  thresholds?: BdThresholds;
  sections?: BdSection[];
  counts?: BdCounts;
  lines?: BdLines;
  measured?: Record<string, unknown> | null;
  rerun?: Record<string, unknown> | null;
  rows: BdRow[];
  coverage?: { cached_symbols: number; eligible: number; unknown_type: number; excluded_type: number; reference_without_cache: number; type_as_of?: string | null; type_complete?: boolean } | null;
  unread?: BdUnread[];
  /** The served relative-volume block (lib/rvolObs.ts reads it); absent on an older API. */
  rvol?: unknown;
};

const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const str = (v: unknown): v is string => typeof v === 'string' && v.length > 0;
const arr = <T,>(v: unknown): T[] => (Array.isArray(v) ? (v as T[]) : []);
const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);

/** The served scan block (GET `scan`, spec §3.2 BLOCK_KEYS). Every string is served; the FE only lays it out. */
export type BdScan = {
  label: string; title: string | null; state: string | null; text: string | null;
  change: string | null; fold: string[]; fault: string | null; stalled: string | null;
};

const strOrNull = (v: unknown): string | null => (str(v) ? v : null);

/** The scan block, or null unless an object carrying a non-empty string `label`. */
export function bdScan(v: unknown): BdScan | null {
  if (!isObj(v) || !str(v.label)) return null;
  return {
    label: v.label,
    title: strOrNull(v.title),
    state: strOrNull(v.state),
    text: strOrNull(v.text),
    change: strOrNull(v.change),
    fold: arr<unknown>(v.fold).filter(str),
    fault: strOrNull(v.fault),
    stalled: strOrNull(v.stalled),
  };
}

/** The POST's answer (spec §3.2 RESPONSE_KEYS). */
export type BdScanAnswer = {
  state: string; text: string | null; change: string | null; builtAt: string | null; pollSec: number | null;
};

/** The two answer states whose served `poll_sec` starts a re-read chain. */
const SCAN_CHAIN_STATES: ReadonlySet<string> = new Set(['started', 'waiting']);

/** The answer, or null unless an object with a non-empty string `state`. `pollSec` only when finite and over zero AND the
 * state is started / waiting. */
export function bdScanAnswer(v: unknown): BdScanAnswer | null {
  if (!isObj(v) || !str(v.state)) return null;
  const poll = v.poll_sec;
  return {
    state: v.state,
    text: strOrNull(v.text),
    change: strOrNull(v.change),
    builtAt: strOrNull(v.built_at),
    pollSec: fin(poll) && poll > 0 && SCAN_CHAIN_STATES.has(v.state) ? poll : null,
  };
}

/** The result line under the head row: served text, a state key and the served change kind. */
type BdLine = { text: string | null; state: string | null; change: string | null };
type Timer = ReturnType<typeof setTimeout>;

const DASH = '—';
const int = (v: unknown): string => (fin(v) ? Math.round(v).toLocaleString('en-US') : DASH);

/** A price: 2 decimals at $1 and over, 4 below; missing / non-finite → "—". */
export function bdPrice(v: unknown): string {
  if (!fin(v)) return DASH;
  return Math.abs(v) >= 1 ? v.toFixed(2) : v.toFixed(4);
}

/** A percent with 2 decimals; `plus` adds a "+" on a positive value. Missing / non-finite → "—". */
export function bdPct(v: unknown, plus = false): string {
  if (!fin(v)) return DASH;
  return `${plus && v > 0 ? '+' : ''}${v.toFixed(2)}%`;
}

/** A multiple: "2.35×". Missing / non-finite → "—". */
export function bdTimes(v: unknown): string {
  return fin(v) ? `${v.toFixed(2)}×` : DASH;
}

/** A plain number with 2 decimals. Missing / non-finite → "—". */
export function bdNum(v: unknown): string {
  return fin(v) ? v.toFixed(2) : DASH;
}

/** "12-08" from an ISO date / datetime; null when unreadable. */
export function bdMonthDay(iso: unknown): string | null {
  if (!str(iso)) return null;
  const m = /^\d{4}-(\d{2})-(\d{2})/.exec(iso);
  return m ? `${m[1]}-${m[2]}` : null;
}

/** The served fold lines in the spec's order: honesty, rules[], measured[], data[]. Non-strings are skipped. */
export function bdLineGroups(lines: unknown): { key: string; text: string }[] {
  if (!isObj(lines)) return [];
  const out: { key: string; text: string }[] = [];
  for (const key of ['honesty', 'rules', 'measured', 'data']) {
    const v = lines[key];
    if (str(v)) out.push({ key, text: v });
    else for (const s of arr<unknown>(v)) if (str(s)) out.push({ key, text: s });
  }
  return out;
}

/** The two section keys this table knows how to lay out. A served section or a row under any other key is left out. */
const SECTION_KEYS: ReadonlySet<string> = new Set(['signal', 'watch', 'recovered']);

/** The served sections, in the served order, each key once, known keys only. */
export function bdSections(v: unknown): BdSection[] {
  const seen = new Set<string>();
  const out: BdSection[] = [];
  for (const s of arr<unknown>(v)) {
    if (!isObj(s) || !str(s.key) || !SECTION_KEYS.has(s.key) || seen.has(s.key)) continue;
    seen.add(s.key);
    out.push({
      key: s.key,
      label: str(s.label) ? s.label : '',
      count: fin(s.count) ? s.count : null,
      empty: str(s.empty) ? s.empty : null,
    });
  }
  return out;
}

const STATE_ORDER = ['no_bars', 'short', 'stale', 'suspect'];
const STATE_HEAD: Record<string, string> = {
  no_bars: 'No cached bars',
  short: 'Too few sessions',
  stale: 'Bars end before the last session',
  suspect: 'One-session price jump',
};

type Load =
  | { phase: 'loading' }
  | { phase: 'failed' }
  | { phase: 'warming'; exhausted: boolean }
  | { phase: 'loaded'; p: BdPayload };

type Col = { key: string; label: string; cls?: string; title?: string };

export default function BnfDipTab() {
  const [load, setLoad] = useState<Load>({ phase: 'loading' });
  const [scan, setScan] = useState<BdScan | null>(null);
  const [line, setLine] = useState<BdLine | null>(null);
  const [posting, setPosting] = useState(false);
  const [chaining, setChaining] = useState(false);
  /* `life` moves on mount and on unmount: an answer that comes back to an older life is dropped. */
  const life = useRef(0);
  const scanRef = useRef<BdScan | null>(null);
  const lineRef = useRef<BdLine | null>(null);
  const postingRef = useRef(false);
  const chainRef = useRef(false);
  const chainTimer = useRef<Timer | null>(null);
  const warmTimer = useRef<Timer | null>(null);
  const warmTries = useRef(0);
  /* `warmGen` moves when a chain starts or a one-off re-read is sent: a warming re-read already out is then dropped. */
  const warmGen = useRef(0);
  const onWarming = useRef(false);
  const warmSec = useRef<number | null>(null);
  const shownBuiltAt = useRef<string | null>(null);

  const clearTimer = (t: MutableRefObject<Timer | null>) => {
    if (t.current !== null) { clearTimeout(t.current); t.current = null; }
  };
  const putLine = (l: BdLine) => { lineRef.current = l; setLine(l); };

  /** ONE GET of the table; null on a failed fetch, a non-ok status, no JSON or an unknown shape. */
  const getPayload = async (): Promise<Record<string, unknown> | null> => {
    try {
      const r = await fetch(`${API}${BNF_DIP_PATH}`, { credentials: 'include', cache: 'no-store' });
      if (!r.ok) return null;
      const j: unknown = await r.json();
      const ok = isObj(j) && (j.status === 'ready' || j.status === 'warming' || j.status === 'error');
      return ok ? (j as Record<string, unknown>) : null;
    } catch {
      return null;
    }
  };

  /** The ONE apply path (mount GET, warming poll, scan chain): a valid block replaces the sticky one, a payload without
   * one keeps it; a ready / error payload replaces the screen. A warming payload only records its served retry_sec —
   * the caller sets the warming screen. Returns this payload's valid block, else null. */
  const take = (j: Record<string, unknown>): BdScan | null => {
    const b = bdScan(j.scan);
    if (b) { scanRef.current = b; setScan(b); }
    if (j.status === 'warming') {
      onWarming.current = true;
      warmSec.current = fin(j.retry_sec) && j.retry_sec > 0 ? j.retry_sec : null;
      shownBuiltAt.current = null;
    } else {
      onWarming.current = false;
      warmSec.current = null;
      shownBuiltAt.current = str(j.built_at) ? j.built_at : null;
      setLoad({ phase: 'loaded', p: { ...(j as unknown as BdPayload), rows: arr<BdRow>(j.rows) } });
    }
    return b;
  };

  /** The warming poll: the next re-GET after the served retry_sec, at most BD_WARM_TRIES; else "Still building…". */
  const warmNext = () => {
    const sec = warmSec.current;
    if (sec !== null && warmTries.current < BD_WARM_TRIES) {
      warmTries.current += 1;
      setLoad({ phase: 'warming', exhausted: false });
      warmTimer.current = setTimeout(warmGet, sec * 1000);
    } else {
      setLoad({ phase: 'warming', exhausted: true });
    }
  };
  const warmGet = () => {
    warmTimer.current = null;
    const me = life.current;
    const gen = warmGen.current;
    void getPayload().then((j) => {
      if (me !== life.current || gen !== warmGen.current) return;
      if (!j) { setLoad({ phase: 'failed' }); return; }
      take(j);
      if (onWarming.current) warmNext();
    });
  };
  /** One re-GET (a `reused` answer naming a newer build): a failure changes nothing on screen, except that on the
   * warming screen it hands back to the warming poll (the timer this cleared) — never a dead "Building…". */
  const onceGet = () => {
    clearTimer(warmTimer);
    warmGen.current += 1;
    const me = life.current;
    const gen = warmGen.current;
    void getPayload().then((j) => {
      if (me !== life.current || gen !== warmGen.current) return;
      if (!j) {
        if (onWarming.current) { warmTries.current = 0; warmNext(); }
        return;
      }
      take(j);
      if (onWarming.current) { warmTries.current = 0; warmNext(); }
    });
  };

  /** Chain end (E1 / E2): the button comes back, no chain timer is left; on the warming screen the warming poll takes
   * over with its try count back at zero. */
  const endChain = (l: BdLine) => {
    chainRef.current = false;
    clearTimer(chainTimer);
    setChaining(false);
    putLine(l);
    if (onWarming.current) { warmTries.current = 0; warmNext(); }
  };
  const startChain = (pollSec: number) => {
    clearTimer(warmTimer);
    warmGen.current += 1;
    chainRef.current = true;
    setChaining(true);
    const me = life.current;
    let tries = 0;
    const tick = () => {
      chainTimer.current = null;
      void getPayload().then((j) => {
        if (me !== life.current || !chainRef.current) return;
        const b = j ? take(j) : null;
        if (j && onWarming.current) setLoad({ phase: 'warming', exhausted: false });
        tries += 1;
        const sticky = scanRef.current;
        if (b && b.state !== 'scanning') {
          endChain({ text: b.text ?? sticky?.fault ?? lineRef.current?.text ?? null, state: b.state, change: b.change });
          return;
        }
        if (tries >= BD_WARM_TRIES) {
          endChain({ text: sticky?.stalled ?? sticky?.fault ?? lineRef.current?.text ?? null, state: 'stalled', change: null });
          return;
        }
        chainTimer.current = setTimeout(tick, pollSec * 1000);
      });
    };
    chainTimer.current = setTimeout(tick, pollSec * 1000);
  };

  /** The tap: ONE POST (a second tap while it is out or while its chain runs sends nothing). Never silent. */
  const tap = async () => {
    if (postingRef.current || chainRef.current) return;
    postingRef.current = true;
    setPosting(true);
    const me = life.current;
    let ans: BdScanAnswer | null = null;
    let detail: string | null = null;
    try {
      const r = await fetch(`${API}${BNF_DIP_SCAN_PATH}`, { method: 'POST', credentials: 'include', cache: 'no-store' });
      let body: unknown = null;
      try { body = await r.json(); } catch { body = null; }
      if (r.ok) {
        ans = bdScanAnswer(body);
      } else {
        const d = isObj(body) ? body.detail : null;
        detail = r.status !== 404 && str(d) && d.trim() ? d : null;
      }
    } catch {
      ans = null;
    } finally {
      postingRef.current = false;
      if (me === life.current) setPosting(false);
    }
    if (me !== life.current) return;
    const fault = scanRef.current?.fault ?? null;
    if (!ans) { putLine({ text: detail ?? fault, state: 'fault', change: null }); return; }
    putLine({ text: ans.text ?? fault, state: ans.state, change: ans.change });
    if (ans.pollSec !== null) { startChain(ans.pollSec); return; }
    if (ans.state === 'reused' && ans.builtAt !== null && ans.builtAt !== shownBuiltAt.current) onceGet();
  };

  useEffect(() => {
    life.current += 1;
    const me = life.current;
    setLoad({ phase: 'loading' });
    void getPayload().then((j) => {
      if (me !== life.current) return;
      if (!j) { setLoad({ phase: 'failed' }); return; }
      take(j);
      if (onWarming.current) warmNext();
    });
    return () => {
      life.current += 1;
      chainRef.current = false;
      clearTimer(chainTimer);
      clearTimer(warmTimer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /* The head-row button and the result line (both outside the fold). */
  const hover = chaining
    ? (line?.text ?? undefined)
    : ([scan?.text, scan?.title].filter(str).join(' — ') || undefined);
  const scanButton = scan ? (
    <button type="button" className="bd-scan" data-testid="bd-scan" disabled={posting || chaining}
            aria-busy={posting ? 'true' : undefined} data-scanning={chaining ? 'true' : undefined}
            title={hover} onClick={() => void tap()}>
      {scan.label}
    </button>
  ) : null;
  const scanLine = line && str(line.text) ? (
    <p className="bd-scan-line" role="status" data-testid="bd-scan-line" data-state={line.state ?? undefined}
       data-change={str(line.change) ? line.change : undefined}>
      {line.text}
    </p>
  ) : null;
  const scanRow = scan ? (
    <>
      <div className="bd-headrow" data-testid="bd-headrow">{scanButton}</div>
      {scanLine}
    </>
  ) : null;

  if (load.phase === 'loading') {
    return <div className="bd-board" data-state="loading"><p className="bd-muted">Loading the BNF dip table…</p></div>;
  }
  if (load.phase === 'warming') {
    return (
      <div className="bd-board" data-state="warming">
        {scanRow}
        <p className="bd-muted" data-testid="bd-warming">
          {load.exhausted ? 'Still building the BNF dip table — reopen the tab in a minute.' : 'Building the BNF dip table…'}
        </p>
      </div>
    );
  }
  if (load.phase === 'failed') {
    return <div className="bd-board" data-state="error"><p className="bd-error">Could not load the BNF dip table.</p></div>;
  }
  const p = load.p;
  if (p.status === 'error') {
    return (
      <div className="bd-board" data-state="error">
        {scanRow}
        <p className="bd-error" data-testid="bd-error">
          Could not build the BNF dip table.{str(p.reason) ? ` ${p.reason}` : ''}
        </p>
      </div>
    );
  }

  const c: BdCounts = isObj(p.counts) ? (p.counts as BdCounts) : {};
  const th: BdThresholds = isObj(p.thresholds) ? (p.thresholds as BdThresholds) : {};
  const lines: BdLines = isObj(p.lines) ? (p.lines as BdLines) : {};
  const n = (v: unknown): number => (fin(v) ? v : 0);
  const notRead = n(c.no_bars) + n(c.short) + n(c.stale) + n(c.suspect);
  const through = bdMonthDay(p.expected_as_of);
  const unnamed = n(c.unread_unnamed);
  const lineGroups = bdLineGroups(p.lines);
  const sourceUrl = str(lines.source_url) ? lines.source_url : null;
  const rrNote = str(lines.rr_note) ? lines.rr_note : undefined;
  const minBars = fin(th.min_bars) ? th.min_bars : null;
  const unread = arr<BdUnread>(p.unread).filter((u) => isObj(u) && str(u.symbol) && str(u.state));
  const unreadStates = [...STATE_ORDER, ...unread.map((u) => u.state).filter((s) => !STATE_ORDER.includes(s))]
    .filter((s, i, a) => a.indexOf(s) === i)
    .filter((s) => unread.some((u) => u.state === s));
  const sections = bdSections(p.sections);
  const rows = p.rows.filter((r) => isObj(r) && str(r.symbol));
  const rv = rvolBlock(p.rvol);

  const underLabel = fin(th.sma_n) ? `Under ${th.sma_n}-day %` : 'Under the average %';
  const lead: Col[] = [
    { key: 'symbol', label: 'Symbol' },
    { key: 'dev', label: underLabel, cls: 'bd-num' },
    { key: 'volx', label: 'Vol ×', cls: 'bd-num' },
    { key: 'wick', label: 'Wick %', cls: 'bd-num' },
  ];
  const colsFor = (key: string): Col[] => (key === 'signal'
    ? [
      ...lead,
      { key: 'entry', label: 'Signal close', cls: 'bd-num' },
      { key: 'stop', label: 'Stop', cls: 'bd-num' },
      { key: 'target', label: 'Target', cls: 'bd-num' },
      { key: 'risk', label: 'Risk %', cls: 'bd-num' },
      { key: 'reward', label: 'Reward %', cls: 'bd-num' },
      { key: 'rr', label: 'R/R', cls: 'bd-num', title: rrNote },
    ]
    : [...lead, { key: 'close', label: 'Last', cls: 'bd-num' },
       ...(key === 'recovered' ? [{ key: 'lastdip', label: 'Last dip' }, { key: 'lastdipdev', label: 'Prior dip %', cls: 'bd-num' }] : [])]);

  const symbolCell = (r: BdRow) => {
    const gaps = fin(r.missing_sessions) && r.missing_sessions > 0 ? r.missing_sessions : null;
    const ownDate = str(r.as_of) && r.as_of !== p.expected_as_of ? (bdMonthDay(r.as_of) ?? r.as_of) : null;
    return (
      <td className="bd-sym">
        <TickerLink ticker={r.symbol} fromLabel="BNF dip" showWatchlist={false}
                    title={str(r.name) ? r.name : undefined} />
        <LeveragedBadge symbol={r.symbol} name={r.name} compact />
        {r.is_etf === true ? <span className="bd-muted" data-testid={`bd-etf-${r.symbol}`}> ETF</span> : null}
        {r.liquid === false ? <span className="bd-muted" data-testid={`bd-thin-${r.symbol}`}> thin</span> : null}
        {gaps !== null ? (
          <span className="bd-muted" data-testid={`bd-gap-${r.symbol}`}
                title={minBars !== null
                  ? `${gaps} of its last ${minBars} sessions have no bar`
                  : `${gaps} of its last sessions have no bar`}> gap</span>
        ) : null}
        {ownDate ? <span className="bd-muted" data-testid={`bd-asof-${r.symbol}`}> {ownDate}</span> : null}
        <AnalystTargetChip symbol={r.symbol} className="at-chip--cell" compact link />
      </td>
    );
  };

  return (
    <div className="bd-board" data-state="ready">
      {p.stale_scan === true ? (
        <p className="bd-notice" data-testid="bd-stale-scan">
          Rebuilding from the latest cached data — these rows come from the prior build.
        </p>
      ) : null}
      <StudyNote id="bnf-dip-note" testId="bd-note" className="bd-note" headline={str(p.headline) ? p.headline : ''}>
        <div data-testid="bd-fold">
          {lineGroups.map((l, i) => <p key={i} className="bd-line" data-line={l.key}>{l.text}</p>)}
          {scan ? scan.fold.map((t, i) => <p key={`scan-${i}`} className="bd-line" data-line="scan">{t}</p>) : null}
          {sourceUrl ? (
            <p className="bd-line" data-testid="bd-source">
              Source: <a href={sourceUrl} target="_blank" rel="noopener noreferrer">the video</a>
            </p>
          ) : null}
          {unreadStates.length > 0 || unnamed > 0 ? (
            <div className="bd-unread" data-testid="bd-unread">
              <p className="bd-line"><strong>Not read, so never listed</strong></p>
              {unreadStates.map((s) => (
                <div key={s} className="bd-unread-group" data-testid={`bd-unread-${s}`}>
                  <span className="bd-unread-head">{STATE_HEAD[s] ?? s}</span>
                  <ul>
                    {unread.filter((u) => u.state === s).map((u) => (
                      <li key={`${s}-${u.symbol}`} data-testid={`bd-unread-${s}-${u.symbol}`}>
                        <SymbolLink symbol={u.symbol} fromLabel="BNF dip" tap />{str(u.reason) ? ` — ${u.reason}` : ''}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
              {unnamed > 0 ? <p className="bd-muted" data-testid="bd-unread-more">+{int(unnamed)} more</p> : null}
            </div>
          ) : null}
          {rv ? <RvolFoldLines block={rv} /> : null}
        </div>
      </StudyNote>

      <div className="bd-headrow" data-testid="bd-headrow">
        <div className="bd-head" data-testid="bd-head">
          <span>✅ {int(c.signal)}</span>
          <span> · 👀 {int(c.watch)}</span>
          {fin(c.recovered) ? <span> · Recovered {int(c.recovered)}</span> : null}
          {through ? <span> · closes through {through}</span> : null}
          {notRead > 0 ? <span data-testid="bd-not-read"> · {int(notRead)} not read</span> : null}
        </div>
        {scanButton}
      </div>
      {scanLine}
      {p.coverage ? <p className="bd-notice" data-testid="bd-coverage">
        Independent cached stocks/ADRs: {int(c.read)} of {int(p.coverage.eligible)} read. {int(c.stale)} stale, {int(c.short)} too short, {int(c.no_bars)} no bars, {int(c.suspect)} suspect. {int(p.coverage.excluded_type)} other types excluded, {int(p.coverage.unknown_type)} unknown. {int(p.coverage.reference_without_cache)} reference stocks lack cached history. Reference {p.coverage.type_as_of ?? 'unknown'}{p.coverage.type_complete ? '' : ' (partial)'}{(!p.coverage.type_as_of || (p.expected_as_of && p.coverage.type_as_of < p.expected_as_of)) ? ' (stale)' : ''}.
      </p> : null}

      <RvolNote block={rv} fault={rvolFault(p.rvol)} />

      {sections.map((s) => {
        const mine = rows.filter((r) => r.section === s.key);
        const cols = colsFor(s.key);
        return (
          <section key={s.key} className="bd-section" data-testid={`bd-section-${s.key}`}>
            <h4 className="bd-section-head" data-testid={`bd-section-head-${s.key}`}>
              {s.label} ({int(s.count)})
            </h4>
            {rv ? <RvolCrossedLine block={rv} section={s.key} shown={mine.map((r) => r.symbol)} fromLabel="BNF dip" /> : null}
            {mine.length === 0 ? (
              <p className="bd-muted" data-testid={`bd-empty-${s.key}`}>{s.empty ?? ''}</p>
            ) : (
              <div className="bd-table-wrap">
                <table className="bd-table" data-testid={`bd-table-${s.key}`}>
                  <thead>
                    <tr>
                      {cols.map((col) => (
                        <th key={col.key} className={col.cls} data-testid={`bd-th-${s.key}-${col.key}`}
                            title={col.title} aria-label={col.title}>{col.label}</th>
                      ))}
                      {rv ? <RvolHeadCells block={rv} /> : null}
                    </tr>
                  </thead>
                  <tbody>
                    {mine.map((r) => (
                      <tr key={r.symbol} data-testid={`bd-row-${r.symbol}`} data-section={s.key}>
                        {symbolCell(r)}
                        <td className="bd-num" data-testid={`bd-dev-${r.symbol}`}>{bdPct(r.dev_pct)}</td>
                        <td className="bd-num" data-testid={`bd-volx-${r.symbol}`}>{bdTimes(r.vol_x)}</td>
                        <td className="bd-num" data-testid={`bd-wick-${r.symbol}`}>{bdPct(r.wick_pct)}</td>
                        {s.key === 'signal' ? (
                          <>
                            <td className="bd-num" data-testid={`bd-entry-${r.symbol}`}>{bdPrice(r.entry)}</td>
                            <td className="bd-num" data-testid={`bd-stop-${r.symbol}`}>{bdPrice(r.stop)}</td>
                            <td className="bd-num" data-testid={`bd-target-${r.symbol}`}>{bdPrice(r.target)}</td>
                            <td className="bd-num" data-testid={`bd-risk-${r.symbol}`}>{bdPct(r.risk_pct)}</td>
                            <td className="bd-num" data-testid={`bd-reward-${r.symbol}`}>{bdPct(r.reward_pct, true)}</td>
                            <td className="bd-num" data-testid={`bd-rr-${r.symbol}`}>{bdNum(r.reward_risk)}</td>
                          </>
                        ) : (
                          <>
                            <td className="bd-num" data-testid={`bd-close-${r.symbol}`}>{bdPrice(r.close)}</td>
                            {s.key === 'recovered' ? <>
                              <td data-testid={`bd-lastdip-${r.symbol}`}>{r.last_dip_as_of ?? DASH}</td>
                              <td className="bd-num" data-testid={`bd-lastdipdev-${r.symbol}`}>{bdPct(r.last_dip_dev_pct)}</td>
                            </> : null}
                          </>
                        )}
                        {rv ? <RvolCells block={rv} symbol={r.symbol} /> : null}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        );
      })}
    </div>
  );
}
