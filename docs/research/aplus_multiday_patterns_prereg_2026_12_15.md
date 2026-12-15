# PREREG: A+ / 🎓 multi-day patterns, frozen trend list (2026-12-15)

Written 2026-12-14, about 23:50 ET, by the debate moderator. The rules were picked from IN-SAMPLE (IS) rows only, and no OOS outcome was read. This file is frozen. Any edit after `prereg.sha256` is written makes the backtest refuse (spec §9).

- **Ask (Ajay, verbatim):** "find patterns in our A+winners of gajjalas and stockfessor for multiday … come up with a trend list I can use.. IN the logic. Lets back test that logic There must be something I am missing.."
- **Research only.** No app gate, rule or threshold changes. A rule that passes here goes to his call. It does not go live.

## 0. Inputs and personas

- **Data:** `data/features.csv`, which is the engine output of `backend/scripts/aplus_multiday_patterns.py`. `data/descriptive.md` holds the IS tables.
- **Debaters (5):** minervini (SEPA), qulla (Qullamägi / Bonde EP), smallcap (low-float momentum), vpa (Coulling / Wyckoff), quant (skeptic).
  - Spec §9 also lists P-GG and P-SR. Neither ran as a separate persona. Their lenses were covered: sub-$1, reverse split and AH rings by smallcap / quant, and GG's +25% by vpa.
- **IS gate check (spec §9), computed by the moderator, IS rows only:**
  - Script: `backend/scripts/aplus_multiday_prereg_gate_is.py`.
  - Output: `scratchpad/apluspat/debate/prereg_gate_is.txt`, reproduced in §6.
  - Run: `python3 -I backend/scripts/aplus_multiday_prereg_gate_is.py data/features.csv`, seed 20261215, 4,000 date-cluster draws.
- **Debater scripts (IS, stdlib):** in `backend/scripts/`:
  - `aplus_multiday_debate_minervini_is.py`, `aplus_multiday_debate_minervini_r2_is.py`
  - `aplus_multiday_debate_kq_crossexam.py`
  - `aplus_multiday_debate_smallcap_is.py`
  - `aplus_multiday_debate_skeptic_is.py`
  - `aplus_multiday_quant_recut.py`
  - The vpa checks are in `scratchpad/apluspat/vpa/` and are throwaway.

## 1. Split, cohorts, cost model, scoring set (common to every rule)

**OOS split.** This is the spec §10.1 split. It was computed by the engine and written to the manifest before any outcome was read.

| cohort | IS | OOS |
|---|---|---|
| G | 2026-10-19 → 11-24, 27 sessions, 105 units | 2026-11-25 → 12-14, 13 sessions, 60 units |
| S | 2026-01-05 → 08-11, 62 sessions, 75 units | 2026-08-20 → 12-07, 30 sessions, 39 units |

- G OOS units from 12-10 on sit under the live GG $0.50 floor (c6450bee).
- S OOS is fresh for the features but not for the base rate, because the SF aggregate arm-A verdict has already been read.

**Entries.**
- **G:** Gajjala's 🚩 A+ trigger, the stored ledger fill (`fill_px`) and the card stop (`stop_px`).
- **S:** the 🎓 arm-A day-2 entry (`setup.read` entry, `entry_px_raw`) and the SF 8% stop.
- No rule changes an entry price. Every rule is a FILTER on the existing entry.

**Labels.** Stored labels only: W = the high after the alert reached at least +15% over the trigger (`win30`, `RUNNERS_SEAT_APLUS_PCT`). Labels are never ranked. Win rate is printed only next to expectancy, the median and the stop rate.

**Cost model.** House formula, per side: `c_p = SF_COST_BPS + SF_SLIP_USD / p`, i.e. 0.001 + $0.01 / price.
- Charged on AS-TRADED (raw) prices at both entry and exit.
- If a split falls inside the hold, use the raw entry and the raw exit with the split factor.
- Print the before-costs number in brackets. Report sub-$1 trades in their own row as well as pooled.

