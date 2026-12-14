# Quality + low-vol long-only study — RESULTS (run 2026-12-13)

**Status: RUN — measured, audited (`ok: true`, verdict CONFIRMED). No HIGH defect; one MEDIUM touches only today's sanity list, not a backtest number.**

Every number on this page is read from `backend/scripts/quality_lowvol_measured.json` (key named beside it) by a
generator script, not typed. Numbers attributed to "the audit" come from the 12-13 Fable audit's own probes and are
quoted as such. Pre-registration: `docs/research/quality_lowvol_2026_12_11_prereg.md`, commit `578e299e1158`
(amended 12-12 before any outcome). Results text: `backend/scripts/quality_lowvol_results_2026-12-13.txt`.

## Verdict

**Verdict: `null` (kind `None`) — prereg "Verdict rules", `qlv` arm only: `ci_pos` = net `alpha_ci_pct[0] > 0` on `full` is false (CI [-4.29, +1.34] holds 0), so not `edge` or `lead`; the upper bound is above 0, so not `inverted`; "everything else" is `null` — "Beating the baskets with a CI that holds zero is `null`".**

In plain words: the quality + low-vol portfolio beat 100% of the random same-size baskets on net alpha, but its own
alpha vs SPY is -1.49%/yr with a CI from -4.29 to +1.34, so no proven edge. Out of sample (2019-2026) its alpha is
-4.32%/yr and its CI sits below zero. It trailed SPY by 2.42 pp/yr over the full sample.

### The rule's inputs

| key | value |
|---|---|
| `verdict` | `null` |
| `verdict_kind` | `null` |
| `arms.qlv.full.ci_pos` | `false` |
| `arms.qlv.full.net.alpha_ci_pct` | [-4.29, +1.34] |
| `arms.qlv.full.beats_p95` (plain / tier) | `true` (`true` / `true`) |
| `arms.qlv.oos.net.alpha_pct` | -4.32 |
| `arms.qlv.full.net.alpha_ci_block1_pct` / `_block12_pct` | [-4.56, +1.72] / [-4.50, +1.27] |
| `arms.qlv.full.net.alpha_at_stress_pct` (2× cost) | -1.57 |
| `prereg_commit` · `post_hoc` · `prior_runs_n` · `status` · `run_date` · `as_of` | `578e299e1158` · `false` · 0 · `measured` · 2026-12-13 · 2026-12-11 |
| `sample` | 2012-06-29 → 2026-08-31, 171 periods; fundamentals through 2026-09-28 |
| `splits` | is 2012-06-29 → 2018-12-31 (79); oos 2019-01-31 → 2026-08-31 (92); recent 2020-12-31 → 2026-08-31 (69) |
| `variants_looked_at` | 167 |

## Arm × split table (net of cost)

Expectancy for a monthly long-only portfolio is the net alpha per year (and the mean active return vs SPY beside
it). **There is no stop in this study, so there is no stop-out rate** (`n/a` in every row; the script's docstring:
"no stop (no stop-out rate, no room / risk)"). The only win-rate-like number, `months_beating_spy_pct`, is printed
beside `active_vs_spy_pct` and is never ranked on (prereg "Outcomes and statistics"). `qlv` is the one primary
hypothesis; every other arm is a diagnostic. Basket percentiles are the arm's net-alpha percentile among the
random plain / tier-matched baskets (`random.plain|tier.pctile.net_alpha`).

