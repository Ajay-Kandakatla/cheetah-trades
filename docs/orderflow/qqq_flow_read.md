# 🚦 QQQ order-flow read — the engine (2026-12-07)

> **2026-12-07.** Ajay: *"Also can you tell where the order book is moving to? today is it going to be bullish toward
> to qqq or bearish? bake this automation please"* — then *"But QQQ is based on tech you need to look at major AI and
> Chip and tech related to stocks to constitute that"*. Built to spec qqqflow rev 2 (§3.2–§3.5, §3.9), package
> `be-engine`. **UNMEASURED. Owner-only. Display only** — no push, alert, gate, sort, size or lane reads it. Outside
> GG (his rule T2 "I don't use level2 at all"). The record grades itself (`docs/orderflow/qqq_flow_ledger.md`).

Code: `backend/orderflow/qqq_flow.py`; fetcher kwargs in `backend/orderflow/tape.py` and `backend/orderflow/quotes.py`;
rider in `backend/sepa/cli.py` (`_qqq_flow`). Basket and weights: `docs/orderflow/qqq_flow_basket.md`. Chip:
`docs/orderflow/qqq_flow_chip.md`.

## 1. End to end

1. **Rider.** The existing cron line `2-57/5 9-15 * * 1-5 … sepa.cli trade-flash-watch` (repo `backend/crontab:225`)
   runs `trade_flash.run_watch`, its beats, the tape_control block — and then `_qqq_flow(started=…, dry_run=False)`,
   in its own try. It beats `qqq_flow` only when the pass says `ran: True`. Not called in the dry-run branch; a closed
   day never reaches it (the `MARKET_DAY_CMDS` gate). `RIDE_TRADE_FLASH = False` skips it (standalone cron lines then).
   The beat is read by nothing today (his call, §7 item 20).
2. **Pass** (`run_pass`, in this order): closed day → no run · dry run → no run · started more than `START_BY_SEC`
   into the cron pass → "late start" · **no Mongo → "no mongo" before the basket and before any fetcher** · replay
   needs a clock, is forced `final`, and runs `reset_replay(day)` first · basket (`qqq_basket.basket_for(day,
   allow_fetch=(source == "live"))`) · target = the last closed 5-minute bucket (`now − SETTLE_SEC`, floored) ·
   rounds of hops · prev close · the pass marker · the ledger rows (own try).
3. **Hops.** Each symbol (QQQ first, then the basket by weight) takes ONE hop per round,
   `[cursor, min(target, cursor + HOP_MAX_MIN))`, ordered by `(cursor, −weight, symbol)`, until every cursor reaches
   the target or the deadline (`START_BY_SEC`, lifted by `final=True`). A hop = `tape.fetch_trades(…, start_hm,
   end_hm, edges=bucket_edges(…), max_429=MAX_429)`:
   - `None` and `tape.last_fetch_failed()` → `mark_fail`, cursor stays, the name is not retried in that pass;
   - `None` and not failed → a clean empty bucket: the cursor advances with no sums;
   - `attrs["truncated"]` → ONE re-pull in 1-minute windows (`retried`); still truncated → `mark_fail("truncated")`,
     and the next pass goes straight to the 1-minute pull for that name (one pull, not two).
   NBBO only for the part of the hop inside `[09:30, min(16:00, rth_close_time(day)))` (13:00 on a half day), pulled
   from one minute before (never before 09:30) with the hop start as its own window edge, so the prevailing quote at
   the hop start is held. A failed NBBO pull never blocks the tape — those prints are tick-sided and counted as
   uncovered.
4. **Siding and sums** (`side_and_sum`): `tape.split_by_kind` → only `flow` (regular) prints are sided — auction
   crosses, non-flow, busted and summary prints never are; `volume` (auction crosses in, busted / summary out) feeds
   VWAP. Tick rule over the hop with the carry (`tick_sides_carry`, below); per RTH bucket
   `quotes.quote_rule_sides(flow, quotes, fallback_sides=tick)`; pre-market and after-hours buckets keep the tick
   rule. Blocks: `size >= darkpool.BLOCK_MIN_SHARES or price × size >= darkpool.BLOCK_MIN_DOLLARS`, signed by the
   same side. Any non-finite input or sum raises → `mark_fail("non_finite")`, cursor stays, nothing written.
