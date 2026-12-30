/* ⇄ TV-style chart — the lazy chunk (2026-12-06, spec tvchart rev 2 §3.5, package fe-chart).
 *
 * Ajay 2026-12-06 ~23:00 ET: "Since we have full night trading enabled.. Can you actually use Traderview charts please.
 * Give me a toggle for traderview.. I will add the indicators manually. but I want you to hook up our massive data in to
 * trader view."
 *
 * A TradingView-STYLE chart (lightweight-charts v4, already in the app — not TradingView's licensed library) on our own
 * Massive bars, overnight included: candles, the indicators he adds (EMA, SMA, VWAP from these bars, Bollinger, RSI,
 * MACD, volume — RSI / MACD on their own sub-scales inside the one chart), his horizontal / trend lines, the session
 * shading and day lines. One chart per mounted card (GgRunChart.tsx is the template). Every rule is a lib's
 * (lib/tvcBars.ts, lib/tvcIndicators.ts, lib/tvcDrawings.ts, lib/tvcStore.ts); this file is wiring.
 * Engine safety [C5]: setData only ever gets the lib's strictly-ascending times; `update` only a bar at or after the last
 * time set; every line point is a value or a whitespace point, never `value: null`.
 * Display only — nothing here rings, gates, sorts or adds a name. UNMEASURED.
 *
 * Refix 2026-12-07 #2 (display only): both primitives get the candles' display `times`, so they place a bar by its TIME
 * (tvcSessionsPrimitive.tvcBarXMapper) — the shades / day line / 🔀 lines had drawn at x ≈ 0 (lightweight-charts 4.2.3
 * answers 0 for a half-bar logical). The engine's time scale = the candle times exactly (every indicator / volume series
 * is set on the same `times`; a test pins it), so bar i = logical i; a drawing anchor under the pointer is taken from the
 * hovered candle's own time when the engine names one, the logical (tvcTimeOfLogical) only past the last bar.
 *
 * Ajay 2026-12-07: "Can you default trading view on the top not the button on the chart itself the house button but on
 * the top. Also make it available on all Gajjals tabs and hide the gajjals audited tab.. Not using it"
 * (spec tvdefault rev 2 §3.6, package fe-chart): the ⇄ House / all buttons left the toolbar — the ONE TV | House switch
 * is in the board head; a card whose read fails gets a "House chart" button in its message box (THAT card, this visit).
 * The axis and crosshair print the runner chart's precision (`ggrcPrecision`: 3 decimals under $1, else 2) [C3].
 * [relayed] The card's served entry / trigger and stop lines (`levels`, picked by lib/tvcLevels.ts) are drawn by
 * TvcLevelsPrimitive; non-ctx levels widen the price scale by `tvcLevelAutoscale` (the House rule + one plate of margin)
 * — a price axis he dragged is never forced back to auto.
 *
 * Ajay 2026-12-07: "Also anyway to see volume profile from our Trading view chart?" (spec tvvp §3.4, WP-B tvvp-wire):
 * the 👀 Watch row's SERVED 📊 profile (`vprofile`, handed down by the Watch tile through the board's 📊 tick — never
 * re-binned) is drawn by TvcVProfilePrimitive under the candles at the pane's right edge; while it is on, the price
 * scale stretches to the whole profile FIRST (tvcVpAutoscale, the House rule), then the levels rule. Display only,
 * 🔴 outside Gajjala's playbook, UNMEASURED.
 *
 * Ajay 2026-12-10: "also can you add back volume profile to watch list please" (spec tvvp2 rev 2 §3.2): while a profile
 * is drawn (TVC_VP_ROOM && a stretch range) the right gap grows to the profile block's width (tvcVpPassGap, the lib's ONE
 * chooser), so the last candle stops where the block starts; the time scale keeps the same bars through a resize
 * (lockVisibleTimeRangeOnResize, on only with the room); a first view set with the room is held until the engine's next
 * frame so a second bar list inside that wait keeps its gap. No profile → today's 12-bar gap, no lock, no frame asked.
 *
 * 2026-12-18 (spec big winners rev 1 §3.7, WP-3 fe-chart): an optional LOCKED `preset` (lib/tvcPreset.ts) — the frame and
 * the indicator list come from the preset (the store hooks are still called, never written), the bars hook gets no poll
 * when the preset says so, the page's marks are drawn by setMarkers, the toolbar hides its frame / indicator buttons and
 * no "House chart" button is offered. [C2] The preset's first view (tvcPresetView) is set on the fresh pass and ONCE more
 * — the first later pass that reaches the date, has no older bar, or prepends (the warm page) — then never again for that
 * (symbol, frame). No preset → every line of today's path.
 *
 * ⤢ 2026-12-29 (spec shared-expand rev 2 §3.6, package A) — Ajay, relayed: one shared expanded view on every card. An optional
 * `view` (lib/tvcView.ts): the frame is the caller's (`tvc.tf` neither read nor written); `stored` bars replace the read (the
 * hook is off: no request, no timer, no scroll-back; a live print is not folded) and on 1 / 5 / 15-min the SERVED EMA 9 / 21 /
 * 50 and VWAP are drawn, never recomputed; the served zones and 🔑 lines are drawn and never move the price scale; no "House
 * chart" button. While a volume profile is drawn its legend stands under the notes, in words on screen: green / red is an
 * estimate, and what the block says of its source, window and bars. No view → every line of today's path. */
