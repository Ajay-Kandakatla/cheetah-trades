# Ajay's Watch List and the 5-min chart on the 👀 Watch List page (2026-12-29)

Ajay: "When I am adding this to Watch now where are they going? I need to have a Ajays watch list with removable button when I
do the watch plus button please.. In the same watch list we have multiple straegies with expandable Charts with Order book, and
also Volume profile and 9, 21 and 50 EMA and VWAP please on a 5 min time frame by default"

**Display only. No proven edge. Not a buy list.** No gate, alert, push, lane, order, seat rule or cron changed. No new minute
fetch. The page writes only to the owner's own list. As shipped the ✕ (a list-only remove) is its only write; the page's own ➕ / ➖ (the existing routes) is held off behind `CW_PLUS_ON`.

**Base**: this branch is the deployed release commit `18e98b41` plus the Watch List only.

## Where a ➕ goes
To the one owner list the old board has always kept. The new page did not read it, so a name he added showed only on the old
board. It is now the first section of the page, **Ajay's Watch List**, newest first, with ✕ to remove. The way to the old board
is a button that carries its own name ("👀 Gajjala's Watch", `gajjala_watch.constants.TAB_LABEL`).

2026-12-30: his list is the first section **under the tabs**; the Daily Shortlist is above them (`daily_shortlist_2026_12_30.md`).

## What shows where

| Row | Opens on | 5-min chart drawn from |
|---|---|---|
| Ajay's Watch List | the 5-min view | the old board's stored tile of that name |
| Gajjala card or list row | the 5-min view | the chart route with `rich=1` |
| Any other strategy | its own chart, `5-min` one tap away | the old board's tile when the name is on his list, else the chart route with `rich=1` |
| Fold and history rows | text, as before | nothing |

The start view is chosen by source only, never by "is it on his list": the list can arrive after the first paint and the view
would flip. 5-min first where stored bars exist by construction; elsewhere the strategy's own chart first (his 12-25 pick:
"honor the time frames of the strategies"). The order book is off on this page (`CW_BOOK_ON = false` in
`frontend/src/lib/cwRich.ts`); it returns with the shared expanded chart, which is a separate draft and not in this branch.

## The two data paths
1. **Old board's tile**: `GET /chart-maps/gajjala-watch?symbols=A,B`, unchanged. 1 / 5 / 15-min, EMA 9 / 21 / 50, VWAP, zones,
   levels, volume profile, its own as-of.
2. **Chart route**: `GET /chart-maps/common-watch/chart/gajjala/SYM?setup=&rich=1`. Three stores, never a minute fetch.
   - `rich=1` leaves the VWAP curve, the zone bands, `levels` and `vprofile` as the frames engine served them. Gajjala's lines,
     the entry mark and their words are the same with and without: a read that is not live prints TRIGGER, never the buy
     wording, and "A+" is printed only on a confirmed row.
   - VWAP, zones, levels and the profile exist there **only when the old board also holds the name this session**. Without that:
     bars and averages, `bands: []`, `levels: null`. Nothing is made up.
   - No `setup` (a row of another strategy) = no line and no mark.
   - Only the exact value `1` counts, and only for `gajjala`. On any other source the flag changes nothing. Without it the answer
     is byte for byte the one from before.

**His list**: `GET /chart-maps/common-watch/mine` (`backend/common_watch/mine.py`). Owner first, then `COMMON_WATCH_ON`, as for the
other two routes. It serves the title, the names in the old board's own order (`colls.newest_first` over `colls.top_stamps`: a ⬆
counts as newer, undated names last), his ➕ time (never the ⬆ time), the cap and the words. A read that fails is
`state: error`, never an empty list.

**Lazy**: the board request reads neither his list nor a chart. A 5-min read starts only for a box that shows that view and is
near the window. No order book, so no depth request.

## Where the full chart can exist: one census, 2026-12-29 14:50 ET

