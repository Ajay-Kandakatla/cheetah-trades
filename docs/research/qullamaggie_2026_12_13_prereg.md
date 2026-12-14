# 🇸🇪 Qullamaggie study — PRE-REGISTRATION (2026-12-13)

**Status: PRE-REGISTERED — NOT RUN.** Written before any outcome is read. Only a synthetic smoke has run (no
provider data, no real names). The `freeze` stage hashes this file, the three study scripts, `qulla_rules.py`,
`qulla_setup.py` and `features.json`. After that, `analyze` exits 3 if any of them changed. A changed rule below
means a new prereg and a new freeze.

🔴 **Outside Gajjala.** This is information for HIS decision only. It changes no gate, push, lane, order or size.
Paper only. The 🇸🇪 tab says **NOT MEASURED** until the measured json exists **and** he says go.

Scripts: `backend/scripts/qullamaggie_study.py` (CLI, stages, data, arms) · `backend/scripts/qulla_study_sim.py`
(the walker) · `backend/scripts/qulla_study_stats.py` (controls, intervals, the word).
Tests: `backend/tests/test_qullamaggie_study_2026_12_13.py` (Y1-Y15).
Shared engines: `chart_maps/qulla_setup.py` (the setup and **the** rank — the same function the nightly calls) and
`chart_maps/qulla_rules.py` (every number of his).
Artefacts go to `/out` in a throwaway container and are never written to the repo, except the copied
`backend/scripts/qullamaggie_measured.json`.

## 1. The asks (Ajay 2026-12-13, relayed, verbatim)

> "https://www.youtube.com/watch?v=HcvYyQx2rfQ Once done can you implement Quallmaggies strategy please"

> "I need his setup with scanners and watch list and find stocks like he does and find other pages where his
> strategies are mentioned"

His answers on 2026-12-13 to the spec's §7:
- #1 the setups are **breakouts, EPs and the 5-day lists**. The study measures breakouts and EPs. The 5-day lists
  are short ideas, and this app does not short, so they stay a list.
- #4 the rank cut is **top 2%** (`QR.TOP_PCT`).
- #5 / #7 floors: **$10M $-volume and 5% ADR** (`QR.DVOL_MIN`, `QR.ADR_MIN_PCT`). He picked the viewer range,
  $10–20M / 5–6%, and we use its lower edge. A later flip to $20M / 6% is one constant each.
- Every other §7 item uses the proposed default and is still listed as his call (§10).

## 2. The question

On US common stocks and ADRs, from **2021-07-01** to the last complete session at freeze (after his rules were
published in 2021-01):

- do (a) his **breakout** and (b) his **EP**, traded with his opening-range-high entry, his low-of-day stop cap, his
  partial and his SMA trail, beat **matched placebo entries traded under the same rules**,
- after costs, and out of sample?

**The prior is null.** Here is what we already measured:
- ADR ≥ 4%: NOT SHOWN.
- The house EP: INVERTED.
- Bonde's EP: NULL.
- K's EP day on floats ≤ 10M: −5.59% a trade. K's hold rule: NOT SHOWN DIFFERENT, and it is never re-proposed as the
  edge.
- Entries at the volume-dried ring: worse.
- Outside studies: base.report found +1.76% a trade before costs, with 2008 and 2022 negative. Stonks found an edge
  only after widening the stop.
- Published signals lose about half their edge out of sample (McLean & Pontiff).

## 3. Data (point-in-time, delisted names kept)

- **Daily bars.** Massive grouped daily, `adjusted=true`, `include_otc=false`, from `resil_traits_data.FETCH_FROM`
  (2020-12-01). Read through `resil_traits_data` (`fetch_grouped`, `build_store`, `stitch_renames`, `split_events`,
  `raw_close_mult`).
