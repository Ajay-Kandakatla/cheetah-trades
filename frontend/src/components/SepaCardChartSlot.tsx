/* SepaCardChartSlot — the reserved chart box on a /sepa card (2026-12-18, Ajay: "Can you just put the charts on this
 * please from 1 year like duam momentum tab"). Spec: docs/sepa/sepa_card_charts_2026_12_18.md §3.2.
 *
 * Small and in the card's chunk: it owns the in-view read and the fetch state; the chart itself (PatternChart) is the
 * lazy SepaCardChart chunk, loaded only for an `ok` tile in view.
 *
 * The root's height is width × 190 / 620 from the CSS alone in every state — the fill, the message and the note are
 * absolutely positioned layers — so a card never changes height as its chart loads, fails or leaves view, and the list
 * never shifts under the saved scroll position. No click handler here: a click on
 * the chart bubbles to the card, which opens the name.
 * ATR9 / ADR9 (2026-12-30, spec atr9-adr9): one line UNDER the box, only when the tile was served a block; no ratio, because
 * this chart's last bar can hold extended-hours prints. While there is no line, sepaCardChart.css keeps its height free
 * under the box, so its coming and going moves nothing either. */
import { Suspense, useRef } from 'react';
import type { SepaCandidate } from '../hooks/useSepa';
import { useCardChart } from '../hooks/useCardChart';
import { CARD_CHART_PRELOAD_MARGIN, useInView } from '../hooks/useInView';
import { ERROR_NOTE, emptyNote } from '../lib/sepaCardChart';
import { lazyWithReload } from '../lib/lazyWithReload';
import { DailyRangeLine } from './DailyRange';
import '../styles/sepaCardChart.css';

const SepaCardChart = lazyWithReload(() => import('./SepaCardChart'));

export function SepaCardChartSlot({ row }: { row: SepaCandidate }) {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, CARD_CHART_PRELOAD_MARGIN);
  const { state, tile, fullBars } = useCardChart(row.symbol, inView);
  const sym = (row.symbol || '').trim().toUpperCase();

  let child: JSX.Element | null = null;
  if (inView && state === 'ok' && tile) {
    child = (
      <div className="sepa-card-chart__fill">
        <Suspense fallback={null}>
          <SepaCardChart row={row} tile={tile} fullBars={fullBars} />
        </Suspense>
      </div>
    );
  } else if (inView && state === 'empty') {
    child = <p className="sepa-card-chart__msg">{emptyNote(sym)}</p>;
  } else if (inView && state === 'error') {
    child = <p className="sepa-card-chart__msg">{ERROR_NOTE}</p>;
  }

  return (
    <>
      <div
        ref={ref}
        className="sepa-card-chart"
        data-testid={`sepa-card-chart-${sym}`}
        data-state={state}
        aria-busy={state === 'loading'}
      >
        {child}
      </div>
      {state === 'ok' && tile ? <DailyRangeLine block={tile.daily_range ?? null} day={null} carries={false} symbol={sym} /> : null}
    </>
  );
}

export default SepaCardChartSlot;
