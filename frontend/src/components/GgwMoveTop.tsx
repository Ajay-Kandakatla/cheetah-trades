/* ⬆ the Move-to-top button of one 👀 Watch tile (2026-11-29, spec ggwup §3.2, WP fe).
 * Ajay 2026-11-29: "Also in the watch list I want to have a custom sort like a Move Up button to move something to top".
 * Rides the tile's existing `actions` slot (the board mounts it; GajjalaWatchTile.tsx is untouched, ⤢ never gets it).
 * HIS rows only, and never on the first of his SHOWN rows — there it is absent, never greyed (the 11-18 "looks broken"
 * lesson). Icon only; the title / aria-label are control words. A tap hands the name to the board (lib/ggwMoveTop).
 * 2026-11-29 later (his pick "Make it mine, on top"): every row the 🤖 added has ⬆ too; its hover title says the tap adds
 * it to his names (GGW_MOVE_TOP_ADD_TITLE) and the board sends it through the ➕ add path. Visibility is unchanged. */
import { GGW_MOVE_TOP, ggwCanMoveTop, ggwMoveTopLabel, ggwMoveTopTitle } from '../lib/ggwMoveTop';
import type { GgwRow } from '../lib/gajjalaWatch';
import '../styles/ggwMoveTop.css';

export function GgwMoveTopButton({ row, shown, onMove }: {
  row: GgwRow; shown: ReadonlyArray<GgwRow>; onMove: (sym: string) => void;
}) {
  if (!ggwCanMoveTop(row, shown)) return null;             // hidden on the first SHOWN of his rows (every 🤖 row has it)
  return (
    <button type="button" className="ggw-btn ggw-movetop" data-testid={`ggw-movetop-${row.symbol}`}
            title={ggwMoveTopTitle(row)} aria-label={ggwMoveTopLabel(row.symbol)} onClick={() => onMove(row.symbol)}>
      {GGW_MOVE_TOP.glyph}
    </button>
  );
}
