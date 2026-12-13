# 🅿️ # — the served repeat count on the 🅿️ chip (frontend) — 2026-12-13

Ajay 2026-12-13, verbatim: "Give a # to Ptag to if its was more than one for a stocks.. I notcied CABO was on our list
for quite sometime I entered and exited that trade butit made good money at the end"

Spec ptag rev 2 §3.4 / §4.4, work package `fe-ptag`. The backend half (what is counted, the window, the denominator,
the over-the-cut clause, the words) is `docs/gajjala/ptag_count_si_aplus_2026_12_13.md` (package be-ptag).

## 2026-12-13 — what the frontend does

- **Shows the server's words only.** When the server counts a name's 🅿️ on 2 or more sessions, it already puts the "#n"
  into the chip text ("🅿️ 42% #3", "🅿️ ×1.2 #2"). The frontend prints that text exactly as sent. It never adds,
  joins or works out a "#" itself.
- `frontend/src/lib/ggTapeTags.ts`: `GgTapePm` has two new fields:
  - `count`: a whole number of 2 or more as sent, else null. 1, 0, 2.5, "3", NaN, Infinity and negative numbers all
    become null. The floor is a named private constant `PM_COUNT_FROM = 2`, the same value as backend `serve.py`
    `COUNT_FROM`, his "more than one".
  - `count_text`: a non-empty string as sent, else null.
  
  `readPm` reads both. `ggTapePmChip` sets the hover title to the served title, or to the chip text when no title
  is sent. It adds `count` to the chip only when a count was sent. `count_of`, `count_over` and `sessions` are not
  read into the lib's types: the FE never turns them into words. The lib still exports no sort, filter or comparator.
- `frontend/src/components/GgTapeTags.tsx`: `Chip` puts `data-gg-tt-count="n"` on the 🅿️ chip when a count was sent.
  When none was sent, the attribute is left off. The ⓘ fold (card) and the drawer fold print the served `lines` as
  before. The count line is the last served line.
- **Nothing else changes.** No stylesheet edit: `ggTapeTags.css` is byte-identical to base `706388e5`, and a test
  checks its sha1. Nothing sorts or filters by the count, and no push, gate or alert reads it. The tags stay
  primary-owner-only (the server decides). The dense Watch head's per-character break is NOT fixed here (the GATED
  package fe-wrap, his call §7 #1).

## Tests

- `frontend/src/lib/ggTapeTags.count_2026_12_13.test.ts`: readPm, ggTapePmChip and source guards. Negative cases:
  bad counts become null, a chip with no count carries no `count` key, a pm_why row gives no chip, tape chips never
  carry a count, and there is no sort or filter export.
- `frontend/src/components/GgTapeTags.count_2026_12_13.test.tsx`: the real component and the real hook over stubbed
  GETs, on the head, card and drawer forms. Negative cases: a pm_why row; a block without a count; count 1, 0, 2.5,
  "3" and NaN; a served text without "#" next to count 3 prints as sent; `count_of`, `count_over` and `sessions`
  never reach the DOM; the CSS sha1 pin.
- The real-payload test reads `__fixtures__/gg_tape_tags_count_2026_12_13.json`, written by be-ptag. It is skipped
  while that file is absent.
- The existing `GgTapeTags.test.tsx`, `GgTapeTags.mounts.test.tsx`, `GgTapeTags.phone.test.tsx`,
  `useGgTapeTags.test.ts` and `useGgTapeRead.test.ts` pass with no changes.
