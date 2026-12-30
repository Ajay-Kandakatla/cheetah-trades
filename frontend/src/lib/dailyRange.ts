/* ATR9 and ADR9 beside a chart (2026-12-30, spec atr9-adr9 §3.5).
 *
 * Ajay, relayed: "Add ATR(9 sessions) and ADR(9 sessions) to the indicator selector/visible numeric chart legend … no mixing
 * 9 minutes with 9 days". Both numbers are SERVED (backend sepa/daily_range.py, key `daily_range`) from completed daily
 * bars; nothing in this file makes an average, so a minute frame can never produce one. The page only folds today's
 * regular-hours high and low from bars it already has, between the served `rth` times, and divides. Display only,
 * UNMEASURED: nothing ranks, gates or alerts on it. */
import { pxText, tfBarMin } from './chartMaps';
import { ggwLiveFrame, type GgwLiveSym } from './ggwLive';
import type { GgwFrame } from './gajjalaWatch';
import { TVC_SUB_MIN_BOX_PX } from './tvcIndicators';

export type DailyRangeNote = { code: string; text: string };
/** `from`, `to` = HH:MM ET, inside the served regular hours. */
export type DayRange = { hi: number; lo: number; last: number; from: string; to: string };
export type DailyRange = {
  state: 'ok' | 'unavailable'; code: string | null; text: string | null; n: number; session: string; is_today: boolean;
  as_of: string | null; from: string | null; since: string | null; bars: number;
  atr9: number | null; adr9: number | null; adr9_pct: number | null; prev_close: number | null;
  rth: [string, string]; scale_max: number; split_checked: boolean; notes: DailyRangeNote[];
  day: DayRange | null; day_state: 'served' | 'none' | 'unread' | null;
};

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const pos = (v: unknown): v is number => fin(v) && v > 0;
const notNeg = (v: unknown): v is number => fin(v) && v >= 0;
const str = (v: unknown): string | null => (typeof v === 'string' && v.trim() ? v : null);
const DAY_RE = /^\d{4}-\d{2}-\d{2}$/;
const HM_RE = /^([01]\d|2[0-3]):[0-5]\d$/;
const isDay = (v: unknown): v is string => typeof v === 'string' && DAY_RE.test(v);
const isHm = (v: unknown): v is string => typeof v === 'string' && HM_RE.test(v);

function parseDay(v: unknown): DayRange | null {
  if (!isObj(v) || !pos(v.hi) || !pos(v.lo) || !pos(v.last) || v.hi < v.lo || !isHm(v.from) || !isHm(v.to)) return null;
  return { hi: v.hi, lo: v.lo, last: v.last, from: v.from, to: v.to };
}

/** null for anything that is not a whole block: junk never prints. State 'ok' needs three finite numbers, none under 0,
 *  and the last session's date; 'unavailable' needs its served reason. A 0 is a real value: nine sessions that never moved. */
export function parseDailyRange(v: unknown): DailyRange | null {
  if (!isObj(v) || (v.state !== 'ok' && v.state !== 'unavailable')) return null;
  const rth = v.rth;
  if (!isDay(v.session) || !Array.isArray(rth) || rth.length !== 2 || !isHm(rth[0]) || !isHm(rth[1]) || rth[0] >= rth[1]) return null;
  if (!pos(v.n) || !fin(v.scale_max) || v.scale_max <= 1) return null;
  const ok = v.state === 'ok';
  if (ok && !(notNeg(v.atr9) && notNeg(v.adr9) && notNeg(v.adr9_pct) && isDay(v.as_of))) return null;
  const text = str(v.text);
  if (!ok && !text) return null;
  const day = parseDay(v.day);
  const served = v.day_state;
  return {
    state: v.state, code: str(v.code), text, n: v.n, session: v.session, is_today: v.is_today === true,
    as_of: isDay(v.as_of) ? v.as_of : null, from: isDay(v.from) ? v.from : null, since: isDay(v.since) ? v.since : null,
    bars: fin(v.bars) ? v.bars : 0,
    atr9: ok ? (v.atr9 as number) : null, adr9: ok ? (v.adr9 as number) : null, adr9_pct: ok ? (v.adr9_pct as number) : null,
    prev_close: ok && pos(v.prev_close) ? v.prev_close : null,
    rth: [rth[0], rth[1]], scale_max: v.scale_max, split_checked: v.split_checked === true,
    notes: (Array.isArray(v.notes) ? v.notes : [])
      .flatMap((x: unknown) => (isObj(x) && str(x.text) ? [{ code: str(x.code) ?? '', text: x.text as string }] : [])),
    day: served === 'served' ? day : null,
    day_state: served === 'served' ? (day ? 'served' : 'unread') : served === 'none' || served === 'unread' ? served : null,
  };
}

