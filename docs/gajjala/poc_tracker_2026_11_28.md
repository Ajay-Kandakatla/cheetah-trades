# 🎯 POC tracker sub on 🚩 Gajjala's 5-min page (2026-11-28)

Spec: `sipoc` revision 2. Branch `feat/si-poc-tracker-2026-11-28`. Display and record only. **UNMEASURED. Not advice.**

**Scope: 🔴 outside Gajjala's playbook.** Gajjala never uses POC. Ajay asked for this after he was told so.
It adds no push, no alert, no gate, no trade and no lane, and it changes the sort on no other sub.

## His words

Ajay 2026-11-28, message 1, verbatim:

> "I am learning about POC.. Point of control will we be able to predict POC from Volume on our app, from previous day
> trading.? I think this will help with multiday trading holds"

Ajay 2026-11-28, message 2, verbatim. He sent it after he was told three things: POC is already computed, nobody has
measured whether yesterday's POC predicts anything, and POC is outside Gajjala's playbook.

> "Create a new tab for POC and track it please.. Just to check if POC is actually working out... Track them on the SI
> tab stocks only.."

"The SI tab" is the 🩳 High SI sub. "Track" means the 🏁 SI track record's cohort, which already logs every 🩳
name-day.

Ajay 2026-11-28, verbatim, after asking for the tab (two messages):

> "actually run them on todays added stocks and keep them adding to this.."

> "That you dynamically add everyday"

Sat 11-28 was closed, so "today's" means the latest session, Fri 2026-11-27.

## The cohort: from Fri 11-27, growing every night (2026-11-28, [Ajay 11-28 cohort])

- **Start:** `si_poc.COHORT_START = "2026-11-27"`. Its comment quotes his two lines and carries the tag
  `[Ajay 11-28 cohort]`. The first build tracked every 🏁 row from 11-12 (221 name-days); that was wrong for his ask.
- **Growth:** every 🏁 day on or after the start joins on its own night. The 20:15 ET record walks the 🏁 index, and
  si_track adds each session's 🩳 names to that index. Nobody runs anything by hand. A test proves it: a 🏁 day
  dated Tue 12-01, added after a first night, is read and counted by the next `record_night` alone.
- **One filter:** `si_poc.in_cohort` / `cohort_dates` / `cohort_rows`. Every walk of the 🏁 ledger goes through it:
  `tracked` (who the night reads), `fact_days`, `_calendar`, `write_stats` (dates AND rows: a row whose own date is
  before the start is not a unit), `rounding_check`, and through them the script's `--plan`, load run, `--stats-only`
  and `--rounding-check`. The tab also drops a pre-cohort unit from the table and a chart day on or before the start
  from the day picker (a chart day is the session after a listing day).
- **A re-listed name:** a name the 🩳 sub lists again on a later day is a new name-day, as before.
- **What the tab says:** the ⓘ fold (its first line, `looks_text`) says tracking started with Fri 11-27's 🩳 names,
  that each nightly record adds that session's 🩳 names, and that with at least 20 names and 20 days needed on each
  side every read says "too few names or days" for weeks. The date and the minimum are read at call time
  (`COHORT_START`, the stored `min_clusters`). The empty block (before the first stats doc) and `rule_text` are carried
  in the BOARD golden and were left unchanged; `rule_text` still says "every 🏁 row".

## What is tracked, and on whom

- **Who:** every row of the 🏁 🩳 ledger (`si_track|YYYY-MM-DD` in `gajjala_state`) dated `COHORT_START` (Fri
  2026-11-27) or later. One row is one name on one day
  the 🩳 sub listed it. That pair is a **name-day**, the unit counted everywhere on the tab. The ledger is reused and
  never re-derived. `high_si.evaluate` is not called again.
- **What:** each name-day's point of control (POC) and value area, taken from the day it was listed (D). These levels
  are then checked against the next five sessions, D+1 to D+5 (`GC.LEDGER_SPAN_SESSIONS`, used by name).
- **Where it shows:** a new GG5-only sub `("poc", "🎯", "POC")` right after 🩳 (`GC.POC_SUB`, listed in
  `GC.GG5_ONLY_SUBS`). Its route is `/chart-maps?tab=gajjala&sub=poc`. The 1-minute page and the 🧪 Audited page fail
  open to their default sub.

