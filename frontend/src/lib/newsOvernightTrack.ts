/* 🧾 newsOvernightTrack — pure helpers for the Track record fold inside the 🌙 Overnight news view (2026-12-20,
 * spec §3.5).
 *
 * Ajay 2026-12-20: "During our scan for all stocks use this new results to have a bullish or bearish sentiment and
 * also maintaing a track record... of if the reaction is actual winrate"
 *
 * Backend: backend/chart_maps/news_overnight_track.py — GET /chart-maps/news/overnight/track, owner only (stealth
 * 404). The SERVER counts, rounds, splits and words every line; this file types no number, no threshold and no order.
 * An empty side prints NTR_BLANK, never '0%'. Labels scored after the open are a separate block (never pooled with
 * the ones scored before it). Display only. Not advice.
 *
 * Imports only from newsOvernight.ts. */
import { noFmtPct, noObj, noText } from './newsOvernight';

export const NTR_PATH = '/chart-maps/news/overnight/track';
export const NTR_TITLE = '\u{1F9FE} Track record';
export const NTR_BLANK = '\u2014';
export const NTR_KINDS = ['live', 'late'] as const;                 // render order: scored before the open first

const STATE_WORDS: Readonly<Record<string, string>> = {
  final: '', partial: 'part settled', pending: 'pending', open: 'open', no_bars: 'no bars',
};

const isObj = (v: unknown): v is Record<string, unknown> =>
  typeof v === 'object' && v !== null && !Array.isArray(v);
const isFiniteNum = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const isCount = (v: unknown): v is number => isFiniteNum(v) && Number.isInteger(v) && v >= 0;

/** '56% (14/25)' — the served percent and its served counts. pct not finite, n not a positive integer, or wins not
 *  an integer in 0..n → NTR_BLANK (an empty side is never '0%'). A real 0% with names prints '0% (0/4)'. */
export function ntrRate(pct: unknown, wins: unknown, n: unknown): string {
  if (!isFiniteNum(pct) || !isCount(n) || n === 0 || !isCount(wins) || wins > n) return NTR_BLANK;
  return `${pct}% (${wins}/${n})`;
}

/** '+1.44%' / '−0.40%' through noFmtPct; anything not a finite number → NTR_BLANK. */
export function ntrPct(v: unknown): string {
  const t = noFmtPct(v);
  return t !== '' ? t : NTR_BLANK;
}

/** The plain objects of a served list, in SERVED order (never re-sorted); not a list → []. */
export function ntrRows(v: unknown): Record<string, unknown>[] {
  return Array.isArray(v) ? v.filter(isObj) : [];
}

/** cumulative.live then cumulative.late — objects only; a null / missing block is dropped; not an object → []. */
export function ntrBlocks(cum: unknown): Record<string, unknown>[] {
  if (!isObj(cum)) return [];
  return NTR_KINDS.map((k) => cum[k]).filter(isObj);
}

/** A served list of lines → its non-blank strings, in served order; not a list → []. */
export function ntrLines(v: unknown): string[] {
  return Array.isArray(v) ? v.filter((t): t is string => typeof t === 'string' && t.trim() !== '') : [];
}

/** final '' · partial 'part settled' · pending 'pending' · open 'open' · no_bars 'no bars' · anything else ''. */
export function ntrStateWord(state: unknown): string {
  return typeof state === 'string' && Object.prototype.hasOwnProperty.call(STATE_WORDS, state)
    ? STATE_WORDS[state] : '';
}

/** after_open → 'scored after the open' · mixed → '4 of 10 scored after the open' (final − live of final; bad
 *  counts → '') · before_open / anything else → ''. */
export function ntrScoredWord(scored: unknown, final: unknown, live: unknown): string {
  if (scored === 'after_open') return 'scored after the open';
  if (scored !== 'mixed' || !isCount(final) || !isCount(live) || final === 0 || live > final) return '';
  return `${final - live} of ${final} scored after the open`;
}

/** A served count, or 0 for anything else. */
export function ntrCount(v: unknown): number {
  return isCount(v) ? v : 0;
}

/** Base cell '↑ 63.2% ↓ 36.8%' from a served base block; no final name (or not an object) → NTR_BLANK. */
export function ntrBase(base: unknown): string {
  const b = noObj(base);
  if (!isCount(b.final) || b.final === 0) return NTR_BLANK;
  const part = (v: unknown) => (isFiniteNum(v) ? `${v}%` : NTR_BLANK);
  const up = part(b.up_rate_pct);
  const down = part(b.down_rate_pct);
  if (up === NTR_BLANK && down === NTR_BLANK) return NTR_BLANK;
  return `\u2191 ${up} \u2193 ${down}`;
}

/** A served session id (non-blank string) or ''. */
export function ntrSession(v: unknown): string {
  return typeof v === 'string' ? noText(v).trim() : '';
}

/** The served StockTwits-linked record (`links`, 2026-12-20 news-cron spec §3.9) when it is an object with at least one
 *  session row; missing, null, a list, or no session row → null (nothing new on screen). */
export function ntrLinks(v: unknown): Record<string, unknown> | null {
  return isObj(v) && ntrRows(v.sessions).length > 0 ? v : null;
}
