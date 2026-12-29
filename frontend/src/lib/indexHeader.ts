/* SPY / QQQ in the page header: the pure core (2026-12-28, header spec rev 2 §3.5). hooks/useIndexHeader.ts feeds it.
 *
 * Ajay 2026-12-28 (relayed by Dot): "show live QQQ and SPY quote and daily 9/21/50 EMA values visibly in the global header".
 *
 * Two sets, never mixed. COMPLETED = the served averages of the last stored close. DEVELOPING = one `emaStep` from those
 * same served numbers to the newest eligible print; never from an earlier developing value, so a repeat changes nothing.
 * Only a served row with a newer date moves the anchor: no clock here does. A print is placed by its OWN trade time in the
 * served sessions (early closes and holidays are the server's). Display only: no rule, alert or order reads this. */
import { payloadToQuote } from '../hooks/useLiveQuote';
import { emaLastNumber, emaStep } from './ema';
import { EMA_TRIO } from './emaTrio';
import { readEmaFrame, type EmaFrame } from './indexEmaRead';

export const HEADER_SYMBOLS = ['SPY', 'QQQ'] as const;

/* ── the wire: supply_demand/index_header.py ─────────────────────────────────────────────────────────────────────── */
export type SessionRow = {
  date: string; prev: string; overnight_open_ms: number; overnight_close_ms: number;
  open_ms: number; close_ms: number; ext_close_ms: number;
};
export type SeedRow = {
  ok: boolean; reason: string | null; as_of: string | null; close: number | null;
  prev_as_of: string | null; prev_close: number | null; bars: number; dates: string[]; closes: number[];
  curves: { tone: string; values: (number | null)[]; last: number | null }[];
};
export type Seed = {
  server_ms: number; stale_print_sec: number; prev_close_tol_pct: number; calendar_reason: string | null;
  sessions: SessionRow[]; rows: Record<string, SeedRow>;
};

export type PrintClass = 'regular' | 'extended' | 'other' | 'unknown';
export type Tick = {
  symbol: string; price: number; source: string;
  /** The trade's own time, ms. Never the frame's `ts`: that is the server's merge time. */
  tradeTs: number | null; cls: PrintClass | null; prevClose: number | null;
};
/** `last` = the newest print to show; `reg` = the newest one that may move the averages. */
export type Quotes = { last: Tick | null; reg: Tick | null };
export type LinkState = 'connecting' | 'open' | 'reconnecting' | 'offline';
export type PhaseKind = 'overnight' | 'pre' | 'regular' | 'after' | 'none';
export type Phase = { kind: PhaseKind; session: SessionRow | null };
export type RowState =
  | 'no_read' | 'no_quote' | 'offline' | 'reconnecting' | 'live' | 'pre' | 'after' | 'overnight' | 'stale' | 'closed';
export type EmaCell = { period: 9 | 21 | 50; text: string };                                  // '512.34' or '–'
export type HeaderRow = {
  symbol: string; state: RowState; price: string | null; change: { text: string; base: string } | null;
  time: string;                       // 'HH:MM' today (ET), else 'MM-DD'
  basis: string;                      // 'now' | 'at HH:MM' | 'MM-DD'; '' when there is no stored read
  ema: EmaCell[];
  completed: { asOf: string; frame: EmaFrame } | null; developing: { frame: EmaFrame } | null;
  quoteLine: string; note: string | null; ariaLabel: string;
};

/* ── small helpers ───────────────────────────────────────────────────────────────────────────────────────────────── */
const DASH = '–';
const NO_READ = 'Index read unavailable';
const finite = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const above0 = (v: unknown): number | null => (finite(v) && v > 0 ? v : null);
const str = (v: unknown): string | null => (typeof v === 'string' && v ? v : null);
const isObj = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v);
const mmdd = (iso: string): string => iso.slice(5, 10);

