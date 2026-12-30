/* 🥇 Luk · undercut and reclaim (2026-12-30, luk undercut spec §3.4 / §3.8). OBSERVATION ONLY, unmeasured.
 * The payload of GET /chart-maps/undercut, read defensively: any key may be null or missing, and an answer that is not this
 * payload parses to null. Every word, count and price is the server's: nothing here computes a level, a stage or a count.
 * Dropped: a row whose stage is not its group's, an unknown kind, an unknown stage. "Last known" takes any known stage. */

export const LUK_UNDERCUT_PATH = '/chart-maps/undercut';

export const LU_KINDS = ['ema9', 'ema21', 'ema50', 'vwap', 'pdl', 'orl'] as const;
export type LuKind = (typeof LU_KINDS)[number];
export const LU_STAGES = ['breach', 'reclaim_1m', 'confirm_5m', 'unconfirmed_5m', 'invalidated'] as const;
export type LuStage = (typeof LU_STAGES)[number];
export const LU_DAILY_STAGE = 'daily_close_under';
/** The words on a row that the OTHER list also holds. */
export const LU_ALSO_WORD: Record<string, string> = { luk_pass: 'also Luk list', golden_cross: 'also Golden Cross' };

export interface LuStep { stage: LuStage; label: string; bar_et: string | null; frame: string | null; lag_text: string | null; late: boolean | null }
export interface LuRow {
  id: string; symbol: string; cohorts: string[]; kind: LuKind; kind_label: string; stage: LuStage; level_text: string | null;
  level_note: string | null; close_text: string | null; vs_level_pct: number | null; steps: LuStep[]; inval_text: string | null;
  context: string[]; on_list: boolean; last_read_text: string | null;
}
export interface LuGroup { stage: LuStage; label: string; tone: 'warn' | 'plain'; names_n: number | null; rows_n: number | null; rows: LuRow[]; more_n: number }
export interface LuLastKnown { label: string; names_n: number | null; rows_n: number | null; rows: LuRow[]; more_n: number }
export interface LuPart { label: string | null; names_n: number | null; groups: LuGroup[]; last_known: LuLastKnown | null }
export interface LuDailyRow {
  id: string; symbol: string; cohorts: string[]; kind: LuKind; kind_label: string; text: string | null; level_text: string | null;
  close_text: string | null; vs_level_pct: number | null; lag_text: string | null; late: boolean | null; context: string[];
}
export interface LuDaily { label: string; read_n: number | null; unavailable_text: string | null; names_n: number | null; rows_n: number | null; rows: LuDailyRow[] }
export interface LuMember { symbol: string; cross_text: string | null; intraday: string | null; intraday_text: string | null; sides_text: string | null }
export interface LuMembers { n: number | null; read_n: number | null; text: string | null; rows: LuMember[] }
/** The last three: how much of the board's stock list its build could judge. Served on the Golden Cross entry only. */
export interface LuCohort {
  key: string; label: string; n: number | null; text: string | null; problem_text: string | null;
  scanned_n: number | null; stale_n: number | null; no_bars_n: number | null;
}
export interface LuKindRead { key: LuKind; label: string; names_n: number | null; unavailable_text: string | null; under_since_open_n: number | null }
export interface LuRun { text: string | null; stale: boolean; problem_text: string | null }
export interface LuPayload {
  state: 'off' | 'ok' | 'unavailable'; title: string; run: LuRun | null; summary_text: string | null; cohort: string; cohorts: LuCohort[];
  kind: string; kinds: LuKindRead[]; main: LuPart | null; vwap: LuPart | null; daily: LuDaily | null; members: LuMembers | null;
  empty_text: string | null; fold: string[]; refresh_sec: number | null; fault_text: string | null;
}
/** What the page asks for. '' = the server's own default. */
export interface LuAsk { cohort: string; kind: string; full: boolean }

