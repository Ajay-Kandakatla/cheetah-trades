# Quality + low-vol long-only study — PRE-REGISTRATION (2026-12-11, data treatments fixed 2026-12-12, amended 2026-12-12 before any outcome)

**Status: PRE-REGISTERED, NOT RUN. The first run (12-12) was REFUSED by the pre-registered as-filed stop before
any outcome; this file was then amended — see "Amendment 2026-12-12, before any outcome" at the end.** This file
is committed BEFORE the outcome run (stage `run`). Its commit hash goes into the run as `--prereg-commit <hash>`
and into the artifact. Any change to a rule below after that commit needs a new prereg file and a new commit; a
run made on it is labelled post-hoc when `runs.jsonl` already holds an earlier run (see "Re-runs"). The 12-12
amendment is written into this file, not a new one, and no earlier run line exists — so this file's amendment
section, not the label, is the record that a gate tripped first.

Scripts: `backend/scripts/quality_lowvol_data.py` (QD, every byte of I/O) and
`backend/scripts/quality_lowvol_study.py` (QS, arithmetic + CLI) · artifact:
`backend/scripts/quality_lowvol_measured.json` · results: `backend/scripts/quality_lowvol_results_<run-date>.txt` ·
the served dict a later tab would paste: `QS.measured_literal(art)`, pinned field-for-field to the artifact by
`backend/tests/test_quality_lowvol_study_2026_12_11.py` (skipped until the run). Price dump (durable, outside
the repo): `/Users/ajay/clinet-test/data/quality_lowvol_2026-12-11/`.

## The ask (2026-12-11, verbatim)

> Ajay picked 'Quality + low-vol' (12-11) for a new Chart Maps tab after the deep-research report
> /Users/ajay/clinet-test/reports/Proven open source quant strategies.md. Measure it on OUR data before it
> reaches a board: a LONG-ONLY, monthly-rebalanced US-equity portfolio built from (a) QUALITY = gross
> profitability (Novy-Marx 2013: gross profit / total assets), using ONLY fundamentals as originally filed and
> known on the formation date (filing_date <= formation date; never v1 restated data), and (b) LOW VOLATILITY =
> trailing 252-day stdev of daily returns (Blitz & van Vliet 2007), and (c) the COMBINATION (average of the two
> cross-sectional ranks). Arms to report side by side: Q alone, LV alone, Q+LV combo, the equal-weight eligible
> universe, SPY, and random same-size baskets from the same universe (report where each arm sits in the random
> distribution; require beating the 95th percentile to call it an edge). Report CAGR, vol, Sharpe, max drawdown,
> beta to SPY, alpha vs SPY with a CI (block bootstrap by month), turnover, and returns AFTER a size-tiered
> spread cost. Splits: in-sample vs out-of-sample (planner proposes the cut, e.g. 2010-2018 vs 2019-latest) and
> the 2021-2026 period separately. Use a rank hold-buffer (enter top quintile, keep until outside top 40%) and
> say it is a design choice. Universe floor (price, dollar volume, market cap as diluted shares x unadjusted
> close) and quintile size are DESIGN CHOICES that go to the his-call list, never invented as 'published'.
> State survivorship honestly: check whether our daily bars include delisted names; if not, quantify the bias
> direction and size as best as possible. Write the measured json + re-runnable script into the worktree under
> backend/scripts/ (quality_lowvol_study.py, quality_lowvol_measured.json, results txt) so a tab can later pin
> its served verdict to it. Also report today's (latest close) top names for the combo arm as a sanity list.
> Never re-propose measured-null ideas; never claim an edge the CI does not support.

Harness rules carried in: closed bars only; bootstrap CIs resample whole DATES (here: whole holding periods);
a size-matched placebo; out-of-sample by date; a null is a valid result; a throwaway container, never the live
api; no Mongo writes; never in RTH (`refused_window`). Not applicable, said so: `price_zones.compute` (no zone
in this study); stop-out rate / room-risk (no stop exists; a monthly hit rate vs SPY is printed only beside
the mean active return, never ranked on).

## The prior is NULL — and the expected result

- Deep-research report (12-11): no published equity strategy passes backtest + post-publication +
  live-after-costs. Every factor ETF trailed SPY Dec 2015 → Dec 2026; USMV 10.25%/yr vs SPY 13.49%
  (vendor / aggregator figures). Net-of-cost BAB alpha vs FF5 is not significant.
- Research note `value_quality_lowrisk.md`: profitability is the most robust post-publication factor of the
  group, at about half its old size; long-only low-vol gave lower risk and ~2.5 pp/yr less than the S&P 500.
- `selloff_resilience_traits_ask_2026_12_07.md`: on our bars low beta / low vol held up in sell-offs and
  **lagged in flat or rising stretches (−7.7 / −6.0 pp)**; all 25 traits `no_signal`.
- `cheetah_resiliency_tab.md`: the low-vol order is led by near-motionless **takeover pins** (SLAB, DBRG
  σ ≈ 0.2%). That confound will show in the LV arms and in today's list.
- `cheetah_capital_quality.md`: "NOT MEASURED" — no study shows balance-sheet quality predicts anything here.
- Every month of the sample postdates both papers (2007; 2013): there is no pre-publication window.
- **A design measurement, not a market result (design §1.5):** in a simulated world with NO stock premium
  (1,500 names, 400 held, 171 months, one zero-mean 6%/yr style factor, 200 worlds; `critic/c2_placebo_sim.py`)
  the arm beat the 95th percentile of same-size random baskets in **34.0%** of worlds, while its alpha CI
  excluded zero in **3.0%**. A persistent tilt alone clears plain random baskets — which is why the CI is the
  gate (verdict rules below).

**Expected (written before the run, not a result):** LV and the combo BELOW SPY on raw return (CAGR), with
LOWER volatility than SPY, and alpha vs SPY near zero. The prior verdict is `null`.

## Facts the design rests on (probes, read-only, 12-11)

| # | Fact | Evidence |
|---|---|---|
| P1 | Our daily bars cannot carry this backtest: Mongo `price_cache` 6,981 docs, avg 358 bars, max 1,016, earliest first bar 2016-09-12. | mongosh, 12-11 |
| P2 | Our daily bars hold no delisted history (TWTR, CELG, LNKD, RSH, ATVI, SPLK, SIVB absent). | same |
| P3 | Massive serves delisted tickers back to 2009-01-02, adjusted and unadjusted (TWTR, CELG, LNKD, RSH, ERTS, PIR). | `/v2/aggs/…/range/1/day/…` |
| P4 (corrected by P13) | **A ticker string is not a company.** With a hole: `META` 2021-06-30→2022-01-28 was the Roundhill ETF; `FB` reused 2025; `SHLD`, `MON`, `ACET` reused after a hole. **Without a hole (P13):** seven same-day handoffs — AA 2016-10-31→11-01, IAC 2020-06-30→07-01, NWSA 2013-06-28→07-01, GCI 2015-06-26→06-29, MSG 2015-09-30→10-01, FOXA 2019-03-18→03-19, ARNC 2020-03-31→04-01. The dated reference flips on the first new-company bar (AA, IAC, FOXA, ARNC), one session late (NWSA, GCI) or two (MSG); **never early; widest lag 4 calendar days.** GCI's string had three owners. Revision 1's "every reuse shows a hole > 10 days" is false in general. | aggs gap scan; `rev/probe_a.py` |
| P5 | `/v3/reference/tickers/{T}?date=D` returns the CIK that held T on D; `type` is often `None` on old dates. | probe |
| P7 | `adjusted=true` carries no dividends and applies every `/v3/reference/splits` record — and those records are not only splits (P18). | probe |
| P8 | Dividends `cash_amount` is as declared, not split-adjusted; delisted names served. | probe |
| P9 | Historical NBBO served for old dates and delisted names (an availability check, not a cost table). | probe |
| P16 | A rename is not carried back by `adjusted=true` (HANS 2012-01-06 adj = unadj; MNST adj 24x off). Adjusted VOLUME is scaled by later splits (AAPL 2012-06-29 unadjusted 15,051,433 vs adjusted 421,440,124). | `rev/probe_b.py` |
| P17 | PCS → TMUS (2013-04-30 → 05-01): one CIK, open / prior close 1.37 > `SPLICE_MAX_JUMP_RATIO` → the join is refused. | same |
| P18 | **Spin-offs are recorded unevenly.** As a split-shaped record (adjusted series continuous): AA 801:1000 (2016-11-01), EBAY 1000:2376 (2015-07-20), DHR 1000:1319 (2016-07-05). **No record at all:** ABT 2013-01-02 (65.50 → 32.05), HPQ 2015-11-02 (26.96 → 13.83) — a one-day −51% / −49% the holder did not lose. AA → ARNC 2016 joins at 1.29x (under the splice ratio). | `rev/probe_b.py`, `rev/probe_d.py` |
| P19 | As-filed check, total assets, 8 companies, 121 dated vX FY rows vs SEC `companyconcept`: vX = the FIRST-filed value on 121 of 121; on the 26 later-restated period ends vX carries the first on 26. Gross profit not checked; 8 names is not the universe — hence stage `asfiled`. | `rev/asfiled_cmp.py` |

