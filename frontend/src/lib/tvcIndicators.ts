/* ⇄ TV-style chart — the indicators lib (2026-12-06, spec tvchart rev 2 §3.4, package fe-lib).
 *
 * Ajay 2026-12-06: "I will add the indicators manually." — the menu he adds from (EMA, SMA, VWAP, Bollinger, RSI, MACD,
 * volume), each with an editable length and colour. Computed in the browser from the bars on screen (an edit never
 * refetches). Textbook / TradingView defaults; the EMA is the house `emaSeries` (SMA seed — TradingView's `ta.ema`).
 * A non-finite input is null at that point, never a throw. Display only. UNMEASURED.
 *
 * 2026-12-07 (spec tvdefault rev 2 §3.2, fe-lib, [relayed]) — Ajay 2026-12-07: "Can you default trading view on the top
 * not the button on the chart itself the house button but on the top. Also make it available on all Gajjals tabs and hide
 * the gajjals audited tab.. Not using it" — with "Your calls: Yes to all." relayed as yes to "a new TV chart starts with
 * 9 EMA + 21 EMA + VWAP + volume". TVC_IND_START is built by tvcNewInd (the add menu's own rule), so ids, lengths and
 * colours can never drift from the menu; it sits BELOW tvcNewInd (the consts it reads are initialised first). */
import { EMA_BASE, EMA_FAST, EMA_SLOW, emaSeries } from './ema';
import { EMA_BOLD } from './chartMaps';
import { VOL_PANE_FRAC, VOL_UP } from './volumePane';
import { GGRC_VWAP_COLOR } from './ggRunChart';
import type { TvcBar, TvcTf } from './tvcBars';

export type TvcIndKind = 'ema' | 'sma' | 'vwap' | 'bb' | 'rsi' | 'macd' | 'vol';
export type TvcInd = { id: string; kind: TvcIndKind; on: boolean; color: string; len?: number; mult?: number; fast?: number; slow?: number; signal?: number };

export const TVC_IND_KINDS: ReadonlyArray<{ kind: TvcIndKind; label: string; pane: 'price' | 'vol' | 'rsi' | 'macd'; many: boolean }> = [
  { kind: 'ema', label: 'EMA', pane: 'price', many: true },
  { kind: 'sma', label: 'SMA', pane: 'price', many: true },
  { kind: 'vwap', label: 'VWAP', pane: 'price', many: false },
  { kind: 'bb', label: 'Bollinger', pane: 'price', many: true },
  { kind: 'rsi', label: 'RSI', pane: 'rsi', many: false },
  { kind: 'macd', label: 'MACD', pane: 'macd', many: false },
  { kind: 'vol', label: 'Volume', pane: 'vol', many: false },
];
export const TVC_IND_MAX = 12;
export const TVC_LEN_MIN = 1;
export const TVC_LEN_MAX = 500;
const MULT_MIN = 0.1, MULT_MAX = 10;                       // spec §3.4 tvcEditInd: mult 0.1..10

/* Textbook defaults when ADDED (spec §3.4). */
const LEN_LADDER = [50, 200];                              // further EMAs / SMAs
const SMA_FIRST = 20;
const BB_LEN = 20, BB_MULT = 2;
const RSI_LEN = 14;
const MACD_FAST = 12, MACD_SLOW = 26, MACD_SIGNAL = 9;
/** DRAWING — MINE: default colours of the kinds the spec gives none for — the hexes of the house overlay palette
 *  (chartMaps.toneColor: keltner amber, fib teal, target gold, amd violet). All editable in the menu. */
const PALETTE = ['#f59e0b', '#14b8a6', '#c9a227', '#8b5cf6'];
const COLOR_RE = /^#[0-9a-f]{6}$/i;

const isKind = (k: unknown): k is TvcIndKind => typeof k === 'string' && TVC_IND_KINDS.some((d) => d.kind === k);
const kindDef = (k: TvcIndKind) => TVC_IND_KINDS.find((d) => d.kind === k)!;
const fin = (x: unknown): x is number => typeof x === 'number' && Number.isFinite(x);

function freshId(kind: TvcIndKind, have: ReadonlyArray<TvcInd>): string {
  const ids = new Set(have.map((i) => i.id));
  let n = 1;
  while (ids.has(`${kind}-${n}`)) n += 1;
  return `${kind}-${n}`;
}

