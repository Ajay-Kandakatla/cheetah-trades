# 📑 Filings tab — StockTwits @FilingTracker posts, price since each post, 🔥 Hottest attributes (2026-12-16)

Ajay, 2026-12-16 20:15 ET: "Can you please track all the filings by this channels notification... add them to a new
tab and track their progress from today in that tab keep track of the price create a table". 20:40 ET: "please have
themes for them if they are in hot sectors ... with all the attributes we have in hot sectors like sales and eps and
quality score and explosive growth".

🔴 Outside Gajjala's playbook. **A fact table, not a study.** Nothing here measures whether insider buying predicts
anything; nothing gates, pushes, ranks or alerts. Spec: `filings` rev 2 (scratchpad), work packages WP-A `feed`,
WP-B `board` (this section), WP-C `frontend`.

## What the tab is / is not

- **Is:** every @FilingTracker post since 2026-12-16 04:00 ET, one row per (post, symbol); the price at the post from
  our own 1-minute bars; where price went after it (Now, % since post, High / Low since) for 10 sessions; the 🔥 Hottest
  columns of each name (theme, sector heat with the group's Today / 5d / 21d, Sales, EPS, Quality, Sales trend,
  margin, next ER, market cap, float).
- **Is not:** a signal, a screen, a ranking, a backtest. No $ totals (one filing can appear in a single post and again
  in a later cluster post). No flag on the insider's price — its gap to our price at post is printed, not judged.

## Backend (WP-B) — `backend/filing_tracker/progress.py`, `attributes.py`, `board.py`, one route

Route: `GET /chart-maps/filings?end=YYYY-MM-DD` in `backend/chart_maps/api.py` (lazy `from rotation.api import _scrub`,
`board.served(end=…)` in a thread; a direct call hands the `Query` object, read as None).

### Engines, by name (one per concept — none retyped)

| Concept | Engine |
|---|---|
| Minute bars (base, High / Low, last) | `daytrading.data._fetch_massive_minute(for_massive(sym), from, to, cb=)` — split-adjusted, never `load_intraday` (writes `intraday_cache`); the pass's own `new_breaker()`; `last_fetch_failed()` read after every fetch |
| Session bounds | `daytrading.data.ET_PREMARKET_OPEN` / `ET_AFTERHOURS_CLOSE` (04:00 / 20:00 ET) |
| Market day | `market_hours.reminder.is_market_day` (house holiday list) |
| Look-back before the post | `orderflow.tape.MAX_TAPE_LOOKBACK_DAYS` (5 calendar days) |
| Tracking length | `chart_maps.gajjala_watch.constants.RUNNERS_KEEP_SESSIONS` (10 sessions, his "two weeks") |
| Pass budget | `PASS_BUDGET_SEC = 60` = `short_interest.borrow.BR_FETCH_BUDGET_SEC` (pinned by a test) |
| Now | `sepa.prices.extended_print` on the raw `sepa.prices.bulk_snapshot` row (the only stamped print); never `quote_view` (no epoch), never the snapshot `close` |
| Fundamentals | `rotation.hottest._decision_map` + `_earnings_map` + `_fundamentals_row`, keys `chart_maps.high_beta_tab.FUND_ROW_KEYS`; ⓘ `rotation.hottest._quality_info` |
| Sector / industry | `growth.tracker._sectors` |
| Heat | `rotation.heat.read` on `chart_maps.board.heat_index()` (never builds); words `rotation.heat.txt` |
| Theme | `sepa.universe.theme_for` (the curated 🔥 Hottest rosters) |
| Market cap / small cap | `growth.tracker._caps`; `growth.tracker.SMALL_CAP_WARN_USD` ($700M) |
| Float | one projected find on `sepa.volume_movers._shares_coll()`; stale at `_SHARES_TTL_SEC` (7 days) |
| Posts, poll line, holes | `filing_tracker.feed` (WP-A): `stored_rows`, `count_before`, `read_state`, `is_due`, `refresh`, `poll_block` |

### Price at post, High / Low, Now — the rules

- **Price at post** = the close of our last 1-minute bar that ENDS at or before the post (bars `[start, start+60)`,
  04:00–20:00 ET only). Its age is served (`px.post_age_sec`). The bar that straddles the post counts nowhere.
- **High / Low / last** = bars that START at or after the post and end by the window's end.
- **Every pass re-reads a live (post, symbol) pair from scratch** (one fetch per symbol per pass, range = the oldest
  needing post's ET day − 5 calendar days to `min(today, its window end)`). Nothing is folded, so a split (bars are
  re-based) or a late bar never leaves an old number behind. The one carried value is `base_first` — the first
  base ever read — so the insider's-price gap is always against the post-time basis.
- **A provider failure writes nothing** (`last_fetch_failed()`); only an answered empty read is "no bars". An open
  breaker stops the pass.