| arm | split | `n_periods` | net `cagr_pct` | `vol_pct` | net `sharpe` | `beta` | **net `alpha_pct`/yr** | net `alpha_ci_pct` | `active_vs_spy_pct` | `months_beating_spy_pct` | stop-out | `max_dd_monthly_pct` | net-alpha pctile plain / tier | `turnover_pct_yr` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **`qlv`** | full | 171 | 11.97 | 14.88 | 0.729 | 0.92 | -1.49 | [-4.29, +1.34] | -2.42 | 46.8 | n/a | -26.11 | 100.0 / 100.0 | 68.9 |
| **`qlv`** | is | 79 | 14.28 | 11.91 | 1.153 | 0.95 | +1.60 | [-1.84, +4.58] | +1.09 | 53.2 | n/a | -13.43 | 100.0 / 100.0 | 72.8 |
| **`qlv`** | oos | 92 | 10.03 | 17.09 | 0.492 | 0.91 | -4.32 | [-8.28, -0.03] | -5.44 | 41.3 | n/a | -26.11 | 52.2 / 64.9 | 65.6 |
| **`qlv`** | recent | 69 | 7.73 | 14.23 | 0.376 | 0.84 | -4.73 | [-9.57, -0.32] | -6.52 | 40.6 | n/a | -20.58 | 31.5 / 59.2 | 64.6 |
| `q` | full | 171 | 11.29 | 19.05 | 0.575 | 1.15 | -4.38 | [-8.91, +0.87] | -2.29 | 44.4 | n/a | -32.34 | 4.4 / 37.4 | 87.0 |
| `q` | is | 79 | 11.78 | 13.92 | 0.845 | 1.01 | -1.14 | [-6.52, +3.66] | -0.86 | 49.4 | n/a | -17.28 | 88.1 / 96.5 | 89.6 |
| `q` | oos | 92 | 10.88 | 22.62 | 0.454 | 1.20 | -6.45 | [-13.40, +2.17] | -3.52 | 40.2 | n/a | -32.34 | 0.3 / 15.5 | 84.8 |
| `q` | recent | 69 | 6.67 | 18.91 | 0.270 | 1.12 | -8.29 | [-15.89, -0.11] | -6.71 | 36.2 | n/a | -30.32 | 0.0 / 0.1 | 85.9 |
| `lv` | full | 171 | 11.24 | 13.71 | 0.731 | 0.83 | -1.03 | [-4.22, +2.17] | -3.26 | 45.0 | n/a | -25.89 | 100.0 / 100.0 | 62.3 |
| `lv` | is | 79 | 13.92 | 11.22 | 1.187 | 0.92 | +1.67 | [-0.76, +4.44] | +0.68 | 51.9 | n/a | -11.89 | 100.0 / 100.0 | 70.2 |
| `lv` | oos | 92 | 8.99 | 15.59 | 0.464 | 0.80 | -3.85 | [-9.17, +1.56] | -6.64 | 39.1 | n/a | -25.89 | 96.7 / 83.5 | 55.4 |
| `lv` | recent | 69 | 7.71 | 12.86 | 0.400 | 0.70 | -3.20 | [-8.31, +1.63] | -6.74 | 39.1 | n/a | -15.22 | 74.8 / 87.4 | 54.2 |
| `lv_g` | full | 171 | 11.69 | 13.94 | 0.751 | 0.85 | -0.86 | [-3.89, +2.17] | -2.82 | 45.0 | n/a | -25.29 | 100.0 / 100.0 | 64.4 |
| `lv_g` | is | 79 | 14.46 | 11.43 | 1.209 | 0.94 | +1.84 | [-0.63, +4.58] | +1.18 | 50.6 | n/a | -12.61 | 100.0 / 100.0 | 70.7 |
| `lv_g` | oos | 92 | 9.37 | 15.82 | 0.481 | 0.81 | -3.71 | [-8.44, +1.16] | -6.26 | 40.2 | n/a | -25.29 | 87.3 / 65.2 | 58.9 |
| `lv_g` | recent | 69 | 7.76 | 13.22 | 0.396 | 0.72 | -3.44 | [-8.38, +1.31] | -6.64 | 39.1 | n/a | -16.24 | 90.0 / 93.6 | 57.1 |
| `lvw` | full | 171 | 11.63 | 13.70 | 0.757 | 0.82 | -0.63 | [-3.98, +2.75] | -2.93 | 45.0 | n/a | -26.25 | 100.0 / 100.0 | 52.1 |
| `lvw` | is | 79 | 14.51 | 10.97 | 1.259 | 0.89 | +2.57 | [-0.28, +5.78] | +1.16 | 51.9 | n/a | -11.32 | 100.0 / 100.0 | 58.1 |
| `lvw` | oos | 92 | 9.22 | 15.71 | 0.474 | 0.80 | -3.73 | [-9.21, +1.83] | -6.43 | 39.1 | n/a | -26.25 | 89.3 / 60.9 | 46.9 |
| `lvw` | recent | 69 | 7.84 | 12.95 | 0.407 | 0.70 | -3.17 | [-8.36, +1.59] | -6.62 | 39.1 | n/a | -14.00 | 55.0 / 64.5 | 46.7 |
| `ew_w` | full | 171 | 11.47 | 18.95 | 0.587 | 1.18 | -4.63 | [-8.66, -0.04] | -2.13 | 46.8 | n/a | -34.81 | — | 81.7 |
| `ew_w` | is | 79 | 11.64 | 14.49 | 0.808 | 1.14 | -2.79 | [-7.00, +1.14] | -0.91 | 54.4 | n/a | -19.58 | — | 82.6 |
| `ew_w` | oos | 92 | 11.33 | 22.15 | 0.479 | 1.19 | -6.02 | [-12.46, +1.30] | -3.17 | 40.2 | n/a | -34.81 | — | 81.0 |
| `ew_w` | recent | 69 | 9.14 | 17.74 | 0.406 | 1.07 | -5.63 | [-12.29, +0.62] | -4.60 | 39.1 | n/a | -23.74 | — | 83.5 |
| `ew_g` | full | 171 | 12.02 | 19.10 | 0.609 | 1.19 | -4.30 | [-8.24, +0.19] | -1.61 | 47.4 | n/a | -33.87 | — | 80.8 |
| `ew_g` | is | 79 | 12.37 | 14.48 | 0.854 | 1.14 | -2.12 | [-6.16, +1.50] | -0.25 | 53.2 | n/a | -19.52 | — | 82.2 |
| `ew_g` | oos | 92 | 11.72 | 22.41 | 0.492 | 1.21 | -5.90 | [-12.27, +1.18] | -2.79 | 42.4 | n/a | -33.87 | — | 79.6 |
| `ew_g` | recent | 69 | 8.99 | 18.36 | 0.391 | 1.12 | -6.29 | [-13.08, -0.28] | -4.64 | 40.6 | n/a | -25.25 | — | 80.7 |
| `spy` | full | 171 | 14.81 | 14.73 | 0.909 | 1.00 | +0.00 | [-0.00, +0.00] | +0.00 | — | n/a | -23.77 | — | 0.0 |
| `spy` | is | 79 | 13.16 | 11.59 | 1.095 | 1.00 | -0.00 | [-0.00, +0.00] | +0.00 | — | n/a | -13.73 | — | 0.0 |
| `spy` | oos | 92 | 16.25 | 17.03 | 0.820 | 1.00 | -0.00 | [-0.00, +0.00] | +0.00 | — | n/a | -23.77 | — | 0.0 |
| `spy` | recent | 69 | 15.03 | 14.28 | 0.841 | 1.00 | +0.00 | [-0.00, +0.00] | +0.00 | — | n/a | -22.37 | — | 0.0 |

