/* The intraday line of SPY / QQQ in the page header: the pure core (2026-12-29). hooks/useIndexIntraday.ts feeds it.
 *
 * Ajay 2026-12-29: "Keep daily 9/21/50 and single Market in correction badge; show live timestamped quote and developing RTH
 * VWAP on the stream; completed 1-minute early reclaim/rejection information separate from completed 5-minute trend
 * verdict/context. Fix staleness ... no false claims on gaps. The live developing read is not an A+ signal."
 *
 * THREE separate reads, never one sentence:
 *   five = the last completed 5-minute bar. Five legs: its close against VWAP at that bar, the order of its 5-minute EMAs, and
 *          each EMA against the bar before. Bullish = all five up. Bearish = all five down. One missing = Unavailable. Else
 *          Mixed. No live trade is an input.
 *   vwap = the session VWAP as it develops. "now" and a side need an unbroken run of trades up to this minute; a repair in
 *          progress is `≈` with no side.
 *   one  = the last completed 1-minute close across VWAP.
 * Compared at the printed cents by lib/indexEmaRead, like the daily row. A side never stands without its time, its date or
 * "now". A description: no rule, alert or order reads this. */
import { et, type RowState } from './indexHeader';
import { andList, readEmaFrame, sideOf, type EmaFrame, type Side } from './indexEmaRead';

/* ── the wire: supply_demand/index_intraday.py, the same shape for the GET and the `index.intraday` event ────────── */
/** One completed 5-minute bar. `bar_ms` is the bar's CLOSE time, here and in `One`. */
export type IntradayBar = {
  ok: boolean; reason: string | null; bar_ms: number | null; vwap: number | null; closes: number[];
  curves: { tone: string; values: (number | null)[]; last: number | null }[]; bars: number; ema_reason: string | null;
  /** The close of a newer bar that is over and not confirmed. */
  due_ms: number | null;
};
const VWAP_STATES = ['waiting', 'live', 'approx', 'filling', 'final', 'off'] as const;
export type SessionVwap = {
  state: (typeof VWAP_STATES)[number]; value: number | null; as_of_ms: number | null; minutes: number; unconfirmed: number;
  since_ms: number | null; next_read_ms: number | null; read_failed: boolean; silent_since_ms: number | null;
};
export type Cross = { dir: 'up' | 'down'; bar_ms: number; close: number; vwap: number };
export type One = { bar_ms: number; cross: Cross | null };
/** `boot` and `server_ms` are the frame's own: two symbols can come from two frames. */
export type IntradayRow = {
  boot: number; server_ms: number; seq: number; vwap: SessionVwap; m1: One | null; m5: IntradayBar;
  check: { minutes: number; max_vwap_diff: number | null };
};
export type IntradaySession = { date: string; open_ms: number; close_ms: number; next_open_ms: number | null };
export type IntradayRead = {
  server_ms: number; bar_sec: number; settle_sec: number; stale_print_sec: number;
  session: IntradaySession | null; reason: string | null; rows: Record<string, IntradayRow>;
};
/** `failed` = the last ask failed; `offsetMs` = server clock minus this device's clock; `checking` = an ask is running. */
export type IntradaySnapshot = { read: IntradayRead | null; failed: boolean; offsetMs: number; checking: boolean };

export type Verdict = 'bullish' | 'bearish' | 'mixed' | 'unavailable';
export type VerdictRead = { verdict: Verdict; up: string[]; down: string[]; neither: string[] };
export type FiveState = 'loading' | 'closed' | 'stale' | Verdict;
/** `aria` = the part's sentence for the link's label, '' = none; `line` = its ⓘ sentence, null = not drawn. */
export type Five = { state: FiveState; word: string; tag: string; aria: string; line: string | null; why: string | null; num: string | null };
/** `kind` null = nothing on the line. The word "now" before a `live` text is the component's: the phone drops it. */
export type VwapPart = { kind: 'live' | 'held' | 'approx' | 'filling' | 'final' | null; text: string; aria: string; line: string | null; check: string | null };
export type OnePart = { dir: Cross['dir'] | null; text: string; aria: string; line: string | null };
export type Reads = { five: Five; vwap: VwapPart; one: OnePart };

