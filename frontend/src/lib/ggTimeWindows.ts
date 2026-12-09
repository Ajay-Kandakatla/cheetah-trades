/**
 * ⏰ Time-window glow (2026-11-24) + ⏰ ET clock strip (2026-12-09) — the served block of
 * GET /chart-maps/gajjala/time-windows (backend chart_maps/gajjala/time_windows.py) and the pure reads on it.
 *
 * Ajay 2026-11-24, verbatim: "We did some research yesterday about highest price action time 33% was after hours can
 * you add a reminder of that somwhere for me like radiating when we enter those timings".
 * Ajay 2026-12-09, verbatim: "we have done some ideal time for trading can you add that some where on the page to show
 * clock and may be like an indicator or tag to show our ideal time and percentage of winenrs".
 *
 * The FE types no window, no number and no word: start / end / label / text / short_text / quiet_text / words /
 * day_text / caveat_text / cost_text / source_text / the ISO instants are SERVED. The only typed display strings are
 * GG_CLOCK_TZ_LABEL and the countdown's unit letters. A piece whose served part is missing or blank is DROPPED — no
 * fallback word. The share on a tag is the share of winner days whose biggest burst BEGAN in that window, beside the
 * window's share of the clock — not a win rate. Descriptive timing, not an entry rule — display only.
 * Every additive field is OPTIONAL: the live api serves the 2026-11-24 shape until the deploy.
 * Countdown and NEXT pick are pure epoch compares on served instants (no ET wall-clock math, DST-safe).
 */
import { dateKeyET } from './marketSession';

export const GG_TIME_WINDOWS_PATH = '/chart-maps/gajjala/time-windows';
export const GG_TIME_WINDOWS_KIND = 'gajjala_time_windows';
export const GG_CLOCK_TZ = 'America/New_York';
export const GG_CLOCK_TZ_LABEL = 'ET';              // the one typed display word (he is in Central: the clock must say ET)
export const GG_TW_FOLD_KEY = 'time_windows';       // storage key gg-fold:time_windows (lib/ggFold)

export interface GgTimeRest {
  start: string;
  end: string;
  pct?: number | null;
  clock_pct?: number | null;
  multiple?: number | null;
  short_text?: string | null;
  clock_text?: string | null;
  start_at?: string | null;
}

export interface GgTimeWindow {
  key: string;
  start: string;   // "HH:MM" ET, served
  end: string;     // "HH:MM" ET, served (exclusive)
  label: string;
  text: string;
  pct?: number | null;
  clock_pct?: number | null;
  multiple?: number | null;
  short_text?: string | null;
  clock_text?: string | null;
  start_at?: string | null;   // ISO instant with the ET offset, served
  end_at?: string | null;
  quiet_text?: string | null;
  rest?: GgTimeRest | null;
}

export interface GgTimeQuiet {
  key: string;
  start: string;
  end: string;
  label: string;
  pct?: number | null;
  clock_pct?: number | null;
  multiple?: number | null;
  start_at?: string | null;
  end_at?: string | null;
}

export interface GgTimeNext {
  date: string;
  half_day?: boolean;
  windows: GgTimeWindow[];
  quiet?: GgTimeQuiet | null;
}

export interface GgTimeWords {
  next?: string;
  in?: string;
  ends_in?: string;
}

export type GgTwPiece = { kind: 'head' | 'cd' | 'share' | 'quiet'; text: string; cd?: string };
export type GgTwFoldLine = { kind: 'text' | 'clock' | 'caveat' | 'cost' | 'src'; text: string };

export interface GgTimeWindows {
  kind: string;
  date: string;
  closed: boolean;
  closed_reason?: string | null;
  half_day?: boolean;
  state: string;
  windows: GgTimeWindow[];
  note?: string | null;
  source_text: string | null;
  fault_text?: string | null;
  quiet?: GgTimeQuiet | null;
  next?: GgTimeNext | null;
  day_text?: string | null;
  caveat_text?: string | null;
  cost_text?: string | null;
  words?: GgTimeWords | null;
}

const HHMM = /^(\d{2}):(\d{2})$/;

/** A non-blank served string, else null. */
function served(v: unknown): string | null {
  return typeof v === 'string' && v.trim() !== '' ? v : null;
}

/** The epoch ms of a served ISO instant; null when missing or unparseable. */
function instant(v: unknown): number | null {
  if (typeof v !== 'string') return null;
  const t = Date.parse(v);
  return Number.isFinite(t) ? t : null;
}

