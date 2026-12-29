# 🥇 Luk cards chart like 🚩 Gajjala's, with each setup's own moving averages (2026-12-23)

Spec: SPEC lukcharts rev 2 (2026-12-23), revised after an 18-finding critique (C1–C18). Branch
`feat/luk-strategy-charts-2026-12-23`. Tag: 🔴 outside Gajjala's playbook (Luk's tab).

**Display only.** No Luk rule, gate, state, count, ledger row or alert changes. `LUK_PUSH_MODE` stays `"shadow"`
(`backend/chart_maps/luk/constants.py`). Nothing here says a setup pays. Not advice.

## The ask, verbatim

Ajay, 2026-12-23:

> In LUK can you give me a page like Gajjalas charts. These charts are hard to follow the trend

His answer to "which":

> I need base on strategy.. like for short he said it need to be blow 50 day ma i was see that too with the correct moving averages on the charts

Deploy:

> As soon as it's tested

## What changed, in one paragraph

Every 🥇 card (long and ↓ short) now draws through the same 👀 Watch tile the 🚩 cards use: the session from 04:00 on
the 5-minute frame, a ▾ frames pick (Daily · 60-min · 5-min · 1-min), ⤢ to enlarge, volume, and the card's own
buttons in its head (promo chip, SEPA link, ➕ 👀 Watch, ➕ Signals; TV ↗ and Yahoo ↗ come with the tile). On top, each
setup draws **the averages its own rule reads**, each named with its frame and period. A card without the new
`chart` block draws exactly the old card.

## "50 day ma" — the line is the daily 50 EMA

Luk's rule uses the **EMA**. You said "50 day ma"; the line on the short card is the **daily 50 EMA**
(`LC.LUK_SHORT_BREAK_EMA`), the same number the short rule read. Every daily average Luk's facts hold is an EMA
(`ewm(span, adjust=False)`, `luk/daily.py`), spans `LD.EMA_SPANS` (9, 21, 50, 150 — parsed from `FACT_KEYS`).

## What each setup's chart draws

| setup | the rule reads (constant) | 5-min face (no request) | after a frame is ticked / ⤢ |
|---|---|---|---|
| ↩️ pullback reversal | daily 9 EMA (`LC.LUK_PULLBACK_DAILY_EMA`); hourly 9 / 21 EMA (`LC.LUK_HOURLY_EMAS`, value by `LB.hourly_ref`) | 5-min 9 / 21 EMA, trigger + stop, **daily 9 EMA** level, ▲ on the flush candle; legend: daily 9 EMA (value, prior close % from it), hourly 9 / 21 EMA "on the 60-min frame", daily 50 / 150 (tier) | 60-min: ten sessions (`LC.LUK_HOURLY_SESSIONS`) of hourly candles with the **hourly 9 / 21 EMA** curves; Daily: 130 days (`board.BARS_DEFAULT`) with daily 9 / 21 / 50 / 150 EMA curves; hourly 9 / 21 levels "at the flush" on the 1-min / 5-min frames and in the legend |
| 🔔 opening range high | first 1-minute candle high = the trigger (`LC.LUK_ORH_CANDLE_MIN`); 5-minute candles after it (`LC.LUK_ORH_SWITCH_MIN`) | same base + "ORH" on the first regular 5-min candle; legend: first 1-minute candle high = the trigger, 5-minute candles from 09:35 | 1-min: "ORH" on the first 1-minute candle; Daily as above |
| 📦 inside day | yesterday's high / low, the day before's range (facts `prev_high`, `prev_low`, `prev2_high`, `prev2_low`) | same base + yesterday's range band + day-before high / low lines | Daily as above |
| ↘️ pullback short | daily 50 EMA lost (`LC.LUK_SHORT_BREAK_EMA`); daily 9 and 21 EMA, the rally levels (`LC.LUK_SHORT_PULLBACK_EMAS`); trigger frame `LC.LUK_SHORT_TRIGGER_FRAME` | same base + **daily 50 EMA**, daily 9, daily 21 levels, nearest first, ▼ on the rally candle; legend "daily 50 EMA x · prior close y% under it" | Daily: price under the 50 EMA curve, 9 under 21 |
| 🎢 parabolic short | weekly 9 EMA (`LC.LUK_WEEKLY_EMA`, fact `weekly_ema9`); open-anchored VWAP on 1-minute (`LC.LUK_PARABOLIC_TRIGGER_FRAME`, `SH.rth_vwap`) | the 5-min face AND its own 1-min frame (loaded for this card) with 1-min 9 / 21, **anchored VWAP**, the weekly 9 EMA level, the live now line | Daily: candles + daily curves; the weekly 9 EMA in the legend only |
| every card (tier) | daily 50 and 150 EMA (`LC.LUK_TIER_EMAS`) | legend only | curves on the Daily frame |

