/* 📰 newsOvernightChip — pure parsers for the overnight-news chip (2026-12-20, spec news_track §3.4).
 *
 * Ajay 2026-12-20: "During our scan for all stocks use this new results to have a bullish or bearish sentiment and also
 * maintaing a track record... of if the reaction is actual winrate"
 *
 * Backend: backend/chart_maps/news_overnight_chip.py — chip_block() builds one block per labelled name of the view's
 * default session; the SAME block reaches a Chart Maps tile as `tile.news_overnight` (prop-fed) and a SEPA card through
 * GET /chart-maps/news/overnight/chips (`by_symbol`, symbol-fed). The SERVER writes the face text and the hover lines;
 * this file only checks shapes, so an object, a list or a hostile href never reaches the DOM. Types no number and no
 * threshold: the re-ask interval is the served `refresh_sec`. UNMEASURED, display only — gates nothing.
 *
 * Imports nothing from chartMaps.ts. */

export const NOC_PATH = '/chart-maps/news/overnight/chips';
/** The only href a chip may navigate to: an in-app Chart Maps URL (the Overnight view on the chip's session). */
export const NOC_HREF_PREFIX = '/chart-maps?';

export type NocSide = 'bullish' | 'bearish' | 'no_read';
export type NocChip = { side: NocSide; text: string; title: string; href: string | null };

const SIDES: ReadonlySet<string> = new Set<NocSide>(['bullish', 'bearish', 'no_read']);

const isObj = (v: unknown): v is Record<string, unknown> =>
  v != null && typeof v === 'object' && !Array.isArray(v);

/** One served chip block → a chip, or null (unknown side, blank / non-string text, not an object). An href that is not
 *  an in-app Chart Maps URL is dropped (the chip is kept and navigates nowhere). */
export function parseNocChip(v: unknown): NocChip | null {
  if (!isObj(v)) return null;
  const side = v.side;
  if (typeof side !== 'string' || !SIDES.has(side)) return null;
  const text = v.text;
  if (typeof text !== 'string' || text.trim() === '') return null;
  const title = typeof v.title === 'string' ? v.title : '';
  const href = typeof v.href === 'string' && v.href.startsWith(NOC_HREF_PREFIX) ? v.href : null;
  return { side: side as NocSide, text, title, href };
}

/** The /chips body → symbol-keyed chips (bad entries dropped) + the served re-ask interval in ms (null unless
 *  `refresh_sec` is a finite number above 0). */
export function parseNocMap(v: unknown): { map: Record<string, NocChip>; refreshMs: number | null } {
  const map: Record<string, NocChip> = {};
  if (!isObj(v)) return { map, refreshMs: null };
  const by = v.by_symbol;
  if (isObj(by)) {
    for (const [k, blk] of Object.entries(by)) {
      const key = k.trim().toUpperCase();
      if (!key) continue;
      const chip = parseNocChip(blk);
      if (chip) map[key] = chip;
    }
  }
  const rs = v.refresh_sec;
  const refreshMs = typeof rs === 'number' && Number.isFinite(rs) && rs > 0 ? rs * 1000 : null;
  return { map, refreshMs };
}
