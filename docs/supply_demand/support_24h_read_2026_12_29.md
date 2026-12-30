# Support tab, "Last 24 hours" read — what was checked and what changed (2026-12-29)

**This build changes no box.** It fixes what the page says, counts and marks.
Which order blocks to draw is Ajay's call (section 7).

Code: `backend/chart_maps/support.py`, `backend/supply_demand/smc.py`,
`price_zones.py`, `timeframes.py`; `frontend/src/lib/supportLevels.ts`,
`frontend/src/components/SupportLevels.tsx`.
Tests: `backend/tests/test_support_24h_engine_2026_12_29.py`,
`backend/tests/test_support_24h_tab_2026_12_29.py`,
`frontend/src/lib/supportLevels.read24h_2026_12_29.test.ts`,
`frontend/src/components/SupportLevels.read24h_2026_12_29.test.tsx`,
`frontend/src/components/PatternChart.touchStamp_2026_12_29.test.tsx`.

---

## 1. The ask, verbatim

Ajay, 2026-12-29 ~22:20 ET, on CRML, ticker page -> Supply / Demand (Support) tab -> frame "Last 24 hours" (`tf=24h`), as supplied in the brief (the bracketed word replaces his own word for the turn; every surface he reads says "reversal"):

> "There was twice today CRML [reversed] around 4.18 my thesis is that the order block is there that is making it [reverse] from there.. It [reversed] again after hours too from there. Our calculation is wrong can make sure our logic is right please on 24 hour time frame.."

Scope set by the brief: THIS BUILD = THE PLAIN BUGS ONLY (code does not do what its own label / served sentence / docstring says). Build list B1-B7. Every rule, gate, threshold, constant and default stays as it is; each of those is his call (section 7).

**He sees the same two order blocks as before, 4.31–4.33 and 4.3099–4.34, and
no 4.18 block.** Which boxes to draw is his call.

## 2. What was checked

Five agents gave 27 verdicts, offline, on the saved five-minute bars of that
one day. No live call was made to get them.

Research folder: `eod-audits/research/2026-12-29_crml_order_block_24h/` (kept
outside this repo). The scripts behind the numbers below:

- `plan_probe.py` — what the engine finds and draws on the saved bars, the
  stops, the touch marks and the setup replay
- `options_probe.py` — what rules 0 to 11 in 7.1 would draw
- `order_probe.py` — what the ordering rules, 12 to 16, would draw
- `c1.py` — break and sweep events against distinct levels
- `c2.py` — the setups replayed bar by bar, and a second check of the ordering
  rules
- `run_blocked.py` — runs any of them with the network blocked

A candle is named here by the time it ENDS, Eastern time, as the page does.
"Closed through" means a later bar, any session, closed below the block's low.

## 3. His thesis, checked

**He is right that intact order blocks sit where price turned. The engine found
them. The page did not draw them.**

- **The 09:50 candle, 4.11–4.22, was an order block.** It is not one any more:
  price closed through it at 13:50, and 14 bars in all closed under 4.11.
- **The 15:15 candle, 4.15–4.185, is intact.** No later bar closed below it.
  Not drawn.
- **The 16:00 candle, 4.15–4.21, is intact.** No later bar closed below it. The
  after-hours low of 4.16, at 16:05, printed inside it and price turned.
  Not drawn.

The last two are both among the 10 blocks the engine had found at 20:00.

That the blocks are there is a fact about the bars. That they are WHY price
turned is not shown by any of this (section 8).

## 4. Why the page did not show them

Each step is a rule of the engine or the tab. None is changed here.

1. **One ATR grades the whole day.** It comes from the last 14 bars. At 20:00
   that was 0.0197, a quiet after-hours number; at 16:00 it was 0.0584. Small
   evening moves therefore pass as big ones.
2. **Only the newest 4 blocks are kept.** All four were made after 17:30.
3. **Of those, the 2 nearest the last price are drawn.** That is the 19:15 and
   the 18:10 candle.
4. **Closed-through blocks are drawn like intact ones.** Both drawn blocks had
   already been closed through, at 19:45 and 18:25.
5. **The search covers the last 60 bars**, which is 5 hours on a frame labelled
   24 hours. At 20:00 it starts at 15:05.

## 5. What one change would draw the 4.15–4.185 block

It depends on the order the boxes are picked in.

