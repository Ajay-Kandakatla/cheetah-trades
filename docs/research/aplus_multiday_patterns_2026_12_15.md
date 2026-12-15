# 🚩 A+ and 🎓 Stock Fessor: multi-day patterns, the debate, the backtest (2026-12-15)

Research only. No gate, rule or threshold in the app was changed. Every number comes from `data/descriptive.md`, `prereg.md`, `backtest/results.md` or `backtest/audit.md`. **Where the backtest and the audit disagree, the audit wins.**

**The two cohorts:**
- **G** = Gajjala 🚩 A+ (5-min Track record). A winner is a name whose high reached **≥ +15% above the trigger** (stored label).
- **S** = 🎓 Stock Fessor arm A: a day-1 runner, entered on day 2. **S is outside Gajjala's rules.**

**Costs:** 0.1% + $0.01 / price per side, on as-traded prices.

**IS / OOS split.** IS (in-sample) is all the debate saw. OOS (out-of-sample) was read once, after the rules were frozen.

| cohort | IS | OOS |
|---|---|---|
| G | 10-19 → 11-24 | 11-25 → 12-14 |
| S | 01-05 → 08-11 | 08-20 → 12-07 |

## 1. The answer in 3 lines
1. **No trend rule earned EDGE or LEAN.** After the audit, all 8 frozen rules are TOO SMALL, NULL or NOT SHOWN.
2. **One thing holds: carrying past the close does not pay, in either cohort.** For G the median overnight drift is −8.74%, with 29 of 40 negative. How much it hurts is not shown.
3. **What you may be missing is cost, not a pattern.** G A+ OOS is **+0.89% before costs and −3.00% after**. The "≥ $1" lift is entirely the $0.01 slip.

## 2. The before/after charts that matter
All charts are in-sample and exploratory, except the last two (backtest).

| chart | what it shows |
|---|---|
| ![](charts/01_G_daily_path_close.png) | **G, D−20..D+10.** Before D, winners, losers and the scanner twins track together. After D, losers keep sliding and winners give back much of the gain: the median close/trigger is about 1.10 at D and about 0.83 by D+10. |
| ![](charts/07_G_relvol_path.png) | **G volume.** Relative volume spikes on D for every group, then collapses right after. The run is a one-day event, not a multi-day trend. |
| ![](charts/09_G_intraday_5m_aligned.png) | **G 5-min, aligned on the entry minute.** Winners and losers look the same before the trigger and split only after it. Nothing on the tape before t\* separates them. |
| ![](charts/03_S_daily_path_close.png) | **S, D−20..D+10.** Winners and losers make the same day-1 run into D−1 and split only on day 2. |
| ![](charts/bt_expectancy_ci_vs_placebo.png) | **All 8 rules, IS vs OOS, net % per trade.** Every filter rule's OOS CI crosses 0. Only the G carry sits below 0. |
| ![](charts/bt_equity_7_g_nocarry.png) | **G: carry to D+1 vs flat at the D close, cumulative.** The carry line falls in both IS and OOS. The chart title still says INVERTED; **the audit downgraded it**, because one unit (RETO 12-02) carries the CI. |

## 3. Patterns that separated winners from losers (EXPLORATORY, IS only)
**0 of 44 G features and 0 of 38 S features earned "separates".**

| cohort | feature | med W | med L | Δ W−L | CI sym | CI date | word |
|---|---|---|---|---|---|---|---|
| G (W 33 / L 72) | gap at open % | +5.93 | +0.00 | +5.93 | [+0.54, +14.78] | [+1.33, +18.05] | null |
| G | up on day at trigger % | +17.61 | +3.24 | +14.37 | [+5.13, +38.17] | [+2.23, +35.13] | null |
| G | stop width % | +4.75 | +2.71 | +2.03 | [+0.84, +4.22] | [+1.03, +3.67] | null |
| G | pre-market high % | +31.15 | +7.39 | +23.76 | [+4.45, +41.83] | [+5.10, +44.90] | null |
| S (W 21 / L 54) | up on day at entry % | +14.98 | +5.90 | +9.09 | [+6.17, +13.11] | [+6.17, +14.27] | too_small |
| S | day-1 close location | +0.48 | +0.67 | −0.19 | [−0.39, −0.04] | [−0.39, −0.03] | too_small |
| S | off 60-day high % | −23.20 | −6.27 | −16.93 | [−50.09, −1.78] | [−50.49, −1.80] | too_small |
| S | gap at open % | +7.92 | +1.24 | +6.68 | [+1.95, +14.14] | [+1.87, +14.28] | too_small |

G by stratum, IS. Expectancy is the mean net to the D close after costs.