## The engine and the cents feed

- **ONE engine:** `orderflow.tape.volume_profile` is the same function the Tape tab uses. It sorts volume into
  `PROFILE_BUCKETS` price buckets. POC is the bucket that traded the most volume. The value area is the
  `VALUE_AREA_PCT` share of volume around the POC, running from VAL (value area low) to VAH (value area high). Both
  constants belong to the engine and are never retyped. `si_poc._engine` makes the only call to it in the package.
- **Which minutes:** the scoreboard and the chart lines use the **regular-hours** profile, 09:30 to the day's
  regular close. The close comes from the house half-day table. This is `PRIMARY_WINDOW = WINDOWS[0]`, HIS CALL 1.
  The extended 04:00–20:00 profile is computed next to it and printed as text on each card. His Tape tab shows the
  extended one.
- **The cents feed (HIS CALL 2):** the engine rounds every price to 2 decimals. That works at $5. At $0.135 it can
  merge buckets, flatten the value area to one price, or put the POC on the edge of the range. So `si_poc.profile_of`
  multiplies `close` and `vwap_bar` by `PRICE_UNIT` (100) before calling the engine, then divides the answer back. The
  result keeps 4 decimals (`PX_DP`). A $0.25 name can therefore show a POC of 0.2483 where the Tape tab shows 0.25.
  The Tape tab itself is unchanged. `si_poc.raw_profile` (the engine fed as-is) is used by the rounding check only.

## Definitions in plain words

Notation: D is the day the 🩳 sub listed the name. D+1 is the next market session, also called the **chart day**:
it is the day the card's bars come from. "Regular bars" are the 5-minute bars that start at or after 09:30 and
before the day's regular close.

### The three levels

