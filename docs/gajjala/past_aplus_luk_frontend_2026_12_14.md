# 🅰️ Past A+ — the source tag and the other system's fold, frontend (2026-12-14, spec lukaplus rev 2 §3.4, WP fe-page)

Display only. Nothing here orders, filters, gates, seats, pushes or trades. UNMEASURED.

Status: built in the worktree under the spec's backstop (gate G0a open). No quote of his is typed in any file of this
package (G0b) — the main session adds his words at commit time.

## What the frontend draws (every word served; the files type none)

- **Card chip** — `frontend/src/components/GgSrcChip.tsx` (the GgSfChip recipe). `srcOf(row)` reads the served
  `src_text` (a non-empty string, else nothing) and `src_title` (the hover, a non-empty string, else no title).
  `GgSrcChip` prints `<span class="cm-badge cm-badge-muted gg-src">` with the served text, or nothing — never an empty
  span. `frontend/src/styles/ggSrc.css`: `.gg-src { white-space: nowrap; flex: none; }` (kept whole at 430 px).
- **Board** — `GajjalaBoard.tsx` gains one import and ONE JSX line: the chip is the FIRST chip of every card's
  `cm-tile-chips` row (before the growth chip). A tile with no served `src_text` draws the row exactly as before.
- **Panel** (`GgPastAplusPanel`, inside the closed ⓘ fold) — two more served lines right after the counts:
  `src_counts_text` (`gg-pa-src-counts`) and `src_note` (`gg-pa-src-note`).
- **List under the cards** (`GgPastAplusState`) — rows are split by the served `section`:
  - a row whose `section` equals a served `others[i].key` goes to that system's own fold; every other row (absent,
    unknown, junk section) stays in today's fold (`gg-pa-quiet`), drawn exactly as today;
  - per served system, in served order: a served `fault_text` line (`gg-pa-other-fault-{key}`, `cm-note`) when its
    `state` is `"fault"` — drawn even when the page has no row at all; a served `partial_text` line
    (`gg-pa-other-partial-{key}`); then its rows in one `<details>` (`gg-pa-other-{key}`) with the served `summary`
    (`gg-pa-other-summary-{key}`, structural fallback `…`) and rows (`gg-pa-other-rows-{key}`), open only on the
    boolean `true` (`"true"`, `1`, `null` stay closed);
  - every row of either fold: symbol → source chip (`gg-src-pa-{SYM}`) → served `text` → a both-name's served
    `other_text` in its own span (`gg-pa-other-text-{SYM}`; its `text` is never touched) → premarket span → 🎓 chip →
    ➕ Watch;
  - `others` not an array, an entry without a served `key`, junk entries → ignored; a repeated key keeps its first
    entry, so no row is drawn twice.
- **No served `others` and no served `src_text`** → today's DOM, node for node (pinned against a verbatim copy of
  the 12-13 renderers, on a hand block and on the 12-13 real fixture).
- **Last-resort payload** (one fault entry, no `src_text` anywhere) → the fault line, and today's DOM otherwise.

## Types (`frontend/src/lib/gajjala.ts`, types only)

`GgPastAplusQuiet` += `section`, `src_text`, `src_title`, `other_text` · new `GgPastAplusOther` (key, tag, name, state,
n, n_only, n_both, n_cards, n_rows, n_over, summary, open, fault_text, empty_text, partial_text — all optional) ·
`GgPastAplusBlock` += `others`, `src_counts_text`, `src_note`, `n_gg` · `GgTile` += `src_text`, `src_title`.

## Tests

- `frontend/src/components/GgSrcChip.test.tsx` — the chip, its negatives, the source / CSS guards.
- `frontend/src/components/GgPastAplus.luk_2026_12_14.test.tsx` — panel lines, the split, the folds, fault / partial,
  the last-resort payload, today's DOM node for node, source guards.
- `frontend/src/components/GajjalaBoard.pastAplusLuk_2026_12_14.test.tsx` — the real board: chip first in the chips row,
  folds after the card grid, panel lines inside the ⓘ fold, the 12-13 fixture draws no new node, the board source holds
  one import and one JSX line; the real be-page payload (`__fixtures__/gajjala_past_aplus_luk_2026_12_14.json`) through
  the real board — PENDING (skipped) until be-page writes that file. It is never hand-typed here.

## Not done here

- No backend change, no ✨ entry, no contracts block (main session), no tab label / blurb change (HIS CALL §7 #9).
- `empty_text` of a system is not drawn by the list: the page-wide empty line is the board's own served `empty_note`.
