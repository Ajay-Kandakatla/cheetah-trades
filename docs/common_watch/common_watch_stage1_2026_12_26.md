# 👀 Watch List (built as Common Watch), stage 1 review build (2026-12-26)

Ajay's request, relayed 2026-12-26 12:04 CT: "get the repurposed Gajjala's Watch / Common Watch deployed for him to
review … Display at most one qualified daily top pick per source, and max five cards per strategy, grouped by Intraday vs
Swing … allow empty top slots for no eligible candidate. Never promote prior-session triggered/stopped cards, 9/21
proximity, missing/unknown data or unverified ETF/cash gates into confirmed A+."

**Display only. No proven edge. Not a buy list.** Nothing is written, fetched, scanned, pushed or ordered. No strategy
rule changed. The order is ours, not measured.

## Renamed 👀 Watch List, and blocked charts for Minervini (2026-12-26 13:35 CT)
Ajay, relayed: "rename the combined feature's visible navigation and title to 'Watch List' (not the separate personal
/watchlist)" and "watch-only charts in sections must be labeled blocked/forming, not A+". Display only: no gate, order, risk,
cron or ingestion change.
- **Name.** The tab, the page title, the ⌘K row and the link back read "👀 Watch List" (`constants.TITLE`). The key, route,
  address params, storage keys, file names and API path stay. In ⌘K it says "every strategy" and the personal Watchlist says
  "⭐ your own names". "gajjala watch" and "common watch" still find it. Push texts and links are unchanged.
- **Description.** The new page prints "Every strategy in one place: Intraday and Swing." The old 1-, 5-, 15-minute sentence
  is drawn only with the old board: `view=gg`, a focus fallback, or the switch off. While loading neither is drawn.
- **Minervini in a correction.** The first five names of the fold "Ready, only the market blocks" are also drawn as chart
  cards, in that list's order, state watching, labelled "blocked: market in correction" (`folds.blocked`). Each needs a dated
  deal review. The fold is unchanged and still holds every row. They are never armed, confirmed, A+ or a top pick, and they
  add no "also" badge to another strategy's card. The header reads "0 ready · 5 of 27 blocked shown"; it counts tickers
  (`blocked_total`), the fold counts rows. No such card with an unknown market, or when the list is behind the last session.
- **Forming.** A row in a Forming fold that only said "watching" now says "forming".
- **First visit.** Cards, Intraday, the first strategy with cards open. On Swing in a correction that is Minervini.
- **Two section taps in the same instant** both count, on screen and in `cw.open`.

## Ajay's Watch List and the 5-min chart (2026-12-29)
The names he adds with ➕ Watch are now the first section of this page (`GET /chart-maps/common-watch/mine`), and the chart route
takes `rich=1` for a Gajjala chart with VWAP, zones, levels and the volume profile. Without it that route answers as before. The
link to the old board is a button with that board's own name. Still display only, with one write since this build, so "Nothing is
written" above no longer covers it: ➕ and ✕ change his own list, ➕ through the owner's existing add route and ✕
through the list-only `DELETE /chart-maps/common-watch/mine/{symbol}`. As shipped the page's own ➕ is held off (`CW_PLUS_ON`), so ✕ is its only write. The page is still behind `COMMON_WATCH_ON`; the ✕ route is not. See `docs/common_watch/watch_mine_rich_charts_2026_12_29.md`.

2026-12-30: his list is the first section **under the tabs**; the Daily Shortlist is above them (`daily_shortlist_2026_12_30.md`).

## Where
- Page: `/chart-maps?tab=gajjala_watch`. The old board stays whole at `/chart-maps?tab=gajjala_watch&view=gg`.
- Backend: `backend/common_watch/`. Routes: `GET /chart-maps/common-watch`,
  `GET /chart-maps/common-watch/chart/{source}/{symbol}?setup=`, `GET /chart-maps/common-watch/mine` and
  `DELETE /chart-maps/common-watch/mine/{symbol}` (the one write, list only).

## Layout: two subviews, one section per strategy (2026-12-26)
Ajay, relayed 13:18 CT: "I wanna see expandable sections per strategy of course intraday priotiry. May be create two day one
for intraday in it and another for Swing tab.." Page only; no route, rule or Chart Maps tab changed.
- **Intraday** (first, always the start) and **Swing** (`?cw=swing`, dropped with `view` and `focus` when the tab changes).
  Only the one on screen is mounted, so the other asks for no chart. Each has its own top strip. The other tab's button says
  how many top picks it holds: "Swing · 1 pick".