const DASH = '–';
const MIN_MS = 60_000;
const NOT_READ = 'the 5-minute bars could not be read';
const NO_CALENDAR = 'no session calendar for this date';
const FIRST_BAR = 'the first 5-minute bar is not complete yet';
const NO_MORE = 'not confirmed, no more reads today';
const WORD: Record<FiveState, string> = {
  loading: DASH, unavailable: 'Unavailable', closed: 'Closed', stale: 'Stale', bullish: 'Bullish', bearish: 'Bearish', mixed: 'Mixed',
};

const finite = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const above0 = (v: unknown): v is number => finite(v) && v > 0;
const orNull = (v: unknown): number | null => (above0(v) ? v : null);
const str = (v: unknown): string | null => (typeof v === 'string' && v ? v : null);
const isObj = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v);
const cents = (v: number): number => Number(v.toFixed(2));
const mmdd = (iso: string): string => iso.slice(5, 10);
const hhmm = (ms: number): string => et(ms).hhmm;
/** "9:30": a clock time in a sentence, without the leading zero. */
const clock = (ms: number): string => hhmm(ms).replace(/^0/, '');

function parseBar(r: Record<string, unknown>): IntradayBar {
  const closes = Array.isArray(r.closes) ? r.closes : [];
  const rest = { bars: finite(r.bars) ? r.bars : 0, ema_reason: str(r.ema_reason), due_ms: orNull(r.due_ms) };
  if (r.ok !== true || !above0(r.bar_ms) || !above0(r.vwap) || !closes.length || !closes.every(above0)) {
    return { ...rest, ok: false, reason: (r.ok === true ? null : str(r.reason)) ?? NOT_READ, bar_ms: null, vwap: null, closes: [], curves: [] };
  }
  const curves = (Array.isArray(r.curves) ? r.curves : []).filter(isObj).map((c) => ({
    tone: String(c.tone ?? ''),
    values: (Array.isArray(c.values) ? c.values : []).map((v) => (finite(v) ? v : null)),
    last: finite(c.last) ? c.last : null,
  }));
  return { ...rest, ok: true, reason: null, bar_ms: r.bar_ms, vwap: r.vwap, closes, curves };
}

function parseOne(raw: unknown): One | null {
  if (!isObj(raw) || !above0(raw.bar_ms)) return null;
  const x = raw.cross;
  if (x === null || x === undefined) return { bar_ms: raw.bar_ms, cross: null };
  // An unreadable cross is not "no cross".
  if (!isObj(x) || (x.dir !== 'up' && x.dir !== 'down') || !above0(x.bar_ms) || !above0(x.close) || !above0(x.vwap)) return null;
  return { bar_ms: raw.bar_ms, cross: { dir: x.dir, bar_ms: x.bar_ms, close: x.close, vwap: x.vwap } };
}

/** null = not a row: without `seq` it has no place among the others. */
function parseRow(raw: unknown, boot: number, server_ms: number): IntradayRow | null {
  if (!isObj(raw) || !finite(raw.seq) || !isObj(raw.vwap) || !isObj(raw.m5)) return null;
  const v = raw.vwap;
  const state = VWAP_STATES.find((s) => s === v.state);
  if (!state) return null;
  const check = isObj(raw.check) ? raw.check : {};
  return {
    boot, server_ms, seq: raw.seq, m1: parseOne(raw.m1), m5: parseBar(raw.m5),
    vwap: {
      state, value: orNull(v.value), as_of_ms: orNull(v.as_of_ms), minutes: finite(v.minutes) ? v.minutes : 0,
      unconfirmed: finite(v.unconfirmed) ? v.unconfirmed : 0, since_ms: orNull(v.since_ms), next_read_ms: orNull(v.next_read_ms),
      read_failed: v.read_failed === true, silent_since_ms: orNull(v.silent_since_ms),
    },
    check: { minutes: finite(check.minutes) ? check.minutes : 0, max_vwap_diff: finite(check.max_vwap_diff) ? check.max_vwap_diff : null },
  };
}

