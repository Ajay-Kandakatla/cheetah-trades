/* 🔭 AnalystTargetRowChip — the analyst chip for one row of 👀 Watch List or 📈 Antonacci (2026-12-27, analyst-targets follow-up
 * spec §3.2, F6).
 *
 * NOT MOUNTED YET: neither tab is on this branch, so no chip shows there. The mounts are a written patch:
 * docs/chart_maps/analyst_chip_watchlist_antonacci_patch_2026_12_27.md.
 *
 * It hands the row's symbol to AnalystTargetChip and adds nothing: the words, the tone and the one request per 200 names are
 * that chip's. `cell` = a line of its own under the ticker in a table cell; without it, a badge after one space.
 * No symbol → nothing at all, and nothing is asked. Display only: no gate, sort, alert or order. */
import { AnalystTargetChip } from './AnalystTargetChip';

export function AnalystTargetRowChip({ row, cell }: { row: { symbol?: string | null } | null | undefined; cell?: boolean }) {
  const symbol = row?.symbol;
  if (typeof symbol !== 'string' || !symbol.trim()) return null;
  return <AnalystTargetChip symbol={symbol} compact link lead={!cell} className={cell ? 'at-chip--cell' : 'cm-badge'} />;
}