/* ── today's range, folded from bars that are already on the page ─────────────────────────────────────────────────── */

export type RangeBar = { t: string; h: number; l: number; c: number };

const STAMP_RE = /^(\d{4}-\d{2}-\d{2}) (([01]\d|2[0-3]):[0-5]\d)$/;
const two = (n: number) => String(n).padStart(2, '0');
const mins = (hm: string) => Number(hm.slice(0, 2)) * 60 + Number(hm.slice(3));
const hmOf = (m: number) => `${two(Math.floor(m / 60))}:${two(m % 60)}`;

/** Bars of `session` inside `rth`. Only 'YYYY-MM-DD HH:MM' stamps count: a date-only stamp is never folded.
 *  stamp 'end':   counted when rth[0] <  HH:MM <= rth[1]; the bar runs from HH:MM - frameMin to HH:MM.
 *  stamp 'start': counted when rth[0] <= HH:MM <  rth[1]; the bar runs from HH:MM to HH:MM + frameMin. */
export function dayRangeOfBars(
  bars: ReadonlyArray<RangeBar>, d: Pick<DailyRange, 'session' | 'rth'>, o: { frameMin: number; stamp: 'end' | 'start' },
): DayRange | null {
  const open = mins(d.rth[0]);
  const close = mins(d.rth[1]);
  let out: { hi: number; lo: number; last: number; from: number; to: number } | null = null;
  for (const b of bars || []) {
    const m = typeof b?.t === 'string' ? STAMP_RE.exec(b.t) : null;
    if (!m || m[1] !== d.session || !pos(b.h) || !pos(b.l) || !pos(b.c) || b.h < b.l) continue;
    const at = mins(m[2]);
    if (o.stamp === 'end' ? at <= open || at > close : at < open || at >= close) continue;
    const from = Math.max(open, o.stamp === 'end' ? at - o.frameMin : at);
    const to = Math.min(close, o.stamp === 'end' ? at : at + o.frameMin);
    if (!out) { out = { hi: b.h, lo: b.l, last: b.c, from, to }; continue; }
    if (to >= out.to) out.last = b.c;
    out = { hi: Math.max(out.hi, b.h), lo: Math.min(out.lo, b.l), last: out.last, from: Math.min(out.from, from), to: Math.max(out.to, to) };
  }
  return out && { hi: out.hi, lo: out.lo, last: out.last, from: hmOf(out.from), to: hmOf(out.to) };
}

/** Every served frame whose bar size is known (1, 5, 15 minutes), each with its live bars, folded together: one frame may
 *  hold only the end of the day. `from` = the earliest start; `to` and `last` = the newest bar of the FINEST frame that
 *  has one. */
export function dayRangeOfFrames(frames: ReadonlyArray<GgwFrame>, live: GgwLiveSym | undefined, d: DailyRange): DayRange | null {
  const parts = (frames || []).flatMap((f) => {
    const frameMin = tfBarMin(f?.tf);
    if (frameMin == null) return [];
    const r = dayRangeOfBars(ggwLiveFrame(f, live?.by[f.tf]).tile.bars, d, { frameMin, stamp: 'end' });
    return r ? [{ frameMin, r }] : [];
  }).sort((a, b) => a.frameMin - b.frameMin);
  if (!parts.length) return null;
  const { last, to } = parts[0].r;
  return {
    hi: Math.max(...parts.map((p) => p.r.hi)), lo: Math.min(...parts.map((p) => p.r.lo)), last,
    from: parts.map((p) => p.r.from).sort()[0], to,
  };
}

