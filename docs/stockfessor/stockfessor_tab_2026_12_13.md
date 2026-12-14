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