| Level | What it is |
|---|---|
| **POC** | The level being tested: the point of control of D's regular hours. |
| **Middle of the prior range** (placebo a) | (D's regular-hours high + low) ÷ 2. |
| **Another name's POC spot** (placebo b) | Another 🩳 name's POC position that day, moved onto this name. The other name is the "donor", and its POC is expressed as a share of its own close. Example: the donor's POC is 4 % under its close, so the level is 4 % under this name's close. |

**Why placebo (b) works this way.** Any level near the open gets touched, whatever it is. A touch is mostly about
distance. Placebo (b) keeps the cohort's own spread of POC distances and drops the name's own volume, so a POC that
works must beat it. The donor is the next name A–Z on the same day (`SHUFFLE_SHIFT` = 1, HIS CALL 6) and is never the
name itself. On each later day the donor is picked again from that day's names. A day with no other name has no
row (b). One fixed donor plus the `--donor-shift K` flag makes every number re-runnable to the digit. Averaging all
donors would give fractional values and medians of medians.

Two alternatives were rejected:
- **A mirror level** (the same distance on the other side of the open). It flips the side, so the cohort's own drift
  decides the answer: holds from the next open lost money in every earlier study. On exactly the name-days where POC
  is tested as support, a mirror level sits above the open, so it cannot test the hold at all.
- **Averaging over all donors.** Rejected for the reason above.

### What the scoreboard measures

- **Touched in the next session (`touch`):** some regular 5-minute bar on D+1 has `low ≤ level ≤ high`. The first
  such bar sets the touch time. If the price gaps through the level and no bar trades at it, that is not a touch.
- **Closed at or above it after a touch from above (`held`):** D+1 opened above the level, touched it, and closed
  at or above it. A close exactly on the level counts as held (HIS CALL 5). The other results, which are counted
  only: `lost` (touched from above, closed below) · `reclaimed` (touched from below, closed above) · `stayed_under`
  · `untouched_above` · `untouched_below` · `at_open` (opened right on the level).
- **The multi-day hold (`arm`):** "held from the next open while closes stayed above it, after costs." Entry is
  D+1's first regular bar open, and only when that open is above the level. Exit is the first regular close under
  the latest prior-day level, or else the close of day D+5. A day the name did not trade is held through. If day D+5
  is such a day, the exit is the last close on file. The level in force on day k is that level computed from day
  k−1. If day k−1 has none, the latest earlier one carries over.

### Why a word is printed only on the same name-days

A **word** is the read in the scoreboard's Read column: separates / inverted / null / too few names or days. It is
printed only where POC and a comparison level are measured on **the same name-days**:

- **The touch:** every name-day that has both levels. A name-day with no donor has no row (b), so it is left out of
  the (b) read but still counts in POC's own touch count.
- **The hold:** only the name-days where **both** levels took the hold. Both sides then have the same entry price
  and the same cost.

The reason is the cost. The house cost per side is `DIVERGENCE_COST_BPS + DIVERGENCE_SLIP_USD / price`. A zero move
therefore costs a lot at $0.135 and little at $5. Each level enters a different set of names, and about half the
cohort trades under $1. A level that happens to enter more cheap names would look worse just because of that mix,
even if it means nothing. Comparing the two levels on the same name-days takes that mix out.

Each level's **own** numbers (all name-days it applies to) print in its own column as **counts only**: no interval
and no word, ever.

### Why the touch-and-close row is counted, not compared

The `held` row never gets a word on any set of name-days, by construction:

- **On the same name-days:** suppose both levels are touched from above. If the close is at or above the higher
  level, it is also at or above the lower one. So the lower level always "holds" at least as often, and comparing
  them only tells you which level sits lower.
- **On each level's own name-days:** the names differ, which is the same mix problem as the hold.

Neither comparison says anything about the POC, so the row prints counts and rates only. Its diff cells show the
dash and its word cells show "not compared". HIS CALL 7a lists the alternatives.

### What is known at the open (the state table)

The `va` rows (D+1 opened above, inside or below D's value area) and the `side` rows (opened above, below or on the
POC) show a count and the median D+1 open-to-close, before costs. That is "not a trade". These rows are split only by
what is known at the open. The `result` rows (held, lost, …) show **a count only**. A return there would be decided
by the definition itself: `lost` means open > level > close, so its return is negative every time. Nowhere is there a
close-to-close return, because the overnight gap is known at the open.

### The $1 line

`si_poc.PRICE_SPLIT` (1.0) is a typed copy of the house `trading.broker_alpaca.SUB_DOLLAR_LINE`. A test pins the two
equal, and the tracker never imports `trading`. Each side of the line gets point values only: the own touch and held
counts and rates, and the own hold median. These carry no interval and no word, and they are not an extra look.

## The read rule and its floor

- **Four looks:** 2 measures that may carry a word (`READ_METRICS = ("touch", "arm")`) × 2 comparison levels.
  `LOOKS` = 4 is computed from those two lists, never typed. No look is corrected for the others. Each word says
  "1 of 4 looks, not corrected", the form the 🏁 SI record uses (HIS CALL 7b). With four looks, a word can appear by
  chance.
- **Interval:** clustered on names and on days, drawn from `scripts.gajjala_study`. The touch uses
  `cluster_delta_ci` on the two rates, in points. The hold uses `cluster_delta_ci_stat(…, stat="median")` on the two
  medians of the after-cost return. The mean difference (`cluster_delta_ci`) is printed next to it but never decides.
  `BOOT_DRAWS` and `BOOT_SEED` are the study's own.
- **The verdict:** `GS.verdict(ci_days, ci_names)`. The interval must clear 0 on names **and** on days. Words:
  `measured_edge` → "separates", `inverted` → "inverted", `no_signal` → "null", `no_interval` → "too few names or
  days" (`SIT.WORDS["too_few"]`).
- **The floor:** `GS.MIN_CLUSTERS` (20 names and 20 days on each side). The interval functions enforce it themselves,
  so `scoreboard` takes no floor of its own. The floor printed in the fold is the `min_clusters` stored next to the
  numbers. Until both counts pass 20, every read says "too few names or days". That is expected and does not mean
  the tab is broken. The hold's first read comes later than the touch's: it uses only holds both levels took, and
  each hold needs up to five more sessions to finish.
- **Complete days only:** a listing day counts once its D+1 has ended and none of its name-days is still waiting
  (`pending` or `not read yet`). A day where only the first few names have been read is never counted, because that
  partial sample would be biased. The difference between days due and days complete prints as "· N days waiting".

## The cost

`chart_maps.gajjala.divergence.net_pct(exit, entry)` is the ONE in-app cost function, handed in as a function object
and never retyped. The cost per side is `GC.DIVERGENCE_COST_BPS` (0.001 = 10 bps) + `GC.DIVERGENCE_SLIP_USD` ($0.01
per share) ÷ price. Under $1 this is several percent of the price, so the hold will read very negative there, and
the $1 split prints next to it. The hold is a measurement, not a trade anyone could fill: the entry is the first
5-minute bar's open print, the exit a 5-minute close, and thin names would fill worse.

## The states a name-day can end in

| State (served words) | Meaning | In the numbers? |
|---|---|---|
| `ok` | Read and counted. | yes |
| `pending` | D+1 (or a later hold day) has not ended. | waits; keeps the listing day open |
| `unread` ("not read yet") | A fact is missing or marked retry, and the night still walks that session. | waits; keeps the listing day open |
| `no_read` ("never read") | The same, but the session has fallen out of the night's 10-session look-back (`SIT.lookback`, `GC.LEDGER_GRADE_LOOKBACK_SESSIONS`). | no, counted under excluded; the listing day IS counted (HIS CALL 16) |
| `no_trade` ("did not trade") | The provider answered with no bars, no stored read holds a bar of that day, AND the 🏁 ledger does not show the name traded (its own row that day is `ok`, or the prior row's `next` is `ok` for that date). | excluded; a hold is carried through it |
| `split` ("split — not compared") | A split falls where it could touch the pair of days (`split_pair` / `split_prior`). | no, counted |
| `no_profile` | D has no usable profile or close. | no, and no table row |

A hold that runs into a split or an unreadable day is **dropped, not counted as a loss**. Reverse splits tend to come
with collapses, so the hold numbers can read better than the truth. The fold says so. A name that stops trading is
kept, and its hold closes at its last close on file. The real loss can be larger.

A "never read" can change later: a `--from / --to` run of the script can still fill a stale fact. The stats are
rebuilt from scratch every night, and `## Measured` carries its run date.

## Storage

All in `gajjala_state`. Facts and cards are LISTS with a `symbol` field, because a ticker can contain a dot.

| Doc | What |
|---|---|
| `si_poc\|YYYY-MM-DD` | One session's facts: per name the state, retry, load word, split flags, the `rth` and `ext` profiles, the regular open / high / low / close and the regular 5-minute path. Observations only; every derived level is computed in `si_poc_math`. Kept with no expiry (HIS CALL 14). |
| `si_poc_stats` | The scoreboard plus the units (newest first, at most `SIT.ROWS_MAX`), `n_units` (every unit), `n_rows` (the table rows before the cut: every unit except `no_profile`), `through`, `computed_at`, window, shift. Only the default window and shift are stored. When `n_rows` is larger than the rows served, the tab adds "The table holds the newest k of m name-days" to the excluded line, so a cut table never passes for every name-day. |
| `si_poc_cards` | The 04:00–20:00 5-minute bars of the newest `CARD_DAYS` chart days (= `GC.LEDGER_SPAN_SESSIONS`). |

Every write goes through `SIT._write_session`, the ledger's fault-aware writer. A failed write shows as
`write:<doc id>` in `faults`. Its facts are not counted and are not fed into the stats, and the next run tries again.
The GET (`si_poc_tab.block`) only reads.

## The tab

- **Always visible:** the summary ("🎯 N name-days · names · days", plus "· N days waiting"), the as-of line
  ("recorded nightly at 20:15 ET · through …", from `GC.LEDGER_GRADE_AT_ET`), the scoreboard, the day picker and the
  cards. Every sentence sits in the ⓘ fold (HIS CALL 11).
- **Cards:** one chart day at a time. The newest **recorded** chart day opens first, so the first card has bars at
  any hour. The day picker rides the existing `span` query (`?sub=poc&span=2026-11-24`), and an unknown value falls
  back to the default day. The board drops `span` on every sub change. Each card has three dashed lines: POC (tone
  `poc`, the Tape tab's POC colour) and VAH / VAL (tone `va`). Each label carries D's MM-DD. Up to `lim` (24) charts
  per day. Name-days with no chart are listed in one line under the cards, by reason. During the session a live
  "so far today" day can be picked; it is drawn but never counted.
- **No card stop:** the 🩳 card carries no stop (it is a list, not a plan), so there is no card-stop hold to compare
  against.

## The nightly

One fenced step inside `chart_maps/gajjala/nightly.py`, after the 🧮 `gajjala_si_audit` fence and before 🧘
`gajjala_gg_like`. It runs on the existing 20:15 ET market-day cron line, so no crontab change is needed and `STEPS`
is unchanged. The result is stored under `gajjala_si_poc`. A failure is `{"error": "record: <Type>"}` and never enters
`errors` or the exit code. `si_poc.record_night` works through the ended sessions of the 10-session look-back, oldest
first. It fills the missing facts on its own `SIT.Budget(SIT.MAX_LOADS)`, then writes the cards and rebuilds the
stats from scratch. With no state collection, or an empty 🏁 index, it returns before any provider call. It reads
only cohort 🏁 days (`COHORT_START` on), so each night's new 🩳 names join the cohort with no other step. Deploy
`cron` along with `api` and `frontend`: the fence runs in the cron container.

## How to re-run (the four script forms)

```
python -m scripts.gajjala_si_poc_backfill --plan [--from D] [--to D]
python -m scripts.gajjala_si_poc_backfill --max-loads N [--dry] [--from D] [--to D] [--force]
python -m scripts.gajjala_si_poc_backfill --stats-only [--window rth|ext] [--donor-shift K] [--write]
python -m scripts.gajjala_si_poc_backfill --rounding-check [--from D] [--to D]
```

- `--plan`: per session, the tracked / terminal / wanted counts and the load bound against N. It writes nothing and
  calls no loader.
- `--max-loads N`: the load run. It refuses during 09:30–16:00 ET (exit 3) and exits 2 without `--max-loads`. It
  walks the fact days oldest first and prints one JSON line per session, a total, then the scoreboard JSON. `--dry`
  writes nothing and still prints the scoreboard. `--force` re-reads names that already have a terminal fact (needed
  after changing `PRIMARY_WINDOW`). A `write:` fault → exit 4 after the JSON; any other fault (read / session /
  cards / stats) → exit 5. Exit 0 only when every fault list was empty and the scoreboard printed.
- `--stats-only`: re-reads the stored facts and prints the scoreboard. `--window` / `--donor-shift` print a variant
  and never store it. `--write` stores the default only (a failed write → exit 4).
- `--rounding-check`: compares the engine as-is with the cents feed on every 🏁 row's cached regular-hours minutes.
  It does Mongo reads only, calls no provider, writes nothing and uses no budget. A row counts as "moved" when its
  POC shifts by more than `ROUND_MOVE_PCT` % of price. That threshold belongs to the check, not to any rule.
- An index read fault → exit 1. Run it inside the container, outside regular hours, as one capped process.

## Measured

**Nothing measured yet.** The cohort on 2026-11-28 (Saturday, read-only Mongo probe in the running api container —
`si_track|2026-11-27` and the 🏁 index; nothing written):

| Field | Value |
|---|---|
| Cohort start | Fri 2026-11-27 (`COHORT_START`) |
| 🏁 name-days in the cohort | **19** (19 names, 1 listing day: AEHL AKAN ALGS BDMD BNAI CUE DKI GMM GOVX GYGY JZ MEDS MNDR NCPL RETO SEAT TWG WHLR ZNB) |
| 🏁 days after 11-27 on file | none yet (Mon 11-30 is the next session) |
| 🏁 name-days left out (11-12 → 11-26) | 202 of the 221 on file — before the cohort |
| `si_poc_stats` / `si_poc_cards` / `si_poc\|2026-11-27` | none on file (the backfill has not run) |
| Looks · floor | 4 · 20 names and 20 days a side |
| The four reads | "too few names or days" until both counts pass 20 — with about 19 names a session, the days are the limit: at least 20 complete listing days, so late December at the earliest, and later for the hold |

The `--stats-only` form needs no write (without `--write`), but the running container serves `origin/main`, which does
not have this script; the counts above are therefore a direct read of the ledger, not the script. After the deploy,
`--stats-only` (no `--write`) in the cron container replaces this table, with its run date.

## Rounding check

**Run before the cohort change, on every 🏁 row from 11-12 (221 rows).** `--rounding-check` now reads cohort rows only
(11-27 on); the table below is kept because it is the evidence for the cents feed (HIS CALL 2), not a cohort number.

Run 2026-11-28 ~14:55 ET, `--rounding-check`, in the same throwaway container (Mongo reads only, no provider call,
nothing written, no budget). It compares the engine fed as-is with the cents feed on every 🏁 row's cached
regular-hours minutes. "Moved" = the POC shifts by more than `ROUND_MOVE_PCT` (0.5) % of price — the check's own
threshold, not a rule. "Collapsed or edge" = the as-is value area flattens to one price or the as-is POC sits on the
edge of the range.

| Price at D's close | Name-days | Moved > 0.5 % | Collapsed or edge |
|---|---|---|---|
| under $1 | 106 | 46 | 21 |
| $1 and over | 99 | 1 | 4 |

221 rows; 16 have no cached minutes and are not compared. Window `rth`, split at `PRICE_SPLIT` $1.00. The planner's
probe found the same 1 at $1 and over and read it as a float boundary (one bucket); this run did not re-check
which name it is. The sub-dollar row is why the tracker feeds the engine cents (HIS CALL 2). The counts can move a little after the post-deploy backfill caches more minute days; the
spec §5.5 re-run in the cron container is the one to quote to him.

## Goldens (regenerated by recipe, mode "off")

| Golden | Leaves | Added | Changed | Removed | Where |
|---|---|---|---|---|---|
| `backend/tests/fixtures/gajjala/gg5_board_2026_10_27.json` | 16393 → 17123 | 730 | 588 | 0 | 728 under `subs` (🎯 at subs/9, count None; the old subs/9.. shift), 590 = each mode's new `poc` board |
| `frontend/…/gajjala_on_open_golden_2026_10_15.json` | 2425 → 2440 | 15 | 63 | 0 | `subs` only |
| `frontend/…/gajjala_potential_golden_2026_10_15.json` | 4362 → 4372 | 10 | 44 | 0 | `subs` only |
| `frontend/…/gajjala_track_record_golden_2026_10_16.json` | 2943 → 2958 | 15 | 60 | 0 | `subs` only |
| `backend/tests/fixtures/gajjala/gg5_writes_2026_10_27.json` | — | — | — | — | **byte-identical** (sha1 a3fd897e…) |

Dropping `subs` and `poc`, every old and new golden is IDENTICAL (checked by script). The hermetic store holds no 🎯
record, so each mode's `poc` board carries the empty block (`n` 0, no card, no score row, `asof_text` null) — no
wall-clock string, so the golden cannot drift nightly (R9).

## Prior measurements (the prior on a new signal is null)

- No earlier POC or value-area measurement exists in `docs/`. The only hit is a definition at
  `docs/sepa/orderflow_methodology.md:42`.
- **A+ / 🧠 names held 1–20 sessions** lost money after costs at every horizon, and every verdict was null. Study
  folder `eod-audits/research/2026-11-28_aplus_eventual_success_multiday_hold/`. It cannot be re-run from this repo.
- **Holding 🩳 squeeze names from the next open:** mean −28 % after costs, null. Study folder
  `eod-audits/research/2026-11-24_si_squeeze_track_record/` (`report.md`). It cannot be re-run from this repo.
- **🏁 SI track record:** every pattern read "too few names or days" on 10 days.

These are cited here and never served on the tab.

## HIS CALL (spec §7, copied, nothing decided for him)

The counts inside items 2, 7b and 12 are the planner's read-only probes. They are not measurements. The shipped
rounding numbers are the ones under `## Rounding check`.

1. **Which session builds the profile.** Built: regular hours 09:30–close (the standard definition) for the
   scoreboard and the lines; the 04:00–20:00 POC is printed on each card. His Tape tab shows the 04:00–20:00 one.
   Flip = one constant (`PRIMARY_WINDOW`), then `--force`.
2. **Sub-dollar precision.** Built: the engine is fed cents, so a $0.25 name gets a POC of 0.2483, not 0.25
   (probe: the cent print moves 46 of 105 sub-dollar name-days by more than 0.5 % of price; the shipped number comes
   from `--rounding-check`). The alternative is the engine as the Tape tab prints it. Changing the Tape tab's own
   rounding is a separate call.
3. **Emoji, label, slot.** Built: `🎯 POC`, right after 🩳. 🎯 is already the A+ line's mark on this page —
   🧲 or 📊 would not collide.
4. **Who counts.** Built: every 🩳 name-day, including a name first listed that day (the POC is fixed at the close,
   so nothing looks ahead). The alternative: only names on the list before the day, as the 🏁 SI record counts.
5. **What a touch and a hold are.** Built: read on 5-minute bars in regular hours only; a close exactly on the POC
   counts as held.
6. **Comparison level (b).** Built: the next 🩳 name A–Z that day lends its POC's position relative to its close.
   Alternatives: every other name averaged, or the mirror level.
7. **The read rule.** Built: a word is printed only where POC and the comparison level are read on the SAME
   name-days — the touch (every name-day) and the hold (the name-days both entered: same entry, same cost); at
   least 20 names and 20 days a side; the interval must clear 0 on names AND on days; the hold is decided on the
   median. Each level's own numbers print beside, with no word.
   - **7a. Touched-then-closed-above has no read [C1].** Built: counts only. On the same name-days the lower level
     always closes above at least as often; on different name-days the names differ. Alternatives: read it on each
     level's own name-days anyway (not like for like), or drop the row.
   - **7b. How many comparisons must agree [C8].** Built: four comparisons, each stands alone, none corrected, and
     each word says "1 of 4 looks, not corrected" (the 🏁 SI record's form). With four looks a word can appear by
     chance alone. Stricter offer: a row's word needs BOTH comparison levels to agree.
8. **The hold arm.** Built: in at the 09:30 open only when it is above the POC; out at the first regular close
   under the latest prior-day POC, else the close of day 5; cost = the house 10 bps + $0.01 a share a side.
   Measurement only — holding anything multi-day stays his decision (the A+ hold study lost at every horizon).
9. **A card-stop comparison.** None exists: the 🩳 card carries no stop. Reading the hold against 🏁 A+ rows of the
   same names would be a separate build.
10. **The live "so far" day** (drawn, never counted) — keep or drop; and whether it opens first during the session.
    Built: kept as a pick; the newest RECORDED day opens first.
11. **What sits on the landing.** Built: the scoreboard numbers, the as-of, the day picker and the cards stay
    visible; every sentence is in the ⓘ fold. He can have the scoreboard folded too.
12. **The one-off backfill load** — about 40 minute fetches and 60–120 split lookups (`--max-loads 600`).
13. **Cards.** Built: ONE chart day at a time with a day picker over the newest five chart days, the newest
    recorded day first; at most 24 charts a day; names with no chart in one line under the cards; no EMAs on these
    charts; the extended POC as text and not a fourth line.
14. **Retention.** Facts are kept with no expiry (about 24 MB a year); charts for five chart days only.
15. **Any use of the result** — a gate, a sort, a push, a hold rule. None is built; only after a read, and only on
    his word.
16. **A name-day that could not be read [C5].** Built: after the night's 10-session look-back it is closed as
    "never read", left out of every number, counted in the fold, and its listing day is then counted. The
    alternative: hold the whole listing day out until it is read (one stuck name then drops about 20).

## Honesty

This is a record of what happened, not a test of a rule. It covers one market regime. The same name repeats across
days, so overlapping holds are clustered on names and on days; it is not an equal-weight portfolio. A touch is read
on 5-minute bars. Half the names trade under $1. Holding overnight is not Gajjala's rule. An ADS-ratio change that the
splits feed does not list would show as an absurd gap in the table; it is not filtered. **UNMEASURED. Not advice.**
