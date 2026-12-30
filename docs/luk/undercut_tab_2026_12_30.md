# 🥇 Luk · ⤵️ Undercut subtab (2026-12-30)

**An observation, not a signal. UNMEASURED: nobody has tested whether a reclaim pays.** Read only: it rings nothing, trades
nothing and stores no result.

- List: `/chart-maps?tab=luk&sub=undercut` (Leading and Mediocre sectors)
- Research: `/chart-maps?tab=luk&sub=undercut_lagging` (Lagging sectors, on its own)
- Data: `GET /chart-maps/sector-undercuts` · switch `LUK_SECTOR_UC_ON = True` (display of stored data; it arms nothing)
- The 1-minute strip above it is a separate thing: `undercut_reclaim_2026_12_30.md`

## The ask

Ajay via Dot, 2026-12-30 01:45 CT:

> "build a distinct UNDERCUT subtab within LUK, deep-linkable, using the same existing engine, not a new poller. Default
> discovery universe = the full existing Hot Sectors members in LEADING and MEDIOCRE sectors (rank leading first; mediocre
> only if stock itself demonstrates relative strength and intact uptrend); default exclude LAGGING from LONG undercut view,
> offer explicit separate research filter if useful."

## What ships and what waits

| Part | API + page release | Needs the cron image rebuilt AND `LUK_UNDERCUT_ON` |
|---|---|---|
| Sector list, stored tiers, ranks, strength against QQQ and sector | yes | |
| Slopes, order, spread; approaching, undercut, back above, failed on daily closes | yes | |
| Luk A+ on its own line | yes (the running cron already records them) | |
| Luk's 5-minute close and time | yes, for names the Luk pass reads (228 of 1,750 on 12-29) | |
| Room, volume, invalidation, room ÷ risk, order blocks | yes | |
| 1-minute undercut / back above, first 5-minute close, VWAP from 9:30 | "not computed yet" | yes, only for names the pass loads |
| 1-minute read of the whole sector list | no | **not even then**: bars for 1,000+ names = new requests (Q8) |
| Volume profile | not built: 7 of 1,750 had stored minutes | |

It is yesterday's close during the day. Every line carries its date. It is not a live scanner and not a pick list.

## Which sectors

Hot Sectors stores its first three sectors as Leading and its last three as Lagging, by return against RSP since 2026-06-01.
**That stored tier is the one used.** "Mediocre" is our word for the middle five. Two other readings exist and are printed
beside it, not used:

| Names per reading | Leading | Mediocre | Lagging |
|---|---|---|---|
| **Hot Sectors page (the default)** | **371** | **673** | **636** |
| ETF 50/150 | 1,044 | 258 | 378 |
| 5-day heat | 230 | 648 | 802 |

On closes through 12-29:

| Sector (stored order) | Names | Hot Sectors page | Since 06-01 vs RSP | ETF 50/150 | 5-day heat | rank 5d / 21d |
|---|---|---|---|---|---|---|
| Healthcare | 243 | **Leading** | +13.4 | above both | cold | 10 / 7 |
| Communication Services | 55 | **Leading** | +3.3 | above both | flat | 7 / 1 |
| Consumer Defensive | 73 | **Leading** | +0.1 | above both | flat | 6 / 9 |
| Consumer Cyclical | 204 | middle | −0.5 | above both | flat | 4 / 8 |
| Real Estate | 94 | middle | −4.3 | above both | hot | 2 / 5 |
| Utilities | 53 | middle | −5.3 | above both | hot | 3 / 6 |
| Energy | 83 | middle | −7.0 | above both | hot | 1 / 2 |
| Financial Services | 239 | middle | −8.3 | above both | flat | 5 / 10 |
| Technology | 301 | **Lagging** | −16.1 | under both | cold | 11 / 3 |
| Industrials | 258 | **Lagging** | −16.4 | between | cold | 9 / 4 |
| Basic Materials | 77 | **Lagging** | −18.7 | under both | flat | 8 / 11 |

- **Technology, every semi and AI name, is Lagging under all three.** It is out of the default list by Ajay's written rule.
  The line at the top of the tab says so, with the count.
- The stored tier is slow: it counts from 1 June, so Technology is Lagging although it ranks 3 of 11 over 21 sessions.
- Ranks stored: 5 and 21 sessions, per sector. There is no 10-day and no weekly sector rank. The 10 shown is the rank of the
  sector ETF's own return and is labelled "ETF".
- **Mediocre names: all of them are listed, after Leading. No strength gate is applied**, because Ajay has not chosen one (Q2).
- Members and tiers are overwritten by each scan, so an old day cannot be replayed with its own tiers.

## What CONFIRMED means

**Only that Luk's existing pullback A+ was recorded. It does not mean a level was reclaimed.** That A+ needs a low at or under
the daily 9 EMA, a touch of the hourly 9 and a break of the bar before. It never needs price back above a level.

