/* quoteExt — the two reads every ★ quote surface shares (2026-12-06).
 *
 * Ajay 2026-12-06: "Over night trading is enabled in US from tonight.. So
 * Massive must be providing current date too for us.." / "fix those bugs.."
 *
 * BUG 1: overnight the ★ quote path served `last_price 0.0` (Massive's empty
 * day bar) and the same ~652 for every name (a StockTwits page scrape), and
 * the rail / TickerPrice printed "$0.00". The backend now builds the quote
 * from the last trade and never serves a price <= 0; these helpers are the
 * frontend's own door so nothing on screen ever prints a zero either.
 *
 *   quotePrice(q)  → the price when `ok` and finite and > 0, else null.
 *   quoteExtTag(q) → '🌙 overnight' | 'after hours' | 'pre-market' | null,
 *                    from `_extended` + `_ext_type` (Overnight / PostMarket /
 *                    PreMarket — backend/sepa/quote_phase.py EXT_TYPES).
 */

export type QuoteLike = {
  ok?: boolean | null;
  last_price?: number | null;
  _extended?: boolean | null;
  _ext_type?: string | null;
} | null | undefined;

export type QuoteExtTag = '🌙 overnight' | 'after hours' | 'pre-market';

/** The quote's price when it is a real one: `ok`, finite and > 0. A 0, a
 *  negative, NaN, null / undefined or an `ok: false` miss → null. */
export function quotePrice(q: QuoteLike): number | null {
  if (!q || q.ok === false) return null;
  const px = q.last_price;
  if (typeof px !== 'number' || !Number.isFinite(px) || px <= 0) return null;
  return px;
}

const EXT_TAGS: Record<string, QuoteExtTag> = {
  Overnight:  '🌙 overnight',
  PostMarket: 'after hours',
  PreMarket:  'pre-market',
};

/** The session tag of an extended-hours print, or null for a regular one.
 *  An unknown / legacy word with `_extended` true reads '🌙 overnight' only
 *  when it says "overnight", else 'after hours'. */
export function quoteExtTag(q: QuoteLike): QuoteExtTag | null {
  if (!q || q._extended !== true) return null;
  const word = typeof q._ext_type === 'string' ? q._ext_type.trim() : '';
  if (Object.prototype.hasOwnProperty.call(EXT_TAGS, word)) return EXT_TAGS[word];
  return /overnight/i.test(word) ? '🌙 overnight' : 'after hours';
}
