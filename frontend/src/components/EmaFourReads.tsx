/* The four EMA 9 / 21 / 50 reads, drawn (Ajay via Dot 2026-12-28): Location, Slope, Order, Compression, on DAILY completed
 * bars, with the WEEKLY read in its own labelled block when it is served. Facts only: no colour verdict, no arrow that means
 * good or bad, no word the server did not send. Closed by default (one short line); the figures open on a tap. */
import { emaCompressionLine, emaNum, emaOrderLine, emaPct, emaPx, emaShortLine, emaUnit, type EmaRead, type EmaReads } from '../lib/emaFourReads';
import '../styles/emaFourReads.css';

function Block({ r, id }: { r: EmaRead; id: string }) {
  const unit = emaUnit(r);
  return (
    <div className="efr-block" data-testid={`${id}-${r.basis}`} data-state={r.state}>
      <p className="efr-basis">
        <b>{r.basis_text}</b>{r.as_of ? ` · as of ${r.as_of}` : ''}{r.bars ? ` · ${r.bars} bars` : ''}
        {r.close !== null ? ` · close ${emaPx(r.close)}` : ''}
      </p>
      {r.state !== 'ok' ? (
        <p className="efr-unknown" data-testid={`${id}-${r.basis}-unknown`}>Unknown{r.reason ? `: ${r.reason}` : ''}</p>
      ) : (
        <>
          <table className="efr-table">
            <thead>
              <tr>
                <th scope="col">EMA</th>
                <th scope="col">Value</th>
                <th scope="col" title="Location: close minus the EMA, and close / EMA − 1">Location</th>
                <th scope="col" title={`Slope: the EMA now against the EMA ${r.lookback} completed ${unit} ago`}>Slope ({r.lookback} {unit})</th>
              </tr>
            </thead>
            <tbody>
              {r.emas.map((e) => (
                <tr key={e.span} data-testid={`${id}-${r.basis}-ema-${e.span}`}>
                  <th scope="row">{e.span}</th>
                  <td>{emaPx(e.value)}</td>
                  <td>{e.value === null ? 'unknown' : `${e.side} · ${emaNum(e.diff, true)} · ${emaPct(e.pct)}`}</td>
                  <td>{e.chg_pct === null ? 'unknown' : `${e.slope} · ${emaPct(e.chg_pct)}`}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="efr-line" data-testid={`${id}-${r.basis}-order`}><b>Order</b> {emaOrderLine(r)}</p>
          <p className="efr-line" data-testid={`${id}-${r.basis}-compression`}>
            <b>Compression</b> {emaCompressionLine(r)}
          </p>
        </>
      )}
    </div>
  );
}

/** `id` makes the test ids unique on a page with many names. `label` names whose reads these are, for a screen reader. */
export function EmaFourReads({ reads, id, label }: { reads: EmaReads | null; id: string; label: string }): JSX.Element | null {
  if (!reads) return null;
  return (
    <details className="efr" data-testid={id}>
      <summary aria-label={`EMA 9, 21 and 50 reads for ${label}`}>
        <span className="efr-tag">9 / 21 / 50</span> <span className="efr-short">{emaShortLine(reads.daily)}</span>
      </summary>
      {reads.daily ? <Block r={reads.daily} id={id} /> : null}
      {reads.weekly ? <Block r={reads.weekly} id={id} /> : null}
      <p className="efr-note">Facts only. A narrower or wider gap is a measurement, not a direction.</p>
    </details>
  );
}
