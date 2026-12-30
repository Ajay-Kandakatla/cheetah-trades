/* 🥇 Luk alerts (draft) (Ajay via Dot 2026-12-30: "distinct initial forming vs confirmed A+ vs expired/triggered earlier").
 * The payload of GET /chart-maps/setup-watch, read defensively. The server decides every state, number and word; nothing here
 * computes one. A row whose state does not belong in its group is dropped, so a potential can never sit under "Confirmed A+"
 * and a confirmed A+ can never sit under "forming". An answer that is not this payload, or `hidden`, parses to null. */

export const SETUP_WATCH_PATH = '/chart-maps/setup-watch';
export const SW_TITLE = 'Luk alerts (draft)';
export const SW_FAULT_TEXT = 'Luk alerts could not be read';

/** Group order on the page, and the only states each group may hold. */
export const SW_GROUPS = ['aplus', 'forming', 'potential', 'earlier', 'ended', 'new'] as const;
export type SwGroupKey = (typeof SW_GROUPS)[number];
export type SwState = 'confirmed_aplus' | 'forming' | 'building' | 'armed' | 'triggered_earlier' | 'expired' | 'new';
export const SW_ALLOWED: Record<SwGroupKey, readonly SwState[]> = {
  aplus: ['confirmed_aplus'],
  forming: ['forming'],
  potential: ['forming', 'building', 'armed'],
  earlier: ['triggered_earlier'],
  ended: ['forming', 'building', 'armed', 'expired'],
  new: ['new'],
};
/** A potential is still standing in these two groups: its chip always says so. */
export const SW_POTENTIAL_GROUPS: readonly SwGroupKey[] = ['forming', 'potential'];
const STATE_WORD: Record<SwState, string> = {
  confirmed_aplus: 'A+', forming: 'forming', building: 'building', armed: 'armed', triggered_earlier: 'broke earlier',
  expired: 'window over', new: 'new',
};

export interface SwNumbers { at_et: string | null; trigger: string | null; stop: string | null; r: string | null }
export interface SwRow {
  id: string; symbol: string; setup_label: string | null; state: SwState; state_label: string; lists: string[];
  then: SwNumbers | null; now: SwNumbers | null; now_text: string | null; end_text: string | null; time_text: string | null;
  age_text: string | null; timing_text: string | null; quote_text: string | null; met: string[]; missing: string[];
  source_text: string | null; send_text: string | null; draft: { title: string; body: string } | null;
}
export interface SwGroup { key: SwGroupKey; label: string; closed: boolean; n: number; more_n: number; rows: SwRow[] }
export interface SwRun { text: string | null; stale: boolean; problem_text: string | null }
export interface SwPayload {
  state: 'ok' | 'unavailable'; title: string; mode: string | null; mode_text: string | null; limit_text: string | null;
  session_label: string | null; run: SwRun | null; summary_text: string | null; latency_text: string | null;
  not_aplus_text: string | null; groups: SwGroup[]; pre_new_text: string | null; unscreened_text: string | null;
  empty_text: string | null; fold: string[]; refresh_sec: number | null; fault_text: string | null;
}
export type SwAnswer = { state: 'off'; title: string } | SwPayload;

type Obj = Record<string, unknown>;
const obj = (x: unknown): Obj | null => (x && typeof x === 'object' && !Array.isArray(x) ? (x as Obj) : null);
const str = (x: unknown): string | null => (typeof x === 'string' && x.trim() ? x : null);
const arr = (x: unknown): unknown[] => (Array.isArray(x) ? x : []);
const strs = (x: unknown): string[] => arr(x).filter((v): v is string => typeof v === 'string' && !!v.trim());
const count = (x: unknown): number => (typeof x === 'number' && Number.isFinite(x) && x > 0 ? Math.floor(x) : 0);

function numbers(x: unknown): SwNumbers | null {
  const o = obj(x);
  if (!o) return null;
  const n = { at_et: str(o.at_et), trigger: str(o.trigger), stop: str(o.stop), r: str(o.r) };
  return n.trigger || n.stop || n.r ? n : null;
}

function row(x: unknown, group: SwGroupKey): SwRow | null {
  const o = obj(x);
  const id = o ? str(o.id) : null;
  const symbol = o ? str(o.symbol) : null;
  const state = SW_ALLOWED[group].find((s) => s === o?.state);
  if (!o || !id || !symbol || !state) return null;
  /* only a confirmed row may read "A+": any other state carrying it falls back to its own plain word */
  const label = str(o.state_label);
  const d = obj(o.draft);
  const title = d ? str(d.title) : null;
  const body = d ? str(d.body) : null;
  return {
    id, symbol, setup_label: str(o.setup_label), state,
    state_label: label && (state === 'confirmed_aplus' || !label.includes('A+')) ? label : STATE_WORD[state],
    lists: strs(o.lists), then: numbers(o.then), now: numbers(o.now), now_text: str(o.now_text), end_text: str(o.end_text),
    time_text: str(o.time_text), age_text: str(o.age_text), timing_text: str(o.timing_text), quote_text: str(o.quote_text),
    met: strs(o.met), missing: strs(o.missing), source_text: str(o.source_text), send_text: str(o.send_text),
    draft: title && body ? { title, body } : null,
  };
}

function group(x: unknown): SwGroup | null {
  const o = obj(x);
  const key = SW_GROUPS.find((k) => k === o?.key);
  const label = o ? str(o.label) : null;
  if (!o || !key || !label) return null;
  return {
    key, label, closed: o.closed === true, n: count(o.n), more_n: count(o.more_n),
    rows: arr(o.rows).map((r) => row(r, key)).filter((r): r is SwRow => !!r),
  };
}

/** The served answer; null for `hidden` and for anything that is not this payload. */
export function parseSetupWatch(x: unknown): SwAnswer | null {
  const o = obj(x);
  if (!o) return null;
  const title = str(o.title) ?? SW_TITLE;
  if (o.state === 'off') return { state: 'off', title };
  if (o.state !== 'ok' && o.state !== 'unavailable') return null;
  const run = obj(o.run);
  const groups = arr(o.groups).map(group).filter((g): g is SwGroup => !!g);
  const sec = o.refresh_sec;
  return {
    state: o.state, title, mode: str(o.mode), mode_text: str(o.mode_text), limit_text: str(o.limit_text),
    session_label: str(o.session_label),
    run: run ? { text: str(run.text), stale: run.stale === true, problem_text: str(run.problem_text) } : null,
    summary_text: str(o.summary_text), latency_text: str(o.latency_text), not_aplus_text: str(o.not_aplus_text),
    groups: SW_GROUPS.map((k) => groups.find((g) => g.key === k)).filter((g): g is SwGroup => !!g),
    pre_new_text: str(o.pre_new_text), unscreened_text: str(o.unscreened_text), empty_text: str(o.empty_text),
    fold: strs(o.fold), refresh_sec: typeof sec === 'number' && Number.isFinite(sec) && sec > 0 ? sec : null,
    fault_text: str(o.fault_text),
  };
}

/** The chip's words: a potential that still stands always carries "not A+". */
export const swChip = (r: SwRow, g: SwGroupKey): string => (SW_POTENTIAL_GROUPS.includes(g) ? `${r.state_label} · not A+` : r.state_label);
/** Criteria the server counts as met but only partly judged ("stop within 5% · half-ADR not judged"): said out loud. */
export const swPartly = (r: SwRow): string[] => r.met.filter((m) => /not judged/i.test(m));
