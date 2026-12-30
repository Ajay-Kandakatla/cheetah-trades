/* 👀 Watch List: one box with two views of a name (2026-12-29, watch_mine spec rev 2 §3.4).
 *
 * Ajay 2026-12-29: "expandable Charts with Order book, and also Volume profile and 9, 21 and 50 EMA and VWAP please on a 5 min
 * time frame by default".
 *
 * `5-min` = stored minute bars with EMA 9 / 21 / 50, VWAP, zones and the volume profile; 1-min and 15-min one tap away.
 * `Strategy` = the chart the page has always drawn for that strategy, untouched. His own section and Gajjala's rows open on
 * `5-min`; every other row opens on its strategy's chart and asks nothing for the other view until he taps it. Bars exist for
 * some names only: a first read that finds none goes back to the strategy's chart in silence, a read that failed says so.
 * The order book (switched off, lib/cwRich CW_BOOK_ON) is on the box, not on a view, so it opens with no bars too. "A+" is drawn only on a Gajjala row that is
 * confirmed now. Display only: nothing here ranks, rings or trades. */
import {
  Component, createContext, useContext, useId, useMemo, useRef, useState, type ReactNode,
} from 'react';
import { Frame, usePhone } from './GajjalaWatchTile';
import { GgwLevelsLine } from './GajjalaWatchCompact';
import { EmaChips } from './EmaPairLine';
import { TF_ORDER, TF_WORDS, marksFor } from './CommonWatchChart';
import { CwBookPanel, CwBookProvider, useCwBook } from './CommonWatchBook';
import { CARD_CHART_PRELOAD_MARGIN, useInView } from '../hooks/useInView';
import { useCwRich } from '../hooks/useCwRich';
import { useEmaOverlay } from '../hooks/useEmaOverlay';
import { GgwVpCtx, useGgwVProfile } from '../hooks/useGgwVProfile';
import { CW_FOCUS_SOURCE, CW_WORDS, type CwState } from '../lib/commonWatch';
import {
  CW_RICH_VP_NOTE, CW_RICH_WORDS, cwRichFrame, cwRichSource, cwRichStart, cwRichVpDrawn, type CwRichData,
} from '../lib/cwRich';
import { CW_PLUS_ON } from '../lib/cwMine';
import { withEmaOverlay } from '../lib/emaOverlay';
import { GGC_NO_FRAMES } from '../lib/gajjalaCardView';
import { ggwHas, useGgwList } from '../lib/ggWatchList';
import { GGW_VPROFILE_WORDS } from '../lib/ggwVProfile';
import '../styles/commonWatchRich.css';

export type CwRichProps = {
  source: string; symbol: string; chartUrl?: string | null;
  /** Changes only when the row's own read changes (his section: once a minute). */
  stamp: string;
  state?: CwState; own?: ReactNode; ownLabel?: string;
};

type Heat = NonNullable<ReturnType<typeof useCwBook>>['heat'];
type View = 'rich' | 'own';

/** The page's one 📊 choice: every open box follows the same tap. */
const VpChoice = createContext<ReturnType<typeof useGgwVProfile> | null>(null);

export function CwRichProvider({ children }: { children: ReactNode }): JSX.Element {
  const vp = useGgwVProfile();
  const { on, toggle } = vp;
  const choice = useMemo(() => ({ on, toggle }), [on, toggle]);
  return <VpChoice.Provider value={choice}><CwBookProvider>{children}</CwBookProvider></VpChoice.Provider>;
}

/** A drawing fault stays in its own box; newer data draws again. */
class Boundary extends Component<{ of: unknown; children: ReactNode }, { failed: boolean; of: unknown }> {
  state = { failed: false, of: this.props.of };
  static getDerivedStateFromError(): { failed: boolean } { return { failed: true }; }
  static getDerivedStateFromProps(p: { of: unknown }, s: { of: unknown }) { return p.of === s.of ? null : { failed: false, of: p.of }; }
  render(): ReactNode {
    return this.state.failed ? <p className="cw-note cw-warn" role="alert">{CW_WORDS.chartFailed}</p> : this.props.children;
  }
}

