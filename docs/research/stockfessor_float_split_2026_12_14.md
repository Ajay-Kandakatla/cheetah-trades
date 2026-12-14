# 🎓 Stock Fessor — the study's trades split by the float on file (2026-12-14)

Spec: `sf_float` rev 2 §1.5 / §3.6 (WP-D). Script: `backend/scripts/stockfessor_float_split.py`. Tests:
`backend/tests/test_stockfessor_float_split.py`. Paper only; nothing here pushes, trades, seats or writes Mongo.

## The ask (Ajay 2026-12-14, verbatim)

> "stockfessor has one more rule to chceck if its a low float stock did we add that"

Answered: it was only a shown check (card row ✓/✗, never a gate); asked whether to make float under the cap
(`SFR.SF_FLOAT_MAX`, his S3 `uxs0K5urmoc [3:40] "float under 20 million"`) a hard filter that also governs the 🎓 tag.

> "Yes make it hard filter please"

**No verdict — the filter is his rule.** It ships on his word, not on this split.

## What the split is

- The 114 primary arm-A trades (and the 40 arm-N trades) of the frozen study run (`docs/research/stockfessor_2026_12_13_prereg.md`,
  rendered 2026-12-14), exit rule `s3_partials`, each put in a bucket by the `shares_cache` row of its symbol AS READ
  2026-12-14: under the cap / at or over the cap / unknown.
- Two bucket rules (`RULES`, append only):
  - `float_only_over` — the live filter's rule: a Yahoo FLOAT figure decides both ways; shares outstanding only proves
    "under" (shares out at or over the cap = unknown); float larger than shares out (suspect) = unknown; no row = unknown.
  - `shares_out_counts` — rev 1 / the critic's: shares outstanding counts as the float when no float is on file.
- under − over on arm A with a symbol-cluster bootstrap 95% CI (seed 20261214, 5000 draws) and a label-shuffle placebo
  (seed 1, 5000 draws) — the critic's seeds and draws.
- Net = the study script's own costs.

## What the split is NOT

- **NOT point-in-time.** The float is the figure on file on the read date, not the float on the trade date — lookahead
  in the float. The study itself never applied the float (there is no float history by date).
- **90 of 124 cache rows are older than 7 days** at the read and are used anyway.
- Not the real-cost read: the audited real-cost read of the same 114 arm-A trades is −0.24%/trade (CI [−1.15, +0.70]).
- "unknown" here is mostly old names with no cache row today — not the live unknown rate.
- Not a matched comparison, not a test of the filter on the live tab, and not a result for or against it: both CIs
  straddle 0 and both placebo p are far above 0.05.

## The printout (worktree venv, 2026-12-14, filed as printed)

### rule `float_only_over`

NOT point-in-time — the float is the figure on file on the read date (lookahead in the float). A sensitivity, no verdict.

| arm | bucket (float on file) | n | symbols | mean net | median | stop rate | win rate |
|---|---|---|---|---|---|---|---|
| A | all | 114 | 105 | +0.05% | -0.26% | 0.12 | 0.46 |
| A | under | 64 | 56 | +0.04% | -0.18% | 0.16 | 0.48 |
| A | over | 31 | 30 | +0.93% | +0.09% | 0.00 | 0.52 |
| A | unknown | 19 | 19 | -1.35% | -0.51% | 0.21 | 0.32 |
| N | all | 40 | 36 | -2.07% | -2.56% | 0.25 | 0.30 |
| N | under | 26 | 23 | -1.52% | -0.96% | 0.31 | 0.42 |
| N | over | 4 | 4 | -4.25% | -3.47% | 0.00 | 0.00 |
| N | unknown | 10 | 9 | -2.61% | -2.20% | 0.20 | 0.10 |

A under − over = -0.89%, 95% CI symbol-cluster [-3.08, +1.14], label-shuffle placebo p = 0.43 (5000 draws).
Rows older than 7 days at the read: 90 of 124.

### rule `shares_out_counts`

NOT point-in-time — the float is the figure on file on the read date (lookahead in the float). A sensitivity, no verdict.

| arm | bucket (float on file) | n | symbols | mean net | median | stop rate | win rate |
|---|---|---|---|---|---|---|---|
| A | all | 114 | 105 | +0.05% | -0.26% | 0.12 | 0.46 |
| A | under | 64 | 56 | +0.04% | -0.18% | 0.16 | 0.48 |
| A | over | 33 | 32 | +1.08% | +0.13% | 0.00 | 0.55 |
| A | unknown | 17 | 17 | -1.91% | -0.83% | 0.24 | 0.24 |
| N | all | 40 | 36 | -2.07% | -2.56% | 0.25 | 0.30 |
| N | under | 26 | 23 | -1.52% | -0.96% | 0.31 | 0.42 |
| N | over | 4 | 4 | -4.25% | -3.47% | 0.00 | 0.00 |
| N | unknown | 10 | 9 | -2.61% | -2.20% | 0.20 | 0.10 |

A under − over = -1.04%, 95% CI symbol-cluster [-3.08, +0.99], label-shuffle placebo p = 0.35 (5000 draws).
Rows older than 7 days at the read: 90 of 124.

## Re-run

```bash
backend/.venv/bin/python backend/scripts/stockfessor_float_split.py
```

Options: `--rule float_only_over|shares_out_counts` (repeatable; default both), `--draws N`, `--ttl-days N` (default 7 =
the `shares_cache` TTL), `--arms PATH`, `--cache PATH`, `--out PATH` (nothing is written without it). Pure json +
stdlib + `chart_maps.stockfessor.rules`; no Mongo, no network, no container needed.

## Where the inputs came from

| file | sha256 | source |
|---|---|---|
| `backend/tests/fixtures/stockfessor/float_split_arms_primary_2026_12_14.json` | `8871aa1e998b1efbcf12567ebededebde30d330117b7e3d7b68981601359adf4` | byte copy of the critic's `arms_primary.json`: the variant-less `s3_partials` rows of arms A and N from the study's `outcomes.json` |
| `backend/tests/fixtures/stockfessor/float_split_cache_rows_2026_12_14.json` | `3f3360084c7653d79c1b396ca8299ff8c739e7f9d454ead1e93361668272896b` | byte copy of the critic's `cache_rows.json`: the `shares_cache` rows of the study's symbols, read 2026-12-14 |
| study `outcomes.json` (session scratchpad `sf_study_out/`) | `3fa32b5f742468ad6c4e21744c5aceffd211ee757d4661d4b3a15d9ae8731570` | the frozen study's outcomes stage, 2026-12-14 |

The test pins both fixture sha256s and every n / mean / median / stop / win above (two decimals).
