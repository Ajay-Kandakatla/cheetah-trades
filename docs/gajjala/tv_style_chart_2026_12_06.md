# ⇄ TV-style chart on our Massive bars — 👀 Watch cards + 🚩 Gajjala cards (2026-12-06)

Canonical doc. Spec: `tvchart` rev 2 (planner 2026-12-06). Backend detail (endpoint, payload, windows, cache):
`docs/gajjala/tv_style_chart_backend_2026_12_06.md`.

**Display only.** Nothing here pushes, alerts, seats, gates, sorts, or changes a rule / trigger / stop / track record.
**UNMEASURED** — the chart proposes no signal and no number to trade on.

## The ask, verbatim

Ajay 2026-12-06 ~23:00 ET Sun: "Since we have full night trading enabled.. Can you actually use Traderview charts please.
Give me a toggle for traderview.. I will add the indicators manually. but I want you to hook up our massive data in to
trader view."

His answers (as relayed by the launching session): chart = "TV-style on Massive" (lightweight-charts, our Massive bars
incl. the overnight session, an indicator menu he adds from, horizontal line / trend line / delete / clear, picks
remembered). Where = "👀 Watch cards" and "🚩 Gajjala board cards".

## What it is / is not

- **Is**: a TradingView-*style* chart drawn in the app with lightweight-charts v4 (already a dependency), fed by ONE new
  owner-gated endpoint (`GET /chart-maps/tvc/bars/{symbol}?tf=&before=`) that reads Massive's native aggregates at request
  time, `adjusted=true`, never the per-day minute cache. Frames 1m · 5m · 15m · 1h · 1D. Overnight (20:00–04:00 ET) bars
  are shown and shaded.
- **Is not**: the licensed TradingView Charting Library (closed to him — `docs/tradingview_charting_library.md`), not
  `/tv/udf/*`, not any TradingView-hosted script. The `TV ↗` button (a link to his tradingview.com) stays as it is.
  Wording: "TradingView-style", never "TradingView chart".

## Where the chip is and who sees it

- `⇄ TV` = a small button in the top-left corner of each card's chart area, on the shared tile
  (`components/GajjalaWatchTile.tsx` → `components/TvcMount.tsx`). It is placed AFTER the frames and BEFORE the ▶ Rules
  panel, positioned absolutely with no z-index (`styles/tvcMount.css`): it takes no room, adds no flex gap, paints over
  the chart and under the ⋯ drawer and the run panel. With a mouse it shows while the card is hovered or holds focus; on
  a phone (no hover) it is always shown, dimmed.
- Click → that card's charts become the TV-style chart (`tvc-wrap-SYM` / `tvc-host-SYM`); `⇄ House` brings the card's own
  frames back. The `all` switch in the chart toolbar flips every card; a card flipped back stays House.
- **Who** — owner only, and the chip is not DRAWN for anyone else (fails closed, `useTvcAllowed`): not denied by the
  server, AND (`TVC_AUDIENCE === 'signed_in'` OR a 👀 Watch tile OR the ➕/➖ Watch list already answered `ok`).
  - The 👀 Watch is served to the owner only and passes `siNote` to its tile and its ⤢ → the chip shows at once.
  - On the 🚩 card grid / card view the chip reads the ➕/➖ list store PASSIVELY (`useGgwListPhase`) — it never starts
    that GET; the cards' own ➕/➖ buttons already ask. Until that answer lands (idle / loading) no chip, and a card he
    left "on" draws the House chart for that moment, then flips. A non-owner's answer is `hidden` → never a chip.
  - An `owner_only` answer from the bars endpoint → `tvcDeny()` for this page load → no chip anywhere.
- A classic small card (👀 Watch layout switched off) has no chip on the card itself; its ⤢ view has it.
- A pending tile (no frames) is untouched — no chip, no TV chart.
- The chart is mounted only while its box is in / near the window (one IntersectionObserver per box, `GGW_NEAR_MARGIN`;
  no observer → mounted), so chart instances ≈ cards on screen. It loads as a lazy chunk (`lazyWithReload`); the
  waiting box already carries `⇄ House`. A chart that throws shows "The TV-style chart could not be drawn." with
  `⇄ House` and `↻` on that card only — the page stays up.

## Bar time (the stamp rule)

Shipped: a bar is marked with the time it **CLOSES** (`TVC_STAMP = 'end'`, the house rule — same as the card beside it):
the 5-minute bar marked 09:35 covers 09:30–09:35. The toolbar says "bar time = close · ET"; hovering a bar prints its
exact range ("09:30–09:35 ET"), so the readout is right under either stamp. TradingView / thinkorswim mark the START —
HIS CALL #1. 1D bars are never shifted. 1h bars are clock hours (the 09:00 bucket mixes pre-market and the open), like
the house 60-minute frame — HIS CALL #7.

## Indicators (added by him; starts with volume only — HIS CALL #6)

Computed in the browser from the served bars (`lib/tvcIndicators.ts`); every length and colour editable; remembered.

