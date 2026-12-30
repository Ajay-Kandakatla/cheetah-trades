/* Antonacci tab — "Top 10 to watch" (brief top10 2026-12-25; stage 2 puts it first on the tab, right under the reads line).
 *
 * Ajay 2026-12-25: "It just a bunch of tickets alphabetically I was expecting a watch list of entry list for me like
 * top 10". The list is built and ordered by backend/sepa/antonacci/top_watch.py. This file prints the served rows in
 * the served order: it computes no level, no percent, no rank and no tag, and it never pads.
 *
 * WATCH ONLY: no order, alert, size or seat control here.
 *  - One title, one line that says what the list is, one market line, one line of served counts, the rows, one footer line. Empty = the one served
 *    reason, never a blank box, with a pill that says which kind of empty it is: building, old session, failed, inputs missing, none today, not known.
 *    When the setups list behind it is not ready the page hands in `wait` and `onRetry`, and a "Try again" button sits beside the reason.
 *  - A reply of the wrong shape is an ERROR, never an empty list.
 *  - From 1100 px = a compact table that fits its box (the app's own `table` rule asks for 1400 px: switched off here). Under that = cards, no side scroll.
 *  - One served tag a row (top_watch.tag_of): Check deal, Watch only, Almost or Ready. "Ready" is printed only when the row
 *    also says its deal is checked and its splits are proven and the market is known and not in correction; a reply that
 *    does not say so reads "Status not known". The pill says "Setup ready · watch only" for it, or "Broke out · watch only", in blue: green
 *    is for a qualified card and for status cards 1 and 2 on a decided pass, never for a row here (2026-12-29).
 *  - "Holding it back" prints the served short words: where the setup stands, then what is not checked, then a caution. One is in bold. When only
 *    the market stops the row, the market is added in front and is the bold one.
 *  - "12-1 vs SPY" = the served return of the row and of SPY (its own group's), on one bar. No lead in points: it is not served.
 *  - A setup that already broke out prints "broke out" under To go, never a negative distance.
 *  - Daily EMA 9 / Daily EMA 21 (2026-12-28, display only): served on the row as `ema_daily` (backend/sepa/antonacci/ema_columns.py), the
 *    last closed daily bar's values. A number prints only when it is finite and its day is the list's own day; otherwise a dash and why.
 *    A click on either header sorts: high to low, low to high, then back to the served order. That is a view: the served order is the
 *    default on every load, `#` keeps the served rank, blanks stay last both ways, nothing is stored.
 *  - A tap on a row opens it: the setup, the fund and whose label ties the stock to it, the deal and split words, then whatever `onOpen(symbol)` returns (the chart).
 *    `onOpen` is a render prop, called only for the open row, so no chart is asked for before a tap. The ticker is the
 *    existing `SstSymbolLink`; tapping it opens the SEPA page and does not open the row.
 */
import { Fragment, useEffect, useState, type ReactNode } from 'react';
import { ANT_TONE_ICON, AntBar, AntPill } from './AntonacciParts';
import { SstSymbolLink } from './BrokenTrendSection';
import { SymbolText } from './SymbolLink';
import { ANT_FIT, pct, pctPts, px } from '../lib/antonacci';
import { barScale, leadOf, type AntScale, type AntTone, type AntWait } from '../lib/antonacciView';
import { useSort } from '../lib/useSort';
import '../styles/antonacciLists.css';

export type AntTopStatus = 'ready' | 'almost';
/** The served daily EMA read of one row. `as_of` = the day of its last closed bar; `text` = why a value is missing. */
export type AntEmaDaily = {
  as_of?: string | null; bars?: number | null; basis?: string | null;
  ema9?: number | null; ema21?: number | null; reason?: string | null; text?: string | null;
};
/** One served row. `risk_pct` and `to_go_pct` are already percents (7.4 = 7.4%), not fractions. */
export type AntTopRow = {
  rank: number; symbol: string; group: string; fund?: string | null; group_note?: string | null;
  close: number | null; buy_above: number | null; stop: number | null;
  risk_pct: number | null; to_go_pct: number | null; mom_12_1?: number | null;
  /** `setup_state` "buy_ready" = it already broke out. */
  setup?: string | null; setup_state?: string | null; status: AntTopStatus; missing?: string | null;
  tag?: string | null; holding?: string[] | null; caution?: string | null;
  deal_ok?: boolean | null; deal_text?: string | null; split_ok?: boolean | null; split_text?: string | null;
  ema_daily?: AntEmaDaily | null;
};
export type AntTopWatch = {
  as_of?: string | null; rows: AntTopRow[]; n_ready?: number; n_almost?: number;
  market?: { state?: string | null; text?: string | null } | null;
  pool_n?: number; dropped?: Record<string, number>; text?: string | null;
  groups?: { group?: string; spy_12_1?: number | null }[];
  /** Why the list is empty; null when it has rows. */
  reason?: string | null;
};

