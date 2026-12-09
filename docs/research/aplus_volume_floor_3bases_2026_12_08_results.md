# A+ volume floor / 3 bases — results (2026-12-09)

Phase-2 doc. The prereg (`aplus_volume_floor_3bases_2026_12_08.md`) is frozen (freeze sha a77bcfd3…) and must stay byte-equal to the frozen copy. This file holds the results report the script printed and the final audit, which lists the reporting defects still owed.

## Script report (verbatim)

# aplus_volume_floor_3bases_2026_12_08 — results

Research only. Not advice. Paper only.

- Under your 11-15 definition a 3rd base broke 0 times in 15 sessions (1763 name-days); 0 of the 90 stamped A+ rang on one — too few to measure.
- A+ in regular hours: 98 rings. A bottom-fifth volume floor would remove about 16 — too few to measure. Tables only.
- Regrade ≠ the stored grade on 4 units of 5m|aplus|rth: out of every rate. Stored-grade twin (entry / outcome only): kept 81 filled, stop-out 0.37; removed 16 filled, stop-out 0.5.
- Armed 🧠 in regular hours, floor v60 ≥ the H1 bottom-fifth cut: NULL. Same sign before and after 11-11 — a sign check across the 11-11 rule change (which names count as armed changed that day), not an out-of-sample test. The alerts it keeps still lose after costs.
- Trigger ≥ $1 only: kept 108 / removed 37 alerts; gap after costs 0.622R (both sides measurable: False).
- Pays after costs (kept trades' date interval above 0): False.
- Regrade ≠ the stored grade on 4 units of 5m|potential|rth|armed: out of every rate. Stored-grade twin (entry / outcome only): kept 172 filled, stop-out 0.453; removed 51 filled, stop-out 0.529.

## Base (every unit, per trade taken; if you risk $100 a trade, R × $100)

| cell | alerts | trades | stop-out | win15 | R gross | R net |
|---|---|---|---|---|---|---|
| 1m|aplus|ah | 20 | 11 | 0.636 | 0.421 | -0.566 | -1.88 |
| 1m|aplus|rth | 37 | 34 | 0.559 | 0.459 | -0.26 | -2.13 |
| 1m|potential|ah|armed | 45 | 28 | 0.393 | 0.477 | -0.161 | -1.22 |
| 1m|potential|ah|building | 67 | 23 | 0.391 | 0.194 | -0.192 | -1.35 |
| 1m|potential|pre|armed | 27 | 15 | 0.533 | 0.333 | -0.286 | -1.55 |
| 1m|potential|pre|building | 48 | 29 | 0.552 | 0.208 | -0.387 | -2.07 |
| 1m|potential|rth|armed | 59 | 45 | 0.667 | 0.475 | -0.401 | -2.9 |
| 1m|potential|rth|building | 136 | 118 | 0.525 | 0.36 | -0.116 | -2.02 |
| 5m|aplus|ah | 49 | 23 | 0.391 | 0.286 | -0.0733 | -0.98 |
| 5m|aplus|rth | 98 | 93 | 0.409 | 0.367 | 0.0347 | -1.25 |
| 5m|potential|ah|armed | 154 | 68 | 0.382 | 0.24 | -0.116 | -1.1 |
| 5m|potential|ah|building | 126 | 59 | 0.407 | 0.19 | -0.0869 | -1.09 |
| 5m|potential|pre|armed | 67 | 41 | 0.488 | 0.328 | -0.231 | -1.35 |
| 5m|potential|pre|building | 94 | 61 | 0.475 | 0.266 | -0.236 | -1.59 |
| 5m|potential|rth|armed | 297 | 220 | 0.473 | 0.283 | -0.0589 | -1.55 |
| 5m|potential|rth|building | 343 | 256 | 0.477 | 0.21 | -0.0572 | -1.51 |

## 5m|potential|rth|armed — v60 floors

| floor | cut | removed | kept | trades removed / kept | stop-outs removed | gap net | interval | both sides |
|---|---|---|---|---|---|---|---|---|
| h1_q20 | 1.71e+05 | 70 | 227 | 50 / 170 | 26 | 0.728 | [-0.0028472169642215655, 1.6856254840054326] | True |
|  ↳ defer: of 70 removed, 21 would have rung later (median wait 55 min, 0% vs the trigger); 49 never — NOT graded | | | | | | | | |
| h1_q20_all | 1.14e+05 | 53 | 244 | 37 / 183 | 18 | -0.0887 | None | False |
|  ↳ the matched placebo has little power here (free units 145) | | | | | | | | |
|  ↳ defer: of 53 removed, 21 would have rung later (median wait 45 min, -1.2% vs the trigger); 32 never — NOT graded | | | | | | | | |
| h1_q40 | 4.47e+05 | 135 | 162 | 105 / 115 | 53 | 1.05 | [0.4922350269908729, 1.7367282070715269] | True |
|  ↳ defer: of 135 removed, 31 would have rung later (median wait 90 min, 6.09% vs the trigger); 104 never — NOT graded | | | | | | | | |
| k11_hour | 1e+06 | 178 | 119 | 138 / 82 | 72 | 0.965 | [0.3854055571636979, 1.5943313108929] | True |
|  ↳ defer: of 178 removed, 22 would have rung later (median wait 52.5 min, 6.88% vs the trigger); 156 never — NOT graded | | | | | | | | |
| strat_q20 | per clock | 61 | 236 | 43 / 177 | 19 | 0.709 | [-0.10060722789842141, 1.8151779357542432] | True |
| win_min (H2 only) | 5.99e+04 | 25 | 176 | 18 / 132 | — | -0.00525 | None | — |
| win_q20 (H2 only) | 1.9e+05 | 54 | 147 | 37 / 113 | — | 0.764 | None | — |

## 5m|aplus|rth — v60 floors

| floor | cut | removed | kept | trades removed / kept | stop-outs removed | gap net | interval | both sides |
|---|---|---|---|---|---|---|---|---|
| h1_q20 | 2.27e+05 | 16 | 82 | 16 / 77 | 8 | 0.526 | None | False |
|  ↳ the matched placebo has little power here (free units 30) | | | | | | | | |
|  ↳ defer: of 16 removed, 5 would have rung later (median wait 45 min, 3.33% vs the trigger); 11 never — NOT graded | | | | | | | | |
| h1_q40 | 5.6e+05 | 41 | 57 | 39 / 54 | 18 | 0.614 | [-0.06663333307881746, 1.4036695312902452] | True |
|  ↳ the matched placebo has little power here (free units 46) | | | | | | | | |
|  ↳ defer: of 41 removed, 13 would have rung later (median wait 20 min, 2.68% vs the trigger); 28 never — NOT graded | | | | | | | | |
| k11_hour | 1e+06 | 58 | 40 | 54 / 39 | 25 | 0.743 | [0.15257495759367767, 1.3987460536280114] | True |
|  ↳ defer: of 58 removed, 14 would have rung later (median wait 35 min, 9.87% vs the trigger); 44 never — NOT graded | | | | | | | | |
| strat_q20 | per clock | 21 | 77 | 20 / 73 | 10 | 0.218 | None | False |
|  ↳ the matched placebo has little power here (free units 33) | | | | | | | | |
| win_min (H2 only) | 1.94e+05 | 9 | 56 | 9 / 53 | — | 0.407 | None | — |
| win_q20 (H2 only) | 3.75e+05 | 21 | 44 | 19 / 43 | — | 0.434 | None | — |

## Limits

- Q-A on A+ is declared TOO_SMALL before any outcome (102 RTH rings; the H1 bottom-fifth v60 cut removes 16 < EX.MIN_BUCKET_N 30).
- Q-B is declared TOO_SMALL before any outcome (0 third bases broke in 15 sessions under the 11-15 definition).
- The cost line is a typed estimate (0.1% [GC.DIVERGENCE_COST_BPS 0.001] + $0.01 a share [GC.DIVERGENCE_SLIP_USD] each side).
- H1 / H2 are sign checks across the 11-11 rule change (which names count as armed changed that day), not an out-of-sample test.
- The defer block is facts only: whether the setup was still armed at the later bar is unknown; it is NOT graded.
- Not unseen data: earlier studies read these outcomes; every word is provisional.
- Floats are the card's frozen floats.
- Matched bars and base breaks read bars after the ring and are built in `results` only, after the freeze.
- The optional structure block (K3 dry ratio at the ring) was NOT built in this run.

## His call

- Build a floor at all; on which measure and cut (design §7.1).
- Where it bites: A+, 🧠 or both; the push or the card too (§7.2).
- The A+ floor: too few rings to judge (§7.19).
- Hold or drop a 🧠 under the floor (§7.20).
- One minimum or one per clock stratum (§7.21).
- The 3-base definition and the warning's form (§7.6, §7.7).
- A sealed forward read — the only route to an EDGE word (§7.11).

## Final audit (verbatim)

# volbase final audit (critic) — 2026-12-09

ok: true. No defect changes a verdict. Seven reporting or process defects are listed below; fix them in the phase-2 doc.

## Verified
- Hash binding holds. All 7 lines of freeze.sha256 re-hash equal: the 3 scripts, design, prereg, cohort, features. The docs prereg equals frozen/prereg.md. outcomes.json carries freeze_sha a77bcfd3…, which matches.
- File order: features.json 00:27:13 CST, then freeze 00:28:15, then outcomes.json 00:29:10, then report 00:31:27.
- Counts reconcile with the prereg after the regrade exclusion:
  - armed 301 → 297: removed 71→70, kept 230→227.
  - A+ 102 → 98: removed 16, kept 82.
  - The cuts equal the prereg: 170,672.83 and 227,484.64.
- Recomputed by hand from cohort + features + outcomes (critic3/hand.py, names.py), all equal to the artefact:
  - armed base: 297 alerts, 220 trades, stop-out 0.473, R net -1.554.
  - armed h1_q20 gap net: 0.728 (kept -1.388, removed -2.116).
  - A+ h1_q20: removed / kept 16 / 82, trades 16 / 77, gap net 0.526.
  - Every floor's removed / kept counts equal the artefact.
- Costs are applied. Row AIOK, by hand: (0.001×(16.29+16.42)+0.02)/2.29 = 0.0230R; R_gross 0.0568 − 0.0230 = R_net 0.0338, as stored.
- Every word recomputes from the stored blocks through VS.word (m=1): armed NULL, A+ TOO_SMALL (both_sides False), Q-B TOO_SMALL (declared). rerun_equal is true.
- Intervals:
  - date bootstrap: armed [-0.003, 1.686]
  - symbol bootstrap: armed [-0.177, 1.874]
  - random removal (date×stratum): failed, beat 0.772
  - shuffle: p_net 0.236
  - LOO: no flip
  - H1 / H2 net signs: +0.499 / +0.837
- Q-B agrees with the stamps: engine vs stamp 101/101. Stamped live 5m A+ by card {0:74, 1:14, 2:2}, so 0 rang on a 3rd base. Snapshot breaks by ordinal {1:132, 2:9}.
- Tests: 108 passed.

## Defects
1. MEDIUM (process). Outcomes were computed and a full results report rendered before the final freeze:
   - critic2/work/outcomes.json 00:18:47, report.md 00:19:10.
   - Then volbase_features.py (00:24:39) and the study script (00:24:48) were edited, the prereg regenerated (00:28:10) and re-frozen (00:28:15).
   - The change was the regrade fill-price compare at VF.FILL_PX_DP: A+ regrade-outs 6→4, armed 7→4. The CI moved the conservative way: [0.051, 1.528] → [-0.003, 1.686].
   - All three words are the same before and after.
   - Fix: the prereg's "no outcome read" line must disclose the pre-freeze run.
2. MEDIUM. Most of the after-cost gap is cost line, not price action. The report prints net only.
   - armed h1_q20: gross gap 0.075 [-0.26, 0.40] vs net 0.728.
   - Removed trades have tighter stops: median risk 2.64% vs 4.77%. Cost per trade 2.00R vs 1.35R.
   - k11_hour: gross 0.213 vs net 0.965.
   - Fix: print gap_gross beside gap_net.
3. MEDIUM. Two placebos sit in the artefact but not in report.md:
   - Matched bars: the same floor on ordinary bars (same names, same clock) gives a 2.77R gap, bigger than at the rings (unit−bar -2.05, CI [-7.40, 0.75]). The separation is not specific to the setup.
   - Family shuffle over 20 measures: p_any = 1.0.
   - Fix: print both.
4. LOW. report.md names no winners. The artefact names only non-🚫 winners (by design): armed h1_q20 has 8 removed, 5 named. The phase-2 doc owes the names (list below).
5. LOW / owner's call. Two secondary floors pass every EDGE check at m=1: armed h1_q40 (p 0.03) and k11_hour (p 0.013). By design they carry no word. Corrected for 7 floors (α 0.007), both fail. The report says nothing about this.
6. LOW. The "Same sign" sentence is about the net gap only. The gross gap flips: H1 -0.113, H2 +0.163.
7. LOW / his call. Two snapshots had a 3rd base forming that never broke. This bears on "already formed 3 bases".

## For Ajay
**Q-A volume floor (shares in the hour before the ring):**
- **Armed 🧠: NULL.** Kept alerts still lose: -1.39R after costs, -0.31R on triggers ≥ $1.
- **A+: TOO_SMALL** (98 rings).
- Nearly all of the apparent gain is trading costs on tight stops. Normal bars show the same gap.

Candidate floors, each with the +15% winners it would remove (F = 🚫 Fidelity):

| cell | floor | removed alerts | kept R after costs | winners removed / kept | winners removed by name |
|---|---|---|---|---|---|
| armed 🧠 | 171k bottom fifth | 70 | -1.39 | 8 / 76 | CRIS, OXBR, RAYA(F)×2, RMSG(F), TANH×3 |
| armed 🧠 | 447k (40%) | 135 | -1.05 | 27 / 57 | AARD AIMD BNAI CABO CRIS FFR FGL GP MEGL MKDW MRM(F)×2 OXBR PMAX PMI RAIN RAYA(F)×2 RETO(F) RMSG(F)×2 TANH×3 TGHL VIVK VIVO |
| armed 🧠 | 1M (K11) | 178 | -0.95 | 40 / 44 | see artefact |
| A+ | 227k bottom fifth | 16 | -1.16 | 4 / 32 | CABO, DOGZ(F), FFR, NIXX |
| A+ | 560k (40%) | 41 | -0.99 | 14 / 22 | — |
| A+ | 1M (K11) | 58 | -0.82 | 18 / 18 | — |

**Q-B 3 bases: TOO_SMALL.**
- A 3rd base broke 0 times in 15 sessions (1,763 name-days).
- 0 of the 90 stamped A+ rang on one.
- 2 snapshots had a 3rd base forming.
