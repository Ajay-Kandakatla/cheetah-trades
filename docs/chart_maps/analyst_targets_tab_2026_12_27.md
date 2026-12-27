# 🔭 Analyst Targets tab + analyst chip (2026-12-27)

Ajay 2026-12-27: "get me a list of stocks that have high analyst rating vs they are not per analyst rating yet? create a
tab for me in chart maps like Gajjala… We already have analyst rating in our app… Also to explosive growth and High BETA
and BNF and all the other tabs add the actual analyst rating." Then: "MAKE SURE they have bonde sales check mark" and
"Add a bonde score as a column".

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
| sales check, FUD report status | `backend/analyst_targets/sales.py`, `fud.py` |
| the list, the quotes, both answers | `backend/analyst_targets/tab.py` |
| routes | `backend/analyst_targets/api.py`: `GET /chart-maps/analyst-targets` (tab), `GET /chart-maps/analyst-targets/map` (chip) |
| tab | `frontend/src/components/AnalystTargetsTab.tsx`, `AnalystTargetCard.tsx`, `AnalystTargetChart.tsx`, `lib/analystTargetsTab.ts` |
| chip | `frontend/src/components/AnalystTargetChip.tsx`, `hooks/useAnalystTargets.ts`, `lib/analystTargets.ts` |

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
both within 90 days, and a checked split basis.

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
| main list | split basis checked, both dates within 90 days |
| action old | split basis checked, latest single-firm action older than 90 days or none on file |
| copy old | split basis checked, our copy older than 90 days |
| research only | split basis NOT checked, whatever its dates |

The last three start folded with their counts showing. Names whose split basis we could not check are never inside a band's
main count; they are counted beside it. Two groups are held out of every band: a split on record after the latest
single-firm action, and a price scale that does not line up. A price ratio can flag a scale problem. It cannot prove a split.

The main list is short, and can be empty. That is the honest answer; no cutoff was widened to fill it.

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

## FUD reports

Only the readers of the 🧾 FUD reports get this line, by the same check (`_news_fud_reader`). For everyone else the field is not in
the answer at all. It shows which stored report names a ticker, with the report's date and a link. It filters and sorts nothing.

**It is not a news check.** The reports test market-wide claims, and a claim can lift a name as well as hit it. "No stored report
names it" is not proof of no negative news. The negative-news screening he asked for is done outside this feature.

## What is unknown

- Whether stocks get to these targets. Not measured.
- The date of any consensus target.
- **Target coverage**: no count of price-target analysts is on file. The number printed is analysts with an EPS estimate, a
  different set, and is worded so.
- The split basis of the research-only names, until their split record is read again after our copy.
- A split in the 90 days before our copy but BEFORE the latest single-firm action: it passes the check. Known gap, his call.
- The target's currency: a foreign listing can show a false gap.
- The day a quarter was filed: "filing date unknown".
- The live price guard does not see a split smaller than 1.35x, such as 5-for-4.

Failed target copies, names with no price and held-out names are all listed in the ⓘ fold with their counts.

A name with a rating but no target copy on file is state `no_copy` and reads "target not copied". It is not "no target", which means
our copy was read and holds none.

## The chip

`<AnalystTargetChip>`: rating, target and gap in one served sentence, one request per board. Muted or warning tone, never green.
Unknown says "no analyst data"; a failed read prints nothing. "?" after the percentage = split basis not checked.

On now: every tile board (`PatternChart`), 🚀 Explosive Growth, 🎢 High Beta's table, 🇯🇵 BNF, 📐 Chart Patterns, the Dual Momentum page,
🚩 Gajjala's and 📋 All strategies, 🎓 Stock Fessor, 🥇 Luk's.

## Owed: the second PR

He asked for "all the other tabs", so this is deferred, not dropped.

- 16 boards: `SessionBoard`, `EmaFramesBoard`, `HoldingsBoard`, `BondeBoard`, `SupportLevels`, `SignalLabBoard`, `PotusBoard`,
  `OvernightGappers`, `LongTermBoard`, `HottestSectors`, `HotPullbackBoard`, `GntBoard`, `OversoldTab`, `HighAdrTab`,
  `FilingsTab`, `pages/Catalysts`.
- 👀 Watch List and 📈 Antonacci, each after its own PR lands on main. Then: mount `<AnalystTargetChip symbol compact link />` in the
  symbol cell and add `'analyst'` to the board's outer-chip list. No backend change.

`scripts/contracts.mjs` holds the 16 in `AT_OWED`. It fails when a listed file already mounts the chip, so the list empties itself.
Written exemptions: 📰 News, 🎬 Replays, 🧱 Order Flow, 👀 Gajjala's Watch, and this tab.

NOT built, each needs his yes: refreshing the old target copies, and a history store
(`docs/research/analyst_target_history_proposal_2026_12_27.md`).

## Tests

Backend: `test_analyst_targets_{math,sales,fud,tab,readonly}_2026_12_27.py`. Frontend: `lib/analystTargets*.test.ts`,
`hooks/useAnalystTargets.test.ts`, `components/AnalystTarget*.test.tsx`, `components/analystChip.boards{A,B}.test.tsx`,
`pages/ChartMaps.analystTargets.test.tsx`, `lib/newFeatures.analyst_targets.test.ts`. `components/AnalystTargetsTab.fixture.test.tsx`
renders the server's own pinned answer; `AT_REAL_PAYLOAD=<file>` runs it on a real one. Contracts: "🔭 Analyst Targets (2026-12-27)".
