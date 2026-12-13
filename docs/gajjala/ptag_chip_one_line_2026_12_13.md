# 🅿️ chip whole in the dense 👀 Watch head — 2026-12-13 (spec ptag rev 2 §3.5 / §4.5, package `fe-wrap`)

**2026-12-13.** In the dense one-frame 👀 Watch tile (desktop, `@media (min-width: 641px)`), the head is one line and
every child is cut with "…" except SYM and the actions. The 🅿️ chip sits inside a wrapper span (`.gg-tt--head`), so the
one-line rule reached the wrapper and never the chip: the squeezed chip broke after every character (measured in the
control below: the head grew from 25 px to 136 px). With the 🅿️ "#n" count added the same day the chip is longer and
the break gets worse. Not in his words (HIS CALL 1 of the spec: options are to leave today's break, or the "…" cut).

**Gate: CONFIRMED (main session, 2026-12-13), shipped as a defect fix of the 12-10 build.** Ajay raised the per-character break himself (BNAI screenshot, 12-11); his shrink-or-move pick is still open and this rule changes neither.

## What is built — the primary form (no fallback)

Two rules in `frontend/src/styles/ggwFrames.css`, inside the existing dense `@media (min-width: 641px)` block, after the
SYM / actions rule:

- `.ggw-grid--fit .ggw-tile--one .ggw-tile-head > .gg-tt--head` — `flex-shrink: 0; flex-wrap: nowrap; overflow: visible`
  (the wrapper joins SYM and the actions: it never shrinks).
- `… > .gg-tt--head > .gg-tt-chip` — `white-space: nowrap; overflow-wrap: normal` (the chip never wraps).

The chip and its "#n" stay whole; the other head chips (setup, GG-like, float, 🚫, …) give way with their own "…".
Safe because a dense tile is never narrower than `GGW_DENSE_MIN_COL_PX` (420 px) — a pick that does not fit is greyed.
Not touched: `ggTapeTags.css` (byte-identical, still no `white-space: nowrap`), `GgTapeTags.phone.test.tsx`, the phone
(≤ 640 px), two-frame tiles, 🚩 cards, the ⋯ drawer.

## Chrome look (worktree Vite preview, real Watch payload, 54 tiles, 48 with a 🅿️ chip)

The executor's own measurement, in words only — no screenshot is filed and the verifier did not repeat it (jsdom has no
layout, so no test can). Re-doing the look in Chrome is part of the main session's gate.

Every 🅿️ chip's text set to the longest served form `🅿️ <0.1% #10`; each tile measured for: SYM whole, chip on one line
and inside the tile, chip not cut, ⋯ ⤢ ✕ inside the tile.

| Viewport | Pick | Columns | Tile width | Head height | Failures |
|---|---|---|---|---|---|
| 1440×900 | 9 | 3 | 445 px | 25 px | 0 of 54 |
| 1920×1080 | 12 (16 greyed: "Not enough room in this window" — rows) | 4 | 450 px | 25 px | 0 of 54 |
| 2560×1440 | 20 | 5 | 486 px | 25 px | 0 of 54 |
| grid forced to the 420 px floor | 20 | 5 | 420 px | 25 px | 0 of 54 |

Actions sit 12 px inside the tile's right edge at every size. Control (the two rules overridden back to shrink + wrap,
1440×900): 41 of 48 chips broke onto many lines, head 136 px tall — the defect reproduced; removing the override
returned 0 failures.

Deviation from the declared look (§3.5 named 1920×1080 pick 16): pick 16 was greyed by the row floor in the preview
pane, so 1920 was measured on pick 12 — the same 4 columns, the same tile width pick 16 would draw. The declared size
was therefore NOT looked at as declared; the main session's look should use a window tall enough for pick 16.

## Tests

`frontend/src/lib/ggwFrames.ptagHead_2026_12_13.test.ts` — source guards (jsdom has no layout): the two rules in the
dense block after the SYM / actions rule, that rule unchanged; NEGATIVES: no 🅿️ rule outside the block (phone untouched),
none on `.gg-tt--card` / `.gg-tt--drawer` / `.cm-tile-chips`, no height / fixed width, no rule on `.ggw-charts` /
`.ggw-frame`, `ggTapeTags.css` sha256 = base `706388e5`; planted sheets (rule outside the media block, on the chip alone,
on another form, with a height or a fixed width) fail the matcher.
