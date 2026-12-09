# Book lean edge study — pre-registration (frozen AFTER the pulls — read the first section)

Study `book_lean_edge_2026_12_08` · script `backend/scripts/book_lean_edge_study.py` · lib `backend/scripts/book_lean_edge_lib.py` · artefact `backend/scripts/book_lean_edge_measured.json` · results doc `docs/research/book_lean_edge_2026_12_08.md`.
Measured on top-of-book NBBO, one venue's best size. Paper only. Not advice. 🔴 OUTSIDE Gajjala · MEASURE ONLY.

## 0. What came first — said plainly

The design required this file to be written and sha256-ed BEFORE stage 1. **It was not.** Order of events (ET, 2026-12-09):

| time | event |
|---|---|
| 00:26 | Design rev 2 saved: sha256 `c7c79c60e8ca0de3a631af0e7098c84534870200bfd2511c59e3f3befa361b96`. Every rule below is copied from it unchanged (Appendix A). |
| ≈ 00:52–00:59 | Smoke run on 2 dates (`--limit-dates 2`, 200 draws): words printed `SMOKE` only. |
| 01:02 | Stage 0 `cohort`: Tier A and Q2 rows written WITH their outcomes (`cohort_a.jsonl`, `cohort_q2.jsonl`). |
| 01:10 – 01:18 | Stages 1–4: Tier A quotes, wrong-session placebo, Q2 rings + random minutes, Q1 seconds. |
| 01:19 | Stage 5 `analyze` refused (exit 3): this file did not exist. No full-draws analysis has ever run. |
| after 01:19 | An audit read the files: 30 Tier A rows, 12 rings and 7 quote windows recomputed by hand; a 200-draw crash test of `analyze` on the full cohort (words `SMOKE`; the auditor states no effect was read). It found 7 defects (§2). |
| ≈ 01:35 | The repair executor ran a 200-draw pre-flight of the repaired code on a copy of the files to check the new verify re-read; it printed the six primaries' smoke-draw point effects and unit counts to a console. No code was changed after that print. |
| 01:41 – 01:43 | Stage `placebo` re-run (`s2b`) under the repaired session rule: 886 units pulled (the re-drawn sessions + the HTTP-failed rows); afterwards all 1,680 placebo units have a row on their re-derived session, 6,720 windows ok, 0 failed, 0 truncated. |
| this file | Written after `s2b`, before stage 5. Its sha256 is handed to `analyze --prereg-sha`. **No code edit after this file is frozen.** |

So: outcomes were on disk, and smoke-draw point effects were printed once, before this freeze. What protects the result is that **every decision rule here is design rev 2 as hashed at 00:26 ET, before any pull**, plus the executor's judgement calls that were already in the code before stage 1 (§1), plus the seven audit repairs (§2), each of which the auditor named from the code and the files, not from an effect.

## 1. Judgement calls the executor made inside design rev 2 (in the code before stage 1)

- **A7 (reading):** a unit's lean = the time-weighted mean of `bid_size / (bid_size + ask_size)` over valid time (not a mean over quote updates); sizes (`bid_sz_med`, `ask_sz_med`, `net_sz_med`, `bid_notional_med`) = time-weighted medians over valid time.
- **A19:** Q2 controls = log trigger price + `spread_pct_tw` (no return / RVOL / $ volume exists before a ring); Q2 twins match on log price only.
- **A20:** Q2's wrong-session feature = the mean over the ring's random minutes that have a reading.
- **Controls gate (a) — Frisch-Waugh, ranked controls:** y = the outcome's rank inside its date (0–1); x = the feature's rank inside date × price bucket (0–1); controls entered BOTH raw and ranked inside date × bucket like x (so a rank transform of a control is not credited as new), plus price-bucket dummies; date fixed effects by demeaning inside date; the x coefficient after partialling the controls out of x and y. CI by date bootstrap of the per-date normal-equation blocks (`RS.DRAWS_DEFAULT`, `SEED`). The gate passes when that coefficient is on the effect's side with its CI clear of zero AND the twins effect has the same sign.
- **Gross inversion (word 7):** `gross_inv` = `gross_per_fill` reads house verdict `inverted` (wider CI) AND survives the family by its own shuffle p (≤ `ALPHA / FAMILY_N`) — the same shuffle bar `sep` uses.
- Draws: bootstrap draws and shuffle worlds = `RS.DRAWS_DEFAULT` (2,000), seed `SEED`; `analyze` at fewer draws than the family can resolve writes `smoke: true` and `SMOKE` in every word.

## 2. Audit repairs (2026-12-09, before this freeze; each from the code and files, none from an effect)

1. **This file** (the blocking defect).
2. **Wrong-session placebo:** a candidate session d must not be a Tier A member day for the name AND the next market day after d (where its pre-market window is read) must not be one either (§3.7 "where the name was NOT a Tier A member"). Under the old rule the placebo's pre-market day was a member day for 354 of 1,716 units (188 of them the unit's own D). The session is a seeded pick among the candidates, so a shorter candidate list re-draws the pick: the re-derived plan differs from the stored cohort session for 937 cohort rows; 1,680 non-held units keep a session (36 lose theirs → no placebo feature). Stage `placebo` and the analysis both re-derive the session from `cohort_a.jsonl`; a placebo row pulled on any other session is ignored. Re-pulled in `s2b`.
3. **HTTP failures re-asked:** `MP.WindowResult` keeps no status code, so every window with status `http` (the 503s) or `error` is re-queued once at the end of the run; a written row that is still failed is not "done" and a re-run re-asks it.
4. **`pull.pages` renamed:** it summed page TURNS; the artefact now carries `pull.windows` and `pull.page_turns`.
5. **Truncated windows dropped:** a window that stopped at the page budget is missing its end; its unit is dropped from the cells reading that window, counted as `truncated` (Tier A: VGAS 2026-12-01 PM); a truncated placebo window gives no placebo feature; same rule for Q2.
6. **Seeded-null test:** 200 seeds (design §4), and only `NULL` / `TOO_SMALL` pass (INVERTED no longer slips through).
7. **`verify` re-reads independently:** besides the determinism re-run, it re-derives every primary's gates (`lib.gates`) and word (`lib.word`) from the stored blocks, each Q verdict by `lib.weaker`, and re-reads the three lean cells (Q4-AH, Q4-PM, Q2-L) from the raw JSONL with plain Python — kept units, IS edges, labelled / contributing counts, both sides' effects (one rounding unit of tolerance). Any mismatch → exit 1.

