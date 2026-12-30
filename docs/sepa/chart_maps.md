# Chart Maps — the charts-only study board

**Route:** `/chart-maps` · **API:** `GET /chart-maps` · **Code:**
`backend/chart_maps/`, `frontend/src/pages/ChartMaps.tsx`,
`frontend/src/components/PatternChart.tsx`, `frontend/src/lib/chartMaps.ts`

> Ajay 2026-08-15: *"I need just maps that you are pulling show… The goal for me
> is to look at patterns and learn them day by day… Also with then that page
> show me a previously winning stocks with similar patterns."*

A study surface, not a fourth scanner. The scans already exist; this page shows
their output as **charts with the qualifying geometry drawn on** so the shape is
what you remember, and every tile clicks through to that ticker's SEPA detail.

---

## The three tabs

| Tab | Source | What a tile draws |
|---|---|---|
| 📐 **Strong VCP** | the persisted SEPA scan (`scanner.load_latest()`) | base box (`base_low`→`base_high`), solid PIVOT line, dashed STOP |
| 🟢 **Back in Demand** | the demand-reentry board cache | demand band + up to 2 supply bands, BUY / STOP / TARGET |
| 🏆 **Past Winners** | `pattern_observations` (Mongo) | BREAKOUT / TARGET / STOP levels + a dated confirmation marker |

All three return the **same tile shape**, so the frontend has one rendering path:

```
symbol, name, href, bars[{t,o,h,l,c,v}], bands[{kind,lo,hi,label}],
lines[{price,label,tone}], markers[{date,label,kind}], stats[{k,v}],
why, theme, badges[{text,tone}]
```

### Selection rules

**Strong VCP** — `entry_setup.type == "VCP"` **AND** `vcp.tightness >= 70`.

Both halves are load-bearing. `entry_setup.type` is the scanner's read of what
the chart *is*; `tightness` (banded in `vcp.py` as tight ≥70 / developing 40-69
/ early <40) says the contractions have actually converged. Either alone admits
charts that do not teach the pattern. Tiles carry the tier badge verbatim —
**Qualifier** (watchlist tier: trend + liquidity, Minervini p.79) is never
rendered as **Buyable**.

**Back in Demand** — `is_reentry == true`, which is already the composite
(`band.is_reentry AND trend_ok AND quality_ok`). Rows arrive sorted by `-plan.rr`.
Note `trend_ok` is literally `not is_knife`; they are not two independent signals.

**Past Winners** — `{kind: "pattern", status: "confirmed", outcome: "target_first"}`.
The ledger's grader (`patterns/history.py::_grade_pattern`) races the measure-rule
target against the stop over 21 bars, and **counts a same-bar touch of both as the
stop**, so `target_first` is already the pessimistic reading.

---

## Honesty rules, and why each exists

1. **The losses ship with the wins.** Every winners payload carries
   `record.overall` (wins, stop-firsts, n) and a per-pattern breakdown. A
   winners-only wall is a highlight reel.

2. **Observations already past target when recorded are excluded.** If
   `obs_close >= target`, the move had happened before the ledger saw it, so the
   chart teaches nothing about the entry. Measured 2026-08-15: **8 of 117**
   raced observations. The count is reported as
   `excluded_already_past_target`, not silently dropped.

3. **Patterns are never ranked against each other by win rate.** Their stop
   brackets differ roughly 2x — a double bottom's stop sits far below entry, a
   cup's handle stop is tight — so a higher win rate does not mean a better
   pattern. `by_pattern` is ordered by **sample size**, and the payload carries
   the caveat string. This is the exact comparison the 2026-07-10 pattern audit
   found broken; `test_winners_record_never_ranks_patterns_against_each_other`
   locks it.

4. **Small samples stay labelled.** Under 20 resolved observations the frontend
   shows a `small n` chip (`isThinSample`).

As of 2026-08-15 the ledger holds **109 usable raced observations** — 57 target
hits, 52 stop-outs. Per pattern: double bottom 28W/13L, triple bottom 12W/4L,
cup-with-handle 17W/32L, inverse H&S 0W/3L. Read each against its own bracket.

---

## The theme universe

`sepa/universe.py::THEME_UNIVERSE` — five hand-kept rosters (42 names):
`quantum`, `nuclear`, `robotics`, `ai_semis`, `ai_infra`.

> Ajay 2026-08-15: *"make sure the new companies like Quantum based and Power
> based and robotics based and then Semis all are considered."*

**Why a hand list and not a bigger index.** S&P's index committee requires
positive GAAP earnings and US domicile. Measured 2026-08-15: `fetch_sp1500()`
resolves to **1,506** names and misses **12 of the 22** theme tickers Ajay
named:

| Theme | Absent from sp1500 |
|---|---|
| Quantum | IONQ, RGTI, QBTS, QUBT, ARQQ — *no quantum name is in any S&P tier* |
| Power / nuclear | OKLO, SMR, NNE (VST, CEG are in sp500; TLN only via the sp400 layer) |
| Robotics | SERV, RR, SYM (TER, ISRG are in sp500) |
| Semis | ARM, ALAB, CRDO — ARM is structurally excluded from every S&P *and* Russell list, being a UK-domiciled ADR |
| AI infra | CRWV, NBIS, APLD, MOD |

That is not a bug in the fetchers to fix; it is what an index *is*. So the names
arrive by hand, tagged with the theme that earned them the slot.

**These names bypass nothing.** They enter the same trend, falling-knife and
liquidity filters as every other symbol. The list decides who gets *looked at*,
never who passes. They are pre-profit, thin and high-beta by construction —
which is exactly why the knife guard and liquidity tier stay on.

New universe keys:

- `sepa.universe`: `fetch_themes()`, `theme_for(symbol)`, plus `themes` /
  `sp600` / `sp1500` registered in `_fetch_component` (see the bug note below)
