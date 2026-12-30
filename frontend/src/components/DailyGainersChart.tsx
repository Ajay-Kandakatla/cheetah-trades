/* Daily Gainers: the opened row (2026-12-29). Four stored frames from one read, the Watch's own drawing (GajjalaWatchTile Frame)
 * for the minute ones and PatternChart for the daily one, EMA 9 / 21 / 50, VWAP, the volume profile, and the order blocks as
 * numbers. A frame switch asks for nothing. The daily bars are the very ones the blocks and the daily profile were read from.
 * Nothing is computed here: a block's status, its date and every reason are served. */
import { Component, useMemo, useState, type ReactNode } from 'react';
import { PatternChart } from './PatternChart';
import { Frame, usePhone } from './GajjalaWatchTile';
import { SST_CHART_VIEW } from './SstRuleChart';
import { CwFoldBox } from './CommonWatchSource';
import { EmaChips } from './EmaPairLine';
import { useDailyGainersChart } from '../hooks/useDailyGainers';
import { useEmaOverlay } from '../hooks/useEmaOverlay';
import { withEmaOverlay } from '../lib/emaOverlay';
import { shortVol, toneColor } from '../lib/chartMaps';
import {
  DG_WORDS, dgDay, dgFirstFrame, dgMark, dgPx, dgRange, dgSpans, type DgBlock, type DgChart, type DgFrame, type DgProfile,
} from '../lib/dailyGainers';

/** A drawing fault stays in this row; the page around it is his Watch List. */
class Guard extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError(): { failed: boolean } { return { failed: true }; }
  render(): ReactNode { return this.state.failed ? <p className="cw-warn" role="alert">{DG_WORDS.chartFailed}</p> : this.props.children; }
}

function Drawn({ f, chart, symbol }: { f: DgFrame; chart: DgChart; symbol: string }) {
  const phone = usePhone();
  const daily = f.tf === '1D';
  const ema = useEmaOverlay(daily ? 'cw_daily' : 'cw');
  const vprofile = daily ? chart.daily : chart.session;
  const tile = useMemo(() => ({ ...withEmaOverlay(f.frame.tile, ema.on), vprofile }), [f, ema.on, vprofile]);
  const overlay = useMemo(() => ({ spans: dgSpans(f.frame.tile.bars, chart.blocks) }), [f, chart]);
  const vwap = !daily && tile.curves?.some((c) => c.tone === 'vwap') ? chart.vwap_text : null;
  if (!tile.bars.length) return <p className={f.state === 'unreadable' ? 'cw-warn' : 'cw-muted'} data-testid="dg-no-bars">{f.empty_text ?? DG_WORDS.chartFailed}</p>;
  const view = phone ? SST_CHART_VIEW.phone : SST_CHART_VIEW.desktop;
  return (
    <>
      {daily
        ? <PatternChart tile={tile} chartOnly viewW={view.w} height={view.h} volAvg={false} overlay={overlay} />
        : <div className="ggw-dark ggw-charts"><Frame f={{ ...f.frame, tile }} phone={phone} fit={false} volAvg={false} /></div>}
      <EmaChips tile={f.frame.tile} frame={f.label} symbol={symbol} ema={ema} />
      {vwap ? <p className="cw-meta dg-vwap"><i aria-hidden style={{ background: toneColor('vwap') }} />{vwap}</p> : null}
      {f.source_text ? <p className="cw-meta">{f.source_text}</p> : null}
    </>
  );
}

function Profile({ p, none }: { p: DgProfile | null; none: string | null }) {
  if (!p) return none ? <p className="cw-muted" data-testid="dg-profile">{none}</p> : null;
  const px = (v: number) => v.toFixed(p.px_dp);
  return (
    <div data-testid="dg-profile">
      <p className="dg-num">
        POC {px(p.poc)} · VAL {px(p.val)} · VAH {px(p.vah)} · <span className="dg-up">Buy {shortVol(p.buy)}</span> · <span className="dg-down">Sell {shortVol(p.sell)}</span> ({DG_WORDS.estimated})
      </p>
      {p.label ? <p className="cw-meta">{p.label}</p> : null}
      {p.method_text ? <CwFoldBox title={DG_WORDS.estimate} testid="dg-method">{() => <p className="cw-muted">{p.method_text}</p>}</CwFoldBox> : null}
    </div>
  );
}

