/* 🎢 High Beta — the strong / weak price-action views (2026-12-26). Watch only, off by default on the server
 * (chart_maps/high_beta_price_action.PRICE_ACTION_ON). The server classifies, orders and decides whether the read is
 * current; this component formats what it sends and hides nothing on its own (no memo age, no loading state).
 * The table is the tab's own recipe: a sticky Symbol column and the "more columns →" cue (useHScrollCue). */
import { useRef } from 'react';
import type { ReactNode } from 'react';
import { hbActionViews } from '../lib/highBeta';
import type { HbActionView, HbPriceActionBlock, HbPriceActionRow } from '../lib/highBeta';
import { useHScrollCue } from '../hooks/useHScrollCue';
import { TickerLink } from './TickerLink';

const num = (n: unknown): n is number => typeof n === 'number' && Number.isFinite(n);
const pct = (n: unknown) => (num(n) ? (n > 0 ? '+' : '') + n.toFixed(2) : '—');
const px = (n: unknown) => (num(n)
  ? '$' + n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 4 }) : '—');
const words = (s: string) => s.replace(/_/g, ' ');

type Col = { key: string; label: string; num?: boolean; cell: (r: HbPriceActionRow) => ReactNode };
const COLS: Col[] = [
  { key: 'beta', label: 'β', num: true, cell: (r) => (num(r.beta) ? r.beta.toFixed(2) : '—') },
  { key: 'rel21', label: '21d vs SPY (pp)', num: true, cell: (r) => pct(r.relative_21d_pp) },
  { key: 'rel5', label: '5d vs SPY (pp)', num: true, cell: (r) => pct(r.relative_5d_pp) },
  { key: 'adv', label: 'Avg daily $ volume', num: true,
    cell: (r) => (num(r.adv50) ? '$' + Math.round(r.adv50).toLocaleString('en-US') : 'Unknown') },
  { key: 'close', label: 'Close', num: true, cell: (r) => px(r.last_close) },
  { key: 'ema20', label: 'EMA20', num: true, cell: (r) => px(r.ema20) },
  { key: 'ema50', label: 'EMA50', num: true, cell: (r) => px(r.ema50) },
  { key: 'hi5', label: 'Prior 5 high', num: true, cell: (r) => px(r.prior_5_high) },
  { key: 'lo5', label: 'Prior 5 low', num: true, cell: (r) => px(r.prior_5_low) },
  { key: 'daily', label: 'Daily context', cell: (r) => r.ema20_context },
  { key: 'week', label: 'Last full week (%)', num: true,
    cell: (r) => (r.weekly ? <>{pct(r.weekly.return_pct)} · {r.weekly.end}</> : 'Unknown') },
  { key: 'intraday', label: '5m / 60m', cell: () => 'Not read' },
];
const BORROW: Col = { key: 'borrow', label: 'Borrow', cell: () => 'Not read' };

function ActionTable({ rows, view, label }: { rows: HbPriceActionRow[]; view: HbActionView; label: string }) {
  const cols = view === 'weak' ? [...COLS, BORROW] : COLS;
  const ref = useRef<HTMLDivElement>(null);
  const cue = useHScrollCue(ref, cols.map((c) => c.label), [cols.length, rows.length, view]);
  const scrollRight = () => {
    const el = ref.current;
    if (el && typeof el.scrollBy === 'function') el.scrollBy({ left: el.clientWidth * 0.8, behavior: 'smooth' });
  };
  return (
    <>
      {cue.right ? (
        <button type="button" className="hs-morecols" data-testid="cm-hb-action-more-cols"
                title={`Off to the right: ${cue.offRight.join(', ')}`} onClick={scrollRight}>
          {cue.offRight.length} more column{cue.offRight.length === 1 ? '' : 's'} →
        </button>
      ) : null}
      <div className={`hs-scrollwrap${cue.right ? ' is-more-right' : ''}${cue.left ? ' is-more-left' : ''}`}
           data-testid="cm-hb-action-wrap">
        <div className="hs-scroll cm-hb-scroll" ref={ref} onScroll={cue.onScroll}>
          <table className="hs-table cm-hb-table" aria-label={label} data-testid="cm-hb-action-table">
            <thead><tr>
              <th scope="col" className="hs-sym">Symbol</th>
              {cols.map((c) => <th key={c.key} scope="col" className={c.num ? 'hs-num' : undefined}>{c.label}</th>)}
            </tr></thead>
            <tbody>{rows.map((r) => (
              <tr key={r.symbol} data-testid={`cm-hb-action-row-${r.symbol}`}>
                <td className="hs-sym"><TickerLink ticker={r.symbol} fromLabel="High Beta" showWatchlist={false} /></td>
                {cols.map((c) => <td key={c.key} className={c.num ? 'hs-num' : undefined}
                                     data-testid={`cm-hb-action-${c.key}-${r.symbol}`}>{c.cell(r)}</td>)}
              </tr>
            ))}</tbody>
          </table>
        </div>
      </div>
    </>
  );
}

export default function HighBetaPriceAction({ block, view }: { block: HbPriceActionBlock; view: HbActionView }) {
  const served = hbActionViews(block).find((v) => v.key === view);
  if (!served) return null;
  const ready = block.state === 'ready';
  const rows = ready && Array.isArray(block[view]) ? block[view] : [];
  const c = block.coverage;
  const reasons = Object.entries(block.unknown_reasons ?? {});
  return (
    <section data-testid="cm-hb-action" data-state={block.state} aria-label={served.label}>
      <h3>{served.label}</h3>
      {served.order ? <p className="cm-note cm-dim" data-testid="cm-hb-action-order">{served.order}</p> : null}
      <p className="cm-note" data-testid="cm-hb-action-note">{block.note}</p>
      <p className="cm-note cm-dim" data-testid="cm-hb-action-dates">
        Daily bars through <strong>{block.as_of_session ?? 'unknown'}</strong>
        {' · '}β through {block.beta_reference_session ?? 'unknown'}
      </p>
      {ready ? (
        <p className="cm-note cm-dim" data-testid="cm-hb-action-coverage">
          {c.listed} High Beta names · {c.strong} strong · {c.weak} weak · {c.mixed} mixed · {c.unknown} unknown.
          {' '}Showing {rows.length} of {c[view]} (up to {block.display_limit}).
        </p>
      ) : (
        <p className="cm-note" role="status" data-testid="cm-hb-action-unavailable">
          Not shown: {block.reason ? words(block.reason) : 'unknown'}
          {block.expected_session ? ` (${block.expected_session} expected)` : ''}.
        </p>
      )}
      <details className="cm-note cm-dim" data-testid="cm-hb-action-rule">
        <summary>Rule and data</summary>
        <p>{block.rules}</p>
        <p>{block.source}</p>
        {ready && reasons.length > 0
          ? <p>Unknown: {reasons.map(([reason, n]) => `${words(reason)} ${n}`).join(' · ')}</p> : null}
      </details>
      {ready && rows.length === 0
        ? <p className="cm-note" role="status" data-testid="cm-hb-action-empty">No name meets the {view} rule.</p> : null}
      {rows.length > 0 ? <ActionTable rows={rows} view={view} label={served.label} /> : null}
    </section>
  );
}
