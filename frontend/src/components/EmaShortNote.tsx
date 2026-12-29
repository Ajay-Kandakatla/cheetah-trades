/* EmaShortNote — "not enough history" for a chart that has no EMA chips of its own (2026-12-28, spec all-charts rev 2 §3.2).
 * One muted sentence, only where the server tried a line and could not compute it and that line is switched on. Takes the
 * tile BEFORE withEmaOverlay: after the merge the served key is gone. */
import { emaShortNote } from '../lib/emaOverlay';
import type { EmaPeriod } from '../lib/emaTrio';
import type { CmTile } from '../lib/chartMaps';
import '../styles/emaLegend.css';

export function EmaShortNote({ tile, on, frame }: { tile: CmTile; on: ReadonlySet<EmaPeriod>; frame?: string }) {
  const text = emaShortNote(tile, on, frame);
  return text ? <p className="ema-note">{text}</p> : null;
}
