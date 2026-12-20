# 🧾 Track record fold — front end (2026-12-20)

Spec: `news_track/build/spec.md` rev 2, §3.5 and WP `fe-track` (session scratchpad). Branch
`feat/news-overnight-track-2026-12-20`. Backend engine and route: `docs/chart_maps/news_overnight_track_2026_12_20.md`.
**UNMEASURED. Display only.** Nothing here gates a scan, pushes a phone, sorts a board, sizes a position or enters a
lane. Not advice. GG tag 🟡 display only.

Ajay 2026-12-20: "During our scan for all stocks use this new results to have a bullish or bearish sentiment and also
maintaing a track record... of if the reaction is actual winrate"

## 2026-12-20 — what was built

**Where.** Inside the 🌙 Overnight news view (`?tab=news&view=overnight`), between the ⓘ fold body and the two
columns: a native `<details>` titled `NTR_TITLE` (🧾 Track record). It is CLOSED by default.

**One GET, on the first open only.** Mounting fetches nothing, so the view's own one-GET pin
(`NewsOvernightView.test.tsx`, "one GET of the overnight path") stays green. The FIRST open makes ONE
`GET /chart-maps/news/overnight/track` (`NTR_PATH`, credentials included, `no-store`). Closing and re-opening does not
fetch again; 🔄 does. 404 → "Not available." (the owner-only stealth gate). A failure → one error line and 🔄. A
payload with `ok` not true → its served `reason` only.

**Every line is served and printed verbatim**, top to bottom: `state_line` · `verdict_line` · `late_line` ·
`pending_line` · the table · each shown block's `excess_lines` · `cost.line` · `cost.paper_line` · the citation link
(http/https only, `rel="noopener noreferrer"`) · `left_out_line` · `note`. The front end types no number, no threshold
and no sentence of its own beyond the column heads and the short State words below.

**The table** (inside `.ntr-scroll`):

| Session | 🟢 names | 🟢 win open→close | 🟢 mean | 🟢 win gap | 🔴 names | 🔴 win open→close | 🔴 mean | 🔴 win gap | Base ↑ / ↓ | State |
|---|---|---|---|---|---|---|---|---|---|---|

