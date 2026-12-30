# Daily Shortlist at the top of the Watch List (2026-12-30)

Ajay, 2026-12-30: "Daily Shortlist at top of Common Watch, non-evicting: mirror actual timestamped chat report, not latest scan or
fabricated tickers, grouped Luk Watch/Buy/Short, Gajjala Watch/A+, Antonacci strict vs legacy, Minervini Short Term, previous
runners. Persist date/time/history, freshness/source, trigger/stop/target where present, deep chart links. Keep Ajay 18/18
personal slots untouched."

**Display only. Not a buy list. Owner only.** The page shows a stored chat report as it was sent. Nothing is scanned, priced,
ranked or filled in, on the way in or on the way out. His 18 names, the Watch caps, alerts and orders are not read or written.

**Saving is off.** `WRITES_ON = False` in `backend/daily_shortlist/constants.py`. Until he turns it on, every report sent is
refused and the page says "No report stored yet. Saving is off."

## Where
- Page: `/chart-maps?tab=gajjala_watch`, above the subview tabs, once for all of them. Open at first, his choice is remembered.
  Closed when he lands from an alert (`?focus=`), so it cannot push that card down.
- Backend: `backend/daily_shortlist/`. Routes: `GET /chart-maps/daily-shortlist` (`?report=<id>` for an older one) and
  `POST /chart-maps/daily-shortlist/report`. Both are the primary owner's alone: 401 signed out, 404 for everyone else.
- Store: Mongo `daily_shortlist_reports`, one document per report, `_id` = the report time in UTC. Insert only. Nothing changes,
  removes or expires a stored report, so a new one never pushes an old one out. The page lists the newest 60 and says the total.
- Frontend: `components/DailyShortlist.tsx`, `lib/dailyShortlist.ts`, `hooks/useDailyShortlist.ts`. It only reads.

## What is on screen
- The report's time and source, "Not today's report." when its ET date is not today, the data time, and the time we received it.
- Nine groups, always all nine: Luk Watch / Buy / Short, Gajjala Watch / A+, Antonacci Strict / Legacy, Minervini Short Term,
  Previous runners. An empty group says "none". "not mentioned, says the sender" means the sender marked it so.
- Each name with the report's own words and its trigger, stop and target where the report has them, character for character.
  The name opens its SEPA page; Chart opens that page's Chart tab.
- "Report as sent": the full text, closed at first. "Earlier reports": the older ones.

## What is checked, and what is not
Checked: every name, number, group note, group source, group time and the data time must be in the report's own text. If one is not, the whole report
is refused. This is what stops a made-up ticker.

**Not checked. Compare with "Report as sent":**
- **The report time and the source are the sender's word.** The received time is ours.
- **The check cannot see a name left out, or one put in the wrong group.** "not mentioned" is the sender's word too.
- The check proves a number is in the report, not that it belongs to that ticker. A "no" or "not" cut off right in front of a
  phrase is refused; other wordings ("without a confirmed A+") are not seen.
- A tab left open past midnight ET shows "Not today's report." only after he leaves it and comes back (refocus). There is no timer.
- A ticker that is also a word (`ON`, `A`) can match ordinary text.

**Words the sender cannot place go in that group's `note`, unchanged.** In his sample "BB extended" is such a note under Luk
Watch: no BB row, no link, because the text does not say whether BB is the ticker.

## The POST body
JSON, at most 65,536 bytes. Exactly these keys; an unknown or missing one is refused. All nine groups must be there; an empty
one is sent with `"rows": []`. Prices are text, as written: `"28.60"`, not `28.6`.

| Key | What |
|---|---|
| `v` | `1` |
| `reported_at` | the report's time with its offset, e.g. `2026-12-30T08:10:00-05:00`. Not later than now |
| `source` | who or what wrote it |
| `data_as_of` | the time of the data as the report says it, or `null` |
| `raw_text` | the full report, unchanged, at most 20,000 characters |
| `groups` | `luk_watch`, `luk_buy`, `luk_short`, `gajjala_watch`, `gajjala_aplus`, `antonacci_strict`, `antonacci_legacy`, `minervini_short_term`, `previous_runners` |