**Outcome columns** (spec O7, already in features.csv):
- `net_a`: (a) GG same-session exit (G only; not carried for S).
- `net_b`: (b) D close.
- `net_c`: (c) D+1 close.
- `net_d`: (d) D+5 close, no stop.
- `stop_same`: stop touched in-session.

**Scoring set.** Decided now.
- PRIMARY = scale-clean rows only (see the definition below). The all-rows read is printed as a robustness row and carries no word.
- **Scale-clean definition:**
  - `split_unchecked` is false, AND
  - 0.5 ≤ `base_px` / `close_d1` ≤ 3.0, AND
  - for S only: 0.5 ≤ `raw_over_cache` ≤ 2.0.
  - IS count: G 81 of 105, S 57 of 75. Rows that fail are dropped by rule and counted, never fixed by eye.
- **Always-printed sub-rows** (they get no word):
  - G rings with `t_bucket` = `a_le0945` vs later (KQ, the AH / pre-open look-ahead).
  - Units with `fill_px` / `base_px` > 1.10 (smallcap).
  - Units already at least +15% over the trigger at t* (`px_t` ≥ 1.15 × `base_px`). For these, W is mechanical. Win rate is printed with and without them; net is unaffected.

**Point-in-time.** Every rule feature is known at the entry minute:
- `gap_pct`, `chg_at_t` and `px_t` come from `minute_features()`, using only bars that END at or before t*. All 105 IS G t* fall at or after 09:45 ET, and all S at or after 09:41 ET (checked by vpa and quant).
- `clv_d1` comes from the D−1 daily bar, dated by its UTC date.
- `net_*` values are outcomes and are never used as features.

## 2. Placebos, statistics, success criterion, family-wise correction (stated BEFORE any OOS read)

**Placebos:**
- **P-rand (all filter rules).** For each OOS date, draw the same number of trades as the rule took from that date's BASE trades. 1,000 worlds, seed 20261215. This answers: does the filter beat taking fewer trades at random?
- **P-twin (G filter rules).** Each rule trade's C1 point-in-time scanner twin, entered at the same minute, with the transplanted stop `e_c × (1 − r_fill)` (spec §10.2).
  - Also printed: the same cut applied to the C1 twins' own features. In IS this showed no lift (quant / KQ).
- **S.** P-rand only. S-ctrl has no minute features, so there is no S twin placebo. This is owed (§8).
- **Carry rules (7, 8).** The same paired difference on the cohort's control: C1 twins for G, S-ctrl daily rows for S where `net_b` / `net_c` exist; otherwise "none" is printed.

**Statistics.** Per rule and split:
- n trades and n dates; mean and median net after costs (with before-costs); stop_same rate; win rate.
- mean − BASE, mean − P-rand (rank in 1,000 worlds), mean − P-twin.
- Date-cluster AND symbol-cluster 95% bootstrap CIs (`scripts.doji_sweep_study.ci_from_boot` / `p_from_boot`, 10,000 draws, seed 20261215).

**Success criterion, filter rules 1–6.** OOS, scoring set. EDGE requires ALL of:
1. ≥ 30 OOS trades and ≥ 8 OOS dates. Otherwise the word is TOO SMALL, and nothing else is read as evidence.
2. The rule's own OOS mean net after costs is > 0 with the date-cluster 95% CI excluding 0, AND the median net is > 0. The median is required because the IS S means are carried by fat tails (VCIG, AKAN).
3. OOS mean − P-rand has a date-cluster CI > 0, and its Holm-adjusted p is < 0.05.
4. For G, also OOS mean − P-twin > 0.

"Loses less than BASE" is NOT an edge (the SF lesson). The other words follow spec §10.4:
- NOT SHOWN: CI spans 0 and n ≥ 30.
- NULL: the point estimate is within ±0.25 × the BASE SD of 0 and the CI spans 0.
- INVERTED: CI < 0.
- TOO SMALL: as in criterion 1.

**Success criterion, carry rules 7–8.** "Carrying pays" requires all of:
- OOS mean of the paired (net_c − net_b) > 0 with date-cluster CI excluding 0;
- the median > 0;
- Holm p < 0.05;
- the result survives dropping the top 2 symbols;
- n ≥ 30.

