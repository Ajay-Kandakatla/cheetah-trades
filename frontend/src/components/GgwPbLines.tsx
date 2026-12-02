/* 📍 GgwPbLines — the 👀 Watch card's pullback-lines words (2026-12-02, spec pblines rev 5 §3.4, WP fe-ui).
 * Ajay 2026-12-02: "...add good potential entry lines on these watch lists.. Like after pull backs like now line vs Better
 * entries based on the AMD or ICT type of logic please".
 *
 * 🔴 Outside Gajjala's playbook. Display only. UNMEASURED as resting lines. The lines themselves ride in each frame's
 * served tile (`src` "pb", tone `alt_entry`, always `ctx`); this file prints only the SERVED words of the row's
 * `pb_lines` block, never a price and never a word of its own:
 *   - GgwPbRows        — the served title, one line per served row, then the served note (when given);
 *   - GgwPbDrawerRows  — the rows inside the compact ⋯ drawer (right before the 📐 levels line), no note;
 *   - GgwPbFold        — a CLOSED <details> on a non-compact tile (after the 📐 levels line): the summary is the one
 *                        control glyph 📍, the body is GgwPbRows with the board's served note.
 * Both read GgwPbCtx: no provider → shown as served; the board's 📍 tick off → nothing. The landing face carries no
 * 📍 word (only the dash + its served gutter label on the chart). GG's chip row (.ggw-prov) is not touched. */
import { useContext } from 'react';
import type { GgwRow } from '../lib/gajjalaWatch';
import type { GgwPbLines } from '../lib/ggwPbLines';
import { GgwPbCtx } from '../hooks/useGgwPbLines';
import '../styles/ggwPbLines.css';

/** The served title, the served rows verbatim, then the served note (when given). */
export function GgwPbRows({ e, note }: { e: GgwPbLines; note: string | null }) {
  return (
    <div className="ggw-drawer-row ggw-pb" data-testid="ggw-pb">
      {e.title ? <p className="ggw-line ggw-pb-title" data-testid="ggw-pb-title">{e.title}</p> : null}
      {e.rows.map((r, i) => (
        <p key={`${r.kind}-${i}`} className="ggw-line" data-testid="ggw-pb-row" data-kind={r.kind}>{r.text}</p>
      ))}
      {note ? <p className="ggw-line ggw-pb-note" data-testid="ggw-pb-note">{note}</p> : null}
    </div>
  );
}

/** ⋯ The compact drawer's 📍 rows (no note — the ⓘ carries the board rule). Nothing without a block or with 📍 off. */
export function GgwPbDrawerRows({ row }: { row: GgwRow }) {
  const ctx = useContext(GgwPbCtx);
  const e = row.pb_lines;
  if (!e || !(ctx?.on ?? true)) return null;
  return <GgwPbRows e={e} note={null} />;
}

/** The non-compact tile's CLOSED 📍 fold. Nothing without a block or with 📍 off. */
export function GgwPbFold({ row }: { row: GgwRow }) {
  const ctx = useContext(GgwPbCtx);
  const e = row.pb_lines;
  if (!e || !(ctx?.on ?? true)) return null;
  return (
    <details className="ggw-pb-fold" data-testid={`ggw-pb-fold-${row.symbol}`}>
      <summary title={e.title ?? undefined}>{'📍'}</summary>
      <GgwPbRows e={e} note={ctx?.note ?? null} />
    </details>
  );
}