- **Nearest to price first (today's order): one change is not enough.** It takes
  two together: measure each candle against the ATR of its own time, AND drop
  closed-through blocks.
- **Biggest move first: ONE change draws it.** Order the 10 blocks by the size
  of the move instead of by distance, change nothing else, and the two boxes are
  4.17–4.217 (already closed through) and 4.15–4.185.

**The caveat on the second one.** Those sizes, 4.07 and 3.56 times ATR, are
regular-hours candles measured against the after-hours ATR of 0.0197. The ATR at
16:00 was 0.0584. The ruler is part of why they look so big.

No rule tried draws the 16:00 block, 4.15–4.21.

## 6. What this build fixed

Words, counts and marks. New payload keys are additive.

- **B1, the counts.** The chart note compared what it drew with a list already
  cut to 4. It now counts everything found: `smc.found`, `overlay.found`, and
  one served sentence, `overlay.note`. On CRML: "not everything found is drawn:
  order blocks 2 of 10 — the 2 nearest the last price among the newest 4;
  structure-break levels 1 of 15 — the one broken most recently; swept levels
  1 of 10 — the one swept most recently".
  **Break and sweep counts are LEVELS, 15 and 10 that day, not events, 41 and
  25.** The engine writes a new event on every later close past the same swing;
  the chart draws a level. `smc.breaks` and `smc.sweeps` are still the newest
  4 events.
- **B2, which bars feed the read.** The page said structure came from regular
  hours only. On the extended-hours frames that has been false since 2026-09-22:
  every bar feeds it. The new sentence is `read_basis`, at the foot of the tab.
  It names the bar size, the hours bars print (04:00–20:00 ET), the 60-bar
  block search and the 14-bar ATR. It is `null` when the tab falls back to daily
  levels, because there it would be false. `timeframe_meta.source` and
  `overnight.note` were corrected too, but **only `read_basis` is on screen**:
  no page prints the first, and the second is a hover text a phone cannot show.
- **B3, touch marks.** The triangles that show which candles made a band never
  drew on an intraday frame. `touch_dates` now carries the bar's own stamp there
  (`YYYY-MM-DD HH:MM` ET), so they do. Daily and weekly are unchanged. The cap
  of 40 marks stays; CRML has 41 and loses one.
- **B4, the overnight line.** A band price came up through from below was
  reported as a support that held. `overnight.touches[].from_below` now tells
  the two apart: "reclaimed $4.21–$4.28 from below at HH:MM" against "reversal
  off support $4.14–$4.21 at 16:05 ✓".
- **B6, smaller wording.** The legend counts in the frame's own bars, "21 ×
  5-minute bars", not "sessions". The stamp prints on intraday frames as "Last
  minute printed 3m ago", from `last_minute_epoch`; that is bar time, not fetch
  time. The setups note no longer claims setups are scored: nothing records
  them. The "aggressive tight" leg now reads "aggressive · stop beyond the
  sweep", because that stop is never the tighter one. Four code comments were
  corrected to match the code.
- **B7, stops printed on the edge.** Under $5 with a quiet tape the stop buffer
  is under half a cent, so a stop rounded to two decimals printed exactly on the
  band edge. The tab now shows the engine's own number to four decimals in that
  case only: $4.2051 under a 4.21 edge, not $4.21. Keys: `stop_exact` and
  `stop_shown` on `trade_levels[].trade` and `signal.trade`. The stop line on
  the BUY card (`signal.reasons`) shows the same number. `trade_levels_note`
  prints the real buffer, "$0.0049 (0.25 × the 5-minute ATR of 0.0197)", where
  the page used to print the ATR and call it the buffer. The engine's stop did
  not move.

Not built, although found: B5 (7.2) and the gap offset half of B6 (7.3). Both
also change the Session Board.

## 7. What waits on him

Nothing below is built. Each stays exactly as it is until he says. A "V" number
is the verdict it came from, in the research folder.

### 7.1 Order blocks — which two boxes to draw

Measured on the saved CRML bars of 2026-12-29. The served last price was 4.31
and the last closed bar 4.30; the pair is the same either way. One day, one name.

**Nearest to price first**

- **Rule 0, today:** one ATR for the frame, last 60 bars, newest 4, nearest 2.
  Finds 10. Draws 4.31–4.33 (19:15, closed through 19:45) and 4.3099–4.34
  (18:10, closed through 18:25).
- **Rule 1, drop closed-through blocks only.** Finds 10. Draws 4.26–4.28 (17:55)
  and 4.23–4.2698 (17:45).
- **Rule 2, ATR at each candle's own time only.** Finds 5. Same two as today.
- **Rule 3, own-time ATR and drop closed-through.** Finds 5. Draws 4.26–4.28
  (17:55) and **4.15–4.185 (15:15)**.
- **Rule 4, search the whole frame only.** Finds 34. Same two as today.
- **Rule 5, no newest-4 cut only.** Finds 10. Same two as today.
- **Rule 6, whole frame and no cut.** Finds 34. Same two as today.
- **Rule 7, rule 3 plus whole frame and no cut.** Finds 13. Draws 4.26–4.28 and
  **4.15–4.185**, the same as rule 3.
- **Rule 8, regular-hours bars only, regular-hours ATR.** Finds 3. Draws
  4.215–4.29 (11:05, closed through 11:30) and 4.15–4.24 (11:30, closed through
  13:45).
- **Rule 9, regular-hours bars only, own-time ATR.** Finds 3. Draws 4.17–4.217
  (15:35, closed through 15:55) and **4.15–4.185 (15:15)**.
- **Rule 10, rule 9 and drop closed-through.** Finds 3. Draws **4.15–4.185
  (15:15)** and 4.09–4.12 (14:50).
- **Rule 11, rule 8 and drop closed-through.** Finds 3. Draws nothing.

**Biggest move first**

- **Rule 12, order by size of the move, all 10, nothing else changed.** Finds
  10. Draws 4.17–4.217 (15:35, 4.07x, closed through 15:55) and **4.15–4.185
  (15:15, 3.56x)**.
- **Rule 13, rule 12 and drop closed-through.** Finds 10. Draws **4.15–4.185
  (15:15, 3.56x)** and 4.26–4.28 (17:55, 2.54x).
- **Rule 14, biggest first among the newest 4.** Finds 10. Draws 4.26–4.28
  (17:55, 2.54x) and 4.3099–4.34 (18:10, 2.03x, closed through 18:25).

**Newest first**

- **Rule 15, newest first, distance ignored.** Finds 10. Same two as today.
- **Rule 16, rule 15 and drop closed-through.** Finds 10. Same two as rule 1.

What to know before picking:

- The 15:15 block is drawn by ONE change if the order is biggest-move-first
  (rule 12; rule 13 if closed-through blocks are also dropped). Among rules 0 to
  11, the nearest-to-price rules, it takes at least two together (rule 3:
  own-time ATR and dropping closed-through blocks).
- Caveat on rules 12 to 14: the sizes are measured against the after-hours ATR
  of 0.0197, while the ATR at 16:00 was 0.0584. That is item 1 of 7.4.
  Biggest-first under an own-time ATR was not probed.
- The second intact block on the same prices, the 16:00 candle at 4.15–4.21
  (2.03x), is the 8th newest of the 10. No rule here draws it.
- The 09:50 candle, 4.11–4.22, is never drawn at 20:00 by a rule that drops
  closed-through blocks. It is also outside the 60-bar search.
- Rules 8 to 11 run the engine on the 78 regular-hours bars alone, its last 60,
  with the ATR from those bars. "Closed through" still checks every later bar,
  after-hours included.
- Nothing here is measured. Order block as a signal on file: +0.03R over 6,004
  signals.

Two answers needed, one line each:

1. **Which rule, 0 to 16?**
2. **Where?** (T) this tab's intraday frames only; the daily reads stay
   byte-identical. Or (E) the engine, which also moves the daily order-block
   reads on the demand board (the "approaching" and "in an order block" rows and
   their sort) and the Session Board's setups.

### 7.2 A long served with its entry under its stop (B5) — not built

The setup finder also feeds the Session Board: having a setup adds 25 to the
session score, and the tile draws it. On the replay of that day the wrong-side
`conservative` leg was seen on **1 order block of the 6 served** — the 15:15
candle, on four bars, 15:20 to 15:35. First case: entry 4.13, stop 4.1417,
printed as 12.12R. One block on one day: a defect by reading the code, not a
rate.

- A: hide the wrong-side leg on the Support tab only. Session Board unchanged.
- B: fix it in the engine, both surfaces. Count, grade and session score do not
  move if only the leg is dropped.
- C: leave.

The 2% allowance that lets the gap sit outside the block is a separate call.

### 7.2b One order block served as several identical cards — not built

The finder emits one setup per sweep, so one block can come back as up to three
cards with the same entry and stop. On the replay that happened on 47 of the 54
bars that served a setup. The Session Board's count includes them all. Its score
only asks whether there is one, so the score does not move; the number shown
does.

- A: one card per order block on the Support tab only. Session Board unchanged.
- B: one setup per order block in the engine. The Session Board count drops;
  grades and score unchanged.
- C: leave.

Same engine as 7.2 — decide them together.

### 7.3 Gap position offset (V16) — rides with 7.2

A gap's position is counted from the start of its own search window and compared
with a block's position in the whole frame. The only reader is the setup finder.
Fixing it turns on a fallback that is dead today on long frames, the same
fallback that makes the wrong-side leg, and it can raise Session Board grades by
12. It changed nothing on the CRML replay, but that is 6 blocks on one day — too
few to say it is harmless. Fix with 7.2, or not at all.

### 7.4 The rest — one line each, all unchanged in this build

1. ATR basis for order blocks: one frame ATR, or each candle's own (V3).
2. Closed-through blocks: drop, or draw as broken (V4).
3. What counts as the up-move. Today a bar that went nowhere passes (V2).
4. Search span: 60 bars, 5 hours, on a frame labelled 24 hours (V5).
5. How many boxes, and in what order: nearest, newest or biggest move (V1, V6).
   Rules 12 to 16 of 7.1 show what the order alone changes.
6. Whether pre-market and after-hours bars feed structure at all (V8). This
   build only makes the words say that they do.
7. Stop buffer size. On CRML it was $0.0049 (0.25 × ATR 0.0197), so the stop sat
   half a cent past the edge. Under $5 with a quiet tape the buffer is always
   under a cent. See 7.5.
8. One break per swing. Today the same break repeats on every later close (V12).
   This build counts LEVELS in the note; the engine still emits every event.
9. Retire levels already closed through from the "swept" list (V13).
10. Touch count: flat runs of equal lows count as several touches (V18).
11. Merge near-duplicate bands: 4.21–4.28 and 4.23–4.28 are both drawn (V19).
12. Bearish order blocks. Only bullish ones are requested (V7).
13. Order-block boxes span the full chart width with no time or session (V26).
14. The hover chip names the first matching band, not the topmost (V25). A plain
    bug, not on the build list.
15. Record these setups to the forward ledger. The words now say they are not
    recorded.
16. "Last month" stats wording on intraday frames, his open call #9. The legend
    is fixed; the stats wording is not.
17. Overnight line, the other side: "rejected at overhead" for a band price fell
    down through, and "broke support" for a band price never held above. Same
    shape as B4, not on the list.
18. The setups table prints stops at two decimals. Same print defect as B7, in
    the table tied to 7.2.
19. Touch-mark cap of 40, now that marks draw on intraday frames. CRML loses one
    of 41.
20. `stop_tight`: the label is corrected. Whether the stop was MEANT to be
    tighter is his call (V11).
21. The chart note's length, 216 characters on CRML: the full sentence, or the
    order-block clause only.

### 7.5 A four-decimal stop and the order he can key

The build prints the engine's own stop to four decimals when two decimals would
put it on the band edge: $4.2051 under a 4.21 edge. That number is honest. It
may not be an order he can place. At $1 and over, US stock orders are taken in
whole cents (the SEC sub-penny rule). A 2024 amendment adds a half-cent tick for
some tight-spread names; whether that is in force today was NOT verified. So he
keys 4.21, on the edge, which is what the note warns against, or 4.20, a stop
the engine did not compute.

- A: leave the note as built. It says four decimals are shown and says nothing
  about order ticks.
- B: add one sentence, his words. A draft: "at $1 and over a broker takes whole
  cents — the next cent beyond". No number of ours changes.
- C: also serve that next whole cent as a second stop. That is a new stop rule
  and goes with item 7 of 7.4.

Nothing in this build prints a tick rule or a rounded stop.

## 8. How much this is worth

- One day on one name is an anecdote. **Nothing was measured here.**
- The wrong-side leg was seen on 1 block of 6. That is one observation.
- Every Smart Money threshold in the app is CONVENTION and UNMEASURED.
- The one order-block measure on file is +0.03R over 6,004 signals. It gates
  nothing.

*Decision-support only. Not investment advice.*