export const TOP10_MAX = 10;
/** Cards under this, the table above it. A look value: the eleven columns need about 990 px. */
export const TOP10_STACK_MQ = '(max-width: 1099px)';
/** The server's one sentence for a list that was built and has no name (backend top_watch.NONE_LEFT). */
export const TOP10_NONE_LEFT = 'No stock passes today.';
/** The served `dropped` words that mean "not read" or "not judged", as against "read and left out" (backend top_watch.D_*). */
export const TOP10_NOT_READ = ['fund not read', 'no bars', '12-1 not known', 'dollar volume not known', 'a reason left has no code: not judged'] as const;
export const TOP10_WORDS = {
  title: 'Top 10 to watch',
  what: 'Strongest stocks in trending funds, closest to a complete setup first.',
  footer: 'Research, not tested. Not a buy list.',
  market_unknown: 'Market state not known: watch only.',
  no_reason: 'No names, and the server gave no reason.',
  error: 'Top 10 did not load. This is an error, not an empty list.',
  ready: 'Ready',
  almost: 'Almost',
  check_deal: 'Check deal',
  watch_only: 'Watch only',
  status_unknown: 'Status not known',
  held: 'Holding it back',
  held_unknown: 'not known',
  broke_out: 'broke out',
  retry: 'Try again',
  ema_not_served: 'not served',
  ema_not_known: 'not known',
  setup_done: 'setup done',
  setup_ready: 'Setup ready · watch only',
  broke_out_pill: 'Broke out · watch only',
  market_correction: 'market in correction',
  market_not_known: 'market not known',
  spy_not_served: 'SPY not served',
  building: 'Building',
  old_session: 'Old session',
  failed: 'Failed',
  none_today: 'None today',
  inputs_missing: 'Inputs missing',
  not_known: 'Not known',
  not_read: 'Not read',
} as const;
type EmaKey = 'ema9' | 'ema21';
const EMA_COLS: readonly { key: EmaKey; label: string }[] = [{ key: 'ema9', label: 'Daily EMA 9' }, { key: 'ema21', label: 'Daily EMA 21' }];
const MOM_HEAD = '12-1 vs SPY';
const HEADS_BEFORE = ['#', 'Ticker', MOM_HEAD, 'Close'] as const;
const HEADS_AFTER = ['Buy above', 'Stop', 'Risk', 'To go', 'Status'] as const;
const N_COLS = HEADS_BEFORE.length + EMA_COLS.length + HEADS_AFTER.length;
/** No getter has this key, so `useSort` hands the rows back untouched: the served order. */
const SERVED_ORDER = 'list';

const isObj = (v: unknown): v is Record<string, unknown> => v != null && typeof v === 'object' && !Array.isArray(v);
const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const words = (v: unknown): string | null => (typeof v === 'string' && v.trim() ? v.trim() : null);

const MARKET_CLEAR = 'not_correction';                        // the server's own state word (filters.REGIME_OK)
const PLAIN_TAGS: readonly string[] = [TOP10_WORDS.check_deal, TOP10_WORDS.watch_only, TOP10_WORDS.almost];