`max_dd_monthly_pct` is used above because it is on one basis for every row (audit defect 2: the `max_dd_pct`
column mixes daily and monthly curves).

### Full-sample detail

| arm | `max_dd_pct` (daily curve) | `max_dd_monthly_pct` | gross `cagr_pct` | gross `alpha_pct` | `cost_pct_yr` | `avg_holdings` | `verdict` (diagnostic for all but qlv) | `bonferroni_pass` [`bonferroni_ci_pct`] |
|---|---|---|---|---|---|---|---|---|
| `qlv` | -34.05 | -26.11 | 12.07 | -1.41 | 0.083 | 263.8 | `null` | — |
| `q` | -38.79 | -32.34 | 11.44 | -4.24 | 0.130 | 244.2 | `null` | `false` [-10.04, +2.31] |
| `lv` | -35.80 | -25.89 | 11.32 | -0.97 | 0.065 | 353.4 | `null` | `false` [-5.20, +2.93] |
| `lv_g` | -34.91 | -25.29 | 11.77 | -0.80 | 0.068 | 274.7 | `null` | `false` [-4.76, +2.78] |
| `lvw` | -36.20 | -26.25 | 11.69 | -0.58 | 0.053 | 308.9 | `null` | `false` [-4.90, +3.46] |
| `ew_w` | -41.34 | -34.81 | 11.61 | -4.50 | 0.126 | 1290.3 | — | — |
| `ew_g` | -40.48 | -33.87 | 12.16 | -4.18 | 0.123 | 1006.3 | — | — |
| `spy` | -23.77 | -23.77 | 14.81 | +0.00 | 0.000 | 1.0 | — | — |

Read `max_dd_pct` with care (audit defect 2, LOW): it is from the daily curve only for the `full` split of the
strategy arms; SPY's -23.77 is its monthly figure. The audit's own probe puts SPY's daily max drawdown at -33.70%,
about equal to `qlv`'s -34.05, not 10 pp better.

### qlv vs the random baskets (the ask's bar)