The prediction, made now, is that carrying does NOT pay. In IS, G mean (net_c − net_b) is −7.15 and the median −5.39 (n 80).

**Family-wise correction.** Holm across all 8 rules (one primary p-value each, the OOS family), at ALPHA 0.05. Secondary exits and sub-rows are printed with no word.

**Look count (for the deflation note).** About 200 looks, and this is an estimate:
- about 108 IS descriptive cells (44 G features + 38 S features + about 26 stratum cells);
- about 60 distinct debate cuts across 5 personas × 2 rounds;
- 28 gate-check cells (§6).

At 95%, about 10 false "CI excludes 0" results are expected by chance.

**Power warning, stated now.** Expected OOS passing units:
- in-play rules: about 13–17 G and about 9 S;
- rule 1: about 20 G;
- rule 2: about 30 G, with the post-12-10 rows already floored.

Every filter rule is likely to read TOO SMALL OOS. TOO SMALL is not a refutation. The honest bar is the full-year universe or about 60+ passing units. Only rules 2, 7 and 8 have a chance of ≥ 30 OOS trades.

## 3. Spec §9 gate status, and the one deviation

Spec §9 sets two bars:
- each rule needs ≥ 30 IS trades AND an IS date-cluster CI of (rule − BASE) after costs that excludes 0;
- cuts must be IS quartile / tercile points or house constants.

Only rules 1 and 2 meet both bars (see §6).

The debate's main finding, "in play at the trigger", fails the ≥ 30 IS trades bar in every version (G 22–37 trades, S 10–23). Its cuts (gap 5, chg 10) are debate-placed: 5 ≈ the G IS T2 of 5.30, and 10 is a published small-cap pillar. Neither is a house constant.

**Deviation, recorded here:** rules 3–6 are frozen anyway, because Ajay asked to back-test the logic the debate produced. Each one prints the tag `§9 gate waived` beside its word. A waived rule that passes OOS reads "EDGE (§9 gate waived; needs the year universe before any build)". Rules 7–8 are exit comparisons, not filters, so the §9 filter gate does not apply to them.

## 4. FROZEN TREND LIST (8 rules)

Feature names are the `features.csv` columns. "Scale-clean" is the scoring set defined in §1.

### Rule 1, G-LIQ1: A+ only when the as-traded price at the trigger is ≥ $1.00 (§9 gate PASS)

- **Filters:** G. BASE = `G_aplus`.
- **Definition:** `px_t` ≥ 1.00. `px_t` is the AS-TRADED last price at t* from the 1-min bars, never `close_d1` or `price_band_ge1`, which are adjusted for later splits. $1 is a house constant (the exchange listing line).
- **Entry / stop:** GG A+ fill and card stop.
- **Primary exit:** (a) `net_a`. **Secondary exit:** (c) `net_c`.
- **IS (scale-clean):** n 32, 20 dates, mean +0.01, median +0.56, stop 66%. BASE −2.54. Diff +2.55, date CI [+1.02, +4.29].
- **IS (all rows):** n 34, mean +0.39, diff +4.26 [+2.43, +6.15].
- **Backed by:** qulla (KQ-F2), minervini (MV-F2, price leg), smallcap (SC-2), vpa (liquidity note), quant (sub-$1 cost warning).
- **Strongest objection (qulla / smallcap):** part of the lift IS the cost model. The fixed $0.01 slip per share is several % on a 40-cent name. So this may be "sub-$1 is uneconomic to trade" rather than a selection edge. The before-costs number must be read beside it. The IS W rate by price band is flat (null), so the effect is in loss size and stop rate. Also, the OOS G rows from 12-10 are already above $0.50.

### Rule 2, G-LIQ050: A+ only when `px_t` ≥ $0.50, the live GG floor (§9 gate PASS; RE-TEST of a live gate, not new)