const ET = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/New_York', hourCycle: 'h23',
  year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
});
export function et(ms: number): { date: string; hhmm: string } {
  const p: Record<string, string> = {};
  for (const x of ET.formatToParts(ms)) p[x.type] = x.value;
  return { date: `${p.year}-${p.month}-${p.day}`, hhmm: `${p.hour}:${p.minute}` };
}

/* ── the seed ────────────────────────────────────────────────────────────────────────────────────────────────────── */
const SESSION_MS = ['overnight_open_ms', 'overnight_close_ms', 'open_ms', 'close_ms', 'ext_close_ms'] as const;

function parseRow(raw: unknown): SeedRow {
  const r = isObj(raw) ? raw : {};
  const closes = Array.isArray(r.closes) ? r.closes : [];
  const dates = Array.isArray(r.dates) ? r.dates : [];
  const curves = (Array.isArray(r.curves) ? r.curves : []).filter(isObj).map((c) => ({
    tone: String(c.tone ?? ''),
    values: (Array.isArray(c.values) ? c.values : []).map((v) => (finite(v) ? v : null)),
    last: finite(c.last) ? c.last : null,
  }));
  const row = {
    as_of: str(r.as_of), close: above0(r.close), prev_as_of: str(r.prev_as_of), prev_close: above0(r.prev_close),
    bars: finite(r.bars) ? r.bars : 0,
  };
  const whole = row.as_of !== null && row.close !== null && closes.length > 0 && closes.every(finite)
    && dates.length === closes.length && dates.every((d) => typeof d === 'string');
  if (r.ok !== true || !whole) {
    return { ...row, ok: false, reason: str(r.reason) ?? 'malformed', dates: [], closes: [], curves: [] };
  }
  return { ...row, ok: true, reason: null, dates: dates as string[], closes: closes as number[], curves };
}

/** The served payload, or null when it is not one. A bad row is that row's `ok: false`, not the whole seed's. */
export function parseSeed(raw: unknown): Seed | null {
  if (!isObj(raw) || !finite(raw.server_ms) || !finite(raw.stale_print_sec) || !finite(raw.prev_close_tol_pct)) return null;
  if (!Array.isArray(raw.sessions) || !isObj(raw.rows)) return null;
  const sessions = raw.sessions.filter((s): s is SessionRow =>
    isObj(s) && str(s.date) !== null && str(s.prev) !== null && SESSION_MS.every((k) => finite(s[k])));
  const rows: Record<string, SeedRow> = {};
  for (const s of HEADER_SYMBOLS) rows[s] = parseRow(raw.rows[s]);
  return {
    server_ms: raw.server_ms, stale_print_sec: raw.stale_print_sec, prev_close_tol_pct: raw.prev_close_tol_pct,
    calendar_reason: str(raw.calendar_reason), sessions, rows,
  };
}

/** The clocks and limits are always the newest served. A symbol's row moves only to the same or a newer date; a read that
 *  failed never replaces a good one (its own date still ends the developing values when it falls behind). */
export function mergeSeed(held: Seed | null, next: Seed): Seed {
  if (!held) return next;
  const rows = { ...next.rows };
  for (const [sym, h] of Object.entries(held.rows)) {
    const n = rows[sym];
    if (h.ok && (!n?.ok || (n.as_of as string) < (h.as_of as string))) rows[sym] = h;
  }
  return { ...next, rows };
}

/* ── ticks ───────────────────────────────────────────────────────────────────────────────────────────────────────── */
const CLASSES: ReadonlyArray<unknown> = ['regular', 'extended', 'other', 'unknown'];

/** One stream frame; null when it carries no price. A frame without a trade time parses, and `acceptTick` ignores it. */
export function parseTick(payload: unknown): Tick | null {
  const q = payloadToQuote(payload);
  if (!q || !finite(q.last_price)) return null;
  const p = payload as Record<string, unknown>;
  const print = isObj(p.print) ? p.print : {};
  return {
    symbol: q.symbol, price: q.last_price, source: str(p.source) ?? '',
    tradeTs: above0(p.trade_ts),
    cls: CLASSES.includes(print.class) ? (print.class as PrintClass) : null,
    prevClose: above0(print.prev_close),
  };
}

