/* The 5-minute read of SPY / QQQ in the page header: the pure core (2026-12-29). hooks/useIndexIntraday.ts feeds it.
 *
 * Ajay 2026-12-29: "add a small clear Bullish / Bearish / Mixed intraday verdict and current regular-session VWAP to EACH
 * index ... based on actual timestamped completed 5-minute price versus RTH VWAP and same-frame 9/21/50 alignment/slope,
 * with explicit mixed when evidence conflicts and unavailable/stale when not fresh".
 *
 * Five legs, all of ONE completed regular-hours bar: its close against VWAP at that bar, the order of its 5-minute EMAs,
 * and each EMA against the bar before. Bullish = all five up. Bearish = all five down. One missing = Unavailable. Else
 * Mixed. Compared at the printed cents by lib/indexEmaRead, like the daily row. The live trade is never an input, and a
 * side is never printed without its bar's time or date. A description: no rule, alert or order reads this. */
import { et } from './indexHeader';
import { andList, readEmaFrame, sideOf, type EmaFrame, type Side } from './indexEmaRead';

/* ── the wire: supply_demand/index_intraday.py ───────────────────────────────────────────────────────────────────── */
export type IntradayRow = {
  ok: boolean; reason: string | null;
  /** The bar's CLOSE time. */
  bar_ms: number | null; vwap: number | null; closes: number[];
  curves: { tone: string; values: (number | null)[]; last: number | null }[]; bars: number; ema_reason: string | null;
};
export type IntradaySession = { date: string; open_ms: number; close_ms: number; next_open_ms: number | null };
export type IntradayRead = {
  server_ms: number; bar_sec: number; settle_sec: number; stale_print_sec: number; retry_sec: number;
  session: IntradaySession | null; reason: string | null; next_ms: number | null; rows: Record<string, IntradayRow>;
};

export type Verdict = 'bullish' | 'bearish' | 'mixed' | 'unavailable';
export type VerdictRead = { verdict: Verdict; up: string[]; down: string[]; neither: string[] };
export type FiveState = 'loading' | 'closed' | 'stale' | Verdict;
export type Five = {
  state: FiveState;
  /** Line 3 of the header: `5m` + word + tag + vwap ('' = not drawn). */
  word: string; tag: string; vwap: string;
  /** The sentence for the link's label; '' while loading. */
  aria: string;
  /** The ⓘ lines; null = not drawn. */
  line: string | null; why: string | null; num: string | null;
  /** The bar a live trade may be set beside in the ⓘ: an open session's fresh bar only. */
  beside: { time: string; vwap: number } | null;
};

const DASH = '–';
const NOT_READ = 'the 5-minute bars could not be read';
const NO_CALENDAR = 'no session calendar for this date';
const FIRST_BAR = 'the first 5-minute bar is not complete yet';
const WORD: Record<FiveState, string> = {
  loading: DASH, unavailable: 'Unavailable', closed: 'Closed', stale: 'Stale', bullish: 'Bullish', bearish: 'Bearish', mixed: 'Mixed',
};

const finite = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const above0 = (v: unknown): v is number => finite(v) && v > 0;
const str = (v: unknown): string | null => (typeof v === 'string' && v ? v : null);
const isObj = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v);
const cents = (v: number): number => Number(v.toFixed(2));
const mmdd = (iso: string): string => iso.slice(5, 10);
/** "9:30": a clock time in a sentence, without the leading zero. */
const clock = (ms: number): string => et(ms).hhmm.replace(/^0/, '');

function parseRow(raw: unknown): IntradayRow {
  const r = isObj(raw) ? raw : {};
  const closes = Array.isArray(r.closes) ? r.closes : [];
  const bars = finite(r.bars) ? r.bars : 0;
  if (r.ok !== true || !above0(r.bar_ms) || !above0(r.vwap) || !closes.length || !closes.every(above0)) {
    const reason = (r.ok === true ? null : str(r.reason)) ?? NOT_READ;
    return { ok: false, reason, bar_ms: null, vwap: null, closes: [], curves: [], bars, ema_reason: str(r.ema_reason) };
  }
  const curves = (Array.isArray(r.curves) ? r.curves : []).filter(isObj).map((c) => ({
    tone: String(c.tone ?? ''),
    values: (Array.isArray(c.values) ? c.values : []).map((v) => (finite(v) ? v : null)),
    last: finite(c.last) ? c.last : null,
  }));
  return { ok: true, reason: null, bar_ms: r.bar_ms, vwap: r.vwap, closes, curves, bars, ema_reason: str(r.ema_reason) };
}

