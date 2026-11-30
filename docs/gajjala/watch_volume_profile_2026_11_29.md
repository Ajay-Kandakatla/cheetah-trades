# 📊 Volume profile on every 👀 Watch chart (2026-11-29)

**2026-11-29 (later the same day) — delta removed, his words:** "Ignore the delta..I have to learn that concept for now I
will stick with Gajjals.. Just do the volume profile". Branch `fix/watch-vprofile-no-delta-2026-11-29`. Each row is now
ONE bar sized by its TOTAL volume in ONE neutral colour (`GGW_VP_FILL` = `var(--text-muted, #94a3b8)`, PatternChart's
existing `BAND_FILL.neutral` — the colour it gives a range that has no direction). No buy / sell split, no green / red,
no "brighter half", no delta number on the tile, hover, ⤢, drawer, ⓘ line or ✨. Kept: POC row outline + dashed gold
POC line, the 70% value-area bounds, value-area vs outside opacity (`GGW_VP_OPACITY` 0.5 — the value the brighter half
used — × `GGW_VP_OUT_VA_DIM` outside), stretch to fit, the 📊 toggle (`ggw.vprofile`, default ON), 40 rows, the window.
Sections below that describe the split are kept as history and marked *(removed 2026-11-29)*.

Spec: `vprofile` revision 2. Branch `feat/watch-volume-profile-2026-11-29`. Display only. **UNMEASURED. Not advice.**

**Scope: 🔴 outside Gajjala's playbook.** Ajay asked for it anyway. No alert, push, gate, sort, filter, lane or trade
reads it.

## His words

Ajay 2026-11-29 (Sun), verbatim:

> "Can you draw me a volume profile with Delta please on our charts in watch list from Previous day market open to
> current please? Like the one on Trading view"

Then, the same day:

> "Ignore the delta..I have to learn that concept for now I will stick with Gajjals.. Just do the volume profile"

## What it draws

