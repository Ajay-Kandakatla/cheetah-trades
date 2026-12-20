/* 📰 NewsOvernightChip — the overnight-news label of a name, on Chart Maps tiles and SEPA cards (2026-12-20, spec
 * news_track §3.4).
 *
 * Ajay 2026-12-20: "During our scan for all stocks use this new results to have a bullish or bearish sentiment and also
 * maintaing a track record... of if the reaction is actual winrate"
 *
 * Two mounts, ONE render:
 *   - NewsOvernightChip — prop-fed: PatternChart passes `tile.news_overnight`, which only the reader's GET /chart-maps
 *     tiles carry (backend chart_maps/news_overnight_chip.with_chips, on a COPY of the tile). Every other route's tile
 *     (🚩 / 👀 / 🥇, Support, EMA frames, POTUS) has no block, so it draws nothing — no opt-out needed.
 *   - NewsOvernightSymbolChip — symbol-fed: the SEPA card looks its symbol up in the ONE shared /chips read
 *     (hooks/useNewsOvernightChips).
 *
 * The face text and the hover lines are the SERVED strings, printed verbatim (the 🟢 / 🔴 dot, the side word, n and the
 * view's badge word, UNMEASURED today). A <button>, NEVER an anchor: the tile root is one router link and the SEPA card
 * is a click target, so a nested link would be invalid and swallow the tap. The click stops the event and navigates to
 * the served in-app href (the Overnight view on that session); no href → navigates nowhere, still stops the event.
 * Neutral body; only a 1px side rule tells the side apart (styles/newsOvernightChip.css). Display only — gates nothing. */
import type { MouseEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { parseNocChip, type NocChip } from '../lib/newsOvernightChip';
import { useNewsOvernightChip } from '../hooks/useNewsOvernightChips';
import '../styles/newsOvernightChip.css';

function ChipButton({ chip, className }: { chip: NocChip; className: string }) {
  const navigate = useNavigate();
  const onClick = (e: MouseEvent<HTMLButtonElement>) => {
    e.preventDefault();
    e.stopPropagation();
    if (chip.href) navigate(chip.href);
  };
  return (
    <button type="button"
            className={`${className} ${className}-muted noc-chip noc-chip--${chip.side}`}
            title={chip.title}
            data-testid="noc-chip"
            data-side={chip.side}
            onClick={onClick}>
      {chip.text}
    </button>
  );
}

export function NewsOvernightChip({ block, className = 'cm-badge' }: { block: unknown; className?: string }) {
  const chip = parseNocChip(block);
  if (!chip) return null;
  return <ChipButton chip={chip} className={className} />;
}

export function NewsOvernightSymbolChip({ symbol, className = 'sepa-tag' }: { symbol: string; className?: string }) {
  const chip = useNewsOvernightChip(symbol);
  if (!chip) return null;
  return <ChipButton chip={chip} className={className} />;
}
