# 📅 Long Term tab — frontend (2026-11-12)

Spec: long-term spec revision 2, §3.10 (payload) and §3.13 (frontend), work package WP-FE.

Ajay, 2026-11-12: "Save this entire list for me. In a New tab - Long Term - Remember this analays criteria I am asking you to for this tab and keep updating it from all the other tabs info.. Weekly and if something gets dropped let me know when to like is Sales drop or Stage 2 to Stage 3 or stage 4 changes." and "Yeah I wanna find out the ones that are actually great in fundamentals and growth and sales and no debt but not growing in price action yet.."

## Where it lives
- Tab key `long_term`, label `📅 Long Term`, slot IMMEDIATELY after `growth` (🚀 Explosive Growth) in `CM_TABS` (his call, spec §7 #12). `parseTab('longterm')` / `'long-term'` do NOT open it (`/longterm` is the ZONETRADER page).
- `isBoardTab('long_term') === false` (its own endpoint, no universe pass, no tile grid, no sort / tier / room controls). Not in `ENTERABLE_KIND`. `BURST_EXEMPT.long_term` = "his saved list keeps its saved order — the ⚡ burst is a daily-volume read".
- `ChartMaps.tsx` mounts `<LongTermBoard />` in the branch right after `growth`, before the SupportLevels fallback.
- Files: `frontend/src/components/LongTermBoard.tsx`, `frontend/src/lib/longTerm.ts` (route `LT_PATH = '/chart-maps/long-term'`, payload types, `textOr`, `FETCH_FAILED`, chart geometry), `frontend/src/styles/longTerm.css`.

## States (one GET on mount, no polling)
| served `state` | what renders |
|---|---|
| `owner_only` | the served `reason` only — nothing else (the server sends nothing else); the bounce-room hook is asked for `[]` |
| `error` | the served `reason` only |
| `seed_only` | every saved row from the baseline + the request-time 🧭 zone read; next-run line; no digest |
| `ready` | everything below |
| request failed / HTTP error / a body with no known state | `FETCH_FAILED` = "Could not load the Long Term list." (the one FE sentence) |

## Section order (`ready` / `seed_only`)
header (title, note, his words, next-run line, per-source as-of lines) → digest (title, lines, push-off line) → 🧭 at-zone strip (served `zones`) → 🌱 started moving → ⚠️ changed (rows) → the categories in seed order (label, source, criteria, caveat, also line, saved rows, the neutral `moved_text` line, the unsaved weekly top strip with ✨ on a served `new`) → forward (served line + counts line; an inline SVG with one polyline per served series only once `too_early` is false) → history → rules + caveats.

- ONE row per symbol: a row in `changed` is not drawn again under its category; a multi-chip name (e.g. NVDA 🌱 🧭, ANET 💎 📈 🧭) draws once with every chip pill. The FE also drops a duplicate the server never sends (`ltSavedRows` / `ltCategoryRows`).
- ⚠️ appears only as the `changed` section mark (and inside served texts). `moved_text` never carries the ⚠️ mark or the changed styling.
- Saved rows carry the four house chips (🚀 `GrowthChip`, 🩳 `ShortInterestChip`, 🧨 `ExplosiveChip`, 🎯 `EnterableChip`) from ONE `useBounceRoom(savedSymbolsShown)` call — the LukBoard pattern. Strip rows carry TickerLink + served text only, no house chips, and never join the room list.
- No ordering toggle, no 🎯 filter, no `ExplosiveFirstToggle`: his saved list keeps its saved order (rows as served, seed order).
- A null / blank served text prints "—".

## Phone (430 px)
- `.lt-card { min-width: 0; max-width: 100%; }`; the grid floor is `minmax(min(100%, 300px), 1fr)`.
- Pills, house chips, fields, lines, statuses and strip items: `white-space: normal; overflow-wrap: anywhere;` rows `flex-wrap: wrap`. The stylesheet never sets the no-wrap value; no element carries an inline width.

## What the FE never types
- No word or number about a stock: every visible string is a served field. FE-typed glyphs only: the 🌱 / ⚠️ section marks, ✨ on a served `new`, the verdict marks (✓ ✗ ? ℹ), "·" separators, the "…" loading glyph and `FETCH_FAILED`.
- No digit in any JSX text literal (pinned by a source test). The `TAB_META.long_term` blurb carries his digit-free quote, "UNMEASURED", the not-a-signal sentence and "owner only" — no digit, no Pankaj text (the blurb ships in the public bundle).

## Word rule scope (spec C8)
- The buy / sell vocabulary rule applies to what the board and `longTerm.ts` type or render themselves, after removing the one allowed sentence "None of these lists is a buy signal" (with or without its full stop — the seed caveat carries it without one). "bounce" never.
- It does NOT reach the four contract-mandated house chips: the 🎯 chip keeps its own wording and its own served title (spec §7 #25). The FE word test therefore renders the board with the four chips mocked to inert markers.
- The four unsourced attribution words are absent from every file here (the guard builds its regex from fragments).

## Tests
- `frontend/src/components/LongTermBoard.test.tsx` — section order, header / digest / 🧭 / 🌱 verbatim, multi-chip row once, changed row not repeated, null → "—", no NaN / Infinity / undefined / null, ⚠️ only with changed rows, moved line without ⚠️, ✨ only on `new`, strip rows without house chips, one `useBounceRoom` over exactly the saved rows, owner_only / error / seed_only / fetch-failure states, one GET and no timer, forward too_early (no chart) vs three polylines, banned words in rendered text (chips mocked) and in the TSX / TS / CSS / fixture sources, no digit in JSX text, NO_TOGGLE phrase, owner_only handled.
- `frontend/src/components/LongTermBoard.phone.test.tsx` — the 430 px stylesheet rules and DOM guards, with a pre-fix NEGATIVE sample.
- `frontend/src/lib/longTerm.test.ts` — route literal, `textOr`, `ltState`, saved-row de-dupe, marks, forward lines (too_early, gaps, empty series).
- `frontend/src/lib/chartMaps.longTerm.test.ts` — slot after growth, parse negatives, not a board, `BURST_EXEMPT`, not in `ENTERABLE_KIND`, blurb has no digit / no Pankaj / no extra buy word.
- Fixtures: `frontend/src/lib/__fixtures__/longTerm.payload.json` (hand-built to §3.10), `longTerm.owner_only.json`. The real-payload fixture comes from the main session's probe.

## 🔔 Zone block in the 🧭 section (added 2026-11-12, pkzone spec §3.7 / §3.9, WP-FE-TAB)
Ajay, 2026-11-12: "add an alert list when stocks reach Pankaj's zones and also tell me if you finish the long term tabs in general".

- **Keys read** (`zones.alert`, owner payload only, every value served by `backend/long_term_list/words.py`): `title`, `live` (→ `data-live`), `as_of_text`, `now[] {symbol, his_symbol, zone, text}`, `empty_text`, `reason`, `stale_text`, `push_text`, `log_title`, `log[] {symbol, his_symbol, zone, at_text, text, push_text}`, `log_empty_text`. Types `LtZoneNow` / `LtZoneLog` / `LtZoneAlert` in `longTerm.ts`; `LtZones.alert?: LtZoneAlert | null`.
- **Layout** (inside the existing `lt-zones` section; section order unchanged): `lt-zone-alert` → `<h3>` title → as-of line (`lt-zone-alert-asof`: which alerts pass, or "at the MM-DD close — no live read now" off-hours) → one row per name in a zone now (`lt-zone-now-<SYM>`: ticker link with his sheet symbol as the title + the served text) or the served `empty_text` (`lt-zone-now-empty`) → `reason` (`lt-zone-alert-reason`) and `stale_text` (`lt-zone-alert-stale`), each only when served → `push_text` (`lt-zone-alert-push`) → `<h4>` log title → one row per reach today (`lt-zone-log-<SYM>-<ZONE>`: `at_text · ticker text · push_text`, the push text being THAT row's served outcome: "rang your phone", "no phone has this alert on", "not sent — phone push is off", …) or `log_empty_text` (`lt-zone-log-empty`) → the served `rows_note`.
- **at_zone fallback rule:** `alert` present (an object) → the block replaces the closed-bar strip (its `as_of_text` heading AND the `at_zone` list; never both lists). `alert` absent, null or not an object → the at-zone strip renders exactly as before. `zones.as_of_text` / `at_zone` / `rows_note` stay in the payload for that fallback.
- **The stale line:** when some names have no cached close from the previous session they cannot ring that session; the server says so in `stale_text` (e.g. "3 of 40 names have no cached close from 11-11 — they cannot ring this session.") and the board prints it as its own line. Null → no node.
- The board types no word and no digit here; a null row text prints "—"; no polling (the block is as fresh as the page load — the as-of line says which pass). Phone 430 px: `.lt-alert` and `.lt-alert li` carry `min-width: 0; max-width: 100%; overflow-wrap: anywhere;` (items `white-space: normal`), never the no-wrap value.
- Fixture: `longTerm.payload.json` carries the live variant (two `now` rows, `stale_text` null, three log rows with the three outcomes above); `digest.pushed_text` = "This week's digest rang — one push to your phone when allowed." The close, stale and absent variants are built in `LongTermBoard.zones.test.tsx` from it.
- Tests: `frontend/src/components/LongTermBoard.zones.test.tsx` (live / close / stale / absent, the fallback both ways, null alert, empty lists, null nodes absent, order unchanged, no NaN / undefined / null, buy/sell/entry/exit regex, no FE-typed digit, fixture keys = §3.7); `LongTermBoard.phone.test.tsx` gains the `.lt-alert` rules with a pre-fix NEGATIVE; `LongTermBoard.test.tsx`'s at-zone strip test now deletes `alert` first (the predicted fallback pin).
- Contract `contracts.mjs` §3 (FE fixture keys ⊆ the backend golden) passes only once WP-BE-LT adds the `zones.alert` paths to `backend/tests/fixtures/long_term_list_payload_golden.json`.

## Not done here
- The ✨ entry, the contracts block, the RENDERER / NO_TOGGLE map entries and the real-payload fixture are the main session's.
- `frontend/src/lib/momentumBurst.test.ts:139` pins the non-board count at 19; with `long_term` it is 20 — that file is outside this package and needs the one-line pin update.

## 📋 Table + Today column (2026-11-13)

Ajay 2026-11-13, verbatim: "Creat a table instead of cards so i can view them quickly" (on a down day: SPY −1.0%, QQQ
−2.3% at 11:17 ET).

- Every saved row is one `<tr class="lt-tr">` in one table per section (⚠️ changed and each category). Columns: Ticker
  (name, sector under it) · Today · Stage · Sales · Status (+ the row's events) · Checks (the served fields, verdict
  marks) · Lists (other-list pills, 🧭 Pankaj lines, caveat tag) · Reads (the four house chips). Same served fields and
  the same testids the card carried; the FE still composes no word about a stock.
- **Today** = the ONE number the FE computes: the served now print vs the served previous close (`lib/longTerm.ltTodayPct`
  — `prev_bar.c` when the served `bar` is today's ET date, else `bar.c`). Missing / non-positive / NaN → blank, never
  0%. Read by `hooks/useLtToday`: ONE POST `/chart-maps/live` over the saved symbols (cap 250, ~109 today) at mount, then
  every `CARD_LIVE_MS` while visible. The board GET stays one read on mount; owner-only / error asks nothing.
- **Sort**: rows keep the saved order. A tap on the Today header sorts every table worst-first (unread names stay after,
  in saved order); a second tap restores the saved order. Display only — no filter, no rule.
- Phone: `.lt-table-wrap` = `min-width: 0; max-width: 100%; overflow-x: auto` (the table scrolls in its own box; pinned in
  `LongTermBoard.phone.test.tsx` and contracts). The `.lt-card` / `.lt-grid` rules are gone.
- Tests: `LongTermBoard.table.test.tsx` (helper unit tests, live POST body, blank on a failed read, sort round trip,
  owner_only asks nothing).

## 🎯 Enterable (zones) — 2026-11-14

Ajay 2026-11-14: "Make a enterable check box in longterm stocks with zone and filters please". Display filter only — it
rings nothing, gates nothing and never reorders a row. UNMEASURED. Not the house 🎯 chip's read (the label says "(zones)").

- **Keys read** (served by backend `long_term_list/zones.py`, see `long_term_zone_enterable_2026_11_14.md`): top-level
  `zone_rules` {pad_pct, above_pct, snapshot_date, ls_key, text, sources, levels, reasons, words}; per saved row `zone`
  {bands[{source, key, level, label, lo, hi}], gabbar_text, close{basis, price, date, state, enterable, band, pct, text}}.
  Types in `lib/longTerm.ts` (`LtZone*`); `LtLive.session` (hooks/useLtToday) and `LtLiveQuote.now.as_of / add_line /
  session` carry the served CardLiveNow keys — no casts.
- **Price basis** (`lib/ltZones.ltZonePrice`, no new request — the table's one `/chart-maps/live` POST): (1) LIVE only when
  the answer's `session` is a string other than `closed` AND the house flags the print `now.add_line === true` (a carried
  print of another day is served with add_line false — e.g. Friday's print read in Monday pre-market — and is NOT live);
  `at` = the quote's own `now.as_of` ("HH:MM:SS ET"), else the answer stamp's time part. (2) Else the closed bar: today's
  bar while a session is open is still forming → `prev_bar`; otherwise `bar` (after the close today's bar IS the closed
  bar); a missing session counts as closed. (3) Else the served `zone.close.price`. NaN / 0 / missing → the next rule.
- **The read** (`ltZoneRead`, transliteration of backend `zones.read` over `pankaj_picks.setup_status`): no band → no_zone;
  every band dropped by the filter → filtered; no price → no_price; first band the price sits in (padded by the served
  `pad_pct`) → inside; else the closest band at most the served `above_pct` over its top → near ("just above"); else the
  nearest band → above / below (not enterable). 1 dp via `Math.round(x*10)/10` (the engine's `round(x, 1)`; the shared
  case table has no .x5 ties). The cell text = `words.zone_cell_text`'s composition; the close basis prints
  `close MM-DD` through `ltMmdd` (mirror of `words.mmdd`; `words.dash` for no date).
- **Cross-pin**: `ltZones.test.ts` re-derives every fixture row's served `zone.close` (state, enterable, pct, band.key) and
  its `text` byte for byte, and runs the spec §3.6 case table (pinned on the backend too).
- **Filter semantics**: checkbox default OFF. OFF = no filter at all — the Zone column shows the unfiltered read (both
  sheets, every level) and the sheet / level chips are not drawn; the saved choices come back pressed when he ticks it.
  ON = a stable partition over the saved rows (`ltZonePartition`, never a sort): a row shows when its read is enterable
  or its reason is un-hidden. The filter runs BEFORE the Today sort. `savedSymbols` (room + live POST) is unchanged — every
  saved name is still asked for. A table whose rows are all hidden prints the served `words.section_empty` (⚠️ changed
  included — HIS CALL). Level chips: `[]` = all (every chip drawn pressed); a click while all are pressed keeps only that
  level; un-pressing the last one returns to all; a level chip whose sheet is excluded renders disabled, never hidden.
- **Count line** (always drawn when `zone_rules` is served): OFF → "showing all · 🎯 enterable only"; ON → "N hidden" + one
  chip per served reason that holds something back (baseline > 0) or is un-hidden, text "baseline label" (served label,
  title `words.not_house_chip`), ordered baseline desc → label asc → code asc (never reshuffles on a click), then "show all".
- **Persistence**: `localStorage['lt_zone_filter_v1']` (== backend `ZONE_FILTER_LS_KEY`, test-pinned) holds {on, source,
  levels, unhide}; read once after the payload lands, written on every change, both in try/catch (blocked storage → the
  default, never a throw); unknown level / reason / source keys are dropped on read. Per viewer, per browser.
- **Ids**: only `lt-zf-*` (bar, checkbox, chips, count, empty-section line) and `lt-zcell-*` (cell + note). `lt-zone-*` is the
  🧭 strip / 🔔 block's prefix — a NEGATIVE test pins no collision. The bar sits right after `<header>` with no
  `data-section` (the section-order pin is unchanged).
- **Phone (430 px)**: `.lt-zf-bar` = flex-wrap + `min-width: 0`; `.lt-zf-chip` / `.lt-zf-reason` join the wrap rule
  (`white-space: normal; overflow-wrap: anywhere`); `td.lt-td-zone` min-width 9rem; the table still scrolls inside
  `.lt-table-wrap`; never nowrap. The Checks column's 14rem min width moved from `td:nth-child(6)` to `td.lt-td-checks`
  (the Zone column shifts the column index).
- **FE-typed words**: only the control words "🎯 Enterable (zones)", "hidden", "showing all", "show all", "enterable only"
  and the "Zone" header; every other word is served. An older API with no `zone_rules` → no bar, no Zone column, every row.
- **Tests**: `src/lib/ltZones.test.ts`, `src/components/LongTermBoard.zonefilter.test.tsx`, additions in
  `LongTermBoard.phone.test.tsx`; `LongTermBoard.test.tsx` scans `ltZones.ts` + `LtZoneFilterBar.tsx` for the word rule.

## 🧭 Pankaj's zones from ZonesTrader — 2026-12-20 (pankaj_zones spec §3.8, wp-fe)
Ajay, 2026-12-20: "match pankaj's new zones please from his app".

- **No component, hook or type change.** `LongTermBoard.tsx`, `longTerm.ts`, `ltZones.ts`, `LtZoneFilterBar.tsx` are
  untouched; the new rows and words travel in fields the board already prints (no new payload key).
- **What renders, and from which served field**: the 🧭 table in his ZT order (`categories[pankaj].rows`, as served);
  source / read date / "his zones, not advice" (`source_tab`, `criteria_text`, `caveat`, `zones.rows_note`); his tier and
  ZT, "ETF" on GLD / SLV (`pankaj.tier_text`); his zones or "No zones set on ZonesTrader" (`pankaj.zones_text`); our zone
  read, absent when he lists no zone and dated "· at the MM-DD close — no newer bar on file" when the close is older than
  the newest on file (`pankaj.zone_text`, `zone`); "Zones only" on the names added from his app (`status`,
  `key: "zones_only"`); which names ring a phone (`zones.alert.push_text`, each log row's `push_text`, incl. the
  "not sent — phone rings cover the names saved 11-12 only" row); a zones-file fault on a weekly run (`as_of.sources[]`,
  drawn with the existing not-read style).
- **Zones-only rows**: no name / sector node, Stage and Sales print "—", no event lines, the four house chips like every
  row; they join the ONE live POST and the ONE room POST (every row symbol in one body) and the 🎯 filter like any row —
  a name with no zone reads `no_zone` (no `data-enterable`) and is counted under that served reason when the box is on.
- **CSS**: one rule, `.lt-status-zones_only { color: var(--ink-muted, #94a3b8); }` (the `not_read` token; no nowrap).
- **Tests**: `src/components/LongTermBoard.zonestrader_2026_12_20.test.tsx` (28) on the hand-built fixture
  `src/lib/__fixtures__/longTerm.zonestrader_2026_12_20.json` (keys ⊆ the backend golden, checked in the test with the
  contracts.mjs rule; built from `longTerm.payload.json` + rows shaped to spec §3.4 / §3.5, his 12-18 prices; every Zone
  cell equals the served close read). NEGATIVES: NVDA's cell has no 190–195 / 205–210 / Agg; CRWV has no third line and no
  zone claim; no "Stage not read this week", undefined, null or NaN; only NVO prints the old-close mark; no Agg on GLD /
  SLV / MU (nor in the read `ltZoneRead` builds for MU); the out-of-scope log row never says "rang your phone"; no
  "educational"; the four FE sources name no "ZonesTrader", no new symbol and no fixture zone pair.
- **Not verified here**: the real payload through the real component — that needs the backend packages built and a
  probe (main session).
