/* 📖 depthLean — the served "Book lean" strip of the IBKR order book panel: parser + bar geometry (2026-12-08, spec
 * booklean rev 2 §3.5, WP fe-lean).
 *
 * Ajay 2026-12-08 ~14:50 ET: "reg the order flow can you implement a bullish vs bearish signal realtime sec on sec
 * calculation based on ask vs spread."
 *
 * 🔴 OUTSIDE Gajjala's playbook (rule T2 "I don't use level2 at all"). DISPLAY ONLY: never an alert, gate, push, sort,
 * size or verdict. UNMEASURED. Nothing stored.
 *
 * Every word, every side and every reason is SERVED by backend/orderflow/depth.py (`book_lean`). This file decides
 * nothing: a slot's KIND comes from its served mark only; the bar height is geometry (how far the served lean sits
 * from the mid of the spread, in percent of the strip height, rounded to 2 dp). Pure: imports nothing from the app,
 * no fetch, no timer, no storage. Junk in → null (the block is not drawn) or a `gap` slot; it never throws. */

export const BOOK_LEAN_SIDES = ['buy', 'sell', 'even'] as const;
export type BookLeanSide = (typeof BOOK_LEAN_SIDES)[number];
export type DepthLeanCell = { lean: number | null; mark: string };
export type DepthLeanNow = {
  t: number | null; as_of_et: string | null; bid: number | null; ask: number | null;
  bid_size: number | null; ask_size: number | null; micro: number | null; lean: number | null; pct: number | null;
  side: BookLeanSide | null; why: string | null; text: string | null; detail: string | null; title: string | null;
};
export type DepthBookLean = {
  label: string | null; tag: string | null; step_s: number | null; span_s: number | null;
  now: DepthLeanNow; cells: DepthLeanCell[]; whys: Record<string, string>; what: string | null; honesty: string | null;
};
/** pct = 0..50 of the strip height (from the mid line toward the ask or the bid), 2 dp. */
export type DepthLeanBar = { kind: 'up' | 'down' | 'even' | 'blank' | 'gap'; pct: number };

const GAP = 'gap';

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === 'object' && v !== null && !Array.isArray(v);
const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const num = (v: unknown): number | null => (fin(v) ? v : null);
const str = (v: unknown): string | null => (typeof v === 'string' && v.trim() !== '' ? v : null);
const own = (o: object, k: string): boolean => Object.prototype.hasOwnProperty.call(o, k);
const isSide = (v: unknown): v is BookLeanSide => typeof v === 'string' && (BOOK_LEAN_SIDES as readonly string[]).includes(v);
const unit = (v: unknown): number | null => (fin(v) && v >= 0 && v <= 1 ? v : null);

function parseNow(o: Obj): DepthLeanNow {
  return {
    t: num(o.t), as_of_et: str(o.as_of_et), bid: num(o.bid), ask: num(o.ask),
    bid_size: num(o.bid_size), ask_size: num(o.ask_size), micro: num(o.micro), lean: num(o.lean), pct: num(o.pct),
    side: isSide(o.side) ? o.side : null, why: str(o.why), text: str(o.text), detail: str(o.detail), title: str(o.title),
  };
}

function parseWhys(raw: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  if (!isObj(raw)) return out;
  for (const [k, v] of Object.entries(raw)) {
    const s = str(v);
    if (s) out[k] = s;
  }
  return out;
}

/** The served `book_lean`, or null unless it is an object with `lean` and `mark` arrays of the SAME length (≥ 1) and
 *  an object `now`. Per slot: the mark is the served string (non-string / empty → gap); a side mark keeps its lean
 *  only when it is a finite number in [0, 1], else the slot becomes a gap; any other mark carries no lean. */
export function parseDepthLean(raw: unknown): DepthBookLean | null {
  if (!isObj(raw) || !Array.isArray(raw.lean) || !Array.isArray(raw.mark) || !isObj(raw.now)) return null;
  const leans = raw.lean;
  const marks = raw.mark;
  if (!leans.length || leans.length !== marks.length) return null;
  const cells: DepthLeanCell[] = marks.map((m, i) => {
    const mark = str(m) ?? GAP;
    if (!isSide(mark)) return { lean: null, mark };
    const v = unit(leans[i]);
    return v == null ? { lean: null, mark: GAP } : { lean: v, mark };
  });
  return {
    label: str(raw.label), tag: str(raw.tag), step_s: num(raw.step_s), span_s: num(raw.span_s),
    now: parseNow(raw.now), cells, whys: parseWhys(raw.whys), what: str(raw.what), honesty: str(raw.honesty),
  };
}

const KIND: Record<string, DepthLeanBar['kind']> = { buy: 'up', sell: 'down', even: 'even', gap: 'gap' };
const r2 = (v: number): number => Math.round(v * 100) / 100;
const clamp50 = (v: number): number => Math.min(50, Math.max(0, v));

/** The KIND from the served mark only (buy → up, sell → down, even → even, gap → gap, anything else → blank). The
 *  height is geometry from the served lean: up = (lean − 0.5)·100, down = (0.5 − lean)·100, clamped to 0..50, 2 dp;
 *  0 on junk. The number never decides the kind. */
export function depthLeanBar(cell: DepthLeanCell): DepthLeanBar {
  const mark = cell && typeof cell.mark === 'string' ? cell.mark : GAP;
  const kind: DepthLeanBar['kind'] = own(KIND, mark) ? KIND[mark] : 'blank';
  const lean = cell && fin(cell.lean) ? cell.lean : null;
  if (lean == null || (kind !== 'up' && kind !== 'down')) return { kind, pct: 0 };
  const raw = kind === 'up' ? (lean - 0.5) * 100 : (0.5 - lean) * 100;
  return { kind, pct: r2(clamp50(raw)) };
}

/** The served words for a blank / gap slot (by its mark); null for a valued slot or a reason the map does not hold. */
export function depthLeanWhy(cell: DepthLeanCell, whys: Record<string, string>): string | null {
  const kind = depthLeanBar(cell).kind;
  if (kind !== 'blank' && kind !== 'gap') return null;
  if (!isObj(whys) || !own(whys, cell.mark)) return null;
  return str(whys[cell.mark]);
}
