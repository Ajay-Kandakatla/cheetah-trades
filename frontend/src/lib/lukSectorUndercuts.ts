/* 🥇 Luk · ⤵️ Undercut subtab (2026-12-30, undercut tab spec §3.6 / §3.7). OBSERVATION ONLY, unmeasured.
 * The payload of GET /chart-maps/sector-undercuts, read defensively: any key may be null or missing, and an answer that is not
 * this payload parses to null. Every word, price, rank and state is the server's. The page's own order choice only re-orders
 * rows by a number the server sent; it computes none. An unknown number is never a 0. */

export const LUK_SECTOR_UC_PATH = '/chart-maps/sector-undercuts';
export type UcScope = 'long' | 'lagging';
/** The two addresses of the subtab (`?tab=luk&sub=…`) and the list each one asks for. */
export const LUK_UC_SUBS: Readonly<Record<string, UcScope>> = { undercut: 'long', undercut_lagging: 'lagging' };
export const LUK_UC_SUB = 'undercut';
/** The link in the sub bar, and the served sub it stands after. */
export const LUK_UC_TAB = { emoji: '⤵️', label: 'Undercut', title: 'Leading and Mediocre sectors, on daily closes. An observation, unmeasured' } as const;
export const LUK_UC_AFTER = 'shorts';

/** The list this sub asks for, or null for every other sub. Own keys only: `sub=constructor` is not this tab. */
export function lukUcScope(sub: string | null | undefined): UcScope | null {
  return sub && Object.prototype.hasOwnProperty.call(LUK_UC_SUBS, sub) ? LUK_UC_SUBS[sub] : null;
}

/** Where the link goes in the served sub bar: after ↓ Shorts, last when that sub is not served. */
export function lukUcSlot(subs: ReadonlyArray<{ key: string }>): number {
  const i = subs.findIndex((s) => s.key === LUK_UC_AFTER);
  return i < 0 ? subs.length : i + 1;
}

export const UC_STATES = ['confirmed', 'forming', 'undercut', 'approaching', 'failed', 'stale'] as const;
export type UcState = (typeof UC_STATES)[number];
export const UC_STATE_WORD: Record<UcState, string> = {
  confirmed: 'CONFIRMED · Luk A+', forming: 'RECLAIM FORMING', undercut: 'UNDERCUT', approaching: 'APPROACHING', failed: 'FAILED', stale: 'STALE',
};

export interface UcAplus { session: string | null; text: string; outcome_text: string | null }
export interface UcLevel { label: string; text: string | null; known_text: string | null; dist_text: string | null }
export interface UcLast { text: string | null; at_text: string | null; age_text: string | null; note: string | null }
export interface UcRs { n: number; vs_qqq: number | null; vs_sector: number | null }
/** The Mediocre check as served: `true` passes, `false` does not, null = not known. A view filter, unmeasured. */
export interface UcGate { pass: boolean | null; text: string }
export interface UcRow {
  symbol: string; sector: string | null; sector_tier_text: string | null; industry_text: string | null; own_tier_text: string | null;
  why_text: string | null; aplus: UcAplus[]; level: UcLevel | null; level_why: string | null; undercut_text: string | null;
  reclaim_text: string | null; fail_text: string | null; failed_before_text: string | null; today_steps: string[]; last: UcLast | null;
  rs: UcRs[]; daily_text: string | null; weekly_text: string | null; spread_text: string | null;
  trend: { key: string | null; text: string | null; warn: string | null } | null; rvol_text: string | null;
  room: { text: string | null; why: string | null } | null; inval_text: string | null; risk_text: string | null; rr_text: string | null;
  chase_text: string | null; others: string[]; chips: string[];
  research: { title: string; ob_text: string | null; why: string | null } | null;
  /** null = the check does not apply to this row, or the API is older than it. */
  gate: UcGate | null;
}
export interface UcStaleRow { symbol: string; sector: string | null; reason_text: string | null }
/** `held_rows` are the Mediocre names that do not pass the check: served, and drawn only when he asks for them. */
export interface UcGroup {
  key: string; state: UcState; label: string; n: number | null; open: boolean; more_n: number; rows: UcRow[]; stale: UcStaleRow[];
  held_n: number; held_more_n: number; held_rows: UcRow[];
}
export interface UcSector {
  name: string; etf: string | null; tier_text: string | null; context_text: string | null; rank_text: string | null; weekly_text: string | null;
  names_n: number | null; listed_n: number | null;
  /** The stored tier in the source's own numbers, the tier each window's rank would give, and whether the 5-session one differs. */
  source_text: string | null; rank_tier_text: string | null; differs: boolean | null; differs_text: string | null; differs_rank_text: string | null;
}
export interface UcLeftOut { label: string; lagging: string[]; link_text: string | null; link_sub: string | null; other_text: string | null }
export interface UcPayload {
  state: 'off' | 'ok' | 'warming' | 'unavailable'; title: string; scope: UcScope | null; as_of: string | null; head_text: string | null;
  left_out: UcLeftOut | null; gate_note: string | null; tier_note: string | null; outside: { symbol: string; text: string }[]; market_text: string | null;
  today_text: string | null; sort_text: string | null; sectors: UcSector[]; groups: UcGroup[]; focus: { symbol: string; text: string } | null;
  coverage_text: string | null; stale_text: string | null; fold: string[]; refresh_sec: number | null; fault_text: string | null;
}
export interface UcAsk { scope: UcScope; full: boolean; focus: string | null }