| Pullback A+ since 11-25 | Count |
|---|---|
| All | 69 |
| Price at the A+ still under the daily 9 EMA | **65** |
| No undercut on daily closes in the 5 sessions before | **10** |

So the A+ has its own dated line with its own trigger and stop. The daily event stands under it, or "none" with the reason.
The group will often be empty: most A+ names are in Lagging sectors or are not Hot Sectors members. Those are named above the
list with the true reason. No A+ rule changed.

## The states

| State | When, on completed daily bars |
|---|---|
| Approaching | above the level, and nearer to it than 5 sessions ago |
| Undercut | a low under the level after a close at or above it, and no close back above. A later close back at or under returns it here |
| Reclaim forming | closed back above, the same session allowed |
| Confirmed | a Luk A+ of the last completed or the current session, not stopped |
| Failed | the undercut low was traded again; or today's stored 5-minute close is at or under it |
| Stale | the last completed bar is older than expected, or a split jump, or too few bars |

Beside the daily state stands Luk's stored 5-minute close of today, with its time. A price at or under the undercut low turns
the row to failed. A price under the level only is said.

## How levels are fixed

Every level is set before the session it is judged on, so nothing looks ahead.

| Level | Value |
|---|---|
| Daily 9, 21, 50 EMA | the close of the session before |
| Weekly 9 EMA | the last complete week before |
| Prior-week low | the low of that same week |

- After a week with a missing session both weekly levels are not known. An older week is never used instead.
- Undercuts of the last 5 sessions count. There is no minimum depth, tolerance or time limit.
- A name with several events is one row. The newest heads it, the others are printed under "More".
- The invalidation level is the undercut low. It is never moved after a failure. An order block shown on a failed row is
  separate research: not a stop and not an average.
- A flat or falling 9 EMA is a warning chip. It removes nobody.
- VWAP here starts at 9:30 and is context only.

## Counted, not listed

Shown as counts in the "Not listed" line:

- quiet names: no event and not nearing a level
- names back above that were already under before the last 5 sessions
- names with no sector on file, or whose sector tier is not known

List sizes through 12-29:

| | Back above (last close / earlier) | Under | Failed | Approaching | Back above, under before the last 5 sessions | Quiet |
|---|---|---|---|---|---|---|
| Leading + Mediocre, 1,044 names | 469 (308 / 161) | 146 | 145 | 101 | 105 | 78 |
| Lagging, 635 read | 288 | 113 | 97 | 72 | 25 | 40 |

## Whose rule is whose

| Whose | What |
|---|---|
| Luk's | the pullback A+; the weekly 9 as a level; no chase past 3% from the low of day; his two stop caps |
| Ajay's | Leading first, Mediocre after, Lagging out of the default list; 5, 10 and 21 sessions; a falling fast EMA is only a warning |
| Ours | the five-level list, the state names and their order, the 5-session window, which level heads a row, QQQ and the sector median as yardsticks, "Mediocre" |

## Luk's material against Ajay's reading

Files: A = `-XRflzsd2H0` (published 2026-12-20), V = `VKNEJA5r8zw` (2026-01-31), L = `lS9zbnLi1Gg` (2025-04-06),
J = `tx321OQ8iD0` (stream, 2026-06-24), M = `yvaMXQfOEWI` (stream, 2026-05-26), S = his guest post (2025-02-01). The quotes are
captions, checked word for word against `backend/tests/fixtures/luk/`. "Angle VW web" is the caption for anchored VWAP.