import '../styles/tvc.css';
import { useEffect, useMemo, useRef, useState, type KeyboardEvent as ReactKeyboardEvent, type ReactNode } from 'react';
import type { CanvasRenderingTarget2D } from 'fancy-canvas';
import {
  ColorType, CrosshairMode, createChart,
  type AutoscaleInfo, type CandlestickData, type HistogramData, type IChartApi, type ISeriesApi, type ISeriesPrimitivePaneView,
  type LineData,
  type Logical, type LogicalRange, type MouseEventParams, type SeriesMarker, type Time,
  type WhitespaceData,
} from 'lightweight-charts';
import { GGRC_DOWN, GGRC_TEXT, GGRC_UP, ggrcPrecision } from '../lib/ggRunChart';
import { VOL_DOWN, VOL_UP } from '../lib/volumePane';
import {
  TVC_HISTORY_TRIGGER_BARS, TVC_WORDS,
  tvcApplyTick, tvcBarRange, tvcDisplayTime, tvcInitialRange, tvcKeepRange, tvcReadout,
  type TvcBar, type TvcPayload, type TvcTf, type TvcTick,
} from '../lib/tvcBars';
import {
  tvcBb, tvcEma, tvcLinePoints, tvcMacd, tvcPaneLayout, tvcRsi, tvcSma, tvcVwap,
  type TvcInd, type TvcPaneLayout,
} from '../lib/tvcIndicators';
import {
  TVC_DRAW_COLOR, tvcDrawShown, tvcDrawStale, tvcTimeOfLogical,
  type TvcDrawing, type TvcPoint,
} from '../lib/tvcDrawings';
import { useTvcDrawings, useTvcIndicators, useTvcTf } from '../lib/tvcStore';
import { tvcLevelAutoscale, type TvcLevel } from '../lib/tvcLevels';
import { TVC_VP_ROOM, tvcVpAutoscale, tvcVpPassGap, tvcVpRange, type TvcVProfile } from '../lib/tvcVProfile';
import { useTvcBars } from '../hooks/useTvcBars';
import { TVC_NO_POLL, tvcMarkers, tvcPresetPriceFormat, tvcPresetView, type TvcPreset } from '../lib/tvcPreset';
import { emaLastNumber } from '../lib/ema';
import { tvcIsStored, tvcServedOf, tvcServedTone, tvcViewIndLabel, type TvcServed, type TvcStored, type TvcView } from '../lib/tvcView';
import { tvcKeyLinesOf } from '../lib/tvcZones';
import { expandProfileLegend } from '../lib/expandGuide';
import type { BandSpec } from '../lib/zoneChart';
import TvcToolbar, { type TvcTool } from './TvcToolbar';
import { DailyRangeReadout } from './DailyRange';   // 2026-12-30 (spec atr9-adr9 §3.6)
import { TvcSessionsPrimitive } from './tvcSessionsPrimitive';
import { TvcDrawingsPrimitive } from './tvcDrawingsPrimitive';
import { TvcLevelsPrimitive, tvcRegionH } from './tvcLevelsPrimitive';
import { TvcVProfilePrimitive } from './tvcVProfilePrimitive';
import { ZoneBandsPrimitive } from './zoneBandsPrimitive';

const BORDER = 'rgba(148,163,184,0.2)';          // = GgRunChart's border
const GRID = 'rgba(148,163,184,0.07)';           // = GgRunChart's grid
/** The textbook RSI bands (spec §3.5 "price lines at 30 / 70") and its fixed 0–100 scale. */
export const TVC_RSI_LINES = [30, 70] as const;
export const TVC_RSI_RANGE = { minValue: 0, maxValue: 100 } as const;
/** DRAWING — MINE: the MACD signal line (the MACD line itself takes the indicator's own colour). */
export const TVC_MACD_SIGNAL_COLOR = '#f97316';
const BAND_COLOR = 'rgba(148,163,184,0.45)';     // DRAWING — the RSI 30 / 70 lines
const LINE_FLAGS = { priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false } as const;
const SCALE: Record<'price' | 'vol' | 'rsi' | 'macd', string> = { price: 'right', vol: 'tvc-vol', rsi: 'tvc-rsi', macd: 'tvc-macd' };

const NO_BARS: TvcBar[] = [];
const NO_LEVELS: ReadonlyArray<TvcLevel> = [];
const NOOP = (): void => {};
const NO_ZONES: BandSpec[] = [];

/** ⤢ 2026-12-29: the app's zone bands kept inside the price region, never over the volume / RSI / MACD rows. The bands are
 *  painted by ZoneBandsPrimitive itself; this only clips its canvas. */
export class TvcZonesPrimitive extends ZoneBandsPrimitive {
  priceBottom = 0;
  private readonly clipped: readonly ISeriesPrimitivePaneView[];

  constructor() {
    super([]);
    this.clipped = super.paneViews().map((v) => ({
      zOrder: () => v.zOrder?.() ?? 'bottom',
      renderer: () => {
        const inner = v.renderer();
        if (!inner) return null;
        return {
          draw: (target: CanvasRenderingTarget2D) => {
            const cut = {
              useBitmapCoordinateSpace: (f: (scope: unknown) => void) => target.useBitmapCoordinateSpace((scope) => {
                const { context: ctx, bitmapSize } = scope;
                ctx.save();
                ctx.beginPath();
                ctx.rect(0, 0, bitmapSize.width, tvcRegionH(bitmapSize.height, this.priceBottom));
                ctx.clip();
                f(scope);
                ctx.restore();
              }),
            };
            inner.draw(cut as unknown as CanvasRenderingTarget2D);
          },
        };
      },
    }));
  }

  paneViews(): readonly ISeriesPrimitivePaneView[] { return this.clipped; }

  setZones(bands: BandSpec[], priceBottom: number): void {
    this.priceBottom = priceBottom;
    this.setBands(bands);
  }
}

type Part = {
  key: string; type: 'line' | 'hist'; pane: 'price' | 'vol' | 'rsi' | 'macd'; color: string;
  values: (number | null)[]; colors?: string[]; label: string;
  /** The number printed on the newest bar in place of the drawn value (a served EMA's `last`). */
  newest?: number | null;
};
type Calc = { ind: TvcInd; parts: Part[] };
type SeriesRec = { type: 'line' | 'hist'; s: ISeriesApi<'Line', Time> | ISeriesApi<'Histogram', Time>; color: string };

/** An arrow / Delete typed in a field belongs to the field. */
function editable(t: EventTarget | null): boolean {
  if (!(t instanceof HTMLElement)) return false;
  const tag = t.tagName;
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || t.isContentEditable;
}