/** The served payload, or null when it is not one. A bad row is left out alone; a bad session is no session. */
export function parseIntraday(raw: unknown): IntradayRead | null {
  if (!isObj(raw) || raw.frame !== '5m' || !finite(raw.server_ms) || !finite(raw.boot) || !isObj(raw.rows)) return null;
  const { server_ms, boot, bar_sec, settle_sec, stale_print_sec } = raw;
  if (!above0(bar_sec) || !finite(settle_sec) || !finite(stale_print_sec)) return null;
  const s = isObj(raw.session) ? raw.session : {};
  const date = str(s.date);
  const session = date && finite(s.open_ms) && finite(s.close_ms)
    ? { date, open_ms: s.open_ms, close_ms: s.close_ms, next_open_ms: orNull(s.next_open_ms) } : null;
  return {
    server_ms, bar_sec, settle_sec, stale_print_sec, session, reason: str(raw.reason),
    rows: Object.fromEntries(Object.entries(raw.rows).flatMap(([k, v]) => { const r = parseRow(v, boot, server_ms); return r ? [[k, r]] : []; })),
  };
}

/** The held read after one more answer or event; the SAME object when nothing in it is newer. Per symbol: the same process
 *  (`boot`) → only a higher `seq`; another process → only a later `server_ms`. An older session never comes back; a newer one
 *  starts with only the rows it brought. */
export function applyFrame(held: IntradayRead | null, frame: IntradayRead): IntradayRead {
  if (!held) return frame;
  const was = held.session?.date ?? null;
  const is = frame.session?.date ?? null;
  if (was !== is) {
    if (was !== null && is !== null) return is > was ? frame : held;
    // No session where one was held: only when the server says why.
    return frame.server_ms > held.server_ms && (is !== null || frame.reason !== null) ? frame : held;
  }
  const newer = Object.entries(frame.rows).filter(([k, r]) => {
    const h = held.rows[k];
    return !h || (h.boot === r.boot ? r.seq > h.seq : r.server_ms > h.server_ms);
  });
  if (!newer.length) return held;
  return { ...frame, server_ms: Math.max(held.server_ms, frame.server_ms), rows: { ...held.rows, ...Object.fromEntries(newer) } };
}

/* ── the verdict ─────────────────────────────────────────────────────────────────────────────────────────────────── */
/** The five legs of one bar: `side` = its close against VWAP at that bar, `frame` = its 5-minute EMAs. */
export function verdictOf(side: Side, frame: EmaFrame): VerdictRead {
  const slope = (d: string) => frame.rows.filter((r) => r.vsPrev === d).map((r) => r.period);
  const group = (closeIs: Side, orderIs: boolean, dir: string, word: string): string[] => [
    ...(side === closeIs ? [`close ${closeIs} VWAP`] : []),
    ...(orderIs ? [`order ${frame.order}`] : []),
    ...(slope(dir).length ? [`EMA ${andList(slope(dir))} ${word}`] : []),
  ];
  const rises = frame.order === '9 > 21 > 50';
  const falls = frame.order === '50 > 21 > 9';
  const legs = {
    up: group('above', rises, 'up', 'rising'),
    down: group('below', falls, 'down', 'falling'),
    neither: group('at', frame.order !== null && !rises && !falls, 'flat', 'flat'),
  };
  const missing = side === 'unknown' || frame.order === null || slope('unknown').length > 0;
  const all = (closeIs: Side, orderIs: boolean, dir: string) => side === closeIs && orderIs && slope(dir).length === frame.rows.length;
  const verdict = missing ? 'unavailable' : all('above', rises, 'up') ? 'bullish' : all('below', falls, 'down') ? 'bearish' : 'mixed';
  return { verdict, ...legs };
}

type Bar = { ms: number; time: string; vwap: number; side: Side; frame: EmaFrame; read: VerdictRead };

function barOf(m5: IntradayBar | undefined, date: string): Bar | null {
  if (!m5?.ok || m5.bar_ms === null || m5.vwap === null) return null;
  const frame = readEmaFrame({ asOf: date, closes: m5.closes, curves: m5.curves, have: m5.bars });
  const side = sideOf(frame.close, cents(m5.vwap));
  return { ms: m5.bar_ms, time: hhmm(m5.bar_ms), vwap: m5.vwap, side, frame, read: verdictOf(side, frame) };
}