/** Minutes after ET midnight of a served "HH:MM"; null when malformed. */
export function hhmmMinutes(s: unknown): number | null {
  if (typeof s !== 'string') return null;
  const m = HHMM.exec(s);
  return m ? Number(m[1]) * 60 + Number(m[2]) : null;
}

function partsOf(now: Date, opts: Intl.DateTimeFormatOptions): Record<string, string> {
  const out: Record<string, string> = {};
  for (const p of new Intl.DateTimeFormat('en-US', opts).formatToParts(now)) out[p.type] = p.value;
  return out;
}

/** Minutes after midnight of `now` on the ET clock. */
export function etMinutes(now: Date): number {
  const p = partsOf(now, { timeZone: GG_CLOCK_TZ, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
  const h = Number(p.hour ?? NaN);
  const m = Number(p.minute ?? NaN);
  return (h % 24) * 60 + m;
}

/** HH:MM:SS of `now` on the ET clock (24-hour). */
export function etClock(now: Date): string {
  const p = partsOf(now, { timeZone: GG_CLOCK_TZ, hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' });
  return `${p.hour}:${p.minute}:${p.second}`;
}

/** HH:MM + short zone name of `now` in `tz` (default: the browser zone); null when it reads the same HH:MM as ET. */
export function localClock(now: Date, tz?: string): string | null {
  try {
    const a = partsOf(now, { timeZone: GG_CLOCK_TZ, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
    const b = partsOf(now, { ...(tz ? { timeZone: tz } : {}), hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZoneName: 'short' });
    if (a.hour === b.hour && a.minute === b.minute) return null;
    return b.timeZoneName ? `${b.hour}:${b.minute} ${b.timeZoneName}` : `${b.hour}:${b.minute}`;
  } catch {
    return null;
  }
}

/** The short weekday of an epoch instant on the ET clock. */
export function weekdayET(at: number): string {
  return new Intl.DateTimeFormat('en-US', { timeZone: GG_CLOCK_TZ, weekday: 'short' }).format(new Date(at));
}

const two = (n: number) => String(n).padStart(2, '0');

/** A fixed-width countdown: always two digits per field — "DDd HHh" / "HHh MMm" / "MMm SSs". Non-finite / past → zero. */
export function fmtCountdown(ms: number): string {
  const s = Number.isFinite(ms) ? Math.max(0, Math.ceil(ms / 1000)) : 0;
  const d = Math.floor(s / 86400);
  const h = Math.floor(s / 3600) % 24;
  const m = Math.floor(s / 60) % 60;
  const sec = s % 60;
  if (d > 0) return `${two(d)}d ${two(h)}h`;
  if (h > 0) return `${two(h)}h ${two(m)}m`;
  return `${two(m)}m ${two(sec)}s`;
}

/** A block the board can read: the served kind + date, and state ok with windows OR state fault with its text. */
export function asTimeWindows(j: unknown): GgTimeWindows | null {
  if (!j || typeof j !== 'object') return null;
  const b = j as GgTimeWindows;
  if (b.kind !== GG_TIME_WINDOWS_KIND || typeof b.date !== 'string') return null;
  if (b.state === 'ok' && Array.isArray(b.windows)) return b;
  if (b.state === 'fault' && served(b.fault_text)) return b;
  return null;
}

/** Today's open block (state ok, not closed, the block date = today's ET date) — the guard of every "now" read. */
function liveToday(block: GgTimeWindows | null | undefined, now: Date): boolean {
  return !!block && block.closed === false && block.state === 'ok' && block.date === dateKeyET(now);
}

/** The served window `now` sits in (start ≤ now < end, ET), or null — never on a closed day, a fault, or a stale date. */
export function activeWindow(block: GgTimeWindows | null | undefined, now: Date): GgTimeWindow | null {
  if (!block || !liveToday(block, now) || !Array.isArray(block.windows)) return null;
  const t = etMinutes(now);
  for (const w of block.windows) {
    const a = hhmmMinutes(w?.start);
    const b = hhmmMinutes(w?.end);
    if (a == null || b == null || typeof w.text !== 'string' || !w.text.trim()) continue;
    if (a <= t && t < b) return w;
  }
  return null;
}

/** GG's served no-trade span when `now` sits in it (same guards as activeWindow), else null. */
export function quietActive(block: GgTimeWindows | null | undefined, now: Date): GgTimeQuiet | null {
  if (!block || !liveToday(block, now)) return null;
  const q = block.quiet;
  if (!q || typeof q !== 'object') return null;
  const a = hhmmMinutes(q.start);
  const b = hhmmMinutes(q.end);
  if (a == null || b == null) return null;
  const t = etMinutes(now);
  return a <= t && t < b ? q : null;
}

/** The next served window whose start instant is still ahead (today's when the block is today's open day, then the
 * served next session's); `otherDay` when it starts on another ET date. Pure epoch compare. */
export function nextWindow(block: GgTimeWindows | null | undefined, now: Date):
  { w: GgTimeWindow; at: number; otherDay: boolean } | null {
  if (!block || block.state !== 'ok') return null;
  const today = liveToday(block, now) && Array.isArray(block.windows) ? block.windows : [];
  const later = block.next && Array.isArray(block.next.windows) ? block.next.windows : [];
  const t = now.getTime();
  let best: { w: GgTimeWindow; at: number } | null = null;
  for (const w of [...today, ...later]) {
    if (!w || typeof w !== 'object') continue;
    const at = instant(w.start_at);
    if (at == null || at <= t) continue;
    if (!best || at < best.at) best = { w, at };
  }
  if (!best) return null;
  return { ...best, otherDay: dateKeyET(new Date(best.at)) !== dateKeyET(now) };
}

/** The row share: the part he can trade (rest) once its served start has passed, else the window's share; blank → null. */
export function sharePiece(w: GgTimeWindow | null | undefined, now: Date): string | null {
  if (!w) return null;
  const rest = w.rest;
  if (rest && typeof rest === 'object') {
    const at = instant(rest.start_at);
    if (at != null && at <= now.getTime()) return served(rest.short_text);
  }
  return served(w.short_text);
}

function cdPiece(word: unknown, endAt: unknown, now: Date): GgTwPiece | null {
  const text = served(word);
  const at = instant(endAt);
  if (text == null || at == null) return null;
  return { kind: 'cd', text, cd: fmtCountdown(at - now.getTime()) };
}

const keep = (xs: (GgTwPiece | null)[]): GgTwPiece[] => xs.filter((x): x is GgTwPiece => x !== null);

/** The NOW tag: label · share · "ends in" countdown. */
export function nowPieces(w: GgTimeWindow, words: GgTimeWords | null | undefined, now: Date): GgTwPiece[] {
  const head = served(w?.label);
  const share = sharePiece(w, now);
  return keep([
    head ? { kind: 'head', text: head } : null,
    share ? { kind: 'share', text: share } : null,
    cdPiece(words?.ends_in, w?.end_at, now),
  ]);
}

/** The ⏳ tag: label · "ends in" countdown — no share on the row. */
export function quietPieces(q: GgTimeQuiet, words: GgTimeWords | null | undefined, now: Date): GgTwPiece[] {
  const head = served(q?.label);
  return keep([head ? { kind: 'head', text: head } : null, cdPiece(words?.ends_in, q?.end_at, now)]);
}

/** The NEXT tag: "next <label> [weekday] <start> ET" · "in" countdown · share · the served ⏳ note. */
export function nextPieces(nx: { w: GgTimeWindow; at: number; otherDay: boolean }, words: GgTimeWords | null | undefined,
  now: Date): GgTwPiece[] {
  const { w, at, otherDay } = nx;
  const label = served(w?.label);
  const start = served(w?.start);
  const head = label && start
    ? [served(words?.next), label, otherDay ? weekdayET(at) : null, start, GG_CLOCK_TZ_LABEL].filter(Boolean).join(' ')
    : null;
  const inWord = served(words?.in);
  const share = sharePiece(w, now);
  const quiet = served(w?.quiet_text);
  return keep([
    head ? { kind: 'head', text: head } : null,
    inWord ? { kind: 'cd', text: inWord, cd: fmtCountdown(at - now.getTime()) } : null,
    share ? { kind: 'share', text: share } : null,
    quiet ? { kind: 'quiet', text: quiet } : null,
  ]);
}

/** The ⓘ fold lines in served order, non-blank only: per window text · clock_text · rest.clock_text; then the caveat,
 * the costs line, the source line. */
export function foldLines(block: GgTimeWindows | null | undefined): GgTwFoldLine[] {
  if (!block) return [];
  const out: GgTwFoldLine[] = [];
  const push = (kind: GgTwFoldLine['kind'], v: unknown) => { const t = served(v); if (t) out.push({ kind, text: t }); };
  for (const w of Array.isArray(block.windows) ? block.windows : []) {
    if (!w || typeof w !== 'object') continue;
    push('text', w.text);
    push('clock', w.clock_text);
    push('clock', w.rest && typeof w.rest === 'object' ? w.rest.clock_text : null);
  }
  push('caveat', block.caveat_text);
  push('cost', block.cost_text);
  push('src', block.source_text);
  return out;
}
