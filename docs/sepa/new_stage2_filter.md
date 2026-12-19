# 🆕 New Stage 2 — SEPA filter chip and card tag (2026-12-18)

## The ask, verbatim

Ajay, 2026-12-18:

> "Can you do a filter for me in SEPA, recently moved from S3 to S2 or S1 to S2 or S4 to S2.. In what ever way but new one. I wanna see recent turned ones.."

(The same message asked how "net social sentiment" is measured. That is not part of this build.)

## The rule, in plain words

A name is listed when ALL four hold:

1. It is **Stage 2 now** — the scan's own Stage read (the Stage chip on the card), never recomputed.
2. It **turned** Stage 2 (a Stage-2 session whose previous session was not Stage 2) no more than
   `NEW_STAGE2_WINDOW_SESSIONS` sessions before the last bar.
3. It was **out of Stage 2 on each of the `NEW_STAGE2_MIN_SESSIONS_OUT` sessions** right before that turn.
4. **Every read is known.** A name without enough bars to read all `window + sessions-out` sessions back is
   left out, never guessed.

Consequences:

- A long-standing Stage 2 that dipped out for fewer than `NEW_STAGE2_MIN_SESSIONS_OUT` sessions and came back
  is NOT new.
- A real turn, then a slip out, then Stage 2 again now: still listed, dated at the FIRST turn; the tag adds
  ` · back in <date>` (the most recent session it came back in).
- Stage 1, 3 or 4 before the turn — the tag says which. Stage 3 includes the volume downgrade
  (`sepa/stage.py`: moving-average stack already Stage 2, volume read distributing or outflow); the tag's
  detail says when that was the only reason (`from_volume_only`).

The stage definitions are those of `backend/sepa/stage.py` (`stage.classify`). No book chapter or page is
cited for the new rule: the window and the sessions-out number are **owner settings, not book numbers**.

## Constants and code

| Name | Value | Where |
|---|---|---|
| `NEW_STAGE2_WINDOW_SESSIONS` | 10 | `backend/sepa/stage_turn.py` — HIS CALL #1 |
| `NEW_STAGE2_MIN_SESSIONS_OUT` | 10 | `backend/sepa/stage_turn.py` — HIS CALL #2 |
| `STAGE_MIN_BARS` | 221 | derived: `rolling(200)` + the `iloc[-22]` slope reference in `stage.classify` |

- `backend/sepa/stage_turn.py` (pure, no I/O): `rule()` (the two numbers, clamped: window ≥ 0, sessions-out ≥ 1,
  read at call time), `rule_lines()` (the ONE author of the rule's words), `stage_as_of(df, k)`,
  `walk(df, stg)`, `recent_turn(df, stg)`.
- `stage_as_of` cuts the frame at the session and runs the scan's own two engines
  (`volume.analyze` → `stage.classify(df, vol=...)`). Geometry first: `stage.classify` reads `vol` only inside
  the Stage-2-geometry branch, so a non-Stage-2 geometry skips `volume.analyze` (pinned by test).
- Dates come from `prices._day_index` — the bar's own calendar date, never converted to ET (the 02:00 UTC
  Massive day-bar stamp of 12-07 reads 12-07).
- `backend/sepa/scanner.py`: every row on both builders (`_analyze_symbol`, `_hot_recompute`) carries
  `stage_turn` (a 9-key dict or `null`); both payloads carry `stage_turn_rule`
  (`{"window_sessions", "min_sessions_out"}`). No score, gate, verdict or history change.
- `backend/supply_demand/rules_info.py`: ℹ️ section `sepa_new_stage2`, right after `sepa_bounce`, built from
  `stage_turn.rule_lines()`.

The `stage_turn` dict: `from_stage`, `entered_date`, `sessions_ago`, `back_in_sessions_ago`, `back_in_date`,
`as_of`, `path` (the sessions-out look-behind, oldest → newest, run-length collapsed — a stage can repeat,
e.g. `[3, 1, 3, 1]`), `from_volume_only`, `stage2_sessions`. Builtin types only (the scan writes
`latest.json` with `default=str`, which would turn a numpy int into a string).

## Why the scan's own bars and not stored history

Rejected: `candidate_snapshots` (stored per-run rows). It has no row on any day the scan skipped the name
(liquidity floor, stale, < 220 bars), it keeps 45 days, it depends on which run was last that day, and it
is frozen to the classifier version that wrote it. `sepa_stage_history` keeps the latest stage only.

