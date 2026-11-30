# 📑 VPA cheat sheet beside the Playbook videos — frontend (2026-11-29)

Ajay 2026-11-29 (Sun), verbatim, with a screenshot of chapter 04 of the 📚 Playbook learning VPA film:

> "Also Can you create a cheat sheet off sell off and Buying and put the images on next to the videos here? like I wanna see the candles adn volume here in the excamples. Same for Selling off too"

> "So on thie table I wanna see what the Candle is like and volume is like"

🟡 Coulling's VPA book is on Gajjala's reading list, not his rules. Owner-only (the films' audience). Display only: no
rule, gate, threshold, push or trade. Not a signal. UNMEASURED.

Backend contract: `vpa_cheatsheet_2026_11_29.md`. Spec: vpasheet spec §3.4, WP-fe.

## What shows where

- **While chapter 03 (Signs of selling) or 04 (Signs of buying) plays**: the chapter whose row key equals a served
  table's `chapter_key` gets a `.pbv-stage` holding the SAME player node (the section still renders exactly one
  `<video>`) and that side's table. At **≥ 1280 px** the stage is two columns, video left, table right (half / half).
  Below 1280 px the table sits under the video. The full film, chapter 00 and any film without a sheet show no stage:
  the player stays a direct child of its row, as before.
- **📑 Cheat sheet row** (after the full-film row of a film that serves `cheatsheet`): a toggle (`aria-expanded`) that
  shows the served note and both tables, each with a **🖼 whole table** button.
- **No sheet served** → no new element at all: no stage, no 📑 row, no lightbox node.

## The table (HTML, not a picture of a table)

One row per sign: a text cell (sign, page, our rule), then the **sketch** figure (our drawing of the candle and the
volume bar against the 20-bar average), then the **real example** figure (5-min bars we already store, picked by the
film's own engine). Each picture's caption is a `<figcaption>` (HTML text, readable without a tap). The served legend
sits under the heading as one muted line. A row with no clean real example prints the served `no_example_text` and has
one picture. Header labels come from the served `columns`, shown only in the three-column tier.

## Readability: three tiers by the table's own width (C1)

Every picture is drawn 1120 px wide with letters ≥ 48 px, so it must show at ≥ 260 CSS px (letters ≥ 11 CSS px). The
row lays out by a container query on `.pbv-sheet` (its content width), with a 0.45rem = 7.2 px column gap:

| table width | layout | narrowest picture |
|---|---|---|
| < 540 px (phones) | one column: text, sketch, example, each full width | ≥ 300 px on a 375 phone |
| 540–679 px | text on top, sketch \| example side by side | (540 − 7.2) / 2 = **266** |
| ≥ 680 px | text \| sketch \| example, `minmax(7rem, 0.9fr) minmax(0, 2fr) minmax(0, 2fr)` | (680 − 14.4) / 4.9 × 2 = **272** |

Beside the video (≥ 1280 px) the table gets about 600–730 px, so tier 2 or 3. The **🖼 whole table** button is hidden at
≤ 768 px (the house phone breakpoint): the 2200-px table picture is unreadable on a phone; there the HTML table IS the
cheat sheet. Pictures carry `width: 100%; max-width: 100%`, every container `min-width: 0; max-width: 100%`, every text
wraps, nothing sets `nowrap`.

`PlaybookVideos.sheet.phone.test.tsx` parses the real CSS with `tiersOk(css, 260)` (base one column, one two-up tier,
one three-column tier above it, every picture column ≥ 260 at its threshold, honouring the 7rem text minimum) and fails
on mutated copies (base two columns, three columns from 460 px, a 5-column template, a 480 px two-up tier, a wider gap,
a 14rem text minimum, a missing tier).

## Lightbox

Tapping a picture opens THAT picture (the same 1120-px file) in a portal on `document.body`: `role="dialog"`,
`aria-modal="true"`, the picture and its caption `sign · rule · page — sketch caption | example line`. Focus moves to ✕
and returns to the tapped picture on close. Closes on **Esc**, **✕** and a **backdrop** click; a click inside the body
does not close it. Closing the 📚 section closes it too. 🖼 whole table opens the side's wide picture captioned with the
served heading.

## Src guard

Every `<img>` src is API + the served `src`, only when it starts with `PBV_SHEET_PREFIX`
(`/chart-maps/replays/playbook/sheet/`) and the rest is exactly `<film slug>/<file>.png` (slug as PLAYBOOK_SLUG_RE, file
as PLAYBOOK_SHEET_FILE_RE: lower-case, no query, no hash, no `..`). A row without a showable sketch is dropped; a bad
example drops the picture AND its example line (never a caption without its picture); a bad wide picture drops the 🖼
button; a table with no surviving row is dropped; nothing left → no sheet. The video guard `pbvSrc` is unchanged.

## FE-typed words

Only the ✕ glyph and the aria-labels "close" and "cheat sheet picture". Everything else is served: the 📑 title, note,
legend, column labels, headings, sign / rule / page, captions, example lines, the no-example words, 🖼 whole table, alts.

## Files

- `frontend/src/lib/playbookVideos.ts` — `PBV_SHEET_PREFIX`, sheet types, `pbvSheetSrc`, `pbvSheet`, `pbvSheetFor`,
  `pbvSheetBox`, `pbvSheetWhole`; `PbvFilm.cheatsheet`.
- `frontend/src/components/PlaybookSheet.tsx` — `PlaybookSheetTable`, `PlaybookSheetLightbox` (no links, no video).
- `frontend/src/components/PlaybookVideos.tsx` — the stage around the one player node, the 📑 row, one lightbox.
- `frontend/src/styles/playbookVideos.css` — the stage, the tiers, the lightbox (the 📚 rules untouched).
- Tests: `src/lib/playbookVideos.sheet.test.ts`, `src/components/PlaybookVideos.sheet.test.tsx`,
  `src/components/PlaybookVideos.sheet.phone.test.tsx`; fixture
  `src/components/__fixtures__/playbook_cheatsheet_2026_11_29.json` (`ready_with_sheet`, `junk_sheet`). The 📚 tests and
  fixture are unchanged and pass.