## 3. The decision rule in one screen (full text: Appendix A, §3.7)

- Six primaries × two outcomes = `FAMILY_N` 12: Q4-AH `AH_L60.lean_tw`, Q4-PM `PM.lean_tw`, Q5-AH `AH_L60.bid_sz_med`, Q5-PM `PM.bid_sz_med` (before costs: next-day RTH high vs the cut price / open-to-high; after costs: T_PMH net R per unit), Q2-L `Q2_5.lean_tw`, Q2-S `Q2_5.bid_sz_med` (win15 rate; ledger net R per ring). Top vs bottom tercile, edges per price bucket cut on the IS half and frozen.
- Effect = `RS.pooled(RS.cell_contrast(...))` inside date × strata; the wider of the date- and symbol-clustered bootstrap CIs decides; shuffle p = (1 + k) / (worlds + 1), two-sided, family bar `ALPHA / FAMILY_N`.
- Halves by date (IS 10-13 → 11-09, OOS 11-10 → 12-07): sign agreement + OOS permutation p ≤ `ALPHA`; no bootstrap decides a half.
- Words, first match wins: TOO_SMALL · EDGE · SEPARATES, STILL LOSES · FEWER TRADES ONLY · BEFORE-COSTS ONLY · NOT CONFIRMED · INVERTED · NULL. A Q verdict = the weaker of its two cells. **A+ alone: TOO_SMALL by count.** **Tier B frozen, not pulled.** Cohort counts: 1,805 units → 1,772 after held; 1,129 rings (173 A+, 956 potentials).
- Expected ceiling, disclosed before the run: the placebo may be `unpowered` on thin names, so the best any cell can read may be NOT CONFIRMED (design §6.2).

---

## Appendix A — design rev 2, verbatim (sha256 c7c79c60…361b96): §3.2–§3.7, §3.10, §7

### 3.2 Typed numbers (each typed ONCE in the lib, with its source)
```python
STUDY = "book_lean_edge_2026_12_08"
HIS_SIZE_SHARES = 1000                      # Ajay 2026-12-08: "Unless the orders are in 1000's I am not seeing an edge" — the ONE owner number
SIZE_BIN_EDGES = (500, HIS_SIZE_SHARES, 5000, 20000)   # TASK-GIVEN display bins: <500, 500-1k, 1k-5k, 5k-20k, >20k (shares)
PRICE_BUCKET_EDGES = (2.0, 5.0, 20.0)       # TASK-GIVEN: <$2, $2-5, $5-20, >$20
Q1_HORIZONS_S = (1, 5, 30, 60)              # TASK-GIVEN
AH_LAST_MIN = (60, 30)                      # TASK-GIVEN: "the last 30-60 min" before the extended close
PM_CUT_HM = (9, 25)                         # TASK-GIVEN
Q2_PRE_MIN = (1, 5, 15)                     # TASK-GIVEN: minutes before the ring
TASK_RUNNER_PCT = 20.0                      # TASK-GIVEN (workflow text); no house constant — described cell, never a verdict cell
TERCILES = 3                                # TASK-GIVEN ("terciles, not invented cut-offs")
Q5_PRICE_RANKS = 2                          # MINE [fixed: C5] — price halves inside date x price bucket, every SIZE cell (measured: 74-87 % of units still contribute, 3 ranks 57-76 %)
SEED = 20261208                             # MINE — the study date
POWER = 0.80                                # MINE — conventional; MDE = (z_{1-ALPHA/2} + z_POWER) x SE via statistics.NormalDist
Q2_PLACEBO_DRAWS = 2                        # MINE — TRANSPORT (sampling count per ring)
PLACEBO_LOOKBACK = GC.LEDGER_SPAN_SESSIONS_LONG   # by name (10): how far back the wrong-session placebo may draw
Q1_WINDOWS = ((MP.WINDOW_EDGES_ET[2], MP.WINDOW_EDGES_ET[3]), (MP.WINDOW_EDGES_ET[10], MP.WINDOW_EDGES_ET[11]))   # 09:45-10:00, 15:30-15:45 — by index
Q1_PER_BUCKET = EX.MIN_BUCKET_N             # by name (30) name-days per price bucket per date half
# ---- derived, never typed [fixed: C7]
ALPHA = (100 - RS.CI_PCT) / 100             # 0.05
PRIMARY_IDS = ("Q4-AH", "Q4-PM", "Q5-AH", "Q5-PM", "Q2-L", "Q2-S")
SIDES = ("before", "after")                 # before-costs / after-costs outcome of each primary
FAMILY_N = len(PRIMARY_IDS) * len(SIDES)    # 12 tests — the Bonferroni family of the primaries
SHUFFLE_DRAWS_PRIMARY = RS.DRAWS_DEFAULT    # by name (2,000) -> smallest p 1/2001; RS.SHUFFLE_DRAWS (200) can NOT resolve ALPHA / FAMILY_N
Q1_FAMILY_N = len(Q1_HORIZONS_S) * (len(PRICE_BUCKET_EDGES) + 1)   # 16 taker cells
WORDS = ("EDGE", "NOT CONFIRMED", "SEPARATES, STILL LOSES", "BEFORE-COSTS ONLY", "FEWER TRADES ONLY", "NULL", "TOO_SMALL", "INVERTED")   # strongest -> weakest; "SMOKE" is not a word
```
Everything else is imported by name (§1.1). A test walks the AST of both files: outside this block the only numeric literals are unit conversions on a named allow-list (`0, 1, 2, 0.5, 60, 100, 1e4, 1e9`); the pre-market open is `daytrading.data.ET_PREMARKET_OPEN`; no `15` / `25` / `40` / `8` / `30` / `50000` / `200` / `2000` / `12` / `0.05` literal exists. An import-time assert in the lib: `1 / (SHUFFLE_DRAWS_PRIMARY + 1) <= ALPHA / FAMILY_N` and `<= ALPHA / Q1_FAMILY_N`.

