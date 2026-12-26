# Antonacci tab on /sepa: wiring, switch, guards

Research. Unmeasured. No proven edge. Spec: `antonacci` build spec v2, 2026-12-24 (§3 the tab, §8 PR 3).
The paper is Zarattini & Antonacci, "A Century of Profitable Industry Trends". Its tradable ETF version earned
7.7% a year against SPY's 10.0% (2005-2024, p25). That caveat is printed on the tab in every state.
The stock half of the tab is a Pounce stock-selection adaptation, not Antonacci's original ETF strategy.

## 2026-12-25: WP-K, the wiring (PR 3, last)

**Switch.** `ANTONACCI_ON` in `backend/sepa/antonacci/constants.py` is False. It is read on every call through
`constants.antonacci_on()`. While it is off, `GET /sepa/antonacci` answers `{"state":"off"}`. It reads nothing,
and the build module is never imported. A signed-out call gets 401.

**Route.** `backend/main.py` includes `sepa.antonacci.api.router` once, right after the SEPA Short Term router. That
router has one route, `GET /sepa/antonacci`. No other route the app registers matches that path, whether an
`@app.*` route or a route in an included router, prefixes counted. `tests/test_antonacci_source_guard.py` checks this
with starlette's own path compiler, so a later catch-all such as `/sepa/{symbol}` would fail the test.

**The /sepa switch** (`frontend/src/components/SepaShortTerm.tsx` `SepaViewGate` / `SepaViewSwitch`,
`frontend/src/lib/sepaShortTerm.ts` `sepaViewOf`, `sepaViews`, `antonacciServedOn`):

| Server answers GET /sepa/antonacci | Switch | `/sepa?view=antonacci` |
|---|---|---|
| `{"state":"off"}` (the shipped value) | Strict 8/8 \| SEPA Short Term: today's DOM, byte-equal to the pre-edit golden | the strict page, as before |
| a failed read, non-2xx, 401, a non-object, no state, an empty or non-string state | same as off | the strict page |
| any other state (`ready`, or a served `error`) | Strict 8/8 \| SEPA Short Term \| Antonacci | the Antonacci tab (`AntonacciTab`, WP-J) |

- The switch reads the route once per /sepa mount. Until the answer arrives the switch is off. A deep link to
  `?view=antonacci` therefore shows the strict page for a moment, then the tab.
- A served build `error` still counts as on. The tab shows that error; it is never an empty board.
- The button label is the tab's own title (`ANTONACCI_TITLE`).
- With the switch on, the probe and the tab each make one request. The second is served from WP-I's memo.

**Guards** (`backend/tests/test_antonacci_source_guard.py`). No module in `backend/sepa/antonacci/` imports any of
these, directly, lazily inside a function, or transitively:
- a broker: `trading.*`, `alpaca*`, `ib_insync`, `ibapi`
- push or alerts: `push.*`, `*_alerts`, `notify*`, `twilio`, `pywebpush`
- a lane: `*_lane`
- account data: `fidelity`, `portfolio`
- Common Watch
- a Mongo client: `pymongo`, `motor`

The transitive check loads every imported module in a clean interpreter. The package also makes no Mongo write
call, no `load_prices(force=...)` and no file write. Every switch ships False, and the b-word appears nowhere in the
package. Each guard has a negative case, and 21 of 21 mutants were killed
(`scratchpad/antonacci/build/wpk/mut_k.py`).

**Not changed.** Strict 8/8, the GG lane, broker, risk, alert gates and push are untouched. `pages/Sepa.tsx` is
unchanged. There is no write, no cron line and no fetch.

**Rollback.** Leave `ANTONACCI_ON` False. The switch then draws today's two buttons, and nothing migrates.

## 2026-12-25: refix, the charts and the empty reason

**Chart looks** (his 12-25 list). `PatternChart` has three opt-in `CmCurve` fields: `fillTo` (shade between two
series), `dash` and `step`. When a chart sets none of them its markup is byte-identical to before. A snapshot
recorded with the old `PatternChart.tsx` pins this (`PatternChart.curveStyle_2026_12_25.snapshot.test.tsx`). The
Antonacci tiles use all three:
- the Keltner band is shaded between its two served edges;
- the Donchian 20 upper is dashed;
- every ratcheting stop is a step line, drawn only while in trend.

