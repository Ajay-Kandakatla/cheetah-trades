/* stageTurn — the 🆕 "New Stage 2" filter's client side (Ajay 2026-12-18:
 * "I wanna see recent turned ones" — names that moved from Stage 1, 3 or 4
 * into Stage 2 recently).
 *
 * The backend (backend/sepa/stage_turn.py) owns the rule and both of its
 * numbers; every scan row that turned inside them carries a `stage_turn`
 * dict and the scan carries `stage_turn_rule`. This file only GUARDS that
 * shape and WORDS it — it never re-applies the window or the sessions-out
 * number (a second copy of the rule here would silently hide rows the
 * backend counts), and it never types a number of its own.
 *
 * `path` is a run-length-collapsed list, not a set: a real path can be
 * [3, 1, 3, 1, 3, 1, 3, 1] (ASST), so there is no length cap and no
 * "distinct" check. Dates are split as strings — a `YYYY-MM-DD` parsed as a
 * Date is UTC midnight and reads as the day before in ET.
 *
 * Structural row types only: nothing here imports a page, hook or component.
 */

export type StageTurn = {
  from_stage: 1 | 3 | 4; entered_date: string; sessions_ago: number;
  back_in_sessions_ago: number; back_in_date: string; as_of: string;
  path: number[]; from_volume_only: boolean; stage2_sessions: number;
};
export type StageTurnRule = { window_sessions: number; min_sessions_out: number };
export type NewStage2Counts = { inList: number; hidByChip: number; hidByOthers: number; widenAdds: number };
export type NewStage2State = 'loading' | 'ok' | 'scan_predates' | 'list_stale' | 'past_date';
/** What the widen button clears — the ONE object both the button and its count use. HIS CALL #6. */
export const NEW_STAGE2_WIDEN = { decision: 'ALL', setup: 'ALL', volX15Only: false } as const;
type RowLike = { stage?: { stage?: number } | null; stage_turn?: unknown } | null | undefined;

const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})$/;
const SOURCE_STAGES: ReadonlySet<unknown> = new Set([1, 3, 4]);
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

function isObj(v: unknown): v is Record<string, unknown> {
  return v != null && typeof v === 'object' && !Array.isArray(v);
}
function isInt(v: unknown): v is number {
  return typeof v === 'number' && Number.isInteger(v);
}
function isIso(v: unknown): v is string {
  return typeof v === 'string' && ISO_DATE.test(v);
}
function sessions(n: number): string {
  return `${n} ${n === 1 ? 'session' : 'sessions'}`;
}

/** Strict shape guard: the turn, or null when any part is off. */
export function validTurn(t: unknown): StageTurn | null {
  if (!isObj(t)) return null;
  const { from_stage, sessions_ago, back_in_sessions_ago, stage2_sessions, path } = t;
  if (!SOURCE_STAGES.has(from_stage)) return null;
  if (!isInt(sessions_ago) || sessions_ago < 0) return null;
  if (!isInt(back_in_sessions_ago) || back_in_sessions_ago < 0 || back_in_sessions_ago > sessions_ago) return null;
  if (!isInt(stage2_sessions) || stage2_sessions < 1) return null;
  if (!isIso(t.entered_date) || !isIso(t.back_in_date) || !isIso(t.as_of)) return null;
  if (typeof t.from_volume_only !== 'boolean') return null;
  if (!Array.isArray(path) || path.length === 0) return null;
  if (!path.every((s) => SOURCE_STAGES.has(s))) return null;
  if (path[path.length - 1] !== from_stage) return null;
  return t as unknown as StageTurn;
}

/** The served rule: window an integer >= 0, sessions-out an integer >= 1. */
export function validRule(r: unknown): StageTurnRule | null {
  if (!isObj(r)) return null;
  const { window_sessions, min_sessions_out } = r;
  if (!isInt(window_sessions) || window_sessions < 0) return null;
  if (!isInt(min_sessions_out) || min_sessions_out < 1) return null;
  return { window_sessions, min_sessions_out };
}

export function isNewStage2(row: RowLike): boolean {
  return row?.stage?.stage === 2 && validTurn(row.stage_turn) != null;
}

/** It slipped out of Stage 2 after the dated turn and came back later. */
export function cameBack(t: StageTurn): boolean {
  return t.back_in_sessions_ago < t.sessions_ago;
}