let drawSeq = 0;
const newId = () => `d${Date.now().toString(36)}${(drawSeq += 1).toString(36)}`;

function fmt(v: number | null | undefined): string {
  if (v == null || !Number.isFinite(v)) return '–';
  const a = Math.abs(v);
  return v.toFixed(a >= 1000 ? 0 : a >= 1 ? 2 : 4);
}

/** A served line on these bars. Not sent, or not 1:1 with them → nothing drawn, never a line this browser made up. */
function servedPart(i: TvcInd, served: TvcServed, last: TvcStored['last'], n: number): Omit<Part, 'label'> | null {
  const tone = tvcServedTone(i);
  if (!tone) return null;
  const line = served[tone];
  const values: (number | null)[] = line && line.length === n ? line.slice() : new Array(n).fill(null);
  const newest = tone !== 'vwap' && n > 0 && values[n - 1] != null ? emaLastNumber({ values, last: last?.[tone] }) : null;
  return { key: 'l', type: 'line', pane: 'price', color: i.color, values, newest };
}

/** Every ON indicator's series values on these bars (recomputed only when the bars or the list change). With `served` (the
 *  shared view's stored 1 / 5 / 15-min) EMA 9 / 21 / 50 and VWAP are the server's; every other line is computed here. */
function compute(
  list: ReadonlyArray<TvcInd>, bars: ReadonlyArray<TvcBar>, tf: TvcTf, served: TvcServed | null = null, last: TvcStored['last'] = null,
): Calc[] {
  const closes = bars.map((b) => b.c);
  const out: Calc[] = [];
  for (const i of list) {
    if (!i.on) continue;
    const label = tvcViewIndLabel(i, served);
    const sent = served ? servedPart(i, served, last, bars.length) : null;
    if (sent) { out.push({ ind: i, parts: [{ ...sent, label }] }); continue; }
    const L = (key: string, pane: Part['pane'], values: (number | null)[], color = i.color, lab = label): Part =>
      ({ key, type: 'line', pane, color, values, label: lab });
    switch (i.kind) {
      case 'ema': out.push({ ind: i, parts: [L('l', 'price', tvcEma(closes, i.len ?? 0))] }); break;
      case 'sma': out.push({ ind: i, parts: [L('l', 'price', tvcSma(closes, i.len ?? 0))] }); break;
      case 'vwap': out.push({ ind: i, parts: [L('l', 'price', tvcVwap(bars, tf))] }); break;
      case 'bb': {
        const b = tvcBb(closes, i.len ?? 0, i.mult ?? 0);
        out.push({ ind: i, parts: [L('mid', 'price', b.mid), L('up', 'price', b.upper, i.color, `${label} up`),
          L('lo', 'price', b.lower, i.color, `${label} lo`)] });
        break;
      }
      case 'rsi': out.push({ ind: i, parts: [L('l', 'rsi', tvcRsi(closes, i.len ?? 0))] }); break;
      case 'macd': {
        const m = tvcMacd(closes, i.fast ?? 0, i.slow ?? 0, i.signal ?? 0);
        out.push({ ind: i, parts: [
          { key: 'h', type: 'hist', pane: 'macd', color: i.color, values: m.hist, label: `${label} hist`,
            colors: m.hist.map((v) => (v != null && v < 0 ? VOL_DOWN : VOL_UP)) },
          L('l', 'macd', m.macd),
          L('s', 'macd', m.signal, TVC_MACD_SIGNAL_COLOR, `${label} signal`),
        ] });
        break;
      }
      case 'vol':
        out.push({ ind: i, parts: [{ key: 'v', type: 'hist', pane: 'vol', color: VOL_UP, label,
          values: bars.map((b) => b.v), colors: bars.map((b) => (b.c >= b.o ? VOL_UP : VOL_DOWN)) }] });
        break;
      default: break;
    }
  }
  return out;
}

const drawable = (pane: Part['pane'], layout: TvcPaneLayout) =>
  (pane !== 'rsi' || layout.rsi !== null) && (pane !== 'macd' || layout.macd !== null);
const marginsOf = (pane: Part['pane'], layout: TvcPaneLayout) =>
  (pane === 'price' ? layout.price : pane === 'vol' ? layout.vol : pane === 'rsi' ? layout.rsi : layout.macd);

