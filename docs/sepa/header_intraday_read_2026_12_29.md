# 5-minute read and regular-session VWAP for SPY and QQQ in the header (2026-12-29)

Ajay (relayed by Dot): "add a small clear Bullish / Bearish / Mixed intraday verdict and current regular-session VWAP to EACH index". Display only: no rule, gate, threshold, alert, order, cron or flag. A description, not a trade call.

It sits under the live quote and the daily EMA row of [header_index_quotes_2026_12_28.md](header_index_quotes_2026_12_28.md). Those are unchanged. The daily EMAs and these 5-minute EMAs are different numbers.

## What it shows
- One line per index: `5m Bullish at 14:00 above VWAP 505.32`.
- The word, the side and the VWAP all belong to one completed 5-minute bar, and the line names its time (its date on a later day). They move once per bar. The live trade is never an input.
- ⓘ: the reasons, the numbers, the frames, and one line labelled "Developing" that sets the last regular trade against the bar's VWAP. That line can disagree with the word and says it is not part of the read.

## The rule
Every comparison is made at the printed cents.

| Leg | Up | Down | Neither |
|---|---|---|---|
| Completed close against VWAP at that bar | above | below | at |
| Order of the 5-minute EMAs | 9 > 21 > 50 | 50 > 21 > 9 | any other |
| EMA 9, EMA 21, EMA 50 against the bar before | up | down | flat |

- **Bullish** = all five up. **Bearish** = all five down.
- **Unavailable** = any leg is missing. **Mixed** = everything else.

The server sends numbers and reasons only. The page decides the word (`frontend/src/lib/indexIntraday.ts`).

## States

| State | When |
|---|---|
| Bullish / Bearish / Mixed | A fresh completed bar with all five legs |
| Unavailable | Before the first bar (9:35), no read, no calendar for the date, or a leg is missing |
| Stale | The next bar is more than 180 s late (`STALE_PRINT_SEC`), or the held read is from an earlier session |
| Closed | Before the open, or from the close to the next session's open. Shows the closing VWAP when the closing bar is held |

## The numbers
All from engines the charts already use. No new threshold.

| Number | Engine | Detail |
|---|---|---|
| 5-minute bars | `gajjala.bars.frames_for` | Prior session + today, 04:00-20:00 ET, as on his 5-minute charts. A bar counts 30 s after it closes (`BAR_SETTLE_SEC`) |
| VWAP | `gajjala_watch.vwap.minute_vwap` | From 9:30 to the session's real close (13:00 on a half day). No pre-market or after-hours volume. (H+L+C)/3 per minute, so another platform can differ by cents |
| EMA 9 / 21 / 50 | `ema_overlay.from_closes` | Over the bars above, extended hours included |

- The prior session must have every minute from 9:30 to its own close, counted by timestamp. A stored day can be a stub, and the stored `session` tag knows no early close. Not whole: no EMAs, and the reason is given. The VWAP is still served.
- A missing regular minute freezes the bar before it. Nothing is filled.
- A volume that is missing or not a number: no VWAP, with the reason.

## The feed and its cost
`GET /market/index-intraday`, one memo per API process (`backend/supply_demand/index_intraday.py`). It writes nothing. `/market/index-ema` still makes no provider call.

**1 read per symbol per completed 5-minute bar, 2 at most** (`FETCH_RETRIES` + 1), shared by all tabs.

| Day | Provider reads, both symbols |
|---|---|
| Clean full session | 156 |
| One minute that never comes | 300 |
| Hard cap | 312 |
| Everything failing all day, the prior day too | 468 |

- The second read is made 55 s later (`LIVE_TTL_SEC`), only when the bar was not there yet.
- The prior day comes from the store. Only when it is not stored whole: at most 1 read per symbol per bar, until the provider has answered once. It is kept in memory.
- No read before 9:35:30, from 16:05:30 (13:05:30 on a half day), on a weekend or a holiday, or when no such header is open.
- One read is one request. When the provider answers 429, the existing fetch repeats it, up to 3 requests.
- The page asks 30 s after each bar closes, and at once when a sleeping tab becomes visible and its ask is overdue. A trade never causes a request.

## Known behaviours
- A bar shows about 30 s after it closes, a late one about 85 s. A minute later than that shows Stale until the next bar is read, 2 minutes at most. A repaint can add up to 30 s.
- After a market-wide halt, or a minute that never comes, the line says Stale for the rest of the day. The next day has no EMAs, because that day is not whole.
- **An API restart after the close:** "Closed" without a VWAP until the next session, unless that day is stored whole.
- An API restart in session costs up to 2 more reads per symbol for that bar.
- In the first 30 s after the close the line says "Closed" without a VWAP.
- The closing auction is stamped 16:00 and is not in this VWAP. The opening auction is.
- A SPY or QQQ split makes the prior day's stored minutes wrong for one session.
- This VWAP differs by cents from the 👀 Watch one, which starts at 04:00.

## Widths
- Desktop from 1024 px: about 15 px taller, still two rows. The SPY + QQQ block grows from 448 to 515 px in the ordinary case, 533 at most.
- Phone (375, 400, 430 px): the strip grows from 78 to 82 px.
- **Not covered:** 721-1023 px gets the desktop header, which already took three rows before this change (154 to 170 px now). 360 px was already too narrow. Neither is repaired here.

## How often the word changes
Measured on 42 stored sessions: about 14 times a session (SPY 14.7, QQQ 13.8, at most 27). About 44% of bars are Mixed (SPY 43%, QQQ 45%). Whether the word predicts anything was not measured.

## Not verified before a deploy
- The route in the real header, and the read against his Watch 5-minute chart for the same bar.
- Whether the SPY / QQQ bar is there 30 s after it closes, and how often the second read is used.
- iPhone Safari.

## HIS CALL
Needs his yes before a deploy:
1. The new provider reads: 156 a clean session, 312 at most (468 if the prior day keeps failing too).

Built default, his to change:

| # | Question | Built |
|---|---|---|
| 2 | 5-minute EMAs with or without extended hours | With, as on his 5-minute charts |
| 3 | An average that is the same to the cent | Flat, so Mixed. As in the daily row |
| 4 | When it is stale | The next bar over 180 s late |
| 5 | A missing regular minute | No newer bar is used, so it goes Stale |
| 6 | VWAP on the header line | The completed bar's. The live side is only in the ⓘ |
| 7 | After the close | "Closed" with the closing VWAP. The last word is only in the ⓘ |
| 8 | Header VWAP against the Watch VWAP | They differ by cents (9:30 against 04:00). Watch unchanged |
| 9 | Desktop header size | About 15 px taller |
| 10 | API restarted after the close | No VWAP until the next session. One read per symbol would fill it |
| 11 | Tries for a late bar | One retry |
| 12 | 721-1023 px and 360 px | Not repaired |
| 13 | A line on the ℹ️ Rules panel | Not added: the definition is in this ⓘ |

## Pinned by
`backend/tests/test_index_intraday_2026_12_29.py` (invented prices, checked against a plain loop), `frontend/src/lib/indexIntraday.test.ts`, `frontend/src/hooks/useIndexIntraday.test.tsx`, `frontend/src/components/HeaderIndexQuotes.test.tsx`, and `frontend/scripts/contracts.mjs` ("Header: 5-minute read + regular-hours VWAP on SPY / QQQ").
