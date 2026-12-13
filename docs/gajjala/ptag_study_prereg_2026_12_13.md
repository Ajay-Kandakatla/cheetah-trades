# 🅿️ tag study — pre-registration (2026-12-13)

Written before any outcome is read. Freeze 1 hashes this file (`ptag_study.py --stage freeze --prereg <this file>`);
`outcomes --prereg-commit <H>` names the commit that holds it with every hashed script. Every section below is cut
line-for-line from the design (revision 2, sha256 `7e8d9c79410fc995`); nothing here is retyped or new. Research only —
never a gate, sort, push, alert, lane or Auto-Pilot input.

## The ask (`K.ASK`, verbatim)

```text
Can you add an A+ page in Gajjalas like SI..

Also can you check if our P tag has any good results? Add P tag to SI and Past A+ too..

Give a # to Ptag to if its was more than one for a stocks.. I notcied CABO was on our list for quite sometime I entered and exited that trade butit made good money at the end
```

## The candidate cells (`K.CANDIDATE_CELLS`) and the floors rule

Candidate cells, in order: `q1.trade` · `q2.hi.ret` · `q2.hi.trade` · `q3.hi.did`.
The count cells (`K.COUNT_CELLS`, need `ptag_repeat.py`): `q2.hi.ret` · `q2.hi.trade` · `q3.hi.did`.
Only the cells `floors.json` lists as `live` are tested; `family_k` = their count; every other candidate is SEALED
(word `too_small`, no outcome read under its label). The floors rule is §3.4.1 below.

## HIS CALL 13 — the `null` bound

HIS CALL 13: not answered. `K.NULL_BOUND` stays empty, so `null` cannot be printed for any cell.

## What would change our mind

Only the word rules of §3.6 below, applied to the live cells, after costs, with the CI, the placebo and the
out-of-sample halves. A `separates` is not believed before a frozen forward test (HIS CALL 12).

---

## Design §0

### §0 The ask, verbatim

Ajay 2026-12-13:
> Can you add an A+ page in Gajjalas like SI..
>
> Also can you check if our P tag has any good results? Add P tag to SI and Past A+ too..
>
> Give a # to Ptag to if its was more than one for a stocks.. I notcied CABO was on our list for quite sometime I entered and exited that trade butit made good money at the end

This spec covers ONLY the measurement half ("check if our P tag has any good results" + what a "#" would be worth + CABO). The A+ page, 🅿️ on 🩳 SI / Past A+ and the # chip itself are other specs.

The four questions as handed to the planner (script-computed, not his words): (1) refresh the 12-10 quick read through the latest graded session — reach-rate lead vs trade expectancy after costs, expectancy and stop-out rate beside any win rate; (2) the # — do 1 / 2 / 3+ 🅿️ sessions inside an existing house window separate later outcomes (next-day and 2/5/10-session close-to-close, max run-up, the A+ trade R), with matched twins, a name-level placebo, clustered CIs, an out-of-sample split; (3) hold vs exit for repeated-🅿️ names, after costs; (4) CABO autopsy — typical or a survivor anecdote.

## Design §1.2 item 9 — the placebo probe table

9. **Placebo probe** (planner, the same outcome-blind rows, SYNTHETIC y, 600 worlds × 400 draws, share of worlds rejected at two-sided 0.05; script and limits in Appendix A):

