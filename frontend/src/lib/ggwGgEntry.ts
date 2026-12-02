/* 🎯 ggwGgEntry — GG's own entry on every 👀 Watch card: the served row block parser and the served chart-line cleaner
 * (2026-12-02, spec ggentry rev 2 §3.6, WP fe-face).
 *
 * Ajay 2026-12-02 (a screenshot of the STEM Watch card): "Like stem for example looks really good  to enter but pull
 * back is what GG rules say.. Show me GG based entry atleast  So I stay away".
 *
 * The backend (chart_maps/gajjala_watch/gg_entry.py) reads the 🚩 board's STORED read and serves, per Watch row, the
 * block `gg_entry` (face word, fold rows, note, items) and appends its trigger / stop lines to every frame's
 * `tile.lines`. This module only PARSES what is served: every word is the server's, every price is the server's float
 * and the server's print. It types no word about a stock, computes no price, and names no chart tone of its own (the
 * tones ride through as served strings). It imports nothing from gajjalaWatch.ts (that module imports this one — no
 * cycle). Display only; no alert, order or sort reads it. UNMEASURED. */
import type { CmLine } from './chartMaps';

/** One carded setup of the served block (backend gg_entry §3.4 `items[]`) — every key as served. */
export type GgwGgEntryItem = {
  setup: string; label: string; glyph: string; state: string; state_text: string | null;
  broke: boolean; entry: boolean; pullback: boolean; drawn: boolean; trigger: number; trigger_text: string;
  stop: number | null; stop_text: string | null; plan: string;
};
/** The served row block (backend gg_entry §3.4, without `lines` — those ride in the frame tiles). */
export type GgwGgEntry = {
  state: string; tone: string; side: string | null; text: string; title: string | null;
  rows: string[]; note: string | null; as_of: string | null; stale: boolean; items: GgwGgEntryItem[];
};

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const str = (v: unknown): string | null => (typeof v === 'string' && v.trim() ? v : null);
const pos = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v) && v > 0;

function parseItem(v: unknown): GgwGgEntryItem | null {
  if (!isObj(v)) return null;
  const setup = str(v.setup);
  const triggerText = str(v.trigger_text);
  if (!setup || !pos(v.trigger) || !triggerText) return null;
  const stop = pos(v.stop) ? v.stop : null;
  return {
    setup,
    label: str(v.label) ?? setup,
    glyph: str(v.glyph) ?? '',
    state: str(v.state) ?? '',
    state_text: str(v.state_text),
    broke: v.broke === true,
    entry: v.entry === true,
    pullback: v.pullback === true,
    drawn: v.drawn === true,
    trigger: v.trigger,
    trigger_text: triggerText,
    stop,
    stop_text: stop != null ? str(v.stop_text) : null,
    plan: str(v.plan) ?? '',
  };
}

/** The served block, or null unless it is an object with a non-empty string `text` (junk / an older server → null). */
export function parseGgwGgEntry(v: unknown): GgwGgEntry | null {
  if (!isObj(v)) return null;
  const text = str(v.text);
  if (!text) return null;
  return {
    state: str(v.state) ?? '',
    tone: str(v.tone) ?? '',
    side: str(v.side),
    text,
    title: str(v.title),
    rows: (Array.isArray(v.rows) ? v.rows : []).filter((x: unknown): x is string => str(x) != null),
    note: str(v.note),
    as_of: str(v.as_of),
    stale: v.stale === true,
    items: (Array.isArray(v.items) ? v.items : []).map(parseItem)
      .filter((x: GgwGgEntryItem | null): x is GgwGgEntryItem => !!x),
  };
}

/** A frame tile's served `lines`, kept AS SERVED (every key, `ctx` / `src` / `setup` / `kind` included) when the entry is
 *  an object with a finite price above zero (never a bool or a string), a string label and a string tone. Anything else
 *  is dropped; a non-array is []. */
export function ggwCleanLines(v: unknown): CmLine[] {
  if (!Array.isArray(v)) return [];
  return v.filter((l: unknown): l is CmLine => isObj(l) && pos(l.price)
    && typeof l.label === 'string' && typeof l.tone === 'string');
}