/** The served payload, or null when it is not one. A bad row is that row's `ok: false`; a bad session is no session. */
export function parseIntraday(raw: unknown): IntradayRead | null {
  if (!isObj(raw) || raw.frame !== '5m' || !finite(raw.server_ms) || !isObj(raw.rows)) return null;
  const { bar_sec, settle_sec, stale_print_sec, retry_sec } = raw;
  if (!above0(bar_sec) || !finite(settle_sec) || !finite(stale_print_sec) || !above0(retry_sec)) return null;
  const s = isObj(raw.session) ? raw.session : {};
  const date = str(s.date);
  const session = date && finite(s.open_ms) && finite(s.close_ms)
    ? { date, open_ms: s.open_ms, close_ms: s.close_ms, next_open_ms: above0(s.next_open_ms) ? s.next_open_ms : null } : null;
  return {
    server_ms: raw.server_ms, bar_sec, settle_sec, stale_print_sec, retry_sec,
    session, reason: str(raw.reason), next_ms: above0(raw.next_ms) ? raw.next_ms : null,
    rows: Object.fromEntries(Object.entries(raw.rows).map(([k, v]) => [k, parseRow(v)])),
  };
}

/** How long to wait before the next ask. `nowMs` is the server-corrected clock, `failedInARow` counts the asks that failed
 *  since the last good one. A `next_ms` that has passed never makes a tight loop: it waits the TTL. */
