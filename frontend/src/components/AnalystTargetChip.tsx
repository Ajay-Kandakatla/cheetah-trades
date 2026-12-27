/* 🔭 AnalystTargetChip — the analyst rating and the gap to the analyst target, one chip per name (2026-12-27,
 * analyst-targets spec §3.6, WP-3).
 *
 * Ajay: "Also to explosive growth and High BETA and BNF and all the other tabs add the actual analyst rating."
 *
 * Every word is SERVED (GET /chart-maps/analyst-targets/map); this file computes nothing and types no word. Loading, failed
 * or malformed → null: no element, no space (`lead` lives inside for that reason). An answered name always prints, "no
 * analyst data" included. Two tones only, muted and warn. Display only: no alert, no lane, no order. NOT measured.
 *
 * - `compact` prints the served short form (table cells); the full text then leads the hover and the screen-reader label.
 * - `lead` puts one separating space before the chip.
 * - `link` opens the ticker's Analysis tab and keeps the click from its row. Never use it inside another link. */
import { useAnalystTargets } from '../hooks/useAnalystTargets';
import { atFullLabel } from '../lib/analystTargets';
import { TickerLink } from './TickerLink';
import '../styles/analystTargetChip.css';

export function AnalystTargetChip({ symbol, className = 'cm-badge', compact, lead, link }: {
  symbol: string; className?: string; compact?: boolean; lead?: boolean; link?: boolean;
}) {
  const { read } = useAnalystTargets(symbol);
  if (!read) return null;
  const full = compact ? atFullLabel(read) : read.title;
  const chip = (
    <span className={`${className} at-chip at-chip--${read.tone}`} title={full || undefined}
          aria-label={compact ? full : undefined} role={compact ? 'note' : undefined}
          data-testid="at-chip" data-at-state={read.state}>
      {compact ? read.compact : read.text}
    </span>
  );
  return (
    <>
      {lead ? ' ' : null}
      {link ? (
        <span className="at-chip-link" onClick={(e) => e.stopPropagation()}>
          <TickerLink ticker={symbol.trim().toUpperCase()} tab="analysis" showWatchlist={false}>{chip}</TickerLink>
        </span>
      ) : chip}
    </>
  );
}
