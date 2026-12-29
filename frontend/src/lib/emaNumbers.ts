/* The last EMA 9 and EMA 21 of a Watch List chart, as numbers on screen (2026-12-28, spec ema-overlay addendum 2 §3.1).
 *
 * Two shapes. (1) The chips of a chart that can draw the lines: the number stays when its line is switched off. (2) A pair
 * for a chart that keeps its own lines only: text, never a line. A number always belongs to the frame on screen; a missing
 * one says why. Dates are cut from the served stamp, never parsed: a parse would read the browser's own zone. */
import { EMA_FAST, EMA_SLOW, emaSeries } from './ema';
import { EMA_TRIO, type EmaPeriod } from './emaTrio';
import { emaNote, emaStates, withEmaOverlay, type EmaState } from './emaOverlay';
import type { CmTile } from './chartMaps';
import { parseSstEmaRead } from './sstCharts';

const ALL: ReadonlySet<EmaPeriod> = new Set(EMA_TRIO.map((s) => s.period));
const PAIR: ReadonlySet<EmaPeriod> = new Set<EmaPeriod>([EMA_FAST, EMA_SLOW]);
const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);

/** lib/emaOverlay's states, with the number of a switched-off line filled in. The state stays `off`. Takes the tile BEFORE
 *  the merge: after it, an off line has no values left. */
export function emaStatesWithNumbers(tile: CmTile, on: ReadonlySet<EmaPeriod>): EmaState[] {
  const all = emaStates(tile, ALL);
  return emaStates(tile, on).map((s, i) => (s.state === 'off' ? { ...s, last: all[i].last } : s));
}

/** Why a switched-off 9 or 21 has no number (emaNote's own sentence; the legend prints it for a line that is on). Never
 *  for the 50. */
export function emaMissingNotes(tile: CmTile, on: ReadonlySet<EmaPeriod>, frame: string, served: boolean): string[] {
  return emaStates(tile, ALL).filter((s) => PAIR.has(s.period) && !on.has(s.period) && s.last === null)
    .map((s) => emaNote(s, frame, served)).filter((n): n is string => n !== null);
}

/** The stamp of the bar that holds the last 9 / 21 value, the older one if they differ. Null when neither has a number. */
export function emaAsOf(tile: CmTile): string | null {
  const curves = withEmaOverlay(tile, ALL).curves ?? [];
  const at = emaStates(tile, ALL).filter((s) => PAIR.has(s.period) && s.last !== null).map((s) => {
    const values = curves.find((c) => c.tone === `ema${s.period}`)?.values ?? [];
    let i = values.length - 1;
    while (i >= 0 && !fin(values[i])) i -= 1;
    return i;
  });
  return at.length ? tile.bars[Math.min(...at)]?.t ?? null : null;
}

const cut = (stamp: string | null) => /^\d{4}-(\d{2}-\d{2})(?:[ T](\d{2}:\d{2}))?/.exec(stamp ?? '');

/** '2026-12-28' → 'through the 12-28 close'; '2026-12-28 19:20' → 'last bar 12-28 19:20 ET' (a served stamp is ET). */
export function emaAsOfText(stamp: string | null): string | null {
  const m = cut(stamp);
  return m && (m[2] ? `last bar ${m[1]} ${m[2]} ET` : `through the ${m[1]} close`);
}

/** The one muted tail under chips of several frames: '5-min 12-28 15:55 ET · Daily 12-28'. One frame reads as emaAsOfText. */
export function emaAsOfTail(rows: ReadonlyArray<{ frame: string; asOf: string | null }>): string | undefined {
  if (rows.length < 2) return emaAsOfText(rows[0]?.asOf ?? null) ?? undefined;
  return rows.flatMap((r) => {
    const m = cut(r.asOf);
    return m ? [`${r.frame} ${m[1]}${m[2] ? ` ${m[2]} ET` : ''}`] : [];
  }).join(' · ') || undefined;
}

/** `asOf` = the finished words of the as-of; `why` = the reason a number is missing. */
export type EmaPair = { frame: string; ema9: number | null; ema21: number | null; asOf: string | null; why: string | null };

const none = (frame: string, why: string): EmaPair => ({ frame, ema9: null, ema21: null, asOf: null, why });
const CLOSE_MISSING = 'a close is missing on this chart';

/** Nothing usable was served for this frame. */
export const emaPairMissing = (frame: string): EmaPair => none(frame, 'not served');

/** From the chart's own closes. One number needs `period` closes (a line would need one more). */
export function emaPairFromBars(frame: string, bars: ReadonlyArray<{ t: string; c: number }>): EmaPair {
  if (!bars.length) return none(frame, 'no bars on this chart');
  const closes = bars.map((b) => b.c);
  if (!closes.every(fin)) return none(frame, CLOSE_MISSING);
  const last = (p: number) => emaSeries(closes, p)[closes.length - 1];
  const ema9 = last(EMA_FAST), ema21 = last(EMA_SLOW);
  const short = [EMA_FAST, EMA_SLOW].filter((p) => closes.length < p);
  return {
    frame, ema9, ema21, asOf: ema9 === null ? null : emaAsOfText(bars[bars.length - 1].t),
    why: short.length ? `needs ${short.join(' and ')} bars, this chart has ${closes.length}` : null,
  };
}

/** From the 9 and 21 the chart draws: `curves` only, never a line served beside them that this chart does not draw. */
export function emaPairFromCurves(frame: string, tile: CmTile): EmaPair {
  if (!tile.bars.every((b) => fin(b.c))) return none(frame, CLOSE_MISSING);
  const drawn: CmTile = { ...tile, ema_overlay: null };
  const [ema9, ema21] = [EMA_FAST, EMA_SLOW].map((p) => emaStates(drawn, PAIR).find((s) => s.period === p)?.last ?? null);
  return {
    frame, ema9, ema21, asOf: emaAsOfText(emaAsOf(drawn)),
    why: ema9 === null || ema21 === null ? 'not enough history stored for this chart' : null,
  };
}

/** From Minervini's `ema_read`, computed on the server from the full stored frame. Unknown shape → null. */
export function emaPairFromServed(raw: unknown): EmaPair | null {
  const r = parseSstEmaRead(raw);
  if (!r) return null;
  const day = cut(r.as_of)?.[1];
  const periods = day ? `${r.n} completed ${r.unit}${r.n === 1 ? '' : 's'} through ${day}` : null;
  return { frame: r.frame, ema9: r.ema9, ema21: r.ema21, asOf: r.unit === 'day' ? emaAsOfText(r.as_of) : periods, why: r.why };
}
