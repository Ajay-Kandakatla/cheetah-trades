# 🥇 Luk · Undercut and reclaim, with the Golden Cross board as a research list (2026-12-30)

**Status: PARTIAL, switched OFF. An observation, not a signal. UNMEASURED: nobody has tested whether a reclaim pays.**

| Part | State |
|---|---|
| Undercut, 1-minute reclaim, first 5-minute close; "slipped back" and "low traded again" | built |
| Six levels: daily 9 / 21 / 50 EMA, VWAP from 9:30, prior-day low, opening-range low | built |
| Golden Cross board: a new daily close under its 9 / 21 / 50 EMA | built, **left out of the recorder** (see the two fixes) |
| Slope, sector and QQQ context; invalidation level; one row per level per day | built |
| The strip on the 🥇 Luk tab | built |
| `LUK_UNDERCUT_ON` | **off.** The strip says "Undercut · reclaim: off"; nothing is asked, read or stored |
| `LUK_UNDERCUT_GOLDEN_BARS_ON` (new provider requests) | **off** |
| The full Hot Sectors / high-beta strong-stock list | **not built: that list is not stored anywhere** |
| Daily support | not built |
| Any push, any MCP event | not built |

**It needs the cron image rebuilt to run.** The reader runs in the background (cron) container. An API and page release
alone ships the code and the "off" line and nothing else. On 12-30 the running cron image did not hold
`chart_maps/ema_reads.py`, which the reader needs. An "off" line in production is the expected result, not a live feature.

## Two fixes before any shadow run (2026-12-30, evening)

From the 12-28 replay of the live build (readiness note, findings B2 and B3). Both switches stay off.

- **No history rows.** 828 of 1,047 replayed rows were history: a name joined the list and its whole day was written at once.
  Now a chain that had finished before the name's first read is not recorded, then or later. A chain finishes with its first
  5-minute close, or with the session. "First read" = the first pass of the session that had the name's bars, before the open
  included. "Before" uses the existing late rule (one 5-minute pass plus the 30-second settle), so a verdict the first read is
  on time for is kept. A chain still open at the first read is recorded with the steps it already has, marked "found late".
  The status doc keeps `first_read` and counts the chains left out (`before_first_read_n`). The page does not show that count.
- **Luk pass list only.** `LUK_UNDERCUT_COHORTS = ("luk_pass",)`. The Golden Cross names are stored nowhere, and building them can
  download the public index lists again, so that list, its daily read and its members are **not recorded**. The code stays;
  putting `"golden_cross"` back brings the download back. Everything below about Golden Cross describes that unused part.
- **Rows expire after 30 days** (`LUK_UNDERCUT_TTL_DAYS` = the house `GC.LEDGER_TTL_DAYS`, as the Luk passes). This changes Q27.

Tests: `backend/tests/test_luk_undercut_shadow_fixes_2026_12_30.py`.

## The ask

Ajay via Dot, 2026-12-30 00:13 CT:

> "add undercut and reclaim alerts on the persistent Luk strong-stock watchlist (full Hot Sectors/high-beta strength cohort,
> not a handpicked subset). Reuse existing engine/cohort and event path, detect daily 9/21/50 EMA/support and intraday
> VWAP/defined pivot undercut separately, report initial breach vs completed 1m reclaim and 5m confirmation, reference
> level, fresh time, slope/sector/QQQ context, structural invalidation and dedupe. Keep A+ criteria unchanged, no forced
> trades, no extra data feed."

Addendum, 00:29 CT:

> "Also make Golden Cross existing board (37 fresh crosses through Dec29) available as an additional research/watchlist
> cohort for undercut/reclaim monitoring without manual watch eviction or relaxing Luk gates."

## How late it is

It is not a fresh 1-minute alert. Bars are read by the Luk pass every 5 minutes, 04:00 to 16:05 ET. On 12-29 the median gap
between passes was 5.0 minutes and the longest 10.4. A bar counts 30 seconds after it closes.

Replayed on stored minutes, from the bar's close to the START of the pass that sees it:

| | 12-28 | 12-23 |
|---|---|---|
| Name already on the list at the pass before: median / 90th percentile | 4.1 / 24.2 min (130 events) | 4.1 / 6.2 min (203 events) |
| All events, with names that joined the list later: median | 117 min (648 events) | 52 min (864 events) |

- So 4 to 5 minutes at best. About 4 of 5 rows are read back for a name that joined later.
- Each step on a row says how long after its bar it was written, on the write clock (the pass itself takes a median of 14
  seconds, 93 at most).
