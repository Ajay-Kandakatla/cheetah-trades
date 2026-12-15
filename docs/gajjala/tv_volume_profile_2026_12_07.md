# ⇄📊 The served volume profile on the TV chart (2026-12-07)

Ajay 2026-12-07 ~23:30 ET (verbatim): "Also anyway to see volume profile from our Trading view chart?"

Spec: `tvvp` (WP-A `tvvp-core`, WP-B `tvvp-wire`). Frontend only. No backend change, no new request, no new payload key.
**Display only. 🔴 Outside Gajjala's playbook. UNMEASURED.** No alert, gate, seat, sort or push reads it. Every
profile-based entry studied so far is NULL (Watch developing-POC 49% vs ordinary 50%; POC textbook entries all 8 NULL).

## What is drawn, and where

On every 👀 Watch TV-style chart (the default since 12-07), on every TV frame (1m, 5m, 15m, 1h, 1D):

- One row per served price bucket, anchored at the RIGHT edge of the price pane. The longest row is `GGW_VP_WIDTH_FRAC`
  (0.30) of the pane width. Each row is a sell part (red, `VOL_DOWN`) then a buy part (green, `VOL_UP`). The dominant
  side is brighter. Rows outside the value area are dimmer.
- The POC row is outlined in gold. A dashed gold POC line runs across the pane.
- Dotted VAH / VAL lines run across the profile, at the value area's outer row edges.
- A ▲ / ▼ shows only when part of the profile traded off the shown price range (e.g. he dragged the price axis).
- Price region only: never drawn on the volume, RSI or MACD rows.
- Z-order: under the candles, indicators, his drawings, the GG trigger / stop lines and plates, and the crosshair
  (lightweight-charts zOrder `'bottom'`). The faint grid paints over it (engine order).
- No words on the canvas (STANDING declutter rule).

## One engine

- The block is the one the backend already serves on each Watch row (`orderflow/tape.volume_profile_delta`,
  `PROFILE_BUCKETS` 40, `VALUE_AREA_PCT` 0.70, previous session 09:30 → now), parsed once by `parseGgwVProfile`.
  The TV side never re-bins, and there is no second profile per frame.
- Geometry: the House's own `ggwVpGeom`, split into `ggwVpGeomOn` (the y-agnostic body). House output is byte-identical,
  proved by a golden captured before the edit (`frontend/src/lib/__fixtures__/ggwVpGeom_house_2026_12_07.golden.json`).
- Prices map through the candle series' own `priceToCoordinate` / `coordinateToPrice`. The time scale is never touched
  (lightweight-charts 4.2.3 answers 0 for a fractional logical).
- Files: `lib/tvcVProfile.ts` (the only TV file that imports `lib/ggwVProfile.ts`), `components/tvcVProfilePrimitive.ts`.

## Toggle and data path

- The SAME 📊 tick (`ggw.vprofile`, default ON) in the ▾ frames menu governs House and TV. Untick → rows vanish and the
  price scale is exactly as before. No reload.
- Path: board `GgwVpCtx` (includes the 📊 refresh overlay) → `useGgwVpOf(symbol)` → `Tile` → `TvcHost` → `TvcChart`
  → `TvcVProfilePrimitive`. `useGgwVpTile` (House) reads the same `useGgwVpOf` rule.
- The primitive is re-set only when the block object changes (a board re-render hands the same parsed object).

## Stretch to fit