**Stock cards** now draw the channel's own ratcheting stop and its exits too:
- The stop is served as `channel_stop` and drawn violet. It is never red: red is SST's stop.
- The exits are tagged "▼ ch", and the served marker says `display: "channel, display only"`.
- The legend reads "channel, display only: NOT the trade stop".
- The card's stop is still SEPA Short Term's structural stop, drawn as a level.

**Unverified industries.** An industry ETF can be in trend while its map row's holdings are not verified. It is
still never a qualifying industry. The board now names it instead of saying "no industry in trend":
- The empty reason reads `in_trend_holdings_unverified`, "{n} in trend, holdings not verified".
- The Leading industries section lists those ETFs with the note, and their charts are served.
- "No industry in trend." appears only when no ETF is in trend at all.

**MCP id.** Cards and fold rows carry SST's own `pivot_set_on`, so `ant_candidate_id` is no longer null. A row
without a pivot date serves None. Nothing guesses a date.

**Deal gate reads the review by pivot day (2026-12-25).** The tab used to take the reviewed deal file's answer per
symbol, so a "no deal found" review cleared a row with no pivot date, a row SEPA Short Term holds as "deal not
checked". Now gate 7 sends the file's answer through `sepa.deal_status.for_pivot` with the row's `pivot_set_on`
(`candidates.file_deal_for_row`), the same reading Short Term serves (`deals.for_row`):
- A no-deal review counts only when dated on or after the day the row's pivot was set.
- With no pivot date, or an older review, the row waits in "Needs a deal check". The gate reason names the review day.
- A pending, completed or ended deal, and an acquirer note, read exactly as before: they are not dated reviews.
- A name with no Short Term row already fails gate 4, so its deal gate shows the file's answer unchanged.

**Scan audit.** `sepa/antonacci/build.py` is registered in `AUDITED_SHARED_CALLERS`. It deep-copies the scan
fields it keeps, and a test pins that no reply field aliases the shared scan. The bill tripwire in
`test_antonacci_fetch.py` is now a real parity test: the script's written file reads back through `sepa.bills`.

## 2026-12-25: the Timing (5-min) tab on each swing card

His pick: "Strategy frame + timing tab". Each swing card (at most 5) has two tabs:
- **Daily channel**: the daily channel chart. This is the main tab and opens by default.
- **Timing (5-min)**: one session of 5-minute bars from 04:00 ET. It is for timing only.

**What the timing tab draws.** The bars, plus three lines copied from the daily (swing) frame of the same build:
- the pivot;
- SEPA Short Term's structural stop (the trade stop);
- the channel stop, drawn only while the daily channel is active.

The legend says each line was copied from the daily (swing) frame. The 5-minute chart makes no signal, no level and
no stop. It has no curve, no marker and no volume average. The page draws the levels from its own daily chart. If the
served copy differs from them (the board was rebuilt after the page loaded), the tab says so and asks for a reload.

**How it is read.** `GET /sepa/antonacci/timing/{symbol}` (`build.timing_reply`). The page asks only when the tab
opens, and nothing before that. It is behind the same `ANTONACCI_ON` switch: off returns `{"state": "off"}` and
imports nothing.
- One symbol per request. A symbol that is not a card on the board reads no bar and answers `not_a_card`.
- The reader is the Watch's own: `chart_maps.gajjala.bars.frames_for` with the Watch's 5-minute rule,
  `bars.tile_payload` (bars only), and the Watch's 04:00 axis (since the final round, `build.timing_axis`, pinned
  equal to `gajjala_watch.build.axis`; see below).
- The loader never writes the cache. A past session is a minute-cache read only (`daytrading.data._mongo_get_day`),
  never a fetch. The live ET session, from 04:00, is the loader's own one-day fetch (`_fetch_massive_minute`), which
  writes nothing.
