# 🇸🇪 Qullamaggie study — RESULTS (2026-12-13, round 4: re-frozen run on the basis fix)

**Status: MEASURED (re-frozen after a bug fix, post-hoc). Breakouts `TOO_SMALL` · EPs `NULL`. Neither is an edge.**

The pre-registration is `docs/research/qullamaggie_2026_12_13_prereg.md` (§14 is the post-hoc amendment, ending with
the RE-FREEZE line). Every value on this page is read by key from the study container's
`/out/qullamaggie_measured.json` (md5 `41eb9ce01e232ec65af9ea00d6c29f1a`; `study` = `qullamaggie_2026_12_13`,
`run_date` = 2026-12-13, `window` = 2021-07-01 → 2026-12-11, `frozen_sha12` = `57fc7a91bfce`) and its
`/out/results.json` (`extra`, `basis`). **The json is not in the repo:** `backend/scripts/qullamaggie_measured.json`
is absent, so the tab reads NOT MEASURED — pending his word.

## Verdict

**Breakouts `TOO_SMALL` (prereg §8: weeks 9 < `S.MIN_CLUSTERS` (20); n 10 < `EX.MIN_BUCKET_N` (30)) · EPs `NULL`
(prereg §8: no EDGE, LEAD or INVERTED rule met; failed clauses `delta_week_r`, `delta_week_pct`, `delta_symbol`,
`set_placebo`, `halves`, `no_loo_flip`, `minus_top5`, `pays`).**

- EPs lose after costs: **−0.57R a trade (CI −0.68 to −0.45)**, **−2.57% (CI −3.08 to −2.04)**, and they do
  **worse than matched entries with the same rules: Δ −1.52% net (by week −2.12 to −0.93)**.
- Breakouts: too few events to say anything. It is not "breakouts fail".
- Nothing here changes a board, a gate or an alert.

## The cells

CIs are week-clustered bootstraps (prereg §8); the Δ CI is the family-wide one (`qulla_study_stats.family_ci_pct`).

| family | word | n (of candidates) | weeks · names | expectancy R net | expectancy % net | Δ % net vs matched (week CI) | win | stop-out |
|---|---|---|---|---|---|---|---|---|
| breakout (primary arm) | `TOO_SMALL` | 10 (24) | 9 · 10 | no CI (too small) | no CI (too small) | no CI (too small) | 40.0% | 90.0% |
| EP | `NULL` | 5370 (23281) | 285 · 2705 | **−0.568 [−0.679, −0.453]** | **−2.572 [−3.080, −2.037]** | **−1.520 [−2.117, −0.925]** | 13.2% | 89.3% |

EP, more (`families.ep`, `extra.ep`): median −5.36% · median hold 0 sessions · longest losing run 53 · $ per $100
risked −56.84 · before-costs R −0.245 (costs are not why it loses) · thin-risk share 0.050 · gone 0.001.
Breakout point estimates (−0.347R, −2.331%) are not a result: no CI, `TOO_SMALL`.

**Δ R is not served** (`qulla_tab.DELTA_R_NOT_SERVED`, his call — R has no floor). The results file keeps it:
EP Δ R +0.081, week CI [−2.231, +1.307], name CI [−2.249, +1.267] — it straddles 0 and says nothing; on % net the
events are below their matched entries.

Skips (`families.ep.skips`): no_big_volume 8404 · no_break 5360 · no_opening_range 2707 · stop_wide 773 ·
scale_mismatch 400 · no_risk 224 · no_gap 22 · no_minutes 18 · adv_unknown 3. Breakout: extended 9 · stop_wide 4 ·
no_break 1.

Basis test (§14, `results.json` `basis`): EP events as-is 14180 · rescaled 362 · refused 400; placebos 15802 · 152 ·
153; controls 5211 · 5 · 18; frozen fail-volume rows 8277 · 14 · 30 (the 14 on the printed basis: ERJ, KTRA, LAWS,
SESN, WISA — as §14 lists). Breakout: nothing rescaled or refused.

Twins carry no word (`twins`, 25 rows) and replications are information only: R1_base_report `opposite`,
R2_stonks `opposite` (`replications[].read`). Their numbers are in `/out/qullamaggie_results.txt`, not ranked here.

## What it can NOT say