const obj = (x: unknown): Record<string, unknown> | null => (x && typeof x === 'object' && !Array.isArray(x) ? (x as Record<string, unknown>) : null);
const str = (x: unknown): string | null => (typeof x === 'string' && x.trim() ? x : null);
const num = (x: unknown): number | null => (typeof x === 'number' && Number.isFinite(x) ? x : null);
const arr = (x: unknown): unknown[] => (Array.isArray(x) ? x : []);
const strs = (x: unknown): string[] => arr(x).filter((s): s is string => !!str(s));
const kept = <T,>(xs: unknown, f: (x: unknown) => T | null): T[] => arr(xs).map(f).filter((v): v is T => v !== null);
const yesNo = (x: unknown): boolean | null => (typeof x === 'boolean' ? x : null);
const isState = (x: unknown): x is UcState => (UC_STATES as readonly unknown[]).includes(x);

/** A 1-minute step: the parent strip's step (label, bar time, how far behind it was read), or a plain served line. */
function step(x: unknown): string | null {
  const o = obj(x);
  if (!o) return str(x);
  const head = [str(o.label), str(o.bar_et)].filter(Boolean).join(' ');
  return head ? [head, str(o.lag_text)].filter(Boolean).join(' · ') : null;
}

/** Only a served `true` passes and only a served `false` fails. An answer that is neither is not known, and its words go with it. */
function gate(x: unknown): UcGate | null {
  const o = obj(x);
  if (!o) return null;
  const pass = yesNo(o.pass);
  const said = pass !== null || o.pass === null ? str(o.text) : null;
  return { pass, text: said ?? (pass === true ? 'passes the Mediocre check' : pass === false ? 'does not pass the Mediocre check' : 'Mediocre check not known') };
}