/* ── one symbol ──────────────────────────────────────────────────────────────────────────────────────────────────── */
type Ctx = { symbol: string; read: IntradayRead; session: IntradaySession; row: IntradayRow | undefined; bar: Bar | null; now: number; checking: boolean };
type Said = { tag?: string; when?: string; line: string | null; detail?: Bar | null };

/** `tag` and `when` say the same moment, on line 3 and in the label; `detail` puts its bar's numbers in the ⓘ. */
function five(state: FiveState, { tag = '', when = '', line, detail = null }: Said): Five {
  const groups = detail && detail.read.verdict !== 'unavailable'
    ? ([['Up', detail.read.up], ['Down', detail.read.down], ['Neither', detail.read.neither]] as const).filter(([, l]) => l.length) : [];
  return {
    state, word: WORD[state], tag, aria: state === 'loading' ? '' : `5-minute read ${state}${when}.`,
    line, why: groups.length ? groups.map(([n, l]) => `${n}: ${l.join(', ')}.`).join(' ') : null,
    num: detail && `At ${detail.time}: close ${detail.frame.close?.toFixed(2) ?? DASH} · VWAP ${detail.vwap.toFixed(2)} · 5-minute EMA ${
      detail.frame.rows.map((r) => `${r.period} ${r.value?.toFixed(2) ?? DASH}`).join(', ')}`,
  };
}
const unavailable = (reason: string, over: Partial<Said> = {}) => five('unavailable', { line: `5-minute read unavailable: ${reason}`, ...over });
const LOADING = five('loading', { line: null });
const NO_VWAP: VwapPart = { kind: null, text: '', aria: '', line: null, check: null };
const NO_ONE: OnePart = { dir: null, text: '', aria: '', line: null };
/** What the header prints when the reads cannot be built. */
export const EMPTY_READS: Reads = { five: unavailable(NOT_READ), vwap: NO_VWAP, one: NO_ONE };

/** The 5-minute part. First match wins. */
function fiveOf({ read, session, row, bar, now, checking }: Ctx): Five {
  const limit = read.stale_print_sec * 1000;
  // While an ask is running, old is not yet proof of Stale: the page may only have slept.
  const stale = (said: Said) => (checking ? LOADING : five('stale', said));
  const day = mmdd(session.date);
  const last = bar && `${WORD[bar.read.verdict]} · bar closed ${bar.time} ET, ${day}`;

  if (now < session.open_ms) {
    const opens = clock(session.open_ms);
    return five('closed', { tag: `opens ${opens}`, when: `, opens ${opens} ET`, line: 'Closed. No 5-minute read held: no bars are read while the market is closed.' });
  }
  if (now >= session.close_ms) {
    if (session.next_open_ms === null) return unavailable(NO_CALENDAR);
    // Past the next open the held read is an earlier session's. Only a known session proves Closed.
    if (now >= session.next_open_ms) {
      return now < session.next_open_ms + limit ? LOADING : stale({ tag: day, when: `, from ${day}`, line: `Stale: the last 5-minute read is from ${day}.` });
    }
    const line = last ? `Closed. Last 5-minute read: ${last}` : 'Closed. No 5-minute read held.';
    if (bar?.ms !== session.close_ms) return five('closed', { line, detail: bar });
    const today = et(now).date === session.date;
    return five('closed', { tag: today ? bar.time : day, when: today ? ` at ${bar.time} ET` : ` ${day}`, line, detail: bar });
  }

  if (row && row.m5.due_ms !== null && now - row.server_ms < limit) {
    const next = row.vwap.next_read_ms;
    const known = bar && bar.read.verdict !== 'unavailable' ? ` Last confirmed: ${WORD[bar.read.verdict]} at ${bar.time} ET.` : '';
    return unavailable(`${next === null ? NO_MORE : 'bars being repaired'}. The ${hhmm(row.m5.due_ms)} bar is not confirmed.${
      next === null ? '' : ` Next read ${hhmm(next)} ET.`}${known}`, { ...(next === null ? {} : { tag: 'repairing', when: ', being repaired' }), detail: bar });
  }
  if (!bar) {
    const due = session.open_ms + (read.bar_sec + read.settle_sec) * 1000;
    if (now < due) {
      // Not on the line: beside a live VWAP it makes a third header row and leaves a phone's (scripts/header-layout-probe.mjs).
      const first = `first bar ${clock(session.open_ms + read.bar_sec * 1000)} ET`;
      return unavailable(`${FIRST_BAR} (${first})`, { when: `, ${first}` });
    }
    // A reason given before that bar was due says nothing about now.
    return unavailable((row && row.server_ms >= due && row.m5.reason) || NOT_READ);
  }
  const at = { tag: bar.time, when: ` at ${bar.time} ET`, detail: bar };
  if (now - (bar.ms + (read.bar_sec + read.settle_sec) * 1000) > limit) {
    return stale({ ...at, line: `Stale: no completed 5-minute bar since ${bar.time} ET. Last read: ${WORD[bar.read.verdict]}` });
  }
  const { verdict } = bar.read;
  if (verdict === 'unavailable') return unavailable(row?.m5.ema_reason ?? 'a 5-minute EMA is missing', { detail: bar });
  return five(verdict, { ...at, line: `5-minute read: ${last}` });
}

