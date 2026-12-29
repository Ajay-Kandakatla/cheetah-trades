/* The four EMA 9 / 21 / 50 reads (Ajay via Dot 2026-12-28): Location, Slope, Order, Compression. Facts only.
 * Every figure and every word is the server's (`chart_maps.ema_reads`, decided at full precision). Nothing here
 * computes an EMA, compares two numbers or picks a word: it parses and prints. A number that would print as zero
 * while its word says it moved is printed with more digits, so the page never shows "+0.00% rising". */
export type EmaReadRow = {
  span: number; value: number | null; diff: number | null; pct: number | null; side: string; then: number | null;
  chg_pct: number | null; slope: string;
};
export type EmaCompression = { pct: number; prev_pct: number | null; back_pct: number | null; vs_prev: string; vs_back: string };
export type EmaRead = {
  state: 'ok' | 'unknown'; reason: string | null; basis: string; basis_text: string; as_of: string | null; bars: number;
  lookback: number; close: number | null; emas: EmaReadRow[]; order: { text: string; strict: boolean } | null;
  compression: EmaCompression | null;
};
export type EmaReads = { daily: EmaRead | null; weekly: EmaRead | null };

const obj = (x: unknown): Record<string, unknown> | null => (x && typeof x === 'object' && !Array.isArray(x) ? (x as Record<string, unknown>) : null);
const num = (x: unknown): number | null => (typeof x === 'number' && Number.isFinite(x) ? x : null);
const str = (x: unknown): string | null => (typeof x === 'string' && x.trim() ? x : null);
const word = (x: unknown): string => str(x) ?? 'unknown';

function one(x: unknown): EmaRead | null {
  const o = obj(x);
  const basisText = o ? str(o.basis_text) : null;
  if (!o || !basisText || (o.state !== 'ok' && o.state !== 'unknown')) return null;
  const c = obj(o.compression);
  const cp = c ? num(c.pct) : null;
  const ord = obj(o.order);
  const ordText = ord ? str(ord.text) : null;
  return {
    state: o.state, reason: str(o.reason), basis: str(o.basis) ?? 'daily', basis_text: basisText, as_of: str(o.as_of),
    bars: num(o.bars) ?? 0, lookback: num(o.lookback) ?? 5, close: num(o.close),
    emas: (Array.isArray(o.emas) ? o.emas : []).map(obj).filter((e): e is Record<string, unknown> => !!e && num(e.span) !== null)
      .map((e) => ({
        span: num(e.span) as number, value: num(e.value), diff: num(e.diff), pct: num(e.pct), side: word(e.side), then: num(e.then),
        chg_pct: num(e.chg_pct), slope: word(e.slope),
      })),
    order: ordText ? { text: ordText, strict: ord?.strict === true } : null,
    compression: c && cp !== null
      ? { pct: cp, prev_pct: num(c.prev_pct), back_pct: num(c.back_pct), vs_prev: word(c.vs_prev), vs_back: word(c.vs_back) }
      : null,
  };
}

export function parseEmaReads(x: unknown): EmaReads | null {
  const o = obj(x);
  if (!o) return null;
  const out = { daily: one(o.daily), weekly: one(o.weekly) };
  return out.daily || out.weekly ? out : null;
}

/** 2 decimals; a non-zero value that would print as 0.00 keeps 2 significant digits instead. */
export function emaNum(v: number | null, sign = false): string {
  if (v === null) return 'unknown';
  let s = v.toFixed(2);
  if (v !== 0 && Number(s) === 0) s = v.toPrecision(2);
  return sign && v > 0 ? `+${s}` : s;
}
export const emaPct = (v: number | null): string => (v === null ? 'unknown' : `${emaNum(v, true)}%`);
export const emaPx = (v: number | null): string => (v === null ? 'unknown' : `$${emaNum(v)}`);
export const emaUnit = (r: EmaRead): string => (r.basis === 'weekly' ? 'weeks' : 'sessions');

/** "9 > 21 > 50 (strict)" / "9 = 21 > 50 (two are equal)" / "unknown". */
export function emaOrderLine(r: EmaRead): string {
  if (!r.order) return 'unknown';
  return `${r.order.text}${r.order.strict ? '' : ' (equal values joined by =)'}`;
}
/** "4.12% of the close · 1 back 4.30%: narrowing · 5 back 5.01%: narrowing". Width only: no verdict. */
export function emaCompressionLine(r: EmaRead): string {
  const c = r.compression;
  if (!c) return 'unknown';
  const leg = (n: number, v: number | null, w: string) => `${n} back ${v === null ? 'unknown' : `${emaNum(v)}%`}${v === null ? '' : `: ${w}`}`;
  return `${emaNum(c.pct)}% of the close · ${leg(1, c.prev_pct, c.vs_prev)} · ${leg(r.lookback, c.back_pct, c.vs_back)}`;
}
/** One short line for a closed row: "9 > 21 > 50 · width 4.12% narrowing". */
export function emaShortLine(r: EmaRead | null): string {
  if (!r) return 'reads not served';
  if (r.state !== 'ok') return `unknown${r.reason ? `: ${r.reason}` : ''}`;
  const c = r.compression;
  return `${r.order ? r.order.text : 'order unknown'} · width ${c ? `${emaNum(c.pct)}% ${c.vs_back === 'unknown' ? '' : c.vs_back}`.trim() : 'unknown'}`;
}