One afternoon, not a study; the counts move with the session. Re-run by hand: `backend/scripts/common_watch_reach_probe.py`
(read only; it joins the two scratch probes these numbers came from; the joined script itself has only been compiled).

| What | Count |
|---|---|
| Strategy cards on the board | 18: Luk 3, Minervini 5, Explosive Growth 5, Long Term 5. Gajjala: 0 cards, 223 fold rows |
| Of those 18, any stored minute bar | **0** |
| Explosive Growth / Long Term cards with a chart of their own | 0 of 10 (a link) |
| Gajjala names read that day | 83: VWAP / zones / levels / profile for 34, bars and averages only for 49 |
| Names seated on the old board | 59; his list 17 of 18 |
| Seated names whose chart route answer has 1-min bars only | 26 of 59 (11 not on his list) |
| Marks on the 59 served tiles | 1,333 🔀 cross marks (about 22 a tile), plus 💋 trigger / stop, 🎾 and FVG lines |

So the full 5-min chart is there for the names on his list and for names the 🚩 pass read. The strategy cards of that afternoon
had none.

## Cost

| | |
|---|---|
| Chart route's reader, a name with nothing stored | 1 ms warm, 212 ms cold (3 finds) |
| Chart route's reader, 83 Gajjala names | median 3.1 ms, p95 8.2, max 41 |
| Old board's read of one name | 7 to 14 ms warm, 96 cold; 37 to 165 KB |

The board answer, timed on this Mac under load with invented rows (nine sources, seven rows each; 200 `build.assemble` runs a
process, five processes each way, old and new code in turn, after one warm-up run):

| | Median of each process | Worst run |
|---|---|---|
| Before | 3.0 to 4.6 ms | 17.4 ms |
| After | 3.6 to 4.9 ms | 21.9 ms |

The two ranges overlap: no slowdown shown. The test's own 200 runs, three processes each: medians 4.4 / 6.9 / 6.3 ms before and
5.1 / 4.3 / 5.3 ms after. Its worst runs are not comparable (1.2 to 1.8 s before, 29 to 37 ms after): before the edit its first
run also paid for the first imports.

## The cap
- His list holds 18 (`gajjala_watch.constants.MAX_SYMBOLS`). The seats the app fills by itself have their own 18.
- At 18 a ➕ is not refused: it replaces the name that has been on the list the longest and is not 🎯 A+ this session. It is refused
  only when all 18 are A+, or when the A+ read fails. The served sentence says so on the page.
- A ➕ also asks the watch to read that name's minute bars.

### What this branch does at 18 names
Nothing new. The existing add route replaces his oldest name that is not 🎯 A+ and says which one. This branch adds no eviction and
no cap change. The page's own ➕ on cards and rows is held off (`CW_PLUS_ON = false` in `frontend/src/lib/cwMine.ts`) until he
chooses the list model. The ➕ buttons that already exist elsewhere (the ticker chart, the Gajjala boards) work as before, and the
names they add show in his section.

## ✕ is list only; ➖ is as it was
- **✕ in Ajay's Watch List**: `DELETE /chart-maps/common-watch/mine/{symbol}`, owner only. The name leaves his list. The app's own
  seats and their dismiss lists are not touched, so the scanner may still seat that name on the old board by its own rules. An ✅
  all-rules seat can stay up to 5 sessions from the day it last met the rules, a 📅 runner seat up to 10 sessions from its run
  day (both count that day).
- **➖ on a card, and the old board's own remove**: unchanged. The name leaves his list and is dismissed for the day from the app's
  own seats (🤖 auto, ✅ all rules, 🌆 end of session, 🌙 end-of-day potentials). A name off his list that held such a seat answers
  `dismissed`, not `removed`. One thing did change on every board that has the button: a failed save on the old ➕ / ➖ now says so
  ("The watch list could not be saved — try again"), where it used to say nothing.

