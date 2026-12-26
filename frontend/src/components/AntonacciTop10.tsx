/* Antonacci tab — "Top 10 to watch" (brief top10 2026-12-25; stage 2 puts it first on the tab, right under the reads line).
 *
 * Ajay 2026-12-25: "It just a bunch of tickets alphabetically I was expecting a watch list of entry list for me like
 * top 10". The list is built and ordered by backend/sepa/antonacci/top_watch.py. This file prints the served rows in
 * the served order: it computes no level, no percent, no rank and no tag, and it never pads.
 *
 * WATCH ONLY: no order, alert, size or seat control here.
 *  - One title, one line that says what the list is, one market line, the rows, one footer line. Empty = the one served reason, never a blank box;
 *    when the setups list behind it is not ready the page hands in `onRetry` and a "Try again" button sits beside the reason.
 *  - A reply of the wrong shape is an ERROR, never an empty list.
 *  - Desktop = a compact table that fits its box (the app's own `table` rule asks for 1400 px: switched off here). Phone (house 720 px break) = stacked rows, no side scroll.
 *  - One served tag a row (top_watch.tag_of): Check deal, Watch only, Almost, "Setup ready — watch only" or Ready. "Ready" is
 *    printed only when the row also says its deal, splits, Treasury bill and fund holdings all pass and the market is known
 *    and not in correction; "Setup ready — watch only" only on a row whose setup is done. A reply that does not agree with
 *    itself reads "Status not known".
 *  - "Holding it back" prints the served words, the stock's own first. The closed row shows HELD_SHOWN of them and "+n more";
 *    the opened row prints them all.
 *  - A setup that already broke out prints "broke out" under To go, never a negative distance.
 *  - A tap on a row opens it: the setup, the fund and whose label ties the stock to it, the deal and split words, then whatever `onOpen(symbol)` returns (the chart).
 *    `onOpen` is a render prop, called only for the open row, so no chart is asked for before a tap. The ticker is the
 *    existing `SstSymbolLink`; tapping it opens the SEPA page and does not open the row.
 */
import { Fragment, useEffect, useState, type ReactNode } from 'react';
import { SstSymbolLink } from './BrokenTrendSection';
import { ANT_FIT, pctPts, px } from '../lib/antonacci';

export type AntTopStatus = 'ready' | 'almost';
/** One served row. `risk_pct` and `to_go_pct` are already percents (7.4 = 7.4%), not fractions. */
export type AntTopRow = {
  rank: number; symbol: string; group: string; fund?: string | null; group_note?: string | null;
  close: number | null; buy_above: number | null; stop: number | null;
  risk_pct: number | null; to_go_pct: number | null; mom_12_1?: number | null;
  /** `setup_state` "buy_ready" = it already broke out. */
  setup?: string | null; setup_state?: string | null; status: AntTopStatus; missing?: string | null;
  tag?: string | null; holding?: string[] | null; caution?: string | null;
  deal_ok?: boolean | null; deal_text?: string | null; split_ok?: boolean | null; split_text?: string | null;
  bill_ok?: boolean | null; bill_text?: string | null; holdings_ok?: boolean | null; holdings_text?: string | null;
};
export type AntTopWatch = {
  as_of?: string | null; rows: AntTopRow[]; n_ready?: number; n_almost?: number;
  market?: { state?: string | null; text?: string | null } | null;
  pool_n?: number; dropped?: Record<string, number>; groups?: unknown[]; text?: string | null;
};

export const TOP10_MAX = 10;
/** A LOOK value, MINE: how many "Holding it back" words the closed row prints. */
export const HELD_SHOWN = 3;
export const TOP10_PHONE_MQ = '(max-width: 720px)';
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
  setup_ready: 'Setup ready — watch only',
  status_unknown: 'Status not known',
  held: 'Holding it back',
  held_unknown: 'not known',
  broke_out: 'broke out',
  retry: 'Try again',
} as const;
const HEADS = ['#', 'Ticker', 'Group', 'Close', 'Buy above', 'Stop', 'Risk', 'To go', TOP10_WORDS.held] as const;

const isObj = (v: unknown): v is Record<string, unknown> => v != null && typeof v === 'object' && !Array.isArray(v);
const words = (v: unknown): string | null => (typeof v === 'string' && v.trim() ? v.trim() : null);

const MARKET_CLEAR = 'not_correction';                        // the server's own state word (filters.REGIME_OK)
const PLAIN_TAGS: readonly string[] = [TOP10_WORDS.check_deal, TOP10_WORDS.watch_only, TOP10_WORDS.almost];

