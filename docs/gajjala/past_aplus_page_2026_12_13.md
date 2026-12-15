# 🅰️ Past A+ page — the backend sub `past_aplus` (2026-12-13)

Spec: SPEC ptag rev 2 §3.0, §3.1, §4.1 (package be-page). Display only. **UNMEASURED.** Not advice.

## His words

> "Can you add an A+ page in Gajjalas like SI..
> Also can you check if our P tag has any good results? Add P tag to SI and Past A+ too..
> Give a # to Ptag to if its was more than one for a stocks.. I notcied CABO was on our list for quite sometime I entered and exited that trade butit made good money at the end"

Asked which list "Past A+" means: **"Next to Gajjala's watch gajjala A+ and need to sort it by activity again on previous day.."**

## What was built

- `GC.PAST_APLUS_SUB = "past_aplus"` (`backend/chart_maps/gajjala/constants.py`). It is **not** in `GC.SUBS`, so the 🚩 sub strip, the four board goldens and `GG_SUBS` are unchanged. `tab.resolve_sub` serves it only when asked by key, and only on GG5. The 1-minute page and 🧪 Audited fall back to `DEFAULT_SUB`.
- `tab.build` has one new branch that calls `past_aplus.block`, then `broker_bottom` (🚫 names last among the cards), and serves `empty_text` as `empty_note`. A raising block returns `FAULT_TEXT` and the rest of the board is unaffected.
- New module `backend/chart_maps/gajjala/past_aplus.py`. It reads Mongo only and fetches nothing.

## Members, window, order

- **Members**: every name with a 🚩 A+ ring (live and shadow lines, both seat pages) inside `runseat.keep_window(session)`. The window is `WC.RUNNERS_KEEP_SESSIONS` (10, his 11-26 number), today included. Rings are read by `runseat.aplus_rings`, the one ring reader. Winners and non-winners are both included.
- **🎯 % from trigger**: the stored `win30` ledger note (`runtrack._notes`). It counts as measured only when the note says measured and `run_pct` is finite. A NaN anywhere means not measured.
- **Previous day**: `runners.runner_day(now)[0]`. In the pass window that is the market day before today. Otherwise it is the last completed session.
- **Order** (`order_key`, ascending, no 🅿️ value in it):
  1. a read that day with a known RVOL: RVOL high → low, then gain high → low;
  2. a read with no RVOL (non-finite or ≤ 0 counts as unknown): gain high → low;
  3. no read that day: newest A+ first.

  Ties go A–Z. RVOL = `ctx.rvol.rvol` and gain = `ctx.reg_gain_pct` of the stored GG5 read doc, taken from one projected find.
- **Cards**: a name gets a card when it has bars on the board session. The cut is `GC.TILE_LIMIT_MAX`, made inside the block (the default `limit=24` does not cut this sub). Every other name becomes one row of ONE list, never dropped. Each row has a `why`:
  - `no_chart`
  - `over_limit`
  - `card_fault` (logged once)

  With no card at all, the list is served open (`quiet_open`) and `NO_CARDS_TEXT` fills the board's empty slot.

## Served keys

`past_aplus` block holds `BLOCK_KEYS`, and each list row holds `QUIET_KEYS`. On every card, `gajjala.criteria` has:

- one row per ring, newest first, keyed `aplus_1..n` (unique), with `ok: True`;
- an `activity` row with `ok: None`;
- for the owner only, a `ptag` row with `ok: None`, always last.

The pill (`state_label`) shows the newest ring, e.g. "🎯 +28% from A+ · Fri 12-04", with " · N A+" added when there are several. Dates are printed by `runseat._dayword` ("Fri 12-04"). The spec's examples write "Fri 12/4"; the house helper was reused as is.

## 🅿️ on this page (owner only)

- 🅿️ appears only when `owner is True`, the same rule as the tags' own endpoint. For anyone else the seam is never called. No `ptag` row is added, `ptag_text` and `ptag_note` are None, and `gajjala.past_aplus` has no `ptag` key. The owner's payload minus those keys equals everyone else's.
- The seam is `ptags=` / `_ptags_default`, a lazy `serve.page_history(session, names)` with the frozen §3.0 shape. It is called once, **after** the order and the card / list split are final. That is why 🅿️ can never order, filter or move a card: a test with an adversarial body (the last name given count 9) shows identical tiles, list and split.
- The words: one part per distinct A+ date, newest first:
  - "A+ day … : 🅿️ 38%" when the chip printed that day;
  - "no 🅿️" when that session is on file but this name printed nothing;
  - "🅿️ not on file" when the session is not on file.

  After the parts comes the served summary sentence. Every figure in the words is a served word of `page_history`; this module types none.