export function delayMs(read: IntradayRead | null, nowMs: number, failedInARow: number, ttl: number): number {
  if (!read || failedInARow > 1) return ttl;
  if (failedInARow === 1) return Math.min(read.retry_sec * 1000, ttl);
  const wait = read.next_ms === null ? 0 : read.next_ms - nowMs;
  return wait > 0 && wait < ttl ? wait : ttl;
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

function barOf(row: IntradayRow | undefined, date: string): Bar | null {
  if (!row?.ok || row.bar_ms === null || row.vwap === null) return null;
  const frame = readEmaFrame({ asOf: date, closes: row.closes, curves: row.curves, have: row.bars });
  const side = sideOf(frame.close, cents(row.vwap));
  return { ms: row.bar_ms, time: et(row.bar_ms).hhmm, vwap: row.vwap, side, frame, read: verdictOf(side, frame) };
}

/* ── one symbol ──────────────────────────────────────────────────────────────────────────────────────────────────── */
type Said = { tag?: string; when?: string; bar?: Bar | null; line: string | null; detail?: Bar | null; beside?: Bar | null };

/** `tag` and `when` say the same moment, on line 3 and in the label. `bar` puts its side on line 3, `detail` its numbers in the ⓘ. */
function five(state: FiveState, { tag = '', when = '', bar = null, line, detail = null, beside = null }: Said): Five {
  const side = bar ? `${bar.side} VWAP ${bar.vwap.toFixed(2)}` : '';
  const groups = detail && detail.read.verdict !== 'unavailable'
    ? ([['Up', detail.read.up], ['Down', detail.read.down], ['Neither', detail.read.neither]] as const).filter(([, l]) => l.length) : [];
  return {
    state, word: WORD[state], tag, vwap: side,
    aria: state === 'loading' ? '' : `5-minute read ${state}${when}${side ? `, close ${side}` : ''}.`,
    line, why: groups.length ? groups.map(([n, l]) => `${n}: ${l.join(', ')}.`).join(' ') : null,
    num: detail && `At ${detail.time}: close ${detail.frame.close?.toFixed(2) ?? DASH} · VWAP ${detail.vwap.toFixed(2)} · 5-minute EMA ${
      detail.frame.rows.map((r) => `${r.period} ${r.value?.toFixed(2) ?? DASH}`).join(', ')}`,
    beside: beside && { time: beside.time, vwap: beside.vwap },
  };
}

/** Everything the header prints of one symbol's 5-minute read. `nowMs` is the server-corrected clock. First match wins. */
export function buildFive(symbol: string, read: IntradayRead | null, failed: boolean, nowMs: number): Five {
  const unavailable = (reason: string, over: Partial<Said> = {}) => five('unavailable', { line: `5-minute read unavailable: ${reason}`, ...over });
  if (!read) return failed ? unavailable(NOT_READ) : five('loading', { line: null });
  const { session } = read;
  if (!session) return unavailable(read.reason ?? NO_CALENDAR);

  const row = read.rows[symbol];
  const bar = barOf(row, session.date);
  const day = mmdd(session.date);
  const last = bar && `${WORD[bar.read.verdict]} · bar closed ${bar.time} ET, ${day}`;
  const closed = last ? `Closed. Last 5-minute read: ${last}` : 'Closed. No 5-minute read held: no bars are read while the market is closed.';

  if (nowMs < session.open_ms) {
    return five('closed', { tag: `opens ${clock(session.open_ms)}`, when: `, opens ${clock(session.open_ms)} ET`, line: closed, detail: bar });
  }
  if (nowMs >= session.close_ms) {
    if (session.next_open_ms === null) return unavailable(NO_CALENDAR);
    // Past the next open the held read is an earlier session's. That is Stale: only a known session proves Closed.
    if (nowMs >= session.next_open_ms) return five('stale', { tag: day, when: `, from ${day}`, line: `Stale: the last 5-minute read is from ${day}.` });
    if (bar?.ms !== session.close_ms) return five('closed', { line: closed, detail: bar });
    const today = et(nowMs).date === session.date;
    return five('closed', { tag: today ? `at ${bar.time}` : day, when: today ? ` at ${bar.time} ET` : ` ${day}`, bar, line: closed, detail: bar });
  }

  if (!bar) {
    const due = session.open_ms + (read.bar_sec + read.settle_sec) * 1000;
    if (nowMs < due) {
      const first = clock(session.open_ms + read.bar_sec * 1000);
      return unavailable(FIRST_BAR, { tag: `first bar ${first}`, when: `, first bar ${first} ET` });
    }
    // A reason given before that bar was due says nothing about now.
    return unavailable((read.server_ms >= due && row?.reason) || NOT_READ);
  }
  const at = { tag: `at ${bar.time}`, when: ` at ${bar.time} ET`, bar, detail: bar };
  if (nowMs - (bar.ms + (read.bar_sec + read.settle_sec) * 1000) > read.stale_print_sec * 1000) {
    return five('stale', { ...at, line: `Stale: no completed 5-minute bar since ${bar.time} ET. Last read: ${WORD[bar.read.verdict]}` });
  }
  const { verdict } = bar.read;
  // No "at" beside the longest word: with it the 1024 px header breaks into three rows (scripts/header-layout-probe.mjs).
  if (verdict === 'unavailable') return unavailable(row.ema_reason ?? 'a 5-minute EMA is missing', { ...at, tag: bar.time, beside: bar });
  return five(verdict, { ...at, line: `5-minute read: ${last}`, beside: bar });
}

/** The live side, for the ⓘ only: a regular trade of this session beside the bar's VWAP. Never part of the read. */
export function developingLine(f: Five, price: number | null | undefined): string | null {
  if (!f.beside || !finite(price)) return null;
  return `Developing: the last regular trade ${price.toFixed(2)} is ${sideOf(cents(price), cents(f.beside.vwap))} the ${f.beside.time} VWAP ${
    f.beside.vwap.toFixed(2)}. Not part of the read.`;
}

/** What the read is, once for both symbols; null when no session is held. */
export function aboutFive(read: IntradayRead | null): string | null {
  if (!read?.session) return null;
  return '5-minute read: completed regular-hours bars only. Bullish = close above VWAP, EMA 9 > 21 > 50, and all three rising from the '
    + 'bar before. Bearish = all the opposite. Anything else is Mixed. '
    + `VWAP counts from the ${clock(read.session.open_ms)} open, without pre-market or after-hours volume. `
    + 'Its EMAs are 5-minute ones, over the last session and today with extended hours, not the daily EMAs above. '
    + `Updated about ${read.settle_sec} seconds after each bar closes. Massive. A description, not a trade call.`;
}
