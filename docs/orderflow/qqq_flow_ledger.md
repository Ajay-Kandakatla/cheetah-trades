# 🚦 QQQ flow — the forward ledger

**2026-12-07 (spec qqqflow rev 2 §3.6 / §3.7, package be-ledger).** Ajay asked: *"today is it going to be bullish
toward to qqq or bearish? bake this automation please"* and *"QQQ is based on tech you need to look at major AI and
Chip and tech related to stocks to constitute that"*. The engine (`docs/orderflow/qqq_flow_read.md`) builds the
index-weighted tape read; this ledger stores that read at fixed times every session and grades it against what QQQ
did next. Nothing has ever measured an index-weighted tape read against QQQ's own move, so the read is
**UNMEASURED** and the ledger is how it gets measured. 🔴 Outside GG: owner-only, display only. No push, alert,
gate, sort, size or lane reads any of it.

Code: `backend/orderflow/qqq_flow_ledger.py`, routes `backend/orderflow/qqq_flow_api.py`, script
`backend/scripts/qqq_flow_ledger_report.py`. Tests: `backend/tests/test_qqq_flow_ledger_2026_12_07.py`,
`test_qqq_flow_api_2026_12_07.py`, `test_qqq_flow_guards_2026_12_07.py`.

## Slots

`SLOTS = ("09:25", "10:00", "15:30")` ET (his call, proposed). Each must be a 5-minute mark (checked when the module
loads). On a half day only the slots before the 13:00 close exist (12-24: 09:25 and 10:00). A closed day has none.

A slot is written by the engine's pass once its bucket closed and settled (`slot + SETTLE_SEC`, 30 s), when every
symbol's cursor has reached it — or, if a name is still behind, once `slot + GC.STALE_AFTER_SEC` (15 min) has passed;
the names still behind are left out by the read itself and listed in `names_behind`. The read is built from buckets
before the slot only, so a late write is still the point-in-time read.

## The row (`qqq_flow_reads`, kept forever)

Derived numbers only; `ROW_KEYS` is the allow-list (no prints, no quotes, no book):
`day, slot, source, rule_rev, recorded_at, available_at, weights {as_of, source, fresh, pit}, basket_n, n_ok,
weight_ok_pct, names_behind, basket {word, session, late, weighted_delta_pct, late_weighted_delta_pct, n_pos,
weight_pos_pct, n_above_vwap, weight_above_vwap_pct}, groups {key: {word, weighted_delta_pct, weight_pct}},
qqq {word, session, late, delta_pct, px, vwap, vs_vwap_pct, above_vwap, prev_close, coverage_pct}, agreement,
names [{s, g, w, d, word, av}], grade {entry {at, px}, close {...}, next_open {...}}`.

`weights.pit` is true only when the weights came from a live Invesco file dated on or before the day.

## Live vs replay

| | live | replay |
|---|---|---|
| `_id` | `"{day}|{slot}"` | `"{day}|{slot}|replay"` |
| write | `$setOnInsert` — never rewritten | `replace_one` — a re-run replaces it |
| `available_at` | the real write time (= `recorded_at`) | `slot + RIDER_PHASE_SEC + START_BY_SEC` (120 + 200 s) — the latest moment an on-time live pass could have written it |

Replayed days are shown beside the live record and never added to it (his call #9; weights before 12-07 are not point
in time and a replay's entry time is assumed).

## Grading — from when he could act

- **Entry**: QQQ's first 1-minute bar whose START is at or after `available_at`, same ET day; `entry.px` = that bar's
  open. One minute fetch per ungraded day. A 10:00 read written at 10:02:41 enters on the 10:03 bar.
- **Why**: rev 1 graded from the slot price, which starts 2.5–17 minutes before the read existed. `ret_pct` (from the
  entry) is the move he could have traded and alone sets the hit; `ret_from_slot_pct` (from `qqq.px`) is kept beside
  it, shown, never graded.
- **Horizons**: `close` = the official close of the row's day (QQQ daily bar, adjusted); `next_open` = the open of
  the next market day's daily bar (a Friday read grades on Monday's open; holidays are skipped).
