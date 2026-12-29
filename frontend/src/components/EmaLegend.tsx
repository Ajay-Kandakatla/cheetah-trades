/* EmaLegend — EMA 9 / 21 / 50 by name, with each line's last value, and the switch for each (2026-12-28, spec ema-overlay
 * rev 2 §3.4). The value is always printed here because a crowded chart gutter may drop a line's own label. One row per
 * frame drawn; a tap switches that period on every frame of the scope. It names lines; it never says what they mean. */
import { Fragment } from 'react';
import { EMA_TRIO, type EmaPeriod } from '../lib/emaTrio';
import { emaNote, type EmaState } from '../lib/emaOverlay';
import { pxText } from '../lib/chartMaps';
import '../styles/emaLegend.css';

export type EmaLegendRow = { frame: string; states: EmaState[]; served: boolean };

type Props = { rows: EmaLegendRow[]; onToggle: (period: EmaPeriod) => void; tail?: string; testId?: string };

export function EmaLegend({ rows, onToggle, tail, testId }: Props) {
  if (!rows.length) return null;
  const notes = rows.flatMap((r) => r.states.map((s) => emaNote(s, r.frame, r.served))).filter((n): n is string => n !== null);
  return (
    <div className="ema-legend" role="group" aria-label="EMA lines" data-testid={testId}>
      {rows.map((r) => (
        <Fragment key={r.frame}>
          {EMA_TRIO.map((spec) => {
            const s = r.states.find((x) => x.period === spec.period);
            if (!s) return null;
            const px = pxText(s.last);
            return (
              <button key={spec.tone} type="button" className="ema-chip" aria-pressed={s.state !== 'off'}
                      data-tone={spec.tone} data-state={s.state} onClick={() => onToggle(spec.period)}
                      title={`${spec.label}: exponential average of this chart's own closes. A drawing, not a signal.${s.from ? ` Starts ${s.from}.` : ''}`}>
                <i className="ema-sw" style={{ color: spec.color }} aria-hidden="true" />
                {`${r.frame} ${spec.label}${px === null ? '' : ` ${px}`}`}
              </button>
            );
          })}
        </Fragment>
      ))}
      {tail ? <span className="ema-tail">{tail}</span> : null}
      {notes.map((n) => <p key={n} className="ema-note">{n}</p>)}
    </div>
  );
}