It does NOT simply agree with the re-read. On the 12-18 scan, the shipped rule run on the stored
last-run-of-day stages vs on the bars:

| Compared | Result |
|---|---|
| Verdict, 243 Stage-2 names | equal 229 · contradicted 7 · undecidable 7 (no stored row) |
| The 70 flagged | confirmed 66 · contradicted 2 · undecidable 2 |
| Reads the walk consumed | agree 2,857 · disagree 23 · no stored row 45 |

A past session is re-read from the latest bars and can read differently from what the page showed that
day — 123 of 35,987 reads (0.34%) on 12-18, 0.0%–1.2% by date, cause not established
(`backend/scripts/stage_turn_probe.py`, the "every analyzed name x 20 sessions" block). So a tag's
`entered_date` can now and then differ from what the page showed on that day.

## What the list looks like (measured, read-only, scan of Fri 2026-12-18)

Re-run on 12-18 at 22:14 ET with `backend/scripts/stage_turn_probe.py`; every count below reproduced the
planner's and critic's probes exactly.

**Shipped rule (10 / 10): new 70 · old 172 · unknown 1, of 243 Stage-2 names.**

| Of the 70 | Count |
|---|---|
| from Stage 1 / Stage 3 / Stage 4 | 32 / 38 / 0 |
| volume-only (MA stack already Stage 2) | 5 |
| in candidates / `is_buyable` | 51 / 22 |
| `rs_rank` < 70 or null | 9 |
| `sessions_ago` 0 / 1 / 2 / 3 / 4 / 5 / 6 / 7 / 8 / 9 / 10 | 18 / 7 / 9 / 2 / 2 / 5 / 2 / 5 / 3 / 8 / 9 |
| collapsed `path` length 1 / 2 / 3 | 52 / 17 / 1 (REAL → `[1, 3, 1]`) |

Longest collapsed path in ANY 10-session out-of-Stage-2 stretch over every analyzed name: 9 items
(OLED → `[4, 1, 4, 1, 4, 1, 4, 1, 4]`); the planner's one-third sample found 8 (ASST). The cap is
`NEW_STAGE2_MIN_SESSIONS_OUT`; no consumer may assume "at most 4" or "distinct".

**Label honesty.** 18 of the 70 slipped out of Stage 2 at some point after the dated turn; 8 of those were
not Stage 2 on the previous session and came back on the last bar; for 5 of those 8 the stage they left
differs from the label's `from_stage`. What the tag does about it: `back_in_sessions_ago` / `back_in_date`
(the most recent turn) print ` · back in <date>`, and the tap detail says "Stage 2 on N of the M sessions
since the turn". Whether these names belong on the list is HIS CALL #2b.

**The same rule as of each of the last 11 sessions** (names whose frame ends 12-18):

| session | Stage 2 | new | share | turned that day | volume-only | came back that day under an older date |
|---|---|---|---|---|---|---|
| 12-18 | 242 | 70 | 29% | 18 | 5 | 8 |
| 12-17 | 201 | 60 | 30% | 8 | 5 | 9 |
| 12-16 | 170 | 59 | 35% | 12 | 5 | 7 |
| 12-15 | 142 | 47 | 33% | 2 | 5 | 2 |
| 12-14 | 174 | 57 | 33% | 3 | 6 | 4 |
| 12-11 | 203 | 60 | 30% | 5 | 4 | 10 |
| 12-10 | 183 | 50 | 27% | 6 | 2 | 0 |
| 12-09 | 265 | 87 | 33% | 11 | 3 | 2 |
| 12-08 | 292 | 96 | 33% | 8 | 4 | 11 |
| 12-07 | 290 | 88 | 30% | 13 | 5 | 1 |
| 12-04 | 323 | 104 | 32% | 25 | 6 | 8 |

47–104 names, 27–35% of Stage 2, on every session. The Stage-2 population itself went 323 → 142 → 242
inside ten sessions, so most turns are that churn.

**Window N × sessions-out M on 12-18** — names flagged of 243 Stage 2 (in candidates):

| window N \ sessions out M | M=1 | M=2 | M=3 | M=5 | M=10 |
|---|---|---|---|---|---|
| N=5 | – | – | – | 83 (64) | 43 (31) |
| **N=10** | 159 (128) | 139 (109) | 124 (95) | 110 (83) | **70 (51)** |
| N=15 | – | – | – | – | 101 (77) |
| N=20 | – | – | – | – | 113 (86) |