/** Which part of which served session a moment is in. Every window is [start, end). */
export function phaseAt(ms: number, sessions: SessionRow[]): Phase {
  for (const session of sessions) {
    if (ms >= session.overnight_open_ms && ms < session.overnight_close_ms) return { kind: 'overnight', session };
    if (ms >= session.overnight_close_ms && ms < session.open_ms) return { kind: 'pre', session };
    if (ms >= session.open_ms && ms < session.close_ms) return { kind: 'regular', session };
    if (ms >= session.close_ms && ms < session.ext_close_ms) return { kind: 'after', session };
  }
  return { kind: 'none', session: null };
}

export function linkState(ready: number | null, everOpen: boolean): LinkState {
  if (ready === 1) return 'open';
  if (ready === 2) return 'offline';
  return everOpen ? 'reconnecting' : 'connecting';
}

const sameTick = (a: Tick | null, b: Tick): boolean => a !== null && a.symbol === b.symbol && a.price === b.price
  && a.source === b.source && a.tradeTs === b.tradeTs && a.cls === b.cls && a.prevClose === b.prevClose;

/** The quotes after one tick; the SAME object when the tick changes nothing. */
export function acceptTick(q: Quotes, t: Tick, sessions: SessionRow[]): Quotes {
  if (t.tradeTs === null || t.cls === null || t.cls === 'other') return q;
  if (q.last?.tradeTs != null && t.tradeTs < q.last.tradeTs) return q;
  const inRegular = phaseAt(t.tradeTs, sessions).kind === 'regular';
  if (t.cls === 'extended' && inRegular) return q;                                  // a late report, not a trade of that minute
  const reg = t.cls === 'regular' && inRegular ? t : q.reg;
  if (sameTick(q.last, t) && (reg === q.reg || sameTick(q.reg, t))) return q;
  return { last: t, reg };
}

/* ── one row ─────────────────────────────────────────────────────────────────────────────────────────────────────── */
const SOURCE_WORD: Record<string, string> = { massive_ws: 'Massive' };
const PRINT_WORD: Partial<Record<RowState, string>> = {
  live: 'Live quote', pre: 'Pre-market quote', after: 'After-hours quote', overnight: 'Overnight quote',
};
/** [both rows agree, one row of two]. */
const STRIP_WORD: Record<RowState, [string, string]> = {
  no_read: ['Unavailable', 'unavailable'], no_quote: ['No live quote yet', 'no quote yet'],
  offline: ['Offline, reload', 'offline'], reconnecting: ['Reconnecting', 'reconnecting'],
  live: ['Live quote', 'live'], pre: ['Pre-market', 'pre-market'], after: ['After hours', 'after hours'],
  overnight: ['Overnight', 'overnight'], stale: ['Stale', 'stale'], closed: ['Closed', 'closed'],
};

function stateOf(last: Tick | null, seed: Seed, link: LinkState, nowMs: number, hasClose: boolean): RowState {
  if (!last) return hasClose ? 'no_quote' : 'no_read';
  if (link === 'offline' || link === 'reconnecting') return link;
  if (phaseAt(nowMs, seed.sessions).kind === 'none') return 'closed';
  if (nowMs - (last.tradeTs as number) > seed.stale_print_sec * 1000) return 'stale';
  const kind = phaseAt(last.tradeTs as number, seed.sessions).kind;
  return kind === 'regular' ? 'live' : kind === 'none' ? 'closed' : kind;
}