function row(x: unknown): UcRow | null {
  const o = obj(x);
  const symbol = str(o?.symbol);
  if (!o || !symbol) return null;
  const lv = obj(o.level), last = obj(o.last), trend = obj(o.trend), room = obj(o.room), res = obj(o.research);
  return {
    symbol, sector: str(o.sector), sector_tier_text: str(o.sector_tier_text), industry_text: str(o.industry_text), own_tier_text: str(o.own_tier_text),
    why_text: str(o.why_text),
    aplus: kept(o.aplus, (a) => {
      const r = obj(a);
      const text = str(r?.text);
      return r && text ? { session: str(r.session), text, outcome_text: str(r.outcome_text) } : null;
    }),
    level: lv && str(lv.label) ? { label: str(lv.label)!, text: str(lv.text), known_text: str(lv.known_text), dist_text: str(lv.dist_text) } : null,
    level_why: str(o.level_why), undercut_text: str(o.undercut_text), reclaim_text: str(o.reclaim_text), fail_text: str(o.fail_text),
    failed_before_text: str(o.failed_before_text), today_steps: kept(o.today_steps, step),
    last: last ? { text: str(last.text), at_text: str(last.at_text), age_text: str(last.age_text), note: str(last.note) } : null,
    rs: kept(o.rs, (l) => {
      const r = obj(l);
      const n = num(r?.n);
      return r && n !== null ? { n, vs_qqq: num(r.vs_qqq), vs_sector: num(r.vs_sector) } : null;
    }),
    daily_text: str(o.daily_text), weekly_text: str(o.weekly_text), spread_text: str(o.spread_text),
    trend: trend ? { key: str(trend.key), text: str(trend.text), warn: str(trend.warn) } : null, rvol_text: str(o.rvol_text),
    room: room ? { text: str(room.text), why: str(room.why) } : null, inval_text: str(o.inval_text), risk_text: str(o.risk_text),
    rr_text: str(o.rr_text), chase_text: str(o.chase_text), others: strs(o.others), chips: strs(o.chips),
    research: res ? { title: str(res.title) ?? 'Separate research, not a stop and not an average', ob_text: str(res.ob_text), why: str(res.why) } : null,
    gate: gate(o.gate),
  };
}

function group(x: unknown): UcGroup | null {
  const o = obj(x);
  if (!o || !isState(o.state)) return null;
  const old = o.state === 'stale';
  const held = old ? [] : kept(o.held_rows, row);
  return {
    key: str(o.key) ?? o.state, state: o.state, label: str(o.label) ?? UC_STATE_WORD[o.state], n: num(o.n), open: o.open === true, more_n: num(o.more_n) ?? 0,
    rows: old ? [] : kept(o.rows, row),
    stale: old ? kept(o.rows, (r) => {
      const s = obj(r);
      const symbol = str(s?.symbol);
      return s && symbol ? { symbol, sector: str(s.sector), reason_text: str(s.reason_text) } : null;
    }) : [],
    held_n: num(o.held_n) ?? held.length, held_more_n: num(o.held_more_n) ?? 0, held_rows: held,
  };
}

const STATES = ['off', 'ok', 'warming', 'unavailable'] as const;

/** The served payload, or null for anything that is not it. */
export function parseSectorUndercuts(x: unknown): UcPayload | null {
  const o = obj(x);
  const state = STATES.find((s) => s === o?.state);
  if (!o || !state) return null;
  const left = obj(o.left_out), focus = obj(o.focus);
  const sec = num(o.refresh_sec);
  return {
    state, title: str(o.title) ?? 'Undercut · observation, unmeasured', scope: o.scope === 'long' || o.scope === 'lagging' ? o.scope : null,
    as_of: str(o.as_of), head_text: str(o.head_text),
    left_out: left ? {
      label: str(left.label) ?? 'Not in this list',
      lagging: kept(left.lagging, (l) => str(obj(l)?.text)),
      link_text: str(left.link_text), link_sub: lukUcScope(str(left.link_sub)) ? str(left.link_sub) : null, other_text: str(left.other_text),
    } : null,
    gate_note: str(o.gate_note), tier_note: str(o.tier_note),
    outside: kept(o.outside, (l) => { const r = obj(l); const s = str(r?.symbol); return r && s ? { symbol: s, text: str(r.text) ?? '' } : null; }),
    market_text: str(o.market_text), today_text: str(o.today_text), sort_text: str(o.sort_text),
    sectors: kept(o.sectors, (l) => {
      const r = obj(l);
      const name = str(r?.name);
      return r && name ? {
        name, etf: str(r.etf), tier_text: str(r.tier_text), context_text: str(r.context_text), rank_text: str(r.rank_text), weekly_text: str(r.weekly_text),
        names_n: num(r.names_n), listed_n: num(r.listed_n),
        source_text: str(r.source_text), rank_tier_text: str(r.rank_tier_text), differs: yesNo(r.differs), differs_text: str(r.differs_text),
        differs_rank_text: str(r.differs_rank_text),
      } : null;
    }),
    groups: kept(o.groups, group),
    focus: focus && str(focus.symbol) && str(focus.text) ? { symbol: str(focus.symbol)!, text: str(focus.text)! } : null,
    coverage_text: str(o.coverage_text), stale_text: str(o.stale_text), fold: strs(o.fold), refresh_sec: sec !== null && sec > 0 ? sec : null,
    fault_text: str(o.fault_text),
  };
}

