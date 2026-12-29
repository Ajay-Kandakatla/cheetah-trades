# 📈 1-year charts on the SEPA cards (2026-12-18)

## The ask, verbatim

Ajay, 2026-12-18 ~23:40 ET, with a screenshot of the /sepa cards WEN / PRVA / VRDN (🆕 New Stage 2 chip on):

> "Can you just put the charts on this please from 1 year like duam momentum tab"

Display only, Minervini side. Nothing on this chart gates, scores, sorts or alerts.

## What is drawn, and from which engine

Every /sepa card (live scan only) gets one chart directly under its header, drawn by the same `PatternChart` the 🏎️ Dual Momentum tiles use (`chartOnly`, `viewW = CARD_CHART_VIEW_W` = 620, `height = CARD_CHART_H` = 190, the DM tab's own defaults; a test pins both to `PatternChart`).

| Layer | Source | Default |
|---|---|---|
| About 252 daily candles (`board.ZONE_BARS_MAX`) from the cached frame, today's forming bar overlaid from ONE snapshot call | `board._attach_bars(..., frames=)` → `board.bars_for(..., frame=)` | on |
| 9 EMA, 20 SMA, 200 SMA (computed on the full frame before the tail) | `board._ma_curves` | on |
| Volume pane + 50-bar average (`board.VOL_AVG_PERIOD`) | `vol_avg` | on |
| Demand band (with its served pad), first lid | `board.dm_zone_bands(DMT.zone_read(...))` — the DM tile's own band builder | on (DM default) |
| 🔑 key levels, one per side (`KL.GRID_PER_SIDE`) | `board.attach_key_levels(..., frames=frames)` | on (DM default) |
| PIVOT (green, `buy`) and STOP (red, `stop`) | the card's own `pivotTiming(row)` — the PivotMeter's numbers | on when the row has a setup |
| 🆕 turn marker at `stage_turn.entered_date`, label `🆕 S1→S2 · Dec 9` at the bottom of the price pane | the card's own 🆕 predicate (`isNewStage2` / `validTurn`, `stageTurnLabel`) | on when the 🆕 tag shows |
| "now" line, order-flow studies, AMD, ORB, the served trade family | not computed / dropped by `filterTile(tile, defaultHidden())` | off (DM default) |
| Anything on a past-date scan | not drawn | off |

The card's PIVOT / STOP / 🆕 marks are added on the client AFTER the default filter, so the hidden-by-default trade family never strips them. Names under `zone_store.MIN_CAP_USD` have no zone doc: they show candles, MAs, volume and key levels only (the store's rule, not a defect).

Files: `backend/chart_maps/card_charts.py` (new), the route at the end of `backend/chart_maps/api.py`, three additive hunks in `backend/chart_maps/board.py` (`bars_for(frame=)`, `_attach_bars(frames=)`, `dm_zone_bands` + its one call site in `dual_momentum_tiles`), `frontend/src/lib/sepaCardChart.ts`, `frontend/src/hooks/useCardChart.ts`, `frontend/src/hooks/useInView.ts`, `frontend/src/components/SepaCardChartSlot.tsx`, `frontend/src/components/SepaCardChart.tsx` (lazy, the only importer of `PatternChart` on this path), `frontend/src/styles/sepaCardChart.css`, the `stage_turn` marker branch in `PatternChart.tsx`, the `chart` prop on `SepaCandidateCard.tsx`, and the toggle in `pages/Sepa.tsx`.

## Endpoint contract — `GET /chart-maps/card-charts?symbols=A,B,C`

Read-only. `compose` follows the DM builder's order (minus the 🎯 read): normalize → ONE `_burst_frames` find → skeleton tiles → ONE `_bulk_snaps` → `_attach_bars(frames=frames)` → `_live_from_snaps` → `zone_store.load_latest` → `zone_read` + `dm_zone_bands` per tile → `attach_key_levels(frames=frames)`.

```json
{ "bars": 252,
  "tiles":   { "WEN": { "symbol", "bars", "bands", "lines", "curves", "markers", "vol_avg" } },
  "missing": ["ZZZZ"],
  "failed":  [] }
```

