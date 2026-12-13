# 🅿️ on 🩳 + 🅰️ names, the 🅿️ #, the 🅰️ page history — backend (2026-12-13)

Spec ptag rev 2 §3.0 / §3.2 / §4.2, package be-ptag. INFO ONLY: never a filter, sort key, gate, push, lane or
Auto-Pilot input. The # is UNMEASURED.

## His words

> "Can you add an A+ page in Gajjalas like SI..
> Also can you check if our P tag has any good results? Add P tag to SI and Past A+ too..
> Give a # to Ptag to if its was more than one for a stocks.. I notcied CABO was on our list for quite sometime I
> entered and exited that trade butit made good money at the end"

"Check if our P tag has any good results" is the measured study wf_afc8ce09-b7b, not this package. No 🅿️ ⓘ number
changes here.

## The pass list (`gg_tags/runner.py`, `gg_tags/store.py`)

`names_for` = 👀 Watch names → 🚩 carded names (both as before) → the 🩳-listed read names A–Z → the past-A+ names
that HAVE a read doc that session A–Z. De-duplicated on `colls.fold`, cut at `C.MAX_NAMES` (150, unchanged) — an
added name is always cut before a Watch / carded one. Added names carry `{"on_board": False, "watch": False}`.

- 🩳 = the STORED `ctx.si_ssr.hsi_text` of the GG5 read doc (`store.listed_today`: ONE projected find
  `{"date": iso}`). No second 🩳 evaluation in the cron child.
- Past A+ = `runner._aplus_names(session)` = `runseat.aplus_rings(runseat.keep_window(session),
  stores=runtrack._default_stores())` — the same two calls the 🅰️ page makes. Imported at call time.
- NOT every read name (rev 1's widening: +47 names and 13 cut on 12-11). On 12-11 this adds 2 names: 116 → 118.
- No fetch is added: the volume is already in the 🚩 pass doc's `pm_levels`. Cost per pass: one projected find +
  the ring read (~0.3 s, Mongo).
- `deps.listed` raising → the old two lists + ONE log line, `deps.aplus` not called. `deps.listed` answering nothing →
  `deps.aplus` not called. `deps.aplus` raising → the 🩳 names still added + ONE log line.
- `pm.LINE_POPULATION` ("every carded / Watch name") is one of the five byte-pinned measured lines and is NOT edited:
  the added names are still cards somewhere (🩳 sub, 🅰️ page).

## The # on the chip (`gg_tags/serve.py`)

- "Carried 🅿️" = `serve._printable`: the chip's own print test (pct and volume finite and > 0, `of` a non-empty word).
  `_pm_block` prints with it and the # counts with it — one rule. A `pm_why`-only doc never counts. This is the 🅿️
  study's `n_any`: EVERY printed session, whatever its size (his "more than one").
- Window: `runseat.keep_window(session)` — `WC.RUNNERS_KEEP_SESSIONS` (10), today included. A session outside it
  never counts.
- Shown only when today's chip prints AND n ≥ `COUNT_FROM` (2, his "more than one" = the study's `REPEAT_MIN`).
  Then: `text` "🅿️ 42% #3" / "🅿️ ×1.2 #2"; `title` = today's head + " · " + the count head; the count line goes
  LAST in `lines` (the pins on `lines[:2]` and the five measured lines hold); new keys `count`, `count_text`,
  `count_of`, `count_over`, `sessions` (oldest first, today last). Under 2 → no new key, every byte as before
  (the 12-10 golden and FE fixture are unchanged; their sha1 is pinned).
- Glyph "#", never "×": the chip already prints "🅿️ ×1.2" for 1.2× float.
- Over the cut: "k of the n at or over the ⓘ's 25% cut" — the cut is `pm.measured()["cut_pct"]`, read by name; no
  25 is typed in `serve.py` (AST test). No cut in the file → the clause drops, the count still prints.
- The cut edge (review 2026-12-13): "over" compares each session's stored pct (2 decimals) with the cut, never the
  printed day words. Two days can both print "25%" with only one counted: 24.6 and 24.996 read "Thu 12-10 25%, Fri
  12-11 25%; 1 of the 2 at or over the ⓘ's 25% cut". Left as is (the spec's `pct >= cut`); pinned by
  `test_cut_edge_two_days_print_25_and_only_the_one_at_25_counts`. HIS CALL (review, unnumbered): compare the printed words instead.
