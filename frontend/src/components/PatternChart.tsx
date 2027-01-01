/* PatternChart — one study tile: daily candles with the geometry that made
 * this chart qualify drawn on top of it.
 *
 * Ajay 2026-08-15: "I need just maps that you are pulling show."
 *
 * Hand-rolled SVG rather than lightweight-charts, for three reasons: a 24-tile
 * grid would mean 24 chart engines and 24 ResizeObservers; v4 has no filled
 * box primitive, so supply/demand bands would need a custom ISeriesPrimitive
 * the app has never written; and every number drawn here comes from pure,
 * tested functions in lib/chartMaps.ts, which a canvas engine hides.
 *
 * All geometry lives in lib/chartMaps.ts. This file only draws.
 */
import { Fragment, memo, useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  bandAt, barDomain, barIndexAt, barWidth, clipBands, curveLabels, dropCollidingTicks,
  EMA_BOLD, EMA_BOLD_CANDLE_BODY, EMA_BOLD_CANDLE_OPACITY, EMA_BOLD_DIAMOND_R, EMA_LINE_W, CURVE_FILL_OPACITY,
  ONE_MIN_CANDLE_DN, ONE_MIN_CANDLE_UP, ONE_MIN_EXT_OPACITY, ONE_MIN_WICK_PX, oneMinBodyWidth, oneMinDpr, VWAP_LINE_W, boldNowLines, gutterWidth, hoverLines, hoverTipWidth, lineColor, lineLabels, markerIndex, nearestAxisBar, offDomainBands, priceAt,
  timeTicks, dropCrowdedFirstTick, tickLabelX,
  priceTicks, pxText, shortVol, themeLabel, toneColor, tooltipPos, xFor, yFor,
  type CmAxis, type CmBadge, type CmBand, type CmCurve, type CmLine, type CmMarker, type CmStat, type CmTile,
} from '../lib/chartMaps';
import {
  cardLadder, FOLD_GROUPS, FOLD_LABEL, planLineKey, type FoldItem, type OuterChip,
} from '../lib/cardLadder';
import { EMA_DRAW_ORDER, isEmaTone, type EmaTone } from '../lib/emaTrio';   // 2026-12-28: the EMA 9 / 21 / 50 trio
import { sanitizeSourceQuery, withSource } from '../lib/navSource';
import { openYahoo, yahooTitle, YAHOO_LABEL } from '../lib/yahooLink';
import { openTvChart, tvLinkTestId, tvTfFromHref, tvTitle, TV_LABEL } from '../lib/tvChart';
import { openViewTestId, openViewTitle, SEPA_LINK_LABEL, sepaLinkTestId, sepaLinkTitle } from '../lib/cardLinks';
import { SignalWatchButton } from './SignalWatchButton';
import { SymbolLink } from './SymbolLink';
import { GgWatchButton } from './GgWatchButton';
import { ExpandButton } from './ExpandButton';
import { GrowthChip } from './GrowthChip';
import { PromoOriginChip } from './PromoOriginChip';
import { ShortInterestChip } from './ShortInterestChip';
import { AnalystTargetChip } from './AnalystTargetChip';
import { NewsOvernightChip } from './NewsOvernightChip';
import { ExplosiveChip } from './ExplosiveChip';
import { BandStructureChip } from './BandStructureChip';
import type { BandStructureStudy } from '../lib/bandStructure';
import { EnterableChip } from './EnterableChip';
import { EmaBlinkDot, EmaBlinkLine } from './EmaBlink';
import { MomentumBurstChip } from './MomentumBurstChip';
import { isBurst, type BurstRead } from '../lib/momentumBurst';
import { clipStrip, keyPadStrip, padStrip, padTitle } from '../lib/zonePad';
import type { ExplosiveStudy } from '../lib/bounceRoom';
import { AmdRaidsChip } from './AmdRaidsChip';
import {
  amdRaidMarks, occupiedFromMarkers, RAID_R, sanitizeAmdRaids,
} from '../lib/amdRaids';
import {
  VOLUME_SMA_COLOR, VOLUME_SMA_LEN, paneVolumeAverage, volumeColor, volumePaneLayout, volumeSmaTitle,
} from '../lib/volumePane';
import type { ServedVolAvg } from '../lib/volumePane';
import { ggwVpPriceRange, type GgwVProfile } from '../lib/ggwVProfile';
import { GgwVolumeProfile } from './GgwVolumeProfile';
import {
  ELLIPSE_LABEL_FS, ellipseGeom, ellipseStroke, ellipseTitle, ellipseTone,
} from '../lib/ggEllipses';
import { VIDEO_LOOK_EMA50_W, VIDEO_PANEL_STYLE, videoLayers } from '../lib/videoLook';
import { GGW_NIGHT_FLAG } from '../lib/ggwNight';   // 🌙 2026-12-06 (spec overnight §3.4)
import type { DepthHeatInput } from '../lib/depthHeat';
import { DepthHeatLayer } from './DepthHeatLayer';
import {
  breakoutAt, DM_BREAKOUT_COLOR, DM_BREAKOUT_KIND, DM_EVENT_KIND, DM_NOTE_FS, DM_NOTE_GAP, DM_NOTE_LEADER,
  DM_NOTE_LINE_H, DM_NOTE_X_PAD, DM_SURGE_COLOR, DM_SURGE_KIND, eventAt, eventTitle, layoutDmNotes, parseDmSurges, runAt, surgeTitle,
  type DmNoteOut, type DmSurgeRun,
} from '../lib/dmSurges';   // 📝 2026-12-20 (spec dm_surge §3.6): the DM tab's surge / breakout notes

const VIEW_W = 620;
/** The viewBox width every PatternChart draws at by default (👀 Gajjala's Watch sizes a fitted chart's viewBox to its box,
 *  `viewW`). */
export const PATTERN_CHART_VIEW_W = VIEW_W;
const PAD_Y = 10;
const LABEL_FS = 9.5;

/** 👀 emaStyle="bold" (2026-11-15 fix #2): the right-edge '9 EMA' / '21 EMA' price labels (and their pointers) take the
 *  EMA_BOLD colours of the lines they name — a gold 9 line is never captioned in blue, a violet 21 never in amber.
 *  A label is the EMA's only when BOTH its text (curveLabels' own `${label} ${value}`) and its colour (toneColor of
 *  that tone) match. Without the prop the labels are returned untouched (the same array: byte-identical renders). */
export function boldEmaLabels<T extends { text: string; color: string }>(
  labels: T[], curves: CmCurve[] | undefined, emaStyle: 'bold' | undefined,
): T[] {
  if (emaStyle !== 'bold') return labels;
  const tones = new Map<string, EmaTone>();
  for (const l of curveLabels((curves || []).filter((c) => isEmaTone(c.tone)))) {
    tones.set(l.label, l.tone as EmaTone);
  }
  if (!tones.size) return labels;
  return labels.map((l) => {
    const tone = tones.get(l.text);
    return tone && l.color === toneColor(tone) ? { ...l, color: EMA_BOLD[tone].color } : l;
  });
}

const BAND_FILL: Record<string, string> = {
  base: 'var(--positive, #22c55e)',
  demand: 'var(--positive, #22c55e)',
  supply: 'var(--negative, #ef4444)',
  // Neither a floor nor a lid — the 0DTE gamma walls bracket a RANGE, and
  // painting it green or red would give it a direction it does not have.
  neutral: 'var(--text-muted, #94a3b8)',
  // Smart-Money overlays (2026-08-29). Deliberately NOT the same green/red
  // as the swing bands: a fair value gap is an imbalance and an order block
  // is a footprint, and painting them in the support/overhead colours would
  // claim they are the same kind of evidence.
  fvg_demand: 'var(--info, #38bdf8)',
  fvg_supply: 'var(--warn, #e8a33d)',
  order_block: 'var(--accent, #a78bfa)',
  // The AMD accumulation base (2026-09-12). Without it the band fell to
  // the muted grey default and read as a 0DTE range.
  amd_accumulation: 'var(--cm-violet, #8b5cf6)',
  // The demand BOARD's own band on the per-ticker views (2026-09-14): the
  // same green/red as the swing bands because it IS support/overhead — but
  // drawn as a dashed OUTLINE (see isOutline) so it reads as "the band the
  // alert would name" laid over the finer levels, not as one more fill.
  board_demand: 'var(--positive, #22c55e)',
  board_supply: 'var(--negative, #ef4444)',
  // 🧪 The Gajjala entry zone (2026-11-08): stop → trigger on a forming
  // 1-minute / Audited setup. The 🚩 board's gold (gajjala.css), because it
  // is a RISK band — neither support (green) nor overhead (red).
  gg_entry: 'var(--gold, #c9a227)',
};

/** A plan line's dash. `buy` and 🔑 `key` are the only SOLID lines, so a key
 *  level stays easy to tell apart; 🔑 `key_broken` (through it now, or closed
 *  through it today) is a short 3,3 dash; everything else keeps 5,4. */
const lineDash = (tone: string): string | undefined =>
  tone === 'buy' || tone === 'key' ? undefined
    : tone === 'key_broken' ? '3,3'
      : tone === 'ownstop' ? '2,3' : '5,4';

/** 🟩 2026-11-23 the glass look of a `ctx` daily-zone band (his "subtle green glassy"): gradient stop opacities and the
 *  two edge opacities. Look values, MINE — not a rule. */
export const GLASS_TOP_OPACITY = 0.24;
export const GLASS_BOTTOM_OPACITY = 0.06;
export const GLASS_EDGE_TOP = 0.55;
export const GLASS_EDGE_BOTTOM = 0.28;

/** 🌙 2026-12-06 (spec overnight §3.4): the tinted band of the served overnight shade (`kind === 'night'`, 20:00–04:00 ET
 *  on 👀 Gajjala's Watch). Look values, MINE — not a rule. The pre / ah / default shade keeps `var(--ink)` at 0.06. */
export const PC_NIGHT_FILL = 'var(--accent-night, #6f7bd9)';
export const PC_NIGHT_OPACITY = 0.13;

/** Board bands are outlines, never fills — one look, one meaning. */
const isOutline = (kind: string) => kind === 'board_demand' || kind === 'board_supply';

const BAND_NAME: Record<string, string> = {
  base: 'Base', demand: 'Support', supply: 'Overhead', neutral: 'Range',
  fvg_demand: 'Fair value gap', fvg_supply: 'Fair value gap',
  order_block: 'Order block',
  board_demand: 'Board demand', board_supply: 'Board overhead',
  gg_entry: 'Entry zone',
};

/** 📐 [C6] (2026-11-23) The ONE text of a band — its `<title>` AND the hover chip. A `ctx` band with a served `label`
 *  prints the label VERBATIM (it already names its range in the house formatter; no second, clipped, 2-dp range);
 *  every other band prints exactly what it printed before. */
export function bandText(b: CmBand): string {
  if (b.ctx && typeof b.label === 'string' && b.label) return b.label;
  return `${b.label || BAND_NAME[b.kind] || b.kind} ` + `${b.lo.toFixed(2)}–${b.hi.toFixed(2)}`;
}

/** 📐 The quiet gutter tone of a drawn `ctx` band, by kind; null = no gutter word for that kind. */
const ctxGutterTone = (kind: string): 'zone_demand' | 'zone_supply' | null =>
  kind === 'board_demand' || kind === 'demand' ? 'zone_demand'
    : kind === 'board_supply' || kind === 'supply' ? 'zone_supply' : null;

/** 📐 2026-12-25 (SEPA Short Term rule charts, Ajay: "I am hoping our app charts can also show this detailed"): an OPT-IN
 *  layer of dated shapes, all by bar index into `tile.bars`. It holds no strategy, length or rule — the caller passes
 *  what its server served. Absent → every render is byte-identical (SstRuleChart.test.tsx pins it).
 *  - `hollow`: bars drawn hollow (an unfinished week or month — never a signal).
 *  - `spans`: a dated box (`base`, with lo/hi when served), a full-height column (`window`), or a thin top strip.
 *  - `segs`: a level from bar i0 to bar i1 with no gutter label (an earlier pivot).
 *  - `marks`: a glyph on a bar, above or below it (▲ △ ✕ ○ ■ or a short text).
 *  - `barLabels`: a short text over a bar (a week's or month's range).
 *  - `colors`: a stroke colour per curve LABEL, used for the curve and its right-edge label.
 *  - `aria`: the svg's label (default "SYM daily chart, N bars"). */
export type PcSpan = {
  i0: number; i1: number; kind: 'base' | 'window' | 'strip'; lo?: number | null; hi?: number | null;
  label?: string; color?: string; title?: string;
};
export type PcSeg = { i0: number; i1: number; price: number; color: string; dash?: string; title?: string };
export type PcMarkShape = 'up' | 'up_old' | 'x' | 'lost' | 'stop' | 'text';
export type PcMark = { i: number; shape: PcMarkShape; text?: string; title: string; place: 'above' | 'below'; color?: string };
export type PcOverlay = {
  hollow?: ReadonlyArray<number>;
  spans?: ReadonlyArray<PcSpan>;
  segs?: ReadonlyArray<PcSeg>;
  marks?: ReadonlyArray<PcMark>;
  barLabels?: ReadonlyArray<{ i: number; text: string }>;
  colors?: Readonly<Record<string, string>>;
  aria?: string;
};
/** The look of the opt-in shapes. Look values, MINE — not a rule. */
export const PC_SPAN_BASE_OPACITY = 0.09;
export const PC_SPAN_WINDOW_OPACITY = 0.13;
export const PC_MARK_STEP = 9;
const PC_MARK_COLOR: Record<PcMarkShape, string> = {
  up: 'var(--positive, #22c55e)', up_old: 'var(--text-muted, #94a3b8)', x: 'var(--negative, #ef4444)',
  lost: 'var(--negative, #ef4444)', stop: 'var(--negative, #ef4444)', text: 'var(--text-muted, #94a3b8)',
};