- **Delisted and renamed names.** Delisted names are kept. Renames are stitched by FIGI. Bars are split-adjusted.
- **Sessions.** The calendar is the store's own sessions, not the house calendar.
- **Types.** One type map per month (the first session; `TYPE_MAP_EVERY_MONTHS = 1`, ENGINEERING, #38), read with
  `resil_traits_rows.map_on_or_before`. Only `QR.STORE_TYPES` (CS, ADRC) are ranked. QQQ and SPY are kept for the
  market reads only.
- **The printed close.** Adjusted close × `raw_close_mult`. It is what meets the $1 floor (Y13).
- **1-minute bars.** Only for entry days (events and placebos). They come from the dry loader (`_fetch_massive_minute`
  + `_filter_sessions`, premarket and RTH) into `/out/cache/minute`. Never Mongo, never the house cache. Sessions after
  the entry day use daily bars (the walker's daily fallback, counted as `d_fallback_days`).
- **Numbers.** The resil store holds float32. Prices carry float32 rounding (identical on events and placebos).

## 4. The rank and the setup (one engine)

- **The rank on night d.** `qulla_setup.rank_lists(rows_d)` is the nightly's own function. Its inputs:
  - every point-in-time CS/ADRC name with a bar on d;
  - g1/g3/g6 = `gain_from_low` over 22/67/126 sessions;
  - `adr_pct_series(20)`, `dollar_vol_series(DVOL_N = 20)`;
  - close = the printed close.

  The rank runs **before** the floors. Then the floors run in this order: price $1, unknown, $-volume $10M, ADR 5%.
  The top 2% is kept, inclusive. Y13 pins the study's lists to `rank_lists` called directly.
- **The setup.** `qulla_setup.setup_at(a, t−1)` reads bars up to t−1 only. Its five rules are: leg ≥ 30% within ≤ 20
  sessions with the peak inside 67; a base of 10–42 sessions; ≥ 2 rising confirmed swing lows; the last third tighter
  than the first; and a close within 1 × ADR of a rising 10 or 20 SMA.

## 5. Events

### Breakout candidate (sym, t)

All of these must hold:
- On night t−1, the name is a **listed row** of any of the three lists, after floors.
- `rules_met == RULES_TOTAL` (5/5).
- QQQ momentum at t−1: SMA10 > SMA20, both rising over one bar.
- `h[t] > pivot(t−1)`.
- **Dedupe:** no ACCEPTED candidate for that company in the previous `EVENT_DEDUP_SESSIONS = 10` sessions. The window
  looks back only (#35).

Arm twins (no word): `must` (leg + base only, market-gated) and `ungated` (5/5, no market gate).

A candidate becomes an **event** when its 1-minute entry fills and passes the skips. Both counts are printed.

### Entry (primary = the Chat With Traders ladder, SECONDARY, #25; NEW code, proved by Y1, not by parity)

| when | entry |
|---|---|
| the first RTH open ≥ pivot (a gap over the pivot) | ORH1: the first bar from 9:31 whose high ≥ the 9:30 bar's high |
| else the first 1-minute bar with high ≥ pivot starts before 9:35 | the 5-minute high (9:30–9:34), from 9:35 |
| … starts 9:35–9:59 | the 9:30–9:59 high, from 10:00 |
| … starts 10:00 or later | that bar; E = max(pivot, its open) |

S0 is the lowest RTH low before the entry bar. E = max(the range high, the entry bar's open).

Entry twins (no word): fixed ORH1 / ORH5 / ORH30 (an ORH entry under the pivot is skipped `under_pivot`), and the
close of the break day.

### Skips at the fill (events and placebos alike)

- **Extended.** Skip when E > prior close × (1 + `EXTENDED_ADR_MULT` × ADR%), with ADR from the bar before. Exactly at
  the ceiling is taken.
- **Stop too wide.** Skip when (E − S0) / E > `STOP_ADR_MULT_BREAKOUT` (1.0) × ADR%. Exactly at the cap is taken.
- No earnings skip — a limit (§9).

### EP candidate (sym, t)

- **The gap.** t is a gap day by `QS.gap_days(lookback=1)`: (open − prior close) / prior close × 100 ≥ 10. This is the
  house EP detector's own expression.
- **Price.** Printed prior close ≥ $1. He states no other floor.
- **Type and dedupe.** Point-in-time CS/ADRC; the same 10-session dedupe.
- **Upper bound.** These gappers are counted at the precount as an UPPER bound.

**EP event.** The 1-minute ORH1 entry fills, and K's volume rule passes: shares from 04:00 to the break bar ≥ the
average of the 20 prior sessions (`EP_ADV_N`). The stop cap is `STOP_ADR_MULT_EP` (1.5) × ADR. There is no catalyst
test and no earnings skip (no point-in-time news or earnings dates) — limits.

EP twins (no word):
- the 20-minute pace rule (`QS.ep_pace_read`). It is known at 09:50, so it reads ahead for entries before then;
- no prior gap in `EP_PRIOR_LOOKBACK` (90);
- "rested": 3-month gain < 30%;
- $-volume ≥ `DVOL_MIN`. The spec's second "$10M" twin collapses into this one, because his pick made DVOL_MIN $10M.

## 6. Exit and costs (ported `hr_sim.hold_k` / `settle`)

- **Primary exit.** Sell **1/2 at the close of day 3** (`PARTIAL_FRACS[1]`, `PARTIAL_DAYS[0]`) and move the stop to
  breakeven. The rest goes out on the **first close under the 10-day SMA** (`TRAIL_SMAS[0]`), filled at the next open.
- **Other exits.** A gap through the stop fills at the open. A delisted name exits at its last close.
- **Exit twins (no word):**
  - 1/3; day 5; SMA20; fill at the close;
  - the CWT "trail only once the MA is above the initial stop". It is **identical to the primary by construction**:
    a close under an MA at or under the stop is a close under the stop, and the low has already stopped the trade
    (pinned by a test);
  - delisted = 0 (−100%);
  - a stop placed `WIDE_STOP_ADR_MULT` (2.0) × ADR under the entry, with no low-of-day cap. This width is ours; Stonks
    gives none (#37).
- **Costs.** `cost_side("house")` = `GC.DIVERGENCE_COST_BPS` + `GC.DIVERGENCE_SLIP_USD` / the printed price, per side.
  The zero and Strategy Lab tier-2 costs are twins.
- **R.** R = net % / risk %. Risk under `GC.LEDGER_MIN_R_PCT` is graded as thin and flagged.

**Port deviations** (`qulla_study_sim.py` docstring). These GG-only pieces of `hr_sim` were removed:
- `LG.plan_of` became a plain `E > S0 > 0` check;
- `FW.floors_ok` and the GG type test were dropped from `ep_ok`;
- `SC._at_least` became a plain `>=` on the detector's expression;
- `walk_entry_day`'s 1R target branch was dropped;
- the L walker and the G arms were not ported.

**Y4 parity.** On synthetic days, fixed ORH 1/5/30, `hold_k` (6 specs), `settle`, `walk_entry_day` and `cost_side`
equal `hr_sim` exactly.

## 7. Controls (matched: same day t, same entry, skips, exit and costs)

- **P-C (the breakout headline placebo).** Draw `PLACEBO_PER_EVENT_STUDY = 3` rows per event. Each row:
  - passes the floors at t−1 and is NOT a listed row at t−1;
  - had **no primary candidate in [t − BASE_MAX, t]** (C1: a name that becomes a candidate after t stays in the pool;
    pre-dedupe candidate days count);
  - has `h[t]` above its prior `PC_HIGH_N = 20`-session high, which becomes its pivot;
  - sits in the same ADR tercile as the event, among that day's floor-passing names;
  - is another name, drawn from the frozen seed.
- **P-A (twin; its sign must agree for EDGE).** One of his listed names at t−1 with `rules_met < 5`, breaking its
  20-session high on t. Matched by date only.
- **P-B (twin, printed).** The same company, on a random session `±PB_WINDOW` (20) from t. The offset is drawn at
  the precount, so the precount reads no bar after t. At analyze, P-B is void if that day is a primary candidate day or
  the ladder does not fill. Pivot = its 20-session high. Caveat: it is conditioned on the name's own event.
- **The EP headline placebo (P-C, #34).** Three same-day non-gappers past the price floor, in the same ADR tercile,
  with the ORH1 entry and the 1.5 × ADR cap. They are drawn at `minute-b` from the frozen seed + 1.
- **EP P-A.** One same-day ≥ 10% gapper that FAILS the volume rule. No extra fetch is needed.
- **Set placebo.** `LAB.PLACEBO_SETS` (1,000) resamples of one matched P-C row per event. It **passed** when the
  events' mean R beats ≥ `LAB.PLACEBO_BEAT_SHARE` (0.95) of the sets. It is **failed_low** when ≥ 0.95 of the sets
  beat the events.
- **Risk-tercile twin (printed, C4).** Per-event Δ split by the event's risk-% tercile.

## 8. Statistics and the word

- **Δ intervals.** Δ CIs = `gajjala_study.cluster_delta_ci(events, keys, placebos, keys, ci_pct=…)`:
  - keyed by the **event's** ISO week on both sides, so a placebo resamples with its event; a second CI is keyed by
    the event's symbol;
  - **Family:** `FAMILY_M = 2` (breakout, EP), interval (1.25, 98.75);
  - `BOOT_DRAWS` 2000, `BOOT_SEED`; fewer than `MIN_CLUSTERS` (20) clusters → no interval.
- **Per-event Δ.** R_net − the mean of its matched P-C rows. It is used only for leave-one-out (top symbol, top week)
  and for "minus top 5 / 10".
- **OOS_FROM.** The median candidate date fixed by the precount: breakout = the primary candidates, EP = the gappers.
  H1 is before it and H2 is on or after it.
- **Printed beside every word:**
  - n candidates / events, weeks, symbols;
  - mean R_net [CI], mean % net [CI], Δ R [week CI, symbol CI], Δ % net [week CI];
  - median %, win %, stop-out %, median hold, longest losing streak;
  - $ per $100 risked, before-costs R, thin share, gone share;
  - skips by reason, the failed clauses.

| word | rule |
|---|---|
| TOO_SMALL | n < `EX.MIN_BUCKET_N` (30) or weeks < `S.MIN_CLUSTERS` (20), for events or for matched rows |
| EDGE | ALL of: Δ week-CI (family) > 0 on R_net **and** on % net · Δ symbol-CI > 0 · set placebo passed · H1 > 0 and H2 > 0 with the H2 CI > 0 (H2 ≥ 20 weeks) · no leave-one-out sign flip · minus-top-5 Δ > 0 · P-A Δ > 0 · pays (the events' R_net week-CI > 0) |
| LEAD | Δ week-CI (family) > 0 on R_net and on % net, the events' mean R_net > 0, and some other EDGE clause fails (#36) |
| INVERTED | Δ week-CI < 0 · Δ symbol-CI < 0 · set placebo failed_low · H1 < 0 and H2 < 0 · no leave-one-out flip |
| NULL | otherwise |

Flags:
- `before_costs_only`: zero-cost R CI > 0 but the after-cost CI is not.
- `beats_placebo_but_loses`: Δ R CI > 0 but the events' mean R ≤ 0.
- `r_only`: Δ R CI > 0 but Δ % net CI is not — tight-risk selection (C4).

Twins carry no word. Printed, never a clause: "published 2021-01; published price/volume signals lose about half out
of sample (McLean & Pontiff)".

## 9. Replications — information only: no word, no STOP (C3)

**R1, base.report.** Their published numbers (SECONDARY):
- a ≥ 50% move in 50 sessions; ADR20 ≥ 3%;
- a 5–40-session base inside 2 × ADR;
- close entry on the close above the base high; low-of-day stop; SMA10 exit at the next open;
- no costs; delisted names in (and printed with them out); ≤ 2023-03-31.

Reads: the full-overlap sign; **per-year signs** (their 2022 was negative); < $3 vs > $50; ADR 16%+ vs 3–4%.

Deviations (ours):
- their 0.75 × ADR trend-line break is not published as code; ours is a close above the base high;
- the base is the LONGEST 5–40 window ending the bar before that fits 2 × ADR;
- the prior move is in the 50 sessions ending at the base start, with the low before the high;
- the only floor is $1 printed.

**R2, Stonks pt 2.** Signs only:
- top-100 by the 3-month rate of change (read as his 67 sessions, ours); his ≥ 30% leg; SPY over its 140-EMA;
- daily entry at max(pivot, open) with the day's low as the stop (the bar order is assumed — optimistic);
- reads: low-of-day stop vs the 2 × ADR stop, and the day-3 partial vs none. Their claim: the wider stop and no
  partial do better.

(R3, Stonks pt 3, is dropped: there are no point-in-time earnings dates.)

## 10. Limits (printed verbatim in the json)

1. No point-in-time catalyst: the EP has no news test.
2. No earnings skip: there are no point-in-time earnings dates.
3. QQQ stands in for his NASDAQ.
4. 1-minute bars can be missing for delisted names (a STOP above the missing-share line).
5. His results are self-reported.
6. Published 2021-01; published price/volume signals lose about half out of sample (McLean & Pontiff).
7. P-B is conditioned on the name's own event.
8. R1: base.report's 0.75 × ADR trend-line break is not published as code; ours is a close above the base high.

## 11. Stages, the budget and the STOP lines

Run with `python -m scripts.qullamaggie_study <stage> --out /out` in one throwaway container (`--cpus 2`, the
worktree mounted). Never in `cheetah-market-app-api-1`, never 09:30–16:00 ET on a weekday (exit 2).

1. `fetch` — grouped days, monthly type maps and yearly splits into `/out/cache` (resumable; prints calls, fails,
   seconds). Expect about 1,520 grouped calls, ≤ 15 × ~73 type pages and ≤ 5 × 6 split pages.
2. `precount` — daily only and outcome-blind. Writes `/out/precount.md` + `/out/features.json`: candidates per arm
   and year, EP gappers (upper bound), weeks, symbols, `OOS_FROM`, pool sizes, the breakout draws, and the
   **1-minute budget**: `minute-a = breakout candidates (all arms) × (1 + 3 + 2) + EP gappers`;
   `minute-b ≤ EP gappers × 3`. Y6 pins the outcome-blindness: mutating every bar after a candidate's t leaves the
   precount up to t byte-identical.
3. `freeze` — sha256 of this file, the three scripts, `qulla_rules.py`, `qulla_setup.py` and `features.json`.
   **The main session stops here and reports the budget (HIS CALL #38).**
4. `minute-a` — the dry 1-minute fetch for every breakout candidate, its P-C / P-A / P-B days and every EP gapper.
   If **more than `MINUTE_MISSING_STOP_PCT` (10%) of candidates lack bars → STOP (exit 4)**, with
   `/out/minute_stop.md`. Nothing is dropped silently.
5. `minute-b` — EP events fixed (the volume read runs up to the break bar only); the EP P-C draws are fetched.
6. `analyze` — exits 3 on any sha mismatch; otherwise writes `/out/results.json`.
7. `render` — writes `/out/qullamaggie_results.txt` + `/out/qullamaggie_measured.json` with the keys of spec §3.10.
   The main session copies the json to `backend/scripts/` only after his word.

Memory: the per-row rank series are kept, about 0.5–1 GB for ~9k rows × ~1.5k sessions. One container at a time.

## 12. The study's own numbers (each in `TAGS` + `HIS_CALL_KEYS`, Y15)

| name | value | tag | his call |
|---|---|---|---|
| WINDOW_FROM | 2021-07-01 | INFERRED | #33 |
| PC_HIGH_N | 20 | INFERRED | #34 |
| PB_WINDOW | 20 | INFERRED | #34 |
| PLACEBO_PER_EVENT_STUDY | 3 | INFERRED | #34 |
| TERCILES | 3 | INFERRED | #34 |
| WIDE_STOP_ADR_MULT | 2.0 | INFERRED | #37 |
| MINUTE_MISSING_STOP_PCT | 10.0 | INFERRED | #37 |
| FAMILY_M | 2 | INFERRED | #33 |
| SEED | 20261213 | ENGINEERING | #33 |
| TYPE_MAP_EVERY_MONTHS | 1 | ENGINEERING | #38 |
| ORH_MINUTES | (1, 5, 30) — his 1/5/"60-minute" (9:30–10:00) candles | STATED | #25 |
| MINUS_TOP | (5, 10) | INFERRED | #33 |
| R1_* / R2_* | their published numbers (R2_ROC_SESSIONS = 67 is ours) | SECONDARY / INFERRED | #33 |

## 13. HIS CALL (open; nothing here is decided by the study)

- #33: the window, the OOS split, the costs, the family of two.
- #34: the placebos (20-day-high P-C, 3 draws; EP P-C = non-gappers vs gappers failing the volume rule).
- #35: the 10-session dedupe.
- #36: the LEAD rule, and what ships on NULL / INVERTED.
- #37: the 2 × ADR wide stop; the 10% minute-missing STOP.
- #38: the cost of the run (re-fetch ~1,500 grouped days plus the printed 1-minute budget — run all, cap it, or
  sample the EP family).
- #25: the CWT ladder as the primary entry.
- #23 / #24: 1/2 at day 3; SMA10, next-open fill.
- #19: the QQQ gate ON in the primary arm.

## 14. Amendment 2026-12-13 (evening, AFTER the numbers were seen — post-hoc, stated plainly)

This is a bug fix made after the first run's numbers were read and its audit failed (results page §Audit,
defects 1, 4, 5). It is post-hoc: the first run's numbers were seen before this paragraph was written. No rule,
threshold, R definition, placebo, draw, window or word rule above changes. The decision words are expected to stay
the same (breakouts `TOO_SMALL`, EPs `NULL`); the EP numbers change.

- **Defect 1 (HIGH) — 1-minute bars on the daily store's basis.** E and S0 come from 1-minute bars, but the walker
  exits and costs on the split-adjusted daily store. Before any entry is read, the session's RTH 1-minute OPEN (the
  first RTH bar), HIGH and LOW are compared with the store's open, high and low of that session — prices known at or
  after the fill, never the closing auction (round 2, below). All three within `SCALE_TOL_PCT` of the store: the bars
  are used as they are. Otherwise, all three within it of the printed basis (store × `Panel.factor_of`, the walker's
  own cost factor): prices are divided and volume multiplied by that factor. Otherwise — only rows matching neither —
  the row is skipped `scale_mismatch`, for events and placebos alike; events in the skips, placebos and controls in
  the `basis (§14)` lines. `SCALE_TOL_PCT` is not a new number: it is `drop10_tab.PREV_CLOSE_TOL_PCT` = **1.0%**
  (the grouped store's own cache-vs-store check, `resil_traits_data.CACHE_TOL_PCT`). No new adjustment code. The EP events and draws fixed at minute-b
  (`ep_events.json`, including the volume-rule fail list) are kept as frozen; minute-b is not re-run.
- **Defect 1, round 2 (2026-12-13 late evening, after the round-1 numbers and a second audit were seen).** Round 1
  read the basis on the last RTH close and wrote the tolerance as 2%; both were wrong. The constant is and was 1.0%.
  A close-only test refused rows whose closing print is off while every price the trade can fill at agrees. The run
  prints, per family, the as-is / rescaled / refused / no-RTH-bar counts for events, matched placebos and the other
  controls (`qullamaggie_results.txt`, lines `basis (§14) …`; `results.json` key `basis`). Those counts are the
  run's; none is typed here.
- **Defect 1, frozen fail-volume rows (information only, LOW).** The minute-b volume rule read the 1-minute volume as
  fetched. With the round-2 test, **14 of the 8,321** frozen `fail_volume` rows were read on the printed basis —
  **KTRA ×7, SESN ×3, WISA ×2, ERJ ×1, LAWS ×1** (KTRA 2022-12-15, 2023-12-07, 2024-01-17, 2024-02-12, 2024-04-19,
  2024-06-18, 2024-07-08; SESN 2021-10-20, 2022-12-30, 2023-02-14; WISA 2024-05-10, 2024-06-06; ERJ 2021-12-21; LAWS
  2021-12-29); 30 match neither basis. Their volume-rule result may be wrong. They are listed, not re-frozen: the
  fail list stays as minute-b wrote it. Source: a read-only probe of the frozen cache with the rule above; the run
  re-prints the count and symbols (`basis (§14) fail_volume`).
- **Defect 4 (LOW).** A 1-minute provider failure (`daytrading.data.last_fetch_failed`) is counted `fail` and never
  cached as `missing`, so a re-run retries it. The four cached timeout entries of the first run (EVER ×2, AMAL, AMAM)
  are deleted and re-fetched once; no other 1-minute fetch.
- **Defect 5 (LOW).** The tab prints win and stop-out with one decimal.
- **Not changed (HIS CALL, defect 3).** R = net / risk keeps no floor. The % net results are printed beside R. Until
  he decides, the tab serves the matched-entry difference in % net only; Δ R reads "his call — not served"
  (`qulla_tab.DELTA_R_NOT_SERVED`). The results file keeps both R and %.
- **Not shipped.** `backend/scripts/qullamaggie_measured.json` is not in the repo; it ships only on his word. Absent,
  the tab reads NOT MEASURED — pending his word. The run's copy stays in the study container's `/out`.
- Re-run: analyze, render on the cached data (no new fetch). Tests: `backend/tests/test_qullamaggie_scale_fix_2026_12_13.py`,
  `backend/tests/test_qullamaggie_basis_ohl_2026_12_13.py`.
- RE-FREEZE 2026-12-13 after a bug fix; numbers had been seen (round 1); words expected unchanged; post-hoc.