The setup → averages map lives in ONE place, `luk/charts.py` `rule_mas`, read at call time from the constants above.
No period is typed anywhere else.

## The visual rule

**Colour = the period (9 yellow, 21 purple, 50 blue, 150 pink); a solid curve = this frame's own EMA; a dashed level =
a higher frame's EMA, its frame named in the label — and a level only on a frame that holds today's bars alone.**

Labels read "frame + period": "daily 50 EMA 24.10", "5-min 9 EMA", "hourly 21 EMA". The 50 and 150 colours are the
existing `--cm-vcp` (blue) and `--cm-pink` variables — no new colour.

*2026-12-28:* the 50 EMA **curve** is now orange and every frame draws its own 50, with chips to switch 9 / 21 / 50; the flat
"daily 50 EMA" **level** stays blue and dashed. See `docs/chart_maps/ema_9_21_50_overlay_2026_12_28.md`.

## Where the data comes from — nothing is written

- **The board** (`GET /chart-maps/luk`) serves ONE new tile key, `chart`, built only from facts the pass already stored
  (daily / weekly EMAs, prior close, yesterday's range, the read's own stamps). No new fetch on the board request.
- **Other frames** come from ONE new read-only GET per card, `GET /chart-maps/luk/frames/{symbol}?setup=…&tfs=…`,
  asking only for the frames that card draws, made only when such a frame is ticked (or ⤢ opens) and the card is in
  view. One request in flight at a time, dropped after one card-poll interval.
  - Completed minute days are **READ** from the minute cache only; a day missing from the cache is skipped, never
    fetched.
  - Today's minutes are fetched once and **dropped** (never `_mongo_put_day`, never `load_intraday`).
  - The daily bars are fetched with `closed_daily_frame(…, use_cache=False)` and **dropped** (never `fetch_frame`,
    never `load_prices`).
  - A Daily-only ask makes no minute call at all. A name with no carded 🥇 read this session gets an answer with no
    loader called.

## The scale guard, as it really works

The house chart keeps the candles readable with a guard (`barDomain`, `frontend/src/lib/chartMaps.ts`):

1. The candles' height (high − low) is fixed first.
2. Each line, **in the order it is served**, is drawn into the scale only when it sits within one candle-height of the
   window as widened so far; an accepted line widens the window.
3. So a far level can be reached only when nearer ones were accepted first — **the order decides**.

That is why the build serves the levels **nearest first** (by distance from the close of the last drawn bar). A level
the guard leaves out is still on the card: its row in the legend under the chart carries the value and the prior-close
distance. The Daily frame is where "below the 50" is always seen.

Measured by the critic on 12-23 — **one session, read-only, no CI: a drawing count, not a claim**:

| level on the 5-min face (barDomain replicated) | inside the guard |
|---|---|
| ↩️ daily 9 EMA | 37 / 39 |
| ↘️ daily 9 EMA | 38 / 38 |
| ↘️ daily 21 EMA | 38 / 38 |
| ↘️ daily 50 EMA, order 50 · 9 · 21 (rev 1) | 21 / 38 |
| ↘️ daily 50 EMA, order 9 · 21 · 50 | 25 / 38 |