const obj = (x: unknown): Record<string, unknown> | null => (x && typeof x === 'object' && !Array.isArray(x) ? (x as Record<string, unknown>) : null);
const str = (x: unknown): string | null => (typeof x === 'string' && x.trim() ? x : null);
const num = (x: unknown): number | null => (typeof x === 'number' && Number.isFinite(x) ? x : null);
const arr = (x: unknown): unknown[] => (Array.isArray(x) ? x : []);
const strs = (x: unknown): string[] => arr(x).filter((s): s is string => !!str(s));
const kept = <T,>(xs: unknown, f: (x: unknown) => T | null): T[] => arr(xs).map(f).filter((v): v is T => v !== null);
const isKind = (x: unknown): x is LuKind => (LU_KINDS as readonly unknown[]).includes(x);
const isStage = (x: unknown): x is LuStage => (LU_STAGES as readonly unknown[]).includes(x);

function step(x: unknown): LuStep | null {
  const o = obj(x);
  if (!o || !isStage(o.stage)) return null;
  return {
    stage: o.stage, label: str(o.label) ?? o.stage, bar_et: str(o.bar_et), frame: str(o.frame), lag_text: str(o.lag_text),
    late: typeof o.late === 'boolean' ? o.late : null,
  };
}

function row(x: unknown): LuRow | null {
  const o = obj(x);
  const symbol = str(o?.symbol);
  if (!o || !symbol || !isKind(o.kind) || !isStage(o.stage)) return null;
  return {
    id: str(o.id) ?? `${symbol}|${o.kind}`, symbol, cohorts: strs(o.cohorts), kind: o.kind, kind_label: str(o.kind_label) ?? o.kind,
    stage: o.stage, level_text: str(o.level_text), level_note: str(o.level_note), close_text: str(o.close_text),
    vs_level_pct: num(o.vs_level_pct), steps: kept(o.steps, step), inval_text: str(o.inval_text), context: strs(o.context),
    on_list: o.on_list === true, last_read_text: str(o.last_read_text),
  };
}

function group(x: unknown): LuGroup | null {
  const o = obj(x);
  if (!o || !isStage(o.stage)) return null;
  return {
    stage: o.stage, label: str(o.label) ?? o.stage, tone: o.tone === 'warn' ? 'warn' : 'plain', names_n: num(o.names_n), rows_n: num(o.rows_n),
    rows: kept(o.rows, row).filter((r) => r.stage === o.stage), more_n: num(o.more_n) ?? 0,
  };
}

function part(x: unknown): LuPart | null {
  const o = obj(x);
  if (!o) return null;
  const lk = obj(o.last_known);
  return {
    label: str(o.label), names_n: num(o.names_n), groups: kept(o.groups, group),
    last_known: lk ? {
      label: str(lk.label) ?? 'Not read any more · last known', names_n: num(lk.names_n), rows_n: num(lk.rows_n),
      rows: kept(lk.rows, row), more_n: num(lk.more_n) ?? 0,
    } : null,
  };
}

function dailyRow(x: unknown): LuDailyRow | null {
  const o = obj(x);
  const symbol = str(o?.symbol);
  if (!o || !symbol || !isKind(o.kind) || o.stage !== LU_DAILY_STAGE) return null;
  return {
    id: str(o.id) ?? `${symbol}|${o.kind}`, symbol, cohorts: strs(o.cohorts), kind: o.kind, kind_label: str(o.kind_label) ?? o.kind,
    text: str(o.text), level_text: str(o.level_text), close_text: str(o.close_text), vs_level_pct: num(o.vs_level_pct),
    lag_text: str(o.lag_text), late: typeof o.late === 'boolean' ? o.late : null, context: strs(o.context),
  };
}

function daily(x: unknown): LuDaily | null {
  const o = obj(x);
  if (!o) return null;
  return {
    label: str(o.label) ?? 'Closed under a daily EMA', read_n: num(o.read_n), unavailable_text: str(o.unavailable_text),
    names_n: num(o.names_n), rows_n: num(o.rows_n), rows: kept(o.rows, dailyRow),
  };
}

