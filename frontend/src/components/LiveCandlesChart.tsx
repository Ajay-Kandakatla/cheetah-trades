/* LiveCandlesChart — a native candlestick chart fed by the app's OWN data, so
   it's genuinely live instead of the ~15-min-delayed TradingView embed.

   Ajay 2026-06-04: "is the TradingView not live? I have a paid account." The
   embed can't use his subscription (anonymous cross-origin iframe), so this
   renders candles from price_cache (daily) / the intraday minute bars, and
   ticks the CURRENT candle in real time off the same SSE last-price the page
   header uses. Built on TradingView's free open-source Lightweight Charts. */
import { useEffect, useMemo, useRef, useState } from 'react';
import {
  createChart, ColorType, CrosshairMode,
  type IChartApi, type ISeriesApi, type CandlestickData, type LineWidth, type UTCTimestamp,
} from 'lightweight-charts';
import { API } from '../lib/apiBase';
import { useLiveQuote } from '../hooks/useLiveQuote';
import { useEmaOverlay } from '../hooks/useEmaOverlay';
import { emaStep } from '../lib/ema';
import { emaCurvesFromBars, emaStates, type EmaState } from '../lib/emaOverlay';
import { EMA_DRAW_ORDER, EMA_TRIO, type EmaPeriod, type EmaTone } from '../lib/emaTrio';
import type { CmTile } from '../lib/chartMaps';
import { VOLUME_SMA_COLOR, volumeColor, volumeSma, volumeSmaWindow } from '../lib/volumePane';
import { dayRangeOfBars, etStampOfUtc, inRegularHours, parseDailyRange, widenDayRange, type DailyRange, type DayRange } from '../lib/dailyRange';
import { EmaLegend } from './EmaLegend';
import { DailyRangeLine } from './DailyRange';

const UP = '#22c55e';
const DOWN = '#ef4444';
// EMA 9 / 21 / 50 — colours, widths and names come from lib/emaTrio.ts, the one definition every chart reads
// (2026-12-28). Deliberately NEITHER the up-green nor the down-red, so a trend line is never misread as a candle body.
const EMA_BY_DRAW = EMA_DRAW_ORDER.map((tone) => EMA_TRIO.find((s) => s.tone === tone)!);

export type ChartInterval = 'D' | '1m';

type Candle = CandlestickData & { volume?: number };

/** Volume columns, each coloured by its own candle (Ajay 2026-10-13: "green
 *  and red volume"). Pure so the shaping is testable without a canvas. A bar
 *  whose open/close is not a number gets no colour of its own — the series
 *  default — rather than a side it never printed. */
export function liveVolumeBars(bars: Candle[]): { time: Candle['time']; value: number; color?: string }[] {
  return bars.map((b) => {
    const color = volumeColor(b.open, b.close);
    return color
      ? { time: b.time, value: b.volume ?? 0, color }
      : { time: b.time, value: b.volume ?? 0 };
  });
}

/** The 50-bar volume average for the same bars (every bar when there are
 *  fewer). Warm-up and any window with a missing volume are left out, so the
 *  line starts where the average is real — the EMA lines' rule below. */
export function liveVolumeSma(bars: Candle[]): { time: Candle['time']; value: number }[] {
  const vals = bars.map((b) => (typeof b.volume === 'number' && Number.isFinite(b.volume)
    && b.volume >= 0 ? b.volume : null));
  if (!vals.some((v) => v != null && v > 0)) return [];
  const sma = volumeSma(vals, volumeSmaWindow(vals.length));
  return bars.flatMap((b, i) => (sma[i] == null ? [] : [{ time: b.time, value: sma[i] as number }]));
}

/** The legend's states for the lines as they stand now: the drawn bars, the last close replaced by the live price once
 *  one has ticked the last candle — the same number emaStep puts on the chart. */
function legendStates(bars: Candle[], price: number | null, on: ReadonlySet<EmaPeriod>): EmaState[] {
  const n = bars.length;
  const cm = bars.map((b, i) => ({ h: b.high, l: b.low, c: price != null && i === n - 1 ? price : b.close }));
  return emaStates({ bars: cm, curves: emaCurvesFromBars(cm) } as unknown as CmTile, on);
}

