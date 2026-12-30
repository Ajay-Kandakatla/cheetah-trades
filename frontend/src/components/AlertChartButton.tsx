/* 🔔 AlertChartButton — the ⤢ beside a ticker of an alert (2026-12-30, spec alert_links §3.6, package C).
 *
 * Ajay 2026-12-30 (relayed): "wants all alerts clickable directly to exact ticker/chart and appropriate timeframe".
 *
 * The shared ⤢ (ExpandButton) on the frame the alert was read on (lib/alertChart), with the alert set of lines for that one
 * open. A separate control: the ticker beside it keeps opening its SEPA page. It opens in place, so the page keeps its scroll.
 * For the owner only, as ⤢ is. No request, nothing saved. Display only, UNMEASURED. */
import { alertFrameOf } from '../lib/alertChart';
import { ExpandButton } from './ExpandButton';

export function AlertChartButton({ symbol, kind, url, from }: {
  symbol: string; kind?: string | null; url?: string | null; from: string;
}): JSX.Element {
  const { tf, note } = alertFrameOf(kind, url);
  return <ExpandButton symbol={symbol} tf={tf} note={note} from={from} className="alert-chart-btn" alert />;
}