function members(x: unknown): LuMembers | null {
  const o = obj(x);
  if (!o) return null;
  return {
    n: num(o.n), read_n: num(o.read_n), text: str(o.text),
    rows: kept(o.rows, (m) => {
      const r = obj(m);
      const symbol = str(r?.symbol);
      if (!r || !symbol) return null;
      return { symbol, cross_text: str(r.cross_text), intraday: str(r.intraday), intraday_text: str(r.intraday_text), sides_text: str(r.sides_text) };
    }),
  };
}

/** The served payload, or null for anything that is not it. */
export function parseUndercut(x: unknown): LuPayload | null {
  const o = obj(x);
  if (!o || (o.state !== 'off' && o.state !== 'ok' && o.state !== 'unavailable')) return null;
  const run = obj(o.run);
  const sec = num(o.refresh_sec);
  return {
    state: o.state, title: str(o.title) ?? (o.state === 'off' ? 'Undercut · reclaim' : 'Undercut · reclaim · observation, unmeasured'),
    run: run ? { text: str(run.text), stale: run.stale === true, problem_text: str(run.problem_text) } : null,
    summary_text: str(o.summary_text), cohort: str(o.cohort) ?? '',
    cohorts: kept(o.cohorts, (c) => {
      const r = obj(c);
      const key = str(r?.key);
      return r && key ? {
        key, label: str(r.label) ?? key, n: num(r.n), text: str(r.text), problem_text: str(r.problem_text),
        scanned_n: num(r.scanned_n), stale_n: num(r.stale_n), no_bars_n: num(r.no_bars_n),
      } : null;
    }),
    kind: str(o.kind) ?? '',
    kinds: kept(o.kinds, (k) => {
      const r = obj(k);
      if (!r || !isKind(r.key)) return null;
      return {
        key: r.key, label: str(r.label) ?? r.key, names_n: num(r.names_n), unavailable_text: str(r.unavailable_text),
        under_since_open_n: num(r.under_since_open_n),
      };
    }),
    main: part(o.main), vwap: part(o.vwap), daily: daily(o.daily), members: members(o.members), empty_text: str(o.empty_text),
    fold: strs(o.fold), refresh_sec: sec !== null && sec > 0 ? sec : null, fault_text: str(o.fault_text),
  };
}

export function undercutUrl(ask: LuAsk): string {
  const q = new URLSearchParams();
  if (ask.cohort) q.set('cohort', ask.cohort);
  if (ask.kind) q.set('kind', ask.kind);
  if (ask.full) q.set('full', '1');
  const s = q.toString();
  return s ? `${LUK_UNDERCUT_PATH}?${s}` : LUK_UNDERCUT_PATH;
}

/** Served counts in words. A count is NAMES; the rows are named too when one name holds more than one. */
export function luCount(names: number | null, rows: number | null = null): string {
  if (names === null) return '';
  const n = `${names} ${names === 1 ? 'name' : 'names'}`;
  return rows !== null && rows > names ? `${n}, ${rows} rows` : n;
}

/** How much the list's build read, in one line. Any of the three counts missing = no line: an unknown count is never a 0. */
export function luBuilt(c: LuCohort | null): string | null {
  if (!c || c.scanned_n === null || c.stale_n === null || c.no_bars_n === null) return null;
  const n = (v: number) => v.toLocaleString('en-US');
  return `list built from ${n(c.scanned_n)} ${c.scanned_n === 1 ? 'name' : 'names'} read · ${n(c.stale_n)} stale · ${n(c.no_bars_n)} with no bars`;
}

export const luPct = (v: number | null): string | null => (v === null ? null : `${v > 0 ? '+' : ''}${v.toFixed(2)}%`);
export const luPartHasRows = (p: LuPart | null): boolean => !!p && (p.groups.some((g) => g.rows.length > 0) || (p.last_known?.rows.length ?? 0) > 0);
