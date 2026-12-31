/* 🥇 Luk tier boxes: the current price beside the dated daily close (Ajay via Dot 2026-12-30). Pure: no clock, no network.
 * hooks/useLukTierNow.ts feeds it; the served block is `chart_maps.luk.tier_now.block`.
 *
 * "Now" is said of ONE thing: a stream print of the connection that is open at this moment, inside its age limit. A stream
 * frame carries the server's MERGE time, so an old price comes back under a new time; a frame dates a price only when the
 * price CHANGED between two frames of the same connection, and the age counts from the earlier one. Everything stored is
 * named by what it is, with its own time. Missing is said to be missing, with the reason; never a zero.
 * Every limit is the server's; none is typed here. Display only: nothing here moves a tier, a plan or Luk's own state. */
import { payloadToQuote } from '../hooks/useLiveQuote';
import { et, type LinkState } from './indexHeader';
import { ltbDay, ltbPx, type LtbRow } from './lukTierBoxes';

export type NowSrc = 'stream' | 'cache' | 'luk_5m';
/** `at_ms` = when the price was seen; `since_ms` = the oldest the trade can be; `conn` = the stream connection (stream only). */
export type NowPrint = { price: number; at_ms: number; since_ms: number; src: NowSrc; conn: number | null };
export type NowPlan = { setup: string; trigger: number; stop: number | null; at_ms: number | null; stopped: boolean };
export type NowName = {
  stored: { price: number; at_ms: number } | null; stored_why: string | null; read_ms: number | null;
  cached: { price: number; at_ms: number } | null; vwap: { value: number; at_ms: number } | null; vwap_why: string | null;
  plan: NowPlan | null; split_today: boolean | null;
  /** The `server_ms` of the answer that carried this name. */
  asof_ms: number;
  /** False once a newer answer of the session no longer has the name. */
  listed: boolean;
};
export type NowBlock = {
  state: 'ok' | 'unavailable'; fault_text: string | null; server_ms: number; session: string | null; open_ms: number | null;
  first_bar_ms: number | null; close_ms: number | null; next_session_ms: number | null; stream_sec: number;
  stored_sec: number; reask_sec: number; near_pct: number | null; names: Record<string, NowName>;
};
export type NowState = 'fresh' | 'dated' | 'unchanged' | 'stale' | 'ended' | 'not_yet' | 'no_print' | 'not_read' | 'unavailable';
export type NowSide = { key: 'ema50' | 'ema150' | 'vwap' | 'trigger' | 'stop'; side: 'above' | 'below' | 'at'; near: boolean; text: string };
export type NowView = {
  state: NowState; price_text: string; ext_text: string | null; vwap_text: string; sides_head: string | null;
  sides: NowSide[]; plan_text: string | null; note: string | null;
};
/** `seen.ts` is in ms. */
export type Held = { seen: { price: number; ts: number; conn: number }; print: NowPrint | null };
export type NowLink = { state: LinkState; conn: number };

/* ── the wire ────────────────────────────────────────────────────────────────────────────────────────────────────── */
const LIVE_SOURCE = 'massive_ws';                               // supply_demand/index_header.LIVE_SOURCE
const obj = (x: unknown): Record<string, unknown> | null => (x && typeof x === 'object' && !Array.isArray(x) ? (x as Record<string, unknown>) : null);
const str = (x: unknown): string | null => (typeof x === 'string' && x.trim() ? x : null);
const above0 = (x: unknown): number | null => (typeof x === 'number' && Number.isFinite(x) && x > 0 ? x : null);

function priceAt(x: unknown): { price: number; at_ms: number } | null {
  const o = obj(x);
  const price = above0(o?.price);
  const at_ms = above0(o?.at_ms);
  return price !== null && at_ms !== null ? { price, at_ms } : null;
}

function vwapAt(x: unknown): NowName['vwap'] {
  const o = obj(x);
  const value = above0(o?.value);
  const at_ms = above0(o?.at_ms);
  return value !== null && at_ms !== null ? { value, at_ms } : null;
}

function planOf(x: unknown): NowPlan | null {
  const o = obj(x);
  const setup = str(o?.setup);
  const trigger = above0(o?.trigger);
  if (!o || setup === null || trigger === null) return null;
  return { setup, trigger, stop: above0(o.stop), at_ms: above0(o.at_ms), stopped: o.stopped === true };
}

