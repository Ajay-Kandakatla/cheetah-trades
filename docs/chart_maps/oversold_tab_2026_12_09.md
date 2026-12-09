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
`lines` (playbook, definition, measured, unmeasured, pinned, order, data), `measured`, `rows[]`, `unread[]`,
`display_only: true`. A row: `symbol`, `name` (scan row only), `cohorts`, `lt_lists` (owner view only), `pinned`,
`is_etf`, `state`, `close`, `as_of`, `n_bars`, `rsi14`, `rsi2`, `sma200`, `above_200`, `pct_vs_200`, `chg_pct`, `tags`,
`liquid`, `avg_dollar_vol`, `stage`, `rs_rank`, `sector`, `in_scan`, `scan_note`. A number we would not tag on is
`null`, never 0.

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