- Sessions tried: the live session, then the market day before it.
- No bars returns `no_bars` with a plain sentence that names the sessions tried, never an empty chart. A failed read
  says it failed.

**Two label fixes.**
- The ETF chart header's stop is the channel's `stop_next_session`. It now reads "stop next session", so it is not
  mistaken for the step line's in-force stop.
- On stock cards, the violet channel-stop line's legend entry opens with "channel stop (display only)"
  (`build.CHANNEL_STOP_LEGEND_NAME`; the page adds the words if an older reply lacks them).

**Not changed.** Whether the channel stop or SST's structural stop is the trade stop is his call. On CART the
channel stop is 56.00, above SST's structural stop of 55.59.

Tests: `backend/tests/test_antonacci_timing_2026_12_25.py`, `frontend/src/lib/antonacci.test.ts`,
`frontend/src/components/AntonacciTab.test.tsx`.

## 2026-12-25: R1, the true-ATR research form never borrows the paper width

Review R1 (relayed by Dot). In the true-ATR research form (`channel.bands_true_atr`, labelled `true_atr_research`;
never the served rule), an incomplete OHLC window (a missing high, low or close on any row of the window, or a missing
previous close) makes that ATR band UNKNOWN (None). An unknown band fires no entry and moves no stop. Before the fix the
form silently fell back to the paper's close-change width. The first true range needs the previous close, so the first
ATR20 is at row 20 and the first ATR40 at row 40 (rows counted from 0). The paper form is unchanged: golden digests of
every fixture ETF, taken before the fix, still match. Dot's fixture now gives `keltner_up` None in the ATR form; the
paper form still gives 100.322764672521. Tests: `backend/tests/test_antonacci_channel_atr_2026_12_25.py`.

**Entry needs a known stop; an impossible price is unknown (2026-12-25, second Dot review).** Research form only.
- The ATR is the **simple mean** of the true range over 20 (entry) and 40 (exit) rows, times k = 2. It is not Wilder's
  smoothing. True range = max(high - low, |high - previous close|, |low - previous close|).
- **Refused entry.** The first stop is the entry day's lower band, known only after that close. If that band is
  unknown, the entry is refused: no ENTRY event and not in trend. The refusal goes in a separate `refused` list (date,
  close, level, reason `stop_not_known`), never in `events`. A later bar enters normally once both bands are known.
- **Impossible prices** read as missing: not finite, zero or below, an open or close outside the row's own low-high
  range by more than half a cent (`CENT`), or a high below its low (then all four prices are unknown). The open counts
  as part of a complete row. The next row's true range needs a valid previous close. A row with no valid close is no
  bar, as before: no signal and no exit check. An impossible open is never the fill price.
- **Separate outputs.** `run` returns `form: paper_close_change`; `bands_true_atr` returns `form: true_atr_research`
  and is the only one with `refused`. Nothing serves the research form. The paper form's results are byte-identical
  before and after, on clean and on damaged bars.
- The tests recompute true range, both means, both bands and the whole walk with an independent implementation, over
  complete, missing and invalid histories. Tests: `backend/tests/test_antonacci_true_atr_2026_12_25.py`.

## 2026-12-25: final round, the splits reader and the timing tab

**Splits reader.** The build's default splits reader is now `sepa.dual_momentum.read_splits` (one read-only find on
`si_share_basis`). SST's `load_splits` returned plain lists with no per-name record, so under the fail-closed shared
judge (R2) every Antonacci stock read blocked `splits_not_read`. Now a name with a record on file is judged as before;
a name never looked up is blocked; a failed read blocks every name. Coverage counts:
`backend/scripts/split_coverage_probe.py` (read-only; 160 of the 750 mapped stocks had no record on 2026-12-25).

**What proves a split read (2026-12-25, package S; replaces "a name with a record on file is judged as before").**
- **Only one file is proof:** a complete market-wide splits read, written by `backend/sepa/split_market_read.py` with its
  reader version, its question, every page's hash and a hash of the whole. One bad row (no ticker or one with a character
  no ticker has, no real date, no usable ratio), one failed or missing page, or a repeated row or page refuses the whole
  read. It proves the days it asked about and no later one; the last day only when the read finished after that day's
  09:30 ET open.
