/* alertRvol — the one relative-volume sentence of an alert-opened ⤢ chart (2026-12-30, spec alert_links §3.5).
 *
 * The block is SERVED (backend rvol_obs.serve.chart_reads) and read through lib/rvolObs, the boards' own reader: no volume level
 * and no number is made up here. It is the last COMPLETED session, never today's live volume. A value that could not be read
 * says "unavailable", never a zero. A half day among the two sessions is said in the served words. Display only, UNMEASURED. */
import { rvolBlock, rvolCellView, rvolFault, rvolRead } from './rvolObs';
import type { TvcNote } from './tvcBars';

const note = (text: string): TvcNote => ({ kind: 'rvol', text });

/** null = no block was served (an older api, or still reading): nothing is said. */
export function alertRvolNote(raw: unknown, symbol: string): TvcNote | null {
  if (raw == null) return null;
  const fault = rvolFault(raw);
  if (fault) return note(fault);
  const block = rvolBlock(raw);
  const r = block ? rvolRead(block, symbol) : null;
  const v = rvolCellView(r);
  if (!r || !v.ok) return note(`Relative volume ${v.naText}.`);
  const change = v.priorMissing ? `${v.now}, prior session unavailable` : `${v.prior} → ${v.now}${v.delta ? ` (${v.delta})` : ''}`;
  const day = r.as_of ? `, ${r.as_of.slice(5, 10)} close` : '';
  return note(`Relative volume ${change}${day}${r.asof_text ? ` (${r.asof_text})` : ''}.${r.half_text ? ` ${r.half_text}.` : ''}`);
}
