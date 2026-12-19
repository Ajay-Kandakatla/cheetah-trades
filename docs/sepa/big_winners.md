# 🏆 Big winners — Stage 2 & Dual Momentum (track-record page)

**2026-12-18.** A hindsight record, not a signal. For every session of the year it lists which names were on the
Stage 2 list and on the Dual Momentum top 80, and for each name the multiple from the close of the first session of the
year it was listed to its peak close since. Display only: nothing here gates an alert, a score, a sort key or a lane.

Page: `/big-winners` (feature `sepa`), linked from the SEPA page head, the 🏎️ Dual Momentum tab note, the
`/dual-momentum` page head and the search index. Served by `GET /sepa/big-winners` (`?year=`, `?all=0|1`). Charts are
the app's `TvcChart` through `TvcHost` with a locked daily preset, on the existing owner-only bars route.

Code: `backend/sepa/big_winners.py` (pure core), `backend/sepa/big_winners_store.py` (store + page read),
`backend/sepa/big_winners_job.py` (offline job), `backend/sepa/big_winners_api.py` (route). Spec:
`.../scratchpad/winners/spec.md` (revision 1).

## The replay rule

Nothing stored could answer "from the beginning of this year": `candidate_snapshots` keeps 45 days,
`chart_maps_membership` keeps the latest only, and the shared price cache holds one-year / six-month frames for about
500 names (MRNA's cached doc has 253 bars). So every session is **re-read** from fresh daily bars:

1. Fetch `prices.closed_daily_frame(sym, now=<as-of + 1 day>, period="3y", use_cache=False)` for today's broad universe +
   the recorded delisted names (`symbols.DELISTED`) + `SPY` / `QQQ` / `IWM`. Nothing is written to any price cache.
2. Cut each frame at its last dark hole (below).
3. For each session: cut every frame at that session's close (nothing later is visible to any engine), then run the
   scan's own engines by import — the stale gate (`prices.is_stale`), RS (`rs_rank.rs_ranks`), the row gates
   (220 bars, `adr.liquidity_check`), the Trend Template with RS ≥ 70 re-applied, `volume.analyze` → `stage.classify`,
   and `dual_momentum.compute(top_n=board.LIMIT_MAX)`.
   - **Stage 2 list** = Stage 2 AND a SEPA candidate (Trend Template with RS ≥ 70, liquid).
   - **Dual Momentum list** = the top 80 by the Dual Momentum score among names with a positive 12-month return.
4. Store one doc per session (dates and symbols only, no prices). Every night, re-measure every member from fresh
   adjusted frames: multiple = peak close ÷ listed close, plus 2× / 3× / 5× dates, sessions on the list, months on.

The one substitution: liquidity is read from the bars at each session (what the full scan path does), not from the
weekly research refresh the fast scan reads.

### What is point-in-time and what is not

- Point-in-time: the bars. Each session sees only bars dated on or before it.
- Not point-in-time: the universe and the rules. Every session before the first nightly run was re-read under today's
  broad universe and today's engines. Before 2026-06-01 / 09-07 the cron scan ran on a narrower universe. It is not a
  copy of what the SEPA page showed him that day (that is not recoverable: 45-day retention).
- From the first nightly run on, each session is read on its own night and stamped `nightly`; the page's note 3 names
  the date the unbroken nightly tail starts (`recorded_from`).
- Survivorship: the 56 recorded delisted names and every rename are in. A name dropped from the universe this year
  with no recorded fate is not.

### The dark-hole cut (another company's bars under a reused ticker)

A 3-year frame can carry a previous holder's bars in front: `prices._cut_foreign_head` cuts only curated tickers
(`symbols.FIRST_SESSION`, `symbols.rename_effective`). The job cuts every frame at its **last** boundary with BOTH a
calendar gap over `prices.SPLICE_MAX_GAP_DAYS` (10) AND a boundary jump past `prices.SPLICE_MAX_JUMP_RATIO` (1.35×) —
the same two tests `splice_history` applies. Only the bars after the hole are read, so every rule counts the name's own
bars. A wrong cut costs a missing member (no row until 220 own bars), never a fake multiple. The run log names every
cut.

Probe 4 (2026-12-19 00:05 ET, 3,880 frames) cut **25**: FIVG, AIB, JAN, VIA, ENVXW, CASK, AKTS, QTI, RPT, SPWR, PTN,
CAMP, FNGU, MNTN, VRM, VIDA, FIG, NINE, SHAZ, WW, GOAI, REED, SNWV, STRR, UAVS. JAN: 140 old bars to 2024-07-12 at
$2.23, a 616-day hole, then 190 bars from 2026-03-20 at $23.50 — uncut it was rank 1 of the DM top 80 on a fake
+958%. 20 more frames hold a hole > 10 days with the boundary inside 1.35× (BMNR, BH-A, …): same company, kept whole.
None of the 25 is in `FIRST_SESSION`; adding them is his call (FIG first: the one live scan row whose cached frame still
carries the previous holder's bars).

### The carry session

The last session of the prior year (2025-12-31) is replayed too. A name on the list then AND on the first session of
the year reads "On the list at the start of 2026", not "first listed 01-02". A name on 12-31, off on 01-02 and back later
is a real first listing.

### The split guard

A reverse split left unadjusted jumps a frame up (a fake 3×). Every member whose bars move ≥ 1.35× (or ≤ 1 / 1.35)
between two bars, from 252 sessions (`dual_momentum.LOOKBACKS["return_12m"]`) before its first listing through the
as-of, is looked up: `drop10_tab.fetch_splits_strict`, then `tvc_bars.adjusted_check` for each listed split. A listed
split the bars are not adjusted for withholds the multiple (`split_unadjusted`); a failed lookup shows the numbers
flagged `unchecked`. Tonight: 267 names screened, 11 listed splits, all adjusted, 17.2 s.

### A stale row

When a member's frame does not load tonight, its last good numbers from the previous build are kept and marked
"Bars did not load at the rebuild — numbers as of {date}". A withheld number never comes back that way.

## Measured (probe 4, 2026-12-19 00:05 ET, market closed)

One year, one tape, hindsight; **a count with its comparison, not an edge.** Peak close is not a holdable exit.

| List | Measured | ≥ 2× | ≥ 3× | ≥ 5× | Same dates, any scanned name: ≥ 2× / 3× / 5× |
|---|---|---|---|---|---|
| Either | 1,575 | 134 (8.5%) | 35 (2.2%) | 8 (0.5%) | 5.9% / 1.2% / 0.3% |
| Stage 2 | 1,544 | 130 (8.4%) | 30 (1.9%) | 7 (0.5%) | 5.8% / 1.2% / 0.3% |
| Dual Momentum | 402 | 58 (14.4%) | 18 (4.5%) | 3 (0.7%) | 4.6% / 1.0% / 0.2% |

"Same dates, any scanned name" = every name the replay scanned (liquid, 220+ bars, a bar that day) on each member's
listed date, measured the same way and weighted by how many members were listed that day. It is not split-checked.

| First listed | Members | ≥ 2× | % | Same dates % |
|---|---|---|---|---|
| Jan | 724 | 108 | 14.9 | 8.8 |
| Feb | 132 | 11 | 8.3 | 8.5 |
| Mar | 88 | 7 | 8.0 | 8.6 |
| Apr | 56 | 4 | 7.1 | 6.5 |
| May | 77 | 2 | 2.6 | 3.2 |
| Jun | 82 | 0 | 0 | 2.1 |
| Jul | 107 | 2 | 1.9 | 1.2 |
| Aug | 59 | 0 | 0 | 0.4 |
| Sep / Oct / Nov / Dec | 43 / 79 / 92 / 36 | 0 | 0 | — |

81% of the doublers were first listed in January: the pooled percentage is mostly time left in the year. 2,421 names
were scanned at least once; 1,575 (65.1%) were on a list at some point, and names never listed doubled 0.4% of the
time: a name that runs gets listed, so membership is partly the outcome. Of the 134 doublers, 99 are back under 2× and
29 are below their listed close. No interval is printed: one year cannot carry one.

Left-censoring (carry session 2025-12-31): of the 391 names "first" on 01-02, 324 were already listed on 12-31 on either list
(the payload's `base.any.carried` counts 322: the first-list block, not the union; S2 283 of 350, DM 76 of 80); 49 of the 134 doublers are carried.

Parity with the live scan on 12-18: Stage 2 live 203 / replay 225 / both 202 — every difference is "not a live row",
"live RS None (truncated cache)" or "live not a candidate". DM top 80: 66 shared; the 14 live-only names sit at replay
ranks 81-98 (displaced, not missing).

Cost: first build ≈ 6 min (fetch 114 s + 244 sessions on 2 processes 215 s + metrics, comparison, splits); nightly ≈
2.3 min as a sum of measured parts (fetch 114 s, one session 1.3 s, metrics 0.2 s, comparison 1.3 s, splits 17 s) —
one real nightly run is still owed (spec 5.2b). Peak memory ≈ 0.5 GB in-process, + up to 0.5 GB per forked child.

## MRNA — the real dates

- Stage 2 list: first on **2026-01-15**, close $39.36. 167 sessions listed (Jan 11, Feb 19, Mar 21, Apr 9, May 0,
  Jun 10, Jul 12, Aug 13, Sep 21, Oct 22, Nov 17, Dec 12). Still listed 12-18. Not carried.
- Dual Momentum top 80: first on **2026-08-19**, close $174.38. 86 sessions. Still listed 12-18 (rank 2).
- Peak close $269.00 on 2026-11-09 = ×6.83 (+583%) from the first Stage 2 close, 205 sessions later. Latest $240.76
  (+512%). 2× on 2026-07-02, 3× on 2026-08-19, 5× on 2026-09-25. From the first DM close: ×1.54.
- So it was not first listed in April: on the Stage 2 list from mid-January, still on it in April, off all of May,
  back from June; it entered the DM top 80 only in August, after it had tripled. This is a replay under today's
  universe and rules; what the page showed on a given April day is not recoverable.

## The job

`python -m sepa.big_winners_job [--year N] [--rebuild] [--from YYYY-MM-DD] [--force] [--procs N] [--workers N] [--dry]
[--show SYM ...]`

Order of a run:

1. Refuse 09:30 ≤ ET < 16:05 on a market day (`daytrading.data.ET_RTH_OPEN`, `key_levels.CLOSE_CONFIRM_AT`). No flag
   lifts it. Re-checked during the fetch, during the replay and before the write; a trip writes nothing
   (`refused_rth`, `at` = `start` / `fetch` / `replay` / `write`).
2. As-of = today after 16:05 on a market day, else the market day before.
3. Fetch + cut. Refuse (`fetch_failed`, nothing written) when `SPY` is missing or not on the as-of session, when under
   `FETCH_MIN_OK_FRAC` (0.9) of the names came back, or when under 0.9 of the names that have a bar on the previous
   session carry the as-of bar (names that ended earlier are not counted). Measured 0.9982 / 0.9997.
   2026-12-18: every fetched frame is stored under `symbols.resolve(name)`, the key the rows use, so a renamed
   universe name has its bars on the first run that replays it (before, its row read "no daily bars" until the next
   run). When the old and the new symbol both come back, the new symbol's own frame wins. 0 of 3,887 names are
   renamed today.
4. `--rebuild --procs N>1` only: the one fork (the replay of every session), BEFORE the first store read.
5. Read the store; fetch members stored earlier that have no frame (a name that left the universe keeps its numbers).
6. Replay what is missing (nightly), plus every session from `--from`, or every session (`--rebuild`), in-process.
7. Write the session docs and the built payload; log one line: state, mode, sessions, replayed, skipped_nightly,
   recordings_replaced, timings (fetch / replay / build / splits / total), peak_rss_mb, health, cut, drift (the last
   session's pool / rows beside the previous one's), base. No URL, key or exception text is logged (type names only).

Exit code 0 on every state (`written`, `dry`, `refused_rth`, `fetch_failed`, `bad_from`, `store_down`,
`write_failed`); 1 only on an unexpected exception.

**Stamps.** A session doc is `nightly` only when the run is in nightly mode, the doc is the as-of session, and the run's
own ET date is the as-of session. Everything else is `rebuild` (a caught-up night, a run after midnight, any `--from`,
any `--rebuild`). `--from` and `--rebuild` never replace a `nightly` doc of the current `REPLAY_VERSION`; `--force`
does, and `recordings_replaced` counts them. Bumping `REPLAY_VERSION` makes every stored doc old: the next run replays
the year and every nightly recording becomes a rebuild.

**The job is its own re-runnable script.** `--dry` runs everything and writes nothing; `--show` prints those rows as
JSON. Measure in a throwaway container outside 09:30-16:05 ET, worktree code mounted read-only:

```bash
docker run --rm --name verify-bw-dry --cpus 2 --network cheetah-market-app_default --env-file /Users/ajay/clinet-test/cheetah-market-app/backend/.env -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York -e PYTHONDONTWRITEBYTECODE=1 -v cheetah-market-app_cheetah-scans:/root/.cheetah:ro -v /Users/ajay/clinet-test/.wt-bigwinners/backend:/app:ro -w /app cheetah-api:latest python -m sepa.big_winners_job --rebuild --procs 2 --dry --show MRNA MU JAN VIA SOXL EA CFLT
```

First build (the same, without `--dry`; same window rule):

```bash
docker run --rm --name build-bw --cpus 2 --network cheetah-market-app_default --env-file /Users/ajay/clinet-test/cheetah-market-app/backend/.env -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York -e PYTHONDONTWRITEBYTECODE=1 -v cheetah-market-app_cheetah-scans:/root/.cheetah:ro -v /Users/ajay/clinet-test/.wt-bigwinners/backend:/app:ro -w /app cheetah-api:latest python -m sepa.big_winners_job --rebuild --procs 2
```

Repair one bad night (a rebuild of every session from that date; add `--force` only if it was stamped nightly):

```bash
docker exec -i -w /app cheetah-market-app-api-1 python -m sepa.big_winners_job --from 2026-12-18
```

Cron line — HIS to add, only after one nightly run has been measured as one job and the image carries the module:

```
40     21    *    *    1-5  /usr/local/bin/python -m market_hours.gate sepa.big_winners_job
```

21:40 ET: after the 16:30 scan, the 20:00 end of extended-hours prints and the 20:15 / 20:30 / 21:10 jobs. The cron
run never forks. If it runs before the first build, that run replays the whole year in-process (~5 min) and stamps only
its own night `nightly`.

## The two collections

| Collection | `_id` | Holds |
|---|---|---|
| `sepa_big_winners_sessions` | `"YYYY-MM-DD"` | `year, date, s2, dm, row_syms, pool, rows, ranked, cand, spy_12m, v, built_at, by` — symbols only, no prices; the carry session under its own date and year |
| `sepa_big_winners` | year (int) | `year, built_at, asof, v, winners, payload` — the built page, all rows |

The job writes only these two; it never writes `price_cache`, `candidate_snapshots`, `chart_maps_membership` or the
scans volume (it reads the latest scan file once, for the live row count beside the replay's). No TTL index: it is the
record.

## The page read

`GET /sepa/big-winners`: one projection read per request (`_id, winners, built_at` of the built docs); the full doc is
read and scrubbed (NaN / inf → null) only when its `built_at` moved. No `year` → the newest year with at least one
doubler, else the newest built year (so on 2027-01-04 the page still lands on 2026 until 2027 has a doubler). Adds
`years` and `chart_live_from` (= `tvc_bars.live_from("1D", today)`, the bars route's live window; a calendar fault →
null). Always HTTP 200 with a `state` (`ok` / `none`); 422 only on the query bounds. No provider call, no compute.

## 2026-12-19 — the price axis never labels a price below 0

On the live page every tile's price axis ran into negative prices (AXTI 20 / -20 / -60, BATL -5 / -10, MRNA 0 / -40 /
-80). Cause: the price scale keeps the volume band as a `scaleMargins.bottom` (0.22 of the pane) and the engine labels
that band by extending the price line below the lowest low — on a 2 → 60 run that extension passes 0. Fix, the Big
winners preset only (`lib/tvcPreset.ts` `tvcPresetPriceFormat`, the precision effect in `components/TvcChart.tsx`): the
candles' priceFormat is a custom one with the house precision (`ggrcPrecision`) that leaves any price below 0 blank, so
the axis reads blank / 0.00 / 25 … 150. Margins, autoscale and marks are today's.

Refix the same day: the first attempt (price scale bottom margin 0, the autoscale low lowered and floored at 0, a
level's `below` margin dropped) put the first-listing mark (`S2 from 2025 · DM from 2025`) inside and behind the volume
bars on the biggest winners (AXTI desktop tile: mark centre y 218.7 → 294.4 with the band top at 235.6; phone tile: cut
by the pane edge) and drew the candles and SMAs through the band — 11 of 135 rows, AXTI / MRNA / BATL the top three.
Blanking the labels keeps the mark at y 218.7 and the layout unchanged. Charts without a preset (👀 Watch, Past A+,
Replays, cards) are unchanged: `{type: 'price'}` with the same precision. Display only — no rule, gate or level moved.
Tests: `lib/tvcPreset.axis_2026_12_19.test.ts`, `components/TvcChart.preset_axis_2026_12_19.test.tsx`.

## Open calls (his)

1. Who sees it — default: the page for everyone with SEPA, charts owner-only.
2. How long on a list counts — default: one session (58 S2 / 27 DM names were listed once).
3. "Stage 2 list" — default: Stage 2 AND SEPA candidate (225 on 12-18); or every candidate (288), or Stage 2 alone.
4. ETFs — default: shown with an ETF chip (SOXL ×6.37 is 5th).
5. The anchor — default: the listed session's close; the first price he could act on is the next open.
6. Replay semantics — re-read under today's universe and rules until the nightly takes over; said on the page.
7. Nightly cost + the cron line — ~3,900 daily-bar calls + ~290 split reads, ~2.3 min (sum of parts); one real run
   owed. Alternative: weekly.
8. After Dec 31 — default: 2026 freezes at its last build, 2027 starts its own record, the page lands on the newest
   year with a doubler (an interim, not a pick). Alternatives: keep tracking the 2026 class into 2027; a rolling 12
   months.
9. Two keyword-only seams in `rs_rank.rs_ranks` and `dual_momentum.compute` (default path unchanged). Alternative:
   swap the loaders inside the job's own process.
10. Route and label — `/big-winners`, "🏆 Big winners", no top-navigation item.
11. The truncated shared price cache (103 scan rows with RS None tonight) — a live defect outside this build.
12. `FETCH_MIN_OK_FRAC = 0.9` — a typed refusal floor, not a trading rule. Say a number, or keep 0.9.
13. Reused tickers — the 25 cut names above; the curated `FIRST_SESSION` list is his (FIG first).
14. The count line — default: the count beside the same-dates rate; alternative: counts only.
15. Names already listed on 2025-12-31 — default: kept, labelled, measured from the 01-02 close; or hidden; or
    measured from their 2025 first listing (needs 2025 replayed).
16. "Winner" is a peak — 99 of 134 are back under 2×; `now` sits beside the multiple. Not built: a "still ≥ 2×" chip.
17. Provenance of the quoted ask — confirmed by the main session before the build.
18. The New Stage 2 filter's four calls — untouched here.