- **A page must say it is good (reader version 2, review round).** Its status must be "OK", it may carry no error or
  message, a count it gives must be its own number of rows, and no name in it may be given twice.
- **A next link gives a cursor and nothing else.** It must be the one splits address with exactly one cursor. A date,
  ticker, limit, another path or anything more ends the read with no second request. The next request is built from our
  own address and that cursor. Only a missing or null link means "last page".
- **Old records prove nothing,** whoever wrote them: `si_share_basis` splits (status `ok` included) and the
  `ssr_rule_201` day docs do not say which reader wrote them, and those readers could lose a page or a row silently. A
  split they list still counts against the name. If they and the market read do not agree, the name is unknown.
- **Two ratios for one ticker on one day** in the market read make that name unknown, not the whole read: the judge
  answers one name at a time and already has `conflict` for it.
- **The one read:** `backend/scripts/split_market_read.py`, 2025-12-16 .. 2026-12-24 fixed in code, at most 5 requests, no
  retry. `--dir` must be a new subfolder of a folder that is kept; a mount itself is refused. The "asked once" note is
  written beside it, so "once" holds for ONE parent folder: always use the same one. Raw pages are saved first, so
  `--validate-only` can judge them again with no request. `backend/scripts/split_market_check.py` recounts everything
  with the standard library only, by the same rules written again, and takes what was asked and when from the read's own
  log.
- **A rename we know but do not splice** (VSCO, now VSXY) is looked for under both tickers. The price splice stays Ajay's
  call. A split row dated on a closed day inside the judged days counts too.
- **The live tab stays blocked.** The file's path comes from the env var `SPLIT_MARKET_READ`. Nothing sets it, so no day
  is proven and no card shows. Tests: `backend/tests/test_split_market_read_2026_12_25.py`,
  `backend/tests/test_split_coverage_2026_12_25.py`, `backend/tests/test_splits_pagination_2026_12_25.py`.

**Timing tab, four fixes.**
- **No broker module loaded.** The Watch's axis module (`chart_maps.gajjala_watch.build`) loads the Gajjala alert
  sender and, through it, the broker. The package source guard forbids that, so the timing tab now uses a small pure
  axis helper in `build.py` (`timing_axis`, `timing_axis_end`) over the same clean pieces. A test pins it equal to the
  Watch's `axis` / `axis_end` on a full day, a half day and after-hours days. The 04:00 ET axis and the no-cache-write
  loader are unchanged. The half day's extended close (17:00) is copied from `chart_maps.gajjala.alerts` and pinned
  equal by a test, because that module cannot be imported here.
- **The violet line is the daily line.** The tab drew the header's channel stop, `stop_next_session` =
  max(stop, lower[T]). The daily chart's step line ends on max(stop, lower[T-1]). The tab now draws exactly the value
  the daily step line ends on, labelled "channel stop (display only)", and nothing when the step is not in force on the
  last daily bar.
- **No bars names the session.** When the 5-minute cache holds no bars, the sentence names the session the tab shows
  (the last one tried) and says the cache holds no bars for it, for example a holiday or before 04:00 ET. Never an
  empty chart; a past day is never fetched.
- **The industry filter rides through.** `GET /sepa/antonacci/timing/{symbol}?industry_filter=true` rebuilds the board
  with the caller's filter, so a card shown with the filter on finds its own timing. The page's helper
  `antonacciTimingPath(symbol, {industryFilter})` builds that path; the page hook does not pass it yet.

The router is exactly four GET routes, `/sepa/antonacci`, `/sepa/antonacci/timing/{symbol}`,
`/sepa/antonacci/fund/{symbol}` (Trending funds, below) and `/sepa/antonacci/stock/{symbol}` (Top 10, below), all behind `ANTONACCI_ON` (False).
Tests: `backend/tests/test_antonacci_build.py`, `backend/tests/test_antonacci_timing_2026_12_25.py`,
`backend/tests/test_antonacci_source_guard.py`, `frontend/src/lib/antonacci.test.ts`,
`frontend/src/components/AntonacciTab.test.tsx`, `frontend/src/components/PatternChart.hoverRange.test.tsx`.