/** `block` = the served ATR9 / ADR9 (2026-12-30). `day` = today's regular-hours range from the 1-minute bars, by the clock,
 *  never by a bar's `session` tag (it runs to 16:00 on a half day); null on D, whose last bar can hold extended prints. */
type Loaded = { bars: Candle[]; block: DailyRange | null; day: DayRange | null };

async function fetchBars(symbol: string, interval: ChartInterval): Promise<Loaded> {
  // Throws on HTTP failure so the caller can show a retry state — a silent []
  // here meant a 10s API restart during a deploy left the chart permanently
  // blank (2026-06-12 "live chart broken" report).
  if (interval === 'D') {
    const r = await fetch(`${API}/sepa/price-bars/${encodeURIComponent(symbol)}?days=300`, { cache: 'no-store' });
    if (!r.ok) throw new Error(`bars HTTP ${r.status}`);
    const j = await r.json();
    const bars = (j.bars ?? []).map((b: any) => ({
      time: b.time, open: b.open, high: b.high, low: b.low, close: b.close, volume: b.volume,
    }));
    return { bars, block: parseDailyRange(j.daily_range), day: null };
  }
  // Intraday 1-minute bars (today + prior session) from the day-trading feed.
  const r = await fetch(`${API}/day/bars/${encodeURIComponent(symbol)}?days=2`, { cache: 'no-store' });
  if (!r.ok) throw new Error(`bars HTTP ${r.status}`);
  const j = await r.json();
  const bars = (j.bars ?? []).map((b: any) => ({
    time: (Date.parse(b.ts) / 1000) as UTCTimestamp,
    open: b.o, high: b.h, low: b.l, close: b.c, volume: b.v,
  }));
  const block = parseDailyRange(j.daily_range);
  // These stamps are bar STARTS in UTC with no zone mark. The chart's own time axis above is left as it was.
  const day = block && dayRangeOfBars(
    (j.bars ?? []).map((b: any) => ({ t: etStampOfUtc(b.ts) ?? '', h: b.h, l: b.l, c: b.c })), block, { frameMin: 1, stamp: 'start' });
  return { bars, block, day };
}

