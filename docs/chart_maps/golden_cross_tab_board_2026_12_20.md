# 📈 Golden Cross tab — board wiring (2026-12-20)

Ajay 2026-12-20: "Also can you give me a new page for Golden cross. Where 50day MA crosses over 200 MA? I need this
in chart maps left of Gajjala.. Even if the cross happened with in a week show me that.." — then "Show all, I pick",
"In an uptrend" and "May be worth showing MAC D to be over the zero line? to find the right uptrends?".

Display only. 🔴 outside Gajjala. The engine (the read, the memo, every served sentence) is
`backend/chart_maps/golden_cross_tab.py` and its own doc `golden_cross_tab_2026_12_20.md`; this page covers the
board wiring (spec rev 2 §3.2 / §3.3, package be-board).

## Wiring

| where | what |
|---|---|
| `board.TABS` | `"golden_cross"` appended last |
| `board.board()` | `elif t == "golden_cross": out = golden_cross_tiles(limit, days, universe, themes_first, srt, tier, ctx=_ctx)`; any `?sort=` is coerced to `DEFAULT_SORT`; `out["sorts"] = golden_cross_tab.served_sorts()` (one key). No new `board()` parameter. |
| `board.golden_cross_tiles()` | memo read → `rank` → liquidity floor on `adv50` (Doji counting) → deep-copied pool of `limit + BAR_BUFFER` → tile skeletons → ONE `_bulk_snaps` → ONE `_burst_frames` (windows ≤ `DEEP_BARS_FROM`) → `_finish(..., snaps=raw, frames=frames)` → counts → NaN scrub |
| `board._finish` | one new optional keyword `frames=None`, a THIRD written-out branch `_attach_bars(short, days, snaps=snaps, frames=frames)` before the two existing ones; both existing literals stay, after the 🧨 sort |
| `board._ma_series(df, *, stamp=None, specs=None)` | loops over `specs or MA_SPECS`; default output unchanged byte for byte (pinned against a copy of the old body) |
| `board._ma_extra_curves` + `_ma_join` | the 50 SMA on this tab only: the tile's `_bars["extra_ma"] = GC.EXTRA_MA`; same full-frame series and the same by-date join as `_ma_curves` (one shared helper); `MA_SPECS` untouched |
| `membership.SKIP_TABS` | `("supply", "golden_cross")` |
| `api.py` | the `tab` description names `golden_cross` |

## Payload keys

Tile: the standard tile plus `golden_cross` (cross_date, sessions_ago, asof, below_sessions, below_capped, sma50,
sma200, gap_pct, ext50_pct, ext200_pct, close_above_sma50, slope50_pct, angle_deg, slope200_pct, angle200_deg,
sma200_dir, macd{line, signal, hist, state}, reclaim200, n_bars), a `ma_cross` marker on the cross date, and a `sma50` curve next
to the house 9 EMA / 20 SMA / 200 SMA. Board block `golden_cross_board` = `golden_cross_tab.ready_block(counts, …)`;
the counts are the memo's (copied — the memo's dict is never mutated) plus `listed`, `no_turnover`, `dropped_thin`,
`shown`, `cut`, `not_drawn` and every `COHORT_KEYS` key, the cohorts over the LISTED rows (after the floor, before
the cut). `enterable_kind` is `n/a` (not in `enterable.KIND_BY_TAB`).
2026-12-21: `golden_cross.reclaim200` is the tri-state "Reclaiming 200 MA" read (`true` / `false` / `null` =
unknown, never coerced to false; `golden_cross_tab.reclaim_read`). The block also carries `reclaim` = {label,
default_on false, prior_sessions, hidden_text, unknown_text} — the words of the client-only box; `board.py` is
unchanged and filters nothing.

NaN: the tile block and the board block go through `rotation.api._scrub`; the tile bars too, because
`_frame_to_bars` serves `float(volume or 0.0)` and a NaN volume is truthy — on this tab a NaN volume is served as 0.0
(the "no volume" `_frame_to_bars` already serves), any other NaN as null. The same `_frame_to_bars` gap exists on
every other tab; not touched here.

## Push guard, and why

A default page request upserts the tab's symbols to `chart_maps_membership`, and the 🗺️ Chart Maps tape-burst PUSH
watch (cron) unions every such doc except `SELF_TAB`, `SKIP_TABS`, `OWNED_TABS`, `EXCLUDED_TABS`. This tab is a display
tab with no push. `SKIP_TABS` makes `record()` return before any write, so no doc exists to join the union; the union
also skips the id if one were planted (tested on fake docs). Not `EXCLUDED_TABS`: that route still writes Mongo on a
GET and only takes effect once cron is deployed.

## What one request for this tab costs — exactly

- The universe pass is never on the request thread (the memo, built by a background thread over ONE cached-frames
  find).
- The builder makes ONE `_bulk_snaps` (the only provider call it makes) and ONE `_burst_frames` find over its pool
  (at most `limit + BAR_BUFFER` names); it calls no `load_prices`, so at every window up to `DEEP_BARS_FROM` (480 bars
  — the default 130 included) a name whose price-cache doc is older than `prices.CACHE_TTL_SEC` (20 h) is still drawn
  from the cached closed bars, with no provider history fetch and no Mongo / parquet write.