| `arms.qlv.full.random` | n | p50 net alpha | p95 net alpha | qlv net-alpha pctile | p95 net CAGR | qlv net-CAGR pctile |
|---|---|---|---|---|---|---|
| plain | 1000 | -3.32 | -2.55 | 100.0 | 13.32 | 15.1 |
| tier | 1000 | -3.24 | -2.45 | 100.0 | 13.34 | 17.4 |
| `arms.qlv.full.active_vs_ew_pct` [CI] | -0.77 [-4.74, +2.73] | | | | | |
| `arms.qlv.full.sharpe_minus_spy` [CI] | -0.174 [-0.414, +0.029] | | | | | |

`qlv` clears the 95th percentile of both basket kinds on net alpha (`beats_p95` true) but sits at the 15th / 17th
percentile on net CAGR: the baskets' alpha is worse because they carry more beta, not because `qlv` makes more
money. Its net CAGR (11.97) is below SPY's (14.81).

## Sensitivities and bounds (never the verdict)

| arm | `survivorship.delist_zero` CAGR / alpha | `survivorship.gap_neutral` CAGR / alpha | `survivorship.survivors_only_gap` CAGR / alpha pp | `share_suspects_kept` alpha [CI] | `dvol_floor_min_dollar_vol` alpha [CI] |
|---|---|---|---|---|---|
| `qlv` | 8.97 / -4.28 | 12.66 / -0.81 | +0.67 / +0.64 | -1.49 [-4.31, +1.34] | -0.90 [-3.66, +1.77] |
| `q` | 7.08 / -8.24 | 14.48 / -1.35 | +1.49 / +1.30 | -4.35 [-8.89, +0.90] | -3.67 [-7.85, +1.11] |
| `lv` | 8.38 / -3.66 | 11.69 / -0.56 | +0.24 / +0.40 | -1.04 [-4.23, +2.17] | -0.60 [-3.71, +2.48] |
| `lv_g` | 8.87 / -3.45 | 12.13 / -0.42 | +0.26 / +0.31 | -0.86 [-3.89, +2.17] | -0.57 [-3.45, +2.33] |
| `lvw` | 9.51 / -2.56 | 12.01 / -0.24 | +0.11 / +0.41 | -0.64 [-3.99, +2.74] | -0.17 [-3.34, +2.98] |
| `ew_w` | 6.54 / -9.18 | 14.22 / -1.93 | +1.09 / +0.94 | -4.64 [-8.68, -0.03] | -4.70 [-8.24, -0.54] |
| `ew_g` | 7.27 / -8.69 | 14.52 / -1.85 | +1.07 / +0.90 | -4.31 [-8.25, +0.18] | -4.25 [-7.57, -0.29] |

OTC other side (`sensitivity.otc_other_treatment`, rule `QD.OTC_HANDOFF_AS_DELIST=False`, `chains_n` 288), qlv: {"delist_zero_alpha_pct": -4.282, "delist_zero_cagr_pct": 8.972, "survivors_only_alpha_pp": 0.64, "survivors_only_cagr_pp": 0.688}
Survivorship `direction`: "survivors-only flatters qlv". `note`: "A today's-universe backtest would have shown qlv CAGR +0.67 pp vs the full panel; the delisting -100% bound and the spin-off bound are beside it, never the verdict."
Company halves (`halves`, qlv net): cik_even CAGR 12.61, alpha -0.74; cik_odd CAGR 11.66, alpha -2.02.
Costs: `costs.breakeven_mult` {"lv": 0.0, "lv_g": 0.0, "q": 0.0, "qlv": 0.0}; `costs.stress_mult` 2.0.


### Reference ETFs (`reference_etfs`)

| `reference_etfs` | from | `cagr_pct` | `sharpe` | `max_dd_pct` | corr with qlv |
|---|---|---|---|---|---|
| IWB | 2012-06-29 | 14.59 | 0.882 | -24.47 | 0.922 |
| IWM | 2012-06-29 | 10.59 | 0.522 | -36.62 | 0.910 |
| QUAL | 2013-08-30 | 13.96 | 0.819 | -25.57 | 0.919 |
| RSP | 2012-06-29 | 11.78 | 0.686 | -30.47 | 0.960 |
| SPLV | 2012-06-29 | 9.20 | 0.625 | -25.41 | 0.814 |
| USMV | 2012-06-29 | 10.97 | 0.793 | -22.58 | 0.884 |

## Today's sanity list (not a backtest input)

