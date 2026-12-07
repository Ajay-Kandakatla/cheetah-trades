/* ⇄ TV-style chart — his drawings (2026-12-06, spec tvchart rev 2 §3.4, package fe-lib).
 *
 * Horizontal line and trend line, anchored at a bar START in real epoch seconds (`t`) + a price, so the same line sits
 * on every frame. Drawings are PRICES: after a split they belong to the old share count — never rescaled, never drawn
 * on the new one [C1]. The served `basis` is the same on every frame; `null` = unknown, and unknown never hides a line
 * [P3]. Display only. */
import type { TvcBar } from './tvcBars';

export type TvcPoint = { t: number; p: number };
export type TvcDrawing =
  | { id: string; kind: 'hline'; p: number; color: string }
  | { id: string; kind: 'trend'; a: TvcPoint; b: TvcPoint; color: string };
/** `basis` = the served split key the lines were drawn on; null = drawn while the basis was unknown. */
export type TvcDrawSet = { basis: string | null; items: TvcDrawing[] };

export const TVC_DRAW_PER_SYM_MAX = 50;
export const TVC_DRAW_SYMS_MAX = 300;
export const TVC_HIT_PX = 6;
export const TVC_DRAW_COLOR = '#38bdf8';

const fin = (x: unknown): x is number => typeof x === 'number' && Number.isFinite(x);
const COLOR_RE = /^#[0-9a-f]{6}$/i;
const ISO_RE = /^\d{4}-\d{2}-\d{2}/;

/** The logical (index) position of time `t` on these bars: exact → its index; between two bars → linear between them;
 *  right of the last bar → extrapolated by `barSec`; left of the first loaded bar → null (it waits for history). */
export function tvcLogicalOf(bars: ReadonlyArray<TvcBar>, t: number, barSec: number): number | null {
  const n = bars.length;
  if (!n || !fin(t)) return null;
  if (t < bars[0].t) return null;
  const last = bars[n - 1];
  if (t >= last.t) {
    if (t === last.t) return n - 1;
    return fin(barSec) && barSec > 0 ? n - 1 + (t - last.t) / barSec : null;
  }
  let lo = 0, hi = n - 1;                                  // bars[lo].t <= t < bars[hi].t
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (bars[mid].t <= t) lo = mid; else hi = mid;
  }
  const a = bars[lo].t, b = bars[hi].t;
  return t === a ? lo : lo + (t - a) / (b - a);
}

/** The inverse: a logical position → a time on the `t` scale; < 0 or nothing loaded → null. */
export function tvcTimeOfLogical(bars: ReadonlyArray<TvcBar>, logical: number, barSec: number): number | null {
  const n = bars.length;
  if (!n || !fin(logical) || logical < 0) return null;
  if (logical >= n - 1) {
    const extra = logical - (n - 1);
    if (extra === 0) return bars[n - 1].t;
    return fin(barSec) && barSec > 0 ? bars[n - 1].t + extra * barSec : null;
  }
  const i = Math.floor(logical);
  const f = logical - i;
  return f === 0 ? bars[i].t : bars[i].t + f * (bars[i + 1].t - bars[i].t);
}

/** Is the pointer (x, y, pixels) within TVC_HIT_PX of the drawing? An hline anywhere along x; a trend line as a segment. */
export function tvcHit(d: TvcDrawing, x: number, y: number, toX: (t: number) => number | null, toY: (p: number) => number | null): boolean {
  if (!fin(x) || !fin(y)) return false;
  if (d.kind === 'hline') {
    const py = toY(d.p);
    return fin(py) && Math.abs(y - py) <= TVC_HIT_PX;
  }
  const ax = toX(d.a.t), ay = toY(d.a.p), bx = toX(d.b.t), by = toY(d.b.p);
  if (!fin(ax) || !fin(ay) || !fin(bx) || !fin(by)) return false;
  const dx = bx - ax, dy = by - ay;
  const len2 = dx * dx + dy * dy;
  const u = len2 === 0 ? 0 : Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / len2));
  const qx = ax + u * dx, qy = ay + u * dy;
  return Math.hypot(x - qx, y - qy) <= TVC_HIT_PX;
}

