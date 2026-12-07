# ★ quotes overnight — frontend (2026-12-06)

Ajay 2026-12-06: "Over night trading is enabled in US from tonight.. So Massive must be providing current date too for us.." / "fix those bugs.."

**BUG 1, frontend half.** Overnight the ★ quote path served `last_price 0.0` (Massive's empty day bar) and the rail / TickerPrice printed "$0.00". The backend half (`docs/data/quotes_overnight_2026_12_06.md`) now builds the quote from the last trade and never serves a price <= 0. This page is the frontend's own guard: nothing on screen prints a zero.

## One helper module: `frontend/src/lib/quoteExt.ts`
- `quotePrice(q)` → the price when `ok` is not false and `last_price` is finite and > 0; else `null` (0, −1, NaN, ±Infinity, null, undefined, a string, an `ok: false` miss).
- `quoteExtTag(q)` → the print's own session from `_extended` + `_ext_type`: `Overnight` → `🌙 overnight`, `PostMarket` → `after hours`, `PreMarket` → `pre-market`. `_extended` true with an unknown or legacy word → `🌙 overnight` only when the word contains "overnight", else `after hours`. `_extended` false or missing → `null`.

## Surfaces
| Surface | Before | After |
|---|---|---|
| `TickerPrice` (watchlist page, ticker links) | `$0.00` for a 0 | renders nothing; non-compact adds a `ticker-price__ext` session tag (inline style, no `styles.css` edit) |
| `WatchlistRail` row | `$0.00 ▼ 100%` | `—` and no day % |
| `SepaCandidateCard` live overlay | every extended print tagged "🌙 overnight", title "via StockTwits … Blue Ocean" | tag = `quoteExtTag ?? 'live'`; title "Extended-hours print ({tag}) — last trade as of {as_of}. SEPA pillars still use the close."; overlay needs `quotePrice != null` |
| `useLiveQuote` cache | a 0 from GET /quote, POST /quotes or an SSE tick replaced the cached price | a price <= 0 never replaces a cached quote; with nothing cached it is stored as a miss (`ok: false`, `last_price: null`); `payloadToQuote` maps price <= 0 to `null` (ok false). A positive price still wins. |
| `useWatchlist` `Quote` type | `_source: 'stocktwits' \| 'yfinance'` | `_source?: string` (massive / stocktwits / yfinance / sse); `_ext_type` Overnight / PostMarket / PreMarket — type only |

## Tests
- `frontend/src/lib/quoteExt.test.ts` — both helpers incl. negatives (0 / −0 / −1 / NaN / Infinity / null / undefined / string / `ok:false`; `toString` is not a session word) + the SepaCandidateCard source pin (no "via StockTwits", no "Blue Ocean").
- `frontend/src/components/TickerPrice.test.tsx` — Overnight tag; compact has no tag; negatives render nothing (no "$0.00").
- `frontend/src/components/WatchlistRail.test.tsx` — negatives show "—" and no % line.
- `frontend/src/hooks/useLiveQuote.zero_2026_12_06.test.ts` — a 0 from GET / bulk / SSE never replaces a cached 12.34; nothing cached → a miss; a positive price still wins. Mutation-checked: removing the guards fails all 6 negatives.

Not changed: `/sepa/live-prices` readers (`pickDisplayPrice` bulk overlay) — they read raw rows, outside BUG 1's ★ quote path.