`today`: as of 2026-12-11, `n_eligible` 1133, `n_top_quintile` 227, top 25 listed. v1-sourced rows in the top 25: SBUX (rank 0.998, gpa 1.335), AAPL (rank 0.993, gpa 0.577), HCA (rank 0.983, gpa 1.245), FDX (rank 0.982, gpa 0.957), WDFC (rank 0.981, gpa 0.770)


Audit defect 1 (MEDIUM): HCA, FDX and SBUX rank high on a v1 "gross profit" that equals revenue (no cost line), so
their GP/A is really revenue / assets; the backtest's own E2 rule would leave them out. The list needs the fix
below before anyone reads it. It moves no backtest number and not the verdict.

## What this study can NOT say

- **That quality + low-vol beats the market.** Net alpha's CI holds zero on the full sample; out of sample and
  2021-2026 the CI is below zero. Beating random baskets is not an edge here: it comes from lower beta.
- Anything about one stock. The study is a 250-plus-name equal-weight monthly portfolio (`universe.avg_holdings`
  qlv 263.8), not a pick list. Today's list is a sanity print, and three of its names are wrong (defect 1).
- Anything about a stop, entry timing, intraday or after-hours trading. There is no stop, so no stop-out rate.
- Anything before 2012-06-29 or about companies with no gross-profit line (utilities, airlines, telecom, oil and
  gas are mostly absent; `limits`).
- Whether the result holds for a different universe floor, weighting or sigma window than the ones fixed in the
  prereg (each is HIS call, prereg "HIS CALL"; any change = new prereg commit and a `post_hoc` re-run).
- The `delist_zero` and `gap_neutral` rows are bounds, not corrections. Survivors-only would flatter `qlv` by
  +0.64 pp alpha (`survivorship.survivors_only_gap.qlv.alpha_pp`).

Known limits as the artifact states them (`limits`):

- fundamentals as filed come from the vX snapshot (newest filing 2026-09-28); 'as filed' is checked on a sample (fundamentals_as_filed), not on every row
- quality and the combo run only on companies that file a gross-profit line; utilities, airlines, telecom, oil and gas are mostly absent (universe.e2_missing)
- spin-offs without a split-shaped record show a one-day loss the holder did not take; bounded by survivorship.gap_neutral, never corrected
- a company that re-registers under a new CIK is out until it has its own annual report and 252 returns
- losses after the last exchange bar are not in the data; bounded by survivorship.delist_zero
- the 252-day daily sigma is the ask's measure, not Blitz & van Vliet's (3-year weekly; arm lvw)
- every month is post-publication of both papers

Per the prereg ("What the result may change"): nothing reaches a board, tab, ✨ entry or rule in this step.
Whether a tab is built at all on `null`, and its wording, is **HIS call (18)**.

## Re-run (outside RTH; the throwaway `qlv-study` container only, never the live api)

```bash
docker exec -d -w /app qlv-study sh -c 'python -u /tmp/qlv/quality_lowvol_study.py --stage spread --out /out > /out/spread.log 2>&1'
docker exec -d -w /app qlv-study sh -c 'python -u /tmp/qlv/quality_lowvol_study.py --stage today --out /out > /out/today.log 2>&1'
docker exec -d -w /app qlv-study sh -c 'python -u /tmp/qlv/quality_lowvol_study.py --stage run --out /out --prereg-commit 578e299e1158 --json /out/quality_lowvol_measured.json --results /out/quality_lowvol_results.txt > /out/run.log 2>&1'
```

Run each stage after the previous one's `<stage>.done` appears. A re-run with the same `triple` (prereg commit,
script hashes, panel hash) is labelled `replay` in `/out/runs.jsonl`; any change to the scripts or panel makes it
`post_hoc`. 12-13 wall times (runner): spread 187 s, today 120 s, run 240 s; `spread.log` and `today.log` were empty (0 bytes)
on 12-13. Afterwards the main session copies `/out/quality_lowvol_measured.json` and
`/out/quality_lowvol_results.txt` into `backend/scripts/` and this page is regenerated from the JSON.

## Audit result (12-13, Fable)

**`ok: true` — verdict CONFIRMED `null` (kind `None`). No HIGH defect; no defect moves a number in the arm table
or the verdict.**