/** The stored chart, its frames, its stamps and its numbers. `readAs` = the row's state when `data` arrived. */
function RichChart({ data, symbol, state, readAs, pick, onPick, vpOn, heat }: {
  data: CwRichData; symbol: string; state: CwState; readAs: CwState; pick: string | null; onPick: (tf: string) => void;
  vpOn: boolean; heat: Heat;
}) {
  const phone = usePhone();
  const ema = useEmaOverlay('cw');
  const frames = useMemo(() => {
    const at = (tf: string) => { const i = TF_ORDER.indexOf(tf); return i < 0 ? TF_ORDER.length : i; };
    return [...data.frames].sort((a, b) => at(a.tf) - at(b.tf));
  }, [data]);
  const got = cwRichFrame(frames, pick, TF_ORDER);
  /* a state change is a new read: until it is in, the old read's lines (they may carry the words of the state that passed) are off */
  const f = useMemo(() => got && {
    ...got, tile: { ...got.tile, markers: marksFor(got.tile.markers, state), lines: readAs === state ? got.tile.lines : [] },
  }, [got, state, readAs]);
  const shown = useMemo(() => f && { ...f, tile: withEmaOverlay(f.tile, ema.on) }, [f, ema.on]);
  const { vprofile, levels } = data;
  const chart = useMemo(() => shown && (
    <GgwVpCtx.Provider value={{ on: vpOn, by: vprofile ? { [shown.tile.symbol]: vprofile } : {} }}>
      <Frame f={shown} phone={phone} fit={false} volAvg={false} heat={heat} />
    </GgwVpCtx.Provider>
  ), [shown, phone, vpOn, vprofile, heat]);
  const row = useMemo(() => ({ ...GGC_NO_FRAMES, symbol, state: 'ok', text: null, levels }), [symbol, levels]);
  if (!f || !shown) return <p className="cw-note">{CW_WORDS.chartNone}</p>;
  const { fromSession, stale, asOf } = data;
  const stamp = f.as_of_et == null ? asOf : null;             // a frame with its own stamp prints it in its caption
  const bare = !f.tile.bars.length && !f.empty_text;
  return (
    <>
      <div className="cw-frames" role="group" aria-label="Chart frame">
        {frames.map((x) => (
          <button key={x.tf} type="button" className="cw-btn" aria-pressed={x.tf === f.tf} onClick={() => onPick(x.tf)}>
            {TF_WORDS[x.tf] ?? x.tf}
          </button>
        ))}
      </div>
      {fromSession || stamp ? (
        <p className="ggw-dark cw-rich-asof" data-testid={`cw-rich-asof-${symbol}`}>
          {fromSession ? <span className="ggw-chip ggw-from">{fromSession}</span> : null}
          {stamp ? <span className={`ggw-chip ggw-asof${stale ? ' ggw-warn' : ''}`}>{stale ? '⚠️ ' : ''}{stamp}</span> : null}
        </p>
      ) : null}
      {bare ? <p className="cw-note">{CW_WORDS.chartNone}</p> : <div className="ggw-dark ggw-charts">{chart}</div>}
      {f.tile.bars.length ? (
        <p className="cw-note cw-rich-src" data-testid={`cw-rich-src-${symbol}`}>{cwRichSource(TF_WORDS[f.tf] ?? f.tf, f.as_of_et ?? asOf)}</p>
      ) : null}
      {f.tile.bars.length && vpOn && cwRichVpDrawn(vprofile) ? (
        <p className="cw-note cw-rich-src" data-testid={`cw-rich-vp-${symbol}`}>{CW_RICH_VP_NOTE}</p>
      ) : null}
      {f.tile.bars.length ? <EmaChips tile={f.tile} frame={TF_WORDS[f.tf] ?? f.tf} symbol={symbol} ema={ema} /> : null}
      <GgwLevelsLine row={row} />
    </>
  );
}

/** The chart's last close, only when it is this session's and fresh: the book marks it as the last price. */
function lastOf(data: CwRichData | null, pick: string | null): number | null {
  if (data?.state !== 'ok' || data.stale || data.fromSession != null) return null;
  const f = cwRichFrame(data.frames, pick, TF_ORDER);
  const c = f && !f.stale ? f.tile.bars[f.tile.bars.length - 1]?.c : null;
  return typeof c === 'number' && Number.isFinite(c) ? c : null;
}

