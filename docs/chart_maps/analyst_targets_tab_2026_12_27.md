# 🔭 Analyst Targets tab + analyst chip (2026-12-27)

Ajay 2026-12-27: "get me a list of stocks that have high analyst rating vs they are not per analyst rating yet? create a
tab for me in chart maps like Gajjala… We already have analyst rating in our app… Also to explosive growth and High BETA
and BNF and all the other tabs add the actual analyst rating." Then: "MAKE SURE they have bonde sales check mark" and
"Add a bonde score as a column".

Follow-up the same day, from Dot's review for him: the 16 boards that were still missing, paging, a research-only High ADR
overlap, dated company facts apart from news claims, and a stricter split rule.

🔴 Outside Gajjala's playbook. **Research only. Nothing here is a gate, a rank, an alert, a push, a lane or an order.**
Nothing here is measured: the app keeps no history of the consensus target, so it cannot say whether a stock ever gets to
one. No new provider, no new store, no new cron. No rule was added, so `supply_demand/rules_info.py` has no new line.

Label, slot and every cutoff below are **provisional: HIS CALL**, one named constant each. Slot: right after 📅 Long Term.
Shown to every signed-in user.

## The parts

| part | file |
|---|---|
| all price / target math and words | `backend/sepa/analyst_targets.py` (pure) |
| reads (finds only) | `backend/analyst_targets/read.py` |
| sales check | `backend/analyst_targets/sales.py` |
| company facts on record; the news claims of his own reports | `backend/analyst_targets/risk.py` (pure), `fud.py` |
| the High ADR overlap | `backend/analyst_targets/overlap.py` (pure) |
| money words | `backend/analyst_targets/words.py` (pure) |
| the list, the quotes, both answers | `backend/analyst_targets/tab.py` |
| routes | `backend/analyst_targets/api.py`: `GET /chart-maps/analyst-targets` (tab), `GET /chart-maps/analyst-targets/map` (chip) |
| tab | `frontend/src/components/AnalystTargetsTab.tsx`, `AnalystTargetCard.tsx`, `AnalystTargetRisk.tsx`, `AnalystTargetOverlap.tsx`, `AnalystTargetChart.tsx`, `lib/analystTargetsTab.ts` |
| chip | `frontend/src/components/AnalystTargetChip.tsx`, `AnalystTargetRowChip.tsx` (not mounted yet), `hooks/useAnalystTargets.ts`, `lib/analystTargets.ts` |

The frontend prints served values. It does no arithmetic on a price or a target.

The package sits beside `chart_maps/`, not in it: that folder is frozen by `tests/test_sst_live_unchanged.py`, and nothing here
imports `sepa.short_term`.

## Where each number comes from

| shown | source | its date |
|---|---|---|
| target (mean; median, low, high beside it) | Yahoo, from the stored `analyst_pulse` copy | the day WE copied it |
| broker actions | the same copy, one firm each | the provider's action date |
| rating | Finnhub counts with the app's own label (`stock_analysis_cache`) | the rating month |
| price, tab | Massive's whole-market quote, reused for a minute; else the stored close | print, read or close time, named beside the price |
| price, chip | the last stored close | the close's day |
| split record | `si_share_basis` | the day the record was read |
| market cap, dollar volume, share count | the stored caches and the latest scan | each its own date |
| ADR, two figures | the High ADR tab's own, and the same formula on our stored bars | the day each was read or ends |
| company facts | broker actions, financial statements, the stored SEC list, Yahoo figures | see "Company facts" below |
| sales check, Sales Confidence | the SEPA scan, else the research cache | see below |

The tab uses the live quote and the chip the stored close, so on a big day the two can differ.

A stored close may be at most one session behind the last closed session (`CLOSE_MAX_SESSIONS_BEHIND`). A last trade older than
that same limit is not treated as a live quote: the stored close is used, and if that is too old as well the name has no price.

## What the dates mean

Three dates, never merged:

- **Our copy**: the day we read the target. A re-read copy is not a new opinion.
- **Consensus date**: unknown. Yahoo gives none.
- **Latest single-firm action**: the day ONE firm last acted, with the firm. It does not date the consensus target.

Moving only the copy date can never put a name in the main list: that needs our copy AND the latest single-firm action
both within 90 days, and no split on record in the window read.

## Bands and sections