## Still only on the old board
▦ columns and the one-scroll layout; per-screen layouts and the frames menu; ⤢ full screen with ◀ ▶; per-second live candles; ⬆ move to
top; the tags row and its chips; the 👤 / 🎯 / 🤖 sections and 🚫 not in Fidelity; ▶ run rules; 🤖 auto potentials; ✅, 🌆 and 🌙 seats; the 🆕
strip; the 📅 runners strip and track record; the 📍 pullback lines toggle; the 🎯 entry line fold; the 📊 refresh footer; the
average-volume line switch; the TV-style chart toggle, TV ↗ and Yahoo ↗.

## Switch
No switch of its own on the backend: the GETs ride `COMMON_WATCH_ON`; the ✕ route does not. To roll back, revert this branch's commits.

## Tests
Backend: `backend/tests/test_common_watch_mine_2026_12_29.py`, `test_common_watch_rich_2026_12_29.py`. The older
`test_common_watch_gajjala.py` passes untouched.

## Acceptance checks (2026-12-29)
Display and tests only: no gate, alert, lane, order, scanner, seat rule, cap or cron changed.

Test files: **BE** = `backend/tests/test_watch_mine_acceptance_2026_12_29.py`; in `frontend/src/`: **Store** =
`lib/ggWatchList.saveFailed_2026_12_29.test.ts`, **Page** = `components/CommonWatchMine.acceptance_2026_12_29.test.tsx`,
**Captions** = `components/CommonWatchRich.captions_2026_12_29.test.tsx`, **Wire** = `components/CommonWatchWire_2026_12_29.test.tsx`,
**Mine store** = `lib/ggWatchList.mineOnly_2026_12_29.test.ts`, **List-only** = `components/CommonWatchMine.listOnly_2026_12_29.test.tsx`.

| Check | How it is met | Tests |
|---|---|---|
| His list is apart from the scanner caps | His names are the `owner` doc (18). The app's seats are other docs with their own 18 | BE `test_the_apps_seats_at_their_cap_do_not_block_or_count_against_his_add`, `test_his_list_at_its_cap_replaces_his_oldest_and_leaves_the_apps_seats_alone`, `test_NEGATIVE_an_app_seat_never_lands_on_his_doc` |
| Nothing is added from chat | The add route is the only caller of the owner add; no chat, model or agent module imports the store or names the route | BE `test_the_add_route_is_the_only_caller_of_the_owner_add`, `test_no_chat_model_or_agent_module_can_reach_his_list`, `test_NEGATIVE_the_scanner_bites`, `test_NEGATIVE_anyone_else_is_refused_and_nothing_is_written` |
| Add from a Watch List card | Held off (`CW_PLUS_ON = false`) until he chooses the list model. Switched on, it is the ➕ in the card head; the test switches it on | Wire "NEGATIVE: as shipped, no card and no row of either subview has a ➕…"; Wire "➕ on a card puts the name on top of his list, with no reload" |
| Add from the ticker chart | The same ➕ is on every chart that is not `chartOnly`, the ticker page's levels chart included | Page "a button outside the Watch List puts the name on top at once", "the ticker chart has the button" |
| Shows at once, survives a hard refresh | The row is drawn from the server's answer to the add; a fresh page reads the list again | Page "a button outside the Watch List…", "survives a hard refresh" |
| Second device | The list is read again when the tab is shown or the window gets focus. No timer | Page "another device" (six tests), Store "refreshGgwList" |
| Scanner refresh | The app's minute step writes its own doc only | BE `test_NEGATIVE_an_app_seat_never_lands_on_his_doc`, `test_a_removed_name_stays_off_until_he_adds_it_again` |
| Repeated adds | `added`, then `already`; one row | BE `test_three_adds_of_one_name_are_one_row` |
| A removal stays | Only a new ➕ of his brings the name back | BE `test_a_removed_name_stays_off_until_he_adds_it_again` |
| Remove is list-only | ✕ calls the list-only route. Not touched: the scanner's seats and its dismiss list. The old ➖ is unchanged and still also stops the scanner seating the name that session | List-only "✕ takes the name off his list only", "NEGATIVE: ➕ / ➖ on a card still asks the old route"; Mine store "removeMineOnly", "the old route is as it was" |
| A failed ✕ | The row stays and says "The watch list could not be saved — try again" | List-only "NEGATIVE: … the row stays and says the sentence" |
| No order book, no depth request on this page | The book is off; it returns with the shared expanded chart, a separate draft that is not in this branch | List-only "no order book on this page"; Wire "his row opens the 5-min box" |
| A failed save | The list stays as it was and the card says "The watch list could not be saved — try again" (`payload.STORE_TEXT["error"]`) | Store "a save that failed", Page "a failed add", BE `test_NEGATIVE_a_save_that_fails_says_so_and_changes_nothing` |
| CRML is not CRMX | Names are compared whole, never by their first letters | BE `test_crml_and_crmx_are_two_names`, `test_NEGATIVE_crm_alone_is_not_on_the_list_and_removing_crml_keeps_crmx`; Store "CRML and CRMX" |
| The chart says its source and frame | "5-min · stored minute bars · as of 10:05" under the chart, never on the Strategy view; no as-of served, none printed | Captions "the source line" |
| The volume profile is labelled | "Volume profile: up / down volume estimated from 1-minute bars. Not institutional flow.", only while it is drawn | Captions "the volume-profile line", "NEGATIVE: the words" |
| Old Gajjala controls untouched | No component of the old board changed; the shared ➕ / ➖ store now says when a save failed. The board is one button away | Wire "the old board is a button, first in the head, and opens view=gg" |

