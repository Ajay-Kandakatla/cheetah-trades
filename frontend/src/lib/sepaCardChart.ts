/* sepaCardChart — the 1-year chart on every /sepa card (Ajay 2026-12-18: "Can you just put the charts on this please
 * from 1 year like duam momentum tab"). Spec: docs/sepa/sepa_card_charts_2026_12_18.md.
 *
 * Pure. The tile is SERVED by GET /chart-maps/card-charts (backend/chart_maps/card_charts.py), drawn from the cached
 * daily frame by the board's own helpers in the 🏎️ Dual Momentum order; this file only guards its shape, filters it
 * through the ONE overlay filter with the DM defaults, and adds the card's own marks from fields the card already
 * holds (pivotTiming's PIVOT / STOP, the 🆕 turn date).
 *
 * It must NOT import PatternChart: that would pull the chart into the card's chunk (the lazy SepaCardChart is the only
 * importer on this path). So the two size numbers are retyped here and a test pins them to PatternChart's. */
import type { CmBand, CmBar, CmCurve, CmLine, CmMarker, CmTile } from './chartMaps';
import { pxText } from './chartMaps';
import { defaultHidden, filterTile } from './chartOverlays';
import type { ServedVolAvg } from './volumePane';
import type { SepaCandidate } from '../hooks/useSepa';
import { parseDailyRange, type DailyRange } from './dailyRange';
import { alignEmaOverlay } from './emaNumbers';
import { EMA_SCOPE_DEFAULT, withEmaOverlay } from './emaOverlay';
import type { EmaPeriod } from './emaTrio';
import { pivotTiming } from './pivotTiming';
import { isNewStage2, stageTurnLabel, validTurn } from './stageTurn';

export const SEPA_CARD_CHARTS_FEATURE_ID = 'sepa-card-charts-2026-12-18';
/** Pinned to PatternChart's PATTERN_CHART_VIEW_W by test (sepaCardChart.test.ts / SepaCardChart.test.tsx). */
export const CARD_CHART_VIEW_W = 620;
/** Pinned to PatternChart's default `height` by test. */
export const CARD_CHART_H = 190;
/** localStorage: 'on' | 'off'. Anything but 'off' reads as on. */
export const CARD_CHARTS_LS_KEY = 'sepa_card_charts';
/** PatternChart draws this marker kind as the 🆕 turn line (label at the bottom, on the side with room). */
export const STAGE_TURN_MARKER_KIND = 'stage_turn';
export const CHARTS_PAST_SCAN_TITLE = 'Charts show today\'s prices — off while a past scan is open';

export type ServedCardTile = Pick<CmTile, 'symbol' | 'bars' | 'bands' | 'lines' | 'curves' | 'markers'>
  & { vol_avg?: ServedVolAvg | null; ema_overlay?: CmCurve[];
    /** 2026-12-30 (spec atr9-adr9): the served ATR9 / ADR9 block; the key is there only when served. */
    daily_range?: DailyRange | null };

function isObj(v: unknown): v is Record<string, unknown> {
  return v != null && typeof v === 'object' && !Array.isArray(v);
}
function fin(v: unknown): v is number {
  return typeof v === 'number' && Number.isFinite(v);
}
function goodBar(b: unknown): b is CmBar {
  return isObj(b) && typeof b.t === 'string' && fin(b.o) && fin(b.h) && fin(b.l) && fin(b.c);
}
function arr<T>(v: unknown): T[] {
  return Array.isArray(v) ? (v as T[]) : [];
}

/** The served tile, or null when nothing can be drawn.
 *
 *  A bad bar (no string `t`, or a non-finite o/h/l/c) is dropped TOGETHER WITH the same index of every positional
 *  array — each curve's `values` (`curves`, `ema_overlay`) and `vol_avg.values` are one value per bar, so dropping the bar alone would shift
 *  every average one bar left. A positional array whose length is not the original bar count cannot be aligned: when
 *  a bar is dropped that curve is removed whole and `vol_avg` becomes null. With no bad bar every array passes through
 *  at its own length. Markers join by date and lines / bands are prices, so they are untouched. Never mutates `x`. */
