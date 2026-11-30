/* 🆕 New potentials strip on 👀 Gajjala's Watch (2026-11-30, SPEC loudmac REV 2 §3.5, WP-2).
 *
 * Ajay 2026-11-30: "Add mac notifications for me on the Bull and Kiss and fly for new intraday entries.. Like Vesi for
 * example.. I need special attention on such stocks... But the timing is very short for such stocks" · "I think you are
 * already adding a new tag for new potential in watch right ?" · "I might be missing them focused on my list already".
 *
 * The server builds the block (backend chart_maps/gajjala_watch/newpot.py → the Watch GET's `newpot`): this session's 🧠 of
 * his three setups that rang and are still a potential, or whose A+ broke a few minutes ago. 🎯 only when the A+ alert
 * rang (`aplus_rang === true`). His ✓ POSTs ggwNewPotSeenPath with ggwNewPotSeenBody (the chip's broke_et); the server
 * hides only that (name, broke_et) pair — the board hides the chip at once by the same HIDE KEY (fold | broke clock), so
 * the 🎯 chip of the same name shows again.
 * Every word is served; this module types none. Display only — UNMEASURED. */
import { GGW_PATH } from './gajjalaWatch';
import { ggwFold } from './ggWatchList';

export type GgwNewPotItem = {
  symbol: string; setup: string | null; emoji: string | null; label: string | null; state: string | null;
  /** true = the A+ alert rang (🎯) · false = it broke, no alert rang · null = unknown / not broke-related. */
  aplus_rang: boolean | null;
  trigger: number | null; stop: number | null; rang_et: string | null;
  /** "HH:MM" of the A+ break, else null (a live potential). */
  broke_et: string | null;
  text: string; url: string | null;
};
export type GgwNewPot = {
  state: string; items: GgwNewPotItem[]; text: string | null;
  lead: string | null; seen_label: string | null; seen_title: string | null;
};
export type GgwNewPotSeen = { state: string; symbol: string | null; text: string | null };

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const str = (v: unknown): string | null => (typeof v === 'string' && v.trim() ? v : null);
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const tri = (v: unknown): boolean | null => (v === true ? true : v === false ? false : null);

function parseItem(v: unknown): GgwNewPotItem | null {
  if (!isObj(v)) return null;
  const symbol = str(v.symbol);
  const text = str(v.text);
  if (!symbol || !text) return null;
  return {
    symbol, setup: str(v.setup), emoji: str(v.emoji), label: str(v.label), state: str(v.state),
    aplus_rang: tri(v.aplus_rang), trigger: num(v.trigger), stop: num(v.stop), rang_et: str(v.rang_et),
    broke_et: str(v.broke_et), text, url: str(v.url),
  };
}

/** The served `newpot` block; junk (not an object, no state) → null. Items without a symbol / text are dropped. */
export function parseGgwNewPot(raw: unknown): GgwNewPot | null {
  if (!isObj(raw) || !str(raw.state)) return null;
  const items = (Array.isArray(raw.items) ? raw.items : []).map(parseItem)
    .filter((i: GgwNewPotItem | null): i is GgwNewPotItem => !!i);
  return {
    state: raw.state as string, items, text: str(raw.text), lead: str(raw.lead),
    seen_label: str(raw.seen_label), seen_title: str(raw.seen_title),
  };
}

/** His ✓ route (== backend constants.API_NEWPOT_SEEN_PATH = API_PATH + "/new/{symbol}/seen"). POST only, owner. */
export function ggwNewPotSeenPath(sym: string): string {
  return `${GGW_PATH}/new/${encodeURIComponent(String(sym).trim())}/seen`;
}

/** His ✓ body (review fix 2026-11-30): the chip's own identity — its `broke_et` (null while live). The server hides only
 *  this (name, broke_et) pair, so a ✓ tapped on a chip still showing live never hides the 🎯 chip of a break that landed
 *  in the same minute. == backend newpot.seen / api.py `raw["broke_et"]`. */
export function ggwNewPotSeenBody(item: Pick<GgwNewPotItem, 'broke_et'>): string {
  return JSON.stringify({ broke_et: item.broke_et ?? null });
}

/** The board's hide key [C7]: the 🧠 chip and the later 🎯 chip of the same name differ, so a ✓ on the 🧠 never hides
 *  the break that comes after it. */
export function ggwNewPotHideKey(item: Pick<GgwNewPotItem, 'symbol' | 'broke_et'>): string {
  return `${ggwFold(item.symbol)}|${item.broke_et ?? ''}`;
}

/** The chips still shown (served order), minus the ones he ✓'d in this view. */
export function ggwNewPotShown(block: GgwNewPot | null | undefined, hidden: ReadonlySet<string>): GgwNewPotItem[] {
  if (!block || block.state !== 'ok') return [];
  return block.items.filter((i) => !hidden.has(ggwNewPotHideKey(i)));
}

/** Does GgwNewPotStrip draw anything? (unreadable → its served line; ok → at least one chip not ✓'d). The board keys its
 *  grid re-measure on it (review fix 2026-11-30: the last ✓ closes the strip above the head). */
export function ggwNewPotVisible(block: GgwNewPot | null | undefined, hidden: ReadonlySet<string>): boolean {
  if (!block) return false;
  if (block.state === 'unreadable') return !!block.text;
  return ggwNewPotShown(block, hidden).length > 0;
}

/** The served row of this name on the board (fold equality — BRK.B == BRK-B), else null. */
export function ggwNewPotSeated<R extends { symbol: string }>(rows: ReadonlyArray<R>, sym: string): R | null {
  const k = ggwFold(sym);
  return rows.find((r) => ggwFold(r.symbol) === k) ?? null;
}

/** The ✓ answer; junk → null. */
export function parseGgwNewPotSeen(raw: unknown): GgwNewPotSeen | null {
  if (!isObj(raw) || !str(raw.state)) return null;
  return { state: raw.state as string, symbol: str(raw.symbol), text: str(raw.text) };
}
