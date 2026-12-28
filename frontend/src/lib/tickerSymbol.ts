/* Which served strings are a US ticker the SEPA detail page can open (2026-12-26, ticker links spec §3.1). Ajay: "Whenever I
 * see a ticker I need it to go to our details or ticker on SEPA please IN all these tabs." Everything else stays text: a
 * group, an index, an option, a futures code, a blank. Data is read as served: never trimmed or upper-cased first. */

/** The shape of lib/gajjalaWatch parseGgwPick, plus "has a letter". */
const SHAPE = /^(?=.*[A-Z])[A-Z0-9][A-Z0-9.\-]{0,9}$/;
/** Indexes, not listed shares (QQQ, SPY and IWM are funds and open fine). */
const INDEXES = new Set(['SPX', 'NDX', 'VIX', 'RUT', 'DJI']);

export function isTickerSymbol(v: unknown): v is string {
  return typeof v === 'string' && SHAPE.test(v) && !INDEXES.has(v);
}