const UTC_RE = /^(\d{4}-\d{2}-\d{2})[T ](([01]\d|2[0-3]):[0-5]\d)(?::\d{2}(?:\.\d+)?)?(?:Z|\+00:?00)?$/;
let etClock: Intl.DateTimeFormat | null = null;

/** '2026-12-29T14:30:00' (UTC, no zone) -> '2026-12-29 09:30' (ET); null on junk. For /day/bars only: its stamps are bar
 *  STARTS in UTC, unlike every other minute payload. Never read in the browser's own zone. */
export function etStampOfUtc(ts: string): string | null {
  const m = typeof ts === 'string' ? UTC_RE.exec(ts) : null;
  const at = m ? Date.parse(`${m[1]}T${m[2]}:00Z`) : NaN;
  if (!Number.isFinite(at)) return null;
  etClock ??= new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York', hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
  });
  const p = Object.fromEntries(etClock.formatToParts(at).map((x) => [x.type, x.value]));
  return `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}`;
}

/** `etStamp` is a minute inside the served regular hours of `session`. */
export function inRegularHours(etStamp: string | null, d: Pick<DailyRange, 'session' | 'rth'>): boolean {
  const m = etStamp ? STAMP_RE.exec(etStamp) : null;
  return !!m && m[1] === d.session && m[2] >= d.rth[0] && m[2] < d.rth[1];
}

/** One live price on a range that already has a bar: the high, the low, the last price and the time move; nothing else.
 *  `etStamp` = the ET minute it was seen. Outside the served regular hours of `session` → the same range. */
export function widenDayRange(day: DayRange | null, price: number, etStamp: string | null, d: Pick<DailyRange, 'session' | 'rth'>): DayRange | null {
  if (!day || !pos(price) || !etStamp || !inRegularHours(etStamp, d)) return day;
  const hm = etStamp.slice(11);
  return { ...day, hi: Math.max(day.hi, price), lo: Math.min(day.lo, price), last: price, to: hm > day.to ? hm : day.to };
}

/* ── the words ────────────────────────────────────────────────────────────────────────────────────────────────────── */

const mmdd = (day: string) => day.slice(5);
type Now = Pick<DailyRange, 'is_today' | 'session'>;
/** "today's", or the date of the session the chart shows. */
const todays = (d: Now) => (d.is_today ? "today's" : mmdd(d.session));
const Todays = (d: Now) => (d.is_today ? "Today's" : mmdd(d.session));

/** The served reason in a few words, by its code; the whole served sentence is in the fold. */
const DR_SHORT: Record<string, string> = {
  store_down: 'daily bars not read', no_bars: 'no daily bars', marked_bad: 'daily bars being re-read', no_calendar: 'no market calendar',
  stale: 'daily bars too old', scale_changed: 'price scale changed', short: 'too few sessions', bad_bar: 'a bad daily bar',
  gap: 'daily bars missing', split_today: 'split not adjusted', split_unproven: 'split not adjusted yet', read_failed: 'daily read failed',
};

