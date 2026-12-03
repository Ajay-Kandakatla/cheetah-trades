# 📋 All strategies — ONE row per name, a time-stamped trail (2026-12-03)

🟡 Display only. No gate, count, alert, push, lane, ledger, detector or threshold changes. UNMEASURED: this is a
display order and a label, not a signal.

## The ask, verbatim

Ajay 2026-12-03, about 13:45–13:55 ET. Three messages and a screenshot of the 📋 table (INV ×3: 💋 / ➖ / 🚩 forming,
same price 0.2074, same trigger 0.2159 / stop 0.1703; AUID ×2):

1. "Where there are repeats here consolidate them"
2. "Show all tags and time stamps"
3. "Like it was in Bull, then in EMA then in Horizintal Fade and then Tennis ball and such but just need one with time stamp.. Its burying others"

Message 3 controls: ONE row per ticker, the setups it was on as one time-stamped line, the tags shown once.
**This reverses the 2026-11-13 call "🧠 per (symbol, setup) → a name can show twice".**

## What changed

- **Backend** (`backend/chart_maps/gajjala/all_table.py`): `block()` now also serves a per-NAME `names` block BESIDE
  the per-card `rows`. `rows`, the three ranks, `in_watch`, the cut, `watch`, `more_*`, `heads`, `sorts` and every
  existing word are byte-identical. Two keys are appended LAST: `names` and `names_fault_text`.
  - `names_block(final, all_rows, …)` is pure: it reads nothing and never changes a row or a doc.
  - `_trail_doc` blanks a joined tracker doc's first clock on a COPY.
  - `_step_time` returns the one stored head clock of a step.
  - The words are typed in all_table.py only. `TRAIL_MARKS`, `TRAIL_BREAK_SHORT` and `TRAIL_TAGS` are built from
    `stages.STAGE_WORDS` / `MILESTONE_STATES`, `TRAIL_BREAK_WORD`, `entry_marks.GREEN_HEAD` and `tab.VOL_DRIED_TEXT`.
    None of them is retyped.
- **tab.py**: one edit at the `TBL.block` call. It passes `trackers=trackers_today, entries=words_entries,
  session=session, is_today=is_today`, which tab.build already holds. There are zero new reads, writes or fetches.
- **Frontend** (WP fe-names, `GgAllTable.tsx`): one `<tr>` per name. The row is the lead card's cells. The trail sits
  under the lead's category. If `names` is missing or invalid, the table falls back to today's per-card layout.
- Deploy = api + frontend. No cron: the 🚩 pass never builds the table.

## Who leads the row (critique C6)

For each served order (`vol_rank`, `rank`, `near_rank`), the lead is the name's kept card with the smallest value in
that order, which is its FIRST card in that order.

- **GG's order:** the lead is the best tier, the same as first appearance.
- **Volume:** all of a name's cards tie on volume (`rth_volume` is per name), so GG's rank breaks the tie and the lead
  is the same as GG's.
- **Nearest:** the lead is the nearest card, whatever its tier. On 12-03 at 13:46 this differed from GG's lead for 3 of
  31 names (AUID, LVWR, PARA).

The name's position in each order is the 1-based index of the names sorted by their lead's served rank. A 🚫 name is
therefore last under volume and nearest, and last in its tier under GG's order.

## The trail grammar (§3.2 step 5)

A clock always follows the thing it clocks.