### 3.3 Cohorts (frozen by stage `cohort`; never widened afterwards)
**Cohort key = (date, symbol) [fixed: C4].** `lib.cohort_units(rows) -> (units, counts)` (PURE): one unit per key; a doubled key collapses to one unit with `held` = any, `first_qualified_at` = the earliest, `sources` = the set; a pair that disagrees on `held` is dropped and counted (`dump_pair_disagree`, measured 0). `assert len(units) == len({(u.date, u.symbol)})` after every merge (dump ∪ live, Tier A ∪ tags). `counts` → `MEASURED.cohort.q4.tier_a`: `dump_rows` 1,887 · `dump_unique` 1,091 · `dump_dupes_collapsed` 796 · `dump_used` (dates < 11-09) 731 · `live_used` 1,074 · `n_units` 1,805 · `held_dropped` 33 · `n_after_held` 1,772 — the run must reproduce these or stop (exit 3 on a dump sha mismatch; a count mismatch on the live side is logged with the diff, TTL may have eaten a date).

**Q4 / Q5 unit = (D, symbol)**, D = a session whose next session D1 = `L._next_market_day(D)` is ≤ 2026-12-08.
- **Tier A (the verdict spine, 39 D sessions 2026-10-13 → 2026-12-07):** every symbol with a `gajjala_scan` doc dated D — live collection for D ≥ 2026-11-09, the frozen dump (`--scan-dump`, sha checked) for D < 2026-11-09. `held == True` units dropped and counted. Runners and non-runners alike (no survivorship).
- **Tier B (after-hours candidates, 20 D sessions 11-09 → 12-07) [fixed: C8]:** symbols with a `gajjala_post` doc dated D and not in Tier A that day. Stage `cohort` FREEZES the membership list (`cohort_b.jsonl`, survives the TTL). **No quotes are pulled for Tier B in this run** — 20 date clusters can never clear the house floor, so it could only read "described" for ≈ 45 min of the shared key → HIS CALL 3.
- **Membership at the cut [fixed: C11]:** per CELL, a unit whose `first_qualified_at` is at or after that cell's cut (AH cells: `ext_close` of D; PM cells: `PM_CUT_HM` on D1 — always later than any D listing) is dropped and counted `listed_after_cut` (measured: 1 live doc); a non-held unit with no listed time → `no_listed_time`. Units first listed INSIDE the feature window (18 live docs, 19:00–20:00) stay and carry the tag `listed_in_window` (count printed).
- Tags per unit (non-exclusive, from the stored doc of that date only): `gg_scan`, `ah_cand`, `ah_carry` (`gajjala_ah_carry.names`), `potential`, `aplus` (ledger rows dated D), `watch_seat` (`gajjala_watch_state`, 11-23 →), `promo` (`gajjala_scan.last.source == "promo"`; absent on dump dates). 🩳 High-SI membership is not stored per date → not a tag (logged in `limits`).
- Dropped and counted, never silently — and **tabled by feature tercile of every primary [fixed: C13]** (`MEASURED.dropped.by_feature_tercile[cell][reason] = [bottom, middle, top]`; features are computed for every pulled unit BEFORE any bar check so the table exists): `no_d1_bars` (halts, renames), `no_cut_px`, `split` (executed in (D, D1], `fetch_splits_strict`), `no_valid_quote` (`share_time_valid == 0` after carry-in — the unit stays in the denominator of the coverage table), `listed_after_cut`, `no_listed_time`, `no_pm` (no pre-market bar on D1 — T_PMH only).
- D = 2026-12-08 is NOT read (D1 not traded when the cohort froze).

**Q2 unit = one `gajjala_ledger` row** (kind in `L.KINDS`, 2026-10-13 → 2026-12-08): the FIRST row per (date, symbol, kind) by `L._parse_at(alert.at)`, then `alert.plan == L.PLANS[0]` → **1,129 rings (173 A+, 956 potentials)**; the 90 first rows without a plan are dropped and counted. **[added: P1]** a row whose `same` block is missing or whose `same.end_date` is after 2026-12-08 (an after-hours ring of 12-08 plays on 12-09) is dropped and counted `pending`.
**Declared now [fixed: C6]: "A+ alone: TOO_SMALL by count"** — 173 rings, ≈ 4 a session; at best 49 contribute (25 an arm, 18 date clusters) → under `MIN_BUCKET_N` an arm and under the cluster floor. Q2-L / Q2-S are read on A+ and potentials POOLED, strata carry `kind`; the doc calls Q2 "a potentials result". `by_kind` is printed, A+ with the fixed word TOO_SMALL.