/** '2026-12-05' -> 'Dec 5'. String split only; anything else comes back unchanged. */
export function shortDate(iso: string): string {
  const m = typeof iso === 'string' ? ISO_DATE.exec(iso) : null;
  if (!m) return iso;
  const month = Number(m[2]);
  if (month < 1 || month > 12) return iso;
  return `${MONTHS[month - 1]} ${Number(m[3])}`;
}

export function stageTurnLabel(t: StageTurn): string {
  const base = `S${t.from_stage}→S2 · ${shortDate(t.entered_date)}`;
  return cameBack(t) ? `${base} · back in ${shortDate(t.back_in_date)}` : base;
}

function joinStages(stages: number[]): string {
  const words = stages.map((s) => `Stage ${s}`);
  if (words.length <= 1) return words.join('');
  return `${words.slice(0, -1).join(', ')} and ${words[words.length - 1]}`;
}

/** The tap detail: dates, how far back, what it read before, why it turned. */
export function stageTurnDetail(t: StageTurn): string {
  let out = `Turned Stage 2 on ${t.entered_date}, from Stage ${t.from_stage}.`;
  out += t.sessions_ago >= 1
    ? ` ${sessions(t.sessions_ago)} before the last bar read (${t.as_of}).`
    : ` That is the last bar read (${t.as_of}); in market hours it can still be forming, so this can change by the close.`;
  const unique = Array.from(new Set(t.path)).sort((a, b) => a - b);
  if (unique.length > 1) out += ` Before the turn it read ${joinStages(unique)}.`;
  if (t.from_volume_only) out += ' The moving-average stack was already Stage 2; the volume read stopped disagreeing.';
  if (cameBack(t)) {
    out += ` It slipped out of Stage 2 after that and came back on ${t.back_in_date}:`
      + ` Stage 2 on ${t.stage2_sessions} of the ${t.sessions_ago + 1} sessions since the turn.`;
  }
  return out;
}

/** Any row object carries the `stage_turn` KEY (a null value counts). */
export function hasStageTurnField(rows: readonly unknown[]): boolean {
  return rows.some((r) => isObj(r) && Object.prototype.hasOwnProperty.call(r, 'stage_turn'));
}

/** First match wins. */
export function newStage2State(a: {
  hasData: boolean; revalidating: boolean; historical: boolean; rule: unknown; rows: readonly unknown[];
}): NewStage2State {
  if (!a.hasData) return 'loading';
  if (a.historical) return 'past_date';
  if (hasStageTurnField(a.rows)) return 'ok';
  if (a.revalidating) return 'loading';
  if (validRule(a.rule)) return a.rows.length === 0 ? 'ok' : 'list_stale';
  return 'scan_predates';
}

export function newStage2Counts<R extends RowLike>(
  rows: readonly R[], passesOthers: (r: R) => boolean, passesWidened?: (r: R) => boolean,
): NewStage2Counts {
  const c: NewStage2Counts = { inList: 0, hidByChip: 0, hidByOthers: 0, widenAdds: 0 };
  for (const r of rows) {
    const isNew = isNewStage2(r);
    const others = passesOthers(r);
    if (isNew) c.inList += 1;
    if (others && !isNew) c.hidByChip += 1;
    if (isNew && !others) {
      c.hidByOthers += 1;
      if (passesWidened && passesWidened(r)) c.widenAdds += 1;
    }
  }
  return c;
}

function rulePart(rule: StageTurnRule | null): string {
  const r = validRule(rule);
  if (!r) return '';
  return ` · turned no more than ${sessions(r.window_sessions)} back,`
    + ` after at least ${sessions(r.min_sessions_out)} out of Stage 2`;
}

export function newStage2LineText(state: NewStage2State, c: NewStage2Counts | null, rule: StageTurnRule | null): string {
  switch (state) {
    case 'loading':
      return '';
    case 'scan_predates':
      return '🆕 New Stage 2 is not in the latest scan yet — it fills on the next scan.';
    case 'list_stale':
      return '🆕 This list was loaded before the scan carried New Stage 2 — reload the page.';
    case 'past_date':
      return '🆕 New Stage 2 is not stored for past scan dates.';
    case 'ok': {
      if (!c) return `🆕 New Stage 2 only${rulePart(rule)}`;
      let out = `🆕 ${c.inList} new Stage 2 in this list${rulePart(rule)} · this filter hides ${c.hidByChip} other rows`;
      if (c.hidByOthers > 0) out += ` · your other filters hide ${c.hidByOthers} of the ${c.inList}`;
      return out;
    }
    default:
      return '';
  }
}
