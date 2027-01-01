/* LukModifiedFolds — what the LUK-MODIFIED tab keeps closed (the i rules, the shadow log) and the intraday answer
 * (2026-12-31, spec §3). The shadow log is asked for when it is opened, never before. */
import { useState, type ReactNode } from 'react';
import { SymbolLink } from './SymbolLink';
import { lkmRequest } from '../lib/lukModifiedApi';
import {
  fixed, LKM_INTRADAY_LABEL, LKM_KINDS, LKM_UNKNOWN, price, stateOf, type LkmEvent, type LkmFrame, type LkmIntraday, type LkmKind, type LkmScan, type LkmState,
} from '../lib/lukModified';

/** A state, in its colour and always with its word. */
export function StateChip({ state }: { state: LkmState }) {
  const s = stateOf(state);
  return <span className={`lkm-chip lkm-${s.tone}`}>{s.label}</span>;
}
export function KindTag({ kind }: { kind: LkmKind | null }) {
  const k = LKM_KINDS.find((x) => x.key === kind);
  return k ? <span className={`lkm-chip lkm-kind lkm-kind--${k.key}`}>{k.label}</span> : null;
}

/** An instant as New York time; a stamp with no zone is printed as it came. */
export function when(v: string | null | undefined): string {
  if (!v) return LKM_UNKNOWN;
  if (!/(Z|[+-]\d{2}:?\d{2})$/.test(v) || Number.isNaN(Date.parse(v))) return v;
  return `${new Date(v).toLocaleString('en-US', { timeZone: 'America/New_York', dateStyle: 'medium', timeStyle: 'short' })} ET`;
}

export function Fold({ label, testid, onOpen, children }: { label: string; testid: string; onOpen?: () => void; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <section className="lkm-fold">
      <button type="button" className="ggw-btn" aria-expanded={open} data-testid={testid}
              onClick={() => { if (!open) onOpen?.(); setOpen(!open); }}>{open ? '▾' : '▸'} {label}</button>
      {open ? <div className="lkm-fold-body">{children}</div> : null}
    </section>
  );
}

export function RulesFold({ scan }: { scan: LkmScan | null }) {
  const tau = scan?.tau;
  return (
    <Fold label="ⓘ Rules" testid="lkm-rules">
      <p><b>Research only, not A+, no measured edge.</b> Nothing here sends an alert, sizes a trade or places an order. These are
        not Luk&rsquo;s own rules and not Gajjala&rsquo;s.</p>
      <p><b>Gap.</b> The distance between the 9 and the 21 EMA, as a share of the close and in daily ranges (the mean true range of
        the last 14 bars).</p>
      <ul>
        <li><b>S</b>: the gap is at most 1% of the close on this bar, and smaller than five bars ago.</li>
        <li><b>W</b>: the same zone on any of the last five bars, with the direction read on this bar.</li>
        <li><b>N</b>: the gap in ranges is at or under the study&rsquo;s cut point, and smaller than five bars ago.</li>
        <li><b>D</b>: S, with at least 3 of the last 5 bars at or under 1%.</li>
        <li><b>ND</b>: N, with at least 3 of the last 5 bars at or under the cut point.</li>
      </ul>
      <p data-testid="lkm-tau">Cut point: {tau == null ? 'not copied from the study yet' : `${tau} ranges`}{tau != null && scan?.tau_source ? ` (${scan.tau_source})` : ''}.</p>
      <p><b>Early</b>: the close is past both EMAs and both moved that way over 1 bar. <b>Confirmed</b>: also over 3 bars.
        <b> Watch</b>: in the zone, no direction yet.</p>
      <p><b>Merge</b>: at least 3 of the last 5 bars in the zone. <b>Pass-through</b>: fewer, one line crossing the other at speed.</p>
      <p><b>Invalidation</b>: the lowest low of five bars for a bull state, the highest high for a bear state. That level is a
        research choice, nobody&rsquo;s rule.</p>
      <p>Completed daily bars the app already stores. A name needs 252 of them. The 1-minute and 5-minute check was not tested.</p>
    </Fold>
  );
}

export function EventsFold() {
  const [rows, setRows] = useState<LkmEvent[] | null>(null);
  const [error, setError] = useState('');
  const open = () => {
    setRows(null); setError('');
    lkmRequest<{ rows: LkmEvent[] }>('/events?limit=100').then((r) => setRows(r.rows ?? []), (e: Error) => setError(e.message));
  };
  return (
    <Fold label="Shadow log" testid="lkm-events" onOpen={open}>
      {error ? <p role="alert">{error}</p> : !rows ? <p>Loading the log…</p> : !rows.length ? <p>Nothing logged yet.</p> : (
        <div className="lkm-scroll"><table className="lkm-table">
          <thead><tr>{['Symbol', 'State', 'Kind', 'Variant', 'Bar', 'Close', 'Invalidation', 'Logged'].map((h) => <th key={h}>{h}</th>)}</tr></thead>
          <tbody>{rows.map((e) => (
            <tr key={e.event_id}>
              <td><SymbolLink symbol={e.symbol} /></td><td><StateChip state={e.state} /></td><td><KindTag kind={e.kind} /></td><td>{e.variant}</td>
              <td>{e.bar_date}</td><td>{price(e.close)}</td><td>{price(e.invalidation)}</td><td>{when(e.logged_at)}</td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
    </Fold>
  );
}

export function IntradayPanel({ data, error, onClose }: { data: LkmIntraday | null; error: string; onClose: () => void }) {
  if (!data && !error) return null;
  const cell = (s: LkmFrame | undefined) => (s === null ? 'no state' : !s || s === 'unknown' ? LKM_UNKNOWN : <StateChip state={s} />);
  return (
    <section className="lkm-intraday" data-testid="lkm-intraday" aria-label="Intraday check">
      <p className="lkm-line"><b>{LKM_INTRADAY_LABEL}</b> <button type="button" className="ggw-btn" onClick={onClose}>Close</button></p>
      {error ? <p role="alert">{error}</p> : null}
      {data ? (
        <div className="lkm-scroll"><table className="lkm-table">
          <thead><tr>{['Symbol', '1m', '5m', 'Bar', 'Volume ratio', 'Invalidation'].map((h) => <th key={h}>{h}</th>)}</tr></thead>
          <tbody>{(data.rows ?? []).map((r) => (
            <tr key={r.symbol}>
              <td><SymbolLink symbol={r.symbol} /></td>
              {r.unavailable ? <td colSpan={5}>Not read: {r.unavailable}</td> : <>
                <td>{cell(r.frame_1m)}</td><td>{cell(r.frame_5m)}</td><td>{when(r.bar_as_of)}</td>
                <td>{fixed(r.volume_ratio, 2, '×')}</td><td>{price(r.invalidation)}</td>
              </>}
            </tr>
          ))}</tbody>
        </table></div>
      ) : null}
    </section>
  );
}
