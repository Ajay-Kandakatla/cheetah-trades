/* 🎯 GgwGgEntry — GG's own entry on the 👀 Watch card: the chip, its one-row mount and the ⋯ fold rows (2026-12-02,
 * spec ggentry rev 2 §3.6, WP fe-face).
 *
 * Ajay 2026-12-02 (a screenshot of the STEM Watch card): "Like stem for example looks really good  to enter but pull
 * back is what GG rules say.. Show me GG based entry atleast  So I stay away".
 *
 * Every visible string is SERVED (row.gg_entry — backend chart_maps/gajjala_watch/gg_entry): the chip prints `text`
 * verbatim, its hover is the served `title` (the full sentence a fitted grid cuts to one line), the fold prints `rows[]`
 * then `note`. This file types no word about a stock and does no maths on a price. The chip lives ONLY inside a
 * `.ggw-prov` row (the last child of GgwProvLine on a compact tile; its own GgwGgEntryLine row after the head on a plain
 * tile), never in the wrapping `.ggw-tile-head`: in the fitted grid it is ONE line by the existing `.ggw-prov` rule
 * (his 2026-11-16 rule). No served block → nothing rendered. Display only; UNMEASURED. */
import type { GgwRow } from '../lib/gajjalaWatch';
import type { GgwGgEntry } from '../lib/ggwGgEntry';
import '../styles/ggwGgEntry.css';

/** The row's served block when it carries a non-empty served `text`; else null (GgwProvLine's guard reads it too). */
export function ggwGgEntryOf(row: GgwRow): GgwGgEntry | null {
  const e = row?.gg_entry;
  return e && typeof e.text === 'string' && e.text.trim() ? e : null;
}

/** The chip: the served face word verbatim; hover = the served title (else the same text). No block → nothing. */
export function GgwGgEntryChip({ row }: { row: GgwRow }) {
  const e = ggwGgEntryOf(row);
  if (!e) return null;
  return (
    <span className="ggw-chip ggw-ggentry" data-testid={`ggw-ggentry-${row.symbol}`} data-tone={e.tone || undefined}
          data-state={e.state || undefined} title={e.title ?? e.text}>
      {e.text}
    </span>
  );
}

/** The plain (non-compact) tile's own `.ggw-prov` row holding the chip, right after the head. No block → no row. */
export function GgwGgEntryLine({ row }: { row: GgwRow }) {
  if (!ggwGgEntryOf(row)) return null;
  return (
    <div className="ggw-prov" data-testid={`ggw-ggentry-line-${row.symbol}`}>
      <GgwGgEntryChip row={row} />
    </div>
  );
}

/** ⋯ The fold: one served line per `rows[]`, then the served note. No block → nothing. */
export function GgwGgEntryRows({ row }: { row: GgwRow }) {
  const e = ggwGgEntryOf(row);
  if (!e) return null;
  return (
    <>
      {e.rows.map((t, i) => <p key={`g${i}`} className="ggw-line" data-testid="ggw-ggentry-row">{t}</p>)}
      {e.note ? <p className="ggw-line ggw-ggentry-note" data-testid="ggw-ggentry-note">{e.note}</p> : null}
    </>
  );
}
