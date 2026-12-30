# SPY and QQQ in the header (2026-12-28)

Ajay (relayed by Dot): "show live QQQ and SPY quote and daily 9/21/50 EMA values visibly in the global header, removing IV badge there". Display only: no rule, gate, alert, order, cron or flag.

Added 2026-12-29: the live session VWAP, a 1-minute and a 5-minute read under each index, see [header_intraday_read_2026_12_29.md](header_intraday_read_2026_12_29.md).

## What it shows
- Price, change against the prior stored close, and the time of the trade in ET.
- EMA 9 / 21 / 50. "now" = today so far. A date = completed through that close.
- ⓘ: both sets with their dates, and location, slope, order, compression.
- Tap a ticker: its SEPA page. The ⓘ sits beside the two links, never inside one.
- Desktop: a two-line tile per symbol after the gauge badge. Phone: a table of about 78 px under the bar that scrolls away; at 400 px and under the % is only in the ⓘ.
- Only for users who have the Market Gauge, as the IV badge was.

## The numbers
- Completed: stored daily closes (`price_cache`, closed bars only) through `ema_overlay.from_closes`. Same engine and same read (`lib/indexEmaRead.readEmaFrame`) as the 🧭 strip, so the two agree when their dates agree. The Hot Sectors reads compare at full precision and can differ on "flat".
- Today so far: `EMA + 2/(n+1) × (price − EMA)`, always from the completed value, never from the last tick. A repeated tick changes nothing.

Known answers (synthetic closes `round(500 + 0.35·i + ((7i) mod 11)·0.6 − ((5i) mod 13)·0.4, 2)`, i = 0..119):

| EMA | Completed | Price 550 | Then 540 | Wrong: 550 stepped twice |
|---|---|---|---|---|
| 9 | 540.996325 | 542.797060 | 540.797060 | 544.237648 |
| 21 | 538.844435 | 539.858577 | 538.949487 | 540.780525 |
| 50 | 533.788497 | 534.424243 | 534.032086 | 535.035057 |

## Which trades move today's EMAs
All of these, or the completed values stay:
1. Class `regular` with a trade time. Form T, average-price, late and unlabelled prints never count. Stricter than `orderflow.tape.print_kind`, which is unchanged.
2. Trade time inside the session, from the 9:30 open up to the close (early closes included). The clock must be in the same session.
3. The stored day is the session before (`as_of === S.prev`).
4. A prior close from a day frame of the same day, within `PREV_CLOSE_TOL_PCT` (1 %) of the stored one. This catches a split or a bad price.

A trade older than the one held is ignored.

## The roll
- At the close the developing values end, on every tab. The header goes back to the completed ones and says "Waiting for the stored 12-28 close".
- They move once, when the store has the new bar: SPY about 17:40 ET, QQQ the next morning. No clock on the page rolls them, and an older stored date never replaces a newer one.

## States and wording

| State | Desktop | ⓘ line |
|---|---|---|
| First read failed | `SPY –` | Index read unavailable |
| No dated quote yet | `close 12-24` | No live quote yet |
| Live | ● `14:02` | Live quote … · date and time ET · Massive |
| Pre-market / after hours / overnight | `pre` / `AH` / `🌙` + time | Pre-market quote … · not in today's EMAs |
| Over 180 s old, market phase open | `stale` + time | No new trade for over 3 min. Last quote … |
| Stream retrying | `reconnecting` + time | Reconnecting. Last quote … |
| Stream closed | `offline` + time | Disconnected. Reload the page. Last quote … |
| Market closed | `closed` + time | Market closed. Last quote … |

When today's EMAs are missing, the ⓘ says why: before the open, no regular trade yet, trade conditions unknown, prior close not checked or not matching, stored history behind, no calendar for the date, or too few bars. An unknown number is "–", never 0.

