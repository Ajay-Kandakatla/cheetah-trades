/* The 🧭 index strip's EMA facts — where a close, and separately a live quote, sits against EMA 9 / 21 / 50 (2026-12-28,
 * spec ema-overlay addendum §3.4).
 *
 * Ajay 2026-12-28: "Show explicit price vs each daily EMA (above/below/at, dollar and percent distance), all three
 * 9/21/50 slope/order, numeric cluster spread max-minus-min divided by close and whether narrowing/widening".
 *
 * No EMA math here: it reads the same curve arrays the chart draws. Every comparison is made at the 2 decimals that are
 * printed, so a word can never disagree with the number beside it. A missing input makes only the facts that need it
 * unknown, never 0. No threshold and no verdict: position, distance, direction, order, spread. */
import { emaLastNumber } from './ema';
import { EMA_TRIO, type EmaPeriod, type EmaTone } from './emaTrio';

export const EMA_LOOKBACK = 5;                                  // his "5 sessions"; weekly: 5 completed weeks

export type Side = 'above' | 'below' | 'at' | 'unknown';
export type Dir = 'up' | 'down' | 'flat' | 'unknown';
export type Width = 'narrower' | 'wider' | 'same' | 'unknown';
type Curve = { tone: string; values: (number | null)[]; last?: number | null };
/** `have` = the bars behind the curves when more were read than `closes` shows (absent = closes.length). */
export type EmaFrameIn = { asOf: string | null; closes: number[]; curves: Curve[]; have?: number };
export type EmaRow = {
  period: EmaPeriod; tone: EmaTone; value: number | null; side: Side;
  /** price − EMA, and that ÷ the EMA in percent. */
  diff: number | null; pct: number | null;
  vsPrev: Dir; vsBack: Dir; have: number;
};
export type EmaSpread = { pct: number; prev: number | null; back: number | null; vsPrev: Width; vsBack: Width };
export type EmaFrame = {
  asOf: string | null; close: number | null; rows: EmaRow[]; position: string | null; order: string | null; spread: EmaSpread | null;
};
export type Level = { source: string; lo: number; hi: number; away: number };
type Edge = { lo?: number | null; hi?: number | null; kind?: string | null } | null | undefined;

/* ── the wire: supply_demand/index_ema.py ────────────────────────────────────────────────────────────────────────── */
export type IzEmaQuote = {
  state: string; px?: number; date?: string; time_et?: string; session?: string; is_today?: boolean;
};
export type IzEmaWeekly = { week_end: string; weeks: number; closes: number[]; dates: string[]; curves: Curve[] };
/** The two serve-time keys on one strip read. Absent on an older API. */
export type IzEmaRead = {
  ema_overlay?: { tone: EmaTone; label: string; values: (number | null)[]; last?: number | null }[] | null;
  ema_read?: {
    basis?: string | null; history_bars?: number | null; reason?: string | null;
    weekly?: IzEmaWeekly | null; weekly_reason?: string | null; quote?: IzEmaQuote | null;
  } | null;
};

/* ── helpers ─────────────────────────────────────────────────────────────────────────────────────────────────────── */
const r2 = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? Number(v.toFixed(2)) : null);
const at = (vals: ReadonlyArray<unknown> | undefined, back: number): number | null =>
  (vals && vals.length > back ? r2(vals[vals.length - 1 - back]) : null);

/** "9", "9 and 21", "9, 21 and 50". */
export function andList(items: ReadonlyArray<string | number>): string {
  return items.length < 2 ? items.join('') : `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`;
}

export function sideOf(price: number | null, ema: number | null): Side {
  if (price === null || ema === null) return 'unknown';
  return price > ema ? 'above' : price < ema ? 'below' : 'at';
}
function dirOf(now: number | null, then: number | null): Dir {
  if (now === null || then === null) return 'unknown';
  return now > then ? 'up' : now < then ? 'down' : 'flat';
}
function widthOf(now: number, then: number | null): Width {
  if (then === null) return 'unknown';
  return now < then ? 'narrower' : now > then ? 'wider' : 'same';
}
function against(price: number | null, ema: number | null): Pick<EmaRow, 'side' | 'diff' | 'pct'> {
  const side = sideOf(price, ema);
  if (price === null || ema === null) return { side, diff: null, pct: null };
  return { side, diff: r2(price - ema), pct: ema === 0 ? null : r2(((price - ema) / ema) * 100) };
}

/** "Above EMA 9 and 21 · below EMA 50"; null when no side is known. */
function positionText(rows: ReadonlyArray<EmaRow>): string | null {
  const parts = (['above', 'at', 'below'] as const).flatMap((side) => {
    const p = rows.filter((r) => r.side === side).map((r) => r.period);
    return p.length ? [`${side} EMA ${andList(p)}`] : [];
  });
  const s = parts.join(' · ');
  return s ? s[0].toUpperCase() + s.slice(1) : null;
}

