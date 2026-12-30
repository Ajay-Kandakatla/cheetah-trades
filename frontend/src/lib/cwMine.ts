/* 👀 Watch List: "Ajay's Watch List", the section of the names he added himself (2026-12-29, watch_mine spec §3.3).
 *
 * Ajay 2026-12-29: "I need to have a Ajays watch list with removable button when I do the watch plus button please.."
 *
 * Two reads feed it. The owner store (lib/ggWatchList) says WHICH names are on the list; GET /chart-maps/common-watch/mine
 * says in what ORDER (the old board's newest first), when each was added, and every word. Pure: no request here. */
import { ggwFold } from './ggWatchList';

export const CW_MINE_PATH = '/chart-maps/common-watch/mine';
/** The list-only remove: DELETE on this path takes the name off his list and tells the scanner nothing. */
export function cwMineRemovePath(sym: string): string {
  return `${CW_MINE_PATH}/${encodeURIComponent(sym.trim())}`;
}
/** == backend common_watch.mine.TITLE (contract pin), so the header is there before any answer and never changes. */
export const CW_MINE_TITLE = "Ajay's Watch List";
/** '0' = closed; anything else = open, the default. */
export const CW_MINE_OPEN_KEY = 'cw.mineOpen';
/** Held until his list-model choice (2026-12-29); true = ➕ on this page's cards and rows. */
export const CW_PLUS_ON = false;
export const CW_MINE_WORDS = { loading: 'Reading your watch list…', readFailed: 'Your watch list could not be read.' } as const;
/** What ✕ does, on its title and aria-label. */
export const CW_MINE_REMOVE_TITLE = 'Take {sym} off your list only';

export type CwMineRow = { symbol: string; added_at: string | null };
export type CwMine = {
  title: string; count: number; max: number | null; rows: CwMineRow[];
  words: { empty: string; remove_label: string; remove_title: string; chart_label: string; info: string[] };
};

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const str = (v: unknown): string | null => (typeof v === 'string' && v.trim() ? v : null);
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);

/** The served list, or null for anything that is not a good answer (owner only, off, error, junk). */
export function parseCwMine(raw: unknown): CwMine | null {
  if (!isObj(raw) || raw.state !== 'ok' || !Array.isArray(raw.rows)) return null;
  const title = str(raw.title);
  if (!title) return null;
  const rows = raw.rows.filter(isObj).flatMap((r) => {
    const symbol = str(r.symbol)?.trim();
    return symbol ? [{ symbol, added_at: str(r.added_at) }] : [];
  });
  const w = isObj(raw.words) ? raw.words : {};
  return {
    title, count: num(raw.count) ?? rows.length, max: num(raw.max), rows,
    words: {
      empty: str(w.empty) ?? '', remove_label: str(w.remove_label) ?? '', remove_title: str(w.remove_title) ?? '',
      chart_label: str(w.chart_label) ?? '', info: Array.isArray(w.info) ? w.info.filter((x): x is string => !!str(x)) : [],
    },
  };
}

/** The rows to draw. The store decides who is on the list, the served rows decide the order: first the names the store has
 *  and the served rows lack (just added, so the latest is on top), then the served rows still on the list, as served. */
export function cwMineRows(served: ReadonlyArray<CwMineRow>, store: ReadonlyArray<string>): CwMineRow[] {
  const dated = new Set(served.map((r) => ggwFold(r.symbol)));
  const on = new Set(store.map(ggwFold));
  const fresh = store.filter((s) => !dated.has(ggwFold(s))).reverse().map((symbol) => ({ symbol, added_at: null }));
  return [...fresh, ...served.filter((r) => on.has(ggwFold(r.symbol)))];
}

export function readCwMineOpen(): boolean {
  try { return window.localStorage.getItem(CW_MINE_OPEN_KEY) !== '0'; } catch { return true; }
}
export function saveCwMineOpen(open: boolean): void {
  try { window.localStorage.setItem(CW_MINE_OPEN_KEY, open ? '1' : '0'); } catch { /* a private window keeps it for this visit */ }
}
