# Daily Gainers · previous session (2026-12-29)

Ajay's request, relayed 2026-12-29: "Do this everyday please and add it to Ajay Watch list section with Orderblock value and
Volume profile charts.. remove them the next day."

**Display only. No proven edge. Not a buy list. Owner only.** One stored list per finished session. It never touches his own
watch list, a scanner seat or cap, an alert or an order.

## Where
- Page: `/chart-maps?tab=gajjala_watch`, a closed section after the last strategy, in all three subviews.
- Backend: `backend/daily_gainers/`. Routes, both GET: `/chart-maps/daily-gainers` and `/chart-maps/daily-gainers/chart/{symbol}`.
- Store: Mongo `daily_gainers_cohorts`, one document per session, `_id` = the session's date.

## What is on the list
- The top 30 by % change: close over the previous market day's close, from our stored split-adjusted daily bars. Ties go to
  the larger dollar volume, then A to Z. Only names that rose.
- Close at least $1.00 and at least $5,000,000 traded. Dollar volume = close x day volume.
- Names known to trade OTC are left out.
- An index or a coin our price store also holds (`^GSPC`, `BTC-USD`) is not a share: it is never ranked and is counted with the
  records that could not be read.
- A class share stored under both spellings (`MM.A` and `MM-A`) is one name. The dash record speaks for it.
- **Only a bar shown to be from after the close is ranked**: the price record was stored after the regular close plus the
  app's settle seconds (13:00 ET close on a half day).

It is **our stored names, not the whole market**. The coverage line says how many of them have a confirmed close.

### Marked amber, still ranked
| Chip | Meaning |
|---|---|
| Exchange not on file | we store no exchange for it, so it may be OTC |
| Split not checked | no split check dated that session. The hover text gives the last one |
| Leveraged: ... / Leveraged or inverse fund | from the stored leverage map or fund category |
| Leverage unknown | neither source answers |

The order block line says "Too few daily bars to look" when a new listing has fewer bars than the engine needs, so it does not
read as searched.

A past split is a grey chip with its ratio and date.

### Listed apart, no rank
| Group | Why |
|---|---|
| Not confirmed final | the bar was stored before the close, or a later bar re-stamped the record. Only names that would have made the list are shown; the total counts all |
| Held: split not proven | a known split (either way) falls between the two closes, or the closes are 5x or more apart with no clean split check |
| No session bar | our price store has no bar for the day, but other stored data shows the name moved. No % is given |

## Where the numbers come from
| Number | Source |
|---|---|
| Price, %, dollar volume | `price_cache` daily bars |
| Order block | `supply_demand/smc.py order_blocks`, unchanged, on daily bars |
| Broken or intact | a later daily close under the block's low = broken. A close exactly at the low is not. Same rule as `demand_reentry.in_ob_read`, pinned by a test |
| POC, VAL, VAH, buy, sell | `orderflow/tape.py volume_profile_delta`, 40 rows, 70% area |
| 1-, 5-, 15-minute charts | minute bars or Gajjala reads already stored. Nothing is fetched |
| 9 / 21 / 50 EMA, VWAP | the Watch's own code |

- An order block here is the price range of the last down day before a larger up day. It is a pattern in past bars. It does
  not show orders waiting at that price.
- Every block shows its range, timeframe, the day it formed, its age, and its status **with the date it was read at**. The low
  of the range is the price a daily close must go under to break it.
- Buy and sell are **estimates** from whether each bar rose or fell. Not actual buys and sells. The list's profile spreads each
  day's volume evenly over that day's range.
- The blocks, the list's profile and the daily chart are computed from the same bars and saved together, so a later split or
  price rewrite cannot move one without the others.

## Each evening
- A new session gets its own document in one write. The page then shows only that one. Yesterday's names are gone from the list.
- Older documents stay in the store as history. Nothing deletes them. About 440 KB each.
- A session is built from 20:00 ET, never earlier, so the 16:30 price scan has run.
- Weekends, holidays and half days come from the app's market calendar. A Saturday run builds Friday.
- Running it again changes nothing and writes nothing.

### What the page says
| State | When | On screen |
|---|---|---|
| ready | the last finished session has its list | the rows |
| pending | a newer session closed, not built yet, before 04:00 ET of the next market day | "not built yet". The old list is only in a closed fold named "not current" |
| stale | the same, after 04:00 ET | "missing". The old list is only in that fold |
| never | nothing stored | "No list stored yet." |
| error | the store did not answer | "The list could not be read." |
| off / owner_only | switch, or not the owner | no rows |

"Last built" gives the date and time of the last successful build.

## When a build fails
**Nothing is written and the last good list stays.** The page marks it as not current. A build fails when:
- any stored collection cannot be read (`read:<name>`);
- a ranked name's full price record is missing, moved or was re-stamped since it was ranked (`frame:<symbol>`);
- no name has both closes (`no_names`), or none has a confirmed close (`not_provable`).