export const PatternChart = memo(function PatternChart(
  { tile, height = 190, viewW, study, bandStudy, burst, outerChips, expandAll, chartOnly, emaStyle, axis: timeAxis, onOpenView, look, candleLook, volAvg, barMin, depthHeat, overlay, dropCrowdedTick, expandTf, onHoverBar }: {
    tile: CmTile; height?: number;
    /** 👀 The viewBox width (default PATTERN_CHART_VIEW_W). Gajjala's Watch passes its box's width / GGW_TEXT_SCALE so a
     *  full-width chart keeps its text and markers at their size (2026-11-16: "All the charts are shrinked too much"). */
    viewW?: number;
    /** 🧨 The board's served explosive verdict, for the chip's tooltip —
     *  the number never lives in this file (board.explosive_study). */
    study?: ExplosiveStudy | null;
    /** 🪜 The board's served band-structure verdict, for the chip's tooltip —
     *  the status never lives in this file (board.band_structure_study). */
    bandStudy?: BandStructureStudy | null;
    /** ⚡ The served momentum-burst read, passed ONLY while the Chart Maps
     *  checkbox is ticked (null otherwise), so the badge and the pin can never
     *  disagree. Prop-fed; nothing is computed here. */
    burst?: BurstRead | null;
    /** 📋 The chips the WRAPPER already prints beside this tile (the Support
     *  head, the POTUS head, the 9 EMA strip). The tile skips exactly these,
     *  so one card never shows the same chip twice. */
    outerChips?: ReadonlyArray<OuterChip>;
    /** ⊞ The page's "Expand all" answer for every card's ▸ more. A card he
     *  opens or closes by hand keeps his choice until ⊞ is pressed again. */
    expandAll?: boolean;
    /** 👀 Gajjala's Watch (2026-11-15; Ajay: "Not the SEPA"): the chart alone — no SEPA link, no head, no rungs, no
     *  footer, no ▸ more. The svg, the hover crosshair and the markers stay. Default false = every card as before. */
    chartOnly?: boolean;
    /** 👀 'bold' (Ajay: "a brighter and thicker 21 EMA and 9 EMA"): the ema9 / ema21 curves in EMA_BOLD (the replay's
     *  yellow / purple, 2 px, non-scaling) drawn OVER the candles, 21 then 9, and the 9 / 21 cross diamonds drawn after
     *  them. Default = the curves under the candles in toneColor, as before. */
    emaStyle?: 'bold';
    /** 👀 A served time axis (Ajay: "from 4 AM … and also the right side with gaps"): bar i sits at slot axis.x[i] of
     *  axis.slots, the served shade replaces the extended-hours runs, the served ticks replace the date ticks, slots
     *  right of the last bar stay empty, and candle bodies keep their true width (no 1.4 floor — thin 1-min bars, as in
     *  the replay). Default = one slot per bar, as before. */
    axis?: CmAxis | null;
    /** 🚩 Gajjala cards (2026-11-16, spec ggcard3 §3.5; Ajay: "when I click on a card from any of the Gajjala I would like
     *  us to open the 3 chart extension like in the Watch list... Also put a SEPA page link for it separaetely on the
     *  card"): the card body opens the ⤢ view for this symbol and the stock page moves to a "SEPA page" link in the
     *  action row. A FUNCTION of the symbol so ONE stable (useCallback) reference serves every card — this component is
     *  memo'd. Default (absent) = the whole card is the SEPA link, as before. chartOnly ignores it. */
    onOpenView?: (symbol: string) => void;
    /** ⤢ 2026-12-29: the frame the BOARD drew this card on, for a board whose served link carries no `tf` (Supply / Demand,
     *  Session, EMA Frames). Only the ⤢ button reads it, and it wins over the link. Absent → the link's `tf`, else Daily. */
    expandTf?: string | null;
    /** 📺 2026-11-17 — the replay-video look: bold 9/21 over the candles, the dark panel inline, the SVG stripped to
     *  candles / EMAs / BUY·STOP·now / A+ tag / volume. The ladder, head and chips read the full tile. Absent →
     *  byte-identical. (Ajay 2026-11-16: "the graphs in the videos are so clear like I can easily identify the trend".) */
    look?: 'video';
    /** 🕯 2026-11-23 (Ajay: "On the 1 mins chart make the bard lil more bright please." · "Make them more separted"):
     *  the 👀 Frame passes '1m' for a 1-minute frame ONLY. Candles at full opacity (no EMA_BOLD_CANDLE_OPACITY dim),
     *  extended hours at ONE_MIN_EXT_OPACITY, the ONE_MIN_CANDLE_UP / DN colours, a 1 device px crisp wick and a crisp
     *  body of a whole number of DEVICE px with ONE_MIN_CANDLE_GAP_PX between neighbours (oneMinBodyWidth); a slot under
     *  2 device px keeps the previous anti-aliased body (0.8 of the slot) in the 1m colours. Hover, markers,
     *  curves, zones and the volume pane are untouched. Absent → byte-identical. */
    candleLook?: '1m';
    /** 👀 2026-11-27 (Ajay: "not sure what the line on volume is its blocking my story"): `false` draws no 50-bar
     *  average line in the volume pane (no `path.pc-vol-sma`, solid or flat dashed), scales the pane to the tallest
     *  bar (a served average never lifts it) and titles it `volume · tallest bar …`. Columns, the corner label, the
     *  hairline and the price pane are untouched. Absent / `true` → byte-identical. */
    volAvg?: boolean;
    /** 🕐 2026-11-27 (spec sicheck §3.6 D1): the bar size in minutes (tfBarMin of the served frame) — passed ONLY by the
     *  🚩 board and 👀 Watch tiles. The hover's first line prints the bar's clock range (`08:05–08:10`, the stamp is the
     *  bar's END) and the box widens only when that line is longer. Absent → byte-identical. */
    barMin?: number;
    /** 📖 2026-11-29 (Ajay: "Let's do IBKR with API please"; spec l2book §3.12, 🔴 outside Gajjala's playbook): the
     *  resting-size heat of the IBKR book (the depth service's 15-second store), bucketed to the plot grid and drawn
     *  right BEFORE the candles, pointer-events none. Needs the served `axis` (no axis -> nothing drawn). DISPLAY ONLY,
     *  UNMEASURED, READ-ONLY. Absent / null → byte-identical. */
    depthHeat?: DepthHeatInput | null;
    /** 📐 2026-12-25 opt-in dated shapes (PcOverlay above). Absent / null → byte-identical. */
    overlay?: PcOverlay | null;
    /** 🧭 2026-12-28 opt-in, the index strip's phone view only: leave out the first month label when it would overlap the
     *  next (chartMaps.dropCrowdedFirstTick). Absent / false → byte-identical. */
    dropCrowdedTick?: boolean;
    /** 2026-12-31 opt-in (LUK-MODIFIED's read-out line): told the index in `tile.bars` under the pointer, null when it
     *  leaves. Pass a stable reference (this component is memo'd). Draws nothing. Absent → byte-identical. */
    onHoverBar?: (i: number | null) => void;
  },
) {
  const location = useLocation();
  const W = typeof viewW === 'number' && Number.isFinite(viewW) && viewW > 0 ? Math.round(viewW) : VIEW_W;
  const bars = tile.bars || [];
  /* 📺 The SVG inputs under the video look (lib/videoLook.ts) — a NEW object with only the video's layers; without the
   * look it IS the tile, so every read below is byte-identical. Above the early return (hook order). */
  const layers = useMemo(() => (look === 'video' ? videoLayers(tile) : tile), [tile, look]);
  const ema: 'bold' | undefined = look === 'video' ? 'bold' : emaStyle;
  const svgRef = useRef<SVGSVGElement>(null);
  /** viewBox x → bar index, set by each draw (the gutter width is only known there). Read by onMove for `onHoverBar`. */
  const barAtX = useRef<(x: number) => number>(() => -1);
  const [hover, setHover] = useState<{ x: number; y: number } | null>(null);
  /* 📋 ▸ more, per card per session (the SepaCandidateCard "#3 declutter"
   * toggle). `null` = follow the page's ⊞; a click here overrides it, and a
   * new ⊞ answer clears the override (⊞ means all). Above the early return. */
  const [moreOv, setMoreOv] = useState<boolean | null>(null);
  const moreId = useId();
  /* 🎾 the clip for GG's chart circles — React's id carries ':' which a url(#…) must not. */
  const ggClipId = `pc-gge-${useId().replace(/[^A-Za-z0-9_-]/g, '')}`;
  useEffect(() => { setMoreOv(null); }, [expandAll]);
  const more = moreOv ?? !!expandAll;

  // Client px -> viewBox units. Exact because .cm-svg is width:100% with no
  // height set, so the rendered box keeps the viewBox's aspect ratio and the
  // default preserveAspectRatio never letterboxes.
  const onMove = useCallback((e: React.MouseEvent<SVGSVGElement>) => {
    const el = svgRef.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height) return;
    const x = ((e.clientX - r.left) / r.width) * W;
    setHover({ x, y: ((e.clientY - r.top) / r.height) * height });
    onHoverBar?.(barAtX.current(x));
  }, [height, W, onHoverBar]);

  const onLeave = useCallback(() => { setHover(null); onHoverBar?.(null); }, [onHoverBar]);

  /* 🕯 candleLook="1m": the svg's css px per viewBox unit (its rendered width / W — uniform, the box keeps the
   * viewBox's aspect); × the dpr, a body can be sized in whole DEVICE px. Re-read after every render (a fitted Frame re-renders
   * this chart on every box resize; the minute GET re-renders it too) and on a window resize — no ResizeObserver of its
   * own, so the Frame's observer count is unchanged. Without the prop nothing is measured or stored. */
  const oneMin = candleLook === '1m';
  /* 🕯 device px per css px, read at render (SSR / jsdom safe; junk → 1). Only the 1m look reads it. */
  const dpr = oneMin ? oneMinDpr(typeof window !== 'undefined' ? window.devicePixelRatio : undefined) : 1;
  const [pxPerUnit, setPxPerUnit] = useState<number | null>(null);
  const measureRef = useRef<() => void>(() => {});
  measureRef.current = () => {
    const el = svgRef.current;
    if (!oneMin || !el) return;
    const r = el.getBoundingClientRect();
    const k = r.width > 0 ? r.width / W : null;
    setPxPerUnit((p) => (p === k ? p : k));
  };
  useLayoutEffect(() => { measureRef.current(); });
  useEffect(() => {
    if (!oneMin || typeof window === 'undefined') return;
    const h = () => measureRef.current();
    window.addEventListener('resize', h);
    return () => window.removeEventListener('resize', h);
  }, [oneMin]);

  /* 📝 2026-12-20 (spec dm_surge §3.6): the tile's dm_surge / dm_event markers that have a bar AND a served row in
   * `tile.dm_surges`, collected once per tile (above the early return — hook order). The layout runs once below, when
   * the geometry exists; a dm_* marker with no row is never collected and draws nothing. */
  const dm = useMemo(() => {
    const block = parseDmSurges(tile.dm_surges);
    const out: Array<{ key: string; i: number; rank: 0 | 1; date: string; run?: DmSurgeRun;
                       ev?: { word: string; texts: string[] } }> = [];
    if (!block) return { block, notes: out };
    const seen = new Set<string>();
    for (const m of layers.markers || []) {
      if (m.kind !== DM_SURGE_KIND && m.kind !== DM_EVENT_KIND) continue;
      const key = `${m.kind}:${m.date}`;
      if (seen.has(key)) continue;
      const i = markerIndex(bars, m.date);
      if (i < 0) continue;
      if (m.kind === DM_SURGE_KIND) {
        const run = runAt(block, m.date);
        if (!run) continue;
        out.push({ key, i, rank: 0, date: m.date, run });
      } else {
        const ev = eventAt(block, m.date);
        if (!ev) continue;
        out.push({ key, i, rank: 1, date: m.date, ev });
      }
      seen.add(key);
    }
    return { block, notes: out };
  }, [tile.dm_surges, layers.markers, bars]);
  const dmNotes = dm.notes;

  if (!bars.length) return null;

  /* 📊 The volume pane (Ajay 2026-10-13: "show me volume on our charts ...
   * green and red volume"). The bottom ~22% of the tile holds the columns;
   * the PRICE mapping (every yFor / priceAt / tick / label below) runs on
   * `H` = the price pane's own height, so bands, lines, markers and the
   * extended-hours shading all keep their mapping, just in a shorter pane.
   * A tile whose bars carry no positive `v` keeps the whole height — it draws
   * exactly as it did before. `SVG_H` is the drawing's real height. */
  const SVG_H = height;
  const vols = bars.map((b) => (Number.isFinite(b.v) && b.v >= 0 ? b.v : null));
  const volMax = vols.reduce<number>((m, v) => (v != null && v > m ? v : m), 0);
  const hasVol = volMax > 0;
  const pane = volumePaneLayout(SVG_H, PAD_Y, hasVol);
  const H = pane.priceH;
  const lines = boldNowLines(layers.lines, bars, ema);
  const vprof = (tile as CmTile & { vprofile?: GgwVProfile | null }).vprofile ?? null;   /* 📊 2026-11-29 — the 👀 Watch Frame puts it on the tile; absent → nothing */
  /* 📊 Stretch to fit (his pick 2026-11-29): the profile's range joins the domain like one more bar — same pad rule. */
  const vpRange = bars.length ? ggwVpPriceRange(vprof) : null;
  const domain = barDomain(vpRange ? [...bars, { ...bars[0], h: vpRange.hi, l: vpRange.lo }] : bars, layers.bands, lines, 6, layers.curves);
  const bands = clipBands(layers.bands || [], domain);
  /* The BOARD bands that fell outside the plot. Only the board ones: they are
   * the ones the served note points at by name, and a reader who cannot find
   * the dashed band is being invited to read the solid intraday ones as the
   * board's (2026-09-23). Every other overlay speaks for itself. */
  /* 📐 [C9] A context band (👀 Watch daily zones) never prints an edge marker — the served line names the next zone. */
  const offBoard = offDomainBands(layers.bands || [], domain)
    .filter((o) => isOutline(String(o.band.kind)) && !o.band.ctx);
  /* 📐 One QUIET gutter word per DRAWN context band (at its clipped mid); no extra line is drawn. None → []. */
  const ctxGutters: CmLine[] = [];
  for (const b of bands) {
    if (!b.ctx || typeof b.gutter !== 'string' || !b.gutter) continue;
    const tone = ctxGutterTone(String(b.kind));
    if (tone) ctxGutters.push({ price: (b.lo + b.hi) / 2, label: b.gutter, tone, quiet: true });
  }
  const labels0 = boldEmaLabels(lineLabels(
    [...(lines || []), ...curveLabels(layers.curves), ...ctxGutters], domain, H, PAD_Y, LABEL_FS), layers.curves, ema);
  /* 📐 overlay.colors: a curve's right-edge label wears its curve's colour (matched on the label text curveLabels made). */
  const ovColors = overlay?.colors;
  const labels = ovColors ? (() => {
    const byText = new Map<string, string>();
    for (const l of curveLabels(layers.curves)) {
      const c = (layers.curves || []).find((x) => l.label.startsWith(`${x.label} `) && ovColors[x.label]);
      if (c) byText.set(l.label, ovColors[c.label]);
    }
    return labels0.map((l) => (byText.has(l.text) ? { ...l, color: byText.get(l.text)! } : l));
  })() : labels0;
  const axis = priceTicks(domain, H, PAD_Y);
  // The gutter is sized from the labels it has to hold. Ajay 2026-08-19 sent a
  // META tile reading "overhead 553" and "support 527." — a fixed 62 units
  // could not fit "overhead 553.67", and the Support tab is exactly the place
  // where that label IS the answer.
  const padR = gutterWidth(
    [...labels.map((l) => l.text), ...axis.map((t) => t.text)], LABEL_FS);
  const plotW = W - padR;
  // Every tick draws its LINE; only the non-colliding ones draw a NUMBER.
  const axisText = dropCollidingTicks(axis, labels);
  /* 👀 ONE x mapper (2026-11-15). Without a served time axis bar i is slot i of bars.length — exactly xFor(i,
   * bars.length) as before; with one, bar i sits at slot ta.x[i] of ta.slots, so 04:00 is the left edge and the slots
   * after the last print stay empty out to the close. */
  const ta = timeAxis && Array.isArray(timeAxis.x) && timeAxis.x.length === bars.length && timeAxis.slots > 0
    ? timeAxis : null;
  const nX = ta ? ta.slots : bars.length;
  const slotX = (s: number) => xFor(s, nX, W, padR);
  const sx = (i: number) => slotX(ta ? ta.x[i] : i);
  const bw = barWidth(nX, W, padR);
  const dateTicks = ta ? (ta.ticks || []).map((t) => ({ i: t.slot, label: t.label })) : timeTicks(bars);
  const ticks = dropCrowdedTick && !ta ? dropCrowdedFirstTick(dateTicks, bars, sx) : dateTicks;
  const tickX = (i: number) => (ta ? slotX(i) : sx(i));
  // Extended-hours runs (live frame): consecutive bars flagged pre/ah become
  // one shaded span each, so the overnight stretch reads at a glance.
  // 👀 With a served axis the served pre-market / after-hours spans replace them ([from_slot, to_slot) slots).
  const extSpans: { from: number; to: number; x0: number; x1: number; kind?: string }[] = [];
  if (ta) {
    for (const sp of ta.shade || []) {
      if (!(sp.to_slot > sp.from_slot)) continue;
      extSpans.push({ from: sp.from_slot, to: sp.to_slot - 1, kind: sp.kind || 'shade',
                      x0: slotX(sp.from_slot) - bw / 2, x1: slotX(sp.to_slot - 1) + bw / 2 });
    }
  } else {
    bars.forEach((b, i) => {
      if (!b.s) return;
      const last = extSpans[extSpans.length - 1];
      if (last && last.to === i - 1) last.to = i; else extSpans.push({ from: i, to: i, x0: 0, x1: 0 });
    });
    for (const sp of extSpans) {
      sp.x0 = sx(sp.from) - bw / 2;
      sp.x1 = sx(sp.to) + bw / 2;
    }
  }
  const bold = ema === 'bold';
  /* 📐 overlay.hollow: the bars drawn as outlines (an unfinished week / month). null without the prop. */
  const hollowSet = overlay?.hollow?.length ? new Set(overlay.hollow) : null;
  const isBoldCurve = (c: CmCurve) => bold && (isEmaTone(c.tone) || c.tone === 'vwap');
  const isCross = (m: CmMarker) => m.kind === 'ema_cross_up' || m.kind === 'ema_cross_dn';
  /** A curve's drawn runs — split on nulls (a gap is never joined through); a `fit: 'last'` curve also off the scale. */
  const curveSegs = (c: CmCurve): string[] => {
    const segs: string[] = [];
    let cur: string[] = [];
    (c.values || []).forEach((v, i) => {
      if (v == null || !Number.isFinite(v) || (c.fit === 'last' && (v < domain.lo || v > domain.hi))) {
        if (cur.length > 1) segs.push(cur.join(' '));
        cur = [];
        return;
      }
      cur.push(`${sx(i)},${yFor(v, domain, H, PAD_Y)}`);
    });
    if (cur.length > 1) segs.push(cur.join(' '));
    return segs;
  };
  /** Opt-in `step` (CmCurve): each run of numbers held flat across its bars' slots, risers at the slot edges. */
  const stepSegs = (c: CmCurve): string[] => {
    const segs: string[] = [];
    let cur: string[] = [];
    const half = bw / 2;
    (c.values || []).forEach((v, i) => {
      if (v == null || !Number.isFinite(v)) {
        if (cur.length) segs.push(cur.join(' '));
        cur = [];
        return;
      }
      const y = yFor(v, domain, H, PAD_Y);
      cur.push(`${sx(i) - half},${y}`, `${sx(i) + half},${y}`);
    });
    if (cur.length) segs.push(cur.join(' '));
    return segs;
  };
  /** Opt-in `fillTo` (CmCurve): one closed polygon per run of bars where the curve AND `fillTo` are both numbers. */
  const fillSegs = (c: CmCurve): string[] => {
    const to = c.fillTo || [];
    const out: string[] = [];
    let up: string[] = [];
    let dn: string[] = [];
    const flush = () => {
      if (up.length > 1) out.push([...up, ...dn.reverse()].join(' '));
      up = [];
      dn = [];
    };
    (c.values || []).forEach((v, i) => {
      const w = to[i];
      if (v == null || !Number.isFinite(v) || w == null || !Number.isFinite(w)) {
        flush();
        return;
      }
      up.push(`${sx(i)},${yFor(v, domain, H, PAD_Y)}`);
      dn.push(`${sx(i)},${yFor(w, domain, H, PAD_Y)}`);
    });
    flush();
    return out;
  };
  /* 🔀 2026-11-15 (Gajjala ➖ Fade): a 9 / 21 EMA cross — a small diamond ON the served EMA value at the
   * cross bar (the bar's close when none is served); green up, red down. The served sentence is its
   * tooltip; the card prints the latest one under the chart (phones have no hover). */
  const crossDiamond = (m: CmMarker, mi: number, x: number, bar: { c: number }) => {
    const up = m.kind === 'ema_cross_up';
    const px = typeof m.price === 'number' && Number.isFinite(m.price) ? m.price : bar.c;
    const yC = yFor(px, domain, H, PAD_Y);
    const r = ema === 'bold' ? EMA_BOLD_DIAMOND_R : 3.6;
    return (
      <polygon key={`mk-${m.date}-${mi}`}
               className={up ? 'pc-ema-cross pc-ema-cross-up' : 'pc-ema-cross pc-ema-cross-dn'}
               data-testid={`pc-ema-cross-${up ? 'up' : 'dn'}`}
               points={`${x},${yC - r} ${x + r},${yC} ${x},${yC + r} ${x - r},${yC}`}
               fill={up ? 'var(--positive, #22c55e)' : 'var(--negative, #ef4444)'}
               stroke="var(--surface, #0b0e14)" strokeWidth={0.8} opacity={0.95}>
        {m.label ? <title>{m.label}</title> : null}
      </polygon>
    );
  };
  const theme = themeLabel(tile.theme);
  const last = bars[bars.length - 1];
  /* 🌀 Every AMD raid (Ajay 2026-09-24: "Show all the possible raids, past
   * ones too and todays too."). The block is served whole by the backend —
   * past raids on CLOSED bars, today's provisional read off the live print —
   * and filterTile drops it with the AMD family. The circles and the chip's
   * list read the SAME sanitized array, so they cannot disagree. Row spacing
   * is RAID_ROW (11) scaled by the price pane's share of the tile (raidRow),
   * so two circles on one row need that many units of bars between them.
   * Display only. */
  const raids = sanitizeAmdRaids((tile as any).amd_raids);
  /* 📺 the circles read the SVG layers (none under the look); the chip below keeps the tile's raids. */
  const svgRaids = layers === tile ? raids : sanitizeAmdRaids((layers as any).amd_raids);
  const raidMarks = amdRaidMarks(svgRaids, bars, {
    minGapBars: Math.max(1, Math.ceil(11 / (plotW / Math.max(bars.length, 1)))),
    lowY: (i) => yFor(bars[i].l, domain, H, PAD_Y),
    highY: (i) => yFor(bars[i].h, domain, H, PAD_Y),
    top: PAD_Y + RAID_R,
    // clear of the squeeze dot row at H - PAD_Y - 2
    bottom: H - PAD_Y - 4 - RAID_R,
    occupied: occupiedFromMarkers(layers.markers || [], bars),
    // 📊 the rows shrink with the price pane, so a circle keeps its side
    rowScale: H / SVG_H,
  });
  /* 📝 The surge notes' layout — ONE pass for the tile (lib/dmSurges.layoutDmNotes): surge notes before later marks,
   * each tries below then above before it gives up any text. Keyed `${kind}:${date}`. No dm_* row → empty map. */
  const dmLayout = new Map<string, DmNoteOut>();
  if (dmNotes.length) {
    const placed = layoutDmNotes(dmNotes.map((n) => ({
      key: n.key, rank: n.rank, x: sx(n.i),
      yLow: yFor(bars[n.i].l, domain, H, PAD_Y), yHigh: yFor(bars[n.i].h, domain, H, PAD_Y),
      label: n.run ? n.run.label : '',
      word: (n.run ? n.run.word : n.ev?.word) || undefined,
      theme: (n.run && n.run.theme_note) || undefined,
    })), { plotW, top: PAD_Y, bottom: H - PAD_Y });
    for (const o of placed) dmLayout.set(o.key, o);
  }
  const dmByKey = new Map(dmNotes.map((n) => [n.key, n]));
  const dmCaveat = dm.block?.caveat || '';
  /** One placed note: a leader from the bar to the text, then the lines (none = the mark alone). */
  const dmNoteBody = (o: DmNoteOut, color: string) => {
    const below = o.side === 'below';
    const y2 = below ? o.tipY + DM_NOTE_LEADER - 1 : o.tipY - DM_NOTE_LEADER + 1;
    const tx = o.anchor === 'start' ? o.x + DM_NOTE_X_PAD : o.x - DM_NOTE_X_PAD;
    return (
      <>
        <line x1={o.x} y1={o.tipY} x2={o.x} y2={y2} stroke={color} strokeWidth={1} opacity={0.9} />
        {o.lines.map((ln, k) => (
          <text key={k} x={tx} y={o.textY + k * DM_NOTE_LINE_H} fontSize={DM_NOTE_FS}
                textAnchor={o.anchor} fill={color}
                fontWeight={k === 0 ? 700 : 400}>{ln}</text>
        ))}
      </>
    );
  };

  /* Hover readout. `hover` stays null on touch devices and whenever the
   * pointer is outside, so none of this runs on the 24-tile board unless you
   * are actually pointing at a tile. */
  const idxAt = (x: number) => (ta
    ? nearestAxisBar(barIndexAt(Math.min(x, plotW), nX, W, padR), ta.x)
    : barIndexAt(Math.min(x, plotW), bars.length, W, padR));
  barAtX.current = idxAt;
  const hIdx = hover ? idxAt(hover.x) : -1;
  const hBar = hIdx >= 0 ? bars[hIdx] : null;
  // A pointer in the volume pane is not on a price — no price chip there.
  const hPrice = hover && (!hasVol || hover.y <= H) ? priceAt(hover.y, domain, H, PAD_Y) : null;
  const hBand = hPrice != null ? bandAt(hPrice, bands) : null;
  const tipLines = hoverLines(hBar, barMin);
  const TIP_W = hoverTipWidth(hBar, barMin);
  const TIP_H = tipLines.length * 11 + 8;
  const tip = hover
    ? tooltipPos(sx(Math.max(hIdx, 0)), hover.y,
                 TIP_W, TIP_H, plotW, SVG_H)
    : null;

  // State carries the page's search too — resolveBack prefers state, and a
  // bare '/chart-maps' here was why even a PLAIN click lost the tab
  // (Ajay 2026-08-25: "back button do not take me to the same place in these
  // tabs"). The ?from/from_q pair covers the no-state new-tab branch.
  const carryQ = sanitizeSourceQuery(location.search);
  const backTarget = carryQ ? `/chart-maps?${carryQ}` : '/chart-maps';

  /* 📋 THE ENTRY LADDER (Ajay 2026-09-24: "I want them to categorized in a
   * good way so I have enough info for entry of a stock"; 2026-09-25 "Yes,
   * build the ladder"). ENTRY → PRICE → chart → SETUP → PLAN → TIMING →
   * ▸ more. lib/cardLadder.ts decides every rung from the SERVED strings; this
   * file only draws them. Nothing is removed: the fold is `hidden`, never
   * unmounted, so every folded read stays in the DOM and on the ticker page. */
  const skip = new Set<OuterChip>(outerChips || []);
  const ladder = cardLadder(tile, { skip: outerChips });
  const pill = (b: CmBadge, i: number) => (
    <span key={`${i}-${b.text}`} className={`cm-badge cm-badge-${b.tone}`}>{b.text}</span>
  );
  const kv = (st: CmStat, i: number, wide = false) => (
    <span key={`${i}-${st.k}`} className={`cm-stat${wide || st.v.length > 16 ? ' cm-stat-wide' : ''}`}>
      <span className="cm-stat-k">{st.k}</span>
      <span className="cm-stat-v">{st.v}</span>
    </span>
  );
  const lastPx = last ? pxText(last.c) : null;
  const lastStat = (
    <span className="cm-stat">
      <span className="cm-stat-k">Last</span>
      <span className="cm-stat-v">{lastPx ?? '\u2014'}</span>
    </span>
  );

  /* PLAN rows: the served band as the buy ZONE plus the BUY line as the entry
   * (his answer 2026-09-25: "Zone + entry"), then stop / target, then the
   * served room stats. A price that is not a finite number drops its row. */
  const lineOf = (tone: string) => ladder.plan.lines.find((l) => l.tone === tone);
  /* The served print wins (2026-10-21, NUAI: the chart label said TRIGGER 3.61
   * and this row said Entry 3.60 — its own toFixed of 3.605). A line without
   * `text` (every other board, an older API) prints pxText(price) as before. */
  const lineText = (l: { price?: unknown; text?: string | null } | undefined) =>
    (typeof l?.text === 'string' && l.text.trim()) ? l.text.trim() : pxText(l?.price);
  const buyPx = lineText(lineOf('buy'));
  const zoneLo = pxText(ladder.plan.buyZone?.lo);
  const zoneHi = pxText(ladder.plan.buyZone?.hi);
  // 🧱 The served pad under the buy zone (2026-09-30) — cardLadder passes it
  // only when well-formed; printed, never computed.
  const zonePad = pxText(ladder.plan.buyZone?.pad_lo);
  const planRows: { st: CmStat; wide?: boolean }[] = [];
  if (zoneLo && zoneHi) {
    planRows.push({ wide: true, st: { k: 'Buy zone',
      v: `${zoneLo}\u2013${zoneHi}${zonePad ? ` \u00B7 pad to ${zonePad}` : ''}`
        + `${buyPx ? ` \u00B7 entry ${buyPx}` : ''}` } });
  } else if (buyPx) {
    planRows.push({ st: { k: 'Entry', v: buyPx } });
  }
  /* A row is named by WHAT THE LINE IS, not by its tone: the fixed word only
   * when the served label is the canonical one. Breaking serves its lid as
   * {label:'BREAK', tone:'target'}, Holdings a '200d' MA as tone 'stop' — those
   * print under their own served label, never as "Target" / "Stop". */
  for (const [tone, k] of [['stop', 'Stop'], ['target', 'Target'], ['cost', 'Cost'],
                           ['ownstop', 'Your stop']] as const) {
    const line = lineOf(tone);
    if (!line || pxText(line.price) === null) continue;       // a non-finite price drops its row, text or not
    const px = lineText(line)!;
    const label = typeof line.label === 'string' ? line.label.trim() : '';
    planRows.push({ st: { k: planLineKey(tone, label, k, line.text), v: px } });
  }
  for (const st of ladder.plan.stats) planRows.push({ st });
  const showBand = !skip.has('band');
  const planHas = planRows.length > 0 || ladder.plan.lastOnFace && !!last
    || ladder.plan.pills.length > 0 || (showBand && !!tile.band_structure);

  /* 🎯 One mount, placed on the face or in READS by the ladder. */
  const enterableChip = skip.has('enterable') ? null : <EnterableChip read={tile.enterable} />;
  const explosiveChip = skip.has('explosive') ? null
    : <ExplosiveChip read={tile.explosive} study={study} />;
  const zonePill = ladder.zone ? (
    <span className={`cm-badge cm-badge-${ladder.zone.tone}`}>{ladder.zone.text}</span>
  ) : null;

  // 🌀 The study run: served overlay verdicts (KC first, AMD last), then the raids
  // chip that expands the AMD verdict. Hoisted so contract #13's source order holds.
  const studyChips = (tile.badges || []).map((b, i) => ({ b, i }))
    .filter(({ b }) => !!b && !!b.group)
    .sort((x, y) => Number(x.b.group === 'amd') - Number(y.b.group === 'amd') || x.i - y.i)
    .map(({ b }) => <span key={b.text} className={`cm-badge cm-badge-${b.tone}`}>{b.text}</span>);
  const studyRun = (<>{studyChips}<AmdRaidsChip block={raids} /></>);

  const entryHas = (ladder.enterableOnFace && !!enterableChip) || ladder.entry.length > 0
    || !!(ladder.zone && ladder.zone.onFace);
  const priceHas = !!ladder.approach || ladder.price.length > 0 || ladder.priceAfter.length > 0
    || isBurst(burst) || !!ladder.keyLevel;
  const setupHas = !!ladder.why || ladder.setup.badges.length > 0 || ladder.setup.stats.length > 0;
  const timingHas = ladder.timing.badges.length > 0 || ladder.timing.stats.length > 0
    || !!ladder.timing.mergedBoard || studyChips.length > 0 || !!raids || ladder.moreCount > 0;

  /* ▸ more — the folded-warn cue: a warn-toned served chip behind the fold
   * turns the button amber and says how many (the vetoes never fold). */
  const warnN = ladder.moreWarn.length;
  const moreTitle = 'Risk, tape, floor, sector and study reads \u2014 nothing dropped'
    + (warnN ? ` \u00B7 folded warning${warnN === 1 ? '' : 's'}: ${ladder.moreWarn.map((b) => b.text).join(' \u00B7 ')}` : '');
  const foldItem = (it: FoldItem, i: number) => {
    if (it.badge) return pill(it.badge, i);
    if (it.slot === 'explosive') return <Fragment key={`s-${i}`}>{explosiveChip}</Fragment>;
    if (it.slot === 'enterable') return <Fragment key={`s-${i}`}>{enterableChip}</Fragment>;
    if (it.slot === 'zone') return <Fragment key={`s-${i}`}>{zonePill}</Fragment>;
    // 🔑 The served key-level line: every member, its distance and state,
    // undrawn ones and reversals included (cardLadder puts it here only when
    // `fold` is a non-empty string).
    if (it.slot === 'keylevels') {
      return (
        <span key={`s-${i}`} className="cm-badge cm-badge-muted cm-keylevels-fold">
          {tile.key_levels?.fold}
        </span>
      );
    }
    return null;
  };

  /* The chart's layers, shared by the card (inside its router link) and the 👀 chart-only tile. */
  const svgProps = {
    ref: svgRef, viewBox: `0 0 ${W} ${SVG_H}`, className: look === 'video' ? 'cm-svg pc-look-video' : 'cm-svg', role: 'img',
    'data-look': look === 'video' ? 'video' : undefined,
    style: look === 'video' ? VIDEO_PANEL_STYLE : undefined,
    onMouseMove: onMove, onMouseLeave: onLeave,
    'aria-label': overlay?.aria || `${tile.symbol} daily chart, ${bars.length} bars`,
  };
  const svgLayers = (
        <>
          {/* price scale — drawn FIRST so bands, candles and plan lines all sit
              on top of it. Numbers live in the right gutter, never over the
              price action. */}
          {axis.map((t) => (
            <line key={`ax-${t.price}`} x1={0} y1={t.y} x2={plotW} y2={t.y}
                  stroke="var(--rule, #2a2f3a)" strokeWidth={0.6} opacity={0.55} />
          ))}
          {axisText.map((t) => (
            <text key={`axt-${t.price}`} x={plotW + 4} y={t.y + 3} fontSize="9"
                  fill="var(--text-muted, #7c869b)">{t.text}</text>
          ))}

          {/* price bands (base / demand / supply). The <title> gives the same
              answer the crosshair does, for a pointer that just rests here and
              for a screen reader. */}
          {/* 🟩 2026-11-23 — Ajay: "instead of these lines being dashed can you make then subtle green glassy like look
              please". A `ctx` daily-zone band (the 👀 Watch / card frames) draws as GLASS: a soft vertical gradient in the
              zone's own colour (demand green, supply red), a thin solid top edge and a fainter bottom edge, no dash. Every
              other band (the board's own dashed outline included) is unchanged. Display only. */}
          {bands.some((b) => b.ctx && isOutline(String(b.kind))) && (
            <defs>
              {['board_demand', 'board_supply'].map((k) => (
                <linearGradient key={k} id={`${ggClipId}-glass-${k}`} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0" style={{ stopColor: BAND_FILL[k], stopOpacity: GLASS_TOP_OPACITY }} />
                  <stop offset="1" style={{ stopColor: BAND_FILL[k], stopOpacity: GLASS_BOTTOM_OPACITY }} />
                </linearGradient>
              ))}
            </defs>
          )}
          {bands.map((b, i) => {
            const yTop = yFor(b.hi, domain, H, PAD_Y);
            const yBot = yFor(b.lo, domain, H, PAD_Y);
            const on = hBand === b;
            const outline = isOutline(String(b.kind));
            const colour = BAND_FILL[b.kind] || 'var(--text-muted, #94a3b8)';
            if (b.ctx && outline) {
              return (
                <g key={`band-${i}`} data-band-kind={b.kind} data-band-look="glass">
                  <rect x={0} y={yTop} width={plotW} height={Math.max(yBot - yTop, 1)}
                        fill={`url(#${ggClipId}-glass-${b.kind})`} stroke="none" opacity={on ? 1 : 0.85}>
                    <title>{bandText(b)}</title>
                  </rect>
                  <line x1={0} y1={yTop} x2={plotW} y2={yTop} stroke={colour}
                        strokeWidth={on ? 1.1 : 0.8} opacity={on ? 0.8 : GLASS_EDGE_TOP} />
                  <line x1={0} y1={yBot} x2={plotW} y2={yBot} stroke={colour}
                        strokeWidth={0.6} opacity={on ? 0.5 : GLASS_EDGE_BOTTOM} />
                </g>
              );
            }
            return (
              <g key={`band-${i}`} data-band-kind={b.kind}>
                <rect x={0} y={yTop} width={plotW} height={Math.max(yBot - yTop, 1)}
                      fill={outline ? 'none' : colour}
                      stroke={outline ? colour : 'none'}
                      strokeWidth={outline ? (on ? 1.6 : 1.2) : 0}
                      strokeDasharray={outline ? '5,3' : undefined}
                      opacity={outline ? (on ? 1 : 0.85) : (on ? 0.26 : 0.13)}>
                  <title>{bandText(b)}</title>
                </rect>
                {!outline && (
                  <line x1={0} y1={yTop} x2={plotW} y2={yTop}
                        stroke={colour} strokeWidth={on ? 1.2 : 0.8}
                        opacity={on ? 0.9 : 0.45} />
                )}
                {!outline && (
                  <line x1={0} y1={yBot} x2={plotW} y2={yBot}
                        stroke={colour} strokeWidth={on ? 1.2 : 0.8}
                        opacity={on ? 0.9 : 0.45} />
                )}
                {/* 🧱 The served 1% pad under a demand floor (Ajay 2026-09-30:
                    "if the demand zone or key level is 133, it holding at
                    132"). Same colour, half the band's fill, no edge lines, so
                    the DRAWN floor above it stays the visible edge. A board
                    outline band gets a dotted outline instead. Clipped to the
                    plot; nothing drawn without a served pad_lo. */}
                {(() => {
                  const raw = padStrip(b);
                  const pad = clipStrip(raw, domain);
                  if (!raw || !pad) return null;
                  const yPadTop = yFor(pad.hi, domain, H, PAD_Y);
                  const yPadBot = yFor(pad.lo, domain, H, PAD_Y);
                  return (
                    <rect data-band-pad={b.kind} x={0} y={yPadTop} width={plotW}
                          height={Math.max(yPadBot - yPadTop, 1)}
                          fill={outline ? 'none' : colour}
                          stroke={outline ? colour : 'none'}
                          strokeWidth={outline ? 1 : 0}
                          strokeDasharray={outline ? '2,3' : undefined}
                          opacity={outline ? (on ? 0.8 : 0.6) : (on ? 0.13 : 0.065)}>
                      <title>
                        {padTitle(b.label || BAND_NAME[b.kind] || b.kind, raw, b.pad_pct)}
                      </title>
                    </rect>
                  );
                })()}
              </g>
            );
          })}

          {/* A BOARD BAND THAT IS NOT ON THIS CHART SAYS SO (2026-09-23).
              `clipBands` drops a band entirely outside the domain, so on an
              intraday frame the board's daily band usually vanished while the
              note below still called it "the dashed band". An edge marker with
              its numbers, on the side it fell off, instead of a claim about a
              rectangle nobody can see. */}
          {offBoard.map((o, i) => {
            const colour = BAND_FILL[o.band.kind] || 'var(--text-muted, #94a3b8)';
            const below = o.side === 'below';
            const yEdge = below ? H - PAD_Y : PAD_Y;
            return (
              <g key={`offband-${i}`} data-band-kind={`${o.band.kind}-off`}>
                <line x1={0} y1={yEdge} x2={plotW} y2={yEdge} stroke={colour}
                      strokeWidth={1} strokeDasharray="5,3" opacity={0.6} />
                <text x={3} y={below ? yEdge - 3 : yEdge + 9} fontSize="8.5"
                      fill={colour} opacity={0.95}>
                  {`${o.band.label || BAND_NAME[o.band.kind] || o.band.kind} `
                   + `${o.band.lo.toFixed(2)}–${o.band.hi.toFixed(2)} — `
                   + `${below ? 'below' : 'above'} this chart`}
                </text>
              </g>
            );
          })}

          {vprof ? <GgwVolumeProfile profile={vprof} domain={domain} H={H} padY={PAD_Y} plotW={plotW} /> : null}

          {/* 📊 volume pane (2026-10-13) — one column per bar, green when the
              close is at or above the open (the candle above it), red
              otherwise, scaled to the window's biggest bar; the thin grey line
              is the 50-bar simple average, so a column towering over it is the
              sudden demand he asked to see. Display only. Drawn BEFORE the
              markers, so BUY / SELL tags and AMD circles paint on top of it. */}
          {hasVol ? (() => {
            const paneH = pane.volBot - pane.volTop;
            // The backend's full-frame 50-bar average when the tile carries
            // one (chart_maps/board.py `_vol_avg`), else the same SMA over the
            // bars in hand. A full-frame average can sit above every bar the
            // window shows (a quiet stretch after a loud one), so with a served
            // line the scale also fits the line; the fallback never can, and
            // its scale is the tallest bar exactly as before.
            const avg = paneVolumeAverage(
              vols, (tile as CmTile & { vol_avg?: ServedVolAvg | null }).vol_avg);
            // volAvg={false}: no line at all, so nothing to fit — the scale is the tallest bar.
            const avgOff = volAvg === false;
            const sma = avgOff ? [] : avg.values;
            const win = avg.win;
            const top = avg.served && !avgOff
              ? sma.reduce<number>((m, v) => (v != null && v > m ? v : m), volMax)
              : volMax;
            const yV = (v: number) => pane.volBot - (v / top) * paneH;
            const segs: string[] = [];
            let cur: string[] = [];
            sma.forEach((v, i) => {
              if (v == null) {
                if (cur.length > 1) segs.push(cur.join(' L'));
                cur = [];
                return;
              }
              cur.push(`${sx(i)},${yV(v)}`);
            });
            if (cur.length > 1) segs.push(cur.join(' L'));
            // Fewer bars than the window: the average exists at ONE bar only,
            // so it is drawn flat across the pane — dashed, and its title says
            // how many bars it is over. With a full window (>= 50 bars) a gap
            // that leaves one lone valid point draws NOTHING: a flat line
            // there would claim a full-window average across the whole pane.
            const flat = !segs.length && !avg.served && bars.length < VOLUME_SMA_LEN
              ? sma.find((v) => v != null) ?? null : null;
            const title = volumeSmaTitle(win, bars.length);
            // The corner label prints `top`; when a served line lifted it
            // above every bar the title names both, so the two never disagree.
            const scale = top > volMax
              ? `scale top ${shortVol(top)} · tallest bar ${shortVol(volMax)}`
              : `tallest bar ${shortVol(volMax)}`;
            // No line drawn → the pane's title does not name an average.
            const paneTitle = avgOff
              ? `volume · ${scale}`
              : segs.length || flat != null
              ? `${title} · ${scale}`
              : `volume · ${scale} · average not drawn (a bar in the window has no volume)`;
            return (
              <g className="pc-vol-pane">
                <title>{paneTitle}</title>
                <line x1={0} y1={pane.volTop - 2} x2={plotW} y2={pane.volTop - 2}
                      stroke="var(--rule, #2a2f3a)" strokeWidth={0.6} opacity={0.55} />
                {bars.map((b, i) => {
                  const v = vols[i];
                  const fill = volumeColor(b.o, b.c);
                  if (v == null || v <= 0 || !fill) return null;
                  const x = sx(i);
                  const w = Math.max(bw * 0.64, 1.4);
                  const y = yV(v);
                  if (hollowSet && hollowSet.has(i)) {
                    return (
                      <rect key={`vol-${b.t}-${i}`} className="pc-vol pc-vol-hollow" data-vol={v} data-hollow="1"
                            x={x - w / 2} y={y} width={w} height={Math.max(pane.volBot - y, 0.6)}
                            fill="none" stroke={fill} strokeWidth={0.9} />
                    );
                  }
                  return (
                    <rect key={`vol-${b.t}-${i}`} className="pc-vol" data-vol={v}
                          x={x - w / 2} y={y} width={w} height={Math.max(pane.volBot - y, 0.6)}
                          fill={fill}
                          opacity={(hIdx >= 0 && hIdx !== i ? 0.82 : 1) * (b.s ? 0.7 : 1)} />
                  );
                })}
                {segs.map((d, si) => (
                  <path key={`vsma-${si}`} className="pc-vol-sma" d={`M${d}`} fill="none"
                        stroke={VOLUME_SMA_COLOR} strokeWidth={1}>
                    <title>{title}</title>
                  </path>
                ))}
                {flat != null ? (
                  <path className="pc-vol-sma pc-vol-sma-flat"
                        d={`M0,${yV(flat)} L${plotW},${yV(flat)}`} fill="none"
                        stroke={VOLUME_SMA_COLOR} strokeWidth={1} strokeDasharray="3,3">
                    <title>{title}</title>
                  </path>
                ) : null}
                <text x={3} y={pane.volTop + 7} fontSize="9" className="pc-vol-max"
                      fill="var(--text-muted, #7c869b)" opacity={0.85}>{shortVol(top)}</text>
              </g>
            );
          })() : null}

          {/* dated confirmation marker — joined by DATE, never by index.
              buy/sell markers render as candle-anchored tags (the GainzAlgo
              convention: BUY under the bar, SELL above it); sweep/BOS/ORB
              markers as small glyphs; anything else keeps the gold line. */}
          {(layers.markers || []).map((m, mi) => {
            const i = markerIndex(bars, m.date);
            if (i < 0) return null;
            const x = sx(i);
            const bar = bars[i];
            if (m.kind === 'buy' || m.kind === 'sell') {
              const buy = m.kind === 'buy';
              const y = buy
                ? yFor(bar.l, domain, H, PAD_Y) + 12
                : yFor(bar.h, domain, H, PAD_Y) - 5;
              const fill = buy ? 'var(--positive, #22c55e)' : 'var(--negative, #ef4444)';
              const wTag = (m.label || '').length * 5.4 + 8;
              return (
                <g key={`mk-${m.date}-${mi}`}>
                  <line x1={x} y1={buy ? y - 10 : y + 3}
                        x2={x} y2={buy ? y - 4 : y + 8}
                        stroke={fill} strokeWidth={1.2} />
                  <rect x={x - wTag / 2} y={buy ? y - 2 : y - 9}
                        width={wTag} height={11} rx={2.5} fill={fill} opacity={0.92} />
                  <text x={x} y={buy ? y + 6.5 : y - 0.5} fontSize="8" fontWeight="700"
                        textAnchor="middle" fill="#0b0e14">{m.label}</text>
                </g>
              );
            }
            if (m.kind === 'ema_cross_up' || m.kind === 'ema_cross_dn') {
              // 👀 Under emaStyle="bold" the diamonds are drawn in their own group AFTER the bold EMAs (below).
              if (bold) return null;
              return crossDiamond(m, mi, x, bar);
            }
            if (m.kind === 'sweep' || m.kind === 'bos' || m.kind === 'choch'
                || m.kind === 'orb_up' || m.kind === 'orb_dn') {
              const yG = yFor(bar.h, domain, H, PAD_Y) - 3;
              return (
                <text key={`mk-${m.date}-${mi}`} x={x} y={yG} fontSize="7.5"
                      textAnchor="middle" fill="var(--text-muted, #94a3b8)">
                  {m.label}
                </text>
              );
            }
            {/* 2026-09-14 — the studies mark WHERE they happened. */}
            if (m.kind === 'kc_sq') {
              // TTM squeeze dot row: one dot under each bar the Bollinger band
              // sits inside the Keltner channel. Bottom of the plot, never on
              // the candles.
              return (
                <circle key={`mk-${m.date}-${mi}`} className="pc-kc-sq"
                        cx={x} cy={H - PAD_Y - 2} r={1.6}
                        fill="var(--cm-amberlt, #f59e0b)" opacity={0.9} />
              );
            }
            if (m.kind === 'touch_d' || m.kind === 'touch_s') {
              // The swing that made a band: ▲ under a swing low, ▼ over a
              // swing high, in the band's own colour.
              const low = m.kind === 'touch_d';
              const y = low ? yFor(bar.l, domain, H, PAD_Y) + 3
                            : yFor(bar.h, domain, H, PAD_Y) - 3;
              const pts = low
                ? `${x - 2.6},${y + 4.5} ${x + 2.6},${y + 4.5} ${x},${y}`
                : `${x - 2.6},${y - 4.5} ${x + 2.6},${y - 4.5} ${x},${y}`;
              return (
                <polygon key={`mk-${m.date}-${mi}`}
                         className={low ? 'pc-touch-d' : 'pc-touch-s'}
                         points={pts}
                         fill={low ? 'var(--positive, #22c55e)' : 'var(--negative, #ef4444)'}
                         opacity={0.85} />
              );
            }
            if (m.kind === 'amd_a' || m.kind === 'amd_m' || m.kind === 'amd_d'
                || m.kind === 'amd_x') {
              // A on the base's first bar, M on the raid bar, ✗ on the bar
              // that closed through the raided edge — all under the low; D on
              // the markup bar, over the high. Violet, like the family.
              const above = m.kind === 'amd_d';
              const y = above ? yFor(bar.h, domain, H, PAD_Y) - 8
                              : yFor(bar.l, domain, H, PAD_Y) + 8;
              const fill = m.kind === 'amd_x' ? 'var(--negative, #ef4444)'
                                              : 'var(--cm-violet, #8b5cf6)';
              return (
                <g key={`mk-${m.date}-${mi}`} className={`pc-amd pc-${m.kind}`}>
                  <circle cx={x} cy={y} r={4.6} fill={fill} opacity={0.92} />
                  <text x={x} y={y + 2.4} fontSize="6.5" fontWeight="700"
                        textAnchor="middle" fill="#0b0e14">{m.label || ''}</text>
                </g>
              );
            }
            /* 🆕 2026-12-18 (Ajay: "Can you just put the charts on this please from 1 year like duam momentum tab"):
             * the SEPA card's Stage 2 turn date. The same gold dashed line as the default marker, but the label sits at
             * the BOTTOM of the price pane on the side with room — a turn inside the last few sessions is at the right
             * edge, where a right-hand label would run into the price gutter. Display only.
             * 📈 2026-12-20 (golden_cross spec §3.6): the Golden Cross tab's `50 × 200` marker draws the same way, under
             * its own class — a fresh cross sits at the right edge too. */
            if (m.kind === 'ma_cross' && m.faint) {
              return (
                <line key={`mk-${m.date}-${mi}`} className="pc-ma-cross-faint" x1={x} y1={PAD_Y} x2={x} y2={H - PAD_Y}
                      stroke="var(--gold, #c9a227)" strokeWidth={0.5} strokeDasharray="3,3" opacity={0.4} />
              );
            }
            if (m.kind === 'stage_turn' || m.kind === 'ma_cross') {
              const right = x > plotW / 2;
              const label = m.label || '';
              return (
                <g key={`mk-${m.date}-${mi}`} className={m.kind === 'ma_cross' ? 'pc-ma-cross' : 'pc-stage-turn'}>
                  <title>{label}</title>
                  <line x1={x} y1={PAD_Y} x2={x} y2={H - PAD_Y}
                        stroke="var(--gold, #c9a227)" strokeWidth={1} strokeDasharray="3,3"
                        opacity={0.8} />
                  <text x={right ? x - 3 : x + 3} y={H - PAD_Y - 4} fontSize="9"
                        textAnchor={right ? 'end' : 'start'} fill="var(--gold, #c9a227)">
                    {label}
                  </text>
                </g>
              );
            }
            /* 📝 2026-12-20 (spec dm_surge §3.6): the DM tab's surge notes, later marks and breakout marks. Every word is
             * read from `tile.dm_surges` by date; a dm_* marker with NO served row draws nothing — never the gold
             * "confirmed" line below. Display only, UNMEASURED. */
            if (m.kind === DM_SURGE_KIND || m.kind === DM_EVENT_KIND) {
              const key = `${m.kind}:${m.date}`;
              const n = dmByKey.get(key);
              const o = dmLayout.get(key);
              if (!n || !o || n.i !== i) return null;
              if (n.run) {
                return (
                  <g key={`mk-${m.date}-${mi}`} className="pc-dm-surge" data-dm-surge={m.date}>
                    <title>{surgeTitle(n.run, dmCaveat)}</title>
                    {dmNoteBody(o, DM_SURGE_COLOR)}
                  </g>
                );
              }
              return (
                <g key={`mk-${m.date}-${mi}`} className="pc-dm-event" data-dm-event={m.date}>
                  <title>{eventTitle(n.ev!, dmCaveat)}</title>
                  {dmNoteBody({ ...o, lines: o.lines.slice(0, 1) }, DM_SURGE_COLOR)}
                </g>
              );
            }
            if (m.kind === DM_BREAKOUT_KIND) {
              const bo = breakoutAt(dm.block, m.date);
              if (!bo) return null;
              return (
                <g key={`mk-${m.date}-${mi}`} className="pc-dm-breakout" data-dm-breakout={m.date}>
                  <title>{bo.text}</title>
                  <circle cx={x} cy={yFor(bar.h, domain, H, PAD_Y) - DM_NOTE_GAP - 2.4} r={2.2}
                          fill="none" pointerEvents="all"
                          stroke={DM_BREAKOUT_COLOR} strokeWidth={1.2} />
                </g>
              );
            }
            return (
              <g key={`mk-${m.date}-${mi}`}>
                <line x1={x} y1={PAD_Y} x2={x} y2={H - PAD_Y}
                      stroke="var(--gold, #c9a227)" strokeWidth={1} strokeDasharray="3,3"
                      opacity={0.8} />
                <text x={x + 3} y={PAD_Y + 9} fontSize="9" fill="var(--gold, #c9a227)">
                  {m.label || 'confirmed'}
                </text>
              </g>
            );
          })}

          {/* 📐 overlay segments, marks and bar labels (2026-12-25): a level with dates, a glyph per event, a range per bar. */}
          {overlay?.segs?.length ? overlay.segs.map((g, k) => {
            if (!(g.i0 >= 0 && g.i1 >= g.i0 && g.i1 < bars.length) || !Number.isFinite(g.price)
                || g.price < domain.lo || g.price > domain.hi) return null;
            const y = yFor(g.price, domain, H, PAD_Y);
            return (
              <line key={`ovg-${k}`} className="pc-ov-seg" x1={sx(g.i0) - bw / 2} y1={y} x2={sx(g.i1) + bw / 2} y2={y}
                    stroke={g.color} strokeWidth={1.1} strokeDasharray={g.dash} opacity={0.85}>
                {g.title ? <title>{g.title}</title> : null}
              </line>
            );
          }) : null}
          {overlay?.barLabels?.length ? overlay.barLabels.map((bl, k) => {
            const b = bars[bl.i];
            if (!b) return null;
            return (
              <text key={`ovl-${k}`} className="pc-ov-barlabel" x={sx(bl.i)} y={Math.max(yFor(b.h, domain, H, PAD_Y) - 4, PAD_Y + 6)}
                    fontSize="8" fontWeight={600} textAnchor="middle" fill="var(--ink, #e7e7e7)">{bl.text}</text>
            );
          }) : null}
          {overlay?.marks?.length ? (() => {
            const used = new Map<string, number>();
            return overlay.marks.map((m, k) => {
              const b = bars[m.i];
              if (!b) return null;
              const key = `${m.i}:${m.place}`;
              const n = used.get(key) || 0;
              used.set(key, n + 1);
              const x = sx(m.i);
              const off = 6 + n * PC_MARK_STEP;
              const y = m.place === 'above' ? yFor(b.h, domain, H, PAD_Y) - off : yFor(b.l, domain, H, PAD_Y) + off;
              const colour = m.color || PC_MARK_COLOR[m.shape] || PC_MARK_COLOR.text;
              const r = 3.2;
              let glyph: JSX.Element;
              if (m.shape === 'up' || m.shape === 'up_old') {
                glyph = <polygon points={`${x - r},${y + r} ${x + r},${y + r} ${x},${y - r}`}
                                 fill={m.shape === 'up' ? colour : 'none'} stroke={colour} strokeWidth={1.1} />;
              } else if (m.shape === 'x') {
                glyph = <path d={`M${x - r},${y - r} L${x + r},${y + r} M${x + r},${y - r} L${x - r},${y + r}`}
                              stroke={colour} strokeWidth={1.6} fill="none" />;
              } else if (m.shape === 'lost') {
                glyph = <circle cx={x} cy={y} r={r} fill="none" stroke={colour} strokeWidth={1.3} />;
              } else if (m.shape === 'stop') {
                glyph = <rect x={x - r} y={y - r} width={2 * r} height={2 * r} fill={colour} />;
              } else {
                glyph = <text x={x} y={y + 3} fontSize="8.5" fontWeight={700} textAnchor="middle" fill={colour}>{m.text || ''}</text>;
              }
              return (
                <g key={`ovm-${k}`} className={`pc-ov-mark pc-ov-mark-${m.shape}`} data-mark-shape={m.shape} data-mark-i={m.i}>
                  <title>{m.title}</title>
                  {glyph}
                </g>
              );
            });
          })() : null}

          {/* 🌀 numbered AMD raid circles (2026-09-24) — one per drawn raid,
              the served mark inside (3·2 = a re-sweep of raid 3's base).
              Dashed = today, not closed; ? = beyond the edge now, not a raid.
              Stacked clear of the tile's own glyphs; a raid with no free row
              stays in the list and off the chart. */}
          {raidMarks.map((m) => (
            <g key={`raid-${m.dir}-${m.i}-${m.mark}`}
               className={'pc-amd-raid pc-amd-raid-' + m.dir
                          + (m.live ? ' pc-amd-raid-live' : '')
                          + (m.unsure ? ' pc-amd-raid-unsure' : '')}
               data-raid-mark={m.mark}>
              <title>{m.text}</title>
              <circle cx={sx(m.i)} cy={m.y} r={m.r} />
              <text x={sx(m.i)} y={m.y + 2.3} fontSize={6.5}
                    fontWeight={700} textAnchor="middle">{m.mark}</text>
            </g>
          ))}

          {/* 🧱 A 🔑 support low's served pad (2026-09-30): a faint fuchsia
              strip from the level down to pad_price, under the line itself. */}
          {(lines || []).map((l, li) => {
            const raw = keyPadStrip(l);
            const pad = clipStrip(raw, domain);
            if (!raw || !pad) return null;
            const yPadTop = yFor(pad.hi, domain, H, PAD_Y);
            const yPadBot = yFor(pad.lo, domain, H, PAD_Y);
            return (
              <rect key={`kpad-${li}-${l.label}`} data-key-pad={l.tone}
                    x={0} y={yPadTop} width={plotW} height={Math.max(yPadBot - yPadTop, 1)}
                    fill={toneColor(l.tone)} opacity={0.08}>
                <title>
                  {padTitle(l.label || 'Key level', raw)}
                </title>
              </rect>
            );
          })}

          {/* 📐 overlay spans (2026-12-25): dated boxes / columns / a top strip, under the curves and candles. */}
          {overlay?.spans?.length ? (
            <g className="pc-ov-spans">
              {overlay.spans.map((sp, k) => {
                if (!(sp.i0 >= 0 && sp.i1 >= sp.i0 && sp.i1 < bars.length)) return null;
                const x0 = sx(sp.i0) - bw / 2;
                const x1 = sx(sp.i1) + bw / 2;
                const colour = sp.color || (sp.kind === 'window' ? 'var(--info, #38bdf8)' : 'var(--text-muted, #94a3b8)');
                if (sp.kind === 'strip') {
                  return (
                    <g key={`ovs-${k}`} data-span-kind="strip">
                      {sp.title || sp.label ? <title>{sp.title || sp.label}</title> : null}
                      <rect x={x0} y={PAD_Y - 6} width={Math.max(x1 - x0, 1)} height={4} fill={colour} opacity={0.65} />
                    </g>
                  );
                }
                const boxed = sp.kind === 'base' && typeof sp.lo === 'number' && typeof sp.hi === 'number'
                  && Number.isFinite(sp.lo) && Number.isFinite(sp.hi);
                const yTop = boxed ? Math.max(yFor(sp.hi as number, domain, H, PAD_Y), PAD_Y) : PAD_Y;
                const yBot = boxed ? Math.min(yFor(sp.lo as number, domain, H, PAD_Y), H - PAD_Y) : H - PAD_Y;
                return (
                  <g key={`ovs-${k}`} data-span-kind={sp.kind}>
                    {sp.title || sp.label ? <title>{sp.title || sp.label}</title> : null}
                    <rect x={x0} y={yTop} width={Math.max(x1 - x0, 1)} height={Math.max(yBot - yTop, 1)} fill={colour}
                          opacity={sp.kind === 'window' ? PC_SPAN_WINDOW_OPACITY : PC_SPAN_BASE_OPACITY} />
                    {sp.label ? (
                      <text x={x0 + 2} y={sp.kind === 'window' ? PAD_Y + 9 : yBot - 3} fontSize="8.5"
                            fill="var(--text-muted, #94a3b8)" className="pc-ov-span-label">{sp.label}</text>
                    ) : null}
                  </g>
                );
              })}
            </g>
          ) : null}

          {/* plan levels */}
          {(lines || [])
            .filter((l) => l.price >= domain.lo && l.price <= domain.hi)
            .map((l, li) => {
              const y = yFor(l.price, domain, H, PAD_Y);
              return (
                // Keyed by index too: two lines can legitimately share a
                // label and a price (2026-09-14), and duplicate React keys in
                // a subtree that re-renders on every mousemove drop children.
                <line key={`ln-${li}-${l.label}-${l.price}`}
                      data-tone={l.tone}
                      x1={0} y1={y} x2={plotW} y2={y}
                      stroke={lineColor(l)} strokeWidth={l.tone === 'cost' ? 1.4 : 1.1}
                      strokeDasharray={lineDash(l.tone)}
                      opacity={0.9} />
              );
            })}

          {/* Per-bar overlays — the Keltner channel (Ajay 2026-09-13, MU).
            * Drawn UNDER the candles so the price action stays on top, and
            * split on nulls: the EMA/ATR warm-up leaves the left edge empty
            * on a long frame, and joining across that gap would draw a
            * straight segment through a channel that did not exist yet. */}
          {/* Opt-in shaded areas (CmCurve.fillTo, Antonacci's Keltner band 2026-12-25): all fills first, so no fill
              ever covers a line. Nothing here when no curve sets `fillTo`. */}
          {(layers.curves || []).map((c, ci) => (c.fillTo && !isBoldCurve(c)
            ? fillSegs(c).map((pts, si) => (
              <polygon key={`cf-${ci}-${c.label}-${si}`} className="pc-curve-fill" data-tone={c.tone}
                       points={pts} fill={toneColor(c.tone)} stroke="none" opacity={CURVE_FILL_OPACITY} />
            )) : null))}
          {(layers.curves || []).map((c, ci) => {
            // 👀 bold 9 / 21 EMAs are drawn after the candles instead (below).
            if (isBoldCurve(c)) return null;
            const segs = c.step ? stepSegs(c) : curveSegs(c);
            return segs.map((pts, si) => (
              <polyline key={`cv-${ci}-${c.label}-${si}`} points={pts} fill="none"
                        className={c.step ? 'pc-curve-step' : undefined}
                        stroke={ovColors?.[c.label] ?? toneColor(c.tone)}
                        strokeWidth={isEmaTone(c.tone) ? EMA_LINE_W : 1.1}
                        strokeDasharray={c.dash ?? ((c.label || '').includes('mid') ? '5,4' : undefined)}
                        opacity={0.85} />
            ));
          })}

          {/* extended-hours shading (live frame only) — down through the
              volume pane too, so a thin overnight column reads as overnight */}
          {extSpans.map((sp) => {
            const { x0, x1 } = sp;
            const night = sp.kind === GGW_NIGHT_FLAG;   // 🌙 2026-12-06: the overnight band, tinted
            return (
              <rect key={`ext-${sp.from}`} className="pc-ext" data-shade={sp.kind}
                    x={x0} y={PAD_Y} width={Math.max(x1 - x0, 1)}
                    height={(hasVol ? pane.volBot : H - PAD_Y) - PAD_Y}
                    fill={night ? PC_NIGHT_FILL : 'var(--ink, #e7e7e7)'} opacity={night ? PC_NIGHT_OPACITY : 0.06} />
            );
          })}

          {depthHeat && ta ? <DepthHeatLayer input={depthHeat} domain={domain} H={H} padY={PAD_Y} plotW={plotW} slots={ta.slots} /> : null}
          {/* candles */}
          {bars.map((b, i) => {
            const x = sx(i);
            const up = b.c >= b.o;
            const yo = yFor(b.o, domain, H, PAD_Y);
            const yc = yFor(b.c, domain, H, PAD_Y);
            /* the house body geometry (every non-1m chart, and the 1-min fallback below) */
            const bodyX = x - (ta ? bw * (bold ? EMA_BOLD_CANDLE_BODY : 0.64) / 2 : Math.max(bw * 0.32, 0.8));
            const bodyW = ta ? bw * (bold ? EMA_BOLD_CANDLE_BODY : 0.64) : Math.max(bw * 0.64, 1.4);
            if (oneMin) {
              /* 🕯 the 1-min look: full opacity (ext hours ONE_MIN_EXT_OPACITY), brighter colours, crisp 1 device px wick,
               * a crisp whole-device-px body with a gap to its neighbours. A slot under 2 device px (w1 null) keeps the
               * house anti-aliased body in the 1m colours. The hover dim stays the house 0.82. */
              const c1 = up ? ONE_MIN_CANDLE_UP : ONE_MIN_CANDLE_DN;
              const w1 = oneMinBodyWidth(bw, pxPerUnit, dpr);
              return (
                <g key={b.t} className="pc-candle-1m" opacity={(hIdx >= 0 && hIdx !== i ? 0.82 : 1) * (b.s ? ONE_MIN_EXT_OPACITY : 1)}>
                  <line x1={x} y1={yFor(b.h, domain, H, PAD_Y)}
                        x2={x} y2={yFor(b.l, domain, H, PAD_Y)}
                        stroke={c1} strokeWidth={ONE_MIN_WICK_PX / dpr} vectorEffect="non-scaling-stroke" shapeRendering="crispEdges" />
                  {w1 != null
                    ? <rect x={x - w1 / 2} y={Math.min(yo, yc)} width={w1}
                            height={Math.max(Math.abs(yo - yc), 0.9)} fill={c1} shapeRendering="crispEdges" />
                    : <rect x={bodyX} y={Math.min(yo, yc)} width={bodyW}
                            height={Math.max(Math.abs(yo - yc), 0.9)} fill={c1} />}
                </g>
              );
            }
            const col = up ? 'var(--positive, #22c55e)' : 'var(--negative, #ef4444)';
            if (hollowSet && hollowSet.has(i)) {
              /* 📐 an unfinished week / month: outline only, dashed wick — never a filled (finished) candle. */
              return (
                <g key={b.t} className="pc-candle-hollow" data-hollow="1" opacity={hIdx >= 0 && hIdx !== i ? 0.82 : 1}>
                  <title>unfinished period: closed sessions only, never a signal</title>
                  <line x1={x} y1={yFor(b.h, domain, H, PAD_Y)} x2={x} y2={yFor(b.l, domain, H, PAD_Y)}
                        stroke={col} strokeWidth={0.9} strokeDasharray="2,2" />
                  <rect x={bodyX} y={Math.min(yo, yc)} width={bodyW} height={Math.max(Math.abs(yo - yc), 0.9)}
                        fill="none" stroke={col} strokeWidth={1.1} />
                </g>
              );
            }
            return (
              <g key={b.t} opacity={(hIdx >= 0 && hIdx !== i ? 0.82 : 1) * (b.s ? 0.7 : 1) * (bold ? EMA_BOLD_CANDLE_OPACITY : 1)}>
                <line x1={x} y1={yFor(b.h, domain, H, PAD_Y)}
                      x2={x} y2={yFor(b.l, domain, H, PAD_Y)}
                      stroke={col} strokeWidth={0.9} />
                <rect x={bodyX} y={Math.min(yo, yc)}
                      width={bodyW}
                      height={Math.max(Math.abs(yo - yc), 0.9)} fill={col} />
              </g>
            );
          })}

          {/* 🎾 GG's chart circles (Ajay 2026-11-08: "I need something like this but that big of
              circle for reversal squeen mainly on the cart itself" · "This is from Gajjals").
              Drawn AFTER the candles so the ring reads over them, clipped to the price pane
              (never the gutter labels, never the volume pane). The layer stays a pointer target
              (2026-11-08 refix: pointer-events none hid every <title>, so GG's words never showed);
              mouse moves bubble to the svg's onMouseMove exactly as through the band rects, and a
              click still reaches the card link. The chart prints the SHORT label; GG's own words
              are the <title> hover only. Served by squeeze_marks.py; nothing is computed here
              but the geometry (lib/ggEllipses.ts). Absent / [] → nothing renders at all. */}
          {(() => {
            const marks = (layers.ellipses || [])
              .map((e) => ({ e, g: ellipseGeom(e, bars, domain, H, PAD_Y, W, padR, ta) }))
              .filter((m) => m.g != null);
            if (!marks.length) return null;
            return (
              <>
                <defs>
                  <clipPath id={ggClipId}>
                    <rect x={0} y={0} width={plotW} height={H} />
                  </clipPath>
                </defs>
                <g className="pc-gg-ellipses" clipPath={`url(#${ggClipId})`}>
                  {marks.map(({ e, g }, ei) => {
                    const tone = ellipseTone(e.tone);
                    const colour = ellipseStroke(tone);
                    return (
                      <g key={`gge-${ei}-${e.kind}-${e.from_t}`}
                         data-ellipse-kind={e.kind} data-ellipse-tone={tone}>
                        <title>{ellipseTitle(e)}</title>
                        <ellipse cx={g!.cx} cy={g!.cy} rx={g!.rx} ry={g!.ry}
                                 fill={colour} fillOpacity={0.06} stroke={colour}
                                 strokeWidth={1.3} opacity={0.9} />
                        {e.label ? (
                          <text x={g!.labelX} y={g!.labelY} fontSize={ELLIPSE_LABEL_FS}
                                fontWeight={600} textAnchor="middle" fill={colour}>{e.label}</text>
                        ) : null}
                      </g>
                    );
                  })}
                </g>
              </>
            );
          })()}

          {/* 👀 BOLD 9 / 21 EMA (Gajjala's Watch, 2026-11-15; Ajay: "a brighter and thicker 21 EMA and 9 EMA"): the
              replay's look — drawn OVER the candles, the slow line first and the 9 on top
              (EMA_DRAW_ORDER; the 50 since 2026-12-28, thin under look="video"), 2 px at any tile size; then the
              9 / 21 cross diamonds last, so a cross is never hidden under the lines. Only under emaStyle="bold". */}
          {/* 📈 VWAP (👀 Watch, 2026-11-23; Ajay: "Add vwap and supply demand too"): under bold, thin and solid OVER the
              candles and UNDER the two bold EMAs; split on nulls (the line ends at the last closed bar). Not bold →
              the ordinary curve pass above. */}
          {bold ? (layers.curves || [])
            .map((c, ci) => ({ c, ci }))
            .filter(({ c }) => c.tone === 'vwap')
            .flatMap(({ c, ci }) => curveSegs(c).map((pts, si) => (
              <polyline key={`cvw-${ci}-${si}`} className="pc-vwap" data-tone="vwap" points={pts} fill="none"
                        stroke={toneColor('vwap')} strokeWidth={VWAP_LINE_W}
                        vectorEffect="non-scaling-stroke" />
            ))) : null}
          {bold ? (
            <g className="pc-ema-bold">
              {EMA_DRAW_ORDER.flatMap((tone) => (layers.curves || [])
                .map((c, ci) => ({ c, ci }))
                .filter(({ c }) => c.tone === tone)
                .flatMap(({ c, ci }) => curveSegs(c).map((pts, si) => (
                  <polyline key={`cvb-${ci}-${tone}-${si}`} className={`pc-ema-bold-${tone}`}
                            data-tone={tone} points={pts} fill="none"
                            stroke={EMA_BOLD[tone].color}
                            strokeWidth={look === 'video' && tone === 'ema50' ? VIDEO_LOOK_EMA50_W : EMA_BOLD[tone].width}
                            vectorEffect="non-scaling-stroke" opacity={1} />
                ))))}
            </g>
          ) : null}
          {bold ? (
            <g className="pc-ema-cross-layer">
              {(layers.markers || []).map((m, mi) => {
                if (!isCross(m)) return null;
                const i = markerIndex(bars, m.date);
                if (i < 0) return null;
                return crossDiamond(m, mi, sx(i), bars[i]);
              })}
            </g>
          ) : null}

          {/* pointers: a label pushed off its level points back to it
            * (Ajay 2026-09-08: "These overlap, can you use some pointers") */}
          {labels
            .filter((l) => l.y0 != null && Math.abs(l.y - l.y0) >= 2)
            .map((l, li) => (
              <path key={`ld-${li}-${l.text}`} className="pc-leader"
                    d={`M${plotW},${l.y0} L${plotW + 3},${l.y}`}
                    stroke={l.color} strokeWidth={0.8} opacity={0.6} fill="none" />
            ))}

          {/* right-edge price labels, de-collided */}
          {labels.map((l, li) => (
            <text key={`lb-${li}-${l.text}`} x={plotW + 4} y={l.y + 3}
                  fontSize={LABEL_FS} fill={l.color}
                  fontWeight={l.bold ? 700 : 400}>{l.text}</text>
          ))}

          {/* month ticks */}
          {ticks.map((t) => (
            // A first-of-window "Aug '25" centered on bar 0 would clip at the
            // left edge — keep every label inside the plot.
            <text key={`tk-${t.i}`}
                  x={tickLabelX(tickX(t.i), t.label)}
                  y={SVG_H - 2}
                  fontSize="8.5" fill="var(--text-muted, #7c869b)"
                  textAnchor="middle">{t.label}</text>
          ))}

          {/* ── hover crosshair + readout ──────────────────────────────────
              Ajay 2026-08-19: "hover over prices at the level or something".
              The price chip in the gutter is the point — it answers "what
              price is my cursor on" for EVERY pixel, not just the handful of
              levels that earned a printed label. */}
          {hover ? (
            <g pointerEvents="none">
              <line x1={0} y1={hover.y} x2={plotW} y2={hover.y}
                    stroke="var(--text-muted, #94a3b8)" strokeWidth={0.7}
                    strokeDasharray="2,3" opacity={0.75} />
              {hIdx >= 0 ? (
                <line x1={sx(hIdx)} y1={PAD_Y}
                      x2={sx(hIdx)}
                      y2={hasVol ? pane.volBot : H - PAD_Y}
                      stroke="var(--text-muted, #94a3b8)" strokeWidth={0.7}
                      strokeDasharray="2,3" opacity={0.6} />
              ) : null}

              {/* price chip, in the gutter, sitting on the crosshair — only
                  over the price pane; the HUD names the volume */}
              {hPrice != null ? (
                <>
                  <rect x={plotW + 1} y={hover.y - 6.5} width={padR - 2} height={13}
                        rx={2.5} fill="var(--ink, #e7e7e7)" />
                  <text x={plotW + 4} y={hover.y + 3.2} fontSize="9.5"
                        fontWeight={700} fill="var(--bg-sunken, #0f1115)">
                    {hPrice.toFixed(2)}
                  </text>
                </>
              ) : null}

              {/* which level the cursor is standing on, if any */}
              {hBand ? (
                <text x={4} y={PAD_Y + 9} fontSize="9"
                      fill={BAND_FILL[hBand.kind] || 'var(--text-muted, #94a3b8)'}>
                  {bandText(hBand)}
                </text>
              ) : null}

              {/* the bar under the cursor */}
              {tip && tipLines.length ? (
                <g>
                  <rect x={tip.x} y={tip.y} width={TIP_W} height={TIP_H} rx={4}
                        fill="var(--bg-raised, #181c24)"
                        stroke="var(--rule, #2a2f3a)" strokeWidth={0.8}
                        opacity={0.97} />
                  {tipLines.map((ln, i) => (
                    <text key={ln + i} x={tip.x + 6} y={tip.y + 12 + i * 11}
                          fontSize="8.6"
                          fill={i === 0 ? 'var(--ink, #e7e7e7)'
                                        : 'var(--cm-slate, #8595ad)'}>
                      {ln}
                    </text>
                  ))}
                </g>
              ) : null}
            </g>
          ) : null}
        </>
  );

  /* 👀 chartOnly (Gajjala's Watch, 2026-11-15; Ajay: "Not the SEPA"): the chart alone in a plain tile — never a router
   * link, so no SEPA link anywhere; no head, no rungs, no footer, no ▸ more. */
  if (chartOnly) {
    return <div className="cm-tile cm-tile-chart-only"><svg {...svgProps}>{svgLayers}</svg></div>;
  }

  /* 🚩 onOpenView (spec ggcard3 §3.5): the same body inside a role="button" root instead of the router Link. Without it
   * the JSX below is today's, node for node (the SEPA link renders nothing). */
  const tileInner = (
      <>
        <div className="cm-tile-head">
          <div className="cm-tile-id">
            <b>{onOpenView ? <SymbolLink symbol={tile.symbol} /> : tile.symbol}</b>
            {/* 🔀 9/21 EMA cross blinker (Ajay 2026-11-15: "On All of the charts and also the tabs I need a new blinker
                to show me EMA uptrends 9 crossing over 21 EMA please.."): the SERVED block's dot, INLINE right after
                the symbol — a flex child of the wrapping head, never absolute, never over the svg (C9). The chartOnly
                path above renders none (the 👀 figcaption carries its dot). */}
            <EmaBlinkDot block={tile.ema_blink} testid={`ema-blink-dot-${tile.symbol}`} />
            {tile.name ? <span className="cm-tile-name">{tile.name}</span> : null}
            {/* What the company IS: theme, growth, promo origin, the served
                company facts. Never an entry read. */}
            <div className="cm-tile-ident">
              {theme ? <span className="cm-badge cm-badge-theme">{theme}</span> : null}
              {/* 🚀 Explosive Growth (Ajay 2026-09-11: "I am hoping this new
                  list will be considerd in all chart maps. Like in Deep demand
                  scan"). Every tile board renders through this component, so one
                  chip here lights up Back in Demand, Deep Demand, Quick Reversal,
                  Breaking, VCP and the rest. ⛔ tone when the trading engine will
                  refuse the name — good sales must not make it look clean. */}
              {skip.has('growth') ? null : <GrowthChip symbol={tile.symbol} />}
              {skip.has('promo') ? null : <PromoOriginChip symbol={tile.symbol} />}
              {/* 🩳 short interest (Ajay 2026-10-03: "add this field to all our
                  chart maps scan") — served chip text with its FINRA date. */}
              {skip.has('short') ? null : <ShortInterestChip symbol={tile.symbol} />}
              {/* 🔭 the served analyst rating and gap to the analyst target (2026-12-27). No `link`: the tile is one. */}
              {skip.has('analyst') ? null : <AnalystTargetChip symbol={tile.symbol} />}
              {/* 📰 overnight-news label (2026-12-20): only the reader's GET /chart-maps tiles carry the block. */}
              <NewsOvernightChip block={tile.news_overnight} />
              {ladder.ident.map(pill)}
            </div>
          </div>
          <div className="cm-tile-actions">
            {/* 🚩 the SEPA page link, FIRST, only when the body opens the ⤢ view (Ajay 2026-11-16: "Also put a SEPA page
              * link for it separaetely on the card"). The served tile.href (with its &tf=) — the target the whole card
              * had before; the click never reaches the root's onOpenView. */}
            {onOpenView ? (
              <Link to={withSource(tile.href, 'chart-maps', location.search)}
                    state={{ from: backTarget, label: 'Chart Maps' }}
                    className="cm-sepa-link"
                    data-testid={sepaLinkTestId(tile.symbol)}
                    aria-label={sepaLinkTitle(tile.symbol)}
                    title={sepaLinkTitle(tile.symbol)}
                    onClick={(e) => e.stopPropagation()}>
                {SEPA_LINK_LABEL}
              </Link>
            ) : null}
            {/* Ajay 2026-09-07: "One click and add to signals tab" — every card,
              * every board; the Signals tab reads the same store. */}
            {/* Ajay 2026-11-15: "can you add an add to watch list button on all the stocks to move them and also remove
              * button from watch list too." — ➕/➖ 👀 Gajjala's Watch, owner only (renders nothing for anyone else). */}
            <GgWatchButton symbol={tile.symbol} />
            {skip.has('watch') ? null : <SignalWatchButton symbol={tile.symbol} />}
            {/* Ajay 2026-11-09 (the ↗ button on a 🚩 card): "Instead of traderview I need yahoo finance link here" /
              * "To external ones please" — the external link-out is Yahoo's quote page (lib/yahooLink); the chart's
              * timeframe is not carried (Yahoo has no interval parameter). */}
            {/* Ajay 2026-11-23: "Also add traderview charts on charts please.. Yahoo has been hard to configure" — TV ↗
              * right BEFORE Yahoo ↗ (lib/tvChart), his own TradingView chart; the interval is the frame the served
              * tile.href carries (`&tf=`), none when it carries no known frame. */}
            <button type="button" className="cm-tv"
                    title={tvTitle(tile.symbol)}
                    aria-label={tvTitle(tile.symbol)}
                    data-testid={tvLinkTestId(tile.symbol)}
                    onClick={(e) => openTvChart(e, tile.symbol, tvTfFromHref(tile.href))}>
              {TV_LABEL}
            </button>
            <button type="button" className="cm-tv"
                    title={yahooTitle(tile.symbol)}
                    aria-label={yahooTitle(tile.symbol)}
                    onClick={(e) => openYahoo(e, tile.symbol)}>
              {YAHOO_LABEL}
            </button>
            {/* ⤢ the shared expanded chart (2026-12-29, spec shared-expand rev 2), owner only, on the frame the board
              * hands over (expandTf), else the one the served tile.href carries. Inside the tile's Link like its neighbours: the click never follows it. Not on a card
              * whose body already opens the ⤢ view. */}
            {onOpenView ? null : <ExpandButton symbol={tile.symbol} tf={expandTf ?? tvTfFromHref(tile.href)} from="Chart card" />}
          </div>
        </div>

        {entryHas || priceHas ? (
          <div className="cm-rungs">
            {/* ① ENTRY — can I enter? 🎯 first, then the served verdicts and
                vetoes (warn → good → muted), then the zone pill ONLY when it
                disagrees with the board's premise (amber, his call #4). */}
            {entryHas ? (
              <div className="cm-rung cm-rung-entry">
                <span className="cm-rung-tag">ENTRY</span>
                <div className="cm-rung-items">
                  {/* 🎯 The ENTERABLE read (2026-09-15). Ajay: "I only wanna see
                      the stocks that are enterable." Prop-fed off the tile,
                      exactly like the 🧨 chip — nothing here decides the
                      verdict. The n/a kind folds into READS. */}
                  {ladder.enterableOnFace ? enterableChip : null}
                  {ladder.entryNotes.map((n, i) => (
                    <span key={`n-${i}-${n}`} className="cm-rung-note">{`\u00B7 ${n}`}</span>
                  ))}
                  {ladder.entry.map(pill)}
                  {ladder.zone && ladder.zone.onFace ? zonePill : null}
                </div>
              </div>
            ) : null}
            {/* ② PRICE — where is it now? Position pills, the approach LINE in
                its served tone, the ⚡ momentum burst, then tape and money. */}
            {priceHas ? (
              <div className="cm-rung cm-rung-price">
                <span className="cm-rung-tag">PRICE</span>
                <div className="cm-rung-items">
                  {ladder.price.map(pill)}
                  {/* 🔑 Key level (2026-09-25): the served chip, only while
                      the price is through a level now or after it CLOSED
                      through one. Display only — UNMEASURED. */}
                  {ladder.keyLevel ? (
                    <span className={`cm-badge cm-badge-${ladder.keyLevel.tone} cm-keylevel`}>
                      {ladder.keyLevel.text}
                    </span>
                  ) : null}
                  {ladder.approach ? (
                    <span className={`cm-approach cm-approach-${ladder.approach.tone}`}>
                      {ladder.approach.text}
                    </span>
                  ) : null}
                  {/* ⚡ Momentum burst (Ajay 2026-09-24: "Pin + badge, hide
                      nothing"). Served per tile by chart_maps/board.attach_burst
                      and handed down by the page only while its checkbox is
                      ticked. Renders nothing unless the server said ⚡. UNMEASURED. */}
                  <MomentumBurstChip read={burst} />
                  {ladder.priceAfter.map(pill)}
                </div>
              </div>
            ) : null}
          </div>
        ) : null}

        <svg {...svgProps}>{svgLayers}</svg>
        {/* 🔀 the served blinker sentence, verbatim, right under the chart (nothing when the block does not blink). */}
        <EmaBlinkLine block={tile.ema_blink} sym={tile.symbol} />

        {setupHas || planHas || timingHas ? (
          <div className="cm-rungs">
            {/* SETUP — pattern tabs only: the why line when it is not a copy of
                the PRICE line, the stats no rung claims, and every served badge
                the ladder does not know (the safety net — on the face, never
                in the fold). */}
            {setupHas ? (
              <div className="cm-rung cm-rung-setup">
                <span className="cm-rung-tag">SETUP</span>
                <div className="cm-rung-items">
                  {ladder.why ? <div className="cm-tile-why">{ladder.why}</div> : null}
                  {ladder.setup.badges.map(pill)}
                  {ladder.setup.stats.length ? (
                    <div className="cm-kv">{ladder.setup.stats.map((st, i) => kv(st, i))}</div>
                  ) : null}
                </div>
              </div>
            ) : null}
            {/* ③ PLAN — buy zone / entry, stop, target, R:R, room, printed as
                text whether or not the Trade-lines box draws them (his call
                #2), then the served room pills and the 🪜 line. */}
            {planHas ? (
              <div className="cm-rung cm-rung-plan">
                <span className="cm-rung-tag">PLAN</span>
                <div className="cm-rung-items">
                  {planRows.length || (ladder.plan.lastOnFace && last) ? (
                    <div className="cm-kv">
                      {planRows.map((r, i) => kv(r.st, i, r.wide))}
                      {ladder.plan.lastOnFace && last ? lastStat : null}
                    </div>
                  ) : null}
                  {ladder.plan.pills.map(pill)}
                  {/* 🪜 The BAND STRUCTURE read (2026-09-16). Ajay: "prioritize
                      stock by the thinnest over head or Supply zone". Prop-fed;
                      it prints the server's own sentence, so this file derives
                      no percentage. The `Bands` stat that repeats it word for
                      word is not printed a second time. */}
                  {showBand ? <BandStructureChip read={tile.band_structure} study={bandStudy} /> : null}
                </div>
              </div>
            ) : null}
            {/* ④ TIMING — fresh or stale: dwell, back in, then the study run
                (KC, then AMD, then the raids chip that expands it), then ▸ more.
                The study verdicts sit HERE, not in ENTRY: both reads are
                MEASURED INVERTED and must not look like an entry trigger. */}
            {timingHas ? (
              <div className="cm-rung cm-rung-timing">
                <span className="cm-rung-tag">TIMING</span>
                <div className="cm-rung-items cm-tile-badges">
                  {ladder.timing.badges.map(pill)}
                  {ladder.timing.mergedBoard ? (
                    <span className="cm-stat"><span className="cm-stat-v">{ladder.timing.mergedBoard}</span></span>
                  ) : null}
                  {ladder.timing.stats.map((st, i) => (
                    <span key={`${i}-${st.k}`} className="cm-stat">
                      <span className="cm-stat-k">{st.k}</span>
                      <span className="cm-stat-v">{st.v}</span>
                    </span>
                  ))}
                  {studyRun}
                  {ladder.moreCount > 0 ? (
                    <button type="button"
                            className={`cm-badge cm-badge-more${warnN ? ' cm-badge-more-warn' : ''}`}
                            aria-expanded={more} aria-controls={moreId} title={moreTitle}
                            onClick={(e) => { e.preventDefault(); e.stopPropagation(); setMoreOv(!more); }}>
                      {more ? '\u25BE less' : `\u25B8 more \u00B7 ${ladder.moreCount}${warnN ? ` \u00B7 \u26A0${warnN}` : ''}`}
                    </button>
                  ) : null}
                </div>
              </div>
            ) : null}
          </div>
        ) : null}

        {/* ▸ more — labelled groups, each drawn only when it has items. HIDDEN,
            never unmounted: every folded read stays in the DOM. */}
        {ladder.moreCount > 0 ? (
          <div id={moreId} className="cm-more" hidden={!more}>
            {FOLD_GROUPS.filter((g) => ladder.more[g].length > 0).map((g) => {
              const items = ladder.more[g];
              const stats = items.filter((it) => it.stat || it.slot === 'last');
              const chips = items.filter((it) => !(it.stat || it.slot === 'last'));
              return (
                <div key={g} className="cm-more-group">
                  <span className="cm-rung-tag">{FOLD_LABEL[g]}</span>
                  <div className="cm-rung-items">
                    {stats.length ? (
                      <div className="cm-kv">
                        {stats.map((it, i) => (it.stat ? kv(it.stat, i)
                          : <Fragment key={`last-${i}`}>{lastStat}</Fragment>))}
                      </div>
                    ) : null}
                    {chips.map(foldItem)}
                  </div>
                </div>
              );
            })}
          </div>
        ) : null}
      </>
  );

  if (onOpenView) {
    /* [C5] a keydown that bubbled from a focused inner link / button (the SEPA link, Yahoo, ➕ Watch, ▸ more) is left
     * alone: Enter on the SEPA link navigates, Enter on a button does its own thing. Only a key ON the root opens. */
    const onRootKey = (e: KeyboardEvent<HTMLDivElement>) => {
      if (e.target !== e.currentTarget) return;
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        onOpenView(tile.symbol);
      }
    };
    return (
      <div className="cm-tile cm-tile-openview" role="button" tabIndex={0}
           aria-label={openViewTitle(tile.symbol)}
           data-testid={openViewTestId(tile.symbol)}
           onClick={() => onOpenView(tile.symbol)}
           onKeyDown={onRootKey}>
        {tileInner}
      </div>
    );
  }

  return (
    <Link
      to={withSource(tile.href, 'chart-maps', location.search)}
      state={{ from: backTarget, label: 'Chart Maps' }}
      style={{ textDecoration: 'none', color: 'inherit', display: 'block' }}
      aria-label={`${tile.symbol} — open SEPA detail`}
    >
      <div className="cm-tile">{tileInner}</div>
    </Link>
  );
});
