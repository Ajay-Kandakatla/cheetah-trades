/* The words of the two read chips in the supply head (2026-12-31).
 *
 * Ajay 2026-12-31: "visually distinguish technical direction with timeframe, entry verdict and hypothetical room from actual
 * catalyst context". Both chips only REPEAT served fields (trend_read, signal, mood, timeframe_bar_label) and name the frame
 * they were read on. No math, no threshold, no tone decision beyond the served direction. */
import type { SupportPayload } from './supportLevels';

type P = Pick<SupportPayload, 'trend_read' | 'signal' | 'mood' | 'timeframe_bar_label' | 'timeframe_label'> | null | undefined;

const words = (v: unknown): string => (typeof v === 'string' ? v.trim() : '');
const cap = (s: string) => (s ? s[0].toUpperCase() + s.slice(1) : s);

/** The frame the read was made on: the served bar size ("daily", "15-minute"), else the served frame name, else "this frame". */
export function frameWords(p: P): string {
  const bar = words(p?.timeframe_bar_label);
  if (bar) return `${bar} bars`;
  return words(p?.timeframe_label) || 'this frame';
}

/** "▼ Daily trend: leaning bearish". '' when the server sent no direction (unknown is not a direction). */
export function trendChipText(p: P): string {
  const t = p?.trend_read;
  const label = words(t?.label);
  if (!t || !label || (t.direction !== 'bullish' && t.direction !== 'bearish')) return '';
  const bar = words(p?.timeframe_bar_label);
  const frame = bar ? cap(bar) : cap(frameWords(p));
  return `${t.direction === 'bullish' ? '▲' : '▼'} ${frame} trend: ${label}`;
}

/** "Entry verdict (daily bars): ⏸ WAIT · mood -15.4". '' with neither a signal nor a mood. A missing action reads WAIT,
 *  the same default the verdict box below prints. */
export function entryChipText(p: P): string {
  const sig = p?.signal, mood = p?.mood;
  if (!sig && !mood) return '';
  const a = sig?.action === 'BUY' ? '🟢 BUY' : sig?.action === 'SELL' ? '🔴 SELL' : '⏸ WAIT';
  const m = mood && typeof mood.score === 'number' && Number.isFinite(mood.score) ? ` · mood ${mood.score}` : '';
  return `Entry verdict (${frameWords(p)}): ${a}${m}`;
}
