# ⤢ The shared expanded chart (2026-12-29)

Ajay, relayed 2026-12-29: *"Reuse the currently working Gajjala ⤢ expanded view as the single shared component"* ·
*"no duplicate websocket or provider load"* · *"Volume profile up/down volume must be explicitly bar-estimated, not actual
aggressor or institutional flow; show source, lookback window and timeframe."*

**Display only. UNMEASURED.** Nothing here rings, gates, sorts, sizes or trades. For the account owner only. Built on branch
`feat/shared-expand-view-2026-12-29`; not merged, not deployed.

## What it is

One `ExpandViewHost` in the app shell opens Gajjala's own ⤢ (`GgwStretch` → `Tile` → `TvcHost` → `TvcChart`) for any plain
ticker. No second chart was designed. Everything new rides one opt-in prop, `view` (`lib/tvcView.ts`); without it Gajjala's ⤢
draws what it drew before (pinned by a snapshot written by the older code). It always uses the TV-style chart, because the
House chart has no indicator menu and no MACD; his saved `TV | House` pick is neither read nor changed.

On it: EMA 9 / 21 / 50 and VWAP from the start, MACD 12 / 26 / 9, RSI and the rest under ƒ Indicators, supply / demand zones and
🔑 levels, 📊 volume profile with POC and value area, 📖 Book, drawings, ⓘ Guide. Esc or ⤡ closes it.

## Where the ⤢ button is

| Surface | Opens on |
|---|---|
| SEPA ticker page, top right | the frame of the open tab (Supply / Demand, ● Live), else Daily |
| SEPA cards (/sepa, Kell, Top Confluence, Cross Junctions) | Daily |
| SEPA Short Term and Broken Trend rows | Daily |
| Antonacci cards | Daily, or 5-min on the timing tab |
| Analyst Targets, Research Watch List, Big Winners cards | Daily |
| 🎯 POC cards | the card's frame |
| Every Chart Maps tile drawn by `PatternChart` | the frame in the served link, else Daily |
| Supply / Demand, Session, EMA Frames tiles | the frame the board hands over (`expandTf`): their served links carry none |

A frame this view does not have (1 hour while reads are stored, weekly, monthly) opens Daily and says so. EMA Frames has only
weekly and monthly, so it always opens Daily with that sentence. Not on it: index and futures symbols, the chart inside a card
(`chartOnly`), and 🚩 cards, whose body already opens the view.

## What each frame draws from

