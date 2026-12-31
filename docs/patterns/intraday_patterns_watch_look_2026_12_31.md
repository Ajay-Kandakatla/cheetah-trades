# Intraday Patterns on the Watch look (2026-12-31)

Ajay, 2026-12-31 (relayed): "redesign the newly deployed Screeners → Day Trading → Intraday Patterns page ... to match the
Gajjala Watch list visually and functionally." Frontend only. The scan, its three detectors, its routes, every gate, alert and
trade path are unchanged. The scan itself: `marketwide_intraday_2026_12_31.md`.

## What changed

- The table is now the Watch's card grid: 6, 9, 12, 16 or 20 per screen. The pick is also the page size (`limit=`) and is
  kept in this browser under `ip.layout`, never under a `ggw.*` key.
- A card: ticker (opens its SEPA page), state, price, trigger, invalidation, risk, session volume, last bar volume over the
  stored average, contractions, break time, closed-bar stamp and age, and a small chart on the frame the pattern was read on
  with EMA 9 / 21 / 50, volume and the two levels. The reason and criteria are in a closed "Why" fold.
- State colours: green = breakout, ready. Yellow = forming, partial. Red = stopped. A word the page does not know has no
  colour. The word is always printed.
- ⤢ opens the same stored bars full screen with 1m / 5m / 15m, ◀ ▶ through the page's cards, and Esc. A frame with no
  stored bars is greyed. The ⤢ inside it (owner only, as everywhere) opens the app's shared expanded chart, which holds the
  indicators and the volume profile. That chart was not changed; it reads the ticker's own stored bars, and may read a live
  minute frame when none is stored, only on that tap.
- The chart's last-close line reads "last bar", not "now": the bars are stored. On a phone the ⤢ chart takes about half the
  screen; the cards keep the Watch's phone chart height.
- The coverage strip: attempted / total, read, no bars, no prior history, failed, session and cut-off.
- Loading, not run, running, unavailable, a clean zero, and a zero on an incomplete run are six different messages. A failed
  refresh keeps the last good cards and marks them stale.
- 2026-12-31, after review: ⤢ stays open until he closes it or changes tab, page or page size, even when a re-read moves its
  card off the page (◀ ▶ then walk the page there is now). A new run with fewer pages moves to its last page. A failed read
  during a scan ends the 5-second re-reads and says "Auto-refresh stopped. Press Refresh." An old bar's age reads in hours or
  days.

## What is reused

| Piece | From |
|---|---|
| card, ⤢ view, phone switch | `GajjalaWatchTile` (`Tile`, `GgwStretch`, `usePhone`) |
| per-screen pick, fitted rows | `GajjalaWatchLayout` (`GgwLayoutPick`, `useGgwFitRows`) |
| pick list, columns that stay readable | `lib/ggwFrames` (`GGW_DENSE*`, `ggwDenseMaxCols`) |
| chart | `PatternChart` through the tile |
| shared expanded chart | `ExpandButton` |
| New York clock | `lib/dailyRange.etStampOfUtc` |
| look | `gajjalaWatch.css`, `ggwFrames.css`; additions only in `intradayPatterns.css` under `.ip-*` |

New: `lib/intradayPatterns.ts` (shapes and words), `lib/intradayPatternsApi.ts` (the three requests), `hooks/useIpCharts.ts`,
`components/IpCard.tsx`, `IpStatus.tsx`, `IpStretch.tsx`.

## No provider call

- The page asks only for `/patterns/intraday/results` and `/patterns/intraday/chart/{symbol}`. Both read Mongo.
- `POST /patterns/intraday/scan` runs only from Scan all stocks. Results are re-read every 5 seconds only while a scan runs.
- The Watch tile can draw a TV-style chart, which reads `/tvc/bars` from a price feed. This page sets `TvcScopeContext` to
  null, so that chart cannot mount whatever the remembered TV | House pick is.
- Mini charts are read once per run and ticker, only for cards on or near the screen, at most four at a time. A failed one is
  read again only on a tap.
- Pinned by `MarketwideIntradayPatterns.test.tsx` (every request made by cards, charts and ⤢ is checked) and by the
  "Intraday Patterns on the Watch look" contract.

## HIS CALL

1. **Day gain and RVOL read "n/a".** The scan stores neither, and the stored bars hold no prior close. Showing them needs two
   more fields from the scan (backend). "Bar vol ×avg" is the last closed bar over the stored average of its frame; it is not
   RVOL and is not labelled as RVOL.
2. **"Stale" after 20 minutes** (`IP_STALE_MIN`), display only: it hides, sorts and gates nothing. No existing constant covers
   a stored closed bar. The nearest are `ZoneEdgeBoard.STALE_AFTER_MIN` (4, a one-minute live board) and the backend's
   `orderflow.engine.STALE_AFTER_MIN_RTH` (20, an order-flow snapshot). The age runs on the clock, so after the close every
   card reads stale.
3. **Volume profile and indicators only in the shared expanded chart**, not on the cards.
4. **No filters.** The results route supports none. A filter in the browser would see one page, not the market, and would
   misstate the count.

UNMEASURED: no strategy result, expectancy or full-market latency has been measured for this screener.