5. **Apply** (`apply_hop`): ONE `update_one({_id, cursor: old}, {$set cursor/carry/px, $inc sums})`. A lost
   compare-and-set (another pass moved the cursor — a different cron line or a manual run, never the same line, item 8)
   drops the hop — never a double count — then the pass re-reads the
   cursor and keeps the name in its rounds. A bucket is written only by the hop that moves the cursor past it, so
   every bucket behind a cursor is immutable.
6. **Prev close** (`ensure_prev_close`): one adjusted daily bar of `prev_market_day(day)` per symbol per day; set
   only when the bar IS that day (Rule #7); skipped past the deadline.
   **2026-12-13:** the bar is dated by its UTC calendar date, not its ET date. Massive's day-agg stamp moved from
   05:00 UTC (00:00 ET) to 02:00 UTC (Sun 21:00 ET) at the 12-07 bar; the ET date of the new stamp is the day before,
   so `prev_close` was never set on the 12-08..12-11 docs. The Rule #7 check is unchanged (another day or a weekend
   bar is never used). Only the live pass day is filled; past docs are not backfilled. Tests:
   `test_day_bar_utc_date_qqq_2026_12_13.py`.
7. **Marker** (`finish_pass`): the LAST state write — `{target, started_at, finished_at, n_symbols, behind, failed}`.
   Inserted when absent; otherwise moved only when the stored target is `<=` this target, so a slow older pass never
   moves it backward.
8. **Cron slot — a long rider DELAYS the next push pass; it never overlaps it** (refix 2026-12-07, corrects spec
   §1.4 / §6 risk 4). The cron container runs `["supercronic", "/app/crontab"]` (`docker-compose.yml`) with no
   `-overlapping` flag, and supercronic's default is to hold a line's next tick while its last run is still going
   (`supercronic -h`: "-overlapping  enable tasks overlapping"). The cron log shows it on 12-02: `not starting: job is
   still running since …`, then `job took too long to run: it should have started 26.3s ago`. So a trade-flash-watch
   pass that runs past its 300 s slot makes the NEXT one start late — the trade flash, the tape bursts and the
   tape_control pushes with it. The deadline stops new hops only: no hop starts past `START_BY_SEC` (200 s from the
   cron pass start, `tc_t0`), but a hop in flight runs to its end — up to `HOP_MAX_MIN` (30 min) of one symbol's
   tape + NBBO, the 1-minute re-pull included. A pass therefore ends by about `START_BY_SEC` + the longest single hop
   (+ the marker and ledger writes, + the Python start-up before `tc_t0`). **Gate (P0, §11):** `START_BY_SEC` + the
   longest single 30-minute catch-up hop at the open `< BUCKET_SEC` (the cron period, pinned to the crontab's `/5`
   step by a test) — `qqq_flow.fits_slot(longest_hop_s)`; the window is `qqq_flow.open_catchup_hop()` (09:30–10:00),
   timed per symbol by `qqq_flow.time_hop` (`pull_hop` + `side_and_sum`, no Mongo). NOT measured on live data: the
   critic's 12-07 numbers are 5-minute pulls; a 30-minute hop at the open is several of those. If it does not fit:
   STOP and report (§7 item 8 options) — do not tune a constant. The compare-and-set still matters: a standalone
   line (§9), a manual run and the 17:10 nightly are different lines and DO run beside the rider.

## 2. State doc and pass marker

One doc per symbol per day per source in `qqq_flow_state` (TTL `STATE_TTL_DAYS` on `created_at`). DERIVED sums only —
no print, quote or book row is stored.

