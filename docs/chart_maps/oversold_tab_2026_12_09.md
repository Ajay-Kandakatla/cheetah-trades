# 🪫 Oversold tab (`?tab=oversold`) — 2026-12-09

**Display only. Outside Gajjala's playbook. No measured edge.** One table of the names that read oversold on a
published RSI rule. It pushes, gates, enters, sizes and writes nothing.

## His words

Ajay 2026-12-09:

> can you create me an over sold tab based on RSI or some research bunch of people have been using that word even
> Pankaj I would like to know which ones are over sold look at Long term and Explosive and some good small caps you
> researched to be considered in for over sold tab

His three answers, verbatim:

1. build it? — "Just display only and also add SOXL in to that list"
2. definition? — "Not sure what is used for Over sold in general I heard over sold stocks bounce quickly so find the
   logic and add it"
3. universe? — "Whole scan universe"

## What it is

A table tab right after 🎢 High Beta (`CM_TABS`, `frontend/src/lib/chartMaps.ts`), served by
`GET /chart-maps/oversold` (`backend/chart_maps/api.py`) from `backend/chart_maps/oversold_tab.py`, drawn by
`frontend/src/components/OversoldTab.tsx`. A name is listed when EITHER rule below is true on its daily CLOSED bars.
Both numbers are columns; each rule is a tag. SOXL is pinned: always a row, oversold or not.

## The two rules (published values only)

| Tag | Rule | Constants (`oversold_tab.py`) |
|---|---|---|
| `wilder` | Wilder RSI-14 **< 30** | `WILDER_PERIOD` (= `supply_demand.mood.RSI_PERIOD`), `WILDER_OVERSOLD` |
| `connors` | Wilder-smoothed RSI-2 **< 10** AND close **>** 200-day simple average | `CONNORS_PERIOD`, `CONNORS_OVERSOLD`, `CONNORS_TREND_SMA` |

Strict `<` / `>` as published.

- **Wilder.** StockCharts ChartSchool, "Relative Strength Index (RSI)": "Wilder considered RSI overbought above 70 and
  oversold below 30." Look-back 14 = the default Wilder suggested in his book (J. Welles Wilder Jr., *New Concepts in
  Technical Trading Systems*, Trend Research, 1978).
  <https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/relative-strength-index-rsi>
- **Connors.** StockCharts ChartSchool, "RSI(2)" (Larry Connors; book: Connors & Alvarez, *Short Term Trading Strategies
  That Work*, TradingMarkets): "Traders should look for buying opportunities when 2-period RSI moves below 10", with the
  trend filter "above its 200-day SMA". The same page says the exit is a close above the 5-day SMA and that Connors uses
  no stops, and warns that this can mean outsized losses. The tab carries the exit and the warning as words only — no
  column, no verdict.
  <https://chartschool.stockcharts.com/table-of-contents/trading-strategies-and-models/trading-strategies/rsi-2>
- **Books not opened.** Neither Wilder's nor Connors' book was read; both rules come from the ChartSchool pages above
  (a secondary source). Our research queue froze the same Connors values (`eod-audits/research/QUEUE.md`, Q08).
- Why both: "oversold" as charting sites use it = Wilder's 30. His "they turn quickly" = Connors' short-term pullback,
  the published rule for that claim.

## Engine — one Wilder RSI

`backend/sepa/rsi.py` `rsi_wilder(prices, period)` — moved unchanged out of `backend/main.py`, which keeps a 2-line
delegate (the live quote cache and this tab read the same maths). First average = mean of the first `period` changes,
then `(previous × (period − 1) + current) / period`; under `period + 1` prices → `None`; zero average loss → `100.0`;
2 dp. Pinned in `backend/tests/test_rsi_wilder_2026_12_09.py` to the ChartSchool RSI worksheet (all 19 published
values at 2 dp) and to `main.py`'s def, AST-extracted.

