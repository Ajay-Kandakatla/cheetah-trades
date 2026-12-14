# 🎓 Stock Fessor — the tab, the shared wiring, what is his call (2026-12-13)

**2026-12-13.** Ajay: "Can you build this guys setup please.. call it stock fessor" · "Ok for stock fessor do not go by
Gajjala just list list any runners based on his starategy that kept 50% of the highs or something.." · "Look at his setup
as a standalone but tag the card with Stockfessor or something in A+ for me to distinguish". Spec stockfessor rev 5.
**Display + shadow only — nothing rings a phone. UNMEASURED. Not advice.** Paper only.

## What it is

- **The list (ours, HIS Q1).** Every night one grouped-daily pair (day 1 + the day before, adjusted, no OTC) →
  `nightly.runners_of`: a runner = +40% over the prior close on the REGULAR-hours day bar, GG's scanner numbers by name
  (50¢ floor kept). Stored in `stockfessor_runners`. It cannot see a run made only after hours or only premarket — said in
  the ⓘ fold.
- **The day-2 pass (5 min).** Held half (close at or over the open→high middle, HIS Q2) → the first push over yesterday's
  high has to fail (a red 5-min close back at or under it, HIS Q4) → a 5-min body close back over it is the reclaim → in at
  the next minute's open, 09:30–10:30, never over +100% on the day. His exit graded on the same minutes (🏁 counts only).
  One SHADOW ring per name per day, never sent.
- **The tab.** `?tab=stockfessor`, right after 🥇 Luk (HIS Q10), owner only, the same `GajjalaBoard` locked to the
  `stockfessor` sub. Outside the GG family (🥇 precedent): no house ⓘ Rules / 🎯 Enterable rows, wide page, no TVC header.
  Cards = held runners (biggest day-1 run first, 🚫 last); the rest listed as quiet rows, never dropped.
- **The 🎓 label (HIS Q9 "Everywhere").** `tagging.tag_board` / `tag_watch`: `sf_text` / `sf_title` on A+ cards and rows
  whose (session, SYM) doc qualifies — 🅰️, 🚩 subs, 👀 Watch, 📋, 🏁. A label only: no list, sort, alert, seat or lane
  changes. Owner only.

## Shared files (main session)

| File | What |
|---|---|
| `frontend/src/lib/chartMaps.ts` | `'stockfessor'` in CmTab / CM_TABS after `'luk'`; `isBoardTab` false; `TAB_META.stockfessor`; `SF_TAB`; in `GG_WIDE_TABS` (layout), NOT in `GG_FAMILY_TABS` / `GAJJALA_TABS`; `isTvcTab` false; tabSearch drops `GAJJALA_OWN_PARAMS` across its border |
| `frontend/src/pages/ChartMaps.tsx` | `NO_HOUSE_CONTROL_TABS` + `'stockfessor'`; owner filter + non-owner landing; landing declutter (`hideHot`, `ggHeadTab`); the locked mount |
| `frontend/src/lib/navSearch.ts` | one ⌘K row (no "gajjala" keyword) |
| `frontend/src/lib/momentumBurst.ts` | `BURST_EXEMPT.stockfessor` (every non-board tab must carry a reason — forced by the tab) |
| `frontend/src/lib/newFeatures.ts` | ✨ `stockfessor-tab-2026-12-13`, quoting him, placed above the 12-13 block (no index pin moves) |
| `frontend/scripts/contracts.mjs` | block "🎓 Stock Fessor (2026-12-13)" + chain re-pins luk → stockfessor → doji_sweep + renderer maps |
| `backend/crontab` | three lines through `market_hours.gate` (21:10 + 04:02 nightly; `3-58/5 4-16` pass). **Repo only — installing it is HIS step** |
| `backend/supply_demand/rules_info.py` | ℹ️ section `stockfessor` after `luk`, split from `words.rule_text()` (entry → picks, "His exit: …" → stops) |
| `backend/tests/test_stockfessor_integration.py` | the cross-package proof (below) |
| `frontend/src/components/__fixtures__/stockfessor_board_2026_12_13.json` | byte copy of WP-5's golden; rendered by `GajjalaBoard.stockfessorGolden.test.tsx` |

## The proof

`test_stockfessor_integration.py`: WP-2 grouped fixtures → `runners_of` (12-10: 17 runners, 13 held; 12-11: 18, 10 held)
→ `run_pass` dry and claimed on WP-1's real YSXT 12-11 minutes (push 09:35, fail 09:40, reclaim 10:05 at 4.60) →
`board.block` over the store → `tag_board` on the REAL 🅰️ golden (session 12-14): CABO + SFIX tagged, AXG / ELPW never,
every other byte identical → `tag_watch` (A+ rows only). Crontab "/5" × 60 == `SF_PASS_CADENCE_SEC`. Non-YSXT daily frames
are SYNTHETIC frames agreeing with the nightly row.