| Indicator | Default when added | Formula |
|---|---|---|
| EMA | 1st `EMA_FAST` (9, house yellow), 2nd `EMA_SLOW` (21, house purple), then 50, 200 | `lib/ema.emaSeries` (SMA seed — TradingView's `ta.ema`) |
| SMA | 20 | plain rolling mean, null before `len` |
| VWAP | `GGRC_VWAP_COLOR` | Σ(typical × v) / Σ v, typical = (h + l + c) / 3, restarted at each ET date's first non-overnight bar; 🌙 bars not counted; 1D → none |
| Bollinger | 20 / 2 | mean ± mult × population standard deviation |
| RSI | 14 | Wilder (first average = simple mean of the first `len` changes) |
| MACD | 12 / 26 / 9 | EMA(fast) − EMA(slow); signal = EMA(signal) of the MACD values |
| Volume | `VOL_UP` / `VOL_DOWN` by candle | the served bar volume |

RSI and MACD draw on their own sub-scales inside the one chart (lightweight-charts v4 has no panes — HIS CALL #4). Below
a chart box of `TVC_SUB_MIN_BOX_PX` (200 px — HIS CALL #13) they are not drawn; the menu says "not drawn at this size —
open ⤢" and their values still print in the readout.

### VWAP wording — "VWAP (from these bars)"

This is the house RULE (from 04:00, pre + regular + after-hours — `gajjala_watch/vwap.py:95`) applied to THE BARS ON
SCREEN, so it is NOT the house 1-minute line. Measured Fri 2026-12-04, 04:00–20:00 (planner probe
`scratchpad/tvchart/planner/vwap_daily_probe.py`), a 5-minute-bar VWAP vs the same formula on 1-minute bars:

| Name | Largest gap | Median gap | At the last bar |
|---|---|---|---|
| MU | 0.068% (04:10) | 0.007% | 0.003% |
| JEM | 1.468% (04:10) | 0.534% | 0.417% (1.6601 vs 1.6533) |

One day, two names. Which VWAP he wants is HIS CALL #9.

## Drawings + the one-basis rule

- Horizontal line (one click), trend line (two clicks, Esc cancels), click to select, 🗑 / Delete removes, Clear all is
  two-step. Anchors are the bar START (epoch seconds) + price → the same line on every frame.
- Drawings are prices: after a split they belong to the old share count. The server sends ONE `basis` per symbol (the
  same on all five frames — the latest applied split's key, `""` for none, `null` for unknown). A drawing set is hidden
  (never rescaled, never drawn) ONLY when both sides are known and the served split is LATER than the one the lines were
  drawn on; the draw menu then says "N drawings from before the split — not drawn" + Clear. Unknown on either side, the
  same split, or an older one (aged out of the 2-year answer) → shown.

## What is remembered (this browser, localStorage — HIS CALL #3)

`tvc.mode` (per-symbol on/off + the all-cards switch — ONE memory for 👀 Watch, 🚩 cards and ⤢), `tvc.indicators`
(global), `tvc.drawings` (per symbol, newest 300 symbols), `tvc.tf` (one last-used frame). A private window keeps the
choice for the visit. His Mac and his iPhone do not share them. No email, no server call, nothing about the owner in the
bundle.

## Splits

Bars are read `adjusted=true` at request time (never the day cache, which keeps a completed day on the old share count).
The server checks the latest in-horizon split per symbol (the next market day is inside the horizon, so a Monday split is
checked on the weekend): adjusted → "🔀 … earlier bars are on the new share count"; not adjusted yet → "🔀 … a jump at that
date is the share count, not a move". A 🔀 line marks the first bar on or after the split date. In the browser, when a
live read's overlap shows EVERY compared close changed, the scroll-back is dropped and the chart says so (a late print on
one bar is spliced, not read as a split).

## Overnight

**Extended hours and 🌙 overnight are ALWAYS drawn.** Pre-market, after-hours and the 20:00–04:00 ET overnight session
are on by default and there is NO regular-hours-only mode — nothing to switch on, nothing to switch off (Ajay
2026-12-06 noted TradingView hides them by default; here they are never hidden).

20:00–04:00 ET bars carry `s: "on"` and are shaded darkest (🌙 overnight), pre-market and after-hours lighter; a bar at
or after 20:00 belongs to the NEXT MARKET DAY's trade date — a Friday 20:00 bar is Monday's, not Saturday's (day lines
labelled "Mon 12-07"). Day lines are dashed and drawn on the intraday frames only — **1D shows no day lines** (every 1D
bar is its own day; `tvcSessionsPrimitive.setData` skips them when the frame is 1D).

**No live tick 20:00–04:00 — the 🌙 candle moves once a minute** (on the 60 s read, `GG1M_CADENCE_SEC`). The house live
reducer drops prints outside 04:00→20:00, so overnight the forming candle moves once per read. Faster is HIS CALL #8.

## Live tick (between reads)

A print inside the last bar's bucket moves that bar: close moved, high / low widened, volume untouched.
- **1D: a print never starts a new bar.** A print on a later ET date waits for the read; there is no synthetic daily
  candle.
- **Every intraday frame (1m / 5m / 15m / 1h): a print in a later bucket opens that bucket's bar ONLY when that WHOLE
  bucket ends at or before the served `tick_until`** (the first session edge after the last bar's start); otherwise the
  chart waits for the 60 s read. So a 1h bar CAN be opened inside one session (10:00 regular, an 11:02 print → a new
  11:00 bar; 05:00 pre, a 06:10 print → a new 06:00 pre bar), but the 1h buckets that touch an edge are never invented:
  09:00 (straddles 09:30), 16:00 (13:00 on a half day), 20:00 and 04:00.

## History pages

Drag left → one older page per ask (`before` = the oldest held bar start). The warm page (asked right after the first
live answer only when an indicator needs warm-up — HIS CALL #15) is ONE per (symbol, frame) for the life of the page:
a card scrolled back into the window or a frame flipped back does not ask again. Exception: a warm page ABORTED in flight
(the card unmounted, the frame or symbol changed before any answer) loaded nothing, so the next mount asks it once. An
answer, a refused answer or a real failure keeps it asked (no loop).

## Refix 2026-12-07 (doc note)

Four behaviours written above after the refix round: (a) 1D has no dashed day lines; (b) the warm history page is one per
(symbol, frame) for the life of the page, re-asked only if aborted in flight (`hooks/useTvcBars.ts`); (c) a live print opens a new
intraday bar only when that whole bucket ends at or before `tick_until` (so 1h 09:00 / 16:00 / 13:00 half day / 20:00 /
04:00 are never invented); 1D never makes a bar (`lib/tvcBars.ts` `tvcApplyTick`); (d) the overnight trade date is the next
market day (Friday 20:00 → Monday). Also stated plainly: extended hours and 🌙 overnight are always drawn — no
regular-hours-only mode. Display only; no rule, gate, stop or alert changed. UNMEASURED.

## A TV card does not draw the card's trigger / stop / zone marks

The TV-style chart draws bars, his indicators and his lines ONLY. The served trigger / stop / zone / volume-profile /
pullback marks, the EMA-cross dot, the `held` chip and the uptrend caption stay on the House chart — `⇄ House` brings
them back. With `all` on, the whole 👀 Watch is without them; the switch's title says so. HIS CALL #14.

## His calls

0. Is this the ask (relayed, not seen first-hand by the planner). 1. Bar time: close (shipped) vs start. 2. Who: owner
only (shipped) vs every signed-in 🚩 reader (backend `READERS` + frontend `TVC_AUDIENCE` move together). 3. Picks in this
browser vs server-side. 4. RSI / MACD sub-scales vs real panes (v5). 5. Chip shape. 6. Start with volume only vs 9 / 21
EMA + VWAP. 7. 1h clock hours vs 09:30 / 16:00 cuts. 8. Windows and 60 s cadence; no overnight tick. 9. Which VWAP.
10. Wheel scrolls the page on cards; zoom only in ⤢. 11. The house day cache keeps split names on the old share count
(found, not touched). 12. Keep or rename the `TV ↗` link. 13. The 200 px sub-pane floor. 14. A TV card without the card's
marks. 15. One history page at open only when an indicator needs warm-up.

## Files

`components/TvcMount.tsx` (chip, host, boundary, allowed hook) · `styles/tvcMount.css` · the three Tile hunks in
`components/GajjalaWatchTile.tsx` · `components/TvcChart.tsx`, `TvcToolbar.tsx`, `tvcSessionsPrimitive.ts`,
`tvcDrawingsPrimitive.ts`, `hooks/useTvcBars.ts`, `styles/tvc.css` · `lib/tvcBars.ts`, `tvcIndicators.ts`,
`tvcDrawings.ts`, `tvcStore.ts` · `useGgwListPhase` in `lib/ggWatchList.ts` · backend `chart_maps/tvc_bars.py`.
Tests: `components/TvcMount.test.tsx`, `components/GajjalaWatchTile.tvc_2026_12_06.test.tsx` (+ each package's own).

## Refix 2026-12-07 (live checks on pounce)

- **Row collapse:** on the 🚩 card grid a TV chart now keeps the house frame floor (`--ggc-frame-min`, `GGC_FRAME_MIN_PX`) under its toolbar and readout (styles/gajjala.css), so a row where every card is on TV no longer shrinks the chart and spills the readout onto the card's words.
- **Day labels at the pane bottom:** the readout owns the top-left.
- **Half-bar x = 0:** lightweight-charts 4.2.3 `logicalToCoordinate` returns 0 for any non-integer logical. Shading, day lines, 🔀 lines and drawing anchors at half-bar edges all landed at x 0. Both primitives now ask the engine for whole bars by candle time and add the fraction in bar spacings (`lib/tvcBars.tvcPosToX`, `tvcBarXMapper`). The house runner chart's `components/sessionsPrimitive.ts` had the same bug (no pre/after-hours shade, no day line) and takes the same whole-bar rule.
