/* 👀 Common Watch: one card's chart (2026-12-26, common_watch build contract §4).
 *
 * Every strategy keeps its own chart and its own lines: this file only picks the component the strategy's own tab draws
 * with and hands it the served payload. Nothing is computed here.
 *   gg_frames  the 👀 Watch Frame (5-min; 1-min and 15-min one tap away)      luk_tile  LukCardChart
 *   daily      PatternChart (BNF, Chart Patterns, Stock Fessor's 5-min face)  sst       SstRuleChart
 *   antonacci  the Top 10's own daily chart
 * A chart is read only once its card is near the window, and read again only when its row's stamp or state changes. A row
 * that is not confirmed never keeps an "A+" mark on its chart, whatever an earlier answer drew. A chart that
 * cannot be read or drawn says so on its own card and nowhere else. LukCardChart carries list buttons in its head; this
 * page is read only, so styles/commonWatch.css takes them out (his own 🥇 tab keeps them).
 * 2026-12-28 (ema-overlay spec §3.9): EMA 9 / 21 / 50 chips under the Gajjala, Stock Fessor and daily charts. On for the
 * intraday frames and for an index or sector ETF, off for the other daily charts. Minervini, Antonacci and a link have none.
 * Same day (addendum 2): the last EMA 9 and 21 are on screen as numbers on every chart, with their frame and as-of. A chip
 * keeps its number when its line is off; Minervini, Antonacci and the Luk card with no chart block get one line of text. */