| Field / answer | Meaning |
|---|---|
| `tiles` | Only symbols with at least one bar, in request order, each cut to `TILE_KEYS` (no `key_levels` block, badges or stats). |
| `missing` | Symbols with NO cached frame, in request order. The ONLY list the card may call "no price history". |
| `failed` | Symbols that HAVE a cached frame but came back with no bars (an engine fault). The card shows the error line and retries; never "no price history". |
| `bars` | `board.ZONE_BARS_MAX`. |
| 422 | Missing / empty / commas-only / whitespace-only `symbols`: `{"detail": BAD_QUERY_TEXT}` = "symbols must be a comma-separated list of tickers". |
| 413 | More than `board.LIMIT_MAX` (80) symbols: refused whole, never a partial cut; `compose` is not called. |
| 503 | Price store unreachable (`prices._get_mongo()` is `None`, raised as `StoreDown`): `{"detail": STORE_DOWN_TEXT}` = "price cache unavailable — charts cannot be read right now". No snapshot call is made. |
| 200 | `_scrub`-ed JSON (no NaN / inf), built in `asyncio.to_thread`. A snapshot fault, a zone-store fault or a key-levels fault on one tile still answers 200 with bars from the cached frame. |

The page asks in chunks of `CARD_CHART_CHUNK` = 12 symbols, flushed every `CARD_CHART_FLUSH_MS` = 60 ms, only for cards within `CARD_CHART_PRELOAD_MARGIN` (`400px 0px`) of the screen. A card scrolled out of range before the flush is not asked for. Expect one request per ROW of cards scrolled into range (about 12 for 36 cards at three columns, about 18 at two, up to 36 on a phone at one column, each a single-symbol read of about 0.06 to 0.08 s). Cards never scrolled to are never asked for.

## The no-load rule, and why

**The card chart never loads, fetches or writes prices.** The ONLY bar source of a request is the one `_burst_frames` find (`prices.bulk_cached_frames`), which has no TTL check on purpose. `bars_for(frame=)` uses the handed frame instead of `prices.load_prices` (and skips the deep branch); `_attach_bars(frames=)` draws a symbol only from that dict and never calls `bars_for` for a symbol it lacks. The handed frame is never mutated. With the new keywords left at `None`, every existing board is unchanged, call for call.

Why: `prices.load_prices` refuses a Mongo / parquet doc older than `prices.CACHE_TTL_SEC` (20 h), then fetches 2 years from the provider and WRITES `_mongo_put` + `_parquet_put`. The cache is refreshed only by weekday crons (`backend/crontab`: 16:30 ET fast-scan, hourly 09–16 `vcp-watch`, 17:05 pattern scan). So from Saturday evening to Monday 09:00 every candidate's doc is past 20 h, and an unauthenticated GET for up to 80 symbols would have fetched and written each one on every page view; with the provider down it printed "no price history" over 260 cached bars (the critic's demonstration, `critic/ttl_probe.py`).

Measured (read-only, market closed, 2026-12-18):

| Run | What | Result |
|---|---|---|
| Run 1, 23:21 ET | The old chain through `load_prices`, every doc fresh (warm path only) | 36 cards in one batch 1.08 s cold / 0.60 s warm, 1,393 KB raw / 518 KB gzip; 12 per request about 0.22 s; 36 of 36 at 252 bars, 34 of 36 with a demand band |
| Run 2, 23:53 ET | The cache itself and the frame-fed chain | `price_cache` 7,019 docs, 2,378 (34%) older than 20 h; the 269 candidates all have a doc, age 0.48 h median / 19.81 h max, 0 expired at 23:53 ET Friday, all expired by about 19:25 ET Saturday until Monday's 09:00 cron; ONE `_burst_frames` find for 36 symbols 0.042 s; frame-fed bars + MAs 0.280 s / 0.085 s / 0.007 s for 36 / 12 / 1; **0 provider fetches, 0 Mongo writes, 0 parquet writes** |

Probe script (run 2): `backend/scripts/sepa_card_charts_probe.py` (symbol lists passed as the SYMS36 / CANDS env vars) — piped over stdin to a separate python process in `cheetah-market-app-api-1`, with `_fetch` / `_mongo_put` / `_parquet_put` replaced by counters. Nothing is copied into `/app`.