- ➕ / ➖ is a toggle: a second tap removes the name.
- At 18 names an add replaces his oldest name that is not 🎯 A+.
- A name added on another device shows when the tab regains focus, not live.
- No provider is named under the chart: the stored bars do not record one. The code that stores them today reads Massive only
  (`daytrading.data`).
- A focus refresh that gets a read fault keeps the last good list on screen; only `owner_only` hides it (Store
  "NEGATIVE: … on a refresh keeps the last good list", "NEGATIVE: owner_only on a refresh still hides the list"). The ordinary
  read after a write behaves as before.

### Local staging run (2026-12-29)
Run before ✕ became list only and before the book was switched off: its ✕ went through the old remove route.

It ran on the backend of an earlier review line of this work (same Watch List code), not on this branch: an empty throwaway
database, no internet, no provider keys, a made-up owner identity. Nothing live was touched and nothing was deployed.

- Routes, two clients: 22 of 22. Add, three repeated adds (`already`, one row), CRML and CRMX as two names, the second client's
  next read, an api restart, the app's seat doc at its cap of 18 (not in his list, not in his count, untouched by his add), a
  removal that persists across a restart, a save with the database down (answers `error` with the served sentence after about
  50 seconds, list unchanged), his 19th name replacing his oldest, a non-owner add and remove (404, nothing written).
- Browser: a name added from the second client shows when the window gets focus, with no reload; a hard refresh keeps it; ✕
  leaves only after the server confirms and stays gone after a hard refresh; at 375 px wide the section does not overflow.
- Not exercised in a browser there, because an empty database has no cards and no bars: ➕ on a card, ➕ on the ticker chart,
  the 5-min chart with bars and its two captions. Those are covered by the component tests above and wait for the
  review build.
- With the database down the whole app shows its not-found page (an existing behaviour of the page guard), so the failed
  save was checked through the routes and the component tests, not in the browser.

## Checks on this branch (2026-12-29, base = the release commit `18e98b41`)
This branch is `18e98b41` plus the Watch List only. Not a full run: the Watch List test files and their neighbours, run on this
branch and on `18e98b41` itself. No test fails on this branch only. Three fail on both, none of them this change's:
`test_common_watch_api.py::test_the_switch_ships_off` and `::test_the_switch_is_read_per_call` (the review switch is on on the
release line), and `ChartMaps.commonWatch_2026_12_26.test.tsx` "on: the tab and the title read 👀 Watch List…" (its pinned
line says "Intraday and Swing." and the page has said "Intraday, Swing and Long Term." since the Long Term sources landed).
That last file is left exactly as released. A full run on this branch waits for the owner's decision on the list model.