- **Filters:** G. BASE = `G_aplus`. Avoid form: `G_aplus AND NOT (px_t < 0.50)`.
- **Definition:** `px_t` ≥ 0.50 (house `SCAN_MIN_PRICE`).
- **Primary exit:** (a) `net_a`. **Secondary exit:** none.
- **IS (scale-clean):** n 46, 21 dates, mean −0.61, median +0.03, stop 67%. BASE −2.54. Diff +1.93 [+0.96, +3.01].
- **Backed by:** smallcap (SC-2a), qulla (the $0.50–$1 band read).
- **Strongest objection (smallcap):** it duplicates the live floor (c6450bee), so it must not be credited as a finding. OOS rows from 12-10 are already floored, which shrinks the complement. Even its passing slice is break-even in IS, not positive.

### Rule 3, G-INPLAY: in play at the trigger, gap ≥ +5% AND up ≥ +10% at t* (§9 gate WAIVED)

- **Filters:** G. BASE = `G_aplus`.
- **Definition:** `gap_pct` ≥ 5.0 AND `chg_at_t` ≥ 10.0.
  - `gap_pct` = first RTH 1-min open on D / D−1 as-traded close − 1, in %.
  - `chg_at_t` = price at t* / the same prior close − 1, in %.
- **Primary exit:** (a) `net_a`, same session. **Secondary exit:** (c) `net_c`, to show the overnight carry.
- **IS (scale-clean):** n 22, 14 dates, mean +0.62, median +1.28, stop 45%. BASE −2.54. Diff +3.16, date CI [−0.19, +5.89]. FAILS n ≥ 30 and the CI.
- **IS (all rows):** n 26, diff +3.60 [+0.28, +6.33].
- **IS net_c under the cut:** −13.41.
- **Backed by:** all five. It is the primary rule for minervini (MV-F1), qulla (KQ-F1) and vpa (VPA-F1), and the sensitivity arm for smallcap (SC-1) and quant (F1). It is ONE concept and is counted once: `gap_pct`, `chg_at_t`, `pm_high_pct` and `pm_vol_x` were merged.
- **Strongest objections:**
  - quant: it is a RE-TEST of the 11-11 '+25% at the ring' watch item, not a discovery. The lift is partly volatility / stop width: inside the cut, all 15 G winners had wide stops, and the tight-stop cell was 0 W of 9.
  - minervini: it is fragile. Dropping SAIQ, NXXT and ZIP leaves a mean of −4.27.
  - qulla: the gain sits in the pre-09:45 bucket.
- **Must never be quoted as "gap-ups run".** The stand-alone gap entry is a measured loser (hold_rules_k_l).

### Rule 4, G-INPLAY-LIQ: rule 3 AND `px_t` ≥ $1.00 (§9 gate WAIVED)

- **Filters:** G. BASE = `G_aplus`.
- **Definition:** `gap_pct` ≥ 5.0 AND `chg_at_t` ≥ 10.0 AND `px_t` ≥ 1.00.
- **Primary exit:** (a) `net_a`. **Secondary exit:** (c) `net_c`.
- **IS (scale-clean):** n 12, 10 dates, mean +0.92, median +3.74, stop 42%. Diff +3.46 [−1.85, +7.26].
- **IS (all rows):** n 13, median +3.79. This is the best IS cell of the debate.
- **Backed by:** qulla (KQ-F1 + F2 stacked, "the best IS cell"), minervini (MV-F2 without the dollar-volume leg).
- **Strongest objection (qulla / quant):** 13 trades, with NCPL 3 times. It was chosen after the data was seen and split from an n-29 cell, so it is the most overfit rule on the list. Expected OOS n is about 8, so TOO SMALL is near certain.

### Rule 5, S-INPLAY: the same in-play definition on the 🎓 day-2 entry (§9 gate WAIVED)

- **Filters:** S. BASE = `S_A`.
- **Definition:** `gap_pct` ≥ 5.0 AND `chg_at_t` ≥ 10.0 at the SF entry minute. Note that `sf_gain_at_entry` = `chg_at_t`, so it is not a second feature.
- **Entry / stop:** SF entry, SF 8% stop.
- **Primary exit:** (b) `net_b`, the D close. The SF walk (a) is not carried in features.csv. **Secondary exit:** (c) `net_c`.
- **IS (scale-clean):** n 10, mean +7.10, median +10.48. BASE −1.64. Diff +8.74 [−2.70, +20.49].
- **IS (all rows):** n 17, median +11.01, diff +11.43 [−0.11, +24.40].
- **Backed by:** all five (minervini MV-F1, qulla KQ-F1, vpa VPA-F1, smallcap SC-1 sensitivity, quant F1 sensitivity). This is the only concept that points the same way in both independent cohorts.
- **Strongest objection (quant / smallcap):**
  - the S fat tail lives in the thin or scale-suspect rows (MKDW, RPGL on adjusted cache bars; VCIG);
  - SF arm A overall is NO EDGE after costs (−0.24%/trade, n 114), so this can only re-rank inside it;
  - there is no S twin placebo.

