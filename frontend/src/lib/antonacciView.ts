/* Antonacci tab, the dashboard's read of one served reply (spec antonacci-dash rev 2, 2026-12-29).
 *
 * Ajay 2026-12-29: "Its hard to comprehend what to read and what to expect... no color which is good which is bad."
 *
 * Pure: a reply in, words and tones out. No rank, no level, no threshold and no new number: every tone comes from a served
 * code, reason, state or date, and anything missing or unknown is amber or grey, never green and never a zero.
 *  - `antBoardState`: which of nine states the board is in. A finished zero counts as finished only when nothing says an
 *    input was not read (`antGaps`).
 *  - `gateRows`: the pool gate by gate. After the first missing input every later gate reads "not decided".
 *  - `barScale` / `barAt`: where a served return and SPY's served return sit on one drawn bar. */
import { ANTONACCI_CAVEAT_FALLBACK, GATE_WORDS, type AntReply } from './antonacci';

export type AntTone = 'good' | 'setup' | 'clear' | 'warn' | 'bad' | 'none';
export type AntBoardState = 'building' | 'old_session' | 'failed' | 'input_missing' | 'waiting_check' | 'market_blocked'
  | 'none_left' | 'qualified' | 'not_known';
export type AntWait = 'building' | 'old_session' | 'failed';
export type AntGateKey = 'industry' | 'momentum' | 'eligibility' | 'structure' | 'deal_check';
export type AntGap = { id: 'funds' | 'holdings' | 'momentum' | 'splits' | 'eligibility' | 'sst_bars'; gate: AntGateKey; text: string };

/** The tone of status card 1 and status card 2 when the served read is a decided pass. The lead's ruling 2026-12-29 on
 *  the owner's words "amber unknown, never green if missing": green on a pass. One line each, so a change is one line. */
export const SPY_BILL_PASS_TONE: AntTone = 'good';
export const HOUSE_PASS_TONE: AntTone = 'good';

const isObj = (v: unknown): v is Record<string, unknown> => v != null && typeof v === 'object' && !Array.isArray(v);
const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const list = <T,>(v: readonly T[] | null | undefined): readonly T[] => (Array.isArray(v) ? v : []);
const isDay = (v: unknown): v is string => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v);

// ── the board's state ────────────────────────────────────────────────────────────────────────────────────────────────
/** How the server's sentence for a Short Term list of another session opens (backend build.SST_OTHER_SESSION_TEXT). It has
 *  no code of its own; any other error reason is a failure. */
export const SST_OTHER_SESSION_START = 'it was built for session ';

/** The 14 codes of backend candidates.empty_reason. */
export const ANT_EMPTY_STATE: Readonly<Record<string, AntBoardState>> = {
  still_building: 'building',
  sst_failed: 'failed',
  session_not_read: 'input_missing',
  bill_not_loaded: 'input_missing',
  spy_bill_unknown: 'input_missing',
  market_unknown: 'input_missing',
  needs_deal_check: 'waiting_check',
  in_trend_holdings_unverified: 'waiting_check',
  spy_below_bill: 'market_blocked',
  market_correction: 'market_blocked',
  no_industry: 'none_left',
  no_momentum: 'none_left',
  none_eligible: 'none_left',
  no_structure: 'none_left',
};

/** `word` = the state line of status card 3 (for `qualified` the page puts the served count before it). `headline` = the empty
 *  line's own headline; null = print the served one. `final` = the board is decided; false = it is not known yet. */
export const ANT_STATE: Readonly<Record<AntBoardState, { tone: AntTone; word: string; headline: string | null; final: boolean }>> = {
  building: { tone: 'warn', word: 'Building, no result yet', headline: 'Still building. No result yet.', final: false },
  old_session: { tone: 'warn', word: 'Old session, not used', headline: 'The Short Term list is from another session. No result yet.', final: false },
  failed: { tone: 'bad', word: 'Short Term list failed', headline: 'The Short Term list failed. This is an error, not an empty board.', final: false },
  input_missing: { tone: 'warn', word: 'Inputs missing', headline: 'Not decided: inputs missing.', final: false },
  waiting_check: { tone: 'warn', word: '0 qualified, waiting for a check', headline: null, final: true },
  market_blocked: { tone: 'bad', word: '0 qualified, market blocks', headline: null, final: true },
  none_left: { tone: 'none', word: '0 qualified, check finished', headline: null, final: true },
  qualified: { tone: 'good', word: 'qualified', headline: null, final: true },
  not_known: { tone: 'none', word: 'State not known', headline: 'State not known.', final: false },
};

/** Does the served reason only say the headline again? The whole headline or one of its sentences, without case and end marks. */
export function sameWords(headline: string | null | undefined, reason: string | null | undefined): boolean {
  const bare = (s: string) => s.toLowerCase().replace(/^[\s.,;:!?]+|[\s.,;:!?]+$/g, '');
  const said = bare(reason ?? '');
  return said !== '' && [headline ?? '', ...(headline ?? '').split(/[.!?]\s+/)].some((h) => bare(h) === said);
}