/** The defaults of the `n`-th indicator of a kind (n from 0). */
function defaultsOf(kind: TvcIndKind, n: number): Omit<TvcInd, 'id' | 'kind' | 'on'> {
  const pal = PALETTE[n % PALETTE.length];
  const ladder = (k: number): number => LEN_LADDER[Math.min(k, LEN_LADDER.length - 1)];
  switch (kind) {
    case 'ema':
      if (n === 0) return { color: EMA_BOLD.ema9.color, len: EMA_FAST };
      if (n === 1) return { color: EMA_BOLD.ema21.color, len: EMA_SLOW };
      if (n === 2) return { color: EMA_BOLD.ema50.color, len: EMA_BASE };   // 2026-12-28: the 9 / 21 / 50 trio
      return { color: pal, len: ladder(n - 2) };
    case 'sma':
      return { color: pal, len: n === 0 ? SMA_FIRST : ladder(n - 1) };
    case 'vwap':
      return { color: GGRC_VWAP_COLOR };
    case 'bb':
      return { color: pal, len: BB_LEN, mult: BB_MULT };
    case 'rsi':
      return { color: PALETTE[3], len: RSI_LEN };
    case 'macd':
      return { color: PALETTE[2], fast: MACD_FAST, slow: MACD_SLOW, signal: MACD_SIGNAL };
    case 'vol':
    default:
      return { color: VOL_UP };
  }
}

/** A new indicator of `kind` with its defaults; null when a one-of kind (vwap, rsi, macd, vol) is already there or the
 *  list holds TVC_IND_MAX. */
export function tvcNewInd(kind: TvcIndKind, have: ReadonlyArray<TvcInd>): TvcInd | null {
  if (!isKind(kind) || have.length >= TVC_IND_MAX) return null;
  const n = have.filter((i) => i.kind === kind).length;
  if (!kindDef(kind).many && n > 0) return null;
  return { id: freshId(kind, have), kind, on: true, ...defaultsOf(kind, n) };
}

/** 9 EMA + 21 EMA + 50 EMA + VWAP + volume — only for a browser with no saved list. The 50 since 2026-12-28 (Ajay, relayed:
 *  "visible by DEFAULT on ALL charts"); 2026-12-07 [relayed] the rest (was HIS CALL #6, volume only, 2026-12-06). A saved
 *  list, even an empty one, is kept by tvcCleanInds; tvcSeedEma50 is the one exception. */
export const TVC_IND_START: ReadonlyArray<TvcInd> = (['ema', 'ema', 'ema', 'vwap', 'vol'] as const)
  .reduce<TvcInd[]>((have, k) => { const i = tvcNewInd(k, have); return i ? have.concat([i]) : have; }, []);

const wholeLen = (x: unknown): number | null =>
  (fin(x) && Number.isInteger(x) ? Math.min(TVC_LEN_MAX, Math.max(TVC_LEN_MIN, x)) : null);
const multOf = (x: unknown): number | null => (fin(x) ? Math.min(MULT_MAX, Math.max(MULT_MIN, x)) : null);

/** Apply the editable fields of `patch` that are valid for `ind`'s kind. Lengths: whole numbers, clamped
 *  TVC_LEN_MIN..TVC_LEN_MAX (a fraction / NaN ignored); mult clamped 0.1..10; colour `#rrggbb` only; MACD keeps
 *  fast < slow (a patch that breaks it is ignored whole). `id` and `kind` never move. */
function applyPatch(ind: TvcInd, patch: Partial<TvcInd>): TvcInd {
  const next: TvcInd = { ...ind };
  if (typeof patch.on === 'boolean') next.on = patch.on;
  if (typeof patch.color === 'string' && COLOR_RE.test(patch.color)) next.color = patch.color;
  if (ind.kind === 'ema' || ind.kind === 'sma' || ind.kind === 'bb' || ind.kind === 'rsi') {
    const l = wholeLen(patch.len);
    if (l != null) next.len = l;
  }
  if (ind.kind === 'bb') {
    const m = multOf(patch.mult);
    if (m != null) next.mult = m;
  }
  if (ind.kind === 'macd') {
    const f = wholeLen(patch.fast), s = wholeLen(patch.slow), g = wholeLen(patch.signal);
    const nf = f ?? next.fast, ns = s ?? next.slow;
    if (fin(nf) && fin(ns) && nf < ns) { next.fast = nf; next.slow = ns; }
    if (g != null) next.signal = g;
  }
  return next;
}