/** The served tag. "Ready" is refused unless the row and the market line agree with it; an unknown word is never printed. */
export function tagWords(r: AntTopRow, market: string | null | undefined): string {
  if (typeof r.tag === 'string' && PLAIN_TAGS.includes(r.tag)) return r.tag;
  const clear = r.status === 'ready' && r.deal_ok === true && r.split_ok === true && market === MARKET_CLEAR;
  return r.tag === TOP10_WORDS.ready && clear ? TOP10_WORDS.ready : TOP10_WORDS.status_unknown;
}
type Pill = { text: string; tone: AntTone; icon: string; dashed?: boolean };
/** The pill of a row, from `tagWords` alone. No green in any state: a Top 10 row is never a qualified card. */
export function tagPill(r: AntTopRow, market: string | null | undefined): Pill {
  const text = tagWords(r, market);
  if (text === TOP10_WORDS.ready) {
    return r.setup_state === 'buy_ready'
      ? { text: TOP10_WORDS.broke_out_pill, tone: 'setup', icon: '▲', dashed: true }
      : { text: TOP10_WORDS.setup_ready, tone: 'setup', icon: '◆' };
  }
  if (text === TOP10_WORDS.almost) return { text, tone: 'warn', icon: '◐' };
  if (text === TOP10_WORDS.watch_only) return { text, tone: 'warn', icon: '○' };
  if (text === TOP10_WORDS.check_deal) return { text, tone: 'warn', icon: '?' };
  return { text, tone: 'none', icon: '–' };
}
/** The words under the pill: the served ones in the served order, and the market in front when only the market stops the row. */
export function heldWords(r: AntTopRow, market: string | null | undefined): { text: string; main: boolean }[] {
  const served = (Array.isArray(r.holding) ? r.holding : []).map(words).filter((w): w is string => w != null);
  const byMarket = tagWords(r, market) === TOP10_WORDS.watch_only && r.status === 'ready' && r.split_ok === true && market !== MARKET_CLEAR;
  const main = byMarket ? -1 : served.findIndex((w) => w !== TOP10_WORDS.setup_done);
  const said = served.map((text, i) => ({ text, main: i === main }));
  if (!said.length) said.push({ text: TOP10_WORDS.held_unknown, main: false });
  return byMarket ? [{ text: market === 'correction' ? TOP10_WORDS.market_correction : TOP10_WORDS.market_not_known, main: true }, ...said] : said;
}
/** The served "not read" counts, in words and in one sum. `what` says "not judged" too when some of them were read but not judged. */
function notRead(top: AntTopWatch): { n: number; text: string; what: string } {
  const hit = TOP10_NOT_READ.map((k) => ({ k, n: isObj(top.dropped) ? top.dropped[k] : null })).filter((x): x is { k: typeof x.k; n: number } => fin(x.n) && x.n > 0);
  return { n: hit.reduce((a, x) => a + x.n, 0), text: hit.map((x) => `${x.k} ${x.n}`).join(', '),
    what: hit.some((x) => x.k.endsWith('not judged')) ? 'not read or not judged' : 'not read' };
}
/** How many names stand behind the list. Null unless all three counts are served. */
function countsLine(top: AntTopWatch, shown: number): string | null {
  const { pool_n: pool, n_ready: done, n_almost: almost } = top;
  if (!fin(pool) || !fin(done) || !fin(almost)) return null;
  const { n, what } = notRead(top);
  return `${pool} stocks in the groups · ${done} setups done · ${almost} one thing missing · ${shown} shown${n ? ` · ${n} ${what}` : ''}`;
}
const WAIT_PILL: Readonly<Record<AntWait, { text: string; tone: AntTone }>> = {
  building: { text: TOP10_WORDS.building, tone: 'warn' },
  old_session: { text: TOP10_WORDS.old_session, tone: 'warn' },
  failed: { text: TOP10_WORDS.failed, tone: 'bad' },
};
/** Which kind of empty. Only the server's own "none" sentence with nothing left unread is a finished zero. */
function emptyState(top: AntTopWatch, wait: AntWait | undefined, gap: string | null | undefined): { text: string; tone: AntTone; missing?: string } {
  if (wait) return WAIT_PILL[wait];
  if ((words(top.reason) ?? words(top.text)) !== TOP10_NONE_LEFT) return { text: TOP10_WORDS.not_known, tone: 'warn' };
  const missing = [words(gap), words(notRead(top).text)].filter(Boolean).join(' · ');
  return missing ? { text: TOP10_WORDS.inputs_missing, tone: 'warn', missing } : { text: TOP10_WORDS.none_today, tone: 'none' };
}
const MARKET_TONE: Readonly<Record<string, AntTone>> = { correction: 'bad', [MARKET_CLEAR]: 'none' };
const toGo = (r: AntTopRow): string => (r.setup_state === 'buy_ready' ? TOP10_WORDS.broke_out : pctPts(r.to_go_pct));

