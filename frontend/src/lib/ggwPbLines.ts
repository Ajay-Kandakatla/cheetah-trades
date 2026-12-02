/* 📍 ggwPbLines — Pullback lines on 👀 Watch, ⤢ and 🚩 cards: the served block / toggle parsers, the browser choice and
 * the ONE line filter (2026-12-02, spec pblines rev 5 §3.4, WP fe-core).
 *
 * Ajay 2026-12-02: "Can you add a new logic to add good potential entry lines on these watch lists.. Like after pull
 * backs like now line vs Better entries based on the AMD or ICT type of logic please".
 *
 * 🔴 Outside Gajjala's playbook. Display only. UNMEASURED. The backend (chart_maps/gajjala_watch/pb_lines.py) serves,
 * per Watch row / 🚩 card, the block `pb_lines` ({rows, title, as_of}) and appends its dashed lines (`src` "pb", tone
 * `alt_entry`, always `ctx`) to the drawn tiles. This module only PARSES what is served and HIDES those lines when the
 * ▾ 📍 box is unticked: it types no word about a stock, computes no price, and does no arithmetic. The filter keys on
 * `src`, never on the tone. Separate from 🎯 GG's entry (ggwGgEntry.ts): its own src, tone and key. */
import type { CmLine } from './chartMaps';

/** This browser's choice (a NEW key; unique among the ggw.* / ggc.* / gg-* keys). */
export const GGW_PB_KEY = 'ggw.pblines';
/** His pick 2026-12-02: on by default. */
export const GGW_PB_DEFAULT_ON = true;
/** == backend pb_lines.SRC (GG's is "gg"). The toggle hides ONLY lines carrying this src. */
export const GGW_PB_SRC = 'pb';
/** == backend pb_lines.TONE, a CmLineTone member. */
export const GGW_PB_TONE = 'alt_entry' as const;

/** One served row: `kind` ("fvg" / "amd" as served) and the server's sentence, printed verbatim. */
export type GgwPbRow = { kind: string; text: string };
/** The served block without `lines` (those ride in the frame tiles). */
export type GgwPbLines = { rows: GgwPbRow[]; title: string | null; as_of: string | null };
/** The served ▾ checkbox words. */
export type GgwPbToggle = { label: string; title: string };

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const str = (v: unknown): string | null => (typeof v === 'string' && v.trim() ? v : null);

function parseRow(v: unknown): GgwPbRow | null {
  if (!isObj(v)) return null;
  const text = str(v.text);
  if (!text) return null;
  return { kind: str(v.kind) ?? '', text };
}

/** The served block, or null unless an object with ≥1 row whose `text` is a non-empty string (bad rows dropped). */
export function parseGgwPbLines(raw: unknown): GgwPbLines | null {
  if (!isObj(raw)) return null;
  const rows = (Array.isArray(raw.rows) ? raw.rows : []).map(parseRow)
    .filter((r: GgwPbRow | null): r is GgwPbRow => !!r);
  if (!rows.length) return null;
  return { rows, title: str(raw.title), as_of: str(raw.as_of) };
}

/** The served checkbox words, or null unless `label` and `title` are non-empty strings. */
export function parseGgwPbToggle(raw: unknown): GgwPbToggle | null {
  if (!isObj(raw)) return null;
  const label = str(raw.label);
  const title = str(raw.title);
  if (!label || !title) return null;
  return { label, title };
}

/** '1' → on, '0' → off; absent / junk / an unreadable store → GGW_PB_DEFAULT_ON. */
export function readGgwPbLines(): boolean {
  try {
    const v = window.localStorage.getItem(GGW_PB_KEY);
    if (v === '1') return true;
    if (v === '0') return false;
    return GGW_PB_DEFAULT_ON;
  } catch {
    return GGW_PB_DEFAULT_ON;
  }
}

/** Stores '1' / '0' (this browser only). A private window keeps the choice for this visit only. */
export function saveGgwPbLines(on: boolean): void {
  try {
    window.localStorage.setItem(GGW_PB_KEY, on ? '1' : '0');
  } catch { /* private window: the choice lasts this visit */ }
}

/* The filtered copy per input tile [C10]: a `.map` body cannot hold a hook, and PatternChart's memo needs a stable tile,
 * so ggwPbShown(t, false) returns the SAME object for the same `t` on every call. Weak: a dropped tile frees its copy. */
const HIDDEN = new WeakMap<object, object>();

/** `on` → the SAME tile. Off with no `src === GGW_PB_SRC` line (or no `lines`) → the SAME tile. Else a copy without the
 *  📍 lines (every other line kept, same order, same objects), cached per input tile. Never mutates the input. */
export function ggwPbShown<T extends { lines?: CmLine[] }>(tile: T, on: boolean): T {
  if (on || !tile || !Array.isArray(tile.lines)) return tile;
  if (!tile.lines.some((l) => l?.src === GGW_PB_SRC)) return tile;
  const hit = HIDDEN.get(tile);
  if (hit) return hit as T;
  const copy: T = { ...tile, lines: tile.lines.filter((l) => l?.src !== GGW_PB_SRC) };
  HIDDEN.set(tile, copy);
  return copy;
}