## 2026-12-25: Trending funds, a display-only list

The tab follows only the funds `industry_map.json` maps to a house industry label. Ajay saw BUG, HACK, CIBR, the REIT
funds and the cloud funds trending in the research and not on the tab. The new section "Trending funds" sits under the
swing cards. **Funds only. No card uses this list.**

**What it lists.** The 91 funds of the research preview, by theme (`backend/sepa/antonacci/fund_groups.json`).
- Ranked: funds in trend whose 12-1 is above SPY's over the same window, highest first.
- A theme sits where its best fund sits. The page shows that fund; the theme's others are behind "+n more".
- A fund with old bars, too few bars or no 12-1 is named under "Not ranked", with the reason.
- SPY's 12-1 not known, or the last session not known: no ranking, with the reason in plain words. After the close,
  until the evening price fill, it reads "the last session's bar is not in yet".

**Scope is our label, not verified holdings.** `sector` = a sector SPDR, `broad` = a fund for a whole industry group,
`narrow` = a fund for one theme. Every row says "holdings not verified" until its `industry_map.json` row is verified.
BUG shows why: on 2026-12-24 its 12-1 was +51.0% while IGV, the fund CRWD's industry reads, was at -11.8%. CRWD still
reads its IGV row only, and that row's holdings are not verified, so CRWD stays blocked.

**No new formula, no fetch** (`backend/sepa/antonacci/fund_ranking.py`). Trend and stop are `channel.live_state`, 12-1 is
`momentum.series_momentum`, both on the cached closed daily bars. The funds ride the build's one ETF find. Price only: no
dividends.

**Served** as `funds`: `as_of`, `rows`, `n` (funds on the list), `in_trend_n`, `beat_spy_n` (the rows), `stale`,
`not_in_cache`, `reason`, `text`.

**Charts are lazy.** `GET /sepa/antonacci/fund/{symbol}` is asked only when a row is tapped. Same sign-in and switch (off =
`{"state":"off"}`), same chart as the industry rows. A symbol off the list is a named refusal and reads nothing.

**Not changed.** The industry map, every gate, the cards, the folds, eligibility and the MCP lists. Four digests of the
reply taken before the change still match once `funds` is removed.

**Checked** on the stored bars for session 2026-12-24 (read-only, writes and outside calls blocked) against the preview's
table: BUG +51.0, HACK +45.9, CIBR +29.6, REZ +14.7, WCLD +14.2, SPY +4.5, all equal. 81 of 91 funds agree on state, 12-1,
trend date and stop. The other ten were stale in the preview:
- DTCR, PHO and NUKZ have had their missing bars filled since, so they are current now.
- KRE, IAT, KBE, KIE, XME, CUT and SEA are still stale. The preview gave them a 12-1 on their own old dates; the tab gives
  none.

Tests: `backend/tests/test_antonacci_fund_ranking_2026_12_25.py`, `frontend/src/components/AntonacciFunds.test.tsx`.

## 2026-12-25: Top 10 to watch

Ajay: "It just a bunch of tickets alphabetically I was expecting a watch list of entry list for me like top 10". The list
is now first on the tab, right under the reads line. **Watch only, not tested.** It is not a card, passes no gate and feeds
no push, lane or MCP list.

**Who is on it** (`backend/sepa/antonacci/top_watch.py`; every rule is one the app already has):
- The stock's group is our industry label or our cybersecurity theme list, not a fund's verified holdings.
- The group's fund is in trend and its 12-1 is above SPY's. The stock's own 12-1 is above SPY's too, and it passes SEPA
  Short Term's dollar-volume floor.
- Its setup is SEPA Short Term's. Setup done comes first, then one thing missing; inside each, 12-1 high to low. At most
  ten, never padded. A known deal target is never listed.

**One tag a row, the first that applies:**

