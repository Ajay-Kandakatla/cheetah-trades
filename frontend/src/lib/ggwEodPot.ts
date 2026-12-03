/* 🌙 EOD potentials on 👀 Gajjala's Watch (2026-12-02, SPEC eodpot REV 2 §3.5, WP fe-lib).
 *
 * Ajay 2026-12-02: "Can you add a tag or make the potentials to watch list EOD automatically.. Use this space".
 *
 * The server builds the block (backend chart_maps/gajjala_watch/eodpot.board_block → the Watch GET's `eodpot`) and each
 * row's chip (eodpot.tag_block → `row.eodpot`): the last session's 🧠 potentials, a MARK for the next session only. It
 * adds no name to the Watch (the 🌆 end-of-session seats do). Every word is served; this module types none. Seat lookup
 * reuses ggwNewPotSeated (lib/ggwNewPot.ts). Display only — UNMEASURED. */

export type GgwEodPotItem = {
  symbol: string; setup: string | null; emoji: string | null; label: string | null;
  kind: string | null; live: boolean;
  /** printed by the server only for a trigger-armed potential with a usable plan; null otherwise (level-free card). */
  trigger: number | null; stop: number | null; at_et: string | null;
  text: string; url: string | null;
};
export type GgwEodPot = {
  state: string; base: string | null; lead: string | null; title: string | null;
  n: number | null; items: GgwEodPotItem[]; text: string | null; skipped_text: string | null;
};
export type GgwEodPotTag = { text: string; title: string | null; live: boolean };

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const str = (v: unknown): string | null => (typeof v === 'string' && v.trim() ? v : null);
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);

function parseItem(v: unknown): GgwEodPotItem | null {
  if (!isObj(v)) return null;
  const symbol = str(v.symbol);
  const text = str(v.text);
  if (!symbol || !text) return null;
  return {
    symbol, setup: str(v.setup), emoji: str(v.emoji), label: str(v.label), kind: str(v.kind), live: v.live === true,
    trigger: num(v.trigger), stop: num(v.stop), at_et: str(v.at_et), text, url: str(v.url),
  };
}

/** The served `eodpot` block; junk (not an object, no state) → null. Items without a symbol / text are dropped. */
export function parseGgwEodPot(raw: unknown): GgwEodPot | null {
  if (!isObj(raw) || !str(raw.state)) return null;
  const items = (Array.isArray(raw.items) ? raw.items : []).map(parseItem)
    .filter((i: GgwEodPotItem | null): i is GgwEodPotItem => !!i);
  return {
    state: raw.state as string, base: str(raw.base), lead: str(raw.lead), title: str(raw.title), n: num(raw.n),
    items, text: str(raw.text), skipped_text: str(raw.skipped_text),
  };
}

/** The served row chip `{text, title, live}`; no text (or junk) → null. */
export function parseGgwEodPotTag(raw: unknown): GgwEodPotTag | null {
  if (!isObj(raw)) return null;
  const text = str(raw.text);
  if (!text) return null;
  return { text, title: str(raw.title), live: raw.live === true };
}

/** The cards drawn (served order): state "ok" → its items; anything else → none. */
export function ggwEodPotShown(block: GgwEodPot | null | undefined): GgwEodPotItem[] {
  if (!block || block.state !== 'ok') return [];
  return block.items;
}

/** Does GgwEodPotStrip draw anything? ≥1 shown card. An unreadable block draws no strip (its line is ggwEodPotWarn). */
export function ggwEodPotVisible(block: GgwEodPot | null | undefined): boolean {
  return ggwEodPotShown(block).length > 0;
}

/** 🌙 The board's one fault line: the served `eodpot.text` when the block could not be read; null else. */
export function ggwEodPotWarn(b: { eodpot?: GgwEodPot | null } | null | undefined): string | null {
  const e = b?.eodpot;
  return e && e.state === 'unreadable' && e.text ? e.text : null;
}