/** '2026-12-28' → '12-28'. Cuts the string; anything else is null. */
const mmdd = (v: unknown): string | null => (typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v) ? v.slice(5) : null);

/** One EMA cell: the value, or null with why. A value of another day than the list's is not shown. */
export function emaCell(r: AntTopRow, key: EmaKey, asOf: string | null | undefined): { value: number | null; why: string | null } {
  const e: unknown = r.ema_daily;
  if (!isObj(e)) return { value: null, why: TOP10_WORDS.ema_not_served };
  const v = e[key];
  const day = mmdd(e.as_of);
  if (typeof v !== 'number' || !Number.isFinite(v)) return { value: null, why: words(e.text) ?? TOP10_WORDS.ema_not_known };
  if (day == null || e.as_of !== asOf) {
    return { value: null, why: words(e.text) ?? `value is as of ${day ?? TOP10_WORDS.ema_not_known}, the list ${mmdd(asOf) ?? TOP10_WORDS.ema_not_known}` };
  }
  return { value: v, why: null };
}

/** The served list, or null when its shape is wrong. One bad row refuses the list: a hole is not shown as a shorter list. */
export function parseTopWatch(raw: unknown): AntTopWatch | null {
  if (!isObj(raw) || !Array.isArray(raw.rows)) return null;
  const ok = raw.rows.every((r) => isObj(r) && words(r.symbol) != null && typeof r.rank === 'number' && Number.isFinite(r.rank));
  return ok ? (raw as unknown as AntTopWatch) : null;
}

function useStack(): boolean {
  const read = () => typeof window !== 'undefined' && typeof window.matchMedia === 'function'
    && window.matchMedia(TOP10_STACK_MQ).matches;
  const [stack, setStack] = useState(read);
  useEffect(() => {
    if (typeof window.matchMedia !== 'function') return undefined;
    const m = window.matchMedia(TOP10_STACK_MQ);
    const on = () => setStack(m.matches);
    on();
    m.addEventListener?.('change', on);
    return () => m.removeEventListener?.('change', on);
  }, []);
  return stack;
}

function Tag({ row, market }: { row: AntTopRow; market: string | null | undefined }) {
  return <AntPill {...tagPill(row, market)} testid="ant-top10-tag" />;
}
function Held({ row, market }: { row: AntTopRow; market: string | null | undefined }) {
  return (
    <span className="ant-held" data-testid={`ant-top10-held-${row.symbol}`}>
      {heldWords(row, market).map((w, i) => (
        <Fragment key={i}>{i > 0 && ' · '}<span data-main={w.main ? '' : undefined} data-done={w.text === TOP10_WORDS.setup_done ? '' : undefined}>{w.text}</span></Fragment>
      ))}
    </span>
  );
}
/** The row's 12-1 and SPY's on one bar. No SPY for its group = the number alone and the reason. */
function Momentum({ row, spy, scale }: { row: AntTopRow; spy: unknown; scale: AntScale | null }) {
  const lead = leadOf(row.mom_12_1, spy);
  return (
    <div className="ant-mom">
      <span className="ant-num ant-lead" data-lead={lead}>{pct(row.mom_12_1)}</span>
      {lead !== 'unknown' && <AntBar value={row.mom_12_1} bench={spy} scale={scale} what="12-1" />}
      {!fin(spy) && <Why text={TOP10_WORDS.spy_not_served} />}
    </div>
  );
}

function OpenButton({ row, open, onToggle }: { row: AntTopRow; open: boolean; onToggle: () => void }) {
  return (
    <button type="button" aria-expanded={open} aria-label={`${row.symbol} details`} data-testid={`ant-top10-toggle-${row.symbol}`}
            className="ant-top10-toggle" onClick={(e) => { e.stopPropagation(); onToggle(); }}
            style={{ background: 'transparent', border: 'none', color: 'inherit', font: 'inherit', cursor: 'pointer', padding: '2px 4px 2px 0' }}>
      {open ? '▾' : '▸'} {row.rank}
    </button>
  );
}