### Rule 6, S-NOCLIMAX: day 1 did not close pinned at its high, AND D gapped up (§9 gate WAIVED)

- **Filters:** S. BASE = `S_A`.
- **Definition:** `clv_d1` ≤ 0.6 AND `gap_pct` > 0.
  - `clv_d1` = ((C − L) − (H − C)) / (H − L) of the D−1 daily bar, dated by UTC date, known at the D−1 close.
  - 0.6 sits between the IS medians (W 0.48, L 0.67) and equals the S IS median, 0.600.
- **Primary exit:** (b) `net_b`. **Secondary exit:** (c) `net_c`.
- **IS (scale-clean):** n 22, mean +2.35, median −1.23, stop 50%. Diff +3.98 [−0.72, +9.41].
- **IS (all rows):** n 30 on 30 symbols, median −0.08, diff +5.79 [−0.14, +12.66].
- **Backed by:** vpa (VPA-F2), smallcap (SC-3, stacked), quant (F3, clv_d1 is scale-invariant), minervini (R3 in round 1).
- **Strongest objection (minervini, round 2):** it is a shadow of rule 5. All 17 S in-play rows already have clv_d1 ≤ 0.6, and clv ≤ 0.6 rows OUTSIDE in-play have median −2.18. Its IS median is negative to break-even: at best a loss-reducer, not an edge. G inverts it, so it must never be applied to G.

### Rule 7, G-NOCARRY: does holding an A+ fill overnight pay? (exit comparison; the multi-day answer)

- **Filters:** none. BASE = every filled `G_aplus` unit in the scoring set.
- **Tested quantity:** paired (`net_c` − `net_b`) per unit, after costs.
- **Primary exit comparison:** (c) D+1 close vs (b) D close. **Secondary:** (d) `net_d` − `net_b`.
- **Report:** the same comparison inside rules 1 and 3 as sub-rows, with no word.
- **IS (all rows):** mean (net_c − net_b) −7.15, median −5.39, n 80. G net_c −9.81 [−14.4, −5.2]. Card stop touched by D+5 in 93% of units. G md_winner 40% vs C1 twins 46%.
- **Backed by:** all five (MV-F3, KQ-F3, VPA notes, SC notes, quant F2). The multi-day winner is the STOCK, not the position.
- **Strongest objection (quant):** this is a REPLICATION of aplus_eventual_success_multiday, hold_rules_k_l and multiday_runners. It is not a new finding, and it is listed only so the logic hard-codes the flat-by-close exit.

### Rule 8, S-NOCARRY: does holding the 🎓 day-2 entry overnight pay?

- **Filters:** none. BASE = every `S_A` unit in the scoring set.
- **Tested quantity:** paired (`net_c` − `net_b`). **Secondary:** `net_d` − `net_b`. Medians are required (criterion §2).
- **IS (all rows):** S net_c mean +9.41 but median −2.96 (30/75 positive). net_d median −5.32. Under the in-play cut, net_c mean +32.45 vs median +2.61, carried by VCIG (+497) and AKAN (+263, labelled L).
- **Backed by:** quant (F2), minervini (F3), qulla (KQ-F3).
- **Strongest objection (smallcap / qulla):** S means are a fat-tail lottery: a near-zero median with a huge right tail. A carry rule would need the year universe and a median above 0, which this cohort cannot supply.

## 5. REJECTED in debate (not tested; printing them as descriptive rows is allowed, with no word)

