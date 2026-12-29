/* EmaSwitch — the EMA 9 / 21 / 50 switches for a board of small charts (2026-12-28, spec all-charts rev 2 §3.2): the legend's
 * chips without numbers, one set for the whole board. `label` names the group. It names lines, never what they mean. */
import { EMA_TRIO } from '../lib/emaTrio';
import type { EmaOverlayCtl } from '../hooks/useEmaOverlay';
import '../styles/emaLegend.css';

export function EmaSwitch({ ctl, label }: { ctl: EmaOverlayCtl; label: string }) {
  return (
    <div className="ema-legend ema-switch" role="group" aria-label={label}>
      {EMA_TRIO.map((s) => {
        const on = ctl.on.has(s.period);
        return (
          <button key={s.tone} type="button" className="ema-chip" aria-pressed={on} data-tone={s.tone}
                  data-state={on ? 'drawn' : 'off'} onClick={() => ctl.toggle(s.period)}
                  title={`${s.label}: exponential average of each chart's own closes. A drawing, not a signal.`}>
            <i className="ema-sw" style={{ color: s.color }} aria-hidden="true" />
            {s.label}
          </button>
        );
      })}
    </div>
  );
}