export function sectorUndercutsUrl(ask: UcAsk): string {
  const q = new URLSearchParams({ scope: ask.scope });
  if (ask.full) q.set('full', '1');
  if (ask.focus) q.set('focus', ask.focus);
  return `${LUK_SECTOR_UC_PATH}?${q.toString()}`;
}

/** Served points as printed. A missing number is said, never drawn as 0. */
export function ucPts(v: number | null): string {
  if (v === null) return 'not known';
  const t = Math.abs(v).toFixed(1);
  return t === '0.0' ? '0.0' : `${v > 0 ? '+' : '−'}${t}`;
}

export const ucNames = (n: number | null): string => (n === null ? 'count not known' : `${n} ${n === 1 ? 'name' : 'names'}`);

/** The names behind the Mediocre button, over all groups. */
export const ucHeld = (d: UcPayload): number => d.groups.reduce((n, g) => n + g.held_n, 0);
const heldWords = (n: number) => `${n} Mediocre ${n === 1 ? 'name that does' : 'names that do'} not pass`;
export const ucHeldButton = (n: number, on: boolean): string => `${on ? 'Hide' : 'Show'} ${heldWords(n)}`;
/** The part of a group's head that says how many it holds back; '' when none. */
export const ucHeldHead = (g: UcGroup, on: boolean): string => (
  g.held_n <= 0 ? '' : on ? ` · ${g.held_n} that ${g.held_n === 1 ? 'does' : 'do'} not pass, below` : ` · ${g.held_n} hidden`
);

/** How the rows are ordered: '' = as the server listed them, 'symbol', or one of the served return lengths. */
export type UcSort = '' | 'symbol' | number;
/** The return lengths the server sent, for the order buttons. */
export function ucLegs(d: UcPayload): number[] {
  return [...new Set(d.groups.flatMap((g) => [...g.rows, ...g.held_rows].flatMap((r) => r.rs.map((l) => l.n))))].sort((a, b) => a - b);
}

/** Re-orders one group's rows. The sector tiers keep the server's own order (Leading before Mediocre); a missing number goes
 *  last in its tier; equal rows keep the served order. Drops nothing. */
export function ucSorted(rows: UcRow[], by: UcSort): UcRow[] {
  if (by === '') return rows;
  const tiers = [...new Set(rows.map((r) => r.sector_tier_text))];
  const at = (r: UcRow) => r.rs.find((l) => l.n === by)?.vs_qqq ?? null;
  return [...rows].sort((a, b) => {
    const t = tiers.indexOf(a.sector_tier_text) - tiers.indexOf(b.sector_tier_text);
    if (t) return t;
    if (by === 'symbol') return a.symbol < b.symbol ? -1 : a.symbol > b.symbol ? 1 : 0;
    const x = at(a), y = at(b);
    if (x === null || y === null) return (x === null ? 1 : 0) - (y === null ? 1 : 0);
    return y - x;
  });
}

/** Why the rows stand in this order, in words. */
export function ucSortText(d: UcPayload, by: UcSort): string | null {
  if (by === '') return d.sort_text;
  const what = by === 'symbol' ? 'ticker, A to Z' : `points over QQQ in ${by} sessions, most first, not known last`;
  return `Your order: sector tier first, then ${what}. Only the rows shown here.`;
}

/** A row with no 1-minute step: the reader has not run (the served "today" line says so, or says nothing), or it ran and had none. */
export function ucNoSteps(d: UcPayload): string {
  return !d.today_text || /not computed yet/i.test(d.today_text) ? 'not computed yet' : 'none served for this name';
}