```
{_id: "{day}|{SYMBOL}" (+ "|replay"), day, symbol, source, created_at, updated_at,
 cursor: "10:00", carry: {px, dir}, prev_close, prev_close_day, fails: {n, last_at, last_why},
 b: {"0955": {bs, ss, zs, bu, su, zu, n, qn, qq, qm, qu, vs, pv, kn, kbu, ksu, kzu, px}}}
```

`bs/ss/zs` buy / sell / unsided shares of flow prints; `bu/su/zu` the same in $; `n` flow prints; `qn/qq/qm/qu` RTH flow
prints: total / quote-classified / at mid / uncovered; `vs/pv` volume-kind shares and Σ price × size (VWAP);
`kn/kbu/ksu/kzu` blocks; `px` last flow price of the bucket. Bucket keys are the bucket START in ET.

Pass marker `{_id: "{day}|_pass" (+ "|replay"), kind: "pass", day, source, target, started_at, finished_at,
n_symbols, behind, failed}` — **the only thing the served read keys on.** `as_of` = the target of the last FINISHED
pass, never a cursor: while the next pass is hopping, a doc already past `as_of` contributes only its buckets
`< as_of` (immutable), so every GET between two markers returns the same tape numbers. Rev 1 served the greatest
cursor and a GET during a pass saw 1–19 names [C3]. A code path that writes state docs and returns without
`finish_pass` freezes the chip at the old `as_of`; it goes stale after 15 minutes — said, never wrong.

## 3. Replay isolation [C1, C2]

A replay (`run_pass(now=<day 20:01 ET>, final=True, source="replay")`, run by the ledger script `--replay`) writes its
own docs (`…|replay`) and its own marker; `reset_replay(day)` deletes ONLY that day's docs with `source == "replay"`
(the filter is in the query), so a second replay replaces the first and the live record is untouched. A replay never
fetches weights live (`allow_fetch=False`). The live-vs-replay difference is now a real drift measurement.

## 4. The tick rule across hops [C13]

No fork of the tick rule. `tape.tick_rule_sides` takes no seed, so the previous hop's last flow price and direction go
in as a price PREFIX that is dropped after: `[px − dir, px]` when `dir` is ±1, `[px]` when 0, nothing for the first
hop. `next_carry` = the hop's last price and last non-zero side (else the old direction); an empty hop keeps the carry.
Pinned by test: equal to the whole tape on five cut sets (incl. cuts inside zero-tick runs and one-print hops); without
the carry all five differ.

## 5. The read and the words

`build_read` (pure) over buckets `< as_of`; "last 30 min" = buckets in `[as_of − tape.LATE_WINDOW_MIN, as_of)`.

- Per name: `delta_pct = 100 × (Σbs − Σss) / Σ(bs + ss + zs)` (the `tape.delta_summary` definition: unsided volume
  stays in the denominator); dollars, blocks, last price, VWAP (`Σpv / Σvs`, from 04:00 — his VWAP anchor), prior
  close, `coverage_pct = 100 × (Σqn − Σqu) / Σqn` (None before 09:30), `method` quote / mixed / tick by
  `quotes.MIN_USEFUL_COVERAGE_PCT`.
- Name states: `ok` · `behind` (cursor before `as_of`; `behind_s` said) · `missing` (no doc) · `no_prints` ·
  `bad` (any held bucket value that is not a finite number). Only `ok` names enter the basket; the weights are restated
  over them and the text says "{n_ok} of {n}, {weight_ok_pct}% of QQQ".
- Basket and groups: `weighted_delta_pct = Σ w_ok × delta_pct`; the same over the last 30 minutes.
- **Word** (`read_word`, the house SIGN rule — `tape.control_read`, NO dead band [C7 dead band: his call]):
  session and last 30 min both buyers → `buyers in control`; both sellers → `sellers in control`; anything else →
  `mixed`; no prints → `no prints`; no usable number → `no read`.
- `_control` is the ONLY door to `tape.control_read`, which raises on NaN / None / inf: any non-finite argument →
  `no read`, and `control_read` is never called [C7].
