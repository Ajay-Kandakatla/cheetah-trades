# 🥇 Luk alerts (draft): opening range, new names, potential A+ (2026-12-30)

**Ask (Ajay via Dot, 2026-12-30):** "implement LUK opening-range breakout alerts, intraday new watchlist additions, and
potential A+ forming alerts … without duplicating detectors … no relaxed A+ gate … Keep potential/observations separate from
confirmed A+, preserve first-15min Gajjala restriction, no orders, no new provider traffic without approval."

## Status

| Part | State |
|---|---|
| Recorder (`backend/chart_maps/setup_watch/`) | built, **shadow: records only** (`LUK_ORH_NOTIFY_MODE = "shadow"`) |
| Cron container, where the recorder runs | recording starts only when cron and api are rebuilt, after the close; nothing rings |
| Luk tab | the draft list, "Recorded only. Nothing is sent to your phone." |
| Draft list with the exact message text | built; fills from the first pass that records |
| Sender for a confirmed opening-range A+ | built, **never called in shadow**; needs notify mode and an age limit, both unset |
| Phone alerts for potentials and new names | **not built** (Q5) |
| Anything faster than the 5-minute pass | **not built** (Q3) |

It reads what the two engines already stored. No detector, stop, cap or A+ rule is changed or copied. No order path. Provider
requests added: 0. `LUK_PUSH_MODE` stays "shadow".

**2026-12-30, shadow by his word.** Ajay, 07:47 CT: "AFTER-CLOSE ORH SHADOW ONLY … LUK_ORH_NOTIFY_MODE="shadow" only, no
pushes, no extra provider traffic, leave undercut recorder and existing global LUK_PUSH_MODE unchanged."

- **Does:** after each 5-minute Luk pass, keeps its own records in `setup_watch_events`, each with its time and a draft of
  the message, and shows them on the Luk tab (you only).
- **Does not:** ring or call a sender, ask a provider for anything, place an order, change an A+ rule, or change what the
  Luk pass stores. `LUK_UNDERCUT_ON` stays off. No age limit is set, so a send has a second lock.
- "notify" is a separate word from him.

## How late it is

Candle close to record written, shadow records 25 Nov to 29 Dec 2026:

| Candle | n | median | p90 | max |
|---|---|---|---|---|
| 1-minute (closes 09:32 to 09:35) | 248 | **253 s** | 272 s | 275 s |
| 5-minute (closes 09:40 to 10:30) | 79 | **76 s** | 88 s | 103 s |

