# 🔬 Research Watch List tab (2026-12-28)

Dot, for Ajay, 2026-12-28: "a separate BNF-style shared Watch List that he and Dot can both use" · "Pins survive daily ranking or
filter changes until explicitly archived" · "a place he and Dot can reference, add to and revisit, not another transient shortlist".

🔴 Outside Gajjala's playbook. **Research only. Nothing here is a gate, a rank, an alert, a push, a lane or an order, and nothing
here is measured.**

Address once deployed: `https://pounce.ajaykandakatla.dev/chart-maps?tab=research_watch`. Right after 🔭 Analyst Targets.

## What is on and what is off

| part | state |
|---|---|
| The tab and its read | Built. Only the primary owner reaches it |
| Adding, editing, archiving | Built, **switched off** by one constant: `store.WRITES_ON = False` |
| The names Dot sent | Checked and kept in a private file outside git. **Not in the list: not imported** |
| Dot's reader | Built and tested, **not registered** in the MCP |

Until the import or the switch, the tab opens empty and says "Nothing is pinned yet."

**No ticker of the list may appear in git**: not in code, tests, fixtures, docs or the ✨. Tests use made-up names (`ZZ…`).
`scripts/contracts.mjs` reads every file of this feature and fails on any other short upper-case word that is not on its list of
ordinary words. It holds no list of real tickers and says so.

## Pins

A **pin** is one name in one group. The same ticker in two groups is two pins. A pin holds the reason, the day it was added, the
latest review and, for a pin that came from a scan, which scan. It never holds a price, a target, a mark, an address or a position.

- It stays until the owner archives it. No scan, filter, missing price or failed rule removes or moves one.
- Archiving flips a status. The document stays, and adding the name again brings it back with its first added date.
- Nothing is deleted: there is no DELETE route and no code path that removes a document.
- Order in a group: rank, then the day added, then the ticker. No market number is in it.
- Limits (constants in `store.py`): 200 names, 40 groups, 2,000 pin documents. A reason holds 280 characters, a note 500, a theme's
  name 60. A longer text is refused, never cut.
- A ticker our stores do not know is accepted, labelled, and never swapped for another one.

Two new collections, `research_watch_pins` and `research_watch_groups`. They are not the personal watchlist, not 👀 Gajjala's Watch,
not Common Watch, and nothing about positions reads or writes them.

## The "now" label

Are the rules of the Dec 26 cohort met today?

| part | pass |
|---|---|
| price | under $15, last stored close |
| ADR, 20 days | 6% or more on both of our figures |
| Bonde sales check | pass, the same mark as on 🔭 Analyst Targets |
| ETF class | the stored record says it is not an ETF and has a day, **and** the stored company record names a sector. Its age has no limit |

Any known miss = "Not qualified now". No miss but something unknown = "Cannot tell now". Unknown is never a pass. A pass on a weak
revenue base stays a pass, and the words "weak revenue base" are always printed. The label carries its days (close, scan).

**It is a label. It never filters, orders, archives or moves a pin.** What was true on the day of the source scan is a separate
line. The strict filter of the 📏 High ADR overlap is a third one; an ETF is not judged there.

The scan is read from the archive in Mongo (`scan_runs`, `candidate_snapshots`), and only a run whose rows are all there is used.
A run stamped later than now is passed over for the older complete one. So the tab and Dot's reader give the same answer.

## Parts

| part | file |
|---|---|
| the store, the only module that writes | `backend/research_watch/store.py` |
| the shape of the private seed (pure) | `backend/research_watch/seed.py` |
| reads beside a pin (finds only) | `backend/research_watch/read.py` |
| the "now" label, the ETF class, the strict filter for one name (pure) | `backend/research_watch/qualify.py` |
| the tab's answer | `backend/research_watch/tab.py` |
| Dot's reader | `backend/research_watch/brief.py` |
| routes | `backend/research_watch/api.py`: `GET /chart-maps/research-watch`, `POST /chart-maps/research-watch/edit` |
| the tab | `frontend/src/components/ResearchWatchTab.tsx`, `ResearchWatchCard.tsx`, `ResearchWatchEdit.tsx`, `lib/researchWatch.ts`, `styles/researchWatch.css` |

Price, target, ADR, sales, split and risk values come from the 🔭 engine (`backend/analyst_targets/`), with the same words and the same
cards. **The list itself reads stored data only: it calls no provider,** reads no file and keeps nothing in memory. One answer is one page
of up to 25 pins, under 500,000 bytes.

**A card's chart is a separate read.** It uses the app's shared chart service (`GET /chart-maps/card-charts`), unchanged: one read can call
the price provider once, and the chart can end with today's live bar. So a card can print a stored close above a chart that ends later.