Checks (the audit's words, shortened):

- The verdict follows the prereg rule line for line (`_label`, `quality_lowvol_study.py:888-909`). The JSON, the
  results header, `run.done` and `runs.jsonl` all say `null`. Block-1 and block-12 CIs also hold 0.
- Same code, same commit: script hashes equal the `triple`; the container copies equal commit `578e299e`; the
  run started 19:17:52 ET, after the 18:10 CST prereg commit. `runs.jsonl` has one line, kind `first`.
- Copied artefacts are byte-equal to `/out`. `feats.pkl` matches `panel.pkl`.
- Three seeded formations (2013-04-30, 2016-11-30, 2023-08-31) rebuilt from scratch: same G set, GP/A, sigma,
  holdings (215 / 255 / 280 names) and gross period returns to 6 dp. A full `qlv` re-run reproduces net CAGR and
  alpha.
- No GP/A look-ahead (0 rows filed after the formation); sigma uses only bars up to the formation; returns start
  the session after the fill (`check_no_leak`).
- All 104 delisted `qlv` holdings take their return to the last bar. The OTC sensitivity matching the main bound is
  real: no arm ever held one of the 288 switched chains when it ended.
- Random and tier baskets come from the same universe and month. SPY and the equal-weight arms recompute; `ew_w`
  correlates 0.93 with IWB and 0.96 with RSP. Net minus gross alpha is about 0.08 pp/yr.
- Every number in the results text is in the JSON (750 lines checked).

Defects:

1. **MEDIUM — today's list uses a fake GP/A for three names.** `quality_lowvol_data.py:1358` (`fetch_v1_annual`)
   copies v1 `gross_profit` with no E2 check into `today_list` (`quality_lowvol_study.py:1582`). HCA, FDX and SBUX
   have gross profit = revenue and no cost line (GP/A 1.245, 0.957, 1.335); vX has no GP for them, so the backtest
   leaves them out. Fix: return revenues and cost of revenue from `fetch_v1_annual`, run `QD.gross_profit_of` on
   them, treat gp = revenue with no cost line as None, rebuild `today.json`. Verdict does not move.
2. **LOW — the max-drawdown column mixes daily and monthly.** `quality_lowvol_study.py:938` computes daily only on
   `full`; `:1745` evaluates SPY with no daily curve. The prereg promises a daily `max_dd_pct` for every split.
   Fix: give SPY a daily curve from `bench['SPY']`, and compute a daily curve per split or label the split column
   monthly.
3. **LOW, HIS call — vX rows with gross profit equal to revenues pass E2.** `quality_lowvol_data.py:128-145`:
   556 of 47,203 vX annual rows; 63 of 45,118 `qlv` holding-months (0.14%). Too small to move a number. Changing
   it changes the prereg: needs an amendment and his word.
4. **LOW — the runner's report was not verbatim in two places** (SPY Sharpe row and a garbled HD line in the
   pasted log tail). The files themselves are right; this page reads the JSON, not the report.

Not done by the audit: no git, Mongo or api-1 access; no env or keys printed; repo suites not run (no code changed).

## History — the 12-12 refusal record (kept as written)

**Status: SUPERSEDED by the amended prereg — a re-run is pending. Still no numbers to report.** Ajay picked
"Use first-filed" (option (b) below, plus a revenues − cost check of gross profit). The prereg now carries
"Amendment 2026-12-12, before any outcome"; the first-filed swap has run and the as-filed audit re-ran with
`vx_later` 0 for Assets and gross profit. The `spread`, `today` and `run` stages have not been re-run, so no
outcome exists yet. 12-13: the swap was fixed after a critic pass (only a fact filed on or before the vX filing date
can replace a value) and re-run; the as-filed audit again shows `vx_later` 0 for Assets and gross profit (prereg
amendment, "Panel facts after the swap"). Everything below is the 12-12 record of the refused run, kept as written (its "not edited"
line about the prereg was true on 12-12).

**12-12 status: NOT RUN — REFUSED AT THE RUN GATE. No numbers to report.**

The pre-registration is `docs/research/quality_lowvol_2026_12_11_prereg.md` (commit `0515b1a2c330`) and is not
edited. The artifact this page was meant to copy from, `backend/scripts/quality_lowvol_measured.json`, **does not
exist**: the `run` stage stopped at `run_gate` before `run_study`, so no return, vol, Sharpe, drawdown, alpha, CI,
basket percentile or OOS value was ever computed. Every number below is read from the stage files on disk in
`/Users/ajay/clinet-test/data/quality_lowvol_2026-12-11/` (file and key named beside it) or quoted from the
12-12 audit, attributed. None is from memory.

### Verdict

**No verdict — the run was refused before any outcome was computed. Rule followed: prereg "Stops before the run"
— "any `vx_later` row in the as-filed audit (a restated value would be a look-ahead)" → no run, report;
`asfiled.json` `vx_later_examples` holds 3 rows (`assets.vx_later` = 3).**