function quoteLineOf(state: RowState, last: Tick | null, seed: Seed): string {
  if (state === 'no_read') return NO_READ;
  if (!last) return 'No live quote yet';
  const t = et(last.tradeTs as number);
  const source = SOURCE_WORD[last.source] ?? last.source;
  const said = `${last.price.toFixed(2)} · ${mmdd(t.date)} ${t.hhmm} ET${source ? ` · ${source}` : ''}`;
  const word = PRINT_WORD[state];
  if (word) return `${word} ${said}${state === 'live' ? '' : " · not in today's EMAs"}`;
  const why = state === 'offline' ? 'Disconnected. Reload the page.'
    : state === 'reconnecting' ? 'Reconnecting.'
      : state === 'stale' ? `No new trade for over ${Number((seed.stale_print_sec / 60).toFixed(1))} min.`
        : 'Market closed.';
  return `${why} Last quote ${said}`;
}

/** Price against the stored close before the session the print belongs to; null when that close is not in the seed. */
function changeOf(last: Tick | null, row: SeedRow, sessions: SessionRow[]): HeaderRow['change'] {
  const session = last && phaseAt(last.tradeTs as number, sessions).session;
  if (!last || !session) return null;
  const base = row.as_of === session.prev ? row.close : row.prev_as_of === session.prev ? row.prev_close : null;
  if (base === null) return null;
  const pct = Number((((last.price - base) / base) * 100).toFixed(2));
  return { text: `${pct > 0 ? '+' : pct < 0 ? '−' : ''}${Math.abs(pct).toFixed(2)}%`, base: mmdd(session.prev) };
}

type Developing = { frame: EmaFrame; at: number };

/** Today so far, or the reason there is none (null = nothing to say). */
function developingOf(row: SeedRow, seed: Seed, q: Quotes, nowMs: number): { dev: Developing | null; note: string | null } {
  const none = (note: string | null) => ({ dev: null, note });
  const { kind, session } = phaseAt(nowMs, seed.sessions);
  const asOf = row.as_of as string;
  if (kind === 'none' && seed.calendar_reason) return none("Today's EMAs unavailable: no session calendar for this date");
  if (kind !== 'regular' || !session) {
    const owed = seed.sessions.filter((s) => s.close_ms <= nowMs && s.date > asOf).map((s) => s.date).sort().pop();
    if (owed) return none(`Waiting for the stored ${mmdd(owed)} close`);
    return none(kind === 'overnight' || kind === 'pre' ? "Today's EMAs start at the 9:30 ET open" : null);
  }
  if (asOf !== session.prev) return none(`Today's EMAs unavailable: stored history stops at ${mmdd(asOf)}`);

  const inSession = (t: Tick | null): t is Tick & { tradeTs: number } =>
    t?.tradeTs != null && t.tradeTs >= session.open_ms && t.tradeTs < session.close_ms;
  if (!inSession(q.reg)) {
    return none(inSession(q.last) && q.last.cls === 'unknown'
      ? "Today's EMAs unavailable: trade conditions unknown"
      : "Today's EMAs wait for the first regular trade");
  }
  // The day frame may have landed on a newer print that is not eligible itself; the server serves it for the print's own day only.
  const prior = (inSession(q.last) ? q.last.prevClose : null) ?? q.reg.prevClose;
  if (prior === null) return none("Today's EMAs wait for the prior-close check");
  const close = row.close as number;
  if (Math.abs(prior / close - 1) * 100 > seed.prev_close_tol_pct) {
    return none(`Today's EMAs unavailable: the quote's prior close ${prior.toFixed(2)} does not match the stored ${mmdd(asOf)} close ${close.toFixed(2)}`);
  }

  const { price, tradeTs } = q.reg;
  const curves = EMA_TRIO.flatMap(({ tone, period }) => {
    const c = row.curves.find((k) => k.tone === tone);
    const anchor = emaLastNumber(c);
    if (!c || anchor === null) return [];
    const now = emaStep(anchor, price, period);
    return [{ tone: tone as string, values: [...c.values, now], last: now }];
  });
  const frame = readEmaFrame({ asOf: session.date, closes: [...row.closes, price], curves, have: row.bars });
  return { dev: { frame, at: tradeTs }, note: null };
}