## Known backend failures, measured on an earlier review line, not on this branch (2026-12-29, worktree venv, Python 3.9.6)
**Every total and row below was measured on that earlier line**, the first branch of this work. It also carried the
breakout-breadth fix, and it predates the header change that is now deployed. The full backend suite has not been run on this
branch; that run waits for the owner's scope decision.

The full backend suite did **not** go green on that line. Full run with `--continue-on-collection-errors`: 34 failed and one
collection error, 44,232 passed. Without that flag it stops at the collection error. The api image runs Python 3.11; nothing here
was run in it.

**One of the 34 came from this change**: the depth import guard G8, which did not list `CommonWatchBook.tsx` then. It is listed now
and G8 passes; it is never a failure to skip. The full suite was not run again after that. The rows below are not this change's.
"HEAD" = seen again on an untouched copy of `902e4017`, that earlier line's base, not this branch's.

| Tests in `backend/tests/` | Failures | Cause | HEAD |
|---|---|---|---|
| `test_holdings_loop_stall.py` | collection error | `str \| None` in `portfolio/api.py` (same file as main) under Python 3.9 | yes |
| `test_crontab_entrypoints.py` | 7 | the same, through the `portfolio` imports | yes |
| `test_accumulation_share_basis_2026_10_06.py` | 1 | the same kind of Python 3.9 type error | yes |
| `test_common_watch_api.py` | 2 | `COMMON_WATCH_ON` is on (review switch) | yes |
| `test_antonacci_source_guard.py` | 4 | `ANTONACCI_ON` is on (review switch) | yes |
| `test_antonacci_timing_2026_12_25.py` | 3 | same switch | yes |
| `test_top10_stage2_2026_12_25.py` | 2 | same switch | yes |
| `test_antonacci_build.py`, `test_antonacci_fund_ranking_2026_12_25.py`, `test_eligibility_2026_12_24.py`, `test_mcp_antonacci.py`, `test_splits_pagination_2026_12_25.py` | 1 each | same switch: 14 pins in all, not 11 | yes |
| `test_analyst_targets_readonly_2026_12_27.py` | 1 | 45 protected files differ between HEAD and main; this change's own files add 0 (the test's own matcher) | by the matcher |
| `test_sst_live_unchanged.py` | 1 | `chart_maps/ema_reads.py` and `chart_maps/luk/tier_boxes.py`, both already on the branch, import `sepa.short_term` | yes |
| `test_sst_api.py` | 1 | the detector test | yes |
| `test_deal_sweep_2026_12_25.py` | 1 | its scratch file `names53.json` is gone | yes |
| `test_hermes_bridge.py`, `test_ollama_chat.py` | 1 each | no `backend/.env` in the worktree | yes |
| `test_board_fallen_pool.py` | 0 or 1 | compares two answers with a clock stamp; fails when the second ticks over. Passes alone | yes |
| `test_luk_short_pass_2026_12_22.py` | 0 or 1 | compares two runs with their measured `wall_s` (0.0 against 0.001). Failed 3 of 3 alone too | yes |
| `test_gajjala_watch_night_negatives_2026_12_06.py` | 0 or 1 | compares two loop runs; failed in the full run, passed alone. Cause not pinned | passed alone |
| `test_gajjala_watch_eodpot_wire_2026_12_02.py` | 0 or 1 | `wall_s` again; passed in the full run, failed once in a partial run, passed 3 of 3 alone | passed |
| `test_tape_parallel_fetch_2026_10_18.py` | 0 or 1 | a timing count in the retry test; failed once in a later full run (31 failed, 44,240 passed, one collection error), passed 53 of 53 twice alone | passed alone |

The two switch groups are red on purpose while the review switches are on. Their pins and every other row are left as they are.

## Not verified live
Nothing here ran against the live api or a live Gajjala A+. Those were tested with invented rows only.