Read-only check 2026-12-13 22:40 ET (throwaway `verify-sf`, branch code mounted read-only, never the live api):
`nightly --dry-run --day 2026-12-10` → 17 (YSXT +768.1% … RANI +40.5%), `--day 2026-12-11` → 18 — matches the spec.

## Open defects (package files)

1. ~~`run._build_list` returns `nightly.build`'s wrapper~~ — **FIXED 2026-12-13**: `_build_list` unwraps `["doc"]` (None when
   the build made no doc). The xfail is gone: `test_dry_pass_with_no_stored_list_builds_it_in_memory` now builds the 12-10
   list in memory → 17 runners / 13 held, YSXT triggered 10:05, nothing written; NEG
   `test_NEGATIVE_dry_build_with_a_failed_grouped_read_is_no_list_not_a_crash`. The §5.4 dry run on live data is still
   owed (throwaway `verify-sf`, outside RTH).
2. `board._metric_value` shows `flat` as open — reported by WP-5.
3. ~~`SF_RECORD_FROM` placeholder~~ — **FIXED 2026-12-13**: `"2026-12-14"` (MINE — the first session after the build; no
   pass doc exists before the deploy, so any date ≤ the deploy date reads the same; the deploy date is HIS call). Pinned
   as an ISO date by `test_stockfessor_rules.py::test_record_from_is_an_iso_date_and_both_readers_see_it` (+ NEG non-dates)
   and the contracts block "🎓 Stock Fessor (2026-12-13)" step 1b.
4. ~~WP-8 not built~~ — **BUILT 2026-12-13, NOT RUN**: `backend/scripts/stockfessor_study.py`
   (`nominate | precount | freeze | outcomes | render`), `backend/tests/test_stockfessor_study.py`,
   `docs/research/stockfessor_2026_12_13_prereg.md`. **The precount is still owed** — a throwaway-container run outside
   RTH (command in the prereg); nothing measured, the tab stays UNMEASURED.

## HIS CALL (spec §7B — defaults ship)

