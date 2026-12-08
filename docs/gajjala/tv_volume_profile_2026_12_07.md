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
- No alert, gate, sort, seat, push or rule reads it.

## HIS CALLS

1. Stretch to fit on TV: ON (his House pick), vs TradingView-native (scale untouched, rows clip, ▲ / ▼ show).
2. Hover numbers on TV: none; option = the hovered row's served text in the TV readout line.
3. 🚩 / 🧪 card TV charts: no profile; extending needs a backend serve (House his-call #10 still open).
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