## The vX snapshot (point-in-time fundamentals)

`/Users/ajay/clinet-test/data/massive_vx_financials_2026-09-30/` — 499,300 unique rows, 15,149 CIKs,
`newest_filing_date 2026-09-28`, 0 gaps, 0 duplicates.

| Fact | Number |
|---|---|
| Dated annual (`timeframe == "annual"`, `filing_date` set) | **91,973** rows; exactly 1 dated FY row per (cik, end_date) |
| Null-dated rows | 91,197 quarterly Q4 + 13,379 TTM + 11,798 Q1–Q3 + 86 FY — derived rows, no filing date, never used |
| `gross_profit` tagged on dated FY rows | 47,885; derivable only as `revenues − cost_of_revenue` 376; tagged ≠ rev−cost by >1% on 1,773 |
| FY filing lag (filing − period end) | p5 45 d · p50 71 d · p95 109 d · p99 357 d; 15 rows negative (dropped) |
| Per-row `tickers` | point-in-time (EA rows carry `ERTS` until 2012-02-07; `FB` → `META` 2022-07-28); some rows of a live company carry none |
| A row can list another company's ticker | VMware rows list `EMC`; Alabama Power rows list `SO`; 905 tickers claimed by >1 CIK |

**Two universes.** Usable CIKs (≥1 dated FY row filed on or after its period end, SIC not 6xxx):

| Universe | Needs | Usable CIKs | With a ticker on a row | None | Distinct tickers |
|---|---|---|---|---|---|
| **W** (wide) | assets > 0 | **10,238** | 6,270 | 3,968 | 9,854 |
| **G** | W + gross profit (not above revenues) | **7,264** | 4,745 | 2,519 | 7,230 |

**Breadth at month-end** (dated FY known, period end ≤ 550 days old, non-financial, a ticker and diluted shares
known — before any price floor):

| | 2010-06 | 2011-06 | 2011-12 | 2012-03 | **2012-06** | 2012-12 | 2015-06 | 2019-06 | 2023-06 | 2026-06 | 2026-08 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| W | 171 | 483 | 645 | 2,060 | **2,314** | 2,508 | 2,797 | 2,754 | 3,702 | 3,428 | 3,108 |
| G | 125 | 380 | 549 | 1,649 | **1,870** | 2,043 | 2,249 | 2,121 | 2,390 | 2,210 | 2,034 |
| G / W | 73% | 79% | 85% | 80% | **81%** | 81% | 80% | 77% | 65% | 65% | 65% |

→ As-filed fundamentals cover only the largest filers until the XBRL phase-in completes in spring 2012; a 2010
start would test a different 125–550-name universe.
→ Gross profit is missing for a fifth of W until 2019 and a third from 2023. Among non-financial companies with
assets ≥ $1B: 22.6% of names / 28.0% of assets at 2012-06; 30.1% / 38.2% at 2023-06; 29.0% / 38.1% at 2026-08
(utilities 65 of 87, airlines 15 of 15, hotels 17 of 18, telecom 23 of 40, oil and gas 38 of 58; XOM, T, VZ,
DIS, V, ORCL, NEE, DUK, SO, UNP, FDX, GE). The in-sample and out-of-sample halves of G are not the same slice of
the market.

## The papers (primary PDFs read 12-11)

- **Blitz & van Vliet 2007** (ERIM ERS-2007-044-F&A, §II p.4): equally weighted decile portfolios ranked at
  each month-end on the **past 3-year volatility of weekly returns**; FTSE World Developed constituents (global
  large caps), every sector; monthly rebalance; costs ignored. → **The ask's 252-day stdev of daily returns is
  NOT this paper's measure.** It carries the verdict as the ask's choice (HIS CALL 3); the published measure
  runs as the labelled side arm `lvw`, which must never be called "LV alone".
- **Novy-Marx 2013** (§2 p.5, §2.1 p.6, fn 2): gross profits (Compustat GP, also REVT − COGS) / book assets;
  accounting data used from the end of June of the following year; financials (SIC first digit 6) excluded.
  → "Known on the filing date" uses the data EARLIER than the paper (HIS CALL 4). Quintile size, hold buffer and
  monthly re-rank are from neither paper. Compustat fills a cost-of-goods line where a company reports none; our
  as-filed rows do not — that is where the G gap comes from.

## Definitions (reused by name, never retyped)