/** One indicator edited (see applyPatch); an unknown id → the list unchanged (a copy). */
export function tvcEditInd(list: ReadonlyArray<TvcInd>, id: string, patch: Partial<TvcInd>): TvcInd[] {
  return list.map((i) => (i.id === id ? applyPatch(i, patch || {}) : i));
}

/** Stored JSON → a clean list. Not an array → TVC_IND_START. An item with an unknown kind or no id is dropped; a bad
 *  field falls back to its kind's default; a repeated id or a second one-of kind is dropped; at most TVC_IND_MAX. */
export function tvcCleanInds(raw: unknown): TvcInd[] {
  if (!Array.isArray(raw)) return TVC_IND_START.map((i) => ({ ...i }));
  const out: TvcInd[] = [];
  for (const r of raw) {
    if (out.length >= TVC_IND_MAX) break;
    if (!r || typeof r !== 'object') continue;
    const q = r as Record<string, unknown>;
    if (!isKind(q.kind) || typeof q.id !== 'string' || !q.id.trim()) continue;
    const kind = q.kind;
    if (out.some((i) => i.id === q.id)) continue;
    const n = out.filter((i) => i.kind === kind).length;
    if (!kindDef(kind).many && n > 0) continue;
    const base: TvcInd = { id: q.id, kind, on: q.on !== false, ...defaultsOf(kind, n) };
    const ind = applyPatch(base, q as Partial<TvcInd>);
    if (kind === 'macd' && !(fin(ind.fast) && fin(ind.slow) && ind.fast < ind.slow)) {
      ind.fast = MACD_FAST; ind.slow = MACD_SLOW;
    }
    out.push(ind);
  }
  return out;
}

/** The 50 EMA added ONCE to a list he already saved (2026-12-28, HIS CALL 2 of the all-charts spec), right after his last
 *  EMA. `marked` = the store has already done it, or he has edited since. Only when at least one of his EMAs is switched
 *  ON: his history page is loaded then anyway, so the line costs no request. A list with no EMA, with its EMAs all off,
 *  with a 50 already (on or off) or full comes back as the same object. */
export function tvcSeedEma50(list: TvcInd[], marked: boolean): TvcInd[] {
  const emas = list.filter((i) => i.kind === 'ema');
  if (marked || !emas.some((i) => i.on) || emas.some((i) => i.len === EMA_BASE)) return list;
  const made = tvcNewInd('ema', list);
  if (!made) return list;
  const at = list.lastIndexOf(emas[emas.length - 1]) + 1;
  return [...list.slice(0, at), { ...made, len: EMA_BASE, color: EMA_BOLD.ema50.color }, ...list.slice(at)];
}

/** The menu / readout name. VWAP says where it is from: these bars, not the house 1-minute line [C14]. */
export function tvcIndLabel(i: TvcInd): string {
  switch (i.kind) {
    case 'ema': return `EMA ${i.len}`;
    case 'sma': return `SMA ${i.len}`;
    case 'vwap': return 'VWAP (from these bars)';
    case 'bb': return `BB ${i.len} ${i.mult}`;
    case 'rsi': return `RSI ${i.len}`;
    case 'macd': return `MACD ${i.fast} ${i.slow} ${i.signal}`;
    case 'vol': return 'Volume';
    default: return '';
  }
}

const okLen = (len: number): boolean => Number.isInteger(len) && len >= 1;
const nulls = (n: number): (number | null)[] => new Array(n).fill(null);

/** Run `fn` on the finite values only and put the answers back at their places; null at every non-finite input. */
function onFinite(v: ReadonlyArray<number>, fn: (xs: number[]) => (number | null)[]): (number | null)[] {
  const idx: number[] = [];
  const xs: number[] = [];
  v.forEach((x, i) => { if (fin(x)) { idx.push(i); xs.push(x); } });
  const out = nulls(v.length);
  const got = fn(xs);
  idx.forEach((i, k) => { out[i] = got[k] ?? null; });
  return out;
}