- **Breakouts:** nothing. Nine weeks, ten trades; no CI was drawn.
- **Δ in R:** his call (R has no floor). The tab serves every Δ line in % net only or not at all.
- **Look-ahead in the basis test:** the RTH high and low come after the fill. It only decides whether a row is kept
  (events refused 400 of 14942 basis reads), but it is same-day look-ahead — his call.
- **No catalyst test, no earnings skip:** see Limits. The EP here is a gap + volume + opening-range rule, not his
  news read.
- **It is post-hoc:** the code changed after numbers were seen (history below). The words did not change.
- His results are self-reported; nothing here tests his own account.

## Limits (`limits`, verbatim)

- No point-in-time catalyst: the EP has no news test.
- No earnings skip: there are no point-in-time earnings dates.
- QQQ stands in for his NASDAQ.
- 1-minute bars can be missing for delisted names (a STOP above the missing-share line).
- His results are self-reported.
- Published 2021-01; published price/volume signals lose about half out of sample (McLean & Pontiff).
- P-B is conditioned on the name's own event.
- R1: base.report's 0.75 x ADR trend-line break is not published as code; ours is a close above the base high.

## History (freeze and re-freeze)

| round | what | freeze sha12 | words |
|---|---|---|---|
| 1 | first frozen run; audit failed (scale defect 1 HIGH, 4, 5) | `903c7afdb7f7` (`/out/run1/`) | `TOO_SMALL` · `NULL` |
| 2 | close-based basis guard; numbers seen, then found biased (refused 2876 EP rows) | `e9d9b1e4413b` (`/out/run2/`) | `TOO_SMALL` · `NULL` |
| 3 | open/high/low basis fix; analyze refused (exit 3, freeze mismatch) — by design | — | — |
| 4 | **RE-FREEZE 2026-12-13 after a bug fix; numbers had been seen (round 1); words expected unchanged; post-hoc** (prereg §14) | **`57fc7a91bfce`** | `TOO_SMALL` · `NULL` |

Round 4 re-hashed two frozen files (the rest are byte-identical): `backend/scripts/qullamaggie_study.py`
`e96fd908…` → `e846d21d…`, `docs/research/qullamaggie_2026_12_13_prereg.md` `571c10ba…` → `bd2f9178…`. The frozen
inputs were byte-identical before and after the freeze and the run (md5 `features.json` `bd367f9d…`, `precount.md`
`3b77b8e1…`, `ep_events.json` `506aba7a…`, `minute_a.json` `7d1b10fe…`); the cache held 71024 files before and
after (no fetch). The round-3 audit's unfrozen probe printed the same numbers as this frozen run.

Round-3 audit defects: 1 (Δ R served as "R" in the halves / best-trades lines, MEDIUM) fixed — those lines now read
`Δ R: his call — not served`; 4 (prereg wording on where refusals are counted, LOW) fixed. 2 (basis look-ahead) and
3 (decimals) stay his call.

## The run

| field | value |
|---|---|
| stages | freeze rc 0 · analyze rc 0 (852 s) · render rc 0 (`/out/stages4.txt`) |
| container | `qulla-study` (throwaway; `/tmp/qulla` md5-synced to the worktree); never the api container |
| basis tolerance | `SCALE_TOL_PCT` = `drop10_tab.PREV_CLOSE_TOL_PCT` = 1.0% |
| scripts | `backend/scripts/qullamaggie_study.py`, `backend/scripts/qulla_study_sim.py`, `backend/scripts/qulla_study_stats.py` |
| tests | `backend/tests/test_qullamaggie_delta_lines_2026_12_13.py` (new), `test_qullamaggie_basis_ohl_2026_12_13.py`, `test_qullamaggie_scale_fix_2026_12_13.py`, `test_qullamaggie_study_2026_12_13.py` and the 5 `test_qulla_*` files: 333 passed. Frontend: 6 Qullamaggie files, 80 passed; tsc clean. |

Re-run (outside 09:30–16:00 ET, from `backend/` in the study container, cached data only):

```bash
for s in analyze render; do python -m scripts.qullamaggie_study $s --out /out || break; done
```

## HIS CALL

- Whether `backend/scripts/qullamaggie_measured.json` ships (the tab then reads breakouts `TOO_SMALL` · EPs `NULL`).
- Look-ahead in the basis test: whole-session high / low (now) or up to the entry bar.
- Δ in R: grade Δ on % net, or keep thin-risk rows out of the R means.
- Decimals: one decimal for win / stop-out only, or for every % on the tab.
