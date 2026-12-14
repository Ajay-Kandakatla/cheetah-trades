# 🎓 Stock Fessor — the served block + the ONE tag engine (2026-12-13, WP-5 `sf-served`)

Spec: `scratchpad/stockfessor/spec.md` rev 5 §3.1, §3.6, §3.7, §4 WP-5. Shadow only, label only, UNMEASURED.

**2026-12-13 — `chart_maps/stockfessor/board.py`.** Serves the 5-minute pass's day docs for `?sub=stockfessor`; reads
only through injected readers (`days=` / `last=`, defaults lazily `store.days_for` / `store.last_pass`), fetches nothing.
Cards = runners of the previous session's nightly list that held ½ under `SF_HOLD_RULE` (HIS Q2) and `qualifies` (no
split, daily frame agrees); everything else is ONE quiet list (`not_held` with all three ½ readings, `split`,
`split_unchecked`, `no_facts`, `bars_disagree`, `no_bars`, `over_limit`, `card_fault`), never dropped. Order (−run_pct,
SYM); `tab.broker_bottom` runs after it at the build branch (WP-4). Cards cut at `GC.TILE_LIMIT_MAX`. Tile = the
`past_aplus.card` shape (key sets pinned equal); lines TRIGGER + STOP only, the round number / skip price are ⓘ rows.
Read states named, never guessed: `off` (reads nothing) · `fault` (pass doc unreadable, `list_fault`, day docs
unreadable, or a pass that counted runners the read cannot see) · `unread` (no pass doc) · `no_list` · `ok`. "No runner
on {day}" ONLY for an ok pass that counted 0. Every state / quiet / read-state / fold sentence is `words.py`'s; the
board types only its frame words (title, counts, criteria labels, 🏁 words).
🏁 `track()`: triggered docs with an entry over the last `SF_TRACK_SPAN_SESSIONS` sessions from `SF_RECORD_FROM`, graded
by `SF_EXIT_RULE`'s STORED walk (read at call time — flipping it moves the counts, never re-walks). Head
"🏁 {n} triggered · {s} stopped · {o} still open": stopped = a FINAL walk with a stop leg; still open = a walk not final.
Counts only — no %, no "before", no "hit" anywhere in the 🏁 block. `SF_RECORD_FROM` is "2026-12-14" (MINE; the real deploy date is HIS call): no 🏁 session before it is read.

**2026-12-13 — `chart_maps/stockfessor/tagging.py`** (HIS Q9 "Everywhere"). `plan_board` walks 🚩 tiles in
`detectors.STATES[:2]`, every tile + quiet row on `PAST_APLUS_SUB`, 📋 rows with `tier_key == all_table.TIERS[0]`, 🏁 rows
with `kind == ledger.KINDS[1]` in both lists keyed by the ROW's date; `plan_watch` walks 👀 rows with a dict `aplus` or
`auto.why == WC.AUTO_APLUS_WHY`. `tag_map` = ONE `store.qualifying` read (none for an empty plan), words from
`words.tag_words`, only `qualifies` True. `apply` computes every assignment first, then assigns — any fault assigns
nothing. Never raises, never reorders, drops, caps, gates, seats or pushes; the owner-only rule is the call site's (WP-4).

Tests: `backend/tests/test_stockfessor_board.py`, `backend/tests/test_stockfessor_tagging.py`; golden
`backend/tests/fixtures/stockfessor/stockfessor_board_golden.json` (synthetic docs; regen with `SF_BOARD_GOLDEN_REGEN=1`).