- **Read cadence:** while a session is open (04:00–20:00 ET on a market day) every pass re-reads every live pair; after
  it closes, one more read, then nothing until 04:00. A pass runs only when the tab kicks it (kick-on-read, at most
  once per `FT_REFRESH_MIN`), `feed.refresh()` first, then `progress.run()`, each in its own `try`.
- **Tracking ends** after 10 market sessions (the first session = the first one whose 20:00 ET close is after the post;
  a 20:10 ET post starts on the next market day). After that the row is a **frozen record**: never re-read, Now = the
  last tracked bar with its date, `now_kind "tracking_ended"`, the same numbers at 21:00 and at 11:00.
- **Now (live rows)** = the later-stamped of the snapshot's stamped print and our stored last bar (the print wins a
  tie). Overnight prints (20:00–04:00 ET, `session "closed"`) are dropped. Neither -> the previous close, shown as
  `last_close` and never used for a %.
- **% since post** is a number only when: Now is a print stamped AFTER the post; or Now is our stored bar and it is
  current (its day >= the last finished session, or the pair was read after that session ended); or the row is
  ended. A print after the post is folded into High / Low, so on every row with a %, `lo <= now <= hi`.
- `done_through_epoch` (state doc) only stops each pass from re-reading the archive below the oldest live pair.

### Blanks and their reasons (served, never 0, never a guess)

| Key | Reason | Words on the tab |
|---|---|---|
| `px.post_reason` | `not_read_yet` / `no_print_before_post` / `no_bars` / `no_symbol` | not read yet / no print before the post / no bars for this symbol / no symbol in the post |
| `px.pct_reason` | `no_trade_since_post` / `no_price_at_post` / `no_price` / `no_recent_price` | no trade since the post yet / no price at the post / no price for this symbol / not read since the last session — reading now |
| `fund` | None when the research cache has not read the name | six empty cells |
| `heat` / `theme_heat` | None without a sector read / outside every roster | no legs line / no theme chip |
| `market_cap`, `small_cap` | None when no cap on file (unknown is not small) | counted in `counts.names.cap_unknown` |

### Payload

`served()` = Mongo reads + **one** `bulk_snapshot` for the distinct symbols of the rows that are NOT ended (an older
page whose rows all ended makes zero price requests); no minute fetch, no per-row call, no write. One served row per
symbol, so a three-symbol post is three rows with their own price, theme, heat and fundamentals (`of_post`).
`counts.posts` counts distinct posts, `counts.names` distinct symbols — never add them. Paging: the latest page is the
last 10 market sessions (never before 2026-12-16); `◀ Older days` = `?end={window.older_end}`, shown only when older
posts exist; a bad `end` is the latest page. `hot` = the headline (industry / sector) tone only; `theme_hot` = the
curated roster's own tone, reported beside it (SYM on 12-16: sector neutral, robotics hot).

## Measured (WP-B, Wed 2026-12-16 21:44 ET, after the close)