Consequences, accepted:
- **A stale cached frame is drawn as cached.** This route never heals the cache; the weekday crons and the nightly scan do. Run 2: 268 of 269 candidates end on 2026-12-18; ONE, **OGN**, ends on 2026-12-10 (its scan row's `as_of_close` is 12-10 too) and its chart ends there with no label (HIS CALL 17).
- **Store down** is a 503 and the card shows the error line. A find that fails while the connection is up still reads as "no cached frames" and would print the no-history line for 10 minutes; not handled, `prices.py` is not touched.
- **After-hours bar.** The last candle can be the live / after-hours one, as on the DM tile.

## The five states, and their wording

`useCardChart(symbol, enabled)` returns `idle | loading | ok | empty | error` (module cache, `CARD_CHART_TTL_MS` 10 min, `CARD_CHART_RETRY_MS` 60 s, at most `CARD_CHART_CACHE_MAX` = 120 tiles kept, the oldest unwanted one evicted first).

| State | When | What the box shows |
|---|---|---|
| `idle` | not yet in range | nothing (the box is reserved) |
| `loading` | request in flight, nothing drawn yet | nothing; `aria-busy` |
| `ok` | a valid tile came back | the chart; if it has fewer bars than the served `bars`: `90 sessions of history — under 1 year.` as a small chip over the chart's top-left corner |
| `empty` | the symbol is in `missing` | `No price history for WEN yet — no chart.` (cached for the TTL, not asked again) |
| `error` | in `failed`, an invalid tile, in none of the three lists, a network error, any non-200 (503 included) or a non-object body | `Chart did not load — retrying.`; asked again after `CARD_CHART_RETRY_MS` |

A symbol that already holds a drawn chart keeps it (and `ok`) while a re-fetch after the TTL is in flight, and keeps it if that re-fetch fails; the chart is never replaced by `loading` or `error`. The SVG is unmounted when the card leaves view; re-entering inside the TTL does not refetch. A served bar with a non-finite OHLC is dropped together with the same index of every positional array (each curve's `values`, `vol_avg.values`), so the averages never shift a bar; an array that cannot be aligned is dropped whole.

A click anywhere on the chart reaches the card's own `onClick` (opens the name); the slot has no link and no click handler.

## The fixed box

The slot root `.sepa-card-chart` is the ONLY in-flow box in every state, with `aspect-ratio: 620 / 190` (`CARD_CHART_VIEW_W` / `CARD_CHART_H`) and `min-width: 0`. Its height is `width × 190 / 620` in all five states and nothing else. Every child (the chart fill, the message, the short-history note) is absolutely positioned. The 1 px frame is an inset shadow on the box, so the SVG fills the box exactly and the viewBox ratio equals the box ratio. No CSS rule keyed on `data-state` may set `aspect-ratio`, `height`, `min-height`, `padding` or `border`. Because the box never changes size, the list never shifts and the `sepa_list_pos` scroll restore stays right (iOS Safari has no scroll anchoring). Each card is about 120 to 140 px taller.

## The toggle

`📈 Charts` button right after the ▤ Cards / ▦ Table group on /sepa, `aria-pressed`, default ON, remembered in `localStorage` key **`sepa_card_charts`** (`'on' | 'off'`; anything but exactly `'off'`, or a throwing `localStorage`, reads as on). Off: no chart on any card and no request. Titles: `Hide the 1-year chart on every card` / `Show a 1-year chart on every card`. ✨ id `sepa-card-charts-2026-12-18`.

## Past-date scans draw nothing

The three /sepa card mounts pass `chart={chartsOn && !historicalDate}`. With a past scan open (`SepaDateScrubber`), no card draws a chart and the endpoint is asked for nothing; the `📈 Charts` button is disabled with the title `Charts show today's prices — off while a past scan is open`. Reason: the chart is today's candles, and it would put that day's PIVOT / STOP over candles that run to today (HIS CALL 14). Back to today restores the charts.

Other card consumers — `pages/Kell.tsx`, `components/TopConfluence.tsx`, `components/CrossJunctions.tsx` (the last two on the Leaderboard page) — never pass `chart`, so they draw nothing and do not load the chart chunk.

## What is NOT changed

- No gate, score, sort, filter or alert. No push. No scan payload change, so no fresh scan was needed.
- Nothing under `backend/sepa/` or `backend/supply_demand/`; `prices.py` untouched.
- The 🏎️ Dual Momentum tiles: same bands, keys, key order and labels (the band assembly is extracted into `dm_zone_bands`, pinned by a golden before and after).
- Every other board calls `bars_for` / `_attach_bars` exactly as before (no `frame` key reaches `bars_for` when no `frames` was given; pinned).
- Every other `PatternChart` marker kind renders byte-identically; only `kind === 'stage_turn'` is new.
- The S&D drawings on the card are unmeasured display, labelled in their own words ("demand", "first lid"); they gate nothing on /sepa.

## Tests

- Backend: `backend/tests/test_card_charts_2026_12_18.py` (frame-fed vs load-fed equality, a 21 h doc served with zero fetch / write spies, provider down, `missing` / `failed`, 503 / 413 / 422, NaN scrub, unchanged-call pin, source guards).
- Frontend: `src/lib/sepaCardChart.test.ts`, `src/hooks/useCardChart.test.ts`, `src/components/SepaCardChart.test.tsx` (real captured DM tile fixture `__fixtures__/cardChart.dmTile.json`), `src/components/PatternChart.stageTurnMarker.test.tsx`, `src/components/SepaCandidateCard.chart.test.tsx`, `src/pages/Sepa.cardCharts.source.test.ts`.

## HIS CALL (defaults shipped; each alternative is one line)

1. **Scope.** Every /sepa card. Alt: only while a chip such as 🆕 New Stage 2 is on.
2. **Other pages.** Off on /sepa-v2, Kell, Top Confluence, Cross Junctions (one prop turns each on).
3. **Toggle.** `📈 Charts`, default ON, remembered. Alt: default OFF.
4. **Placement.** Under the header (about 120 to 140 px per card). Alt: bottom of the card, or a fold.
5. **Which stop.** The PivotMeter pair. Alt: the StopsPanel's Structure / Minervini / ATR stops — the setup stop matches none of them on 135 of 190 setup rows.
6. **Rows with no setup (79 of 269).** No lines. Alt: the StopsPanel's BUY (the last close, not a pivot) and recommended stop.
7. **S&D drawings on a Minervini card.** Demand band, first lid and 🔑 key levels kept, as on the DM tile. Alt: candles, MAs and volume only.
8. **Overlay set.** Fixed DM defaults. Alt: follow his saved Chart Maps checkboxes.
9. **Today's bar.** Forming / after-hours bar included, as on the DM tile. Alt: closed sessions only.
10. **Turn marker.** One 🆕 line at the turn date. Alt: also mark the "back in" date.
11. **Window on a phone.** 1 year everywhere, as asked. Alt: 6 months under 720 px for legibility.
12. **Deploy.** `./deploy-cheetah-main.sh api frontend` — his run.
13. **Refresh.** The card chart reads the price cache as it stands and never fetches or writes. Alt: refresh on read like the DM tab — a doc older than 20 h is re-fetched and written back by the page view (every candidate on a weekend), and a provider outage blanks those charts.
14. **Past-date scans.** No chart; the button is greyed. Alts: today's chart with a marker at the scan date and no PIVOT / STOP; or a chart cut at the scan date (needs an as-of read on the endpoint, not built).
15. **PIVOT colour on extended names.** Green PIVOT / red STOP on every setup row, as the Strong VCP tile draws them. 31 of 190 setup rows are `missed_extended` (43 by the PivotMeter's EXTENDED rule), including WEN +41%, PRVA +16%, VRDN +28%. Alts: a neutral-tone PIVOT on EXTENDED rows; or no PIVOT / STOP on them.
16. **Stop at or above the pivot.** Drawn as the card prints it. One row today: VRNS, pivot 49.10, stop 49.19 — a scan-side setup-data defect, reported, not touched. Alt: draw no STOP when it is not below the pivot.
17. **Chart that ends early.** No label, as on the DM tile. One of 269 today: OGN ends 12-10. Alt: a muted "Prices through Dec 10" when the last bar is older than the scan's newest close.

2026-12-28: the cards also draw EMA 21 and 50, without printed numbers. One switch beside "Charts".
