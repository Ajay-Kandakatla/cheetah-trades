# 📊 Volume profile with delta on every 👀 Watch chart (2026-11-29)

> **2026-12-07 — also on the TV chart.** Since 12-07 the same served block also draws on the TV-style chart (the default
> on 👀 Watch), same 📊 tick, same geometry, same stretch to fit → [tv_volume_profile_2026_12_07.md](tv_volume_profile_2026_12_07.md).
> Nothing about the House chart changed.

> **2026-12-01 — buy / sell split BACK.** Ajay 2026-11-30: "On volume profile can we show buy vs sell at that level?" and
> 2026-12-01: "ok anyway for us to differentiate and also tell sellers vs buyers with green and red on the charts?". His
> new word supersedes the 2026-11-29 "Ignore the delta": the volume-only commit 041492f9 is undone, so the sections below
> (the 2026-11-29 sided build) describe what is live again. Still the 1-min bar-direction approximation, display only,
> UNMEASURED; true tick delta is not proposed.


Spec: `vprofile` revision 2. Branch `feat/watch-volume-profile-2026-11-29`. Display only. **UNMEASURED. Not advice.**

**Scope: 🔴 outside Gajjala's playbook.** Ajay asked for it anyway. No alert, push, gate, sort, filter, lane or trade
reads it.

## His words

Ajay 2026-11-29 (Sun), verbatim:

> "Can you draw me a volume profile with Delta please on our charts in watch list from Previous day market open to
> current please? Like the one on Trading view"

## What it draws

On the right side of every 👀 Watch chart (each ticked frame: 1-min, 5-min, 15-min; the dense one-chart tile; the
compact tile; the Watch's ⤢) a sideways histogram: the volume traded at each price in `PROFILE_BUCKETS` (40) rows.

- Each row is split green (buying) and red (selling). The side that won the row is drawn brighter.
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
- Hover a row for its numbers; hover the POC line for the POC and the value area. No text sits on the tile face — the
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

- **Delta (D1)** — an APPROXIMATION from 1-minute bars (`orderflow.tape.bar_sides`): a minute that closed above its open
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
  the shared walk; prices at 2 dp like `volume_profile`. Keys `PROFILE_DELTA_KEYS`.

`chart_maps/gajjala_watch/vprofile.py` — the Watch wrapper: `window_of`, `compute` (THE one engine call), `tile_block`
(fenced), `served`, `rules_line`. Kill switch `VPROFILE_ON`. It imports only stdlib + pandas at the top.

The Watch POC is not the 🎯 POC tab's POC for the same name: a different window (previous open → now vs one session)
and a different placement (range-spread vs one price per minute). That is expected.

## Storage and payload

- **Writer** — `build.tile_update` (the minute loop, from the `fr.raw` 1-minute frame it already holds) `$set`s
  `vprofile` on every LOADED write while `VPROFILE_ON` (None when no usable bar — it replaces a stale block). A
  non-loaded write never touches it, so the last good profile stays and is served stale. `card_frames._on_demand_1m`
  also runs `tile_update`; it computes and discards a profile (~2–4 ms, only on a ⤢ GET of a name off the Watch).
- **Stored block** (`STORED_KEYS`): `rows` (all n rows `[lo, hi, buy, sell]`, non-decreasing price, whole shares),
  `poc_i` / `val_i` / `vah_i` (indices into rows), `poc` / `val` / `vah` / `lo` / `hi` (prices ÷ PRICE_UNIT at PX_DP),
  `buy` / `sell` (whole shares), `bars`, `from_et` / `to_et` (ET "YYYY-MM-DD HH:MM"), `prev_session`, `prev_missing`,
  `px_dp`, `method` = `bar_direction_1m`. Any non-finite number → no block (never a NaN stored).
- **Board GET** — `payload._build` serves each row's `vprofile` (`SERVED_KEYS` = stored + `delta`, `as_of`, `stale`,
  `title`, `row_text`, `poc_text`, `off_text`) from the ONE tile read it already makes — no provider call, no extra
  read. `null` on a pending row / no block / a junk block. Key ABSENT on every row while `VPROFILE_ON` is False.
  `info.vprofile_text` = `vprofile.rules_line()` (None while off).

