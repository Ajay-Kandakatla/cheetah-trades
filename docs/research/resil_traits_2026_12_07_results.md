# Resilience traits study - results (2026-12-07)

Study id `resil_traits_2026_12_07`. Research only: nothing is served, and no gate, alert, lane, sort or default changes. Facts only, not advice.

- Prereg: `docs/research/resil_traits_2026_12_07_prereg.md`, commit `8f52a86dca7dfe83aa603979095439e446f0aaa8` on branch `research/resilience-traits-2026-12-07`.
- Run: `analyse` with that commit as `--prereg-commit`, as-of 2026-12-07. It took 367.6 s; by file time it ran 21:36:17 to 21:42:26 ET.
- Cohort: `point_in_time_listed` (the dated type list worked). `cap_large` and every `sector:*` trait are `survivors_only`.

## 1. The question

Ajay, 2026-12-07: "What are the most resilient stocks in general during a sell off what patterns do you see that they are resilient?"

The brief asked five things:
1. Which traits, knowable on the session before a sell-off starts, separate names that held up from names that did not?
2. How much event contamination is there (one-day jumps, takeover pins, names that crashed just before the window)?
3. Does it hold out of sample, on earlier sell-offs?
4. Does holding up predict the advance after the low?
5. Is any of it sell-off-specific, or does it show in a non-sell-off placebo too?

After those: list today's names that carry any trait that measured real.

## 2. Method in short (full spec in the prereg)