↘️ price-scale stretch from the levels: median 1.32×, p90 1.78×, max 1.94×. Daily 50 EMA above the last close: median
5.0 %, p75 10.8 %. About one ↘️ card in three shows the 50 EMA in the legend only on the 5-minute face.

Re-run after 16:00 ET (read-only, Mongo finds only, no provider call, no write):

```bash
docker exec -i -w /app cheetah-market-app-api-1 python - < backend/scripts/luk_charts_level_guard_probe.py
```

The script mirrors `barDomain` line for line (bands, then the card's trigger / stop, then the rule levels, then the
curves, then the pad) and prints each rule level's count in nearest-first order (the build) and in table order, plus
the stretch with and without the levels. It refuses to run on a weekday before 16:00 ET. Its stretch includes the
card lines and the 5-min curves (the whole face), so it is not the same number as the critic's levels-only stretch
above. If `barDomain` changes, re-check the script.

2026-12-23 (refix): the script reads each setup's averages from `luk.charts.rule_mas` itself whenever that module
imports (it prints which table it used); its own copy is only the fallback for a container without `luk.charts`, and
`backend/tests/test_luk_charts_level_guard_probe_2026_12_23.py` pins that copy equal to `luk.charts`.

Probe run for this build: **not run yet** (main session, after 16:00 ET — the session and n go here).

## Why a higher frame's EMA is never a flat line on the 60-min or Daily frame

The 1-min and 5-min frames hold today's bars only, so a flat "daily 50 EMA" line there is true for every bar drawn. The
60-min frame spans ten sessions and the Daily frame 130 days; one flat line across them would show "under the 50" on
days the close was over that day's EMA. So on those two frames the higher-frame averages are in the legend only, and
the Daily frame draws its own 9 / 21 / 50 / 150 EMA as curves.

## The distance words read the prior close

"prior close y% under it" uses `facts["close"]` — the prior session's close, the one the short rule read
(`_below50_sessions`) — not a live or pre-market print.

## Hourly levels: at the flush, or as of a bar