export function LiveCandlesChart({ symbol, interval }: { symbol: string; interval: ChartInterval }) {
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleRef = useRef<ISeriesApi<'Candlestick'> | null>(null);
  const volRef = useRef<ISeriesApi<'Histogram'> | null>(null);
  const lastBarRef = useRef<Candle | null>(null);
  const emaRef = useRef<Partial<Record<EmaTone, ISeriesApi<'Line'>>>>({});
  // Previous-bar EMA values, kept so the live tick can extend each line with
  // one emaStep instead of recomputing the whole series per SSE price.
  const emaPrevRef = useRef<Partial<Record<EmaTone, number | null>>>({});
  // Which of the three are on. Read from a ref where the series are created, so a rebuilt chart (D -> 1m) starts with
  // his choice and a toggle never re-runs the chart effect, which fetches.
  const ema = useEmaOverlay('sepa');
  const emaOnRef = useRef(ema.on);
  emaOnRef.current = ema.on;
  // What the chart is drawing, for the legend: the fetched bars, their frame, and the live price the last candle was
  // ticked to. The frame travels with its bars, so D -> 1m never prints a daily value under a 1-min name.
  const [shown, setShown] = useState<(Loaded & { frame: string; price: number | null }) | null>(null);
  // The last minute the bars were read again for today's range.
  const againRef = useRef('');
  // 'loading' -> 'ok' | 'empty' | 'error'; retryKey remounts the data effect.
  const [state, setState] = useState<'loading' | 'ok' | 'empty' | 'error'>('loading');
  const [retryKey, setRetryKey] = useState(0);

  const live = useLiveQuote(symbol);

  // Build the chart once; rebuild data when symbol/interval changes.
  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const chart = createChart(el, {
      width: el.clientWidth,
      height: el.clientHeight,
      layout: { background: { type: ColorType.Solid, color: 'transparent' }, textColor: '#94a3b8', fontSize: 11 },
      grid: { vertLines: { color: 'rgba(148,163,184,0.07)' }, horzLines: { color: 'rgba(148,163,184,0.07)' } },
      rightPriceScale: { borderColor: 'rgba(148,163,184,0.2)' },
      timeScale: { borderColor: 'rgba(148,163,184,0.2)', timeVisible: interval !== 'D', secondsVisible: false },
      crosshair: { mode: CrosshairMode.Normal },
    });
    const candle = chart.addCandlestickSeries({
      upColor: UP, downColor: DOWN, borderVisible: false, wickUpColor: UP, wickDownColor: DOWN,
    });
    const vol = chart.addHistogramSeries({ priceScaleId: '', priceFormat: { type: 'volume' } });
    vol.priceScale().applyOptions({ scaleMargins: { top: 0.84, bottom: 0 } });
    // 📊 The 50-bar volume average (2026-10-13), thin, on the volume's own ''
    // scale so it reads against the columns and never against price.
    const volAvg = chart.addLineSeries({
      priceScaleId: '', color: VOLUME_SMA_COLOR, lineWidth: 1, priceLineVisible: false,
      lastValueVisible: false, crosshairMarkerVisible: false, title: '',
    });
    // EMA overlay (Ajay 2026-08-24: the trend/context layer his zone entries
    // were missing; the 50 since 2026-12-28). Drawn on every interval — 1m for
    // the intraday read, D for swing context — from the same bars as the candles.
    const emaLines: Partial<Record<EmaTone, ISeriesApi<'Line'>>> = {};
    for (const spec of EMA_BY_DRAW) {
      emaLines[spec.tone] = chart.addLineSeries({
        color: spec.color, lineWidth: spec.width as LineWidth, priceLineVisible: false,
        lastValueVisible: true, crosshairMarkerVisible: false, title: spec.label,
        visible: emaOnRef.current.has(spec.period),
      });
    }

    chartRef.current = chart;
    candleRef.current = candle;
    volRef.current = vol;
    emaRef.current = emaLines;

    let alive = true;
    let retryTimer: number | null = null;
    setState('loading');
    setShown(null);
    const load = (attempt: number) => {
      fetchBars(symbol, interval).then(({ bars, block, day }) => {
        if (!alive) return;
        if (!bars.length) { setState('empty'); return; }
        candle.setData(bars);
        vol.setData(liveVolumeBars(bars));
        volAvg.setData(liveVolumeSma(bars));
        lastBarRef.current = bars[bars.length - 1];
        // Nulls (pre-seed) are simply not plotted — the line starts where the
        // average is real, never as an SMA pretending to be an EMA.
        // The PREVIOUS bar's EMAs anchor the live tick of the last point.
        const curves = emaCurvesFromBars(bars.map((b) => ({ c: b.close })));
        for (const { tone } of EMA_TRIO) {
          const values = curves.find((c) => c.tone === tone)?.values ?? [];
          emaLines[tone]?.setData(bars.flatMap((b, i) =>
            values[i] == null ? [] : [{ time: b.time, value: values[i] as number }]));
          emaPrevRef.current[tone] = values[bars.length - 2] ?? null;
        }
        setShown({ frame: interval === 'D' ? 'Daily' : '1-min', bars, block, day, price: null });
        chart.timeScale().fitContent();
        setState('ok');
      }).catch(() => {
        if (!alive) return;
        // One automatic retry after 3s rides out an API-restart blip
        // (deploys recreate the api container for ~10s).
        if (attempt < 1) {
          retryTimer = window.setTimeout(() => { if (alive) load(attempt + 1); }, 3000);
        } else {
          setState('error');
        }
      });
    };
    load(0);

    const ro = new ResizeObserver(() => {
      if (el) chart.applyOptions({ width: el.clientWidth, height: el.clientHeight });
    });
    ro.observe(el);

    return () => {
      alive = false;
      if (retryTimer != null) window.clearTimeout(retryTimer);
      ro.disconnect();
      chart.remove();
      chartRef.current = null; candleRef.current = null; volRef.current = null; lastBarRef.current = null;
      emaRef.current = {};
      emaPrevRef.current = {};
    };
  }, [symbol, interval, retryKey]);

  // Show / hide the EMA lines. Declared AFTER the chart effect, so on a rebuild it meets the new chart's series.
  useEffect(() => {
    for (const { tone, period } of EMA_TRIO) emaRef.current[tone]?.applyOptions({ visible: ema.on.has(period) });
  }, [ema.on, symbol, interval, retryKey]);

  // Tick the CURRENT candle from the live SSE price — this is what makes it live.
  useEffect(() => {
    const price = live?.last_price;
    const candle = candleRef.current;
    const last = lastBarRef.current;
    if (price == null || !candle || !last) return;
    const updated: Candle = {
      time: last.time,
      open: last.open,
      high: Math.max(last.high, price),
      low: Math.min(last.low, price),
      close: price,
      volume: last.volume,
    };
    lastBarRef.current = updated;
    candle.update(updated);
    // The live tick can flip the candle from red to green; its volume column
    // flips with it. The volume itself is the bar's last served number — the
    // SSE quote carries price, not size.
    const volColor = volumeColor(updated.open, updated.close);
    if (volRef.current && volColor) {
      volRef.current.update({ time: last.time, value: last.volume ?? 0, color: volColor });
    }
    // Extend the EMA lines through the ticking candle: the last point is
    // "what the EMA is if this bar closed here", anchored on the PREVIOUS
    // bar's EMA so repeated ticks never compound (emaStep is not cumulative).
    for (const { tone, period } of EMA_TRIO) {
      const prev = emaPrevRef.current[tone];
      if (prev != null) emaRef.current[tone]?.update({ time: last.time, value: emaStep(prev, price, period) });
    }
    // A regular-hours price also widens today's range, once the page has a minute bar of it. The ticked candle is not used.
    const seen = live?._extended === true ? null : etStampOfUtc(new Date().toISOString());
    setShown((s) => s && { ...s, price, day: s.block ? widenDayRange(s.day, price, seen, s.block) : s.day });
    // Loaded before the open, so no regular bar was counted: once regular-hours prices come, read the bars again for the
    // range alone, at most once a minute (the bar's own size) and only until there is one. The drawn candles are not touched.
    const at = shown;
    if (interval !== '1m' || !at || at.frame !== '1-min' || at.day || at.block?.state !== 'ok' || !inRegularHours(seen, at.block)) return;
    const ask = `${symbol} ${seen}`;
    if (againRef.current === ask) return;
    againRef.current = ask;
    fetchBars(symbol, interval).then((got) => {
      if (got.day) setShown((s) => (s && s.bars === at.bars && !s.day ? { ...s, block: got.block, day: got.day } : s));
    }).catch(() => { /* the next minute asks again */ });
  }, [live?.last_price]);

  const legend = useMemo(
    () => (shown ? [{ frame: shown.frame, states: legendStates(shown.bars, shown.price, ema.on), served: false }] : []),
    [shown, ema.on]);

  return (
    <div className="ema-chart-wrap" style={{ width: '100%' }}>
      <div ref={wrapRef} className="livechart" />
      {legend.length > 0 && (
        <div className="ema-legend--over">
          <EmaLegend rows={legend} onToggle={ema.toggle} testId={`ema-legend-${symbol}`} />
          <DailyRangeLine block={shown?.block ?? null} day={shown?.day ?? null} carries={shown?.frame !== 'Daily'} symbol={symbol} toggle />
        </div>
      )}
      {state !== 'ok' && (
        <div style={{ position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column',
                      alignItems: 'center', justifyContent: 'center', gap: 8, pointerEvents: 'none' }}>
          <span style={{ color: '#8a93a6', fontSize: '0.78rem' }}>
            {state === 'loading' && 'Loading candles…'}
            {state === 'empty' && (interval === '1m'
              ? `No intraday bars for ${symbol} yet — the 1m feed only covers tracked symbols. Try D.`
              : `No daily bars cached for ${symbol}.`)}
            {state === 'error' && 'Couldn’t load candles (server busy or restarting).'}
          </span>
          {state === 'error' && (
            <button onClick={() => setRetryKey((k) => k + 1)}
                    style={{ pointerEvents: 'auto', background: 'transparent', color: '#c9a227',
                             border: '1px solid #c9a22766', borderRadius: 6, padding: '3px 14px',
                             fontSize: '0.74rem', cursor: 'pointer' }}>
              Retry
            </button>
          )}
        </div>
      )}
    </div>
  );
}