| Part | Source | When there is none |
|---|---|---|
| Daily | `GET /chart-maps/card-charts?symbols=SYM&live=0`: cached daily bars, closed sessions only. EMA and MACD are worked out in the browser | "No daily bars are stored for SYM…" |
| 1 / 5 / 15-min | `GET /chart-maps/gajjala-watch?symbols=SYM` (the old 👀 board's stored tile), then `GET /chart-maps/gajjala/frames/SYM?stored=1` (the stored 🚩 reads) for the empty ones. EMA 9 / 21 / 50 and VWAP are the server's own; MACD and added lines are worked out from the bars on screen | "No 5-minute bars are stored for SYM. This view does not ask the price feed for them." |
| Zones, 🔑 levels | the same stored tiles | nothing is drawn |
| 📊 Volume profile | the served `vprofile` block of those two answers | "none stored" in the ƒ menu, with the reason |
| 📖 Book | the owner-only depth routes, only after 📖 is tapped | the served words; best bid / ask is never shown as depth |

A failed read is "could not be read", never "none stored".

### The volume profile's legend

On screen above the candles whenever a profile is drawn (a phone has no hover). It says green / red is up / down volume
ESTIMATED from 1-minute bar direction, not aggressor-side trades, not institutional flow, and prints:

- **Source:** the app's stored profile. The block does not name its price feed, so the legend says "price feed not served".
- **Window:** `from_et` to `to_et`, normally the previous session's open to the last closed minute. "today only" when the previous
  session has no stored bars.
- **Bars behind it:** the size from the served `method` key, and the served count.
- **As of:** the served stamp, with a ⚠️ when it stopped refreshing.

A value the block does not carry reads "not served". The numbers for POC, value area and buy / sell are in ⓘ Guide.

## The zero-provider-read rule

As shipped, opening the view, changing its frame and leaving it open ask **no** price feed: two or three stored reads per open,
each once, aborted on close, no timer, no new stream. `live=0` makes no snapshot call and cuts a cached unfinished bar with the
house closed-session rule; `stored=1` hands the frame builder its stores only. Any other value of either parameter is the old
answer, byte for byte. `scripts/contracts.mjs` ("⤢ the shared expanded chart (2026-12-29)") fails if a fetching variant of
either route, or a live hook, becomes reachable from the shared view.

## 2026-12-30: live minute bars when none are stored

Ajay, on GTLB's empty 5-minute frame: "May be give me live please".

- **What changed:** a 1-, 5- or 15-minute frame for which every stored place was read and held no bar is now read from
  the owner's existing live bars route (`GET /chart-maps/tvc/bars/SYM?tf=…`, `backend/chart_maps/tvc_bars.py`). The hour
  frame is offered from there too. A line under the chart says the bars come from the price feed.
- **What did not:** a frame with stored bars, Daily, a failed read and a read still in flight never go live. The volume
  profile stays stored-only, so a live frame has none.
- **Traffic:** one cached provider read when the frame opens, then that route's own 60-second refresh while the frame
  stays open; one ticker, owner only. Nothing when the view is closed.
- **Off switch:** `EXPAND_LIVE_FILL = false` in `frontend/src/lib/expandData.ts` brings back the words "No 5-minute bars
  are stored for SYM…". Frontend only; no backend change.
- The section "The zero-provider-read rule" below now holds for stored frames only.

## Two switches, both OFF. Each is HIS CALL

| Switch | Where | What it turns on | Cost |
|---|---|---|---|
| `EXPAND_READS = 'stored'` | `frontend/src/lib/expandView.ts` | `'live'`: today's live bars for any name, the 1-hour frame | about 5-6 price-feed reads on a first open (worst 10), then 1 a minute while open, +2 per other frame tapped. Counted from the code, not from a log. Frontend deploy only. The 🔑 daily lines are not in the live variant yet |
| `DEPTH_RELEASE_ON = false` | `frontend/src/lib/depthBook.ts` | closing the shared ⤢ frees its IBKR slot (3 in all) | **the route is not built** (package D is on hold). It needs the route and the service change, then one rebuild and restart of the `depth` container, which drops any open book and its heat history. The compose file says `DEPTH_PROVIDER: fake`: read the running container's value first, or the restart can swap his IBKR feed for the fake one |

While the second is off, closing the view ends the stream and the slot stays until another name needs it, as in Gajjala's ⤢.

## HIS CALL

1. **Live reads.** Built: OFF. (a) stay, (b) live only for names Gajjala's ⤢ already reads, (c) live for every name.
2. **Always the TV chart here,** even when his saved pick is House. Built: yes.
3. **IBKR slot release.** Built: OFF, see above. Should Gajjala's ⤢ free its slot too?
4. **⤢ on cards that show only their own strategy's lines** (Luk without a chart block, Antonacci, Short Term, Broken Trend).
   Built: yes; the card faces do not change, the opened view has EMAs, VWAP and zones.
5. **📊 on the plain 🚩 card's ⤢.** Today only 🅰️ has it. Not built.
6. **Supply / demand on the TV chart inside Gajjala's own ⤢.** Built: the shared view only.
7. **Opening frame.** Built: the card's own. Other: always 5-min.
8. **MACD on from the start.** Built: off until added.
9. **Phone Back.** Built: Back changes the page and the view goes with it. Other: the first Back only closes the view.
10. **Who sees ⤢.** Built: him only.
11. **A volume profile from daily bars** for names with no minute bars: a coarser estimate. Not built.

## Known limits

- **Most SEPA names have the Daily chart only.** A census on 12-29 at 14:50 ET found 0 of 18 strategy cards with any stored minute
  bar. One afternoon, not a rate.
- A stored chart ends at the last stored bar. Its MACD starts at bar 26 and the signal at bar 34 of the session.
- EMA 50 can differ slightly from the live chart's early in a session: the server warms it on the prior day, the browser does not.
- On Daily, for a stock with a short history, EMA 50 differs between a card and this view (60 closes: card 13.751, this view 13.50): the two start the average differently. On about 250 bars the gap is negligible. The guide says so.
- Phone: the buttons read the cached owner check and never ask. The host (on every page) asks `/auth/me` once when no other component has, because on a phone the bar's avatar is folded away and no ⤢ was drawn on a SEPA page (found in the 375 px walk).
- Opening the view sends one usage tick (`POST /usage/track`, the app's normal usage count). It is the only write; it reads no provider.
- Escape: the host listens in a layout effect so it registers before the chart's own listener on every open. A link to the page the view is on (the ticker inside it) closes the view; a page replacing its own query string does not.
- A 🥇 Luk card without a chart block draws 5-min bars but its link carries no frame, so ⤢ opens Daily.
- iPhone Safari was not checked (no WebKit engine on this Mac). A real IBKR book was not checked.

## Deploy order

Only after his word: the **api first or together** with the frontend, never after it. An older api ignores `live=0` and `stored=1`; the
frontend then drops a daily bar dated today, never sends the frames read, and says the app server must be updated.

```bash
./deploy-cheetah-main.sh api frontend
```

No depth container, cron or environment change is part of this release.

## The other session's Watch List branch

`feat/watch-list-mine-rich-charts-2026-12-29` owns every `CommonWatch*` file and has its own in-card chart. **This branch puts no ⤢ on
the 👀 Watch List.** After both are merged that page needs `<ExpandButton symbol tf from="Watch List" />` in its card head and rows,
and it should close its open 📖 when ⤢ opens, or one name runs two book streams.

Three files are edited by both; merge them by hand and keep both sides:

- `frontend/scripts/contracts.mjs`: the `FE_OK` list (ExpandView here, CommonWatchRich and cwRich there) and the depth import pattern
  it moved to `DEPTH_FE_RE`.
- `backend/tests/test_depth_guards_2026_11_29.py`: `FE_ALLOWED_IMPORTERS`, the G8 docstring, the negative list.
- `frontend/src/lib/newFeatures.ts`: one entry each, in different places.

Its `CommonWatchBook.tsx` draws the same `DepthBookPanel`, so the new Source and not-live lines show there too: run its test after
the merge.

## Tests

`ExpandViewHost*.test.tsx`, `ExpandButton*.test.tsx` (`frames_2026_12_29`: the three boards), `ExpandGuide*.test.tsx`,
`TvcChart.view_2026_12_29.test.tsx`, `GajjalaWatchTile.view*_2026_12_29*.test.tsx`, `lib/expand*.test.ts`, `lib/tvcZones.test.ts`,
`DepthBookSlot.shared_2026_12_29.test.tsx`, `useDepthBook.release_2026_12_29.test.tsx` (the release, switched on in the test only);
backend `test_card_charts_stored_2026_12_29.py`, `test_card_frames_stored_2026_12_29.py`, `test_expand_ema_numbers_2026_12_29.py`,
guard G8 in `test_depth_guards_2026_11_29.py`.