export const DR_WORDS = {
  group: 'ATR9 and ADR9, 9 daily sessions',
  selector: 'ATR9 / ADR9 (daily, 9 sessions)',
  more: 'more on ATR9 and ADR9',
  fold: 'ATR9 and ADR9 details',
  moreWarn: 'more on ATR9 and ADR9, with a warning',
  toggle: 'ATR9 / ADR9',
  toggleTitle: 'Show or hide ATR9 / ADR9 on every chart. 9 completed daily sessions, not this chart\'s bars.',
  none: (why: string) => `No ATR9/ADR9: ${why}`,
  unavailable: (text: string) => `ATR9/ADR9 unavailable: ${text}`,
  noRange: (d: Now) => (d.is_today ? 'no range yet today' : `no ${mmdd(d.session)} bars on this chart`),
  unread: (d: Now) => `${todays(d)} range could not be read`,
  notRead: (d: Now) => `${todays(d)} range is not read on this chart`,
  noDtr: 'DTR/ATR9 unavailable: the prior close is not stored',
  zeroAtr: 'DTR/ATR9 not shown: ATR9 is 0',
  zeroAdr: 'range/ADR9 not shown: ADR9 is 0',
  scaleShort: 'ratios not shown: price scale changed',
  clock: (clock: string) => `Range read ${clock}`,
  scale: (d: Now & Pick<DailyRange, 'scale_max'>) => (
    `${todays(d)} price is ${d.scale_max}x or more away from the last stored close: ratios not shown`),
  atrTitle: (n: number) => (
    `Average true range of the last completed daily sessions (Wilder, ${n}). Daily bars, not this chart's bars.`),
  adrTitle: (n: number) => `Average of high minus low over the last ${n} completed daily sessions. Daily bars, not this chart's bars.`,
  dtrTitle: (d: Now) => `${Todays(d)} true range / ATR9. It counts the gap from the prior close. Regular hours only.`,
  rangeTitle: (d: Now) => `${Todays(d)} range / ADR9. High minus low, regular hours only.`,
} as const;

/** The TV readout's one-line strip above the chart, px (= `--dr-h` in styles/dailyRange.css). */
export const DR_STRIP_PX = 17;
/** The strip would push a chart that has its RSI / MACD panes under the height they need: then it takes none, and the values
 *  stand on the toolbar's row. The spare px is Chrome rounding a box to whole pixels. */
export const dailyRangeOver = (stageH: number): boolean => (
  stageH >= TVC_SUB_MIN_BOX_PX && stageH < TVC_SUB_MIN_BOX_PX + DR_STRIP_PX + 1);

export type DailyRangeRead = {
  range: number | null; tr: number | null; trOverAtr: number | null; rangeOverAdr: number | null;
  /** 'to 14:05 ET', 'from 09:45 to 14:05 ET', '12-29 to 16:00 ET'; null without a range. */
  clock: string | null;
  /** Why both ratios are missing. */
  why: string | null;
  /** Why only DTR / ATR9, or only range / ADR9, is missing. */
  trWhy: string | null;
  rangeWhy: string | null;
};
const NOTHING: DailyRangeRead = { range: null, tr: null, trOverAtr: null, rangeOverAdr: null, clock: null, why: null, trWhy: null, rangeWhy: null };

/** Today's two ratios, or the reason there are none. When the block brings `day_state`, its own `day` is used and `day` is
 *  not read. `carries` false = this chart does not read today's range. A day with one print has a range of 0. */
export function readToday(d: DailyRange, day: DayRange | null, carries = true): DailyRangeRead {
  if (d.state !== 'ok' || d.atr9 == null || d.adr9 == null) return NOTHING;
  if (!carries) return { ...NOTHING, why: DR_WORDS.notRead(d) };
  if (d.day_state === 'unread') return { ...NOTHING, why: DR_WORDS.unread(d) };
  const r = d.day_state ? d.day : day;
  if (!r) return { ...NOTHING, why: DR_WORDS.noRange(d) };
  const prev = d.prev_close;
  const range = r.hi - r.lo;
  const tr = prev == null ? null : Math.max(r.hi, prev) - Math.min(r.lo, prev);
  const clock = `${d.is_today ? '' : `${mmdd(d.session)} `}${r.from > d.rth[0] ? `from ${r.from} ` : ''}to ${r.to} ET`;
  if (prev != null && (r.last >= prev * d.scale_max || r.last * d.scale_max <= prev)) {
    return { ...NOTHING, range, tr, clock, why: DR_WORDS.scale(d) };
  }
  return {
    range, tr, trOverAtr: tr == null || d.atr9 === 0 ? null : tr / d.atr9, rangeOverAdr: d.adr9 === 0 ? null : range / d.adr9, clock,
    why: null, trWhy: tr == null ? DR_WORDS.noDtr : d.atr9 === 0 ? DR_WORDS.zeroAtr : null,
    rangeWhy: d.adr9 === 0 ? DR_WORDS.zeroAdr : null,
  };
}