The audit confirms the refusal was correct and that the 3 rows are real look-ahead, not a matching bug — but tiny.
Whether to tolerate them is **HIS call** and needs a new prereg commit made before any outcome is seen (below).

### The run

| field | value | source |
|---|---|---|
| run attempted (ET) | 2026-12-12 04:23:01 → exit 04:24:22 | `run.start` 1797067381; scratch `runwait.out` 1797067462 |
| result | `REFUSED: run's prerequisites — as-filed audit has 3 vx_later rows` | `run.log` (the one reason) |
| head (worktree) | `0515b1a2` — scripts in the container md5-equal to it | `git log`; audit check 7 |
| prereg commit passed | not logged (the REFUSED line does not print it) | audit defect 3 |
| `runs.jsonl` | absent — a refused run writes no line; the next run is `first`, not `post_hoc` | audit check 8 |
| `quality_lowvol_measured.json` / results txt | absent | — |

### The as-filed audit that stopped it (`asfiled.json`)

| key | Assets | GrossProfit |
|---|---|---|
| `ciks` / `sampled` / `stopped` | 150 / 150 / null | — |
| `rows` | 1544 | 1392 |
| `unchanged_eq` | 1321 | 777 |
| `unchanged_neq` | 2 | 11 |
| `vx_first` | 212 | 131 |
| **`vx_later`** | **3** | 0 |
| `vx_neither` | 1 | 0 |
| `no_sec_fact` | 5 | 473 |
| `derived_not_checked` | — | 0 |

`vx_later_examples` (`cik`, `name`, `concept`, `end`, `filed`):

| CIK | name | concept | period end | first filed |
|---|---|---|---|---|
| 0000049754 | Dine Brands Global, Inc. | Assets | 2016-12-31 | 2017-03-01 |
| 0000049754 | Dine Brands Global, Inc. | Assets | 2018-12-31 | 2019-02-21 |
| 0001050825 | STEELCASE INC | Assets | 2015-02-27 | 2015-04-16 |

