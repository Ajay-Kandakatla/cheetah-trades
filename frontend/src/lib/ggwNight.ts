/* 🌙 Overnight bars on 👀 Gajjala's Watch (2026-12-06, SPEC overnight §3.4, WP fe-watch-night).
 *
 * Ajay 2026-12-06: "Over night trading is enabled in US from tonight.. So Massive must be providing current date too for
 * us.." · "I am talking about Gajjala's watch list" · "fix those bugs..".
 *
 * The server builds everything (backend chart_maps/gajjala_watch/night.py → the Watch GET's `night` board block, each
 * row's `night` chip, `info.night_text`, and `night_opens_sec` while the night window is closed). The night bars ride in
 * the served frame blocks (bars with `s: "night"`, an axis shade of kind "night"). This module only PARSES the two
 * blocks and picks the board's next GET time — every word is served, no price, % or minute is computed here.
 * Display only: the night bars ring nothing, seat nothing and feed no rule. UNMEASURED.
 *
 * It imports nothing from gajjalaWatch.ts (structural parameter types) — no import cycle. */

/** A bar's `s` and the axis shade `kind` the server stamps on an overnight bar (== backend night.NIGHT_FLAG). */
export const GGW_NIGHT_FLAG = 'night';

/** The served row chip (backend night.row_block). `text` / `title` are printed verbatim; `price` / `pct` are kept for
 *  tests and never re-derived. */
export type GgwNightRow = {
  state: 'ok' | 'scale' | 'stale'; text: string; title: string; price: number | null; pct: number | null;
  as_of_et: string | null;
};
/** The served board block (backend night.board_block). `refresh_sec` = the night cadence (the board's own stays 0). */
export type GgwNightBoard = {
  state: 'ok' | 'reading' | 'stale'; refresh_sec: number; text: string; title: string | null; trade_date: string | null;
};

const ROW_STATES: ReadonlyArray<GgwNightRow['state']> = ['ok', 'scale', 'stale'];
const BOARD_STATES: ReadonlyArray<GgwNightBoard['state']> = ['ok', 'reading', 'stale'];

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const str = (v: unknown): string | null => (typeof v === 'string' && v.trim() ? v : null);
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const pos = (v: unknown): number | null => { const n = num(v); return n != null && n > 0 ? n : null; };

/** The served row chip; junk, an unknown state or no text → null (no chip). */
export function parseNightRow(v: unknown): GgwNightRow | null {
  if (!isObj(v)) return null;
  const state = v.state as GgwNightRow['state'];
  const text = str(v.text);
  if (!ROW_STATES.includes(state) || !text) return null;
  return { state, text, title: str(v.title) ?? '', price: num(v.price), pct: num(v.pct), as_of_et: str(v.as_of_et) };
}

/** The served board block; junk, an unknown state, no text or a `refresh_sec` that is not a positive number → null. */
export function parseNightBoard(v: unknown): GgwNightBoard | null {
  if (!isObj(v)) return null;
  const state = v.state as GgwNightBoard['state'];
  const text = str(v.text);
  const refresh = pos(v.refresh_sec);
  if (!BOARD_STATES.includes(state) || !text || refresh == null) return null;
  return { state, refresh_sec: refresh, text, title: str(v.title), trade_date: str(v.trade_date) };
}

/** The board's minute chain cadence: the served `refresh_sec` in window, the served night cadence at night, 0 else. */
export function ggwCadenceSec(b: { refresh_sec: number; night?: GgwNightBoard | null }): number {
  return b.refresh_sec > 0 ? b.refresh_sec : (b.night?.refresh_sec ?? 0);
}

/** [C1] Out of window: the ONE re-GET at the SOONER of the served next pass window and the served night open. Each
 *  input counts only as a positive finite number; neither → null (no re-GET). */
export function ggwNextGetSec(b: { next_window_sec?: number | null; night_opens_sec?: number | null }): number | null {
  const c = [pos(b.next_window_sec), pos(b.night_opens_sec)].filter((x): x is number => x != null);
  return c.length ? Math.min(...c) : null;
}
