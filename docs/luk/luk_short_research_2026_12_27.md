# 🔬 Luk short research: which shorts fit, and how to get out (2026-12-27)

**Off. Research only. UNMEASURED.** `backend/chart_maps/luk/short_research/` reads saved data, judges each stored Luk
short against a list of context rules, and replays a few exits on the ledger's own fill. It places no order, sends no
push, changes no gate and never writes to the short ledger. Two switches in `flags.py`, both `False`:

| Switch | What it would do |
|---|---|
| `RECORD_ON` | store the context once, at the trigger, in its own collection `luk_short_context` |
| `DISPLAY_ON` | show the 🔬 fold on 🥇 Luk → 🏁 Track record → ↓ Shorts, to the owner only |

With both off the live pass, the page, the pushes and the ledger are the same as before; tests hold that.

## Source tags

- **LUK**: he states that very rule for a short.
- **IDEA LUK, RULE MINE**: he describes the thing once, as a habit, or about something else. The test is ours.
- **HOUSE**: an existing constant, reused. **ASKED**: asked for on 2026-12-27, the test is ours. **MINE**: ours.

A time without a video id is in `-XRflzsd2H0`. The other videos are his own live streams; their captions were read on
2026-12-27 and are paraphrased. The fan page (martinluk.com/qa, "Not by Martin") is the source of nothing here.

## Context rules

One answer per rule: yes, no, or not known. Any needed "no" → **Rejected**. Else any needed "not known" → **Not known**.
Else no trigger yet → **Screen only**, never an entry. Else → **Fits the context**. A rejected short stays in the
ledger's own count.

### Pullback short, needed

| Rule | Passes when | Source |
|---|---|---|
| Former leader | a day over the 50 and 150 EMA before, not now | IDEA LUK, RULE MINE 2:13:40-2:14:02 |
| Weekly trend broke | any one of four signs in the last 5 full weeks (below) | IDEA LUK, RULE MINE |
| Daily averages down | 9, 21 and 50 EMA falling, 9 under 21 | LUK 1:27:31 for the 9; 21 and 50 falling ASKED |
| Sector or market weak | sector ETF or QQQ under its 50 EMA | IDEA LUK, RULE MINE 1:27:16, 0:50:26 |
| Weaker than QQQ | 20-session return under QQQ's | ASKED; asking for 20 only is MINE |
| Dollar volume | $100M a day, 10-session mean | MINE, a research default. He splits his watch list at $100M and $500M (2:11:32), never a rule on shorts |
| No earnings close by | next report more than 5 sessions away | IDEA LUK, RULE MINE `YXWBRbXQGBk` 20:41: about five days, about 95% of the time, on any trade. He does not say which kind of day |
| Not already extended | not 3 or more daily ranges under the weekly 9 EMA | IDEA LUK, RULE MINE `YXWBRbXQGBk` 35:24: a little like chasing. The distance is ours |
| No fresh panic day | none in 21 sessions (a fall of 2 daily ranges, closing under its open), or 2 full weeks since, or back at the 21 EMA | IDEA LUK, RULE MINE `QGPxe8TH27Y` 1:00:10: not one week after a panic flush. The size and the wait are ours |
| 5-minute rally failed | the detector's own rally and break rows, same trigger and stop | LUK 1:32:50 |
| Trigger near the high of day | at most 3% under it | MINE, his long rule mirrored |
| Room | 3R or more to the nearest prior low or AVWAP, or none under it | MINE, by analogy to his long partial |

The four weekly signs, full weeks only: failed breakout (IDEA LUK, RULE MINE 1:47:26) · close under the prior pivot low
(ASKED) · lower weekly high (ASKED) · bearish engulfing (MINE, not found as his).

### Parabolic short, needed

