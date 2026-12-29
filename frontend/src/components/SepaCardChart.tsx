/* SepaCardChart — the lazy chunk that draws a /sepa card's 1-year chart (2026-12-18). The ONLY importer of PatternChart
 * on this path, so Kell / Top Confluence / Cross Junctions (which mount the card without `chart`) never pay for it.
 *
 * Same engine and the same numbers as a 🏎️ Dual Momentum tile: PatternChart chartOnly at the default viewBox
 * (CARD_CHART_VIEW_W × CARD_CHART_H, pinned to PatternChart's by test). The tile is memoised on [tile, row] so a card
 * re-render (the live-price poll) hands PatternChart's `memo` the same object and 252 candles are not redrawn.
 * EMA 9 / 21 / 50 (2026-12-28) follow the one switch beside the page's 📈 Charts button. No fetch, no state of its own. */
import { useMemo } from 'react';
import type { SepaCandidate } from '../hooks/useSepa';
import { useEmaOverlay } from '../hooks/useEmaOverlay';
import type { CmTile } from '../lib/chartMaps';
import { emaShortNote } from '../lib/emaOverlay';
import { PatternChart } from './PatternChart';
import {
  CARD_CHART_H, CARD_CHART_VIEW_W, cardChartTile, shortHistoryNote, type ServedCardTile,
} from '../lib/sepaCardChart';

export default function SepaCardChart(
  { row, tile, fullBars }: { row: SepaCandidate; tile: ServedCardTile; fullBars: number | null },
) {
  const { on } = useEmaOverlay('sepa_card');
  const drawn = useMemo(() => cardChartTile(tile, row, on), [tile, row, on]);
  const note = [
    fullBars != null ? shortHistoryNote(tile.bars.length, fullBars) : null,
    useMemo(() => emaShortNote(tile as CmTile, on, 'Daily'), [tile, on]),
  ].filter(Boolean).join(' ');
  return (
    <>
      <PatternChart tile={drawn} chartOnly viewW={CARD_CHART_VIEW_W} height={CARD_CHART_H} />
      {note ? <span className="sepa-card-chart__note">{note}</span> : null}
    </>
  );
}
