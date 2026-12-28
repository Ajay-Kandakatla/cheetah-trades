/* researchWatch — types, shape guards and request helpers for the 🔬 Research Watch List tab (2026-12-28, spec §3.5 / §4).
 *
 * Backend: research_watch/tab.py (one read) and research_watch/api.py (one edit route). A pin stays until it is archived.
 * Every label, count, day, limit and sentence is SERVED; nothing here computes, ranks or judges. The market facts of a pin
 * are the 🔭 Analyst Targets row, guarded by lib/analystTargetsTab, never by a second version here.
 *
 * Unknown is never a pass: a block that is missing, malformed or does not add up reads "unknown", and an answer without its
 * groups is unreadable, never an empty roster. Research / watch only.
 *
 * lib/chartMaps may read RW_OWN_PARAMS inside a function only: analystTargetsTab reads chartMaps, so a read while the
 * modules load would come too early. */
import {
  attFin, attIsoDay, attLines, attPayload, attRow, attStr,
  type AttFudHead, type AttLine, type AttPage, type AttRiskLegend, type AttRow,
} from './analystTargetsTab';

export const RW_TAB_KEY = 'research_watch';
export const RW_PATH = '/chart-maps/research-watch';
export const RW_EDIT_PATH = '/chart-maps/research-watch/edit';
/** The name the ticker page's back button prints. */
export const RW_BACK_LABEL = 'Research Watch List';

export const RW_ADD_PARAM = 'rw_add';
export const RW_GROUP_PARAM = 'rw_group';
export const RW_REASON_PARAM = 'rw_reason';
/** A filled-in link's parameters. They leave the address when the form closes or he changes tab. */
export const RW_OWN_PARAMS: ReadonlyArray<string> = [RW_ADD_PARAM, RW_GROUP_PARAM, RW_REASON_PARAM];

export const RW_UNKNOWN = 'unknown';
const WEAK_WORDS = 'weak revenue base';

export type RwStatus = 'active' | 'archived';
export type RwKeyLabel = { key: string; label: string };
export type RwPart = RwKeyLabel & {
  state: 'pass' | 'fail' | 'unknown'; text: string | null; as_of: string | null; why: string | null;
};
export type RwNow = {
  state: 'met' | 'fail' | 'unknown'; text: string; weak_base: boolean | null; days_text: string | null; parts: RwPart[];
};
export type RwPin = {
  /** null = the answer did not say; no control is offered then. */
  status: RwStatus | null; reason: string | null; asked: string | null; listing_note: string | null;
  flags: { key: string; text: string }[]; origin_text: string | null; added_day: string | null; archived_day: string | null;
  archive_note: string | null; review_note: string | null; review_text: string;
};
export type RwListing = { state: 'on_file' | 'not_on_file' | 'unknown'; exchange: string | null; text: string | null };
export type RwRow = {
  symbol: string; name: string | null; group: string; groups: RwKeyLabel[]; pin: RwPin; listing: RwListing; now: RwNow;
  strict: { group: string; text: string }; chart: { text: string }; facts: AttRow;
};
export type RwGroup = RwKeyLabel & { note: string | null; active: number | null; archived: number | null; line: string | null };
export type RwPage = Omit<AttPage, 'section'>;
/** One page of one group. `unreadable` = some of its rows had no ticker. */
export type RwList = { group: string; status: RwStatus | null; page: RwPage | null; rows: RwRow[]; unreadable: boolean };
export type RwLookup = { symbol: string; state: string; text: string | null; row: RwRow | null };
export type RwLimits = { reason_max: number | null; note_max: number | null; label_max: number | null };
export type RwPayload = {
  status: 'ready' | 'error'; reason: string | null; headline: string; generated_at: string | null; session_close: string | null;
  scan_at: string | null; writes: { on: boolean; text: string | null }; limits: RwLimits;
  counts: { archived: number | null; line: string | null }; groups: RwGroup[]; params: { group: string | null; status: RwStatus | null };
  list: RwList | null; lookup: RwLookup | null; risk_legend: AttRiskLegend; lines: AttLine[]; fud: AttFudHead | null;
};

const isObj = (v: unknown): v is Record<string, unknown> => v != null && typeof v === 'object' && !Array.isArray(v);
const obj = (v: unknown): Record<string, unknown> => (isObj(v) ? v : {});
const strOr = (v: unknown): string | null => (attStr(v) ? v : null);
const numOr = (v: unknown): number | null => (attFin(v) ? v : null);
const list = (v: unknown): Record<string, unknown>[] => (Array.isArray(v) ? v.filter(isObj) : []);
const keyed = (v: unknown) => list(v).filter((x) => attStr(x.key))
  .map((x) => ({ x, key: x.key as string, label: strOr(x.label) ?? (x.key as string) }));