Size of each (from the audit's sec.gov probe `scratchpad/qlv/audit4/p1_vxlater.py`, not from a stage file):
DIN 2016 first-filed $2,278,583,000 vs vX $2,278,600,000 (first filed 2019-02-21); DIN 2018 $1,774,680,000 vs
$1,774,700,000 (first filed 2021-03-02); SCS $1,721.8M vs $1,719.6M (first filed 2015-06-26). Relative: DIN
7.5e-6 and 1.1e-5 (later 10-Ks rounded to $100k), SCS 1.28e-3 (a restatement). The audit reads none as big
enough to move a GP/A rank visibly. The gate's equality is `_eq` in `quality_lowvol_study.py`: 1e-9 relative —
no size tolerance.

Other gate checks were clear (audit check 5): `today.json` `as_of` 2026-12-11 with 25 `top` rows (`today.done`
`rows` 25); panel ends on as_of; `suspect_gate` passed; `--prereg-commit` was non-empty.

### Per-arm table — NOT COMPUTED

The pre-registered table (`ARMS` `qlv`, `q`, `lv`, `lv_g`, `lvw`, plus `ew_w` and SPY × {full, is, oos, recent} × {gross, net}). Every
cell is empty because the run never started; the key each would have come from is named.

| arm | `cagr_pct` | `vol_pct` | `sharpe` | `max_dd_pct` | `alpha_pct` [`alpha_ci_pct`] | `beats_p95_plain` / `beats_p95_tier` | net alpha `oos` |
|---|---|---|---|---|---|---|---|
| `qlv` (primary) | not computed | not computed | not computed | not computed | not computed | not computed | not computed |
| `lv` (LV alone, W) | not computed | not computed | not computed | not computed | not computed | not computed | not computed |
| `lv_g` (combo's LV leg, G) | not computed | not computed | not computed | not computed | not computed | not computed | not computed |
| `q` (Q alone) | not computed | not computed | not computed | not computed | not computed | not computed | not computed |
| `lvw` (3-yr weekly LV) | not computed | not computed | not computed | not computed | not computed | not computed | not computed |
| `ew_w` (EW universe) | not computed | not computed | not computed | not computed | — | — | — |
| SPY | not computed | not computed | not computed | not computed | — | — | — |

### Sensitivities — NOT COMPUTED

None ran: `sensitivity.otc_other_treatment`, `sensitivity.share_suspects_kept`,
`sensitivity.dvol_floor_min_dollar_vol` ($20M floor), block 1 / 12 CIs, `delist = "zero"` bound, survivors-only
gap, 2× cost stress, `gap="neutral"`.

### Data treatments fixed before the run — each HIS call to flip (prereg HIS CALL 24)

| treatment | constant | default | flipping it means |
|---|---|---|---|
| OTC handoff = delisting | `OTC_HANDOFF_AS_DELIST` | True | other side is `sensitivity.otc_other_treatment` |
| Share-count suspect exclusion (E10) | `EXCLUDE_SHARE_SUSPECT`, `SHARE_SUSPECT_MIN_TURNOVER` | True, 1e-4 | False also needs a code change to `suspect_gate` (it refuses every run otherwise) |
| Name-mismatch exclusion (E11) | `EXCLUDE_NAME_MISMATCH` | True | no sensitivity; `run_gate` refuses a mismatched W primary chain |
| MNST | `MNST_PRINT` | no special case | none — no rule for one name |
| Dollar-volume floor | `FLOOR_DVOL` vs `SENS_DVOL_FLOOR` | $5M carries the run | $20M shown as a sensitivity only |
| GP/A outliers | `GPA_TOP_N` | printed, capped nowhere (HRC) | none |

Any flip = a new prereg commit and a re-run (labelled per "Re-runs").

### HIS CALL — how to unblock (from the audit, defect 2; none chosen here)

- **(a)** a size floor on `vx_later` (the audit's example: relative diff ≤ 1e-3, or reported rounding). SCS at
  1.28e-3 would still trip a 1e-3 floor.
- **(b)** replace vX Assets with the SEC first-filed value wherever a restatement exists.
- **(c)** keep the hard stop — the study stays unrun.

Each needs a new prereg commit, made before any outcome is seen, with this audit's history written into it (the
`first` / `post_hoc` label alone will not show the gate changed after the audit).

### Audit result (12-12, Fable critic)

**`ok: true` — the refusal is confirmed; there is no verdict to check.** Scripts match commit `0515b1a2c330`;
`git diff` vs it is empty for `backend/scripts` and `docs/research`. Checks 1–7 (verdict rule, monthly-return
recompute, SPY/EW sanity, return look-ahead, delistings, baskets, txt vs json) could not run: no artifact.

Defects:

1. **MEDIUM — a third of gross-profit rows were never checked for look-ahead.** `quality_lowvol_data.py:136`
   marks every vX gross-profit value `src='tag'`, including companies that file no SEC GrossProfit fact (PFE,
   MRK). So `gross_profit.no_sec_fact` = 473 of `rows` 1392 land as `no_sec_fact`, not `derived_not_checked`,
   and "GP `vx_later` = 0" covers only the rest. Fix: check those rows against SEC Revenues − CostOfRevenue in
   `audit_rows`, or print the coverage as a stop-line beside `vx_later`. Must be settled before any run.
2. **HIS CALL (not a defect)** — the `vx_later` gate has no size tolerance (options above).
3. **LOW** — the REFUSED line does not print `--prereg-commit`; fix: print `a.prereg_commit` in it.

### What this study can NOT say

- **Anything about quality + low-vol returns.** No arm, no alpha, no CI, no basket test, no OOS — not "null",
  not "lead", not "edge". Nothing may reach a board or a tab.
- Whether vX fundamentals are clean beyond the 150-CIK sample, nor (defect 1) for the 473 GP rows with no SEC
  fact.
- Whether the 3 restated rows would move any result — the audit's read is "not visibly", but that is a size
  argument, not a measurement.

### Re-run (after his pick and a new prereg commit; outside RTH; the throwaway `qlv-study` container only)

```bash
docker exec -d -w /app qlv-study sh -c 'python -u /tmp/qlv/quality_lowvol_study.py --stage asfiled --out /out > /out/asfiled.log 2>&1'
docker exec -d -w /app qlv-study sh -c 'python -u /tmp/qlv/quality_lowvol_study.py --stage run --out /out --prereg-commit <new-hash> --json /out/quality_lowvol_measured.json --results /out/quality_lowvol_results.txt > /out/run.log 2>&1'
```

The `asfiled` stage re-runs only if the gate or the audit code changes. Afterwards the main session copies
`/out/quality_lowvol_measured.json` → `backend/scripts/quality_lowvol_measured.json` and this page is rewritten
from it.