/** The ticker is a link of its own: its tap must not also open the row. */
function Ticker({ row }: { row: AntTopRow }) {
  return <span onClick={(e) => e.stopPropagation()}><SstSymbolLink symbol={row.symbol} /></span>;
}

function Detail({ row, onOpen }: { row: AntTopRow; onOpen?: (symbol: string) => ReactNode }) {
  const note = words(row.group_note);
  const fund = words(row.fund) && `fund ${row.fund}${note ? ` (${note})` : ''}`;
  const line = [words(row.setup), fund, words(row.deal_text), words(row.split_text)].filter(Boolean).join(' · ');
  return (
    <div data-testid={`ant-top10-open-${row.symbol}`} onClick={(e) => e.stopPropagation()} style={{ ...ANT_FIT, padding: '0.3rem 0', cursor: 'auto' }}>
      {line && <div className="ant-small" style={ANT_FIT}><SymbolText symbol={row.fund ?? ''} text={line} linkTestid={`ant-fund-link-${row.fund}`} /></div>}
      {onOpen?.(row.symbol)}
    </div>
  );
}

type EmaSort = { key: string; dir: 'asc' | 'desc'; arrow: (k: string) => string; click: (k: EmaKey) => void };
type ListProps = {
  rows: AntTopRow[]; asOf: string | null | undefined; sort: EmaSort; market: string | null | undefined; open: string | null;
  spyOf: (r: AntTopRow) => unknown; scale: AntScale | null; toggle: (s: string) => void; onOpen?: (symbol: string) => ReactNode;
};
const cell = { padding: '4px 8px', borderBottom: '1px solid var(--hairline,#2a2a2a)', textAlign: 'left', verticalAlign: 'top' } as const;

/** A price never breaks across two lines. */
const num = { ...cell, whiteSpace: 'nowrap' } as const;

function SortButton({ col, sort, tall }: { col: (typeof EMA_COLS)[number]; sort: EmaSort; tall?: boolean }) {
  return (
    <button type="button" aria-label={`Sort by ${col.label}`} aria-pressed={sort.key === col.key} data-testid={`ant-top10-sort-${col.key}`}
            onClick={() => sort.click(col.key)}
            style={{ background: 'transparent', border: tall ? '1px solid var(--hairline,#2a2a2a)' : 'none', borderRadius: tall ? 8 : undefined,
                     color: 'inherit', font: 'inherit', textAlign: 'left', cursor: 'pointer', padding: tall ? '0 0.7rem' : 0,
                     minHeight: tall ? 40 : undefined }}>
      {col.label}{sort.arrow(col.key)}
    </button>
  );
}

const Why = ({ text }: { text: string }) => <div className="ant-small" style={{ whiteSpace: 'normal' }}>{text}</div>;

function EmaTd({ row, k, asOf }: { row: AntTopRow; k: EmaKey; asOf: string | null | undefined }) {
  const c = emaCell(row, k, asOf);
  return <td className="mono" style={num}>{c.value == null ? '—' : px(c.value)}{c.why && <Why text={c.why} />}</td>;
}