## Toggle

`ggw.vprofile` in this browser's storage, default ON (absent = on; only '0' is off). One key for the board AND ⤢. The
📊 item sits in the existing ▾ frames menu ("📊 Volume profile"). A tick never re-GETs, POSTs or writes the link.

## Surfaces

- **In:** 👀 Watch board tiles (every ticked frame, the dense tile, the compact tile) and the Watch's ⤢.
- **Out (unchanged):** 🚩 Gajjala's / 🧪 Audited card grids and their ⤢, 🎯 POC tab, 📅 runner chart, 🎬 Replays, the
  retired 1-min page, Signal Lab, every Chart Maps board.
- **2026-12-15 (spec aplusvp) — + 🅰️ Past A+:** every Past A+ chart now draws this SAME served block, on by default
  under its own 📊 tick (`ggc.vprofile`). The card GET (`card_frames.py`, the fourth importer of `vprofile.py`, a
  reader of `served` only) serves the Watch tile's stored block, or the block `_on_demand_1m` used to discard. A Watch
  block that stopped loading is served `null` there (never drawn old). See `past_aplus_volume_profile_2026_12_15.md`.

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

1. Delta source (D1) — bar direction (built) vs true tick delta (cost above; not built).
2. Placement (D2) — spread over touched rows (built) vs one price per minute.
3. Cents feed (D3) — ×PRICE_UNIT for every name, 4 dp under $1 (built).
4. Window — previous session 09:30 → now (built) vs today only vs RTH only.
5. Rows / value area — the engine's 40 rows and 70% (a Watch-only count = a new constant).
6. Width — 0.30 of the plot width (desktop and phone alike).
7. Look — opacities, dimming, the full-width dashed gold POC line (the same gold as the target / 200 SMA lines — can be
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
- Pins moved: `test_gajjala_watch_build_2026_11_15.py` (loaded `$set` + `vprofile`), `test_gajjala_watch_aplus_2026_11_17.py`
  (two row key sets + `vprofile`), `test_gajjala_watch_api_2026_11_15.py` (`info` + `vprofile_text`).
- Stretch to fit (2026-11-29, his pick on HIS CALL #8): `frontend/src/lib/ggwVProfile.test.ts` (`ggwVpPriceRange` +
  junk negatives), `PatternChart.vprofile_stretch_2026_11_29.test.tsx` (📊 off / no profile / no provider →
  byte-identical; junk / inside-range → identical ys; wider → every row unclipped, POC line, no ▲ / ▼, shorter candles,
  tile and ⤢ heights), `GajjalaWatchBoard.vprofile_stretch_2026_11_29.test.tsx` (the real board tile and its ⤢; unticked
  → candles byte-identical to a payload with no profile). Pins moved (marked `PIN MOVED 2026-11-29 (his pick: stretch to
  fit)`): `PatternChart.vprofile_2026_11_29.test.tsx`, `GajjalaWatchBoard.vprofile_2026_11_29.test.tsx`,
  `GajjalaWatchBoard.vprofile_real_2026_11_29.test.tsx` (the ▼ expectations → none).

## 2026-12-01 — 📊 on-demand refresh button (spec vpbtn)

- The bottom-of-card "📊 Volume profile" button recomputes ONE name's profile now: see
  `docs/gajjala/watch_vprofile_refresh_2026_12_01.md` (`POST /chart-maps/gajjala-watch/vprofile/{symbol}`, the writer
  `backend/chart_maps/gajjala_watch/vp_refresh.py`).
- **C1 cron note:** the minute loop that writes this block runs in the CRON container (`_spawn_watch`,
  `chart_maps/gajjala/run.py`). A deploy of `api frontend` only leaves cron on the old 3-long (volume-only) rows, which
  `VP.served` rejects → no profile in window. Every deploy of this feature rolls `api frontend cron`.
