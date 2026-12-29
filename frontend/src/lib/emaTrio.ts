/* The EMA 9 / 21 / 50 trio — the ONE definition every chart reads (2026-12-28, spec ema-overlay rev 2 §3.2).
 *
 * Ajay 2026-12-28: "I like how he is looking for clustering 9ema, 21 ema and 50 ema. going up or going down... Can you add
 * all three of these please in my charts."
 *
 * Periods, tones, labels, colours, widths and draw order — nothing else. A DRAWING: nothing sorts, filters, gates or
 * alerts on it. Imports only lib/ema: chartMaps builds EMA_BOLD from this file, so importing chartMaps here would be a
 * load cycle. 9 and 21 keep the replay videos' yellow / purple; the 50 is orange (HIS CALL 6 of the spec), so it is never
 * mistaken for the 50-day SIMPLE average or Luk's flat daily-50 level, which stay blue. */
import { EMA_BASE, EMA_FAST, EMA_SLOW } from './ema';

export type EmaPeriod = 9 | 21 | 50;
export type EmaTone = 'ema9' | 'ema21' | 'ema50';
export type EmaSpec = { period: EmaPeriod; tone: EmaTone; label: string; curveLabel: string; color: string; width: number };

export const EMA_TRIO: ReadonlyArray<EmaSpec> = [
  { period: EMA_FAST, tone: 'ema9', label: 'EMA 9', curveLabel: '9 EMA', color: '#FACC15', width: 2 },
  { period: EMA_SLOW, tone: 'ema21', label: 'EMA 21', curveLabel: '21 EMA', color: '#BE78FF', width: 2 },
  { period: EMA_BASE, tone: 'ema50', label: 'EMA 50', curveLabel: '50 EMA', color: '#FF8A3D', width: 2 },
];

/** Bottom to top: the slow line first, the 9 last (on top). */
export const EMA_DRAW_ORDER: ReadonlyArray<EmaTone> = ['ema50', 'ema21', 'ema9'];

export function isEmaTone(t: unknown): t is EmaTone {
  return t === 'ema9' || t === 'ema21' || t === 'ema50';
}