const statusOr = (v: unknown): RwStatus | null => (v === 'active' || v === 'archived' ? v : null);

/** The served label. "met" is kept only with served words and parts that all pass, "fail" only with a part that fails;
 *  anything else is unknown. */
export function rwNow(v: unknown): RwNow {
  const x = obj(v);
  const parts: RwPart[] = keyed(x.parts).map(({ x: p, key, label }) => ({
    key, label, state: p.state === 'pass' || p.state === 'fail' ? p.state : 'unknown', text: strOr(p.text), as_of: strOr(p.as_of),
    why: strOr(p.why),
  }));
  const weak = typeof x.weak_base === 'boolean' ? x.weak_base : null;
  const rest = { weak_base: weak, days_text: strOr(x.days_text), parts };
  if (attStr(x.text)) {
    if (x.state === 'met' && parts.length > 0 && parts.every((p) => p.state === 'pass')) return { state: 'met', text: x.text, ...rest };
    if (x.state === 'fail' && parts.some((p) => p.state === 'fail')) return { state: 'fail', text: x.text, ...rest };
    if (x.state === 'unknown') return { state: 'unknown', text: x.text, ...rest };
  }
  return { state: 'unknown', text: weak === true ? `${RW_UNKNOWN} · ${WEAK_WORDS}` : RW_UNKNOWN, ...rest };
}

const NOW_MARK = { met: '✓', fail: '✗', unknown: '?' } as const;
const PART_MARK = { pass: '✓', fail: '✗', unknown: '?' } as const;
export const rwNowMark = (n: RwNow): string => NOW_MARK[n.state];
export const rwPartMark = (p: RwPart): string => PART_MARK[p.state];

const STRICT_GROUPS: ReadonlySet<string> = new Set(['met', 'unknown', 'fail', 'not_judged']);

function rwPin(v: unknown): RwPin {
  const x = obj(v);
  const review = obj(x.review);
  return {
    status: statusOr(x.status), reason: strOr(x.reason), asked: strOr(x.asked), listing_note: strOr(x.listing_note),
    flags: list(x.flags).filter((f) => attStr(f.key) && attStr(f.text)).map((f) => ({ key: f.key as string, text: f.text as string })),
    origin_text: strOr(x.origin_text), added_day: attIsoDay(x.added_day), archived_day: attIsoDay(x.archived_day),
    archive_note: strOr(x.archive_note), review_note: strOr(review.note),
    /* Only a served null says there was no review; a missing one is unknown. */
    review_text: strOr(x.review_text) ?? (attIsoDay(review.day) ? `reviewed ${attIsoDay(review.day)}`
      : x.review === null ? 'not reviewed yet' : 'review unknown'),
  };
}

/** One pin, or null without a ticker and a group. Facts of another ticker, or none, become empty ones: they print unknown. */
export function rwRow(v: unknown): RwRow | null {
  if (!isObj(v) || !attStr(v.symbol) || !attStr(v.group)) return null;
  const facts = attRow(v.facts);
  const listing = obj(v.listing);
  const strict = obj(v.strict);
  const known = attStr(strict.group) && STRICT_GROUPS.has(strict.group) && attStr(strict.text);
  return {
    symbol: v.symbol, name: strOr(v.name), group: v.group,
    groups: keyed(v.groups).map(({ key, label }) => ({ key, label })),
    pin: rwPin(v.pin),
    listing: {
      state: listing.state === 'on_file' || listing.state === 'not_on_file' ? listing.state : 'unknown',
      exchange: strOr(listing.exchange), text: strOr(listing.text),
    },
    now: rwNow(v.now),
    strict: known ? { group: strict.group as string, text: strict.text as string } : { group: RW_UNKNOWN, text: RW_UNKNOWN },
    chart: { text: strOr(obj(v.chart).text) ?? 'chart context unknown' },
    facts: facts && facts.symbol === v.symbol ? facts : attRow({ symbol: v.symbol })!,
  };
}

function rwList(v: unknown): RwList | null {
  if (!isObj(v) || !attStr(v.group) || !Array.isArray(v.rows)) return null;
  const g = obj(v.page);
  const rows = v.rows.map(rwRow);
  return {
    group: v.group, status: statusOr(v.status), rows: rows.filter((r): r is RwRow => r !== null), unreadable: rows.includes(null),
    page: attFin(g.number) && attFin(g.pages)
      ? { number: g.number, pages: g.pages, size: numOr(g.size), total: numOr(g.total), from: numOr(g.from), to: numOr(g.to) } : null,
  };
}