| # | Ajay's point | What the stored material says | Verdict |
|---|---|---|---|
| 1 | Weekly 9 EMA pullback | "really good level that I would like to focus on is the weekly 9 EMA" (J 0:10:43, about QQQ/SPY). On SNDK: "it undercuts the 9 EMA weekly weekly nine and then um it snaps right back" (V 1:36:20) | **Agrees** |
| 2 | 21/50 support | "pulling back into the 50 EMA I would also consider buying the pullbacks" (V 2:46:29, HOOD). His minimum is the daily 9: "I'm going to wait at least on the daily 9" (V 0:49:58) | **Agrees**; the 50 is one of several levels, not the preferred one |
| 3 | EMA cluster | "the longs when the EMAs are like clustered together and just starting to move higher" (A 0:01:20). The same cluster on FALLING EMAs is a short: "many shorts near the uh converging EMAs uh on the declining" (L 1:42:18) | **Agrees, with a condition**: tight is not enough, it must be turning up |
| 4 | Undercut and reclaim | "this is undercut for the nine EMA and then I bought the intraday reversal" (A 0:49:18, DELL). "I really love the undercut of the 21 and the 9 EMA" (V 3:24:17). "undercutting a low of yesterday would be the best" (J 0:06:40, index) | **Agrees**. His dated examples are mostly the daily 9, reclaimed the same day |
| 5 | Dec 28 MRNA: prefers an undercut near the 50 EMA | **NOT IN OUR MATERIAL.** MRNA appears once, as a 2020 example of a failed run: "Moderna, like those vaccines names were also getting like a parabolic run" (A 0:37:57). His 23 Dec stream (EP117) and EP118 are unread | **Cannot be confirmed.** Needs the source. Nothing in the build uses it |
| 6 | Avoid the chase | "if it's up for more than 3% from the low of day" he avoids it (V 0:24:39) = `LC.LUK_NO_CHASE_PCT`. He breaks it too: "I kind of chased the today's gap up" (M 1:01:12) | **Agrees**; 3% is measured from the low of day, not from the EMA |
| 7 | Weak semis failed rally = a separate short | "semi sector losing the 50 EMA" (A 1:27:20); "when it tries to rally uh into the 21 EMA again, but it failed" (A 2:22:24) | **Agrees**. Already its own ↓ Shorts sub; never mixed into this list |
| 8 | Longs only in leading or mediocre sectors | "Focus on high ADR stocks in the hot sector/theme" (S). But on 25 Nov 2026 he bought the weaker group: "semi ETF is weaker, I think it's it's valid to to to take the longs" (A 2:35:09), a mean-reversion trade; the first try was stopped | **Differs.** A preference, not his rule. Leaving Lagging out is Ajay's rule |
| 9 | Stock relative strength | "the most important one will be the the relative strength among all" (V 3:16:37), compared inside a theme, then the last 1 to 3 days. He gives no number and names no QQQ test | **Agrees in spirit**; the test against QQQ and the sector median is ours |
| 10 | Leading / Mediocre / Lagging | "the stock to stay above the 50 and the 150 EMA" (A 2:12:03), for STOCKS on his watch lists. He does not tier sectors | **Differs**: the sector tier is the Hot Sectors page's, not his |
| 11 | Index context | "I would like to see some confluence between the individual names and the indices, too" (A 0:51:32). He bought DELL while QQQ was being rejected at its 50 EMA: "50 EMA, which is a resistance level" (A 0:50:26) | **Agrees** as context, never a gate |
| 12 | Falling fast EMA = warning only | SNDK with a broken daily: "at the weekly is still in an uptrend" (V 1:36:13). For an index: "if the indices is uh trending down the 9 EMA is under the 21" it is not a time for longs (L 1:57:42) | **Agrees** for stocks |
| 13 | VWAP dips | "I use a lot of angle VW web when buying pullbacks" (V 1:06:06): VWAP **anchored** to a past bar | **Differs**: our VWAP from 9:30 is not his. Context only |

**MRNA, from our saved bars, never his words.** On 12-28 the low was 228.25 and the close 234.82: under its 21 EMA of the day
before (239.29), its weekly 9 (229.96) and the prior-week low (232.51). On 12-29 it closed at 251.00, back over the 21. The 50
EMA was 226.30. **The 12-28 low stayed above the 50 EMA, so it was not an undercut of the 50.**

## Replay

The daily rule on bars cut at that day. Examples only: they say nothing about how often it works.

His dated long examples:

| Name, day | What the rule reads |
|---|---|
| DELL 2026-03-10 | prior-week low 141.02 and 9 EMA 141.52 undercut to 137.50, both back above the same day |
| DELL 2026-06-23 | prior-week low 394.10 and 9 EMA 404.60, low 391.00, same day |
| RIOT 2026-06-23 | prior-week low 27.09 and 9 EMA 27.28, low 26.75, same day |
| MRVL 2026-03-31 | 9 and 21 EMA undercut 03-30, back above 03-31; weekly 9 same day 03-30 |
| NBIS 2026-04-02 | 50 EMA 102.45 undercut 04-01 to 96.19, back above 04-02; weekly 9 same day 04-02 |
| ARM 2026-05-18 | 21 EMA 203.35 undercut to 203.00, same day (he sold next day and calls that a mistake) |

Failed, false and unreadable, closes through 12-29:

| Name, sector tier | EMA picture | What the rule reads |
|---|---|---|
| GOOGL, Leading | daily 50 falling, weekly all falling | weekly 9 289.84 undercut 12-28 to 287.11, back above that day; 12-29 low 284.55 → **failed** |
| BMY, Leading | 9, 21, 50 all falling | 9 EMA 56.40, low 56.34 on 12-28; 12-29 low 56.25 → **failed**, though it closed at 56.41 above the EMA |
| COIN, Mediocre | 50 falling, 9 rising | 9 EMA 97.29, low 96.86 on 12-28; 12-29 low 95.02 → **failed** |
| BKNG, Mediocre | 50 falling, 9 and 21 rising | 21 EMA 151.55, low 150.25 on 12-28; 12-29 low 148.22 → **failed** |
| MU, Lagging (research list) | 9, 21, 50 all falling | 21 EMA 758.67, low 755.28 on 12-24; 12-28 low 725.32 → **failed**; closed 12-29 at 712.35 |
| ORCL, Lagging (research list) | 9, 21, 50 all rising | 50 EMA 117.48, low 115.45 on 12-28; 12-29 low 114.79 → **failed** |
| SOXL 2026-11-25 (his long) | far under every EMA | no reclaim: prior-week low 47.36 undercut 11-19, still under. His mean-reversion long is not this setup |
| AVAV A+ 12-29 09:41 | Industrials, Lagging | A+ at 132.98, daily 9 at 133.23: price still under it. Luk's own read: stopped at 129.38 |
| VRNS | last bar 12-24 | **stale**, never placed |

Rising EMAs did not save ORCL. Falling ones did not exclude BMY. Today's tiers were used for every row.

## How it runs

- No provider request, no schedule, no stored result. The first open of a session starts one short child process that reads
  the saved bars; the page says "Reading the saved closes" meanwhile. The result lives in the API's memory, so an API restart
  drops it and the next open waits again, on one core for about half a minute.
- The shared database helpers create their indexes on their first use in a process, as for every reader. That is the one
  database action besides reading.
- Today's stored reads are at most three finds, held between passes. A database fault costs one viewer about 2 seconds and is
  remembered; the last good reads are shown with their time.
- The page asks again on the served seconds, never while hidden. An API without the route draws nothing.
- On this subtab the Luk board asks for its playbook sub, which has no cards, so no live-price call is made for them.
- The page's order buttons only re-order the rows on screen by served numbers. The sector tier always comes first, and the
  line under the buttons says what the order is.

## Not measured

No measurement says a reclaim pays. Nothing here shows that a strong sector or a tight EMA spread pays. Near neighbours, all on
our own data:

| Study | Result |
|---|---|
| 9-EMA dip (2026-11-16) | lost in 47 of 48 cells |
| Raid of the low (2026-09-26) | no signal |
| 24 ICT and mean-reversion families (2026-11-28) | none better than a random bar |
| 21-day sector heat | no benefit over 50,191 arrivals; the 5-day one is unmeasured |

## His calls

"Now" is what the build does. Q1, Q2 and Q4 matter most.

| # | Question | Now | Other options |
|---|---|---|---|
| **Q1** | **What makes a sector Leading / Mediocre / Lagging?** | the Hot Sectors page: first 3 / middle 5 / last 3 since 1 June: 371 / 673 / 636 names | its ETF against the 50 and 150 EMA: 1,044 / 258 / 378; 5-day hot / flat / cold: 230 / 648 / 802. Technology is out under all three |
| **Q2** | **"Relative strength and intact uptrend" for a Mediocre-sector stock** | not applied; all 673 listed after Leading, numbers shown, "gate not chosen" said | above its own 50 and 150 EMA: 228; also ahead of QQQ and its sector over 21 sessions: 82; on 5, 10 and 21: 21 |
| Q3 | Names under both their own EMAs (118 in Leading sectors, 342 in Mediocre) | listed, sorted last | leave them out |
| **Q4** | **How far back an undercut counts** | 5 sessions (the EMA read's own window) | only the last close (308 names); 10 |
| Q5 | Which level heads the row when several fire | 50, weekly 9, 21, prior-week low, 9 | the 9 first, as in most of his examples |
| Q6 | Minimum depth, "too deep", or time limit | none; numbers shown. Proposed, not Luk's, NOT applied: flag more than 1 ADR under | any number is yours |
| Q7 | Other Luk A+ (opening range, inside day) as CONFIRMED? | no, a chip only | yes |
| Q8 | 1-minute read for more of this list | no | bars for the top N: about N more requests every 5 minutes |
| Q9 | Live price on the tab | no; stored price with its time | the card poll: one snapshot request per 30 s while open |
| Q10 | Lagging sectors | own address, marked research | remove; or show under the main list |
| Q11 | A real 10-day sector rank | the ETF's 10-session return, labelled "ETF" | add a 10-day leg to the rotation build |
| Q12 | His anchored VWAP | not built; ours starts at 9:30 | which bar to anchor to |
| Q13 | Swing lows as a support | not built (prior-week low is) | `smc.swing_points`, whose window of 3 is a house number |
| Q14 | On at release? | yes: reads stored data only | `LUK_SECTOR_UC_ON = False` |
| Q15 | Place and name of the subtab | "⤵️ Undercut", after Shorts | first |
| Q16 | **The Dec 28 MRNA note** | not used, not in our material | send the source; then it can be cited |
| Q17 | Names back above that were already under before the last 5 sessions (105) | counted, not listed | list them as their own group |
| Q18 | Test whether this list pays | not measured | a frozen study against matched names, after costs |