Never asked for weekly weakness. Over the weekly 9 EMA by 10 daily ranges (LUK 0:09:23, one gold trade; using the last
full week is MINE) · gapped up (LUK 0:08:54) · 1-minute break under the open VWAP (LUK 0:16:25) · dollar volume,
earnings and room as above, with room read to the daily 21 EMA.

### Shown only

5 sessions against QQQ, stock against sector, sector against QQQ (ASKED) · the four weekly change-of-character rows
(IDEA LUK, RULE MINE 1:22:21). An inverse ETF never fits: a short there is a bet the sector rises.

### When a rule says "not known"

The daily bars must end on the last market day, rebuild the stored close and averages, and hold no split-sized jump. If
not, every rule that reads them is not known. So is an earnings date that is missing, has passed, or was read after the
trigger.

## Exits

The entry is always the ledger's own fill. Every variant keeps the original stop and the first daily close over the 9
EMA, so none ends later than the current exit.

| Variant | Early cover |
|---|---|
| Current rule, replayed | none; the partner of every exit comparison |
| ⅓ at the prior low | one third at the cover level |
| Into weakness | the same, and the rest on a gap down |
| 2-day limit, 3-day limit | all at the close of session 2 or 3, entry day counted |
| **Into weakness, 3-day limit** | all of these. **The primary one**, named before any forward row exists |

| Part | Rule | Source |
|---|---|---|
| Cover level | the nearest prior low **or AVWAP** known before the entry day, at least 1R under the fill. The AVWAP runs from the low before the 52-week high | the level idea is his, the 1R and the AVWAP are MINE |
| One third | of the short, at that level | IDEA LUK, RULE MINE `enPWrvGoE60` 2:29:54: about a third on a gap-down into prior swing lows, **one recalled trade**; the resting level is ours. On another short he covered about 15% first (`QGPxe8TH27Y` 29:48) |
| Gap down | opens under the prior day's low and under the fill: the rest out | IDEA LUK, RULE MINE `enPWrvGoE60` 2:30:30, the same trade |
| Time limit | 2 or 3 sessions | IDEA LUK, RULE MINE 0:12:33: he says "maybe", after the gold and silver trades |
| Parabolic | all out at the daily 21 EMA | MINE, a reading of LUK 0:11:48 |

How a fill counts (MINE):

- Stop and cover in one bar → the stop. A bar that opens over the stop → out at that open.
- A cover level fills only when price trades **through** it, at the level, never on the entry bar.
- A gap down is covered at the **close of the first bar** (1 minute where saved, else 5), never at the open.
- A split after the entry ends the replay: "can't be seen", from the day the stored split list names, whatever its size and
  with or without a daily bar of that day. A split-sized jump with no list to settle it ends it too. A jump the list rules
  out as a split is a real loss and counts.
- Bars run to the real close, 13:00 on a half day. What the saved bars cannot show is "can't be seen", with the reason.
  It is counted and never guessed.

## Costs

- Fees: house rates.
- Slippage: **assumed**, 0.05% in and 0.1% out. None on a resting cover level.
- **Spread: not on file.** Shown only as a grid of assumed spreads, 0.05% to 1%.
- **Borrow overnight: not known.** Locate fee, recall and the uptick rule are not modelled.

So "after assumed costs" is not a full cost. R is often a small part of price here, so costs weigh a lot.

## Comparison and holdout

Two blocks, never subtracted across.