| band | listed |
|---|---|
| more than 80% below target | yes |
| **60–80% below target** (opens here) | yes |
| 40–60% below target | yes |
| price AT 60–80% of target, i.e. 20–40% below | yes |
| less than 20% below; at or above target | counted only |

| section | who |
|---|---|
| main list | no split on record in the window read, both dates within 90 days |
| action old | no split on record in the window read, latest single-firm action older than 90 days or none on file |
| copy old | no split on record in the window read, our copy older than 90 days |
| research only | a split on record up to our copy, or a split record that cannot answer, whatever its dates |

The research-only names are never inside a band's main count; they are counted beside it. Two groups are held out of every
band: a split on record after our copy or after the latest single-firm action, and a price scale that does not line up. A price
ratio can flag a scale problem. It cannot prove a split.

The main list is short, and can be empty. That is the honest answer; no cutoff was widened to fill it.

### One list, one page

An answer carries ONE list and ONE page of it: up to 25 names (`PAGE_ROWS`). The lists are a row of chips with their counts, drawn from
the served `sections`; Previous and Next ask the server for another page. No name is cut: each is on some page. Every count and
head line covers the whole view and never changes with the page. The ticker lookup ignores the list and the page.

Every raw answer stays under 500,000 bytes (`tab.MAX_BYTES`), by three means:

- **The page size.** `test_analyst_targets_paging_2026_12_27.py` measures every view with long texts in every field. If it goes over,
  lower `PAGE_ROWS`; never drop a field.
- **Cuts in the news claims, counted in UTF-8 bytes, not characters:** title and mechanism 160, direction, label and verdict 60, a link
  240 (`fud.py`). They bound one name's block (`fud.BLOCK_MAX`).
- **A guard in the server** (`tab._pages`). Nothing cuts a firm's or a company's name, so a page whose names would not fit holds fewer of
  them. The page borders are worked out over the whole list, so the pages of one read still join to it: no name is skipped or shown
  twice, and the total, the number of pages and "from – to" are right. For the reports' own readers each name counts with
  the largest news block it could have, so their pages can be shorter. The one thing it cannot do is split a name: a single name larger
  than the whole limit would still go over.

When prices were read again between two pages the tab says so, because a name can have moved.

## Split basis: never proven

Yahoo does not say which firms are in its average or when each target was set. **So no name's split basis is ever shown as
passed.** The best a name can read is "no split on record from … to …; not proof of the target's share basis".

| what is on record | the name is |
|---|---|
| a split after our copy, announced ones included; or after the latest single-firm action; or, with no dated action, in the 90 days before our copy | held out |
| our prices do not line up | held out, price scale unverified |
| any other split on or before our copy day, however old, whatever a later action says | research only |
| no good split record; one that starts later than 90 days before our copy; one read before our copy | research only |
| a move of more than 1.35x in one session, on or after the day the record was read | research only |
| none of these | "no split on record", not proven |

One firm's action after a split does not date the other targets in the average, so it no longer clears a name. Splits of 5% or less
are ignored.

"No good split record" includes a record with no list of splits, one with a row that cannot be read (it may be a split), and one whose
read day is still to come. None of them ever reads "no split on record".

### A target change can be the split itself

A broker's stored change of $175 → $90 across a 2-for-1 split is not a cut. The day the old target was set is not on file, so:

- When the same firm's own earlier action on file set exactly that old target, its day decides: before the split = across it; after it =
  one share basis, and the change counts.
- Else the change is taken as across a split on record that lies on its day or up to 90 days before it, when the change is no bigger once
  the old target is put on the new share basis. $175 → $90 and $200 → $100 are; $105 → $90 after the same split is a cut.

Such a change says "may be the split". It is in no cut or raise count, not in "raises minus cuts" and not in the warning; the number
left out is printed beside the counts. This is a reading of the size, not proof: a real cut of about the split's size is left out too, and a
change that only looks normal in size is counted.

## Bonde sales check

The mark is the answer of the existing `sepa.buyable_verdict._bonde_pillar`, the one behind the SEPA Analysis page. No second
pass rule exists. **Sales Confidence** is this app's own 0–100 score (`sepa/sales.py`), not his, and it has not been shown to
rank returns. 0 is a real score; no score prints "unknown".

Source order: the mark stored on the latest scan row; else the cached fundamentals through the same function; else no data. When
the two disagree, the scan's mark is shown and the other read is named.

