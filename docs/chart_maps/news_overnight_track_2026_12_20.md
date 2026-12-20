# 🧾 Track record of the 🌙 overnight-news label — the actual win rate (2026-12-20)

Spec: `news_track/build/spec.md` rev 2 §3.3, WP `be-track` (session scratchpad). Branch `feat/news-overnight-track-2026-12-20`.
Module `backend/chart_maps/news_overnight_track.py` · tests `backend/tests/test_news_overnight_track_2026_12_20.py` ·
probe `backend/studies/news_overnight_track_interval_probe.py`.
**UNMEASURED. Display only.** No gate, sort, push, trade or Auto-Pilot reads this. GG tag 🟡 (U8 no news gate, U9 long only).

## 1. His words (verbatim)

Ajay 2026-12-20: "During our scan for all stocks use this new results to have a bullish or bearish sentiment and also
maintaing a track record... of if the reaction is actual winrate"

Ajay 2026-12-20: "Also check if there is anyone else that does this today.." (the outside check lives in the spec §1.4
and the main doc `news_overnight.md` §17; it is not repeated here).

## 2. What a row is

One row per SESSION that has labels at `C.NO_PROMPT_VERSION` and at least one name past the model's cutoff guard,
newest first. Inside it, three blocks:

| block | what it counts |
|---|---|
| 🟢 bullish | names whose labels sum above 0 (`C.aggregate`) |
| 🔴 bearish | names whose labels sum below 0 |
| base | ALL labelled names that day, any label (no read included) |

Per block: `names` (past the guard) · `final` (a final reaction doc) · `pending` (no reaction doc yet) · `no_bars`
(the settle step found no bar, or the open→close is not a finite number) · `live` (final names scored before the open) ·
`wins` / `win_rate_pct` / `mean_pct` on open→close · the same three on the gap. Base: `up` / `down` and their rates.

Row `state`: `open` (the session is not settle-due yet, `C.settle_due`) · `pending` (no final name, some pending) ·
`no_bars` (no final name, none pending) · `partial` (some final, some pending) · `final`.
Row `scored`: `before_open` / `after_open` / `mixed` / null (no final name).

## 3. Definitions

- **A win**: open→close above 0 for a bullish name, below 0 for a bearish name. Exactly 0 is neither. Costs are not in a win.
- **Base ↑ / ↓**: the share of ALL final labelled names that day whose open→close was above / below 0.
- **The gap** (prior close → open) is a record only: it happens before the open and cannot be bought at the prior close.
- **An empty side is blank** (`null`, printed `—`), never 0%.
- Percent only through `C.frac_to_pct`; rates rounded `TR_RATE_DP` (1), means `TR_PCT_DP` (2).

## 4. Scored before vs after the open — never pooled

