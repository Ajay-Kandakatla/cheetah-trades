# Auto-Pilot 🚩 Gajjala lane (paper) — his A+ ENTRY alerts, GG's playbook rules (v2)

Ajay 2026-10-20 (~09:4x ET), verbatim:

*"in the autopilot can you stop rest of the strategies and only use the Gajjalas strategies please."*

Ajay 2026-10-21 (on the tab's "skipped — house safety floors …" rows), verbatim:

*"Is the 700 M floor by Gajjala?"* / *"Follow full Gajjala and he doesnt care exactly about this.. Go through his rules
from play book and implement them exactly"*

Ajay 2026-10-21 (~13:10 ET, on "The four lane numbers GG never gave: partial size trigger (R), 9 or 21 EMA on Kiss & Fly,
halt calm-down minutes, cushion for double size"), verbatim:

*"keep what ever Gajjala says for these"*

Code: `backend/trading/gajjala_entry.py`. Engine seam: `trading/exit_engine.py` tick step **(n)**, every minute in
RTH, after the 🔥 lane (m) and before the journal (g). Tab: `/trading?view=gajjala` (GET `/trading/gajjala`, admin).
**OWNER RULES — GG's, no book, no Minervini cites.** Paper only: the lane refuses a live broker. Not advice.
Spec: BUILD_SPEC19 (v2, 2026-10-21) + BUILD_SPEC22 Part A (GG's words for the four placeholders, 2026-10-21); v1 was
BUILD_SPEC17 (2026-10-20).

## READ THIS FIRST

- **UNMEASURED.** The 2026-10-14 study of his five setups read no edge (`docs/gajjala/study_2026_10_13.md`). This lane
  trades them on paper so the fills can be read — not because they are measured. Nothing here quotes an edge or a win
  rate.
- **The rule source is GG's**: `backend/chart_maps/gajjala/verified_rules.json` (`VR i.j` = `topics[i].verified[j]`) and
  the playbook's quoted lines. Every number in the code is his (`# GG <cite>`) or mine (`# MINE — HIS CALL #n`). The
  four `None` placeholders that were "awaiting your number" until 2026-10-21 are gone: each is built from GG's own
  sentence (see "The four placeholders, resolved by his word" below); nothing awaits.
- The $2 / $700M floors are the **house** floors (Ajay 2026-09-11, `trading/safety_floor.py`), not GG's: the switch
  `gajjala_floors` now **defaults OFF** (HIS CALL #0 decided 2026-10-21; the live config was flipped false at 11:05 ET).
- The other lanes stay off live (`auto_entry`, `zone_edge_entry`, `catalyst_entry`, `options_entry`, `zero_dte_entry`,
  `hot_pullback_entry` false; `armed` true). This lane is ON by default (`gajjala_entry`, code default true).
- The three-lane rule (never add a lane without his call) is satisfied by his 2026-10-20 ask.
- The cron container runs the tick: the lane ships only when `cron` is redeployed with `api` and `frontend`.

## GG's rules, as built

| Rule | GG (verified_rules.json) | Built as |
|---|---|---|
| Universe | VR 0.8 long only, stocks, intraday; VR 0.5 / 0.1 "the lower the float the better", no cutoff, $0.10 scanner floor; no cap floor | today's pushed live 🚩 A+ (all five setups); no floor, no cap gate while `gajjala_floors` is OFF |
| Catalyst / earnings | VR 0.7 "a must but never researched; 100% technical" — nothing on earnings | `allow_earnings=True`: no earnings shield (D2) |
| Window | VR 1.4 no trades in the first 15 minutes; VR 1.5 limit orders only outside regular hours | orders 09:45 → regular close − 30 min (15:30; 12:30 half day); RTH only (D12) |
| Entry | VR 11.0 "right at the break"; sometimes waits for the bar close · VR 11.1 market orders in regular hours | a **market** order (day) at first sight when the last trade ≥ the trigger; under it the doc **waits** (D7). Ajay's A+ needs the entry bar to CLOSE through the trigger, so the lane always sees the break after the close. **2026-12-01 🕯 body close** (Ajay: "For triggers Ineed the candle body to go over not the wick"; `GC.BREAK_ON` "body_close"): the A+ rings only when the 5-minute entry bar's CLOSE is above the trigger — a wick over it never rings, so a wick never reaches the lane. The served `entry_text` is `BR.word("lane_entry")` + the halt clause in body mode (the legacy words in wick mode). No order, size, stop, gate, `GAJJALA_MISSED_R` or switch line moved — UNMEASURED |
| Stop | VR 11.2 "low of the prior bar as the stop loss"; "a breakout back into its range = out" | the alert's stop rounded DOWN on the grid, the OTO order's stop leg (a market stop at the broker from the fill); the stop printing before the trigger trades = `never_triggered` |
| Size | VR 11.7 he STARTS at 0.25%; S8 56:27 "half size, then add" | full = ⌊equity × 0.25% × risk_mult ÷ (last − stop)⌋, capped by 10% of equity and the cash; the ENTRY is half (⌊full/2⌋, min 1) |
| Cushion → double | VR 11.7 "raise only on a cushion that survives 2 losers; A+ up to double"; "moves it with MONTHLY performance" | an A+ risks 0.25% × `GG_DOUBLE_MULT` 2 when the lane's REALIZED P&L this ET calendar month (closed lane docs' `pnl_usd`, never the broker's account P&L) ≥ `GG_CUSHION_LOSERS` 2 × this trade's planned risk at the single rate, risk_mult is 1 and drawdown mode is off; still capped by 10% of equity and the cash ("up to double"). The doc records `risk_basis` single / double and `cushion_text`; 2026-10-21 critic fix: `double` only when the doubled plan's `full_qty` is larger, else `single (size cap)` (the 10% notional cap, the cash or the drawdown budget held the size). A v1 limit-bracket trade (a `target`) never counts toward the cushion, the same trades `risk_after` skips |
| Breakeven + add | VR 11.3 "breakeven once it moves … then I added half, double the size with zero risk" (S8 39:03) | the first CLOSED 5-minute bar ≥ 3 bars after the entry bar that closes ABOVE the fill → every stop of the name moves to the fill, the second half is bought at market with its stop at the same fill (D8a). The add = min(full − the first fill, full − held) — never a refill of shares sold since — and none while the drawdown half-off is due or done |
| Partial | VR 11.4 "peel off 1/3 or half into strength after ~15 min / 3 bars when strong"; VR 11.3 the add first | after the add has FILLED (`GG_PARTIAL_AFTER` "add"): the first CLOSED bar after the breakeven+add bar whose close is above the highest high of every closed bar since the entry bar (`GG_PARTIAL_STRENGTH` "new_high", HIS CALL #24) sells `GG_PARTIAL_FRAC` 0.5 of the held shares (HIS CALL #25) through the two-tick part-sell, once; the rest trails. No add fill (the breakeven never came, or the add was refused) = no partial |
| Trail | VR 11.4 "trail the remaining along the 9 EMA" (the 21 on Kiss & Fly "maybe") | after breakeven: out at market on a closed bar whose CLOSE is under the 9 EMA (`orderflow.signals.EMA_FAST`, the pass's `_masked_ema`); on Kiss & Fly under the 21 EMA (`GG_TRAIL_EMA_KF` = `EMA_SLOW` 21, the frame's `ema21` column) |
| Target | VR 11.6 no fixed targets | no take-profit leg, ever (Alpaca OTO) |
| Losers | S8 46:47 "$2,000 … next trade I cut to $1,000 … then $500" | `risk_mult` halves after a losing lane trade; back to 1 after a win (HIS CALL #18) |
| Drawdown | VR 11.7 "−10% / −15% drawdown → the next five trades ≤ −5% together"; VR 11.4 "in drawdowns take half off immediately" | at 10% under the equity peak the next 5 lane trades may risk 5% of equity together; on the turn into drawdown half of every open lane position is sold at market, once (HIS CALL #19) |
| Re-entry | VR 10.6 no re-entry on the next bar, "at least like couple of bars" | an alert on a name stopped out within the last 2 closed 5-minute bars is skipped `cooldown` |
| Halts | VR 10.1 "when it's clean, when it's calmer, then I enter"; once IN, a halt-up raises his confidence | at entry time today's `gajjala_halts` row for the name: still halted (no resume yet, or 2026-10-21 critic fix: a later halt with no resume after an earlier resume — `open_halt` on the `gajjala_halts` row, with `last_halt_time`) or the last resume inside the latest closed bar or the live bar → the doc WAITS (`wait_reason` "halt_calm", re-checked every tick, never a terminal skip) until `GG_HALT_CALM_BARS` 1 clean CLOSED 5-minute bar has closed after the bar holding the resume (HIS CALL #26). The stop printing meanwhile = `never_triggered`; still waiting at the cut-off = unfilled `halt`. A row of another day is ignored; an open position is never touched by a halt |
| Overnight | VR 0.8 no overnight holds in low floats | flat at 15:55 ET (regular close − 5) through `exit_engine.flatten` |
| Not his | VR 11.8 / 11.9 "exit within five minutes", "close below the 21 EMA" (Business Insider, Dollar Wisdom) | not built |

## Entry / management, step by step

0. (2026-12-01 🕯) The claim it reads rang only after a 5-minute entry bar CLOSED above the trigger (the body-close rule,
   `GC.BREAK_ON`); the claim carries `break_on` / `break_close`. The lane reads neither: the steps below are unchanged
   (`entry_plan` answers the same in both modes — pinned by tests/test_gajjala_body_close_lane_scripts_2026_12_01.py).
1. Each tick the live last = `sepa.prices` last trade, else its price (never `prev_day_close`), else the broker's.
2. Last ≤ the stop → `never_triggered` (unfilled, final). Last under the trigger → `waiting` (re-read every tick until
   the cut-off; at the cut-off `never_triggered`). Last > trigger + `GAJJALA_MISSED_R` × R → `missed` (HIS CALL #9).
3. Stop SL = the alert's stop rounded DOWN; a grid shift over `GAJJALA_MAX_ROUND_R_PCT` 10% of R → `rounding`; last − SL
   under $0.01 → `broker_gap` (Alpaca refuses the stop leg).
4. Size as in the table; 0 shares → `size`. Then the halt wait (the doc stays `waiting`, `halt_calm`), the cushion
   (double or single), `held` (one position per name), `cap_open` (`GAJJALA_MAX_OPEN` 3, HIS CALL #17), `cooldown`,
   `floor` (only while `gajjala_floors` is ON), disarmed → `dry_run`.
5. ONE market OTO order through `entries.enter` (the one chokepoint): `limit_price=None`, `stop_price=SL`,
   `sizing={qty: half, price: last, full_qty, …}`, `allow_earnings=True`, `ceiling="gg"`, `order_class="oto"`,
   `tif="day"`, `order_intent="gg-" + setup`. Not filled in `GAJJALA_FILL_WAIT_SEC` 180 s → cancelled, `unfilled`.
6. Open: every tick on **closed** 5-minute bars only (`bars.closed_only`; the bars come from the pass's own loader
   `bars.frames_for`, once per name per 5-minute bucket): breakeven + add (D8a); after it the 9 EMA trail, the 21 on
   Kiss & Fly (D8c); once the add has filled, the partial into strength (D8b, 2026-10-21). A failed stop replace keeps the old stop and adds nothing; it is retried
   next tick (`be_failed_n`, one `gajjala_be_failed` ledger row). The add goes through `entries.enter` too, so
   never-average-down refuses it when the tape is back under the average (the stop move stands).
7. A partial or the drawdown half-off: cancel the stop(s) → `close_position(sym, qty)` → a stop for the rest at the
   doc's stop (`exit_engine.lane_stop`): tick N cancels the stop(s); once none is pending_cancel, a later tick sells at
   market and re-stops the rest; adopt-and-protect skips the name in between. The gap is recorded as
   `{partial|dd_half}_naked_ms`. A refused
   sell restores a stop for every uncovered share. A lane position always has its stop: a shortfall of stop shares is
   re-stopped at the doc's stop; a lower house adopt-and-protect stop is raised to it.
8. Flat at 15:55 ET; a position carried past its date is flattened at the next tick; a flatten that neither closed
   nor queued keeps the doc open and retries every tick.

Worked examples (equity 100,000, cash 100,000, risk_mult 1):

| Name | trigger / stop | last | SL | full | entry (half) | risk on the half |
|---|---|---|---|---|---|---|
| SAIQ | 4.46 / 4.31 | 4.48 | 4.31 | 1,470 (the risk binds: 250 ÷ 0.17) | 735 | $124.95 |
| SAIQ-tight | 4.46 / 4.45 | 4.46 | 4.45 | 2,242 (the 10% notional cap) | 1,121 | — |
| DRMA | 0.8744 / 0.861 | 0.879 | 0.861 | 11,376 (the 10% notional cap) | 5,688 | $102.38 |
| HODO | 0.0753 / 0.0709 | 0.0755 | 0.0709 | — | — | `broker_gap`: last − SL = 0.0046 < $0.01 |

Exits recorded on the lane doc: `stop`, `trail`, `flatten` (15:55), `owner` (the tab's Close), `carried`; v1 docs
keep `target`. P&L = every filled sell since the fill (the partial, the stop legs, the trail / flatten) against the
average cost of the entry and the add; R = P&L ÷ (the first half's qty × (trigger − stop)), which equals
(exit − fill) ÷ R for one entry and one exit.

## Exemptions (strategy-gated)

- `entries._evaluate(ceiling="gg")` turns the p.312 five-position block into a warning — accepted only from a strategy
  in `FLOOR_WAIVER_STRATEGIES` ("gajjala"); any other strategy is refused (D3).
- `allow_earnings=True` is passed by this lane only; `zone_edge_entry` still passes `allow_earnings=False` (D2).
- `exit_engine.tick` (d): the SEPA distribution exit / alert step (d1) and the p.308 3R breakeven ratchet skip every
  symbol with a lane doc in `ordered` / `open` / `closing` (`GAJJALA_LANE_LIVE_STATES`, D9). The watchdog and
  adopt-and-protect still run, with one exception (fixed 2026-10-21, verifier): adopt-and-protect skips a lane name
  whose open doc is mid part-sell (`dd_half_state` / `partial_state` "cancelling", `gajjala_entry.part_sell_symbols`),
  the way it skips a flatten-queue name. The lane runs as tick step (n), after adopt-and-protect; a house stop placed
  between the lane's cancel and its sell re-held the shares, the lane cancelled it again every tick and the half-off
  never ran. The lane re-stops those shares itself after the sell. A closed or skipped lane doc exempts nothing.

## Floors (HIS CALL #0 — decided OFF 2026-10-21)

`gajjala_floors` OFF (default): the house floors are not checked for this lane; their two blocks ride as warnings on
the lane doc and on the entry ledger row (`overrides.floor_blocks_waived`). ON (his switch) brings them back exactly as
v1 (`floor` skips, counted on the tab). Flip from the tab, which sends `POST /trading/config {"gajjala_floors": true}`
(`false` turns them back off) — the line the tab serves as `floors_flip`.

## Engine seams

- `exit_engine.get_config`: `gajjala_entry` (default true), `gajjala_floors` (default **false** since 2026-10-21),
  `last_gajjala_disabled_day`. POST `/trading/config` takes the lane flags strictly (null → the code default:
  `gajjala_entry` / `hot_pullback_entry` true, `gajjala_floors` stored null = off; not a boolean → 400).
- Tick step (n): `summary["gajjala_lane"] = gajjala_entry.run(broker=broker, cfg=get_config())`, fenced like (m).
  `/trading/status` carries `gajjala_lane` = the tab's `status` block.
- State: Mongo `gajjala_lane`, one doc per alert (`_id` = the alert `_id`, `insert_one`; a duplicate key = already
  claimed); every state change is conditional on the state it leaves, and the breakeven / partial / half-off claims
  are conditional on their own `*_state` field (overlapping ticks act once). `gajjala_lane_state` (`_id` "state"):
  `risk_mult`, `equity_peak`, `in_drawdown`, `dd_window {trades, risk_used_pct}`.
- Broker (F5, both `broker_alpaca` and `broker_sim`): `submit_bracket(take_profit_price=None)` → no take-profit, order
  class `oto`; `close_position(symbol, qty=None)` (Alpaca `?qty=N`, the sim sells N; more than held is refused).
  `exit_engine.lane_stop(symbol, qty, stop_price, reason, protective_disarmed=False)` places the lane's resubmitted
  stop (armed only; `protective_disarmed=True` is HIS CALL #23's one disarmed sell stop, its `lane_stop` row noted).
- `entries.enter(..., ceiling=, order_class=)`: an OTO lane plan carries no target and may be a market entry
  (`sizing["price"]` = the planning price); the default bracket lane plan and the book path are unchanged.
- Ledger kinds: `gajjala_entry`, `gajjala_skip`, `gajjala_cancel`, `gajjala_exit`, `gajjala_disabled`,
  `gajjala_breakeven`, `gajjala_be_failed`, `gajjala_add`, `gajjala_partial`, `gajjala_restop_disarmed`, and the
  engine's `lane_stop`. Disarmed: `dry_run` on the lane doc — no order, no real ledger row (the drawdown-on row is
  `dry_run` too), no cancel, no management. One exception (HIS CALL #23, 2026-10-21): a doc whose part-sell cancel
  went out on an armed tick (`*_state` "cancelling") and the engine is then disarmed — the shares have no stop. The
  disarmed tick places ONE protective SELL stop at the doc's stop for every share without one (none while a cancel is
  still `pending_cancel`; none once they are covered) and writes a real `gajjala_restop_disarmed` row
  (`run()["restopped"]`). Never a buy, never a sell at market; the part-sell waits for an armed tick, which cancels
  that stop again and then sells. It also runs in the flatten window (from 15:55 ET; fixed 2026-10-21, verifier
  round 2): a disarmed flatten is a dry run, so a cancel at 15:54 followed by a disarm gets the same one stop through
  the close. Not covered: the lane switched OFF and disarmed together (the lane does not run).
- Served `status.rules` (D14, printed verbatim by the tab): `entry_text`, `stop_text`, `size_text`, `manage_text`,
  `risk_text`, `exempt_text`, `not_built[]`, `awaiting[] {key, question}` (served EMPTY since 2026-10-21 — nothing
  awaits; the tab hides an empty list). `risk_text` ends with the cushion state ("cushion +$x this month vs 2 losers
  $y → double / single", $y from the last equity read × 0.25%; since the 2026-10-21 critic fix the sentence says it
  is an estimate: "(estimated on 0.25% of the last equity read; each entry decides on its own planned risk and size
  caps)"); `entry_text` names the halt wait; `manage_text` the 21
  on Kiss & Fly and the partial after the add.

## The four placeholders, resolved by his word (2026-10-21, BUILD_SPEC22 Part A)

Ajay 2026-10-21: *"keep what ever Gajjala says for these"*. Each rule is GG's sentence; where his sentence names no
number, the rule is built from the event he names (a bar, a resume, two losers). `rules.awaiting` is served EMPTY.

| Was (None, "awaiting your number") | GG (verified_rules.json) | Now |
|---|---|---|
| `GG_PARTIAL_R` — at how many R? | VR 11.4 "partials of 1/3 or 1/2 into strength after ~15 min / 3 bars when strong"; VR 11.3 "breakeven once it moves; add the second half at ~zero risk" | no R at all: `GG_PARTIAL_AFTER` "add" + `GG_PARTIAL_STRENGTH` "new_high" — after the add fills, the first closed bar closing above every high since the entry sells half |
| `GG_TRAIL_EMA_KF` — 9 or 21? | VR 11.4 "the 21 on Kiss & Fly 'maybe'" | `GG_TRAIL_EMA_KF` = the pass's 21 EMA (`EMA_SLOW`); every other setup trails the 9 |
| `GG_HALT_CALM_MIN` — how many minutes? | VR 10.1 "when it's clean, when it's calmer, then I enter" | no minutes: `GG_HALT_CALM_BARS` 1 clean closed 5-minute bar after the resume (the bar is his unit) |
| `GG_CUSHION_DOUBLE_PCT` — what % cushion? | VR 11.7 "raise only on a cushion that survives 2 losers; A+ up to double"; "moves it with MONTHLY performance" | no %: `GG_CUSHION_LOSERS` 2 × this trade's planned risk, against the lane's realized P&L this ET month (`GG_CUSHION_PERIOD` "month"), `GG_DOUBLE_MULT` 2 |

Every A+ the lane trades IS an A+ (the pushed claim), so "up to double" applies to all of them once the cushion holds.

## Not built (Playbook text only)

Base counting (3rd base climax, 4th out); psychological $1 / $5 / $10 levels; "exit before the stop on hesitation";
mental stops; monthly risk re-basing (the 0.25% itself moving with the month); all-in "on an obvious A+ with a
cushion" (VR 11.7 — his word "obvious" has no rule; served in `not_built`).

## Differences from the 🏁 grader

The lane trades the alerts the 🏁 Track record grades, but it is not the same trade. The grader is untouched and still
grades **+1R before the stop** at max(trigger, the next minute's open) — a measurement, not the lane's exit.

1. The lane has no target: breakeven + add, the partial into strength, then the 9 EMA trail (the 21 on Kiss & Fly);
   the grader wins at fill + 1R.
2. The lane's fill is a market order at the tick that first sees the last at or over the trigger.
3. The stop printing before the lane's order is final (`never_triggered`); the grader still fills on a later minute
   whose high reaches the trigger.
4. The lane is flat at 15:55 ET (regular close − 5); the grader marks to 16:00.
5. The lane's size moves (half then add; risk_mult; the cushion's double); the grader counts alerts, not dollars.

## HIS CALL (renumbered 2026-10-21)

- **#0** Floors — decided OFF (Ajay 2026-10-21: "he doesnt care exactly about this"). ON stays his switch.
- **#1** Entry — decided: market at the break (VR 11.1). The v1 0.5% chase limit is gone.
- **#2 / #16** After hours — GG trades the last two hours and holds into after-hours squeezes with limit orders and
  less size (VR 1.5 / 1.7); the lane is flat at 15:55 ET and never trades the 16:00–20:00 pushes (Alpaca paper takes no
  market orders after 16:00). Mine, open.
- **#3** Stale line — removed (it was mine).
- **#4** Size basis — account equity (≤ 10% notional), not `equity_cap`. Mine, open.
- **#5** Streak governor — n/a: GG's own loss halving replaces it.
- **#6** SEPA distribution exits on lane names — decided by D9 (exempt).
- **#7** The p.312 ceiling — decided by D3 (waived for this lane).
- **#8** Thin-R refusal — removed (GG: tight risk-reward entries always).
- **#9** "Missed" bound = trigger + 1R at the tick. Mine, open.
- **#10** One position per name. Mine, open.
- **#11** Day cap — removed (GG has none; his only cap is the drawdown rule).
- **#12** Tab placement right after Dashboard; 🚩 first in the journal table.
- **#13** Switched OFF stops NEW entries (and the add) only; what the lane holds is still managed (fill wait, cut-off,
  stop moves, the trail, 15:55).
- **#14** Target — n/a (no target).
- **#15** The breakeven trigger = 3 closed bars after the entry bar + a close above the fill (my reading of "once it
  moves"; GG gave "give it 15 minutes, three bars").
- **#17** `GAJJALA_MAX_OPEN` 3. Mine, open.
- **#18** risk_mult back to 1 after a winning trade (my reading of "winning → bigger size"). Open: any loss halves it
  (a breakeven stop a cent under the fill too) and only a win resets it, so once the size is under one share the lane
  is locked — the `size` skip says so and names risk_mult. A floor on risk_mult, or counting only losses beyond a
  scratch, is yours.
- **#19** The drawdown half-off fires once on the turn into drawdown; a new 5-trade window opens while the account is
  still in drawdown after one is spent (my reading). The breakeven add is refused while the half-off is due or done.
- **#20** `GAJJALA_FILL_WAIT_SEC` 180 s — an order not filled by then is cancelled, no retry. Mine, open.
- **#21** `GAJJALA_MAX_ROUND_R_PCT` 10 — the broker grid may move the stop by at most 10% of R (else `rounding`). Mine,
  open.
- **#22** `GAJJALA_ENTRY_CUTOFF_BEFORE_CLOSE_MIN` 30 — last order 15:30 ET (12:30 half day), unfilled cancelled. Mine,
  open.
- **#23** Disarmed mid part-sell (the lead's call, 2026-10-21): while a doc is "cancelling" and the engine is
  disarmed, ONE protective SELL stop may be re-submitted for every unprotected share (never a buy, never a sell at
  market), ledger row `gajjala_restop_disarmed`; the part-sell itself waits for an armed tick. Before and after
  the 15:55 flatten time alike (the disarmed flatten is a dry run). The only order a disarmed engine places. Yours
  to keep or reverse.
- **#24** (2026-10-21) "Into strength" = the first CLOSED bar after the breakeven+add bar whose close is above the
  highest high of every closed bar since the entry bar (a close equal to that high is not strength). The lead's
  reading of VR 11.4; GG named no level.
- **#25** (2026-10-21) The partial is HALF (`GG_PARTIAL_FRAC` 0.5) — his larger figure of "1/3 or half".
- **#26** (2026-10-21) The halt wait is ONE clean closed 5-minute bar after the bar holding the last resume
  (`GG_HALT_CALM_BARS` 1). The bar is his unit ("when it's clean, when it's calmer"); the count 1 is the lead's reading.
- **#27** (2026-12-01, 🕯 body close — spec §7.6) The lane under the body-close rule. Nothing is changed. On the 82
  past A+ rings whose entry bar CLOSED above the trigger (2026-10-19 → 2026-12-01, a read-only probe, a count — never
  an edge): on 14 (17%) the close was already past trigger + 1R, so the lane calls it `missed` (#9) — the strongest
  closes; on 14 the price was back at / under the trigger at the ring, so the lane waits for the first PRINT at the
  trigger. The 🏁 Track record now grades a stamped ring at the open of the first minute after the close and the ring
  (`GC.BREAK_ENTRY_PX` "next_open") — the lane does not. Yours: leave it, or have the lane enter the way the 🏁 grades.
- **#28** (2026-12-01) The lane's served `entry_text` says the body-close rule ("market after the entry bar closes
  above the trigger — the candle body, never a wick (your rule; …)"). GG's own default is "right at the break"
  intrabar (E1); the body close is YOUR rule (🟡), UNMEASURED.

## Tests

```bash
docker run --rm --network none --name cheetah-tmp-pytest-gglane2-a -v /Users/ajay/clinet-test/wt-gglane2:/repo -w /repo/backend -e PYTHONDONTWRITEBYTECODE=1 cheetah-api:latest python -m pytest -q -p no:cacheprovider tests/test_gajjala_lane.py tests/test_gajjala_lane_gg_rules.py tests/test_gajjala_lane_gg_words_2026_10_21.py tests/test_entries_lane_plan.py tests/test_broker_price_precision.py tests/test_trading_contracts.py
```

`test_gajjala_lane.py` (v1's lane contract with the v2 pins moved in place: market OTO, half of 0.25%, no stale /
thin-R / dead / day cap, floors default OFF, earnings waived, the served `rules`), `test_gajjala_lane_gg_rules.py`
(every GG rule above with its NEGATIVE, the live-bar guard, the strategy-gated exemptions, the F5 broker changes in
both brokers, the grader's +1R untouched). Mutations proved on scratch copies (2026-10-21, 11 of 11 killed): the live
bar read, the D9 skips dropped / widened, the p.312 waiver not strategy-gated, breakeven after 2 bars or on a close at
the fill, the earnings shield kept, the trail before breakeven, the add past full_qty, floors default ON.

`test_gajjala_lane_gg_words_2026_10_21.py` (2026-10-21, BUILD_SPEC22 A1–A5): the 21 trail on Kiss & Fly (NEG: under the
9 but over the 21 stays, a bull flag still trails the 9, an intrabar low, the live bar); the partial after the add
into a new high (NEG: a close equal to the high, the live bar, no add fill, before breakeven, a second strength bar);
the halt wait (NEG: no halt row, yesterday's halt; the stop meanwhile, the cut-off); the cushion (exactly 2 losers →
double, 1.99 → single, a loss streak, drawdown, the 10-30 → 11-02 month boundary; NEG the broker's unrealized P&L); the
served words and the rules_info line. Mutations proved on scratch copies (2026-10-21, 8 of 8 killed): the live bar
read, the partial without the add fill, strength at an equal close, open docs in the month P&L, the halt wait off,
Kiss & Fly on the 9, double during a loss streak, the cushion across months.

## Stream entries (shadow) 2026-11-09

Ajay 2026-11-09: "I would like the autopilot to be continously monitored or live tracked and changed as if Gallalas
makes the trades can you modify and make it more live with websockets or something else where there is a low latency
monitoring on the prices action changes please?" (spec `gg_live/spec.md` rev 2, P1 / WP-B).

No lane rule or number moved (`GAJJALA_RISK_PCT`, `GG_BE_AFTER_BARS`, the trail EMAs, the flatten / cut-off,
`GAJJALA_MAX_OPEN`, `GAJJALA_FILL_WAIT_SEC`, `GAJJALA_MISSED_R`, floors, `WINDOW_OPEN_ET`, regular hours only). The A+
is still the 5-minute bar CLOSED through the trigger; P1 changes only how fast the lane reacts after the push and
records what the stream would have done.

- `backend/trading/gajjala_stream.py` (new). The api's live hub (`live_hub`, the ONE Massive socket, the ONE print
  filter `live_hub.PRINT_KINDS`) hands it every filtered print on a lane / A+ name (`on_print`), every newly pushed
  live A+ (`on_new_aplus`) and every closed 5-minute bar + `BAR_SETTLE_SEC` (`on_bar_close`).
- `GG_STREAM_MODE = "live"` since 2026-11-09 ~10:00 ET — HIS CALL #1 answered (Ajay: "With entries realtime like Gajjala
  does" / "I would like to see it in action now"; it shipped `"shadow"` at 02:29 ET the same day). The env `GG_STREAM_MODE`
  only LOWERS it (live → shadow → off), never raises it. SHADOW made ZERO broker calls: on a waiting doc it records, insert-once, in `gajjala_lane_stream`
  (`_id "{doc_id}|{event}"`): `trigger` = the first regular print at/over the trigger, `trigger_lot` = the first such
  print that is not an odd lot (condition 37), `stop` = the first print at/under the stop; a new A+ → `{id}|seen` (when
  the lane WOULD have claimed it). Each row: `print_px`, `print_size`, `conditions`, `odd_lot`, `print_t` (SIP, UTC),
  `recv_t` (UTC, ms), `lag_ms`, `mode`. Orders still go on the 1-minute exit_engine tick.
- The memo (`written` / `pending` per `doc|event`, rebuilt from today's rows on start) means a print whose event is
  already recorded costs no Mongo and no job — 1,000 prints at the trigger = one row. A row whose Mongo write FAILED is not memoised: the next qualifying print retries, at most `GG_STREAM_ROW_MAX_TRIES = 2` (MINE, critic 2026-11-09) tries a day, then it is given up and logged (no per-print retry storm).
- LIVE (his word 2026-11-09): the same rows, then `gajjala_entry.run_stream` — the lane's own gate (one broker clock),
  the lane-run mutex tried ONCE, `_try_waiting` on that doc priced by the print (`last_source "stream:T"`); a new A+ is
  claimed and priced from the stream when the last print is ≤ `GG_STREAM_FRESH_SEC` (= 2 × `live_hub.HUB_POLL_SEC`)
  old, else ONE `_live_last`. `GG_STREAM_RECHECK_SEC = 15` (MINE) between attempts on one doc;
  `GG_STREAM_ALPACA_PER_MIN = 7` (MINE) token bucket (an ordering attempt ≈ 8 Alpaca calls → 7 × 8 = 56/min ≈ 28 % of
  Alpaca's 200/min; was 60 until the 2026-11-09 REVIEW, finding #5). The bar-close lane run
  (`run(source="bar_close")`) only in LIVE (HIS CALL #17).
- 2026-11-09 REVIEW (critic) — LIVE stream order path, plumbing only (no rule, gate, number of GG's, window or size
  changed): (#1) a queued stream job prices from the FRESH stream print of its symbol, else ONE REST read
  (`gajjala_stream._price_of`) — never the print from queue time; `stream_print_px` / `_t` still record the queued
  print. (#2) with no caller `now` (the cron tick, the bar-close run, stream jobs) `run()` / `run_stream()` read the
  clock again AFTER the mutex — the window / cut-off and `ordering_at` / `ordered_at` use the real time;
  `on_bar_close` no longer passes the hub's submit time. (#4) `run_stream` claims a new A+ BEFORE the mutex, so a busy
  lane no longer loses it until the next tick (insert keyed on the alert id = no double doc). (#6) the house exit
  engine treats an `ordering` lane doc as a lane name (`gajjala_entry._LIVE_STATES`, not a retyped tuple).
- Docs it orders carry `order_source` (`stream` | `hub_claim` | `bar_close`; absent = the tick) and, for a print,
  `stream_print_px` / `stream_print_t` — NOT in `ROW_KEYS` (the tab rows are unchanged). Every entry's `TE.enter` is
  timed → `enter_ms`.
- Served: `status_block.stream = {mode, word, prints_today, first_prints_today}` (additive; the tab prints `word`
  verbatim): SHADOW "🛰 Stream entries: SHADOW — the first regular print at or over the trigger is recorded; orders
  still go on the 1-minute check."
- The lane tab: a `gajjala.update` event of kind `lane` on the one SSE bus (data-free) re-GETs the tab once (nudges
  inside `LANE_NUDGE_COALESCE_MS` 500 ms collapse) and restarts the `POLL_MS` interval — the GET count per open tab
  stays today's. `quotes` / `pass` events never reload the lane.

### The lane-run mutex (2026-11-09, spec §3.3 C2 / C3 / C15)

ONE mutex around the whole `run()` and `run_stream()` for every caller — the cron minute tick, the hub's bar-close run,
the hub's stream attempts — so no broker write can overlap. The house lease primitive (`chart_maps/gajjala/store.py`
`claim_lease`): ONE `find_one_and_update({_id: "run_mutex", until passed or absent}, $set {holder, token, until},
upsert)` on `gajjala_lane_state`; a held mutex collides on `_id` (DuplicateKeyError = not acquired); released
`update_one({_id, token: mine}, {until: now})` — a stale holder never frees a new one; a holder past `until` is taken
over. `LANE_RUN_MUTEX_SEC = 55` (MINE: under the 60 s tick, a dead holder never blocks two ticks);
`LANE_MUTEX_WAIT_SEC = 20` / `LANE_MUTEX_POLL_SEC = 0.5` (MINE): the tick waits at most 20 s, then `reason "lane
busy"` and nothing else that tick (the OTO stop sits at the broker; the next tick is 60 s later); `run_stream` never
waits. A state handle without the atomic primitive runs unlocked (the house `no_store` rule); a failing claim refuses.
`run()` serves `run_ms` and `mutex_wait_ms` (additive). Inside the mutex, right before the cap check, ONE re-read of the
live docs / positions / `open_n` / the state doc per order attempt (C2): an order another caller placed since the
pre-loop read counts (`cap_open`, `held`); never looser than the pre-loop read. Stop if served `run_ms` p99 nears 55 s.

HIS CALL (spec §7, verbatim):

1. **Stream entries LIVE?** Order on the first qualifying print at/over the trigger (sub-second) instead of the next
   minute tick. Built: SHADOW. Read with the ⏱ stream-vs-minute table.
2. **Which prints count as "the tape traded the trigger"** (lane AND screen, `live_hub.PRINT_KINDS`). Built:
   `"regular"` = includes odd lots (37) and Form T (12). Options: exclude odd lots (`trigger_lot` rows already record
   that variant); + `auction_open` / `auction_reopen`. The ⏱ serves the odd-lot-only trigger count.
17. **Bar-close lane management** (breakeven / trail / partial at close + 30 s by the hub, LIVE only) — part of #1 or
    its own switch.

Tests: `tests/test_gajjala_lane_stream_2026_11_09.py` (numbers + words; env never raises the mode; SHADOW rows, zero
broker, one write per event, NEG 1,000 prints; odd lot then round lot; NEG gate closed / non-regular print / no hub
filter / not waiting / off; the stop row; the restart rebuild; the §3.7 order; LIVE with the constant patched: one
order `order_source "stream"`, NEG the recheck clock and the empty bucket, stop-first = never_triggered, a new A+ from a
fresh print (NEG no REST) or one REST read when stale, the bar-close run LIVE only) and
`tests/test_gajjala_lane_mutex_2026_11_09.py` (claim / token release / takeover; NEG stale release; interleaved runs →
"lane busy", no `_manage`, no broker write; the tick's bounded wait; `run_stream` tries once and skips
`_manage` / `_account_tick`; the C2 cap race → `cap_open`, NEG a 4th; byte identity of the default `run()` except
`run_ms` / `mutex_wait_ms` / `enter_ms`). FE: `GajjalaLaneTab.stream.test.tsx`. Mutations on scratch copies killed:
no cap re-read, release without the token, ignoring "busy", the env raising the mode, no print memo, no recheck clock,
never fresh, waiting past the bound; FE: no interval restart, no coalescing, reloading on any kind.

UNMEASURED — a timing record, not a result. Paper only. Not advice.

## 🏁 Not traded — the 🏁 grade on every row without a fill (2026-11-11)

Ajay 2026-11-11 ~12:00 ET, verbatim (with a screenshot of the lane panel: four skipped / not-filled rows reading P&L "—"
and one real AMC fill): "Maintain a track record when Alpaca is blocked please, Like we do in Gajjals so I know how our
strategies are working".

Code: `backend/trading/gajjala_untraded.py` (new, pure reads) + two wiring lines in `gajjala_entry.tab_payload` (the
`untraded` block after `journal`; `ROW_KEYS` gains `track_state` / `track_text`, appended LAST, None on every row the
block does not serve). FE: `GajjalaLaneTab.tsx` prints the served words only. Tests:
`backend/tests/test_gajjala_lane_untraded_2026_11_11.py`.

- **The join.** A lane doc's `_id` is the raw `GG:{date}|{SYM}|{setup}` alert id; `GL._live_alerts` reads that alert
  through `ledger.alert_of`, whose `id` is the 🏁 ledger id `{date}|{SYM}|{setup}|aplus`. One alert = one 🏁 row: an
  exact join, never another setup or another day of the same name. ONE `alert_rows` read of the lane's dates and ONE
  `gajjala_ledger` find by `_id $in` the joined ids (never `ledger_docs`, which reads every graded doc of the dates).
- **The grade.** The 🏁's stored nightly `same` column. Today, before the 20:15 ET nightly, a provisional cell through
  `ledger.grade` on the 🏁's OWN memo (`ledger.today_bars(load=None)` — MEMO-ONLY, the lane GET never fetches a bar),
  cut exactly as `ledger.today_read` cuts it, marked "not final". A memo miss reads "not read yet — graded tonight".
- **The words.** The row's P&L cell prints "not traded · 🏁 " + the 🏁's own cell words (`ledger._cell` text — sub
  text), muted, no tint. The block's lines print the 🏁's own W / L / % (`_wl`, `_extras`, `_dup_tail`), the 🏁's thin
  rule (`_tally_into`) and its 🔁 one count per stock per day (`dedupe_trades` over every live 🎯 entry of those days).
- **No R, no $.** The 🏁 stores no exit price on a loss, so a gap through the stop cannot be priced; the 🏁 itself
  serves no R. Nothing here is a fill and nothing is ever summed into `journal_block`, `status_block`, `lane_pnl`,
  `by_strategy` or the lane's sizing / loss streak. Nothing is written.
- **Rows.** Every STORED lane row with no fill (skipped, unfilled, dry_run → "engine disarmed"), by reason in
  `REASON_ORDER` (every `SKIP_KINDS` + `LEGACY_SKIP_KINDS` member has a line; an unknown kind → "other", last). Today's
  synthetic not-seen rows (lane off / after the cut-off) get the row cell only and are never counted, so the tally does
  not change overnight. An in-flight not-seen row gets nothing.
- **Out of the total (`OUT_OF_TOTAL`).** never_triggered and the v1 `dead` rows — the lane's own rule said out ("the
  stop printed first", GG: out) — are listed with their own W / L and "not in the total". broker_gap and rounding stay
  IN the total (they are the rows his ask names); their rows say they are graded at the alert's stop, which Alpaca
  refuses / before the broker's price grid.
- **The lane window rule.** A 🏁 fill at or after the lane's cut-off (`cutoff_et`: 15:30, 12:30 on a half day), a 🏁
  fill on another session (an after-close alert), or a 🏁 exit at or after the lane's flatten (`flatten_et`) is listed
  "after the lane's cut-off or flatten (not counted)" and kept out of W / L. Read from the stored `fill_t` / `exit_t`
  only — no new math.
- **The comparison line.** ONE line under the total: the lane's own fills (open / closing / closed), graded by the same
  🏁, so the not-traded % is never read alone. No figure is quoted here: the served block is the only source, read
  after the read-only container probe (spec §5 step 2) with its date. Any figure is a tally of the alerts as sent, small
  n, post-hoc, mostly sub-$1. NEVER an edge; the prior is null (entries study 2026-11-11: A+ = coin flip).
- **Faults.** An unread alert or ledger read serves `fault_text` ("🏁 grades not read on this open — the lane rows are
  unchanged"), every `track_*` None, and the rest of the payload as before.

HIS CALL (built default first; nothing here is decided by his words):

- UT-1 today's rows: MEMO-ONLY, no bar fetch on the lane GET. Alt: a bounded fetch (≤ `LEDGER_TODAY_MAX` names).
- UT-2 which rows: every stored row with no fill; today's not-seen rows = row cell only. Alt: only the literal "Alpaca
  blocked" rows (broker_gap, blocked, rounding, broker-cancelled unfilled), or count every past day's lane-less alert.
- UT-3 horizon: the 🏁 same-session column only. Alt: add the next-session column.
- UT-4 R / $: none of our own. A 🏁 WIN cell's own words carry its target ("+1R at HH:MM"), printed verbatim on a
  not-traded row in the P&L column (review 2026-11-11). Alt: print only the cell's first words on a WIN; R at the 🏁
  exit (loss "≤ −1R", out of any sum); or $ at the lane's own sizing.
- UT-5 thin R: out of W / L (the 🏁's rule).
- UT-6 🔁: the 🏁's one count per stock per day over the 🎯 entry line; a not-traded first ring of a stock the lane
  filled later that day still counts here.
- UT-7 the lane's "out" rows (never_triggered, v1 dead): apart from the total. Alt: in the total, as the 🏁 tab counts.
- UT-7b Alpaca-refused stop (broker_gap, rounding): IN the total with the stop tail. Alt: apart.
- UT-8 span: every lane doc since 10-20 (v1 days and both floors eras). Alt: since v2 (10-21), or split by floors.
- UT-9 placement: the row's P&L cell + a block under Lane journal. Alt: a fate-cell line or its own column.
- UT-10 wording: TRACK_LEAD, REASON_TEXT, TITLE, TOTAL_LABEL, TRADED_LABEL, OUT_TAIL, LATE_TAIL, STOP_TAIL and the
  honesty text are all MINE. Two labels name the lane's own rule constants: broker_gap "stop under $0.01 below the
  last" (`MIN_STOP_GAP_USD`) and missed "already past +1R" (`GAJJALA_MISSED_R`) — a rule, never a would-have-been
  figure. Alt: reword them without the figure. An open count reads the 🏁's own "N open" (review 2026-11-11).
- UT-11 % on the lines: the 🏁's own "P% won". Alt: drop it.
- UT-12 🏁 beside the real fills: ONE line. Alt: drop it. NOT built: the per-fill 🏁-vs-lane execution gap.
- UT-13 other lanes: 🚩 only; the 💵 P&L-by-lane block is untouched.
- UT-14 per-setup split: not built.
- UT-15 earlier days with no lane doc: not listed (the 🏁 🎯 line covers them).
- UT-16 ✨: the id, route and FIRST position, placed after the other build's ✨ (main session).
- UT-17 the lane's clock: a 🏁 fill at / after the cut-off, on another session, or an exit at / after the flatten is
  listed and kept out of W / L. Alt: count them as the 🏁 tab does.

UNMEASURED — a tally of the alerts as sent, not a backtest. Paper only. Not advice.

## Known limits (v2)

- The OTO legs are `day`: a 15:55 flatten that keeps failing leaves a position without broker legs overnight until the
  next tick's carried flatten / adopt-and-protect.
- Two stop legs after the add (one per half), both at the first fill; a resubmitted stop after a partial is one GTC
  stop for the rest.
- Alpaca: the shares under a working sell stop are not available, and a cancel is asynchronous (`pending_cancel` keeps
  them held). A partial / half-off takes two ticks (fixed 2026-10-21): tick N cancels the stop(s); tick N+1, once no
  stop is pending_cancel, sells at market and re-stops the rest. A stop is never resubmitted while a cancel is pending;
  the shares are without a stop for one tick (`*_naked_ms`). A refused sell restores the stop for every share.
  Adopt-and-protect skips the name in between (2026-10-21, verifier). A disarm in between → HIS CALL #23's one
  protective stop, in the 15:55 flatten window too; `*_naked_ms` then still counts from the first cancel (it
  includes the time under that stop). Still uncovered: the lane switched OFF and disarmed together.
- Same-day round trips need paper equity ≥ $25k (PDT) — not probed.
- The 🚩 bars are read once per name per 5-minute bucket from Massive (the pass's loader); a provider miss = no
  management that tick (the hard stop stands).

UNMEASURED — his setup, not a buy signal. Paper only. Not advice.
