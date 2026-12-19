/* StageTurnTag — the 🆕 "S1→S2 · Dec 15" tag on a SEPA card / V2 Stage cell
 * (Ajay 2026-12-18: "I wanna see recent turned ones").
 *
 * The full detail (both dates, how far back, what it read before) opens on
 * TAP as a full-width row under the tag, so it reads on the phone; the
 * `title` only repeats that same text for a desktop hover. The tag sits
 * inside a clickable card, so every tap stops propagation (the stage-badge
 * pattern in SepaCandidateCard). Renders nothing unless the row is Stage 2
 * now and carries a well-formed turn. No fetch, one tone for every source
 * stage. */
import { useState, type KeyboardEvent, type MouseEvent } from 'react';
import { stageTurnDetail, stageTurnLabel, validTurn } from '../lib/stageTurn';

export function StageTurnTag({ stage, turn }: { stage: number | null | undefined; turn: unknown }) {
  const [open, setOpen] = useState(false);
  const t = stage === 2 ? validTurn(turn) : null;
  if (!t) return null;
  const detail = stageTurnDetail(t);

  const onClick = (e: MouseEvent) => {
    e.stopPropagation();
    setOpen((o) => !o);
  };
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      e.stopPropagation();
      setOpen((o) => !o);
    }
  };

  return (
    <>
      <span
        role="button"
        tabIndex={0}
        className="sepa-tag"
        data-testid="stage-turn-tag"
        aria-expanded={open}
        title={detail}
        onClick={onClick}
        onKeyDown={onKeyDown}
        style={{ textTransform: 'none', background: 'var(--positive-bg)', color: 'var(--positive)', cursor: 'pointer' }}
      >
        🆕 {stageTurnLabel(t)}
      </span>
      {open && (
        <span
          data-testid="stage-turn-detail"
          onClick={(e) => e.stopPropagation()}
          style={{
            display: 'block', flexBasis: '100%', width: '100%', fontWeight: 400, fontSize: '0.72rem',
            lineHeight: 1.45, textTransform: 'none', color: 'var(--ink-muted)',
          }}
        >
          {detail}
        </span>
      )}
    </>
  );
}

export default StageTurnTag;