A rebuild that has fewer confirmed closes than the stored list is refused (`thinner`).

**A missed night cannot be caught up later.** A price record's time stamp proves only its last bar. Once the next session's
first price update adds a bar, the day before can no longer be proven final, and the build fails. Catch up the same night, or
before that update.

## Switches (`backend/daily_gainers/constants.py`)
| Switch | Ships | Effect |
|---|---|---|
| `SERVE_ON` | True | False: both routes answer off |
| `NIGHTLY_ON` | **False** | True: built last in the 20:15 ET Gajjala nightly, behind its own fence. A failure there changes nothing else |
| `GROUPED_ON` | **False** | True: the whole market from the provider, two calls a night |
| `MIN_COVERAGE_SHARE` | None | a number: a list below that share of confirmed closes is not saved |

**Why the nightly build ships off.** On 2026-12-29, 3,804 of 4,088 stored names had a confirmed close. Only 16 of those came
from anything other than the 16:30 scan. Had that scan failed, the night would have produced a list of 2 names from 16 of
4,088. With no minimum set, such a list is saved and shown in amber with its true counts. The minimum is his number to choose.

## Run it by hand
Last finished session, look only:
```bash
docker exec -w /app cheetah-market-app-api-1 python -m daily_gainers.build --dry-run
```
Build and store it:
```bash
docker exec -w /app cheetah-market-app-api-1 python -m daily_gainers.build
```
One session by date, or replace a stored one:
```bash
docker exec -w /app cheetah-market-app-api-1 python -m daily_gainers.build --session 2026-12-29
docker exec -w /app cheetah-market-app-api-1 python -m daily_gainers.build --session 2026-12-29 --rebuild
```
It exits 0 for `written`, `have` and `dry`, and 1 for anything else.

To turn the nightly build on: set `NIGHTLY_ON = True`, change the ✨ entry that says it is off, and the pins that hold it off
(the page contract and the nightly test), then deploy the api, the cron image and the frontend. No crontab line is needed.

To turn the section off: `SERVE_ON = False` and deploy the api.

## Known limits
- Movers our store has no bar for are missing from the ranking. On 2026-12-29 there were 25 of them, the day's two largest
  included. They are in "No session bar".
- The 16:30 volume is lower than the final volume, so a name can miss the $5,000,000 line.
- A split under 5x that is not on file cannot be detected. The amber chip is the only sign.
- The order block scan covers the last 60 daily bars and sizes the up day against the last 14 days. A later day can change
  which blocks are found, so the saved list is never recomputed. The up-day test can pass on a small gain.
- Minute charts exist only for names the app already stored minutes for.

## Tests
- `backend/tests/test_daily_gainers_*_2026_12_29.py`. The integration file covers refresh, failed refresh, his list and the
  scanner seats byte-identical, a reverse split, the 18-name caps, read-only routes, and a source guard against order, alert
  and push code.
- All fixtures are made-up names and prices. The 2026-12-29 seed and the staging walk live outside this repo, because they
  hold provider prices.

## HIS CALL
"Built" = what ships unless he says otherwise.
1. Turn on the nightly build (20:15 ET)? Built: off.
2. Use the whole market instead of our stored names? Two provider calls a night on the plan he has. It would bring in the
   movers we have no bar for, and allow a missed night to be caught up. Built: stored names.
3. How many confirmed closes must a list have before it may be saved? Built: no minimum, amber whenever any are missing.
4. Exchange not on file (23 of the 30 on 2026-12-29): rank with an amber chip (built), or hold until known?
5. Split not checked that day (10 of the 30): rank with an amber chip (built), or hold?
6. Bars not confirmed final: listed apart without a rank (built), or ranked with a flag?
7. The list's volume profile: from daily bars, which every name has (built), or from minute bars where stored? Other lengths
   than 60 daily bars, and 09:30 through after-hours for the session one?
8. Fetch and store minute bars for the 30 names each night, so all have 1/5/15-minute charts? 30 to 60 provider calls a night.
   Built: stored bars only.
9. Leveraged and inverse funds: ranked with a flag (built), or their own group? Detect the rest by fund name?
10. Common stock and ADRs only, or ETFs and other types too (built)?
11. Dollar volume as close x volume (built), or VWAP x volume?
12. Order blocks on 5- and 15-minute bars too, after the 24-hour audit is settled? Built: daily only.
13. What counts as an order block (up-day test, which ATR, how far back)? This list follows what he decides in that audit.
14. Broken blocks: in a closed fold (built), or hidden?
15. After the next close: move the old list to a fold at once (built), or keep it up until the new one is ready?
16. A missing list turns from "due" to "missing" at 04:00 ET (built). Another time?
17. The section: closed and last on the page, in all three subviews (built). Move it up beside his own list, or open by default?