| candidate | proposed by | why it fell |
|---|---|---|
| Reverse split in the last 60 sessions (`has_rs_60`) | minervini R2, qulla KQ-3, smallcap R1, quant R2, vpa F3 (tag only) | Dies under the scale audit and the top-3 drop. S scale-clean n 7 has median −4.96. G drop-top-3 gives mean −5.02. All 17 G rows sit inside float ≤ 10M (already known). C1 twins with the flag show no lift (net_c −13.45). It rests on split-scale defects (UGRO, MKDW, RPGL, VCIG, AIIO, NXXT, VWAV, GMEX). Kept only as a descriptive tag. |
| `pm_high_pct` ≥ 25 (vpa VPA-2) | vpa | Duplicate of the in-play family: 31 of 37 rows also gapped. Counted once, inside rule 3. |
| `gap_pct` > 0 alone (vpa VPA-1) | vpa | Weaker. Inside the tradable set, G mean −0.00 (placebo 69). The +10 leg carries the effect. |
| `gap_pct` > 0 AND `chg_at_t` ≥ 10 (quant / smallcap PRIMARY) | quant F1, smallcap SC-1 | A fork of the same concept. One in-play definition is frozen to protect Holm, and 5/10 was primary or sensitivity for all five debaters. It is printed as a descriptive row only. IS G diff +1.75 [−0.74, +4.02], fails. |
| `chg_at_t` ≥ 25 (GG's own `SCAN_MIN_CHANGE_PCT`) | moderator check | A legal house cut and a re-test of the 11-11 watch item, but IS n 20–23 < 30. It is a fork of the in-play family. Printed descriptively. |
| `dist_hi50` ≤ −10 / −15, `dd_60`, `ema9_gt_21` = 0 (S "first leg / not extended") | qulla KQ-2, smallcap R3, vpa VPA-3, quant R3 | One concept counted four times (`dd_60` = `dist_hi50` to the digit). Negative medians behind positive means (−3.64, −5.34). The sign REVERSES on tradable rows (median −6.86, stop 74%). Scale-sensitive (adjusted highs). G inverts it. |
| `clv_d1` ≤ 0.6 stand-alone | minervini R3, quant F3 | Kept only in the merged form (rule 6), which is the only form with ≥ 30 IS trades. Stand-alone median −0.40. |
| Dollar volume ≥ $1M by t* (`dollar_vol_t`) | minervini MV-F2, smallcap SC-2b | Not legal under the §9 grammar: the house $1M (`SCAN_MIN_VOLUME`) is SHARES, not dollars, and the moderator will not substitute a quantile after the fact. It is owed as HIS CALL (§8). |
| Wide card stop (`r_pct`) | smallcap (noted, not proposed) | Overlaps the K1 / alt_formulas stop-width nulls, and confounds rule 3. |
| `float_m`, `halts_before`, `promo_add`, `rvol_d1`, VCP / `atr_ratio`, D−1 effort vs D result | various | Null in descriptive.md, or a known null (big_squeezes, lowfloat_rs_si, vol_dried, gg_like_calm). vpa showed the effort / result idea adds nothing beyond the gap. |
| Multi-day hold / 10–20-day MA trail | qulla (by school) | Known null (hold_rules_k_l, aplus_eventual_success_multiday). Not re-proposed; rules 7–8 test the carry instead. |
| `md_winner` as an outcome | (spec O8) | It counts touches, not fills, and ignores the stop that comes first. Never tradeable and never a headline. |

## 6. IS gate table (moderator, `aplus_multiday_prereg_gate_is.py`; IS rows only)

The outcome is `net_a` for G and `net_b` for S. Diff = rule mean − BASE mean, with a 95% date-cluster CI (4,000 draws). "Pass" means n ≥ 30 AND the CI lower bound > 0.

| cohort, rows | rule | n | mean | median | stop | diff [date CI] | §9 |
|---|---|---|---|---|---|---|---|
| G clean (BASE −2.54) | px ≥ 1 | 32 | +0.01 | +0.56 | 66% | +2.55 [+1.02, +4.29] | PASS |
| G clean | px ≥ 0.50 | 46 | −0.61 | +0.03 | 67% | +1.93 [+0.96, +3.01] | PASS |
| G clean | gap ≥ 5 & chg ≥ 10 | 22 | +0.62 | +1.28 | 45% | +3.16 [−0.19, +5.89] | fail |
| G clean | gap ≥ 5 & chg ≥ 10 & px ≥ 1 | 12 | +0.92 | +3.74 | 42% | +3.46 [−1.85, +7.26] | fail |
| G clean | gap > 0 & chg ≥ 10 | 32 | −1.14 | +0.34 | 56% | +1.40 [−0.61, +3.25] | fail |
| G clean | chg ≥ 25 (house) | 20 | +0.72 | +1.79 | 50% | +3.26 [+0.31, +6.05] | fail (n) |
| S clean (BASE −1.64) | gap ≥ 5 & chg ≥ 10 | 10 | +7.10 | +10.48 | 50% | +8.74 [−2.70, +20.49] | fail |
| S clean | gap > 0 & chg ≥ 10 | 16 | +4.44 | +3.29 | 50% | +6.08 [−1.17, +13.90] | fail |
| S clean | clv_d1 ≤ 0.6 & gap > 0 | 22 | +2.35 | −1.23 | 50% | +3.98 [−0.72, +9.41] | fail |
| S clean | clv_d1 ≤ 0.6 | 29 | +1.21 | −0.24 | 48% | +2.84 [−0.25, +6.60] | fail |

The all-rows reads are in `prereg_gate_is.txt`. No S rule passes §9 on any row set.

## 7. What the debate says Ajay may be missing (IS, to be confirmed or refuted by rules 1–8)

1. **The multi-day winner is the stock, not the position.**
   - On the +15% multi-day touch, the A+ does no better than a random scanner twin (G 40% vs C1 46%).
   - Holding past D loses in every cut (G D+1 −9.81% [−14.4, −5.2]).
   - Even the winners give it back: the median close/trigger is about 1.10 at D and about 0.83 by D+10, as relative volume collapses after D.
2. **Half of the A+ losses come from names that cannot be traded at size.**
   - Sub-$0.50 G: −9.30%/trade, 86% stopped.
   - Sub-$1: −6.95%.
   - Scale-broken rows: −8.52%.
3. **"Already in play at the trigger" is the only trait that points the same way in both cohorts.**
   - In G it turns a clear loser into roughly break-even; only in S is it positive, on 17 trades.
4. **Nothing on the 5-min tape before t* separates W from L.** The split happens after the trigger (chart 09).

## 8. OWED: candidates the data cannot test yet (no rule; his call / new work)

- **News / catalyst behind the gap.** The gap is only a proxy for a catalyst (qulla), and there is no news feature in features.csv.
- **L2 / resting liquidity / order book.** IBKR depth is live only from 11-29, with no history; see resting_liquidity_watch, OWED.
- **Bar-level VPA.**
  - Spread ÷ volume per bar, a stopping-volume flag and a no-supply-bar count do not exist in the engine (vpa).
  - The cross-session effort / result ratio (D gap ÷ D−1 rvol) is not built either.
- **S intraday read.** Charts 11 / 12 (S 5-min) are empty, so there is no S intraday read.
- **S-ctrl minute features.** Without them there is no S twin placebo for rules 5–6.
- **One as-traded prior-close source** for `gap_pct` / `chg_at_t` / `close_d1`. This is the engine fix for the SMX / NXXT / VWAV / GMEX split-scale defects. Until it lands, the scale audit only drops these rows.
- **Halt-through-stop fills** are not modelled below the stop price, so every G `net_a` is optimistic for the 17 halted IS rows.
- **Dollar-volume floor at t*** (≥ $1M), as a tradability arm. HIS CALL; it is not a house constant.
- **D+1 fresh re-entry.** The name stays on 👀 Watch, and any trade needs a new trigger with its own stop. This is a separate prereg, not a hold.
- **Resting +15% limit across D..D+5 against the card stop.** The only multi-day exit not yet killed. Check the alt_formulas_backtest_2026_11_25 design first.
- **Power.** Every filter rule needs the full-year universe (U base) or about 60+ passing units before a word means anything.
