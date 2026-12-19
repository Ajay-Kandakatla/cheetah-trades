/* ⇄ TV-style chart — a LOCKED preset (2026-12-18, spec big winners rev 1 §3.7, WP-3 fe-chart).
 *
 * The 🏆 Big winners page draws each name on the house TV-style chart, opened the same way every time: the daily frame,
 * the Trend Template's three simple averages (50 / 150 / 200) + volume, the page's own marks (first listing, carried
 * from before the year, the level, the peak), and the first view starting at the page's date. A preset is LOCKED: the
 * frame and the indicator list are never read from nor written to the global store (his 👀 Watch charts keep their own),
 * and one live read + the one warm page are enough (no re-read chain).
 *
 * [C2] The live read serves only the newest bars; the warm history page arrives as a PREPEND. So the view is decided by
 * `tvcPresetView` on every pass: `settled` = the held bars reach the date, or there is no older bar to wait for. The chart
 * applies it on the fresh pass and once more when it settles / the warm page prepends — then never again.
 *
 * Pure: no React, no storage, no clock. Display only — nothing here rings, gates, sorts or adds a name. UNMEASURED. */
import type { TvcBar, TvcTf } from './tvcBars';
import { tvcEditInd, tvcNewInd, type TvcInd } from './tvcIndicators';

export type TvcMarkTone = 's2' | 'dm' | 'carry' | 'level' | 'peak';
export type TvcMark = { date: string; text: string; tone: TvcMarkTone };
export type TvcPreset = {
  /** The locked frame. */
  tf: TvcTf;
  /** The locked list — never read from / written to the global store. */
  inds: ReadonlyArray<TvcInd>;
  marks?: ReadonlyArray<TvcMark>;
  /** ISO date: the first view starts at the first bar on / after it. */
  viewFrom?: string | null;
  /** false → one live read (+ the one warm page), no re-read chain. */
  poll?: boolean;
};

/** The Trend Template's three averages. */
export const TVC_DAILY_MA_LENS = [50, 150, 200] as const;
/** One stable object for useTvcBars' fifth argument. */
export const TVC_NO_POLL = { poll: false } as const;

/** Three 'sma' built by the add menu's own rule (tvcNewInd — ids and colours never drift from the menu), their lengths
 *  set by tvcEditInd, then one 'vol'. */
export const TVC_PRESET_DAILY_INDS: ReadonlyArray<TvcInd> = (() => {
  let have: TvcInd[] = [];
  for (const len of TVC_DAILY_MA_LENS) {
    const i = tvcNewInd('sma', have);
    if (i) have = tvcEditInd(have.concat([i]), i.id, { len });
  }
  const v = tvcNewInd('vol', have);
  return v ? have.concat([v]) : have;
})();

/** DRAWING — MINE: the five mark colours. */
export const TVC_MARK_S2_COLOR = '#22c55e';
export const TVC_MARK_DM_COLOR = '#38bdf8';
export const TVC_MARK_CARRY_COLOR = '#94a3b8';
export const TVC_MARK_LEVEL_COLOR = '#f59e0b';
export const TVC_MARK_PEAK_COLOR = '#f43f5e';

const ISO_RE = /^(\d{4})-(\d{2})-(\d{2})$/;

/** An ISO date → Date.UTC midnight in seconds (a 1D bar's `x`); a malformed or unreal date → null. */
export function tvcDateX(iso: unknown): number | null {
  if (typeof iso !== 'string') return null;
  const m = ISO_RE.exec(iso);
  if (!m) return null;
  const y = Number(m[1]), mo = Number(m[2]), d = Number(m[3]);
  const ms = Date.UTC(y, mo - 1, d);
  const t = new Date(ms);
  if (t.getUTCFullYear() !== y || t.getUTCMonth() !== mo - 1 || t.getUTCDate() !== d) return null;
  return ms / 1000;
}

/** [C2] The preset's first view on these bars. No date → the fallback, settled. No bars → the fallback, not settled.
 *  Else viewBars = the bars on / after the date (none → the fallback); settled = the held bars reach the date or there
 *  is no older bar to wait for. */
