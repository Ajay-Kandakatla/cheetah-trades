/* The EMA numbers that stand under one chart (2026-12-28). `EmaChips`: the three switches of a chart that can draw the lines,
 * with their as-of and the reason a line is missing. `EmaPairLine`: the last EMA 9 and 21 as text, for the Luk card with no
 * chart block (it draws the two lines and has no switch). They name lines and numbers, never what they mean.
 * The test ids must not end in -legend or -role: styles/commonWatch.css closes those until "Chart notes" is tapped. */
import { useMemo } from 'react';
import { pxText, type CmTile } from '../lib/chartMaps';
import { emaChips, type EmaPair } from '../lib/emaNumbers';
import type { SstEmaRead } from '../lib/sstCharts';
import type { EmaOverlayCtl } from '../hooks/useEmaOverlay';
import { EmaLegend } from './EmaLegend';

/** `tile` BEFORE lib/emaOverlay.withEmaOverlay. `read` = Minervini's served `ema_read`; absent for every other chart. */
export function EmaChips({ tile, frame, symbol, ema, read }: { tile: CmTile; frame: string; symbol: string; ema: EmaOverlayCtl; read?: SstEmaRead | null }) {
  const { rows, tail, notes } = useMemo(() => emaChips(tile, ema.on, frame, read), [tile, ema.on, frame, read]);
  return (
    <>
      <EmaLegend rows={rows} onToggle={ema.toggle} tail={tail} testId={`ema-legend-${symbol}`} />
      {notes.map((n) => <p key={n} className="ema-note">{n}</p>)}
    </>
  );
}

export function EmaPairLine({ pair, symbol }: { pair: EmaPair; symbol: string }) {
  const nums = [[9, pxText(pair.ema9)], [21, pxText(pair.ema21)]] as const;
  const gone = nums.filter(([, px]) => px === null).map(([p]) => p);
  const parts: Array<string | null> = nums.map(([p, px]) => {
    const why = pair.why && p === gone[gone.length - 1] ? `: ${pair.why}` : '';
    return `${pair.frame} EMA ${p} ${px ?? `unavailable${why}`}`;
  });
  if (gone.length < nums.length) parts.push(pair.asOf);
  return <p className="cw-ema-pair" data-testid={`cw-ema-pair-${symbol}`}>{parts.filter(Boolean).join(' · ')}</p>;
}