| state | meaning |
|---|---|
| pass / fail | the function's own answer |
| pending | no sales score yet |
| stale | the read is 16 days old or more, or a newer cached read disagrees with the scan, or the latest quarter ended more than 157 days ago |
| unknown | no data, no date, or quarters that could not be confirmed a year apart |

Only `pass` is a pass. A stale old pass prints "stale, was pass", with no tick. The scan day, the day the fundamentals were read
and the quarter's end are three dates, printed apart.

**Default filter: Pass only**, on every section, as he asked. Fail, Pending, Stale, Unknown and All are one tap away with their
counts, an empty section says what the filter hides, and the ticker lookup ignores the filter.

**Passes on a very small or negative year-ago quarter keep the mark**, as on the SEPA page, with a warning and no
year-over-year figure. Leaving them out is his call.

## 📏 High ADR overlap (research only)

A second view of the same tab, on the same address (`view=overlap`). It judges every name with a target on file plus every name on
the 📏 High ADR tab, target or not. ETFs are never judged. A filter on stored numbers: not a setup, not a signal, not measured.

| limit | default | passes when | undecided when |
|---|---|---|---|
| Sales Confidence | exactly 100 | the score on file is the limit | the sales read is pending, stale or unknown |
| ADR, 20 days | ADR 6% or more | BOTH figures reach it: the High ADR tab's own (often days old) and the same formula on our stored bars to the last close | the two fall on different sides; either is missing; the first is 16 days old or more, or undated |
| price | price under $15 | under it | no price, or its scale is in doubt |
| market cap | market cap under $2B | under it, by the stored figure, with its read day and age | none on file, undated, or read over 90 days ago |
| price against target | price at most 50% of the mean target | at or under it | no price, no target copy, a failed or empty copy, a copy over 90 days old or undated, or the name is held out |

"Change the limits" changes any of the five, and picks the mean or the median target. A value the server cannot use is named "not
used" and the default stands.

Each limit reads pass, fail or **unknown**. The split record is a sixth line that never passes and never fails: "no split on
record, not proven", or unknown.

| list | who |
|---|---|
| Limits met, split basis not proven | all five known and met, and no split on record in the window read |
| Undecided: something is missing | nothing known fails, and at least one value is unknown; the missing ones are named |
| counted only | at least one known limit is missed; the ticker lookup names which |

A day still to come (market cap, ADR or target copy) is undecided too. A price that would print as its own limit prints every digit:
"$14.996" under $15, never "$15.00".

An unknown is never a pass and never a fail. High ADR names without a target stay in, so they show as undecided and do not vanish.
The latest single-firm action is printed beside the target with its age, and moves no name between the lists. The target's currency
is always "not on file". The band, rating, sales and sort controls do nothing here, so they and their two head lines are not shown.

## Company facts and news claims

Two blocks, never mixed.

**"Business-risk facts on record"**, for every signed-in user. What the app already stores, each with its own date and source: target
cuts · share count over a year · SEC filings that can add shares · cash flow over four quarters · debt and cash · an 8-K with Item 3.01.

- **Target cuts and splits.** A change that may be a split is named with the split's ratio and day and is not counted. With a split on
  record from 90 days before our copy to the copy day, and no cut left, the line reads unknown, never "no cut": a reverse split can hide one.
- **Item 3.01** is the 8-K item for a notice of delisting, a missed listing rule, or a transfer of listing. When the SEC list on file holds
  one it is printed with its day. That list keeps only some filings, so without one the line reads "not checked by this app", or unknown
  when the list is over 7 days old. It is never "none".
- Litigation and going-concern notes are not checked by this app, and the block says so.

- A fact is a dated value, not a warning: no colour, score or warning word, whatever its size.
- "None" is said only when the record was really read and is not old: 90 days for broker actions, 7 for the SEC list, 157 for the
  quarter. Else it reads "unknown: the record is old", with its day. A read day still to come is unknown too.
- Filings are classed by form and date; the documents were not read. A prospectus can be for debt.
- An empty record does not show that a risk is absent.

**"News claims on file (yours only)"**, for the readers of the 🧾 reports alone, by the same check (`_news_fud_reader`). For everyone
else the field is not in the answer at all. No line calls a claim FUD: each prints the report's own verdict, its stored label, the
report's day and writing time, and up to three of its source links. Claims the report confirmed are listed apart, because a confirmed
dilution or target cut is an event and not sentiment. The report did not open every link, and the block says that too. It filters
and sorts nothing.

