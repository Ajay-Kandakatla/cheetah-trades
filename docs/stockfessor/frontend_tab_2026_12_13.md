# 🎓 Stock Fessor — the frontend tab (2026-12-13, WP-6 `sf-fe-tab`)

Spec: stockfessor rev 5 §3.6 (served words and keys), §3.8 (WP-6). Ajay 2026-12-13: HIS Q1 "Own nightly list", HIS Q9
"Everywhere". Shadow — nothing rings your phone. UNMEASURED. Display only: nothing here orders, filters, gates, caps, seats or
pushes.

## What was built

- `frontend/src/lib/gajjala.ts` — `GgSub` += `'stockfessor'`; `GG_STOCKFESSOR_SUB` (OFF the 🚩 strip: not in `GG_SUBS`, so
  `?tab=gajjala&sub=stockfessor` resolves to the default sub). The frozen §3.6 key tuples, typed once:
  `GG_SF_BLOCK_KEYS`, `GG_SF_READ_STATES` (append only), `GG_SF_QUIET_KEYS`, `GG_SF_TRACK_KEYS`, `GG_SF_TRACK_ROW_KEYS`; the
  types `GgStockfessorBlock` / `…Quiet` / `…Track` / `…TrackRow`; `GgBoard.stockfessor?: GgStockfessorBlock | null`.
- `frontend/src/components/GgStockfessor.tsx` —
  - `GgStockfessorPanel({block})`: the served `title` is the ONE line on the landing; under it the read-state line; then three
    `<details>`, all CLOSED by default: ⓘ (`rule_label` summary; `day_text`, `counts_text`, `rule_text`, `sources_text`,
    `honesty_text`), 🏁 (`track.head_text` summary; `summary_text`, `span_text`, `rule_text`, the rows' seven served
    `TRACK_ROW_KEYS` cells — no other key of a row is read, so no % can appear — or `track.empty_text`), and the quiet list
    (`quiet_summary`; symbol link + served `text`).
  - `GgStockfessorState({block})`: the ONE served read-state line — `unread` → `unread_text`, `fault` → `fault_text`, `off` →
    `off_text`, `no_list` → `no_list_text`, `ok` → `empty_text` (served only for an ok pass that counted 0 runners). An
    unknown read state prints nothing.
- `frontend/src/components/GajjalaBoard.tsx` —
  - the panel on the 🎓 locked board only (`lockSub === GG_STOCKFESSOR_SUB`, the 🅰️ lockSub precedent), above the controls row;
  - on that board, while a block is served, the board's own `gg-empty` line steps aside (the panel prints its read-state
    line), so an unread / no_list read never says "No runner" whatever the `empty_note`; a null block keeps `gg-empty` (the
    served fault words);
  - WP-7's `GgSfChip` on the tile chip row right after `GgTraderChip` (`gg-sf-tile-{SYM}`) and in the 🏁 symbol cell right
    after its `GgTraderChip` (`gg-sf-tr-{key}`). The board itself never reads `sf_text` / `sf_title` (grep-pinned).

## Judgement calls (reported, not decided for him)

- **Panel placement.** §3.8 says "panel beside :870" (the 🅰️ panel line, which lives inside the sub's ⓘ fold) but §3.6 says
  the title is on the landing, outside every fold. The two cannot both hold, so the panel mounts on the landing of the locked
  board and its own folds hold everything else. `GgStockfessorState` (the read-state line) is drawn by the panel right under
  the title — no second mount at :1274.
- **`gg-empty` on the 🎓 board.** Suppressed while a block is served (see above) — the only way to guarantee the "never No
  runner on unread / no_list" negative on the FE whatever `empty_note` the API sends.

## Tests

- `frontend/src/components/GgStockfessor.test.tsx` (17) and `frontend/src/components/GajjalaBoard.stockfessor.test.tsx` (18),
  fixture `frontend/src/components/__fixtures__/stockfessor_board_synthetic_2026_12_13.json` (SYNTHETIC, the frozen keys).
- Negatives: no "%" in the 🏁 table (extra row keys never read); a null block → the fault line (`gg-empty`), no panel; an
  unknown card state prints the served label; an unknown read state prints nothing; `?tab=gajjala&sub=stockfessor` never shows
  the panel; unread / no_list never show "No runner"; no chip and no empty span without `sf_text`; no "bounce"; grep: the
  board and `lib/gajjala.ts` never read `sf_text` / `sf_title`.

## Left for the main session

The tab itself (`chartMaps.ts`, `ChartMaps.tsx` mount `lockSub={GG_STOCKFESSOR_SUB}`, `navSearch.ts`), the ✨ entry, the
contracts block, and the golden render test through the real served payload.

## 2026-12-14 — no GG chrome on the 🎓 tab (live defect)

Seen in Ajay's Chrome on 2026-12-14 at 03:33 ET (`/chart-maps?tab=stockfessor`, main 8d051283): the 🎓 tab is
GajjalaBoard locked to the `stockfessor` sub, so it drew all of the 🚩 tab's GG chrome. 🎓 is outside GG: its own nightly
whole-market list, shadow only, it rings nothing. The STANDING landing-declutter rule also applies. 🥇 Luk has its own
component (`LukBoard`), so there was nothing to copy from it. Instead, `GajjalaBoard.tsx` now has one const,
`const isSf = lockSub === GG_STOCKFESSOR_SUB`, and every GG-only block is gated on `!isSf`. The 🚩 tab and the other locked or
variant boards (🅰️, 1-min, 🧪, 👀) read `isSf === false`, so they are unchanged.

**Hidden on 🎓:**
- GG's quiet-day strip line (`strip.text`, tab.strip_text). The served `stockfessor.quiet_summary` is a different field.
- The 📌 algo888 lines.
- The GG pass chip: session badge, label and as-of.
- The 🚫 Fidelity editor. The board treats `broker_flags` as absent, which also removes the per-card 🚫 toggle and the
  🚫 section header.
- 🌫️ Day read.
- 🧾 My trades vs GG: the button, the sentence and the footer. This is the GG journal, and no `/my-trades` GET is made on 🎓.
- The 🔄 scan button. It POSTs GG's own pass (GG_SCAN_PATH). 🎓 runs from its own crontab line with no gajjala/run.py hook,
  so the button never acts on 🎓. The owner's on-open POST is also skipped on 🎓, along with its answer line ("market closed —
  no scan on open…"), the refused and error lines, and the served scan note.
- The 📲 / 🧠 / ⚡ push lines and the 💧 line.
- The ⏳ first-15 line and the ⏰ clock strip.
- The 🎯 A+ line.
- GG's ℹ️ Rules (`rules_section` is always "gajjala"). 🎓's rule is the panel's own ⓘ fold.

**Kept on 🎓:**
- The served 🎓 title and the 🎓 WHY blurb in the ⓘ header fold.
- GgStockfessorPanel: the read-state line, ⓘ his setup and 🏁.
- The 5m / 15m toggle, the 🎓 cards and the served note.
- The 📺 Video view and 👀 Watch layout toggles. They are display-only and act on the 🎓 cards.
- The card live stamp in the folded strip.

Tests are in `frontend/src/components/GajjalaBoard.stockfessor_chrome.test.tsx`. For each hidden block there are two
checks: it is absent on 🎓, and it is still present on 🚩 (the negative). There is also a check that 🎓 makes no scan POST and
no journal GET, while 🚩 makes one of each. The keep-list is pinned as well.
