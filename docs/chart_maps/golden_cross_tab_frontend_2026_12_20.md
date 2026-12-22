# 📈 Golden Cross tab — frontend lib + note (2026-12-20)

Ajay 2026-12-20: **"Also can you give me a new page for Golden cross. Where 50day MA crosses over 200 MA?"** ·
**"Show all, I pick"** (the angle) · **"May be worth showing MAC D to be over the zero line? to find the right
uptrends?"**. 🔴 Outside Gajjala; display only — nothing alerts, sizes or enters. Spec `golden_cross` rev 2 §3.4 / §3.5
(package `fe-lib`). The engine, the words and the counts are `docs/chart_maps/golden_cross_tab_2026_12_20.md`; the board
wiring is `docs/chart_maps/golden_cross_tab_board_2026_12_20.md`.

## Files

- `frontend/src/lib/goldenCross.ts` — URL keys, served shapes (`CmGoldenCrossRead`, `CmGoldenCrossBoard`), the parsers,
  `partitionGoldenCross`, `fillGc` (fills `{hidden}` / `{total}` / `{deg}` in a served template).
- `frontend/src/components/GoldenCrossBoardNote.tsx` — the lines above the grid.

## The two filters — client-side, over the DRAWN tiles (MACD ON by default, the angle at 0 = off)

| filter | hides | never hides |
|---|---|---|
| MACD above zero (checkbox) | a tile whose served `macd.state` is `not_above` | `unknown`, a missing `macd` block, any other state, a tile with no read |
| min angle (slider, whole degrees 0–90) | a tile whose served `angle_deg` is a finite number under the minimum (exactly at the minimum stays) | a tile with no finite angle (shown and counted) |

- The partition is stable: the served order (newest cross, then steepest) is kept, never re-sorted.
- MACD is checked first; a tile failing both is counted once, under MACD. A MACD-unknown tile still meets the angle
  filter.
- 2026-12-20 refix: the "not enough history for MACD" count covers SHOWN tiles only. A MACD-unknown tile the angle
  filter hides is counted once, under the angle count, never also as "(shown)". Unreachable on today's payload (a
  listed row has at least 201 bars, so MACD is always known); the guard keeps the count line honest if that changes.
- `hidden = hiddenMacd + hiddenReclaim + hiddenAngle` (reclaim added 2026-12-21, see below); `rows + hidden = total`
  (the drawn tiles).
- Every filter off → the partition hands back the SAME array, so the page draws exactly what was served. The default
  view is NOT that case: MACD is ON by default since the 12-20 flip.
- `sma200_dir` is not a filter input — a "200-day rising" control is his call (spec HIS CALL 16).

## URL keys — the state lives in the URL only

- `gc_macd=on|off`. The token is symmetric: the state equal to `GC_MACD_DEFAULT_ON` (`true` since the 12-20 flip, ==
  backend `MACD_DEFAULT_ON`) writes nothing; the other writes its own word. Flipping the default is one constant per side and
  every saved URL keeps its meaning. Only `on` / `off` exactly are read; `ON`, `1`, `all`, `''` read as the default.
- `gc_angle=<whole degrees>`: floored, clamped to 0–90; junk (`abc`, `NaN`, `-5`) → 0; 0 writes nothing.
- Why URL-only: a filter he cannot see the state of quietly eats a board tomorrow (the 🎯 Enterable rule). Neither key
  is sent to the server; moving either does not refetch.

## The note, top to bottom

1. The served `header` (`role="status"` while warming). Absent / malformed block or no header → nothing at all.
   Warming or error → this line only.
2. Controls: the checkbox and the slider, each drawn only when its served `label` exists; the slider's readout is
   `{n}°` or the served `all_text` at 0.
3. Count line — **only while a filter is on**, and then always, even at 0 hidden. With both filters off there is no
   row: nothing is hidden and the controls already show the state (no "showing all" row). It prints the served
   `hidden_fmt` ("{hidden} of {total} drawn hidden" — `total` is the DRAWN count, never the header's `listed`), the
   per-filter counts with the served words, the served "show all" button, and the unknown counts only when > 0 (the
   angle one only while the angle filter is on).
4. The ⓘ fold, closed by default: one paragraph per served `info` line.

## What the FE never types

No sentence, no label and no method number (5 / 12 / 26 / 9 / 45 sessions or degrees): every word arrives in the served
`golden_cross_board` block. The only FE-side numbers are the slider's range (0 / 90, pinned equal to the served
`min_deg` / `max_deg` by the contract) and the counts it computed. Proven by a RENDER test, not a source grep: every
served string is a sentinel (`§A`, `§B`, …, `hidden_fmt: '§H {hidden}/{total}'`), counts from {3, 7}, and the rendered
text with the sentinels, counts, `°`, `·` and `ⓘ` removed holds no letter or digit.