The pass does not store hourly EMA values. When a card's minute frames load, the hourly 9 / 21 are read by
`LB.hourly_ref` the way the detector reads them: at the flush candle when the read has one ("hourly 9 EMA at the
flush x"), else as of the last hourly bar, labelled with its time ("hourly 9 EMA as of 14:00 x").

## Luk's own storage keys, and the volume line

- The frames choice is remembered under **`luk.frames`** (board), **`luk.stretchFrames`** (⤢) and **`luk.volAvg`**.
  No `ggw.*` or `ggc.*` key (Gajjala's) is read or written.
- The **average-volume line is OFF by default**, like 🚩 / 👀 (your 2026-11-27 words: "not sure what the line on volume
  is its blocking my story.."). ▾ → "Average volume line" turns it on, remembered. Today's old Luk chart drew it on.

## What did NOT change

- Every Luk detector, gate, state, count, sort, fold, ledger row and alert. The pass never reads `chart`, so no cron
  deploy is needed.
- `LUK_PUSH_MODE` = `"shadow"`.
- Every 🚩 Gajjala and 👀 Watch file (`GajjalaBoard.tsx`, `GajjalaWatchTile.tsx`, `GajjalaWatchBoard.tsx`,
  `GgCardGrid.tsx`, `GgCardView.tsx`, `GgwFramesMenu.tsx`, `useGgwFrames.tsx`, `ggwFrames.ts`, `gajjalaWatch.ts`,
  `gajjalaCardView.ts`, `PatternChart.tsx`, `cardLive.ts`) and every `chart_maps/gajjala/` module.
- The card's ticker-page link (daily / 1y).
- The board payload's other keys (`PAYLOAD_KEYS`, counts, order). The board golden moved additively: one `chart` leaf
  per card.

## UNMEASURED

- No edge, win rate or expectancy of any Luk setup is measured or implied here. This build draws; it does not judge.
- The Daily curve's last value vs the stored fact it should equal (both `ewm(adjust=False)` over 1y, but the curve is a
  fresh fetch; a split or a provider revision can move the 150 EMA by cents). Levels and the legend always print the
  STORED fact. To be measured on the real payload before deploy (spec §5.3).
- Build cost per card (board with and without `chart`; frames answer warm / cold per frame) — spec §5.6, not yet run.
- The level-guard count beyond the one 12-23 session above.

## HIS CALL (built as stated; none decided for you)

1. **Daily frame on by default?** Built: each card opens on its trigger's frame (5-min; 5-min + 1-min for 🎢); the
   legend says "daily 50 EMA x · prior close y% under it".
2. **Far averages on intraday frames.** Built: the house scale guard, nearest level first (↘️ 50 EMA drew on 25 / 38
   cards on 12-23). Alternative: stretch the scale to reach it (candles squashed).
3. **Hourly 9 / 21 EMA on the default ↩️ face.** Built: on the 60-min frame and "at the flush" after the minute frames
   load. On the face with no tap needs the pass to store two numbers per read (a cron deploy).
4. **Colours.** 9 yellow, 21 purple, 50 blue, 150 pink; a higher frame's EMA dashed in its period's colour.
5. **⤢ default.** All four frames, Daily on top; the ▾ pick there is remembered.
6. **Daily window.** 130 days of the same 1y history as the facts; the 150 EMA starts ~30 bars in.
7. **Today's bar on the Daily frame.** Closed days only + the live now line; no forming daily bar.
8. **5-min 9 / 21 EMA on the 5-min face.** Kept (now labelled "5-min 9 EMA"); no Luk rule reads them — drop them?
9. **Layout.** Luk's card grid as it is; the 🚩 two-per-screen Watch layout with a pager is not built.
10. **🔔 / 📦 intraday frames draw no daily EMA level** (their rules read none). Draw the daily 9 / 21 there too?
11. **Re-reading opened frames.** A ticked 1-min / 60-min re-reads each pass (in view only), ⚠️ when stale; Daily once
    per session; ⤢ re-reads on open. Alternative: read once and only flag ⚠️.
12. **One remembered frames choice for all Luk cards** (`luk.frames`), not one per setup.
13. **Marks.** ▲ flush candle (↩️), ▼ rally candle (↘️), "ORH" (🔔). Drop any?
14. **Head buttons.** TV ↗, Yahoo ↗, promo chip, SEPA link, 👀 Watch, Signals. Keep all?
15. **Frames GET audience.** Public like the board; it loads only for a name with a carded 🥇 read this session.
16. **Average-volume line default.** OFF, like 🚩 / 👀; the old Luk chart drew it on.
17. **The daily 50 / 150 EMA curves draw thin** (only 9 / 21 / VWAP draw bold). Bold needs a shared `PatternChart.tsx`
    edit.
18. **1-min frame on the 04:00 axis.** The 30-minute 🎢 window is ~4 % of the 1-min width; zooming to the open breaks
    the standing 04:00 rule.
19. **Dropped from the card face vs today:** the PLAN rung (its Entry / Stop rows repeat Luk's trigger / stop lines;
    the now line and Luk's live lines carry the price) and the whole-card click (the SEPA link stays). Bring the PLAN
    rung back?
20. **Higher-frame EMAs on the 60-min / Daily frames.** Legend only. A true step line needs a dashed-curve look in the
    shared `PatternChart.tsx`.
21. Unchanged: the ticker-page link (daily / 1y), `LUK_PUSH_MODE` shadow, every Luk rule, gate, state, count and ledger
    row.

## How to turn it off

`backend/chart_maps/luk/charts.py`: `CHARTS_ON = False` → the board serves `chart: None` and every card draws the old
chart. One API deploy, no cron.