- "found late" = an earlier pass should have had the bar, or the pass came more than 330 seconds after the bar closed (one
  5-minute pass plus the 30-second settle). A daily row carries "daily close" instead: "late" does not apply to it.

## The two lists

**Luk pass list.** The names whose bars the Luk pass loaded this time: 45 to 94 a pass on 12-29, 493 different names over
the day. It is **not** the full Hot Sectors / high-beta list. The weekly Luk roster that would be a lasting list is on its own
branch and switched off.

**Golden Cross board, research only.** The names the Golden Cross board shows at its own default floor ($10M a day): the
50-day average closed above the 200-day on one of the last 5 sessions and is still above. Rebuilt from saved daily bars,
never a typed list. No watch list, cap, seat or Luk rule changes.

Coverage of its 37 names, closes through 12-29:

| | Names |
|---|---|
| On the board at its default floor (41 crossed; 2,740 stocks scanned) | 37 |
| In the last Luk pass of 12-29, so read intraday | **0** |
| In any of that day's 78 regular-hours passes | 2 (CHWY, GPGI) |
| Enough saved daily bars for the daily read | 37 |
| At least one stored minute day, ever | 36 |
| All 10 past minute days the Luk frames use / none of them | 4 / 6 |
| Closed under the 9 / 21 / 50 EMA on 12-29 | 13 / 10 / 6 (16 names under at least one) |
| Of those, new that day | 2 / 2 / 2 (MDLN RKT · AMTM PLNT · DOO TNGX) |

- **With the bars switch off, Golden Cross names get the daily read only**, unless the Luk pass happened to load them. The
  strip lists every member and says which are "not monitored intraday".
- The daily read is written by the first good pass of the next market day, about 04:01 ET. Friday's close shows on Monday.
- The page starts with a MACD tick that shows 24 of the 37. That is a view, not membership.
- Names with old saved bars are not judged; the strip prints how many (8 of 2,740 on 12-30).

Current Explosive Growth names belong to the RVOL branch, not this one.

## The rules

Finished candles only, regular hours only, 13:00 ET as the close on a half day.

| Step | When | Candle |
|---|---|---|
| Undercut | the first close under the level after a close at or above it | 1-minute |
| Reclaim | the first later close back above | 1-minute |
| First 5-minute close | the first 5-minute candle to finish after the reclaim candle, judged once: above, or back at or under | 5-minute |
| Low traded again | after the reclaim, a low at or under the invalidation level | 1-minute |
| Daily close under (Golden Cross only) | a close under that day's EMA, and not under the day before | daily |

- A close exactly at the level is neither an undercut nor a reclaim. A wick under is not an undercut.
- A name that opens under a level has no undercut until it closes at or above it once. The strip counts those.
- One of each step per name, level and day. Two levels at one price are two rows. A name on both lists fires once and
  carries both tags.
- No minimum depth, tolerance, time limit, re-arm or cooldown. Those five constants are `None` and no such rule is built;
  setting one records an error instead of being ignored.
