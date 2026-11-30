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
 * no section key, no word about a stock, no threshold. Display only — nothing alerts, gates or pushes on the order. */
import { ggwSymbolPath, type GgwBoard, type GgwRow } from './gajjalaWatch';

/** ⬆ the control words (structural glyph + control word — the GGW_DRAWER precedent; no word about a stock). */
export const GGW_MOVE_TOP = { glyph: '⬆', title: 'Move to top' } as const;
/** The button's aria-label. */
export function ggwMoveTopLabel(sym: string): string { return `Move ${sym} to top`; }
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

/** ⬆ only on HIS rows (`row.auto == null` — every machine row carries `auto`) that are not the first of his SHOWN rows.
 *  `shown` = the tiles on screen now (pick + phone folds applied); a row not in `shown` → false [C6]. */
export function ggwCanMoveTop(row: GgwRow, shown: ReadonlyArray<GgwRow>): boolean {
  if (!row || row.auto != null) return false;
  if (!shown.some((r) => r.symbol === row.symbol)) return false;
  const first = shown.find((r) => r.auto == null);
  return !!first && first.symbol !== row.symbol;
}

/** `syms` moved, in tap order (the last ends first), to the index of the first of his rows; a name that is not one of his
 *  rows is skipped; SAME object when nothing moves; never mutates. Rows keep every field (org, added_at included). */
export function ggwMoveTop(b: GgwBoard, syms: ReadonlyArray<string>): GgwBoard {
  if (!b || !syms.length) return b;
  let rows: GgwRow[] | null = null;
  for (const sym of syms) {
    const cur: GgwRow[] = rows ?? b.rows;
    const at = cur.findIndex((r) => r.symbol === sym);
    if (at < 0 || cur[at].auto != null) continue;
    const head = cur.findIndex((r) => r.auto == null);
    if (head < 0 || at === head) continue;
    const next: GgwRow[] = cur.slice();
    const [row] = next.splice(at, 1);
    next.splice(head, 0, row);
    rows = next;
  }
  if (!rows || rows.every((r, i) => r === b.rows[i])) return b;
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
