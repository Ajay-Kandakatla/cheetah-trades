# A+ / 🧠 minimum-volume floor + 3-base caution — PRE-REGISTRATION (phase 1)

**PRE-REGISTERED, no outcome read.** Written 2026-12-09 before the freeze. Research only: nothing ships, no gate, rule,
push, card or crontab changes. Paper only. Not advice.

- Study `aplus_volume_floor_3bases_2026_12_08`; branch `study/aplus-volume-floor-3bases-2026-12-08`.
- Scripts: `backend/scripts/aplus_volume_floor_3bases_study.py` (runner), `volbase_features.py`, `volbase_stats.py`.
- Design (rev 2, frozen beside this file as `frozen/design.md`): every rule below is the design's; this page states it
  and records what the full outcome-blind count found.
- Run directory: **`volbase/full/`** in the session scratchpad (NOT `volbase/out/`, which holds the strided smoke).

## The ask, verbatim (Ajay 2026-12-08 ~17:30 ET)

> I wanna create a new rule for A+ unless there is a minimum volume with in an hour so I do not want to treat it as a an
> A+ or potential. Also if a stock had already formed 3 bases warn me.. That is a Gajjalas caution too. Can you please
> check on the 3 base rule please and also derive a rate of volume from past winners to apply to potential and A+

GG tags: 🟢 3-base caution = inside GG (S8 40:54, 1:00:37; rule E6). 🟡 volume-in-an-hour floor = GG-adjacent (his own
floor is K11, 1M on the session, "it must SUSTAIN"; he wants volume to DRY in the base, K3). 🔴 "orders in 1000's" =
outside GG and outside this study (the parallel book study).

## The two declared answers (fixed before any outcome)

- **A+ volume floor: TOO_SMALL, declared.** A+ in regular hours: 102 rings on 34 days. The H1 bottom-fifth `v60` cut (227,484.64 shares) removes 16 of them on 12 days (H1 7, H2 9) — under `EX.MIN_BUCKET_N` before any fill is counted. Tables only, no word.
- **3-base caution: TOO_SMALL, declared.** Under the 11-15 definition a 3rd base broke 0 times in 15 sessions (1,763 name-days); 0 of the 90 stamped A+ rang on one. The warning he asks for cannot fire as shipped (HIS CALL: the definition).
- **Armed 🧠 floor: the one computed verdict** (`5m|potential|rth|armed`), word by the rule below.

## The units, from the full outcome-blind count (`full/precount.md`)

| cell | units | dates | symbols | H1 units / dates | H2 units / dates | first hour | 15:00 hour | rest |
|---|---|---|---|---|---|---|---|---|
| 5m|aplus|rth | 102 | 34 | 83 | 33 / 16 | 69 / 18 | 4 | 9 | 89 |
| 5m|potential|rth|armed | 301 | 38 | 196 | 98 / 19 | 203 / 19 | 75 | 23 | 203 |
| 5m|potential|rth|building | 346 | 20 | 201 | 329 / 19 | 17 / 1 | 114 | 44 | 188 |

**This table replaces design §1.3's 102 / 316 / 366.** §1.3 was counted BEFORE the split and duplicate exclusions
(its own header says so). The gap is exactly those exclusions: armed 316 = 301 + 9 duplicate + 6 split; building 366 = 346 + 15 duplicate + 5 split; A+ 102 = 102 + 0 duplicate + 0 split. The armed halves are therefore 98 / 203, not 108 / 208.

Rows 2,118 · units 1,693 · excluded by reason: duplicate 92 · no_risk 183 · not_due 5 · shadow 26 · split 31 · thin 88.

1-min page (descriptive only, TOO_SMALL by rule): 63 A+ and 523 🧠 rows against §1.3's 62 / 522 (57 / 387 units). Units with no stored ledger grade: `1m:2026-11-13|PLCE|reversal_squeeze|aplus` (17:21 ET), `1m:2026-11-13|PLCE|reversal_squeeze|potential` (17:21 ET) — no ledger doc, so no regrade check; they stay units and sit in the 1-min after-hours cells, which carry no word.

## The primary floor (outcome-blind)

- Measure `v60` = shares printed in the 60 minutes before the ring's last closed 5-min bar (A+: before the entry bar). Cut `h1_q20` = the bottom-fifth edge of the cell's units before 11-11, frozen.
- Armed 🧠: cut **170,672.83 shares**; it removes **71 alerts on 27 dates** (H1 20, H2 51) and keeps 230. The design's "about 63" was a fifth of 316; the real cut removes more in H2 because the armed selection changed on 11-11.
- Secondary floors (tables, no word): `h1_q40`, `h1_q20_all` (cut from every H1 RTH 🧠, armed + building),
  `strat_q20` (one cut per clock stratum, descriptive), `k11_hour` (`GC.K11_MIN_SESSION_VOLUME` inside the hour),
  `win_min` / `win_q20` (cut from the H1 +15% winners, read on H2 only — the "rate from past winners", descriptive).
- Every other measure (v30, $-volume, × float, rvol, acceleration, pre-market, session, peak / dry) is secondary.

## Outcomes, the split, the word