1. **Cumulative rows first**, one per served block: `cumulative.live` ("Scored before the open") then
   `cumulative.late` ("Scored after the open", dimmed, class `ntr-cum--late`). A null block prints no row. A block
   that is TOO SMALL carries `ntr-cum--too-small`. The names cell is the block's `final`.
   **Why two rows:** a label scored after the open was never on screen before the move. Pooling it with the labels
   scored before the open would let it headline the record — on 2026-12-20 the only settled session (2026-12-18) was
   100% scored after the open. The server keeps them apart (the measure's own `live` split); the fold prints them
   apart.
2. **Price sub-rows** (`ntr-price`, class `ntr-sub`, indented) directly under a block row, ONLY when both price
   buckets (`price.le` and `price.gt`, split at the measure's `PRICE_SPLIT_USD`) hold final names. First cell = the
   served bucket label. Their gap cells print a dash.
3. **Sessions** in SERVED order (newest first as served; never re-sorted). The session cell is a button that calls
   the view's own session step (the page that settles that session). Names = `18 of 22` (final of names) when they
   differ. A row scored after the open is dimmed (`ntr-row--late`).

**Cells.** A win cell is `61.1% (11/18)` — the served percent with its served counts; it always sits beside the
side's mean and the day's base. Means are signed (`+1.44%`). Base = `↑ 63.2% ↓ 36.8%`.

**The blank rule.** A side with no final name prints `—` (`NTR_BLANK`), never `0%`. A real 0% with names prints
`0% (0/4)`. A `pending` or `open` session row prints its names and its State, and `—` in every rate cell, whatever
else was served. Anything that is not a finite number prints `—`; a bad count prints 0.

**State words.** `final` → nothing · `partial` → "part settled" · `pending` → "pending" · `open` → "open" · `no_bars`
→ "no bars"; then "scored after the open" (all final names scored after the open) or "N of M scored after the open"
(mixed); then "N pending" / "N no bars" when above 0; parts joined by " · ". Example (the real 12-18 row):
`part settled · scored after the open · 23 pending`.

**Where the interval prints.** Nowhere in the table. No cell carries "CI" or "interval". The only interval is the
server's within-session excess (a side's win rate minus that day's base), printed inside the served `excess_lines`,
verbatim — and the server sends none while a block is TOO SMALL ("TOO SMALL, no interval").

**Phone (430 / 375 px).** The table scrolls sideways inside `.ntr-scroll` (`overflow-x: auto; min-width: 0`); the
page never does. The first column is sticky. No fixed pixel width on the table or a column; cells do not wrap, lines
do.

**No control beyond the session steps and 🔄.** No trade, order, push or alert control; nothing links into 🚩 or 👀.

## 2026-12-21 — the second table (StockTwits-linked news)

His words, 2026-12-20: "These get their own source tag, so their win rate is tracked separately from the current
feed." Spec `news_cron` rev 2 §3.9.

- **When.** Only when the payload's `links` is an object with at least one session row. `links` missing, null, or
  with `sessions: []` → nothing new on screen. Today there is no linked session yet, so the fold looks as before.
- **Where.** Under the existing table, inside the same fold. Nothing outside it.
- **What, top to bottom, all served and printed verbatim:** `links.label` as a heading
  (`data-testid="ntr-links-head"`, "StockTwits-linked news"), `links.apart_line` ("…its own record. It is never
  pooled with the news feed."), `links.state_line`, `links.late_line`, `links.pending_line`, then a second table
  (`data-testid="ntr-links-table"`).
- **The second table** is built by the SAME row components and the same `ntrBlocks`, from `links.cumulative` and
  `links.sessions` only. Same columns, blank rule, State words and price sub-rows as the first table.
- **Never pooled.** The first table's cells do not change when `links` is present. A name labelled in both feeds is
  a row in each table, each with its own numbers.
- **Expect TOO SMALL.** The linked record uses the same floors as the news feed. Measured 2026-12-20: 2 labelled
  linked headlines on 1 name in the 12-21 window, 0 in 240 candidate-nights. Its state line will read TOO SMALL for
  the foreseeable future, and no interval is printed while it does.
- **Pending line.** The server's wording changed: "… The nightly job settles a session after its close." The fold
  prints it as served.

## Files

- `frontend/src/lib/newsOvernightTrack.ts` — `NTR_PATH`, `NTR_TITLE`, `NTR_BLANK`, `NTR_KINDS`, `ntrRate`, `ntrPct`,
  `ntrRows`, `ntrBlocks`, `ntrLines`, `ntrStateWord`, `ntrScoredWord`, `ntrBase`, `ntrCount`, `ntrSession`. Imports
  only from `newsOvernight.ts`.
- `frontend/src/components/NewsOvernightTrack.tsx` — the fold. `frontend/src/styles/newsOvernightTrack.css`.
- `frontend/src/components/NewsOvernightView.tsx` — one import and one JSX line (`<NewsOvernightTrack onStep={step} />`).

## How to test

```bash
cd frontend
rtk proxy npx vitest run --reporter=dot src/lib/newsOvernightTrack.test.ts src/components/NewsOvernightTrack.test.tsx src/components/NewsOvernightView.live.test.tsx src/components/NewsOvernightView.test.tsx
rtk proxy npx tsc --noEmit -p tsconfig.json
```

- `newsOvernightTrack.test.ts` — the formatters, with negatives (an empty side never `0%`, bad shapes → `[]` / `—`).
- `NewsOvernightTrack.test.tsx` — contract fixtures typed from the spec's §3.3 examples: (E) store empty, (L) the
  frozen-capture state (live block null, late block, an open row and a partial row scored after the open), (P)
  populated, (D) descriptive with an interval in its excess line. Closed by default (zero fetches), one GET on first
  open, 🔄, served order, State words, blanks, price rows, step button, cost and citation, 404 / 500 / not-ok /
  hostile shapes, no trade control, CSS and word guards.
- `NewsOvernightView.live.test.tsx` — the captured 2026-12-18 overnight payload
  (`__fixtures__/news_overnight_live_2026_12_18.json`, a byte copy of the planner's `show` capture) through the real
  view: row counts, order and cells read from the file, exactly one fetch with the fold closed, then the fold opened
  with (L).
- The real `/track` payload through the fold is the main session's (`NewsOvernightTrack.live.test.tsx`, after its
  post-build probe).

**Known limit.** A session step from the fold reloads the view, which unmounts and re-mounts the fold closed (the
view shows "Loading…" between sessions); open it again to re-read the record.