/** The served block, or null when it is not one. A missing or non-positive limit is null too: no default is typed here. */
export function parseNow(x: unknown): NowBlock | null {
  const o = obj(x);
  if (!o || (o.state !== 'ok' && o.state !== 'unavailable')) return null;
  const server_ms = above0(o.server_ms);
  const stream_sec = above0(o.stream_sec);
  const stored_sec = above0(o.stored_sec);
  const reask_sec = above0(o.reask_sec);
  if (server_ms === null || stream_sec === null || stored_sec === null || reask_sec === null) return null;
  const when = {
    session: str(o.session), open_ms: above0(o.open_ms), first_bar_ms: above0(o.first_bar_ms), close_ms: above0(o.close_ms),
  };
  if (o.state === 'ok' && Object.values(when).some((v) => v === null)) return null;
  const names: Record<string, NowName> = {};
  for (const [sym, raw] of Object.entries(obj(o.names) ?? {})) {
    const n = obj(raw);
    if (!n) continue;
    names[sym] = {
      stored: priceAt(n.stored), stored_why: str(n.stored_why), read_ms: above0(n.read_ms), cached: priceAt(n.cached),
      vwap: vwapAt(n.vwap), vwap_why: str(n.vwap_why), plan: planOf(n.plan),
      split_today: typeof n.split_today === 'boolean' ? n.split_today : null, asof_ms: server_ms, listed: true,
    };
  }
  return {
    state: o.state, fault_text: str(o.fault_text), server_ms, ...when, next_session_ms: above0(o.next_session_ms),
    stream_sec, stored_sec, reask_sec, near_pct: above0(o.near_pct), names,
  };
}

const later = <T extends { at_ms: number }>(a: T | null, b: T | null): T | null => (!a ? b : !b ? a : b.at_ms >= a.at_ms ? b : a);

/** One block out of two answers. The newer answer (by the server's own clock, whichever landed last) decides the plan, the
 *  reasons and who is listed; a price or a VWAP only ever moves to a later time. */
export function mergeNow(held: NowBlock | null, next: NowBlock): NowBlock {
  if (!held) return next;
  if (next.state !== 'ok') return held.state === 'ok' || held.server_ms > next.server_ms ? held : next;
  if (held.state !== 'ok') return next;
  const a = held.session as string;
  const b = next.session as string;
  if (b > a) return next;
  if (b < a) return held;
  const [old, top] = next.server_ms >= held.server_ms ? [held, next] : [next, held];
  const names: Record<string, NowName> = {};
  for (const [sym, o] of Object.entries(old.names)) names[sym] = { ...o, listed: false };
  for (const [sym, n] of Object.entries(top.names)) {
    const o = old.names[sym];
    names[sym] = o ? { ...n, stored: later(o.stored, n.stored), cached: later(o.cached, n.cached), vwap: later(o.vwap, n.vwap) } : n;
  }
  return { ...top, names };
}

/* ── stream frames ───────────────────────────────────────────────────────────────────────────────────────────────── */
/** What is held of one name after one frame; the SAME object when the frame moves nothing. The first frame of a connection
 *  is a baseline: it may be an old price under a new time, so it dates nothing. */
export function takeFrame(held: Held | undefined, payload: unknown, conn: number): Held | undefined {
  const q = payloadToQuote(payload);
  const p = obj(payload);
  const sec = above0(p?.ts);
  if (!q?.ok || typeof q.last_price !== 'number' || p?.source !== LIVE_SOURCE || sec === null) return held;
  const price = q.last_price;
  const ts = Math.round(sec * 1000);
  const seen = { price, ts, conn };
  if (!held || held.seen.conn !== conn) return { seen, print: held?.print ?? null };
  if (ts < held.seen.ts) return held;
  if (price !== held.seen.price) return { seen, print: { price, at_ms: ts, since_ms: held.seen.ts, src: 'stream', conn } };
  return ts === held.seen.ts ? held : { seen, print: held.print };
}

/* ── placing a print ─────────────────────────────────────────────────────────────────────────────────────────────── */
type Window = 'pre' | 'regular' | 'after';

