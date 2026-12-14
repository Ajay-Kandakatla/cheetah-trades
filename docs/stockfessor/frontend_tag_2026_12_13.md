# 🎓 Stock Fessor tag — the ONE chip on the non-board A+ surfaces (2026-12-13, WP-7 `sf-fe-chip`)

Spec: stockfessor spec rev 5 §3.7 (served keys), §3.8 (WP-7 bullet), §8 Q9.
Ajay 2026-12-13: "tag the card with Stockfessor or something in A+" · Q9 **"Everywhere"** (🅰️ cards + rows, A+ cards on 🚩
subs, 👀 Watch A+ seats, 📋 all-strategies rows, 🏁 track-record rows). Label only, owner only (the server tags owner builds
only), shadow — nothing rings a phone. UNMEASURED.

**2026-12-13.** The server's one tag engine (`chart_maps/stockfessor/tagging.py`) sets two keys on a qualifying A+ row:
`sf_text` (the chip words) and `sf_title` (the hover = the 🎓 state label). The frontend has ONE chip,
`components/GgSfChip.tsx`:

- `sfOf(row: unknown)` → `{text, title}` when `sf_text` is a served non-empty string (title = a served non-empty `sf_title`,
  else null); anything else (missing / null / "" / number / object) → null. No GG row type needs a field.
- `GgSfChip({row, testid})` prints the served text verbatim, hover = the served title, and renders NOTHING without
  `sf_text` (no empty span). `styles/ggSf.css` keeps it whole on one line (nowrap — the dense-Watch-head lesson).

Mounts (this package; the 🚩 tile and 🏁 row chips are WP-6 in `GajjalaBoard.tsx`):

| surface | where | testid |
|---|---|---|
| 🅰️ list rows (`GgPastAplus.tsx`) | right after the premarket span, before ➕ Watch | `gg-sf-pa-{SYM}` |
| 📋 All strategies (`GgAllTable.tsx`) | ticker cell, right after the 📌/🎪 `GgTraderChip` | `gg-sf-all-{SYM}-{setup}` |
| 👀 Watch tile head (`GajjalaWatchTile.tsx`) | right after the 🎯 A+ chip | `ggw-sf` |
| 👀 compact ⋯ drawer (`GajjalaWatchCompact.tsx`) | its own drawer row after the 🎯 title line (only when served) | `ggw-sf-compact` |

`lib/gajjalaWatch.ts`: `GgwRow` gains `sf_text?` / `sf_title?`; `parseRow` sets both with `str(...)` (absent / junk → null).
No join, pager, seat, sort, live list, merge or filter code reads them (grep-pinned in `gajjalaWatch.sf.test.ts`); the
🚩 card view's `ggcRow` never copies them, so a board tile never shows the Watch chip.

Tests: `GgSfChip.test.tsx`, `GgPastAplus.sf.test.tsx`, `GgAllTable.sf.test.tsx`, `lib/gajjalaWatch.sf.test.ts`,
`GajjalaWatch.sf.test.tsx` — negatives on every surface: no key / junk → no chip and a byte-identical DOM (incl. the 12-13
🅰️ fixture and the 11-17 / 11-23 Watch fixtures, plain and compact); the chip only ADDS its own node; a tag never moves a
📋 row; no "bounce". Changes no GG gate, sort, cap, seat or push.