export type DailyRangePart = { id: string; text: string; warn?: boolean; /** Words a narrow chart drops; the fold says them. */ lead?: string; wide?: string };
/** `values` and `today` = the two short lines on the page (`today` empty = one line). `more` = the fold: every word that is
 *  not on them, one sentence each. */
export type DailyRangeView = { values: DailyRangePart[]; today: DailyRangePart[]; more: DailyRangePart[] };

/** The one place that builds the printed words; the TV readout, the House line and the one-chart line all draw these. */
export function dailyRangeView(d: DailyRange, r: DailyRangeRead): DailyRangeView {
  const atr = d.atr9 === 0 ? '0.00' : pxText(d.atr9);
  const adr = d.adr9 === 0 ? '0.00' : pxText(d.adr9);
  if (d.state !== 'ok' || atr == null || adr == null || d.adr9_pct == null || d.as_of == null) {
    if (!d.text) return { values: [], today: [], more: [] };
    return {
      values: [{ id: 'unavailable', text: DR_WORDS.none(DR_SHORT[d.code ?? ''] ?? 'see the reason'), warn: true }], today: [],
      more: [{ id: 'reason', text: DR_WORDS.unavailable(d.text), warn: true }],
    };
  }
  const pct = `${d.adr9_pct.toFixed(2)}%`;
  const values: DailyRangePart[] = [
    { id: 'atr9', text: `ATR9 $${atr}` }, { id: 'adr9', text: `ADR9 $${adr} (${pct}`, wide: ' of prior close' },
  ];
  const scale = r.why === DR_WORDS.scale(d);
  const warn = scale || r.why === DR_WORDS.unread(d);
  const today: DailyRangePart[] = [];
  const read = r.range != null && r.why == null;
  if (read) {
    const lead = d.is_today ? 'today ' : `${mmdd(d.session)} `;
    today.push(r.trOverAtr != null ? { id: 'dtr', lead, text: `DTR/ATR9 ${r.trOverAtr.toFixed(2)}×` }
      : { id: 'dtr-why', lead, text: 'no DTR/ATR9', ...(r.tr == null ? { warn: true } : {}) });
    today.push(r.rangeOverAdr != null ? { id: 'range', text: `range/ADR9 ${r.rangeOverAdr.toFixed(2)}×` }
      : { id: 'range-why', text: 'no range/ADR9' });
  } else if (r.why && r.why !== DR_WORDS.notRead(d)) {
    today.push({ id: 'why', text: scale ? DR_WORDS.scaleShort : r.why, ...(warn ? { warn } : {}) });
  }
  const since = d.since == null ? '' : `, history since ${d.since.slice(0, 4) === d.as_of.slice(0, 4) ? mmdd(d.since) : d.since}`;
  const more: DailyRangePart[] = [{ id: 'tail', text: `${d.n} sessions (daily), last session ${mmdd(d.as_of)}${since}` }];
  if (r.clock && read) more.push({ id: 'clock', text: DR_WORDS.clock(r.clock) });
  if (r.why && !today.some((p) => p.text === r.why)) more.push({ id: 'why-full', text: r.why, ...(warn ? { warn } : {}) });
  if (r.trWhy) more.push({ id: 'dtr-why-full', text: r.trWhy, ...(r.tr == null ? { warn: true } : {}) });
  if (r.rangeWhy) more.push({ id: 'range-why-full', text: r.rangeWhy });
  for (const n of d.notes) more.push({ id: `note-${n.code}`, text: n.text, warn: true });
  more.push({ id: 'atr-is', text: `ATR9: ${DR_WORDS.atrTitle(d.n)}` }, { id: 'adr-is', text: `ADR9: ${DR_WORDS.adrTitle(d.n)} ${pct} = its average share of the prior close.` });
  if (r.trOverAtr != null) more.push({ id: 'dtr-is', text: `DTR/ATR9 ${r.trOverAtr.toFixed(2)}× = ${DR_WORDS.dtrTitle(d)}` });
  if (r.rangeOverAdr != null) more.push({ id: 'range-is', text: `Range/ADR9 ${r.rangeOverAdr.toFixed(2)}× = ${DR_WORDS.rangeTitle(d)}` });
  return { values, today, more };
}
