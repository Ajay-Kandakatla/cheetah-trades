/* 🌙 GgwNightChip — the served overnight chip of one 👀 Watch row (2026-12-06, SPEC overnight §3.4, WP fe-watch-night).
 *
 * Ajay 2026-12-06: "Over night trading is enabled in US from tonight.. So Massive must be providing current date too for
 * us.." · "I am talking about Gajjala's watch list".
 *
 * The served `row.night` block (backend chart_maps/gajjala_watch/night.row_block): its text verbatim (e.g. `🌙 1.86
 * +63.2%`, or `🌙 1.67 🔀` when the price scale changed and no % is served), hover = the served title. No block → nothing.
 * No arithmetic here: the price and the % are the server's. Display only — rings nothing, seats nothing. UNMEASURED. */
import type { GgwRow } from '../lib/gajjalaWatch';

export function GgwNightChip({ row }: { row: GgwRow }) {
  const n = row.night;
  if (!n) return null;
  return (
    <span className="ggw-chip ggw-night" data-testid={`ggw-night-${row.symbol}`} data-state={n.state}
          title={n.title || undefined}>{n.text}</span>
  );
}