/** Plain rolling mean; null before `len` values and over any window holding a non-finite value. */
export function tvcSma(v: ReadonlyArray<number>, len: number): (number | null)[] {
  const out = nulls(v.length);
  if (!okLen(len)) return out;
  let sum = 0, bad = 0;
  for (let i = 0; i < v.length; i++) {
    const x = v[i];
    if (fin(x)) sum += x; else bad += 1;
    if (i >= len) {
      const y = v[i - len];
      if (fin(y)) sum -= y; else bad -= 1;
    }
    if (i >= len - 1 && bad === 0) out[i] = sum / len;
  }
  return out;
}

/** = lib/ema.emaSeries (SMA seed — TradingView's `ta.ema`); a non-finite input is skipped and null at its place. */
export function tvcEma(v: ReadonlyArray<number>, len: number): (number | null)[] {
  if (!okLen(len)) return nulls(v.length);
  return onFinite(v, (xs) => emaSeries(xs, len));
}

/** Wilder's RSI: the first average gain / loss = the simple mean of the first `len` changes, then Wilder smoothing;
 *  an average loss of 0 → 100. Null before `len` changes. */
export function tvcRsi(closes: ReadonlyArray<number>, len: number): (number | null)[] {
  if (!okLen(len)) return nulls(closes.length);
  return onFinite(closes, (xs) => {
    const out = nulls(xs.length);
    if (xs.length <= len) return out;
    let g = 0, l = 0;
    for (let i = 1; i <= len; i++) {
      const d = xs[i] - xs[i - 1];
      if (d > 0) g += d; else l -= d;
    }
    g /= len; l /= len;
    const rsi = (): number => (l === 0 ? 100 : 100 - 100 / (1 + g / l));
    out[len] = rsi();
    for (let i = len + 1; i < xs.length; i++) {
      const d = xs[i] - xs[i - 1];
      g = (g * (len - 1) + (d > 0 ? d : 0)) / len;
      l = (l * (len - 1) + (d < 0 ? -d : 0)) / len;
      out[i] = rsi();
    }
    return out;
  });
}

/** MACD = EMA(fast) − EMA(slow); signal = EMA(signal) of the macd values that exist; hist = macd − signal. */
export function tvcMacd(closes: ReadonlyArray<number>, fast: number, slow: number, signal: number):
  { macd: (number | null)[]; signal: (number | null)[]; hist: (number | null)[] } {
  const n = closes.length;
  if (!okLen(fast) || !okLen(slow) || !okLen(signal)) return { macd: nulls(n), signal: nulls(n), hist: nulls(n) };
  const ef = tvcEma(closes, fast), es = tvcEma(closes, slow);
  const macd = ef.map((f, i) => (f != null && es[i] != null ? f - (es[i] as number) : null));
  const sig = onFinite(macd.map((m) => (m == null ? NaN : m)), (xs) => emaSeries(xs, signal));
  const hist = macd.map((m, i) => (m != null && sig[i] != null ? m - (sig[i] as number) : null));
  return { macd, signal: sig, hist };
}

/** Bollinger: mid = SMA(len), bands = mid ± mult × the POPULATION standard deviation of the window. */
export function tvcBb(closes: ReadonlyArray<number>, len: number, mult: number):
  { mid: (number | null)[]; upper: (number | null)[]; lower: (number | null)[] } {
  const n = closes.length;
  const mid = tvcSma(closes, len);
  const upper = nulls(n), lower = nulls(n);
  if (!fin(mult)) return { mid: nulls(n), upper, lower };
  for (let i = 0; i < n; i++) {
    const m = mid[i];
    if (m == null) continue;
    let ss = 0;
    for (let k = i - len + 1; k <= i; k++) ss += (closes[k] - m) ** 2;
    const sd = Math.sqrt(ss / len);
    upper[i] = m + mult * sd;
    lower[i] = m - mult * sd;
  }
  return { mid, upper, lower };
}

/** The house VWAP RULE on THE BARS ON SCREEN (gajjala_watch/vwap.py:95 — hlc3 × volume from 04:00, pre + regular +
 *  after-hours): cumulative Σ(typical × v) / Σ v, typical = (h + l + c) / 3, restarted at each ET calendar date's first
 *  non-overnight bar; 🌙 bars are not counted and null; Σ v = 0 → null; 1D → all null. NOT the house 1-minute line. */
