# Quality + low-vol long-only study — RESULTS (2026-12-12)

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

## Verdict

**No verdict — the run was refused before any outcome was computed. Rule followed: prereg "Stops before the run"
— "any `vx_later` row in the as-filed audit (a restated value would be a look-ahead)" → no run, report;
`asfiled.json` `vx_later_examples` holds 3 rows (`assets.vx_later` = 3).**

The audit confirms the refusal was correct and that the 3 rows are real look-ahead, not a matching bug — but tiny.
Whether to tolerate them is **HIS call** and needs a new prereg commit made before any outcome is seen (below).

## The run

| field | value | source |
|---|---|---|
| run attempted (ET) | 2026-12-12 04:23:01 → exit 04:24:22 | `run.start` 1797067381; scratch `runwait.out` 1797067462 |
| result | `REFUSED: run's prerequisites — as-filed audit has 3 vx_later rows` | `run.log` (the one reason) |
| head (worktree) | `0515b1a2` — scripts in the container md5-equal to it | `git log`; audit check 7 |
| prereg commit passed | not logged (the REFUSED line does not print it) | audit defect 3 |
| `runs.jsonl` | absent — a refused run writes no line; the next run is `first`, not `post_hoc` | audit check 8 |
| `quality_lowvol_measured.json` / results txt | absent | — |

## The as-filed audit that stopped it (`asfiled.json`)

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

## Per-arm table — NOT COMPUTED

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

## Sensitivities — NOT COMPUTED

None ran: `sensitivity.otc_other_treatment`, `sensitivity.share_suspects_kept`,
`sensitivity.dvol_floor_min_dollar_vol` ($20M floor), block 1 / 12 CIs, `delist = "zero"` bound, survivors-only
gap, 2× cost stress, `gap="neutral"`.

## Data treatments fixed before the run — each HIS call to flip (prereg HIS CALL 24)

| treatment | constant | default | flipping it means |
|---|---|---|---|
| OTC handoff = delisting | `OTC_HANDOFF_AS_DELIST` | True | other side is `sensitivity.otc_other_treatment` |
| Share-count suspect exclusion (E10) | `EXCLUDE_SHARE_SUSPECT`, `SHARE_SUSPECT_MIN_TURNOVER` | True, 1e-4 | False also needs a code change to `suspect_gate` (it refuses every run otherwise) |
| Name-mismatch exclusion (E11) | `EXCLUDE_NAME_MISMATCH` | True | no sensitivity; `run_gate` refuses a mismatched W primary chain |
| MNST | `MNST_PRINT` | no special case | none — no rule for one name |
| Dollar-volume floor | `FLOOR_DVOL` vs `SENS_DVOL_FLOOR` | $5M carries the run | $20M shown as a sensitivity only |
| GP/A outliers | `GPA_TOP_N` | printed, capped nowhere (HRC) | none |

Any flip = a new prereg commit and a re-run (labelled per "Re-runs").

## HIS CALL — how to unblock (from the audit, defect 2; none chosen here)

- **(a)** a size floor on `vx_later` (the audit's example: relative diff ≤ 1e-3, or reported rounding). SCS at
  1.28e-3 would still trip a 1e-3 floor.
- **(b)** replace vX Assets with the SEC first-filed value wherever a restatement exists.
- **(c)** keep the hard stop — the study stays unrun.

Each needs a new prereg commit, made before any outcome is seen, with this audit's history written into it (the
`first` / `post_hoc` label alone will not show the gate changed after the audit).

## Audit result (12-12, Fable critic)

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

## What this study can NOT say

- **Anything about quality + low-vol returns.** No arm, no alpha, no CI, no basket test, no OOS — not "null",
  not "lead", not "edge". Nothing may reach a board or a tab.
- Whether vX fundamentals are clean beyond the 150-CIK sample, nor (defect 1) for the 473 GP rows with no SEC
  fact.
- Whether the 3 restated rows would move any result — the audit's read is "not visibly", but that is a size
  argument, not a measurement.

## Re-run (after his pick and a new prereg commit; outside RTH; the throwaway `qlv-study` container only)

```bash
docker exec -d -w /app qlv-study sh -c 'python -u /tmp/qlv/quality_lowvol_study.py --stage asfiled --out /out > /out/asfiled.log 2>&1'
docker exec -d -w /app qlv-study sh -c 'python -u /tmp/qlv/quality_lowvol_study.py --stage run --out /out --prereg-commit <new-hash> --json /out/quality_lowvol_measured.json --results /out/quality_lowvol_results.txt > /out/run.log 2>&1'
```

The `asfiled` stage re-runs only if the gate or the audit code changes. Afterwards the main session copies
`/out/quality_lowvol_measured.json` → `backend/scripts/quality_lowvol_measured.json` and this page is rewritten
from it.