/** The answer, or null when it is not this tab's or a ready one does not carry its groups. */
export function rwPayload(v: unknown): RwPayload | null {
  if (!isObj(v) || (v.status !== 'ready' && v.status !== 'error')) return null;
  if (v.status === 'ready' && !Array.isArray(v.groups)) return null;
  const writes = obj(v.writes);
  const limits = obj(v.limits);
  const counts = obj(v.counts);
  const params = obj(v.params);
  const look = isObj(v.lookup) && attStr(v.lookup.symbol) && attStr(v.lookup.state) ? v.lookup : null;
  return {
    status: v.status, reason: strOr(v.reason), headline: strOr(v.headline) ?? '', generated_at: strOr(v.generated_at),
    session_close: strOr(v.session_close), scan_at: strOr(v.scan_at),
    writes: { on: writes.on === true, text: strOr(writes.text) },
    limits: { reason_max: numOr(limits.reason_max), note_max: numOr(limits.note_max), label_max: numOr(limits.label_max) },
    counts: { archived: numOr(counts.archived), line: strOr(counts.line) },
    groups: keyed(v.groups).map(({ x, key, label }) => ({
      key, label, note: strOr(x.note), active: numOr(x.active), archived: numOr(x.archived), line: strOr(x.line),
    })),
    params: { group: strOr(params.group), status: statusOr(params.status) },
    list: rwList(v.list),
    lookup: look ? { symbol: look.symbol as string, state: look.state as string, text: strOr(look.text), row: rwRow(look.row) } : null,
    /* The #42 guard, on the two keys it shares with this answer. */
    risk_legend: attPayload({ status: v.status, risk_legend: v.risk_legend })!.risk_legend,
    lines: attLines(v.lines),
    fud: isObj(v.fud) ? (v.fud as AttFudHead) : null,
  };
}

export type RwAsk = { group?: string; status?: RwStatus | null; page?: number; symbol?: string };
/** Only what carries a value: the first read sends nothing, so the server decides what opens. */
export function rwQuery(a: RwAsk): string {
  const q = new URLSearchParams();
  if (attStr(a.group)) q.set('group', a.group);
  if (a.status) q.set('status', a.status);
  if (attFin(a.page)) q.set('page', String(a.page));
  if (attStr(a.symbol)) q.set('symbol', a.symbol.trim());
  const s = q.toString();
  return s ? `?${s}` : '';
}

/* ── editing ─────────────────────────────────────────────────────────────── */

export type RwBody =
  | { act: 'add'; symbol: string; group: string; reason: string }
  | { act: 'archive' | 'review'; symbol: string; group: string; note?: string }
  | { act: 'reason'; symbol: string; group: string; reason: string }
  | { act: 'add_group'; label: string };
/** `done` = the server says it saved. `reread` = the lists may differ from what is on screen. */
export type RwAnswer = { state: string; text: string; group: string | null; done: boolean; reread: boolean };

const DONE: ReadonlySet<string> = new Set(['added', 'repinned', 'archived', 'reviewed', 'saved']);

/** What the edit route answered, in its own words. An answer that cannot be read is never taken as saved. */
export function rwAnswer(v: unknown): RwAnswer {
  if (!isObj(v) || !attStr(v.state)) return RW_NO_ANSWER;
  return {
    state: v.state, text: strOr(v.text) ?? `The server answered "${v.state}" and nothing else.`, group: strOr(v.group),
    done: DONE.has(v.state), reread: true,
  };
}
/** Sent, but no readable answer came back: it may have been saved. */
export const RW_NO_ANSWER: RwAnswer = {
  state: 'no_answer', text: 'No readable answer. It may or may not be saved: check below.', group: null, done: false, reread: true,
};
/** The request itself was turned away before anything was read. */
export const RW_TURNED_AWAY: RwAnswer = {
  state: 'turned_away', text: 'The server did not accept this. Nothing was saved.', group: null, done: false, reread: false,
};

/** The first `max` characters; the text as it is when no limit was served. */
export function rwCut(text: string, max: number | null): string {
  return max === null ? text : Array.from(text).slice(0, max).join('');
}

export type RwLink = { symbol: string; group: string; reason: string };
/** A filled-in link, cut to the served limits; null without a ticker. It fills the form and sends nothing. */
export function rwLink(params: URLSearchParams, limits: RwLimits): RwLink | null {
  const symbol = (params.get(RW_ADD_PARAM) ?? '').trim();
  if (!symbol) return null;
  return {
    symbol: rwCut(symbol, limits.label_max),
    group: rwCut((params.get(RW_GROUP_PARAM) ?? '').trim(), limits.label_max),
    reason: rwCut((params.get(RW_REASON_PARAM) ?? '').trim(), limits.reason_max),
  };
}