- **Clocks**: `close` is graded no sooner than the bell + `GRADE_SETTLE_SEC` (= `GC.STALE_AFTER_SEC`, 900 s: 16:15,
  13:15 on a half day); `next_open` no sooner than 09:30 + 900 s (09:45) of the next market day. Before that a horizon
  stays `pending` whatever the provider returns. A bar dated another day, or a missing bar, stays `pending` (Rule #7).
  How soon after the bell the daily bar is final is UNMEASURED (§5.4 step 6 re-reads it the next morning).
- **2026-12-13 — a daily bar is dated by its UTC calendar date** (`_daily_bar`). Massive moved the day-agg `t`
  stamp at the 12-07 bar: through 12-04 it was 05:00 UTC (00:00 ET), from 12-07 it is 02:00 UTC (Sun 21:00 ET, the
  open of its overnight session); the OHLC is unchanged (RTH). The UTC date is the trade date under both stamps; the
  old ET conversion dated every bar from 12-07 a day early, so the `bar.day != want` check above kept `close` and
  `next_open` pending for every row from 12-07 on. The check itself is unchanged: a weekend or other-day bar still
  stays `pending`. Pending rows 12-08..12-11 grade on the next `resolve_pending` (no Mongo backfill); their stored
  `qqq.prev_close` stays None (written at slot time), so the `price` control arm has no call on those 12 rows.
  Tests: `test_day_bar_utc_date_qqq_2026_12_13.py`.
- **States**: `pending` · `graded` · `late` (the read arrived at or after the bell — the `close` horizon is counted,
  never graded; `next_open` still grades) · `no_entry` (the day's minute bars hold no bar at or after `available_at`).
  A failed minute fetch leaves the row `pending`.
- **Judgement call (executor)**: `no_entry` is set only once the day's tape is over (20:00 ET + `GRADE_SETTLE_SEC`).
  Before that a missing bar stays `pending`: a row written by the 17:10 final pass and graded in the same job would
  otherwise be marked `no_entry` because its next minute bar had not happened yet.
- **Hit** = the call's sign equals the sign of `ret_pct`. `ret_pct == 0` is a tie.

## Calls — four arms, one move

- `basket` / `qqq`: `buyers in control` = +1, `sellers in control` = −1; `mixed`, `no prints`, `no read` = no call.
- `price` = sign of `qqq.px − qqq.prev_close`; `vwap` = sign of `qqq.px − qqq.vwap`. Equal or missing = no call.
  These two read no print side — they are what price alone would have called.
- All four are graded against the SAME QQQ move.

## Accuracy — per slot × arm × horizon, the day is the unit

Ties, no-calls, `late` and `no_entry` are counted and shown, never inside `n`. Slots are never pooled.

- **Hit rate** `k/n` with a Wilson 95% interval (`wilson`, a typed copy of `scripts.promo_tag_study.wilson` pinned by a
  test — importing that script would pull the trading stack into a display module).
- **`k_needed`**: the smallest k whose Wilson lower bound is above 50% — n 20 → 15, 30 → 21, 50 → 32, 100 → 60,
  250 → 141. A fact about n, not a verdict.
- **Mean signed move** = mean of `call × ret_pct` over called, graded days (a tie counts as 0) — the expectancy of
  following the word, in % of QQQ, before costs, with the house day bootstrap (`scripts.gajjala_study.cluster_ci`,
  imported lazily).
- **Placebo**: keep the calls, shuffle the moves across the slot's days, 2,000 draws, seed 20261013 (typed copies of
  `BOOT_DRAWS` / `BOOT_SEED`, pinned) — share of draws at or above the observed hit rate and mean signed move.
- **Always-buyers** (`up_pct`): share of graded days QQQ rose — what calling "buyers" every day would have scored.
- **`edge`** vs the price-only arms: over days where both arms called and the day is graded and not a tie,
  `d = hit_tape − hit_control`; `diff_pts` with its day-bootstrap interval. This separates the tape from momentum,
  which the shuffle cannot.
- **`versus`**: basket vs QQQ's own tape — agreement count and who was right when they disagreed.
- **Too few**: below `MIN_GRADED` (20, = `MIN_CLUSTERS`) every interval and placebo is null and the text is
  `n={n}, too few to judge`.
- **No stop-out rate**: no stop is defined anywhere in this build, so there is none to report.

### Multiplicity — one primary cell

3 slots × 4 arms × 2 horizons = **24 cells** are graded. `PRIMARY_CELL = ("10:00", "basket", "close")` (his call,
proposed: *is today bullish or bearish for QQQ*) was named before the first row; it is the only `role: "primary"` cell
and the only one in `lines[0]`. A secondary cell clearing its interval is expected by chance. No `ci_clears_*` flag
and no verdict word is served; the chip stays UNMEASURED until he sets a bar (his call #10).

## Serving and running

- `GET /orderflow/qqq-flow/ledger` (owner only, 404 for anyone else, `Cache-Control: no-store, private`) serves
  `payload()`: `ok, kind, label, slots, arms, horizons, min_graded, n_cells, primary, as_of (newest live day),
  live, replay, versus, edge, recent (last 10 live rows), lines, fine_print`. `GET /orderflow/qqq-flow/read` serves
  the engine's `latest_read()`. Both are Mongo reads only; any exception → `{"ok": false, "state": "error"}`;
  non-finite numbers are served as null.
- The 17:10 job (`python -m orderflow.history`, existing cron line) runs the old ledger's grade, then in its own try
  `qqq_flow_ledger.nightly()` — the engine's final pass (`final=True`) and `resolve_pending()`. A fault logs a warning;
  the job's exit code stays the old ledger's. `python -m orderflow.qqq_flow_ledger` runs `nightly()` alone.
- Script (inside a container):

```bash
docker exec -i -w /app cheetah-market-app-api-1 python -m scripts.qqq_flow_ledger_report
docker exec -i -w /app cheetah-market-app-api-1 python -m scripts.qqq_flow_ledger_report --grade
docker exec -i -w /app cheetah-market-app-api-1 python -m scripts.qqq_flow_ledger_report --replay 2026-12-07
docker exec -i -w /app cheetah-market-app-api-1 python -m scripts.qqq_flow_ledger_report --probe 2026-12-07
```

  No flag prints the same body the route serves. `--grade` grades what is gradable now. `--replay DAY` runs the
  engine at DAY 20:01 ET, `final=True`, `source="replay"` — its own state docs, marker and rows, never a live weights
  fetch. `--probe DAY` times one 5-minute hop per symbol at 09:30, 12:00 and 15:55 through `qqq_flow.pull_hop` (no
  Mongo write) and prints seconds, rows, HTTP 429s and peak RSS. `--replay` and `--probe` refuse 09:30–16:00 ET on a
  weekday (`scripts.gajjala_study.refused_window`).

## Guards (`test_qqq_flow_guards_2026_12_07.py`)

Book leg off; no order-book import or side-door string in the new files; a G5-style resolver (relative imports,
`importlib` strings, attribute chains, star imports) allows only `orderflow/api.py` (the api module only),
`orderflow/history.py` (the ledger only), `sepa/cli.py` (the engine only), the four new modules, the script and
`supply_demand/rules_info.py` (constants only) to import the new modules; each collection name lives only in its
owning module; no alert / push / notif / lane / autopilot / sizing file mentions `qqq_flow`; on the frontend the chip
and its hook are imported only by ChartMaps, the chip and tests, and the new files hold no email address. Each guard
has a planted negative that bites.

## What is NOT claimed

- That the read calls the day. The research prior (order-flow imbalance leads by seconds to about a minute) and the
  house nulls on neighbouring reads say it probably does not; the ledger is there to find out.
- Any cost-adjusted number: everything is before costs.
- QQQ's late-December ex-dividend drop is not corrected in the `next_open` move (roughly 0.1–0.2% that night).