- **Invalidation level** = the regular-session low of day at the reclaim (Luk's own low of day). Before a reclaim there is none.

## Levels and engines, all reused

| Level | Engine | Moves today? |
|---|---|---|
| Daily 9 / 21 / 50 EMA | `chart_maps/ema_reads.py` | no: the last finished session's value |
| VWAP from 9:30 | `luk/shorts.py rth_vwap`, the Luk card's line | yes, every minute |
| Prior-day low | `luk/daily.py facts_from_frame` | no |
| Opening-range low | `luk/bars.py rth_low`, the first 1-minute candle | no |

- A level that cannot be read is "not read" with its reason, never 0. On the day a split takes effect the daily levels are
  not available for that name.
- **This VWAP can differ from the one in the page header.** The header uses the provider's average price; this one adds up
  the 1-minute candles from 9:30.
- Context, only when the row is new: EMA slopes over 5 finished sessions, the sector's stored heat, and QQQ against its VWAP
  from our own API. An unknown one says so. QQQ is not attached to a step found late.

## Reading the strip

- `GET /chart-maps/undercut` (read only) → `components/LukUndercut.tsx`, once, on the 🥇 Luk tab above the tier boxes. Closed
  by default. The closed line needs the summary, so the page asks once on load, then on the served seconds.
- **A count is names the last read still had.** A name that left the list is not read, so its later moves are unknown. It
  sits in one closed group, "Not read any more · last known", with its last read time.
- **VWAP is its own closed part**, counted apart: 175 of 178 names closed under it on 12-28.
- The price on a row is the close of the bar named beside it, not the price now.
- Amber = undercut with no reclaim yet, or a read that is old or failed. Everything else is neutral.

| What happened | What it shows |
|---|---|
| switched off | one muted line, "Undercut · reclaim: off" |
| on, but the reader never ran | "Not read yet: the 5-minute reader has not run since this was switched on." |
| read, nothing found | "No undercut recorded yet today." |
| the last read is old | the rows, with an amber "stale: last read …" |
| the stored reads cannot be opened | an amber line from the server |
| the page cannot reach the route | an amber "Undercut · reclaim could not be read"; rows already drawn stay |
| an API without this route (404), or an answer that is not this one | nothing |

## Sizing: how often it happens

Whole-day replay on names with stored minutes only. This is a count, not a rate for the whole list and not a result.

| 12-28, 178 names | read | undercut | reclaimed on 1-min | 5-min above / back under | low traded again | first candle already under |
|---|---|---|---|---|---|---|
| 9 EMA | 170 | 60 | 55 | 35 / 17 | 15 | 69 |
| 21 EMA | 170 | 40 | 31 | 22 / 9 | 7 | 78 |
| 50 EMA | 168 | 21 | 19 | 14 / 5 | 2 | 94 |
| VWAP | 178 | 175 | 166 | 111 / 54 | 52 | 55 |
| Prior-day low | 132 | 42 | 38 | 26 / 11 | 12 | 28 |
| Opening-range low | 163 | 91 | 81 | 64 / 17 | 33 | 0 |

| 12-23, 233 names | undercut | reclaimed on 1-min | 5-min above / back under |
|---|---|---|---|
| 9 EMA | 67 | 62 | 52 / 10 |
| 21 EMA | 46 | 42 | 28 / 14 |
| 50 EMA | 26 | 24 | 17 / 7 |
| VWAP | 229 | 223 | 162 / 59 |
| Prior-day low | 38 | 35 | 30 / 5 |
| Opening-range low | 126 | 120 | 92 / 28 |

Why names that left the list are kept apart (replayed at the 15:56 pass):

| | 12-28 | 12-23 |
|---|---|---|
| "5-min close above" rows | 169 | 208 |
| of those, the name was no longer read | 114 | 127 |
| of those, the last 1-minute close was at or under the level | 40 | 56 |
| "no reclaim" rows | 28 | 29 |
| of those, already reclaimed in the bars | 11 | 13 |

Scripts and raw output: `eod-audits/research/2026-12-30_luk_undercut/` (outside the repo).

## UNMEASURED

No test says a reclaim pays. Near neighbours did not: the 9-EMA dip lost in 47 of 48 cells (2026-11-16); the raid-low read
showed no signal (2026-09-26); 24 ICT, CHoCH and mean-reversion families were null (2026-11-28); the plain 50 / 200 cross was
null at 1, 5 and 20 sessions (2026-12-18).

## What it does not touch

No push. No A+ rule, grade or track record. No order and no trading path. No watch list, seat or cap. No MCP event. No cron
line and no socket. It writes only its own collection, `luk_undercut`, after the Luk pass is recorded and its lease released.

## Turning it on and off

1. In `backend/chart_maps/luk/constants.py` set `LUK_UNDERCUT_ON = True`.
2. Rebuild **both** the api and the cron images. There is no env switch.
3. After one regular session read the status doc, the lags, the counts and the pass time before trusting it.

- Main switch on, bars switch off: no bar or quote provider request, and no index-list download with the Luk pass list alone.
  With `"golden_cross"` back in `LUK_UNDERCUT_COHORTS`, its build uses the app's own stock list, which downloads its public
  index lists again once its file is 30 days old.
- `LUK_UNDERCUT_GOLDEN_BARS_ON = True` adds one 1-minute request per missing Golden Cross name per pass: 37 a pass, about
  2,900 a day.
- Off again: `False` and rebuild both. Nothing reads the stored rows; they expire after 30 days.
- Merge this branch, do not rebase it: the "A+ untouched" test reads the changes from commit `96606568`.

## His calls

None is decided. "Now" is what the build does.

| # | Question | Now | Options, and what they cost |
|---|---|---|---|
| Q1 | Turn it on? | off | needs the cron image rebuilt; one more collection; no bar or quote request, no index-list download |
| Q2 | Which Luk list? The one you named is not stored | names the pass already reads | intraday: (a) Luk screens of 10 sessions, 295 names, about 200 more requests and 26 s a pass (scaled, not measured); (b) 3 hot sectors, 250 names, changes each scan; (c) high-beta, 529 names, red and green, about 47 s (scaled); (d) a mix, not measured; (e) the weekly Luk roster, on its own branch. All mean more requests to the same provider. The daily read alone could cover (a) to (d) with none |
| Q3 | Load bars for Golden Cross names? | off, so 0 of 37 intraday on 12-29 | 37 requests a pass, about 2,900 a day, about 3 s a pass (scaled); no history load |
| Q4 | Which Golden Cross names? | the board's 37 above $10M a day | 24 with the MACD tick; all 41 without the floor |
| Q5 | Intraday EMA: yesterday's finished one, or today's moving one? | yesterday's, fixed all day | the moving one follows the price |
| Q6 | Faster than 5 minutes? | no | its own minute loop, or streamed bars for the list |
| Q7 | Daily read: only a new close under, or every name that is under? | new only: 6 names on 12-29 | all: 16 names, repeated daily. Also "closed back above"? |
| Q8 | Daily read the same evening? | next morning, about 04:01 ET | one new cron line after the evening price save |
| Q9 | Which pivots? | prior-day low, low of the first 1-minute candle | prior-week low, pre-market low, first 5-minute candle low |
| Q10 | Daily support | not built | after the Support tab fixes; which zone counts |
| Q11 | A split that takes effect today | daily levels "not available" that day | adjust the level by the split |
| Q12 | Undercut = a close under, or a wick under? | a close | a wick gives more and earlier rows |
| Q13 | VWAP from 9:30 or 4:00? | 9:30, as on the Luk card | 4:00 is a different number |
| Q14 | Should VWAP start unticked? | shown, in its own closed part | hidden until ticked; or mixed in |
| Q15 | Keep the two extra steps, "slipped back" and "low traded again"? | kept | without them a failed reclaim stays in the reclaimed group |
| Q16 | Should 🔄 scan now record undercuts too? | no, only the 5-minute pass | a tap would then write rows |
| Q17 | What opens first? | the Luk list, all levels, 24 rows a group | Golden Cross first; daily EMAs only; another row count |
| Q18 | Re-arm the same level the same day? A cooldown? | one of each per day | a number per day, or after a new close above |
| Q19 | Minimum depth, tolerance, time limit? | none | any number is yours |
| Q20 | Which 5-minute candle confirms? | the first to finish after the reclaim, judged once; it may hold minutes from before it | the first to start after it, up to 5 minutes later; or any later one |
| Q21 | A name that opens under a level | no undercut until it closes above once | count the open itself |
| Q22 | Invalidation level | low of day at the reclaim | his 5-minute candle low; the level itself |
| Q23 | Pre-market and after-hours? | regular hours only | |
| Q24 | Any push? | none; Luk pushes are off by your word of 11-25 | which levels and step; VWAP would ring for nearly every name |
| Q25 | Show it to Dot (MCP)? | no | a new event type and its tests |
| Q26 | Test whether a reclaim pays before trusting it? | not measured | a frozen study against matched names, after costs |
| Q27 | Keep the rows forever? | no: 30 days, the house retention | forever, like Luk alerts |
| Q28 | When should a wrong Golden Cross list be built again? | once a session; again after an hour only while some names have old saved bars | a rebuild when too many names have no bars, or when the list read is short. The number that means "too many" or "short" is yours |
| Q29 | A split that becomes known during the day: go on with the rows already started? | no: they stop | adjust the level by the split and go on |

**Two limits to know (2026-12-30).**

- **A wrong Golden Cross list can last a whole session.** It happens when the app's stock list does not load in full, or when
  only part of the saved daily bars could be read: the build still succeeds, with names missing. The three counts make it
  visible: `scanned_n`, `stale_n` and `no_bars_n`, shown inside the list's fold as "list built from N names read · M stale · K
  with no bars". N is every name the build went through, those with no bars included. On 12-30 it was 2,740. No rule rebuilds
  the list on the number of names or on `no_bars_n` (Q28).
- **Rows on a daily EMA or the prior-day low stop when a split that takes effect today becomes known.** The row keeps its stored
  numbers and says "price scale changed: not continued" (Q29). VWAP and the opening-range low go on.

**Both switches ship OFF** (`LUK_UNDERCUT_ON`, `LUK_UNDERCUT_GOLDEN_BARS_ON`). The detectors run in the scheduled-jobs (cron)
container, so an API + frontend release shows the strip as "off" and detects nothing.

## Tests

- Page: `frontend/src/lib/lukUndercut.test.ts`, `frontend/src/components/LukUndercut.test.tsx` (made-up names only).
- Layout in a real browser, 375 to 1440 px, dark and light: `frontend/scripts/luk-undercut-layout-probe.mjs`. WebKit is not checked.
- Backend: `backend/tests/test_luk_undercut_*_2026_12_30.py`.