- Denominator: the window sessions with at least one stored tag doc (`store.sessions_on_file`, ONE `distinct` on the
  `session_1` index) — "of the 1 session on file" while one is stored, never "of 10".
- Reads: `payload` reads 2 as before, or 4 (served, pass, ONE history find over the window minus today, ONE distinct)
  when a chip prints — whatever the number of names. No chip prints → no history read. A history fault → ONE log
  line, rows served without the #, `state` stays "ok".
- The FE adds, joins or computes nothing: the served `text` already carries "#n".

## The 🅰️ page seam: `serve.page_history(session, names, db=None)`

Exactly the §3.0 shape: `{"state", "keep", "on_file", "note", "by": {SYM: {"days", "count", "count_text",
"summary"}}}`. Never raises. ONE `pm_history` find + ONE `sessions_on_file` distinct; nothing fetched. Every window
session comes from the store (no "today" split). `state "ok"` → every asked name is a key (count 0 included);
`"off"` (switch off — nothing read) / `"error"` (`note` = PAGE_FAULT, ONE log line) → `by == {}`.

- `summary`: "🅿️ #3 — printed on 3 of the 7 sessions on file: Fri 12-04 1.1%, …; 0 of the 3 at or over the ⓘ's
  25% cut"; "no 🅿️ on the N sessions on file" for a name with none; None when nothing is on file.
- `note`: "🅿️ is on file for m of the last 10 sessions (since …)" while the window is not all on file; "🅿️ is not on
  file for any of the last 10 sessions." when none; None when all are.
- Owner rule: the tags are PRIMARY-OWNER-ONLY (`gg_tags/api.py`). The 🅰️ page calls the seam only for the owner
  (be-page). The import fence (G1) gains ONE entry, `chart_maps/gajjala/past_aplus.py → serve`, with planted
  negatives (`store` / `runner` / `pm` from `past_aplus.py`, `serve` from `tab.py` / `high_si.py` still bite).

## TTL edge

Tag docs live `C.TTL_DAYS` (14 calendar days) from their first insert; 10 sessions span 14–15 days over a holiday. The
oldest session then ages out and leaves `on_file`, so the words stay true ("of the 9 sessions on file").

## Live today (Sun 2026-12-13)

ONE session is stored (12-11). No name has 🅿️ on two sessions, so no "#" shows before Mon 12-14's premarket pass.

## HIS CALL (shipped default first)

- 13 — the glyph "#" (not "×").
- 14 — the # counts every printed session, with the over-the-cut clause beside it. Option: only sessions at or over
  the cut (CABO's 0.3% on 12-11 then does not count).
- 15 — the 10-session window "of the sessions on file"; store tags longer is his.
- 16 — no backfill before 12-11 ("not on file" on the 🅰️ page).
- 17 — the pass list adds only 🩳-listed and past-A+-with-a-read names. Option: every read name (cap cuts).
- 18 — which 🩳 surface: the 🩳 cards.
- (review, unnumbered) — the cut edge: "over" compares the stored pct, not the printed words. Option: compare what is
  printed (24.6 → "25%" then counts against a 25 cut).
- 12 — every new sentence above is mine.

## Files

`backend/chart_maps/gg_tags/{store,runner,serve}.py`; tests `backend/tests/test_gg_tags_count_2026_12_13.py` (new) +
re-pins in `test_gg_tags_pass_2026_12_10.py` (the `Deps` field set; the shared helper fakes `listed` / `aplus`),
`test_gg_tags_serve_2026_12_10.py` (`row_of(doc, count=None)`), `test_gg_tags_guards_2026_12_10.py` (G1 entry);
golden `backend/tests/fixtures/gg_tags/tape_tags_count_payload_2026_12_13.json` = FE fixture
`frontend/src/components/__fixtures__/gg_tape_tags_count_2026_12_13.json` byte for byte (rewrite only with
`GG_TAGS_GOLDEN_WRITE=1`). The measured file is frozen inside that test so the golden never moves with the study.

Deploy (he runs it) — `runner.py` is the cron child:

```bash
./deploy-cheetah-main.sh api frontend cron
```