| stratum | n | win [Wilson CI] | expectancy | stop touched |
|---|---|---|---|---|
| price < $1 | 62 | 32% [22%, 45%] | −4.20 | 81% |
| price ≥ $1 | 43 | 30% [19%, 45%] | +0.99 | 74% |
| reverse split within 60 days: no | 88 | 27% [19%, 37%] | −3.29 | 80% |
| reverse split within 60 days: yes | 17 | 53% [31%, 74%] | +3.59 | 71% |

**"Already in play at the trigger" is the only trait that points the same way in both cohorts.** It became rules 3–6 and **failed OOS**. The reverse-split tag was rejected in the debate: it dies under the scale audit and the top-3 drop.

## 4. The debate in brief (5 personas, IS only)

| persona | final rule | strongest objection |
|---|---|---|
| **Minervini** | In play (rule 3/5), ≥ $1 (rule 1), no carry (rule 7) | Fragile: drop SAIQ, NXXT and ZIP and rule 3's mean is −4.27. |
| **Qullamägi / Bonde** | In play AND ≥ $1 (rule 4), "best IS cell": IS n 12, median +3.74 | Only 13 trades, NCPL 3 times, split off after the data was seen: **the most overfit rule.** |
| **Small-cap momentum** | Price floor ≥ $1 / ≥ $0.50 (rules 1–2) | The lift is partly the cost model itself. Rule 2 duplicates the live $0.50 floor. |
| **VPA (Coulling / Wyckoff)** | In play (rule 3); for S, day 1 not pinned at its high AND D gapped up (rule 6) | Rule 6 is a shadow of rule 5. Its IS median is −1.23. G inverts it. |
| **Quant (skeptic)** | No carry (rules 7–8); in play only as a sensitivity check | Rule 3 re-tests the 11-11 "+25% at the ring" item. Its lift is partly stop width: the tight-stop cell was 0 W of 9. |

GG and SR lenses did not run separately; the small-cap, quant and VPA personas covered them.

## 5. The FROZEN trend list: verdicts after the audit
All numbers are OOS, scale-clean, net % after costs.
- G exits the same session (+1R / card stop / close mark).
- S exits at the D close with no stop.
- "Stop" columns: the rate printed by the backtest (stop touched any time in session) / the realised stop-out rate from audit §C.

| # | rule | IS mean | OOS n/dates | OOS mean [date CI] | median | − P-rand [CI] | − P-twin | stop printed / realised | **audit verdict** |
|---|---|---|---|---|---|---|---|---|---|
| — | G BASE | −2.54 | 42/12 | −3.00 [−5.87, −0.71]; before costs +0.89 | −2.23 | — | — | 74% / 38% | reference |
| 1 | G-LIQ1: price ≥ $1 | +0.01 | 23/10 | +0.54 [−1.85, +2.56] | +0.67 | +1.33 [+0.08, +2.88]; before costs +0.02 [−1.23, +0.92] | +1.72 [−1.78, +5.11] | 70% / 35% | **TOO SMALL; cost artifact** |
| 2 | G-LIQ050: price ≥ $0.50 | −0.61 | 32/10 | −0.14 [−1.86, +1.80] | +0.68 | +1.25 [+0.18, +2.74]; before slip +0.19 [−0.19, +0.68] | +1.19 [−1.44, +4.33] | 69% / 38% | **NOT SHOWN / NULL** |
| 3 | G-INPLAY: gap ≥ 5 & up ≥ 10 | +0.62 | 11/8 | −3.96 [−10.37, +2.15] | +1.49 | +2.58 [+0.48, +4.85]; before costs +1.33 [−0.67, +3.51] | −1.20 [−5.67, +4.44] | 55% / 27% | **TOO SMALL; did not replicate** |
| 4 | G-INPLAY-LIQ | +0.92 | 5/5 | −1.45 [−7.26, +4.00] | +2.17 | +1.49 [−2.80, +5.79] | −0.80 [−10.03, +8.82] | 60% / — | **TOO SMALL** |
| 5 | S-INPLAY | +7.10 | 8/7 | +3.42 [−11.47, +19.97] | −5.96 (−8.37 with 8% stop) | +1.21 [−0.93, +3.55] | owed | 62% / — | **TOO SMALL** |
| 6 | S-NOCLIMAX | +2.35 | 9/8 | +6.99 [−6.35, +21.54] | +0.38 (−8.31 with 8% stop) | +1.08 [−0.81, +3.23] | owed | 56% / — | **TOO SMALL; fat tail** |
| 7 | G-NOCARRY: D+1 close vs D close | −7.12 | 40/11 | −10.80 [−17.85, −3.66] | −8.74 | drop RETO: −6.47 [−13.2, +0.2] | twins −4.22 [−8.40, +0.25] | — | **Carry does not pay; how much it hurts is not shown** |
| 8 | S-NOCARRY | +6.18 | 37/28 | −0.57 [−6.09, +5.40] | −2.67 | — | none | — | **NULL** |