const checkOf = ({ minutes, max_vwap_diff: gap }: IntradayRow['check']): string => (minutes > 0 && gap !== null
  ? `Checked against the provider's minute bars: ${minutes} minutes, largest VWAP gap ${gap.toFixed(2)}.`
  : "Not yet checked against the provider's minute bars.");

/** The session VWAP. `quote` and `price` are line 1's own state and printed price. */
function vwapOf({ symbol, read, session, row, bar, now }: Ctx, quote: RowState, price: string | null): VwapPart {
  if (!row) return NO_VWAP;
  const v = row.vwap;
  const next = v.next_read_ms;
  const over = now >= session.close_ms;
  if (now < session.open_ms) return { ...NO_VWAP, line: v.state === 'waiting' ? `VWAP starts at the ${clock(session.open_ms)} ET open.` : null };
  if (over && (session.next_open_ms === null || now >= session.next_open_ms)) return NO_VWAP;
  const check = checkOf(row.check);
  if (v.state === 'final') {
    if (!bar || bar.ms !== session.close_ms) return NO_VWAP;
    const text = `${bar.side} VWAP ${bar.vwap.toFixed(2)}`;
    return { kind: 'final', text, aria: `Close ${text}.`, line: null, check };
  }
  // From another day only the closing value stands, beside its date.
  if (et(now).date !== session.date) return NO_VWAP;
  if (v.state === 'filling') {
    if (over) return NO_VWAP;
    if (next === null) return { ...NO_VWAP, line: `VWAP is not shown: the earlier minutes of this session are ${NO_MORE}.` };
    return { kind: 'filling', text: 'VWAP filling in', aria: 'VWAP filling in.', line: 'VWAP is not shown: the earlier minutes of this session are still being read.', check: null };
  }
  if (v.value === null) return NO_VWAP;
  const value = v.value.toFixed(2);
  const asOf = v.as_of_ms === null ? null : hhmm(v.as_of_ms);
  if (v.state === 'approx') {
    // An old frame's plan is no news of the next read.
    const known = now - row.server_ms < read.stale_print_sec * 1000;
    return {
      kind: 'approx', text: `≈ VWAP ${value}`, check,
      aria: `VWAP about ${value}, ${v.unconfirmed} minute${v.unconfirmed === 1 ? '' : 's'} unconfirmed.`,
      line: [
        `≈ VWAP ${value}${asOf ? `, with trades to ${asOf} ET` : ''}.`,
        `${v.unconfirmed} of ${v.minutes} minutes unconfirmed${v.since_ms === null ? '' : ` since ${hhmm(v.since_ms)}`}: the trade stream was interrupted.`,
        !known ? '' : next === null ? 'No more reads today.' : `Next read ${hhmm(next)} ET.`,
        v.read_failed ? 'The last read failed.' : '',
        v.silent_since_ms === null ? '' : `No ${symbol} trade since the stream restarted at ${hhmm(v.silent_since_ms)} ET.`,
      ].filter(Boolean).join(' '),
    };
  }
  if (v.state !== 'live' || v.as_of_ms === null) return NO_VWAP;
  const px = price === null ? NaN : Number(price);
  if (!over && quote === 'live' && above0(px) && Math.floor(now / MIN_MS) - Math.floor(v.as_of_ms / MIN_MS) <= 1) {
    const side = sideOf(cents(px), cents(v.value));
    return {
      kind: 'live', text: `${side} VWAP ${value}`, aria: `Price now ${side} VWAP ${value}.`, check,
      line: `VWAP now ${value} at ${asOf} ET, still developing. The price ${px.toFixed(2)} is ${side} it.`,
    };
  }
  return { kind: 'held', text: `VWAP ${value} at ${asOf}`, aria: `VWAP ${value} at ${asOf} ET.`, line: `VWAP ${value} at ${asOf} ET. No newer trade.`, check };
}

