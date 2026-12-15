# 🅰️ Past A+ — another A+ system on the page, every row tagged by source (2026-12-14)

Spec: SPEC lukaplus rev 2 §3.0, §3.2, §3.3 (package be-page). Display only. **UNMEASURED.** Not advice.
🔴 Luk is outside Gajjala's playbook — shown here at Ajay's explicit word.

## His words

> "did the A+ scans finish are we adding tags now if the A+ is based on  Gajjals vs Stock fessor and also can you pull
> A+ from Luks also please"

> "Add Luks"

## What was built

| file | what |
|---|---|
| `backend/chart_maps/aplus_sources.py` (NEW) | the neutral registry `ADAPTERS` (APPEND only: module, key, tag, name), the frozen contract (`READ_KEYS`, `STATES`, `RING_KEYS`) and the ONE shape normaliser `shape` / `ring_shape`. `read(win)` never raises: a dead adapter answers `down(...)`, a "fault" entry with its own line. |
| `backend/chart_maps/gajjala/past_aplus.py` (EDIT) | a second seam `others=` / `_others_default` and ONE stage `_with_others` after today's block. This file never names another system (the "only run.py" pins): every tag, name and word of the other system comes from its source read. |
| `backend/chart_maps/luk/aplus_rows.py` | the 🥇 adapter (package be-luk — see `docs/luk/aplus_rows_2026_12_14.md`). |

## The seam and the three fences

1. **The 🚩 part is built first**, by the 12-13 code, untouched: the ring read, the one activity find, the order, the
   cards, the 🅿️ call (🚩 names only, owner only) and every summary are finished before any other system is read.
2. **F1 — the seam.** `others(win)` (default: `aplus_sources.read`, imported lazily). `[]` → the block is returned as
   it is, the same object; `chart_maps.aplus_sources` is never imported. A raise, an answer that is not a list, an
   unimportable normaliser, or nothing that `shape` accepts → one `OTHERS_DOWN` entry. Every entry passes
   `aplus_sources.shape` again here — the page never trusts what the seam answers. A repeated key, or the 🚩 key, is
   left out.
3. **F2 — the plan, ONE fence.** `_plan_others` is pure (reads the block, mutates nothing) and composes every string
   that can fail. Any raise → the plan of `OTHERS_DOWN`: zero other rows, the 🚩 chips only, the page says
   "Another system's A+ list could not be read this time — the 🚩 names, dates and order are right."
4. **F3 — last resort.** That second plan raises too → today's block plus `others = [the OTHERS_DOWN entry]`,
   constants only.
5. `_apply_others` — assignments only.

Per name, inside F2: an other-only card that raises is listed (`card_fault`); its words that raise → the plain
`{tag} A+` (never dropped, never "none"); one other criteria row of a both-name that raises → that one row is left
out, the card and its other rows stay.

## Order and sections

