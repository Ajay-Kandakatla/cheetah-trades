# ⇄ TV-style chart by default, ONE switch at the top, on every Gajjala tab (2026-12-07)

Spec: `tvdefault` rev 2 (planner 2026-12-07). Builds on `docs/gajjala/tv_style_chart_2026_12_06.md` (the chart itself)
and `docs/gajjala/tv_style_chart_backend_2026_12_06.md` (the bars endpoint). The Audited tab part has its own note:
`docs/gajjala/audited_tab_hidden_2026_12_07.md`.

**Display only.** No alert, push, gate, seat, sort, trigger or stop computation, track record, backend, cron or audit
workflow changed. The lines drawn are the card's served lines, re-drawn, never re-computed. UNMEASURED.

## The ask, verbatim

Ajay 2026-12-07:

> Your calls: Yes to all.
>
> Can you default trading view on the top not the button on the chart itself the house button but on the top.
>
> Also make it available on all Gajjals tabs and hide the gajjals audited tab.. Not using it

"Yes to all", as relayed by the main session: keep bar time = close; start a new chart with 9 EMA + 21 EMA + VWAP +
volume; draw the card's trigger and stop on the TV chart; keep the 200 px box for RSI / MACD.

## What changed

- The TV-style chart is now what a card draws first. No tap needed.
- The per-card `⇄ TV` chip is gone. So are the chart toolbar's `⇄ House` and `all` buttons and the loading box's House
  button. Three controls per card became one per board.
- ONE `TV | House` switch sits at the top of the board. Your pick is remembered in this browser (`tvc.chart`) and is the
  same on every Gajjala tab. The old per-card picks (`tvc.mode`) are ignored.
- A new browser starts the chart with 9 EMA, 21 EMA, VWAP and volume. A browser that already saved an indicator list
  keeps it.
- The card's served entry / trigger and stop lines are drawn on the TV chart.
- The price axis prints 3 decimals under $1.
- The Audited tab is hidden from the tab strip (still at `?tab=gajjala_audited`).

## Where it shows

| Place | What you get |
|---|---|
| 👀 Watch tab | The switch in the head, right after the frames menu. Every card and the ⤢ view follow it. |
| 🚩 Gajjala's tab, cards in the Watch layout (every card sub) | The switch in the (5) row, right after the 👀 Watch-layout toggle. Every card and the ⤢ view follow it. |
| 🚩 Gajjala's tab, Watch layout switched off (small cards) | Small cards keep the House chart. The switch is still there, marked ⤢. It changes only the ⤢ view. |
| 🧪 Audited (hidden, still at `?tab=gajjala_audited`) | Same as Gajjala's. |
| A board with no card | No switch. |
| Inside the ⤢ view | No switch. It follows the one at the top. |
| A card still loading its frames, or whose frames failed | No chart of either kind (unchanged). |
| POC cards, the runner chart, track-record bars, the All-strategies spark, the entry tape, Replays videos | Left as they are. |
| Retired 1-minute page, Luk, every other tab | House chart, no switch. |

Who: you only (the owner). Anyone else signed in sees the House chart and no switch. The page decides this from the
owner flag it already has (`/auth/me`), the same test the bars endpoint uses.

## When a card's TV chart fails

The card shows the reason, `↻` (try again) and `House chart`. `House chart` puts THAT card on the House chart for this
visit only. Its neighbours stay TV. Tapping `TV` at the top tries every such card again.

Nothing falls back by itself. A name whose TV read keeps failing needs a `House chart` tap on each visit.

## What a TV card does NOT show

The TV card puts one chart where the frames were. These stay on the House chart (one tap on `House` brings them back):

1. The 9/21 EMA blink dot and its sentence chip — the on-card cross signal that stayed after the cross pushes were muted
   on 11-24.
2. The frame label and the uptrend word.
3. The `held` chip.
4. 📶 the base-count chip.
5. Each frame's own as-of time and ⚠️ stale stamp.
6. The card marks: A+, 🧨, exit and 9-21 cross markers.
7. The stop → trigger band and the served daily zones.
8. Pullback lines, the "now" line, your own stop, the volume profile and the served curves.

