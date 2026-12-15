/* GgSrcChip — the ONE A+ source tag (2026-12-14, spec lukaplus §3.4, WP fe-page; the GgSfChip recipe).
 *
 * The past-A+ page (backend chart_maps/gajjala/past_aplus.py, through the neutral seam chart_maps/aplus_sources.py) sets
 * two keys on every card and every list row when another A+ system is registered: `src_text` (the tag(s) of the system(s)
 * the name's A+ came from) and `src_title` (the hover: each system's A+ with its newest day). This file types no word and
 * no tag: it prints the served `src_text` verbatim with the served `src_title` on hover, and renders NOTHING when
 * `src_text` is not a served non-empty string (no empty span). It takes the row as `unknown` so no row type needs a field.
 * A LABEL only — nothing here orders, filters, gates, caps, seats or pushes. UNMEASURED. */
import '../styles/ggSrc.css';

/** The served source tag of a row, or null: `src_text` must be a non-empty string; `src_title` a non-empty string, else null. */
export function srcOf(row: unknown): { text: string; title: string | null } | null {
  if (!row || typeof row !== 'object') return null;
  const r = row as { src_text?: unknown; src_title?: unknown };
  const text = r.src_text;
  if (typeof text !== 'string' || !text.trim()) return null;
  const title = typeof r.src_title === 'string' && r.src_title.trim() ? r.src_title : null;
  return { text, title };
}

/** The served chip — the served text, hover = the served title; nothing without a served `src_text`. */
export function GgSrcChip({ row, testid }: { row: unknown; testid: string }): JSX.Element | null {
  const src = srcOf(row);
  if (!src) return null;
  return (
    <span className="cm-badge cm-badge-muted gg-src" data-testid={testid} title={src.title ?? undefined}>{src.text}</span>
  );
}