**It is not a news check.** The reports test market-wide claims, and a claim can lift a name as well as hit it. "No stored report
names it" is not proof of no bad news. The negative-news screening he asked for is done outside this feature.

## What is unknown

- Whether stocks get to these targets. Not measured.
- The date of any consensus target.
- **Target coverage**: no count of price-target analysts is on file. The number printed is analysts with an EPS estimate, a
  different set, and is worded so.
- **The split basis of every name.** The dates of the individual targets are not on file.
- A split further back than the record reaches. Records are asked to cover 90 days before our copy, no more.
- How a market cap changed since it was read: the age is printed.
- Litigation and going-concern notes. Delisting notices, unless the SEC list on file holds an 8-K with Item 3.01.
- Whether a target change across a split was a cut, a raise or neither.
- The target's currency: a foreign listing can show a false gap.
- The day a quarter was filed: "filing date unknown".
- The live price guard does not see a split smaller than 1.35x, such as 5-for-4.

Failed target copies, names with no price and held-out names are all listed in the ⓘ fold with their counts.

A name with a rating but no target copy on file is state `no_copy` and reads "target not copied". It is not "no target", which means
our copy was read and holds none.

## The chip

`<AnalystTargetChip>`: rating, target and gap in one served sentence, one request per board. Muted or warning tone, never green.
Nothing on file reads "🔭 no data" on a row and "🔭 no analyst data" on a tile: unknown, not a low rating. A failed read prints
nothing. "?" after the percentage = split unverified.

On now: every tile board (`PatternChart`), 🚀 Explosive Growth, 🎢 High Beta's table, 🇯🇵 BNF, 📐 Chart Patterns, the Dual Momentum page,
🚩 Gajjala's and 📋 All strategies, 🎓 Stock Fessor, 🥇 Luk's.

And, since the follow-up, the 16 boards that were missing: `SessionBoard`, `EmaFramesBoard`, `HoldingsBoard`, `BondeBoard`,
`SupportLevels`, `SignalLabBoard`, `PotusBoard`, `OvernightGappers`, `LongTermBoard`, `HottestSectors`, `HotPullbackBoard`, `GntBoard`,
`OversoldTab`, `HighAdrTab`, `FilingsTab`, `pages/Catalysts`. Support Levels, POTUS and 9 EMA print it in their head, so `'analyst'` is in
their outer-chip list and the tile below does not print it twice.

`AT_OWED` in `scripts/contracts.mjs` is empty: every tab mounts the chip or is exempt in writing (📰 News, 🎬 Replays, 🧱 Order Flow,
👀 Gajjala's Watch, and this tab).

## What is still missing

- **The chip on 👀 Watch List and 📈 Antonacci.** Neither tab is on this branch. The row chip (`AnalystTargetRowChip`) is built and tested
  but not mounted; the patch to apply once those PRs land is
  `docs/chart_maps/analyst_chip_watchlist_antonacci_patch_2026_12_27.md`. They need NO entry in an outer-chip list: their charts are
  drawn `chartOnly`, which prints no chips.
- Any proof of a split basis; the count, dates and currency of the targets in the average.
- Litigation and going-concern notices, and a full check for delisting notices.
- A target copy for the High ADR names that have none, business figures for the names without a stored statement, and split records that
  reach 90 days before our copy for every name.

NOT built, each needs his yes: any new provider read or writer for the gaps above, refreshing the old target copies, and a history
store (`docs/research/analyst_target_history_proposal_2026_12_27.md`).

## Tests

Backend: `test_analyst_targets_{math,sales,fud,risk,overlap,tab,paging,readonly}_2026_12_27.py`. Frontend: `lib/analystTargets*.test.ts`,
`hooks/useAnalystTargets.test.ts`, `components/AnalystTarget*.test.tsx`, `components/analystChip.boards{A,B,C}.test.tsx`,
`pages/ChartMaps.analystTargets.test.tsx`, `lib/newFeatures.analyst_targets.test.ts`. `components/AnalystTargetsTab.fixture.test.tsx`
renders the server's own pinned answer; `AT_REAL_PAYLOAD=<file>` runs it on a real one. Contracts: "🔭 Analyst Targets (2026-12-27)".