Controls that stay on screen but do nothing while TV is on:

- The House frames menu in the Watch head, with its 📊 volume-profile and 📍 pullback ticks.
- The 📊 refresh footer on every Watch card.

Still on a TV card: the head chips, the 🎯 GG entry line of words, the daily-zones line of words, the pullback fold, the ⋯
drawer, the run panel, and the entry / trigger and stop lines below.

## Which cards draw which line

| Card | Line drawn on the TV chart |
|---|---|
| 🚩 Gajjala's cards (potentials, A+, GG-like) | GG's trigger and stop, with the served label (`TRIGGER 3.61`, `BUY > 3.61`, `STOP 3.40`). |
| 👀 Watch tiles | GG's served lines (`GG entry`, `GG pull-back`, `GG trigger`, `stop`), up to two pairs. |
| 🧨 Divergence cards | That sub's own `ENTRY x`. It is not a Gajjala trigger and is never called one. No stop. |
| High SI and diverging cards | None — they serve no line. |

The label is the served text, word for word. Nothing is added or rounded.

## A last-session card draws no line

Before 04:00 ET, on a weekend or on a holiday, the 🚩 cards are the last session's. Their TV chart still runs up to now,
overnight bars included. So the last session's trigger and stop are NOT drawn on it — they would sit over bars of a
later session. A card that is not `ok` draws no line either. This is the rule the Watch already uses for another
session's row.

The card's words still name its trigger and stop. Tap `House` to see the lines on that session's own bars.

## How the line tags sit

- Inside the price part of the chart. Never over the volume bars.
- Never one on another. A tag that had to move draws a short leader back to its line.
- A line outside the price part is not drawn at all — never pinned to the top or bottom.
- If the chart is too short for every tag, the stop's tag is kept first; the line still draws.
- A trigger or stop close to the bars widens the price scale so it is on screen (the House rule), plus one tag height so
  the line is not on the chart's outer row. Far "context" lines never move the scale. A price axis you dragged stays put.
- The tags use the same plate engine as the zone chart.

## Decimals on the axis

