/* IpStretch — ⤢ on an Intraday Patterns card (2026-12-31): the shared Watch full-screen view (GgwStretch) on the scan's own
 * stored bars, with a 1m / 5m / 15m toggle. The owner's ExpandButton inside it opens the app's shared expanded chart, which
 * holds the indicators and the volume profile; while that one is open this view steps aside, so Esc closes one at a time. */
import { useCallback, useMemo, useState } from 'react';
import { IP_TFS, ipHasBars, ipRow, type IpRow } from '../lib/intradayPatterns';
import { useExpandOpen } from '../lib/expandView';
import type { IpChartEntry } from '../hooks/useIpCharts';
import { ExpandButton } from './ExpandButton';
import { GgwStretch } from './GajjalaWatchTile';
import { IpFacts, IpHeadChips, IpRetry, IpWhy, ipFrameOf } from './IpCard';

export function IpStretch({ row, entry, asOf, nowMs, lastGood, onClose, onStep, onRetry }: {
  row: IpRow; entry: IpChartEntry; asOf?: string | null; nowMs: number; lastGood: boolean;
  onClose: () => void; onStep: ((d: -1 | 1) => void) | null; onRetry: (sym: string) => void;
}) {
  const own = ipFrameOf(row);
  /* his pick belongs to one stock: ◀ ▶ opens the next one on the frame its pattern was read on */
  const [pick, setPick] = useState<{ sym: string; tf: string } | null>(null);
  const tf = pick?.sym === row.symbol ? pick.tf : own;
  const step = useCallback((d: -1 | 1) => { setPick(null); onStep?.(d); }, [onStep]);
  const { charts, state } = entry;
  const tile = useMemo(() => ipRow(row, charts, tf, state), [row, charts, tf, state]);
  const shared = useExpandOpen();
  if (shared) return null;
  /* phone={false}: the chart is measured from its box on a phone too, and intradayPatterns.css gives that box its height */
  return (
    <GgwStretch
      row={tile} phone={false} removeLabel={null} kind="card" onClose={onClose} onStep={onStep ? step : null} volAvg={false}
      framesMenu={(
        <span className="ggw-layout ip-tf" role="group" aria-label="Chart timeframe">
          {IP_TFS.map((t) => (
            <button key={t} type="button" className={`ggw-btn ggw-layout-btn${t === tf ? ' is-on' : ''}`} aria-pressed={t === tf}
                    disabled={state === 'ready' && !ipHasBars(charts, t)} data-testid={`ip-tf-${t}`}
                    onClick={() => setPick({ sym: row.symbol, tf: t })}>{t}</button>
          ))}
        </span>
      )}
      guide={<ExpandButton symbol={row.symbol} tf={tf} from="Intraday Patterns" className="ggw-btn" />}
      foot={(
        <div className="ip-foot" data-testid="ip-stretch-foot">
          <p className="ggw-line">{`Pattern evaluated on ${own}; closed bars only`}</p>
          <IpHeadChips row={row} />
          <IpFacts row={row} entry={entry} asOf={asOf} nowMs={nowMs} lastGood={lastGood} />
          <IpRetry symbol={row.symbol} entry={entry} onRetry={onRetry} />
          <IpWhy row={row} />
        </div>
      )} />
  );
}