/** The last completed 1-minute close across VWAP. On the line only beside a live VWAP. */
function oneOf({ row }: Ctx, kind: VwapPart['kind']): OnePart {
  if (!row?.m1 || kind === null || kind === 'filling') return NO_ONE;
  const { cross, bar_ms } = row.m1;
  const through = kind === 'approx' || kind === 'held' ? ` Confirmed through ${hhmm(row.vwap.since_ms ?? bar_ms)} ET only.` : '';
  if (!cross) return kind === 'final' ? NO_ONE : { ...NO_ONE, line: `1-minute: no close across VWAP yet today.${through}` };
  const up = cross.dir === 'up';
  const arrow = up ? '↑' : '↓';
  const word = up ? 'reclaimed' : 'lost';
  const time = hhmm(cross.bar_ms);
  const line = `1-minute ${arrow}: ${word} VWAP, the ${time} ET close ${cross.close.toFixed(2)} is ${up ? 'back above' : 'below'} ${cross.vwap.toFixed(2)}. `
    + `One completed minute, not part of the 5-minute read.${through}`;
  return kind === 'live' ? { dir: cross.dir, text: `1m ${arrow} ${time}`, aria: `1-minute close ${word} VWAP at ${time} ET.`, line } : { ...NO_ONE, line };
}

/** Everything the header prints of one symbol's intraday reads. `nowMs` is the server-corrected clock; a trade seen later than
 *  it moves it on, so a server clock that runs late cannot make an old value look new. */
export function buildReads(symbol: string, snap: IntradaySnapshot, line1State: RowState, line1Price: string | null, nowMs: number): Reads {
  const { read, failed, checking } = snap;
  const only = (f: Five): Reads => ({ five: f, vwap: NO_VWAP, one: NO_ONE });
  if (!read) return failed ? EMPTY_READS : only(LOADING);
  const { session } = read;
  if (!session) return only(unavailable(read.reason ?? NO_CALENDAR));
  const row = read.rows[symbol];
  if (!row && checking) return only(LOADING);
  const now = Math.max(nowMs, ...Object.values(read.rows).map((r) => r.vwap.as_of_ms ?? 0));
  const c: Ctx = { symbol, read, session, row, bar: barOf(row?.m5, session.date), now, checking };
  const vwap = vwapOf(c, line1State, line1Price);
  const f = fiveOf(c);
  // A due bar means a hole, so the server sends `approx` with it. Beside anything longer the tag would not fit: ⓘ and label only.
  const wide = f.state === 'unavailable' && f.tag !== '' && (vwap.kind === 'live' || vwap.kind === 'held');
  return { five: wide ? { ...f, tag: '' } : f, vwap, one: oneOf(c, vwap.kind) };
}

/** What the reads are, once for both symbols; null when no session is held. */
export function aboutFive(read: IntradayRead | null): string | null {
  if (!read?.session) return null;
  return '5-minute read: completed regular-hours bars only. Bullish = close above VWAP, EMA 9 > 21 > 50, and all three rising from the '
    + 'bar before. Bearish = all the opposite. Anything else is Mixed. '
    + 'Its EMAs are 5-minute ones, over the last session and today with extended hours, not the daily EMAs above. '
    + `VWAP: volume times average trade price since the ${clock(read.session.open_ms)} open, over volume. `
    + 'Negotiated blocks count, so it can move when the price does not. The charts and the Watch use (high + low + close) / 3, so theirs can differ. '
    + 'A late trade can still correct a bar. A description, not a trade call.';
}