/** Checks that were not made: a stock blocked ONLY by these was never judged. */
const NOT_READ_REASONS: ReadonlySet<string> = new Set(['splits_not_read', 'session_not_read']);
const UNREAD = 'unknown';

/** What the reply itself says was not read. Served evidence only. A gap the served reason already names is not repeated. */
export function antGaps(r: AntReply): AntGap[] {
  const out: AntGap[] = [];
  const code = r.empty_reason?.code;
  const funds = list(r.universe?.industries_all);
  const unread = funds.filter((f) => f?.state !== 'active' && f?.state !== 'inactive').length;
  if (unread > 0) out.push({ id: 'funds', gate: 'industry', text: `${unread} of ${funds.length} industry funds: bars old or missing` });

  // Said also when another industry does qualify: the stocks of the unverified ones were never read either.
  const unverified = r.industries_unverified_in_trend_n;
  if (fin(unverified) && unverified > 0 && code !== 'in_trend_holdings_unverified') {
    out.push({ id: 'holdings', gate: 'industry', text: `${unverified} in trend, holdings not verified` });
  }

  const rows = list(r.universe?.rows);
  // vs_spy "fail" is decided whatever the bill says: a stock at or under the bill reads "unknown" on purpose.
  const undecided = rows.filter((x) => x?.first_fail === 'momentum' && x.vs_spy !== 'fail' && (x.vs_spy === UNREAD || x.vs_bill === UNREAD)).length;
  if (undecided > 0 && code !== 'bill_not_loaded') out.push({ id: 'momentum', gate: 'momentum', text: `${undecided} stocks: 12-1 not decided` });

  const splits = typeof r.splits_reason === 'string' ? r.splits_reason.trim() : '';
  if (splits) out.push({ id: 'splits', gate: 'eligibility', text: splits });

  const unchecked = rows.filter((x) => {
    if (x?.first_fail !== 'eligibility') return false;
    const why = list(x.eligibility?.reasons);
    return x.eligibility?.status === UNREAD
      || (x.eligibility?.status === 'blocked' && why.length > 0 && why.every((w) => NOT_READ_REASONS.has(w)));
  }).length;
  if (unchecked > 0) out.push({ id: 'eligibility', gate: 'eligibility', text: `${unchecked} stocks: checks not read` });

  const bars = r.sst?.as_of;
  if (r.sst?.state === 'ready' && isDay(bars) && isDay(r.as_of) && bars < r.as_of) {
    out.push({ id: 'sst_bars', gate: 'structure', text: `Short Term bars stop at ${bars}` });
  }
  return out;
}

export function gapText(gaps: readonly AntGap[], id: AntGap['id']): string | null {
  return gaps.find((g) => g.id === id)?.text ?? null;
}

/** First match wins: the Short Term list's own state, then a served card, then the served code. A finished zero with a gap
 *  is not finished. */
export function antBoardState(r: AntReply): AntBoardState {
  const sst = r.sst?.state;
  if (sst === 'warming') return 'building';
  if (typeof sst === 'string' && sst !== 'ready') {
    return typeof r.sst?.reason === 'string' && r.sst.reason.startsWith(SST_OTHER_SESSION_START) ? 'old_session' : 'failed';
  }
  if (list(r.cards).length > 0) return 'qualified';
  const code = r.empty_reason?.code;
  const state = typeof code === 'string' && Object.hasOwn(ANT_EMPTY_STATE, code) ? ANT_EMPTY_STATE[code] : 'not_known';
  return state === 'none_left' && antGaps(r).length > 0 ? 'input_missing' : state;
}

export function antWait(s: AntBoardState): AntWait | undefined {
  return s === 'building' || s === 'old_session' || s === 'failed' ? s : undefined;
}

// ── the pool, gate by gate ───────────────────────────────────────────────────────────────────────────────────────────
const GATES: readonly AntGateKey[] = ['industry', 'momentum', 'eligibility', 'structure', 'deal_check'];
/** The gate a served code leaves without its input. The two market-wide unknowns hide no stock gate. */
const CODE_GATE: Readonly<Record<string, AntGateKey>> = {
  session_not_read: 'industry', in_trend_holdings_unverified: 'industry', bill_not_loaded: 'momentum',
};
const NOT_DECIDED = 'not decided';
const NOT_SERVED = 'not served';