/** Null = dropped: another ET date, or a pair of frames that straddles the open or the close. */
function windowOf(p: NowPrint, b: NowBlock): Window | null {
  if (b.session === null || b.open_ms === null || b.close_ms === null) return null;
  if (et(p.since_ms).date !== b.session || et(p.at_ms).date !== b.session) return null;
  if (p.at_ms < b.open_ms) return 'pre';
  if (p.since_ms >= b.open_ms && p.at_ms <= b.close_ms) return 'regular';
  return p.since_ms > b.close_ms ? 'after' : null;
}

/** Stream, cache, luk_5m: on a tie the first stays. */
function printsOf(n: NowName | undefined, held: Held | undefined): NowPrint[] {
  const out: NowPrint[] = held?.print ? [held.print] : [];
  if (n?.cached) out.push({ ...n.cached, since_ms: n.cached.at_ms, src: 'cache', conn: null });
  if (n?.stored) out.push({ ...n.stored, since_ms: n.stored.at_ms, src: 'luk_5m', conn: null });
  return out;
}

const latest = (ps: NowPrint[]): NowPrint | null => ps.reduce<NowPrint | null>((best, p) => (best && best.at_ms >= p.at_ms ? best : p), null);

/* ── words ───────────────────────────────────────────────────────────────────────────────────────────────────────── */
const SRC_WORD: Record<NowSrc, string> = { stream: 'last live price', cache: 'last cached trade', luk_5m: '5-minute close' };
const EXT_SRC_WORD: Record<NowSrc, string> = { stream: 'live stream', cache: 'last cached trade', luk_5m: '5-minute close' };
const NOT_LISTED = 'not on the newest saved Luk list';
const READ_FAILED = 'the stored read failed';
const NO_CALENDAR = 'no session calendar for this date';
const cap = (s: string): string => s.charAt(0).toUpperCase() + s.slice(1);

/** '10:05 ET', or '12-30 10:05 ET' when it is not today. */
function clock(ms: number, nowMs: number): string {
  const t = et(ms);
  return t.date === et(nowMs).date ? `${t.hhmm} ET` : `${ltbDay(t.date)} ${t.hhmm} ET`;
}

/** Why nothing can be said of this name's stored read, whatever its own reason is; null = its own reason counts. */
function gateOf(n: NowName | undefined, b: NowBlock, nowMs: number): { state: NowState; why: string } | null {
  if (b.state !== 'ok') return { state: 'unavailable', why: b.session === null || b.open_ms === null ? NO_CALENDAR : b.fault_text ?? READ_FAILED };
  if (!n || !n.listed) return { state: 'unavailable', why: NOT_LISTED };
  const first = b.first_bar_ms as number;
  if (nowMs < first) return { state: 'not_yet', why: '' };
  if (askedLongAgo(n, b, nowMs) || n.asof_ms < first) return { state: 'unavailable', why: `this page last asked at ${clock(n.asof_ms, nowMs)}` };
  return null;
}

const askedLongAgo = (n: NowName, b: NowBlock, nowMs: number): boolean =>
  Math.min(nowMs, b.close_ms as number) - n.asof_ms > b.stored_sec * 1000;

/** Why there is no newer stored 5-minute close: the first that holds. */
function lateReason(n: NowName | undefined, b: NowBlock, nowMs: number): string {
  if (!n || !n.listed) return NOT_LISTED;
  if (askedLongAgo(n, b, nowMs)) return `this page last asked at ${clock(n.asof_ms, nowMs)}`;
  if (n.read_ms === null) return READ_FAILED;
  const since = Math.min(n.asof_ms, b.close_ms as number) - n.read_ms > b.stored_sec * 1000;
  return `${since ? 'not read since' : 'no newer 5-minute close as of'} ${clock(n.read_ms, nowMs)}`;
}

const noRead = (b: NowBlock): string => `no read by Luk's pass for the ${ltbDay(b.session)} session`;

/* ── the price line ──────────────────────────────────────────────────────────────────────────────────────────────── */
type Line = { state: NowState; text: string; shownMs: number | null };