export function readEmaFrame(x: EmaFrameIn): EmaFrame {
  const closes = x.closes || [];
  const close = at(closes, 0);
  const curveOf = (tone: EmaTone) => {
    const c = (x.curves || []).find((k) => k?.tone === tone);
    return Array.isArray(c?.values) && c.values.length === closes.length ? c : undefined;     // another length = another set of bars
  };
  const valuesOf = (tone: EmaTone) => curveOf(tone)?.values;
  const rows = EMA_TRIO.map(({ period, tone }): EmaRow => {
    const v = valuesOf(tone);
    const drawn = at(v, 0);
    // The level is the line's number to print. A direction compares two points of the ONE drawn line: the printed number
    // against a shorter-rounded older value would turn a flat average into "up".
    const value = drawn === null ? null : r2(emaLastNumber(curveOf(tone)));
    return {
      period, tone, value, ...against(close, value),
      vsPrev: dirOf(drawn, at(v, 1)), vsBack: dirOf(drawn, at(v, EMA_LOOKBACK)), have: x.have ?? closes.length,
    };
  });
  const spreadAt = (back: number): number | null => {
    const c = at(closes, back);
    const v = EMA_TRIO.map((s) => at(valuesOf(s.tone), back));
    if (!c || v.some((n) => n === null)) return null;
    return r2(((Math.max(...(v as number[])) - Math.min(...(v as number[]))) / c) * 100);
  };
  let order: string | null = null;
  if (rows.every((r) => r.value !== null)) {
    const s = [...rows].sort((a, b) => (b.value as number) - (a.value as number));
    order = s.map((r, i) => (i === 0 ? '' : r.value === s[i - 1].value ? ' = ' : ' > ') + r.period).join('');
  }
  const pct = spreadAt(0);
  const prev = spreadAt(1);
  const back = spreadAt(EMA_LOOKBACK);
  return {
    asOf: x.asOf, close, rows, position: positionText(rows), order,
    spread: pct === null ? null : { pct, prev, back, vsPrev: widthOf(pct, prev), vsBack: widthOf(pct, back) },
  };
}

/** The closest daily EMA or band strictly above, and strictly below, the close. A band is measured to its near side; one
 *  that holds or touches the close is on neither. An EMA is named first when both are equally far. */
export function nearestLevels(close: number | null, rows: ReadonlyArray<EmaRow>, ceiling: Edge, floor: Edge): { above: Level | null; below: Level | null } {
  if (close === null) return { above: null, below: null };
  const all = rows.flatMap((r) => (r.value === null ? [] : [{ source: `EMA ${r.period}`, lo: r.value, hi: r.value }]));
  for (const e of [ceiling, floor]) {
    const lo = r2(e?.lo);
    const hi = r2(e?.hi);
    if (lo !== null && hi !== null) all.push({ source: e?.kind === 'supply' || e?.kind === 'demand' ? `${e.kind} band` : 'band', lo, hi });
  }
  const pick = (dist: (l: { lo: number; hi: number }) => number): Level | null => all
    .map((l) => ({ ...l, away: r2(dist(l)) as number }))
    .filter((l) => l.away > 0)
    .reduce<Level | null>((best, l) => (best && best.away <= l.away ? best : l), null);
  return { above: pick((l) => l.lo - close), below: pick((l) => close - l.hi) };
}

const QUOTE_NOTE: Record<string, string> = {
  no_quote: 'No live quote. Closed read only.',
  undated: 'The live quote has no time stamp, so it is not compared.',
  same_session: 'The last trade is from the same session as the close.',
  basis: 'The live quote and the stored close are on different price bases, so they are not compared.',
};
const SESSION_WORD: Record<string, string> = { premarket: 'pre-market', rth: 'regular hours', afterhours: 'after hours' };

/** The live quote against the STORED levels. It never touches `rows`: it answers with rows of its own. Anything but a
 *  complete "ok" answer is a note and no comparison. */
export function readQuote(quote: IzEmaQuote | null | undefined, rows: ReadonlyArray<EmaRow>): { state: string; rows?: EmaRow[]; head?: string; note?: string } {
  const state = quote?.state ?? 'undated';
  const px = r2(quote?.px);
  if (state !== 'ok' || px === null || !quote?.date || !quote.time_et) {
    const s = QUOTE_NOTE[state] ? state : 'undated';
    return { state: s, note: QUOTE_NOTE[s] };
  }
  const session = SESSION_WORD[quote.session || ''];
  return {
    state,
    rows: rows.map((r) => ({ ...r, ...against(px, r.value) })),
    head: `${quote.is_today ? 'Live' : 'Last'} quote ${px.toFixed(2)} · ${quote.date} ${quote.time_et} ET${session ? `, ${session}` : ''}`,
  };
}
