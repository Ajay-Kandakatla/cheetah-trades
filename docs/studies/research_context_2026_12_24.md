# Research context study — the test of one added field (2026-12-24, WP-6)

**Research only. Every threshold is an UNMEASURED hypothesis. Nothing here is a gate, a filter, a score or a second A+
rule.** Strict SEPA 8/8, the A+ gates, the scanners, the broker, orders and risk are untouched. No module of the app
imports this code.

Ajay, 2026-12-24 14:44 CT (relayed from Dot chat): "Can you please update the latest rules for scans please I would
like those to get updated" and "Yes please. Love this didnt realize minervini changed the rules." Per that message the
horizons, the Luk sessions and the benchmarks are accepted as **research hypotheses**, and the Massive history step is
a **dry run only**.

Spec: `research_ctx/spec.md` v2.1 §4 (the /measure plan) and §5 WP-6.

## What was built on 2026-12-24

| Piece | Where | State |
|---|---|---|
| Study engine (trade model, costs, random-removal p, Holm, verdict words, funnel, size rule) | `backend/scripts/research_context_study.py` | built, tested on **synthetic** rows only |
| Latency table (§4.4a) | same, `latency` mode | built; run once on stored rows (below) |
| Massive dry run (§4.10) | same, `dry-run` mode | built; run once (below). **0 requests** |
| Freeze check (§4.9) | same, `study` mode | refuses: there is no freeze yet |
| Tests | `backend/tests/test_research_ctx_study_2026_12_24.py` | 44 pass, 1 skipped (parity with entry-quality `quote_at`, which is not on main yet) |