- **As the ledger graded it** (the baseline, the ledger's own functions): Current rule · $100M a day only · Fits the context ·
  **Fits, any volume** · Rejected · Not known.
- **Same bars, replayed**: Current rule, replayed · Exit only · Both.

"Fits, any volume" = every needed rule but the volume one passes, none of them unknown. It overlaps the lines beside it,
so nothing is subtracted from it.

- Open shorts count at the last close in every difference. The closed-only number is always printed beside it, with what
  it leaves out. A short exit closes more trades, so closed-only alone flatters it.
- On the page a difference is one line: too few days first, one number, its closed-only partner. Costs and what can't be
  seen are in the ⓘ fold. "After assumed costs" and "stopped" cover closed shorts only, and each cell says how many.
- today / yesterday / 5d / 10d mean the sessions of the 🏁 board around the fold.
- Exits count forward from **2026-12-28**. Context counts forward only when it was recorded at the trigger, on time,
  under today's numbers. While the recorder is off, no context line counts forward.
- No range before 10 entry days. No verdict word before 30 entry weeks.
- Frozen numbers: context `38219c1e02bf`, exit `a7cbb10f3a4e` (version 3, 2026-12-27, before the first forward session). An exit number that moves needs a new frozen value and a
  later forward date.

## What the 32 stored shorts show

**Two entry dates, one week. An illustration, not proof.** Context rebuilt later. Aggregates only.

32 recorded · 29 filled · 21 stopped · 1 EMA exit · 7 open · 3 never filled.

| Line | n | closed | mean R | after assumed costs | with open shorts |
|---|---|---|---|---|---|
| Current rule (ledger) | 29 | 22 | **-1.2541** | -1.8140 | -0.90 over 25 |
| $100M a day only | 5 | 4 | -1.0052 | -1.2411 | -1.01 over 4 |
| Fits the context | 1 | 1 | -1.0208 | -1.1523 | -1.02 over 1 |
| Fits, any volume | 3 | 2 | -1.0104 | -1.1998 | -0.82 over 3 |
| Rejected | 28 | 21 | -1.2652 | -1.8455 | -0.89 over 24 |
| Current rule, replayed | 29 | 24 | -1.1160 | -1.6551 | -0.90 over 28 |
| Exit only, primary | 29 | 23 | -1.1080 | -1.6666 | -0.93 over 26 |

- **The exits were not tested by this data.** On the primary variant no early cover filled, so its pair-by-pair
  difference is 0.00R over 27. The means above differ only because different shorts can be seen.
  On the 2-day limit two filled, at the very close the open partner is marked at, so that is 0.00R too.
- Failed, of 29: dollar volume 24 (the only failure on 10), sector or market 6, weekly trend 5, weaker than QQQ 5, no
  chase 4, room 3, panic day 2. Earnings date not known on 20.
- Replay and ledger differ on 9 of 29: 2 opened over the stop, 6 the ledger had not graded that session, 1 cannot be
  seen to the end.

## Checked against his own shorts: the pullback rules do not match him

The same rules, run as a screen on 20 dated shorts he describes in his videos (about 14 separate ideas; daily bars cut
before each session; no outcome read, nothing tuned).

| Profile | His shorts | Accepted | Rejected | Not known |
|---|---|---|---|---|
| Parabolic | 3 | 2 | 1 | 0 |
| **Pullback** | 17 | **0** | **15** | 2 |

The parabolic one it rejects is a first try he calls too early. For the 17 pullback shorts, how many each rule rejects:

| Rule | Rejects |
|---|---|
| Daily averages down | 11 |
| Weaker than QQQ, 20 sessions | 8 |
| Former leader | 7 |
| Sector or market weak | 7 |
| Weekly trend broke | 4 |
| No fresh panic day | 1 |
| Not already extended, dollar volume, earnings | 0 (earnings not known on 10) |

- He shorts a failed push into resistance, often while the name or QQQ still looks strong. These rules want the damage
  already done.
- On 10 of the 11, the 9 EMA was not falling or not under the 21 at the prior close. **The live pullback detector asks
  that too**, so it would have missed them as well.
- These are examples he chose to show, not his record. They can say a rule is not his. They cannot say which rule pays.

So "Fits the context" is a set of asked-for rules, **not his selection**. Settle the pullback rules first (his call 1),
then turn the recorder on: every context recorded before that counts under rules likely to be replaced.

## Limits

- Two dates say nothing about any rule. No number here may be tuned on these 32.
- Former leader is true on nearly every name, so it sorts little. The daily-averages rule is mostly asked already by the
  detector.
- Saved reads expire after 14 days and daily facts after 30. The 12-23 reads go around 2027-01-06. Without them a target
  exit "can't be seen". On a half day the 5-minute bars may be the only ones, so freeze the same evening.
- Five variants are five chances to look good. Only the primary one may ever carry a verdict.
- The high and low of saved daily bars are not proven, only the closes. A 3-for-2 split
  that the stored split list does not name passes the jump test.
- Looked at in a browser at 430 and 1440 px on frozen inputs only. The script has been run on frozen inputs only, not on the live store.

## Integration, one step at a time

Each step is his word. No step touches orders, pushes or the ledger.

| # | Step | Rollback |
|---|---|---|
| 1 | merge with both switches off | revert the merge |
| 2 | settle the pullback rules against his own shorts (above), new context numbers | none needed |
| 3 | `RECORD_ON = True`; context starts to count that day | switch off; the collection stays and nothing reads it |
| 4 | read a week of recorded contexts: late, failed, over budget | as 3 |
| 5 | `DISPLAY_ON = True`, with the ✨ entry and the contracts | switch off; the fold is gone |
| 6 | at 10 forward entry days the ranges appear | none needed |
| 7 | at 30 entry weeks he decides | none needed |

## Run the script

Read-only. It refuses every write and any output path inside a git work tree. The files hold vendor bars and ledger
rows: **never commit them**.

```bash
PYTHONPATH=/app python scripts/luk_short_research.py --freeze DIR
PYTHONPATH=/app python scripts/luk_short_research.py --from-frozen DIR --json OUT.json --md OUT.md
PYTHONPATH=/app python scripts/luk_short_research.py --span all --md OUT.md
```

`--freeze` needs an empty folder. A frozen run uses the time the folder was made as its clock. In a throwaway container
with no network, where `BACKEND`, `DIR` and `OUT` are absolute paths outside the repo except the first:

```bash
docker run --rm --cpus 2 -m 2g --network none -v BACKEND:/app:ro -v DIR:/frozen:ro -v OUT:/out -e PYTHONPATH=/app -e PYTHONDONTWRITEBYTECODE=1 -w /app cheetah-api:latest python scripts/luk_short_research.py --from-frozen /frozen --json /out/report.json --md /out/report.md
```

## His calls

A default is in the code for each. None is measured.

1. **Which rules are needed: 12 for a pullback, 6 for a parabolic.** The 12 reject 15 of his own 17 pullback shorts. Open
   until the source review is done.
2. **$100M a day: a hard cut, or shown only?** Now a hard cut. It turns away 24 of the 29. "Fits, any volume" shows the
   list without it.
3. Room of 3R.
4. No chase at 3%, and 3 daily ranges as "already extended". For a parabolic: today's test never turns away a name the
   detector took; the stricter one asks last week's own close to be extended.
5. Panic day: 2 daily ranges down; wait 2 full weeks, or a return to the 21 EMA.
6. Weekly break: any one of four signs, 5 weeks. The engulfing sign is ours.
7. Sector or market weak as a must. He gives examples, never a must.
8. Former leader as a must.
9. Weaker than QQQ over 20 sessions; 5 shown only.
10. Earnings at 5 **sessions**. A name with no usable date can never fit.
11. One third at the first level 1R away; all at the 21 EMA for a parabolic.
12. Gap down: under the prior day's low, at the first bar's close.
13. Time limit of 2 and 3 sessions, used on pullback shorts too.
14. The primary variant, the 2026-12-28 start, 10 days for a range, 30 weeks for a verdict.
15. The AVWAP start, and the assumed slippage and spreads.
16. Not built: replaying the short detector over older minute bars, and a borrow rate.
17. When to turn on the recorder, then the page. After call 1.
18. The frozen 12-23 and 12-24 inputs are kept in a private folder outside the repo.