- A 1-minute break is normally first seen by the 09:36 pass. That is the data path switched off on 2026-11-25 ("Kill the
  alerts on 1 min time frame they are not reliable").
- The price can cross up to 60 s (1-minute) or 5 minutes (5-minute) before its candle closes. That is on top.
- A skipped pass adds 5 minutes. The phone adds its own delay: median 1 s, p90 about 290 s, over the last 400 Gajjala pushes.

What an age limit would let through, 537 records over 40 sessions (2 Nov to 29 Dec). "Price ok" = the pass price was above the
trigger and within 3% of the low of day.

| Limit | records | 1m / 5m | price ok | a session |
|---|---|---|---|---|
| 90 s | 113 | 16 / 97 | 17 | 0.4 |
| 120 s | 147 | 20 / 127 | 24 | 0.6 |
| 180 s | 185 | 55 / 130 | 30 | 0.8 |
| 330 s (the engine's own) | 530 | 400 / 130 | 93 | 2.3 |

Re-run, outside 09:30 to 16:00 ET. It only reads:

```bash
docker exec -i -w /app cheetah-market-app-api-1 python - < backend/scripts/setup_watch_latency_probe.py
```

## States

| State | Meaning | On the list |
|---|---|---|
| Opening range forming | not broken yet, his first 60 minutes still open | dashed chip, "not A+" |
| Confirmed A+ | the engine's own call on that pass, first seen inside the engine's own age limit (330 s) | solid chip |
| Broke before we saw it | the name joined late, or a read was missed | outlined chip, "late"; the group is closed by default |
| Window over | never took out the high in his first 60 minutes | under "No longer forming" |
| Other setups forming | Luk pullback or inside day; Gajjala building or armed | dashed chip, "not A+" |
| New on a list | joined Luk's list or Gajjala's board since 9:30 | "new" |

- One row per name and setup, at its furthest state. Stored numbers carry their time; when the latest read differs, both show.
- One record per session, name, setup and state. It is never re-armed and never upgraded from late.
- A break past 3% of the low, or with a stop too wide, is not A+. It is counted in one line and gets no record.
- **Starting list.** What is on a list at the first read, or after a restart or a gap over 580 s, is not "new". Each list
  keeps its own start, so one missing list cannot flood the page later.
- A Luk name counts as new only once it is screened on daily bars.
- "Daily screen not judged" and "half-ADR not judged" are printed on the row. They never turn into a pass or a fail.

**2026-12-30, after the replay of 28 Dec.** Recorder still off; no A+ rule, switch or phone path changed.

- **An old break is no longer stored as an A+ entry.** On a thin name the break candle stays the latest one, so the engine
  can still say A+ long after it. One name broke at 10:05, was first read at 11:31, and was stored as "Opening range A+
  entry". Now an A+ first seen past the engine's own limit (`gajjala.alerts.max_entry_age_sec(LUK)`, 330 s) is "broke
  before we saw it". One seen inside the limit is unchanged.
- **"Broke before we saw it" is closed by default.** At least 90 rows on 28 Dec. Names often join because they have already
  run, so the group is hindsight. Its count stays visible.
- **No quick off switch.** Turning the recorder off takes a constant change and a cron and api rebuild. `LUK_ENABLED=0` stops
  the whole Luk pass.

## What a send needs

All of these, for a confirmed opening-range A+ only:

1. Notify mode, and an age limit chosen.
2. Seen inside that limit, on a normal cron pass (not a board re-read, not a replayed clock, not a pass over its time budget).
3. Daily bars on file for the name.
4. A last trade newer than the candle, above the trigger, within 3% of the low of day.
5. A break in regular hours on an open day.
6. The older Luk route not live, so one A+ cannot ring twice.
7. Not in Gajjala's first 15 minutes when the name is also on his board, or when his board could not be read.
8. No earlier send for that name this session.
9. Still inside the limit when its turn comes: the age is read again right before each send. Too old by then: stored as
   "held: too old at send (N s)", not sent, never retried.

Then the existing sender's own checks: your "Luk's A+" toggle, quiet hours, closed day.

**Never sent from here:** forming, potentials, new names, "broke before we saw it", window over, and anything of Gajjala's.
His alerts stay on their own route.

## Volumes per session

22 to 29 Dec 2026, five sessions, one of them the short day of 24 Dec.

| | before 9:30 | regular hours |
|---|---|---|
| New on Luk's list, screened on daily bars | 7 to 79 | **10 to 30** |
| New on Luk's list, never screened while listed | 199 to 336 | 247 to 433 |

| | a session |
|---|---|
| New on Gajjala's board, all day | 37 to 47 |
| Gajjala first building, all day | 39 to 72 |
| Gajjala first armed, all day | 17 to 29 |
| … of both, first seen 9:30 to 9:44 | 0 to 6 |
| Luk forming, any setup, per pass | median 6, max 31 (22 Dec; the other days peak at 22 or less) |

- "Screened" is a proxy: the name's daily facts were stored by that pass.
- 153 shadow opening-range A+ from 16 to 29 Dec (9 sessions): **32 had no daily bars**; 30 passed the price rule; none did both.
- 17 of the 153 were seen before 09:45 on a name also on Gajjala's board that day; 4 of them passed the price rule.

## Tested before: no edge shown

19 sessions, 16 Nov to 11 Dec 2026, names already on the board when they broke the opening range, 271 breaks: **−0.15% a trade
on average**, 35% winners, 53% stopped, 95% CI −0.80 to +0.53. This list records and times. It does not make the setup better.

## Before turning sends on

Recording only (option B) is the shipped mode; it needs cron and api rebuilt. Sending needs **all** of this:

1. An age limit chosen, one week of recordings read, your "Luk's A+" toggle on (it is off on 3 of 4 devices), cron and api rebuilt.
2. The six sentences that say nothing is ever sent, changed: `luk/tab.py` (two), `luk/ledger.py` (two), `luk/playbook.py`,
   `luk/aplus_rows.py`. A test stays red in notify mode until they are.
3. The per-row words in `luk/ledger.py` and `luk/tape.py`: the older route still stores a "never sent" record for the same A+,
   so those rows must look up this route's send. Old rows keep their words.
4. The `push/hooks.py` note and the `luk_setup` text on the notifications page.

## Your calls

| # | Question | Now | Options |
|---|---|---|---|
| Q1 | **Turn it on?** Needs a cron and api rebuild | **B**, his word 30 Dec 07:47 CT | **A** off. **B** record only, 0 provider requests; suggested first. **C** send, limit 120 s: in practice 5-minute breaks, up to about 0.6 a session. **D** send, limit 330 s: up to about 2.3 a session, mostly 1-minute breaks about 4 minutes late, the kind you killed |
| Q2 | Age limit | none, so nothing is sent | 90, 120, 180 or 330 s, table above |
| Q3 | Faster source? | not built | (a) one extra read a minute, 09:32 to 09:35, for the 40 listed names: about 160 more requests a day, about 40 s after the candle (estimate). (b) the one shared live feed: no new connection, seconds instead of minutes (not measured); 14 of 47 screen names were not on it at the last check; its candles need a check against the provider's |
| Q4 | Your phone toggle | "Luk's A+" off on 3 of 4 devices | on, needed for C or D |
| Q5 | Ring potentials, forming or new names? | drafts only | needs a new alert type |
| Q6 | Cooldown, second ring | one send per name per session | a cooldown does nothing until a second type can ring |
| Q7 | Breaks that are not A+ as rows of their own? | counted in one line | their own group |
| Q8 | Send an A+ with no daily bars yet? | held, and the row says so | send with that line. 32 of 153 since 16 Dec |
| Q9 | Require 5% room to supply? | not required | add it: fewer sends |
| Q10 | "Within 3% of the low" on the live price | required | without it, almost 5 times as many at 330 s |
| Q11 | Which boards? | Luk and Gajjala | Luk only; Growth or Golden Cross later |
| Q12 | Show it to Dot (MCP)? | no | a new event type and its tests |
| Q13 | Keep records how long? | 30 days | forever |
| Q14 | On both boards, 9:30 to 9:45: may it ring as Luk? | held until 9:45 | allow: 17 of 153, 4 with the price rule |
| Q15 | A real A+ first seen after a gap or restart | "broke before we saw it", never sent | treat a short gap as normal. 3 regular-hours gaps in the last 6 sessions |
| Q16 | Record Luk's pullback and inside-day A+ too? | no, the row points to its card | same record for all three |
| Q17 | Gajjala potentials seen 9:30 to 9:45 | recorded at 9:46 with their own first-seen time | drop them |
| Q18 | "Watchlist additions" means which lists? | the engines' boards | also your Gajjala Watch seats or your own Watch List |

## Limits

- It is not a live stream. It moves when the 5-minute pass does, and stops after 16:05 ET.
- After a deploy, restart or gap in market hours, one pass is a new starting list.
- The api and cron can run different settings after a partial release. The list says when they do.
- Merge this branch, never cherry-pick or rebase it: one of its tests reads the range from `96606568`.

## Files and tests

- `backend/chart_maps/setup_watch/`, route `GET /chart-maps/setup-watch` (you only), collection `setup_watch_events`.
- `frontend/src/components/LukAlertsDraft.tsx`, `frontend/src/lib/setupWatch.ts`, `frontend/src/styles/lukAlertsDraft.css`.
- `backend/scripts/setup_watch_latency_probe.py`, `backend/tests/test_setup_watch_*_2026_12_30.py`,
  `frontend/src/components/LukAlertsDraft.test.tsx`, `frontend/src/lib/setupWatch.test.ts`. Synthetic rows only.
