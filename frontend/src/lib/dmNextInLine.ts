/* ⏭️ Next in line (2026-12-19, spec dmnext §3.6) — the served `dual_momentum_board.next_in_line` block.
 *
 * Ajay 2026-12-19, "for 2 Yes": the names ranked just below the 🏎️ Dual Momentum top 80, as a FACT list, never a signal.
 * The backend (chart_maps/dm_next.block) builds every sentence and every text cell; this module only checks the shape.
 * It sorts nothing, formats no number and composes no sentence: served order and served text, verbatim.
 *
 * parseDmNext → null unless the block is an object of the served kind with a headline, at least one served line and
 * at least one valid row. Invalid rows are dropped; the rest keep their served order. Null = the section is ABSENT
 * (never an empty-looking fold).
 */

export const DM_NEXT_KIND = 'dm_next_in_line';

export type CmDmNextRow = {
  symbol: string;
  name: string | null;
  href: string | null;
  rank_text: string;
  return_12m_text: string;
  sessions_text: string;
  /** 2026-12-22: a rank 1..80 row (the tab's own list), served above the band. */
  on_list?: boolean;
};

export type CmDmNextColumn = { key: string; label: string };

export type CmDmNextInLine = {
  kind: typeof DM_NEXT_KIND;
  headline: string;
  lines: string[];
  limits: string | null;
  sessions_note: string | null;
  columns: CmDmNextColumn[];
  rows: CmDmNextRow[];
  /** Ajay 2026-12-22 "Can you show me all from rank 1 here please?" — ranks 1..80, served; [] when absent. */
  top_rows: CmDmNextRow[];
  top_divider: string | null;
  band_divider: string | null;
};

const isObj = (x: unknown): x is Record<string, unknown> =>
  typeof x === 'object' && x !== null && !Array.isArray(x);

const text = (x: unknown): string | null => (typeof x === 'string' && x.trim() !== '' ? x : null);

function row(x: unknown): CmDmNextRow | null {
  if (!isObj(x)) return null;
  const symbol = text(x.symbol);
  const rank_text = text(x.rank_text);
  const return_12m_text = text(x.return_12m_text);
  const sessions_text = text(x.sessions_text);
  if (!symbol || !rank_text || !return_12m_text || !sessions_text) return null;
  const out: CmDmNextRow = { symbol, name: text(x.name), href: text(x.href), rank_text, return_12m_text, sessions_text };
  if (x.on_list === true) out.on_list = true;
  return out;
}

function column(x: unknown): CmDmNextColumn | null {
  if (!isObj(x)) return null;
  const key = text(x.key);
  const label = text(x.label);
  return key && label ? { key, label } : null;
}

export function parseDmNext(block: unknown): CmDmNextInLine | null {
  if (!isObj(block) || block.kind !== DM_NEXT_KIND) return null;
  const headline = text(block.headline);
  if (!headline) return null;
  const lines = Array.isArray(block.lines)
    ? block.lines.map(text).filter((l): l is string => l !== null)
    : [];
  if (!lines.length) return null;
  const rows = Array.isArray(block.rows)
    ? block.rows.map(row).filter((r): r is CmDmNextRow => r !== null)
    : [];
  if (!rows.length) return null;
  const columns = Array.isArray(block.columns)
    ? block.columns.map(column).filter((c): c is CmDmNextColumn => c !== null)
    : [];
  const top_rows = Array.isArray(block.top_rows)
    ? block.top_rows.map(row).filter((r): r is CmDmNextRow => r !== null)
    : [];
  return {
    kind: DM_NEXT_KIND,
    headline,
    lines,
    limits: text(block.limits),
    sessions_note: text(block.sessions_note),
    columns,
    rows,
    top_rows,
    top_divider: top_rows.length ? text(block.top_divider) : null,
    band_divider: top_rows.length ? text(block.band_divider) : null,
  };
}