- Outcome per trade taken: the Track record's own exit (target / stop / last close), R on the fill, after the house
  cost line (`GC.DIVERGENCE_COST_BPS` + `GC.DIVERGENCE_SLIP_USD` a share each side); the stop-out rate and the +15%
  rate (`WC.RUNNERS_SEAT_APLUS_PCT`) beside it, never ranked on win rate.
- **Regrade parity:** every row is re-graded with `ledger.grade`; a row whose regrade differs from the stored grade
  on entry, outcome, fill price (compared at `VF.FILL_PX_DP` decimals) or exit minute **leaves every rate** (counted
  `regrade_mismatch`, listed by id); its matched bars leave the matched-bar placebo with it. The
  stored-grade twin is printed beside the primary: the same floor read on the STORED entry / outcome (stop-out rate,
  no R — the stored grade has no target price), plus an R twin with those rows back in on their regrade.
- **Every count in the results (alerts, trades, rates, R, removed / kept) is AFTER the regrade exclusion**; the units
  table and the cuts above are from the precount, before it (the regrade is read only in `results`).
- Split: `OOS_FROM = 2026-11-11`. H1 / H2 are **sign checks across the 11-11 rule change** (which names count as armed
  changed that day), not an out-of-sample test: each half holds 19 dates, under `S.MIN_CLUSTERS`.
- Intervals: bootstrap resampling whole DATES (symbol beside); placebos matched on date × clock stratum (random
  removal of the same size, label shuffle); a matched-bar placebo on the same names at the same clock; leave-one-
  symbol-out.
- **The word** (armed 🧠 only, `m = 1`): TOO_SMALL when either side holds fewer than `EX.MIN_BUCKET_N` trades on
  `S.MIN_CLUSTERS` dates; EDGE only when the after-cost gap's date and symbol intervals are above 0, random removal
  passed, shuffle p ≤ 0.05, both half-signs and the no-pre-market sign are positive, no symbol flips it and the
  winner line is below 0; INVERTED is the mirror; BEFORE_COSTS_ONLY = the EDGE line on gross only; else NULL.
  `pays` (do the kept alerts make money after costs) sits beside the word; the trigger ≥ $1 line sits under it.
- The defer block (a held 🧠 rings later once the hour's volume arrives): when and where — **NOT graded**.

## What the record can and cannot say

- Not unseen data: earlier studies read these outcomes; every word is provisional.
- 71 removed armed alerts on 27 dates before any fill is counted — the word may itself be TOO_SMALL.
- Everything loses after costs on this record; only the gap against random removal of the same size counts.
- `rvol*` (the hour vs the same clock over the prior `VF.RVOL_SESSIONS` sessions) is None when the symbol has fewer
  than that many sessions on file since its first print (repaired 2026-12-09); coverage on armed 🧠 rvol60 296 / 301, rvol_day 296 / 301; on A+ rvol60 101 / 102.
- × float measures use the card's frozen float (coverage rot60 300 / 301 armed).
- The optional structure block (K3 dry ratio at the ring) is NOT built.

## Parity at the precount (no outcome)

- Entry-bar clock vs the A+ claim's stamp: 157 / 157 (5-min).
- Base-count engine vs the 101 stamped A+: 101 equal.
- Adjusted = as-printed day volume on names with no split: 1284 / 1284.

## Analyst choices (declared before any outcome)

Design §8 A1–A22, unchanged: windows end at the ring's last closed bar (A+: the start of the entry bar); primary `v60`
× `h1_q20`; one computed cell; fill-based R; the house cost line; zero-print sessions count 0 inside the baseline
(sessions before the first print are dropped); the card's frozen float; fifths; `m = 1`; the shipped base switches only;
the Track record's own exclusions with twins; a loss exits at the stop with the gap twin beside.

## HIS CALL (nothing decided here)

Build a floor at all, on which measure and cut · A+, 🧠 or both · hold or drop a 🧠 under the floor · one minimum or
one per clock · the 3-base definition and the warning's form · 🚫 Fidelity names in or out · a sealed forward read
(the only route to an EDGE word, and to any word on A+). Design §7 lists all 21.

## Re-run recipe

```bash
until [ -z "$(docker ps -q --filter label=cheetah-study)" ]; do sleep 60; done
docker run -d --rm --name volbase-results --label cheetah-study=volbase --cpus 4 --memory 3g --network cheetah-market-app_default --env-file <(docker exec cheetah-market-app-api-1 sh -c 'env | grep -E "^(MONGO_URL|MONGO_DB|MASSIVE_API_KEY_STOCKS)="') -e TZ=America/New_York -e PYTHONPATH=/app:/work -e PYTHONDONTWRITEBYTECODE=1 -e VOLBASE_IMAGE_ID="$(docker inspect -f '{{.Image}}' cheetah-market-app-api-1)" -v /Users/ajay/clinet-test/.wt-volbase/backend:/work:ro -v /private/tmp/claude-501/-Users-ajay-clinet-test/2ced0bf8-920d-4009-be24-082dc21c5651/scratchpad/volbase/full:/out -w /out cheetah-api:latest sh -c 'python -u -m scripts.aplus_volume_floor_3bases_study results --out /out > /out/results.log 2>&1'
```

Stages: `data` → `features` → `freeze` (host, once) → `results`, all with `--out` = `volbase/full`. Outside 09:00–16:30 ET.
