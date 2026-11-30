/* ⬆ Move to top on 👀 Gajjala's Watch (2026-11-29, spec ggwup §3.2 + §3.5 Variant B, WP fe).
 *
 * Ajay 2026-11-29: "Also in the watch list I want to have a custom sort like a Move Up button to move something to top".
 * His pick for how a ⬆ is kept (2026-11-29): Variant B — "Separate 'moved' mark".
 *
 * One tap on ⬆ puts one of HIS names first among his names. The server owns the order: POST ggwMoveTopPath(sym) writes
 * the name's OWN ⬆ mark (backend store.move_top → the list doc's `moved` map) and the next GET serves his names by the
 * newer of the ➕ time and the ⬆ mark (colls.top_stamps). His ➕ time (`added_at`, the tile's "👤 added …" word) and
 * `symbols` (the cap-18 age) are never written, so no browser's pick rules see a ⬆ as an add. This module holds the
 * control words, the route, the answer parser and the pure helpers of the board's optimistic move + snap-back. It types
 * no section key, no word about a stock, no threshold. Display only — nothing alerts, gates or pushes on the order.
 *
 * 2026-11-29 later — Ajay on AEHL (a 🤖-added row): "Where is the button to move up"; his pick "Make it mine, on top".
 * A ⬆ on a row the 🤖 added (`row.auto != null`) goes through the EXISTING ➕ add path (the board's write('POST', sym) to
 * ggwSymbolPath — the same store.add, cap-18 eviction unchanged): the name becomes one of his, first in 👤 Your names.
 * ggwMoveTopViaAdd says which path; ggwMoveTop also lifts such a row optimistically (with the group of his first row). */
import { ggwSymbolPath, type GgwBoard, type GgwRow } from './gajjalaWatch';

/** ⬆ the control words (structural glyph + control word — the GGW_DRAWER precedent; no word about a stock). */
export const GGW_MOVE_TOP = { glyph: '⬆', title: 'Move to top' } as const;
/** ⬆ the hover title on a row the 🤖 added — the tap adds it to his names (his words 2026-11-29: "Make it mine, on top"). */
export const GGW_MOVE_TOP_ADD_TITLE = 'Move to top — adds it to your names';
/** The button's aria-label. */
export function ggwMoveTopLabel(sym: string): string { return `Move ${sym} to top`; }
/** A row the 🤖 added (every machine row carries `auto`) → its ⬆ is the ➕ add path; his own row → the ⬆ route. */
export function ggwMoveTopViaAdd(row: GgwRow | null | undefined): boolean { return !!row && row.auto != null; }
/** The button's hover title: the add title on a 🤖 row, else GGW_MOVE_TOP.title. */
export function ggwMoveTopTitle(row: GgwRow): string { return ggwMoveTopViaAdd(row) ? GGW_MOVE_TOP_ADD_TITLE : GGW_MOVE_TOP.title; }
/** == backend constants.API_TOP_PATH = API_SYMBOL_PATH + "/top" — built ON ggwSymbolPath, never a second template [C8]. */
export function ggwMoveTopPath(sym: string): string { return `${ggwSymbolPath(sym)}/top`; }
/** The served states of a ⬆ answer (== backend store.STATES_TOP). */
export const GGW_MOVE_STATES = ['moved', 'absent', 'error'] as const;
export type GgwMoveAnswer = { state: string; text: string | null };

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const str = (v: unknown): string | null => (typeof v === 'string' && v.trim() ? v : null);

/** The ⬆ answer; junk (not an object, no state) → null. `text`: a non-empty string, else null. (The served `moved_at`
 *  is not read: the next GET serves the order, and nothing here keeps a ⬆ time.) */
export function parseGgwMoveAnswer(raw: unknown): GgwMoveAnswer | null {
  if (!isObj(raw)) return null;
  const state = str(raw.state);
  if (!state) return null;
  return { state, text: str(raw.text) };
}

/** ⬆ on every row the 🤖 added (`row.auto != null` — its ⬆ adds it, so it is never already first of his; PIN MOVED
 *  2026-11-29, his pick "Make it mine, on top"), and on HIS rows (`row.auto == null`) that are not the first of his SHOWN
 *  rows. `shown` = the tiles on screen now (pick + phone folds applied); his row not in `shown` → false [C6]. */
export function ggwCanMoveTop(row: GgwRow, shown: ReadonlyArray<GgwRow>): boolean {
  if (!row) return false;
  if (ggwMoveTopViaAdd(row)) return true;
  if (!shown.some((r) => r.symbol === row.symbol)) return false;
  const first = shown.find((r) => r.auto == null);
  return !!first && first.symbol !== row.symbol;
}

/** `syms` moved, in tap order (the last ends first), to the head of his rows (the first of his rows, or a name moved
 *  earlier in this call — whichever comes first; index 0 when none). His row keeps every field. A row the 🤖 added
 *  (the ➕ path) is lifted the same way, its `org.group` set to the group of his first row when there is one (so a phone
 *  draws it under his section header until the next GET serves it as his); a name not on the board is skipped; SAME
 *  object when nothing moves; never mutates. */
export function ggwMoveTop(b: GgwBoard, syms: ReadonlyArray<string>): GgwBoard {
  if (!b || !syms.length) return b;
  let rows: GgwRow[] | null = null;
  const done = new Set<string>();
  for (const sym of syms) {
    const cur: GgwRow[] = rows ?? b.rows;
    const at = cur.findIndex((r) => r.symbol === sym);
    if (at < 0) continue;
    const hisAt = cur.findIndex((r) => r.auto == null || done.has(r.symbol));
    const viaAdd = ggwMoveTopViaAdd(cur[at]);
    if (!viaAdd && hisAt < 0) continue;
    const head = hisAt < 0 ? 0 : hisAt;
    let row = cur[at];
    if (viaAdd) {
      const group = cur.find((r) => r.auto == null && r.org?.group)?.org?.group;
      if (group && row.org && row.org.group !== group) row = { ...row, org: { ...row.org, group } };
    }
    done.add(sym);
    if (at === head && row === cur[at]) continue;
    const next: GgwRow[] = cur.slice();
    next.splice(at, 1);
    next.splice(at < head ? head - 1 : head, 0, row);
    rows = next;
  }
  if (!rows || rows.every((r, i) => r === b.rows[i])) return b;
  return { ...b, rows };
}

/** `row` put back in place of the board's row of the same symbol (a refused ➕-path ⬆ gets its served row back). SAME
 *  object when that symbol is absent or the row is already that object. */
export function ggwPutRow(b: GgwBoard, row: GgwRow | null | undefined): GgwBoard {
  if (!b || !row) return b;
  const at = b.rows.findIndex((r) => r.symbol === row.symbol);
  if (at < 0 || b.rows[at] === row) return b;
  const rows = b.rows.slice();
  rows[at] = row;
  return { ...b, rows };
}

/** The rows put back in `order` (the last served order) — names not in `order` keep their relative place after. SAME
 *  object when the order already matches. */
export function ggwOrderLike(b: GgwBoard, order: ReadonlyArray<string>): GgwBoard {
  if (!b) return b;
  const at = new Map(order.map((s, i) => [s, i] as const));
  const known = b.rows.filter((r) => at.has(r.symbol)).sort((x, y) => at.get(x.symbol)! - at.get(y.symbol)!);
  const rows = [...known, ...b.rows.filter((r) => !at.has(r.symbol))];
  return rows.every((r, i) => r === b.rows[i]) ? b : { ...b, rows };
}