Q12 own crontab line (vs GG's pass spawning it) · Q13 a gap-and-fade counts as a runner · Q14 GG's scanner numbers kept ·
Q15 🏁 tag date = each row's own date · Q16 what counts as A+ per surface · Q17 outside the GG family · Q18 21:10 + 04:02
nightly, pass :03/:08 … 04:03–16:05. Deploy and the crontab install are his word.

## 2026-12-14 — float under 20M is a HARD FILTER (spec sf_float rev 2)

Ajay 2026-12-14 ~03:45 ET: "stockfessor has one more rule to chceck if its a low float stock did we add that" — it was a
shown check only (the card's Float row, ✓/✗, never a gate) — then: "Yes make it hard filter please". His rule:
SF S3 uxs0K5urmoc [3:40] "float under 20 million" = `rules.SF_FLOAT_MAX`. Shadow only. On GG surfaces only the 🎓 label
moves — no GG gate, sort, seat or push.

- **The pass decides** (`run._float_step`, step 3b — before any minute read, ONE stored-reads batch per pass through the
  strict `facts.float_for` → `float_read.blocks`). A Yahoo FLOAT figure at or over the cap → `qualifies False` + `why
  "float_over"` (final for the session): no minute read, no trigger, no ring, no 🏁 row, no 🎓 tag. Under the cap (a float
  figure, or shares outstanding — the float is never bigger) → the card stays. Everything else is unknown — nothing on
  file, a suspect figure, a row older than the cache TTL, shares outstanding at or over the cap — and **a float not on
  file keeps its card** and its tag, asked again next pass. A read fault disqualifies nobody (`faults` `float:…`, asked
  again). The day doc carries `float_state` (`ok` / `fault`). Details: `docs/stockfessor/pass_2026_12_13.md`.
- **The served side reads the verdict** (`board.py`, `words.py`): the quiet row "🎓 float 51.7M — his under 20.0M (S3) ·
  …" (`why float_over`, `QUIET_WHYS[8]`); the card's Float row "… · his under 20.0M (S3) · filter" or "float unknown — his
  under 20.0M not checked"; the 🏁 skips a `float_over` doc; the ⓘ fold names the filter. The tag follows `qualifies` —
  no tag code changed. Details: `docs/stockfessor/rules_2026_12_13.md`, `board_tags_2026_12_13.md`.
- **The one comparison** — step R, on his word: `setup.float_ok(shares)` (a share-count screen + `< SFR.SF_FLOAT_MAX`),
  called by `setup.checks` (the Float row) and by `run._float_ok` (the filter). `rules.py`: `SF_FLOAT_MAX` re-tagged
  under its own header "his float filter — a HARD FILTER on the live tab; the study never applied it (no float history by
  date)", his S3 lead kept FIRST (`words._stated_sources` parses it). The study rendered 12-14 03:48 ET; its frozen run
  re-runs from commit `8d051283` and its artefacts are filed in `eod-audits/research/2026-12-14_stockfessor/` (prereg
  dated line).
- **The data on hand** — `docs/research/stockfessor_float_split_2026_12_14.md` (re-run:
  `backend/scripts/stockfessor_float_split.py`). It is a lookahead sensitivity, no verdict; the filter is his rule.

| File | What (12-14) |
|---|---|
| `backend/tests/test_stockfessor_integration.py` | `Edge.float_for` answers the stored reads 2026-12-14 (the rows of `float_split_cache_rows_2026_12_14.json`, never retyped): SFIX `qualifies False`, NOT tagged on the real 🅰️ golden — CABO only; `tag_watch` tags CABO only; the Monday block lists ZSQR 51.7M / SFIX 110.6M / FISN 31.9M / AUC 21.8M with `why float_over`, no minute read for them; [C3] a held name answered as shares out 26.7M keeps its card path and its tag; NEG all-unknown keeps every card and tag; cross pins `R.FLOAT_OVER_WHY == B.QUIET_WHYS[8]` ∈ `W.QUIET_WORDS`, `R.FLOAT_OK == B.FLOAT_READ`, `SFF.FLOAT_SRC` ∈ `float_read.FLOAT_SOURCE_WORDS`, `B.float_read` None ⇔ `R._float_ok` None on a grid |
| `backend/tests/test_stockfessor_float_rule_2026_12_14.py` | step R: `setup.float_ok` boundary + NEG grid, `checks` / the pass call it, the comparison typed once, the re-tag, the prereg line, NEG the study freeze not loosened |
| `frontend/src/lib/newFeatures.ts` | ✨ `stockfessor-float-filter-2026-12-14`, directly above `stockfessor-tab-2026-12-13` (test `newFeatures.stockfessorFloat.test.ts`) |
| `frontend/scripts/contracts.mjs` | block "🎓 Stock Fessor float filter (2026-12-14)" |
| `frontend/src/lib/gajjala.ts` | comment only — `float_over` in the quiet-row reason list (no FE code enumerates reasons) |
| `frontend/src/components/__fixtures__/stockfessor_board_2026_12_13.json` | byte copy of the regenerated backend golden |

The live tab shows none of it until the deploy AND his crontab install (no pass doc exists yet) — deploy first, crontab
after, so no doc is ever stored without the filter.

### HIS CALL (spec sf_float §7 — defaults shipped as listed; none decided for him)

1. **Unknown float keeps the card and the 🎓 tag** (default). The other reading: unknown = no card — what GG's own K8 float
   gate does. On the data on hand (lookahead) the "no figure" names did worst (19 trades), mostly old names with no row today.
2. **Suspect float** (figure on file larger than shares out) reads as unknown → keeps the card.
3. **Shares outstanding only proves "under"**: shares out at or over 20M with no float on file = unknown, card kept. The
   other reading: count it as the float — that would have filtered YSXT had Yahoo's float field been empty.
4. **An unknown float is asked again every pass** (stored reads only). The other reading: read once per session.
5. **A row older than 7 days is unknown** even when Yahoo's 429 marker serves it. The other reading: floats move rarely — trust it.
6. **A name already triggered** when a late figure answers at or over 20M leaves the cards, the 🏁 and the tag. The other
   reading: the float is settled at the entry and the row stays.
7. **Which float source wins** (Yahoo's figure on file vs Massive / SEC) — open since 12-02; this filter inherits it.
8. **A hard cut at exactly 20M on Yahoo's figure**: 6 of the 124 study rows sit within 10% of it (AUC 21.8M is filtered
   today); 7 rows carry a float under 5% of shares out (AIIO 41.9K vs 8.9M) and pass. No tolerance band is built.
9. **Landing title unchanged** ("k of n runners held ½" — still counts held names, over-20M ones included).
10. **The word "filter" on the card's Float row** and the fold sentence wording.
11. ~~Re-tag `rules.py` / `setup.py` now or after the study's outcome doc is filed~~ — **DONE 2026-12-14 on his word**
    ("Yes make it hard filter please"), after the study rendered (step R above).
12. **The study's verdict on the tab** — the served "UNMEASURED" word and the outcome doc are still owed from the study
    itself; not touched here.
13. **Keep the filter at all, given the split** — built because he asked; the split is filed so he can weigh it.
14. **Deploy and the crontab install** — his word; deploy first, crontab after.