function regularLine(p: NowPrint, n: NowName | undefined, held: Held | undefined, b: NowBlock, link: NowLink, nowMs: number): Line {
  const close = b.close_ms as number;
  const px = ltbPx(p.price);
  const at = (ms: number) => `${SRC_WORD[p.src]} at ${clock(ms, nowMs)}: ${px}`;
  const said = (state: NowState, text: string, shownMs = p.since_ms): Line => ({ state, text, shownMs });
  const reason = () => (p.src === 'luk_5m' ? ` · ${lateReason(n, b, nowMs)}` : '');
  if (nowMs > close) {
    return p.at_ms >= close - b.stored_sec * 1000
      ? said('ended', `Session over · ${at(p.since_ms)}`)
      : said('stale', `Session over · ${at(p.since_ms)}${reason()}`);
  }
  const live = p.src === 'stream';
  if (live && link.state !== 'open') return said('stale', `Stale, live stream disconnected · ${at(p.since_ms)}`);
  if (live && p.conn !== link.conn) return said('stale', `Stale, from before the stream reconnected · ${at(p.since_ms)}`);
  const age = nowMs - p.since_ms;
  if (age <= (p.src === 'luk_5m' ? b.stored_sec : b.stream_sec) * 1000) {
    return live ? said('fresh', `Now ${px} at ${clock(p.since_ms, nowMs)} · live stream`) : said('dated', cap(at(p.since_ms)));
  }
  /* the stream is still repeating this price: its own print, or the cached trade it has not moved from */
  const repeated = live || (p.src === 'cache' && link.state === 'open' && held?.seen.price === p.price);
  if (repeated && held && held.seen.conn === link.conn && nowMs - held.seen.ts <= b.stream_sec * 1000) {
    return said('unchanged', `No price change seen since ${clock(p.at_ms, nowMs)}: ${px} · live stream`, p.at_ms);
  }
  return said('stale', `Stale, ${Math.floor(age / 60_000)} min old · ${at(p.since_ms)}${reason()}`);
}

function noPriceLine(n: NowName | undefined, b: NowBlock, nowMs: number): Line {
  const said = (state: NowState, text: string): Line => ({ state, text, shownMs: null });
  const none = (why: string) => said('unavailable', `Current price unavailable: ${why}`);
  const gate = gateOf(n, b, nowMs);
  if (gate) return gate.state === 'not_yet' ? said('not_yet', 'No regular-session 5-minute close yet') : none(gate.why);
  const { stored_why, read_ms } = n as NowName;
  if (stored_why === 'no_bar' && read_ms !== null) {
    const late = Math.min(nowMs, b.close_ms as number) - read_ms > b.stored_sec * 1000;
    return said('no_print', `No regular-session print up to ${clock(read_ms, nowMs)}${late ? ` · ${lateReason(n, b, nowMs)}` : ''}`);
  }
  if (stored_why === 'read_early' && read_ms !== null) return said('not_read', `Not read since ${clock(read_ms, nowMs)}`);
  return none(stored_why === 'not_read' ? noRead(b) : READ_FAILED);
}

function vwapText(n: NowName | undefined, b: NowBlock, nowMs: number): string {
  if (n?.vwap) return `RTH VWAP ${ltbPx(n.vwap.value)} to ${clock(n.vwap.at_ms, nowMs)}, from 5-minute bars`;
  const none = (why: string) => `RTH VWAP unavailable: ${why}`;
  const gate = gateOf(n, b, nowMs);
  if (gate) return gate.state === 'not_yet' ? 'No RTH VWAP yet' : none(gate.why);
  const { vwap_why, read_ms } = n as NowName;
  if (vwap_why === 'read_early' && read_ms !== null) return none(`not read since ${clock(read_ms, nowMs)}`);
  if (vwap_why === 'no_bar' && read_ms !== null) return none(`no regular-session print up to ${clock(read_ms, nowMs)}`);
  if (vwap_why === 'not_read') return none(noRead(b));
  if (vwap_why === 'no_open_bar') return none("the session's first 5-minute bar is not on file");
  if (vwap_why === 'no_volume') return none('the stored bars hold no volume');
  return none(READ_FAILED);
}

/* ── above, below, at ────────────────────────────────────────────────────────────────────────────────────────────── */
/** At printed cents, so the word and the digits agree. The word "near" needs a served percent; there is none today. */
function sideOf(key: NowSide['key'], what: string, price: number, level: number | null, nearPct: number | null): NowSide | null {
  if (level === null) return null;
  const p = Number(price.toFixed(2));
  const l = Number(level.toFixed(2));
  if (!(l > 0)) return null;
  const pct = ((p - l) / l) * 100;
  const near = nearPct !== null && Math.abs(pct) <= nearPct;
  if (p === l) return { key, side: 'at', near, text: `at the ${what}` };
  const side = p > l ? 'above' : 'below';
  return { key, side, near, text: `${near ? 'near, ' : ''}${side} the ${what} ${p > l ? '+' : '−'}${Math.abs(pct).toFixed(1)}%` };
}