/** The served tag. "Ready" is refused unless the row and the market line agree with it; an unknown word is never printed. */
export function tagWords(r: AntTopRow, market: string | null | undefined): string {
  if (typeof r.tag === 'string' && PLAIN_TAGS.includes(r.tag)) return r.tag;
  if (r.tag === TOP10_WORDS.setup_ready && r.status === 'ready') return TOP10_WORDS.setup_ready;
  const clear = r.status === 'ready' && r.deal_ok === true && r.split_ok === true && r.bill_ok === true && r.holdings_ok === true
    && market === MARKET_CLEAR;
  return r.tag === TOP10_WORDS.ready && clear ? TOP10_WORDS.ready : TOP10_WORDS.status_unknown;
}
const heldWords = (r: AntTopRow): string[] => (Array.isArray(r.holding) ? r.holding : []).map(words).filter((w): w is string => w != null);
/** The closed row's "Holding it back": the first served words, then how many more the opened row prints. */
function heldBack(r: AntTopRow): string {
  const all = heldWords(r);
  const more = all.length - HELD_SHOWN;
  return [...all.slice(0, HELD_SHOWN), ...(more > 0 ? [`+${more} more`] : [])].join(' · ') || TOP10_WORDS.held_unknown;
}
const toGo = (r: AntTopRow): string => (r.setup_state === 'buy_ready' ? TOP10_WORDS.broke_out : pctPts(r.to_go_pct));

/** The served list, or null when its shape is wrong. One bad row refuses the list: a hole is not shown as a shorter list. */
export function parseTopWatch(raw: unknown): AntTopWatch | null {
  if (!isObj(raw) || !Array.isArray(raw.rows)) return null;
  const ok = raw.rows.every((r) => isObj(r) && words(r.symbol) != null && typeof r.rank === 'number' && Number.isFinite(r.rank));
  return ok ? (raw as unknown as AntTopWatch) : null;
}

function usePhone(): boolean {
  const read = () => typeof window !== 'undefined' && typeof window.matchMedia === 'function'
    && window.matchMedia(TOP10_PHONE_MQ).matches;
  const [phone, setPhone] = useState(read);
  useEffect(() => {
    if (typeof window.matchMedia !== 'function') return undefined;
    const m = window.matchMedia(TOP10_PHONE_MQ);
    const on = () => setPhone(m.matches);
    on();
    m.addEventListener?.('change', on);
    return () => m.removeEventListener?.('change', on);
  }, []);
  return phone;
}

function Tag({ text }: { text: string }) {
  const ready = text === TOP10_WORDS.ready;
  const tone = ready ? 'var(--cm-green, #22c55e)' : text === TOP10_WORDS.check_deal ? 'var(--warn, #e8a33d)' : 'var(--cm-slate, #94a3b8)';
  return (
    <span data-testid="ant-top10-tag"
          style={{ display: 'inline-block', marginLeft: 6, padding: '0 6px', borderRadius: 8, fontSize: '0.68rem',
                   fontWeight: ready ? 700 : 400, color: tone, border: `1px solid ${tone}` }}>
      {text}
    </span>
  );
}