## The feed and its cost
- Provider WebSocket → server → one server-sent event stream per tab. No new socket. The screen says "Live quote", the source and the time.
- **2026-12-29: SPY and QQQ are subscribed all day, from the API start**, with or without a page open (`main.py` lifespan). Before that they joined the existing symbol set with the first page and stayed until the API restarted. To every open tab the two together add at most 4 `quote.update` frames a second, and since 2026-12-29 about 2 `index.intraday` frames a second of about 1.1 KB (about 50 MB per tab per session). The existing quote persistence also upserts both to Mongo about once a second while they trade. Numbers and code lines: [header_intraday_read_2026_12_29.md](header_intraday_read_2026_12_29.md), "Stream and store cost".
- **Provider REST:** the existing subscribe path makes one Finnhub quote call per new symbol. Since 2026-12-29 SPY and QQQ are no longer new when a page asks for them, so it is 0 for them (was 2 per API start). The 15 s Massive snapshot request carries two more tickers. Nothing per tick, user or tab.
- `GET /market/index-ema`: one per page load, then one per 5 minutes per tab. A switch between the phone and desktop layouts reuses the held read. One Mongo find; it cannot fetch from a provider and cannot write.
- `/market/iv` is no longer polled on every page, only on /market-gauge.
- **Read loop (estimate):** SPY and QQQ prints share the server loop that also feeds the Gajjala / Luk hub. About 0.1 % of that loop in a median regular-hours minute, about 1.5 % at the busiest. Method: stored minute trade counts of the two symbols (together about 30 trades a second at the median, about 450 with the two busiest minutes added) × the measured cost of one SPY print (28.8 µs before, 32.8 µs after this change, on Ajay's Mac). Not measured on the live server.
- **Read loop at its worst second (2026-12-29):** the open is burstier than any minute average. On 2026-12-28 at 9:30:07 the two symbols printed 3,311 trades in one second. At 34.8 µs a trade that is 115 ms of that second, 11.5% of the loop that also feeds the paper lane; the median session is 57 a second, 0.2%. The new session-VWAP book adds about 4.5 µs a trade on Ajay's Mac (about 15 ms of that second). The rest is the path that existed, paid all day because the subscription is always on.

## The two extra stream keys
`quote.update` frames for SPY and QQQ, and for no other symbol, carry:
- `trade_ts`: the trade's own time in ms, or null. `ts` is the server's merge time, not the trade time.
- `print`: `class` (`regular`, `extended`, `other`, `unknown`) and `prev_close`, or null without a trade time.

They live in memory only and are never stored. All other frames are unchanged.

## What left the header
- The IV badge. IV stays on /market-gauge.
- The second "43" on the posture pill, and "Market in correction" on the red border's hover text (now "Defensive, sit out new buys"). The gauge badge, its link, the posture rule and the red border are unchanged.

The header now says "Market in correction" once. Two page bodies still print it, unchanged: the /morning brief (`backend/morning/brief.py`: "Market in correction. Sit on cash…") and /portfolio (`MarketPulsePanel.tsx`). On those two pages it is on screen in the header and in the page. Changing page text is his call.

## Known behaviours
- "Live quote" can stay up to 180 s (`bounce_room.STALE_PRINT_SEC`) after the close: the last regular trade is still that young. The EMAs have already gone back to the completed values.
- With no new trade the page repaints every 30 s, so a state can change up to 30 s late.
- The desktop header cluster takes two rows.
- On desktop the words "Live quote" and the source are only in the ⓘ; the tile shows a dot and the time.
- Users without the Market Gauge see no index quotes, and still see "Market in correction" twice: on the posture pill and in its hover text.
- After a deploy an open tab says "offline" or "stale" until it is reloaded. Up to 15 s after an API restart today's EMAs wait for the prior-close check.
- The stored close comes from the closing auction, so it can differ by cents from the last "now" value.
- In the evening the header can be one session ahead of the 🧭 strip. Both print their date.

## Not verified before a deploy
- What Massive really sends for SPY / QQQ, including whether ordinary trades carry conditions. If they do not, today's EMAs say "trade conditions unknown".
- Live ticks on the real stream, through nginx and Cloudflare, and the state after a real API restart.
- The lag of the shared read loop in regular hours with the two symbols added (deploy step below).
- iPhone Safari layout.

Verified read-only on 2026-12-28: the seed on the real stored history. Both symbols read ok, and their EMAs match an independent loop.

Everything after the provider is covered by a synthetic replay: `backend/tests/test_index_header_stream_2026_12_28.py` and `frontend/src/components/HeaderIndexQuotes.replay_2026_12_28.test.tsx`. Layout: `frontend/scripts/header-layout-probe.mjs` in Chrome; WebKit not checked.

## Deploy step: lag check
After a deploy he approves, in regular hours:
1. Before the deploy, note `msgs_per_s_1m`, `lag_ms_p50` and `lag_ms_p99` from `/live/feed-status` and the clock time.
2. Read the same three at the same clock time on a session after the deploy, and compare. That pool mixes all symbols, so one reading alone proves nothing.
3. SPY / QQQ themselves: `ts × 1000 − trade_ts` on their frames, skipping repeats of a trade time.

## HIS CALL
Needs his yes before a deploy:
1. SPY and QQQ streamed all the time, from the API start (since 2026-12-29 without the 2 Finnhub calls). With it: the size of the frames, and whether both may be stored in Mongo all day (calls 12 and 13 in [header_intraday_read_2026_12_29.md](header_intraday_read_2026_12_29.md)).
2. The two extra fields on SPY / QQQ frames.

Separate change, not built:
3. Stream recovery after a deploy (re-open the stream and send the symbols again). It touches every live page and would add provider calls.

Built default, his to change:

| # | Question | Built |
|---|---|---|
| 4 | When a quote is stale; how far the prior close may be off | 180 s; 1 % (both existing limits) |
| 5 | Which trades move today's EMAs | Regular trades incl. odd lots, and auction crosses. Never Form T, never without conditions. A condition code the app has no rule for counts as regular |
| 6 | After the close | The last completed EMAs + "Waiting for the stored … close". Storing QQQ in the evening is a cron change: not built |
| 7 | The posture pill's "· 43" | Dropped where the gauge badge shows it |
| 8 | Phone table | Scrolls away, not pinned |
| 9 | Who sees it | Users with the Market Gauge |
| 10 | The big number when the market is closed | The last trade with its time, after hours included |
| 11 | Times and label | ET; "Live quote" + source + time |
| 12 | "Market in correction" in the /morning and /portfolio page text | Unchanged |

## Pinned by
`frontend/scripts/contracts.mjs` ("Header: live SPY / QQQ …"), `backend/tests/test_index_header_2026_12_28.py`, `frontend/src/lib/indexHeader.test.ts`, `frontend/src/hooks/useIndexHeader.test.tsx`, `frontend/src/components/HeaderIndexQuotes.test.tsx`, `frontend/src/components/NavBar.headerIndex_2026_12_28.test.tsx`, `frontend/src/lib/newFeatures.header_index.test.ts`.