One group, with made-up names:
```json
{
  "stated": true,
  "note": "thin volume",
  "source": null,
  "as_of": null,
  "rows": [{"symbol": "ZZBB", "words": "over the base", "trigger": "28.60", "stop": "27.10", "target": "31.25"}]
}
```
`stated` is `false` when the report does not mention the group; it then has no rows. In a row only `symbol` is required.
At most 60 rows in a group and 280 characters in a short text. Over a limit is refused, never cut.

### Send one report
Write the body to `report.json`, then:
```bash
curl -s -X POST -H "Content-Type: application/json" -H "X-User-Email: <owner>" --data-binary @report.json http://127.0.0.1:8000/chart-maps/daily-shortlist/report
```
The answer names what happened. With saving off it is always `off`.

| Answer | Meaning |
|---|---|
| `stored` | saved |
| `already` | the same report is there already |
| `conflict` | a different report has this time. Nothing was changed |
| `bad_shape`, `bad_time`, `bad_symbol`, `duplicate`, `not_in_report` | refused, with the reason. Nothing was saved |
| `off` | saving is off. Nothing was saved |
| `error` | the store did not answer |

A mistake in a stored report is fixed by a new report with its own time.

The two test files `frontend/src/test/fixtures/daily_shortlist*.json` are **not real reports**. The 08:10 in the first one is
made up. Never import them.

## What the page says
| State | When | On screen |
|---|---|---|
| ready | a report is stored | the newest by its own time, also when it is old |
| empty | nothing stored | "No report stored yet.", and "Saving is off." while it is |
| not_found | an unknown `?report=` | "That report is not stored." and the list of earlier ones, never another report |
| error | the store did not answer | "The report could not be read." |
| off | `SERVE_ON = False`, or not the owner | nothing |

A part the page cannot read fails the whole answer. It never shows a shorter list.

## Switches (`backend/daily_shortlist/constants.py`)
| Switch | Ships | Effect |
|---|---|---|
| `SERVE_ON` | True | False: the page draws nothing |
| `WRITES_ON` | **False** | True: the owner's POST saves reports |

To turn saving on: set `WRITES_ON = True`, change the ✨ entry that says it is off and the pins that hold it off (the page
contract and the guard test), then deploy the api and the frontend.

## Tests
- `backend/tests/test_daily_shortlist_*_2026_12_30.py`.
- `frontend/src/lib/dailyShortlist.test.ts`, `components/DailyShortlist.test.tsx`,
  `components/CommonWatchBoard.shortlist_2026_12_30.test.tsx`, `lib/newFeatures.daily_shortlist.test.ts`, and the contract
  "Daily Shortlist (2026-12-30)" in `frontend/scripts/contracts.mjs`.

## HIS CALL
"Built" = what ships unless he says otherwise.
1. How does a report get in? Built: he, or a Claude session on his word, sends it to the owner-only POST. Not built: a paste box on
   the page, a write tool for Dot, a token so ChatGPT can send by itself.
2. Turn saving on (`WRITES_ON`)? Built: off.
3. Required: the report time with offset, the source, the full text and all nine groups (built). Is storing the full chat text,
   and showing it to him in a closed fold, fine? Without it the made-up-ticker check is gone.
4. What do the bare numbers mean, as in "SAIL 28.60": the trigger, or the price then? Built: shown as written, not called a trigger.
5. "no confirmed A+": about Minervini, Gajjala, or all? Built: a note on Minervini. Gajjala A+ and Antonacci Strict are not in his
   sample, so they read "none", "not mentioned, says the sender".
6. How long are reports kept? Built: all of them, for good. The page lists the newest 60.
7. Which report is on top? Built: the newest by its own time, also when it is old, marked "Not today's report." Or show nothing?
8. Corrections. Built: a stored report never changes; a fix is a new report.
9. Open or closed at first? Built: open, remembers his tap; closed when he lands from an alert.
10. The Chart link. Built: the ticker page's Chart tab. The full chart page instead, once that is merged?
11. Should Dot be able to read the reports back? Not built.
12. The real 2026-12-30 morning report needs its real time and text before it can be stored.
13. "BB extended": the ticker BB, or Bollinger Bands? Built: neither, the two words as he wrote them. If it is the ticker, the
    sender sends it as a row.
