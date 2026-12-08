# Resilience traits study — pre-registration (2026-12-07)

Committed BEFORE any non-smoke `analyse` run. Source: the study design (revision 2 + audit fixes), sections 3.0–3.9 and 3.14, plus the revision log and the audit-fix notes.

**Disclosed:** the 2026-10-06 → 2026-11-20 leg was seen first (it is the sell-off the ask was about); it is the in-sample leg. Every verdict requires the earlier legs (out of sample) to agree.

**Disclosed audit leftovers (LOW, not fixed before the run):** (1) `stitch_renames` rebase double-applies when a split is dated on the new ticker's first session (GRPH→LENZ, HUGE→QNTM refused as scale; KTRA→HURA keeps a false +67% day; HURA fails the dollar-volume floor). (2) `split_events` drops 41 splits recorded under the old ticker and executed on the new ticker's first session; measured member impact: 1 member (SESN/CARM) in the 2022-01-03 legs and 1 in each of 3 placebo tiles.

## Revision 2 - what changed, against `<STUDY>/critique.md`

C1..C12 = the critique's findings in its own order. Each change is tagged in place as `[fixed: C#]`. **Rejected: none.** One addition of my own, from re-running the critic's simulation, is tagged `[added: sim]`.

| # | sev | status | the change | where |
|---|---|---|---|---|
| C1 | HIGH | [fixed: C1] | The verdict no longer reads "matched sell-off minus matched placebo". Per trait the session contrast is fitted on SPY's return of that session, separately for sell-off and placebo sessions, inside the same bootstrap; the verdict reads the two intercepts, `a_S - a_P`; `b_S - b_P` is printed as "beta changed in the sell-off". The empty-world test estimates beta from 252 simulated sessions and finds its legs with `selloff_legs`. | 3.6, 3.6b, rt-stats |
| C2 | HIGH | [fixed: C2] | The after-the-low word reads the fitted series counted from `confirmed_on`; every from-the-low line is description. Forward sessions inside a later lowest-tier leg are flagged and a line without them is printed; a forward window stops at the next anchor; placebo anchors are thinned to at least H sessions apart, so no session is counted twice. Only the primary horizon carries a word. | 3.2, 3.7 |
| C3 | MED | [fixed: C3] | `general_trait` needs the same conditions as `selloff_specific` (earlier legs alone, every year, one leg left out, the family bound, the clean set). The names file states it is read on a day that is not a sell-off start. | 3.6, 3.9 |
| C4 | MED | [fixed: C4] | Date halves are gone. A verdict needs the sign in every calendar year that holds an earlier leg, and with any one earlier leg left out; `too_small` also when the earlier legs sit in fewer than 2 years. Legs and tiles are printed per year, with a placebo line restricted to the legs' years. | 3.2, 3.6 |
| C5 | MED | [fixed: C5] | `bins_known` (an unknown gets no bin) and `contrast` (a row with a missing return, label or cell is dropped) wrap the two house helpers; one negative test each. | 3.3, 3.6, rt-rows, rt-stats |
| C6 | MED | [fixed: C6] | Every trait carries `cohort` (`point_in_time_listed` or `survivors_only`) and `n_unknown` in the literal and on its table line; `joint` keeps unknown rows with an "unknown" dummy. | 3.3, 3.6, 3.10 |
| C7 | MED | [fixed: C7] | A name that stops trading stays in the verdict panel up to its last print (masked after). The after-the-low group tables are three: dropped, carried flat, and total loss (-100%) for ended names that were not pinned. | 3.4, 3.5, 3.7 |
| C8 | LOW | [fixed: C8] | Renames are stitched on `share_class_figi` from the dated type maps already fetched (no extra call): one row per company across a ticker change. | 3.1, 3.3 |
| C9 | LOW | [fixed: C9] | Verdict clean = `clean_ex_ante` (`pinned_at_start`, `pre_window_crash` only). The outcome-selected set is `clean_ex_post`: printed, labelled biased, never a condition. | 3.5, 3.6 |
| C10 | LOW | [fixed: C10] | Both fixes: the prereg is committed before any `analyse` run, and a `--limit` run prints no contrast, interval or verdict and writes no table. | 3.12, rt-main |
| C11 | LOW | [fixed: C11] | The family is fixed before any outcome is read (11 price traits + one slot per sector of the sector map + 3 fund slots = 25 today) and the bound is `p x family size`. Holm step-down is dropped: even with a fixed size a later small p-value moves an earlier trait one rank down to a smaller multiplier, so a price verdict could still flip when the fund stage lands. | 3.0, 3.6 |
| C12 | LOW | [fixed: C12] | `H_FWD == (10, 21, 40, 63)`, `RET_6M == 126` are pinned as literals by test. The split basis is checked over the whole fetched range against the provider's split table (names no longer listed included), not only against the 2024-12+ cache. | 3.0, 3.1, rt-data |

The critique's "owner's call, not defects" items stay in section 7: the 5% tier's source (7.4), the pin rule (7.2), the pre-crash pairing (7.3), the fund stage's calls on the shared key (7.7).