- `demand_reentry.UNIVERSES`: `sp1500_plus` (= sp500 + sp400 + sp600 + themes,
  **1,525** names, deduped) and `themes`. `DEFAULT_UNIVERSE` stays `sp1500` so
  no existing caller widens silently.

**Coverage of the two boards.** The demand tab scans `sp1500_plus`, so all 42
theme names are in. The Strong VCP tab reads the nightly SEPA scan instead,
whose universe is `--mode broad`; measured 2026-08-15, 40 of the 42 already
arrived via curated ∪ russell1000, but **ARQQ and SYM reached no layer at all**.
`fetch_broad()` now unions the rosters explicitly, so both boards see the same
names without touching `SEPA_UNIVERSE_MODE`. The new names appear on the VCP
board after the next nightly fast-scan.

**Ordering.** `themes_first=true` (the default) leads with theme names, then the
tab's own metric — Ajay's standing rule that a board leads with the AI-ecosystem
winners. The page has a checkbox to turn it off.

---

## Two bugs found and fixed alongside this

**`load_universe("sp1500")` silently returned the curated ~158 names.**
`fetch_sp1500` and `fetch_sp600` existed but were absent from `_fetch_component`'s
`fetchers` map, so `SEPA_UNIVERSE_MODE="curated,sp1500"` logged one warning line
and quietly scanned a twentieth of the intended universe. Both keys are now
registered.

**The 16:55 demand-board cron warm warmed the wrong process.**
`demand_reentry`'s cache is a process-local dict, so
`python -c "…demand_reentry.scan()"` inside the **cron** container filled a cache
that nothing ever reads and that died with the process — the **api** container
still cold-started on the first page view. The entry now calls the endpoint over
HTTP (`http://api:8000`, internal to the compose network), so the API warms its
own memory. A second entry at 16:57 does the same for `sp1500_plus`.

---

## Performance

The board **never scans**. It reads the scan file, the demand-board cache and
the Mongo ledger. The demand tab returns `warming: true` immediately and the
page polls every 10s — a cold 1,500-name pass outlives Cloudflare's ~100s cut,
which was the 2026-08-14 524.

Tiles are **ranked on metadata first, and only then** do the top `limit + 6`
load price frames, concurrently (8 workers). Ranking after fetching meant
loading 265 frames to display 24; on a cold price cache that is minutes.
Measured warm: **0.23s** for 24 VCP tiles, **0.15s** for 24 winners.

---

## Tests

- `backend/tests/test_chart_maps.py` — 27 tests on synthetic frames with the
  price loader, scan file and Mongo collection stubbed. Negatives: missing price
  frame, non-trading confirmation date, frame without OHLC, `vcp: null`,
  `tightness: null` (<2 contractions), `entry_setup: null`, `plan: null`, the
  `warming` envelope, an unavailable ledger, and NaN/Inf coercion.
  Runs green ALONE as well as inside the suite (2026-10-14): the file
  pre-imports every module `board()` imports lazily on each call (the sort-key
  tab modules, `ath_history` through `ath_tab`, `deep_demand`) BEFORE its
  fixtures stub `sys.modules["sepa.prices"]` / `["supply_demand.demand_reentry"]`,
  so those modules bind the REAL loader and constants exactly as they do when
  an earlier file imported them first. Standalone it used to fail 16 tests
  (`prices.CACHE_TTL_SEC` off the fake, `MIN_TOUCHES` off the stub). A tab
  added to `board()`'s sort-key preamble is added to that import list too;
  `test_lazy_importers_are_pre_cached_against_the_real_loaders` guards it and
  `test_a_fresh_import_under_the_fakes_still_breaks` keeps the hazard visible.
- `backend/tests/test_demand_reentry.py` — theme-universe layering, dedupe of a
  name in both the index and a roster, a failing theme layer, and a regression
  that plain `sp1500` is unchanged.
- `frontend/src/lib/chartMaps.test.ts` — 44 tests on geometry and formatting.
- `frontend/src/components/PatternChart.test.tsx` — 11 render tests, including
  that a tile with no bars renders nothing and an off-window marker is skipped.
- `frontend/src/pages/ChartMaps.test.tsx` — 10 page tests whose fixtures are
  copied from the REAL endpoint response, so they double as a contract test: a
  renamed field in `board.py` fails here instead of silently rendering blank
  tiles. Locks that the winners tab always shows its stop-first losses and that
  the demand tab says "scanning" rather than "nothing matched" while warming.

## Tab order — most-used first (2026-09-06)

Ajay 2026-09-06: "Move most used tabs to the beginning of the list."

**What was measurable:** nothing per tab. Page views (`usage_events`) log the
pathname only, the API keeps no access log (uvicorn access logging is off and
`cheetah.log` carries app lines only), and `feature_events` records the first
time a highlight was seen, not how often a tab is opened.

**First cut** (`CM_TABS` in `frontend/src/lib/chartMaps.ts`), from where his
alerts and asks land:

| # | tab | why it sits here |
|---|---|---|
| 1 | Back in Demand | every S/D push (🧲 demand, 🪃 bounce, 🚀 supply break) lands here |
| 2 | Deep Demand | the other demand board (proximity ordering) |
| 3 | Quick Bounce | asked for the same day; the day-trade list |
| 4 | Session | reads the two demand boards intraday |
| 5 | Signals | his own tickers, 1-min tags |
| 6 | Catalysts | moved into Chart Maps 2026-09-05 (CLYB, EOSE came from it) |
| 7 | Overnight | Catalysts' movers twin |
| 8 | Gabbar Levels | hand-drawn levels with their own alerts |
| 9–10 | Strong VCP, S3 Topping | SEPA-scan slices; that scan is read on the SEPA page |
| 11 | ICT | study board — no edge vs placebo (2026-09-04) |
| 12–16 | Under Value, Support Levels, 0DTE, Earnings Flow, Past Winners | occasional |