export default function TvcChart(p: {
  symbol: string; big?: boolean; visible: boolean; tick?: TvcTick | null; onHouse: () => void;
  levels?: ReadonlyArray<TvcLevel>; vprofile?: TvcVProfile | null;
  /** 📊 2026-12-15: drawn in the toolbar row (TvcToolbar `extra`). Absent → today's DOM. */
  toolbarExtra?: ReactNode;
  /** 🏆 2026-12-18: a LOCKED preset (frame, indicators, marks, first view, no poll). Absent / null → today's chart. */
  preset?: TvcPreset | null;
  /** ⤢ 2026-12-29: the shared expanded view (lib/tvcView.ts). Absent → today's chart. */
  view?: TvcView;
  /** ⤢ 2026-12-29: that view's served supply / demand bands. Read only with `view`; hand over a stable array. */
  zones?: BandSpec[];
}): JSX.Element {
  const preset = p.preset ?? null;
  const view = p.view ?? null;
  const isStored = tvcIsStored(view);
  const stored = view?.stored ?? null;
  /* both store hooks are CALLED on every render (hook order); a preset only stops their values being used */
  const [storeTf, storeSetTf] = useTvcTf();
  const storeInds = useTvcIndicators();
  const presetIndsKey = preset ? JSON.stringify(preset.inds) : '';
  const presetInds = useMemo(
    () => (preset ? { list: preset.inds as TvcInd[], add: NOOP, edit: NOOP, remove: NOOP } : null),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [presetIndsKey],
  );
  const tf: TvcTf = preset ? preset.tf : view ? view.tf : storeTf;
  const setTf = preset ? NOOP : view ? view.setTf : storeSetTf;
  const inds = presetInds ?? view?.inds ?? storeInds;   // 2026-12-30: an alert-opened chart brings its own list (lib/tvcView)
  const draws = useTvcDrawings(p.symbol);
  const warm = inds.list.some((i) => i.on && i.kind !== 'vol' && i.kind !== 'vwap');
  const st = useTvcBars(p.symbol, tf, p.visible && !isStored, warm, preset?.poll === false ? TVC_NO_POLL : undefined);
  /* A frame switch: on the render where `tf` changes the hook still holds the OLD frame's answer — treat it as no answer
   * (no bars) until the new frame's own payload arrives, so that payload gets its first view. */
  const livePl: TvcPayload | null = st.phase === 'ok' && st.p?.tf === tf ? st.p : null;
  const storedPl = stored && stored.words === null && stored.p.state === 'ok' && stored.p.tf === tf ? stored.p : null;
  const pl = isStored ? storedPl : livePl;
  const bars = !pl ? NO_BARS : isStored ? pl.bars : st.bars;
  const barSec = pl?.bar_sec ?? 0;
  const basis = pl?.basis ?? null;

  const [boxH, setBoxH] = useState(0);
  const [hover, setHover] = useState<number | null>(null);
  const [tool, setTool] = useState<TvcTool>('cursor');
  const [anchor, setAnchor] = useState<TvcPoint | null>(null);
  const [rubber, setRubber] = useState<TvcDrawing | null>(null);
  const [selected, setSelected] = useState<string | null>(null);

  const hasRsi = inds.list.some((i) => i.on && i.kind === 'rsi');
  const hasMacd = inds.list.some((i) => i.on && i.kind === 'macd');
  const layout = tvcPaneLayout(hasRsi, hasMacd, boxH);
  const layoutKey = JSON.stringify(layout);

  const times = useMemo(() => bars.map((b) => tvcDisplayTime(b, barSec, tf)), [bars, barSec, tf]);
  const served = tvcServedOf(view);
  const servedLast = stored?.last ?? null;
  const calc = useMemo(() => compute(inds.list, bars, tf, served, servedLast), [inds.list, bars, tf, served, servedLast]);
  const shown = tvcDrawShown(draws.set, basis);
  const stale = tvcDrawStale(draws.set.basis, basis);

  /* ── refs the engine callbacks read (subscribed once per chart) ── */
  const elRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candlesRef = useRef<ISeriesApi<'Candlestick', Time> | null>(null);
  const sessRef = useRef<TvcSessionsPrimitive | null>(null);
  const drawRef = useRef<TvcDrawingsPrimitive | null>(null);
  const lvlRef = useRef<TvcLevelsPrimitive | null>(null);
  const vpRef = useRef<TvcVProfilePrimitive | null>(null);
  const seriesRef = useRef<Map<string, SeriesRec>>(new Map());
  const idxRef = useRef<Map<number, number>>(new Map());
  const barsRef = useRef<TvcBar[]>(bars);
  barsRef.current = bars;
  const plRef = useRef<TvcPayload | null>(pl);
  plRef.current = pl;
  const tfRef = useRef(tf);
  tfRef.current = tf;
  const lastTimeRef = useRef<number | null>(null);
  const drawnKeyRef = useRef<string | null>(null);
  const viewPendingRef = useRef<string | null>(null);   // [C2] the preset's view still owes its one settling pass (key)
  const firstTRef = useRef<number | null>(null);
  const gestureRef = useRef(0);
  const askedAtRef = useRef(-1);
  const noticeRef = useRef<string | null>(st.notice);
  noticeRef.current = st.notice;
  const loadMoreRef = useRef(st.loadMore);
  loadMoreRef.current = st.loadMore;
  const toolRef = useRef<{ tool: TvcTool; anchor: TvcPoint | null }>({ tool, anchor });
  toolRef.current = { tool, anchor };
  const addRef = useRef(draws.add);
  addRef.current = draws.add;
  const basisRef = useRef(basis);
  basisRef.current = basis;

  /* 📊 the served profile (12-07 tvvp) and its room (12-10 tvvp2 §3.2) — read here, above the candles effect. */
  const vp = p.vprofile ?? null;
  const vpRange = useMemo(() => tvcVpRange(vp), [vp]);
  const vpKey = vpRange ? `${vpRange.lo}|${vpRange.hi}` : '';
  const vpRoom = TVC_VP_ROOM && vpRange !== null;
  const roomRef = useRef(false);                                        // room state of the last pass that had a payload
  const waitRef = useRef<{ gap: number; raf: number } | null>(null);   // a first view set with the room; the engine's frame has not run
  const dropWait = () => {
    const w = waitRef.current;
    waitRef.current = null;
    if (w && typeof cancelAnimationFrame === 'function') cancelAnimationFrame(w.raf);
  };
  const holdWait = (gap: number) => {
    if (typeof requestAnimationFrame !== 'function') return;           // no frame clock → never held
    const w = { gap, raf: 0 };
    waitRef.current = w;
    w.raf = requestAnimationFrame(() => { if (waitRef.current === w) waitRef.current = null; });
  };

  /* ── the chart: ONE per mounted component ── */
  useEffect(() => {
    const el = elRef.current;
    if (!el) return undefined;
    const chart = createChart(el, {
      width: el.clientWidth,
      height: el.clientHeight,
      layout: { background: { type: ColorType.Solid, color: 'transparent' }, textColor: GGRC_TEXT, fontSize: 11 },
      grid: { vertLines: { color: GRID }, horzLines: { color: GRID } },
      rightPriceScale: { borderColor: BORDER },
      timeScale: { borderColor: BORDER, timeVisible: true, secondsVisible: false, shiftVisibleRangeOnNewBar: true },
      crosshair: { mode: CrosshairMode.Normal },
      handleScroll: { mouseWheel: !!p.big, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
      handleScale: { mouseWheel: !!p.big, pinch: true, axisPressedMouseMove: true },
      localization: {
        timeFormatter: (time: Time) => {
          const t = typeof time === 'number' ? time : NaN;
          const i = idxRef.current.get(t);
          const b = i === undefined ? null : barsRef.current[i];
          const P = plRef.current;
          if (!b || !P) return Number.isFinite(t) ? new Date(t * 1000).toISOString().slice(11, 16) : '';
          return P.tf === '1D' ? tvcBarRange(b, P.bar_sec, '1D')
            : `${tvcBarRange(b, P.bar_sec, '1D')} ${tvcBarRange(b, P.bar_sec, P.tf)}`;
        },
      },
    });
    const candles = chart.addCandlestickSeries({
      upColor: GGRC_UP, downColor: GGRC_DOWN, borderVisible: false, wickUpColor: GGRC_UP, wickDownColor: GGRC_DOWN,
      priceLineVisible: false,
    });
    const sess = new TvcSessionsPrimitive();
    const drw = new TvcDrawingsPrimitive();
    const lvl = new TvcLevelsPrimitive();
    candles.attachPrimitive(sess);
    candles.attachPrimitive(drw);
    candles.attachPrimitive(lvl);
    const vpp = new TvcVProfilePrimitive();
    candles.attachPrimitive(vpp);
    chartRef.current = chart;
    candlesRef.current = candles;
    sessRef.current = sess;
    drawRef.current = drw;
    lvlRef.current = lvl;
    vpRef.current = vpp;
    seriesRef.current = new Map();
    lastTimeRef.current = null;
    drawnKeyRef.current = null;
    firstTRef.current = null;
    setBoxH(el.clientHeight);

    const pointAt = (param: MouseEventParams<Time>): TvcPoint | null => {
      if (!param.point) return null;
      const price = candles.coordinateToPrice(param.point.y);
      const logical = chart.timeScale().coordinateToLogical(param.point.x);
      if (price == null || logical == null || !Number.isFinite(price)) return null;
      const i = typeof param.time === 'number' ? idxRef.current.get(param.time) : undefined;
      const hit = i === undefined ? undefined : barsRef.current[i];
      const t = hit ? hit.t : tvcTimeOfLogical(barsRef.current, logical, plRef.current?.bar_sec ?? 0);
      return t == null ? null : { t, p: price };
    };

    const onMove = (param: MouseEventParams<Time>) => {
      const t = param.time;
      const i = typeof t === 'number' ? idxRef.current.get(t) : undefined;
      setHover(i === undefined ? null : i);
      const { tool: tl, anchor: a } = toolRef.current;
      if (tl === 'trend' && a) {
        const b = pointAt(param);
        setRubber(b ? { id: 'rubber', kind: 'trend', a, b, color: TVC_DRAW_COLOR } : null);
      }
    };
    const onClick = (param: MouseEventParams<Time>) => {
      const { tool: tl, anchor: a } = toolRef.current;
      if (tl === 'hline') {
        if (!param.point) return;
        const price = candles.coordinateToPrice(param.point.y);
        if (price == null || !Number.isFinite(price)) return;
        addRef.current({ id: newId(), kind: 'hline', p: price, color: TVC_DRAW_COLOR }, basisRef.current);
        setTool('cursor');
        return;
      }
      if (tl === 'trend') {
        const pt = pointAt(param);
        if (!pt) return;
        if (!a) { setAnchor(pt); return; }
        addRef.current({ id: newId(), kind: 'trend', a, b: pt, color: TVC_DRAW_COLOR }, basisRef.current);
        setAnchor(null);
        setRubber(null);
        setTool('cursor');
        return;
      }
      setSelected(typeof param.hoveredObjectId === 'string' ? param.hoveredObjectId : null);
    };
    /* Scroll-back [C8]: only after his first gesture on THIS chart; the first draw never asks for a page. */
    const onRange = (range: LogicalRange | null) => {
      if (!range || gestureRef.current === 0) return;
      const info = candles.barsInLogicalRange(range);
      if (!info || !(info.barsBefore < TVC_HISTORY_TRIGGER_BARS)) return;
      // a page that did not line up waits for his NEXT gesture (no retry loop)
      if (noticeRef.current === TVC_WORDS.historyWait && askedAtRef.current === gestureRef.current) return;
      askedAtRef.current = gestureRef.current;
      loadMoreRef.current();
    };
    const onGesture = () => { gestureRef.current += 1; };

    chart.subscribeCrosshairMove(onMove);
    chart.subscribeClick(onClick);
    chart.timeScale().subscribeVisibleLogicalRangeChange(onRange);
    el.addEventListener('pointerdown', onGesture, true);
    el.addEventListener('wheel', onGesture, { capture: true, passive: true });
    el.addEventListener('touchstart', onGesture, { capture: true, passive: true });
    const ro = typeof ResizeObserver === 'function'
      ? new ResizeObserver(() => {
        chart.applyOptions({ width: el.clientWidth, height: el.clientHeight });
        setBoxH(el.clientHeight);
      })
      : null;
    ro?.observe(el);

    return () => {
      chart.unsubscribeCrosshairMove(onMove);
      chart.unsubscribeClick(onClick);
      chart.timeScale().unsubscribeVisibleLogicalRangeChange(onRange);
      el.removeEventListener('pointerdown', onGesture, true);
      el.removeEventListener('wheel', onGesture, true);
      el.removeEventListener('touchstart', onGesture, true);
      ro?.disconnect();
      chart.remove();
      chartRef.current = null;
      candlesRef.current = null;
      sessRef.current = null;
      drawRef.current = null;
      lvlRef.current = null;
      vpRef.current = null;
      seriesRef.current = new Map();
      dropWait();
      roomRef.current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /* ── price precision [C3]: the runner chart's rule (GgRunChart.tsx:290) on the last close — re-applied only when the
   *    precision changes, never per tick or per render. No bars → ggrcPrecision(null) = 2 decimals, the engine's own. ── */
  const lastClose = bars.length ? bars[bars.length - 1].c : null;
  const prec = ggrcPrecision(lastClose);
  /* [axis 12-19] the 🏆 preset only: the same precision, a price below 0 labelled blank (the volume band's rows under a
   *  big winner's low); margins, autoscale and marks are today's. Without a preset: today's priceFormat exactly. */
  const hasPreset = !!preset;
  useEffect(() => {
    candlesRef.current?.applyOptions({
      priceFormat: hasPreset ? tvcPresetPriceFormat(prec) : { type: 'price', precision: prec.precision, minMove: prec.minMove },
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prec.precision, hasPreset]);

  /* ── wheel: a board tile lets the page scroll; ⤢ zooms ── */
  useEffect(() => {
    chartRef.current?.applyOptions({
      handleScroll: { mouseWheel: !!p.big, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
      handleScale: { mouseWheel: !!p.big, pinch: true, axisPressedMouseMove: true },
    });
  }, [p.big]);

  /* ── a frame / symbol change: a fresh first view; tools disarmed ── */
  useEffect(() => {
    setTool('cursor');
    setAnchor(null);
    setRubber(null);
    setSelected(null);
    setHover(null);
  }, [p.symbol, tf]);

  /* ── candles: setData on every new bar list; the range is the first view, kept, or moved by a prepend ── */
  useEffect(() => {
    const chart = chartRef.current, candles = candlesRef.current;
    if (!chart || !candles) return;
    const key = `${p.symbol}|${tf}`;
    if (!pl) {
      // another frame's candles must not sit under this frame's Loading words; the key stays undrawn → first view later
      if (drawnKeyRef.current !== null && drawnKeyRef.current !== key) {
        candles.setData([]);
        idxRef.current = new Map();
        lastTimeRef.current = null;
        firstTRef.current = null;
        drawnKeyRef.current = null;
      }
      return;
    }
    const ts = chart.timeScale();
    const firstDraw = drawnKeyRef.current !== key;
    const prevFirst = firstTRef.current;
    const before = firstDraw ? null : ts.getVisibleLogicalRange();
    /* 📊 12-10 [tvvp2]: the right gap of this pass — the lib's one chooser (room / first view / held wait / live span). */
    const roomFlip = !firstDraw && roomRef.current !== vpRoom;
    roomRef.current = vpRoom;                 // EVERY pass that has a payload, the no-bars pass too [C6a]
    const dropped = !firstDraw && prevFirst !== null && bars.length > 0 && bars[0].t > prevFirst;   // a reset dropped the scroll-back
    const fresh = firstDraw || dropped || roomFlip || (vpRoom && prevFirst === null);
    /* [C2] the preset's view (null without a preset → the served view_bars, today's path) */
    const pv = preset ? tvcPresetView(bars, preset.viewFrom, pl.view_bars, pl.has_more) : null;
    const viewBars = pv ? pv.viewBars : pl.view_bars;
    const gap = tvcVpPassGap({
      served: pl.right_gap_bars, room: vpRoom, fresh,
      zeroGap: tvcInitialRange(bars.length, viewBars, 0),
      waiting: waitRef.current ? waitRef.current.gap : null,
      visible: before ? { from: before.from, to: before.to } : null,
    });
    chart.applyOptions({
      timeScale: {
        timeVisible: tf !== '1D', secondsVisible: false, rightOffset: gap, shiftVisibleRangeOnNewBar: true,
        lockVisibleTimeRangeOnResize: vpRoom,
      },
    });
    candles.setData(bars.map((b, i) => ({ time: times[i] as Time, open: b.o, high: b.h, low: b.l, close: b.c })) as CandlestickData<Time>[]);
    lastTimeRef.current = times.length ? times[times.length - 1] : null;
    idxRef.current = new Map(times.map((t, i) => [t, i]));
    firstTRef.current = bars.length ? bars[0].t : null;
    if (!bars.length) { drawnKeyRef.current = key; return; }
    const prepended = !firstDraw && st.added > 0 && prevFirst !== null && bars[0].t < prevFirst;
    if (fresh) {
      const r = tvcInitialRange(bars.length, viewBars, gap);
      if (r) ts.setVisibleLogicalRange({ from: r.from as Logical, to: r.to as Logical });
      dropWait();
      if (r && vpRoom) holdWait(gap);        // [C2] held until the engine's next frame
      viewPendingRef.current = pv && !pv.settled ? key : null;
    } else if (viewPendingRef.current === key && pv && (pv.settled || prepended)) {
      // [C2 big winners] the ONE settling pass: the warm page prepended / the bars reach the date / no older bar
      const r = tvcInitialRange(bars.length, viewBars, gap);
      if (r) ts.setVisibleLogicalRange({ from: r.from as Logical, to: r.to as Logical });
      viewPendingRef.current = null;
    } else if (prepended) {
      const k = tvcKeepRange(before ? { from: before.from, to: before.to } : null, st.added);
      if (k) ts.setVisibleLogicalRange({ from: k.from as Logical, to: k.to as Logical });
    }
    drawnKeyRef.current = key;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bars, pl, times, vpRoom]);

  /* ── 🏆 the preset's marks (only with a preset — without one setMarkers is never called) ── */
  const marksKey = preset ? JSON.stringify(preset.marks ?? []) : '';
  useEffect(() => {
    const candles = candlesRef.current;
    if (!candles || !preset) return;
    candles.setMarkers(tvcMarkers(bars, preset.marks) as SeriesMarker<Time>[]);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bars, times, marksKey]);

  /* ── indicators: series created / removed as the list changes; an edit updates in place ── */
  useEffect(() => {
    const chart = chartRef.current, candles = candlesRef.current;
    if (!chart || !candles) return;
    candles.priceScale().applyOptions({ scaleMargins: layout.price });
    const want = new Set<string>();
    for (const c of calc) {
      for (const part of c.parts) {
        if (!drawable(part.pane, layout)) continue;
        const k = `${c.ind.id}:${part.key}`;
        want.add(k);
        let rec = seriesRef.current.get(k);
        if (!rec || rec.type !== part.type) {
          if (rec) chart.removeSeries(rec.s);
          if (part.type === 'line') {
            const s = chart.addLineSeries({
              color: part.color, lineWidth: 1, priceScaleId: SCALE[part.pane], ...LINE_FLAGS,
              ...(part.pane === 'rsi' ? { autoscaleInfoProvider: () => ({ priceRange: { ...TVC_RSI_RANGE } }) } : {}),
            });
            if (part.pane === 'rsi') {
              for (const v of TVC_RSI_LINES) {
                s.createPriceLine({ price: v, color: BAND_COLOR, lineWidth: 1, lineStyle: 2, axisLabelVisible: false, title: '' });
              }
            }
            rec = { type: 'line', s, color: part.color };
          } else {
            const s = chart.addHistogramSeries({
              color: part.color, priceScaleId: SCALE[part.pane], priceLineVisible: false, lastValueVisible: false,
              ...(part.pane === 'vol' ? { priceFormat: { type: 'volume' as const } } : {}),
            });
            rec = { type: 'hist', s, color: part.color };
          }
          seriesRef.current.set(k, rec);
        } else if (rec.color !== part.color) {
          rec.s.applyOptions({ color: part.color });
          rec.color = part.color;
        }
        const m = marginsOf(part.pane, layout);
        if (m) rec.s.priceScale().applyOptions({ scaleMargins: m });
        if (part.type === 'line') {
          (rec.s as ISeriesApi<'Line', Time>).setData(tvcLinePoints(times, part.values) as (LineData<Time> | WhitespaceData<Time>)[]);
        } else {
          const n = Math.min(times.length, part.values.length);
          const pts: (HistogramData<Time> | WhitespaceData<Time>)[] = [];
          for (let i = 0; i < n; i += 1) {
            const v = part.values[i];
            pts.push(v != null && Number.isFinite(v)
              ? { time: times[i] as Time, value: v, color: part.colors?.[i] ?? part.color }
              : { time: times[i] as Time });
          }
          (rec.s as ISeriesApi<'Histogram', Time>).setData(pts);
        }
      }
    }
    for (const [k, rec] of Array.from(seriesRef.current.entries())) {
      if (want.has(k)) continue;
      chart.removeSeries(rec.s);
      seriesRef.current.delete(k);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [calc, times, layoutKey]);

  /* ── the primitives ── */
  useEffect(() => {
    sessRef.current?.setData({ bars, times, rollHour: pl?.roll_hour ?? 0, splits: pl?.splits ?? [], cuts: layout.cuts, daily: pl?.tf === '1D' });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bars, times, pl, layoutKey]);
  const shownKey = JSON.stringify(shown);
  useEffect(() => {
    drawRef.current?.setData({ items: shown, selected, rubber, bars, barSec, times });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shownKey, selected, rubber, bars, barSec, times]);

  /* ── [relayed] the card's served entry / trigger and stop lines: the primitive draws them inside the price region; the
   *    scale rule is the lib's (tvcLevelAutoscale decides range AND margins). A fresh closure per change so the engine
   *    re-reads the scale. Never sets autoScale. ── */
  const levels = p.levels ?? NO_LEVELS;
  const levelsKey = JSON.stringify(levels);
  const priceBottom = layout.price.bottom;
  /* 📊 12-07 [tvvp]: the served profile's range is folded in FIRST (stretch to fit, House barDomain(bars + vp bar, …,
   *    lines)), so the levels' nearness guard sees the stretched range. No profile → tvcVpAutoscale hands base back.
   *    (vp / vpRange / vpKey are read above the candles effect — 12-10 tvvp2.) */
  useEffect(() => {
    const candles = candlesRef.current, prim = lvlRef.current;
    if (!candles || !prim) return;
    const lv = levels;
    const r = vpRange;
    prim.setData({ levels: lv, priceBottom });
    candles.applyOptions({
      autoscaleInfoProvider: (orig: () => AutoscaleInfo | null) => tvcLevelAutoscale(tvcVpAutoscale(orig(), r), lv) as AutoscaleInfo | null,
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [levelsKey, vpKey, priceBottom]);
  /* 📊 12-07 [tvvp]: the primitive gets the block by object identity — a board re-render hands the SAME parsed object. */
  useEffect(() => {
    vpRef.current?.setData({ vprofile: vp, priceBottom });
  }, [vp, priceBottom]);

  /* ── ⤢ 2026-12-29: the shared view's served zones and 🔑 lines, one tick for both. Neither carries an autoscale, so a far
   *    one never moves the price scale. Only with `view`. ── */
  const hasView = !!view;
  const zonesRef = useRef<TvcZonesPrimitive | null>(null);
  useEffect(() => {
    const candles = candlesRef.current;
    if (!candles || !hasView) return undefined;
    const prim = new TvcZonesPrimitive();
    candles.attachPrimitive(prim);
    zonesRef.current = prim;
    return () => {
      zonesRef.current = null;
      if (candlesRef.current === candles) candles.detachPrimitive(prim);   // unmounted: the chart is gone already
    };
  }, [hasView]);
  const zones = view?.zonesOn ? p.zones ?? NO_ZONES : NO_ZONES;
  useEffect(() => { zonesRef.current?.setZones(zones, priceBottom); }, [zones, priceBottom, hasView]);
  const keyLines = view?.zonesOn ? tvcKeyLinesOf(view.daily) : [];
  const keyLinesKey = JSON.stringify(keyLines);
  useEffect(() => {
    const candles = candlesRef.current;
    if (!candles || !keyLines.length) return undefined;
    const made = keyLines.map((l) => candles.createPriceLine({
      price: l.price, title: l.label, color: l.color, lineWidth: 1, lineStyle: l.dashed ? 2 : 0, axisLabelVisible: true,
    }));
    return () => { if (candlesRef.current === candles) for (const l of made) candles.removePriceLine(l); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [keyLinesKey]);

  /* ── live [C3]: the tile's print → the forming candle, price only; null → no engine call. Stored bars take no print. ── */
  useEffect(() => {
    const candles = candlesRef.current, P = plRef.current;
    if (!candles || !P || !p.tick || isStored) return;
    const b = tvcApplyTick(barsRef.current, p.tick, P.bar_sec, tfRef.current, P.tick_until);
    if (!b) return;
    const time = tvcDisplayTime(b, P.bar_sec, tfRef.current);
    if (lastTimeRef.current !== null && time < lastTimeRef.current) return;     // never a time behind the last one set
    candles.update({ time: time as Time, open: b.o, high: b.h, low: b.l, close: b.c });
    lastTimeRef.current = time;
  }, [p.tick]);

  /* ── an armed tool: Escape (document, CAPTURE, stopped) disarms it and never reaches ⤢ ── */
  useEffect(() => {
    if (tool === 'cursor') return undefined;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      e.stopPropagation();
      e.preventDefault();
      setTool('cursor');
      setAnchor(null);
      setRubber(null);
    };
    document.addEventListener('keydown', onKey, true);
    return () => document.removeEventListener('keydown', onKey, true);
  }, [tool]);

  const onKeyDown = (e: ReactKeyboardEvent<HTMLDivElement>) => {
    if ((e.key === 'Delete' || e.key === 'Backspace') && selected && !editable(e.target)) {
      e.preventDefault();
      e.stopPropagation();
      draws.remove(selected);
      setSelected(null);
    }
  };

  /* ── the readout: the hovered bar (the last bar when not hovering) + the ON indicators' values there ── */
  const at = hover !== null && hover < bars.length ? hover : bars.length - 1;
  const bar = at >= 0 ? bars[at] : null;
  const frames = pl?.frames ?? stored?.p.frames;     // a stored frame with words still offers the others
  const tfLabel = frames?.find((f) => f.key === tf)?.label ?? tf;
  const line1 = pl && bar ? `${p.symbol} · ${tfLabel} · ${tvcReadout(bar, pl, !!pl.forming && at === bars.length - 1)}` : null;
  const newest = at === bars.length - 1;
  const line2 = bar ? calc.filter((c) => c.ind.kind !== 'vol').map((c) => ({
    id: c.ind.id, color: c.ind.color,
    text: `${tvcViewIndLabel(c.ind, served)} ${c.parts.map((x) => fmt(newest ? x.newest ?? x.values[at] : x.values[at])).join(' / ')}`,
  })) : [];

  const vpLegend = view && pl && vp && vpRange ? expandProfileLegend(vp) : null;      // only beside a profile that is drawn
  const notes = view ? [...(pl?.notes ?? []), ...view.notes] : pl?.notes ?? [];
  const clock = isStored && tf === '1D' ? '' : ' ET';                     // a stored daily stamp is a date, not a clock
  const chipTitle = [...notes.map((n) => n.text), [pl?.source, pl?.as_of_et ? `${pl.as_of_et}${clock}` : null].filter(Boolean).join(' · ')]
    .filter(Boolean).join('\n');

  let msg: { text: string; retry: boolean; house: boolean } | null = null;
  if (isStored) {
    if (!pl) msg = { text: stored?.words ?? TVC_WORDS.loading, retry: !!stored?.words && !!stored.retry, house: false };
  } else if (st.phase === 'idle' || st.phase === 'loading') msg = { text: TVC_WORDS.loading, retry: false, house: false };
  else if (st.phase === 'text') msg = { text: st.text ?? TVC_WORDS.failed, retry: st.canRetry, house: true };

  return (
    <div className={`tvc-chart${p.big ? ' tvc-chart--big' : ''}`} data-testid={`tvc-chart-${p.symbol}`}>
      <TvcToolbar
        tf={tf} frames={frames} onTf={setTf} extra={p.toolbarExtra} locked={!!preset} view={view ?? undefined}
        inds={inds} subHidden={layout.hidden}
        tool={tool} onTool={(t) => { setTool(t); setAnchor(null); setRubber(null); }}
        selected={selected} onDeleteSelected={() => { if (selected) { draws.remove(selected); setSelected(null); } }}
        drawCount={shown.length} staleCount={stale ? draws.set.items.length : 0} onClear={() => draws.clear(basis)}
      />
      {notes.length > 0 && (
        <span className="tvc-notes-chip" data-testid="tvc-notes-chip" title={chipTitle}>
          {notes.some((n) => n.kind.startsWith('split')) ? '🔀' : '⚠️'}
        </span>
      )}
      {p.big && notes.length > 0 && (
        <ul className="tvc-notes" data-testid="tvc-notes">
          {notes.map((n, i) => <li key={`${n.kind}-${i}`} data-kind={n.kind}>{n.text}</li>)}
        </ul>
      )}
      {vpLegend && (
        <div className="expand-vp-legend" role="note" data-testid="expand-vp-legend">
          <p>{vpLegend.what}</p>
          <p>{vpLegend.facts.map((f) => <span key={f.key} data-testid={`expand-vp-${f.key}`}>{f.text}</span>)}</p>
        </div>
      )}
      {st.notice && <div className="tvc-notice" role="status" data-testid="tvc-notice">{st.notice}</div>}
      <div className="tvc-stage">
        <div ref={elRef} className="tvc-canvas" tabIndex={0} data-testid={`tvc-canvas-${p.symbol}`} onKeyDown={onKeyDown}
             data-tool={tool} />
        {line1 && (
          <div className="tvc-readout" data-testid="tvc-readout">
            <div className="tvc-readout-1">{line1}</div>
            {line2.length > 0 && (
              <div className="tvc-readout-2">
                {line2.map((r) => <span key={r.id} style={{ color: r.color }}>{r.text}</span>)}
              </div>
            )}
            <DailyRangeReadout />
          </div>
        )}
        {msg && (
          <div className="tvc-msg" role="status" data-testid="tvc-msg">
            <span>{msg.text}</span>
            {msg.retry && (
              <button type="button" className="tvc-btn" data-testid="tvc-retry" onClick={() => (isStored ? stored?.retry?.() : st.reload())}>{TVC_WORDS.retry}</button>
            )}
            {msg.house && !preset && !view && (
              <button type="button" className="tvc-btn" data-testid="tvc-msg-house" title={TVC_WORDS.houseCardTitle}
                      onClick={() => p.onHouse()}>{TVC_WORDS.houseCard}</button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