| Tag | When |
|---|---|
| Check deal | nobody checked the name for a deal, or the check cannot be dated against this setup |
| Watch only | the setup is not done and the split history is not proven |
| Almost | one thing is missing |
| Setup ready — watch only | the setup is done, and something below is not known or does not pass (since 2026-12-26) |
| Ready | the deal is checked, the splits are proven, the stock beats the Treasury bill, the fund's holdings are verified, and the market is known and not in correction |

**"Holding it back"** says where the setup stands ("setup done", or the one thing missing), then "deal not checked" and a
short caution when the default SEPA Short Term page hides the row ("RS 65"), then "splits not proven" and, since 2026-12-26,
the bill and the holdings. Nothing is dropped for a caution. The whole deal sentence is in the opened row.

**Splits.** The live app sets no split file (`SPLIT_MARKET_READ`), so every name reads "splits not proven" and no row can
read Ready.

**Chart.** `GET /sepa/antonacci/stock/{symbol}`, asked only when a row is opened. It is the card's own daily chart: channel
lines, the buy level and SEPA Short Term's stop. Only a stock on the list now; any other is a named refusal. No minute bars.
Same sign-in and switch as the board. When the list itself could not be built (SEPA Short Term still building, say), the
answer is an error with that reason and a "Try again", never "not on the list".

**After an api restart** SEPA Short Term's list takes a while to build. The page asks again by itself on that page's own
timer (`SST_WARM_RETRY_MS`, at most `SST_WARM_MAX_TRIES` times) and has a "Try again" button beside the reason.

**Cost.** Same memo, scan and Short Term entry as the board. One more find, only for stocks the board did not read already.

**Page order.** The full list of checked names is now last, closed, titled "n names checked for the cards (reference, A to Z)" and
sorted by ticker.

Tests: `backend/tests/test_antonacci_top_watch_2026_12_25.py`, `backend/tests/test_top10_stage2_2026_12_25.py`,
`frontend/src/components/AntonacciTop10.test.tsx`, `frontend/src/components/AntonacciTab.top10_2026_12_25.test.tsx`.

## 2026-12-26: the badge "Setup ready — watch only"

Asked (relayed for Ajay): "The watch-only badge should read 'Setup ready — watch only' even when technical scores pass but
bills/holdings are unavailable."

**What it means.** The stock's daily setup is done, and at least one of these is not known or does not pass: split history,
Treasury bill, fund holdings, market. "Check deal" still comes first when nobody checked the deal. A row whose setup is not
done keeps "Watch only" or "Almost", as before.

**Ready now needs every one of them to be true.** Anything missing or unclear counts as not true.
- Bill: the stock's 12-1 against the bill over the same days (`momentum.absolute_check`, the cards' own check). No bill is
  loaded in the app, so every row says "Treasury-bill rate not loaded".
- Holdings: the issuer's own list (`holdings.py`, see `docs/antonacci/holdings_evidence.md`). No list is on file and no age
  limit is set, so every row says "fund holdings not verified".
- So **no row can read Ready today**, for three separate reasons: splits, bill, holdings.

**Three different things. Do not read one as another.**

| | What it says | Where |
|---|---|---|
| Structural watch | the daily setup is done, or nearly | this list and its badge |
| Swing qualification | the stock passed every gate of the tab | the swing cards only |
| Entry timing | when to act inside a day, hourly or 5-minute | the card's Timing tab, on its own; the badge says nothing about it |

**On the page.** The closed row prints the first three "Holding it back" words, then "+2 more". The opened row prints them all,
with the full bill and holdings sentences. The stock's own words come first, the ones every row shares come last. The page
prints the served badge. It refuses "Ready" unless the row's own flags agree, and refuses the new badge on a row whose setup
is not done; both then read "Status not known".

**Not changed.** Who is on the list, the order, the levels, the cards, every gate and every switch.

**Checked** on the stored 2026-12-24 session (read-only): the same ten names in the same order. EXEL, CURB, SMA and EXR read
"Setup ready — watch only"; the other six read "Check deal".

Tests: `backend/tests/test_top_watch_badge_2026_12_26.py`, `backend/tests/test_antonacci_holdings_2026_12_26.py`,
`frontend/src/components/AntonacciTop10.test.tsx`.