/** The rows of the closed "gate by gate" fold; [] = the fold is not drawn. */
export function gateRows(r: AntReply, s: AntBoardState): { key: string; label: string; text: string }[] {
  const served: unknown = r.empty_reason?.counts ?? r.funnel;
  if (antWait(s) || !isObj(served) || !Object.values(served).some(fin)) return [];
  const count = (k: string) => (fin(served[k]) ? String(served[k]) : NOT_SERVED);
  const gaps = new Set(antGaps(r).map((g) => g.gate));
  const code = r.empty_reason?.code;
  const codeGate = typeof code === 'string' && Object.hasOwn(CODE_GATE, code) ? CODE_GATE[code] : null;
  const out = [{ key: 'names', label: 'in the pool', text: count('names') }];
  let open = false;                                            // a gate before this one was not decided
  for (const k of GATES) {
    const n = served[k];
    const missing = gaps.has(k) || codeGate === k;
    open = open || (missing && n === 0);
    out.push({ key: k, label: GATE_WORDS[k], text: open ? NOT_DECIDED : gaps.has(k) && fin(n) && n > 0 ? `${n}, not all read` : count(k) });
  }
  out.push({ key: 'names_not_read', label: 'Not read, their industry does not qualify', text: count('names_not_read') });
  return out;
}

// ── tones ────────────────────────────────────────────────────────────────────────────────────────────────────────────
/** Status card 1. A pass needs the served word AND both served numbers; everything not decided is amber. */
export function spyBillTone(s: AntReply['reads']['spy_vs_bill'] | null | undefined): AntTone {
  if (s?.state === 'risk_on' && fin(s.spy) && fin(s.bill)) return SPY_BILL_PASS_TONE;
  return s?.state === 'defensive' ? 'bad' : 'warn';
}
/** Status card 2. */
export function houseTone(m: AntReply['reads']['house_market'] | null | undefined): AntTone {
  if (m?.state === 'not_correction') return HOUSE_PASS_TONE;
  return m?.state === 'correction' ? 'bad' : 'warn';
}
/** The "blocked only by the market" fold: red on a decided block, amber when a market read is not known. */
export function marketFoldTone(reads: AntReply['reads']): AntTone {
  return reads?.house_market?.state === 'correction' || reads?.spy_vs_bill?.state === 'defensive' ? 'bad' : 'warn';
}
/** The dot of one A to Z row. `blocked` has no tone: most of those names were never read. */
export function outcomeTone(outcome: string, market: AntTone): AntTone {
  if (outcome === 'card') return 'good';
  if (outcome === 'needs_deal_check') return 'warn';
  return outcome === 'blocked_by_market' ? market : 'none';
}
export function cardPill(state: string): { text: string; tone: AntTone; solid: boolean } {
  if (state === 'buy_ready') return { text: 'Buy-ready', tone: 'good', solid: true };
  if (state === 'ready') return { text: 'Setup ready', tone: 'good', solid: false };
  return { text: 'State not known', tone: 'none', solid: false };
}

// ── a return against SPY's ───────────────────────────────────────────────────────────────────────────────────────────
export type AntLead = 'ahead' | 'behind' | 'level' | 'unknown';
export function leadOf(value: unknown, bench: unknown): AntLead {
  if (!fin(value) || !fin(bench)) return 'unknown';
  return value > bench ? 'ahead' : value < bench ? 'behind' : 'level';
}

export type AntScale = { lo: number; hi: number };
/** One scale for a section's bars: its finite values and 0. Null when there is nothing to draw or all of it is 0. */
export function barScale(xs: readonly unknown[]): AntScale | null {
  const vals = xs.filter(fin);
  const lo = Math.min(0, ...vals);
  const hi = Math.max(0, ...vals);
  return fin(hi - lo) && hi > lo ? { lo, hi } : null;
}
/** The bar from 0 to the value, and the tick at SPY's, in percent of the scale. Null = draw no bar. */
export function barAt(value: unknown, bench: unknown, s: AntScale | null): { from: number; to: number; tick: number } | null {
  if (!fin(value) || !fin(bench) || !s || !fin(s.lo) || !fin(s.hi) || s.hi <= s.lo) return null;
  const at = (x: number) => Math.min(100, Math.max(0, ((x - s.lo) / (s.hi - s.lo)) * 100));
  return { from: at(Math.min(0, value)), to: at(Math.max(0, value)), tick: at(bench) };
}

// ── the paper caveat ─────────────────────────────────────────────────────────────────────────────────────────────────
/** The served caveat as it is today (backend build.PAPER_CAVEAT). Only this exact text has a short form. */
export const ANT_SERVED_CAVEAT = 'The paper\'s tradable ETF version earned 7.7% a year against SPY\'s 10.0% (2005-2024), with a smaller '
  + 'drawdown (24% against 55%), p25. No guaranteed return; no borrowed headline; no leverage.';
/** The line under the reads. Any other served text, even one word different, is printed whole. */
export function caveatLine(served: string | null | undefined): string {
  return !served || served === ANT_SERVED_CAVEAT ? ANTONACCI_CAVEAT_FALLBACK : served;
}
