/* AnalystTargetChart — the daily chart on a 🔭 Analyst Targets card (2026-12-27, spec §3.7).
 *
 * Fetched only when the card is in view (useInView + useCardChart, the /sepa card's own batch). The served tile's bands,
 * lines and curves are emptied; only the served mean target and the served midpoint are drawn. A line outside the chart's
 * scale is said in words under the chart. No number is computed here. Display only. */
import { useMemo, useRef } from 'react';
import { useCardChart } from '../hooks/useCardChart';
import { CARD_CHART_PRELOAD_MARGIN, useInView } from '../hooks/useInView';
import { CARD_CHART_H, CARD_CHART_VIEW_W, ERROR_NOTE, emptyNote } from '../lib/sepaCardChart';
import { attChartLines, attChartTile, attOffChart, type AttRow } from '../lib/analystTargetsTab';
import { PatternChart } from './PatternChart';

export function AnalystTargetChart({ row }: { row: AttRow }) {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, CARD_CHART_PRELOAD_MARGIN);
  const { state, tile } = useCardChart(row.symbol, inView);
  const lines = useMemo(() => attChartLines(row), [row]);
  const drawn = useMemo(() => (tile ? attChartTile(tile, lines) : null), [tile, lines]);
  const off = useMemo(() => (tile ? attOffChart(tile.bars, lines) : []), [tile, lines]);

  return (
    <div className="att-chart-wrap">
      <div ref={ref} className="att-chart" data-testid={`att-chart-${row.symbol}`} data-state={state}
           aria-busy={state === 'loading'}>
        {inView && state === 'ok' && drawn ? (
          <PatternChart tile={drawn} chartOnly viewW={CARD_CHART_VIEW_W} height={CARD_CHART_H} />
        ) : null}
        {inView && state === 'empty' ? <p className="att-chart-msg">{emptyNote(row.symbol)}</p> : null}
        {inView && state === 'error' ? <p className="att-chart-msg">{ERROR_NOTE}</p> : null}
      </div>
      {off.map((t) => <p key={t} className="att-muted att-offchart" data-testid={`att-offchart-${row.symbol}`}>{t}</p>)}
    </div>
  );
}

export default AnalystTargetChart;
