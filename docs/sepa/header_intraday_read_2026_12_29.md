# Session VWAP, 1-minute and 5-minute read for SPY and QQQ in the header (2026-12-29)

Ajay (relayed by Dot): "5-minute polling is too delayed for entries", "show live timestamped quote and developing RTH VWAP on the stream; completed 1-minute early reclaim/rejection information separate from completed 5-minute trend verdict/context", "no duplicate provider calls and no false claims on gaps. The live developing read is not an A+ signal."

Display only: no rule, gate, threshold, alert, order, Autopilot, cron or flag. A description, not a trade call. It sits under the live quote and the daily EMA row of [header_index_quotes_2026_12_28.md](header_index_quotes_2026_12_28.md), which are unchanged.

**Status: NOT deployed. HIS CALL 1 (provider reads) must be answered first.**

## Say this first
1. **"Rejected at VWAP" is NOT built.** The code has no definition of it. Only reclaimed / lost on a completed 1-minute close is (call 4).
2. **The charts will still not agree with the header**, until he moves them (see "Who would have to move", call 3).
3. **The VWAP source he names did not exist in the code.** Nothing computed Σ(volume × provider minute average price) / Σ volume, and the A+, Luk, demand and Watch alert engines read no VWAP at all.
4. **This makes provider reads on a schedule, with no page open.** The served build makes none for this.

## What it shows
Three separate reads, never one sentence:

| Part | From | Moves |
|---|---|---|
| `5m Bullish 14:00` | the last completed 5-minute bar | once per bar |
| `now above VWAP 505.41` | the live trade stream since 9:30 | at most once a second |
| `1m ↑ 14:32` | the last completed 1-minute close that crossed VWAP | once per cross |

The server sends numbers, states and reasons only. The page decides the words (`frontend/src/lib/indexIntraday.ts`).

## The 5-minute rule (unchanged)
Every comparison is made at the printed cents.

| Leg | Up | Down | Neither |
|---|---|---|---|
| Completed close against VWAP at that bar | above | below | at |
| Order of the 5-minute EMAs | 9 > 21 > 50 | 50 > 21 > 9 | any other |
| EMA 9, EMA 21, EMA 50 against the bar before | up | down | flat |

**Bullish** = all five up. **Bearish** = all five down. **Unavailable** = any leg missing. **Mixed** = everything else. Stale = the next bar is more than 180 s late (`STALE_PRINT_SEC`).

## The numbers
| Number | Engine | Detail |
|---|---|---|
| VWAP | `daytrading/session_vwap.py` | Σ(volume × average trade price) / Σ volume, from 9:30 to the session's real close (13:00 on a half day) |
| 5-minute bars before the open | `timeframes.resample_ohlcv` | Prior session + pre-market, 04:00-20:00 ET, as on his 5-minute charts |
| EMA 9 / 21 / 50 | `ema_overlay.from_closes` | Over those bars and today's 5-minute closes |

- **Which trades count** = the provider's own rule for its minute bars: `orderflow.tape`'s volume kinds without codes 12, 13 and 22. Odd lots, crosses and negotiated blocks count in the volume and the VWAP; blocks and odd lots never set a close. A trade is placed by its SIP time.
- **Blocks move it.** On 2026-11-25 one block moved SPY's VWAP by 1.66 in one minute.
- **Against the charts' formula** ((high + low + close) / 3 × volume): at the close the two differ by a median 0.34 (SPY) / 0.38 (QQQ), at most 3.00 / 2.70, and the price is on another side of them on 242 / 201 of 6,246 five-minute closes (81 sessions).
- The prior session must have every minute from 9:30 to its own close, counted by timestamp. If not: no EMAs and no word, with the reason. The VWAP is still served.

## Confirmed or not: every minute
A minute is **confirmed** when it was built from an unbroken run of trades, or taken from a provider minute bar. Everything else is **unconfirmed**, and one is enough to take "live" away.