import { Component, memo, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { API } from '../lib/apiBase';
import { PatternChart } from './PatternChart';
import { Frame, usePhone } from './GajjalaWatchTile';
import { LukCardChart } from './LukCardChart';
import { SST_CHART_VIEW, SstRuleChart } from './SstRuleChart';
import { LazyChart } from './AntonacciFunds';
import { SymbolFromLabel } from './SymbolLink';
import { useAntStock } from '../hooks/useAntonacci';
import { WATCH_LIST_LABEL } from '../lib/cardLinks';
import { CARD_CHART_PRELOAD_MARGIN, useInView } from '../hooks/useInView';
import { useEmaOverlay, type EmaOverlayCtl } from '../hooks/useEmaOverlay';
import { withEmaOverlay } from '../lib/emaOverlay';
import {
  emaAsOf, emaAsOfTail, emaMissingNotes, emaPairFromBars, emaPairFromCurves, emaPairFromServed, emaPairMissing, emaStatesWithNumbers,
} from '../lib/emaNumbers';
import { antChartTile } from '../lib/antonacci';
import { sstFrameWord, type SstChart } from '../lib/sstCharts';
import { isEmaTone } from '../lib/emaTrio';
import { EmaLegend } from './EmaLegend';
import { EmaPairLine } from './EmaPairLine';
import { parseGgc } from '../lib/gajjalaCardView';
import { lukChartTile, type LukTile } from '../lib/luk';
import { parseLukChart } from '../lib/lukCharts';
import { tfBarMin, toneColor, type CmLineTone, type CmMarker, type CmTile } from '../lib/chartMaps';
import {
  CW_CHART_PREFIX, CW_TIMEOUT_MS, CW_WORDS, cwSameName, hasAplus, type CwChartRef, type CwState,
} from '../lib/commonWatch';
import '../styles/luk.css';

const isObj = (v: unknown): v is Record<string, any> => !!v && typeof v === 'object' && !Array.isArray(v);
const arr = <T,>(v: unknown): T[] => (Array.isArray(v) ? (v as T[]) : []);
/** Frame words by token (the served labels of a frame can carry a whole sentence). */
const TF_WORDS: Record<string, string> = { '1m': '1-min', '5m': '5-min', '15m': '15-min' };
const TF_ORDER = ['5m', '1m', '15m'];

/** The entry marks as the row's state allows them. */
const marksFor = (xs: unknown, state: CwState): CmMarker[] => (
  arr<CmMarker>(xs).map((m) => (state !== 'confirmed' && hasAplus(m?.label ?? '') ? { ...m, label: 'entry' } : m))
);

type Got = { payload: unknown | null; text: string | null; error: boolean; loading: boolean; reload: () => void };

/** One chart read from the page's own route. The chart on screen stays while a newer one loads, or when that read fails. */
function useCwChart(url: string, symbol: string, stamp: string): Got {
  const [st, setSt] = useState<Omit<Got, 'reload'>>({ payload: null, text: null, error: false, loading: true });
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((n) => n + 1), []);
  useEffect(() => {
    if (!url.startsWith(CW_CHART_PREFIX)) {
      setSt({ payload: null, text: CW_WORDS.chartNone, error: false, loading: false });
      return undefined;
    }
    const ctl = new AbortController();
    let alive = true;
    const kill = setTimeout(() => ctl.abort(), CW_TIMEOUT_MS);
    const fail = (why: string) => setSt((p) => ({ payload: p.payload, text: `${CW_WORDS.chartFailed}: ${why}`, error: true, loading: false }));
    setSt((p) => ({ ...p, loading: true }));
    fetch(`${API}${url}`, { credentials: 'include', cache: 'no-store', signal: ctl.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((j: unknown) => {
        if (!alive) return;
        const why = isObj(j) && typeof j.reason === 'string' && j.reason ? j.reason : null;
        if (!isObj(j)) fail('not a chart answer');
        else if (j.state === 'empty') setSt({ payload: null, text: why ?? CW_WORDS.chartNone, error: false, loading: false });
        else if (j.state !== 'ok') fail(why ?? String(j.state ?? 'not a chart answer'));
        else if (typeof j.symbol !== 'string' || !cwSameName(j.symbol, symbol) || !isObj(j.payload)) fail('the answer is not for this name');
        else setSt({ payload: j.payload, text: null, error: false, loading: false });
      })
      .catch((e: unknown) => { if (alive) fail(ctl.signal.aborted ? 'no answer' : e instanceof Error ? e.message : 'the read failed'); })
      .finally(() => clearTimeout(kill));
    return () => { alive = false; clearTimeout(kill); ctl.abort(); };
  }, [url, symbol, stamp, tick]);
  return { ...st, reload };
}

/** A drawing fault stays on its own card; a newer read of the row draws again. */
class Boundary extends Component<{ stamp: string; children: ReactNode }, { failed: boolean; stamp: string }> {
  state = { failed: false, stamp: this.props.stamp };
  static getDerivedStateFromError(): { failed: boolean } { return { failed: true }; }
  static getDerivedStateFromProps(p: { stamp: string }, s: { stamp: string }) {
    return p.stamp === s.stamp ? null : { failed: false, stamp: p.stamp };
  }
  render(): ReactNode {
    return this.state.failed ? <p className="cw-note cw-warn" role="alert">{CW_WORDS.chartFailed}</p> : this.props.children;
  }
}

const FrameWord = ({ word }: { word: string }) => (word ? <p className="cw-frame-word" data-testid="cw-frame">{word}</p> : null);

/** The EMA chips of one drawn frame: numbers, as-of, and why a switched-off 9 or 21 has no number. */
function EmaChips({ tile, frame, symbol, ema }: { tile: CmTile; frame: string; symbol: string; ema: EmaOverlayCtl }) {
  const { rows, tail, notes } = useMemo(() => ({
    rows: [{ frame, states: emaStatesWithNumbers(tile, ema.on), served: true }],
    tail: emaAsOfTail([{ frame, asOf: emaAsOf(tile) }]),
    notes: emaMissingNotes(tile, ema.on, frame, true),
  }), [tile, frame, ema.on]);
  return (
    <>
      <EmaLegend rows={rows} onToggle={ema.toggle} tail={tail} testId={`ema-legend-${symbol}`} />
      {notes.map((n) => <p key={n} className="ema-note">{n}</p>)}
    </>
  );
}

/** 🚩 The stored frames: the default one first, the others a tap away. */
function GgFrames({ payload, chart, state }: { payload: unknown; chart: CwChartRef; state: CwState }) {
  const phone = usePhone();
  const [pick, setPick] = useState(chart.frame);
  const p = useMemo(() => parseGgc(payload), [payload]);
  const frames = useMemo(() => {
    const at = (tf: string) => { const i = TF_ORDER.indexOf(tf); return i < 0 ? TF_ORDER.length : i; };
    return p?.state === 'ok' ? [...p.frames].sort((a, b) => at(a.tf) - at(b.tf))
      .map((f) => ({ ...f, tile: { ...f.tile, markers: marksFor(f.tile.markers, state) } })) : [];
  }, [p, state]);
  const f = frames.find((x) => x.tf === pick) ?? frames[0];
  const ema = useEmaOverlay('cw');
  const shown = useMemo(() => f && { ...f, tile: withEmaOverlay(f.tile, ema.on) }, [f, ema.on]);
  if (!f || !shown) return <><FrameWord word={chart.frame_label} /><p className="cw-note">{p?.state === 'error' && p.reason ? p.reason : CW_WORDS.chartNone}</p></>;
  return (
    <>
      <div className="cw-frames" role="group" aria-label="Chart frame" data-testid="cw-frame">
        {frames.map((x) => (
          <button key={x.tf} type="button" className="cw-btn" aria-pressed={x.tf === f.tf} onClick={() => setPick(x.tf)}>
            {TF_WORDS[x.tf] ?? x.tf}
          </button>
        ))}
      </div>
      <div className="ggw-dark ggw-charts"><Frame f={shown} phone={phone} fit={false} volAvg={false} /></div>
      {f.tile.bars.length ? <EmaChips tile={f.tile} frame={TF_WORDS[f.tf] ?? f.tf} symbol={f.tile.symbol} ema={ema} /> : null}
    </>
  );
}

/** One plain tile: the served bars, lines and curves, with a legend of the curves drawn. `emaChips` false = the Luk card
 *  with no chart block: drawn exactly as served, no EMA switch, its drawn 9 and 21 read out as text. */
function Plain({ payload, chart, symbol, emaChips = true }: { payload: unknown; chart: CwChartRef; symbol: string; emaChips?: boolean }) {
  const phone = usePhone();
  const tile = useMemo<CmTile | null>(() => {
    const t = isObj(payload) && isObj(payload.tile) ? payload.tile : payload;
    if (!isObj(t) || !Array.isArray(t.bars) || !t.bars.length) return null;
    return {
      ...t, symbol, href: '', why: '', stats: [], bars: t.bars, bands: arr(t.bands), lines: arr(t.lines), markers: arr(t.markers),
      curves: arr(t.curves),
    } as CmTile;
  }, [payload, symbol]);
  const ema = useEmaOverlay(tile?.ema_context ? 'index' : tfBarMin(chart.frame) != null ? 'cw' : 'cw_daily');
  const shown = useMemo(() => (tile && emaChips ? withEmaOverlay(tile, ema.on) : tile), [tile, emaChips, ema.on]);
  if (!tile || !shown) {
    const why = isObj(payload) && typeof payload.reason === 'string' ? payload.reason : CW_WORDS.chartNone;
    return <p className="cw-note">{why}</p>;
  }
  const view = phone ? SST_CHART_VIEW.phone : SST_CHART_VIEW.desktop;
  return (
    <>
      {emaChips ? null : <EmaPairLine pair={emaPairFromCurves(TF_WORDS['5m'], tile)} symbol={symbol} drawn />}
      <PatternChart tile={shown} chartOnly viewW={view.w} height={view.h} volAvg={false} barMin={tfBarMin(chart.frame) ?? undefined} />
      {emaChips ? <EmaChips tile={tile} frame={TF_WORDS[chart.frame] ?? chart.frame_label} symbol={symbol} ema={ema} /> : null}
      {(shown.curves ?? []).filter((c) => c.label && !(emaChips && isEmaTone(c.tone))).map((c) => (
        <p key={`${c.tone}-${c.label}`} className="cw-legend">
          <i aria-hidden style={{ background: toneColor(c.tone as CmLineTone) }} />{c.label}
        </p>
      ))}
    </>
  );
}

function LukFace({ payload, chart, symbol, state }: { payload: unknown; chart: CwChartRef; symbol: string; state: CwState }) {
  const tile = useMemo(() => {
    const t = isObj(payload) && isObj(payload.tile) ? payload.tile : payload;
    if (!isObj(t)) return null;
    const own = isObj(t.chart) ? { ...t.chart, markers: marksFor(t.chart.markers, state) } : t.chart;
    return { ...t, symbol, chart: own, markers: marksFor(t.markers, state) } as unknown as LukTile;
  }, [payload, symbol, state]);
  const face = useMemo(() => (tile ? lukChartTile(tile) : null), [tile]);
  const block = useMemo(() => (tile ? parseLukChart(tile.chart) : null), [tile]);
  if (!tile || !face || !face.bars.length) return <p className="cw-note">{CW_WORDS.chartNone}</p>;
  return block ? <LukCardChart tile={tile} chart={face} block={block} /> : <Plain payload={face} chart={chart} symbol={symbol} emaChips={false} />;
}

/** The charts this page reads itself. */
function Served({ chart, symbol, stamp, state }: { chart: CwChartRef; symbol: string; stamp: string; state: CwState }) {
  const got = useCwChart(chart.url, symbol, stamp);
  const own = chart.kind === 'gg_frames' && got.payload != null;
  return (
    <>
      {own ? null : <FrameWord word={chart.frame_label} />}
      {got.payload == null ? null
        : chart.kind === 'gg_frames' ? <GgFrames payload={got.payload} chart={chart} state={state} />
          : chart.kind === 'luk_tile' ? <LukFace payload={got.payload} chart={chart} symbol={symbol} state={state} />
            : <Plain payload={got.payload} chart={chart} symbol={symbol} />}
      {got.payload == null && got.loading ? <p className="cw-note">{CW_WORDS.chartLoading}</p> : null}
      {got.text && !got.loading ? (
        <p className={`cw-note${got.error ? ' cw-warn' : ''}`} role={got.error ? 'alert' : undefined}>
          {got.text}{got.error ? <> <button type="button" className="cw-btn" onClick={got.reload}>Try again</button></> : null}
        </p>
      ) : null}
    </>
  );
}

function AntStock({ chart, symbol }: { chart: CwChartRef; symbol: string }) {
  const f = useAntStock(symbol, true);
  /* every served close, not only the bars drawn: a dropped bar would shift the average without a word */
  const pair = useMemo(() => (f.chart && antChartTile(f.chart)
    ? emaPairFromBars('Daily', f.chart.bars.map((b) => ({ t: b?.d ?? '', c: b?.c ?? NaN }))) : null), [f.chart]);
  return <><FrameWord word={chart.frame_label} />{pair ? <EmaPairLine pair={pair} symbol={symbol} /> : null}<LazyChart f={f} id={`cw-ant-${symbol}`} error={CW_WORDS.chartFailed} /></>;
}

/** Minervini's two numbers, under his chart's frame line: the server's own, for that chart's candles. */
const sstPair = (c: SstChart) => <EmaPairLine pair={emaPairFromServed(c.ema_read) ?? emaPairMissing(sstFrameWord(c.frame))} symbol={c.symbol} />;

/** A strategy's own chart with its long reading notes closed: the lines and the frame line stay, one tap opens the rest. */
function OwnChart({ symbol, children }: { symbol: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="cw-own" data-words={open ? '1' : '0'} data-testid={`cw-own-${symbol}`}>
      {children}
      <button type="button" className="cw-btn" aria-expanded={open} aria-label={`${symbol} ${CW_WORDS.chartWords}`} onClick={() => setOpen((o) => !o)}>
        {CW_WORDS.chartWords}
      </button>
    </div>
  );
}

const SERVED_KINDS = ['gg_frames', 'luk_tile', 'daily'];

/** Mounted with its card; asks nothing until the card is near the window, then stays (a scroll back is instant). */
export const CommonWatchChart = memo(function CommonWatchChart({ chart, symbol, stamp, state }: {
  chart: CwChartRef | null; symbol: string; state: CwState;
  /** Changes only when the row's own read changes: the chart is read again then, never on every poll. */
  stamp: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const near = useInView(ref, CARD_CHART_PRELOAD_MARGIN);
  const [seen, setSeen] = useState(near);
  useEffect(() => { if (near) setSeen(true); }, [near]);
  const rule = typeof chart?.params.rule === 'string' ? chart.params.rule : null;
  let body: ReactNode;
  if (!chart) body = <p className="cw-note">{CW_WORDS.chartNone}</p>;
  else if (!seen) body = <FrameWord word={chart.frame_label} />;
  else if (SERVED_KINDS.includes(chart.kind)) {
    /* a state change is a new chart: the old one may carry the mark of the state that has passed */
    body = <Served key={`${chart.url}|${state}`} chart={chart} symbol={symbol} stamp={stamp} state={state} />;
  } else if (chart.kind === 'sst' && rule) {
    body = <><FrameWord word={chart.frame_label} /><OwnChart symbol={symbol}><SstRuleChart key={stamp} rule={rule} symbol={symbol} above={sstPair} /></OwnChart></>;
  } else if (chart.kind === 'antonacci') body = <OwnChart symbol={symbol}><AntStock key={stamp} chart={chart} symbol={symbol} /></OwnChart>;
  else if (chart.kind === 'link') body = <p className="cw-note"><a className="cw-link" href={chart.url}>{chart.frame_label}</a></p>;
  else body = <p className="cw-note">{CW_WORDS.chartNone}</p>;
  return (
    <div className="cw-chart" ref={ref} data-testid={`cw-chart-${symbol}`} data-kind={chart?.kind}>
      <Boundary stamp={`${chart?.url ?? ''}|${stamp}`}>
        <SymbolFromLabel.Provider value={WATCH_LIST_LABEL}>{body}</SymbolFromLabel.Provider>
      </Boundary>
    </div>
  );
}, (a, b) => a.symbol === b.symbol && a.stamp === b.stamp && a.state === b.state && a.chart?.url === b.chart?.url && a.chart?.kind === b.chart?.kind
  && a.chart?.frame === b.chart?.frame && a.chart?.frame_label === b.chart?.frame_label);