- Agreement: basket word vs QQQ's own word → "QQQ agrees" / "QQQ disagrees" / "QQQ unclear".
- Book leg: `QQQ_FLOW_BOOK_LEG = False` — `book_fn` is never called; `book = {state: "off", text: "book leg off"}`.
  Turning it on needs IBKR's written yes AND an amendment to the depth guards — both his.

### Chip state table (first match wins)

| When | `chip.text` | tone |
|---|---|---|
| no marker (`no_data`) | `🚦 QQQ flow · no read yet` | none |
| stale, a pass finished today | `🚦 QQQ flow · stale since {as_of}` | stale |
| stale, no pass today | `🚦 QQQ flow · stale — no pass today` | stale |
| `last_session` | `🚦 QQQ flow · last {Ddd MM-DD} {as_of} · {word}` | by word |
| `n_ok == 0` | `🚦 QQQ flow · no read — tape behind · {as_of}` | none |
| `last_pass` | `🚦 QQQ flow · last pass {as_of} · {word} · {n_pos}/{n_ok} · {agreement} · unmeasured` | by word |
| `live` | `🚦 QQQ flow · {word} · {n_pos}/{n_ok} · {agreement} · unmeasured · {as_of}` | by word |

Tone: buyers → buy, sellers → sell, mixed → mixed, no prints / no read → none.

### State, stale and refresh (pure, `view_for`)

- Rider window = a market day, `RIDER_FIRST_HM` (09:02) to `RIDER_LAST_HM` (15:57) + `STALE_SEC` (16:12).
- `stale` = inside that window AND no pass finished for `STALE_SEC` (counted from 09:02 at the earliest). It cannot
  fire before 09:17, after 16:12, on a closed day, or during the 09:02 catch-up.
- `state`: no marker → `no_data`; marker not today, or today closed → `last_session`; today after 16:12 →
  `last_pass`; else `live`.
- `refresh_s` (the FE re-arms from each response): 300 with no marker, outside the window or once stale; otherwise
  `min(300, max(30, finished_at + 330 − now))` — the poll lands just after the next pass is due and retries every 30 s
  only while that pass is merely late.

"Tape behind N s" replaces "feed blind": this build does not use the socket; its hole is a failed REST pull, always
said with the name left out and the covered weight restated.

## 6. Constants and where they come from

| Constant | Value | Source |
|---|---|---|
| `BUCKET_SEC` | 300 | `chart_maps.gajjala.constants.PASS_CADENCE_SEC` |
| `SETTLE_SEC` | 30 | `GC.BAR_SETTLE_SEC` |
| `START_BY_SEC` | 200 | `orderflow.tape_burst_kinds.KINDS_BUDGET_SEC` (start guard and deadline) |
| `MAX_429` | 3 | `orderflow.tape_control.MAX_429` |
| `STATE_TTL_DAYS` | 14 | `GC.READS_TTL_DAYS` |
| `STALE_SEC` | 900 | `GC.STALE_AFTER_SEC` |
| `TAPE_OPEN` | 04:00 | `daytrading.data.ET_PREMARKET_OPEN` |
| late window | 30 min | `tape.LATE_WINDOW_MIN` |
| blocks | 10,000 sh / $200,000 | `darkpool.BLOCK_MIN_SHARES` / `BLOCK_MIN_DOLLARS` |
| quote span | 09:30–16:00 | `quotes.SESSION_START` / `SESSION_END`, `rth_close_time` for half days |
| coverage label | 60% | `quotes.MIN_USEFUL_COVERAGE_PCT` (house label, not a gate) |
| `RIDER_FIRST_HM` / `RIDER_LAST_HM` | 09:02 / 15:57 | MIRROR of `backend/crontab:225` — a test parses the crontab |
| `RIDER_PHASE_SEC` | 120 | derived |
| `HOP_MAX_MIN` | 30 | MINE (ops, memory bound); it also sizes the in-flight hop past the deadline (§1 item 8) |
| `QUOTE_LOOKBACK_MIN` | 1 | MINE (ops) |
| `RETRY_EDGE_MIN` | 1 | MINE (ops) [C11] |