- A raising seam produces `PTAG_FAULT_TEXT` and no words. State "error" serves the body's note, or the fault line if it has none. State "off" serves nothing.

## Facts on his data (spec §1.5, read-only probe, Sun 12-13, board session 12-11)

- 44 rings on 41 names. EVRL, PDC and RETO rang more than once. LAES 12-11 18:31 is not measured yet.
- 15 of the 41 have a GG5 read on 12-11. Top of the order: CABO 73.96× / +168.71% › SFIX 11.99× › ELPW 9.83× › AXG 4.79× › EH 2.06× › LAES 1.52×.
- CABO: A+ 12-04 15:56 at 2.175, +28.6% from trigger. Its stored 🅿️ on 12-11 = 0.26% of float.
- 🅿️ is on file for ONE session (12-11), so 39 of the 44 A+ days say "🅿️ not on file". No "#" can show before Mon 12-14.

## Golden

`backend/tests/fixtures/gajjala/past_aplus_board_2026_12_13.json` is the real `tab.build("past_aplus", owner=True)` over a fake store, with the seam faked. `frontend/src/components/__fixtures__/gajjala_past_aplus_2026_12_13.json` holds the same bytes. Regen command:

```
PAST_APLUS_GOLDEN_REGEN=1 .venv/bin/python -m pytest tests/test_gajjala_past_aplus_2026_12_13.py -k golden -p no:cacheprovider
```

Tests: `backend/tests/test_gajjala_past_aplus_2026_12_13.py`.

## His calls (spec §7; nothing decided here)

| # | Topic | Shipped default |
|---|---|---|
| 4 | Who sees it | A GET by URL serves names, A+ facts and order to any 🚩 viewer, with no 🅿️ word |
| 5 | A chip on the 🚩 strip | No |
| 6 | Members | Winners and non-winners |
| 7 | Activity key | RVOL, then gain |
| 8 | "Previous day" | `runner_day` |
| 9 | Names with no chart | The list |
| 10 | Card count | Up to 80 cards |
| 12 | Words | Every word is mine |
| 16 | 🅿️ before 12-11 | No backfill |
| 19 | 🅿️ words on this page | Owner only |
| 22 | 🚫 names | Last |

## Refix 2026-12-13 — no "nan" on a served line, "1 … name"

- The activity words pass the stored `ctx.rvol` to `drop10_tab.rvol_text`. A stored `session_pct` that is NaN, ±inf or
  not a number used to print "5.00× so far (nan% of the session done)" on the card and the list row. Such a read now gets
  no RVOL words (the gain words alone, or "—"). The order is unchanged: it still uses the finite `ctx.rvol.rvol`.
- The count words take `names_word(k)` — "name" for exactly one, "names" otherwise — in the title, the no-card line and
  the three list summaries ("1 more past A+ name — no chart this session"). The golden and the FE fixture were
  regenerated (`PAST_APLUS_GOLDEN_REGEN=1`); the only byte change is that summary line.
- Tests: `test_act_text_keeps_the_rvol_words_on_a_finite_session_pct`,
  `test_NEGATIVE_non_finite_session_pct_drops_the_rvol_words` (NaN, inf, −inf, "nan", True),
  `test_NEGATIVE_nan_session_pct_on_the_page_card_and_list_row`, `test_names_word_is_singular_only_for_one`,
  `test_NEGATIVE_one_name_with_no_card_never_reads_names`.

## 2026-12-14 — another A+ system on this page

The page can now hold another system's A+ beside 🚩 Gajjala's (today: 🥇 Luk's), each tile and row tagged by source,
through a second seam `others=` / `_others_default` → `chart_maps.aplus_sources`. With no system registered the block
is byte-for-byte the one described above. See `docs/gajjala/past_aplus_luk_2026_12_14.md`.