A name is "scored before the open" when EVERY one of its labels that session has `scored_before_open` True
(`C.aggregate`'s `all_before_open`, carried as `r["live"]` by `M.build_rows`). One late label makes the name late.

The two cumulative blocks are split on `r["live"]` exactly as `M.measure` splits `live` / `backfill`:
`cumulative.live` (label "Scored before the open") and `cumulative.late` ("Scored after the open").
Only the LIVE block reaches the headline: `state`, `state_line`, `summary_line` (the chip's tooltip line) and the cost
line. A label written after the session opened was never on a screen before the move; pooling it would make the
record a hindsight record. On the surface the word is always "scored after the open", never "backfill".

## 5. Counted and left out

| what | where it goes |
|---|---|
| pending names | counted per side and in base, left out of every rate (never a loss) |
| no-bar names | counted, left out of every rate |
| a session before the model's cutoff date | not listed, in no block; `counts.names_before_cutoff` / `sessions_before_cutoff` + `left_out_line` |
| a session with only refused labels | not listed; `counts.sessions_refused_only` (not "before the cutoff") |
| `NO_CHECK_VERSION` / any other prompt version | never read |
| an unknown model | no floor (the measure's live rule, `M._guard_ok`) |

## 6. Engine map — which number comes from where

| number | engine |
|---|---|
| rows, guard, final-only rule, drops, `live` | `M.build_rows` (per session; `rows_all` pinned equal to one call on all docs) |
| side counts, rates, means (open→close and gap) | `M._side_stats` |
| base ↑ / ↓ | `_base` (a count of the same rows) |
| `have`, `too_small`, floors | `M._counts`, `M._too_small`, `M.NO_MIN_SESSIONS / NO_MIN_NAMES / NO_MIN_SYMBOLS` |
| vs the same day's names (win rate, mean) | `M.long_only` on `_win_rows` / `_mean_rows` copies |
| its interval | `M.boot_ci`, clusters `symbol` and `session`, streams `M._rng(seed, "lo_boot_sym" / "lo_boot_sess")`, level `1 − M.ALPHA`, `M.BOOT_DRAWS`, `M.SEED` |
| cost line | `M.long_short` at every `M.COSTS_BPS`; interval `M.boot_ci` with `ls_boot_sym` / `ls_boot_sess` (== `M._block`'s `gross_ci95` / `gross_ci95_sess`) |
| price split | the two filters of `M.measure` on `M.PRICE_SPLIT_USD` |
| badge, verdict line | newest verdict doc → `C.verdict_view` (UNMEASURED when none) |

The module imports no array library and holds no random-number code of its own (pinned by a source test).

## 7. The interval

**No pooled rate carries an interval.** The first pass put a symbol-clustered bootstrap on the pooled win rate. The
probe (critic `probe1.py`, now shipped as `studies/news_overnight_track_interval_probe.py`) showed it fails twice:

- zero-width on day two: one session with 4 of 4 bullish wins → `[1.0, 1.0]`; one symbol over 10 sessions with 6 wins → `[0.6, 0.6]`;
- under a shared day move it covers the truth about 70% of the time at a nominal 95%.

**What is served instead — the within-session excess.** For each session with at least `M.MIN_LEG_NAMES` names on the
side: (side win rate − that day's base rate), and (side mean − mean of all that day's names); averaged over those
sessions. This is `M.long_only` on a win-indicator copy of the rows (bearish: `total` flipped, a win = open→close < 0).
The day's market move cancels inside the session.

Rules:
1. While the block is `too_small` (`M._too_small`, M's floors by name) every `*_ci_*` is `[null, null]` and NO bootstrap runs.
2. Above the floors, both of M's clusters run (symbol and session) and the WIDER pair is served (M's own verdict needs both).
3. Fewer than 2 sessions or 2 symbols on the side → `[null, null]`, never a zero-width interval.
4. `ci=False` (the chip line's background refresh) → no bootstrap at all.

Coverage, from the shipped probe (full size, `python -m studies.news_overnight_track_interval_probe`, 200 reps × 300
draws, seed 11). **The two volatilities and the label mix are ASSUMED** (shared day move sd 0.8%, own move sd 3%,
bullish / bearish / no read 15% / 10% / 75%) — no reaction history exists yet:

```
## Degenerate cases (day two of the record)

| case | REJECTED pooled symbol bootstrap | SERVED excess interval |
|---|---|---|
| one_session_4_of_4 | [1.0, 1.0] | [None, None] |
| one_symbol_6_of_10 | [0.6, 0.6] | [None, None] |

## Coverage (truth: excess 0, rate 0.5)

| sessions × names | reps | SERVED excess (wider) | excess, symbol only | excess, session only | REJECTED pooled base ↑ | REJECTED pooled bullish win rate | width excess / pooled (pts) |
|---|---|---|---|---|---|---|---|
| 10 × 60 | 200 | 98% | 96% | 92% | 74% | 91% | 21.2 / 7.8 |
| 60 × 60 | 200 | 96% | 95% | 94% | 70% | 91% | 8.4 / 3.2 |
```

Read: the served interval holds its nominal level (96–98%); the rejected pooled one on base ↑ covers 70–74%, and is
narrower because it ignores the shared day move. Re-run with MEASURED sd's once ~20 sessions of reactions are settled
(`--shared-sd`, `--own-sd`).

## 8. The cost line

On the LIVE rows only: `M.long_short` (mean over sessions with both legs ≥ `M.MIN_LEG_NAMES`) before costs and net at
EVERY level of `M.COSTS_BPS` (5 / 10 / 20 bps a round trip, `M._ROUND_TRIPS["long_short"]` = 2 round trips), naming
`M.VERDICT_COST_BPS` (10) as the level the verdict is read at. No level is picked here. Beside it, the paper's own
break-even as a citation (`TR_PAPER_BREAK_BPS` = 20, Lopez-Lira & Tang arXiv 2304.07619v6 §6.2: "A transaction cost of
20 bps round-trip makes the strategy unprofitable."). Pinned: `TR_PAPER_BREAK_BPS in M.COSTS_BPS`.

## 9. The price split

Each block carries `price`: prior close ≤ `M.PRICE_SPLIT_USD` ($5) and > $5, the two filters of `M.measure`; a name
with no prior close is in neither and counted in `unknown`. Same side / base cells, no interval.

## 10. Payload keys (`GET /chart-maps/news/overnight/track`, owner-only)

`ok, reason, generated_at_iso, prompt_version, badge, measured, verdict_line, state (empty | too_small | descriptive),
state_line, late_line, pending_line, sessions[], cumulative{live, late}, cost, counts, left_out_line, summary_line,
note, min_leg_names, links` (`links` new 2026-12-21, §12). A block: `kind, label, sessions, study_sessions, bull, bear, base, excess, excess_lines, price,
too_small, floors, have, ci_level_pct, ci_method, draws, seed`. `counts`: the four session states sum to
`sessions_listed`; `names_final_live + names_final_late == names_final`. Store down or a read raising → `ok false`,
`reason` = `news_overnight.STATE_STORE_DOWN`, `summary_line null`. Never raises.

`cached_line()` is the chip's reader: the memo's line, refreshed by one daemon thread (`news-overnight-track-line`,
single-flight) every `C.NO_REFRESH_SEC`. A failed refresh never replaces a good line and a cold memo stays empty.

## 11. Day one on the real store

Frozen capture `backend/tests/fixtures/news_overnight/live_track_docs_2026_12_20.json` (2026-12-20 11:46:47 ET, 141
label docs, 38 reaction docs):

| | names | final | won open→close | mean | won the gap |
|---|---|---|---|---|---|
| 🟢 bullish | 22 | 18 | 11 = **61.1%** | +1.44% | 13 = 72.2% |
| 🔴 bearish | 2 | 0 | — | — | — |
| base | 61 | 38 | ↑ 24 = **63.2%** · ↓ 14 = 36.8% | | |

Bullish vs the same day's names: win rate **−2.0 pts**, mean +0.71% (1 session), TOO SMALL, no interval. **All 38 names
were scored AFTER the open** (the 12-18 session was scored on Sunday), so the row is `partial` + `after_open`, it sits
in the late block only, and the headline reads `state = empty`: "No session scored before the open has settled yet."
The 12-21 session is `open` (67 names pending).

## 12. How a session gets settled

**2026-12-21: a nightly job** (spec `news_cron` rev 2; his words 2026-12-20: "Fill the record automatically: add a
nightly job that fills in each day's results after the close." — "yes to all"). Three lines in `backend/crontab`,
not wrapped in `market_hours.gate` (the gate reads TODAY and would skip the weekend, when Friday's session must
settle):

```
10,40  0-8,16-23 *  *    1-5  /usr/local/bin/python -m chart_maps.news_overnight score
10     *     *    *    0,6  /usr/local/bin/python -m chart_maps.news_overnight score
25     0,7   *    *    *    /usr/local/bin/python -m chart_maps.news_overnight_settle settle --pending
```

- Every `score` run settles the prior session first. A session is due from the ET calendar day after it (Friday's
  settles on Saturday). So the first run after midnight ET settles the session that just closed.
- `settle --pending` at 00:25 and 07:25: one `settle` per closed session that still has a labelled name with no
  reaction doc, oldest first. It is the retry, and the catch-up after a sleeping host. Nothing pending → no network.
- A settled session costs two Mongo reads afterwards: the settle writes a doc for every name (`final` or `no_bars`).
- The repo file is not the live crontab. Installing the lines on the host is his step (main doc `news_overnight.md`
  §9.1, H47). Until then a past session still settles only when its page is opened or the CLI runs.
- The track GET only READS — it never settles, never scores.

`pending_line` now reads: "N closed session(s) not settled yet (M names). The nightly job settles a session after
its close." The old "Open a session's page to settle it." is gone.

**The `links` block — StockTwits-linked news, its own record (2026-12-21).** His words: "These get their own
source tag, so their win rate is tracked separately from the current feed."

- The top level of the payload is the news feed only (`feed: "massive"`, or no `feed` on labels stored before
  2026-12-21). Headline, cost line, verdict, badge and `summary_line` stay on the news feed.
- `links` = `{label: "StockTwits-linked news", apart_line: "StockTwits-linked news is its own record. It is never
  pooled with the news feed.", state, state_line, late_line, pending_line, sessions, cumulative {live, late},
  counts, left_out_line, summary_line}`, built by the same code on the `feed: "stocktwits"` labels only.
- **Never pooled.** A name labelled in both feeds on one session is a row in each record, each with its own score.
  Adding linked labels changes nothing at the top level, and the reverse.
- **Same floors, no second set** (`M._too_small`: 60 sessions, 200 names a side, 30 symbols a side, 2 names a leg).
  Its `state_line` will read TOO SMALL for the foreseeable future: measured labelled yield, 2 headlines on 1 name
  in the 12-21 window and 0 in 240 candidate-nights (main doc §18, M15). Served as built, no new wording.
- No linked label yet → `sessions: []`, `cumulative: {live: null, late: null}`. Store down → `links: null`.
- `summary_line(payload, feed="stocktwits")` → "Track record · StockTwits-linked · N sessions scored before the
  open: …", or "Track record · StockTwits-linked: no session scored before the open has settled yet."
  `cached_line(feed=…)` holds one line per feed, both filled by ONE `served()`; the default is the news feed's line.

**Read-time exclusion reaches the record.** Labels from opinion pages (`fool.com`, `zacks.com`), the two retired
law-firm labels (INOD, SMR of 12-21) and linked labels on an outlet that is not labelled (Yahoo Finance) are skipped
before grouping. A session left with no label is not listed. For this the labels projection changed from
`{"title": 0, "url": 0}` to `{"title": 0}`: the rule reads `url`. With the old projection the opinion rule would do
nothing here and every linked label would vanish (pinned by a test with a fake that honours the projection).
Measured 2026-12-20 15:24 ET: after the drop, neither stored session has 2 names on both sides (12-18: 14 bullish /
1 bearish / 5 no read; 12-21: 1 / 4 / 3).

## 13. Compute time of `served()`

- Container (main's runtime, the module piped on stdin, live store read-only, 2026-12-20 12:10 ET, 155 label docs + 72
  reaction docs): median **2.3 ms** of 20 calls (min 2.3, max 3.2).
- Worktree venv, frozen capture (141 + 38 docs): median 1.4 ms.
Under the floors no bootstrap runs. Above them: 4 excess statistics × 2 clusters + the long-short × 2 clusters, each
`M.BOOT_DRAWS` draws, in the track GET's worker thread only (re-measure after a backfill).

## 14. How to re-run

```bash
cd backend && python -m chart_maps.news_overnight_track show
python -m studies.news_overnight_track_interval_probe
python -m studies.news_overnight_track_interval_probe --shared-sd 0.008 --own-sd 0.03 --reps 200 --draws 300 --json /tmp/probe.json
```

`show` prints one JSON line (exit 0 ok / 2 bad args / 3 store down); `--no-ci` skips the intervals.

## 15. NOT built

- No settle on read. The cron lines are in the repo file from 2026-12-21; the host install is his (H47). No backfill (H13).
- No interval on a plain win rate (HIS CALL 18). No placebo p on the fold (HIS CALL 19).
- No pooling of labels scored after the open (HIS CALL 3).
- No verdict is written or changed here; the badge stays UNMEASURED until the measure script writes one at a pre-set look.
- No ✨ entry, no route, no front end in this package (other packages own them).