Re-run before revising (read-only, the worktree's venv, nothing written to the repo):
- The critic's script reproduces its table exactly: 17 of 30 seeds usable; `beta_low` -2.29 / +0.78 / -2.63 pp; `sigma_low` +3.28 / -1.05 / +4.06 pp; `hardest_hit_lead` in 9 of 17.
- Extended to seeds 1-200 = 102 empty worlds (>= 4 legs and >= 3 tiles, nothing planted, beta estimated on 252 sessions, 1,000 draws), with the fitted rule of 3.6 / 3.7:

| read | `specific` interval excludes 0 | + sell-off interval, earlier legs alone, every earlier leg's own sign | + the x26 family bound |
|---|---|---|---|
| `beta_low` | 7 of 102 | 2 | 0 |
| `sigma_low` | 7 of 102 | 0 | 0 |
| `ret12m_high` | 7 of 102 | 3 | 0 |
| after the low, 21 sessions from the confirmation day | 12 of 102 | 4 | (the word has no family bound) |
| after the low, 63 sessions from the confirmation day | 10 of 102 | 5 | |

- In-window: the full rule fired 0 times in 306 reads. After the low: the word still appears in about 4 of 102 empty worlds, because its interval is too narrow. Measured on 113 worlds: the fitted intercept has no bias (mean -0.04 pp) but its spread across worlds is 0.84 pp against a mean bootstrap spread of 0.70 pp (with the TRUE betas: 0.90 against 0.68). Blocks of 5 inside a 21-session window understate the spread by about a fifth; this is not beta and the fit does not cure it. `[added: sim]` -> 3.6b: the rule's own count in empty worlds is computed at run time, stored in the artifact, and printed beside the after-the-low word; the word also needs every confirmed leg's own sign (3.7).
- Tested and NOT adopted (no real gain on the same worlds): one slope per window instead of one per set (`specific` excludes 0 in 7 against 9 of 56); blocks that wrap around inside the window (10 against 12 of 102).

## Audit fixes 2026-12-07 (code follows these; the sections below are otherwise unchanged)

- 3.1 `validate_against_cache`: days strictly BEFORE the as-of (the cache can hold a partial in-session as-of bar), and each name is read on the row that carries its ticker today (the stitched company row). The 99-in-100 gate is unchanged.
- 3.1 `stitch_renames(store, maps, splits)`: the old ticker's bars (o/h/l/c, volume inversely) are put on the basis of the new ticker's splits executed after the switch day (and before a later map that stops carrying the company under that ticker), then the 5x check runs. The overlap test reads the old row only on sessions `e+1 .. the later map's session`; if the old string trades again after that (reused, FB from 2025-06-26), the company's sessions `<= e` move to a NEW row and the string keeps the reuse. The fetch stage reads the split table before stitching and stores it in `bars.npz`.
- 3.1 placebo tile map: the latest map dated on or before the tile start (not "nearest"); a start before every map takes the earliest map.
- 3.3 step 1: the type is tested before the row (`no_bars` = a CS/ADRC ticker never stored). Step 3: the `MIN_PRICE` floor reads the close as it printed = adjusted close x prod(split_to / split_from) of the row's splits executed after that session.
- 3.10 limits: two lines added (non-split corporate actions read as crashes; the contamination flags miss most of the owner's hand list on the 2026-10-06 leg).
- Not changed (designer's / owner's call): `verdict_of` checks `clean_ci`, not `clean_specific_ci`.


## 3. Design

Five modules under `backend/scripts/`, one concern each: `resil_traits_data.py` (bars, calendar, legs, tiles, renames, split check), `resil_traits_rows.py` (cohort, features, outcomes, flags, panels), `resil_traits_stats.py` (contrasts, fit, bootstrap, verdicts, the empty-world run, the literal), `resil_traits_fund.py` (filed cash), `resil_traits_study.py` (the CLI). None imports `supply_demand.key_levels` directly (`tests/test_key_levels.py::test_import_guard_display_only`).

### 3.0 Constants (all live in `resil_traits_data.py`; the other modules import them by these names)

```
STUDY = "resil_traits_2026_12_07"
BENCH = RES.BENCH                        QQQ = HB.QQQ_ETF
BETA_N = BETA.BETA_LOOKBACK              SIGMA_N = RES.VOL_AVG_BARS        FEATURE_END_OFFSET = HBS.FEATURE_END_OFFSET
RET_3M = RT.WINDOW_MED                   RET_6M = 2 * RT.WINDOW_MED        RET_12M = BETA.BETA_LOOKBACK
H_FWD = (2 * RT.WINDOW_FAST, RT.WINDOW_SHORT, 8 * RT.WINDOW_FAST, RT.WINDOW_MED)      H_PRIMARY = RT.WINDOW_SHORT
MIN_PRICE = SF.MIN_SHARE_PRICE           MIN_DVOL = HP.MIN_DOLLAR_VOL_USD  TYPES_OK = GC.SCAN_INSTRUMENT_TYPES
PRECRASH_DROP_PCT = D10.THRESHOLD_PCT    PRECRASH_LOOKBACK = RT.WINDOW_SHORT   PIN_MIN_SESSIONS = RT.WINDOW_FAST
JUMP_SENS = {"episodic_pivot_gap": EP._MIN_GAP_PCT, "drop10": D10.THRESHOLD_PCT, "gg_scanner": GC.SCAN_MIN_CHANGE_PCT}
DRAWS = RS.DRAWS_DEFAULT   CI_PCT = RS.CI_PCT   BLOCK = HBS.BLOCK_LEN   BETA_BINS = RS.BETA_BINS   SIGMA_BINS = RS.SIGMA_BINS
MIN_SESSIONS = MIN_BUCKET_N
SPLITS_URL = SC.BASE_URL + SC.SPLITS_PATH    SPLITS_PAGE_LIMIT = SC.CA_PAGE_LIMIT    SPLITS_MAX_PAGES = GC.TYPES_MAX_PAGES      # [fixed: C12]
PRICE_TRAITS = ("beta_low", "sigma_low", "cap_large", "dvol_high", "ret3m_high", "ret6m_high", "ret12m_high", "rs_high", "near_high", "stage2", "tt_pass")
FUND_TRAITS = ("net_cash_pos", "fcf_pos", "both_cash_pos")                                                                   # [fixed: C11]
```
(`MF` = `sepa.massive_fundamentals`, `CR` = `sepa.capital_returns`, `PCU` = `catalysts.promo_curate`, `RES` = `chart_maps.resiliency_tab`, `HB` = `chart_maps.high_beta_tab`, `BETA` = `sepa.beta`, `HBS` = `scripts.high_beta_study`, `RS` = `scripts.resiliency_study`, `RT` = `rotation.tracker`, `SF` = `trading.safety_floor`, `HP` = `supply_demand.hot_pullback`, `GC` = `chart_maps.gajjala.constants`, `D10` = `chart_maps.drop10_tab`, `EP` = `setups.episodic_pivot`, `SC` = `short_interest.ssr_corp`, `MIN_BUCKET_N` from `scripts.explosive_study`.)

**Every number typed in this study, with its source** (a test asserts each imported constant still equals its source object, and that the five modules define no other upper-case numeric constant than the rows below):

| name | value | source |
|---|---|---|
| `TIERS` | `{"pullback": 5.0, "correction": 10.0, "bear": 20.0}`, `PRIMARY_TIER = "correction"` | 10 and 20: FINRA / Schwab / Investor.gov (1.6). 5: TLSW p.164 calls 3-5% pullbacks minimal, so a leg deeper than 5% is past that - my reading, no source states 5 as a threshold (HIS CALL 4) |
| `BOOK_DD_MULTS` | `(2.0, 2.5, 3.0)` | TLSW p.211, TTLAC s7 ebook p.119 |
| `BOOK_NEAR_HIGH_PCT` | `15.0` | TLSW p.185 |
| `BOOK_OFF_RADAR_PCT` | `60.0` | TTLAC s7 ebook p.119 |
| `TERCILES` | `3` | the brief ("held-tercile") |
| `SEC_LAG_Q`, `SEC_LAG_FY` | `45`, `90` days | SEC (1.4); `resil_traits_fund.py` only |
| `RS_GATE` | `70` | `sepa/scanner.py:607` - pinned by a source test, see 3.3 |
| `FETCH_FROM` | `"2020-12-01"` | a data range, not a rule: it leaves about 274 sessions before the 2022-01-03 SPY peak, and a leg needs 254 closes |
| `SEED` | `20261207` | the study date, like the two prior studies |
| `SIM_WORLD` | `{"days": 1514, "names": 900, "calm": (0.0009, 0.0070), "stress": (-0.0035, 0.0170), "enter": 0.992, "leave": 0.965, "beta": (1.05, 0.45, 0.1, 2.6), "sigma": (0.008, 0.012, 0.006, 0.006), "min_legs": 4, "min_tiles": 3}` | the critic's empty world, `<STUDY>/critic/critic_sim.py:13`, `:72-86`. Synthetic data for 3.6b and the negative tests, not a rule; `resil_traits_stats.py` only |
| `SIM_SEEDS` | `200` | this revision's run: seeds 1-200 gave 102 usable worlds |

`H_FWD` reads 10 / 21 / 40 / 63 sessions: 10, 21, 63 are the brief's; 40 = the book's "8 weeks" (TLSW p.167). A test asserts the literals `H_FWD == (10, 21, 40, 63)`, `RET_6M == 126` and `(RET_3M, RET_12M) == (63, 252)`, so a change in the tracker's windows breaks the test instead of silently moving the study [fixed: C12].

### 3.1 Data (`resil_traits_data.py`)

All of it read-only: `RS.block_writes()` is the first call of every stage; `RS.ATTEMPTED` is stored in every output.

```
def session_days(key, start, end) -> list[str]
```
ONE `prices._fetch_massive(BENCH, "max", start=start, end=end)` call; its index dates are the calendar (no holiday calls).

```
def fetch_grouped(day: str, *, http=None, key=None) -> Optional[dict]
```
GET `GROUPED_URL.format(d=day)` with `{"adjusted": "true", "include_otc": "false"}` (the screen's params). Returns `{TICKER: (o, h, l, c, v)}`, dropping any bar with a non-finite field or `c <= 0 or o <= 0 or v <= 0` (the `_fetch_massive` guard, `prices.py:333`). A status in `MF.RETRY_STATUSES`: sleep `MF.BACKOFF_SEC` doubled per attempt, up to `MF.MAX_ATTEMPTS` tries (`massive_fundamentals.py:298-300`). Any other failure returns None. Errors go through `prices._scrub_key`; the key is never logged. `GROUPED_URL` is a local constant; a test asserts it equals `scripts.gajjala_study.GROUPED_URL` by reading that file's source (no import of that module - it pulls in the whole Gajjala engine).

```
class Cache(root, offline=False)        # <OUT>/cache/grouped/<D>.json.gz, <OUT>/cache/types/<D|today>.json, <OUT>/cache/splits/<YEAR>.json
    .grouped(day) -> Optional[dict]     # hit -> file; miss -> fetch + write; offline miss -> None
    .types(date_iso_or_None) -> (types, figi, complete, calls)
    .splits(year) -> (rows, complete, calls)
    .stats                              # grouped_hit / grouped_fetch / grouped_fail / types_calls / splits_calls
```
A failed day is never written. A second run is offline.

```
def fetch_type_map_asof(date_iso=None, *, http=None, key=None, max_pages=GC.TYPES_MAX_PAGES) -> (types, figi, complete, calls)
```
`scanner.fetch_type_map`'s loop with one extra first-call param `date=<iso>` when given (`{"market": "stocks", "active": "true", "limit": GC.TYPES_PAGE_LIMIT, "date": iso}`; `next_url` carries its own cursor). Tickers are kept in MASSIVE spelling here (the store is keyed that way). `figi[ticker]` = the row's `share_class_figi` or None - the one field read beyond the house reader's two (`scanner.py:340-343`) [fixed: C8]. Test pin: with `date_iso=None` and a fake http it makes the same calls and returns the same `types` as `scanner.fetch_type_map` after `symbols.for_yahoo` on the keys. Dates asked: every sell-off leg start of every tier, plus today. A window's map = the map dated at its start when it is a leg; for a placebo tile, the nearest map in time. A ticker absent from the window's map is "unknown" (not in the point-in-time cohort; counted).
If the dated list does not work (smoke: `date=2022-01-03` must return a ticker that no longer trades, e.g. one present in that day's grouped bars and absent from today's map), fall back to today's map only and set `meta.cohort = "survivors_only"` - said in every output line. The smoke also prints the share of CS + ADRC rows carrying a `share_class_figi` (the critic saw 5,377 of 6,173).

```
def build_store(cache, days, keep: set) -> Store      # Store.o/h/l/c/v float32 [n_rows, n_days], NaN = no bar; one row per ticker at this point
def stitch_renames(store, maps) -> (Store, report)    # [fixed: C8] maps = [{"date", "types", "figi"}], ascending, the last one today's
def row_of(store, ticker, day_index) -> Optional[int] # the row that ticker string means on that day
def save_store / load_store                            # <OUT>/bars.npz
```
`keep` = every ticker typed in `TYPES_OK` in any fetched map, plus the screen universe in Massive spelling (`symbols.for_massive(symbols.resolve(s))`), plus `BENCH`, `QQQ`.

`stitch_renames` [fixed: C8] - one row per company across a ticker change, from the maps already fetched:
- A link `A -> B` exists when a `share_class_figi` sits under ticker `A` in one map and under a different ticker `B` in the next later map that carries it.
- Switch day `e` = `A`'s last bar before the later map's date. The link is made only if `B` has a bar on session `e + 1`, `B` has no bar on session `e`, the row that carries `A` on day `e` has no bar after `e`, and `prices._is_scale_glitch(close_B[e + 1], close_A[e])` is False. Otherwise no link, counted by reason (`gap`, `overlap`, `scale`); a ticker with no figi is never linked (`no_figi`, counted).
- Applying a link: let `R = row_of(A, e)`. `B`'s bars after `e` are copied into row `R` and blanked in `B`'s own row. `Store.rows_for[B]` becomes `[(0, e, B's own row), (e + 1, last, R)]`; `rows_for[A]` ends at `e` (the string `A` means nothing after it; had it been reused by another company before the later map, `R` would hold bars after `e` and the link is refused as `overlap`). Links are applied in date order, so `A -> B -> C` ends in one row.
- `B`'s earlier life under the same string (the `META` ETF of January 2022) stays in `B`'s own row and is never joined to the company.
- A rename with no later map before the name stops trading is not seen: the name reads `ended_in_window` as before. `report` = links made, not made by reason, and the list.

```
def validate_against_cache(store, frames) -> dict
```
`frames = prices.bulk_cached_frames(screen universe + BENCH + QQQ)`; closed days only (drop any bar dated after the as-of). Per name: the share of overlapping days whose close agrees within `D10.PREV_CLOSE_TOL_PCT` percent, and whether any overlapping day trips `prices._is_scale_glitch(store_close, cache_close)`. GATE: if fewer than 99 of 100 names agree on every overlapping day, the stage stops and reports - the likely cause is a split not carried into older grouped bars; the fix is the screen's `splits_between` (one paged `/v3/reference/splits` query) applied to the bars before each `execution_date`, then validate again. Names that still disagree are dropped and listed (`data_inconsistent`). The 99-of-100 gate is a data check, not a rule; the actual share is printed.

```
def fetch_splits_range(since_iso, until_iso, *, http=None, key=None) -> (rows, complete, calls)
def validate_splits(store, splits) -> dict                                                        # [fixed: C12]
```
`fetch_splits_range`: GET `SPLITS_URL` with `{"execution_date.gte": since, "execution_date.lte": until, "order": "asc", "limit": SPLITS_PAGE_LIMIT}` (the params of `drop10_tab.fetch_splits_strict`, `drop10_tab.py:348-349`, without the ticker), following `next_url`, at most `SPLITS_MAX_PAGES` calls; asked one calendar year at a time from `FETCH_FROM`'s year to the as-of year (about 20 calls in all). A cut read leaves `complete` False. Rows keep `ticker`, `execution_date`, `split_from`, `split_to`; a row with a missing or equal pair is skipped (as the screen did, `resil_growth.py:107-108`). Retry, scrub and key rules as `fetch_grouped`.
`validate_splits`: for every split of a stored ticker with a close on the session before the execution date (`p`) and on it (`q`): `step = ln(q / p)`; `raw = ln(split_from / split_to)` = the step an UNADJUSTED series would show. The split is checked only when `abs(raw)` is larger than the name's largest absolute one-session log step over the `SIGMA_N` sessions before it (a smaller split cannot be told from an ordinary day; counted `too_small_to_tell`). `unadjusted_like = abs(step - raw) < abs(step)` (nearer to the raw step than to no step; no number). Report: splits checked, flagged, by year, the flagged list. GATE (a data check, like the cache one): a cut split table, or more than 1 flagged in 100 checked, stops the stage and reports. Below that, a flagged ticker is dropped from every window whose feature or outcome span holds that execution date (`data_inconsistent`, listed). This is the split check for 2020-12 to 2024-12 and for names no longer listed; `validate_against_cache` covers today's names from 2024-12 only.

```
def as_of(days, now_et) -> str        # RS.default_as_of
```
Every stage refuses 09:00-16:30 ET (`RS.refused_window`) unless `--force-window`.

`fetch_meta.json`: as_of, first/last day, sessions, request counts by kind, failures by day, both validation blocks, the stitch report, cohort mode, attempted writes, runtime.

### 3.2 Windows

```
def selloff_legs(days, closes, x_pct) -> list[dict]
```
A symmetric reversal filter on SPY closes ("a reversal of at least X percent", FINRA). Reference implementation (it reproduced the screen's window on the cached series, 1.2):

```python
x = x_pct / 100.0; pts = []; state = None; hi = lo = (days[0], closes[0])
for d, c in zip(days[1:], closes[1:]):
    if state is None:
        if c > hi[1]: hi = (d, c)
        if c < lo[1]: lo = (d, c)
        if c <= hi[1] * (1 - x):   pts.append(("peak",) + hi);   state = "down"; lo = (d, c)
        elif c >= lo[1] * (1 + x): pts.append(("trough",) + lo); state = "up";   hi = (d, c)
    elif state == "down":
        if c < lo[1]: lo = (d, c)
        elif c >= lo[1] * (1 + x): pts.append(("trough",) + lo); state = "up";   hi = (d, c)
    else:
        if c > hi[1]: hi = (d, c)
        elif c <= hi[1] * (1 - x): pts.append(("peak",) + hi);   state = "down"; lo = (d, c)
```
A leg = a confirmed peak and the next trough: `{"tier", "peak", "trough", "j", "t", "sessions": t - j, "spy_dd_pct", "open": False, "confirmed_on": first day with close >= trough * (1 + x)}`. If the series ends in state "down" the last leg is `open: True` with the lowest close so far as its trough and `confirmed_on: None`. A leg whose peak index is under `BETA_N + 1 + FEATURE_END_OFFSET` is dropped (no feature history) and listed. An open leg is dated as of the as-of close: a later lower close would move its trough, and it has no confirmation day.

Run it at each tier of `TIERS` on the full fetched series. Expected at 10% (from closes known today; the run prints the real list): three legs in 2022, 2023-07-31 -> 2023-10-27, 2025-02-19 -> 2025-04-08, and the open 2026-10-06 -> 2026-11-20. 2024-07-16 -> 2024-08-05 is about -8.5%, so it sits in the 5% tier only. The 20% tier is expected to hold one leg (2022) and is descriptive.

Roles at each tier: `is` = the leg whose peak is 2026-10-06 (already seen in the screen); `oos` = every earlier leg. `year` = the calendar year of a leg's peak (of a tile's first session). Revision 1's date halves are dropped: with three of the six expected legs in 2022, its first half was exactly 2022 [fixed: C4].

```
def placebo_tiles(days, closes, legs_lowest_tier, length) -> (tiles, counts)
```
`length` = the rounded median `sessions` of that tier's legs. Walk each maximal run of sessions lying outside every leg `(peak, trough]` of the LOWEST tier; from the run's first session cut consecutive non-overlapping tiles of exactly `length` sessions (`j` = tile start, `t = j + length`); drop the remainder. Keep a tile only if SPY's close-to-close change over it is >= 0 ("flat or up") and `j >= BETA_N + 1 + FEATURE_END_OFFSET`. `counts` = kept, dropped as SPY-down, dropped as short remainder, dropped for no history. Each kept tile also carries `first_after_low: bool` (it starts at a trough) for the sensitivity line.

```
def in_leg_mask(days, legs_lowest_tier) -> np.ndarray     # bool per session: inside (peak, trough] of any lowest-tier leg
def forward_anchors(windows, H, n_days) -> list           # [fixed: C2]
def windows_by_year(legs, tiles) -> dict                  # {year: {"legs", "leg_sessions", "tiles", "tile_sessions"}}  [fixed: C4]
```
`forward_anchors`: the anchor index `c` of a window = the index of `confirmed_on` for a leg (an open leg has none and is left out), the last session `t` for a tile. `windows` is one set (legs, or tiles), in date order. Tiles are thinned first: keep the first, then the next whose `c` is at least `H` sessions after the last kept one. Every kept anchor gets `stop = min(c + H, the next kept anchor's c, n_days - 1)`; its forward sessions are `c+1 .. stop`. Inside one set no session belongs to two anchors (asserted). Returns `[{"window_id", "c", "stop", "n": stop - c, "cut": H - n}]`; an anchor with `n == 0` is returned and counted, and carries no session.
`windows_by_year` is printed above every trait table. Expected, not measured: the three 2022 legs put most of 2022 inside 5% legs, so few or no tiles start in 2022.

### 3.3 Cohort and features - exact calls on `bars[:j]`

`j` = the index of the window's start session (the SPY peak session for a leg). **Every feature reads sessions strictly before `j`**: array features use index `j - FEATURE_END_OFFSET`; frame features use `F = frame_before(store, row, j)` = the row's bars at day indices `< j`, NaN rows dropped, a DatetimeIndex and `open/high/low/close/volume` columns. `F` starts after the row's last missing session before `j`, so a reused ticker's earlier life never enters. The held outcome starts at `close[j]`. `HBS.check_no_leak(j, feature_indices, outcome_indices)` runs for every window.

Cohort of a window (`cohort(store, j, window_map, screen) -> (members, drops)`), in this order, each drop counted:
0. `row = row_of(store, ticker, index of the window map's date)` for every ticker of the window's map [fixed: C8]. No row -> `no_bars`. Two tickers of one map resolving to one row keep one (`same_company`). The member is the ROW; it is shown under the ticker of the window's map.
1. type in `TYPES_OK` in the window's map (3.1); not `BENCH` / `QQQ`; for rows that ever carried a ticker of today's list also not in `RES._etf_set(...)`.
2. a close on every session in `[j - BETA_N - FEATURE_END_OFFSET, j]` (no holes: 253 closes before the start, plus the start close).
3. `close, dvol = PCU._close_and_dvol(F)`; `close >= MIN_PRICE` and `dvol >= MIN_DVOL`.
Column `in_screen_universe` = some ticker the row ever carried (`Store.row_tickers`) is in today's list (3.1). The primary cohort is all members ("point-in-time listed"); every table is also printed for `in_screen_universe` only ("survivors only") so the difference is visible. `mcap` and `sector` are looked up under the row's latest ticker.

Features, one row per member (`features(...) -> DataFrame`):

| column | exact call |
|---|---|
| `beta` | `HBS.rolling_beta(lr, spy_lr, BETA_N)[j - FEATURE_END_OFFSET]`, `lr = ln(c / c_prev)` on the store's calendar |
| `sigma` | `HBS.rolling_sigma(r_pct, SIGMA_N)[j - FEATURE_END_OFFSET]`, `r_pct = (c / c_prev - 1) * 100` |
| `ret_3m`, `ret_6m`, `ret_12m` | `rs_rank._return(F, RET_3M)`, `(F, RET_6M)`, `(F, RET_12M)` |
| `rs_score`, `rs_rank` | `rs_rank.rs_score(F)`; then `rs_rank_asof({sym: score})` over the window's members |
| `vol` | `sepa.volume.analyze(F)`; keep `accumulation_strength`, `cmf_signal` (recorded, not tested) |
| `stage`, `stage_vol_downgrade` | `sepa.stage.classify(F, vol=vol)` -> `["stage"]`, `bool(.get("volume_disagreement"))` |
| `tt_passed`, `tt_pass_all`, `pct_below_high`, `pct_above_low` | `tr = sepa.trend_template.evaluate(sym, F)`; `apply_rs_gate(tr, rs_rank)`; read the fields |
| `dvol` | `PCU._close_and_dvol(F)[1]` |
| `mcap` | `market_caps_for(app_symbols, {sym: F.close.iloc[-1]}, cap=0)` once per window; None = unknown |
| `sector` | `longterm._sector_map()` once per run; None = unknown |
| `net_cash_pos`, `fcf_pos`, `both_cash_pos` | 3.8 (only after the `fund` stage) |

```
def rs_rank_asof(scores: dict) -> dict        # rs_rank.py:93-104 exactly: finite scores only, Series.rank(pct=True), max(1, min(99, int(round(p * 99))))
def apply_rs_gate(tr, rs) -> None             # scanner.py:607-609 exactly: checks["rs_rank_at_least_70"] = bool(rs and rs >= RS_GATE); pass_all; passed
```
Pins: `rs_rank_asof` equals `rs_rank.rs_ranks(syms)` with `rs_rank.load_prices` monkeypatched to return each `F`; `apply_rs_gate` equals the scanner's three lines on a fixture AND a test asserts `sepa/scanner.py` still contains the line `tr.checks["rs_rank_at_least_70"] = bool(rs and rs >= 70)`. `(RET_3M, RET_6M, RET_12M)` is asserted to be three of `rs_score`'s four legs by reading `sepa/rs_rank.py`.
Note: RS here ranks inside the window's cohort, not inside the scanner's universe of that day (which cannot be rebuilt).

The trait family (fixed; side A first) [fixed: C5, C6]:

```
def bins_known(values, k, tiebreak) -> np.ndarray     # -1 where the value is not finite; RS.quantile_bins over the finite ones only
TRAITS: dict                                           # key -> {"col", "side_a", "cells", "cohort"}: the table below, as data
def labels(names_df, key) -> np.ndarray                # 1.0 = side A, 0.0 = side B, NaN = neither (middle tercile, or unknown)
def cells(names_df, key) -> np.ndarray                 # cell id per name; -1 when beta or sigma is not finite
```
Buckets are rank terciles inside the window through `bins_known(values, TERCILES, sym)`. An unknown value is on neither side and is counted in `n_unknown` (`RS.quantile_bins` alone would put it in the top bin, 1.8).

| key | side A | side B | cells used for matching | `cohort` |
|---|---|---|---|---|
| `beta_low` | bottom beta tercile | top | sigma quintile only | point_in_time_listed |
| `sigma_low` | bottom sigma tercile | top | beta tercile only | point_in_time_listed |
| `cap_large` | top `mcap` tercile | bottom | beta tercile x sigma quintile | **survivors_only** (today's share count, 4,092 names) |
| `dvol_high` | top `dvol` tercile | bottom | same | point_in_time_listed |
| `ret3m_high`, `ret6m_high`, `ret12m_high` | top tercile | bottom | same | point_in_time_listed |
| `rs_high` | top `rs_rank` tercile | bottom | same | point_in_time_listed |
| `near_high` | bottom `pct_below_high` tercile | top | same | point_in_time_listed |
| `stage2` | `stage == 2` | `stage != 2` | same | point_in_time_listed |
| `tt_pass` | `tt_pass_all` | not | same | point_in_time_listed |
| `sector:<name>`, one per sector of `longterm._sector_map()` (11 today) | in it | in another known sector | same | **survivors_only** (today's sector, 3,891 names) |
| `net_cash_pos`, `fcf_pos`, `both_cash_pos` (fund stage) | True | False | same | **survivors_only** (listed names answer) |

When the run itself is `survivors_only` (3.1 fallback) every trait says so. The sector names are read once, before any outcome, into `rows["meta"]["sectors"]`; a sector with fewer than `MIN_BUCKET_N` members in a window has no label there, and its family slot stays (3.6).

Cells: `RS.assign_cells(known, "w", [("sigma", SIGMA_BINS), ("beta", BETA_BINS)])` over the panel names whose beta and sigma are finite; any other name gets cell -1 and no contrast row [fixed: C5].

### 3.4 Outcomes (`outcomes(...)`, `panel(...)`)

For a window with start `j`, end `t`, `L = t - j`:
- Panel names = members with a close on every session from `j` to their own last print inside the window. `last_k` = the last session `k` in `0..L` with a bar (`L` for a name that trades through `t`). A member whose last bar is before `t` is `ended_in_window`: **it stays in the panel up to `last_k`, and `Y_raw` / `Y_adj` are NaN after it** [fixed: C7]. A member with a missing session before its last print is `hole_in_window` (dropped, counted).
- `Y_raw[i, k] = 100 * ln(close[i, j+k] / close[i, j+k-1])`, `k = 1..L`. `Y_adj[i, k] = Y_raw[i, k] - beta_i * 100 * ln(spy[j+k] / spy[j+k-1])`. `x[k] = 100 * ln(spy[j+k] / spy[j+k-1])` is stored beside the panel (the fit of 3.6 reads it).
- `held_pct = (close[t] / close[j] - 1) * 100` and `maxdd_pct = (min(close[j..t]) / close[j] - 1) * 100` - the screen's two formulas - for names that trade through `t`. An `ended_in_window` name has `held_pct_last` / `maxdd_pct_last` to its last print instead (a second scalar table) and no `held_tercile`.
- `held_adj_pp = sum_k Y_adj[i, k]` over the name's own sessions; `maxdd_adj_pp = min(0, min over k of the running sum of Y_adj)`.
- Diagnostic only, never a feature: `held_adj_expost_pp`, the same with the beta fitted on the window's own sessions (attribution: "is it just beta?").
- Book reads (legs only): `dd_mult = maxdd_pct / spy_dd_pct`; `within_2x`, `within_2_5x`, `within_3x` from `BOOK_DD_MULTS`; `off_radar = maxdd_pct <= -BOOK_OFF_RADAR_PCT`.
- Trim: `best_k`, `worst_k` = the name's best and worst session by simple return; `held_ex_best_pct = ((1 + held) / (1 + r_best) - 1) * 100`, `held_ex_worst_pct` likewise, `held_trim_pct` without both.
Returns are price returns on split-adjusted bars; dividends are not added back (said in `limits`).

### 3.5 Event contamination (question 2) - flags per (window, name)

No threshold existed in the screen (1.1). The flags below need no new number; where a number appears it is an existing constant.

| flag | rule |
|---|---|
| `jump_made_it` | in the top `held_pct` tercile, NOT in the top tercile when everyone is ranked on `held_ex_best_pct` |
| `crash_made_it` | in the bottom `held_pct` tercile, NOT in the bottom tercile on `held_ex_worst_pct` |
| `pinned_at_start` | `sigma < sigma of BENCH` at `j - FEATURE_END_OFFSET` (a single stock quieter than the index itself: a pending cash deal, a SPAC at trust value) |
| `pinned_in_window` | over the sessions after `best_k` to `t` (at least `PIN_MIN_SESSIONS` of them, else None): sample stdev of the name's `r_pct` < the same for `BENCH` |
| `pre_window_crash` | any session in `[j - PRECRASH_LOOKBACK, j]` with `r_pct <= -PRECRASH_DROP_PCT` |
| `reversal_of_precrash` | `pre_window_crash` and `held_pct > 0` and `close[t] < close` on the session before that crash day (LQDA's case) |
| `pinned_at_last_print` (ended names only; 3.7 table iii) | over the `SIGMA_N` sessions ending at the name's last print: the sample stdev of its `r_pct` on the sessions after its best session in that span (at least `PIN_MIN_SESSIONS` of them, else False) < the same for `BENCH` - `pinned_in_window`'s rule, moved to the end of the name's life (a cash deal about to close) |

`clean_ex_ante` = neither `pinned_at_start` nor `pre_window_crash` - both known before the start. **This is the verdict's clean set** [fixed: C9]. `clean_ex_post` = `clean_ex_ante` and none of `jump_made_it`, `crash_made_it`, `pinned_in_window`: those three are chosen on what happened inside the window, so its tables lean toward the middle - printed, labelled "selected on the outcome", never a condition. Reported per leg: counts per flag, the share of the top held tercile that is flagged, the names (all of them, in a file), and every trait table three times: all names, `clean_ex_ante`, `clean_ex_post`. Also a sensitivity table of how many names have a best day at or above each `JUMP_SENS` number. Check against the owner's own list: which of BMBL, ADT, BRZE, SGRY (pins) and TLS, GDYN, SLS, CRCT, GTN, GKOS, BGS (one jump) and LQDA each flag catches on the 2026-10-06 leg; a miss is printed, not hidden.

### 3.6 Statistics (questions 1, 3, 5) - `resil_traits_stats.py`

Unit of evidence: a SESSION inside a window.

```
def contrast(k, g, a, y, L) -> (num, w)                 # [fixed: C5] drops every row with a non-finite y or a, or g < 0; then RS.cell_contrast
def slope_fit(num, w, x, idx=None) -> (a, b)            # [fixed: C1]
def mbb_index(win_of_session, draws, seed, block) -> int array [draws, n_sessions]
```
For a window, a trait's `labels` (3.3), an outcome matrix `Y` and cell ids `g`: flatten to rows `(k, i)` and call `contrast(k, g, a, Y[i, k], L)` -> `(num_k, w_k)` per session (the house contrast: `sum over cells n_A * (mean Y_A - mean Y_B)`, weight `n_A`; a cell lacking a side contributes nothing). A name is in a session's contrast only while it has a return there, so an ended name leaves after its last print [fixed: C7].

Four series per trait per window set:

| series | outcome | cells | statistic | role |
|---|---|---|---|---|
| `raw` | `Y_raw` | one | `RS.pooled(num, w)` | description: did these names fall less |
| `adj` | `Y_adj` | one | `RS.pooled` | description |
| `matched` | `Y_adj` | 3.3 | `RS.pooled` | description (revision 1's verdict series, kept so the difference shows) |
| `slope` | `Y_adj` | 3.3 | the intercept `a` of `slope_fit` | **the verdict series** [fixed: C1] |

`slope_fit`: on the sessions with `w_s > 0`, `y_s = num_s / w_s` and `x_s` = SPY's return of that session in percent (3.4). Weighted least squares of `y` on `(1, x)` with weights `w`: with `Sw = sum w`, `Sx = sum w x`, `Sy = sum w y`, `Sxx = sum w x^2`, `Sxy = sum w x y`, `den = Sw * Sxx - Sx^2`: `a = (Sy * Sxx - Sx * Sxy) / den`, `b = (Sw * Sxy - Sx * Sy) / den`. With `idx` (a bootstrap index matrix) the sums run over the resampled sessions and one `(a, b)` comes back per draw. Fewer than `MIN_SESSIONS` sessions with `w > 0`, or `den <= 0`, gives no fit (None; NaN in a draw, which `RS.ci_of` skips).
Why: beta is estimated, so some beta stays inside `Y_adj`. What stays is (the error in beta) x (SPY's return): negative on falling sessions, positive on rising ones. Sell-off sessions are mostly falling and kept tiles mostly rising, so subtracting one pooled mean from the other doubled the error (C1). `a` is the contrast on a flat SPY session; `b` is the leftover beta of side A minus side B. One `(a_S, b_S)` for the sell-off sessions, one `(a_P, b_P)` for the placebo sessions.

- `specific = a_S - a_P`, from the paired draws. `beta_shift = b_S - b_P` with its interval, worded "beta changed in the sell-off" (pp of contrast per 1% SPY move): reported, never a verdict.
- Display: `a x Lbar` = "pp over a typical sell-off, SPY's own move taken out" (`Lbar` = the tier's mean leg length in sessions; placebo sessions use the same `Lbar`). The pooled series are shown x `Lbar` too.
- CI: `mbb_index` - a moving-block bootstrap INSIDE each window (blocks of `min(BLOCK, L)` consecutive sessions, enough blocks to refill the window's own length, never across a window edge). One index matrix for the sell-off set (`SEED`), one for the placebo set (`SEED + 1`), shared by every trait and series, so every difference is paired. `RS.ci_of` on the scaled draws.
- `p_specific = 2 * min(share(draws <= 0), share(draws >= 0))` on the `specific` draws, floored at `1 / DRAWS`. `p_general = max(the same p for a_S, the same p for a_P)` (both must be away from zero).
- Family [fixed: C11]: `family_keys = PRICE_TRAITS + ["sector:" + s for s in rows["meta"]["sectors"]] + FUND_TRAITS`, fixed when `rows` is built, before any contrast exists (25 keys today: 11 + 11 + 3). `family_p = min(1, p * len(family_keys))`. A key with no read (fund stage not run, a sector too thin) still holds its slot, so a later stage cannot change an earlier verdict. With 2,000 draws the bound passes only when at most one draw sits on the other side of zero.
- Sub-reads on the `slope` series [fixed: C4]. With point and CI: `is` (the 2026-10-06 leg), `oos` (the earlier legs, their own fit, slope `b_oos`), `clean` (`clean_ex_ante`, 3.5), `trim` (each name's best and worst session removed), `sym_even` / `sym_odd` (`zlib.crc32(sym) % 2`), `survivors` (`in_screen_universe`), `no_first_tile` (placebo without tiles that start at a low), `placebo_same_years` (placebo restricted to tiles that start in a year holding a leg). Point only: `by_year[y]` = `RS.pooled(num - b_oos * x * w, w)` over the earlier-leg sessions of year `y`; `lolo[leg]` = the `oos` fit with that one leg left out; `per_leg[leg]` = `RS.pooled(num - b_S * x * w, w)` over that leg's sessions, and `same_sign = "k/K"`; `placebo_by_year[y]` = the same with `b_P` over the tiles of year `y`.
- `years_agree` = every year of `by_year` has the verdict's sign. `lolo_agree` = every `lolo` point has it.
- `n_a`, `n_b` (median labelled names per window), `min_cell_n`, `n_sessions`, `n_legs`, `n_tiles`, `n_unknown` (median names per window with no value for the trait), `cohort` (3.3) [fixed: C6].

Verdict per trait - read on the PRIMARY tier, the point-in-time cohort, the `slope` series; fixed before any outcome is read. `alpha = 1 - CI_PCT / 100`.
- `too_small`: either set has no fit, or fewer than 2 `oos` legs carry the contrast, or those legs sit in fewer than 2 calendar years [fixed: C4].
- `selloff_specific` - ALL of: `specific` CI excludes 0; `a_S` CI excludes 0 with that sign; `oos` CI excludes 0 with that sign; `years_agree`; `lolo_agree`; `family_p` of `p_specific` < `alpha`; `clean` CI excludes 0 with that sign.
- `general_trait` [fixed: C3] - ALL of: `a_S` and `a_P` CIs exclude 0 with one sign; `specific` CI spans 0; `oos` CI excludes 0 with that sign; `years_agree`; `lolo_agree`; every year of `placebo_by_year` has that sign; `family_p` of `p_general` < `alpha`; `clean` CI excludes 0 with that sign. (It helps in any window - a trait, not a sell-off read.)
- `no_signal`: anything else. A null is a valid result.
`direction` = "a" (side A fell less) or "b". Beside every verdict: `raw_separates` (the raw CI excludes 0) - the plain "did these names fall less" fact, which for `beta_low` and `sigma_low` is partly arithmetic - and two standing lines: "K sell-offs in Y calendar years; the interval covers day-to-day variation inside them, not sell-offs differing from one another", and the per-year count of legs and tiles with "where a year has no tile, `specific` also compares that year with the others" [fixed: C4]. A `survivors_only` trait says so on its line of every table [fixed: C6].

Reported beside, never a verdict:
- Scalars per leg and bucket: mean and median `held_pct`, `maxdd_pct`, `held_adj_pp`, `maxdd_adj_pp`, shares `within_2x / 2_5x / 3x`, n; A minus B with a symbol bootstrap (names resampled inside the leg), labelled "names resampled inside one sell-off; it does not cover the market path". The same for `ended_in_window` names at their last print.
- The 5% and 20% tiers through the same code.
- `joint` [fixed: C6]: per session an ordinary least squares of `Y_adj` on the window-rank of every continuous price trait (`rank / n - 0.5` among the names that have it; a name without it gets 0 there and 1 in that trait's `<col>_unknown` dummy), `stage2`, `tt_pass`, and sector dummies (the largest sector is the reference; a name with no sector gets `sector_unknown`). No row is dropped for an unknown. Each coefficient's session series goes through `slope_fit` against `x` (weights 1) and is shown as intercept x `Lbar` x 2/3 (top-third centre against bottom-third centre) with the same block index. It shows which of several overlapping traits (RS, near-high, Stage 2, template pass move together) carries the effect.
- A rank-correlation table of the continuous traits per leg.

Ranking printed for the owner: traits ordered by the size of the `raw` separation (pp over a typical sell-off), with `raw`, `adj`, `matched`, `slope`, `placebo` (slope), `specific`, `beta_shift` and their intervals, `same_sign`, `by_year`, `n_a / n_b`, `cohort`, the verdict - sell-off beside placebo on one line.

### 3.6b The rule's own count in empty worlds (`sim_null`) [added: sim]

```
def zero_alpha_world(seed) -> dict        # SIM_WORLD: an SPY path with a calm and a stressed state; names = beta * SPY + sigma * noise; no alpha; constant beta
def sim_rows(world) -> rows               # the 3.13 shape for three traits (beta_low, sigma_low, ret12m_high) and the forward panels
def sim_null(seeds=range(1, SIM_SEEDS + 1), family_size=None) -> dict
```
- `zero_alpha_world` is the critic's generator (`critic_sim.py:72-81`) with the numbers of `SIM_WORLD`.
- `sim_rows` finds legs, tiles and anchors with `D.selloff_legs`, `D.placebo_tiles`, `D.forward_anchors` (the PRIMARY tier; tiles outside the lowest tier's legs), and reads beta and sigma with `HBS.rolling_beta` / `HBS.rolling_sigma` on the 252 / 50 simulated sessions before each start (at `c` for the forward panels). It never reads the world's true beta. The last leg plays the in-sample leg.
- Every world goes through the SAME `contrast`, `slope_fit`, `mbb_index` and verdict functions as the real data, with the real `family_size`. A world with fewer than `SIM_WORLD["min_legs"]` primary legs or `min_tiles` tiles is skipped and counted.
- Returns `{"worlds", "seeds", "skipped", "in_window_fired": {key: n}, "in_window_specific_excl0": {key: n}, "after_low_fired", "after_low_raw_rule_fired", "after_low_spread_ratio"}`. `after_low_raw_rule_fired` applies revision 1's rule (the raw series from the low) to the same worlds. `after_low_spread_ratio` = the spread of the forward intercept across worlds / the mean bootstrap spread.
- It runs inside `analyse` (about a minute), is stored in the artifact, and is printed beside the after-the-low word as "in W worlds with nothing in them this word appeared N times". Expected from this revision's run: in-window 0 of 102 per trait; after the low about 4 of 102; spread ratio about 1.2.

### 3.7 Question 4 - does holding up predict the advance after the low?

Anchors [fixed: C2]:
- A CONFIRMED leg: `c` = the index of `confirmed_on` - the first close X% above the low, the first day a reader could know the low was in. An open leg has no anchor and no word.
- A placebo tile: `c = t`, its last session.
- Forward sessions per horizon `H` come from `forward_anchors` (3.2): `c+1 .. stop`, never past the next anchor, tile anchors at least `H` apart, no session counted twice. Every forward session carries `in_later_leg` (`in_leg_mask`, 3.2).

Labels and matching, all known at the close of `c`: `held_tercile` on `held_pct` (peak to low for a leg, start to end for a tile; 2 = held best, 0 = hardest hit) and `held_adj_tercile` on `held_adj_pp`, both through `bins_known`. A = tercile 2, B = tercile 0. Beta and sigma for adjusting and matching are re-read at `c` (`rolling_beta[...][c]`, `rolling_sigma[...][c]`); cells as 3.3. Names = the window's panel names with a close on every session `j..c`.

Forward panel: `Y_raw`, `Y_adj`, `x` as 3.4 on `c+1 .. c+max(H_FWD)`. A name whose bars stop inside is `ended_after_low`: it stays up to its last print, NaN after [fixed: C7].

Lines, per `H`:
1. `from_confirmed` - the `slope` series of 3.6 (`a_S`, `a_P`, `specific`, `beta_shift`) on the forward sessions, shown as pp over `H` sessions. **The word is read here, at `H = H_PRIMARY`, and nowhere else.**
2. `outside_later_legs` - line 1 without the sessions flagged `in_later_leg` (hindsight, description), with the count of flagged sessions per leg. Expected: the first 2022 leg's low to the next 10% peak is 15 sessions (critique C2), so its forward sessions sit inside the next leg.
3. `from_low` - `raw`, `adj` and `slope` counted from the low `t` (labels and beta at `t`): **description only**. The low is known only later, and SPY is up after it by construction. The 2026-10-06 leg (open, 10 forward sessions on 12-07) appears here only, at `H = 10`, marked in-sample.
4. The other horizons and the other labelings: lines 1-3 each, no word.

Other labelings (no word): `hard_hit_high_beta` (A = top beta tercile at the start AND `held_tercile == 0`, B = the rest) - the momentum-crash side; `book_p185` (A = `held_tercile == 2` AND `pct_below_high <= BOOK_NEAR_HIGH_PCT` at `c`, B = the rest); `book_mult` (A = `within_2x`, B = `dd_mult > 3`).

Group tables beside any share, on the forward sessions of line 1 (simple returns): mean and median forward return per group, the share above 0, the mean worst forward close against `close[c]`, n. For names that ended, three versions [fixed: C7]: (i) dropped; (ii) carried flat from the last print; (iii) total loss: -100% for an ended name that is not `pinned_at_last_print` (3.5), flat for one that is. (ii) and (iii) bracket what a holder got; the count of ended names per group is printed. **No stop exists in this read, so there is no stop-out rate, and no room-to-risk (that needs an entry, a stop and a target).** Said in the artifact and the report.

The word (line 1 at `H_PRIMARY` only):
- `too_small`: either set has no fit, or fewer than 2 confirmed legs carry it, or they sit in fewer than 2 calendar years.
- `held_best_lead` - ALL of: `a_S` CI above 0; `specific` CI above 0; every confirmed leg's own point above 0 (`same_sign == "K/K"`); `lolo_agree`.
- `hardest_hit_lead`: the mirror.
- `no_signal`: anything else.
The in-sample leg is open at 10%, so every confirmed leg is an earlier leg: the word is read on earlier legs only. Always printed beside the word: the `sim_null` line (3.6b; the forward interval is about a fifth too narrow), line 2, and line 3.

### 3.8 Filed cash (`resil_traits_fund.py`, stage `fund`, optional and last)

- Names: every cohort member of any primary-tier leg or tile that is in today's list (v1 answers listed names only).
- `rows_bs, cik = MF.fetch_statement(sym, MF.BALANCE, timeframe="quarterly", limit=FUND_LIMIT, key=key, since=FETCH_FROM)`; `rows_cf, _ = MF.fetch_statement(sym, MF.CASH_FLOW, ..., cik=cik)`. Two calls a name (three when the first is re-asked by CIK). `FUND_LIMIT` = the number of quarters from `FETCH_FROM` to the as-of plus 4 (derived). File cache `<OUT>/cache/fund/<SYM>.json`. `MF.FinancialsUnavailable` -> unknown, counted by reason; an empty answer -> unknown.
- `knowable(row, start_date) -> bool`: `period_end + (SEC_LAG_FY if the row is the fiscal-year-end quarter else SEC_LAG_Q) days <= start_date`. `filing_date` is never read (1.4).
- `cash_read(rows_bs, rows_cf, start_date) -> dict`: the screen's line definitions (`cash_flags.py:109-150`) on the newest knowable rows, read with the repo's own helpers: every number through `MF._value` (an exact 0.0 is absent, `massive_fundamentals.py:325`); duplicates of one period keep the newer filing (`MF._newer_filing`, `:490`); cash = `cash_and_equivalents` + `short_term_investments` (the present ones); debt = `debt_current` + `long_term_debt_and_capital_lease_obligations`; `net_cash = cash - debt`; TTM = `CR.TTM_QUARTERS` knowable cash-flow quarters whose `MF._index(MF._label(row, "quarterly"))` are consecutive (the rule of `capital_returns.ttm_window`, `capital_returns.py:219`; no reaching back over a hole); OCF = `net_cash_from_operating_activities`, capex = `purchase_of_property_plant_and_equipment`, `fcf = ocf - abs(capex)`; any missing line -> None. The fiscal-year-end quarter = label quarter 4. Returns `net_cash_pos`, `fcf_pos`, `both_cash_pos`, `period_end`. The screen spaced quarters by 80-100 days (`cash_flags.py:133`); the fiscal-index rule replaces that so no new number is typed.
- Limits said in the output: values are the provider's restated ones; survivors only; banks and insurers carry a different template (sector Financial Services is reported apart).
- The three fund traits are `cohort: survivors_only` (3.3) and their family slots exist from stage 2 (3.6), so running this stage cannot change a price verdict [fixed: C6, C11].

### 3.9 Names today (stage `analyse`, last step)

Only for traits whose verdict is `selloff_specific` (list 1) or `general_trait` (list 2, labelled "helps in any window, sell-off or not"). Both verdicts pass the same conditions (3.6) [fixed: C3]. If neither exists the file says so and holds no names. Features are read on every bar through the as-of close (the start would be the next session), the cohort rule of 3.3 applies, a name is listed when it is on the measured side of EVERY trait of the list (and each single trait's side is given as a column).
The head of the file says when it was read [fixed: C3]: `read_on` = the as-of; `open_leg` = the open primary-tier leg if there is one (`peak`, `low_so_far`, `spy_dd_pct`, `confirmed: False`), else None with `spy_off_peak_pct`; and one sentence built from those fields: "Read at the close of <as_of>. That day is not the start of a sell-off: the 10% leg that began <peak> is still open (low so far <low>, not confirmed). The study measured traits read the session before a sell-off began."
Joined with the latest scan read from `/root/.cheetah/scans/latest.json`: `all_results[].stage.stage`, `.stage.label`, `.as_of_close`, and the scan's `generated_at` in ET; a name the scan did not analyse reads "not in the scan". Order: `dvol` descending (a neutral order). Also printed: where BE, AXTI, AAOI sit on each trait and their `dd_mult`. Facts only; the file and the report carry "not advice" and no buy / hold / sell word.


### 3.14 Analyst choices (mine; fixed here, before any outcome is read)

1. Features end one session before the start (`FEATURE_END_OFFSET`); the outcome starts at the start close.
2. The cohort is rebuilt at every window start with the floors read on the bars before it; one full year of unbroken history is required, so names listed under a year are out of every trait. A company is one row across a ticker change when the provider's share-class id links the two tickers on consecutive sessions.
3. The verdict reads beta-adjusted daily contrasts (beta from before the start), inside sigma x beta cells, fitted on SPY's return of the session; it is the fitted contrast at a flat SPY session, sell-off minus placebo. Raw held % is description.
4. Buckets are rank terciles inside the window; unknowns sit on neither side and are counted; two-sided reads.
5. Intervals: moving blocks of `BLOCK` sessions inside each window, 2,000 draws, seed 20261207, 95%. Family bound: p x the fixed family size (25 today).
6. Placebo: non-overlapping tiles of the tier's median leg length, cut from the first session after each low, kept when SPY is flat or up; a line without the first tile after each low, and a line with only the legs' years, sit beside it.
7. Display unit: per-session fitted contrast x the tier's mean leg length ("pp over a typical sell-off, SPY's own move taken out").
8. In-sample = the 2026-10-06 leg (seen in the screen). A real trait must hold on the earlier legs alone, in every calendar year that holds one, with any one of them left out, and on the names that were neither pinned nor freshly crashed before the start.
9. A name whose bars stop stays in the daily panel to its last print. After the low its group return is shown three ways: dropped, flat, and a total loss unless it was pinned at its last print.
10. RS is ranked inside the window's cohort. Market cap = today's shares x the pre-start close. Sector = today's. Traits built on those two, and on filed cash, are marked survivors-only.
11. Contamination flags are number-free except the pre-window crash (his 10%, the tracker's 21 sessions). Only the two flags known before the start can gate a verdict.
12. Filed cash is dated by the slowest SEC deadline, never by the provider's filing date.
13. Bars from 2020-12-01; price returns without dividends; split basis checked against the provider's split table over the whole range.
14. After the low: the word is read 21 sessions from the confirmation day, on the fitted series, every confirmed leg agreeing in sign; labels, beta and sigma are read at the confirmation close; a forward window stops at the next anchor; everything counted from the low itself is description.
15. The rule is run on 200 seeded worlds with nothing in them and its count is printed beside the results.