- A 2 / 3 / 5-year window (`days > DEEP_BARS_FROM`) hands no frames: those tiles load through the board's standard
  deep-frame path exactly as on every other tab, which CAN fetch and re-cache.
- `board()` itself then does what it does for every tab: its own `_burst_frames` find over the shown tiles for the
  burst / key-level reads, and the membership hook, which returns before any write for a `SKIP_TABS` tab.
- A pool name whose cache doc vanished between the memo build and the request gets no bars and is dropped by
  `_finish`; it is counted (`counts.not_drawn`) and the header says "N without cached bars not drawn".

## Measured — 2026-12-20 21:46 ET (Sunday), session 2026-12-21, closes through 2026-12-18

Throwaway container `verify-gc-board` (`cheetah-api:latest`, `--cpus 2`, no memory limit, worktree backend mounted
read-only, Mongo on the compose network); one container, stopped by name after the run. `limit=80`, universe `full`.

| measure | value |
|---|---|
| memo build (`cached_or_warm(sync=True)`, ONE find + the read of 2,740 names) | **5.19 s** |
| first board request after the build | **931 ms** |
| 5 warm requests: median · max | **506 ms · 518 ms** |
| scanned / fired / listed / shown / cut / not_drawn / under the $10M floor | 2,740 / 39 / 38 / 38 / 0 / 0 / 1 |
| pool price-cache age (38 of 38 docs) min · median · max | 14.69 h · 16.78 h · 16.82 h — **0 past** `CACHE_TTL_SEC` (72,000 s = 20 h) |

Per warm request (all five identical): `_bulk_snaps` **1**, `bulk_cached_frames` **2** (the builder's pool read +
`board()`'s burst read), `_fetch` / `_mongo_put` / `_parquet_put` **0**, blocked writes **none on any collection**
(`chart_maps_membership` 0, `price_cache` 0). Counted index no-ops (nothing reached Mongo): `price_cache.create_index`
once in the memo build, `portfolio_holdings.create_index` and `company_names_cache.create_index` once on the first
request — the connection helpers' idempotent first-use index, not a write by this tab.

The run did not hit a doc past the TTL (all 38 were 14.7–16.8 h old). That case is proven hermetically instead:
`test_NEG_a_cache_doc_past_the_TTL_is_still_drawn_with_zero_fetch_or_put` serves every pool tile from a `price_cache`
whose docs are 21 h old, through the REAL `_burst_frames` → `bulk_cached_frames`, with `load_prices` / `_fetch` /
`_mongo_put` / `_parquet_put` all refusing.

Payload (one board, `json.dumps(allow_nan=False)`): `…/scratchpad/golden_cross/payload.json` (1.1 MB), state `ready`,
38 tiles, every tile carrying the `sma50` curve and the `ma_cross` marker.

## Re-run

```bash
docker run -d --rm --name verify-gc-board --cpus 2 --network cheetah-market-app_default --env-file /Users/ajay/clinet-test/cheetah-market-app/backend/.env -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York -e SEPA_UNIVERSE_MODE=full -e PYTHONDONTWRITEBYTECODE=1 -e MASSIVE_WS_ENABLED=false -e FINNHUB_POLLER_ENABLED=false -v /Users/ajay/clinet-test/.wt-golden-cross/backend:/app:ro -v cheetah-market-app_cheetah-scans:/root/.cheetah:ro -w /app cheetah-api:latest sleep 1800
docker exec -w /app verify-gc-board python -m scripts.golden_cross_latency_probe --payload > payload.json
docker stop verify-gc-board
```

Never inside `cheetah-market-app-api-1`, never 09:30–16:00 ET. The probe is read-only by construction: every pymongo
write method and `prices._fetch` / `_mongo_put` / `_parquet_put` COUNT the attempt and RAISE (`create_index` is a
counted no-op — a raise there disables the price cache for the process and would empty the board). It prints
`VOID: <reason>`, exits 2 and prints no latency and no payload when the board is not `ready`, when
`shown < min(listed, limit)`, or when any fetch / put attempt was counted.

## Tests

`backend/tests/test_golden_cross_board.py` (48): TABS + dispatch source pin, sort coercion, no new `board()` param,
warming / error, rank order + floor, one snapshot + one find over the pool (and the builder-body source pin), the frames
path with every price load refusing, the TTL-expired doc, the `DEEP_BARS_FROM` / `+1` boundary, a vanished doc counted
as `not_drawn`, the `_finish` literals / signature / 2-arg and `snaps=` stubs, the 50 SMA on this tab only
(`MA_SPECS` and `_ma_series` default unchanged, under 50 bars draws none), the marker, cohort counts over listed, the
memo never mutated, the honest empty note, `enterable_kind` n/a, no NaN served, `SKIP_TABS` + the tape-burst union,
and the probe's VOID rule.