**Not done, on purpose:** no quote or bar fetch, no outcome on a real signal, no freeze, no verdict. HOLDOUT has not
started. Those wait for his yes on the fetch scope (HIS CALL #10).

## How it runs

```bash
cd backend
.venv/bin/python -m scripts.research_context_study latency --latency <latency.jsonl>
.venv/bin/python -m scripts.research_context_study dry-run --signals <alerts.jsonl> --latency <latency.jsonl> --cache <study cache> --local-bars
.venv/bin/python scripts/research_context_study.py --help        # runs as a file too (refix 2026-12-24 night)
.venv/bin/python -m scripts.research_context_study study --freeze <freeze folder>
```

- Each mode refuses inside 09:30–16:00 ET on a session (13:00 on a half day): exit 4.
- `<latency.jsonl>` is the WP-5 recorder's file as written (`scripts/research_context.py latency`), one format:
  `{"source": <probe key>, "row": {...}}`, keys `gajjala`, `luk_long`, `luk_short`, `lane`, `push`. An unknown key, a
  flat row, an empty table, no measured time to fill or no filled lane order is refused (exit 4), never printed as an
  empty table. `dry-run --latency` refuses rather than run without the time to fill. The same file can be passed as
  `--signals`; its lane and push lines are timings, never signals.
- `study` refuses without `design.json` + `design.sha256` and `prereg.json` + `prereg.sha256`, or when a hash
  differs: exit 4.
- Any fetch mode (`fetch`, `fetch-quotes`, `fetch-bars`, `fetch-history`, or `--fetch`) exits **3**,
  `scope_not_approved`, before a request is built. `fetch_history(plan, *, fetcher)` has no default fetcher and
  refuses before calling it.
- Input rows are the read-only dumps: each row carries `source` (`gajjala_alerts`, `luk_alerts`, `luk_short_alerts`,
  `gajjala_lane`, `push_history`) and the stored field names unchanged.

## Clocks

- `entry_bar_t` is a naive ET stamp of the bar's close (`chart_maps/gajjala/latency.close_of`). Every other stamp is UTC.
- Publication P = `claimed_at`. `at` (the pass start) is never publication.
- One signal definition for WP-5 and WP-6 (`research_context.snapshot.is_signal`, refix 2026-12-24 night): Gajjala
  `GG:` or `SHADOW:GG:` without `#`, never `GGD:` / `GGX:` / `GGS:`; Luk long `LUK:` / `SHADOW:LUK:` without `#`;
  every Luk short row without `#`. A `SHADOW:` claim is the same gate's A+ recorded while the push mode was shadow:
  a signal, labelled `shadow`, and never in a "pushed" latency group whatever its `state` says.

## Trade model (§4.4)

- Entry: the first real ask (long) or bid (short) at or after P + d, waiting at most `FILL_QUOTE_WAIT_SEC` (60 s, MINE).
- Five delays d = p10 / p25 / p50 / p75 / p90 of the **observed** time to fill. R = the mean over the delays that filled;
  "not filled" only when all five miss. A delay of 0 or less is refused.
- The feature quote is the last one at or before P (older than 60 s = `stale_quote`). The fill quote is at or after
  P + d. They are always different reads: a check refuses feature time ≥ fill time.
- Exit, Gajjala: stop, +1R (`LEDGER_R_MULT`), or the session end. Luk: stop, or a 9-EMA close time handed in by the
  caller. A stop and a target in the same minute = the stop. The exit fills at the first quote that actually crossed,
  **never at the stop price**: a gap fills at the gapped quote.
- Not filled is counted, never dropped: `no_quote`, `stop_first`, `window_closed`, `zero_risk`, `invalid_stop`.
- OLDER has no stored P: bar close + five publish-delay quantiles × five fill delays = 25 cells, labelled `modeled`.
- A simulated fill is never written into a snapshot row or a ledger.

## Costs (§4.5)

- Gross = midpoint to midpoint. Net = real ask / bid, slippage, commission and fees (`scalping/costs.py`), borrow.
  Risk is from each one's own fill to the stop; R on the planned risk is kept beside it.
- Slippage per side = the larger of **depth** = half-spread × max(0, Q ÷ S − 1) and **volume** = (H5 − L5) × √(Q$ ÷ V5$)
  over the last five closed 1-minute bars. Both multipliers are 1 (MINE, UNMEASURED).
- No quote, no displayed size, an unconfirmed size unit (shares or round lots), no order size or V5$ = 0 →
  `cost_unknown`. The trade leaves the net column and is counted. **Never zero, never 5 bps.**
- Borrow: the `ibkr_borrow` annual fee %, per calendar day held over 365 days (`short_interest/borrow.py`). An intraday
  hold is charged one day (MINE, conservative). No rate → `borrow_unknown`, out of net, counted.
- Sensitivity rows, never a verdict word: (1) the old fixed P + 30 s and 5 bps per side, as one row; (2) observed
  latency with half-spread only; (3) `hub_claim` delays only.

## Verdict words (§4.7, §4.8)

- Statistic = mean gross R kept − mean gross R dropped. p = share of 10,000 random removals inside the same date and
  ET clock hour, the same count removed there, at least as far from the removals' mean, two-sided, +1 correction.
  Strata where nothing can vary are counted.
- Intervals: `cluster_delta_ci` from `scripts/gajjala_study.py`, by date and by symbol (fewer than 20 clusters on a side
  = no interval).
- Alpha: 0.05 split equally over the three cohorts (0.0167 each), then Holm inside the cohort. The first step of a
  three-test cohort is 0.0056, as in spec §4.8.
- **EDGE** = Holm passes, both gross intervals above 0, net difference above 0, same sign without the top 3 names, and
  the per-arm size target met. **INVERTED** = the mirror. **COST EFFECT** = net intervals separate, gross do not.
  **TOO SMALL** = under the size target. **PAYS** (separate) = the kept trades' own net interval above 0 on both
  clusterings. Otherwise **NULL**.
- **Only HOLDOUT gets a word.** DEV and OLDER print "descriptive", never a verdict word.
- A cohort whose smallest visible gap is over 0.5R (MINE) is **recording only**: no test, no verdict.
- Refused outright: two rule segments in one read; any `mkt.*` field joined to an outcome (index regime = signal counts
  only until the shadow day tags' 30-week read); a cut on fewer than 100 rows of the strategy's live rule segment
  (body-close rows for Gajjala).
- Unknown is shown: kept / dropped / unknown, then a second line with unknown counted as dropped. G3's
  `no_obstacle_found` is its own cell, outside the test.

## Observed latency, from stored rows, 2026-12-24 after the close

One read-only probe (0.009 s) dumped the timing fields. A timing, not a result. p10 / p50 / p90 (n):

| Step | Source | Group | p10 / p50 / p90 s | n |
|---|---|---|---|---|
| publish delay | gajjala_alerts | `GG:` pushed | 67.0 / 71.7 / 89.6 | 213 |
| publish delay | luk_alerts | 1m pushed | 152.1 / 266.7 / 326.0 | 229 |
| publish delay | luk_alerts | 1m shadow | 133.1 / 253.5 / 274.9 | 280 |
| publish delay | luk_alerts | 5m pushed | 81.0 / 91.0 / 107.0 | 58 |
| publish delay | luk_alerts | 5m shadow | 73.6 / 75.9 / 89.1 | 68 |
| publish delay | luk_short_alerts | 5m shadow | 77.9 / 79.0 / 79.6 | 32 |
| time to fill | gajjala_lane | all | 2.8 / 55.6 / 178.6 | 21 |
| time to fill | gajjala_lane | hub_claim | 2.0 / 3.7 / 6.0 | 6 |
| order to fill | gajjala_lane | all | 1.0 / 3.0 / 5.0 | 21 |
| push to device | push_history | `gajjala_setup` | 0.0 / 0.0 / 2.0 | 188 |
| push to device | push_history | `luk_setup` | 0.0 / 0.0 / 1.0 | 259 |
| time to fill | luk long / short | borrowed from gajjala_lane | 2.8 / 55.6 / 178.6 | 21 |

Order size Q$ on filled lane orders (paper, n 21): p10 $137 · p50 $754 · p90 $4,104.

Splitting Luk by frame matters: his 1-minute rows publish about 4 minutes after the bar, his 5-minute rows about 80 to
90 seconds. The spec's single pooled Luk median (244 s) mixed the two.

Limits: the 21 fills are **paper** market orders; they mix `hub_claim` and the older once-a-minute orders; long lane
waits stay in the count; **his own reaction time is not recorded anywhere**; Luk has no lane, so Luk borrows Gajjala's
time to fill. Push → device is the first delivery receipt minus the push stamp, in whole seconds; 25 of 472 pushes
had no receipt and are not in that count.

**Refix 2026-12-24 (evening).** The first version of this table came through a scratch adapter: the study read flat
rows (`gajjala_alerts`, `push_history`, `receipts[].at`) while the WP-5 recorder writes `{source, row}` lines
(`gajjala`, `push`, `receipts_at`). Run on the real `latency.jsonl` it printed an empty table, order size n 0, and
exited 0; the dry run lost the time to fill and printed 1,760 quote calls. The study now reads the recorder's format
only, refuses anything else, and a test runs probe → recorder → file → study. Re-run on the real file
(1,478 lines): the table above, Q$ n 21, and the dry run's 1,744 quote calls, with no adapter. The same refix fixed the
median cut: it kept only `break_on: body_close` rows, which Luk rows never carry, so the Luk long cut (L2, L3) could
never be frozen. The cut now takes each strategy's **live rule segment**, the segment of its latest-dated row (Gajjala:
body-close rows only, never `pre_body_close`; Luk: the `pre_body_close` label `snapshot.row` gives every Luk row). Two
segments on that day, or a row of another strategy, are refused.

## Massive dry run (§4.10), 2026-12-24 after the close

No local study cache exists today, so every bar file reads as missing. 0 requests, no key read.

| Strategy | Window | Signals | Names | Sessions | Minute-days missing | Daily names | Quote windows | Quote calls (1 page / cap 8) |
|---|---|---|---|---|---|---|---|---|
| Gajjala | DEV, stored | 231 | 181 | 50 | 223 | 184 | 426 | 426 / 3,408 |
| Gajjala | DEV rebuilt, 2025-10-15 → 2026-10-14 | ~477–2,008 (estimate) | — | 251 | ≥ 1 per signal | — | — | — |
| Gajjala | OLDER, 2025-02-03 → 2025-10-14 | ~334–1,408 (estimate) | — | 176 | ≥ 1 per signal | — | — | — |
| Luk long | DEV | 667 | 493 | 38 | 632 | 496 | 1,254 | 1,254 / 10,032 |
| Luk short | DEV (forward only) | 32 | 31 | 2 | 32 | 34 | 64 | 64 / 512 |

- Totals over the stored signals: 887 minute-days, 714 daily names (counted once per row), 427 grouped days for the two
  rebuilds, 1,744 to 13,952 quote calls. The logged `rvol_same_clock` field alone would add 3,859 minute-days; it is a
  logged field, not a test.
- The estimate ranges use the p10–p90 of stored Gajjala signals per session (over the 50 sessions with stored alerts)
  times the sessions in the window. A rebuild names the real signals.
- Coverage today with no fetch: 0% (no quote is on file). After a fetch, if every call answers: Gajjala 92%, Luk long
  95%, Luk short 100%. The rest have no `claimed_at` (suppressed or late rows) and would need modeled P.
- **Unknown until one approved call:** whether the Massive plan serves dated quotes that far back; how many pages busy
  names need; the unit of displayed size.

## Refix 2026-12-24 (night): local grouped-daily bars first, then the dry run again

His words: "use existing grouped daily bars before approving 7,650+ historical calls".

**Inventory, read-only** (one 0.15 s Mongo sample of 400 docs, file listings, no fetch):

| Source | Span | Symbols | Basis | As-of | Study use |
|---|---|---|---|---|---|
| Mongo `price_cache` (also the SEPA scan input) | first bar p50 2024-12-23 (min 2024-05-28) → last bar 2026-12-24 | 7,061 docs; bars p50 502 | split-adjusted as of each doc's `cached_at` | `cached_at` 2026-05-30 → 2026-12-24 | **never** (spec §2.2 #5) |
| `~/.cheetah/prices/*.parquet` | first 2024-09-12 → last 2026-12-24 (sample of 150) | 3,150 files | split-adjusted (same loader) | file mtimes to 2026-12-24 | **never** (§2.2 #5) |
| SI extreme study, `grouped/raw` | 2023-08-30 → 2026-11-23 | ~12.9k a day | as printed (manifest `GROUPED_PARAMS`) | written 2026-11-23 | accepted |
| SI extreme study, `grouped/adj` | 2023-08-30 → 2026-11-23 | ~12.9k a day | split-adjusted as of 2026-11-23 | written 2026-11-23 | refused (basis) |
| SI track record study | 2026-01-12 → 2026-11-23 | ~12.9k a day | as printed (manifest) | written 2026-11-23 | accepted |
| Insider-buys study, `massive/grouped` | 2017-01-03 → 2026-12-15 (2,502 sessions) | 12,798 on 12-15 | not declared; **equal** to the two above on 672 final days (7,966,046 symbol-days) | written 2026-12-16 | accepted by agreement |
| DM-ahead older study | 2003-09-10 → 2016-12-30 | 7,957 on the last day | not declared, no overlap | written 2026-12-19 | refused (unknown) |

- **Finality, measured today:** both SI studies' 2026-11-23 files, written 19:57 and 22:20 ET that day, differ from the
  insider-buys copy (written 12-16) on 1,393 of 12,852 names (volume, plus 7 opens). So a file counts only when it was
  written on a **later ET day** than the session it holds (my rule, from that evidence; HIS CALL to change).
- `research_context/bar_sources.py`: a source is used only with a declared as-printed basis (marker or manifest) or
  proven equal to one on every overlapping final day; a split-adjusted or unproven source is refused; the first
  accepted final file serves a session and keeps its source and as-of; a name absent from a served file is **not**
  covered. A daily need = the 60 sessions before D (`USABLE_PRIOR_SESSIONS`; Luk short 252, `PRIOR_LEADER_SESSIONS`)
  plus, for Luk, D+1..D+10 (`LUK_HORIZON_SESSIONS`); sessions from today on are left out and counted.

**Dry run again** (`--local-bars`, sockets blocked, 0 socket attempts, 0 requests; the WP-5 recorder file, 1,478 lines):

| | Before | After local bars |
|---|---|---|
| Daily range calls (one per name) | 684 | **333** (130 + 221 + 0 names covered) |
| … or per-name calls if the 6 missing sessions are fetched as grouped days | — | **39** + 6 grouped days |
| Grouped days for the DEV and OLDER rebuilds | 429 | **0** (all 429 on file) |
| Grouped days missing, distinct (2026-12-16 → 12-23) | — | 6 |
| Minute-days (signals) / logged `rvol_same_clock` | 841 / 3,634 | 841 / 3,634 (unchanged) |
| Quote calls, 1 page / page cap | 1,744 / 13,952 | 1,744 / 13,952 (unchanged) |

**Minute bars and quotes cannot come from daily bars**; they remain the bulk of the bill. The 39 names absent from a
served file are new listings, renames and no-print days (e.g. AMRO, AVZO, NTZ); a per-name call may return nothing for
them either.

**Other refixes the same night:**
- `python scripts/research_context_study.py` works: backend goes first on `sys.path` and the scripts folder leaves it,
  so `scripts/research_context.py` no longer shadows the package (it failed with a circular import).
- Halt: only `halted_before_P` is stored. A first halt after P no longer reaches `as_of` (now P) or
  `inputs.first_halt_time`, and the driver's inputs blob keeps `{halted_before_P, reason}` instead of the halt row.
- Two missing tests added: an edited value in the LAST line fails `verify` (a full rehash of it shows at the head),
  and a bar still open at the fill never feeds slippage.
- Tests: `backend/tests/test_research_ctx_bars_2026_12_24.py`.

## Prior readers of OLDER (critique C24, repeated here)

A text search of `eod-audits/research/` and `docs/gajjala/` for dates 2025-02-03 → 2025-10-14 found no study that read
A+ outcomes in that window. The 250-session Gajjala study ran 2025-10-15 → 2026-10-13 (`docs/gajjala/study_2026_10_13.md`
lines 236, 441). Other hits are a squeeze study's publish window, the strategy-lab placebo dates, and Luk source quotes,
none of them A+ outcomes. **OLDER stays OLDER**, descriptive only, read once.

## Still his call

- **#10 the fetch scope:** which strategies, how far back, and the call cap. Without it there is no freeze, no G2 / L2,
  no cost table, no simulated fill and no verdict.
- The order size (paper-lane median, $754) and the time to fill (21 paper orders, not his own hand).
- One day of borrow for an intraday short (my convention).