**Rule 7, more detail:**
- Without the bottom-2 symbols: −4.78 [−10.95, +0.78].
- On the 10 units not stopped in session: mean +2.40, median −5.10.
- Only 3 of the 40 were still held at the close under GG's plan.

**Rules 1–2: − P-rand as the assumed slip shrinks.**

| slip per side | G-LIQ1 | G-LIQ050 |
|---|---|---|
| $0.010 | +1.33 [+0.08, +2.83] | +1.25 [+0.19, +2.72] |
| $0.005 | +0.68 [−0.48, +1.77] | +0.72 [+0.06, +1.64] |
| $0.000 | +0.02 [−1.23, +0.92] | +0.19 [−0.19, +0.68] |

**Caveats:**
- There are only 10–12 G date clusters, so lower bounds of +0.08 and +0.18 effectively touch 0.
- About 200 looks were taken in the study, so about 10 chance "CI excludes 0" cells are expected.

**Audit defects:**
1. **The scale-clean filter peeks at future reverse splits.**
   - In G, the dropped rows are mostly losers (IS −9.60). That flatters BASE: −2.54 clean vs −3.87 on all rows.
   - In S, the dropped rows are winners.
   - No OOS word changes.
2. **Rule 7's INVERTED word hung on one unit: RETO 12-02 at −179.5.**
3. **The exits do not match the trade.**
   - The printed stop rate is about twice the realised rate.
   - The carry legs have no stop.
   - The S exit ignores the 8% stop.

## 6. What we may be missing (owed)
1. **Real fill cost** from his fills or IBKR depth history (live only since 11-29). This decides G.
2. **The full-year universe**, or about 60+ passing units per rule.
3. **An as-traded scale filter**: the prior close ÷ the split factor after D.
4. **Realised stop-out column**, the SF 8% stop applied to S, and a bottom-2 drop for negative words.
5. **A news/catalyst feature.**
6. **Bar-level VPA:** spread ÷ volume, stopping volume, no-supply bars, D gap ÷ D−1 relative volume.
7. **An S twin placebo** and an S intraday read (charts 11 and 12 are empty).
8. **Halt-through-stop fills.** Without them, G same-session numbers are optimistic.
9. **A D+1 fresh re-entry** with its own trigger and stop, under a separate prereg.
10. **A resting +15% limit across D..D+5 against the card stop.** This is the only multi-day exit not yet killed.

## 7. HIS CALL
- **Nothing goes on a tab or becomes a tag without his word.** No rule earned one.
- **"Flat by the close on A+" as the house multi-day reading:** the direction holds, the size is not shown.
- **Measure real slip before more filter hunting?**
- **A dollar-volume floor ≥ $1M at the trigger?** This is not a house constant: the house $1M is in shares.
- **Fund the full-year universe for the in-play idea?**
- **Stock Fessor stays outside Gajjala's rules.** Arm A is already NO EDGE (−0.24%/trade, n 114).

## 8. How to re-run
These runs are refused 09:30–16:00 ET on weekdays. Use the worktree `/Users/ajay/clinet-test/.wt-apluspat`, in a throwaway container, with Mongo reads only.

```
S=/private/tmp/claude-501/-Users-ajay-clinet-test/2ced0bf8-920d-4009-be24-082dc21c5651/scratchpad
for st in extract fetch features paths charts; do sh $S/apluspat/run.sh <outdir> $st; done
sh $S/apluspat/bt_run.sh <outdir> backtest
sh $S/apluspat/bt_run.sh <outdir> rerun
cd /Users/ajay/clinet-test/.wt-apluspat
R=/Users/ajay/clinet-test/eod-audits/research/2026-12-15_aplus_multiday_patterns
python3 -I backend/scripts/aplus_multiday_prereg_gate_is.py $R/data/features.csv
python3 -I backend/scripts/aplus_multiday_audit_checks.py $R/data/features.csv > $S/apluspat/audit_checks.txt
```

**What each command is:**
- `run.sh` wraps `python -m scripts.aplus_multiday_patterns <stage>`.
- `bt_run.sh` wraps `python -m scripts.aplus_multiday_backtest`.
- The `rerun` must be byte-identical to the first run (it was last time).

The wrappers live in the scratchpad, which a reboot can clear: copy them somewhere durable.

**Scripts** are in `/Users/ajay/clinet-test/.wt-apluspat/backend/scripts/`:
- `aplus_multiday_patterns.py`
- `aplus_multiday_backtest.py`
- `aplus_multiday_audit_checks.py`
- `aplus_multiday_prereg_gate_is.py`
- `aplus_multiday_debate_*_is.py`
- `aplus_multiday_quant_recut.py`

**Outputs:** `prereg.md` (frozen, with `prereg.sha256`), `data/descriptive.md`, `backtest/results.md`, `backtest/audit.md`, `charts/`.