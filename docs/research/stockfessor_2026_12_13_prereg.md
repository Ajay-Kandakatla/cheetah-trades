# 🎓 Stock Fessor day-2 reclaim — PRE-REGISTRATION (2026-12-13)

**Status: PRE-REGISTERED, NOT RUN. Precount first (HIS 2026-12-13 default: "build + precount").** No outcome has been
read. Any rule change below after the `freeze` stage voids the run (the outcomes stage refuses on a sha mismatch).
Spec: stockfessor rev 5 §3.10 + §1.5 (WP-8 `sf-study`). Script: `backend/scripts/stockfessor_study.py`. Tests:
`backend/tests/test_stockfessor_study.py` (synthetic, outcome-blind). Paper only — the tab stays **UNMEASURED** and
shadow; nothing here pushes, trades, seats or writes Mongo.

**2026-12-14 — `rules.py` / `setup.py` changed after the render (float filter, his word:
"Yes make it hard filter please").** The frozen run (freeze 12-14 02:31 CST, outcomes + render 02:48 CST = 03:48 ET) is reproducible from commit
`8d051283` — its `rules.py` / `setup.py` / `ledger.py` / `nightly.py` hash to the four sha256 in `freeze.json` — and its
artefacts are filed in `eod-audits/research/2026-12-14_stockfessor/` (`study_out/`: `freeze.json`, `outcomes.json`,
`results.md`, …; `critic/`: the float split's inputs). From this tree `outcomes` / `render` refuse (sha mismatch) — by
design; a re-render runs from a worktree at `8d051283`. What moved: `SF_FLOAT_MAX` re-tagged as a hard filter (same value,
his S3 lead first) and `setup.float_ok` (the screen + the one comparison, called by `checks`). The study never applied the
float (see "Not computed" below), so no unit, arm or outcome of the frozen run depends on the change.

## The ask (Ajay 2026-12-13, verbatim)

> "Can you build this guys setup please.. call it stock fessor" · "Ok for stock fessor do not go by Gajjala just list
> list any runners based on his starategy that kept 50% of the highs or something.."

**The prior is null / negative** (spec §1.5): day 2 of scanner names we never rang — day-2 close vs day-1 close 0.0%
(n=197); every GG-entry set and every chasing alternative lost after costs; holding A+ names multi-day lost at every
horizon; his own S5 [7:11] "median day-2 close −79%". This setup sits in the one untested gap ("entering a non-A+ runner
already +50/+100% on the day").

## Questions (frozen; co-primary, Holm across the two)

On day-1 runners by `nightly.runners_of` (THE live rule), his day-2 entry (`setup.read`: a first push over yesterday's
high fails red back at/under it → a 5-min body close back over → in at the next minute's open, before
`SF_WINDOW_TO_ET`, at most `SF_MAX_DAY_GAIN_PCT` on the day) and his exit (`ledger.walk`, `s3_partials`):

- **H1 — does "held half" pick better day 2s?** A (held open→high, HIS Q2) − N (the SAME entry and exit on runners that
  did NOT hold), N matched on cells and reweighted to A's mix, after costs.
- **H2 — does his timing beat a random over-the-level entry on the same name-days?** A − P1, after costs.

`PRIMARY = ("nightly_runners", "open_high", "s3_partials")` — a module constant, pinned equal to the live rules.

## Units

(SYM, day 2). SYM a day-1 runner by `runners_of(adjusted day 1, adjusted prior day, types, floor_rows=<as-traded day 1>,
resolve=<dated type lookup>)` — the volume and price floors read the as-traded bar, the run ratio the adjusted pair [D4].
Day 1 ∈ [2026-01-02, `--to`] (its day 2 a closed session). Excluded and counted: a split executed in (prior day, day 2]
(`fetch_splits_strict`, execution dates only — no ratio is read); a split list that cannot be read; `SF_EXCLUDE`
(YSXT 12-11 — the trade that motivated the idea; out of every unit list, one line printed with it in). Types: today's
map + a dated reference lookup for unknowns (the gajjala_study pattern); names still unknown are kept (the "list" policy),
a secondary drops them.

## Data — nothing re-scaled

Grouped days, split lists, daily frames and day-2 minutes go into the study's OWN file cache (`<out>/cache`). Daily
frame = `closed_daily_frame(…, period="2y", use_cache=False)` → `setup.day1_from` (rows before day 2 only). Day-2
minutes = a fresh `_fetch_massive_minute` (adjusted). The Mongo 1-minute cache is never read and `_mongo_put_day` never
called. A cached bar file older than a later split (executed after the bar's day, on/after the fetch) is fetched again.
Throwaway container only, never 09:30–16:00 ET (refused), never the live api.

## Arms (same exit = `ledger.walk`; same costs `SF_COST_BPS` per side + `SF_SLIP_USD` per share per side = `ledger.net_pct`)

| arm | what | on |
|---|---|---|
| E | every held runner name-day, no split, not `SF_EXCLUDE` — fixed at the day-2 open | — |
| A | `setup.read` triggered with an entry | E |
| N | `setup.read` with ONLY the hold step skipped (`setup.holds` answers True for the call — no second detector) | not-held runners |
| P1 | 200 seeded draws per E name-day of a clock minute uniform over [09:31, `SF_WINDOW_TO_ET`); in at that minute's open only when the open > L AND the latest closed 5-min bucket closed > L. Signature `(bars1, frames, L, session, seed)` — no A output. Draws on EVERY E name-day, A triggered or not | E |
| P1r | as P1, never before A's entry | A's days |
| P2 | the first regular-hours 5-min body close over L, in after the settle, before `SF_WINDOW_TO_ET` | E |
| P3 | the first regular-hours minute's open | E |

P1 / P1r / P2 / P3 carry no `SF_MAX_DAY_GAIN_PCT` cap (spec §3.10 as written); the gain at entry is stored on every row.
A placebo name-day's value = the mean net over its draws that traded.

**Matching (H1).** Cells = day-1 month × price band (day-1 close ≥ `SF_PRICE_BAND[0]` = $1 / under) × run tercile; the
tercile cut points are FROZEN by the precount (outcome-blind; a unit carrying an outcome column at matching time
raises). N rows weigh (#A in the cell / #N in the cell); an A row in a cell with no N is unmatched and counted.

## Outcomes

Net % after costs; R = net / `SF_STOP_PCT`; the +20-before-−8 race (`metric`). Mean AND median, expectancy, stop-out
rate, win rate beside (never ranked on it). 95% CI = symbol-cluster bootstrap, 10,000 draws, seed 20261213 (MINE);
date-cluster CI beside. p = the two-sided bootstrap p; Holm (scripts.doji_sweep_study's) across H1/H2, and separately
across the secondaries.

## Words

| word | when |
|---|---|
| TOO SMALL | either arm under 30 events (MINE, 7B) → **STOP**: no secondary is read or printed |
| EDGE | symbol-CI lower bound > 0 after costs, Holm p ≤ 0.05, AND the out-of-sample point estimate > 0 |
| NOT SHOWN | CI lower bound > 0 but the Holm p or the OOS sign disagrees |
| NULL | the CI holds 0 (or no CI) |
| INVERTED | CI upper bound < 0 |

**OOS** = the last 25% of day-2 dates (MINE, 7B); the forward 🏁 from `SF_RECORD_FROM` at the same floor.

## Secondaries (Holm within, own floor 30 — never a headline)

A − P1r · A − P2 · A − P3 · H1 and H2 under the other exit rule (`video_out_by`) · H1 under each other hold reading
(`mid_range`, `half_high`) · H1 on day-1 close ≥ $1 · H1 with type-unknown names dropped.

## Sensitivity (no verdict words; rules constants overridden BY NAME on the same engine)

stop 5 / 12 · rest to the close · round lift · caps 20 / 50 (`SF_UP_AT_ENTRY_S3_PCT` / `SF_UP_AT_ENTRY_S8_PCT`) · fail
rules `red_close_at_or_under` / `close_at_or_under` · `SF_PUSH_WICK_IN_FAIL_BAR` False.

**Not computed in this build — said in the render, never dropped:** 2 tries (`setup.read` reads one try a name-day); float
≤ `SF_FLOAT_MAX` (no point-in-time float history); gap-and-fade only / excluded (needs day-1 premarket minutes, never
loaded).

## Freeze

sha256 of `rules.py`, `setup.py`, `ledger.py`, `nightly.py`, `manifest.json`, `precount.json` → `freeze.json`. The
outcomes and render stages refuse on any mismatch or a changed `PRIMARY`.

## Size (outcome-blind, spec §1.5)

≈ 17.5 runners a session × ~235 sessions of 2026 ≈ 4,100 runner name-days — an extrapolation; the precount prints the
real number. ≈ 3 grouped calls a date + one split list a symbol + one daily frame a symbol + one day-2 minute fetch a
runner (held AND not held).

## Run (throwaway container, outside 09:30–16:00 ET; each stage refuses out of order)

```bash
docker run --rm --cpus 2 --memory 3g --network cheetah-market-app_default --env-file <600-mode key file> -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York -e PYTHONPATH=/app -e PYTHONDONTWRITEBYTECODE=1 -v /Users/ajay/clinet-test/.wt-sf/backend:/app:ro -v <outdir>:/out -w /app cheetah-api:latest python -m scripts.stockfessor_study nominate --out /out --to YYYY-MM-DD
```

then `precount` (STOP and read it), `freeze`, `outcomes`, `render` — the same command, the stage swapped.