function OpenButton({ row, open, onToggle }: { row: AntTopRow; open: boolean; onToggle: () => void }) {
  return (
    <button type="button" aria-expanded={open} aria-label={`${row.symbol} details`} data-testid={`ant-top10-toggle-${row.symbol}`}
            onClick={(e) => { e.stopPropagation(); onToggle(); }}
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
  const line = [words(row.setup), fund, words(row.deal_text), words(row.split_text), words(row.bill_text), words(row.holdings_text)].filter(Boolean).join(' · ');
  const held = heldWords(row);
  return (
    <div data-testid={`ant-top10-open-${row.symbol}`} onClick={(e) => e.stopPropagation()} style={{ ...ANT_FIT, padding: '0.3rem 0', cursor: 'auto' }}>
      {line && <div style={{ ...ANT_FIT, fontSize: '0.72rem', opacity: 0.8 }}>{line}</div>}
      {held.length > HELD_SHOWN && (
        <div data-testid={`ant-top10-held-${row.symbol}`} style={{ ...ANT_FIT, fontSize: '0.72rem', opacity: 0.8 }}>{TOP10_WORDS.held}: {held.join(' · ')}</div>
      )}
      {onOpen?.(row.symbol)}
    </div>
  );
}

type ListProps = { rows: AntTopRow[]; market: string | null | undefined; open: string | null; toggle: (s: string) => void; onOpen?: (symbol: string) => ReactNode };
const cell = { padding: '4px 8px', borderBottom: '1px solid var(--hairline,#2a2a2a)', textAlign: 'left', verticalAlign: 'top' } as const;

/** A price never breaks across two lines. */
const num = { ...cell, whiteSpace: 'nowrap' } as const;

function DesktopTable({ rows, market, open, toggle, onOpen }: ListProps) {
  return (
    <div style={{ ...ANT_FIT, overflowX: 'auto' }}>
      <table data-testid="ant-top10-table" style={{ borderCollapse: 'collapse', fontSize: '0.8rem', minWidth: 0, width: '100%' }}>
        <thead><tr>{HEADS.map((h) => <th key={h} scope="col" style={cell}>{h}</th>)}</tr></thead>
        <tbody>
          {rows.map((r) => (
            <Fragment key={r.symbol}>
              <tr data-testid={`ant-top10-${r.symbol}`} onClick={() => toggle(r.symbol)} style={{ cursor: 'pointer' }}>
                <td className="mono" style={cell}><OpenButton row={r} open={open === r.symbol} onToggle={() => toggle(r.symbol)} /></td>
                <td style={cell}><Ticker row={r} /><Tag text={tagWords(r, market)} /></td>
                <td style={cell}>{words(r.group) ?? '—'}</td>
                <td className="mono" style={num}>{px(r.close)}</td>
                <td className="mono" style={{ ...num, fontWeight: 700 }}>{px(r.buy_above)}</td>
                <td className="mono" style={num}>{px(r.stop)}</td>
                <td className="mono" style={num}>{pctPts(r.risk_pct)}</td>
                <td className="mono" style={num}>{toGo(r)}</td>
                <td style={cell}>{heldBack(r)}</td>
              </tr>
              {open === r.symbol && <tr><td colSpan={HEADS.length} style={cell}><Detail row={r} onOpen={onOpen} /></td></tr>}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function PhoneRows({ rows, market, open, toggle, onOpen }: ListProps) {
  return (
    <ul data-testid="ant-top10-stack" style={{ ...ANT_FIT, listStyle: 'none', padding: 0, margin: 0 }}>
      {rows.map((r) => {
        const cells: [string, string][] = [
          ['Close', px(r.close)], ['Buy above', px(r.buy_above)], ['Stop', px(r.stop)],
          ['Risk', pctPts(r.risk_pct)], ['To go', toGo(r)],
        ];
        return (
          <li key={r.symbol} data-testid={`ant-top10-${r.symbol}`} onClick={() => toggle(r.symbol)}
              style={{ ...ANT_FIT, borderBottom: '1px solid var(--hairline,#2a2a2a)', padding: '0.5rem 0', cursor: 'pointer' }}>
            <div style={{ ...ANT_FIT, fontSize: '0.86rem' }}>
              <OpenButton row={r} open={open === r.symbol} onToggle={() => toggle(r.symbol)} />
              <Ticker row={r} /><Tag text={tagWords(r, market)} />
              <span style={{ marginLeft: 6, fontSize: '0.76rem', opacity: 0.8 }}>{words(r.group) ?? '—'}</span>
            </div>
            <div style={{ ...ANT_FIT, display: 'grid', gap: '0.2rem 0.6rem', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', marginTop: '0.25rem' }}>
              {cells.map(([label, value]) => (
                <div key={label} style={ANT_FIT}>
                  <div style={{ fontSize: '0.66rem', opacity: 0.7 }}>{label}</div>
                  <div className="mono" style={{ fontSize: '0.82rem', fontWeight: label === 'Buy above' ? 700 : 400 }}>{value}</div>
                </div>
              ))}
            </div>
            <div style={{ ...ANT_FIT, fontSize: '0.76rem', marginTop: '0.2rem' }}>{TOP10_WORDS.held}: {heldBack(r)}</div>
            {open === r.symbol && <Detail row={r} onOpen={onOpen} />}
          </li>
        );
      })}
    </ul>
  );
}

export function AntonacciTop10({ top, onOpen, onRetry }: { top: unknown; onOpen?: (symbol: string) => ReactNode; onRetry?: () => void }) {
  const phone = usePhone();
  const [open, setOpen] = useState<string | null>(null);
  const toggle = (s: string) => setOpen((o) => (o === s ? null : s));
  const list = parseTopWatch(top);
  const rows = (list?.rows ?? []).slice(0, TOP10_MAX);
  const List = phone ? PhoneRows : DesktopTable;
  return (
    <section data-testid="ant-top10" style={{ ...ANT_FIT, marginTop: '0.6rem' }}>
      <h3 style={{ margin: '0 0 0.2rem', fontSize: '1rem' }}>{TOP10_WORDS.title}</h3>
      <div data-testid="ant-top10-what" style={{ ...ANT_FIT, fontSize: '0.74rem', opacity: 0.8 }}>{TOP10_WORDS.what}</div>
      {!list && <div role="alert" data-testid="ant-top10-error" style={{ ...ANT_FIT, fontSize: '0.8rem', color: 'var(--negative, #ef4444)' }}>{TOP10_WORDS.error}</div>}
      {list && rows.length === 0 && (
        <div style={{ ...ANT_FIT, fontSize: '0.8rem' }}>
          <span data-testid="ant-top10-empty">{words(list.text) ?? TOP10_WORDS.no_reason}</span>
          {onRetry && <>{' '}<button type="button" onClick={onRetry} style={{ fontSize: '0.72rem' }}>{TOP10_WORDS.retry}</button></>}
        </div>
      )}
      {rows.length > 0 && (
        <>
          <div data-testid="ant-top10-market" style={{ ...ANT_FIT, fontSize: '0.8rem', marginBottom: '0.2rem' }}>{words(list?.market?.text) ?? TOP10_WORDS.market_unknown}</div>
          <List rows={rows} market={list?.market?.state} open={open} toggle={toggle} onOpen={onOpen} />
        </>
      )}
      <div data-testid="ant-top10-footer" style={{ ...ANT_FIT, fontSize: '0.72rem', opacity: 0.75, marginTop: '0.3rem' }}>{TOP10_WORDS.footer}</div>
    </section>
  );
}

export default AntonacciTop10;
