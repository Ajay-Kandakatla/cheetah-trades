# 🕯 Body-close trigger — the 🏁 Track record (2026-12-01)

Ajay 2026-12-01, on a 5-minute chart where one wick touched the trigger and the candle closed back under it:
"For triggers Ineed the candle body to go over not the wick" · "Sure lets do it".

Spec: `body_close` rev 2, §3.5, work package `be-ledger`. **UNMEASURED.** The one bar-close test on file (the 2026-11-24
alt-entry search, arm C3) was too small to tell. Nothing here is an edge claim.

## What a row is graded by

**Its own stamp. Never the date, never the live mode.**

| Row | Stamp | Graded by |
|---|---|---|
| 🧠 potential push | `push.break_on` on the tracker doc | the stamp → body-close; none → GG's trade math |
| 🎯 A+ claim (live or shadow) | `break_on` / `break_close` on the claim | same; a stamped A+ row also carries the claim's `entry_bar_t` and `frame` |
| 💧 vol-dried ring | `break_on` on the ring doc (vol_dried copies it into the alert it hands the grader) | same |
| ⏪ replayed | the replay's `alert` block (the replay script keeps them unstamped) | GG's trade math |

`ledger.alert_of` copies the keys only from a stamped source (`break_rule.copy_stamp`); `_alert_block` stores them on
the ledger doc's `alert` block only when present. An unstamped row has the exact row shape of before.

## The stamped grade (`ledger._grade_body`, the C3 engine)

1. The 1-minute bars are cut into 5-minute bars on the clock grid (`break_rule.buckets`, `GC.BREAK_FRAME_MIN`). A
   bar counts only once it has CLOSED: its label ≤ the column's end and ≤ the last minute read + 1 minute. A partial
   last bar never confirms. Today's read is cut the same way.
2. The walk starts at the row's own entry bar (the bar that rang the A+) when it carries one at or before its alert,
   else at the alert (🧠 and 💧 rows).
3. A bar confirms when its body (`break_rule.body_px`: the close, or max(open, close) under `BREAK_BODY = "body_top"`)
   is STRICTLY above the trigger, in exact decimals. Its entry minute is the first eligible 1-minute bar that starts
   `BAR_SETTLE_SEC` or more after its close. Eligible means at or after the alert + `BAR_SETTLE_SEC` and before the
   column's end. The entry minute must sit in the fill window, 09:45–16:00 ET. A bar whose entry minute is outside the
   window is passed over. A close at 15:55–16:00 therefore never fills that day, and an after-hours ring needs a
   confirming close inside the next session's window. No entry minute left in the column → no entry.
4. The confirming bar traded under the stop (strict) and `BREAK_BAR_UNDER_STOP` is not "valid" → **no entry,
   `stop_before_break`**. Terminal (the detector's "invalid").
5. `BREAK_ENTRY_PX = "next_open"` (default): fill = the entry minute's OPEN. It may sit under the trigger (C3: "may
   enter below the trigger"). An open at or under the stop → **no entry, `under_stop`**. R = fill − stop.
   `"trigger"`: GG's trade math from the entry minute — the first in-window minute whose high ≥ the trigger fills at
   max(trigger, open), R = trigger − stop. A stamped A+ whose own bar confirms then grades exactly as unstamped.
6. Then THE walk, `ledger._walk`, the same function the unstamped path calls: target = fill + `LEDGER_R_MULT` × R
   (`r_mult` honoured); a low ≤ the stop = loss (the fill minute counts); a later high ≥ target = win.
7. The grade carries every key of the old grade plus `break_on: "body_close"` and `r` (the R used; None on no entry).

**Invariant (not a switch): a filled grade's `fill_t` is the START of a 1-minute bar ≥ the alert + `BAR_SETTLE_SEC`.**
It holds for every value of `BREAK_ENTRY_PX`, `BREAK_BODY` and `BREAK_BAR_UNDER_STOP`, pinned by a seeded property test.

The ring price is never read.

## Readers of the grade's R

- `ledger.loss_facts` — `best_r` divides by the grade's `r` when present, else the row's.
- `audited_exits.t5_grade` — T5's R is the grade's `r` when present, else trigger − stop. A grade whose `fill_t` is not
  a bar of its walk now writes a column (`reason` = `FILL_NOT_IN_WALK`) instead of raising (a raise was a nightly fault
  retried forever). `t3_grade` is unchanged: its `r` is +k / −1 in the grade's own R.
- `gg_like_track._exit_of` — R = the stored same column's `r` when present, else the row's.
- `fill_facts`, `tape.py`, `trading/gajjala_untraded.py`, `vol_dried.grade_row`: unchanged (the invariant keeps their
  assumption true; `fill_after_min` is never negative).

## Served words (the ⓘ fold only)

- `ledger.rule_text()` appends `break_rule.track_line()` when the rule is live (`live_is_body()`). It names the live fill
  model and carries UNMEASURED.
- The 🏁 block's `rule_text` then appends the count of stamped rows over EVERY row of the block (`track_mix`: n of m,
  the date of the earliest) or `track_mix_none`. It is shown also after a revert to wick while stamped rows remain.
- A stamped no-entry cell reads by reason: `cell_no_entry` / `cell_stop_first` / `cell_under_stop`.
- `rule_text` is the only served key the mode moves on a block of unstamped rows.
- 2026-12-01 refix: the 1-minute page (variant GG1) serves `rule_text(GG1)` = the text of before — no body-close line,
  no count (its served words carry no 5-minute frame word). GG5 and 🧪 GGA keep both. The count words read
  "Rang under that rule: n of the m listed here, the first on DATE; any other keeps GG's trade math above." and
  "Rang under that rule: 0 of the m listed here so far; each keeps GG's trade math above." — no bare "None" (the
  served-text guard) and no plural noun after a count.

## Not changed

`LEDGER_GRADE_VERSION` (= 1, a bump would re-grade 10 sessions), `session_bounds`, `fill_window`, `thin`, `r_past`, the
counts, the +15% winner bar.

## Tests

`backend/tests/test_gajjala_body_close_ledger_2026_12_01.py` (on the shipped default, never listed). Wick-era list:
`backend/tests/wick_era/be-ledger.txt` (three served-string / golden pins the spec predicted). The legacy ledger suite
runs unlisted after the `_walk` extraction; flipping the walk's stop compare fails
`test_gajjala_audited_exits.py::test_NEGATIVE_t3_stop_touched_before_2r_is_a_loss`.

```bash
cd backend && .venv/bin/python -m pytest tests/test_gajjala_body_close_ledger_2026_12_01.py -q -p no:cacheprovider
```