| world | label-vector swap (`PQ._placebo_p`'s rule, the old design) | whole-history swap (critique C3 as written) | prior-history swap (this spec) |
|---|---|---|---|
| noise only — no effect | 5.3% | 6.5% | 5.2% |
| + a name effect — no effect | 5.3% | 6.0% | 2.2% |
| + 🅿️ days 2× as noisy — no effect | 3.3% | **8.2%** | 2.7% |
| + 🅿️ days 3× as noisy — no effect | 5.5% | **10.2%** | 2.3% |
| + a days-on-list drift — no COUNT effect | **24.5%** | 3.7% | 4.8% |
| a true count effect of 3 se | 50.8% | 59.8% | 47.2% |
| a true count effect of 5 se | 84.0% | 91.3% | 82.0% |

   Read: only the prior-history swap keeps its false-alarm rate at 5.2% or under in all five no-effect worlds (one standard error of a 5% rate on 600 worlds ≈ 0.9 pts). It is NOT more powerful than the old placebo — on 275 units a count label carries little name-level information; the `mde` printed on every live cell says how little.

## Design §3.3–§3.7

### 3.3 Cohort (stage `cohort`, Mongo READ-ONLY; writes no outcome into any file `features` opens)

```
RS.block_writes() ; store = EE.store_ro(db) ; sess = EE.sessions(store)          # ledger live dates
sess = [d for d in sess if store.potentials(d)]                                   # the tracker's sessions (10-15 →)
```
- **List-day `LD`** — one per (d, SYM) with ≥ 1 tracker doc: `t_seen` = the earliest `first_seen` (aware UTC, `CO.stamp_utc`); `float_card` = `first_tells.float_shares` of the earliest-seen doc that carries a positive one, else None; `setups`; `src = "pot"`.
- **Seat-only day (twin `with_seats` only)** — from `EE.RO(db[WC.COLL_RUNTRACK])`: `listed` true, `iso in window`, `run_day < iso <= tracked_through`, not already an LD; `float_card` = that name's latest earlier LD float.
- **Rings** — `rows, _ = EE.rows(store, sess, store.ledger_docs(sess) or [])`, kept when `kind in L.KINDS` and `at_utc` is a datetime. `rings.json` carries the alert fields only (`id, date, symbol, setup, kind, at_utc, rang, trigger, stop, r_pct, thin, plan`). **The stored grades (`same`, `next`, `win30`) go to a separate sealed file `grades.json.gz`** — opened by `outcomes` and `case` only (a poisoned-file test pins that `features` runs with it unreadable).
  - `R1` = the first ring of a name-day (earliest `at_utc`; ties `L.KINDS` index, then `setup`) — the tapewin unit. `RA` = the earliest A+ ring of a name-day.
- **Minute days** — for every LD date and every ring's `{date, RSEAT.play_day(date, at_utc)}`: inside `EE.ro_loader(db)`, `df = DT._filter_sessions(DT._mongo_get_day(for_massive(sym), day), True, True)`; written to `/out/minutes/{SYM}_{iso}.npz` (`t_ns, o, h, l, c, v, session`), `stamps[iso] = RC.cached_at(sym, [iso], coll=RO handle)`. No doc → `missing.json` (stage `fill` pulls those through `CR.fetch_minutes`, stamp = the pull time; nothing is written to Mongo).
- **Parity inputs** — the `C.COLL` docs of every session on file (today: 12-11) projected to `symbol, session, pm.pct, pm.volume`; `shares_cache.float_shares` for every list-day symbol (the quick read's "today's float"; also the `float_flips` table of §3.4.1).
- **Window** — `first` = `sess[0]`; `last_minutes` = the last session with a minute day for ≥ 1 LD after `fill`; `last_graded_same` / `last_graded_next` = the last session whose every live ledger row carries that stored column. None is typed.
- `cohort_meta.json`: counts by session and `src`, sha256 of `ee_data.py` / `ee_core.py` / `ee_const.py` and of every `K.ENGINE_FILES` file under `/app`, the image id, `RS.ATTEMPTED` (must be empty).

### 3.4 Features — exact calls, each on closed bars before the decision moment (stage `features`; refuses to start when `outcomes.jsonl` exists → `EXIT_FREEZE`)

`bars` = the unit's minute day, ascending, minute STARTS. `j(T)` = the first index with `t >= floor_to_minute(T)`; **`bars[:j]` is everything closed before `T`**.

```python
# scale guard FIRST (per minute day) — the 📅 engine's rule, no tolerance
fetched = RSEAT.fetched_on(stamps.get(iso), now)                         # no stamp → today (the widest window)
hit     = [s for s in splits[sym]["splits"] if iso < s["execution_date"][:10] <= fetched.isoformat()]
scale   = "split_unchecked" if not splits[sym]["ok"] else "split_rescaled" if hit else "ok"

# the chip's own two functions
def pm_final(bars, d):            # the whole premarket — known at 09:30 ET of d
    lv = IND.premarket_levels(frame_of(bars))                            # indicators.py:96
    return lv["volume"] if lv and lv["et_date"] == d.isoformat() else None
def pm_asof(bars, d, T):          # what the chip showed when the ring fired
    return pm_final(bars[:j(T)], d)
def pct_of(sym, volume, float_card, d):
    blk, why = PM.block(sym, {"volume": volume, "src": "study", "as_of": None},
                        {"shares": float_card, "src": "float", "suspect": False, "text": None, "as_of": None},
                        datetime.combine(d, DT.ET_RTH_OPEN, tzinfo=L.ET))   # pm.py:107
    return (blk["pct"] if blk else None), why                              # why ∈ no_volume / no_float
```
Per LD `u = (d, SYM)`:
```
pct_u   = pct_of(SYM, pm_final(bars_d, d), float_card_u, d)         if scale == "ok" else None (reason = scale)
p_any   = pct_u is not None ; p_hi = p_any and pct_u >= K.CUT_PCT   ; unknown = pct_u is None and reason != "no_volume"
prior   = [v for v in LD[SYM] if 0 < idx[d] - idx[v.d] <= K.LOOKBACK - 1]        # idx = position in the market calendar (RX.next_market_day), not in `sess`
n_list  = 1 + len(prior)
n_any   = int(p_any) + sum(v.p_any for v in prior) ; n_hi = int(p_hi) + sum(v.p_hi for v in prior)
unknown_prior = sum(v.unknown for v in prior)
burn_in = idx[d] - idx[sess[0]] < K.LOOKBACK - 1                     # the window reaches before the record starts
a       = RSEAT.play_day(d, t_seen)                                  # d when first seen before that day's regular close, else the next market day
```
A day with no premarket print (`no_volume`) is a list-day WITHOUT a 🅿️ (a real zero, as on the page); a day with no float / no bars / another scale is `unknown`.
Per ring `r` on list-day `u` (decision moment `T = r.at_utc`):
```
pct_asof  = pct_of(SYM, pm_asof(bars_d, d, T), float_card_u, d)
p_any_asof, p_hi_asof as above ; n_hi_asof = int(p_hi_asof) + Σ prior p_hi           # prior sessions' premarkets are complete
```
Ring control (Q1): `bar_rng = median((high − low) / close × 100)` over ALL of `bars[:j(T)]` of the ring day (no window number is typed); `r_pct` = the row's own risk % of the trigger.
Matching features (all known at the anchor): `ln_float = log(float_card)`; for list-day cells `px = C(a)` and `gain = (C(a) / C(prev market day of a) − 1) × 100` from the daily panel; for ring cells `px = bars[j(T) − 1].close` and `gain = (px / prior regular close − 1) × 100` with the prior close = the last regular-session close of the previous minute day when on file, else the panel's; `price_side = px < K.SUB_DOLLAR`; `gain_half = gain > edge[pop]`, `float_half = ln_float > fedge[pop]`, the edges = `np.median` over EVERY unit of the population `pop` (first rings · `hi` list-days · all list-days), cut here while no outcome file exists, written to `edges.json`.
(The panel closes used for `px` / `gain` are read by `features` from `daily/` — bars at or before the anchor only; a test pins that no bar after `a` is read.)

#### 3.4.1 Floors (stage `floors`; no Mongo, no key; refuses when `outcomes.jsonl` exists → `EXIT_FREEZE`) [fixed: C1, C7]

Reads `features.jsonl`, `rings.json`, `edges.json`, the calendar and the parity floats. Never `grades.json.gz`, never an outcome. For each `K.CANDIDATE_CELLS` cell and each scope `H1` / `H2` / `ALL` (the halves and the embargo of §3.6 need dates only):
```
units(cell)  — the cell's population as far as it is known WITHOUT a grade:
   q1.trade     R1 rings, pct_asof known, plan == L.PLANS[0], not thin                    (an UPPER bound on the fills)
   q2.hi.ret    list-days with p_hi, not burn_in, unknown_prior == 0, due at K.PRIMARY_K   (exact)
   q2.hi.trade  R1 rings on such a list-day with p_hi_asof                                 (upper bound)
   q3.hi.did    the same rings, due at K.PRIMARY_K                                         (upper bound)
contrib      = units inside a date × matched cell that holds BOTH arms                     (what RS.cell_contrast keeps)
row          = {"n1","n0","names1","names0","dates_contrib"} of contrib
ok(half)     = n1, n0, names1, names0 each >= K.MIN_N
ok(ALL)      = the same and dates_contrib >= K.MIN_DATES
alive        = ok(H1) and ok(H2) and ok(ALL)
```
`floors.json` = `{"cells": {cell: {"H1": row, "H2": row, "ALL": row, "alive", "failed": [...], "short_by": {...}, "testable_from": iso or None, "dropped_unknown_prior": {"repeat_certain", "undetermined", "names"}}}, "live": [...], "family_k": len(live), "date_floor": K.MIN_DATES, "float_flips": {...}}`.
- `testable_from` — only when the date floor is the one floor failing: `last_daily` moved forward by `K.MIN_DATES − dates_contrib` market days (`RX.next_market_day`). A name floor carries `short_by` and no date (none can be promised).
- `dropped_unknown_prior` — the units lost to `unknown_prior > 0`: `repeat_certain` when the KNOWN days alone already give `n_hi >= K.REPEAT_MIN`, else `undetermined`. [fixed: C7]
- `float_flips` (the critique's unchecked float item) — per half, the list-days whose `p_hi` changes when the card float is swapped for today's float carried back through `ptag_outcomes.factor()` (§3.5 — it reads splits only, no outcome; imported lazily): `{"H1": {"n","flips","to_hi","from_hi"}, "H2": {…}}`. A lopsided H1 is printed beside every `hi` cell as a limit; nothing is repaired.
- **A sealed cell** (`alive` false): word `too_small`, reason `floor_at_freeze`. From here on NO statistic conditioned on its label (`n_hi`, `n_hi_asof`) is computed from an outcome — not a mean, not a dose row, not a twin (§3.6 "the seal"). It stays whole for a later run (HIS CALL 15).
- A live trade / hold cell is alive on an UPPER bound: the same floors are re-checked on FILLS when a half is opened; a failure there reads `too_small`, reason `floor_at_open`. `family_k` never shrinks after freeze 1.

**Stage `freeze` → Freeze 1** = sha256 of `lists.json`, `rings.json`, `features.jsonl`, `edges.json`, `guards.json`, `floors.json`, every `ptag_*.py` present, the prereg → `/out/freeze1.json`. It refuses (`EXIT_INPUTS`) when `floors["live"]` holds a `K.COUNT_CELLS` cell and `ptag_repeat.py` is absent. Nothing in freeze 1 holds an outcome.

### 3.5 Outcomes (stage `outcomes`; refuses before freeze 1 and unless `--prereg-commit` is given; writes `outcomes.jsonl`)

**Daily panel** `P[SYM]` = `PR._fetch_massive(SYM, K.DAILY_PERIOD)` (adjusted to the pull day; one basis for the whole study). `f(SYM, t)` = Π over splits with `execution_date > t` of `split_to / split_from` → as-traded price `raw(t) = adj(t) × f(t)` (a 1-for-40 reverse split: `split_from` 40, `split_to` 1 → raw = adj / 40; pinned on that fixture).
```python
def net_pct_split(e, X, x_raw):      # e, X in entry-day units; x_raw as traded on the exit day
    c = lambda p: GC.DIVERGENCE_COST_BPS + GC.DIVERGENCE_SLIP_USD / p
    return (X * (1 - c(x_raw)) - e * (1 + c(e))) / e * 100           # == DV.net_pct(X, e) when x_raw == X (a test pins it)
```
**List-day outcomes** (unit `u`, anchor `a`, `c0 = adj close(a)`, `a_k` = the k-th market day after `a`, `due_k = a_k <= last_daily`):
```
ret_k_gross = (c_k / c0 − 1) × 100
ret_k_net   = net_pct_split(e=c0 × f(a), X=c_k × f(a), x_raw=c_k × f(a_k))
runup_k     = (max(high[a_1 .. a_k]) / c0 − 1) × 100 ; dd_k = (min(low[a_1 .. a_k]) / c0 − 1) × 100
peak_day_k, trough_day_k                                            # which came first, by day
open_twin_k = the same from the 09:30 regular-session open of d (first rth bar of the minute day) — printed only
fate_k      = "ok" | "stale_mark" (no bar on a_k: the last close in (a, a_k) is carried) | "gone" (no bar after a: 0% in the main read, −100% in the floor read)
```
A unit is never dropped for a missing forward bar (survivorship kept); `no_daily_anchor` (no bar on `a`) is counted.
**Ring outcomes** (unit `R1` / `RA`; `g = grades[r.id]["same"]`, the Track record's stored same-session column; `g.reason == "split"` → `split_grade`):
```
day = RSEAT.play_day(r.date, r.at_utc) ; w = RSEAT.from_trigger(bars_u, day, r.at_utc, r.trigger)     # pct None → WC.RUNNERS_SEAT_APLUS_PCT
triggered = w["measured"] and w["high_px"] >= r.trigger ; win15 = w["passed"] if w["measured"] else None ; run_pct = w["run_pct"]
filled   = g["entry"] == "filled" ; fill = g["fill_px"] ; risk = (g["target_px"] − fill) / GC.LEDGER_R_MULT
exit_px  = g["target_px"] if g["outcome"] == "win" else r.stop if g["outcome"] == "loss" else fill × (1 + g["close_pct"] / 100)
r_gross  = (exit_px − fill) / risk ; house_net = DV.net_pct(exit_px, fill) ; r_net = house_net / 100 × fill / risk
stop_out = g["outcome"] == "loss" ; room_over_risk = run_pct / r.r_pct
regrade_equal = L.grade(alert, bars_u, L.session_bounds(r.date, r.at_utc), GC.LEDGER_HORIZONS[0]) agrees with g on entry, outcome, fill_px     # parity count only
```
Ring populations: `win15` on `triggered`; `r_net` on `filled ∧ plan == L.PLANS[0] ∧ not thin` (per fill; fill rate and R per unit printed beside).
**Hold arms** (each FILL; `p = play day`, `c0 = adj close(p)`, `c_k = adj close(p_k)`):
```
hold_k_gross    = ((1 + g["close_pct"] / 100) × c_k / c0 − 1) × 100          # fill → that day's close (stored) → the close k sessions later; k = 0 is the stored close itself
hold_k_net      = net_pct_split(e=fill, X=fill × (1 + hold_k_gross / 100), x_raw=c_k × f(p_k))
hold_stop_k_net = house_net when the stop traded that session (any 1-minute low <= stop from fill_t to the regular close);
                  else exit at min(stop, that day's open) on the first later day whose low (in fill units) <= stop; else hold_k_net
delta_k         = hold_k_net − house_net ; sat_through_k = the lowest low fill → a_k vs the fill, %
```

`outcomes --check` — exempt from freeze 1 and from `--prereg-commit` because it keeps nothing: it computes every field above and writes ONLY `outcomes_check.json` = per field the count of values, of `None`, and of each `K.DROPS` reason. No value, no mean, no `outcomes.jsonl`. It is the smoke's only outcome step and the first step of the real run. [fixed: C1]
Every ring row carries `r_gross`, `r_net` and `risk_pct = r.r_pct`; all three are printed per arm. [fixed: C5]

### 3.6 Statistics (`ptag_stats.py`; `ptag_repeat.py` for the count cells; numpy only; the order of reads is part of the pre-registration)

**Order.** `features` → `floors` → `freeze` (freeze 1) → `outcomes` → `discover` (opens H1 of the LIVE cells only → `discovery.json` → freeze 2) → `confirm` (refuses unless both freezes match; opens H2, then ALL, then the described tables).

**The seal.** [fixed: C1] `stats.frame(out, cell, halves)` is the ONLY join of a word-cell label to an outcome. It raises `Sealed` (→ `EXIT_SEALED`) when `cell not in floors["live"]`, and never returns an outcome outside `halves`. `stats.describe(out, by, …)` cuts only by a `K.DESCRIBE_BY` key and refuses `n_hi` / `n_hi_asof`. Both pinned by poisoned-file tests. The seal is on the LABEL, not on the units: Q1 and the days-on-list table do read the same units' outcomes pooled another way (§6-17).

**Candidate cells** (label 1 = the first-named arm):

| cell | units | label 1 vs 0 | y | matched cell (inside a date) | name placebo |
|---|---|---|---|---|---|
| `q1.trade` | R1 fills, plan ok, not thin, `pct_asof` known | `pct_asof >= K.CUT_PCT` vs under | `r_net` | `rang` (tapewin's) | label-vector swap |
| `q2.hi.ret` | LD with `p_hi`, not `burn_in`, `unknown_prior == 0`, due at `K.PRIMARY_K` | `n_hi >= K.REPEAT_MIN` vs `n_hi == 1` | `ret_net` at `K.PRIMARY_K` | `price_side × gain_half` | prior-history swap |
| `q2.hi.trade` | R1 fills on such a list-day with `p_hi_asof` | `n_hi_asof >= K.REPEAT_MIN` vs `== 1` | `r_net` | `price_side × gain_half` | prior-history swap |
| `q3.hi.did` | the same fills, due at `K.PRIMARY_K` | the same | `delta_k` at `K.PRIMARY_K` (hold − house, paired per fill) | `price_side × gain_half` | prior-history swap |

**CELL** (`stats.cell(units, label, y, cell_code, placebo=…)`): `num, w = RS.cell_contrast(date_code, cell_code, label, y, n_dates)`; `effect = RS.pooled(num, w)` — label 1 minus label 0 INSIDE the same date and cell (a cell holding one arm only contributes nothing; `contrib_share` printed).
- `ci_date` = `RS.ci_of(RS.boot_draws([(num, w)], K.DRAWS, K.SEED)[0], dp=4)` — whole DATES resampled.
- `ci_name` = the same bootstrap over SYMBOLS on per-unit contributions summed by symbol (`stats.unit_contrib`; pinned equal to `RS.cell_contrast` when summed by date). `ci_used` = the WIDER; in a half (dates under `K.MIN_CLUSTERS`) `ci_name` decides and `ci_date` carries `below_house_floor`.
- `p_block` = the size-matched date-block placebo: `RS.shuffle_lifts(date_code, cell_code, label, y, n_dates, K.DRAWS, K.SEED)`; two-sided `(1 + #{|e*| >= |e|}) / (draws + 1)`, one-sided on a frozen side.
- `p_name`, PER-DAY label (`q1.trade`; `stats.name_placebo`) — `PQ._placebo_p`'s rule on this statistic: each draw hands every name the label vector of another name with the SAME number of rows, then recomputes the pooled contrast. With one cell and a rate it must equal `PQ._placebo_p` on the same seed (pinned).
- `p_name`, COUNT label (the three `hi` cells; `ptag_repeat.hist_placebo`) [fixed: C3]:
  ```
  strata   = names grouped by their number of list-days in the whole record (burn-in included)
  a draw   = inside each stratum a random pairing name → donor; the name's i-th list-day (date order) takes the donor's i-th p_hi
             (a donor day that is `unknown` gives False; a name alone in its stratum keeps its own history — `fixed_names` printed)
  prior*   = the donor flags on the name's OWN earlier list-days inside the window, counted by the same `counts()` code (K.LOOKBACK)
  label*   = prior*(u) >= K.REPEAT_MIN − 1        # today's tag, the unit set and every y stay REAL
  e*       = RS.pooled(RS.cell_contrast(date_code, cell_code, label*, y, n_dates))
  p_name   = (1 + #{|e*| >= |e|}) / (draws + 1), two-sided; one-sided on a frozen side
  ```
  Today's tag is NOT swapped: swapping it too (the whole-history form) moves the unit set onto calmer days and gave 8.2% / 10.2% false alarms at a nominal 5% (§1.2-9). `moved_share` and `placebo_n1` (mean size of the regenerated label-1 arm) are printed.
- `p_used` = the LARGER of `p_block` and `p_name`.
- `mde = K.MDE_Z × std(name-bootstrap draws)` — the smallest true difference this cell could have shown; printed on every row.
- Beside every cell, per arm: n, names, dates, mean and median of y, **mean gross R beside mean net R and the median risk % of the trigger** [fixed: C5], **stop-out rate**, fill rate, **median room ÷ risk**, winner rate, share ended red, `fate` counts. Tables are ordered by count and by horizon, never by effect or win rate.

**Control model** (`stats.beyond`): `y ~ a·label + ln_float + ln(px) + gain + price_side + extras`; date fixed effects by demeaning inside date, `np.linalg.lstsq`; CI of `a` by name bootstrap and by date bootstrap, the wider used.
- `q1.trade` extras: `rank01(bar_rng)`, `rank01(r_pct)`, the `rang` dummies — the label IS today's 🅿️, so the bar to beat is what the bars and the stop width already say (the 12-10 critic's).
- `q2.hi.ret` extras: `log1p(pct today)`, `n_list`.
- `q2.hi.trade`, `q3.hi.did` extras: `log1p(pct today)`, `n_list`, **`rank01(r_pct)`** [fixed: C5 — a tighter-stop arm loses more R on the same cents].
- `answer` = `too_small` under `2 × K.MIN_N` units or `K.MIN_N` names, `yes` when the CI is clear of zero on the frozen side, else `no`. `n_list` is the days-on-list control: **a 🅿️ count that says nothing beyond days-on-list reads `no`** — for the `hi` cells that IS the question (the label equals "≥ 2 days on the list" on 241 of 275 units, §1.2-8).

**Halves.** Sorted distinct unit dates, first `len // 2` = H1, the rest H2. An H1 unit whose forward window (`a_k`, the cell's k) reaches an H2 date is dropped from H1 (`embargoed`, counted). `fresh` = H2 units of names with no unit in H1. Symbol halves `S1` / `S2` = names split by a `K.SEED` permutation — printed on ALL.

**Floors.** At freeze 1: §3.4.1. At open (trade / hold cells, on fills): the same rule on the real units.

**Word, per candidate cell** (first match) [fixed: C1, C2]:

| order | word | reason | rule |
|---|---|---|---|
| 1 | `too_small` | `floor_at_freeze` | sealed in `floors.json` — nothing read |
| 2 | `too_small` | `floor_at_open` | alive, but the floors fail on fills in H1, H2 or ALL |
| 3 | `separates` / `inverted` | — | H1: two-sided `p_used <= K.ALPHA` ∧ `ci_name` clear of zero (the side is frozen in freeze 2) → H2: one-sided `p_used <= K.ALPHA / family_k` on that side ∧ `ci_name` clear on that side (∧ the `fresh` effect on that side when `fresh` clears the floors) → ALL: `RS.verdict(dates_contrib, ci_used)` gives that side's word ∧ `S1` and `S2` effects on that side ∧ control-model `answer == yes`. `separates` = the label-1 arm did better; `inverted` = worse |
| 4 | `null` | `ruled_out` | not 3 ∧ `K.NULL_BOUND` holds a bound for the cell (his, declared before `outcomes`) ∧ `RS.verdict(dates_contrib, ci_used) == "no_signal"` — the CONTRAST's CI holds zero on at least `K.MIN_DATES` dates ∧ that CI lies wholly inside (−bound, +bound) |
| 5 | `too_small` | `could_not_see` | otherwise — nothing shown, nothing ruled out; the line carries `ci_used` and `mde` |

- `family_k = floors["family_k"]` (the live cells; `max(family_k, 1)` in the division).
- There is NO path from "both arms lose" to a word, and with `K.NULL_BOUND` empty (the default until HIS CALL 13) rule 4 cannot fire. The critique's C2b input — effect +6.0, `ci_used` [+0.8, +11.2], H2 p over the family level — reads `too_small / could_not_see`.
- **`pays`** (every money cell, beside the word, never a word): `yes` when the favoured arm's own ALL net mean has `ci_used` wholly above zero, else `no`; `both_lose: true` when both arms' net means have a `ci_used` wholly below zero. `separates` with `pays: no` prints "lost less, still lost after costs".
- `q1.trade` carries `arm_seen_before: true`: the 12-10 read printed the ≥ 25% arm's own gross result (§1.2-11); the contrast is new.
- **Word line** of a live cell: word · reason · effect, `ci_used`, `mde` · per arm mean gross R, mean net R, median risk %, stop-out % · `pays` · and for a count cell the `unknown_as_untagged` twin's effect and CI with the per-arm dropped counts. [fixed: C5, C7]

**Described — never a word, never a p** (`stats.describe`; a CI on every number):
- **Q1 reach** [fixed: C6] — `win15` on triggered R1, `pct_asof >= K.CUT_PCT` vs under, matched on `rang`: effect, `ci_used`, `mde`, `seen_before: true`; `new_sessions` = the sessions after `PM.measured()["window"]["to"]`, a count only; `by_cut`; the `float_today` twin. A word on it needs the forward test of HIS CALL 12.
- **Q1 like for like** (the parity and the refresh): `quick_csv = PQ.measure(*PQ.read_rows())` must satisfy `PQ.acceptance(...) == []` (else `EXIT_PARITY`, STOP); `quick_refresh = PQ.measure(*PQ.rows_from_dump(dump, floats))` on rows rebuilt through `last_graded_same` (the 12-10 dump recipe — `EE.rows`, `same.outcome`, the minute frames, `shares_cache` floats — written by `outcomes` to `/out/quick/`); `quick_old_window_refloat` = the same rows cut at 12-08 (shows what today's float alone moved).
- **Days on our list** [fixed: C4] — units = every list-day, not `burn_in`; by `n_list` = 1, 2, 3, … (`n_any` and the share with a chip printed beside each row) (a value under `K.MIN_N` units is merged upward): n, names, dates, `ret_net` at every `K.HORIZONS`, `runup_k` WITH `dd_k`, `win15`, `r_gross`, `r_net`, stop-out, median risk %, and on the fills `hold_k` / `hold_stop_k` / `delta_k` vs the house (mean, median, share red, `sat_through` p50 / p90 / worst). One contrast line "2+ days vs first day" inside date × price side × gain half, with `ci_used` and `mde`.
- **Hold vs the house on ALL R1 fills**, every horizon — the 11-28 read, refreshed.
- **The A+ subset** `RA` — declared `too_small` now: 168 A+ rows in 43 sessions.
- Twins, on LIVE cells only: `float_today`, `open_anchor`, `floor_read` (gone = −100%), `drop_seen_after_close`; for a live count cell also `unknown_as_untagged`, `lookback_5` (`K.TWIN_LOOKBACK`), `one_per_name_window`, `with_seats`, `cem_float`, and the `n_hi` dose table.

### 3.7 CABO autopsy (stage `case`, Mongo RO, after freeze 1; `K.CASE_SYMBOLS`)

One row per session from its first list-day to `last_daily`: on the 🧠 list (setups) · 📅 seat (rule, run %) · every ring (time, kind, setup, trigger, stop, stored `same` / `next` grade, `win30` block) · every push sent (`push_history`: time, title) · 🅿️ rebuilt % and the stored chip where on file · daily open / high / low / close, % vs the first list-day's close · `n_any`, `n_hi` that day. Then:
- his entry and exit: `owner_trade_log`, `paper_trades`, `trade_journal`, `trade_ledger`, `gajjala_lane` — printed as found (today: nothing); **never inferred from Plaid or Alpaca**. With his two fills (HIS CALL 4) the row gains: his R, the house exit on the same ring, each `hold_k`.
- **typical or survivor**: among the days-on-our-list units (`n_list` — the described table of §3.6, not a word cell) with CABO's count on each CABO list-day — CABO's percentile on `ret_k_net`, `runup_k`, `dd_k` (k = `K.HORIZONS`); the share of those units with a run-up ≥ CABO's, with a drawdown at least as deep, with BOTH; and how many names produce that share. CABO's own numbers are the yardstick — no threshold is typed. The line says whether CABO is inside the `hi` cohort at all. That last line is a count from `features.jsonl`; no `hi`-conditioned outcome is read for it while the `hi` cells are sealed.
- Stage `case` writes the CABO rows (Mongo, the one named symbol); the percentiles and shares are filled by `confirm` from `outcomes.jsonl` through `stats.describe(by="n_list")`.

## Design §8

## 8. Analyst choices (mine; declared before any outcome; each written into `MEASURED.analyst_choices`; none is a product rule)

- A1 The list = 🧠 tracker list-days; a 🅿️ = what the chip's own functions give on the cached minutes and the card's frozen float.
- A2 Four candidate word cells (`K.CANDIDATE_CELLS`); the family is what `floors` leaves alive (`family_k`, frozen at freeze 1). `any` = days on our list, described only. [C1, C4]
- A3 "More than one" = count ≥ `K.REPEAT_MIN` vs exactly one; 1 / 2 / 3 / … described only.
- A4 The window counts market SESSIONS, today included (`WC.RUNNERS_KEEP_SESSIONS`'s own rule); the first `LOOKBACK − 1` sessions are burn-in.
- A5 A list-day with an `unknown` prior tag is out of the tested population; the dropped counts per arm and the `unknown_as_untagged` twin sit in the word line. [C7]
- A6 Primary horizon `K.PRIMARY_K` (typed, MINE); the others described. [C8]
- A7 Forward returns start at the regular close of the tag day (`RSEAT.play_day` of the first sighting); the 09:30-open anchor is a twin.
- A8 Matched cell = date × price side × day-gain half (`rang` for Q1); float, price, gain, today's 🅿️, days-on-list — and the stop width `rank01(r_pct)` wherever y is a trade or a hold [C5] — held again in the control model; edges = pooled medians cut before any outcome.
- A9 The trade = the Track record's stored same-session grade, after `DV.net_pct`; R in the Track record's R; gross R always beside net R.
- A10 Hold arms start at the stored fill; `hold_k` has no stop; `hold_stop_k` keeps the card stop.
- A11 CI = the wider of whole-date and whole-name bootstraps; p = the larger of the date-block placebo and a name-level placebo — the label-vector swap for a per-day label, the prior-history swap for a count. [C3]
- A12 H1 sets the direction, H2 confirms at `K.ALPHA / family_k`, the full sample, both symbol halves and the control model must agree.
- A13 `null` needs a bound he declared before `outcomes` AND a CONTRAST CI that holds zero inside it on at least `K.MIN_DATES` dates. "Both arms lose" is `pays: no`, never a word. Otherwise `too_small` with the `mde`. [C2]
- A14 Gone names: last close carried (0% when none), −100% as the floor read; never dropped.
- A15 A split-rescaled minute day is `unknown`, never repaired.
- A16 The A+ subset is declared `too_small` before any outcome.
- A17 CABO's own numbers are the autopsy's yardstick; no threshold is typed.
- A18 `q1.reach` is described only, labelled `seen_before`; the like-for-like refresh carries no word. [C6]
- A19 Q1's control model holds the 1-minute bar range before the ring (the whole of `bars[:j]`) and the ring's own risk % — a 🅿️ lead that says nothing beyond them reads `no`.
- A20 Floors: units and names per arm ≥ `K.MIN_N` in each half and on ALL; contributing dates on ALL ≥ `K.MIN_DATES`; checked on rings at freeze 1 (an upper bound) and on fills at open. [C1]
- A21 A sealed cell is not described either — no statistic conditioned on its label is computed from an outcome. [C1]
- A22 The smoke reads no outcome (`K.BLIND_STAGES` + `outcomes --check`). [C1]
- A23 The count machinery (WP-B) is built only for a live count cell.
- A24 The count placebo holds today's tag and the unit set real (Appendix A). [C3]