- **One section per strategy.** Its header is the button. Open or closed it shows the status, trade date, read time, coverage
  and counts ("5 of 27 listed · 622 in folds", plus "history 5" when there is one, from the served totals; none for a source
  nobody read), and the top pick's symbol. The link to the strategy's tab sits beside it. A closed section mounts no card and
  asks for no chart.
- **What is open at first.** The strategies holding a top pick; with none, the first one with cards; with no cards, none.
  Decided once per page load, when the strategy is first really read. With no pick, the first one waits for every earlier
  list still building, so after an api restart Swing opens Minervini and not BNF, whichever arrives first. A new top pick
  opens a section he has not tapped, unless a section under it is open: then it stays closed, so the card he is reading is
  not pushed away, and the strip and the closed header name the pick. Nothing closes a section but his tap. His taps are
  kept in this browser under `cw.open`.
- **Landing.** A top-pick tap, or `?focus=SYM`, picks the subview, opens the section, then scrolls. It does not change what
  `cw.open` remembers. Switching subviews by hand drops `focus` from the address, so a reload stays where he is.

## Switch and gate
- `COMMON_WATCH_ON` in `backend/common_watch/constants.py` ships `False`. One review commit flips that line. Off answers
  `{"state":"off"}`, reads nothing, and the page draws the old board. To roll back, revert that commit and redeploy the api.
- Owner only, through the same `_is_owner` as `GET /chart-maps/gajjala-watch`, checked before the switch. Anyone else gets
  exactly that route's `owner_only` answer and nothing is read.

## Sources

| Block | Source | Read from | Can hold a top slot |
|---|---|---|---|
| Intraday | Gajjala | stored passes and reads | yes: a live A+ only |
| Intraday | Luk (shadow) | stored passes and reads | yes: a live long A+ with a dated deal review |
| Intraday | Stock Fessor | stored day lists | never |
| Swing | Minervini (SEPA Short Term, sections 1-3) | its tab's own memo | yes: a Ready row with a dated deal review and a known market state |
| Swing | BNF 25-day dip | its tab's own memo | never |
| Swing | Antonacci Top 10 | its tab's own memo | never: ETF holdings, cash rate and splits are not verified |
| Swing | Chart Patterns | the stored scan | never |

## What a row may be called
`states.guard` is the last lock, after the adapter. It can only take a word away. A row reads confirmed ("A+") only when
all of these hold; otherwise it is folded with the reason:
- the source can confirm (Gajjala, Luk long) and its stored state says A+ now;
- the source says live, inside its own window, and the calendar agrees that session is running;
- `fresh_until` is not behind the request's clock (`states.state_now`; the page runs the same rule, one shared fixture);
- trigger and stop are both there and on the right sides;
- nothing is unknown, blocked, folded, or in a pending or completed deal.

A day source whose session is over has nothing in the open list: its rows sit in one closed "History · Thursday 12-24"
fold. "A+" is removed from every text of a row that is not confirmed.

## Lists, folds, words
- At most one top pick and five different tickers per source. Another setup or side on a ticker is a badge on its card.
  Fewer than five stays fewer: no folded row is moved up. The one exception is Minervini in a correction (above): its blocked
  rows are drawn as well as folded.
