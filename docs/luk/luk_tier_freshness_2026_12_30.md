# 🥇 Luk tier boxes: the price of today beside the dated daily close (2026-12-30)

**Display only. UNMEASURED: nobody has tested whether any of these lines helps a trade.** Built and tested on the branch
`feat/luk-tier-freshness-2026-12-30`; not deployed.

- **No provider call.** Everything stored comes from Mongo: at most four finds an answer, no write, no forced scan.
- **No new subscription.** Live frames are heard only on the stream the page already opened. No name is registered.
- **"near" is off.** `LUK_TIER_NEAR_PCT = None`: the word is never printed until Ajay gives a percent.
- **No intraday sector momentum source exists.** Sector tiers are daily and say so; nothing intraday is shown for a sector.

## The ask

Ajay via Dot, 2026-12-30:

> LUK Pullback tier freshness: LukTierBoxes one GET mount and historical close from tier_boxes.py. Preserve completed daily
> tier/prior close as dated historical, show separate cached/WS current price + RTH VWAP, timestamp, per-ticker
> stale/unavailable/no-print and current near/above/below levels, retain original trigger/stop. Distinguish intraday sector
> momentum from daily classification; test stale/disconnect/delayed resume; no new provider calls or forced scan.

## What was wrong

The boxes read once, on mount, and printed the last closed daily close with no date. During the day it looked like a price.
The daily number was right, so `tier_boxes.py` is not changed. The page now prints its date and adds today's facts under it.

## What a row shows

| Line | Source | Time shown |
|---|---|---|
| `Close 12-29 $179.83`, tier, 50 and 150 EMA | last closed daily bar, as before | the bar's own date |
| Price of today | the latest regular-session one of: live stream print, last cached trade, Luk's stored 5-minute close | its own |
| After hours / Pre-market | the latest print outside the regular session, on its own line | date and time |
| RTH VWAP | Luk's stored 5-minute bars, first bar 09:35 required (`daytrading.indicators.vwap_session`) | end of the last bar |
| Above / below / at | that price against the 50 and 150 EMA, the VWAP, the trigger and the stop, with the distance | the price's time heads the list unless the line says "Now" |
| Luk's stored pullback levels | `luk_reads.setups.pullback_reversal`, unchanged, also after a stop-out | the bar they came from |

A side never moves a tier, a plan or Luk's own state. The cache's own `vwap` field is a rolling window, not the session's, and
is never shown.

## The words

"Now" is said of one thing: a live stream print of the connection open at this moment, inside its age limit.

| State | Text |
|---|---|
| `fresh` | Now $181.20 at 10:05 ET · live stream |
| `dated` | 5-minute close at 10:05 ET: $181.20 / Last cached trade at 10:05 ET: $181.20 |
| `unchanged` | No price change seen since 10:05 ET: $181.20 · live stream |
| `stale` | Stale, 42 min old · … with the reason / Stale, live stream disconnected · … / Stale, from before the stream reconnected · … |
| `ended` | Session over · 5-minute close at 16:00 ET: $181.20 |
| `not_yet` | No regular-session 5-minute close yet |
| `not_read` | Not read since 04:06 ET |
| `no_print` | No regular-session print up to 10:06 ET |
| `unavailable` | Current price unavailable: the reason |

**Silence is not "no print".** MSTR on 12-22 has one stored bar, 04:05, read at 04:06; it traded 41.6M shares that day. "No
regular-session print" needs a read made after the first regular bar could be on file. Before that it is "Not read since".

**A stream frame does not prove a trade.** The server re-publishes an old price under a new time. So a frame dates a price only
when the price changed between two frames of the same connection, and the age counts from the earlier frame. The first frame
after any reconnect is a baseline and is never shown.

**A flat price is not "Stale" while the stream repeats it.** When the last cached trade is over its limit and the connection open
now has sent the same price inside the live limit, the row says "No price change seen since" that trade's time. A price heard
only on an earlier connection does not count.

**An answer too long on its way is dropped.** Its clock is the server's at sending time; a device that slept with the request out
would read an old price as "Now". If it lands more than 180 s after the request (the live limit), it is not used and one ask
is owed on the Watch List.

## Limits reused, not chosen

| Limit | Value | From |
|---|---|---|
| live or cached print | 180 s | `supply_demand.bounce_room.STALE_PRINT_SEC` |
| stored 5-minute close | 900 s | `gajjala.constants.STALE_AFTER_SEC` |
| earliest late ask | 300 s | `gajjala.constants.PASS_CADENCE_SEC` |
| session | the board's | `luk.tab.session_for` (00:00 to 04:00 ET is still the prior session) |