- **Sell-offs.** SPY peak-to-trough legs of 10% or more (the primary tier), with a reversal filter. The 5% and 20% tiers are shown beside it as description only. Bars run from 2020-12-01. A name needs a full year of history before a window, so the first usable leg starts in 2022 (a 2021-09-02 leg at 5% was dropped as no_history). That gives 6 legs at 10%: five earlier legs (out of sample) and the open 2026-10-06 leg (in sample, and the one seen first).
- **Placebo.** 13 tiles of flat-or-rising SPY (SPY's change over each tile is at least 0), each 42 sessions (the median 10% leg length), cut outside every 5%-tier leg. The placebo is not "ordinary down days": its sessions average +0.19% for SPY, against -0.37% in sell-off sessions.
- **Traits.** Each is read on the session before the window starts. A = the trait's top tercile and B = the bottom tercile; for sectors, A = in the sector and B = the rest. The 11 price traits are `beta_low`, `sigma_low`, `cap_large`, `dvol_high`, `ret3m_high`, `ret6m_high`, `ret12m_high`, `rs_high`, `near_high`, `stage2` and `tt_pass`. There are 11 sectors. The three filed-cash traits were not run (`fund.status = not_run`) but keep their slots in the family.
- **Unit of evidence.** One session inside a window. The contrast per session is the house cell contrast, A minus B.
- **Columns.** All are in pp over a typical 45-session 10% sell-off (Lbar = 45).
  - `raw`: the plain return gap.
  - `adj`: the gap after each name's pre-window beta x SPY is taken out.
  - `matched`: `adj` compared inside beta x sigma cells.
  - `slope`: the intercept a_S of a weighted fit of the matched session contrast on SPY's session return, over sell-off sessions. It reads the gap on a flat SPY session.
  - `placebo`: the same intercept a_P, over placebo sessions.
  - `specific` = a_S - a_P. This is the verdict series.
  - `beta shift` = b_S - b_P. It is reported but never used in a verdict.
- **Intervals.** 95%, from a moving-block bootstrap inside each window with 2,000 draws.
- **Verdicts.**
  - `selloff_specific` needs all of: the specific interval excludes 0; the a_S interval excludes 0 with that sign; the out-of-sample interval excludes 0; the sign agrees in every year; the sign holds with any one leg left out; the family bound passes (p x 25 < 0.05); the clean interval excludes 0.
  - `general_trait` needs: a_S and a_P intervals both exclude 0 with one sign; the specific interval spans 0; out of sample, every year, one-leg-out and every placebo year agree in sign; the family bound on p_general passes; the clean interval excludes 0.
  - Anything else is `no_signal`.
- **After the low.** Counted 21 sessions from the confirmation day (the first day a reader could know the low was in), on confirmed legs only.

## 3. Results - every trait, 10% tier

6 sell-offs in 4 calendar years. The interval covers day-to-day variation inside those sell-offs. It does not cover sell-offs differing from one another.

| year | legs | leg sessions | tiles | tile sessions |
|---|---|---|---|---|
| 2022 | 3 | 140 | 0 | 0 |
| 2023 | 1 | 63 | 4 | 168 |
| 2024 | 0 | 0 | 3 | 126 |
| 2025 | 1 | 34 | 4 | 168 |
| 2026 | 1 | 33 | 2 | 84 |

The 10% legs:

| peak | trough | sessions | SPY | confirmed on | role |
|---|---|---|---|---|---|
| 2022-01-03 | 2022-03-08 | 44 | -12.87% | 2022-03-29 | earlier leg |
| 2022-03-29 | 2022-06-17 | 56 | -20.73% | 2022-07-28 | earlier leg |
| 2022-08-16 | 2022-10-12 | 40 | -17.02% | 2022-11-10 | earlier leg |
| 2023-07-31 | 2023-10-27 | 63 | -10.29% | 2023-11-20 | earlier leg |
| 2025-02-19 | 2025-04-08 | 34 | -19.00% | 2025-04-09 | earlier leg |
| 2026-10-06 | 2026-11-20 (low so far) | 33 | -11.46% | not confirmed (open) | in sample |

Sessions: 270 sell-off and 546 placebo. "n A / B" is the median number of labelled names per window. "unknown" is the median number of names per window with no value for the trait.

| trait | cohort | raw | adj | matched | slope (in sell-offs) | placebo | specific | beta shift | same sign | by year | n A / B | unknown | verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| beta_low | point_in_time_listed | +22.42 [+11.15, +27.76] | +2.00 [-4.36, +9.56] | -4.54 [-9.58, +2.24] | +2.39 [-2.40, +6.41] | +0.48 [-1.66, +2.59] | +1.91 [-3.44, +6.67] | 0.1445 | 5/6 | {2022: -0.3, 2023: 5.01, 2025: 7.4} | 826 / 825 | 0 | no_signal |
| sigma_low | point_in_time_listed | +21.16 [+10.28, +27.70] | +6.95 [+0.51, +14.19] | +7.35 [+0.59, +13.87] | +2.17 [-3.39, +8.72] | +2.38 [-0.62, +5.30] | -0.21 [-6.20, +7.28] | 0.0794 | 4/6 | {2022: -0.99, 2023: 5.96, 2025: 4.38} | 826 / 825 | 0 | no_signal |
| near_high | point_in_time_listed | +14.50 [+6.69, +19.42] | +5.97 [+0.25, +11.39] | +2.92 [-0.57, +6.21] | +3.22 [-0.40, +6.61] | +3.10 [+1.14, +5.61] | +0.12 [-4.42, +3.74] | 0.2515 | 4/6 | {2022: 3.05, 2023: 4.88, 2025: 2.25} | 826 / 825 | 0 | no_signal |
| sector:Energy | survivors_only | +14.16 [+3.41, +23.99] | +9.34 [-1.40, +21.24] | +10.22 [+0.09, +21.43] | +11.54 [+0.66, +21.63] | +0.10 [-5.00, +5.79] | +11.44 [-1.02, +22.70] | 0.4944 | 4/6 | {2022: 26.85, 2023: 15.71, 2025: -10.67} | 97 / 1793 | 543 | no_signal |
| sector:Utilities | survivors_only | +12.02 [+2.76, +17.65] | +0.16 [-5.68, +6.42] | -1.14 [-5.28, +3.32] | -0.63 [-4.70, +3.62] | +0.47 [-1.92, +2.92] | -1.09 [-5.83, +3.83] | 0.1254 | 3/6 | {2022: -1.82, 2023: -5.15, 2025: 6.58} | 57 / 1831 | 543 | no_signal |
| sector:Consumer Defensive | survivors_only | +11.56 [+3.06, +15.63] | +2.41 [-2.98, +6.58] | +2.03 [-3.00, +5.18] | +1.20 [-3.33, +4.40] | -0.77 [-2.61, +0.79] | +1.97 [-2.77, +5.62] | 0.0583 | 4/6 | {2022: 0.86, 2023: -1.63, 2025: 3.64} | 89 / 1799 | 543 | no_signal |
| sector:Technology | survivors_only | -11.15 [-14.94, -3.81] | -2.07 [-6.94, +2.66] | -0.46 [-4.15, +3.52] | -0.08 [-3.83, +3.87] | +3.23 [-0.44, +5.20] | -3.31 [-7.09, +2.30] | -0.0423 | 3/6 | {2022: -1.17, 2023: 2.76, 2025: 0.77} | 312 / 1578 | 543 | no_signal |
| cap_large | survivors_only | +7.24 [+3.74, +10.23] | +2.86 [+0.19, +6.64] | +0.61 [-1.35, +3.47] | +2.28 [+0.11, +4.69] | +2.39 [+0.34, +3.85] | -0.11 [-2.60, +3.31] | 0.2429 | 5/6 | {2022: 0.2, 2023: 2.43, 2025: 6.13} | 634 / 635 | 525 | no_signal |
| ret12m_high | point_in_time_listed | +6.02 [+0.69, +10.86] | +4.20 [-0.76, +8.61] | +3.54 [-0.69, +7.49] | +4.28 [-0.17, +8.31] | +2.81 [+0.53, +5.93] | +1.47 [-4.34, +6.06] | 0.1342 | 5/6 | {2022: 5.72, 2023: 3.72, 2025: 7.08} | 825 / 826 | 0 | no_signal |
| sector:Financial Services | survivors_only | +5.70 [+1.03, +9.17] | +3.48 [-0.57, +7.36] | +2.11 [-1.43, +5.20] | +1.31 [-2.02, +4.42] | -1.17 [-3.43, +0.75] | +2.48 [-1.41, +6.38] | -0.1599 | 5/6 | {2022: 1.07, 2023: 2.81, 2025: 2.29} | 258 / 1629 | 543 | no_signal |
| sector:Healthcare | survivors_only | -5.60 [-11.20, -1.20] | -5.62 [-11.28, -1.03] | -4.21 [-9.29, -0.20] | -4.58 [-9.73, +0.11] | -0.58 [-4.35, +2.75] | -4.01 [-10.19, +1.86] | 0.0245 | 4/6 | {2022: -5.86, 2023: -10.74, 2025: -4.61} | 275 / 1618 | 543 | no_signal |
| rs_high | point_in_time_listed | +4.60 [-0.63, +10.07] | +3.07 [-1.89, +8.08] | +2.73 [-1.68, +7.01] | +3.49 [-0.99, +7.67] | +3.08 [+0.82, +6.30] | +0.41 [-5.29, +5.09] | 0.219 | 5/6 | {2022: 4.59, 2023: 3.82, 2025: 2.89} | 825 / 826 | 0 | no_signal |
| ret6m_high | point_in_time_listed | +4.54 [-0.43, +10.04] | +2.93 [-1.62, +7.62] | +2.16 [-1.53, +5.99] | +3.05 [-0.57, +6.86] | +3.47 [+1.40, +6.43] | -0.42 [-5.36, +3.70] | 0.2417 | 5/6 | {2022: 3.26, 2023: 3.17, 2025: 0.86} | 825 / 826 | 0 | no_signal |
| dvol_high | point_in_time_listed | +3.44 [+1.59, +6.01] | +2.61 [+0.86, +5.42] | +1.05 [-0.49, +3.59] | +2.75 [+0.94, +4.91] | +2.12 [+0.51, +3.40] | +0.63 [-1.41, +3.38] | 0.1804 | 5/6 | {2022: 0.88, 2023: 3.75, 2025: 5.24} | 825 / 826 | 0 | no_signal |
| sector:Communication Services | survivors_only | -2.44 [-5.61, +2.27] | -2.70 [-5.57, +2.21] | -2.16 [-4.94, +2.61] | -1.43 [-4.63, +3.12] | -0.38 [-3.43, +0.95] | -1.05 [-4.17, +4.85] | 0.1705 | 3/6 | {2022: -5.05, 2023: 2.99, 2025: 0.99} | 76 / 1811 | 543 | no_signal |
| ret3m_high | point_in_time_listed | +2.09 [-2.31, +6.96] | +1.08 [-3.29, +5.93] | +1.06 [-2.32, +4.71] | +1.32 [-2.17, +5.11] | +2.39 [+0.51, +5.09] | -1.07 [-5.35, +2.96] | 0.2294 | 3/6 | {2022: 1.92, 2023: 4.62, 2025: -2.82} | 825 / 826 | 0 | no_signal |
| sector:Consumer Cyclical | survivors_only | -1.92 [-5.74, +3.46] | +0.15 [-3.90, +5.22] | -0.30 [-4.12, +4.46] | +0.15 [-3.77, +4.82] | -1.72 [-3.57, +0.74] | +1.87 [-2.92, +6.72] | -0.0104 | 2/6 | {2022: -1.48, 2023: 0.0, 2025: -2.52} | 244 / 1643 | 543 | no_signal |
| sector:Real Estate | survivors_only | +1.87 [-4.56, +5.08] | -3.41 [-8.55, +0.32] | -5.15 [-9.55, -2.27] | -4.56 [-8.66, -1.93] | -1.20 [-3.24, +1.27] | -3.36 [-8.36, -0.28] | 0.0785 | 4/6 | {2022: -6.05, 2023: -2.82, 2025: 0.31} | 137 / 1750 | 543 | no_signal |
| sector:Industrials | survivors_only | +1.61 [-0.67, +4.93] | +2.35 [-0.32, +5.33] | +1.52 [-0.53, +4.17] | +1.14 [-1.00, +4.05] | +0.62 [-0.67, +2.92] | +0.52 [-2.85, +3.40] | -0.1472 | 6/6 | {2022: 1.51, 2023: 0.75, 2025: 2.16} | 264 / 1625 | 543 | no_signal |
| stage2 | point_in_time_listed | +1.16 [-2.38, +4.53] | +0.02 [-3.59, +3.41] | -0.40 [-3.52, +2.74] | +1.00 [-2.10, +3.93] | +2.19 [+0.76, +4.48] | -1.19 [-5.22, +1.88] | 0.2612 | 4/6 | {2022: 1.01, 2023: 2.48, 2025: -0.31} | 439 / 2056 | 0 | no_signal |
| sector:Basic Materials | survivors_only | +0.63 [-3.41, +5.61] | +0.92 [-3.46, +5.75] | +0.61 [-3.39, +5.39] | +0.23 [-3.77, +4.97] | +0.36 [-1.94, +4.63] | -0.13 [-5.98, +4.79] | -0.0297 | 2/6 | {2022: 3.69, 2023: -0.4, 2025: 5.87} | 92 / 1796 | 543 | no_signal |
| tt_pass | point_in_time_listed | -0.48 [-4.47, +3.69] | -0.62 [-4.76, +3.40] | -0.21 [-3.87, +3.60] | +1.17 [-2.44, +4.65] | +2.71 [+0.95, +5.30] | -1.54 [-6.17, +2.10] | 0.2945 | 4/6 | {2022: 1.46, 2023: 2.47, 2025: 0.82} | 429 / 2073 | 0 | no_signal |

The three filed-cash traits (`net_cash_pos`, `fcf_pos`, `both_cash_pos`) were not measured; the `fund` stage was not run. They keep their 3 slots in the family of 25.

Source: `tables.json` `correction.traits` and `report_tables.md`. The 5% and 20% tiers carry no verdict (description only).

### What the table says, read against the attack on the null

These readings come from the attack-null check. The scratch script, `verify/attack_null.py`, recomputes them with the study's own pooling.

- **Much of the raw gap is beta arithmetic** (from 34% for Energy to 99% for Utilities). For each trait, the share of the raw gap that is pre-window beta (raw minus adj): `beta_low` 20.42 of 22.42 (91%), Utilities 11.86 of 12.02 (99%), Consumer Defensive 9.15 of 11.56 (79%), `sigma_low` 14.21 of 21.16 (67%), `cap_large` 4.38 of 7.24 (60%), `near_high` 8.53 of 14.50 (59%), Energy 4.82 of 14.16 (34%).
- **The low-beta and low-vol edge flips sign in the flat-or-rising placebo stretches.** The raw contrast on placebo sessions is `beta_low` -7.70 [-11.19, -2.87] and `sigma_low` -6.01 [-9.46, -1.34], against +22.42 and +21.16 in sell-offs.
- **After beta, four traits show a small gap of about 2-4 pp per 45 sessions, about the same inside and outside sell-offs.** The fitted intercept, sell-off vs placebo: `near_high` +3.22 [-0.40, +6.61] vs +3.10, `cap_large` +2.28 [+0.11, +4.69] vs +2.39, `dvol_high` +2.75 [+0.94, +4.91] vs +2.12, `ret12m_high` +4.28 [-0.17, +8.31] vs +2.81. The sell-off interval excludes 0 only for `cap_large` and `dvol_high`; all four placebo intervals exclude 0. None of the four passed `general_trait`.
  - `dvol_high` is the nearest miss for `general_trait`. It passes every gate except the x25 family bound: p_general 0.008, which becomes 0.20 after the bound.
  - `cap_large` (survivors_only) also fails out of sample: oos [-0.57, +4.27].
- **Energy changed with the era.** It came closest to sell-off-specific. Its sell-off intercept a_S is +11.54 [+0.66, +21.63] and out of sample +17.65 [+7.60, +27.75], both away from 0. Its specific contrast is +11.44 [-1.02, +22.70], which spans 0; p_specific 0.077 becomes 1.0 after the bound.
  - Per leg: 2022-01-03 +51.63, 2022-03-29 +14.03, 2022-08-16 +22.99, 2023-07-31 +16.03, 2025-02-19 -9.54, 2026-10-06 -26.26 (in sample).
  - `by_year` 2025 is -10.67, so `years_agree` fails.
  - It held up beyond its beta in the 2022-23 sell-offs and fell harder in 2025 and in the current leg.
- **beta_shift is positive, with its interval above 0, for `beta_low`, `near_high`, `cap_large`, `dvol_high`, `ret12m_high`, Energy and Utilities** (+0.13 to +0.49). For these, side A's sensitivity to SPY rose in sell-offs relative to calm stretches, so the channel the verdict sets aside reads against resilience, not for it. It is not every raw winner: `sigma_low` +0.08 [-0.11, +0.19] and Consumer Defensive +0.06 [-0.04, +0.16] span 0, and Financial Services -0.16 [-0.28, -0.03] and Industrials -0.15 [-0.22, -0.07] are negative.
- **Detection limit: `no_signal` is not proof of no effect.** The smallest constant sell-off-only effect, planted on the real rows in 2 pp steps, that the rule passed (one realisation, pp per typical 10% sell-off): `dvol_high` 4, `beta_low` 6, `cap_large` 6, `near_high` 8, `ret12m_high` 8, `sigma_low` 12.
  - In the attack-null check the family bound was the last gate standing at the step below.
  - MDE at 80% power with the bound (3.93 x the specific interval's SE): 10.1 / 13.5 / 8.2 / 5.9 / 4.8 / 10.4 pp for `beta_low` / `sigma_low` / `near_high` / `cap_large` / `dvol_high` / `ret12m_high`, and 23.8 pp for Energy. The other traits were not planted.
  - The observed specific points (+1.91, -0.21, +0.12, -0.11, +0.63, +1.47) sit well under those sizes.
  - What the study supports: no sell-off-only edge of about 5-14 pp per typical 10% sell-off on those six traits (about 24 pp for Energy). Smaller ones cannot be told from zero with 6 sell-offs.
  - The bound is optimistic, if anything. The intervals cover day-to-day variation, not sell-offs differing from one another, and in 117 empty worlds the specific interval alone excluded 0 in 11 / 11 / 14 (about 9-12% against a nominal 5%).

## 4. After the low (question 4)

The word is read at 21 sessions from the confirmation day, on the `slope` series, using the 5 confirmed legs and 13 tiles (105 sell-off-side sessions).

| read | point | 95% interval |
|---|---|---|
| a_S (held-best minus hardest-hit, after confirmation) | -0.54 pp | [-4.62, +2.30] |
| placebo a_P | +0.64 | [-0.60, +2.05] |
| specific | -1.18 | [-5.61, +1.92] |
| beta shift | -0.4386 | [-0.5443, -0.2276] |

- Same sign: 4/5. `lolo_agree` is False.
- Per leg: 2022-01-03 -0.05, 2022-03-29 +3.00, 2022-08-16 -0.80, 2023-07-31 -3.73, 2025-02-19 -1.22.
- **Verdict: `no_signal`.** In 117 worlds with nothing in them, this word appeared 5 times. The after-the-low interval runs about a fifth too narrow (spread ratio 1.186).
- **Groups at 21 sessions** (mean / median forward return):
  - Held-best tercile: +0.83% / +0.55%, 53.24% up, n 4,012.
  - Hardest-hit tercile: +0.95% / +0.17%, 50.52% up, n 4,048.
- The other horizons carry no word:
  - 10 sessions: specific -1.08 [-3.42, -0.26], same sign 3/5, lolo False. Its interval excludes 0, but the word was fixed at 21 sessions before the run, the one-leg-out check fails, and these intervals run about a fifth too narrow, so it is not read as a result.
  - 40 sessions: specific -0.00 [-5.40, +4.00].
  - 63 sessions: specific -0.00 [-7.20, +6.23].
- The other labelings at 21 sessions carry no word:
  - High-beta names that were hit hardest: specific -0.26 [-2.80, +2.94].
  - The book's held up AND near the high (p.185): -0.91 [-3.74, +0.87].
  - Within 2x of the market's decline: a_S +1.94 [-3.45, +6.02], no placebo.
- No stop exists in this read, so there is no stop-out rate and no room-to-risk (that needs an entry, a stop and a target).

## 5. Today's names

None are listed. No trait reached `selloff_specific` or `general_trait`, so `today_names.json` holds no names: "No trait passed either verdict: no names are listed."

Its head reads: "Read at the close of 2026-12-07. That day is not the start of a sell-off: the 10% leg that began 2026-10-06 is still open (low so far 2026-11-20, not confirmed)."

## 6. Verification (design section 5)

| item | result | evidence |
|---|---|---|
| 1. His numbers reproduce | pass | SPY -11.46%, QQQ -19.90%, 33 sessions; BE -51.86, AXTI -63.63, AAOI -74.70, LQDA +110.07. 2,289 of 2,289 shared names within 0.01pp of `resil_growth.json` (8 of them matched after correcting share-class spelling). |
| 2. Legs | pass, with a gap | The 10% list holds 2025-02-19 -> 04-08 and the open 2026-10-06 -> 11-20. 2024-07-16 -> 08-05 (-8.41%) is at 5% only. 20% has one leg (2022-01-03 -> 10-12, -25.36%). The gap: no artifact marks each brief candidate as found-at-tier or not-a-leg, and the report does not name 2022 as the year with legs and no tiles. This doc names it in section 7. |
| 3. Bars | pass | Cache gate 3,524 of 3,528 (0.9989); the names that disagree are CASK, MCHB, STRR, SUPN. Split gate: 2,489 checked, 8 flagged, 134 too small to tell. Fetch: 1,511 sessions 2020-12-01 -> 2026-12-07, 0 missing days, type maps complete. |
| 4. Cohort | pass | The 10-06 cohort has 2,723 names against the screen's 2,390, with an overlap of 2,289. Screen-only (101): short_history 58, floor_dvol 34, floor_price 3, type 3, data_inconsistent 3. Cohort-only (434): reasons listed. Dated type list: 2,398 CS/ADRC tickers in the 2022-01-03 map are gone today, and 556 of them are members of that leg. Meta (FB -> META) is one member across 2022-06-09 (row 8924). Stitch: 552 links, 163 rebased, 33 own-row. |
| 5. No leak, no write | pass (tests); health curl not checked | The leak and write tests pass in the 268-test run: `test_NEG_no_leak_bars_at_or_after_j` and `test_NEG_feature_offset_zero_leaks` (rows), `test_block_writes_records_and_stores_nothing` (data). `attempted_writes` = `["price_cache.create_index"]` (blocked no-op). The four verification agents did not check the before/after `/health` timing. |
| 6. Flags vs his hand list (10-06 leg) | 5 caught, 4 missed, 3 not in cohort | Caught: BMBL, ADT (pinned_in_window), BRZE (pinned_in_window + pre_window_crash), SLS (jump_made_it + pre_window_crash), LQDA (pre_window_crash + reversal_of_precrash). Missed: SGRY, GDYN, GKOS, BGS. TLS, CRCT and GTN are out of the cohort on the dollar-volume floor. Totals: jump 90, crash 77, pinned_at_start 16, pinned_in_window 680, pre_window_crash 179, reversal 25; clean_ex_ante 2,528 of 2,723. |
| 7. Independent re-derivation | pass | A script that does not import the study's stats module or the house helpers worked from `bars.npz` alone. BE at 10-06: beta 4.19186551, sigma 6.29956079, RS score 1.08239786, rank 97, all matching to within 3e-15. Across 47,367 name-windows the max beta diff is 8.0e-15. `beta_low`: raw +22.4190, a_S x45 +2.3895, b_S +0.424632 (numpy.polyfit, w=sqrt(w)), specific +1.9137. `sigma_low` specific -0.2068. All match. |
| 8. Rule on empty worlds | pass | `sim_null`: 117 worlds (seeds 1-200, 83 skipped). The full rule fired in-window 0 / 0 / 0 times (`beta_low` / `sigma_low` / `ret12m_high`). The specific interval alone excluded 0 in 11 / 11 / 14. The after-the-low word appeared 5 times, the raw rule after the low 66 times, spread ratio 1.186. The critic's script re-run gives FIX lines of 1 / 2 / 0 of 17. |
| 9. Limited run | pass, with a note | `analyse_limit.log` has 0 matches for `_pp`, `verdict`, `_ci` or `signal`. The prereg commit (21:35:41 ET) predates it (21:36:07 ET). Note: a counts-only rows smoke over all 8,286 rows (`rows_smoke.log`, 21:17-21:19 ET) ran before the commit. It holds no contrast, interval or verdict, but it does print per-leg flag counts. |
| 10. Suites | pass | 268 passed, 0 failed. The five resil_traits files plus resiliency_study and high_beta_study: 175. key_levels `-k import_guard`: 3. level_pad `-k GUARD`: 41. ssr_corp: 49. |

## 7. Caveats

1. **6 legs in 4 years.** Three of the 6 legs (140 of 270 sell-off sessions) are in 2022, and the 5 earlier legs sit in 3 years (2022, 2023, 2025). The interval covers variation inside sell-offs, not between them. With 5 earlier legs, no sell-off-as-unit test can reach 95% (all five agreeing by chance is 1 in 16). The per-year and one-leg-out conditions are sign checks only.
2. **2022 has no placebo tile at 10%.** So `specific` compares 2022-heavy sell-offs with 2023-2026 calm stretches. The 5% tier does have 2022 tiles, and it shows the bias goes both ways:
   - Low beta's 2022 calm-stretch edge was +3.30, so a 2022 placebo would push its specific down.
   - Momentum's 2022 calm edge was negative (ret12m -1.92, rs -2.69), so for momentum the missing tile biases specific toward zero. At 5% (description only), the momentum group leans sell-off-specific: ret12m_high +2.06 [0.23, 4.53], rs_high +1.95 [0.19, 4.60], ret6m_high +1.76 [0.27, 4.16], ret3m_high +1.54 [0.19, 3.68]. All of these fail the years gate (2024 is negative) and the family bound. They are correlated keys on a descriptive tier whose 5% threshold has no source: a lean, not a finding.
3. **Survivors-only sector and cap.** Market cap uses today's share count and sector is today's. `cap_large` and every `sector:*` read only on names that are still listed. `dvol_high` is the fully point-in-time size read.
4. **Dividends are excluded.** Returns are price returns on split-adjusted bars. The design estimates a high-yield name reads about 0.3-0.5pp worse over a leg; this run did not measure it.
5. **Delisting returns are unknown.** The after-the-low groups are printed three ways: dropped, carried flat, and total loss. These are the two ends, not the truth. The artifact's survivorship block counts 950 names ended inside a window and 1,995 after a low.
6. **Two LOW stitch leftovers (disclosed in the prereg, not fixed before the run).**
   - (1) `stitch_renames` rebase double-applies when a split is dated on the new ticker's first session. GRPH->LENZ and HUGE->QNTM are refused as scale. KTRA->HURA keeps a false +67% day, but HURA fails the dollar-volume floor.
   - (2) `split_events` drops 41 splits that were recorded under the old ticker and executed on the new ticker's first session. Measured member impact: 1 member (SESN/CARM) in the 2022-01-03 legs and 1 in each of 3 placebo tiles.
7. **Corporate actions that are not splits read as price crashes.** Cash deals and spin-offs do this; examples are BHVN on 2022-10-04, and CTVA and NCI just before 2026-10-06.
8. **The contamination flags miss part of his hand list** (SGRY, GDYN, GKOS, BGS on the 10-06 leg). `pinned_in_window` flags 680 of 2,723 names (25%) on that leg.
9. **Hindsight in the dates.** Peaks and lows are known only later. Only the confirmation-day lines are knowable in real time.
10. **The in-sample leg was seen first, and it is an earnings season.**
11. **RS rank is read inside the window's cohort,** not the scanner's universe of that day.

## 8. Re-run

`<OUT>` = `/private/tmp/claude-501/-Users-ajay-clinet-test/2ced0bf8-920d-4009-be24-082dc21c5651/scratchpad/resil_traits/study/out`.

Before each stage, run `docker ps` and start only when no other study container is up. Stages refuse to start 09:00-16:30 ET. Never print `backend/.env`; it is passed only through `--env-file`.

```
docker run --rm --name resil-traits-fetch --cpus 4 --memory 3g --network cheetah-market-app_default --env-file /Users/ajay/clinet-test/cheetah-market-app/backend/.env -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York -e SEPA_UNIVERSE_MODE=full -e PYTHONPATH=/app -e PYTHONDONTWRITEBYTECODE=1 -v /Users/ajay/clinet-test/.wt-resiltraits/backend:/app:ro -v cheetah-market-app_cheetah-scans:/root/.cheetah:ro -v <OUT>:/out -v /Users/ajay/clinet-test/.wt-resiltraits/backend/scripts/resil_traits_study.py:/x.py:ro -w /app cheetah-api:latest python -u /x.py fetch --out /out

docker run --rm --name resil-traits-analyse --cpus 4 --memory 3g --network cheetah-market-app_default --env-file /Users/ajay/clinet-test/cheetah-market-app/backend/.env -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York -e SEPA_UNIVERSE_MODE=full -e PYTHONPATH=/app -e PYTHONDONTWRITEBYTECODE=1 -v /Users/ajay/clinet-test/.wt-resiltraits/backend:/app:ro -v cheetah-market-app_cheetah-scans:/root/.cheetah:ro -v <OUT>:/out -v /Users/ajay/clinet-test/.wt-resiltraits/backend/scripts/resil_traits_study.py:/x.py:ro -w /app cheetah-api:latest python -u /x.py analyse --out /out --prereg-commit 8f52a86dca7dfe83aa603979095439e446f0aaa8
```

Fetch is resumable; a second run is offline (this run: 3,022 grouped cache hits, 0 fetches). The optional `fund` stage uses the same command with `fund`. It was not run.

Suites, from the worktree's `backend/`:

```
.venv/bin/python -m pytest tests/test_resil_traits_data.py tests/test_resil_traits_fixes_2026_12_07.py tests/test_resil_traits_rows.py tests/test_resil_traits_stats.py tests/test_resil_traits_study.py tests/test_resiliency_study.py tests/test_high_beta_study.py -q -p no:cacheprovider
```

## 9. Paths

Scripts (worktree `/Users/ajay/clinet-test/.wt-resiltraits`):
- `backend/scripts/resil_traits_data.py`
- `backend/scripts/resil_traits_rows.py`
- `backend/scripts/resil_traits_stats.py`
- `backend/scripts/resil_traits_study.py`
- `backend/scripts/resil_traits_measured.json` (a copy of the artifact)

Artifacts (`<OUT>`): `resil_traits_measured.json`, `measured_literal.json`, `tables.json`, `report_tables.md`, `today_names.json`, `flags_<leg>.json`, `fetch_meta.json`, `rows.pkl`, `bars.npz`, `analyse_limit.log`, `analyse_full.log`, `fetch.log`.

Copies: `/Users/ajay/clinet-test/eod-audits/research/2026-12-07_resilience_traits/`.

Verification scratch: `/private/tmp/claude-501/-Users-ajay-clinet-test/2ced0bf8-920d-4009-be24-082dc21c5651/scratchpad/resil_traits/verify/`. It holds `verify.py`, `verify1b.py`, `verify4.py`, `verify6.py`, `rederive.py` / `.log`, `critic_rerun.log`, `attack_null.py` / `.json` / `.log` and `suites_a.log`.
