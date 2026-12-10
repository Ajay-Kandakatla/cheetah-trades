/* BnfDipTab — 🇯🇵 BNF dip tab on Chart Maps (2026-12-10, bnftab spec §3.C.1).
 *
 * Ajay 2026-12-09: "can you back test this strategey" · 2026-12-10: "Creat a new tab for BNF's strategy".
 * 🔴 OUTSIDE Gajjala's playbook. A LEAD, not proven. Display only — no alert, no lane, no order.
 *
 * TABLE ONLY — no tiles, no cards. ONE read-only GET (GET /chart-maps/bnf-dip, backend chart_maps/bnf_dip_tab.py) on
 * mount. While the server is still building (`status: 'warming'`) it is asked again after the SERVED `retry_sec`, at
 * most BD_WARM_TRIES times; a `ready` answer is never polled.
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
 * "Signal close" is the price the measured trade was bought at — it has passed; the payload key stays `entry`.
 * Not advice. */
import { API } from '../lib/apiBase';
import { useEffect, useState } from 'react';
import { TickerLink } from './TickerLink';
import { LeveragedBadge } from './LeveragedBadge';
import { StudyNote } from './StudyNote';
import '../styles/bnfDip.css';

export const BNF_DIP_PATH = '/chart-maps/bnf-dip';
/** Most re-GETs while the server builds the table (each after the served `retry_sec`). */
export const BD_WARM_TRIES = 24;

export type BdRow = {
  symbol: string;
  name?: string | null;
  is_etf?: boolean | null;
  section: 'signal' | 'watch' | string;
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
  signal?: number; watch?: number; thin?: number; gappy?: number; gappy_listed?: number; unread_unnamed?: number;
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
  unread?: BdUnread[];
};

const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const str = (v: unknown): v is string => typeof v === 'string' && v.length > 0;
const arr = <T,>(v: unknown): T[] => (Array.isArray(v) ? (v as T[]) : []);
const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);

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
const SECTION_KEYS: ReadonlySet<string> = new Set(['signal', 'watch']);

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

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let tries = 0;
    const get = () => {
      fetch(`${API}${BNF_DIP_PATH}`, { credentials: 'include', cache: 'no-store' })
        .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
        .then((j) => {
          if (!alive) return;
          const ok = j && typeof j === 'object'
            && (j.status === 'ready' || j.status === 'warming' || j.status === 'error');
          if (!ok) { setLoad({ phase: 'failed' }); return; }
          if (j.status === 'warming') {
            const sec = fin(j.retry_sec) && j.retry_sec > 0 ? j.retry_sec : null;
            if (sec !== null && tries < BD_WARM_TRIES) {
              tries += 1;
              setLoad({ phase: 'warming', exhausted: false });
              timer = setTimeout(get, sec * 1000);
            } else {
              setLoad({ phase: 'warming', exhausted: true });
            }
            return;
          }
          setLoad({ phase: 'loaded', p: { ...j, rows: arr<BdRow>(j.rows) } });
        })
        .catch(() => { if (alive) setLoad({ phase: 'failed' }); });
    };
    setLoad({ phase: 'loading' });
    get();
    return () => { alive = false; if (timer) clearTimeout(timer); };
  }, []);

  if (load.phase === 'loading') {
    return <div className="bd-board" data-state="loading"><p className="bd-muted">Loading the BNF dip table…</p></div>;
  }
  if (load.phase === 'warming') {
    return (
      <div className="bd-board" data-state="warming">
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
    : [...lead, { key: 'close', label: 'Last', cls: 'bd-num' }]);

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
      </td>
    );
  };

  return (
    <div className="bd-board" data-state="ready">
      {p.stale_scan === true ? (
        <p className="bd-notice" data-testid="bd-stale-scan">
          Rebuilding from the newest scan — these rows come from the scan before it.
        </p>
      ) : null}
      <StudyNote id="bnf-dip-note" testId="bd-note" className="bd-note" headline={str(p.headline) ? p.headline : ''}>
        <div data-testid="bd-fold">
          {lineGroups.map((l, i) => <p key={i} className="bd-line" data-line={l.key}>{l.text}</p>)}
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
                        {u.symbol}{str(u.reason) ? ` — ${u.reason}` : ''}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
              {unnamed > 0 ? <p className="bd-muted" data-testid="bd-unread-more">+{int(unnamed)} more</p> : null}
            </div>
          ) : null}
        </div>
      </StudyNote>

      <div className="bd-head" data-testid="bd-head">
        <span>✅ {int(c.signal)}</span>
        <span> · 👀 {int(c.watch)}</span>
        {through ? <span> · closes through {through}</span> : null}
        {notRead > 0 ? <span data-testid="bd-not-read"> · {int(notRead)} not read</span> : null}
      </div>

      {sections.map((s) => {
        const mine = rows.filter((r) => r.section === s.key);
        const cols = colsFor(s.key);
        return (
          <section key={s.key} className="bd-section" data-testid={`bd-section-${s.key}`}>
            <h4 className="bd-section-head" data-testid={`bd-section-head-${s.key}`}>
              {s.label} ({int(s.count)})
            </h4>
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
                          <td className="bd-num" data-testid={`bd-close-${r.symbol}`}>{bdPrice(r.close)}</td>
                        )}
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
