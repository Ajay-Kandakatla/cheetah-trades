# Analyst target history: proposal (2026-12-27)

**PROPOSAL. NOT BUILT. Nothing is scheduled or writing. It needs Ajay's explicit yes.**
Question: do stocks far below their analyst target ever reach it, or the midpoint?

## 1. Why today's data cannot answer it

| stored today | problem |
|---|---|
| `analyst_pulse`: 1,668 names, 1,486 with a mean target | Overwritten on each fetch. No consensus history |
| `fetched_at` | When we copied it, not when an analyst acted |
| Failed fetch | Replaces the last good target (49 of the 182 docs without one) |
| `actions[]`: 8,821 rows, 8,669 with a target | One firm each, not consensus. Only the 90 days before each copy. Latest: 2026-12-03 |
| Splits | Of the 1,486: 610 ok, 863 unverified, 13 held out (split on record, or price scale unverified) |
| Ratings | Latest read only, in a per-ticker cache. 980 of the 1,486 have one |
| Who gets refreshed | Today's scan qualifiers, holdings, watchlist. Fallen names go stale |

Of the 99 names 60–80% below target, 8 have our copy and a latest single-firm action both within 90 days; 3 of those 8 have a checked split basis. 89 copies are older.

The kept actions support one-firm counts only, and lean toward names that survived.

## 2. Proposed stores (NOT BUILT)

Insert only: no update, no delete. `analyst_pulse` is untouched.

**`analyst_target_snapshots`**: one row per name per session

| field | meaning |
|---|---|
| `_id` | `SYM\|YYYY-MM-DD` (session) |
| `observed_at`, `source` | Our fetch time; provider |
| `mean, median, high, low, eps_estimate_count, eps_estimate_count_source, target_analyst_count, currency` | As served; null if not given. `target_analyst_count` is null until a source gives one |
| `latest_single_firm_action_date, latest_single_firm_action_firm`, `actions_state` | Provider's date and firm; ok / none / failed |
| `rating_counts, rating_period, rating_read_at` | From the existing cache, with its own dates |
| `close, close_session, bars_read_at` | Price and its basis |
| `split_factor, split_checked_at, split_state`, `price_scale_state` | Cumulative factor; split: ok / unverified / quarantined; price scale: ok / unverified |
| `content_hash` | Shows "same as yesterday" |

**`analyst_action_events`**: one row per analyst action

| field | meaning |
|---|---|
| `_id` | Hash of symbol, date, firm, action, prior, new |
| `action_date`, `first_seen_at` | Provider's date; when we first saw it |
| `firm, action, from_grade, to_grade, prior_pt, new_pt` | 0.0 is stored as null ("not given") |

**`analyst_snapshot_runs`**: one row per attempt: session, start, end, names asked / answered / no target / failed, and errors.

- **Indexes:** `symbol + session`; `symbol + first_seen_at`; `session`.
- **Reruns:** a duplicate `_id` is skipped, so the first good row stands.
- **Failures:** a failed name gets no snapshot, only a line in the run. A gap is never read as "unchanged".
- **Universe:** a fixed, dated list. Delisted names stay on it.
- **Writer:** a new, separate job. Weekday sessions, after the 16:30 ET bar patch and the 17:25 analyst refresh. Exact time: his call.
- **Retention:** keep everything.

**Size (estimates, not measured):** 1,668 names × 252 sessions = about 420,000 snapshots a year, roughly 250 MB. Events: about 35,000 a year. Yahoo: up to 5,000 reads a session, at least 11 minutes at the current 0.4 s pause. It may throttle us.

## 3. Validation plan

Freeze and commit every rule before reading any outcome.

| item | rule |
|---|---|
| T0 | First session a name enters the band with a checked split basis, and our copy and the latest single-firm action both within 90 days |
| Bands | 60–80% below target; price at 60–80% of target. Never pooled |
| Day-one backlog | Names already in a band at launch: reported apart |
| Frozen target | The T0 mean. Changed only for later splits |
| Entry | Next session's open after `observed_at`. Already past the midpoint: counted apart |
| Horizons | 20 / 60 / 120 / 252 sessions |
| Prices | Split-adjusted. Unverified splits: counted, outside the verdict until resolved |
| Repeats | One open position per name per horizon |

**Outcomes, each reported apart:** touched midpoint; touched target; maximum adverse move; return from entry to the horizon close, after costs. A touch is not a profit.

**Costs (existing house model):** 15 bps per side for the 1,000 most liquid names, 30 bps for the rest. Break-even cost is shown too.

**Cuts and raises:** names cut before T0, raised before T0, and neither are separate cohorts. A cut after T0 is its own outcome. It never moves the frozen target.

**Delistings and failures:** they stay in, at their last traded value, as misses unless already touched. Buyouts are reported apart. A price source for delisted names must be confirmed first.

**Placebo:** same-day names outside the bands, matched on dollar volume, prior drawdown, volatility, size and sector. They get the same percentage distances to midpoint and target.

**Statistics:** 95% intervals from 10,000 bootstrap draws of whole entry weeks. Long horizons overlap, so blocks must cover the horizon. Correct for testing several bands and horizons. The last third of the calendar is sealed as the out-of-sample test.

**Minimum before any number is shown:** 30 entry weeks per cohort, the house floor (`MIN_BUCKET_N`). Below it, the only word is "too small". The verdict needs 30 weeks inside the sealed third, so about 90 in total.

### Earliest reads after the writer starts

| horizon | first descriptive read (30 weeks + horizon) | first verdict (90 weeks + horizon) |
|---|---|---|
| 20 | about 8 months | about 22 months |
| 60 | about 10 months | about 24 months |
| 120 | about 13 months | about 27 months |
| 252 | about 19 months | about 33 months |

Best cases: every week needs new entries, and overlap may push longer horizons later.

## 4. What must not be claimed meanwhile

- No hit rate from the latest targets.
- No rate from a cohort whose horizon has not finished.
- No one-firm result presented as consensus.
- No "fresh target" because we re-fetched it.
- Dot's preliminary counts are exploratory. They are not a track record and are not in the app.
- An observational matched comparison on retained data (not a validation) found no clear advantage for the moderate (20–40% below target) group at 20 sessions and a worse result at 60: 1,173 complete 20-session sets, midpoint 24.98% vs 22.96% for controls, target 5.12% vs 4.72%; 724 complete 60-session sets, midpoint 38.81% vs 46.92%, target 11.46% vs 16.71%.
- A discount is not fair value, a signal, or an entry.

## 5. Rollout and his approvals

1. Yes to the writer, its Yahoo load and its time slot. The history clock starts only then.
2. Yes to the fixed list: all 1,668 names, or fewer.
3. A dry run that writes nothing, to measure real calls, time and size.
4. Turn on.
5. Freeze bands, costs and minimum sample before the first read.

**Rollback:** remove the job. No screen or trade reads these stores.
