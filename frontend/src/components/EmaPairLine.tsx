/* EmaPairLine — the last EMA 9 and EMA 21 of a chart that keeps its own lines only (2026-12-28, spec ema-overlay addendum 2
 * §3.3). Text: no line, no swatch, no switch. It names two numbers, their frame and their as-of; it never says what they mean.
 * The test id must not end in -legend or -role: styles/commonWatch.css closes those until "Chart notes" is tapped. */
import { pxText } from '../lib/chartMaps';
import type { EmaPair } from '../lib/emaNumbers';

/** `drawn` = this chart draws the two lines itself (the Luk card with no chart block): "no line" would be false there. */
export function EmaPairLine({ pair, symbol, drawn = false }: { pair: EmaPair; symbol: string; drawn?: boolean }) {
  const nums = [[9, pxText(pair.ema9)], [21, pxText(pair.ema21)]] as const;
  const gone = nums.filter(([, px]) => px === null).map(([p]) => p);
  const parts: Array<string | null> = nums.map(([p, px]) => {
    const why = pair.why && p === gone[gone.length - 1] ? `: ${pair.why}` : '';
    return `${pair.frame} EMA ${p} ${px ?? `unavailable${why}`}`;
  });
  if (gone.length < nums.length) parts.push(pair.asOf, drawn ? null : 'number only, no line');
  return <p className="cw-ema-pair" data-testid={`cw-ema-pair-${symbol}`}>{parts.filter(Boolean).join(' · ')}</p>;
}
