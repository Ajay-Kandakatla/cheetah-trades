/* ⤢ ExpandButton — the one button every chart card uses to open the shared expanded chart (2026-12-29, spec
 * shared-expand rev 2 §3.3, package B).
 *
 * Ajay 2026-12-29: "Add the same Expand button on SEPA candidate menu top-right, every relevant SEPA candidate/chart
 * card, and Common Watch watchlist cards/rows".
 *
 * Cards are links: the click never navigates (preventDefault + stopPropagation, the GgWatchButton rule), and Enter /
 * Space on the button never reach a card's own key handler. Renders nothing for anyone but the owner, or when the symbol
 * is not a plain ticker. No request of its own, on render or on click.
 *
 * 2026-12-30 (spec alert_links §3.6): `alert` opens it with the alert set for that one open, `note` says why it opened on that
 * frame. Absent → as before. */
import { GGW_STRETCH } from '../lib/gajjalaWatch';
import { expandSymbol, openExpandView, useExpandAllowed } from '../lib/expandView';
import '../styles/expandButton.css';

export function ExpandButton({ symbol, tf, from, className, alert, note }: {
  symbol: string; tf?: string | null; from: string; className?: string; alert?: boolean; note?: string | null;
}): JSX.Element | null {
  const allowed = useExpandAllowed();
  const sym = expandSymbol(symbol);
  if (!allowed || !sym) return null;
  const title = `Open ${sym} in the full chart`;
  return (
    <button type="button" className={className ? `expand-btn ${className}` : 'expand-btn'} data-testid={`expand-btn-${sym}`}
            title={title} aria-label={title}
            onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') e.stopPropagation(); }}
            onClick={(e) => {
              e.preventDefault();
              e.stopPropagation();
              openExpandView({ symbol: sym, tf, from, opener: e.currentTarget, alert, note });
            }}>
      {GGW_STRETCH.open}
    </button>
  );
}