**Q1 unit = (name-day, window)**: a seeded sample of Tier A name-days, `Q1_PER_BUCKET` per price bucket (of that day's `reg_close`) per date half, taken round-robin over dates inside each bucket (so the date clusters are as many as the bucket allows), the two `Q1_WINDOWS`.

**OOS split, declared now [fixed: C8]:** by date halves — IS = the first ⌈n/2⌉ D dates in order, OOS = the rest. Tier A: IS 2026-10-13 → 2026-11-09 (20 dates, 811 units), OOS 2026-11-10 → 2026-12-07 (19 dates, 994 units). Q2: IS 10-13 → 11-09 (20), OOS 11-10 → 12-08 (20). Tercile and quantile edges are computed on IS and FROZEN for OOS. A second OOS line restricts OOS to symbols never seen in IS (`oos_fresh_symbols`, described). **How a half is read:** by the sign of its effect and a within-stratum permutation p (§3.7) — NEVER by `RS.verdict` and never by a cluster bootstrap (20 / 19 clusters are under the house floor of `MIN_BUCKET_N`). The house floor applies to the full sample (39 / 40 clusters). Any half CI printed carries `below_house_floor: true` and decides nothing.

### 3.4 Windows (aware ET → ns via `MP.windows_for`; half days through `AL._closes(D)`)
`rth_close, ext_close = AL._closes(D)`.
| feature window | span | carry-in from [fixed: C9] |
|---|---|---|
| `AH_ALL` | [rth_close, ext_close) on D | none (RTH is not pulled; a session boundary) |
| `AH_L60` | [ext_close − 60 min, ext_close) | the pulled window [rth_close, ext_close − 60 min) |
| `AH_L30` | [ext_close − 30 min, ext_close) | the pulled window ending at its start |
| `PM` | [`ET_PREMARKET_OPEN`, `PM_CUT_HM`) on D1 | none (the session starts there; overnight quotes exist for 2 nights only) |
| `Q2_k` (k in `Q2_PRE_MIN`) | [ring − k min, ring), ring = `L._parse_at(alert.at)` | k < max: the earlier quotes of the same pulled window; k = max: none |
| `Q1` | each of `Q1_WINDOWS` on the sampled day | none (RTH, dense) |
Fetch plan per Q4 unit = ONE `fetch_windowed` call with four disjoint windows: `windows_for(D, rth_close, ext_close, edges=(L60 start, L30 start))` (3 windows) + `windows_for(D1, ET_PREMARKET_OPEN, PM_CUT_HM, edges=())` (1 window); `pages_per_window=Q.QUOTE_PAGES_PER_WINDOW`, `limit=Q.QUOTE_PAGE_LIMIT`, `timeout=Q.FETCH_TIMEOUT_SEC`, `max_429=daytrading.data._CB_TRIP_AFTER`. Per-window results are read from `PullResult.windows[i]` (never `covered`). Fetch plan per Q2 ring = ONE window [ring − max(`Q2_PRE_MIN`) min, ring) as an explicit ns pair; the three `Q2_k` are cut from it in memory. The wrong-session placebo pulls the SAME four windows on its session (identical recipe, carry included).

### 3.5 Features — exact calls
```python
# lib
def vec_book_lean(bid, ask, bid_size, ask_size) -> tuple:        # (lean float64 unrounded, micro, why int8)
    """numpy twin of orderflow.depth.book_lean, same rule order: one_side -> no_size -> crossed -> locked -> lean."""
def carry_of(ts_ns, bid, ask, bsz, asz, *, status: str, truncated: bool) -> Optional[tuple]:
    """The LAST quote (bid, ask, bid_size, ask_size) of the adjoining earlier window; None unless status == "ok" and not truncated and the window holds a row."""
def window_features(ts_ns, bid, ask, bsz, asz, w0_ns, w1_ns, *, truncated: bool, carry: Optional[tuple] = None) -> dict     # FEATURE_KEYS
```
- Only quotes with `w0 <= ts < w1` are read. A quote's state holds until the next quote or `w1`.
- **Carry-in [fixed: C9]:** with `carry` given, that quote's state (valid OR blank, read by `vec_book_lean` like any other) stands from `w0` until the first in-window quote; `carried_in = True`, `share_time_carried` = that span ÷ the window. With `carry=None` the time before the first in-window quote is `unknown` (rev-1 rule). A pulled window that is `truncated` (its END is missing, pages are ascending) or not `ok` gives NO carry. `carry=None` must reproduce the rev-1 numbers exactly (test). Every headline cell is re-run with carry off: `sens.no_carry`.
- Blank = `why != 0` (`one_side`, `no_size`, `crossed`, `locked`). "Wide" is NOT blanked with a typed cut: the spread is a feature, and every headline cell is re-run without the widest spread tercile of its date × bucket (`sens.no_wide`); the share of valid time with spread above `overnight.scan.QUOTE_SPREAD_MAX` (`overnight/scan.py:72`, by name) is reported.
- `FEATURE_KEYS` (all over VALID time unless said):
  `n_quotes, n_valid, n_one_side, n_no_size, n_crossed, n_locked, share_time_valid, share_time_unknown, share_time_carried, carried_in, quotes_per_min,`
  `lean_tw` (time-weighted mean lean), `lean_med`, `lean_last` (the standing valid quote at `w1`; None when `truncated` or the last state is blank), `lean_buy_share` (share of valid time with lean > 0.5), `imb_tw` (= 2·lean_tw − 1),
  `micro_dev_bps_tw` ((micro − mid)/mid), `mid_last` (the mid of the standing valid quote at `w1`, else None — the `sens.quote_base` price),
  `spread_pct_tw, spread_pct_med, share_time_wide`,
  `bid_sz_med, ask_sz_med, bid_sz_last, ask_sz_last, net_sz_med` (bid − ask), `bid_notional_med` (bid_size × bid), `bid_bin` (index of `bid_sz_med` in `SIZE_BIN_EDGES`), `bid_bin_share[5]`, `truncated`.
- A unit is read when `share_time_valid > 0` (rev 1's "≥ 2 valid quotes" is gone: with time weights one standing quote IS a reading; quote activity no longer selects the cohort). `sens.no_thin_quotes` = the cell without the bottom `quotes_per_min` tercile of its date × bucket.
- Normalised sizes (added by the CLI from bars and reference): `bid_sz_per_min_vol` = `bid_sz_med` ÷ (mean volume per traded RTH minute of D from `closed_slice`), `bid_sz_pct_float` = `bid_sz_med` ÷ float (today's float — NOT point-in-time; described only).

Point-in-time bars:
```python
def closed_slice(df_1m, cut_utc) -> pd.DataFrame:     # bars[:j], j = searchsorted(index, cut_utc - 1 min, side="right"): only minutes CLOSED by the cut
def bar_controls(df_d, df_d1, D, D1) -> dict           # CONTROL_KEYS
def check_no_leak(*, feature_ts_max, base_ts, last_closed_ts, outcome_ts_min, cut) -> None   # raises LeakError
```
- `CONTROL_KEYS` for AH features (cut = `ext_close` on D, all from `closed_slice(df_d, ext_close)`): `reg_close` (last RTH minute close), **`cut_px` [fixed: C1]** (the close of the LAST minute closed by the cut, any session — the last after-hours print; equals `reg_close` when the name never traded after hours: `cut_px_is_close`), `cut_px_age_min` (minutes from that bar's close to the cut), `price_bucket` (of `cut_px`), `rth_change_pct`, `rth_vol`, `ah_ret_pct` (`cut_px` vs `reg_close`), `ah_high_run_pct` (the 11-17 study's run), `ah_vol`, `ah_dollar_vol`, `ah_rvol` (= ah_vol / rth_vol).
- For PM features (cut = `PM_CUT_HM` on D1, from `closed_slice(df_d1, cut)` + D): `pm_last` (last PM close by the cut), `price_bucket` (of `pm_last`), `pm_ret_pct` (`pm_last` vs `reg_close`), `pm_vol`, `pm_dollar_vol`, `pm_rvol` (= pm_vol / rth_vol of D). **`pm_high` is NOT a control any more [fixed: C12]** — the only pre-market high in the study is the house engine's (§3.6).
- No band is read. If one is ever added it goes through `price_zones.compute(bars[:j], …, **demand_reentry.zone_geom())`.
- `gajjala_scan.last.*` and `max_change_pct` are end-of-day values → tags only, NEVER a control.
- **Leak rule [fixed: C1]:** `check_no_leak` asserts (i) every feature / control timestamp < the cut, (ii) the outcome BASE is the last closed bar at the cut (`base_ts == last_closed_ts`; an older base raises "stale base"), (iii) every outcome timestamp ≥ the cut. Tests move the cut by one bar and swap the base for `reg_close` on a name that traded after hours — both raise.

### 3.6 Outcomes (D1 only, after the cut)
`OUTCOME_KEYS`:
- **AH-feature cells — measured from `cut_px` [fixed: C1]:** `nd_high_vs_cut_pct` (max RTH high of D1 vs `cut_px`), `gap_vs_cut_pct` (D1 09:30 open vs `cut_px`), `ran_aplus` (`nd_high_vs_cut_pct` ≥ `WC.RUNNERS_SEAT_APLUS_PCT`), `ran_scan` (≥ `GC.SCAN_MIN_CHANGE_PCT`), `ran_his40` (≥ `WC.RAN_MIN_PCT`), `ran_task20` (≥ `TASK_RUNNER_PCT`, described only), `nd_oc_pct`, `nd_open_to_low_pct`, `nd_open_to_high_pct`.
  DESCRIBED ONLY, never in a word (the base sits before the cut — a name +30 % after hours "ran" on paper while the buyer at the cut lost): `nd_high_vs_close_pct`, `gap_pct`, `ran_*_vs_close` — printed because +25 / +40 are house numbers "vs the prior close" (`sens.vs_close_described`). `sens.quote_base` re-reads the before-costs cell from `mid_last` of `AH_L30` (the standing quote at the cut) on the units that have one.
- PM-feature cells: the from-the-open outcomes only (`nd_open_to_high_pct`, `nd_oc_pct`, `nd_open_to_low_pct`; `ran_*` = `nd_open_to_high_pct` ≥ the bar) — the gap is already in the PM price.
- `T_OPEN` (described, no word, no R — GG takes no trade in the first `NO_TRADE_AFTER_OPEN_MIN` minutes): buy the D1 09:30 open, exit the regular close: `net_pct = DV.net_pct(close, open)`.
- `T_PMH` (the after-costs verdict cell), all through house engines:
  1. `bars = L.bars_from_frame(df_d1)`; **`pmh = CTX.pm_levels_for(df_d1, D1)["high"]` [fixed: C12]** — the full pre-market (04:00 → 09:30), the house engine; None → `no_pm`. It is known at 09:30 and the fill window opens at `GC.LEDGER_FILL_FROM_ET`, so it is point-in-time for the trade in the AH cells and the PM cells alike. The frame handed to it has a NAIVE-UTC index (§6.17).
  2. Break bar `b` = the first `(label, o, h, lo, c)` of `BR.buckets(bars)` with label after the open, `BR.over(o, h, c, pmh, mode=BR.BODY)` and its entry minute (first 1-min bar starting ≥ label + `L.SETTLE`) inside `L.fill_window(D1)` — the same conditions `_grade_body` applies (`ledger.py:612-626`).
  3. Stop = the low of the bucket immediately before `b` (GG E3). `L.plan_of(pmh, stop)` must be `L.PLANS[0]`, else `no_plan` (counted).
  4. `g = L.grade({"at_utc": b_label, "trigger": pmh, "stop": stop, BR.STAMP_KEY: BR.BODY}, bars, L.session_bounds(D1, b_label), GC.LEDGER_HORIZONS[0])` → fill = the next minute's open, +`LEDGER_R_MULT` R before the stop, same session. A test pins that the grader confirms on bar `b`.
  5. `filled = g["entry"] == "filled"`; `risk = g["r"]`; exit px = stop (loss) / `target_px` (win) / last close (open); `r_gross = (exit − fill)/risk`; `r_net = DV.net_pct(exit, fill)/100 × fill / risk`; `thin = risk/pmh×100 < GC.LEDGER_MIN_R_PCT`; `win15 = RSEAT.from_trigger(bars, D1, b_label, pmh)["passed"]`; `best_r = best_pct/100 × fill / risk`.
  Reported per cell AND per arm: fill rate, stop-out rate (losses / filled), `r_net` per unit (not filled = 0 R — the skip baseline) and per filled trade, `r_gross` per fill, medians beside means, thin-R trades named, and a second cost line charging the measured half-spread of the entry minute (`sens.real_spread`, reported, never the verdict).
- Q2 outcomes per ring, from the stored `same` block and bars: `filled` (`same.entry == "filled"`), `stopped` (`same.outcome == "loss"`), `risk` = `same.r` when present else `alert.r`, exit px = `alert.stop` (loss) / `same.target_px` (win) / `fill_px × (1 + close_pct/100)` (open), `r_gross = (exit − fill_px)/risk`, `r_net` via `DV.net_pct(exit, fill_px)`, `thin` (`alert.thin`), `win15` = `RSEAT.from_trigger(bars, same.end_date, at_utc, alert.trigger)["passed"]` recomputed for EVERY row, `best_r`.

### 3.7 Statistics (numpy only)
**Labels.** 1 = top tercile of the feature, 0 = bottom tercile, middle out. Tercile edges are cut **per price bucket** (Q2: the bucket of `alert.trigger`) on IS and frozen [fixed: C5 — best-bid shares are 500–1,450 under $2 and 100–300 at $5+; one global edge would put each bucket in one arm].

**Strata [fixed: C2, C5]** (`lib.strata_of(df, cell_id)`, through `RS.assign_cells`):
| cells | strata | measured contributing share (§1.5) |
|---|---|---|
| Q4-AH, Q4-PM (lean) | date × price bucket | 91–96 % |
| Q5-AH, Q5-PM (size) | date × price bucket × `Q5_PRICE_RANKS` price halves (of `cut_px` / `pm_last`, ranked inside date × bucket) | 74–87 % |
| Q2-L | date × kind × `alert.rang` | ≈ 84 % pooled (potentials 91 %, A+ 46 %) |
| Q2-S (size) | date × kind × `alert.rang` × `Q5_PRICE_RANKS` halves of `alert.trigger` | printed |
Return, RVOL and $ volume are NOT strata any more (date × bucket × 3 × 3 kept 17–36 % of the cohort); they are the controls gate below.

**Contributing units [fixed: C2].** `lib.contributing(strata, label) -> bool mask` = the unit sits in a stratum holding BOTH arms (pinned: `(mask & (label == 1)).sum() == w.sum()` of `RS.cell_contrast`). EVERY count that feeds a floor, a word or a printed `n` is taken on contributing units: `contrib_top`, `contrib_bottom`, `dates_contrib` (dates with w > 0), `symbols_contrib`, `filled_contrib_top / _bottom`; `contrib_share` = contributing ÷ labelled is printed in every CELL beside the raw labelled counts.

**Effect and intervals.** `num, w = RS.cell_contrast(date, strata, label, y, n_dates)`; effect = `RS.pooled(num, w)`. Date-clustered CI: `RS.boot_draws([(num, w)], RS.DRAWS_DEFAULT, SEED)` → `RS.ci_of`. Symbol-clustered: the same unit contributions (`lib.unit_contrib`, pinned equal to `RS.cell_contrast` when summed by date) summed by symbol, same bootstrap. **The wider interval decides.** The two-way `HBS.weights` interval is printed beside. MDE = (z_{1−ALPHA/2} + z_{POWER}) × the wider bootstrap SE, on every cell.

**Shuffle p [fixed: C7].** Worlds = `RS.shuffle_lifts(date, strata, label, y, n_dates, SHUFFLE_DRAWS_PRIMARY, SEED)` (labels shuffled inside each date × stratum block, arm sizes kept). **p = (1 + #{worlds with |effect*| ≥ |effect|, NaN worlds counted in}) / (worlds + 1)**, two-sided. `survives_family` = p ≤ `ALPHA / FAMILY_N` (0.05 / 12 = 0.00417; reachable: 1 / 2001 = 0.0005). The band [2.5, 97.5] of the worlds is printed.

**Halves [fixed: C8].** For each half: effect on that half's units (IS-frozen edges) and a permutation p from the same shuffle restricted to the half (`perm_p`). No bootstrap decides a half.

**Controls gate [fixed: C2, C5]** — "beyond price and volume":
- (a) rank regression, `np.linalg.lstsq`: y = the outcome's rank inside its date (0–1), x = the feature's rank inside its date × bucket (0–1), controls = return (`ah_ret_pct` / `pm_ret_pct`; Q2: none), log1p RVOL, log $ volume, **log price**, `spread_pct_tw`, price-bucket dummies, date fixed effects (by demeaning inside date). CI of the x coefficient by date bootstrap of the per-date normal-equation blocks (`RS.DRAWS_DEFAULT`, `SEED`). Ranks, so no winsor cut is typed and a −64R trade cannot carry it.
- (b) matched twins — each top-tercile unit paired without replacement with the nearest bottom/middle unit on the same date and price bucket by standardised (return, log RVOL, log $ volume, log price); no caliper, the balance table (standardised mean differences) is printed.
- The gate passes when (a)'s coefficient is on the effect's side with a CI clear of zero AND (b)'s effect is on the same side. Fails → reason `proxy_of_controls`.

**Wrong-session placebo [fixed: C10].** The same name's same-clock windows on one seeded prior session inside the cohort span and within `PLACEBO_LOOKBACK` market days where the name was NOT a Tier A member (stage `placebo`; a unit with none → `no_placebo_session`, counted). The placebo CELL is computed exactly like the real one (the unit keeps its own outcome and strata, the feature comes from the wrong session). `state`:
- `name_trait` — the placebo's wider CI is clear of zero on the real effect's side (the lean is which stock it is, not what the book did that night). Checked first.
- `ok` — POWERED and not a name trait: placebo `contrib_top` and `contrib_bottom` ≥ `EX.MIN_BUCKET_N`, placebo `dates_contrib` ≥ `EX.MIN_BUCKET_N`, and placebo MDE ≤ |real effect| (had the wrong day carried the same effect, it would have shown).
- `unpowered` — otherwise: a floor or the MDE bar fails. An unpowered placebo can never confirm (rev 1 let "did not separate" pass by default).
`real_minus_placebo` with its CI (one shared `RS.boot_draws` index matrix) is printed, decides nothing.

**After-costs extras [fixed: C3, C5]** (R cells: `T_PMH`, ledger rows):
- `per_fill` — the same contrast on FILLED units only, net R (strata and contributing recomputed on the filled).
- `gross_per_fill` — the same on gross R.
- `top_arm` — the top arm's OWN mean `r_net` per unit and per fill over its contributing units, each with the wider date / symbol CI; `bottom_arm` beside.

**Gates** (`lib.gates(cell) -> dict`, one bool or state per name; `side` = before / after):
| gate | passes when |
|---|---|
| `floor` | `contrib_top` and `contrib_bottom` ≥ `EX.MIN_BUCKET_N`; `RS.verdict(dates_contrib, ci)` is not `too_small`; R cells also `filled_contrib_top / _bottom` ≥ `EX.MIN_BUCKET_N` |
| `sep[side]` | `RS.verdict(dates_contrib, wider CI)` == `separates` AND `survives_family` |
| `halves[side]` | effect_IS, effect_OOS and the full effect share one sign AND `perm_p` of OOS ≤ `ALPHA` |
| `controls[side]` | the controls gate above |
| `placebo[side]` | state `name_trait` / `ok` / `unpowered`, read on the outcome of the side being judged |
| `fill` (after) | `per_fill` on the effect's side, wider CI clear of zero |
| `gross` (after) | `gross_per_fill` on the effect's side, wider CI clear of zero |
| `abs` (after) | `top_arm.r_net_per_unit` CI lower bound > 0 AND `top_arm.r_net_per_fill` CI lower bound > 0 |

**Word per primary** (`lib.word(gates) -> (word, reasons, would_be)`; direction = "more on the bid → better"; first match wins):
| order | word | rule |
|---|---|---|
| 1 | `TOO_SMALL` | `floor` fails |
| 2 | `EDGE` | after: `sep` ∧ `halves` ∧ `controls` ∧ `fill` ∧ `gross` ∧ `abs` ∧ placebo `ok` |
| 3 | `SEPARATES, STILL LOSES` | as 2 with `abs` failing — the top arm loses less, and still loses |
| 4 | `FEWER TRADES ONLY` | after: `sep` ∧ `halves`, and `fill` fails — the per-unit gap is the fill rate (top 20 % filled at −1R vs bottom 40 % at −1R reads +0.2R per unit) |
| 5 | `BEFORE-COSTS ONLY` | before: `sep` ∧ `halves` ∧ `controls` ∧ placebo `ok` |
| 6 | `NOT CONFIRMED` | rule 2, 3 or 5 holds once the placebo `unpowered` is accepted in place of `ok`; `would_be` names the word it could not confirm |
| 7 | `INVERTED` | the before cell, or `gross_per_fill`, clears `sep` on the OTHER side. A net-only inversion (gross not inverted) is NOT this word: `NULL` + reason `cost_model_only` (C5: the house cost is −1.7R at $0.30 and −0.31R at $1.90 at a 4 % risk) |
| 8 | `NULL` | otherwise; `reasons` lists every gate that failed (`family_fail`, `oos_fail`, `proxy_of_controls`, `name_trait`, `cost_model_only`, `top_arm_not_positive`, …) |
Q-level verdict = the weaker of its two primary words by `WORDS` order; both cell words are always printed beside it. Everything not in the table below is SECONDARY: printed with CIs and contributing counts, no word above "described".

**Family [fixed: C7]:** six primaries × two outcomes = `FAMILY_N` 12 tests.
| id | feature (top vs bottom tercile) | before-costs outcome | after-costs outcome |
|---|---|---|---|
| Q4-AH | `AH_L60.lean_tw` | `nd_high_vs_cut_pct` | `T_PMH.r_net` per unit |
| Q4-PM | `PM.lean_tw` | `nd_open_to_high_pct` | `T_PMH.r_net` per unit |
| Q5-AH | `AH_L60.bid_sz_med` | `nd_high_vs_cut_pct` | `T_PMH.r_net` per unit |
| Q5-PM | `PM.bid_sz_med` | `nd_open_to_high_pct` | `T_PMH.r_net` per unit |
| Q2-L | `Q2_5.lean_tw` | `win15` rate | ledger `r_net` per ring |
| Q2-S | `Q2_5.bid_sz_med` | `win15` rate | ledger `r_net` per ring |
Secondary: AH_ALL, AH_L30, `lean_last`, `net_sz_med`, spread, the binaries, Q2_1 / Q2_15, per price bucket, 🧠 alone, A+ alone (fixed TOO_SMALL), and **`bid_notional_med` in place of `bid_sz_med` for Q5-AH / Q5-PM / Q2-S** (the $ version of the size cells, C5).

**Q5 specifics [fixed: C5].** The curve — per `SIZE_BIN_EDGES` bin AND per price bucket: n, contributing n, mean and median outcome, CI, gross and net R — for `bid_sz_med` and `net_sz_med` in shares, and for $ notional, × average 1-min volume and % of float in quintiles (5 bins, IS-frozen). **Boundary test at his number:** the contrast of [1,000, 5,000) vs [500, 1,000) inside date × price bucket × price half, set beside the three other adjacent-bin contrasts and the difference between them (bootstrap); "in the 1000s marks a break" only if the 1,000 boundary separates AND exceeds the other steps; each step carries its contributing counts and reads TOO_SMALL under the floor (expected above $2, where 1,000-share books barely exist). **Proxy test:** the same contrasts with `ah_dollar_vol` (or `pm_dollar_vol`) terciles added to the price-ranked strata, and once more with `TERCILES` price ranks — if the step vanishes, size is a stand-in for price / liquidity. Monotone trend: Spearman rank correlation (numpy ranks) inside price bucket with a date-bootstrap CI. Every R number is printed gross beside net.

**Q2 placebo.** `Q2_PLACEBO_DRAWS` seeded random minutes of the same name, same date, same `alert.rang`, ≥ max(`Q2_PRE_MIN`) min from the ring, features over the same lengths (one extra window each); (i) ring vs random minute — is the book different before a ring at all; (ii) the random-minute feature in place of the ring's = Q2's wrong-session placebo for the gates (same `ok` / `unpowered` / `name_trait` states).

**Q1 [fixed: C7, C8].** 1-second grid, state = the quote standing at each second; per horizon h and price bucket: mean signed mid move in half-spread units by lean tercile, sign hit rate, and the TAKER return in bps (lean top tercile: buy the ask at t, sell the bid at t+h; bottom tercile: the mirror; the two pooled) — the after-costs cell. `Q1_FAMILY_N` = 16 taker cells. **The Bonferroni statistic is the one-sided cluster-bootstrap p of the mean taker return: p = (1 + #{draws ≤ 0}) / (draws + 1)**, draws = `RS.DRAWS_DEFAULT`, once by date and once by symbol, the larger p decides; the bar is `ALPHA / Q1_FAMILY_N`. Word: EDGE only if a taker cell clears the bar with ≥ `EX.MIN_BUCKET_N` date clusters AND its mean taker return is above zero in each date half (a sign read; no half bootstrap); else NULL / TOO_SMALL.


### 3.10 Analyst choices (each one written into `MEASURED.analyst_choices`; none is a product rule)
- A1 RVOL = extended-session volume ÷ the SAME day's RTH volume (`ah_rvol`, `pm_rvol`); no 20-session baseline was pulled.
- A2 Floors = the house `RS.verdict` (≥ `MIN_BUCKET_N` contributing date clusters, full sample) plus ≥ `MIN_BUCKET_N` CONTRIBUTING units and filled trades per arm; the wider of the date and symbol intervals decides. [C2]
- A3 Tier A is extended back to 10-13 with the 11-14 on-disk dump, de-duplicated by (date, symbol) (dump rows carry no `last` block; dates 11-09 → 11-13 use the live collection while it still holds them, else the dump). [C4]
- A4 `T_PMH` risk = GG E3 prior-bar low; trigger = the house pre-market high; a unit with no fill counts 0 R in the per-unit number. [C12]
- A5 "Wide" quotes are not blanked by a typed cut; the widest spread tercile is removed as a sensitivity.
- A6 The last quote of the adjoining pulled window is carried in (`ok`, not truncated); `sens.no_carry` is the rev-1 rule. [C9]
- A7 A unit's lean = the time-weighted mean over valid time (not a mean over quote updates).
- A8 Float = today's value, described only.
- A9 Next-day high = RTH highs (his +40 % rule reads "peak not premarket"); the 04:00–20:00 high is the sensitivity `rth_ext_high`.
- A10 Primary windows: `AH_L60`, `PM`, and 5 minutes before a ring (the middle of the task's 1 / 5 / 15).
- A11 Strata = date × price bucket (size cells: × `Q5_PRICE_RANKS` price halves); terciles per price bucket; return / RVOL / $ volume / price enter through the controls gate (rank regression + twins without a caliper). [C2, C5]
- A12 `SEED`, `POWER`, `Q2_PLACEBO_DRAWS`, `PLACEBO_LOOKBACK`, `Q1_WINDOWS`, `Q1_PER_BUCKET`, `Q5_PRICE_RANKS`; bootstrap draws and shuffle worlds = `RS.DRAWS_DEFAULT` (2,000 — the 11-17 study used 20,000); family = 12. [C7]
- A13 Overnight 20:00–04:00 dropped (2 nights); D = 2026-12-08 not read; Tier B frozen, not pulled. [C8]
- A14 The clock guard is the house 09:00–16:30 ET refusal (stricter than the task's 09:30–16:00).
- A15 One count per (date, symbol, kind) for rings; first by `alert.at` — stricter than `ledger.dedupe_trades`, which can count a second, separate trade the same day.
- A16 "Ran next day" in a WORD is measured from the last price at the after-hours cut, not from the regular close; the vs-close numbers are printed as described. [C1] → HIS CALL 6.
- A17 A half is read by sign + permutation p; the house cluster floor is applied to the full sample only. [C8]
- A18 The word ladder of §3.7 (eight words) and the rule that an after-costs word needs the gross contrast on the same side. [C3, C5]


## 7. HIS CALL (never decided here)
1. **What "orders in 1000's" meant on his screen** — the best bid alone, or the stack he sees across levels / venues. Ask BEFORE the pull if he is reachable (critique H2). Not blocking: Q5 reads the same quotes as Q4, zero extra pulls. If he means the stack → Q5's word becomes UNTESTABLE on history and the best-level numbers stay as "described" (the probe says the best-level number is mostly price: 1,000+ only on names ≤ $0.61).
2. **Order of work** (critique H1). His relayed asks are the volume floor and the 3-base warning (`volbase`); the order-book check is on record only in the 12-08 17:15 note. Planner default: `volbase` owns the study-container slot first; this study's stage 0 (cohort freeze, no quote pull) runs tonight because of the TTL; ≈ 65–80 min of quote pulls on the shared key follow. His word reorders or stops it.
3. **Tier B quote pull** (after-hours candidates, ≈ 45 min on the shared key): 20 sessions can only ever read "described". Default: NOT pulled; membership frozen tonight so the option survives the TTL.
4. Record the IBKR book (levels 2–20) at the close, pre-market or at A+ rings for a forward test — the only way to test walls, refills, pulls. His open Q9 ledger call; licence = display use.
5. Massive "Imbalances Expansion" (opening / closing auction imbalance feed) — a subscription change; and whether a socket probe is allowed at all.
6. Which bar means "runs next day": +15 % (his A+ win), +20 % (workflow text, no house constant), +25 % (GG scanner), +40 % (his 11-22 rule) — all four are printed. AND from where: the words here measure from the last price at the after-hours cut (what a buyer at the cut could get); his +25 / +40 read "vs the prior close" and are printed as described. Only he picks the one that counts.
7. The R unit of the PM-high entry (stop = low of the prior 5-min bar, GG E3; trigger = the full pre-market high) — accept, or name another; and whether an at-the-open entry should carry a stop at all (GG takes none in the first 15 min).
8. If any cell reads EDGE, NOT CONFIRMED, SEPARATES STILL LOSES or BEFORE-COSTS ONLY: whether anything follows (default: nothing ships; at most a forward read, OFF).
9. Keeping history: a nightly dump of `gajjala_scan` / `gajjala_post` past the 30-day TTL (a retention change), and a monthly re-run on fresh sessions (the only route to an OOS half above the house floor).
10. Run the registered 11-17 after-hours OOS read first, or accept that this study reads the same next-day sessions for a different feature.
11. An overnight (20:00–04:00) book study once ≥ 30 nights exist.
12. Real measured spread as the verdict cost model (today: house 0.10 % + $0.01 a side; the measured half-spread is printed beside) — his open 11-25 call. It matters most here: under $1 the house cost alone is −0.5R to −1.7R.
13. The 📖 Book lean strip's UNMEASURED tag — reword only on his word once this study has a result.

Planner did (rev 2, read-only): hashed and counted the dump; two sub-second Mongo count reads in the live api container; re-ran the critic's strata simulation with the repo engine (`scratchpad/bookedge/planner_rev/strata_rev.py`). Planner did NOT: write any repo file, run any study container, pull any quote page, touch IBKR / the depth container, write Mongo, or re-run the critic's 24 quote probes (taken as reported).