function Table({ blocks, asOf, heading }: { blocks: DgBlock[]; asOf: string | null; heading: string | null }) {
  return (
    <table className="dg-blocks" aria-label={heading ?? undefined}>
      <thead><tr>{['Range', 'Formed', asOf ? `Age at ${dgDay(asOf)}` : 'Age', 'Status', 'Broken below'].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
      <tbody>
        {blocks.map((b) => (
          <tr key={`${b.formed}-${b.lo}`}>
            <td className="dg-num">{dgRange(b)}</td>
            <td className="dg-num">{dgDay(b.formed)}</td>
            <td>{b.age == null ? '' : `${b.age} session${b.age === 1 ? '' : 's'}`}</td>
            <td className="dg-zone" data-status={b.status} title={b.status_text}>
              {dgMark(b.status) ? <span className="dg-mark" aria-hidden>{dgMark(b.status)} </span> : null}{b.status_text}
            </td>
            <td className="dg-num">{b.invalidation == null ? '' : dgPx(b.invalidation)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Served newest first: the ones not broken in the open, the broken ones in a closed fold. */
function Blocks({ c }: { c: DgChart }) {
  const broken = c.blocks.filter((b) => b.status === 'broken'), rest = c.blocks.filter((b) => b.status !== 'broken');
  return (
    <div data-testid="dg-blocks">
      {c.blocks.length && c.heading ? <p className="dg-heading">{c.heading}</p> : null}
      {c.note ? <p className="cw-muted">{c.note}</p> : null}
      {rest.length ? <Table blocks={rest} asOf={c.as_of} heading={c.heading} /> : null}
      {broken.length ? (
        <CwFoldBox title={DG_WORDS.broken} count={broken.length} testid="dg-broken">{() => <Table blocks={broken} asOf={c.as_of} heading={c.heading} />}</CwFoldBox>
      ) : null}
    </div>
  );
}

function Panel({ c, symbol }: { c: DgChart; symbol: string }) {
  const [pick, setPick] = useState<string | null>(null);
  const f = c.frames.find((x) => x.tf === pick) ?? dgFirstFrame(c.frames);
  if (!f) return null;
  const daily = f.tf === '1D';
  return (
    <>
      <div className="cw-frames" role="group" aria-label="Chart frame">
        {c.frames.map((x) => (
          <button key={x.tf} type="button" className="cw-btn" aria-pressed={x === f} onClick={() => setPick(x.tf)}>{x.label}</button>
        ))}
      </div>
      {c.as_of_text ? <p className="cw-meta">{c.as_of_text}</p> : null}
      <Drawn key={f.tf} f={f} chart={c} symbol={symbol} />
      <Profile key={daily ? 'daily' : 'session'} p={daily ? c.daily : c.session} none={daily ? c.daily_text : c.session_text} />
      <Blocks c={c} />
    </>
  );
}

export function DailyGainersChart({ symbol }: { symbol: string }) {
  const { data, loading, failed, reload } = useDailyGainersChart(symbol);
  return (
    <div className="dg-panel" data-testid={`dg-panel-${symbol}`}>
      {data?.chart ? <Guard><Panel c={data.chart} symbol={symbol} /></Guard> : null}
      {data?.text ? <p className="cw-warn">{data.text}</p> : null}
      {!data && loading ? <p className="cw-muted" role="status">{DG_WORDS.loading}</p> : null}
      {failed && !loading ? (
        <p className="cw-warn" role="alert">{DG_WORDS.chartFailed} <button type="button" className="cw-btn" onClick={reload}>{DG_WORDS.again}</button></p>
      ) : null}
    </div>
  );
}