The fine print formats every number from these constants (a test pins that none is retyped).

## 7. Why REST, not the socket

Massive socket (`/live/feed-status`, 2026-12-07): 67 kicks, 2,096 s blind in about 2 h (≈29%); 15.27% median blind over
6 sessions, 28.8% on 11-23; state lost on every api restart; not replayable. `/live/accumulation` counts auction
crosses and never resets per session (AAPL buy ratio 0.95 on 12-07 — pre-existing, not changed here). REST pulls of
closed buckets are complete, replayable and gradable.

## 8. Fetcher kwargs (§3.2)

`tape.fetch_trades(symbol, day, *, max_429=None, start_hm=None, end_hm=None, edges=None)` and
`quotes.fetch_quotes(symbol, day, max_pages=MAX_QUOTE_PAGES, *, start_hm=None, end_hm=None, edges=None, max_429=None)`:
defaults byte-identical (04:00–20:00 / the session, `WINDOW_EDGES_ET` read at call time, uncapped 429 retry on quotes).
`tape.last_fetch_failed()` (thread-local, reset at the top of every `fetch_trades`) is True after a rate-limit
abandon, a failed window or a missing key; False after a clean pull that held no prints — without it a quiet bucket
would stall its cursor, or a failed pull would read as zero flow.

## 9. Crontab — default: NO change

The rider needs no edit (the trade-flash line already carries it). His options (§5.4), exact lines:

```
2-57/5 4-8 * * 1-5 /usr/local/bin/python -m market_hours.gate orderflow.qqq_flow
```

```
3-58/5 9-15 * * 1-5 /usr/local/bin/python -m market_hours.gate orderflow.qqq_flow
12 17 * * 1-5 /usr/local/bin/python -m market_hours.gate orderflow.qqq_flow_ledger
```

The first starts the pulls at 04:02 instead of 09:02 (otherwise the 09:02 pass catches up 04:00–09:00, ≈53 s
measured). The pair replaces the riders (then `RIDE_TRADE_FLASH = False`); running both is harmless — the
compare-and-set drops the second. Either choice moves `RIDER_FIRST_HM` / `RIDER_LAST_HM` in the same commit (the
mirror test fails until it does).

## 10. Measured 2026-12-07 (critic, one session, api container, pull only, sequential)

Scripts: `/private/tmp/claude-501/-Users-ajay-clinet-test/2ced0bf8-920d-4009-be24-082dc21c5651/scratchpad/qqqflow/critic/probe_hop.py`,
`/private/tmp/claude-501/-Users-ajay-clinet-test/2ced0bf8-920d-4009-be24-082dc21c5651/scratchpad/qqqflow/critic/probe_catchup.py`
(`fetch_windowed` called directly, 21 symbols).

| Pass | Pull sec | Trades | Quotes | 429s |
|---|---|---|---|---|
| 09:30–09:35 | 64.2 | 853,876 | 715,545 | 0 |
| 12:00–12:05 | 21.4 | 147,139 | 204,379 | 0 |
| 15:55–16:00 | 44.8 | 534,561 | 555,400 | 0 |
| 04:00–09:00 catch-up | ≈ 53 (3 of 10 hops sampled: 15.9 s) | 292,395 in the 3 hops | none | 0 |

Heaviest single pulls: NVDA trades 339,898 rows 12.65 s; QQQ quotes 315,998 rows 11.72 s. Siding CPU on the open-sized
tape: tick 0.06 s, quote rule 1.28 s, `print_kind` 0.40 s. Worst case seen ≈ 126 s of the 200 s budget. ONE day.
Still UNMEASURED: peak RSS through the real path; 429s per cron pass; **the longest single 30-minute hop at the open**
— the 200 s budget bounds when hops START, not when the pass ENDS (§1 item 8), so 126 s is not the slot bound.