/** The split date a basis names: "" (no split) sorts before every date; a malformed key → null (unknown). */
function basisDate(b: string | null): string | null {
  if (b == null) return null;
  if (b === '') return '';
  return ISO_RE.test(b) ? b.slice(0, 10) : null;
}

/** True ONLY when both sides are known and the served split is LATER than the stored one — a split was applied after
 *  the lines were drawn. Unknown on either side, the same split, or an OLDER served one (aged out of the 2-year
 *  answer) → false. */
export function tvcDrawStale(stored: string | null, served: string | null): boolean {
  const a = basisDate(stored), b = basisDate(served);
  if (a == null || b == null) return false;
  return b > a;
}

/** The later KNOWN basis of the two (a null side gives way to the other). */
function laterKnown(stored: string | null, served: string | null): string | null {
  const a = basisDate(stored), b = basisDate(served);
  if (b == null) return a == null ? (stored ?? served) : stored;
  if (a == null) return served;
  return b >= a ? served : stored;
}

/** Add one drawing. Stale → a NEW set on the served basis holding only `d`; else the set + `d` (the newest
 *  TVC_DRAW_PER_SYM_MAX kept), its basis = the later known one. */
export function tvcAddDrawing(s: TvcDrawSet, d: TvcDrawing, served: string | null): TvcDrawSet {
  if (tvcDrawStale(s.basis, served)) return { basis: served, items: [d] };
  const items = s.items.filter((i) => i.id !== d.id).concat([d]).slice(-TVC_DRAW_PER_SYM_MAX);
  return { basis: laterKnown(s.basis, served), items };
}

export function tvcRemoveDrawing(s: TvcDrawSet, id: string): TvcDrawSet {
  return { basis: s.basis, items: s.items.filter((i) => i.id !== id) };
}

export function tvcClearDrawings(served: string | null): TvcDrawSet {
  return { basis: served, items: [] };
}

/** What is drawn: stale → nothing (the toolbar says so and offers Clear), else every item. */
export function tvcDrawShown(s: TvcDrawSet, served: string | null): TvcDrawing[] {
  return tvcDrawStale(s.basis, served) ? [] : s.items;
}

function cleanPoint(raw: unknown): TvcPoint | null {
  if (!raw || typeof raw !== 'object') return null;
  const q = raw as Record<string, unknown>;
  return fin(q.t) && fin(q.p) ? { t: q.t, p: q.p } : null;
}

function cleanDrawing(raw: unknown): TvcDrawing | null {
  if (!raw || typeof raw !== 'object') return null;
  const q = raw as Record<string, unknown>;
  if (typeof q.id !== 'string' || !q.id) return null;
  const color = typeof q.color === 'string' && COLOR_RE.test(q.color) ? q.color : TVC_DRAW_COLOR;
  if (q.kind === 'hline') return fin(q.p) ? { id: q.id, kind: 'hline', p: q.p, color } : null;
  if (q.kind === 'trend') {
    const a = cleanPoint(q.a), b = cleanPoint(q.b);
    return a && b ? { id: q.id, kind: 'trend', a, b, color } : null;
  }
  return null;
}

/** Stored JSON → a clean set; junk → an empty set on an unknown basis. Bad items dropped, ids unique, newest
 *  TVC_DRAW_PER_SYM_MAX kept. */
export function tvcCleanDrawSet(raw: unknown): TvcDrawSet {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return { basis: null, items: [] };
  const q = raw as Record<string, unknown>;
  const basis = typeof q.basis === 'string' ? q.basis : null;
  const seen = new Set<string>();
  const items: TvcDrawing[] = [];
  for (const r of Array.isArray(q.items) ? q.items : []) {
    const d = cleanDrawing(r);
    if (!d || seen.has(d.id)) continue;
    seen.add(d.id);
    items.push(d);
  }
  return { basis, items: items.slice(-TVC_DRAW_PER_SYM_MAX) };
}