Throwaway container `cheetah-api:latest`, `--cpus 1`, network `cheetah-market-app_default`, the worktree's `backend`
mounted read-only, the scans volume read-only; never the live api container. Every pymongo write
(`update_one`, `update_many`, `replace_one`, `insert_one`, `insert_many`, `delete_one`, `delete_many`, `bulk_write`,
`find_one_and_update`, `find_one_and_replace` on `pymongo.collection.Collection`) counted and skipped; Mongo reachable
for reads. Input: the 49 captured posts of 2026-12-16 (WP-A's fixture) through `feed.parse_post`. Script:
`backend/scripts/filing_tracker_measure.py` (re-run: its header docstring gives the `docker run` shape; the key file in it is a placeholder, not the literal command that was run).

| Quantity | Value |
|---|---|
| Posts / distinct names / served rows | 49 / 49 / **53** (47 single-symbol posts + 2 posts × 3 names) |
| `progress.run`, 49 names, real fetch, in-memory store | **5.0 s** wall; 49 fetches, 0 failed, 53 docs written |
| Per minute read (12-11..12-16 range) | median **0.095 s**, max **0.256 s** |
| Pairs with no bar after the post (at 21:44 ET) | 14 of 53; every pair had a base |
| `served(kick=False)` wall × 3 | **0.463 s** (cold) / 0.072 s / 0.064 s |
| of which `bulk_snapshot` | 0.060 / 0.059 / 0.052 s (one request, 49 names) |
| Rows with a % / blank | 39 / 14 (12 `no_trade_since_post`, 2 `no_price`); `lo <= now <= hi` on all 39 |
| `counts.names` | hot 9, theme_hot 1 (SYM), hot_any 10, small cap 10, cap unknown 17 |
| `coverage` (of 49 names) | fund 33, cap 32, float 33 (fresh 6), sector 35, heat 35, theme 3 |
| Pymongo writes skipped during pass + served | **0** |
| `sepa.research.compute_research`, no research row before | NXGL **1.37 s**, TMC **1.22 s**, LX **1.64 s** (≈1.4 s per name) |
| Writes skipped during research | `sepa_research_cache.update_one` 3 (one per name), `price_cache.update_one` 2 (LX); LX's parquet price-cache file write also failed on the read-only volume |

Bound: the spec's ≈450 live names (≈45 new a day × 10 sessions) at the 0.095 s median ≈ 43 s a pass, inside
`PASS_BUDGET_SEC` = 60 s (a pass past it is cut and resumes, never-read pairs first). HIS CALL #4 at ≈1.4 s per name:
filling ≈16 missing names a night ≈ 25 s of research reads.

Prior measurements this build rests on (spec §1.2–§1.3, 2026-12-16 ~20:55 / 21:17 ET): `bulk_snapshot` 0.232 s cold,
0.053–0.058 s warm (47–48 of 49 back); StockTwits' price stamp vs our last bar before the post — exact on 12 of 47,
median gap 0.432%, worst 3.5% (2.7% on OSTX with a bar 5 s old); overnight prints on 10 of 49 names at 21:17 ET
(dropped); a bar before the post the same day for 47 of 52 post-symbols; one-day reads median 0.060 s; 11–13-day reads
median 0.105 s, max 0.379 s.

## The hole rule (WP-A, summary)

`stocktwits_client._walk` has no start cursor and reports `ok` on a short walk. The watermark moves to the newest
message when the walk reaches the old watermark, when it hits `FT_MAX_PAGES` (the hole is recorded with `why "cap"`),
or when a short walk has failed `FT_GAP_STRIKES` times (`why "short"`); until then a short walk leaves it and records
a pending gap. Every kept hole on the page on screen is printed under the poll line. WP-A's own paragraph follows.

**Feed (WP-A), 2026-12-16.** The 📑 Filings feed (`filing_tracker/feed.py`) reads StockTwits @FilingTracker only
through `stocktwits_client.fetch_user_stream`, once per refresh, up to 25 pages. Each post is matched by the measured
single and cluster grammar after HTML unescaping. Any body the grammar cannot read in full, or whose side and verb
disagree, is kind other with its body kept. Symbols are the body's cashtags first, then `symbols[]`, each stored in
today's dash spelling. A tag that is not wholly the cashtag shape `[A-Z][A-Z.\-]{0,5}` (the grammar's own symbol
class, e.g. `A/B`) is never stored, so no later minute fetch can fail on it; a post whose every tag is rejected is
still kept, as kind other with no symbol. A bad StockTwits price is dropped, never raised on. Nothing before
2026-12-16 04:00 ET is stored. The watermark moves when the walk reaches it. It also moves on a 25-page cap hit, which
records a hole. A short walk holds it at most twice, then records a hole too. Holes are kept for good and printed under
the poll line. A state read that fails (Mongo raised) ends the refresh as failed before StockTwits is called and
before any state write — it is never taken for a first run; only a missing state doc starts the walk from the 04:00 ET
floor.

**Frontend (WP-C), 2026-12-16.** The 📑 Filings table uses the 🔥 Hottest table parts. Columns: Time ET · Symbol · What
· Who · Shares · $ · Insider's price (with its gap to price at post, always neutral) · Price at post (with the bar's
age) · Now (with its time and session) · % since post · High / Low since · Link (https only) · Theme / sector ·
Hottest's six fund cells · Mkt cap · Float. Kind chips OR together; the hot and small-cap chips AND on top. The filter
line counts posts. Older days / Latest page by `?end=`. A sort reorders rows inside each day, with missing values last
both ways. Empty price cells carry the reason in their hover text, never 0 or a dash.

## HIS CALL (spec §7 — shipped with the lean, each one constant or one line)

1. Home and name — Chart Maps, "📑 Filings", after 📰 News.
2. Small-caps cut-off — under $700M (`SMALL_CAP_WARN_USD`): 10 of 49; 17 unknown. Alt: $100M (`MICRO_CAP_WARN_USD`).
3. Tracking length and after — 10 sessions, then a frozen record. Alt A: Now / % live for ever (needs a split read per
   ended name every night); Alt B: never stop High / Low.
4. Fill the missing names nightly — 16 of 49 no Sales / EPS / Quality, 17 no cap, 43 no float read in 7 days.
   ≈1.4 s per name (measured above). Shipped: blanks.
5. Insider's price far from the market — the gap printed on every row, no flag (NXGL 5.50 vs 2.72).
6. Polling — every 15 min while the tab is open; catch-up up to 25 pages on the next open; a deeper hole is printed.
7. "Other" posts — shown, own chip, one row per name.
8. Columns — about 20, all visible, table scrolls sideways (proposal: fold Margin, Next ER, High / Low).
9. Sort scope — inside each day.
10. Themes — 3 of 49 names in a curated roster (WULF, HOOD, SYM); adding names is his roster edit.
11. A name's own Today / 5d / 21d — shipped: the GROUP's legs for the 35 names with a sector read.
12. Hot filter — sector hot OR theme hot (10 of 49: 9 + SYM).
13. Overnight prints — left out of Now, % and High / Low.