The price axis and the crosshair print 3 decimals under $1, else 2 (the runner chart's rule, `ggrcPrecision`). GG's own
labels keep the served text, which can show 4 decimals (`TRIGGER 0.1383`) — the tag is the served number.

## Watch layout off on 🚩 Gajjala's

If this browser has the 👀 Watch layout switched off, the small cards keep the House chart. The switch still shows, with
the ⤢ mark in front. Its hover says the small cards keep the House chart and the pick shows in ⤢ only. On a phone (no
hover) the ⤢ mark is the only hint. Switch the Watch layout back on and the mark goes away.

## If the sign-in read fails

The 🚩 tab learns you are the owner from one `/auth/me` read. If that read FAILS, the page treats the visit as a
non-owner's: House charts and no switch on the Gajjala's tab until you reload. There is no retry. The same failure already
drops the Watch tab for that visit. While the read is still loading, 🚩 cards draw House for a moment, then TV.

## Request cost (BROWSER reads — DERIVED from the code, not yet counted in a browser)

Each TV card mounted asks 2 reads at open (live + one warm history page, because the start set has EMAs), then 1 live
read every 60 s while the page is visible. Up to 4 in flight. A card counts as mounted when it is on screen or within half
a screen above or below. Every live read older than 55 s is a fresh Massive read.

| View | Cards mounted | Browser reads at open | Gzip at open | Browser reads / min after |
|---|---|---|---|---|
| Gajjala's default, 2 per screen | 2 | 4 | ~33 KB | 2 |
| Watch 6 per screen, list top / mid-list | 9 / 12 | 18 / 24 | ~148 / ~197 KB | 9 / 12 |
| Watch 9 per screen, list top / mid-list | 15 / 21-24 | 30 / 42-48 | ~246 / ~345-394 KB | 15 / 21-24 |
| Watch 20 per screen, list top / mid-list | 30-35 / 40-45 | 60-70 / 80-90 | ~0.49-0.57 / ~0.66-0.74 MB | 30-35 / 40-45 |
| Phone (one column) | 2-3 | 4-6 | ~33-49 KB | 2-3 |
| House picked, or the tab hidden | 0 | 0 | 0 | 0 |

The gzip sizes come from ONE read of each kind, ONE name (JEM, 5m), 02:43 ET, cache state not recorded: live 4.2 KB in
0.20 s, first history page 12.2 KB in 0.29 s. Seen once, not typical.

PROVIDER reads behind them — DERIVED from `backend/chart_maps/tvc_bars.py`, not yet counted: on a cold server one card at
open costs about 3 provider reads (live bars + the warm page + the split list), 5 when a split sits in the horizon. That
is about 1.5× the "at open" column, 2.5× for a split name. A cold split-list read can wait up to 15 s. The server keeps
no count of provider reads. The main session replaces these with counted calls (fakes, no provider traffic) and adds
the real browser counts from one Network-panel view.

## Open calls (his), in the order to ask

1. **(#2) Small classic cards.** Planned: they keep House, the switch shows ⤢ and changes only the ⤢ view. Or: small
   cards draw TV too; or: no switch and no TV while the Watch layout is off.
2. **(#5) What a TV card stops showing.** Planned: the list above, one tap away on House. Or: keep the frame chips (blink,
   uptrend, held, base count, as-of) in a row under the TV chart — designed, not built; or: name a mark to draw on TV.
3. **(#11) Last-session cards.** Planned: TV chart, no line. Or: those cards keep the House chart with the lines.
4. **(#12) 🧨 divergence cards.** Planned: their `ENTRY x` is drawn with its own label. Or: GG's lines only.
5. **(#6) Request cost.** Planned: as above. Or: only cards actually on screen read; or: start with VWAP + volume only.
6. **(#14) No automatic fall-back.** Planned: a `House chart` tap per visit. Or: remember a card's fall-back for the day;
   or: fall back by itself after N failed reads (N would be his number).
7. **(#13) Decimals under $1.** Planned: 3 on the axis. Say if it should print 4.
8. **(#9) House frames menu under TV.** Planned: kept on screen though it changes nothing while TV is on. Or: hide it
   while TV is on.
9. **(#8) Dense grids (12 / 16 / 20 per screen).** Each small TV card has its own toolbar row. Keep it, or show it only in ⤢.
10. **(#1) Who sees it.** Owner only. Opening it to other signed-in readers = the backend reader list and `TVC_AUDIENCE`
    flipped together.
11. **(#3) Left as they are:** POC cards, the runner chart, track-record bars, the All-strategies spark, the entry tape,
    Replays.
12. **(#4) Price scale.** Planned: a near line widens the scale (plus one tag height). Or: never move the scale.
13. **(#7) Audited tab.** Hidden from the strip only; everything behind it keeps running.
14. **(#10) Old picks.** The per-card picks since 12-06 are ignored; a saved indicator list is kept.
15. **(#15) A counted provider number.** A live counter on the server is a small backend change — on his word.

## Files

`components/TvcMount.tsx` · `styles/tvcMount.css` · `components/GajjalaWatchTile.tsx` · one switch line each in
`components/GajjalaWatchBoard.tsx` and `components/GajjalaBoard.tsx` · `lib/tvcStore.ts` · `lib/tvcIndicators.ts` ·
`lib/tvcBars.ts` (words) · `lib/tvcLevels.ts` · `components/TvcChart.tsx` · `components/TvcToolbar.tsx` ·
`components/tvcLevelsPrimitive.ts` · `components/planLabelsPrimitive.ts` (shared plate painter) · `lib/chartMaps.ts`
(`isTvcTab`, `HIDDEN_CM_TABS`) · `pages/ChartMaps.tsx` (`TvcScopeContext` provider).

Tests (mount): `components/TvcMount.test.tsx`, `components/GajjalaWatchTile.tvc_2026_12_06.test.tsx`,
`components/GajjalaWatchBoard.tvc_top_2026_12_07.test.tsx`, `components/GajjalaBoard.tvc_top_2026_12_07.test.tsx`.
