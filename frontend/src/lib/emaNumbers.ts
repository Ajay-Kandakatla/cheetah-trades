/* The last EMA 9 / 21 / 50 of a chart, as numbers on screen (2026-12-28, spec ema-overlay addendum 2 §3.1; all-charts §3.7).
 *
 * Two shapes. (1) Chips: the number stays when its line is switched off. (2) A text pair, for the Luk card with no chart
 * block. A number always belongs to the frame on screen; a missing one says why. Dates are cut from the served stamp, never
 * parsed: a parse would read the browser's own zone. */
import { EMA_FAST, EMA_SLOW } from './ema';
import { EMA_TRIO, isEmaTone, type EmaPeriod } from './emaTrio';
import { emaNote, emaStates, withEmaOverlay, type EmaState } from './emaOverlay';
import type { CmCurve, CmTile } from './chartMaps';
import type { SstEmaRead } from './sstCharts';

const ALL: ReadonlySet<EmaPeriod> = new Set(EMA_TRIO.map((s) => s.period));
const PAIR: ReadonlySet<EmaPeriod> = new Set<EmaPeriod>([EMA_FAST, EMA_SLOW]);
const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);

/** A served `ema_overlay`, one value per DRAWN bar. `n` = the served bars, `keep` = the indexes of the ones drawn (absent =
 *  all): a dropped bar takes its own value with it, so nothing shifts. A curve that does not fit the served bars one to one
 *  cannot be placed and is left out. No list served → undefined (nobody tried), never []. */
export function alignEmaOverlay(raw: unknown, n: number, keep?: ReadonlyArray<number>): CmCurve[] | undefined {
  if (!Array.isArray(raw)) return undefined;
  return (raw as CmCurve[]).filter((c) => isEmaTone(c?.tone) && Array.isArray(c.values) && c.values.length === n)
    .map((c) => (keep ? { ...c, values: keep.map((i) => c.values[i]) } : c));
}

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

/** What stands under one chart: the chips of its frame, their as-of, and the reasons the legend does not print itself. */
export type EmaChipsView = { rows: Array<{ frame: string; states: EmaState[]; served: true }>; tail?: string; notes: string[] };

const PERIODS: Record<SstEmaRead['unit'], string> = { day: 'closed daily bars', week: 'unbroken completed weeks', month: 'unbroken completed months' };

/** `read` = Minervini's served `ema_read` (null = none came with the chart): its candles can hold an unfinished week or
 *  month that no average reads, so the as-of and the counts are the server's, never read off the bars. */
export function emaChips(tile: CmTile, on: ReadonlySet<EmaPeriod>, frame: string, read?: SstEmaRead | null): EmaChipsView {
  const states = emaStatesWithNumbers(tile, on);
  const view = (s: EmaState[], notes: string[], tail?: string): EmaChipsView => ({ rows: [{ frame, states: s, served: true }], tail, notes });
  if (read === undefined) return view(states, emaMissingNotes(tile, on, frame, true), emaAsOfTail([{ frame, asOf: emaAsOf(tile) }]));
  if (read === null) return view(states, emaMissingNotes(tile, on, frame, true));
  const why = (p: EmaPeriod) => (read.n < p ? `needs ${p} ${PERIODS[read.unit]}, ${read.n} on file`
    : read.why ?? (read.n === p ? 'starts on the next bar' : null));
  const told = new Map(states.filter((s) => s.last === null && (s.state !== 'off' || PAIR.has(s.period)))
    .flatMap((s) => { const w = why(s.period); return w ? [[s.period, `${frame} EMA ${s.period}: ${w}`] as const] : []; }));
  const day = cut(read.as_of)?.[1];
  const asOf = read.unit === 'day' ? emaAsOfText(read.as_of)
    : day ? `${read.n} completed ${read.unit}${read.n === 1 ? '' : 's'} through ${day}` : null;
  return view(
    // 'told' = no line, and the reason is in `notes`: the legend's own "not enough history" would say it a second time.
    states.map((s) => (s.state === 'short' && told.has(s.period) ? { ...s, state: 'told' as unknown as EmaState['state'] } : s)),
    [...told.values(), ...emaMissingNotes(tile, new Set([...on, ...told.keys()]), frame, true)],
    (states.some((s) => s.last !== null) && asOf) || undefined,
  );
}

/** `asOf` = the finished words of the as-of; `why` = the reason a number is missing. */
export type EmaPair = { frame: string; ema9: number | null; ema21: number | null; asOf: string | null; why: string | null };

/** From the 9 and 21 the chart draws: `curves` only, never a line served beside them that this chart does not draw. */
export function emaPairFromCurves(frame: string, tile: CmTile): EmaPair {
  if (!tile.bars.every((b) => fin(b.c))) return { frame, ema9: null, ema21: null, asOf: null, why: 'a close is missing on this chart' };
  const drawn: CmTile = { ...tile, ema_overlay: null };
  const [ema9, ema21] = [EMA_FAST, EMA_SLOW].map((p) => emaStates(drawn, PAIR).find((s) => s.period === p)?.last ?? null);
  return {
    frame, ema9, ema21, asOf: emaAsOfText(emaAsOf(drawn)),
    why: ema9 === null || ema21 === null ? 'not enough history stored for this chart' : null,
  };
}