## How it gets there

- `chart_maps/luk/tier_now.py` builds the block. `GET /chart-maps/luk/tier-boxes` carries it as the last key `now`;
  `?part=now` serves it alone, with no daily bars read. `GET /chart-maps/luk` carries it as `tier_now`.
- `lib/lukTierNow.ts` judges the age, `hooks/useLukTierNow.ts` listens, `components/LukTierNow.tsx` draws.
- **Luk page:** the block comes with the board's own read, about every 5 minutes. The boxes ask for nothing more.
- **Watch List:** one GET on mount. After a stream re-open, a return to the tab, a new session or a dropped answer it may make one more
  `?part=now` GET to our own server, not before 5 minutes after the last. No event, no ask: it is not a poll.
- Off switch: `LUK_TIER_NOW_ON = False` puts both answers back as they were.

## Measured

Read only, 830 name-days (12-22, 23, 28, 29): the RTH VWAP from stored 5-minute bars against the provider's minute VWAP,
absolute difference. This compares one number with another. It is not a read on entries.

| VWAP from | Median | p95 | Max |
|---|---|---|---|
| stored 5-minute bars (shown) | 0.045% | 0.56% | 12.0% (a name with one bar) |
| the Luk card's 1-minute bars | 0.028% | 0.41% | 12.0% |

Script, run by hand: `backend/scripts/luk_tier_vwap_check.py`.

## Limits

- Most names move about every 5 minutes on the Luk page, not by the second. On the Watch List they age to "Stale".
- A cut stream is noticed at the next repaint, at most 30 s later. Until then a print under 3 minutes old can still say "Now".
  A reconnect is noticed at once.
- A flat price and no trading look the same on the stream. The words say only "no price change seen".
- A late-reported trade cannot be told from a normal one.
- With the Massive feed switched off, a cached price can be newer than the time beside it. It then reads older, never newer.
- A VWAP on one or two bars can be far off.
- An answer inside that limit can still land up to 180 s late, and then every age reads that much too young.
- **Luk page: the dropped-answer gap is closed (2026-12-30).** `LukBoard.tsx` stamps when its read went out (`asked`) and when it
  landed. An answer over the limit is dropped; the boxes ask for nothing, and the board's next read brings the prices.
- A new-session ask that fails is not repeated until a return to the tab or a stream re-open. The row stays honest ("this page
  last asked at 12-30 10:00 ET"), but that day's live prices are not shown until then.

## HIS CALL

| # | Question | Now | Other |
|---|---|---|---|
| 1 | **"Near"** | above / below / at with the distance; the word is off | a percent from Ajay |
| 2 | **VWAP source** | stored 5-minute bars | the card's exact 1-minute value, saved by the Luk pass; needs a cron rebuild |
| 3 | **Live by the second for all Luk names** | not built | a new subscription: up to about 47 names on the one Massive stream |
| 4 | **Watch List refresh** | one mount read plus one late ask after an event | refresh on that page's own poll; touches files the Daily Shortlist branch may edit |
| 5 | **Intraday sector momentum** | none shown, nothing is stored | sector-ETF minute bars in the Luk pass (new provider requests), or a new measure from the listed names |
| 6 | **Which trigger and stop** | Luk's pullback setup only (5 of 47 names had one on 12-30) | also the opening-range levels (43 of 47); today they stay on their cards |
| 7 | **On by default** | `LUK_TIER_NOW_ON = True` on the branch | `False` |
| 8 | **Name of the stored price** | "5-minute close at 10:05 ET"; "Stale" after 15 minutes because that existing limit is reused. The two limits differ: a cached trade is "Stale" after 180 s, a stored close after 900 s, so a newer cached trade can read worse than an older close | other words; one limit for both, or prefer the line that is still inside its own |

## Tests

`backend/tests/test_luk_tier_now_2026_12_30.py`, `frontend/src/lib/lukTierNow.test.ts`,
`frontend/src/hooks/useLukTierNow.test.tsx`, `frontend/src/components/LukTierNow.test.tsx`,
`frontend/src/components/LukTierBoxes.test.tsx`, `frontend/src/components/LukBoard.tierNow.test.tsx`, and end to end (stale,
90-second reconnect, delayed resume) `frontend/src/components/LukTierNow.flow_2026_12_30.test.tsx`. Synthetic prices only.