export function validServedTile(x: unknown): ServedCardTile | null {
  if (!isObj(x)) return null;
  const raw = x.bars;
  if (!Array.isArray(raw) || raw.length === 0) return null;
  const n = raw.length;
  const keep: number[] = [];
  for (let i = 0; i < n; i += 1) if (goodBar(raw[i])) keep.push(i);
  if (keep.length === 0) return null;
  const dropped = keep.length !== n;

  const curves: CmCurve[] = [];
  for (const c of arr<unknown>(x.curves)) {
    if (!isObj(c) || !Array.isArray(c.values)) continue;
    if (!dropped) { curves.push(c as unknown as CmCurve); continue; }
    if (c.values.length !== n) continue;
    const vals = c.values as (number | null)[];
    curves.push({ ...(c as unknown as CmCurve), values: keep.map((i) => vals[i]) });
  }

  let volAvg: ServedVolAvg | null = null;
  const va = x.vol_avg;
  if (isObj(va) && Array.isArray(va.values)) {
    if (!dropped) volAvg = va as unknown as ServedVolAvg;
    else if (va.values.length === n) {
      const vals = va.values as (number | null)[];
      volAvg = { ...(va as unknown as ServedVolAvg), values: keep.map((i) => vals[i]) };
    }
  }

  const emas = alignEmaOverlay(x.ema_overlay, n, dropped ? keep : undefined);

  return {
    symbol: typeof x.symbol === 'string' ? x.symbol : '',
    bars: dropped ? keep.map((i) => raw[i] as CmBar) : (raw.slice() as CmBar[]),
    bands: arr<CmBand>(x.bands).slice(),
    lines: arr<CmLine>(x.lines).slice(),
    curves,
    markers: arr<CmMarker>(x.markers).slice(),
    vol_avg: volAvg,
    ...(emas ? { ema_overlay: emas } : {}),
    ...('daily_range' in x ? { daily_range: parseDailyRange(x.daily_range) } : {}),
  };
}

function positive(v: unknown): v is number {
  return fin(v) && v > 0;
}

/** The card's own marks. PIVOT / STOP are the PivotMeter's pair from `pivotTiming(row)` and only when the row has a
 *  setup — drawn exactly as the card prints them, extended or not, stop above the pivot or not (HIS CALL 15 / 16).
 *  Labels and tones follow the Strong VCP tile (board.py). The 🆕 marker shows only when the card's 🆕 tag does. */
export function cardChartMarks(row: SepaCandidate): { lines: CmLine[]; markers: CmMarker[] } {
  const lines: CmLine[] = [];
  const markers: CmMarker[] = [];
  const pt = pivotTiming(row);
  if (pt.hasSetup) {
    if (positive(pt.pivot)) lines.push({ price: pt.pivot, label: `PIVOT ${pxText(pt.pivot)}`, tone: 'buy' });
    if (positive(pt.stop)) lines.push({ price: pt.stop, label: `STOP ${pxText(pt.stop)}`, tone: 'stop' });
  }
  const turn = isNewStage2(row) ? validTurn((row as { stage_turn?: unknown }).stage_turn) : null;
  if (turn) {
    markers.push({ date: turn.entered_date, kind: STAGE_TURN_MARKER_KIND, label: `🆕 ${stageTurnLabel(turn)}` });
  }
  return { lines, markers };
}

/** The tile PatternChart draws: the DM default filter FIRST, then the card's marks — so the hidden-by-default "trade"
 *  family (a served buy / stop line) never strips the card's own PIVOT / STOP. Never mutates `served` (it lives in a
 *  shared cache). EMA 9 / 21 / 50 (2026-12-28): the ones in `on` are merged in; on a chart this small the 21 and 50 print no
 *  number, the 9 keeps the label it had. */
export function cardChartTile(
  served: ServedCardTile, row: SepaCandidate, on: ReadonlySet<EmaPeriod> = new Set(EMA_SCOPE_DEFAULT.sepa_card),
): CmTile {
  const base: CmTile & { vol_avg?: ServedVolAvg | null } = {
    symbol: served.symbol,
    href: '',
    bars: served.bars,
    bands: served.bands,
    lines: served.lines,
    markers: served.markers,
    curves: served.curves,
    stats: [],
    why: '',
    vol_avg: served.vol_avg ?? null,
    ...(served.ema_overlay ? { ema_overlay: served.ema_overlay } : {}),
  };
  const f = filterTile(withEmaOverlay(base, on), defaultHidden());
  const marks = cardChartMarks(row);
  return {
    ...f,
    curves: (f.curves || []).map((c) => (c.tone === 'ema21' || c.tone === 'ema50' ? { ...c, noLabel: true as const } : c)),
    lines: [...(f.lines || []), ...marks.lines],
    markers: [...(f.markers || []), ...marks.markers],
  };
}

/** A name with less than the full window. null when it has the full window (or more). */
export function shortHistoryNote(nBars: number, fullBars: number): string | null {
  if (!fin(nBars) || !fin(fullBars) || nBars >= fullBars) return null;
  return `${nBars} sessions of history — under 1 year.`;
}

/** Only for a symbol the server lists in `missing` (no cached frame at all). */
export function emptyNote(symbol: string): string {
  return `No price history for ${symbol} yet — no chart.`;
}

export const ERROR_NOTE = 'Chart did not load — retrying.';

export function loadChartsOn(): boolean {
  try {
    return window.localStorage.getItem(CARD_CHARTS_LS_KEY) !== 'off';
  } catch {
    return true;
  }
}

export function saveChartsOn(on: boolean): void {
  try {
    window.localStorage.setItem(CARD_CHARTS_LS_KEY, on ? 'on' : 'off');
  } catch {
    /* per-viewer convenience only */
  }
}