function sidesOf(row: LtbRow, n: NowName | undefined, price: number, regular: boolean, b: NowBlock, nowMs: number): NowSide[] {
  const daily = row.tier !== null && n?.split_today !== true;
  const day = ltbDay(row.as_of);
  const vwap = regular ? n?.vwap ?? null : null;
  const out = [
    daily ? sideOf('ema50', `50 EMA (${day})`, price, row.ema50, b.near_pct) : null,
    daily ? sideOf('ema150', `150 EMA (${day})`, price, row.ema150, b.near_pct) : null,
    vwap ? sideOf('vwap', `RTH VWAP of ${clock(vwap.at_ms, nowMs)}`, price, vwap.value, b.near_pct) : null,
    n?.plan ? sideOf('trigger', 'trigger', price, n.plan.trigger, b.near_pct) : null,
    n?.plan ? sideOf('stop', 'stop', price, n.plan.stop, b.near_pct) : null,
  ];
  return out.filter((s): s is NowSide => s !== null);
}

function planText(plan: NowPlan): string {
  const t = plan.at_ms === null ? null : et(plan.at_ms);
  const when = t ? `, ${ltbDay(t.date)} ${t.hhmm} ET` : '';
  const stop = plan.stop === null ? 'stop unavailable' : `stop ${ltbPx(plan.stop)}`;
  return `Luk's stored pullback levels${when}: trigger ${ltbPx(plan.trigger)} · ${stop}${plan.stopped ? " · stopped out, by Luk's own read" : ''}`;
}

/** Everything one row prints. `nowMs` is the server-corrected clock. */
export function viewOf(row: LtbRow, n: NowName | undefined, held: Held | undefined, b: NowBlock, link: NowLink, nowMs: number): NowView {
  const placed = printsOf(n, held).map((p) => ({ p, w: windowOf(p, b) }));
  const of = (w: Window) => latest(placed.filter((x) => x.w === w).map((x) => x.p));
  const regular = of('regular');
  const after = of('after');
  const ext = after ?? (regular ? null : of('pre'));
  const line = regular ? regularLine(regular, n, held, b, link, nowMs) : noPriceLine(n, b, nowMs);

  let ext_text: string | null = null;
  if (ext) {
    const t = et(ext.since_ms);
    ext_text = `${after ? 'After hours' : 'Pre-market'} ${ltbDay(t.date)}: ${ltbPx(ext.price)} at ${t.hhmm} ET · ${EXT_SRC_WORD[ext.src]}`;
  }
  const from = regular ?? ext;
  const sides = from ? sidesOf(row, n, from.price, regular !== null, b, nowMs) : [];
  let sides_head: string | null = null;
  if (from && sides.length && line.state !== 'fresh') {
    sides_head = `At ${clock(line.shownMs ?? from.since_ms, nowMs)}${regular ? '' : after ? ', after hours' : ', pre-market'}:`;
  }
  return {
    state: line.state, price_text: line.text, ext_text, vwap_text: vwapText(n, b, nowMs), sides_head, sides,
    plan_text: n?.plan ? planText(n.plan) : null,
    note: n?.split_today === true ? 'Split today: the daily averages are not compared' : null,
  };
}

const COUNT_WORD: ReadonlyArray<readonly [NowState, string]> = [
  ['fresh', 'live now'], ['dated', 'dated'], ['unchanged', 'no price change'], ['stale', 'stale'], ['ended', 'session over'],
  ['not_yet', 'not yet'], ['no_print', 'no print'], ['not_read', 'not read'], ['unavailable', 'unavailable'],
];

/** "Current prices: 2 live now · 36 dated"; zero parts are left out, '' when there is nothing to count. */
export function countsLine(views: Iterable<NowView>): string {
  const n = new Map<NowState, number>();
  for (const v of views) n.set(v.state, (n.get(v.state) ?? 0) + 1);
  const parts = COUNT_WORD.filter(([s]) => n.has(s)).map(([s, word]) => `${n.get(s)} ${word}`);
  return parts.length ? `Current prices: ${parts.join(' · ')}` : '';
}