A bare `/chart-maps` (and any unknown `?tab=`) now opens on the FIRST tab
(`DEFAULT_TAB = CM_TABS[0]`), so the landing board follows the order.

**Measured from now on:** the page calls `trackFeature(tabUsageKey(tab))` on
every tab open (landing or click) → `POST /usage/track` → Mongo `usage_stats`
`_id: feature:chart-maps:tab:<tab>` with `count` and weekday/hour `buckets`.
Re-cut the order from the numbers once ~2 weeks have accumulated:

    db.usage_stats.find({_id: /^feature:chart-maps:tab:/}, {count: 1}).sort({count: -1})

Adjacencies kept on purpose: Deep Demand → Quick Bounce → Session → Signals,
Catalysts beside Overnight, S3 Topping beside Strong VCP, Support Levels closes
the level boards before the option / ledger tabs. Pinned in
`frontend/src/lib/chartMaps.test.ts` ("tab order — most-used first") and
`frontend/scripts/contracts.mjs` ("Chart Maps runs most-used first…").

Later additions take a mid-pack slot until usage earns them one:

| added | tab | slot |
|---|---|---|
| 2026-09-28 | 🔑 Key Levels (`key_levels`) | right after 📁 My holdings — no usage yet (his call, spec §7.5) |
| 2026-09-29 | 🏔️ ATH (`ath`) | right after 🏎️ Dual Momentum — no usage yet (HIS CALL #10 in the ATH spec) |
| 2026-09-30 | 🛡️ Resiliency (`resiliency`) | right after 🏔️ ATH — no usage yet (HIS CALL #16 in the resiliency spec) |
| 2026-12-09 | 🪫 Oversold (`oversold`) | right after 🎢 High Beta, before 🚩 Gajjala's — no usage yet (HIS CALL #2 in the oversold spec; doc `docs/chart_maps/oversold_tab_2026_12_09.md`) |
| 2026-12-10 | 🇯🇵 BNF 25-day dip (`bnf_dip`) | right after 🪫 Oversold, before 🚩 Gajjala's (🚩 moves one slot right) — no usage yet (HIS CALL #15 in the bnftab spec; doc `docs/chart_maps/bnf_dip_tab_2026_12_10.md`) |
| 2026-12-16 | 📑 Filings (`filings`) | right after 📰 News, before 🚀 Explosive Growth (🔥 Hottest → 📰 News → 📑 Filings) — one inserted slot, no other tab moves; no usage yet (HIS CALL #1 in the filings spec; doc `docs/chart_maps/filings_tab_2026_12_16.md`) |
| 2026-12-20 | 📈 Golden Cross (`golden_cross`) | right after 🇯🇵 BNF 25-day dip, immediately before 🚩 Gajjala's — his "left of Gajjala" (🚩 moves one slot right) — no usage yet (HIS CALL 6 in the golden_cross spec; docs `docs/chart_maps/golden_cross_tab_2026_12_20.md` + `_board_` / `_frontend_`) |
| 2026-12-27 | 🔭 Analyst Targets (`analyst_targets`) | right after 📅 Long Term, before 🆕 IPOs ≤2y — one inserted slot, no other tab moves; no usage yet (HIS CALL #12 in the analyst-targets spec, provisional; doc `docs/chart_maps/analyst_targets_tab_2026_12_27.md`) |
| 2026-12-28 | 🔬 Research Watch List (`research_watch`) | right after 🔭 Analyst Targets, before 🆕 IPOs ≤2y — one inserted slot, no other tab moves; owner only; no usage yet (HIS CALL #13, provisional; doc `docs/chart_maps/research_watch_list_2026_12_28.md`) |
| 2026-12-30 | ✂️ Short-Term Cross (`short_term_cross`) | between 🏛️ POTUS and Catalysts, **hidden**: not on the strip, opened by `?tab=short_term_cross` only; the server answers "off" (HIS CALL #8 in the st_cross spec; doc `docs/chart_maps/short_term_cross_2026_12_30.md`) |

**2026-12-10 — 🇯🇵 BNF 25-day dip.** Ajay 2026-12-09: "can you back test this strategey" · 2026-12-10: "Creat a new
tab for BNF's strategy". The tab takes the slot right after 🪫 Oversold, its display-only cousin; 🚩 Gajjala's now
follows it. 🔴 Outside Gajjala's playbook — it joins none of the Gajjala tab groups, is not hidden, and is no tile
board (`isBoardTab` false, ⚡ exempt, no 🧨 / 🩳 / 🎯 house controls: `NO_HOUSE_CONTROL_TABS`). One table on its own
read-only endpoint (`GET /chart-maps/bnf-dip`, `frontend/src/components/BnfDipTab.tsx`); every rule, number and line is
served. A LEAD, not proven. Its slot is not earned yet: `tabUsageKey` counts it from the first open, and the next
re-cut moves it on that evidence. Pins: `chartMaps.test.ts`, `chartMaps.hidden_2026_12_07.test.ts` (🧪 index 19),
`momentumBurst.test.ts` (26 non-board tabs), `pages/ChartMaps.bnfDip.test.tsx`.

**2026-12-16 — 📑 Filings.** Ajay 2026-12-16: "Can you please track all the filings by this channels notification...
add them to a new tab and track their progress from today in that tab keep track of the price create a table". The tab
takes the slot right after 📰 News; 🚀 Explosive Growth now follows it and no other tab moves (the order array changes by
exactly one inserted entry). 🔴 Outside Gajjala's playbook — it joins none of the Gajjala tab groups, is not hidden, and
is no tile board (`isBoardTab` false, ⚡ exempt, no 🧨 / 🩳 / 🎯 house controls: `NO_HOUSE_CONTROL_TABS`). One table on its
own read-only endpoint (`GET /chart-maps/filings`, `backend/filing_tracker/board.py`,
`frontend/src/components/FilingsTab.tsx`): every StockTwits @FilingTracker post since 12-16, the price at the post, the
price now and since, beside the 🔥 Hottest columns. A list of what the channel posted and where price went since —
nothing on it is measured; no alert, no push. Its slot is not earned yet: `tabUsageKey` counts it from the first open.
Pins: `chartMaps.test.ts` (52 tabs), `momentumBurst.test.ts` (29 non-board tabs), `pages/ChartMaps.highAdr.test.tsx` + `pages/ChartMaps.oversold.test.tsx`
(`NO_HOUSE_CONTROL_TABS`), `scripts/contracts.mjs` ("📑 Filings tab (2026-12-16)"),
`components/FilingsTab.realpayload.test.tsx` (the real 12-16 payload through the component).

**2026-12-20 — 📈 Golden Cross.** Ajay 2026-12-20: "Also can you give me a new page for Golden cross. Where 50day MA
crosses over 200 MA? I need this in chart maps left of Gajjala.. Even if the cross happened with in a week show me
that..". The tab takes the slot right after 🇯🇵 BNF 25-day dip, immediately left of 🚩 Gajjala's, which moves one slot
right; no other tab moves (the order array changes by exactly one inserted entry). 🔴 Outside Gajjala's playbook — it
joins none of the Gajjala tab groups and is not hidden. Unlike 🪫 / 🇯🇵 / 📑 it IS a tile board (not in `isBoardTab`'s
exempt list): `GET /chart-maps?tab=golden_cross` through the existing dispatcher, `PatternChart` tiles with the 50-day
and 200-day overlays forced on and the `ma_cross` marker; the MACD-above-zero tick and the min-angle slider filter the
served tiles in the browser and both start OFF. Every rule, count and sentence is served by
`backend/chart_maps/golden_cross_tab.py`; no push (`membership.SKIP_TABS`). Its slot is not earned yet: `tabUsageKey`
counts it from the first open. Pins (re-pinned with the tab): `chartMaps.test.ts` (53 tabs), `ChartMaps.bnfDip.test.tsx`,
`ChartMaps.oversold.test.tsx`, `scripts/contracts.mjs` (tab adjacency `bnf_dip` → `golden_cross` → `gajjala`, and
"📈 Golden Cross tab (2026-12-20)"), `lib/newFeatures.golden_cross.test.ts` (the ✨ entry).

**2026-12-27 — 🔭 Analyst Targets.** Ajay 2026-12-27: "get me a list of stocks that have high analyst rating vs they are not
per analyst rating yet? create a tab for me in chart maps like Gajjala". The tab takes the slot right after 📅 Long Term; 🆕
IPOs ≤2y now follows it and no other tab moves (the order array changes by exactly one inserted entry). 🔴 Outside Gajjala's
playbook — it joins none of the Gajjala tab groups, is not hidden, and is no tile board (`isBoardTab` false, ⚡ exempt, no 🧨 /
🩳 / 🎯 house controls: `NO_HOUSE_CONTROL_TABS`). Its own read-only endpoint (`GET /chart-maps/analyst-targets`,
`frontend/src/components/AnalystTargetsTab.tsx`). Research only: nothing on it is measured; no gate, alert, push or order.
The 🔭 chip is on every board, the 16 of the second step included, but for the written exemptions (📰 News, 🎬 Replays, 🧱 Order
Flow, 👀 Gajjala's Watch); 👀 Watch List and 📈 Antonacci get it by a written
patch once their own PRs land (`docs/chart_maps/analyst_chip_watchlist_antonacci_patch_2026_12_27.md`; their charts are `chartOnly`, so
no outer-chip list changes). The tab shows one list and one page of up to 25 names at a time, each answer under 500,000 raw bytes. Its second
view, 📏 High ADR overlap (`view=overlap`), is a research-only filter: Sales Confidence exactly 100, ADR 6% or more on both figures,
price under $15, market cap under $2B, price at most 50% of the mean target. Each limit reads pass, fail or unknown, an unknown is never a
pass, and no name's split basis is proven. Dated company facts are for every user; the news claims of the stored reports are for their own
readers only. Its slot is not earned yet: `tabUsageKey` counts it from the first open. Pins: `chartMaps.test.ts` (54 tabs), `momentumBurst.test.ts` (30 non-board
tabs), `pages/ChartMaps.highAdr.test.tsx` + `pages/ChartMaps.oversold.test.tsx` (`NO_HOUSE_CONTROL_TABS`),
`pages/ChartMaps.analystTargets.test.tsx`, `components/AnalystTargetsTab.fixture.test.tsx`, `scripts/contracts.mjs` ("🔭 Analyst
Targets (2026-12-27)").

**2026-12-28 — 🔬 Research Watch List.** Dot, for Ajay, 2026-12-28: "a separate BNF-style shared Watch List that he and Dot can both
use". The tab takes the slot right after 🔭 Analyst Targets; 🆕 IPOs ≤2y now follows it and no other tab moves (the order array changes
by exactly one inserted entry). 🔴 Outside Gajjala's playbook — it joins none of the Gajjala tab groups, is not hidden, and is no tile
board (`isBoardTab` false, ⚡ exempt, no 🧨 / 🩳 / 🎯 house controls: `NO_HOUSE_CONTROL_TABS`). **Owner only**, the 👀 Watch gate in both
places: off the strip for a loaded non-owner, whose `?tab=research_watch` lands on the first tab. Its own endpoint
(`GET /chart-maps/research-watch`, `frontend/src/components/ResearchWatchTab.tsx`). His own pins, kept until he archives them; adding is
built and switched off (`research_watch/store.py` `WRITES_ON`). Its link parameters (`rw_add`, `rw_group`, `rw_reason`) are dropped crossing
into or out of the tab. Research only: no gate, alert, push or order. Its slot is not earned yet: `tabUsageKey` counts it from the first
open. Pins: `chartMaps.test.ts` (55 tabs), `momentumBurst.test.ts` (31 non-board tabs), `pages/ChartMaps.highAdr.test.tsx` +
`pages/ChartMaps.oversold.test.tsx` (`NO_HOUSE_CONTROL_TABS`), the four lists of what a non-owner sees (`pages/ChartMaps.replays`,
`retired_1m`, `watch`, `audited_hidden_2026_12_07`), `pages/ChartMaps.researchWatch.test.tsx`, `scripts/contracts.mjs` ("🔬 Research Watch
List (2026-12-28)" and the ticker guard beside it).

**2026-12-30 — ✂️ Short-Term Cross, hidden and off.** Ajay via Dot, 2026-12-30: "plan/build research-only Short-Term Cross view using
cached closed daily EMA9 crossing EMA30 (primary), EMA9/21 earlier comparator" · "do not deploy unvalidated research". The tab sits in
the order array between 🏛️ POTUS and Catalysts and in `HIDDEN_CM_TABS`, so the strip he sees does not change. Only the link opens it:
https://pounce.ajaykandakatla.dev/chart-maps?tab=short_term_cross (branch `research/short-term-cross-2026-12-30`, not deployed). With
`short_term_cross/tab.py` `ST_CROSS_ON` False the page says "This view is off."; once on, anyone but the owner still gets that answer.
🔴 Outside Gajjala's playbook: in none of the Gajjala tab groups, no tile board (`isBoardTab` false, ⚡ exempt, no 🧨 / 🩳 / 🎯 house
controls, no house chips). Not measured. No ✨ entry until he shows it. 📈 Golden Cross is unchanged. Showing it, who sees it, its name
and its slot are his call. Pins: `chartMaps.test.ts` (56 tabs), `chartMaps.hidden_2026_12_07.test.ts` (two hidden tabs),
`momentumBurst.test.ts` (32 non-board tabs), `pages/ChartMaps.highAdr.test.tsx` + `pages/ChartMaps.oversold.test.tsx`
(`NO_HOUSE_CONTROL_TABS`), `test/tickerTabsWorld.ts` (every ticker opens its SEPA page), `pages/ChartMaps.shortTermCross.test.tsx`,
`scripts/contracts.mjs` ("✂️ Short-Term Cross (2026-12-30): hidden and off").

**2026-12-30 — relative volume beside three tables.** 🇯🇵 BNF, 🪫 Oversold and 🚀 Explosive Growth carry four served columns, display only; no tab moved (`docs/chart_maps/rvol_observations_2026_12_30.md`).

### 🔑 Key Levels (2026-09-28)

Ajay 2026-09-28: "Also create me tab for keylevel main. Sort them by stocks that
are near lower keylevels". A tile board off the `/chart-maps` dispatcher
(`?tab=key_levels`): every name in the full scan universe whose print sits above,
or within the `PIERCE_PCT` break buffer of, a prior-week low (PWL), prior-month
low (PML) or 52-week low (52wL) not yet broken, ordered by the % from the print
down to the NEAREST such low, closest first (tie → longer period → symbol). The
ranking is server-side (`backend/chart_maps/key_levels_tab.py`, levels from the
one engine `supply_demand/key_levels.py`, frozen on CLOSED bars); the page reads
it, it never re-sorts or re-computes:

- `tile.key_level_near` — the ranked low (`label`, `price`, `distance_pct`,
  `state`, `print_basis` live / day close / last close, `set_last_session`,
  `last_bar` = the closed session's tested / reversal read, `through` = lower
  lows already broken) and its served `text`, which is also `tile.badges[0]`.
  `cardLadder` routes that 🔑 pill to the PRICE rung (`PRICE_PREFIX`); the 🔑
  break CHIP keeps its own slot.
- `board.key_levels_board` — the served `header` (ranked / broken / no low
  below / stale / no print / under the floor / no turnover) and the UNMEASURED
  `note`, printed verbatim by `components/KeyLevelsBoardNote.tsx` above the
  grid. While the memo warms, that header is the warming line (role=status) and
  the generic demand-scan counter is NOT shown on this tab.
- The 🔑 overlay family is forced visible and locked on this tab
  (`chartOverlays.tabFamily`, the 🌀 KC / AMD precedent); the cards draw two key
  lines each way here.

UNMEASURED — no study says a stock near a key low holds or reverses there; it is
a distance, not a buy signal, and it gates, pushes, sizes and enters nothing.
Backend contract, counts invariant and the his-call list:
`docs/chart_maps/key_levels_tab_2026_09_28.md`. Pinned in
`chartMaps.test.ts` ("the 🔑 Key Levels tab"), `KeyLevelsBoardNote.test.tsx`,
`KeyLevelsTab.payload.test.tsx` and the `contracts.mjs` block "🔑 Key Levels tab
(2026-09-28)…".

### 🏔️ ATH (2026-09-29)

Ajay 2026-09-29: "Can you give me a new tab - for all the stocks that are
reaching all time highs? call it ATH. Once some of them are going below their
ATH or 52 Week Highs..". A tile board off the `/chart-maps` dispatcher
(`?tab=ath`), built like 🔑 Key Levels (closed-bar half memoised per session,
ONE universe snapshot per request), with a served two-key toggle on `sort=`:
`default` = 🏔️ At ATH (through, at, or within the `zone_edge.NEW_HIGH_TOL` band
of the high; through-today first) and `slipping` = ↘️ Slipping (a high set in
the last `SLIP_LOOKBACK_SESSIONS` closed sessions, now more than the same band
under it; freshest first). Server-side in `backend/chart_maps/ath_tab.py`; the
long history is `backend/chart_maps/ath_history.py` (ONE Massive monthly call
per name into its own `ath_history` collection, filled by ONE paced background
thread — never on a request, never the shared price cache).

- HONEST HISTORY: a name is called all-time ONLY when the stored monthly
  history reaches its listing date — the 2-year daily frame alone never proves
  it. Everything else says "high since <first bar>"; the served headers count
  proven all-time and "high since" names apart in both groups, and while the
  history fills the header says how many names are still waiting for it.
- Bars from an earlier listing under the same ticker are cut where a curated
  cut (`symbols.FIRST_SESSION` / `RENAMES`) or a month-long gap in the ticker's
  own monthly series proves them; a history reaching back before the listing
  date is never called all-time.
- Payload: `board.ath_board` (served `header`, `note`, `counts`, `history`),
  `tile.ath` (the served `text` = `badges[0]`, routed to the PRICE rung by
  `cardLadder.PRICE_PREFIX`), printed verbatim by
  `components/AthBoardNote.tsx`.

UNMEASURED — a distance and a date, not a signal; it gates, pushes, sizes and
enters nothing. Contract, counts invariant, perf and the his-call list:
`docs/chart_maps/ath_tab_2026_09_29.md`. Pinned in `test_ath_tab.py`,
`test_ath_history.py`, `chartMaps.test.ts` ("the 🏔️ ATH tab"),
`AthBoardNote.test.tsx`, `AthTab.payload.test.tsx` and the `contracts.mjs`
block "🏔️ ATH tab (2026-09-29)…".

### 🛡️ Resiliency (2026-09-30)

Ajay 2026-09-30: "Can you build me a new tab- Resileincy. This is to help me
with #1 - Stocks that are not going to by more than 0.5% during a T1 event like
FOMC or any others like todays Inflation and GDP track T2s as well. #3 - Tape is
positive and bullish EOD or Pre market. but volume has to be accounted for. We
have all of this data already." A tile board off the `/chart-maps` dispatcher
(`?tab=resiliency`), built like 🏔️ ATH (closed-bar half memoised per session,
ONE universe snapshot per request) with the 🏎️ Dual Momentum box machinery.
Server-side in `backend/chart_maps/resiliency_tab.py`; the page reads it and
never re-sorts, re-filters or re-computes:

- Four served orders on `sort=` — `default` 🛡️ T1 hold rate, `res_t2`,
  `res_down` (T1 on SPY-down days), `res_today` (📅 today's move; on a
  non-data day the server serves `default` and a `sort_unavailable` reason).
  `components/ResiliencyBoardNote.tsx` draws the four buttons from the served
  `sorts`; pressed = the served `sort`.
- Four boxes on `?res=t1,t2,eod,pre` (+ `?res_mode=all`), `lib/resiliencyFilters.ts`
  — the `DualMomentumFilters` component reused with `knownKeys` /
  `testIdPrefix` props (DM output unchanged); checked = the served `on`.
- `board.resiliency_board` — served `header`, `today_line`, `events_line`,
  `rules.lines`, box notes, `study` texts and `note`, printed verbatim (the
  events line, rule lines, unticked box notes and study texts sit in a
  `<details>` fold, still in the DOM). While the memo warms the header is the
  warming line (role=status), no boxes render and the demand-scan counter is
  not polled.
- Cards: `cardLadder` routes the 🛡️ `T1 held` / `T2 held` chips and the four
  box badges to IDENT (checked before the 🛡️ → PRICE Gabbar rule), the 📅
  `T1 today` / `T2 today` pill to PRICE, and folds `T1 worst`, `Last T1`,
  `σ · β` into READS.

UNMEASURED until the persistence study lands; it gates, pushes, sizes and
enters nothing. Backend contract and the his-call list:
`docs/chart_maps/resiliency_tab_2026_09_30.md`. Pinned in `chartMaps.test.ts`
("the 🛡️ Resiliency tab"), `resiliencyFilters.test.ts`,
`ResiliencyBoardNote.test.tsx`, `ResiliencyTab.payload.test.tsx`,
`ChartMapsResiliency.test.tsx`, `cardLadder.test.ts` and the `contracts.mjs`
block "🛡️ Resiliency tab (2026-09-30)…".

## 🚀 Breaking tab — the zone-edge read as cards (2026-09-06)

Ajay 2026-09-06: "Can you change the deep demand to be like In Demand with
charts and cards?"

**What he was seeing:** the Deep Demand tab opened with `ZoneEdgeBoard
mode="breaking"` — the minute-by-minute breaking-resistance list, ~200 text
rows on a normal day — and its own seven chart cards sat below that list.
Back in Demand is cards only.

**Change:**

- Deep Demand is cards only now (the `ZoneEdgeBoard` mount left
  `ChartMaps.tsx`; the list still opens the Demand board on `/supply-demand`).
- The breaking read became its own board tab, `breaking` (label 🚀 Breaking),
  right after Quick Bounce: `backend/chart_maps/board.py::breaking_tiles`
  draws every row of the last zone-edge pass (`supply_demand.zone_edge.
  api_payload`, the minute cron behind the 🚀 pushes) as the same tile the
  demand boards use.

**Tile:** red band = the ceiling being tested (`last supply · testing` /
`· broke`), dashed BREAK line at its top, LAST line at the pass's print, a
52W line when the 52-week high sits above the band, a second band = the next
PROVEN lid (`room_floor.room_block` from the print, the ceiling itself excluded
as the entry band). Stats: Ceiling · To break · Tested (touches, strength) ·
52w high · Room · Since (first seen HH:MM ET). Badges: 🚀 broke / under,
new highs or N supply above, tested N× (good at the push's 2+ touches), cap.

**Order and gates:** the pass's own order — broke today first, then new highs,
then nearest to the ceiling. The Room ≥ 5% floor hides names with a lid under
5% overhead (open sky passes; the switch reads "Any room" like the demand
tabs). Liquidity tiers read the quick-bounce study's `avg_dollar_vol_50` (the
only per-name turnover cache covering this universe); a name outside the study
fails a real floor, as on every board.

**Stamp:** the payload carries `pass_as_of`, `pass_date`, `in_session`,
`reason`, `edge_counts`; the page prints `breakingPassText` under the blurb
("as of 15:59 ET · the pass runs every minute in session; these cards refresh
every 5" / "last pass 2026-09-04; no pass yet today (15:59 ET)" / "market
closed — last pass 15:59 ET"). No pass stored → the note says so and the
board is empty, never silently blank.

Tests: `backend/tests/test_chart_maps.py` (`test_breaking_tab_*`),
`frontend/src/lib/chartMaps.test.ts` ("the 🚀 Breaking tab"),
`frontend/src/pages/ChartMaps.test.tsx` (Deep Demand cards-only negative +
the Breaking tab render), contract "Deep Demand is cards only; the 🚀 breaking
read has its own card tab" in `frontend/scripts/contracts.mjs`. Tab order:
`breaking` joined right after Quick Bounce in the most-used-first list above
(the tabs after it shift by one).

## Window dropdown: 2 / 3 / 5 years (2026-09-06)

Ajay 2026-09-06: "make sure we have this in all the chart map calculations and
dropdown time frames." The board tabs' Window select (bars drawn per card) now
offers 6 months · 9 months · 1 year · **2 years (504) · 3 years (756) · 5 years
(1260)**; `board.BARS_MAX` is 1260 and any window past `DEEP_BARS_FROM` (480)
is served from the Support tab's deep 5y fetch (`support._frame_for`, one
in-process cache) — never a second price-cache period key. Bands on the cards
are still the scan's; only the picture gets longer. The Support Levels zoom
gained the same 2y / 3y reads with the demand-zone clustering run on that many
bars — see `docs/supply_demand/support_levels_tab.md`.

## The board Window dropdown does NOT carry 1 week / 2 weeks (2026-09-18)

Ajay 2026-09-18: *"Also a weekly chart for the past week and 2 week inthe
charting time frames in all places."* The **per-ticker** window lists got them
(Support Levels, the ticker page's Supply / Demand chart, 📁 My holdings). The
**board tabs'** Window select did not, deliberately: `ChartMaps.tsx` posts
`days` to `board.py`, where `bars_for` floors at `BARS_FLOOR` (20) and the
zone / supply / deep-demand tiles floor at `ZONE_BARS_MIN` (130) — *"the window
now only ever reaches further back than the dropdown, never less"*. A "1 week"
option there would draw 20 or 130 bars under a one-week label; honouring it
means moving two floors, which is a threshold change and a separate branch on
his word. The dropdown's shortest entry stays 6 months. Pinned unchanged in
`frontend/src/pages/ChartMaps.test.tsx` and `backend/tests/test_chart_maps.py`.

`bars_for` gained a named `min_bars` kwarg (default `BARS_FLOOR` = 20) so the
Support tab's chart-only zooms can ask for exactly the 5 or 10 sessions their
label promises. Every other caller is untouched.

**Deploy order is part of the change.** `ChartMaps.tsx` validates `?window=`
against the FRONTEND's own `FALLBACK_WINDOWS` (`parseWindow`'s default
`offered` argument), not against the served list — so an api-first deploy
would accept `1w` server-side while the page silently rewrote it to `1y`,
including the ✨ deep link. **`api` and `frontend` ship in ONE deploy:**

```bash
./deploy-cheetah-main.sh api frontend
```

The reverse half-ship (frontend first) offers `1w` in the dropdown while the
server coerces it to the default. `supportLevels.test.ts` pins the degrade so
nobody "fixes" it by loosening `parseWindow`.

## Support Levels opens on 1 year (2026-09-06)

Ajay: "make support default to 1 year on all the tabs? I think its safer and
more accurate." `support.DEFAULT_WINDOW = "1y"` (was 3m); the ticker page's
Supply / Demand chart follows (was 6m). See
`docs/supply_demand/support_levels_tab.md` §Default zoom.

## Deep Demand + Gabbar Levels — 2026-09-14 review fixes

Verified on the live boards earlier the same day; drawing, wording and
price-basis fixes only. No gate, threshold or level moved (the two rule
findings — a 1-touch first band qualifying, proven-lid strength — are Ajay's
call and were skipped). Tests: `backend/tests/test_deep_gabbar_review_fixes_2026_09_14.py`.

**Deep Demand**

- **D1 — the room stat names the 1-touch lid it skipped.** `drop_low_room` now
  hands `room_floor.room_block` the RAW row bands (`row_bands(r, proven=False)`);
  the room is still measured on the proven set (`plan_bands` inside
  `room_block`, unchanged target, unchanged floor) and `weak` is read off the
  raw set on EVERY row, CLEAR included. The stat reads `open sky · 1-touch lid
  144.46 skipped` instead of `open sky` under a lid the tile draws in red; with
  a proven target the 2026-09-08 `· weak X first` wording is unchanged.
  See `docs/supply_demand/room_weak_lids.md`.
- **D2 — the deep tile draws the lids overhead.** After the two deep bands the
  tile appends `_lids_above(supply_zones, live print)` as `supply` bands —
  exactly what the zones tiles draw — deduped against the broken first band.
  The TARGET line no longer lands on a band the tile does not show.
- **D3 — one price for the whole tile.** The why-line distance and the
  In / Entering chip now come from `_disp_dist(r, live, d, "second_band")`
  and `_dist_text(...)` — the live print the rank, room, gate and approach chip
  already used; the scan's price is the fallback when the tape is unreachable.
  `now in the 2nd band` / `1.96% above the 2nd band`.
- **D5 (wording half) — a reclaim is not an arrival from the top.**
  `deep_demand.read` carries `reclaiming` (the scan's `prev_close` under the
  second band's floor); the tile also takes the live `approach_read`
  "reclaiming" direction. Band label `2nd demand · reclaiming`, chip
  `🩹 Reclaiming 2nd band`, why-line `(reclaimed from below)`. The read still
  QUALIFIES such a name — requiring `prev_close >= s_lo` would change who is
  on the board and is his call.
- **D8 — the after-hours flag on 2y / 3y / 5y windows.** `bars_for`'s deep
  path asks `support._frame_for(..., with_closed=True)` and re-runs
  `prices.with_today_bar` on the CLOSED frame to recover the overlay info
  `_frame_for` does not hand back, so `_tag_live_bar` tags `s: "ah"` /
  `"pre"` on the last bar as the short windows do. One extra snapshot read
  per deep-window tile; the frame drawn is still `_frame_for`'s. (The cleaner
  fix — `_frame_for(with_info=True)` — lives in `support.py`, which this
  review did not own.)

**Gabbar Levels**

- **G1 — BKNG levels are split-adjusted, from data.** Verified in the api
  container: Massive `/v3/reference/splits` → 2026-04-06, 1→25; unadjusted /
  adjusted close on 2026-04-01 = 4184.56 / 167.3824 = 25.0 exactly; the
  table's aggressive 3700–3900 ÷ 25 = 148–156 brackets the adjusted 154.13
  close on the 2026-05-17 snapshot date. `gabbar_levels.SPLITS = {"BKNG":
  {ratio 25, date 2026-04-06}}`; `get_bands` divides lo/hi and the payload
  carries `split_adjusted` + `split_date`; the tile wears `✂️ Levels ÷25 for
  the 2026-04-06 split`. The table row itself is untouched (the author's
  numbers), and no other level was added, moved or deleted.
- **G2 / G4 — side against the NEAREST band.** The nearest-band loop tracks
  `best_lo` / `best_hi`; the why-line and the chip say `x% above` / `x% below`
  that band (`past` is gone, and it was judged against the HIGHEST band, so a
  name between two bands read as a broken level). `gabbar_watch` builds the
  push body the same way — `below` when the print is under the band's floor.
- **G3 — no devices, no pass.** `check_once` returns
  `{"ran": False, "reason": "no devices subscribed"}` when no device's prefs
  allow `pivot_alert` (quiet hours ignored — the sender applies them), before
  the live-price read, the send and the `push_history` row. `pivot_alert`
  stays out of the keep-set — his call. `push=False` still runs the pass.
  See `docs/supply_demand/demand_alerts.md`.
- **G5 — the tab blurb matches the board:** weak-sales names wear the 📉 chip
  and rank last; they are flagged, not hidden (the board has done that since
  2026-08-27).
- **G6 — the tab-order row says "hand-drawn levels", not "backtested".** The
  2026-08-31 Gabbar levels study (OOS 72% recovered / aggressive 81% /
  conservative-1 50%) has no script in the repo; those numbers live in the
  session memory only until the script is committed and are not quoted on
  this page.

---

**Not advice.** The winners tab shows a measured sample of what happened to past
setups. It is a study aid — position sizing and stops still decide the result.

## + Signals from any card (2026-09-07)

Every card on every board tab and every Catalysts ▸ promo row carries a `+ Signals` button
beside `Yahoo ↗` (the external link-out — TradingView until 2026-11-09, Yahoo Finance since). One click puts the name on the ⚡ Signals watchlist (the Signal Lab's list,
12 names, per user) without leaving the board; `✓` = on the list (click removes), `💼` = in the
portfolio (rides the board by default, leaves with the position). One store behind the cards,
the promo rows and the Signals board — see `docs/daytrading/signal_lab.md` §2026-09-07.

## Chart Maps is the landing page (2026-09-07)

Ajay: *"Make chart maps default loading page for me on the app load. Also for everyone."*
`/` resolves through `frontend/src/lib/landing.ts` (`pickLanding`): `chart-maps` leads both the
admin and the friends chain; the 2026-06-23 order (SEPA Global first) follows as the fallback for
an account that hid Chart Maps. To make "everyone" true, the access catalog (`backend/access/
store.py`) marks `chart-maps` default-on and re-adds it at `CATALOG_VERSION` 24, and
`effective_features` now grants default-on pages added after a non-owner's last save (owner-only
pages still need a grant; a page hidden after it was seen stays hidden).

## Pre-market and after-hours prints on every board (2026-09-08)

Ajay: *"enable pre market pricing and let me scan premarket hours … Also after hours"* and,
with ORCL, *"show real time premarket and Extended hours trading info as well in all the
chart maps."* Every tile's `now` line now sits on the last extended-hours trade (tagged
`now · pre` / `now · AH`), the charts carry the pre-market bar, the 🚀 Breaking / near-demand
pass runs 04:00–20:00 ET, and one note under the tab bar names the tape. The now label prints the
live price on every chart ("now 4.17", `lineLabels` → `nowLabelText`). Right-edge labels never
stack on each other any more: the gap follows the type size, a plan label travels as far as the
bounds allow, and a pointer (`.pc-leader`, `LabelItem.y0` → `y`) leads back to its level. Phone pushes ride the
same window since the same afternoon (body tagged pre-mkt / after-hrs). Full rule:
`docs/supply_demand/extended_hours.md`.

## EMA 9 / 21 / 50 (2026-12-28)

Three EMAs of each chart's own bars, display only. The 21 and 50 have their own boxes in the chart ledger, ticked at first on
every tile, stocks and ETFs alike; a box he unticked stays unticked. The 🧭 strip shows one card per row, with a facts panel beside each chart. What
shows where, the math, the guards and his calls: `docs/chart_maps/ema_9_21_50_overlay_2026_12_28.md`.