| What makes a minute unconfirmed | |
|---|---|
| The socket drops or authenticates again | the minute in progress, and every one until the next full minute |
| An API start in session | every minute since 9:30, up to the next full minute |
| No later trade 30 s after it ended (`BAR_SETTLE_SEC`) | a socket that died without a word |
| A trade with an unreadable price, size, time or condition list; a stamp over 30 s ahead of our clock; a trade older than the minute just closed; a fault in the code; a frame that is not JSON | the minute of the trade. Also the minute it arrived in when the condition list is unreadable, the stamp is ahead or the code failed; only that one when there is no usable time. The trade is not added |

- Only a provider minute bar confirms it again. Trades never do.
- Repeats are dropped by sequence number (`q`), or by id, exchange, time, price and size when there is none.
- A late trade into the minute just closed is added and corrects the bar in place (`rev` in the bar's id).
- An empty minute inside an unbroken run is a fact. An empty minute in a provider answer is one only when the answer goes on after it.

| `vwap.state` | When | Value |
|---|---|---|
| `waiting` | before the open | none |
| `live` | in session, nothing unconfirmed | the VWAP |
| `approx` | something unconfirmed | the sum of what is held, printed with `≈` and without a side |
| `filling` | in session, the opening minute is not held yet | none |
| `final` | after the close, nothing unconfirmed | the closing VWAP |
| `off` | no Massive feed in this process | none |

The 5-minute word shows only for a bar whose every minute since the open is confirmed. `due_ms` = a newer bar that should be here and is not: then the page says repairing instead of leaving the old word, also while the read for it runs.

## The feed and its cost
`GET /market/index-intraday` and the event `index.intraday` (on the existing `/events` stream) have one shape. Both come out of memory (`backend/supply_demand/index_intraday.py`), on the event loop that owns the book. **A page never causes a provider read.** This code writes nothing; what the all-day subscription makes the existing code write is under "Stream and store cost" below.

The page asks with one GET when it loads, and again only when the stream re-opens, when it opens for the first time and nothing is held yet, or when the page is shown after 30 quiet seconds. A GET without an answer is given up after 30 s (`CARD_LIVE_MS`, the limit the Watch and Luk chart reads use): then the old read can say Stale, and the next re-open asks again.

**One rule for a read.** A slot starts 30 s (`BAR_SETTLE_SEC`) after each 5-minute mark (`PASS_CADENCE_SEC`), from 9:30:30 to 16:05:30. At most one read per symbol per slot, whatever its answer, and only when something is missing. One read returns the whole day, so it heals every hole at once.

Provider reads, both symbols together, one session:

| Day | Served build | The first draft (#53) | **This** | What the header shows |
|---|---|---|---|---|
| Clean | 0 | 156 | **2** | exact VWAP and word all day |
| 2026-12-28 as replayed (one ping drop, host asleep 10:49-11:22) | 0 | up to 156 | **6** | exact 91% of the session |
| About 208 socket drops (2026-12-16 to 12-23) | 0 | 156 | **158** | `≈ VWAP` for 96% of the session, exact 4%. The 5-minute word for all 78 bars, about 31 s after each close |
| Provider failing all day | 0 | 312 to 468 | **160 = hard cap** | exact or `≈` from the trades; no 5-minute word |
| Half day, hard cap | 0 | | **88** | |

Every read with no page open:

| When | Reads, both symbols |
|---|---|
| 9:30:30 every market day (prior session + pre-market, for the 5-minute EMAs) | 2 |
| After a drop, a dead socket or a lost trade | 2 per repair, at most one repair per 5-minute slot. **4 when the drop runs across a 5-minute mark** (11:19:50 to 11:20:20: reads at 11:20:30 and 11:25:30): the read at the mark comes too early for the minute the stream came back in. The cap is per slot, so it holds |
| An API start in session | 2. **4 when it falls in the first 35 s after a 5-minute mark**: the read at the mark comes too early for the start's own minute |
| 16:00:30, only if a minute is still unconfirmed; 16:05:30 only if that failed | 0 to 4 |
| Weekend, holiday, before 9:30:30, after 16:10:30 | 0 |

- One read = one GET. On HTTP 429 the existing fetch repeats it, at most 3 GETs a read: 480 at worst.
- A restart can repeat only the slot it falls in: slots follow the clock, not a counter.
- `PROVIDER_READS = False` in `index_intraday.py` = no read, ever.
- The cheapest repair is finding the second client on the Massive account that kicked the socket until 12-24: with it gone, a day is 2 reads.

**Load on the event loop** (it also feeds the paper lane): SPY + QQQ are now subscribed all day. The new code is about 4.5 µs a trade and 0.1 ms a second on Ajay's Mac, so about 15 ms of the busiest second seen (3,311 trades). Not measured on the live server. More in [header_index_quotes_2026_12_28.md](header_index_quotes_2026_12_28.md).

**Stream and store cost (2026-12-29).** Both are paid all day, with or without the header on screen.
- **Stream:** one frame is about 1.1 KB (measured on an invented mid-session: 1,065 bytes of JSON, 1,110 with the event lines; `/events` is never compressed). Each frame is one symbol's whole state, at most one a second per symbol plus one per minute close or state change. So about 2 frames a second go to EVERY tab with `/events` open, also one that does not draw the header: 1,065 × 2 × 23,400 s = **about 50 MB per tab per regular session** (arithmetic, not measured live). The `quote.update` frames of the two symbols, at most 4 a second, come on top.
- **A stuck tab:** `events/bus.py` holds 256 events per tab and drops the oldest, of any type. At 6 a second from these two symbols that is about 43 s, against 64 s with the quotes alone.
- **Store:** the subscription makes the EXISTING quote persistence write SPY and QQQ to Mongo all day. `QuoteCache.update` parks the newest quote (`backend/main.py:258`), and `persist_drain` upserts it once a second (`main.py:270`, `:287-291`): about one upsert a second per symbol while it trades, and about one per 15 s from the day-frame snapshot when it does not. It is not a new writer: it overwrites the same one document per symbol in `live_quote_cache`, as it does for every subscribed name. Before, this began with the first page that showed them.

Both are his call (12 and 13).

**Isolation.** The book is told of a trade last, after the live hub, the quote cache and the accumulation tracker. A fault in it is caught twice and never reaches the read loop, the API start or the quotes. Pulled bars never go to the hub or the quote cache.

## Who would have to move for "charts, alerts and header agree" (none is changed here)
| Caller | Today |
|---|---|
| `gajjala_watch/build.py` (👀 charts), `runchart.py` | (H+L+C)/3 from 04:00: start AND formula change |
| `gajjala/si_track.py` (SI record) | (H+L+C)/3, Watch sessions; stored rows would not match new ones |
| `luk/shorts.py` (and `luk/card_frames.py`) | (H+L+C)/3, 9:30, no half-day cut |
| `scalping/sepa_watch.py`, push kind `scalp_tape` | (H+L+C)/3, no half-day cut. **Changes what rings** |
| `daytrading/api.py`, `daytrading/signals/vwap_reversion.py` | (H+L+C)/3, 9:30 |
| `supply_demand/mood.py` (a scored leg) | own (H+L+C)/3 over all rows of the day |
| `frontend/src/lib/tvcIndicators.ts` | (H+L+C)/3 of the bars on screen from 04:00; needs a served line |
| `orderflow/qqq_flow.py` | Σ price × size from 04:00: the start differs |

They would call `session_vwap.series`.

## Known behaviours
- A late trade can correct a bar after it was shown.
- **An API start after 16:10:30:** no VWAP until the next session.
- The closing auction is stamped 16:00 and is not in this VWAP. The opening auction is.
- A socket that stays up but silently loses single messages cannot be seen by the book. The ⓘ line "Checked against the provider's minute bars" is what shows it: it compares only minutes the trades had whole, and only when a read happens.
- A SPY or QQQ split makes the prior session's bars wrong for one session.

## Not verified before a deploy
- Delivery over the socket: `q`, `ds`, loss and order. Seven stored minutes were equal to the provider's bar in volume, VWAP, open, close and trade count, but those were stored trades. Re-run by hand, with his yes: `backend/scripts/session_vwap_check.py`. After a deploy the first proof is the ⓘ check line, at the first repair or the next session's 9:30:30, so possibly a day later.
- The load on the live server at the open.
- iPhone Safari.

## HIS CALL
**1. Provider reads. Nothing is deployed before he picks.** Both symbols, per session:

| Option | Clean day | 12-28 | About 208 drops | What he gets |
|---|---|---|---|---|
| **A (built)** repair at most every 5 minutes, on demand | 2 | 6 | 158 (cap 160) | live VWAP; `≈` until the next repair |
| B no reads (`PROVIDER_READS = False`) | 0 | 0 | 0 | live VWAP until the first drop, then `≈` to the close. **No 5-minute word at all.** Nothing after an API start in session |
| C one scheduled read per 5 minutes, no stream book | 158 | 158 | 158 | simplest; VWAP up to 5.5 minutes old |
| D one scheduled read per minute, no stream book | 782 | 782 | 782 | simple; VWAP 30 to 90 s old; immune to the socket |
| E A + the provider's minute bars on the existing socket | 2 | 4 to 6 | about 116 to 134 | fewer repairs, not none. Whether the account has that channel is UNPROVEN; needs one try off-hours |

| # | Question | Built | What to weigh |
|---|---|---|---|
| 2 | Which VWAP formula | the one he named | Blocks move it. (H+L+C)/3 has no block jumps and fills the same way; for an entry read that is the one I would pick. One line to switch |
| 3 | Move charts / Watch / Luk / `scalp_tape` to one source | none moved | table above; `scalp_tape` changes what rings |
| 4 | "Rejected" at VWAP | not built | candidate without a threshold: the minute touches VWAP and closes back on its old side. About 12 a session (max 58) |
| 5 | Reclaimed / lost on ONE minute | yes | median 13 a session per symbol, max 48. Outcome not measured |
| 6 | Above / below while the VWAP is `≈` | no side shown | on a day with 208 drops the side is then on screen about 4% of the time |
| 7 | SPY / QQQ on the stream all day | yes | 57 trades a second at the median, 3,311 in the worst second |
| 8 | 1-minute part on the line | arrow and time, from 1200 px and on phones | the word makes a third header row |
| 9 | Desktop block at 1200 px and up | 700 px instead of 515, same height | without the 1-minute part 552 px |
| 10 | API started after 16:10:30 | no VWAP until the next session | one more read would fill it |
| 11 | Trades without conditions | counted here as ordinary, as the provider does; the daily EMA row still treats them as unknown | not changed there |
| 12 | A slimmer or slower frame | whole state, 1 a second per symbol | about 50 MB per open tab per session. One frame every 2 s halves it, and the VWAP on screen is then up to 2 s old; sending only what changed is a bigger change on both sides |
| 13 | May SPY and QQQ be stored in Mongo all day | yes, by the existing quote persistence | about 1 upsert a second per symbol. It is what gives them a price right after an API restart; leaving them out is a change to `QuoteCache` |

Unchanged from the first draft, still his: extended hours in the 5-minute EMAs, flat at the cent = Mixed, Stale at 180 s.

## Pinned by
`backend/tests/test_session_vwap_2026_12_29.py`, `backend/tests/test_index_intraday_2026_12_29.py` (invented prices; whole days replayed on the measured kick cycle; the hub and the quotes byte-equal with the book on, off and failing), `frontend/src/lib/indexIntraday.test.ts`, `frontend/src/hooks/useIndexIntraday.test.tsx`, `frontend/src/components/HeaderIndexQuotes.panels_2026_12_29.test.tsx`, and `frontend/scripts/contracts.mjs`.