M=1 ("the current unbroken Stage-2 run started within 10 sessions") flags 65% of all Stage-2 names — not "new".

## Cost

- CPU: 4.1–4.4 s per scan for the 243 Stage-2 names (2,925 as-of reads, 2,182 of them needing
  `volume.analyze`); ~4.2–4.7 s if called for all 1,829 rows (non-Stage-2 rows return at once).
- Wall-clock for the walks alone under the scan's 32-thread pool (`scanner._SCAN_WORKERS`): 5.96–6.34 s.
- Against a 72–113 s scan that is +4% to +8%, more on a day with more Stage-2 names (323 on 12-04). The
  run-to-run spread of scan duration (±20 s) is larger than the effect.

## What it is not

- Not a gate: no score, no Enter verdict, no `is_candidate` / `is_buyable` / `qualifier` change (pinned by test).
- Not an alert: no push, nothing rings when a name turns Stage 2.
- Not a measured edge: UNMEASURED — nothing here says a new Stage 2 does better than an old one.

## Fresh scan and deploy

The field exists only in scans written by the new code, and scans are written by the CRON container
(hourly `vcp-watch`, 16:30 `fast-scan`) — so the deploy recreates cron too:

```bash
./deploy-cheetah-main.sh api cron frontend
```

Recreating cron kills a job in flight: not at minute :00–:03 of hours 9–16 ET Mon–Fri (the hourly scan,
72–113 s) and not 16:30–16:50 ET; right before it, `docker top cheetah-market-app-cron-1` must show no
`python` child. The field fills on the next scan (or a Fast Scan tap on the page). Past scan dates do not
carry it (`history.write_scan` is unchanged).

## Re-running the numbers

Read-only, in a THROWAWAY container — never inside the live api container, never during 09:30–16:00 ET.
From the worktree root:

```bash
docker run --rm -i --name verify-stage-turn --cpus 2 --network cheetah-market-app_default -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York -v cheetah-market-app_cheetah-scans:/root/.cheetah:ro -w /app cheetah-api:latest python - < backend/scripts/stage_turn_probe.py
```

The probe carries its own copy of the walk and of the two numbers (the image runs `origin/main`);
`backend/tests/test_stage_turn_2026_12_18.py` pins that copy equal to `sepa/stage_turn.py`. It reads cached
frames (`prices.bulk_cached_frames`) while the scan reads `prices.load_prices`, so a count can differ from the
live payload by a name.

## HIS CALL

1. **The window** — `NEW_STAGE2_WINDOW_SESSIONS = 10`. On 12-18: 5 → 43 names, 10 → 70, 15 → 101, 20 → 113;
   turned on the last bar only → 18 (2–25 by session).
2. **What counts as "new".**
   a. `NEW_STAGE2_MIN_SESSIONS_OUT = 10`. With 1, 159 of 243 qualify; 3 → 124; 5 → 110; 10 → 70.
   b. Names that turned, slipped out and came back — 18 of the 70; 8 came back on the last bar. Built: they
      stay, dated at the first turn, tagged ` · back in <date>`. Drop them (→ 52) or only the 8 (→ 62)?
3. **Stage 4 as a source** — included, same tag colour; adjacent S4→S2 did not occur (0 of 70).
4. **Volume-only turns** — 5 of 70; included, the tap detail says so. Exclude?
5. **Where the tag shows** — `/sepa` cards and the `/sepa-v2` Stage cell; not Kell / Top Confluence /
   Cross Junctions.
6. **`show N more`** clears Enter-only, Base-only and ≥1.5× volume; keeps ER ≤7d, RS ≥ 70 and the rest.
7. **Past dates** — not stored; one line in `history.write_scan` would add it for future dates. Not built.
8. **Stale "all analyzed" list after an in-session scan** — pre-existing; not built.
9. **Sort "newest turn first"** — not built.
10. **"Net social sentiment"** — which site or screen? The app has no such field.
11. **`docs/SEPA_CONTRACTS.md` version bump** for two additive display fields — needs his sign-off.
12. **Scan cost** — about +4 s CPU / +6 s wall-clock per scan. Accept?
13. **Past sessions re-read from today's bars** — 7 of 243 verdicts differ from stored history; cause not
    established. Accept as documented, or find the cause first?