| case | text | example |
|---|---|---|
| no state mark (partial, invalid, forming but not a 🧠) | head | `💋 10:21` · `🌀 broke 12:50` · `➖` |
| the mark rides the head clock (the first clock IS that state's), or the head has no clock | head + mark (+ its own clock) | `➖ 13:46 🧠` · `🚩 10:05 🎯 A+` · `🎾 stopped 12:00` |
| otherwise | head + `(mark + its own clock)` | `🎾 09:51 (stopped 13:31)` · `🎾 broke 12:45 (triggered)` |

- head = the emoji, plus the stored head clock: the first-seen clock as is, or a break bar as `broke HH:MM`.
- The face shows only 🧠, 🎯 A+, triggered and stopped. "partial" and "invalid" appear in the hover only (C1).
- A mark's own clock = the LAST `state_path` step of that stage that has a clock. With none stored, the bracket holds
  the word alone. No clock is invented.

## Time sources

| source | where | step `at_src` | on the face |
|---|---|---|---|
| first seen as a 🧠 potential (the pass clock), or the clock of an A+ alert that RANG (`_entry_times`) | `stages.steps(doc, entry_at=…)[0].at_et` — the tracker's `state_path` | `stage` | `HH:MM`; joined by an arrow ` → ` to the next stage step when strictly later |
| the bar a break closed on, session date only | `read.entry_bar_t` → `alerts.bar_close_et` | `break` | `broke HH:MM` after a dot ` · ` |
| none stored | — | `null` | the emoji alone, after a dot |

The following are never used as a time: `base.from_t`, `as_of_bar_t`, the wall clock, or a joined doc's first path
entry (C7). The break bar is used only when there is no first-seen clock, and only on today's board.

## Order and separators (C2)

1. The steps with a first-seen clock come first, as a chain sorted by `stages.sort_key`.
2. Then the break-bar steps by clock, then the untimed steps in `GC.SETUPS` order.

`sep` is served per step. It is `stages.TAG_SEP` (` → `) only between two chain steps whose clocks rise strictly; a
tie gets no arrow. Everywhere else it is `stages.STEP_SEP` (` · `).

Other rules:

- A one-setup name with no served time and no mark time has an EMPTY trail, so no line is drawn.
- On a closed day there are no clocks: `trail_prefix` = `"Mon 10-12: "` (`stages.day_label`). The chain order is kept,
  and break bars are unused.

## Tags (C5)

There is no `union`. The Ticker cell's 🟢 / ✨ and the 💧 line belong to the LEAD card only (FE). Each step serves its
own card's `tags_text` (🟢 when that card's `entry_plan` is True, 💧 when that card's `vol_dried`). The FE prints it
only on a non-lead step. `rvol_text` is per NAME: the first non-null value over the name's cards.

## The cut

The 80-card transport cap (`GC.TILE_LIMIT_MAX`) stays.

- A name with any card inside the cap is listed whole. Its cut cards ride its trail, carded, with their own link.
- A name wholly past the cap is dropped and counted in `more_n` / `more_cards_n` / `more_text`.
- The legacy `more_n` / `more_text` (cards) are unchanged.

## Payload (`table.names`)

```json
{"rows": [
  {"symbol": "BYAH", "cards_n": 2, "rank": 2, "near_rank": 25, "vol_rank": 29,
   "lead": {"rank": "horizontal_fade", "near_rank": "horizontal_fade", "vol_rank": "horizontal_fade"},
   "in_watch": true, "rvol_text": null,
   "trail": [
    {"setup": "reversal_squeeze", "emoji": "🎾", "label": "Reversal Squeeze", "at_et": "09:51", "at_src": "stage",
     "mark": "stopped", "mark_at": "13:31", "state": "stopped", "carded": true, "sep": null,
     "text": "🎾 09:51 (stopped 13:31)", "tags_text": null, "title": "🎾 Reversal Squeeze · stopped · … · 🧠 potential 09:51 · triggered 10:36 · stopped 13:31",
     "card_href": "/chart-maps?tab=gajjala&sub=reversal_squeeze&focus=BYAH"},
    {"setup": "horizontal_fade", "emoji": "➖", "at_et": "13:46", "at_src": "stage", "mark": "🧠", "mark_at": "13:46",
     "sep": " → ", "text": "➖ 13:46 🧠", "tags_text": "💧", "…": "…"}],
   "trail_text": "🎾 09:51 (stopped 13:31) → ➖ 13:46 🧠", "trail_prefix": null}],
 "n": 31, "cards_n": 42, "count_text": "31 names · 42 cards", "more_n": 0, "more_cards_n": 0, "more_text": null,
 "watch_text": "GG's 18 — the first 18 names. …", "trail_title": "One row per name — … Display only."}
```

`names_fault_text` is null, or `"the rows could not be folded by name this read — every card is listed on its own
row"` when `names_block` raised. In that case `names` is null and the FE keeps the per-card layout.

## The 12-03 numbers (live 13:46 ET payload, re-run through the BUILT `names_block`)

Script: the session scratchpad's `smoke_names.py`, run over the saved `live_table.json` + `live_trackers.json`. It
matches the planner prototype `proto_names_v2.py` step for step.

| | |
|---|---|
| rows | 42 cards → 31 names (1 card: 21 · 2: 9 · 3: 1) |
| trail steps served | 49 |
| first-seen clock (`stage`) — the arrow chain | 24 |
| break-bar clock (`break`) | 15 |
| no stored time | 10 (his INV among them: `🚩 · 💋`) |
| arrows / dots | 8 / 16 |
| names with no trail line | 6 |
| state marks on the face | 4 |
| nearest lead ≠ GG lead | 3 (AUID, LVWR, PARA) · volume lead ≠ GG lead: 0 |
| `names` bytes / `table` bytes | 31,013 / 224,425 (+13.8%) |

Examples:

- `BYAH 🎾 09:51 (stopped 13:31) → ➖ 13:46 🧠`
- `TDIC ➖ 10:01 → 💋 10:31 · 🚩 broke 10:15 · 🌀 broke 12:50`
- `RETO 💋 10:26 · 🎾 10:26 → ➖ 10:46` (a tie, so no arrow)
- `INV 🚩 · 💋`

Joined tracker docs over the last 10 sessions: 0 of 783 (`probe_joined.py`, read-only). The C7 rule is a guard for a
case that has not happened yet.

## Golden diff (by recipe, then checked key for key against `rtk proxy git show HEAD:<path>`)

```
gg5_board_2026_10_27 leaves 17177 -> 17411 ADDED 234 CHANGED 0 REMOVED 0 all added under table/names*: True
  added roots: live|shadow /all_strategies/table/names, live|shadow /all_strategies/table/names_fault_text
  live:   rows identical True | names bytes 4327 table bytes 20957
  shadow: rows identical True | names bytes 4327 table bytes 20957
gg5_board_body_close_2026_12_01 leaves 17177 -> 17411 ADDED 234 CHANGED 0 REMOVED 0 all added under table/names*: True
  live:   rows identical True | names bytes 4349 table bytes 21095
  shadow: rows identical True | names bytes 4349 table bytes 21095
gg5_writes_2026_10_27             byte-identical True
gg5_writes_body_close_2026_12_01  byte-identical True
```

On the fixture day there are 2 names and 6 cards:

- **GGA:** `🚩 10:31 (🎯 A+ 10:41) · 💋 10:31 · ➖ 10:31 🧠`. Its lead is 🚩 under GG's order and volume, and ➖ under
  nearest (its ➖ is near 1, its A+ 🚩 is near 5).
- **GGB:** `🚩 10:41 🧠 · 💋 10:41 🧠 · ➖ 10:41 🧠`, with 🚩 leading under all three orders. Same clocks, so no arrow.

The wick-vs-body leaf check (`test_gajjala_body_close_golden_2026_12_01.py`) still passes, so no names leaf differs
between the two modes outside a word field.

Recipe:

```
GG_WRITE_GOLDEN=1 python -m pytest tests/test_gajjala_variant_gg5_identity.py -k test_gg5_board_is_byte_identical
GG_WRITE_GOLDEN=1 python -m pytest tests/test_gajjala_body_close_golden_2026_12_01.py
```

## Tests

`backend/tests/test_gajjala_all_table_names_2026_12_03.py` holds 35 tests, the spec's 1–20 including the negatives:

1. A one-card name has an empty trail.
2. The arrow chain.
3. His INV: no arrow, no clock.
4. Chain, then break, then untimed. NEGATIVE: another day's bar or `base.from_t` gives no time.
5. A tie gets no arrow.
6. C1 marks with their own clocks, the A+ path, a rang A+, partial / invalid off the face. NEGATIVE: no invented stop
   clock; no A+ clock without entries.
7. The stage clock wins over the break bar.
8. C7: a joined doc is not mutated. NEGATIVE: a normal doc keeps its clock.
9. A dim setup with no card now. NEGATIVE: a tracker-only symbol is not a name.
10. Closed day.
11. C6 leads and positions. NEGATIVE: volume lead == GG lead.
12. 🚫 ordering. NEGATIVE: the same name set.
13. GG's 18.
14. The cut. NEGATIVE: legacy keys unchanged; no cut gives no more-text.
15. C5 tags. NEGATIVE: none.
16. Words, separators, banned words and the GG1 sweep.
17. Fault.
18. Purity / NaN / no `_` key / owner == non-owner.
19. Wiring end to end. NEGATIVE: route `limit=1`.
20. Both board goldens.

Mutation-checked: a non-strict arrow, no joined blanking, a mark always riding, and dropped trackers each turn the file
red.

## HIS CALL (each built as the stated default)

1. One row per name REVERSES the 11-13 call "a name can show twice", on his 12-03 words.
2. The row is the name's FIRST card in the picked order, placed there. Under "Nearest trigger" that is its nearest card
   even when another card is an A+ (the A+ then shows in the trail as 🎯 A+ HH:MM). On 12-03 at 13:46, 3 of 31 names
   differed. Alternative: the best-tier card leads under every sort.
3. Time stamps cover what is stored: 24 of 49 steps have a first-seen time, 15 have the break bar, and 10 have NONE.
   His own INV example (never a 🧠, never broke) shows `🚩 · 💋` with no time. To time every card, stamp a
   first-carded time in the pass (a new write + a cron deploy, from that day on, no backfill). Not built.
4. An arrow appears only between first-seen times. Break-bar and untimed setups follow after a dot, in no claimed order.
   Alternative: one list sorted by the printed clock (then no arrow at all between most steps).
5. State words on the face are only 🧠 / 🎯 A+ / triggered / stopped, each with its own time in brackets. "partial" and
   "invalid" are in the hover only. Put them on the face too (a longer line)?
6. Category column width: 16rem on desktop, 9rem at ≤ 430 px. 16rem moves Float / Short interest about 185 px right;
   12rem moves them about 120 px but the rows run taller.
7. The trail WRAPS to a second line when long, so every step stays visible, phone included. Alternative: one line cut
   with "…".
8. The other setups' trigger / stop are hover + tap-through only. At 13:46, 9 of 10 multi-card names had a DIFFERENT
   trigger / stop per card. An in-table expander?
9. A non-lead setup's ✨ new mark is not on the face (its 🟢 / 💧 ride its step). Add a dot on the step?
10. The GG's-18 divider now falls after the 18th name row (GG's order only, as today).
11. The 80-CARD transport cap stays. A name with any card inside it is listed whole; a name wholly past it is dropped
    and counted. An 80-NAME cap instead would be a transport change.
12. "31 names · 42 cards" sits by the title. The 📋 chip in the sub strip still counts cards.
13. The projection line prints once per name.
14. The trail keeps setups it WAS on today with no card now (dim; no tap target on the phone). Drop them?
15. The tier words line ("forming — close to a setup") stays on the face. Dropping it saves a line.
16. A one-setup name with no stored time shows NO trail line.
17. Closed day: the trail shows the date once and no clocks (his 11-11 "time stamps if its same day").
18. Tags shown = what the table rows serve today (🟢 🚫 📌 🎪 ✨ 💧, tier words, 🩳 🔒 💸). The cards' other chips
    (SSR, halts, thin …) are not on this table today. Add them?
19. The retired 1-minute page serves the same block if re-enabled. Its words carry its own cadence
    ("1-minute pass").
