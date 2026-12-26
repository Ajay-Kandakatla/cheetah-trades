/* Pure helpers for the Breakout Breadth strip — unit-tested without render. */
import { todayEtKey } from './alertKinds';

export type BreadthRead = { state: 'EXPANDING' | 'HEALTHY' | 'MIXED' | 'HOSTILE'; icon: string; label: string; guidance: string };

export type BreadthData = {
  ok: boolean;
  reason?: string;
  today?: { date_et: string; n_breakouts: number };
  avg10?: number;
  recent_graded?: { n: number; followed_through: number; failed: number; stalled: number; failure_rate: number | null; window_bars: number };
  read?: BreadthRead;
  series?: { date_et: string; n: number; failure_rate: number | null }[];
  boundary?: string;
};

export function readColor(state?: string): string {
  if (state === 'EXPANDING' || state === 'HEALTHY') return '#10b981';
  if (state === 'HOSTILE') return '#ef4444';
  return '#d97706';
}

/** Which session the count is for, in words. "today" only when the counted session is today in ET; "the last session"
 *  only when no later one has closed (`expected` = the served last closed session). '' when no session is served. */
function sessionWords(session?: string, expected?: string | null, nowMs?: number): string {
  if (!session) return '';
  if (session === todayEtKey(nowMs)) return ' today';
  return session === expected ? ' in the last session' : ' in the last counted session';
}

/** "36 today vs 121 avg" delta line with an honest direction word. */
export function countLine(n?: number, avg10?: number, session?: string, expected?: string | null, nowMs?: number): string {
  if (n == null) return '—';
  const when = sessionWords(session, expected, nowMs);
  if (!avg10) return `${n} breakouts${when}`;
  const ratio = n / avg10;
  const word = ratio >= 1.25 ? 'expanding' : ratio <= 0.6 ? 'contracting' : 'steady';
  return `${n}${when} vs ${Math.round(avg10)} avg — ${word}`;
}

/** Follow-through split for the mini bar: fractions that sum to 1 (or null). */
export function ftSplit(g?: BreadthData['recent_graded']):
  { ft: number; fail: number; stall: number } | null {
  if (!g || !g.n) return null;
  return { ft: g.followed_through / g.n, fail: g.failed / g.n, stall: g.stalled / g.n };
}