## 11. P0 re-measure (main session fills this — through the shipped code, outside RTH)

| Day | Pass | Seconds | Trade rows | Quote rows | 429s | Peak RSS | Notes |
|---|---|---|---|---|---|---|---|
| 2026-12-07 | 09:30 | 65.05 | 623,191 | 711,016 | 0 | 314.5 MB | 21 symbols, through `pull_hop` |
| 2026-12-07 | 12:00 | 21.74 | 83,271 | 242,320 | 0 | 314.5 MB | |
| 2026-12-07 | 15:55 | 45.67 | 528,937 | 615,376 | 0 | 314.5 MB | |
| 2026-12-07 | whole-day replay | 559.4 | — | — | — | 744.7 MB | `run_pass(20:01, final, replay)`, in-memory state, Mongo writes blocked; 643 hops; GOOGL failed (Massive read time-outs, 3 of 6 windows) and stayed behind |

Slot gate (§1 item 8) — one row per symbol for `qqq_flow.time_hop(sym, day, *qqq_flow.open_catchup_hop())`
(09:30–10:00, through the shipped code, no Mongo), outside RTH, one throwaway container:

| Day | Longest hop symbol | Hop seconds | Trade rows | Quote rows | Retried | `START_BY_SEC` + hop | `fits_slot` (< `BUCKET_SEC`) |
|---|---|---|---|---|---|---|---|
| 2026-12-07 | NVDA | 20.941 | 690,100 | 475,574 | none of 21 | 220.9 | True (overrun −79.1 s) |

**2026-12-07 (fix round, run 19:48–20:06 ET, after the close).** `--probe` now ends with the slot gate above
(`slot_gate` in `backend/scripts/qqq_flow_ledger_report.py`: `time_hop` per symbol over `open_catchup_hop()`, then the
engine's `slot_overrun_s` / `fits_slot`; a failed hop leaves the longest UNMEASURED, which never passes). One
throwaway `cheetah-api:latest` container (`--cpus 4 --memory 3g --network cheetah-market-app_default`, worktree
mounted read-only), every pymongo write blocked (`scripts.resiliency_study.block_writes`; 0 attempted). 21 symbols, 0
HTTP 429s in any pass or hop, none retried; the 21 catch-up hops took 79.99 s summed (2,095,867 trades, 3,428,654
quotes); peak RSS 757.9 MB after them. The whole-day replay ran with the engine and ledger collections in memory (no
live Mongo write) — GOOGL's pull timed out, so that row is one symbol short; the main session's earlier replay of the
same day took 587.4 s, peak 732.9 MB, nothing failed. ONE day. The two FE fixtures
(`frontend/src/test/fixtures/qqqFlowRead.json`, `qqqFlowLedger.json`) are now real payloads from that container: the
read from a replay to 11:39:12 ET (target 11:35, `build_read` + `view_for`, `qqq_flow_api.dumps`), the ledger from
`qqq_flow_ledger.payload()` after the whole-day replay. Scripts: `/private/tmp/claude-501/-Users-ajay-clinet-test/2ced0bf8-920d-4009-be24-082dc21c5651/scratchpad/qqqflow/fix1/`
(`run.sh`, `probe_wrap.py`, `gen_fixtures.py`).

`fits_slot` False → STOP and report; the rider does not go live (spec §5.1). After the first live session, also grep
the cron log for `job took too long to run` on the trade-flash-watch line.

Drift (replayed day vs one whole-day `fetch_trades` + `fetch_quotes` + `analyze_tape`, and vs the Watch VWAP):

| Symbol | Δ delta % | Δ VWAP | Notes |
|---|---|---|---|
| QQQ | | | |
| NVDA | | | |
| CSCO | | | |

## 12. What is NOT claimed

Order flow leads by seconds to about a minute; no study shows it calls the day. The word is the sign of a weighted
delta, not a forecast. Nothing reads it. It is graded forward by the ledger and stays UNMEASURED until he sets a bar.