- A name with a 🚩 A+ is a 🚩 row: its place, its pill, its list `text` are exactly the 🚩-only page's. If another
  system also holds it, that system's rings are appended AFTER every existing criteria row (🚩 rings, activity, 🅿️),
  and its list row gains `other_text` (that system's pill) — the 🚩 `text` is never edited.
- A name held only by another system sits in that system's OWN list, after every 🚩 name, ordered by the SAME
  `order_key`: a stored Gajjala 5-minute read of the activity day first (relative volume, then gain); with no read,
  newest A+ day first, then A–Z. `order_key` gained one fallback only — the newest date comes from the other rings when
  the name has no 🚩 ring. The alert time is not in the key (the 🚩 list works the same way — his call #3).
- The 🚩 activity find is today's call (🚩 names only); the other-only names get ONE more call of the SAME reader, and
  none when there is no such name.
- Cards for other-only names: the SAME `card()`, the SAME rule (a 5-minute chart in the board session's reads), on the
  seats the 🚩 cards left — an other card never takes a 🚩 seat. Past the cut → `over_limit`, counted in that
  system's own `n_over`.
- 🅿️ stays 🚩-only: an other-only row has `ptag_text None` and no 🅿️ row. The 🎓 tag engine is untouched (it walks
  every tile and row of this sub).

## Counts — per section [C3]

- 🚩: `n_gg`, its cards / rows / over = the 12-13 numbers; `quiet_summary` = "🚩 " + today's own string.
- Each other system: `n` (names it holds), `n_both`, `n_cards`, `n_rows`, `n_over` of ITS section, `n_only` =
  cards + rows, `summary` from its own numbers, `open` only when the page has no card, the 🚩 list has no row, and it is
  the first section with rows.
- Page: `n` = distinct names = `n_gg + Σ n_only`; `n_cards` = every tile; `n_over` = 🚩 over + Σ over, used by
  `shown_text` only. Pinned: `n_cards + len(quiet) == n`, `len(quiet) == 🚩 rows + Σ n_rows`, no count line holds a
  negative number (a sweep over 0–2 of each of five counts, both sides of the cut).

## Words (all served; `{tag}` / `{name}` from the source read)

- tile / row: `src_text` "🚩" | "🥇" | "🚩 🥇", `src_title` "🚩 Gajjala A+ · Fri 12-11 · 🥇 Luk A+ · Tue 12-01";
  tile `gajjala.past_aplus.sources` / `.others`; row `section` ("gg" or the system key), `other_text`.
- block: `title` "🅰️ Past A+ · 15 names · 🚩 9 Gajjala · 🥇 8 Luk · last 10 sessions", `src_counts_text`
  "🚩 9 Gajjala · 🥇 8 Luk · 2 in both" (fault: "🥇 Luk not read"; seam down: "another system not read"), `src_note`,
  `rule_text` / `order_note` with the order sentence, `others` (one entry per system: `fault_text` on a fault only,
  `empty_text` on an ok system with no name, `partial_text` when rows could not be read).
- The other pill leads with the system's OWN result [C4]: `🥇 A+ · Thu 12-10 · stopped −2.6R · best high +34% in 5
  sessions`. "in 1 session" for one; no "in …" when the sessions are 0 / unknown; no best-high part when there is no
  number; "not graded yet" as served. The words "from A+" and the 🚩 chip are never on another system's row.
- `RN.pct_show` floors (the owner's formatter): a −4.2% best high prints "-5%".
- One word choice of mine beyond the spec's list: when the sessions are unknown, the criteria row's best high reads
  "best high +5.0% above the trigger (span)" (the spec's `OTHER_RING_BEST` minus " in k sessions"), mirroring the pill;
  an empty served span drops the "(…)".

## Tests

- `backend/tests/test_aplus_sources_2026_12_14.py` — every type case of `ring_shape` / `shape`, a 400-case junk loop
  (never raises, idempotent), `dropped` carried across two passes, `clean` refusing another system's answer, `read`
  answering `down()` on an import fault / a raise / junk, the registry row built from Luk's own constants, JOINT
  (`importorskip`) contract equality with the adapter.
- `backend/tests/test_gajjala_past_aplus_luk_2026_12_14.py` — other-only / 🚩-only / both, counts and the C3 case,
  the two activity finds, the order (C7), the pill words (C4), bad rings on an other-only AND a both name (C2), the
  three fences, a system fault, seats, 🅿️, the card shape, source guards (no l-u-k, no 10 / 15 / 80 / 24 / 25, the
  pinned RN / RS / RT / WC reads, the lazy import), the golden, and JOINT: the REAL adapter over
  `test_luk_ledger.make_store` through the REAL `tab.build` (window + record-from negatives, zero writes).
- `backend/tests/test_gajjala_past_aplus_2026_12_13.py` — only the two helpers changed: `blk()` passes
  `others=lambda win: []` unless given; `board()` stubs `_others_default` the same way. No assertion moved; the 12-13
  golden is not regenerated.
- Golden: `backend/tests/fixtures/gajjala/past_aplus_luk_board_2026_12_14.json` = the real
  `tab.build("past_aplus", owner=True)` over the 12-13 day + a fake 🥇 read (a 🥇-only name with a chart, 🥇-only names
  without, two both-names, an ungraded ring, a losing ring with a large best high). The FE fixture
  `frontend/src/components/__fixtures__/gajjala_past_aplus_luk_2026_12_14.json` holds the same bytes. Regen:
  `PAST_APLUS_LUK_GOLDEN_REGEN=1 .venv/bin/python -m pytest tests/test_gajjala_past_aplus_luk_2026_12_14.py -k golden -p no:cacheprovider`.

## NOT done here

- No alert, push, gate, lane, order or 👀 Watch seat reads any of this. `LUK_PUSH_MODE` stays shadow.
- No index on `luk_alerts` (the alert find is a collection scan — reported, a Luk-store change, his call).
- The tab label "🅰️ Gajjala's A+" is unchanged (pinned; his call #9). The ✨ entry, the contracts block and the blurb are
  the main session's.
- HIS CALL defaults in use: all names listed in their own closed fold (#2), order as above (#3), the result-first pill
  (#4), no +15% winner bar on a 🥇 row (#5), cards only where Gajjala's 5-minute read has the chart (#6), 🎓 untouched
  (#7), fold closed unless alone (#8).