function DesktopTable({ rows, asOf, sort, market, spyOf, scale, open, toggle, onOpen }: ListProps) {
  const day = mmdd(asOf);
  return (
    <div style={{ ...ANT_FIT, overflowX: 'auto' }}>
      <table data-testid="ant-top10-table" className="ant-top10-table" style={{ borderCollapse: 'collapse', fontSize: '0.8rem', minWidth: 0, width: '100%' }}>
        <thead>
          <tr>
            {HEADS_BEFORE.map((h) => <th key={h} scope="col" style={cell}>{h}</th>)}
            {EMA_COLS.map((c) => (
              <th key={c.key} scope="col" style={cell}
                  aria-sort={sort.key !== c.key ? 'none' : sort.dir === 'asc' ? 'ascending' : 'descending'}>
                <SortButton col={c} sort={sort} />{day && ` · ${day}`}
              </th>
            ))}
            {HEADS_AFTER.map((h) => <th key={h} scope="col" style={cell}>{h}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <Fragment key={r.symbol}>
              <tr data-testid={`ant-top10-${r.symbol}`} className="ant-top10-row" data-ant-tone={tagPill(r, market).tone} onClick={() => toggle(r.symbol)} style={{ cursor: 'pointer' }}>
                <td className="mono" style={cell}><OpenButton row={r} open={open === r.symbol} onToggle={() => toggle(r.symbol)} /></td>
                <td style={cell}><Ticker row={r} /><div className="ant-small">{words(r.group) ?? '—'}</div></td>
                <td className="mono" style={num}><Momentum row={r} spy={spyOf(r)} scale={scale} /></td>
                <td className="mono" style={num}>{px(r.close)}</td>
                {EMA_COLS.map((c) => <EmaTd key={c.key} row={r} k={c.key} asOf={asOf} />)}
                <td className="mono" style={{ ...num, fontWeight: 700 }}>{px(r.buy_above)}</td>
                <td className="mono" style={num}>{px(r.stop)}</td>
                <td className="mono" style={num}>{pctPts(r.risk_pct)}</td>
                <td className="mono" style={num}>{toGo(r)}</td>
                <td style={cell}><Tag row={r} market={market} /><div><Held row={r} market={market} /></div></td>
              </tr>
              {open === r.symbol && <tr><td colSpan={N_COLS} style={cell}><Detail row={r} onOpen={onOpen} /></td></tr>}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function CardRows({ rows, asOf, sort, market, spyOf, scale, open, toggle, onOpen }: ListProps) {
  return (
    <>
    <div data-testid="ant-top10-sort" style={{ ...ANT_FIT, display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '0.3rem 0.5rem', fontSize: '0.75rem' }}>
      <span style={ANT_FIT}>Daily EMAs through {mmdd(asOf) ?? TOP10_WORDS.ema_not_known} · sort:</span>
      {EMA_COLS.map((c) => <SortButton key={c.key} col={c} sort={sort} tall />)}
    </div>
    <ul data-testid="ant-top10-stack" className="ant-top10-stack" style={{ ...ANT_FIT, listStyle: 'none', padding: 0, margin: 0 }}>
      {rows.map((r) => {
        const cells: [string, string, (string | null)?][] = [
          ['Close', px(r.close)],
          ...EMA_COLS.map((c): [string, string, string | null] => {
            const e = emaCell(r, c.key, asOf);
            return [c.label, e.value == null ? '—' : px(e.value), e.why];
          }),
          ['Buy above', px(r.buy_above)], ['Stop', px(r.stop)], ['Risk', pctPts(r.risk_pct)], ['To go', toGo(r)],
        ];
        return (
          <li key={r.symbol} data-testid={`ant-top10-${r.symbol}`} className="ant-top10-card" data-ant-tone={tagPill(r, market).tone}
              onClick={() => toggle(r.symbol)} style={{ ...ANT_FIT, cursor: 'pointer' }}>
            <div className="ant-top10-head" style={ANT_FIT}>
              <OpenButton row={r} open={open === r.symbol} onToggle={() => toggle(r.symbol)} />
              <Ticker row={r} /> <Tag row={r} market={market} /> <span className="ant-small">{words(r.group) ?? '—'}</span>
            </div>
            <div className="ant-top10-mom" data-word={MOM_HEAD} style={ANT_FIT}><Momentum row={r} spy={spyOf(r)} scale={scale} /></div>
            <div style={{ ...ANT_FIT, display: 'grid', gap: '0.2rem 0.6rem', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', marginTop: '0.25rem' }}>
              {cells.map(([label, value, why]) => (
                <div key={label} style={ANT_FIT}>
                  <div className="ant-small">{label}</div>
                  <div className="mono" style={{ fontSize: '0.82rem', fontWeight: label === 'Buy above' ? 700 : 400 }}>{value}</div>
                  {why && <Why text={why} />}
                </div>
              ))}
            </div>
            <div style={{ ...ANT_FIT, fontSize: '0.78rem', marginTop: '0.25rem' }}><span className="ant-small">{TOP10_WORDS.held}:</span> <Held row={r} market={market} /></div>
            {open === r.symbol && <Detail row={r} onOpen={onOpen} />}
          </li>
        );
      })}
    </ul>
    </>
  );
}

/** `wait` = the Short Term list behind this one is not usable now; `gap` = what the page knows it could not read. Both only name an
 *  empty list, never one with rows. */
export function AntonacciTop10({ top, onOpen, onRetry, wait, gap }: {
  top: unknown; onOpen?: (symbol: string) => ReactNode; onRetry?: () => void; wait?: AntWait; gap?: string | null;
}) {
  const stack = useStack();
  const [open, setOpen] = useState<string | null>(null);
  const toggle = (s: string) => setOpen((o) => (o === s ? null : s));
  const list = parseTopWatch(top);
  const rows = (list?.rows ?? []).slice(0, TOP10_MAX);
  const asOf = list?.as_of;
  const { sorted, key, dir, toggle: sortBy, arrow } = useSort<AntTopRow>(rows, {
    ema9: (r) => emaCell(r, 'ema9', asOf).value, ema21: (r) => emaCell(r, 'ema21', asOf).value,
  }, SERVED_ORDER);
  /** High to low, low to high, then the served order again. */
  const click = (k: EmaKey) => sortBy(key === k && dir === 'asc' ? SERVED_ORDER : k);
  const List = stack ? CardRows : DesktopTable;
  const groups = Array.isArray(list?.groups) ? list.groups : [];
  const spyOf = (r: AntTopRow): unknown => groups.find((g) => g?.group === r.group)?.spy_12_1;
  const scale = barScale(rows.flatMap((r) => [r.mom_12_1, spyOf(r)]));
  const market = words(list?.market?.text);
  const marketTone = (market && MARKET_TONE[list?.market?.state ?? '']) || 'warn';
  const empty = list && rows.length === 0 ? emptyState(list, wait, gap) : null;
  const counts = list && rows.length > 0 ? countsLine(list, rows.length) : null;
  return (
    <section data-testid="ant-top10" style={{ ...ANT_FIT, marginTop: '0.6rem' }}>
      <h3 style={{ margin: '0 0 0.2rem', fontSize: '1rem' }}>{TOP10_WORDS.title}</h3>
      <div data-testid="ant-top10-what" className="ant-small" style={ANT_FIT}>{TOP10_WORDS.what}</div>
      {!list && <div role="alert" data-testid="ant-top10-error" className="ant-note" data-ant-tone="bad" data-icon={ANT_TONE_ICON.bad} style={ANT_FIT}>{TOP10_WORDS.error}</div>}
      {list && empty && (
        <div className="ant-empty-line" style={ANT_FIT}>
          <AntPill text={empty.text} tone={empty.tone} testid="ant-top10-empty-state" />{' '}
          <span data-testid="ant-top10-empty">{words(list.reason) ?? words(list.text) ?? TOP10_WORDS.no_reason}</span>
          {empty.missing && <>{' '}<span data-testid="ant-top10-gap">{TOP10_WORDS.not_read}: {empty.missing}</span></>}
          {onRetry && <>{' '}<button type="button" className="ant-again" onClick={onRetry}>{TOP10_WORDS.retry}</button></>}
        </div>
      )}
      {rows.length > 0 && (
        <>
          <div data-testid="ant-top10-market" className="ant-note" data-ant-tone={marketTone} data-icon={ANT_TONE_ICON[marketTone]}
               style={ANT_FIT}>{market ?? TOP10_WORDS.market_unknown}</div>
          {counts && <div data-testid="ant-top10-counts" className="ant-small" style={ANT_FIT}>{counts}</div>}
          <List rows={sorted} asOf={asOf} sort={{ key, dir, arrow, click }} market={list?.market?.state} spyOf={spyOf} scale={scale}
                open={open} toggle={toggle} onOpen={onOpen} />
        </>
      )}
      <div data-testid="ant-top10-footer" className="ant-small" style={{ ...ANT_FIT, marginTop: '0.3rem' }}>{TOP10_WORDS.footer}</div>
    </section>
  );
}

export default AntonacciTop10;