function shortNote(row: SeedRow): string | null {
  const short = EMA_TRIO.filter((s) => row.bars < s.period);
  return short.length ? short.map((s) => `EMA ${s.period} needs ${s.period} daily bars (${row.bars} here)`).join(' · ') : null;
}

function ariaOf(r: Omit<HeaderRow, 'ariaLabel'>, last: Tick | null, nowMs: number): string {
  const day = r.completed ? mmdd(r.completed.asOf) : '';
  let quote = 'index read unavailable';
  if (last) {
    const t = et(last.tradeTs as number);
    const when = t.date === et(nowMs).date ? `at ${t.hhmm} ET` : `on ${mmdd(t.date)}`;
    const word = PRINT_WORD[r.state];
    quote = `${word ? word.toLowerCase() : 'last quote'} ${r.price} ${when}${word ? '' : `, ${STRIP_WORD[r.state][1]}`}`;
  } else if (r.price !== null) quote = `close ${r.price} on ${day}, no live quote yet`;
  const known = r.ema.filter((e) => e.text !== DASH);
  const of = r.basis === 'now' ? 'today so far' : r.developing ? `today ${r.basis} ET` : `completed ${day}`;
  const emas = known.length ? ` ${known.map((e) => `EMA ${e.period} ${e.text}`).join(', ')}, ${of}.` : '';
  return `${r.symbol} ${quote}.${emas} Open ${r.symbol}.`;
}

/** Everything the header prints for one symbol. `nowMs` is the server-corrected clock. */
export function buildRow(symbol: string, seed: Seed, q: Quotes, link: LinkState, nowMs: number): HeaderRow {
  const row = seed.rows[symbol] ?? parseRow(null);
  const { last } = q;
  const state = stateOf(last, seed, link, nowMs, row.ok);
  const completed = row.ok
    ? { asOf: row.as_of as string, frame: readEmaFrame({ asOf: row.as_of, closes: row.closes, curves: row.curves, have: row.bars }) }
    : null;
  const { dev, note } = row.ok ? developingOf(row, seed, q, nowMs) : { dev: null, note: last ? NO_READ : null };

  let time = '';
  if (last) {
    const t = et(last.tradeTs as number);
    time = t.date === et(nowMs).date ? t.hhmm : mmdd(t.date);
  } else if (completed) time = mmdd(completed.asOf);

  let basis = completed ? mmdd(completed.asOf) : '';
  if (dev) basis = link === 'open' && nowMs - dev.at <= seed.stale_print_sec * 1000 ? 'now' : `at ${et(dev.at).hhmm}`;

  const shown = (dev ?? completed)?.frame.rows;
  const out: Omit<HeaderRow, 'ariaLabel'> = {
    symbol, state, basis, time,
    price: last ? last.price.toFixed(2) : row.ok ? (row.close as number).toFixed(2) : null,
    change: changeOf(last, row, seed.sessions),
    ema: EMA_TRIO.map(({ period }) => ({ period, text: shown?.find((r) => r.period === period)?.value?.toFixed(2) ?? DASH })),
    completed, developing: dev ? { frame: dev.frame } : null,
    quoteLine: quoteLineOf(state, last, seed),
    note: note ?? (row.ok ? shortNote(row) : null),
  };
  return { ...out, ariaLabel: ariaOf(out, last, nowMs) };
}

/** The phone strip's one label: one word when every row agrees, else each symbol with its own. */
export function stripState(rows: HeaderRow[]): string {
  if (!rows.length) return '';
  if (rows.every((r) => r.state === rows[0].state)) return STRIP_WORD[rows[0].state][0];
  return rows.map((r) => `${r.symbol} ${STRIP_WORD[r.state][1]}`).join(' · ');
}