## Tests

- `frontend/src/lib/goldenCross.test.ts` (36) — constants; parsers with negatives (`ON`, `1`, `all`, `''`, `abc`,
  `-5`, `NaN`, `Infinity`); writers and the one-constant flip; partition: default identity, MACD-only, unknown / missing /
  junk / no-read shown and counted apart, angle 20 keeps exactly 20 and null angles, a row failing both counts once,
  negative angle at 0 vs 1, the invariants over every combination with order kept, `sma200_dir: 'falling'` never hides.
- `frontend/src/components/GoldenCrossBoardNote.test.tsx` (24) — header verbatim; malformed blocks render nothing;
  warming / error header only; checkbox and slider reflect and report; no count row with both off; row present at 0
  hidden with the served template filled; unknown clauses; show all; closed fold with every line; the sentinel render
  test (mutation-checked: a typed `all` or `12` fails it).

## 2026-12-21 — “Reclaiming 200 MA” checkbox

Ajay 2026-12-21, verbatim: **"In the golder cross just give am filter that says reclaiming 200 MA"**. Spec `gc_reclaim`
rev 2 §3.3–§3.5 (package `fe-filter`). 🔴 Outside Gajjala; display only; NOT measured. The rule (which closes, which
sessions) is the server's — `golden_cross_tab.reclaim_read()` serves `tile.golden_cross.reclaim200` (true / false /
null) and the words in `golden_cross_board.reclaim`; the client reads only `reclaim200` (never `prior_sessions`).

The third row of the filter table:

| filter | hides | never hides |
|---|---|---|
| Reclaiming 200 MA (checkbox) | a tile whose served `reclaim200` is exactly `false` | `null` (not enough history), a missing key, any other value (`0`, `'false'`, `1`), a tile with no read — all shown; the shown ones counted as unknown |

- Order: MACD → reclaim → angle. A tile failing several filters is counted once, under the first. Filters combine with AND.
- `hidden = hiddenMacd + hiddenReclaim + hiddenAngle`; every filter off → the SAME array back (`rows` IS `tiles`).
- `reclaimUnknown` counts SHOWN tiles only (a tile another filter hides is counted under that filter).
- URL key `gc_reclaim=on`: absent = off (`GC_RECLAIM_DEFAULT_ON = false`, == backend `RECLAIM_DEFAULT_ON`); only `on`
  exactly ticks it (`ON`, `1`, `true`, `''` read as off). It reuses the MACD token engine
  (`parseGcMacd(raw, GC_RECLAIM_DEFAULT_ON)` / `gcMacdParam(on, GC_RECLAIM_DEFAULT_ON)`). URL-only, never sent to the
  server, not in `load`'s deps — ticking it fires no refetch. Like `gc_macd` / `gc_angle` it rides the URL across tabs
  and is inert off this tab.
- Controls, in order: MACD above zero · Reclaiming 200 MA · min angle; each drawn only when its served label exists
  (an old payload with no `reclaim` block draws no box and hides nothing).
- Count line order: served `hidden_fmt` · MACD clause · `{n} not reclaiming the 200 MA` (only while ticked) · angle
  clause · show all · MACD unknown · `{n} not enough history for the 200 MA reclaim (shown)` (only while ticked and > 0)
  · angle unknown. Unticked, no reclaim word appears anywhere (the default view's line gains nothing).
- "show all" clears `gc_reclaim` in the SAME navigation as `gc_macd=off` and the `gc_angle` delete.
- The controls row now carries the house `.cm-controls` class (`styles.css`: flex, flex-wrap, gap 0.7rem) — the
  boxes and the slider no longer abut, and wrap on a phone. No CSS edited, no inline spacing.

Tests: `goldenCross.test.ts` (56) L1–L10; `GoldenCrossBoardNote.test.tsx` (33) N1–N9 (N9 reads `styles.css` and the
note source); `ChartMapsGoldenCross.test.tsx` (27) P1–P9 on the real page. Mutation-checked: `=== false` → `!x`
(9 fail), the `gc_reclaim` delete dropped from "show all" (P6 fails), `gcReclaimOnly` in `load`'s deps (P5 fails), the
`cm-controls` class removed (N9 fails).
