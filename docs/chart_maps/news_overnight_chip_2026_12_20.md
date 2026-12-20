# 📰 Overnight-news chip on the scan — backend (2026-12-20)

Ajay 2026-12-20, verbatim: "During our scan for all stocks use this new results to have a bullish or bearish sentiment and also maintaing a track record... of if the reaction is actual winrate"

Ajay 2026-12-20 (relayed with the build): "Also check if there is anyone else that does this today.."

**GG tag 🟡: display only.** GG U8 says no news gate (`backend/chart_maps/gajjala/verified_rules.json:510`). Nothing here gates a scan, sorts or filters a board, pushes a phone, sizes a position or enters a lane. **UNMEASURED: a label, not a forecast.**

Spec: `news_track/build/spec.md` rev 2, §3.1–§3.2, WP `be-chip`. Track record (the 🧾 fold, `/track` payload): `news_overnight_track_2026_12_20.md`. Front end: `news_overnight_chip_frontend_2026_12_20.md`.

## What the chip is

The 🌙 Overnight news view's own read of one ticker, for the session that view serves by default. Nothing new is computed.

| State | When (`C.aggregate`, the view's score) | Face |
|---|---|---|
| 🟢 bullish | total of YES (+1) / NO (−1) / UNKNOWN (0) > 0 | `📰 🟢 bullish · n 1 · UNMEASURED` |
| 🔴 bearish | total < 0 | `📰 🔴 bearish · n 5 · UNMEASURED` |
| no read | total = 0 (classified labels only) | `📰 no read · n 3 · UNMEASURED` (dimmed on the front end) |

**No chip at all** when the ticker has no label for the session, or only refused labels (a refusal never enters `n`). Hiding the no-read chip is one constant: `SIDES_SHOWN` without `SIDE_NONE` (HIS CALL 5). The face always carries the served badge word, so it can be read on a phone, where there is no hover.

Tooltip (`title`), five lines (six from 2026-12-21: the `From:` line after line 2, below):
1. `Overnight news · session 2026-12-21 · Fri Dec 18 4:00 PM → Mon Dec 21 9:30 AM ET`. The session and its news window come from `C.window_label`, called once per map. If it raises, the line shows the session alone.
2. `1 headline: 1 good, 0 bad, 0 unknown → bullish (score +1.00)`
3. The verdict line when a verdict exists, otherwise `UNMEASURED on this app's data — a label, not a forecast.` (pinned to appear in `news_overnight.NOTE`).
4. The track record's one line (`news_overnight_track.cached_line`). Left out when that line is None or blank. The chip never writes its own track sentence.
5. `Display only — gates nothing. Tap for the headlines.`

A tap opens `/chart-maps?tab=news&view=overnight&session=<session>`.

### 2026-12-21: two feeds — the `From:` line

From 2026-12-21 a name can have headlines from two feeds: the news feed (Massive) and StockTwits-linked news (the
headline of a news article a StockTwits post links to). Spec `news_cron` rev 2 §3.6.

- **The face is not touched.** `text` is still `"%s %s%s · n %d · %s"` with the same arguments.
- **A new tooltip line after the count line:** `From: news feed 1 · StockTwits-linked 2`. Built from
  `C.NO_FEED_LABEL` in `C.NO_FEEDS` order, a feed shown only when it has headlines. A headline with no `feed` field
  is the news feed. Examples: `From: news feed 2` · `From: StockTwits-linked 1`.
- **The block gains** `feeds: {"massive": n, "stocktwits": n}`.
- **Any StockTwits-linked headline keeps the chip UNMEASURED.** The served badge goes only to a row whose headlines
  are ALL from the news feed. A linked-only row and a mixed row both get the unmeasured badge, even when the news
  feed has a verdict: the verdict is about the news feed, and a mixed row's score is partly from the unmeasured
  source (HIS CALL H48 in `news_overnight.md`). Today every chip reads UNMEASURED, so no face changes.
- **Track lines:** each row gets the track line of ITS feeds, news feed first, one per line
  (`cached_line(now, feed=…)`). The linked line appears only on a row with a linked headline.
- **One score per name.** A name with headlines from both feeds shows ONE score (the view's per-name average); the
  `From:` line says where they came from. The record keeps the feeds apart (H44).
- Still ONE labels `find` + `C.aggregate`. `aggregate` now skips opinion-page labels (`fool.com`, `zacks.com`), the
  two retired law-firm labels and linked labels on an outlet that is not labelled, so those never make a chip.
  Measured 2026-12-20 15:24 ET: scan candidates with a news-feed label on 12-21 go from 7 to **0** after the
  opinion drop (12-18: 8 → 1).

## Session and the one read

- Session = `C.current_session(now)`, the view's default: today's session until 16:00 ET, then the next one (HIS CALL 8).
- **The one read:** `labels.find({"session": s, "prompt_version": C.NO_PROMPT_VERSION})`, the same filter as `news_overnight.py:622`, then `C.aggregate`. Verification rows (`NO_CHECK_VERSION`) and other sessions never show up.
- Badge: the same rule as the view (`news_overnight._newest` on the verdicts by `written_at_iso` → `C.verdict_view`; no verdict → `UNMEASURED`). It is memoised for `C.NO_REFRESH_SEC`, so steady state costs zero verdict reads per board. A down store is not memoised. A new verdict can take up to `NO_REFRESH_SEC` to reach the chip; the view shows it at once.
- Symbols: labels use Massive's dot form (`BRK.B`) and the app uses the dash form. Both keys are served (`sepa.symbols.for_massive` / `for_yahoo`). A renamed ticker gets no chip: a miss, not an error.
- Never writes, never starts a scoring run or a settle, never imports the model client or a price engine.

## Who sees it

Whoever can read the view: `_news_overnight_reader` / `news_overnight_core.READERS`. That is the primary owner today (H15). The same one constant opens the view, the chips and the track record together (HIS CALL 6). Anyone else gets the stealth 404 on `/chips` and `/track` before any store call, and gets no chip on `/chart-maps`.

## Why the chip is added in the route, on a COPY

`board()` may hand back objects that are memoised and shared across requests (`board.py:4295-4296`). If the owner-only block were written into a board tile in place, it would reach every user and never be cleared. So `GET /chart-maps` reads `email` (its LAST parameter, `Depends(maybe_current_user)`) only through `_news_overnight_reader`, and only for that reader calls `news_overnight_chip.with_chips(out)[0]` after `board()` returns. `with_chips` builds:
- a NEW top-level dict and a NEW tiles list,
- a NEW dict `{**tile, "news_overnight": {…}}` for each matched tile,
- the SAME object for every other tile.

It never writes into what `board()` returned, and never sorts, filters, drops or reorders a tile. If no tile matches, the original object comes back. If anything raises, the original object comes back with nothing half-applied, and the board is served untouched. `board()` itself is not changed, so it gains no parameter (the membership signature pin holds). A direct call such as `api.chart_maps(tab=…)` passes the Depends OBJECT, which is not a reader, so it makes no store call.

## Why SEPA uses a GET

`/sepa/scan` is built once per scan write and served byte-identical to every user (`main.py:1603-1629`), so an owner-only block cannot go inside it. The cards read `GET /chart-maps/news/overnight/chips` once per page instead. That is the same `chip_map()`, through `_scrub`, owner-gated as its first statement, with no query parameter and no kick.

## Surfaces

- **IN:** tiles served by `GET /chart-maps` (every tab of that one route) and the SEPA candidate cards (symbol line).
- **OUT:** 🚩 Gajjala, 👀 Watch, 🥇 Luk (landing declutter, standing; HIS CALL 7), Chart Maps tables, the Support tile, EMA frames, POTUS, and the SEPA leaderboard / top picks / ticker page (HIS CALL 9). PatternChart draws the chip only when the tile carries the block, and only `/chart-maps` tiles ever carry it.

## Routes (all GET, after `/chart-maps/news/overnight`, before the IPO drill)

| Route | Body | Gate |
|---|---|---|
| `GET /chart-maps` | the board, and for the view's reader only: `tile["news_overnight"]` on matched tiles of a copy | none (the board is public); the chip needs the reader |
| `GET /chart-maps/news/overnight/chips` | `chip_map()` | reader, else 404 before any store call |
| `GET /chart-maps/news/overnight/track` | `news_overnight_track.served()` | reader, else 404 before any store call |

## Keys

Block (`tile["news_overnight"]`, `by_symbol[SYM]`): `side` · `n` · `score` (2 dp, None when not finite) · `yes` / `no` / `unknown` (they sum to `n`) · `session` · `badge` · `measured` · `text` (the face) · `title` (the tooltip lines) · `href` · `feeds` (new 2026-12-21).

`/chips` payload: `ok` · `reason` · `session` · `window` · `badge` · `measured` · `href` · `track_line` · `refresh_sec` (= `C.NO_REFRESH_SEC`; the front end types no interval) · `counts {bullish, bearish, no_read}` · `by_symbol`. When the store is down: `ok: false`, `reason` = `news_overnight.STATE_STORE_DOWN`, `by_symbol: {}`, zero counts. The board payload is not scrubbed, so the block is NaN-free by construction (pinned).

## Reach: who actually gets a chip [fixed: C4]

**A name with no overnight single-ticker headline gets no chip.** Most scan names have none.

| Set | Names | Any 12-21 label | Bullish / bearish |
|---|---|---|---|
| Planner, 2026-12-20 11:39 ET | | | |
| SEPA candidates (the cards) | 275 | 7 | **0** |
| Buyable | 66 | 2 | **0** |
| All scan rows | 1,838 | 41 | 5 |
| **Re-measured, 2026-12-20 12:06 ET** (container probe; scan generated 07:51 ET; session 2026-12-21; 74 label docs; 4 bullish / 6 bearish / 57 no read) | | | |
| SEPA candidates (the cards) | 275 | 7 | **0** |
| Buyable | 66 | 2 | **0** |
| All scan rows | 1,838 | 41 | 5 (AAPL, INOD, MCD, NVDA, TSM) |

5 of the 10 bullish / bearish names (FMFC, JACK, JUNS, OBMT, THH) are not in the scan universe at all. The 12-21 scoring run finished (0 unscored), so the scoring cap is not the cause. Today, **the SEPA page shows at most 7 no-read chips and zero bullish or bearish ones**. Whether that meets "for all stocks" is HIS CALL 4.

## Latency (measured, read-only, outside RTH)

The probe ran 2026-12-20 12:06 ET. The built module was piped on stdin into the running container (which runs main) and exec'd as `chart_maps.news_overnight_chip`. Nothing was written to `/app` or to Mongo. Probe: `…/scratchpad/news_track/build/chip_probe_body.py`, output in `chip_probe_out.json`.

| What | Value |
|---|---|
| `GET /chart-maps?tab=vcp&limit=24` on main (no chip), one curl | 200 · **0.867 s** · 11 tiles |
| `with_chips(board)` × 200 (one labels find + aggregate + badge memo hit + the copy) | median **1.12 ms** · p95 **1.44 ms** |
| Chips on that board | 0 (none of its 11 names has a 12-21 label) |
| The one `find` (74 docs), median of 20 | 0.57 ms |
| `C.aggregate` (74 docs), median of 20 | 0.16 ms |
| First `chip_map()` in a fresh process (lazy imports, first verdict read) | 123 ms, once per process |
| Planner's first pass (70 docs, 11:16 ET) | find 0.43–0.72 ms + aggregate 0.19–0.35 ms |

The chip adds about 1 ms to a board that takes about 0.9 s.

## Outside check: "is there anyone else that does this today" [fixed: C7]

"This" means a per-stock bullish / bearish news label on a screener AND a published record of how often the stock then moved that way. The table is the UNION of the session's sweep (`scratchpad/news_track/WHO_ELSE.md`, `w1`–`w4`, 2026-12-20) and the planner's first pass (7 searches, 5 pages). Re-fetched 2026-12-20: by the critic, ChartingLens, AltIndex and the Substack series (all confirmed); by the planner, AI Finance Labs and StockNews.AI (home page and study page).

| Who | What they show | A record of the label? |
|---|---|---|
| **StockNews.AI** (closest) | LLM bullish / neutral / bearish per news item + importance + confidence + the move since | **Yes, its own study, and it reads negative** (re-fetched, "Study updated Dec 10, 2026"): 244,686 signals; 20 sessions later the median return vs SPY was −0.65% for large-cap bullish (beat SPY 47%), −0.31% for large-cap bearish, −5.46% for micro-cap bullish (36%). Its words: "A signal's sentiment label describes the news, not where the stock goes next." No next-day or reaction-day result by label, no costs, no interval, no out-of-sample test; 731 delisted names excluded |
| Lopez-Lira & Tang (the paper, JFE 2026) | GPT score per overnight headline, buy the open, sell the close | Backtest 2021–24 only: 58% hit rate, 34 bp/day before costs, unprofitable at 20 bp round trip, Sharpe 6.54 → 1.22 |
| **AI Finance Labs** (Lopez-Lira's own firm) on Autopilot, CORRECTED row | Monthly LLM stock picks, copy-traded; NOT headline sentiment | Platform-reported only (re-fetched): Claude portfolio +19.04% vs the index +12.24% to Aug 4 2026, +31.1% since its March launch as of Sep 4; no fees, costs or rebalance rule stated. He takes a revenue share. No product, fund or record of the overnight-headline signal found |
| Bloomberg company sentiment | bullish / bearish per story, a 24h score per company about 10 min before the open | Closest twin of our roll-up. Own backtest 2015–16, no costs. Nothing live |
| Massive (our own feed) `insights[].sentiment` | LLM positive / negative / neutral per article and ticker | No results published |
| Independent Substack series (Claude + FinBERT labels, ~850 tickers, May–Jul 2026) | label vs next-day return, with intervals, "We make no strategy claim" | Closest independent measurement. Next-day spread: every 95% interval included zero; only the SAME-day spread cleared zero |
| LevelFields | 24–25 event TYPES, each with a 5-year "win rate" and average move | Per event type: vendor backtest, no base rate, no costs; "80% win rate" is marketing |
| ChartingLens | AI signals + a "track record" page | **Pulled its numbers on 2026-12-16: the old ones "counted winning signals only"** |
| AltIndex | sentiment score per ticker + a "Results" page | "0 AI Stock Picks tracked — Win rate —" |
| TipRanks news sentiment · Finviz news column | bullish vs bearish article ratio · news flags | None for the label |
| Benzinga NewsQuantified / WIIM | measured reaction per news item; a line on why it moved | The reaction as a fact; no label record |
| RavenPack / Bigdata.com · LSEG StarMine MarketPsych | institutional sentiment feeds | Vendor backtests: "We will not consider trading costs" · "No transaction costs are included" |
| Alpha Vantage, Finnhub, EODHD, MarketAux | cheap per-ticker sentiment scores | None; EODHD's own backtest "underperformed buy-and-hold" |
| Danelfin / Tickeron | AI scores / robots | Backtested or robot P&L; not a news-label record |
| Robinhood Cortex, Public Alpha, Yahoo Scout · Stocktwits sentiment | AI "why it moved" summaries · crowd lean | Hindsight · social, not news |
| **AIEQ** ETF (IBM Watson reads news, filings, social) | live fund since Oct 2017 | **Real money: +111% (8.5%/yr) vs SPY +228% (13.8%/yr)** |
| **BUZZ** ETF (social sentiment) | the 75 large caps with the most bullish chatter | **Real money: +3.2% vs SPY +63.6% since Mar 2021** |
| Live LLM arenas (Nof1, Rallies, LiveTradeBench) · ChatGPT Micro-Cap Experiment | whole-portfolio AI traders | Paper money over weeks, mostly losing · $100 real, "failed to outperform major benchmarks" |

**Read: only one vendor grades its own news labels in public, StockNews.AI, as a periodic 20-session study, and its answer is that the label does not predict.** Nobody found publishes what this build serves: the label's open→close win rate per session, beside that day's base rate, with pending names counted, the costs and an interval. The only real-money records (AIEQ, BUZZ) trail SPY by about 5 to 8 points a year. Two public failures are built in here as rules: a record that counts only winners (ChartingLens), and a win rate with no base rate or costs (LevelFields). Every honest measurement found reads NULL on the tradable leg. That is the same prior as this app's own (`news_overnight.md`: "Expect the first verdict to be `too_small`").

Sources: https://stocknews.ai/ · https://stocknews.ai/guides/post-signal-stock-price-impact-study · https://arxiv.org/html/2304.07619v6 · https://www.financemagnates.com/forex/retail-investors-put-27-million-into-claude-trading-portfolio-after-19-gain/ · https://www.bloomberg.com/professional/insights/data/trading-news-use-machine-readable-data-find-alpha · https://www.atlantafed.org:443/-/media/documents/news/conferences/2018/0506-financial-markets-conference/presentations/mann.pdf · https://www.massive.com/blog/sentiment-analysis-with-ticker-news-api-insights · https://tommijohnsen.substack.com/p/the-mechanism-survives-the-magnitude · https://www.levelfields.ai/news/what-kind-of-returns-can-i-expect-with-levelfields · https://chartinglens.com/track-record · https://altindex.com/results · https://www.aaii.com/journal/article/follow-news-sentiment-on-tipranks · https://finviz.com/blog/news-column-and-stock-flags-now-in-the-finviz-screener/ · https://docs.benzinga.com/api-reference/newsquantified-api/overview · https://s3.amazonaws.com/com.ravenpack.cms/pages/RavenPack-White-Paper-Using-RP-Annotation-ProductBAAA23B7.pdf · https://www.lseg.com/content/dam/data-analytics/en_us/documents/fact-sheets/starmine-marketpsych-media-sentiment-model.pdf · https://www.alphavantage.co/documentation/#news-sentiment · https://eodhd.com/financial-academy/backtesting-strategies-examples/using-sentiment-in-our-trading-strategy · https://robinhood.com/gb/en/support/articles/cortex-digests · https://totalrealreturns.com/n/AIEQ,SPY · https://totalrealreturns.com/s/BUZZ,SPY · https://rallies.ai/arena · https://arxiv.org/html/2511.03628v1 · https://hackernoon.com/can-chatgpt-outperform-the-market-final-report · the full sweep with every URL: `scratchpad/news_track/WHO_ELSE.md`, `w1_commercial.md`, `w2_vendors.md`, `w3_open_and_live.md`, `w4_free.md`, `news_llm/r2_others.md`.

## Tests

`backend/tests/test_news_overnight_chip_2026_12_20.py` (engine) and `backend/tests/test_news_overnight_chip_api_2026_12_20.py` (routes). Fakes only; the track module is always a fake in `sys.modules`. The real-data test rebuilds label docs from `tests/fixtures/news_overnight/live_show_2026_12_21.json` (a byte copy of the 12-21 `show` capture) and reads its symbol lists from the file. No symbol is typed.

Pinned cases include:
- the shared-memo case: `board()` returns the SAME object on every call. The owner's request gets chips; the object stays deep-equal with unchanged ids; the next user's body equals `JSONResponse(shared).body` byte for byte, with zero store calls.
- the one read and the mutation guard.
- the badge equals the view's for four verdict shapes, and the badge memo.
- the gate cases for `/chips` and `/track`.
- route order and the signature pins.

Three mutation checks were run and reverted:
- reading every session → caught by the one-read test and the route test;
- writing the key into the original tile → caught by the three copy tests;
- adding the chip without the reader check → caught by the two route tests.

Re-run: `cd backend && .venv/bin/python -m pytest tests/test_news_overnight_chip_2026_12_20.py tests/test_news_overnight_chip_api_2026_12_20.py -q -p no:cacheprovider` (purge the caches first).

## HIS CALL (chip items; each is BUILT as the safe default)

- **4. Reach / "for all stocks".** 0 of 275 SEPA candidates carry a bullish or bearish chip on 12-21 (7 carry any label). Built: a chip only where an overnight single-ticker headline exists. Options: (a) ship as is; (b) score scan names' headlines first when the cap binds; (c) a new scoring pass over each candidate's latest headline (~275 calls ≈ 2 hours of the Ollama slot, a different population, its own record).
- **5. No-read chip.** Built: shown, dimmed. Hide = `SIDES_SHOWN` without `no_read`.
- **6. Who sees it.** Built: the primary owner. All users = flip `READERS` (opens view, chips and record together).
- **7. 🚩 / 👀 / 🥇.** Built: OUT.
- **8. Session after the close.** Built: the view's default (the next session from 16:00 ET). Alternative: keep today's read until midnight.
- **9. Other lists** (tables, Support, EMA frames, POTUS, SEPA leaderboard / ticker page). None built; each is a one-line mount.
- **10. Chip look.** Built: neutral chip, the view's 🟢 / 🔴 dot and word.
- **11. A NULL verdict.** Built: the chip stays and prints `NULL`. Hiding it would be a rule.
- **12. A verdict word on a per-name chip.** Built: the face prints the view's badge, whatever it is. `EDGE` is a long-short portfolio verdict and could read as "this name has an edge" on one long-only name. Decide before the first look.
- **13. Session date on the face.** Built: none on the face; tooltip line 1 carries the session and window, and the tap opens that session.

## Not built here

No ✨ entry, no `contracts.mjs` pin, no edit to `news_overnight.md` (the main session's). No rule, gate, threshold, sort, filter or push. Nothing in `board()`.
