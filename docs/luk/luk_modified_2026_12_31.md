# LUK-MODIFIED: a research scanner tab (2026-12-31)

Chart Maps, tab `luk_modified`, owner only: the tab is hidden from everybody else and the two Scanners entries (LUK-MODIFIED, Intraday
Patterns) are in the admin's menu only. Asked for by Ajay via Dot on 2026-12-31. The rules are the study's, fixed before any
outcome was read: `eod-audits/research/2026-12-31_luk_modified/prereg.md` §2, §3, §10, §11.

## What it is
A list of stocks whose 9 and 21 EMAs have come together on completed daily bars, and which way the price then turned.

| state | condition, on the last completed bar |
|---|---|
| watch | in the zone, neither up nor down |
| bull early | in the zone, close over both EMAs, both 1-bar slopes up |
| bull confirmed | bull early and both 3-bar slopes up |
| bear early / confirmed | the mirror |

| variant | zone (always with the gap smaller than 5 bars ago) |
|---|---|
| ND, preferred | gap within the limit in daily ranges (tau). Both kinds are listed and labelled |
| N | the same names and labels as ND |
| S | gap at most 1% of the close |
| W | S on any of the last 5 bars |
| D | S, and at least 3 of the last 5 bars with a gap of at most 1% |

- **Merge / pass-through:** at least 3 of the last 5 bars inside the gap limit, or fewer. N and ND count with tau, S, W and D with 1%.
- **Merge date:** first bar of the current stretch in the variant's zone. **Turn date:** first bar of the current direction, which can be
  before the merge date.
- **Invalidation:** the 5-bar low (bull) or high (bear) at the turn bar. It does not move while the turn lasts. It is the study's choice,
  not Luk's and not a book's. The "invalidated" mark on a chart is another thing: the first close through both EMAs.
- **Fresh:** the state differs from the bar before.
- **Restart:** as in the study, EMAs and the 252-bar count start again after a close 5 times or more away from the one before it, or after
  more than 20 missing sessions. Sessions are numbered by the app's own market calendar.

## What it is not
Not an A+ signal, not a measured edge, not Luk's or Gajjala's method. It gates, ranks, sizes, orders and sends nothing. Its "alerts"
are rows in `luk_modified_events`. No other module reads its collections.

## The scan
- Started by the owner's button only, in its own process. One at a time: a second start is refused (409) while one runs. A run with no
  sign of life for 15 minutes reads partial (or failed, when no name was done) and can be started again. It is on no schedule.
- Universe: the stored type map, common stock and ADRs, **whatever its date**, shown as `coverage.universe_as_of`. It is never refetched
  here. No stored map: the run fails with "universe not stored".
- Bars: the saved daily history in Mongo. No price request. A bar saved before its session closed is dropped.
- Coverage counts each name once: read, short history, stale (its last completed bar is older than the newest one in the scan), no
  bars, failed. Stale names are still listed, marked. Any failed name makes the run partial; a history the app marks bad counts as failed.
- The list on screen is the last scan that finished (complete or partial). It stays, with its own date (`list` in the answer), while a
  newer scan runs and after one fails; `status`, `done` and `coverage` always tell of the newest run. Rows are kept 30 days, the log
  without limit.
- A failed status request while a scan runs is shown and asked again every 5 seconds.
- Own collections only: `luk_modified_state`, `luk_modified_rows`, `luk_modified_events`. A log row's id is made of symbol, variant, state
  and merge date, so a second scan of the same episode adds nothing. Stale names with a fresh state are logged with their own bar date.

## The charts
- Live: a year of completed bars that ends at the name's own row (or the listed scan's newest bar). Bars saved later are not drawn, so
  the chart never shows what came after a listed signal. Marks are those of the chosen variant.
- Study case: bars, EMAs and marks are read from bars up to the signal date only, in the variant of the case's arm (`S_bull_conf` = S; an
  arm of none of the five leaves it to the server). Reveal adds the next 20 bars and their EMAs.

**2027-01-01, after a look at real data.** The big chart draws the marks of the row's own episode with words: its merge date, its turn
date and the newest invalidation after both. "All marks" (off at first, kept in this browser as `lkm.marks`) adds the earlier ones, thin
and without words. Cards draw the episode's marks only, without words. A study chart names its signal date; the rest follow "All marks".
The three EMA labels at the right edge are stacked in price order and never dropped, on this tab only (`keepLabel`). GET `/study` gives
each case `stored`: true when the chart route can draw it, null when the price store cannot be read (the page then says unknown). It is
one read for all cases. Cases that can be drawn come first in their bucket. The boards' Rules chips and "Enterable only" are not drawn on
this tab.

## Files copied from the research branch
Byte for byte from `research/luk-modified-2026-12-31`; a test pins each sha256.

| here | there |
|---|---|
| `backend/chart_maps/luk_modified/formula.py` | `backend/studies/luk_mod/formula.py` |
| `backend/short_term_cross/__init__.py`, `vendor.py`, `engine.py` | the same paths |

The Short-Term Cross route, tab and build files were not brought along.

## After the study has run
Copy these from the study's output folder into `backend/chart_maps/luk_modified/`, unedited:

| file | what it turns on |
|---|---|
| `cutpoints.json` | tau. **Scan again afterwards:** ND and N have no rows from a scan made without it |
| `measured.json` | the `measured` block of GET `/study`, passed through as it is. The page lists its top-level numbers and words in a closed fold |
| `chart_cases.json` | the study cases: lowest = worst, highest = best, random |

Until then ND and N say "threshold not copied from the study yet", the default variant is S, the intraday check asks for no bar, and
the study view says it is not copied. No tau is made up anywhere.

The study's case prices are on the share basis of the entry day; the app's saved bars are adjusted for later splits. After a split the
case's entry and stop will not sit on its candles. The saved bars carry no record of a split, so no single case is flagged; the page says
it once, in the closed "Case prices" fold.

## The intraday check
At most 20 names a call, by hand. It uses the market-wide intraday scan's loader and its 4 workers, two sessions of 1-minute bars with
pre-market and after-hours, completed bars only. The daily tau is used on both frames and **nothing was tested on them**: the answer
says "intraday thresholds not validated". A frame with too few completed bars, or none, is "unknown"; null means read and in no state. Bar time, volume ratio and invalidation are the 5-minute frame's.

## How to turn it off
Nothing runs by itself, so there is nothing to stop. Taking the tab out of the frontend registry and the menu hides it; the three
collections can then be dropped without touching anything else.
