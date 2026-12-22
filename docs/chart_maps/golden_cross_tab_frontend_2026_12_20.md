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

## The two filters — client-side, over the DRAWN tiles, both OFF by default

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
- `hidden = hiddenMacd + hiddenAngle`; `rows + hidden = total` (the drawn tiles).
- Both off (the default view) → the partition hands back the SAME array, so the page draws exactly what was served.
- `sma200_dir` is not a filter input — a "200-day rising" control is his call (spec HIS CALL 16).

## URL keys — the state lives in the URL only

- `gc_macd=on|off`. The token is symmetric: the state equal to `GC_MACD_DEFAULT_ON` (`false`, == backend
  `MACD_DEFAULT_ON`) writes nothing; the other writes its own word. Flipping the default is one constant per side and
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