function Box({ source, symbol, chartUrl = null, stamp, state, own, ownLabel }: CwRichProps): JSX.Element {
  const ref = useRef<HTMLDivElement>(null);
  const box = useId();
  const near = useInView(ref, CARD_CHART_PRELOAD_MARGIN);
  const list = useGgwList();
  const onMine = ggwHas(list.symbols, symbol);
  const hasOwn = own != null;
  const [view, setView] = useState<View>(() => (hasOwn ? cwRichStart(source) : 'rich'));
  const [auto, setAuto] = useState(true);
  const [pick, setPick] = useState<string | null>(null);
  const want = view === 'rich' && near;
  /* only a Gajjala row's own state is on its chart; no other host row's state ever is */
  const his = source === CW_FOCUS_SOURCE;
  const as: CwState = his ? state ?? 'observed' : 'observed';
  const { data, loading, failed, reload } = useCwRich({ source, symbol, chartUrl, stamp: his ? `${stamp}|${as}` : stamp, onMine }, want);
  const readAs = useMemo(() => ({ data, as }), [data]).as;    // the state of the row when this data came in
  /* the first answer, and only that one, may send a box he has not touched back to its strategy's chart */
  if (auto && hasOwn && view === 'rich' && data) {
    setAuto(false);
    if (data.state !== 'ok') setView('own');
  }
  const mine = useGgwVProfile();
  const vp = useContext(VpChoice) ?? mine;
  const last = view === 'rich' && !failed ? lastOf(data, pick) : null;
  const book = useCwBook(box, symbol, last);

  const toRich = (again: boolean) => {
    setAuto(false);
    setView('rich');
    if (again) reload();
  };
  const toOwn = () => { setAuto(false); setView('own'); };
  const hint = CW_PLUS_ON && list.phase === 'ok' && !onMine;   // the hint names this page's ➕: no ➕, no hint

  return (
    <div className="cw-rich" ref={ref} data-testid={`cw-rich-${source}-${symbol}`} data-view={view}>
      <div className="cw-rich-head">
        {hasOwn ? (
          <span className="cw-switch" role="group" aria-label={CW_RICH_WORDS.view}>
            <button type="button" className="cw-btn" aria-pressed={view === 'rich'}
                    onClick={() => toRich(view === 'own' && (failed || (data != null && data.state !== 'ok')))}>{CW_RICH_WORDS.rich}</button>
            <button type="button" className="cw-btn" aria-pressed={view === 'own'} aria-label={ownLabel} onClick={toOwn}>{CW_RICH_WORDS.own}</button>
          </span>
        ) : null}
        {book?.button ?? null}
        {view === 'rich' ? (
          <>
            <button type="button" className="cw-btn" aria-pressed={vp.on} title={GGW_VPROFILE_WORDS.title} onClick={vp.toggle}>
              {GGW_VPROFILE_WORDS.label}
            </button>
            <button type="button" className="cw-btn" title={CW_RICH_WORDS.refreshTitle} aria-label={CW_RICH_WORDS.refreshTitle}
                    onClick={reload}>{CW_RICH_WORDS.refresh}</button>
          </>
        ) : null}
      </div>
      {failed ? (
        <p className="cw-note cw-warn" role="status">
          {CW_RICH_WORDS.failed} <button type="button" className="cw-btn" onClick={() => toRich(true)}>{CW_RICH_WORDS.retry}</button>
        </p>
      ) : null}
      {view === 'own' ? own : (
        <div className="cw-rich-body">
          {data?.state === 'ok' ? (
            <Boundary of={data}>
              <RichChart data={data} symbol={symbol} state={as} readAs={readAs} pick={pick} onPick={setPick} vpOn={vp.on} heat={book?.heat} />
            </Boundary>
          ) : null}
          {data?.state === 'empty' ? (
            <p className="cw-note">{data.text ?? CW_WORDS.chartNone}{hint ? ` ${CW_RICH_WORDS.seatHint}` : ''}</p>
          ) : null}
          {loading && data?.state !== 'ok' && data?.state !== 'empty' ? <p className="cw-note">{CW_WORDS.chartLoading}</p> : null}
        </div>
      )}
      <CwBookPanel box={box} symbol={symbol} last={last} />
    </div>
  );
}

/** Another name or another strategy is another box: his choices and the open book never carry over. */
export function CommonWatchRich(p: CwRichProps): JSX.Element {
  return <Box key={`${p.source}|${p.symbol}`} {...p} />;
}