ON, the same as his 11-29 House pick (#8): the profile's whole range is folded into the TV autoscale FIRST
(`tvcVpAutoscale`), then the levels rule (`tvcLevelAutoscale`). This mirrors House `barDomain(bars + vp bar, …, lines)`:
the levels' one-series-height nearness guard sees the stretched range. It never sets `autoScale`: a price axis he
dragged stays where he put it. A wide profile flattens the candles, the same as House.

## What it does NOT do

- No hover numbers on TV (House shows each row's buy / sell on hover).
- No profile on 🚩 / 🧪 card TV charts: cards are not served one (no GgwVpCtx provider there).
  **2026-12-15 (spec aplusvp):** except the 🅰️ Past A+ page — its card GET now serves the Watch's block and the board
  provides GgwVpCtx under the cards' own tick (`ggc.vprofile`, on by default), so its TV and House charts draw it. Every
  other 🚩 / 🧪 card grid is unchanged. See `past_aplus_volume_profile_frontend_2026_12_15.md`.
- No alert, gate, sort, seat, push or rule reads it.

## HIS CALLS

1. Stretch to fit on TV: ON (his House pick), vs TradingView-native (scale untouched, rows clip, ▲ / ▼ show).
2. Hover numbers on TV: none; option = the hovered row's served text in the TV readout line.
3. 🚩 / 🧪 card TV charts: no profile; extending needs a backend serve (House his-call #10 still open).
   2026-12-15: served and drawn on 🅰️ Past A+ only (his ask "Can I get volume profile in past A+ too please default on on
   all the charts"); the other card boards stay without it.
4. Frames: drawn on every TV frame incl. 1h / 1D with the same served window; option = intraday frames only.
5. One 📊 tick for both charts, shared width 0.30 / gold POC constants (House his-calls #6 / #7 open). One change moves both.

## Tests

- `frontend/src/lib/ggwVProfile.geomOn_2026_12_07.test.ts` — House golden (6 cases), `ggwVpGeomOn` == `ggwVpGeom`,
  NEGATIVES (null / NaN y drops a row only, NaN POC → null, bad scale → null).
- `frontend/src/lib/tvcVProfile.test.ts` — scale via the series spy, one engine vs House, stretch + composition with levels,
  constants pinned to `GgwVolumeProfile.tsx`, hexes derived, NEGATIVES.
- `frontend/src/components/tvcVProfilePrimitive.test.ts` — canvas calls per row, POC / VA lines, the REAL night block,
  NEGATIVES (no block, not attached, zero pane, unmappable series, NaN row, volume-row clip, never the time scale).
- `frontend/src/hooks/useGgwVProfile.test.tsx` (`useGgwVpOf`), `TvcMount.test.tsx` (pass-through),
  `TvcChart.test.tsx` ("📊 volume profile 12-07"), `GajjalaWatchTile.tvvp_2026_12_07.test.tsx` (REAL payload → chart prop).

## 2026-12-10 — room for the profile

Ajay 2026-12-10 (verbatim): "also can you add back volume profile to watch list please"

Spec: `tvvp2` rev 2 (WP-A `tvvp2-room`, WP-B `tvvp2-probe-docs`). Frontend only. **Display only. 🔴 Outside Gajjala's
playbook. UNMEASURED** — whether he can read the rows at his grid is NOT measured. Nothing was removed in the code: the
profile was drawn, but at the served 12-bar right gap most of the block sat behind the candles.

### What was looked at before the build (BNAI, DPR 2, one name, deterministic render; no CI applies)

**(a) Same drawing box, profile pixels only — STAND-IN chart** (the scratch probe's own `createChart` with EMA 9 / 21 +
VWAP; NOT `TvcChart`). Contrast = mean max-channel difference, 0–255.

| Box | Chart | Row height px | Contrast alone | Contrast as drawn | Ink surviving | Hidden px |
|---|---|---|---|---|---|---|
| 330×150 | House 5m | 2.00 | 52.9 | 44.2 | 0.84 | 0.0% |
| 330×150 | TV 5m | 1.75 | 54.5 | 49.2 | 0.90 | 2.0% |
| 520×230 | House 5m | 3.05 | 51.8 | 43.1 | 0.83 | 0.4% |
| 520×230 | TV 5m | 3.31 | 52.9 | 48.2 | 0.91 | 1.1% |

The TV rows are not fainter than the House rows. Brightness is not the cause.

**(b) Real `Tile` in a fitted grid cell** (House | TV, same cell):

| Cell px | House profile height | TV price region | TV pane | TV legend text over the chart |
|---|---|---|---|---|
| 825×545 | 273 | 312 | 750×400 | 28 px tall |
| 615×360 | 152 | 167 | 540×214 | 28 |
| 615×268 | 89 | 95 | 540×122 | 28 |
| 490×225 | 63 | 62 | 416×80 | 28 |
| 490×200 (row floor `GGW_FIT_ROW_MIN_PX`) | 46 | 42 | 416×54 | 28 |

Heights match. What differs is what sits on top: the House frame has a fixed 24-hour axis (its right 30% is empty of
candles until about 20:48 ET); the TV chart leaves only `right_gap_bars` = 12 bars. The two-line `.tvc-readout` covers the
top 28 px. Stretch to fit puts BNAI's candles in the top third of the scale.

**(c) STAND-IN chart with a wider gap** (same stand-in as (a); gap 99 at n 232, not the rule below): ink surviving
0.90–0.98 → 0.98–1.00; hidden px 1.4–4.8% → 0.0–0.3%. These two numbers barely move; they do not carry the decision.

**(d) The number that moves: block width behind the candles** = (last candle x − block left x) / block width, floored at 0.

| Source | Today (12-bar gap) | With the room |
|---|---|---|
| Real engine 4.2.3, the rule below, 232 bars, pane 754 px | 82.5% | 0% |
| Same, pane 208 px | 81.4% | 0% |
| Same, pane 1148 px | 82.7% | 0% |
| Formula, n = 30 / 60 / 126 / 180 / 232 / 288 bars | 2% / 42% / 70% / 78% / 83% / 86% | 0% each |

Geometry only: it says where the candles are, not whether he can read the rows.

### The rule

- While a profile is drawn, the right gap grows to the block's width: first view `g = ceil(frac × c0 / (1 − frac))`
  (c0 = bars across with no gap), a later bar list `g = ceil(frac × bars across now)`; never below the served 12.
- `frac` = `GGW_VP_WIDTH_FRAC` (0.30, the same constant as the block); the last candle stops where the block starts.

One switch: `TVC_VP_ROOM` (`lib/tvcVProfile.ts`, HIS CALL #1) — `false` = the 12-07 view. No profile (📊 off, no ctx,
🚩 / 🧪 cards, a zero-volume block) = the served 12-bar gap and today's engine state.

- **Resize lock** — `lockVisibleTimeRangeOnResize: true` while the room is on: a resize scales the bar width so the same
  bars stay (lightweight-charts 4.2.3 `:6802-6837`, `:7178-7207`; default `false` at `:12305`). Without it a 806 → 261 px
  resize leaves 2 candles until the next bar list (up to 60 s open, hours closed).
- **The wait** — the first view's range is QUEUED until the engine's next frame (`:1699-1724`, `:7835-7854`,
  `:11503-11515`, `:12719-12722`); a bar list in that window would read the default bar width. The first view's gap is
  held until a frame callback asked right after the pass runs; `onRange` does NOT clear it (it fires inside the wait,
  `:7230-7239`, `:7754`).

**Floor.** The room needs pane width ≥ 0.5 px × (bars + gap) (minimum bar width 0.5 px, `:12302`): 232 bars → 166 px,
240 (1m) → 172 px, 288 (a full 5m date) → 206 px. Under it the oldest candles leave the left edge and the next bar list
settles the gap at ~31%; never blank. The fitted grid keeps the pane near 345 px (420 px tile). A pane that passes under
the floor and grows back stays slightly zoomed in until a frame switch or remount.

### Measured after the build (`frontend/scripts/tvvp-room-probe.mjs`, 2026-12-10)

Real `Tile`, real engine, the saved BNAI board + bars (12-10 ~23:50 ET), DPR 2, headless Chrome. Block width behind the
candles, TV 📊 on (before = the same run on the 94ffc6e9 tree):

| Cell | Frame | Phase | Pane | Before | Now | Last candle x / block left px |
|---|---|---|---|---|---|---|
| 825×545 | 5m | P1 first paint | 750×400 | 83.1% | 0% | 523.5 / 525.0 |
| 615×360 | 5m | P1 | 540×214 | 83.0% | 0% | 376.5 / 378.0 |
| 615×268 | 5m | P1 | 540×122 | 83.0% | 0% | 376.5 / 378.0 |
| 490×225 | 5m | P1 | 416×80 | 82.4% | 0% | 290.0 / 291.2 |
| 490×200 | 5m | P1 | 416×54 | 82.4% | 0% | 290.0 / 291.2 |
| 420×200 (narrowest fitted cell) | 5m | P1 | 346×54 | 82.7% | 0% | 241.0 / 242.2 |
| 825 → 490, no new bar list | 5m | P2 | 416×400 | 69.6% | 0% | 290.0 / 291.2 |
| 490 → 825 | 5m | P2 | 750×400 | 83.1% | 0% | 523.5 / 525.0 |
| remount from the cache | 5m | P3 | 750×400 | 83.1% | 0% | 523.5 / 525.0 |
| 825×545 | 1m | P1 / P2 / P3 | 750×400 | 83.8% | 0% | 522.5 / 525.0 |
| 420×200 | 1m | P1 | 346×54 | 83.1% | 0% | 240.5 / 242.2 |

Every 📊-on tile: last candle within 1.5 px of the lib's expected x, profile pixels > 0 right of it. NEGATIVE 📊 off:
profile pixels 0, candles unchanged — all 22 House and TV 📊-off tiles deep-equal to the 94ffc6e9 tree. Engine
scenarios (`--engine`): resize with the lock keeps all 232 candles at a 30.4–30.7% gap (lock off: 2 candles); three bar
lists before one frame keep the last candle at 525.1 ≤ block left 527.8 (no wait: 665.7, 138 px inside the block); his
61-bar zoom is kept through 1200 → 928 (lock off: 46.6 across); above the floor every pane 188–284 px holds a 30.5–30.9%
gap with every candle in view. Mutation `TVVP_PROBE_EXPECT=noroom` exits 1.

Probe inputs (probe only, not rules): the row copy has its served lines emptied and the TV overlays (EMA 9 / 21, VWAP)
off — both paint over the candles in the candles' own or a red-dominant hue; the volume row stays, so the price region is
the default one. A candle pixel = within channel distance 8 of `GGRC_UP` / `GGRC_DOWN` (any run ≥ 1 device px: BNAI's
flat after-hours bars, high = low, draw 1–2 device px tall); a profile pixel = green- or red-dominant right of the last
candle inside the block.

Declared deviations from spec tvvp2 §4 WP-B (probe only; the app is unchanged by them):

- **Indicator set** (`scripts/tvvp_room_probe/entry.tsx`, `PROBE_INDS`): EMA 9, EMA 21 and VWAP are OFF, so the probe
  does NOT measure his default indicator set. The price region is unchanged (`tvcPaneLayout` reads RSI / MACD only, the
  volume row stays). With the overlays on, the lines are drawn over the last candles and EMA 9's yellow passes the
  red-dominant profile test.
- **How Chrome runs** (`scripts/tvvp-room-probe.mjs`, `runChrome`): headless Chrome driven over the DevTools socket in
  REAL time, polling `#tvvp-out` every 500 ms — NOT `--virtual-time-budget` + `--dump-dom` as the spec's step 1 says.
  Under virtual time `requestAnimationFrame` stopped after two frames (measured 2026-12-10), and the engine draws and
  applies a queued range only in its rAF.
- **Candle run**: ≥ 1 device px (spec amended 2026-12-11 from ≥ 3 px; the flat after-hours bars above).

### How to re-run

```bash
cd frontend
node scripts/tvvp-room-probe.mjs --engine
curl -s -H "X-User-Email: <owner e-mail>" http://127.0.0.1:8000/chart-maps/gajjala-watch > /tmp/watch.json
curl -s -H "X-User-Email: <owner e-mail>" "http://127.0.0.1:8000/chart-maps/tvc/bars/BNAI?tf=5m" > /tmp/tvc_5m.json
curl -s -H "X-User-Email: <owner e-mail>" "http://127.0.0.1:8000/chart-maps/tvc/bars/BNAI?tf=1m" > /tmp/tvc_1m.json
node scripts/tvvp-room-probe.mjs --board /tmp/watch.json --bars5 /tmp/tvc_5m.json --bars1 /tmp/tvc_1m.json --symbol BNAI
```

A "before" run: `git archive 94ffc6e9 frontend/src | tar -x -C <dir>`, then add `--src <dir>/frontend/src`; feed its
`result.json` back with `--baseline <file>`. Outputs go to the OS temp dir, never the repo. Inputs are never committed.

### What was NOT measured

- His screen: his window size, his per-screen pick, his frames, his indicator set (gate G0, main session).
- Readability: whether he can read 40 rows at his grid. At the 200 px row floor the price region is 42 px — rows about
  1 px each on both charts. The room makes the block visible, not large.
- How often a row's profile is null for one board read (each one resets the zoom twice).

### Costs

- Candles get 70% of the pane while 📊 is on. Zoom resets once when 📊 is ticked or unticked.
- The resize behavior differs by 📊: on = the same bars stay; off = today's (bar width stays).
- The legend covers the top 28 px of the whole candle strip once the candles end at 70%.

### HIS CALLS (2026-12-10)

1. **Room on the TV chart while 📊 is on** — built ON (`TVC_VP_ROOM`). Cost: candles use 70% of the width. OFF = the 12-07
   view, profile behind the candles. Asked together with #2.
2. **TV legend** — with the room, the two-line legend (x 4 → 60 px short of the right edge) covers the top of the whole
   candle strip. Leave it, stop it at the block's left edge (drops C / V words on small cards), or show it on hover only.
3. **Brighter rows** — `GGW_VP_OPACITY` .28 / `GGW_VP_OPACITY_DOM` .5 / `GGW_VP_OUT_VA_DIM` .6 are shared with House; any
   change moves both.
4. **Stretch to fit on TV** — kept (his 11-29 pick). It squashes candles when the two-day profile is much taller than
   today's range (BNAI: candles in the top third). Option: TV keeps the candle scale and clips the profile with ▲ / ▼.
5. **Room on 1h / 1D too** — built on every frame; option: 1m / 5m / 15m only.
6. **Exact House gold on TV** — TV POC `#c9a227`, House `--gold`; TV VA `#94a3b8`, House rgb(135,142,152). Leave, or read
   the CSS variables at run time.
7. **Grid density** — at 16–20 per screen no 40-row profile reads well on either chart; fewer per screen or ⤢ is his pick.
8. **Existing, not changed:** every bar update re-applies the right gap, which snaps a scrolled-back TV chart to the
   newest bar. Fix or leave.
9. **The ⓘ line** (`info.vprofile_text`, served) does not mention the room. Adding a sentence = backend + cron deploy.
10. **Resize lock only while 📊 is on** — so a chart with no profile behaves as today. Option: lock every TV chart (changes
    today's resize on 🚩 cards too).
11. **Zoom on 📊 tick / untick** — built: back to the first view. Option: keep his zoom and only move the gap (the room is
    then right only from the next bar update).

### Files

`frontend/src/lib/tvcVProfile.ts` (`TVC_VP_ROOM`, `tvcVpFirstGap`, `tvcVpLiveGap`, `tvcVpPassGap`),
`frontend/src/components/TvcChart.tsx` (the candles pass, the lock, the wait), their tests, and the probe
`frontend/scripts/tvvp-room-probe.mjs` + `frontend/scripts/tvvp_room_probe/{entry.tsx,engine.ts}`.