- Folds always serve the true `total`; at most `FOLD_ROWS_MAX` rows are sent (= Gajjala's own tile limit, 24).
- "No qualified setup" is printed only after a real, current read. No data, not running, still building, stale and error
  each say so in their own words.

## EMA 9, 21 and 50 on every chart (2026-12-28)
Every chart draws its own EMA 9, 21 and 50, on at first, and prints their last values with the frame and the bar they are
from. All have EMA 9 / 21 / 50 chips, Minervini and Antonacci included. Rows with only a link have no chart. Display only. See
`docs/chart_maps/ema_9_21_50_overlay_2026_12_28.md`.

## Speed and faults (`build.py`)
- What is held in memory is each source's raw read. Every request judges it again on its own clock.
- Stored sources: one thread per source, waited for at most `WARM_RETRY_SEC` in all. Heavy sources: one thread, one list
  after another (BNF, Minervini, Antonacci), never waited for. A heavy read known to be out of date says "still building"
  until it is replaced; the old rows are not shown.
- A source that fails or hangs says so in its own block. A failed read is tried again after `FAIL_RETRY_SEC` or when its
  stamp moves. **Limit:** a heavy source that hangs, instead of failing, also holds back the heavy ones after it.

Measured 2026-12-26 on the stored 12-24 data, read-only container, 2 CPUs, no session open:

| | |
|---|---|
| First answer after a restart | 0.1 to 0.8 s, 32 KB (3.8 KB gzipped); heavy lists "still building" |
| BNF ready | 8 to 11 s |
| Minervini ready | 72 to 77 s |
| Antonacci ready, everything warm | 75 to 79 s |
| Warm answer | 42 to 53 ms median of 20, 186 ms worst; 112 KB (12 KB gzipped) |
| Writes, outside calls | none, except the index checks two existing modules make when they open |

## The integration read (2026-12-26, all seven sources on, stored 12-24 data)
Saturday's page: every top slot empty with its reason; Gajjala 0 cards and 5 history rows; Luk 0 and 374; Stock Fessor "No
data"; Minervini 5 cards; BNF 1; Antonacci 5 of 10; Chart Patterns 5 of 16. Rows were compared by hand with the stored
docs and bars. On a Monday 12-28 10:00 clock Gajjala and Luk read "stale: no pass has run this session" with no card. On a
12-24 11:00 clock every read stamped later than the clock is stale. A real stored row set to A+ in memory was confirmed
inside its window, and was not six minutes later, after a dead pass, or on the next session. Fixed after that read:
- a shown card always says why it is not the top pick (`rank.why_not_top`): 30 Ready rows had an unknown market and no words;
- a pattern scan stamped later than the page's clock is stale;
- a rule that stores no pivot date reads "Still needed: a stored pivot date";
- a dip with no levels prints no dashes, and prices round half up as the server's sentences do (170.795 is 170.80);
- the long notes under the Minervini and Antonacci charts open with "Chart notes".

## Fixed after two reviews (2026-12-26)
- **Luk, unknown ADR.** His detector passes the stop check when the 20-day ADR is unknown and says so only in the words.
  Such a read is now "observed: broke out, not confirmed": that check has no verdict, the reason is on the card, no top
  pick. Checked on the stored 12-24 rows set to A+ in memory: 99 with an unknown ADR, none confirmed.
- **Minervini behind the last session** keeps no open row: they move to the Stale fold. A current row reads "armed at the
  12-24 close".
- **No rebuild from this page.** While the held Minervini list is current it is served as it is, whatever the market state
  does. The Antonacci read is handed that same list once it is past the tab's own time (2.6 to 2.8 s, no build). Each
  change of the market state still shows "still building" until the two are read again.
- **One clock for the four swing lists** (`sst.last_session_iso`). From the close until their tabs move on (BNF at 20:00 ET,
  Chart Patterns at its next scan) they read "stale: ... 12-28 is missing".
- **A day source whose new read hangs** says "still building: the Monday 12-28 read has not arrived", never "session closed".
- **`?focus=SYM`** (a Gajjala A+ tap) is answered only by a Gajjala card, else by the old board on that name.
- **Phone taps** (2026-12-26): the controls in Luk's shared chart head, and its frame menu rows, are 40 px on this page only.
- **`view`, `focus` and `cw`** are dropped when the tab changes, so coming back opens the Watch List.
- Three import allow-lists now name the read-only files of this package that use those modules: `adapters/bnf.py` and
  `frames.py` (key levels), `adapters/gajjala.py` (card frames), `adapters/antonacci.py` (Top 10).

## Not verified
- Any live session: no market was open during the build. A live A+ was tested with rows changed in memory only.
- The market state inside the running api. A cold process reads it as unknown, and the Minervini slot then stays empty.
- The Watch List does not check the news, halts or live prices.

## Tests
Page: `frontend/src/components/CommonWatch{Gate,Layout,Chart,Taps}.test.tsx`, `lib/commonWatch.test.ts`,
`pages/ChartMaps.commonWatch_2026_12_26.test.tsx`. Backend: `backend/tests/test_common_watch_{core,build,api,source_guard}.py`,
`test_common_watch_list_2026_12_26.py`,
plus one file per adapter, `frames.py` and `exits.py`.