export function tvcVwap(bars: ReadonlyArray<TvcBar>, tf: TvcTf): (number | null)[] {
  const out = nulls(bars.length);
  if (tf === '1D') return out;
  let day: string | null = null, pv = 0, vs = 0;
  for (let i = 0; i < bars.length; i++) {
    const b = bars[i];
    if (b.s === 'on' || !fin(b.x)) continue;
    const d = new Date(b.x * 1000).toISOString().slice(0, 10);
    if (d !== day) { day = d; pv = 0; vs = 0; }
    if (!fin(b.h) || !fin(b.l) || !fin(b.c) || !fin(b.v) || b.v < 0) continue;
    pv += ((b.h + b.l + b.c) / 3) * b.v;
    vs += b.v;
    if (vs > 0) out[i] = pv / vs;
  }
  return out;
}

export type TvcLinePoint = { time: number } | { time: number; value: number };

/** Line-series points: a null / non-finite value → a whitespace point `{ time }` (NEVER `value: null` — the engine
 *  throws on it); a non-finite time is skipped; the two arrays are read to the shorter length [C5]. */
export function tvcLinePoints(times: ReadonlyArray<number>, values: ReadonlyArray<number | null>): TvcLinePoint[] {
  const n = Math.min(times?.length ?? 0, values?.length ?? 0);
  const out: TvcLinePoint[] = [];
  for (let i = 0; i < n; i++) {
    const t = times[i], v = values[i];
    if (!fin(t)) continue;
    out.push(fin(v) ? { time: t, value: v } : { time: t });
  }
  return out;
}

export type TvcMargins = { top: number; bottom: number };
export type TvcPaneLayout = { price: TvcMargins; vol: TvcMargins; rsi: TvcMargins | null; macd: TvcMargins | null; cuts: number[]; hidden: boolean };
export const TVC_SUB_FRAC = 0.24;                          // DRAWING — MINE
export const TVC_SUB2_FRAC = 0.19;                         // DRAWING — MINE
/** DRAWING — MINE, HIS CALL #13 [C10]: the CHART-BOX height (px) from which the RSI / MACD panes draw.
 *  2026-12-15: 200 → 140 — Ajay: "I wanna see all of them in a small view" (the 6-per-screen Watch cards measured a
 *  164–183 px box in Chrome, so MACD was dropped on every card). */
export const TVC_SUB_MIN_BOX_PX = 140;

/** The scale margins (fractions of the chart height, lightweight-charts `scaleMargins`) of every region; regions never
 *  overlap. No sub-pane → the main region is the whole pane: candles above, volume its bottom VOL_PANE_FRAC. One →
 *  the sub-pane takes the bottom TVC_SUB_FRAC; two → each TVC_SUB2_FRAC (RSI above MACD). A box under
 *  TVC_SUB_MIN_BOX_PX → no sub-pane, and `hidden` when one was asked for. `cuts` = the y-fractions of the dividers. */
export function tvcPaneLayout(hasRsi: boolean, hasMacd: boolean, boxH: number): TvcPaneLayout {
  const fits = fin(boxH) && boxH >= TVC_SUB_MIN_BOX_PX;
  const rsiOn = fits && hasRsi, macdOn = fits && hasMacd;
  const nSub = (rsiOn ? 1 : 0) + (macdOn ? 1 : 0);
  const subs = nSub === 0 ? 0 : nSub === 1 ? TVC_SUB_FRAC : 2 * TVC_SUB2_FRAC;
  const main = 1 - subs;                                   // the main region spans [0, main] from the top
  const volTop = main * (1 - VOL_PANE_FRAC);
  const price: TvcMargins = { top: 0, bottom: 1 - volTop };
  const volM: TvcMargins = { top: volTop, bottom: subs };
  let rsi: TvcMargins | null = null, macd: TvcMargins | null = null;
  const cuts: number[] = [];
  if (nSub === 1) {
    const m = { top: main, bottom: 0 };
    if (rsiOn) rsi = m; else macd = m;
    cuts.push(main);
  } else if (nSub === 2) {
    rsi = { top: main, bottom: TVC_SUB2_FRAC };
    macd = { top: 1 - TVC_SUB2_FRAC, bottom: 0 };
    cuts.push(main, 1 - TVC_SUB2_FRAC);
  }
  return { price, vol: volM, rsi, macd, cuts, hidden: !fits && (hasRsi || hasMacd) };
}