| name | value | source tag |
|---|---|---|
| `LV_WINDOW` | 252 sessions | `KL.YEAR_BARS` (`supply_demand/key_levels.py:78`) — the ask's 252; test pins `== 252` |
| σ (LV, primary) | `HBS.rolling_sigma(pr[:j, n].astype(np.float64), n=LV_WINDOW)[-1]`, NaN unless all 252 returns present | engine `scripts/high_beta_study.py:190`; pinned equal to `RES.sigma_pct` (`chart_maps/resiliency_tab.py:509`) within `10 ** -RES.PCT_DP`; float64 cast because the engine is a cumulative sum |
| `DVOL_BARS` | 50 bars | `RES.VOL_AVG_BARS` (`resiliency_tab.py:132`); median expression of `hot_pullback.py:540` |
| `FLOOR_PRICE` | $2.00 | `SF.MIN_SHARE_PRICE` (`trading/safety_floor.py`) — house floor, placeholder, HIS CALL 1 |
| `FLOOR_CAP` | $700M | `SF.MIN_CAP_USD` — house floor, placeholder, HIS CALL 1 |
| `FLOOR_DVOL` | $5M | `SF.THIN_DOLLAR_VOL` — house floor, placeholder, HIS CALL 1 |
| `SENS_DVOL_FLOOR` | $20M | `SF.MIN_DOLLAR_VOL` (`safety_floor.py:50`) — sensitivity line only |
| handoff / segment / rename window | 10 calendar days | `prices.SPLICE_MAX_GAP_DAYS` (`sepa/prices.py:393`) |
| join guard; `gap_days` cut | 1.35; a one-day drop to ≤ 1/1.35 (−25.9%) | `prices.SPLICE_MAX_JUMP_RATIO` (`prices.py:389`) |
| glitch day | ≥ 5x one-day move | `prices._SCALE_GLITCH_RATIO`, `prices._is_scale_glitch` (`prices.py:604-607`) |
| join | `prices.splice_history` (adjacent sessions, boundary jump ≤ 1.35) | `prices.py:396` |
| transport | retry statuses / attempts / backoff | `MF.MAX_ATTEMPTS`, `MF.RETRY_STATUSES`, `MF.BACKOFF_SEC` (`sepa/massive_fundamentals.py:298-301`) |
| SEC reads | generic User-Agent; pacing `ASFILED_PACE_SEC = 4 × SB.SB_SEC_MIN_INTERVAL_SEC` (2.0 s); raw answers cached under `<out>/sec_cache/` (`QD.SEC_CACHE`, `QD.sec_concept_cached`; a 200 or 404 is never asked again) | `SB.SB_HTTP_HEADERS`, `SB.SB_SEC_MIN_INTERVAL_SEC` (`short_interest/share_basis.py:67,72`); own in-process pacer (no Mongo); cache added by the 12-12 amendment |
| `FIRSTFILED_FORMS` | ("10-K", "10-Q", "20-F", "40-F") and their "/A" amendments | amendment 12-12 (Ajay's "use first-filed"); the form list is the build ask's |
| `GP_REV_TAGS` / `GP_COST_TAGS` | ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet") / ("CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold"); the earliest-filed fact over all tags, the order only breaks a same-filing tie (12-13; was "first tag with the period wins") | amendment 12-12 (Ajay's "check gross profit via revenues minus cost"); the order is the build ask's |
| value equality `_eq` | 1e-9 relative — an equality test, no size tolerance (as-filed audit and first-filed swap alike) | `quality_lowvol_study.py`; unchanged by the amendment |
| `FEATS_VERSION` | 3 (was 2) — cache stamp only: `feats.pkl` rebuilt from the swapped rows | amendment 12-12 |
| NBBO validity | drop zero / locked / crossed | `orderflow/quotes.py:141` |
| RTH refusal | `refused_window` | `scripts/gajjala_study.py:291` |
| `ENTER_TOP` / `KEEP_TOP` | 0.20 / 0.40 | **the ask** — a design choice, in neither paper |
| `EDGE_PCTILE` | 95 | **the ask** |
| `IS_END` | 2018-12-31 | **the ask's** example cut |
| `RECENT_START` | 2020-12-31 (holding from Jan 2021) | **the ask** (2021-2026) |
| `LVW_WEEKS` | 156 weekly returns | Blitz & van Vliet 2007 §II p.4 |
| `CI_PCT` | 95 | house |
| `EXEC_LAG` | 1 session | analyst (rank at f's close, trade at the next close) |
| `FY_MAX_AGE_MONTHS` | 18 | analyst (the oldest a December year-end gets under the paper's June rule) |
| `COMMON_TYPES` | {"CS"} | analyst (ADR share ratios break the cap) |
| `MIN_START` | 2012-06-01 | analyst (XBRL phase-in, table above) |
| `SPREAD_TIERS` | 5 (cap quintiles inside W, 1 = largest) | analyst |
| `SPREAD_SAMPLE_N` / `SPREAD_TIMES_ET` / `SPREAD_MIN_N` | 40 names per tier-year / 10:30, 12:00, 14:30 ET / 20 | analyst |
| `COST_STRESS_MULT` | 2.0 | analyst |
| `RANDOM_BASKETS` | 1000 of EACH kind (plain, tier) | analyst |
| `BLOCK_MONTHS` | 6 (1 and 12 shown) | analyst |
| `DRAWS` / `SEED` | 2000 / 20261211 | analyst |
| `DIAG_ARMS` | ("q", "lv", "lv_g", "lvw") → Bonferroni bar 100 − 5/4 = **98.75** | analyst; computed from the tuple |
| `ASFILED_SAMPLE_N` | 150 CIKs | analyst |
| `TODAY_TOP_N` / `V1_STALE_END` | 25 / 2025-10-31 | analyst / design §3.8 |
| `SHARE_SUSPECT_MAX_TURNOVER` | 1.0 × cap | logical bound (see "Data treatments") |
| `SHARE_SUSPECT_MIN_TURNOVER` | 1e-4 × cap | analyst, HIS CALL (audit 12-12 p8, raised from 2e-5 by audit3 p10; see "Data treatments") |
| `NAME_LEGAL`, `NAME_GENERIC`, `NAME_TOKEN_MIN 3`, `NAME_EDIT_MIN_LEN 4` | name-matcher word lists and lengths | analyst (stated in `quality_lowvol_data.py`) |
| `GPA_TOP_N` | 20 (a printed list; caps nothing) | analyst |

## Sample and splits

`days` = SPY's sessions 2009-01-02 → `as_of` 2026-12-11 (a closed Friday; the script refuses `as_of >= today
ET`). Formation `f` = the last session of a calendar month. First formation = first month-end ≥ `MIN_START` →
**2012-06-29**. Last = last month-end ≤ `manifest["newest_filing_date"]` (2026-09-28) → **2026-08-31**.
**171 formations.** Trades at the close of `e = f + EXEC_LAG`; a holding period runs from that close to the
next `e` (the last ends 2026-10-01).

`full` 171 · `is` formation ≤ `IS_END` (79) · `oos` the rest (92) · `recent` formation ≥ `RECENT_START` (69).
Nothing is fitted on `is`; the split is a stability check. Also reported: exact date halves (86 / 85) and a
by-company half (CIK integer parity).

## Cohort — one row per CIK per formation; every rule reads only data dated ≤ days[f]

| # | Rule | Applies to | Source |
|---|---|---|---|
| E1 | a dated FY row with `filing_date <= days[f]`; the latest `end_date`; no older than `FY_MAX_AGE_MONTHS`; `assets > 0` in USD. Since the 12-12 amendment the row's values are first-filed, only from SEC facts filed on or before the vX filing date (12-13 fix), and its `filing_date` is the latest of its value dates: a swapped value's first filing (never after the vX date), the vX date for an unswapped one — so a row whose every value is swapped can date EARLIER than vX, never later (HIS CALL, amendment 12-13 note) | W, G | ask (PIT) · analyst (18) · amendment 12-12 |
| E2 | gross profit = tagged `gross_profit`, else `revenues − cost_of_revenue`; USD; dropped when above revenues (tested on the vX value when `fund.pkl` is built; a swapped value is not re-tested). Since 12-12 a value SEC first filed differently is replaced by the first-filed one | **G only** | Novy-Marx fn 2 · logical bound · amendment 12-12 |
| E3 | SIC first digit not "6" (latest SIC on a row filed ≤ days[f]) | W, G | Novy-Marx §2.1 (HIS CALL 5 for W) |
| E4 | a primary chain with a bar on `f` (`f + 1` is never read) | W, G | tradable on the ranking day |
| E11 | the company's only chains with a bar on `f` are name-mismatched (see "Data treatments") | W, G | audit 12-12 defect 2 — `EXCLUDE_NAME_MISMATCH` |
| E5 | σ₂₅₂ finite at `f` (all 252 returns present, no glitch day in the window) | W, G | house no-gap rule |
| E6 | unadjusted close on `f` ≥ `FLOOR_PRICE` | W, G | HIS CALL 1 |
| E7 | median of the last `DVOL_BARS` unadjusted close × UNADJUSTED volume, ending at `f`, ≥ `FLOOR_DVOL` | W, G | HIS CALL 1 |
| E8 | market cap at `f` ≥ `FLOOR_CAP` | W, G | HIS CALL 1 |
| E9 | listing type known and not in `COMMON_TYPES` → out; unknown type stays, counted | W, G | analyst |
| E10 | share-count suspect (turnover test, see "Data treatments") | W, G | audit 12-12 defect 1 — `EXCLUDE_SHARE_SUSPECT` |

Rules are evaluated in the code order E1, E3, E4/E11, E5, E6, E7, E8, E9, E10 (`EXCLUSION_RULES`); the first
failing rule is the reason. **W** = all of them except E2; **G** = W and E2. Every exclusion is counted per rule
per formation (`universe.exclusions`); E2 is also tabled at each June formation by 2-digit SIC with its share
of W's names and cap (`universe.e2_missing`).

**Market cap** (diluted shares × unadjusted close; never Massive's as-of cap): `shares` =
`diluted_average_shares` of the latest dated row (annual or quarterly) filed ≤ days[f]; `P` = the chain's last
bar at or before that filing; `carry = (unadj[P] / adjc[P]) / (unadj[f] / adjc[f])`; `cap = shares × carry ×
unadj[f]`. A (CIK, formation) whose (P, f] holds a non-integer split record (either way) is counted in
`universe.cap_carry_nonint_n` (EBAY 2015) — counted, not corrected.

**Cap tier** = market-cap quintile inside W at `f` (`SPREAD_TIERS`); the four breakpoints are stored per
formation; used by the cost table and the tier-matched baskets.

## Identity: CIK → price chain

1. Candidates per usable CIK = tickers on its dated vX rows ∪ `/v3/reference/tickers?cik=C` (active and not).
2. Per ticker once: unadjusted and adjusted daily bars 2009-01-01 → `as_of`, dividends, split records.
3. Segments: cut where two bars are more than `prices.SPLICE_MAX_GAP_DAYS` calendar days apart.
4. Stretches: the dated reference at a segment's FIRST and LAST bar; a key = CIK, `REF_NONE` (record with no
   CIK) or `REF_MISSING` (404). A different key → recursive bisection on the bar index. A change between two
   company keys is cut at the bar with the largest unadjusted move within `SPLICE_MAX_GAP_DAYS` calendar days
   before the flip (the reference lags 0–2 sessions and never leads, P13); ties → latest. A change into or out
   of `REF_MISSING` cuts at the flip with no price search (counted, not a handoff). A transport failure → the
   ticker is `failed`, no stretch (never a guess). Every company cut is written to `handoff_cuts`.
5. Owner of a stretch: `"ref"` (its key is this CIK); `"listing"` (REF_MISSING, last stretch, the by-CIK listing
   agrees); `"vx_claim"` (REF_MISSING, one usable claimant). Two claimants → `ambiguous`, unassigned. Another
   CIK or `REF_NONE` → never this company, whatever a vX row claims.
6. Chains: stretch B joins A when `prices.splice_history` accepts the join; overlapping share classes stay separate.
7. One chain-continuous adjusted close `adjc` (earlier stretches rescaled by `s_B[first] / s_A[last]`); the ONLY
   adjusted series — `tr`, `pr`, the glitch check, the weekly σ and the split carry all read it.
8. Chain end, per CIK, for a chain whose last bar is more than `SPLICE_MAX_GAP_DAYS` before `as_of`:
   `rename_break` (another chain of the same CIK starts within the window), `handoff_end` (ends at a handoff
   cut, no continuation), `delisted` (everything else) — with the OTC rule below; otherwise `alive`. A CIK is a
   **survivor** when it has an `alive` chain, or its last chain is a `handoff_end` on a string still trading.
9. `tr[t] = adjc[t]/adjc[t_prev] − 1 + cash[t]/unadj[t_prev]`; a dividend ≥ the prior close is dropped and
   counted. `glitch_days` (ineligible while in the 252 window; a held name keeps its raw return, printed);
   `gap_days` (one-day drop ≤ 1/`SPLICE_MAX_JUMP_RATIO`; changes NO eligibility and NO verdict; feeds the
   spin-off bound); `split_days` (records inside the stretch only).
10. `pr[t]` = 100 × (adjc[t]/adjc[t−1] − 1) only with bars on t and t−1 (exactly `RES._daily_rets`).
11. `vol` = UNADJUSTED volume (adjusted volume is scaled by later splits, P16; never stored).
12. Primary chain of a CIK at `f` = its chain with a bar on `f` (and not name-mismatched) with the highest E7
    dollar volume.

## Features (all on bars [:j], j = f + 1)

| Feature | Definition |
|---|---|
| **LV** (primary) | σ₂₅₂ above |
| **LV as published** (secondary arm `lvw`, never the verdict) | sample stdev of the last `LVW_WEEKS` weekly returns (adjc on the last session of each ISO week ≤ f), every one present |
| **Q** | `gpa = gross_profit / assets` of the E1 row (G only) |
| ranks | `pct_rank` = average rank / n, ties averaged, 1.0 = best. `rank_q` over G; `rank_lv_g = pct_rank(−σ)` over G; `rank_lv = pct_rank(−σ)` over W; `rank_lvw = pct_rank(−σ_weekly)` over W |
| **Q+LV** | `pct_rank((rank_q + rank_lv_g) / 2)` over G |

**Leak rule.** Features and eligibility read days ≤ f only; returns start after the fill at `e`.
`check_no_leak` raises on a feature index > f or a return index ≤ f + EXEC_LAG; tests delete bars at ≥ j
(including f + 1) and watch every feature and flag stay unchanged.

## Portfolio engine (one, for every arm, every basket)

- `step_holdings`: keep a held CIK while eligible and `rank ≥ 1 − KEEP_TOP`; add any CIK with
  `rank > 1 − ENTER_TOP`. **A design choice (the ask's numbers), not from either paper.**
- Equal weight, set at the execution close `e`; weights drift inside the period. A continuing holder whose
  primary chain changed is charged a full exit and entry (`chain_switches`).
- A new entrant with no bar on `e` is not bought: its 1/n stays cash at 0% and it is not a holder next month
  (`unfilled_buys`). A leaver with no bar on `e` is sold at its last close (`stale_sells`).
- A chain that ends inside a period is frozen at its last close until the next rebalance. Variant
  `delist = "zero"` writes it to −100% **only when its end is `delisted`**; `rename_break` / `handoff_end` never.
- Turnover (one-way) = 0.5 × Σ|w_new − w_drift| including cash (the first rebalance is 100%). Cost = Σ|w_new −
  w_drift| × half_spread_bps(tier, year) / 1e4 on stock positions, charged on the execution day. Net = gross − cost.

| Arm | Rank | Universe | Baseline and baskets | Role |
|---|---|---|---|---|
| `qlv` | Q+LV | G | `ew_g`, G | **PRIMARY — the only verdict** |
| `q` | `rank_q` | G | `ew_g`, G | diagnostic — "Q alone" |
| `lv` | `rank_lv` | **W** | `ew_w`, W | diagnostic — "LV alone" |
| `lv_g` | `rank_lv_g` | G | `ew_g`, G | diagnostic — the combo's LV leg |
| `lvw` | `rank_lvw` | W | `ew_w`, W | diagnostic — the measure as published |
| `ew_w`, `ew_g` | every eligible CIK | W, G | — | the equal-weight eligible universe (two, said so) |
| `spy` | — | — | — | SPY total return, no cost |

Reference rows only: RSP, IWB, IWM, USMV, SPLV, QUAL (total return, from their first full period).

**Random baskets** — `RANDOM_BASKETS` of each kind per arm, seeded from `SEED`, drawn from the arm's own
universe, same engine, execution rules and costs. `plain` (the ask's): starts as n₀ random eligible CIKs; each
period drops members no longer eligible, then adds / removes random names to the arm's count. `tier` (added):
the same, matched inside each cap tier (exactly the arm's count of tier-k names each period). Basket drawdown is
on monthly equity, compared with `max_dd_monthly_pct`.

## Costs — measured, not typed

Per year 2012…2026, at that year's June execution day: `SPREAD_SAMPLE_N` W names per tier (seeded); the
prevailing NBBO at each of `SPREAD_TIMES_ET` (`/v3/quotes/{ticker}?timestamp.lte=…&order=desc&limit=1`); zero /
locked / crossed dropped; `half_spread_bps = (ask − bid) / 2 / mid × 1e4`; a name's value = median of its
instants; tier-year value = **mean** over names (median stored beside). Fewer than `SPREAD_MIN_N` names → the
nearest year, named in `carried_years`. A forced exit not in W at `f` takes the tier of its cap from that
formation's breakpoints (below the lowest → tier 5); no cap → tier 5 (both counted). Limit: a name under the
floors trades wider than tier 5's measured spread. Also reported: gross; net at `COST_STRESS_MULT` × the table;
`breakeven_mult` (the multiple at which net alpha is 0).

## Outcomes and statistics

Per arm × {full, is, oos, recent} × {gross, net}: `cagr_pct`; `vol_pct` (stdev of period returns × √12);
`sharpe` (excess over BIL total return, × √12); `max_dd_pct` (daily) and `max_dd_monthly_pct`; `beta`,
`alpha_pct` (OLS of period excess returns on SPY's; alpha × 12); `alpha_ci_pct`; `active_vs_ew_pct` (vs the
arm's OWN universe baseline) with CI; `sharpe_minus_spy` with CI; `turnover_pct_yr`; `cost_pct_yr`;
`avg_holdings`; `unfilled_buys`, `stale_sells`, `chain_switches`; `months_beating_spy_pct` (printed only beside
`active_vs_spy_pct`, never ranked on).

- **CI:** moving-block bootstrap over holding periods — whole periods (arm, SPY and BIL of one period travel
  together), circular blocks of `BLOCK_MONTHS`, `DRAWS` draws, `SEED`, 2.5 / 97.5 percentiles. Sensitivity
  lines at block 1 and 12.
- **Random distribution:** the arm's percentile among each basket kind for cagr, sharpe, alpha,
  max_dd_monthly, gross and net. `beats_p95_plain` = net alpha > the `EDGE_PCTILE`th percentile of the plain
  baskets (the ask's bar); `beats_p95_tier` = the same vs the tier-matched baskets; **`beats_p95 =
  beats_p95_plain AND beats_p95_tier`.**

## Verdict rules (fixed; the `qlv` arm only)

- `ci_pos` = net `alpha_ci_pct[0] > 0` on `full`.
- **`edge`** — `ci_pos` AND `beats_p95` AND net alpha `> 0` on `oos`.
- **`inverted`** — net `alpha_ci_pct[1] < 0` on `full`.
- **`lead`** — `ci_pos` and not `edge`.
- **`null`** — everything else. **Beating the baskets with a CI that holds zero is `null`** (the 34% trap above).
  A CI bound exactly 0 is not `ci_pos`.
- `verdict_kind` — `"return"` when the arm's net CAGR is also above the 95th percentile of BOTH basket kinds AND
  above SPY's; else `"risk_only"` (the alpha comes from lower beta, not more return); `None` unless `edge` or `lead`.
  A `risk_only` result must never be served as "beats the market".
- `DIAG_ARMS` get the same labels as diagnostics, each also at the Bonferroni bar (98.75th percentile and a
  98.75% CI). They never replace the `qlv` verdict.
- `verdict()` is called ONCE, on the main run — never on a `gap="neutral"`, `delist="zero"`, survivors-only or
  sensitivity run (test-pinned).
- `variants_looked_at` counts every arm, universe, basket kind, bound, sensitivity and cost line printed.

## Survivorship — stated, then measured

1. **Our bars** (P1, P2) go into the artifact as facts (`survivorship.mongo_price_cache`): survivors only.
2. **This panel** includes delisted names (P3). Counted: CIKs ever eligible by how their last chain ended, per
   year; held chain ends per arm by kind, with the 21-session return before each.
3. **A today's-universe backtest:** every arm, both `ew` and the baskets re-run on **survivor CIKs** only
   (per CIK). `survivors_only_gap` = survivors-only minus full, per arm, for CAGR and alpha — the bias, with its sign.
4. **Still missing:** (a) usable CIKs with no chain (`unmapped_usable_ciks_n`); (b) the loss after the last
   exchange bar — bounded by `delist = "zero"` on `delisted` ends, with the event count; (c) **spin-offs** with no
   split-shaped record (ABT, HPQ) — bounded by `gap = "neutral"` (every `gap_days` return set to 0; an UPPER bound,
   since it also erases real crashes), with the 40 largest held one-day losses listed for hand tagging; never the
   verdict; (d) a company that re-registers under a new CIK (Alphabet 2015) is out until its new CIK has an annual
   report and 252 returns — counted as a share of name-months; (e) `REF_MISSING` and `ambiguous` stretches —
   counted, the largest listed.
5. `survivorship.direction` and `.note` are written by the script from those numbers, not by hand.

## Today's sanity list (not a backtest input)

Formation at `as_of` (2026-12-11 close), universe G, the `qlv` rank; prices, σ, cap, floors as above. GP/A from
the panel's FY rows (vX, ≤ 2026-09-28; first-filed values for the CIKs the 12-12 swap read — the swap's set is W ∪ G
over the formations, not the as_of row). Only for a CIK whose newest vX FY end is ≤ `V1_STALE_END`:
`QD.fetch_v1_annual` (v1 latest filing) is used when its period end is newer (`gpa_src = "v1 latest filing"`,
else `"vX as filed"`), BEFORE rule E1; `FinancialsUnavailable` keeps the vX row. Top `TODAY_TOP_N` by combo
rank with symbol, rank, gpa, gpa_src, fy_end, filed, σ, rank_q, rank_lv, cap, dollar volume. Takeover pins are
expected near the top and are named as such in the results doc. v1 is reachable only from `today_list` (AST test).

## Data treatments fixed before the run (audit 12-12; fix step 12-12)

The audit of 12-12 found three defects in the first panel and six places where the data needed a rule. Each is
now a named constant, set to the CONSERVATIVE default below, printed by stage `panel`, and its other side is a
sensitivity line in the results (never the verdict). Flipping any default is HIS call and a new prereg.
Counts are from the re-run panel stage (`/Users/ajay/clinet-test/data/quality_lowvol_2026-12-11/panel.log`,
12-12) — panel facts, not outcomes.

| Treatment | Constant (file) | Default | Panel count | Other side (sensitivity) |
|---|---|---|---|---|
| **OTC handoff = delisting.** A chain that ends at a handoff cut INTO `REF_NONE` (the ticker kept trading on a listing the dated reference ties to no company — the OTC line; audit p8 test, market type is not stored so this is a stand-in) is `delisted`: the −100% bound applies and the CIK is never a survivor through it. | `OTC_HANDOFF_AS_DELIST = True` (`quality_lowvol_data.py`) | delisted | 288 chains / 244 companies; 124 companies change survivor status under the other treatment. End kinds: delisted 17,125 · alive 3,555 · rename_break 1,829 · handoff_end 186 | `sensitivity.otc_other_treatment`: `handoff_end` instead — the delist-zero bound and the survivors-only gap per arm (the main run does not move: an ended chain is frozen at its last close either way). Panel keys `end_kind_alt`, `survivor_alt`, `otc_handoff`. |
| **Share-count suspect exclusion (E10).** The computed cap is implausible against the dollars that trade: the 50-day median dollar volume (E7's value) is above `SHARE_SUSPECT_MAX_TURNOVER` × cap (shares too few) or below `SHARE_SUSPECT_MIN_TURNOVER` × cap (shares too many; WAT $40,718B). No company median is used, so a single-share-row company is tested too. | `EXCLUDE_SHARE_SUSPECT = True`; `SHARE_SUSPECT_MAX_TURNOVER = 1.0` (logical bound); `SHARE_SUSPECT_MIN_TURNOVER = 1e-4` (analyst choice, HIS call; audit p8 set 2e-5, raised 12-12 because 2e-5 missed 7 companies with absurd caps — audit3 p10 measured no W row with turnover between 8.3e-5 and 3.7e-4, any value in that gap is equivalent) (`quality_lowvol_study.py`) | excluded, counted as E10 | 141 company-months / 33 companies past every other rule excluded; left in W **0**; as_of row 1. Old ×`SHARE_SUSPECT_RATIO` (50) test printed only: 4,042 rows / 1,363 companies, W 176 / 14 | `sensitivity.share_suspects_kept`: the E10 rows put back. `run_gate` refuses to start while any suspect is read in W — so `EXCLUDE_SHARE_SUSPECT = False` refuses every run on this panel: flipping it (HIS call) also needs a code change to `suspect_gate`, not only the constant. |
| **Name-mismatch exclusion (E11).** A chain whose reference name (read at the stretch's last bar, re-read at its first bar when it still disagrees) agrees with NO name the CIK filed under in vX is never that company's (YHOO → FieldPoint, ARRY → PhotoMedex). The matcher is lenient on purpose (`names_agree`: distinctive words, abbreviations, one-letter edits at ≥ `NAME_EDIT_MIN_LEN`, initials, prefixes ≥ `NAME_TOKEN_MIN`; legal and generic word lists `NAME_LEGAL`, `NAME_GENERIC`): only a clean disagreement excludes. | `EXCLUDE_NAME_MISMATCH = True` (`quality_lowvol_study.py`); matcher in `quality_lowvol_data.py` | excluded; a company with no other chain that day is E11 | 546 chains / 229 companies flagged (all listed in the panel log); excluded as E11: 1,136 company-months / 49 companies | none run; residual false mismatches are known (AABA vs YAHOO — a rename the vX data never carried) and listed. `run_gate` refuses while a mismatched chain is a W primary chain. |
| **MNST.** HANS → MNST 2012: the panel sanity line reads `pr` on 2012-01-09 as NaN (design expected +0.57%) — a FAIL of that line (cause: CIK 0000865752 candidates = [MNST] only; HANS bars never fetched (candidate gap)), left as the rules leave it: MNST is out by E5 at 7 formations (2012-06-29 → 2012-12-31), first in W 2013-01-31. | `MNST_PRINT = "MNST"` (printed only) | no special case | 7 formations out | none — no rule is written for one name |
| **Dollar-volume floor sensitivity.** HIS CALL 1's other house floor. The run keeps `FLOOR_DVOL` = $5M. | `SENS_DVOL_FLOOR = SF.MIN_DOLLAR_VOL` ($20M) | $5M carries the run | W/G mean eligible at $20M: 2012 598/497 … 2026 1,230/897 (at $5M: 942/786 … 1,504/1,066) | `sensitivity.dvol_floor_min_dollar_vol`: every arm at $20M, never the verdict |
| **First-filed values (amendment 12-12, Ajay's pick, not a default).** Every FY Assets and gross-profit value of a CIK in W or G at any formation is checked against its first SEC filing made on or before the vX filing date (12-13 fix); a value that differs (`_eq`) is replaced by that first-filed one; a value sec.gov first shows only after the vX date is kept (unverifiable); gross profit with no GrossProfit fact filed by the vX date is checked as revenues minus cost (earliest filing over all tags). Rule in full in the amendment. | `FIRSTFILED_FORMS`, `GP_REV_TAGS`, `GP_COST_TAGS` (`quality_lowvol_study.py`); stage `firstfiled` | swap on | FY rows swapped (12-13 re-run): Assets 20 of 30,515, gross profit 8 of 22,880 (4 via revenues − cost); unverifiable kept as vX: Assets 14, gross profit 656; row dates moved: 0 later, 0 earlier; W/G rows lost or gained vs the vX rows: 0 / 0 (the 12-12 rule lost 788 G and 782 W rows across 69 companies through E1's date, a selection on restating firms — MTW, SPXC, TAL, DRI, AZZ); G rows reading a swapped value: Assets 187, gross profit 83 of 172,153 | none run (no sensitivity on the vX values) |
| **GP/A outliers — printed, never capped.** The top `GPA_TOP_N` GP/A values in G are printed; nothing is capped, winsorised or dropped (Q is a rank, so an outlier moves only its own rank). HRC Hill-Rom 317,677 (2021-11-30) is a units error in the vX row and stays uncapped; DINO 1.48 is below the 20th value (1.66) and so is not on the list. | `GPA_TOP_N = 20` | capped nowhere | HRC is the one absurd value on the list | none |

Also fixed by the 12-12 fix step: the run gate (`run_gate`) refuses a non-smoke `run` unless the as-filed audit
read every sampled CIK with no `vx_later` row, today's list is on disk for the panel's `as_of`, the panel ends on
`as_of`, and `suspect_gate` passes on every formation AND the as_of row. Since the 12-12 amendment, stage `asfiled`
(non-smoke) refuses unless the first-filed swap is on record and complete, and the as-filed audit reads the
swapped rows.

Other panel facts read before the run: usable CIKs 10,282 · with a chain 6,327 · stretches by evidence ref
24,638 / listing 7 / vx_claim 8 · unassigned 10,368 · ambiguous 0 · missing 1,906 · unmapped usable CIKs 3,955
· failed tickers 0 · chains 22,695 · days 4,514 · the seven known handoffs cut on the right day (7 of 7) · PCS →
TMUS in `rename_breaks` · AAPL `vol` 2012-06-29 = 15,051,433 · ABT 2013-01-02 and HPQ 2015-11-02 in `gap_days`.

## Stops before the run (the main session reads these; any one → no run, report)

A known handoff cut on the wrong day; `vx_claim` or unassigned a large share of assigned stretches; any
`vx_later` row in the as-filed audit (a restated value would be a look-ahead); `ew_w` uncorrelated with IWB; any
`run_gate` reason. (The `vx_later` stop tripped on 12-12 and is unchanged by the amendment.)

## Re-runs — the post-hoc label rule

Every `run` appends one line to `<out>/runs.jsonl` (never rewriting an earlier one): utc, triple (prereg commit,
sha256 of the two scripts, sha256 of `panel.pkl`), verdict, verdict_kind, kind. A run is a `replay` when an
earlier line has the same triple (identical artifact), `first` when there is no earlier line, else **`post_hoc`**.
`prior_runs_n` = distinct earlier triples other than this run's. The artifact, the results header and
`measured_literal` carry `prior_runs_n`, `post_hoc` and `prior_runs`; when `post_hoc`, `status` is
`"measured (post-hoc re-run)"` and any tab shows it beside the verdict. A `--limit` smoke run writes `status
"smoke"`, `verdict None`, and no line — never read as a result.

## What the result may change

Nothing on any board in this step: no tab, no ✨ entry, no rule, no deploy. The verdict is the one a later tab may
pin (`measured_literal`). Whether a tab is built at all on `null`, `lead` or `risk_only`, and its wording, is HIS
call (18).

## Analyst choices made before any outcome (design §3.13)

`EXEC_LAG 1` · `FY_MAX_AGE_MONTHS 18` · `COMMON_TYPES {"CS"}` · equal weight · total return with dividends ·
BIL as cash · `BLOCK_MONTHS 6` (1 and 12 shown) · `RANDOM_BASKETS 1000` of each kind · `DRAWS 2000` · `SEED
20261211` · spread sample 40 names × 3 instants × 5 tiers × 15 years, mean per tier-year · `COST_STRESS_MULT 2`
· `MIN_START 2012-06-01` · `IS_END 2018-12-31` · `TODAY_TOP_N 25` · delisting at the last close · the verdict
rule above · the published 3-year-weekly LV as a secondary arm.
Revision 2: two universes, with W for "LV alone" · tier-matched baskets and `edge` needing both basket tests ·
`lead` needs the CI above zero · the handoff search window = `prices.SPLICE_MAX_GAP_DAYS` before the reference
flip · an unfilled buy stays cash · a forced exit pays the tier of its cap that day, else the widest · `gap_days`
at 1 / `prices.SPLICE_MAX_JUMP_RATIO` for the spin-off bound · `ASFILED_SAMPLE_N 150` · the post-hoc label.
12-12: `OTC_HANDOFF_AS_DELIST True` · `EXCLUDE_SHARE_SUSPECT True` with `SHARE_SUSPECT_MIN_TURNOVER 1e-4` ·
`EXCLUDE_NAME_MISMATCH True` with the matcher word lists · GP/A capped nowhere · MNST no special case.
Amendment 12-12 (before any outcome): first-filed values, Ajay's pick. Choices made in building it, not Ajay's
words: a row dates from its last value (the latest of a swapped value's first filing — never after the vX date
since 12-13 — and the vX date of an unswapped one; it can move earlier) · Assets matched on the period end, gross profit on start + end, not on SEC's fiscal-period field
· two disagreeing earliest facts keep vX (`vx_ff_ambiguous`) · a derivation vX equals none of keeps vX
(`gp_unverifiable`) · the swap covers W ∪ G over the formations · no new stop in `run_gate` for an unswapped
panel (only `asfiled` refuses one).
Reused, not typed: `KL.YEAR_BARS`, `RES.VOL_AVG_BARS`, `SF.MIN_SHARE_PRICE`, `SF.MIN_CAP_USD`,
`SF.THIN_DOLLAR_VOL`, `SF.MIN_DOLLAR_VOL` (sensitivity), `prices.SPLICE_MAX_GAP_DAYS`,
`prices.SPLICE_MAX_JUMP_RATIO`, `prices._SCALE_GLITCH_RATIO`, `MF.MAX_ATTEMPTS` / `RETRY_STATUSES` /
`BACKOFF_SEC`, `SB.SB_HTTP_HEADERS`, `SB.SB_SEC_MIN_INTERVAL_SEC`.
The ask's numbers: 252 · top 20% in · out below top 40% · 95th percentile.

## Known limits (stated in the artifact)

- As-filed fundamentals come from the vX snapshot (newest filing 2026-09-28), with every Assets and gross-profit
  value of a W/G company swapped to its SEC first-filed value where they differ (amendment 12-12); the as-filed
  audit re-checks a sample. Only a fact filed on or before the vX filing date can replace a value (12-13). Gross
  profit is unconfirmed on 8.1% of G rows (no SEC fact either way) and unverifiable on 2.9% (kept as vX: vX
  equals no derivation, or sec.gov's first fact came after the vX filing); Assets unverifiable on 0.04%. The
  swap moves no W or G row (12-13 `wg_diff` 0 / 0). Diluted shares and SIC are not swapped.
- Quality and the combo run only on gross-profit filers; utilities, airlines, telecom, oil and gas mostly absent.
- Spin-offs without a split-shaped record show a loss the holder did not take; bounded, never corrected.
- A company that re-registers under a new CIK is out until it has its own annual report and 252 returns.
- Losses after the last exchange bar are not in the data; bounded by `delist = "zero"` (OTC handoffs included).
- The 252-day daily σ is the ask's measure, not Blitz & van Vliet's (arm `lvw`).
- Every month is post-publication of both papers; 2012–2026 is one long advance (low beta → `risk_only` risk).
- Takeover pins rank as the lowest volatility; listed, not filtered.
- Nominal floors ($700M, $5M) are stricter in real terms in 2012 than in 2026.
- Name matcher: a few false mismatches remain (AABA vs YAHOO); listed.
- The last 3.5 months (2026-09 → 12-11) are outside the backtest; today's list mixes vX and v1 rows, labelled.

## HIS CALL (defaults used so the run can happen; changing any one = a new prereg + a post-hoc re-run)

1. **Universe floor.** Price ≥ $2, cap ≥ $700M (diluted shares × unadjusted close), 50-day median dollar volume
   ≥ $5M (`THIN_DOLLAR_VOL`) — house floors, not published. Alternative: `MIN_DOLLAR_VOL` $20M (shown as a
   sensitivity); large caps only; lower floors.
2. **Quintile and buffer.** In at the top 20%, out below the top 40% — his numbers, in neither paper.
3. **What "low volatility" means.** 252-day daily σ carries the verdict; the paper's 3-year weekly runs as `lvw`.
4. **When a filing counts.** From its filing date (his rule; a value swapped to first-filed dates from that
   first filing, which is never after the vX filing date; the row dates from its latest value, so it can move
   earlier, never later — amendments 12-12 / 12-13); the paper waits until June of the next year.
   Annual reports older than 18 months dropped.
5. **Financials out** (SIC 6xxx) of BOTH universes; alternative: back into W only.
6. **Equal weight** vs cap weight.
7. **Start 2012-07, cut at 2019-01-01** (exact halves fall at 2019-08); no thin 2010–2012 prequel.
8. **Cost.** Measured half-spread by tier and year; 2× stress; break-even multiple. Or his own tier numbers.
9. **The pass bar** as in "Verdict rules" (CI above zero AND both 95th percentiles AND positive OOS; lead = CI
   above zero alone; baskets beaten with a CI holding zero = null; `risk_only` label).
10. **Trade timing.** Rank at the month's last close, trade at the next close; an unfilled buy stays cash.
11. **Dividends in** (total return, BIL as cash) vs price only.
12. **Common stock only**; ADRs out.
13. **Bootstrap block** 6 months (1 and 12 shown).
14. **Delisting** at the last traded close; the −100% bound beside it (renames and handoffs are not delistings;
    OTC handoffs ARE, per `OTC_HANDOFF_AS_DELIST`).
15. **Today's list** = top 25; newer 10-Ks from v1 marked "latest filing".
16. **Takeover pins** listed, not filtered.
17. **Where the price dump lives** (`/Users/ajay/clinet-test/data/quality_lowvol_2026-12-11`).
18. **Whether a tab is built at all** on `null`, `lead` or `risk_only`, and its wording.
19. **Companies with no gross profit on file** (22–30% of $1B+ non-financials): out of quality and the combo, in
    "LV alone". Alternative: a substitute profit line — a different factor, a new prereg.
20. **Which "low vol" a tab would show** — `lv` (wide) and `lv_g` (combo's leg) reported side by side.
21. **Spin-offs** without a record: left as the data has it, bounded and listed; alternative a hand-built table.
22. **Re-registered companies**: out about a year, listed; alternative a hand-built successor table.
23. **Re-runs**: every run logged; a post-hoc re-run replaces the first verdict or sits beside it — his word.
24. **The 12-12 data treatments**: OTC handoff as delisting, share-suspect exclusion (and the 1e-4 turnover
    bound), name-mismatch exclusion, MNST left as the rules leave it, GP/A uncapped (HRC) — each default above,
    each other side shown as a sensitivity.

## Amendment 2026-12-12, before any outcome

**The first run was refused by a pre-registered stop.** Stage `run`, 2026-12-12 04:23:01 ET (`run.start`), on
the scripts of prereg commit `0515b1a2c330`, stopped at `run_gate` on the stop "any `vx_later` row in the
as-filed audit (a restated value would be a look-ahead)". The whole of `run.log`:

`REFUSED: run's prerequisites — as-filed audit has 3 vx_later rows`

The three rows (`asfiled.json` of that run, kept as `asfiled.json.pre_firstfiled`; first-filed values from
`firstfiled.json`):

| CIK | company | concept | period end | vX filing date | vX value | first-filed value |
|---|---|---|---|---|---|---|
| 0000049754 | Dine Brands (DIN) | Assets | 2016-12-31 | 2017-03-01 | 2,278,600,000 | 2,278,583,000 |
| 0000049754 | Dine Brands (DIN) | Assets | 2018-12-31 | 2019-02-21 | 1,774,700,000 | 1,774,680,000 |
| 0001050825 | Steelcase (SCS) | Assets | 2015-02-27 | 2015-04-16 | 1,719,600,000 | 1,721,800,000 |

The same audit had gross profit `vx_later` 0, but 473 of its 1,392 gross-profit rows were `no_sec_fact`
(companies such as PFE and MRK file no GrossProfit fact) and were never checked.

**No outcome was computed.** The refusal came before `run_study`. `runs.jsonl`, `quality_lowvol_measured.json`
and the results txt do not exist in `/Users/ajay/clinet-test/data/quality_lowvol_2026-12-11/` (checked 12-13).
No return, alpha, CI, basket percentile or OOS number exists.

**Ajay's choice (12-12, his pick "Use first-filed").** Wherever vX holds a value that was later corrected, use
the value as first filed with the SEC; and check gross profit for companies that file no GrossProfit fact, as
revenues minus cost of revenue. No new tolerance or threshold.

**The rule as implemented** (`backend/scripts/quality_lowvol_study.py`: stage `firstfiled` → `stage_firstfiled`
→ `firstfiled_swap` → `fetch_facts`, `swap_fy_row`; SEC reads `QD.sec_concept_cached` in
`quality_lowvol_data.py`):

1. **Companies.** Every CIK in W or G at one formation or more (`wg_ever` over the 171 formations of
   `_forms_for`), repeated while the rebuilt features bring in a CIK not yet read. It ran 1 round: 3,138 CIKs.
   The as_of row (today's list) is not a formation; a CIK in G only at as_of is not swapped.
2. **Source.** sec.gov `companyconcept` (`QD.SEC_CONCEPT_FMT`, us-gaap) for `Assets` and `GrossProfit`; the
   revenue and cost tags only for periods with no GrossProfit fact filed by the vX date (12-13). Generic `SB.SB_HTTP_HEADERS`; one request
   per `QD.ASFILED_PACE_SEC` (= 4 × `SB.SB_SEC_MIN_INTERVAL_SEC` = 2.0 s). Raw answers cached under
   `<out>/sec_cache/` (`QD.SEC_CACHE`); a 200 or 404 is never asked again. A 403 / 429 (`QD.SecStop`) ends the
   pass; a failed read leaves the CIK `unread`; the stage is `complete` only with neither, and only a complete
   stage writes `fund.pkl`, `panel.pkl` and `feats.pkl`. A re-run starts every company from its vX rows
   (`fy_vx`) and rebuilds the vX features first (12-13), so a company the previous swap pushed out of W/G is
   read again.
3. **Facts of a period** (`period_facts`). Forms in `FIRSTFILED_FORMS = ("10-K", "10-Q", "20-F", "40-F")` and
   their "/A" amendments; filed on or after the period end; Assets matched on the period end, gross profit on
   start and end; earliest filing first, an original before an amendment of the same day.
4. **First-filed** (`first_filed`, `filed_by`). The earliest of those facts **filed on or before the vX filing
   date** (12-13 fix — a fact sec.gov first shows in a later filing is a restated or reclassified comparative,
   not the number of the filing vX read: AZZ FY2013, MARA 2022); an amendment counts only when it is the first
   filing of the number.
5. **Decision** (`_ff_decide`, equality `_eq` = 1e-9 relative, no size tolerance). vX equals a first-filed
   fact → `vx_firstfiled`, kept. No fact → `vx_no_sec_fact`, vX kept. The earliest facts disagree with each
   other → `vx_ff_ambiguous`, vX kept and printed. Otherwise → `swapped_to_firstfiled`: the value is replaced
   by the first-filed one. Assets with SEC facts but none filed by the vX date → `vx_unverifiable`, vX kept
   and listed (`assets_unverifiable_rows` in `firstfiled.json`).
6. **Gross profit with no GrossProfit fact filed by the vX date** (`gp_derivation`). Revenues minus cost, each
   side the earliest-filed fact over EVERY tag of `GP_REV_TAGS = ("Revenues",
   "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet")` / `GP_COST_TAGS =
   ("CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold")` — filing date first, the ask's tag
   order only breaks a same-filing tie (12-13 fix; before it the first tag in order won even when filed years
   later). Either side's earliest fact filed after the vX date → `gp_unverifiable` (why `filed_after_vx`), vX
   kept. vX equals a difference of the two first filings → `gp_checked`, kept. vX equals only some other
   difference (a later-filed one included) → `gp_swapped`, replaced by the first-filed difference, dated the
   later of its two filings. vX equals no difference → `gp_unverifiable` (why `no_match`), vX kept. A side
   with no fact at all → `gp_no_sec_fact`, vX kept, unless a GrossProfit fact exists filed after the vX date
   (then `gp_unverifiable`, `filed_after_vx`). Every revenue tag is read, and every cost tag where a revenue
   fact exists (`fetch_facts`).
7. **Date** (`swap_fy_row`). A row becomes available when its last value does: the latest of a swapped value's
   first-filed date (never after the vX date, rule 4) and the vX `filing_date` of any unswapped value. E1's
   `filing_date <= days[f]` reads this date. It never moves later; a row whose every value is swapped can move
   earlier (the 12-12 text said "never moves earlier", which the code never did — corrected 12-13; whether to
   pin the date to vX instead is HIS CALL, see the 12-13 note).
8. **Not swapped.** Diluted shares (market cap), SIC, revenues and non-FY rows stay vX. E2's "dropped when above
   revenues" was tested on the vX value when `fund.pkl` was built and is not re-tested on a swapped value.
9. **Storage.** The vX rows are kept in `fund[cik]["fy_vx"]` and are always the swap's input (a re-run never
   swaps a swapped row); per-row provenance in `fy_src`; the counts in `meta["firstfiled"]` of `fund.pkl` and
   `panel.pkl`; `feats.pkl` rebuilt (`FEATS_VERSION` 2 → 3). Copies from before: `fund.pkl.pre_firstfiled`,
   `asfiled.json.pre_firstfiled`.
10. **Gates.** Stage `asfiled` (non-smoke) refuses unless the swap is on record and complete, and prints the swap
    counts; `run_gate` prints them after its REFUSED line. Every REFUSED line now ends `[prereg-commit X]`; the
    `run` stage's first stdout line is `prereg-commit: X`.

**Panel facts after the swap — not outcomes (re-measured 12-13 after the critic fixes; the 12-12/13 first
swap's numbers are kept in `firstfiled.json.pre_fix6` / `asfiled.json.pre_fix6`).** `firstfiled.json`: pass 1
(2069 sec.gov requests) read 3,136 of 3,138 CIKs (2 unread, ReadTimeout) and refused as incomplete (kept as
`firstfiled.json.fix6_pass1`); the resume (2026-12-13 14:48:15 ET, 3 requests, 12,771 cache hits) read 3,138
of 3,138, unread 0, stopped null, complete true, 1 round.

| FY rows | rows | swapped to first-filed | vX = first-filed | no SEC fact | unverifiable (vX kept) | `vx_ff_ambiguous` |
|---|---|---|---|---|---|---|
| Assets | 30,515 | 20 | 30,454 | 27 | 14 (`vx_unverifiable`) | 0 |
| Gross profit | 22,880 | 8 (4 GrossProfit fact, 4 revenues − cost) | 20,378 | 1,838 | 656 (`gp_unverifiable`) | 0 |

Gross-profit rows checked as revenues − cost (no GrossProfit fact filed by the vX date): `gp_checked` 4,990 ·
`gp_swapped` 4 · `gp_unverifiable` 656 (`no_match` 313, `filed_after_vx` 343) · `gp_no_sec_fact` 1,838. 274 of
those rows have a GrossProfit fact that sec.gov first shows AFTER the vX filing (the AZZ / MARA shape); the 12-12
rule swapped such rows to it. Of the 343 `filed_after_vx` rows, 191 equal the later SEC value and 148 do not
(kept as vX); 4 have the SEC filing within one day of the vX date and all 4 equal it.

Row dates: 30,515 same as vX, 0 earlier, 0 later (every swap target is filed on or before the vX date, and no
row had every value swapped to an earlier filing).

W / G rows the swap moved (`wg_diff`, features on the vX rows vs the swapped rows, company × formation): **W lost
0, gained 0 · G lost 0, gained 0** (12-12 rule: G lost 788 and W lost 782 across 69 companies, all through E1's
date; the 12-12 G row count was 171,365, now 172,153 = the vX count).

Of the 172,153 G rows, by the FY row each reads: checked against a GrossProfit fact 113,624 (66.00%) · checked as
revenues − cost 39,570 (22.99%) · swapped via revenues − cost 53 (0.03%) · unverifiable 4,946 (2.87%) · no SEC
fact either way 13,960 (8.11%) · no provenance 0. Reading a swapped value: Assets 187 (0.11%), gross profit 83
(0.05%); reading an unverifiable Assets value 71 (0.04%).

The 28 swaps: Assets 20 (19 from a 10-K, 1 from a 10-Q — Mama's Creations 2012, $2 from a pre-merger shell 10-Q
filed 2013-01-23, before vX's 2013-04-16, so the 12-13 rule does not catch it; it is in no G row) · gross profit
from a GrossProfit fact 4 (FELE 2016 and 2017, BIG 2012, RIOT 2015) · via revenues − cost 4 (SWK 2012, S (FY end
2017-03-31), TDS 2016, TDY 2011 — the CIK 0001094285 case: vX −600.8M equals only a 2014 derivation; the original
filing's 1,941.9M − 1,290.7M = 651.2M, now in place, dated 2012-02-29). The three refused rows (DIN 2016, DIN
2018, SCS FY2015) are swapped, dates unchanged. AZZ FY2013 now keeps vX 164,172,561 (`gp_checked` on the
original 10-K's SalesRevenueNet − CostOfGoodsSold) and MARA 2022 keeps vX −33,673,000 (`gp_checked`).

The 14 unverifiable Assets rows: 11 equal the first SEC value, which sec.gov dates after vX (MOG.A, AOS 2014,
KLAC, CCF, FCEL by one day; CLX, SENEA, AOS 2024, COV, KURA, BALY where the 10-K carries no Assets fact and the
first is a later 10-Q); 3 differ and the first SEC fact is a later 10-Q comparative (DIOD 2011, CYRX 2019, PSDO
2018 — the 12-12 rule swapped these to it).

The as-filed audit re-ran on the swapped panel (`asfiled.json`, 2026-12-13 14:53:12 ET): 150 of 150 sampled
CIKs, stopped null; Assets 1,544 rows, `vx_later` 0, `vx_neither` 0, `unchanged_neq` 1, `no_sec_fact` 5; gross
profit 1,392 rows, `vx_later` 0, `vx_neither` 0, `unchanged_neq` 12, `no_sec_fact` 473, `derived_not_checked` 0;
`vx_later_examples` empty. The sample is again the 12-12 one (G is back to its vX membership). `unchanged_neq`
rows are vX values every 10-K fact agrees against — kept because no fact was filed by the vX date; they are not a
stop. The audit's own gross-profit check is still against the GrossProfit fact only (10-K forms); its 473
`no_sec_fact` rows are covered by the swap's revenues − cost classes above, not by the audit.

**Unchanged.** The `vx_later` hard stop ("Stops before the run"; `run_gate` refuses while `vx_later_examples`
is not empty), with the same `_eq`; `audit_rows` and `classify_row`. No floor, arm, rank, split, cost, basket or
verdict rule changed.

**The next run's label.** `runs.jsonl` does not exist, so the next `run` will write `kind = "first"` (rule
"Re-runs"). That label alone will not show that a gate tripped before it: this amendment is that record. The run
passes the commit that carries this amendment as `--prereg-commit`.

**Open for Ajay (critic fixes 12-13); the rule above stands until he changes it, and a change is a further
amendment made before any outcome.** (a) Date of a fully swapped row: the code dates a row from its latest
value, so a row whose every value is swapped to a filing before the vX date would move EARLIER; the 12-12 text
said it never moves earlier. The doc now states the code; the alternative is to pin the date to vX. On this panel
0 rows move earlier, so the pick changes no number today. (b) Sub-line COGS outliers `gp_checked` cannot catch
(vX built from the same tag pair): MUSA 2013 GP 16.2B (GP/A 8.61), CHRW (4.18) — leave or treat. (c) A
pre-merger shell 10-Q filed before vX (Mama's Creations 2012 Assets $2): first-filed by the rule, in no G row.
(d) vX dates one day before sec.gov's filing date on 5 Assets rows (values equal): labelled `vx_unverifiable`,
values unchanged; no one-day allowance was added (it would be a new tolerance). (e) `today.json` and the
`spread` stage files on disk were built 12-12, before the swap.
