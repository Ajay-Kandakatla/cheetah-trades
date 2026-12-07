import { useQuote } from '../hooks/useWatchlist';
import { quotePrice, quoteExtTag } from '../lib/quoteExt';

/* ==========================================================================
   TickerPrice — small inline price tag for any ticker.
   Renders nothing while loading. Shows $price + day-change % once data arrives.
   2026-12-06 (BUG 1, "fix those bugs.."): never prints $0.00 — a quote whose
   price is not finite and > 0 renders nothing (quotePrice). An extended-hours
   print carries its session tag (🌙 overnight / after hours / pre-market).
   ========================================================================== */

type Props = {
  ticker: string;
  /** When true, render a compact form (price only, no day %) */
  compact?: boolean;
};

export function TickerPrice({ ticker, compact = false }: Props) {
  const q = useQuote(ticker);
  const px = quotePrice(q);
  if (px == null) return null;
  const tag = compact ? null : quoteExtTag(q);
  return (
    <span className="ticker-price mono" title={`As of ${q?.as_of ?? '—'}`}>
      <span className="ticker-price__num">${px.toFixed(2)}</span>
      {!compact && q?.day_pct != null && (
        <span className={`ticker-price__day ${q.day_pct >= 0 ? 'is-up' : 'is-down'}`}>
          {q.day_pct >= 0 ? '▲' : '▼'} {Math.abs(q.day_pct).toFixed(2)}%
        </span>
      )}
      {tag && (
        <span className="ticker-price__ext mono" style={{ marginLeft: 4, opacity: 0.75 }}>
          {tag}
        </span>
      )}
    </span>
  );
}