export function tvcPresetView(bars: ReadonlyArray<TvcBar>, viewFrom: string | null | undefined, fallback: number,
  hasMore: boolean): { viewBars: number; settled: boolean } {
  const x0 = tvcDateX(viewFrom);
  if (x0 === null) return { viewBars: fallback, settled: true };
  if (!bars.length) return { viewBars: fallback, settled: false };
  let n = 0;
  for (const b of bars) if (b.x >= x0) n += 1;
  return { viewBars: n > 0 ? n : fallback, settled: bars[0].x <= x0 || !hasMore };
}

export type TvcMarkerPoint = {
  time: number; position: 'aboveBar' | 'belowBar'; shape: 'arrowUp' | 'arrowDown' | 'circle'; color: string; text: string;
};

const STYLE: Record<TvcMarkTone, { position: TvcMarkerPoint['position']; shape: TvcMarkerPoint['shape']; color: string }> = {
  s2: { position: 'belowBar', shape: 'arrowUp', color: TVC_MARK_S2_COLOR },
  dm: { position: 'belowBar', shape: 'arrowUp', color: TVC_MARK_DM_COLOR },
  carry: { position: 'belowBar', shape: 'circle', color: TVC_MARK_CARRY_COLOR },   // on the list before the year: no entry arrow
  level: { position: 'aboveBar', shape: 'circle', color: TVC_MARK_LEVEL_COLOR },
  peak: { position: 'aboveBar', shape: 'arrowDown', color: TVC_MARK_PEAK_COLOR },
};

/** The marks → engine markers. A mark is kept only on a bar whose `x` is its date exactly (never moved to a neighbouring
 *  day); marks on the same bar and side merge (texts joined ' · ' in input order, the first mark's shape and colour);
 *  ascending by time. */
export function tvcMarkers(bars: ReadonlyArray<TvcBar>, marks: ReadonlyArray<TvcMark> | null | undefined): TvcMarkerPoint[] {
  if (!marks || !marks.length || !bars.length) return [];
  const xs = new Set(bars.map((b) => b.x));
  const byKey = new Map<string, TvcMarkerPoint>();
  for (const m of marks) {
    if (!m || typeof m !== 'object') continue;
    const st = STYLE[m.tone];
    const x = tvcDateX(m.date);
    if (!st || x === null || !xs.has(x)) continue;
    const k = `${x}|${st.position}`;
    const cur = byKey.get(k);
    const text = typeof m.text === 'string' ? m.text : '';
    if (cur) cur.text = [cur.text, text].filter(Boolean).join(' · ');
    else byKey.set(k, { time: x, position: st.position, shape: st.shape, color: st.color, text });
  }
  return Array.from(byKey.values()).sort((a, b) => a.time - b.time || (a.position < b.position ? -1 : a.position > b.position ? 1 : 0));
}

/* ── [axis 2026-12-19] the preset's price axis never shows a price below 0 ──
 * The price scale keeps the volume band as a scaleMargins.bottom and the engine labels that band by extending the price
 * line below the lowest low — on a big winner (2 → 60) the band reads -20 / -60. The preset keeps today's margins,
 * autoscale and marks (the first-listing mark stays above the band) and only blanks a label below 0: the candles'
 * priceFormat is a custom one with the house precision (ggrcPrecision). Display only. Without a preset nothing here is
 * called. */

/** The preset's candle priceFormat: the given precision / minMove; a price below 0 (or non-finite) → '' (no label). */
export function tvcPresetPriceFormat(prec: { precision: number; minMove: number }): {
  type: 'custom'; minMove: number; formatter: (p: number) => string;
} {
  const d = Number.isInteger(prec.precision) && prec.precision >= 0 && prec.precision <= 100 ? prec.precision : 2;
  const mm = Number.isFinite(prec.minMove) && prec.minMove > 0 ? prec.minMove : Number((10 ** -d).toFixed(d));
  return { type: 'custom', minMove: mm, formatter: (p: number) => (Number.isFinite(p) && p >= 0 ? p.toFixed(d) : '') };
}