**Cost of the archived view.** Every page of it looks up all active names and all archived names of the open group, not only the 25 shown.
The 200-name limit covers active names only, so at the 2,000-document limit one page can look up up to 2,000 names. The number of reads stays
the same. Accepted: the list is nowhere near that size.

## Who can open it

Only the primary owner, through the check that exists already (`require_primary_admin`): 401 without a login, 404 for everyone else,
co-owners too. On the page the tab is hidden from a loaded account that is not the owner, in the strip and for the link; such a link
lands on the first tab and asks the server for nothing. A 404 prints "Nothing to show here."

The news claims of the stored reports are for the owner's view of the tab only. Dot's reader never carries them.

## How Dot can propose a name

Dot's MCP is read-only, so Dot cannot add. A link fills in the form:

`/chart-maps?tab=research_watch&rw_add=TICKER&rw_group=group_key&rw_reason=text`

It sends nothing. The owner taps Add. It works only while saving is on. The three parameters leave the address when the form closes or
he changes tab.

## What is unknown

- Whether pinned names do better than others: not measured.
- The date of a target, its currency, and how many analysts gave one: the provider does not say.
- The ETF class on the day of the source scan: it was not archived.
- The "20% or more under target" words of the source scan come from target copies that the app overwrites, so they cannot be worked out
  again later.
- Pinned names outside the scan are not refreshed on a schedule. Their values age, and each prints its day.

## HIS CALL (built with the default)

| # | question | default |
|---|---|---|
| 1 | Turn on saving (two new collections, written only on a tap)? | Off: `WRITES_ON = False` |
| 2 | Import the private seed (78 pins, 77 names)? Separate from #1 | Not imported; `docs/research/research_watch_import_proposal_2026_12_28.md` |
| 3 | Who can open the tab? | The primary owner only |
| 4 | May Dot read it through the existing `list_board`? | Reader built, not registered; `docs/chart_maps/research_watch_mcp_patch_2026_12_28.md` |
| 5 | May Dot see the news claims? | No, dated company facts only |
| 6 | How should Dot's names get in? | The filled-in link above; a write tool would be a new permission |
| 7 | **First to answer.** One theme name he gave is a company with two share classes, not a ticker. **A:** keep it as he wrote it, all values unknown, with a note naming both classes. **B:** pin class A, the only class in our stores, showing what he asked for | A, provisional, **not decided**; B is one line of the private seed |
| 8 | One theme name trades over the counter and is in none of our stores. Keep it? | Kept, all values unknown |
| 9 | One theme name is a US-listed foreign share whose bars are not refreshed nightly. Fine? | Yes, dates shown |
| 10 | The "now" rules: the four of the Dec 26 cohort, on every pin, themes too? | Yes |
| 11 | ADR now: must both figures reach the limit? The cohort used one | Both |
| 12 | Limits: 200 names, 40 groups? | Yes |
| 13 | Name and place: "🔬 Research Watch List", after 🔭? | Yes |
| 14 | Opens on cards, first group open? | Yes |
| 15 | Price in words: last stored close, or live too? The card's chart can already end with today's live bar (#20) | Stored close, dated |
| 16 | Reasons for the named watches and the themes were not given. Use a plain "kept from the discussion" and "theme pin" text? | Yes; edit any later |
| 17 | Pinning a name again keeps its first added date? | Yes; the later day is kept too |
| 18 | Where the pull request sits | Stacked on #42 |
| 19 | The app's shared ETF reader stores "not an ETF" even when the provider answered nothing. Fix it for every board, as its own change? | Not touched; this tab reads such a record as unknown |
| 20 | Should the chart stop at the last stored close? | No: the app's shared chart as it is, which can end with today's live bar |

## Tests

`backend/tests/test_research_watch_{store,seed,tab,brief,api,guard}_2026_12_28.py`, with the served answers in
`backend/tests/fixtures/research_watch_served_2026_12_28.json` · `frontend/src/lib/researchWatch.test.ts`,
`lib/newFeatures.research_watch.test.ts`, `components/ResearchWatch{Tab,Card,Edit}.test.tsx`,
`components/ResearchWatchTab.fixture.test.tsx` (the served answers through the real component), `pages/ChartMaps.researchWatch.test.tsx`
(the owner check in both places) · `scripts/contracts.mjs`: "🔬 Research Watch List (2026-12-28)" and "🔬 Research Watch List: no real
ticker in git (2026-12-28)".

## Not built, on purpose

The import tool · the MCP registration · any refresh of bars, caps, targets or splits for pinned names · sorting or filtering inside a
group · renaming or removing a theme · editing by a co-owner · a history view (the store keeps the last 50 changes of a pin) · a
search-box entry · any performance figure.