On the right side of every 👀 Watch chart (each ticked frame: 1-min, 5-min, 15-min; the dense one-chart tile; the
compact tile; the Watch's ⤢) a sideways histogram: the volume traded at each price in `PROFILE_BUCKETS` (40) rows.

- Each row is ONE neutral bar as long as the volume traded in it (the longest = 30% of the plot width). *(Until the
  later 2026-11-29 change each row was split green / red with the winning side brighter — removed.)*
- The dashed gold line is the POC, the busiest row. The two dotted lines bound the `VALUE_AREA_PCT` (70%) value area,
  drawn at the value area's OUTER row edges (the TradingView convention). The words (POC / value area in the hover)
  are the row MIDS the engine prints, so the lines and the words can differ by up to half a row.
- Rows outside the value area are dimmer.
- Y-axis — **stretch to fit while 📊 is on** (Ajay's pick on HIS CALL #8 / D5, 2026-11-29). While 📊 is on and the
  tile carries a valid served profile, the chart's price scale widens to the profile's whole range (the lowest row's lo
  to the highest row's hi), like TradingView, so every row and the POC line are on the chart. On a big runner today's
  candles get shorter — accepted. One place: PatternChart's domain line feeds `ggwVpPriceRange(profile)` into
  `barDomain` as one more bar, so the chart's own 6% pad rule applies (no new number) and candles, EMAs, VWAP, zones,
  the y-axis ticks and labels and the profile rows all share one price → y mapping. 📊 off, no profile, or junk (a
  non-finite edge, an inverted row, no rows, no volume) → the domain is exactly today's (byte-identical markup, pinned
  by `PatternChart.vprofile_stretch_2026_11_29.test.tsx`). A profile inside the candle range changes nothing. The ▲ /
  ▼ off-chart markers stay in `ggwVpGeom` / `GgwVolumeProfile` but can no longer show on a Watch chart (nothing is off
  it). Side effect of reusing `barDomain`: its one-chart-height guard on lines / bands / curves now measures against
  the widened range, so a line that used to be ignored as an outlier can now also widen the scale.
- Hover a row for its price range and its volume (`ROW_TEXT` = "{lo}–{hi} · {vol} shares"); hover the POC line for the POC and the value area. No text sits on the tile face — the
  only words are hovers and one ⓘ line (`info.vprofile_text`).

## The window

From the previous market session's 09:30 ET open (`daytrading.data.ET_RTH_OPEN`) to now: its after-hours, today's
pre-market and today's session included.

- The previous session is `catalysts.medical.reaction.prev_market_day(session)` — the same function `bars.frames_for`
  uses for the Watch's own prior-day bars. Monday reads Friday. The Friday after Thanksgiving (2026-11-27) reads
  Wednesday 2026-11-25. The 09:30 start is converted ET → UTC on that date, so it is DST-correct (13:30 UTC in EDT,
  14:30 UTC in EST).
- Closed minutes only: a 1-minute bar counts once it closed at least `GC.BAR_SETTLE_SEC` (30 s) ago — the candles' own
  settle rule. Bar stamps are START times, so a bar counts when `start + 1 minute <= now − BAR_SETTLE_SEC`.
- Half days just follow the stored bars (the 11-27 extended close is 17:00).
- When no bar of the previous session is stored, the profile is today only and the hover says so in words
  (`PREV_MISSING_TEXT`) — never silent.

## Method (HIS CALLs D1 / D2 / D3)

- **Delta (D1)** — *(removed 2026-11-29: "Just do the volume profile". Nothing sided is served or drawn. The engine
  still splits internally — `vprofile.compute` adds the two parts back into one volume per row, the very total the
  shared walk ranks, so the POC / value area are unchanged.)* What it was: an approximation from 1-minute bars (`orderflow.tape.bar_sides`): a minute that closed above its open
  counts as buying, below as selling; a flat minute follows the change from the previous minute's close, else half each.
  It is not true order-flow delta. True tick delta from `fetch_trades` costs at least 13 Massive requests per name-day
  (13 windows, up to 24 × 50k-print pages each; dense windows 2–6 pages → ~26–78 per dense day); today would be re-pulled
  every minute → 40 Watch names ≈ 520–3,100 trade requests per minute, and the quote rule needs the NBBO stream on top
  (5–10× the prints). Not built.
- **Placement (D2)** — each minute's volume is spread evenly over every row its low–high touched (TradingView-like),
  not one price per minute (the 🎯 engine's `vwap_bar`).
- **Cents feed (D3)** — every name's prices are fed to the engine × `si_poc.PRICE_UNIT` (100) so the engine's 2-decimal
  print keeps the sub-dollar tick (the POC spec's HIS CALL 2). Words print at `si_poc.PX_DP` (4) decimals under
  `si_poc.PRICE_SPLIT` ($1), 2 at or over it. On a tiny sub-$1 range two neighbouring row edges can round EQUAL
  ($0.0950–$0.0960 → step 0.0025¢); rows are non-decreasing, equal edges allowed, and the name is still served.

## One engine

`orderflow/tape.py`:

- `_value_area(buckets)` — THE value-area walk, moved verbatim out of `volume_profile`. `volume_profile` now calls it
  and is byte-identical (goldens captured before the move, pinned in
  `tests/test_tape_volume_profile_delta_2026_11_29.py`). The 🎯 POC tracker (`si_poc._engine`) and `orderflow/engine.py`
  are unchanged.
- `bar_sides(opens, closes)` — the bar-direction rule above.
- `volume_profile_delta(bars_1min)` — `PROFILE_BUCKETS` rows over low..high (1 row when flat), the spread, the sides,
  the shared walk; prices at 2 dp like `volume_profile`. Keys `PROFILE_DELTA_KEYS`. Left unchanged on 2026-11-29 (one
  engine; `volume_profile` byte-identical): the Watch wrapper sums each row's two parts — the only caller.

`chart_maps/gajjala_watch/vprofile.py` — the Watch wrapper: `window_of`, `compute` (THE one engine call), `tile_block`
(fenced), `served`, `rules_line`. Kill switch `VPROFILE_ON`. It imports only stdlib + pandas at the top.

The Watch POC is not the 🎯 POC tab's POC for the same name: a different window (previous open → now vs one session)
and a different placement (range-spread vs one price per minute). That is expected.

## Storage and payload

- **Writer** — `build.tile_update` (the minute loop, from the `fr.raw` 1-minute frame it already holds) `$set`s
  `vprofile` on every LOADED write while `VPROFILE_ON` (None when no usable bar — it replaces a stale block). A
  non-loaded write never touches it, so the last good profile stays and is served stale. `card_frames._on_demand_1m`
  also runs `tile_update`; it computes and discards a profile (~2–4 ms, only on a ⤢ GET of a name off the Watch).
- **Stored block** (`STORED_KEYS`, 2026-11-29 volume only): `rows` (all n rows `[lo, hi, volume]` — `ROW_LEN` 3 —
  non-decreasing price, whole shares), `poc_i` / `val_i` / `vah_i` (indices into rows), `poc` / `val` / `vah` / `lo` /
  `hi` (prices ÷ PRICE_UNIT at PX_DP), `bars`, `from_et` / `to_et` (ET "YYYY-MM-DD HH:MM"), `prev_session`,
  `prev_missing`, `px_dp`, `method` = `volume_at_price_1m`. Any non-finite number → no block (never a NaN stored).
- **Old stored blocks** (written before the change: rows `[lo, hi, buy, sell]` — `LEGACY_ROW_LEN` 4 — plus `buy` /
  `sell` keys, `method` `bar_direction_1m`): `served` reads them as volume only (each row's two parts summed, the extra
  keys dropped, `method` served as `volume_at_price_1m`), and the next loaded minute write replaces the block. The FE
  parser does the same for an older server's response (four-number rows summed, extra keys ignored). Pinned BE
  (`test_a_legacy_stored_block_serves_volume_only_with_the_parts_summed`, `test_payload_a_legacy_stored_block_is_served_volume_only`)
  and FE (`GgwVolumeProfile.test.tsx` old-shape markup == new-shape markup, `ggwVProfile.test.ts`, `gajjalaWatch.vprofile.test.ts`).
- **Board GET** — `payload._build` serves each row's `vprofile` (`SERVED_KEYS` = stored + `as_of`, `stale`, `title`,
  `row_text`, `poc_text`, `off_text`; `delta` removed 2026-11-29) from the ONE tile read it already makes — no provider call, no extra
  read. `null` on a pending row / no block / a junk block. Key ABSENT on every row while `VPROFILE_ON` is False.
  `info.vprofile_text` = `vprofile.rules_line()` (None while off).

## Toggle

`ggw.vprofile` in this browser's storage, default ON (absent = on; only '0' is off). One key for the board AND ⤢. The
📊 item sits in the existing ▾ frames menu ("📊 Volume profile"). A tick never re-GETs, POSTs or writes the link.

## Surfaces

- **In:** 👀 Watch board tiles (every ticked frame, the dense tile, the compact tile) and the Watch's ⤢.
- **Out (unchanged):** 🚩 Gajjala's / 🧪 Audited card grids and their ⤢, 🎯 POC tab, 📅 runner chart, 🎬 Replays, the
  retired 1-min page, Signal Lab, every Chart Maps board.

## Measurements (latency / bytes only — never a claim about the profile)

- Prototype (scratchpad `probe_proto.py`, read-only in the api container, 2026-11-29, cached 11-25 + 11-27, 12 names):
  compute **median 2.3 ms, max 3.7 ms per name**; one profile ≈ **1.5 KB JSON** (median 1,547 B, max 1,605 B).
- Board baseline (session 2026-11-27): 40 rows, 3,689,245 bytes raw. Estimated +≈90 KB raw (≈ +2.5%) per board — an
  ESTIMATE until the probe's `--measure` sizes every board name.
- Day-cache coverage (2026-11-29): 11-25 cached for 40/40 board names, 11-27 for only 13/40 (a session day is loaded
  `force=True` while it is "today"; a completed day is cached by the first non-force load after it).
- Off-chart share before the open (11-27 board, n = 13, one half day — a description, not a study): at 04:30 ET a
  median 8.5 of 40 rows on the chart and 73% of the volume off it, POC visible on 6/12; 09:45 19 rows / 40% / 9/13;
  12:00 25 rows / 22% / 11/13; 17:00 28 rows / 20% / 12/13.
- `--measure` result, live api container 2026-11-29 ~22:20 ET after deploy ca091188 + `--seed` (session 2026-11-27, n_board 77 · n_real 77 · n_substitute 0 · n_missing 0): compute per name median 4.10 ms, p90 5.66, max 48.57 · stored block median 1,581 B (max 1,707) · `payload.build` median of 20 OFF 146.6 ms → ON 160.8 ms (**+14.2 ms**) · body +102,546 B raw / **+48,629 B gzip** · NaN in body: none. Seed: 77 seeded, 0 skipped, 51 Massive day fetches written to the day cache.

- **After the 2026-11-29 delta removal the body shrinks** (one number fewer per row × 40 rows, no `delta` / `buy` /
  `sell` keys, the approximation sentence gone from every row's title and the ⓘ line). Not re-measured — the
  `--measure` numbers above are the with-delta build; re-run the probe for the new size.

## How to re-run the probe

In a THROWAWAY container (never inside cheetah-market-app-api-1), outside RTH:

```bash
docker run -d --rm --name verify-vprofile --cpus 2 --network cheetah-market-app_default -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -v /Users/ajay/clinet-test/.wt-vprofile/backend:/app -v /Users/ajay/clinet-test/.wt-vprofile/frontend:/frontend -w /app cheetah-api:latest sleep 1800
docker exec -w /app verify-vprofile python -m scripts.watch_vprofile_probe_2026_11_29 --measure
docker exec -w /app verify-vprofile python -m scripts.watch_vprofile_probe_2026_11_29 --fixture --write --out /frontend/src/components/__fixtures__/gajjala_watch_vprofile_2026_11_29.json
docker rm -f verify-vprofile
```

- `--measure` is read-only (cache only, every write method of its db wrapper raises). It EXITS 2 and records nothing
  when `n_real + n_substitute < n_board`. A substitute pair = the newest cached market day before the session whose
  previous market day is cached too, at most `MEASURE_LOOKBACK_DAYS` (10, probe-only) back.
- `--fixture --write` writes the FE fixture through the real `payload.build`: AKAN and FTHM from real cached bars
  (session 2026-11-27, now 17:00 ET) + a synthetic PREVMISS row.
- `--seed` / `--seed --cache-only` — HIS CALL (§7 #12), never run by an executor. `--seed` loads bars NON-force: a
  missing completed day is fetched from Massive and WRITTEN to the 1-minute day cache (the loader's own write).
  `--cache-only` touches no provider and writes no day cache; a name without a cached session day is skipped. Either
  way only `vprofile` is `$set`, only on tile docs of the board session; a None block is never written. Refuses inside
  the pass window or while `VPROFILE_ON` is False.

## HIS CALLs

1. Delta source (D1) — **DECIDED 2026-11-29: no delta** ("Just do the volume profile"). Was: bar direction vs true tick
   delta.
2. Placement (D2) — spread over touched rows (built) vs one price per minute.
3. Cents feed (D3) — ×PRICE_UNIT for every name, 4 dp under $1 (built).
4. Window — previous session 09:30 → now (built) vs today only vs RTH only.
5. Rows / value area — the engine's 40 rows and 70% (a Watch-only count = a new constant).
6. Width — 0.30 of the plot width (desktop and phone alike).
7. Look — the single bar's opacity (0.5, ×0.6 outside the value area) and its neutral grey, dimming, the full-width dashed gold POC line (the same gold as the target / 200 SMA lines — can be
   misread as a target; alternatives: another colour, or the POC line across the profile width only).
8. Y-axis (D5) — **DECIDED 2026-11-29: stretch to fit while 📊 is on** (his pick; was: candle scale unchanged, rows
   clipped, ▲ / ▼). See "What it draws".
9. Toggle (D4) — default ON, one key for board and ⤢.
10. Surfaces — Watch tiles + Watch ⤢ only; the 🚩 / 🧪 card ⤢ is his call.
11. Two POCs — a one-line ⓘ note that the Watch POC ≠ the 🎯 POC, or not.
12. Seed after deploy — `--seed` / `--seed --cache-only` / wait for Monday's first pass (04:00 ET).
13. ✨ placement — directly above the head of the 11-28 / 11-29 cluster.
14. 🔴 Outside Gajjala's playbook, UNMEASURED — shipped as display only, per his ask.

## Tests

- `backend/tests/test_tape_volume_profile_delta_2026_11_29.py` — goldens (byte identity), the one walk, `bar_sides`,
  the spread, the negatives.
- `backend/tests/test_gajjala_watch_vprofile_2026_11_29.py` — window (Monday, after Thanksgiving, DST, the settle rule
  and its mutation proof), stored / served blocks (junk list, duplicate edges served), the tile write, the payload
  (no provider call, NaN-free body), the guards, the probe (pairs, the short-count exit, the cache-only seed, the
  pass-window refusal).
- Delta removal (2026-11-29): BE `test_NEGATIVE_no_buy_sell_delta_word_in_any_served_text_or_constant`,
  `test_NEGATIVE_the_module_code_names_no_side_only_the_engine_function`, `test_NEGATIVE_no_sided_key_stored_or_served`,
  the legacy-block tests, the payload no-sided-key pins; FE one fill for every row (`GgwVolumeProfile.test.tsx`), one
  opacity per VA side and no side field on a rect (`ggwVProfile.test.ts`), the ✨ test (both quotes, no sided word
  outside his quotes); `contracts.mjs` "📊 Watch volume profile" fails on buy / sell / delta / approximation in the ✨
  (his quotes excepted), the layer, `lib/ggwVProfile.ts` code or `vprofile.py` (the engine name excepted). Goldens
  regenerated: `ggwAllRules.golden.json`, `ggwAllRules90.golden.json`, `ggwSiSsr.golden.json` (the ⓘ line).
- Pins moved: `test_gajjala_watch_build_2026_11_15.py` (loaded `$set` + `vprofile`), `test_gajjala_watch_aplus_2026_11_17.py`
  (two row key sets + `vprofile`), `test_gajjala_watch_api_2026_11_15.py` (`info` + `vprofile_text`).
- Stretch to fit (2026-11-29, his pick on HIS CALL #8): `frontend/src/lib/ggwVProfile.test.ts` (`ggwVpPriceRange` +
  junk negatives), `PatternChart.vprofile_stretch_2026_11_29.test.tsx` (📊 off / no profile / no provider →
  byte-identical; junk / inside-range → identical ys; wider → every row unclipped, POC line, no ▲ / ▼, shorter candles,
  tile and ⤢ heights), `GajjalaWatchBoard.vprofile_stretch_2026_11_29.test.tsx` (the real board tile and its ⤢; unticked
  → candles byte-identical to a payload with no profile). Pins moved (marked `PIN MOVED 2026-11-29 (his pick: stretch to
  fit)`): `PatternChart.vprofile_2026_11_29.test.tsx`, `GajjalaWatchBoard.vprofile_2026_11_29.test.tsx`,
  `GajjalaWatchBoard.vprofile_real_2026_11_29.test.tsx` (the ▼ expectations → none).
