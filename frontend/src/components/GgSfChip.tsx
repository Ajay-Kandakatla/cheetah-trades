/* 🎓 GgSfChip — the ONE Stock Fessor tag (2026-12-13, stockfessor spec rev 5 §3.7 / §3.8, WP-7 sf-fe-chip).
 *
 * Ajay 2026-12-13: "tag the card with Stockfessor or something in A+" · Q9 "Everywhere" (🅰️ cards + rows, A+ cards on 🚩
 * subs, 👀 Watch A+ seats, 📋 all-strategies rows, 🏁 track-record rows).
 *
 * The server's ONE tag engine (backend chart_maps/stockfessor/tagging.py) sets two keys on a qualifying A+ row:
 * `sf_text` (the chip words) and `sf_title` (the hover = the 🎓 state label). This file types no word: it prints the served
 * `sf_text` verbatim with the served `sf_title` on hover, and renders NOTHING when `sf_text` is not a served non-empty
 * string (no empty span). It takes the row as `unknown` so no GG row type needs a field. A LABEL only — nothing here
 * orders, filters, gates, caps, seats or pushes. Shadow; UNMEASURED. */
import '../styles/ggSf.css';

/** The served tag of a row, or null: `sf_text` must be a non-empty string; `sf_title` a non-empty string, else null. */
export function sfOf(row: unknown): { text: string; title: string | null } | null {
  if (!row || typeof row !== 'object') return null;
  const r = row as { sf_text?: unknown; sf_title?: unknown };
  const text = r.sf_text;
  if (typeof text !== 'string' || !text.trim()) return null;
  const title = typeof r.sf_title === 'string' && r.sf_title.trim() ? r.sf_title : null;
  return { text, title };
}

/** 🎓 the served chip — the served text, hover = the served title; nothing without a served `sf_text`. */
export function GgSfChip({ row, testid }: { row: unknown; testid: string }): JSX.Element | null {
  const sf = sfOf(row);
  if (!sf) return null;
  return (
    <span className="cm-badge cm-badge-muted gg-sf" data-testid={testid} title={sf.title ?? undefined}>{sf.text}</span>
  );
}
