/* IpCard — one Intraday Patterns hit on the shared 👀 Watch tile (2026-12-31). The tile is GajjalaWatchTile's own `Tile`,
 * fed by lib/intradayPatterns.ipRow; this file adds the screener's words around it. Every number is the scan's stored one;
 * a number the scan does not carry prints "n/a" or a dash. Pattern geometry only: no gate, alert or trade reads it. */
import { useMemo } from 'react';
import {
  IP_TFS, ipAge, ipBarVolRatio, ipFreshness, ipInt, ipPct, ipPx, ipRatio, ipRow, ipShort, ipTone, type IpRow,
} from '../lib/intradayPatterns';
import type { IpChartEntry } from '../hooks/useIpCharts';
import { Tile } from './GajjalaWatchTile';

const NOT_SERVED = 'not in the scan data';

/** The frame the scan read the pattern on; the backend's own default (5-minute) when it names none. */
export const ipFrameOf = (row: IpRow): string => (IP_TFS as ReadonlyArray<string>).includes(row.frame) ? row.frame : '5m';

/** Status (always in words), price, and the day gain the scan does not carry. */
export function IpHeadChips({ row }: { row: IpRow }) {
  return (
    <span className="ip-chips">
      <span className="ggw-chip ip-status" data-testid={`ip-status-${row.symbol}`} data-tone={ipTone(row.status)}>{row.status || 'unknown'}</span>
      <b className="ip-price" data-testid={`ip-price-${row.symbol}`}>{ipPx(row.price)}</b>
      <span className="ggw-chip" title={NOT_SERVED} data-testid={`ip-day-${row.symbol}`}>Day n/a</span>
    </span>
  );
}

function Fact({ k, v, title, testid }: { k: string; v: string; title?: string; testid?: string }) {
  return <span className="ip-fact" title={title} data-testid={testid}><span className="ip-k">{k}</span> <b>{v}</b></span>;
}

export function IpFacts({ row, entry, asOf, nowMs, lastGood }: {
  row: IpRow; entry: IpChartEntry; asOf?: string | null; nowMs: number;
  /** The newest request failed: these are the last good rows, so the card reads stale whatever its bar's age. */
  lastGood: boolean;
}) {
  const f = ipFreshness(row.bar_as_of, asOf, nowMs);
  const s = row.symbol;
  return (
    <div className="ip-facts" data-testid={`ip-facts-${s}`}>
      <Fact k="Trigger" v={ipPx(row.trigger)} testid={`ip-trigger-${s}`} />
      <Fact k="Invalidation" v={ipPx(row.stop)} testid={`ip-stop-${s}`} />
      <Fact k="Risk" v={ipPct(row.risk_pct)} testid={`ip-risk-${s}`} />
      <Fact k="Volume" v={ipShort(row.volume)} title={`Session volume so far at the scan: ${ipInt(row.volume)}`} testid={`ip-vol-${s}`} />
      <Fact k="Bar vol ×avg" v={ipRatio(ipBarVolRatio(entry.charts?.[ipFrameOf(row)]))} testid={`ip-barvol-${s}`}
            title="The last closed bar's volume over the stored average volume of its frame. Not relative volume." />
      <Fact k="RVOL" v="n/a" title={NOT_SERVED} testid={`ip-rvol-${s}`} />
      {row.cycles != null ? <span className="ggw-chip">{`${row.cycles} contractions`}</span> : null}
      {row.entry_bar_t ? <span className="ggw-chip">{`Broke ${row.entry_bar_t} ET`}</span> : null}
      {row.coverage === 'no_prior' ? <span className="ggw-chip ggw-warn">Prior history missing</span> : null}
      <span className="ip-fact" data-testid={`ip-bar-${s}`}>
        <span className="ip-k">Closed bar</span>{` ${f.barText}`}{f.ageMin == null ? '' : ` · ${ipAge(f.ageMin)} old`}
      </span>
      {f.stale || lastGood ? <span className="ggw-chip ggw-warn" data-testid={`ip-stale-${s}`}>stale</span> : null}
    </div>
  );
}

/** The closed "Why" fold: the reason and each criterion as the scan judged it. */
export function IpWhy({ row }: { row: IpRow }) {
  return (
    <details className="ip-why" data-testid={`ip-why-${row.symbol}`}>
      <summary>Why</summary>
      {row.reason ? <p className="ggw-line">{row.reason}</p> : null}
      <ul>
        {(row.criteria ?? []).map((c) => (
          <li key={c.key} data-ok={c.ok == null ? 'open' : String(c.ok)}>
            {`${c.ok === true ? '✓' : c.ok === false ? '✗' : '…'} ${c.label}`}
            {c.value ? <span className="ip-k">{`: ${c.value}${c.need ? ` (${c.need})` : ''}`}</span> : null}
          </li>
        ))}
      </ul>
    </details>
  );
}

export function IpRetry({ symbol, entry, onRetry }: { symbol: string; entry: IpChartEntry; onRetry: (sym: string) => void }) {
  if (entry.state !== 'error') return null;
  return (
    <button type="button" className="ggw-btn ip-retry" aria-label={`Retry chart ${symbol}`} data-testid={`ip-retry-${symbol}`}
            onClick={() => onRetry(symbol)}>Retry chart</button>
  );
}

export function IpCard({ row, entry, phone, fit, asOf, nowMs, lastGood, onStretch, onRetry }: {
  row: IpRow; entry: IpChartEntry; phone: boolean; fit: boolean; asOf?: string | null; nowMs: number; lastGood: boolean;
  onStretch: (sym: string) => void; onRetry: (sym: string) => void;
}) {
  const tf = ipFrameOf(row);
  const { charts, state } = entry;
  const tile = useMemo(() => ipRow(row, charts, tf, state), [row, charts, tf, state]);
  return (
    <div className="ip-card" role="group" aria-label={`${row.symbol} ${row.status || 'unknown'}`} data-ip-symbol={row.symbol}
         data-tone={ipTone(row.status)} data-chart={state} data-testid={`ip-card-${row.symbol}`}>
      <Tile row={tile} phone={phone} fit={fit} one removeLabel={null} focused={false} busy={false} volAvg={false}
            onStretch={onStretch}
            extra={<><IpHeadChips row={row} /><IpFacts row={row} entry={entry} asOf={asOf} nowMs={nowMs} lastGood={lastGood} /></>}
            foot={<><IpRetry symbol={row.symbol} entry={entry} onRetry={onRetry} /><IpWhy row={row} /></>} />
    </div>
  );
}