This is NOT the RSI behind the mood score or the 🧨 chip's `rsi14` (`supply_demand/mood.py` `_rsi` = simple average,
Cutler). The same name can read a few points apart on the two. Unifying them is his call (#12).

## Universe, cohorts, who sees Long Term

The union of four cohorts, read on the 12-08 close:

| Cohort | Source | Names | Read | Listed |
|---|---|---|---|---|
| 📅 Long Term | `long_term_list/data/seed_2026_11_12.json` (saved names, each list's own label) | 109 | 109 | 7 |
| 🚀 Explosive Growth | Mongo `growth_board` `latest` via `growth.tracker.board()` | 39 | 37 | 5 |
| added | `PINNED` = SOXL | 1 | 1 | 1 |
| scan | latest scan `all_results` ∪ `permanent_failures` (thin names included) | 3,834 | 3,791 | 426 |

Union = **3,836** symbols. The tab counts its own union and never prints the scan's `universe_size`.

- "Explosive" is taken as the 🚀 Explosive Growth tab. The 🧨 explosive read is a per-name chip, not a list (his call #18).
- "Good small caps you researched" has no cohort of its own: they arrive through the Long Term lists and the whole
  scan, thin names included (his call #20).
- **Long Term is private.** List marks and names go only to the owner and the Long Term tab's shared viewers
  (`long_term_list.api._is_owner` / `_is_shared_viewer`). Everyone else gets a view built as if the seed were empty: same
  rows, same order, same counts, no `long_term` string. The probe checks this on the real data:
  `public_equals_empty_seed = true`.

## What is held out, and why

A name is tagged only when its bars can be read, in this order: it has closed bars; its last bar is the expected last
session (`KL.prev_market_day`); no adjacent-close pair in its last `FAL.YEAR_BARS` trips `FAL._suspect` (the price
layer's split / decimal-shift guard, `prices._is_scale_glitch`). A name that fails one is HELD OUT: no tag, no RSI
printed, counted, and named in the fold. This is 📉 Down 40%+'s own rule for the same two faults — no new threshold.

**Stale — 27 names** (bars end before 2026-12-08; 2 on his lists, both 🚀): NLST (last bar 12-07), TGL (12-04), AES,
AUBN, AUID, BIPC, BOW, CPBI, CRMT, DSGR, DV, EATZ, FIVG, FRSX, FTXD, GXG, HZO, IMUX, IRBO, ITGR, MAYS, PSNL, SPLG, TCBI,
TECH, UTZ, VAL.

**Price jump — 18 names** (a one-session close move of 5× or more in the last 252 sessions; all scan-only): ABOS, AKTS,
BENF, BIRD, CASK, CTVA, ENVXW, EYPT, INV, MOBX, NINE, QTI, ROLR, RZLT, SION, SITC, TENX, VIDA.

- CTVA: 77.65 → 12.57 on 2026-10-01 (0.16× in one session). Its raw bars read RSI-14 **16.90** — it would have been
  tagged on a number made by the jump, not by the selling.
- On the raw series, 7 of the 18 read RSI-14 under 30 (probe `price_jumps[].raw_rsi14`): CTVA 16.90, ENVXW 18.94,
  MOBX 22.84, EYPT 23.85, ABOS 24.73, SITC 25.47, TENX 29.50. The probe does not record a raw RSI-2, so how many would
  have tagged `connors` is not measured here.
- A real collapse trips the same guard: ABOS 2.29 → 0.21, EYPT 2.99 → 0.44. They are named with their pair; check the
  chart. Re-seeding the RSI from the bar after a jump has no published source — his call #16.
- Why `YEAR_BARS` is enough: Wilder's average keeps 13/14 of yesterday's value, so a jump 252 sessions back carries
  (13/14)^252 ≈ 1e-8 of its size; the 200-day average reads only the last 200 bars. Both sit inside `_suspect`'s window.

No-bars names on 12-08: 0. A missed evening scan would mark every name stale after 20:00 ET: the table would hold SOXL's
row and the count line would say how many were not read. Honest, not broken.

## Payload (`GET /chart-maps/oversold?etfs=0|1`)

`status` (`ready` / `warming` + `retry_sec` / `error`), `session`, `expected_as_of`, `scan_as_of`, `scan_session`,
`scan_ahead`, `stale_scan`, `rules[]` (key, chip, period, below, source, url), `cohorts[]`, `counts`, `headline`,
`lines` (playbook, definition, measured, unmeasured, pinned, order, data, and since 2026-12-09 `short_interest` — five
strings, present only when the build's short-interest read is ready), `measured`, `rows[]`, `unread[]`, `si_view`
(2026-12-09: the 🩳 view block — key, label, column, state, cut_pct, order, counts, settlements, next settlement / due
day, past_due, due_line, count_line, fault; `null` on a warming / error payload), `display_only: true`, and since 2026-12-30 `rvol` (added at the route when `status` is
`ready`: the relative-volume block, `docs/chart_maps/rvol_observations_2026_12_30.md`; no row field changed). A row: `symbol`, `name` (scan row only), `cohorts`, `lt_lists` (owner view only), `pinned`,
`is_etf`, `state`, `close`, `as_of`, `n_bars`, `rsi14`, `rsi2`, `sma200`, `above_200`, `pct_vs_200`, `chg_pct`, `tags`,
`liquid`, `avg_dollar_vol`, `stage`, `rs_rank`, `sector`, `in_scan`, `scan_note`, and since 2026-12-09 `si` (the 🩳
cell: state, pct, headline_basis, high, unconfirmed, contested, checked, mark, tier, float_check, settlement_date,
chip, note, title — or `null` when no record came back). A number we would not tag on is `null`, never 0. The default
order, `counts` and the first eleven columns did not move with the 🩳 addition (section below).

Order: his lists first (📅 Long Term → 🚀 Explosive Growth → SOXL), then the lowest RSI-14, `null` last, ties A→Z.
ETFs are hidden and counted unless `etfs=1` (SOXL and his-list ETFs always shown). Built once per (session, scan write)
in one background thread from cached closed bars (no fetch); a request is a lookup plus scrub and JSON encode, about 3 ms. Bars roll at 20:00 ET (📉
rule), so 16:00-20:00 still shows the prior close; `scan_ahead` stamps the case where Stage / RS come from a newer scan.

## Latency (the probe, 12-09 02:39 ET re-run after the probe fix, fresh process, `--cpus 2 --memory 3g`)

| | value |
|---|---|
| cold build | 9.12 s |
| — frames read | 4.08 s |
| — compute | 5.04 s |
| warm request (median) | 3.33 ms (memo lookup alone 0.03 ms) |
| peak RSS (whole process) | 434.6 MB |
| payload, owner / public | 208,109 / 207,474 bytes |
| rows, owner / public | 426 / 426 |

## Counts on the real run (closes through 2026-12-08)

| | owner, ETFs hidden (default) | owner, ETFs shown | public |
|---|---|---|---|
| symbols / read | 3,836 / 3,791 | 3,836 / 3,791 | 3,836 / 3,791 |
| listed | **426** | 450 | 426 |
| `wilder` / `connors` / both | 287 / 148 / 10 | 299 / 160 / 10 | 287 / 148 / 10 |
| per cohort: Long Term / Explosive / added / scan | 7 / 5 / 1 / 426 | 7 / 5 / 1 / 450 | — / 5 / 1 / 426 |
| thin (under the $20M/day floor) / liquid | **275** / 150 | 279 / 170 | 275 / 150 |
| last close under $5 / under $1 | 96 / 35 | 96 / 35 | 96 / 35 |
| ETFs hidden / shown | 24 / 1 | 0 / 25 | 24 / 1 |
| stale / price jump / no bars | 27 / 18 / 0 | 27 / 18 / 0 | 27 / 18 / 0 |
| under 200 sessions (RSI-2 rule cannot apply) | 87 | 87 | 87 |

- 1 listed row is too young for the liquidity read (TXCP: `liquid` = `null`), so thin + liquid = 425 of 426.
- 152 of the 426 have a scan row (Stage / RS); the other 274 are scan skips (mostly under the liquidity floor).
- Every tagged row's `as_of` = 2026-12-08 = `expected_as_of`; no held-out name is in `rows`.
- 📅 Long Term listed: HIMS, SBET, NIC (`wilder`); JXN, CRBG, HHH, XNCR (`connors`).
- 🚀 Explosive listed: EQBK, HSDT, DUOT, INBK (`wilder`); XNCR (`connors`).
- Lowest RSI-14: GPMT 11.46, GRSD 11.60, MNSB 12.48, TXCP 14.52, TELO 14.63.

**SOXL row:** close 32.82 on 2026-12-08, RSI-14 **37.22**, RSI-2 **14.89**, 200-day 122.27 (−73.16% vs it), not above
it → no tag; liquid; Stage 1, RS 2; 501 bars. A leveraged ETF: its swings are a multiple of its index's, so its RSI is
not comparable to a stock's (served in `lines.pinned`).

## Prior measurements (the prior on a new read is null)

| # | What | Result | Artefact |
|---|---|---|---|
| a | 2026-09-15 explosive study, `rsi14_pre`, lowest fifth (Q1), 24,922 reversal episodes at demand bands, simple-average RSI | +5% within 20 sessions **+2.70 pp** (CI +0.67 to +4.83); expectancy +0.085R (CI −0.035 to +0.223); stop-out −0.32 pp (CI −2.05 to +1.33); fails the date-block placebo and the one-per-date-and-name check → inert, study `no_signal` | `backend/supply_demand/explosive.py:64` `MEASURED` (= `backend/scripts/explosive_measured.json`); `docs/supply_demand/explosive_read.md:332` |
| b | 2026-10-29 strategy lab T01, C5 short-term reversal (bottom tenth of 5-session return, top-500 liquid, hold 5, no stop) | **NOT POSITIVE**: +0.277% a trade (CI −1.190 to +1.767); vs the same names on random dates in the same month −0.007 pp (CI −1.171 to +1.231), beat share 44.9% of 1,000 sets (95% needed); 7,446 trades, 2026-03-20 to 2026-10-21 | `docs/studies/strategy_lab_2026_10_29.md:35`, `:63-64`, `:249` |
| c | Connors RSI-2 | **UNMEASURED** — queued (Q08), too small on the 2-year price cache | `docs/studies/strategy_lab_2026_10_29.md:411`; `eod-audits/research/QUEUE.md` Q08 |
| d | Wilder RSI-14 < 30 across the universe | **UNMEASURED** as a rule (a is demand-band events only) | — |

The tab serves (a) from `EX.MEASURED` at call time and (b) from `PRIOR_C5`, pinned field for field to the strategy-lab
doc by `backend/tests/test_oversold_tab_2026_12_09.py`.

Gajjala's playbook (`docs/trading_gajjala_lane.md`) has no RSI or oversold rule. Minervini's stage rules mark Stage 4 =
"Decline — short candidate (or at minimum, avoid)" (*Trade Like a Stock Market Wizard*, ch. 5 pp. 65-77, as cited in
`backend/sepa/stage.py`); the Stage column is the scan's read.

## Re-run

Outside 09:30-16:00 ET, one throwaway container (never the live api / cron), recipe in the header of
`backend/scripts/oversold_tab_probe.py`. It writes `oversold_payload_owner.json`, `oversold_payload_public.json` and
`oversold_probe_summary.json`. This run's guards: attempted writes = `create_index` only (`price_cache`,
`portfolio_holdings` — recorded no-ops, every reader's first connect), refused connects = none,
`public_equals_empty_seed = true`. A count and a timing, not a study: no placebo applies.

## What was NOT done

- No study of either rule (c, d above). Nothing here says an oversold name turns.
- No push, alert kind, lane, gate, Enter verdict or `rules_info` section.
- No weekly RSI-14 column, no Connors < 5 variant, no row cap, no pre-warm cron installed.
- The RSI of the mood score and the 🧨 chip was not changed (still simple-average).
- Books not opened (above).

## HIS CALLS (numbers from this run)

1. Label / emoji: **🪫 Oversold** (📉 already marks Down 40%+).
2. Slot: right after 🎢 High Beta, before 🚩 Gajjala's.
3. Definition: Wilder RSI-14 < 30 **or** Connors RSI-2 < 10 above the 200-day (287 + 148 − 10 both = 426 listed incl.
   SOXL). Alternatives: Wilder only; Connors at < 5; add a weekly RSI-14 column.
4. As-of = last closed session, rolling 20:00 ET like 📉 — or roll right after the 16:30 scan.
5. Default order: your lists first, then lowest RSI-14 — or plain lowest-RSI-first.
6. ETFs hidden by default (24 hidden, one tap; SOXL always shown).
7. **Thin names:** 275 of the 426 listed are under the scan's $20M/day floor; 96 closed under $5, 35 under $1; 150 are
   liquid. Shipped default = all with a "thin" mark and a one-tap "Liquid only" chip — or "Liquid only" on by default.
8. Long Term marks only to you + the Long Term tab's shared viewers — or make the whole tab owner-only.
9. Long Term cohort = the 109 saved names; the weekly unsaved candidates are not included.
10. No ℹ️ Rules section; the 🧨 / 🩳 / 🎯 house controls are off on this tab.
11. More pinned names beside SOXL (TQQQ …)?
12. Keep two RSI maths (this tab Wilder; 🧨 chip + mood score simple-average) — or unify (changes a measured feature).
13. Run the RSI-2 study (Q08; needs the long price history pull).
14. Pre-warm cron line (below) — not installed.
15. A row cap: 426 rows on 12-08 (450 with ETFs). None shipped.
16. **Price-jump names:** 18 held out and named, not tagged (7 read RSI-14 under 30 on the raw bars; CTVA 16.90). A real
    collapse trips the same guard. Alternative = re-seed the RSI from the bar after the jump (no published source).
17. **Stale names:** 27 held out and named — two on 🚀 Explosive Growth (NLST, TGL). Alternative = list them with their
    own date.
18. **Which "Explosive":** taken as 🚀 Explosive Growth (39 names). Say so if you meant something else.
19. **Warrants / units:** listed like any symbol when they tag (ENVXW is held out today for a price jump). Dropping them
    needs your rule.
20. **"Good small caps you researched":** no cohort of its own (Long Term lists + the whole scan). A separate small-cap
    list = tell me which one.

Optional pre-warm cron line (his call #14, NOT installed):

    2 20 * * 1-5 curl -sS -m 30 -o /dev/null -w 'oversold warm: HTTP %{http_code}\n' -H 'X-User-Email: cron@internal' 'http://api:8000/chart-maps/oversold'

## 🩳 Short interest column + Oversold + SI ≥ the cut (2026-12-09)

**Display only. Outside Gajjala's playbook (no RSI rule, no short-interest rule). UNMEASURED.** A last column with the
house 🩳 chip on every row, and one tap that keeps only the oversold names at or above the app's high-short-interest
line, most oversold first. It gates, pushes, sizes and enters nothing, and the default view is unchanged.

### His words

Ajay 2026-12-09:

> Now sort by most over sold with high short interest.

I answered with a one-off list (46 of 325 Oversold names with SI ≥ 20% of float, most oversold first) and asked
"want this on the 🪫 Oversold tab, as an SI column plus an 'oversold + high SI' sort?". Ajay:

> yes

### The column

`Short interest`, appended last (`OSI.COL_LABEL`, the 📋 All strategies head label). The cell prints the SERVED chip
text word for word (`read.chip_text`, the one formatter: tier word, % and basis, days to cover, FINRA settlement date,
`· stale`, the share-basis flags) with the house hover as its `title` — the 📋 All strategies precedent
(`all_table.attach_si`). The browser types no cut, compares no %, reads no float flag. The chip component and its hook
are not mounted: their route (`GET /short-interest/map`) queues a share-count fetch and a Mongo write.

The served cell (`row.si`, built by `backend/chart_maps/oversold_si.py` `cell()`) has four states; a name with no
record has `si = null` and an EMPTY cell — never 0, never a dash.

| `state` | when | `pct` | note |
|---|---|---|---|
| `ok` | headed by % of FLOAT, a finite number | % of float | the words the chip lacks on a kept row (below) |
| `stale` | the block is stale (past its settlement's due day) | `null` | none — the chip already says `stale` |
| `no_float` | headed by % of shares outstanding: no float on file, refused by the share-basis verdict (split / dilution) or suspect | `null` | `no usable float` |
| `no_pct` | no % at all (only a share count), or a float-headed % that is not a finite number | `null` | `no % on file` |

A kept row also carries `mark` ⚠ when its float is not confirmed (`float_check` ≠ `SR.FLOAT_CONFIRMED`) or a second
dated source disagrees (`contested` = the house predicate `SR.SCK.flagged`), and a note for whatever the chip does
not already say: `float check not possible`, `share count not checked` (the block has no `basis`: the house
share-count check never ran for that name). So a kept row's text always names a non-clean state. A row under the cut
carries no float note — the float does not decide its place. No served line says "confirmed" (house rule C10).

### The cut, by name, and why the label carries the number

The cut is `short_interest.client.SI_HIGH_PCT` (env `SI_HIGH_PCT_FLOAT`; 20 today) — the chip's EXTREME line,
`>=` on the served 2-dp % of FLOAT (the `read.extreme_block` compare). It is read ONCE per build (`OSI.attach`),
stored in the build, and every served word prints that stored value: a change of the constant moves nothing until the
next build. % of shares outstanding is never compared (one rule for "no usable float", the house tier words count %
of float only).

The chip's own word `High` (`SR.TIER_WORDS[SR.TIER_HIGH]`) starts lower, at `SI_ELEV_PCT`. On the 11:47 ET capture 59
listed rows read "SI High" and are NOT in the view. Calling the tap "high SI" would name two cuts with one word, so the
served label carries the number: **`🩳 Oversold + SI ≥ 20% float`** (`OSI.view_label`, built from the cut and the basis). The fold says
the chip's word High starts lower.

### The view and its order

`si_view.order` = the names tagged oversold on this tab (`state == "ok"` and a tag) whose cell is `ok` and at or above
the cut, ordered lowest RSI-14 first (`WILDER_PERIOD`), a tie to the higher short %, then A→Z; no RSI-14 last. His
lists are NOT lifted first in this view (the default order still lifts them). The browser draws exactly the served
`order`; a header sort still applies on top. The toggle is not remembered between visits.

Everything else listed is left out and counted, one bucket each (they sum to `listed`):

| bucket | meaning |
|---|---|
| `kept` | in the view |
| `under` | % of float under the cut |
| `not_oversold` | listed but not tagged oversold — the pinned SOXL, or a name whose bars were not read — whatever its short interest |
| `no_record` | no block on file |
| `stale` | stale read |
| `no_float` | no usable float (above) |
| `no_pct` | no % on file |

Three flags on the kept rows (they may overlap; each ≤ `kept`): `kept_unconfirmed`, `kept_contested`,
`kept_unchecked`.

### Counts — the probe run next to the 11:47 ET capture

| | 11:47 ET capture (replay) | probe 16:08 ET, owner, ETFs hidden (default) | owner, ETFs shown | public |
|---|---|---|---|---|
| `si_view.state` | — | ready | ready | ready |
| listed | 325 | 325 | 328 | 325 |
| **kept** | **46** | **46** | 46 | 46 |
| — float unconfirmed ⚠ | 5 | 5 | 5 | 5 |
| — float sources disagree ⚠ | 5 | **7** | 7 | 7 |
| — share count not checked | 23 | **19** | 19 | 19 |
| under the cut | 270 | 270 | 270 | 270 |
| not tagged oversold | 1 (SOXL) | 1 (SOXL, RSI-14 37.14) | 1 | 1 |
| no record / stale | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| no usable float | 7 | 7 | 7 | 7 |
| no % on file | 1 (HSDT) | 1 (HSDT) | 4 (+3 ETFs) | 1 |
| first rows | BKV ABR CSIQ BKKT CVI | BKV ABR CSIQ BKKT CVI AI MNRO ALLO CADL URG | same | same |

Every view's buckets sum to `listed`. The probe's build read the SI map once, `si_meta.state = ready`, `today` =
2026-12-09, `cut_pct` = 20.0. Public = the empty-seed build (`public_equals_empty_seed = true`).

The served count line (the only 🩳 text outside the ⓘ fold, counts and dates only) on the probe run:

    46 of 325 listed names at or above 20% of float short · ⚠ 5 float unconfirmed · ⚠ 7 float sources disagree · 19 share count not checked · left out: 270 under 20% · 1 not tagged oversold · 7 no usable float · 1 no % on file · FINRA settlement 2026-11-13

(252 characters.) What moved between 11:47 and 16:08 ET: HTZ, CCOI, IRON and MNPR got the house share-count check
at 12:25-12:26 ET (some surface showed their 🩳 chip; this tab did not start it), so "not checked" fell 23 → 19, and
two of those four came back with a second dated float under the line — CCOI (Massive 17.2%) and IRON (Massive
17.5%) — so "sources disagree" rose 5 → 7. The check moves the flags; the kept set and the order did not move.
- Kept, float unconfirmed (5): BKV, CVI, CRSR, ULCC, IMVT.
- Kept, float sources disagree (7): NKTR, SBET, CCOI, VSTM, IRON, XNCR, IMVT (IMVT is in both).
- Kept, share count not checked (19): BKKT, CVI, AI, MNRO, ALLO, CADL, KRUS, UPXI, CRML, SHOE, XRX, IBRX, SGMT, RLAY,
  CRSR, ANRO, EWTX, SRRK, KOD.
- 59 listed rows print the chip word `High` and are not in the view (both runs).
- CCOI is the closest kept name: 20.02% of float (the chip rounds it to 20.0%), just above the line, so `>` would keep it too.

### The float behind the %

A % of float is only as good as the float on file (11:47 ET capture, the 46 kept):

- **23 of 46 never had the house share-count check** (19 by the 16:08 ET probe, above) (newer share counts, splits, dilution filings). It runs when a
  card or board shows the name's 🩳 chip, or on a 🚩 entry; this tab reads what is on file and never starts it. 116 of
  the 325 listed had it.
- Float age among the 46: median **82 days**, 14 older than 90 days, oldest **169** (SRRK).
- Float unconfirmed (5): BKV, CVI, CRSR, ULCC, IMVT. Float sources disagree (5): NKTR, SBET, VSTM, XNCR, IMVT — on
  every one the second dated float (Massive's) reads UNDER the line: NKTR 18.8% · SBET 19.4% · VSTM 16.9% · XNCR
  16.1% · IMVT 19.7%. Both kept and marked ⚠.
- No usable float (7): CENT, UCB, IHRT, CENTA, SONY, CLBK (suspect) and SNEX (refused, split 7/20). CLBK reads 19.42%
  of shares outstanding — under the line on that basis too.
- On every float-headed fresh block `high == (float_check is not None)` (316 blocks): the view's line and the house
  tier agree.

Replay (pure Python, read-only, the rule above over the 11:47 ET capture `os.json` + the ~12:02 ET SI map
`os_si.json`, both in the session scratchpad):

    cd <worktree>/backend && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python <scratch>/planner_replay_rev2.py

### A failed read never reads as "no record"

One chunked read per build: `high_si.si_blocks` (`read.si_map` in chunks of `SR.MAP_MAX_SYMBOLS`) over the LISTED
rows only, inside the memoised background build — never a fetch, never a write. The reader swallows a Mongo find
error and answers `{}` for that chunk (`client.short_interest_map`), so a failure looks like "no record". The build
proves it from outside (`OSI.read`):

- **Zero blocks back for a non-empty ask = unread.** Every cell blank, `si_view.state = "unread"`, the chip group off,
  and the served fault line outside the fold: "No short-interest record came back for any listed name on this build —
  read as a failed read, not as “no record” …".
- **An empty chunk is proved by a canary re-ask:** a name this build just read is asked again together with that
  chunk's names. The canary missing (or a raise) = the read failed → unread. The canary back = those names really have
  no record (a short last window of names with no doc stays ready). A blip that heals on the re-ask is merged.
- **Retry:** an unread entry expires at `FAIL_RETRY_SEC` (5 min), not `MEMO_TTL_SEC` (1 h); it is still served while
  ONE rebuild runs. The previous build's cells are not carried over.
- Shown on the REAL reader over a fake db: healthy → 325 of 325; every find raises after a handle exists → 0 of 325
  (unread); the second chunk's find raises → 200 of 325 → the canary re-ask decides; no handle → unread. Pinned in
  `backend/tests/test_oversold_si_2026_12_09.py` (B6, B7) and `test_oversold_tab_2026_12_09.py` (T4, T6).
- Not provable from outside: a failed share-basis read makes a chunk read "share count not checked" and uses the float
  as stored; it shows in `kept_unchecked`.

### Latency and payload

Probe 2026-12-09 16:08 ET, throwaway container `ossi-probe`, `--cpus 2 --memory 3g`, worktree backend mounted
read-only, fresh process (universe 2,734 symbols on this scan; the 02:39 ET run above read 3,836):

| | this run | beside it |
|---|---|---|
| SI read inside the cold build (`si_read_s`, 325 names = 2 chunks, incl. the SI client's first connect) | **0.197 s** | planner, own read-only handle in the live api container: 117 ms first, 71-76 ms repeat |
| cold build | 7.27 s | 02:39 ET run: 9.12 s |
| — frames read / compute | 3.06 s / 4.01 s | 4.08 s / 5.04 s |
| warm request, median of 20 (served + scrub + JSON encode) | **5.48 ms** | the SAME payload without `si` / `si_view` / `lines.short_interest`: 3.00 ms |
| memo lookup alone | 0.07 ms | — |
| payload, owner (ETFs hidden) | **552,270 B** (gzip ≈ 58 KB) | without the 🩳 keys: 158,381 B (gzip ≈ 19 KB) |
| payload, public | 551,635 B | — |
| peak RSS (whole process) | 426.3 MB | 434.6 MB |

The payload is ×3.5 raw and ×3 gzip, above the planner's 468-482 KB estimate: the served hover (`title`) has a median
of 865 characters on this run, longest 1,735. Dropping `title` is one line (his call 12). The SI read runs in the
background build once per (session, scan write), never per request. Gzip sizes: Python `gzip` default level on the
written owner file and on the same payload re-encoded without the 🩳 keys.

Guards on this run: exit code 0; refused connects none (no provider call on the path); attempted writes =
`create_index` only (`price_cache`, `portfolio_holdings`, and the SI client's first connect: `short_volume_cache`,
`short_volume_latest` — recorded no-ops); non-index writes none. A count and a timing, not a study.

Re-run (outside 09:30-16:00 ET, never two at once, never the live api / cron containers):

    docker run --rm --name ossi-probe --cpus 2 --memory 3g --network cheetah-market-app_default \
      -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York \
      -e SEPA_UNIVERSE_MODE=full -e PYTHONPATH=/app -e PYTHONDONTWRITEBYTECODE=1 \
      -v <tree>/backend:/app:ro -v cheetah-market-app_cheetah-scans:/root/.cheetah:ro \
      -v <outdir>:/out -w /out cheetah-api:latest python -u /app/scripts/oversold_tab_probe.py

`summary.si` holds the meta state, today, the cut and per view the state, counts, settlements, next due day, past_due
and the first 10 of the order.

### As-of

- Bars: closes through 2026-12-08 (`expected_as_of`); the run was 2026-12-09 16:08 ET, before the 20:00 ET roll.
- Short interest: ONE settlement on file for every listed name, **2026-11-13** — 26 days old on 12-09. The next
  (2026-11-30) is due in this app by **2026-12-11** (`next_due_on`); `past_due` false. If the 07:40 / 18:40 warm misses
  it, every row reads `stale` from the first build after that day: the view shows `0 of N … · N stale` and the fold
  prints the house STALE sentence. Honest, and visible in the count line.
- The memo holds the read as of its build: at most `MEMO_TTL_SEC` (1 h) plus one scan generation behind a fresh warm.
- The float behind a % is the one the house verdict chose (stored with the SI record, or Yahoo's newer one); the
  hover prints its source and as-of date.

### What was NOT done

- No study: oversold × high short interest is UNMEASURED. The nearest priors are null or negative (RSI-14 low fifth
  failed the date placebo; short-term reversal NOT POSITIVE; SI × cradle too small, all 18 high-SI cells negative;
  low-float × SI: high SI inverted).
- No push, alert, lane, gate, Enter verdict, sizing or `rules_info` line. No S&D rule changed.
- No share-count check queued from this tab (it still writes nothing).
- No persisted toggle; no `?view=` parameter; the route handler is unchanged.
- No "squeeze" sentence: "squeezes are rare" is in no file under `docs/` or `backend/` (his call 10).
- The ℹ️ 🩳 "sorts nothing" line was not reworded (his call 11).
- `counts` / `COUNT_KEYS`, the default order, `cohorts`, `unread` and `headline` are untouched.

### HIS CALLS (🩳, built default first)

1. 🔴 Outside Gajjala: GG has no RSI and no short-interest rule; this view adds a read he does not make. Built,
   display only, because you said yes.
2. **The cut and the label:** `SI_HIGH_PCT` (20 — the chip's EXTREME line), `>=`, on % of FLOAT. The chip's word
   "High" starts at 10%: 59 more rows read "SI High" and are NOT in the view, so the tap is labelled by the number —
   not by the word. Alternatives: your word "high SI" on the tap; or widen the view to the chip's High tier (+59).
3. **No usable float** (none on file, refused, suspect — the chip then shows % of shares outstanding): LEFT OUT and
   counted, one rule (7 on the capture). Alternative: compare those on % of shares outstanding, kept and marked —
   none reaches the cut on the capture (CLBK 19.42%).
4. **Stale read:** chip shown with "stale", LEFT OUT. Alternative: keep stale rows, marked. Watch 12-11 (As-of).
5. **Float not confirmed** (5 on the capture): KEPT and marked ⚠. Alternative: leave them out.
6. **Float sources disagree** (7 on the probe; on every one the second dated float, Massive's, reads UNDER the line:
   NKTR 18.8% · SBET 19.4% · VSTM 16.9% · XNCR 16.1% · IMVT 19.7% on the capture, CCOI 17.2% · IRON 17.5% on the
   probe): KEPT on the float the chip heads with, marked ⚠, counted apart; no line calls any float "confirmed".
   Alternative: leave them out (39 kept on the probe).
7. **The share-count check:** 19 of 46 kept never had it on the probe (23 at 11:47 ET). Built: noted and counted. Alternative: queue the kept names
   for the check after each build — provider fetches and Mongo writes from this tab's build.
8. **Not tagged oversold** (SOXL, or bars not read): never in the view; counted. Alternative: always show the pin.
9. **Order:** lowest RSI-14 first, tie → higher short %; your lists are NOT lifted first. 19 of the 46 are
   Connors-only (RSI-14 37.88 to 59.71). Alternative: Wilder-tagged only (27), or lists first.
10. "Squeezes are rare" is in no file under `docs/`. To add the sentence: name the source, add it to the SI doc, then
    the line.
11. The ℹ️ 🩳 section still says "sorts nothing"; the SI doc's call 6 got a dated amendment. Rewording the served line
    = your word (a pinned line).
12. **Cell** = the house chip word for word + the house hover on every row (payload 158 KB → 552 KB raw, gzip ≈ 19 → 58 KB at 325 rows; warm request 3.00 → 5.48 ms). Alternatives: no hover,
    or a shorter cell (needs a served short form in `read.py`).
13. **Outside the fold when the view is on:** ONE counts-and-dates line (252 characters on the probe run);
    every sentence is in the fold. Alternatives: a shorter line with the breakdown in the fold; or the 🔴 sentence
    outside too.
14. The view is not remembered between visits. Alternative: remember it.
15. The Short interest header also sorts on a tap (highest % of float first). Say so if you want only the one view.
16. No liquidity filter inside the view: 17 of the 46 are thin on the capture ("Liquid only" still applies on top).
17. No study. A study = script + CI + placebo, your call.
