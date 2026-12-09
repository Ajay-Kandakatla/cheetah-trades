# Order-book (NBBO) edge study — results (2026-12-09)

Ajay asked on 2026-12-08: "can you check wit oder book data if we have any edge to preditct potential stocks" / "for next day with open orders or something..." / "Unless the orders are in 1000's I am not seeing an edge". This is outside Gajjala's playbook (🔴). It is a measurement only: nothing reaches a board, alert, gate or push.

Data: Massive level-1 NBBO only (/v3/quotes). We hold no history of the IBKR depth book, so resting walls, icebergs and auction imbalance are UNTESTABLE. Sizes are in round lots on our key (units probe, CHGA 2026-12-08). Prereg: book_lean_edge_2026_12_08_prereg.md (sha in measured.json). Artefact: backend/scripts/book_lean_edge_measured.json. Re-run: backend/scripts/book_lean_edge_study.py.

## Verdicts (computed by the frozen rule)

| question | word | cells |
|---|---|---|
| Q4 | **NULL** | Q4-AH: NULL, Q4-PM: NULL |
| Q5 | **NULL** | Q5-AH: NULL, Q5-PM: NULL |
| Q2 | **NULL** | Q2-L: NULL, Q2-S: NULL |
| Q1 | **NULL** | — |

| cell | word | before effect | before CI | shuffle p | contrib top | contrib bottom | contrib share | dates | after effect | after CI | top arm net R / unit | top arm gross R / fill | top arm fill rate | top arm stop-out | bottom arm net R / unit | placebo |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Q4-AH | NULL | 0.6715 | [-4.5291, 5.4216] | 0.734633 | 552 | 600 | 0.9673 | 39 | -0.0854 | [-0.2704, 0.0782] | -0.3429 | -0.0653 | 0.3248 | 0.4689 | -0.2579 | unpowered |
| Q4-PM | NULL | -0.9811 | [-3.4775, 1.2903] | 0.342829 | 531 | 589 | 0.9556 | 39 | 0.1647 | [-0.0303, 0.3991] | -0.2678 | -0.1145 | 0.3409 | 0.5138 | -0.3978 | unpowered |
| Q5-AH | NULL | -6.6124 | [-12.7896, -1.8043] | 0.005997 | 471 | 554 | 0.8506 | 39 | 0.0308 | [-0.1515, 0.2044] | -0.2587 | -0.0153 | 0.2473 | 0.4483 | -0.2706 | unpowered |
| Q5-PM | NULL | -0.2737 | [-3.8031, 2.8795] | 0.84008 | 440 | 611 | 0.8282 | 38 | 0.0209 | [-0.0963, 0.1434] | -0.2269 | -0.034 | 0.2659 | 0.4786 | -0.28 | unpowered |
| Q2-L | NULL | 0.0234 | [-0.0933, 0.1217] | 0.589205 | 272 | 268 | 0.6986 | 39 | -1.0194 | [-4.3306, 2.4117] | -4.1983 | -0.4802 | 0.6838 | 0.4946 | -3.2944 | unpowered |
| Q2-S | NULL | -0.0002 | [-0.1361, 0.1074] | 0.999 | 152 | 188 | 0.4468 | 37 | -1.6171 | [-6.033, 1.9903] | -4.5706 | -0.242 | 0.6316 | 0.5104 | -2.346 | unpowered |


Q4 = does the after-hours / pre-market book lean predict the next-day run beyond AH/PM return and RVOL. Q5 = does resting best-bid size in the thousands mark a break (the boundary test at 1,000 shares shows no break in either window). Q2 = book lean / size in the minutes before an A+ trigger or potential. Q1 = RTH lean → next mid move.

## Audit notes and deviations (final critic, verbatim)

Headline: All 7 prior defects are fixed and the four NULL verdicts reproduce from the raw files. Four low items remain; none changes a word.

- LOW — Q2 strata differ from the frozen prereg. Prereg §3.7 strata table: Q2-L = date × kind × alert.rang. Code: /Users/ajay/clinet-test/.wt-bookedge/backend/scripts/book_lean_edge_lib.py:715-717 always starts from the price bucket, and book_lean_edge_study.py:1203 stores [date, kind, rang, price_bucket]. Not listed in prereg §1 or A11. My re-read under the table strata: Q2-L before +0.0163 (337/346 contributing) vs stored +0.0234 (272/268); after −0.35 vs −1.02; Q2-S before −0.057 (226/300) vs −0.0002 (152/188). I computed no CI for these; by rough SE none is near the family bar. Fix: name it as a deviation in the results doc (do not edit the sha-ed prereg) and print the table-strata read beside.
- LOW (latent) — Q2 and Q1 resume still skip failed rows. book_lean_edge_study.py:747 and :785 build `done` from every written row; only the Q4/placebo path (:684) filters `_retryable`. Demo: a pull_q2.jsonl holding one status-http row → `stage_pull_q2` made 0 pull calls, rc 0. No effect on this run: all 3,387 Q2 windows and 480 Q1 windows are ok. Fix: the same `_retryable` filter on both.
- LOW — verify's independent re-read skips the size cells (book_lean_edge_study.py:1523, INDEPENDENT_CELLS). Demo: a mutant where Q5 reads `ask_sz_med` under the label `bid_sz_med` → `independent_check` returns no mismatches. I covered the gap by hand: all six cells × both sides re-read from the JSONL with my own code match on units, labelled, contributing, dates and effect (12/12). Fix: add Q5-AH, Q5-PM, Q2-S using `RS.quantile_bins` for the price halves.
- LOW — reason label hides the one near miss. Prereg §3.7 word 8 lists `family_fail`; book_lean_edge_lib.py:1077-1079 emits only `no_separation_before`. Q5-AH's own CI is clear of zero on the negative side ([−12.79, −1.80]) and it fails only the family bar (p 0.005997 = 11 of 2,000 worlds; the bar needs ≤ 7), yet its reasons read the same as Q4-AH's. NULL is the right word by the rule. Fix: say it in the results doc; a code change now is a post-freeze edit and would need disclosing.

## His call
- Is the Q5-AH near miss worth a forward test? A bigger best bid after hours came with a LOWER next-day high (before costs −6.6 [−12.8, −1.8]). It failed only the family bar: raw p 0.006, bar ≤ 0.0035.
- Record the IBKR book at the close / pre-market for a forward test. This is the only route to the deeper "open orders" question.
